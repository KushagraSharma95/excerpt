"""What a session of protocol cc-2 cost, its helpers' model calls included.

The main loop's calls are known one by one, with exact counts, and are priced
as everywhere (`forecast.session_units`). A helper that the agent starts in
the background is not: its calls come without stream events, and the output
count in their lines is a placeholder. The totals per model in the last
result line hold its real counts. So the rest is priced from those totals:

    remainder of a model = its totals minus the main loop's calls on it,

kind by kind (input, 5-minute write, 1-hour write, read, output). The
session's own model is matched by the start of its id; the main loop runs on
no other. A kind whose remainder would be negative counts as 0 and the session
is `short`. A remainder is priced at its model's list prices and turned into
units of the session's own model, a unit being the price of one uncached
input token.

One thing the totals cannot show: a price that depends on the length of a
single prompt (Haiku's tier over 100,000 tokens). A remainder is priced at the
base prices; `over_tier` says whether a helper's prompt was over that length.

Everything is exact (`Fraction`) until a caller turns it into a float.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..live import meter
from . import forecast, stream
from .spec import PriceError, profile

KINDS = ("input", "write_5m", "write_1h", "read", "output")  # the five counts of a call, in this order
_KEYS = ("inputTokens", "cacheReadInputTokens", "outputTokens", "cacheCreationInputTokens") + stream.MODEL_SPLIT_FIELDS
Counts = List[int]
Totals = Sequence[Sequence[Any]]  # per model: its name, its five counts, the agent's own cost in USD


@dataclass(frozen=True)
class Cost:
    """The cost of one session in units of its own model."""

    main: Fraction  # the main loop's calls
    rest: Fraction  # everything else that could be priced
    extra: bool  # there is a remainder above zero
    short: bool  # the totals hold less than the main loop's calls
    unpriced: bool  # a model with a remainder has no list price

    @property
    def units(self) -> Fraction:
        return self.main + self.rest


def totals(model_usage: Dict[str, Dict[str, Any]], ttl: str) -> List[List[Any]]:
    """The totals of a result line, one row per model by name: the name, the counts KINDS, the agent's own cost.

    Writes that the line does not split by lifetime count with the lifetime
    `ttl` of the configuration (`1h`, else five minutes, as `live.meter`
    takes a write without a split). A count that cannot be read is 0.
    """
    out = []
    for name, given in sorted(model_usage.items()):
        inp, read, output, write, w5, w1 = (v if stream._is_count(v) else 0 for v in map(given.get, _KEYS))
        unsplit = max(0, write - w5 - w1)
        w5, w1 = (w5, w1 + unsplit) if ttl == "1h" else (w5 + unsplit, w1)
        out.append([name, inp, w5, w1, read, output, given.get("costUSD")])
    return out


def base_units(counts: Sequence[int], model: str) -> Fraction:
    """The price of token counts in units of their own model, at its base prices. PriceError without a profile."""
    p = profile(model).exact()
    inp, w5, w1, read, output = counts
    return Fraction(inp + p.w * w5 + meter.HOUR_WRITE * w1 + p.r * read + p.o * output)


def _unit_price(model: str) -> Fraction:
    """USD per million units of a model."""
    return Fraction(str(profile(model).usd_per_mtok))


def remainders(calls: Sequence[Sequence[int]], rows: Totals, model: str) -> Tuple[Dict[str, Counts], bool]:
    """(the remainder of every model, whether one would have been negative); the session's own model stands under
    `model` whatever its id in the totals is."""
    left: Dict[str, Counts] = {model: [-sum(c[i] for c in calls) for i in range(len(KINDS))]}
    for name, *counts in rows:
        mine = left.setdefault(model if name.startswith(model) else name, [0] * len(KINDS))
        for i in range(len(KINDS)):
            mine[i] += counts[i]
    short = any(n < 0 for counts in left.values() for n in counts)
    return {name: [max(0, n) for n in counts] for name, counts in left.items()}, short


def cost(calls: Sequence[Sequence[int]], rows: Optional[Totals], model: str) -> Cost:
    """The cost of a session from its main-loop calls and its totals; without totals the calls alone."""
    main = forecast.session_units([list(c) for c in calls], model)
    left, short = remainders(calls, rows, model) if rows is not None else ({}, False)
    rest, unpriced = Fraction(0), False
    for name, counts in left.items():
        if not any(counts):
            continue
        try:
            rest += base_units(counts, name) * _unit_price(name) / _unit_price(model)
        except PriceError:
            unpriced = True
    return Cost(main, rest, any(any(counts) for counts in left.values()), short, unpriced)


def totals_usd(rows: Totals) -> Optional[Fraction]:
    """The totals of all models at list prices in USD; None when a model that was used has none."""
    out = Fraction(0)
    for name, *counts in rows:
        if any(counts[:len(KINDS)]):
            try:
                out += base_units(counts[:len(KINDS)], name) * _unit_price(name) / 10 ** 6
            except PriceError:
                return None
    return out


def over_tier(prompt: Optional[int], model: str) -> bool:
    """Whether a prompt of this length pays more than the base prices of the model."""
    return prompt is not None and profile(model).factor(prompt) != 1
