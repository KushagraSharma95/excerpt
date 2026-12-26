"""The numbers added after a review of the draft write-up (excerptbench.cc.review, `cc review`)."""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

import pytest

from test_cc_forecast import call, params_file, record, table_file, write_export
from test_cc_picks import numbered, percent, percents, sha, table, two
from test_cc_support import MODEL

from excerptbench import stats
from excerptbench.cc import analyse, cli, forecast, picks, review
from excerptbench.cc import plan as plans
from excerptbench.files import InputError

W, N = "whole", "nodes"
READ, MORE = "read_file", "read_more"
SONNET, FABLE = "claude-sonnet-5-5", "claude-fable-5-2"  # models without a price tier
BENCH = Path(__file__).resolve().parent.parent
STUDY = BENCH / "results" / "cc-study"


def units(calls, extra=0, tier=True):
    """The price of calls [input, write_5m, write_1h, read, output] at the Haiku prices written out, each with
    `extra` more tokens read from the cache; over 100,000 prompt tokens every price is five times as high."""
    total = Fraction(0)
    for inp, w5, w1h, read, out in calls:
        price = inp + Fraction(5, 4) * w5 + 2 * w1h + Fraction(1, 10) * (read + extra) + 5 * out
        total += price * (5 if tier and inp + w5 + w1h + read + extra > 100000 else 1)
    return total


def over(numerators, denominators, boot):
    """A ratio of two totals minus 1 and its interval, written out."""
    resampled = boot.resampled_ratios(numerators, denominators)
    return {"ratio": math.fsum(numerators) / math.fsum(denominators) - 1,
            "interval": [stats.percentile(resampled, 0.025) - 1, stats.percentile(resampled, 0.975) - 1]}


def close(got, expected):
    """Equal up to the noise of floating point, at any depth."""
    if isinstance(expected, dict):
        assert set(got) == set(expected)
        for key in expected:
            close(got[key], expected[key])
    elif isinstance(expected, (list, tuple)):
        assert len(got) == len(expected)
        for a, b in zip(got, expected):
            close(a, b)
    elif isinstance(expected, float):
        assert got == pytest.approx(expected, rel=1e-12, abs=1e-12)
    else:
        assert got == expected and type(got) is type(expected)


# ---------------------------------------------------------------- the cost, by hand

PAIRS = ["p1", "p2", "p3", "p4", "p5"]
DOCS = {"p1": "d1", "p2": "d1", "p3": "d2", "p4": "d3", "p5": "d4"}
# measured (whole, nodes): p2 is a tie, nodes cost more in p3 (1.4 times) and p5 (2 times)
COSTS = {"p1": (100.0, 80.0), "p2": (90.0, 90.0), "p3": (50.0, 70.0), "p4": (200.0, 150.0), "p5": (60.0, 120.0)}
CALLS = {"p1": (1, 2), "p2": (2, 2), "p3": (2, 3), "p4": (2, 2), "p5": (3, 4)}
SECONDS = {"p1": (1.0, 2.0), "p2": (2.0, 3.0), "p3": (3.0, 4.0), "p4": (4.0, 5.0), "p5": (5.0, 8.5)}
# tokens the first call read from the cache: 3,268 and 3,314 four times each, 0 and 1,263 once
PREFIX = {"p1": (3268, 3268), "p2": (3268, 3268), "p3": (3314, 3314), "p4": (3314, 3314), "p5": (0, 1263)}


def hand_boot(pairs=PAIRS, docs=DOCS, resamples=60, seed=5):
    return stats.Bootstrap(len(pairs), [docs[q] for q in pairs], resamples, seed)


def hand_costs():
    by_arm = {arm: {q: record(q, arm, wall_s=SECONDS[q][i], calls=[[7, 11, 13, PREFIX[q][i], 17]]
                              + [[7, 11, 13, 9999, 17]] * (CALLS[q][i] - 1)) for q in PAIRS}
              for i, arm in enumerate((W, N))}
    return by_arm, {(q, arm): COSTS[q][i] for q in PAIRS for i, arm in enumerate((W, N))}


def test_the_cost_by_hand():
    by_arm, cost = hand_costs()
    out = review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())
    whole, nodes = [COSTS[q][0] for q in PAIRS], [COSTS[q][1] for q in PAIRS]
    assert (out["mean_whole"], out["mean_nodes"]) == (100.0, 102.0)  # 500 and 510 over 5 pairs
    assert out["nodes_over_whole"] == over(nodes, whole, hand_boot())
    assert out["nodes_over_whole"]["ratio"] == 510 / 500 - 1
    # whole minus nodes: 2 units less, at 0.10 USD per million units, in cents
    close(out["difference"], {"units": -2.0, "cents": -2 * 0.10 / 1e6 * 100})
    assert out["dearer"] == {"pairs": 2, "share": 0.4, "ties": 1, "left_out": 0,
                             "interval": list(hand_boot().mean_ci([0.0, 0.0, 1.0, 0.0, 1.0])[1:]),
                             "median_ratio": pytest.approx(1.7)}  # of 1.4 and 2.0
    close(out["calls"], {W: 2.0, N: 2.6, "difference": 0.6})  # 10 and 13 calls
    close(out["seconds"], {W: 3.0, N: 4.5, "difference": 1.5})


def test_the_cold_start_by_hand():
    by_arm, cost = hand_costs()
    cold = review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())["cold_start"]
    # two numbers of tokens are read four times each: the larger one; 1.25 - 0.1 units more for each token
    assert (cold["prefix"], cold["sessions"], cold["extra"]) == (3314, 4, 3811.1)
    # each session pays 1.15 units more for each token that its own first call read, p5 for 0 and for 1,263: a
    # first call costs 131.75 units and 1.25 for each such token, a later one 1,131.65
    paid = [[131.75 + 1.25 * PREFIX[q][i] + 1131.65 * (CALLS[q][i] - 1) for q in PAIRS] for i in (0, 1)]
    close(cold["nodes_over_whole"], over(paid[1], paid[0], hand_boot()))
    close(cold["nodes_over_whole"]["ratio"], 27745.7 / 22772 - 1)
    by_arm[N]["p4"]["calls"][0][3] = 3268  # now five sessions read 3,268
    cold = review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())["cold_start"]
    assert (cold["prefix"], cold["sessions"], cold["extra"]) == (3268, 5, 3758.2)
    # a session without a call has no first call: it does not count as one that read 0 tokens
    for q in ("p1", "p2"):
        by_arm[W][q]["calls"] = by_arm[N][q]["calls"] = []
    cold = review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())["cold_start"]
    assert (cold["prefix"], cold["sessions"]) == (3314, 3)
    for arm in (W, N):
        for q in PAIRS:
            by_arm[arm][q]["calls"] = []
    assert review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())["cold_start"] is None


def test_a_session_that_starts_cold_writes_what_its_first_call_read():
    calls = [[2, 690, 100, 3168, 100], [2, 600, 0, 3958, 40]]
    assert review.started_cold(calls) == [[2, 3858, 100, 0, 100], [2, 600, 0, 3958, 40]]
    assert calls[0] == [2, 690, 100, 3168, 100]  # the record stays as it is
    assert review.started_cold([]) == [] and review.started_cold([[2, 5, 0, 0, 1]]) == [[2, 5, 0, 0, 1]]


def test_a_cold_first_call_keeps_its_price_tier():
    # whole: a first prompt of 100,960 tokens, over the threshold cold as well; nodes: one of 100,000, not over it
    by_arm = sessions_of(g={W: [[2, 97000, 0, 3958, 40]], N: [[2, 96040, 0, 3958, 40]]})
    cost = {("g", arm): float(units(by_arm[arm]["g"]["calls"])) for arm in (W, N)}
    boot = stats.Bootstrap(1, ["a"], 5, 1)
    cold = review.cost_section(["g"], by_arm, cost, MODEL, boot)["cold_start"]
    # 5 * (2 + 1.25 * 100,958 + 200) and 2 + 1.25 * 99,998 + 200
    close(cold["nodes_over_whole"]["ratio"], 125199.5 / 631997.5 - 1)
    assert cold["extra"] == pytest.approx(1.15 * 3958)  # at the base prices


def test_a_session_that_started_cold_costs_what_it_cost():
    warm, cold = [[2, 690, 0, 3268, 100]], [[2, 3958, 0, 0, 100]]
    by_arm = sessions_of(g1={W: warm, N: cold}, g2={W: warm, N: []})
    cost = {(q, arm): float(units(by_arm[arm][q]["calls"])) for q in ("g1", "g2") for arm in (W, N)}
    out = review.cost_section(["g1", "g2"], by_arm, cost, MODEL, stats.Bootstrap(2, ["a", "b"], 5, 1))["cold_start"]
    # a cold start costs 2 + 1.25 * 3,958 + 500 = 5,449.5 units: once for nodes, twice for whole
    assert out["nodes_over_whole"]["ratio"] == -0.5
    assert (out["prefix"], out["sessions"], cost[("g1", N)]) == (3268, 2, 5449.5)


def cold_start_of(**groups):
    """`cost.cold_start` of the sessions of `groups`, each pair with a document of its own."""
    by_arm = sessions_of(**groups)
    cost = {(q, arm): float(units(g[arm])) for q, g in groups.items() for arm in (W, N)}
    boot = stats.Bootstrap(len(groups), list(groups), 5, 1)
    return review.cost_section(list(groups), by_arm, cost, MODEL, boot)["cold_start"]


def test_a_first_call_that_read_nothing_counts_for_the_usual_prefix():
    cold, warm = [[2, 3958, 0, 0, 100]], [[2, 690, 0, 3268, 100]]
    out = cold_start_of(g1={W: cold, N: cold}, g2={W: cold, N: warm})
    assert (out["prefix"], out["sessions"], out["extra"]) == (0, 3, 0.0)
    # no session read anything: a prefix of 0 tokens, not null
    assert cold_start_of(g={W: cold, N: cold}) == {"nodes_over_whole": {"ratio": 0.0, "interval": [0.0, 0.0]},
                                                   "prefix": 0, "sessions": 2, "extra": 0.0}


def test_the_extra_of_a_prefix_over_the_threshold_is_at_the_base_prices():
    long = [[2, 690, 0, 120000, 100]]
    out = cold_start_of(g={W: long, N: long})
    assert (out["prefix"], out["sessions"]) == (120000, 2)
    assert out["extra"] == pytest.approx(1.15 * 120000)  # without the factor 5 of the tier


def test_the_prices_are_those_of_the_plans_model():
    by_arm, cost = hand_costs()
    out = review.cost_section(PAIRS, by_arm, cost, FABLE, hand_boot())
    assert out["cold_start"]["extra"] == pytest.approx((1.25 - 0.025) * 3314)
    assert out["difference"]["cents"] == pytest.approx(-2 * 8.00 / 1e6 * 100)
    assert review.prices(MODEL) == {"usd_per_million_units": 0.10, "input": 1, "write_5m": 1.25, "write_1h": 2,
                                    "read": 0.10, "output": 5, "tier": {"threshold": 100000, "factor": 5}}
    assert review.prices(SONNET) == {"usd_per_million_units": 2.00, "input": 1, "write_5m": 1.25, "write_1h": 2,
                                     "read": 0.05, "output": 5, "tier": None}


def test_a_whole_session_that_cost_nothing_has_no_ratio():
    pairs, docs = ["z1", "z2", "z3"], {"z1": "a", "z2": "b", "z3": "c"}
    by_arm = {arm: {q: record(q, arm, calls=[[1, 0, 0, 0, 0]]) for q in pairs} for arm in (W, N)}
    cost = {("z1", W): 0.0, ("z1", N): 10.0, ("z2", W): 10.0, ("z2", N): 20.0, ("z3", W): 0.0, ("z3", N): 0.0}
    out = review.cost_section(pairs, by_arm, cost, MODEL, hand_boot(pairs, docs))["dearer"]
    assert (out["pairs"], out["ties"], out["median_ratio"], out["left_out"]) == (2, 1, 2.0, 1)
    # without a pair in which nodes cost more there is no median
    cost.update({("z1", N): 0.0, ("z2", N): 5.0})
    out = review.cost_section(pairs, by_arm, cost, MODEL, hand_boot(pairs, docs))["dearer"]
    assert out == {"pairs": 0, "share": 0.0, "interval": [0.0, 0.0], "ties": 2, "median_ratio": None, "left_out": 0}


def test_a_whole_session_that_cost_less_than_a_unit_still_has_a_ratio():
    by_arm = sessions_of(g={W: [[1, 0, 0, 0, 0]], N: [[1, 0, 0, 0, 0]]})
    cost = {("g", W): 0.5, ("g", N): 1.0}
    out = review.cost_section(["g"], by_arm, cost, MODEL, stats.Bootstrap(1, ["a"], 5, 1))["dearer"]
    assert (out["median_ratio"], out["left_out"]) == (2.0, 0)


def test_costs_that_are_close_are_not_a_tie():
    by_arm, cost = hand_costs()
    for nodes, dearer in ((90.1, 3), (89.9, 2)):  # the whole session of p2 cost 90 units
        cost[("p2", N)] = nodes
        out = review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())["dearer"]
        assert (out["pairs"], out["ties"]) == (dearer, 0)


def test_the_mean_time_is_the_exact_sum_over_the_pairs():
    # on Python 3.9 a plain `sum` of these times gives 35.379563
    times = [57.494, 57.026, 6.223, 7.838, 50.623, 44.95, 41.175, 20.564, 37.539, 37.588, 36.129, 12.028, 27.548,
             25.431, 44.212, 59.705]
    assert analyse.rounded(review.means({W: times, N: times}))[W] == 35.379562


def test_seconds_need_every_session():
    by_arm, cost = hand_costs()
    by_arm[N]["p3"]["wall_s"] = None
    assert review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())["seconds"] is None
    del by_arm[N]["p3"]["wall_s"]
    assert review.cost_section(PAIRS, by_arm, cost, MODEL, hand_boot())["seconds"] is None


# ---------------------------------------------------------------- the answers, by hand

ANSWERS = ["a1", "a2", "a3", "a4", "a5", "a6", "a7", "a8"]
ANSWER_DOCS = dict(zip(ANSWERS, ["d1", "d1", "d2", "d3", "d4", "d2", "d5", "d6"]))
STRATA = dict(zip(ANSWERS, [0, 1, 2, 0, 1, 2, 0, 1]))


def hand_answers():
    """Eight pairs: the first reads of a1 and a7 held the evidence and those of a2 and a3 missed it; a4 got the
    whole file at once, a5 read nothing, a6 does not say whether it got the whole file and a8 has no judgement."""
    first = [(False, True), (False, False), (False, False), (True, True), None, (None, False), (False, True),
             (False, None)]
    back = [False, True, False, True, False, False, True, False]
    scores = [(0.5, 1.0), (0.4, 0.2), (1.0, 0.25), (0.25, 0.5), (0.5, 0.5), (0.75, None), (None, 0.6), (0.5, 0.9)]
    whole = {q: record(q, W, f1_final=s[0], first_read={"whole": True, "hit": True}, whole_by_end=True)
             for q, s in zip(ANSWERS, scores)}
    nodes = {q: record(q, N, f1_final=s[1], first_read=None if f is None else {"whole": f[0], "hit": f[1]},
                       whole_by_end=b) for q, s, f, b in zip(ANSWERS, scores, first, back)}
    nodes["a8"]["has_final"] = False  # an answer without a final line scores 0
    return {W: whole, N: nodes}


def test_the_answers_by_hand():
    by_arm = hand_answers()
    out = review.answers(ANSWERS, by_arm, ANSWER_DOCS, STRATA, 60, 5)

    def of(group, whole, nodes, diffs):
        ci = stats.Bootstrap(len(group), [ANSWER_DOCS[q] for q in group], 60, 5).mean_ci(diffs)
        return {"pairs": len(group), "mean_whole": whole, "mean_nodes": nodes, "difference": nodes - whole,
                "interval": list(ci[1:])}
    # nodes minus whole, times 100: 50, -20, -75, 25, 0, -75, 60 and -50
    close(out["all"], of(ANSWERS, 48.75, 38.125, [50.0, -20.0, -75.0, 25.0, 0.0, -75.0, 60.0, -50.0]))
    first = out["by_first_read"]
    close(first["held"], of(["a1", "a7"], 25.0, 80.0, [50.0, 60.0]))
    close(first["missed"], of(["a2", "a3"], 70.0, 22.5, [-20.0, -75.0]))
    close(first["missed_whole_by_end"], of(["a2"], 40.0, 20.0, [-20.0]))
    close(first["missed_not_whole_by_end"], of(["a3"], 100.0, 25.0, [-75.0]))
    assert first["no_judgement"] == 4  # a4, a5, a6 and a8
    assert list(out["by_stratum"]) == ["0", "1", "2"]
    close(out["by_stratum"]["0"], of(["a1", "a4", "a7"], 25.0, 70.0, [50.0, 25.0, 60.0]))
    close(out["by_stratum"]["1"], of(["a2", "a5", "a8"], 140 / 3, 70 / 3, [-20.0, 0.0, -50.0]))
    close(out["by_stratum"]["2"], of(["a3", "a6"], 87.5, 12.5, [-75.0, -75.0]))


def test_the_answers_are_those_of_analyse():
    by_arm = hand_answers()
    pred = {q: {"hit": True} for q in ANSWERS}
    out = review.answers(ANSWERS, by_arm, ANSWER_DOCS, STRATA, 60, 5)
    b4 = analyse.b4(ANSWERS, by_arm, pred, ANSWER_DOCS, STRATA, 60, 5)
    keys = ("pairs", "difference", "interval")
    assert {k: out["all"][k] for k in keys + ("mean_whole", "mean_nodes")} == {
        k: b4[k] for k in keys + ("mean_whole", "mean_nodes")}
    # both come from `analyse._difference`, so the values are also written out: the sum of the eight is -85
    boot = stats.Bootstrap(8, [ANSWER_DOCS[q] for q in ANSWERS], 60, 5)
    close({k: b4[k] for k in keys}, {"pairs": 8, "difference": -85 / 8, "interval": boot.mean_ci(
        [50.0, -20.0, -75.0, 25.0, 0.0, -75.0, 60.0, -50.0])[1:]})
    assert {s: {k: x[k] for k in keys} for s, x in out["by_stratum"].items()} == b4["by_stratum"]
    # held and missed are the hits and misses of B3
    b3 = analyse.b3([by_arm[N][q] for q in ANSWERS], ANSWER_DOCS, 60, 5)["whole_by_end"]
    first = out["by_first_read"]
    assert (first["held"]["pairs"], first["missed"]["pairs"], first["missed_whole_by_end"]["pairs"]) == (
        b3["hits"], b3["misses"], b3["miss_events"]) == (2, 2, 1)


def test_the_first_read_is_judged_by_hit_alone_and_the_rest_counted_apart():
    judged = {"a": (True, False), "b": (False, True), "c": (False, True), "d": (None, True)}  # hit and strict
    nodes = {q: record(q, N, f1_final=0.5, first_read={"whole": False, "hit": hit, "strict": strict})
             for q, (hit, strict) in judged.items()}
    by_arm = {W: {q: record(q, W, f1_final=0.5) for q in judged}, N: nodes}
    out = review.answers(list(judged), by_arm, {q: q for q in judged}, dict.fromkeys(judged, 0), 20, 1)
    first = out["by_first_read"]
    assert (first["held"]["pairs"], first["missed"]["pairs"], first["no_judgement"]) == (1, 2, 1)


def test_an_empty_set_of_pairs_has_null_numbers():
    by_arm = hand_answers()
    out = review.answers(["a1", "a7"], by_arm, ANSWER_DOCS, dict(STRATA, a1=None), 20, 1)
    empty = {"pairs": 0, "mean_whole": None, "mean_nodes": None, "difference": None, "interval": None}
    first = out["by_first_read"]
    assert first["missed"] == first["missed_whole_by_end"] == first["missed_not_whole_by_end"] == empty
    assert list(out["by_stratum"]) == ["0", "None"]  # a plan may have no size stratum


# ---------------------------------------------------------------- second searches, by hand

def hand_repeats():
    """The nodes sessions r1 to r14, each question's whole file of 1,000 tokens except r8 and r9. A second
    search and the whole file by the end: r1 (surplus 200), r2 (300), r12 (900), r8 and r11 (none); a second
    search without the whole file: r3; one read_file, then one read_more: r4 (60), r5 (100), r13 (120), r14
    (1,000) and r9 (none)."""
    rows = {"r1": ([READ, READ, MORE], [300, 400, 500], True), "r2": ([READ, MORE, READ], [300, 750, 250], True),
            "r3": ([READ, READ], [300, 9000], False), "r4": ([READ, MORE], [300, 760], True),
            "r5": ([READ, MORE], [310, 790], True), "r6": ([READ, MORE, MORE], [300, 760, 15], True),
            "r7": ([READ], [300], False), "r8": ([READ, READ, MORE], [300, 400, 500], True),
            "r9": ([READ, MORE], [300, 760], True), "r10": ([MORE, READ], [1000, 300], True),
            "r11": ([READ, READ, MORE], [300, None, 500], True), "r12": ([READ, READ, MORE], [300, 600, 1000], True),
            "r13": ([READ, MORE], [300, 820], True), "r14": ([READ, MORE], [300, 1700], True)}
    nodes = {q: record(q, N, tools=tools, tool_tokens=sent, whole_by_end=back)
             for q, (tools, sent, back) in rows.items()}
    whole = {q: record(q, W, tools=[READ, MORE], tool_tokens=[1000, 15], whole_by_end=True) for q in rows}
    whole["r8"].update(tools=[], tool_tokens=[])  # no tool result
    whole["r9"]["tool_tokens"] = [None, 1000]  # its first result has no count
    cost = {(q, arm): 1000.0 if arm == N else 7.0 for q in rows for arm in (W, N)}
    return list(rows), {W: whole, N: nodes}, cost


def test_second_searches_by_hand():
    pairs, by_arm, cost = hand_repeats()
    out = review.repeats(pairs, by_arm, cost, MODEL)
    assert out["second_search"] == {"sessions": 6, "whole_by_end": 5, "not_whole_by_end": 1}
    assert out["surplus"] == {"sessions": 5, "left_out": 2, "minimum": 200, "median": 300.0, "maximum": 900,
                              "total": 1400}
    # of four numbers the median is the mean of the middle two, 100 and 120
    assert out["comparison"] == {"sessions": 5, "left_out": 1, "minimum": 60, "median": 110.0, "maximum": 1000,
                                 "total": 1280}
    # 1.25 * (1,400 - 3 * 110) and 1.25 * 1,400, over the 14,000 units of the nodes sessions
    assert out["priced"] == {"units": 1337.5, "share": 1337.5 / 14000}
    assert out["priced_all"] == {"units": 1750.0, "share": 1750 / 14000}


def test_a_nodes_session_with_fewer_results_than_tools_has_no_surplus():
    whole = record("q", W, tool_tokens=[1000])
    for sent in ([], [300], [300, None]):
        assert review.surplus(record("q", N, tools=[READ, MORE], tool_tokens=sent), whole) is None, sent
    assert review.surplus(record("q", N, tools=[READ, MORE], tool_tokens=[300, 760]), whole) == 60
    pairs, by_arm, cost = hand_repeats()
    before = review.repeats(pairs, by_arm, cost, MODEL)
    by_arm[N]["r12"]["tool_tokens"] = [300, 600]  # three tools; it had the surplus 900
    by_arm[N]["r14"]["tool_tokens"] = []  # two tools; it had the surplus 1,000
    out = review.repeats(pairs, by_arm, cost, MODEL)
    assert out["second_search"] == before["second_search"]
    assert out["surplus"] == {"sessions": 5, "left_out": 3, "minimum": 200, "median": 250.0, "maximum": 300,
                              "total": 500}
    assert out["comparison"] == {"sessions": 5, "left_out": 2, "minimum": 60, "median": 100.0, "maximum": 120,
                                 "total": 280}
    assert out["priced"]["units"] == 1.25 * (500 - 2 * 100)


def test_only_a_shorter_list_of_results_is_missing_and_every_tool_counts():
    whole = record("q", W, tools=[READ], tool_tokens=[1000])
    assert review.surplus(record("q", N, tools=[READ, MORE], tool_tokens=[300, 760, 40]), whole) == 100
    for tools in ([READ, MORE, "another"], [READ, MORE, None]):
        assert review.surplus(record("q", N, tools=tools, tool_tokens=[300, 760]), whole) is None, tools


def test_only_the_first_result_of_the_whole_session_is_needed():
    nodes = record("q", N, tools=[READ, MORE], tool_tokens=[300, 760])
    assert review.surplus(nodes, record("q", W, tools=[READ, MORE], tool_tokens=[1000, None])) == 60
    assert review.surplus(nodes, record("q", W, tools=[READ, MORE], tool_tokens=[1000])) == 60
    for sent in ([], [None, 1000]):
        assert review.surplus(nodes, record("q", W, tools=[READ, MORE], tool_tokens=sent)) is None, sent


def test_nothing_is_priced_without_both_groups():
    pairs, by_arm, cost = hand_repeats()
    for left in (["r4", "r5", "r7"], ["r1", "r2", "r3"], ["r1", "r9"], ["r8", "r4"]):
        out = review.repeats(left, by_arm, cost, MODEL)
        assert (out["priced"], out["priced_all"]) == (None, None), left
    none = {"sessions": 0, "left_out": 0, "minimum": None, "median": None, "maximum": None, "total": 0}
    assert review.repeats(["r7"], by_arm, cost, MODEL)["surplus"] == none
    # nodes sessions that cost nothing: no share
    free = {key: 0.0 for key in cost}
    assert review.repeats(pairs, by_arm, free, MODEL)["priced"] == {"units": 1337.5, "share": None}


# ---------------------------------------------------------------- a longer context, by hand

G1 = {W: [[2, 690, 0, 3268, 100], [2, 1247, 0, 3958, 40]],
      N: [[2, 690, 0, 3268, 100], [2, 450, 0, 3958, 100], [2, 900, 0, 4408, 40]]}
# the second call of whole has a prompt of 99,960 tokens; the first of nodes writes 100 tokens for an hour
G2 = {W: [[2, 690, 0, 3268, 100], [2, 96000, 0, 3958, 40]],
      N: [[2, 690, 100, 3168, 100], [2, 600, 0, 3958, 40]]}


def sessions_of(**groups):
    return {arm: {q: record(q, arm, calls=g[arm]) for q, g in groups.items()} for arm in (W, N)}


def test_a_longer_context_by_hand():
    pairs, boot = ["g1", "g2"], stats.Bootstrap(2, ["a", "b"], 40, 3)
    by_arm = sessions_of(g1=G1, g2=G2)
    out = review.context_section(pairs, by_arm, MODEL, [0, 40, 41, 1000, 100000], boot)
    # the costs without more context: whole 3,847.85 and 122,289.10, nodes 4,919.40 and 3,229.10
    assert [float(units(g[arm])) for g in (G1, G2) for arm in (W, N)] == [3847.85, 4919.4, 122289.1, 3229.1]
    # 99,960 + 40 tokens are not over the threshold, 99,960 + 41 are; at 100,000 more tokens every session is
    assert [(x["context"], x["tier_sessions"], x["sessions"]) for x in out["repriced"]] == [
        (0, 0, 4), (40, 0, 4), (41, 1, 4), (1000, 1, 4), (100000, 4, 4)]
    for x in out["repriced"]:
        paid = {arm: [units(g[arm], x["context"]) for g in (G1, G2)] for arm in (W, N)}
        base = {arm: [units(g[arm], x["context"], tier=False) for g in (G1, G2)] for arm in (W, N)}
        assert x["nodes_over_whole"] == over([float(c) for c in paid[N]], [float(c) for c in paid[W]], boot)
        assert x["without_tier"] == pytest.approx(float(sum(base[N]) / sum(base[W]) - 1), abs=1e-15)
        assert (x["nodes_over_whole"]["ratio"] == pytest.approx(x["without_tier"], abs=1e-12)) is (
            x["context"] not in (41, 1000))  # the tier changes the ratio when some calls are in it and some not
    # five calls of nodes against four of whole: (126,136.95 - 8,148.50) / 0.1
    assert out["tie_without_tier"] == pytest.approx(1179884.5)


def test_the_tie_is_the_context_at_which_both_arms_cost_the_same():
    boot = stats.Bootstrap(1, ["a"], 5, 1)
    cheap = {W: G1[W], N: [[2, 690, 0, 3268, 100], [2, 150, 0, 3958, 20], [2, 200, 0, 4108, 40]]}
    by_arm = sessions_of(g=cheap)
    tie = review.context_section(["g"], by_arm, MODEL, [0], boot)["tie_without_tier"]
    assert tie == pytest.approx(float((units(cheap[W]) - units(cheap[N])) * 10)) and 0 < tie < 100000
    at = review.context_section(["g"], by_arm, MODEL, [math.floor(tie), math.ceil(tie)], boot)["repriced"]
    assert at[0]["without_tier"] <= 0 <= at[1]["without_tier"] and at[0]["without_tier"] < at[1]["without_tier"]
    # nodes that cost more from the start: (3,847.85 - 4,919.40) / 0.1
    assert review.context_section(["g"], sessions_of(g=G1), MODEL, [0], boot)["tie_without_tier"] == pytest.approx(
        -10715.5)
    # no tie when nodes make as many calls as whole, or fewer
    assert review.context_section(["g"], sessions_of(g=G2), MODEL, [0], boot)["tie_without_tier"] is None
    fewer = {W: G1[N], N: G1[W]}
    assert review.context_section(["g"], sessions_of(g=fewer), MODEL, [0], boot)["tie_without_tier"] is None


def test_the_tie_does_not_depend_on_the_contexts_asked_for():
    boot, by_arm = stats.Bootstrap(2, ["a", "b"], 5, 1), sessions_of(g1=G1, g2=G2)
    for contexts in ([0], [50000], [1000, 50000]):
        out = review.context_section(["g1", "g2"], by_arm, MODEL, contexts, boot)
        assert out["tie_without_tier"] == pytest.approx(1179884.5), contexts


def test_the_tie_takes_the_base_prices_of_a_recorded_call_over_the_threshold():
    boot = stats.Bootstrap(1, ["a"], 5, 1)
    big = {W: [[2, 690, 0, 3268, 100], [2, 97000, 0, 3958, 40]], N: G1[N]}  # a prompt of 100,960 tokens
    out = review.context_section(["g"], sessions_of(g=big), MODEL, [0], boot)
    assert out["repriced"][0]["tier_sessions"] == 1
    assert out["tie_without_tier"] == pytest.approx(
        float((units(big[W], tier=False) - units(big[N], tier=False)) * 10))
    assert out["repriced"][0]["without_tier"] > out["repriced"][0]["nodes_over_whole"]["ratio"]


def test_a_model_without_a_price_tier():
    boot = stats.Bootstrap(2, ["a", "b"], 20, 3)
    out = review.context_section(["g1", "g2"], sessions_of(g1=G1, g2=G2), SONNET, [0, 200000], boot)
    for x in out["repriced"]:
        assert x["tier_sessions"] == 0 and x["without_tier"] == pytest.approx(x["nodes_over_whole"]["ratio"], abs=1e-12)
    # a token read from the cache costs 0.05 units: whole reads 4 * 200,000 more of them, nodes 5 * 200,000
    whole, nodes = [sum(float(forecast.session_units(g[arm], SONNET)) for g in (G1, G2)) for arm in (W, N)]
    assert out["repriced"][1]["without_tier"] == pytest.approx((nodes + 50000) / (whole + 40000) - 1)


@pytest.mark.parametrize("call_", [[3, 0, 0, 99997, 1], [99997, 3, 0, 0, 1], [0, 0, 99998, 2, 1]])
def test_every_kind_of_prompt_token_counts_towards_the_tier(call_):
    # 100,000 tokens are at the threshold, one more is over it; an output token is not one of the prompt
    assert review.reprice([call_], 0, MODEL) == (units([call_]), units([call_]), False)
    assert review.reprice([call_], 1, MODEL) == (units([call_], 1), units([call_], 1, tier=False), True)
    assert units([call_], 1) == 5 * units([call_], 1, tier=False)


def test_a_session_is_in_the_tier_when_any_of_its_calls_is():
    big, small = [2, 97000, 0, 3958, 40], [2, 690, 0, 3268, 100]
    assert [review.reprice(calls, 0, MODEL)[2] for calls in ([big, small], [small, big], [small, small])] == [
        True, True, False]
    out = review.context_section(["g"], sessions_of(g={W: [big, small], N: [small]}), MODEL, [0],
                                 stats.Bootstrap(1, ["a"], 5, 1))
    assert out["repriced"][0]["tier_sessions"] == 1


def test_repriced_calls_without_more_context_cost_what_was_measured():
    by_arm = sessions_of(g1=G1, g2=G2)
    cost = {(q, arm): float(units(g[arm])) for q, g in (("g1", G1), ("g2", G2)) for arm in (W, N)}
    assert review.check_costs(["g1", "g2"], by_arm, cost, MODEL) == 4
    assert [review.reprice(G2[arm], 0, MODEL) for arm in (W, N)] == [(units(G2[arm]),) * 2 + (False,) for arm in (W, N)]
    # the smallest step a float can take is a difference
    cost[("g2", N)] = 3229.1000000000004
    with pytest.raises(review.ReviewError, match="question g2 arm nodes: its calls cost 3229.1 units at the prices of "
                                                 "claude-haiku-5-5, its record says 3229.1000000000004"):
        review.check_costs(["g1", "g2"], by_arm, cost, MODEL)


# ---------------------------------------------------------------- the order of the plan, by hand

SEVEN = ["o1", "o2", "o3", "o4", "o5", "o6", "o7"]
BACK = dict(zip(SEVEN, [True, False, True, True, False, False, True]))
OWN = dict(zip(SEVEN, [False, True, False, None, False, True, True]))  # the session's own first read
OFFLINE = dict(zip(SEVEN, [False, False, True, False, False, False, True]))  # the offline judgement


def small_plan(qids, kind="main", model=MODEL):
    sessions = [{"n": 2 * i + k, "qid": q, "doc_id": f"doc-{q}", "arm": arm, "stratum": 0, "file_tokens": 1000}
                for i, q in enumerate(qids) for k, arm in enumerate((W, N))]
    plan = {"protocol": "cc-1", "kind": kind, "seed": 1, "dataset": "qasper",
            "split": plans.SPLIT_OF_KIND[kind], "model": model, "thresholds": [0, 0], "sessions": sessions}
    plans.validate(plan)
    return plan


def hand_order(first=None, samples=(), parts=3, pred=True):
    nodes = {q: record(q, N, whole_by_end=BACK[q], first_read={"whole": False, "hit": OWN[q]}) for q in SEVEN}
    predictions = {q: {"hit": OFFLINE[q]} for q in SEVEN} if pred else None
    return review.order(SEVEN, nodes, small_plan(SEVEN), predictions, first, samples, parts, 0.25)


def part(pairs, k):
    return {"pairs": pairs, "whole_by_end": k, "share": k / pairs if pairs else None}


def test_the_parts_of_the_plan_by_hand():
    # 7 pairs in 3 parts: [0:2], [2:4] and [4:7]
    assert hand_order()["parts"] == [part(2, 1), part(2, 2), part(3, 1)]
    assert hand_order(parts=1)["parts"] == [part(7, 4)]
    assert hand_order(parts=7)["parts"] == [part(1, int(BACK[q])) for q in SEVEN]
    # more parts than pairs: k * 7 // 10 cuts at 0, 0, 1, 2, 2, 3, 4, 4, 5, 6 and 7, so three parts are empty
    assert [x["pairs"] for x in hand_order(parts=10)["parts"]] == [0, 1, 1, 0, 1, 1, 0, 1, 1, 1]
    assert hand_order(parts=10)["parts"][0] == part(0, 0)


def test_a_session_that_does_not_say_whether_it_had_the_file_is_not_counted():
    nodes = {q: record(q, N, whole_by_end=back) for q, back in (("a", True), ("b", None), ("c", False), ("d", None))}
    assert review.ended(list("abcd"), nodes) == part(4, 1)


def test_the_first_pairs_against_the_others_by_hand():
    out = hand_order(first=3)["first"]
    # o4 has no judgement of its own first read, so it is not a miss
    assert out["first_pairs"] == dict(part(3, 2), first_read_missed=2, offline_misses=2)
    assert out["other_pairs"] == dict(part(4, 2), first_read_missed=1, offline_misses=3)
    # over all pairs: both offline hits and 2 of the 5 offline misses had the whole file by the end
    assert out["rates"] == {"offline_hit": part(2, 2), "offline_miss": part(5, 2)}
    assert out["expected"] == float(1 + 2 * Fraction(2, 5))  # one hit and two misses come first
    everything = hand_order(first=7)["first"]
    assert everything["other_pairs"] == dict(part(0, 0), first_read_missed=0, offline_misses=0)
    assert everything["expected"] == 4.0  # the rates of all pairs give back their own count
    assert hand_order()["first"] is None


def test_the_first_questions_are_those_of_the_plan_not_the_first_complete_pairs():
    nodes = {q: record(q, N, whole_by_end=BACK[q], first_read={"whole": False, "hit": OWN[q]}) for q in SEVEN}
    pred = {q: {"hit": OFFLINE[q]} for q in SEVEN}
    pairs = [q for q in SEVEN if q not in ("o2", "o6")]  # two pairs are not complete

    def first(n):
        return review.order(pairs, nodes, small_plan(SEVEN), pred, n, [], 1, 0.25)["first"]
    out = first(3)  # o1, o2 and o3
    assert out["first_pairs"] == dict(part(2, 2), first_read_missed=2, offline_misses=1)
    assert out["other_pairs"] == dict(part(3, 2), first_read_missed=1, offline_misses=2)
    assert out["rates"] == {"offline_hit": part(2, 2), "offline_miss": part(3, 2)}
    assert out["expected"] == float(1 + Fraction(2, 3))  # o3 is a hit and o1 a miss
    assert (first(7)["first_pairs"]["pairs"], first(7)["other_pairs"]) == (
        5, dict(part(0, 0), first_read_missed=0, offline_misses=0))


def test_the_order_without_predictions():
    out = hand_order(first=3, pred=False)
    assert out["first"] == {"first_pairs": dict(part(3, 2), first_read_missed=2, offline_misses=None),
                            "other_pairs": dict(part(4, 2), first_read_missed=1, offline_misses=None),
                            "rates": None, "expected": None}
    assert out["calls_priced"] == {"main": None, "measured": 4 / 7, "recorded": 0.25}  # only `main` needs them
    assert out["parts"] == hand_order()["parts"]


def test_a_rate_over_no_session_adds_nothing_to_the_expected_number():
    nodes = {q: record(q, N, whole_by_end=BACK[q]) for q in SEVEN}
    out = review.first_section(SEVEN, nodes, {q: {"hit": True} for q in SEVEN}, SEVEN[:2])
    assert out["rates"] == {"offline_hit": part(7, 4), "offline_miss": part(0, 0)}
    assert out["expected"] == float(2 * Fraction(4, 7))


def test_the_extra_calls_that_the_formulas_price_by_hand():
    # one call after each of the 5 offline misses; one for each of the 4 whole files by the end
    assert hand_order()["calls_priced"] == {"main": 5 / 7, "measured": 4 / 7, "recorded": 0.25}


def test_the_samples_of_a_plan_by_hand():
    same = small_plan(["o1", "o2", "o3"], "secondary", SONNET)
    turned = small_plan(["o1", "o3", "o2"], "secondary")
    later = small_plan(["o2", "o3"], "secondary")
    longer = small_plan(SEVEN + ["o8"], "secondary")
    out = hand_order(samples=[same, turned, later, longer])["samples"]
    assert out == [{"plan_sha256": plans.plan_hash(same), "kind": "secondary", "model": SONNET, "questions": 3,
                    "same_questions": True},
                   {"plan_sha256": plans.plan_hash(turned), "kind": "secondary", "model": MODEL, "questions": 3,
                    "same_questions": False},
                   {"plan_sha256": plans.plan_hash(later), "kind": "secondary", "model": MODEL, "questions": 2,
                    "same_questions": False},
                   {"plan_sha256": plans.plan_hash(longer), "kind": "secondary", "model": MODEL, "questions": 8,
                    "same_questions": False}]
    assert hand_order()["samples"] is None


def test_the_number_of_first_questions():
    two_, three = small_plan(["o1", "o2"], "secondary"), small_plan(["o1", "o2", "o3"], "secondary")
    assert [review.first_count(*args) for args in ((None, []), (5, []), (None, [three, three]), (3, [three]))] == [
        None, 5, 3, 3]
    with pytest.raises(review.ReviewError, match="the plans of --samples have 2, 3 questions; they must all have the "
                                                 "same number"):
        review.first_count(None, [three, two_, three])
    with pytest.raises(review.ReviewError, match="--first is 2, but the plans of --samples have 3 questions; the two "
                                                 "must agree"):
        review.first_count(2, [three])


def test_the_numbers_of_questions_are_named_in_rising_order():
    # as an order of numbers: a set of the two gives 16 first, and so does an order of texts
    nine, sixteen = [small_plan([f"q{i}" for i in range(n)], "secondary") for n in (9, 16)]
    with pytest.raises(review.ReviewError, match="the plans of --samples have 9, 16 questions"):
        review.first_count(None, [sixteen, nine])


# ---------------------------------------------------------------- a synthetic study

TABLE = {"test": {
    "q1": {"doc_id": "d1", "file_tokens": 1200, "nodes_tokens": 300, "hit": True, "strict": True},
    "q2": {"doc_id": "d2", "file_tokens": 3000, "nodes_tokens": 500, "hit": False, "strict": False},
    "q3": {"doc_id": "d3", "file_tokens": 4000, "nodes_tokens": 400, "hit": True, "strict": True},
    "q4": {"doc_id": "d1", "file_tokens": 800, "nodes_tokens": 200, "hit": False, "strict": False},
    "q5": {"doc_id": "d4", "file_tokens": 10000, "nodes_tokens": 300, "hit": True, "strict": True},
    "q6": {"doc_id": "d5", "file_tokens": 2600, "nodes_tokens": 450, "hit": False, "strict": False}}}
ORDER = ["q3", "q1", "q5", "q2", "q4", "q6"]  # the plan's order, not the sorted one
STRATUM = {"q1": 0, "q2": 1, "q3": 2, "q4": 0, "q5": 2, "q6": 1}
# the tools of the nodes session with the tokens of their results, the tokens of the whole file as the whole
# session got it, whether the nodes session's first read held the evidence, whether that session had the whole
# file by the end, the scores (whole, nodes) and the seconds (whole, nodes)
SESSIONS = {"q1": ([READ], [320], 1220, True, False, (0.5, 1.0), (3.0, 4.0)),
            "q2": ([READ, MORE], [520, 2700], 3020, False, True, (0.4, 0.2), (3.5, 5.0)),
            "q3": ([READ, READ, MORE], [420, 500, 3700], 4020, False, True, (1.0, 0.5), (4.0, 7.0)),
            "q4": ([READ, READ], [220, 260], 820, False, False, (0.25, 0.0), (2.5, 5.5)),
            "q5": ([READ], [320], 10020, True, False, (0.0, 0.75), (6.0, 4.5)),
            "q6": ([READ, MORE], [470, 2450], 2620, True, True, (0.6, 0.6), (3.0, 5.0))}


def calls_of(sent):
    """The calls of a session whose tools returned `sent` tokens: the first reads the cached prompt of 3,268
    tokens, and each later one writes the answer before it (100 tokens) and a tool result."""
    calls, cached = [[2, 690, 0, 3268, 100]], 3268 + 690
    for i, tokens in enumerate(sent, 1):
        calls.append([2, 100 + tokens, 0, cached, 40 if i == len(sent) else 100])
        cached += 100 + tokens
    return calls


PAID = {q: (float(units(calls_of([s[2]]))), float(units(calls_of(s[1])))) for q, s in SESSIONS.items()}


def study_plan(order=ORDER, kind="main", model=MODEL):
    plan = small_plan(order, kind, model)
    for s in plan["sessions"]:
        s.update(doc_id=TABLE["test"][s["qid"]]["doc_id"], stratum=STRATUM[s["qid"]],
                 file_tokens=TABLE["test"][s["qid"]]["file_tokens"])
    plans.validate(plan)
    return plan


def rows(manifest_sha=None):
    out = []
    for q in ORDER:
        tools, sent, file, held, back, scores, seconds = SESSIONS[q]
        out.append(record(q, W, calls=calls_of([file]), tools=[READ], tool_tokens=[file], units=PAID[q][0],
                          first_read={"whole": True, "hit": True}, f1_final=scores[0], whole_by_end=True,
                          wall_s=seconds[0], manifest_sha256=manifest_sha))
        out.append(record(q, N, calls=calls_of(sent), tools=tools, tool_tokens=sent, units=PAID[q][1],
                          first_read={"whole": False, "hit": held}, f1_final=scores[1], whole_by_end=back,
                          wall_s=seconds[1], manifest_sha256=manifest_sha))
    return out


def make_study(tmp_path, capsys):
    """The files of the study: the plan, the predictions of `cc predict`, the export, and two sample plans of
    other models with the plan's first two questions."""
    plan_path, pred = tmp_path / "main.plan", tmp_path / "pred"
    plan_path.write_text(plans.dumps(study_plan()), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl", TABLE)
    params = params_file(tmp_path / "params.json")
    assert cli.main(["predict", "--plan", str(plan_path), "--offline", str(offline), "--params", str(params),
                     "--out", str(pred)]) == 0
    capsys.readouterr()
    samples = []
    for name, model in (("sonnet", SONNET), ("fable", FABLE)):
        samples.append(tmp_path / f"{name}.plan")
        samples[-1].write_text(plans.dumps(study_plan(ORDER[:2], "secondary", model)), encoding="utf-8")
    export = write_export(tmp_path / "main.jsonl", rows(sha(pred / "manifest.json")))
    return {"plan": plan_path, "pred": pred, "export": export, "samples": samples}


def argv(s, out, *extra):
    pred = [] if s["pred"] is None else ["--predictions", s["pred"]]
    return ["review", "--export", s["export"], "--plan", s["plan"], *pred, "--out", out, "--resamples", 40, *extra]


def inputs(s):
    """The first three arguments of `review.review`, read as the command reads them."""
    plan = plans.load(s["plan"])
    pred = None if s["pred"] is None else forecast.verify_predictions(plan, s["pred"], own_variant=True)[1]
    return forecast.read_exports([s["export"]])[0], plan, pred


def refused(capsys, s, out, *extra):
    """Run the command, which must refuse with one line on stderr and write nothing; returns that line."""
    code, printed, err = call(capsys, *argv(s, out, *extra))
    assert (code, printed, err.count("\n")) == (2, "", 1), err
    assert not Path(out).exists()
    return err


def written(out):
    return json.loads((out / review.REVIEW_JSON).read_text(encoding="ascii"))


OPENING = ("Everything in this file was chosen after the sessions ran and their results were known. A review of the "
           "draft write-up first computed numbers of this kind on 25 December 2026; the command that writes this file "
           "was added on 26 December 2026. Nothing in it has a bar, and it carries no verdict.")


def test_the_command_end_to_end(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    out = tmp_path / "review"
    code, printed, err = call(capsys, *argv(s, out, "--context", "50000", "0", "--samples", *s["samples"], "--parts",
                                            3, "--seed", 3))
    assert (code, err) == (0, ""), err
    # the summed costs are 41,634.60 units for whole and 34,763.60 for nodes
    lines = printed.splitlines()
    assert lines[:2] == [
        f"{out / 'review.json'}: sha256 {sha(out / 'review.json')}; {out / 'review.md'}: sha256 "
        f"{sha(out / 'review.md')}",
        "complete pairs 6 of 6; mean measured cost per pair: whole 6939.10, nodes 5793.93; nodes cost more in 4"]
    text = (out / "review.json").read_text(encoding="ascii")
    data = json.loads(text)
    low, high = data["answers"]["all"]["interval"]
    assert lines[2:] == [f"answers, nodes - whole 5.00 (interval {low:.2f} to {high:.2f}) over 6 pairs"]
    assert text == json.dumps(data, indent=1, sort_keys=True) + "\n"
    samples = [plans.load(p) for p in s["samples"]]
    result = review.review(*inputs(s), [0, 50000], None, samples, 3, 40, 3)
    result.update(export_sha256=[sha(s["export"])], manifest_sha256=sha(s["pred"] / "manifest.json"))
    assert data == json.loads(json.dumps(analyse.rounded(result)))
    identity = {"kind": "main", "model": MODEL, "profile": "haiku-5.5", "dataset": "qasper", "split": "test",
                "instructions": "neutral", "plan_sha256": plans.plan_hash(plans.load(s["plan"])), "resamples": 40,
                "seed": 3, "contexts": [0, 50000], "first": 2, "parts": 3, "export_sha256": [sha(s["export"])],
                "manifest_sha256": sha(s["pred"] / "manifest.json"), "prices": review.prices(MODEL),
                "checks": {"repriced_sessions": 12}, "pairs": {"planned": 6, "complete": 6, "documents": 5}}
    assert {k: data[k] for k in identity} == identity
    assert set(data) == set(identity) | {"cost", "answers", "repeats", "context", "order"}
    cost = data["cost"]
    assert (cost["mean_whole"], cost["mean_nodes"]) == (6939.1, 5793.933333)
    assert (cost["difference"]["units"], cost["nodes_over_whole"]["ratio"]) == (1145.166667, -0.165031)
    # nodes cost more in q2, q3, q4 and q6: 1.215669, 1.397844, 1.183129 and 1.255717 times as much
    assert (cost["dearer"]["pairs"], cost["dearer"]["share"], cost["dearer"]["ties"]) == (4, 0.666667, 0)
    assert cost["dearer"]["median_ratio"] == round((1.2156690957 + 1.2557170731) / 2, 6)
    assert cost["calls"] == {W: 2.0, N: 2.833333, "difference": 0.833333}
    assert cost["seconds"] == {W: 3.666667, N: 5.166667, "difference": 1.5}
    assert (cost["cold_start"]["prefix"], cost["cold_start"]["sessions"]) == (3268, 12)
    repeated = data["repeats"]
    assert repeated["second_search"] == {"sessions": 2, "whole_by_end": 1, "not_whole_by_end": 1}  # q3 and q4
    assert (repeated["surplus"]["total"], repeated["comparison"]["median"]) == (600, 250.0)  # q3; q2 and q6
    assert repeated["priced"] == {"units": 437.5, "share": round(437.5 / 34763.6, 6)}
    first = data["order"]["first"]
    assert first["first_pairs"] == {"pairs": 2, "whole_by_end": 1, "share": 0.5, "first_read_missed": 1,
                                    "offline_misses": 0}
    assert first["other_pairs"] == {"pairs": 4, "whole_by_end": 2, "share": 0.5, "first_read_missed": 2,
                                    "offline_misses": 3}
    assert first["expected"] == 0.666667  # the first two are offline hits, and one of the three hits read on
    assert data["order"]["calls_priced"] == {"main": 0.5, "measured": 0.5, "recorded": 0.833333}
    assert [(x["model"], x["questions"], x["same_questions"]) for x in data["order"]["samples"]] == [
        (SONNET, 2, True), (FABLE, 2, True)]
    md = (out / "review.md").read_text(encoding="ascii")
    assert md.startswith(f"# Review of the main plan {data['plan_sha256']}\n")
    assert OPENING in md.split("\n\n")[2]  # the paragraph after the title and the line about the run
    assert [line for line in md.splitlines() if line.startswith("#")][1:] == [
        "## Pairs", "## Cost", "## Answers", "## Second searches", "## A longer context", "## The order of the plan"]
    for word in ("saves", "saving", "\u2013", "\u2014"):
        assert word not in md


def test_a_second_run_writes_the_same_bytes(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    for name in ("one", "two"):
        code, printed, err = call(capsys, *argv(s, tmp_path / name, "--first", 2))
        assert (code, err) == (0, ""), err
    for name in (review.REVIEW_JSON, review.REVIEW_MD):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()


def test_the_bytes_do_not_depend_on_the_hash_seed(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    for seed in (1, 2):
        args = [str(x) for x in argv(s, tmp_path / f"hash{seed}", "--samples", *s["samples"])]
        subprocess.run([sys.executable, "-B", "-m", "excerptbench", "cc", *args],
                       env=dict(os.environ, PYTHONHASHSEED=str(seed)), cwd=BENCH, capture_output=True, text=True,
                       check=True)
    for name in (review.REVIEW_JSON, review.REVIEW_MD):
        assert (tmp_path / "hash1" / name).read_bytes() == (tmp_path / "hash2" / name).read_bytes()


def paths(x, at=()):
    """The path of every key at any depth; the entries of a list have the path of the list, and every size stratum
    has the name that the layout of the docstring gives it."""
    if isinstance(x, list):
        return set().union(*(paths(v, at) for v in x)) if x else set()
    if not isinstance(x, dict):
        return set()
    out = set()
    for key, value in x.items():
        here = (*at, "the stratum" if at[-1:] == ("by_stratum",) else key)
        out |= {here} | paths(value, here)
    return out


def layout_paths():
    """The path of every key that the layout at the end of the docstring names, its abbreviations written out."""
    words, listing = review.__doc__.split("The layout of `review.json`")[1].split("\n\n", 1)
    for name, keys in re.findall(r"([A-Z]+)\s+(?:stands\s+)?for\s+(\{[^}]*\})", words):
        listing = listing.replace(name, " ".join(keys.split()))
    listing = re.sub(r"\}\s+and\s+\{", ", ", listing)  # ENDED and {...}
    listing = listing.replace("the same", re.search(r"first_pairs: (\{[^}]*\})", listing).group(1))
    listing = re.sub(r"null\s+or\s+|, \.\.\.|one for each of `contexts`,", "", listing)
    out = set()
    for entry in re.findall(r"^    \S.*(?:\n     .*)*", listing, re.M):
        if "{" not in entry:  # names and what they are, some lines with two of them
            out |= {(name,) for half in entry.split("; ") for name in half.split(":")[0].strip().split(", ")}
            continue
        at, here = (), ()
        for token in re.findall(r"[{}]|the stratum|\w+", entry):
            if token == "{":
                at = here
            elif token == "}":
                at = at[:-1]
            else:
                here = (*at, token)
                out.add(here)
    return out


def full_record(tmp_path, capsys):
    """A record in which nothing is null that the layout gives keys to."""
    s = make_study(tmp_path, capsys)
    assert call(capsys, *argv(s, tmp_path / "out", "--samples", *s["samples"]))[0] == 0
    return written(tmp_path / "out")


def test_the_layout_of_the_docstring_is_that_of_the_record(tmp_path, capsys):
    # the same keys at the same places, none missing and none too many
    assert layout_paths() == paths(full_record(tmp_path, capsys))


def test_the_readme_names_every_key_of_the_record_and_no_other(tmp_path, capsys):
    places = paths(full_record(tmp_path, capsys))
    keys = {p[-1] for p in places} - {"the stratum"}
    assert {"tie_without_tier", "median_ratio", "threshold", "same_questions", "export_sha256", "ratio"} <= keys
    readme = (BENCH / "README.md").read_text(encoding="utf-8")
    passage = readme.split("\n**Review.** ")[1].split("\n### ")[0]
    assert [k for k in sorted(keys) if not re.search(rf"[`.]{k}`", passage)] == []
    # a name in the passage is a key, or the end of the path of one, or one of these
    others = {"analyse", "picks", "review", "hit", "read_file", "tools", "tool_tokens", "wall_s", "review.json",
              "review.md", "picks.json", "picks.md", "stats.Bootstrap", "Bootstrap.mean_ci"}
    ends = {".".join(p[i:]) for p in places for i in range(len(p))}
    named = {x for x in re.findall(r"`([^`]+)`", passage) if re.fullmatch(r"\w+(?:\.\w+)*", x)}
    assert named - ends - others == set()


def test_intervals_resample_the_documents_in_the_plans_order(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    out = review.review(*inputs(s), [0, 60000], None, [], 2, 60, 11)

    def score(q):
        return (SESSIONS[q][5][1] - SESSIONS[q][5][0]) * 100

    def boot(pairs):
        return stats.Bootstrap(len(pairs), [TABLE["test"][q]["doc_id"] for q in pairs], 60, 11)

    def intervals(order):
        """Every interval of the record, from resampling plans over the documents of the pairs in `order`."""
        whole, nodes = [PAID[q][0] for q in order], [PAID[q][1] for q in order]
        found = [over(nodes, whole, boot(order))["interval"],
                 list(boot(order).mean_ci([float(n > w) for n, w in zip(nodes, whole)])[1:]),
                 over([c + 3758.2 for c in nodes], [c + 3758.2 for c in whole], boot(order))["interval"]]
        for extra in (0, 60000):
            again = [[float(units(calls_of(sent), extra)) for q in order
                      for sent in ([SESSIONS[q][2]] if arm == W else SESSIONS[q][1],)] for arm in (N, W)]
            found.append(over(*again, boot(order))["interval"])
        for keep in (lambda q: True, lambda q: STRATUM[q] == 0, lambda q: STRATUM[q] == 1, lambda q: STRATUM[q] == 2,
                     lambda q: SESSIONS[q][3], lambda q: not SESSIONS[q][3],
                     lambda q: not SESSIONS[q][3] and SESSIONS[q][4],
                     lambda q: not SESSIONS[q][3] and not SESSIONS[q][4]):
            group = [q for q in order if keep(q)]
            found.append(list(boot(group).mean_ci([score(q) for q in group])[1:]))
        return found
    a = out["answers"]
    got = [out["cost"]["nodes_over_whole"]["interval"], out["cost"]["dearer"]["interval"],
           out["cost"]["cold_start"]["nodes_over_whole"]["interval"]]
    got += [x["nodes_over_whole"]["interval"] for x in out["context"]["repriced"]]
    got += [a["all"]["interval"]] + [a["by_stratum"][k]["interval"] for k in "012"]
    got += [a["by_first_read"][k]["interval"] for k in ("held", "missed", "missed_whole_by_end",
                                                        "missed_not_whole_by_end")]
    close(got, intervals(ORDER))
    assert intervals(ORDER) != intervals(sorted(ORDER))


def test_the_numbers_shared_with_analyse_and_picks_are_the_same(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    records, plan, pred = inputs(s)
    out = review.review(records, plan, pred, [0], 2, [], 10, 40, 3)
    measures = analyse.analyse(records, plan, pred, 40, 3)
    b4, description = measures["B4"], measures["description"]
    keys = ("pairs", "difference", "interval")

    def only(x):
        return {k: x[k] for k in keys}
    assert only(out["answers"]["all"]) == only(b4)
    # both come from `analyse._difference`, so the values are also written out, in the plan's order of questions
    boot = stats.Bootstrap(6, [TABLE["test"][q]["doc_id"] for q in ORDER], 40, 3)
    close(only(b4), {"pairs": 6, "difference": 5.0, "interval": boot.mean_ci(
        [-50.0, 50.0, 75.0, -20.0, -25.0, 0.0])[1:]})
    assert (out["answers"]["all"]["mean_whole"], out["answers"]["all"]["mean_nodes"]) == (
        b4["mean_whole"], b4["mean_nodes"])
    assert {k: only(x) for k, x in out["answers"]["by_stratum"].items()} == b4["by_stratum"]
    first = out["answers"]["by_first_read"]
    assert only(first["held"]) == b4["by_live_first_hit"]["live_hit"]
    assert only(first["missed"]) == b4["by_live_first_hit"]["live_miss"]
    # held: q1, q5 and q6; missed: q3, q2 and q4
    close([first[k]["difference"] for k in ("held", "missed")], [125 / 3, -95 / 3])
    mean = description["mean_cost"]
    assert (out["cost"]["mean_whole"], out["cost"]["mean_nodes"]) == (mean[W]["all"], mean[N]["all"])
    pairs, by_arm, cost = picks.complete_pairs(records, plan)
    rates = picks.endings(pairs, by_arm[N], pred, cost)["rates"]
    for name, x in out["order"]["first"]["rates"].items():
        assert (x["pairs"], x["whole_by_end"], x["share"]) == tuple(
            rates[name][k] for k in ("sessions", "whole_by_end", "rate"))


def test_the_repriced_calls_at_0_are_the_measured_costs(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    out = review.review(*inputs(s), [0], None, [], 10, 40, 3)
    assert out["context"]["repriced"][0]["nodes_over_whole"] == out["cost"]["nodes_over_whole"]
    # (41,634.60 - 34,763.60) / (0.1 * (17 - 12))
    assert out["context"]["tie_without_tier"] == pytest.approx(13742.0)


# ---------------------------------------------------------------- pairs that are not complete, other records

def without_q1(tmp_path, capsys):
    """The study with the whole session of q1, the second question of the plan, ended by an error: 5 of the 6
    pairs are complete, in the order q3, q5, q2, q4, q6."""
    s = make_study(tmp_path, capsys)
    records = [dict(r, status="error") if (r["qid"], r["arm"]) == ("q1", W) else r
               for r in rows(sha(s["pred"] / "manifest.json"))]
    return dict(s, export=write_export(tmp_path / "five.jsonl", records))


def test_an_incomplete_pair_is_in_no_count_and_no_denominator(tmp_path, capsys):
    s = without_q1(tmp_path, capsys)
    code, printed, err = call(capsys, *argv(s, tmp_path / "out", "--samples", *s["samples"], "--parts", 2))
    assert (code, err) == (0, ""), err
    assert printed.splitlines()[1].startswith("complete pairs 5 of 6; ")
    data = written(tmp_path / "out")
    assert data["pairs"] == {"planned": 6, "complete": 5, "documents": 5}
    order = data["order"]
    # q2, q4 and q6 are offline misses; q3, q2 and q6 had the whole file by the end; 15 calls of nodes, 10 of whole
    assert order["calls_priced"] == {"main": 0.6, "measured": 0.6, "recorded": 1.0}
    # 5 pairs in 2 parts: q3 and q5, then q2, q4 and q6
    assert [(x["pairs"], x["whole_by_end"]) for x in order["parts"]] == [(2, 1), (3, 2)]
    # the first two questions of the plan are q3 and q1, those of the samples: only q3 is a complete pair
    assert data["first"] == 2 and [x["same_questions"] for x in order["samples"]] == [True, True]
    assert order["first"]["first_pairs"] == dict(part(1, 1), first_read_missed=1, offline_misses=0)
    assert order["first"]["other_pairs"] == dict(part(4, 2), first_read_missed=2, offline_misses=3)
    assert order["first"]["expected"] == 0.5  # q3 is an offline hit, and one of the hits q3 and q5 read on
    md = (tmp_path / "out" / review.REVIEW_MD).read_text(encoding="ascii")
    assert table(md, "| planned pairs |") == [["6", "5", "5"]]
    assert [x[:2] for x in table(md, "| pairs | number | whole file by the end |")] == [
        ["the first 2 questions", "1"], ["the others", "4"]]
    assert "At these two shares 0.50 of the 1 among the first 2 questions would have had it." in md


def test_the_expected_number_is_0_when_no_first_question_has_a_complete_pair(tmp_path, capsys):
    nodes = {q: record(q, N, whole_by_end=BACK[q]) for q in SEVEN}
    out = review.first_section(SEVEN[2:], nodes, {q: {"hit": OFFLINE[q]} for q in SEVEN}, SEVEN[:2])
    assert out["first_pairs"] == dict(part(0, 0), first_read_missed=0, offline_misses=0)
    assert out["expected"] == 0.0 and isinstance(out["expected"], float)
    records, plan, pred = inputs(make_study(tmp_path, capsys))
    for q in ORDER[:2]:
        records[(q, W)]["status"] = "error"
    data, md = report_of(review.review(records, plan, pred, [0], 2, [], 1, 20, 1))
    first = data["order"]["first"]
    assert (first["first_pairs"]["pairs"], first["expected"]) == (0, 0.0)
    assert "0.00 of the 0 among the first 2 questions would have had it." in md


def test_the_first_questions_can_be_all_of_the_plan_and_no_more(tmp_path, capsys):
    s = without_q1(tmp_path, capsys)
    assert "the first 7 questions of the plan are asked for (--first, --samples), but it has only 6" in refused(
        capsys, s, tmp_path / "seven", "--first", 7)
    longer = tmp_path / "longer.plan"
    longer.write_text(plans.dumps(small_plan(ORDER + ["q7"], "secondary")), encoding="utf-8")
    assert "the first 7 questions of the plan are asked for" in refused(capsys, s, tmp_path / "seven", "--samples",
                                                                        longer)
    for n, name in ((5, "five"), (6, "six")):
        assert call(capsys, *argv(s, tmp_path / name, "--first", n))[0] == 0
    first = written(tmp_path / "six")["order"]["first"]
    assert (first["first_pairs"]["pairs"], first["other_pairs"]) == (
        5, dict(part(0, 0), first_read_missed=0, offline_misses=0))
    first = written(tmp_path / "five")["order"]["first"]  # all but q6
    assert (first["first_pairs"]["pairs"], first["other_pairs"]["pairs"]) == (4, 1)


def test_a_missing_record_and_a_foreign_one_change_no_count_of_the_plan(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    records = rows(sha(s["pred"] / "manifest.json"))
    kept = [r for r in records if (r["qid"], r["arm"]) != ("q1", W)]
    foreign = [dict(r, qid=f"other-{i}", manifest_sha256=None) for i in range(4) for r in records[:2]]
    s = dict(s, export=write_export(tmp_path / "mixed.jsonl", foreign + kept))
    assert call(capsys, *argv(s, tmp_path / "out"))[0] == 0
    data = written(tmp_path / "out")
    assert data["pairs"] == {"planned": 6, "complete": 5, "documents": 5}
    assert data["checks"] == {"repriced_sessions": 10}


def test_an_older_record_says_with_fallback_that_it_had_the_whole_file(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    old = [{k: v for k, v in dict(r, fallback=r["whole_by_end"]).items() if k != "whole_by_end"}
           for r in rows(sha(s["pred"] / "manifest.json"))]
    other = dict(s, export=write_export(tmp_path / "old.jsonl", old))
    assert review.review(*inputs(other), [0], 2, [], 3, 20, 1) == review.review(*inputs(s), [0], 2, [], 3, 20, 1)


def test_review_sorts_and_checks_its_contexts(tmp_path, capsys):
    given = inputs(make_study(tmp_path, capsys))
    out = review.review(*given, [50000, 0], None, [], 10, 20, 1)
    assert out["contexts"] == [0, 50000] == [x["context"] for x in out["context"]["repriced"]]
    with pytest.raises(picks.PicksError, match="gives 0 twice"):
        review.review(*given, [0, 0], None, [], 10, 20, 1)


# ---------------------------------------------------------------- without predictions

def without_predictions(tmp_path):
    """The same sessions as a calibration run: a plan of the split train, records that name no manifest."""
    plan = tmp_path / "calibration.plan"
    plan.write_text(plans.dumps(study_plan(kind="calibration")), encoding="utf-8")
    return {"plan": plan, "pred": None, "export": write_export(tmp_path / "calibration.jsonl", rows())}


def test_a_run_without_predictions_leaves_out_the_offline_judgement(tmp_path, capsys):
    s, plain = make_study(tmp_path, capsys), without_predictions(tmp_path)
    for name, given in (("with", s), ("without", plain)):
        code, printed, err = call(capsys, *argv(given, tmp_path / name, "--first", 2))
        assert (code, err) == (0, ""), err
    full, data = written(tmp_path / "with"), written(tmp_path / "without")
    assert (data["kind"], data["split"], data["manifest_sha256"]) == ("calibration", "train", None)
    for key in ("cost", "answers", "repeats", "context", "pairs", "checks", "prices"):
        assert data[key] == full[key], key
    first, known = data["order"]["first"], full["order"]["first"]
    assert first == {"first_pairs": dict(known["first_pairs"], offline_misses=None),
                     "other_pairs": dict(known["other_pairs"], offline_misses=None), "rates": None, "expected": None}
    assert data["order"] == dict(full["order"], first=first, calls_priced={"main": None, "measured": 0.5,
                                                                           "recorded": 0.833333})
    md = (tmp_path / "without" / review.REVIEW_MD).read_text(encoding="ascii")
    assert "offline" not in md and "cost formulas" not in md
    assert "offline" in (tmp_path / "with" / review.REVIEW_MD).read_text(encoding="ascii")
    assert table(md, "| more calls of nodes, per question |") == [
        ["charged at the measured rates, one for each whole file by the end", "+0.5000"], ["recorded", "+0.8333"]]
    assert table(md, "| pairs | number | whole file by the end |") == [
        ["the first 2 questions", "2", "1", "50.00%", "1"], ["the others", "4", "2", "50.00%", "2"]]


@pytest.mark.parametrize("kind", ["main", "secondary"])
def test_a_main_plan_without_predictions_is_refused(tmp_path, capsys, kind):
    s = make_study(tmp_path, capsys)
    s["plan"].write_text(plans.dumps(study_plan(kind=kind)), encoding="utf-8")
    err = refused(capsys, dict(s, pred=None), tmp_path / "out")
    assert err == (f"excerptbench cc review: error: a {kind} plan is reviewed only with the predictions its sessions "
                   f"ran with; give them with --predictions\n")


# ---------------------------------------------------------------- refusals

@pytest.mark.parametrize("name", [review.REVIEW_JSON, review.REVIEW_MD])
def test_existing_output_is_never_overwritten(tmp_path, capsys, name):
    s = make_study(tmp_path, capsys)
    out = tmp_path / "review"
    out.mkdir()
    (out / name).write_text("keep\n", encoding="utf-8")
    for given in (s, dict(s, plan=tmp_path / "missing.plan")):  # checked before anything is read
        code, printed, err = call(capsys, *argv(given, out))
        assert (code, printed) == (2, "") and err.startswith("excerptbench cc review: error: ")
        assert err.endswith(f"{name} exists; a file is never overwritten, choose another --out\n")
    assert [p.name for p in out.iterdir()] == [name] and (out / name).read_text(encoding="utf-8") == "keep\n"
    with pytest.raises(InputError, match=f"{name} exists"):
        review.write(review.review(*inputs(s), [0], None, [], 10, 20, 1), out)
    # `write` makes neither file when the other one is in the way
    assert [p.name for p in out.iterdir()] == [name] and (out / name).read_text(encoding="utf-8") == "keep\n"


@pytest.mark.parametrize("name", [review.REVIEW_JSON, review.REVIEW_MD])
def test_a_link_where_an_output_goes_leaves_nothing_written(tmp_path, capsys, name):
    s = make_study(tmp_path, capsys)
    out = tmp_path / "review"
    out.mkdir()
    (out / name).symlink_to(tmp_path / "nowhere")
    code, printed, err = call(capsys, *argv(s, out))
    assert (code, printed, err.count("\n")) == (2, "", 1), err
    assert [p.name for p in out.iterdir()] == [name] and not (tmp_path / "nowhere").exists()


@pytest.mark.parametrize("kind", ["a file", "a link that points nowhere"])
def test_an_out_that_is_not_a_directory_is_refused_before_anything_is_read(tmp_path, capsys, kind):
    s = make_study(tmp_path, capsys)
    out = tmp_path / "out"
    if kind == "a file":
        out.write_text("keep\n", encoding="utf-8")
    else:
        out.symlink_to(tmp_path / "nowhere")
    for given in (s, dict(s, plan=tmp_path / "missing.plan")):
        code, printed, err = call(capsys, *argv(given, out))
        assert (code, printed) == (2, ""), err
        assert err == f"excerptbench cc review: error: --out must be a directory; {out} exists and is not one\n"
    assert not (tmp_path / "nowhere").exists()
    assert out.is_symlink() or out.read_text(encoding="utf-8") == "keep\n"


@pytest.mark.parametrize("extra, words", [
    (["--context", "0", "50000", "0"], "--context gives 0 twice; the contexts must differ"),
    (["--context", "-1"], "expected a non-negative integer of at most 15 digits, not '-1'"),
    (["--first", "0"], "--first: expected a positive integer, not '0'"),
    (["--parts", "0"], "--parts: expected a positive integer, not '0'"),
    (["--resamples", "x"], "--resamples: expected a positive integer, not 'x'"),
    (["--first", "7"], "the first 7 questions of the plan are asked for (--first, --samples), but it has only 6")])
def test_an_option_that_cannot_be_used_is_refused(tmp_path, capsys, extra, words):
    s = make_study(tmp_path, capsys)
    assert words in refused(capsys, s, tmp_path / "out", *extra)


def test_samples_that_do_not_fit_are_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    three = tmp_path / "three.plan"
    three.write_text(plans.dumps(study_plan(ORDER[:3], "secondary")), encoding="utf-8")
    err = refused(capsys, s, tmp_path / "out", "--samples", s["samples"][0], three)
    assert "the plans of --samples have 2, 3 questions; they must all have the same number" in err
    err = refused(capsys, s, tmp_path / "out", "--first", 3, "--samples", *s["samples"])
    assert "--first is 3, but the plans of --samples have 2 questions; the two must agree" in err
    assert "cannot read the plan" in refused(capsys, s, tmp_path / "out", "--samples", tmp_path / "missing.plan")
    # both given and equal: as with either alone
    for name, extra in (("a", ["--first", 2, "--samples", *s["samples"]]), ("b", ["--samples", *s["samples"]])):
        assert call(capsys, *argv(s, tmp_path / name, *extra))[0] == 0
    assert (tmp_path / "a" / "review.json").read_bytes() == (tmp_path / "b" / "review.json").read_bytes()


def test_a_sample_plan_that_is_refused_is_named(tmp_path, capsys, monkeypatch):
    s = make_study(tmp_path, capsys)
    unknown, text, missing = tmp_path / "unknown.plan", tmp_path / "text.plan", tmp_path / "missing.plan"
    unknown.write_text(s["samples"][0].read_text(encoding="utf-8").replace(SONNET, "claude-x"), encoding="utf-8")
    text.write_text("no plan\n", encoding="utf-8")

    def line(bad):
        return refused(capsys, s, tmp_path / "out", "--samples", s["samples"][0], bad)
    assert line(unknown) == (f"excerptbench cc review: error: --samples {unknown}: plan: unknown model "
                             f"'claude-x'\n")
    # this refusal holds the path already, which is not put in front of it once more
    for bad in (text, missing):
        assert line(bad).startswith(f"excerptbench cc review: error: --samples: cannot read the plan {bad}: ")
    assert line(text).count(str(text)) == 1
    # a name that is also a word of the refusal is still named as the file
    monkeypatch.chdir(tmp_path)
    unknown.rename("plan")
    assert line("plan") == "excerptbench cc review: error: --samples plan: plan: unknown model 'claude-x'\n"


def test_a_sample_that_is_not_the_start_of_the_plan_is_recorded_as_such(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    other = tmp_path / "other.plan"
    other.write_text(plans.dumps(study_plan(ORDER[1:3], "secondary")), encoding="utf-8")
    assert call(capsys, *argv(s, tmp_path / "out", "--samples", other, s["samples"][0]))[0] == 0
    assert [x["same_questions"] for x in written(tmp_path / "out")["order"]["samples"]] == [False, True]
    md = (tmp_path / "out" / "review.md").read_text(encoding="ascii")
    assert [x[-1] for x in table(md, "| sample plan |")] == ["no", "yes"]


@pytest.mark.parametrize("arm", [W, N])
def test_a_session_whose_calls_do_not_give_its_cost_is_refused(tmp_path, capsys, arm):
    s = make_study(tmp_path, capsys)
    records = rows(sha(s["pred"] / "manifest.json"))
    changed = next(r for r in records if (r["qid"], r["arm"]) == ("q5", arm))
    changed["units"] += 0.5
    s = dict(s, export=write_export(tmp_path / "changed.jsonl", records))
    err = refused(capsys, s, tmp_path / "out")
    paid = PAID["q5"][arm == N]
    assert (f"question q5 arm {arm}: its calls cost {paid} units at the prices of {MODEL}, its record says "
            f"{paid + 0.5}; the calls cannot be priced again") in err
    # a session that is not in a complete pair is not priced again
    for r in records:
        if r["qid"] == "q5" and r["arm"] != arm:
            r["status"] = "error"
    s = dict(s, export=write_export(tmp_path / "five.jsonl", records))
    assert call(capsys, *argv(s, tmp_path / "five"))[0] == 0
    assert written(tmp_path / "five")["pairs"] == {"planned": 6, "complete": 5, "documents": 4}


def test_a_session_without_units_costs_its_calls(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    records = [dict(r, units=None) for r in rows(sha(s["pred"] / "manifest.json"))]
    other = dict(s, export=write_export(tmp_path / "priced.jsonl", records))
    assert review.review(*inputs(other), [0], 2, [], 4, 20, 1) == review.review(*inputs(s), [0], 2, [], 4, 20, 1)


def test_a_plan_without_a_complete_pair_is_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    failed = [dict(r, status="error") if r["arm"] == N else r for r in rows(sha(s["pred"] / "manifest.json"))]
    err = refused(capsys, dict(s, export=write_export(tmp_path / "failed.jsonl", failed)), tmp_path / "out")
    assert "none of the plan's 6 pairs is complete (both sessions usable); there is nothing to review" in err


def test_records_run_with_other_predictions_are_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    err = refused(capsys, dict(s, export=write_export(tmp_path / "other.jsonl", rows("0" * 64))), tmp_path / "out")
    assert (f"question q3 arm whole was run with the predictions whose manifest has the SHA-256 000000000000, not "
            f"{sha(s['pred'] / 'manifest.json')[:12]}") in err


def test_a_main_plan_is_not_reviewed_with_parameters_of_other_instructions(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    path = s["pred"] / "manifest.json"
    manifest = dict(json.loads(path.read_text(encoding="utf-8")), params_instructions="urged")
    path.write_text(json.dumps(manifest), encoding="utf-8")
    s = dict(s, export=write_export(tmp_path / "urged.jsonl", rows(sha(path))))  # the records name this manifest
    assert "were made from the parameters of the instructions urged" in refused(capsys, s, tmp_path / "out")


def test_an_exploratory_plan_takes_predictions_from_the_parameters_of_other_instructions(tmp_path, capsys):
    s, plan = make_study(tmp_path, capsys), study_plan(kind="exploratory")
    s["plan"].write_text(plans.dumps(plan), encoding="utf-8")
    path = s["pred"] / "manifest.json"
    manifest = dict(json.loads(path.read_text(encoding="utf-8")), plan_sha256=plans.plan_hash(plan),
                    params_instructions="urged")
    path.write_text(json.dumps(manifest), encoding="utf-8")
    s = dict(s, export=write_export(tmp_path / "urged.jsonl", rows(sha(path))))
    code, _, err = call(capsys, *argv(s, tmp_path / "out"))
    assert (code, err) == (0, ""), err
    assert written(tmp_path / "out")["manifest_sha256"] == sha(path)


def test_sessions_of_the_stand_in_need_allow_stand_in(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    stand_in = [dict(r, agent="stand-in") for r in rows(sha(s["pred"] / "manifest.json"))]
    s = dict(s, export=write_export(tmp_path / "stand_in.jsonl", stand_in))
    assert "--allow-stand-in takes runs of the stand-in" in refused(capsys, s, tmp_path / "out")
    code, printed, err = call(capsys, *argv(s, tmp_path / "taken", "--allow-stand-in"))
    assert (code, err) == (0, ""), err


def test_a_value_that_is_not_finite_writes_nothing(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    result = review.review(*inputs(s), [0], None, [], 10, 20, 1)
    result["cost"]["dearer"]["median_ratio"] = math.inf
    with pytest.raises(review.ReviewError, match="a value is not a finite number; nothing was written"):
        review.write(result, tmp_path / "a")
    assert not (tmp_path / "a").exists()


# ---------------------------------------------------------------- the command line

def test_the_help_of_the_command(capsys):
    with pytest.raises(SystemExit) as done:
        cli.main(["review", "--help"])
    assert done.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    for words in ("--export FILE [FILE ...]", "--plan PLAN", "[--predictions DIR]", "--out DIR",
                  "[--context N [N ...]]", "(default: 0 20000 50000 100000 150000)", "[--first N]",
                  "[--samples PLAN [PLAN ...]]", "[--parts N]", "(default: 10)", "[--resamples RESAMPLES]",
                  "[--seed SEED]", "[--allow-stand-in]", "required for a main or secondary plan",
                  "compare the pairs among the first N questions of the plan with the others"):
        assert words in text, words
    with pytest.raises(SystemExit) as done:
        cli.main(["--help"])
    assert done.value.code == 0 and "analyse,picks,review}" in capsys.readouterr().out and "review" in cli.__doc__


def test_the_defaults_of_the_command(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    args = argv(s, tmp_path / "review")
    del args[args.index("--resamples"):args.index("--resamples") + 2]
    code, printed, err = call(capsys, *args)
    assert (code, err) == (0, ""), err
    data = written(tmp_path / "review")
    assert (data["resamples"], data["seed"], data["parts"], data["first"]) == (10000, 20261215, 10, None)
    assert data["contexts"] == [0, 20000, 50000, 100000, 150000] == list(picks.CONTEXTS)
    assert (data["order"]["first"], data["order"]["samples"], len(data["order"]["parts"])) == (None, None, 10)


def test_every_export_file_is_recorded_with_its_sha256(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    lines = s["export"].read_text(encoding="utf-8").splitlines(keepends=True)
    first, second = tmp_path / "first.jsonl", tmp_path / "second.jsonl"
    first.write_text("".join(lines[:5]), encoding="utf-8")
    second.write_text("".join(lines[5:]), encoding="utf-8")
    args = argv(dict(s, export=second), tmp_path / "two")
    args.insert(args.index(second) + 1, first)
    assert call(capsys, *args)[0] == 0 and call(capsys, *argv(s, tmp_path / "one"))[0] == 0
    two_files, one = written(tmp_path / "two"), written(tmp_path / "one")
    assert two_files["export_sha256"] == [sha(second), sha(first)] and one["export_sha256"] == [sha(s["export"])]
    assert dict(two_files, export_sha256=None) == dict(one, export_sha256=None)


# ---------------------------------------------------------------- every cell of the report

def signed(value, digits=2):
    return "n/a" if value is None else f"{value:+.{digits}f}"


def ratio_cells(r):
    return [percent(r["ratio"], True), percents(r["interval"], True)]


def test_every_cell_of_the_report_shows_its_own_value(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    samples = [plans.load(p) for p in s["samples"]]
    d = numbered(json.loads(json.dumps(analyse.rounded(
        review.review(*inputs(s), [0, 50000], None, samples, 3, 40, 3)))))
    md = review.markdown(d)
    text = " ".join(md.split())
    assert (f"Model {d['model']} (profile {d['profile']}), instructions {d['instructions']}, data set {d['dataset']}, "
            f"split {d['split']}, {d['resamples']} bootstrap resamples over documents with the seed "
            f"{d['seed']}.") in text
    assert f"a million units are {d['prices']['usd_per_million_units']} USD." in text
    n = d["checks"]["repriced_sessions"]
    assert f"Priced again from their calls, the {n} sessions of the complete pairs cost exactly" in text
    assert table(md, "| planned pairs |") == [[str(d["pairs"][k]) for k in ("planned", "complete", "documents")]]
    c = d["cost"]
    assert table(md, "| arm | mean cost |") == [
        [arm, two(c[f"mean_{arm}"]), f"{c['calls'][arm]:.3f}", two(c["seconds"][arm])] for arm in (W, N)]
    assert (f"Whole minus nodes, per question: {signed(c['difference']['units'])} units, "
            f"{signed(c['difference']['cents'], 4)} US cents. Nodes minus whole, per session: "
            f"{signed(c['calls']['difference'], 3)} calls, {signed(c['seconds']['difference'])} seconds.") in text
    assert table(md, "| nodes against whole |") == [
        ["nodes over whole"] + ratio_cells(c["nodes_over_whole"]),
        ["nodes over whole, every session started cold"] + ratio_cells(c["cold_start"]["nodes_over_whole"]),
        ["share of the pairs in which nodes cost more", percent(c["dearer"]["share"]),
         percents(c["dearer"]["interval"])]]
    assert (f"Nodes cost more in {c['dearer']['pairs']} pairs, and both arms the same in {c['dearer']['ties']}. Where "
            f"nodes cost more, the median of nodes cost over whole cost is {c['dearer']['median_ratio']:.3f}. Pairs "
            f"among them without this ratio, because their whole session cost nothing: "
            f"{c['dearer']['left_out']}.") in text
    cold = c["cold_start"]
    assert (f"The first call of {cold['sessions']} of the {n} sessions read {cold['prefix']} tokens from the cache, "
            f"the most frequent number; writing them instead costs {two(cold['extra'])} units more at the base "
            f"prices.") in text
    a = d["answers"]
    assert f"{a['by_first_read']['no_judgement']} pairs have no judgement of it." in text
    sets = [("all", a["all"])] + [(f"size stratum {k}", a["by_stratum"][k]) for k in "012"] + [
        ("first read held the evidence", a["by_first_read"]["held"]),
        ("first read missed it", a["by_first_read"]["missed"]),
        ("missed, whole file by the end", a["by_first_read"]["missed_whole_by_end"]),
        ("missed, not the whole file", a["by_first_read"]["missed_not_whole_by_end"])]
    assert table(md, "| pairs | number | whole | nodes |") == [
        [name, str(x["pairs"]), two(x["mean_whole"]), two(x["mean_nodes"]), signed(x["difference"]),
         f"{signed(x['interval'][0])} to {signed(x['interval'][1])}"] for name, x in sets]
    r = d["repeats"]
    assert (f"{r['second_search']['sessions']} nodes sessions called read_file two or more times; "
            f"{r['second_search']['whole_by_end']} of them had the whole file by the end and "
            f"{r['second_search']['not_whole_by_end']} had not.") in text
    assert table(md, "| surplus of the nodes sessions with |") == [
        [name, str(x["sessions"]), str(x["left_out"]), str(x["minimum"]), f"{x['median']:.1f}", str(x["maximum"]),
         str(x["total"])] for name, x in (("a second search and the whole file by the end", r["surplus"]),
                                          ("one read_file, then one read_more", r["comparison"]))]
    assert table(md, "| the first line's total, at the price of a cache write |") == [
        [name, two(x["units"]), percent(x["share"])] for name, x in (
            ("less the second line's median for each session", r["priced"]), ("all of it", r["priced_all"]))]
    tier = d["prices"]["tier"]
    assert (f"A call whose prompt is over {tier['threshold']} tokens pays {tier['factor']} times every price (the "
            f"price tier)") in text
    assert table(md, "| tokens added |") == [
        [str(x["context"])] + ratio_cells(x["nodes_over_whole"])
        + [percent(x["without_tier"], True), str(x["tier_sessions"]), str(x["sessions"])]
        for x in d["context"]["repriced"]]
    assert (f"Without the tier, both arms cost the same with {d['context']['tie_without_tier']:.0f} tokens "
            f"added.") in text
    o = d["order"]
    assert f"The pairs in the plan's order, cut into {d['parts']} parts," in text
    assert table(md, "| part | pairs |") == [[str(k), str(x["pairs"]), str(x["whole_by_end"]), percent(x["share"])]
                                             for k, x in enumerate(o["parts"], 1)]
    assert table(md, "| pairs | number | whole file by the end | share | first read missed | offline misses |") == [
        [name] + [str(x["pairs"]), str(x["whole_by_end"]), percent(x["share"]), str(x["first_read_missed"]),
                  str(x["offline_misses"])]
        for name, x in ((f"the first {d['first']} questions", o["first"]["first_pairs"]),
                        ("the others", o["first"]["other_pairs"]))]
    hit, miss = o["first"]["rates"]["offline_hit"], o["first"]["rates"]["offline_miss"]
    assert (f"Over all pairs, {hit['whole_by_end']} of {hit['pairs']} nodes sessions had the whole file by the end "
            f"after an offline hit ({percent(hit['share'])}) and {miss['whole_by_end']} of {miss['pairs']} after an "
            f"offline miss ({percent(miss['share'])}). At these two shares {two(o['first']['expected'])} of the "
            f"{o['first']['first_pairs']['pairs']} among the first {d['first']} questions would have had it.") in text
    assert f"The complete pairs among the first {d['first']} questions of the plan, and the other" in text
    assert table(md, "| sample plan |") == [
        [x["plan_sha256"], x["kind"], x["model"], str(x["questions"]), "yes"] for x in o["samples"]]
    assert table(md, "| more calls of nodes, per question |") == [
        ["charged by the cost formulas in the scenario main, one after each offline miss",
         signed(o["calls_priced"]["main"], 4)],
        ["charged at the measured rates, one for each whole file by the end",
         signed(o["calls_priced"]["measured"], 4)],
        ["recorded", signed(o["calls_priced"]["recorded"], 4)]]


def test_the_report_shows_what_is_missing_as_missing(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    records, plan, _ = inputs(s)
    for (qid, arm), r in records.items():
        r.update(calls=[[5, 0, 0, 0, 0]] if arm == W else [], units=5.0 if arm == W else 0.0, wall_s=None,
                 tools=[READ], tool_tokens=[None])
    d = json.loads(json.dumps(analyse.rounded(review.review(records, plan, None, [0], None, [], 8, 20, 1))))
    md = review.markdown(d)
    assert table(md, "| arm | mean cost |") == [[W, "5.00", "1.000", "n/a"], [N, "0.00", "0.000", "n/a"]]
    assert "-1.000 calls, n/a seconds." in md
    assert "Where nodes cost more, the median of nodes cost over whole cost is n/a.\n" in md
    assert table(md, "| surplus of the nodes sessions with |")[0][1:] == ["0", "0", "n/a", "n/a", "n/a", "0"]
    assert [x[1:] for x in table(md, "| the first line's total,")] == [["n/a", "n/a"]] * 2
    assert "The nodes sessions did not make more calls, so no tie is computed." in md
    assert table(md, "| part | pairs |")[0] == ["1", "0", "0", "n/a"]  # 6 pairs in 8 parts
    for left_out in ("| sample plan |", "| pairs | number | whole file", "scenario main"):
        assert left_out not in md
    # no session made a call: no cold start
    for (qid, arm), r in records.items():
        r.update(calls=[], units=0.0)
    md = review.markdown(json.loads(json.dumps(analyse.rounded(
        review.review(records, plan, None, [0], None, [], 1, 20, 1)))))
    assert "cold" not in md and "| nodes over whole | n/a | n/a |" in md
    assert table(md, "| tokens added |") == [["0", "n/a", "n/a", "n/a", "0", "12"]]


def report_of(result):
    """The record as the file holds it, and its report."""
    data = json.loads(json.dumps(analyse.rounded(result)))
    return data, review.markdown(data)


def test_the_report_counts_the_dearer_pairs_without_a_ratio(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    records, plan, pred = inputs(s)
    words = "Pairs among them without this ratio, because their whole session cost nothing"
    assert words not in report_of(review.review(records, plan, pred, [0], None, [], 1, 20, 1))[1]
    records[("q6", W)].update(calls=[], units=0.0)
    data, md = report_of(review.review(records, plan, pred, [0], None, [], 1, 20, 1))
    assert (data["cost"]["dearer"]["pairs"], data["cost"]["dearer"]["left_out"]) == (4, 1)
    assert f"{words}: 1.\n" in md


def test_the_report_of_a_tie_below_zero(tmp_path, capsys):
    result = review.review(*inputs(make_study(tmp_path, capsys)), [0], None, [], 10, 20, 1)
    result["context"] = review.context_section(["g"], sessions_of(g=G1), MODEL, [0], stats.Bootstrap(1, ["a"], 5, 1))
    data, md = report_of(result)
    assert data["context"]["tie_without_tier"] == -10715.5  # the number of the formula
    assert ("Without the tier, nodes already cost more than whole with no context added, so no added context brings "
            "the two together.") in md
    assert "10716" not in md and "cost the same with" not in md and "did not make more calls" not in md
    data["context"]["tie_without_tier"] = 0.0
    assert "Without the tier, both arms cost the same with 0 tokens added." in review.markdown(data)


def test_a_tie_just_below_zero_is_no_tie(tmp_path, capsys):
    data = report_of(review.review(*inputs(make_study(tmp_path, capsys)), [0], None, [], 1, 20, 1))[0]
    data["context"]["tie_without_tier"] = -0.25
    md = review.markdown(data)
    assert "nodes already cost more than whole with no context added" in md and "both arms cost the same with" not in md


def test_the_report_is_made_from_the_rounded_record(tmp_path, capsys):
    result = review.review(*inputs(make_study(tmp_path, capsys)), [0], None, [], 1, 20, 1)
    result["cost"]["difference"]["units"] = 0.0049999996  # 0.005 in the record, which the report shows as 0.01
    review.write(result, tmp_path / "out")
    assert written(tmp_path / "out")["cost"]["difference"]["units"] == 0.005
    assert "per question: +0.01 units," in (tmp_path / "out" / review.REVIEW_MD).read_text(encoding="ascii")


def test_a_stratum_keeps_its_name_in_the_report(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    data = report_of(review.review(*inputs(s), [0], None, [], 10, 20, 1))[0]
    kept = data["answers"]["by_stratum"]
    data["answers"]["by_stratum"] = {"0": kept["0"], "2": kept["2"], "None": kept["1"]}
    names = [x[0] for x in table(review.markdown(data), "| pairs | number | whole | nodes |")]
    assert names[1:4] == ["size stratum 0", "size stratum 2", "size stratum None"]


def test_a_report_for_a_model_without_a_tier_names_none(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    records, plan, pred = inputs(s)
    for r in records.values():
        r["units"] = None
    md = review.markdown(json.loads(json.dumps(analyse.rounded(
        review.review(records, dict(plan, model=SONNET), pred, [0], None, [], 1, 20, 1)))))
    assert "The model has no price tier." in md and "pays 5 times" not in md
    assert "a million units are 2.0 USD" in md


# ---------------------------------------------------------------- the committed records of the study

RUNS = {"main": ["--predictions", "predictions/main", "--first", "60", "--samples", "plans/secondary-sonnet.plan",
                 "plans/secondary-opus.plan", "plans/secondary-fable.plan"],
        "calibration": [], "exploratory": ["--predictions", "predictions/exploratory"]}


def committed(*names):
    """The paths of files of the study under bench/results; the test fails when one of them is not there."""
    paths = [STUDY / name for name in names]
    missing = [str(p) for p in paths if not p.exists()]
    assert not missing, f"no {', '.join(missing)}"
    return paths


def note():
    """The passage of the README on these records."""
    readme = (BENCH / "README.md").read_text(encoding="utf-8")
    return readme.split("**Further numbers from the same records.**")[1].split("**The samples of the other models.**")[0]


@pytest.mark.parametrize("run", list(RUNS))
def test_the_command_of_the_readme_makes_the_committed_record(tmp_path, capsys, monkeypatch, run):
    lines = note().split("```")[1].strip().splitlines()
    assert len(lines) == len(RUNS)
    words = lines[list(RUNS).index(run)].split()
    # the command is the one that made the record: these files, these options and no other
    options = ["--export", f"exports/{run}.jsonl", "--plan", f"plans/{run}.plan", *RUNS[run], "--out",
               f"review/{run}"]
    options = [f"results/cc-study/{x}" if "/" in x else x for x in options]
    assert words == ["PYTHONPATH=.:../src", "python3", "-m", "excerptbench", "cc", "review", *options]
    names = (review.REVIEW_JSON, review.REVIEW_MD)
    records = committed(*(f"review/{run}/{name}" for name in names))
    committed(*(x[len("results/cc-study/"):] for x in options[:-1] if "/" in x))
    monkeypatch.chdir(BENCH)
    code, _, err = call(capsys, *words[5:-1], tmp_path / run)
    assert (code, err) == (0, ""), err
    for name, path in zip(names, records):
        assert (tmp_path / run / name).read_bytes() == path.read_bytes(), name


def test_the_readme_gives_the_hashes_of_the_committed_records():
    lines = (BENCH / "README.md").read_text(encoding="utf-8").splitlines()
    for run in RUNS:
        paths = committed(f"review/{run}/{review.REVIEW_JSON}", f"review/{run}/{review.REVIEW_MD}")
        row = f"| `review/{run}/` | `{sha(paths[0])}` | `{sha(paths[1])}` |"
        assert [line for line in lines if line.startswith(f"| `review/{run}/` |")] == [row]


@pytest.mark.parametrize("run", ["main", "exploratory"])
def test_the_committed_record_agrees_with_the_committed_measures(run):
    paths = committed(f"review/{run}/{review.REVIEW_JSON}", f"analysis/{run}/{analyse.ANALYSIS_JSON}")
    mine, measures = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    b3, b4, cost = measures["B3"]["whole_by_end"], measures["B4"], measures["description"]["mean_cost"]

    def only(x):
        return {k: x[k] for k in ("pairs", "difference", "interval")}
    answers, first = mine["answers"], mine["answers"]["by_first_read"]
    assert only(answers["all"]) == only(b4)
    assert [answers["all"][k] for k in ("mean_whole", "mean_nodes")] == [b4["mean_whole"], b4["mean_nodes"]]
    assert {k: only(x) for k, x in answers["by_stratum"].items()} == b4["by_stratum"]
    assert [only(first["held"]), only(first["missed"])] == [b4["by_live_first_hit"][k] for k in ("live_hit",
                                                                                                 "live_miss")]
    assert [first[k]["pairs"] for k in ("held", "missed", "missed_whole_by_end")] == [
        b3["hits"], b3["misses"], b3["miss_events"]]
    assert [mine["cost"][k] for k in ("mean_whole", "mean_nodes")] == [cost[W]["all"], cost[N]["all"]]
    assert (mine["export_sha256"], mine["manifest_sha256"]) == (measures["export_sha256"], measures["manifest_sha256"])


def test_the_committed_record_agrees_with_the_committed_picks():
    paths = committed(f"review/main/{review.REVIEW_JSON}", f"picks/main/{picks.PICKS_JSON}")
    mine, chosen = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    nodes = next(x for x in chosen["picks"] if x["name"] == "always nodes")
    assert mine["cost"]["nodes_over_whole"] == nodes["against_whole"]
    whole = chosen["guess"]["arms"][W]  # whole is the cheaper arm in the pairs in which nodes cost more
    assert [mine["cost"]["dearer"][k] for k in ("pairs", "share", "interval")] == [
        whole[k] for k in ("right", "share", "interval")]
    assert mine["cost"]["dearer"]["ties"] == chosen["pairs"]["ties"] and mine["contexts"] == chosen["contexts"]
    for name, x in mine["order"]["first"]["rates"].items():
        assert (x["pairs"], x["whole_by_end"], x["share"]) == tuple(
            chosen["endings"]["rates"][name][k] for k in ("sessions", "whole_by_end", "rate"))


def said(value, digits=0, scale=1):
    """A number of a record as the README writes it: rounded half up, without its sign and with commas."""
    n = math.floor(abs(Fraction(repr(value))) * scale * 10 ** digits + Fraction(1, 2))
    return f"{n // 10 ** digits:,}" + (f".{n % 10 ** digits:0{digits}d}" if digits else "")


def in_percent(value, digits=1):
    return said(value, digits, 100) + "%"


def in_points(interval):
    return " to ".join(f"{'-' if x < 0 else ''}{said(x, 2)}" for x in interval)


def in_percents(interval):
    """The two ends of the interval of a ratio, the smaller number first."""
    return " to ".join(in_percent(x) for x in sorted(interval, key=abs))


def test_the_numbers_of_the_readme_are_those_of_the_committed_records():
    text = " ".join(note().split())
    *paths_, picked = committed(*(f"review/{run}/{review.REVIEW_JSON}" for run in RUNS),
                                f"picks/main/{picks.PICKS_JSON}")
    d, calibration, exploratory = data = [json.loads(p.read_text(encoding="utf-8")) for p in paths_]
    forecasts = json.loads(picked.read_text(encoding="utf-8"))["forecast"]
    formulas = {name: x[name]["nodes_over_whole"] for x in forecasts if x["context"] == 100000
                for name in ("main", "measured")}
    cost, first_read, again, order = d["cost"], d["answers"]["by_first_read"], d["repeats"], d["order"]
    cold, dearer, difference, calls, seconds = [cost[k] for k in ("cold_start", "dearer", "difference", "calls",
                                                                  "seconds")]
    at = {x["context"]: x["nodes_over_whole"] for x in d["context"]["repriced"]}
    lost, back = first_read["missed_not_whole_by_end"], first_read["missed_whole_by_end"]
    lost_cal, lost_exp = [x["answers"]["by_first_read"]["missed_not_whole_by_end"] for x in (calibration, exploratory)]
    first, others, rates = order["first"]["first_pairs"], order["first"]["other_pairs"], order["first"]["rates"]
    shares, priced = [x["share"] for x in order["parts"]], order["calls_priced"]
    second, surplus, comparison = again["second_search"], again["surplus"], again["comparison"]
    ties = [x["context"]["tie_without_tier"] for x in data]
    # the words "less", "more", "below", "the only one" and "eight in each"
    sets = [[x["answers"]["all"], *x["answers"]["by_stratum"].values(),
             *(v for k, v in x["answers"]["by_first_read"].items() if k != "no_judgement")] for x in data]
    assert [len(x) for x in sets] == [8, 8, 8]
    assert [x for group in sets for x in group if x["interval"][0] > 0 or x["interval"][1] < 0] == [lost_cal]
    assert max(at[20000]["interval"] + at[50000]["interval"]) < 0 < min(at[100000]["interval"] + at[150000]["interval"])
    assert max(formulas.values()) < 0 < difference["units"]
    statements = [
        f"A question cost {said(difference['units'])} units less with `nodes` than with `whole` on average, "
        f"{said(difference['cents'], 3)} US cents",
        f"made {said(calls[N], 2)} calls and took {said(seconds[N], 2)} seconds, one of `whole` {said(calls[W], 2)} "
        f"calls and {said(seconds[W], 2)} seconds.",
        f"`nodes` cost more in {dearer['pairs']} of the {d['pairs']['complete']} pairs ({in_percent(dearer['share'])}, "
        f"95% interval {in_percents(dearer['interval'])}), and in the median of these pairs "
        f"{in_percent(dearer['median_ratio'] - 1)} more.",
        f"In {cold['sessions']:,} of the {d['checks']['repriced_sessions']:,} sessions the first call read all "
        f"{cold['prefix']:,} tokens of the shared prefix from the cache; writing them instead costs "
        f"{said(cold['extra'])} units more.",
        f"`nodes` cost {in_percent(cold['nodes_over_whole']['ratio'])} less than `whole` (interval "
        f"{in_percents(cold['nodes_over_whole']['interval'])}), not {in_percent(cost['nodes_over_whole']['ratio'])}.",
        f"`nodes` scored {said(lost['difference'], 2)} points below `whole` over {lost['pairs']} pairs (interval "
        f"{in_points(lost['interval'])}); where it ended with the whole file, {said(back['difference'], 2)} points "
        f"above over {back['pairs']} pairs (interval {in_points(back['interval'])}).",
        f"is -{said(lost_cal['difference'], 2)} points over {lost_cal['pairs']} pairs in the calibration run (interval "
        f"{in_points(lost_cal['interval'])}) and -{said(lost_exp['difference'], 2)} over {lost_exp['pairs']} pairs in "
        f"the exploratory run (interval {in_points(lost_exp['interval'])}).",
        f"hold {sum(map(len, sets))} intervals, eight sets of pairs in each, and that of the calibration run, "
        f"{in_points(lost_cal['interval'])}, is the only one that excludes 0.",
        f"{second['sessions']} sessions of `nodes` searched the file a second time, and {second['whole_by_end']} of "
        "them had the whole file by the end.",
        f"these {surplus['sessions']} were sent {surplus['total']:,} tokens more than",
        f"(median {said(surplus['median'])})",
        f"the {comparison['sessions']} sessions with one `read_file` and then one `read_more` were sent a median of "
        f"{said(comparison['median'])} more",
        f"What the {surplus['sessions']} were sent beyond that median is worth {said(again['priced']['units'])} units "
        f"at the price of a cache write, {in_percent(again['priced']['share'], 2)} of",
        f"`nodes` costs {in_percent(at[20000]['ratio'])} less than `whole` at 20,000 tokens more (interval "
        f"{in_percents(at[20000]['interval'])}) and {in_percent(at[50000]['ratio'])} less at 50,000 "
        f"({in_percents(at[50000]['interval'])}), but {in_percent(at[100000]['ratio'])} more at 100,000 "
        f"({in_percents(at[100000]['interval'])}) and {in_percent(at[150000]['ratio'])} more at 150,000 "
        f"({in_percents(at[150000]['interval'])}).",
        f"both arms cost the same at {said(ties[0])} tokens more;",
        f"at {said(ties[1])} (calibration) and at {said(ties[2])} (exploratory).",
        f"at 100,000 tokens more they put it {in_percent(formulas['main'])} (`main`) and "
        f"{in_percent(formulas['measured'])} (`measured`) below `whole`",
        f"They charge {said(priced['main'], 4)} and {said(priced['measured'], 4)} extra calls per question, the "
        f"sessions made {said(priced['recorded'], 4)},",
        f"In the first tenth of the plan's order {in_percent(shares[0])} of the sessions of `nodes` had the whole file "
        f"by the end, in the other tenths {in_percent(min(shares[1:]))} to {in_percent(max(shares[1:]))}.",
        f"hold exactly the first {d['first']} questions of the main plan",
        f"{first['whole_by_end']} of {first['pairs']} sessions of `nodes` had the whole file by the end "
        f"({in_percent(first['share'])}), on the others {others['whole_by_end']} of {others['pairs']} "
        f"({in_percent(others['share'])}).",
        f"The first {d['first']} are {first['pairs'] - first['offline_misses']} offline hits and "
        f"{first['offline_misses']} offline misses.",
        f"after an offline hit ({in_percent(rates['offline_hit']['share'])}) and after an offline miss "
        f"({in_percent(rates['offline_miss']['share'])}) over all pairs, {said(order['first']['expected'], 1)} of the "
        f"{d['first']} would"]
    assert [x for x in statements if x not in text] == []
    for x in sorted(statements, key=len, reverse=True):
        text = text.replace(x, "")
    # and the bullets hold no other number
    assert re.findall(r"\d[\d,.]*%?", text.split("no other run is named.")[1]) == []
