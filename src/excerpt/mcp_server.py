"""A dependency-free MCP server (stdio, JSON-RPC 2.0) for Excerpt.

The root directory and the reader's role are fixed when the server starts,
so a model that talks to it cannot widen its own view. Within one server
process (one session) a dependency that was already delivered is replaced by
a one-line stub.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from . import __version__
from .model import Document
from .resolver import (
    DEFAULT_DEPTH, DEFAULT_K, load_text, read, resolve_context, search,
    search_index,
)

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
FALLBACK_PROTOCOL = "2025-06-18"
EXTENSIONS = (".exc", ".md", ".markdown", ".mdx", ".txt")

INSTRUCTIONS = (
    "Read long Markdown or .exc documents selectively instead of loading them "
    "whole. For a specific question call excerpt_search(path, query). To choose "
    "sections yourself call excerpt_index(path, query) and then excerpt_resolve(path, "
    "ids). Use excerpt_read when you are unsure whether the file is worth reading "
    "selectively; it returns short files whole. Selective reading can miss "
    "evidence: when accuracy matters more than tokens, or a question needs "
    "the whole document (a summary), read the whole file."
)

_PATH = {"type": "string",
         "description": "Path of a .md or .exc file, relative to the server root."}
_QUERY = {"type": "string", "description": "The question or task, in plain words."}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "excerpt_search",
        "description": (
            "Answer-oriented selective read. Ranks the sections (nodes) of one "
            "Markdown/.exc file against the query with BM25, returns the best k "
            "together with every node they require, prerequisites first. No "
            "index round trip is needed. Warnings and policies in a returned "
            "node are always included."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": _PATH, "query": _QUERY,
                "k": {"type": "integer", "minimum": 1, "maximum": 20,
                      "description": f"Nodes to select (default {DEFAULT_K})."},
                "passages": {"type": "integer", "minimum": 0, "maximum": 10,
                             "description": "If > 0, return only this many best-matching "
                                            "paragraphs per node; lists, steps, tables and "
                                            "code are never cut. Default 0 (whole nodes)."},
            },
            "required": ["path", "query"],
        },
    },
    {
        "name": "excerpt_index",
        "description": (
            "Call 1 of the two-call protocol. Returns one row per node, "
            "`id|keywords`. With a query, rows ending in `|*` are the nodes "
            "whose text best matches it: a strong hint, not proof. Choose ids "
            "and pass them to excerpt_resolve."),
        "inputSchema": {
            "type": "object",
            "properties": {"path": _PATH, "query": _QUERY},
            "required": ["path"],
        },
    },
    {
        "name": "excerpt_resolve",
        "description": (
            "Call 2 of the two-call protocol. Returns the content of the nodes "
            "with the given ids and every node they require (transitively, to "
            "the depth limit), each after its prerequisites. Unknown ids are "
            "listed as missing."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": _PATH,
                "ids": {"type": "array", "items": {"type": "string"}, "minItems": 1},
                "query": {**_QUERY, "description": "Optional; activates conditional edges."},
                "depth": {"type": "integer", "minimum": 0, "maximum": 10,
                          "description": f"Dependency depth (default {DEFAULT_DEPTH})."},
                "level": {"type": "string", "enum": ["full", "dense"],
                          "description": "`dense` returns keywords, warnings and policies only."},
            },
            "required": ["path", "ids"],
        },
    },
    {
        "name": "excerpt_read",
        "description": (
            "Whole or partial reading. Returns the whole file when a selective "
            "reading would save little (short files, or one dominant section) "
            "or when no query is given; otherwise selects by the query. The "
            "first line of the result states which happened and why."),
        "inputSchema": {
            "type": "object",
            "properties": {"path": _PATH, "query": _QUERY},
            "required": ["path"],
        },
    },
]
_ARGUMENTS = {t["name"]: t["inputSchema"]["properties"] for t in TOOLS}


class ToolError(Exception):
    pass


def _query(args: Dict[str, Any]) -> Optional[str]:
    value = args.get("query")
    if value is not None and not isinstance(value, str):
        raise ToolError("query must be a string")
    return value or None


def _integer(tool: str, args: Dict[str, Any], name: str, default: int) -> int:
    value = args.get(name)
    if value is None:
        return default
    schema = _ARGUMENTS[tool][name]
    low, high = schema["minimum"], schema["maximum"]
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # JSON has one number type: 4.0 is an integer
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ToolError(f"{name} must be an integer from {low} to {high}")
    return value


def _choice(tool: str, args: Dict[str, Any], name: str, default: str) -> str:
    value = args.get(name)
    if value is None:
        return default
    allowed = _ARGUMENTS[tool][name]["enum"]
    if value not in allowed:
        raise ToolError(f"{name} must be one of: " + ", ".join(allowed))
    return value


def _error(mid: Any, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


class Server:
    def __init__(self, root: str, role: Optional[str] = None,
                 audit_log: Optional[str] = None, session: bool = True):
        self.root = Path(root).resolve()
        self.role = role
        self.audit_log = audit_log
        self.session = session
        self.cache: Dict[Path, Tuple[float, Document]] = {}
        self.known: Dict[Path, Set[str]] = {}

    # -- documents

    def _doc(self, rel: Any) -> Tuple[Path, Document]:
        if not isinstance(rel, str) or not rel:
            raise ToolError("path must be a non-empty string")
        try:
            path = (self.root / rel).resolve()
        except (ValueError, RuntimeError):  # a null character, a loop of symlinks
            raise ToolError("path cannot be resolved") from None
        if path != self.root and self.root not in path.parents:
            raise ToolError("path is outside the server root")
        if path.suffix.lower() not in EXTENSIONS:
            raise ToolError("only " + ", ".join(EXTENSIONS) + " files can be read")
        if not path.is_file():
            raise ToolError(f"no such file: {rel}")
        mtime = path.stat().st_mtime
        hit = self.cache.get(path)
        if hit is None or hit[0] != mtime:
            hit = (mtime, load_text(path.read_text(encoding="utf-8-sig")))
            self.cache[path] = hit
            self.known.pop(path, None)  # the file changed; forget deliveries
        return path, hit[1]

    def _known(self, path: Path) -> Optional[Set[str]]:
        return self.known.setdefault(path, set()) if self.session else None

    def _audit(self, tool: str, args: Dict[str, Any], delivered) -> None:
        if not self.audit_log:
            return
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "tool": tool,
               "role": self.role, "path": args.get("path"),
               "query": args.get("query"), "delivered": list(delivered)}
        with open(self.audit_log, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")

    # -- tools

    def call(self, name: str, args: Dict[str, Any]) -> str:
        path, doc = self._doc(args.get("path"))
        query = _query(args)
        if name == "excerpt_index":
            self._audit(name, args, [])
            return search_index(doc, query, self.role) or "(no visible nodes)"
        if name == "excerpt_search":
            if not query:
                raise ToolError("query is required")
            d = search(doc, query, self.role, _integer(name, args, "k", DEFAULT_K),
                       passages=_integer(name, args, "passages", 0), known=self._known(path))
        elif name == "excerpt_resolve":
            ids = args.get("ids")
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                raise ToolError("ids must be a list of strings")
            d = resolve_context(doc, ids, self.role,
                                _integer(name, args, "depth", DEFAULT_DEPTH), query,
                                level=_choice(name, args, "level", "full"),
                                known=self._known(path))
        elif name == "excerpt_read":
            d = read(doc, query, self.role, known=self._known(path))
            d.text = f"[{d.reason}]\n\n{d.text}"
        else:
            raise ToolError(f"unknown tool: {name}")
        self._audit(name, args, d.delivered)
        return d.text or "(nothing to deliver)"

    # -- JSON-RPC

    def handle(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        mid, method = msg.get("id"), msg.get("method")
        if method is None or mid is None:
            return None  # a response or a notification: nothing to answer

        def ok(result):
            return {"jsonrpc": "2.0", "id": mid, "result": result}

        params = msg.get("params") or {}
        if method in ("initialize", "tools/call") and not isinstance(params, dict):
            return _error(mid, -32602, "invalid params: params must be an object")
        if method == "initialize":
            asked = params.get("protocolVersion")
            return ok({
                "protocolVersion": asked if asked in PROTOCOLS else FALLBACK_PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "excerpt", "version": __version__},
                "instructions": INSTRUCTIONS,
            })
        if method == "ping":
            return ok({})
        if method == "tools/list":
            return ok({"tools": TOOLS})
        if method == "tools/call":
            name, args = params.get("name"), params.get("arguments")
            if not isinstance(name, str):
                return _error(mid, -32602, "invalid params: name must be a string")
            if args is not None and not isinstance(args, dict):
                return _error(mid, -32602, "invalid params: arguments must be an object")
            try:
                text = self.call(name, args or {})
                return ok({"content": [{"type": "text", "text": text}], "isError": False})
            except (ToolError, ValueError, OSError, UnicodeDecodeError) as e:
                return ok({"content": [{"type": "text", "text": f"error: {e}"}],
                           "isError": True})
        return _error(mid, -32601, f"method not found: {method}")

    def serve(self, stdin=None, stdout=None) -> None:
        """Answer one message per line until the end of input, whatever a line holds."""
        if stdin is None:
            stdin = sys.stdin
            if getattr(stdin, "errors", None) == "strict" and hasattr(stdin, "reconfigure"):
                stdin.reconfigure(errors="replace")  # bytes that are not text end no session
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except (ValueError, RecursionError):  # also a number too long, nesting too deep
                resp = _error(None, -32700, "parse error")
                text = json.dumps(resp)
            else:
                if not isinstance(msg, dict):
                    continue
                try:
                    resp = self.handle(msg)
                    if resp is None:
                        continue
                    text = json.dumps(resp, ensure_ascii=False)
                except Exception as e:
                    mid = msg.get("id")
                    resp = _error(mid if isinstance(mid, (str, int, float)) else None, -32603,
                                  f"internal error: {type(e).__name__}: {e}")
                    text = json.dumps(resp, ensure_ascii=False)
            try:
                stdout.write(text + "\n")
            except UnicodeEncodeError:  # a character that the stream cannot encode
                stdout.write(json.dumps(resp) + "\n")
            stdout.flush()


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="excerpt-mcp", description=__doc__)
    p.add_argument("--root", default=os.environ.get("EXCERPT_ROOT") or os.getcwd(),
                   help="directory the server may read (default: $EXCERPT_ROOT or the cwd)")
    p.add_argument("--role", default=os.environ.get("EXCERPT_ROLE") or None,
                   help="reader role, fixed for the life of the server")
    p.add_argument("--audit-log", default=os.environ.get("EXCERPT_AUDIT_LOG") or None,
                   help="append one JSON line per delivery to this file")
    p.add_argument("--no-session", action="store_true",
                   help="do not stub dependencies that were already delivered")
    a = p.parse_args(argv)
    Server(a.root, a.role, a.audit_log, not a.no_session).serve()
    return 0


if __name__ == "__main__":
    sys.exit(main())
