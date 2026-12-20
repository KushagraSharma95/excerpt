"""The `carry` field of costs.Call: the tokens a call's output adds to the next prompt."""
from __future__ import annotations

import random
from fractions import Fraction

from excerptbench import costs
from excerptbench.costs import Call, bill


def test_carry_none_is_out_so_existing_bills_do_not_change():
    rng = random.Random(3)
    for name in costs.CACHED:
        p = costs.PROFILES[name].exact()
        for _ in range(50):
            calls = [Call(rng.randint(0, 5000), rng.randint(0, 900), rng.random() < 0.2)
                     for _ in range(rng.randint(1, 8))]
            explicit = [Call(c.append, c.out, c.cold, c.out) for c in calls]
            cached = rng.choice([0, 5000, 99000, 150000])
            assert bill(calls, p, cached) == bill(explicit, p, cached)


def test_carry_replaces_out_in_the_next_prompt():
    p = costs.PROFILES["sonnet-5.5"].exact()  # w 5/4, r 1/20, o 5
    b = bill([Call(10, 50, carry=5), Call(20, 30, carry=7), Call(0, 1)], p, 1000)
    first, second, third = b.lines
    assert (first.prompt, first.cache_read, first.cache_write, first.output) == (1010, 1000, 10, 50)
    # the second call ingests the 5 carried tokens, not the 50 billed ones
    assert (second.prompt, second.cache_read, second.cache_write, second.output) == (1035, 1010, 25, 30)
    assert (third.prompt, third.cache_read, third.cache_write) == (1042, 1035, 7)
    assert first.cost == Fraction(1, 20) * 1000 + Fraction(5, 4) * 10 + 5 * 50
    assert second.cost == Fraction(1, 20) * 1010 + Fraction(5, 4) * 25 + 5 * 30


def test_carry_on_a_cold_call_and_at_the_tier():
    p = costs.PROFILES["haiku-5.5"].exact()
    b = bill([Call(0, 100, carry=40), Call(60, 10, cold=True)], p, 99950)
    first, second = b.lines
    assert first.prompt == 99950 and first.cost == (Fraction(1, 10) * 99950 + 5 * 100)
    # cold: the whole prompt, carried tokens included, is written, at the tier factor 5
    assert (second.prompt, second.cache_read, second.cache_write) == (100050, 0, 100050)
    assert second.cost == (Fraction(5, 4) * 100050 + 5 * 10) * 5


def test_read_calls_leave_carry_unset():
    g = costs.Regime(c0=1000, t=3)
    assert all(c.carry is None for c in costs.read_calls([500, 200], g))
