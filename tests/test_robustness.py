"""Input that once stopped the server, crashed a function or took minutes."""
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import excerpt
from excerpt import cli, parse, resolver, validate
from excerpt.mcp_server import Server
from excerpt.text import atx_heading

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
BOM = b"\xef\xbb\xbf"


# ------------------------------------------------------------ server: bad requests

def tool(name, mid=1, **arguments):
    return {"jsonrpc": "2.0", "id": mid, "method": "tools/call",
            "params": {"name": name, "arguments": {"path": "runbook.exc", **arguments}}}


def search(**arguments):
    return tool("excerpt_search", **{"query": "install", **arguments})


def resolve(**arguments):
    return tool("excerpt_resolve", **{"ids": ["install"], **arguments})


def request(params, method="tools/call"):
    return {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}


GOOD = tool("excerpt_resolve", mid="good", ids=["concept-virtualenv"])

BAD_ARGUMENTS = [  # (argument that the message names, request)
    *[("path", search(path=v)) for v in (None, 5, [], {}, "", "a\0.md")],
    *[("query", search(query=v)) for v in (None, "", 5, 0, True, ["a"], {})],
    *[("query", tool(name, query=5)) for name in ("excerpt_index", "excerpt_read")],
    *[("k", search(k=v)) for v in ([1], "x", "3", {}, True, False, 1.5, 0, -1, 21, 1e400)],
    *[("passages", search(passages=v)) for v in ("x", [], {}, True, 0.5, -1, 11)],
    *[("query", resolve(query=v)) for v in (5, {})],
    *[("ids", resolve(ids=v)) for v in (None, "install", 5, {}, [1], [None])],
    *[("depth", resolve(depth=v)) for v in ({}, [], "x", False, 2.5, -1, 11)],
    *[("level", resolve(level=v)) for v in (3, [], {}, "brief", "")],
]

BAD_PARAMS = [  # (what the message names, request)
    *[("params", request(v)) for v in (3, "x", [1], True)],
    *[("params", request(v, "initialize")) for v in (3, "x", [1])],
    *[("name", request({"name": v, "arguments": {}})) for v in (5, None, [], {})],
    ("name", request(None)),
    *[("arguments", request({"name": "excerpt_search", "arguments": v}))
      for v in ([], [1], 3, "x", False)],
]


def serve(server, *messages):
    """The answers to messages, each a value to write as JSON or a line as it is."""
    lines = [m if isinstance(m, str) else json.dumps(m) for m in messages]
    out = io.StringIO()
    server.serve(io.StringIO("".join(line + "\n" for line in lines)), out)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def check_good(answer):
    assert answer["id"] == "good" and answer["result"]["isError"] is False
    assert answer["result"]["content"][0]["text"].startswith("--- node: concept-virtualenv")


@pytest.mark.parametrize("argument, message", BAD_ARGUMENTS)
def test_bad_argument_is_a_tool_error(argument, message):
    bad, good = serve(Server(str(EXAMPLES)), message, GOOD)
    assert bad["id"] == 1 and bad["result"]["isError"] is True
    assert bad["result"]["content"][0]["text"].startswith(f"error: {argument} ")
    check_good(good)


@pytest.mark.parametrize("part, message", BAD_PARAMS)
def test_malformed_request_is_invalid_params(part, message):
    bad, good = serve(Server(str(EXAMPLES)), message, GOOD)
    assert bad["id"] == 1 and bad["error"]["code"] == -32602
    assert bad["error"]["message"].startswith(f"invalid params: {part} must be ")
    check_good(good)


@pytest.mark.parametrize("line", [
    "not json", "[" * 100_000, '{"id": ' + "1" * 10_000 + ", ",
], ids=["text", "deep nesting", "long number"])
def test_line_that_cannot_be_parsed(line):
    bad, good = serve(Server(str(EXAMPLES)), line, GOOD)
    assert bad["id"] is None and bad["error"]["code"] == -32700
    check_good(good)


def test_messages_without_an_answer():
    answers = serve(Server(str(EXAMPLES)), [], 3, None, "",
                    {"method": "tools/call", "params": 3}, {"id": 4}, GOOD)
    check_good(*answers)


def test_values_at_the_limits_and_null_are_accepted():
    server = Server(str(EXAMPLES), session=False)

    def text(message):
        answer, = serve(server, message)
        assert answer["result"]["isError"] is False
        return answer["result"]["content"][0]["text"]

    doc = excerpt.load(EXAMPLES / "runbook.exc")
    assert text(search(k=20, passages=10)) == \
        excerpt.search(doc, "install", k=20, passages=10).text
    assert text(search(k=1, passages=0)) == excerpt.search(doc, "install", k=1).text
    assert text(search(k=2.0)) == excerpt.search(doc, "install", k=2).text
    assert text(search(k=None, passages=None)) == excerpt.search(doc, "install").text
    for depth in (0, 10):
        assert text(resolve(depth=depth)) == excerpt.resolve(doc, ["install"], depth=depth).text
    assert text(resolve(level="dense")) == excerpt.resolve(doc, ["install"], level="dense").text
    assert text(resolve(depth=None, level=None, query=None)) == \
        excerpt.resolve(doc, ["install"]).text


def test_unexpected_exception_is_an_internal_error(monkeypatch):
    server = Server(str(EXAMPLES))
    call = server.call

    def fail_once(name, args):
        monkeypatch.setattr(server, "call", call)
        raise KeyError("boom")

    monkeypatch.setattr(server, "call", fail_once)
    bad, good = serve(server, search(), GOOD)
    assert bad["id"] == 1 and bad["error"]["code"] == -32603
    assert "KeyError" in bad["error"]["message"]
    check_good(good)


def test_server_process_survives_bad_requests():
    messages = [m for _, m in BAD_ARGUMENTS + BAD_PARAMS]
    lines = [json.dumps(m).encode() for m in messages]
    lines.append(b'{"id": 1, "method": "tools/call", "params": {"name": "\xff"}}')  # not UTF-8
    # A lone surrogate is valid JSON, and cannot be written as UTF-8.
    lines.append(json.dumps(resolve(ids=["\ud800"])).encode())
    lines.append(json.dumps(GOOD).encode())
    proc = subprocess.run(
        [sys.executable, "-m", "excerpt.mcp_server", "--root", str(EXAMPLES)],
        input=b"\n".join(lines) + b"\n", capture_output=True, timeout=60,
        env=dict(os.environ, PYTHONPATH=str(ROOT / "src"), PYTHONIOENCODING="utf-8:strict"))
    assert proc.returncode == 0 and proc.stderr == b""
    answers = [json.loads(line) for line in proc.stdout.decode("utf-8").splitlines()]
    assert len(answers) == len(lines)
    assert all("error" in a or a["result"]["isError"] for a in answers[:-2])
    assert answers[-2]["result"]["content"][0]["text"] == "missing: \ud800"
    check_good(answers[-1])


# ------------------------------------------------------------ byte order mark

@pytest.fixture(params=["handbook.md", "runbook.exc", "heading.md"])
def with_and_without_bom(request, tmp_path):
    source = EXAMPLES / request.param
    content = source.read_bytes() if source.exists() else b"# First\n\ntext\n\n# Second\n\nmore\n"
    pair = []
    for folder, prefix in (("bom", BOM), ("plain", b"")):
        path = tmp_path / folder / request.param
        path.parent.mkdir()
        path.write_bytes(prefix + content)
        pair.append(path)
    return pair


def test_bom_is_skipped_by_load(with_and_without_bom):
    marked, plain = with_and_without_bom
    doc = excerpt.load(plain)
    assert excerpt.load(marked) == resolver.load(marked) == resolver.load(plain) == doc
    for encoding in ("utf-8", "UTF8", "utf-8-sig"):
        assert excerpt.load(marked, encoding=encoding) == doc
        assert excerpt.load(plain, encoding=encoding) == doc


def test_bom_is_skipped_by_the_command(with_and_without_bom, capsys):
    def run(path, command, *options):
        status = cli.main([command, str(path), *options])
        return status, capsys.readouterr()

    for command in (["index"], ["read"], ["stats"], ["search", "text"], ["transpile"],
                    ["render"], ["validate"]):
        marked, plain = (run(path, *command) for path in with_and_without_bom)
        assert marked == plain
    for path in with_and_without_bom:
        assert cli.main(["fmt", str(path)]) == 0
    marked, plain = with_and_without_bom
    assert marked.read_bytes() == plain.read_bytes()


def test_bom_is_skipped_by_the_server(with_and_without_bom):
    marked, plain = (
        serve(Server(str(path.parent)),
              tool("excerpt_index", path=path.name), tool("excerpt_read", path=path.name))
        for path in with_and_without_bom)
    assert marked == plain and not marked[0]["result"]["isError"]


# ------------------------------------------------------------ long and slow input

def requires(targets):
    return parse("".join(f"::node[id={node}]\n::edges\n->[:requires] {target}\n::end\n::end\n"
                         for node, target in targets))


def test_validate_long_chain_and_cycle():
    n = 5000
    chain = [(f"n{i}", f"n{i + 1}") for i in range(n)]
    assert validate(requires(chain)) == [
        ("warning", "W020", f"node n{n - 1}: edge names unknown node n{n}")]
    assert validate(requires(chain[:-1] + [(f"n{n - 1}", "n0")])) == [
        ("warning", "W021", "requires edges form a cycle through n0")]


def test_the_cycle_warning_names_where_the_walk_began():
    # b and c form the cycle; a, the first node with a requires edge, leads to it.
    assert validate(requires([("a", "b"), ("b", "c"), ("c", "b")])) == [
        ("warning", "W021", "requires edges form a cycle through a")]
    assert validate(requires([("a", "d"), ("d", "e"), ("e", "e")]))[-1][2].endswith("through a")
    # A walk that ended without a cycle is not named, nor are two ways to one node a cycle.
    late = [("a", "d"), ("d", "e"), ("b", "d"), ("c", "b"), ("e", "end")]
    assert [code for _, code, _ in validate(requires(late))] == ["W020"]
    assert validate(requires(late + [("x", "y"), ("y", "x")]))[-1][2].endswith("through x")


@pytest.mark.parametrize("text, count, last", [
    ("# a" + " " * 20_000 + "b\n", 1, "a-b"),
    ("# Same\n\ntext\n\n" * 16_000, 16_000, "same-16000"),
], ids=["spaces in a heading", "one heading 16,000 times"])
def test_slow_documents(text, count, last):
    began = time.perf_counter()
    doc = excerpt.loads(text)
    assert time.perf_counter() - began < 2
    assert len(doc.nodes) == count and doc.nodes[-1].id == last


@pytest.mark.parametrize("line, heading", [
    ("# a", (1, "a")), ("   ###### a", (6, "a")), ("    # a", None), ("####### a", None),
    ("#a", None), ("#", (1, "")), ("#\t", (1, "")), ("# a #", (1, "a")), ("# a ## \t", (1, "a")),
    ("# a#", (1, "a#")), ("# a # b", (1, "a # b")), ("# a # #", (1, "a #")),
    ("# #", (1, "#")), ("# ##  ", (1, "##")), ("#  # #", (1, "#")), ("# a\u00a0", (1, "a")),
    ("# a\n", (1, "a")), ("# a\nb", None),
])
def test_heading_lines(line, heading):
    assert atx_heading(line) == heading
