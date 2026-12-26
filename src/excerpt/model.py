"""Data model for .exc documents."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

FILE_BLOCKS = ("meta", "schema", "index")
MARKDOWN_BLOCKS = (
    "summary", "full", "list", "note", "example", "reference",
    "steps", "warning", "policy",
)
RAW_BLOCKS = (
    "dense", "code", "table", "edges", "assertion", "changelog",
    "route", "tests",
)
BLOCK_NAMES = MARKDOWN_BLOCKS + RAW_BLOCKS
RESERVED = FILE_BLOCKS + ("node", "end") + BLOCK_NAMES  # 22 names

# Blocks that hold the document's content, in contrast to routing metadata.
CONTENT_BLOCKS = (
    "summary", "full", "list", "note", "example", "reference", "steps",
    "code", "table", "warning", "policy", "assertion", "changelog",
)
# Blocks delivered at every level.
ALWAYS_BLOCKS = ("warning", "policy")
# Blocks that are never delivered to the reader.
NEVER_BLOCKS = ("route", "tests")

CORE_LABELS = (
    "requires", "precedes", "see-also", "supersedes", "elaborates",
    "contradicts", "contains", "related",
)

_EDGE_RE = re.compile(
    r"^\s*(->|<-|<>)\s*\[\s*:([A-Za-z_][\w-]*)"
    r"(?:\s+condition=(?:'([^']*)'|\"([^\"]*)\"))?\s*\]\s*(\S+)\s*$"
)
# The text begins and ends with a character that is not a space, which keeps the search
# linear. The second form is for a text of spaces alone; its last character stands for it.
_COND_RE = re.compile(r"^\s*query\s+contains\s+(\S(?:.*\S)?|[^\S\n])\s*$", re.I)


@dataclass
class Block:
    kind: str
    lines: List[str] = field(default_factory=list)
    attrs: Dict[str, str] = field(default_factory=dict)
    implicit: bool = False  # content lines of a node outside any block

    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass(frozen=True)
class Edge:
    """A normalized arc: `src` -label-> `dst`, optionally conditional."""
    src: str
    label: str
    dst: str
    condition: Optional[str] = None  # the TEXT of "query contains TEXT"

    def active(self, query: Optional[str]) -> bool:
        if self.condition is None:
            return True
        return bool(query) and self.condition.lower() in query.lower()


@dataclass
class Node:
    id: str
    attrs: Dict[str, str] = field(default_factory=dict)
    blocks: List[Block] = field(default_factory=list)
    implicit: bool = False  # derived from a Markdown heading, not a ::node tag
    line: int = 0

    @property
    def type(self) -> str:
        return self.attrs.get("type", "concept")

    @property
    def scope(self) -> Tuple[str, ...]:
        raw = self.attrs.get("scope", "all")
        parts = tuple(p.strip() for p in raw.split(",") if p.strip())
        return parts or ("all",)

    @property
    def title(self) -> Optional[str]:
        return self.attrs.get("title")

    def visible_to(self, role: Optional[str]) -> bool:
        scope = self.scope
        return "all" in scope or (role is not None and role in scope)

    def blocks_of(self, *kinds: str) -> List[Block]:
        return [b for b in self.blocks if b.kind in kinds]

    def keywords(self) -> List[str]:
        """Keywords from ::dense or, failing that, from the title."""
        for b in self.blocks_of("dense"):
            kws = [k.strip() for k in re.split(r"[|\n]", b.text()) if k.strip()]
            if kws:
                return kws
        if self.title:
            return [self.title]
        return []

    def match_text(self) -> str:
        """Text used for lexical matching: everything except ::tests.

        ::route text is matched but never delivered.
        """
        parts = [self.id.replace("-", " ")]
        if self.title:
            parts.append(self.title)
        for b in self.blocks:
            if b.kind in ("tests", "edges"):
                continue
            parts.append(b.text())
        return "\n".join(parts)

    def declared_edges(self) -> List[Edge]:
        """Edges declared in this node, normalized over the three arrows."""
        out: List[Edge] = []
        for b in self.blocks_of("edges"):
            for raw in b.lines:
                m = _EDGE_RE.match(raw)
                if not m:
                    continue
                arrow, label, c1, c2, target = m.groups()
                cond = c1 if c1 is not None else c2
                if cond is not None:
                    cm = _COND_RE.match(cond)
                    cond = cm.group(1) if cm else cond
                if arrow in ("->", "<>"):
                    out.append(Edge(self.id, label, target, cond))
                if arrow in ("<-", "<>"):
                    out.append(Edge(target, label, self.id, cond))
        return out

    def bad_edge_lines(self) -> List[str]:
        return [
            raw for b in self.blocks_of("edges") for raw in b.lines
            if raw.strip() and not _EDGE_RE.match(raw)
        ]


@dataclass
class Document:
    nodes: List[Node] = field(default_factory=list)
    meta: Optional[List[str]] = None
    schema: Optional[List[str]] = None
    index: Optional[List[str]] = None  # cached rows; never trusted by readers
    diagnostics: List[Tuple[int, str, str]] = field(default_factory=list)

    def view(self, role: Optional[str] = None) -> List[Node]:
        """V_r: the nodes visible to `role`, in file order."""
        return [n for n in self.nodes if n.visible_to(role)]

    def lookup(self, node_id: str, role: Optional[str] = None) -> Optional[Node]:
        for n in self.nodes:
            if n.id == node_id and n.visible_to(role):
                return n
        return None
