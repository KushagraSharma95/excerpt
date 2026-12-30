"""Runs of protocol cc-2 (excerptbench.cc.installed, and what excerptbench.cc.runner does for it): what a run is
refused for before anything is written, how each arm starts, the document as a real file, the guard, and the records."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import shutil

import pytest

from test_cc_support import (MODEL, library_plan, library_split, make_config, observed, quiet, records, sessions, stops,
                             tree)
from test_cc_support_2 import (ALL, ANSWER, FILE_ARMS, FIND, P, QUICK, READ, SEARCH, SMOKE, block, config_2, doc_path,
                               given, lists_data, lists_file, plan_2, run_2, signal_at, starts, warmups)

from excerptbench.cc import arms, folder, guard, installed, journal, received, runner, spec
from excerptbench.cc import plan as plans
from excerptbench.cc.lists import ListsError
from excerptbench.cc.spec import ConfigError
from excerptbench.live import prompts as live_prompts

SECRET = "zanzibar"  # a word that no file and no question holds
WRITE = {"use": "Write", "input": {"file_path": "$CWD/notes.md", "content": f"{SECRET} notes"}, "allowed": True}


def bash(command, **more):
    return dict({"use": "Bash", "input": {"command": command}}, **more)


def one(arm, *steps, **more):
    """A scenario in which the session of an arm on the first document plays these steps, and any other session the
    default ones."""
    return {"sessions": {f"{arm} {doc_path()}": dict(more, steps=[*steps, ANSWER])}}


CEILINGS = {"stop_at": 0.99, "stop_at_usd": 1000.0}  # a run of a cc-2 plan needs both


def sha(data):
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- what a run is refused for

def refused(tmp_path, error, words, plan=None, split=None, config=None, **kw):
    """Assert that a run is refused with these words before anything is written and before any session starts."""
    split = split or library_split(1)
    config = config or config_2(tmp_path)
    if "lists" not in kw:
        kw["lists"] = lists_file(tmp_path)
    kw = dict(CEILINGS, **kw)
    before = tree(tmp_path)
    with pytest.raises(error) as e:
        runner.run(config, plan or plan_2(split), split, tmp_path / "run", log=quiet, _timing=QUICK, **kw)
    assert words in str(e.value)
    assert tree(tmp_path) - before <= {"cwd"}  # the directory that the agent is asked for its version in


@pytest.mark.parametrize("change, words", [
    ({"version": "2.1.325"}, "the lists were made with version 2.1.325 of the agent, this run uses 2.1.326; make them "
                             "again with cc lists"),
    ({"model": "claude-opus-5-5"}, f"the lists were made with the model claude-opus-5-5, this run uses {MODEL}"),
    ({"agent": "claude"}, "the lists were made with the agent claude, this run uses stand-in"),
    ({"problems": ["nodes: something"]}, "the lists have problems: nodes: something"),
    ({"names": ["whole", "plugin"]}, "the lists do not cover the arms nodes, builtin, plugin-only"),
    ({"protocol": "cc-1"}, "is no lists file: its protocol must be cc-2"),
])
def test_lists_that_do_not_fit(tmp_path, change, words):
    refused(tmp_path, ListsError, words, lists=lists_file(tmp_path, lists_data(**change)))


def test_a_problem_that_the_file_does_not_note_is_found_again(tmp_path):
    data = lists_data()
    data["arms"]["plugin"] = block("plugin", servers=["plugin:excerpt:excerpt", "gmail"])
    refused(tmp_path, ListsError, "plugin: lists servers other than its own: gmail", lists=lists_file(tmp_path, data))


def test_a_run_needs_the_lists(tmp_path):
    refused(tmp_path, runner.PrepareError, "a plan of protocol cc-2 runs only with --lists, the file of cc lists",
            lists=None)
    refused(tmp_path, ListsError, "cannot read the lists", lists=tmp_path / "nowhere.json")


@pytest.mark.parametrize("given", [{"stop_at": None}, {"stop_at_usd": None}, {"stop_at": None, "stop_at_usd": None}])
def test_a_run_needs_both_ceilings(tmp_path, given):
    refused(tmp_path, runner.PrepareError, "a plan of protocol cc-2 runs only with both ceilings, "
            "--stop-at-utilization and --stop-at-usd", **given)


def test_an_installed_plan_runs_only_under_its_own_hash(tmp_path):
    split = library_split(1, name="test")
    plan = plan_2(split, ["builtin"])
    own, other = plans.plan_hash(plan), plans.plan_hash(plan_2(split, ["plugin"]))
    refused(tmp_path, runner.PrepareError, "a plan of the kind installed runs only with --plan-sha256; this one has "
            f"{own}", plan, split)
    for wrong in (other, own.upper(), own[:12], ""):
        refused(tmp_path, runner.PrepareError, f"--plan-sha256 names another plan; this one has {own}", plan, split,
                plan_sha256=wrong)
    code, run_dir = run_2(tmp_path, {}, ["builtin"], split=split, plan_sha256=own)
    assert code == 0 and starts(run_dir)[0]["plan_hash"] == own
    assert [r["key"]["split"] for r in sessions(run_dir)] == ["test"]


def test_a_rehearsal_may_be_named_by_its_hash_too(tmp_path):
    split = library_split(1)
    refused(tmp_path, runner.PrepareError, "--plan-sha256 names another plan", split=split, plan_sha256="0" * 64)
    assert run_2(tmp_path, {}, ["nodes"], split=split,
                 plan_sha256=plans.plan_hash(plan_2(split, ["nodes"])))[0] == 0


def test_a_plan_of_cc_1_takes_neither_option(tmp_path):
    split = library_split(6)
    plan = library_plan(split, 1)
    for option in ({"lists": lists_file(tmp_path)}, {"lists": None, "plan_sha256": plans.plan_hash(plan)}):
        refused(tmp_path, runner.PrepareError, "--lists and --plan-sha256 are only for plans of protocol cc-2", plan,
                split, make_config(tmp_path, {}), stop_at=None, stop_at_usd=None, **option)


def test_a_plan_of_cc_2_takes_no_predictions(tmp_path):
    refused(tmp_path, runner.PrepareError, "--predictions is only for plans of the kinds", predictions=tmp_path)


def test_the_document_sizes_are_checked(tmp_path):
    split = library_split(1)
    plan = plan_2(split, ["builtin"])
    size = plan["sessions"][0]["file_tokens"]
    wrong = dict(plan, sessions=[dict(plan["sessions"][0], file_tokens=size + 1)])
    refused(tmp_path, runner.PrepareError, f"the plan says {size + 1}", wrong, split)


@pytest.mark.parametrize("change, words", [
    ({"files_cwd": None}, "the arm builtin needs files_cwd in the configuration"),
    ({"plugin_dir": None}, "the arm plugin needs plugin_dir in the configuration"),
    ({"isolation": "both"}, "a run of protocol cc-2 needs isolation 'sources', not 'both'"),
])
def test_what_the_configuration_must_say(tmp_path, change, words):
    refused(tmp_path, ConfigError, words, config=dataclasses.replace(config_2(tmp_path), **change))


def test_a_plugin_that_has_changed(tmp_path):
    config = config_2(tmp_path)
    (tmp_path / "plugin" / "skills" / "excerpt" / "SKILL.md").write_text("another text\n", encoding="utf-8")
    refused(tmp_path, arms.PluginError, "has the digest", config=config)


@pytest.mark.parametrize("names, change, sha256", [(["whole", "nodes"], {"files_cwd": None, "plugin_dir": None}, None),
                                                   (["builtin"], {"plugin_dir": None}, None),
                                                   (["plugin-only"], {}, "own")])
def test_a_plan_needs_only_what_its_arms_use(tmp_path, names, change, sha256):
    config = dataclasses.replace(config_2(tmp_path), **change)
    code, run_dir = run_2(tmp_path, names=names, config=config, lists=lists_file(tmp_path, lists_data(names)))
    assert code == 0 and [r["status"] for r in sessions(run_dir)] == ["ok"] * len(names)
    assert starts(run_dir)[0]["plugin_sha256"] == (config.plugin_sha256 if sha256 else None)
    assert (tmp_path / "files").exists() == ("files_cwd" not in change)


# ---------------------------------------------------------------- how each arm starts

@pytest.fixture(scope="module")
def five(tmp_path_factory):
    """A finished run of the five arms on one question: (its folder, the run directory, the configuration, what the
    runner printed)."""
    tmp_path = tmp_path_factory.mktemp("five")
    config, lines = config_2(tmp_path), []
    code, run_dir = run_2(tmp_path, config=config, log=lines.append)
    assert code == 0
    return tmp_path, run_dir, config, lines


def seen_by(five, record):
    """What the stand-in was given in a planned session."""
    tmp_path, run_dir, _, _ = five
    arm = record["key"]["arm"]
    return given(tmp_path, arm) if arm in FILE_ARMS else observed(run_dir, f"{record['n']}-{arm}-a1")


def test_a_run_of_five_arms(five):
    tmp_path, run_dir, _, lines = five
    plan = plan_2(library_split(1))
    assert [(r["n"], r["key"]["arm"], r["status"], r["final"], r["flags"]) for r in sessions(run_dir)] == \
        [(s["n"], s["arm"], "ok", True, []) for s in plan["sessions"]]
    assert [s["reason"] for s in stops(run_dir)] == ["done"]
    assert stops(run_dir)[0]["counts"] == {"this_run": 5, "done": 5, "left": 0}
    assert [line.split(":")[0] for line in lines] == ["preflight"] + [f"warm-up {f} {a} attempt 1" for f, a in (
        ("study", "whole"), ("default", "builtin"), ("plugin-only", "plugin-only"))] + \
        [f"session {s['n']} {s['arm']} attempt 1" for s in plan["sessions"]] + ["stopped"]
    assert not any(str(tmp_path) in line or "Harbour" in line for line in lines)


def test_each_arm_gets_its_command_line_its_environment_and_its_directory(five):
    _, run_dir, config, _ = five
    question = library_split(1).questions[0]
    for r in sessions(run_dir):
        arm, seen = r["key"]["arm"], seen_by(five, r)
        study = arm not in FILE_ARMS
        prompt = live_prompts.question_turn(r["nonce"], doc_path(), question)
        mcp = str(run_dir / "sessions" / f"{r['n']}-{arm}-a1" / "mcp.json") if study else None
        assert seen["argv"] == arms.argv(config, arm, prompt, mcp)[2:]  # without the interpreter and its -I
        assert seen["argv"][seen["argv"].index("--max-turns") + 1] == ("8" if study else "16")
        assert ("--plugin-dir" in seen["argv"], "--mcp-config" in seen["argv"], "--tools" in seen["argv"]) == \
            (arm in ("plugin", "plugin-only"), study, arm not in ("builtin", "plugin"))
        assert seen["env"] == arms.clean_env(config, arm, *guard.host_env()) and seen["stdin"] == "empty"
        assert ("ENABLE_TOOL_SEARCH" in seen["env"]) == (arm not in ("builtin", "plugin"))
        assert seen["cwd"] == os.path.realpath(config.session_cwd if study else config.files_cwd)


def test_the_five_prompts_differ_only_in_their_first_line(five):
    prompts = [seen_by(five, r)["argv"][4] for r in sessions(five[1])]
    assert len({p.split("\n", 1)[0] for p in prompts}) == 5 and len({p.split("\n", 1)[1] for p in prompts}) == 1
    assert prompts[0].split("\n")[1:] == ["File: synthetic/lib-0.md",
                                          "Question: What item does the maps record 0 of library 0 list?"]


def test_the_agent_finds_the_document_and_nothing_else(five):
    tmp_path, run_dir, config, _ = five
    document = (run_dir / "docs" / doc_path()).read_bytes()
    assert document == library_split(1).docs["lib-0"].markdown.encode("utf-8")
    for arm in FILE_ARMS:
        assert given(tmp_path, arm)["files"] == {doc_path(): sha(document)}
    smoke = (run_dir / "docs" / SMOKE).read_bytes()
    for arm in ("builtin", "plugin-only"):  # their warm-ups
        assert given(tmp_path, arm, SMOKE)["files"] == {SMOKE: sha(smoke)}
    assert os.listdir(config.files_cwd) == [] and os.listdir(config.session_cwd) == []


def test_each_question_has_its_own_document(tmp_path):
    code, run_dir = run_2(tmp_path, names=["builtin", "plugin-only"], questions=3)
    assert code == 0
    for i in range(3):
        for arm in ("builtin", "plugin-only"):
            assert list(given(tmp_path, arm, doc_path(i))["files"]) == [doc_path(i)]
            assert not (tmp_path / "observed" / f"{arm}-synthetic_lib-{i}.md-2.json").exists()
    assert os.listdir(tmp_path / "files") == []


def test_the_start_record(five):
    tmp_path, run_dir, config, _ = five
    start = starts(run_dir)[0]
    assert (start["protocol"], start["instructions"], start["manifest_sha256"]) == ("cc-2", "neutral", None)
    assert start["lists_sha256"] == sha((tmp_path / "lists.json").read_bytes())
    assert start["plugin_sha256"] == config.plugin_sha256
    assert list(start["arms"]) == ALL
    for arm, about in start["arms"].items():
        assert about["argv"] == arms.argv_template(config, arm)
        assert about["env_names"] == sorted(arms.clean_env(config, arm, *guard.host_env()))
        assert about["cwd"] == ("files_cwd" if arm in FILE_ARMS else "session_cwd")
    argv = start["arms"]["plugin-only"]["argv"]
    assert argv[argv.index("-p") + 1] == "<prompt>" and argv[argv.index("--append-system-prompt") + 1] == \
        "<instructions>" and argv[argv.index("--tools") + 1] == ""


# ---------------------------------------------------------------- a session that changes its folder

CHANGES = [
    (WRITE, "the folder holds more than the document: 1 file", ["notes.md"]),
    (dict(WRITE, input={"file_path": "$CWD/$PATH", "content": SECRET}), "the document was changed", []),
    (bash("rm $CWD/$PATH", allowed=True), "the document was removed", []),
    (bash("mkdir $CWD/drafts", allowed=True), "the folder holds more than the document: 1 folder", ["drafts"]),
    (bash("ln -s /etc $CWD/synthetic/etc", allowed=True), "the folder holds more than the document: 1 link",
     ["synthetic"]),
    (bash("mv $CWD/$PATH $CWD/synthetic/moved.md", allowed=True),
     "the document was removed; the folder holds more than the document: 1 file", ["synthetic"]),
]


@pytest.mark.parametrize("step, words, left", CHANGES)
def test_a_session_that_changes_its_folder_stops_the_run(tmp_path, step, words, left):
    lines = []
    config = config_2(tmp_path, one("builtin", READ, step))
    code, run_dir = run_2(tmp_path, names=["builtin"], questions=2, config=config, log=lines.append)
    assert code == 3
    (r,) = sessions(run_dir)
    assert (r["status"], r["final"], r["flags"], r["cwd_changes"]) == ("guard", False, ["cwd_changed"],
                                                                       words.split("; "))
    assert r["stop"] == {"reason": "cwd_changed", "detail": words}
    stop = stops(run_dir)[-1]
    assert (stop["reason"], stop["detail"], stop["needs_ack"]) == ("cwd_changed", words, True)
    assert stop["counts"] == {"this_run": 0, "done": 0, "left": 2}
    assert lines[-1] == f"stopped: cwd_changed ({words}); sessions done 0 of 2, this run 0"
    assert SECRET not in (run_dir / journal.JOURNAL).read_text(encoding="utf-8")
    assert sorted(os.listdir(tmp_path / "files")) == left  # the document is gone, what the session made is not
    with pytest.raises(runner.StopNotAcknowledged, match="repeat the command with --ack-stop cwd_changed"):
        run_2(tmp_path, names=["builtin"], questions=2, config=config)
    config = config_2(tmp_path, {})
    if left:  # an answer does not make up for a folder that still holds something
        assert run_2(tmp_path, names=["builtin"], questions=2, config=config, ack="cwd_changed")[0] == 3
        stop = stops(run_dir)[-1]
        assert (stop["reason"], stop["needs_ack"], stop["acked"]) == ("preflight", False, "cwd_changed")
        assert re.search(r"files_cwd \S+ is not empty \(1 (file|folder|link)\)", stop["detail"])
        shutil.rmtree(tmp_path / "files")
    code, _ = run_2(tmp_path, names=["builtin"], questions=2, config=config, ack=None if left else "cwd_changed")
    assert code == 0 and [(x["n"], x["attempt"], x["status"]) for x in sessions(run_dir)] == \
        [(0, 1, "guard"), (0, 2, "ok"), (1, 1, "ok")]  # it runs again, as after every other stop


def test_a_file_of_the_macs_file_browser_is_no_change(tmp_path):
    steps = [bash(f"touch $CWD/{where}.DS_Store", allowed=True) for where in ("", "synthetic/")]
    code, run_dir = run_2(tmp_path, one("builtin", *steps), ["builtin"])
    assert code == 0 and sessions(run_dir)[0]["flags"] == [] and sessions(run_dir)[0]["cwd_changes"] == []


def test_a_guard_decision_comes_before_a_changed_folder(tmp_path):
    foreign = {"use": "mcp__other__send", "input": {}, "result": "sent"}
    code, run_dir = run_2(tmp_path, one("builtin", WRITE, foreign), ["builtin"])
    (r,), stop = sessions(run_dir), stops(run_dir)[-1]
    assert code == 3 and (r["status"], r["flags"][:1]) == ("guard", ["cwd_changed"])
    assert stop["reason"] == "stop:foreign_tool_call"
    assert stop["detail"].endswith("; files_cwd: the folder holds more than the document: 1 file")
    assert not (tmp_path / "files" / "synthetic").exists()


def test_a_session_that_timed_out_is_checked_too(tmp_path):
    config = config_2(tmp_path, one("builtin", WRITE, hang_after=10))
    code, run_dir = run_2(tmp_path, names=["builtin"], config=config, timing=runner.Timing(5, 0.5))
    (r,) = sessions(run_dir)
    assert code == 3 and (r["status"], r["final"], r["flags"]) == ("guard", False, ["cwd_changed"])
    assert stops(run_dir)[-1]["reason"] == "cwd_changed"  # it is not tried again before someone has looked
    os.unlink(tmp_path / "files" / "notes.md")
    config = config_2(tmp_path, {})
    assert run_2(tmp_path, names=["builtin"], config=config, ack="cwd_changed")[0] == 0
    assert [(x["attempt"], x["status"]) for x in sessions(run_dir)] == [(1, "guard"), (2, "ok")]


@pytest.mark.parametrize("changes", [False, True])
def test_a_session_that_was_interrupted_is_checked_too(tmp_path, changes):
    scenario = one("builtin", WRITE if changes else READ, hang_after=10)
    with signal_at(tmp_path / "run" / "sessions" / "0-builtin-a1" / "stream.jsonl", 10):
        code, run_dir = run_2(tmp_path, scenario, ["builtin"])
    (r,), stop = sessions(run_dir), stops(run_dir)[-1]
    assert r["status"] == ("guard" if changes else "interrupted") and (r["flags"] == ["cwd_changed"]) == changes
    assert (code, stop["reason"], stop["needs_ack"]) == ((3, "cwd_changed", True) if changes else
                                                         (143, "signal:TERM", False))
    assert os.listdir(tmp_path / "files") == (["notes.md"] if changes else [])


def test_a_warm_up_that_changes_the_folder_stops_the_run(tmp_path):
    scenario = {"sessions": {f"builtin {SMOKE}": {"steps": [WRITE, ANSWER]}}}
    code, run_dir = run_2(tmp_path, scenario, ["builtin"])
    assert code == 3 and sessions(run_dir) == [] and [w["flags"] for w in warmups(run_dir)] == [["cwd_changed"]]
    assert (stops(run_dir)[-1]["reason"], stops(run_dir)[-1]["needs_ack"]) == ("cwd_changed", True)


def test_a_record_that_cannot_be_built_keeps_the_change(tmp_path, monkeypatch):
    def broken(*_args, **_kw):
        raise ZeroDivisionError("no")

    monkeypatch.setattr(received, "measure", broken)
    code, run_dir = run_2(tmp_path, one("builtin", WRITE), ["builtin"])
    (r,) = sessions(run_dir)
    assert code == 3 and (r["status"], r["flags"], r["cwd_changes"]) == \
        ("record_error", ["cwd_changed"], ["the folder holds more than the document: 1 file"])
    assert stops(run_dir)[-1]["reason"] == "cwd_changed" and journal.pending_stop(records(run_dir))["reason"] == \
        "cwd_changed"


def test_without_a_change_such_a_record_stops_the_run_as_in_cc_1(tmp_path, monkeypatch):
    def broken(*_args, **_kw):
        raise ZeroDivisionError("no")

    monkeypatch.setattr(received, "measure", broken)
    code, run_dir = run_2(tmp_path, {}, ["builtin"])
    assert (code, stops(run_dir)[-1]["reason"], sessions(run_dir)[0]["status"]) == (6, "record_error", "record_error")
    assert os.listdir(tmp_path / "files") == []


def test_a_document_that_cannot_be_written_ends_the_run_and_leaves_nothing(tmp_path, monkeypatch):
    def full(self, path, text):
        placed(self, path, text)
        raise OSError(28, "No space left on device")

    placed = folder.Folder.place
    monkeypatch.setattr(folder.Folder, "place", full)
    with pytest.raises(OSError, match="No space left"):
        run_2(tmp_path, {}, ["builtin"])
    assert (stops(tmp_path / "run")[-1]["reason"], stops(tmp_path / "run")[-1]["detail"]) == ("crash", "OSError")
    assert os.listdir(tmp_path / "files") == [] == os.listdir(tmp_path / "observed")  # no session was started


def between(tmp_path, action):
    """A log that does something to the folder once the first planned session has ended."""
    def log(line):
        if line.startswith("session 0"):
            action(tmp_path / "files")
    return log


@pytest.mark.parametrize("action, words", [
    (lambda files: (files / "a.txt").write_text("x", encoding="utf-8"), "before a session: 1 file"),
    (lambda files: os.rename(files, f"{files}-old"), "before a session: the folder was replaced or removed"),
])
def test_what_comes_into_the_folder_between_two_sessions(tmp_path, action, words):
    code, run_dir = run_2(tmp_path, {}, ["plugin-only"], questions=2, log=between(tmp_path, action))
    stop = stops(run_dir)[-1]
    assert code == 3 and (stop["reason"], stop["detail"], stop["needs_ack"]) == ("cwd_changed", words, True)
    assert [(r["n"], r["flags"]) for r in sessions(run_dir)] == [(0, [])]


# ---------------------------------------------------------------- what lies in the folder at the start

@pytest.mark.parametrize("path", [doc_path(), doc_path(1), SMOKE])
def test_a_document_that_a_killed_run_left_is_removed(tmp_path, path):
    split = library_split(2)
    texts = {doc_path(i): split.docs[f"lib-{i}"].markdown for i in range(2)}
    texts[SMOKE] = installed.smoke_split().docs["harbour-library"].markdown
    left = tmp_path / "files" / path
    left.parent.mkdir(parents=True)
    left.write_bytes(texts[path].encode("utf-8"))
    lines = []
    code, run_dir = run_2(tmp_path, {}, ["builtin"], questions=2, split=split, log=lines.append)
    assert code == 0 and lines[0] == f"removed {path}, which an earlier run left in files_cwd"
    assert [r["status"] for r in sessions(run_dir)] == ["ok", "ok"] and os.listdir(tmp_path / "files") == []


@pytest.mark.parametrize("path, text", [(doc_path(), "not the document"), (doc_path(5), "x"), ("notes.md", "x")])
def test_anything_else_at_the_start_stops_the_run(tmp_path, path, text):
    left = tmp_path / "files" / path
    left.parent.mkdir(parents=True)
    left.write_text(text, encoding="utf-8")
    code, run_dir = run_2(tmp_path, {}, ["builtin"])
    (stop,) = records(run_dir)
    assert code == 3 and (stop["reason"], stop["needs_ack"]) == ("preflight", False)
    assert f"files_cwd {tmp_path / 'files'} is not empty (1 file); it must hold nothing when a run starts" == \
        stop["detail"]
    assert left.read_text(encoding="utf-8") == text and sorted(os.listdir(run_dir)) == [journal.JOURNAL]


# ---------------------------------------------------------------- the guard in the arms whose document is a real file

GUARDED = [
    ({"extra_tools": ["NewTool"]}, "foreign_tool", "NewTool"),
    ({"extra_tools": ["mcp__gmail__send"]}, "foreign_tool", "mcp__gmail__send"),
    ({"extra_tools": [spec.KEPT_OUT_TOOLS[0]], "ignore_disallowed": True}, "foreign_tool", spec.KEPT_OUT_TOOLS[0]),
    ({"extra_servers": ["gmail"]}, "foreign_server", "gmail"),
    ({"plugins": [{"name": "superpowers"}]}, "plugins_loaded", "superpowers"),
    ({"missing_tools": [P + "excerpt_read"]}, "missing_tool", P + "excerpt_read"),
    ({"missing_tools": ["Read"]}, "missing_tool", "Read"),
    ({"missing_tools": ["ToolSearch"]}, "init_missing", "tools: ToolSearch"),
    ({"api_key_source": "user"}, "api_key", "apiKeySource"),
    ({"model_override": "claude-opus-5-5"}, "wrong_model", "claude-opus-5-5"),
    ({"overage": True}, "overage", ""),
    ({"limit": True}, "limit_reached", ""),
]


@pytest.mark.parametrize("change, reason, named", GUARDED)
def test_a_session_that_shows_what_the_lists_do_not(tmp_path, change, reason, named):
    scenario = {"sessions": {f"plugin {doc_path()}": change}}
    config = config_2(tmp_path, scenario)
    code, run_dir = run_2(tmp_path, names=["builtin", "plugin"], config=config)
    stop, last = stops(run_dir)[-1], sessions(run_dir)[-1]
    assert code == 3 and (stop["reason"], stop["needs_ack"]) == (f"stop:{reason}", True) and named in stop["detail"]
    assert (last["key"]["arm"], last["status"], last["final"]) == ("plugin", "guard", False)
    assert os.listdir(tmp_path / "files") == []
    config = config_2(tmp_path, {})  # the cause is dealt with
    assert run_2(tmp_path, names=["builtin", "plugin"], config=config, ack=f"stop:{reason}")[0] == 0
    assert [(r["attempt"], r["status"]) for r in sessions(run_dir) if r["key"]["arm"] == "plugin"] == \
        [(1, "guard"), (2, "ok")]


@pytest.mark.parametrize("change, reason", [({"extra_tools": ["Bash"]}, "foreign_tool"),
                                            ({"plugins": [{"name": "superpowers"}]}, "plugins_loaded")])
def test_the_lists_hold_in_the_arms_of_the_study_too(tmp_path, change, reason):
    config = config_2(tmp_path, {"sessions": {"0-nodes-a1": change}})
    code, run_dir = run_2(tmp_path, names=["nodes"], config=config)
    assert code == 3 and stops(run_dir)[-1]["reason"] == f"stop:{reason}"


def test_the_lists_replace_the_tolerated_names(tmp_path):
    """A tool that cc-1 tolerates is foreign unless the lists name it; one that they name is none."""
    scenario = {"extra_tools": ["EndConversation"]}
    assert "EndConversation" in spec.TOLERATED_TOOLS
    assert run_2(tmp_path, scenario, ["nodes"])[0] == 3
    stop = stops(tmp_path / "run")[-1]
    assert stop["reason"] == "stop:foreign_tool" and "EndConversation" in stop["detail"]
    data = lists_data(["nodes"])
    data["arms"]["nodes"] = block("nodes", tools=block("nodes")["tools"] + ["EndConversation"])
    (tmp_path / "again").mkdir()
    assert run_2(tmp_path / "again", scenario, ["nodes"], lists=lists_file(tmp_path, data, "more.json"))[0] == 0


def test_a_server_that_does_not_start_is_an_error_and_tried_again(tmp_path):
    config = config_2(tmp_path, {"sessions": {f"plugin {doc_path()} 1": {"server_failed": True}}})
    code, run_dir = run_2(tmp_path, names=["builtin", "plugin"], config=config)
    assert code == 0 and [(r["attempt"], r["status"], "server_not_connected" in r["flags"]) for r in sessions(run_dir)
                          if r["key"]["arm"] == "plugin"] == [(1, "error", True), (2, "ok", False)]


# ---------------------------------------------------------------- calls of tools

def played(tmp_path, arm, *steps):
    """(the record of one session of an arm that plays these steps, the run's exit code)"""
    code, run_dir = run_2(tmp_path, one(arm, *steps), [arm])
    return sessions(run_dir)[-1], code


def test_a_call_of_a_tool_that_does_not_exist_is_a_flag(tmp_path):
    r, code = played(tmp_path, "builtin", {"use": "Grep", "input": {"pattern": "x"}}, READ)
    assert code == 0 and (r["status"], r["flags"]) == ("ok", ["unlisted_tool_call"])
    assert [c[0] for c in r["received"]["calls"]] == ["Grep", "Read"]


def test_a_foreign_tool_that_failed_is_a_flag(tmp_path):
    r, code = played(tmp_path, "builtin", {"use": "mcp__other__send", "input": {}}, READ)
    assert code == 0 and (r["status"], r["flags"]) == ("ok", ["unlisted_tool_call"])


def test_a_foreign_tool_that_worked_stops_the_run(tmp_path):
    r, code = played(tmp_path, "builtin", {"use": "mcp__other__send", "input": {}, "result": "sent"}, READ)
    assert code == 3 and (r["status"], r["stop"]["reason"]) == ("guard", "foreign_tool_call")
    assert r["stop"]["detail"] == "a tool that the init line does not list has worked: [unlisted]"


def test_a_subagent_is_the_listed_tool_task(tmp_path):
    agent = {"use": "Agent", "input": {"prompt": f"look for {SECRET}"}, "result": "nothing", "side": MODEL}
    r, code = played(tmp_path, "plugin", agent, FIND, SEARCH)
    assert code == 0 and (r["status"], r["flags"], r["side_calls"]) == ("ok", [], 1)
    assert [c[0] for c in r["received"]["calls"]] == ["Task", "ToolSearch", "excerpt_search"]
    assert (r["received"]["subagent_calls"], r["received"]["side_calls"]) == (1, 1)
    side, price = r["price"]["side"][0], r["price"]
    assert side["model"] == MODEL and side["usd"] > 0
    assert price["usd"] == pytest.approx(sum(c["usd"] for c in price["calls"]) + side["usd"], abs=1e-15)


@pytest.mark.parametrize("helpers, code", [((), 3), (("claude-haiku-5-5",), 0), (("claude-opus-5-5",), 3)])
def test_a_call_by_a_second_model_needs_a_helper(tmp_path, helpers, code):
    """The agent reports ids with a date at the end; under cc-2 a helper's name matches by its beginning."""
    dated, sonnet = "claude-haiku-5-5-20261001", "claude-sonnet-5-5"
    agent = {"use": "Agent", "input": {}, "result": "nothing", "side": dated}
    config = config_2(tmp_path, one("builtin", agent, READ), model=sonnet, helper_models=helpers)
    split = library_split(1)
    plan = dict(plan_2(split, ["builtin"]), model=sonnet)
    got = runner.run(config, plan, split, tmp_path / "run", log=quiet, _timing=QUICK,
                     lists=lists_file(tmp_path, lists_data(model=sonnet)), **CEILINGS)
    r = sessions(tmp_path / "run")[-1]
    assert got == code and r["status"] == ("ok" if code == 0 else "guard")
    if code == 0:  # priced at the second model's list price
        assert (r["price"]["side"][0]["model"], r["price"]["side"][0]["profile"]) == (dated, "haiku-5.5")
    else:
        assert r["stop"]["reason"] == "model_changed"


# ---------------------------------------------------------------- the records

def test_the_arms_of_the_study_keep_the_records_of_cc_1(five, tmp_path):
    split = library_split(1)
    plan = {**plan_2(split), "protocol": "cc-1", "kind": "smoke"}
    del plan["arms"]
    plan["sessions"] = [dict(s, n=n) for n, s in enumerate(s for s in plan["sessions"] if s["arm"] in spec.ARMS)]
    assert runner.run(make_config(tmp_path, {}), plan, split, tmp_path / "run", log=quiet, _timing=QUICK) == 0
    old = {r["key"]["arm"]: r for r in sessions(tmp_path / "run")}
    new = {r["key"]["arm"]: r for r in sessions(five[1])}
    varies = {"n", "ts", "nonce", "started", "ended", "wall_s"}
    for arm in spec.ARMS:
        assert set(new[arm]) == set(old[arm]) | {"received", "denials", "cwd_changes", "cycles", "answer_cycle",
                                                "side_same", "totals"}
        for key in set(old[arm]) - varies:
            if key == "init":  # its names are kept as one hash too
                new[arm][key].pop("names_sha256")
            if key == "result":  # with the agent's own count of helpers, which this stand-in does not give
                assert new[arm][key].pop("spawned") is None
            assert new[arm][key] == old[arm][key], key
        assert new[arm]["denials"] == 0 and new[arm]["cwd_changes"] == []


def test_the_fields_of_the_tool_server_are_null_in_the_other_arms(five):
    for r in sessions(five[1]):
        fields = [r[k] for k in ("tool_calls", "first_read", "all_reads", "fallback")]
        assert (fields == [None] * 4) == (r["key"]["arm"] in FILE_ARMS)


def test_what_each_arm_received(five):
    got = {r["key"]["arm"]: r["received"] for r in sessions(five[1])}
    names = {arm: [c[0] for c in got[arm]["calls"]] for arm in ALL}
    assert names == {"whole": ["mcp__docstore__read_file"], "nodes": ["mcp__docstore__read_file"],
                     "builtin": ["Read"], "plugin": ["ToolSearch", "excerpt_search"],
                     "plugin-only": ["excerpt_search"]}
    assert {arm: got[arm]["end"]["whole"] for arm in ALL} == {"whole": True, "nodes": False, "builtin": True,
                                                              "plugin": False, "plugin-only": False}
    assert {arm: got[arm]["first"]["index"] for arm in ALL} == {**dict.fromkeys(ALL, 0), "plugin": 1}
    assert got["plugin"]["first"]["share"] == got["plugin-only"]["first"]["share"] == got["plugin"]["end"]["share"]
    assert 0 < got["plugin"]["first"]["share"] < 1
    assert all(got[arm]["first"]["judgement"]["hit"] for arm in ALL)


def test_the_measures_agree_with_the_servers_log(five):
    """In the arms of the study both ways to measure a read are there."""
    for r in sessions(five[1]):
        if r["key"]["arm"] in spec.ARMS:
            assert r["received"]["first"]["judgement"] == r["first_read"]["judgement"]
            assert r["received"]["end"]["whole"] == r["all_reads"]["whole"]


def test_a_denied_call_is_counted_twice_over(tmp_path):
    r, code = played(tmp_path, "builtin", dict(WRITE, allowed=False), READ)
    assert code == 0 and (r["status"], r["denials"], r["received"]["denied"]) == ("ok", 1, 1)
    assert SECRET not in json.dumps(r) and r["cwd_changes"] == []


def test_a_session_without_a_result_has_no_count_of_denials(tmp_path):
    config = config_2(tmp_path, one("builtin", READ, crash_after=12), retries=0)
    code, run_dir = run_2(tmp_path, names=["builtin"], config=config)
    (r,) = sessions(run_dir)
    assert code == 0 and (r["status"], r["denials"]) == ("error", None)
    assert r["received"]["end"]["reads"] == 1  # what it had received is measured all the same


def test_the_plugins_skill_and_a_pointer(tmp_path):
    skill = {"use": "Skill", "input": {"skill": "excerpt:excerpt"}}
    r, code = played(tmp_path, "plugin", skill, FIND, SEARCH, dict(READ, pointer=True), bash("cat $CWD/$PATH"))
    got = r["received"]
    assert code == 0 and r["flags"] == []
    assert [c[:3] for c in got["calls"]] == [
        ["Skill", "builtin", "plugin"], ["ToolSearch", "builtin", "plugin"], ["excerpt_search", "plugin", None],
        ["Read", "builtin", "full"], ["Bash", "builtin", "cat"]]
    assert (got["skill_plugin"], got["tool_search"], got["pointers"], got["plugin_calls"], got["plugin_reads"]) == \
        (1, 1, 1, 1, 1)
    assert got["first"]["tool"] == "excerpt_search" and got["end"]["whole"] is True


# ---------------------------------------------------------------- resuming

def test_a_run_is_resumed_with_the_lists_it_started_with(tmp_path):
    first = lists_file(tmp_path)
    assert run_2(tmp_path, {}, ["builtin"], questions=2, limit=1, lists=first)[0] == 0
    run_dir = tmp_path / "run"
    before = (run_dir / journal.JOURNAL).read_bytes()
    other = lists_file(tmp_path, lists_data(["builtin"]), "other.json")  # as good, but another file
    with pytest.raises(runner.PrepareError) as e:
        run_2(tmp_path, {}, ["builtin"], questions=2, lists=other)
    assert str(e.value) == (
        f"the run started with the lists whose file has the SHA-256 {sha(first.read_bytes())[:12]}, and this "
        f"invocation gives {sha(other.read_bytes())[:12]}; a run is resumed only with the lists it started with")
    assert (run_dir / journal.JOURNAL).read_bytes() == before and not (run_dir / journal.LOCK).exists()
    copy = tmp_path / "copy.json"
    copy.write_bytes(first.read_bytes())
    assert run_2(tmp_path, {}, ["builtin"], questions=2, lists=copy)[0] == 0  # the content counts, not the path
    assert [r["lists_sha256"] for r in starts(run_dir)] == [sha(first.read_bytes())] * 2


def test_resume_problem_reads_every_start():
    setup = installed.Setup({}, "a" * 64, None)
    same, other = {"type": "run_start", "lists_sha256": "a" * 64}, {"type": "run_start", "lists_sha256": "b" * 64}
    assert installed.resume_problem([], setup) is None
    assert installed.resume_problem([same, {"type": "run_stop"}, same], setup) is None
    assert "SHA-256 bbbbbbbbbbbb, and this invocation gives aaaaaaaaaaaa" in installed.resume_problem([other, same],
                                                                                                     setup)
    assert "SHA-256 none" in installed.resume_problem([same, {"type": "run_start"}], setup)


def test_another_version_of_the_agent_needs_new_lists(tmp_path):
    """A session that reports another version than the preflight stops the run, and the next start refuses the lists."""
    config = config_2(tmp_path, {"sessions": {f"builtin {doc_path()}": {"init_version": "2.1.327"}}})
    code, run_dir = run_2(tmp_path, names=["builtin"], questions=2, config=config)
    assert code == 5 and stops(run_dir)[-1]["reason"] == "version_changed"
    config = config_2(tmp_path, {"version": "2.1.327"})
    with pytest.raises(ListsError, match="made with version 2.1.326 of the agent, this run uses 2.1.327"):
        run_2(tmp_path, names=["builtin"], questions=2, config=config, ack="version_changed")
