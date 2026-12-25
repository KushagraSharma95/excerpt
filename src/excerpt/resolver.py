"""The query protocol: search_index and resolve_context.

Everything here is defined through the reader's view V_r, so what a role
receives does not depend on content outside its scope. In
particular the cached ::index block of a file is never read; index rows and
term statistics are always computed from the visible nodes.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple

from .model import ALWAYS_BLOCKS, NEVER_BLOCKS, Block, Document, Node
from .parser import parse
from .text import BM25, atx_heading, estimate_tokens, fence_mask, read_utf8, terms
from .transpile import render_block, transpile

DEFAULT_DEPTH = 3
DEFAULT_HINTS = 3
DEFAULT_K = 4
DEFAULT_THETA = 0.8
_PROSE = ("full", "summary", "note", "example", "reference")


def load_text(text: str) -> Document:
    """Parse text. Plain Markdown is segmented with the transpiler's rules,

    which split oversized sections at their subheadings; the published benchmark measures
    this finer segmentation as the component with a clear benefit.
    """
    doc = parse(text)
    plain = all(n.implicit for n in doc.nodes) and doc.meta is None \
        and doc.schema is None and doc.index is None
    return transpile(text) if plain else doc


def load(path) -> Document:
    return load_text(read_utf8(path))


# ---------------------------------------------------------------- index

def _ranker(view: Sequence[Node]) -> BM25:
    return BM25([n.match_text() for n in view])


def rank(doc: Document, query: str, role: Optional[str] = None,
         k: int = DEFAULT_K) -> List[str]:
    """Identifiers of the k nodes of the view that best match the query."""
    view = doc.view(role)
    return [view[i].id for i in _ranker(view).top(query, k)]


def search_index(doc: Document, query: Optional[str] = None,
                 role: Optional[str] = None, form: Optional[str] = None,
                 hints: int = DEFAULT_HINTS) -> str:
    """The index of the document for a role, one row per visible node.

    Forms: `plain` (id|type|keywords), `compact` (id|keywords, dropping words
    already in the id) and `hinted` (compact, with `|*` on the rows whose text
    best matches the query). The query never filters rows.
    """
    view = doc.view(role)
    if form is None:
        form = "hinted" if query else "compact"
    marked: Set[int] = set()
    if form == "hinted" and query:
        marked = set(_ranker(view).top(query, hints))
    rows = []
    for i, n in enumerate(view):
        kws = n.keywords()
        if form == "plain":
            rows.append(f"{n.id}|{n.type}|{','.join(kws)}")
            continue
        id_terms = set(terms(n.id))
        kept = [k for k in kws if not set(terms(k)) <= id_terms]
        row = f"{n.id}|{','.join(kept)}"
        rows.append(row + "|*" if i in marked else row)
    return "\n".join(rows)


# ---------------------------------------------------------------- resolve

def requirement_graph(doc: Document, role: Optional[str],
                      query: Optional[str]) -> Dict[str, List[str]]:
    """Adjacency of active `requires` arcs with both endpoints in the view."""
    view = doc.view(role)
    ids = {n.id for n in view}
    adj: Dict[str, List[str]] = {n.id: [] for n in view}
    for n in view:
        for e in n.declared_edges():
            if e.label == "requires" and e.src in ids and e.dst in ids \
                    and e.active(query) and e.dst not in adj[e.src]:
                adj[e.src].append(e.dst)
    return adj


def resolve(doc: Document, ids: Sequence[str], role: Optional[str] = None,
            depth: int = DEFAULT_DEPTH, query: Optional[str] = None
            ) -> Tuple[List[str], List[str], Dict[str, int]]:
    """Resolve a request. Returns (order, missing, distance).

    `order` enumerates, without repetition, the visible nodes within `depth`
    requires-steps of the request, each after the nodes it requires (except
    inside a cycle). Closure is computed first and ordered second; a single
    depth-limited traversal would miss nodes
    that are first reached at the depth limit but have a shorter path.
    """
    adj = requirement_graph(doc, role, query)
    roots: List[str] = []
    missing: List[str] = []
    unknown: Set[str] = set()  # what `missing` holds
    dist: Dict[str, int] = {}
    queue: List[str] = []
    for i in ids:
        if i not in adj:
            if i not in unknown:
                unknown.add(i)
                missing.append(i)
        elif i not in dist:
            dist[i] = 0
            roots.append(i)
            queue.append(i)
    head = 0
    while head < len(queue):  # closure, breadth first
        u = queue[head]
        head += 1
        if dist[u] < depth:
            for w in adj[u]:
                if w not in dist:
                    dist[w] = dist[u] + 1
                    queue.append(w)
    order: List[str] = []
    seen: Set[str] = set()
    for root in roots:  # order, depth first, emit on leaving
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(adj[root]))]
        while stack:
            u, it = stack[-1]
            for w in it:
                if w in dist and w not in seen:
                    seen.add(w)
                    stack.append((w, iter(adj[w])))
                    break
            else:
                order.append(u)
                stack.pop()
    return order, missing, dist


# ---------------------------------------------------------------- render

def _paragraphs(lines: List[str]) -> List[List[str]]:
    mask, _ = fence_mask(lines)
    out: List[List[str]] = []
    cur: List[str] = []
    for line, fenced in zip(lines, mask):
        if not line.strip() and not fenced:
            if cur:
                out.append(cur)
                cur = []
        else:
            cur.append(line)
    if cur:
        out.append(cur)
    return out


def _strip(lines: List[str]) -> List[str]:
    a, b = 0, len(lines)
    while a < b and not lines[a].strip():
        a += 1
    while b > a and not lines[b - 1].strip():
        b -= 1
    return lines[a:b]


def _edge_line(node: Node, visible: Set[str], query: Optional[str]) -> Optional[str]:
    parts = []
    for e in node.declared_edges():
        if e.src == node.id and e.dst in visible and e.active(query):
            parts.append(f"{e.label} {e.dst}")
    return "edges: " + "; ".join(parts) if parts else None


def render_node(node: Node, visible: Set[str], level: str = "full",
                query: Optional[str] = None, passages: int = 0) -> str:
    """Text delivered for one node at the `full` or `dense` level."""
    return _render(node, visible, level, query, passages)[0]


def _render(node: Node, visible: Set[str], level: str, query: Optional[str],
            passages: int) -> Tuple[str, bool]:
    """The text of `render_node`, and whether it is the whole node."""
    if level == "dense":
        out = [f"--- node: {node.id} ({node.type}, dense) ---"]
        kws = node.keywords()
        summ = node.blocks_of("summary")
        if node.blocks_of("dense") or not summ:
            if kws:
                out.append("|".join(kws))
        else:
            out += _strip(summ[0].lines)
        for b in node.blocks_of(*ALWAYS_BLOCKS):
            out += _strip(render_block(b))
        return "\n".join(out), False

    # Units: (lines, always_kept). Prose is cut by paragraph; lists,
    # procedures, tables and code are never cut.
    units: List[Tuple[List[str], bool]] = []
    for b in node.blocks:
        if b.kind in NEVER_BLOCKS or b.kind in ("dense", "edges"):
            continue
        lines = _strip(render_block(b))
        if not lines:
            continue
        if b.kind in ALWAYS_BLOCKS:
            units.append((lines, True))
        elif b.kind in _PROSE and "raw" not in b.attrs:
            for p in _paragraphs(lines):
                units.append((p, bool(atx_heading(p[0]))))
        else:
            units.append((lines, False))

    keep = [True] * len(units)
    if passages > 0 and query:
        cand = [i for i, (_, always) in enumerate(units) if not always]
        if len(cand) > passages:
            top = BM25(["\n".join(units[i][0]) for i in cand]).top(query, passages)
            if top:  # a node none of whose passages matches is returned whole
                chosen = {cand[j] for j in top}
                keep = [always or i in chosen for i, (_, always) in enumerate(units)]

    first = units[0][0][0] if units else ""
    title = f": {node.title}" if node.title and not atx_heading(first) else ""
    out = [f"--- node: {node.id} ({node.type}){title} ---"]
    omitted = 0
    for (lines, _), k in zip(units, keep):
        if not k:
            omitted += 1
            continue
        if omitted:
            out += [f"[... {omitted} passage(s) omitted ...]", ""]
            omitted = 0
        out += lines + [""]
    if omitted:
        out += [f"[... {omitted} passage(s) omitted ...]", ""]
    if not all(keep):
        out.append(f"(partial: resolve id {node.id} without a query for the whole node)")
    edge = _edge_line(node, visible, query)
    if edge:
        out.append(edge)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out), all(keep)


@dataclass
class Delivery:
    text: str
    delivered: List[str] = field(default_factory=list)
    missing: List[str] = field(default_factory=list)
    stubbed: List[str] = field(default_factory=list)
    whole: bool = False
    reason: str = ""


def resolve_context(doc: Document, ids: Sequence[str], role: Optional[str] = None,
                    depth: int = DEFAULT_DEPTH, query: Optional[str] = None,
                    level: str = "full", dep_level: str = "full",
                    passages: int = 0, known: Optional[Set[str]] = None) -> Delivery:
    """Content of the requested nodes and every node they require.

    `known` is the set of identifiers already delivered whole in this session;
    a node sent at the `dense` level or cut by `passages` is not added to it. A
    dependency in it is replaced by a one-line stub; a node requested by
    identifier is always delivered, so a reader can recover lost context.
    An identifier outside the view and one that does not exist are reported
    in the same way.
    """
    order, missing, dist = resolve(doc, ids, role, depth, query)
    view = {n.id: n for n in doc.view(role)}
    visible = set(view)
    parts: List[str] = []
    complete: List[str] = []
    out = Delivery("", missing=missing)
    for i in order:
        node = view[i]
        if dist[i] == 0:
            text, is_whole = _render(node, visible, level, query, passages)
        elif known is not None and i in known:
            parts.append(f"--- node: {i} (required; already delivered in this session, "
                         "request it by id to get it again) ---")
            out.stubbed.append(i)
            continue
        else:
            text, is_whole = _render(node, visible, dep_level, query, 0)
        parts.append(text)
        out.delivered.append(i)
        if is_whole:
            complete.append(i)
    if missing:
        parts.append("missing: " + ", ".join(missing))
    out.text = "\n\n".join(parts)
    if known is not None:
        known.update(complete)
    return out


def search(doc: Document, query: str, role: Optional[str] = None,
           k: int = DEFAULT_K, depth: int = DEFAULT_DEPTH, passages: int = 0,
           known: Optional[Set[str]] = None) -> Delivery:
    """Lexical selection without a model call: BM25 picks k nodes, then resolve."""
    ids = rank(doc, query, role, k)
    if not ids:
        return Delivery("no node matches the query; call excerpt_index for all rows",
                        reason="no match")
    return resolve_context(doc, ids, role, depth, query, passages=passages, known=known)


# ---------------------------------------------------------------- read

def predicted_share(doc: Document, role: Optional[str] = None,
                    k: int = DEFAULT_K) -> Tuple[float, Dict[str, float]]:
    """Predicted read share: rho = min(1, (c*n + k*eta*S) / T), from node sizes alone."""
    view = doc.view(role)
    visible = {n.id for n in view}
    if not view:
        return 1.0, {}
    sizes = [estimate_tokens(render_node(n, visible)) for n in view]
    s = sum(sizes) or 1
    t = sum(estimate_tokens("\n".join(l for b in n.blocks if b.kind not in NEVER_BLOCKS
                                      for l in render_block(b))) for n in view) or 1
    index_tokens = estimate_tokens(search_index(doc, None, role, "compact"))
    eta = sum((x / s) ** 2 for x in sizes)
    rho = min(1.0, (index_tokens + k * eta * s) / t)
    return rho, {"n": len(view), "T": t, "S": s, "index": index_tokens, "eta": eta}


def whole(doc: Document, role: Optional[str] = None) -> str:
    """Every node of the view at the full level. Hidden nodes stay hidden."""
    view = doc.view(role)
    visible = {n.id for n in view}
    return "\n\n".join(render_node(n, visible) for n in view)


def read(doc: Document, query: Optional[str] = None, role: Optional[str] = None,
         k: int = DEFAULT_K, theta: float = DEFAULT_THETA, passages: int = 0,
         known: Optional[Set[str]] = None) -> Delivery:
    """Whole or partial reading.

    Returns the whole view when the predicted share of a selective reading is
    at least `theta`, or when there is no query to select by; otherwise
    selects by BM25.
    """
    rho, _ = predicted_share(doc, role, k)
    if query and rho < theta:
        d = search(doc, query, role, k, passages=passages, known=known)
        if d.delivered:
            d.reason = f"selective: predicted share {rho:.2f} < {theta}"
            return d
    view = doc.view(role)
    reason = "whole: no query" if not query else \
        f"whole: predicted share {rho:.2f} >= {theta}" if rho >= theta else \
        "whole: nothing matched the query"
    if known is not None:
        known.update(n.id for n in view)
    return Delivery(whole(doc, role), [n.id for n in view], whole=True, reason=reason)
