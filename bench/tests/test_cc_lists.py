"""The lists file of protocol cc-2: its rules (excerptbench.cc.lists), how it is made from the agent itself
(`installed.make_lists`), and the command `cc lists`."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

from test_cc_support import MODEL, assistant_obj, gone, init_obj, quiet, tree
from test_cc_support_2 import (ALL, FILE_ARMS, P, QUICK, SMOKE, block, config_2, given, lists_data, lists_file,
                               names_hash, run_2, shown_names)

from excerptbench.cc import arms, cli, installed, lists, runner, spec, stream
from excerptbench.cc.guard import GuardError
from excerptbench.cc.lists import ListsError

BENCH = Path(__file__).resolve().parent.parent
KEPT_OUT = "mcp__claude-code-remote__list_events"  # written out here on purpose, as in test_cc_arms


# ---------------------------------------------------------------- what an arm must show

@pytest.fixture
def config(tmp_path):
    return config_2(tmp_path)


@pytest.mark.parametrize("name", ALL)
def test_what_the_stand_in_shows_is_no_problem(config, name):
    assert lists.problems(config, name, block(name)) == []


def found(config, name, **change):
    return lists.problems(config, name, block(name, **change))


def without(names, *gone_):
    return [n for n in names if n not in gone_]


def test_the_arms_own_tools_must_be_there(config):
    for name in ALL:
        for tool in arms.get(name).tools:
            assert found(config, name, tools=without(block(name)["tools"], tool)) == \
                [f"{name}: does not list its own tools: {tool}"]
    assert found(config, "builtin", tools=[]) == ["builtin: does not list its own tools: Bash, Read"]


def test_tools_beside_the_arms_own(config):
    for name in ALL:
        for other in ("mcp__other__x", "[withheld]", "mcp__docstore__read_file" if name in FILE_ARMS else P + "x"):
            assert found(config, name, tools=block(name)["tools"] + [other]) == \
                [f"{name}: lists tools that are neither its own nor built in: {other}"]
    for name in ("builtin", "plugin"):  # another built-in tool is a part of the agent
        assert found(config, name, tools=block(name)["tools"] + ["Glob", "NewTool"]) == []
    for name in ("whole", "nodes", "plugin-only"):
        assert found(config, name, tools=block(name)["tools"] + ["EndConversation"]) == []  # tolerated in cc-1 too
        assert found(config, name, tools=block(name)["tools"] + ["ToolSearch", "Bash"]) == \
            [f"{name}: lists built-in tools although they are switched off: Bash, ToolSearch"]
    assert found(config, "builtin", tools=block("builtin")["tools"] + [P + "excerpt_read"]) == \
        [f"builtin: lists tools that are neither its own nor built in: {P}excerpt_read"]


def test_a_tool_that_the_command_line_keeps_out_is_a_problem_of_its_own(config):
    """In builtin and plugin, whose command line has the option; in the other arms it is a foreign tool like any
    other. Every arm names it once, and no configuration tolerates it."""
    kept_out = "lists tools that its command line keeps out"
    foreign = "lists tools that are neither its own nor built in"
    heading = {"whole": foreign, "nodes": foreign, "builtin": kept_out, "plugin": kept_out, "plugin-only": foreign}
    lenient = dataclasses.replace(config, tolerated_tools=config.tolerated_tools + (KEPT_OUT,))
    for name in ALL:
        shown = block(name)["tools"]
        assert found(config, name, tools=shown) == []
        for cfg in (config, lenient):
            assert found(cfg, name, tools=shown + [KEPT_OUT]) == [f"{name}: {heading[name]}: {KEPT_OUT}"]
        assert found(config, name, tools=shown + [KEPT_OUT, "mcp__other__x"]) == (
            [f"{name}: {kept_out}: {KEPT_OUT}", f"{name}: {foreign}: mcp__other__x"] if heading[name] == kept_out else
            [f"{name}: {foreign}: {KEPT_OUT}, mcp__other__x"])
        assert found(config, name, tools=shown + [KEPT_OUT + "_2"]) == [f"{name}: {foreign}: {KEPT_OUT}_2"]


def test_servers(config):
    for name in ALL:
        own = block(name)["servers"]
        assert found(config, name, servers=own + ["other"]) == [f"{name}: lists servers other than its own: other"]
        if own:
            assert found(config, name, servers=[]) == [f"{name}: does not list its own server: {own[0]}"]
    assert found(config, "whole", servers=["plugin:excerpt:excerpt"]) == [
        "whole: does not list its own server: docstore",
        "whole: lists servers other than its own: plugin:excerpt:excerpt"]


def test_plugins(config):
    for name in ALL:
        plugins = block(name)["plugins"]
        assert found(config, name, plugins=plugins + ["mine", "[withheld]"]) == \
            [f"{name}: lists plugins that are neither its own nor built in: [withheld], mine"]
        assert found(config, name, plugins=plugins + ["cc-plugin-new-one"]) == []
        if name in ("plugin", "plugin-only"):
            assert found(config, name, plugins=without(plugins, "excerpt")) == \
                [f"{name}: does not list its own plugin: excerpt"]
        else:  # the plugin under test has no business in an arm that does not load it
            assert found(config, name, plugins=plugins + ["excerpt"]) == \
                [f"{name}: lists plugins that are neither its own nor built in: excerpt"]


def test_a_withheld_name_never_comes_without_a_problem(config):
    for name in ALL:
        for key in lists.NAMES:
            assert found(config, name, **{key: block(name)[key] + ["[withheld]"]}) != []


def init_record(name, **change):
    """The parser's record of an init line that shows the lists of an arm."""
    shown = block(name)
    init = {"tools": list(reversed(shown["tools"])), "plugins": shown["plugins"], "skills": shown["skills"],
            "mcp_servers": [{"name": s, "status": "connected"} for s in shown["servers"]], "mcp_server_errors": [],
            "slash_commands": shown["slash_commands"], "agents": shown["agents"], "version": "2.1.326",
            "names_sha256": shown["names_sha256"]}
    init.update(change)
    return init


def test_the_block_of_an_init_line():
    for name in ALL:
        assert lists.block(init_record(name)) == block(name)
    twice = init_record("whole", tools=["b", "a", "b"], skills=None, agents=None)
    assert lists.block(twice)["tools"] == ["a", "b"] and lists.block(twice)["skills"] is None


def test_the_server_must_be_connected():
    for name in ("whole", "plugin"):
        server = arms.get(name).server
        assert lists.server_problems(name, init_record(name)) == []
        for status in ("failed", "pending", None):
            init = init_record(name, mcp_servers=[{"name": server, "status": status}])
            assert lists.server_problems(name, init) == [f"{name}: its server {server} is not connected: {status}"]
        init = init_record(name, mcp_server_errors=[{"name": server, "type": "reserved_name"},
                                                    {"name": "other", "type": "x"}])
        assert lists.server_problems(name, init) == [f"{name}: the agent refused its server {server}: reserved_name"]
    foreign = init_record("builtin", mcp_servers=[{"name": "other", "status": "failed"}])
    assert lists.server_problems("builtin", foreign) == []  # `problems` names it


def test_the_hash_of_the_names():
    whole = block("whole")
    assert lists.names_sha256(whole) == hashlib.sha256(json.dumps(
        {k: whole[k] for k in ("plugins", "servers", "tools")}, separators=(",", ":")).encode()).hexdigest()
    changed = dict(whole, skills=9, names_sha256="0" * 64)
    assert lists.names_sha256(changed) == lists.names_sha256(whole) != lists.names_sha256(block("plugin"))


# ---------------------------------------------------------------- the file

def test_a_lists_file_comes_back_as_it_was_written(tmp_path):
    path = lists_file(tmp_path)
    data, sha = lists.load(path)
    assert data == lists_data() and sha == hashlib.sha256(path.read_bytes()).hexdigest()
    assert path.read_bytes().endswith(b"}\n") and lists.dumps(data) == path.read_text(encoding="ascii")


def bad_files():
    """(content, words of the error)."""
    good = lists_data()
    yield [], "an object with the keys"
    yield {k: v for k, v in good.items() if k != "problems"}, "an object with the keys"
    yield dict(good, more=1), "an object with the keys"
    yield dict(good, protocol="cc-1"), "its protocol must be cc-2"
    for change in ({"agent": "codex"}, {"version": 2}, {"version": ""}, {"model": None}):
        yield dict(good, **change), "agent must be one of"
    for value in ("none", [1], None):
        yield dict(good, problems=value), "problems must be a list of texts"
    yield dict(good, arms=[]), "arms must be an object"
    yield dict(good, arms={"other": block("whole")}), "arms may hold only"
    whole = block("whole")
    for change in ({"tools": "x"}, {"tools": ["b", "a"]}, {"tools": ["a", "a"]}, {"servers": [1]}, {"plugins": None},
                   {"skills": -1}, {"agents": True}, {"slash_commands": "3"}, {"more": 1}, {"names_sha256": None},
                   {"names_sha256": "0" * 63}, {"names_sha256": "A" * 64}):
        yield dict(good, arms={"whole": dict(whole, **change)}), "the arm whole must have the keys"
    yield dict(good, arms={"whole": {k: v for k, v in whole.items() if k != "skills"}}), "the arm whole must have the"
    yield dict(good, arms={"whole": []}), "the arm whole must have the keys"


@pytest.mark.parametrize("data, words", list(bad_files()))
def test_a_file_of_another_shape_is_refused(tmp_path, data, words):
    path = tmp_path / "lists.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ListsError, match=re.escape(words)):
        lists.load(path)


def test_a_file_that_cannot_be_read(tmp_path):
    with pytest.raises(ListsError, match="cannot read the lists"):
        lists.load(tmp_path / "none.json")
    for text in ("{", '{"protocol": "cc-2", "protocol": "cc-2"}', "\ufeff{}"):
        (tmp_path / "bad.json").write_text(text, encoding="utf-8")
        with pytest.raises(ListsError, match="are not valid JSON"):
            lists.load(tmp_path / "bad.json")
    (tmp_path / "bad.json").write_bytes(b"\xff{}")
    with pytest.raises(ListsError, match="are not valid JSON"):
        lists.load(tmp_path / "bad.json")


def test_whether_lists_fit_a_run(config):
    lists.check(lists_data(), config, ALL, "stand-in")
    lists.check(lists_data(["whole", "nodes"]), config, ["whole"], "stand-in")
    for data, names, agent, words in (
            (lists_data(), ALL, "claude", "made with the agent stand-in, this run uses claude"),
            (lists_data(model="claude-opus-5-5"), ALL, "stand-in", "with the model claude-opus-5-5, this run uses"),
            (lists_data(["whole", "plugin"]), ["whole", "nodes", "builtin"], "stand-in", "the arms nodes, builtin"),
            (lists_data(problems=["whole: something"]), ALL, "stand-in", "have problems: whole: something")):
        with pytest.raises(ListsError, match=re.escape(words)):
            lists.check(data, config, names, agent)
    edited = lists_data()  # a problem that was taken out of the file by hand is found again, in any arm
    edited["arms"]["nodes"] = block("nodes", servers=["docstore", "other"])
    with pytest.raises(ListsError, match="have problems: nodes: lists servers other than its own: other"):
        lists.check(edited, config, ["whole"], "stand-in")


def test_the_version_of_the_lists():
    assert lists.version_problem(lists_data(), "2.1.326") is None
    assert "made with version 2.1.326 of the agent, this run uses 2.1.327" in \
        lists.version_problem(lists_data(), "2.1.327")


# ---------------------------------------------------------------- expectations that an init line meets by itself

def test_an_init_line_meets_its_own_names():
    line = init_obj(tools=["Task", "mcp__x__" + "y" * 30, "mcp__docstore__read_file"], plugins=[{"name": "mine"}, "o"],
                    mcp_servers=[{"name": "one", "status": "failed"}, {"name": "two", "status": "connected"}])
    parser = stream.Parser(MODEL, expected=stream.shown(line))
    assert parser.feed(json.dumps(line)) is None
    assert parser.init["tools"] == ["Task", "[withheld]", "mcp__docstore__read_file"]
    assert "server_not_connected" not in parser.flags
    for change, reason in (({"apiKeySource": "env"}, "api_key"), ({"model": "claude-opus-5-5"}, "wrong_model"),
                           ({"tools": "x"}, "shape"), ({"tools": [1]}, "shape"), ({"plugins": None}, "shape"),
                           ({"mcp_servers": [1]}, "shape"), ({"mcp_servers": None}, "shape")):
        bad = dict(line, **change)
        assert stream.Parser(MODEL, expected=stream.shown(bad)).feed(json.dumps(bad)).reason == reason


# ---------------------------------------------------------------- made from the agent

def make(tmp_path, scenario=None, names=ALL, timing=QUICK, log=quiet, **config):
    return installed.make_lists(config_2(tmp_path, scenario, **config), names, log, _timing=timing)


STARTED = ("one session per arm is started and ended at its first line; a first model request may already be out, and "
           "nothing of it is read or counted")


def test_the_lists_of_the_stand_in(tmp_path, monkeypatch):
    own = tmp_path / "temporary"  # a directory of this test alone, since another run may use the common one
    own.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(own))
    said = []
    assert make(tmp_path, log=said.append) == lists_data()
    assert said == [STARTED, "whole: tools 2, plugins 5, servers 1, problems 0",
                    "nodes: tools 2, plugins 5, servers 1, problems 0",
                    "builtin: tools 22, plugins 6, servers 0, problems 0",
                    "plugin: tools 26, plugins 7, servers 1, problems 0",
                    "plugin-only: tools 4, plugins 7, servers 1, problems 0"]
    assert tree(tmp_path / "files") == tree(tmp_path / "cwd") == set()
    assert os.listdir(own) == []
    for name in FILE_ARMS:  # started as in a run: the arm's command line and environment, beside the document
        seen, cfg = given(tmp_path, name, SMOKE), config_2(tmp_path)
        prompt = seen["argv"][4]
        assert seen["argv"] == arms.argv(cfg, name, prompt)[2:] and seen["cwd"] == str(tmp_path / "files")
        assert prompt.splitlines()[1] == f"File: {SMOKE}" and list(seen["files"]) == [SMOKE]
        assert ("ENABLE_TOOL_SEARCH" in seen["env"]) is (name == "plugin-only")
        assert gone(seen["pid"]) and all(gone(pid) for pid in seen["server_pids"])


def test_nothing_after_the_init_line_is_read(tmp_path):
    """The agent goes on and would report a limit in the next line, but it is ended at its init line."""
    for change in ({"overage": True}, {"limit": True}, {"garbage_line": True}, {"error_result": True}):
        assert make(tmp_path, change, ["builtin", "nodes"]) == lists_data(["builtin", "nodes"])


def test_the_order_and_the_choice_of_arms(tmp_path):
    data = make(tmp_path, names=["plugin", "whole", "plugin"])
    assert list(data["arms"]) == ["whole", "plugin"]


@pytest.mark.parametrize("scenario, arm, problems", [
    ({"extra_tools": ["mcp__other__x", "NewTool"]}, "builtin",
     ["builtin: lists tools that are neither its own nor built in: mcp__other__x"]),
    ({"extra_tools": ["mcp__" + "q" * 24]}, "plugin-only",
     ["plugin-only: lists tools that are neither its own nor built in: [withheld]"]),
    ({"extra_tools": [KEPT_OUT]}, "plugin-only",  # whose command line does not keep it out
     [f"plugin-only: lists tools that are neither its own nor built in: {KEPT_OUT}"]),
    ({"extra_tools": ["Bash"]}, "plugin-only",
     ["plugin-only: lists built-in tools although they are switched off: Bash"]),
    ({"extra_tools": ["Bash"]}, "whole", ["whole: lists built-in tools although they are switched off: Bash"]),
    ({"extra_servers": ["other"]}, "plugin", ["plugin: lists servers other than its own: other"]),
    ({"missing_tools": [P + "excerpt_read", "Read"]}, "plugin",
     [f"plugin: does not list its own tools: Read, {P}excerpt_read"]),
    ({"plugins": [{"name": "mine"}]}, "nodes", ["nodes: lists plugins that are neither its own nor built in: mine"]),
    ({"plugins": [{"name": "excerpt"}]}, "builtin",
     ["builtin: lists plugins that are neither its own nor built in: excerpt"]),
    ({"server_failed": True}, "plugin", ["plugin: its server plugin:excerpt:excerpt is not connected: failed"]),
    ({"server_failed": True}, "nodes", ["nodes: its server docstore is not connected: failed"]),
    ({"server_error": "bad_config"}, "whole", [
        "whole: does not list its own tools: mcp__docstore__read_file, mcp__docstore__read_more",
        "whole: does not list its own server: docstore", "whole: the agent refused its server docstore: bad_config"]),
    ({"init_version": "2.1.327"}, "builtin",
     ["builtin: the init line gives the version 2.1.327, the preflight 2.1.326"]),
    ({"init_version": None}, "builtin", ["builtin: the init line gives the version none, the preflight 2.1.326"]),
])
def test_an_arm_that_does_not_show_what_it_must(tmp_path, scenario, arm, problems):
    data = make(tmp_path, scenario, [arm])
    assert data["problems"] == problems and list(data["arms"]) == [arm]
    with pytest.raises(ListsError):
        lists.check(data, config_2(tmp_path, scenario), [arm], "stand-in")


def test_a_session_without_an_init_line(tmp_path):
    quick = runner.Timing(timeout_s=1.0, grace_s=0.5)
    data = make(tmp_path, {"sessions": {"builtin": {"lines": []}}}, ["builtin", "plugin"])
    assert data["problems"] == ["builtin: the agent ended without an init line"] and list(data["arms"]) == ["plugin"]
    slow = {"lines": [{"type": "system", "subtype": "status"}], "linger": 60}
    assert make(tmp_path, slow, ["plugin-only"], quick)["problems"] == ["plugin-only: no init line within 1 s"]
    assert gone(given(tmp_path, "plugin-only", SMOKE)["pid"])


@pytest.mark.parametrize("scenario, words", [
    ({"api_key_source": "ANTHROPIC_API_KEY"}, "builtin: api_key: apiKeySource is"),
    ({"api_key_source": None}, "builtin: api_key: apiKeySource is missing"),
    ({"model_override": "claude-opus-5-5"}, "builtin: wrong_model: the session runs model 'claude-opus-5-5'"),
    ({"lines": [assistant_obj([{"type": "text", "text": "hi"}])]}, "builtin: no_init: a assistant line came before"),
    ({"lines": [{"type": "system", "subtype": "init", "apiKeySource": "none", "tools": "all"}]}, "builtin: shape:"),
    ({"auth": {"loggedIn": True, "authMethod": "api_key"}}, "login method is 'api_key', not a subscription"),
])
def test_the_stops_of_a_run_are_stops_here_too(tmp_path, scenario, words):
    with pytest.raises(GuardError, match=re.escape(words)):
        make(tmp_path, scenario, ["builtin"])
    assert tree(tmp_path / "files") == set()


def test_the_checks_before_the_first_session(tmp_path):
    with pytest.raises(spec.ConfigError, match="the arm builtin needs files_cwd"):
        make(tmp_path, names=["builtin"], files_cwd=None)
    with pytest.raises(spec.ConfigError, match="the arm plugin-only needs plugin_dir"):
        make(tmp_path, names=["plugin-only"], plugin_dir=None)
    with pytest.raises(arms.PluginError, match="has the digest"):
        make(tmp_path, names=["plugin"], plugin_sha256="0" * 64)
    assert tree(tmp_path / "observed") == set() and not (tmp_path / "files").exists()
    (tmp_path / "files").mkdir()
    (tmp_path / "files" / "mine.txt").write_text("x")
    with pytest.raises(GuardError, match="is not empty"):
        make(tmp_path, names=["builtin"])
    assert make(tmp_path, names=["whole"]) == lists_data(["whole"])  # an arm of the study does not need it


def test_a_leftover_document_is_removed(tmp_path):
    (tmp_path / "files" / "smoke").mkdir(parents=True)
    (tmp_path / "files" / SMOKE).write_text(cli.smoke_split().docs["harbour-library"].markdown, encoding="utf-8")
    said = []
    assert make(tmp_path, names=["builtin"], log=said.append)["problems"] == []
    assert said[0] == f"removed {SMOKE}, which an earlier run left in files_cwd"


def test_a_session_that_changes_the_folder_before_its_init_line(tmp_path, monkeypatch):
    real = runner.run_agent

    def writes(argv, env, cwd, *rest):
        Path(cwd, "notes.txt").write_text("x")
        return real(argv, env, cwd, *rest)

    monkeypatch.setattr(runner, "run_agent", writes)
    with pytest.raises(GuardError, match="builtin: the session changed files_cwd: the folder holds more than the doc"):
        make(tmp_path, names=["builtin"])


def test_the_names_are_shown_on_request_only(tmp_path):
    said = []
    data = installed.make_lists(config_2(tmp_path), ["builtin", "plugin", "plugin-only"], said.append, True, QUICK)
    assert data == lists_data(["builtin", "plugin", "plugin-only"])
    for name in FILE_ARMS:
        for kind, names in shown_names(name).items():
            line = f"{name}: {kind}: "
            assert line + (", ".join(sorted(names)) or "none listed") in said
    assert not any("excerpt:excerpt" in line for line in said if line.startswith("builtin"))
    assert "general-purpose" not in lists.dumps(data)
    said = []
    lines = [init_obj(tools=["Read", "Bash"], agents=None,
                      skills=["planted.person@corp-example.com", "x\n\x1b[2J", "fine"],
                      slash_commands=[{"name": "b"}, 7])]
    data = installed.make_lists(config_2(tmp_path, {"sessions": {"builtin": {"lines": lines}}}), ["builtin"],
                                said.append, True, QUICK)
    assert [line for line in said if line.startswith("builtin: ")][1:] == [
        "builtin: skills: fine, [withheld], [withheld]", "builtin: agents: none listed",
        "builtin: slash_commands: 7, b"]
    assert data["arms"]["builtin"]["agents"] is None


def test_other_names_than_the_lists_have_are_a_flag_and_no_stop(tmp_path):
    changed = lists_data()
    changed["arms"]["plugin"]["names_sha256"] = names_hash("builtin")
    code, run_dir = run_2(tmp_path, {"steps": []}, lists=lists_file(tmp_path, changed))
    assert code == 0
    for r in (json.loads(line) for line in (run_dir / "journal.jsonl").read_text().splitlines()):
        if r["type"] == "session":
            assert ("names_changed" in r["flags"]) is (r["key"]["arm"] == "plugin")
            assert r["init"]["names_sha256"] == names_hash(r["key"]["arm"])


# ---------------------------------------------------------------- the command

@pytest.fixture
def files(tmp_path):
    (tmp_path / "config.json").write_text(config_2(tmp_path).to_json(), encoding="utf-8")
    return tmp_path


def call(capsys, *argv):
    code = cli.main([str(a) for a in argv])
    out, err = capsys.readouterr()
    return code, out, err


def test_the_command(files, capsys):
    out = files / "new" / "lists.json"
    argv = ["lists", "--config", files / "config.json", "--arms", "plugin", "builtin", "--arms", "whole", "--out", out]
    code, printed, err = call(capsys, *argv, "--show-names")
    assert "\nplugin: skills: " in printed and "excerpt:excerpt" in printed
    assert (code, err) == (0, "") and lists.load(out)[0] == lists_data(["whole", "builtin", "plugin"])
    assert printed.splitlines()[-1] == (f"{out}: 3 arms, agent stand-in 2.1.326, model {MODEL}, problems 0; sha256 "
                                        f"{hashlib.sha256(out.read_bytes()).hexdigest()}")
    before = tree(files / "observed")
    code, printed, err = call(capsys, *argv)
    assert (code, printed) == (2, "") and f"{out} exists; a file is never overwritten" in err
    assert tree(files / "observed") == before  # refused before any session


def test_the_command_with_a_problem(tmp_path, capsys):
    config = config_2(tmp_path, {"extra_tools": ["mcp__other__x"]})
    (tmp_path / "config.json").write_text(config.to_json(), encoding="utf-8")
    out = tmp_path / "lists.json"
    code, printed, err = call(capsys, "lists", "--config", tmp_path / "config.json", "--arms", "builtin", "nodes",
                              "--out", out)
    problems = [f"{n}: lists tools that are neither its own nor built in: mcp__other__x" for n in ("nodes", "builtin")]
    assert code == 3 and err == "".join(f"problem: {p}\n" for p in problems)
    assert lists.load(out)[0]["problems"] == problems and "2 arms" in printed and "problems 2" in printed


def with_the_tool(tmp_path, **more):
    """A configuration of all arms whose agent has the tool of KEPT_OUT where it runs as it comes."""
    config = config_2(tmp_path, {"sessions": {n: dict(more, extra_tools=[KEPT_OUT]) for n in ("builtin", "plugin")}})
    (tmp_path / "config.json").write_text(config.to_json(), encoding="utf-8")
    return config


def test_the_command_when_the_agent_leaves_the_tool_out(tmp_path, capsys):
    """The lists are those of an agent without the tool, and a run may use them."""
    config, out = with_the_tool(tmp_path), tmp_path / "made.json"
    code, printed, err = call(capsys, "lists", "--config", tmp_path / "config.json", "--arms", *ALL, "--out", out)
    assert (code, err) == (0, "") and "problems 0; sha256" in printed and lists.load(out)[0] == lists_data()
    assert run_2(tmp_path, names=["builtin", "plugin"], config=config, lists=out)[0] == 0


def test_the_command_when_the_agent_lists_the_tool_all_the_same(tmp_path, capsys):
    config, out = with_the_tool(tmp_path, ignore_disallowed=True), tmp_path / "made.json"
    code, printed, err = call(capsys, "lists", "--config", tmp_path / "config.json", "--arms", *ALL, "--out", out)
    problems = [f"{n}: lists tools that its command line keeps out: {KEPT_OUT}" for n in ("builtin", "plugin")]
    assert code == 3 and err == "".join(f"problem: {p}\n" for p in problems)
    data = lists.load(out)[0]
    assert data["problems"] == problems and "problems 2; sha256" in printed
    assert [n for n in ALL if KEPT_OUT in data["arms"][n]["tools"]] == ["builtin", "plugin"]
    for refused in (data, dict(data, problems=[])):  # also when the problems are taken out of the file by hand
        with pytest.raises(ListsError, match=f"the lists have problems: {'; '.join(problems)}"):
            lists.check(refused, config, ["whole"], "stand-in")


def test_the_command_writes_nothing_after_a_stop(tmp_path, capsys):
    config = config_2(tmp_path, {"api_key_source": "env"})
    (tmp_path / "config.json").write_text(config.to_json(), encoding="utf-8")
    code, printed, err = call(capsys, "lists", "--config", tmp_path / "config.json", "--arms", "builtin", "--out",
                              tmp_path / "lists.json")
    assert (code, printed) == (3, STARTED + "\n")
    assert err.startswith("excerptbench cc lists: builtin: api_key: apiKeySource is")
    assert not (tmp_path / "lists.json").exists()


@pytest.mark.parametrize("arguments, words", [
    (["--arms", "builtin"], "the following arguments are required: --config, --out"),
    (["--config", "c", "--out", "o"], "the following arguments are required: --arms"),
    (["--config", "c", "--out", "o", "--arms", "other"], "invalid choice: 'other'"),
    (["--config", "c", "--out", "o", "--arms"], "expected at least one argument")])
def test_the_usage_of_the_command(capsys, arguments, words):
    code, out, err = call(capsys, "lists", *arguments)
    assert (code, out) == (2, "") and err.count("\n") == 1 and words in err


@pytest.mark.parametrize("signum, code, reason", [(signal.SIGINT, 130, "interrupted"), (signal.SIGTERM, 143,
                                                                                        "signal:TERM")])
def test_a_signal_ends_the_session_and_nothing_is_written(tmp_path, signum, code, reason):
    """The command in a process of its own; its agent never gives an init line."""
    config = config_2(tmp_path, {"lines": [], "linger": 60})
    (tmp_path / "config.json").write_text(config.to_json(), encoding="utf-8")
    script = f"import sys; sys.path[:0] = {[str(BENCH), str(BENCH.parent / 'src')]}; " \
             "from excerptbench.cc import cli; sys.exit(cli.main(sys.argv[1:]))"
    proc = subprocess.Popen([sys.executable, "-I", "-c", script, "lists", "--config", str(tmp_path / "config.json"),
                             "--arms", "builtin", "--out", str(tmp_path / "lists.json")], stderr=subprocess.PIPE,
                            stdout=subprocess.PIPE, text=True, start_new_session=True)
    record = tmp_path / "observed" / f"builtin-{SMOKE.replace('/', '_')}-1.json"
    deadline = time.monotonic() + 30
    while not record.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    pid = json.loads(record.read_text(encoding="utf-8"))["pid"]
    proc.send_signal(signum)
    out, err = proc.communicate(timeout=30)
    assert (proc.returncode, out) == (code, STARTED + "\n")
    assert err == f"excerptbench cc lists: stopped: {reason}; nothing was written\n"
    assert gone(pid) and tree(tmp_path / "files") == set() and not (tmp_path / "lists.json").exists()
