"""Loaders, Markdown rendering, evidence matching and exclusions, on synthetic data."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from conftest import CQA_DOC, QASPER_ENTRY, write_data
from ogbench import datasets as ds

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
