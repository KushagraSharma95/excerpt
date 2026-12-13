"""Predict stage: predicted cost per question of reading policies, from recorded outcomes.

Each question is priced with its actual outcome: a miss means one more call
that reads what the inner reader left out, and every tool call after the
first is an extra call. Costs are net of everything the policies share, in
fresh-input-token units and USD.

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
        rate, mean tokens per call and mean covered tokens of the question's
        calibration size group;
  10.   hindsight oracle: the cheaper of the two actual costs.
Policies 1 to 5 ignore prices. 5, 6, 8 and 9 were added after the first run
had been seen, so their results are exploratory.

The stage runs named scenarios. The main one counts a hit when every
evidence unit of one annotator was delivered, and a miss reads the
undelivered rest of the file: its tokens minus the file tokens the reader
covered. Two sensitivity scenarios change one assumption each, over the
regimes with a = 150 only: `lenient hits` (a hit needs one unit of one
annotator) and `whole-file follow-up` (a miss reads the whole file again).
Calibration, the decisions of the break-even rules and the tuned threshold
always follow the scenario's own rule and follow-up.

Costs are tier-aware: a session entirely at or below a profile's price tier
threshold, or entirely above it, is priced by the closed form (times the
factor above), and one that straddles it by the ledger. Each block counts
the test questions that needed the ledger.
"""
from __future__ import annotations

import math
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from . import costs
from .datasets import CALIBRATION, DATASETS, TEST
from .files import InputError, mean, read_jsonl, sha256, write_json
from .readers import PASSAGE_READERS
from .retrieval import LINES, PRIMARY
from .stats import Bootstrap

SUMMARY = "predict_summary.json"
RESAMPLES = 2000
REMAINDER, WHOLE_FILE = "remainder", "whole file"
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
ROW_FIELDS = ("doc_id", "dataset", "split", "variant", "reader", "file_tokens", "call_tokens",
              "hit", "any", "covered")


@dataclass(frozen=True)
class Scenario:
    """What counts as a hit (`hit`: every unit of an annotator; `any`: one
    unit), what a miss reads next, and the tool-call sizes it covers."""

    name: str
    rule: str
    follow: str
    a_values: Tuple[int, ...]


MAIN = Scenario("main", "hit", REMAINDER, A_VALUES)
SENSITIVITY = (Scenario("lenient hits", "any", REMAINDER, (150,)),
               Scenario("whole-file follow-up", "hit", WHOLE_FILE, (150,)))


@dataclass(frozen=True)
class Outcome:
    """What one inner reader did on one question."""

    doc_id: str
    f: int  # file tokens
    calls: Tuple[int, ...]  # tokens delivered per tool call
    hit: bool  # under the scenario's rule
    covered: int  # tokens of the file's own text delivered
    follow: str = REMAINDER  # what a miss reads next

    @property
    def rest(self) -> int:
        """What the follow-up call after a miss reads: the file text not yet
        delivered, or the whole file again."""
        return self.f if self.follow == WHOLE_FILE else self.f - self.covered

    @property
    def share(self) -> float:
        """Delivered tokens over file tokens."""
        return sum(self.calls) / self.f


def outcomes(rows: Sequence[dict], dataset: str, split: str, reader: str,
             scenario: Scenario = MAIN) -> List[Outcome]:
    return [Outcome(r["doc_id"], r["file_tokens"], tuple(r["call_tokens"]), r[scenario.rule],
                    r["covered"], scenario.follow)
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


def typical(outs: Sequence[Outcome]) -> Tuple[Tuple[float, ...], float]:
    """Mean tokens of each call, and mean covered tokens, over the outcomes
    with the most common number of calls (ties: fewer calls)."""
    n = Counter(len(o.calls) for o in outs)
    if not n:
        return (), 0.0
    k = min(n, key=lambda x: (-n[x], x))
    same = [o for o in outs if len(o.calls) == k]
    return (tuple(mean([float(o.calls[i]) for o in same]) for i in range(k)),
            mean([float(o.covered) for o in same]))


def mean_reads(outs: Sequence[Outcome]) -> Tuple[float, ...]:
    """Mean tokens of each call, over the outcomes `typical` uses."""
    return typical(outs)[0]


class Calibration:
    """What the policies take from one inner reader's calibration questions."""

    def __init__(self, outs: Sequence[Outcome], follow: str = REMAINDER):
        self.outs = list(outs)
        self.follow = follow
        self.q = miss_rate(self.outs)
        self.reads, self.covered = typical(self.outs)
        self.share_edges = cuts([o.share for o in self.outs], SHARE_BINS)
        self.size_edges = cuts([o.f for o in self.outs], SIZE_GROUPS)
        self.bins = grouped(self.outs, lambda o: o.share, self.share_edges)
        self.groups = grouped(self.outs, lambda o: o.f, self.size_edges)
        self.bin_q = [miss_rate(b) if len(b) >= MIN_GROUP else self.q for b in self.bins]
        self.group_rule = [typical(g) + (miss_rate(g),) if len(g) >= MIN_GROUP
                           else (self.reads, self.covered, self.q) for g in self.groups]

    def binned_q(self, o: Outcome) -> float:
        """The miss rate of the calibration questions in o's bin of delivered share."""
        return self.bin_q[bisect_right(self.share_edges, o.share)]

    def blind(self, f: int) -> Tuple[Tuple[float, ...], float, float]:
        """Mean reads, mean covered tokens and miss rate of the calibration
        size group of a file of f tokens."""
        return self.group_rule[bisect_right(self.size_edges, f)]

    def record(self) -> dict:
        """Overall values, and each bin and group with its edges and its own statistics."""
        bins = [{"lo": lo, "hi": hi, "count": len(b), "miss_rate": miss_rate(b)}
                for (lo, hi), b in zip(spans(self.share_edges), self.bins)]
        groups = []
        for (lo, hi), g in zip(spans(self.size_edges), self.groups):
            reads, covered = typical(g)
            groups.append({"lo": lo, "hi": hi, "count": len(g), "miss_rate": miss_rate(g),
                           "reads": list(reads), "covered": covered})
        return {"miss_rate": self.q, "reads": list(self.reads), "covered": self.covered,
                "share_bins": bins, "size_groups": groups}


class Prices:
    """Net costs of read sessions in one regime and profile, tier-aware.

    `ledger` counts the sessions priced on the ledger because they straddle
    the profile's price tier threshold.
    """

    def __init__(self, g: costs.Regime, p: costs.Profile):
        self.g, self.p = g, p
        self.ledger = 0

    def cost(self, reads: Sequence[float]) -> float:
        value, exact = costs.net_cost(list(reads), self.g, self.p)
        self.ledger += exact
        return value

    def expected(self, reads: Sequence[float], rest: float, q: float) -> float:
        """Expected cost of `reads` when a miss, with probability q, adds one call reading `rest`."""
        return (1 - q) * self.cost(reads) + q * self.cost(list(reads) + [rest])

    def whole(self, o: Outcome) -> float:
        return self.cost([o.f])

    def inner(self, o: Outcome) -> float:
        return self.cost(list(o.calls) + ([] if o.hit else [o.rest]))

    def decide(self, o: Outcome, q: float) -> bool:
        """Break-even rule: True to read with the inner reader, from what is known
        before answering (file size, the tokens the reader would deliver and
        cover, q)."""
        return self.expected(o.calls, o.rest, q) < self.whole(o)

    def decide_blind(self, f: int, cal: Calibration) -> bool:
        """Blind break-even rule: True to read with the inner reader, from the file
        size alone, with the mean reads, mean covered tokens and miss rate of
        its calibration size group."""
        reads, covered, q = cal.blind(f)
        rest = f if cal.follow == WHOLE_FILE else max(f - covered, 0)
        return self.expected(reads, rest, q) < self.cost([f])


def whole_cost(o: Outcome, g: costs.Regime, p: costs.Profile) -> float:
    return Prices(g, p).whole(o)


def inner_cost(o: Outcome, g: costs.Regime, p: costs.Profile) -> float:
    return Prices(g, p).inner(o)


def decide(o: Outcome, q: float, g: costs.Regime, p: costs.Profile) -> bool:
    return Prices(g, p).decide(o, q)


def decide_blind(f: int, cal: Calibration, g: costs.Regime, p: costs.Profile) -> bool:
    return Prices(g, p).decide_blind(f, cal)


def tuned_theta(outs: Sequence[Outcome], g: costs.Regime, p: costs.Profile) -> int:
    """The theta for which `whole up to theta` has the lowest mean actual cost on `outs`.

    Candidates are 0 (always inner, as every file has tokens) and every file
    size in `outs`; ties go to the smallest. With the outcomes sorted by
    size, a candidate's total is the always-inner total plus a prefix sum of
    whole minus inner costs, so only the prefix sums are compared.
    """
    pr = Prices(g, p)
    ordered = sorted(outs, key=lambda o: o.f)
    best, low, run = 0, 0, 0
    for i, o in enumerate(ordered):
        run += pr.whole(o) - pr.inner(o)
        if (i + 1 == len(ordered) or ordered[i + 1].f > o.f) and run < low:
            best, low = o.f, run
    return best


def policy_costs(outs: Sequence[Outcome], cal: Calibration, g: costs.Regime, p: costs.Profile
                 ) -> Tuple[Dict[str, List[Tuple[float, bool, bool]]], int, int]:
    """Per policy and question: (cost, read whole, relied on a partial read that
    missed); the tuned threshold; and how many questions needed the ledger."""
    theta = tuned_theta(cal.outs, g, p)
    out: Dict[str, List[Tuple[float, bool, bool]]] = {name: [] for name in POLICIES}
    pr = Prices(g, p)
    ledger = 0
    for o in outs:
        before = pr.ledger
        w, i = pr.whole(o), pr.inner(o)
        reads_whole = {
            "always whole": True,
            "always inner": False,
            "whole up to 1,200": o.f <= THRESHOLDS[0],
            "whole up to 4,000": o.f <= THRESHOLDS[1],
            "share rule 0.8": sum(o.calls) >= SHARE * o.f,
            "tuned threshold": o.f <= theta,
            "break-even": not pr.decide(o, cal.q),
            "break-even, binned q": not pr.decide(o, cal.binned_q(o)),
            "break-even, blind": not pr.decide_blind(o.f, cal),
            ORACLE: not i < w,
        }
        ledger += pr.ledger > before
        for name in POLICIES:
            out[name].append((w, True, False) if reads_whole[name] else (i, False, not o.hit))
    return out, theta, ledger


def regimes(a_values: Sequence[int] = A_VALUES) -> List[Tuple[int, int, int]]:
    return [(c, t, a) for a in a_values for c in C_VALUES for t in T_VALUES]


def best_passages(rows: Sequence[dict], dataset: str, calibration_split: str = CALIBRATION
                  ) -> Tuple[str, Dict[str, float]]:
    """The passage reader with the lowest mean always-inner cost on the
    calibration split, at the reference regime, in the main scenario."""
    ref = REFERENCE
    pr = Prices(costs.Regime(ref["C"], ref["T"], ref["a"]), costs.PROFILES[ref["profile"]])
    cand = {}
    for reader in PASSAGE_READERS:
        cand[reader] = mean([pr.inner(o) for o in outcomes(rows, dataset, calibration_split, reader)])
    return min(cand, key=lambda k: (cand[k], k)), cand


def load_rows(path: Path) -> List[dict]:
    """The rows of retrieval.jsonl, each checked for the fields this stage reads."""
    if not path.is_file():
        raise InputError(f"{path}: not found; run the retrieval stage first")
    rows = []
    for n, row in enumerate(read_jsonl(path), 1):
        missing = [k for k in ROW_FIELDS if k not in row]
        if missing:
            raise InputError(f"{path}: line {n}: missing {', '.join(missing)}")
        rows.append(row)
    return rows


def run_scenario(rows: Sequence[dict], scenario: Scenario, seed: int,
                 chosen: Optional[Dict[str, Tuple[str, Dict[str, float]]]] = None,
                 datasets: Sequence[str] = DATASETS, calibration_split: str = CALIBRATION,
                 test_split: str = TEST
                 ) -> Tuple[List[dict], List[dict], Dict[str, Tuple[str, Dict[str, float]]]]:
    """Calibration records and blocks of one scenario on `datasets`, calibrated
    on `calibration_split` and evaluated on `test_split`, and the passage
    reader chosen per dataset (taken from `chosen` when given)."""
    chosen = dict(chosen or {})
    blocks, calibration = [], []
    for dataset in datasets:
        if dataset not in chosen:
            chosen[dataset] = best_passages(rows, dataset, calibration_split)
        passage, cand = chosen[dataset]
        readers = {"bm25-nodes@4": "bm25-nodes@4", "best passages": passage, "grep-2call": "grep-2call"}
        test = {k: outcomes(rows, dataset, test_split, v, scenario) for k, v in readers.items()}
        docs = [o.doc_id for o in test["bm25-nodes@4"]]
        if not docs:
            continue
        boot = Bootstrap(len(docs), docs, RESAMPLES, seed=f"{seed}|predict|{dataset}")
        for inner, reader in readers.items():
            if [o.doc_id for o in test[inner]] != docs:
                raise InputError("readers answered different questions")
            cal = Calibration(outcomes(rows, dataset, calibration_split, reader, scenario), scenario.follow)
            calibration.append({"dataset": dataset, "inner": inner, "reader": reader,
                                "test_questions": len(docs), "test_docs": boot.k,
                                "calibration_questions": len(cal.outs),
                                "passage_candidates": cand if inner == "best passages" else None,
                                **cal.record()})
            blocks += _blocks(dataset, inner, cal, test[inner], boot, scenario.a_values)
    return calibration, blocks, chosen


def run(out: Path, seed: int = 0) -> dict:
    path = out / LINES
    rows = load_rows(path)
    result: Dict[str, object] = {
        "policies": list(POLICIES), "price_blind": list(PRICE_BLIND), "added": list(ADDED),
        "inner": list(INNER), "mode": REMAINDER, "min_group": MIN_GROUP,
        "reference": REFERENCE, "resamples": RESAMPLES, "seed": seed,
        "input_sha256": sha256(path),
        "constants": {"u": costs.Regime(0, 0).u, "ans": costs.Regime(0, 0).ans,
                      "d": costs.Regime(0, 0).d, "e": costs.Regime(0, 0).e},
        "usd_per_mtok": {n: costs.PROFILES[n].usd_per_mtok for n in costs.CACHED},
        "tiers": {n: list(costs.PROFILES[n].tier) for n in costs.CACHED if costs.PROFILES[n].tier},
    }
    calibration, blocks, chosen = run_scenario(rows, MAIN, seed)
    result["calibration"] = calibration
    result["blocks"] = blocks
    result["regret"] = regret(blocks)
    result["ledger_questions"] = sum(b["ledger_questions"] for b in blocks)
    sensitivity = []
    for sc in SENSITIVITY:
        cal, bs, _ = run_scenario(rows, sc, seed, chosen)
        sets = {k: v for k, v in REGIME_SETS.items() if set(v) <= set(sc.a_values)}
        sensitivity.append({
            "name": sc.name, "rule": sc.rule, "follow": sc.follow, "a_values": list(sc.a_values),
            "calibration": [{k: c[k] for k in ("dataset", "inner", "reader", "calibration_questions",
                                                "test_questions", "miss_rate")} for c in cal],
            "regret": regret(bs, sets),
            "blocks": [b for b in bs if b["profile"] == REFERENCE["profile"]
                       and all(b[k] == REFERENCE[k] for k in ("C", "T", "a"))],
            "ledger_questions": sum(b["ledger_questions"] for b in bs),
        })
    result["sensitivity"] = sensitivity
    write_json(out / SUMMARY, result)
    return result


def _blocks(dataset: str, inner: str, cal: Calibration, outs: Sequence[Outcome],
            boot: Bootstrap, a_values: Sequence[int] = A_VALUES) -> List[dict]:
    """One block per cached profile and regime. Profiles with the same prices
    and tier have the same costs in these units, so they share one computation."""
    out, done = [], {}
    for name in costs.CACHED:
        p = costs.PROFILES[name]
        for c, t, a in regimes(a_values):
            key = (p.w, p.r, p.o, p.tier, c, t, a)
            if key not in done:
                done[key] = block(cal, outs, costs.Regime(c, t, a), p, boot)
            out.append({"dataset": dataset, "inner": inner, "profile": name, "C": c, "T": t, "a": a,
                        **done[key]})
    return out


def block(cal: Calibration, outs: Sequence[Outcome], g: costs.Regime, p: costs.Profile,
          boot: Bootstrap) -> dict:
    """Means per policy, in POLICIES order, and break-even minus each other
    non-oracle policy, per question, with a document bootstrap interval."""
    per, theta, ledger = policy_costs(outs, cal, g, p)
    cost = {k: [x[0] for x in v] for k, v in per.items()}
    be = cost["break-even"]
    return {
        "cost": [mean(cost[k]) for k in POLICIES],
        "whole_share": [mean([1.0 if x[1] else 0.0 for x in per[k]]) for k in POLICIES],
        "missed_share": [mean([1.0 if x[2] else 0.0 for x in per[k]]) for k in POLICIES],
        "tuned_theta": theta,
        "ledger_questions": ledger,
        "be_minus": {k: list(boot.mean_ci([x - y for x, y in zip(be, cost[k])]))
                     for k in POLICIES if k not in ("break-even", ORACLE)},
    }


def regret(blocks: Sequence[dict], regime_sets: Optional[Dict[str, Sequence[int]]] = None) -> List[dict]:
    """Per dataset, inner reader, profile and regime set, for each policy in
    POLICIES order: regret, (cost - oracle) / oracle, and excess, cost / best - 1
    where best is the cheapest price-blind policy, each as a mean and a max
    over the set's regimes; and the number of regimes in which the policy is
    the cheapest non-oracle policy (ties count for each; none for the oracle)."""
    regime_sets = REGIME_SETS if regime_sets is None else regime_sets
    oracle = POLICIES.index(ORACLE)
    blind = [POLICIES.index(k) for k in PRICE_BLIND]
    by: Dict[Tuple[str, str, str], List[dict]] = defaultdict(list)
    for b in blocks:
        by[(b["dataset"], b["inner"], b["profile"])].append(b)
    out = []
    for (dataset, inner, profile), bs in by.items():
        for label, a_values in regime_sets.items():
            sel = [b["cost"] for b in bs if b["a"] in a_values]
            if not sel:
                continue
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
