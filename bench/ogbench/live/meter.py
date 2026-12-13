"""Pricing of one call from its raw usage, a worst-case bound, and the spend cap.

Prices come only from `costs.PROFILES`. Units are fresh input tokens at the
profile's base price, as in the cost model, and are computed exactly with
Fractions; USD is `profile.usd(units)`.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from fractions import Fraction
from typing import Dict, Optional, Tuple

from ..costs import Number, Profile

HOUR_WRITE = 2  # a 1-hour cache write costs twice a fresh input token; the runner never asks for one


class UsageError(ValueError):
    """A usage block that cannot be priced."""


def _count(usage: dict, key: str, required: bool) -> int:
    value = usage.get(key)
    if value is None and not required:
        return 0
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise UsageError(f"usage.{key} is not a count: {value!r}")
    return value


@dataclass(frozen=True)
class Metered:
    input_tokens: int
    write_5m: int
    write_1h: int
    cache_read: int
    output_tokens: int
    prompt_tokens: int  # input + cache creation + cache read
    tier_factor: Number
    units: Fraction
    usd: float
    flags: Tuple[str, ...]

    @property
    def cache_write(self) -> int:
        return self.write_5m + self.write_1h


def price(usage: dict, profile: Profile) -> Metered:
    """Price one call's usage.

    units = input + w * 5-minute writes + 2 * 1-hour writes + r * reads + o * output,
    times the tier factor when the prompt (input + creation + read) is over the
    profile's threshold. The `cache_creation` split by lifetime is used when
    present; without it every write counts as a 5-minute write (flag
    `no_breakdown`). Flags: `hour_writes` when 1-hour writes appear,
    `creation_breakdown_mismatch` when the split does not add up to the total
    (then the larger reading is priced).
    """
    if not isinstance(usage, dict):
        raise UsageError("usage is missing")
    p = profile.exact()
    inp = _count(usage, "input_tokens", True)
    out = _count(usage, "output_tokens", True)
    created = _count(usage, "cache_creation_input_tokens", False)
    read = _count(usage, "cache_read_input_tokens", False)
    flags = []
    split = usage.get("cache_creation")
    if isinstance(split, dict):
        w5 = _count(split, "ephemeral_5m_input_tokens", False)
        w1 = _count(split, "ephemeral_1h_input_tokens", False)
        if w5 + w1 != created:
            flags.append("creation_breakdown_mismatch")
            w5 = max(w5, created - w1)
    else:
        if created:
            flags.append("no_breakdown")
        w5, w1 = created, 0
    if w1:
        flags.append("hour_writes")
    prompt = inp + created + read
    factor = p.factor(prompt)
    units = Fraction(inp + p.w * w5 + HOUR_WRITE * w1 + p.r * read + p.o * out) * factor
    return Metered(inp, w5, w1, read, out, prompt, factor, units, profile.usd(units), tuple(flags))


def worst_case(profile: Profile, prompt_bound: int, max_tokens: int) -> float:
    """USD bound of a call whose prompt has at most `prompt_bound` tokens.

    Every prompt token is priced at the dearest input price (fresh, either
    cache write, read), all output tokens are billed, and the tier factor is
    the one of the bound (factors only grow with the prompt).
    """
    p = profile.exact()
    per_token = max(Fraction(1), Fraction(p.w), Fraction(HOUR_WRITE), Fraction(p.r))
    units = (per_token * prompt_bound + p.o * max_tokens) * p.factor(prompt_bound)
    return profile.usd(units)


# ---------------------------------------------------------------- spend cap

class BudgetExceeded(Exception):
    """A request would take spend over the cap; it was not sent."""


class Reservation:
    __slots__ = ("amount", "open")

    def __init__(self, amount: Fraction):
        self.amount = amount
        self.open = True


class SpendTracker:
    """Spend against a hard cap, thread-safe, in exact arithmetic.

    Every request reserves its worst case first; the reservation is settled
    with the metered amount, charged whole when the request may have been
    billed without a usage block, or released when nothing was sent. A
    reservation that would take spent + reserved over the cap raises
    BudgetExceeded, so the cap holds whatever the responses say, as long as
    each metered amount is within its reservation; one that is not is
    recorded in `overruns` and stops further reservations.

    Sessions are admitted against soft commitments: a session may start only
    if 1.5 times its expected cost fits next to what is spent, reserved and
    still expected by the sessions already running.
    """

    def __init__(self, cap_usd: float, spent_usd: float = 0.0):
        if not cap_usd > 0:
            raise ValueError("the spend cap must be positive")
        self.cap = Fraction(cap_usd)
        self.spent = Fraction(spent_usd)
        self.reserved = Fraction(0)
        self.overruns = 0
        self._commit: Dict[str, Fraction] = {}
        self._session_spend: Dict[str, Fraction] = {}
        self._lock = threading.Lock()

    @property
    def spent_usd(self) -> float:
        return float(self.spent)

    def reserve(self, usd: float, session: Optional[str] = None) -> Reservation:
        amount = Fraction(usd)
        if amount < 0:
            raise ValueError("a reservation cannot be negative")
        with self._lock:
            if self.overruns:
                raise BudgetExceeded("a call cost more than its reservation; no further requests")
            if self.spent + self.reserved + amount > self.cap:
                raise BudgetExceeded(
                    f"spend cap ${float(self.cap):.4f}: spent ${float(self.spent):.4f}, reserved "
                    f"${float(self.reserved):.4f}, this request up to ${float(amount):.4f}")
            self.reserved += amount
            if session is not None:
                self._session_spend.setdefault(session, Fraction(0))
            return Reservation(amount)

    def _close(self, r: Reservation) -> None:
        if not r.open:
            raise RuntimeError("reservation already closed")
        r.open = False
        self.reserved -= r.amount

    def settle(self, r: Reservation, usd: float, session: Optional[str] = None) -> bool:
        """Close a reservation with the metered amount. False if it exceeded the reservation."""
        amount = Fraction(usd)
        with self._lock:
            self._close(r)
            self.spent += amount
            if session is not None and session in self._session_spend:
                self._session_spend[session] += amount
            if amount > r.amount:
                self.overruns += 1
                return False
            return True

    def charge(self, r: Reservation, session: Optional[str] = None) -> float:
        """Close a reservation by charging all of it (sent, maybe billed, no usage known)."""
        with self._lock:
            self._close(r)
            self.spent += r.amount
            if session is not None and session in self._session_spend:
                self._session_spend[session] += r.amount
            return float(r.amount)

    def release(self, r: Reservation) -> None:
        """Close a reservation for a request that was never sent."""
        with self._lock:
            self._close(r)

    # -- sessions

    def admit(self, session: str, expected_usd: float, factor: float = 1.5) -> bool:
        need = Fraction(expected_usd) * Fraction(str(factor))
        with self._lock:
            if self.overruns:
                return False
            outstanding = sum((max(Fraction(0), c - self._session_spend.get(s, Fraction(0)))
                               for s, c in self._commit.items()), Fraction(0))
            if self.spent + self.reserved + outstanding + need > self.cap:
                return False
            self._commit[session] = need
            self._session_spend[session] = Fraction(0)
            return True

    def finish(self, session: str) -> None:
        with self._lock:
            self._commit.pop(session, None)
            self._session_spend.pop(session, None)
