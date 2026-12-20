"""The tools of a live session: three families, four arms, one file per session.

Every result is a plain string; a wrong path, an unknown tool or a malformed
input gives an error result. The `nodes` and `index` arms deliver through the
excerpt engine with a per-session `known` set, as the plugin's server does.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set

from excerpt import mcp_server, resolver

from .. import tokens
from ..readers import Prepared
from .spec import FAMILIES

GREP_MAX_MATCHES = 40
GREP_LINE_CHARS = 300
MAX_PATTERN_CHARS = 1000
NODES_K = 4
BUDGET_ERROR = "Tool budget used up. Answer now with what you have."
NOTHING_LEFT = "[nothing left: the whole file has been delivered]"
NO_MATCH = "[no section matched the query]"

_PATH = {"type": "string", "description": "Path of the file, as given in the request."}

READ_TOOLS = [
    {
        "name": "read_file",
        "description": (
            "Read a file from the workspace. Small files are returned whole. For larger files "
            "the tool may return only the sections most relevant to your query. The first line "
            "of the result says whether you got the whole file or selected sections."),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "query": {"type": "string",
                          "description": "What you are looking for, in a few words or a sentence."},
            },
            "required": ["path", "query"],
        },
    },
    {
        "name": "read_more",
        "description": "Return the sections of a file that earlier read_file calls in this session "
                       "did not deliver.",
        "input_schema": {
            "type": "object",
            "properties": {"path": _PATH},
            "required": ["path"],
        },
    },
]

GREP_TOOLS = [
    {
        "name": "grep",
        "description": (
            "Search the lines of a file for a regular expression, ignoring case. The first line "
            "of the result gives the number of lines in the file and of matching lines; then up "
            f"to {GREP_MAX_MATCHES} matching lines follow as `<line number>: <line>`, each cut at "
            f"{GREP_LINE_CHARS} characters. An invalid expression is searched as plain text."),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "pattern": {"type": "string", "description": "The regular expression to search for."},
            },
            "required": ["path", "pattern"],
        },
    },
    {
        "name": "read_lines",
        "description": (
            "Return lines start to end of a file (1-based, inclusive; the range is clamped to "
            "the file). The first line of the result gives the range returned and the number "
            "of lines in the file."),
        "input_schema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "start": {"type": "integer", "description": "First line to return (1-based)."},
                "end": {"type": "integer", "description": "Last line to return (inclusive)."},
            },
            "required": ["path", "start", "end"],
        },
    },
]


def _plugin_tool(name: str) -> dict:
    """A tool of the plugin's server, unchanged except for the schema key the Messages API uses."""
    for t in mcp_server.TOOLS:
        if t["name"] == name:
            return {"name": t["name"], "description": t["description"],
                    "input_schema": copy.deepcopy(t["inputSchema"])}
    raise KeyError(name)


INDEX_TOOLS = [_plugin_tool("excerpt_index"), _plugin_tool("excerpt_resolve")]
TOOLS: Dict[str, List[dict]] = {"read": READ_TOOLS, "grep": GREP_TOOLS, "index": INDEX_TOOLS}


def tools_for(family: str) -> List[dict]:
    """A fresh copy of a family's tool definitions, in their fixed order."""
    return copy.deepcopy(TOOLS[family])


@dataclass
class Result:
    text: str
    error: bool = False
    meta: Dict[str, object] = field(default_factory=dict)


class BadInput(Exception):
    """A tool input that cannot be used; the message goes to the model."""


def file_lines(markdown: str) -> List[str]:
    """The lines of a file as `grep` and `read_lines` number them (no empty last line)."""
    lines = markdown.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


class Workspace:
    """One session's workspace: one file read through one arm's tools.

    `known` holds the section ids delivered so far (nodes and index arms).
    `results` keeps every result in order with the phase it belonged to.
    """

    def __init__(self, arm: str, path: str, prepared: Prepared):
        if arm not in FAMILIES:
            raise ValueError(f"unknown arm {arm!r}")
        self.arm = arm
        self.family = FAMILIES[arm]
        self.path = path
        self.prepared = prepared
        self.markdown = prepared.doc.markdown
        self.parsed = prepared.parsed
        self.known: Set[str] = set()
        self.whole_delivered = False  # whole arm: the file has been delivered once
        self._lines: Optional[List[str]] = None
        self.names = [t["name"] for t in TOOLS[self.family]]

    # -- dispatch

    def call(self, name: object, args: object) -> Result:
        """Run one tool call. Never raises for bad model input; returns an error result."""
        if not isinstance(name, str) or name not in self.names:
            return Result(f"Unknown tool: {name}. The available tools are "
                          f"{', '.join(self.names)}.", True, {"reason": "unknown tool"})
        try:
            if not isinstance(args, dict):
                raise BadInput("the input must be a JSON object")
            self._check_path(args.get("path"))
            return getattr(self, "_" + name)(args)
        except BadInput as e:
            return Result(f"Invalid input for {name}: {e}", True, {"reason": "bad input"})
        except _WrongPath as e:
            return Result(str(e), True, {"reason": "wrong path"})

    def _check_path(self, value: object) -> None:
        if not isinstance(value, str):
            raise BadInput("path must be a string")
        given = value.strip()
        while given.startswith("./"):
            given = given[2:]
        given = given.lstrip("/")
        if given != self.path:
            raise _WrongPath(f"No such file: {value}. The only file in the workspace is {self.path}.")

    @staticmethod
    def _text(args: dict, key: str) -> str:
        value = args.get(key)
        if not isinstance(value, str):
            raise BadInput(f"{key} must be a string")
        return value

    @staticmethod
    def _int(args: dict, key: str) -> int:
        value = args.get(key)
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if isinstance(value, bool) or not isinstance(value, int):
            raise BadInput(f"{key} must be an integer")
        return value

    # -- read family

    def _read_file(self, args: dict) -> Result:
        query = self._text(args, "query")
        if self.arm == "whole":
            self.whole_delivered = True
            return Result(f"[whole file: {self.path}]\n{self.markdown}", meta={"whole": True})
        d = resolver.search(self.parsed, query, k=NODES_K, known=self.known)
        meta = {"delivered": list(d.delivered), "stubbed": list(d.stubbed), "missing": list(d.missing)}
        if d.reason == "no match":
            return Result(f"{NO_MATCH}\n{d.text}", meta={**meta, "no_match": True, "whole": False})
        n = len(self.parsed.view(None))
        if self._all_known():
            return Result(f"[whole file: {self.path}]\n{d.text}", meta={**meta, "whole": True})
        head = (f"[selected sections: {len(d.delivered)} of {n}, chosen by your query. Call "
                "read_more for the rest of the file, or read_file with another query.]")
        return Result(f"{head}\n{d.text}", meta={**meta, "whole": False, "sections": n})

    def _read_more(self, args: dict) -> Result:
        if self.arm == "whole":
            if self.whole_delivered:
                return Result(NOTHING_LEFT, meta={"whole": True, "delivered": []})
            self.whole_delivered = True  # read_more before any read_file: the whole file is the rest
            return Result(f"[whole file: {self.path}]\n{self.markdown}", meta={"whole": True})
        ids = [n.id for n in self.parsed.view(None) if n.id not in self.known]
        if not ids:
            return Result(NOTHING_LEFT, meta={"whole": True, "delivered": []})
        d = resolver.resolve_context(self.parsed, ids, depth=0, known=self.known)
        return Result(f"[rest of file: {len(d.delivered)} sections]\n{d.text}",
                      meta={"whole": False, "delivered": list(d.delivered),
                            "stubbed": list(d.stubbed), "missing": list(d.missing)})

    def _all_known(self) -> bool:
        return all(n.id in self.known for n in self.parsed.view(None))

    # -- grep family

    @property
    def lines(self) -> List[str]:
        if self._lines is None:
            self._lines = file_lines(self.markdown)
        return self._lines

    def _grep(self, args: dict) -> Result:
        pattern = self._text(args, "pattern")
        if len(pattern) > MAX_PATTERN_CHARS:
            raise BadInput(f"pattern is longer than {MAX_PATTERN_CHARS} characters")
        literal = False
        try:
            rx = re.compile(pattern, re.IGNORECASE)
        except (re.error, RecursionError, OverflowError):
            rx, literal = re.compile(re.escape(pattern), re.IGNORECASE), True
        hits = [i for i, line in enumerate(self.lines, 1) if rx.search(line)]
        shown = hits[:GREP_MAX_MATCHES]
        out = [f"[{self.path}: {len(self.lines)} lines, {len(hits)} matching]"]
        out += [f"{i}: {self.lines[i - 1][:GREP_LINE_CHARS]}" for i in shown]
        if len(hits) > len(shown):
            out.append(f"[{len(hits) - len(shown)} more matches not shown]")
        return Result("\n".join(out), meta={"matches": len(hits), "shown": len(shown),
                                            "literal": literal, "lines": len(self.lines)})

    def _read_lines(self, args: dict) -> Result:
        start, end = self._int(args, "start"), self._int(args, "end")
        n = len(self.lines)
        a, b = max(1, start), min(n, end)
        if a > b:
            raise BadInput(f"lines {start} to {end} hold no line of a file of {n} lines")
        body = "\n".join(self.lines[a - 1:b])
        return Result(f"[lines {a}-{b} of {n}]\n{body}", meta={"start": a, "end": b, "lines": n})

    # -- index family: as excerpt.mcp_server.Server.call, with this session's known set

    def _excerpt_index(self, args: dict) -> Result:
        query = args.get("query") or None
        if query is not None and not isinstance(query, str):
            raise BadInput("query must be a string")
        text = resolver.search_index(self.parsed, query, None) or "(no visible nodes)"
        rows = text.split("\n") if text != "(no visible nodes)" else []
        return Result(text, meta={"rows": len(rows), "starred": [r.split("|")[0] for r in rows
                                                                 if r.endswith("|*")]})

    def _excerpt_resolve(self, args: dict) -> Result:
        ids = args.get("ids")
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise BadInput("ids must be a list of strings")
        query = args.get("query") or None
        if query is not None and not isinstance(query, str):
            raise BadInput("query must be a string")
        depth = args.get("depth")
        level = args.get("level") or "full"
        try:
            depth = resolver.DEFAULT_DEPTH if depth is None else int(depth)
            d = resolver.resolve_context(self.parsed, ids, None, depth, query, level=level,
                                         known=self.known)
        except (TypeError, ValueError, KeyError) as e:
            raise BadInput(str(e)) from None
        return Result(d.text or "(nothing to deliver)",
                      meta={"delivered": list(d.delivered), "stubbed": list(d.stubbed),
                            "missing": list(d.missing)})


class _WrongPath(Exception):
    pass


def result_tokens(text: str) -> int:
    return tokens.count(text)
