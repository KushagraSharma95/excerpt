"""The MCP server: protocol handshake, tools, and the limits fixed at start."""
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from excerpt.mcp_server import Server

ROOT = Path(__file__).resolve().parent.parent


def make(tmp_path, **kw):
    docs = tmp_path / "docs"
    docs.mkdir()
    shutil.copy(ROOT / "examples" / "runbook.exc", docs / "runbook.exc")
    shutil.copy(ROOT / "examples" / "handbook.md", docs / "handbook.md")
    (tmp_path / "secret.md").write_text("# Secret\n\nhunter2\n")
    (docs / "notes.json").write_text("{}")
    return Server(str(docs), **kw)


def call(server, name, **args):
    resp = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": name, "arguments": args}})
    result = resp["result"]
    return result["content"][0]["text"], result["isError"]


def test_handshake_and_tool_list(tmp_path):
    s = make(tmp_path)
    init = s.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                     "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                "clientInfo": {"name": "t", "version": "0"}}})["result"]
    assert init["protocolVersion"] == "2025-06-18"
    assert init["serverInfo"]["name"] == "excerpt" and "tools" in init["capabilities"]
    assert s.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    assert s.handle({"jsonrpc": "2.0", "id": 2, "method": "ping"})["result"] == {}
    tools = s.handle({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})["result"]["tools"]
    assert [t["name"] for t in tools] == ["excerpt_search", "excerpt_index", "excerpt_resolve",
                                          "excerpt_read"]
    assert all(t["inputSchema"]["type"] == "object" and t["description"] for t in tools)
    assert s.handle({"jsonrpc": "2.0", "id": 4, "method": "nope"})["error"]["code"] == -32601
    unknown = s.handle({"jsonrpc": "2.0", "id": 5, "method": "initialize",
                        "params": {"protocolVersion": "1999-01-01"}})["result"]
    assert unknown["protocolVersion"] == "2025-06-18"


def test_two_call_protocol(tmp_path):
    s = make(tmp_path, role="worker")
    index, err = call(s, "excerpt_index", path="runbook.exc", query="roll out the release")
    assert not err and "deploy-prod|release,rollout,health check|*" in index
    text, err = call(s, "excerpt_resolve", path="runbook.exc", ids=["deploy-prod"])
    assert not err and text.index("node: install") < text.index("node: deploy-prod")
    assert "get_secret" in text and "Vault" not in text  # the worker's variant


def test_search_on_plain_markdown(tmp_path):
    s = make(tmp_path)
    text, err = call(s, "excerpt_search", path="handbook.md",
                     query="when is the staging database reset", k=1)
    assert not err and "every Sunday at 02:00 UTC" in text
    assert "ORDERS_CACHE_TTL" not in text


def test_read_reports_its_decision(tmp_path):
    s = make(tmp_path)
    text, err = call(s, "excerpt_read", path="runbook.exc")
    assert not err and text.startswith("[whole: no query]")


def test_role_is_fixed_by_the_host(tmp_path):
    s = make(tmp_path)  # no role
    text, _ = call(s, "excerpt_resolve", path="runbook.exc", ids=["api-keys"], role="orchestrator")
    assert text == "missing: api-keys"


def test_session_stub(tmp_path):
    s = make(tmp_path)
    call(s, "excerpt_resolve", path="runbook.exc", ids=["install"])
    text, _ = call(s, "excerpt_resolve", path="runbook.exc", ids=["configure"])
    assert "node: install (required; already delivered" in text
    fresh = make(tmp_path / "b", session=False) if (tmp_path / "b").mkdir() is None else None
    call(fresh, "excerpt_resolve", path="runbook.exc", ids=["install"])
    assert "already delivered" not in call(fresh, "excerpt_resolve", path="runbook.exc",
                                           ids=["configure"])[0]


def test_paths_are_confined(tmp_path):
    s = make(tmp_path)
    for bad in ("../secret.md", str(tmp_path / "secret.md"), "notes.json", "missing.md", ""):
        text, err = call(s, "excerpt_search", path=bad, query="secret")
        assert err and "hunter2" not in text
    os.symlink(tmp_path / "secret.md", tmp_path / "docs" / "link.md")
    text, err = call(s, "excerpt_read", path="link.md")
    assert err and "hunter2" not in text


def test_audit_log(tmp_path):
    log = tmp_path / "audit.jsonl"
    s = make(tmp_path, role="worker", audit_log=str(log))
    call(s, "excerpt_resolve", path="runbook.exc", ids=["install"])
    rec = json.loads(log.read_text().splitlines()[0])
    assert rec["tool"] == "excerpt_resolve" and rec["role"] == "worker"
    assert rec["delivered"] == ["concept-virtualenv", "install"]


def test_stdio_process(tmp_path):
    make(tmp_path)
    msgs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                    "clientInfo": {"name": "t", "version": "0"}}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "excerpt_search",
                    "arguments": {"path": "runbook.exc", "query": "permission denied"}}},
    ]
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    proc = subprocess.run(
        [sys.executable, "-m", "excerpt.mcp_server", "--root", str(tmp_path / "docs")],
        input="".join(json.dumps(m) + "\n" for m in msgs) + "not json\n",
        capture_output=True, text=True, env=env, timeout=30)
    out = [json.loads(l) for l in proc.stdout.splitlines()]
    assert [o.get("id") for o in out] == [1, 2, None]
    assert "key has expired" in out[1]["result"]["content"][0]["text"]
    assert out[2]["error"]["code"] == -32700
