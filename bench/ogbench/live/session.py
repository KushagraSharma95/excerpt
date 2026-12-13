"""One live session: the question, the tool loop, the answer, then the later turns.

The protocol is fixed (see the brief and README): every request has the same
model, system, tools and output_config within a block and family; history is
append-only and the assistant content is replayed exactly as returned. The
runner provides `ctx` (sending, journaling, the prefix state); this module
decides what to send and when the session ends.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .. import datasets, tokens
from ..readers import Prepared
from . import prompts
from .client import Response
from .meter import Metered
from .prepare import Session
from .tools import BUDGET_ERROR, Result, Workspace

LATER_TOOL_ROUNDS = 2  # tool-result messages allowed in one later turn
OVER_CAP_CALLS = 2  # model calls that still call tools after the cap before the session ends
TURN_MARGIN = 64  # tokens of message framing allowed for in a prompt bound
BLOCK_MARGIN = 32  # tokens of framing per content block


class SessionStop(Exception):
    """End the session now with `status` (error or budget)."""

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


class ColdStart(Exception):
    pass


@dataclass
class Outcome:
    session: str
    status: str
    attempt: int
    calls: int = 0
    usd: float = 0.0
    error: Optional[str] = None


def session_id(s: Session, attempt: int) -> str:
    return f"{s.block.name}/{s.dataset}/{s.qid}/{s.arm}/{s.repeat}/{attempt}"


def key_dict(s: Session, attempt: int) -> Dict[str, Any]:
    b = s.block
    return {"block": b.name, "model": b.model, "profile": b.profile, "context": b.context,
            "dataset": s.dataset, "split": s.split, "qid": s.qid, "doc_id": s.doc_id, "arm": s.arm,
            "family": s.family, "repeat": s.repeat, "attempt": attempt, "later": s.later}


def block_summary(content: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for b in content:
        t = b.get("type")
        if t == "text":
            out.append({"type": t, "chars": len(b.get("text") or "")})
        elif t == "thinking":
            out.append({"type": t, "chars": len(b.get("thinking") or "")})
        elif t == "tool_use":
            out.append({"type": t, "name": b.get("name")})
        else:
            out.append({"type": t})
    return out


def json_bytes(obj: object) -> int:
    return len(json.dumps(obj, ensure_ascii=False).encode("utf-8"))


def content_bound(content: object) -> int:
    """An upper bound, in tokens, of a message content: its JSON bytes plus framing per block."""
    blocks = len(content) if isinstance(content, list) else 1
    return json_bytes(content) + BLOCK_MARGIN * blocks + TURN_MARGIN


def _text(content: List[Dict[str, Any]]) -> str:
    return "\n".join(str(b.get("text") or "") for b in content if b.get("type") == "text")


def _judgement(j: datasets.Judgement) -> Dict[str, Any]:
    return {"hit": j.hit, "strict": j.strict, "any": j.any, "coverage": j.coverage}


@dataclass
class _State:
    calls: int = 0
    lookup_calls: int = 0
    tool_messages: int = 0  # lookup phase
    message_index: int = 0  # every tool-result message of the session
    later_done: int = 0
    later_tool_calls: int = 0
    usd: List[float] = field(default_factory=list)
    usd_lookup: List[float] = field(default_factory=list)
    first: Optional[List[str]] = None
    delivered: List[str] = field(default_factory=list)
    answer: str = ""
    prev_prompt: Optional[int] = None
    prev_output: int = 0


def run(ctx: Any, s: Session, attempt: int) -> Outcome:
    """Run one attempt of a session and journal it. Never raises for API or model trouble."""
    spec = ctx.spec
    sid = session_id(s, attempt)
    nonce = prompts.nonce(spec.name, prompts.key_text(s.block.name, s.dataset, s.qid, s.arm, s.repeat),
                          attempt)
    question = ctx.data.question(s)
    prepared, item = ctx.document(s)
    ctx.journal.write("session_start", session=sid, key=key_dict(s, attempt), nonce=nonce, path=s.path,
                      file_tokens_est=prepared.file_tokens)
    st = _State()
    status, error = "ok", None
    out = Outcome(sid, "ok", attempt)
    try:
        _lookup_and_later(ctx, s, sid, nonce, question, prepared, st, out)
    except _End as e:
        status = e.status
    except ColdStart:
        status = "cold_start"
    except SessionStop as e:
        status, error = e.status, e.message
    except Exception as e:  # a bug: end the session cleanly and say what happened
        status, error = "error", f"internal error: {type(e).__name__}: {e}"
    evidence = None
    if item is not None:
        first = "\n".join(st.first or [])
        evidence = {"first": _judgement(datasets.judge(item, first)),
                    "all": _judgement(datasets.judge(item, "\n".join(st.delivered)))}
    usd = math.fsum(st.usd)
    ctx.journal.write(
        "session_end", session=sid, key=key_dict(s, attempt), status=status, answer=st.answer,
        calls=st.calls, lookup_calls=st.lookup_calls, tool_messages=st.tool_messages,
        later_done=st.later_done, later_tool_calls=st.later_tool_calls, usd=usd,
        usd_lookup=math.fsum(st.usd_lookup), evidence=evidence,
        first_tokens_est=sum(tokens.count(t) for t in st.first or []),
        delivered_tokens_est=sum(tokens.count(t) for t in st.delivered), error=error)
    out.status, out.calls, out.usd, out.error = status, st.calls, usd, error
    return out


class _End(Exception):
    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


def _lookup_and_later(ctx: Any, s: Session, sid: str, nonce: str, question: datasets.Question,
                      prepared: Prepared, st: _State, out: Outcome) -> None:
    spec = ctx.spec
    b = s.block
    system = ctx.system(b.model, b.context)
    tools = ctx.tools(s.family)
    prefix = ctx.prefix_tokens(b.model, b.context, s.family)
    ws = Workspace(s.arm, s.path, prepared)
    messages: List[Dict[str, Any]] = [{"role": "user", "content": prompts.question_turn(nonce, s.path, question)}]

    def send(purpose: str, later_index: Optional[int], added: int) -> Tuple[Response, Metered]:
        if st.prev_prompt is None:
            bound = prefix + added
            expected = None
        else:
            bound = st.prev_prompt + st.prev_output + content_bound(messages[-2]["content"]) + added
            expected = st.prev_prompt
        request = {"model": b.model, "max_tokens": spec.max_tokens, "system": system, "tools": tools,
                   "messages": messages, "cache_control": {"type": "ephemeral"},
                   "output_config": {"effort": spec.effort}}
        resp, m, t0 = ctx.send(request, profile=b.profile, session=sid, purpose=purpose,
                               index=st.calls, later_index=later_index, prompt_bound=bound,
                               expected_read=expected)
        st.calls += 1
        st.usd.append(m.usd)
        if purpose == "lookup":
            st.lookup_calls += 1
            st.usd_lookup.append(m.usd)
        st.prev_prompt, st.prev_output = m.prompt_tokens, m.output_tokens
        if st.calls == 1:
            if m.cache_read * 2 < prefix:
                ctx.mark_cold(b.model, b.context, s.family)
                raise ColdStart()
            ctx.touch(b.model, b.context, s.family, t0)
        messages.append({"role": "assistant", "content": resp.content})
        return resp, m

    def tools_round(resp: Response, phase: str, later_index: Optional[int], cap_error: bool) -> None:
        uses = [x for x in resp.content if x.get("type") == "tool_use"]
        st.message_index += 1
        blocks = []
        texts = []
        for u in uses:
            if cap_error:
                r = Result(BUDGET_ERROR, True, {"reason": "tool cap"})
            else:
                r = ws.call(u.get("name"), u.get("input"))
            blocks.append(_result_block(u.get("id"), r))
            ctx.journal.write(
                "tool", session=sid, call_index=st.calls - 1, message_index=st.message_index,
                phase=phase, later_index=later_index, tool_use_id=u.get("id"), name=u.get("name"),
                input=u.get("input"), error=r.error, result_tokens_est=tokens.count(r.text),
                result_chars=len(r.text), result_sha256=hashlib.sha256(r.text.encode("utf-8")).hexdigest(),
                meta=r.meta)
            if phase == "lookup" and not r.error:
                texts.append(r.text)
        if phase == "lookup":
            if st.first is None:
                st.first = texts
            st.delivered += texts
        messages.append({"role": "user", "content": blocks})

    # the lookup phase
    over = 0
    added = content_bound(messages[0]["content"])
    while True:
        resp, _ = send("lookup", None, added)
        stop = resp.stop_reason
        if stop == "tool_use":
            if not any(x.get("type") == "tool_use" for x in resp.content):
                st.answer = _text(resp.content)
                raise _End("unexpected_stop")
            cap = st.tool_messages >= spec.tool_cap
            if cap:
                over += 1
                if over >= OVER_CAP_CALLS:
                    raise _End("tool_cap")
            tools_round(resp, "lookup", None, cap)
            st.tool_messages += 1
            added = content_bound(messages[-1]["content"])
            continue
        st.answer = _text(resp.content)
        if stop == "end_turn":
            break
        raise _End({"max_tokens": "truncated", "refusal": "refusal"}.get(stop or "", "unexpected_stop"))

    # the later turns
    for j in range(1, s.later + 1):
        messages.append({"role": "user", "content": prompts.later_turn(nonce, j)})
        added = content_bound(messages[-1]["content"])
        rounds = 0
        while True:
            resp, _ = send("later", j, added)
            stop = resp.stop_reason
            if stop == "tool_use" and any(x.get("type") == "tool_use" for x in resp.content):
                st.later_tool_calls += sum(1 for x in resp.content if x.get("type") == "tool_use")
                if rounds >= LATER_TOOL_ROUNDS:
                    raise _End("tool_cap")
                tools_round(resp, "later", j, False)
                rounds += 1
                added = content_bound(messages[-1]["content"])
                continue
            if stop == "end_turn":
                break
            raise _End({"max_tokens": "truncated", "refusal": "refusal"}.get(stop or "", "unexpected_stop"))
        st.later_done = j


def _result_block(tool_use_id: object, r: Result) -> Dict[str, Any]:
    block: Dict[str, Any] = {"type": "tool_result", "tool_use_id": tool_use_id, "content": r.text}
    if r.error:
        block["is_error"] = True
    return block
