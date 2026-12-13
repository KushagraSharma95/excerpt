"""Prompt-caching cost model: price profiles, an exact per-call ledger, closed forms.

Unit: one fresh (uncached) input token. A session is a sequence of model
calls. On a warm call the prompt is everything sent on the previous call,
read from the cache at `r` per token, plus what was appended since (the
previous call's output and any new tool results or user text), written to
the cache at `w` per token. The call's own output costs `o` per token. A
cold call (cache miss) writes its whole prompt at `w`.

A profile can have a price tier: a call whose prompt (every input token of
the call, cache reads and writes included) is over the tier's threshold
pays every price times the tier's factor. The ledger prices each call on
its own. Costs stay in units of one fresh input token at the profile's base
price, so USD is always units times `usd_per_mtok` / 1e6.

The closed forms assume one set of prices for the whole session. They hold
exactly when every call of the session is at or below the threshold, and,
times the factor, when every call is above it; `tier_class` tells which. A
session that straddles the threshold needs the ledger (`net_cost`).

The ledger works with int, float or Fraction token counts and prices, so the
tests can check the closed forms against it exactly.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from typing import Dict, List, Optional, Sequence, Tuple, Union

Number = Union[int, float, Fraction]


@dataclass(frozen=True)
class Profile:
    """Prices as multiples of one fresh input token, plus that token's USD price.

    `tier` is (threshold, factor): a call whose prompt is over `threshold`
    tokens pays every price times `factor`. None means one price for every
    prompt length.
    """

    name: str
    usd_per_mtok: float  # USD per million fresh input tokens, at the base prices
    w: Number  # cache write
    r: Number  # cache read
    o: Number  # output
    tier: Optional[Tuple[int, Number]] = None

    def exact(self) -> "Profile":
        """The same profile with Fraction ratios, for exact checks."""
        tier = None if self.tier is None else (self.tier[0], Fraction(str(self.tier[1])))
        return Profile(self.name, self.usd_per_mtok, Fraction(str(self.w)),
                       Fraction(str(self.r)), Fraction(str(self.o)), tier)

    def factor(self, prompt: Number) -> Number:
        """The price factor of a call with this prompt length."""
        return self.tier[1] if self.tier is not None and prompt > self.tier[0] else 1

    def usd(self, units: Number) -> float:
        """USD for a cost given in fresh-input-token units."""
        return float(units) * self.usd_per_mtok / 1e6


# List prices recorded 2026-11-03 for five-minute cache entries, and checked
# against the vendor's price page as read on 2026-12-12, which also lists the
# haiku-5.5 cache read at 0.1 times input and its long-prompt tier: a request
# whose prompt is over 100,000 tokens pays five times every price. Re-check
# the prices before any spend. `uncached` bills every prompt token as fresh,
# for contrast only; its USD price is a placeholder (sonnet-5.5's) and
# nothing reports it in USD.
HAIKU_TIER = (100000, 5)
PROFILES: Dict[str, Profile] = {p.name: p for p in (
    Profile("haiku-5.5", 0.10, 1.25, 0.10, 5, HAIKU_TIER),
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
    """One model call. The ledger adds what the previous call carried to `append`.

    A call carries its output into the next prompt: `carry` tokens when set,
    otherwise `out` (the two differ when the output is billed at another size
    than it takes when sent back, as with thinking).
    """

    append: Number  # new tool results or user text sent with this call
    out: Number  # tokens this call outputs
    cold: bool = False  # cache missed: the whole prompt is written again
    carry: Optional[Number] = None  # tokens this call's output adds to the next prompt; None: out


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
    writes the rest; a cold call writes everything. A call whose prompt is
    over the profile's tier threshold pays the tier's factor on all of it.
    """
    prompt, carried = cached, 0
    lines: List[Line] = []
    for c in calls:
        new = carried + c.append
        read, write = (0, prompt + new) if c.cold else (prompt, new)
        prompt, out = prompt + new, c.out
        cost = (p.r * read + p.w * write + p.o * out) * p.factor(prompt)
        lines.append(Line(prompt, read, write, out, cost))
        carried = out if c.carry is None else c.carry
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
    Each call is priced at its own tier.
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


# ---------------------------------------------------------------- price tiers

BELOW, ABOVE, STRADDLING = "below", "above", "straddling"


def prompt_bounds(reads: Sequence[Number], g: "Regime") -> Tuple[Number, Number]:
    """The smallest and largest prompt over the calls that `read_cost(reads)` bills.

    Prompts only grow within a session, and the session with an empty read
    shares the first call and has no larger prompt, so the bounds are the
    first call's prompt, c0 + u, and the last call's: c0 + u + the reads +
    one tool call per read, then, if T > 0, the answer and T later calls,
    the last of whose outputs is not yet in a prompt.
    """
    if not reads:
        raise ValueError("a read has at least one tool result")
    first = g.c0 + g.u
    last = first + sum(reads, 0) + len(reads) * g.a
    if g.t:
        last += g.ans + g.t * g.d + (g.t - 1) * g.e
    return first, last


def tier_class(reads: Sequence[Number], g: "Regime", p: Profile) -> str:
    """Where the calls that `read_cost(reads)` bills fall against the profile's tier.

    below: every call at or below the threshold (always, without a tier);
    above: every call over it; straddling: some of each.
    """
    if p.tier is None:
        return BELOW
    first, last = prompt_bounds(reads, g)
    return BELOW if last <= p.tier[0] else ABOVE if first > p.tier[0] else STRADDLING


def net_cost(reads: Sequence[Number], g: "Regime", p: Profile) -> Tuple[Number, bool]:
    """`read_cost` of a read, from the closed form when one price set applies.

    Returns the cost and whether it needed the ledger. A session at or below
    the threshold costs the closed form, one above it the closed form times
    the factor, and one that straddles it the exact ledger difference.
    """
    cls = tier_class(reads, g, p)
    if cls == STRADDLING:
        return read_cost(reads, g, p), True
    closed = reads_closed(reads, g, p)
    return (closed * p.tier[1] if cls == ABOVE else closed), False


# ---------------------------------------------------------------- closed forms
#
# Each closed form prices a session at the profile's base prices. It is exact
# when the whole session is at or below the tier threshold, and, times the
# factor, when the whole session is above it (see `tier_class`).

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
    """Closed form of `read_cost` for any sequence of tool results, at base prices.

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

    F* depends only on price ratios, so it holds for a session entirely below
    or entirely above a tier threshold, not for one that straddles it.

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
