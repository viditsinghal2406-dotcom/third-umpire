import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import stats  # noqa: E402


def test_wilson_contains_truth_about_95_percent():
    rng = np.random.default_rng(1)
    hits = 0
    for _ in range(2000):
        k = rng.binomial(80, 0.2)
        lo, hi = stats.wilson(k, 80)
        hits += lo <= 0.2 <= hi
    assert 0.93 < hits / 2000 < 0.98


def test_eb_recovers_concentration():
    rng = np.random.default_rng(2)
    kappa = 300
    n = rng.integers(40, 400, 600)
    p = rng.uniform(0.02, 0.08, 600)
    true = rng.beta(kappa * p, kappa * (1 - p))
    k = rng.binomial(n, true)
    est = stats.fit_concentration(k, n, p)
    assert 200 < est < 450


def test_eb_no_real_differences_gives_huge_kappa():
    rng = np.random.default_rng(3)
    n = rng.integers(40, 400, 600)
    p = rng.uniform(0.02, 0.08, 600)
    k = rng.binomial(n, p)
    assert stats.fit_concentration(k, n, p) > 2000


def test_shrinkage_moves_small_samples_more():
    m_small, *_ = stats.beta_posterior(3, 10, 0.05, 200)
    m_big, *_ = stats.beta_posterior(30, 100, 0.05, 200)
    assert abs(m_small - 0.05) < abs(m_big - 0.05) or m_small < m_big  # small sample stays nearer 0.05
    assert abs(m_small - 0.05) < abs(3 / 10 - 0.05)


def test_bh_controls_fdr_on_nulls():
    rng = np.random.default_rng(4)
    false_runs = sum(stats.benjamini_hochberg(rng.uniform(size=200), 0.1).any() for _ in range(500))
    assert false_runs / 500 < 0.14  # P(any rejection) under global null is about q


def test_bh_finds_real_effects():
    p = np.r_[np.full(20, 1e-6), np.random.default_rng(5).uniform(size=180)]
    assert stats.benjamini_hochberg(p, 0.1)[:20].all()


def test_shuffle_within_keeps_group_contents():
    rng = np.random.default_rng(6)
    v = np.arange(10)
    g = np.array([0, 0, 0, 1, 1, 1, 1, 2, 2, 2])
    s = stats.shuffle_within(v, g, rng)
    for grp in (0, 1, 2):
        assert sorted(s[g == grp]) == sorted(v[g == grp])


def test_verdict_mapping():
    v = stats.verdict
    assert v(0.5, 0.3, 0.7, 500, 100, 0.2, True) == "strong"
    assert v(0.5, 0.05, 0.9, 500, 100, 0.2, True) == "some"
    assert v(0.01, -0.05, 0.07, 5000, 100, 0.2, False) == "myth"
    assert v(0.3, -0.4, 1.0, 500, 100, 0.2, False) == "cant_tell"
    assert v(0.9, 0.5, 1.3, 50, 100, 0.2, True) == "not_enough"
