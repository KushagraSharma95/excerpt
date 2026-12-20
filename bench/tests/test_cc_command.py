"""The agent's command line, its clean environment and its MCP configuration (excerptbench.cc.command)."""
from __future__ import annotations

import json
import os
import sys

import pytest

from test_cc_support import EMAIL, MODEL, make_config, observed, quiet, sessions, single_plan, library_split

from excerptbench.cc import command, guard, runner
from excerptbench.cc.command import CommandError
from excerptbench.cc.spec import INSTRUCTION_VARIANTS, INSTRUCTIONS, TOOL_NAMES, Config

AGENT = "/opt/agent/bin/claude"
PROMPT = "[request 0123456789ab]\nFile: qasper/x.md\nQuestion: Why?"
FLAGS = ["--model", MODEL, "--output-format", "stream-json", "--verbose", "--include-partial-messages",
         "--tools", "", "--mcp-config", "/runs/r/sessions/0-whole-a1/mcp.json", "--strict-mcp-config",
         "--allowedTools", "mcp__docstore__read_file,mcp__docstore__read_more", "--permission-mode", "dontAsk",
         "--append-system-prompt", INSTRUCTIONS, "--max-turns", "8", "--max-budget-usd", "0.25",
         "--no-session-persistence", "--disable-slash-commands"]
ENV_KEYS = {"HOME", "USER", "LOGNAME", "SHELL", "TERM", "TMPDIR", "LANG", "PATH", "CLAUDE_CODE_DISABLE_CLAUDE_MDS",
            "CLAUDE_CODE_DISABLE_AUTO_MEMORY", "ENABLE_TOOL_SEARCH", "ENABLE_CLAUDEAI_MCP_SERVERS",
            "MAX_MCP_OUTPUT_TOKENS", "DISABLE_AUTOUPDATER"}
HOSTILE = {"ANTHROPIC_API_KEY": "sk-not-a-real-key", "ANTHROPIC_BASE_URL": "http://127.0.0.1:9",
           "CLAUDE_CODE_USE_BEDROCK": "1", "CLAUDE_CODE_OAUTH_TOKEN": "not-a-real-token",
           "CLAUDE_CONFIG_DIR": "/nowhere", "AWS_REGION": "nowhere-1", "PYTHONPATH": "/nowhere"}


def config(**kw):
    kw.setdefault("claude_cmd", (AGENT,))
    kw.setdefault("model", MODEL)
    kw.setdefault("session_cwd", "/work/sessions")
    return Config(**kw)


def good_argv():
    return command.argv(config(), PROMPT, "/runs/r/sessions/0-whole-a1/mcp.json")


# ---------------------------------------------------------------- argv

def test_argv_is_the_golden_list():
    assert good_argv() == [AGENT, "-p", PROMPT] + FLAGS + ["--setting-sources", ""]


@pytest.mark.parametrize("isolation, tail", [("sources", ["--setting-sources", ""]), ("safe", ["--safe-mode"]),
                                             ("both", ["--setting-sources", "", "--safe-mode"])])
def test_isolation_flags_come_last(isolation, tail):
    out = command.argv(config(isolation=isolation), PROMPT, "/m.json")
    assert out[-len(tail):] == tail
    assert out[-len(tail) - 1] == "--disable-slash-commands"


def test_order_rules():
    out = good_argv()
    p = out.index("-p")
    assert p == 1 and out[p + 1] == PROMPT
    for flag in command.VARIADIC:
        i = out.index(flag)
        assert out[i + 2].startswith("-"), flag  # nothing positional can be swallowed
    assert out[out.index("--tools") + 1] == ""
    assert out[out.index("--allowedTools") + 1].split(",") == list(TOOL_NAMES)


def test_argv_takes_an_instruction_variant():
    urged = INSTRUCTION_VARIANTS["urged"]
    out = command.argv(config(), PROMPT, "/runs/r/sessions/0-whole-a1/mcp.json", urged)
    assert out == good_argv()[:out.index("--append-system-prompt") + 1] + [urged] + \
        good_argv()[out.index("--append-system-prompt") + 2:]
    assert command.argv(config(), PROMPT, "/m.json", INSTRUCTIONS) == command.argv(config(), PROMPT, "/m.json")
    for text in ("", INSTRUCTIONS + " ", "Answer briefly."):
        with pytest.raises(CommandError, match="variants"):
            command.argv(config(), PROMPT, "/m.json", text)
    bad = good_argv()
    bad[bad.index("--append-system-prompt") + 1] = INSTRUCTIONS.upper()
    with pytest.raises(CommandError):
        command.check_argv(bad)


def test_budget_and_turns_are_plain_numbers():
    out = command.argv(config(max_budget_usd=0.00001, max_turns=3), PROMPT, "/m.json")
    assert out[out.index("--max-budget-usd") + 1] == "0.00001"
    assert out[out.index("--max-turns") + 1] == "3"
    assert command.budget_text(2) == "2.0"


@pytest.mark.parametrize("prompt", ["", "-p", "--model", "/etc/passwd", None])
def test_prompt_validation(prompt):
    with pytest.raises(ValueError):
        command.argv(config(), prompt, "/m.json")


# Written out here on purpose, not imported from the module under test.
NEVER = ["--bare", "--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "--fallback-model",
         "--settings", "--add-dir", "--plugin-dir", "--agents", "--continue", "--resume", "-c", "-r",
         "--system-prompt", "--betas"]


@pytest.mark.parametrize("flag", NEVER)
def test_each_never_allowed_flag_is_rejected(flag):
    out = good_argv()
    i = out.index("--no-session-persistence")
    for argv in (out[:i] + [flag] + out[i:], out + [flag], out + [flag + "=x"], out[:i] + [flag + "=1"] + out[i:],
                 out[:i] + [flag, "value"] + out[i:]):
        with pytest.raises(CommandError, match="never-allowed"):
            command.check_argv(argv)
    m = out.index("--model")
    with pytest.raises(CommandError, match="never-allowed"):  # hidden as the value of another flag
        command.check_argv(out[:m + 1] + [flag] + out[m + 2:])


@pytest.mark.parametrize("mode", ["bypassPermissions", "acceptEdits", "default", "plan", "dontask", ""])
def test_permission_mode_must_be_dont_ask(mode):
    out = good_argv()
    i = out.index("--permission-mode")
    with pytest.raises(CommandError):
        command.check_argv(out[:i + 1] + [mode] + out[i + 2:])
    with pytest.raises(CommandError):  # a second mode after the first
        command.check_argv(out + ["--permission-mode", mode])
    with pytest.raises(CommandError):
        command.check_argv(out[:i] + [f"--permission-mode={mode}"] + out[i + 2:])


def test_equals_spelling_is_refused_even_with_the_right_value():
    out = good_argv()
    i = out.index("--permission-mode")
    with pytest.raises(CommandError, match="two arguments"):
        command.check_argv(out[:i] + ["--permission-mode=dontAsk"] + out[i + 2:])
    j = out.index("--max-turns")
    with pytest.raises(CommandError, match="two arguments"):
        command.check_argv(out[:j] + ["--max-turns=8"] + out[j + 2:])


@pytest.mark.parametrize("flag, value", [("--tools", ""), ("--allowedTools", ",".join(TOOL_NAMES)),
                                         ("--mcp-config", "/other/mcp.json"), ("--permission-mode", "dontAsk"),
                                         ("--model", MODEL), ("--max-turns", "8")])
def test_a_repeated_flag_is_refused(flag, value):
    out = good_argv()
    for argv in (out + [flag, value], out[:3] + [flag, value] + out[3:]):
        with pytest.raises(CommandError, match="more than once"):
            command.check_argv(argv)


@pytest.mark.parametrize("switch", ["--verbose", "--strict-mcp-config", "--setting-sources"])
def test_a_repeated_switch_is_refused(switch):
    out = good_argv() + [switch] + ([""] if switch == "--setting-sources" else [])
    with pytest.raises(CommandError, match="more than once"):
        command.check_argv(out)


@pytest.mark.parametrize("flag, value", [
    ("--mcp-config", "m.json"), ("--mcp-config", "-m.json"), ("--mcp-config", "--strict-mcp-config"),
    ("--mcp-config", ""), ("--model", ""), ("--model", "-x"), ("--output-format", "json"),
    ("--tools", "Bash"), ("--tools", " "), ("--allowedTools", "mcp__docstore__read_file"),
    ("--allowedTools", "mcp__docstore__read_file,mcp__docstore__read_file"),
    ("--allowedTools", ",".join(TOOL_NAMES) + ",Bash"), ("--allowedTools", ",".join(TOOL_NAMES) + ","),
    ("--allowedTools", "mcp__docstore__read_file mcp__docstore__read_more"),
    ("--append-system-prompt", ""), ("--max-turns", "0"), ("--max-turns", "-1"), ("--max-turns", "1.5"),
    ("--max-turns", "\u0663"), ("--max-turns", " 8"), ("--max-budget-usd", "0"), ("--max-budget-usd", "0.0"),
    ("--max-budget-usd", "-1"), ("--max-budget-usd", "1e-05"), ("--max-budget-usd", "inf"),
    ("--max-budget-usd", "nan"), ("--max-budget-usd", ".5"), ("--max-budget-usd", "1."),
    ("--setting-sources", "user"),
])
def test_bad_values_are_refused(flag, value):
    out = good_argv()
    i = out.index(flag)
    with pytest.raises(CommandError):
        command.check_argv(out[:i + 1] + [value] + out[i + 2:])


def test_the_allowed_tools_may_come_in_either_order():
    out = good_argv()
    i = out.index("--allowedTools")
    command.check_argv(out[:i + 1] + [",".join(reversed(TOOL_NAMES))] + out[i + 2:])


@pytest.mark.parametrize("extra", [["--foo"], ["--foo", "bar"], ["swallowed"], ["-x"], ["--print"], ["-p", "again"],
                                   ["--strict-mcp-config=true"], ["--verbose=1"], ["--fake-scenario", "/s.json"]])
def test_unknown_tokens_are_refused(extra):
    out = good_argv()
    for argv in (out + extra, out[:3] + extra + out[3:]):
        with pytest.raises(CommandError):
            command.check_argv(argv)


@pytest.mark.parametrize("flag", ["--model", "--mcp-config", "--max-budget-usd", "--setting-sources"])
def test_a_missing_value_is_refused(flag):
    out = [a for a in good_argv()]
    i = out.index(flag)
    with pytest.raises(CommandError):
        command.check_argv(out[:i] + out[i + 2:] + [flag])


@pytest.mark.parametrize("flag", ["--model", "--output-format", "--verbose", "--include-partial-messages", "--tools",
                                  "--mcp-config", "--strict-mcp-config", "--allowedTools", "--permission-mode",
                                  "--append-system-prompt", "--max-turns", "--max-budget-usd",
                                  "--no-session-persistence", "--disable-slash-commands"])
def test_required_flags(flag):
    out = good_argv()
    i = out.index(flag)
    cut = out[:i] + out[i + (2 if flag in command.VALUE_FLAGS else 1):]
    with pytest.raises(CommandError, match="lacks " + flag):
        command.check_argv(cut)


def test_isolation_needs_at_least_one_flag():
    out = good_argv()
    assert out[-2:] == ["--setting-sources", ""]
    with pytest.raises(CommandError, match="--setting-sources"):
        command.check_argv(out[:-2])
    command.check_argv(out[:-2] + ["--safe-mode"])
    command.check_argv(out[:-2] + ["--safe-mode", "--setting-sources", ""])


def test_check_argv_rejects_bad_shapes():
    out = good_argv()
    p = out.index("-p")
    bad = [
        ["claude"] + out[1:],  # a bare name: never resolved through PATH
        out[:p + 1] + out[p + 2:],  # no prompt after -p
        out[:p] + ["--model", MODEL] + out[p:],  # a flag before -p
        out + ["-p", "again"],  # -p twice
        out[:out.index("--tools") + 2] + ["swallowed"] + out[out.index("--tools") + 2:],
        out[:p + 1] + ["--verbose"] + out[p + 2:],
        out[:2] + ["x\0y"] + out[3:],
        [a for a in out if a != "-p"],
        out[:p + 1],
        [AGENT],
        [],
    ]
    for argv in bad:
        with pytest.raises(CommandError):
            command.check_argv(argv)
    with pytest.raises(CommandError):
        command.check_argv("not a list")


PY = "/usr/bin/python3"
FAKE = "/x/excerptbench/cc/fake_claude.py"
STAND_IN = (PY, "-I", FAKE, "--fake-scenario", "/s.json")
BAD_PREFIXES = [
    (),
    ("claude",),
    ("./claude",),
    ("",),
    ("/opt/agent/bin/claude\0",),
    (AGENT, "--extra"),
    (AGENT, "--extra", "x"),
    (AGENT, "--dangerously-skip-permissions"),
    ("/usr/bin/env", "ANTHROPIC_API_KEY=x", AGENT),
    ("/usr/bin/env", "-i", AGENT),
    (PY, "-I", FAKE),
    (PY, "-I", FAKE, "--fake-scenario"),
    STAND_IN + ("--extra",),
    (PY, "-I", FAKE, "--fake-scenario", "/s.json", "-c"),
    ("python3", "-I", FAKE, "--fake-scenario", "/s.json"),
    (PY, "-X", FAKE, "--fake-scenario", "/s.json"),
    (PY, "-I", "fake_claude.py", "--fake-scenario", "/s.json"),
    (PY, "-I", "/x/other.py", "--fake-scenario", "/s.json"),
    (PY, "-I", "/x/fake_claude.pyc", "--fake-scenario", "/s.json"),
    (PY, "-I", FAKE, "--play", "/s.json"),
    (PY, "-I", FAKE, "--fake-scenario", "s.json"),
    (PY, "-I", FAKE, "--fake-scenario", "--bare"),
    (AGENT, "-I", FAKE, "--fake-scenario", "/s.json", "/y"),
]


def test_agent_kind():
    assert command.agent_kind((AGENT,)) == "claude"
    assert command.agent_kind([AGENT]) == "claude"
    assert command.agent_kind(STAND_IN) == "stand-in"
    assert command.agent_kind(list(STAND_IN)) == "stand-in"


@pytest.mark.parametrize("prefix", BAD_PREFIXES)
def test_each_refused_prefix_shape(prefix):
    with pytest.raises(CommandError):
        command.agent_kind(prefix)
    with pytest.raises(CommandError):
        command.argv(config(claude_cmd=prefix), PROMPT, "/m.json")
    with pytest.raises(CommandError):
        command.check_argv(list(prefix) + good_argv()[1:])
    with pytest.raises(CommandError):
        command.auth_argv(config(claude_cmd=prefix))
    with pytest.raises(CommandError):
        command.version_argv(config(claude_cmd=prefix))


def test_check_argv_finds_p_after_the_stand_in_prefix():
    out = command.argv(config(claude_cmd=STAND_IN), PROMPT, "/runs/r/sessions/0-whole-a1/mcp.json")
    command.check_argv(out)
    assert out.index("-p") == 5
    assert out[5:] == good_argv()[1:]


def test_argv_always_runs_check_argv(monkeypatch):
    def refuse(argv):
        raise CommandError("refused by the test")
    monkeypatch.setattr(command, "check_argv", refuse)
    with pytest.raises(CommandError, match="refused by the test"):
        good_argv()


# ---------------------------------------------------------------- environment

def test_clean_env_has_exactly_the_allowlist():
    env = command.clean_env(config(cache_ttl="5m"), "/home/u", "u", "/tmp")
    assert set(env) == ENV_KEYS | {"CLAUDE_CODE_PROMPT_CACHE_TTL"}
    assert env["CLAUDE_CODE_PROMPT_CACHE_TTL"] == "5m"
    assert env["HOME"] == "/home/u" and env["USER"] == env["LOGNAME"] == "u" and env["TMPDIR"] == "/tmp"
    assert env["PATH"] == "/opt/agent/bin:/usr/bin:/bin:/usr/sbin:/sbin"
    assert (env["SHELL"], env["TERM"], env["LANG"]) == ("/bin/sh", "dumb", "en_US.UTF-8")
    assert dict(command.STUDY_ENV).items() <= env.items()


def test_cache_ttl_variable():
    assert command.clean_env(config(cache_ttl="1h"), "/h", "u", "/t")["CLAUDE_CODE_PROMPT_CACHE_TTL"] == "1h"
    assert "CLAUDE_CODE_PROMPT_CACHE_TTL" not in command.clean_env(config(cache_ttl="default"), "/h", "u", "/t")


def test_clean_env_copies_nothing_from_the_process(monkeypatch):
    for name, value in HOSTILE.items():
        monkeypatch.setenv(name, value)
    env = command.clean_env(config(), *guard.host_env())
    assert set(env) == ENV_KEYS | {"CLAUDE_CODE_PROMPT_CACHE_TTL"}
    assert command.forbidden_names(env) == []


def test_forbidden_names():
    env = {"ANTHROPIC_API_KEY": "", "anthropic_base_url": "", "CLAUDE_CODE_USE_VERTEX": "", "CLAUDE_CODE_OAUTH_X": "",
           "AWS_PROFILE": "", "GOOGLE_CLOUD_PROJECT": "", "VERTEX_REGION": "", "AZURE_X": "", "CLAUDE_CONFIG_DIR": "",
           "CLAUDE_CODE_SIMPLE": "", "CLAUDE_CODE_SAFE_MODE": "", "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST": "",
           "HOME": "", "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "", "MY_ANTHROPIC_NOTE": ""}
    assert command.forbidden_names(env) == sorted(set(env) - {"HOME", "CLAUDE_CODE_DISABLE_AUTO_MEMORY",
                                                              "MY_ANTHROPIC_NOTE"})


def test_clean_env_refuses_a_forbidden_name_that_got_in(monkeypatch):
    monkeypatch.setattr(command, "STUDY_ENV", command.STUDY_ENV + (("ANTHROPIC_MODEL", "x"),))
    with pytest.raises(CommandError, match="ANTHROPIC_MODEL"):
        command.clean_env(config(), "/h", "u", "/t")


@pytest.mark.parametrize("home, user, tmpdir", [("relative", "u", "/t"), ("/h", "", "/t"), ("/h", "u", "t"),
                                                ("", "u", "/t"), ("/h\0x", "u", "/t")])
def test_clean_env_refuses_unusable_arguments(home, user, tmpdir):
    with pytest.raises(CommandError):
        command.clean_env(config(), home, user, tmpdir)


def test_clean_env_refuses_a_colon_in_the_agent_directory():
    with pytest.raises(CommandError, match=":"):
        command.clean_env(config(claude_cmd=("/opt/a:b/claude",)), "/h", "u", "/t")


def test_the_agent_sees_exactly_the_allowlist(tmp_path, monkeypatch):
    for name, value in HOSTILE.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    cfg = make_config(tmp_path, {})
    split = library_split(1)
    run_dir = tmp_path / "run"
    assert runner.run(cfg, single_plan(split), split, run_dir, log=quiet) == 0
    seen = observed(run_dir, "0-nodes-a1")
    expected = command.clean_env(cfg, *guard.host_env())
    assert seen["env"] == expected
    assert not set(HOSTILE) & set(seen["env"])
    assert seen["stdin"] == "empty"
    assert os.path.realpath(seen["cwd"]) == os.path.realpath(tmp_path / "cwd")
    mcp = str(run_dir / "sessions" / "0-nodes-a1" / "mcp.json")
    argv = seen["argv"]
    p = argv.index("-p")
    assert argv[p + 1].startswith("[request ")
    assert argv[p + 2:] == command.argv(cfg, "x", mcp)[len(cfg.claude_cmd) + 2:]
    assert sessions(run_dir)[0]["status"] == "ok"
    assert EMAIL not in json.dumps(seen["env"])


def test_default_cache_ttl_reaches_the_agent_unset(tmp_path):
    cfg = make_config(tmp_path, {}, cache_ttl="default")
    split = library_split(1)
    assert runner.run(cfg, single_plan(split), split, tmp_path / "run", log=quiet) == 0
    assert "CLAUDE_CODE_PROMPT_CACHE_TTL" not in observed(tmp_path / "run", "0-nodes-a1")["env"]
    calls = sessions(tmp_path / "run")[0]["calls"]
    assert all(c["write_5m"] == 0 and c["write_1h"] == c["write"] > 0 for c in calls)  # unset: one hour


# ---------------------------------------------------------------- MCP configuration and other commands

def test_mcp_config():
    cfg = config(python_cmd=("/usr/bin/python3", "-X", "utf8"))
    assert command.mcp_config(cfg, "/b/serve.py", "/s/session.json") == {"mcpServers": {"docstore": {
        "type": "stdio", "command": "/usr/bin/python3",
        "args": ["-X", "utf8", "-I", "-B", "/b/serve.py", "--session", "/s/session.json"], "env": {}}}}


def test_auth_and_version_commands():
    assert command.auth_argv(config()) == [AGENT, "auth", "status"]
    assert command.version_argv(config()) == [AGENT, "--version"]
    cfg = config(claude_cmd=STAND_IN)
    assert command.auth_argv(cfg) == list(STAND_IN) + ["auth", "status"]
    assert command.version_argv(cfg) == list(STAND_IN) + ["--version"]

