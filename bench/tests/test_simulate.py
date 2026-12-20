"""The simulate stage's tier handling, on small grids."""
from __future__ import annotations

from excerptbench import costs, simulate
from excerptbench.costs import PROFILES, Call, Line, Regime, bill, extra_call, extra_prompt, hold


def test_break_even_table_scales_r_by_the_tier_when_every_call_is_above():
    recs = {(r["profile"], r["C"], r["T"], r["a"]): r for r in simulate.break_even_table()}
    for name, c, factor in (("haiku-5.5", 150000, 5), ("haiku-5.5", 50000, 1), ("sonnet-5.5", 150000, 1)):
        p, g = PROFILES[name], Regime(c, 10, 150)
        r = recs[(name, c, 10, 150)]
        assert r["tier_factor"] == factor
        assert r["R"] == factor * extra_call(extra_prompt(g, 800), 150, 10, p)
        assert r["h"] == factor * hold(10, p)
        # F* depends only on price ratios.
        assert r["F*_remainder_q0.3"] == costs.break_even(800, 0.3, g, p, "remainder")


def test_straddling_sessions_are_detected():
    haiku, sonnet = PROFILES["haiku-5.5"], PROFILES["sonnet-5.5"]
    lines = [Line(p, 0, 0, 0, 0) for p in (99000, 100000, 100001)]
    assert simulate._straddles(lines, haiku) and not simulate._straddles(lines[:2], haiku)
    assert not simulate._straddles(lines[2:], haiku) and not simulate._straddles(lines, sonnet)


def test_lookup_costs_flag_and_price_straddling_sessions(monkeypatch):
    # At C = 97,000 one lookup of a 4,000-token file pushes later calls over 100,000.
    monkeypatch.setattr(simulate, "ONLINE_GRID", {
        "C": (5000, 97000), "F": (4000,), "P": (800,), "a": (150,), "K": (1, 2), "s": (1,), "T_end": (1,)})
    recs = simulate.lookup_costs()
    haiku = {(r["C"], r["K"]): r for r in recs if r["profile"] == "haiku-5.5"}
    assert haiku[(97000, 1)]["straddling"] and haiku[(97000, 2)]["straddling"]
    assert not haiku[(5000, 1)]["straddling"]
    assert not any(r["straddling"] for r in recs if r["profile"] != "haiku-5.5")
    # Whole at K = 1 by hand on the ledger: calls (u 50, a 150), (F, e 100), (d 100, e 100).
    p, c = PROFILES["haiku-5.5"], 97000
    calls = [Call(50, 150), Call(4000, 100), Call(100, 100)]
    empty = [Call(50, 150), Call(0, 100), Call(100, 100)]
    want = bill(calls, p, c).total - bill(empty, p, c).total
    assert bill(calls, p, c).lines[1].prompt == 101200  # over the threshold
    assert haiku[(97000, 1)]["whole"] == want
    summary = simulate.online_summary(recs)
    assert summary["straddling_by_profile"] == {"haiku-5.5": 2, "sonnet-5.5": 0, "opus-5.5": 0,
                                                "fable-5.2": 0}


def test_ledger_check_covers_all_three_classes(monkeypatch):
    monkeypatch.setattr(simulate, "CHECK_C", (5000, 95000, 150000))
    monkeypatch.setattr(simulate, "T_VALUES", (1,))
    monkeypatch.setattr(simulate, "A_VALUES", (150,))
    lc = simulate.ledger_check()
    assert lc["mismatches"] == 0 and lc["below"] and lc["above"] and lc["straddling"]
    assert lc["checked"] == lc["below"] + lc["above"] and lc["cases"] == lc["checked"] + lc["straddling"]
    # Above the threshold only haiku-5.5 at C = 150,000: 3 file sizes, 2 partial sizes, 5 cases each.
    assert lc["above"] == 3 * 2 * 5
