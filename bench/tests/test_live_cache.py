"""Cache discipline: warm-ups, cold starts and attempts, keep-alives, cache_ok."""
from __future__ import annotations

import math

from test_live_support import block, make_run, make_runner, of, prefix_tokens, records, sessions_by_id

from excerptbench import tokens
from excerptbench.live.fake import FakeClient, FakeClock, Fault


def test_warmup_measures_the_prefix(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "index"), later=1)])
    r, client, _ = make_runner(run)
    assert r.run() == 0
    recs = records(run.run_dir)
    warm = [c for c in of(recs, "call") if c.purpose == "warmup"]
    assert [c.key["family"] for c in warm] == ["read", "index"]
    prefixes = {p.family: p.prefix_tokens for p in of(recs, "prefix") if p.source == "warmup"}
    estimates = {p.family: p.prefix_tokens for p in of(recs, "prefix") if p.source == "estimate"}
    for c in warm:
        req = next(e["request"] for e in client.log if e["response"] is not None
                   and e["response"].request_id == c.request_id)
        size = prefix_tokens(req)
        assert prefixes[c.key["family"]] == estimates[c.key["family"]] == size
        assert c.usage["cache_creation_input_tokens"] == size and c.usage["cache_read_input_tokens"] == 0
        assert c.usage["input_tokens"] == tokens.count("warm-up") and c.output_tokens == 0
        assert c.stop_reason == "max_tokens" and c.content == [] and c.session is None
    for s in sessions_by_id(recs).values():  # first calls read the warmed prefix
        assert s["calls"][0].usage["cache_read_input_tokens"] == prefixes[s["start"].key["family"]]


def _first_call(i):
    return i.purpose == "lookup" and i.call == 0


def test_cold_start_is_requeued_with_a_new_attempt(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=1)])
    client = FakeClient(clock=FakeClock(), faults=[Fault("cold", _first_call, 1)])
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    recs = records(run.run_dir)
    starts, ends = of(recs, "session_start"), of(recs, "session_end")
    assert [s.key["attempt"] for s in starts] == [0, 1]
    assert [e.status for e in ends] == ["cold_start", "ok"]
    assert starts[0].nonce != starts[1].nonce
    calls = of(recs, "call")
    assert [c.purpose for c in calls] == ["warmup", "lookup", "warmup", "lookup", "lookup", "later"]
    cold = calls[1]
    assert cold.usage["cache_read_input_tokens"] == 0 and cold.usd > 0 and ends[0].usd == cold.usd
    assert calls[3].usage["cache_read_input_tokens"] == calls[2].usage["cache_read_input_tokens"] > 0
    # the cold call counts toward spend
    stop = of(recs, "run_stop")[0]
    assert stop.spent_usd == math.fsum(c.usd for c in calls) and stop.sessions_left == 0


def test_cold_starts_stop_at_the_attempt_limit(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=1)])
    client = FakeClient(clock=FakeClock(), faults=[Fault("cold", _first_call, 99)])
    r, client, _ = make_runner(run, client)
    assert r.run() == 2  # done, but a session has used all its attempts
    recs = records(run.run_dir)
    assert [s.key["attempt"] for s in of(recs, "session_start")] == [0, 1, 2]
    assert [e.status for e in of(recs, "session_end")] == ["cold_start"] * 3
    stop = of(recs, "run_stop")[0]
    assert (stop.reason, stop.sessions_done, stop.sessions_left) == ("done", 0, 1)
    # a later invocation does not try again
    r2, client2, _ = make_runner(run, FakeClient(clock=FakeClock()))
    assert r2.run() == 2
    assert not client2.requests
    start = of(records(run.run_dir), "run_start")[-1]
    assert start.selection["exhausted"] == 1 and start.selection["pending"] == 0


def test_keepalive_after_the_idle_time(tmp_path):
    # read (whole) and grep sessions alternate: q0 whole, q0 grep, q1 grep, q1 whole;
    # each call takes 60 s, so the read prefix sits idle while the two grep sessions run.
    run = make_run(tmp_path, [block(arms=("whole", "grep"), questions=2, later=2)])
    clock = FakeClock()
    client = FakeClient(clock=clock, latency=60.0)
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    recs = records(run.run_dir)
    order = [(s.key["arm"], s.key["qid"]) for s in of(recs, "session_start")]
    assert [a for a, _ in order] == ["whole", "grep", "grep", "whole"]
    calls = of(recs, "call")
    # one warm-up per family; after that, keep-alives kept both prefixes alive
    assert [c.key["family"] for c in calls if c.purpose == "warmup"] == ["read", "grep"]
    keep = [c for c in calls if c.purpose == "keepalive"]
    assert {c.key["family"] for c in keep} == {"read", "grep"}
    times = {e["response"].request_id: e["t"] for e in client.log if e["response"] is not None}
    arm_of = {"read": "whole", "grep": "grep"}
    for c in keep:
        fam = c.key["family"]
        touches = [times[x.request_id] for x in calls
                   if (x.key is not None and x.key["family"] == fam and x is not c)
                   or (x.purpose == "lookup" and x.index == 0 and x.session.split("/")[3] == arm_of[fam])]
        k = times[c.request_id]
        assert 200 <= k - max(t for t in touches if t < k) < 300  # sent after 200 s idle, before expiry
        assert c.cache_ok is True and c.usage["cache_creation_input_tokens"] == 0
        assert c.usage["cache_read_input_tokens"] == c.expected_read
    last_whole = sessions_by_id(recs)[of(recs, "session_start")[3].session]
    assert last_whole["end"].status == "ok"
    assert last_whole["calls"][0].usage["cache_read_input_tokens"] == keep[0].usage["cache_read_input_tokens"]
    assert not [e for e in of(recs, "session_end") if e.status == "cold_start"]


def test_cache_ok_is_false_after_an_entry_expires_mid_session(tmp_path):
    run = make_run(tmp_path, [block(arms=("nodes",), later=3)])
    client = FakeClient(clock=FakeClock(), faults=[
        Fault("expire", lambda i: i.purpose == "later" and i.later == 2)])
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    (s,) = sessions_by_id(records(run.run_dir)).values()
    calls = s["calls"]
    assert calls[0].expected_read is None and calls[0].cache_ok is None
    for prev, c in zip(calls, calls[1:]):
        assert c.expected_read == prev.prompt_tokens
    flags = [(c.later_index, c.cache_ok) for c in calls[1:]]
    assert (2, False) in flags and all(ok for li, ok in flags if li != 2)
    expired = [c for c in calls if c.later_index == 2][0]
    assert expired.usage["cache_read_input_tokens"] == 0
    assert s["end"].status == "ok" and s["end"].later_done == 3
