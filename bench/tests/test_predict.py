"""Policy costs and decisions against references written here.

The reference prices every session call by call on the ledger (never the
closed forms predict uses), takes its calibration values from hand-derived
literals, and tries every candidate threshold.
"""
from __future__ import annotations

import itertools
import math
from fractions import Fraction

import pytest

from excerptbench import predict
from excerptbench.costs import PROFILES, Call, Regime, bill, extra_call, extra_prompt, hold
from excerptbench.predict import Calibration, Outcome
from excerptbench.stats import Bootstrap

P = PROFILES["sonnet-5.5"].exact()
HAIKU = PROFILES["haiku-5.5"].exact()
G = Regime(50000, 10, 150)
H = hold(10, P)


def big_r(pp):
    return extra_call(extra_prompt(G, pp), 150, 10, P)


def session(reads, g):
    """The calls of a read session, built here independently of costs.read_calls."""
    calls = [Call(g.u, g.a)]
    for i, x in enumerate(reads):
        calls.append(Call(x, g.ans if i == len(reads) - 1 else g.a))
    return calls + [Call(g.d, g.e)] * g.t


def ledger(reads, g, p):
    """Net cost of a read on the per-call ledger: the session minus the one reading nothing."""
    return bill(session(list(reads), g), p, g.c0).total - bill(session([0], g), p, g.c0).total


def straddles(reads, g, p):
    prompts = [x.prompt for r in (list(reads), [0]) for x in bill(session(r, g), p, g.c0).lines]
    return p.tier is not None and min(prompts) <= p.tier[0] < max(prompts)


HIT = Outcome("a", 10000, (1000,), True, 1000)
MISS = Outcome("a", 10000, (1000,), False, 900)
SMALL = Outcome("b", 1000, (800,), True, 800)
GREP_MISS = Outcome("c", 6000, (100, 900), False, 850)


def reads_whole(per, name):
    return [x[1] for x in per[name]]


def test_whole_and_inner_costs():
    assert predict.whole_cost(HIT, G, P) == 10000 * H
    assert predict.inner_cost(HIT, G, P) == 1000 * H
    # A miss: one more call reads the file text not covered, 10,000 - 900 tokens.
    assert MISS.rest == 9100
    assert predict.inner_cost(MISS, G, P) == 1000 * H + big_r(1000) + 9100 * H
    # Two tool calls: the second is an extra call; the miss adds a third reading 6,000 - 850.
    c1 = G.c0 + G.u + G.a + 100
    c2 = c1 + G.a + 900
    assert predict.inner_cost(GREP_MISS, G, P) == \
        (100 + 900 + 5150) * H + extra_call(c1, 150, 10, P) + extra_call(c2, 150, 10, P)
    # Whole-file follow-up: the miss reads all 10,000 tokens again.
    again = Outcome("a", 10000, (1000,), False, 900, predict.WHOLE_FILE)
    assert again.rest == 10000
    assert predict.inner_cost(again, G, P) == 1000 * H + big_r(1000) + 10000 * H


def test_outcomes_follow_the_scenario_rule():
    rows = [{"doc_id": "d", "dataset": "qasper", "split": "dev", "variant": "question", "reader": "r",
             "file_tokens": 100, "call_tokens": [40], "hit": False, "any": True, "covered": 30}]
    main = predict.outcomes(rows, "qasper", "dev", "r")
    assert main == [Outcome("d", 100, (40,), False, 30, predict.REMAINDER)] and main[0].rest == 70
    lenient = predict.outcomes(rows, "qasper", "dev", "r", predict.SENSITIVITY[0])
    assert lenient[0].hit is True
    follow = predict.outcomes(rows, "qasper", "dev", "r", predict.SENSITIVITY[1])
    assert follow[0].hit is False and follow[0].rest == 100
    assert [s.name for s in (predict.MAIN,) + predict.SENSITIVITY] == [
        "main", "lenient hits", "whole-file follow-up"]
    assert all(s.a_values == (150,) for s in predict.SENSITIVITY)


# ---------------------------------------------------------------- every policy, by reference

# Calibration: 40 small files (1,000 tokens, one call of 100 covering 90, all hit) and 40
# large ones (8,000 tokens, one call of 2,000 covering 1,800; 30 miss, 10 hit).
CAL = ([Outcome("s", 1000, (100,), True, 90)] * 40
       + [Outcome("l", 8000, (2000,), i >= 30, 1800) for i in range(40)])
# By hand: 80 shares, 40 of 0.1 and 40 of 0.25; the order statistics 16, 32, 48 and 64
# are 0.1, 0.1, 0.25, 0.25, so the share edges are [0.1, 0.25]: no question below 0.1,
# 40 from 0.1 (miss rate 0) and 40 from 0.25 (miss rate 0.75). Sizes: order statistics
# 8 to 32 are 1,000 and 40 to 72 are 8,000, so the size edges are [1,000, 8,000].
# Overall: miss rate 30/80; one call, mean 1,050 tokens, mean covered 945.
Q_ALL = Fraction(3, 8)
SHARE_EDGES = [0.1, 0.25]
BIN_Q = [Q_ALL, 0, Fraction(3, 4)]  # the first bin is empty, so it uses the overall rate
SIZE_EDGES = [1000, 8000]
GROUPS = [((1050,), 945, Q_ALL), ((100,), 90, 0), ((2000,), 1800, Fraction(3, 4))]

TESTS = [
    Outcome("t1", 900, (900,), True, 880),
    Outcome("t2", 5000, (1200,), False, 1100),
    Outcome("t3", 5000, (300, 900), True, 950),
    Outcome("t4", 12000, (2000,), False, 1900),
    Outcome("t5", 12000, (10000,), True, 9500),
    Outcome("t6", 1000, (1000,), True, 1000),
    Outcome("t7", 3000, (2500,), False, 2400),
    Outcome("t8", 20000, (600,), True, 550),
]


def bucket(edges, v):
    """The group of v: the number of edges at or below it, found by a scan."""
    return sum(1 for e in edges if e <= v)


def reference(tests, cal, g, p, follow=predict.REMAINDER):
    """Per policy, (cost, read whole, missed) for each test outcome, from the ledger."""
    def rest(f, covered):
        return f if follow == predict.WHOLE_FILE else f - covered

    def whole(o):
        return ledger([o.f], g, p)

    def inner(o):
        return ledger(list(o.calls) + ([] if o.hit else [rest(o.f, o.covered)]), g, p)

    def expected(reads, r, q):
        return (1 - q) * ledger(reads, g, p) + q * ledger(list(reads) + [r], g, p)

    candidates = [0] + sorted({o.f for o in cal})
    totals = {t: sum(whole(o) if o.f <= t else inner(o) for o in cal) for t in candidates}
    theta = min(candidates, key=lambda t: (totals[t], t))
    out = {k: [] for k in predict.POLICIES}
    for o in tests:
        w, i = whole(o), inner(o)
        reads, cov, gq = GROUPS[bucket(SIZE_EDGES, o.f)]
        blind_rest = o.f if follow == predict.WHOLE_FILE else max(o.f - cov, 0)
        share = sum(o.calls) / o.f
        choice = {
            "always whole": True, "always inner": False,
            "whole up to 1,200": o.f <= 1200, "whole up to 4,000": o.f <= 4000,
            "share rule 0.8": sum(o.calls) >= Fraction(4, 5) * o.f,
            "tuned threshold": o.f <= theta,
            "break-even": not expected(o.calls, rest(o.f, o.covered), Q_ALL) < w,
            "break-even, binned q": not expected(o.calls, rest(o.f, o.covered),
                                                 BIN_Q[bucket(SHARE_EDGES, share)]) < w,
            "break-even, blind": not expected(reads, blind_rest, gq) < w,
            "hindsight oracle": not i < w,
        }
        for k in predict.POLICIES:
            out[k].append((w, True, False) if choice[k] else (i, False, not o.hit))
    return out, theta


def test_calibration_matches_the_hand_derived_values():
    c = Calibration(CAL)
    assert c.share_edges == SHARE_EDGES and c.size_edges == SIZE_EDGES
    assert c.q == Q_ALL and c.reads == (1050,) and c.covered == 945
    assert c.bin_q == BIN_Q
    assert c.group_rule == GROUPS
    rec = c.record()
    assert [(b["lo"], b["hi"], b["count"]) for b in rec["share_bins"]] == [
        (0, 0.1, 0), (0.1, 0.25, 40), (0.25, math.inf, 40)]
    assert [(x["lo"], x["hi"], x["count"], x["covered"]) for x in rec["size_groups"]] == [
        (0, 1000, 0, 0.0), (1000, 8000, 40, 90), (8000, math.inf, 40, 1800)]


@pytest.mark.parametrize("profile, regime", [
    (P, Regime(50000, 10, 150)), (P, Regime(5000, 1, 60)), (HAIKU, Regime(5000, 50, 400)),
    (HAIKU, Regime(95000, 10, 150)), (HAIKU, Regime(150000, 50, 150)),
    (PROFILES["fable-5.2"].exact(), Regime(150000, 1, 150))])
@pytest.mark.parametrize("follow", [predict.REMAINDER, predict.WHOLE_FILE])
def test_every_policy_matches_a_ledger_reference(profile, regime, follow):
    cal = [Outcome(o.doc_id, o.f, o.calls, o.hit, o.covered, follow) for o in CAL]
    tests = [Outcome(o.doc_id, o.f, o.calls, o.hit, o.covered, follow) for o in TESTS]
    per, theta, ledger_questions = predict.policy_costs(tests, Calibration(cal, follow), regime, profile)
    want, want_theta = reference(tests, cal, regime, profile, follow)
    assert theta == want_theta
    for k in predict.POLICIES:
        assert per[k] == want[k], k
    # The decisions really differ between policies on this set.
    assert len({tuple(x[1] for x in v) for v in want.values()}) >= 5
    # Questions with a session across the haiku tier threshold took the ledger path: the
    # sessions priced for a question are whole, the actual inner read, the break-even
    # rules' hit and miss sessions, and the blind rule's.
    want_ledger = 0
    for o in tests:
        r = o.f if follow == predict.WHOLE_FILE else o.f - o.covered
        reads, cov, _ = GROUPS[bucket(SIZE_EDGES, o.f)]
        blind_rest = o.f if follow == predict.WHOLE_FILE else max(o.f - cov, 0)
        sessions = [[o.f], list(o.calls), list(o.calls) + [r], list(reads), list(reads) + [blind_rest]]
        want_ledger += any(straddles(x, regime, profile) for x in sessions)
    assert ledger_questions == want_ledger
    assert (want_ledger > 0) == (profile.tier is not None and regime.c0 == 95000)


def test_a_straddling_session_is_priced_call_by_call():
    # C0 = 95,000: the first call's prompt, 95,050, is below the 100,000 threshold, and
    # reading 8,000 tokens pushes the later calls over it. Worked by hand at haiku-5.5
    # (w 1.25, r 0.1, o 5, five times above 100,000), T = 1, a = 150:
    # read 8,000:  call 1 prompt 95,050: 0.1*95,000 + 1.25*50 + 5*150 = 10,312.5
    #              call 2 prompt 103,200: 5*(0.1*95,050 + 1.25*8,150 + 5*200) = 103,462.5
    #              call 3 prompt 103,500: 5*(0.1*103,200 + 1.25*300 + 5*100) = 55,975
    # read 0:      call 1 the same; call 2 prompt 95,200: 0.1*95,050 + 1.25*150 + 5*200 = 10,692.5
    #              call 3 prompt 95,500: 0.1*95,200 + 1.25*300 + 5*100 = 10,395
    # Net: 103,462.5 + 55,975 - 10,692.5 - 10,395 = 138,350.
    g = Regime(95000, 1, 150)
    o = Outcome("x", 8000, (8000,), True, 8000)
    assert predict.whole_cost(o, g, HAIKU) == 138350
    # The closed form at base prices would say 8,000 * h(1) = 10,800, and times 5, 54,000.
    assert 8000 * hold(1, HAIKU) == 10800
    pr = predict.Prices(g, HAIKU)
    pr.whole(o)
    assert pr.ledger == 1
    # Entirely above the threshold: the closed form times five.
    up = Regime(150000, 1, 150)
    assert predict.whole_cost(o, up, HAIKU) == 5 * 8000 * hold(1, HAIKU) == ledger([8000], up, HAIKU)


def test_ledger_path_only_when_a_session_straddles():
    g = Regime(95000, 10, 150)
    for f in (10, 1000, 4000, 30000):
        o = Outcome("x", f, (f,), True, f)
        pr = predict.Prices(g, HAIKU)
        pr.whole(o)
        assert pr.ledger == straddles([f], g, HAIKU)


# ---------------------------------------------------------------- pieces, by hand

def test_policies_on_three_questions():
    cal = Calibration([HIT, MISS])  # miss rate 1/2, too few questions for a bin or a group
    per, theta, _ = predict.policy_costs([HIT, MISS, SMALL], cal, G, P)
    whole = [10000 * H, 10000 * H, 1000 * H]
    inner = [1000 * H, 1000 * H + big_r(1000) + 9100 * H, 800 * H]
    assert [x[0] for x in per["always whole"]] == whole
    assert [x[0] for x in per["always inner"]] == inner
    assert [x[2] for x in per["always inner"]] == [False, True, False]
    assert [x[0] for x in per["whole up to 1,200"]] == [inner[0], inner[1], whole[2]]
    assert reads_whole(per, "break-even") == [False, False, True]
    assert theta == 0 and per["tuned threshold"] == per["always inner"]
    assert [x[0] for x in per["hindsight oracle"]] == [inner[0], whole[1], inner[2]]
    assert predict.miss_rate([HIT, MISS, SMALL]) == 1 / 3


def test_ties_read_whole():
    # One call delivering the whole file: inner and whole cost the same, so the oracle and,
    # at q = 0, the break-even rule read whole (a tie is not cheaper).
    o = Outcome("t", 1000, (1000,), True, 1000)
    assert predict.inner_cost(o, G, P) == predict.whole_cost(o, G, P)
    assert predict.decide(o, 0, G, P) is False
    per, _, _ = predict.policy_costs([o], Calibration([o]), G, P)
    assert per["hindsight oracle"] == [(1000 * H, True, False)]
    assert per["break-even"] == [(1000 * H, True, False)]


def test_tuned_threshold_against_every_candidate():
    miss = Outcome("m", 2000, (500,), False, 500)  # whole minus inner: -R(500) + 0
    even = Outcome("e", 3000, (3000,), True, 3000)  # whole minus inner: 0
    hit = Outcome("h", 4000, (100,), True, 100)  # whole minus inner: 3,900h
    cal = [hit, even, miss]
    # Totals: theta 0 all inner; 2,000 saves R; 3,000 saves R too (a tie); 4,000 adds 3,900h.
    assert predict.tuned_theta(cal, G, P) == 2000
    assert predict.tuned_theta([even, hit], G, P) == 0  # 0 wins a tie with 3,000
    assert predict.tuned_theta([], G, P) == 0
    # Two questions on one file size: a candidate is a file size, so both switch together.
    # Alone the miss would make 5,000 cheaper; with the hit it is dearer, so theta stays 0.
    pair = [Outcome("p", 5000, (100,), False, 100), Outcome("q", 5000, (100,), True, 100)]
    assert predict.tuned_theta(pair, G, P) == 0
    assert predict.tuned_theta(pair[:1], G, P) == 5000
    for outs in (cal, pair, cal + pair, CAL):
        cands = [0] + sorted({o.f for o in outs})
        total = {t: sum(ledger([o.f], G, P) if o.f <= t else
                        ledger(list(o.calls) + ([] if o.hit else [o.rest]), G, P) for o in outs)
                 for t in cands}
        assert predict.tuned_theta(outs, G, P) == min(cands, key=lambda t: (total[t], t))


def test_share_rule_reads_whole_from_four_fifths_of_the_file():
    outs = [Outcome("a", 1000, (800,), False, 800), Outcome("b", 1000, (799,), False, 799),
            Outcome("c", 1000, (300, 500), True, 500), Outcome("d", 1000, (1200,), False, 1000)]
    per, _, _ = predict.policy_costs(outs, Calibration(outs), G, P)
    assert reads_whole(per, "share rule 0.8") == [True, False, True, True]
    assert [x[2] for x in per["share rule 0.8"]] == [False, True, False, False]


def test_cuts_are_the_order_statistics():
    # Ten values 1 to 10 in five parts: order statistics 2, 4, 6 and 8 (0-based) are 3, 5, 7, 9.
    assert predict.cuts(list(range(10, 0, -1)), 5) == [3, 5, 7, 9]
    assert predict.cuts([1, 1, 1, 2], 2) == [1]
    assert predict.cuts([], 5) == []
    for n, parts in itertools.product((1, 7, 30, 101), (2, 5, 10)):
        xs = [(i * 37) % n for i in range(n)]
        want = []
        for j in range(1, parts):
            x = sorted(xs)[j * n // parts]
            if x not in want:
                want.append(x)
        assert predict.cuts(xs, parts) == want


def test_share_bins_and_the_minimum_group_size():
    # Shares 0.1 (10 questions, all missed), then 0.3, 0.5 and 0.7 (40 each, 10, 20 and 30
    # missed); order statistics 26, 52, 78, 104 of 130: 0.3, 0.5, 0.5, 0.7.
    cal = []
    for tokens, n, missed in ((1, 10, 10), (3, 40, 10), (5, 40, 20), (7, 40, 30)):
        cal += [Outcome("d", 10, (tokens,), i >= missed, tokens) for i in range(n)]
    c = Calibration(cal)
    assert c.share_edges == [0.3, 0.5, 0.7]
    assert [(b["lo"], b["hi"], b["count"], b["miss_rate"]) for b in c.record()["share_bins"]] == [
        (0, 0.3, 10, 1.0), (0.3, 0.5, 40, 0.25), (0.5, 0.7, 40, 0.5), (0.7, math.inf, 40, 0.75)]
    assert c.q == 70 / 130
    for delivered, q in ((5, 70 / 130), (30, 0.25), (49, 0.25), (50, 0.5), (200, 0.75)):
        assert c.binned_q(Outcome("t", 100, (delivered,), True, 0)) == q
    # A bin of exactly 30 uses its own rate; one of 29 the overall rate.
    for n, own in ((30, True), (29, False)):
        cal = [Outcome("x", 10, (1,), False, 1)] * n + [Outcome("y", 10, (9,), True, 9)] * 120
        c = Calibration(cal)
        assert c.share_edges == [0.9]
        assert c.bin_q[0] == (1.0 if own else n / (n + 120))


def test_blind_rule_uses_the_size_group():
    # 40 files of 1,000 tokens where one call of 100 tokens (covering 90) hits, and 10
    # files of 5,000 tokens where two calls of 4,000 and 500 tokens (covering 4,200) miss.
    c = Calibration([Outcome("s", 1000, (100,), True, 90)] * 40
                    + [Outcome("l", 5000, (4000, 500), False, 4200)] * 10)
    assert c.size_edges == [1000, 5000]
    groups = c.record()["size_groups"]
    assert [(x["lo"], x["hi"], x["count"]) for x in groups] == [
        (0, 1000, 0), (1000, 5000, 40), (5000, math.inf, 10)]
    assert groups[1]["reads"] == [100.0] and groups[2]["reads"] == [4000.0, 500.0]
    assert groups[2]["covered"] == 4200
    # Overall: one call is the most common number, 100 tokens and 90 covered on average.
    assert c.reads == (100.0,) and c.covered == 90 and c.q == 0.2
    assert c.blind(1000) == ((100.0,), 90.0, 0.0)  # its own group
    assert c.blind(7000) == c.blind(999) == ((100.0,), 90.0, 0.2)  # 10 and 0 questions: overall
    tests = [Outcome("t", 7000, (100,), True, 100), Outcome("t", 7000, (6000, 900), False, 6500)]
    per, _, _ = predict.policy_costs(tests, c, G, P)
    assert reads_whole(per, "break-even") == [False, True]
    assert reads_whole(per, "break-even, blind") == [False, False]
    # By hand: the blind rule's miss reads 7,000 - 90 = 6,910, and
    # 0.8*100h + 0.2*(100h + R + 6,910h) is below 7,000h.
    assert 80 * H + Fraction(1, 5) * (100 * H + big_r(100) + 6910 * H) < 7000 * H


def test_typical_reads_break_ties_to_fewer_calls():
    outs = [Outcome("a", 100, (10,), True, 10), Outcome("b", 100, (20, 30), True, 40)]
    assert predict.typical(outs) == ((10.0,), 10.0)
    assert predict.mean_reads(outs + outs[1:]) == (20.0, 30.0)


def test_block_compares_break_even_with_each_other_policy():
    outs, cal = [HIT, MISS, SMALL], Calibration([HIT, MISS])
    b = predict.block(cal, outs, G, P, Bootstrap(3, ["a", "a", "b"], 50, seed=1))
    others = [k for k in predict.POLICIES if k not in ("break-even", "hindsight oracle")]
    assert list(b["be_minus"]) == others
    assert len(b["cost"]) == len(b["whole_share"]) == len(b["missed_share"]) == 10
    assert b["tuned_theta"] == 0 and b["ledger_questions"] == 0
    missed = 1000 * H + big_r(1000) + 9100 * H
    assert b["be_minus"]["always whole"][0] == pytest.approx(
        float((1000 * H - 10000 * H + missed - 10000 * H) / 3))
    assert b["cost"][0] == pytest.approx(float((20000 * H + 1000 * H) / 3))
    assert b["whole_share"][1] == 0 and b["missed_share"][1] == pytest.approx(1 / 3)


def blk(a, cost, profile="p"):
    return {"dataset": "d", "inner": "i", "profile": profile, "C": 5000, "T": 1, "a": a, "cost": cost}


def test_regret_summary_on_two_regimes():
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


def test_excess_baseline_includes_the_share_rule():
    # The share rule (policy 5) is the cheapest price-blind policy here: 5 against 8 and more.
    cost = [10, 9, 9, 8, 5, 6, 7, 4, 10, 3]
    rec = predict.regret([blk(150, cost)], {"a = 150": (150,)})[0]
    assert rec["excess_max"] == pytest.approx([x / 5 - 1 for x in cost])
    assert rec["best_count"] == [0, 0, 0, 0, 0, 0, 0, 1, 0, None]
    assert predict.regret([blk(60, cost)], {"a = 150": (150,)}) == []


def test_run_on_synthetic_rows_records_its_input(tmp_path):
    from excerptbench.files import sha256, write_jsonl
    rows = []
    for split, n in (("train", 40), ("dev", 6)):
        for i in range(n):
            for reader in ("bm25-nodes@4", "grep-2call") + predict.PASSAGE_READERS:
                f = 1000 + 400 * i
                rows.append({"qid": f"{split}{i}", "doc_id": f"d{i % 3}", "dataset": "qasper", "split": split,
                             "variant": "question", "reader": reader, "file_tokens": f,
                             "call_tokens": [f // 4], "hit": i % 3 != 0, "any": i % 5 != 0,
                             "covered": f // 5})
    write_jsonl(tmp_path / "retrieval.jsonl", rows)
    res = predict.run(tmp_path, seed=3)
    assert res["input_sha256"] == sha256(tmp_path / "retrieval.jsonl")
    assert len(res["blocks"]) == 3 * 27 * 4
    names = [s["name"] for s in res["sensitivity"]]
    assert names == ["lenient hits", "whole-file follow-up"]
    for s in res["sensitivity"]:
        assert {(b["C"], b["T"], b["a"], b["profile"]) for b in s["blocks"]} == {(50000, 10, 150, "sonnet-5.5")}
        assert {r["regimes"] for r in s["regret"]} == {"a = 150"} and len(s["regret"]) == 3 * 4
    # Lenient: 8 of 40 calibration questions have i % 5 == 0, so 1 - any is 1/5.
    assert {c["miss_rate"] for c in res["sensitivity"][0]["calibration"]} == {0.2}
    # Main: i % 3 == 0 for 14 of 40.
    assert {c["miss_rate"] for c in res["calibration"]} == {14 / 40}


def test_missing_or_bad_rows_are_input_errors(tmp_path):
    from excerptbench.files import InputError
    with pytest.raises(InputError, match="run the retrieval stage first"):
        predict.run(tmp_path)
    (tmp_path / "retrieval.jsonl").write_text('{"doc_id": "d"}\n{"doc_id": ', encoding="utf-8")
    with pytest.raises(InputError, match="line 1: missing"):
        predict.run(tmp_path)
    (tmp_path / "retrieval.jsonl").write_text('{"doc_id": ', encoding="utf-8")
    with pytest.raises(InputError, match="line 1: not valid JSON"):
        predict.run(tmp_path)


def test_calibration_follows_the_scenario_follow_up():
    # Calibration and test questions read half the file and cover nine tenths of it; two
    # in three miss. A miss that reads the remainder costs little, so the blind rule
    # stays with the inner reader; a miss that reads the whole file again makes it read
    # whole. The scenario run must price the blind rule with the scenario's follow-up.
    rows = []
    for split, n in (("train", 60), ("dev", 6)):
        for i in range(n):
            for reader in ("bm25-nodes@4", "grep-2call") + predict.PASSAGE_READERS:
                f = 20000 + 10 * i
                rows.append({"qid": f"{split}{i}", "doc_id": f"d{i % 3}", "dataset": "qasper",
                             "split": split, "variant": "question", "reader": reader,
                             "file_tokens": f, "call_tokens": [f // 2], "hit": i % 3 == 0,
                             "any": True, "covered": 9 * f // 10})
    sc = predict.SENSITIVITY[1]
    _, blocks, _ = predict.run_scenario(rows, sc, 0)
    g, p = Regime(50000, 10, 150), PROFILES["sonnet-5.5"]
    b = next(b for b in blocks if b["inner"] == "bm25-nodes@4" and b["profile"] == "sonnet-5.5"
             and (b["C"], b["T"], b["a"]) == (50000, 10, 150))
    cal = predict.outcomes(rows, "qasper", "train", "bm25-nodes@4", sc)
    tests = predict.outcomes(rows, "qasper", "dev", "bm25-nodes@4", sc)
    k = predict.POLICIES.index("break-even, blind")
    want = predict.policy_costs(tests, Calibration(cal, predict.WHOLE_FILE), g, p)[0]
    other = predict.policy_costs(tests, Calibration(cal, predict.REMAINDER), g, p)[0]
    assert all(x[1] for x in want["break-even, blind"])
    assert not any(x[1] for x in other["break-even, blind"])
    assert b["cost"][k] == pytest.approx(sum(x[0] for x in want["break-even, blind"]) / len(tests))
