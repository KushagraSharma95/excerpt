"""Repeated lookups on the ledger, against hand-derived forms."""
from __future__ import annotations

import itertools
from fractions import Fraction

import pytest

from excerptbench.costs import PROFILES, Regime, extra_call, hold
from excerptbench.online import (
    Lookups, first_read_bounds, net_cost, optimum, ratio, session, strategies,
)

SONNET = PROFILES["sonnet-5.5"].exact()


def test_whole_first_holds_the_file_for_the_whole_session():
    g = Regime(50000, 0, 150)
    for k, s, t_end in [(1, 5, 10), (3, 5, 10), (5, 1, 0), (2, 20, 50)]:
        lk = Lookups(k, s, t_end, 4000, 800)
        assert net_cost("whole", lk, g, SONNET) == 4000 * hold(lk.calls_after_first, SONNET)


def test_partial_with_two_lookups():
    g = Regime(50000, 0, 150)
    for s, t_end in [(1, 0), (5, 10), (20, 50)]:
        lk = Lookups(2, s, t_end, 4000, 800)
        n = lk.calls_after_first
        c = g.c0 + g.u + g.a + 800 + s * (g.e + g.d)  # prompt of the call at lookup 2
        want = 800 * hold(n, SONNET) + extra_call(c, g.a, n - s, SONNET) + 800 * hold(n - s, SONNET)
        assert net_cost("partial", lk, g, SONNET) == want
        assert net_cost("online", lk, g, SONNET) == want  # nothing spent yet at lookup 2


def test_one_lookup_means_partial_is_optimal_and_ratio_is_one():
    lk = Lookups(1, 5, 10, 4000, 800)
    g = Regime(5000, 0, 150)
    assert net_cost("partial", lk, g, SONNET) == 800 * hold(10, SONNET)
    assert strategies(1) == [("whole", None), ("partial", None)]
    assert ratio(lk, g, SONNET) == 1.0


def test_whole_first_costs_at_most_f_over_p_times_the_optimum():
    # Every strategy holds the first lookup's tokens to the end, so reading whole first
    # costs at most F/P times the optimum, and exactly that at K = 1.
    for name in ("haiku-5.5", "fable-5.2"):
        p = PROFILES[name].exact()
        for c, f, pp, k, s, t_end in itertools.product((5000, 150000), (1200, 16000), (200, 800),
                                                       (1, 2, 6), (1, 5), (1, 50)):
            lk, g = Lookups(k, s, t_end, f, pp), Regime(c, 0, 150)
            rw = net_cost("whole", lk, g, p) / optimum(lk, g, p)
            assert rw <= Fraction(f, pp)
            assert k > 1 or rw == Fraction(f, pp)


def test_online_switches_once_spent_reaches_the_holding_cost():
    # Worked by hand with w 1.25, r 0.05, o 5, C 1000, a 100, and u, d, e = 0:
    # lookup 2: spent 0 < 1600*1.35; extra call costs 0.05*1500 + 500 + 100*1.35 = 710
    # lookup 3: spent 710 < 1200*1.30; extra call costs 0.05*2000 + 500 + 100*1.30 = 730
    # lookup 4: spent 1440 >= 800*1.25, so it reads the remaining 800 tokens at once.
    g = Regime(1000, 0, 100, u=0, ans=0, d=0, e=0)
    lk = Lookups(4, 1, 0, 2000, 400)
    assert session("online", lk, g, SONNET)[1] == [400, 400, 400, 800]
    assert session("partial", lk, g, SONNET)[1] == [400, 400, 400, 400]
    assert session("whole", lk, g, SONNET)[1] == [2000]
    # The rule's choice is the deferral at lookup 4.
    assert session("online", lk, g, SONNET) == session("deferred", lk, g, SONNET, 4)


def test_deferral_reads_the_rest_at_lookup_j():
    g = Regime(1000, 0, 100, u=0, ans=0, d=0, e=0)
    lk = Lookups(4, 1, 0, 2000, 400)
    assert [session("deferred", lk, g, SONNET, j)[1] for j in (2, 3, 4)] == [
        [400, 1600], [400, 400, 1200], [400, 400, 400, 800]]
    # Once partial reads have delivered the whole file, deferring changes nothing.
    small = Lookups(4, 1, 0, 1000, 400)
    assert session("deferred", small, g, SONNET, 4) == session("partial", small, g, SONNET)
    assert strategies(3) == [("whole", None), ("partial", None), ("deferred", 2), ("deferred", 3)]


def test_deferral_at_lookup_two_by_hand():
    g = Regime(50000, 0, 150)
    for s, t_end in [(1, 0), (5, 10), (20, 50)]:
        lk = Lookups(3, s, t_end, 4000, 800)
        n = lk.calls_after_first
        c = g.c0 + g.u + g.a + 800 + s * (g.e + g.d)  # prompt of the call at lookup 2
        want = 800 * hold(n, SONNET) + extra_call(c, g.a, n - s, SONNET) + 3200 * hold(n - s, SONNET)
        assert net_cost("deferred", lk, g, SONNET, 2) == want  # lookup 3 is then free


def test_a_deferral_can_be_the_hindsight_optimum():
    # Four lookups 20 calls apart, T_end 1: 61 calls after the first read. Deferral at
    # lookup 2 holds 200 tokens over 61 calls, pays one extra call, R = 0.05*9,310 + 5*60
    # + 60*h(41) = 963.5, and holds the other 1,000 tokens over 41 calls.
    g, lk = Regime(5000, 0, 60), Lookups(4, 20, 1, 1200, 200)
    deferred = net_cost("deferred", lk, g, SONNET, 2)
    assert deferred == 200 * hold(61, SONNET) + Fraction("963.5") + 1000 * hold(41, SONNET)
    assert deferred == Fraction("5123.5")
    assert net_cost("whole", lk, g, SONNET) == 1200 * hold(61, SONNET) == 5160
    assert net_cost("partial", lk, g, SONNET) > 5160
    assert optimum(lk, g, SONNET) == deferred
    assert ratio(lk, g, SONNET) == float(net_cost("online", lk, g, SONNET) / deferred)


def test_first_read_bounds_with_two_lookup_counts():
    # At the first K starting partial is optimal and whole costs x times as much; at the
    # second whole is optimal and the cheapest partial start costs y times as much.
    for x, y in [(Fraction(3), Fraction(5)), (Fraction(7, 2), Fraction(6, 5)), (Fraction(2), Fraction(2))]:
        det, rnd, pi, binding = first_read_bounds([10 * x, Fraction(40)], [Fraction(10), 40 * y])
        assert det == min(x, y)
        assert rnd == 1 + (x - 1) * (y - 1) / ((x - 1) + (y - 1))
        assert pi == (y - 1) / ((x - 1) + (y - 1)) and binding == [0, 1]
    # One K, where starting partial is optimal: start partial for sure.
    assert first_read_bounds([3], [1]) == (1, 1, 0, [0])


def test_text_is_never_sent_twice():
    for name in ("haiku-5.5", "fable-5.2"):
        p = PROFILES[name]
        for c, f, pp, k, s, t_end in itertools.product((5000, 150000), (1200, 16000), (200, 800),
                                                       (2, 6, 20), (1, 5), (1, 50)):
            lk, g = Lookups(k, s, t_end, f, pp), Regime(c, 0, 150)
            for pol, j in strategies(k) + [("online", None)]:
                reads = session(pol, lk, g, p, j)[1]
                assert sum(reads) <= f and all(x > 0 for x in reads)
                assert len(reads) <= k


def test_a_small_file_in_a_large_context_breaks_the_factor_two():
    # One extra call (rereading 150k cached tokens) costs more than holding
    # the whole file, and the rule always starts with a partial read.
    lk, g = Lookups(3, 1, 1, 1200, 200), Regime(150000, 0, 400)
    assert ratio(lk, g, PROFILES["haiku-5.5"]) > 19


def test_unknown_policy_or_lookup():
    lk = Lookups(3, 1, 1, 10, 5)
    with pytest.raises(ValueError):
        session("sometimes", lk, Regime(0, 0), SONNET)
    for pol, j in (("deferred", None), ("deferred", 1), ("deferred", 4), ("partial", 2)):
        with pytest.raises(ValueError):
            session(pol, lk, Regime(0, 0), SONNET, j)


def test_online_switches_on_an_exact_tie():
    # u, ans, d, e = 0; C 2,000, a 100, F 1,000, P 200, K 3, s 2: four calls after the
    # first read, lookups at calls 2 and 4.
    # lookup 2: spent 0 < 800*h(2) = 1,080, so it reads 200; its extra call costs
    #           0.05*2,300 + 5*100 + 100*h(2) = 115 + 500 + 135 = 750.
    # lookup 3: no call left: 600*h(0) = 750 equals what was spent, so it reads the 600 left.
    g = Regime(2000, 0, 100, u=0, ans=0, d=0, e=0)
    lk = Lookups(3, 2, 0, 1000, 200)
    assert session("online", lk, g, SONNET)[1] == [200, 200, 600]


def test_online_prices_holding_over_the_calls_left_after_the_lookup():
    # u, ans, d, e = 0; C 100, a 100, F 2,000, P 100, K 5, s 2: eight calls after the first
    # read, lookups at calls 2, 4, 6 and 8 with 6, 4, 2 and 0 calls left. Each extra call
    # costs 670: 0.05*300 + 500 + 100*h(6) = 15 + 500 + 155, then 25 + 500 + 145, then
    # 35 + 500 + 135. At lookup 5 it has spent 2,010, at least 1,600*h(0) = 2,000 (but below
    # 1,600*h(1) = 2,080), so it reads the 1,600 left; earlier, 1,800*h(4) and 1,700*h(2)
    # exceeded what it had spent.
    g = Regime(100, 0, 100, u=0, ans=0, d=0, e=0)
    lk = Lookups(5, 2, 0, 2000, 100)
    assert session("online", lk, g, SONNET)[1] == [100, 100, 100, 100, 1600]
    assert session("online", lk, g, SONNET) == session("deferred", lk, g, SONNET, 5)


def test_a_partial_read_never_exceeds_the_file():
    g = Regime(1000, 0, 100)
    lk = Lookups(2, 1, 1, 500, 800)
    for pol in ("partial", "online"):
        assert session(pol, lk, g, SONNET)[1] == [500]
    assert net_cost("partial", lk, g, SONNET) == net_cost("whole", lk, g, SONNET)
