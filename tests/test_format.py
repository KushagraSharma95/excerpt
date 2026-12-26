"""Parsing, serialization, Markdown compatibility and validation."""
from pathlib import Path

from excerpt import parse, serialize, validate
from excerpt.cli import main
from excerpt.model import RESERVED
from excerpt.parser import parse_tag

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "runbook.exc"


def same(a, b):
    assert [(n.id, n.attrs, n.implicit, [(x.kind, x.lines, x.attrs) for x in n.blocks])
            for n in a.nodes] == \
           [(n.id, n.attrs, n.implicit, [(x.kind, x.lines, x.attrs) for x in n.blocks])
            for n in b.nodes]


def test_reserved_names():
    assert len(RESERVED) == 22


def test_example_parses_and_validates():
    doc = parse(EXAMPLE.read_text())
    assert validate(doc) == []
    assert [n.id for n in doc.nodes] == [
        "concept-virtualenv", "install", "api-keys", "api-keys", "configure",
        "deploy-prod", "troubleshoot"]
    install = doc.lookup("install")
    assert install.type == "step" and install.attrs["entry"] == "true"
    assert [b.kind for b in install.blocks] == ["dense", "steps", "warning", "edges"]
    assert [(e.label, e.dst) for e in install.declared_edges()] == [
        ("requires", "concept-virtualenv"), ("precedes", "configure")]


def test_role_variants():
    doc = parse(EXAMPLE.read_text())
    assert doc.lookup("api-keys") is None
    assert "Vault" in doc.lookup("api-keys", "orchestrator").blocks[-1].text()
    assert "get_secret" in doc.lookup("api-keys", "worker").blocks[-1].text()


def test_serialize_round_trip():
    doc = parse(EXAMPLE.read_text())
    again = parse(serialize(doc))
    same(doc, again)
    assert serialize(again) == serialize(doc)


def test_tag_lines():
    assert parse_tag("::end # install") == ("end", {})
    assert parse_tag("   ::node[id=a type=step entry]") == (
        "node", {"id": "a", "type": "step", "entry": "true"})
    assert parse_tag("    ::end") is None            # four spaces: content
    assert parse_tag("::nonsense") is None           # not a reserved name
    assert parse_tag("::end is near") is None        # trailing prose
    assert parse_tag('::code[open="a \\"b\\" \'c\' ]"]') == (
        "code", {"open": "a \"b\" 'c' ]"})


def test_any_markdown_is_a_document():
    md = "intro\n\n# Title\n\ntext\n\n## Part\n\nmore\n\n### Deep\n\nx\n\n## Part\n\ny\n"
    doc = parse(md)
    assert [n.id for n in doc.nodes] == ["_preamble", "title", "part", "part-2"]
    assert all(n.implicit for n in doc.nodes)
    assert validate(doc) == []
    assert serialize(doc) == md


def test_fences_hide_tags_and_headings():
    md = "# A\n\n```\n::node[id=x]\n# not a heading\n::end\n```\n\n## B\n"
    doc = parse(md)
    assert [n.id for n in doc.nodes] == ["a", "b"]


def test_backslash_escape():
    text = "::node[id=a]\n\\::end\n\\\\::node[id=b]\n```\n::end\n```\n::end\n"
    doc = parse(text)
    assert doc.diagnostics == []
    assert doc.nodes[0].blocks[0].lines == ["::end", "\\::node[id=b]", "```", "::end", "```"]
    same(doc, parse(serialize(doc)))


def test_unclosed_fence_is_serialized_raw():
    doc = parse("::node[id=a]\n::full[raw]\n```sh\necho hi\n\\::end\n::end\n::end\n")
    assert doc.nodes[0].blocks[0].lines == ["```sh", "echo hi", "::end"]
    again = parse(serialize(doc))
    same(doc, again)
    assert [n.id for n in again.nodes] == ["a"]


def test_validator_reports_problems():
    codes = lambda t: {c for _, c, _ in validate(parse(t))}
    assert "E010" in codes("::node[id=a]\nx\n::end\n::node[id=a scope=w]\ny\n::end\n")
    assert "E010" not in codes("::node[id=a scope=o]\nx\n::end\n::node[id=a scope=w]\ny\n::end\n")
    assert "W021" in codes("::node[id=a]\n::edges\n->[:requires] b\n::end\n::end\n"
                           "::node[id=b]\n::edges\n->[:requires] a\n::end\n::end\n")
    assert "W020" in codes("::node[id=a]\n::edges\n->[:requires] ghost\n::end\n::end\n")
    assert "E011" in codes("::node[id=a]\n::edges\nrequires b\n::end\n::end\n")
    assert "W022" in codes("::index\nzzz|concept|all|-|\n::end\n::node[id=a]\nx\n::end\n")
    assert "E005" in codes("::node[id=a]\nx\n")
    # Two cycles give one warning.
    two = "".join(f"::node[id={a}]\n::edges\n->[:requires] {b}\n::end\n::end\n"
                  for a, b in ("ab", "ba", "cd", "dc"))
    assert [c for _, c, _ in validate(parse(two))] == ["W021"]


def test_validate_command_status(tmp_path, capsys):
    path = tmp_path / "a.exc"
    for text, status, summary in (
            ("::node[id=a]\nx\n::end\n", 0, "0 error(s), 0 warning(s)"),
            ("::node[id=a]\n::edges\n->[:requires] b\n::end\n::end\n", 0,
             "0 error(s), 1 warning(s)"),
            ("::node[id=a]\nx\n", 1, "1 error(s), 0 warning(s)")):
        path.write_text(text)
        assert main(["validate", str(path)]) == status
        assert capsys.readouterr().out.splitlines()[-1] == summary


def test_fmt_writes_to_the_output(tmp_path):
    source, out = tmp_path / "a.exc", tmp_path / "b.exc"
    text = "::node[id=a   type=step]\nx\n::end\n"
    source.write_text(text)
    assert main(["fmt", str(source), "-o", str(out)]) == 0
    assert source.read_text() == text
    assert out.read_text() == serialize(parse(text), regenerate_index=True) != text
    assert main(["fmt", str(source)]) == 0 and source.read_text() == out.read_text()
