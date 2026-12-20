"""Line-oriented parser and serializer for .exc files.

Nodes do not nest and blocks do not nest, so the reader is a small state
machine. Any Markdown file with no tag line outside a code fence parses into
implicit nodes, one per level-1 or level-2 heading.
"""
from __future__ import annotations

import re
from typing import Dict, List, Optional, Tuple

from .model import (
    BLOCK_NAMES, FILE_BLOCKS, MARKDOWN_BLOCKS, RESERVED, Block, Document, Node,
)
from .text import atx_heading, fence_close, fence_mask, fence_open, slug

_TAG_HEAD = re.compile(r"^ {0,3}::([A-Za-z][A-Za-z0-9_-]*)")
_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_ESCAPED = re.compile(r"^(\s*)\\(\\*::)")
_NEEDS_ESCAPE = re.compile(r"^\s*\\+::")
_BARE_OK = re.compile(r"^[^\s\"'\]]+$")


def parse_attrs(s: str, pos: int = 0) -> Optional[Tuple[Dict[str, str], int]]:
    """Parse `key[=value] ...` up to an unquoted `]`. Returns (attrs, end)."""
    attrs: Dict[str, str] = {}
    n = len(s)
    while True:
        while pos < n and s[pos] in " \t":
            pos += 1
        if pos >= n:
            return None
        if s[pos] == "]":
            return attrs, pos + 1
        m = _KEY.match(s, pos)
        if not m:
            return None
        key, pos = m.group(0), m.end()
        if pos < n and s[pos] == "=":
            pos += 1
            if pos < n and s[pos] == '"':
                pos += 1
                buf = []
                while pos < n and s[pos] != '"':
                    if s[pos] == "\\" and pos + 1 < n and s[pos + 1] in '"\\':
                        pos += 1
                    buf.append(s[pos])
                    pos += 1
                if pos >= n:
                    return None
                pos += 1
                attrs[key] = "".join(buf)
            elif pos < n and s[pos] == "'":
                end = s.find("'", pos + 1)
                if end < 0:
                    return None
                attrs[key] = s[pos + 1:end]
                pos = end + 1
            else:
                start = pos
                while pos < n and s[pos] not in " \t\"']":
                    pos += 1
                attrs[key] = s[start:pos]
        else:
            attrs[key] = "true"


def parse_tag(line: str) -> Optional[Tuple[str, Dict[str, str]]]:
    """Return (name, attrs) if `line` is a tag line, else None."""
    m = _TAG_HEAD.match(line)
    if not m or m.group(1) not in RESERVED:
        return None
    pos, attrs = m.end(), {}
    if pos < len(line) and line[pos] == "[":
        res = parse_attrs(line, pos + 1)
        if res is None:
            return None
        attrs, pos = res
    rest = line[pos:].strip()
    if rest and not rest.startswith("#"):
        return None
    return m.group(1), attrs


def _unescape(line: str) -> str:
    return _ESCAPED.sub(r"\1\2", line, count=1)


def _escape(line: str) -> str:
    if _NEEDS_ESCAPE.match(line) or parse_tag(line) is not None:
        i = len(line) - len(line.lstrip())
        return line[:i] + "\\" + line[i:]
    return line


class _Parser:
    def __init__(self) -> None:
        self.doc = Document()
        self.ids: Dict[str, int] = {}
        self.buf: List[Tuple[int, str, bool]] = []  # top-level content

    def diag(self, line: int, code: str, msg: str) -> None:
        self.doc.diagnostics.append((line, code, msg))

    def unique(self, base: str) -> str:
        k = self.ids.get(base, 0) + 1
        self.ids[base] = k
        return base if k == 1 else f"{base}-{k}"

    def flush(self) -> None:
        """Group buffered top-level content into implicit nodes."""
        buf, self.buf = self.buf, []
        if not any(text.strip() for _, text, _ in buf):
            return
        cur: Optional[Node] = None
        pending: List[str] = []
        first_line = buf[0][0]

        def close() -> None:
            nonlocal cur, pending
            if cur is None:
                if any(t.strip() for t in pending):
                    cur = Node(self.unique("_preamble"), {}, [], True, first_line)
                else:
                    pending = []
                    return
            cur.blocks.append(Block("full", pending, {}, True))
            self.doc.nodes.append(cur)
            cur, pending = None, []

        for lineno, text, fenced in buf:
            head = None if fenced else atx_heading(text)
            if head and head[0] <= 2:
                close()
                cur = Node(self.unique(slug(head[1])), {"title": head[1]}, [],
                           True, lineno)
            pending.append(text)
        close()

    def parse(self, text: str) -> Document:
        lines = text.split("\n")
        if lines and lines[-1] == "":
            lines.pop()
        lines = [ln[:-1] if ln.endswith("\r") else ln for ln in lines]

        state = "top"
        fence = None            # open fence in the current Markdown context
        node: Optional[Node] = None
        block: Optional[Block] = None
        file_lines: Optional[List[str]] = None
        literal = False         # current block is read without fence tracking

        def content(line: str) -> Tuple[str, bool]:
            """Track fences; return (line as read, was inside a fence)."""
            nonlocal fence
            if literal:
                return _unescape(line), False
            if fence is not None:
                if fence_close(line, fence):
                    fence = None
                return line, True
            fence = fence_open(line)
            if fence is not None:
                return line, True
            return _unescape(line), False

        def close_implicit() -> None:
            nonlocal block
            if block is not None and block.implicit:
                if any(l.strip() for l in block.lines):
                    node.blocks.append(block)
                block = None

        for i, line in enumerate(lines, 1):
            tag = None if fence is not None else parse_tag(line)
            name = tag[0] if tag else None

            if state == "top":
                if name in FILE_BLOCKS:
                    self.flush()
                    file_lines, state = [], "file:" + name
                elif name == "node":
                    self.flush()
                    attrs = dict(tag[1])
                    nid = attrs.pop("id", None)
                    if not nid:
                        self.diag(i, "E001", "node without an id")
                        nid = self.unique("_anonymous")
                    node, state = Node(nid, attrs, [], False, i), "node"
                else:
                    if name is not None:
                        self.diag(i, "E002", f"::{name} outside a node; read as content")
                    text_, fenced = content(line)
                    self.buf.append((i, text_, fenced))
            elif state.startswith("file:"):
                if name == "end":
                    setattr(self.doc, state[5:], file_lines)
                    file_lines, state = None, "top"
                else:
                    file_lines.append(line)
            elif state == "node":
                if name == "end":
                    close_implicit()
                    self.doc.nodes.append(node)
                    node, state = None, "top"
                elif name in BLOCK_NAMES:
                    close_implicit()
                    block = Block(name, [], dict(tag[1]))
                    literal = name not in MARKDOWN_BLOCKS or "raw" in block.attrs
                    state = "block"
                else:
                    if name is not None:
                        self.diag(i, "E003", f"::{name} inside a node; read as content")
                    if block is None:
                        block = Block("full", [], {}, True)
                    block.lines.append(content(line)[0])
            else:  # block
                if name == "end":
                    node.blocks.append(block)
                    block, literal, state = None, False, "node"
                else:
                    block.lines.append(content(line)[0])

        end = len(lines)
        if state == "block":
            self.diag(end, "E004", f"::{block.kind} is not closed")
            node.blocks.append(block)
            block, state = None, "node"
        if state == "node":
            self.diag(end, "E005", f"node {node.id} is not closed")
            close_implicit()
            self.doc.nodes.append(node)
        elif state.startswith("file:"):
            self.diag(end, "E006", f"::{state[5:]} is not closed")
            setattr(self.doc, state[5:], file_lines)
        self.flush()
        return self.doc


def parse(text: str) -> Document:
    """Parse the text of an .exc or Markdown file into a Document."""
    return _Parser().parse(text)


def format_attrs(attrs: Dict[str, str]) -> str:
    parts = []
    for k, v in attrs.items():
        if v == "true":
            parts.append(k)
        elif _BARE_OK.match(v):
            parts.append(f"{k}={v}")
        else:
            esc = v.replace("\\", "\\\\").replace('"', '\\"')
            parts.append(f'{k}="{esc}"')
    return " ".join(parts)


def _block_lines(b: Block) -> List[str]:
    attrs = dict(b.attrs)
    if b.kind in MARKDOWN_BLOCKS and "raw" not in attrs:
        mask, still_open = fence_mask(b.lines)
        if still_open:
            attrs["raw"] = "true"
            body = [_escape(l) for l in b.lines]
        else:
            body = [l if m else _escape(l) for l, m in zip(b.lines, mask)]
        if b.implicit and not still_open:
            return body
    else:
        body = [_escape(l) for l in b.lines]
    head = f"::{b.kind}" + (f"[{format_attrs(attrs)}]" if attrs else "")
    return [head] + body + ["::end"]


def index_rows(doc: Document) -> List[str]:
    """The cached ::index rows: id|type|scope|confidence|keywords."""
    rows = []
    for n in doc.nodes:
        kws = ",".join(k.replace(",", " ") for k in n.keywords())
        rows.append("|".join([
            n.id, n.type, ",".join(n.scope), n.attrs.get("confidence", "-"), kws,
        ]))
    return rows


def serialize(doc: Document, regenerate_index: bool = False) -> str:
    """Write a Document as .exc text. The output parses back to the same document."""
    out: List[str] = []
    for name in ("meta", "schema"):
        lines = getattr(doc, name)
        if lines is not None:
            out += [f"::{name}"] + lines + ["::end", ""]
    index = index_rows(doc) if regenerate_index else doc.index
    if index is not None:
        out += ["::index"] + index + ["::end", ""]
    for n in doc.nodes:
        if n.implicit:
            for b in n.blocks:
                mask, _ = fence_mask(b.lines)
                out += [l if m else _escape(l) for l, m in zip(b.lines, mask)]
            continue
        attrs = {"id": n.id}
        attrs.update(n.attrs)
        out.append(f"::node[{format_attrs(attrs)}]")
        for b in n.blocks:
            out += _block_lines(b)
        out += ["::end", ""]
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + "\n"
