"""The agent's output stream: identifier rules, a lenient parser and fail-closed guard decisions.

The stream is one JSON object per line (`--output-format stream-json
--verbose --include-partial-messages`). The parser never raises on odd
input: unknown lines are counted, and the runner keeps every line, redacted
and scrubbed, in a raw file. Accounting is lenient (a missing count is 0 and
sets a flag). Guarding is strict: a field that a guard needs, in a shape the
parser does not understand, is a stop, never a pass.

What the parser keeps is built field by field from whitelists: numbers,
booleans, fixed texts of its own, and names that pass `safe_name`.

Assumptions about the stream that a smoke run on the real tool should
confirm are marked UNVERIFIED.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from . import score
from .spec import (CALL_ALIASES, KNOWN_CALLS, PLUGIN_NAME, SERVER, TOLERATED_PLUGINS, TOLERATED_TOOLS, TOOL_NAMES,
                   UNLISTED, canonical, is_model)

REDACTED = "[redacted]"
WITHHELD = "[withheld]"
SCRUBBED = "[scrubbed]"
SYNTHETIC = "<synthetic>"  # the model name of a message the agent made up locally (an error text, say)
STOP_REASONS = ("api_key", "server_refused", "foreign_tool", "missing_tool", "foreign_server", "plugins_loaded",
                "wrong_model", "foreign_tool_call", "model_changed", "overage", "overage_enabled", "limit_reached",
                "no_init", "shape")
LIST_STOP = "init_missing"  # one more in cc-2: the init line lacks something that the lists name for the arm
LIMIT_ORDER = ("overage", "overage_enabled", "limit_reached", "shape")  # the first that applies is the stop
MAX_NESTING = 100

# Key rule: a key whose words match is redacted, whatever its value.
SENSITIVE_WORDS = frozenset(("email", "account", "organization", "organisation", "org", "user", "username", "login",
                             "password", "passwd", "secret", "authorization", "cookie", "credential", "credentials",
                             "token", "jwt", "scope"))
SENSITIVE_PAIRS = (("api", "key"), ("session", "key"), ("display", "name"), ("full", "name"), ("config", "directory"),
                   ("config", "dir"))
SENSITIVE_JOINED = frozenset(("emailaddress", "displayname", "fullname", "apikey", "accesstoken", "refreshtoken",
                              "sessionkey", "configdirectory"))
_SEPARATORS = re.compile(r"[_\-.\s]+")
_WORDS = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
_NAME = re.compile(r"[A-Za-z0-9_.:-]{1,80}")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")
_UUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
_LONG_RUN = re.compile(r"[A-Za-z0-9]{20,}")
_DIGIT = re.compile(r"[0-9]")
_SLUG = re.compile(r"[a-z_]{1,40}")
MCP_PREFIX = "mcp__"  # the start of the agent's name for a tool of an MCP server
# Names that protocol cc-2 writes in full: they are part of the agent's own code, not of the user's configuration.
_BUILT_IN_TOOL = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,63}")
_BUILT_IN_PLUGIN = re.compile(r"cc-plugin-[a-z0-9-]{1,48}")
_SCRUB = re.compile(_EMAIL.pattern + r"|\bsk-[A-Za-z0-9_-]{5,}|\beyJ[A-Za-z0-9_.+/=-]{5,}|(?i:\bbearer\s+\S+)")

# Usage fields kept from the stream (numbers only); anything else is dropped and counted.
USAGE_FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
USAGE_NESTED = {"cache_creation": ("ephemeral_5m_input_tokens", "ephemeral_1h_input_tokens"),
                "server_tool_use": ("web_search_requests", "web_fetch_requests")}
MODEL_USAGE_FIELDS = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens",
                      "webSearchRequests", "webFetchRequests", "costUSD", "contextWindow", "maxOutputTokens")
SIZES = ("contextWindow", "maxOutputTokens")  # those of them that count nothing
MODEL_SPLIT_FIELDS = ("cacheCreationEphemeral5mInputTokens", "cacheCreationEphemeral1hInputTokens")  # kept in cc-2
NAME_LISTS = ("skills", "agents", "slash_commands")  # lists of names in the init line that cc-2 keeps as one hash
SPLIT_KEYS = USAGE_NESTED["cache_creation"]
# Rate-limit fields kept, by normalised name; the same for each window of `unifiedWindows`.
LIMIT_FIELDS = {"status": "status", "ratelimittype": "rateLimitType", "resetsat": "resetsAt",
                "utilization": "utilization", "isusingoverage": "isUsingOverage", "overagestatus": "overageStatus",
                "overagedisabledreason": "overageDisabledReason", "surpassedthreshold": "surpassedThreshold"}


# ---------------------------------------------------------------- identifiers

def words(key: str) -> List[str]:
    """A key split into lower-case words at `_`, `-`, `.`, white space and case changes."""
    out: List[str] = []
    for part in _SEPARATORS.split(key):
        out += [w.lower() for w in _WORDS.findall(part)]
    return out


def sensitive(key: str) -> bool:
    """Whether the key rule redacts the value of `key` (see the module's word lists)."""
    ws = words(key)
    joined = "".join(ws)
    if joined == "apikeysource" or "tokens" in ws:
        return False
    if any(w in SENSITIVE_WORDS for w in ws) or any(a in ws and b in ws for a, b in SENSITIVE_PAIRS):
        return True
    return _SEPARATORS.sub("", key).lower() in SENSITIVE_JOINED or joined in SENSITIVE_JOINED


def safe_name(text: object, key: bool = False) -> str:
    """`text` itself when it is a plain short name that cannot be an identifier, else "[withheld]".

    A plain short name: a string of 1 to 80 characters from `[A-Za-z0-9_.:-]`
    with no e-mail address, no UUID, no run of 20 or more letters and digits,
    and (unless `key`: the name of a JSON key, whose value is never shown) no
    word of the key rule. For a key the long-run test applies only to runs
    that hold a digit, so a long key made of letters is shown.
    """
    if not isinstance(text, str) or not _NAME.fullmatch(text) or _EMAIL.search(text) or _UUID.search(text):
        return WITHHELD
    runs = [m.group() for m in _LONG_RUN.finditer(text)]
    if key:
        runs = [r for r in runs if _DIGIT.search(r)]
    if runs:
        return WITHHELD
    if key or not sensitive(text):
        return text
    return WITHHELD


def built_in_tool(name: object) -> bool:
    """Whether a tool name of the agent's init line can only be that of a built-in tool: a plain word of at most 64
    letters, digits and `_` that does not start with MCP_PREFIX."""
    return isinstance(name, str) and _BUILT_IN_TOOL.fullmatch(name) is not None and not name.startswith(MCP_PREFIX)


def built_in_plugin(name: object) -> bool:
    """Whether a plugin name of the agent's init line is that of a built-in plugin (`cc-plugin-...`)."""
    return isinstance(name, str) and _BUILT_IN_PLUGIN.fullmatch(name) is not None


def tool_name(name: object, own: Sequence[str] = ()) -> str:
    """A tool's name from the agent's init line as protocol cc-2 writes it: one of `own` and a built-in tool in full,
    any other through `safe_name`."""
    return name if isinstance(name, str) and (name in own or built_in_tool(name)) else safe_name(name)


def plugin_name(name: object) -> str:
    """A plugin's name from the agent's init line as protocol cc-2 writes it: the plugin under test and a built-in
    plugin in full, any other through `safe_name`."""
    return name if isinstance(name, str) and (name == PLUGIN_NAME or built_in_plugin(name)) else safe_name(name)


def listed_name(name: object, listed: Sequence[str]) -> Optional[str]:
    """The listed tool that a call means: the one of that name, else the one that the name is an alias of
    (CALL_ALIASES). None when neither is listed."""
    if not isinstance(name, str):
        return None
    return next((n for n in (name, CALL_ALIASES.get(name)) if n in listed), None)


def called_name(name: object) -> str:
    """The name of a called tool that the session does not list, as protocol cc-2 writes it: one of KNOWN_CALLS as it
    is, any other as UNLISTED, since the model can call a tool by any text."""
    return name if isinstance(name, str) and name in KNOWN_CALLS else UNLISTED


def init_names(init: dict) -> Dict[str, Optional[List[str]]]:
    """The sorted names in the lists NAME_LISTS of an init line, None for a list that is not there. An entry that is
    neither a name nor an object with a `name` stands as its JSON text."""
    def name(entry: object) -> str:
        entry = _plugin_name(entry)
        return entry if isinstance(entry, str) else json.dumps(entry, sort_keys=True, ensure_ascii=True)

    return {k: sorted(map(name, init[k])) if isinstance(init.get(k), list) else None for k in NAME_LISTS}


def names_digest(init: dict) -> str:
    """The SHA-256 of the canonical JSON of `init_names`: what tells whether two sessions have the same skills, agents
    and slash commands, without the names."""
    return digest(canonical(init_names(init)))


def home_dir() -> str:
    """The home directory as `~` stands for it, or "" when there is none worth replacing."""
    home = os.path.expanduser("~")
    return home.rstrip("/") if os.path.isabs(home) and home.rstrip("/") else ""


def scrub(text: str) -> str:
    """Free text with e-mail addresses, `sk-` and `eyJ` tokens and `Bearer ...` replaced by "[scrubbed]",
    and the home directory replaced by `~`. Best effort: other identifiers can pass."""
    out = _SCRUB.sub(SCRUBBED, text)
    home = home_dir()
    if home:
        out = re.sub(re.escape(home) + r"(?![A-Za-z0-9._-])", "~", out)
    return out


def redact(obj: Any) -> Any:
    """A deep copy of `obj` with the key rule and the value scrub applied.

    The value of a key that `sensitive` matches becomes "[redacted]",
    whatever its type, at any depth and inside lists; every other string,
    keys included, goes through `scrub`.
    """
    if isinstance(obj, dict):
        return {(scrub(k) if isinstance(k, str) else k): (REDACTED if isinstance(k, str) and sensitive(k)
                                                          else redact(v)) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [redact(v) for v in obj]
    if isinstance(obj, str):
        return scrub(obj)
    return obj


def slug(value: object) -> Optional[str]:
    """A short lower-case word made of letters and `_` as it is; any other value present is "other"."""
    if value is None:
        return None
    return value if isinstance(value, str) and _SLUG.fullmatch(value) else "other"


def _shown(value: object) -> str:
    """A value for a stop's detail: missing, a quoted safe name, or withheld."""
    if value is None:
        return "missing"
    return repr(safe_name(value)) if isinstance(value, str) else "a withheld value"


# ---------------------------------------------------------------- reading lines

def _nesting(obj: Any) -> int:
    """How deeply lists and objects nest in a parsed JSON value (iteratively, so any depth is safe)."""
    deepest, stack = 0, [(obj, 1)]
    while stack:
        value, depth = stack.pop()
        if isinstance(value, (dict, list)):
            deepest = max(deepest, depth)
            stack.extend((v, depth + 1) for v in (value.values() if isinstance(value, dict) else value))
    return deepest


def load(text: str) -> Tuple[Optional[dict], Set[str]]:
    """(the JSON object in `text` or None, marks).

    Numbers that are not finite (NaN, Infinity, an overflowing literal) are
    read as null with the mark `nonfinite_number`; an object that repeats a
    key gets the mark `duplicate_key`. Text that is not a JSON object, or
    nests deeper than MAX_NESTING, gives None.
    """
    marks: Set[str] = set()

    def constant(_name: str) -> None:
        marks.add("nonfinite_number")

    def number(literal: str) -> Optional[float]:
        value = float(literal)
        if math.isfinite(value):
            return value
        marks.add("nonfinite_number")
        return None

    def pairs(items: List[Tuple[str, Any]]) -> dict:
        obj = dict(items)
        if len(obj) != len(items):
            marks.add("duplicate_key")
        return obj

    try:
        obj = json.loads(text, parse_constant=constant, parse_float=number, object_pairs_hook=pairs)
    except (ValueError, RecursionError):
        return None, marks
    if not isinstance(obj, dict) or _nesting(obj) > MAX_NESTING:
        return None, marks
    return obj, marks


def raw_line(line: str) -> str:
    """The line to keep in the raw stream file: the object with `redact` applied, as ASCII JSON.

    A line that is not a JSON object is kept only as its length,
    `{"type":"_unparsed","chars":N}`, since its text could hold anything.
    """
    obj, _ = load(line)
    if obj is None:
        return json.dumps({"type": "_unparsed", "chars": len(line)})
    return json.dumps(redact(obj), ensure_ascii=True, separators=(",", ":"))


def json_type(value: object) -> str:
    """The JSON type of a value: str, int, float, bool, null, list or object."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    return {int: "int", float: "float", str: "str", list: "list", dict: "object"}.get(type(value), "other")


def key_types(obj: object, nested: bool, prefix: str = "", depth: int = 0) -> Dict[str, str]:
    """Key names of an object with the type of each value; with `nested`, names inside objects as `a.b`.

    Every name goes through `safe_name`; values are never kept.
    """
    out: Dict[str, str] = {}
    if not isinstance(obj, dict) or depth > MAX_NESTING:
        return out
    for k, v in obj.items():
        name = prefix + safe_name(k, key=True)
        out[name] = json_type(v)
        if nested and isinstance(v, dict):
            out.update(key_types(v, True, name + ".", depth + 1))
    return dict(sorted(out.items()))


# ---------------------------------------------------------------- rate limits

def _norm(key: object) -> str:
    return key.lower().replace("_", "").replace("-", "") if isinstance(key, str) else ""


def _as_object(value: object) -> Optional[dict]:
    """An object, or a string that holds a JSON object, as that object."""
    if isinstance(value, dict):
        return value
    return load(value)[0] if isinstance(value, str) else None


def _limit_objects(line: dict) -> Tuple[List[dict], bool]:
    """(the rate-limit objects of a line, whether a value under a rate-limit key could not be read).

    A rate-limit object is an object under a key whose normalised name
    contains `ratelimit` (a string holding a JSON object counts as that
    object), or an object with a key that normalises to `isusingoverage` or
    `overagestatus`. A null under such a key is absent.
    """
    found: List[dict] = []
    bad = False
    stack: List[Tuple[Any, int]] = [(line, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > 2 * MAX_NESTING:
            bad = True
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
        elif isinstance(value, dict):
            if any(_norm(k) in ("isusingoverage", "overagestatus") for k in value):
                found.append(value)
                continue
            for k, v in value.items():
                if "ratelimit" not in _norm(k):
                    stack.append((v, depth + 1))
                    continue
                for item in (v if isinstance(v, list) else [v]):
                    obj = _as_object(item)
                    if obj is not None:
                        found.append(obj)
                    elif item is not None:
                        bad = True
    return found, bad


def _truth(value: object) -> Optional[bool]:
    """True or False for a yes/no value (booleans, numbers, true/yes/1, false/no/0); None when not understood."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        v = value.strip().lower()
        if v in ("true", "yes", "1"):
            return True
        if v in ("false", "no", "0"):
            return False
    return None


def _limit_problems(info: dict) -> Set[str]:
    """The stop reasons a rate-limit object calls for, reading it at any depth (see LIMIT_ORDER)."""
    out: Set[str] = set()
    stack: List[Tuple[Any, int]] = [(info, 0)]
    while stack:
        value, depth = stack.pop()
        if depth > 2 * MAX_NESTING:
            out.add("shape")
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
        elif isinstance(value, dict):
            for k, v in value.items():
                n = _norm(k)
                if n in ("isusingoverage", "atlimit"):
                    truth = _truth(v)
                    if truth is None:
                        out.add("shape")
                    elif truth:
                        out.add("overage" if n == "isusingoverage" else "limit_reached")
                elif n == "overagestatus":
                    if not isinstance(v, str):
                        out.add("shape")
                    elif v.lower() != "rejected":
                        out.add("overage_enabled")
                elif n == "status":
                    if not isinstance(v, str):
                        out.add("shape")
                    elif not v.lower().startswith("allowed"):
                        out.add("limit_reached")
                inner = _as_object(v) if "ratelimit" in n and isinstance(v, str) else None
                stack.append((inner if inner is not None else v, depth + 1))
    return out


def _limit_fields(obj: dict) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in obj.items():
        name = LIMIT_FIELDS.get(_norm(k))
        if name == "overageDisabledReason":
            out[name] = slug(v)
        elif name is not None and (v is None or isinstance(v, bool) or
                                   (isinstance(v, (int, float)) and math.isfinite(v))):
            out[name] = v
        elif name is not None and isinstance(v, str):
            out[name] = safe_name(v)
    return dict(sorted(out.items()))


def limit_record(info: dict) -> Dict[str, Any]:
    """The whitelisted fields of a rate-limit object and of each of its `unifiedWindows`."""
    out = _limit_fields(info)
    for k, v in info.items():
        if _norm(k) == "unifiedwindows" and isinstance(v, dict):
            out["unifiedWindows"] = {safe_name(name): _limit_fields(w) for name, w in v.items()
                                     if isinstance(w, dict)}
    return out


def weekly_utilization(record: object) -> Optional[float]:
    """The weekly reading of a rate-limit record as `limit_record` keeps it: the largest numeric `utilization`
    among the entries of `unifiedWindows` whose name starts with `seven_day`; when there is none, the record's
    own `utilization` if its `rateLimitType` starts with `seven_day`; else None."""
    if not isinstance(record, dict):
        return None
    windows = record.get("unifiedWindows")
    values = [w.get("utilization") for name, w in windows.items()
              if isinstance(name, str) and name.startswith("seven_day") and isinstance(w, dict)] \
        if isinstance(windows, dict) else []
    values = [v for v in values if _number(v)]
    if values:
        return max(values)
    kind = record.get("rateLimitType")
    if isinstance(kind, str) and kind.startswith("seven_day") and _number(record.get("utilization")):
        return record["utilization"]
    return None


# ---------------------------------------------------------------- usage

def _number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _kept(obj: object, names: Sequence[str], nested: Dict[str, Sequence[str]]) -> Tuple[Dict[str, Any], int]:
    """(the numeric fields of `names` and of `nested` objects, how many other keys were dropped)."""
    if not isinstance(obj, dict):
        return {}, 0
    out: Dict[str, Any] = {}
    dropped = 0
    for k, v in obj.items():
        if k in names and _number(v):
            out[k] = v
        elif k in nested and isinstance(v, dict):
            out[k], n = _kept(v, nested[k], {})
            dropped += n
        else:
            dropped += 1
    return out, dropped


def _count(usage: dict, key: str, flags: Set[str]) -> int:
    """A usage count; a missing count is 0, an unreadable one is 0 with the flag `usage_unreadable`."""
    value = usage.get(key)
    if value is None:
        return 0
    if not _is_count(value):
        flags.add("usage_unreadable")
        return 0
    return value


def _is_count(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _input_side(usage: dict, flags: Set[str]) -> Tuple[int, int, int]:
    """(input, cache writes, cache reads) of a usage block."""
    return (_count(usage, "input_tokens", flags), _count(usage, "cache_creation_input_tokens", flags),
            _count(usage, "cache_read_input_tokens", flags))


def _split(usage: dict, write: int, flags: Set[str]) -> Tuple[int, int]:
    """(5-minute writes, 1-hour writes), with the convention of `live.meter.price`.

    Without a `cache_creation` split every write counts as a 5-minute write
    (flag `no_breakdown`); a split that does not add up to the total is
    flagged `creation_breakdown_mismatch` and the larger reading is kept.
    """
    split = usage.get("cache_creation")
    if not isinstance(split, dict):
        if write:
            flags.add("no_breakdown")
        return write, 0
    w5, w1 = (_count(split, k, flags) for k in SPLIT_KEYS)
    if w5 + w1 != write:
        flags.add("creation_breakdown_mismatch")
        w5 = max(w5, write - w1)
    return w5, w1


def _merged(start: dict, delta: dict, flags: Set[str]) -> dict:
    """The message_start usage with the input-side counts that message_delta repeats.

    Newer API versions repeat the input-side counts in message_delta. Of each
    pair the larger is kept, and the flag `delta_input_differs` is set when
    a pair differs.
    """
    merged = dict(start)
    for key in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
        if key in delta:
            a, b = _count(start, key, flags), _count(delta, key, flags)
            if a != b:
                flags.add("delta_input_differs")
            merged[key] = max(a, b)
    if isinstance(delta.get("cache_creation"), dict):
        old = start.get("cache_creation") if isinstance(start.get("cache_creation"), dict) else {}
        new = delta["cache_creation"]
        if any(_count(old, k, flags) != _count(new, k, flags) for k in SPLIT_KEYS):
            flags.add("delta_input_differs")
        merged["cache_creation"] = {k: max(_count(old, k, flags), _count(new, k, flags)) for k in SPLIT_KEYS}
    return merged


def usage_of(call: Dict[str, Any]) -> Dict[str, Any]:
    """A call's usage in the API's shape, for `live.meter.price`; no split when the call had none."""
    usage: Dict[str, Any] = {"input_tokens": call["input"], "output_tokens": call["output"],
                             "cache_creation_input_tokens": call["write"],
                             "cache_read_input_tokens": call["read"]}
    if "no_breakdown" not in call["flags"]:
        usage["cache_creation"] = dict(zip(SPLIT_KEYS, (call["write_5m"], call["write_1h"])))
    return usage


def _text_of(content: object) -> str:
    """The text of a tool result: a plain string, or every text part joined with a newline."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(str(p.get("text") or "") for p in content
                         if isinstance(p, dict) and p.get("type") == "text")
    return ""


def digest(text: str) -> str:
    """SHA-256 of a text's UTF-8 bytes (a lone surrogate is encoded as it stands, not refused)."""
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


# ---------------------------------------------------------------- the parser

@dataclass(frozen=True)
class Stop:
    """A guard decision: the runner kills the agent and ends the run."""

    reason: str
    detail: str


@dataclass(frozen=True)
class Expected:
    """What a session's stream may show: the names that the parser's guard compares with.

    The default is protocol cc-1 with the tolerated names of `spec`. In
    protocol cc-2 the names come from the lists file (`arms.expected`).
    Names are compared as the agent gave them, not as `safe_name` shows them:
    a name that a lists file can hold only as "[withheld]" matches nothing.

    `from_lists` marks protocol cc-2 as a whole. With it the model may call
    what the init line lists, the names of built-in tools and plugins are
    recorded in full (`tool_name`, `plugin_name`), a helper model matches by
    the start of its id, as the configured model does, and a subagent's call
    must run on the configured model or on a helper.

    `cycles` is for the arms whose agent can start a helper in the
    background. When the helper is done, the agent goes on in the same
    process: with one more init line, perhaps more calls, and one more result
    line. The parser then sums up over the result lines (`Parser._summed`),
    takes the answer from the right one (`Parser._answered`) and says when
    nothing is open any more (`Parser.unfinished`).
    """

    tools: Tuple[str, ...] = TOOL_NAMES + TOLERATED_TOOLS  # tools the init line may list
    own_tools: Tuple[str, ...] = TOOL_NAMES  # tools it must list
    servers: Tuple[str, ...] = (SERVER,)  # MCP servers it may list
    own_server: Optional[str] = SERVER  # the server that must be connected; None: the session has none of its own
    plugins: Tuple[str, ...] = TOLERATED_PLUGINS  # plugins it may list
    from_lists: bool = False  # protocol cc-2 (see above)
    flag_other_calls: bool = True  # a call of a tool that is not in `own_tools` sets `tolerated_tool_called`
    stop_unlisted: bool = True  # a call of a tool that is not listed is a stop; False: see `Parser._unlisted`
    cycles: bool = False  # the stream can hold several cycles (see above)
    names_sha256: Optional[str] = None  # `names_digest` of the lists' init line; another sets the flag `names_changed`


def shown(init: dict) -> Expected:
    """Expectations that an init line's own names meet, so that a parser with them checks everything else about the
    line but no name (`cc lists`)."""
    tools, plugins = init.get("tools"), init.get("plugins")
    servers, _ = _servers(init.get("mcp_servers"))
    return Expected(tools=tuple(tools) if isinstance(tools, list) else (), own_tools=(),
                    servers=tuple(n for n, _ in servers if isinstance(n, str)), own_server=None,
                    plugins=tuple(_plugin_name(p) for p in plugins) if isinstance(plugins, list) else (),
                    from_lists=True)


# What a stop says before the names it found: under cc-1, and when the names come from a lists file.
_SAYS = {
    "foreign_tool": ("tools outside the workspace", "tools outside the lists of this arm"),
    "missing_tool": ("workspace tools not listed", "tools of this arm not listed"),
    "foreign_server": ("MCP servers other than the workspace", "MCP servers outside the lists of this arm"),
    "foreign_tool_call": ("the model called a tool outside the workspace",
                          "the model called a tool that the init line does not list"),
}


@dataclass
class Parsed:
    """Everything the parser read from one session's stream, as whitelisted records.

    Three fields hold text of the session: `tool_uses` (the inputs),
    `answer_text` and `result_texts`. None of them goes into a session record
    or an export line, and `result_texts`, which the text measures read, is
    written nowhere.
    """

    init: Optional[Dict[str, Any]]
    calls: List[Dict[str, Any]]
    side: List[Dict[str, Any]]
    tool_uses: List[Dict[str, Any]]
    tool_results: List[Dict[str, Any]]
    answer_text: str
    result: Optional[Dict[str, Any]]
    retries: List[Dict[str, Any]]
    rate_limits: List[Dict[str, Any]]
    other: Dict[str, int]
    events: Dict[str, int]
    unparsed: int
    side_calls: int
    flags: List[str]
    identity: List[bool]
    stop: Optional[Stop]
    shape: Dict[str, Any]
    result_texts: List[str] = field(default_factory=list, repr=False)  # the text of each entry of `tool_results`
    listed: Tuple[str, ...] = ()  # the tools of the last init line, as the agent named them
    cycles: int = 0  # the number of result lines
    side_same: int = 0  # the side calls that ran on the session's own model
    answer_cycle: Optional[int] = None  # the result line that `answer_text` is from, counted from 1; None: from none


@dataclass
class _Call:
    """What the stream said about one model call."""

    start_usage: Optional[dict] = None  # from message_start
    delta_usage: dict = field(default_factory=dict)  # merged from every message_delta
    stop_reason: Optional[str] = None
    model: Optional[str] = None
    assistant_usages: List[dict] = field(default_factory=list)
    assistant_lines: int = 0
    tools: List[str] = field(default_factory=list)  # from assistant lines
    texts: Dict[Tuple[int, str], str] = field(default_factory=dict)  # (position, text): a block sent again is kept once
    thinking: int = 0
    stream_tools: List[str] = field(default_factory=list)  # from content_block_start events
    stream_texts: Dict[int, List[str]] = field(default_factory=dict)  # block index: pieces
    stream_thinking: int = 0


Key = Tuple[Optional[str], object]  # (parent tool use id or None, message id or the number of an id-less call)


class Parser:
    """Reads one session's stream line by line.

    `feed(line)` returns a Stop the first time a guard decision is made and
    None otherwise; `finish()` returns the Parsed record. Neither raises on
    odd input. Without `expected` the guard is that of protocol cc-1 with the
    tolerated tools and plugins given; with it, `expected` alone says what
    the session may show, and the two tolerated lists are not used.
    """

    def __init__(self, model: str, tolerated: Sequence[str] = TOLERATED_TOOLS, helper_models: Sequence[str] = (),
                 tolerated_plugins: Sequence[str] = TOLERATED_PLUGINS, expected: Optional[Expected] = None):
        self.model = model
        self.expected = expected if expected is not None else \
            Expected(tools=TOOL_NAMES + tuple(tolerated), plugins=tuple(tolerated_plugins))
        self.helper_models = tuple(helper_models)
        self.init: Optional[Dict[str, Any]] = None
        self.stop: Optional[Stop] = None
        self.flags: Set[str] = set()
        self.other: Dict[str, int] = {}
        self.events: Dict[str, int] = {}
        self.unparsed = 0
        self.result: Optional[Dict[str, Any]] = None
        self.result_text: Optional[str] = None
        self._answer_cycle: Optional[int] = None  # the result line, counted from 1, whose text that is, unless empty
        self._final = False  # that text holds a final answer line
        self.retries: List[Dict[str, Any]] = []
        self.rate_limits: List[Dict[str, Any]] = []
        self.tool_uses: List[Dict[str, Any]] = []
        self.tool_results: List[Dict[str, Any]] = []
        self.result_texts: List[str] = []
        self._listed: Tuple[str, ...] = ()  # the tools of the last init line, as the agent named them
        self.cycles = 0  # the result lines so far
        self._results: List[Dict[str, Any]] = []  # their records
        self._cycle_open = False  # an init line came after the last result line
        self._tasks_open = False  # the last `background_tasks_changed` line named a task
        self._foreign: Dict[str, str] = {}  # tool use id: shown name, of every call of an MCP tool that is not listed
        self._calls: Dict[Key, _Call] = {}
        self._order: List[Key] = []
        self._open: Dict[Optional[str], Key] = {}  # parent -> the call whose stream events are open
        self._alias: Dict[Key, Key] = {}
        self._started: Set[Tuple[Optional[str], str]] = set()  # (parent, message id) of every message_start
        self._uses: Set[Tuple[Optional[str], str]] = set()
        self._uuids: Set[str] = set()
        self._anonymous = 0
        self._ids_matched: Optional[bool] = None
        self._shape: Dict[str, Any] = {"lines": {}, "init_keys": None, "result_keys": None, "usage_keys": {},
                                       "rate_limit_keys": [], "init": None, "model_usage_models": []}

    def unfinished(self) -> bool:
        """Whether, after a result line, the agent has more to do: a cycle or a background task is still open. Always
        False when the stream has a single cycle (`Expected.cycles`)."""
        return self.expected.cycles and (self._cycle_open or self._tasks_open)

    # -- feeding

    def feed(self, line: str) -> Optional[Stop]:
        """Read one line. Returns a Stop the first time a guard decision is made, else None."""
        if not line.strip():
            return None
        obj, marks = load(line)
        found: Optional[Stop] = None
        if obj is None:
            self.unparsed += 1
            self._tally("_unreadable")
            if "overage" in line.lower():
                found = Stop("shape", "a line that is not a readable JSON object mentions overage")
        else:
            self.flags.update(marks - {"duplicate_key"})
            found = self._read(obj)
            if "duplicate_key" in marks:
                found = found or Stop("shape", "a line repeats a key")
        if found is not None and self.stop is None:
            self.stop = found
            return found
        return None

    def _tally(self, name: str) -> None:
        lines = self._shape["lines"]
        lines[name] = lines.get(name, 0) + 1

    def _read(self, obj: dict) -> Optional[Stop]:
        kind = obj.get("type")
        subtype = obj.get("subtype")
        # Line types are names of the stream's own vocabulary (`user` among them), so the word rule is off.
        name = f"{safe_name(kind, True)}/{safe_name(subtype, True)}" if isinstance(subtype, str) \
            else safe_name(str(kind), True)
        self._tally(name)
        found = self._rate_limits(obj)
        if kind in ("result", "assistant", "user", "stream_event") and self.init is None:
            found = found or Stop("no_init", f"a {kind} line came before the init line")
        if kind == "system" and subtype == "init":
            found = found or self._init(obj)
        elif kind == "assistant":
            found = found or self._assistant(obj)
        elif kind == "stream_event":
            found = found or self._event(obj)
        elif kind == "user":
            worked = self._user(obj)
            found = found or worked
        elif kind == "result":
            found = found or self._result(obj)
        else:
            self.other[name] = self.other.get(name, 0) + 1
            if kind == "system" and subtype == "background_tasks_changed" and isinstance(obj.get("tasks"), list):
                self._tasks_open = bool(obj["tasks"])
            if kind == "system" and subtype == "api_retry":
                status = obj.get("error_status")
                self.retries.append({"attempt": obj.get("attempt") if _is_count(obj.get("attempt")) else None,
                                     "error_status": status if _is_count(status) else None,
                                     "error": slug(obj.get("error"))})
        return found

    def _rate_limits(self, obj: dict) -> Optional[Stop]:
        infos, bad = _limit_objects(obj)
        problems = {"shape"} if bad else set()
        for info in infos:
            self.rate_limits.append(limit_record(info))
            self._shape["rate_limit_keys"].append(key_types(info, True))
            problems |= _limit_problems(info)
        reason = next((r for r in LIMIT_ORDER if r in problems), None)
        details = {"overage": "the agent reports usage beyond the plan (isUsingOverage)",
                   "overage_enabled": "extra usage is switched on for the account (overageStatus is not rejected)",
                   "limit_reached": "the plan's usage limit is reached",
                   "shape": "rate-limit information in a shape the runner does not understand"}
        return Stop(reason, details[reason]) if reason else None

    # -- init

    def _init(self, obj: dict) -> Optional[Stop]:
        if self.init is not None:
            self.flags.add("init_repeated")
        self._cycle_open = True
        tools = obj.get("tools")
        tools_ok = isinstance(tools, list) and all(isinstance(t, str) for t in tools)
        servers, servers_ok = _servers(obj.get("mcp_servers"))
        plugins = obj.get("plugins")
        errors = obj.get("mcp_server_errors")
        init = {
            "model": safe_name(obj.get("model")),
            "tools": [self._tool(t) for t in tools] if isinstance(tools, list) else [],
            "mcp_servers": [{"name": safe_name(n), "status": None if s is None else safe_name(s)} for n, s in servers],
            "plugins": [self._plugin(p) for p in plugins] if isinstance(plugins, list) else [],
            "plugin_errors": _length(obj.get("plugin_errors")) or 0,
            "mcp_server_errors": [{"name": safe_name(e.get("name")), "type": safe_name(e.get("type"))}
                                  for e in (errors if isinstance(errors, list) else []) if isinstance(e, dict)],
            "permission_mode": safe_name(obj.get("permissionMode")),
            "api_key_source": safe_name(obj.get("apiKeySource")),
            "version": safe_name(obj.get("claude_code_version")),
            "slash_commands": _length(obj.get("slash_commands")),
            "skills": _length(obj.get("skills")),
            "agents": _length(obj.get("agents")),
        }
        if self.expected.from_lists:
            init["names_sha256"] = names_digest(obj)
            if self.expected.names_sha256 not in (None, init["names_sha256"]):
                self.flags.add("names_changed")
        if self.init is None:
            self.init = init
            self._shape["init_keys"] = key_types(obj, False)
            self._shape["init"] = {
                "model": init["model"], "apiKeySource": init["api_key_source"],
                "permissionMode": init["permission_mode"], "tools": init["tools"],
                "servers": [[s["name"], s["status"]] for s in init["mcp_servers"]],
                "plugins": _length(plugins), "agents": init["agents"], "skills": init["skills"],
                "slash_commands": init["slash_commands"], "version": init["version"]}
        want = self.expected
        workspace = [s for n, s in servers if n == want.own_server]
        if want.own_server is not None and (not workspace or any(s != "connected" for s in workspace)):
            self.flags.add("server_not_connected")
        if obj.get("permissionMode") != "dontAsk":
            self.flags.add("permission_mode_differs")
        source = obj.get("apiKeySource")
        if source != "none":
            return Stop("api_key", f"apiKeySource is {_shown(source)}, not 'none'")
        for e in errors if isinstance(errors, list) and want.own_server is not None else []:
            if isinstance(e, dict) and e.get("name") == want.own_server:
                return Stop("server_refused", f"the agent refused the tool server: {safe_name(e.get('type'))}")
        if not tools_ok:
            return Stop("shape", "the init line's tools are not a list of names")
        self._listed = tuple(tools)
        foreign = sorted({self._tool(t) for t in tools if t not in want.tools})
        if foreign:
            return self._names_stop("foreign_tool", foreign)
        missing = sorted(t for t in want.own_tools if t not in tools)
        if missing:
            return self._names_stop("missing_tool", missing)
        other = sorted({safe_name(n) for n, _ in servers if isinstance(n, str) and n not in want.servers})
        if other:
            return self._names_stop("foreign_server", other)
        if not servers_ok:
            return Stop("shape", "the init line's MCP servers are in a shape the runner does not understand")
        if not isinstance(plugins, list):
            return Stop("shape", "the init line's plugins are not a list")
        others = sorted({self._plugin(p) for p in plugins if _plugin_name(p) not in want.plugins})
        if others:
            return Stop("plugins_loaded", "plugins: " + ", ".join(others))
        model = obj.get("model")
        if not self._own(model):
            return Stop("wrong_model", f"the session runs model {_shown(model)}, not {self.model}")
        return self._missing(tools, [n for n, _ in servers], [_plugin_name(p) for p in plugins])

    def _tool(self, name: object) -> str:
        """The name of a listed tool as records and stops show it."""
        return tool_name(name, self.expected.own_tools) if self.expected.from_lists else safe_name(name)

    def _plugin(self, entry: object) -> str:
        """The name of a listed plugin as records and stops show it."""
        name = _plugin_name(entry)
        return plugin_name(name) if self.expected.from_lists else safe_name(name)

    # -- calls

    def _missing(self, tools: Sequence[object], servers: Sequence[object], plugins: Sequence[object]
                 ) -> Optional[Stop]:
        """The guard of cc-2 on what the init line lacks: a session shows all that the lists name for its arm."""
        want = self.expected
        if not want.from_lists:
            return None
        lacks = (("tools", sorted({self._tool(t) for t in want.tools if t not in tools})),
                 ("plugins", sorted({self._plugin(p) for p in want.plugins if p not in plugins})),
                 ("servers", sorted({safe_name(s) for s in want.servers if s not in servers})))
        said = "; ".join(f"{kind}: {', '.join(names)}" for kind, names in lacks if names)
        return Stop(LIST_STOP, f"in the lists of this arm and not in the init line: {said}") if said else None

    def _names_stop(self, reason: str, names: Sequence[str]) -> Stop:
        """A stop whose detail lists names (see `_SAYS`)."""
        return Stop(reason, _SAYS[reason][1 if self.expected.from_lists else 0] + ": " + ", ".join(names))

    def _may_call(self, name: object) -> bool:
        """Whether the session lets the model call a tool: in cc-1 one of its own and the tolerated tools, in cc-2
        one that the init line lists, where the arms of FILE_ARMS take an alias for the listed name."""
        want = self.expected
        if want.from_lists and not want.stop_unlisted:
            return listed_name(name, self._listed) is not None
        return name in (self._listed if want.from_lists else want.tools)

    def _called(self, name: object) -> str:
        """The name of a called tool as records show it: in cc-1 through `safe_name`; in cc-2 a listed tool by its
        listed name and any other as `called_name` writes it."""
        if not self.expected.from_lists:
            return safe_name(name)
        return self._tool(listed_name(name, self._listed)) if self._may_call(name) else called_name(name)

    def _tool_blocks(self, blocks: object) -> Optional[Stop]:
        """The guard on tool calls: every block whose type ends in `tool_use` names a tool the session may call,
        which is one of its own tools, a tolerated one (cc-1) or one that the init line lists (cc-2). In cc-2 a block
        of another type than `tool_use` is a stop whatever it names: such a tool has run at the vendor's side."""
        for b in blocks if isinstance(blocks, list) else []:
            if not isinstance(b, dict) or not isinstance(b.get("type"), str) or not b["type"].endswith("tool_use"):
                continue
            name = b.get("name")
            if self.expected.from_lists and b["type"] != "tool_use":
                return Stop("foreign_tool_call", "the model used a tool that runs at the vendor's side, in a block of "
                                                 f"the type {safe_name(b['type'])}: {self._called(name)}")
            if name in self.expected.own_tools:
                continue
            if self._may_call(name):
                if self.expected.flag_other_calls:
                    self.flags.add("tolerated_tool_called")
                continue
            if self.expected.stop_unlisted or not isinstance(name, str):
                return self._names_stop("foreign_tool_call", [self._called(name) if isinstance(name, str) and name
                                                              else "a tool without a name"])
            found = self._unlisted(name, b.get("id"))
            if found is not None:
                return found
        return None

    def _unlisted(self, name: str, tid: object) -> Optional[Stop]:
        """A call of a tool that the session does not list, in the arms where that alone is no stop.

        The model can call any name; a name that does not exist gets an error
        for an answer, which is worth the flag `unlisted_tool_call`. A tool of
        an MCP server that the session did not show is another matter: its call
        is kept by its id, and `_worked` stops the run when it is answered. An
        id that cannot be read leaves nothing to follow, so it is a stop.
        """
        self.flags.add("unlisted_tool_call")
        if not name.startswith(MCP_PREFIX):
            return None
        if not isinstance(tid, str):
            return Stop("shape", "a call of an MCP tool that the init line does not list has no id")
        self._foreign[tid] = called_name(name)
        return None

    def _worked(self, blocks: object) -> Optional[Stop]:
        """The guard on tool results: a block whose type ends in `tool_result` and that is no error answers no call
        that `_unlisted` keeps. While one is kept, a result must say which call it answers."""
        for b in blocks if self._foreign and isinstance(blocks, list) else []:
            if not isinstance(b, dict) or not isinstance(b.get("type"), str) or not b["type"].endswith("tool_result") \
                    or b.get("is_error") is True:
                continue
            tid = b.get("tool_use_id")
            if not isinstance(tid, str):
                return Stop("shape", "a tool result that does not say which call it answers came after a call of an "
                                     "MCP tool that the init line does not list")
            if tid in self._foreign:
                return Stop("foreign_tool_call", "a tool that the init line does not list has worked: "
                                                 + self._foreign[tid])
        return None

    def _own(self, model: object) -> bool:
        """Whether a name is that of the session's own model: in cc-1 when it starts with its id, in cc-2 by
        `spec.is_model`."""
        if self.expected.from_lists:
            return is_model(model, self.model)
        return isinstance(model, str) and model.startswith(self.model)

    def _model_stop(self, model: object) -> Optional[Stop]:
        if self._own(model):
            return None
        return Stop("model_changed", f"a call of the main loop ran on model {_shown(model)}, not {self.model}")

    def _helper(self, model: object) -> bool:
        """Whether a model is a helper of the configuration: its id is named there or, in cc-2, is one that is, with
        a suffix (the agent reports ids with a date at the end)."""
        return model in self.helper_models or \
            (self.expected.from_lists and any(is_model(model, h) for h in self.helper_models))

    def _counted_as(self, model: object) -> Optional[str]:
        """The id under which cc-2 counts a model: the session's own when the name is that with or without a suffix
        (`spec.is_model`), else the longest entry of the helper models of which this is true, else None."""
        if self._own(model):
            return self.model
        return max((h for h in self.helper_models if is_model(model, h)), key=len, default=None)

    def _model_name(self, model: Optional[str]) -> Optional[str]:
        """A call's model as records show it: through `safe_name`. In cc-2 a name that fails there stands as
        `_counted_as` has it, so that a suffix does not leave a call without a price."""
        shown = None if model is None else safe_name(model)
        return self._counted_as(model) or shown if shown == WITHHELD and self.expected.from_lists else shown

    def _side_stop(self, model: object) -> Optional[Stop]:
        """In cc-2, the guard on a subagent's call. In cc-1 only the result line tells of another model there."""
        if not self.expected.from_lists or self._helper(model) or self._own(model):
            return None
        return Stop("model_changed", f"a subagent's call ran on model {_shown(model)}, which is neither {self.model} "
                                     "nor a helper model of the configuration")

    def _key(self, parent: Optional[str], mid: object, assistant: bool) -> Key:
        """The key of a call, opening it in order on first sight.

        An assistant line without an id, or with an id never seen, that comes
        while a call opened by an id-less message_start is open belongs to
        that call.
        """
        open_key = self._open.get(parent)
        if not isinstance(mid, str) or not mid:
            self.flags.add("message_without_id")
            if assistant and open_key is not None:
                return open_key
            self._anonymous += 1
            key: Key = (parent, self._anonymous)
        else:
            key = self._alias.get((parent, mid), (parent, mid))
            if key not in self._calls and assistant and open_key is not None and isinstance(open_key[1], int):
                self._alias[key] = open_key
                return open_key
        if key not in self._calls:
            self._calls[key] = _Call()
            self._order.append(key)
        return key

    def _event(self, obj: dict) -> Optional[Stop]:
        event = obj.get("event")
        if not isinstance(event, dict):
            self.other["stream_event/?"] = self.other.get("stream_event/?", 0) + 1
            return None
        etype = event.get("type")
        name = safe_name(etype)
        self.events[name] = self.events.get(name, 0) + 1
        parent = obj.get("parent_tool_use_id")
        parent = None if parent is None else str(parent)
        block = event.get("content_block") if etype == "content_block_start" else None
        found = self._tool_blocks([block]) or self._worked([block])
        if etype == "message_start":
            message = event.get("message") if isinstance(event.get("message"), dict) else {}
            model = message.get("model")
            if model == SYNTHETIC:
                self.flags.add("synthetic_message")
                return found
            found = found or (self._model_stop(model) if parent is None else self._side_stop(model))
            key = self._key(parent, message.get("id"), False)
            if isinstance(message.get("id"), str):
                self._started.add((parent, message["id"]))
            self._open[parent] = key
            c = self._calls[key]
            c.start_usage = message.get("usage") if isinstance(message.get("usage"), dict) else {}
            c.model = model if isinstance(model, str) else c.model
            return found
        key = self._open.get(parent)
        if key is None:
            return found
        c = self._calls[key]
        index = event.get("index") if _is_count(event.get("index")) else -1
        if etype == "message_delta":
            usage = event.get("usage") if isinstance(event.get("usage"), dict) else {}
            if "output_tokens" in usage and not _is_count(usage["output_tokens"]):
                self.flags.add("usage_unreadable")
            c.delta_usage.update({k: v for k, v in usage.items() if k != "output_tokens" or _is_count(v)})
            delta = event.get("delta")
            if isinstance(delta, dict) and isinstance(delta.get("stop_reason"), str):
                c.stop_reason = delta["stop_reason"]
        elif etype == "content_block_start" and isinstance(block, dict):
            if isinstance(block.get("type"), str) and block["type"].endswith("tool_use"):
                c.stream_tools.append(self._called(block.get("name")))
            elif block.get("type") in ("thinking", "redacted_thinking"):
                c.stream_thinking += 1
            elif block.get("type") == "text":
                c.stream_texts[index] = [str(block.get("text") or "")]
        elif etype == "content_block_delta":
            delta = event.get("delta")
            if isinstance(delta, dict) and delta.get("type") == "text_delta":
                c.stream_texts.setdefault(index, []).append(str(delta.get("text") or ""))
        elif etype == "message_stop":
            self._open.pop(parent, None)
        return found

    def _assistant(self, obj: dict) -> Optional[Stop]:
        message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
        content = message.get("content")
        found = self._tool_blocks(content) or self._worked(content)
        uuid = obj.get("uuid")
        if isinstance(uuid, str):
            if uuid in self._uuids:
                return found  # the same line twice
            self._uuids.add(uuid)
        model = message.get("model")
        if model == SYNTHETIC:
            self.flags.add("synthetic_message")
            return found
        parent = obj.get("parent_tool_use_id")
        parent = None if parent is None else str(parent)
        found = found or (self._model_stop(model) if parent is None else self._side_stop(model))
        key = self._key(parent, message.get("id"), True)
        self._ids_matched = self._ids_matched is not False and (parent, message.get("id")) in self._started
        c = self._calls[key]
        c.assistant_lines += 1
        if isinstance(message.get("usage"), dict):
            c.assistant_usages.append(message["usage"])
        if c.model is None and isinstance(model, str):
            c.model = model
        if c.stop_reason is None and isinstance(message.get("stop_reason"), str):
            c.stop_reason = message["stop_reason"]
        for position, block in enumerate(content if isinstance(content, list) else []):
            if not isinstance(block, dict):
                continue
            btype = block.get("type")
            if btype == "text":
                text = str(block.get("text") or "")
                c.texts[(position, text)] = text
            elif isinstance(btype, str) and btype.endswith("tool_use"):
                tid = block.get("id")
                if isinstance(tid, str):
                    # In cc-2 a helper's call and one of the main loop are two calls, whatever their ids are.
                    use = (parent if self.expected.from_lists else None, tid)
                    if use in self._uses:
                        continue  # the same block sent again
                    self._uses.add(use)
                name = block.get("name")
                c.tools.append(self._called(name))
                if parent is None:
                    self.tool_uses.append({"id": tid, "name": name if isinstance(name, str) else None,
                                           "input": block.get("input")})
            elif btype in ("thinking", "redacted_thinking"):
                c.thinking += 1
        return found

    def _user(self, obj: dict) -> Optional[Stop]:
        """Keep the main loop's tool results; the guard on results reads those of a subagent too."""
        message = obj.get("message") if isinstance(obj.get("message"), dict) else {}
        content = message.get("content")
        found = self._worked(content)
        if obj.get("parent_tool_use_id") is not None:
            return found
        for block in content if isinstance(content, list) else []:
            if isinstance(block, dict) and block.get("type") == "tool_result":
                text = _text_of(block.get("content"))
                tid = block.get("tool_use_id")
                self.tool_results.append({"tool_use_id": tid if isinstance(tid, str) else None,
                                          "is_error": block.get("is_error") is True, "chars": len(text),
                                          "sha256": digest(text)})
                self.result_texts.append(text)
        return found

    def _result(self, obj: dict) -> Optional[Stop]:
        if self.result is not None:
            self.flags.add("result_repeated")
        self.cycles += 1
        self._cycle_open = False
        usage, dropped = _kept(obj.get("usage"), USAGE_FIELDS, USAGE_NESTED)
        models = obj.get("modelUsage") if isinstance(obj.get("modelUsage"), dict) else {}
        model_usage: Dict[str, Any] = {}
        for name, value in models.items() if not self.expected.from_lists else ():
            model_usage[safe_name(name)], n = _kept(value, MODEL_USAGE_FIELDS, {})
            dropped += n
        foreign: List[str] = []
        if self.expected.from_lists:
            model_usage, n, foreign = self._by_model(models)
            dropped += n
        denials, errors = obj.get("permission_denials"), obj.get("errors")
        self.result = {
            "subtype": safe_name(obj.get("subtype")) if obj.get("subtype") is not None else None,
            "is_error": obj.get("is_error") if isinstance(obj.get("is_error"), bool) else None,
            "num_turns": obj.get("num_turns") if _is_count(obj.get("num_turns")) else None,
            "duration_ms": obj.get("duration_ms") if _number(obj.get("duration_ms")) else None,
            "duration_api_ms": obj.get("duration_api_ms") if _number(obj.get("duration_api_ms")) else None,
            "total_cost_usd": obj.get("total_cost_usd") if _number(obj.get("total_cost_usd")) else None,
            "stop_reason": safe_name(obj.get("stop_reason")) if obj.get("stop_reason") is not None else None,
            "usage": usage, "model_usage": model_usage,
            "permission_denials": _length(denials) or 0, "errors": _length(errors) or 0,
            "usage_keys_dropped": dropped,
        }
        text = obj.get("result") if isinstance(obj.get("result"), str) else None
        if self.expected.from_lists:
            stats = obj.get("subagent_stats")
            spawned = stats.get("spawned") if isinstance(stats, dict) else None
            self._results.append(dict(self.result, spawned=spawned if _is_count(spawned) else None))
            self.result = self._combined()
        self._answered(text)
        self._shape["result_keys"] = key_types(obj, False)
        self._usage_keys(obj.get("usage"))
        self._shape["model_usage_models"] = sorted(model_usage)
        if obj.get("modelUsage") is not None and not isinstance(obj.get("modelUsage"), dict):
            return Stop("shape", "the result's modelUsage is not an object")
        for name in foreign if self.expected.from_lists else models:
            if self.expected.from_lists or not (
                    self._own(name) or name == SYNTHETIC or self._helper(name)):
                return Stop("model_changed", f"the result reports use of model {_shown(name)}, which is neither "
                            f"{self.model} nor a helper model of the configuration")
        return None

    def _by_model(self, models: Dict[str, Any]) -> Tuple[Dict[str, Any], int, List[str]]:
        """In cc-2, (the totals of a result line under the ids of `_counted_as`, how many keys were dropped, the
        names that belong to none of them).

        Several names of one id are added up; of `contextWindow` and `maxOutputTokens`, which count nothing, the
        largest stands. The flag `model_suffix` says that a name was the session's own model with something after
        it. SYNTHETIC, which is no model, is passed over when it counts nothing, whatever sizes it names.
        """
        out: Dict[str, Any] = {}
        dropped = 0
        foreign: List[str] = []
        for name, value in models.items():
            kept, n = _kept(value, MODEL_USAGE_FIELDS + MODEL_SPLIT_FIELDS, {})
            dropped += n
            of = self._counted_as(name)
            if of is None:
                if name != SYNTHETIC or any(v for k, v in kept.items() if k not in SIZES):
                    foreign.append(name)
                continue
            if of == self.model and name != of:
                self.flags.add("model_suffix")
            mine = out.setdefault(of, {})
            for k, v in kept.items():
                mine[k] = max(mine.get(k, 0), v) if k in SIZES else mine.get(k, 0) + v
        return out, dropped, foreign

    def _answered(self, text: Optional[str]) -> None:
        """Take a result line's text as the answer, or keep the one before it.

        In a stream of one cycle the last result line has the answer. With
        several, the agent can answer first and then only take note of what
        its helper reported, so the answer is the text of the last result line
        that holds a final answer line (`score.final_answer`), and without
        such a line the last text that is not empty.
        """
        there = text is not None and bool(text.strip())
        final = there and score.final_answer(text) is not None
        if self.expected.cycles and self.result_text is not None and not (final or there and not self._final):
            return
        self.result_text, self._final, self._answer_cycle = text, final, self.cycles if there else None

    def _combined(self) -> Dict[str, Any]:
        """One record for all result lines of a session of cc-2: the last one, or `_summed` in the arms with several
        cycles, with the totals of the line of `_most`."""
        out = self._summed() if self.expected.cycles else dict(self._results[-1])
        most = self._most()
        if most is not self._results[-1]:
            self.flags.add("totals_order")
        else:
            self.flags.discard("totals_order")
        out.update({k: most[k] for k in ("total_cost_usd", "model_usage", "spawned")})
        return out

    def _most(self) -> Dict[str, Any]:
        """The result line with the largest cost, the last of them when several have it; the last line of all when one
        has no cost. The cost and the totals per model count from the start of the process and only grow, so this line
        has the whole session, whatever order the lines came in."""
        lines = self._results
        if any(r["total_cost_usd"] is None for r in lines):
            return lines[-1]
        largest = max(r["total_cost_usd"] for r in lines)
        return [r for r in lines if r["total_cost_usd"] == largest][-1]

    def _summed(self) -> Dict[str, Any]:
        """One record for all result lines of a session with several cycles.

        Usage, turns and denials are of a cycle each and are added up. How the
        session ended is what the first line that is not a plain success says,
        else what the last one says. The rest is that of the last line.
        """
        lines = self._results
        out = dict(lines[-1])
        bad = next((r for r in lines if r["subtype"] != "success" or r["is_error"] is True), lines[-1])
        out.update({k: bad[k] for k in ("subtype", "is_error", "stop_reason", "errors")})
        turns = [r["num_turns"] for r in lines if r["num_turns"] is not None]
        out.update(num_turns=sum(turns) if turns else None,
                   permission_denials=sum(r["permission_denials"] for r in lines),
                   usage_keys_dropped=sum(r["usage_keys_dropped"] for r in lines), usage=_added(lines))
        return out

    def _usage_keys(self, usage: object) -> None:
        seen = self._shape["usage_keys"]
        for k, t in key_types(usage, True).items():
            seen[k] = t if seen.get(k, t) == t else "|".join(sorted(set(seen[k].split("|")) | {t}))

    # -- finishing

    def _build(self, c: _Call) -> Dict[str, Any]:
        flags: Set[str] = set()
        for u in [c.start_usage, c.delta_usage] + c.assistant_usages:
            self._usage_keys(u)
        if c.start_usage is not None:  # stream events: exact output from a message_delta
            usage = _merged(c.start_usage, c.delta_usage, flags)
            exact = _is_count(c.delta_usage.get("output_tokens"))
            output = _count(c.delta_usage if exact else c.start_usage, "output_tokens", flags)
            start = _input_side(c.start_usage, set())
            if any(_input_side(u, set()) != start for u in c.assistant_usages):
                flags.add("usage_mismatch")
            tools = c.tools if c.assistant_lines else c.stream_tools
        else:  # assistant lines only: the output count is a placeholder
            usage = c.assistant_usages[0] if c.assistant_usages else {}
            if not c.assistant_usages:
                flags.add("no_usage")
            output, exact = _count(usage, "output_tokens", flags), False
            tools = c.tools
        inp, write, read = _input_side(usage, flags)
        w5, w1 = _split(usage, write, flags)
        return {"input": inp, "write_5m": w5, "write_1h": w1, "write": write, "read": read, "output": output,
                "output_exact": exact, "stop_reason": None if c.stop_reason is None else safe_name(c.stop_reason),
                "model": self._model_name(c.model), "tools": list(tools),
                "text_chars": len(self._text(c)), "thinking_blocks": c.thinking if c.assistant_lines
                else c.stream_thinking, "flags": sorted(flags)}

    @staticmethod
    def _text(c: _Call) -> str:
        """A call's text: from its assistant lines when there are any, else from its stream events."""
        if c.assistant_lines:
            return "\n".join(c.texts.values())
        return "\n".join("".join(c.stream_texts[i]) for i in sorted(c.stream_texts))

    def finish(self) -> Parsed:
        """The Parsed record of everything fed so far."""
        main = [k for k in self._order if k[0] is None]
        side = [k for k in self._order if k[0] is not None]
        calls = [self._build(self._calls[k]) for k in main]
        side_calls = [self._build(self._calls[k]) for k in side]
        flags = set(self.flags)
        if self.expected.from_lists:  # how the stream ended: with a cycle, or a background task, still at work
            flags |= {name for name, there in (("cycle_open", self.cycles > 0 and self._cycle_open),
                                               ("task_open", self._tasks_open)) if there}
        for c in calls + side_calls:
            flags.update(c["flags"])
        identity = [calls[i]["read"] == calls[i - 1]["read"] + calls[i - 1]["write"] for i in range(1, len(calls))]
        if self.result_text is not None:
            answer = self.result_text
        else:
            answer = self._text(self._calls[main[-1]]) if main else ""
        kinds = {("unsplit" if "no_breakdown" in c["flags"] else "5m" if not c["write_1h"] else
                  "1h" if not c["write_5m"] else "both") for c in calls + side_calls if c["write"]}
        if {"5m", "1h"} <= kinds:
            kinds = (kinds - {"5m", "1h"}) | {"both"}
        # The tally of line types as [type, count] pairs sorted by type: as keys, a type such as `user` would
        # meet the journal's key rule.
        shape = dict(self._shape, lines=[[k, n] for k, n in sorted(self._shape["lines"].items())],
                     rate_limits=list(self.rate_limits), assistant_ids_matched=self._ids_matched,
                     exact_output_calls=sum(1 for c in calls if c["output_exact"]),
                     cache_writes="none" if not kinds else kinds.pop() if len(kinds) == 1 else "mixed")
        return Parsed(init=self.init, calls=calls, side=side_calls, tool_uses=list(self.tool_uses),
                      tool_results=list(self.tool_results), answer_text=answer, result=self.result,
                      retries=list(self.retries), rate_limits=list(self.rate_limits), other=dict(self.other),
                      events=dict(self.events), unparsed=self.unparsed, side_calls=len(side_calls),
                      flags=sorted(flags), identity=identity, stop=self.stop, shape=shape,
                      result_texts=list(self.result_texts), listed=self._listed, cycles=self.cycles,
                      answer_cycle=self._answer_cycle,
                      side_same=sum(1 for k in side if self._own(self._calls[k].model)))


def _added(lines: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """The kept `usage` of several result lines, number by number added up."""
    out: Dict[str, Any] = {}
    for r in lines:
        for k, v in r["usage"].items():
            if isinstance(v, dict):
                nested = out.setdefault(k, {})
                for name, n in v.items():
                    nested[name] = nested.get(name, 0) + n
            else:
                out[k] = out.get(k, 0) + v
    return out


def _servers(value: object) -> Tuple[List[Tuple[object, Optional[str]]], bool]:
    """((name, status) of every MCP server that can be named, whether the whole value has a known shape).

    Known shapes: a list of names or of objects with a string `name` and an
    optional string `status`; an object mapping a name to a status string or
    to such an object. A null status counts as absent.
    """
    out: List[Tuple[object, Optional[str]]] = []
    ok = isinstance(value, (list, dict))
    entries = value if isinstance(value, list) else list(value.items()) if isinstance(value, dict) else []
    for entry in entries:
        if isinstance(value, dict):
            name, info = entry
            status = info if isinstance(info, str) else info.get("status") if isinstance(info, dict) else 0
        elif isinstance(entry, str):
            name, status = entry, None
        elif isinstance(entry, dict) and "name" in entry:
            name, status = entry["name"], entry.get("status")
        else:
            ok = False
            continue
        if not isinstance(name, str):
            ok = False
            name = None
        if status is not None and not isinstance(status, str):
            ok = False
            status = None
        out.append((name, status))
    return out, ok


def _plugin_name(entry: object) -> object:
    """A plugin entry's name as the agent gave it (an object's `name`, or the entry itself)."""
    return entry.get("name") if isinstance(entry, dict) else entry


def _length(value: object) -> Optional[int]:
    return len(value) if isinstance(value, list) else None
