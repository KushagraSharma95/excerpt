"""Deterministic readers: stand-ins for how an agent reads a file.

Each reader takes a prepared document and a query and returns what it
delivered, the tokens of each tool call it stands for, and whether it read
the whole file. Selection and rendering come from the objectgraph engine.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Set, Tuple

from objectgraph import resolver
from objectgraph.text import terms
from objectgraph.transpile import STOPWORDS

from . import tokens
from .datasets import Doc, Item

# Question words removed from grep patterns, on top of the engine's stopwords.
QUESTION_WORDS = frozenset("""
what which who whom whose why how when where whether is are was were be been
being do does did done can could would should shall will might must i me my
mine am
""".split())
_STOP = STOPWORDS | QUESTION_WORDS
STOP_TERMS = frozenset(_STOP | set(terms(" ".join(sorted(_STOP)))))  # also as `terms` folds them
GREP_TERMS = 3
GREP_MAX_HITS = 8
PASSAGES = (1, 2, 3)  # passages kept per node by bm25-passages, with k = 4 nodes


@dataclass(frozen=True)
class Reading:
    text: str  # everything delivered, all calls together
    calls: Tuple[int, ...]  # tokens delivered by each tool call
    whole: bool = False

    @property
    def tokens(self) -> int:
        return sum(self.calls)

    @property
    def tool_calls(self) -> int:
        return len(self.calls)


class Prepared:
    """A document ready for reading: parsed once, with its non-empty lines indexed."""

    def __init__(self, doc: Doc):
        self.doc = doc
        self.og = resolver.load_text(doc.markdown)
        self.lines = [line for line in doc.markdown.split("\n") if line.strip()]
        self.line_terms: List[Set[str]] = [set(terms(line)) for line in self.lines]
        self.file_tokens = tokens.count(doc.markdown)


def _one(text: str, whole: bool = False) -> Reading:
    return Reading(text, (tokens.count(text),), whole)


def whole(doc: Prepared, query: str) -> Reading:
    """The raw Markdown file, in one call."""
    return Reading(doc.doc.markdown, (doc.file_tokens,), True)


def bm25_nodes(k: int) -> Callable[[Prepared, str], Reading]:
    def read(doc: Prepared, query: str) -> Reading:
        return _one(resolver.search(doc.og, query, k=k).text)
    return read


def bm25_passages(passages: int) -> Callable[[Prepared, str], Reading]:
    def read(doc: Prepared, query: str) -> Reading:
        return _one(resolver.search(doc.og, query, k=4, passages=passages).text)
    return read


def share_rule(doc: Prepared, query: str) -> Reading:
    """`resolver.read` with its defaults: whole when the predicted share is at least 0.8."""
    d = resolver.read(doc.og, query)
    return _one(d.text, d.whole)


def grep_terms(doc: Prepared, query: str) -> List[str]:
    """Up to three query terms that occur in the file, rarest first by lines containing them."""
    seen: List[str] = []
    for t in terms(query):
        if t not in STOP_TERMS and t not in seen:
            seen.append(t)
    lines_with = {t: sum(1 for ts in doc.line_terms if t in ts) for t in seen}
    present = [t for t in seen if lines_with[t]]
    present.sort(key=lambda t: (lines_with[t], seen.index(t)))
    return present[:GREP_TERMS]


def grep_hits(doc: Prepared, chosen: List[str]) -> List[int]:
    """Indexes of non-empty lines with a chosen term; past eight, the best then earliest eight."""
    want = set(chosen)
    hits = [(-len(want & ts), i) for i, ts in enumerate(doc.line_terms) if want & ts]
    if len(hits) > GREP_MAX_HITS:
        hits = sorted(hits)[:GREP_MAX_HITS]
    return sorted(i for _, i in hits)


def grep_windows(doc: Prepared, hits: List[int]) -> List[Tuple[int, int]]:
    """Each hit with one non-empty line on each side, overlapping or touching windows merged."""
    runs: List[List[int]] = []
    for i in hits:
        lo, hi = max(0, i - 1), min(len(doc.lines) - 1, i + 1)
        if runs and lo <= runs[-1][1] + 1:
            runs[-1][1] = max(runs[-1][1], hi)
        else:
            runs.append([lo, hi])
    return [(lo, hi) for lo, hi in runs]


def _grep(doc: Prepared, query: str) -> Tuple[str, str]:
    hits = grep_hits(doc, grep_terms(doc, query))
    found = "\n".join(doc.lines[i] for i in hits)
    windows = "\n--\n".join("\n".join(doc.lines[lo:hi + 1]) for lo, hi in grep_windows(doc, hits))
    return found, windows


def grep_1call(doc: Prepared, query: str) -> Reading:
    """One call that returns the windows around the hits."""
    _, windows = _grep(doc, query)
    return _one(windows)


def grep_2call(doc: Prepared, query: str) -> Reading:
    """A call that returns the hit lines, then one that returns the windows.

    With no hits there is nothing to read, so it stands for one empty call.
    """
    found, windows = _grep(doc, query)
    if not found:
        return Reading("", (0,))
    return Reading(found + "\n" + windows, (tokens.count(found), tokens.count(windows)))


def oracle(item: Item) -> Reading:
    """Only the gold evidence of the annotator whose evidence is shortest: a lower bound."""
    texts = ["\n\n".join(u.text for u in units) for units in item.sets]
    return _one(min(texts, key=lambda t: (tokens.count(t), t)))


READERS: Dict[str, Callable[[Prepared, str], Reading]] = {"whole": whole}
READERS.update({f"bm25-nodes@{k}": bm25_nodes(k) for k in (1, 2, 4, 8)})
READERS.update({f"bm25-passages@4x{p}": bm25_passages(p) for p in PASSAGES})
READERS.update({"share-rule@0.8": share_rule, "grep-1call": grep_1call, "grep-2call": grep_2call})
ORACLE = "oracle-evidence"
NAMES = tuple(READERS) + (ORACLE,)
PASSAGE_READERS = tuple(f"bm25-passages@4x{p}" for p in PASSAGES)
