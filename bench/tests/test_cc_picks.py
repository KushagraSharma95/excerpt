"""What the records of a plan's sessions say beyond the measures set before them (excerptbench.cc.picks, `cc picks`)."""
from __future__ import annotations

import copy
import hashlib
import json
import math
from fractions import Fraction
from pathlib import Path

import pytest

from test_cc_forecast import PARAMS, call, params_file, record, table_file, write_export
from test_cc_support import MODEL

from excerptbench import predict, stats
from excerptbench.cc import analyse, cli, forecast, picks, study
from excerptbench.cc import plan as plans
from excerptbench.files import InputError

W, N = "whole", "nodes"
SIZE, TOLD = picks.SIZE_RULE, picks.TOLD


def sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture
def params(tmp_path):
    return forecast.load_params(params_file(tmp_path / "params.json"))[0]


def decides_whole(p, file_tokens, read, follow):
    """The rule written out: whole unless (1 - p) nodes0 + p nodes1 < whole0, with the session costs of a
    first read of `read` tokens and p the probability of the follow-up read."""
    c = forecast.costs(p, file_tokens, read, MODEL)
    return not ((1 - follow) * c["nodes0"] + follow * c["nodes1"] < c["whole0"])


def told(p, q):
    return q * p["p_back_miss"] + (1 - q) * p["p_back_hit"]


# ---------------------------------------------------------------- hand-made pairs

PAIRS = ["p1", "p2", "p3", "p4", "p5"]
SIZES = {"p1": 1200, "p2": 1201, "p3": 4000, "p4": 4001, "p5": 500}
DOCS = {"p1": "d1", "p2": "d1", "p3": "d2", "p4": "d3", "p5": "d4"}


def hand_pairs():
    """Predictions and measured costs of five pairs. Measured (whole, nodes): p1 (100, 80), p2 (90, 90), a tie,
    p3 (50, 70), p4 (200, 150), p5 (60, 100). M calls for nodes in p1, p4 and p5, for whole in p3 and for
    neither in p2; C calls for nodes in p2 and p3, for whole in p4 and p5 and for neither in p1."""
    measured = {"p1": (100.0, 80.0), "p2": (90.0, 90.0), "p3": (50.0, 70.0), "p4": (200.0, 150.0),
                "p5": (60.0, 100.0)}
    m = {"p1": (10.0, 5.0), "p2": (5.0, 5.0), "p3": (5.0, 10.0), "p4": (10.0, 5.0), "p5": (10.0, 5.0)}
    c = {"p1": (10.0, 10.0), "p2": (10.0, 5.0), "p3": (10.0, 5.0), "p4": (5.0, 10.0), "p5": (5.0, 10.0)}
    pred = {q: {"hit": q != "p3", "file_tokens": SIZES[q], "nodes_tokens": 100,
                "M": {W: m[q][0], N: m[q][1]}, "C": {W: c[q][0], N: c[q][1]}} for q in PAIRS}
    cost = {(q, arm): measured[q][i] for q in PAIRS for i, arm in enumerate((W, N))}
    return pred, cost


def hand_boot(resamples=60, seed=5):
    return stats.Bootstrap(len(PAIRS), [DOCS[q] for q in PAIRS], resamples, seed)


def test_guess_by_hand():
    pred, cost = hand_pairs()
    out = picks.guess(PAIRS, pred, cost, hand_boot())
    # whole is cheaper in p3 and p5, nodes in p1 and p4; the tie p2 is wrong for both guesses
    assert (out["arms"][W]["right"], out["arms"][N]["right"]) == (2, 2)
    assert (out["arms"][W]["share"], out["best"]) == (0.4, W)  # equal counts: the first of spec.ARMS
    assert out["arms"][W]["interval"] == list(hand_boot().mean_ci([0.0, 0.0, 1.0, 0.0, 1.0])[1:])
    m, c = out["predictions"]["M"], out["predictions"]["C"]
    assert m["calls"] == {"nodes": 3, "whole": 1, "neither": 1}
    assert c["calls"] == {"nodes": 2, "whole": 2, "neither": 1}
    # M is right in p1, p3 and p4 (p2 predicts no difference, p5 the wrong arm); C only in p5
    assert (m["right"], m["share"], c["right"], c["share"]) == (3, 0.6, 1, 0.2)
    strata = {q: 0 for q in PAIRS}
    # a zero difference on either side: M in p2 (predicted and measured), C in p1 (predicted) and p2 (measured)
    for name, zero in (("M", 1), ("C", 2)):
        b2 = analyse.b2(PAIRS, pred, cost, name, DOCS, strata, 20, 1)
        assert out["predictions"][name]["right"] == b2["right"] and b2["zero"] == zero
    # right minus the best guess (whole) right, per pair: M 1, 0, 0, 1, -1; C 0, 0, -1, 0, 0
    assert (m["minus_best"], c["minus_best"]) == (0.2, -0.2)
    assert m["minus_best_interval"] == list(hand_boot().mean_ci([1.0, 0.0, 0.0, 1.0, -1.0])[1:])
    # M does not call for whole in p1, p2, p4 and p5: M is right in p1 and p4, whole in p5; C does not in p1,
    # p2 and p3: C is right in none of them, whole in p3
    assert m["differs"] == {"pairs": 4, "prediction_right": 2, "best_right": 1}
    assert c["differs"] == {"pairs": 3, "prediction_right": 0, "best_right": 1}


def test_the_best_guess_is_the_arm_right_in_more_pairs():
    pred, cost = hand_pairs()
    cost[("p2", N)] = 80.0  # nodes is now cheaper in p2 too
    out = picks.guess(PAIRS, pred, cost, hand_boot())
    assert (out["arms"][W]["right"], out["arms"][N]["right"], out["best"]) == (2, 3, N)
    # M right minus nodes right: p1 0, p2 -1 (M calls for neither), p3 1, p4 0, p5 0; M differs from nodes in p2
    # and p3, and is right in p3, nodes in p2
    m = out["predictions"]["M"]
    assert (m["right"], m["minus_best"]) == (3, 0.0)
    assert m["differs"] == {"pairs": 2, "prediction_right": 1, "best_right": 1}


def test_picks_by_hand():
    pred, cost = hand_pairs()
    rule = {SIZE: [False, True, False, False, True], TOLD: [True, False, False, False, False]}
    threshold = picks.best_threshold(PAIRS, SIZES, cost)
    # total cost of whole where F <= t: 490 (t = 0), 450 (500), 470 (1200), 470 (1201), 450 (4000) and 500 (4001)
    assert threshold == 500  # the smaller of two equal totals
    arms = picks.pick_arms(PAIRS, pred, cost, rule, threshold)
    assert arms == {"always whole": [W] * 5, "always nodes": [N] * 5,
                    "hindsight": [N, W, W, N, W],  # whole on the tie p2
                    "follows M": [N, W, W, N, N], "follows C": [W, N, N, W, W],
                    SIZE: [N, W, N, N, W], TOLD: [W, N, N, N, N],
                    "whole up to 1,200": [W, N, N, N, W],  # p1 has exactly 1,200 tokens, p2 one more
                    "whole up to 4,000": [W, W, W, N, W],  # p3 has exactly 4,000 tokens, p4 one more
                    "best threshold in hindsight": [N, N, N, N, W]}
    assert picks.THRESHOLD_PICKS == ("whole up to 1,200", "whole up to 4,000")
    assert set(picks.THRESHOLD_PICKS) <= set(predict.POLICIES)
    boot = hand_boot()
    out = picks.picks_section(PAIRS, arms, cost, boot)
    assert [x["name"] for x in out] == list(picks.PICKS)
    # per pick: whole starts, total measured cost, pairs in which the picked arm is the cheaper one
    expected = {"always whole": (5, 500, 2), "always nodes": (0, 490, 2), "hindsight": (3, 430, 4),
                "follows M": (2, 470, 3), "follows C": (3, 520, 1), SIZE: (2, 450, 3), TOLD: (1, 510, 1),
                "whole up to 1,200": (2, 470, 2), "whole up to 4,000": (4, 450, 3),
                "best threshold in hindsight": (1, 450, 3)}
    series = {x["name"]: [cost[(q, a)] for q, a in zip(PAIRS, arms[x["name"]])] for x in out}
    for x in out:
        whole, total, cheaper = expected[x["name"]]
        assert (x["whole"], x["mean"], x["cheaper_arm"]) == (whole, total / 5, cheaper), x["name"]
        for key, other, total_other in (("against_nodes", "always nodes", 490), ("against_whole", "always whole", 500),
                                        ("over_hindsight", "hindsight", 430)):
            resampled = boot.resampled_ratios(series[x["name"]], series[other])
            assert x[key] == {"ratio": total / total_other - 1,
                              "interval": [stats.percentile(resampled, 0.025) - 1,
                                           stats.percentile(resampled, 0.975) - 1]}, (x["name"], key)


def test_the_best_threshold_takes_0_and_the_file_sizes():
    sizes = {"a": 100, "b": 100, "c": 300}

    def best(*pairs):
        cost = {}
        for q, (w, n) in zip("abc", pairs):
            cost[(q, W)], cost[(q, N)] = w, n
        return picks.best_threshold(["a", "b", "c"], sizes, cost)
    assert best((5.0, 1.0), (5.0, 1.0), (5.0, 1.0)) == 0  # nodes everywhere: no file starts whole
    assert best((1.0, 1.0), (1.0, 1.0), (5.0, 1.0)) == 0  # 0 and 100 cost the same: the smaller
    assert best((1.0, 2.0), (1.0, 2.0), (5.0, 1.0)) == 100  # both files of 100 tokens start whole
    assert best((1.0, 2.0), (1.0, 2.0), (1.0, 5.0)) == 300  # whole everywhere: the largest file
    assert best((1.0, 3.0), (2.0, 1.0), (1.0, 2.0)) == 300  # -2 + 1 at 100, -1 more at 300
    # compared exactly: 0.1 + 0.2 - 0.3 is not 0 in floating point, but the totals are compared as fractions
    assert best((0.1, 0.0), (0.2, 0.0), (0.0, 0.3)) == 0


def test_a_ratio_and_its_interval():
    boot = stats.Bootstrap(3, ["a", "b", "a"], 50, 2)
    num, den = [3.0, 1.0, 2.0], [2.0, 2.0, 1.0]
    resampled = boot.resampled_ratios(num, den)
    assert picks.ratio(num, den, boot) == {"ratio": 6.0 / 5.0 - 1, "interval": [
        stats.percentile(resampled, 0.025) - 1, stats.percentile(resampled, 0.975) - 1]}
    # a resample that draws document a alone has a denominator sum of 0: the interval is null
    assert None in boot.resampled_ratios(num, [0.0, 2.0, 0.0])
    assert picks.ratio(num, [0.0, 2.0, 0.0], boot) == {"ratio": 6.0 / 2.0 - 1, "interval": None}
    assert picks.ratio(num, [0.0, 0.0, 0.0], boot) == {"ratio": None, "interval": None}


# ---------------------------------------------------------------- the size rule

def rec():
    """A calibration record of the reader bm25-nodes@4: the middle group has 29 questions, one fewer than
    predict.MIN_GROUP, so the rule takes the overall miss rate 0.4 and read size 350 there."""
    return {"reader": study.NODES, "miss_rate": Fraction(2, 5), "reads": [350], "size_groups": [
        {"lo": 0, "hi": 1201, "count": 30, "miss_rate": Fraction(3, 5), "reads": [250]},
        {"lo": 1201, "hi": 4001, "count": 29, "miss_rate": Fraction(9, 10), "reads": [900]},
        {"lo": 4001, "hi": None, "count": 31, "miss_rate": Fraction(17, 20), "reads": [450]}]}


FILES = [800, 1200, 1201, 3000, 4000, 4001, 100000]
USED = [(Fraction(3, 5), 250)] * 2 + [(Fraction(2, 5), 350)] * 3 + [(Fraction(17, 20), 450)] * 2


def test_the_size_group_of_a_file():
    groups = picks.rule_groups(rec())
    # lo <= F < hi: a file of 1,201 tokens is in the second group, one of 4,001 in the last
    assert [picks.group_of(groups, f) for f in (0, 1200, 1201, 4000, 4001, 10 ** 9)] == [0, 0, 1, 1, 2, 2]


def test_a_small_group_takes_the_overall_values():
    assert predict.MIN_GROUP == 30
    groups = picks.rule_groups(rec())
    assert [(g["fallback"], g["miss_rate"], g["read"]) for g in groups] == [
        (False, Fraction(3, 5), 250), (True, Fraction(2, 5), 350), (False, Fraction(17, 20), 450)]


def test_the_size_rule_decides_with_the_session_costs(params):
    groups = picks.rule_groups(rec())
    out = picks.rule_whole(picks.Prices(params, MODEL), 0, groups, params, FILES)
    assert out[SIZE] == [decides_whole(params, f, read, q) for f, (q, read) in zip(FILES, USED)]
    assert out[TOLD] == [decides_whole(params, f, read, told(params, q)) for f, (q, read) in zip(FILES, USED)]
    # break-even miss probabilities: 0.391 (800 tokens, read 250), 0.531 (1200), 0.500 (1201, read 350), 0.761
    # (3000), 0.814 (4000), 0.809 (4001, read 450), 1.001 (100000); told the shares 0.1 and 0.6, p is
    # 0.1 + 0.5 q: 0.4, 0.3 and 0.525 in the three groups
    assert out[SIZE] == [True, True, False, False, False, True, False]
    assert out[TOLD] == [True, False, False, False, False, False, False]
    # with its own values (0.9 and 900 tokens) the small group would start the file of 3,000 tokens whole
    assert decides_whole(params, 3000, 900, Fraction(9, 10)) is True


def test_a_tie_starts_whole(params):
    c = forecast.costs(params, 1200, 250, MODEL)
    q = (c["whole0"] - c["nodes0"]) / (c["nodes1"] - c["nodes0"])  # both starts cost the same in expectation
    assert q == Fraction(2615, 4926) and picks.starts_nodes(c, q) is False

    def decide(miss_rate):
        one = {"miss_rate": miss_rate, "reads": [250],
               "size_groups": [{"lo": 0, "hi": None, "count": 30, "miss_rate": miss_rate, "reads": [250]}]}
        return picks.rule_whole(picks.Prices(params, MODEL), 0, picks.rule_groups(one), params, [1200])[SIZE]
    assert decide(q) == [True]
    assert decide(q - Fraction(1, 10 ** 9)) == [False]
    assert decide(q + Fraction(1, 10 ** 9)) == [True]


@pytest.mark.parametrize("hit, miss", [(0, 1), (1, 0)])
def test_the_rule_told_the_shares_at_their_ends(tmp_path, hit, miss):
    p = forecast.load_params(params_file(tmp_path / "p.json", dict(PARAMS, p_back_hit=float(hit),
                                                                     p_back_miss=float(miss))))[0]
    q = Fraction(3, 10)
    assert picks.follow_up(q, p, False) == q
    assert picks.follow_up(q, p, True) == (q if miss else 1 - q)
    out = picks.rule_whole(picks.Prices(p, MODEL), 0, picks.rule_groups(rec()), p, FILES)
    if miss:  # a miss is always followed by a read, a hit never: the size rule itself
        assert out[TOLD] == out[SIZE] == [True, True, False, False, False, True, False]
    else:  # the other way round: p = 1 - q
        assert out[TOLD] == [decides_whole(p, f, read, 1 - g) for f, (g, read) in zip(FILES, USED)]
        assert out[TOLD] == [True, False, True, False, False, False, False]


def test_the_size_rule_section(params):
    groups = picks.rule_groups(rec())
    whole = picks.rule_whole(picks.Prices(params, MODEL), 0, groups, params, FILES)
    out = picks.size_rule_section(rec(), "ab" * 32, groups, FILES, whole)
    assert (out["calibration_sha256"], out["miss_rate"], out["read"], out["min_group"]) == ("ab" * 32, 0.4, 350.0, 30)
    assert out["groups"] == [
        {"lo": 0, "hi": 1201, "count": 30, "miss_rate": 0.6, "read": 250.0, "fallback": False, "questions": 2,
         "whole": {SIZE: 2, TOLD: 1}},
        {"lo": 1201, "hi": 4001, "count": 29, "miss_rate": 0.4, "read": 350.0, "fallback": True, "questions": 3,
         "whole": {SIZE: 0, TOLD: 0}},
        {"lo": 4001, "hi": None, "count": 31, "miss_rate": 0.85, "read": 450.0, "fallback": False, "questions": 2,
         "whole": {SIZE: 1, TOLD: 0}}]
    assert out["rules"] == {SIZE: {"largest_whole": 4001, "smallest_nodes": 1201},
                            TOLD: {"largest_whole": 800, "smallest_nodes": 1200}}
    ends = picks.size_rule_section(rec(), "ab" * 32, groups, FILES, {SIZE: [False] * 7, TOLD: [True] * 7})["rules"]
    assert ends == {SIZE: {"largest_whole": None, "smallest_nodes": 800},
                    TOLD: {"largest_whole": 100000, "smallest_nodes": None}}


# ---------------------------------------------------------------- break-even

class HandCosts:
    """Hand-made session costs in place of `picks.Prices`."""

    def __init__(self, table):
        self.table = table

    def at(self, context, file_tokens, read):
        assert context == 0
        return self.table[(file_tokens, read)]


def costs(whole0, nodes0, nodes1):
    return {"whole0": Fraction(whole0), "whole1": Fraction(0), "nodes0": Fraction(nodes0), "nodes1": Fraction(nodes1)}


def test_break_even_by_hand():
    table = {(1, 1): costs(10, 7, 17),  # q* = 3 / 10: not above 0.3
             (2, 1): costs(10, 4, 16),  # 1 / 2
             (3, 1): costs(10, 1, 11),  # 9 / 10
             (4, 1): costs(20, 5, 15),  # 3 / 2: nodes stays cheaper even after a miss
             (5, 1): costs(5, 10, 20),  # -1 / 2: whole is cheaper even after a hit
             (6, 1): costs(10, 4, 4),  # nodes1 = nodes0: undefined
             (7, 1): costs(10, 4, 3)}  # nodes1 < nodes0: undefined
    out = picks.break_even(HandCosts(table), list(table), rec(), picks.rule_groups(rec()))
    values = [-0.5, 0.3, 0.5, 0.9, 1.5]
    assert (out["questions"], out["undefined"], out["smallest"], out["largest"]) == (5, 2, -0.5, 1.5)
    assert out["percentiles"] == [{"percentile": k, "value": stats.percentile(values, k / 100)}
                                  for k in (1, 5, 25, 50, 75, 95, 99)]
    assert [x["value"] for x in out["percentiles"][2:5]] == [0.3, 0.5, 0.9]
    assert out["above"] == [{"above": x, "questions": n} for x, n in ((0.3, 3), (0.4, 3), (0.5, 2), (0.6, 2),
                                                                       (0.7, 2), (0.8, 2), (0.9, 1))]
    # the miss rates the groups use: 0.6, 0.4 (the small group's fallback, not its own 0.9) and 0.85
    assert (out["calibration_miss_rate"], out["group_miss_rate_min"], out["group_miss_rate_max"]) == (0.4, 0.4, 0.85)
    nothing = picks.break_even(HandCosts({(6, 1): costs(10, 4, 4)}), [(6, 1)], rec(), picks.rule_groups(rec()))
    assert (nothing["questions"], nothing["undefined"], nothing["smallest"], nothing["largest"]) == (0, 1, None, None)
    assert {x["value"] for x in nothing["percentiles"]} == {None}


def test_break_even_with_the_cost_formulas(params):
    c = forecast.costs(params, 1000, 300, MODEL)
    assert (c["whole0"], c["nodes0"], c["nodes1"]) == (Fraction("3847.85"), Fraction("2892.85"), Fraction("5007.7"))
    out = picks.break_even(picks.Prices(params, MODEL), [(1000, 300)], rec(), picks.rule_groups(rec()))
    # (3847.85 - 2892.85) / (5007.7 - 2892.85) = 955 / 2114.85
    assert out["smallest"] == out["largest"] == float(Fraction(955) / Fraction("2114.85")) == float(Fraction(19100, 42297))
    assert [x["questions"] for x in out["above"]] == [1, 1, 0, 0, 0, 0, 0]  # 0.4516


# ---------------------------------------------------------------- endings and totals

def test_endings_by_hand():
    ended = {"e1": True, "e2": False, "e3": True, "e4": False}
    hit = {"e1": True, "e2": True, "e3": False, "e4": True}
    measured = {"e1": (100.0, 120.0), "e2": (100.0, 60.0), "e3": (200.0, 260.0), "e4": (80.0, 80.0)}
    pairs = list(ended)
    nodes = {q: record(q, N, whole_by_end=ended[q]) for q in pairs}
    older = dict(nodes["e3"], fallback=True)  # an older record: `fallback` says it
    del older["whole_by_end"]
    nodes["e3"] = older
    cost = {(q, arm): measured[q][i] for q in pairs for i, arm in enumerate((W, N))}
    out = picks.endings(pairs, nodes, {q: {"hit": hit[q]} for q in pairs}, cost)
    assert out["groups"] == {
        "whole_by_end": {"pairs": 2, "nodes_cheaper": 0, "mean_nodes": 190.0, "mean_whole": 150.0,
                         "nodes_over_whole": 380 / 300 - 1},
        "not_whole_by_end": {"pairs": 2, "nodes_cheaper": 1, "mean_nodes": 70.0, "mean_whole": 90.0,
                             "nodes_over_whole": 140 / 180 - 1}}
    assert out["offline"] == {"hit": {"whole_by_end": 1, "not_whole_by_end": 2},
                              "miss": {"whole_by_end": 1, "not_whole_by_end": 0}}
    assert out["rates"] == {
        "offline_hit": {"sessions": 3, "whole_by_end": 1, "rate": 1 / 3, "interval": analyse.wilson(1, 3)},
        "offline_miss": {"sessions": 1, "whole_by_end": 1, "rate": 1.0, "interval": analyse.wilson(1, 1)}}


def test_endings_with_an_empty_group():
    pairs = ["e1", "e2"]
    nodes = {q: record(q, N, whole_by_end=False) for q in pairs}
    cost = {("e1", W): 100.0, ("e1", N): 60.0, ("e2", W): 50.0, ("e2", N): 70.0}
    out = picks.endings(pairs, nodes, {q: {"hit": True} for q in pairs}, cost)
    assert out["groups"]["whole_by_end"] == {"pairs": 0, "nodes_cheaper": 0, "mean_nodes": None, "mean_whole": None,
                                             "nodes_over_whole": None}
    assert out["groups"]["not_whole_by_end"] == {"pairs": 2, "nodes_cheaper": 1, "mean_nodes": 65.0,
                                                 "mean_whole": 75.0, "nodes_over_whole": 130 / 150 - 1}
    assert out["offline"]["miss"] == {"whole_by_end": 0, "not_whole_by_end": 0}
    assert out["rates"]["offline_miss"] == {"sessions": 0, "whole_by_end": 0, "rate": None, "interval": None}
    assert out["rates"]["offline_hit"] == {"sessions": 2, "whole_by_end": 0, "rate": 0.0,
                                           "interval": analyse.wilson(0, 2)}


def test_totals_by_hand():
    pred = {"t1": {"M": {W: 110.0, N: 60.0}, "C": {W: 120.0, N: 70.0}},
            "t2": {"M": {W: 190.0, N: 260.0}, "C": {W: 200.0, N: 230.0}}}
    cost = {("t1", W): 100.0, ("t1", N): 80.0, ("t2", W): 200.0, ("t2", N): 200.0}
    out = picks.totals(["t1", "t2"], pred, cost)
    # measured: whole 300, nodes 280; M: whole 300, nodes 320; C: whole 320, nodes 300
    assert out == {"predicted_over_measured": {"M": {W: 0.0, N: 320 / 280 - 1},
                                               "C": {W: 320 / 300 - 1, N: 300 / 280 - 1}},
                   "nodes_over_whole": {"M": 320 / 300 - 1, "C": 300 / 320 - 1, "measured": 280 / 300 - 1}}
    empty = picks.totals([], pred, cost)
    assert empty == {"predicted_over_measured": {m: {W: None, N: None} for m in ("M", "C")},
                     "nodes_over_whole": {"M": None, "C": None, "measured": None}}


# ---------------------------------------------------------------- the forecast

def test_a_larger_context_raises_prefix_read_only(params):
    before = copy.deepcopy(params)
    prices = picks.Prices(params, MODEL)
    for x in (0, 20000, 150000):
        raised = dict(params, prefix_read=params["prefix_read"] + x)
        assert prices.at(x, 1200, 300) == forecast.costs(raised, 1200, 300, MODEL)
    assert params == before
    # each of the two calls of a whole start reads 20,000 more tokens from the cache, at 0.1 units a token
    assert prices.at(20000, 1200, 300)["whole0"] - prices.at(0, 1200, 300)["whole0"] == 4000


def test_the_better_arm_and_its_tie_rule():
    rule = {SIZE: [True, False], TOLD: [False, False]}
    tie = picks.scenario([Fraction(10), Fraction(20)], [Fraction(20), Fraction(10)], rule)
    assert (tie["always_whole"], tie["always_nodes"], tie["nodes_over_whole"], tie["better"]) == (15.0, 15.0, 0.0, W)
    # size rule 10 + 10, told the shares 20 + 10, the best start 10 + 10; over the better total 30
    assert tie[SIZE] == {"mean": 10.0, "over_better": float(Fraction(20, 30) - 1)}
    assert tie[TOLD] == {"mean": 15.0, "over_better": 0.0}
    assert tie[picks.BEST_START] == {"mean": 10.0, "over_better": float(Fraction(20, 30) - 1)}
    nodes = picks.scenario([Fraction(10), Fraction(20)], [Fraction(20), Fraction(9)], rule)
    assert (nodes["better"], nodes[SIZE]["over_better"]) == (N, float(Fraction(19, 29) - 1))


def test_the_measured_scenario_needs_both_rates(params):
    questions = [(1200, 300, True), (3000, 500, False)]
    groups = picks.rule_groups(rec())
    prices = picks.Prices(params, MODEL)
    out = picks.forecast_section(prices, [0, 20000], questions, groups, params, None)
    assert [x["measured"] for x in out] == [None, None] and all(x["main"] for x in out)
    rates = {True: Fraction(1, 3), False: Fraction(1, 2)}
    out = picks.forecast_section(prices, [20000], questions, groups, params, rates)
    raised = dict(params, prefix_read=params["prefix_read"] + 20000)
    hit, miss = forecast.costs(raised, 1200, 300, MODEL), forecast.costs(raised, 3000, 500, MODEL)
    nodes = (Fraction(2, 3) * hit["nodes0"] + Fraction(1, 3) * hit["nodes1"]
             + Fraction(1, 2) * miss["nodes0"] + Fraction(1, 2) * miss["nodes1"])
    assert out[0]["measured"]["always_nodes"] == float(nodes / 2)
    assert out[0]["main"]["always_nodes"] == float((hit["nodes0"] + miss["nodes1"]) / 2)


# ---------------------------------------------------------------- a synthetic study

TABLE = {"test": {
    "q1": {"doc_id": "d1", "file_tokens": 1200, "nodes_tokens": 300, "hit": True, "strict": True},
    "q2": {"doc_id": "d2", "file_tokens": 3000, "nodes_tokens": 500, "hit": False, "strict": False},
    "q3": {"doc_id": "d3", "file_tokens": 4001, "nodes_tokens": 400, "hit": True, "strict": True},
    "q4": {"doc_id": "d1", "file_tokens": 800, "nodes_tokens": 200, "hit": False, "strict": False},
    "q5": {"doc_id": "d4", "file_tokens": 100000, "nodes_tokens": 300, "hit": True, "strict": True}}}
ORDER = ["q3", "q1", "q5", "q2", "q4"]  # the plan's order, not the sorted one
# measured whole, measured nodes, and whether the nodes session had the whole file by the end
UNITS = {"q1": (3800.0, 2900.0, False), "q2": (6000.0, 7000.0, True), "q3": (8000.0, 8000.0, True),
         "q4": (3500.0, 3000.0, False), "q5": (700000.0, 9000.0, False)}
SUMMARY = {"calibration": [
    {"reader": "whole", "miss_rate": 0.0, "reads": [1.0, 2.0]},
    {"reader": study.NODES, "miss_rate": 0.4, "reads": [350.0], "size_groups": [
        {"lo": 0, "hi": 1201, "count": 30, "miss_rate": 0.6, "reads": [250.0], "covered": 200.0},
        {"lo": 1201, "hi": 4001, "count": 29, "miss_rate": 0.9, "reads": [900.0], "covered": 700.0},
        {"lo": 4001, "hi": None, "count": 31, "miss_rate": 0.85, "reads": [450.0], "covered": 400.0}]}],
    "other": {"kept": True}}
# the miss rate and read size of each question's size group, after the fallback
GROUP = {"q1": (Fraction(3, 5), 250), "q2": (Fraction(2, 5), 350), "q3": (Fraction(17, 20), 450),
         "q4": (Fraction(3, 5), 250), "q5": (Fraction(17, 20), 450)}


def study_plan(order):
    sessions = []
    for q in order:
        for arm in (W, N):
            t = TABLE["test"][q]
            sessions.append({"n": len(sessions), "qid": q, "doc_id": t["doc_id"], "arm": arm, "stratum": 0,
                             "file_tokens": t["file_tokens"]})
    plan = {"protocol": "cc-1", "kind": "main", "seed": 1, "dataset": "qasper", "split": "test", "model": MODEL,
            "thresholds": [0, 0], "sessions": sessions}
    plans.validate(plan)
    return plan


def rows(manifest_sha, order=ORDER, units=UNITS):
    out = []
    for q in order:
        whole, nodes, ended = units[q]
        out.append(record(q, W, units=whole, first_read={"whole": True, "hit": True}, f1_final=0.5,
                          whole_by_end=True, manifest_sha256=manifest_sha))
        out.append(record(q, N, units=nodes, first_read={"whole": False, "hit": TABLE["test"][q]["hit"]},
                          f1_final=0.5, whole_by_end=ended, manifest_sha256=manifest_sha))
    return out


def make_study(tmp_path, capsys, order=ORDER, units=UNITS):
    """The files of a study of `order`: plan, parameters, predictions of `cc predict`, export and the summary
    of an offline run."""
    plan_path = tmp_path / "main.plan"
    plan_path.write_text(plans.dumps(study_plan(order)), encoding="utf-8")
    offline = table_file(tmp_path / "offline.jsonl", TABLE)
    params = params_file(tmp_path / "params.json")
    pred = tmp_path / "pred"
    assert cli.main(["predict", "--plan", str(plan_path), "--offline", str(offline), "--params", str(params),
                     "--out", str(pred)]) == 0
    capsys.readouterr()
    calibration = tmp_path / "confirm_summary.json"
    calibration.write_text(json.dumps(SUMMARY, indent=1), encoding="utf-8")
    export = write_export(tmp_path / "main.jsonl", rows(sha(pred / "manifest.json"), order, units))
    return {"plan": plan_path, "params": params, "pred": pred, "calibration": calibration, "export": export,
            "order": order}


def argv(s, out, *extra):
    return ["picks", "--export", s["export"], "--plan", s["plan"], "--predictions", s["pred"], "--params",
            s["params"], "--calibration", s["calibration"], "--out", out, "--resamples", 40, *extra]


def inputs(s):
    """The arguments of `picks.picks` before the contexts, read as the command reads them."""
    plan = plans.load(s["plan"])
    records = forecast.read_exports([s["export"]])[0]
    pred, manifest = forecast.verify_predictions(plan, s["pred"], own_variant=True)[1:]
    params, params_sha = forecast.load_params(s["params"])
    summary, calibration_sha = picks.load_calibration(s["calibration"])
    return records, plan, pred, manifest, params, params_sha, summary, calibration_sha


def refused(capsys, s, out, *extra):
    """Run the command, which must refuse with one line on stderr and write nothing; returns that line."""
    code, printed, err = call(capsys, *argv(s, out, *extra))
    assert (code, printed, err.count("\n")) == (2, "", 1), err
    assert not Path(out).exists()
    return err


def test_the_command_end_to_end(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    out = tmp_path / "picks"
    code, printed, err = call(capsys, *argv(s, out, "--context", "50000", "0", "--seed", "3"))
    assert (code, err) == (0, ""), err
    assert printed.splitlines() == [
        f"{out / 'picks.json'}: sha256 {sha(out / 'picks.json')}; {out / 'picks.md'}: sha256 {sha(out / 'picks.md')}",
        "complete pairs 5 of 5, ties 1; right in pairs: the constant guess nodes 3, M 3, C 2",
        "mean measured cost per pair: always whole 144260.00, always nodes 5980.00, size rule 6260.00, "
        "hindsight 5780.00"]
    text = (out / "picks.json").read_text(encoding="ascii")
    data = json.loads(text)
    assert text == json.dumps(data, indent=1, sort_keys=True) + "\n"
    result = picks.picks(*inputs(s), [0, 50000], 40, 3)
    result.update(export_sha256=[sha(s["export"])], manifest_sha256=sha(s["pred"] / "manifest.json"))
    assert data == json.loads(json.dumps(analyse.rounded(result)))
    assert (data["kind"], data["model"], data["profile"], data["instructions"]) == ("main", MODEL, "haiku-5.5",
                                                                                   "neutral")
    assert data["plan_sha256"] == plans.plan_hash(plans.load(s["plan"]))
    assert (data["params_sha256"], data["calibration_sha256"]) == (sha(s["params"]), sha(s["calibration"]))
    assert (data["resamples"], data["seed"], data["contexts"]) == (40, 3, [0, 50000])
    assert data["checks"]["predicted_values"] == 20 and data["checks"]["forecast_at_0"]["equal"] is True
    assert data["pairs"] == {"planned": 5, "complete": 5, "documents": 4, "ties": 1}
    assert [x["name"] for x in data["picks"]] == list(picks.PICKS)
    # whole up to 800 tokens costs 500 more than always nodes, up to 1,200 1,400 more, up to 3,000 or 4,001 400 more
    assert data["picks"][-1]["threshold"] == 0
    hindsight = data["picks"][picks.PICKS.index("hindsight")]
    assert hindsight["against_nodes"]["ratio"] == round(28900 / 29900 - 1, 6)
    sizes = data["size_rule"]
    assert [(g["questions"], g["fallback"], g["whole"][SIZE], g["whole"][TOLD]) for g in sizes["groups"]] == [
        (2, False, 2, 1), (1, True, 0, 0), (2, False, 1, 0)]
    assert sizes["rules"][SIZE] == {"largest_whole": 4001, "smallest_nodes": 3000}
    assert [x["context"] for x in data["forecast"]] == [0, 50000]
    md = (out / "picks.md").read_text(encoding="ascii")
    assert md.startswith(f"# Picks of the main plan {data['plan_sha256']}\n")
    opening = ("Every analysis in this file was chosen after the sessions ran and their results were known, and "
               "every number in it was computed afterwards; none of them has a bar or a verdict. The predictions M "
               "and C had been made before the sessions ran. The best constant guess is chosen on the same pairs it "
               "is judged on. A pick decides only how a session starts: in both arms the agent was free to read "
               "more. Every cost is the cost of a whole session, every call included. A percentage with a sign "
               "compares two totals of such costs, the first over the second, minus 1; a percentage without a sign "
               "is a share, a rate or a probability.")
    assert f"\n\n{opening}\n\n" in md  # one paragraph
    for words in ("No sessions are involved here",):
        assert words in " ".join(md.split()), words
    assert [line for line in md.splitlines() if line.startswith("#")][1:] == [
        "## Pairs", "## A constant guess against the predictions", "## Picks",
        "## The size rule of the offline test, replayed with the session costs",
        "## The miss probability at which both starts cost the same", "## How the nodes sessions ended",
        "## Totals", "## The cost formulas with more context"]
    assert "| 5 | 5 | 4 | 1 |" in md and "| guess nodes | 5 | 0 | 0 | 3 | 60.00% | " in md
    assert "| hindsight | 2 | 5780.00 | 4 | -3.3" in md  # 28,900 over always nodes 29,900, minus 1
    assert "| 1201 | 4001 | 29 | 40.00% | 350.00 | yes | 1 | 0 | 0 |" in md
    for word in ("saves", "saving", "\u2013", "\u2014"):
        assert word not in md


def test_a_second_run_writes_the_same_bytes(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    for name in ("one", "two"):
        code, printed, err = call(capsys, *argv(s, tmp_path / name))
        assert (code, err) == (0, ""), err
    for name in (picks.PICKS_JSON, picks.PICKS_MD):
        assert (tmp_path / "one" / name).read_bytes() == (tmp_path / "two" / name).read_bytes()


def test_intervals_resample_the_documents_in_the_plans_order(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    args = inputs(s)
    pred = args[2]
    out = picks.picks(*args, [0], 60, 11)
    cost = {(q, arm): UNITS[q][i] for q in ORDER for i, arm in enumerate((W, N))}

    def cheaper(q):
        d = cost[(q, W)] - cost[(q, N)]
        return N if d > 0 else W if d < 0 else None

    def intervals(order):
        """Every share and mean-difference interval of the guesses and every ratio interval of six picks, from
        a resampling plan over the documents of the pairs in `order`."""
        boot = stats.Bootstrap(len(order), [TABLE["test"][q]["doc_id"] for q in order], 60, 11)
        right = {arm: [float(cheaper(q) == arm) for q in order] for arm in (W, N)}
        found = [list(boot.mean_ci(right[arm])[1:]) for arm in (W, N)]
        for m in ("M", "C"):
            called = [N if pred[q][m][W] > pred[q][m][N] else W if pred[q][m][W] < pred[q][m][N] else None
                      for q in order]
            hits = [float(a is not None and a == cheaper(q)) for a, q in zip(called, order)]
            found.append(list(boot.mean_ci(hits)[1:]))
            found.append(list(boot.mean_ci([h - b for h, b in zip(hits, right[N])])[1:]))  # nodes is the best
        arms = {"always whole": [W] * 5, "always nodes": [N] * 5,
                "hindsight": [N if cheaper(q) == N else W for q in order],
                "follows M": [N if pred[q]["M"][N] < pred[q]["M"][W] else W for q in order],
                "whole up to 1,200": [W if TABLE["test"][q]["file_tokens"] <= 1200 else N for q in order],
                "whole up to 4,000": [W if TABLE["test"][q]["file_tokens"] <= 4000 else N for q in order]}
        series = {name: [cost[(q, a)] for q, a in zip(order, arms[name])] for name in arms}
        for name in arms:
            for other in ("always nodes", "always whole", "hindsight"):
                resampled = boot.resampled_ratios(series[name], series[other])
                found.append([stats.percentile(resampled, 0.025) - 1, stats.percentile(resampled, 0.975) - 1])
        return found
    g = out["guess"]
    got = [g["arms"][W]["interval"], g["arms"][N]["interval"]]
    for m in ("M", "C"):
        got += [g["predictions"][m]["interval"], g["predictions"][m]["minus_best_interval"]]
    by_name = {x["name"]: x for x in out["picks"]}
    for name in ("always whole", "always nodes", "hindsight", "follows M", "whole up to 1,200", "whole up to 4,000"):
        got += [by_name[name][key]["interval"] for key in ("against_nodes", "against_whole", "over_hindsight")]
    assert g["best"] == N and got == intervals(ORDER)
    assert ORDER != sorted(ORDER) and got != intervals(sorted(ORDER))


def test_the_forecast_from_the_cost_formulas(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    args = inputs(s)
    pred, params = args[2], args[4]
    out = picks.picks(*args, [50000, 0], 40, 7)
    assert out["contexts"] == [0, 50000]
    # offline hits q1, q3 and q5, of which q3's nodes session had the whole file by the end; misses q2 (it had)
    # and q4 (it had not)
    rates = {True: Fraction(1, 3), False: Fraction(1, 2)}
    assert out["endings"]["rates"]["offline_hit"]["rate"] == 1 / 3
    for entry in out["forecast"]:
        x = entry["context"]
        raised = dict(params, prefix_read=params["prefix_read"] + x)
        assert entry["prefix_read"] == float(params["prefix_read"] + x)
        whole, main, measured, size, tell = [], [], [], [], []
        for q in ORDER:
            t = TABLE["test"][q]
            own = forecast.costs(raised, t["file_tokens"], t["nodes_tokens"], MODEL)
            r = rates[t["hit"]]
            whole.append(own["whole0"])
            main.append(own["nodes0"] if t["hit"] else own["nodes1"])
            measured.append((1 - r) * own["nodes0"] + r * own["nodes1"])
            g, read = GROUP[q]
            size.append(decides_whole(raised, t["file_tokens"], read, g))
            tell.append(decides_whole(raised, t["file_tokens"], read, told(params, g)))
        assert entry["whole_starts"] == {SIZE: sum(size), TOLD: sum(tell)}
        for name, nodes in (("main", main), ("measured", measured)):
            got, n, low = entry[name], len(whole), min(sum(whole), sum(nodes))
            assert (got["always_whole"], got["always_nodes"]) == (float(sum(whole) / n), float(sum(nodes) / n))
            assert got["nodes_over_whole"] == float(sum(nodes) / sum(whole) - 1)
            assert got["better"] == (N if sum(nodes) < sum(whole) else W)
            for rule, flags in ((SIZE, size), (TOLD, tell)):
                total = sum(w if f else c for w, c, f in zip(whole, nodes, flags))
                assert got[rule] == {"mean": float(total / n), "over_better": float(total / low - 1)}
            total = sum(min(w, c) for w, c in zip(whole, nodes))
            assert got[picks.BEST_START] == {"mean": float(total / n), "over_better": float(total / low - 1)}
    # at the context 0 the scenario main reproduces the M predictions
    check = out["checks"]["forecast_at_0"]
    mean_m = {arm: math.fsum(pred[q]["M"][arm] for q in ORDER) / 5 for arm in (W, N)}
    assert check == {W: {"forecast": mean_m[W], "M": mean_m[W]}, N: {"forecast": mean_m[N], "M": mean_m[N]},
                     "equal": True}
    zero = out["forecast"][0]["main"]
    assert (zero["always_whole"], zero["always_nodes"]) == (pytest.approx(mean_m[W], abs=0.005),
                                                           pytest.approx(mean_m[N], abs=0.005))


def test_without_an_offline_miss_the_measured_scenario_is_null(tmp_path, capsys):
    s = make_study(tmp_path, capsys, order=["q3", "q1", "q5"])
    out = tmp_path / "picks"
    code, printed, err = call(capsys, *argv(s, out, "--context", "0", "20000"))
    assert (code, err) == (0, ""), err
    data = json.loads((out / "picks.json").read_text(encoding="ascii"))
    assert data["endings"]["rates"]["offline_miss"] == {"sessions": 0, "whole_by_end": 0, "rate": None,
                                                        "interval": None}
    assert [x["measured"] for x in data["forecast"]] == [None, None]
    assert all(x["main"]["always_whole"] > 0 for x in data["forecast"])
    md = (out / "picks.md").read_text(encoding="ascii")
    assert "| 20000 | measured | " + "n/a | " * 10 in md


def test_the_help_of_the_command(capsys):
    with pytest.raises(SystemExit) as done:
        cli.main(["picks", "--help"])
    assert done.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    for words in ("--export FILE [FILE ...]", "--plan PLAN", "--predictions DIR", "--params FILE",
                  "--calibration FILE", "--out DIR", "--context N [N ...]", "(default: 0 20000 50000 100000 150000)",
                  "--resamples RESAMPLES", "--seed SEED", "--allow-stand-in", "confirm_summary.json"):
        assert words in text, words
    with pytest.raises(SystemExit) as done:
        cli.main(["--help"])
    assert done.value.code == 0 and "analyse,picks,review}" in capsys.readouterr().out


# ---------------------------------------------------------------- refusals

@pytest.mark.parametrize("name", [picks.PICKS_JSON, picks.PICKS_MD])
def test_existing_output_is_never_overwritten(tmp_path, capsys, name):
    s = make_study(tmp_path, capsys)
    out = tmp_path / "picks"
    out.mkdir()
    (out / name).write_text("keep\n", encoding="utf-8")
    for given in (s, dict(s, plan=tmp_path / "missing.plan")):  # checked before anything is read
        code, printed, err = call(capsys, *argv(given, out))
        assert (code, printed) == (2, "") and err.startswith("excerptbench cc picks: error: ")
        assert err.endswith(f"{name} exists; a file is never overwritten, choose another --out\n")
    assert [p.name for p in out.iterdir()] == [name] and (out / name).read_text(encoding="utf-8") == "keep\n"
    with pytest.raises(InputError, match=f"{name} exists"):
        picks.write(picks.picks(*inputs(s), [0], 20, 1), out)


def test_a_context_given_twice_is_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    err = refused(capsys, s, tmp_path / "out", "--context", "50000", "0", "50000")
    assert "--context gives 50000 twice; the contexts must differ" in err
    assert picks.contexts([150000, 0, 20000]) == [0, 20000, 150000]
    with pytest.raises(picks.PicksError, match="gives 0 twice"):
        picks.contexts([0, 20000, 0])


@pytest.mark.parametrize("text", ["-1", "1.5", "1e3", "+5", "x", "1000000000000000"])
def test_a_context_that_is_not_a_count_of_at_most_15_digits_is_refused(tmp_path, capsys, text):
    s = make_study(tmp_path, capsys)
    err = refused(capsys, s, tmp_path / "out", "--context", "0", text)
    assert f"expected a non-negative integer of at most 15 digits, not {text!r}" in err


@pytest.mark.parametrize("value", [-1, 10 ** 15, True, 1.0, "5"])
def test_contexts_are_counts_of_at_most_15_digits(value):
    assert picks.contexts([10 ** 15 - 1]) == [10 ** 15 - 1]
    with pytest.raises(picks.PicksError, match="at most 15 digits"):
        picks.contexts([0, value])


def test_a_context_that_takes_prefix_read_to_the_limit_is_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    x = forecast.LIMIT - 3268  # prefix_read is 3268
    err = refused(capsys, s, tmp_path / "out", "--context", "0", str(x))
    assert f"the context {x} raises prefix_read (3268.0) to {float(forecast.LIMIT)}, which is not below" in err
    code, printed, err = call(capsys, *argv(s, tmp_path / "below", "--context", str(x - 1)))
    assert (code, err) == (0, ""), err


def test_parameters_of_another_model_are_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    other = params_file(tmp_path / "other.json", dict(PARAMS, model="claude-other"))
    err = refused(capsys, dict(s, params=other), tmp_path / "out")
    assert f"the parameters are for claude-other, the plan runs {MODEL}" in err


def predictions_copy(s, name, line=None, manifest=None):
    """The study's predictions in a new directory, with `line` applied to the lines and `manifest` to the
    manifest, and an export whose records were run with the copy's manifest."""
    source, directory = s["pred"], s["pred"].parent / name
    directory.mkdir()
    lines = [json.loads(x) for x in (source / forecast.PREDICTIONS).read_text(encoding="utf-8").splitlines()]
    if line:
        line(lines)
    text = "".join(study.compact(x) + "\n" for x in lines)
    (directory / forecast.PREDICTIONS).write_text(text, encoding="utf-8")
    data = json.loads((source / forecast.MANIFEST).read_text(encoding="ascii"))
    data["predictions_sha256"] = hashlib.sha256(text.encode("utf-8")).hexdigest()
    if manifest:
        manifest(data)
    (directory / forecast.MANIFEST).write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="ascii")
    export = write_export(directory.parent / f"{name}.jsonl", rows(sha(directory / forecast.MANIFEST), s["order"]))
    return dict(s, pred=directory, export=export)


def test_a_manifest_without_params_sha256_is_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    old = predictions_copy(s, "old", manifest=lambda m: m.pop("params_sha256"))
    err = refused(capsys, old, tmp_path / "out")
    assert "the predictions' manifest has no params_sha256" in err


def test_parameters_other_than_those_of_the_predictions_are_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    same = tmp_path / "same.json"
    same.write_text(json.dumps(PARAMS) + "\n", encoding="utf-8")  # the same values in other bytes
    err = refused(capsys, dict(s, params=same), tmp_path / "out")
    assert (f"the parameters file has the SHA-256 {sha(same)[:12]}; the predictions were made from the parameters "
            f"with the SHA-256 {sha(s['params'])[:12]}") in err


def test_predictions_the_parameters_do_not_give_are_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)

    def change(lines):
        line = next(x for x in lines if x["qid"] == "q2")
        assert line["C"]["whole"] == 7021.54  # 0.75 * 6672.85 + 0.25 * 8067.6, rounded half up to 2 decimals
        line["C"]["whole"] = 7021.55
    err = refused(capsys, predictions_copy(s, "other", line=change), tmp_path / "out")
    assert ("question q2: the parameters give C whole 7021.54, the predictions file 7021.55; the predictions were "
            "not made from these parameters") in err


@pytest.mark.parametrize("key, value", [("file_tokens", None), ("nodes_tokens", 300.5), ("nodes_tokens", -1)])
def test_a_prediction_without_its_sizes_is_refused(tmp_path, capsys, key, value):
    s = make_study(tmp_path, capsys)

    def change(lines):
        line = next(x for x in lines if x["qid"] == "q1")
        if value is None:
            del line[key]
        else:
            line[key] = value
    err = refused(capsys, predictions_copy(s, "other", line=change), tmp_path / "out")
    assert f"the prediction of question q1 has no {key} as a count (a non-negative integer)" in err


def nodes_of(summary):
    return next(r for r in summary["calibration"] if r.get("reader") == study.NODES)


def group(i, **change):
    return lambda d: nodes_of(d)["size_groups"][i].update(change)


CALIBRATION = "the calibration summary"
OF_NODES = f"{CALIBRATION}: the record of {study.NODES}"
CALIBRATION_PROBLEMS = [
    ("no list", lambda d: d.pop("calibration"), f"{CALIBRATION} has no list calibration"),
    ("not a list", lambda d: d.update(calibration={"reader": study.NODES}), f"{CALIBRATION} has no list calibration"),
    ("no record", lambda d: nodes_of(d).update(reader="bm25-nodes@8"),
     f"{CALIBRATION}: the list calibration holds 0 records of the reader {study.NODES}; exactly one is needed"),
    ("two records", lambda d: d["calibration"].append(copy.deepcopy(nodes_of(d))),
     f"{CALIBRATION}: the list calibration holds 2 records of the reader {study.NODES}; exactly one is needed"),
    ("miss rate above 1", lambda d: nodes_of(d).update(miss_rate=1.5), f"{OF_NODES}: miss_rate must be a number from 0 to 1"),
    ("miss rate missing", lambda d: nodes_of(d).pop("miss_rate"), f"{OF_NODES}: miss_rate must be a number from 0 to 1"),
    ("two reads", lambda d: nodes_of(d).update(reads=[350.0, 20.0]),
     f"{OF_NODES}: reads must be a list of exactly one positive number below 10^15 in magnitude (the reader makes "
     f"one call)"),
    ("a read of 0", lambda d: nodes_of(d).update(reads=[0]), f"{OF_NODES}: reads must be a list of exactly one"),
    ("no groups", lambda d: nodes_of(d).update(size_groups=[]), f"{OF_NODES}: size_groups must be a non-empty list"),
    ("groups missing", lambda d: nodes_of(d).pop("size_groups"), f"{OF_NODES}: size_groups must be a non-empty list"),
    ("a group that is not an object", lambda d: nodes_of(d)["size_groups"].__setitem__(1, [1201, 4001]),
     f"{OF_NODES}: size group 1 must be an object"),
    ("a group without count", lambda d: nodes_of(d)["size_groups"][1].pop("count"),
     f"{OF_NODES}: size group 1 has no count"),
    ("lo not a number", group(1, lo="1201"),
     f"{OF_NODES}: size group 1: lo must be a number below 10^15 in magnitude"),
    ("the last hi given", group(2, hi=200000), f"{OF_NODES}: size group 2 is the last; its hi must be null"),
    ("an inner hi null", group(1, hi=None),
     f"{OF_NODES}: size group 1: hi must be a number below 10^15 in magnitude; only the last"),
    ("a negative count", group(0, count=-1), f"{OF_NODES}: size group 0: count must be a non-negative integer"),
    ("a count that is not an integer", group(0, count=30.5), f"{OF_NODES}: size group 0: count must be"),
    ("a small group without the key reads", lambda d: nodes_of(d)["size_groups"][1].pop("reads"),
     f"{OF_NODES}: size group 1 has no reads"),
    ("a group miss rate below 0", group(0, miss_rate=-0.1), f"{OF_NODES}: size group 0: miss_rate must be a number"),
    ("a full group with a null miss rate", group(0, miss_rate=None),
     f"{OF_NODES}: size group 0: miss_rate must be a number from 0 to 1 (the group has 30 calibration questions, "
     f"at least 30)"),
    ("a full group without reads", group(2, reads=[]),
     f"{OF_NODES}: size group 2: reads must be a list of exactly one positive number below 10^15 in magnitude (the "
     f"group has 31 calibration questions, at least 30)"),
    ("a group with two reads", group(2, reads=[450.0, 10.0]),
     f"{OF_NODES}: size group 2: reads must be a list of exactly one positive number"),
    ("the first lo not 0", group(0, lo=1), f"{OF_NODES}: size group 0: lo must be 0"),
    ("a gap", group(1, lo=1300), f"{OF_NODES}: size group 1: lo 1300 is not the hi 1201 of the group before; the "
                                 f"groups must be contiguous"),
    ("a group that does not increase", group(1, hi=1000), f"{OF_NODES}: size group 1: hi 1000 must be above lo 1201"),
]


@pytest.mark.parametrize("name, change, words", CALIBRATION_PROBLEMS, ids=[p[0] for p in CALIBRATION_PROBLEMS])
def test_a_calibration_that_is_not_as_the_rule_needs_is_refused(tmp_path, capsys, name, change, words):
    s = make_study(tmp_path, capsys)
    summary = copy.deepcopy(SUMMARY)
    change(summary)
    s["calibration"].write_text(json.dumps(summary), encoding="utf-8")
    assert words in refused(capsys, s, tmp_path / "out")


@pytest.mark.parametrize("count", [0, 29], ids=["an empty group", "a small group"])
def test_a_small_group_in_the_middle_needs_no_miss_rate_and_no_reads(tmp_path, capsys, count):
    # the offline run writes a null miss rate and no reads for a group without calibration questions; a group
    # of fewer than predict.MIN_GROUP uses the record's overall values, so its own are never read
    s = make_study(tmp_path, capsys)
    summary = copy.deepcopy(SUMMARY)
    group(1, count=count, miss_rate=None, reads=[])(summary)
    s["calibration"].write_text(json.dumps(summary), encoding="utf-8")
    out = tmp_path / "picks"
    code, printed, err = call(capsys, *argv(s, out, "--context", "0"))
    assert (code, err) == (0, ""), err
    data = json.loads((out / picks.PICKS_JSON).read_text(encoding="ascii"))
    middle = data["size_rule"]["groups"][1]
    assert (middle["count"], middle["fallback"], middle["miss_rate"], middle["read"]) == (count, True, 0.4, 350.0)
    assert [g["fallback"] for g in data["size_rule"]["groups"]] == [False, True, False]
    assert data["break_even"]["group_miss_rate_min"] == 0.4  # the overall miss rate, not a null one
    md = (out / picks.PICKS_MD).read_text(encoding="ascii")
    assert f"| 1201 | 4001 | {count} | 40.00% | 350.00 | yes | 1 | 0 | 0 |" in md
    # the same decisions as with the group's own values, which the fallback never uses
    own = dict(s, calibration=make_summary(tmp_path, count))
    code, printed, err = call(capsys, *argv(own, tmp_path / "own", "--context", "0"))
    assert (code, err) == (0, ""), err
    kept = json.loads((tmp_path / "own" / picks.PICKS_JSON).read_text(encoding="ascii"))

    def without_sha(d):
        return dict(d, calibration_sha256=None, size_rule=dict(d["size_rule"], calibration_sha256=None))
    assert without_sha(data) == without_sha(kept)


def make_summary(tmp_path, count):
    """The study's calibration summary with `count` calibration questions in the middle group, its own values
    kept."""
    summary = copy.deepcopy(SUMMARY)
    group(1, count=count)(summary)
    path = tmp_path / f"summary_{count}.json"
    path.write_text(json.dumps(summary), encoding="utf-8")
    return path


@pytest.mark.parametrize("text, words", [(None, "cannot read the calibration"),
                                         ("[]", f"{CALIBRATION} has no list calibration"),
                                         ('{"calibration": NaN}', "not the summary of an offline run"),
                                         ("{", "not the summary of an offline run")])
def test_a_calibration_file_that_cannot_be_read_is_refused(tmp_path, capsys, text, words):
    s = make_study(tmp_path, capsys)
    s["calibration"].unlink()
    if text is not None:
        s["calibration"].write_text(text, encoding="utf-8")
    assert words in refused(capsys, s, tmp_path / "out")


def test_a_plan_without_a_complete_pair_is_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    failed = [dict(r, status="error") if r["arm"] == N else r for r in rows(sha(s["pred"] / "manifest.json"))]
    s = dict(s, export=write_export(tmp_path / "failed.jsonl", failed))
    err = refused(capsys, s, tmp_path / "out")
    assert "none of the plan's 5 pairs is complete (both sessions usable); there is nothing to pick from" in err


def test_a_value_that_is_not_finite_writes_nothing(tmp_path, capsys):
    tiny = {q: (1e-320, 1e-320, ended) for q, (_, _, ended) in UNITS.items()}
    s = make_study(tmp_path, capsys, units=tiny)  # predicted over measured costs overflows
    result = picks.picks(*inputs(s), [0], 20, 1)
    assert result["totals"]["predicted_over_measured"]["M"][W] == math.inf
    with pytest.raises(picks.PicksError, match="a value is not a finite number; nothing was written"):
        picks.write(result, tmp_path / "a")
    assert not (tmp_path / "a").exists()
    assert "a value is not a finite number; nothing was written" in refused(capsys, s, tmp_path / "out")


def test_a_forecast_unlike_the_m_predictions_at_the_context_0_is_refused(tmp_path, capsys, monkeypatch):
    s = make_study(tmp_path, capsys)
    real = picks.starts

    def dearer(prices, context, questions, rates):
        return [(w, n + Fraction(1, 100), m) for w, n, m in real(prices, context, questions, rates)]
    monkeypatch.setattr(picks, "starts", dearer)
    err = refused(capsys, s, tmp_path / "out")
    assert "at the context 0 the forecast's mean costs" in err and "are not the means of the M predictions" in err
    assert err.endswith("; nothing was written\n")


# ---------------------------------------------------------------- every cell of the report

def numbered(data):
    """`data` with each number replaced by one that no other number has: the n-th number met (keys sorted, lists
    in order) becomes n if it is an integer and n + 0.25 if not. Booleans, strings and nulls stay as they are."""
    count = [0]

    def walk(x):
        if x is None or isinstance(x, (bool, str)):
            return x
        if isinstance(x, (int, float)):
            count[0] += 1
            return count[0] if isinstance(x, int) else count[0] + 0.25
        if isinstance(x, list):
            return [walk(v) for v in x]
        return {k: walk(x[k]) for k in sorted(x)}
    return walk(data)


def percent(value, sign=False):
    """A value as the report shows a percentage: two decimals, with its sign where asked, or n/a."""
    if value is None:
        return "n/a"
    return f"{100 * value:+.2f}%" if sign else f"{100 * value:.2f}%"


def percents(pair, sign=False):
    return "n/a" if pair is None else f"{percent(pair[0], sign)} to {percent(pair[1], sign)}"


def points(value):
    """A difference of two shares as the report shows it: percentage points with a sign and two decimals."""
    return "n/a" if value is None else f"{100 * value:+.2f}"


def points_pair(pair):
    return "n/a" if pair is None else f"{points(pair[0])} to {points(pair[1])}"


def two(value):
    return "n/a" if value is None else f"{value:.2f}"


def size_text(value):
    return "none" if value is None else str(value)


def table(md, header):
    """The rows of the report's table whose header line starts with `header`, each a list of its cells."""
    lines = md.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(header))
    assert set(lines[start + 1]) <= set("|-")
    out = []
    for line in lines[start + 2:]:
        if not line.startswith("|"):
            break
        out.append([cell.strip() for cell in line.strip()[1:-1].split("|")])
    return out


def test_every_cell_of_the_report_shows_its_own_value(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    d = numbered(json.loads(json.dumps(analyse.rounded(picks.picks(*inputs(s), [0, 50000], 40, 3)))))
    md = picks.markdown(d)
    text = " ".join(md.split())
    assert md.startswith(f"# Picks of the {d['kind']} plan {d['plan_sha256']}\n")
    assert (f"Model {d['model']} (profile {d['profile']}), instructions {d['instructions']}, {d['resamples']} "
            f"bootstrap resamples over documents with the seed {d['seed']}.") in text
    assert (f"The cost formulas give all {d['checks']['predicted_values']} values of M and C in the predictions "
            f"file;") in text
    p, g = d["pairs"], d["guess"]
    assert table(md, "| planned pairs |") == [[str(p[k]) for k in ("planned", "complete", "documents", "ties")]]
    assert f"(whole on equal counts): {g['best']}." in text
    n = p["complete"]
    rows = [[f"guess {arm}", str(n if arm == N else 0), str(n if arm == W else 0), "0", str(g["arms"][arm]["right"]),
             percent(g["arms"][arm]["share"]), percents(g["arms"][arm]["interval"])] + ["n/a"] * 5 for arm in (W, N)]
    for m in ("M", "C"):
        x = g["predictions"][m]
        rows.append([m, str(x["calls"][N]), str(x["calls"][W]), str(x["calls"]["neither"]), str(x["right"]),
                     percent(x["share"]), percents(x["interval"]), points(x["minus_best"]),
                     points_pair(x["minus_best_interval"]), str(x["differs"]["pairs"]),
                     str(x["differs"]["prediction_right"]), str(x["differs"]["best_right"])])
    assert table(md, "| guess or prediction |") == rows
    header = next(line for line in md.splitlines() if line.startswith("| guess or prediction |"))
    assert [cell.strip() for cell in header.strip()[1:-1].split("|")][7:10] == [
        "right minus best guess right, points", "95% interval, points", "does not call the best guess's arm"]
    assert [line for line in md.splitlines() if "points" in line] == [header]  # nothing else is in points
    threshold = d["picks"][picks.PICKS.index(picks.BEST_THRESHOLD)]["threshold"]
    assert f"The best threshold in hindsight, chosen on these pairs, is {threshold} tokens." in text
    assert table(md, "| pick | whole starts |") == [
        [x["name"], str(x["whole"]), two(x["mean"]), str(x["cheaper_arm"])]
        + [cell for key in ("against_nodes", "against_whole", "over_hindsight")
           for cell in (percent(x[key]["ratio"], True), percents(x[key]["interval"], True))] for x in d["picks"]]
    sr = d["size_rule"]
    assert (f"Calibration {sr['calibration_sha256']}: miss rate {percent(sr['miss_rate'])} and read size "
            f"{two(sr['read'])} tokens overall; a group of fewer than {sr['min_group']} calibration questions uses "
            f"these (fallback).") in text
    assert table(md, "| lo | hi |") == [
        [str(x["lo"]), size_text(x["hi"]), str(x["count"]), percent(x["miss_rate"]), two(x["read"]),
         "yes" if x["fallback"] else "no", str(x["questions"]), str(x["whole"][SIZE]), str(x["whole"][TOLD])]
        for x in sr["groups"]]
    for rule in picks.RULES:
        e = sr["rules"][rule]
        assert (f"{rule.capitalize()}: the largest file it starts whole has {size_text(e['largest_whole'])} "
                f"tokens, the smallest it starts from nodes {size_text(e['smallest_nodes'])}.") in text
    be = d["break_even"]
    assert f"{be['undefined']} questions have nodes1 <= nodes0 and no such value." in text
    assert table(md, "| measure | value |") == (
        [["questions with a value", str(be["questions"])], ["smallest", percent(be["smallest"])]]
        + [[f"percentile {x['percentile']}", percent(x["value"])] for x in be["percentiles"]]
        + [["largest", percent(be["largest"])]]
        + [[f"questions above {percent(x['above'])}", str(x["questions"])] for x in be["above"]]
        + [["calibration miss rate, overall", percent(be["calibration_miss_rate"])],
           ["smallest miss rate a group uses", percent(be["group_miss_rate_min"])],
           ["largest miss rate a group uses", percent(be["group_miss_rate_max"])]])
    en = d["endings"]
    rows = []
    for name, words in (("whole_by_end", "whole file by the end"), ("not_whole_by_end", "not the whole file")):
        x = en["groups"][name]
        rows.append([words, str(x["pairs"]), str(x["nodes_cheaper"]), two(x["mean_nodes"]), two(x["mean_whole"]),
                     percent(x["nodes_over_whole"], True), str(en["offline"]["hit"][name]),
                     str(en["offline"]["miss"][name])])
    assert table(md, "| nodes session |") == rows
    hit, miss = en["rates"]["offline_hit"], en["rates"]["offline_miss"]
    assert (f"After an offline hit, {hit['whole_by_end']} of {hit['sessions']} nodes sessions had the whole file "
            f"by the end ({percent(hit['rate'])}, Wilson 95% {percents(hit['interval'])}); after an offline miss, "
            f"{miss['whole_by_end']} of {miss['sessions']} nodes sessions had the whole file by the end "
            f"({percent(miss['rate'])}, Wilson 95% {percents(miss['interval'])}).") in text
    to = d["totals"]
    assert table(md, "| prediction |") == [
        [m, percent(to["predicted_over_measured"][m][W], True), percent(to["predicted_over_measured"][m][N], True),
         percent(to["nodes_over_whole"][m], True)] for m in ("M", "C")] + [
        ["measured", "n/a", "n/a", percent(to["nodes_over_whole"]["measured"], True)]]
    rows = []
    for x in d["forecast"]:
        for name in ("main", "measured"):
            sc = x[name]
            cells = [two(sc["always_whole"]), two(sc["always_nodes"]), percent(sc["nodes_over_whole"], True),
                     sc["better"]]
            for k in (SIZE, TOLD, picks.BEST_START):
                cells += [two(sc[k]["mean"]), percent(sc[k]["over_better"], True)]
            rows.append([str(x["context"]), name] + cells + [str(x["whole_starts"][SIZE]),
                                                             str(x["whole_starts"][TOLD])])
    assert table(md, "| context | scenario |") == rows


def test_a_percentage_that_rounds_to_zero():
    # a share has no sign; a ratio keeps the sign of its value, and 0 counts as positive
    assert [picks._pct(x) for x in (0.0, 1e-07, -1e-07, 0.0001, None)] == ["0.00%", "0.00%", "0.00%", "0.01%", "n/a"]
    assert [picks._pct(x, True) for x in (0.0, -0.0, 1e-07, -1e-07, 0.0001, -0.0001)] == [
        "+0.00%", "+0.00%", "+0.00%", "-0.00%", "+0.01%", "-0.01%"]
    assert picks._pct_interval([-1e-07, 1e-07], True) == "-0.00% to +0.00%"
    # points follow the same rule, without the percent sign
    assert [picks._points(x) for x in (0.0, -0.0, 1e-07, -1e-07, 0.0001, -0.0001, None)] == [
        "+0.00", "+0.00", "+0.00", "-0.00", "+0.01", "-0.01", "n/a"]
    assert picks._points_interval([-0.0525, 0.125]) == "-5.25 to +12.50" and picks._points_interval(None) == "n/a"


def test_a_negative_ratio_that_rounds_to_zero_is_not_shown_as_positive():
    # a pick that costs 0.0004% less than always nodes: its mean cost is the lower one, so a plus sign misleads
    assert not picks._pct(-4e-06, True).startswith("+")
    assert not picks._pct_interval([-4e-06, 0.01], True).startswith("+")


# ---------------------------------------------------------------- what the command reads and records

def test_a_main_plan_runs_only_against_predictions_of_its_own_variant(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    urged = predictions_copy(s, "urged", manifest=lambda m: m.update(params_instructions="urged"))
    err = refused(capsys, urged, tmp_path / "out")
    assert "were made from the parameters of the instructions urged, and this main plan runs neutral" in err
    old = predictions_copy(s, "old", manifest=lambda m: m.pop("params_instructions"))
    assert "has no params_instructions" in refused(capsys, old, tmp_path / "out")


def test_records_run_with_other_predictions_are_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    other = dict(s, export=write_export(tmp_path / "other.jsonl", rows("0" * 64)))
    err = refused(capsys, other, tmp_path / "out")
    assert (f"question q3 arm whole was run with the predictions whose manifest has the SHA-256 000000000000, not "
            f"{sha(s['pred'] / 'manifest.json')[:12]}") in err


def test_sessions_of_the_stand_in_need_allow_stand_in(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    stand_in = [dict(r, agent="stand-in") for r in rows(sha(s["pred"] / "manifest.json"))]
    s = dict(s, export=write_export(tmp_path / "stand_in.jsonl", stand_in))
    assert "--allow-stand-in takes runs of the stand-in" in refused(capsys, s, tmp_path / "out")
    code, printed, err = call(capsys, *argv(s, tmp_path / "taken", "--allow-stand-in"))
    assert (code, err) == (0, ""), err


def test_the_defaults_of_the_command(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    args = argv(s, tmp_path / "picks")
    del args[args.index("--resamples"):args.index("--resamples") + 2]
    code, printed, err = call(capsys, *args)
    assert (code, err) == (0, ""), err
    data = json.loads((tmp_path / "picks" / picks.PICKS_JSON).read_text(encoding="ascii"))
    assert (data["resamples"], data["seed"]) == (10000, 20261215)
    assert data["contexts"] == [0, 20000, 50000, 100000, 150000] == list(picks.CONTEXTS)


@pytest.mark.parametrize("text", ["0", "-5", "x"])
def test_a_resample_count_below_1_is_refused(tmp_path, capsys, text):
    s = make_study(tmp_path, capsys)
    err = refused(capsys, s, tmp_path / "out", "--resamples", text)
    assert f"--resamples: expected a positive integer, not '{text}'" in err


def test_every_export_file_is_recorded_with_its_sha256(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    lines = s["export"].read_text(encoding="utf-8").splitlines(keepends=True)
    first, second = tmp_path / "first.jsonl", tmp_path / "second.jsonl"
    first.write_text("".join(lines[:4]), encoding="utf-8")
    second.write_text("".join(lines[4:]), encoding="utf-8")
    args = argv(dict(s, export=second), tmp_path / "two")
    args.insert(args.index(second) + 1, first)
    assert call(capsys, *args)[0] == 0 and call(capsys, *argv(s, tmp_path / "one"))[0] == 0
    two_files, one = [json.loads((tmp_path / name / picks.PICKS_JSON).read_text(encoding="ascii"))
                      for name in ("two", "one")]
    assert two_files["export_sha256"] == [sha(second), sha(first)] and one["export_sha256"] == [sha(s["export"])]
    assert dict(two_files, export_sha256=None) == dict(one, export_sha256=None)


def test_a_group_whose_hi_is_its_lo_is_refused(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    summary = copy.deepcopy(SUMMARY)
    group(1, hi=1201)(summary)
    group(2, lo=1201)(summary)  # contiguous, so only the empty range of group 1 is wrong
    s["calibration"].write_text(json.dumps(summary), encoding="utf-8")
    assert f"{OF_NODES}: size group 1: hi 1201 must be above lo 1201" in refused(capsys, s, tmp_path / "out")


def test_a_session_without_units_costs_its_calls(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    calls = [[2, 690, 0, 3268, 100], [2, 1247, 0, 3958, 40]]
    priced = float(forecast.session_units(calls, MODEL))
    assert priced > 0 and priced != UNITS["q1"][0]
    records = rows(sha(s["pred"] / "manifest.json"))
    for r in records:
        if (r["qid"], r["arm"]) == ("q1", W):
            r.update(units=None, calls=calls, identity=[True])
    s = dict(s, export=write_export(tmp_path / "priced.jsonl", records))
    out = picks.picks(*inputs(s), [0], 20, 1)
    whole = [priced if q == "q1" else UNITS[q][0] for q in ORDER]
    assert out["picks"][0]["name"] == "always whole" and out["picks"][0]["mean"] == math.fsum(whole) / 5
    assert out["totals"]["predicted_over_measured"]["M"][W] == pytest.approx(
        math.fsum(inputs(s)[2][q]["M"][W] for q in ORDER) / math.fsum(whole) - 1)


# ---------------------------------------------------------------- writing

@pytest.mark.parametrize("name", [picks.PICKS_JSON, picks.PICKS_MD])
def test_a_link_where_an_output_goes_leaves_nothing_written(tmp_path, capsys, name):
    s = make_study(tmp_path, capsys)
    out = tmp_path / "picks"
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
    before = sorted(p.name for p in tmp_path.iterdir())
    for given in (s, dict(s, plan=tmp_path / "missing.plan", calibration=tmp_path / "missing.json")):
        code, printed, err = call(capsys, *argv(given, out))
        assert (code, printed) == (2, ""), err
        assert err == f"excerptbench cc picks: error: --out must be a directory; {out} exists and is not one\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == before and not (tmp_path / "nowhere").exists()
    if kind == "a file":
        assert out.read_text(encoding="utf-8") == "keep\n"
    else:
        assert out.is_symlink() and not out.exists()


@pytest.mark.parametrize("change", [group(1, hi=1e15), group(1, lo=1e15), group(1, count=30, reads=[1e15])],
                         ids=["hi", "lo", "reads"])  # a group of 30 calibration questions uses its own reads
def test_a_calibration_number_not_below_the_limit_is_refused_as_such(tmp_path, capsys, change):
    s = make_study(tmp_path, capsys)
    summary = copy.deepcopy(SUMMARY)
    change(summary)
    s["calibration"].write_text(json.dumps(summary), encoding="utf-8")
    err = refused(capsys, s, tmp_path / "out")
    assert f"{OF_NODES}: size group 1" in err and (str(forecast.LIMIT) in err or "10^15" in err), err


# ---------------------------------------------------------------- what the documents say

def test_the_opening_says_that_all_of_it_was_chosen_after_the_sessions_ran(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    md = picks.markdown(json.loads(json.dumps(analyse.rounded(picks.picks(*inputs(s), [0], 20, 1)))))
    opening = " ".join(md.split("## Pairs")[0].split())
    assert "chosen after the sessions ran" in opening


def test_the_measured_means_stand_under_the_forecast(tmp_path, capsys):
    s = make_study(tmp_path, capsys)
    d = numbered(json.loads(json.dumps(analyse.rounded(picks.picks(*inputs(s), [0, 50000], 40, 3)))))
    md = picks.markdown(d)
    mean = {x["name"]: x["mean"] for x in d["picks"]}
    sentence = (f"The sessions themselves, which ran at the context 0, cost {two(mean['always whole'])} per pair on "
                f"average from the whole start and {two(mean['always nodes'])} from the nodes start (measured, the "
                f"table of picks).")
    forecast_part = md.split("## The cost formulas with more context", 1)[1]
    assert forecast_part.endswith(f"|\n\n{sentence}\n")  # under the table, at the end of the report
    assert mean["always whole"] != mean["always nodes"]


def test_the_commands_table_of_the_readme_names_every_command():
    readme = (Path(__file__).resolve().parent.parent / "README.md").read_text(encoding="utf-8")
    commands = readme.split("**Commands.**", 1)[1].split("```", 1)[0]
    assert [name for name in cli.COMMANDS if f"| `{name}` |" not in commands] == []
