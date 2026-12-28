"""Reports on a run directory: status, a compact export, and a calibration summary.

All three read the journal (and `plan.json`, which the runner writes) and
build their output from whitelisted fields: numbers, booleans, the runner's
own names, document and question ids, and names that passed
`stream.safe_name`. None of them prints free text from a session; export
and calibrate print no path. Status and export also read runs of protocol
cc-2; calibrate refuses them.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from . import journal, lists, stream
from .spec import ARMS, FILE_ARMS, PROTOCOL_2, TOOL_NAMES

KINDS = ("input", "write_5m", "write_1h", "read", "output")
# The export fields that come from the study's tool server, which the arms of FILE_ARMS do not have.
SERVER_FIELDS = ("tools", "first_read", "fallback", "tool_tokens", "whole_by_end", "reads")


class ReportError(ValueError):
    """The run directory holds nothing to report on."""


def _read(run_dir: Path) -> Tuple[List[Dict[str, Any]], List[str]]:
    run_dir = Path(run_dir)
    if not (run_dir / journal.JOURNAL).exists():
        raise ReportError(f"no journal in {run_dir}")
    return journal.read(run_dir)


def _plan(run_dir: Path) -> Optional[Dict[str, Any]]:
    """The plan the runner wrote, or None when the run stopped before writing it."""
    path = Path(run_dir) / "plan.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise ReportError(f"{path} is not valid JSON") from None


def _sessions(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [r for r in records if r.get("type") == "session" and isinstance(r.get("key"), dict)]


def _count(values: List[Any]) -> Dict[str, int]:
    """How often each value (as text) occurs, in the order of first appearance."""
    out: Dict[str, int] = {}
    for v in values:
        out[str(v)] = out.get(str(v), 0) + 1
    return out


def final_sessions(records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The final record of every planned session (the first one marked final, as `journal.state` reads it), by n."""
    out: Dict[Tuple[Any, Any], Dict[str, Any]] = {}
    for r in _sessions(records):
        if r.get("final") is True:
            out.setdefault((r["key"].get("qid"), r["key"].get("arm")), r)
    return sorted(out.values(), key=lambda r: r.get("n", 0))


def _calls(r: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [c for c in r.get("calls") or [] if isinstance(c, dict)]


def _kind(start: Dict[str, Any]) -> Optional[str]:
    """The kind of agent of a run_start record; journals without the field are read from the command's shape."""
    if start.get("agent") in ("claude", "stand-in"):
        return start["agent"]
    cmd = (start.get("config") or {}).get("claude_cmd")
    return None if not isinstance(cmd, list) else "stand-in" if len(cmd) == 5 else "claude"


def agents(records: List[Dict[str, Any]]) -> List[Optional[str]]:
    """The kind of agent of every run_start record, in order."""
    return [_kind(r) for r in records if r.get("type") == "run_start"]


def status(run_dir: Path) -> Dict[str, Any]:
    """Progress of a run: counts by status and arm, tokens by kind, price, the last rate-limit reading.

    Final sessions are counted by status and arm; tokens and price add up
    every attempt, since every attempt was spent. The price's `usd` is the
    run's spend as the spending ceiling counts it (`journal.spend`).
    `weekly_utilization` is the weekly reading of the last rate-limit
    record (`stream.weekly_utilization`), or "none" when it has none.
    `complete` is true when every planned session is final. The warm-ups of a
    cc-2 run were spent as well: tokens, price and the last reading include
    them, and `warmups` counts them by status.
    """
    records, notes = _read(run_dir)
    plan = _plan(run_dir)
    attempts = _sessions(records)
    warmups = _count([r.get("status") for r in records if r.get("type") == "warmup"])
    spent = [r for r in records if r.get("type") == "warmup"
             or (r.get("type") == "session" and isinstance(r.get("key"), dict))]
    finals = final_sessions(records)
    by_status: Dict[str, Dict[str, int]] = {}
    for r in finals:
        arms = by_status.setdefault(str(r.get("status")), {})
        arms[str(r["key"].get("arm"))] = arms.get(str(r["key"].get("arm")), 0) + 1
    tokens = {k: sum(int(c.get(k) or 0) for r in spent for c in _calls(r)) for k in KINDS}
    priced = [r["price"] for r in spent if isinstance(r.get("price"), dict)]
    rate = next((r["rate_limits"][-1] for r in reversed(spent) if r.get("rate_limits")), None)
    weekly = stream.weekly_utilization(rate)
    stops = [r for r in records if r.get("type") == "run_stop"]
    planned = len(plan["sessions"]) if plan else None
    pending = journal.pending_stop(records)
    kinds = agents(records)
    return {
        "agent": kinds[-1] if kinds else None,
        "planned": planned, "final": len(finals), "complete": planned is not None and len(finals) == planned,
        "by_status": by_status, "attempts": _count([r.get("status") for r in attempts]),
        **({"warmups": warmups} if warmups else {}), "tokens": tokens,
        "price": {"usd": journal.spend(records), "units": sum(p.get("units") or 0 for p in priced),
                  "attempts_without_price": len(spent) - len(priced)},
        "last_rate_limit": rate, "weekly_utilization": "none" if weekly is None else weekly,
        "last_stop": {k: stops[-1].get(k) for k in ("reason", "detail", "ts", "needs_ack")} if stops else None,
        "needs_ack": pending["reason"] if pending else None,
        "agent_group": journal.agent_group(run_dir),
        "notes": notes,
    }


def _round(value: object, digits: int) -> object:
    return round(value, digits) if isinstance(value, float) else value


def export_record(r: Dict[str, Any], agent: Optional[str] = None, manifest: Optional[str] = None) -> Dict[str, Any]:
    """The compact form of one final session (see the README for the fields); `manifest` is the
    `manifest_sha256` of the invocation that ran it."""
    first = r.get("first_read")
    judged = (first or {}).get("judgement") or {}
    tool_calls = [t for t in r.get("tool_calls") or [] if isinstance(t, dict)]
    result = r.get("result") or {}
    answer = r.get("answer") or {}
    price = r.get("price") or {}
    all_reads = r.get("all_reads") if isinstance(r.get("all_reads"), dict) else {}
    return {
        "n": r.get("n"), "agent": agent, "qid": r["key"].get("qid"), "arm": r["key"].get("arm"),
        "stratum": r.get("stratum"),
        "status": r.get("status"), "flags": r.get("flags") or [],
        "calls": [[c.get(k) for k in KINDS] for c in _calls(r)], "identity": r.get("identity") or [],
        "tools": [t.get("tool") for t in tool_calls],
        "first_read": None if first is None else {
            "whole": first.get("whole"), "hit": judged.get("hit"), "strict": judged.get("strict"),
            "any": judged.get("any"), "coverage": _round(judged.get("coverage"), 4)},
        "fallback": r.get("fallback"), "tool_tokens": [t.get("tokens") for t in tool_calls],
        "f1_final": _round(answer.get("f1_final"), 4), "f1_full": _round(answer.get("f1_full"), 4),
        "has_final": answer.get("has_final"), "num_turns": result.get("num_turns"),
        "total_cost_usd": result.get("total_cost_usd"), "usd": _round(price.get("usd"), 8),
        "wall_s": r.get("wall_s"), "units": price.get("units"), "side": r.get("side_calls"),
        "whole_by_end": all_reads.get("whole"), "reads": sum(1 for t in tool_calls if not t.get("error")),
        "manifest_sha256": manifest,
    }


def _rounded(value: Any, digits: int) -> Any:
    """A JSON value with every float in it rounded."""
    if isinstance(value, dict):
        return {k: _rounded(v, digits) for k, v in value.items()}
    if isinstance(value, list):
        return [_rounded(v, digits) for v in value]
    return _round(value, digits)


def _side_prompts(side: List[Dict[str, Any]]) -> List[List[Any]]:
    """[model, its longest prompt in tokens] per model of a session's helpers, by name."""
    longest: Dict[Any, int] = {}
    for c in side:
        longest[c.get("model")] = max(longest.get(c.get("model"), 0), c["input"] + c["write"] + c["read"])
    return [[model, n] for model, n in sorted(longest.items(), key=lambda t: str(t[0]))]


def export_record_2(r: Dict[str, Any], agent: Optional[str], start: Dict[str, Any]) -> Dict[str, Any]:
    """The compact form of one final session of protocol cc-2, given the `run_start` of the invocation that ran it.

    The fields of `export_record`, those of SERVER_FIELDS null in the arms
    of FILE_ARMS, and then `protocol`, the record's block `received` with
    shares to six digits, `denials`, `init` (`lists.names_sha256` of what the
    session showed), `version` (of the agent), `lists_sha256`,
    `plugin_sha256`, `plan_sha256`, `cycles` (result lines),
    `answer_cycle` (the result line that the answer is from, counted from 1,
    null when none has a text), `side_same`
    (helpers' calls on the session's model), `side_prompt` (the longest
    prompt of a helper's call in tokens, null without one), `side_prompts`
    ([model, its longest such prompt] per model of the helpers' calls),
    `spawned` (the agent's own count of the helpers it started, helpers of
    helpers included, null when no result line has one), `side_usd`
    ([model, USD] per side call from its placeholder counts, null for a model
    without a price), `models` (`cost.totals` of the result line that has the
    session's totals, `stream.Parser._most`) and
    `log_end_hit` (whether all reads together held the evidence by the
    study server's log).
    """
    out = export_record(r, agent)
    if out["arm"] in FILE_ARMS:
        out.update(dict.fromkeys(SERVER_FIELDS))
    init, end = r.get("init"), (r.get("all_reads") or {}).get("judgement") or {}
    prompts = _side_prompts(r.get("side") or [])
    out.update(
        protocol=PROTOCOL_2, received=_rounded(r.get("received"), 6), denials=r.get("denials"),
        init=lists.names_sha256(lists.block(init)) if init else None,
        version=init.get("version") if init else None,
        lists_sha256=start.get("lists_sha256"), plugin_sha256=start.get("plugin_sha256"),
        plan_sha256=start.get("plan_hash"), cycles=r.get("cycles"),
        answer_cycle=r.get("answer_cycle"), side_same=r.get("side_same"),
        side_prompt=max((n for _, n in prompts), default=None), side_prompts=prompts,
        spawned=(r.get("result") or {}).get("spawned"),
        side_usd=[[x.get("model"), x.get("usd")] for x in (r.get("price") or {}).get("side") or []],
        models=r.get("totals"), log_end_hit=end.get("hit"))
    return out


def starts(records: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    """For every session record (by `id`), the `run_start` before it in the journal; {} when there is none."""
    out: Dict[int, Dict[str, Any]] = {}
    current: Dict[str, Any] = {}
    for r in records:
        if r.get("type") == "run_start":
            current = r
        elif r.get("type") == "session":
            out[id(r)] = current
    return out


def manifests(records: List[Dict[str, Any]]) -> Dict[int, Optional[str]]:
    """For every session record (by `id`), the `manifest_sha256` of the `run_start` before it in the journal:
    that of the invocation that ran it, or None when there is none or it holds no SHA-256 string."""
    out: Dict[int, Optional[str]] = {}
    current: Optional[str] = None
    for r in records:
        if r.get("type") == "run_start":
            sha = r.get("manifest_sha256")
            current = sha if isinstance(sha, str) else None
        elif r.get("type") == "session":
            out[id(r)] = current
    return out


def export_lines(run_dir: Path) -> List[str]:
    """One compact JSON line per final session, in plan order, each with the manifest SHA-256 of the
    invocation that ran it (`manifests`), or in protocol cc-2 as `export_record_2` writes it."""
    records, _ = _read(run_dir)
    kinds = agents(records)
    agent = kinds[-1] if kinds else None
    sha, start = manifests(records), starts(records)
    out = [export_record_2(r, agent, start[id(r)]) if start[id(r)].get("protocol") == PROTOCOL_2
           else export_record(r, agent, sha.get(id(r))) for r in final_sessions(records)]
    return [json.dumps(x, ensure_ascii=True, separators=(",", ":")) for x in out]


def _spread(values: List[float]) -> Optional[Dict[str, Any]]:
    """Count, median and range of a list of numbers; None for an empty list."""
    if not values:
        return None
    return {"n": len(values), "median": _round(float(statistics.median(values)), 4),
            "min": _round(min(values), 4), "max": _round(max(values), 4)}


def tool_ratios(r: Dict[str, Any]) -> List[float]:
    """Real tokens of each tool result over the server's estimate, where the record allows it.

    The real count is approximate: the next call's cache write minus the
    output of the call that asked for the tool (the write also holds the
    tool call's framing). Only calls that asked for exactly one workspace
    tool, and are followed by another call, count; a session whose tool log
    and stream disagree gives nothing.
    """
    if "tool_log_mismatch" in (r.get("flags") or []):
        return []
    calls = _calls(r)
    tools = [t for t in r.get("tool_calls") or [] if isinstance(t, dict)]
    out, j = [], 0
    for i, c in enumerate(calls):
        asked = [t for t in c.get("tools") or [] if t in TOOL_NAMES]
        if len(asked) == 1 and i + 1 < len(calls) and j < len(tools) and tools[j].get("tokens"):
            out.append((calls[i + 1]["write"] - c["output"]) / tools[j]["tokens"])
        j += len(asked)
    return out


def _summary(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    with_calls = [r for r in records if _calls(r)]
    checks = [ok for r in with_calls for ok in r.get("identity") or []]
    first = [_calls(r)[0] for r in with_calls]
    return {
        "sessions": len(with_calls),
        "calls": _spread([len(_calls(r)) for r in with_calls]),
        "call1_prompt": _spread([c["input"] + c["write"] + c["read"] for c in first]),
        "written": _spread([sum(c["write"] for c in _calls(r)) for r in with_calls]),
        "read": _spread([sum(c["read"] for c in _calls(r)) for r in with_calls]),
        "output": _spread([sum(c["output"] for c in _calls(r)) for r in with_calls]),
        "tool_result_ratio": _spread([x for r in with_calls for x in tool_ratios(r)]),
        "cache_rule": {"calls": len(checks), "share": _round(sum(checks) / len(checks), 4) if checks else None},
        "first_call_cached": {"sessions": len(first),
                              "share": _round(sum(1 for c in first if c["read"] > 0) / len(first), 4)
                              if first else None},
    }


def calibrate(run_dir: Path, allow_stand_in: bool = False) -> Dict[str, Any]:
    """A summary for sizing a study, per arm and over all final sessions that made model calls.

    A run made (in any invocation) with the stand-in agent is refused with
    ReportError unless `allow_stand_in`, since its numbers are made up, and a
    run of protocol cc-2 always.

    Medians and ranges of calls, call 1's prompt tokens, tokens written,
    read and output per session; the ratio of real tool-result tokens to the
    server's estimate (approximate, see `tool_ratios`); the share of calls
    that satisfy the cache rule; how often call 1 read the prefix from the
    cache.
    """
    records, _ = _read(run_dir)
    if any(r.get("type") == "run_start" and r.get("protocol") == PROTOCOL_2 for r in records):
        raise ReportError(f"this run is of protocol {PROTOCOL_2}; calibrate summarises runs of protocol cc-1 only")
    kinds = agents(records)
    if "claude" not in kinds or any(k != "claude" for k in kinds):
        if not allow_stand_in:
            raise ReportError("this run was not made with the real agent throughout (the stand-in's numbers are "
                              "made up); calibrate refuses it unless --allow-stand-in is given")
    finals = final_sessions(records)
    return {"agent": sorted({str(k) for k in kinds}),
            "arms": {arm: _summary([r for r in finals if r["key"].get("arm") == arm]) for arm in ARMS},
            "all": _summary(finals)}
