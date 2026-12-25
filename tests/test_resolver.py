"""The query protocol, including randomized checks of its two guarantees."""
import random
from pathlib import Path

from excerpt import Document, parse
from excerpt.resolver import (
    rank, read, resolve, resolve_context, search, search_index,
)

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "runbook.exc"
ROLES = (None, "a", "b", "c")
WORDS = "alpha beta gamma delta deploy key vault region install python cache".split()


def example():
    return parse(EXAMPLE.read_text())


def test_index_forms():
    doc = example()
    plain = search_index(doc, form="plain").splitlines()
    assert plain[1] == "install|step|python3.11+,pip,venv,requirements.txt"
    assert not any(r.startswith("api-keys") for r in plain)  # no role: scope=all only
    compact = search_index(doc, role="worker").splitlines()
    assert "api-keys|request from orchestrator" in compact   # "api key" repeats the id
    hinted = search_index(doc, "which region do we run in").splitlines()
    marked = [r for r in hinted if r.endswith("|*")]
    assert "configure|config.toml,region,log level|*" in marked and len(marked) <= 3
    # The query marks rows; it never filters them.
    assert len(hinted) == len(search_index(doc).splitlines())


def test_resolve_delivers_prerequisites_first():
    doc = example()
    order, missing, _ = resolve(doc, ["deploy-prod"], role="worker")
    assert order == ["concept-virtualenv", "install", "api-keys", "configure", "deploy-prod"]
    assert missing == []
    text = resolve_context(doc, ["deploy-prod"], role="worker").text
    assert "get_secret" in text and "Vault" not in text
    assert "second approver" in text


def test_depth_limit():
    doc = example()
    assert resolve(doc, ["deploy-prod"], depth=0)[0] == ["deploy-prod"]
    assert resolve(doc, ["deploy-prod"], depth=1)[0] == ["configure", "deploy-prod"]


def test_hidden_and_absent_ids_look_the_same():
    doc = example()
    d = resolve_context(doc, ["api-keys", "no-such-node"])
    assert d.text == "missing: api-keys, no-such-node" and d.delivered == []


def test_dense_level_keeps_warnings_and_policies():
    doc = example()
    text = resolve_context(doc, ["install"], level="dense", depth=0).text
    assert "python3.11+|pip|venv" in text and "system Python" in text
    assert "python -m venv" not in text
    assert "second approver" in resolve_context(doc, ["deploy-prod"], level="dense", depth=0).text


def test_route_text_is_matched_but_never_delivered():
    doc = example()
    assert rank(doc, "settings file", k=1) == ["configure"]
    assert "settings file" not in resolve_context(doc, ["configure"]).text


def test_conditional_edge():
    doc = example()
    assert "see-also troubleshoot" not in resolve_context(doc, ["deploy-prod"], depth=0).text
    assert "see-also troubleshoot" in resolve_context(
        doc, ["deploy-prod"], depth=0, query="how do I rollback").text


def test_session_stubs_delivered_dependencies():
    doc = example()
    known = set()
    resolve_context(doc, ["install"], known=known)
    assert known == {"concept-virtualenv", "install"}
    d = resolve_context(doc, ["configure"], known=known)
    assert d.stubbed == ["concept-virtualenv", "install"]
    assert "python -m venv" not in d.text and "config.toml" in d.text
    # A node requested by id is always delivered again.
    assert "python -m venv" in resolve_context(doc, ["install"], known=known).text


def test_session_counts_only_nodes_delivered_whole():
    text = ("::node[id=base]\nApples are red.\n\nBananas are yellow.\n::end\n"
            "::node[id=top]\nCherries.\n::edges\n->[:requires] base\n::end\n::end\n")
    doc = parse(text)

    def later(known):
        return resolve_context(doc, ["top"], known=known)

    for part in ({"level": "dense"}, {"query": "yellow", "passages": 1}):
        known = set()
        assert resolve_context(doc, ["base"], known=known, **part).delivered == ["base"]
        assert known == set()
        d = later(known)
        assert d.stubbed == [] and "Apples" in d.text  # sent whole, and so it counts now
        assert known == {"base", "top"} and later(known).stubbed == ["base"]
        # A node that was sent whole before stays so when a part of it is sent again.
        resolve_context(doc, ["base"], known=known, **part)
        assert later(known).stubbed == ["base"]
    # `passages` that leave nothing out deliver the whole node.
    for whole in ({"query": "yellow", "passages": 2}, {"query": "zebra", "passages": 1},
                  {"passages": 1}):
        known = set()
        resolve_context(doc, ["base"], known=known, **whole)
        assert known == {"base"}
    # What a node sent in part requires is sent whole.
    known = set()
    resolve_context(doc, ["top"], level="dense", known=known)
    assert known == {"base"}
    known = set()
    search(doc, "yellow", k=1, passages=1, known=known)
    assert known == set()


def test_search_and_read():
    doc = example()
    d = search(doc, "permission denied on deploy", k=1)
    assert d.delivered[-1] == "troubleshoot"
    assert read(doc, None).whole
    assert read(doc, "permission denied", theta=1.01).delivered  # forced selective
    whole = read(doc, "permission denied", role="worker", theta=0.0)
    assert whole.whole and "Vault" not in whole.text  # whole means the whole view


def test_passages_cut_prose_only():
    text = ("::node[id=n]\n# N\n\nApples are red.\n\nBananas are yellow.\n\n"
            "Cherries are small.\n\n::steps\n1. one\n2. two\n::end\n"
            "::warning\nMind the gap.\n::end\n::end\n")
    doc = parse(text)
    out = resolve_context(doc, ["n"], query="yellow bananas", passages=1).text
    assert "Bananas" in out and "Apples" not in out and "Cherries" not in out
    assert "# N" in out and "Mind the gap" in out and "omitted" in out
    whole = resolve_context(doc, ["n"], query="zebra", passages=1).text
    assert "Apples" in whole and "1. one" in whole  # nothing matched: whole node


def test_passages_never_cut_a_node_that_is_only_required():
    doc = parse("::node[id=base]\nApples are red.\n\nBananas are yellow.\n\nCherries.\n::end\n"
                "::node[id=top]\nYellow paint.\n\nGreen paint.\n::edges\n->[:requires] base\n"
                "::end\n::end\n")
    for d in (resolve_context(doc, ["top"], query="yellow paint", passages=1),
              search(doc, "yellow paint", k=1, passages=1)):
        assert d.delivered == ["base", "top"]
        base, top = d.text.split("--- node: top")
        assert "Apples" in base and "Cherries" in base and "omitted" not in base
        assert "Green" not in top and "omitted" in top


def test_closure_is_computed_before_order():
    # a -> b -> c -> d and a -> c. With depth 2, d is at distance 2 through the
    # short path; a depth-first search that reaches c first at the limit loses d.
    edges = {"a": ["b", "c"], "b": ["c"], "c": ["d"], "d": []}
    text = "".join(
        f"::node[id={u}]\nx\n::edges\n" + "".join(f"->[:requires] {w}\n" for w in ws)
        + "::end\n::end\n" for u, ws in edges.items())
    order, _, dist = resolve(parse(text), ["a"], depth=2)
    assert set(order) == {"a", "b", "c", "d"} and dist["d"] == 2
    assert order.index("d") < order.index("c") < order.index("b") < order.index("a")


# ----------------------------------------------------------------- randomized

def random_document(rng):
    n = rng.randint(1, 12)
    ids = [f"n{i}" for i in range(n)]
    specs = []
    for i in ids:
        if rng.random() < 0.2:
            specs += [(i, "a"), (i, "b")]  # role variants
        else:
            specs.append((i, rng.choice(["all", "all", "a", "b", "a,b"])))
    parts = []
    for i, scope in specs:
        lines = [f"::node[id={i} scope={scope}]",
                 " ".join(rng.choice(WORDS) for _ in range(rng.randint(1, 12)))]
        if rng.random() < 0.3:
            lines += ["::warning", "careful " + rng.choice(WORDS), "::end"]
        edges = []
        for _ in range(rng.randint(0, 3)):
            arrow = rng.choice(["->", "->", "<-", "<>"])
            label = rng.choice(["requires", "requires", "see-also", "supersedes"])
            cond = " condition='query contains vault'" if rng.random() < 0.2 else ""
            target = rng.choice(ids + ["ghost"])
            edges.append(f"  {arrow}[:{label}{cond}] {target}")
        if edges:
            lines += ["::edges"] + edges + ["::end"]
        lines.append("::end")
        parts.append("\n".join(lines))
    return parse("\n".join(parts) + "\n")


def brute_force(doc, role, query, ids, depth):
    view = {n.id for n in doc.view(role)}
    arcs = {(e.src, e.dst) for n in doc.view(role) for e in n.declared_edges()
            if e.label == "requires" and e.active(query)
            and e.src in view and e.dst in view}
    roots = {i for i in ids if i in view}
    layer, ball = set(roots), set(roots)
    for _ in range(depth):
        layer = {w for u, w in arcs if u in layer} - ball
        ball |= layer
    sub = {(u, w) for u, w in arcs if u in ball and w in ball}

    def reaches(src, dst):
        seen, todo = set(), [src]
        while todo:
            u = todo.pop()
            for a, b in sub:
                if a == u and b not in seen:
                    seen.add(b)
                    todo.append(b)
        return dst in seen

    return view, ball, sub, reaches


def test_resolution_on_random_documents():
    rng = random.Random(20260430)
    for _ in range(300):
        doc = random_document(rng)
        all_ids = sorted({n.id for n in doc.nodes}) + ["ghost"]
        for role in ROLES:
            ids = rng.sample(all_ids, rng.randint(1, min(4, len(all_ids))))
            depth = rng.randint(0, 4)
            query = rng.choice([None, "open the vault"])
            order, missing, _ = resolve(doc, ids, role, depth, query)
            view, ball, sub, reaches = brute_force(doc, role, query, ids, depth)
            assert len(order) == len(set(order))                    # (i) no repetition
            assert set(order) == ball                               # (i) exactly B
            pos = {u: k for k, u in enumerate(order)}
            for u, w in sub:                                        # (ii) order
                assert pos[w] < pos[u] or reaches(w, u)
            assert set(missing) == {i for i in ids if i not in view}  # (iii)


def test_view_independence_on_random_documents():
    rng = random.Random(27820)
    for _ in range(300):
        doc = random_document(rng)
        doc.index = ["leak|concept|a|-|secret keyword"]  # a cached index is never trusted
        all_ids = sorted({n.id for n in doc.nodes}) + ["ghost"]
        for role in ROLES:
            restricted = Document(nodes=doc.view(role))
            ids = rng.sample(all_ids, rng.randint(1, min(4, len(all_ids))))
            query = rng.choice([None, "vault key region", "deploy python"])
            for form in ("plain", "compact", "hinted"):
                assert search_index(doc, query, role, form) == \
                    search_index(restricted, query, role, form)
            for level in ("full", "dense"):
                a = resolve_context(doc, ids, role, query=query, level=level, passages=1)
                b = resolve_context(restricted, ids, role, query=query, level=level, passages=1)
                assert (a.text, a.delivered, a.missing) == (b.text, b.delivered, b.missing)
            if query:
                assert search(doc, query, role).text == search(restricted, query, role).text
            assert read(doc, query, role).text == read(restricted, query, role).text
