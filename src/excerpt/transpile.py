"""Markdown -> .exc conversion, rendering back, and the fidelity check.

Three stages: structural extraction, which is the
only stage that handles content; routing metadata; and a fidelity check that
uses a separately written line classifier.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .model import Block, Document, Node
from .text import (
    atx_heading, estimate_tokens, fence_close, fence_mask, fence_open,
    setext_underline, slug,
)

TAU_MAX = 600  # tokens; larger sections are split at their subheadings
MAX_SPLIT_LEVEL = 4

_OL = re.compile(r"^ {0,3}\d{1,9}[.)](\s|$)")
_UL = re.compile(r"^ {0,3}[-*+](\s|$)")
_HR = re.compile(r"^ {0,3}([-*_])([ \t]*\1){2,}[ \t]*$")
_QUOTE = re.compile(r"^ {0,3}>")
_ALERT = re.compile(r"^ {0,3}>\s*\[!(\w+)\]", re.I)
# These two are written so that a long line takes no more than linear time. In the
# first, no two runs of spaces stand next to each other. The second also takes a link
# without its closing parenthesis, and so does not search the same text again.
_TABLE_DELIM = re.compile(r"^\s*(?:\|\s*)?:?-+:?\s*(?:\|\s*:?-+:?\s*)*(?:\|\s*)?$")
_ANCHOR = re.compile(r"\]\(#([^)\s]+)(\)?)")
_WORD = re.compile(r"[a-z0-9](?:[a-z0-9_.+-]*[a-z0-9+])?")
_WARN = ("WARNING", "CAUTION", "DANGER", "IMPORTANT")
_NOTE = ("NOTE", "TIP", "INFO")

STOPWORDS = frozenset("""
a an and are as at be but by can do does for from has have how if in into is
it its may more must no not of on or our should so such than that the their
then there these this to up use used using was we what when where which will
with you your also all any each other only one two see via per etc
""".split())


@dataclass
class _Section:
    title: Optional[str]
    level: int
    lines: List[str]
    parent: Optional["_Section"] = None
    id: str = ""
    children: List["_Section"] = field(default_factory=list)


def _headings(lines: List[str], mask: List[bool]) -> List[Tuple[int, int, str]]:
    """(line index, level, text) of ATX and setext headings outside fences."""
    out = []
    n = len(lines)
    for i, line in enumerate(lines):
        if mask[i]:
            continue
        h = atx_heading(line)
        if h:
            out.append((i, h[0], h[1]))
            continue
        if (i + 1 < n and not mask[i + 1] and line.strip()
                and not line.startswith("    ")
                and not _OL.match(line) and not _UL.match(line)
                and not _QUOTE.match(line) and "|" not in line
                and (i == 0 or not lines[i - 1].strip() or mask[i - 1]
                     or atx_heading(lines[i - 1]))):
            lvl = setext_underline(lines[i + 1])
            if lvl:
                out.append((i, lvl, line.strip()))
    return out


def _is_list_item(line: str) -> bool:
    return bool(_OL.match(line) or (_UL.match(line) and not _HR.match(line)))


def type_blocks(lines: List[str]) -> List[Block]:
    """Assign every line of a node to exactly one typed block."""
    blocks: List[Block] = []
    n, i = len(lines), 0

    def add(kind: str, body: List[str], attrs: Optional[Dict[str, str]] = None):
        if kind == "full" and blocks and blocks[-1].kind == "full":
            blocks[-1].lines.extend(body)
        else:
            blocks.append(Block(kind, list(body), attrs or {}))

    while i < n:
        line = lines[i]
        if not line.strip():
            if blocks and blocks[-1].kind != "code":
                blocks[-1].lines.append(line)
            else:
                add("full", [line])
            i += 1
            continue
        if _is_list_item(line):
            kind = "steps" if _OL.match(line) else "list"
            j, fence = i, None
            while j < n:
                cur = lines[j]
                if fence is not None:
                    if fence_close(cur, fence):
                        fence = None
                    j += 1
                    continue
                if not cur.strip():
                    k = j
                    while k < n and not lines[k].strip():
                        k += 1
                    if k < n and (lines[k].startswith(("  ", "\t"))
                                  or _is_list_item(lines[k])):
                        j = k
                        continue
                    break
                if j > i and atx_heading(cur):
                    break
                fence = fence_open(cur)
                j += 1
            add(kind, lines[i:j])
            i = j
            continue
        fence = fence_open(line)
        if fence is not None:
            j = i + 1
            while j < n and not fence_close(lines[j], fence):
                j += 1
            attrs = {"open": line}
            if j < n:
                attrs["close"] = lines[j]
            add("code", lines[i + 1:j], attrs)
            i = min(j + 1, n)
            continue
        if "|" in line and i + 1 < n and "|" in lines[i + 1] \
                and _TABLE_DELIM.match(lines[i + 1]):
            j = i
            while j < n and lines[j].strip() and "|" in lines[j]:
                j += 1
            add("table", lines[i:j])
            i = j
            continue
        m = _ALERT.match(line)
        if m and m.group(1).upper() in _WARN + _NOTE:
            j = i
            while j < n and _QUOTE.match(lines[j]):
                j += 1
            kind = "warning" if m.group(1).upper() in _WARN else "note"
            add(kind, lines[i:j], {"marker": m.group(1).upper()})
            i = j
            continue
        add("full", [line])
        i += 1
    return blocks


def _split(sec: _Section, tau_max: int) -> None:
    """Split an oversized section one level further, down to level 4."""
    if estimate_tokens("\n".join(sec.lines)) <= tau_max:
        return
    mask, _ = fence_mask(sec.lines)
    heads = [h for h in _headings(sec.lines, mask)
             if h[0] > 0 and sec.level < h[1] <= MAX_SPLIT_LEVEL]
    if not heads:
        return
    level = min(h[1] for h in heads)
    cuts = [h for h in heads if h[1] == level]
    bounds = [h[0] for h in cuts] + [len(sec.lines)]
    for (start, _, title), end in zip(cuts, bounds[1:]):
        child = _Section(title, level, sec.lines[start:end], sec)
        sec.children.append(child)
    sec.lines = sec.lines[:bounds[0]]
    for child in sec.children:
        _split(child, tau_max)


def _gh_anchor(text: str) -> str:
    s = re.sub(r"[^\w\- ]", "", text.strip().lower())
    return s.replace(" ", "-")


def _keywords(texts: List[str], titles: List[Optional[str]], k: int = 8) -> List[List[str]]:
    """TF-IDF keywords per node against the other nodes, title terms boosted."""
    def words(t: str) -> List[str]:
        return [w for w in _WORD.findall(t.lower())
                if w not in STOPWORDS and len(w) > 1 and not w.isdigit()]
    tfs = [Counter(words(t)) for t in texts]
    df: Counter = Counter()
    for tf in tfs:
        df.update(tf.keys())
    n = len(texts)
    out = []
    for tf, title in zip(tfs, titles):
        boost = Counter(words(title or ""))
        score = {
            w: (c + 2 * boost.get(w, 0)) * (math.log((n + 1) / (df[w] + 1)) + 1)
            for w, c in tf.items()
        }
        ranked = sorted(score, key=lambda w: (-score[w], w))
        out.append(ranked[:k])
    return out


def transpile(markdown: str, tau_max: int = TAU_MAX, keywords: bool = True) -> Document:
    """Convert Markdown to an .exc document without changing content."""
    text = markdown.replace("\r\n", "\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()

    doc = Document(meta=["generator: excerpt-transpile", "verbatim: true"])
    used: Dict[str, int] = {}  # id -> the first number to try after it

    def claim(base: str, parent: Optional[_Section]) -> str:
        cand = base
        if cand in used and parent is not None and parent.id:
            cand = f"{parent.id}-{base}"
        if cand in used:
            k = used[cand]
            while f"{cand}-{k}" in used:
                k += 1
            used[cand] = k + 1  # ids are never given back, so lower numbers stay taken
            cand = f"{cand}-{k}"
        used[cand] = 2
        return cand

    # Front matter becomes a meta node that holds it verbatim.
    start = 0
    if lines and lines[0].strip() == "---":
        for j in range(1, len(lines)):
            if lines[j].strip() in ("---", "..."):
                node = Node(claim("_frontmatter", None), {"type": "meta"}, [
                    Block("code", lines[1:j], {"open": lines[0], "close": lines[j]})
                ])
                doc.nodes.append(node)
                start = j + 1
                break
    body = lines[start:]

    mask, _ = fence_mask(body)
    tops = [h for h in _headings(body, mask) if h[1] <= 2]
    sections: List[_Section] = []
    first = tops[0][0] if tops else len(body)
    lead = body[:first]
    if any(l.strip() for l in lead) or not tops:
        if lead:
            sections.append(_Section(None, 0, lead))
        lead = []
    bounds = [h[0] for h in tops] + [len(body)]
    for idx, ((s, level, title), e) in enumerate(zip(tops, bounds[1:])):
        sec_lines = body[s:e]
        if idx == 0 and lead:
            sec_lines = lead + sec_lines  # blank lines before the first heading
        sections.append(_Section(title, level, sec_lines))
    for sec in sections:
        if sec.title is not None:
            _split(sec, tau_max)

    flat: List[_Section] = []

    def walk(sec: _Section) -> None:
        sec.id = claim("_preamble" if sec.title is None else slug(sec.title), sec.parent)
        flat.append(sec)
        for c in sec.children:
            walk(c)

    for sec in sections:
        walk(sec)

    # Anchors of all headings map to the node that holds the heading line.
    anchors: Dict[str, str] = {}
    for sec in flat:
        m, _ = fence_mask(sec.lines)
        for _, _, title in _headings(sec.lines, m):
            anchors.setdefault(_gh_anchor(title), sec.id)

    typed = [type_blocks(sec.lines) for sec in flat]
    kws = _keywords(["\n".join(s.lines) for s in flat], [s.title for s in flat]) \
        if keywords else [[] for _ in flat]

    for sec, blocks, kw in zip(flat, typed, kws):
        attrs: Dict[str, str] = {
            "type": "step" if any(b.kind == "steps" for b in blocks) else "concept"
        }
        if sec.title:
            attrs["title"] = sec.title
        out: List[Block] = []
        if kw:
            out.append(Block("dense", ["|".join(kw)]))
        out += blocks
        edges = [f"  ->[:contains] {c.id}" for c in sec.children]
        m, _ = fence_mask(sec.lines)
        seen = set()
        for line, fenced in zip(sec.lines, m):
            if fenced:
                continue
            for a, closed in _ANCHOR.findall(line):
                target = anchors.get(a.lower()) if closed else None
                if target and target != sec.id and target not in seen:
                    seen.add(target)
                    edges.append(f"  ->[:see-also] {target}")
        if edges:
            out.append(Block("edges", edges))
        doc.nodes.append(Node(sec.id, attrs, out))
    return doc


def is_verbatim(doc: Document) -> bool:
    return bool(doc.meta) and any(l.strip() == "verbatim: true" for l in doc.meta)


def _quote(lines: List[str], marker: str) -> List[str]:
    if any(l.strip() for l in lines) and _QUOTE.match(next(l for l in lines if l.strip())):
        return lines
    return [f"> [!{marker}]"] + [("> " + l).rstrip() for l in lines]


def render_block(b: Block) -> List[str]:
    """Markdown lines for one content block; metadata blocks render to nothing."""
    if b.kind in ("dense", "route", "tests", "edges"):
        return []
    if b.kind == "code":
        if "open" in b.attrs:
            close = [b.attrs["close"]] if "close" in b.attrs else []
            return [b.attrs["open"]] + b.lines + close
        return ["```" + b.attrs.get("lang", "")] + b.lines + ["```"]
    if b.kind == "warning":
        return _quote(b.lines, b.attrs.get("marker", "WARNING"))
    if b.kind == "policy":
        return _quote(b.lines, "IMPORTANT")
    if b.kind == "note":
        return _quote(b.lines, b.attrs.get("marker", "NOTE"))
    if b.kind in ("assertion", "changelog"):
        return ["```" + b.kind] + b.lines + ["```"]
    return list(b.lines)


def render(doc: Document) -> str:
    """Write a document as plain Markdown without tags."""
    verbatim = is_verbatim(doc)
    out: List[str] = []
    for n in doc.nodes:
        body: List[str] = []
        for b in n.blocks:
            part = render_block(b)
            if not part:
                continue
            if body and not verbatim and body[-1].strip():
                body.append("")
            body += part
        if not verbatim and not n.implicit:
            first = next((l for l in body if l.strip()), "")
            if n.title and not atx_heading(first):
                body = [f"## {n.title}", ""] + body
            if out and out[-1].strip():
                out.append("")
        out += body
    return "\n".join(out) + "\n"


# --- Fidelity check. Written separately from type_blocks and
# sharing with it only the fence and heading recognizers. ---

def _classify(markdown: str):
    k: List[Counter] = [Counter(), Counter(), Counter(), Counter()]
    seq: List[Tuple[int, object]] = []
    fence = None
    for line in markdown.replace("\r\n", "\n").split("\n"):
        if fence is not None:
            if fence_close(line, fence):
                fence = None
                item = (3, " ".join(line.split()))
            else:
                item = (0, line)
        else:
            fence = fence_open(line)
            flat = " ".join(line.split())
            if not flat:
                continue
            head = None if fence else atx_heading(line)
            if head:
                item = (2, (head[0], " ".join(head[1].split())))
            elif fence is None and flat.startswith("|"):
                item = (1, flat)
            else:
                item = (3, flat)
        k[item[0]][item[1]] += 1
        seq.append(item)
    return k, seq


@dataclass
class Fidelity:
    phi: float
    exact: bool
    lost: List[str]
    added: List[str]


def fidelity(markdown: str, doc: Document, lam: float = 0.02) -> Fidelity:
    """Score a conversion against its source."""
    k_src, seq_src = _classify(markdown)
    k_out, seq_out = _classify(render(doc))
    c = sum(sum(x.values()) for x in k_src)
    lost = [str(e) for a, b in zip(k_src, k_out) for e in (a - b).elements()]
    added = [str(e) for a, b in zip(k_src, k_out) for e in (b - a).elements()]
    phi = max(0.0, 1 - (len(lost) / c if c else 0) - lam * len(added))
    return Fidelity(phi, seq_src == seq_out, lost, added)
