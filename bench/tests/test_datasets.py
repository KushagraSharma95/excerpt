"""Loaders, Markdown rendering, evidence matching and exclusions, on synthetic data."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from conftest import (CQA_DOC, QASPER_ENTRY, QUALITY_ARTICLE, QUALITY_MD, QUALITY_TITLE, filler_texts,
                      make_qasper, quality_line, quality_lines, quality_question, write_data, write_quality)
from excerpt.parser import parse
from excerpt.resolver import load_text
from excerptbench import datasets as ds
from excerptbench import retrieval

QASPER_MD = """# A Study of Widgets

## Abstract

We study widgets and gadgets. They matter.

## Introduction

Widgets are small devices used in many factories around the world today.

\\# of widgets grows every year in every country we have measured so far.

## Method

### Data

We collected eleven thousand widget photographs from public archives for training.

### Model

Our model is a small convolutional network with three layers and dropout.

An orphan paragraph about calibration of the gadget sensors in the lab.

## Results

The model reaches ninety percent accuracy on the held out widget test set.
"""

CQA_MD = """# Widget Allowance

## Overview

You can get Widget Allowance if you own a widget & live in the UK.

You must be:

- aged 18 or over
- a resident

### What you’ll get

| Rate | Weekly amount |  |
| --- | --- | --- |
| Lower | £10 |  |
| Higher | £20 | extra |

Payments are made every four weeks into your bank account.

- \\```python
"""


def test_qasper_markdown():
    assert ds.qasper_markdown(QASPER_ENTRY) == QASPER_MD


def test_cqa_markdown():
    contents = CQA_DOC["contents"][:-2] + ["<li>```python</li>", "<p>   </p>"]
    assert ds.cqa_markdown(CQA_DOC["title"], contents) == CQA_MD


def test_html_elements():
    assert ds.element("<p>A <a href='x'>link</a> &amp; more</p>") == ("p", "A link & more")
    assert ds.element("<H2 class='t'>Title\n here</H2>") == ("h2", "Title here")
    assert ds.element("broken <p>text") == ("p", "broken text")


def test_canonical_form_and_occurrences():
    assert ds.canon("You’ll get £10, café!") == "you ll get 10 café"
    assert ds.canon("snake_case x__y") == "snake case x y"  # underscores split words
    assert ds.occurrences("a b a b a", "a b") == 2
    assert ds.occurrences("cat concatenate", "cat") == 1  # whole words only
    assert ds.occurrences("a b", "") == 0


def _prepared(split: ds.Split):
    canons = {d: ds.canon(doc.markdown) for d, doc in split.docs.items()}
    return {q.qid: ds.prepare(q, canons[q.doc_id]) for q in split.questions}


def test_qasper_exclusions_strictness_and_section_name_evidence(data_dir: Path):
    split = ds.load("qasper", data_dir, "dev")
    got = _prepared(split)
    reasons = {qid: why for qid, (_, why) in got.items() if qid.startswith("q-")}
    assert reasons == {"q-hit": None, "q-unans": "unanswerable", "q-float": "tables or figures only",
                       "q-none": "no evidence", "q-lost": "evidence not found", "q-head": None}
    hit = got["q-hit"][0]
    assert len(hit.sets) == 2 and hit.strict == [True, True]  # float dropped, text kept
    # The second annotator cited Table 1, which was dropped from its set; the third
    # (unanswerable) is not an evidence set at all.
    assert hit.cites_floats and hit.lost_floats == [False, True] and hit.sets_dropped == 0
    assert not hit.text_only and got["q-head"][0].text_only
    head = got["q-head"][0]
    assert [u.canon for u in head.sets[0]] == ["model"] and head.strict == [False]
    counts = ds.exclusion_counts([why for _, why in got.values()])
    assert counts["unanswerable"] == 1 and counts["total"] == len(split.questions)


def J(hit, strict, any_, coverage):
    return ds.Judgement(hit, strict, any_, coverage)


def test_judge_needs_every_unit_of_one_annotator():
    split_q = ds.Question("q", "d", "x", [["one two three four five six seven eight", "nine ten"],
                                         ["eleven twelve"]], None)
    item, why = ds.prepare(split_q, "one two three four five six seven eight nine ten eleven twelve")
    assert why is None and item.strict == [False, False]  # "nine ten" is short
    assert ds.judge(item, "One two three four five six seven eight. Nine ten!") == J(True, False, True, 1.0)
    # One of the first annotator's two units: not a hit, but a lenient hit with coverage 1/2.
    assert ds.judge(item, "one two three four five six seven eight") == J(False, False, True, 0.5)
    assert ds.judge(item, "eleven twelve") == J(True, False, True, 1.0)
    assert ds.judge(item, "nothing here") == J(False, False, False, 0.0)
    long = ds.Question("q", "d", "x", [["one two three four five six seven eight"]], None)
    item, _ = ds.prepare(long, "zero one two three four five six seven eight nine")
    assert item.strict == [True]
    assert ds.judge(item, "one two three four five six seven eight") == J(True, True, True, 1.0)
    twice = "one two three four five six seven eight x one two three four five six seven eight"
    item, _ = ds.prepare(long, twice)
    assert item.strict == [False]  # occurs more than once in the document
    seven = ds.Question("q", "d", "x", [["one two three four five six seven"]], None)
    assert ds.prepare(seven, "one two three four five six seven")[0].strict == [False]  # 7 words


def test_judge_matches_on_word_boundaries():
    q = ds.Question("q", "d", "x", [["cat sat"], ["dog ran", "the end"]], None)
    item, _ = ds.prepare(q, ds.canon("a cat sat; a dog ran to the end"))
    assert len(item.sets) == 2
    assert ds.judge(item, "concatsat cat sate") == J(False, False, False, 0.0)
    assert ds.judge(item, "the cat sat down") == J(True, False, True, 1.0)
    assert ds.judge(item, "hotdog ran to the end") == J(False, False, True, 0.5)  # "dog" inside a word
    # Coverage is the largest fraction over the sets: 1/2 of the second beats 0 of the first.
    assert ds.judge(item, "dog ran") == J(False, False, True, 0.5)


def test_a_set_with_a_unit_not_found_is_dropped():
    q = ds.Question("q", "d", "x", [["alpha beta", "not in the text"], ["gamma"]], None)
    item, why = ds.prepare(q, "alpha beta gamma")
    assert why is None and [[u.canon for u in s] for s in item.sets] == [["gamma"]]
    assert item.sets_dropped == 1
    alone = ds.Question("q", "d", "x", [["alpha beta", "not in the text"]], None)
    assert ds.prepare(alone, "alpha beta gamma") == (None, "evidence not found")


def test_evidence_counts():
    doc = "alpha beta gamma delta"
    qs = [ds.Question("a", "d", "x", [["FLOAT SELECTED: Table 1", "alpha"], ["beta"]], None),
          ds.Question("b", "d", "x", [["FLOAT SELECTED: Figure 2", "gamma"]], None),
          ds.Question("c", "d", "x", [["FLOAT SELECTED: Table 3"], ["delta"], ["missing words"]], None),
          ds.Question("e", "d", "x", [["alpha"]], None)]
    items = [ds.prepare(q, doc)[0] for q in qs]
    # a: one kept set lost a float; b: its only set did; c: the float-only set and the set
    # not found are dropped, the kept set lost nothing; e: text only.
    assert ds.evidence_counts(items) == {
        "cite_floats": 3, "kept_set_lost_floats": 2, "every_kept_set_lost_floats": 1,
        "sets_dropped": 2, "questions_with_sets_dropped": 1, "text_only": 1}


def test_cqa_loader_and_query_variants(data_dir: Path):
    split = ds.load("conditionalqa", data_dir, "dev")
    q = next(q for q in split.questions if q.qid == "dev-0")
    assert q.doc_id == "widget-allowance" and q.evidence == [["You must be:", "aged 18 or over"]]
    assert ds.query_variants("conditionalqa", q) == {
        "question": "Can I get the allowance?",
        "scenario+question": "I own a widget. Can I get the allowance?"}
    item, why = ds.prepare(q, ds.canon(split.docs[q.doc_id].markdown))
    assert why is None and item.has_strict is False
    unans = next(q for q in split.questions if q.qid == "dev-1")
    assert ds.prepare(unans, "")[1] == "unanswerable"
    assert ds.query_variants("qasper", q) == {"question": q.query}


@pytest.mark.parametrize("layout", ["fetch", "repo"])
def test_both_layouts_load(tmp_path: Path, layout: str):
    root = write_data(tmp_path / layout, layout)
    for dataset in ds.DATASETS:
        for split in ds.SPLITS:
            assert ds.load(dataset, root, split).questions


def test_bad_shapes_are_refused(tmp_path: Path):
    (tmp_path / "qasper").mkdir()
    (tmp_path / "qasper" / "qasper-dev-v0.3.json").write_text(json.dumps([1, 2]))
    with pytest.raises(ds.DataError):
        ds.load("qasper", tmp_path, "dev")
    bad = {"X": dict(QASPER_ENTRY, title=7)}
    (tmp_path / "qasper" / "qasper-dev-v0.3.json").write_text(json.dumps(bad))
    with pytest.raises(ds.DataError):
        ds.load("qasper", tmp_path, "dev")
    with pytest.raises(ds.DataError):
        ds.cqa_dir(tmp_path)


def test_errors_name_the_file_and_the_record(tmp_path: Path):
    root = write_data(tmp_path / "data")
    path = root / "qasper" / "qasper-dev-v0.3.json"
    data = json.loads(path.read_text())
    data["D0"]["qas"][0]["question"] = 5
    path.write_text(json.dumps(data))
    with pytest.raises(ds.DataError, match=r"qasper-dev-v0\.3\.json: record 'D0': question: expected a string"):
        ds.load("qasper", root, "dev")
    path.write_text(json.dumps(data)[:-10])  # truncated
    with pytest.raises(ds.DataError, match=r"qasper-dev-v0\.3\.json: not valid JSON"):
        ds.load("qasper", root, "dev")
    cqa = root / "conditionalqa" / "v1_0"
    questions = json.loads((cqa / "dev.json").read_text())
    questions[1]["url"] = "https://elsewhere"
    (cqa / "dev.json").write_text(json.dumps(questions))
    with pytest.raises(ds.DataError, match=r"dev\.json: record 1: question for unknown document"):
        ds.load("conditionalqa", root, "dev")
    (cqa / "documents.json").write_bytes(b"\xff\xfe not text")
    with pytest.raises(ds.DataError, match=r"documents\.json: not valid JSON"):
        ds.load("conditionalqa", root, "dev")
    with pytest.raises(ds.DataError, match="not found"):
        ds.load("qasper", tmp_path / "nowhere", "dev")


# ---------------------------------------------------------------- the live study's sets

def test_the_pilot_tuples_are_unchanged_and_the_live_ones_extend_them():
    assert ds.DATASETS == ("qasper", "conditionalqa") and ds.SPLITS == ("train", "dev")
    assert (ds.CALIBRATION, ds.TEST) == ("train", "dev")
    assert ds.LIVE_DATASETS == ("qasper", "conditionalqa", "quality")
    assert ds.LIVE_SPLITS == {"qasper": ("train", "dev", "test"), "conditionalqa": ("train", "dev"),
                              "quality": ("train", "dev")}
    assert tuple(ds.LIVE_SPLITS) == ds.LIVE_DATASETS
    assert all(set(ds.SPLITS) <= set(ds.LIVE_SPLITS[d]) for d in ds.DATASETS)


def test_the_pilot_loads_only_its_own_sets(live_data_dir: Path, monkeypatch):
    loaded = []
    real = ds.load

    def spy(dataset, root, split):
        loaded.append((dataset, split))
        return real(dataset, root, split)

    monkeypatch.setattr(ds, "load", spy)
    retrieval.run_readers(live_data_dir, limit=1)
    assert loaded == [(d, s) for d in ds.DATASETS for s in ds.SPLITS]


@pytest.mark.parametrize("dataset, split", [
    ("conditionalqa", "test"), ("quality", "test"), ("qasper", "validation"), ("quality", "Dev")])
def test_load_rejects_a_split_the_dataset_does_not_have(tmp_path: Path, dataset: str, split: str):
    # Refused before any file is read: the directory does not even exist.
    with pytest.raises(ValueError, match=f"^{dataset} has no split '{split}'; its splits are ") as e:
        ds.load(dataset, tmp_path / "nowhere", split)
    assert type(e.value) is ValueError
    assert str(e.value).endswith(", ".join(ds.LIVE_SPLITS[dataset]))
    with pytest.raises(ValueError, match="^unknown dataset 'squad'$"):
        ds.load("squad", tmp_path, "dev")


def test_qasper_test_split_loads_like_train_and_dev(live_data_dir: Path):
    split = ds.load("qasper", live_data_dir, "test")
    assert (split.dataset, split.split, split.skipped) == ("qasper", "test", {})
    assert list(split.docs) == list(make_qasper(2, 4)) == ["G2.0", "G2.1", "G2.2", "G2.3"]
    assert len(split.questions) == 19 and split.questions[0].qid == "g2-0-0"
    reasons = [why for _, (_, why) in _prepared(split).items()]
    assert ds.exclusion_counts(reasons) == {"unanswerable": 0, "tables or figures only": 0, "no evidence": 0,
                                            "evidence not found": 0, "included": 19, "total": 19}


def test_quality_paragraphs_follow_blank_lines_and_indentation():
    text = ("Title\nBy someone\n\n\n First line\n second line.\nNext paragraph.\n  \n"
            " After a blank line.\r\nLast\r\n continued.\n")
    assert ds.quality_paragraphs(text) == [
        "Title", "By someone", "First line second line.", "Next paragraph.", "After a blank line.",
        "Last continued."]
    assert ds.quality_paragraphs("") == [] and ds.quality_paragraphs(" \n\n\t\n") == []


def test_quality_markdown_cannot_create_structure():
    md = ds.quality_markdown(QUALITY_TITLE, QUALITY_ARTICLE)
    assert md == QUALITY_MD
    for doc in (parse(md), load_text(md)):
        assert [n.attrs.get("title") for n in doc.nodes] == ["The Widget People"]
    assert parse(md).diagnostics == []
    # Unescaped, the same paragraphs would start a section and open a code fence.
    naive = "\n\n".join([ds.heading(1, QUALITY_TITLE)] + ds.quality_paragraphs(QUALITY_ARTICLE)) + "\n"
    assert [n.attrs.get("title") for n in parse(naive).nodes] == [
        "The Widget People", "not a heading, only a hash"]


@pytest.mark.parametrize("line", [
    "#", "###### six", "   # indented", "~~~", "````js", "1. ```js", "* ```", "> quote", ">", "::end",
    "::node[id=x]", "::meta", "  ::index", "\\::node", "# closing #", "===", "---"])
def test_no_article_line_becomes_structure(line: str):
    article = f"Before.\n{line}\nAfter.\n\n\n {line}\n continued\n"
    md = ds.quality_markdown("T", article)
    for doc in (parse(md), load_text(md)):
        assert [n.attrs.get("title") for n in doc.nodes] == ["T"]
    assert parse(md).diagnostics == []


def test_quality_loader_merges_identical_articles_and_counts_skipped_questions(live_data_dir: Path):
    dev = ds.load("quality", live_data_dir, "dev")
    assert (dev.dataset, dev.split) == ("quality", "dev")
    assert list(dev.docs) == ["10001", "10001.2", "10002"]
    assert dev.docs["10001"] == ds.Doc("10001", "The Widget People", QUALITY_MD)
    # Same id, other text: kept apart under its own id.
    assert dev.docs["10001.2"] == ds.Doc(
        "10001.2", "The Widget People", "# The Widget People\n\nA revised text.\n")
    assert dev.docs["10002"].markdown == "# Gadgets\n\nGadgets\n\nGadgets are made of widgets.\n"
    assert [(q.qid, q.doc_id) for q in dev.questions] == [
        ("10001_A_1", "10001"), ("10001_B_1", "10001"), ("10001_C_1", "10001.2"), ("10002_A_1", "10002")]
    assert dev.skipped == {"no gold label": 2}  # one without the key, one null
    train = ds.load("quality", live_data_dir, "train")  # the first two lines only
    assert list(train.docs) == ["10001"] and [q.qid for q in train.questions] == ["10001_A_1", "10001_B_1"]
    assert train.skipped == {"no gold label": 2}


def test_quality_question_shape(live_data_dir: Path):
    split = ds.load("quality", live_data_dir, "dev")
    q = split.questions[0]
    options = ["Nobody knew", "The people", "The valley", "A writer"]
    assert q == ds.Question(
        qid="10001_A_1", doc_id="10001", query="Who made the widgets?", evidence=[],
        answers={"options": options, "gold": 1},
        meta={"unanswerable": False, "annotators": 0, "options": options, "difficult": True})
    assert q.answers["options"] is not q.meta["options"]
    assert [x.answers["gold"] for x in split.questions] == [1, 3, 0, 2]
    assert [x.meta["difficult"] for x in split.questions] == [True, False, False, True]
    assert ds.query_variants("quality", q) == {"question": "Who made the widgets?"}
    canons = {d: ds.canon(doc.markdown) for d, doc in split.docs.items()}
    assert {ds.prepare(x, canons[x.doc_id]) for x in split.questions} == {(None, "no evidence")}


def _bad(**changes) -> list:
    """The first line of the fixture with its first question changed."""
    line = quality_lines()[0]
    line["questions"][0].update(changes)
    return [line]


@pytest.mark.parametrize("lines, where, message", [
    ([[1]], 1, "quality: expected an object"),
    ([dict(quality_lines()[0], article=None)], 1, "article: expected a string"),
    ([dict(quality_lines()[0], title=["x"])], 1, "title: expected a string"),
    ([dict(quality_lines()[0], article_id=10001)], 1, "article_id: expected a string"),
    ([dict(quality_lines()[0], article_id="")], 1, "article_id: empty"),
    ([dict(quality_lines()[0], questions=None)], 1, "questions: expected a list"),
    ([dict(quality_lines()[0], questions=["q"])], 1, "question 0: expected an object"),
    (_bad(question_unique_id=7), 1, "question 0: question_unique_id: expected a string"),
    (_bad(question=None), 1, "question 0: question: expected a string"),
    (_bad(options="abcd"), 1, "question 0: options: expected a list"),
    (_bad(options=["a", "b", "c"]), 1, "question 0: options: expected four, got 3"),
    (_bad(options=["a", "b", "c", 4]), 1, "question 0: option: expected a string"),
    (_bad(gold_label=0), 1, "question 0: gold_label: expected 1, 2, 3 or 4"),
    (_bad(gold_label=5), 1, "question 0: gold_label: expected 1, 2, 3 or 4"),
    (_bad(gold_label="2"), 1, "question 0: gold_label: expected 1, 2, 3 or 4"),
    (_bad(gold_label=True), 1, "question 0: gold_label: expected 1, 2, 3 or 4"),
    (_bad(gold_label=2.0), 1, "question 0: gold_label: expected 1, 2, 3 or 4"),
    (_bad(difficult=2), 1, "question 0: difficult: expected 0 or 1"),
    (_bad(difficult="1"), 1, "question 0: difficult: expected 0 or 1"),
    (_bad(difficult=None), 1, "question 0: difficult: expected 0 or 1"),
    (quality_lines()[:1] + [quality_line("10003", "A", [quality_question("10001_A_1", 1)])], 2,
     "duplicate question 10001_A_1"),
])
def test_quality_errors_name_the_file_and_the_line(tmp_path: Path, lines: list, where: int, message: str):
    write_quality(tmp_path, lines)
    expected = f"QuALITY.v1.0.1.htmlstripped.dev: record line {where}: {message}"
    with pytest.raises(ds.DataError, match=re.escape(expected)):
        ds.load("quality", tmp_path, "dev")


def test_quality_files_that_are_not_json_lines_are_refused(tmp_path: Path):
    path = write_quality(tmp_path) / "quality" / "QuALITY.v1.0.1.htmlstripped.dev"
    good = path.read_text(encoding="utf-8").split("\n")
    path.write_text("\n".join(good[:1] + ['{"article_id": '] + good[1:]), encoding="utf-8")
    with pytest.raises(ds.DataError, match=r"htmlstripped\.dev: line 2: not valid JSON"):
        ds.load("quality", tmp_path, "dev")
    path.write_bytes(b'{"article_id": "\xff"}\n')
    with pytest.raises(ds.DataError, match=r"htmlstripped\.dev: not valid JSON"):
        ds.load("quality", tmp_path, "dev")
    path.unlink()
    with pytest.raises(ds.DataError, match=r"htmlstripped\.dev: not found"):
        ds.load("quality", tmp_path, "dev")


def test_a_line_with_only_skipped_questions_still_adds_its_document(tmp_path: Path):
    write_quality(tmp_path, [quality_line("20001", "A", [quality_question("20001_A_1", None)]),
                             quality_line("20002", "A", [])])
    split = ds.load("quality", tmp_path, "dev")
    assert list(split.docs) == ["20001", "20002"] and split.questions == []
    assert split.skipped == {"no gold label": 1}


def test_load_filler_reads_every_file_in_order(live_data_dir: Path):
    got = ds.load_filler(live_data_dir)
    assert [name for name, _ in got] == list(ds.FILLER)
    assert dict(got) == filler_texts()
    assert got[1] == ("Lib/dataclasses.py", "café = 1\r\nwidgets = 2\r\n")  # bytes as they are


def test_load_filler_names_the_first_missing_file(live_data_dir: Path, tmp_path: Path):
    base = ds.filler_dir(live_data_dir)
    assert base == live_data_dir / "filler" / "cpython-3.12.0"
    (base / "Lib/logging/__init__.py").unlink()
    (base / "Lib/enum.py").write_bytes(b"\xff\xfe not text")
    # Every file is looked for before any is read: the missing one is named, not the bad one.
    with pytest.raises(ds.DataError, match=re.escape(f"{base / 'Lib/logging/__init__.py'}: not found")):
        ds.load_filler(live_data_dir)
    (base / "Lib/argparse.py").unlink()
    with pytest.raises(ds.DataError, match=re.escape(f"{base / 'Lib/argparse.py'}: not found")):
        ds.load_filler(live_data_dir)
    for name in ("Lib/argparse.py", "Lib/logging/__init__.py"):
        (base / name).write_text("x = 1\n", encoding="utf-8")
    with pytest.raises(ds.DataError, match=re.escape(f"{base / 'Lib/enum.py'}: not valid UTF-8")):
        ds.load_filler(live_data_dir)
    with pytest.raises(ds.DataError, match="not found"):
        ds.load_filler(tmp_path / "nowhere")


def test_quality_documents_differ_by_title_or_text_and_repeat_texts_merge_back(tmp_path: Path):
    write_quality(tmp_path, [
        quality_line("30001", "A", [quality_question("30001_A_1", 1)]),
        quality_line("30001", "B", [quality_question("30001_B_1", 2)], title="Other"),
        quality_line("30001", "C", [quality_question("30001_C_1", 3)]),
        quality_line("30001", "D", [quality_question("30001_D_1", 4)], article="Third text.\n")])
    split = ds.load("quality", tmp_path, "dev")
    assert list(split.docs) == ["30001", "30001.2", "30001.3"]
    assert [split.docs[d].title for d in split.docs] == ["The Widget People", "Other", "The Widget People"]
    assert [q.doc_id for q in split.questions] == ["30001", "30001.2", "30001", "30001.3"]


def test_quality_lines_split_only_at_line_feeds(tmp_path: Path):
    # The real train file holds a raw U+2028 inside a string: not a line break. CRLF ends read as LF.
    line = quality_line("40001", "A", [quality_question("40001_A_1", 1)], article="One two\nThree\n")
    path = tmp_path / "quality" / "QuALITY.v1.0.1.htmlstripped.dev"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"\r\n" + (json.dumps(line, ensure_ascii=False) + "\r\n").encode("utf-8"))
    split = ds.load("quality", tmp_path, "dev")
    assert split.docs["40001"].markdown == "# The Widget People\n\nOne two\n\nThree\n"
    assert [q.qid for q in split.questions] == ["40001_A_1"]
