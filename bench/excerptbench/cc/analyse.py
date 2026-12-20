"""The study's measures, from export files, the plan and the predictions alone.

Records are merged as for the parameters (`forecast.read_exports`); records
of sessions the plan does not have are counted (`foreign`) and left out. A
session is usable when its status is one of `runner.FINAL`; a pair (one
question, both arms) is complete when both of its sessions are usable. The
measured cost of a session is its `units`; a record without that number is
priced from its calls with the plan model's profile by `live.meter.price`.
Every interval of a mean is a percentile bootstrap over the plan's
documents (`stats.Bootstrap`), with the same resamples and seed throughout.

B1 is the cache identity of the calls. B2 compares the predicted costs (M
and C) with the measured ones: the sign of the whole-minus-nodes difference
and the median relative error, with its bar. B3 asks whether a nodes first
read that missed the evidence leads to the whole file by the end more often
than one that hit, with its bar. B4 compares the answer scores of the arms.
The description adds plain counts. No measure says which prediction counts.
Every bar is judged on its number rounded to BAR_DECIMALS decimals
(`at_bar`), so that the noise of floating point (0.1 + 0.05 is
0.15000000000000002) does not decide it; the numbers reported are not
rounded. `params_instructions` names the instruction variant of the
parameters the predictions were made from (null for a manifest without it);
the Markdown says so when that is not the plan's variant.

`check_records` holds what the command requires of the export before it
measures anything: at least one record of the plan's sessions, and for a
plan of the kinds main and secondary every such record carrying the SHA-256
of the predictions' manifest (`manifest_sha256`, which `cc export` takes
from the run that made the session).
"""
from __future__ import annotations

import json
import math
import statistics
from pathlib import Path
from statistics import NormalDist
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .. import stats
from ..files import InputError
from . import forecast, study
from . import plan as plans
from .spec import ARMS, profile

SIGN_BAR = 0.80  # B2: the share of pairs with the right sign must be at least this
ERROR_BAR = 0.15  # B2: the median relative error must be at most this
CLAIM_PAIRS = 870  # B4: complete pairs needed before saying the arms score the same
EQUAL_MARGIN = 3.0  # B4: the interval of the difference (F1 x 100) must lie strictly inside -3 to 3
LOWER_Q = 0.025  # B3: the bar is on the 2.5th percentile of the bootstrap difference
BAR_DECIMALS = 12  # every bar compares its number rounded to this many decimals
Z = NormalDist().inv_cdf(0.975)
ANALYSIS_JSON = "analysis.json"
ANALYSIS_MD = "analysis.md"

Record = Dict[str, Any]


class AnalysisError(InputError):
    """The export files cannot be measured against the plan and its predictions."""


# ---------------------------------------------------------------- small rules

def _number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def measured(rec: Record, model: str) -> Tuple[float, bool]:
    """(the session's measured cost in units, whether it was priced from its calls): the record's `units`, or
    for a record without that number its calls priced by `live.meter.price` with the model's profile."""
    if _number(rec.get("units")):
        return float(rec["units"]), False
    return float(forecast.session_units(rec["calls"], model)), True


def wilson(k: int, n: int) -> Optional[List[float]]:
    """The Wilson score interval (95%) of k successes in n trials, or None for n = 0: with p = k / n and z the
    97.5% normal quantile, (p + z^2 / 2n -/+ z * sqrt(p (1 - p) / n + z^2 / 4n^2)) / (1 + z^2 / n), kept
    within 0 and 1."""
    if n == 0:
        return None
    p, z2 = k / n, Z * Z
    centre = (p + z2 / (2 * n)) / (1 + z2 / n)
    half = Z * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n)) / (1 + z2 / n)
    return [max(0.0, centre - half), min(1.0, centre + half)]


def whole_by_end(rec: Record) -> bool:
    """Whether the session had the whole file by its end: `whole_by_end`, or `fallback` in an older record."""
    return rec["whole_by_end"] is True if "whole_by_end" in rec else rec.get("fallback") is True


def further_read(rec: Record) -> bool:
    """Whether the session read again after its first read: `reads` > 1, or more than one tool in an older
    record."""
    reads = rec.get("reads")
    if isinstance(reads, int) and not isinstance(reads, bool):
        return reads > 1
    return len(rec["tools"]) > 1


def score(rec: Record, key: str = "f1_final") -> float:
    """The answer score: `f1_final`, or 0 when it is null or the answer has no final line (`has_final` false);
    with key `f1_full`, that value or 0 when it is null."""
    value = rec.get(key)
    if not _number(value) or (key == "f1_final" and rec.get("has_final") is False):
        return 0.0
    return float(value)


def at_bar(value: float) -> float:
    """A number as a bar sees it: rounded to BAR_DECIMALS decimals."""
    return round(value, BAR_DECIMALS)


def b2_passes(sign_right: Optional[float], median_error: Optional[float]) -> bool:
    """B2's bar: sign_right at least SIGN_BAR and the median relative error at most ERROR_BAR, both rounded
    (`at_bar`); False when either is missing."""
    return sign_right is not None and median_error is not None and at_bar(sign_right) >= SIGN_BAR \
        and at_bar(median_error) <= ERROR_BAR


def b3_passes(lower: float) -> bool:
    """B3's bar: the 2.5th percentile of the bootstrap difference, rounded (`at_bar`), above 0."""
    return at_bar(lower) > 0


def b4_inside(interval: Optional[List[float]]) -> bool:
    """Whether an interval lies strictly inside -EQUAL_MARGIN to EQUAL_MARGIN, its ends rounded (`at_bar`)."""
    return interval is not None and -EQUAL_MARGIN < at_bar(interval[0]) and at_bar(interval[1]) < EQUAL_MARGIN


def _median(values: Sequence[float]) -> Optional[float]:
    return float(statistics.median(values)) if values else None


def _histogram(values: Sequence[Any]) -> List[List[Any]]:
    """[value, count] pairs sorted by value."""
    out: Dict[Any, int] = {}
    for v in values:
        out[v] = out.get(v, 0) + 1
    return [[v, n] for v, n in sorted(out.items())]


def _mean_ci(values: Sequence[float], docs: Sequence[str], resamples: int, seed: int) -> Dict[str, Any]:
    """Mean and percentile bootstrap interval over documents, or None values for no units."""
    if not values:
        return {"n": 0, "mean": None, "interval": None}
    mean, lo, hi = stats.Bootstrap(len(values), list(docs), resamples, seed).mean_ci(list(values))
    return {"n": len(values), "mean": mean, "interval": [lo, hi]}


# ---------------------------------------------------------------- the measures

def b1(sessions: Sequence[Record]) -> Dict[str, Any]:
    """Cache identity over the usable sessions: how many entries `identity` has in all, the share that is
    true, the sessions with a false entry, and the same counts by arm."""
    def counts(group: Sequence[Record]) -> Dict[str, Any]:
        entries = sum(len(r["identity"]) for r in group)
        true = sum(1 for r in group for e in r["identity"] if e is True)
        return {"sessions": len(group), "entries": entries, "true": true,
                "share_true": true / entries if entries else None}
    out = counts(sessions)
    out["false_sessions"] = [[r["qid"], r["arm"]] for r in sessions if any(e is False for e in r["identity"])]
    out["by_arm"] = {arm: counts([r for r in sessions if r["arm"] == arm]) for arm in ARMS}
    return out


def b2(pairs: Sequence[str], pred: Dict[str, Dict[str, Any]], cost: Dict[Tuple[str, str], float], which: str,
       doc_of: Dict[str, str], stratum_of: Dict[str, Any], resamples: int, seed: int) -> Dict[str, Any]:
    """Prediction `which` (M or C) against the measured costs of the complete pairs.

    A pair is right when the predicted and the measured whole-minus-nodes differences are both non-zero and
    have the same sign; a zero difference on either side counts as wrong (and is also counted as `zero`).
    `sign_right` is the share of right pairs with its interval. The relative error of a session is
    |predicted - measured| / measured (sessions measured at 0 are left out and counted); `median_abs_error`
    is its median over both sessions of every pair, also by arm, by stratum and, for the nodes arm, by the
    offline hit. The bar passes when sign_right >= 0.80 and median_abs_error <= 0.15 (`b2_passes`).
    """
    right = []
    zero = 0
    errors: List[Tuple[str, str, float]] = []
    measured_zero = 0
    for q in pairs:
        dp = pred[q][which]["whole"] - pred[q][which]["nodes"]
        dm = cost[(q, "whole")] - cost[(q, "nodes")]
        right.append(dp != 0 and dm != 0 and (dp > 0) == (dm > 0))
        zero += dp == 0 or dm == 0
        for arm in ARMS:
            m = cost[(q, arm)]
            if m > 0:
                errors.append((q, arm, abs(pred[q][which][arm] - m) / m))
            else:
                measured_zero += 1
    sign = _mean_ci([1.0 if r else 0.0 for r in right], [doc_of[q] for q in pairs], resamples, seed)
    median_error = _median([e for _, _, e in errors])
    return {
        "pairs": len(pairs), "right": sum(right), "wrong": len(pairs) - sum(right), "zero": zero,
        "sign_right": sign["mean"], "sign_right_interval": sign["interval"],
        "median_abs_error": median_error, "measured_zero": measured_zero,
        "median_abs_error_by_arm": {arm: _median([e for _, a, e in errors if a == arm]) for arm in ARMS},
        "median_abs_error_by_stratum": {str(k): _median([e for q, _, e in errors if stratum_of[q] == k])
                                        for k in sorted({stratum_of[q] for q in pairs}, key=str)},
        "median_abs_error_nodes_by_offline_hit": {
            name: _median([e for q, a, e in errors if a == "nodes" and pred[q]["hit"] is hit])
            for name, hit in (("offline_hit", True), ("offline_miss", False))},
        "pass": b2_passes(sign["mean"], median_error),
    }


def _rates(group: Sequence[Record], misses: Sequence[Record], hits: Sequence[Record], event: Callable[[Record], bool],
           boot: Optional[stats.Bootstrap]) -> Dict[str, Any]:
    """The rate of `event` among misses and among hits, with Wilson intervals, their difference, and the 2.5th
    percentile of the bootstrap difference (resamples where either group is empty are left out and counted)."""
    km, kh = sum(1 for r in misses if event(r)), sum(1 for r in hits if event(r))
    out: Dict[str, Any] = {
        "misses": len(misses), "miss_events": km, "rate_miss": km / len(misses) if misses else None,
        "rate_miss_interval": wilson(km, len(misses)),
        "hits": len(hits), "hit_events": kh, "rate_hit": kh / len(hits) if hits else None,
        "rate_hit_interval": wilson(kh, len(hits)),
        "difference": km / len(misses) - kh / len(hits) if misses and hits else None,
        "lower_97_5": None, "left_out": None, "evaluable": bool(misses and hits), "pass": False}
    if boot is None or not (misses and hits):
        return out
    miss = [r["first_read"]["hit"] is False for r in group]
    ev = [event(r) for r in group]
    r_miss = boot.resampled_ratios([float(m and e) for m, e in zip(miss, ev)], [float(m) for m in miss])
    r_hit = boot.resampled_ratios([float(not m and e) for m, e in zip(miss, ev)], [float(not m) for m in miss])
    diffs = [a - b for a, b in zip(r_miss, r_hit) if a is not None and b is not None]
    out["left_out"] = len(r_miss) - len(diffs)
    if diffs:
        out["lower_97_5"] = stats.percentile(diffs, LOWER_Q)
        out["pass"] = b3_passes(out["lower_97_5"])
    return out


def b3(nodes: Sequence[Record], doc_of: Dict[str, str], resamples: int, seed: int) -> Dict[str, Any]:
    """The nodes sessions of the complete pairs whose first read was not the whole file: first_read.whole
    exactly false. The others are counted: `no_first_read` (first_read null), `first_read_whole`
    (first_read.whole true) and `no_judgement` (first_read.whole null, or first_read.whole false and
    first_read.hit not true or false); none of them enters a rate. A miss is first_read.hit false, a hit
    first_read.hit true. The event is having the whole file by the end (`whole_by_end`); `further_read` is the
    same for any read after the first. The bar passes when the 2.5th percentile of the bootstrap difference
    rate(miss) - rate(hit), rounded (`b3_passes`), is above 0; without a miss or without a hit it is not
    evaluable and does not pass. One bootstrap over documents serves both ratios."""
    first = [r for r in nodes if isinstance(r.get("first_read"), dict)]
    no_first = len(nodes) - len(first)
    first_whole = [r for r in first if r["first_read"].get("whole") is True]
    partial = [r for r in first if r["first_read"].get("whole") is False]
    group = [r for r in partial if isinstance(r["first_read"].get("hit"), bool)]
    misses = [r for r in group if r["first_read"]["hit"] is False]
    hits = [r for r in group if r["first_read"]["hit"] is True]
    boot = stats.Bootstrap(len(group), [doc_of[r["qid"]] for r in group], resamples, seed) if group else None
    return {"sessions": len(group), "no_first_read": no_first, "first_read_whole": len(first_whole),
            "no_judgement": len(first) - len(first_whole) - len(group),
            "whole_by_end": _rates(group, misses, hits, whole_by_end, boot),
            "further_read": _rates(group, misses, hits, further_read, boot)}


def _difference(pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]], key: str, doc_of: Dict[str, str],
                resamples: int, seed: int) -> Dict[str, Any]:
    """The mean paired difference of the scores, nodes minus whole, times 100, with its interval."""
    diffs = [(score(by_arm["nodes"][q], key) - score(by_arm["whole"][q], key)) * 100 for q in pairs]
    out = _mean_ci(diffs, [doc_of[q] for q in pairs], resamples, seed)
    return {"pairs": out["n"], "difference": out["mean"], "interval": out["interval"]}


def b4(pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]], pred: Dict[str, Dict[str, Any]],
       doc_of: Dict[str, str], stratum_of: Dict[str, Any], resamples: int, seed: int) -> Dict[str, Any]:
    """Answer scores over the complete pairs: the mean score of each arm times 100, and the mean paired
    difference nodes - whole times 100 with its interval. `claim_allowed` needs 870 pairs or more;
    `equal_within_3` needs the claim allowed and the interval strictly inside -3 to 3, its ends rounded
    (`b4_inside`). The same difference by
    offline hit, by the nodes session's own first_read.hit and by stratum (without a claim), and as a
    secondary measure with f1_full."""
    main = _difference(pairs, by_arm, "f1_final", doc_of, resamples, seed)
    allowed = len(pairs) >= CLAIM_PAIRS
    interval = main["interval"]

    def live_hit(q: str) -> Optional[bool]:
        first = by_arm["nodes"][q].get("first_read")
        return first.get("hit") if isinstance(first, dict) and isinstance(first.get("hit"), bool) else None

    def sub(keep: Callable[[str], bool]) -> Dict[str, Any]:
        return _difference([q for q in pairs if keep(q)], by_arm, "f1_final", doc_of, resamples, seed)
    return {
        "pairs": len(pairs),
        "mean_whole": 100 * statistics.fmean([score(by_arm["whole"][q]) for q in pairs]) if pairs else None,
        "mean_nodes": 100 * statistics.fmean([score(by_arm["nodes"][q]) for q in pairs]) if pairs else None,
        "difference": main["difference"], "interval": interval, "claim_allowed": allowed,
        "equal_within_3": allowed and b4_inside(interval),
        "by_offline_hit": {"offline_hit": sub(lambda q: pred[q]["hit"] is True),
                           "offline_miss": sub(lambda q: pred[q]["hit"] is False)},
        "by_live_first_hit": {"live_hit": sub(lambda q: live_hit(q) is True),
                              "live_miss": sub(lambda q: live_hit(q) is False),
                              "no_judgement": sum(1 for q in pairs if live_hit(q) is None)},
        "by_stratum": {str(k): sub(lambda q, k=k: stratum_of[q] == k)
                       for k in sorted({stratum_of[q] for q in pairs}, key=str)},
        "secondary_f1_full": _difference(pairs, by_arm, "f1_full", doc_of, resamples, seed),
    }


def describe(mine: Sequence[Record], pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]],
             cost: Dict[Tuple[str, str], float], pred: Dict[str, Dict[str, Any]], stratum_of: Dict[str, Any],
             model: str) -> Dict[str, Any]:
    """Plain counts: sessions by status and arm (all and usable), usable sessions without a first read, and
    over the complete pairs: the share where the nodes session cost less (a tie is not less), the median of
    nodes over whole cost, the mean cost by arm and stratum, calls per session, tool-name sequences (the names
    joined with a comma, for example `read_file,read_more`), the share of sessions whose call 1 read from the
    cache, and the live first-read hit against the offline hit in the nodes arm; the total units of all the
    plan's sessions and their price at the profile's list price."""
    good = [r for r in mine if forecast.usable(r)]
    sessions = [by_arm[arm][q] for q in pairs for arm in ARMS]
    ratios = [cost[(q, "nodes")] / cost[(q, "whole")] for q in pairs if cost[(q, "whole")] > 0]
    agreement = {}
    for live in (True, False):
        for offline in (True, False):
            name = f"live_{'hit' if live else 'miss'}_offline_{'hit' if offline else 'miss'}"
            agreement[name] = sum(1 for q in pairs if isinstance(by_arm["nodes"][q].get("first_read"), dict)
                                  and by_arm["nodes"][q]["first_read"].get("hit") is live
                                  and pred[q]["hit"] is offline)
    total = math.fsum(cost[(r["qid"], r["arm"])] for r in mine)
    prof = profile(model)
    mean_cost: Dict[str, Dict[str, Optional[float]]] = {}
    for arm in ARMS:
        mean_cost[arm] = {"all": statistics.fmean([cost[(q, arm)] for q in pairs]) if pairs else None}
        for k in sorted({stratum_of[q] for q in pairs}, key=str):
            mean_cost[arm][str(k)] = statistics.fmean([cost[(q, arm)] for q in pairs if stratum_of[q] == k])
    return {
        "complete_pairs": len(pairs),
        "sessions": forecast.tally(mine), "usable": forecast.tally(good),
        "no_first_read": {arm: sum(1 for r in good if r["arm"] == arm and not isinstance(r.get("first_read"), dict))
                          for arm in ARMS},
        "nodes_cheaper_share": sum(1 for q in pairs if cost[(q, "nodes")] < cost[(q, "whole")]) / len(pairs)
        if pairs else None,
        "median_cost_ratio": _median(ratios), "cost_ratio_left_out": len(pairs) - len(ratios),
        "mean_cost": mean_cost,
        "calls": {arm: _histogram([len(by_arm[arm][q]["calls"]) for q in pairs]) for arm in ARMS},
        "tool_sequences": {arm: _histogram([",".join(str(t) for t in by_arm[arm][q]["tools"]) for q in pairs])
                           for arm in ARMS},
        "call1_cached_share": sum(1 for r in sessions if r["calls"] and r["calls"][0][3] > 0) / len(sessions)
        if sessions else None,
        "agreement": agreement,
        "total": {"units": total, "usd": prof.usd(total), "profile": prof.name},
    }


def check_records(records: Dict[forecast.Key, Record], plan: Dict[str, Any], manifest_sha: str) -> None:
    """AnalysisError unless the export holds at least one record of the plan's sessions and, for a plan of the
    kinds main and secondary, every record of the plan's sessions (`forecast.plan_records`) carries
    `manifest_sha256` equal to `manifest_sha`, the SHA-256 of the predictions' manifest. The error names the
    first such (qid, arm) with both values shortened."""
    mine = forecast.plan_records(records, plan)[0]
    if not mine:
        raise AnalysisError(f"the export files hold no record of the plan's {len(plan['sessions'])} sessions")
    if plan["kind"] not in plans.MAIN_KINDS:
        return
    for r in mine:
        if r.get("manifest_sha256") != manifest_sha:
            raise AnalysisError(f"question {r['qid']} arm {r['arm']} was run with the predictions whose manifest "
                                f"has the SHA-256 {forecast.short(r.get('manifest_sha256'))}, not "
                                f"{forecast.short(manifest_sha)}; a {plan['kind']} plan is measured only against "
                                f"the predictions its sessions ran with")


def analyse(records: Dict[forecast.Key, Record], plan: Dict[str, Any], pred: Dict[str, Dict[str, Any]],
            resamples: int, seed: int, params_instructions: Optional[str] = None) -> Dict[str, Any]:
    """Every measure of a plan's sessions (see the module). `params_instructions` is the manifest's (None
    when it has none) and is reported as it is."""
    questions = study.plan_questions(plan)
    doc_of = {s["qid"]: s["doc_id"] for s in plan["sessions"]}
    stratum_of = {s["qid"]: s["stratum"] for s in plan["sessions"]}
    mine, foreign, missing = forecast.plan_records(records, plan)
    model = plan["model"]
    cost: Dict[Tuple[str, str], float] = {}
    priced = 0
    for r in mine:
        cost[(r["qid"], r["arm"])], from_calls = measured(r, model)
        priced += from_calls
    good = [r for r in mine if forecast.usable(r)]
    by_arm: Dict[str, Dict[str, Record]] = {arm: {r["qid"]: r for r in good if r["arm"] == arm} for arm in ARMS}
    pairs = [q for q in questions if all(q in by_arm[arm] for arm in ARMS)]
    description = describe(mine, pairs, by_arm, cost, pred, stratum_of, model)
    description.update(planned_pairs=len(questions), foreign=foreign, missing=missing, priced_from_calls=priced)
    return {
        "kind": plan["kind"], "model": model, "profile": profile(model).name, "instructions": plans.variant(plan),
        "params_instructions": params_instructions,
        "plan_sha256": plans.plan_hash(plan), "resamples": resamples, "seed": seed,
        "B1": b1(good),
        "B2": {m: b2(pairs, pred, cost, m, doc_of, stratum_of, resamples, seed) for m in ("M", "C")},
        "B3": b3([by_arm["nodes"][q] for q in pairs], doc_of, resamples, seed),
        "B4": b4(pairs, by_arm, pred, doc_of, stratum_of, resamples, seed),
        "description": description,
    }


# ---------------------------------------------------------------- output

def rounded(obj: Any) -> Any:
    """Floats rounded to 6 decimals (and -0.0 written as 0.0), at any depth."""
    if isinstance(obj, float):
        return round(obj, 6) + 0.0
    if isinstance(obj, dict):
        return {k: rounded(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [rounded(v) for v in obj]
    return obj


def fmt(value: Any, digits: int = 3) -> str:
    """A number with fixed decimals, or n/a."""
    return "n/a" if value is None else f"{value:.{digits}f}"


def fmt_interval(value: Any, digits: int = 3) -> str:
    """An interval as `low to high`, or n/a."""
    return "n/a" if value is None else f"{fmt(value[0], digits)} to {fmt(value[1], digits)}"


def bar_text(passed: bool, evaluable: bool = True) -> str:
    """How a bar came out, in plain words."""
    return "passed" if passed else "failed" if evaluable else "not evaluable (failed)"


def markdown(a: Dict[str, Any]) -> str:
    """Short tables of the measures; each bar says plainly whether it passed. One sentence says so when the
    predictions were made from the parameters of another instruction variant than the plan's."""
    d, b1_, b3_, b4_ = a["description"], a["B1"], a["B3"], a["B4"]
    lines = [f"# Measures of the {a['kind']} plan {a['plan_sha256']}", "",
             f"Model {a['model']} (profile {a['profile']}), instructions {a['instructions']}, "
             f"{a['resamples']} bootstrap resamples over documents with the seed {a['seed']}.", ""]
    if a.get("params_instructions") not in (None, a["instructions"]):
        lines += [f"The predictions were made from the parameters of the instruction variant "
                  f"{a['params_instructions']}, not of this plan's variant {a['instructions']}.", ""]
    lines += [f"Planned pairs {d['planned_pairs']}, complete pairs {d['complete_pairs']}, sessions not in the plan "
              f"{d['foreign']}, planned sessions without a record {d['missing']}.", "",
              "## B1: cache identity", "",
              f"{b1_['entries']} identity entries over {b1_['sessions']} usable sessions, share true "
              f"{fmt(b1_['share_true'])}; sessions with a false entry: {len(b1_['false_sessions'])}.", "",
              "## B2: predicted against measured cost", "",
              "| prediction | pairs | right | wrong | zero | sign right | 95% interval | median error | bar |",
              "|---|---|---|---|---|---|---|---|---|"]
    for m in ("M", "C"):
        x = a["B2"][m]
        lines.append(f"| {m} | {x['pairs']} | {x['right']} | {x['wrong']} | {x['zero']} | {fmt(x['sign_right'])} | "
                     f"{fmt_interval(x['sign_right_interval'])} | {fmt(x['median_abs_error'])} | {bar_text(x['pass'])} |")
    lines += ["", f"The bar: sign right at least {SIGN_BAR:.2f} and median relative error at most "
                  f"{ERROR_BAR:.2f}.", "",
              "## B3: the whole file by the end after a nodes first read", "",
              f"{b3_['sessions']} nodes sessions of complete pairs with a judged first read that was not the whole "
              f"file (first read whole: {b3_['first_read_whole']}, no first read: {b3_['no_first_read']}, no "
              f"judgement: {b3_['no_judgement']}).", "",
              "| event | misses | rate | Wilson 95% | hits | rate | Wilson 95% | difference | 2.5th percentile | "
              "bar |", "|---|---|---|---|---|---|---|---|---|---|"]
    for name in ("whole_by_end", "further_read"):
        x = b3_[name]
        lines.append(f"| {name} | {x['misses']} | {fmt(x['rate_miss'])} | {fmt_interval(x['rate_miss_interval'])} | "
                     f"{x['hits']} | {fmt(x['rate_hit'])} | {fmt_interval(x['rate_hit_interval'])} | "
                     f"{fmt(x['difference'])} | {fmt(x['lower_97_5'])} | "
                     f"{bar_text(x['pass'], x['evaluable']) if name == 'whole_by_end' else 'description'} |")
    lines += ["", "The bar (whole_by_end): the 2.5th percentile of the bootstrap difference above 0.", "",
              "## B4: answer score (F1 x 100)", "",
              "| pairs | whole | nodes | nodes - whole | 95% interval | claim allowed | equal within 3 |",
              "|---|---|---|---|---|---|---|",
              f"| {b4_['pairs']} | {fmt(b4_['mean_whole'], 2)} | {fmt(b4_['mean_nodes'], 2)} | "
              f"{fmt(b4_['difference'], 2)} | {fmt_interval(b4_['interval'], 2)} | "
              f"{'yes' if b4_['claim_allowed'] else 'no'} | {'yes' if b4_['equal_within_3'] else 'no'} |", "",
              f"A claim needs {CLAIM_PAIRS} complete pairs or more. Secondary (F1 of the full answer x 100): "
              f"{fmt(b4_['secondary_f1_full']['difference'], 2)}, interval "
              f"{fmt_interval(b4_['secondary_f1_full']['interval'], 2)}.", "",
              "## Description", "",
              f"Nodes cheaper in {fmt(d['nodes_cheaper_share'])} of the complete pairs; median nodes over whole cost "
              f"{fmt(d['median_cost_ratio'])}; call 1 read from the cache in {fmt(d['call1_cached_share'])} of their "
              f"sessions. Total {fmt(d['total']['units'], 0)} units, {fmt(d['total']['usd'], 4)} USD at the "
              f"{d['total']['profile']} list price.", ""]
    return "\n".join(lines)


def write(analysis: Dict[str, Any], out_dir: Path) -> Tuple[str, str]:
    """Write `analysis.json` (sorted keys, floats rounded to 6 decimals) and `analysis.md` in `out_dir`;
    neither may exist. Returns their SHA-256. AnalysisError, with nothing written, when a measure is not a
    finite number (a measured cost close to 0 can make a relative error overflow)."""
    out_dir = Path(out_dir)
    for name in (ANALYSIS_JSON, ANALYSIS_MD):
        if (out_dir / name).exists():
            raise InputError(f"{out_dir / name} exists; a file is never overwritten, choose another --out")
    data = rounded(analysis)
    try:
        text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    except ValueError:
        raise AnalysisError("a measure is not a finite number (a measured cost close to 0 gives an infinite "
                            "relative error); nothing was written") from None
    return study.write_new(out_dir / ANALYSIS_JSON, text), study.write_new(out_dir / ANALYSIS_MD, markdown(data))
