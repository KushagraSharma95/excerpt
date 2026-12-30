"""The five arms of protocol cc-2: constants, configuration, command lines, environments and the plugin's digest
(excerptbench.cc.spec and excerptbench.cc.arms)."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import sys

import pytest

from test_cc_support import MODEL

from excerptbench.cc import arms, command, guard, spec
from excerptbench.cc.arms import PluginError
from excerptbench.cc.command import CommandError
from excerptbench.cc.spec import INSTRUCTION_VARIANTS, INSTRUCTIONS, Config, ConfigError
from excerptbench.files import InputError

# Written out here on purpose, not imported from the modules under test.
AGENT = "/opt/agent/bin/claude"
STAND_IN = ("/usr/bin/python3", "-I", "/x/excerptbench/cc/fake_claude.py", "--fake-scenario", "/s.json")
PROMPT = "[request 0123456789ab]\nFile: qasper/x.md\nQuestion: Why?"
MCP = "/runs/r/sessions/0-whole-a1/mcp.json"
FILES_CWD, PLUGIN_DIR = "/work/files", "/work/excerpt-0.2.0"
STUDY_TOOLS = ("mcp__docstore__read_file", "mcp__docstore__read_more")
PLUGIN_TOOLS = ("mcp__plugin_excerpt_excerpt__excerpt_search", "mcp__plugin_excerpt_excerpt__excerpt_index",
                "mcp__plugin_excerpt_excerpt__excerpt_resolve", "mcp__plugin_excerpt_excerpt__excerpt_read")
KEPT_OUT = "mcp__claude-code-remote__list_events"
ALL = ("whole", "nodes", "builtin", "plugin", "plugin-only")


def config(**kw) -> Config:
    """A configuration with everything a run of all five arms needs; its paths need not exist."""
    values = dict(claude_cmd=(AGENT,), model=MODEL, session_cwd="/work/sessions", files_cwd=FILES_CWD,
                  plugin_dir=PLUGIN_DIR)
    values.update(kw)
    return Config(**values)


def good(**kw) -> Config:
    """A configuration that `spec.validate` accepts: the agent's executable is a file that exists."""
    return config(**dict({"claude_cmd": (sys.executable,)}, **kw))


# ---------------------------------------------------------------- names

def test_names_of_protocol_cc_2():
    assert (spec.PROTOCOL, spec.PROTOCOL_2) == ("cc-1", "cc-2")
    assert spec.ARMS_2 == ALL and spec.ARMS == ALL[:2] and spec.FILE_ARMS == ALL[2:]
    assert spec.FAMILY == {"whole": "study", "nodes": "study", "builtin": "default", "plugin": "default",
                           "plugin-only": "plugin-only"}
    assert spec.KINDS_2 == ("rehearsal", "installed")
    assert spec.KEPT_OUT_TOOLS == (KEPT_OUT,)


def test_names_of_the_plugin():
    assert (spec.PLUGIN_NAME, spec.PLUGIN_VERSION) == ("excerpt", "0.2.0")
    assert (spec.PLUGIN_SERVER, spec.PLUGIN_SKILL) == ("plugin:excerpt:excerpt", "excerpt:excerpt")
    assert spec.PLUGIN_TOOL_PREFIX == "mcp__plugin_excerpt_excerpt__"
    assert spec.PLUGIN_TOOLS == ("excerpt_search", "excerpt_index", "excerpt_resolve", "excerpt_read")
    assert spec.PLUGIN_TOOL_NAMES == PLUGIN_TOOLS
    assert spec.PLUGIN_READ_TOOLS == ("excerpt_search", "excerpt_read", "excerpt_resolve")
    assert spec.PLUGIN_SHA256 == "5b50560f239e212d730c612713f8c8ab8831382a26a5249d9e1f6a4845500886"


def test_the_registry_says_what_sets_the_arms_apart():
    assert tuple(arms.REGISTRY) == ALL
    assert {name: (a.tools, a.server, a.plugins, a.family, a.real_file) for name, a in arms.REGISTRY.items()} == {
        "whole": (STUDY_TOOLS, "docstore", (), "study", False),
        "nodes": (STUDY_TOOLS, "docstore", (), "study", False),
        "builtin": (("Read", "Bash"), None, (), "default", True),
        "plugin": (("Read", "Bash") + PLUGIN_TOOLS, "plugin:excerpt:excerpt", ("excerpt",), "default", True),
        "plugin-only": (PLUGIN_TOOLS, "plugin:excerpt:excerpt", ("excerpt",), "plugin-only", True)}
    assert all(arms.get(name) is arms.REGISTRY[name] for name in ALL)


@pytest.mark.parametrize("name", ["", "Whole", "plugin_only", "plugin-only ", None, 1, ["whole"]])
def test_an_unknown_arm_is_refused(name):
    for call in (arms.get, lambda n: arms.argv(config(), n, PROMPT), lambda n: arms.check_argv(config(), n, []),
                 lambda n: arms.check_config(config(), [n]), lambda n: arms.cwd(config(), n),
                 lambda n: arms.max_turns(config(), n), lambda n: arms.clean_env(config(), n, "/h", "u", "/t"),
                 lambda n: arms.expected(n, {"tools": [], "servers": [], "plugins": []})):
        with pytest.raises(CommandError, match="unknown arm"):
            call(name)


# ---------------------------------------------------------------- configuration

# What two configurations gave before the fields of protocol cc-2 existed (computed at commit f0038da).
OLD_1 = Config(claude_cmd=(AGENT,), model="claude-haiku-5-5", session_cwd="/work/empty",
               python_cmd=("/usr/bin/python3",))
OLD_1_DICT = {
    "claude_cmd": ["/opt/agent/bin/claude"], "model": "claude-haiku-5-5", "session_cwd": "/work/empty",
    "python_cmd": ["/usr/bin/python3"], "cache_ttl": "5m", "max_turns": 8, "max_budget_usd": 0.25, "timeout_s": 300,
    "isolation": "sources",
    "tolerated_tools": ["EndConversation", "ListMcpResourcesTool", "ReadMcpResourceTool", "ReadMcpResourceDirTool",
                        "McpTaskCheck", "McpTaskResumePolling"],
    "max_file_tokens": 1000000, "sleep_s": 0.0, "retries": 1, "exit_grace_s": 10, "helper_models": [],
    "tolerated_plugins": ["cc-plugin-agents-md", "cc-plugin-telemetry", "cc-plugin-privacy",
                          "cc-plugin-plugin-authoring", "cc-plugin-easel"]}
OLD_1_HASH = "84196ef7f49a42f460d4211ea4868d969a8e516559ac64f3b0ac54aa4b4a7e0e"
OLD_2 = Config(claude_cmd=(AGENT,), model="claude-opus-5-5", session_cwd="/work/empty",
               python_cmd=("/usr/bin/python3",), cache_ttl="1h", max_turns=12, max_budget_usd=0.5, timeout_s=600,
               isolation="both", helper_models=("claude-haiku-5-5",), tolerated_tools=("EndConversation",),
               tolerated_plugins=(), max_file_tokens=5, sleep_s=1.5, retries=2, exit_grace_s=3.0)
OLD_2_HASH = "aa55efca74cfca8f85b0c811690ae5574d28bc618a7d1d2071eb61feeb057c65"
NEW = {"files_cwd": FILES_CWD, "plugin_dir": PLUGIN_DIR, "plugin_sha256": "0123456789abcdef" * 4,
       "max_turns_files": 20}


def test_the_new_fields_and_their_defaults():
    assert (OLD_1.files_cwd, OLD_1.plugin_dir, OLD_1.plugin_sha256, OLD_1.max_turns_files) == (None, None, None, 16)
    assert spec.CONFIG_2 == tuple(NEW)
    assert [f.name for f in dataclasses.fields(Config)][-4:] == list(NEW)


def test_a_configuration_without_them_reads_and_hashes_as_before():
    assert OLD_1.to_dict() == OLD_1_DICT and list(OLD_1.to_dict()) == list(OLD_1_DICT)
    assert OLD_1.to_json() == json.dumps(OLD_1_DICT, indent=1, sort_keys=True)
    assert spec.config_hash(OLD_1) == OLD_1_HASH
    assert spec.config_hash(OLD_2) == OLD_2_HASH
    given = dataclasses.replace(OLD_1, files_cwd=None, plugin_dir=None, plugin_sha256=None, max_turns_files=16)
    assert spec.config_hash(given) == OLD_1_HASH


def test_a_configuration_file_of_cc_1_still_loads():
    text = json.dumps(dict(OLD_1_DICT, claude_cmd=[sys.executable], python_cmd=[sys.executable]))
    cfg = Config.from_json(text)
    assert cfg == dataclasses.replace(OLD_1, claude_cmd=(sys.executable,), python_cmd=(sys.executable,))
    assert json.loads(cfg.to_json()) == json.loads(text)


@pytest.mark.parametrize("name", sorted(NEW))
def test_a_new_field_that_is_set_is_kept(name):
    cfg = dataclasses.replace(OLD_1, claude_cmd=(sys.executable,), python_cmd=(sys.executable,), **{name: NEW[name]})
    plain = dataclasses.replace(cfg, **{name: getattr(OLD_1, name)})
    assert set(cfg.to_dict()) - set(OLD_1_DICT) == {name} and cfg.to_dict()[name] == NEW[name]
    assert spec.config_hash(cfg) != spec.config_hash(plain)
    assert Config.from_json(cfg.to_json()) == cfg


def test_round_trip_of_all_of_them():
    cfg = good(**NEW)
    assert Config.from_json(cfg.to_json()) == cfg
    assert {k: v for k, v in json.loads(cfg.to_json()).items() if k in NEW} == NEW


@pytest.mark.parametrize("change, words", [
    ({"files_cwd": "files"}, "files_cwd must be an absolute path"),
    ({"files_cwd": ""}, "files_cwd must be an absolute path"),
    ({"files_cwd": 5}, "files_cwd must be an absolute path"),
    ({"files_cwd": "/work/files\0"}, "files_cwd must be an absolute path"),
    ({"plugin_dir": "excerpt"}, "plugin_dir must be an absolute path"),
    ({"plugin_dir": "~/excerpt"}, "plugin_dir must be an absolute path"),
    ({"plugin_dir": ["/work/excerpt"]}, "plugin_dir must be an absolute path"),
    ({"plugin_dir": "/work/excerpt\0"}, "plugin_dir must be an absolute path"),
    ({"plugin_sha256": ""}, "plugin_sha256 must be a SHA-256"),
    ({"plugin_sha256": "0" * 63}, "plugin_sha256 must be a SHA-256"),
    ({"plugin_sha256": "0" * 65}, "plugin_sha256 must be a SHA-256"),
    ({"plugin_sha256": "A" * 64}, "plugin_sha256 must be a SHA-256"),
    ({"plugin_sha256": "0" * 64 + "\n"}, "plugin_sha256 must be a SHA-256"),
    ({"plugin_sha256": "\u0660" * 64}, "plugin_sha256 must be a SHA-256"),  # a digit, but not of [0-9]
    ({"plugin_sha256": 0}, "plugin_sha256 must be a SHA-256"),
    ({"max_turns_files": 0}, "max_turns_files must be an integer from 1 to 50"),
    ({"max_turns_files": 51}, "max_turns_files must be an integer from 1 to 50"),
    ({"max_turns_files": True}, "max_turns_files must be an integer from 1 to 50"),
    ({"max_turns_files": 16.0}, "max_turns_files must be an integer from 1 to 50"),
    ({"max_turns_files": None}, "max_turns_files must be an integer from 1 to 50"),
])
def test_a_bad_value_of_a_new_field_is_refused(change, words):
    spec.validate(good())
    with pytest.raises(ConfigError, match=words):
        spec.validate(good(**change))


@pytest.mark.parametrize("files, sessions", [
    ("/work/a", "/work/a"), ("/work/a/", "/work/a"), ("//work/a", "/work/a"), ("/work/b/../a", "/work/a"),
    ("/work/a/files", "/work/a"), ("/work/a", "/work/a/sessions"), ("/", "/work/a"), ("/work/a", "/"),
])
def test_the_two_session_directories_are_apart(files, sessions):
    with pytest.raises(ConfigError, match="files_cwd must not be session_cwd, inside it or around it"):
        spec.validate(good(files_cwd=files, session_cwd=sessions))


@pytest.mark.parametrize("files, sessions", [
    ("/work/a", "/work/ab"), ("/work/ab", "/work/a"), ("/work/a/x", "/work/a.x"), ("/work/a/../b", "/work/a"),
])
def test_neighbours_with_like_names_are_apart(files, sessions):
    spec.validate(good(files_cwd=files, session_cwd=sessions))


def test_links_between_the_two_session_directories_are_resolved(tmp_path):
    (tmp_path / "sessions").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "sessions")
    for files in (tmp_path / "link", tmp_path / "link" / "files"):
        with pytest.raises(ConfigError, match="files_cwd must not be session_cwd"):
            spec.validate(good(files_cwd=str(files), session_cwd=str(tmp_path / "sessions")))


@pytest.mark.parametrize("names, missing, words", [
    (["whole", "nodes"], ("files_cwd", "plugin_dir"), None),
    (["builtin"], ("plugin_dir",), None),
    (ALL, (), None),
    (["whole", "builtin"], ("files_cwd",), "the arm builtin needs files_cwd in the configuration"),
    (["plugin"], ("files_cwd",), "the arm plugin needs files_cwd"),
    (["plugin-only"], ("files_cwd",), "the arm plugin-only needs files_cwd"),
    (["builtin", "plugin"], ("plugin_dir",), "the arm plugin needs plugin_dir in the configuration"),
    (["plugin-only"], ("plugin_dir",), "the arm plugin-only needs plugin_dir"),
])
def test_what_a_run_of_given_arms_needs(names, missing, words):
    cfg = config(**{name: None for name in missing})
    if words is None:
        arms.check_config(cfg, names)
        return
    with pytest.raises(ConfigError, match=words):
        arms.check_config(cfg, names)


@pytest.mark.parametrize("isolation", ["safe", "both"])
@pytest.mark.parametrize("name", ALL)
def test_a_run_of_cc_2_needs_the_isolation_sources(name, isolation):
    with pytest.raises(ConfigError, match="needs isolation 'sources', not '" + isolation):
        arms.check_config(config(isolation=isolation), [name])


def test_a_helper_model_needs_a_price():
    """In a configuration of cc-2; one of cc-1 is loaded as before."""
    agent = (sys.executable,)  # a file that is there; nothing is started
    priced = config(claude_cmd=agent, helper_models=("claude-opus-5-5", "claude-sonnet-5-5-20261101"))
    spec.validate(priced)
    arms.check_config(priced, ALL)
    for name in ("claude-other-1", "claude-", "claude-sonnet-5", "claude-sonnet-5-50"):
        words = re.escape(f"helper_models: '{name}' has no price profile")
        for change in ({}, {"files_cwd": None}, {"plugin_dir": None}):
            with pytest.raises(ConfigError, match=words):
                spec.validate(config(claude_cmd=agent, helper_models=("claude-opus-5-5", name), **change))
        plain = config(claude_cmd=agent, helper_models=(name,), files_cwd=None, plugin_dir=None)
        spec.validate(plain)
        with pytest.raises(ConfigError, match=words):  # a run of cc-2 checks it again, whatever the arms are
            arms.check_config(plain, ["whole"])


def test_directory_and_turn_limit_of_each_arm():
    cfg = config(max_turns=7, max_turns_files=15)
    assert {name: (arms.cwd(cfg, name), arms.max_turns(cfg, name)) for name in ALL} == {
        "whole": ("/work/sessions", 7), "nodes": ("/work/sessions", 7), "builtin": ("/work/files", 15),
        "plugin": ("/work/files", 15), "plugin-only": ("/work/files", 15)}
    with pytest.raises(ConfigError, match="the arm builtin needs files_cwd"):
        arms.cwd(config(files_cwd=None), "builtin")


# ---------------------------------------------------------------- command lines

FOUR = ",".join(PLUGIN_TOOLS)
START = [AGENT, "-p", PROMPT, "--model", MODEL, "--output-format", "stream-json", "--verbose",
         "--include-partial-messages"]
END = ["--permission-mode", "dontAsk", "--append-system-prompt", INSTRUCTIONS, "--max-turns", "16",
       "--max-budget-usd", "0.25", "--no-session-persistence"]
GOLDEN = {
    "builtin": START + ["--disallowedTools", KEPT_OUT] + END + ["--setting-sources", ""],
    "plugin": START + ["--plugin-dir", PLUGIN_DIR, "--allowedTools", FOUR, "--disallowedTools", KEPT_OUT] + END
    + ["--setting-sources", ""],
    "plugin-only": START + ["--tools", "", "--plugin-dir", PLUGIN_DIR, "--allowedTools", FOUR] + END
    + ["--disable-slash-commands", "--setting-sources", ""],
}


def refused(name, argv, cfg=None) -> str:
    """The message with which the check of an arm refuses a command line."""
    with pytest.raises(CommandError) as e:
        arms.check_argv(cfg or config(), name, argv)
    return str(e.value)


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_the_command_line_is_the_golden_list(name):
    assert arms.argv(config(), name, PROMPT) == GOLDEN[name]
    arms.check_argv(config(), name, list(GOLDEN[name]))


@pytest.mark.parametrize("change", [{}, {"max_turns": 3, "max_budget_usd": 0.00001}, {"cache_ttl": "1h"},
                                    {"model": "claude-opus-5-5"}, {"claude_cmd": STAND_IN}])
@pytest.mark.parametrize("name", ["whole", "nodes"])
def test_the_studys_arms_have_the_command_line_of_cc_1(name, change):
    old = Config(**dict({"claude_cmd": (AGENT,), "model": MODEL, "session_cwd": "/work/sessions"}, **change))
    wanted = command.argv(old, PROMPT, MCP)
    assert arms.argv(dataclasses.replace(old, **NEW), name, PROMPT, MCP) == wanted
    arms.check_argv(old, name, wanted)
    if not change:
        assert wanted == START + ["--tools", "", "--mcp-config", MCP, "--strict-mcp-config", "--allowedTools",
                                  ",".join(STUDY_TOOLS), "--permission-mode", "dontAsk", "--append-system-prompt",
                                  INSTRUCTIONS, "--max-turns", "8", "--max-budget-usd", "0.25",
                                  "--no-session-persistence", "--disable-slash-commands", "--setting-sources", ""]


def test_the_values_come_from_the_configuration():
    cfg = config(claude_cmd=STAND_IN, model="claude-opus-5-5", max_turns=5, max_turns_files=3, max_budget_usd=0.00001,
                 plugin_dir="/other/excerpt")
    line = arms.argv(cfg, "plugin-only", PROMPT)
    assert line[:7] == list(STAND_IN) + ["-p", PROMPT]
    value = {flag: line[line.index(flag) + 1] for flag in ("--model", "--max-turns", "--max-budget-usd",
                                                           "--plugin-dir")}
    assert value == {"--model": "claude-opus-5-5", "--max-turns": "3", "--max-budget-usd": "0.00001",
                     "--plugin-dir": "/other/excerpt"}
    for change in ({"model": MODEL}, {"max_turns_files": 16}, {"max_budget_usd": 0.25}, {"plugin_dir": PLUGIN_DIR},
                   {"claude_cmd": (AGENT,)}, {"plugin_dir": None}):
        refused("plugin-only", line, dataclasses.replace(cfg, **change))


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_every_small_change_of_a_command_line_is_refused(name):
    line = GOLDEN[name]
    changed = [line[:i] + line[i + 1:] for i in range(len(line))]  # one element left out
    changed += [line[:i] + [line[i]] + line[i:] for i in range(len(line))]  # one given twice
    changed += [line[:i] + [line[i + 1], line[i]] + line[i + 2:] for i in range(len(line) - 1)]  # two exchanged
    for new in ("--safe-mode", "--settings", "x", "", "-"):
        changed += [line[:i] + [new] + line[i:] for i in range(len(line) + 1)]  # one added
    for i in range(len(line)):
        if line[i] != PROMPT:  # the prompt is free
            changed += [line[:i] + [new] + line[i + 1:] for new in ("--safe-mode", "x", line[i] + " ", "=" + line[i])]
    assert len(changed) > 200 and all(argv != line for argv in changed)
    for argv in changed:
        refused(name, argv)


NEVER = ["--bare", "--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "--fallback-model",
         "--settings", "--add-dir", "--agents", "--continue", "--resume", "-c", "-r", "--system-prompt", "--betas",
         "--mcp-config", "--strict-mcp-config", "--safe-mode", "--disallowedTools", "--effort", "--print"]


@pytest.mark.parametrize("flag", NEVER)
@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_no_other_flag_is_taken(name, flag):
    """Nor `--disallowedTools` a second time in the two lines that have it."""
    line = GOLDEN[name]
    for i in range(len(line) + 1):
        for new in ([flag], [flag + "=x"], [flag, "x"]):
            refused(name, line[:i] + new + line[i:])


@pytest.mark.parametrize("name", ALL)
def test_no_arm_takes_the_command_line_of_another(name):
    lines = dict(GOLDEN, whole=arms.argv(config(), "whole", PROMPT, MCP))
    for other, line in lines.items():
        if other == name or (other, name) == ("whole", "nodes"):  # the study's two arms share theirs
            arms.check_argv(config(), name, line)
        else:
            refused(name, line)


def test_the_plugin_folder_is_taken_only_by_the_arms_that_load_the_plugin():
    line = GOLDEN["builtin"]
    at = line.index("--permission-mode")
    assert "expected --permission-mode, found '--plugin-dir'" in \
        refused("builtin", line[:at] + ["--plugin-dir", PLUGIN_DIR] + line[at:])
    study = arms.argv(config(), "nodes", PROMPT, MCP)
    for i in range(3, len(study) + 1):
        argv = study[:i] + ["--plugin-dir", PLUGIN_DIR] + study[i:]
        assert refused("nodes", argv) == "never-allowed flag --plugin-dir"


@pytest.mark.parametrize("path", ["/work/other", PLUGIN_DIR + "/", PLUGIN_DIR + "/.", "/work/x/../excerpt-0.2.0",
                                  "excerpt-0.2.0", "", "/"])
@pytest.mark.parametrize("name", ["plugin", "plugin-only"])
def test_only_the_configured_plugin_folder_is_taken(name, path):
    line = GOLDEN[name]
    at = line.index("--plugin-dir")
    assert "--plugin-dir must have the value that the configuration gives it" in \
        refused(name, line[:at + 1] + [path] + line[at + 2:])
    refused(name, line[:at] + ["--plugin-dir=" + PLUGIN_DIR] + line[at + 2:])
    refused(name, line[:at + 2] + [path] + line[at + 2:])  # a second folder


@pytest.mark.parametrize("tools", [",".join(PLUGIN_TOOLS[:3]), ",".join(reversed(PLUGIN_TOOLS)), FOUR + ",Bash",
                                   FOUR + ",", " ".join(PLUGIN_TOOLS), "mcp__plugin_excerpt_excerpt", "*", ""])
@pytest.mark.parametrize("name", ["plugin", "plugin-only"])
def test_exactly_the_four_plugin_tools_are_approved(name, tools):
    line = GOLDEN[name]
    at = line.index("--allowedTools")
    refused(name, line[:at + 1] + [tools] + line[at + 2:])


@pytest.mark.parametrize("tools", ["", "Bash", "*", "mcp__claude-code-remote", "mcp__claude-code-remote__*",
                                   KEPT_OUT + ",", KEPT_OUT + ",Bash", "Bash," + KEPT_OUT, KEPT_OUT + " Bash",
                                   KEPT_OUT.upper()])
@pytest.mark.parametrize("name", ["builtin", "plugin"])
def test_exactly_the_one_tool_is_kept_out(name, tools):
    line = GOLDEN[name]
    at = line.index("--disallowedTools")
    assert refused(name, line[:at + 1] + [tools] + line[at + 2:]) == \
        f"arm {name}: --disallowedTools must have the value that the configuration gives it, not {tools[:40]!r}"
    refused(name, line[:at + 2] + [tools] + line[at + 2:])  # a second value
    refused(name, line[:at] + [f"--disallowedTools={KEPT_OUT}"] + line[at + 2:])


@pytest.mark.parametrize("name", ["builtin", "plugin"])
def test_the_option_that_keeps_a_tool_out_has_one_place(name):
    line = GOLDEN[name]
    at = line.index("--disallowedTools")
    option, others = line[at:at + 2], line[:at] + line[at + 2:]
    assert refused(name, others) == f"arm {name}: expected --disallowedTools, found '--permission-mode'"
    for i in range(len(others) + 1):
        if i != at:
            refused(name, others[:i] + option + others[i:])


@pytest.mark.parametrize("name, words", [
    ("whole", "unknown argument '--disallowedTools'"), ("nodes", "unknown argument '--disallowedTools'"),
    ("plugin-only", "arm plugin-only: expected --permission-mode, found '--disallowedTools'"),
])
def test_the_other_arms_have_no_option_that_keeps_a_tool_out(name, words):
    line = arms.argv(config(), name, PROMPT, None if name == "plugin-only" else MCP)
    assert "--disallowedTools" not in line and KEPT_OUT not in line
    at, option = line.index("--permission-mode"), ["--disallowedTools", KEPT_OUT]  # where the other two have it
    assert refused(name, line[:at] + option + line[at:]) == words
    for i in range(len(line) + 1):
        refused(name, line[:i] + option + line[i:])


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_a_flag_that_reads_several_values_is_followed_by_a_flag(name):
    line = GOLDEN[name]
    flags = ("--tools", "--allowedTools", "--disallowedTools")
    assert tuple(flag in line for flag in flags) == \
        {"builtin": (False, False, True), "plugin": (False, True, True), "plugin-only": (True, True, False)}[name]
    for flag in flags:
        assert flag not in line or line[line.index(flag) + 2].startswith("--")


@pytest.mark.parametrize("name", sorted(GOLDEN))
def test_command_lines_of_a_wrong_shape(name):
    line = GOLDEN[name]
    for argv in ([], [AGENT], line[:2], line[:3], tuple(line), " ".join(line), None, line[:-1] + [None],
                 line[:2] + ["Why?\0"] + line[3:], ["claude"] + line[1:], ["/other/claude"] + line[1:],
                 list(STAND_IN) + line[1:]):
        refused(name, argv)
    urged = INSTRUCTION_VARIANTS["urged"]
    at = line.index("--append-system-prompt")
    refused(name, line[:at + 1] + [urged] + line[at + 2:])


@pytest.mark.parametrize("prompt", ["", "-p", "--model", "/etc/passwd", None, 5])
@pytest.mark.parametrize("name", ALL)
def test_a_prompt_that_reads_as_a_flag_or_a_path_is_refused(name, prompt):
    with pytest.raises(CommandError):
        arms.argv(config(), name, prompt, MCP if name in ("whole", "nodes") else None)


def test_the_messages_name_the_arm_the_place_and_no_more_than_a_part_of_the_text():
    line = GOLDEN["builtin"]
    assert refused("builtin", line[:-2]) == "arm builtin: expected --setting-sources, found the end"
    assert refused("builtin", line[:-1]) == \
        "arm builtin: --setting-sources must have the value that the configuration gives it, not the end"
    assert refused("builtin", line + ["y" * 99]) == f"arm builtin: unexpected argument {'y' * 40!r}"
    assert "must start with the configured agent command, -p and the prompt" in refused("builtin", line[:1] + line[2:])


def test_which_arm_takes_an_mcp_configuration():
    for name in ("whole", "nodes"):
        with pytest.raises(CommandError, match=f"the arm {name} needs the path of an MCP configuration"):
            arms.argv(config(), name, PROMPT)
    for name in GOLDEN:
        with pytest.raises(CommandError, match=f"the arm {name} takes no MCP configuration"):
            arms.argv(config(), name, PROMPT, MCP)


def test_the_arms_with_the_plugin_need_its_folder():
    assert arms.argv(config(plugin_dir=None), "builtin", PROMPT) == GOLDEN["builtin"]
    for name in ("plugin", "plugin-only"):
        with pytest.raises(ConfigError, match=f"the arm {name} needs plugin_dir"):
            arms.argv(config(plugin_dir=None), name, PROMPT)


def test_a_command_line_is_always_checked(monkeypatch):
    def refuse(cfg, name, argv):
        raise CommandError("refused by the test")
    monkeypatch.setattr(arms, "check_argv", refuse)
    for name in GOLDEN:
        with pytest.raises(CommandError, match="refused by the test"):
            arms.argv(config(), name, PROMPT)


# ---------------------------------------------------------------- environments

ENV = {"HOME": "/home/u", "USER": "u", "LOGNAME": "u", "SHELL": "/bin/sh", "TERM": "dumb", "TMPDIR": "/tmp",
       "LANG": "en_US.UTF-8", "PATH": "/opt/agent/bin:/usr/bin:/bin:/usr/sbin:/sbin",
       "CLAUDE_CODE_DISABLE_CLAUDE_MDS": "1", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
       "ENABLE_CLAUDEAI_MCP_SERVERS": "false", "DISABLE_AUTOUPDATER": "1", "CLAUDE_CODE_PROMPT_CACHE_TTL": "5m"}
STUDY_ENV = dict(ENV, ENABLE_TOOL_SEARCH="false", MAX_MCP_OUTPUT_TOKENS="1000000")


@pytest.mark.parametrize("name, wanted", [("whole", STUDY_ENV), ("nodes", STUDY_ENV), ("plugin-only", STUDY_ENV),
                                          ("builtin", ENV), ("plugin", ENV)])
def test_the_environment_of_each_arm(name, wanted):
    assert arms.clean_env(config(), name, "/home/u", "u", "/tmp") == wanted
    longer = arms.clean_env(config(cache_ttl="1h"), name, "/home/u", "u", "/tmp")
    assert longer == dict(wanted, CLAUDE_CODE_PROMPT_CACHE_TTL="1h")
    unset = arms.clean_env(config(cache_ttl="default"), name, "/home/u", "u", "/tmp")
    assert unset == {k: v for k, v in wanted.items() if k != "CLAUDE_CODE_PROMPT_CACHE_TTL"}


@pytest.mark.parametrize("name", ["whole", "nodes", "plugin-only"])
def test_the_arms_in_the_studys_setting_have_the_environment_of_cc_1(name):
    assert arms.clean_env(config(), name, "/home/u", "u", "/tmp") == \
        command.clean_env(config(), "/home/u", "u", "/tmp")


@pytest.mark.parametrize("name", ALL)
def test_no_environment_takes_a_forbidden_name_or_anything_from_the_process(name, monkeypatch):
    for key in ("ANTHROPIC_API_KEY", "CLAUDE_CODE_USE_BEDROCK", "AWS_REGION", "PYTHONPATH", "ENABLE_TOOL_SEARCH"):
        monkeypatch.setenv(key, "planted")
    env = arms.clean_env(config(), name, *guard.host_env())
    assert set(env) == set(STUDY_ENV if name in ("whole", "nodes", "plugin-only") else ENV)
    assert "planted" not in env.values()
    monkeypatch.setattr(command, "STUDY_ENV", command.STUDY_ENV + (("ANTHROPIC_MODEL", "x"),))
    with pytest.raises(CommandError, match="ANTHROPIC_MODEL"):
        arms.clean_env(config(), name, "/home/u", "u", "/tmp")


# ---------------------------------------------------------------- the plugin's folder

MANIFEST = b'{"name": "excerpt", "version": "0.2.0"}'
PLUGIN = {".claude-plugin/plugin.json": MANIFEST, ".mcp.json": b"{}\n", "skills/excerpt/SKILL.md": b"# Skill\n",
          "skills/excerpt.md": b"note", "src/excerpt/__init__.py": b"", "src/excerpt/text.py": b"x = 1\n",
          "src/excerpt/sub/deep.py": b"y = 2\n"}
# The digest covers the paths in the order of their characters: "." comes before "/".
IN_ORDER = [".claude-plugin/plugin.json", ".mcp.json", "skills/excerpt.md", "skills/excerpt/SKILL.md",
            "src/excerpt/__init__.py", "src/excerpt/sub/deep.py", "src/excerpt/text.py"]
# Made with printf and sha256sum, not with Python: the digest of PLUGIN, and of a folder with only `.mcp.json` = "{}".
PLUGIN_DIGEST = "53b39dcfa13506649419e91769eac25183184f87aa877d997bb9f96d64a61635"
ONE_FILE_DIGEST = "241e59a79867cc947ecd8f0729151b1cc1f12fb94b12118e3791614dbafc65b9"


def write(folder, files):
    for path, data in files.items():
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_bytes(data)
    return folder


@pytest.fixture
def plugin(tmp_path):
    return write(tmp_path / "plugin", PLUGIN)


def test_the_digest_of_a_small_plugin(plugin, tmp_path):
    assert arms.plugin_files(plugin) == IN_ORDER
    assert arms.plugin_digest(plugin) == arms.plugin_digest(str(plugin)) == PLUGIN_DIGEST
    text = b"".join(p.encode() + b"\0%d\0" % len(PLUGIN[p]) + PLUGIN[p] for p in IN_ORDER)
    assert hashlib.sha256(text).hexdigest() == PLUGIN_DIGEST
    assert arms.plugin_digest(write(tmp_path / "one", {".mcp.json": b"{}"})) == ONE_FILE_DIGEST
    (tmp_path / "none").mkdir()
    assert arms.plugin_digest(tmp_path / "none") == hashlib.sha256(b"").hexdigest()


@pytest.mark.parametrize("path", [
    "README.md", "plugin.json", ".claude-plugin/marketplace.json", ".claude-plugin/plugin.json.bak",
    "nested/.mcp.json", "nested/.claude-plugin/plugin.json", "nested/skills/x.md", "skills.md", "skills-old/x.md",
    "src/x.py", "src/excerpt.py", "src/other/x.py", "src/excerpt/notes.txt", "src/excerpt/data.json",
    "src/excerpt/text.pyc", "src/excerpt/__pycache__/text.cpython-313.pyc", "src/excerpt/__pycache__/odd.py",
    "src/excerpt/sub/__pycache__/deep.py", "skills/__pycache__/x.md", "tests/test_text.py", ".git/config",
])
def test_other_files_do_not_count(plugin, path):
    write(plugin, {path: b"anything"})
    assert arms.plugin_files(plugin) == IN_ORDER and arms.plugin_digest(plugin) == PLUGIN_DIGEST


@pytest.mark.parametrize("path", ["skills/other/SKILL.md", "skills/excerpt/run.sh", "skills/excerpt/.hidden",
                                  "skills/excerpt/__pycache__.md", "src/excerpt/new.py", "src/excerpt/a/b/c.py"])
def test_every_file_of_the_rule_counts(plugin, path):
    write(plugin, {path: b""})
    assert arms.plugin_files(plugin) == sorted(IN_ORDER + [path])
    assert arms.plugin_digest(plugin) != PLUGIN_DIGEST


@pytest.mark.parametrize("path", IN_ORDER)
def test_every_change_of_a_file_changes_the_digest(plugin, path):
    digests = {PLUGIN_DIGEST}
    (plugin / path).write_bytes(PLUGIN[path] + b"\n")
    digests.add(arms.plugin_digest(plugin))
    (plugin / path).write_bytes(PLUGIN[path][:-1] + b"?")
    digests.add(arms.plugin_digest(plugin))
    (plugin / path).unlink()
    digests.add(arms.plugin_digest(plugin))
    assert len(digests) == 4


def test_bytes_that_move_between_two_files_change_the_digest(tmp_path):
    a = write(tmp_path / "a", {"skills/a": b"xy", "skills/b": b"z"})
    b = write(tmp_path / "b", {"skills/a": b"x", "skills/b": b"yz"})
    c = write(tmp_path / "c", {"skills/a": b"xyz", "skills/b": b""})
    assert len({arms.plugin_digest(folder) for folder in (a, b, c)}) == 3


def test_links_are_not_followed_and_do_not_count(plugin, tmp_path):
    write(tmp_path / "elsewhere", {"SKILL.md": b"other", "x.py": b"z = 3\n"})
    (plugin / "skills" / "linked").symlink_to(tmp_path / "elsewhere")
    (plugin / "skills" / "linked.md").symlink_to(tmp_path / "elsewhere" / "SKILL.md")
    (plugin / "src" / "excerpt" / "linked.py").symlink_to(tmp_path / "elsewhere" / "x.py")
    (plugin / "src" / "excerpt" / "broken.py").symlink_to(tmp_path / "nowhere.py")
    assert arms.plugin_files(plugin) == IN_ORDER and arms.plugin_digest(plugin) == PLUGIN_DIGEST
    (plugin / ".mcp.json").unlink()
    write(tmp_path / "elsewhere", {"mcp.json": PLUGIN[".mcp.json"]})
    (plugin / ".mcp.json").symlink_to(tmp_path / "elsewhere" / "mcp.json")  # the same bytes, but through a link
    assert ".mcp.json" not in arms.plugin_files(plugin) and arms.plugin_digest(plugin) != PLUGIN_DIGEST


def test_a_folder_reached_through_a_link_is_read(plugin, tmp_path):
    (tmp_path / "current").symlink_to(plugin)
    assert arms.plugin_digest(tmp_path / "current") == PLUGIN_DIGEST


def test_a_folder_or_file_that_cannot_be_read(plugin, tmp_path, monkeypatch):
    for folder in (tmp_path / "nowhere", plugin / ".mcp.json"):
        for call in (arms.plugin_files, arms.plugin_digest):
            with pytest.raises(PluginError, match="cannot read the plugin's folder"):
                call(folder)
    monkeypatch.setattr(arms, "plugin_files", lambda folder: ["skills/gone.md"])  # removed after it was listed
    with pytest.raises(PluginError, match="cannot read the plugin's file skills/gone.md"):
        arms.plugin_digest(plugin)
    assert issubclass(PluginError, InputError)  # the command line shows it as one line, exit code 2


def test_check_plugin_with_a_digest_of_its_own(plugin):
    cfg = config(plugin_dir=str(plugin), plugin_sha256=PLUGIN_DIGEST)
    assert arms.check_plugin(cfg) == PLUGIN_DIGEST
    (plugin / "skills" / "excerpt.md").write_bytes(b"changed")
    with pytest.raises(PluginError, match=f"has the digest {arms.plugin_digest(plugin)}, not {PLUGIN_DIGEST}"):
        arms.check_plugin(cfg)


def test_a_digest_of_its_own_may_be_of_any_version(tmp_path):
    folder = write(tmp_path, dict(PLUGIN, **{".claude-plugin/plugin.json": b'{"name": "excerpt", "version": "9"}'}))
    digest = arms.plugin_digest(folder)
    assert arms.check_plugin(config(plugin_dir=str(folder), plugin_sha256=digest)) == digest
    with pytest.raises(PluginError, match="gives the version 9, not 0.2.0"):
        arms.check_plugin(config(plugin_dir=str(folder)))


def test_check_plugin_wants_the_release_by_default(plugin, monkeypatch):
    cfg = config(plugin_dir=str(plugin))
    with pytest.raises(PluginError, match=f"has the digest {PLUGIN_DIGEST}, not {spec.PLUGIN_SHA256}"):
        arms.check_plugin(cfg)
    monkeypatch.setattr(arms, "PLUGIN_SHA256", PLUGIN_DIGEST)
    assert arms.check_plugin(cfg) == PLUGIN_DIGEST


@pytest.mark.parametrize("manifest, words", [
    (b'{"name": "other", "version": "0.2.0"}', "names the plugin other, not excerpt"),
    (b'{"version": "0.2.0"}', "names the plugin"),
    (b'{"name": ["excerpt"], "version": "0.2.0"}', "names the plugin"),
    (b'["excerpt"]', "names the plugin"),
    (b'{"name": "excerpt", "version": "0.2.1"}', "gives the version 0.2.1, not 0.2.0"),
    (b'{"name": "excerpt"}', "gives the version"),
    (b'{"name": "excerpt", "version": 0.2}', "gives the version"),
    (b'{"name": "excerpt", ', "is not valid JSON"),
    (b'{"name": "other", "name": "excerpt", "version": "0.2.0"}', "is not valid JSON"),
    (b"\xff\xfe", "is not valid JSON"),
])
def test_a_manifest_of_another_plugin_or_version(plugin, manifest, words, monkeypatch):
    (plugin / ".claude-plugin" / "plugin.json").write_bytes(manifest)
    monkeypatch.setattr(arms, "PLUGIN_SHA256", arms.plugin_digest(plugin))  # so that only the manifest is wrong
    with pytest.raises(PluginError, match=words):
        arms.check_plugin(config(plugin_dir=str(plugin)))


def test_check_plugin_without_a_folder_or_a_manifest(plugin):
    with pytest.raises(ConfigError, match="plugin_dir is not set"):
        arms.check_plugin(config(plugin_dir=None))
    os.unlink(plugin / ".claude-plugin" / "plugin.json")
    with pytest.raises(PluginError, match="cannot read the plugin's manifest"):
        arms.check_plugin(config(plugin_dir=str(plugin)))


@pytest.mark.parametrize("key", ["hooks", "mcpServers", "commands", "agents", "skills", "outputStyles", "lspServers",
                                 "Name", "", "made up"])
def test_a_manifest_that_could_name_more_parts(plugin, key):
    manifest = plugin / ".claude-plugin" / "plugin.json"
    known = dict.fromkeys(("description", "license", "keywords", "author", "repository", "homepage"), "x")
    manifest.write_text(json.dumps(dict(known, name="excerpt", version="0.2.0")))
    digest = arms.plugin_digest(plugin)
    assert arms.check_plugin(config(plugin_dir=str(plugin), plugin_sha256=digest)) == digest
    manifest.write_text(json.dumps({"name": "excerpt", "version": "0.2.0", key: "./more", "zz": 1}))
    shown = key if key.isalpha() else "[withheld]"
    with pytest.raises(PluginError) as e:
        arms.check_plugin(config(plugin_dir=str(plugin), plugin_sha256=arms.plugin_digest(plugin)))
    assert str(e.value).endswith("has keys that could name more parts of the plugin: "
                                 + ", ".join(sorted([shown, "zz"])))


def what_is_left_out(plugin):
    """What `check_plugin` says about a folder whose digest is the right one."""
    with pytest.raises(PluginError) as e:
        arms.check_plugin(config(plugin_dir=str(plugin), plugin_sha256=PLUGIN_DIGEST))
    return str(e.value).split("holds what its digest does not show: ")[1]


@pytest.mark.parametrize("name", ["commands", "agents", "hooks", "output-styles", "workflows", "themes", "monitors",
                                  "bin", ".lsp.json", "settings.json", "Hooks", "SETTINGS.json"])
def test_other_parts_of_a_plugin_are_refused(plugin, tmp_path, name):
    cfg = config(plugin_dir=str(plugin), plugin_sha256=PLUGIN_DIGEST)
    (plugin / "docs" / name).mkdir(parents=True)  # further down it is no part of the plugin
    assert arms.check_plugin(cfg) == PLUGIN_DIGEST and arms.uncovered(plugin) == []
    (plugin / name).write_text("{}")  # whatever it is: a file, a folder or a link
    assert what_is_left_out(plugin) == f"{name} (no part of the digest)"
    (plugin / name).unlink()
    (plugin / name).mkdir()
    assert what_is_left_out(plugin) == f"{name} (no part of the digest)"
    (plugin / name).rmdir()
    (plugin / name).symlink_to(tmp_path / "nowhere")
    assert what_is_left_out(plugin) == f"{name} (no part of the digest)"


@pytest.mark.parametrize("path", [".claude-plugin/x", ".claude-plugin/marketplace.json", "skills/x",
                                  "skills/excerpt/x.md", "skills/__pycache__/x", "src/excerpt/x.py",
                                  "src/excerpt/notes.txt", "src/excerpt/sub/__pycache__"])
def test_a_link_inside_the_plugin_is_refused(plugin, tmp_path, path):
    for target in (tmp_path / "nowhere", plugin / ".mcp.json", tmp_path):
        (plugin / path).parent.mkdir(exist_ok=True)
        (plugin / path).symlink_to(target)
        assert what_is_left_out(plugin) == f"{path} (a link)"
        (plugin / path).unlink()
    (plugin / "docs").symlink_to(tmp_path)  # a link beside the parts of the plugin
    assert arms.check_plugin(config(plugin_dir=str(plugin), plugin_sha256=PLUGIN_DIGEST)) == PLUGIN_DIGEST


@pytest.mark.parametrize("name", ["json.py", "other", ".DS_Store", "excerpt.py", "Excerpt"])
def test_nothing_may_lie_beside_the_package_in_src(plugin, tmp_path, name):
    entry = plugin / "src" / name  # the server puts `src` first on its path: a json.py there would run
    entry.write_text("")
    assert what_is_left_out(plugin) == f"src/{name} (in src beside src/excerpt)"
    entry.unlink()
    entry.mkdir()
    assert what_is_left_out(plugin) == f"src/{name} (in src beside src/excerpt)"
    entry.rmdir()
    entry.symlink_to(tmp_path)
    assert what_is_left_out(plugin) == f"src/{name} (in src beside src/excerpt)"


@pytest.mark.parametrize("path", [".claude-plugin", ".mcp.json", "skills", "src", "src/excerpt"])
def test_a_part_that_is_itself_a_link_is_refused(plugin, tmp_path, path):
    moved = tmp_path / "moved"
    (plugin / path).rename(moved)
    (plugin / path).symlink_to(moved)
    assert arms.uncovered(plugin) == [f"{path} (a link)"]
    with pytest.raises(PluginError, match=re.escape(f"{path} (a link)")):
        arms.check_plugin(config(plugin_dir=str(plugin), plugin_sha256=arms.plugin_digest(plugin)))


def test_everything_that_is_found_is_named(plugin, tmp_path):
    (plugin / "hooks").mkdir()
    (plugin / "bin").mkdir()
    (plugin / "skills" / "a").symlink_to(tmp_path)
    assert what_is_left_out(plugin) == "bin (no part of the digest), hooks (no part of the digest), skills/a (a link)"
