"""The arms' tools on a synthetic document, and the tool cap and parallel calls in sessions."""
from __future__ import annotations

import hashlib

import pytest
from excerpt import resolver
from excerpt.mcp_server import Server
from test_live_support import block, make_run, make_runner, records, session_requests, sessions_by_id

from excerptbench.datasets import Doc
from excerptbench.live import tools
from excerptbench.live.fake import FakeClient, FakeClock, Fault
from excerptbench.live.tools import BUDGET_ERROR, NOTHING_LEFT, Workspace
from excerptbench.readers import Prepared

PATH = "qasper/w1.md"
MD = """# Widget Handbook

Widgets are small devices used in factories.

## Assembly

To assemble a widget, attach the base plate to the frame with four bolts.
Tighten each bolt to ten newton metres.

## Calibration

Calibrate the gadget sensor every month using the reference weight.
The calibration log must be signed by the shift lead.

## Storage

Store widgets in a dry room below twenty degrees.

## Disposal

Return broken widgets to the supplier for recycling.
"""
IDS = ["widget-handbook", "assembly", "calibration", "storage", "disposal"]
SELECTED = ("[selected sections: {d} of 5, chosen by your query. Call read_more for the rest of "
            "the file, or read_file with another query.]")


@pytest.fixture
def prepared():
    return Prepared(Doc("w1", "Widget Handbook", MD))


def test_whole_arm(prepared):
    ws = Workspace("whole", PATH, prepared)
    r = ws.call("read_file", {"path": PATH, "query": "anything at all"})
    assert not r.error and r.text == f"[whole file: {PATH}]\n{MD}"
    assert ws.call("read_more", {"path": PATH}).text == NOTHING_LEFT
    assert ws.call("read_file", {"path": "./" + PATH, "query": ""}).text == r.text
    # read_more before any read_file delivers the rest, which is the whole file
    fresh = Workspace("whole", PATH, prepared)
    assert fresh.call("read_more", {"path": PATH}).text == r.text
    assert fresh.call("read_more", {"path": PATH}).text == NOTHING_LEFT


def test_nodes_arm_read_file_and_read_more(prepared):
    assert [n.id for n in prepared.parsed.view(None)] == IDS
    ws = Workspace("nodes", PATH, prepared)
    r = ws.call("read_file", {"path": PATH, "query": "calibration sensor log"})
    expected = resolver.search(prepared.parsed, "calibration sensor log", k=4, known=set())
    assert r.text == SELECTED.format(d=1) + "\n" + expected.text
    assert r.meta["delivered"] == ["calibration"] and ws.known == {"calibration"}
    more = ws.call("read_more", {"path": PATH})
    rest = resolver.resolve_context(prepared.parsed, ["widget-handbook", "assembly", "storage", "disposal"],
                                    depth=0, known=set())
    assert more.text == "[rest of file: 4 sections]\n" + rest.text
    assert more.text.index("## Assembly") < more.text.index("## Storage")  # document order
    assert ws.known == set(IDS)
    assert ws.call("read_more", {"path": PATH}).text == NOTHING_LEFT


def test_nodes_arm_after_two_queries_and_whole_file_line(prepared):
    ws = Workspace("nodes", PATH, prepared)
    a = ws.call("read_file", {"path": PATH, "query": "bolts frame"})
    b = ws.call("read_file", {"path": PATH, "query": "dry room storage"})
    assert a.text.startswith(SELECTED.format(d=1)) and "## Assembly" in a.text
    assert b.text.startswith(SELECTED.format(d=1)) and "## Storage" in b.text
    more = ws.call("read_more", {"path": PATH})
    assert more.text.startswith("[rest of file: 3 sections]\n")
    assert more.meta["delivered"] == ["widget-handbook", "calibration", "disposal"]
    # a query that ends up delivering every section says so on the first line
    small = Prepared(Doc("s", "S", "# One\n\nalpha text\n\n## Two\n\nalpha more\n"))
    w2 = Workspace("nodes", PATH, small)
    r = w2.call("read_file", {"path": PATH, "query": "alpha"})
    assert r.text.split("\n")[0] == f"[whole file: {PATH}]" and r.meta["whole"] is True
    # nothing matches: the engine's message under its own first line
    w3 = Workspace("nodes", PATH, prepared)
    r = w3.call("read_file", {"path": PATH, "query": "zzzz qqqq"})
    assert r.text == "[no section matched the query]\nno node matches the query; call excerpt_index to see all rows"
    assert not r.error and w3.known == set()


def test_grep_arm(prepared):
    ws = Workspace("grep", PATH, prepared)
    lines = MD.split("\n")[:-1]
    r = ws.call("grep", {"path": PATH, "pattern": "WIDGETS? "})
    hits = [i for i, x in enumerate(lines, 1) if "widget " in x.lower() or "widgets " in x.lower()]
    assert r.text == "\n".join([f"[{PATH}: {len(lines)} lines, {len(hits)} matching]"]
                               + [f"{i}: {lines[i - 1]}" for i in hits])
    literal = ws.call("grep", {"path": PATH, "pattern": "bolts ("})
    assert literal.meta["literal"] is True and literal.text.startswith(f"[{PATH}: 21 lines, 0 matching]")
    many = Prepared(Doc("m", "M", "\n".join(f"row {i} " + "x" * 400 for i in range(50)) + "\n"))
    wm = Workspace("grep", PATH, many)
    r = wm.call("grep", {"path": PATH, "pattern": "row"})
    out = r.text.split("\n")
    assert out[0] == f"[{PATH}: 50 lines, 50 matching]" and len(out) == 42
    assert out[1] == "1: " + ("row 0 " + "x" * 400)[:300]
    assert out[-1] == "[10 more matches not shown]"


def test_read_lines(prepared):
    ws = Workspace("grep", PATH, prepared)
    lines = MD.split("\n")[:-1]
    r = ws.call("read_lines", {"path": PATH, "start": 5, "end": 8})
    assert r.text == "[lines 5-8 of 21]\n" + "\n".join(lines[4:8])
    assert ws.call("read_lines", {"path": PATH, "start": -3, "end": 2}).text == \
        "[lines 1-2 of 21]\n" + "\n".join(lines[:2])
    assert ws.call("read_lines", {"path": PATH, "start": 20, "end": 99.0}).text.startswith("[lines 20-21 of 21]")
    for bad in ({"path": PATH, "start": 30, "end": 40}, {"path": PATH, "start": 9, "end": 3},
                {"path": PATH, "start": "1", "end": 3}, {"path": PATH, "start": True, "end": 3}):
        r = ws.call("read_lines", bad)
        assert r.error and r.text.startswith("Invalid input for read_lines: ")


def test_index_arm_equals_the_plugin_server(prepared, tmp_path):
    root = tmp_path / "root"
    (root / "qasper").mkdir(parents=True)
    (root / PATH).write_text(MD, encoding="utf-8")
    server = Server(str(root))
    ws = Workspace("index", PATH, prepared)
    calls = [("excerpt_index", {"path": PATH, "query": "calibration log"}),
             ("excerpt_index", {"path": PATH}),
             ("excerpt_resolve", {"path": PATH, "ids": ["calibration", "nope"]}),
             ("excerpt_resolve", {"path": PATH, "ids": ["calibration", "storage"], "depth": 0}),
             ("excerpt_resolve", {"path": PATH, "ids": ["assembly"], "level": "dense", "query": "bolt"}),
             ("excerpt_resolve", {"path": PATH, "ids": []})]
    for name, args in calls:
        mine = ws.call(name, args)
        assert not mine.error
        assert mine.text == server.call(name, dict(args)), (name, args)
    assert ws.known == server.known[(root / PATH).resolve()]
    assert [t["name"] for t in tools.tools_for("index")] == ["excerpt_index", "excerpt_resolve"]
    assert tools.tools_for("index")[0]["input_schema"]["required"] == ["path"]


def test_errors(prepared):
    for arm, name, good in (("whole", "read_file", {"query": "x"}), ("grep", "grep", {"pattern": "x"}),
                            ("index", "excerpt_index", {"query": "x"})):
        ws = Workspace(arm, PATH, prepared)
        r = ws.call(name, {"path": "qasper/other.md", **good})
        assert r.error and r.text == f"No such file: qasper/other.md. The only file in the workspace is {PATH}."
        r = ws.call("delete_file", {"path": PATH})
        assert r.error and r.text.startswith("Unknown tool: delete_file. The available tools are ")
        assert ws.call(name, "not an object").error
        assert ws.call(name, {"query": "x", "pattern": "x"}).error  # no path
    ws = Workspace("nodes", PATH, prepared)
    assert ws.call("read_file", {"path": PATH}).text == "Invalid input for read_file: query must be a string"
    assert ws.call("read_file", {"path": PATH, "query": 3}).error
    index = Workspace("index", PATH, prepared)
    assert index.call("excerpt_resolve", {"path": PATH, "ids": "calibration"}).text == \
        "Invalid input for excerpt_resolve: ids must be a list of strings"
    assert index.call("excerpt_index", {"path": PATH, "query": 7}).error
    assert index.call("excerpt_resolve", {"path": PATH, "ids": ["calibration"], "depth": "deep"}).error
    assert Workspace("grep", PATH, prepared).call("grep", {"path": PATH, "pattern": "x" * 1001}).error


def test_tool_cap_in_a_session(tmp_path):
    run = make_run(tmp_path, [block(arms=("nodes",), later=1)], tool_cap=3)
    client = FakeClient(clock=FakeClock(), faults=[Fault("loop", lambda i: i.purpose == "lookup", 99)])
    r, client, _ = make_runner(run, client)
    assert r.run() == 0  # tool_cap is a finished status
    (s,) = sessions_by_id(records(run.run_dir)).values()
    end = s["end"]
    assert (end.status, end.lookup_calls, end.tool_messages, end.later_done) == ("tool_cap", 5, 4, 0)
    by_message = {}
    for t in s["tools"]:
        by_message.setdefault(t.message_index, []).append(t)
    assert sorted(by_message) == [1, 2, 3, 4]
    assert all(not t.error for m in (1, 2, 3) for t in by_message[m])
    capped = by_message[4]
    assert all(t.error and t.result_sha256 == hashlib.sha256(BUDGET_ERROR.encode()).hexdigest()
               for t in capped)
    last_request = session_requests(client, s["start"].nonce)[-1][0]
    blocks = last_request["messages"][-1]["content"]
    assert all(b["content"] == BUDGET_ERROR and b["is_error"] is True for b in blocks)
    assert end.evidence is not None  # judged on the real results only


def test_parallel_tool_calls_are_answered_in_one_message(tmp_path):
    run = make_run(tmp_path, [block(arms=("nodes",), later=1)])
    client = FakeClient(clock=FakeClock(), faults=[Fault("parallel", lambda i: i.purpose == "lookup")])
    r, client, _ = make_runner(run, client)
    assert r.run() == 0
    (s,) = sessions_by_id(records(run.run_dir)).values()
    pairs = session_requests(client, s["start"].nonce)
    uses = [b for b in pairs[0][1].content if b["type"] == "tool_use"]
    assert [u["name"] for u in uses] == ["read_file", "read_more"]
    results = pairs[1][0]["messages"][-1]
    assert results["role"] == "user"
    assert [b["tool_use_id"] for b in results["content"]] == [u["id"] for u in uses]
    assert [(t.call_index, t.message_index, t.name) for t in s["tools"]][:2] == [
        (0, 1, "read_file"), (0, 1, "read_more")]
    assert s["end"].tool_messages == 1 and s["end"].status == "ok"
    assert s["end"].first_tokens_est == s["end"].delivered_tokens_est > 0


def test_tool_descriptions_are_the_briefs():
    read = {t["name"]: t for t in tools.tools_for("read")}
    assert read["read_file"]["description"] == (
        "Read a file from the workspace. Small files are returned whole. For larger files the tool "
        "may return only the sections most relevant to your query. The first line of the result "
        "says whether you got the whole file or selected sections.")
    assert read["read_file"]["input_schema"]["required"] == ["path", "query"]
    assert read["read_file"]["input_schema"]["properties"]["query"]["description"] == (
        "What you are looking for, in a few words or a sentence.")
    assert read["read_more"]["description"] == (
        "Return the sections of a file that earlier read_file calls in this session did not deliver.")
    assert [t["name"] for t in tools.tools_for("grep")] == ["grep", "read_lines"]
