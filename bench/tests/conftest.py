"""Shared fixtures: synthetic datasets in both on-disk layouts, and no network.

Tests never need the real datasets. Any attempt to open a network
connection during collection or a test raises.
"""
from __future__ import annotations

import json
import random
import socket
from pathlib import Path
from typing import Optional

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


# ---------------------------------------------------------------- the live study's sets

# A QuALITY article in the shapes the real files have: a title line, hard-wrapped
# paragraphs whose later lines are indented, one paragraph per line, blank lines,
# and lines that Markdown would read as structure.
QUALITY_TITLE = "The Widget\nPeople"
QUALITY_ARTICLE = (
    "THE WIDGET PEOPLE\nBY A. WRITER\n\n\n"
    " Widgets came to the valley in the spring. Nobody knew\n"
    " who had made them.\n\n\n"
    " # not a heading, only a hash\n"
    "```python\n"
    "> a quoted line\n"
    "::node[id=planted]\n"
    "- ```python\n"
    "===\n"
    "One paragraph per line, as some sources have it.\n"
    "Another one, with a no-break space.\n"
    "Wrapped text\n"
    " continues on an indented line.\n"
    "   \n"
    "The end.\n"
)
QUALITY_MD = (
    "# The Widget People\n\nTHE WIDGET PEOPLE\n\nBY A. WRITER\n\n"
    "Widgets came to the valley in the spring. Nobody knew who had made them.\n\n"
    "\\# not a heading, only a hash\n\n\\```python\n\n\\> a quoted line\n\n\\::node[id=planted]\n\n"
    "\\- ```python\n\n===\n\nOne paragraph per line, as some sources have it.\n\n"
    "Another one, with a no-break space.\n\nWrapped text continues on an indented line.\n\nThe end.\n"
)


def quality_question(qid: str, gold, difficult: int = 0, question: str = "Which option?") -> dict:
    """A QuALITY question; gold None leaves out the gold label."""
    q = {"question": question, "question_unique_id": qid,
         "options": [f"{qid} option {k}" for k in range(1, 5)], "writer_label": 1,
         "validation": [{"untimed_annotator_id": "0", "untimed_answer": 1}],
         "speed_validation": [{"speed_annotator_id": "0", "speed_answer": 1}], "difficult": difficult}
    if gold is not None:
        q["gold_label"] = gold
    return q


def quality_line(article_id: str, writer: str, questions: list, title: str = QUALITY_TITLE,
                 article: str = QUALITY_ARTICLE) -> dict:
    return {"article_id": article_id, "set_unique_id": f"{article_id}_{writer}", "batch_num": "21",
            "writer_id": writer, "source": "Gutenberg", "title": title, "year": 1963,
            "author": "A. Writer", "topic": "widgets", "article": article, "questions": questions,
            "url": "https://example.org/widgets", "license": "for tests only"}


def quality_lines() -> list:
    """Two writers on one article (merged), the same id with another text (kept apart),
    a second article, and questions without a gold label (missing, and null)."""
    first = quality_question("10001_A_1", 2, 1, "Who made\n the  widgets?")
    first["options"] = ["Nobody\nknew", "  The people ", "The valley", "A writer"]
    unlabelled = quality_question("10001_B_2", None)
    unlabelled["gold_label"] = None
    return [
        quality_line("10001", "A", [first, quality_question("10001_A_2", None)]),
        quality_line("10001", "B", [quality_question("10001_B_1", 4), unlabelled]),
        quality_line("10001", "C", [quality_question("10001_C_1", 1)], article="A revised text.\n"),
        quality_line("10002", "A", [quality_question("10002_A_1", 3, 1)], title="Gadgets",
                     article="Gadgets\nGadgets are made of widgets.\n"),
    ]


def write_quality(root: Path, lines: Optional[list] = None) -> Path:
    """QuALITY files: dev holds every line, with a blank line after the second; train the first two."""
    q = root / "quality"
    q.mkdir(parents=True, exist_ok=True)
    rows = quality_lines() if lines is None else lines
    dev = "\n".join(json.dumps(r) for r in rows[:2]) + "\n\n"
    dev += "".join(json.dumps(r) + "\n" for r in rows[2:])
    (q / "QuALITY.v1.0.1.htmlstripped.dev").write_text(dev, encoding="utf-8")
    train = "".join(json.dumps(r) + "\n" for r in rows[:2])
    (q / "QuALITY.v1.0.1.htmlstripped.train").write_text(train, encoding="utf-8")
    return root


def filler_texts() -> dict:
    """Stand-ins for the filler files, by name; one has a non-ASCII character and CRLF line ends."""
    from excerptbench.datasets import FILLER
    texts = {name: f'"""Stand-in for {name}."""\nNUMBER = {i}\n' for i, name in enumerate(FILLER)}
    texts[FILLER[1]] = "café = 1\r\nwidgets = 2\r\n"
    return texts


def write_filler(root: Path) -> Path:
    base = root / "filler" / "cpython-3.12.0"
    for name, text in filler_texts().items():
        (base / name).parent.mkdir(parents=True, exist_ok=True)
        (base / name).write_bytes(text.encode("utf-8"))
    return root


def write_live_data(root: Path) -> Path:
    """Everything `write_data` writes, plus a QASPER test split, QuALITY and the filler files."""
    write_data(root)
    (root / "qasper" / "qasper-test-v0.3.json").write_text(json.dumps(make_qasper(2, 4)), encoding="utf-8")
    write_quality(root)
    return write_filler(root)


@pytest.fixture
def live_data_dir(tmp_path: Path) -> Path:
    return write_live_data(tmp_path / "live")


# ---------------------------------------------------------------- excerptbench.live
# The live runner's stub server test drives the real SDK over the loopback
# interface. This fixture lets a test connect to loopback addresses and still
# refuses every other connection.

_LOOPBACK = ("127.0.0.1", "::1", "localhost")


def _loopback_only(host: object) -> None:
    if host not in _LOOPBACK:
        raise RuntimeError("tests must not use the network")


@pytest.fixture
def loopback_only(monkeypatch):
    import _socket

    def connect(self, address):
        _loopback_only(address[0] if isinstance(address, tuple) else address)
        return _socket.socket.connect(self, address)

    def create_connection(address, timeout=None, source_address=None, *args, **kwargs):
        host, port = address[0], address[1]
        _loopback_only(host)
        last = None
        for family, kind, proto, _, addr in socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM):
            sock = socket.socket(family, kind, proto)
            try:
                if timeout is not None and timeout is not getattr(socket, "_GLOBAL_DEFAULT_TIMEOUT", None):
                    sock.settimeout(timeout)
                if source_address:
                    sock.bind(source_address)
                _socket.socket.connect(sock, addr)
                return sock
            except OSError as e:
                last = e
                sock.close()
        raise last if last is not None else OSError(f"cannot connect to {host}:{port}")

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "create_connection", create_connection)
