"""Statistics helpers against values that can be checked by hand."""
from __future__ import annotations

import pytest

from excerptbench.stats import (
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


def test_resampled_ratios_of_one_cluster_repeat_its_ratio():
    boot = Bootstrap(3, clusters=["d", "d", "d"], resamples=7, seed=1)
    assert boot.resampled_ratios([1.0, 0.0, 1.0], [1.0, 1.0, 2.0]) == [0.5] * 7  # (1 + 0 + 1) / (1 + 1 + 2)
    assert boot.resampled_ratios([0.0, 0.0, 0.0], [0.0, 0.0, 0.0]) == [None] * 7


def test_resampled_ratios_by_hand():
    # Cluster a holds two units (numerators 1 and 0, denominators 1 and 1), cluster b one unit (1 over 0),
    # cluster c one unit (0 over 0). A resample of three clusters draws a with multiplicity m_a, b with m_b
    # and c with m_c; its ratio is (m_a + m_b) / (2 m_a), or None when a is not drawn.
    clusters = ["a", "a", "b", "c"]
    num, den = [1.0, 0.0, 1.0, 0.0], [1.0, 1.0, 0.0, 0.0]
    boot = Bootstrap(4, clusters=clusters, resamples=300, seed="ratios")
    import random
    rng = random.Random("ratios")
    expected = []
    for _ in range(300):
        drawn = rng.choices(range(3), k=3)  # cluster indices by first appearance: a 0, b 1, c 2
        m_a, m_b = drawn.count(0), drawn.count(1)
        expected.append(None if m_a == 0 else (m_a + m_b) / (2 * m_a))
    got = boot.resampled_ratios(num, den)
    assert got == expected
    assert None in got and 0.5 in got and 1.0 in got and 1.5 in got  # (1+2)/2 needs m_a = 1, m_b = 2
    assert set(got) <= {None, 0.5, 0.75, 1.0, 1.5}
    with pytest.raises(ValueError):
        boot.resampled_ratios([1.0], [1.0])
    assert Bootstrap(0, clusters=[], resamples=5).resampled_ratios([], []) == []


def test_one_plan_serves_two_ratios_and_their_difference():
    # Events among misses over misses and among hits over hits, with the same resampling plan, as the study's
    # going-back measure uses them: per resample the difference, left out when either ratio is None.
    clusters = ["d1", "d1", "d2", "d3"]
    miss, hit = [1.0, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 1.0]
    event = [1.0, 0.0, 0.0, 1.0]
    boot = Bootstrap(4, clusters=clusters, resamples=200, seed=9)
    r_miss = boot.resampled_ratios([e * m for e, m in zip(event, miss)], miss)
    r_hit = boot.resampled_ratios([e * h for e, h in zip(event, hit)], hit)
    import random
    rng = random.Random(9)
    for a, b in zip(r_miss, r_hit):
        drawn = rng.choices(range(3), k=3)
        n1, n2, n3 = drawn.count(0), drawn.count(1), drawn.count(2)
        assert a == (None if n1 == 0 else 0.5)  # d1: one event in two misses
        assert b == (None if n2 + n3 == 0 else n3 / (n2 + n3))  # d2: no event in a hit, d3: one event in a hit


def test_mcnemar_and_holm_on_a_known_table():
    # Discordant pairs 3 and 11: p = 2 * (C(14,0) + ... + C(14,3)) / 2^14 = 2 * 470 / 16384.
    assert mcnemar_exact(3, 11) == pytest.approx(940 / 16384)
    # Holm on three p-values: sorted 0.002 (x3), 0.0574 (x2), 0.3 (x1), then made monotone.
    ps = [940 / 16384, 0.3, 0.002]
    assert holm(ps) == pytest.approx([2 * 940 / 16384, 0.3, 0.006])
    assert holm([0.04, 0.03]) == pytest.approx([0.06, 0.06])
