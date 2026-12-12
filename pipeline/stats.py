"""Stats core. No pandas here: plain numpy/scipy functions that tests can call on small inputs."""
import numpy as np
import pandas as pd
from scipy import optimize, stats
from scipy.special import betaln

LABELS = ["strong", "some", "myth", "cant_tell", "not_enough"]


def wilson(k, n, level=0.95):
    if n == 0:
        return (0.0, 1.0)
    z = stats.norm.ppf(0.5 + level / 2)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, centre - half), min(1.0, centre + half))


def fit_concentration(k, n, p):
    """Empirical Bayes for k_i ~ BetaBinomial(n_i, kappa*p_i, kappa*(1-p_i)).

    p_i is the rate we would expect for unit i if nothing special were going on. kappa says how tightly
    real units stick to their expectation: big kappa = no real differences, small kappa = lots.
    Returns kappa (capped so that 'no differences' does not blow up).
    """
    k, n, p = map(np.asarray, (k, n, p))
    p = np.clip(p, 1e-6, 1 - 1e-6)

    def nll(logk):
        kap = np.exp(logk)
        a, b = kap * p, kap * (1 - p)
        return -np.sum(betaln(k + a, n - k + b) - betaln(a, b))

    res = optimize.minimize_scalar(nll, bounds=(np.log(1), np.log(1e7)), method="bounded")
    return float(np.exp(res.x))


def beta_posterior(k, n, p, kappa, level=0.90):
    """Posterior mean and equal-tailed interval for a rate with prior Beta(kappa*p, kappa*(1-p))."""
    a, b = kappa * p + k, kappa * (1 - p) + n - k
    lo, hi = stats.beta.ppf([(1 - level) / 2, 0.5 + level / 2], a, b)
    return a / (a + b), lo, hi


def benjamini_hochberg(pvals, q=0.10):
    """Boolean array: which hypotheses are rejected at false discovery rate q."""
    p = np.asarray(pvals, float)
    m = len(p)
    if m == 0:
        return np.zeros(0, bool)
    order = np.argsort(p)
    passed = p[order] <= q * (np.arange(1, m + 1) / m)
    cut = np.max(np.nonzero(passed)[0]) + 1 if passed.any() else 0
    out = np.zeros(m, bool)
    out[order[:cut]] = True
    return out


def fcr_level(m, rejected, q=0.10):
    """Interval level after selection (Benjamini-Yekutieli): 1 - q*R/m. Used with BH on many-entity pages."""
    return 1 - q * max(rejected, 1) / max(m, 1)


def verdict(est, lo, hi, n, min_n, meaningful, significant):
    """Plain-English verdict. est/lo/hi are an effect on a scale where 0 means 'no effect'.

    significant: did the claim pass its gate (a single test at 0.05, or BH at q on many-entity pages)?
    meaningful: the smallest effect worth caring about, in the same units; also the half-width of the
    'looks like a myth' band.
    """
    if n < min_n:
        return "not_enough"
    significant = significant and lo * hi > 0  # a verdict of 'evidence' needs an interval that excludes zero
    if significant:
        nearer = min(abs(lo), abs(hi))
        return "strong" if lo * hi > 0 and nearer >= meaningful else "some"
    if lo > -meaningful and hi < meaningful:
        return "myth"
    return "cant_tell"


def claim_verdict(est, lo, hi, meaningful, significant):
    """Verdict on a claim with a direction, for one player. Positive effects support the claim.

    Unlike `verdict`, a clear difference in the other direction does not count as evidence for the claim.
    """
    if significant and lo > 0:
        return "strong" if lo >= meaningful else "some"
    if hi < meaningful:
        return "myth"
    return "cant_tell"


def case_verdict(est, lo, hi, n, min_n, meaningful, significant):
    """Verdict on a case-file claim. Orient the numbers so that positive supports the claim."""
    if n < min_n:
        return "not_enough"
    return claim_verdict(est, lo, hi, meaningful, significant and lo > 0)


def permutation_pvalue(statistic, observed, shuffled_stats):
    """Two-sided permutation p-value with the +1 correction."""
    s = np.abs(np.asarray(shuffled_stats))
    return float((1 + np.sum(s >= abs(observed))) / (1 + len(s)))


def shuffle_within(values, groups, rng):
    """Shuffle `values` inside each group label, all groups at once. Returns a new array."""
    values = np.asarray(values)
    groups = np.asarray(groups)
    codes = np.unique(groups, return_inverse=True)[1]
    base = np.argsort(codes, kind="stable")
    mixed = np.argsort(codes + rng.random(len(codes)) * 0.999999, kind="stable")
    out = np.empty_like(values)
    out[base] = values[mixed]
    return out


def normal_eb(y, v):
    """Normal-normal empirical Bayes. y: estimates, v: their variances. Returns (mean, shrunk, post_sd, tau2)."""
    y, v = np.asarray(y, float), np.asarray(v, float)
    w = 1 / v
    mu = np.sum(w * y) / np.sum(w)
    q = np.sum(w * (y - mu) ** 2)
    c = np.sum(w) - np.sum(w ** 2) / np.sum(w)
    tau2 = max(0.0, (q - (len(y) - 1)) / c) if len(y) > 1 else 0.0
    b = tau2 / (tau2 + v)
    shrunk = mu + b * (y - mu)
    sd = np.sqrt(b * v)
    return mu, shrunk, sd, tau2


LARGE = 1_200_000  # rows above which the logistic models are fitted in blocks, to fit in memory


class _Logit:
    def __init__(self, params, cov, fitted):
        self.params, self.fittedvalues = params, fitted
        self.bse = None if cov is None else pd.Series(np.sqrt(np.diag(cov)), index=params.index)
        if cov is not None:
            self.pvalues = pd.Series(2 * stats.norm.sf(np.abs(params / self.bse)), index=params.index)

    def conf_int(self):
        z = stats.norm.ppf(0.975)
        return pd.DataFrame({0: self.params - z * self.bse, 1: self.params + z * self.bse})


def light_logit(y, X, groups=None, block=100_000, max_iter=50):
    """Logistic regression by Newton steps over blocks of rows, with cluster-robust standard errors when
    `groups` is given. Same estimates as statsmodels' GLM, without holding copies of the whole table."""
    names = X.columns
    X = X.to_numpy(np.float32)
    y = np.asarray(y, float)
    n, k = X.shape
    blocks = [slice(i, i + block) for i in range(0, n, block)]
    beta = np.zeros(k)
    for _ in range(max_iter):
        H, g = np.zeros((k, k)), np.zeros(k)
        for s in blocks:
            x = X[s].astype(float)
            p = 1 / (1 + np.exp(-(x @ beta)))
            H += (x * (p * (1 - p))[:, None]).T @ x
            g += x.T @ (y[s] - p)
        inv = np.linalg.pinv(H)
        step = inv @ g
        beta = beta + step
        if np.abs(step).max() < 1e-9:
            break
    fitted = np.concatenate([1 / (1 + np.exp(-(X[s].astype(float) @ beta))) for s in blocks])
    cov = None
    if groups is not None:
        groups = np.asarray(groups)
        G = int(groups.max()) + 1
        scores = np.zeros((G, k))
        for s in blocks:
            np.add.at(scores, groups[s], X[s].astype(float) * (y[s] - fitted[s])[:, None])
        cov = inv @ (scores.T @ scores) @ inv * G / (G - 1) * (n - 1) / (n - k)
    return _Logit(pd.Series(beta, index=names), cov, fitted)
