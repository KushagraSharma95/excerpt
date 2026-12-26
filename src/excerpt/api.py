"""The public API: load a document, then search, index, resolve or read it.

Thin wrappers that check their arguments and call `resolver`, where the logic
is. The checks and calls are in `Session`; each module function is one call on
a new session, so the functions keep no state.
"""
from __future__ import annotations

import codecs
import os
import reprlib
from collections.abc import Sequence
from numbers import Real
from pathlib import Path
from typing import FrozenSet, Optional, Set, Tuple, Type, Union

from . import resolver
from .model import Document
from .resolver import DEFAULT_DEPTH, DEFAULT_HINTS, DEFAULT_K, DEFAULT_THETA, Delivery
from .text import drop_mark


# ---------------------------------------------------------------- checks

def _check(ok: bool, error: Type[Exception], name: str, rule: str, value: object) -> None:
    if not ok:
        raise error(f"{name} must {rule}, got {reprlib.repr(value)}")  # long values are cut


def _integer(name: str, value: int, least: int) -> int:
    _check(isinstance(value, int) and not isinstance(value, bool), TypeError,
           name, "be an int", value)
    _check(value >= least, ValueError, name, f"be at least {least}", value)
    return value


def _choice(name: str, value: Optional[str], allowed: Tuple[Optional[str], ...]) -> None:
    _check(value in allowed, ValueError, name, f"be one of {allowed}", value)


def _optional_query(query: Optional[str]) -> Optional[str]:
    """The query, or None if there is none or it is blank."""
    _check(query is None or isinstance(query, str), TypeError, "query", "be a str or None", query)
    return query if query and query.strip() else None


# ---------------------------------------------------------------- functions

def load(path: Union[str, os.PathLike[str]], *, encoding: str = "utf-8") -> Document:
    """Read a Markdown or .exc file into a document.

    Plain Markdown is cut into nodes at its level-1 and level-2 headings, and
    a section over about 600 tokens again at its subheadings. Text with .exc
    tags keeps the nodes it declares. The content decides, not the file name.

    Args:
        path: The file, as a str or an `os.PathLike`.
        encoding: The text encoding of the file. In UTF-8 a leading byte order
            mark is skipped, since it would hide the first heading.

    Returns:
        The `Document` to pass to the other functions.

    Raises:
        TypeError: `path` is not a str or an `os.PathLike`, or `encoding` not
            a str.
        OSError: The file cannot be read.
        LookupError: No text encoding has the name `encoding`.
        UnicodeError: The file is not text in that encoding.

    Example:
        >>> doc = excerpt.load("examples/handbook.md")
    """
    _check(isinstance(path, (str, os.PathLike)), TypeError,
           "path", "be a str or os.PathLike", path)
    _check(isinstance(encoding, str), TypeError, "encoding", "be a str", encoding)
    with Path(path).open(encoding=encoding) as f:
        text = f.read()
        used = f.encoding  # not `encoding`, which can be "locale", the name of no codec
    return loads(drop_mark(text) if codecs.lookup(used).name == "utf-8" else text)


def loads(text: str) -> Document:
    """Read Markdown or .exc text into a document, as `load` does for a file.

    Two things that reading a file does are not done to `text`: a leading byte
    order mark is not skipped, and a carriage return alone does not end a line.

    Args:
        text: The text of the document.

    Returns:
        The `Document` to pass to the other functions.

    Raises:
        TypeError: `text` is not a str.
    """
    _check(isinstance(text, str), TypeError, "text", "be a str", text)
    return resolver.load_text(text)


def search(doc: Document, query: str, *, k: int = DEFAULT_K, depth: int = DEFAULT_DEPTH,
           passages: int = 0, role: Optional[str] = None) -> Delivery:
    """Deliver the nodes that best match a query and the nodes they require.

    Nodes are ranked by the words they share with the query (BM25), without a
    model call; a word is a run of ASCII letters and digits, without a final
    plural s. Each node comes after the nodes it requires, except inside a
    cycle of `requires`.

    Args:
        doc: The document, from `load` or `loads`.
        query: The question or task, in plain words.
        k: The most nodes to select, at least 1.
        depth: How many `requires` steps to follow from a selected node. Nodes
            beyond are left out, and the `Delivery` does not list them.
        passages: If above 0, cut a selected node to this many passages, those
            that best match (best effort). Prose is cut at blank lines; a block
            typed as list, steps, table or code is one passage. Warnings,
            policies and passages that begin with a `#` heading are always
            kept. A node with nothing that matches is returned whole.
        role: The reader's role; None sees only the nodes open to all. This is
            a filter, not a security boundary: any code in the same process
            can read the whole document.

    Returns:
        A `Delivery`. Its `text` is laid out for a model to read and is not a
        stable format. If no node matches, `text` and `delivered` are empty
        and `reason` is "no match".

    Raises:
        TypeError: An argument has the wrong type.
        ValueError: `query` is blank, `role` is empty or a number is too low.

    Example:
        >>> doc = excerpt.load("examples/handbook.md")
        >>> excerpt.search(doc, "when is the staging database reset", k=1).delivered
        ['deploying']
    """
    return Session(doc, role=role).search(query, k=k, depth=depth, passages=passages)


def index(doc: Document, query: Optional[str] = None, *, form: Optional[str] = None,
          hints: int = DEFAULT_HINTS, role: Optional[str] = None) -> str:
    """List the nodes of a document, one row each, to choose ids from.

    Args:
        doc: The document, from `load` or `loads`.
        query: The question or task. It marks rows and never removes any; a
            blank query counts as none.
        form: "plain" (`id|type|keywords`), "compact" (`id|keywords`, without
            the keywords that only repeat words of the id) or "hinted"
            (compact, with `|*` after the rows that best match the query).
            None is "hinted" with a query and "compact" without.
        hints: The most rows to mark.
        role: The reader's role, as in `search`.

    Returns:
        The rows, one per line. Empty if the role sees no node.

    Raises:
        TypeError: An argument has the wrong type.
        ValueError: `form` is unknown, `role` is empty or `hints` is negative.

    Example:
        >>> doc = excerpt.load("examples/runbook.exc")
        >>> excerpt.index(doc).splitlines()[0]
        'concept-virtualenv|isolation,site-packages'
    """
    return Session(doc, role=role).index(query, form=form, hints=hints)


def resolve(doc: Document, ids: Sequence[str], *, depth: int = DEFAULT_DEPTH,
            query: Optional[str] = None, level: str = "full",
            role: Optional[str] = None) -> Delivery:
    """Deliver nodes by id and the nodes they require.

    Each node comes after the nodes it requires, except inside a cycle of
    `requires`.

    Args:
        doc: The document, from `load` or `loads`.
        ids: The ids of the nodes, in a list or another sequence.
        depth: How many `requires` steps to follow from a requested node. Nodes
            beyond are left out, and the `Delivery` does not list them.
        query: The question or task. It turns on the edges that depend on
            words of the query, and selects nothing; blank counts as none.
        level: "full", or "dense" for only the keywords or summary, the
            warnings and the policies of the requested nodes. The nodes they
            require are always delivered in full.
        role: The reader's role; None sees only the nodes open to all. This is
            a filter, not a security boundary: any code in the same process
            can read the whole document.

    Returns:
        A `Delivery`. Its `text` is laid out for a model to read and is not a
        stable format. An id that does not exist, or that the role does not
        see, is no error; it is listed in `missing`.

    Raises:
        TypeError: An argument has the wrong type, such as a single str for
            `ids`.
        ValueError: `ids` or `role` is empty, `level` is unknown or `depth` is
            negative.

    Example:
        >>> doc = excerpt.load("examples/runbook.exc")
        >>> excerpt.resolve(doc, ["install"]).delivered
        ['concept-virtualenv', 'install']
    """
    return Session(doc, role=role).resolve(ids, depth=depth, query=query, level=level)


def read(doc: Document, query: Optional[str] = None, *, k: int = DEFAULT_K,
         theta: float = DEFAULT_THETA, passages: int = 0,
         role: Optional[str] = None) -> Delivery:
    """Deliver the whole document, or a selection where that is much smaller.

    Provisional: the switch between whole and partial reading may change or be
    removed in a minor release.

    Everything the role sees is delivered if there is no query, if a selective
    reading is predicted to take at least the share `theta` of it, or if no
    node matches. Otherwise nodes are selected as by `search`.

    Args:
        doc: The document, from `load` or `loads`.
        query: The question or task; blank counts as none.
        k: The most nodes to select, at least 1.
        theta: From this predicted share up, between 0 and 1, read whole.
        passages: As in `search`, for a selective reading.
        role: The reader's role, as in `search`.

    Returns:
        A `Delivery`. `whole` tells which reading it is, and `reason` why.

    Raises:
        TypeError: An argument has the wrong type.
        ValueError: `role` is empty or a number is out of range.

    Example:
        >>> doc = excerpt.load("examples/handbook.md")
        >>> excerpt.read(doc, "when is the staging database reset", k=1).whole
        False
    """
    return Session(doc, role=role).read(query, k=k, theta=theta, passages=passages)


# ---------------------------------------------------------------- session

class Session:
    """One reader of one document, with a memory of the nodes already sent.

    The methods are the functions of the same names, without `doc` and `role`.
    A node that was sent before and is now only required by another one is
    replaced by a one-line stub and listed in `Delivery.stubbed`. A node that
    a query selects or that is requested by id is always sent. A node sent in
    part, at the "dense" level or cut by `passages`, does not count as sent: a
    later call that only requires it sends it whole.

    `Delivery.text` is laid out for a model to read and is not a stable format.

    Args:
        doc: The document, from `load` or `loads`.
        role: The reader's role, fixed for the session; None sees only the
            nodes open to all. This is a filter, not a security boundary: any
            code in the same process can read the whole document.

    Raises:
        TypeError: `doc` is not a `Document`, or `role` not a str or None.
        ValueError: `role` is empty.

    Example:
        >>> session = excerpt.Session(excerpt.load("examples/runbook.exc"))
        >>> session.resolve(["install"]).delivered
        ['concept-virtualenv', 'install']
        >>> later = session.resolve(["configure"])
        >>> later.delivered, later.stubbed
        (['configure'], ['concept-virtualenv', 'install'])
    """

    def __init__(self, doc: Document, *, role: Optional[str] = None) -> None:
        _check(isinstance(doc, Document), TypeError, "doc", "be a Document", doc)
        _check(role is None or isinstance(role, str), TypeError, "role", "be a str or None", role)
        _check(role != "", ValueError, "role", "not be empty", role)
        self._doc = doc
        self._role = role
        self._sent: Set[str] = set()

    @property
    def doc(self) -> Document:
        """The document of the session."""
        return self._doc

    @property
    def role(self) -> Optional[str]:
        """The reader's role."""
        return self._role

    @property
    def delivered(self) -> FrozenSet[str]:
        """The ids sent whole so far, as a copy that later calls do not change."""
        return frozenset(self._sent)

    def reset(self) -> None:
        """Forget what was sent, so that dependencies are sent again."""
        self._sent.clear()

    def search(self, query: str, *, k: int = DEFAULT_K, depth: int = DEFAULT_DEPTH,
               passages: int = 0) -> Delivery:
        """As `excerpt.search`: same arguments, result and errors."""
        _check(isinstance(query, str), TypeError, "query", "be a str", query)
        _check(bool(query.strip()), ValueError, "query", "not be blank", query)
        found = resolver.search(
            self._doc, query, self._role, _integer("k", k, 1), _integer("depth", depth, 0),
            _integer("passages", passages, 0), self._sent)
        if found.reason == "no match":  # the resolver's text for this names an MCP tool
            return Delivery("", reason="no match")
        return found

    def index(self, query: Optional[str] = None, *, form: Optional[str] = None,
              hints: int = DEFAULT_HINTS) -> str:
        """As `excerpt.index`: same arguments, result and errors. Sends no node."""
        _check(form is None or isinstance(form, str), TypeError, "form", "be a str or None", form)
        _choice("form", form, (None, "plain", "compact", "hinted"))
        return resolver.search_index(
            self._doc, _optional_query(query), self._role, form, _integer("hints", hints, 0))

    def resolve(self, ids: Sequence[str], *, depth: int = DEFAULT_DEPTH,
                query: Optional[str] = None, level: str = "full") -> Delivery:
        """As `excerpt.resolve`: same arguments, result and errors."""
        _check(isinstance(ids, Sequence) and not isinstance(ids, (str, bytes, bytearray)),
               TypeError, "ids", "be a list or another sequence of str", ids)
        for i in ids:
            _check(isinstance(i, str), TypeError, "ids", "hold only str", i)
        _check(len(ids) > 0, ValueError, "ids", "not be empty", ids)
        _check(isinstance(level, str), TypeError, "level", "be a str", level)
        _choice("level", level, ("full", "dense"))
        return resolver.resolve_context(
            self._doc, ids, self._role, _integer("depth", depth, 0), _optional_query(query),
            level, known=self._sent)

    def read(self, query: Optional[str] = None, *, k: int = DEFAULT_K,
             theta: float = DEFAULT_THETA, passages: int = 0) -> Delivery:
        """As `excerpt.read`: same arguments, result and errors. Provisional, like it."""
        _check(isinstance(theta, Real) and not isinstance(theta, bool), TypeError,
               "theta", "be a real number", theta)
        _check(0 <= theta <= 1, ValueError, "theta", "be from 0 to 1", theta)
        return resolver.read(
            self._doc, _optional_query(query), self._role, _integer("k", k, 1), theta,
            _integer("passages", passages, 0), self._sent)
