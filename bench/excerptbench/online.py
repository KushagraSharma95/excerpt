"""Repeated lookups of one file, priced on the ledger.

K lookups hit the same file in one session. Lookup 1 starts with a user
message and a tool call in every strategy. Later lookups come s calls apart,
and T_end calls follow the last one. A file read whole at lookup 1 answers
later lookups from context. A file read partially needs, at each later
lookup, one extra call that reads P new tokens. Text already delivered is
never sent again, so once the whole file is in context later lookups are
free.

Strategies:
  whole     reads the whole file at lookup 1.
  partial   reads min(P, what is left) at every lookup ("partial throughout").
  deferred  reads P tokens at lookups 1 to j - 1 and the unread remainder at
            lookup j, for a given j from 2 to K.
  online    reads P tokens until the extra-call cost it has already spent on
            the file reaches the cost of holding the unread remainder for the
            calls left in the session, then reads the remainder once.

The online rule is given the true number of calls left in the session,
which no agent knows; it is not told how many lookups will follow. So it is
not a rule that works without knowledge of the future: it shows what one
such piece of knowledge buys, not what an agent could do. It prices its
choice with the closed forms at the profile's base prices, which for a
session entirely above a price tier threshold gives the same choice as the
tier's prices. It always ends up following partial or one deferred strategy.
The hindsight optimum is the cheapest of whole, partial and every deferred
strategy. Costs are net of everything the strategies share: the ledger
total minus that of the same session with an empty file.
"""
from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .costs import Call, Number, Profile, Regime, bill, extra_call, hold

POLICIES = ("whole", "partial", "deferred", "online")


@dataclass(frozen=True)
class Lookups:
    """K lookups, s calls apart, T_end calls after the last; f file tokens, p per partial read."""

    k: int
    s: int
    t_end: int
    f: Number
    p: Number

    @property
    def calls_after_first(self) -> int:
        """Calls after the first read in a session without extra calls: (K-1)*s + T_end."""
        return (self.k - 1) * self.s + self.t_end


def strategies(k: int) -> List[Tuple[str, Optional[int]]]:
    """The strategies the hindsight optimum chooses from, as (policy, j)."""
    return [("whole", None), ("partial", None)] + [("deferred", j) for j in range(2, k + 1)]


def session(policy: str, lk: Lookups, g: Regime, prof: Profile,
            j: Optional[int] = None) -> Tuple[List[Call], List[Number]]:
    """The calls of one session under `policy`, and the tokens read at each read.

    `j` is the lookup at which `deferred` reads the remainder. The online
    rule prices holding over the calls left in the session after the
    current lookup, a number it is given here and an agent would not know.
    `g.c0`, `g.a`, `g.u`, `g.d` and `g.e` shape the session; `g.t` is unused.
    """
    if policy not in POLICIES:
        raise ValueError(f"unknown policy {policy!r}")
    if (policy == "deferred") != (j is not None and 2 <= j <= lk.k):
        raise ValueError("deferred needs j from 2 to K, and only deferred takes j")
    n = lk.calls_after_first
    lookups = {(m - 1) * lk.s: m for m in range(2, lk.k + 1)}  # call index: lookup number
    first = lk.f if policy == "whole" else min(lk.p, lk.f)
    calls = [Call(g.u, g.a), Call(first, g.e)]
    prompt, out = g.c0 + g.u + g.a + first, g.e  # prompt and output of call 2
    delivered, spent, reads = first, 0, [first]
    for i in range(1, n + 1):
        need = i in lookups and delivered < lk.f
        calls.append(Call(g.d, g.a if need else g.e))
        prompt, out = prompt + out + g.d, calls[-1].out
        if not need:
            continue
        rest, left = lk.f - delivered, n - i
        x = min(lk.p, rest)
        if lookups[i] == j or (policy == "online" and spent >= rest * hold(left, prof)):
            x = rest
        if x < rest:  # a partial read: the rule counts what its extra call costs
            spent += extra_call(prompt, g.a, left, prof)
        calls.append(Call(x, g.e))
        prompt, out = prompt + out + x, g.e
        delivered += x
        reads.append(x)
    return calls, reads


def net_cost(policy: str, lk: Lookups, g: Regime, prof: Profile,
             j: Optional[int] = None) -> Number:
    """Ledger cost of a session minus that of the same session with an empty file."""
    empty = Lookups(lk.k, lk.s, lk.t_end, 0, 0)
    calls, _ = session(policy, lk, g, prof, j)
    base, _ = session("whole", empty, g, prof)
    return bill(calls, prof, g.c0).total - bill(base, prof, g.c0).total


def optimum(lk: Lookups, g: Regime, prof: Profile) -> Number:
    """The hindsight optimum: the cheapest of whole, partial and every deferral."""
    return min(net_cost(pol, lk, g, prof, j) for pol, j in strategies(lk.k))


def ratio(lk: Lookups, g: Regime, prof: Profile) -> float:
    """Online cost over the hindsight optimum, both net of shared costs.

    The online rule knows the number of calls left in the session; see the module notes.
    """
    return float(net_cost("online", lk, g, prof) / optimum(lk, g, prof))


def first_read_bounds(w: Sequence[Number], a: Sequence[Number]
                      ) -> Tuple[Number, Number, Number, List[int]]:
    """Lower bounds on the worst ratio of a rule that chooses its first read without knowing K.

    w[i] is the cost of reading whole at lookup 1 for the i-th K, and a[i]
    the cheapest cost of any strategy that starts partial. With OPT the
    smaller of the two, rw = w/OPT and rp = a/OPT. A rule that starts whole
    pays rw for every K, and one that starts partial at least rp, so a
    deterministic rule's worst ratio is at least min(max rw, max rp). A
    rule that starts whole with probability pi has an expected ratio of at
    least pi*rw + (1 - pi)*rp at each K. The worst of these lines is convex
    and piecewise linear in pi, so its minimum lies at 0, at 1 or where two
    lines cross.

    Returns the deterministic bound, the randomised bound, the smallest pi
    that attains it, and the indexes of the K values whose lines meet there.
    """
    opt = [min(x, y) for x, y in zip(w, a)]
    rw = [x / o for x, o in zip(w, opt)]
    rp = [y / o for y, o in zip(a, opt)]
    deterministic = min(max(rw), max(rp))

    def line(i: int, pi: Number) -> Number:
        return pi * rw[i] + (1 - pi) * rp[i]

    def worst(pi: Number) -> Number:
        return max(line(i, pi) for i in range(len(rw)))

    candidates = [0, 1]
    for i, k in itertools.combinations(range(len(rw)), 2):
        slope = (rw[i] - rp[i]) - (rw[k] - rp[k])
        if slope:
            pi = (rp[k] - rp[i]) / slope
            if 0 < pi < 1:
                candidates.append(pi)
    pi = min(sorted(candidates), key=worst)
    bound = worst(pi)
    binding = [i for i in range(len(rw)) if math.isclose(line(i, pi), bound, rel_tol=1e-9)]
    return deterministic, bound, pi, binding
