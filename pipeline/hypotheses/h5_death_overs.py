"""H5: which bowlers beat the expected economy in overs 16-20, after adjusting for venue and season scoring?

Expected runs per ball come from a least-squares model fitted on every death-over delivery, with venue,
season, over number, wickets-down band and innings as predictors. For bowlers who bowl more than 1% of all
death balls, the model that sets their expectation is refitted without their own deliveries, so a heavy
bowler does not define his own baseline. A bowler's score is his runs above expected per over, averaged
over his death overs. Normal-normal empirical Bayes gives the shrunk value; Benjamini-Hochberg across bowlers
is the gate.
"""
import sys
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import formats  # noqa: E402
import stats  # noqa: E402

MIN_BALLS = formats.F.get("death_min", 150)
MEANINGFUL = 0.5  # runs per over
Q = 0.10


def expected_runs(d, exclude=None):
    """Least-squares expectation of runs conceded per delivery."""
    X = pd.concat([pd.get_dummies(d.venue, prefix="v"), pd.get_dummies(d.season, prefix="s"),
                   pd.get_dummies(d.over, prefix="o"), pd.get_dummies(d.wkt_band, prefix="w"),
                   (d.innings == 2).astype(int).rename("inn2")], axis=1).astype(float)
    y = d.runs_bowler.values.astype(float)
    mask = np.ones(len(d), bool) if exclude is None else ~exclude
    beta, *_ = np.linalg.lstsq(X.values[mask], y[mask], rcond=None)
    return X.values @ beta


def score_bowlers(over):
    """over: one row per bowler-over with resid (runs above expected), runs and legal balls."""
    g = over.groupby("bowler_id").agg(overs=("resid", "size"), mean=("resid", "mean"), sd=("resid", "std"),
                                       runs=("runs", "sum"), legal=("legal", "sum"))
    g = g[(g.legal >= MIN_BALLS)].copy()
    g["se2"] = g.sd ** 2 / g.overs
    mu, shrunk, post_sd, tau2 = stats.normal_eb(g["mean"].values, g.se2.values)
    g["shrunk"] = shrunk
    g["p"] = 2 * sps.t.sf(np.abs(g["mean"]) / np.sqrt(g.se2), g.overs - 1)  # t, not normal: some bowlers have 25 overs
    sig = stats.benjamini_hochberg(g.p.values, Q)
    level = stats.fcr_level(len(g), int(sig.sum()), Q)
    z = sps.t.ppf(0.5 + level / 2, g.overs - 1)
    g["lo"], g["hi"] = g["mean"] - z * np.sqrt(g.se2), g["mean"] + z * np.sqrt(g.se2)
    g["lo90"], g["hi90"] = g["mean"] - 1.645 * np.sqrt(g.se2), g["mean"] + 1.645 * np.sqrt(g.se2)
    g["sig"] = sig
    g["verdict"] = [stats.case_verdict(-r.mean, -r.hi, -r.lo, r.legal, MIN_BALLS, MEANINGFUL, bool(r.sig)) for r in g.itertuples()]
    return g, level, tau2, sig


def run(b):
    d = b[(b.over >= formats.F["death_from"])].copy().reset_index(drop=True)
    d["exp"] = expected_runs(d)
    balls = d.groupby("bowler_id").legal.sum()
    heavy = balls[balls > 0.01 * balls.sum()].index
    for bid in heavy:
        m = (d.bowler_id == bid).values
        d.loc[m, "exp"] = expected_runs(d, exclude=m)[m]
    d["resid"] = d.runs_bowler - d.exp
    over = d.groupby(["bowler_id", "match_id", "innings", "over"]).agg(resid=("resid", "sum"), runs=("runs_bowler", "sum"),
                                                                       legal=("legal", "sum")).reset_index()
    over = over[over.legal >= 4]  # an over cut short by an injury or the end of the innings is not comparable
    g, level, tau2, sig = score_bowlers(over)
    names = pd.read_parquet(C.BUILD / "players.parquet")["name"]
    # full names for prose, taken from the Wikipedia article each style came from
    src = pd.read_csv(C.DATA / "styles.csv", dtype=str).dropna(subset=["source_url"])
    src = src[src.source_url.str.contains("wikipedia.org/wiki/")]
    full = {r.bowler_id: unquote(r.source_url.rsplit("/", 1)[-1]).replace("_", " ").split(" (")[0] for r in src.itertuples()}
    rows = []
    for bid, r in g.sort_values("mean").iterrows():
        series = over[over.bowler_id == bid].sort_values(["match_id", "innings", "over"]).runs.tolist()
        rows.append({"id": bid, "name": names.get(bid, bid), "full": full.get(bid, names.get(bid, bid)), "overs": int(r.overs), "balls": int(r.legal),
                     "econ": float(r.runs / r.legal * 6), "mean": float(r["mean"]), "shrunk": float(r.shrunk),
                     "lo": float(r.lo), "hi": float(r.hi), "lo90": float(r.lo90), "hi90": float(r.hi90), "p": float(r.p),
                     "verdict": r.verdict, "sig": bool(r.sig), "series": series[-60:]})
    league_econ = float(d.runs_bowler.sum() / d.legal.sum() * 6)
    return {"bowlers": rows, "tests": len(g), "passed_bh": int(sig.sum()), "level": level, "tau": float(np.sqrt(tau2)),
            "league_econ": league_econ, "min_balls": MIN_BALLS, "meaningful": MEANINGFUL,
            "summary": {k: int(v) for k, v in g.verdict.value_counts().items()}}


if __name__ == "__main__":
    out = run(C.load())
    C.write_json("h5_death_overs.json", out)
    print({k: v for k, v in out.items() if k != "bowlers"})
    for r in out["bowlers"][:8]:
        print(r["name"], r["overs"], round(r["econ"], 2), round(r["mean"], 2), round(r["shrunk"], 2), r["verdict"])
