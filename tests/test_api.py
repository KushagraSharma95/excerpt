"""The public API: its names, signatures and argument checks, and that it returns
what the resolver returns."""
import inspect
import math
import sys
from fractions import Fraction
from operator import attrgetter
from pathlib import Path
from types import ModuleType

import pytest

import excerpt
from excerpt import Delivery, Session, model, resolver

ROOT = Path(__file__).resolve().parent.parent
RUNBOOK = ROOT / "examples" / "runbook.exc"
HANDBOOK = ROOT / "examples" / "handbook.md"
REFERENCE = (ROOT / "docs" / "api.md").read_text(encoding="utf-8")
DOC = excerpt.load(RUNBOOK)

SIGNATURES = {
    "load": '(path, *, encoding="utf-8")',
    "loads": "(text)",
    "search": "(doc, query, *, k=4, depth=3, passages=0, role=None)",
    "index": "(doc, query=None, *, form=None, hints=3, role=None)",
    "resolve": '(doc, ids, *, depth=3, query=None, level="full", role=None)',
    "read": "(doc, query=None, *, k=4, theta=0.8, passages=0, role=None)",
    "Session": "(doc, *, role=None)",
    "Session.search": "(self, query, *, k=4, depth=3, passages=0)",
    "Session.index": "(self, query=None, *, form=None, hints=3)",
    "Session.resolve": '(self, ids, *, depth=3, query=None, level="full")',
    "Session.read": "(self, query=None, *, k=4, theta=0.8, passages=0)",
    "Session.reset": "(self)",
    "parse": "(text)",
    "serialize": "(doc, regenerate_index=False)",
    "transpile": "(markdown, tau_max=600, keywords=True)",
    "render": "(doc)",
    "validate": "(doc)",
    "fidelity": "(markdown, doc, lam=0.02)",
}


# ------------------------------------------------------------ names, signatures

def test_exported_names():
    assert excerpt.__all__ == [
        "load", "loads", "search", "index", "resolve", "read", "Session", "Delivery",
        "Document", "Node", "parse", "serialize", "transpile", "render", "validate",
        "fidelity", "__version__"]
    public = {name for name, value in vars(excerpt).items()
              if not name.startswith("_") and not isinstance(value, ModuleType)}
    assert public == set(excerpt.__all__) - {"__version__"}
    assert excerpt.Delivery is resolver.Delivery
    assert excerpt.Document is model.Document and excerpt.Node is model.Node


@pytest.mark.parametrize("name", SIGNATURES)
def test_signature(name):
    function = attrgetter(name)(excerpt)
    signature = inspect.signature(function)
    parameters = [p.replace(annotation=p.empty) for p in signature.parameters.values()]
    bare = signature.replace(parameters=parameters, return_annotation=signature.empty)
    assert str(bare).replace("'", '"') == SIGNATURES[name]
    documented = name.split(".")[-1] + SIGNATURES[name].replace("self, ", "").replace("self", "")
    assert documented in REFERENCE
    positional = [p for p in parameters if p.kind is p.POSITIONAL_OR_KEYWORD]
    with pytest.raises(TypeError, match="positional argument"):  # options are keyword-only
        function(*[None] * (len(positional) + 1))


# ------------------------------------------------------------ load

def test_load_and_loads():
    class Somewhere:
        def __fspath__(self):
            return str(HANDBOOK)

    for path in (RUNBOOK, HANDBOOK):
        doc = resolver.load(path)
        assert excerpt.load(path) == excerpt.load(str(path)) == doc
        assert excerpt.loads(path.read_text(encoding="utf-8")) == doc
    assert excerpt.load(Somewhere()) == doc


def test_load_encoding_and_file_errors(tmp_path):
    path = tmp_path / "doc.md"
    path.write_bytes("# Größe\n".encode("latin-1"))
    assert excerpt.load(path, encoding="latin-1").nodes[0].title == "Größe"
    with pytest.raises(UnicodeDecodeError):
        excerpt.load(path)
    with pytest.raises(FileNotFoundError):
        excerpt.load(tmp_path / "absent.md")
    with pytest.raises(LookupError, match="unknown encoding: no-such-encoding"):
        excerpt.load(path, encoding="no-such-encoding")
    for encoding in (None, 8, b"utf-8"):
        with pytest.raises(TypeError, match="^encoding must be a str, got "):
            excerpt.load(path, encoding=encoding)


@pytest.mark.skipif(sys.version_info < (3, 10), reason="the name is new in Python 3.10")
def test_load_in_the_encoding_of_the_locale(tmp_path):
    path = tmp_path / "doc.md"
    path.write_bytes(b"\xef\xbb\xbf# Title\n")
    text = path.read_text(encoding="locale")
    doc = excerpt.load(path, encoding="locale")
    assert doc == excerpt.loads(text[1:] if text[0] == "\ufeff" else text)


def test_loads_keeps_a_byte_order_mark():
    text = "\ufeff# Title\n\ntext\n"
    assert excerpt.loads(text) == resolver.load_text(text) != excerpt.loads(text[1:])


def test_load_and_loads_check_their_argument():
    for function, parameter, values in (
            (excerpt.load, "path", (None, 3, b"doc.md")),
            (excerpt.loads, "text", (None, b"# Title", RUNBOOK))):
        for value in values:
            with pytest.raises(TypeError, match=f"^{parameter} must "):
                function(value)


# ------------------------------------------------------------ same as the resolver

def resolver_call(name, doc, role, query=None, ids=None, **options):
    if name == "search":
        return resolver.search(doc, query, role, **options)
    if name == "index":
        return resolver.search_index(doc, query, role, **options)
    if name == "resolve":
        return resolver.resolve_context(doc, ids, role, query=query, **options)
    return resolver.read(doc, query, role, **options)


ASK = {"query": "how do I run the rollback of a release"}
IDS = {"ids": ["deploy-prod", "deploying", "no-such-node"]}


@pytest.mark.parametrize("name, arguments", [
    ("search", ASK),
    ("search", {**ASK, "k": 1}),
    ("search", {**ASK, "depth": 1}),
    ("search", {**ASK, "k": 1, "depth": 0, "passages": 1}),
    ("index", {}),
    ("index", ASK),
    ("index", {**ASK, "hints": 0}),
    ("index", {**ASK, "hints": 1}),
    ("index", {**ASK, "form": "plain"}),
    ("index", {**ASK, "form": "compact"}),
    ("index", {"form": "hinted"}),
    ("resolve", IDS),
    ("resolve", {"ids": ("install",)}),
    ("resolve", {**IDS, "depth": 0}),
    ("resolve", {**IDS, "depth": 1}),
    ("resolve", {**IDS, **ASK}),
    ("resolve", {**IDS, "level": "dense"}),
    ("read", {}),
    ("read", ASK),
    ("read", {**ASK, "k": 1}),
    ("read", {**ASK, "k": 1, "passages": 1}),
    ("read", {**ASK, "k": 1, "theta": 0}),
    ("read", {**ASK, "k": 2, "theta": 1}),
    ("read", {**ASK, "k": 1, "theta": Fraction(1, 3)}),
])
def test_returns_what_the_resolver_returns(name, arguments):
    for path in (RUNBOOK, HANDBOOK):
        doc = excerpt.load(path)
        for role in (None, "worker", "nobody"):
            expected = resolver_call(name, doc, role, **arguments)
            assert getattr(excerpt, name)(doc, role=role, **arguments) == expected
            assert getattr(Session(doc, role=role), name)(**arguments) == expected


def test_search_without_a_match():
    session = Session(DOC)
    session.resolve(["install"])
    assert excerpt.search(DOC, "zebra") == Delivery("", reason="no match")
    assert session.search("zebra") == Delivery("", reason="no match")
    assert session.delivered == {"concept-virtualenv", "install"}


def test_blank_query_counts_as_none():
    for blank in ("", " \t\n"):
        assert excerpt.index(DOC, blank) == excerpt.index(DOC)
        assert excerpt.read(DOC, blank) == excerpt.read(DOC)
        assert excerpt.resolve(DOC, ["install"], query=blank) == excerpt.resolve(DOC, ["install"])


def test_functions_keep_no_state():
    excerpt.resolve(DOC, ["install"])
    assert excerpt.resolve(DOC, ["configure"]).stubbed == []
    for name, options in (("search", {"k": 1}), ("read", {"k": 1, "theta": 1})):
        def call(function, *args):
            return function(*args, "install the dependencies", **options)

        first, second = (call(getattr(excerpt, name), DOC) for _ in range(2))
        assert first == second and not second.whole and not second.stubbed
        session = Session(DOC)  # the same calls on one session do stub
        assert call(getattr(session, name)) == first
        assert call(getattr(session, name)).stubbed == ["concept-virtualenv"]


def test_a_long_query_is_passed_whole():
    query = "qqqq " * 40 + "rollback"
    for name, arguments in (("search", {"k": 1}), ("index", {}), ("read", {"k": 1}),
                            ("resolve", {"ids": ["deploy-prod"], "depth": 0})):
        expected = resolver_call(name, DOC, None, query=query, **arguments)
        assert expected != resolver_call(name, DOC, None, query="qqqq", **arguments)
        assert getattr(excerpt, name)(DOC, query=query, **arguments) == expected


def test_resolve_keeps_the_order_of_the_ids():
    ids = ["troubleshoot", "configure", "install"]  # the reverse of the file
    found = excerpt.resolve(DOC, ids, depth=0)
    assert found == resolver.resolve_context(DOC, ids, depth=0)
    assert found.delivered == ["troubleshoot", "install", "configure"]  # configure needs install


def test_large_numbers_are_not_capped():
    n = 150  # each node requires the next and has n passages that match
    doc = excerpt.loads("".join(
        f"::node[id=n{i}]\n" + "word\n\n" * n + f"::edges\n->[:requires] n{i + 1}\n::end\n::end\n"
        for i in range(n)))
    query = {"query": "word"}
    for name, arguments in (("search", {**query, "k": n - 1, "depth": 0}),
                            ("search", {**query, "k": 1, "depth": n - 2}),
                            ("search", {**query, "k": 1, "depth": 0, "passages": n - 1}),
                            ("index", {**query, "hints": n - 1}),
                            ("resolve", {"ids": ["n0"], "depth": n - 2}),
                            ("read", {**query, "k": n - 1, "theta": 1}),
                            ("read", {**query, "k": 1, "passages": n - 1})):
        expected = resolver_call(name, doc, None, **arguments)
        assert getattr(excerpt, name)(doc, **arguments) == expected
    assert len(excerpt.search(doc, "word", k=n - 1, depth=0).delivered) == n - 1
    assert len(excerpt.resolve(doc, ["n0"], depth=n - 2).delivered) == n - 1
    assert excerpt.index(doc, "word", hints=n - 1).count("|*") == n - 1
    assert excerpt.search(doc, "word", k=1, depth=0, passages=n - 1).text.count("word") == n - 1


def test_role_is_passed_exactly():
    doc = excerpt.loads("::node[id=open]\nx\n::end\n::node[id=closed scope=worker]\nx\n::end\n")
    for role, seen in (("worker", ["open", "closed"]), ("Worker", ["open"]),
                       (" worker", ["open"]), ("worker\n", ["open"]), (" ", ["open"])):
        assert Session(doc, role=role).role == role
        for name, arguments in (("search", {"query": "x"}), ("index", {}), ("read", {}),
                                ("resolve", {"ids": ["open", "closed"]})):
            expected = resolver_call(name, doc, role, **arguments)
            assert getattr(excerpt, name)(doc, role=role, **arguments) == expected
        assert excerpt.read(doc, role=role).delivered == seen


# ------------------------------------------------------------ argument checks

VALID = {"search": ASK, "index": {}, "resolve": IDS, "read": ASK}
NOT_INT = [True, 1.0, "1", None]
# (function, parameter): values of a wrong type, values out of range
WRONG = {
    ("search", "query"): ([None, 3, b"release"], ["", " \t\n"]),
    ("search", "k"): (NOT_INT, [0, -1]),
    ("search", "depth"): (NOT_INT, [-1]),
    ("search", "passages"): (NOT_INT, [-1]),
    ("index", "query"): ([3, b"release"], []),
    ("index", "form"): ([3, b"plain", ["plain"]], ["wide", ""]),
    ("index", "hints"): (NOT_INT, [-1]),
    ("resolve", "ids"): ([None, 3, "install", "", b"install", b"", bytearray(), {"install"},
                          iter(["install"])], [[], ()]),
    ("resolve", "depth"): (NOT_INT, [-1]),
    ("resolve", "query"): ([3, b"release"], []),
    ("resolve", "level"): ([None, 3, b"full"], ["brief", ""]),
    ("read", "query"): ([3, b"release"], []),
    ("read", "k"): (NOT_INT, [0, -1]),
    ("read", "theta"): ([True, "0.5", None, 1j], [-0.1, 1.1, math.nan, math.inf]),
    ("read", "passages"): (NOT_INT, [-1]),
    **{(name, "role"): ([3, b"worker"], [""]) for name in VALID},
}


@pytest.mark.parametrize("name, parameter, value, error", [
    pytest.param(name, parameter, value, error, id=f"{name}-{parameter}-{value!r:.12}")
    for (name, parameter), wrong in WRONG.items()
    for error, values in zip((TypeError, ValueError), wrong) for value in values])
def test_argument_checks(name, parameter, value, error):
    arguments = {**VALID[name], parameter: value}
    session = {"role": arguments.pop("role")} if parameter == "role" else {}
    for call in (lambda: getattr(excerpt, name)(DOC, **arguments, **session),
                 lambda: getattr(Session(DOC, **session), name)(**arguments)):
        with pytest.raises(error) as caught:
            call()
        assert str(caught.value).startswith(f"{parameter} must ")
        assert str(caught.value).endswith(f", got {value!r}") or parameter == "ids"


def test_the_wrong_id_is_named():
    for call in (lambda ids: excerpt.resolve(DOC, ids), Session(DOC).resolve):
        with pytest.raises(TypeError, match="^ids must hold only str, got 3$"):
            call(["install", 3])


def test_doc_must_be_a_document():
    text = RUNBOOK.read_text(encoding="utf-8")
    for doc in (None, RUNBOOK, text):
        for call in (lambda: Session(doc), lambda: excerpt.search(doc, "q"),
                     lambda: excerpt.index(doc), lambda: excerpt.resolve(doc, ["install"]),
                     lambda: excerpt.read(doc)):
            with pytest.raises(TypeError, match="^doc must be a Document, got ") as caught:
                call()
            assert len(str(caught.value)) < 100  # not the whole text


# ------------------------------------------------------------ session

def test_session_stubs_what_it_has_sent():
    session = Session(DOC)
    session.resolve(["install"])
    later = session.resolve(["configure"])
    assert (later.delivered, later.stubbed) == (["configure"], ["concept-virtualenv", "install"])
    assert "python -m venv" not in later.text
    assert "python -m venv" in session.resolve(["install"]).text  # asked for by id: sent again


def test_session_does_not_count_a_node_sent_in_part():
    session = Session(DOC)
    assert session.resolve(["install"], level="dense").delivered == [
        "concept-virtualenv", "install"]
    assert session.delivered == {"concept-virtualenv"}
    later = session.resolve(["configure"])
    assert later.stubbed == ["concept-virtualenv"] and "python -m venv" in later.text


def test_session_hands_its_memory_to_the_resolver():
    install, deploy = {"ids": ["install"]}, {"ids": ["deploy-prod"]}
    for calls in ([("resolve", install), ("search", {**ASK, "k": 1}), ("resolve", deploy)],
                  [("search", {**ASK, "k": 1, "passages": 1}), ("resolve", deploy)],
                  [("read", ASK), ("resolve", deploy)]):
        session, known = Session(DOC, role="worker"), set()
        for name, arguments in calls:
            expected = resolver_call(name, DOC, "worker", **arguments, known=known)
            assert getattr(session, name)(**arguments) == expected
            assert session.delivered == known


def test_session_read_whole_marks_every_visible_node():
    for role in (None, "worker"):
        session = Session(DOC, role=role)
        assert session.read().whole
        assert session.delivered == {node.id for node in DOC.view(role)}
        assert session.resolve(["install"]).stubbed == ["concept-virtualenv"]


def test_session_does_not_count_missing_ids_as_sent():
    session = Session(DOC)
    found = session.resolve(["install", "no-such-node", "api-keys"])
    assert found.missing == ["no-such-node", "api-keys"]
    assert session.delivered == {"concept-virtualenv", "install"}


def test_session_delivered_is_a_copy():
    session = Session(DOC)
    before = session.delivered
    session.resolve(["install"])
    assert isinstance(before, frozenset) and before == frozenset()
    assert session.delivered == {"concept-virtualenv", "install"}


def test_session_reset():
    session = Session(DOC)
    first = session.resolve(["configure"])
    session.reset()
    assert session.delivered == frozenset()
    assert session.resolve(["configure"]) == first


def test_session_index_sends_nothing():
    session = Session(DOC)
    session.index(**ASK)
    assert session.delivered == frozenset()
    session.resolve(["install"])
    session.index()
    assert session.delivered == {"concept-virtualenv", "install"}


def test_session_properties_are_read_only():
    session = Session(DOC, role="worker")
    assert session.doc is DOC and session.role == "worker" and Session(DOC).role is None
    for name in ("doc", "role", "delivered"):
        with pytest.raises(AttributeError):
            setattr(session, name, None)
