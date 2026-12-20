"""The one place where text becomes a token count.

Every token count in excerptbench goes through `count`, so a real tokenizer can
replace the heuristic here without touching anything else.

The estimate is additive over lines: it counts runs of ASCII letters and
digits and single other non-space characters, and none of these spans a
newline, so the count of a text is the sum of the counts of its lines, and
whitespace around a line counts nothing. `readers` relies on this to count
the file text a delivery covers line by line; the tests check it. A real
tokenizer would not be additive, and the covered counts would then need
another definition.
"""
from __future__ import annotations

from excerpt.text import estimate_tokens


def count(text: str) -> int:
    """Estimated tokens in `text`: a heuristic, not a real tokenizer."""
    return estimate_tokens(text)
