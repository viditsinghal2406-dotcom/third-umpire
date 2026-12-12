"""H6: when a chase gets harder, who speeds up and who freezes?

'Pressure' for a ball = required rate minus current rate, read at the start of that over (reading it per ball
would build the predictor out of the batter's own recent scoring). Chases only; over 1 is skipped because
there is no current rate yet. Each batter's runs per ball when the chase is slipping (gap >= 2) against when
it is comfortable (gap < 0) is compared with what everyone else does in the same phase, wickets and
balls-faced situation. BH across batters.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import formats  # noqa: E402
import contrast as K  # noqa: E402
import stats  # noqa: E402

CHASE = formats.F.get("chase") or formats.T20["chase"]
GAP_BANDS = CHASE["bands"]
SLIP, EASY = CHASE["slip"], CHASE["easy"]
MIN_EACH = 60
MEANINGFUL = np.log(1.15)
Q = 0.10


def prepare(b):
    f = b[(b.innings == 2) & b.faced & (b.over >= CHASE["from_over"]) & b.rrr.notna()].copy()
    if CHASE["min_need"]:  # with a handful needed, nobody is under pressure whatever the ratio says
        f = f[f.target - f.team_score >= CHASE["min_need"]]
    first = f.groupby(["match_id", "over"])[["rrr", "crr"]].transform("first")
    f["gap"] = first.rrr / first.crr.where(first.crr > 0) if CHASE["ratio"] else first.rrr - first.crr
    f = f[f.gap.notna() & (f.target > 0)]
    f["gap_band"] = pd.cut(f.gap, CHASE["edges"], labels=GAP_BANDS, right=False).astype(str)
    f["bf_band"] = pd.cut(f.batter_faced_before, formats.F["bf_edges"], labels=formats.F["bf_labels"]).astype(str)
    f["cell"] = f.phase + "|" + f.wkt_band + "|" + f.bf_band + "|" + f.gap_band
    f["cluster"] = f.match_id + "-" + f.batter_id
    f["exp_rate"] = K.loo_expected(f, "cell")
    return f


def run(b):
    f = prepare(b)
    t = K.contrast(f, f.gap >= SLIP, f.gap < EASY, min_each=MIN_EACH)
    t = t[t.v > 0]
    t["pval"] = 2 * sps.t.sf(np.abs(t.y) / np.sqrt(t.v), t.dof)
    sig = stats.benjamini_hochberg(t.pval.values, Q)
    level = stats.fcr_level(len(t), int(sig.sum()), Q)
    z = sps.t.ppf(0.5 + level / 2, t.dof)
    t["lo"], t["hi"] = t.y - z * np.sqrt(t.v), t.y + z * np.sqrt(t.v)
    z90 = sps.t.ppf(0.95, t.dof)
    t["lo90"], t["hi90"] = t.y - z90 * np.sqrt(t.v), t.y + z90 * np.sqrt(t.v)
    t["sig"] = sig
    _, shrunk, _, tau2 = stats.normal_eb(t.y.values, t.v.values)
    t["shrunk"] = shrunk
    t["verdict"] = [stats.verdict(r.y, r.lo, r.hi, r.na + r.nb, 2 * MIN_EACH, MEANINGFUL, bool(r.sig)) for r in t.itertuples()]
    names = pd.read_parquet(C.BUILD / "players.parquet")["name"]
    cur = f.groupby(["batter_id", "gap_band"]).agg(n=("runs_batter", "size"), r=("runs_batter", "sum"),
                                                    r2=("runs_batter", lambda x: int((x ** 2).sum()))).reset_index()
    rows = []
    for bid, r in t.sort_values("y").iterrows():
        c = cur[cur.batter_id == bid].set_index("gap_band")
        rows.append({"id": bid, "name": names.get(bid, bid), "balls": int(r.na + r.nb), "y": float(r.y), "shrunk": float(r.shrunk),
                     "lo": float(r.lo), "hi": float(r.hi), "lo90": float(r.lo90), "hi90": float(r.hi90), "p": float(r.pval),
                     "verdict": r.verdict,
                     "bands": [[int(c.n.get(g, 0)), int(c.r.get(g, 0)), int(c.r2.get(g, 0))] for g in GAP_BANDS]})
    league = f.groupby("gap_band").agg(n=("runs_batter", "size"), r=("runs_batter", "sum"),
                                       r2=("runs_batter", lambda x: int((x ** 2).sum())))
    return {"batters": rows, "tests": len(t), "passed_bh": int(sig.sum()), "level": level, "tau": float(np.sqrt(tau2)),
            "gap_bands": GAP_BANDS, "league": [[int(league.loc[g, "n"]), int(league.loc[g, "r"]), int(league.loc[g, "r2"])] for g in GAP_BANDS],
            "min_each": MIN_EACH, "summary": {k: int(v) for k, v in t.verdict.value_counts().items()}}


if __name__ == "__main__":
    out = run(C.load())
    C.write_json("h6_chasing.json", out)
    print({k: v for k, v in out.items() if k not in ("batters",)})
    for r in out["batters"][:5] + out["batters"][-5:]:
        print(r["name"], r["balls"], round(r["y"], 2), round(r["shrunk"], 2), r["verdict"])
