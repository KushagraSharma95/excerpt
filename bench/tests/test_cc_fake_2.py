"""The stand-in's sessions whose document is a real file: the arms builtin, plugin and plugin-only of protocol cc-2
(excerptbench/cc/fake_claude.py)."""
from __future__ import annotations

import hashlib
import json
import subprocess

import pytest

from test_cc_support import MODEL, fake_cmd, make_config
from test_cc_support_2 import FILE_ARMS, FIND, P, SEARCH, SKILL, block, config_2, given

from excerptbench import tokens
from excerptbench.cc import arms, command, fake_claude, spec

PATH = "library/lib.md"
LINES = ["# The library", "", "## Hours", "", "The desk opens at nine in the morning every day.", "", "## Maps", "",
         "The maps are kept on the second floor of the house."]
TEXT = "\n".join(LINES) + "\n"
PROMPT = f"[request abc]\nFile: {PATH}\nQuestion: Where are the maps kept?"
ANSWER = {"answer": "Final answer: second floor"}


def start(tmp_path, arm, scenario=None, argv=None, **config):
    """Run one session as the runner would; the finished process."""
    cfg = config_2(tmp_path, scenario, **config)
    (tmp_path / "files" / "library").mkdir(parents=True, exist_ok=True)
    (tmp_path / "files" / PATH).write_text(TEXT, encoding="utf-8")
    argv = arms.argv(cfg, arm, PROMPT) if argv is None else argv(arms.argv(cfg, arm, PROMPT))
    return subprocess.run(argv, cwd=tmp_path / "files", env=arms.clean_env(cfg, arm, "/root", "me", "/tmp"),
                          stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", timeout=60)


def lines(tmp_path, arm, *steps, **scenario):
    """The stream's lines of a session that plays these steps and then answers."""
    done = start(tmp_path, arm, dict(scenario, **({"steps": list(steps) + [ANSWER]} if steps else {})))
    assert done.returncode == 0, done.stderr
    return [json.loads(x) for x in done.stdout.splitlines()]


def results(found):
    """(content, is_error) of every tool result of a stream."""
    return [(b["content"], b["is_error"]) for x in found if x["type"] == "user" for b in x["message"]["content"]
            if b["type"] == "tool_result"]


def one(tmp_path, arm, *steps, **scenario):
    """The last tool result of a session."""
    return results(lines(tmp_path, arm, *steps, **scenario))[-1]


# ---------------------------------------------------------------- the command lines and the init line

@pytest.mark.parametrize("arm", FILE_ARMS)
def test_a_session_of_each_arm(tmp_path, arm):
    found = lines(tmp_path, arm)
    init, result = found[0], found[-1]
    want = block(arm)
    assert sorted(init["tools"]) == want["tools"] and init["model"] == MODEL
    assert sorted(p["name"] for p in init["plugins"]) == want["plugins"]
    assert init["mcp_servers"] == [{"name": s, "status": "connected", "source": "plugin"} for s in want["servers"]]
    assert [len(init[k]) for k in ("skills", "slash_commands", "agents")] == \
        [want[k] for k in ("skills", "slash_commands", "agents")]
    assert ("excerpt:excerpt" in init["skills"]) is (arm == "plugin")
    assert (init["permissionMode"], init["apiKeySource"], init["claude_code_version"]) == ("dontAsk", "none", "2.1.326")
    assert init["plugin_errors"] == init["mcp_server_errors"] == []
    assert result["subtype"] == "success" and result["permission_denials"] == []
    assert [e for _, e in results(found)] == [False] * (2 if arm == "plugin" else 1)
    record = given(tmp_path, arm, PATH)
    assert record["cwd"] == str(tmp_path / "files") and record["stdin"] == "empty"
    assert record["files"] == {PATH: hashlib.sha256(TEXT.encode("utf-8")).hexdigest()}
    assert record["argv"][-2:] == ["--setting-sources", ""] and len(record["server_pids"]) == (arm != "builtin")


def test_the_names_that_the_stand_in_writes_out_itself():
    """It imports nothing of the runner, so its own copies of the names must be the runner's."""
    assert fake_claude.FILE_SHAPES.keys() == fake_claude.FILE_STEPS.keys() == set(spec.FILE_ARMS)
    assert tuple(P + t for t in fake_claude.PLUGIN_TOOLS) == spec.PLUGIN_TOOL_NAMES
    assert fake_claude.PLUGIN_PREFIX == P and fake_claude.CALLED == spec.CALL_ALIASES
    assert len(set(fake_claude.AGENT_TOOLS)) == 22 and "Agent" not in fake_claude.AGENT_TOOLS


@pytest.mark.parametrize("arm", FILE_ARMS)
def test_every_other_command_line_is_refused(tmp_path, arm):
    cfg = config_2(tmp_path)
    good = arms.argv(cfg, arm, PROMPT)
    at = len(cfg.claude_cmd) + 2
    changed = [good[:i] + good[i + 1:] for i in range(at, len(good))]  # one argument less
    changed += [good[:i] + ["--bare"] + good[i:] for i in (at, len(good))]  # one more
    changed += [[("default" if a == "dontAsk" else a) for a in good], good[:at - 1] + ["-x"] + good[at:]]
    if arm != "plugin-only":
        changed.append(good + ["--disable-slash-commands"])
        changed.append([a for a in good if a not in ("--disallowedTools", *spec.KEPT_OUT_TOOLS)])
    for argv in changed:
        done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        assert done.returncode == 1 and done.stdout == "" and done.stderr.lower().startswith("error: "), argv
    odd = [("many" if a == "16" else a) for a in good]
    done = subprocess.run(odd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    assert done.returncode == 1 and "need numbers" in done.stderr


@pytest.mark.parametrize("arm", FILE_ARMS)
def test_the_one_place_of_the_option_that_keeps_tools_out(tmp_path, arm):
    """Before `--permission-mode` in builtin and plugin; plugin-only has no place for it."""
    line = arms.argv(config_2(tmp_path), arm, PROMPT)
    line, option = line[line.index("-p"):], ["--disallowedTools", "Bash,mcp__other__x"]
    if arm != "plugin-only":
        at = line.index("--disallowedTools")
        del line[at:at + 2]
        assert fake_claude.file_shape(line) is None  # not without it
    taken = [i for i in range(len(line) + 1) if fake_claude.file_shape(line[:i] + option + line[i:]) is not None]
    assert [line[i] for i in taken] == ([] if arm == "plugin-only" else ["--permission-mode"])


@pytest.mark.parametrize("arm", ["builtin", "plugin"])
def test_the_tools_that_the_command_line_keeps_out(tmp_path, arm):
    """The agent's own and those that the scenario adds: they are not listed and cannot be called, unless the
    scenario makes the stand-in ignore the option."""
    names = ["Bash", "WebFetch", "mcp__other__x"]

    def keep_out(argv):
        at = argv.index("--disallowedTools")
        return argv[:at + 1] + [",".join(names)] + argv[at + 2:]

    has = block(arm)["tools"] + ["mcp__other__x", "mcp__other__y"]
    for ignored in (False, True):
        scenario = {"extra_tools": has[-2:], "ignore_disallowed": ignored,
                    "steps": [{"use": "Bash", "input": {"command": "ls"}}, ANSWER]}
        found = [json.loads(x) for x in start(tmp_path, arm, scenario, keep_out).stdout.splitlines()]
        assert sorted(found[0]["tools"]) == sorted(t for t in has if ignored or t not in names)
        (text, error), = results(found)
        assert (text, error) == ("library", False) if ignored else error and "No such tool available: Bash" in text


def test_what_a_scenario_can_change_in_the_init_line(tmp_path):
    more = {"extra_tools": ["mcp__other__x"], "extra_servers": ["other"], "missing_tools": [P + "excerpt_read"],
            "plugins": [{"name": "mine"}], "api_key_source": "env", "model_override": "claude-opus-5-5",
            "init_version": "9.0.0"}
    init = lines(tmp_path, "plugin", **more)[0]
    assert "mcp__other__x" in init["tools"] and P + "excerpt_read" not in init["tools"]
    assert {"name": "other", "status": "connected"} in init["mcp_servers"] and {"name": "mine"} in init["plugins"]
    assert (init["apiKeySource"], init["model"], init["claude_code_version"]) == ("env", "claude-opus-5-5", "9.0.0")


def test_a_plugin_server_that_does_not_start(tmp_path):
    init = lines(tmp_path, "plugin-only", server_failed=True)[0]
    assert init["mcp_servers"][0]["status"] == "failed" and sorted(init["tools"]) == block("plugin-only")["tools"]
    refused = lines(tmp_path, "plugin-only", server_error="reserved_name")[0]
    assert refused["mcp_servers"] == [] and refused["tools"] == []
    assert refused["mcp_server_errors"] == [{"name": "plugin:excerpt:excerpt", "type": "reserved_name"}]


def test_a_plugin_that_cannot_be_read(tmp_path):
    cfg = config_2(tmp_path)
    (tmp_path / "plugin" / ".mcp.json").write_text("{")
    done = start(tmp_path, "plugin", plugin_sha256=cfg.plugin_sha256)
    init = json.loads(done.stdout.splitlines()[0])
    assert init["plugin_errors"] and init["mcp_servers"] == [] and len(init["tools"]) == 22


# ---------------------------------------------------------------- the tools

def test_read(tmp_path):
    use = {"use": "Read", "input": {"file_path": "$CWD/$PATH"}}
    assert one(tmp_path, "builtin", use) == ("\n".join(f"{n}\t{x}" for n, x in enumerate(LINES, 1)), False)
    use = {"use": "Read", "input": {"file_path": "$PATH", "offset": 5, "limit": 2}}
    assert one(tmp_path, "builtin", use) == (f"5\t{LINES[4]}\n6\t", False)
    text, error = one(tmp_path, "builtin", {"use": "Read", "input": {"file_path": "none.md"}})
    assert error and text.startswith("<tool_use_error>FileNotFoundError")


@pytest.mark.parametrize("words, text", [
    ("cat $PATH", TEXT.rstrip("\n")), ("grep -n maps $PATH", f"9:{LINES[8]}"), ("grep nothing $PATH", ""),
    ("head -n 1 $PATH", LINES[0]), ("ls", "library")])
def test_bash_reads(tmp_path, words, text):
    assert one(tmp_path, "builtin", {"use": "Bash", "input": {"command": words}}) == (text, False)


def test_bash_that_fails(tmp_path):
    text, error = one(tmp_path, "builtin", {"use": "Bash", "input": {"command": "cat none.md"}})
    assert error and text.startswith("Exit code 1\n")


@pytest.mark.parametrize("name, asked", [
    ("Bash", {"command": "rm $PATH"}), ("Bash", {"command": "cat $PATH > copy"}), ("Bash", {"command": "cat a; rm b"}),
    ("Bash", {}), ("Write", {"file_path": "new.txt", "content": "x"}), ("WebFetch", {"url": "https://x.example"}),
    ("Workflow", {})])
def test_what_asks_for_permission_is_denied(tmp_path, name, asked):
    found = lines(tmp_path, "builtin", {"use": name, "input": asked})
    (text, error), = results(found)
    assert error and text.startswith(f"Permission to use {name} has been denied")
    denied, = found[-1]["permission_denials"]
    assert (denied["tool_name"], sorted(denied["tool_input"])) == (name, sorted(asked))
    assert sorted(p.name for p in (tmp_path / "files").iterdir()) == ["library"]
    assert (tmp_path / "files" / PATH).read_text(encoding="utf-8") == TEXT


def test_what_a_scenario_allows_really_happens(tmp_path):
    steps = [{"use": "Write", "input": {"file_path": "$CWD/deep/new.txt", "content": "x"}, "allowed": True},
             {"use": "Bash", "input": {"command": "rm $PATH"}, "allowed": True},
             {"use": "WebFetch", "allowed": True}]
    found = lines(tmp_path, "builtin", *steps)
    assert results(found) == [("Done.", False), ("", False), ("Done.", False)]
    assert (tmp_path / "files" / "deep" / "new.txt").read_text() == "x" and not (tmp_path / "files" / PATH).exists()
    assert found[-1]["permission_denials"] == []


def test_the_plugins_tools_wait_behind_tool_search(tmp_path):
    before, found, after = results(lines(tmp_path, "plugin", SEARCH, FIND, SEARCH))
    assert before == (f"InputValidationError: {SEARCH['use']} is deferred; ToolSearch loads it", True)
    assert found == ([{"type": "tool_reference", "tool_name": t} for t in spec.PLUGIN_TOOL_NAMES], False)
    assert after[1] is False and after[0] == [{"type": "text", "text": "\n\n".join(
        ["## Maps\n\n" + LINES[8], "## Hours\n\n" + LINES[4]])}]
    assert one(tmp_path, "plugin-only", SEARCH) == after  # no ToolSearch in this arm, so nothing waits
    select = {"use": "ToolSearch", "input": {"query": f"select:{P}excerpt_read,Other"}}
    index = {"use": P + "excerpt_index", "input": {"path": "$PATH"}}
    first, second = results(lines(tmp_path, "plugin", select, index))
    assert first == ([{"type": "tool_reference", "tool_name": P + "excerpt_read"}], False)
    assert second[1] is True
    assert one(tmp_path, "plugin", {"use": "ToolSearch", "input": {"query": "weather"}}) == \
        ("No matching deferred tools found", False)


def test_the_other_tools_of_the_plugin(tmp_path):
    index = {"use": P + "excerpt_index", "input": {"path": "$PATH"}}
    resolve = {"use": P + "excerpt_resolve", "input": {"path": "$PATH", "ids": ["1"]}}
    read = {"use": P + "excerpt_read", "input": {"path": "$PATH"}}
    bad = {"use": P + "excerpt_read", "input": {"path": "../x.md"}}
    texts = [(c[0]["text"], e) for c, e in results(lines(tmp_path, "plugin-only", index, resolve, read, bad))]
    assert texts == [("0|Hours\n1|Maps", False), ("## Maps\n\n" + LINES[8], False), ("[whole file]\n\n" + TEXT, False),
                     ("error: path is outside the server root", True)]


def test_the_skill(tmp_path):
    found = lines(tmp_path, "plugin", {"use": "Skill", "input": {"skill": "excerpt:excerpt"}})
    assert results(found) == [("Launching skill: excerpt:excerpt", False)]
    texts = [b["text"] for x in found if x["type"] == "user" for b in x["message"]["content"] if b["type"] == "text"]
    assert len(texts) == 1 and SKILL in texts[0]
    assert one(tmp_path, "plugin", {"use": "Skill", "input": {"skill": "other"}}) == \
        ("<tool_use_error>Unknown skill: other</tool_use_error>", True)


def test_a_tool_that_is_not_listed_does_not_exist(tmp_path):
    for arm, name in (("builtin", "Grep"), ("plugin-only", "Read"), ("builtin", "mcp__other__x"),
                      ("builtin", "mcp__docstore__read_file")):
        step = {"call": "read_file"} if name.endswith("read_file") else {"use": name}
        content, error = one(tmp_path, arm, step)
        text = content if isinstance(content, str) else content[0]["text"]
        assert error and ("No such tool available" in text or "no MCP server named docstore" in text)
    assert one(tmp_path, "builtin", {"use": "mcp__other__x", "result": "it works"}) == ("it works", False)


def test_the_other_ways_to_answer(tmp_path):
    found = lines(tmp_path, "builtin", {"use": "Read", "input": {"file_path": "$PATH"}, "pointer": True},
                  {"use": "Read", "input": {"file_path": "$PATH"}, "denied": True},
                  {"use": "Bash", "result": "Output too large", "error": True},
                  {"use": "Read", "input": {"file_path": "$PATH"}, "no_result": True})
    (pointer, a), (denied, b), (fixed, c) = results(found)
    assert (a, b, c) == (False, True, True) and fixed == "Output too large"
    assert pointer.startswith("<persisted-output>\nOutput too large (") and f"1\t{LINES[0]}" in pointer
    assert denied.startswith("Permission to use Read has been denied") and len(found[-1]["permission_denials"]) == 1
    assert found[-1]["num_turns"] == 5  # four calls of tools and the answer


@pytest.mark.parametrize("model", [MODEL, "claude-sonnet-5-5-20261101"])
def test_a_subagent_makes_its_own_call(tmp_path, model):
    found = lines(tmp_path, "builtin", {"use": "Agent", "input": {"prompt": "x"}, "side": model})
    assert results(found) == [("Done.", False)]
    side = [x for x in found if x.get("parent_tool_use_id")]
    assert [x["type"] for x in side] == ["stream_event", "assistant", "stream_event", "stream_event"]
    assert side[1]["message"]["model"] == model
    usage = found[-1]["modelUsage"]
    assert set(usage) == {MODEL, model}
    main = sum(x["event"]["usage"]["output_tokens"] for x in found if x["type"] == "stream_event"
               and x["parent_tool_use_id"] is None and x["event"]["type"] == "message_delta")
    assert usage[model]["outputTokens"] == 12 + (main if model == MODEL else 0)
    assert usage[model]["cacheCreationInputTokens"] >= 800


# ---------------------------------------------------------------- usage

@pytest.mark.parametrize("arm, prefix", [("builtin", 14000), ("plugin", 14000), ("plugin-only", 4000)])
def test_usage_follows_the_cache_rule(tmp_path, arm, prefix):
    found = lines(tmp_path, arm)
    calls = [x["message"]["usage"] for x in found if x["type"] == "assistant"]
    assert calls[0]["cache_read_input_tokens"] == prefix
    assert calls[0]["cache_creation_input_tokens"] == tokens.count(PROMPT)
    for before, after in zip(calls, calls[1:]):
        assert after["cache_read_input_tokens"] == \
            before["cache_read_input_tokens"] + before["cache_creation_input_tokens"]
        assert after["cache_creation_input_tokens"] > 0
    cold = lines(tmp_path, arm, warm=False, prefix_tokens=5000)
    first = next(x["message"]["usage"] for x in cold if x["type"] == "assistant")
    assert first["cache_read_input_tokens"] == 0
    assert first["cache_creation_input_tokens"] == 5000 + tokens.count(PROMPT)


# ---------------------------------------------------------------- the scenario

def test_which_scenario_a_session_plays(tmp_path):
    def answers(n):
        return {"steps": [{"answer": f"Final answer: {n}"}]}

    scenario = dict(answers("other"), sessions={
        f"builtin {PATH} 2": answers("second"), f"builtin {PATH}": answers("doc"), "plugin": answers("arm")})
    said = []
    for arm in ("builtin", "builtin", "builtin", "plugin", "plugin-only"):
        done = start(tmp_path, arm, scenario)
        said.append(json.loads(done.stdout.splitlines()[-1])["result"][len("Final answer: "):])
    assert said == ["doc", "second", "doc", "arm", "other"]
    assert [given(tmp_path, "builtin", PATH, k)["argv"][-1] for k in (1, 2, 3)] == ["", "", ""]


@pytest.mark.parametrize("bad", [
    {"steps": [{"use": 3}]}, {"steps": [{"use": "Read", "more": 1}]}, {"steps": [{"use": "Read", "input": "x"}]},
    {"steps": [{"use": "Read", "result": 1}]}, {"steps": [{"use": "Agent", "side": True}]}, {"observed": "relative"},
    {"observed": 1}, {"missing_tools": "Read"}, {"ignore_disallowed": "yes"},
    {"sessions": {"builtin": {"observed": "/x"}}}])
def test_a_scenario_that_makes_no_sense(tmp_path, bad):
    done = subprocess.run(list(fake_cmd(tmp_path, bad)) + ["--version"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and "bad scenario" in done.stderr


@pytest.mark.parametrize("bad", [{"steps": [{"use": "Read"}, ANSWER]}, {"missing_tools": ["x"]},
                                 {"ignore_disallowed": True}])
def test_the_new_keys_are_for_the_new_sessions(tmp_path, bad):
    cfg = make_config(tmp_path, bad)
    argv = command.argv(cfg, PROMPT, str(tmp_path / "mcp.json"))
    done = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and done.stdout == "" and "whose document is a real file" in done.stderr
