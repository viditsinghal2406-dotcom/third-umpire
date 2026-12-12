"""H2: do batters slow down or get out more on 90-99?

Everyone in the 90s survived 70-89, so a within-innings comparison of dismissal hazard would be rigged.
Instead each band is judged only by balls faced while in it (at-risk sets), and the 90s are compared with
what the 70-89 balls predict for the same kind of situation (phase x innings): an indirect standardisation.
Intervals come from resampling whole innings.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import formats  # noqa: E402
import stats  # noqa: E402

MIN_BALLS_90S = 400
HAZARD_MEANINGFUL = np.log(1.25)
SR_MEANINGFUL = np.log(1.10)


def smr_boot(tar, ref, reps, rng):
    """tar, ref: arrays [clusters, strata, 3] of (balls, outs, runs). Returns point and bootstrap log ratios.

    ratio = observed in target / what the reference-band rates predict for the target balls.
    """
    def one(w):
        t = np.tensordot(w, tar, axes=(0, 0))  # [S, 3]
        r = np.tensordot(w, ref, axes=(0, 0))
        rate = r[:, 1:] / np.maximum(r[:, :1], 1)
        exp = (t[:, :1] * rate).sum(axis=0)
        obs = t[:, 1:].sum(axis=0)
        return np.log(np.maximum(obs, 0.5) / np.maximum(exp, 1e-9))

    n = tar.shape[0]
    point = one(np.ones(n))
    boots = np.array([one(rng.multinomial(n, np.full(n, 1 / n)).astype(float)) for _ in range(reps)])
    return point, boots


def band_arrays(f, tar_band, ref_bands):
    f = f.assign(is_t=f.band == tar_band, is_r=f.band.isin(ref_bands))
    keys = sorted(f.cluster.unique())
    ci = {k: i for i, k in enumerate(keys)}
    strata = sorted(f.stratum.unique())
    si = {s: i for i, s in enumerate(strata)}
    out = {}
    for name, m in (("tar", f.is_t), ("ref", f.is_r)):
        a = np.zeros((len(keys), len(strata), 3))
        g = f[m].groupby(["cluster", "stratum"]).agg(n=("out", "size"), o=("out", "sum"), r=("runs_batter", "sum"))
        for (c, s), row in g.iterrows():
            a[ci[c], si[s]] = (row.n, row.o, row.r)
        out[name] = a
    keep = (out["tar"][:, :, 0].sum(1) + out["ref"][:, :, 0].sum(1)) > 0
    return out["tar"][keep], out["ref"][keep]


def prepare(b):
    f = b[b.faced].copy()
    f["cluster"] = f.match_id + "-" + f.innings.astype(str) + "-" + f.batter_id
    f["out"] = f.batter_out.astype(int)
    f["score_before"] = f.groupby("cluster").runs_batter.cumsum() - f.runs_batter
    f["band"] = (f.score_before // 10 * 10).clip(upper=100).astype(int)
    f["stratum"] = f.phase + "-" + f.innings.astype(str)
    if formats.NAME == "odi":  # scoring climbs steeply through the middle overs, so use ten-over blocks
        f["stratum"] = (f.over // 10).astype(str) + "-" + f.innings.astype(str) + "-" + f.wkt_band
    elif not formats.LIMITED:  # a batter left with the tail plays differently
        f["stratum"] += "-" + f.wkt_band
    return f


def run(b, reps=2000, seed=11):
    f = prepare(b)
    f = f[f.band < 100]
    table = f.groupby("band").agg(balls=("out", "size"), outs=("out", "sum"), runs=("runs_batter", "sum"))
    reach = f.groupby("cluster").score_before.max()
    reached = {int(k): int((reach >= k).sum()) for k in (50, 60, 70, 80, 90)}
    reached[100] = int((prepare(b).groupby("cluster").runs_batter.sum() >= 100).sum())
    rng = np.random.default_rng(seed)
    res = {}
    for label, tb, rb in [("90s vs 70-89", 90, (70, 80)), ("80s vs 70s", 80, (70,)), ("70s vs 50-69", 70, (50, 60))]:
        tar, ref = band_arrays(f, tb, rb)
        point, boots = smr_boot(tar, ref, reps, rng)
        lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
        n_tar = int(tar[:, :, 0].sum())
        v_h = stats.case_verdict(point[0], lo[0], hi[0], n_tar, MIN_BALLS_90S, HAZARD_MEANINGFUL, bool(lo[0] > 0))
        v_s = stats.case_verdict(-point[1], -hi[1], -lo[1], n_tar, MIN_BALLS_90S, SR_MEANINGFUL, bool(hi[1] < 0))  # choking = slower
        res[label] = {"balls": n_tar, "outs": int(tar[:, :, 1].sum()),
                      "hazard": {"log_ratio": point[0], "lo": lo[0], "hi": hi[0], "verdict": v_h},
                      "runs": {"log_ratio": point[1], "lo": lo[1], "hi": hi[1], "verdict": v_s}}
    return {"bands": {int(k): {"balls": int(r.balls), "outs": int(r.outs), "runs": int(r.runs)} for k, r in table.iterrows()},
            "reached": reached, "comparisons": res, "min_balls": MIN_BALLS_90S}


if __name__ == "__main__":
    out = run(C.load())
    C.write_json("h2_nineties.json", out)
    print(out["reached"])
    for k, v in out["comparisons"].items():
        print(k, v["balls"], v["outs"], v["hazard"], v["runs"])
