"""The warm-up sessions of protocol cc-2 (excerptbench.cc.installed): one per kind of fixed prompt at every start,
outside the plan but not outside the ceilings, and what the journal makes of their records."""
from __future__ import annotations

import os
import signal

import pytest

from test_cc_support import library_split, observed, records, sessions, stops
from test_cc_support_2 import ALL, ANSWER, SMOKE, config_2, given, plan_2, run_2, signal_at, starts, warmups

from excerptbench.cc import installed, journal, runner
from excerptbench.live import prompts as live_prompts

FAILED = {"error_result": True, "exit_code": 1}


def of(run_dir):
    """(family, arm, attempt, status) of every warm-up."""
    return [(w["family"], w["arm"], w["attempt"], w["status"]) for w in warmups(run_dir)]


# ---------------------------------------------------------------- which, and when

@pytest.mark.parametrize("names, expected", [
    (ALL, [("study", "whole"), ("default", "builtin"), ("plugin-only", "plugin-only")]),
    (["nodes", "plugin"], [("study", "nodes"), ("default", "plugin")]),
    (["plugin-only", "builtin"], [("default", "builtin"), ("plugin-only", "plugin-only")]),
    (["whole"], [("study", "whole")]),
])
def test_one_for_each_family_of_the_plan_in_its_first_arm(tmp_path, names, expected):
    code, run_dir = run_2(tmp_path, {}, names)
    assert code == 0 and of(run_dir) == [(family, arm, 1, "ok") for family, arm in expected]
    kinds = [r["type"] for r in records(run_dir)]
    assert kinds == ["run_start"] + ["warmup"] * len(expected) + ["session"] * len(names) + ["run_stop"]
    planned = [f"{s['n']}-{s['arm']}-a1" for s in plan_2(library_split(1), names)["sessions"]]
    assert sorted(os.listdir(run_dir / "sessions")) == \
        sorted([f"warmup-{family}-a1" for family, _ in expected] + planned)
    assert stops(run_dir)[-1]["counts"] == {"this_run": len(names), "done": len(names), "left": 0}


def test_a_warm_up_is_the_built_in_question_in_a_session_like_the_others(tmp_path):
    code, run_dir = run_2(tmp_path, {}, ["nodes", "builtin"])
    study, default = warmups(run_dir)
    seen = {"nodes": observed(run_dir, "warmup-study-a1"), "builtin": given(tmp_path, "builtin", SMOKE)}
    question = installed.smoke_split().questions[0]
    for w in (study, default):
        argv = seen[w["arm"]]["argv"]
        assert argv[argv.index("-p") + 1] == live_prompts.question_turn(w["nonce"], SMOKE, question)
        own = next(r for r in sessions(run_dir) if r["key"]["arm"] == w["arm"])
        first = observed(run_dir, f"{own['n']}-nodes-a1") if w["arm"] == "nodes" else given(tmp_path, "builtin")
        a, b = argv.index("-p") + 1, first["argv"].index("-p") + 1
        assert argv[a + 1:a + 7] == first["argv"][b + 1:b + 7] and argv[:a] == first["argv"][:b]
        assert seen[w["arm"]]["env"] == first["env"] and seen[w["arm"]]["cwd"] == first["cwd"]
    nonces = [r["nonce"] for r in warmups(run_dir) + sessions(run_dir)]
    assert code == 0 and len(set(nonces)) == 4


def test_the_record_of_a_warm_up(tmp_path):
    code, run_dir = run_2(tmp_path, {"weekly": 0.25, "retry_events": 1}, ["builtin"])
    (w,) = warmups(run_dir)
    assert code == 0 and set(w) == {
        "type", "ts", "family", "arm", "attempt", "nonce", "status", "flags", "started", "ended", "wall_s",
        "exit_code", "signal", "stop", "init", "calls", "side", "result", "price", "rate_limits", "retries",
        "tokens_in", "tokens_out", "cwd_changes", "totals"}
    assert (w["status"], w["flags"], w["exit_code"], w["stop"], w["cwd_changes"]) == ("ok", [], 0, None, [])
    assert len(w["calls"]) == 2 and w["price"]["usd"] > 0 and len(w["retries"]) == 1 and w["wall_s"] > 0
    assert w["rate_limits"][-1]["unifiedWindows"]["seven_day"]["utilization"] == 0.25
    assert sorted(os.listdir(run_dir / "sessions" / "warmup-default-a1")) == ["stderr.txt", "stream.jsonl"]


def test_every_start_warms_the_families_that_still_have_sessions(tmp_path):
    names = ["builtin", "plugin-only"]
    order = [s["arm"] for s in plan_2(library_split(1), names)["sessions"]]
    assert run_2(tmp_path, {}, names, limit=1)[0] == 0
    both = [("default", "builtin", 1, "ok"), ("plugin-only", "plugin-only", 1, "ok")]
    assert of(tmp_path / "run") == both and stops(tmp_path / "run")[-1]["reason"] == "limit"
    assert run_2(tmp_path, {}, names)[0] == 0  # only the second arm is left
    left = ("default", "builtin") if order[1] == "builtin" else ("plugin-only", "plugin-only")
    assert of(tmp_path / "run") == both + [(*left, 2, "ok")]
    assert run_2(tmp_path, {}, names)[0] == 0  # nothing is left
    assert len(warmups(tmp_path / "run")) == 3 and len(starts(tmp_path / "run")) == 3
    assert [r["key"]["arm"] for r in sessions(tmp_path / "run")] == order


def test_a_family_keeps_its_arm_when_that_arm_has_no_session_left(tmp_path):
    """The warm-up is for the prompt that the family shares, so it does not matter which of its arms is unfinished."""
    names = ["builtin", "plugin"]
    order = [s["arm"] for s in plan_2(library_split(1), names)["sessions"]]
    assert run_2(tmp_path, {}, names, limit=1)[0] == 0 == run_2(tmp_path, {}, names)[0]
    assert set(order) == set(names)
    assert of(tmp_path / "run") == [("default", "builtin", 1, "ok"), ("default", "builtin", 2, "ok")]


def test_a_directory_without_a_record_keeps_its_number(tmp_path):
    """A runner that was killed during a warm-up leaves a directory and no record."""
    (tmp_path / "run" / "sessions" / "warmup-default-a1").mkdir(parents=True)
    assert run_2(tmp_path, {}, ["builtin"])[0] == 0
    assert of(tmp_path / "run") == [("default", "builtin", 2, "ok")]


# ---------------------------------------------------------------- how a warm-up can end

@pytest.mark.parametrize("change, status", [
    ({"steps": [{"answer": "I do not know"}]}, "no_final_line"),
    ({"steps": [{"use": "ToolSearch", "input": {"query": "x"}}] * 20 + [ANSWER], "max_turns": True}, "max_turns"),
    ({"prefix_tokens": 10 ** 7}, "budget"),
])
def test_what_a_warm_up_answers_does_not_matter(tmp_path, change, status):
    code, run_dir = run_2(tmp_path, {"sessions": {f"builtin {SMOKE}": change}}, ["builtin"])
    assert code == 0 and of(run_dir) == [("default", "builtin", 1, status)]
    assert [r["status"] for r in sessions(run_dir)] == ["ok"]


def test_a_warm_up_that_failed_is_tried_once_more(tmp_path):
    code, run_dir = run_2(tmp_path, {"sessions": {f"builtin {SMOKE} 1": FAILED}}, ["builtin"])
    assert code == 0 and of(run_dir) == [("default", "builtin", 1, "error"), ("default", "builtin", 2, "ok")]
    assert [r["status"] for r in sessions(run_dir)] == ["ok"]


@pytest.mark.parametrize("change, status, timing", [
    (FAILED, "error", runner.Timing(60, 1.0)), ({"hang_after": 3}, "timeout", runner.Timing(1.5, 0.5))])
def test_a_warm_up_that_fails_twice_stops_the_run(tmp_path, change, status, timing):
    config = config_2(tmp_path, {"sessions": {f"builtin {SMOKE}": change}})
    code, run_dir = run_2(tmp_path, names=["nodes", "builtin"], config=config, timing=timing)
    stop = stops(run_dir)[-1]
    assert (code, stop["reason"], stop["needs_ack"]) == (4, "errors", False) and sessions(run_dir) == []
    assert stop["detail"] == "the warm-up of the family default ended 2 times as error or timeout"
    assert of(run_dir) == [("study", "nodes", 1, "ok"), ("default", "builtin", 1, status),
                           ("default", "builtin", 2, status)]
    assert os.listdir(tmp_path / "files") == []
    assert run_2(tmp_path, {}, ["nodes", "builtin"])[0] == 0  # the next start tries again
    assert of(run_dir)[3:] == [("study", "nodes", 2, "ok"), ("default", "builtin", 3, "ok")]


def test_a_guard_decision_in_a_warm_up_stops_the_run(tmp_path):
    config = config_2(tmp_path, {"sessions": {f"builtin {SMOKE}": {"extra_servers": ["gmail"]}}})
    code, run_dir = run_2(tmp_path, names=["builtin"], config=config)
    (w,), stop = warmups(run_dir), stops(run_dir)[-1]
    assert code == 3 and (w["status"], w["stop"]["reason"]) == ("guard", "foreign_server")
    assert (stop["reason"], stop["needs_ack"]) == ("stop:foreign_server", True) and sessions(run_dir) == []
    with pytest.raises(runner.StopNotAcknowledged):
        run_2(tmp_path, {}, ["builtin"])
    assert run_2(tmp_path, {}, ["builtin"], ack="stop:foreign_server")[0] == 0
    assert of(run_dir) == [("default", "builtin", 1, "guard"), ("default", "builtin", 2, "ok")]


def test_a_warm_up_that_lacks_something_of_the_lists_stops_the_run(tmp_path):
    code, run_dir = run_2(tmp_path, {"missing_tools": ["ToolSearch"]}, ["builtin"])
    stop = stops(run_dir)[-1]
    assert code == 3 and (stop["reason"], stop["needs_ack"]) == ("stop:init_missing", True)
    assert stop["detail"].endswith("in the lists of this arm and not in the init line: tools: ToolSearch")
    assert [w["status"] for w in warmups(run_dir)] == ["guard"] and not sessions(run_dir)


def test_another_version_in_a_warm_up_stops_the_run(tmp_path):
    code, run_dir = run_2(tmp_path, {"sessions": {"warmup-study-a1": {"init_version": "2.1.400"}}}, ["nodes"])
    assert code == 5 and sessions(run_dir) == []
    assert stops(run_dir)[-1]["detail"] == "preflight 2.1.326, session 2.1.400"


def test_a_warm_up_can_be_interrupted(tmp_path):
    raw = tmp_path / "run" / "sessions" / "warmup-default-a1" / "stream.jsonl"
    with signal_at(raw, 3, signal.SIGHUP):
        code, run_dir = run_2(tmp_path, {"sessions": {f"builtin {SMOKE} 1": {"hang_after": 3}}}, ["builtin"])
    assert code == 129 and of(run_dir) == [("default", "builtin", 1, "interrupted")]
    assert (stops(run_dir)[-1]["reason"], stops(run_dir)[-1]["needs_ack"]) == ("signal:HUP", False)
    assert os.listdir(tmp_path / "files") == []
    assert run_2(tmp_path, {}, ["builtin"])[0] == 0 and of(run_dir)[1:] == [("default", "builtin", 2, "ok")]


def test_a_warm_up_whose_record_cannot_be_built(tmp_path, monkeypatch):
    def broken(*_args, **_kw):
        raise ZeroDivisionError("no")

    monkeypatch.setattr(runner, "price", broken)
    code, run_dir = run_2(tmp_path, {}, ["builtin"])
    (w,) = warmups(run_dir)
    assert code == 6 and (w["family"], w["arm"], w["attempt"], w["status"], w["error"]) == \
        ("default", "builtin", 1, "record_error", "ZeroDivisionError")
    assert journal.pending_stop(records(run_dir))["reason"] == "record_error"


# ---------------------------------------------------------------- the ceilings

def test_the_warm_ups_count_towards_the_spend(tmp_path):
    names = ["nodes", "builtin"]
    (tmp_path / "all").mkdir()
    _, whole = run_2(tmp_path / "all", {}, names)
    spent = [r["price"]["usd"] for r in warmups(whole) + sessions(whole)]
    assert len(spent) == 4 and min(spent) > 0 and journal.spend(records(whole)) == pytest.approx(sum(spent), abs=1e-12)
    reached = [(1, ["study"], 0), (2, ["study", "default"], 0), (3, ["study", "default"], 1)]
    for n, families, planned in reached:  # the ceiling is met once n sessions have ended, warm-ups first
        (tmp_path / str(n)).mkdir()
        code, run_dir = run_2(tmp_path / str(n), {}, names, stop_at_usd=sum(spent[:n]) - 1e-9)
        assert code == 0 and stops(run_dir)[-1]["reason"] == "spend"
        assert ([w["family"] for w in warmups(run_dir)], len(sessions(run_dir))) == (families, planned)


def test_a_resumed_run_counts_the_warm_ups_before_it(tmp_path):
    code, run_dir = run_2(tmp_path, {}, ["builtin"], questions=2, limit=1)
    spent = journal.spend(records(run_dir))
    assert code == 0 and spent == sum(r["price"]["usd"] for r in warmups(run_dir) + sessions(run_dir))
    code, _ = run_2(tmp_path, {}, ["builtin"], questions=2, stop_at_usd=spent)
    assert code == 0 and stops(run_dir)[-1]["reason"] == "spend"  # met before a second warm-up starts
    assert len(warmups(run_dir)) == 1 and len(sessions(run_dir)) == 1


def test_the_weekly_reading_of_a_warm_up_counts(tmp_path):
    code, run_dir = run_2(tmp_path, {"weekly": 0.93}, ["nodes", "builtin"], stop_at=0.9)
    assert code == 0 and [w["family"] for w in warmups(run_dir)] == ["study"] and sessions(run_dir) == []
    assert stops(run_dir)[-1]["detail"] == "weekly utilization 0.93 is at or over the ceiling 0.9"


# ---------------------------------------------------------------- the journal

def warmup(status="ok", flags=(), **more):
    return dict({"type": "warmup", "family": "default", "arm": "builtin", "attempt": 1, "status": status,
                 "flags": list(flags), "ts": "T"}, **more)


@pytest.mark.parametrize("record, reason", [
    (warmup(), None), (warmup("error"), None), (warmup("interrupted"), None), (warmup("record_error"), "record_error"),
    (warmup("guard", stop={"reason": "foreign_tool"}), "stop:foreign_tool"),
    (warmup("ok", ["cwd_changed"]), "cwd_changed"), (warmup("timeout", ["cwd_changed", "x"]), "cwd_changed"),
    (warmup("guard", ["cwd_changed"], stop={"reason": "foreign_tool"}), "stop:foreign_tool"),
    (warmup("record_error", ["cwd_changed"]), "cwd_changed"),
])
def test_a_stop_that_was_not_written_is_pending(record, reason):
    """The runner was killed between the record of a session and its run_stop."""
    pending = None if reason is None else {"reason": reason, "ts": "T"}
    assert journal.pending_stop([record]) == pending
    assert journal.pending_stop([dict(record, type="session")]) == pending
    assert journal.pending_stop([record, {"type": "run_start"}]) is None
    assert journal.pending_stop([record, {"type": "run_stop", "acked": reason}]) is None


def test_a_changed_folder_needs_an_answer():
    assert runner.needs_ack("cwd_changed") and not runner.needs_ack("errors")


def test_a_warm_up_is_no_attempt_of_a_session():
    recs = [warmup(price={"usd": 0.25}), {"type": "session", "key": {"qid": "q", "arm": "builtin"}, "attempt": 1,
                                          "status": "ok", "final": True, "price": {"usd": 0.5}}, warmup()]
    assert journal.state(recs) == {("q", "builtin"): {"attempts": 1, "last_attempt": 1, "failures": 0, "final": "ok"}}
    assert journal.spend(recs) == 0.75 and journal.session_usd(recs[0]) == 0.25


def test_the_journal_takes_the_record_type(tmp_path):
    with journal.Journal.open(tmp_path) as jr:
        jr.write(warmup())
    assert [r["type"] for r in journal.read(tmp_path)[0]] == ["warmup"]
