"""H3: is a boundary more likely right after a boundary (same batter, same over)?

Statistic: P(boundary | the batter's previous ball was a boundary) - P(boundary | it was not), over pairs of
consecutive balls faced by one batter inside one over. Free hits and the no-ball before them are dropped.
Null: shuffle the boundary labels inside blocks of (match, innings, batter, bowler, phase). That keeps each
batter's and bowler's boundary rate in that spell, so only the order is destroyed. A plain conditional
frequency is biased on short sequences (Miller & Sanjurjo), which is why a permutation null is used.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import formats  # noqa: E402
import stats  # noqa: E402

MIN_BALLS = 300
MEANINGFUL = formats.F["boundary"]


def pair_index(batter, over_key):
    """Positions i of balls whose previous ball (i-1) is by the same batter in the same over."""
    batter, over_key = np.asarray(batter), np.asarray(over_key)
    same = (batter[1:] == batter[:-1]) & (over_key[1:] == over_key[:-1])
    return np.flatnonzero(same) + 1


def diff_stat(labels, nxt, by=None, n_by=None):
    """Difference in P(boundary) after a boundary vs after a non-boundary. `by` splits by player."""
    prev = labels[nxt - 1].astype(bool)
    cur = labels[nxt].astype(float)
    if by is None:
        a, b = cur[prev], cur[~prev]
        return (a.mean() if len(a) else 0.0) - (b.mean() if len(b) else 0.0)
    n1 = np.bincount(by[prev], minlength=n_by)
    s1 = np.bincount(by[prev], weights=cur[prev], minlength=n_by)
    n0 = np.bincount(by[~prev], minlength=n_by)
    s0 = np.bincount(by[~prev], weights=cur[~prev], minlength=n_by)
    return s1 / np.maximum(n1, 1) - s0 / np.maximum(n0, 1), n1, n0


def permutation_test(labels, nxt, blocks, reps, rng, by=None, n_by=None):
    obs = diff_stat(labels, nxt, by, n_by)
    obs_v = obs[0] if by is not None else obs
    null = []
    for _ in range(reps):
        sh = stats.shuffle_within(labels, blocks, rng)
        s = diff_stat(sh, nxt, by, n_by)
        null.append(s[0] if by is not None else s)
    null = np.array(null)
    if by is None:
        return obs_v, null, stats.permutation_pvalue(None, obs_v, null)
    mid = null.mean(axis=0)  # one batter's shuffled gap is not centred on zero
    p = (1 + (np.abs(null - mid) >= np.abs(obs_v - mid)).sum(axis=0)) / (1 + reps)
    return obs_v, null, p


def prepare(b):
    f = b[b.faced & ~b.free_hit & ~b.noball].reset_index(drop=True)  # drop free hits and the no-ball before them
    # a no-ball is dropped, and the free hit after it too (free_hit flag); order within the over stays intact
    f["over_key"] = f.match_id + "-" + f.innings.astype(str) + "-" + f.over.astype(str)
    f["block"] = (f.match_id + "-" + f.innings.astype(str) + "-" + f.batter_id + "-" + f.bowler_id + "-" + f.phase)
    if not formats.LIMITED:  # fields and the ball change over a long stay, so shuffle within ten-over stretches
        f["block"] += "-" + (f.over // 10).astype(str)
    return f


def run(b, reps=1500, seed=5):
    rng = np.random.default_rng(seed)
    f = prepare(b)
    labels = f.boundary.values.astype(int)
    nxt = pair_index(f.batter_id.values, f.over_key.values)
    blocks = pd.factorize(f.block.values)[0]
    obs, null, p = permutation_test(labels, nxt, blocks, reps, rng)
    # interval by resampling innings (a bootstrap of the observed gap, not of the null)
    inn = (f.match_id + "-" + f.innings.astype(str)).values[nxt]
    prev = labels[nxt - 1].astype(bool)
    cur = labels[nxt].astype(float)
    codes = pd.factorize(inn)[1], pd.factorize(inn)[0]
    k = len(codes[0])
    cnt = {n: np.bincount(codes[1], weights=w, minlength=k) for n, w in
           [("n1", prev.astype(float)), ("s1", cur * prev), ("n0", (~prev).astype(float)), ("s0", cur * (~prev))]}
    boots = []
    for _ in range(1000):
        w = rng.multinomial(k, np.full(k, 1 / k))
        n1, s1, n0, s0 = (w @ cnt[x] for x in ("n1", "s1", "n0", "s0"))
        boots.append(s1 / n1 - s0 / n0)
    lo, hi = np.percentile(boots, [2.5, 97.5])
    base = float(labels.mean())
    p_after, p_not = float(cur[prev].mean()), float(cur[~prev].mean())
    # The shuffled data still has a positive gap, because a batter hitting one bowler well keeps his high rate
    # inside the block. The clustering we care about is what is left above that baseline.
    null_mean = float(null.mean())
    excess, ex_lo, ex_hi = obs - null_mean, lo - null_mean, hi - null_mean
    verdict = stats.case_verdict(excess, ex_lo, ex_hi, len(nxt), 1000, MEANINGFUL, bool(p < 0.05))

    # per batter
    bid, bnames = pd.factorize(f.batter_id.values[nxt])
    total = f.groupby("batter_id").size()
    o, nn1, nn0 = diff_stat(labels, nxt, by=bid, n_by=len(bnames))
    rng2 = np.random.default_rng(seed + 1)
    _, _, pb = permutation_test(labels, nxt, blocks, 3000, rng2, by=bid, n_by=len(bnames))
    eligible = np.array([total[x] >= MIN_BALLS for x in bnames]) & (nn1 >= 20)
    sig = np.zeros(len(bnames), bool)
    sig[eligible] = stats.benjamini_hochberg(pb[eligible], 0.10)
    names = pd.read_parquet(C.BUILD / "players.parquet")["name"]
    per = sorted([{"name": names.get(x, x), "diff": float(o[i]), "p": float(pb[i]), "after": int(nn1[i]), "sig": bool(sig[i])}
                  for i, x in enumerate(bnames) if eligible[i]], key=lambda r: r["p"])
    hist, edges = np.histogram(null, bins=40)
    return {"pairs": int(len(nxt)), "base_rate": base, "p_after_boundary": p_after, "p_after_other": p_not,
            "diff": float(obs), "lo": float(lo), "hi": float(hi), "null_mean": null_mean, "excess": float(excess),
            "excess_lo": float(ex_lo), "excess_hi": float(ex_hi), "p": float(p), "verdict": verdict,
            "null_hist": hist.tolist(), "null_edges": edges.tolist(), "reps": reps,
            "batters_tested": int(eligible.sum()), "batters_sig": int(sig.sum()), "batters": per[:25],
            "min_balls": MIN_BALLS, "meaningful": MEANINGFUL}


if __name__ == "__main__":
    out = run(C.load())
    C.write_json("h3_boundary_clustering.json", out)
    print({k: v for k, v in out.items() if k not in ("null_hist", "null_edges", "batters")})
