"""H4: does a run of dot balls raise the chance of a wicket on the next ball?

Streak = consecutive deliveries just before this one (any batter, any bowler, same innings) that went for no runs.
Outcome = a bowler-credited wicket on this delivery. Run-outs, retirements and obstructing the field are
dropped, because they are not the bowler's doing. Logistic regression, standard errors clustered by match.
Controls: over, wickets down, balls the batter has already faced (new batters get out more and score slower),
bowler style, innings, batter and bowler quality (shrunk, leave-match-out) and venue-season scoring level.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import formats  # noqa: E402
import stats  # noqa: E402

BINS = formats.F["dot_bins"]
TOP = BINS[-1][0]
PER_MAX = formats.F["per_max"]  # longest run of dots shown one by one
TREND_CAP = formats.F["trend_cap"]
MEANINGFUL = np.log(1.15)
MIN_N = 5000


def streak_before(runs_total, innings_key):
    """Consecutive zero-run deliveries immediately before each delivery, reset at the start of an innings."""
    z = (np.asarray(runs_total) == 0).astype(int)
    out = np.zeros(len(z), int)
    key = np.asarray(innings_key)
    run = 0
    for i in range(len(z)):
        if i == 0 or key[i] != key[i - 1]:
            run = 0
        out[i] = run
        run = run + 1 if z[i] else 0
    return out


def shrunk_quality(outs, balls, total_outs, total_balls, prior_rate, prior_n=300):
    """Leave-match-out rate shrunk toward the league: (outs_elsewhere + prior_rate*prior_n)/(balls_elsewhere + prior_n)."""
    return (total_outs - outs + prior_rate * prior_n) / (total_balls - balls + prior_n)


def prepare(b):
    f = b[b.faced].copy()
    bad = f.is_dismissal & ~f.bowler_wicket
    f = f[~bad].reset_index(drop=True)
    f["y"] = f.bowler_wicket.astype(int)
    key = (f.match_id + "-" + f.innings.astype(str)).values
    f["streak"] = streak_before(f.runs_total.values, key)
    league = f.y.mean()
    for who, col in (("batter", "batter_id"), ("bowler", "bowler_id")):
        tot = f.groupby(col).agg(o=("y", "sum"), n=("y", "size"))
        mt = f.groupby([col, "match_id"]).agg(o=("y", "sum"), n=("y", "size")).reset_index()
        mt = mt.join(tot, on=col, rsuffix="_t")
        mt["q"] = shrunk_quality(mt.o, mt.n, mt.o_t, mt.n_t, league)
        f = f.merge(mt[[col, "match_id", "q"]].rename(columns={"q": f"{who}_q"}), on=[col, "match_id"], how="left")
    vs = f.groupby(["venue", "season"]).runs_total.agg(["sum", "size"])
    mv = f.groupby(["venue", "season", "match_id"]).runs_total.agg(["sum", "size"]).reset_index().join(vs, on=["venue", "season"], rsuffix="_t")
    mv["vs_rpb"] = (mv["sum_t"] - mv["sum"]) / (mv["size_t"] - mv["size"]).clip(lower=1)
    f = f.merge(mv[["venue", "season", "match_id", "vs_rpb"]], on=["venue", "season", "match_id"], how="left")
    f["vs_rpb"] = f.vs_rpb.fillna(f.vs_rpb.mean())
    if not formats.LIMITED:
        # pitch and attack on the day: scoring and wicket rates in the rest of the same innings
        f["block10"] = f.over // 10
        for col, src in (("day_rpb", "runs_total"), ("day_wkt", "y")):
            inn = f.groupby(["match_id", "innings"])[src].agg(["sum", "size"])
            own = f.groupby(["match_id", "innings", "block10"])[src].agg(["sum", "size"])
            j = own.join(inn, rsuffix="_t")
            rest = (j["sum_t"] - j["sum"]) / (j["size_t"] - j["size"]).where(j["size_t"] > j["size"])
            f = f.join(rest.rename(col), on=["match_id", "innings", "block10"])
            f[col] = f[col].fillna(f[src].mean())
    return f


def design(f, streak_cols):
    X = pd.DataFrame(index=f.index)
    large = len(f) > stats.LARGE
    for c in streak_cols:
        X[c] = f[c]
    X["wickets_down"] = f.wickets_down
    X["bf_log"] = np.log1p(f.batter_faced_before)
    X["bf_new"] = (f.batter_faced_before < 6).astype(int)
    X["batter_q"] = f.batter_q * 100
    X["bowler_q"] = f.bowler_q * 100
    X["vs_rpb"] = f.vs_rpb
    if not formats.LIMITED:
        X["day_rpb"] = f.day_rpb
        X["day_wkt"] = f.day_wkt * 100
    if formats.LIMITED:
        X["second_innings"] = (f.innings == 2).astype(int)
        overs = f.over
    else:
        X = X.join(pd.get_dummies(f.innings.clip(upper=4), prefix="inn", drop_first=True, dtype=np.int8))
        overs = (f.over // 10).clip(upper=16)  # blocks of ten overs
    X = X.join(pd.get_dummies(overs, prefix="over", drop_first=True, dtype=np.int8))
    X = X.join(pd.get_dummies(f.style_group, prefix="sty", drop_first=True, dtype=np.int8))
    return sm.add_constant(X.astype(np.float32 if large else float))


def fit(f, streak_cols, groups, drop=()):
    X = design(f, streak_cols).drop(columns=list(drop))
    if len(f) > stats.LARGE:  # the library copies the table several times over, more memory than a laptop has
        return stats.light_logit(f.y.values, X, groups)
    return sm.GLM(f.y, X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups})


def streak_effect(y, streak, covars, groups):
    """log odds ratio (6+ dots vs none) from the logistic model. Used by the calibration test too."""
    X = sm.add_constant(np.column_stack([(streak >= 6).astype(float), covars]))
    m = sm.GLM(y, X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": groups})
    lo, hi = m.conf_int()[1]
    return m.params[1], lo, hi, m.pvalues[1]


def run(b):
    f = prepare(b)
    groups = pd.factorize(f.match_id)[0]
    for name, lo_, hi_ in BINS[1:]:
        f["s_" + name] = ((f.streak >= lo_) & (f.streak <= hi_)).astype(np.int8)
    cols = ["s_" + n for n, _, _ in BINS[1:]]
    m = fit(f, cols, groups)
    ci = m.conf_int()
    bins = [{"bin": "0", "n": int((f.streak == 0).sum()), "raw_rate": float(f.y[f.streak == 0].mean()), "or": 1.0, "lo": 1.0, "hi": 1.0}]
    for name, lo_, hi_ in BINS[1:]:
        c = "s_" + name
        sel = (f.streak >= lo_) & (f.streak <= hi_)
        bins.append({"bin": name, "n": int(sel.sum()), "wickets": int(f.y[sel].sum()), "raw_rate": float(f.y[sel].mean()),
                     "or": float(np.exp(m.params[c])), "lo": float(np.exp(ci.loc[c, 0])), "hi": float(np.exp(ci.loc[c, 1])),
                     "p": float(m.pvalues[c])})
    lengths = range(1, PER_MAX + 1)
    for d in lengths:
        f[f"d{d}"] = (f.streak == d).astype(np.int8) if d < PER_MAX else (f.streak >= PER_MAX).astype(np.int8)
    m2 = fit(f, [f"d{d}" for d in lengths], groups)
    ci2 = m2.conf_int()
    per = [{"streak": d, "n": int((f.streak == d).sum() if d < PER_MAX else (f.streak >= PER_MAX).sum()),
            "or": float(np.exp(m2.params[f"d{d}"])), "lo": float(np.exp(ci2.loc[f"d{d}", 0])), "hi": float(np.exp(ci2.loc[f"d{d}", 1]))}
           for d in lengths]
    f["streak_capped"] = f.streak.clip(upper=TREND_CAP)
    m3 = fit(f, ["streak_capped"], groups)
    trend = {"or_per_dot": float(np.exp(m3.params["streak_capped"])), "lo": float(np.exp(m3.conf_int().loc["streak_capped", 0])),
             "hi": float(np.exp(m3.conf_int().loc["streak_capped", 1])), "p": float(m3.pvalues["streak_capped"])}
    top = bins[-1]
    est, lo, hi = np.log(top["or"]), np.log(top["lo"]), np.log(top["hi"])
    v = stats.case_verdict(est, lo, hi, top["n"], MIN_N / 10, MEANINGFUL, bool(top["p"] < 0.05))
    # sensitivity: leave out the batter-balls-faced control to show how much of the 'pressure' it explains
    m0 = fit(f, cols, groups, drop=["bf_log", "bf_new"])
    return {"n": int(len(f)), "wickets": int(f.y.sum()), "base_rate": float(f.y.mean()), "bins": bins, "per_streak": per,
            "trend": trend, "verdict": v, "or_6plus_without_batter_control": float(np.exp(m0.params["s_" + TOP])), "top": TOP,
            "meaningful_or": float(np.exp(MEANINGFUL))}


if __name__ == "__main__":
    out = run(C.load())
    C.write_json("h4_dot_pressure.json", out)
    print(out["n"], out["bins"], out["trend"], out["verdict"], out["or_6plus_without_batter_control"])
