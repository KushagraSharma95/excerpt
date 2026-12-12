"""Shared fixtures: synthetic datasets in both on-disk layouts, and no network.

Tests never need the real datasets. Any attempt to open a network
connection during collection or a test raises.
"""
from __future__ import annotations

import json
import random
import socket
from pathlib import Path

import pytest


def _no_network(*args, **kwargs):
    raise RuntimeError("tests must not use the network")


socket.socket.connect = _no_network  # type: ignore[assignment]
socket.create_connection = _no_network  # type: ignore[assignment]


# A hand-written QASPER entry covering every rendering and exclusion rule.
QASPER_ENTRY = {
    "title": "A Study of\nWidgets",
    "abstract": "We study widgets and gadgets.\nThey matter.",
    "full_text": [
        {"section_name": "Introduction", "paragraphs": [
            "Widgets are small devices used in many factories around the world today.",
            "",
            "# of widgets grows every year in every country we have measured so far."]},
        {"section_name": "Method ::: Data", "paragraphs": [
            "We collected eleven thousand widget photographs from public archives for training."]},
        {"section_name": "Method ::: Model", "paragraphs": [
            "Our model is a small convolutional network with three layers and dropout."]},
        {"section_name": None, "paragraphs": [
            "An orphan paragraph about calibration of the gadget sensors in the lab."]},
        {"section_name": "Results", "paragraphs": [
            "The model reaches ninety percent accuracy on the held out widget test set."]},
    ],
    "qas": [
        {"question": "How many photographs were collected?", "question_id": "q-hit", "answers": [
            {"answer": {"unanswerable": False, "evidence": [
                "We collected eleven thousand widget photographs from public archives for training."]}},
            {"answer": {"unanswerable": False, "evidence": [
                "FLOAT SELECTED: Table 1", "Our model is a small convolutional network with three layers and dropout."]}},
            {"answer": {"unanswerable": True, "evidence": []}}]},
        {"question": "Is it good?", "question_id": "q-unans", "answers": [
            {"answer": {"unanswerable": True, "evidence": []}}]},
        {"question": "What is in table 2?", "question_id": "q-float", "answers": [
            {"answer": {"unanswerable": False, "evidence": ["FLOAT SELECTED: Table 2"]}},
            {"answer": {"unanswerable": False, "evidence": []}}]},
        {"question": "Why?", "question_id": "q-none", "answers": [
            {"answer": {"unanswerable": False, "evidence": []}}]},
        {"question": "Where?", "question_id": "q-lost", "answers": [
            {"answer": {"unanswerable": False, "evidence": ["A sentence that is nowhere in the text."]}}]},
        {"question": "Which model?", "question_id": "q-head", "answers": [
            {"answer": {"unanswerable": False, "evidence": ["Method ::: Model"]}}]},
    ],
    "figures_and_tables": [],
}

CQA_DOC = {
    "title": "Widget Allowance",
    "url": "https://www.gov.uk/widget-allowance",
    "contents": [
        "<h1>Overview</h1>",
        "<p>You can get <b>Widget Allowance</b> if you own a widget &amp; live in the UK.</p>",
        "<p>You must be:</p>",
        "<li>aged 18 or over</li>",
        "<li>a resident</li>",
        "<h2>What you&#8217;ll get</h2>",
        "<tr>Rate | Weekly amount</tr>",
        "<tr>Lower | £10</tr>",
        "<tr>Higher | £20 | extra</tr>",
        "<p>Payments are made every four weeks into your bank account.</p>",
        "<li>```not a fence```</li>",
        "<p>   </p>",
    ],
}
CQA_QUESTIONS = [
    {"url": CQA_DOC["url"], "scenario": "I own a widget.", "question": "Can I get the allowance?",
     "not_answerable": False, "answers": [["yes", []]], "id": "dev-0",
     "evidences": ["<p>You must be:</p>", "<li>aged 18 or over</li>"]},
    {"url": CQA_DOC["url"], "scenario": "", "question": "Who decides?",
     "not_answerable": True, "answers": [], "id": "dev-1", "evidences": []},
]

WORDS = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike "
         "november oscar papa quebec romeo sierra tango uniform victor whiskey yankee zulu").split()


def _sentence(rng: random.Random, n: int) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(n)).capitalize() + "."


def _paragraph(rng: random.Random, tag: str) -> str:
    return f"{_sentence(rng, 9)} The {tag} entry {_sentence(rng, 9)}"


def make_qasper(seed: int, n_docs: int) -> dict:
    """Generated QASPER-shaped data: each question targets one paragraph by a unique word."""
    rng = random.Random(seed)
    data = {"D0": QASPER_ENTRY} if seed == 0 else {}
    for d in range(n_docs):
        sections, qas = [], []
        for s in range(3 + d % 3):
            name = f"Part {s}" if s % 2 == 0 else f"Part {s - 1} ::: Detail {s}"
            paras = [_paragraph(rng, f"z{seed}d{d}s{s}p{p}") for p in range(2 + (d + s) % 4)]
            sections.append({"section_name": name, "paragraphs": paras})
            tag = f"z{seed}d{d}s{s}p0"
            qas.append({"question": f"What is the {tag} entry?", "question_id": f"g{seed}-{d}-{s}",
                        "answers": [{"answer": {"unanswerable": False, "evidence": [paras[0]]}}]})
        qas.append({"question": "What about quokkas?", "question_id": f"g{seed}-{d}-miss",
                    "answers": [{"answer": {"unanswerable": False, "evidence": [sections[0]["paragraphs"][1]]}}]})
        data[f"G{seed}.{d}"] = {"title": f"Generated {d}", "abstract": _sentence(rng, 12),
                                "full_text": sections, "qas": qas, "figures_and_tables": []}
    return data


def make_cqa(seed: int, n_docs: int, split: str) -> tuple:
    """Generated ConditionalQA-shaped documents and questions."""
    rng = random.Random(seed)
    docs, questions = [], []
    for d in range(n_docs):
        url = f"https://www.gov.uk/generated-{split}-{d}"
        contents = []
        for s in range(2 + d % 3):
            contents.append(f"<h1>Section {s}</h1>")
            first = len(contents)
            for p in range(2 + s):
                contents.append(f"<p>{_paragraph(rng, f'y{seed}d{d}s{s}p{p}')}</p>")
            contents += [f"<li>{_sentence(rng, 5)}</li>" for _ in range(3)]
            target = f"y{seed}d{d}s{s}p0"
            questions.append({
                "url": url, "scenario": _sentence(rng, 8), "question": f"What does the {target} entry say?",
                "not_answerable": False, "answers": [["yes", []]], "id": f"{split}-{d}-{s}",
                "evidences": [contents[first], contents[first + 2 + s]],
            })
        docs.append({"title": f"Generated {split} {d}", "url": url, "contents": contents})
    return docs, questions


def write_data(root: Path, layout: str = "fetch") -> Path:
    """Write synthetic datasets for both splits in the `fetch` or `repo` layout."""
    q = root / "qasper"
    q.mkdir(parents=True)
    for split, seed in (("train", 1), ("dev", 0)):
        (q / f"qasper-{split}-v0.3.json").write_text(json.dumps(make_qasper(seed, 5)), encoding="utf-8")
    c = root / "conditionalqa" / ("v1_0" if layout == "fetch" else "repo/v1_0")
    c.mkdir(parents=True)
    train_docs, train_q = make_cqa(3, 4, "train")
    dev_docs, dev_q = make_cqa(4, 3, "dev")
    (c / "documents.json").write_text(json.dumps([CQA_DOC] + train_docs + dev_docs), encoding="utf-8")
    (c / "train.json").write_text(json.dumps(train_q), encoding="utf-8")
    (c / "dev.json").write_text(json.dumps(CQA_QUESTIONS + dev_q), encoding="utf-8")
    return root


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return write_data(tmp_path / "data")
