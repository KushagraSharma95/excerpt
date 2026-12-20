"""Small statistics: seeded bootstrap intervals, exact McNemar test, Holm correction."""
from __future__ import annotations

import math
import random
from operator import itemgetter
from typing import Dict, Hashable, List, Optional, Sequence, Tuple


def percentile(values: Sequence[float], q: float) -> float:
    """The q-quantile (0 <= q <= 1), interpolating linearly between order statistics."""
    xs = sorted(values)
    if not xs:
        raise ValueError("no values")
    pos = q * (len(xs) - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)


class Bootstrap:
    """A seeded resampling plan over clusters, reusable for many statistics.

    Each resample draws as many clusters as there are, with replacement, and
    keeps every unit of a drawn cluster. With no clusters given, every unit
    is its own cluster. Statistics are means, computed as the ratio of the
    resampled sums to the resampled unit counts.
    """

    def __init__(self, n: int, clusters: Optional[Sequence[Hashable]] = None,
                 resamples: int = 2000, seed: object = 0):
        if clusters is None:
            clusters = range(n)
        if len(clusters) != n:
            raise ValueError("one cluster label per unit")
        index: Dict[Hashable, int] = {}
        self.member = [index.setdefault(c, len(index)) for c in clusters]
        self.k = len(index)
        rng = random.Random(seed)
        self.plans = [itemgetter(*rng.choices(range(self.k), k=self.k))
                      for _ in range(resamples)] if self.k else []

    def _sums(self, values: Sequence[float]) -> Tuple[List[float], List[int]]:
        if len(values) != len(self.member):
            raise ValueError("one value per unit")
        sums, counts = [0.0] * self.k, [0] * self.k
        for m, v in zip(self.member, values):
            sums[m] += v
            counts[m] += 1
        return sums, counts

    def resampled_means(self, values: Sequence[float]) -> List[float]:
        sums, counts = self._sums(values)
        if self.k == 1:
            return [sums[0] / counts[0]] * len(self.plans)
        return [math.fsum(g(sums)) / sum(g(counts)) for g in self.plans]

    def resampled_ratios(self, numerators: Sequence[float],
                         denominators: Sequence[float]) -> List[Optional[float]]:
        """For every resample, the resampled sum of `numerators` over the resampled sum of
        `denominators` (both one value per unit), or None when that denominator sum is 0."""
        num, _ = self._sums(numerators)
        den, _ = self._sums(denominators)
        if self.k == 1:
            return [num[0] / den[0] if den[0] != 0 else None] * len(self.plans)
        out: List[Optional[float]] = []
        for g in self.plans:
            d = math.fsum(g(den))
            out.append(math.fsum(g(num)) / d if d != 0 else None)
        return out

    def mean_ci(self, values: Sequence[float], level: float = 0.95) -> Tuple[float, float, float]:
        """Mean of `values` and its percentile bootstrap interval."""
        if not values:
            raise ValueError("no values")
        means = self.resampled_means(values)
        tail = (1 - level) / 2
        return (math.fsum(values) / len(values),
                percentile(means, tail), percentile(means, 1 - tail))


def bootstrap_mean(values: Sequence[float], clusters: Optional[Sequence[Hashable]] = None,
                   resamples: int = 2000, seed: object = 0,
                   level: float = 0.95) -> Tuple[float, float, float]:
    """Mean and percentile bootstrap interval, optionally resampling whole clusters."""
    return Bootstrap(len(values), clusters, resamples, seed).mean_ci(values, level)


def paired_difference(a: Sequence[float], b: Sequence[float],
                      clusters: Optional[Sequence[Hashable]] = None,
                      resamples: int = 2000, seed: object = 0,
                      level: float = 0.95) -> Tuple[float, float, float]:
    """Mean of a - b over paired units and its bootstrap interval."""
    if len(a) != len(b):
        raise ValueError("paired samples differ in length")
    return bootstrap_mean([x - y for x, y in zip(a, b)], clusters, resamples, seed, level)


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from the two discordant counts.

    Under the null each discordant pair goes either way with probability 1/2,
    so the p-value is twice the smaller binomial tail, capped at 1.
    """
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(min(b, c) + 1))
    return min(1.0, 2 * tail / 2 ** n)


def holm(pvalues: Sequence[float]) -> List[float]:
    """Holm step-down adjusted p-values, returned in the input order."""
    m = len(pvalues)
    order = sorted(range(m), key=lambda i: (pvalues[i], i))
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted
