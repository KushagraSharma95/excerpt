"""Simulate stage: no data needed.

1. The ledger against the closed forms, in exact arithmetic, over a grid,
   for every case whose sessions lie entirely below or entirely above a
   price tier threshold; cases that straddle it are counted.
2. Break-even file sizes over the regimes and profiles for P = 800.
3. Repeated lookups in one file, priced on the tier-aware ledger: lower
   bounds on the worst ratio of any rule that does not know the number of
   lookups, and the online rule against the hindsight optimum. The online
   rule is told the true number of calls left in the session, which no
   agent knows.
"""
from __future__ import annotations

import itertools
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

from . import costs, online
from .files import write_json

SUMMARY = "simulate_summary.json"
C_VALUES = (5000, 50000, 150000)
T_VALUES = (1, 10, 50)
A_VALUES = (60, 150, 400)
P_TABLE = 800
Q_TABLE = (0.3, 1.0)
CHECK_F = (1200, 4000, 16000)
CHECK_C = C_VALUES + (95000,)  # 95,000 puts some haiku-5.5 sessions across its tier threshold
CHECK_P = (400, 800)
ONLINE_GRID = {
    "C": C_VALUES, "F": (1200, 4000, 16000), "P": (200, 800), "a": A_VALUES,
    "K": (1, 2, 3, 4, 6, 10, 20), "s": (1, 5, 20), "T_end": (1, 10, 50),
}
POINT = ("C", "F", "P", "a", "s", "T_end")  # a grid point without K


def ledger_check() -> dict:
    """Partial minus whole from the ledger against the closed form, exactly.

    Every profile, C (with 95,000 added), T and a in the grid, for each F
    and P, both modes and both outcomes; also the multi-call form for a
    three-call read. A case
    is below when every call of its sessions is at or below the profile's
    tier threshold (every case of a profile without a tier), above when
    every call is over it, and straddling otherwise. Below, the closed form
    must equal the ledger; above, the closed form times the tier factor;
    straddling cases are only counted.
    """
    count = {costs.BELOW: 0, costs.ABOVE: 0, costs.STRADDLING: 0}
    mismatches = 0

    def check(sessions, ledger, closed, g, p) -> int:
        classes = {costs.tier_class(r, g, p) for r in sessions}
        cls = classes.pop() if len(classes) == 1 else costs.STRADDLING
        count[cls] += 1
        if cls == costs.STRADDLING:
            return 0
        return int(ledger != closed * (p.tier[1] if cls == costs.ABOVE else 1))

    for name, c, t, a in itertools.product(costs.PROFILES, CHECK_C, T_VALUES, A_VALUES):
        p, g = costs.PROFILES[name].exact(), costs.Regime(c, t, a)
        for f, pp in itertools.product(CHECK_F, CHECK_P):
            whole = costs.read_cost([f], g, p)
            for mode, miss in itertools.product(costs.MODES, (False, True)):
                reads = costs.single_reads("partial", f, pp, miss, mode)
                ledger = costs.read_cost(reads, g, p) - whole
                p2 = pp if mode == "repeat" else f - pp
                closed = costs.partial_closed(pp, 1 if miss else 0, p2, g, p) - costs.whole_closed(f, g, p)
                mismatches += check([reads, [f]], ledger, closed, g, p)
            reads = [pp // 4, pp, f - pp - pp // 4]
            mismatches += check([reads], costs.read_cost(reads, g, p), costs.reads_closed(reads, g, p), g, p)
    checked = count[costs.BELOW] + count[costs.ABOVE]
    return {"cases": checked + count[costs.STRADDLING], "checked": checked, "mismatches": mismatches,
            "below": count[costs.BELOW], "above": count[costs.ABOVE],
            "straddling": count[costs.STRADDLING], "arithmetic": "exact (fractions)"}


def break_even_table() -> List[dict]:
    """F* for P = 800, q in 0.3 and 1.0, both modes, with R and its simplified form.

    F* depends only on price ratios, so it holds for sessions entirely below
    or entirely above a tier threshold. h and R are given times the tier
    factor (`tier_factor`) when the first call's prompt is already over the
    threshold, so that every call of the session is.
    """
    out = []
    for name, c, t, a in itertools.product(costs.CACHED + ("uncached",), C_VALUES, T_VALUES, A_VALUES):
        p, g = costs.PROFILES[name], costs.Regime(c, t, a)
        factor = p.factor(c + g.u)  # the first call's prompt: above means every call is
        cx = costs.extra_prompt(g, P_TABLE)
        big_r, simple = costs.extra_call(cx, a, t, p), costs.extra_call_simple(cx, a, p)
        rec = {"profile": name, "C": c, "T": t, "a": a, "P": P_TABLE, "h": costs.hold(t, p) * factor,
               "tier_factor": factor, "R": big_r * factor, "R_simple": simple * factor,
               "R_simple_error": (simple - big_r) / big_r}
        for mode, q in itertools.product(costs.MODES, Q_TABLE):
            rec[f"F*_{mode}_q{q}"] = costs.break_even(P_TABLE, q, g, p, mode)
            rec[f"F*_simple_{mode}_q{q}"] = costs.break_even(P_TABLE, q, g, p, mode, simple=True)
        out.append(rec)
    return out


def _grid() -> List[Tuple[int, ...]]:
    keys = ("C", "F", "P", "a", "K", "s", "T_end")
    return list(itertools.product(*(ONLINE_GRID[k] for k in keys)))


def lookup_costs() -> List[dict]:
    """Every strategy's net cost at every grid point, for each cached profile.

    Costs depend on a profile only through its prices and tier, so profiles
    with the same prices and tier share one computation.
    """
    out: List[dict] = []
    done: Dict[tuple, List[dict]] = {}
    for name in costs.CACHED:
        p = costs.PROFILES[name]
        key = (p.w, p.r, p.o, p.tier)
        if key not in done:
            done[key] = _lookup_costs(p)
        out += [dict(r, profile=name) for r in done[key]]
    return out


def _straddles(lines: Sequence[costs.Line], p: costs.Profile) -> bool:
    """Whether some calls of a session are over the tier threshold and some are not."""
    if p.tier is None:
        return False
    over = {x.prompt > p.tier[0] for x in lines}
    return len(over) == 2


def _lookup_costs(p: costs.Profile) -> List[dict]:
    """One record per grid point: whole at lookup 1, partial throughout, the
    cheapest deferral and its j, the online rule, the hindsight optimum, the
    rule's ratio to it, which strategy is optimal (ties: whole, then partial),
    and whether any of these sessions, or the empty one, straddles the
    profile's tier threshold (`straddling`). Every cost is on the ledger,
    each call priced at its own tier."""
    out = []
    bases: Dict[Tuple[int, ...], Tuple[float, bool]] = {}
    for c, f, pp, a, k, s, t_end in _grid():
        g, lk = costs.Regime(c, 0, a), online.Lookups(k, s, t_end, f, pp)
        key = (c, a, k, s, t_end)
        if key not in bases:
            empty, _ = online.session("whole", online.Lookups(k, s, t_end, 0, 0), g, p)
            b = costs.bill(empty, p, c)
            bases[key] = (b.total, _straddles(b.lines, p))
        net, straddling = {}, bases[key][1]
        for pol, j in online.strategies(k) + [("online", None)]:
            b = costs.bill(online.session(pol, lk, g, p, j)[0], p, c)
            net[(pol, j)] = b.total - bases[key][0]
            straddling = straddling or _straddles(b.lines, p)
        whole, partial, rule = net[("whole", None)], net[("partial", None)], net[("online", None)]
        deferrals = {j: v for (pol, j), v in net.items() if pol == "deferred"}
        j_best = min(deferrals, key=lambda j: (deferrals[j], j)) if deferrals else None
        start_partial = min([partial] + list(deferrals.values()))
        best = min(whole, start_partial)
        optimal = "whole" if whole <= start_partial else "partial" if partial <= start_partial else "deferred"
        out.append({"C": c, "F": f, "P": pp, "a": a, "K": k, "s": s, "T_end": t_end,
                    "whole": whole, "partial": partial, "deferred_j": j_best,
                    "deferred": deferrals[j_best] if deferrals else None,
                    "start_partial": start_partial, "online": rule, "optimum": best,
                    "ratio": rule / best, "optimal": optimal, "straddling": straddling})
    return out


def _worst(recs: List[dict], key: str = "ratio") -> Optional[dict]:
    return max(recs, key=lambda r: (r[key], -r["C"])) if recs else None


def online_summary(recs: List[dict]) -> dict:
    """The online rule against the hindsight optimum: its worst ratio overall
    and by profile and C, how often it exceeds 2, and how many combinations
    of point and K have a session that straddles a tier threshold."""
    by: Dict[Tuple[str, int], List[dict]] = defaultdict(list)
    over: Dict[str, int] = defaultdict(int)
    straddling: Dict[str, int] = defaultdict(int)
    for r in recs:
        by[(r["profile"], r["C"])].append(r)
        over[r["profile"]] += r["ratio"] > 2
        straddling[r["profile"]] += r["straddling"]
    return {
        "points": len(recs), "above_2": sum(over.values()), "worst": _worst(recs),
        "above_2_by_profile": dict(over), "straddling_by_profile": dict(straddling),
        "worst_by_profile_and_C": [_worst(by[k]) for k in
                                   sorted(by, key=lambda k: (costs.CACHED.index(k[0]), k[1]))],
    }


def first_read(recs: List[dict]) -> dict:
    """Lower bounds, per grid point without K, on the worst ratio of any rule
    that chooses its first read before it knows K; and how often a deferral
    is strictly cheaper than both whole and partial throughout."""
    by: Dict[tuple, List[dict]] = defaultdict(list)
    for r in recs:  # in K order within each point
        by[(r["profile"],) + tuple(r[k] for k in POINT)].append(r)
    points = []
    for key, rs in by.items():
        det, rnd, pi, binding = online.first_read_bounds([r["whole"] for r in rs],
                                                         [r["start_partial"] for r in rs])
        points.append(dict(zip(("profile",) + POINT, key), deterministic=det, randomised=rnd,
                           pi=pi, binding_K=[rs[i]["K"] for i in binding]))
    at_150: Dict[Tuple[str, int], List[dict]] = defaultdict(list)
    for pt in points:
        if pt["a"] == 150:
            at_150[(pt["profile"], pt["C"])].append(pt)
    return {
        "points": len(points),
        "worst_deterministic": _worst(points, "deterministic"),
        "worst_randomised": _worst(points, "randomised"),
        "worst_by_profile_and_C_at_a_150": [
            {"profile": name, "C": c, "deterministic": _worst(v, "deterministic"),
             "randomised": _worst(v, "randomised")} for (name, c), v in at_150.items()],
        "deterministic_above_2": sum(1 for pt in points if pt["deterministic"] > 2),
        "randomised_above_2": sum(1 for pt in points if pt["randomised"] > 2),
        "pairs": len(recs),
        "deferred_strictly_cheapest": sum(1 for r in recs if r["deferred"] is not None
                                          and r["deferred"] < min(r["whole"], r["partial"])),
    }


def run(out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    recs = lookup_costs()
    result = {
        "ledger_check": ledger_check(),
        "break_even": break_even_table(),
        "online_grid": ONLINE_GRID,
        "online": online_summary(recs),
        "first_read": first_read(recs),
    }
    write_json(out / SUMMARY, result)
    return result
