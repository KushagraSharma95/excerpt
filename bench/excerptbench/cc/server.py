"""The workspace tool server: MCP over stdio (JSON-RPC 2.0, one message per line).

It serves the two tools of `excerptbench.live.tools` (`read_file`, `read_more`)
for one file, through `live.tools.Workspace`, so the agent's sessions see
exactly the tools and results of the live study's `whole` and `nodes` arms.
A tool-level problem is a normal result with `isError` true, never a
JSON-RPC error. Each tool call appends one line to the tool log. Nothing but
protocol messages is written to stdout; diagnostics go to stderr.

Started by the agent through `serve.py --session FILE`. The session file is
JSON: `arm`, `path` (as in the question turn), `doc_id`, `title`,
`markdown_file` (absolute) and `log` (absolute path of the tool log).
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, Dict, List, Optional, TextIO

from .. import datasets
from ..live import tools as live_tools
from ..readers import Prepared
from .spec import ARMS, SERVER

PROTOCOLS = ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25")
FALLBACK_PROTOCOL = "2025-06-18"
MAX_RESULT_CHARS = 500000  # a hint to the client to allow large results (UNVERIFIED; harmless if ignored)
SESSION_KEYS = ("arm", "path", "doc_id", "title", "markdown_file", "log")


class StartupError(Exception):
    """The server cannot start: an unreadable session file or a bad value in it."""


@dataclass
class State:
    """One server's session: its workspace, its tool log and the calls made so far."""

    workspace: live_tools.Workspace
    log: Path
    seq: int = 0


def tool_list() -> List[Dict[str, Any]]:
    """The MCP tool list: the read tools of the live study, names, descriptions and order unchanged."""
    return [{"name": t["name"], "description": t["description"], "inputSchema": t["input_schema"],
             "_meta": {"anthropic/maxResultSizeChars": MAX_RESULT_CHARS}}
            for t in live_tools.tools_for("read")]


def _reply(mid: object, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid: object, code: int, message: str) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def _path_ok(ws: live_tools.Workspace, args: object) -> bool:
    """Whether the call named the workspace's file, by the workspace's own rule."""
    try:
        ws._check_path(args.get("path") if isinstance(args, dict) else None)  # reuse, do not copy, the rule
    except Exception:
        return False
    return True


def _append(path: Path, record: Dict[str, Any]) -> None:
    """Append one JSON line and make it durable: open, write, flush, fsync, close."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=True, separators=(",", ":")) + "\n")
        f.flush()
        os.fsync(f.fileno())


def call_tool(params: object, state: State) -> Dict[str, Any]:
    """Run one tools/call and log it; returns the MCP result. Never raises for bad input."""
    name = params.get("name") if isinstance(params, dict) else None
    args = params.get("arguments", {}) if isinstance(params, dict) else None
    ws = state.workspace
    try:
        r = ws.call(name, args)
    except Exception as e:  # an engine failure must not take the server down
        traceback.print_exc(file=sys.stderr)
        r = live_tools.Result(f"Internal error in the workspace server: {type(e).__name__}", True,
                              {"reason": "internal error"})
    state.seq += 1
    query = args.get("query") if isinstance(args, dict) else None
    _append(state.log, {
        "seq": state.seq, "tool": name if isinstance(name, str) else None, "path_ok": _path_ok(ws, args),
        "query": query if isinstance(query, str) else None, "error": r.error, "chars": len(r.text),
        "sha256": hashlib.sha256(r.text.encode("utf-8", errors="surrogatepass")).hexdigest(), "tokens": live_tools.result_tokens(r.text),
        "meta": r.meta})
    return {"content": [{"type": "text", "text": r.text}], "isError": r.error}


def handle(message: object, state: State) -> Optional[Dict[str, Any]]:
    """The reply to one parsed message, or None when there must be none.

    A value that is not an object (a batch array included) is an invalid
    request (-32600, id null). An object without an `id` is a notification
    and never gets a reply. An object with an `id` but without a string
    `method` is an invalid request; an unknown method is -32601.
    """
    if not isinstance(message, dict):
        return _error(None, -32600, "Invalid Request")
    if message.get("id") is None:
        return None
    mid = message["id"]
    if isinstance(mid, bool) or not isinstance(mid, (str, int, float)):
        return _error(None, -32600, "Invalid Request")
    method = message.get("method")
    if not isinstance(method, str):
        return _error(mid, -32600, "Invalid Request")
    params = message.get("params")
    if method == "initialize":
        asked = params.get("protocolVersion") if isinstance(params, dict) else None
        return _reply(mid, {"protocolVersion": asked if asked in PROTOCOLS else FALLBACK_PROTOCOL,
                            "capabilities": {"tools": {}}, "serverInfo": {"name": SERVER, "version": "1"}})
    if method == "ping":
        return _reply(mid, {})
    if method == "tools/list":
        return _reply(mid, {"tools": tool_list()})
    if method == "tools/call":
        return _reply(mid, call_tool(params, state))
    return _error(mid, -32601, "Method not found")


def _write(stdout: TextIO, obj: Dict[str, Any]) -> None:
    stdout.write(json.dumps(obj, ensure_ascii=True, separators=(",", ":")) + "\n")
    stdout.flush()


def serve(stdin: BinaryIO, stdout: TextIO, state: State) -> int:
    """Answer messages line by line until the end of input; returns 0.

    Input is read as bytes and split on `\n` only; one trailing `\r` is
    dropped and bytes that are not UTF-8 are replaced.
    """
    for raw in stdin:
        raw = raw[:-1] if raw.endswith(b"\n") else raw
        line = (raw[:-1] if raw.endswith(b"\r") else raw).decode("utf-8", errors="replace")
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            _write(stdout, _error(None, -32700, "Parse error"))
            continue
        reply = handle(message, state)
        if reply is not None:
            _write(stdout, reply)
    return 0


def load_session(path: Path) -> State:
    """Read a session file and build the workspace; StartupError names the problem."""
    try:
        session = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise StartupError(f"cannot read the session file {path}: {e}") from None
    if not isinstance(session, dict):
        raise StartupError(f"{path}: expected a JSON object")
    missing = [k for k in SESSION_KEYS if not isinstance(session.get(k), str) or not session.get(k)]
    if missing:
        raise StartupError(f"{path}: missing or empty keys {missing}")
    if session["arm"] not in ARMS:
        raise StartupError(f"{path}: unknown arm {session['arm']!r}; the arms are {', '.join(ARMS)}")
    for key in ("markdown_file", "log"):
        if not os.path.isabs(session[key]):
            raise StartupError(f"{path}: {key} must be an absolute path")
    try:
        markdown = Path(session["markdown_file"]).read_bytes().decode("utf-8")
        prepared = Prepared(datasets.Doc(session["doc_id"], session["title"], markdown))
    except (OSError, UnicodeDecodeError, datasets.DataError) as e:
        raise StartupError(f"cannot load the document: {e}") from None
    return State(live_tools.Workspace(session["arm"], session["path"], prepared), Path(session["log"]))


def main(argv: Optional[List[str]] = None) -> int:
    """Run the server on stdin and stdout (bytes in, ASCII JSON out, whatever the locale). Startup errors: exit 2."""
    parser = argparse.ArgumentParser(prog="serve.py", description="the workspace tool server")
    parser.add_argument("--session", required=True, help="the session file (JSON)")
    args = parser.parse_args(argv)
    try:
        state = load_session(Path(args.session))
    except StartupError as e:
        print(f"workspace server: {e}", file=sys.stderr)
        return 2
    stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="ascii", newline="\n")
    try:
        return serve(sys.stdin.buffer, stdout, state)
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:  # the agent went away
        return 0
