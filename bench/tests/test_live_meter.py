"""Metering of usage, the worst-case bound, and the spend cap."""
from __future__ import annotations

import math
import random
import threading
from fractions import Fraction

import pytest
from test_live_support import CQA_TRAIN, QASPER_TRAIN, block, make_run, make_runner, of, records

from excerptbench import costs
from excerptbench.live import journal as jn
from excerptbench.live import meter, plan
from excerptbench.live.fake import FakeClient, FakeClock, Fault
from excerptbench.live.meter import BudgetExceeded, SpendTracker, UsageError

SONNET = costs.PROFILES["sonnet-5.5"]
HAIKU = costs.PROFILES["haiku-5.5"]


def _usage(inp=0, w5=0, w1=0, read=0, out=0, split=True):
    u = {"input_tokens": inp, "cache_creation_input_tokens": w5 + w1, "cache_read_input_tokens": read,
         "output_tokens": out}
    if split:
        u["cache_creation"] = {"ephemeral_5m_input_tokens": w5, "ephemeral_1h_input_tokens": w1}
    return u


def test_every_usage_category_is_priced():
    m = meter.price(_usage(inp=100, w5=1000, read=5000, out=200), SONNET)
    # 100 + 1.25 * 1000 + 0.05 * 5000 + 5 * 200
    assert m.units == Fraction(2600) and m.prompt_tokens == 6100 and m.tier_factor == 1
    assert m.usd == 2600 * 2.0 / 1e6 and m.flags == ()
    assert (m.input_tokens, m.write_5m, m.write_1h, m.cache_read, m.output_tokens) == (100, 1000, 0, 5000, 200)
    fable = meter.price(_usage(inp=3, w5=40, read=1000, out=10), costs.PROFILES["fable-5.2"])
    assert fable.units == 3 + Fraction(5, 4) * 40 + Fraction(1, 40) * 1000 + 50


def test_the_tier_applies_above_the_threshold_only():
    below = meter.price(_usage(w5=100, read=99900, out=10), HAIKU)
    above = meter.price(_usage(w5=101, read=99900, out=10), HAIKU)
    assert below.prompt_tokens == 100000 and below.tier_factor == 1
    assert below.units == Fraction(5, 4) * 100 + Fraction(1, 10) * 99900 + 50
    assert above.prompt_tokens == 100001 and above.tier_factor == 5
    assert above.units == (Fraction(5, 4) * 101 + Fraction(1, 10) * 99900 + 50) * 5
    # input tokens count toward the prompt as well
    assert meter.price(_usage(inp=2, w5=100, read=99900), HAIKU).tier_factor == 5


def test_hour_writes_are_priced_and_flagged():
    m = meter.price(_usage(w5=600, w1=400, read=10, out=1), SONNET)
    assert m.units == Fraction(5, 4) * 600 + 2 * 400 + Fraction(1, 20) * 10 + 5
    assert m.flags == ("hour_writes",) and m.write_1h == 400 and m.cache_write == 1000


def test_a_missing_breakdown_counts_as_five_minute_writes():
    for usage in (_usage(w5=800, read=10, split=False),
                  {**_usage(w5=800, read=10, split=False), "cache_creation": None}):
        m = meter.price(usage, SONNET)
        assert m.write_5m == 800 and m.write_1h == 0 and m.flags == ("no_breakdown",)
        assert m.units == Fraction(5, 4) * 800 + Fraction(1, 20) * 10
    nothing = meter.price({"input_tokens": 5, "output_tokens": 0}, SONNET)
    assert nothing.units == 5 and nothing.flags == ()
    odd = meter.price({**_usage(w5=10, read=0), "cache_creation_input_tokens": 50}, SONNET)
    assert "creation_breakdown_mismatch" in odd.flags and odd.write_5m == 50


def test_bad_usage_is_refused():
    for bad in (None, {}, {"input_tokens": 1}, {"input_tokens": -1, "output_tokens": 0},
                {"input_tokens": True, "output_tokens": 0}, {"input_tokens": 1.5, "output_tokens": 0},
                {"input_tokens": 1, "output_tokens": 0, "cache_read_input_tokens": "9"}):
        with pytest.raises(UsageError):
            meter.price(bad, SONNET)


def test_the_worst_case_bounds_every_usage_within_it():
    rng = random.Random(7)
    for name in costs.CACHED:
        p = costs.PROFILES[name]
        for _ in range(300):
            bound = rng.choice([500, 5000, 99990, 100000, 100001, 160000])
            max_tokens = rng.choice([0, 1, 8192])
            parts = [rng.random() for _ in range(4)]
            scale = bound / sum(parts) * rng.random()
            inp, w5, w1, read = (int(x * scale) for x in parts)
            out = rng.randint(0, max_tokens)
            usage = _usage(inp, w5, w1, read, out)
            assert meter.price(usage, p).usd <= meter.worst_case(p, bound, max_tokens)
    # exactly: the whole prompt at the dearest price (a 1-hour write), output in full, tier of the bound
    assert meter.worst_case(HAIKU, 100001, 100) == HAIKU.usd((2 * 100001 + 5 * 100) * 5)


def test_spend_tracker_accounting():
    t = SpendTracker(1.0)
    a = t.reserve(0.4, "s")
    b = t.reserve(0.5)
    with pytest.raises(BudgetExceeded):
        t.reserve(0.2)
    assert t.settle(a, 0.1, "s") and t.spent == Fraction(0.1)
    t.release(b)
    c = t.reserve(0.8)
    assert t.charge(c) == 0.8 and t.spent == Fraction(0.1) + Fraction(0.8)
    with pytest.raises(RuntimeError):
        t.release(c)
    d = t.reserve(0.05)
    assert not t.settle(d, 0.06)  # more than reserved: recorded, and no more reservations
    with pytest.raises(BudgetExceeded):
        t.reserve(0.0)
    # admission keeps room for what running sessions still expect
    t2 = SpendTracker(9.0, spent_usd=4.0)
    assert t2.admit("a", 2.0)  # 4 + 1.5 * 2 = 7 fits in 9; 3 is committed to a
    assert not t2.admit("b", 2.0)  # 4 + 3 + 3 = 10 does not
    r = t2.reserve(1.0, "a")
    assert t2.settle(r, 1.0, "a")  # a has used 1 of its 3
    assert not t2.admit("b", 1.5)  # 5 spent + 2 still expected by a + 2.25 = 9.25
    assert t2.admit("c", 1.0)  # 5 + 2 + 1.5 = 8.5
    t2.finish("a")
    t2.finish("c")
    assert t2.admit("b", 2.0) and t2.spent == 5  # 5 + 3 = 8
    # an amount exactly at the cap fits
    t3 = SpendTracker(0.75)
    t3.settle(t3.reserve(0.5), 0.5)
    assert t3.reserve(0.25).amount == Fraction(1, 4)


def test_spend_tracker_is_thread_safe():
    t = SpendTracker(1.0)
    ok = []
    step = 2.0 ** -10  # exact in binary, so exactly 1024 steps fit

    def worker():
        for _ in range(500):
            try:
                r = t.reserve(step)
            except BudgetExceeded:
                continue
            t.settle(r, step)
            ok.append(1)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    assert t.spent == t.cap and t.reserved == 0 and len(ok) == 1024


def _adversarial(ttl):
    # every byte counts as a token (prompts about four times the estimate), every call outputs
    # max_tokens (400 here), every lookup asks for more; with ttl 0 nothing is ever read from
    # the cache, so every prompt token is written
    return FakeClient(clock=FakeClock(), count=lambda s: len(s.encode("utf-8")), ttl=ttl,
                      out_tool=400, out_answer=400, out_later=400, follow_up=1.0, real_delay=0.0005)


def _spend(recs):
    # correctly rounded, as the tracker sums exactly
    return math.fsum([c.usd for c in of(recs, "call")] + [e.charged_usd for e in of(recs, "call_error")])


@pytest.mark.parametrize("ttl", [300, 0])
def test_the_cap_is_never_exceeded_under_adversarial_costs_and_many_workers(tmp_path, ttl):
    run = make_run(tmp_path, [block(corpora=(QASPER_TRAIN, CQA_TRAIN), questions=3, later=3)],
                   max_tokens=400)
    cap = 0.05
    r, client, _ = make_runner(run, _adversarial(ttl), cap=cap, workers=8)
    assert r.run() == 3
    recs = records(run.run_dir)
    stop = of(recs, "run_stop")[0]
    assert stop.reason == "budget" and stop.sessions_left > 0
    spent = _spend(recs)
    assert spent <= cap and r.tracker.spent <= Fraction(cap)
    assert stop.spent_usd == pytest.approx(spent, rel=1e-12)
    # every call cost no more than its reservation, and its prompt was within the bound
    reserved = {x.rid: x for x in of(recs, "reserve")}
    assert all(c.usd <= reserved[c.rid].usd for c in of(recs, "call"))
    assert all(c.prompt_tokens <= reserved[c.rid].prompt_bound for c in of(recs, "call"))
    statuses = {e.status for e in of(recs, "session_end")}
    # which sessions the cap cuts short depends on the timing of the threads
    assert statuses <= ({"ok", "budget"} if ttl else {"cold_start", "budget"})
    # resume with the same cap: earlier spend counts, nothing more fits
    r2, client2, _ = make_runner(run, _adversarial(ttl), cap=cap, workers=8)
    assert r2.run() == 3
    recs2 = records(run.run_dir)
    assert of(recs2, "run_start")[-1].spent_before == pytest.approx(spent, rel=1e-12)
    assert _spend(recs2) <= cap


def test_resume_counts_earlier_spend(tmp_path):
    run = make_run(tmp_path, [block(corpora=(QASPER_TRAIN,), questions=2, later=2)])
    r, client, _ = make_runner(run, cap=0.004)
    first = r.run()
    recs = records(run.run_dir)
    spent1 = _spend(recs)
    assert first == 3 and 0 < spent1 <= 0.004
    r2, _, _ = make_runner(run, cap=1.0)
    assert r2.run() == 0
    recs2 = records(run.run_dir)
    starts = of(recs2, "run_start")
    assert starts[1].spent_before == pytest.approx(spent1, rel=1e-12)
    stops = of(recs2, "run_stop")
    assert stops[1].spent_usd == pytest.approx(_spend(recs2), rel=1e-12)
    assert stops[1].spent_this_run == pytest.approx(_spend(recs2) - spent1, rel=1e-9)


def test_sessions_are_not_started_when_they_would_not_fit(tmp_path):
    # a long session, so that 1.5 times its expected cost, not the worst case of one request,
    # is what decides
    run = make_run(tmp_path, [block(arms=("whole",), later=40)], max_tokens=600)
    s = run.sessions[0]
    expected = plan.session_estimate(run, s, plan.Assumptions()).usd
    r, client, _ = make_runner(run, cap=1.4 * expected)
    assert r.run() == 3
    recs = records(run.run_dir)
    assert not of(recs, "session_start") and not client.requests
    stop = of(recs, "run_stop")[0]
    assert stop.reason == "budget" and stop.sessions_left == 1 and stop.spent_usd == 0
    r2, client2, _ = make_runner(run, cap=1.6 * expected)
    assert r2.run() == 0
    recs = records(run.run_dir)
    assert [e.status for e in of(recs, "session_end")] == ["ok"]
    assert len(of(recs, "call")) == 1 + 2 + 40  # warm-up, read and answer, later calls
    assert _spend(recs) <= 1.6 * expected


def test_a_call_over_its_reservation_stops_the_run(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=2)])
    client = FakeClient(clock=FakeClock(), faults=[Fault("huge_usage", lambda i: i.purpose == "lookup")])
    r, client, _ = make_runner(run, client, cap=1e6)
    assert r.run() == 2
    recs = records(run.run_dir)
    stop = of(recs, "run_stop")[0]
    assert stop.reason == "fatal" and "over its reservation" in stop.detail
    assert len([c for c in of(recs, "call") if c.session]) == 1  # nothing was sent after it


def test_a_warm_up_over_its_reservation_stops_the_run_before_any_session(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=1)])
    client = FakeClient(clock=FakeClock(), faults=[Fault("huge_usage", lambda i: i.purpose == "warmup")])
    r, client, _ = make_runner(run, client, cap=1e6)
    assert r.run() == 2
    recs = records(run.run_dir)
    assert len(client.requests) == 1 and not of(recs, "session_start")
    assert of(recs, "run_stop")[0].reason == "fatal"
    # the session did not use an attempt
    assert jn.state(recs).attempts == {}
