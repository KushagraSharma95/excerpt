"""The ledger, checked by hand, and the closed forms, checked exactly against it."""
from __future__ import annotations

import itertools
import math
from fractions import Fraction

import pytest

from ogbench.costs import (
    CACHED, MODES, PROFILES, Call, Regime, bill, break_even, expected_closed,
    extra_call, extra_call_simple, extra_prompt, hold, partial_closed,
    read_cost, reads_closed, single_reads, whole_closed,
)

EXACT = [PROFILES[n].exact() for n in PROFILES]
GRID = list(itertools.product(EXACT, (0, 5000, 150000), (0, 1, 10, 50), (60, 150, 400)))


def test_listed_profiles():
    assert CACHED == ("haiku-5.5", "sonnet-5.5", "opus-5.5", "fable-5.2")
    got = {n: (PROFILES[n].usd_per_mtok, PROFILES[n].w, PROFILES[n].r, PROFILES[n].o)
           for n in PROFILES}
    assert got == {
        "haiku-5.5": (0.10, 1.25, 0.10, 5), "sonnet-5.5": (2.00, 1.25, 0.05, 5),
        "opus-5.5": (4.00, 1.25, 0.05, 5), "fable-5.2": (8.00, 1.25, 0.025, 5),
        "uncached": (2.00, 1, 1, 5),
    }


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
            whole = read_cost([f], g, p)
            assert whole == whole_closed(f, g, p) == f * hold(t, p)
            for mode, miss in itertools.product(MODES, (False, True)):
                led = read_cost(single_reads("partial", f, pp, miss, mode), g, p) - whole
                p2 = pp if mode == "repeat" else f - pp
                closed = partial_closed(pp, 1 if miss else 0, p2, g, p) - whole_closed(f, g, p)
                assert led == closed, (p.name, c0, t, a, f, pp, mode, miss)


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
            assert read_cost(reads, g, p) == reads_closed(reads, g, p)


def test_break_even_zeroes_the_expected_difference():
    qs = (Fraction(0), Fraction(3, 10), Fraction(9, 10), Fraction(1))
    for p, c0, t, a in GRID:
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


def test_simple_extra_call_omits_holding_the_tool_call():
    for p, c0, t, a in GRID:
        assert extra_call(c0, a, t, p) - extra_call_simple(c0, a, p) == a * hold(t, p)


def test_unknown_mode_is_rejected():
    p = PROFILES["sonnet-5.5"]
    with pytest.raises(ValueError):
        single_reads("partial", 10, 5, True, "sometimes")
    with pytest.raises(ValueError):
        break_even(800, 0.3, Regime(0, 1), p, "sometimes")
