"""The stand-in for the agent (ogbench/cc/fake_claude.py): how it refuses what the real agent would."""
from __future__ import annotations

import json
import subprocess

import pytest

from test_cc_support import EMAIL, fake_cmd, make_config

from ogbench.cc import command, fake_claude


def run(cmd, *args, **kw):
    return subprocess.run(list(cmd) + list(args), capture_output=True, text=True, timeout=60,
                          stdin=subprocess.DEVNULL, **kw)


def test_version(tmp_path):
    done = run(fake_cmd(tmp_path), "--version")
    assert (done.returncode, done.stdout) == (0, "2.1.326 (Claude Code)\n")
    assert run(fake_cmd(tmp_path, {"version": "3.0.1"}), "--version").stdout == "3.0.1 (Claude Code)\n"


def test_auth_status(tmp_path):
    done = run(fake_cmd(tmp_path), "auth", "status")
    assert done.returncode == 0 and json.loads(done.stdout) == fake_claude.DEFAULT_AUTH
    assert EMAIL in done.stdout  # the stand-in prints made-up identifiers, as the real one prints real ones
    out = run(fake_cmd(tmp_path, {"auth": {"loggedIn": False, "authMethod": "none"}}), "auth", "status")
    assert out.returncode == 1 and json.loads(out.stdout) == {"loggedIn": False, "authMethod": "none"}
    raw = run(fake_cmd(tmp_path, {"auth": "Not logged in"}), "auth", "status")
    assert (raw.returncode, raw.stdout) == (1, "Not logged in\n")


def session_argv(tmp_path, scenario=None):
    cfg = make_config(tmp_path, scenario)
    return command.argv(cfg, "[request x]\nFile: a.md\nQuestion: Why?", str(tmp_path / "s" / "mcp.json"))


@pytest.mark.parametrize("extra", [["--bare"], ["--dangerously-skip-permissions"], ["--settings", "/x"],
                                   ["--add-dir", "/x"], ["--plugin-dir", "/x"], ["--agents", "{}"], ["--continue"],
                                   ["--resume", "id"], ["--print"], ["-c"]])
def test_unknown_flags_are_refused_without_output(tmp_path, extra):
    argv = session_argv(tmp_path)
    done = run(argv[:-2] + extra + argv[-2:])
    assert done.returncode == 1 and done.stdout == ""
    assert done.stderr.startswith("error: unknown option")


def test_a_swallowed_prompt_is_refused(tmp_path):
    argv = session_argv(tmp_path)
    p = argv.index("-p")
    prompt = argv[p + 1]
    moved = argv[:p + 1] + argv[p + 2:]
    t = moved.index("--tools")
    done = run(moved[:t + 2] + [prompt] + moved[t + 2:])  # the prompt after `--tools ""` is taken as a tool name
    assert done.returncode == 1 and done.stdout == "" and "expected one prompt" in done.stderr


def test_stream_json_needs_verbose(tmp_path):
    argv = [a for a in session_argv(tmp_path) if a != "--verbose"]
    done = run(argv)
    assert done.returncode == 1 and done.stdout == "" and "requires --verbose" in done.stderr


def test_a_bad_scenario_is_exit_2(tmp_path):
    done = run(fake_cmd(tmp_path, {"no_such_switch": True}), "--version")
    assert done.returncode == 2 and "unknown scenario keys ['no_such_switch']" in done.stderr
    steps = run(fake_cmd(tmp_path, {"steps": [{"answer": "a"}, {"call": "read_file"}]}), "--version")
    assert steps.returncode == 2 and "last step" in steps.stderr
    nested = run(fake_cmd(tmp_path, {"sessions": {"0-whole-a1": {"sessions": {}}}}), "--version")
    assert nested.returncode == 2
    for bad in ({"hang_after": "3"}, {"retry_events": True}, {"extra_tools": "Bash"}):
        assert run(fake_cmd(tmp_path, bad), "--version").returncode == 2


def test_a_missing_mcp_config_is_refused(tmp_path):
    done = run(session_argv(tmp_path))
    assert done.returncode == 1 and done.stdout == "" and "invalid MCP configuration" in done.stderr
