"""The ledger, checked by hand, and the closed forms, checked exactly against it."""
from __future__ import annotations

import itertools
import math
from fractions import Fraction

import pytest

from excerptbench.costs import (
    ABOVE, BELOW, CACHED, MODES, PROFILES, STRADDLING, Call, Profile, Regime, bill, break_even,
    expected_closed, extra_call, extra_call_simple, extra_prompt, hold, net_cost, partial_closed,
    prompt_bounds, read_calls, read_cost, reads_closed, single_reads, tier_class, whole_closed,
)

EXACT = [PROFILES[n].exact() for n in PROFILES]
NO_TIER = [p for p in EXACT if p.tier is None]
HAIKU = PROFILES["haiku-5.5"].exact()
GRID = list(itertools.product(NO_TIER + [HAIKU], (0, 5000, 150000), (0, 1, 10, 50), (60, 150, 400)))


def factor(reads, g, p):
    """The tier factor of a session wholly on one side of the threshold, from its bill."""
    prompts = [x.prompt for r in (reads, [0]) for x in bill(read_calls(r, g), p, g.c0).lines]
    if p.tier is None or max(prompts) <= p.tier[0]:
        return 1
    assert min(prompts) > p.tier[0], "the test grid must not straddle"
    return p.tier[1]


def test_listed_profiles():
    assert CACHED == ("haiku-5.5", "sonnet-5.5", "opus-5.5", "fable-5.2")
    got = {n: (PROFILES[n].usd_per_mtok, PROFILES[n].w, PROFILES[n].r, PROFILES[n].o)
           for n in PROFILES}
    assert got == {
        "haiku-5.5": (0.10, 1.25, 0.10, 5), "sonnet-5.5": (2.00, 1.25, 0.05, 5),
        "opus-5.5": (4.00, 1.25, 0.05, 5), "fable-5.2": (8.00, 1.25, 0.025, 5),
        "uncached": (2.00, 1, 1, 5),
    }
    # Only haiku-5.5 has a price tier: over 100,000 prompt tokens every price is five times higher.
    assert {n: PROFILES[n].tier for n in PROFILES} == {
        "haiku-5.5": (100000, 5), "sonnet-5.5": None, "opus-5.5": None, "fable-5.2": None,
        "uncached": None}


def test_ledger_by_hand():
    p = PROFILES["haiku-5.5"].exact()  # w 1.25, r 0.1, o 5
    b = bill([Call(50, 150), Call(2000, 200), Call(100, 100)], p, cached=1000)
    # call 1: read 1000, write 50;          0.1*1000 + 1.25*50   + 5*150 = 912.5
    # call 2: read 1050, write 150 + 2000;  0.1*1050 + 1.25*2150 + 5*200 = 3792.5
    # call 3: read 3200, write 200 + 100;   0.1*3200 + 1.25*300  + 5*100 = 1195
    assert [x.cost for x in b.lines] == [Fraction("912.5"), Fraction("3792.5"), 1195]
    assert [x.prompt for x in b.lines] == [1050, 3200, 3500]
    assert (b.cache_read, b.cache_write, b.output) == (5250, 2500, 450)
    assert b.total == 5900 == p.r * 5250 + p.w * 2500 + p.o * 450


def test_cold_call_writes_the_whole_prompt():
    p = PROFILES["haiku-5.5"].exact()
    b = bill([Call(50, 150), Call(2000, 200), Call(100, 100, cold=True)], p, cached=1000)
    last = b.lines[-1]
    assert (last.cache_read, last.cache_write, last.output) == (0, 3500, 100)
    assert last.cost == Fraction("1.25") * 3500 + 5 * 100
    first = bill([Call(50, 150, cold=True)], p, cached=1000).lines[0]
    assert (first.cache_read, first.cache_write) == (0, 1050)


def test_uncached_profile_pays_every_prompt_token_in_full():
    p = PROFILES["uncached"]
    calls = [Call(50, 150), Call(2000, 200), Call(100, 100)]
    b = bill(calls, p, cached=1000)
    assert b.total == sum(x.prompt for x in b.lines) + 5 * sum(c.out for c in calls)


def test_whole_and_partial_closed_forms_equal_the_ledger_exactly():
    for p, c0, t, a in GRID:
        g = Regime(c0, t, a)
        for f, pp in itertools.product((100, 4000, 20000), (0, 800, 3000)):
            k = factor([f], g, p)
            whole = read_cost([f], g, p)
            assert whole == k * whole_closed(f, g, p) == k * f * hold(t, p)
            for mode, miss in itertools.product(MODES, (False, True)):
                reads = single_reads("partial", f, pp, miss, mode)
                assert factor(reads, g, p) == k
                led = read_cost(reads, g, p) - whole
                p2 = pp if mode == "repeat" else f - pp
                closed = partial_closed(pp, 1 if miss else 0, p2, g, p) - whole_closed(f, g, p)
                assert led == k * closed, (p.name, c0, t, a, f, pp, mode, miss)


def test_extra_call_c_is_the_prompt_of_the_call_that_outputs_the_tool_call():
    p = PROFILES["sonnet-5.5"].exact()
    g = Regime(50000, 10, 150)
    calls = bill([Call(g.u, g.a), Call(800, g.a)], p, g.c0).lines
    assert calls[1].prompt == extra_prompt(g, 800) == 50000 + 50 + 150 + 800
    # One miss costs exactly R plus holding the second result.
    miss = read_cost([800, 500], g, p) - read_cost([800], g, p)
    assert miss == extra_call(extra_prompt(g, 800), g.a, g.t, p) + 500 * hold(g.t, p)


def test_multi_call_reads_closed_form_equals_the_ledger():
    for p, c0, t, a in GRID:
        g = Regime(c0, t, a)
        for reads in ([0], [900], [120, 900], [120, 900, 3000], [7, 0, 5, 11]):
            assert read_cost(reads, g, p) == factor(reads, g, p) * reads_closed(reads, g, p)


def test_break_even_zeroes_the_expected_difference():
    qs = (Fraction(0), Fraction(3, 10), Fraction(9, 10), Fraction(1))
    for p, c0, t, a in itertools.product(NO_TIER, (0, 5000, 150000), (0, 1, 10, 50), (60, 150, 400)):
        g = Regime(c0, t, a)
        for pp, q, mode in itertools.product((800, 3000), qs, MODES):
            fs = break_even(pp, q, g, p, mode)
            if fs == math.inf:
                assert mode == "remainder" and q == 1
                continue

            def diff(f):
                hit = read_cost(single_reads("partial", f, pp, False, mode), g, p)
                miss = read_cost(single_reads("partial", f, pp, True, mode), g, p)
                return (1 - q) * hit + q * miss - read_cost([f], g, p)

            assert diff(fs) == 0
            assert diff(fs + 1) < 0 < diff(fs - 1)  # partial wins only above F*


def test_break_even_forms():
    p = PROFILES["sonnet-5.5"].exact()
    g = Regime(50000, 10, 150)
    h, big_r = hold(10, p), extra_call(extra_prompt(g, 800), 150, 10, p)
    q = Fraction(3, 10)
    assert break_even(800, q, g, p, "repeat") == (1 + q) * 800 + q * big_r / h
    assert break_even(800, q, g, p, "remainder") == 800 + q * big_r / ((1 - q) * h)
    assert break_even(800, 0, g, p, "remainder") == break_even(800, 0, g, p, "repeat") == 800
    assert break_even(800, 1, g, p, "remainder") == math.inf


def test_certain_miss_in_remainder_mode_always_costs_more():
    p = PROFILES["fable-5.2"].exact()
    for f in (900, 5000, 100000):
        g = Regime(5000, 1, 60)
        assert read_cost([800, f - 800], g, p) - read_cost([f], g, p) == \
            extra_call(extra_prompt(g, 800), 60, 1, p) > 0


def test_expected_closed_is_linear_in_q():
    p = PROFILES["opus-5.5"].exact()
    g = Regime(150000, 50, 400)
    hit, miss = read_cost([120, 900], g, p), read_cost([120, 900, 4000], g, p)
    q = Fraction(1, 4)
    assert expected_closed([120, 900], 4000, q, g, p) == (1 - q) * hit + q * miss


def test_tier_prices_each_call_by_its_own_prompt():
    # Worked by hand, haiku-5.5 (w 1.25, r 0.1, o 5; five times over 100,000 prompt tokens):
    # call 1: prompt 99,000 + 1,000 = 100,000, not over: 0.1*99,000 + 1.25*1,000 + 5*10 = 11,200
    # call 2: prompt 100,000 + 10 + 0 = 100,010, over: 5*(0.1*100,000 + 1.25*10 + 5*10) = 50,312.5
    # call 3: cold, prompt 100,010 + 10 + 5 = 100,025, over: 5*(1.25*100,025 + 5*0) = 625,156.25
    b = bill([Call(1000, 10), Call(0, 10), Call(5, 0, cold=True)], HAIKU, cached=99000)
    assert [x.prompt for x in b.lines] == [100000, 100010, 100025]
    assert [x.cost for x in b.lines] == [11200, Fraction("50312.5"), Fraction("625156.25")]
    # Without the tier the same calls cost the base prices throughout.
    flat = Profile("flat", 0.1, HAIKU.w, HAIKU.r, HAIKU.o)
    assert bill([Call(0, 10)], flat, cached=200000).total * 5 == bill([Call(0, 10)], HAIKU, cached=200000).total
    assert HAIKU.factor(100000) == 1 and HAIKU.factor(100001) == 5 and flat.factor(10 ** 9) == 1
    assert PROFILES["haiku-5.5"].usd(10 ** 6) == pytest.approx(0.10)  # units are base-price tokens


def test_prompt_bounds_match_the_bill():
    for c0, t, a in itertools.product((0, 5000), (0, 1, 7), (60, 150)):
        g = Regime(c0, t, a)
        for reads in ([0], [900], [120, 900], [7, 0, 5, 11]):
            prompts = [x.prompt for r in (reads, [0]) for x in bill(read_calls(r, g), HAIKU, g.c0).lines]
            assert prompt_bounds(reads, g) == (min(prompts), max(prompts))
    with pytest.raises(ValueError):
        prompt_bounds([], Regime(0, 1))


def test_tier_classes_and_net_cost():
    sonnet = PROFILES["sonnet-5.5"].exact()
    for c0, f in ((5000, 4000), (95000, 200), (95000, 8000), (99950, 10), (150000, 8000)):
        for t in (0, 1, 10):
            g = Regime(c0, t, 150)
            prompts = [x.prompt for r in ([f], [0]) for x in bill(read_calls([f], g), HAIKU, c0).lines]
            want = BELOW if max(prompts) <= 100000 else ABOVE if min(prompts) > 100000 else STRADDLING
            assert tier_class([f], g, HAIKU) == want
            assert tier_class([f], g, sonnet) == BELOW
            value, exact = net_cost([f], g, HAIKU)
            assert value == read_cost([f], g, HAIKU) and exact == (want == STRADDLING)
            assert net_cost([f], g, sonnet) == (f * hold(t, sonnet), False)
    # The three classes all occur in that list.
    assert tier_class([200], Regime(95000, 1), HAIKU) == BELOW
    assert tier_class([8000], Regime(95000, 1), HAIKU) == STRADDLING
    assert tier_class([200], Regime(150000, 1), HAIKU) == ABOVE
    # Above the threshold the closed form times the factor is exact, below it the closed form.
    g = Regime(150000, 10, 400)
    assert read_cost([800, 3000], g, HAIKU) == 5 * reads_closed([800, 3000], g, HAIKU)
    assert net_cost([800, 3000], g, HAIKU) == (5 * reads_closed([800, 3000], g, HAIKU), False)


def test_exact_profile_keeps_the_tier():
    p = PROFILES["haiku-5.5"].exact()
    assert p.tier == (100000, 5) and isinstance(p.tier[1], Fraction) and isinstance(p.r, Fraction)


def test_simple_extra_call_omits_holding_the_tool_call():
    for p, c0, t, a in GRID:
        assert extra_call(c0, a, t, p) - extra_call_simple(c0, a, p) == a * hold(t, p)


def test_unknown_mode_is_rejected():
    p = PROFILES["sonnet-5.5"]
    with pytest.raises(ValueError):
        single_reads("partial", 10, 5, True, "sometimes")
    with pytest.raises(ValueError):
        break_even(800, 0.3, Regime(0, 1), p, "sometimes")
