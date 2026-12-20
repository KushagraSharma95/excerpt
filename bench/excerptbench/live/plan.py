"""A dry run of a prepared run from the cost model: sessions, calls, tokens, USD, wall clock.

No network. Each session is priced with `costs.bill` over `costs.read_calls`,
from the prepared token counts and stated assumptions (output tokens per tool
call, answer and later call; follow-up probability and first-read share per
arm). The expected cost of a session is (1 - q) times the cost of its first
read plus q times the cost with one more call that reads the rest.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from .. import costs, tokens
from . import prompts
from .prepare import Run, Session, whole_result

FOLLOW_UP = {"whole": 0.0, "nodes": 0.39, "grep": 0.47, "index": 0.39}
SHARE = {"whole": 1.0, "nodes": 0.41, "grep": 0.35, "index": 0.45}
PLACEHOLDER_NONCE = "0" * 12


@dataclass(frozen=True)
class Assumptions:
    out_tool: int = 300  # output tokens of a call that calls a tool
    out_answer: int = 300  # output tokens of the answer
    out_later: int = 150  # output tokens of a later call
    listing: int = 300  # tokens of a grep listing or an index, before the read
    follow_up: Dict[str, float] = field(default_factory=lambda: dict(FOLLOW_UP))
    share: Dict[str, float] = field(default_factory=lambda: dict(SHARE))
    call_seconds: float = 12.0  # wall time of one call
    workers: int = 4
    rpm: Optional[float] = None  # request rate limit, if any


@dataclass
class Estimate:
    usd: float
    calls: float
    read: float
    write: float
    output: float


def _bill(reads: Sequence[float], g: costs.Regime, p: costs.Profile) -> costs.Bill:
    return costs.bill(costs.read_calls(reads, g), p, g.c0)


def session_estimate(run: Run, s: Session, a: Assumptions) -> Estimate:
    """Expected cost of one session under the assumptions."""
    b = s.block
    p = costs.PROFILES[b.profile]
    c0 = run.prefix_tokens(b.model, b.context, s.family)
    f = run.result_tokens(b.model, s.dataset, s.doc_id)
    if f is None:
        f = tokens.count(whole_result(s.path, run.doc(s).markdown))
    u = tokens.count(prompts.question_turn(PLACEHOLDER_NONCE, s.path, run.question(s)))
    later = [tokens.count(prompts.later_turn(PLACEHOLDER_NONCE, j)) for j in range(1, s.later + 1)]
    d = sum(later) / len(later) if later else 0
    g = costs.Regime(c0=c0, t=s.later, a=a.out_tool, u=u, ans=a.out_answer, d=d, e=a.out_later)
    if s.arm == "whole":
        hit = miss = _bill([f], g, p)
        q = 0.0
        first = [f]
    else:
        pp = a.share[s.arm] * f
        first = [pp] if s.arm == "nodes" else [a.listing, pp]
        hit = _bill(first, g, p)
        miss = _bill(first + [f - pp], g, p)
        q = a.follow_up[s.arm]

    def mix(x: float, y: float) -> float:
        return (1 - q) * x + q * y

    calls = mix(1 + len(first) + s.later, 2 + len(first) + s.later)
    return Estimate(p.usd(mix(hit.total, miss.total)), calls, mix(hit.cache_read, miss.cache_read),
                    mix(hit.cache_write, miss.cache_write), mix(hit.output, miss.output))


def warmup_usd(run: Run, model: str, profile: str, context: int, family: str) -> float:
    """A warm-up that writes the whole prefix: w per token at the prefix's tier."""
    p = costs.PROFILES[profile]
    c = run.prefix_tokens(model, context, family)
    return p.usd(p.w * c * p.factor(c))


def keepalive_usd(run: Run, model: str, profile: str, context: int, family: str) -> float:
    """A keep-alive that reads the prefix: r per token at the prefix's tier."""
    p = costs.PROFILES[profile]
    c = run.prefix_tokens(model, context, family)
    return p.usd(p.r * c * p.factor(c))


def plan(run: Run, sessions: Sequence[Session], a: Assumptions) -> Dict[str, Any]:
    blocks: Dict[str, Dict[str, Any]] = {}
    total_calls = 0.0
    for s in sessions:
        e = session_estimate(run, s, a)
        blk = blocks.setdefault(s.block.name, {"model": s.block.model, "context": s.block.context,
                                               "arms": {}, "sessions": 0, "calls": 0.0, "usd": 0.0})
        arm = blk["arms"].setdefault(s.arm, {"sessions": 0, "calls": 0.0, "usd": 0.0,
                                             "tokens": {"cache_read": 0.0, "cache_write": 0.0,
                                                        "output": 0.0}})
        arm["sessions"] += 1
        arm["calls"] += e.calls
        arm["usd"] += e.usd
        arm["tokens"]["cache_read"] += e.read
        arm["tokens"]["cache_write"] += e.write
        arm["tokens"]["output"] += e.output
        blk["sessions"] += 1
        blk["calls"] += e.calls
        blk["usd"] += e.usd
        total_calls += e.calls
    warm_total = keep_total = 0.0
    for name, blk in blocks.items():
        b = run.spec.block(name)
        fams = sorted({s.family for s in sessions if s.block.name == name})
        warm = sum(warmup_usd(run, b.model, b.profile, b.context, f) for f in fams)
        wall = _wall(blk["calls"], a)
        pulses = int(wall // run.spec.keepalive_seconds) + 1
        keep = pulses * sum(keepalive_usd(run, b.model, b.profile, b.context, f) for f in fams)
        blk.update({"warmup_usd": warm, "keepalive_usd_max": keep, "wall_seconds": wall})
        warm_total += warm
        keep_total += keep
    sessions_usd = sum(b["usd"] for b in blocks.values())
    total = sessions_usd + warm_total + keep_total
    return {
        "assumptions": asdict(a),
        "counts": run.counts.get("mode"),
        "blocks": blocks,
        "sessions": len(sessions),
        "calls": total_calls,
        "sessions_usd": sessions_usd,
        "warmup_usd": warm_total,
        "keepalive_usd_max": keep_total,
        "total_usd": total,
        "total_usd_x1_5": total * 1.5,
        "wall_seconds": _wall(total_calls, a),
    }


def _wall(calls: float, a: Assumptions) -> float:
    by_workers = calls * a.call_seconds / max(1, a.workers)
    by_rate = calls / a.rpm * 60.0 if a.rpm else 0.0
    return max(by_workers, by_rate)


def markdown(p: Dict[str, Any]) -> str:
    a = p["assumptions"]
    lines = [
        "# Live run plan (dry run, cost model)",
        "",
        f"Token counts: {p['counts']}. Assumptions: output {a['out_tool']} tokens per tool call, "
        f"{a['out_answer']} per answer, {a['out_later']} per later call; listing {a['listing']} "
        f"tokens; follow-up probability {a['follow_up']}; first-read share {a['share']}; "
        f"{a['call_seconds']} s per call, {a['workers']} workers"
        + (f", {a['rpm']} requests per minute." if a.get("rpm") else "."),
        "",
        "| block | arm | sessions | calls | cache read | cache write | output | USD |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, blk in p["blocks"].items():
        for arm, x in blk["arms"].items():
            t = x["tokens"]
            lines.append(f"| {name} | {arm} | {x['sessions']} | {x['calls']:.0f} | "
                         f"{t['cache_read']:.0f} | {t['cache_write']:.0f} | {t['output']:.0f} | "
                         f"{x['usd']:.4f} |")
    lines += ["", "| block | sessions | USD | warm-ups USD | keep-alives USD (at most) | wall clock |",
              "|---|---:|---:|---:|---:|---:|"]
    for name, blk in p["blocks"].items():
        lines.append(f"| {name} | {blk['sessions']} | {blk['usd']:.4f} | {blk['warmup_usd']:.4f} | "
                     f"{blk['keepalive_usd_max']:.4f} | {_hms(blk['wall_seconds'])} |")
    lines += [
        "",
        f"Sessions: {p['sessions']}, calls: {p['calls']:.0f}.",
        f"Expected USD: sessions {p['sessions_usd']:.4f}, warm-ups {p['warmup_usd']:.4f}, "
        f"keep-alives at most {p['keepalive_usd_max']:.4f}; total {p['total_usd']:.4f}; "
        f"total times 1.5: {p['total_usd_x1_5']:.4f}.",
        f"Wall clock: {_hms(p['wall_seconds'])}. Cold starts and retries are not included.",
        "",
    ]
    return "\n".join(lines)


def _hms(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 3600}h{(s % 3600) // 60:02d}m{s % 60:02d}s"


def to_json(p: Dict[str, Any]) -> str:
    return json.dumps(p, indent=1, sort_keys=True)


def parse_arm_values(text: Optional[str], default: Dict[str, float], what: str) -> Dict[str, float]:
    """`nodes=0.4,grep=0.5` over the defaults."""
    out = dict(default)
    if not text:
        return out
    for part in text.split(","):
        name, _, value = part.partition("=")
        name = name.strip()
        if name not in out or not value:
            raise ValueError(f"{what}: expected arm=value pairs over {sorted(out)}, got {part!r}")
        x = float(value)
        if not 0 <= x <= 1:
            raise ValueError(f"{what}: {name} must be in [0, 1]")
        out[name] = x
    return out


def select(sessions: Sequence[Session], blocks: Optional[Sequence[str]] = None,
           repeats: Optional[Sequence[int]] = None) -> List[Session]:
    return [s for s in sessions if (blocks is None or s.block.name in blocks)
            and (repeats is None or s.repeat in repeats)]
