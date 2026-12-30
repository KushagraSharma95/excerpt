"""The five arms of protocol cc-2, the test of the plugin as installed.

`REGISTRY` says what sets each arm apart. From it and the run configuration
come an arm's command line, environment, working directory and turn limit,
and, with the arm's block of a lists file, what the parser expects of its
stream (`expected`). The arms `whole` and `nodes` are those of cc-1: their
command line and environment are the ones `command` builds, unchanged. The
other three run in `files_cwd`, where the question's document is a real file.

A command line of those three is checked against `FLAGS` and the
configuration: every flag in its place, with its one value, and nothing else.
The builder writes the same line out a second time on purpose, so that a
change to one of the two alone is refused. The lines of `builtin` and
`plugin`, which run the agent as it comes, tell it to leave out the tools of
KEPT_OUT_TOOLS (`--disallowedTools`); no other line has that option.

The plugin's folder is known by a digest over the files that make up the
plugin (`plugin_digest`), and it may hold nothing else that the agent would
load (`uncovered`). Only `plugin_files`, `plugin_digest`, `uncovered` and
`check_plugin` read files; nothing here starts a process.
"""
from __future__ import annotations

import hashlib
import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Union

from ..files import InputError
from . import command, strictjson, stream
from .command import CommandError
from .spec import (ARMS_2, FAMILY, FILE_ARMS, INSTRUCTIONS, KEPT_OUT_TOOLS, PLUGIN_NAME, PLUGIN_SERVER, PLUGIN_SHA256,
                   PLUGIN_TOOL_NAMES, PLUGIN_VERSION, SERVER, TOOL_NAMES, Config, ConfigError, check_helpers)

DEFAULT_FAMILY = "default"  # the arms that run the agent as it comes: built-in tools, tool search, result limits
# Study settings that the arms of DEFAULT_FAMILY go without, so that the agent's own defaults apply.
STUDY_ONLY_ENV = ("ENABLE_TOOL_SEARCH", "MAX_MCP_OUTPUT_TOKENS")
MANIFEST = ".claude-plugin/plugin.json"
MCP_JSON = ".mcp.json"
SKILLS = "skills"
SOURCES = "src/excerpt"
# Entries at the top of a plugin's folder that the agent would load too and that the digest does not cover.
OTHER_PARTS = ("commands", "agents", "hooks", "output-styles", "workflows", "themes", "monitors", "bin", ".lsp.json",
               "settings.json")
# The keys a manifest may have: any other could name a part of the plugin somewhere else.
MANIFEST_KEYS = ("name", "version", "description", "license", "keywords", "author", "repository", "homepage")
_START = ("--model", "--output-format", "--verbose", "--include-partial-messages")
_END = ("--permission-mode", "--append-system-prompt", "--max-turns", "--max-budget-usd", "--no-session-persistence")
# The flags of each arm of FILE_ARMS after `-p <prompt>`, in order. `--tools`, `--allowedTools` and `--disallowedTools`
# take several values in the agent's own reading, so none of them is ever last.
FLAGS: Dict[str, Tuple[str, ...]] = {
    "builtin": _START + ("--disallowedTools",) + _END + ("--setting-sources",),
    "plugin": _START + ("--plugin-dir", "--allowedTools", "--disallowedTools") + _END + ("--setting-sources",),
    "plugin-only": _START + ("--tools", "--plugin-dir", "--allowedTools") + _END + ("--disable-slash-commands",
                                                                                    "--setting-sources"),
}


class PluginError(InputError):
    """The plugin's folder cannot be read, or it does not hold the plugin that the configuration names."""


@dataclass(frozen=True)
class Arm:
    """What sets one arm apart from the others."""

    name: str
    tools: Tuple[str, ...]  # its own tools: the init line must list them
    server: Optional[str]  # its own MCP server, which must be connected; None: it has none
    plugins: Tuple[str, ...] = ()  # the plugins it loads, which its lists must name

    @property
    def family(self) -> str:
        """The arms of one family send the same fixed prompt."""
        return FAMILY[self.name]

    @property
    def real_file(self) -> bool:
        """Whether the question's document is a real file in `files_cwd`."""
        return self.name in FILE_ARMS


REGISTRY: Dict[str, Arm] = {arm.name: arm for arm in (
    Arm("whole", TOOL_NAMES, SERVER),
    Arm("nodes", TOOL_NAMES, SERVER),
    Arm("builtin", ("Read", "Bash"), None),
    Arm("plugin", ("Read", "Bash") + PLUGIN_TOOL_NAMES, PLUGIN_SERVER, (PLUGIN_NAME,)),
    Arm("plugin-only", PLUGIN_TOOL_NAMES, PLUGIN_SERVER, (PLUGIN_NAME,)),
)}


def get(name: str) -> Arm:
    """The arm of that name; CommandError when there is none."""
    if name not in ARMS_2:
        raise CommandError(f"unknown arm {name!r}")
    return REGISTRY[name]


# ---------------------------------------------------------------- what a run needs, where and how long a session runs

def _need(config: Config, arm: Arm, field: str) -> str:
    """The value of a configuration field that an arm cannot do without; ConfigError when it is not set."""
    value = getattr(config, field)
    if value is None:
        raise ConfigError(f"the arm {arm.name} needs {field} in the configuration")
    return value


def check_config(config: Config, names: Sequence[str]) -> None:
    """ConfigError unless a run of these arms can start from the configuration: isolation `sources`, a list price for
    every helper model, `files_cwd` for an arm of FILE_ARMS and `plugin_dir` for an arm that loads the plugin."""
    if config.isolation != "sources":
        raise ConfigError(f"a run of protocol cc-2 needs isolation 'sources', not {config.isolation!r}")
    check_helpers(config)
    for arm in map(get, names):
        if arm.real_file:
            _need(config, arm, "files_cwd")
        if arm.plugins:
            _need(config, arm, "plugin_dir")


def cwd(config: Config, name: str) -> str:
    """The working directory of an arm's sessions: `files_cwd` for the arms of FILE_ARMS (ConfigError when it is not
    set), `session_cwd` for the others."""
    arm = get(name)
    return _need(config, arm, "files_cwd") if arm.real_file else config.session_cwd


def max_turns(config: Config, name: str) -> int:
    """The turn limit of an arm's sessions."""
    return config.max_turns_files if get(name).real_file else config.max_turns


def clean_env(config: Config, name: str, home: str, user: str, tmpdir: str) -> Dict[str, str]:
    """The whole environment of an arm's sessions: that of `command.clean_env`, forbidden names refused, and for the
    arms of DEFAULT_FAMILY without the names of STUDY_ONLY_ENV."""
    left_out = STUDY_ONLY_ENV if get(name).family == DEFAULT_FAMILY else ()
    env = command.clean_env(config, home, user, tmpdir)
    return {k: v for k, v in env.items() if k not in left_out}


# ---------------------------------------------------------------- command lines

def _values(config: Config) -> Dict[str, Optional[str]]:
    """The one value that each flag of FLAGS may have; a flag without an entry takes none."""
    return {"--model": config.model, "--output-format": "stream-json", "--tools": "",
            "--plugin-dir": config.plugin_dir, "--allowedTools": ",".join(PLUGIN_TOOL_NAMES),
            "--disallowedTools": ",".join(KEPT_OUT_TOOLS),
            "--permission-mode": "dontAsk", "--append-system-prompt": INSTRUCTIONS,
            "--max-turns": str(config.max_turns_files), "--max-budget-usd": command.budget_text(config.max_budget_usd),
            "--setting-sources": ""}


def check_argv(config: Config, name: str, argv: List[str]) -> None:
    """CommandError unless argv is the command line that the runner may start for a session of an arm.

    For `whole` and `nodes` that is what `command.check_argv` accepts. For
    the others it is the configured agent command, `-p <prompt>`, then the
    arm's FLAGS in their order, each with the value of `_values`, and nothing
    else. So `--plugin-dir` is refused outside the arms that load the plugin,
    and in those with any path but the configured one.
    """
    arm = get(name)
    if not arm.real_file:
        command.check_argv(argv)
        return
    if not isinstance(argv, list) or not all(isinstance(a, str) and "\0" not in a for a in argv):
        raise CommandError("argv must be a list of strings without NUL characters")
    n = len(config.claude_cmd)
    command.agent_kind(argv[:n])
    if argv[:n + 1] != list(config.claude_cmd) + ["-p"] or len(argv) < n + 2:
        raise CommandError("the command line must start with the configured agent command, -p and the prompt")
    command.check_prompt(argv[n + 1])
    values = _values(config)
    i = n + 2
    for flag in FLAGS[name]:
        if argv[i:i + 1] != [flag]:
            raise CommandError(f"arm {name}: expected {flag}, found {_shown(argv, i)}")
        i += 1
        if flag in values:
            if argv[i:i + 1] != [values[flag]]:
                raise CommandError(f"arm {name}: {flag} must have the value that the configuration gives it, not "
                                   f"{_shown(argv, i)}")
            i += 1
    if i != len(argv):
        raise CommandError(f"arm {name}: unexpected argument {_shown(argv, i)}")


def _shown(argv: List[str], i: int) -> str:
    return repr(argv[i][:40]) if i < len(argv) else "the end"


def argv(config: Config, name: str, prompt: str, mcp_config_path: Optional[str] = None) -> List[str]:
    """The command line of one session of an arm, always checked by `check_argv`.

    `whole` and `nodes` get the line of `command.argv`, which needs the path
    of the MCP configuration; the other arms have none and take no path. The
    instructions are the variant `neutral` in every arm. ConfigError when
    the arm loads the plugin and `plugin_dir` is not set.
    """
    arm = get(name)
    if arm.real_file != (mcp_config_path is None):
        raise CommandError(f"the arm {name} " + ("takes no MCP configuration" if arm.real_file else
                                                 "needs the path of an MCP configuration"))
    if not arm.real_file:
        return command.argv(config, prompt, str(mcp_config_path), INSTRUCTIONS)
    out = list(config.claude_cmd) + ["-p", prompt, "--model", config.model, "--output-format", "stream-json",
                                     "--verbose", "--include-partial-messages"]
    if name == "plugin-only":
        out += ["--tools", ""]
    if arm.plugins:
        out += ["--plugin-dir", _need(config, arm, "plugin_dir"), "--allowedTools", ",".join(PLUGIN_TOOL_NAMES)]
    if arm.family == DEFAULT_FAMILY:
        out += ["--disallowedTools", ",".join(KEPT_OUT_TOOLS)]
    out += ["--permission-mode", "dontAsk", "--append-system-prompt", INSTRUCTIONS,
            "--max-turns", str(config.max_turns_files), "--max-budget-usd", command.budget_text(config.max_budget_usd),
            "--no-session-persistence"]
    if name == "plugin-only":
        out += ["--disable-slash-commands"]
    out += ["--setting-sources", ""]
    check_argv(config, name, out)
    return out


def argv_template(config: Config, name: str) -> List[str]:
    """The command line of an arm's sessions with the prompt shown as `<prompt>`, the path of the MCP configuration
    as `/<session dir>/mcp.json` and the instructions as `<instructions>`."""
    out = argv(config, name, "<prompt>", None if get(name).real_file else "/<session dir>/mcp.json")
    return ["<instructions>" if a == INSTRUCTIONS else a for a in out]


# ---------------------------------------------------------------- what the parser expects

def expected(name: str, listed: Dict[str, Any]) -> stream.Expected:
    """What the parser expects of a session of an arm, from the arm's block of a lists file (`tools`, `servers` and
    `plugins`: lists of names).

    The lists take the place of cc-1's tolerated names. A call of a listed
    tool that is not the arm's own sets the flag `tolerated_tool_called`, but
    not in the arms of DEFAULT_FAMILY, whose agent has the built-in tools to
    use them. A call of a tool that the session does not list stops the run
    in `whole` and `nodes`, as in cc-1; in the arms of FILE_ARMS it is a flag
    (`stream.Parser._unlisted`).
    """
    arm = get(name)
    return stream.Expected(tools=tuple(listed["tools"]), own_tools=arm.tools, servers=tuple(listed["servers"]),
                           own_server=arm.server, plugins=tuple(listed["plugins"]), from_lists=True,
                           cycles=arm.real_file, names_sha256=listed.get("names_sha256"),
                           flag_other_calls=arm.family != DEFAULT_FAMILY, stop_unlisted=not arm.real_file)


# ---------------------------------------------------------------- the plugin's folder

def _of_plugin(path: str) -> bool:
    """Whether the digest covers a file, given its path below the plugin's folder with `/` between the parts."""
    if "__pycache__" in path.split("/"):
        return False
    return path in (MANIFEST, MCP_JSON) or path.startswith(SKILLS + "/") or \
        (path.startswith(SOURCES + "/") and path.endswith(".py"))


def _raise(e: OSError) -> None:
    raise e


def _walk(folder: Union[str, Path]) -> Iterator[Tuple[str, int]]:
    """(path, mode) of everything in a folder, at any depth: paths below the folder with `/` between the parts, links
    neither resolved nor followed. PluginError when the folder, or a folder in it, cannot be read."""
    try:
        for where, folders, files in os.walk(str(folder), onerror=_raise):
            for name in folders + files:
                path = os.path.join(where, name)
                yield os.path.relpath(path, str(folder)).replace(os.sep, "/"), os.lstat(path).st_mode
    except OSError as e:
        raise PluginError(f"cannot read the plugin's folder {folder}: {e.strerror or e}") from None


def plugin_files(folder: Union[str, Path]) -> List[str]:
    """The files that make up the plugin in a folder, as sorted relative paths with `/` between the parts.

    They are the regular files `.claude-plugin/plugin.json`, `.mcp.json`,
    everything under `skills/` and every `*.py` under `src/excerpt/`, except
    paths with a part named `__pycache__`. Links are neither listed nor
    followed. PluginError when the folder, or a folder in it, cannot be read.
    """
    return sorted(path for path, mode in _walk(folder) if _of_plugin(path) and stat.S_ISREG(mode))


def uncovered(folder: Union[str, Path]) -> List[str]:
    """What the agent could load from a plugin's folder without its digest showing it, named one by one and sorted.

    That is an entry of OTHER_PARTS at the top (in any case, which the Mac's
    disk ignores), and a link at, under or on the way to `.claude-plugin`,
    `.mcp.json`, `skills` or `src/excerpt`: the digest covers no link. It is
    also anything in `src` beside `excerpt`, since the plugin's server puts
    `src` before the standard library on its path.
    """
    covered = (MANIFEST.split("/")[0], MCP_JSON, SKILLS, SOURCES)
    out = []
    for path, mode in _walk(folder):
        if path.lower() in OTHER_PARTS:
            out.append(f"{path} (no part of the digest)")
        elif stat.S_ISLNK(mode) and any(f"{path}/".startswith(c + "/") or c.startswith(path + "/") for c in covered):
            out.append(f"{path} (a link)")
        elif path.startswith("src/") and path.count("/") == 1 and not (path == SOURCES and stat.S_ISDIR(mode)):
            out.append(f"{path} (in src beside {SOURCES})")
    return sorted(out)


def plugin_digest(folder: Union[str, Path]) -> str:
    """The SHA-256 that identifies the plugin in a folder: over the files of `plugin_files` in order, for each its
    path, a NUL, its length in bytes as a decimal number, a NUL and its bytes. PluginError when a file cannot be
    read."""
    h = hashlib.sha256()
    for path in plugin_files(folder):
        try:
            data = (Path(folder) / path).read_bytes()
        except OSError as e:
            raise PluginError(f"cannot read the plugin's file {path}: {e.strerror or e}") from None
        h.update(path.encode("utf-8", "surrogateescape") + b"\0" + str(len(data)).encode("ascii") + b"\0" + data)
    return h.hexdigest()


def check_plugin(config: Config) -> str:
    """The digest of the configured plugin folder, once it is the one the configuration names.

    PluginError unless the manifest names the plugin PLUGIN_NAME (the names
    of its server, tools and skill depend on it) and has no key outside
    MANIFEST_KEYS, the folder holds nothing that the digest leaves out
    (`uncovered`), and the digest is `plugin_sha256`. Without `plugin_sha256`
    the digest must be PLUGIN_SHA256 and the manifest must give the version
    PLUGIN_VERSION.
    """
    if config.plugin_dir is None:
        raise ConfigError("plugin_dir is not set in the configuration")
    manifest = Path(config.plugin_dir) / MANIFEST
    try:
        data = strictjson.loads(manifest.read_text(encoding="utf-8"))
    except OSError as e:
        raise PluginError(f"cannot read the plugin's manifest {manifest}: {e.strerror or e}") from None
    except ValueError as e:
        raise PluginError(f"the plugin's manifest {manifest} is not valid JSON ({e})") from None
    name, version = (data.get("name"), data.get("version")) if isinstance(data, dict) else (None, None)
    if name != PLUGIN_NAME:
        raise PluginError(f"{manifest} names the plugin {stream.safe_name(name)}, not {PLUGIN_NAME}")
    if config.plugin_sha256 is None and version != PLUGIN_VERSION:
        raise PluginError(f"{manifest} gives the version {stream.safe_name(version)}, not {PLUGIN_VERSION}")
    others = sorted(stream.safe_name(k, key=True) for k in data if k not in MANIFEST_KEYS)
    if others:
        raise PluginError(f"{manifest} has keys that could name more parts of the plugin: {', '.join(others)}")
    extra = uncovered(config.plugin_dir)
    if extra:
        raise PluginError(f"the plugin's folder {config.plugin_dir} holds what its digest does not show: "
                          + ", ".join(extra))
    found, wanted = plugin_digest(config.plugin_dir), config.plugin_sha256 or PLUGIN_SHA256
    if found != wanted:
        raise PluginError(f"the plugin in {config.plugin_dir} has the digest {found}, not {wanted}")
    return found
