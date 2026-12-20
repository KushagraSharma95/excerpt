"""The agent's processes, signals to the runner, and what the runner does with odd streams (excerptbench.cc.runner).

Every process a test starts has a deadline, and every check of "no process
left" looks at the agent's process group directly.
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from conftest import write_data
from test_cc_support import (MODEL, answer_lines, assistant_obj, group_alive, init_obj, library_split, make_config,
                             observed, own_pids, quiet, records, result_obj, sessions, single_plan, stops)

from excerptbench.cc import journal, runner

BENCH = Path(__file__).resolve().parents[1]
QUICK = runner.Timing(timeout_s=60, grace_s=0.5)
TOOL = {"type": "tool_use", "id": "toolu_1", "name": "Bash", "input": {"command": "ls"}}
CHILDREN = [None, "term", "int_term"]


@pytest.fixture
def reaper():
    """Run directories whose processes must not outlive the test, whatever happens (killed by recorded pid)."""
    run_dirs = []
    yield run_dirs.append
    for run_dir in run_dirs:
        for pid in own_pids(run_dir):
            try:
                os.kill(pid, signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass


def run(tmp_path, scenario, timing=QUICK, ack=None, **kw):
    split = library_split(1)
    cfg = make_config(tmp_path, scenario, **kw)
    return runner.run(cfg, single_plan(split), split, tmp_path / "run", log=quiet, ack=ack, _timing=timing)


def with_child(scenario, child):
    return dict(scenario, child=child) if child else scenario


def group_of(run_dir, name="0-nodes-a1"):
    return observed(run_dir, name)["pgid"]


# ---------------------------------------------------------------- every way a session ends reaps the whole group

@pytest.mark.parametrize("child", CHILDREN)
def test_a_guard_stop_leaves_no_process_within_5_s(tmp_path, reaper, child):
    reaper(tmp_path / "run")
    t0 = time.monotonic()
    code = run(tmp_path, with_child({"lines": [init_obj(), assistant_obj([TOOL])], "linger": 600}, child),
               timing=runner.Timing(timeout_s=3600, grace_s=1.0))
    assert code == 3
    pgid = group_of(tmp_path / "run")
    assert not group_alive(pgid)
    assert time.monotonic() - t0 < 5
    r = sessions(tmp_path / "run")[0]
    assert (r["status"], r["stop"]["reason"]) == ("guard", "foreign_tool_call") and "survivors" not in r["flags"]
    assert not (tmp_path / "run" / journal.PGID).exists()


@pytest.mark.parametrize("child", ["term", "int_term"])
def test_a_timeout_leaves_no_process(tmp_path, reaper, child):
    reaper(tmp_path / "run")
    assert run(tmp_path, {"hang_after": 3, "child": child}, timing=runner.Timing(0.5, 0.3), retries=0) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "timeout" and "survivors" not in r["flags"]
    assert not group_alive(group_of(tmp_path / "run"))


@pytest.mark.parametrize("child", ["term", "int_term"])
@pytest.mark.parametrize("exit_code,status", [(0, "ok"), (1, "error")])
def test_an_exit_leaves_no_process(tmp_path, reaper, child, exit_code, status):
    reaper(tmp_path / "run")
    assert run(tmp_path, {"child": child, "exit_code": exit_code}, retries=0) == 0
    r = sessions(tmp_path / "run")[0]
    assert (r["status"], r["exit_code"]) == (status, exit_code) and "survivors" not in r["flags"]
    assert not group_alive(group_of(tmp_path / "run"))


def test_the_helper_reports_survivors(monkeypatch):
    proc = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
    proc.wait(timeout=30)
    monkeypatch.setattr(runner, "_group_empty", lambda pgid: False)
    monkeypatch.setattr(runner, "KILL_WAIT_S", 0.1)
    monkeypatch.setattr(runner, "EMPTY_WAIT_S", 0.1)
    assert runner.reap(proc, 0.1) is False


def test_a_result_settles_a_lingering_agent(tmp_path, reaper):
    reaper(tmp_path / "run")
    t0 = time.monotonic()
    assert run(tmp_path, {"linger": 600, "child": "term"}, exit_grace_s=0.5) == 0
    assert time.monotonic() - t0 < 10
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "ok" and "lingered" in r["flags"] and r["final"] is True
    assert not group_alive(group_of(tmp_path / "run"))


@pytest.mark.parametrize("lines,exit_code", [([init_obj()], 1), ([init_obj()], 0), ([], 0),
                                             (answer_lines()[:2], 1)])
def test_an_exit_without_a_result_is_an_error(tmp_path, reaper, lines, exit_code):
    reaper(tmp_path / "run")
    assert run(tmp_path, {"lines": lines, "exit_code": exit_code}, retries=0) == 0
    assert sessions(tmp_path / "run")[0]["status"] == "error"


# ---------------------------------------------------------------- stream guards, as the runner applies them

@pytest.mark.parametrize("lines,reason", [
    ([init_obj(), assistant_obj([dict(TOOL, name="mcp__gmail__send")])], "foreign_tool_call"),
    ([init_obj(), assistant_obj([dict(TOOL, name="EndConversation")]),
      assistant_obj([{"type": "server_tool_use", "id": "x", "name": "web_search", "input": {}}], mid="m2")],
     "foreign_tool_call"),
    ([assistant_obj([{"type": "text", "text": "hi"}]), result_obj()], "no_init"),
    ([result_obj()], "no_init"),
    ([init_obj(), assistant_obj([{"type": "text", "text": "x"}], model="claude-opus-5-5")], "model_changed"),
    ([init_obj(), assistant_obj([{"type": "text", "text": "Final answer: x"}]),
      result_obj(modelUsage={MODEL: {}, "claude-sonnet-5-5": {}})], "model_changed"),
    ([init_obj(), {"type": "system", "subtype": "status", "rateLimitInfo": {"overageStatus": "allowed"}}],
     "overage_enabled"),
    ([init_obj(), "not json, but it says Overage"], "shape"),
    ([init_obj(tools=None)], "shape"),
])
def test_a_guard_on_the_stream_stops_the_run(tmp_path, reaper, lines, reason):
    reaper(tmp_path / "run")
    assert run(tmp_path, {"lines": lines, "linger": 600}) == 3
    r = sessions(tmp_path / "run")[0]
    assert (r["status"], r["stop"]["reason"], r["final"]) == ("guard", reason, False)
    stop = stops(tmp_path / "run")[-1]
    assert (stop["reason"], stop["needs_ack"]) == (f"stop:{reason}", True)
    assert not group_alive(group_of(tmp_path / "run"))


REAL_RATE_LINE = {"type": "rate_limit_event", "rate_limit_info": {
    "isUsingOverage": False, "overageDisabledReason": "org_level_disabled", "overageStatus": "rejected",
    "rateLimitType": "seven_day", "resetsAt": 1797296400, "status": "allowed_warning", "surpassedThreshold": 0.75,
    "unifiedWindows": {"seven_day": {"resetsAt": 1797296400, "status": "allowed_warning", "surpassedThreshold": 0.75,
                                     "utilization": 0.77}},
    "usageScopes": {"claimed": {"at_limit": False, "resets_at": 1797296400, "usage_scope": "0123456789ab",
                                "utilization": 0.77}, "others": {}}, "utilization": 0.77}}


def test_the_real_rate_limit_line_passes_and_its_scope_is_never_kept(tmp_path):
    lines = answer_lines()
    assert run(tmp_path, {"lines": [lines[0], REAL_RATE_LINE] + lines[1:]}) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "ok" and r["rate_limits"]
    text = (tmp_path / "run" / journal.JOURNAL).read_text(encoding="utf-8")
    assert "0123456789ab" not in text


def test_helper_models_may_appear_in_model_usage(tmp_path):
    lines = answer_lines()
    lines[-1] = result_obj(modelUsage={MODEL: {"inputTokens": 3}, "claude-fable-5-2": {"inputTokens": 1}})
    assert run(tmp_path, {"lines": lines}, helper_models=("claude-fable-5-2",)) == 0
    assert sessions(tmp_path / "run")[0]["status"] == "ok"


def test_tolerated_tools_are_flagged_and_not_compared_with_the_log(tmp_path):
    steps = [{"call": "read_file", "args": {"path": "$PATH", "query": "$QUESTION"}}, {"tolerated": "EndConversation"},
             {"answer": "Final answer: as the file says"}]
    assert run(tmp_path, {"steps": steps}) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "ok" and "tolerated_tool_called" in r["flags"]
    assert not {"tool_log_mismatch", "tool_result_altered"} & set(r["flags"])
    assert [c["match"] for c in r["tool_calls"]] == [True]


def test_a_same_length_altered_tool_result_is_flagged(tmp_path):
    assert run(tmp_path, {"alter_tool_result": "same_length"}) == 0
    r = sessions(tmp_path / "run")[0]
    assert "tool_result_altered" in r["flags"] and r["tool_calls"][0]["match"] is False


def test_error_ok_error_is_not_two_in_a_row(tmp_path):
    split = library_split(6)
    from test_cc_support import library_plan
    plan = library_plan(split, 2)
    names = [f"{s['n']}-{s['arm']}-a1" for s in plan["sessions"]]
    scenario = {"sessions": {names[0]: {"exit_code": 1, "error_result": True},
                             names[2]: {"exit_code": 1, "error_result": True}}}
    cfg = make_config(tmp_path, scenario, retries=0)
    assert runner.run(cfg, plan, split, tmp_path / "run", log=quiet, _timing=QUICK) == 0
    assert [r["status"] for r in sessions(tmp_path / "run")] == ["error", "ok", "error", "ok"]
    assert stops(tmp_path / "run")[-1]["reason"] == "done"


# ---------------------------------------------------------------- odd text never crashes the runner

def test_odd_text_is_kept_and_flagged(tmp_path):
    lines = [json.dumps(init_obj()),
             '{"type": "assistant", "parent_tool_use_id": null, "session_id": "s", "message": {"id": "m", '
             f'"model": "{MODEL}", "role": "assistant", "content": [{{"type": "text", "text": "a \\ud800 b"}}], '
             '"usage": {"input_tokens": 3, "output_tokens": 1e999}}}',
             '{"type": "result", "subtype": "success", "is_error": false, "num_turns": 1, "session_id": "s", '
             '"result": "Final answer: x \\udfff", "total_cost_usd": NaN, "usage": {"input_tokens": 3}, '
             f'"modelUsage": {{"{MODEL}": {{}}}}}}']
    assert run(tmp_path, {"lines": lines}) == 0
    r = sessions(tmp_path / "run")[0]
    assert r["status"] == "ok" and "nonfinite_number" in r["flags"]
    assert r["result"]["total_cost_usd"] is None
    sdir = tmp_path / "run" / "sessions" / "0-nodes-a1"
    assert "\\udfff" in (sdir / "answer.txt").read_text(encoding="utf-8")
    for name in ("stream.jsonl", journal.JOURNAL):
        path = sdir / name if name == "stream.jsonl" else tmp_path / "run" / name
        path.read_bytes().decode("ascii")  # ASCII JSON throughout


def test_a_record_that_cannot_be_written_stops_the_run_and_needs_an_answer(tmp_path, monkeypatch):
    def broken(*_args, **_kw):
        raise ZeroDivisionError("no")

    monkeypatch.setattr(runner._Run, "_record", broken)
    assert run(tmp_path, {}) == 6
    r = sessions(tmp_path / "run")[0]
    assert (r["status"], r["error"], r["final"], r["attempt"]) == ("record_error", "ZeroDivisionError", False, 1)
    stop = stops(tmp_path / "run")[-1]
    assert (stop["reason"], stop["needs_ack"]) == ("record_error", True)
    monkeypatch.undo()
    assert run(tmp_path, {}, ack="record_error") == 0
    assert [(r["attempt"], r["status"]) for r in sessions(tmp_path / "run")] == [(1, "record_error"), (2, "ok")]


def test_an_unexpected_exception_ends_in_a_crash_record(tmp_path, monkeypatch):
    def broken(*_args, **_kw):
        raise LookupError("no")

    monkeypatch.setattr(runner._Run, "_next_attempt", broken)
    with pytest.raises(LookupError):
        run(tmp_path, {})
    stop = stops(tmp_path / "run")[-1]
    assert (stop["reason"], stop["detail"], stop["needs_ack"]) == ("crash", "LookupError", False)
    assert not (tmp_path / "run" / journal.LOCK).exists()


# ---------------------------------------------------------------- signals to a `cc run` process

def cc(*argv, **kw):
    return [sys.executable, "-B", "-m", "excerptbench", "cc"] + [str(a) for a in argv]


def start_run(tmp_path, scenario):
    """A `cc run` process of one question in mid-session; returns (process, run dir, command)."""
    data = write_data(tmp_path / "data")
    cfg = tmp_path / "config.json"
    cfg.write_text(make_config(tmp_path, scenario).to_json(), encoding="utf-8")
    done = subprocess.run(cc("plan-trial", "--data", data, "--seed", 0, "--questions", 1, "--out",
                             tmp_path / "plan.json"), cwd=str(BENCH), capture_output=True, timeout=60)
    assert done.returncode == 0, done.stderr
    argv = cc("run", "--config", cfg, "--plan", tmp_path / "plan.json", "--data", data, "--run-dir",
              tmp_path / "run")
    proc = subprocess.Popen(argv, cwd=str(BENCH), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        found = [p for p in (tmp_path / "run").glob("sessions/*-a1/stream.jsonl") if p.stat().st_size > 0]
        if found and (found[0].parent / "observed.json").exists():
            return proc, tmp_path / "run", argv, found[0].parent.name
        if proc.poll() is not None:
            break
        time.sleep(0.05)
    proc.kill()
    proc.communicate(timeout=30)
    pytest.fail("the run did not reach its session")


def finish(proc, seconds=30):
    try:
        out, err = proc.communicate(timeout=seconds)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate(timeout=30)
        pytest.fail("the runner did not end in time")
    return proc.returncode, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")


def hanging(**kw):
    session = dict({"hang_after": 2}, **kw)
    return {"sessions": {"0-nodes-a1": session, "0-whole-a1": session}}


@pytest.mark.parametrize("signum,reason,code", [(signal.SIGTERM, "signal:TERM", 143),
                                                (signal.SIGHUP, "signal:HUP", 129),
                                                (signal.SIGINT, "interrupted", 130)])
def test_a_signal_to_cc_run_reaps_the_agent_and_resume_works(tmp_path, reaper, signum, reason, code):
    reaper(tmp_path / "run")
    proc, run_dir, argv, name = start_run(tmp_path, hanging(child="term"))
    proc.send_signal(signum)
    got, out, err = finish(proc)
    assert got == code, err
    assert not group_alive(observed(run_dir, name)["pgid"])
    assert not (run_dir / journal.LOCK).exists() and not (run_dir / journal.PGID).exists()
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["needs_ack"]) == (reason, False)
    assert sessions(run_dir)[0]["status"] == "interrupted"
    done = subprocess.run(argv, cwd=str(BENCH), stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    assert done.returncode == 0, done.stderr
    assert stops(run_dir)[-1]["reason"] == "done"


def test_two_ctrl_c_one_second_apart_leave_no_agent(tmp_path, reaper):
    reaper(tmp_path / "run")
    proc, run_dir, _, name = start_run(tmp_path, hanging(ignore_signals=True, child="int_term"))
    proc.send_signal(signal.SIGINT)
    time.sleep(1)
    proc.send_signal(signal.SIGINT)
    got, _, err = finish(proc)
    assert got == 130, err
    obs = observed(run_dir, name)
    assert not group_alive(obs["pgid"])
    assert stops(run_dir)[-1]["reason"] == "interrupted" and not (run_dir / journal.LOCK).exists()


def test_a_killed_runner_leaves_the_group_id_and_says_how_to_stop_it(tmp_path, reaper):
    reaper(tmp_path / "run")
    proc, run_dir, argv, name = start_run(tmp_path, hanging())
    proc.kill()
    finish(proc)
    pgid = observed(run_dir, name)["pgid"]
    try:
        assert group_alive(pgid)
        assert (run_dir / journal.PGID).read_text(encoding="ascii").strip() == str(pgid)
        done = subprocess.run(cc("status", "--run-dir", run_dir), cwd=str(BENCH), capture_output=True, text=True,
                              timeout=60)
        group = json.loads(done.stdout)["agent_group"]
        assert group == {"pgid": pgid, "alive": True, "stop_command": f"kill -TERM -- -{pgid}"}
        done = subprocess.run(argv, cwd=str(BENCH), stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=60)
        assert done.returncode == 2 and "stale lock" in done.stderr
        assert f"kill -TERM -- -{pgid}" in done.stderr and str(run_dir / journal.LOCK) in done.stderr
        assert group_alive(pgid)  # reported, never killed by the runner
    finally:
        for pid in own_pids(run_dir):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    deadline = time.monotonic() + 5
    while group_alive(pgid) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not group_alive(pgid)


# ---------------------------------------------------------------- a session writes nothing into the checkout

def test_a_session_writes_no_bytecode_into_the_checkout(tmp_path):
    root = tmp_path / "copy"
    for part in ("bench/excerptbench", "src"):
        shutil.copytree(BENCH.parent / part, root / part,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    fake = root / "bench" / "excerptbench" / "cc" / "fake_claude.py"
    scenario = tmp_path / "scenario.json"
    scenario.write_text("{}", encoding="utf-8")
    cfg = make_config(tmp_path, None)
    cfg_path = tmp_path / "config.json"
    data = json.loads(cfg.to_json())
    data["claude_cmd"] = [sys.executable, "-I", str(fake), "--fake-scenario", str(scenario)]
    cfg_path.write_text(json.dumps(data), encoding="utf-8")
    before = sorted(str(p.relative_to(root)) for p in root.rglob("*"))
    done = subprocess.run(cc("smoke", "--config", cfg_path, "--run-dir", tmp_path / "run"), cwd=str(root / "bench"),
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["status"] == "ok"
    assert sorted(str(p.relative_to(root)) for p in root.rglob("*")) == before
    assert any(r.get("type") == "session" for r in records(tmp_path / "run"))
