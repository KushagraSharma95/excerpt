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
    head = got["q-head"][0]
    assert [u.canon for u in head.sets[0]] == ["model"] and head.strict == [False]
    counts = ds.exclusion_counts([why for _, why in got.values()])
    assert counts["unanswerable"] == 1 and counts["total"] == len(split.questions)


def test_judge_needs_every_unit_of_one_annotator():
    split_q = ds.Question("q", "d", "x", [["one two three four five six seven eight", "nine ten"],
                                         ["eleven twelve"]], None)
    item, why = ds.prepare(split_q, "one two three four five six seven eight nine ten eleven twelve")
    assert why is None and item.strict == [False, False]  # "nine ten" is short
    assert ds.judge(item, "One two three four five six seven eight. Nine ten!") == (True, False)
    assert ds.judge(item, "one two three four five six seven eight") == (False, False)
    assert ds.judge(item, "eleven twelve") == (True, False)
    long = ds.Question("q", "d", "x", [["one two three four five six seven eight"]], None)
    item, _ = ds.prepare(long, "zero one two three four five six seven eight nine")
    assert item.strict == [True] and ds.judge(item, "one two three four five six seven eight") == (True, True)
    twice = "one two three four five six seven eight x one two three four five six seven eight"
    item, _ = ds.prepare(long, twice)
    assert item.strict == [False]  # occurs more than once in the document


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
    with pytest.raises(FileNotFoundError):
        ds.cqa_dir(tmp_path)
