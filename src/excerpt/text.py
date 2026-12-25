"""Shared text helpers: fences, headings, slugs, terms, token estimates, BM25."""
from __future__ import annotations

import math
import re
from collections import Counter
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

_FENCE_RE = re.compile(r"^\s*(?:(?:[-*+]|\d+[.)])\s+)*(`{3,}|~{3,})(.*)$")
_ATX_RE = re.compile(r"^ {0,3}(#{1,6})(?:[ \t](.*))?$")
_SETEXT_RE = re.compile(r"^ {0,3}(=+|-+)[ \t]*$")
_TERM_RE = re.compile(r"[a-z0-9]+")


def drop_mark(text: str) -> str:
    """The text of a UTF-8 file without the byte order mark at its start.

    Used in place of the codec utf-8-sig, which takes a file that is only a
    part of a mark for an empty one.
    """
    return text[1:] if text.startswith("\ufeff") else text


def read_utf8(path) -> str:
    return drop_mark(Path(path).read_text(encoding="utf-8"))


def fence_open(line: str) -> Optional[Tuple[str, int]]:
    """Return (char, length) if `line` opens a code fence.

    Fences are recognized at any indentation and after list markers, which is
    more permissive than CommonMark.
    """
    m = _FENCE_RE.match(line)
    if not m:
        return None
    run, rest = m.group(1), m.group(2)
    if run[0] == "`" and "`" in rest:
        return None  # inline code such as ```x```
    return run[0], len(run)


def fence_close(line: str, fence: Tuple[str, int]) -> bool:
    s = line.strip()
    return len(s) >= fence[1] and set(s) == {fence[0]}


def fence_mask(lines: Sequence[str]) -> Tuple[List[bool], bool]:
    """mask[i] is True if line i is a fence delimiter or inside a fence.

    Also returns whether a fence is still open at the end.
    """
    mask: List[bool] = []
    cur: Optional[Tuple[str, int]] = None
    for line in lines:
        if cur is None:
            cur = fence_open(line)
            mask.append(cur is not None)
        else:
            mask.append(True)
            if fence_close(line, cur):
                cur = None
    return mask, cur is not None


def atx_heading(line: str) -> Optional[Tuple[int, str]]:
    m = _ATX_RE.match(line)
    if not m:
        return None
    # The closing #s are removed here and not by the pattern, which would
    # backtrack over every run of spaces in the line.
    text = (m.group(2) or "").strip(" \t")
    body = text.rstrip("#")
    if body != text and body.endswith((" ", "\t")):
        text = body
    return len(m.group(1)), text.strip()


def setext_underline(line: str) -> Optional[int]:
    m = _SETEXT_RE.match(line)
    if not m:
        return None
    return 1 if m.group(1)[0] == "=" else 2


def slug(text: str) -> str:
    s = re.sub(r"[`*_~\[\]()<>]", "", text.lower())
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "section"


def terms(text: str) -> List[str]:
    """Lower-cased alphanumeric runs with a plural `s` removed."""
    out = []
    for t in _TERM_RE.findall(text.lower()):
        if len(t) > 3 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]
        out.append(t)
    return out


def estimate_tokens(text: str) -> int:
    """A dependency-free token estimate.

    The format's benchmark counts tokens with tiktoken. To stay within the
    standard library we estimate: about one token per word or punctuation
    mark, with long words costing more. Use it for relative sizes only.
    """
    n = 0
    for piece in re.findall(r"[A-Za-z0-9]+|[^\sA-Za-z0-9]", text):
        n += max(1, (len(piece) + 3) // 4) if piece[0].isalnum() else 1
    return n


class BM25:
    """BM25 over a list of texts (k1 = 1.2, b = 0.75)."""

    def __init__(self, texts: Sequence[str], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tfs: List[Counter] = [Counter(terms(t)) for t in texts]
        self.lens = [sum(tf.values()) for tf in self.tfs]
        self.n = len(texts)
        self.avg = (sum(self.lens) / self.n) if self.n else 0.0
        self.df: Dict[str, int] = Counter()
        for tf in self.tfs:
            self.df.update(tf.keys())

    def scores(self, query: str) -> List[float]:
        q = sorted(set(terms(query)))
        out = []
        for tf, length in zip(self.tfs, self.lens):
            s = 0.0
            for t in q:
                f = tf.get(t, 0)
                if not f:
                    continue
                df = self.df[t]
                idf = math.log(1 + (self.n - df + 0.5) / (df + 0.5))
                norm = 1 - self.b + self.b * (length / self.avg if self.avg else 0)
                s += idf * f * (self.k1 + 1) / (f + self.k1 * norm)
            out.append(s)
        return out

    def top(self, query: str, k: int) -> List[int]:
        """Indexes of the k best-matching texts with a positive score."""
        sc = self.scores(query)
        order = sorted(range(self.n), key=lambda i: (-sc[i], i))
        return [i for i in order[:k] if sc[i] > 0]
