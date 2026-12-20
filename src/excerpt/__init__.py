"""Excerpt: selective reading of Markdown and .exc documents for LLM agents.

An independent implementation of the .exc format and its two-call protocol
(see the reference in README.md).
"""
from .model import Block, Document, Edge, Node
from .parser import parse, serialize
from .resolver import (
    Delivery, load, load_text, predicted_share, rank, read, resolve,
    resolve_context, search, search_index, whole,
)
from .transpile import fidelity, render, transpile
from .validate import validate

__version__ = "0.1.0"

__all__ = [
    "Block", "Document", "Edge", "Node", "Delivery", "parse", "serialize",
    "load", "load_text", "predicted_share", "rank", "read", "resolve",
    "resolve_context", "search", "search_index", "whole", "fidelity",
    "render", "transpile", "validate", "__version__",
]
