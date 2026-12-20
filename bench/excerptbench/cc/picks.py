"""What more the records of a plan's sessions say, all of it chosen after the sessions ran (`cc picks`).

`cc analyse` holds the measures that were set before the sessions ran. Both
arms ran for every question, so the same records say more: how a constant
guess of the cheaper arm compares with the predictions M and C, what each
way of picking one arm per question would have cost, what the
size-conditioned break-even rule of the offline test would have picked, and
what the cost formulas say for a larger context. Nothing here has a bar or a
verdict.

The pairs are the complete pairs of `cc analyse` (`complete_pairs`), in the
plan's order of questions (`study.plan_questions`); a session's measured
cost is `analyse.measured`. Of a question's prediction, `hit` is its offline
judgement, `file_tokens` its file size F and `nodes_tokens` its own read size
S. "Nodes" is the arm that starts from the top sections, "whole" the arm that
starts from the whole file, and "cheaper" always means strictly cheaper in
measured cost. One resampling plan serves every interval:
`stats.Bootstrap(len(pairs), [doc_of[q] for q in pairs], resamples, seed)`
with the pairs in the plan's order, which decides the documents a resample
draws. An interval of a share or of a mean difference is
`Bootstrap.mean_ci`. Every ratio is the sum of one cost series over the sum
of another, minus 1; its interval is the 2.5th and 97.5th `stats.percentile`
of `Bootstrap.resampled_ratios`, minus 1, and null when a resample's
denominator sum is 0.

Before anything is computed: `check_params` (the parameters name the plan's
model and are the file whose SHA-256 the predictions' manifest names),
`check_predictions` (the cost formulas give every M and C of the predictions
file, compared as the file stores them), `calibration_record` (the offline
run's calibration of the reader `study.NODES`) and `contexts` with
`check_contexts`; with no complete pair there is nothing to pick from. Each
refusal is a PicksError. After the forecast, `forecast_check` compares it at
the context 0 with the M predictions, and a difference is refused too.

Predicted costs (`forecast.costs`) are exact fractions, converted to floats
once; sums of floats use `math.fsum`. So the output has the same bytes on
every run and on every Python version the package supports.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from bisect import bisect_right
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import predict, stats
from ..files import InputError
from . import analyse, forecast, strictjson, study
from . import plan as plans
from .spec import ARMS, profile

PICKS_JSON = "picks.json"
PICKS_MD = "picks.md"
CONTEXTS = (0, 20000, 50000, 100000, 150000)  # the default extra tokens of context of the forecast
PREDICTIONS = ("M", "C")
SIZE_RULE = "size rule"
TOLD = "size rule, told the shares"
RULES = (SIZE_RULE, TOLD)
THRESHOLD_PICKS = tuple(f"whole up to {t:,}" for t in predict.THRESHOLDS)  # named as in predict.POLICIES
BEST_THRESHOLD = "best threshold in hindsight"
PICKS = ("always whole", "always nodes", "hindsight", "follows M", "follows C") + RULES + THRESHOLD_PICKS + (
    BEST_THRESHOLD,)
BEST_START = "best start per question"
PERCENTILES = (1, 5, 25, 50, 75, 95, 99)
ABOVE = tuple(Fraction(k, 10) for k in range(3, 10))  # break-even values counted above 0.3, 0.4, ..., 0.9
LOW, HIGH = 0.025, 0.975  # the percentiles of a ratio's interval
GROUP_KEYS = ("lo", "hi", "count", "miss_rate", "reads")
BELOW_LIMIT = f"below 10^{strictjson.MAX_DIGITS} in magnitude"  # forecast.LIMIT, the bound of _number

Record = Dict[str, Any]
Costs = Dict[str, Fraction]


class PicksError(InputError):
    """The inputs of `cc picks` do not belong together, or there is nothing to pick from."""


# ---------------------------------------------------------------- small rules

def _count(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _number(value: Any) -> bool:
    """An integer or an exact decimal below forecast.LIMIT in magnitude; a boolean is not a number."""
    return isinstance(value, (int, Fraction)) and not isinstance(value, bool) and abs(value) < forecast.LIMIT


def _share(value: Any) -> bool:
    return _number(value) and 0 <= value <= 1


def _one_read(value: Any) -> bool:
    return isinstance(value, list) and len(value) == 1 and _number(value[0]) and value[0] > 0


def _plain(value: Any) -> Any:
    """An exact fraction as a float; an integer or None as it is."""
    return float(value) if isinstance(value, Fraction) else value


def _cheaper(cost: Dict[Tuple[str, str], float], q: str) -> Optional[str]:
    """The strictly cheaper arm of a pair by measured cost, or None on a tie: the sign of whole - nodes, as
    `analyse.b2` takes it."""
    d = cost[(q, "whole")] - cost[(q, "nodes")]
    return "nodes" if d > 0 else "whole" if d < 0 else None


def _called(prediction: Dict[str, float]) -> Optional[str]:
    """The arm a prediction (M or C of one question) calls for: the sign of its whole - nodes, or None for a
    predicted difference of zero."""
    d = prediction["whole"] - prediction["nodes"]
    return "nodes" if d > 0 else "whole" if d < 0 else None


def _share_ci(flags: Sequence[bool], boot: stats.Bootstrap) -> Tuple[float, List[float]]:
    mean, lo, hi = boot.mean_ci([1.0 if f else 0.0 for f in flags])
    return mean, [lo, hi]


def ratio(numerators: Sequence[float], denominators: Sequence[float], boot: stats.Bootstrap) -> Record:
    """sum(numerators) / sum(denominators) - 1 and its interval: the 2.5th and 97.5th `stats.percentile` of
    `boot.resampled_ratios`, minus 1. Both are null when the sum of the denominators is 0; the interval is
    null when that of a resample is."""
    total = math.fsum(denominators)
    if total == 0:
        return {"ratio": None, "interval": None}
    resampled = boot.resampled_ratios(numerators, denominators)
    interval = None if any(r is None for r in resampled) else [stats.percentile(resampled, LOW) - 1,
                                                               stats.percentile(resampled, HIGH) - 1]
    return {"ratio": math.fsum(numerators) / total - 1, "interval": interval}


class Prices:
    """`forecast.costs` with the parameters' `prefix_read` raised by a context, each computed once."""

    def __init__(self, params: Dict[str, Any], model: str):
        self.params, self.model = params, model
        self._known: Dict[Tuple[int, int, Any], Costs] = {}

    def at(self, context: int, file_tokens: int, read: Any) -> Costs:
        """whole0, whole1, nodes0 and nodes1 of a file of `file_tokens` and a first read of `read` tokens."""
        key = (context, file_tokens, read)
        if key not in self._known:
            p = dict(self.params, prefix_read=self.params["prefix_read"] + context)
            self._known[key] = forecast.costs(p, file_tokens, read, self.model)
        return self._known[key]


# ---------------------------------------------------------------- inputs and checks

def contexts(values: Sequence[Any]) -> List[int]:
    """The contexts of the forecast, sorted. PicksError unless each is a non-negative integer below
    forecast.LIMIT (at most 15 digits) and none is given twice."""
    for x in values:
        if not _count(x) or x >= forecast.LIMIT:
            raise PicksError(f"a context must be a non-negative integer of at most 15 digits, not {x!r}")
    out = sorted(values)
    for a, b in zip(out, out[1:]):
        if a == b:
            raise PicksError(f"--context gives {a} twice; the contexts must differ")
    return out


def check_contexts(values: Sequence[int], params: Dict[str, Any]) -> None:
    """PicksError unless every context keeps the raised prefix_read below forecast.LIMIT."""
    for x in values:
        if params["prefix_read"] + x >= forecast.LIMIT:
            raise PicksError(f"the context {x} raises prefix_read ({float(params['prefix_read'])}) to "
                             f"{float(params['prefix_read'] + x)}, which is not below {forecast.LIMIT}")


def check_params(plan: Dict[str, Any], manifest: Dict[str, Any], params: Dict[str, Any], params_sha: str) -> None:
    """PicksError unless the parameters name the plan's model and the predictions' manifest names their file's
    SHA-256 as `params_sha256` (a manifest without that key is refused)."""
    if params["model"] != plan["model"]:
        raise PicksError(f"the parameters are for {params['model']}, the plan runs {plan['model']}")
    if "params_sha256" not in manifest:
        raise PicksError("the predictions' manifest has no params_sha256, so it does not say which parameters "
                         "the predictions were made from")
    if manifest["params_sha256"] != params_sha:
        raise PicksError(f"the parameters file has the SHA-256 {forecast.short(params_sha)}; the predictions were "
                         f"made from the parameters with the SHA-256 {forecast.short(manifest['params_sha256'])}")


def check_predictions(plan: Dict[str, Any], pred: Dict[str, Dict[str, Any]], params: Dict[str, Any],
                      prices: Prices) -> int:
    """For every question of the plan, in its order: `file_tokens` and `nodes_tokens` are counts, and
    `forecast.costs` and `forecast.predictions_of` on the parameters give the M and C of the predictions file,
    rounded half up to 2 decimals as the file stores them. Returns how many values were compared; PicksError
    names the first that differs."""
    compared = 0
    for q in study.plan_questions(plan):
        line = pred[q]
        for key in ("file_tokens", "nodes_tokens"):
            if not _count(line.get(key)):
                raise PicksError(f"the prediction of question {q} has no {key} as a count (a non-negative "
                                 f"integer)")
        exact = forecast.predictions_of(prices.at(0, line["file_tokens"], line["nodes_tokens"]), line["hit"],
                                        params)
        for m in PREDICTIONS:
            for arm in ARMS:
                given = forecast.decimals(exact[m][arm], 2)
                if given != line[m][arm]:
                    raise PicksError(f"question {q}: the parameters give {m} {arm} {given}, the predictions file "
                                     f"{line[m][arm]}; the predictions were not made from these parameters")
                compared += 1
    return compared


def load_calibration(path: Path) -> Tuple[Any, str]:
    """The summary of an offline run (`confirm_summary.json`) read with `strictjson`, its decimals as exact
    fractions, and the file's SHA-256."""
    path = Path(path)
    try:
        data = path.read_bytes()
        summary = strictjson.loads(data.decode("utf-8"), parse_float=Fraction)
    except OSError as e:
        raise PicksError(f"cannot read the calibration {path}: {e.strerror or e}") from None
    except ValueError as e:  # not UTF-8, not strict JSON
        raise PicksError(f"{path}: not the summary of an offline run ({e})") from None
    return summary, hashlib.sha256(data).hexdigest()


def calibration_record(summary: Any) -> Record:
    """The one record of the summary's list `calibration` whose `reader` is `study.NODES`, after checking it:
    `miss_rate` from 0 to 1, `reads` a list of one positive number (the reader makes one call), and
    `size_groups` a non-empty list of objects, each with the keys `lo`, `hi`, `count` (a count), `miss_rate`
    and `reads`. The groups are contiguous and increasing: the first `lo` is 0, each `lo` is the `hi` before
    it, each `hi` is above its `lo`, and only the last `hi` is null (no upper end). Only a group of at least
    predict.MIN_GROUP calibration questions needs its own `miss_rate` (0 to 1) and `reads` (one positive
    number): a smaller group uses the record's overall values (`rule_groups`), so the offline run may give
    it a null miss rate and no reads. Numbers are below forecast.LIMIT in magnitude (`BELOW_LIMIT` in
    the messages). PicksError names the first thing that is wrong."""
    where = "the calibration summary"
    if not isinstance(summary, dict) or not isinstance(summary.get("calibration"), list):
        raise PicksError(f"{where} has no list calibration")
    found = [r for r in summary["calibration"] if isinstance(r, dict) and r.get("reader") == study.NODES]
    if len(found) != 1:
        raise PicksError(f"{where}: the list calibration holds {len(found)} records of the reader {study.NODES}; "
                         f"exactly one is needed")
    rec = found[0]
    where = f"{where}: the record of {study.NODES}"
    if not _share(rec.get("miss_rate")):
        raise PicksError(f"{where}: miss_rate must be a number from 0 to 1")
    if not _one_read(rec.get("reads")):
        raise PicksError(f"{where}: reads must be a list of exactly one positive number {BELOW_LIMIT} (the "
                         f"reader makes one call)")
    groups = rec.get("size_groups")
    if not isinstance(groups, list) or not groups:
        raise PicksError(f"{where}: size_groups must be a non-empty list")
    for i, g in enumerate(groups):
        at = f"{where}: size group {i}"
        if not isinstance(g, dict):
            raise PicksError(f"{at} must be an object")
        missing = [k for k in GROUP_KEYS if k not in g]
        if missing:
            raise PicksError(f"{at} has no {missing[0]}")
        last = i == len(groups) - 1
        if not _number(g["lo"]):
            raise PicksError(f"{at}: lo must be a number {BELOW_LIMIT}")
        if last and g["hi"] is not None:
            raise PicksError(f"{at} is the last; its hi must be null (no upper end)")
        if not last and not _number(g["hi"]):
            raise PicksError(f"{at}: hi must be a number {BELOW_LIMIT}; only the last group's hi is null")
        if not _count(g["count"]):
            raise PicksError(f"{at}: count must be a non-negative integer")
        if g["count"] >= predict.MIN_GROUP and not _share(g["miss_rate"]):
            raise PicksError(f"{at}: miss_rate must be a number from 0 to 1 (the group has {g['count']} "
                             f"calibration questions, at least {predict.MIN_GROUP})")
        if g["count"] >= predict.MIN_GROUP and not _one_read(g["reads"]):
            raise PicksError(f"{at}: reads must be a list of exactly one positive number {BELOW_LIMIT} (the "
                             f"group has {g['count']} calibration questions, at least {predict.MIN_GROUP})")
        if i == 0 and g["lo"] != 0:
            raise PicksError(f"{at}: lo must be 0")
        if i > 0 and g["lo"] != groups[i - 1]["hi"]:
            raise PicksError(f"{at}: lo {_plain(g['lo'])} is not the hi {_plain(groups[i - 1]['hi'])} of the group "
                             f"before; the groups must be contiguous")
        if not last and not g["hi"] > g["lo"]:
            raise PicksError(f"{at}: hi {_plain(g['hi'])} must be above lo {_plain(g['lo'])}")
    return rec


def complete_pairs(records: Dict[forecast.Key, Record], plan: Dict[str, Any]
                   ) -> Tuple[List[str], Dict[str, Dict[str, Record]], Dict[Tuple[str, str], float]]:
    """The complete pairs of `analyse.analyse` in the plan's order of questions, the usable records by arm and
    question, and the measured cost (`analyse.measured`) of every record of the plan's sessions."""
    questions = study.plan_questions(plan)
    mine = forecast.plan_records(records, plan)[0]
    cost = {(r["qid"], r["arm"]): analyse.measured(r, plan["model"])[0] for r in mine}
    good = [r for r in mine if forecast.usable(r)]
    by_arm = {arm: {r["qid"]: r for r in good if r["arm"] == arm} for arm in ARMS}
    return [q for q in questions if all(q in by_arm[arm] for arm in ARMS)], by_arm, cost


# ---------------------------------------------------------------- the sections

def guess(pairs: Sequence[str], pred: Dict[str, Dict[str, Any]], cost: Dict[Tuple[str, str], float],
          boot: stats.Bootstrap) -> Record:
    """The constant guess "this arm is the cheaper one" of each arm against the predictions.

    Per arm: the pairs in which the guess is right (a tie is wrong for both), the share and its interval.
    `best` is the arm right in more pairs, the first of spec.ARMS on equal counts. Per prediction: how many
    pairs it calls for nodes, for whole and for neither (a predicted difference of zero); `right` as
    `analyse.b2` counts it, the share and its interval; `minus_best`, the mean of (prediction right) - (best
    guess right), each 1 or 0, and its interval; and `differs`, the pairs in which the prediction does not
    call for the best guess's arm, with how many of them the prediction and the best guess get right."""
    cheaper = [_cheaper(cost, q) for q in pairs]
    right_of = {arm: [c == arm for c in cheaper] for arm in ARMS}
    arms = {}
    for arm in ARMS:
        share, interval = _share_ci(right_of[arm], boot)
        arms[arm] = {"right": sum(right_of[arm]), "share": share, "interval": interval}
    best = max(ARMS, key=lambda a: arms[a]["right"])  # the first of the arms right in the most pairs
    out = {}
    for m in PREDICTIONS:
        called = [_called(pred[q][m]) for q in pairs]
        right = [a is not None and a == c for a, c in zip(called, cheaper)]
        share, interval = _share_ci(right, boot)
        mean, lo, hi = boot.mean_ci([float(r) - float(b) for r, b in zip(right, right_of[best])])
        differs = [i for i, a in enumerate(called) if a != best]
        out[m] = {"calls": {"nodes": called.count("nodes"), "whole": called.count("whole"),
                            "neither": called.count(None)},
                  "right": sum(right), "share": share, "interval": interval,
                  "minus_best": mean, "minus_best_interval": [lo, hi],
                  "differs": {"pairs": len(differs), "prediction_right": sum(right[i] for i in differs),
                              "best_right": sum(right_of[best][i] for i in differs)}}
    return {"arms": arms, "best": best, "predictions": out}


def best_threshold(pairs: Sequence[str], sizes: Dict[str, int], cost: Dict[Tuple[str, str], float]) -> int:
    """The threshold t, among 0 and the file sizes of the pairs, for which "whole where F <= t" has the lowest
    total measured cost, the smallest such t on a tie. Totals are compared exactly: the total of always nodes
    plus, over the pairs with F <= t, whole minus nodes."""
    order = sorted(pairs, key=lambda q: sizes[q])
    best, low, run, i = 0, None, Fraction(0), 0
    for t in sorted({0} | {sizes[q] for q in pairs}):
        while i < len(order) and sizes[order[i]] <= t:
            run += Fraction(cost[(order[i], "whole")]) - Fraction(cost[(order[i], "nodes")])
            i += 1
        if low is None or run < low:
            best, low = t, run
    return best


def pick_arms(pairs: Sequence[str], pred: Dict[str, Dict[str, Any]], cost: Dict[Tuple[str, str], float],
              rule_whole: Dict[str, List[bool]], threshold: int) -> Dict[str, List[str]]:
    """The arm each pick names for each pair, by the names of PICKS: whole, nodes, the cheaper arm (whole on a
    tie), nodes where M (C) predicts nodes strictly cheaper, the two rules (`rule_whole` says where each
    starts whole), whole where F <= each of predict.THRESHOLDS, and whole where F <= `threshold`."""
    sizes = [pred[q]["file_tokens"] for q in pairs]

    def up_to(t: int) -> List[str]:
        return ["whole" if f <= t else "nodes" for f in sizes]
    out = {"always whole": ["whole"] * len(pairs), "always nodes": ["nodes"] * len(pairs),
           "hindsight": ["nodes" if _cheaper(cost, q) == "nodes" else "whole" for q in pairs]}
    for m in PREDICTIONS:
        out[f"follows {m}"] = ["nodes" if pred[q][m]["nodes"] < pred[q][m]["whole"] else "whole" for q in pairs]
    for rule in RULES:
        out[rule] = ["whole" if w else "nodes" for w in rule_whole[rule]]
    for name, t in zip(THRESHOLD_PICKS, predict.THRESHOLDS):
        out[name] = up_to(t)
    out[BEST_THRESHOLD] = up_to(threshold)
    return out


def picks_section(pairs: Sequence[str], arms: Dict[str, List[str]], cost: Dict[Tuple[str, str], float],
                  boot: stats.Bootstrap) -> List[Record]:
    """Per pick, in the order of PICKS: `whole` (questions it starts from the whole file), `mean` (measured cost
    per pair), `cheaper_arm` (pairs in which the picked arm is the cheaper one), and its total over that of
    always nodes (`against_nodes`), of always whole (`against_whole`) and of hindsight (`over_hindsight`),
    each minus 1 with its interval."""
    cheaper = [_cheaper(cost, q) for q in pairs]
    series = {name: [cost[(q, a)] for q, a in zip(pairs, arms[name])] for name in PICKS}
    return [{"name": name, "whole": arms[name].count("whole"), "mean": math.fsum(series[name]) / len(pairs),
             "cheaper_arm": sum(1 for a, c in zip(arms[name], cheaper) if a == c),
             "against_nodes": ratio(series[name], series["always nodes"], boot),
             "against_whole": ratio(series[name], series["always whole"], boot),
             "over_hindsight": ratio(series[name], series["hindsight"], boot)} for name in PICKS]


def rule_groups(rec: Record) -> List[Record]:
    """The size groups of a calibration record as the rule takes them: lo, hi, count and `fallback`, and the
    miss rate and read size it uses: the group's own, or for a group of fewer than predict.MIN_GROUP
    calibration questions (fallback) the record's overall ones, as `predict.Calibration.group_rule`."""
    out = []
    for g in rec["size_groups"]:
        fallback = g["count"] < predict.MIN_GROUP
        out.append({"lo": g["lo"], "hi": g["hi"], "count": g["count"], "fallback": fallback,
                    "miss_rate": rec["miss_rate"] if fallback else g["miss_rate"],
                    "read": rec["reads"][0] if fallback else g["reads"][0]})
    return out


def group_of(groups: Sequence[Record], file_tokens: int) -> int:
    """The index of the group with lo <= F < hi: `bisect_right` on the upper ends, as
    `predict.Calibration.blind`."""
    return bisect_right([g["hi"] for g in groups[:-1]], file_tokens)


def follow_up(q: Any, params: Dict[str, Any], told: bool) -> Any:
    """The probability of the follow-up read that a rule with the miss rate q takes: q itself (a miss is
    followed by the rest of the file, a hit by nothing), or, told the shares, q * p_back_miss + (1 - q) *
    p_back_hit."""
    return q * params["p_back_miss"] + (1 - q) * params["p_back_hit"] if told else q


def starts_nodes(c: Costs, p: Any) -> bool:
    """Whether a rule starts from nodes: (1 - p) * nodes0 + p * nodes1 < whole0, exactly (a tie starts
    whole)."""
    return (1 - p) * c["nodes0"] + p * c["nodes1"] < c["whole0"]


def rule_whole(prices: Prices, context: int, groups: Sequence[Record], params: Dict[str, Any],
               sizes: Sequence[int]) -> Dict[str, List[bool]]:
    """Per rule, whether it starts each file from the whole file, deciding with the session costs at the
    context of a first read of its size group's read size."""
    out: Dict[str, List[bool]] = {rule: [] for rule in RULES}
    for f in sizes:
        g = groups[group_of(groups, f)]
        c = prices.at(context, f, g["read"])
        for rule in RULES:
            out[rule].append(not starts_nodes(c, follow_up(g["miss_rate"], params, rule == TOLD)))
    return out


def size_rule_section(rec: Record, calibration_sha: str, groups: Sequence[Record], sizes: Sequence[int],
                      whole: Dict[str, List[bool]]) -> Record:
    """The calibration's SHA-256, overall miss rate and read size; per group lo, hi, count, the miss rate and
    read it uses, `fallback`, the questions of the pairs in it and how many of them each rule starts from the
    whole file; per rule the largest file it starts whole and the smallest it starts from nodes."""
    index = [group_of(groups, f) for f in sizes]
    rows = []
    for i, g in enumerate(groups):
        mine = [k for k, j in enumerate(index) if j == i]
        rows.append({"lo": _plain(g["lo"]), "hi": _plain(g["hi"]), "count": g["count"],
                     "miss_rate": float(g["miss_rate"]), "read": float(g["read"]), "fallback": g["fallback"],
                     "questions": len(mine), "whole": {rule: sum(1 for k in mine if whole[rule][k]) for rule in RULES}})
    ends = {}
    for rule in RULES:
        started = [f for f, w in zip(sizes, whole[rule]) if w]
        others = [f for f, w in zip(sizes, whole[rule]) if not w]
        ends[rule] = {"largest_whole": max(started) if started else None,
                      "smallest_nodes": min(others) if others else None}
    return {"calibration_sha256": calibration_sha, "miss_rate": float(rec["miss_rate"]),
            "read": float(rec["reads"][0]), "min_group": predict.MIN_GROUP, "groups": rows, "rules": ends}


def break_even(prices: Prices, questions: Sequence[Tuple[int, int]], rec: Record,
               groups: Sequence[Record]) -> Record:
    """Per question (F, S): with c = forecast.costs at the parameters, q* = (whole0 - nodes0) / (nodes1 -
    nodes0), the probability of the follow-up read up to which starting from nodes stays cheaper in
    expectation; undefined (and counted) when nodes1 <= nodes0. The smallest and largest value, the
    percentiles of PERCENTILES (`stats.percentile`), the number of values above each of ABOVE, and beside them
    the calibration's overall miss rate and the smallest and largest miss rate the groups use."""
    values = []
    for f, s in questions:
        c = prices.at(0, f, s)
        if c["nodes1"] > c["nodes0"]:
            values.append((c["whole0"] - c["nodes0"]) / (c["nodes1"] - c["nodes0"]))
    floats = [float(v) for v in values]
    used = [g["miss_rate"] for g in groups]
    return {"questions": len(values), "undefined": len(questions) - len(values),
            "smallest": min(floats) if floats else None, "largest": max(floats) if floats else None,
            "percentiles": [{"percentile": k, "value": stats.percentile(floats, k / 100) if floats else None}
                            for k in PERCENTILES],
            "above": [{"above": float(x), "questions": sum(1 for v in values if v > x)} for x in ABOVE],
            "calibration_miss_rate": float(rec["miss_rate"]), "group_miss_rate_min": float(min(used)),
            "group_miss_rate_max": float(max(used))}


def endings(pairs: Sequence[str], nodes: Dict[str, Record], pred: Dict[str, Dict[str, Any]],
            cost: Dict[Tuple[str, str], float]) -> Record:
    """How the nodes session of each pair ended (`analyse.whole_by_end`). Per ending: pairs, pairs in which
    nodes is the cheaper arm, the mean measured cost of the nodes and of the whole sessions, and their totals'
    ratio minus 1 (null for no pair). The offline judgement (hit, miss) by ending. `rates`: the share of nodes
    sessions with the whole file by the end among the offline hits and among the offline misses, with the two
    counts and the Wilson interval (`analyse.wilson`); null over no session."""
    ended = {q: analyse.whole_by_end(nodes[q]) for q in pairs}
    groups = {}
    for name, flag in (("whole_by_end", True), ("not_whole_by_end", False)):
        qs = [q for q in pairs if ended[q] is flag]
        n_total = math.fsum(cost[(q, "nodes")] for q in qs)
        w_total = math.fsum(cost[(q, "whole")] for q in qs)
        groups[name] = {"pairs": len(qs), "nodes_cheaper": sum(1 for q in qs if _cheaper(cost, q) == "nodes"),
                        "mean_nodes": n_total / len(qs) if qs else None,
                        "mean_whole": w_total / len(qs) if qs else None,
                        "nodes_over_whole": n_total / w_total - 1 if w_total else None}
    offline, rates = {}, {}
    for name, hit in (("hit", True), ("miss", False)):
        qs = [q for q in pairs if pred[q]["hit"] is hit]
        k = sum(1 for q in qs if ended[q])
        offline[name] = {"whole_by_end": k, "not_whole_by_end": len(qs) - k}
        rates[f"offline_{name}"] = {"sessions": len(qs), "whole_by_end": k, "rate": k / len(qs) if qs else None,
                                    "interval": analyse.wilson(k, len(qs))}
    return {"groups": groups, "offline": offline, "rates": rates}


def totals(pairs: Sequence[str], pred: Dict[str, Dict[str, Any]], cost: Dict[Tuple[str, str], float]) -> Record:
    """For each prediction and arm, the sum of the predicted costs of the pairs over the sum of the measured
    ones, minus 1; and the sum of nodes over the sum of whole, minus 1, predicted (M, C) and measured."""
    def over(a: float, b: float) -> Optional[float]:
        return a / b - 1 if b else None
    measured = {arm: math.fsum(cost[(q, arm)] for q in pairs) for arm in ARMS}
    predicted = {m: {arm: math.fsum(pred[q][m][arm] for q in pairs) for arm in ARMS} for m in PREDICTIONS}
    nodes_over_whole = {m: over(predicted[m]["nodes"], predicted[m]["whole"]) for m in PREDICTIONS}
    nodes_over_whole["measured"] = over(measured["nodes"], measured["whole"])
    return {"predicted_over_measured": {m: {arm: over(predicted[m][arm], measured[arm]) for arm in ARMS}
                                        for m in PREDICTIONS},
            "nodes_over_whole": nodes_over_whole}


def starts(prices: Prices, context: int, questions: Sequence[Tuple[int, int, bool]],
           rates: Optional[Dict[bool, Fraction]]) -> List[Tuple[Fraction, Fraction, Optional[Fraction]]]:
    """Per question (F, S, offline hit), with its own costs at the context: the whole start (whole0), the nodes
    start charged under the scenario main (nodes0 after an offline hit, nodes1 after a miss) and under the
    scenario measured ((1 - r) * nodes0 + r * nodes1, with r the rate for the question's offline judgement;
    None without the rates)."""
    out = []
    for f, s, hit in questions:
        c = prices.at(context, f, s)
        measured = None if rates is None else (1 - rates[hit]) * c["nodes0"] + rates[hit] * c["nodes1"]
        out.append((c["whole0"], c["nodes0"] if hit else c["nodes1"], measured))
    return out


def scenario(whole: Sequence[Fraction], nodes: Sequence[Fraction], rule_whole: Dict[str, List[bool]]) -> Record:
    """The mean cost of always whole and of always nodes, nodes over whole minus 1, `better` (the arm with the
    lower mean, whole on a tie), and for each rule and for the best start per question (min(whole start,
    charged nodes start)) its mean and that mean over the better arm's minus 1."""
    n = len(whole)
    w_total, n_total = sum(whole, Fraction(0)), sum(nodes, Fraction(0))
    low = min(w_total, n_total)

    def over(total: Fraction) -> Optional[float]:
        return float(total / low - 1) if low else None
    out: Record = {"always_whole": float(w_total / n), "always_nodes": float(n_total / n),
                   "nodes_over_whole": float(n_total / w_total - 1) if w_total else None,
                   "better": "nodes" if n_total < w_total else "whole"}
    for rule in RULES:
        total = sum((w if start_whole else c for w, c, start_whole in zip(whole, nodes, rule_whole[rule])),
                    Fraction(0))
        out[rule] = {"mean": float(total / n), "over_better": over(total)}
    total = sum((min(w, c) for w, c in zip(whole, nodes)), Fraction(0))
    out[BEST_START] = {"mean": float(total / n), "over_better": over(total)}
    return out


def forecast_section(prices: Prices, values: Sequence[int], questions: Sequence[Tuple[int, int, bool]],
                     groups: Sequence[Record], params: Dict[str, Any],
                     rates: Optional[Dict[bool, Fraction]]) -> List[Record]:
    """Per context X: the parameters with prefix_read raised by X, how many questions each rule starts from the
    whole file (deciding again at X), and the scenarios main and measured (null without both rates) of
    `scenario`. No session enters it."""
    sizes = [f for f, _, _ in questions]
    out = []
    for x in values:
        whole = rule_whole(prices, x, groups, params, sizes)
        st = starts(prices, x, questions, rates)
        w = [a for a, _, _ in st]
        out.append({"context": x, "prefix_read": float(params["prefix_read"] + x),
                    "whole_starts": {rule: sum(whole[rule]) for rule in RULES},
                    "main": scenario(w, [b for _, b, _ in st], whole),
                    "measured": None if rates is None else scenario(w, [c for _, _, c in st], whole)})
    return out


def forecast_check(prices: Prices, questions: Sequence[Tuple[int, int, bool]], pairs: Sequence[str],
                   pred: Dict[str, Dict[str, Any]]) -> Record:
    """At the context 0 in the scenario main, the mean of always whole and of always nodes (`starts`), each
    question's cost rounded half up to 2 decimals as the predictions file stores it, beside the mean of the M
    predictions of the same arm; `equal` says whether both pairs of means are equal."""
    st = starts(prices, 0, questions, None)
    out: Record = {}
    for arm, k in (("whole", 0), ("nodes", 1)):
        out[arm] = {"forecast": math.fsum(forecast.decimals(x[k], 2) for x in st) / len(st),
                    "M": math.fsum(pred[q]["M"][arm] for q in pairs) / len(pairs)}
    out["equal"] = all(out[arm]["forecast"] == out[arm]["M"] for arm in ARMS)
    return out


# ---------------------------------------------------------------- everything

def picks(records: Dict[forecast.Key, Record], plan: Dict[str, Any], pred: Dict[str, Dict[str, Any]],
          manifest: Dict[str, Any], params: Dict[str, Any], params_sha: str, summary: Any, calibration_sha: str,
          context_values: Sequence[int], resamples: int, seed: int) -> Record:
    """Every section of the module from the records of a plan's sessions, its predictions with their manifest,
    the parameters (`forecast.load_params`) and an offline run's summary (`load_calibration`), after the
    checks of the module; PicksError for a refusal."""
    check_params(plan, manifest, params, params_sha)
    model = plan["model"]
    prices = Prices(params, model)
    compared = check_predictions(plan, pred, params, prices)
    rec = calibration_record(summary)
    values = contexts(context_values)
    check_contexts(values, params)
    pairs, by_arm, cost = complete_pairs(records, plan)
    questions = study.plan_questions(plan)
    if not pairs:
        raise PicksError(f"none of the plan's {len(questions)} pairs is complete (both sessions usable); there is "
                         f"nothing to pick from")
    doc_of = {s["qid"]: s["doc_id"] for s in plan["sessions"]}
    boot = stats.Bootstrap(len(pairs), [doc_of[q] for q in pairs], resamples, seed)
    sizes = [pred[q]["file_tokens"] for q in pairs]
    info = [(pred[q]["file_tokens"], pred[q]["nodes_tokens"], pred[q]["hit"]) for q in pairs]
    groups = rule_groups(rec)
    whole = rule_whole(prices, 0, groups, params, sizes)
    threshold = best_threshold(pairs, {q: pred[q]["file_tokens"] for q in pairs}, cost)
    chosen = picks_section(pairs, pick_arms(pairs, pred, cost, whole, threshold), cost, boot)
    chosen[PICKS.index(BEST_THRESHOLD)]["threshold"] = threshold
    ended = endings(pairs, by_arm["nodes"], pred, cost)
    counts = ended["rates"]
    rates = None if not (counts["offline_hit"]["sessions"] and counts["offline_miss"]["sessions"]) else {
        hit: Fraction(counts[name]["whole_by_end"], counts[name]["sessions"])
        for hit, name in ((True, "offline_hit"), (False, "offline_miss"))}
    check = forecast_check(prices, info, pairs, pred)
    if not check["equal"]:
        raise PicksError(f"at the context 0 the forecast's mean costs (whole {check['whole']['forecast']}, nodes "
                         f"{check['nodes']['forecast']}) are not the means of the M predictions (whole "
                         f"{check['whole']['M']}, nodes {check['nodes']['M']}); nothing was written")
    return {
        "kind": plan["kind"], "model": model, "profile": profile(model).name, "instructions": plans.variant(plan),
        "plan_sha256": plans.plan_hash(plan), "params_sha256": params_sha, "calibration_sha256": calibration_sha,
        "resamples": resamples, "seed": seed, "contexts": values,
        "checks": {"predicted_values": compared, "forecast_at_0": check},
        "pairs": {"planned": len(questions), "complete": len(pairs), "documents": boot.k,
                  "ties": sum(1 for q in pairs if _cheaper(cost, q) is None)},
        "guess": guess(pairs, pred, cost, boot),
        "picks": chosen,
        "size_rule": size_rule_section(rec, calibration_sha, groups, sizes, whole),
        "break_even": break_even(prices, [(f, s) for f, s, _ in info], rec, groups),
        "endings": ended,
        "totals": totals(pairs, pred, cost),
        "forecast": forecast_section(prices, values, info, groups, params, rates),
    }


# ---------------------------------------------------------------- output

def _signed(value: Any) -> str:
    """100 times a value with its sign and two decimals: -0.00 for a negative value that rounds to zero, +0.00
    for zero and for a positive one."""
    text = f"{100 * value:+.2f}"
    if text in ("-0.00", "+0.00"):
        return "-0.00" if value < 0 else "+0.00"
    return text


def _pct(value: Any, sign: bool = False) -> str:
    """A share or a ratio as a percentage with two decimals (a ratio with its sign, as `_signed`), or n/a."""
    if value is None:
        return "n/a"
    if sign:
        return _signed(value) + "%"
    text = f"{100 * value:.2f}"
    return ("0.00" if text == "-0.00" else text) + "%"


def _pct_interval(value: Any, sign: bool = False) -> str:
    return "n/a" if value is None else f"{_pct(value[0], sign)} to {_pct(value[1], sign)}"


def _points(value: Any) -> str:
    """A difference of two shares in percentage points: 100 times it with its sign (as `_signed`) and two
    decimals, no percent sign; or n/a."""
    return "n/a" if value is None else _signed(value)


def _points_interval(value: Any) -> str:
    return "n/a" if value is None else f"{_points(value[0])} to {_points(value[1])}"


def _ratio_cells(r: Record) -> str:
    return f"{_pct(r['ratio'], True)} | {_pct_interval(r['interval'], True)}"


def _size(value: Any) -> str:
    return "none" if value is None else str(value)


def markdown(d: Record) -> str:
    """The report of `picks.json`, from its rounded data alone: the opening that says what the numbers are,
    then one table per section in the module's order."""
    g, ch, sr, be, en, to = d["guess"], d["checks"], d["size_rule"], d["break_even"], d["endings"], d["totals"]
    p = d["pairs"]
    lines = [f"# Picks of the {d['kind']} plan {d['plan_sha256']}", "",
             f"Model {d['model']} (profile {d['profile']}), instructions {d['instructions']}, {d['resamples']} "
             f"bootstrap resamples over documents with the seed {d['seed']}.", "",
             "Every analysis in this file was chosen after the sessions ran and their results were known, and "
             "every number in it was computed afterwards; none of them has a bar or a verdict. The predictions M "
             "and C had been made before the sessions ran. The best constant guess is chosen on the same pairs it "
             "is judged on. A pick decides only how a session starts: in both arms the agent was free to read "
             "more. Every cost is the cost of a whole session, every call included. A percentage with a sign "
             "compares two totals of such costs, the first over the second, minus 1; a percentage without a sign "
             "is a share, a rate or a probability.", "",
             f"The cost formulas give all {ch['predicted_values']} values of M and C in the predictions file; at "
             f"the context 0 the forecast's mean costs are those of the M predictions.", "",
             "## Pairs", "",
             "| planned pairs | complete pairs | documents | ties |", "|---|---|---|---|",
             f"| {p['planned']} | {p['complete']} | {p['documents']} | {p['ties']} |", "",
             "A tie is a pair whose two sessions cost the same. Cheaper always means strictly cheaper in measured "
             "cost.", "",
             "## A constant guess against the predictions", "",
             f"The constant guess \"this arm is the cheaper one\" is wrong for both arms in a tie. The best guess is "
             f"the one right in more pairs (whole on equal counts): {g['best']}. A prediction calls for the arm "
             f"it predicts cheaper, and for neither when it predicts the same cost.", "",
             "| guess or prediction | calls nodes | calls whole | calls neither | right | share right | 95% interval "
             "| right minus best guess right, points | 95% interval, points | does not call the best guess's arm | "
             "prediction right there | best guess right there |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    n = p["complete"]
    for arm in ARMS:
        x = g["arms"][arm]
        calls = (n, 0) if arm == "nodes" else (0, n)
        lines.append(f"| guess {arm} | {calls[0]} | {calls[1]} | 0 | {x['right']} | {_pct(x['share'])} | "
                     f"{_pct_interval(x['interval'])} | n/a | n/a | n/a | n/a | n/a |")
    for m in PREDICTIONS:
        x = g["predictions"][m]
        lines.append(f"| {m} | {x['calls']['nodes']} | {x['calls']['whole']} | {x['calls']['neither']} | "
                     f"{x['right']} | {_pct(x['share'])} | {_pct_interval(x['interval'])} | "
                     f"{_points(x['minus_best'])} | {_points_interval(x['minus_best_interval'])} | "
                     f"{x['differs']['pairs']} | {x['differs']['prediction_right']} | {x['differs']['best_right']} |")
    best_t = d["picks"][PICKS.index(BEST_THRESHOLD)]["threshold"]
    lines += ["", "## Picks", "",
              "A pick names one arm for every question; its cost for a question is the measured cost of that arm's "
              "session. Hindsight takes the cheaper arm of each pair (whole on a tie); follows M (C) takes nodes "
              "where that prediction is strictly cheaper for nodes; the two size rules are those of the next "
              "section; whole up to t takes whole where the file has at most t tokens. The best threshold in "
              f"hindsight, chosen on these pairs, is {best_t} tokens. Each ratio is the pick's total cost over "
              "the other total, minus 1.", "",
              "| pick | whole starts | mean cost | picked arm cheaper | against always nodes | 95% interval | "
              "against always whole | 95% interval | over hindsight | 95% interval |",
              "|---|---|---|---|---|---|---|---|---|---|"]
    for x in d["picks"]:
        lines.append(f"| {x['name']} | {x['whole']} | {analyse.fmt(x['mean'], 2)} | {x['cheaper_arm']} | "
                     f"{_ratio_cells(x['against_nodes'])} | {_ratio_cells(x['against_whole'])} | "
                     f"{_ratio_cells(x['over_hindsight'])} |")
    lines += ["", "## The size rule of the offline test, replayed with the session costs", "",
              f"The offline test's rule knows only the file size. Calibration {sr['calibration_sha256']}: miss rate "
              f"{_pct(sr['miss_rate'])} and read size {analyse.fmt(sr['read'], 2)} tokens overall; a group of fewer "
              f"than {sr['min_group']} calibration questions uses these (fallback). With the predicted session "
              "costs of a first read of the group's read size, a rule starts from nodes exactly when (1 - p) "
              "nodes0 + p nodes1 < whole0, where p is the group's miss rate (size rule) or q r_miss + (1 - q) r_hit "
              "with q that miss rate and the parameters' two shares of reading again (told the shares).", "",
              "| lo | hi | calibration questions | miss rate | read | fallback | questions | whole starts, size rule "
              "| whole starts, told the shares |", "|---|---|---|---|---|---|---|---|---|"]
    for x in sr["groups"]:
        lines.append(f"| {x['lo']} | {_size(x['hi'])} | {x['count']} | {_pct(x['miss_rate'])} | "
                     f"{analyse.fmt(x['read'], 2)} | {'yes' if x['fallback'] else 'no'} | {x['questions']} | "
                     f"{x['whole'][SIZE_RULE]} | {x['whole'][TOLD]} |")
    lines.append("")
    for rule in RULES:
        e = sr["rules"][rule]
        lines.append(f"{rule.capitalize()}: the largest file it starts whole has {_size(e['largest_whole'])} "
                     f"tokens, the smallest it starts from nodes {_size(e['smallest_nodes'])}.")
    lines += ["", "## The miss probability at which both starts cost the same", "",
              "For each question, with its own read size: q* = (whole0 - nodes0) / (nodes1 - nodes0), the "
              "probability of the follow-up read up to which starting from nodes stays cheaper in expectation. "
              f"{be['undefined']} questions have nodes1 <= nodes0 and no such value.", "",
              "| measure | value |", "|---|---|",
              f"| questions with a value | {be['questions']} |", f"| smallest | {_pct(be['smallest'])} |"]
    lines += [f"| percentile {x['percentile']} | {_pct(x['value'])} |" for x in be["percentiles"]]
    lines += [f"| largest | {_pct(be['largest'])} |"]
    lines += [f"| questions above {_pct(x['above'])} | {x['questions']} |" for x in be["above"]]
    lines += [f"| calibration miss rate, overall | {_pct(be['calibration_miss_rate'])} |",
              f"| smallest miss rate a group uses | {_pct(be['group_miss_rate_min'])} |",
              f"| largest miss rate a group uses | {_pct(be['group_miss_rate_max'])} |", "",
              "## How the nodes sessions ended", "",
              "| nodes session | pairs | nodes cheaper | mean cost, nodes | mean cost, whole | nodes over whole | "
              "offline hits | offline misses |", "|---|---|---|---|---|---|---|---|"]
    for name, text in (("whole_by_end", "whole file by the end"), ("not_whole_by_end", "not the whole file")):
        x = en["groups"][name]
        lines.append(f"| {text} | {x['pairs']} | {x['nodes_cheaper']} | {analyse.fmt(x['mean_nodes'], 2)} | "
                     f"{analyse.fmt(x['mean_whole'], 2)} | {_pct(x['nodes_over_whole'], True)} | "
                     f"{en['offline']['hit'][name]} | {en['offline']['miss'][name]} |")
    rates = [f"after an offline {name}, {r['whole_by_end']} of {r['sessions']} nodes sessions had the whole file by "
             f"the end ({_pct(r['rate'])}, Wilson 95% {_pct_interval(r['interval'])})"
             for name, r in (("hit", en["rates"]["offline_hit"]), ("miss", en["rates"]["offline_miss"]))]
    lines += ["", f"{rates[0][0].upper()}{rates[0][1:]}; {rates[1]}. These two rates are the scenario measured of the "
                  "forecast below.", "",
              "## Totals", "",
              "| prediction | whole: predicted over measured | nodes: predicted over measured | nodes over whole |",
              "|---|---|---|---|"]
    for m in PREDICTIONS:
        x = to["predicted_over_measured"][m]
        lines.append(f"| {m} | {_pct(x['whole'], True)} | {_pct(x['nodes'], True)} | "
                     f"{_pct(to['nodes_over_whole'][m], True)} |")
    lines += [f"| measured | n/a | n/a | {_pct(to['nodes_over_whole']['measured'], True)} |", "",
              "## The cost formulas with more context", "",
              "No sessions are involved here: these are the cost formulas of the predictions with prefix_read (the "
              "tokens every call reads from the cache) raised by the context. The scenario main charges the nodes "
              "start nodes0 after an offline hit and nodes1 after an offline miss; the scenario measured charges "
              "(1 - r) nodes0 + r nodes1 with r the rate above for the question's offline judgement. Both rules "
              "decide again at each context. Better is the arm with the lower mean cost (whole on a tie); the best "
              "start per question is the cheaper of the two starts.", "",
              "| context | scenario | always whole | always nodes | nodes over whole | better | size rule | over "
              "better | told the shares | over better | best start per question | over better | whole starts, "
              "size rule | whole starts, told the shares |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for x in d["forecast"]:
        for name in ("main", "measured"):
            s = x[name]
            cells = "n/a | " * 10 if s is None else (
                f"{analyse.fmt(s['always_whole'], 2)} | {analyse.fmt(s['always_nodes'], 2)} | "
                f"{_pct(s['nodes_over_whole'], True)} | {s['better']} | "
                + " | ".join(f"{analyse.fmt(s[k]['mean'], 2)} | {_pct(s[k]['over_better'], True)}"
                             for k in (SIZE_RULE, TOLD, BEST_START)) + " | ")
            lines.append(f"| {x['context']} | {name} | {cells}{x['whole_starts'][SIZE_RULE]} | "
                         f"{x['whole_starts'][TOLD]} |")
    mean = {x["name"]: x["mean"] for x in d["picks"]}
    lines += ["", f"The sessions themselves, which ran at the context 0, cost {analyse.fmt(mean['always whole'], 2)} "
                  f"per pair on average from the whole start and {analyse.fmt(mean['always nodes'], 2)} from the "
                  "nodes start (measured, the table of picks).", ""]
    return "\n".join(lines)


def existing_output(out_dir: Path) -> None:
    """InputError when `picks.json` or `picks.md` is in `out_dir`, a link included, even one that points
    nowhere: the test is `os.path.lexists`, which does not follow links."""
    for name in (PICKS_JSON, PICKS_MD):
        if os.path.lexists(Path(out_dir) / name):
            raise InputError(f"{Path(out_dir) / name} exists; a file is never overwritten, choose another --out")


def write(result: Record, out_dir: Path) -> Tuple[str, str]:
    """Write `picks.json` (sorted keys, floats rounded to 6 decimals by `analyse.rounded`) and `picks.md` in
    `out_dir`; neither may exist, not even as a link that points nowhere (`existing_output`). Returns their
    SHA-256. PicksError, with nothing written, when a value is not a finite number."""
    out_dir = Path(out_dir)
    existing_output(out_dir)
    data = analyse.rounded(result)
    try:
        text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    except ValueError:
        raise PicksError("a value is not a finite number; nothing was written") from None
    report = markdown(data)
    return study.write_new(out_dir / PICKS_JSON, text), study.write_new(out_dir / PICKS_MD, report)
