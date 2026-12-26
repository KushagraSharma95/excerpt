"""Where the engine cuts a Markdown file, and the headings the harness writes in a QASPER document.

The engine opens a node at every first- and second-level heading. A file that has neither is one node,
whatever its size.
"""
from __future__ import annotations

import pytest

from conftest import QASPER_ENTRY, make_qasper
from excerpt.transpile import TAU_MAX, render
from excerptbench import datasets as ds
from excerptbench import readers as rd
from excerptbench import tokens

NAMES = [f"Part {i}" for i in range(8)]
TEXT = " ".join(["The widget needs a review before it ships, and the region decides the latency."] * 12)


def document(line: str) -> str:
    """One paragraph for each name, after a line that shows the name as `line` does."""
    return "\n\n".join(f"{line.format(name)}\n\n{TEXT} This ends {name}." for name in NAMES) + "\n"


def parsed(text: str):
    return rd.Prepared(ds.Doc("d", "A file", text)).parsed


def titles(text: str):
    return [n.title for n in parsed(text).view(None)]


@pytest.mark.parametrize("line", ["### {}", "#### {}", "**{}**", "{}"])
def test_a_file_without_a_first_or_second_level_heading_is_one_node(line: str):
    text = document(line)
    assert tokens.count(text) > TAU_MAX  # a section of this size is cut at its subheadings, this file is not
    doc = parsed(text)
    assert len(doc.view(None)) == 1
    assert render(doc) == text  # and the one node holds all of the file


@pytest.mark.parametrize("line", ["# {}", "## {}"])
def test_a_file_is_cut_at_its_first_and_second_level_headings(line: str):
    assert titles(document(line)) == NAMES


def test_an_underlined_heading_cuts_too():
    assert titles("One\n===\n\ntext\n\nTwo\n---\n\nmore\n") == ["One", "Two"]


def test_a_number_sign_in_a_code_fence_does_not_cut():
    assert titles("# One\n\n```\n# a comment\n## another\n```\n\n## Two\n\nmore\n") == ["One", "Two"]


def test_a_number_sign_without_a_space_is_no_heading():
    assert titles("# One\n\n#tag and ##tag\n\n#tag\n\n## Two\n\nmore\n") == ["One", "Two"]


def test_text_before_the_first_heading_is_a_node_without_a_title():
    text = "A line before.\n\n# One\n\ntext\n"
    assert titles(text) == [None, "One"]
    assert render(parsed(text)) == text


@pytest.mark.parametrize("entry", [QASPER_ENTRY, *make_qasper(1, 3).values()], ids=lambda e: e["title"].split()[-1])
def test_a_qasper_document_is_cut_at_its_title_and_its_top_level_sections(entry: dict):
    title, sections = " ".join(entry["title"].split()), ["Abstract"]
    for section in entry["full_text"]:
        name = (section["section_name"] or "").split(" ::: ")[0]
        if name and name != sections[-1]:
            sections.append(name)
    text = ds.qasper_markdown(entry)
    lines = text.split("\n")
    assert [x for x in lines if x.startswith("# ")] == [lines[0]] == [f"# {title}"]
    assert [x for x in lines if x.startswith("## ")] == [f"## {name}" for name in sections]
    assert [n.title for n in parsed(text).view(None)] == [title, *sections]
