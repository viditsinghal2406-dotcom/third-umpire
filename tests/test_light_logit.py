"""The block-by-block logistic fit must agree with statsmodels."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import stats  # noqa: E402


def test_matches_statsmodels():
    rng = np.random.default_rng(3)
    n = 6000
    groups = rng.integers(0, 80, n)
    X = sm.add_constant(pd.DataFrame({"a": rng.normal(size=n), "b": (rng.random(n) < 0.3).astype(float),
                                      "c": rng.integers(0, 10, n).astype(float)}))
    eta = -2 + 0.3 * X.a + 0.5 * X.b - 0.02 * X.c + rng.normal(0, 0.4, 80)[groups]
    y = (rng.random(n) < 1 / (1 + np.exp(-eta))).astype(int)
    ref = sm.GLM(y, X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups})
    got = stats.light_logit(y, X, groups, block=512)
    np.testing.assert_allclose(got.params, ref.params, rtol=1e-5)
    np.testing.assert_allclose(got.bse, ref.bse, rtol=1e-5)
    np.testing.assert_allclose(got.pvalues, ref.pvalues, rtol=1e-4)
    np.testing.assert_allclose(got.conf_int(), ref.conf_int(), rtol=1e-4)
    np.testing.assert_allclose(got.fittedvalues, ref.fittedvalues, rtol=1e-5)


def test_case_verdict_ignores_the_wrong_direction():
    assert stats.case_verdict(-0.16, -0.29, -0.04, 500, 100, 0.14, True) == "myth"
    assert stats.case_verdict(0.2, 0.15, 0.3, 500, 100, 0.14, True) == "strong"
    assert stats.case_verdict(0.2, 0.15, 0.3, 50, 100, 0.14, True) == "not_enough"
