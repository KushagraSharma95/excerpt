"""Preflight checks before any session: the agent's version, a subscription login, the directories.

The money rule: the person running the study must never be billed, so the
agent may only run on a subscription login. `claude auth status` prints JSON
with `authMethod`, `loggedIn`, `apiProvider`, `subscriptionType` and
`planTier` (key names seen with agent version 2.1.326), next to identifying
fields that are never returned, stored or printed: `read_auth` keeps the
five fields it reports and drops the rest of the output.
"""
from __future__ import annotations

import json
import os
import pwd
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import command, stream
from .spec import INSTRUCTION_VARIANTS, INSTRUCTIONS, Config

AUTH_TIMEOUT_S = 30
AUTH_METHODS = ("none", "claude.ai", "oauth_token", "api_key", "api_key_helper", "third_party")
IGNORED_IN_SESSION_CWD = (".DS_Store",)  # left by a file browser; does not count against "empty"
_VERSION = re.compile(r"^\s*(\d+(?:\.\d+)+)\b")


class GuardError(Exception):
    """A check before or between sessions failed; no session may start."""


class NotSubscription(GuardError):
    """The agent is not on a subscription login."""


@dataclass(frozen=True)
class AuthInfo:
    """The only fields of `claude auth status` that the runner keeps."""

    logged_in: bool
    auth_method: Optional[str]
    api_provider: Optional[str]
    subscription_type: Optional[str]
    plan_tier: Optional[str] = None  # information only; no check depends on it


def host_env(environ: Optional[Dict[str, str]] = None) -> Tuple[str, str, str]:
    """(home, user, tmpdir) for the agent's environment, from the runner's own environment.

    HOME is required; the user comes from USER or LOGNAME, else from the
    password database (CommandError when the user id has no entry there);
    TMPDIR falls back to /tmp.
    """
    env = os.environ if environ is None else environ
    home = env.get("HOME") or ""
    if not os.path.isabs(home):
        raise GuardError("HOME is not set to an absolute path; the agent needs it to find its login")
    user = env.get("USER") or env.get("LOGNAME")
    if not user:
        try:
            user = pwd.getpwuid(os.getuid()).pw_name
        except KeyError:
            raise command.CommandError(f"user id {os.getuid()} has no entry in the password database and USER and "
                                       "LOGNAME are unset; set USER to run the agent") from None
    return home, user, env.get("TMPDIR") or "/tmp"


def _run(run: Callable[..., Any], argv: list, env: Dict[str, str], cwd: str, what: str) -> Any:
    try:
        return run(argv, env=env, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                   encoding="utf-8", errors="replace", timeout=AUTH_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        raise GuardError(f"{what} did not finish within {AUTH_TIMEOUT_S} s") from None
    except OSError as e:
        raise GuardError(f"{what} could not be started: {e.strerror or type(e).__name__}") from None


def read_auth(config: Config, env: Dict[str, str], run: Callable[..., Any] = subprocess.run) -> AuthInfo:
    """Run `claude auth status` in the clean environment and keep five fields of its JSON.

    Never returns or logs the raw output. Output that is not a JSON object
    gives AuthInfo(False, "unparsable", None, None). The documented exit
    code decides the login (0 logged in, 1 not); a `loggedIn` field that
    is present and not true also means not logged in.
    """
    done = _run(run, command.auth_argv(config), env, config.session_cwd, "claude auth status")
    try:
        data = json.loads(done.stdout or "")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return AuthInfo(False, "unparsable", None, None)

    def text(key: str) -> Optional[str]:
        value = data.get(key)
        return value if isinstance(value, str) else None

    logged_in = done.returncode == 0 and data.get("loggedIn", True) is True
    provider = data.get("apiProvider")
    if provider is not None and not isinstance(provider, str):
        provider = "<unreadable>"  # present but not a name: refused, never read as missing
    return AuthInfo(logged_in, text("authMethod"), provider, text("subscriptionType"), text("planTier"))


def require_subscription(info: AuthInfo) -> None:
    """Raise NotSubscription unless the login is a subscription login on the vendor's own API.

    Required: logged in, authMethod `claude.ai`, apiProvider missing or
    `firstParty`, and a plan (subscriptionType) that is a non-empty string
    other than `none`. Messages never hold identifying fields.
    """
    if info.auth_method == "unparsable":
        raise NotSubscription("could not read the output of `claude auth status` as JSON")
    if info.logged_in is not True:
        raise NotSubscription("the agent is not logged in; log in with a subscription account first")
    if info.auth_method != "claude.ai":
        shown = repr(info.auth_method) if info.auth_method in AUTH_METHODS else "an unknown method"
        raise NotSubscription(f"the agent's login method is {shown}, not a subscription login ('claude.ai'); "
                              "a key, a token or another provider could be billed")
    if info.api_provider not in (None, "firstParty"):
        raise NotSubscription("the agent's API provider is not the vendor's own ('firstParty')")
    if info.subscription_type is None:
        raise NotSubscription("the plan could not be confirmed: `claude auth status` gave no subscriptionType")
    if not info.subscription_type or info.subscription_type == "none":
        raise NotSubscription("the login has no subscription plan")


def read_version(config: Config, env: Dict[str, str], run: Callable[..., Any] = subprocess.run) -> str:
    """The agent's version number from `claude --version` (for example `2.1.326`)."""
    done = _run(run, command.version_argv(config), env, config.session_cwd, "claude --version")
    m = _VERSION.match(done.stdout or "")
    if done.returncode != 0 or m is None:
        raise GuardError("`claude --version` printed no version number")
    return m.group(1)


def ensure_session_cwd(path: str) -> None:
    """Create the session directory when it is missing (it must be absolute)."""
    if not isinstance(path, str) or not os.path.isabs(path):
        raise GuardError("session_cwd must be an absolute path")
    try:
        os.makedirs(path, exist_ok=True)
    except OSError as e:
        raise GuardError(f"cannot create session_cwd {path}: {e.strerror or e}") from None


def git_holder(path: str) -> Optional[Path]:
    """The first of a directory and its parents (links resolved) that holds a `.git` entry; None when none does."""
    real = Path(path).resolve()
    return next((d for d in [real] + list(real.parents) if os.path.lexists(d / ".git")), None)


def check_session_cwd(path: str) -> List[str]:
    """Raise GuardError unless the session directory is absolute, exists, is empty and is outside git.

    Entries of IGNORED_IN_SESSION_CWD do not count against "empty"; the ones
    present are returned. Neither the directory nor any of its parents
    (after resolving links) may hold a `.git` entry; the error names the one
    that does.
    """
    if not isinstance(path, str) or not os.path.isabs(path):
        raise GuardError("session_cwd must be an absolute path")
    if not os.path.isdir(path):
        raise GuardError(f"session_cwd {path} does not exist or is not a directory")
    entries = os.listdir(path)
    if any(e not in IGNORED_IN_SESSION_CWD for e in entries):
        raise GuardError(f"session_cwd {path} is not empty")
    holder = git_holder(path)
    if holder is not None:
        raise GuardError(f"{holder} holds a .git entry; the session directory must be outside every git checkout")
    return sorted(entries)


def session_argv_template(config: Config, instructions: str = INSTRUCTIONS) -> list:
    """The argv of a session with the prompt shown as `<prompt>` and the instructions, whichever variant of
    `spec.INSTRUCTION_VARIANTS` they are, as `<instructions>`."""
    out = command.argv(config, "<prompt>", "/<session dir>/mcp.json", instructions)
    return ["<instructions>" if a in INSTRUCTION_VARIANTS.values() else a for a in out]


def _env(config: Config) -> Dict[str, str]:
    """The agent's clean environment; GuardError when it cannot be built or holds a forbidden name."""
    try:
        env = command.clean_env(config, *host_env())
    except command.CommandError as e:
        raise GuardError(str(e)) from None
    bad = command.forbidden_names(env)
    if bad:
        raise GuardError(f"forbidden names in the agent's environment: {', '.join(bad)}")
    return env


def preflight(config: Config, run: Callable[..., Any] = subprocess.run) -> Dict[str, Any]:
    """Every check before a run; returns a dict that is safe to print and to journal.

    Builds the clean environment, checks it for forbidden names, checks the
    session directory, reads the version, and requires a subscription login.
    The dict holds the kind of agent (`claude` or `stand-in`), the version,
    the five login fields (names through `stream.safe_name`), the
    environment's variable names (not their values), the ignored entries of
    the session directory and the argv template of a session.
    """
    try:
        kind = command.agent_kind(config.claude_cmd)
    except command.CommandError as e:
        raise GuardError(str(e)) from None
    env = _env(config)
    ignored = check_session_cwd(config.session_cwd)
    version = read_version(config, env, run)
    info = read_auth(config, env, run)
    require_subscription(info)
    auth = {k: stream.safe_name(v) if isinstance(v, str) else v for k, v in asdict(info).items()}
    return {"agent": kind, "version": version, "auth": auth, "env_names": sorted(env),
            "session_cwd_ignored": ignored, "argv": session_argv_template(config)}


def auth_keys(config: Config, run: Callable[..., Any] = subprocess.run) -> List[List[str]]:
    """The key names of the JSON object that `claude auth status` prints, sorted, each with the type of its
    value (str, int, float, bool, null, list, object); never a value. Names go through `stream.safe_name` (as keys);
    output that is not a JSON object gives an empty list."""
    done = _run(run, command.auth_argv(config), _env(config), config.session_cwd, "claude auth status")
    try:
        data = json.loads(done.stdout or "")
    except ValueError:
        data = None
    if not isinstance(data, dict):
        return []
    return [[stream.safe_name(k, key=True), stream.json_type(v)] for k, v in sorted(data.items())]
