"""Dataset loaders: QASPER and ConditionalQA as Markdown documents and questions.

Downloaded data is untrusted. It is parsed only as JSON and every field is
type-checked before use; an error names the file and the record. Both
loaders return the same shape: documents with an id, a title and a Markdown
rendering, and questions with annotator evidence sets. Train is the
calibration split and dev the test split.
"""
from __future__ import annotations

import html
import json
import re
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Sequence, Tuple
from urllib.parse import urlsplit

from objectgraph.text import atx_heading, fence_open

from .files import InputError

DATASETS = ("qasper", "conditionalqa")
SPLITS = ("train", "dev")  # calibration, test
CALIBRATION, TEST = SPLITS
FLOAT_PREFIX = "FLOAT SELECTED"  # QASPER evidence that points at a table or figure
REASONS = ("unanswerable", "tables or figures only", "no evidence", "evidence not found")
STRICT_MIN_WORDS = 8


class DataError(InputError):
    """The data does not have the expected shape."""


@dataclass(frozen=True)
class Doc:
    doc_id: str
    title: str
    markdown: str


@dataclass
class Question:
    qid: str
    doc_id: str
    query: str  # the primary query
    evidence: List[List[str]]  # one evidence set per annotator who gave an answer
    answers: object  # raw gold answers, kept for later use
    meta: Dict[str, object] = field(default_factory=dict)


@dataclass
class Split:
    dataset: str
    split: str
    docs: Dict[str, Doc]
    questions: List[Question]


# ---------------------------------------------------------------- shared helpers

def _expect(ok: bool, what: str) -> None:
    if not ok:
        raise DataError(what)


def _str(x: object, what: str) -> str:
    _expect(isinstance(x, str), f"{what}: expected a string")
    return x  # type: ignore[return-value]


def _list(x: object, what: str) -> list:
    _expect(isinstance(x, list), f"{what}: expected a list")
    return x  # type: ignore[return-value]


def _dict(x: object, what: str) -> dict:
    _expect(isinstance(x, dict), f"{what}: expected an object")
    return x  # type: ignore[return-value]


def read_json(path: Path) -> object:
    """Parse a data file; a missing, unreadable or invalid file raises DataError naming it."""
    if not Path(path).is_file():
        raise DataError(f"{path}: not found")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (ValueError, UnicodeDecodeError) as e:
        raise DataError(f"{path}: not valid JSON ({e})") from None


@contextmanager
def _record(path: Path, record: str) -> Iterator[None]:
    """Prefix a DataError raised while reading one record with the file and the record."""
    try:
        yield
    except DataError as e:
        raise DataError(f"{path}: record {record}: {e}") from None


def flat(text: str) -> str:
    """Collapse every run of whitespace, newlines included, to one space."""
    return " ".join(text.split())


def safe_line(text: str) -> str:
    """Escape a paragraph that Markdown would otherwise read as structure.

    A heading, a code fence, a block quote or a tag line would change how the
    document is segmented. A leading backslash prevents that and leaves the
    canonical form of the text unchanged.
    """
    if atx_heading(text) or fence_open(text) or text.startswith((">", "::")):
        return "\\" + text
    return text


def heading(level: int, text: str) -> str:
    return "#" * min(6, level) + " " + flat(text)


_WORD = re.compile(r"[^\W_]+")


def canon(text: str) -> str:
    """Canonical form: lower-case alphanumeric runs joined by single spaces."""
    return " ".join(_WORD.findall(text.lower()))


def occurrences(hay: str, needle: str) -> int:
    """Occurrences of canonical `needle` in canonical `hay`, on word boundaries."""
    if not needle:
        return 0
    h, n = f" {hay} ", f" {needle} "
    count, i = 0, h.find(n)
    while i >= 0:
        count += 1
        i = h.find(n, i + 1)
    return count


# ---------------------------------------------------------------- QASPER

def qasper_markdown(entry: dict) -> str:
    """Title, abstract, then each section under a heading whose depth follows ` ::: ` nesting.

    Top-level sections are `##`. A nested section whose parent heading has
    not been written yet gets that parent heading first. A section without a
    name adds its paragraphs to the current section. Empty paragraphs are
    skipped.
    """
    blocks = [heading(1, _str(entry.get("title"), "title"))]
    abstract = flat(_str(entry.get("abstract") or "", "abstract"))
    if abstract:
        blocks += [heading(2, "Abstract"), safe_line(abstract)]
    path: List[str] = []
    for sec in _list(entry.get("full_text") or [], "full_text"):
        sec = _dict(sec, "section")
        name = _str(sec.get("section_name") or "", "section_name")
        parts = [p for p in (flat(x) for x in name.split(":::")) if p]
        if parts:
            common = 0
            while common < min(len(path), len(parts) - 1) and path[common] == parts[common]:
                common += 1
            for depth in range(common, len(parts)):
                blocks.append(heading(depth + 2, parts[depth]))
            path = parts
        for para in _list(sec.get("paragraphs") or [], "paragraphs"):
            text = flat(_str(para, "paragraph"))
            if text:
                blocks.append(safe_line(text))
    return "\n\n".join(blocks) + "\n"


def _nested_names(entry: dict) -> Dict[str, str]:
    """Nested section names, which annotators sometimes give as evidence, to their heading text."""
    out = {}
    for sec in entry.get("full_text") or []:
        name = flat(sec.get("section_name") or "")
        parts = [p for p in (flat(x) for x in name.split(":::")) if p]
        if len(parts) > 1:
            out[name] = parts[-1]
    return out


def load_qasper(root: Path, split: str) -> Split:
    path = Path(root) / "qasper" / f"qasper-{split}-v0.3.json"
    with _record(path, "(top level)"):
        data = _dict(read_json(path), "qasper")
    docs: Dict[str, Doc] = {}
    questions: List[Question] = []
    for doc_id, entry in data.items():
        with _record(path, repr(doc_id)):
            _load_qasper_entry(doc_id, entry, docs, questions)
    return Split("qasper", split, docs, questions)


def _load_qasper_entry(doc_id: str, entry: object, docs: Dict[str, Doc],
                       questions: List[Question]) -> None:
    entry = _dict(entry, doc_id)
    docs[doc_id] = Doc(doc_id, flat(_str(entry.get("title"), "title")), qasper_markdown(entry))
    names = _nested_names(entry)
    for qa in _list(entry.get("qas") or [], "qas"):
        qa = _dict(qa, "qa")
        answers = _list(qa.get("answers") or [], "answers")
        sets, unanswerable = [], 0
        for a in answers:
            ans = _dict(_dict(a, "answer").get("answer"), "answer")
            if ans.get("unanswerable"):
                unanswerable += 1
                continue
            raw = [_str(e, "evidence") for e in _list(ans.get("evidence") or [], "evidence")]
            sets.append([names.get(flat(e), e) for e in raw])
        questions.append(Question(
            qid=_str(qa.get("question_id"), "question_id"), doc_id=doc_id,
            query=flat(_str(qa.get("question"), "question")), evidence=sets,
            answers=answers,
            meta={"unanswerable": bool(answers) and unanswerable == len(answers),
                  "annotators": len(answers)},
        ))


# ---------------------------------------------------------------- ConditionalQA

_ELEMENT = re.compile(r"<([A-Za-z][A-Za-z0-9]*)\b[^>]*>(.*)</\1\s*>", re.S)
_TAG = re.compile(r"<[^>]*>")


def element(raw: str) -> Tuple[str, str]:
    """Tag name and plain text of one HTML element string.

    Inline tags are stripped, entities unescaped and whitespace collapsed. A
    string that is not one well-formed element is read as a paragraph.
    """
    m = _ELEMENT.fullmatch(raw.strip())
    tag, inner = (m.group(1).lower(), m.group(2)) if m else ("p", raw)
    return tag, flat(html.unescape(_TAG.sub("", inner)))


def _table(rows: List[List[str]]) -> str:
    width = max(len(r) for r in rows)
    lines = ["| " + " | ".join(r + [""] * (width - len(r))) + " |" for r in rows]
    lines.insert(1, "| " + " | ".join(["---"] * width) + " |")
    return "\n".join(lines)


def cqa_markdown(title: str, contents: Sequence[str]) -> str:
    """`# title`, headings one level down, paragraphs, `- item` lists and pipe tables."""
    blocks = [heading(1, title)]
    items: List[str] = []
    rows: List[List[str]] = []

    def flush() -> None:
        if items:
            blocks.append("\n".join(items))
            items.clear()
        if rows:
            blocks.append(_table(rows))
            rows.clear()

    for raw in contents:
        tag, text = element(_str(raw, "contents"))
        if not text:
            continue
        if tag == "li":
            if rows:
                flush()
            line = "- " + text
            items.append("- \\" + text if fence_open(line) else line)
        elif tag == "tr":
            if items:
                flush()
            rows.append([flat(c) for c in text.split("|")])
        else:
            flush()
            if re.fullmatch(r"h[1-6]", tag):
                blocks.append(heading(int(tag[1]) + 1, text))
            else:
                blocks.append(safe_line(text))
    flush()
    return "\n\n".join(blocks) + "\n"


def cqa_dir(root: Path) -> Path:
    """The ConditionalQA files: as `fetch` writes them, or as a clone of its repository."""
    for d in (Path(root) / "conditionalqa" / "v1_0", Path(root) / "conditionalqa" / "repo" / "v1_0"):
        if (d / "documents.json").is_file():
            return d
    raise DataError(f"no conditionalqa/v1_0/documents.json under {root}")


def cqa_doc_id(url: str) -> str:
    return urlsplit(url).path.strip("/") or url


def load_cqa(root: Path, split: str) -> Split:
    d = cqa_dir(root)
    docs: Dict[str, Doc] = {}
    by_url: Dict[str, str] = {}
    path = d / "documents.json"
    with _record(path, "(top level)"):
        entries = _list(read_json(path), "documents")
    for n, entry in enumerate(entries):
        with _record(path, str(n)):
            entry = _dict(entry, "document")
            url = _str(entry.get("url"), "url")
            doc_id = cqa_doc_id(url)
            _expect(doc_id not in docs, f"duplicate document {doc_id}")
            title = flat(_str(entry.get("title"), "title"))
            contents = _list(entry.get("contents"), "contents")
            docs[doc_id] = Doc(doc_id, title, cqa_markdown(title, contents))
            by_url[url] = doc_id
    questions: List[Question] = []
    path = d / f"{split}.json"
    with _record(path, "(top level)"):
        entries = _list(read_json(path), split)
    for n, q in enumerate(entries):
        with _record(path, str(n)):
            q = _dict(q, "question")
            url = _str(q.get("url"), "url")
            _expect(url in by_url, f"question for unknown document {url}")
            question = flat(_str(q.get("question"), "question"))
            scenario = flat(_str(q.get("scenario") or "", "scenario"))
            evidence = [element(_str(e, "evidence"))[1]
                        for e in _list(q.get("evidences") or [], "evidences")]
            questions.append(Question(
                qid=_str(q.get("id"), "id"), doc_id=by_url[url], query=question,
                evidence=[evidence], answers=q.get("answers"),
                meta={"unanswerable": bool(q.get("not_answerable")), "annotators": 1,
                      "scenario": scenario},
            ))
    return Split("conditionalqa", split, docs, questions)


def load(dataset: str, root: Path, split: str) -> Split:
    if dataset == "qasper":
        return load_qasper(root, split)
    if dataset == "conditionalqa":
        return load_cqa(root, split)
    raise ValueError(f"unknown dataset {dataset!r}")


def query_variants(dataset: str, q: Question) -> Dict[str, str]:
    """Named queries for a question. `question` is the primary one."""
    out = {"question": q.query}
    if dataset == "conditionalqa" and q.meta.get("scenario"):
        out["scenario+question"] = f"{q.meta['scenario']} {q.query}"
    return out


# ---------------------------------------------------------------- evidence

@dataclass(frozen=True)
class Unit:
    text: str
    canon: str


@dataclass
class Item:
    """A question ready for the readers: its evidence sets as canonical units.

    The other fields record what `prepare` dropped: whether any annotator
    cited a table or figure, which kept sets lost such entries, and how many
    annotator sets were dropped entirely.
    """

    question: Question
    sets: List[List[Unit]]
    strict: List[bool]  # per set: every unit has 8+ words and occurs once in the document
    cites_floats: bool = False  # some annotator cited a table or figure
    lost_floats: List[bool] = field(default_factory=list)  # per kept set: it lost float entries
    sets_dropped: int = 0  # annotator sets with no text evidence left, or with text not found

    @property
    def has_strict(self) -> bool:
        return any(self.strict)

    @property
    def text_only(self) -> bool:
        """No annotator cited a table or figure."""
        return not self.cites_floats


@dataclass(frozen=True)
class Judgement:
    """How a delivered text meets a question's evidence.

    hit: some annotator's units all occur; strict: some such annotator's set
    is strict; any: at least one unit of some annotator occurs (the lenient
    rule); coverage: the largest fraction, over the annotators' sets, of
    that set's units that occur.
    """

    hit: bool
    strict: bool
    any: bool
    coverage: float


def prepare(q: Question, doc_canon: str) -> Tuple[Optional[Item], Optional[str]]:
    """Match a question's evidence to its document. Returns (item, None) or (None, reason).

    Float entries (tables, figures) are dropped from an annotator's set; the
    annotator stays only if text evidence remains and every remaining unit is
    found in the rendered document. So a kept set can have lost a table or
    figure part, and a hit on its text does not mean that part was
    delivered. When no annotator stays, the reason is the furthest any
    annotator got: no evidence, then tables or figures only, then evidence
    not found.
    """
    if q.meta.get("unanswerable"):
        return None, "unanswerable"
    sets: List[List[Unit]] = []
    lost: List[bool] = []
    stage = dropped = 0
    cites = False
    for raw in q.evidence:
        floats = any(e.startswith(FLOAT_PREFIX) for e in raw)
        cites = cites or floats
        units = [Unit(flat(e), canon(e)) for e in raw if not e.startswith(FLOAT_PREFIX)]
        units = [u for u in units if u.canon]
        if not units:
            stage = max(stage, 2 if floats else 1)
            dropped += 1
        elif not all(occurrences(doc_canon, u.canon) for u in units):
            stage = max(stage, 3)
            dropped += 1
        else:
            sets.append(units)
            lost.append(floats)
    if not sets:
        return None, {0: "no evidence", 1: "no evidence", 2: "tables or figures only",
                      3: "evidence not found"}[stage]
    strict = [all(len(u.canon.split()) >= STRICT_MIN_WORDS and occurrences(doc_canon, u.canon) == 1
                  for u in units) for units in sets]
    return Item(q, sets, strict, cites, lost, dropped), None


def judge(item: Item, delivered: str) -> Judgement:
    """Match the delivered text against every annotator's units, on word boundaries."""
    text = f" {canon(delivered)} "
    hit = strict = False
    coverage = 0.0
    for units, is_strict in zip(item.sets, item.strict):
        found = sum(1 for u in units if f" {u.canon} " in text)
        coverage = max(coverage, found / len(units))
        if found == len(units):
            hit = True
            strict = strict or is_strict
    return Judgement(hit, strict, coverage > 0, coverage)


def evidence_counts(items: Sequence[Item]) -> Dict[str, int]:
    """What dropping table and figure evidence did to the included questions."""
    return {
        "cite_floats": sum(1 for i in items if i.cites_floats),
        "kept_set_lost_floats": sum(1 for i in items if any(i.lost_floats)),
        "every_kept_set_lost_floats": sum(1 for i in items if all(i.lost_floats)),
        "sets_dropped": sum(i.sets_dropped for i in items),
        "questions_with_sets_dropped": sum(1 for i in items if i.sets_dropped),
        "text_only": sum(1 for i in items if i.text_only),
    }


def exclusion_counts(reasons: Sequence[Optional[str]]) -> Dict[str, int]:
    counts = Counter(r for r in reasons if r)
    out = {r: counts.get(r, 0) for r in REASONS}
    out["included"] = sum(1 for r in reasons if not r)
    out["total"] = len(reasons)
    return out
