"""Deterministic readers: stand-ins for how an agent reads a file.

Each reader takes a prepared document and a query and returns what it
delivered, the tokens of each tool call it stands for, whether it read the
whole file, and how many tokens of the file's own text the delivery
contains (`covered`). Selection and rendering come from the objectgraph
engine.

Covered tokens are counted by lines, which the token estimate allows since
it is additive over lines (see `tokens`). The grep readers know which file
lines their windows hold. For text the engine renders (node headers,
omitted-passage markers and hints around verbatim file lines), each
non-empty delivered line that equals a non-empty file line, both stripped
of surrounding whitespace, counts, at most as many times as that line
occurs in the file. So 0 <= covered <= file tokens, and what a delivery
does not cover is the text a follow-up read still has to deliver.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Set, Tuple

from objectgraph import resolver
from objectgraph.text import terms
from objectgraph.transpile import STOPWORDS

from . import tokens
from .datasets import DataError, Doc, Item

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
    covered: Optional[int] = None  # tokens of the file's own text delivered; None for the oracle

    @property
    def tokens(self) -> int:
        return sum(self.calls)

    @property
    def tool_calls(self) -> int:
        return len(self.calls)


class Prepared:
    """A document ready for reading: parsed once, with its non-empty lines indexed.

    An empty document (no tokens) is refused, since shares divide by its size.
    """

    def __init__(self, doc: Doc):
        self.doc = doc
        self.file_tokens = tokens.count(doc.markdown)
        if self.file_tokens == 0:
            raise DataError(f"document {doc.doc_id!r} is empty")
        self.og = resolver.load_text(doc.markdown)
        self.lines = [line for line in doc.markdown.split("\n") if line.strip()]
        self.line_terms: List[Set[str]] = [set(terms(line)) for line in self.lines]
        self.line_tokens = [tokens.count(line) for line in self.lines]
        if sum(self.line_tokens) != self.file_tokens:  # covered counts rely on this
            raise RuntimeError("the token estimate is not additive over lines")
        self.line_counts = Counter(line.strip() for line in self.lines)

    def covered(self, text: str) -> int:
        """Tokens of file lines in `text`, each file line matched at most as often as it occurs."""
        left = Counter(self.line_counts)
        total = 0
        for line in text.split("\n"):
            s = line.strip()
            if s and left[s] > 0:
                left[s] -= 1
                total += tokens.count(s)
        return total


def _one(doc: Prepared, text: str, whole: bool = False) -> Reading:
    """One call delivering engine-rendered text, its coverage found by line matching."""
    return Reading(text, (tokens.count(text),), whole, doc.covered(text))


def whole(doc: Prepared, query: str) -> Reading:
    """The raw Markdown file, in one call: it covers the whole file."""
    return Reading(doc.doc.markdown, (doc.file_tokens,), True, doc.file_tokens)


def bm25_nodes(k: int) -> Callable[[Prepared, str], Reading]:
    def read(doc: Prepared, query: str) -> Reading:
        return _one(doc, resolver.search(doc.og, query, k=k).text)
    return read


def bm25_passages(passages: int) -> Callable[[Prepared, str], Reading]:
    def read(doc: Prepared, query: str) -> Reading:
        return _one(doc, resolver.search(doc.og, query, k=4, passages=passages).text)
    return read


def share_rule(doc: Prepared, query: str) -> Reading:
    """`resolver.read` with its defaults: whole when the predicted share is at least 0.8.

    A whole read here is the engine's rendering of every node, so its
    coverage is found by line matching like any other rendering.
    """
    d = resolver.read(doc.og, query)
    return _one(doc, d.text, d.whole)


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


def _grep(doc: Prepared, query: str) -> Tuple[str, str, int]:
    """The hit lines, the windows, and the file tokens the windows cover.

    Windows are disjoint, so their lines are distinct file lines, and every
    hit line lies in its window.
    """
    hits = grep_hits(doc, grep_terms(doc, query))
    windows = grep_windows(doc, hits)
    found = "\n".join(doc.lines[i] for i in hits)
    text = "\n--\n".join("\n".join(doc.lines[lo:hi + 1]) for lo, hi in windows)
    covered = sum(doc.line_tokens[i] for lo, hi in windows for i in range(lo, hi + 1))
    return found, text, covered


def grep_1call(doc: Prepared, query: str) -> Reading:
    """One call that returns the windows around the hits."""
    _, windows, covered = _grep(doc, query)
    return Reading(windows, (tokens.count(windows),), False, covered)


def grep_2call(doc: Prepared, query: str) -> Reading:
    """A call that returns the hit lines, then one that returns the windows.

    The hit lines recur inside the windows, so the first call adds nothing
    to what the second covers. With no hits there is nothing to read, so it
    stands for one empty call.
    """
    found, windows, covered = _grep(doc, query)
    if not found:
        return Reading("", (0,), False, 0)
    return Reading(found + "\n" + windows, (tokens.count(found), tokens.count(windows)), False, covered)


def oracle(item: Item) -> Reading:
    """Only the gold evidence of the annotator whose evidence is shortest: a lower bound.

    Its coverage is not meaningful and stays None.
    """
    texts = ["\n\n".join(u.text for u in units) for units in item.sets]
    text = min(texts, key=lambda t: (tokens.count(t), t))
    return Reading(text, (tokens.count(text),))


READERS: Dict[str, Callable[[Prepared, str], Reading]] = {"whole": whole}
READERS.update({f"bm25-nodes@{k}": bm25_nodes(k) for k in (1, 2, 4, 8)})
READERS.update({f"bm25-passages@4x{p}": bm25_passages(p) for p in PASSAGES})
READERS.update({"share-rule@0.8": share_rule, "grep-1call": grep_1call, "grep-2call": grep_2call})
ORACLE = "oracle-evidence"
NAMES = tuple(READERS) + (ORACLE,)
PASSAGE_READERS = tuple(f"bm25-passages@4x{p}" for p in PASSAGES)
