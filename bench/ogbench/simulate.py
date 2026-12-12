"""Simulate stage: no data needed.

1. The ledger against the closed forms, in exact arithmetic, over a grid.
2. Break-even file sizes over the regimes and profiles for P = 800.
3. Repeated lookups in one file: lower bounds on the worst ratio of any rule
   that does not know the number of lookups, and the online rule against
   the hindsight optimum.
"""
from __future__ import annotations

import itertools
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from . import costs, online
from .files import write_json

SUMMARY = "simulate_summary.json"
C_VALUES = (5000, 50000, 150000)
T_VALUES = (1, 10, 50)
A_VALUES = (60, 150, 400)
P_TABLE = 800
Q_TABLE = (0.3, 1.0)
CHECK_F = (1200, 4000, 16000)
CHECK_P = (400, 800)
ONLINE_GRID = {
    "C": C_VALUES, "F": (1200, 4000, 16000), "P": (200, 800), "a": A_VALUES,
    "K": (1, 2, 3, 4, 6, 10, 20), "s": (1, 5, 20), "T_end": (1, 10, 50),
}
POINT = ("C", "F", "P", "a", "s", "T_end")  # a grid point without K


def ledger_check() -> dict:
    """Partial minus whole from the ledger against the closed form, exactly.

    Every profile, C, T and a in the grid, for each F and P, both modes and
    both outcomes; also the multi-call form for a two-call reader.
    """
    cases = mismatches = 0
    for name, c, t, a in itertools.product(costs.PROFILES, C_VALUES, T_VALUES, A_VALUES):
        p, g = costs.PROFILES[name].exact(), costs.Regime(c, t, a)
        for f, pp in itertools.product(CHECK_F, CHECK_P):
            whole = costs.read_cost([f], g, p)
            for mode, miss in itertools.product(costs.MODES, (False, True)):
                ledger = costs.read_cost(costs.single_reads("partial", f, pp, miss, mode), g, p) - whole
                p2 = pp if mode == "repeat" else f - pp
                closed = costs.partial_closed(pp, 1 if miss else 0, p2, g, p) - costs.whole_closed(f, g, p)
                cases += 1
                mismatches += ledger != closed
            reads = [pp // 4, pp, f - pp - pp // 4]
            cases += 1
            mismatches += costs.read_cost(reads, g, p) != costs.reads_closed(reads, g, p)
    return {"cases": cases, "mismatches": mismatches, "arithmetic": "exact (fractions)"}


def break_even_table() -> List[dict]:
    """F* for P = 800, q in 0.3 and 1.0, both modes, with R and its simplified form."""
    out = []
    for name, c, t, a in itertools.product(costs.CACHED + ("uncached",), C_VALUES, T_VALUES, A_VALUES):
        p, g = costs.PROFILES[name], costs.Regime(c, t, a)
        cx = costs.extra_prompt(g, P_TABLE)
        big_r, simple = costs.extra_call(cx, a, t, p), costs.extra_call_simple(cx, a, p)
        rec = {"profile": name, "C": c, "T": t, "a": a, "P": P_TABLE, "h": costs.hold(t, p),
               "R": big_r, "R_simple": simple, "R_simple_error": (simple - big_r) / big_r}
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

    Costs depend on a profile only through its prices, so profiles with the
    same prices share one computation.
    """
    out: List[dict] = []
    done: Dict[Tuple[float, float, float], List[dict]] = {}
    for name in costs.CACHED:
        p = costs.PROFILES[name]
        if (p.w, p.r, p.o) not in done:
            done[(p.w, p.r, p.o)] = _lookup_costs(p)
        out += [dict(r, profile=name) for r in done[(p.w, p.r, p.o)]]
    return out


def _lookup_costs(p: costs.Profile) -> List[dict]:
    """One record per grid point: whole at lookup 1, partial throughout, the
    cheapest deferral and its j, the online rule, the hindsight optimum, the
    rule's ratio to it, and which strategy is optimal (ties: whole, then partial)."""
    out = []
    bases: Dict[Tuple[int, ...], float] = {}
    for c, f, pp, a, k, s, t_end in _grid():
        g, lk = costs.Regime(c, 0, a), online.Lookups(k, s, t_end, f, pp)
        key = (c, a, k, s, t_end)
        if key not in bases:
            empty, _ = online.session("whole", online.Lookups(k, s, t_end, 0, 0), g, p)
            bases[key] = costs.bill(empty, p, c).total
        net = {(pol, j): costs.bill(online.session(pol, lk, g, p, j)[0], p, c).total - bases[key]
               for pol, j in online.strategies(k) + [("online", None)]}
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
                    "ratio": rule / best, "optimal": optimal})
    return out


def _worst(recs: List[dict], key: str = "ratio") -> Optional[dict]:
    return max(recs, key=lambda r: (r[key], -r["C"])) if recs else None


def online_summary(recs: List[dict]) -> dict:
    """The online rule against the hindsight optimum: its worst ratio overall
    and by profile and C, and how often it exceeds 2."""
    by: Dict[Tuple[str, int], List[dict]] = defaultdict(list)
    over: Dict[str, int] = defaultdict(int)
    for r in recs:
        by[(r["profile"], r["C"])].append(r)
        over[r["profile"]] += r["ratio"] > 2
    return {
        "points": len(recs), "above_2": sum(over.values()), "worst": _worst(recs),
        "above_2_by_profile": dict(over),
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
