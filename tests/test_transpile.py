"""Markdown conversion: content is preserved exactly and the result is checked."""
import random
from pathlib import Path

from excerpt import fidelity, parse, render, serialize, transpile, validate
from excerpt.cli import main
from excerpt.resolver import load_text

ROOT = Path(__file__).resolve().parent.parent
HANDBOOK = ROOT / "examples" / "handbook.md"

TRICKY = [
    "",
    "no headings at all\njust text\n",
    "\n\n# Leading blank lines\n\ntext\n",
    "# A\n\n::end\n\n::node[id=x]\n\n\\::end\n\n::nonsense here\n",
    "# A\n\n```\nnever closed\n# not a heading\n::end\n",
    "# A\n\n1. step\n\n   ```sh\n   ::end\n   echo hi\n   ```\n\n2. next\n\ntext after\n",
    "# A\n\n- item\n  ```\n  open fence in a list, never closed\n",
    "- ```\n  ::end\n  ```\n",
    "# A\n\n~~~python title=\"x\"\nprint('`')\n~~~\n\n   ```\n   indented fence\n   ```\n",
    "Title\n=====\n\nSub\n---\n\ntext\n\n---\n\nafter a rule\n",
    "#\n\nempty heading\n\n## \n\nanother\n",
    "# Same\n\n## Same\n\n## Same\n\n# Same\n",
    "# T\n\n| a | b |\n|---|---|\n| 1 | 2 |\n\n> [!WARNING]\n> hot\n> very\n\n> [!TIP]\n> cool\n\n> plain quote\n",
    "# T\n\n```\n\n\nblank edges\n\n```\n\n\n\ntrailing\n\n\n",
    "---\ntitle: x\n---\n# T\n\ntext\n",
    "---\nnot front matter, never closed\n\n# T\n",
    "# T\ntext with `inline ```code``` here`\n```not a fence```\n## U\n",
    "# T\n\n* * *\n\n- - -\n\n* real item\n+ another\n",
    "# T\r\n\r\ntext\r\n",
    "# T\n\n1. one\nlazy continuation\n\n# U\n\n1) a\n2) b\n### deep\ntext\n",
]


def round_trip(md):
    doc = transpile(md)
    text = serialize(doc, regenerate_index=True)
    again = parse(text)
    assert again.diagnostics == [], (md, again.diagnostics)
    assert [d for d in validate(again) if d[0] == "error"] == [], md
    expected = md.replace("\r\n", "\n")
    if not expected.endswith("\n"):
        expected += "\n"
    assert render(again) == expected, md          # line for line, after a disk round trip
    fid = fidelity(md, again)
    assert fid.phi == 1.0 and fid.exact, md
    return again


def test_tricky_markdown_survives():
    for md in TRICKY:
        round_trip(md)


def test_random_markdown_survives():
    rng = random.Random(4)
    pieces = [
        "# Heading {n}", "## Section {n}", "### Sub {n}", "#### Deep {n}", "", "", "",
        "plain text {n}", "1. step {n}", "2. step {n}", "   continued {n}", "- bullet {n}",
        "  - nested {n}", "```", "```sh", "~~~", "> [!WARNING]", "> quoted {n}",
        "| a | b |", "|---|---|", "::end", "::node[id=n{n}]", "::steps", "\\::end",
        "    indented code {n}", "---", "===", "Setext {n}", "[link](#section-{n})",
    ]
    for _ in range(400):
        md = "\n".join(rng.choice(pieces).format(n=rng.randint(1, 5))
                       for _ in range(rng.randint(0, 40))) + "\n"
        round_trip(md)


def test_handbook_structure():
    md = HANDBOOK.read_text()
    doc = round_trip(md)
    ids = [n.id for n in doc.nodes]
    assert ids[:5] == ["_frontmatter", "_preamble", "orders-service", "local-setup",
                       "configuration"]
    assert doc.lookup("_frontmatter").type == "meta"
    assert doc.lookup("local-setup").type == "step"
    kinds = lambda i: [b.kind for b in doc.lookup(i).blocks]
    assert kinds("local-setup") == ["dense", "full", "steps", "note"]
    assert "table" in kinds("configuration")
    # An in-document link becomes a see-also edge.
    assert ("see-also", "configuration") in [
        (e.label, e.dst) for e in doc.lookup("deploying").declared_edges()]
    assert "setext-heading" in ids


def test_oversized_sections_are_split_at_subheadings():
    md = HANDBOOK.read_text()
    assert "production" not in [n.id for n in transpile(md).nodes]  # small: folded
    doc = transpile(md, tau_max=120)
    ids = [n.id for n in doc.nodes]
    assert {"staging", "production", "database-migrations"} <= set(ids)
    contains = [e.dst for e in doc.lookup("deploying").declared_edges()
                if e.label == "contains"]
    assert contains == ["staging", "production", "database-migrations"]
    assert render(doc) == md


def test_colliding_ids_take_the_parent_prefix():
    big = "word " * 400
    md = f"# A\n\n{big}\n\n### Notes\n\nx\n\n# B\n\n{big}\n\n### Notes\n\ny\n"
    ids = [n.id for n in transpile(md, tau_max=100).nodes]
    assert ids == ["a", "notes", "b", "b-notes"]


def test_keywords_cannot_touch_content():
    md = HANDBOOK.read_text()
    doc = transpile(md)
    for n in doc.nodes:
        for b in n.blocks_of("dense"):
            b.lines = ["hostile|keywords|::end"]
    again = parse(serialize(doc, regenerate_index=True))
    assert render(again) == md and fidelity(md, again).phi == 1.0


def test_fidelity_detects_loss_and_addition():
    md = "# T\n\none\n\ntwo\n\n```\ncode\n```\n"
    doc = transpile(md)
    doc.nodes[0].blocks[1].lines.remove("two")
    f = fidelity(md, doc)
    assert f.phi < 1 and not f.exact and len(f.lost) == 1
    doc = transpile(md)
    doc.nodes[0].blocks[1].lines.append("injected")
    f = fidelity(md, doc)
    assert f.phi == 0.98 and f.added == ["injected"]


def test_plain_markdown_is_read_with_fine_segmentation():
    doc = load_text(HANDBOOK.read_text())
    assert "configuration" in [n.id for n in doc.nodes]
    assert all(not n.implicit for n in doc.nodes)


def test_cli_transpile_and_query(tmp_path, capsys):
    out = tmp_path / "handbook.exc"
    assert main(["transpile", str(HANDBOOK), "-o", str(out)]) == 0
    assert main(["validate", str(out)]) == 0
    assert main(["search", str(out), "how long is a price lookup cached", "-k", "1"]) == 0
    assert "ORDERS_CACHE_TTL" in capsys.readouterr().out
    assert main(["render", str(out), "-o", str(tmp_path / "back.md")]) == 0
    assert (tmp_path / "back.md").read_text() == HANDBOOK.read_text()
    assert main(["fmt", str(out)]) == 0 and main(["stats", str(out)]) == 0
