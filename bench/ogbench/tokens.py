"""The one place where text becomes a token count.

Every token count in ogbench goes through `count`, so a real tokenizer can
replace the heuristic here without touching anything else.
"""
from __future__ import annotations

from objectgraph.text import estimate_tokens


def count(text: str) -> int:
    """Estimated tokens in `text`: a heuristic, not a real tokenizer."""
    return estimate_tokens(text)
