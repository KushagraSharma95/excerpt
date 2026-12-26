"""Validator. Errors make a document ill formed; warnings are advisory."""
from __future__ import annotations

from typing import Dict, List, Tuple

from .model import Document
from .parser import index_rows
from .text import estimate_tokens

Diagnostic = Tuple[str, str, str]  # (severity, code, message)


def validate(doc: Document) -> List[Diagnostic]:
    out: List[Diagnostic] = [("error", code, f"line {line}: {msg}")
                             for line, code, msg in doc.diagnostics]

    # Well-formedness: two nodes may share an id only with disjoint scopes.
    by_id: Dict[str, List] = {}
    for n in doc.nodes:
        by_id.setdefault(n.id, []).append(n)
    for nid, group in by_id.items():
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if "all" in a.scope or "all" in b.scope or set(a.scope) & set(b.scope):
                    out.append(("error", "E010",
                                f"id {nid} is declared twice with overlapping scopes"))

    adj: Dict[str, List[str]] = {}
    for n in doc.nodes:
        for raw in n.bad_edge_lines():
            out.append(("error", "E011", f"node {n.id}: malformed edge: {raw.strip()}"))
        conf = n.attrs.get("confidence")
        if conf is not None:
            try:
                ok = 0.0 <= float(conf) <= 1.0
            except ValueError:
                ok = False
            if not ok:
                out.append(("error", "E012", f"node {n.id}: confidence must be in [0,1]"))
        for b in n.blocks_of("dense"):
            if estimate_tokens(b.text()) > 32:
                out.append(("warning", "W023", f"node {n.id}: ::dense exceeds 32 tokens"))
        for e in n.declared_edges():
            for end in (e.src, e.dst):
                if end not in by_id:
                    out.append(("warning", "W020",
                                f"node {n.id}: edge names unknown node {end}"))
            if e.label == "requires":
                adj.setdefault(e.src, []).append(e.dst)

    # Cycles among requires edges: prerequisite order needs an acyclic graph.
    state: Dict[str, int] = {}  # 1: the walk is inside the node; 2: done, no cycle

    def cyclic(root: str) -> bool:
        """Whether a depth-first walk from `root` meets a node it is still inside."""
        state[root] = 1
        stack = [(root, iter(adj[root]))]
        while stack:
            u, targets = stack[-1]
            for w in targets:
                if state.get(w) == 1:
                    return True
                if state.get(w) is None:
                    state[w] = 1
                    stack.append((w, iter(adj.get(w, []))))
                    break
            else:
                state[u] = 2
                stack.pop()
        return False

    for u in list(adj):
        if state.get(u) is None and cyclic(u):
            out.append(("warning", "W021", f"requires edges form a cycle through {u}"))
            break

    if doc.index is not None:
        cached = [r.strip() for r in doc.index if r.strip()]
        if cached != index_rows(doc):
            out.append(("warning", "W022",
                        "::index disagrees with the nodes; run `excerpt fmt` to regenerate it"))
    return out
