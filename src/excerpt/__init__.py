"""Excerpt: selective reading of Markdown and .exc documents for LLM agents.

An independent implementation of the .exc format and its two-call protocol
(see the reference in README.md).

The stable API is `load`, `loads`, `search`, `index`, `resolve`, `read` (still
provisional), `Session`, `Delivery`, `Document` and `Node`. The format tools
are `parse`, `serialize`, `transpile`, `render`, `validate` and `fidelity`.
Submodules are internal: anything imported from one may change in any release.
docs/api.md describes every name and the stability policy.
"""
from .api import Session, index, load, loads, read, resolve, search
from .model import Document, Node
from .parser import parse, serialize
from .resolver import Delivery
from .transpile import fidelity, render, transpile
from .validate import validate

__version__ = "0.2.0"

__all__ = [
    "load", "loads", "search", "index", "resolve", "read", "Session", "Delivery",
    "Document", "Node", "parse", "serialize", "transpile", "render", "validate",
    "fidelity", "__version__",
]
