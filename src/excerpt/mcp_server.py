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
from typing import Any, Dict, Optional, Set, Tuple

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

TOOLS = [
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


class ToolError(Exception):
    pass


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
        path = (self.root / rel).resolve()
        if path != self.root and self.root not in path.parents:
            raise ToolError("path is outside the server root")
        if path.suffix.lower() not in EXTENSIONS:
            raise ToolError("only " + ", ".join(EXTENSIONS) + " files can be read")
        if not path.is_file():
            raise ToolError(f"no such file: {rel}")
        mtime = path.stat().st_mtime
        hit = self.cache.get(path)
        if hit is None or hit[0] != mtime:
            hit = (mtime, load_text(path.read_text(encoding="utf-8")))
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
        query = args.get("query") or None
        if name == "excerpt_index":
            self._audit(name, args, [])
            return search_index(doc, query, self.role) or "(no visible nodes)"
        if name == "excerpt_search":
            if not query:
                raise ToolError("query is required")
            d = search(doc, query, self.role, int(args.get("k") or DEFAULT_K),
                       passages=int(args.get("passages") or 0), known=self._known(path))
        elif name == "excerpt_resolve":
            ids = args.get("ids")
            if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
                raise ToolError("ids must be a list of strings")
            depth = args.get("depth")
            d = resolve_context(doc, ids, self.role,
                                DEFAULT_DEPTH if depth is None else int(depth), query,
                                level=args.get("level") or "full", known=self._known(path))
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

        if method == "initialize":
            asked = (msg.get("params") or {}).get("protocolVersion")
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
            params = msg.get("params") or {}
            try:
                text = self.call(params.get("name", ""), params.get("arguments") or {})
                return ok({"content": [{"type": "text", "text": text}], "isError": False})
            except (ToolError, ValueError, OSError, UnicodeDecodeError) as e:
                return ok({"content": [{"type": "text", "text": f"error: {e}"}],
                           "isError": True})
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"method not found: {method}"}}

    def serve(self, stdin=None, stdout=None) -> None:
        stdin = stdin or sys.stdin
        stdout = stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError:
                resp = {"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": "parse error"}}
            else:
                if not isinstance(msg, dict):
                    continue
                resp = self.handle(msg)
            if resp is not None:
                stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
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
