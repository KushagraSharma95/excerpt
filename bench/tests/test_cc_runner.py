"""The runner end to end with the stand-in agent (excerptbench.cc.runner)."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import signal
import time
from fractions import Fraction
from pathlib import Path

import pytest

from test_cc_support import (IDENTIFIERS, MODEL, READ_MORE_STEPS, alive, answer_lines, assistant_obj, gone, init_obj,
                             library_plan, library_split, main_plan, make_config, observed, quiet, records, result_obj,
                             sessions, single_plan, stops, tree)

from excerptbench import datasets
from excerptbench.cc import cli, guard, journal, report, runner, stream
from excerptbench.cc.spec import INSTRUCTION_VARIANTS, PROTOCOL, config_hash, profile
from excerptbench.files import InputError
from excerptbench.cc import plan as plans
from excerptbench.live import meter
from excerptbench.live import prompts as live_prompts
from excerptbench.live.tools import NOTHING_LEFT, Workspace
from excerptbench.readers import Prepared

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


# ---------------------------------------------------------------- the study's additions

def weekly_line(value):
    """A rate-limit line whose seven_day window has the utilization `value`."""
    return {"type": "rate_limit_event", "rate_limit_info": {
        "status": "allowed", "rateLimitType": "five_hour", "utilization": 0.1, "isUsingOverage": False,
        "overageStatus": "rejected", "unifiedWindows": {"five_hour": {"status": "allowed", "utilization": 0.1},
                                                         "seven_day": {"status": "allowed", "utilization": value}}}}


def test_the_weekly_ceiling_stops_like_a_limit(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 2)
    cfg = make_config(tmp_path, {"weekly": 0.93})
    lines = []
    assert runner.run(cfg, plan, split, tmp_path / "run", log=lines.append, stop_at=0.9, _timing=FAST) == 0
    run_dir = tmp_path / "run"
    assert len(sessions(run_dir)) == 1
    assert sessions(run_dir)[0]["rate_limits"][-1]["unifiedWindows"]["seven_day"]["utilization"] == 0.93
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["needs_ack"]) == ("utilization", False)
    assert stop["detail"] == "weekly utilization 0.93 is at or over the ceiling 0.9"
    assert lines[-1] == ("stopped: utilization (weekly utilization 0.93 is at or over the ceiling 0.9); sessions "
                         "done 1 of 4, this run 1")
    # no acknowledgement is needed; under a higher ceiling the plan finishes
    assert runner.run(cfg, plan, split, run_dir, log=quiet, stop_at=0.95, _timing=FAST) == 0
    assert stops(run_dir)[-1]["reason"] == "done" and len(sessions(run_dir)) == 4


def test_a_reading_at_the_ceiling_stops(tmp_path):
    split = library_split(6)
    cfg = make_config(tmp_path, {"weekly": 0.5})
    assert runner.run(cfg, library_plan(split, 1), split, tmp_path / "run", log=quiet, stop_at=0.5,
                      _timing=FAST) == 0
    assert stops(tmp_path / "run")[-1]["reason"] == "utilization" and len(sessions(tmp_path / "run")) == 1


@pytest.mark.parametrize("readings, stopped", [((0.95, 0.5), False), ((0.5, 0.95), True)])
def test_the_ceiling_reads_the_last_rate_limit_record(tmp_path, readings, stopped):
    split = library_split(6)
    lines = answer_lines()
    scenario = {"lines": [lines[0]] + [weekly_line(r) for r in readings] + lines[1:]}
    assert runner.run(make_config(tmp_path, scenario), library_plan(split, 1), split, tmp_path / "run", log=quiet,
                      stop_at=0.9, _timing=FAST) == 0
    assert stops(tmp_path / "run")[-1]["reason"] == ("utilization" if stopped else "done")
    assert len(sessions(tmp_path / "run")) == (1 if stopped else 2)


def test_no_weekly_reading_never_stops(tmp_path):
    split = library_split(6)
    assert runner.run(make_config(tmp_path, {}), library_plan(split, 1), split, tmp_path / "run", log=quiet,
                      stop_at=0.01, _timing=FAST) == 0  # the stand-in reports only a five-hour window
    assert stops(tmp_path / "run")[-1]["reason"] == "done"


@pytest.mark.parametrize("ceiling", [0, -0.5, 1.01, True, "0.5"])
def test_bad_ceilings(tmp_path, ceiling):
    split = library_split(1)
    with pytest.raises(ValueError, match="ceiling"):
        runner.run(make_config(tmp_path, {}), single_plan(split), split, tmp_path / "run", log=quiet, stop_at=ceiling)
    assert not (tmp_path / "run").exists()


# A session priced by hand. The profile haiku-5.5 counts input + 1.25 per five-minute write + 0.1 per read + 5 per
# output, at 0.10 USD per million: the main-loop call (5 in, 800 written, 4000 read, 919 out) is
# 5 + 1000 + 400 + 4595 = 6000 units, 0.0006 USD; the side call (500 in, 700 out) is 500 + 3500 = 4000 units,
# 0.0004 USD; the session 0.001 USD.
SESSION_USD = 0.001


def priced_lines(weekly=None, error=False):
    """The stream of a session that costs SESSION_USD; with a weekly reading `weekly`, and an error result when
    `error`."""
    main = assistant_obj([{"type": "text", "text": "Final answer: as the file says"}])
    main["message"]["usage"] = {"input_tokens": 5, "cache_creation_input_tokens": 800,
                                "cache_read_input_tokens": 4000, "output_tokens": 919,
                                "cache_creation": {"ephemeral_5m_input_tokens": 800, "ephemeral_1h_input_tokens": 0}}
    side = assistant_obj([{"type": "text", "text": "side work"}], mid="msg_side", parent_tool_use_id="toolu_x")
    side["message"]["usage"] = {"input_tokens": 500, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0,
                                "output_tokens": 700}
    result = result_obj()
    if error:
        result = dict({k: v for k, v in result.items() if k != "result"}, subtype="error_during_execution",
                      is_error=True, errors=["a synthetic failure"])
    return [init_obj()] + ([] if weekly is None else [weekly_line(weekly)]) + [main, side, result]


def test_the_spending_ceiling_stops_like_a_limit(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 2)  # four sessions
    cfg = make_config(tmp_path, {"lines": priced_lines()})
    run_dir = tmp_path / "run"
    lines = []
    assert runner.run(cfg, plan, split, run_dir, log=lines.append, stop_at_usd=0.0015, _timing=FAST) == 0
    recs = sessions(run_dir)
    assert [r["price"]["usd"] for r in recs] == [SESSION_USD, SESSION_USD]
    assert [c["units"] for c in recs[0]["price"]["calls"]] == [6000.0]
    assert [c["units"] for c in recs[0]["price"]["side"]] == [4000.0]
    # 0.001 after the first session is under the ceiling, 0.002 after the second is over it; without the side
    # calls the spend would be 0.0012 and a third session would start
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["needs_ack"]) == ("spend", False)
    assert stop["detail"] == "spend 0.002000 USD is at or over the ceiling 0.001500 USD"
    assert stop["counts"] == {"this_run": 2, "done": 2, "left": 2}
    assert lines[-1] == ("stopped: spend (spend 0.002000 USD is at or over the ceiling 0.001500 USD); sessions "
                         "done 2 of 4, this run 2")
    start = [r for r in records(run_dir) if r["type"] == "run_start"][0]
    assert (start["stop_at_usd"], start["stop_at_utilization"]) == (0.0015, None)
    assert journal.spend(records(run_dir)) == 2 * SESSION_USD
    # no acknowledgement is needed; under a higher ceiling the plan finishes (0.003, then 0.004)
    assert runner.run(cfg, plan, split, run_dir, log=quiet, stop_at_usd=0.0045, _timing=FAST) == 0
    assert stops(run_dir)[-1]["reason"] == "done" and len(sessions(run_dir)) == 4


def test_a_resumed_run_over_the_spending_ceiling_starts_no_session(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 2)
    cfg = make_config(tmp_path, {"lines": priced_lines()})
    run_dir = tmp_path / "run"
    assert runner.run(cfg, plan, split, run_dir, log=quiet, stop_at_usd=0.002, _timing=FAST) == 0
    assert stops(run_dir)[-1]["detail"] == "spend 0.002000 USD is at or over the ceiling 0.002000 USD"  # at it
    before = sorted(os.listdir(run_dir / "sessions"))
    assert len(before) == 2
    lines = []
    assert runner.run(cfg, plan, split, run_dir, log=lines.append, stop_at_usd=0.0015, _timing=FAST) == 0
    assert sorted(os.listdir(run_dir / "sessions")) == before and len(sessions(run_dir)) == 2
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["counts"]) == ("spend", {"this_run": 0, "done": 2, "left": 2})
    assert lines[-1] == ("stopped: spend (spend 0.002000 USD is at or over the ceiling 0.001500 USD); sessions "
                         "done 2 of 4, this run 0")
    assert [r["stop_at_usd"] for r in records(run_dir) if r["type"] == "run_start"] == [0.002, 0.0015]


def test_every_attempt_counts_towards_the_spend(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 1)  # two sessions
    first = f"0-{plan['sessions'][0]['arm']}-a1"
    cfg = make_config(tmp_path, {"lines": priced_lines(), "sessions": {first: {"lines": priced_lines(error=True)}}})
    run_dir = tmp_path / "run"
    # the failed first attempt brings the spend to 0.001, over the ceiling: the retry does not start
    assert runner.run(cfg, plan, split, run_dir, log=quiet, stop_at_usd=0.0005, _timing=FAST) == 0
    assert [(r["attempt"], r["status"], r["final"], r["price"]["usd"]) for r in sessions(run_dir)] == \
        [(1, "error", False, SESSION_USD)]
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["counts"]) == ("spend", {"this_run": 0, "done": 0, "left": 2})
    assert stop["detail"] == "spend 0.001000 USD is at or over the ceiling 0.000500 USD"
    # resumed under 0.0015: the retry brings the spend to 0.002, so the second session does not start (without
    # the failed attempt the spend would be 0.001)
    assert runner.run(cfg, plan, split, run_dir, log=quiet, stop_at_usd=0.0015, _timing=FAST) == 0
    assert [(r["n"], r["attempt"], r["status"], r["final"]) for r in sessions(run_dir)] == \
        [(0, 1, "error", False), (0, 2, "ok", True)]
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["counts"]) == ("spend", {"this_run": 1, "done": 1, "left": 1})
    assert stop["detail"] == "spend 0.002000 USD is at or over the ceiling 0.001500 USD"


@pytest.mark.parametrize("weekly, ceiling, reason, done", [
    (0.5, 0.0015, "spend", 2),  # the weekly reading stays under its ceiling
    (0.95, 0.0015, "utilization", 1),  # only the weekly ceiling is met
    (0.95, 0.0005, "utilization", 1),  # both are met after the first session: the weekly ceiling comes first
])
def test_both_ceilings(tmp_path, weekly, ceiling, reason, done):
    split = library_split(6)
    cfg = make_config(tmp_path, {"lines": priced_lines(weekly)})
    run_dir = tmp_path / "run"
    assert runner.run(cfg, library_plan(split, 2), split, run_dir, log=quiet, stop_at=0.9, stop_at_usd=ceiling,
                      _timing=FAST) == 0
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["needs_ack"], len(sessions(run_dir))) == (reason, False, done)
    start = [r for r in records(run_dir) if r["type"] == "run_start"][0]
    assert (start["stop_at_utilization"], start["stop_at_usd"]) == (0.9, ceiling)


@pytest.mark.parametrize("ceiling", [0, -0.001, True, "1", float("nan"), float("inf")])
def test_bad_spending_ceilings(tmp_path, ceiling):
    split = library_split(1)
    with pytest.raises(ValueError, match="spending ceiling"):
        runner.run(make_config(tmp_path, {}), single_plan(split), split, tmp_path / "run", log=quiet,
                   stop_at_usd=ceiling)
    assert not (tmp_path / "run").exists()


def predictions_dir(directory, plan, change=None, whole=10.0):
    """Predictions of every question of `plan`, with their manifest (hand-written values, both instruction
    variants the plan's)."""
    directory.mkdir()
    lines = "".join(json.dumps({"qid": q, "hit": True, "M": {"whole": whole, "nodes": 5.0},
                                "C": {"whole": whole, "nodes": 6.0}}, sort_keys=True) + "\n"
                    for q in dict.fromkeys(s["qid"] for s in plan["sessions"]))
    (directory / "predictions.jsonl").write_text(lines, encoding="ascii")
    manifest = {"protocol": "cc-1", "kind": "predictions", "plan_sha256": plans.plan_hash(plan),
                "predictions_sha256": hashlib.sha256(lines.encode("ascii")).hexdigest(),
                "instructions": plans.variant(plan), "params_instructions": plans.variant(plan)}
    manifest.update(change or {})
    (directory / "manifest.json").write_text(json.dumps(manifest), encoding="ascii")
    return directory


@pytest.mark.parametrize("kind", ["main", "secondary"])
def test_main_plans_run_only_with_their_predictions(tmp_path, kind):
    plan, split = main_plan(kind=kind)
    cfg = make_config(tmp_path, {})
    run_dir = tmp_path / "run"
    with pytest.raises(runner.PrepareError, match="runs only with --predictions"):
        runner.run(cfg, plan, split, run_dir, log=quiet)
    for name, change, words in (("other", {"plan_sha256": "0" * 64}, "are for the plan"),
                                ("altered", {"predictions_sha256": "0" * 64}, "does not have the SHA-256")):
        with pytest.raises(InputError, match=words):
            runner.run(cfg, plan, split, run_dir, log=quiet, predictions=predictions_dir(tmp_path / name, plan,
                                                                                         change))
    assert not run_dir.exists()  # refused before anything was written
    good = predictions_dir(tmp_path / "good", plan)
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=good, _timing=FAST) == 0
    start = [r for r in records(run_dir) if r["type"] == "run_start"][0]
    assert start["manifest_sha256"] == hashlib.sha256((good / "manifest.json").read_bytes()).hexdigest()
    assert stops(run_dir)[-1]["reason"] == "done"


def test_other_plans_refuse_predictions(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 1)
    with pytest.raises(runner.PrepareError, match="only for plans of the kinds"):
        runner.run(make_config(tmp_path, {}), plan, split, tmp_path / "run", log=quiet,
                   predictions=predictions_dir(tmp_path / "pred", plan))
    assert not (tmp_path / "run").exists()
    assert runner.run(make_config(tmp_path, {}), plan, split, tmp_path / "run", log=quiet, _timing=FAST) == 0
    start = [r for r in records(tmp_path / "run") if r["type"] == "run_start"][0]
    assert start["manifest_sha256"] is None and start["instructions"] == "neutral"


@pytest.mark.parametrize("kind", ["main", "secondary"])
@pytest.mark.parametrize("variant", sorted(INSTRUCTION_VARIANTS))
def test_main_plans_refuse_predictions_from_another_variants_parameters(tmp_path, kind, variant):
    plan, split = main_plan(kind=kind, instructions=variant)
    other = next(v for v in sorted(INSTRUCTION_VARIANTS) if v != variant)
    cfg = make_config(tmp_path, {})
    run_dir = tmp_path / "run"
    foreign = predictions_dir(tmp_path / "foreign", plan, {"instructions": variant, "params_instructions": other})
    with pytest.raises(InputError, match=f"were made from the parameters of the instructions {other}, and this "
                                         f"{kind} plan runs {variant}"):
        runner.run(cfg, plan, split, run_dir, log=quiet, predictions=foreign)
    assert not run_dir.exists()  # refused before anything was written
    own = predictions_dir(tmp_path / "own", plan, {"instructions": variant, "params_instructions": variant})
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=own, _timing=FAST) == 0
    assert stops(run_dir)[-1]["reason"] == "done"


def manifest_sha(directory) -> str:
    return hashlib.sha256((directory / "manifest.json").read_bytes()).hexdigest()


def test_a_main_plan_needs_both_variants_in_its_manifest(tmp_path):
    plan, split = main_plan()
    for key in ("instructions", "params_instructions"):
        d = predictions_dir(tmp_path / key, plan)
        manifest = json.loads((d / "manifest.json").read_text(encoding="ascii"))
        (d / "manifest.json").write_text(json.dumps({k: v for k, v in manifest.items() if k != key}), encoding="ascii")
        with pytest.raises(InputError, match=f"has no {key}"):
            runner.run(make_config(tmp_path, {}), plan, split, tmp_path / "run", log=quiet, predictions=d)
        assert not (tmp_path / "run").exists()


def test_a_run_resumes_with_the_predictions_it_started_with(tmp_path):
    plan, split = main_plan(2)
    cfg = make_config(tmp_path, {})
    run_dir = tmp_path / "run"
    pred = predictions_dir(tmp_path / "pred", plan)
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=pred, limit=1, _timing=FAST) == 0
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=pred, limit=1, _timing=FAST) == 0
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=pred, _timing=FAST) == 0
    assert stops(run_dir)[-1]["reason"] == "done" and len(sessions(run_dir)) == 4
    starts = [r for r in records(run_dir) if r["type"] == "run_start"]
    assert [s["manifest_sha256"] for s in starts] == [manifest_sha(pred)] * 3
    exported = [json.loads(x) for x in report.export_lines(run_dir)]
    assert [x["manifest_sha256"] for x in exported] == [manifest_sha(pred)] * 4


def test_a_run_is_not_resumed_with_other_predictions(tmp_path, capsys, monkeypatch):
    plan, split = main_plan(2)
    cfg = make_config(tmp_path, {})
    run_dir = tmp_path / "run"
    first = predictions_dir(tmp_path / "first", plan)
    other = predictions_dir(tmp_path / "other", plan, whole=11.0)  # the same plan, other numbers
    assert manifest_sha(first) != manifest_sha(other)
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=first, limit=1, _timing=FAST) == 0
    before = (run_dir / journal.JOURNAL).read_bytes()
    words = (f"the run started with the predictions whose manifest has the SHA-256 {manifest_sha(first)[:12]}, and "
             f"this invocation gives {manifest_sha(other)[:12]}; a run is resumed only with the predictions it "
             f"started with")
    with pytest.raises(runner.PrepareError) as e:
        runner.run(cfg, plan, split, run_dir, log=quiet, predictions=other, _timing=FAST)
    assert str(e.value) == words
    assert (run_dir / journal.JOURNAL).read_bytes() == before and not (run_dir / journal.LOCK).exists()
    # through the command line: one line, exit 2, nothing written
    plan_path, config = tmp_path / "main.plan", tmp_path / "config.json"
    plans.dump(plan, plan_path)
    config.write_text(cfg.to_json(), encoding="utf-8")
    monkeypatch.setattr(cli, "_load_split", lambda plan, data: split)  # the library split has no data files
    capsys.readouterr()
    code = cli.main(["run", "--config", str(config), "--plan", str(plan_path), "--data", str(tmp_path),
                     "--run-dir", str(run_dir), "--predictions", str(other)])
    out, err = capsys.readouterr()
    assert (code, out, err) == (2, "", f"excerptbench cc run: error: {words}\n")
    assert (run_dir / journal.JOURNAL).read_bytes() == before and not (run_dir / journal.LOCK).exists()
    assert sorted(os.listdir(run_dir / "sessions")) == [f"0-{plan['sessions'][0]['arm']}-a1"]


def test_a_run_started_with_predictions_is_not_resumed_without_them(tmp_path, monkeypatch):
    plan, split = main_plan(2)
    cfg = make_config(tmp_path, {})
    run_dir = tmp_path / "run"
    pred = predictions_dir(tmp_path / "pred", plan)
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=pred, limit=1, _timing=FAST) == 0
    before = (run_dir / journal.JOURNAL).read_bytes()
    with pytest.raises(runner.PrepareError, match="runs only with --predictions"):
        runner.run(cfg, plan, split, run_dir, log=quiet, _timing=FAST)
    # past the check of the plan's kind, the journal refuses as well
    monkeypatch.setattr(runner, "check_predictions", lambda plan, predictions: None)
    with pytest.raises(runner.PrepareError, match=f"manifest has the SHA-256 {manifest_sha(pred)[:12]}, and this "
                                                  f"invocation gives none; a run is resumed only"):
        runner.run(cfg, plan, split, run_dir, log=quiet, _timing=FAST)
    assert (run_dir / journal.JOURNAL).read_bytes() == before and not (run_dir / journal.LOCK).exists()


def test_a_run_start_without_the_key_counts_as_none(tmp_path):
    plan, split = main_plan(2)
    cfg = make_config(tmp_path, {})
    run_dir = tmp_path / "run"
    pred = predictions_dir(tmp_path / "pred", plan)
    assert runner.run(cfg, plan, split, run_dir, log=quiet, predictions=pred, limit=1, _timing=FAST) == 0
    path = run_dir / journal.JOURNAL
    lines = []
    for line in path.read_text(encoding="ascii").splitlines():  # a journal written before the key existed
        rec = json.loads(line)
        rec.pop("manifest_sha256", None)
        lines.append(json.dumps(rec, separators=(",", ":")) + "\n")
    path.write_text("".join(lines), encoding="ascii")
    before = path.read_bytes()
    with pytest.raises(runner.PrepareError, match=f"SHA-256 none, and this invocation gives {manifest_sha(pred)[:12]}"):
        runner.run(cfg, plan, split, run_dir, log=quiet, predictions=pred, _timing=FAST)
    assert path.read_bytes() == before
    assert [x["manifest_sha256"] for x in map(json.loads, report.export_lines(run_dir))] == [None]


def test_a_journal_without_a_run_start_has_nothing_to_compare(tmp_path):
    plan, split = main_plan(1)
    run_dir = tmp_path / "run"
    first = predictions_dir(tmp_path / "first", plan)
    other = predictions_dir(tmp_path / "other", plan, whole=11.0)
    assert runner.run(make_config(tmp_path, {"auth": "not json"}), plan, split, run_dir, log=quiet,
                      predictions=first) == 3  # a preflight stop writes no run_start
    assert [r["type"] for r in records(run_dir)] == ["run_stop"]
    assert runner.run(make_config(tmp_path, {}), plan, split, run_dir, log=quiet, predictions=other,
                      _timing=FAST) == 0
    assert [r.get("manifest_sha256") for r in records(run_dir) if r["type"] == "run_start"] == [manifest_sha(other)]


def test_resume_problem():
    sha = "a" * 64
    assert runner.resume_problem([], sha) is None and runner.resume_problem([], None) is None
    stop = {"type": "run_stop", "reason": "preflight"}
    assert runner.resume_problem([stop], sha) is None
    assert runner.resume_problem([{"type": "run_start", "manifest_sha256": sha}, stop], sha) is None
    assert runner.resume_problem([{"type": "run_start", "manifest_sha256": None}], None) is None
    assert runner.resume_problem([{"type": "run_start"}], None) is None
    for earlier, now, words in ((sha, None, "SHA-256 aaaaaaaaaaaa, and this invocation gives none"),
                                (None, sha, "SHA-256 none, and this invocation gives aaaaaaaaaaaa"),
                                ("b" * 64, sha, "SHA-256 bbbbbbbbbbbb, and this invocation gives aaaaaaaaaaaa")):
        assert words in runner.resume_problem([{"type": "run_start", "manifest_sha256": earlier}], now)
    # every earlier run_start counts, not only the last one
    both = [{"type": "run_start", "manifest_sha256": "b" * 64}, {"type": "run_start", "manifest_sha256": sha}]
    assert "bbbbbbbbbbbb" in runner.resume_problem(both, sha)
    assert "none" in runner.resume_problem([{"type": "run_start", "manifest_sha256": sha}, {"type": "run_start"}],
                                           sha)


def test_a_study_plan_must_have_the_offline_sizes(tmp_path):
    split = library_split(6)
    plan = dict(library_plan(split, 1), source={"per_stratum": 1})
    size = Prepared(split.docs[plan["sessions"][0]["doc_id"]]).file_tokens
    assert plan["sessions"][0]["file_tokens"] == size == runner.offline_size(split.docs[plan["sessions"][0]["doc_id"]])
    wrong = dict(plan, sessions=[dict(plan["sessions"][0], file_tokens=size + 1)] + plan["sessions"][1:])
    with pytest.raises(runner.PrepareError, match=f"session 0: document {plan['sessions'][0]['doc_id']} has {size} "
                                                  f"tokens as the offline stage counts them; the plan says {size + 1}"):
        runner.run(make_config(tmp_path, {}), wrong, split, tmp_path / "run", log=quiet)
    assert not (tmp_path / "run").exists()
    without_source = {k: v for k, v in wrong.items() if k != "source"}
    assert runner.run(make_config(tmp_path, {}), without_source, split, tmp_path / "other", log=quiet,
                      _timing=FAST) == 0  # only plans with a source are checked
    assert runner.run(make_config(tmp_path, {}), plan, split, tmp_path / "run", log=quiet, _timing=FAST) == 0


def test_check_data(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 3)
    assert runner.check_data(plan, split, sizes=True) == 3
    for change, words in ((dict(plan, split="test"), "the plan is for synthetic test"),
                          (dict(plan, sessions=[dict(plan["sessions"][0], doc_id="lib-9")] + plan["sessions"][1:]),
                           "with document lib-9 is not in the data"),
                          (dict(plan, sessions=[dict(plan["sessions"][0], qid="q-none")] + plan["sessions"][1:]),
                           "question q-none")):
        with pytest.raises(runner.PrepareError, match=words):
            runner.check_data(change, split)
    small = dict(plan, sessions=[dict(s, file_tokens=7) for s in plan["sessions"]])
    assert runner.check_data(small, split) == 3  # sizes are checked only when asked
    with pytest.raises(runner.PrepareError, match="the plan says 7"):
        runner.check_data(small, split, sizes=True)
    unsized = dict(plan, sessions=[dict(s, file_tokens=None) for s in plan["sessions"]])
    assert runner.check_data(unsized, split, sizes=True) == 3


def test_the_plans_instructions_reach_the_agent(tmp_path):
    split = library_split(6)
    plan = dict(library_plan(split, 1), instructions="urged")
    assert runner.run(make_config(tmp_path, {}), plan, split, tmp_path / "run", log=quiet, _timing=FAST) == 0
    for s in plan["sessions"]:
        argv = observed(tmp_path / "run", f"{s['n']}-{s['arm']}-a1")["argv"]
        assert argv[argv.index("--append-system-prompt") + 1] == INSTRUCTION_VARIANTS["urged"]
    start = [r for r in records(tmp_path / "run") if r["type"] == "run_start"][0]
    assert start["instructions"] == "urged" and "<instructions>" in start["preflight"]["argv"]
    neutral = tmp_path / "neutral"
    neutral.mkdir()
    plan = library_plan(split, 1)
    assert runner.run(make_config(neutral, {}), plan, split, neutral / "run", log=quiet, _timing=FAST) == 0
    argv = observed(neutral / "run", f"0-{plan['sessions'][0]['arm']}-a1")["argv"]
    assert argv[argv.index("--append-system-prompt") + 1] == INSTRUCTION_VARIANTS["neutral"]
