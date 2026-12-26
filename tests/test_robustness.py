"""Input that once stopped the server, crashed a function or took minutes."""
import io
import json
import os
import queue
import random
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import excerpt
from excerpt import cli, mcp_server, parse, resolver, validate
from excerpt.mcp_server import Server
from excerpt.model import _COND_RE
from excerpt.text import atx_heading
from excerpt.transpile import _ANCHOR, _TABLE_DELIM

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
    *[("k", search(k=v)) for v in ([1], "x", "3", {}, True, False, 1.5, -1, 21, 1e400)],
    *[("passages", search(passages=v)) for v in ("x", [], {}, True, 0.5, -1, 11)],
    *[("query", resolve(query=v)) for v in (5, {})],
    *[("ids", resolve(ids=v)) for v in (None, "install", 5, {}, [1], [None])],
    *[("depth", resolve(depth=v)) for v in ({}, [], "x", False, 2.5, -1, 11)],
    *[("level", resolve(level=v)) for v in (3, 0, False, [], {}, "brief", "Dense", "FULL")],
]

BAD_PARAMS = [  # (what the message names, request)
    *[("params", request(v, method)) for v in (3, "x", [1], True, 0, "", [], False)
      for method in ("tools/call", "initialize")],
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
    notification = {"method": "tools/call", "params": 3}
    answers = serve(Server(str(EXAMPLES)), "", notification, {"id": 4}, {"id": 5, "result": {}},
                    [notification], [notification, {"id": 4}], GOOD)
    check_good(*answers)


def test_messages_that_are_no_object():
    *bad, good = serve(Server(str(EXAMPLES)), [], 3, None, '"text"', True, GOOD)
    assert [(a["id"], a["error"]["code"]) for a in bad] == [(None, -32600)] * 5
    check_good(good)


def test_batch():
    ping = {"jsonrpc": "2.0", "id": 7, "method": "ping"}
    pong = {"jsonrpc": "2.0", "id": 7, "result": {}}
    batch, single, good = serve(
        Server(str(EXAMPLES)),
        [ping, {"method": "notifications/x"}, 3, [ping], search(k="x"), GOOD], [ping], GOOD)
    assert batch[0] == pong and single == [pong]
    assert [(a["id"], a["error"]["code"]) for a in batch[1:3]] == [(None, -32600)] * 2
    assert batch[3]["id"] == 1 and batch[3]["result"]["isError"] is True
    check_good(batch[4])
    check_good(good)
    assert len(batch) == 5


@pytest.mark.parametrize("mid", ["NaN", "Infinity", "-Infinity", "1e400", "[NaN]", "{}", "true"])
def test_id_that_is_no_string_or_finite_number(mid):
    bad, batch, good = serve(
        Server(str(EXAMPLES)), f'{{"id": {mid}, "method": "ping"}}',
        f'[{{"id": {mid}, "method": "nope"}}]', GOOD)
    assert bad["id"] is None and bad["error"]["code"] == -32600 and batch == [bad]
    check_good(good)


@pytest.mark.parametrize("mid", [0, -1, 1.5, "", "a"])
def test_id_is_returned_as_it_is(mid):
    answer, = serve(Server(str(EXAMPLES)), {"id": mid, "method": "ping"})
    assert answer == {"jsonrpc": "2.0", "id": mid, "result": {}}


def test_unknown_tool_is_reported_first():
    for arguments in ({}, {"path": 5}, {"path": "absent.md"}, {"path": "runbook.exc"}):
        answer, = serve(Server(str(EXAMPLES)), request({"name": "nope", "arguments": arguments}))
        assert answer["result"] == {
            "content": [{"type": "text", "text": "error: unknown tool: nope"}], "isError": True}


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
    # Placeholders that some clients send for an option that is not given.
    assert text(search(k=0)) == text(search(k=0.0)) == excerpt.search(doc, "install").text
    assert text(resolve(level="", query="")) == excerpt.resolve(doc, ["install"]).text
    assert text(resolve(ids=[])) == "(nothing to deliver)"
    # `passages` may be larger than `k`: it counts within a node, not nodes.
    handbook, query = excerpt.load(EXAMPLES / "handbook.md"), "deploy to production and staging"
    one, two = (excerpt.search(handbook, query, k=1, passages=n).text for n in (1, 2))
    assert text(search(path="handbook.md", query=query, k=1, passages=2)) == two != one


def test_arguments_may_be_null():
    answer, = serve(Server(str(EXAMPLES)), request({"name": "excerpt_index", "arguments": None}))
    assert answer["result"]["content"][0]["text"] == "error: path must be a non-empty string"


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


# ------------------------------------------------------------ server: the process

def start(root, **env):
    environ = {k: v for k, v in os.environ.items()
               if not k.startswith(("LC_", "PYTHON")) and k != "LANG"}
    return subprocess.Popen(
        [sys.executable, "-m", "excerpt.mcp_server", "--root", str(root)],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=dict(environ, PYTHONPATH=str(ROOT / "src"), **env))


@pytest.mark.parametrize("env", [
    {"PYTHONIOENCODING": "cp1252:strict"}, {"LANG": "C"},
    {"LC_ALL": "POSIX"}, {"PYTHONIOENCODING": "utf-16"},
], ids=["cp1252", "LANG=C", "POSIX", "utf-16"])
def test_server_speaks_utf8(tmp_path, env):
    text = "# Caf\u00e9\n\nna\u00efve \u2014 it\u2019s \u65e5\u672c \U0001f600\n"
    (tmp_path / "r\u00e9sum\u00e9.md").write_text(text, encoding="utf-8")
    messages = [tool("excerpt_read", path="r\u00e9sum\u00e9.md", query="caf\u00e9"),
                tool("excerpt_resolve", path="r\u00e9sum\u00e9.md", ids=["\udce9"]),
                tool("excerpt_resolve", path="r\u00e9sum\u00e9.md", ids=["\u00e9"])]
    lines = [json.dumps(messages[0], ensure_ascii=False), json.dumps(messages[1]),
             json.dumps(messages[2], ensure_ascii=False)]
    with start(tmp_path, **env) as process:
        out, err = process.communicate("".join(s + "\n" for s in lines).encode("utf-8"), timeout=60)
    assert process.returncode == 0 and err == b""
    out = out.decode("utf-8").split("\n")  # strict, and no carriage returns
    assert out.pop() == "" and len(out) == 3
    read, half, missing = [json.loads(line)["result"]["content"][0]["text"] for line in out]
    assert "na\u00efve \u2014 it\u2019s \u65e5\u672c \U0001f600" in read and "\u2014" in out[0]
    assert half == "missing: \udce9" and out[1].isascii()
    assert missing == "missing: \u00e9" and "missing: \u00e9" in out[2]


def test_each_answer_is_flushed():
    with start(EXAMPLES) as process:
        answers = queue.Queue()
        threading.Thread(target=lambda: answers.put(process.stdout.readline()), daemon=True).start()
        try:
            process.stdin.write(json.dumps(GOOD).encode() + b"\n")
            process.stdin.flush()
            check_good(json.loads(answers.get(timeout=30)))  # the input is still open
        finally:
            process.kill()


def test_main_leaves_the_streams_of_the_process_open(monkeypatch):
    stdin, stdout = (io.TextIOWrapper(io.BytesIO(b), encoding="ascii")
                     for b in (json.dumps(GOOD).encode(), b""))
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", stdout)
    assert mcp_server.main(["--root", str(EXAMPLES)]) == 0
    assert not stdin.closed and not stdout.closed
    check_good(json.loads(stdout.buffer.getvalue()))


# ------------------------------------------------------------ server: files and session

def text_of(server, name, **arguments):
    answer, = serve(server, tool(name, **arguments))
    return answer["result"]["content"][0]["text"], answer["result"]["isError"]


def test_files_that_cannot_be_read_are_tool_errors(tmp_path, monkeypatch):
    server = Server(str(tmp_path))
    (tmp_path / "latin.md").write_bytes(b"# Gr\xf6\xdfe\n")
    (tmp_path / "good.md").write_bytes(b"# Good\n")
    for name, target in (("loop.md", "loop.md"), ("a.md", "b.md"), ("b.md", "a.md")):
        os.symlink(target, tmp_path / name)
    for path in ("latin.md", "loop.md", "a.md"):
        text, failed = text_of(server, "excerpt_index", path=path)
        assert failed and text.startswith("error: ")

    def refuse(path, flags):
        raise PermissionError(13, "Permission denied", path)

    monkeypatch.setattr(mcp_server, "_open_no_follow", refuse)  # root may read every file
    text, failed = text_of(server, "excerpt_index", path="good.md")
    assert failed and "Permission denied" in text


@pytest.mark.skipif(not hasattr(os, "O_NOFOLLOW"), reason="the platform cannot refuse a link")
def test_link_put_in_place_after_the_check_is_not_followed(tmp_path, monkeypatch):
    (tmp_path / "secret.md").write_text("# hunter2\n")
    path = tmp_path / "docs" / "a.md"
    path.parent.mkdir()
    path.write_text("# A\n")
    is_file = Path.is_file

    def swap(self):
        found = is_file(self)
        path.unlink()
        path.symlink_to(tmp_path / "secret.md")
        return found

    server = Server(str(path.parent))
    monkeypatch.setattr(Path, "is_file", swap)
    text, failed = text_of(server, "excerpt_read", path="a.md")
    assert failed and "hunter2" not in text


def test_link_inside_the_root_and_upper_case_suffix(tmp_path):
    (tmp_path / "GUIDE.MD").write_text("# Guide\n")
    os.symlink("GUIDE.MD", tmp_path / "link.md")
    for path in ("GUIDE.MD", "link.md"):
        assert text_of(Server(str(tmp_path)), "excerpt_index", path=path) == ("guide|", False)


@pytest.mark.parametrize("root, path, inside", [
    ("docs", "../docs/a.md", True), ("docs", "../docs-2/a.md", False), ("docs", "../a.md", False),
    ("docs", "sub/a.md", True), ("/", "{tmp}/docs/a.md", True), ("docs", "{tmp}/docs/a.md", True),
])
def test_what_is_inside_the_root(tmp_path, root, path, inside):
    for folder in ("docs/sub", "docs-2"):
        (tmp_path / folder).mkdir(parents=True)
    for file in ("a.md", "docs/a.md", "docs/sub/a.md", "docs-2/a.md"):
        (tmp_path / file).write_text("# A\n")
    text, failed = text_of(Server(str(tmp_path / root)), "excerpt_index",
                           path=path.format(tmp=tmp_path))
    assert (text, failed) == (("a|", False) if inside
                              else ("error: path is outside the server root", True))


CHAIN = "::node[id=base]\n{}\n::end\n::node[id=top]\n::edges\n->[:requires] base\n::end\n::end\n"


def test_changed_file_is_read_again_and_sent_again(tmp_path):
    path = tmp_path / "a.exc"
    path.write_text(CHAIN.format("Old."))
    server = Server(str(tmp_path))
    assert "Old." in text_of(server, "excerpt_resolve", path="a.exc", ids=["base"])[0]
    assert "already delivered" in text_of(server, "excerpt_resolve", path="a.exc", ids=["top"])[0]
    path.write_text(CHAIN.format("New."))
    os.utime(path, (1, 1))  # whatever the clock of the file system resolves
    text, _ = text_of(server, "excerpt_resolve", path="a.exc", ids=["top"])
    assert "New." in text and "already delivered" not in text


def test_what_was_delivered_is_kept_per_file(tmp_path):
    for name in ("a.exc", "b.exc"):
        (tmp_path / name).write_text(CHAIN.format("Text."))
    server = Server(str(tmp_path))
    text_of(server, "excerpt_resolve", path="a.exc", ids=["base"])
    assert "Text." in text_of(server, "excerpt_resolve", path="b.exc", ids=["top"])[0]
    assert "Text." not in text_of(server, "excerpt_resolve", path="a.exc", ids=["top"])[0]


@pytest.mark.parametrize("name, arguments", [
    ("excerpt_resolve", {"ids": ["install"]}), ("excerpt_search", {"query": "install"}),
    ("excerpt_read", {}),
])
def test_failed_call_does_not_count_as_delivered(tmp_path, name, arguments):
    log = tmp_path / "log"
    log.mkdir()  # a folder cannot be written as a file
    server = Server(str(EXAMPLES), audit_log=str(log))
    text, failed = text_of(server, name, **arguments)
    assert failed and "node:" not in text
    log.rmdir()
    text, failed = text_of(server, "excerpt_resolve", ids=["configure"])
    assert not failed and "already delivered" not in text
    text, _ = text_of(server, "excerpt_resolve", ids=["configure"])
    assert "already delivered" in text


def test_query_of_resolve_turns_on_conditional_edges(tmp_path):
    (tmp_path / "a.exc").write_text(CHAIN.format("Text.").replace(
        ":requires]", ":requires condition='query contains Vault']"))
    server = Server(str(tmp_path), session=False)
    for query, sent in ((None, False), ("region", False), ("open the vault", True)):
        text, _ = text_of(server, "excerpt_resolve", path="a.exc", ids=["top"], query=query)
        assert ("Text." in text) is sent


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


def test_only_one_mark_is_dropped_and_only_in_utf8(tmp_path, capsys):
    path = tmp_path / "a.md"
    path.write_bytes(BOM + BOM + b"# A\n")
    # The second mark is text, which hides the heading.
    ids = [[node.id for node in doc.nodes] for doc in (excerpt.load(path), resolver.load(path))]
    assert ids == [["_preamble"]] * 2
    assert cli.main(["render", str(path)]) == 0
    assert capsys.readouterr().out == "\ufeff# A\n"
    assert text_of(Server(str(tmp_path)), "excerpt_read", path="a.md")[0].endswith("\ufeff# A")
    path.write_bytes(BOM + b"# A\n")
    assert excerpt.load(path, encoding="cp1252").nodes[0].id == "_preamble"
    path.write_bytes("\ufeff# A\n".encode("utf-16-le"))
    assert excerpt.load(path, encoding="utf-16-le").nodes[0].id == "_preamble"


def test_part_of_a_mark_is_an_error_everywhere(tmp_path):
    path = tmp_path / "a.md"
    path.write_bytes(BOM[:2])
    with pytest.raises(UnicodeDecodeError):
        excerpt.load(path)
    for command in (["index"], ["read"], ["stats"], ["search", "text"], ["transpile"],
                    ["render"], ["validate"], ["fmt"]):
        with pytest.raises(UnicodeDecodeError):
            cli.main([command[0], str(path), *command[1:]])
    text, failed = text_of(Server(str(tmp_path)), "excerpt_read", path="a.md")
    assert failed and "can't decode" in text
    assert path.read_bytes() == BOM[:2]


def test_mark_is_not_written_back(tmp_path):
    path, out = tmp_path / "a.exc", tmp_path / "out"
    shutil.copy(EXAMPLES / "runbook.exc", path)
    path.write_bytes(BOM + path.read_bytes())
    for command in ("transpile", "render", "fmt"):
        assert cli.main([command, str(path), "-o", str(out)]) == 0
        assert out.read_bytes() and BOM not in out.read_bytes()
    assert cli.main(["fmt", str(path)]) == 0
    assert path.read_bytes() == out.read_bytes()


# ------------------------------------------------------------ long and slow input

LIMIT = 20  # seconds: far above what a busy machine needs, below what the old code took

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
    ("# a" + " " * 40_000 + "b\n", 1, "a-b"),
    ("# Same\n\ntext\n\n" * 32_000, 32_000, "same-32000"),
    ("# A\n\n" + "](#" * 40_000 + "\n", 1, "a"),
    ("# A\n\n| a |\n|-" + " " * 100_000 + "x\n", 1, "a"),
    ("# A\n\n| a |\n" + " " * 100_000 + "x|\n", 1, "a"),
], ids=["spaces in a heading", "one heading 32,000 times", "open links", "spaces in a table",
        "spaces before a table"])
def test_slow_documents(text, count, last):
    began = time.perf_counter()
    doc = excerpt.loads(text)
    assert time.perf_counter() - began < LIMIT
    assert len(doc.nodes) == count and doc.nodes[-1].id == last


def test_slow_requests(tmp_path):
    (tmp_path / "a.exc").write_text(
        CHAIN.format("Text.").replace(
            ":requires]", f":requires condition='query contains a{' ' * 100_000}b']"))
    began = time.perf_counter()
    text, failed = text_of(Server(str(tmp_path)), "excerpt_resolve", path="a.exc", ids=["top"])
    assert not failed and "Text." not in text
    text, failed = text_of(Server(str(tmp_path)), "excerpt_index", path="a/" * 100_000 + "a.md")
    assert failed
    ids = [f"n{i}" for i in range(100_000)]
    text, _ = text_of(Server(str(EXAMPLES)), "excerpt_resolve", ids=ids + ids[::-1])
    assert text == "missing: " + ", ".join(ids)
    assert time.perf_counter() - began < LIMIT


def test_linear_patterns_match_what_the_first_ones_did():
    # The patterns of 0.1.0, which took quadratic time on some lines.
    table = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
    anchor = re.compile(r"\]\(#([^)\s]+)\)")
    condition = re.compile(r"^\s*query\s+contains\s+(.+?)\s*$", re.I)
    rng = random.Random(7)
    matched = [0, 0, 0]
    for _ in range(20_000):
        line = "".join(rng.choices(["|", "|", "-", "--", ":", " ", "\t", "\u00a0", "a"],
                                   k=rng.randint(1, 9)))
        assert bool(_TABLE_DELIM.match(line)) == bool(table.match(line)), line
        matched[0] += bool(table.match(line))
        line = "".join(rng.choices(["](#", "](#", ")", ")", "a", "b-c", "(", "]", " "],
                                   k=rng.randint(1, 12)))
        assert [a for a, closed in _ANCHOR.findall(line) if closed] == anchor.findall(line), line
        matched[1] += bool(anchor.search(line))
        line = "Query contains" + "".join(rng.choices([" ", " ", "\t", "\n", "a", "b"],
                                                      k=rng.randint(0, 7)))
        old, new = condition.match(line), _COND_RE.match(line)
        assert (old and old.group(1)) == (new and new.group(1)), line
        matched[2] += bool(old)
    assert min(matched) > 1000


@pytest.mark.parametrize("titles, ids", [
    (["Setup", "Setup 2", "Setup"], ["setup", "setup-2", "setup-3"]),
    (["Setup", "Setup", "Setup 2"], ["setup", "setup-2", "setup-2-2"]),
    (["Setup 2", "Setup", "Setup", "Setup"], ["setup-2", "setup", "setup-3", "setup-4"]),
    (["Setup", "Setup 3", "Setup", "Setup", "Setup"],
     ["setup", "setup-3", "setup-2", "setup-4", "setup-5"]),
    (["A", "A 2", "A 2 2", "A", "A", "A 2", "A 2"],
     ["a", "a-2", "a-2-2", "a-3", "a-4", "a-2-3", "a-2-4"]),
    (["A", "A", "A", "A 2", "A 2", "A 3", "A"],
     ["a", "a-2", "a-3", "a-2-2", "a-2-3", "a-3-2", "a-4"]),
])
def test_numbers_of_repeated_headings(titles, ids):  # as in 0.1.0
    doc = excerpt.loads("".join(f"# {title}\n\ntext\n\n" for title in titles))
    assert [node.id for node in doc.nodes] == ids


@pytest.mark.parametrize("line, heading", [
    ("# a", (1, "a")), ("   ###### a", (6, "a")), ("    # a", None), ("####### a", None),
    ("#a", None), ("#", (1, "")), ("#\t", (1, "")), ("# a #", (1, "a")), ("# a ## \t", (1, "a")),
    ("# a#", (1, "a#")), ("# a # b", (1, "a # b")), ("# a # #", (1, "a #")),
    ("# #", (1, "#")), ("# ##  ", (1, "##")), ("#  # #", (1, "#")), ("# a\u00a0", (1, "a")),
    ("# a\t#", (1, "a")), ("# a\t##\t", (1, "a")), ("#\ta\t#", (1, "a")),
    ("# a\u00a0#", (1, "a\u00a0#")),
    ("# a\n", (1, "a")), ("# a\nb", None),
])
def test_heading_lines(line, heading):
    assert atx_heading(line) == heading
