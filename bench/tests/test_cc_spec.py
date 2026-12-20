"""Names, instruction text and run configuration of the agent sessions (excerptbench.cc.spec)."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import sys

import pytest

from excerptbench import costs
from excerptbench.cc import spec
from excerptbench.cc.spec import Config, ConfigError, PriceError
from excerptbench.live import prompts as live_prompts


def good(**kw) -> Config:
    kw.setdefault("claude_cmd", (sys.executable,))
    kw.setdefault("model", "claude-haiku-5-5")
    kw.setdefault("session_cwd", "/work/sessions")
    return Config(**kw)


def test_names():
    assert spec.PROTOCOL == "cc-1" and spec.ARMS == ("whole", "nodes") and spec.SERVER == "docstore"
    assert spec.TOOL_NAMES == ("mcp__docstore__read_file", "mcp__docstore__read_more")
    assert spec.TOLERATED_TOOLS[0] == "EndConversation" and "ToolSearch" not in spec.TOLERATED_TOOLS
    assert spec.MODELS == {"haiku": "claude-haiku-5-5", "sonnet": "claude-sonnet-5-5", "opus": "claude-opus-5-5",
                           "fable": "claude-fable-5-2"}


def test_instructions_come_from_the_live_study():
    paragraphs = spec.INSTRUCTIONS.split("\n\n")
    live = live_prompts.INSTRUCTIONS.split("\n\n")
    assert paragraphs[0] == "You are answering questions about documents in a workspace."
    assert paragraphs[1].startswith("When the user asks a question about a file") and paragraphs[1] in live
    assert paragraphs[2].startswith("Answer briefly.") and paragraphs[2] in live
    assert len(paragraphs) == 3


URGED = ("When the user asks a question about a file, the file is not in your context. Read it with the tools you "
         "have been given, then answer from what you read. The first line of a tool result says whether you got the "
         "whole file or selected sections. If you got selected sections and they do not clearly contain the answer, "
         "read the rest of the file with read_more before you answer. Say that the file does not contain the answer "
         "only after you have read the whole file.")


def test_instruction_variants():
    assert sorted(spec.INSTRUCTION_VARIANTS) == ["neutral", "urged"] and spec.DEFAULT_VARIANT == "neutral"
    assert spec.INSTRUCTION_VARIANTS["neutral"] is spec.INSTRUCTIONS
    neutral = spec.INSTRUCTIONS.split("\n\n")
    urged = spec.INSTRUCTION_VARIANTS["urged"].split("\n\n")
    assert urged == [neutral[0], URGED, neutral[2]]
    assert spec.INSTRUCTION_VARIANTS["urged"] == neutral[0] + "\n\n" + URGED + "\n\n" + neutral[2]
    assert neutral[1] != URGED


def test_a_missing_paragraph_is_an_error(monkeypatch):
    monkeypatch.setattr(live_prompts, "INSTRUCTIONS", "First.\n\nAnswer briefly. One.\n\nAnswer briefly. Two.")
    with pytest.raises(RuntimeError, match="When the user asks"):
        spec._paragraph("When the user asks a question about a file")
    with pytest.raises(RuntimeError):
        spec._paragraph("Answer briefly.")  # two candidates: ambiguous


def test_defaults():
    cfg = good()
    assert (cfg.python_cmd, cfg.cache_ttl, cfg.max_turns, cfg.max_budget_usd, cfg.timeout_s, cfg.isolation,
            cfg.tolerated_tools, cfg.max_file_tokens, cfg.sleep_s, cfg.retries, cfg.exit_grace_s,
            cfg.helper_models, cfg.tolerated_plugins) == \
        ((sys.executable,), "5m", 8, 0.25, 300, "sources", spec.TOLERATED_TOOLS, 1000000, 0.0, 1, 10, (),
         spec.TOLERATED_PLUGINS)
    assert spec.TOLERATED_TOOLS == ("EndConversation", "ListMcpResourcesTool", "ReadMcpResourceTool",
                                    "ReadMcpResourceDirTool", "McpTaskCheck", "McpTaskResumePolling")
    assert spec.TOLERATED_PLUGINS == ("cc-plugin-agents-md", "cc-plugin-telemetry", "cc-plugin-privacy",
                                      "cc-plugin-plugin-authoring", "cc-plugin-easel")
    spec.validate(cfg)


STAND_IN = (sys.executable, "-I", "/x/excerptbench/cc/fake_claude.py", "--fake-scenario", "/s.json")


def test_json_round_trip():
    cfg = good(claude_cmd=STAND_IN, tolerated_tools=("A", "B"), tolerated_plugins=("p",), cache_ttl="1h", helper_models=("claude-sonnet-5-5",),
               exit_grace_s=2.5)
    text = cfg.to_json()
    assert json.loads(text)["claude_cmd"] == list(STAND_IN)
    assert Config.from_json(text) == cfg
    assert Config.from_json(json.loads(text)) == cfg


@pytest.mark.parametrize("data, words", [
    ("{not json", "not valid JSON"),
    ("[]", "expected a JSON object"),
    ({"claude_cmd": [sys.executable], "model": "claude-haiku-5-5"}, "missing keys ['session_cwd']"),
    ({"claude_cmd": [sys.executable], "model": "claude-haiku-5-5", "session_cwd": "/w", "extra": 1},
     "unknown keys ['extra']"),
    ({"claude_cmd": sys.executable, "model": "claude-haiku-5-5", "session_cwd": "/w"}, "list of strings"),
])
def test_from_json_errors(data, words):
    with pytest.raises(ConfigError, match=words.replace("[", r"\[").replace("]", r"\]")):
        Config.from_json(data if isinstance(data, str) else json.dumps(data))


@pytest.mark.parametrize("change, words", [
    ({"claude_cmd": ("claude",)}, "absolute path"),
    ({"claude_cmd": ("/nowhere/claude",)}, "not an existing file"),
    ({"claude_cmd": ()}, "non-empty list"),
    ({"claude_cmd": (sys.executable, "")}, "non-empty strings"),
    ({"claude_cmd": (sys.executable + "\0",)}, "non-empty strings"),
    ({"claude_cmd": (sys.executable, "-I", "x.py")}, "claude_cmd"),
    ({"claude_cmd": ("/usr/bin/env", "ANTHROPIC_API_KEY=x", sys.executable)}, "claude_cmd"),
    ({"claude_cmd": (sys.executable, "--dangerously-skip-permissions")}, "claude_cmd"),
    ({"claude_cmd": STAND_IN + ("--x",)}, "claude_cmd"),
    ({"claude_cmd": STAND_IN[:2] + ("/x/other.py",) + STAND_IN[3:]}, "claude_cmd"),
    ({"python_cmd": ("python3",)}, "python_cmd"),
    ({"model": "claude-haiku"}, "model must be one of"),
    ({"cache_ttl": "10m"}, "cache_ttl"),
    ({"max_turns": 0}, "max_turns"),
    ({"max_turns": 51}, "max_turns"),
    ({"max_turns": True}, "max_turns"),
    ({"max_budget_usd": 0}, "max_budget_usd"),
    ({"max_budget_usd": -1.0}, "max_budget_usd"),
    ({"max_budget_usd": float("inf")}, "max_budget_usd"),
    ({"max_budget_usd": float("nan")}, "max_budget_usd"),
    ({"max_budget_usd": "1"}, "max_budget_usd"),
    ({"timeout_s": 9}, "timeout_s"),
    ({"timeout_s": 3601}, "timeout_s"),
    ({"isolation": "none"}, "isolation"),
    ({"tolerated_tools": ("a,b",)}, "tolerated_tools"),
    ({"tolerated_tools": ("",)}, "tolerated_tools"),
    ({"tolerated_plugins": ("a,b",)}, "tolerated_plugins"),
    ({"tolerated_plugins": ("",)}, "tolerated_plugins"),
    ({"tolerated_plugins": ["cc-plugin-easel"]}, "tolerated_plugins"),
    ({"session_cwd": "relative"}, "session_cwd"),
    ({"max_file_tokens": 0}, "max_file_tokens"),
    ({"sleep_s": -0.5}, "sleep_s"),
    ({"retries": 6}, "retries"),
    ({"retries": -1}, "retries"),
    ({"exit_grace_s": -1}, "exit_grace_s"),
    ({"exit_grace_s": float("inf")}, "exit_grace_s"),
    ({"exit_grace_s": True}, "exit_grace_s"),
    ({"exit_grace_s": 601}, "exit_grace_s"),
    ({"helper_models": ["claude-sonnet-5-5"]}, "helper_models"),
    ({"helper_models": ("",)}, "helper_models"),
    ({"helper_models": (5,)}, "helper_models"),
])
def test_validation(change, words):
    with pytest.raises(ConfigError, match=words):
        spec.validate(good(**change))


def test_config_hash():
    cfg = good()
    assert spec.config_hash(cfg) == hashlib.sha256(spec.canonical(cfg.to_dict()).encode("utf-8")).hexdigest()
    assert spec.config_hash(cfg) == spec.config_hash(good())
    assert spec.config_hash(cfg) != spec.config_hash(dataclasses.replace(cfg, max_turns=9))


def test_profiles():
    assert spec.profile("claude-haiku-5-5") is costs.PROFILES["haiku-5.5"]
    assert spec.profile("claude-sonnet-5-5") is costs.PROFILES["sonnet-5.5"]
    assert spec.profile("claude-opus-5-5") is costs.PROFILES["opus-5.5"]
    assert spec.profile("claude-fable-5-2") is costs.PROFILES["fable-5.2"]
    assert spec.profile("claude-opus-5-5-20261201") is costs.PROFILES["opus-5.5"]  # a dated id
    for bad in ("claude-opus-5", "claude-haiku-4-5", "<synthetic>", "", None):
        with pytest.raises(PriceError):
            spec.profile(bad)


def test_every_model_has_a_profile():
    assert set(spec.PROFILE_OF) == set(spec.MODELS.values())
    assert all(name in costs.PROFILES for name in spec.PROFILE_OF.values())


def test_the_runner_does_not_use_the_live_studys_model_table():
    from pathlib import Path
    for path in Path(spec.__file__).parent.glob("*.py"):
        assert "live_spec" not in path.read_text(encoding="utf-8") and "live.spec" not in \
            path.read_text(encoding="utf-8"), path.name
