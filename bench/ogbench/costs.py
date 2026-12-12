"""Prompt-caching cost model: price profiles, an exact per-call ledger, closed forms.

Unit: one fresh (uncached) input token. A session is a sequence of model
calls. On a warm call the prompt is everything sent on the previous call,
read from the cache at `r` per token, plus what was appended since (the
previous call's output and any new tool results or user text), written to
the cache at `w` per token. The call's own output costs `o` per token. A
cold call (cache miss) writes its whole prompt at `w`.

The ledger works with int, float or Fraction token counts and prices, so the
tests can check the closed forms against it exactly.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Dict, List, Sequence, Tuple, Union

Number = Union[int, float, Fraction]


@dataclass(frozen=True)
class Profile:
    """Prices as multiples of one fresh input token, plus that token's USD price."""

    name: str
    usd_per_mtok: float  # USD per million fresh input tokens
    w: Number  # cache write
    r: Number  # cache read
    o: Number  # output

    def exact(self) -> "Profile":
        """The same profile with Fraction ratios, for exact checks."""
        return Profile(self.name, self.usd_per_mtok, Fraction(str(self.w)),
                       Fraction(str(self.r)), Fraction(str(self.o)))

    def usd(self, units: Number) -> float:
        """USD for a cost given in fresh-input-token units."""
        return float(units) * self.usd_per_mtok / 1e6


# List prices recorded 2026-11-03 for five-minute cache entries. Re-check them
# against the vendor's current price list before any spend. The haiku-5.5 read
# ratio is the vendor's general 0.1, assumed rather than listed. `uncached`
# bills every prompt token as fresh, for contrast only; its USD price is a
# placeholder (sonnet-5.5's) and nothing reports it in USD.
PROFILES: Dict[str, Profile] = {p.name: p for p in (
    Profile("haiku-5.5", 0.10, 1.25, 0.10, 5),
    Profile("sonnet-5.5", 2.00, 1.25, 0.05, 5),
    Profile("opus-5.5", 4.00, 1.25, 0.05, 5),
    Profile("fable-5.2", 8.00, 1.25, 0.025, 5),
    Profile("uncached", 2.00, 1, 1, 5),
)}
CACHED = ("haiku-5.5", "sonnet-5.5", "opus-5.5", "fable-5.2")
MODES = ("repeat", "remainder")


# ---------------------------------------------------------------- ledger

@dataclass(frozen=True)
class Call:
    """One model call. The ledger adds the previous call's output to `append`."""

    append: Number  # new tool results or user text sent with this call
    out: Number  # tokens this call outputs
    cold: bool = False  # cache missed: the whole prompt is written again


@dataclass(frozen=True)
class Line:
    """The bill of one call, in the usage categories a provider reports."""

    prompt: Number
    cache_read: Number
    cache_write: Number
    output: Number
    cost: Number


@dataclass(frozen=True)
class Bill:
    lines: Tuple[Line, ...]

    @property
    def total(self) -> Number:
        return sum((x.cost for x in self.lines), 0)

    @property
    def cache_read(self) -> Number:
        return sum((x.cache_read for x in self.lines), 0)

    @property
    def cache_write(self) -> Number:
        return sum((x.cache_write for x in self.lines), 0)

    @property
    def output(self) -> Number:
        return sum((x.output for x in self.lines), 0)


def bill(calls: Sequence[Call], p: Profile, cached: Number = 0) -> Bill:
    """Price a session call by call.

    `cached` tokens are in the prompt, and in the cache, before the first
    call. A warm call reads the previous call's prompt from the cache and
    writes the rest; a cold call writes everything.
    """
    prompt, out = cached, 0
    lines: List[Line] = []
    for c in calls:
        new = out + c.append
        read, write = (0, prompt + new) if c.cold else (prompt, new)
        prompt, out = prompt + new, c.out
        lines.append(Line(prompt, read, write, out, p.r * read + p.w * write + p.o * out))
    return Bill(tuple(lines))


# ---------------------------------------------------------------- one read

@dataclass(frozen=True)
class Regime:
    """The session around one read.

    c0 tokens are cached when the read starts (C in the reports); t later
    calls follow the answer (T); a is the size of one tool call. u, ans, d
    and e (user message, answer, tokens appended and output per later call)
    are the same for every policy and cancel in differences.
    """

    c0: Number
    t: int
    a: Number = 150
    u: Number = 50
    ans: Number = 200
    d: Number = 100
    e: Number = 100


def read_calls(reads: Sequence[Number], g: Regime) -> List[Call]:
    """A read as calls: one tool call per entry of `reads`, then `g.t` later calls.

    Call 1 appends the user message and outputs a tool call. Each next call
    ingests the previous tool call and one result, and outputs either another
    tool call or, after the last result, the answer.
    """
    calls = [Call(g.u, g.a)]
    for i, x in enumerate(reads):
        calls.append(Call(x, g.ans if i == len(reads) - 1 else g.a))
    return calls + [Call(g.d, g.e)] * g.t


def read_cost(reads: Sequence[Number], g: Regime, p: Profile) -> Number:
    """Ledger cost of a read minus that of the same session reading an empty file.

    The subtracted session holds every term the policies share, so what is
    left is the part of the bill that depends on how the file was read.
    """
    return bill(read_calls(reads, g), p, g.c0).total - bill(read_calls([0], g), p, g.c0).total


def single_reads(policy: str, f: Number, pp: Number = 0, miss: bool = False,
                 mode: str = "remainder") -> List[Number]:
    """Tool results of the single read decision.

    `whole` reads the file of f tokens. `partial` reads pp tokens and, on a
    miss, makes one more call that reads pp again (mode `repeat`) or the rest
    of the file, f - pp (mode `remainder`).
    """
    if policy == "whole":
        return [f]
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}")
    if not miss:
        return [pp]
    return [pp, pp if mode == "repeat" else f - pp]


# ---------------------------------------------------------------- closed forms

def hold(t: Number, p: Profile) -> Number:
    """h(T) = w + r*T: the price of one token written now and read on T later calls."""
    return p.w + p.r * t


def extra_call(c: Number, a: Number, t: Number, p: Profile) -> Number:
    """R = r*C + o*a + a*h(T): the price of one extra tool call.

    C is the prompt of the call that outputs the extra tool call. The next
    call reads that prompt from the cache once more, the a output tokens are
    billed, and they are then held for the rest of the session.
    """
    return p.r * c + p.o * a + a * hold(t, p)


def extra_call_simple(c: Number, a: Number, p: Profile) -> Number:
    """R without holding the tool call itself: r*C + o*a. It understates R by a*h(T)."""
    return p.r * c + p.o * a


def extra_prompt(g: Regime, pp: Number) -> Number:
    """C for the extra call of a single partial read: c0 + u + a + pp."""
    return g.c0 + g.u + g.a + pp


def whole_closed(f: Number, g: Regime, p: Profile) -> Number:
    """Cost of a whole read, net of shared terms: F*h(T)."""
    return f * hold(g.t, p)


def partial_closed(pp: Number, q: Number, p2: Number, g: Regime, p: Profile) -> Number:
    """Cost of a partial read, net of shared terms: P*h(T) + q*(R + P2*h(T)).

    q is the expected number of extra calls (0 or 1 for a known outcome).
    """
    h = hold(g.t, p)
    return pp * h + q * (extra_call(extra_prompt(g, pp), g.a, g.t, p) + p2 * h)


def reads_closed(reads: Sequence[Number], g: Regime, p: Profile) -> Number:
    """Closed form of `read_cost` for any sequence of tool results.

    Every delivered token is held for the rest of the session, and every
    tool call after the first is an extra call whose C is the prompt of the
    call that outputs it.
    """
    h = hold(g.t, p)
    total = sum(reads, 0) * h
    c = g.c0 + g.u
    for x in reads[:-1]:
        c += g.a + x
        total += extra_call(c, g.a, g.t, p)
    return total


def expected_closed(reads: Sequence[Number], rest: Number, q: Number,
                    g: Regime, p: Profile) -> Number:
    """Expected cost of `reads` when a miss, with probability q, adds one call reading `rest`."""
    return (1 - q) * reads_closed(reads, g, p) + q * reads_closed(list(reads) + [rest], g, p)


def break_even(pp: Number, q: Number, g: Regime, p: Profile, mode: str,
               simple: bool = False) -> Number:
    """File size F* above which a partial read of pp tokens is expected to be cheaper.

    repeat:    F* = (1 + q)*P + q*R/h(T)
    remainder: F* = P + q*R/((1 - q)*h(T)) for q < 1, infinite otherwise.
    With `simple`, R is the simplified r*C + o*a.
    """
    h = hold(g.t, p)
    c = extra_prompt(g, pp)
    big_r = extra_call_simple(c, g.a, p) if simple else extra_call(c, g.a, g.t, p)
    if mode == "repeat":
        return (1 + q) * pp + q * big_r / h
    if mode != "remainder":
        raise ValueError(f"unknown mode {mode!r}")
    if q >= 1:
        return math.inf
    return pp + q * big_r / ((1 - q) * h)
