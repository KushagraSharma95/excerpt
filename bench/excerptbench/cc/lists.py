"""The lists file of protocol cc-2: what the agent shows at the start of a session in each arm.

`cc lists` writes the file (`installed.make_lists` runs the agent for it),
and every run of a cc-2 plan is given one. In place of the names that cc-1
tolerates, the guard then holds each session against its arm's lists: a tool,
a plugin or a server that they do not name stops the run. The names must
therefore be fit to be held against: `problems` says what an arm must show
and what it must not, and a file with a problem is refused.

Built-in tools and plugins of the agent and the arm's own names stand in the
file in full, since they are part of the agent's and the plugin's code. Any
other name goes through `stream.safe_name` and is a problem.

Nothing here starts a process; only `load` reads a file.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..files import InputError
from . import arms, stream, strictjson
from .spec import ARMS_2, KEPT_OUT_TOOLS, PROTOCOL_2, Config, canonical

AGENTS = ("claude", "stand-in")
KEYS = ("protocol", "agent", "version", "model", "arms", "problems")
NAMES = ("tools", "plugins", "servers")  # sorted lists of names
COUNTS = ("skills", "slash_commands", "agents")  # how many the init line lists, or null when it lists none
DIGEST = "names_sha256"  # `stream.names_digest`: the names of COUNTS as one hash; a session that differs gets a flag
_SHA256 = re.compile(r"[0-9a-f]{64}")


class ListsError(InputError):
    """A lists file is malformed, or it does not fit the run."""


# ---------------------------------------------------------------- the lists of one arm

def block(init: Dict[str, Any]) -> Dict[str, Any]:
    """The lists of one arm, from the parser's record of an init line (made with `stream.shown`)."""
    names = {"tools": init["tools"], "plugins": init["plugins"], "servers": [s["name"] for s in init["mcp_servers"]]}
    return {**{k: sorted(set(v)) for k, v in names.items()}, **{k: init[k] for k in COUNTS},
            DIGEST: init[DIGEST]}


def names_sha256(listed: Dict[str, Any]) -> str:
    """The SHA-256 of the names in an arm's lists (the canonical JSON of its NAMES), to tell whether two sessions
    showed the same."""
    return hashlib.sha256(canonical({k: listed[k] for k in NAMES}).encode("utf-8")).hexdigest()


def problems(config: Config, name: str, listed: Dict[str, Any]) -> List[str]:
    """Why no run may use the lists of an arm; nothing when it may.

    The arm's own tools, server and plugin must be there, and beside them
    only parts of the agent: built-in tools and built-in plugins, but no
    server. The arms of the study and `plugin-only` switch the built-in tools
    off, so there only the configuration's `tolerated_tools` may still be
    listed, as in cc-1. The arms of `arms.DEFAULT_FAMILY` tell the agent to
    leave out the tools of KEPT_OUT_TOOLS; one that they list all the same is
    named under a heading of its own. In the other arms it is a tool like any
    other that is neither the arm's own nor built in.
    """
    arm = arms.get(name)
    kept_out = KEPT_OUT_TOOLS if arm.family == arms.DEFAULT_FAMILY else ()
    others = [t for t in listed["tools"] if t not in arm.tools + kept_out]
    off = arm.family != arms.DEFAULT_FAMILY
    found = [
        ("does not list its own tools", [t for t in arm.tools if t not in listed["tools"]]),
        ("lists tools that its command line keeps out", [t for t in listed["tools"] if t in kept_out]),
        ("lists tools that are neither its own nor built in", [t for t in others if not stream.built_in_tool(t)]),
        ("lists built-in tools although they are switched off",
         [t for t in others if off and stream.built_in_tool(t) and t not in config.tolerated_tools]),
        ("does not list its own server", [s for s in (arm.server,) if s is not None and s not in listed["servers"]]),
        ("lists servers other than its own", [s for s in listed["servers"] if s != arm.server]),
        ("does not list its own plugin", [p for p in arm.plugins if p not in listed["plugins"]]),
        ("lists plugins that are neither its own nor built in",
         [p for p in listed["plugins"] if p not in arm.plugins and not stream.built_in_plugin(p)]),
    ]
    return [f"{name}: {what}: {', '.join(sorted(names))}" for what, names in found if names]


def server_problems(name: str, init: Dict[str, Any]) -> List[str]:
    """Why an arm's own server is of no use, from the parser's record of an init line."""
    server = arms.get(name).server
    out = [f"{name}: the agent refused its server {server}: {e['type']}" for e in init["mcp_server_errors"]
           if server is not None and e["name"] == server]
    return out + [f"{name}: its server {server} is not connected: {s['status']}" for s in init["mcp_servers"]
                  if s["name"] == server and s["status"] != "connected"]


# ---------------------------------------------------------------- the file

def dumps(data: Dict[str, Any]) -> str:
    """The text of a lists file: indented ASCII JSON with a final newline."""
    return json.dumps(data, indent=1, ensure_ascii=True) + "\n"


def _names(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(x, str) for x in value) and value == sorted(set(value))


def _count(value: object) -> bool:
    return value is None or (isinstance(value, int) and not isinstance(value, bool) and value >= 0)


def _shape_problem(data: object) -> str:
    """What is wrong with the shape of a lists file's content; "" when nothing is."""
    if not isinstance(data, dict) or sorted(data) != sorted(KEYS):
        return f"it must be an object with the keys {list(KEYS)}"
    if data["protocol"] != PROTOCOL_2:
        return f"its protocol must be {PROTOCOL_2}"
    if data["agent"] not in AGENTS or not all(isinstance(data[k], str) and data[k] for k in ("version", "model")):
        return f"agent must be one of {list(AGENTS)}, version and model must be names"
    if not isinstance(data["problems"], list) or not all(isinstance(p, str) for p in data["problems"]):
        return "problems must be a list of texts"
    if not isinstance(data["arms"], dict):
        return "arms must be an object"
    for name, listed in data["arms"].items():
        if name not in ARMS_2:
            return f"arms may hold only {list(ARMS_2)}"
        if not isinstance(listed, dict) or sorted(listed) != sorted(NAMES + COUNTS + (DIGEST,)) \
                or not all(_names(listed[k]) for k in NAMES) or not all(_count(listed[k]) for k in COUNTS) \
                or not (isinstance(listed[DIGEST], str) and _SHA256.fullmatch(listed[DIGEST])):
            return (f"the arm {name} must have the keys {list(NAMES + COUNTS + (DIGEST,))}: sorted lists of names, "
                    "numbers or null, and a SHA-256")
    return ""


def load(path: Path) -> Tuple[Dict[str, Any], str]:
    """(the content of a lists file, the SHA-256 of its bytes); ListsError when it cannot be read or does not have the
    shape that `cc lists` writes."""
    try:
        raw = Path(path).read_bytes()
        data = strictjson.loads(raw.decode("utf-8"))
    except OSError as e:
        raise ListsError(f"cannot read the lists {path}: {e.strerror or e}") from None
    except ValueError as e:
        raise ListsError(f"the lists {path} are not valid JSON ({e})") from None
    wrong = _shape_problem(data)
    if wrong:
        raise ListsError(f"{path} is no lists file: {wrong}")
    return data, hashlib.sha256(raw).hexdigest()


def check(data: Dict[str, Any], config: Config, names: Sequence[str], agent: str) -> None:
    """ListsError unless a run of these arms with this kind of agent may use the lists: they were made with it and
    with the configured model, name every arm, and have no problem, neither one noted in the file nor one that
    `problems` finds in it again."""
    if data["agent"] != agent:
        raise ListsError(f"the lists were made with the agent {data['agent']}, this run uses {agent}")
    if data["model"] != config.model:
        raise ListsError(f"the lists were made with the model {data['model']}, this run uses {config.model}")
    missing = [n for n in names if n not in data["arms"]]
    if missing:
        raise ListsError(f"the lists do not cover the arms {', '.join(missing)}")
    found = data["problems"] + [p for n in data["arms"] for p in problems(config, n, data["arms"][n])]
    if found:
        raise ListsError(f"the lists have problems: {'; '.join(dict.fromkeys(found))}")


def version_problem(data: Dict[str, Any], version: str) -> Optional[str]:
    """Why a run with this version of the agent may not use the lists; None when they were made with it."""
    if data["version"] == version:
        return None
    return (f"the lists were made with version {data['version']} of the agent, this run uses {version}; make them "
            "again with cc lists")
