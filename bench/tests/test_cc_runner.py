"""The runner end to end with the stand-in agent (ogbench.cc.runner)."""
from __future__ import annotations

import dataclasses
import json
import os
import signal
import time
from fractions import Fraction
from pathlib import Path

import pytest

from test_cc_support import (IDENTIFIERS, MODEL, READ_MORE_STEPS, alive, gone, library_plan, library_split,
                             make_config, observed, quiet, records, sessions, single_plan, stops, tree)

from ogbench import datasets
from ogbench.cc import guard, journal, runner, stream
from ogbench.cc.spec import PROTOCOL, config_hash, profile
from ogbench.cc import plan as plans
from ogbench.live import meter
from ogbench.live import prompts as live_prompts
from ogbench.live.tools import NOTHING_LEFT, Workspace
from ogbench.readers import Prepared

FAST = runner.Timing(timeout_s=60, grace_s=1.0)


@pytest.fixture
def reaper():
    """Run directories whose stand-ins must not outlive the test, whatever happens."""
    run_dirs = []
    yield run_dirs.append
    for run_dir in run_dirs:
        for obs in Path(run_dir).glob("sessions/*/observed.json"):
            data = json.loads(obs.read_text(encoding="utf-8"))
            for pid in [data["pid"]] + data["server_pids"] + ([data["child_pid"]] if data.get("child_pid") else []):
                if alive(pid):
                    os.kill(pid, signal.SIGKILL)


def run(tmp_path, scenario, plan=None, split=None, limit=None, timing=FAST, log=quiet, ack=None, **config_kw):
    split = split or library_split(6)
    plan = plan or single_plan(split)
    cfg = make_config(tmp_path, scenario, **config_kw)
    return runner.run(cfg, plan, split, tmp_path / "run", limit=limit, log=log, ack=ack, _timing=timing)


def expected_reads(split, record, query):
    """The first read's text as the workspace delivers it, judged directly."""
    doc = split.docs[record["doc_id"]]
    question = next(q for q in split.questions if q.qid == record["key"]["qid"])
    path = live_prompts.doc_path(split.dataset, doc.doc_id)
    text = Workspace(record["key"]["arm"], path, Prepared(doc)).call("read_file", {"path": path, "query": query}).text
    j = datasets.judge(datasets.prepare(question, datasets.canon(doc.markdown))[0], text)
    return {"hit": j.hit, "strict": j.strict, "any": j.any, "coverage": j.coverage}


# ---------------------------------------------------------------- a whole trial

def test_a_trial_runs_to_completion(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 3)
    lines = []
    assert run(tmp_path, {}, plan, split, log=lines.append) == 0
    run_dir = tmp_path / "run"
    recs = sessions(run_dir)
    assert [(r["n"], r["key"]["arm"], r["status"], r["final"], r["attempt"]) for r in recs] == \
        [(s["n"], s["arm"], "ok", True, 1) for s in plan["sessions"]]
    start = [r for r in records(run_dir) if r["type"] == "run_start"][0]
    assert start["protocol"] == PROTOCOL and start["plan_hash"] == plans.plan_hash(plan)
    assert start["config_hash"] == config_hash(make_config(tmp_path, {}))
    assert start["preflight"]["version"] == "2.1.326"
    assert stops(run_dir)[-1]["reason"] == "done"
    assert stops(run_dir)[-1]["counts"] == {"this_run": 6, "done": 6, "left": 0}
    for r in recs:
        assert r["flags"] == [] and r["identity"] == [True] and r["fallback"] is False
        assert r["key"] == {"model": MODEL, "dataset": "synthetic", "split": "train", "qid": r["key"]["qid"],
                            "arm": r["key"]["arm"]}
        assert [c["match"] for c in r["tool_calls"]] == [True]
        assert "final" not in r["answer"] and r["answer"]["has_final"] is True and r["exit_code"] == 0
        if r["key"]["arm"] == "whole":
            assert r["first_read"]["whole"] is True and r["tool_calls"][0]["whole"] is True
        else:
            assert r["first_read"]["whole"] is False and len(r["tool_calls"][0]["delivered"]) == 4
        sdir = run_dir / "sessions" / f"{r['n']}-{r['key']['arm']}-a1"
        assert sorted(os.listdir(sdir)) == ["answer.txt", "mcp.json", "observed.json", "session.json", "stderr.txt",
                                            "stream.jsonl", "tool-log.jsonl"]
        assert (sdir / "answer.txt").read_text(encoding="utf-8").endswith("Final answer: as the file says")
    assert len(lines) == 8 and lines[0].startswith("preflight: agent stand-in 2.1.326") and lines[-1].startswith("stopped: done")
    assert lines[1].startswith("session 0 ") and " ok, 2 calls, " in lines[1]
    assert not any("Question" in x or "as the file says" in x or "[request" in x for x in lines)


def test_judgements_match_the_judge(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 2)
    assert run(tmp_path, {}, plan, split) == 0
    for r in sessions(tmp_path / "run"):
        question = next(q for q in split.questions if q.qid == r["key"]["qid"])
        expected = expected_reads(split, r, question.query)
        assert r["first_read"]["judgement"] == expected
        assert r["all_reads"]["judgement"] == expected  # one read only
        assert r["first_read"]["judgement"]["hit"] is True


def test_prices_equal_the_meter(tmp_path):
    assert run(tmp_path, {}) == 0
    r = sessions(tmp_path / "run")[0]
    prof = profile(MODEL)
    metered = [meter.price({"input_tokens": c["input"], "output_tokens": c["output"],
                            "cache_creation_input_tokens": c["write"], "cache_read_input_tokens": c["read"],
                            "cache_creation": {"ephemeral_5m_input_tokens": c["write_5m"],
                                               "ephemeral_1h_input_tokens": c["write_1h"]}}, prof)
               for c in r["calls"]]
    total = sum((m.units for m in metered), Fraction(0))
    assert r["price"] == {"profile": prof.name, "units": float(total), "usd": prof.usd(total),
                          "calls": [{"units": float(m.units), "usd": m.usd, "flags": list(m.flags)} for m in metered],
                          "side": []}
    assert r["price"]["usd"] > 0


def test_every_configurable_model_is_priced(tmp_path):
    split = library_split(1)
    plan = dict(single_plan(split), model="claude-opus-5-5")
    assert run(tmp_path, {}, plan, split, model="claude-opus-5-5") == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "ok" and r["price"]["profile"] == "opus-5.5" and r["price"]["usd"] > 0
    assert "unpriced_call" not in r["flags"] and r["calls"][0]["read"] == 4000


def test_a_call_without_a_profile_keeps_its_tokens_and_gets_no_price():
    call = {"input": 10, "output": 5, "write": 0, "read": 0, "write_5m": 0, "write_1h": 0, "flags": []}
    flags = set()
    priced = runner.price([call], [dict(call, model="claude-mystery-9")], MODEL, flags)
    assert flags == {"unpriced_call"} and priced["profile"] == profile(MODEL).name
    assert priced["side"] == [{"model": "claude-mystery-9", "profile": None, "units": None, "usd": None}]
    assert priced["usd"] == priced["calls"][0]["usd"] > 0
    flags = set()
    priced = runner.price([call], [], "claude-mystery-9", flags)
    assert flags == {"unpriced_call"} and priced["profile"] is None and priced["calls"] == [None]
    assert priced["usd"] == 0.0


@pytest.mark.parametrize("arm", ["nodes", "whole"])
def test_fallback_when_the_agent_reads_more(tmp_path, arm):
    split = library_split(1)
    assert run(tmp_path, {"steps": READ_MORE_STEPS}, single_plan(split, arm=arm), split) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["fallback"] is True and [t["tool"] for t in r["tool_calls"]] == ["read_file", "read_more"]
    assert r["identity"] == [True, True] and r["all_reads"]["whole"] is True
    assert r["first_read"]["whole"] is (arm == "whole")
    log = [json.loads(x) for x in (tmp_path / "run" / "sessions" / f"0-{arm}-a1" / "tool-log.jsonl")
           .read_text(encoding="utf-8").splitlines()]
    if arm == "whole":
        assert log[1]["chars"] == len(NOTHING_LEFT)


# ---------------------------------------------------------------- resume, retry, repeated errors

def test_resume_after_a_limit_never_repeats_a_session(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 2)
    assert run(tmp_path, {}, plan, split, limit=1) == 0
    assert [r["n"] for r in sessions(tmp_path / "run")] == [0]
    assert stops(tmp_path / "run")[-1]["reason"] == "limit"
    assert run(tmp_path, {}, plan, split, limit=2) == 0
    assert [r["n"] for r in sessions(tmp_path / "run")] == [0, 1, 2]
    assert run(tmp_path, {}, plan, split) == 0
    assert run(tmp_path, {}, plan, split) == 0
    recs = sessions(tmp_path / "run")
    assert [r["n"] for r in recs] == [0, 1, 2, 3]
    assert [s["reason"] for s in stops(tmp_path / "run")] == ["limit", "limit", "done", "done"]
    assert stops(tmp_path / "run")[-1]["counts"] == {"this_run": 0, "done": 4, "left": 0}
    assert sorted(os.listdir(tmp_path / "run" / "sessions")) == ["0-" + plan["sessions"][0]["arm"] + "-a1",
                                                                  "1-" + plan["sessions"][1]["arm"] + "-a1",
                                                                  "2-" + plan["sessions"][2]["arm"] + "-a1",
                                                                  "3-" + plan["sessions"][3]["arm"] + "-a1"]


def test_an_error_session_is_retried_with_a_new_nonce(tmp_path, monkeypatch):
    checks = []
    real = guard.read_auth

    def counted(*args, **kw):
        checks.append(1)
        return real(*args, **kw)

    monkeypatch.setattr(guard, "read_auth", counted)
    assert run(tmp_path, {"sessions": {"0-nodes-a1": {"error_result": True}}}) == 0
    recs = sessions(tmp_path / "run")
    assert [(r["attempt"], r["status"], r["final"]) for r in recs] == [(1, "error", False), (2, "ok", True)]
    assert recs[0]["nonce"] != recs[1]["nonce"]
    prompts = [observed(tmp_path / "run", f"0-nodes-a{a}")["argv"] for a in (1, 2)]
    assert [p[p.index("-p") + 1].split("]")[0] for p in prompts] == [f"[request {r['nonce']}" for r in recs]
    assert len(checks) == 2  # the preflight, then again after the error session


def test_two_failing_sessions_in_a_row_stop_the_run(tmp_path):
    split = library_split(6)
    assert run(tmp_path, {"error_result": True}, library_plan(split, 2), split, retries=0) == 4
    recs = sessions(tmp_path / "run")
    assert [(r["n"], r["status"], r["final"]) for r in recs] == [(0, "error", True), (1, "error", True)]
    assert stops(tmp_path / "run")[-1]["reason"] == "errors"


def test_errors_with_retries_count_after_the_last_attempt(tmp_path):
    split = library_split(6)
    assert run(tmp_path, {"crash_after": 3}, library_plan(split, 2), split, retries=1) == 4
    recs = sessions(tmp_path / "run")
    assert [(r["n"], r["attempt"], r["status"], r["final"]) for r in recs] == \
        [(0, 1, "error", False), (0, 2, "error", True), (1, 1, "error", False), (1, 2, "error", True)]
    assert recs[0]["exit_code"] == 3 and recs[0]["result"] is None


def test_a_failed_login_check_after_an_error_is_a_guard_stop(tmp_path, monkeypatch):
    real = guard.read_auth
    calls = []

    def later_refused(*args, **kw):
        calls.append(1)
        return real(*args, **kw) if len(calls) == 1 else guard.AuthInfo(True, "api_key", None, None)

    monkeypatch.setattr(guard, "read_auth", later_refused)
    assert run(tmp_path, {"error_result": True}) == 3
    assert [r["status"] for r in sessions(tmp_path / "run")] == ["error"]
    stop = stops(tmp_path / "run")[-1]
    assert stop["reason"] == "stop:login" and "api_key" in stop["detail"]


# ---------------------------------------------------------------- guard stops

@pytest.mark.parametrize("scenario, reason", [
    ({"api_key_source": "ANTHROPIC_API_KEY", "hang_after": 1}, "api_key"),
    ({"api_key_source": None, "hang_after": 1}, "api_key"),
    ({"extra_tools": ["Bash"], "hang_after": 1}, "foreign_tool"),
    ({"extra_servers": ["github"], "hang_after": 1}, "foreign_server"),
    ({"server_error": "reserved_name", "hang_after": 1}, "server_refused"),
    ({"plugins": [{"name": "helper", "path": "/p"}], "hang_after": 1}, "plugins_loaded"),
    ({"model_override": "claude-sonnet-5-5", "hang_after": 1}, "wrong_model"),
    ({"overage": True, "hang_after": 2}, "overage"),
    ({"limit": True, "hang_after": 2}, "limit_reached"),
])
def test_each_guard_stops_the_run_and_kills_the_agent(tmp_path, reaper, scenario, reason):
    reaper(tmp_path / "run")
    split = library_split(6)
    plan = library_plan(split, 2)
    t0 = time.monotonic()
    assert run(tmp_path, scenario, plan, split) == 3
    assert time.monotonic() - t0 < 30
    recs = sessions(tmp_path / "run")
    assert len(recs) == 1
    assert (recs[0]["status"], recs[0]["final"], recs[0]["stop"]["reason"]) == ("guard", False, reason)
    stop = stops(tmp_path / "run")[-1]
    assert stop["reason"] == f"stop:{reason}" and stop["detail"] == recs[0]["stop"]["detail"]
    obs = observed(tmp_path / "run", f"0-{plan['sessions'][0]['arm']}-a1")
    assert gone(obs["pid"]) and all(gone(pid) for pid in obs["server_pids"])
    assert not (tmp_path / "run" / journal.LOCK).exists()


@pytest.mark.parametrize("scenario, config_kw, reason, detail", [
    ({"server_error": "reserved_name"}, {}, "server_refused", "the agent refused the tool server: reserved_name"),
    ({}, {"tolerated_plugins": ()}, "plugins_loaded", "plugins: cc-plugin-agents-md, cc-plugin-easel, "
     "cc-plugin-plugin-authoring, cc-plugin-privacy, cc-plugin-telemetry"),
])
def test_init_stops_come_before_any_model_call(tmp_path, reaper, scenario, config_kw, reason, detail):
    reaper(tmp_path / "run")
    assert run(tmp_path, scenario, **config_kw) == 3
    rec = sessions(tmp_path / "run")[0]
    assert (rec["status"], rec["stop"]["reason"], rec["stop"]["detail"]) == ("guard", reason, detail)
    assert rec["calls"] == [] and rec["init"]["plugins"] == ["cc-plugin-agents-md", "cc-plugin-telemetry",
                                                             "cc-plugin-privacy", "cc-plugin-plugin-authoring",
                                                             "cc-plugin-easel"]
    stop = stops(tmp_path / "run")[-1]
    assert stop["reason"] == f"stop:{reason}" and stop["needs_ack"] is True


def test_the_agents_own_plugins_pass_by_default(tmp_path, reaper):
    reaper(tmp_path / "run")
    assert run(tmp_path, {}) == 0
    rec = sessions(tmp_path / "run")[0]
    assert rec["status"] == "ok" and len(rec["init"]["plugins"]) == 5


def test_a_guard_stop_needs_an_answer_and_is_run_again_on_resume(tmp_path, reaper):
    reaper(tmp_path / "run")
    split = library_split(1)
    assert run(tmp_path, {"extra_tools": ["Bash"]}, single_plan(split), split) == 3
    stop = stops(tmp_path / "run")[-1]
    assert (stop["reason"], stop["needs_ack"]) == ("stop:foreign_tool", True)
    before = (tmp_path / "run" / journal.JOURNAL).read_bytes()
    for ack in (None, "stop:foreign_server", "foreign_tool"):
        with pytest.raises(runner.StopNotAcknowledged) as e:
            run(tmp_path, {}, single_plan(split), split, ack=ack)
        assert "stop:foreign_tool" in str(e.value) and stop["ts"] in str(e.value)
        assert "--ack-stop stop:foreign_tool" in str(e.value)
    assert (tmp_path / "run" / journal.JOURNAL).read_bytes() == before  # a refusal writes nothing
    assert run(tmp_path, {}, single_plan(split), split, ack="stop:foreign_tool") == 0
    starts = [r for r in records(tmp_path / "run") if r["type"] == "run_start"]
    assert [s.get("acked") for s in starts] == [None, "stop:foreign_tool"]
    assert [(r["attempt"], r["status"]) for r in sessions(tmp_path / "run")] == [(1, "guard"), (2, "ok")]
    assert stops(tmp_path / "run")[-1]["needs_ack"] is False
    with pytest.raises(runner.StopNotAcknowledged, match="no stop to acknowledge"):
        run(tmp_path, {}, single_plan(split), split, ack="stop:foreign_tool")


@pytest.mark.parametrize("reason", ["stop:foreign_tool", "stop:overage", "version_changed", "record_error"])
def test_stops_that_need_an_answer(reason):
    assert runner.needs_ack(reason) is True


@pytest.mark.parametrize("reason", ["done", "limit", "errors", "preflight", "prepare", "stop:login", "crash",
                                    "interrupted", "signal:TERM", "signal:HUP"])
def test_stops_that_need_no_answer(reason):
    assert runner.needs_ack(reason) is False


def test_a_stop_before_any_session_needs_no_answer(tmp_path):
    assert run(tmp_path, {"auth": "not json"}) == 3
    assert stops(tmp_path / "run")[-1]["needs_ack"] is False
    assert run(tmp_path, {}) == 0


@pytest.mark.parametrize("auth", [{"loggedIn": True, "authMethod": "api_key", "subscriptionType": "max"},
                                  {"loggedIn": False, "authMethod": "claude.ai"}, "not json"])
def test_a_failed_preflight_runs_no_session(tmp_path, auth):
    assert run(tmp_path, {"auth": auth}) == 3
    recs = records(tmp_path / "run")
    assert [r["type"] for r in recs] == ["run_stop"]
    assert recs[0]["reason"] == "preflight"
    assert not (tmp_path / "run" / "sessions").exists()


def test_timeout_kills_a_hanging_agent(tmp_path, reaper):
    reaper(tmp_path / "run")
    t0 = time.monotonic()
    code = run(tmp_path, {"hang_after": 3, "ignore_signals": True}, retries=0,
               timing=runner.Timing(timeout_s=0.5, grace_s=0.3))
    assert time.monotonic() - t0 < 10  # zombies of a killed group can take PID 1 about 2 s to collect
    assert code == 0
    r = sessions(tmp_path / "run")[0]
    assert (r["status"], r["final"]) == ("timeout", True) and "survivors" not in r["flags"]
    assert r["exit_code"] == -signal.SIGKILL  # SIGINT and SIGTERM were ignored
    obs = observed(tmp_path / "run", "0-nodes-a1")
    assert gone(obs["pid"]) and all(gone(pid) for pid in obs["server_pids"])


@pytest.mark.parametrize("signum,reason,code", [(signal.SIGINT, "interrupted", 130),
                                                (signal.SIGTERM, "signal:TERM", 143),
                                                (signal.SIGHUP, "signal:HUP", 129)])
def test_a_signal_kills_the_agent_and_stops_the_run(tmp_path, reaper, monkeypatch, signum, reason, code):
    reaper(tmp_path / "run")
    feed = stream.Parser.feed

    def signalled(self, line):
        os.kill(os.getpid(), signum)  # blocked during the session, so it waits for the runner to look
        return feed(self, line)

    monkeypatch.setattr(stream.Parser, "feed", signalled)
    old = signal.getsignal(signum)
    assert run(tmp_path, {"hang_after": 1, "ignore_signals": True}, timing=runner.Timing(30, 0.3)) == code
    assert signal.getsignal(signum) == old
    r = sessions(tmp_path / "run")[0]
    assert (r["status"], r["signal"], r["final"]) == ("interrupted", signum, False)
    stop = stops(tmp_path / "run")[-1]
    assert (stop["reason"], stop["needs_ack"]) == (reason, False)
    obs = observed(tmp_path / "run", "0-nodes-a1")
    assert not alive(obs["pid"]) and not any(alive(p) for p in obs["server_pids"])
    assert not (tmp_path / "run" / journal.PGID).exists()
    monkeypatch.setattr(stream.Parser, "feed", feed)
    assert run(tmp_path, {}) == 0  # resumes without --break-lock
    assert [(r["attempt"], r["status"]) for r in sessions(tmp_path / "run")] == [(1, "interrupted"), (2, "ok")]


# ---------------------------------------------------------------- what the record holds

def test_an_altered_tool_result_is_flagged(tmp_path):
    assert run(tmp_path, {"alter_tool_result": True}) == 0
    r = sessions(tmp_path / "run")[0]
    assert "tool_result_altered" in r["flags"] and r["tool_calls"][0]["match"] is False
    assert r["status"] == "ok"


def test_a_version_change_stops_the_run(tmp_path):
    split = library_split(6)
    assert run(tmp_path, {"init_version": "2.2.0"}, library_plan(split, 2), split) == 5
    assert len(sessions(tmp_path / "run")) == 1
    stop = stops(tmp_path / "run")[-1]
    assert stop["reason"] == "version_changed" and stop["detail"] == "preflight 2.1.326, session 2.2.0"


def test_an_init_without_a_version_is_flagged(tmp_path):
    assert run(tmp_path, {"init_version": "unknown"}) == 0
    assert "no_version_in_init" in sessions(tmp_path / "run")[0]["flags"]


def test_a_failed_server_is_an_error_not_a_guard(tmp_path):
    assert run(tmp_path, {"server_failed": True}, retries=0) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "error" and r["stop"] is None
    assert {"server_not_connected", "tool_log_mismatch"} <= set(r["flags"])
    assert r["init"]["mcp_servers"] == [{"name": "docstore", "status": "failed"}]


@pytest.mark.parametrize("scenario, kw, status", [
    ({"max_turns": True, "steps": READ_MORE_STEPS}, {"max_turns": 2}, "max_turns"),
    ({}, {"max_budget_usd": 0.000001}, "budget"),
    ({"steps": [{"answer": "No final line here."}]}, {}, "no_final_line"),
    ({"crash_after": 2}, {"retries": 0}, "error"),
])
def test_statuses(tmp_path, scenario, kw, status):
    assert run(tmp_path, scenario, **kw) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == status and r["final"] is True


def test_stream_details_reach_the_record(tmp_path):
    scenario = {"no_partial": True, "garbage_line": True, "retry_events": 2, "side_call": True,
                "helper_usage": True, "break_identity": True, "steps": READ_MORE_STEPS, "warm": False}
    assert run(tmp_path, scenario) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "ok"
    assert [c["output_exact"] for c in r["calls"]] == [False, False, False]
    assert r["identity"] == [False, False]  # call 2 reports a read 7 tokens off
    assert r["unparsed"] == 1 and r["side_calls"] == 1
    assert [x["attempt"] for x in r["retries"]] == [1, 2] and r["other"]["system/api_retry"] == 2
    assert r["calls"][0]["read"] == 0 and r["calls"][0]["write"] > 4000  # a cold start writes the prefix
    assert r["result"]["model_usage"][MODEL]["inputTokens"] > r["result"]["usage"]["input_tokens"]
    raw = (tmp_path / "run" / "sessions" / "0-nodes-a1" / "stream.jsonl").read_text(encoding="utf-8")
    assert '{"type": "_unparsed", "chars": 23}' in raw


def test_nothing_leaks_and_nothing_is_written_elsewhere(tmp_path, monkeypatch):
    (tmp_path / "tmp").mkdir()
    monkeypatch.setenv("TMPDIR", str(tmp_path / "tmp"))
    split = library_split(6)
    plan = library_plan(split, 2)
    cfg = make_config(tmp_path, {"steps": READ_MORE_STEPS})
    before = tree(tmp_path)
    assert runner.run(cfg, plan, split, tmp_path / "run", log=quiet) == 0
    added = {p for p in tree(tmp_path) - before if p != "cwd" and p != "run" and not p.startswith("run" + os.sep)}
    assert added == set()
    assert os.listdir(tmp_path / "cwd") == [] and os.listdir(tmp_path / "tmp") == []
    for path in (tmp_path / "run").rglob("*"):
        if path.is_file():
            text = path.read_text(encoding="utf-8", errors="replace")
            assert not any(x in text for x in IDENTIFIERS), path
    stderr = next((tmp_path / "run" / "sessions").glob("0-*-a1")) / "stderr.txt"
    assert "signed in as [scrubbed]" in stderr.read_text(encoding="utf-8")


# ---------------------------------------------------------------- refusals before any session

def test_prepare_problems_stop_before_any_session(tmp_path):
    split = library_split(1)
    assert run(tmp_path, {}, dict(single_plan(split), model="claude-sonnet-5-5"), split) == 2
    assert stops(tmp_path / "run")[-1]["reason"] == "prepare"
    assert sessions(tmp_path / "run") == []


def test_a_run_directory_belongs_to_one_configuration(tmp_path):
    split = library_split(1)
    assert run(tmp_path, {}, single_plan(split), split) == 0
    assert run(tmp_path, {}, single_plan(split), split, max_turns=3) == 2
    assert "differs from this invocation's" in stops(tmp_path / "run")[-1]["detail"]


def test_a_locked_journal_refuses_a_second_runner(tmp_path):
    (tmp_path / "run").mkdir()
    jr = journal.Journal.open(tmp_path / "run")
    try:
        with pytest.raises(journal.JournalLocked):
            run(tmp_path, {})
    finally:
        jr.close()


@pytest.mark.parametrize("limit", [0, -1, True, 1.5])
def test_bad_limits(tmp_path, limit):
    with pytest.raises(ValueError):
        run(tmp_path, {}, limit=limit)


def test_stderr_text_is_scrubbed_and_cut():
    home = stream.home_dir()
    text = ("word " * 1000 + "mail a.b@c.de key sk-ant-abc123456 jwt eyJhbGciOi auth Bearer xyz "
            + f"path {home}/project end")
    out = runner.stderr_text(text)
    assert len(out) == runner.STDERR_CHARS
    assert out.endswith("mail [scrubbed] key [scrubbed] jwt [scrubbed] auth [scrubbed] path ~/project end")


def test_status_order():
    parsed = stream.Parser(MODEL).finish()
    agent = runner.AgentRun(0, False, False, "")
    assert runner.status_of(parsed, agent) == "error"  # no result line
    assert runner.status_of(parsed, runner.AgentRun(None, True, False, "")) == "timeout"
    assert runner.status_of(parsed, runner.AgentRun(None, True, True, "")) == "interrupted"


def test_the_runner_never_starts_a_relative_command(tmp_path):
    cfg = dataclasses.replace(make_config(tmp_path, {}), claude_cmd=("claude",))
    split = library_split(1)
    with pytest.raises(ValueError, match="absolute path"):
        runner.run(cfg, single_plan(split), split, tmp_path / "run", log=quiet)
    assert not (tmp_path / "run").exists()
