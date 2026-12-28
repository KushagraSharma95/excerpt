"""What a session received of the question's file, measured on the text of its tool results (protocol cc-2).

The study's tool server keeps a log of what it delivers; the agent's built-in
tools and the plugin do not. So every arm is measured the same way: the
running text of the file is cut into lines, and a line counts as received
when a tool result holds it. Texts are compared in the canonical form of
`datasets.canon`, on word boundaries, so white space, punctuation, line
numbers and the marks of a search tool make no difference; a line that was
cut in the middle is not received.

Pure functions: no file, no clock, no process. What goes in (`Call`) holds
text of the session and stays in memory. What comes out of `measure` holds
numbers, booleans, names of tools that the session lists, and words of a
closed vocabulary (among them the names of `spec.KNOWN_CALLS`), never text of
the file, of an input or of a result.
"""
from __future__ import annotations

import re
import shlex
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Set

from .. import datasets, tokens
from . import stream
from .spec import PLUGIN_NAME, PLUGIN_SKILL, PLUGIN_TOOL_PREFIX, SUBAGENT_TOOLS, TOOL_NAMES

UNLISTED_KIND = "unlisted"  # the kind of a call of a tool that the session does not list; it has no detail
READ_WORDS = 8  # a result is a read when it holds a line of at least this many words
WHOLE_SHARE = 0.99  # the share of the file from which on it counts as received whole
# Marks of a result that only points to a saved file, because the text itself was too long.
POINTER_MARKS = ("<persisted-output>", "Output too large", "exceeds maximum allowed tokens", "has been saved to")
DENIED_START, DENIED_PART = "Permission to use ", "has been denied"
# The shell commands that `detail` names; any other is "other".
COMMANDS = frozenset(("cat", "head", "tail", "grep", "egrep", "fgrep", "rg", "sed", "awk", "wc", "ls", "find", "less",
                      "more", "nl", "cut", "sort", "uniq", "tr", "file", "stat", "python", "python3", "echo", "pwd",
                      "cd", "test"))
PART_KEYS = ("offset", "limit", "pages")  # an input of `Read` with one of them asks for a part of the file
# The entries of a call in `measure`'s list `calls`, in order.
CALL_FIELDS = ("tool", "kind", "detail", "error", "denied", "pointer", "chars", "tokens", "read", "share")
_NUMBERED = re.compile(r"^ *[0-9]+[\t\u2192]", re.M)  # what `Read` puts before a line: its number, a tab or an arrow
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


@dataclass(frozen=True)
class Call:
    """One tool call of the main loop with its result."""

    name: Optional[str]  # the listed tool's name; the name that the model gave when the session lists no such tool
    input: Any  # the call's arguments
    text: Optional[str]  # the result's text; None when no result came back
    error: bool = False  # the result's `is_error`
    listed: bool = True  # whether the session's init line lists the tool


@dataclass(frozen=True)
class Line:
    """One line of the file's running text."""

    canon: str
    words: int
    tokens: int


def calls_of(parsed: stream.Parsed) -> List[Call]:
    """The main loop's tool calls in order, each with the first result that carries its id. A result whose call the
    stream did not show is left out. A name that is an alias of a listed tool becomes the listed name."""
    results: Dict[str, Any] = {}
    for result, text in zip(parsed.tool_results, parsed.result_texts):
        if result["tool_use_id"] is not None:
            results.setdefault(result["tool_use_id"], (text, result["is_error"]))
    out = []
    for use in parsed.tool_uses:
        text, error = results.get(use["id"], (None, False)) if isinstance(use["id"], str) else (None, False)
        listed = stream.listed_name(use["name"], parsed.listed)
        out.append(Call(use["name"] if listed is None else listed, use["input"], text, error, listed is not None))
    return out


# ---------------------------------------------------------------- lines, and which of them a text holds

def lines_of(markdown: str) -> List[Line]:
    """The lines of a document that count: not blank, not starting with `#`, and with at least one word."""
    out = []
    for line in markdown.split("\n"):
        canon = datasets.canon(line)
        if canon and not line.startswith("#"):
            out.append(Line(canon, len(canon.split()), tokens.count(line)))
    return out


def found(lines: Sequence[Line], text: str) -> Set[int]:
    """The positions of the lines that a text holds in full."""
    hay = f" {datasets.canon(text)} "
    return {i for i, line in enumerate(lines) if f" {line.canon} " in hay}


def share(lines: Sequence[Line], positions: Set[int]) -> Optional[float]:
    """The tokens of the lines at these positions over the tokens of all lines; None for a file without lines."""
    total = sum(line.tokens for line in lines)
    return sum(lines[i].tokens for i in positions) / total if total else None


def judgement(item: Optional[datasets.Item], text: str) -> Optional[Dict[str, Any]]:
    """`datasets.judge` of a text as a dict; None for a question without evidence to judge by."""
    if item is None:
        return None
    j = datasets.judge(item, text)
    return {"hit": j.hit, "strict": j.strict, "any": j.any, "coverage": j.coverage}


# ---------------------------------------------------------------- one call

def kind(name: Optional[str]) -> str:
    """`study` for the two tools of the study's server, `plugin` for the plugin's, `builtin` for any other."""
    if name in TOOL_NAMES:
        return "study"
    return "plugin" if isinstance(name, str) and name.startswith(PLUGIN_TOOL_PREFIX) else "builtin"


def short_name(name: Optional[str], listed: bool = True) -> str:
    """A tool's name as records show it: a plugin tool without PLUGIN_TOOL_PREFIX, any other in full. The name of a
    tool that the session does not list is the model's own and goes through `stream.called_name`."""
    shown = name if listed else stream.called_name(name)
    short = shown[len(PLUGIN_TOOL_PREFIX):] if shown and kind(shown) == "plugin" else shown
    return stream.tool_name(short, TOOL_NAMES) if listed else short


def command_word(command: object) -> Optional[str]:
    """The base name of the first command word of a shell command, or None when there is none to read. Comments and
    variable assignments before the command are passed over."""
    if not isinstance(command, str):
        return None
    words = shlex.shlex(command, posix=True, punctuation_chars=True)
    words.whitespace_split = True
    try:
        word = next((w for w in words if not _ASSIGNMENT.match(w)), None)
    except ValueError:  # a quotation that never ends
        return None
    return None if word is None else word.rsplit("/", 1)[-1]


def detail(name: Optional[str], arguments: object) -> Optional[str]:
    """One word on what a call asked for, from a closed vocabulary.

    `Bash`: the first command word if it is one of COMMANDS, else `other`.
    `Read`: `part` when it gives an offset, a limit or pages, else `full`.
    `Skill` and `ToolSearch`: `plugin` when they name the plugin's skill, or
    search for `excerpt` in any case, else `other`. None for every other tool.
    """
    given = arguments if isinstance(arguments, dict) else {}
    if name == "Bash":
        word = command_word(given.get("command"))
        return word if word in COMMANDS else "other"
    if name == "Read":
        return "part" if any(given.get(k) not in (None, "") for k in PART_KEYS) else "full"
    if name == "Skill":
        return "plugin" if given.get("skill") in (PLUGIN_SKILL, PLUGIN_NAME) else "other"
    if name == "ToolSearch":
        query = given.get("query")
        return "plugin" if isinstance(query, str) and PLUGIN_NAME in query.lower() else "other"
    return None


def cleaned(name: Optional[str], text: str) -> str:
    """The text that is matched: a result of `Read` without the number that it puts before every line."""
    return _NUMBERED.sub("", text) if name == "Read" else text


def denied(call: Call) -> bool:
    """Whether the agent refused the call for want of permission."""
    return call.error and call.text is not None and call.text.startswith(DENIED_START) and DENIED_PART in call.text


def pointer(call: Call) -> bool:
    """Whether the result has a mark of a pointer to a saved file."""
    return call.text is not None and any(mark in call.text for mark in POINTER_MARKS)


# ---------------------------------------------------------------- a session

def measure(markdown: str, item: Optional[datasets.Item], calls: Sequence[Call],
            side_calls: int = 0) -> Dict[str, Any]:
    """What a session's tool calls delivered of a document: the block `received` of its record.

    - `calls`: per call the list CALL_FIELDS. `chars` and `tokens` are of the
      whole result, `share` is of the file's lines found in this result
      alone, whether or not it is an error. `read`: the result is not an
      error and holds a line of READ_WORDS words or more. For a call without
      a result `error`, `chars`, `tokens` and `share` are None.
    - `first`: the first read: `index` in `calls`, `tool`, `kind`, `share`,
      and the `judgement` of its text alone. None without a read.
    - `end`: over all results that are not errors: `share` of the lines found
      in at least one of them, `whole` (that share is at least WHOLE_SHARE),
      the number of `reads`, and the `judgement` of the texts of these reads
      in order, joined by newlines: a session without a read holds none.
    - Counts of calls: `plugin_calls` and `plugin_reads` (of the plugin's
      tools), `tool_search`, `skill_plugin` (uses of the plugin's skill),
      `denied` and `pointers`.
    - `subagent_calls`: calls of the listed tool that starts a subagent. What
      a subagent reads is not in `calls`; `side_calls` is the number of model
      calls made inside tool calls, as given.

    A share is None when the document has no lines, and a judgement is None
    when `item` is.
    """
    lines = lines_of(markdown)
    rows: List[List[Any]] = []
    texts: List[str] = []
    seen: Set[int] = set()
    first: Optional[Dict[str, Any]] = None
    for i, call in enumerate(calls):
        what = [short_name(call.name, call.listed), kind(call.name), detail(call.name, call.input)] if call.listed \
            else [short_name(call.name, False), UNLISTED_KIND, None]
        if call.text is None:
            rows.append(what + [None, False, False, None, None, False, None])
            continue
        text = cleaned(call.name, call.text)
        here = found(lines, text)
        alone = share(lines, here)
        read = not call.error and any(lines[k].words >= READ_WORDS for k in here)
        rows.append(what + [call.error, denied(call), pointer(call), len(call.text), tokens.count(call.text), read,
                            alone])
        if not call.error:
            seen |= here
        if read:
            texts.append(text)
        if read and first is None:
            first = {"index": i, "tool": what[0], "kind": what[1], "share": alone, "judgement": judgement(item, text)}
    by_end = share(lines, seen)
    named = [dict(zip(CALL_FIELDS, row)) for row in rows]
    return {
        "calls": rows,
        "first": first,
        "end": {"share": by_end, "whole": by_end is not None and by_end >= WHOLE_SHARE,
                "judgement": judgement(item, "\n".join(texts)), "reads": sum(1 for c in named if c["read"])},
        "plugin_calls": sum(1 for c in named if c["kind"] == "plugin"),
        "plugin_reads": sum(1 for c in named if c["kind"] == "plugin" and c["read"]),
        "tool_search": sum(1 for call in calls if call.listed and call.name == "ToolSearch"),
        "skill_plugin": sum(1 for call, c in zip(calls, named) if call.listed and call.name == "Skill"
                            and c["detail"] == "plugin"),
        "denied": sum(1 for c in named if c["denied"]),
        "pointers": sum(1 for c in named if c["pointer"]),
        "subagent_calls": sum(1 for call in calls if call.listed and call.name in SUBAGENT_TOOLS),
        "side_calls": side_calls,
    }
