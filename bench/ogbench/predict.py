"""Predict stage: predicted cost per question of reading policies, from recorded outcomes.

Each question is priced with the single read scenario in mode `remainder`
and its actual outcome: a miss means one more call that reads the rest of
the file, and every tool call after the first is an extra call. Costs are
net of everything the policies share, in fresh-input-token units and USD.

Each policy chooses, per question, between a whole read and the inner
reader, and pays the actual cost of its choice:
  1, 2. always whole; always inner;
  3, 4. whole up to 1,200 or 4,000 file tokens, inner above;
  5.    share rule 0.8: whole when the reader delivers at least 0.8 of the file;
  6.    tuned threshold: whole up to the file size that is cheapest on the
        calibration split for the same reader, profile and regime;
  7.    break-even: inner when its expected cost, at the calibration miss rate
        and with the question's own delivered tokens, is below that of whole;
  8.    break-even, binned q: the same, with the miss rate of the calibration
        questions in the question's bin of delivered share;
  9.    break-even, blind: the same from the file size alone, with the miss
        rate and mean delivered tokens of the question's calibration size group;
  10.   hindsight oracle: the cheaper of the two actual costs.
Policies 1 to 5 ignore prices. 5, 6, 8 and 9 were added after the first run
had been seen, so their results are exploratory.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Sequence, Tuple

from . import costs
from .datasets import CALIBRATION, DATASETS, TEST
from .files import mean, read_jsonl, write_json
from .readers import PASSAGE_READERS
from .retrieval import LINES, PRIMARY
from .stats import Bootstrap

SUMMARY = "predict_summary.json"
RESAMPLES = 2000
MODE = "remainder"
INNER = ("bm25-nodes@4", "best passages", "grep-2call")
THRESHOLDS = (1200, 4000)
SHARE = 0.8
POLICIES = ("always whole", "always inner", "whole up to 1,200", "whole up to 4,000",
            "share rule 0.8", "tuned threshold", "break-even", "break-even, binned q",
            "break-even, blind", "hindsight oracle")
PRICE_BLIND = POLICIES[:5]
ADDED = ("share rule 0.8", "tuned threshold", "break-even, binned q", "break-even, blind")
ORACLE = "hindsight oracle"
SHARE_BINS = 5  # quintiles of delivered share
SIZE_GROUPS = 10  # deciles of file size
MIN_GROUP = 30  # a smaller bin or group uses the reader's overall calibration values
C_VALUES = (5000, 50000, 150000)
T_VALUES = (1, 10, 50)
A_VALUES = (150, 60, 400)  # 150 is the main value, 60 and 400 are sensitivity
REGIME_SETS = {"a = 150": (150,), "all": A_VALUES}
REFERENCE = {"profile": "sonnet-5.5", "C": 50000, "T": 10, "a": 150}


@dataclass(frozen=True)
class Outcome:
    """What one inner reader did on one question."""

    doc_id: str
    f: int  # file tokens
    calls: Tuple[int, ...]  # tokens delivered per tool call
    hit: bool

    @property
    def rest(self) -> int:
        """Tokens of the file not yet delivered, read by the follow-up call after a miss."""
        return max(self.f - sum(self.calls), 0)

    @property
    def share(self) -> float:
        """Delivered tokens over file tokens."""
        return sum(self.calls) / self.f


def outcomes(rows: Sequence[dict], dataset: str, split: str, reader: str) -> List[Outcome]:
    return [Outcome(r["doc_id"], r["file_tokens"], tuple(r["call_tokens"]), r["hit"])
            for r in rows if r["dataset"] == dataset and r["split"] == split
            and r["variant"] == PRIMARY and r["reader"] == reader]


def miss_rate(outs: Sequence[Outcome]) -> float:
    return mean([0.0 if o.hit else 1.0 for o in outs])


def cuts(values: Sequence[float], parts: int) -> List[float]:
    """Edges at the order statistics xs[j*n // parts] of the n sorted values,
    j = 1 to parts - 1, equal edges merged.

    The value v falls in group bisect_right(edges, v), so every group
    includes its lower edge; with n distinct values each holds about n/parts.
    """
    xs = sorted(values)
    out: List[float] = []
    for j in range(1, parts if xs else 1):
        x = xs[j * len(xs) // parts]
        if not out or x != out[-1]:
            out.append(x)
    return out


def grouped(outs: Sequence[Outcome], key: Callable[[Outcome], float],
            edges: Sequence[float]) -> List[List[Outcome]]:
    out: List[List[Outcome]] = [[] for _ in range(len(edges) + 1)]
    for o in outs:
        out[bisect_right(edges, key(o))].append(o)
    return out


def spans(edges: Sequence[float]) -> List[Tuple[float, float]]:
    """(lower, upper) edge of each group cut at `edges`, from 0 to infinity."""
    return list(zip([0] + list(edges), list(edges) + [math.inf]))


def mean_reads(outs: Sequence[Outcome]) -> Tuple[float, ...]:
    """Mean tokens of each call, over the outcomes with the most common number
    of calls (ties: fewer calls)."""
    n = Counter(len(o.calls) for o in outs)
    if not n:
        return ()
    k = min(n, key=lambda x: (-n[x], x))
    same = [o.calls for o in outs if len(o.calls) == k]
    return tuple(mean([float(c[i]) for c in same]) for i in range(k))


class Calibration:
    """What the policies take from one inner reader's calibration questions."""

    def __init__(self, outs: Sequence[Outcome]):
        self.outs = list(outs)
        self.q = miss_rate(self.outs)
        self.reads = mean_reads(self.outs)
        self.share_edges = cuts([o.share for o in self.outs], SHARE_BINS)
        self.size_edges = cuts([o.f for o in self.outs], SIZE_GROUPS)
        self.bins = grouped(self.outs, lambda o: o.share, self.share_edges)
        self.groups = grouped(self.outs, lambda o: o.f, self.size_edges)
        self.bin_q = [miss_rate(b) if len(b) >= MIN_GROUP else self.q for b in self.bins]
        self.group_rule = [(mean_reads(g), miss_rate(g)) if len(g) >= MIN_GROUP
                           else (self.reads, self.q) for g in self.groups]

    def binned_q(self, o: Outcome) -> float:
        """The miss rate of the calibration questions in o's bin of delivered share."""
        return self.bin_q[bisect_right(self.share_edges, o.share)]

    def blind(self, f: int) -> Tuple[Tuple[float, ...], float]:
        """Mean reads and miss rate of the calibration size group of a file of f tokens."""
        return self.group_rule[bisect_right(self.size_edges, f)]

    def record(self) -> dict:
        """Overall values, and each bin and group with its edges and its own statistics."""
        bins = [{"lo": lo, "hi": hi, "count": len(b), "miss_rate": miss_rate(b)}
                for (lo, hi), b in zip(spans(self.share_edges), self.bins)]
        groups = [{"lo": lo, "hi": hi, "count": len(g), "miss_rate": miss_rate(g),
                   "reads": list(mean_reads(g))}
                  for (lo, hi), g in zip(spans(self.size_edges), self.groups)]
        return {"miss_rate": self.q, "reads": list(self.reads), "share_bins": bins,
                "size_groups": groups}


def whole_cost(o: Outcome, g: costs.Regime, p: costs.Profile) -> float:
    return costs.reads_closed([o.f], g, p)


def inner_cost(o: Outcome, g: costs.Regime, p: costs.Profile) -> float:
    reads = list(o.calls) + ([] if o.hit else [o.rest])
    return costs.reads_closed(reads, g, p)


def decide(o: Outcome, q: float, g: costs.Regime, p: costs.Profile) -> bool:
    """Break-even rule: True to read with the inner reader, from what is known
    before answering (file size, the tokens the reader would deliver, q)."""
    return costs.expected_closed(list(o.calls), o.rest, q, g, p) < whole_cost(o, g, p)


def decide_blind(f: int, cal: Calibration, g: costs.Regime, p: costs.Profile) -> bool:
    """Blind break-even rule: True to read with the inner reader, from the file
    size alone, with the mean reads and miss rate of its calibration size group."""
    reads, q = cal.blind(f)
    rest = max(f - sum(reads), 0)
    return costs.expected_closed(list(reads), rest, q, g, p) < costs.reads_closed([f], g, p)


def tuned_theta(outs: Sequence[Outcome], g: costs.Regime, p: costs.Profile) -> int:
    """The theta for which `whole up to theta` has the lowest mean actual cost on `outs`.

    Candidates are 0 (always inner, as every file has tokens) and every file
    size in `outs`; ties go to the smallest. With the outcomes sorted by
    size, a candidate's total is the always-inner total plus a prefix sum of
    whole minus inner costs, so only the prefix sums are compared.
    """
    ordered = sorted(outs, key=lambda o: o.f)
    best, low, run = 0, 0, 0
    for i, o in enumerate(ordered):
        run += whole_cost(o, g, p) - inner_cost(o, g, p)
        if (i + 1 == len(ordered) or ordered[i + 1].f > o.f) and run < low:
            best, low = o.f, run
    return best


def policy_costs(outs: Sequence[Outcome], cal: Calibration, g: costs.Regime, p: costs.Profile
                 ) -> Tuple[Dict[str, List[Tuple[float, bool, bool]]], int]:
    """Per policy and question: (cost, read whole, relied on a partial read that
    missed); and the tuned threshold."""
    theta = tuned_theta(cal.outs, g, p)
    out: Dict[str, List[Tuple[float, bool, bool]]] = {name: [] for name in POLICIES}
    for o in outs:
        w, i = whole_cost(o, g, p), inner_cost(o, g, p)
        reads_whole = {
            "always whole": True,
            "always inner": False,
            "whole up to 1,200": o.f <= THRESHOLDS[0],
            "whole up to 4,000": o.f <= THRESHOLDS[1],
            "share rule 0.8": sum(o.calls) >= SHARE * o.f,
            "tuned threshold": o.f <= theta,
            "break-even": not decide(o, cal.q, g, p),
            "break-even, binned q": not decide(o, cal.binned_q(o), g, p),
            "break-even, blind": not decide_blind(o.f, cal, g, p),
            ORACLE: not i < w,
        }
        for name in POLICIES:
            out[name].append((w, True, False) if reads_whole[name] else (i, False, not o.hit))
    return out, theta


def regimes() -> List[Tuple[int, int, int]]:
    return [(c, t, a) for a in A_VALUES for c in C_VALUES for t in T_VALUES]


def best_passages(rows: Sequence[dict], dataset: str) -> Tuple[str, Dict[str, float]]:
    """The passage reader with the lowest mean always-inner cost on the
    calibration split, at the reference regime."""
    ref = REFERENCE
    g, p = costs.Regime(ref["C"], ref["T"], ref["a"]), costs.PROFILES[ref["profile"]]
    cand = {}
    for reader in PASSAGE_READERS:
        outs = outcomes(rows, dataset, CALIBRATION, reader)
        cand[reader] = mean([inner_cost(o, g, p) for o in outs])
    return min(cand, key=lambda k: (cand[k], k)), cand


def run(out: Path, seed: int = 0) -> dict:
    rows = list(read_jsonl(out / LINES))
    result: Dict[str, object] = {
        "policies": list(POLICIES), "price_blind": list(PRICE_BLIND), "added": list(ADDED),
        "inner": list(INNER), "mode": MODE, "min_group": MIN_GROUP,
        "reference": REFERENCE, "resamples": RESAMPLES, "seed": seed,
        "constants": {"u": costs.Regime(0, 0).u, "ans": costs.Regime(0, 0).ans,
                      "d": costs.Regime(0, 0).d, "e": costs.Regime(0, 0).e},
        "usd_per_mtok": {n: costs.PROFILES[n].usd_per_mtok for n in costs.CACHED},
    }
    blocks, calibration = [], []
    for dataset in DATASETS:
        chosen, cand = best_passages(rows, dataset)
        readers = {"bm25-nodes@4": "bm25-nodes@4", "best passages": chosen, "grep-2call": "grep-2call"}
        test = {k: outcomes(rows, dataset, TEST, v) for k, v in readers.items()}
        docs = [o.doc_id for o in test["bm25-nodes@4"]]
        if not docs:
            continue
        boot = Bootstrap(len(docs), docs, RESAMPLES, seed=f"{seed}|predict|{dataset}")
        for inner, reader in readers.items():
            if [o.doc_id for o in test[inner]] != docs:
                raise ValueError("readers answered different questions")
            cal = Calibration(outcomes(rows, dataset, CALIBRATION, reader))
            calibration.append({"dataset": dataset, "inner": inner, "reader": reader,
                                "test_questions": len(docs), "test_docs": boot.k,
                                "calibration_questions": len(cal.outs),
                                "passage_candidates": cand if inner == "best passages" else None,
                                **cal.record()})
            blocks += _blocks(dataset, inner, cal, test[inner], boot)
    result["calibration"] = calibration
    result["blocks"] = blocks
    result["regret"] = regret(blocks)
    write_json(out / SUMMARY, result)
    return result


def _blocks(dataset: str, inner: str, cal: Calibration, outs: Sequence[Outcome],
            boot: Bootstrap) -> List[dict]:
    """One block per cached profile and regime. Profiles with the same price
    ratios have the same costs in these units, so they share one computation."""
    out, done = [], {}
    for name in costs.CACHED:
        p = costs.PROFILES[name]
        for c, t, a in regimes():
            key = (p.w, p.r, p.o, c, t, a)
            if key not in done:
                done[key] = block(cal, outs, costs.Regime(c, t, a), p, boot)
            out.append({"dataset": dataset, "inner": inner, "profile": name, "C": c, "T": t, "a": a,
                        **done[key]})
    return out


def block(cal: Calibration, outs: Sequence[Outcome], g: costs.Regime, p: costs.Profile,
           boot: Bootstrap) -> dict:
    """Means per policy, in POLICIES order, and break-even minus each other
    non-oracle policy, per question, with a document bootstrap interval."""
    per, theta = policy_costs(outs, cal, g, p)
    cost = {k: [x[0] for x in v] for k, v in per.items()}
    be = cost["break-even"]
    return {
        "cost": [mean(cost[k]) for k in POLICIES],
        "whole_share": [mean([1.0 if x[1] else 0.0 for x in per[k]]) for k in POLICIES],
        "missed_share": [mean([1.0 if x[2] else 0.0 for x in per[k]]) for k in POLICIES],
        "tuned_theta": theta,
        "be_minus": {k: list(boot.mean_ci([x - y for x, y in zip(be, cost[k])]))
                     for k in POLICIES if k not in ("break-even", ORACLE)},
    }


def regret(blocks: Sequence[dict]) -> List[dict]:
    """Per dataset, inner reader, profile and regime set, for each policy in
    POLICIES order: regret, (cost - oracle) / oracle, and excess, cost / best - 1
    where best is the cheapest price-blind policy, each as a mean and a max
    over the set's regimes; and the number of regimes in which the policy is
    the cheapest non-oracle policy (ties count for each; none for the oracle)."""
    oracle = POLICIES.index(ORACLE)
    blind = [POLICIES.index(k) for k in PRICE_BLIND]
    by: Dict[Tuple[str, str, str], List[dict]] = defaultdict(list)
    for b in blocks:
        by[(b["dataset"], b["inner"], b["profile"])].append(b)
    out = []
    for (dataset, inner, profile), bs in by.items():
        for label, a_values in REGIME_SETS.items():
            sel = [b["cost"] for b in bs if b["a"] in a_values]
            reg = [[(x - c[oracle]) / c[oracle] for x in c] for c in sel]
            exc = [[x / min(c[i] for i in blind) - 1 for x in c] for c in sel]
            best = [0] * len(POLICIES)
            for c in sel:
                low = min(x for i, x in enumerate(c) if i != oracle)
                for i, x in enumerate(c):
                    best[i] += i != oracle and math.isclose(x, low, rel_tol=1e-12)
            out.append({
                "dataset": dataset, "inner": inner, "profile": profile, "regimes": label, "n": len(sel),
                "regret_mean": [mean(list(v)) for v in zip(*reg)], "regret_max": [max(v) for v in zip(*reg)],
                "excess_mean": [mean(list(v)) for v in zip(*exc)], "excess_max": [max(v) for v in zip(*exc)],
                "best_count": [None if i == oracle else n for i, n in enumerate(best)],
            })
    return out
