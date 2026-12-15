"""A strict JSON reader for the files a person hands to the study's commands.

`loads` reads JSON like `json.loads` and raises ValueError, with a short
message, for what the study's numbers cannot be: `NaN`, `Infinity` and
`-Infinity`; a number that reads as a non-finite float (such as `1e999`);
an integer of more than 15 digits (the sign aside); a key that occurs twice
in one object; and nesting so deep that the parser gives up. Decimals go
through `parse_float` (`float`, or `fractions.Fraction` for exact values)
once they are known to be finite.
"""
from __future__ import annotations

import json
import math
from typing import Any, Callable, List, Tuple

MAX_DIGITS = 15  # the longest integer read, sign aside


def _constant(text: str) -> Any:
    raise ValueError(f"{text} is not a number")


def _integer(text: str) -> int:
    if len(text.lstrip("-")) > MAX_DIGITS:
        raise ValueError(f"an integer of {len(text.lstrip('-'))} digits (at most {MAX_DIGITS} are read)")
    return int(text)


def _object(pairs: List[Tuple[str, Any]]) -> dict:
    out: dict = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"the key {key!r} occurs twice in one object")
        out[key] = value
    return out


def loads(text: str, parse_float: Callable[[str], Any] = float) -> Any:
    """The value of a JSON text; ValueError for the inputs the module names."""
    def decimal(literal: str) -> Any:
        if not math.isfinite(float(literal)):
            raise ValueError(f"{literal} is not a finite number")
        return parse_float(literal)

    try:
        return json.loads(text, parse_float=decimal, parse_int=_integer, parse_constant=_constant,
                          object_pairs_hook=_object)
    except RecursionError:
        raise ValueError("nested too deeply") from None
