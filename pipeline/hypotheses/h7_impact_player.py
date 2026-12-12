"""H7: did scoring rise beyond its existing trend after the Impact Player rule (2023)?

Season-level means of first-innings and second-innings scores for 2008-2022 are fitted with a straight
trend plus the share of that season's matches played outside India. The fit is used to predict 2023-2026.
The excess is judged against how much seasons wobble around their own trend, not against ball-level noise.
Three baselines are shown (linear, quadratic, flat last-five-seasons) because the answer depends on the choice.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import stats  # noqa: E402

RULE_YEAR = 2023
MEANINGFUL_RUNS = 5.0


def season_table(b, matches, innings):
    inn = innings.merge(matches[["match_id", "season", "host"]], on="match_id")
    inn = inn[inn.legal_balls >= 60]  # leave out heavily shortened or abandoned innings
    t = inn.groupby(["season", "innings"]).runs.mean().unstack()
    t.columns = ["first", "second"]
    t["away_share"] = matches.assign(away=matches.host != "India").groupby("season").away.mean()
    sixes = b.groupby("season").six.sum() / b.groupby("season").match_id.nunique()
    t["sixes_per_match"] = sixes
    t["matches"] = b.groupby("season").match_id.nunique()
    return t.reset_index()


def excess(t, col, baseline="linear"):
    pre, post = t[t.season < RULE_YEAR], t[t.season >= RULE_YEAR]
    if baseline == "flat":
        last = pre.tail(5)[col]
        mean, sd = last.mean(), last.std(ddof=1)
        e = post[col].mean() - mean
        se = sd * np.sqrt(1 / len(post) + 1 / len(last))
        df = len(last) - 1
        pred = np.full(len(post), mean)
        return e, se, df, pred, np.full(len(t), np.nan)
    def X(d):
        cols = [np.ones(len(d)), d.season - 2015, d.away_share]
        if baseline == "quadratic":
            cols.append((d.season - 2015) ** 2)
        return np.column_stack(cols)
    m = sm.OLS(pre[col].values, X(pre)).fit()
    xb = X(post).mean(axis=0)
    pred = m.predict(X(post))
    e = post[col].mean() - xb @ m.params
    se = np.sqrt(m.scale * (1 / len(post) + xb @ m.cov_params() @ xb / m.scale))
    return e, se, int(m.df_resid), pred, m.predict(X(t))


def run(b, matches, innings):
    t = season_table(b, matches, innings)
    out = {"seasons": t.round(3).to_dict(orient="records"), "rule_year": RULE_YEAR, "baselines": {}}
    for col, label in [("first", "first-innings score"), ("second", "second-innings score"), ("sixes_per_match", "sixes per match")]:
        meaningful = MEANINGFUL_RUNS if col != "sixes_per_match" else 3.0
        out["baselines"][col] = {}
        for base in ("linear", "quadratic", "flat"):
            e, se, df, pred, fitted = excess(t, col, base)
            tcrit = sps.t.ppf(0.975, df)
            lo, hi = e - tcrit * se, e + tcrit * se
            p = 2 * sps.t.sf(abs(e / se), df)
            out["baselines"][col][base] = {"excess": float(e), "lo": float(lo), "hi": float(hi), "p": float(p), "df": df,
                                           "pred": [float(x) for x in pred], "fitted": [None if np.isnan(x) else float(x) for x in fitted],
                                           "verdict": stats.verdict(e, lo, hi, 4, 4, meaningful, bool(p < 0.05))}
        out["baselines"][col]["label"] = label
        out["baselines"][col]["meaningful"] = meaningful
    out["post_matches"] = int(t[t.season >= RULE_YEAR].matches.sum())
    return out


if __name__ == "__main__":
    b = C.load()
    matches = pd.read_parquet(C.BUILD / "matches.parquet")
    innings = pd.read_parquet(C.BUILD / "innings.parquet")
    out = run(b, matches, innings)
    C.write_json("h7_impact_player.json", out)
    for c in ("first", "second", "sixes_per_match"):
        for k in ("linear", "quadratic", "flat"):
            r = out["baselines"][c][k]
            print(c, k, round(r["excess"], 1), round(r["lo"], 1), round(r["hi"], 1), round(r["p"], 3), r["verdict"])
