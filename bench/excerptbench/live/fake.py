"""A deterministic stand-in for the Messages API, for tests and dry runs (`--client fake`).

It prices requests the way the reference describes prompt caching: the
request renders as a sequence of blocks (tools, system blocks, message
content blocks); a cache entry is a prefix ending at a breakpoint (a block
with `cache_control`, and the last block when the request has top-level
`cache_control`); a request reads the longest live entry that is a prefix of
it and that one of its breakpoints finds within its lookback window, writes
from there to its last breakpoint, and bills the rest as fresh input. Entries
live `ttl` seconds from the start of the request that wrote or last read them.

Token counts come from one function (`tokens.count` by default) applied to
each block's text, the same for `count_tokens` and for usage. A scripted
model answers: it calls the family's tools like a simple agent, then gives a
`Final answer:` line; later turns get a short reply. Every assistant turn
starts with a thinking block (empty text and a signature). The only
randomness is a hash of the session's nonce. Faults can be injected.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import tokens
from .client import ApiError, Response
from .prompts import WARMUP_TEXT

REQUEST_KEYS = {"model", "max_tokens", "system", "tools", "messages", "cache_control", "output_config"}
COUNT_KEYS = REQUEST_KEYS - {"max_tokens"}
LOOKBACK = 20
_REQ = re.compile(r"^\[request ([0-9a-f]+)(?:-(\d+))?\]")
_WORD = re.compile(r"[A-Za-z0-9]+")

ERROR_FAULTS = {
    "rate_limit": (429, "rate_limit"), "overloaded": (529, "overloaded"),
    "bad_request": (400, "bad_request"), "auth": (401, "auth"), "permission": (403, "auth"),
    "billing": (402, "billing"), "spend_limit": (429, "spend_limit"), "server": (500, "server"),
}
TRANSPORT_FAULTS = ("connection", "connection_unsent", "timeout")
CACHE_FAULTS = ("cold", "expire")
MODEL_FAULTS = ("refusal", "max_tokens", "unexpected_stop", "loop", "unknown_tool", "malformed",
                "parallel", "later_tool", "wrong_path", "huge_usage")


class FakeClock:
    """A clock that only moves when told to; `sleep` advances it at once."""

    def __init__(self, start: float = 1000.0):
        self._t = float(start)
        self._lock = threading.Lock()

    def time(self) -> float:
        with self._lock:
            return self._t

    def sleep(self, seconds: float) -> None:
        self.advance(seconds)

    def advance(self, seconds: float) -> None:
        with self._lock:
            self._t += max(0.0, float(seconds))


@dataclass
class Info:
    """What a fault predicate can see about a request."""

    model: str
    purpose: str  # warmup, lookup, later or other
    nonce: Optional[str]
    path: Optional[str]
    question: Optional[str]
    call: int  # assistant turns already in the request: the call's index in its session
    later: Optional[int]  # the later turn being answered, if any
    max_tokens: int


@dataclass
class Fault:
    """Inject `kind` into requests that `when` accepts, at most `times` times."""

    kind: str
    when: Callable[[Info], bool] = lambda info: True
    times: int = 1
    retry_after: Optional[float] = None
    fired: int = 0

    def __post_init__(self) -> None:
        known = set(ERROR_FAULTS) | set(TRANSPORT_FAULTS) | set(CACHE_FAULTS) | set(MODEL_FAULTS)
        if self.kind not in known:
            raise ValueError(f"unknown fault {self.kind!r}")


@dataclass
class _Block:
    text: str  # what is counted
    ident: str  # what the cache keys on (cache_control stripped)
    breakpoint: bool
    kind: str


def _strip(block: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in block.items() if k != "cache_control"}


def _canon(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def block_text(block: Dict[str, Any]) -> str:
    """The text of a content block that the fake counts."""
    t = block.get("type")
    if t == "text":
        return str(block.get("text", ""))
    if t == "thinking":
        return f"{block.get('thinking', '')}\n{block.get('signature', '')}"
    if t == "redacted_thinking":
        return str(block.get("data", ""))
    if t == "tool_use":
        return f"{block.get('name', '')}\n{_canon(block.get('input'))}"
    if t == "tool_result":
        content = block.get("content", "")
        if isinstance(content, list):
            return "\n".join(str(c.get("text", "")) for c in content if isinstance(c, dict))
        return str(content)
    return _canon(block)


def render(request: Dict[str, Any]) -> List[_Block]:
    """A request as blocks in render order: tools, system, messages."""
    out: List[_Block] = []
    for tool in request.get("tools") or []:
        body = _canon(_strip(tool))
        out.append(_Block(body, "tool:" + body, "cache_control" in tool, "tool"))
    system = request.get("system")
    if isinstance(system, str):
        system = [{"type": "text", "text": system}]
    for b in system or []:
        out.append(_Block(str(b.get("text", "")), "system:" + _canon(_strip(b)),
                          "cache_control" in b, "system"))
    for m in request.get("messages") or []:
        content = m.get("content")
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for j, b in enumerate(content or []):
            if not isinstance(b, dict):
                raise ApiError("bad_request", "content blocks must be objects", 400)
            mark = f"{m.get('role')}:{'start' if j == 0 else 'cont'}:"
            out.append(_Block(block_text(b), mark + _canon(_strip(b)), "cache_control" in b,
                              str(b.get("type"))))
    if request.get("cache_control") and out:
        out[-1].breakpoint = True
    return out


def _slots(blocks: Sequence[_Block]) -> List[int]:
    """Lookback positions: a run of tool_use blocks, or of tool_result blocks, is one position."""
    slots, s, prev = [], -1, None
    for b in blocks:
        if not (b.kind in ("tool_use", "tool_result") and b.kind == prev):
            s += 1
        slots.append(s)
        prev = b.kind
    return slots


def _hash(seed: str, ident: str) -> str:
    return hashlib.sha256((seed + "\x00" + ident).encode("utf-8")).hexdigest()


def _unit(nonce: str, what: str) -> float:
    """A number in [0, 1) from the nonce: the fake's only randomness."""
    return int(hashlib.sha256(f"{nonce}|{what}".encode()).hexdigest()[:12], 16) / float(1 << 48)


class FakeClient:
    """The stand-in client. `requests` keeps a copy of every request, for tests."""

    name = "fake"
    base_url: Optional[str] = None
    api_version: Optional[str] = None

    def __init__(self, clock: Optional[FakeClock] = None, ttl: float = 300.0,
                 count: Callable[[str], int] = tokens.count, out_tool: int = 300,
                 out_answer: int = 300, out_later: int = 150, follow_up: float = 0.0,
                 latency: float = 0.0, breakdown: bool = True, min_cache_tokens: int = 0,
                 faults: Sequence[Fault] = (), lookback: int = LOOKBACK,
                 real_delay: float = 0.0):
        self.clock = clock or FakeClock()
        self.ttl = ttl
        self.count = count
        self.out_tool, self.out_answer, self.out_later = out_tool, out_answer, out_later
        self.follow_up = follow_up
        self.latency = latency
        self.breakdown = breakdown
        self.min_cache_tokens = min_cache_tokens
        self.faults = list(faults)
        self.lookback = lookback
        self.real_delay = real_delay
        self.entries: Dict[str, Tuple[int, float]] = {}  # chain hash -> (tokens, expiry)
        self.requests: List[Dict[str, Any]] = []
        self.responses: List[Response] = []
        self.log: List[Dict[str, Any]] = []  # per request: request, response or error, start time
        self.counted: List[Dict[str, Any]] = []
        self._counts: Dict[str, int] = {}
        self._lock = threading.Lock()
        self._n = 0

    # -- token counting

    def _tokens(self, text: str) -> int:
        n = self._counts.get(text)
        if n is None:
            n = self.count(text)
            if len(self._counts) < 100000:
                self._counts[text] = n
        return n

    def prompt_tokens(self, request: Dict[str, Any]) -> int:
        return sum(self._tokens(b.text) for b in render(request))

    def count_tokens(self, **request: Any) -> int:
        unknown = set(request) - COUNT_KEYS
        if unknown or "model" not in request or "messages" not in request:
            raise ApiError("bad_request", f"count_tokens: bad parameters {sorted(unknown)}", 400)
        with self._lock:
            self.counted.append(copy.deepcopy(request))
        return self.prompt_tokens(request)

    # -- requests

    def create(self, **request: Any) -> Response:
        unknown = set(request) - REQUEST_KEYS
        if unknown:
            raise ApiError("bad_request", f"unexpected parameters {sorted(unknown)}", 400)
        for k in ("model", "max_tokens", "messages"):
            if k not in request:
                raise ApiError("bad_request", f"missing parameter {k}", 400)
        if self.real_delay:
            time.sleep(self.real_delay)
        with self._lock:
            received = copy.deepcopy(request)
            self.requests.append(received)
            entry: Dict[str, Any] = {"request": received, "response": None, "error": None,
                                     "t": self.clock.time()}
            self.log.append(entry)
            info = self._info(request)
            faults = self._fire(info)
            for f in faults:
                if f.kind in ERROR_FAULTS:
                    status, kind = ERROR_FAULTS[f.kind]
                    entry["error"] = f.kind
                    raise ApiError(kind, f"fake {f.kind}", status, f.retry_after,
                                   f"req_fake_error_{len(self.requests)}", True,
                                   "enforced_spend_limit_reached" if f.kind == "spend_limit" else None)
                if f.kind in TRANSPORT_FAULTS:
                    entry["error"] = f.kind
                    raise ApiError("timeout" if f.kind == "timeout" else "connection",
                                   f"fake {f.kind}", sent=f.kind != "connection_unsent")
                if f.kind in CACHE_FAULTS:
                    self.entries.clear()
            kinds = {f.kind for f in faults}
            t0 = self.clock.time()
            usage = self._account(request, t0)
            content, stop, out = self._model(request, info, kinds)
            usage["output_tokens"] = out
            if "huge_usage" in kinds:
                usage["cache_creation_input_tokens"] += 10 ** 9
                if "cache_creation" in usage:
                    usage["cache_creation"]["ephemeral_5m_input_tokens"] += 10 ** 9
            self._n += 1
            response = Response(content, stop, usage, f"req_fake_{self._n:06d}", request["model"])
            self.responses.append(copy.deepcopy(response))
            entry["response"] = self.responses[-1]
        if self.latency:
            self.clock.sleep(self.latency)
        return response

    def _fire(self, info: Info) -> List[Fault]:
        out = []
        for f in self.faults:
            if f.fired < f.times and f.when(info):
                f.fired += 1
                out.append(f)
        return out

    def _account(self, request: Dict[str, Any], t0: float) -> Dict[str, Any]:
        blocks = render(request)
        slots = _slots(blocks)
        seed = _hash(request["model"], _canon(request.get("output_config")))
        cum, hashes, total, h = [], [], 0, seed
        for b in blocks:
            total += self._tokens(b.text)
            h = _hash(h, b.ident)
            cum.append(total)
            hashes.append(h)
        breakpoints = [i for i, b in enumerate(blocks) if b.breakpoint]
        hit = -1
        for bp in breakpoints:
            for i in range(bp, -1, -1):
                if slots[bp] - slots[i] >= self.lookback:
                    break
                entry = self.entries.get(hashes[i])
                if entry is not None and entry[1] > t0 and entry[0] == cum[i]:
                    hit = max(hit, i)
                    break
        read = cum[hit] if hit >= 0 else 0
        if hit >= 0:
            self.entries[hashes[hit]] = (cum[hit], t0 + self.ttl)
        writable = [i for i in breakpoints if i > hit and cum[i] >= self.min_cache_tokens and cum[i] > 0]
        for i in writable:
            self.entries[hashes[i]] = (cum[i], t0 + self.ttl)
        end = cum[writable[-1]] if writable else read
        usage: Dict[str, Any] = {
            "input_tokens": total - end,
            "cache_creation_input_tokens": end - read,
            "cache_read_input_tokens": read,
            "output_tokens": 0,
            "service_tier": "standard",
        }
        if self.breakdown:
            usage["cache_creation"] = {"ephemeral_5m_input_tokens": end - read,
                                       "ephemeral_1h_input_tokens": 0}
        return usage

    def expire_all(self) -> None:
        with self._lock:
            self.entries.clear()

    # -- the scripted model

    def _info(self, request: Dict[str, Any]) -> Info:
        messages = request.get("messages") or []
        nonce = path = question = None
        later = None
        purpose = "other"
        if len(messages) == 1 and messages[0].get("content") == WARMUP_TEXT:
            purpose = "warmup"
        for m in messages:
            if m.get("role") == "user" and isinstance(m.get("content"), str):
                match = _REQ.match(m["content"])
                if match:
                    if match.group(2) is None:
                        nonce = match.group(1)
                        path, question = _question(m["content"])
                        later = None
                        purpose = "lookup"
                    else:
                        later = int(match.group(2))
                        purpose = "later"
        calls = sum(1 for m in messages if m.get("role") == "assistant")
        return Info(request["model"], purpose, nonce, path, question, calls, later,
                    int(request["max_tokens"]))

    def _model(self, request: Dict[str, Any], info: Info,
               kinds: set) -> Tuple[List[Dict[str, Any]], str, int]:
        max_tokens = int(request["max_tokens"])
        if max_tokens == 0:
            return [], "max_tokens", 0
        nonce = info.nonce or "none"
        turn = info.call
        think = {"type": "thinking", "thinking": "",
                 "signature": "sig" + hashlib.sha256(f"{nonce}|{turn}".encode()).hexdigest()[:40]}
        if "refusal" in kinds:
            return [], "refusal", min(5, max_tokens)
        if "max_tokens" in kinds:
            return [think, {"type": "text", "text": "The answer is"}], "max_tokens", max_tokens
        if "unexpected_stop" in kinds:
            return [think, {"type": "text", "text": "Pausing."}], "pause_turn", min(10, max_tokens)
        family = _family(request)
        calls: List[Tuple[str, Dict[str, Any]]] = []
        text = None
        if info.purpose == "lookup" and family:
            calls, text = self._lookup(request, info, family, kinds)
        elif info.purpose == "later" and family and "later_tool" in kinds:
            calls = [self._first_tool(family, info)]
        if info.purpose == "later" and not calls:
            text = f"Done: request {info.later} handled."
        if not calls and text is None:
            text = "OK."
        if calls:
            if "unknown_tool" in kinds:
                calls = [("delete_file", {"path": info.path})]
            if "malformed" in kinds:
                calls = [(calls[0][0], _malformed(calls[0][0], info.path))]
            if "wrong_path" in kinds:
                calls = [(calls[0][0], {**calls[0][1], "path": "elsewhere/other.md"})]
            blocks = [think] + [
                {"type": "tool_use",
                 "id": "toolu_" + hashlib.sha256(f"{nonce}|{turn}|{i}".encode()).hexdigest()[:24],
                 "name": name, "input": args} for i, (name, args) in enumerate(calls)]
            out = self.out_tool
            stop = "tool_use"
        else:
            blocks = [think, {"type": "text", "text": text}]
            out = self.out_answer if info.purpose == "lookup" else self.out_later
            stop = "end_turn"
        if out > max_tokens:
            return [think, {"type": "text", "text": "Cut"}], "max_tokens", max_tokens
        return blocks, stop, out

    def _first_tool(self, family: str, info: Info) -> Tuple[str, Dict[str, Any]]:
        q = info.question or "question"
        if family == "read":
            return "read_file", {"path": info.path, "query": q}
        if family == "grep":
            return "grep", {"path": info.path, "pattern": _longest_word(q)}
        return "excerpt_index", {"path": info.path, "query": q}

    def _lookup(self, request: Dict[str, Any], info: Info, family: str,
                kinds: set) -> Tuple[List[Tuple[str, Dict[str, Any]]], Optional[str]]:
        messages = request["messages"]
        start = max(i for i, m in enumerate(messages)
                    if m.get("role") == "user" and isinstance(m.get("content"), str))
        step = sum(1 for m in messages[start:] if m.get("role") == "assistant")
        last = _last_result(messages)
        if "loop" in kinds:
            return [self._first_tool(family, info)], None
        if step == 0:
            first = self._first_tool(family, info)
            if "parallel" in kinds:
                second = {"read": ("read_more", {"path": info.path}),
                          "grep": ("grep", {"path": info.path, "pattern": "the"}),
                          "index": ("excerpt_index", {"path": info.path})}[family]
                return [first, second], None
            return [first], None
        if step == 1:
            if family == "read":
                if not last.startswith("[whole file") and _unit(info.nonce or "", "follow") < self.follow_up:
                    return [("read_more", {"path": info.path})], None
            elif family == "grep":
                m = re.search(r"^(\d+): ", last, re.M)
                if m:
                    n = int(m.group(1))
                    return [("read_lines", {"path": info.path, "start": max(1, n - 10),
                                            "end": n + 10})], None
            else:
                rows = [r for r in last.split("\n") if "|" in r]
                ids = [r.split("|")[0] for r in rows if r.endswith("|*")] or [r.split("|")[0] for r in rows[:1]]
                if ids:
                    return [("excerpt_resolve", {"path": info.path, "ids": ids})], None
        return [], _answer(request, info)


def _malformed(name: str, path: Optional[str]) -> Dict[str, Any]:
    """An input that the tool must refuse."""
    return {"read_file": {"path": path}, "read_more": {}, "grep": {"path": path},
            "read_lines": {"path": path, "start": "one", "end": 3},
            "excerpt_index": {"path": path, "query": 7},
            "excerpt_resolve": {"path": path, "ids": "s1"}}.get(name, {})


def _family(request: Dict[str, Any]) -> Optional[str]:
    names = {t.get("name") for t in request.get("tools") or []}
    if "read_file" in names:
        return "read"
    if "grep" in names:
        return "grep"
    if "excerpt_index" in names:
        return "index"
    return None


def _question(text: str) -> Tuple[Optional[str], Optional[str]]:
    path = question = None
    for line in text.split("\n"):
        if line.startswith("File: ") and path is None:
            path = line[len("File: "):]
        elif line.startswith("Question: ") and question is None:
            question = line[len("Question: "):]
    return path, question


def _longest_word(text: str) -> str:
    words = _WORD.findall(text)
    return max(words, key=len) if words else "the"


def _last_result(messages: List[Dict[str, Any]]) -> str:
    if not messages:
        return ""
    content = messages[-1].get("content")
    if isinstance(content, list):
        for b in content:
            if isinstance(b, dict) and b.get("type") == "tool_result":
                return block_text(b)
    return ""


def _answer(request: Dict[str, Any], info: Info) -> str:
    first = request["messages"][0].get("content")
    options = isinstance(first, str) and "\nOptions:\n" in first
    u = _unit(info.nonce or "", "answer")
    if options:
        final = "ABCD"[int(u * 4)]
    else:
        final = ("Yes", "No", "Unanswerable", "The method described in the file")[int(u * 4)]
    return f"Based on what I read in the file.\nFinal answer: {final}"
