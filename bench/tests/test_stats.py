"""Statistics helpers against values that can be checked by hand."""
from __future__ import annotations

import pytest

from ogbench.stats import (
    Bootstrap, bootstrap_mean, holm, mcnemar_exact, paired_difference, percentile,
)


def test_percentile_interpolates_between_order_statistics():
    assert percentile([4, 1, 3, 2], 0.5) == 2.5
    assert percentile([1, 2, 3, 4, 5], 0.25) == 2.0
    assert percentile([0, 10], 0.975) == 9.75
    assert percentile([7], 0.9) == 7
    with pytest.raises(ValueError):
        percentile([], 0.5)


def test_mcnemar_exact_by_hand():
    assert mcnemar_exact(0, 5) == 2 / 32
    assert mcnemar_exact(1, 4) == 2 * (1 + 5) / 32
    assert mcnemar_exact(2, 10) == mcnemar_exact(10, 2) == 2 * (1 + 12 + 66) / 4096
    assert mcnemar_exact(3, 3) == 1.0  # 2 * 42/64 is capped at 1
    assert mcnemar_exact(0, 0) == 1.0


def test_holm_by_hand():
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert holm([0.5, 0.01]) == pytest.approx([0.5, 0.02])
    assert holm([0.6, 0.7]) == [1.0, 1.0]
    assert holm([]) == []


def test_bootstrap_of_a_constant_is_degenerate():
    assert bootstrap_mean([3.0] * 7, seed=1) == (3.0, 3.0, 3.0)


def test_bootstrap_of_two_units():
    # Resampled means are 0, 0.5 or 1 with probabilities 1/4, 1/2, 1/4, so
    # with 2,000 resamples the 2.5% and 97.5% quantiles are 0 and 1.
    assert bootstrap_mean([0.0, 1.0], seed=0) == (0.5, 0.0, 1.0)


def test_clusters_with_equal_means_give_a_degenerate_interval():
    # Cluster a has sum 4 over 2 units, cluster b sum 2 over 1 unit: every
    # resample has mean (4x + 2y) / (2x + y) = 2.
    assert bootstrap_mean([1.0, 3.0, 2.0], clusters=["a", "a", "b"], seed=5) == (2.0, 2.0, 2.0)


def test_resampling_clusters_widens_the_interval_for_homogeneous_clusters():
    values = [float(i) for i in range(10) for _ in range(10)]
    clusters = [i for i in range(10) for _ in range(10)]
    _, lo_u, hi_u = bootstrap_mean(values, seed=3)
    _, lo_c, hi_c = bootstrap_mean(values, clusters=clusters, seed=3)
    assert hi_c - lo_c > 2 * (hi_u - lo_u)


def test_bootstrap_is_seeded():
    values = [0.1 * i for i in range(30)]
    assert bootstrap_mean(values, seed="x") == bootstrap_mean(values, seed="x")
    assert bootstrap_mean(values, seed="x") != bootstrap_mean(values, seed="y")


def test_one_plan_serves_many_statistics():
    boot = Bootstrap(4, clusters=["d1", "d1", "d2", "d3"], resamples=50, seed=2)
    assert boot.k == 3 and len(boot.plans) == 50
    assert boot.mean_ci([1.0, 1.0, 1.0, 1.0]) == (1.0, 1.0, 1.0)
    with pytest.raises(ValueError):
        boot.mean_ci([1.0])


def test_paired_difference():
    a = [1.0, 2.0, 5.0, 7.0]
    assert paired_difference(a, [x + 1 for x in a]) == (-1.0, -1.0, -1.0)
    with pytest.raises(ValueError):
        paired_difference([1.0], [1.0, 2.0])


def _quantile(xs, q):
    """Linear interpolation between order statistics, written out here."""
    xs = sorted(xs)
    pos = q * (len(xs) - 1)
    i = int(pos)
    j = min(i + 1, len(xs) - 1)
    return xs[i] + (xs[j] - xs[i]) * (pos - i)


def test_bootstrap_interval_is_the_95_percent_interval_of_an_explicit_resampling_loop():
    import random
    values = [0.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0, 1.0]
    clusters = ["a", "a", "b", "c", "c", "c", "d", "e", "e", "f", "g"]
    order = list(dict.fromkeys(clusters))  # cluster index by first appearance
    rng = random.Random("seed-x")
    means = []
    for _ in range(500):
        drawn = rng.choices(range(len(order)), k=len(order))
        picked = [v for k in drawn for v, c in zip(values, clusters) if c == order[k]]
        means.append(sum(picked) / len(picked))
    mean, lo, hi = bootstrap_mean(values, clusters, resamples=500, seed="seed-x")
    assert mean == pytest.approx(7 / 11)
    assert lo == pytest.approx(_quantile(means, 0.025)) and hi == pytest.approx(_quantile(means, 0.975))
    _, lo90, hi90 = bootstrap_mean(values, clusters, resamples=500, seed="seed-x", level=0.9)
    assert lo90 == pytest.approx(_quantile(means, 0.05)) and hi90 == pytest.approx(_quantile(means, 0.95))
    assert (lo90, hi90) != (lo, hi)


def test_mcnemar_and_holm_on_a_known_table():
    # Discordant pairs 3 and 11: p = 2 * (C(14,0) + ... + C(14,3)) / 2^14 = 2 * 470 / 16384.
    assert mcnemar_exact(3, 11) == pytest.approx(940 / 16384)
    # Holm on three p-values: sorted 0.002 (x3), 0.0574 (x2), 0.3 (x1), then made monotone.
    ps = [940 / 16384, 0.3, 0.002]
    assert holm(ps) == pytest.approx([2 * 940 / 16384, 0.3, 0.006])
    assert holm([0.04, 0.03]) == pytest.approx([0.06, 0.06])
