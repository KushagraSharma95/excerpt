"""The agent's command line, its clean environment and its MCP configuration.

Pure functions: nothing here reads the process environment, a file or the
clock. No shell is involved anywhere, so an empty-string argument is a real
empty argv element. The command line follows a closed grammar: a command
prefix of one of two shapes, `-p <prompt>`, then flags of a fixed table, each
at most once; anything else is refused.
"""
from __future__ import annotations

import os
import re
from decimal import Decimal
from typing import Dict, List, Sequence

from .spec import INSTRUCTION_VARIANTS, INSTRUCTIONS, SERVER, TOOL_NAMES, Config

# Study settings passed to every agent process.
STUDY_ENV = (
    ("CLAUDE_CODE_DISABLE_CLAUDE_MDS", "1"),
    ("CLAUDE_CODE_DISABLE_AUTO_MEMORY", "1"),
    ("ENABLE_TOOL_SEARCH", "false"),  # UNVERIFIED value; intent: MCP tools loaded up front
    ("ENABLE_CLAUDEAI_MCP_SERVERS", "false"),  # UNVERIFIED name; intent: no account connectors
    ("MAX_MCP_OUTPUT_TOKENS", "1000000"),  # UNVERIFIED default; intent: a whole file fits in one result
    ("DISABLE_AUTOUPDATER", "1"),
)
TTL_VAR = "CLAUDE_CODE_PROMPT_CACHE_TTL"
SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
# Names that must never reach the agent: credentials, providers and settings that bypass the login.
FORBIDDEN_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_USE_", "CLAUDE_CODE_OAUTH", "AWS_", "GOOGLE_", "VERTEX",
                      "AZURE_")
FORBIDDEN_NAMES = ("CLAUDE_CONFIG_DIR", "CLAUDE_CODE_SIMPLE", "CLAUDE_CODE_SAFE_MODE",
                   "CLAUDE_CODE_PROVIDER_MANAGED_BY_HOST")
# Flags that must never appear anywhere in argv, with or without `=value`; `-c` and `-r`
# are the short forms of --continue and --resume. The grammar refuses them anyway; this
# list gives a clear message.
NEVER = ("--bare", "--dangerously-skip-permissions", "--allow-dangerously-skip-permissions", "--fallback-model",
         "--settings", "--add-dir", "--plugin-dir", "--agents", "--continue", "--resume", "-c", "-r",
         "--system-prompt", "--betas")
STAND_IN_FILE = "fake_claude.py"
STAND_IN_OPTION = "--fake-scenario"
VARIADIC = ("--tools", "--allowedTools", "--mcp-config")  # the agent reads several values after these
_DIGITS = re.compile(r"[0-9]+")
_DECIMAL = re.compile(r"[0-9]+(\.[0-9]+)?")


def _model(v: str) -> bool:
    return v != "" and not v.startswith("-")


def _allowed(v: str) -> bool:
    return sorted(v.split(",")) == sorted(TOOL_NAMES)


# Flags that take one value, with the test the value must pass and how to say it.
VALUE_FLAGS = {
    "--model": (_model, "a model id"),
    "--output-format": (lambda v: v == "stream-json", "stream-json"),
    "--tools": (lambda v: v == "", 'the empty string (no built-in tools)'),
    "--mcp-config": (os.path.isabs, "an absolute path"),
    "--allowedTools": (_allowed, f"exactly {','.join(TOOL_NAMES)}"),
    "--permission-mode": (lambda v: v == "dontAsk", "dontAsk"),
    "--append-system-prompt": (lambda v: v in INSTRUCTION_VARIANTS.values(), "the text of an instruction variant"),
    "--max-turns": (lambda v: bool(_DIGITS.fullmatch(v)) and int(v) > 0, "a positive integer"),
    "--max-budget-usd": (lambda v: bool(_DECIMAL.fullmatch(v)) and Decimal(v) > 0, "a positive plain decimal"),
    "--setting-sources": (lambda v: v == "", "the empty string"),
}
SWITCHES = ("--verbose", "--include-partial-messages", "--strict-mcp-config", "--no-session-persistence",
            "--disable-slash-commands", "--safe-mode")
ISOLATION = ("--setting-sources", "--safe-mode")  # at least one of the two
REQUIRED = tuple(f for f in tuple(VALUE_FLAGS) + SWITCHES if f not in ISOLATION)
ISOLATION_FLAGS = {"sources": ("--setting-sources", ""), "safe": ("--safe-mode",),
                   "both": ("--setting-sources", "", "--safe-mode")}


class CommandError(ValueError):
    """A command line or environment that the runner must not use."""


def forbidden_names(env: Dict[str, str]) -> List[str]:
    """The names in `env` that must never be passed to the agent, sorted.

    Names are compared in upper case, so a lower-case spelling is caught too.
    """
    return sorted(name for name in env
                  if name.upper().startswith(FORBIDDEN_PREFIXES) or name.upper() in FORBIDDEN_NAMES)


def clean_env(config: Config, home: str, user: str, tmpdir: str) -> Dict[str, str]:
    """The agent's whole environment, built from an allowlist.

    Exactly HOME, USER, LOGNAME, SHELL, TERM, TMPDIR, LANG, PATH and the study
    variables (plus the cache lifetime unless it is `default`). Nothing comes
    from the process environment except through the three arguments. Raises
    CommandError on an unusable argument or if a forbidden name got in.
    """
    for value, what in ((home, "home"), (user, "user"), (tmpdir, "tmpdir")):
        if not isinstance(value, str) or not value or "\0" in value:
            raise CommandError(f"{what} must be a non-empty string")
    for value, what in ((home, "home"), (tmpdir, "tmpdir")):
        if not os.path.isabs(value):
            raise CommandError(f"{what} must be an absolute path")
    agent_dir = os.path.dirname(config.claude_cmd[0])
    if ":" in agent_dir:
        raise CommandError("the directory of the agent's executable must not contain ':'")
    env = {"HOME": home, "USER": user, "LOGNAME": user, "SHELL": "/bin/sh", "TERM": "dumb", "TMPDIR": tmpdir,
           "LANG": "en_US.UTF-8", "PATH": f"{agent_dir}:{SYSTEM_PATH}"}
    env.update(STUDY_ENV)
    if config.cache_ttl != "default":
        env[TTL_VAR] = config.cache_ttl
    bad = forbidden_names(env)
    if bad:
        raise CommandError(f"the agent's environment would hold forbidden names: {', '.join(bad)}")
    return env


def check_prompt(prompt: object) -> None:
    """Raise CommandError unless the prompt is a non-empty string that cannot be read as a flag or path."""
    if not isinstance(prompt, str) or not prompt:
        raise CommandError("the prompt must be a non-empty string")
    if prompt.startswith(("-", "/")):
        raise CommandError("the prompt must not start with '-' or '/'")


def agent_kind(claude_cmd: Sequence[str]) -> str:
    """`claude` or `stand-in`, the kind of agent a command prefix starts.

    The prefix is either one absolute path (the agent itself) or exactly
    `[<absolute interpreter>, "-I", <absolute .../fake_claude.py>,
    "--fake-scenario", <absolute path>]`. Any other shape raises CommandError.
    """
    if not isinstance(claude_cmd, (list, tuple)) or \
            not all(isinstance(a, str) and a and "\0" not in a for a in claude_cmd):
        raise CommandError("the agent command must be a list of non-empty strings")
    c = list(claude_cmd)
    if len(c) == 1 and os.path.isabs(c[0]):
        return "claude"
    if len(c) == 5 and os.path.isabs(c[0]) and c[1] == "-I" and os.path.isabs(c[2]) \
            and os.path.basename(c[2]) == STAND_IN_FILE and c[3] == STAND_IN_OPTION and os.path.isabs(c[4]):
        return "stand-in"
    raise CommandError("the agent command must be one absolute path, or the stand-in's five elements "
                       f"[<interpreter>, -I, <.../{STAND_IN_FILE}>, {STAND_IN_OPTION}, <file>], all paths absolute")


def check_argv(argv: List[str]) -> None:
    """Raise CommandError unless argv is a command line the runner may start.

    argv is a command prefix accepted by `agent_kind`, then `-p <prompt>`, then
    flags of VALUE_FLAGS (each followed by an acceptable value) and SWITCHES,
    each at most once, in any order, and nothing else. Every flag of REQUIRED
    is present, and at least one of ISOLATION. No element is a flag of NEVER,
    alone or as `flag=value`.
    """
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise CommandError("argv must be a non-empty list of strings")
    if any("\0" in a for a in argv):
        raise CommandError("argv must not contain NUL characters")
    for a in argv:
        for flag in NEVER:
            if a == flag or a.startswith(flag + "="):
                raise CommandError(f"never-allowed flag {flag}")
    n = 1 if argv[1:2] == ["-p"] else 5
    agent_kind(argv[:n])
    if argv[n:n + 1] != ["-p"] or len(argv) < n + 2:
        raise CommandError("the command prefix must be followed by -p and the prompt")
    try:
        check_prompt(argv[n + 1])
    except CommandError as e:
        raise CommandError(f"the prompt must come directly after -p ({e})") from None
    seen = set()
    i = n + 2
    while i < len(argv):
        a = argv[i]
        name = a.split("=", 1)[0]
        if a not in VALUE_FLAGS and a not in SWITCHES:
            if "=" in a and (name in VALUE_FLAGS or name in SWITCHES):
                raise CommandError(f"{name} must be given as two arguments, not as {name}=...")
            raise CommandError(f"unknown argument {a[:40]!r}")
        if a in seen:
            raise CommandError(f"{a} appears more than once")
        seen.add(a)
        if a in VALUE_FLAGS:
            if i + 1 >= len(argv):
                raise CommandError(f"{a} has no value")
            test, wanted = VALUE_FLAGS[a]
            if not test(argv[i + 1]):
                raise CommandError(f"{a} must be {wanted}")
            i += 1
        i += 1
    for flag in REQUIRED:
        if flag not in seen:
            raise CommandError(f"the command line lacks {flag}")
    if not seen & set(ISOLATION):
        raise CommandError(f"the command line lacks {' or '.join(ISOLATION)}")


def budget_text(usd: float) -> str:
    """A positive amount as a plain decimal (never in exponent form)."""
    return format(Decimal(repr(float(usd))), "f")


def argv(config: Config, prompt: str, mcp_config_path: str, instructions: str = INSTRUCTIONS) -> List[str]:
    """The command line of one session, always checked by `check_argv`.

    The prompt must be non-empty and must not start with `-` or `/`, and
    `instructions` must be the text of one of `spec.INSTRUCTION_VARIANTS`
    (CommandError, a ValueError, otherwise).
    """
    check_prompt(prompt)
    if instructions not in INSTRUCTION_VARIANTS.values():
        raise CommandError(f"the instructions must be the text of one of the variants {sorted(INSTRUCTION_VARIANTS)}")
    out = list(config.claude_cmd) + [
        "-p", prompt,
        "--model", config.model,
        "--output-format", "stream-json",
        "--verbose",
        "--include-partial-messages",
        "--tools", "",
        "--mcp-config", str(mcp_config_path),
        "--strict-mcp-config",
        "--allowedTools", ",".join(TOOL_NAMES),
        "--permission-mode", "dontAsk",
        "--append-system-prompt", instructions,
        "--max-turns", str(config.max_turns),
        "--max-budget-usd", budget_text(config.max_budget_usd),
        "--no-session-persistence",
        "--disable-slash-commands",
    ]
    out += list(ISOLATION_FLAGS[config.isolation])
    check_argv(out)
    return out


def mcp_config(config: Config, serve_script: str, session_file: str) -> dict:
    """The MCP configuration that starts the workspace server isolated (`-I`), writing no bytecode (`-B`),
    with no extra environment."""
    args = list(config.python_cmd[1:]) + ["-I", "-B", str(serve_script), "--session", str(session_file)]
    return {"mcpServers": {SERVER: {"type": "stdio", "command": config.python_cmd[0], "args": args, "env": {}}}}


def auth_argv(config: Config) -> List[str]:
    """`<agent> auth status`; CommandError when the prefix has neither shape of `agent_kind`."""
    agent_kind(config.claude_cmd)
    return list(config.claude_cmd) + ["auth", "status"]


def version_argv(config: Config) -> List[str]:
    """`<agent> --version`; CommandError when the prefix has neither shape of `agent_kind`."""
    agent_kind(config.claude_cmd)
    return list(config.claude_cmd) + ["--version"]
