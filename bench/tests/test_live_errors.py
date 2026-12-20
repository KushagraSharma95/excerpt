"""Error handling: every error class leads to its stated outcome, with the fake client and clock."""
from __future__ import annotations

import pytest
from test_live_support import CQA_TRAIN, QASPER_TRAIN, block, make_run, make_runner, of, records

from excerptbench.live import journal as jn
from excerptbench.live.fake import FakeClient, FakeClock, Fault
from excerptbench.live.runner import MAX_PAUSES, MAX_RETRIES, Gate


def _lookup(i):
    return i.purpose == "lookup"


def _client(*faults):
    return FakeClient(clock=FakeClock(), faults=list(faults))


def _times(client):
    """(time, error kind or None) of every request, in order."""
    return [(e["t"], e["error"]) for e in client.log]


def _ends(recs):
    return [e.status for e in of(recs, "session_end")]


def test_the_gate_backs_off_exponentially_and_honours_retry_after():
    clock = FakeClock(0.0)
    g = Gate(clock)
    assert g.pause(None) and g.resume_at == 1.0
    assert g.pause(None) and g.resume_at == 1.0 and g.pauses == 1  # a pause is running: no new one
    g.wait(lambda: False)
    assert clock.time() == 1.0
    assert g.pause(None) and g.resume_at == 3.0  # 2 s
    clock.advance(2.0)
    assert g.pause(30.0) and g.resume_at == 33.0  # retry-after is longer than 4 s
    clock.advance(30.0)
    for n in range(4, MAX_PAUSES + 1):
        assert g.pause(None) and g.resume_at == clock.time() + min(120.0, 2.0 ** (n - 1))
        clock.advance(g.resume_at - clock.time())
    assert not g.pause(None)  # the ninth without a success
    g.success()
    assert g.pause(None) and g.resume_at == clock.time() + 1.0
    # a worker that waits is released when the run stops
    g.wait(lambda: True)


def test_rate_limits_pause_with_backoff_and_honour_retry_after(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=1)])
    client = _client(Fault("rate_limit", lambda i: _lookup(i) and i.call == 1, times=3),
                     Fault("overloaded", lambda i: i.purpose == "later", times=1, retry_after=45.0))
    r, client, clock = make_runner(run, client)
    assert r.run() == 0
    recs = records(run.run_dir)
    assert _ends(recs) == ["ok"]
    errors = of(recs, "call_error")
    assert [(e.kind, e.status, e.retry, e.charged_usd) for e in errors] == \
        [("rate_limit", 429, True, 0.0)] * 3 + [("overloaded", 529, True, 0.0)]
    t = _times(client)
    kinds = [k for _, k in t]
    assert kinds == [None, None, "rate_limit", "rate_limit", "rate_limit", None, "overloaded", None]
    gaps = [t[i + 1][0] - t[i][0] for i in range(len(t) - 1)]
    assert gaps[2:5] == [1.0, 2.0, 4.0]  # exponential backoff
    assert gaps[6] == 45.0  # retry-after; the success in between reset the backoff
    # nothing is charged for a rejected request and its reservation is released
    assert r.tracker.reserved == 0
    assert r.tracker.spent_usd == pytest.approx(sum(c.usd for c in of(recs, "call")), rel=1e-12)


def _after_first():
    seen = []

    def when(info):
        seen.append(info)
        return len(seen) > 1

    return when


def test_eight_pauses_without_a_success_stop_the_run(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=1)])
    # every request after the first warm-up is refused, keep-alives included
    client = _client(Fault("rate_limit", _after_first(), times=99))
    lines = []
    r, client, _ = make_runner(run, client, out=lines)
    assert r.run() == 3
    recs = records(run.run_dir)
    errors = of(recs, "call_error")
    assert len(errors) == MAX_PAUSES + 1 and [e.retry for e in errors] == [True] * MAX_PAUSES + [False]
    stop = of(recs, "run_stop")[0]
    assert stop.reason == "rate_limit" and stop.sessions_left == 2
    assert _ends(recs) == ["error"]  # the second session never started
    assert len(client.requests) == 1 + MAX_PAUSES + 1  # the warm-up, then the attempts
    assert "stopped: rate_limit" in " ".join(lines)
    # a later invocation resumes
    r2, _, _ = make_runner(run)
    assert r2.run() == 0


def test_a_bad_request_ends_the_session_without_retry(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=2)])
    client = _client(Fault("bad_request", lambda i: i.purpose == "later" and i.later == 2, times=1))
    r, client, _ = make_runner(run, client)
    assert r.run() == 3  # one session is unfinished and a later invocation retries it
    recs = records(run.run_dir)
    sessions = of(recs, "session_end")
    assert [(e.status, e.later_done) for e in sessions] == [("error", 1), ("ok", 2)]
    assert "bad_request (400)" in sessions[0].error
    errors = of(recs, "call_error")
    assert [(e.kind, e.status, e.retry, e.later_index) for e in errors] == [("bad_request", 400, False, 2)]
    assert len([e for e in client.log if e["error"]]) == 1
    assert of(recs, "run_stop")[0].reason == "done"


def test_five_consecutive_session_errors_are_fatal(tmp_path):
    run = make_run(tmp_path, [block(corpora=(QASPER_TRAIN, CQA_TRAIN), later=1)])
    assert len(run.sessions) == 8
    client = _client(Fault("bad_request", _lookup, times=99))
    r, client, _ = make_runner(run, client)
    assert r.run() == 2
    recs = records(run.run_dir)
    assert _ends(recs) == ["error"] * 5
    stop = of(recs, "run_stop")[0]
    assert stop.reason == "fatal" and "5 consecutive session errors" in stop.detail
    # a success in between resets the count
    run2 = make_run(tmp_path, [block(corpora=(QASPER_TRAIN, CQA_TRAIN), later=1)], run_dir="run2")
    seen = []

    def every_fifth_ok(i):
        if i.purpose != "lookup" or i.call != 0:
            return False
        seen.append(i.nonce)
        return len(seen) % 5 != 0

    r2, _, _ = make_runner(run2, _client(Fault("bad_request", every_fifth_ok, times=99)))
    assert r2.run() == 3
    assert _ends(records(run2.run_dir)) == ["error"] * 4 + ["ok"] + ["error"] * 3


@pytest.mark.parametrize("kind,status", [("auth", 401), ("permission", 403), ("billing", 402)])
def test_auth_permission_and_billing_errors_stop_at_once(tmp_path, kind, status):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=1)])
    r, client, _ = make_runner(run, _client(Fault(kind, lambda i: _lookup(i) and i.call == 1)))
    assert r.run() == 2
    recs = records(run.run_dir)
    assert client.log[-1]["error"] == kind  # nothing was sent after it
    errors = of(recs, "call_error")
    assert len(errors) == 1 and errors[0].status == status and not errors[0].retry
    stop = of(recs, "run_stop")[0]
    assert stop.reason == "fatal" and f"({status})" in stop.detail
    assert _ends(recs) == ["error"]


def test_auth_error_on_the_warm_up(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=1)])
    r, client, _ = make_runner(run, _client(Fault("auth", lambda i: i.purpose == "warmup")))
    assert r.run() == 2
    recs = records(run.run_dir)
    assert len(client.requests) == 1 and not of(recs, "session_start")
    assert of(recs, "run_stop")[0].reason == "fatal"


def test_the_api_spend_limit_stops_with_budget(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=1)])
    r, client, _ = make_runner(run, _client(Fault("spend_limit", lambda i: i.purpose == "later")))
    assert r.run() == 3
    recs = records(run.run_dir)
    assert client.log[-1]["error"] == "spend_limit"
    stop = of(recs, "run_stop")[0]
    assert stop.reason == "budget" and "spend limit" in stop.detail
    assert _ends(recs) == ["budget"]
    assert of(recs, "call_error")[0].kind == "spend_limit"
    r2, _, _ = make_runner(run)
    assert r2.run() == 0  # resumed later, the session is retried


def test_server_errors_are_retried_then_end_the_session(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=1)])
    client = _client(Fault("server", lambda i: _lookup(i) and i.call == 0, times=2))
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    recs = records(run.run_dir)
    assert [(e.kind, e.retry) for e in of(recs, "call_error")] == [("server", True)] * 2
    t = _times(client)
    i = [k for _, k in t].index("server")
    assert [t[i + 1][0] - t[i][0], t[i + 2][0] - t[i + 1][0]] == [1.0, 2.0]
    assert _ends(recs) == ["ok", "ok"]
    # always failing: four retries, then a session error
    run2 = make_run(tmp_path, [block(arms=("whole",), later=1)], run_dir="run2")
    r2, client2, _ = make_runner(run2, _client(Fault("server", _lookup, times=99)))
    assert r2.run() == 3
    recs2 = records(run2.run_dir)
    errors = of(recs2, "call_error")
    assert len(errors) == MAX_RETRIES + 1 and [e.retry for e in errors] == [True] * MAX_RETRIES + [False]
    assert _ends(recs2) == ["error"]


def test_connection_errors_are_charged_only_when_the_request_may_have_been_sent(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=1)])
    client = _client(Fault("connection", lambda i: _lookup(i) and i.call == 0, times=1),
                     Fault("connection_unsent", lambda i: i.purpose == "later", times=1))
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    recs = records(run.run_dir)
    errors = of(recs, "call_error")
    reserved = {x.rid: x.usd for x in of(recs, "reserve")}
    assert [(e.kind, e.retry) for e in errors] == [("connection", True)] * 2
    assert errors[0].charged_usd == reserved[errors[0].rid] > 0
    assert errors[1].charged_usd == 0
    calls = of(recs, "call")
    assert r.tracker.spent_usd == pytest.approx(sum(c.usd for c in calls) + errors[0].charged_usd, rel=1e-12)
    st = jn.state(recs)
    assert st.charged_usd == errors[0].charged_usd and st.unsettled_usd == 0
    assert _ends(recs) == ["ok"]


def test_timeouts_are_retried_once_and_charged(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole",), later=1)])
    r, client, _ = make_runner(run, _client(Fault("timeout", lambda i: i.purpose == "later", times=1)))
    assert r.run() == 0
    errors = of(records(run.run_dir), "call_error")
    assert [(e.kind, e.retry) for e in errors] == [("timeout", True)] and errors[0].charged_usd > 0
    run2 = make_run(tmp_path, [block(arms=("whole",), later=1)], run_dir="run2")
    r2, _, _ = make_runner(run2, _client(Fault("timeout", lambda i: i.purpose == "later", times=9)))
    assert r2.run() == 3
    recs2 = records(run2.run_dir)
    assert [(e.kind, e.retry) for e in of(recs2, "call_error")] == [("timeout", True), ("timeout", False)]
    assert all(e.charged_usd > 0 for e in of(recs2, "call_error"))
    assert [(e.status, e.later_done) for e in of(recs2, "session_end")] == [("error", 0)]


@pytest.mark.parametrize("fault,status", [("refusal", "refusal"), ("max_tokens", "truncated"),
                                          ("unexpected_stop", "unexpected_stop")])
def test_stop_reasons_end_the_session(tmp_path, fault, status):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=2)])
    client = _client(Fault(fault, lambda i: _lookup(i) and i.call == 1, times=1),
                     Fault(fault, lambda i: i.purpose == "later" and i.later == 2, times=1))
    r, client, _ = make_runner(run, client)
    assert r.run() == 0  # these are finished sessions
    ends = of(records(run.run_dir), "session_end")
    assert [(e.status, e.lookup_calls, e.later_done) for e in ends] == [(status, 2, 0), (status, 2, 1)]
    stops = [c.stop_reason for c in of(records(run.run_dir), "call") if c.session == ends[0].session]
    assert stops[-1] == {"refusal": "refusal", "max_tokens": "max_tokens",
                         "unexpected_stop": "pause_turn"}[fault]


def _results(client):
    """tool_use_id -> the tool_result text the model got."""
    out = {}
    for e in client.log:
        for m in e["request"]["messages"]:
            if m["role"] == "user" and isinstance(m["content"], list):
                for b in m["content"]:
                    out[b["tool_use_id"]] = (b["content"], b.get("is_error", False))
    return out


def test_unknown_tools_and_malformed_input_get_error_results(tmp_path):
    run = make_run(tmp_path, [block(arms=("whole", "grep", "index"), later=0)])
    first_tool = {"whole": "read_file", "grep": "grep", "index": "excerpt_index"}
    client = _client(Fault("unknown_tool", lambda i: _lookup(i) and i.call == 0, times=1),
                     Fault("malformed", lambda i: _lookup(i) and i.call == 0, times=3))
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    recs = records(run.run_dir)
    results = _results(client)
    by_session = {}
    for t in of(recs, "tool"):
        by_session.setdefault(t.session, []).append(t)
    starts = of(recs, "session_start")
    assert [x.key["arm"] for x in starts] == [s.arm for s in run.sessions]
    for n, start in enumerate(starts):
        t = by_session[start.session][0]
        text, is_error = results[t.tool_use_id]
        assert t.call_index == 0 and t.error and is_error
        if n == 0:
            assert t.name == "delete_file"
            assert text.startswith("Unknown tool: delete_file. The available tools are ")
        else:
            assert t.name == first_tool[start.key["arm"]]
            assert text.startswith(f"Invalid input for {t.name}: ")
    assert _ends(recs) == ["ok"] * 3  # the model went on and answered


def test_tool_calls_in_later_turns_are_answered_and_flagged(tmp_path):
    run = make_run(tmp_path, [block(arms=("grep",), later=2)])
    r, client, _ = make_runner(run, _client(Fault("later_tool", lambda i: i.purpose == "later" and i.later == 1)))
    assert r.run() == 0
    recs = records(run.run_dir)
    end = of(recs, "session_end")[0]
    assert end.status == "ok" and end.later_done == 2 and end.later_tool_calls == 1
    later_tools = [t for t in of(recs, "tool") if t.phase == "later"]
    assert len(later_tools) == 1 and later_tools[0].later_index == 1 and not later_tools[0].error
    # the tool results of a later turn are not counted as delivered for the lookup
    assert end.tool_messages == len([t for t in of(recs, "tool") if t.phase == "lookup"
                                     and t.tool_use_id is not None and t.message_index <= end.tool_messages])
    # a model that keeps calling tools in a later turn ends the session
    run2 = make_run(tmp_path, [block(arms=("grep",), later=2)], run_dir="run2")
    r2, _, _ = make_runner(run2, _client(Fault("later_tool", lambda i: i.purpose == "later", times=99)))
    assert r2.run() == 0
    end2 = of(records(run2.run_dir), "session_end")[0]
    assert (end2.status, end2.later_done, end2.later_tool_calls) == ("tool_cap", 0, 3)


# ---------------------------------------------------------------- the client module, without the SDK

def test_status_kinds_and_retry_after():
    from excerptbench.live.client import SPEND_LIMIT_CODE, kind_of_status, retry_after

    assert [kind_of_status(s, None) for s in (400, 401, 402, 403, 404, 408, 409, 413, 429, 500, 503, 529)] == \
        ["bad_request", "auth", "billing", "auth", "bad_request", "server", "server", "bad_request",
         "rate_limit", "server", "server", "overloaded"]
    assert kind_of_status(429, SPEND_LIMIT_CODE) == "spend_limit"
    assert kind_of_status(429, "something_else") == "rate_limit"
    assert retry_after({"retry-after": "12"}) == 12.0
    assert retry_after({"retry-after-ms": "250", "retry-after": "12"}) == 0.25
    assert retry_after({"retry-after": "Sun, 13 Dec 2026 10:00:30 GMT"}, now=1797156000.0) == 30.0
    assert retry_after({"retry-after": "Sun, 13 Dec 2026 10:00:30 GMT"}, now=1797156100.0) == 0.0
    assert retry_after({"retry-after": "soon"}) is None and retry_after({}) is None


def test_purge_and_build_without_the_sdk(monkeypatch):
    import sys

    from excerptbench.live import client as client_mod

    env = {"ANTHROPIC_BASE_URL": "x", "ANTHROPIC_AUTH_TOKEN": "y", "ANTHROPIC_API_KEY": "z",
           "ANTHROPIC_PROFILE": "p", "ANTHROPIC_CUSTOM_HEADERS": "h", "EXCERPTBENCH_ANTHROPIC_API_KEY": "k",
           "PATH": "/bin"}
    removed = client_mod.purge_environment(env)
    assert removed == ["ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL",
                       "ANTHROPIC_CUSTOM_HEADERS", "ANTHROPIC_PROFILE"]
    assert env == {"EXCERPTBENCH_ANTHROPIC_API_KEY": "k", "PATH": "/bin"}
    monkeypatch.setitem(sys.modules, "anthropic", None)
    env = {"EXCERPTBENCH_ANTHROPIC_API_KEY": "k", "ANTHROPIC_API_KEY": "z"}
    with pytest.raises(client_mod.ClientError, match="the anthropic SDK is not installed"):
        client_mod.build(environ=env)
    assert env == {"EXCERPTBENCH_ANTHROPIC_API_KEY": "k", "ANTHROPIC_API_KEY": "z"}  # nothing touched


def test_an_internal_error_in_a_worker_stops_the_run(tmp_path, monkeypatch):
    run = make_run(tmp_path, [block(arms=("whole", "nodes"), later=1)])
    r, client, _ = make_runner(run)

    def broken(*args, **kwargs):
        raise KeyError("boom")

    monkeypatch.setattr(r, "ensure", broken)
    assert r.run() == 2
    stop = of(records(run.run_dir), "run_stop")[0]
    assert stop.reason == "fatal" and "internal error in a worker: KeyError" in stop.detail
    assert not client.requests
