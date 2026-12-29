"""Fixed names of the agent sessions, the instruction text, and the run configuration.

The configuration is data: a frozen dataclass with a JSON round trip that
rejects unknown keys, a `validate` function that names the first problem,
and a SHA-256 of its canonical JSON that the journal records.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
from dataclasses import MISSING, dataclass, fields
from typing import Dict, Optional, Tuple

from .. import costs
from ..live import prompts as live_prompts
from ..live.tools import READ_TOOLS
from . import strictjson

PROTOCOL = "cc-1"
ARMS = ("whole", "nodes")
# The name of the tool server. The agent reserves the name `workspace` (it refuses such a server).
SERVER = "docstore"
# The names under which the agent lists the two tools of the tool server.
TOOL_NAMES = tuple(f"mcp__{SERVER}__{t['name']}" for t in READ_TOOLS)
# Tools the agent may list even with every built-in tool removed: EndConversation, and its own MCP helper
# tools, which can do nothing with one server that has neither resources nor tasks. ToolSearch is left out
# on purpose: it would mean that the server's tools are deferred.
TOLERATED_TOOLS = ("EndConversation", "ListMcpResourcesTool", "ReadMcpResourceTool", "ReadMcpResourceDirTool",
                   "McpTaskCheck", "McpTaskResumePolling")
# The agent's own built-in plugins, which it lists even with no setting source.
TOLERATED_PLUGINS = ("cc-plugin-agents-md", "cc-plugin-telemetry", "cc-plugin-privacy",
                     "cc-plugin-plugin-authoring", "cc-plugin-easel")
# Short name to the full model id passed to `--model`.
MODELS: Dict[str, str] = {
    "haiku": "claude-haiku-5-5",
    "sonnet": "claude-sonnet-5-5",
    "opus": "claude-opus-5-5",
    "fable": "claude-fable-5-2",
}
# Full model id to its price profile in `excerptbench.costs.PROFILES`; matched by prefix, so a dated id matches too.
PROFILE_OF: Dict[str, str] = {
    "claude-haiku-5-5": "haiku-5.5",
    "claude-sonnet-5-5": "sonnet-5.5",
    "claude-opus-5-5": "opus-5.5",
    "claude-fable-5-2": "fable-5.2",
}
CACHE_TTLS = ("5m", "1h", "default")
ISOLATIONS = ("sources", "safe", "both")

# Protocol cc-2, the plugin as installed: the two arms of cc-1 and three whose document is a real file.
PROTOCOL_2 = "cc-2"
ARMS_2 = ("whole", "nodes", "builtin", "plugin", "plugin-only")
FILE_ARMS = ("builtin", "plugin", "plugin-only")  # the document is a real file in `files_cwd`
# Arms of one family send the same fixed prompt, so they share its cache entry.
FAMILY: Dict[str, str] = {"whole": "study", "nodes": "study", "builtin": "default", "plugin": "default",
                          "plugin-only": "plugin-only"}
KINDS_2 = ("rehearsal", "installed")  # rehearsal: the split train only; installed: the split test only
# The plugin under test and the names under which the agent lists its parts.
PLUGIN_NAME = "excerpt"
PLUGIN_VERSION = "0.2.0"
PLUGIN_SERVER = "plugin:excerpt:excerpt"
PLUGIN_TOOL_PREFIX = "mcp__plugin_excerpt_excerpt__"
PLUGIN_TOOLS = ("excerpt_search", "excerpt_index", "excerpt_resolve", "excerpt_read")
PLUGIN_TOOL_NAMES = tuple(PLUGIN_TOOL_PREFIX + t for t in PLUGIN_TOOLS)
PLUGIN_READ_TOOLS = ("excerpt_search", "excerpt_read", "excerpt_resolve")  # they return text of the file
PLUGIN_SKILL = "excerpt:excerpt"
# Tools that the arms which run the agent as it comes (`arms.DEFAULT_FAMILY`: `builtin` and `plugin`) tell the agent to
# leave out, with `--disallowedTools`. The one name is a tool that version 2.1.358 lists under a subscription sign-in
# with no server for it; the lists allow no tool with a server's prefix beside an arm's own. See note 11 of
# `prereg/addendum-2.md`.
KEPT_OUT_TOOLS: Tuple[str, ...] = ("mcp__claude-code-remote__list_events",)
# Names under which the model calls a tool that the agent's init line lists under another name.
CALL_ALIASES: Dict[str, str] = {"Agent": "Task"}
SUBAGENT_TOOLS = ("Task", "Agent")  # the tool that starts a subagent, under either name
# The names that a record of cc-2 writes in full when the model calls a tool that its session does not list; any
# other such name is the model's own text and becomes UNLISTED.
UNLISTED = "[unlisted]"
KNOWN_CALLS = ("Grep", "Glob", "LS", "MultiEdit", "NotebookRead", "NotebookEdit", "TodoWrite", "TodoRead", "WebFetch",
               "WebSearch", "AskUserQuestion", "EnterPlanMode", "ExitPlanMode", "KillShell", "BashOutput", "Task",
               "Agent", "Read", "Write", "Edit", "Bash", "Skill", "ToolSearch") + TOOL_NAMES + PLUGIN_TOOL_NAMES
# The digest of release 0.2.0 by the rule of `arms.plugin_digest`.
PLUGIN_SHA256 = "5b50560f239e212d730c612713f8c8ab8831382a26a5249d9e1f6a4845500886"
# The fields of `Config` that came with protocol cc-2. `Config.to_dict` leaves each out while it holds its default,
# so a configuration that does not set them reads and hashes as it did before they existed.
CONFIG_2 = ("files_cwd", "plugin_dir", "plugin_sha256", "max_turns_files")
_SHA256 = re.compile(r"[0-9a-f]{64}")

OPENING = "You are answering questions about documents in a workspace."


def _paragraph(opening: str) -> str:
    """The one paragraph of the live study's instructions that starts with `opening`.

    Raises RuntimeError when there is not exactly one, so that an edit of
    `excerptbench.live.prompts.INSTRUCTIONS` cannot change these instructions
    without notice.
    """
    found = [p for p in live_prompts.INSTRUCTIONS.split("\n\n") if p.startswith(opening)]
    if len(found) != 1:
        raise RuntimeError(f"excerptbench.live.prompts.INSTRUCTIONS has no single paragraph starting with "
                           f"{opening!r}; the agent's instructions cannot be built")
    return found[0]


# The text passed to `--append-system-prompt` (the variant `neutral`).
INSTRUCTIONS = "\n\n".join((OPENING, _paragraph("When the user asks a question about a file"),
                            _paragraph("Answer briefly.")))
# The paragraph about reading in the variant `urged`, in place of the live study's.
URGED_READING = ("When the user asks a question about a file, the file is not in your context. Read it with the tools "
                 "you have been given, then answer from what you read. The first line of a tool result says whether "
                 "you got the whole file or selected sections. If you got selected sections and they do not clearly "
                 "contain the answer, read the rest of the file with read_more before you answer. Say that the file "
                 "does not contain the answer only after you have read the whole file.")
# The instruction texts a plan can name (`instructions`; a plan without the key runs `neutral`). Both arms of a plan
# get the same text.
DEFAULT_VARIANT = "neutral"
INSTRUCTION_VARIANTS: Dict[str, str] = {
    "neutral": INSTRUCTIONS,
    "urged": "\n\n".join((OPENING, URGED_READING, _paragraph("Answer briefly."))),
}


class ConfigError(ValueError):
    """A run configuration is malformed."""


class PriceError(ValueError):
    """A model has no price profile."""


def profile(model: object) -> costs.Profile:
    """The price profile of a model id that starts with a key of PROFILE_OF (the longest that fits).

    Raises PriceError for any other model; its calls keep their tokens and
    get no price.
    """
    found = [m for m in PROFILE_OF if isinstance(model, str) and model.startswith(m)]
    if not found:
        raise PriceError("the model has no price profile")
    return costs.PROFILES[PROFILE_OF[max(found, key=len)]]


def is_model(name: object, model: str) -> bool:
    """Whether a name is that of a model in protocol cc-2: its id, alone or with a suffix. A suffix starts with
    neither a letter nor a digit (`[1m]`, `-20261001`), so `claude-haiku-5-50` is not `claude-haiku-5-5`."""
    return isinstance(name, str) and name.startswith(model) and not name[len(model):len(model) + 1].isalnum()


def profile_2(model: object) -> costs.Profile:
    """`profile` in protocol cc-2, which knows a model by `is_model`. PriceError for any other."""
    if not any(is_model(model, m) for m in PROFILE_OF):
        raise PriceError("the model has no price profile")
    return profile(model)


@dataclass(frozen=True)
class Config:
    """How every session of a run is started. See `validate` for the rules of each field."""

    claude_cmd: Tuple[str, ...]  # command prefix; the first element is the agent's absolute path
    model: str  # full model id, a value of MODELS
    session_cwd: str  # absolute directory every session runs in
    python_cmd: Tuple[str, ...] = (sys.executable,)  # interpreter that starts the tool server
    cache_ttl: str = "5m"
    max_turns: int = 8
    max_budget_usd: float = 0.25
    timeout_s: int = 300
    isolation: str = "sources"
    tolerated_tools: Tuple[str, ...] = TOLERATED_TOOLS
    max_file_tokens: int = 1000000
    sleep_s: float = 0.0
    retries: int = 1  # extra attempts after an `error` or `timeout` session
    exit_grace_s: float = 10  # how long the agent may take to exit after its result line
    helper_models: Tuple[str, ...] = ()  # models besides `model` that the result's modelUsage may name
    tolerated_plugins: Tuple[str, ...] = TOLERATED_PLUGINS  # plugins the init line may list
    files_cwd: Optional[str] = None  # cc-2: absolute directory the arms of FILE_ARMS run in, with the question's file
    plugin_dir: Optional[str] = None  # cc-2: absolute path of the plugin's folder
    plugin_sha256: Optional[str] = None  # cc-2: the digest that folder must have; None means PLUGIN_SHA256
    max_turns_files: int = 16  # cc-2: the turn limit of the arms of FILE_ARMS (the others keep max_turns)

    def to_dict(self) -> dict:
        """A JSON-ready dict: tuples become lists, and a field of CONFIG_2 that holds its default is left out."""
        return {f.name: list(getattr(self, f.name)) if isinstance(getattr(self, f.name), tuple)
                else getattr(self, f.name) for f in fields(self)
                if f.name not in CONFIG_2 or getattr(self, f.name) != f.default}

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=1, sort_keys=True, ensure_ascii=False)

    @classmethod
    def from_json(cls, data: object) -> "Config":
        """A validated Config from JSON text (read with `strictjson`) or a parsed object.

        Unknown keys, missing required keys and bad values raise ConfigError.
        """
        if isinstance(data, (str, bytes)):
            try:
                data = strictjson.loads(data)
            except ValueError as e:
                raise ConfigError(f"config is not valid JSON ({e})") from None
        if not isinstance(data, dict):
            raise ConfigError("config: expected a JSON object")
        known = {f.name: f for f in fields(cls)}
        unknown = sorted(set(data) - set(known))
        if unknown:
            raise ConfigError(f"config: unknown keys {unknown}")
        missing = sorted(n for n, f in known.items() if n not in data and f.default is MISSING)
        if missing:
            raise ConfigError(f"config: missing keys {missing}")
        values = dict(data)
        for name in ("claude_cmd", "python_cmd", "tolerated_tools", "helper_models", "tolerated_plugins"):
            if name in values:
                if not isinstance(values[name], list):
                    raise ConfigError(f"config: {name} must be a list of strings")
                values[name] = tuple(values[name])
        config = cls(**values)
        validate(config)
        return config


def _command(value: object, what: str) -> None:
    if not isinstance(value, tuple) or not value or \
            not all(isinstance(x, str) and x and "\0" not in x for x in value):
        raise ConfigError(f"{what} must be a non-empty list of non-empty strings")
    if not os.path.isabs(value[0]):
        raise ConfigError(f"{what}: the first element must be an absolute path, not {value[0]!r}")
    if not os.path.isfile(value[0]):
        raise ConfigError(f"{what}: {value[0]} is not an existing file")


def _int(value: object, what: str, low: int, high: int) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ConfigError(f"{what} must be an integer from {low} to {high}")


def _number(value: object, what: str, positive: bool) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) \
            or value < 0 or (positive and value == 0):
        raise ConfigError(f"{what} must be a finite number {'above' if positive else 'at least'} 0")


def _absolute(value: object, what: str) -> None:
    if not isinstance(value, str) or not os.path.isabs(value) or "\0" in value:
        raise ConfigError(f"{what} must be an absolute path")


def _apart(a: str, b: str) -> bool:
    """Whether neither of two absolute paths is the other or lies inside it, links resolved."""
    x, y = ([part for part in os.path.realpath(path).split(os.sep) if part] for path in (a, b))
    n = min(len(x), len(y))
    return x[:n] != y[:n]


def _validate_2(config: Config) -> None:
    """The rules of the fields of CONFIG_2 (see `validate`)."""
    if config.files_cwd is not None:
        _absolute(config.files_cwd, "files_cwd")
        if not _apart(config.files_cwd, config.session_cwd):
            raise ConfigError("files_cwd must not be session_cwd, inside it or around it")
    if config.plugin_dir is not None:
        _absolute(config.plugin_dir, "plugin_dir")
    if config.plugin_sha256 is not None and not (isinstance(config.plugin_sha256, str)
                                                 and _SHA256.fullmatch(config.plugin_sha256)):
        raise ConfigError("plugin_sha256 must be a SHA-256 of 64 lower-case hexadecimal digits")
    _int(config.max_turns_files, "max_turns_files", 1, 50)
    if config.files_cwd is not None or config.plugin_dir is not None:
        check_helpers(config)


def check_helpers(config: Config) -> None:
    """ConfigError when a helper model of a configuration for protocol cc-2 has no list price: its share of a
    session could be let through and not be priced."""
    for name in config.helper_models:
        try:
            profile_2(name)
        except PriceError:
            raise ConfigError(f"helper_models: {name!r} has no price profile; protocol cc-2 takes none without one") \
                from None


def validate(config: Config) -> None:
    """Check every field of a Config; raise ConfigError naming the first problem.

    claude_cmd and python_cmd start with the absolute path of an existing
    file (so a bare `claude` can never be started), and claude_cmd has one
    of the two shapes of `command.agent_kind`; model is a value of
    MODELS; cache_ttl, isolation come from their lists; max_turns 1..50,
    max_budget_usd > 0, timeout_s 10..3600, retries 0..5, max_file_tokens
    at least 1, sleep_s at least 0, exit_grace_s 0..600; session_cwd is
    absolute; tolerated tools and tolerated plugins are names without
    commas; helper models are non-empty names. The fields of protocol cc-2:
    files_cwd and plugin_dir are None or absolute paths, and files_cwd is
    neither session_cwd nor inside it nor around it; plugin_sha256 is None
    or 64 lower-case hexadecimal digits; max_turns_files 1..50; and with
    files_cwd or plugin_dir every helper model has a list price. What a run
    of given arms needs of them is checked by `arms.check_config`.
    """
    from .command import CommandError, agent_kind  # command imports this module
    _command(config.claude_cmd, "claude_cmd")
    try:
        agent_kind(config.claude_cmd)
    except CommandError as e:
        raise ConfigError(f"claude_cmd: {e}") from None
    _command(config.python_cmd, "python_cmd")
    if config.model not in MODELS.values():
        raise ConfigError(f"model must be one of {sorted(MODELS.values())}, not {config.model!r}")
    if config.cache_ttl not in CACHE_TTLS:
        raise ConfigError(f"cache_ttl must be one of {CACHE_TTLS}")
    _int(config.max_turns, "max_turns", 1, 50)
    _number(config.max_budget_usd, "max_budget_usd", positive=True)
    _int(config.timeout_s, "timeout_s", 10, 3600)
    if config.isolation not in ISOLATIONS:
        raise ConfigError(f"isolation must be one of {ISOLATIONS}")
    tolerated = config.tolerated_tools
    if not isinstance(tolerated, tuple) or not all(isinstance(t, str) and t and "," not in t
                                                   for t in tolerated):
        raise ConfigError("tolerated_tools must be a list of tool names without commas")
    plugins = config.tolerated_plugins
    if not isinstance(plugins, tuple) or not all(isinstance(t, str) and t and "," not in t for t in plugins):
        raise ConfigError("tolerated_plugins must be a list of plugin names without commas")
    if not isinstance(config.session_cwd, str) or not os.path.isabs(config.session_cwd) \
            or "\0" in config.session_cwd:
        raise ConfigError("session_cwd must be an absolute path")
    _int(config.max_file_tokens, "max_file_tokens", 1, 10 ** 9)
    _number(config.sleep_s, "sleep_s", positive=False)
    _int(config.retries, "retries", 0, 5)
    _number(config.exit_grace_s, "exit_grace_s", positive=False)
    if config.exit_grace_s > 600:
        raise ConfigError("exit_grace_s must be at most 600")
    if not isinstance(config.helper_models, tuple) or not all(isinstance(m, str) and m.strip()
                                                              for m in config.helper_models):
        raise ConfigError("helper_models must be a list of model ids")
    _validate_2(config)


def canonical(obj: object) -> str:
    """Canonical JSON: sorted keys, no spaces, non-ASCII kept."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def config_hash(config: Config) -> str:
    """SHA-256 of the canonical JSON of a Config."""
    return hashlib.sha256(canonical(config.to_dict()).encode("utf-8")).hexdigest()
