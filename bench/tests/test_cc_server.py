"""The workspace tool server: MCP over stdio (excerptbench.cc.server and serve.py)."""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from test_cc_support import library_doc

from excerptbench.cc import server
from excerptbench.cc.server import State
from excerptbench.datasets import Doc
from excerptbench.live import tools as live_tools
from excerptbench.readers import Prepared

SERVE = Path(server.__file__).resolve().parent / "serve.py"
PATH = "synthetic/lib-1.md"
QUERY = "What item does the maps record 0 of library 1 list?"


def state(tmp_path: Path, arm: str = "whole", doc: Doc = None) -> State:
    doc = doc or library_doc(1)
    return State(live_tools.Workspace(arm, PATH, Prepared(doc)), tmp_path / "logs" / "tool-log.jsonl")


def request(method, params=None, mid=1):
    msg = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        msg["params"] = params
    return msg


def log_lines(path: Path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


# ---------------------------------------------------------------- handle

@pytest.mark.parametrize("asked", list(server.PROTOCOLS))
def test_initialize_echoes_a_supported_version(tmp_path, asked):
    reply = server.handle(request("initialize", {"protocolVersion": asked, "capabilities": {},
                                                 "clientInfo": {"name": "t", "version": "0"}}), state(tmp_path))
    assert reply == {"jsonrpc": "2.0", "id": 1, "result": {
        "protocolVersion": asked, "capabilities": {"tools": {}}, "serverInfo": {"name": "docstore", "version": "1"}}}


@pytest.mark.parametrize("params", [{"protocolVersion": "2099-01-01"}, {}, None, {"protocolVersion": 7}])
def test_initialize_falls_back_for_other_versions(tmp_path, params):
    reply = server.handle(request("initialize", params), state(tmp_path))
    assert reply["result"]["protocolVersion"] == "2025-06-18"
    assert "instructions" not in reply["result"]


def test_notifications_get_no_reply(tmp_path):
    st = state(tmp_path)
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, st) is None
    assert server.handle({"jsonrpc": "2.0", "method": "no/such/method"}, st) is None
    assert server.handle({"jsonrpc": "2.0", "method": "tools/call", "params": {"name": "read_file"}}, st) is None
    assert server.handle({"jsonrpc": "2.0", "id": None, "method": "ping"}, st) is None
    assert not st.log.exists()  # a notification never runs a tool


def test_ping(tmp_path):
    assert server.handle(request("ping", mid="a"), state(tmp_path)) == {"jsonrpc": "2.0", "id": "a", "result": {}}


def test_tools_list_shape(tmp_path):
    tools = server.handle(request("tools/list"), state(tmp_path))["result"]["tools"]
    assert [t["name"] for t in tools] == [t["name"] for t in live_tools.READ_TOOLS] == ["read_file", "read_more"]
    for mine, theirs in zip(tools, live_tools.READ_TOOLS):
        assert set(mine) == {"name", "description", "inputSchema", "_meta"}
        assert mine["description"] == theirs["description"]
        assert mine["inputSchema"] == theirs["input_schema"]
        assert mine["_meta"] == {"anthropic/maxResultSizeChars": 500000}


def test_tools_call_returns_the_workspace_result(tmp_path):
    st = state(tmp_path, "whole")
    reply = server.handle(request("tools/call", {"name": "read_file", "arguments": {"path": PATH, "query": QUERY}}),
                          st)
    expected = live_tools.Workspace("whole", PATH, Prepared(library_doc(1))).call(
        "read_file", {"path": PATH, "query": QUERY})
    assert reply["result"] == {"content": [{"type": "text", "text": expected.text}], "isError": False}
    entry = log_lines(st.log)[0]
    assert entry == {"seq": 1, "tool": "read_file", "path_ok": True, "query": QUERY, "error": False,
                     "chars": len(expected.text), "sha256": hashlib.sha256(expected.text.encode()).hexdigest(),
                     "tokens": live_tools.result_tokens(expected.text), "meta": expected.meta}


@pytest.mark.parametrize("params, reason, path_ok", [
    ({"name": "read_file", "arguments": {"path": "other.md", "query": "q"}}, "wrong path", False),
    ({"name": "read_file", "arguments": {"path": PATH}}, "bad input", True),
    ({"name": "write_file", "arguments": {"path": PATH}}, "unknown tool", True),
    ({"name": "read_more", "arguments": "not an object"}, "bad input", False),
    ({"arguments": {}}, "unknown tool", False),
    ("not an object", "unknown tool", False),
])
def test_tool_problems_are_results_with_is_error(tmp_path, params, reason, path_ok):
    st = state(tmp_path, "nodes")
    reply = server.handle(request("tools/call", params), st)
    assert "error" not in reply
    assert reply["result"]["isError"] is True
    entry = log_lines(st.log)[0]
    assert entry["error"] is True and entry["meta"]["reason"] == reason
    assert entry["path_ok"] is path_ok


def test_an_engine_failure_is_a_result_too(tmp_path, monkeypatch, capsys):
    st = state(tmp_path, "nodes")

    def broken(*args, **kwargs):
        raise KeyError("boom")

    monkeypatch.setattr(st.workspace, "call", broken)
    reply = server.handle(request("tools/call", {"name": "read_more", "arguments": {"path": PATH}}), st)
    assert reply["result"]["isError"] is True
    assert reply["result"]["content"][0]["text"] == "Internal error in the workspace server: KeyError"
    assert "boom" in capsys.readouterr().err


@pytest.mark.parametrize("message", [[], [request("ping")], "ping", 3, None])
def test_non_objects_are_invalid_requests(tmp_path, message):
    assert server.handle(message, state(tmp_path)) == {"jsonrpc": "2.0", "id": None,
                                                       "error": {"code": -32600, "message": "Invalid Request"}}


def test_invalid_requests_and_unknown_methods(tmp_path):
    st = state(tmp_path)
    assert server.handle({"jsonrpc": "2.0", "id": 4}, st)["error"]["code"] == -32600
    assert server.handle({"jsonrpc": "2.0", "id": 4, "method": 12}, st)["error"]["code"] == -32600
    assert server.handle({"jsonrpc": "2.0", "id": {"x": 1}, "method": "ping"}, st) == {
        "jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid Request"}}
    assert server.handle({"jsonrpc": "2.0", "id": True, "method": "ping"}, st)["error"]["code"] == -32600
    assert server.handle(request("resources/list", mid=9), st) == {
        "jsonrpc": "2.0", "id": 9, "error": {"code": -32601, "message": "Method not found"}}


def test_serve_loop(tmp_path):
    lines = ["", "{not json", json.dumps([request("ping")]), json.dumps({"jsonrpc": "2.0", "method": "x"}),
             json.dumps(request("ping", mid=2)), "[" * 5000]
    out = io.StringIO()
    assert server.serve(io.BytesIO(("\n".join(lines) + "\n").encode("utf-8")), out, state(tmp_path)) == 0
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [r.get("error", {}).get("code") for r in replies] == [-32700, -32600, None, -32700]
    assert replies[0]["id"] is None and replies[2] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_serve_splits_on_newline_only(tmp_path):
    ping = json.dumps(request("ping", mid=1)).encode("ascii")
    data = (ping + b"\r\n"  # one trailing CR is dropped
            + ping.replace(b'"ping"', b'"ping"\r') + b"\r" + b"\n"  # a CR inside a line does not split it
            + json.dumps(request("ping", {"note": "a\u2028b"}, mid=3), ensure_ascii=False).encode("utf-8")
            + b"\n"  # nor does U+2028
            + json.dumps(request("ping", mid=4)).encode("ascii") + b"\x85\n"  # nor NEL; bad UTF-8 is replaced
            + json.dumps(request("ping", mid=5)).encode("ascii"))  # the last line needs no newline
    out = io.StringIO()
    assert server.serve(io.BytesIO(data), out, state(tmp_path)) == 0
    replies = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [(r.get("id"), "error" in r) for r in replies] == [(1, False), (1, False), (3, False), (None, True),
                                                               (5, False)]
    out.getvalue().encode("ascii")


def test_odd_text_in_a_query_cannot_kill_the_server(tmp_path):
    doc = library_doc(1)
    session = session_file(tmp_path, "whole", doc.markdown)
    lone = '{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "read_file", ' \
           f'"arguments": {{"path": "{PATH}", "query": "maps \\ud800 record"}}}}}}'
    data = "".join(json.dumps(m) + "\n" for m in handshake()).encode("utf-8") + lone.encode("ascii") + b"\n" \
        + json.dumps(request("ping", mid=3)).encode("ascii") + b"\n"
    done = subprocess.run([sys.executable, "-I", "-B", str(SERVE), "--session", str(session)], input=data,
                          capture_output=True, env={"PATH": "/usr/bin:/bin"}, cwd=str(tmp_path), timeout=60)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    replies = [json.loads(line) for line in done.stdout.decode("ascii").splitlines()]
    assert [r["id"] for r in replies] == [0, 1, 2, 3] and replies[2]["result"]["isError"] is False
    log = (tmp_path / "log-whole" / "tool-log.jsonl").read_bytes().decode("ascii")
    assert json.loads(log)["query"] == "maps \ud800 record"


# ---------------------------------------------------------------- a real process through serve.py

def session_file(tmp_path: Path, arm: str, markdown: str, title: str = "T") -> Path:
    md = tmp_path / "docs" / PATH
    md.parent.mkdir(parents=True, exist_ok=True)
    md.write_bytes(markdown.encode("utf-8"))
    path = tmp_path / f"session-{arm}.json"
    path.write_text(json.dumps({"arm": arm, "path": PATH, "doc_id": "lib-1", "title": title,
                                "markdown_file": str(md), "log": str(tmp_path / f"log-{arm}" / "tool-log.jsonl")}),
                    encoding="utf-8")
    return path


def talk(session: Path, messages, cwd: Path):
    """Run serve.py in isolated mode with a scrubbed environment, send the messages, return the reply lines."""
    data = "".join(json.dumps(m, ensure_ascii=False) + "\n" for m in messages).encode("utf-8")
    done = subprocess.run([sys.executable, "-I", str(SERVE), "--session", str(session)], input=data,
                          capture_output=True, env={"PATH": "/usr/bin:/bin"}, cwd=str(cwd), timeout=60)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return [json.loads(line) for line in done.stdout.decode("utf-8").splitlines()]


def handshake():
    return [request("initialize", {"protocolVersion": "2025-06-18", "capabilities": {},
                                   "clientInfo": {"name": "t", "version": "0"}}, mid=0),
            {"jsonrpc": "2.0", "method": "notifications/initialized"}, request("tools/list", mid=1)]


def test_process_whole_arm(tmp_path):
    doc = library_doc(1)
    session = session_file(tmp_path, "whole", doc.markdown)
    replies = talk(session, handshake() + [
        request("tools/call", {"name": "read_file", "arguments": {"path": PATH, "query": QUERY}}, mid=2),
        request("tools/call", {"name": "read_file", "arguments": {"path": "elsewhere.md", "query": QUERY}}, mid=3),
        request("tools/call", {"name": "read_more", "arguments": {"path": PATH}}, mid=4)], tmp_path)
    assert [r["id"] for r in replies] == [0, 1, 2, 3, 4]
    assert [t["name"] for t in replies[1]["result"]["tools"]] == ["read_file", "read_more"]
    first = replies[2]["result"]
    assert first == {"content": [{"type": "text", "text": f"[whole file: {PATH}]\n{doc.markdown}"}], "isError": False}
    assert replies[3]["result"]["isError"] is True
    assert replies[4]["result"]["content"][0]["text"] == live_tools.NOTHING_LEFT
    log = log_lines(tmp_path / "log-whole" / "tool-log.jsonl")
    assert [e["seq"] for e in log] == [1, 2, 3]
    assert [e["path_ok"] for e in log] == [True, False, True]
    for entry, reply in zip(log, replies[2:]):
        text = reply["result"]["content"][0]["text"]
        assert entry["sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
        assert entry["chars"] == len(text)


def test_process_nodes_arm(tmp_path):
    doc = library_doc(1)
    session = session_file(tmp_path, "nodes", doc.markdown)
    replies = talk(session, handshake() + [
        request("tools/call", {"name": "read_file", "arguments": {"path": PATH, "query": QUERY}}, mid=2),
        request("tools/call", {"name": "read_more", "arguments": {"path": PATH}}, mid=3),
        request("tools/call", {"name": "read_more", "arguments": {"path": "./" + PATH}}, mid=4)], tmp_path)
    texts = [r["result"]["content"][0]["text"] for r in replies[2:]]
    assert texts[0].startswith("[selected sections: 4 of 9,")
    assert texts[1].startswith("[rest of file: 5 sections]")
    assert texts[2] == live_tools.NOTHING_LEFT
    log = log_lines(tmp_path / "log-nodes" / "tool-log.jsonl")
    assert len(log[0]["meta"]["delivered"]) == 4
    assert log[0]["meta"]["delivered"][0] == "maps"
    assert [e["sha256"] for e in log] == [hashlib.sha256(t.encode("utf-8")).hexdigest() for t in texts]


def test_process_round_trips_non_ascii_text(tmp_path):
    markdown = "# Café 東京\n\nCrème brûlée and ümläuts λ \U0001f600.\n"
    session = session_file(tmp_path, "whole", markdown, title="Café")
    replies = talk(session, handshake() + [
        request("tools/call", {"name": "read_file", "arguments": {"path": PATH, "query": "crème 東京"}},
                mid=2)], tmp_path)
    text = replies[2]["result"]["content"][0]["text"]
    assert text == f"[whole file: {PATH}]\n{markdown}"
    entry = log_lines(tmp_path / "log-whole" / "tool-log.jsonl")[0]
    assert entry["query"] == "crème 東京"
    assert entry["sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()


@pytest.mark.parametrize("content, message", [
    (None, "cannot read the session file"),
    ("[]", "expected a JSON object"),
    (json.dumps({"arm": "grep", "path": PATH, "doc_id": "d", "title": "t", "markdown_file": "/x", "log": "/y"}),
     "unknown arm"),
    (json.dumps({"arm": "whole", "path": PATH, "doc_id": "d", "title": "t", "markdown_file": "x", "log": "/y"}),
     "must be an absolute path"),
    (json.dumps({"arm": "whole", "path": PATH, "doc_id": "d", "title": "t", "markdown_file": "/nowhere/x.md",
                 "log": "/y"}), "cannot load the document"),
    (json.dumps({"arm": "whole", "path": PATH}), "missing or empty keys"),
])
def test_startup_errors_exit_2(tmp_path, content, message):
    path = tmp_path / "session.json"
    if content is not None:
        path.write_text(content, encoding="utf-8")
    done = subprocess.run([sys.executable, "-I", str(SERVE), "--session", str(path)], input=b"",
                          capture_output=True, env={"PATH": "/usr/bin:/bin"}, timeout=60)
    assert done.returncode == 2
    assert done.stdout == b""
    assert message in done.stderr.decode("utf-8")
    assert done.stderr.decode("utf-8").count("\n") == 1

