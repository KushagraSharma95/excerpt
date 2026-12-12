"""Policy costs for a few outcomes, worked by hand."""
from __future__ import annotations

import math
from fractions import Fraction

import pytest

from ogbench import predict
from ogbench.costs import PROFILES, Regime, extra_call, extra_prompt, hold
from ogbench.predict import Calibration, Outcome
from ogbench.stats import Bootstrap

P = PROFILES["sonnet-5.5"].exact()
G = Regime(50000, 10, 150)
H = hold(10, P)


def big_r(pp):
    return extra_call(extra_prompt(G, pp), 150, 10, P)


HIT = Outcome("a", 10000, (1000,), True)
MISS = Outcome("a", 10000, (1000,), False)
SMALL = Outcome("b", 1000, (800,), True)
GREP_MISS = Outcome("c", 6000, (100, 900), False)


def reads_whole(per, name):
    return [x[1] for x in per[name]]


def test_whole_and_inner_costs():
    assert predict.whole_cost(HIT, G, P) == 10000 * H
    assert predict.inner_cost(HIT, G, P) == 1000 * H
    # A miss: one more call reads the rest of the file.
    assert predict.inner_cost(MISS, G, P) == 1000 * H + big_r(1000) + 9000 * H
    # Two tool calls: the second is an extra call; the miss adds a third.
    c1 = G.c0 + G.u + G.a + 100
    c2 = c1 + G.a + 900
    assert predict.inner_cost(GREP_MISS, G, P) == \
        6000 * H + extra_call(c1, 150, 10, P) + extra_call(c2, 150, 10, P)
    assert Outcome("d", 500, (800,), False).rest == 0


def test_policies():
    cal = Calibration([HIT, MISS])  # miss rate 1/2, too few questions for a bin or a group
    per, theta = predict.policy_costs([HIT, MISS, SMALL], cal, G, P)
    whole = [10000 * H, 10000 * H, 1000 * H]
    inner = [1000 * H, 1000 * H + big_r(1000) + 9000 * H, 800 * H]
    assert [x[0] for x in per["always whole"]] == whole
    assert [x[0] for x in per["always inner"]] == inner
    assert [x[2] for x in per["always inner"]] == [False, True, False]
    assert [x[0] for x in per["whole up to 1,200"]] == [inner[0], inner[1], whole[2]]
    # Break-even: inner when (1-q)*P*h + q*(P*h + R + rest*h) < F*h. For F 10,000 and P 1,000
    # that holds (R is about 3,600); for F 1,000 and P 800 it needs R < 200*h, which fails.
    assert reads_whole(per, "break-even") == [False, False, True]
    # The binned and blind rules fall back to the overall values: q 1/2 and one call of
    # 1,000 tokens, which is what each question here delivers, so they choose the same.
    assert per["break-even, binned q"] == per["break-even, blind"] == per["break-even"]
    # On the calibration questions whole costs 9,000h more on the hit and R less on the
    # miss, which is more in total, so theta is 0 and the tuned threshold always reads inner.
    assert theta == 0 and per["tuned threshold"] == per["always inner"]
    assert [x[0] for x in per["hindsight oracle"]] == [inner[0], whole[1], inner[2]]
    assert predict.miss_rate([HIT, MISS, SMALL]) == 1 / 3


def test_tuned_threshold_takes_the_cheapest_size_and_the_smallest_on_ties():
    miss = Outcome("m", 2000, (500,), False)  # whole minus inner: -R
    even = Outcome("e", 3000, (3000,), True)  # whole minus inner: 0
    hit = Outcome("h", 4000, (100,), True)  # whole minus inner: 3,900h
    cal = [hit, even, miss]
    # Totals: theta 0 all inner; 2,000 saves R; 3,000 saves R too (a tie); 4,000 adds 3,900h.
    assert predict.tuned_theta(cal, G, P) == 2000

    def total(theta):
        return sum(predict.whole_cost(o, G, P) if o.f <= theta else predict.inner_cost(o, G, P)
                   for o in cal)

    cands = [0, 2000, 3000, 4000]
    assert min(cands, key=lambda t: (total(t), t)) == 2000
    # Theta 0 is a candidate too and wins a tie with the smallest file size.
    assert predict.tuned_theta([even, hit], G, P) == 0
    assert predict.tuned_theta([], G, P) == 0


def test_share_rule_reads_whole_from_four_fifths_of_the_file():
    outs = [Outcome("a", 1000, (800,), False), Outcome("b", 1000, (799,), False),
            Outcome("c", 1000, (300, 500), True), Outcome("d", 1000, (1200,), False)]
    per, _ = predict.policy_costs(outs, Calibration(outs), G, P)
    assert reads_whole(per, "share rule 0.8") == [True, False, True, True]
    assert [x[2] for x in per["share rule 0.8"]] == [False, True, False, False]


def test_share_bins_are_quintiles_and_small_bins_use_the_overall_rate():
    # Shares 0.1 (10 questions, all missed), then 0.3, 0.5 and 0.7 (40 each, 10, 20
    # and 30 of them missed).
    cal = []
    for tokens, n, missed in ((1, 10, 10), (3, 40, 10), (5, 40, 20), (7, 40, 30)):
        cal += [Outcome("d", 10, (tokens,), i >= missed) for i in range(n)]
    c = Calibration(cal)
    # Order statistics 26, 52, 78 and 104 of the 130 sorted shares: 0.3, 0.5, 0.5, 0.7.
    assert c.share_edges == [0.3, 0.5, 0.7]
    assert [(b["lo"], b["hi"], b["count"], b["miss_rate"]) for b in c.record()["share_bins"]] == [
        (0, 0.3, 10, 1.0), (0.3, 0.5, 40, 0.25), (0.5, 0.7, 40, 0.5), (0.7, math.inf, 40, 0.75)]
    assert c.q == 70 / 130
    # A bin includes its lower edge; the first bin is too small and uses the overall rate.
    for delivered, q in ((5, 70 / 130), (30, 0.25), (49, 0.25), (50, 0.5), (200, 0.75)):
        assert c.binned_q(Outcome("t", 100, (delivered,), True)) == q


def test_blind_rule_uses_only_the_file_size():
    # 40 files of 1,000 tokens where one call of 100 tokens hits, and 10 files of
    # 5,000 tokens where two calls of 4,000 and 500 tokens miss.
    c = Calibration([Outcome("s", 1000, (100,), True)] * 40
                    + [Outcome("l", 5000, (4000, 500), False)] * 10)
    # Deciles of the 50 sizes: order statistics 5 to 35 are 1,000, 40 and 45 are 5,000.
    assert c.size_edges == [1000, 5000]
    groups = c.record()["size_groups"]
    assert [(x["lo"], x["hi"], x["count"]) for x in groups] == [
        (0, 1000, 0), (1000, 5000, 40), (5000, math.inf, 10)]
    assert groups[1]["reads"] == [100.0] and groups[2]["reads"] == [4000.0, 500.0]
    # Overall: one call is the most common number, 100 tokens on average; 10 of 50 missed.
    assert c.reads == (100.0,) and c.q == 0.2
    assert c.blind(1000) == ((100.0,), 0.0)  # its own group
    assert c.blind(7000) == c.blind(999) == ((100.0,), 0.2)  # 10 and 0 questions: overall values
    # Two questions on one file size that differ in delivery and outcome: break-even sees
    # the 6,900 tokens the second delivers and reads whole; the blind rule cannot see them.
    # By hand it reads inner for both: 0.8*100h + 0.2*(100h + R + 6,900h) is below 7,000h.
    tests = [Outcome("t", 7000, (100,), True), Outcome("t", 7000, (6000, 900), False)]
    per, _ = predict.policy_costs(tests, c, G, P)
    assert reads_whole(per, "break-even") == [False, True]
    assert reads_whole(per, "break-even, blind") == [False, False]
    assert 80 * H + Fraction(1, 5) * (100 * H + big_r(100) + 6900 * H) < 7000 * H


def test_block_compares_break_even_with_each_other_policy():
    outs, cal = [HIT, MISS, SMALL], Calibration([HIT, MISS])
    b = predict.block(cal, outs, G, P, Bootstrap(3, ["a", "a", "b"], 50, seed=1))
    others = [k for k in predict.POLICIES if k not in ("break-even", "hindsight oracle")]
    assert list(b["be_minus"]) == others
    assert len(b["cost"]) == len(b["whole_share"]) == len(b["missed_share"]) == 10
    assert b["tuned_theta"] == 0
    per, _ = predict.policy_costs(outs, cal, G, P)
    for k in others:
        mean, lo, hi = b["be_minus"][k]
        assert mean == pytest.approx(float(sum(x[0] - y[0] for x, y in zip(per["break-even"], per[k])) / 3))
        assert lo <= hi
    # Break-even reads inner, inner, whole; always whole reads whole throughout.
    missed = 1000 * H + big_r(1000) + 9000 * H
    assert b["be_minus"]["always whole"][0] == pytest.approx(
        float((1000 * H - 10000 * H + missed - 10000 * H) / 3))


def test_regret_summary_on_two_regimes():
    def blk(a, cost):
        return {"dataset": "d", "inner": "i", "profile": "p", "C": 5000, "T": 1, "a": a, "cost": cost}

    one = [10, 8, 8, 9, 12, 7, 7, 6.5, 9, 4]  # oracle 4; best price-blind 8; best 6.5
    two = [4, 6, 6, 5, 4, 4 * (1 + 1e-13), 5, 4.5, 4.25, 2]  # oracle 2; three tie at 4
    recs = {r["regimes"]: r for r in predict.regret([blk(150, one), blk(60, two)])}
    a150, both = recs["a = 150"], recs["all"]
    assert (a150["n"], both["n"]) == (1, 2)
    assert a150["regret_max"] == pytest.approx([1.5, 1, 1, 1.25, 2, 0.75, 0.75, 0.625, 1.25, 0])
    assert a150["best_count"] == [0, 0, 0, 0, 0, 0, 0, 1, 0, None]
    assert both["regret_mean"] == pytest.approx([1.25, 1.5, 1.5, 1.375, 1.5, 0.875, 1.125, 0.9375,
                                                 1.1875, 0])
    assert both["regret_max"] == pytest.approx([1.5, 2, 2, 1.5, 2, 1, 1.5, 1.25, 1.25, 0])
    assert both["excess_mean"] == pytest.approx([0.125, 0.25, 0.25, 0.1875, 0.25, -0.0625, 0.0625,
                                                 -0.03125, 0.09375, -0.5])
    assert both["excess_max"] == pytest.approx([0.25, 0.5, 0.5, 0.25, 0.5, 0, 0.25, 0.125, 0.125, -0.5])
    assert both["best_count"] == [1, 0, 0, 0, 1, 1, 0, 1, 0, None]
