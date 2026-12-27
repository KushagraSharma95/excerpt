"""Further numbers from the records of a plan's sessions, all of them chosen after the sessions ran (`cc review`).

`cc analyse` holds the measures that were set before the sessions ran, and
`cc picks` comparisons chosen after them. The numbers here are what the two
starts cost in cents, in calls, in seconds and from a cold cache, the answers
by what the first read held, what a second search sends again, what the
recorded calls would cost with more context, and how the sessions ended in the
order of the plan. A review of the draft write-up first computed numbers of
this kind on 25 December 2026, with the results known; the command was added
on 26 December 2026. Nothing here has a bar or a verdict.

The pairs are the complete pairs of `cc analyse` (`picks.complete_pairs`), in
the plan's order of questions. "Whole" is the arm that starts from the whole
file and "nodes" the arm that starts from the top sections; a whole session
and a nodes session are sessions of these arms. A session's cost is its
measured cost (`analyse.measured`) in units; a unit is the price of one
uncached input token of the model. Its calls are the entries of `calls`, and
it had the whole file by the end when `analyse.whole_by_end` says so. A score
is `analyse.score` (F1 of the final answer) times 100. w and r are the prices,
in units, of a token written to the cache for five minutes and of a token read
from it, in the profile of the plan's model (`spec.profile`), as exact
fractions.

"Nodes over whole" is the sum of the nodes costs over the sum of the whole
costs, minus 1, with the interval of `picks.ratio`: the 2.5th and 97.5th
`stats.percentile` of `Bootstrap.resampled_ratios`, minus 1. Both are null when
the whole costs sum to 0, and the interval alone when those of a resample do.
The interval of a mean or of a share over a set of pairs is that of
`stats.Bootstrap.mean_ci`. Every set of pairs has its own resampling plan,
`stats.Bootstrap(len(set), docs, resamples, seed)`, where docs holds the
`doc_id` of each pair of the set in the plan's order; every nodes over whole
takes that of all pairs.

Of a question's prediction only `hit` is used, its offline judgement. Without
predictions the numbers that need it are null and the Markdown leaves them out:
`offline_misses`, `rates` and `expected` of `order.first`, and `main` of
`order.calls_priced`. A plan of the kinds main and secondary is refused without
them (`check_records`), because such a plan is measured only against the
predictions its sessions ran with; with a plan of another kind they are used
when they are given. Before anything is computed, `check_costs` prices every
session of the complete pairs again from its calls and refuses the first whose
exact price, converted to a float, is not equal to its measured cost, without a
tolerance; `checks.repriced_sessions` is the number of these sessions, two for
each complete pair. A session without `units` is one of them, though its
measured cost is the price of its calls.

`pairs`: `planned`, the number of the plan's questions, the `complete` pairs
and the number of `documents` among them. `prices`: those of the model's
profile, in units for one token of each kind (a write for an hour is
`meter.HOUR_WRITE`), with its `tier` (null for a model without one) and the USD
of a million units.

`cost`: `mean_whole` and `mean_nodes`, the mean cost of a session of each arm,
and nodes over whole. `difference`: mean_whole - mean_nodes in `units` and in
US `cents`, at the profile's USD price of a million units
(`prices.usd_per_million_units`), taken before any rounding. `dearer`: the
`pairs` whose nodes session cost strictly more than the whole session, their
`share` of all pairs with its interval, the `ties` (pairs with two equal costs)
and `median_ratio`, the median over the dearer pairs of nodes cost / whole
cost; a dearer pair whose whole session cost 0 has no such ratio and is only
counted (`left_out`), and the median of no ratio is null. `calls`: the mean
number of calls of a session of each arm, and `difference`, nodes minus whole;
`seconds`: the same of `wall_s`, null when a session of the pairs has no
`wall_s`.
`cold_start`: almost every session of the study found its fixed prompt in the
cache. Its nodes over whole prices every session as if its first call had
written the tokens that it read from the cache (`started_cold`): the calls are
priced again (`forecast.session_units`) with the cache reads of the first call
moved to its five-minute cache writes. The prompt of that call keeps its size
and so its price tier; a session whose first call read nothing, or that made no
call, costs what it cost. The other three numbers describe the usual case, over
the sessions of both arms of the complete pairs, of which one without calls
does not count: `prefix` is the most frequent number of tokens that the first
call of a session read from the cache (the larger number on a tie), `sessions`
how many sessions read exactly that many, and `extra` = (w - r) * prefix what a
session that writes them instead pays more, in units at the base prices; it is
added to nothing here. `cold_start` is null when no session made a call.

`answers`: for a set of pairs, its size (`pairs`), the mean score of each arm,
and `difference`, the mean of the nodes score minus the whole score, with its
interval, computed as `analyse.b4` computes them; an empty set has the size 0
and null for the rest. The sets: `all` pairs; the pairs of each size stratum
that occurs among them (`by_stratum`, by the `stratum` of the plan's sessions
as text, "None" for a null one); and by the nodes session's own first read
(`by_first_read`), judged as in `analyse.b3` (`first_read.hit` where
`first_read.whole` is false): it `held` the evidence; it `missed` it; it missed
it and the session had the whole file by the end (`missed_whole_by_end`); it
missed it and the session had not (`missed_not_whole_by_end`). `no_judgement`
counts the pairs in neither of the first two.

`repeats`, over the nodes sessions of the pairs. `second_search`: the
`sessions` with two or more `read_file` in `tools`, and how many of them had
the whole file by the end and how many had not. The surplus of a session is the
sum of its `tool_tokens` minus the first of the `tool_tokens` of the whole
session of the same question. That first result is not the bare file: it is the
whole file under one line that names it. One of these numbers is missing when
the nodes session has fewer `tool_tokens` than `tools` or a null among them, or
when the whole session has no first entry or a null one (its later entries do
not matter); the session then has no surplus and is only counted (`left_out`).
`surplus` describes the sessions with a second search that had the whole file
by the end, and `comparison` those whose tools are exactly one `read_file` and
then one `read_more`. In each, `sessions` counts every session of the group and
`left_out` those of them without a surplus; `minimum`, `median`, `maximum` and
`total` are the smallest surplus, the median, the largest and the sum over the
others (of no session the total is 0 and the other three are null). `priced`: w
* (the total of `surplus` - the number of sessions in that total * the median
of `comparison`) in `units`, and that as a `share` of the summed cost of the
nodes sessions of all pairs (null when that sum is 0); `priced_all`: the same
for w * the total of `surplus`. Both are null when either group has no surplus.
`tool_tokens` are the tool server's estimates, so these are estimates too.

`context`: in `repriced`, for each X of `--context`, every recorded call is
priced again with X more tokens read from the cache (`forecast.session_units`),
each call at its own price tier: a call whose prompt (input, writes and reads)
is over the tier's threshold, not one that is exactly at it, pays every price
times the tier's factor. Nodes over whole at these prices; `without_tier`, the
same ratio with every call at the base prices, the ratio alone without an
interval (null when the whole sessions cost 0); and `tier_sessions`, how many
of the `sessions` (both arms of the pairs) have a call over the threshold, 0
for a model without a tier. `tie_without_tier` is the X at which both arms cost
the same at the base prices: (summed whole costs - summed nodes costs) / (r *
(calls of all nodes sessions - calls of all whole sessions)), the costs taken
at the base prices without more context, which are the measured costs when no
recorded call is over the threshold. It is null when nodes made as many calls
as whole or fewer, and below 0 when nodes already cost more at these prices:
then no added context brings the two together, and the report says so.

`order`. `parts`: the n pairs in the plan's order cut into P parts (`--parts`);
part k = 0, 1, ... holds pairs[k * n // P : (k + 1) * n // P]. Of each part:
its `pairs`, how many of their nodes sessions had the whole file by the end
(`whole_by_end`), and their `share` (null for an empty part). `first`: the same
for the complete pairs among the first N questions of the plan (`first_pairs`,
fewer than N when one of these pairs is not complete) and for the other
complete pairs (`other_pairs`), with `first_read_missed`, the nodes sessions
whose own first read missed the evidence (as above), and `offline_misses`, the
pairs of the group whose `hit` is false; `rates`, the pairs, `whole_by_end` and
`share` over all complete pairs with an `offline_hit` and with an
`offline_miss`; and `expected`, how many of the nodes sessions of `first_pairs`
would have had the whole file by the end at these two shares: hits among
`first_pairs` * share after a hit + misses among them * share after a miss,
where a kind that does not occur among them adds 0. N is `--first`, or the
number of questions of the plans of `--samples`, which must be the same for all
(`first_count`); an N above the number of the plan's questions is refused, and
with neither option `first` is null. The top-level `first` is the N that was
used, wherever it came from. `samples` (null without the option): of each plan
of `--samples`, in the order given, its hash, kind and model, its number of
`questions`, and `same_questions`: whether they are the first that many
questions of the plan, complete or not, in the same order. `calls_priced`, the
extra calls per question: `main`, offline misses / pairs, what the cost
formulas charge in their scenario main (one more call after each offline miss);
`measured`, nodes sessions that had the whole file by the end / pairs, what
they charge at the measured rates; `recorded`, the difference of `cost.calls`.

Prices are exact fractions, converted to floats once; sums of floats use
`math.fsum`. So the output has the same bytes on every run and on every Python
version the package supports.

The layout of `review.json`, whose floats are rounded to 6 decimals at the end.
Every `interval` is [low, high]. RATIO stands for {ratio, interval}, nodes over
whole; ARMS for {whole, nodes, difference}; SET for {pairs, mean_whole,
mean_nodes, difference, interval}; SPREAD for {sessions, left_out, minimum,
median, maximum, total}; ENDED for {pairs, whole_by_end, share}.

    kind, model, dataset, split, plan_sha256: of the plan
    profile: the name of the model's price profile
    instructions: the plan's instruction variant
    export_sha256: a list, one for each export file in the order given
    manifest_sha256: of the predictions' manifest, null without predictions
    resamples, seed, parts: the options; contexts: those of --context, sorted
    first: the N that was used, or null
    prices: {usd_per_million_units, input, write_5m, write_1h, read, output,
        tier: null or {threshold, factor}}
    checks: {repriced_sessions}
    pairs: {planned, complete, documents}
    cost: {mean_whole, mean_nodes, nodes_over_whole: RATIO,
        difference: {units, cents},
        dearer: {pairs, share, interval, ties, median_ratio, left_out},
        calls: ARMS, seconds: null or ARMS,
        cold_start: null or {nodes_over_whole: RATIO, prefix, sessions, extra}}
    answers: {all: SET, by_stratum: {the stratum: SET, ...},
        by_first_read: {held: SET, missed: SET, missed_whole_by_end: SET,
            missed_not_whole_by_end: SET, no_judgement}}
    repeats: {second_search: {sessions, whole_by_end, not_whole_by_end},
        surplus: SPREAD, comparison: SPREAD,
        priced: null or {units, share}, priced_all: null or {units, share}}
    context: {repriced: [{context, nodes_over_whole: RATIO, without_tier,
            tier_sessions, sessions}, ...], one for each of `contexts`,
        tie_without_tier}
    order: {parts: [ENDED, ...],
        first: null or {first_pairs: ENDED and {first_read_missed,
            offline_misses}, other_pairs: the same, rates: null or
            {offline_hit: ENDED, offline_miss: ENDED}, expected},
        samples: null or [{plan_sha256, kind, model, questions,
            same_questions}, ...],
        calls_priced: {main, measured, recorded}}
"""
from __future__ import annotations

import json
import math
import os
import statistics
from collections import Counter
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import stats
from ..files import InputError
from ..live import meter
from . import analyse, forecast, picks, study
from . import plan as plans
from .spec import ARMS, profile

REVIEW_JSON = "review.json"
REVIEW_MD = "review.md"
PARTS = 10  # the default number of parts of the plan's order
READ_FILE, READ_MORE = forecast.TOOLS

Record = Dict[str, Any]
Cost = Dict[Tuple[str, str], float]


class ReviewError(InputError):
    """The inputs of `cc review` do not belong together, or there is nothing to review."""


# ---------------------------------------------------------------- small rules

def first_read_held(nodes: Record) -> Optional[bool]:
    """Whether the first read of a nodes session held the evidence, as `analyse.b3` reads it: `first_read.hit`
    where `first_read.whole` is false; None without such a judgement."""
    first = nodes.get("first_read")
    if not isinstance(first, dict) or first.get("whole") is not False or not isinstance(first.get("hit"), bool):
        return None
    return first["hit"]


def surplus(nodes: Record, whole: Record) -> Optional[int]:
    """The tokens of all tool results of a nodes session minus those of the first tool result of the whole
    session of the same question (the whole file under one line that names it); None when one of these numbers
    is missing, also when the nodes session has fewer of them than tools."""
    sent, file = nodes["tool_tokens"], whole["tool_tokens"][:1]
    if not file or len(sent) < len(nodes["tools"]) or None in sent + file:
        return None
    return sum(sent) - file[0]


def spread(values: Sequence[Optional[int]]) -> Record:
    """How many sessions, how many of them without a surplus (`left_out`), and of the others the smallest
    surplus, the median and the largest (null without one) and the total."""
    known = [v for v in values if v is not None]
    return {"sessions": len(values), "left_out": len(values) - len(known), "minimum": min(known, default=None),
            "median": analyse._median(known), "maximum": max(known, default=None), "total": sum(known)}


def ended(pairs: Sequence[str], nodes: Dict[str, Record]) -> Record:
    """How many pairs, how many of their nodes sessions had the whole file by the end, and that share (null for
    no pair)."""
    k = sum(1 for q in pairs if analyse.whole_by_end(nodes[q]))
    return {"pairs": len(pairs), "whole_by_end": k, "share": k / len(pairs) if pairs else None}


def means(values: Dict[str, List[float]]) -> Record:
    """The mean of each arm's values, and `difference`, nodes minus whole."""
    mean = {arm: math.fsum(values[arm]) / len(values[arm]) for arm in ARMS}
    return {**mean, "difference": mean["nodes"] - mean["whole"]}


def started_cold(calls: Sequence[Sequence[int]]) -> List[List[int]]:
    """A session's calls as if its first had written, for five minutes, the tokens that it read from the cache."""
    out = [list(c) for c in calls]
    if out:
        inp, w5, w1h, read, answer = out[0]
        out[0] = [inp, w5 + read, w1h, 0, answer]
    return out


def reprice(calls: Sequence[Sequence[int]], extra: int, model: str) -> Tuple[Fraction, Fraction, bool]:
    """A session's calls, each with `extra` more tokens read from the cache: their price with each call at its
    own tier (`forecast.session_units`), their price at the base prices, and whether a call is over the tier's
    threshold (`costs.Profile.factor` is not 1)."""
    prof = profile(model).exact()
    total, base, over = Fraction(0), Fraction(0), False
    for inp, w5, w1h, read, out in calls:
        units = forecast.session_units([[inp, w5, w1h, read + extra, out]], model)
        factor = prof.factor(inp + w5 + w1h + read + extra)
        total, base, over = total + units, base + units / factor, over or factor != 1
    return total, base, over


# ---------------------------------------------------------------- inputs and checks

def check_records(records: Dict[forecast.Key, Record], plan: Dict[str, Any], manifest_sha: Optional[str]) -> None:
    """`analyse.check_records`, with `manifest_sha` None when there are no predictions. ReviewError for a plan
    of the kinds main and secondary without them: its records must name the manifest of the predictions their
    sessions ran with."""
    if manifest_sha is None and plan["kind"] in plans.MAIN_KINDS:
        raise ReviewError(f"a {plan['kind']} plan is reviewed only with the predictions its sessions ran with; "
                          f"give them with --predictions")
    analyse.check_records(records, plan, manifest_sha)


def first_count(first: Optional[int], samples: Sequence[Dict[str, Any]]) -> Optional[int]:
    """N of the first N questions of the plan: `first`, or the number of questions of the plans in `samples`;
    None with neither. ReviewError when these plans differ in that number, or when it is not `first`."""
    sizes = sorted({len(study.plan_questions(s)) for s in samples})
    if len(sizes) > 1:
        raise ReviewError(f"the plans of --samples have {', '.join(str(n) for n in sizes)} questions; they must "
                          f"all have the same number")
    if first is not None and sizes and sizes[0] != first:
        raise ReviewError(f"--first is {first}, but the plans of --samples have {sizes[0]} questions; the two "
                          f"must agree")
    return first if first is not None or not sizes else sizes[0]


def check_costs(pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]], cost: Cost, model: str) -> int:
    """For every session of the pairs, `forecast.session_units` of its calls, as a float, is exactly its
    measured cost. Returns how many sessions were compared; ReviewError names the first that differs."""
    for q in pairs:
        for arm in ARMS:
            again = float(forecast.session_units(by_arm[arm][q]["calls"], model))
            if again != cost[(q, arm)]:
                raise ReviewError(f"question {q} arm {arm}: its calls cost {again} units at the prices of {model}, "
                                  f"its record says {cost[(q, arm)]}; the calls cannot be priced again")
    return len(ARMS) * len(pairs)


# ---------------------------------------------------------------- the sections (defined in the module docstring)

def prices(model: str) -> Record:
    """The prices of the model's profile: a million units in USD, and each kind of token in units."""
    p = profile(model)
    return {"usd_per_million_units": p.usd_per_mtok, "input": 1, "write_5m": p.w, "write_1h": meter.HOUR_WRITE,
            "read": p.r, "output": p.o,
            "tier": None if p.tier is None else {"threshold": p.tier[0], "factor": p.tier[1]}}


def cold_start(sessions: Dict[str, List[Record]], model: str, boot: stats.Bootstrap) -> Optional[Record]:
    """`cost.cold_start` of the sessions of the pairs by arm; None when no session made a call."""
    reads = Counter(r["calls"][0][3] for arm in ARMS for r in sessions[arm] if r["calls"])
    if not reads:
        return None
    prefix = max(reads, key=lambda tokens: (reads[tokens], tokens))
    p = profile(model).exact()
    paid = {arm: [float(forecast.session_units(started_cold(r["calls"]), model)) for r in sessions[arm]]
            for arm in ARMS}
    return {"nodes_over_whole": picks.ratio(paid["nodes"], paid["whole"], boot), "prefix": prefix,
            "sessions": reads[prefix], "extra": float((p.w - p.r) * prefix)}


def cost_section(pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]], cost: Cost, model: str,
                 boot: stats.Bootstrap) -> Record:
    """The section `cost`."""
    sessions = {arm: [by_arm[arm][q] for q in pairs] for arm in ARMS}
    paid = {arm: [cost[(q, arm)] for q in pairs] for arm in ARMS}
    both = list(zip(paid["nodes"], paid["whole"]))
    mean = means(paid)
    saved = mean["whole"] - mean["nodes"]
    share, interval = picks._share_ci([n > w for n, w in both], boot)
    dearer = sum(1 for n, w in both if n > w)
    ratios = [n / w for n, w in both if n > w > 0]
    seconds = {arm: [r.get("wall_s") for r in sessions[arm]] for arm in ARMS}
    timed = all(analyse._number(s) for arm in ARMS for s in seconds[arm])
    return {
        "mean_whole": mean["whole"], "mean_nodes": mean["nodes"],
        "nodes_over_whole": picks.ratio(paid["nodes"], paid["whole"], boot),
        "difference": {"units": saved, "cents": 100 * profile(model).usd(saved)},
        "dearer": {"pairs": dearer, "share": share, "interval": interval, "ties": sum(1 for n, w in both if n == w),
                   "median_ratio": analyse._median(ratios), "left_out": dearer - len(ratios)},
        "calls": means({arm: [len(r["calls"]) for r in sessions[arm]] for arm in ARMS}),
        "seconds": means(seconds) if timed else None,
        "cold_start": cold_start(sessions, model, boot),
    }


def answers(pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]], doc_of: Dict[str, str],
            stratum_of: Dict[str, Any], resamples: int, seed: int) -> Record:
    """The section `answers`."""
    held = {q: first_read_held(by_arm["nodes"][q]) for q in pairs}
    missed = [q for q in pairs if held[q] is False]
    back = {q for q in missed if analyse.whole_by_end(by_arm["nodes"][q])}

    def of(group: List[str]) -> Record:
        mean = {f"mean_{arm}": 100 * statistics.fmean([analyse.score(by_arm[arm][q]) for q in group]) if group
                else None for arm in ARMS}
        return {**analyse._difference(group, by_arm, "f1_final", doc_of, resamples, seed), **mean}
    return {"all": of(list(pairs)),
            "by_stratum": {str(k): of([q for q in pairs if stratum_of[q] == k])
                           for k in sorted({stratum_of[q] for q in pairs}, key=str)},
            "by_first_read": {"held": of([q for q in pairs if held[q] is True]), "missed": of(missed),
                              "missed_whole_by_end": of([q for q in missed if q in back]),
                              "missed_not_whole_by_end": of([q for q in missed if q not in back]),
                              "no_judgement": sum(1 for q in pairs if held[q] is None)}}


def repeats(pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]], cost: Cost, model: str) -> Record:
    """The section `repeats`."""
    nodes, whole = by_arm["nodes"], by_arm["whole"]
    second = [q for q in pairs if nodes[q]["tools"].count(READ_FILE) >= 2]
    back = [q for q in second if analyse.whole_by_end(nodes[q])]
    again = spread([surplus(nodes[q], whole[q]) for q in back])
    once = spread([surplus(nodes[q], whole[q]) for q in pairs if nodes[q]["tools"] == [READ_FILE, READ_MORE]])
    paid = math.fsum(cost[(q, "nodes")] for q in pairs)
    write = profile(model).exact().w

    def price(tokens: Fraction) -> Record:
        units = float(write * tokens)
        return {"units": units, "share": units / paid if paid else None}
    priced = priced_all = None
    if again["median"] is not None and once["median"] is not None:
        counted = again["sessions"] - again["left_out"]
        priced = price(again["total"] - counted * Fraction(once["median"]))
        priced_all = price(Fraction(again["total"]))
    return {"second_search": {"sessions": len(second), "whole_by_end": len(back),
                              "not_whole_by_end": len(second) - len(back)},
            "surplus": again, "comparison": once, "priced": priced, "priced_all": priced_all}


def context_section(pairs: Sequence[str], by_arm: Dict[str, Dict[str, Record]], model: str, values: Sequence[int],
                    boot: stats.Bootstrap) -> Record:
    """The section `context`."""
    calls = {arm: [by_arm[arm][q]["calls"] for q in pairs] for arm in ARMS}

    def at(extra: int) -> Tuple[Dict[str, List[float]], Dict[str, Fraction], int]:
        """Per arm the price of each session and the summed price at the base prices, and the sessions with a
        call over the tier's threshold."""
        priced = {arm: [reprice(c, extra, model) for c in calls[arm]] for arm in ARMS}
        return ({arm: [float(total) for total, _, _ in priced[arm]] for arm in ARMS},
                {arm: sum((base for _, base, _ in priced[arm]), Fraction(0)) for arm in ARMS},
                sum(1 for arm in ARMS for _, _, over in priced[arm] if over))
    rows = []
    for x in values:
        paid, base, over = at(x)
        rows.append({"context": x, "nodes_over_whole": picks.ratio(paid["nodes"], paid["whole"], boot),
                     "without_tier": float(base["nodes"] / base["whole"] - 1) if base["whole"] else None,
                     "tier_sessions": over, "sessions": len(ARMS) * len(pairs)})
    more = sum(len(c) for c in calls["nodes"]) - sum(len(c) for c in calls["whole"])
    base = at(0)[1]
    read = profile(model).exact().r
    return {"repriced": rows,
            "tie_without_tier": float((base["whole"] - base["nodes"]) / (read * more)) if more > 0 else None}


def first_section(pairs: Sequence[str], nodes: Dict[str, Record], pred: Optional[Dict[str, Dict[str, Any]]],
                  questions: Sequence[str]) -> Record:
    """`order.first`: the pairs among `questions`, the plan's first N, against the others."""
    early = set(questions)
    mine, others = [q for q in pairs if q in early], [q for q in pairs if q not in early]

    def of(group: Sequence[str]) -> Record:
        return {**ended(group, nodes),
                "first_read_missed": sum(1 for q in group if first_read_held(nodes[q]) is False),
                "offline_misses": None if pred is None else sum(1 for q in group if pred[q]["hit"] is False)}
    out: Record = {"first_pairs": of(mine), "other_pairs": of(others), "rates": None, "expected": None}
    if pred is not None:
        rates, expected = {}, Fraction(0)
        for name, hit in (("offline_hit", True), ("offline_miss", False)):
            rates[name] = ended([q for q in pairs if pred[q]["hit"] is hit], nodes)
            among = sum(1 for q in mine if pred[q]["hit"] is hit)
            if among:
                expected += among * Fraction(rates[name]["whole_by_end"], rates[name]["pairs"])
        out.update(rates=rates, expected=float(expected))
    return out


def order(pairs: Sequence[str], nodes: Dict[str, Record], plan: Dict[str, Any],
          pred: Optional[Dict[str, Dict[str, Any]]], first: Optional[int], samples: Sequence[Dict[str, Any]],
          parts: int, recorded: float) -> Record:
    """The section `order`; `recorded` is the difference of `cost.calls`."""
    n = len(pairs)
    questions = study.plan_questions(plan)
    rows = []
    for s in samples:
        mine = study.plan_questions(s)
        rows.append({"plan_sha256": plans.plan_hash(s), "kind": s["kind"], "model": s["model"],
                     "questions": len(mine), "same_questions": mine == questions[:len(mine)]})
    return {
        "parts": [ended(pairs[k * n // parts:(k + 1) * n // parts], nodes) for k in range(parts)],
        "first": None if first is None else first_section(pairs, nodes, pred, questions[:first]),
        "samples": rows or None,
        "calls_priced": {
            "main": None if pred is None else sum(1 for q in pairs if pred[q]["hit"] is False) / n,
            "measured": sum(1 for q in pairs if analyse.whole_by_end(nodes[q])) / n, "recorded": recorded},
    }


# ---------------------------------------------------------------- everything

def review(records: Dict[forecast.Key, Record], plan: Dict[str, Any], pred: Optional[Dict[str, Dict[str, Any]]],
           context_values: Sequence[int], first: Optional[int], samples: Sequence[Dict[str, Any]], parts: int,
           resamples: int, seed: int) -> Record:
    """Every section of the module from the records of a plan's sessions and its predictions (None without
    them), after the checks of the module; ReviewError for a refusal, and the PicksError of `picks.contexts`
    for a context."""
    values = picks.contexts(context_values)
    n = first_count(first, samples)
    pairs, by_arm, cost = picks.complete_pairs(records, plan)
    questions = study.plan_questions(plan)
    if not pairs:
        raise ReviewError(f"none of the plan's {len(questions)} pairs is complete (both sessions usable); there is "
                          f"nothing to review")
    if n is not None and n > len(questions):
        raise ReviewError(f"the first {n} questions of the plan are asked for (--first, --samples), but it has only "
                          f"{len(questions)}")
    model = plan["model"]
    repriced = check_costs(pairs, by_arm, cost, model)
    doc_of = {s["qid"]: s["doc_id"] for s in plan["sessions"]}
    stratum_of = {s["qid"]: s["stratum"] for s in plan["sessions"]}
    boot = stats.Bootstrap(len(pairs), [doc_of[q] for q in pairs], resamples, seed)
    costs = cost_section(pairs, by_arm, cost, model, boot)
    return {
        "kind": plan["kind"], "model": model, "profile": profile(model).name, "dataset": plan["dataset"],
        "split": plan["split"], "instructions": plans.variant(plan), "plan_sha256": plans.plan_hash(plan),
        "resamples": resamples, "seed": seed, "contexts": values, "first": n, "parts": parts,
        "prices": prices(model),
        "checks": {"repriced_sessions": repriced},
        "pairs": {"planned": len(questions), "complete": len(pairs), "documents": boot.k},
        "cost": costs,
        "answers": answers(pairs, by_arm, doc_of, stratum_of, resamples, seed),
        "repeats": repeats(pairs, by_arm, cost, model),
        "context": context_section(pairs, by_arm, model, values, boot),
        "order": order(pairs, by_arm["nodes"], plan, pred, n, samples, parts, costs["calls"]["difference"]),
    }


# ---------------------------------------------------------------- output

def _plus(value: Any, digits: int = 2) -> str:
    """A difference with its sign and fixed decimals (-0.00 for a negative one that rounds to zero), or n/a."""
    return "n/a" if value is None else f"{value:+.{digits}f}"


def _plus_interval(value: Any) -> str:
    return "n/a" if value is None else f"{_plus(value[0])} to {_plus(value[1])}"


def _cell(value: Any) -> str:
    return "n/a" if value is None else str(value)


def markdown(d: Record) -> str:
    """The report of `review.json`, from its rounded data alone: the opening that says what the numbers are,
    then the sections in the module's order."""
    p, c, a, re, co, o = d["pairs"], d["cost"], d["answers"], d["repeats"], d["context"], d["order"]
    fmt, pct, tier = analyse.fmt, picks._pct, d["prices"]["tier"]
    calls, dearer, cold = c["calls"], c["dearer"], c["cold_start"]
    seconds = c["seconds"] or {"whole": None, "nodes": None, "difference": None}
    n = d["checks"]["repriced_sessions"]
    lines = [f"# Review of the {d['kind']} plan {d['plan_sha256']}", "",
             f"Model {d['model']} (profile {d['profile']}), instructions {d['instructions']}, data set "
             f"{d['dataset']}, split {d['split']}, {d['resamples']} bootstrap resamples over documents with the seed "
             f"{d['seed']}.", "",
             "Everything in this file was chosen after the sessions ran and their results were known. A review of "
             "the draft write-up first computed numbers of this kind on 25 December 2026; the command that writes "
             "this file was added on 26 December 2026. Nothing in it has a bar, and it carries no verdict. Whole is "
             "the arm that starts from the whole file, nodes the arm that starts from the top "
             "sections; in both the agent was free to read more. Every cost is that of a session with all its calls, "
             "in units: a unit is the price of one uncached input token, and a million units are "
             f"{d['prices']['usd_per_million_units']} USD. A percentage with a sign compares two totals of such "
             "costs, the first over the second, minus 1; a percentage without a sign is a share.", "",
             f"Priced again from their calls, the {n} sessions of the complete pairs cost exactly what was measured.",
             "",
             "## Pairs", "",
             "| planned pairs | complete pairs | documents |", "|---|---|---|",
             f"| {p['planned']} | {p['complete']} | {p['documents']} |", "",
             "## Cost", "",
             "| arm | mean cost | calls per session | seconds per session |", "|---|---|---|---|"]
    for arm in ARMS:
        lines.append(f"| {arm} | {fmt(c[f'mean_{arm}'], 2)} | {fmt(calls[arm])} | {fmt(seconds[arm], 2)} |")
    lines += ["", f"Whole minus nodes, per question: {_plus(c['difference']['units'])} units, "
                  f"{_plus(c['difference']['cents'], 4)} US cents. Nodes minus whole, per session: "
                  f"{_plus(calls['difference'], 3)} calls, {_plus(seconds['difference'])} seconds.", "",
              "| nodes against whole | value | 95% interval |", "|---|---|---|",
              f"| nodes over whole | {picks._ratio_cells(c['nodes_over_whole'])} |"]
    if cold is not None:
        lines.append(f"| nodes over whole, every session started cold | "
                     f"{picks._ratio_cells(cold['nodes_over_whole'])} |")
    lines += [f"| share of the pairs in which nodes cost more | {pct(dearer['share'])} | "
              f"{picks._pct_interval(dearer['interval'])} |", "",
              f"Nodes cost more in {dearer['pairs']} pairs, and both arms the same in {dearer['ties']}. Where nodes "
              f"cost more, the median of nodes cost over whole cost is {fmt(dearer['median_ratio'])}."
              + (f" Pairs among them without this ratio, because their whole session cost nothing: "
                 f"{dearer['left_out']}." if dearer["left_out"] else "")]
    if cold is not None:
        lines += ["", "A session that starts cold is priced as if its first call had written the tokens that it read "
                      f"from the cache. The first call of {cold['sessions']} of the {n} sessions read {cold['prefix']} "
                      "tokens from the cache, the most frequent number; writing them instead costs "
                      f"{fmt(cold['extra'], 2)} units more at the base prices."]
    lines += ["", "## Answers", "",
              "Scores are the F1 of the final answer, times 100. The size strata are those of the plan, 0 with the "
              "smallest files. The first read is the nodes session's own; "
              f"{a['by_first_read']['no_judgement']} pairs have no judgement of it.", "",
              "| pairs | number | whole | nodes | nodes - whole | 95% interval |", "|---|---|---|---|---|---|"]
    sets = [("all", a["all"])] + [(f"size stratum {k}", x) for k, x in sorted(a["by_stratum"].items())]
    sets += [(text, a["by_first_read"][name]) for name, text in (
        ("held", "first read held the evidence"), ("missed", "first read missed it"),
        ("missed_whole_by_end", "missed, whole file by the end"),
        ("missed_not_whole_by_end", "missed, not the whole file"))]
    for text, x in sets:
        lines.append(f"| {text} | {x['pairs']} | {fmt(x['mean_whole'], 2)} | {fmt(x['mean_nodes'], 2)} | "
                     f"{_plus(x['difference'])} | {_plus_interval(x['interval'])} |")
    second = re["second_search"]
    lines += ["", "## Second searches", "",
              f"{second['sessions']} nodes sessions called read_file two or more times; {second['whole_by_end']} of "
              f"them had the whole file by the end and {second['not_whole_by_end']} had not. A further read_file "
              "searches the file again and can send a section a second time. The surplus of a nodes session is the "
              "sum of its tool results minus the first tool result of the other arm's session, in tokens as the tool "
              "server estimates them; that first result is the whole file under one line that names it. A session for "
              "which one of these numbers is missing is left out. One read_file and then one read_more send every "
              "section once, so their surplus is what their own header lines add beyond that one line.", "",
              "| surplus of the nodes sessions with | sessions | left out | smallest | median | largest | total |",
              "|---|---|---|---|---|---|---|"]
    for name, text in (("surplus", "a second search and the whole file by the end"),
                       ("comparison", "one read_file, then one read_more")):
        x = re[name]
        lines.append(f"| {text} | {x['sessions']} | {x['left_out']} | {_cell(x['minimum'])} | {fmt(x['median'], 1)} | "
                     f"{_cell(x['maximum'])} | {x['total']} |")
    lines += ["", "| the first line's total, at the price of a cache write | units | share of the cost of all nodes "
                  "sessions |", "|---|---|---|"]
    for name, text in (("priced", "less the second line's median for each session"), ("priced_all", "all of it")):
        x = re[name] or {"units": None, "share": None}
        lines.append(f"| {text} | {fmt(x['units'], 2)} | {pct(x['share'])} |")
    lines += ["", "## A longer context", "",
              "No session ran with more context. Every recorded call is priced again with the added tokens read from "
              "the cache. " + ("The model has no price tier." if tier is None else
                               f"A call whose prompt is over {tier['threshold']} tokens pays {tier['factor']} times "
                               "every price (the price tier); the column without the tier leaves that out."), "",
              "| tokens added | nodes over whole | 95% interval | without the tier | sessions with a call in the "
              "tier | sessions |", "|---|---|---|---|---|---|"]
    for x in co["repriced"]:
        lines.append(f"| {x['context']} | {picks._ratio_cells(x['nodes_over_whole'])} | "
                     f"{pct(x['without_tier'], True)} | {x['tier_sessions']} | {x['sessions']} |")
    tie = co["tie_without_tier"]
    lines += ["", "The nodes sessions did not make more calls, so no tie is computed." if tie is None
              else "Without the tier, nodes already cost more than whole with no context added, so no added context "
                   "brings the two together." if tie < 0
              else f"Without the tier, both arms cost the same with {fmt(tie, 0)} tokens added.", "",
              "## The order of the plan", "",
              f"The pairs in the plan's order, cut into {d['parts']} parts, and the nodes sessions that had the whole "
              "file by the end.", "",
              "| part | pairs | whole file by the end | share |", "|---|---|---|---|"]
    lines += [f"| {k} | {x['pairs']} | {x['whole_by_end']} | {pct(x['share'])} |" for k, x in enumerate(o["parts"], 1)]
    if o["first"] is not None:
        first = o["first"]
        known = first["rates"] is not None
        lines += ["", f"The complete pairs among the first {d['first']} questions of the plan, and the other complete "
                      "pairs.", "", "| pairs | number | whole file by the end | share | first read missed |"
                  + (" offline misses |" if known else ""), "|---|---|---|---|---|" + ("---|" if known else "")]
        for text, x in ((f"the first {d['first']} questions", first["first_pairs"]),
                        ("the others", first["other_pairs"])):
            lines.append(f"| {text} | {x['pairs']} | {x['whole_by_end']} | {pct(x['share'])} | "
                         f"{x['first_read_missed']} |" + (f" {x['offline_misses']} |" if known else ""))
        if known:
            hit, miss = first["rates"]["offline_hit"], first["rates"]["offline_miss"]
            lines += ["", f"Over all pairs, {hit['whole_by_end']} of {hit['pairs']} nodes sessions had the whole file "
                          f"by the end after an offline hit ({pct(hit['share'])}) and {miss['whole_by_end']} of "
                          f"{miss['pairs']} after an offline miss ({pct(miss['share'])}). At these two shares "
                          f"{fmt(first['expected'], 2)} of the {first['first_pairs']['pairs']} among the first "
                          f"{d['first']} questions would have had it."]
    if o["samples"] is not None:
        lines += ["", "| sample plan | kind | model | questions | the plan's first questions, in order |",
                  "|---|---|---|---|---|"]
        lines += [f"| {x['plan_sha256']} | {x['kind']} | {x['model']} | {x['questions']} | "
                  f"{'yes' if x['same_questions'] else 'no'} |" for x in o["samples"]]
    x = o["calls_priced"]
    lines += ["", "| more calls of nodes, per question | value |", "|---|---|"]
    if x["main"] is not None:
        lines.append(f"| charged by the cost formulas in the scenario main, one after each offline miss | "
                     f"{_plus(x['main'], 4)} |")
    lines += [f"| charged at the measured rates, one for each whole file by the end | {_plus(x['measured'], 4)} |",
              f"| recorded | {_plus(x['recorded'], 4)} |"]
    return "\n".join(lines + [""])


def existing_output(out_dir: Path) -> None:
    """InputError when `review.json` or `review.md` is in `out_dir`, a link included, even one that points
    nowhere: the test is `os.path.lexists`, which does not follow links."""
    for name in (REVIEW_JSON, REVIEW_MD):
        if os.path.lexists(Path(out_dir) / name):
            raise InputError(f"{Path(out_dir) / name} exists; a file is never overwritten, choose another --out")


def write(result: Record, out_dir: Path) -> Tuple[str, str]:
    """Write `review.json` (sorted keys, floats rounded to 6 decimals by `analyse.rounded`) and `review.md` in
    `out_dir`; neither may exist, not even as a link that points nowhere (`existing_output`). Returns their
    SHA-256. ReviewError, with nothing written, when a value is not a finite number."""
    out_dir = Path(out_dir)
    existing_output(out_dir)
    data = analyse.rounded(result)
    try:
        text = json.dumps(data, indent=1, sort_keys=True, ensure_ascii=True, allow_nan=False) + "\n"
    except ValueError:
        raise ReviewError("a value is not a finite number; nothing was written") from None
    report = markdown(data)
    return study.write_new(out_dir / REVIEW_JSON, text), study.write_new(out_dir / REVIEW_MD, report)
