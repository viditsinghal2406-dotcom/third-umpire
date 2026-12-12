"""H1: is a batter dismissed more (or scoring less) against a bowling style than the situations he faced predict?

Dismissals. For each batter, expected dismissals E_g against style g come from league rates by
(style, phase, batter balls-faced band), leave-one-batter-out. Given his total dismissals D, dismissals
against g are Binomial(D, p_g) with p_g = E_g / sum(E) if styles make no difference to him.
Gate: exact binomial p, Benjamini-Hochberg across batters x styles. Interval: Clopper-Pearson on the
share, at the BH-adjusted level, expressed as an odds ratio against expectation.
The empirical-Bayes posterior (beta-binomial, one concentration per style) is shown as the shrunk estimate only.

Scoring. Same expectation for runs per ball; log ratio of (runs / expected) against his other styles, with
variance from an innings-level ratio-estimator linearisation; normal-normal EB per style for the shrunk value.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import formats  # noqa: E402
import stats  # noqa: E402

MIN_D = 15           # dismissals the batter must have (conditioned on, so not a selection on outcome of one style)
MIN_BALLS = 300      # career balls faced against known styles
MIN_STYLE_BALLS = 60  # below this a verdict is "not enough balls to say"
# outside the IPL, sixty balls can mean a single expected dismissal, so the gate is on expected dismissals instead
MIN_EXPECTED = formats.F.get("matchup_min_expected")
MEANINGFUL = np.log(1.5)
Q = 0.10


def prepare(b):
    f = b[b.faced & (b.style_group != "unknown")].copy()
    f["out"] = (f.batter_out & f.bowler_wicket).astype(int)
    f["bf_band"] = pd.cut(f.batter_faced_before, formats.F["bf_edges"], labels=formats.F["bf_labels"]).astype(str)
    f["cell"] = f.style_group + "|" + f.phase + "|" + f.bf_band
    if formats.NAME != "ipl":  # pitches differ by part of the world and wear as a match goes on
        f["cell"] += "|" + f.region + "|" + (f.innings > (1 if formats.LIMITED else 2)).astype(str)
    f["match_inn"] = f.match_id + "-" + f.innings.astype(str)
    return f


def expectations(f):
    """Leave-one-batter-out league rates per cell, applied to each batter's balls."""
    tot = f.groupby("cell").agg(n=("out", "size"), o=("out", "sum"), r=("runs_batter", "sum"))
    own = f.groupby(["batter_id", "cell", "style_group"]).agg(n=("out", "size"), o=("out", "sum"),
                                                                r=("runs_batter", "sum")).reset_index()
    own = own.join(tot, on="cell", rsuffix="_t")
    n_ex = own.n_t - own.n
    own["rate_out"] = np.where(n_ex > 0, (own.o_t - own.o) / n_ex.where(n_ex > 0), np.nan)
    own["rate_run"] = np.where(n_ex > 0, (own.r_t - own.r) / n_ex.where(n_ex > 0), np.nan)
    own = own.dropna(subset=["rate_out"])
    own["E_out"] = own.n * own.rate_out
    own["E_run"] = own.n * own.rate_run
    return own


def dismissal_table(own):
    g = own.groupby(["batter_id", "style_group"]).agg(balls=("n", "sum"), d=("o", "sum"), E=("E_out", "sum")).reset_index()
    tot = g.groupby("batter_id").agg(D=("d", "sum"), ET=("E", "sum"), BT=("balls", "sum"))
    g = g.join(tot, on="batter_id")
    g = g[(g.D >= MIN_D) & (g.BT >= MIN_BALLS)].copy()
    # a batter who never met some style still gets a row (d=0, E=0) only if he faced it; unseen styles are skipped
    g["p"] = (g.E / g.ET).clip(1e-6, 1 - 1e-6)
    g["pval"] = [sps.binomtest(int(d), int(D), p).pvalue for d, D, p in zip(g.d, g.D, g.p)]
    return g


def odds_ratio(theta, p):
    theta = np.clip(theta, 1e-9, 1 - 1e-9)
    return np.log(theta / (1 - theta)) - np.log(p / (1 - p))


def finish_dismissals(g):
    n, need = (g.E, MIN_EXPECTED) if MIN_EXPECTED else (g.balls, MIN_STYLE_BALLS)
    ok = (n >= need).values
    sig = np.zeros(len(g), bool)
    sig[ok] = stats.benjamini_hochberg(g.pval.values[ok], Q)
    level = stats.fcr_level(int(ok.sum()), int(sig.sum()), Q)
    g["sig"] = sig
    def cp(level_):
        a = (1 - level_) / 2
        lo = [0.0 if d == 0 else sps.beta.ppf(a, d, D - d + 1) for d, D in zip(g.d, g.D)]
        hi = [1.0 if d == D else sps.beta.ppf(1 - a, d + 1, D - d) for d, D in zip(g.d, g.D)]
        return np.array(lo), np.array(hi)

    lo_t, hi_t = cp(level)
    lo90, hi90 = cp(0.90)
    g["lor_lo90"] = np.clip(odds_ratio(lo90, g.p), -6, 6)
    g["lor_hi90"] = np.clip(odds_ratio(hi90, g.p), -6, 6)
    g["lor"] = np.clip(odds_ratio(g.d / g.D, g.p), -6, 6)
    g["lor_lo"] = np.clip(odds_ratio(np.array(lo_t), g.p), -6, 6)
    g["lor_hi"] = np.clip(odds_ratio(np.array(hi_t), g.p), -6, 6)
    kappas, shrunk = {}, np.zeros(len(g))
    for s, grp in g.groupby("style_group"):
        k = stats.fit_concentration(grp.d.values, grp.D.values, grp.p.values)
        kappas[s] = k
        post = [stats.beta_posterior(d, D, p, k)[0] for d, D, p in zip(grp.d, grp.D, grp.p)]
        shrunk[g.index.get_indexer(grp.index)] = odds_ratio(np.array(post), grp.p.values)
    g["lor_shrunk"] = np.clip(shrunk, -6, 6)
    g["verdict"] = [stats.case_verdict(r.lor, r.lor_lo, r.lor_hi, r.E if MIN_EXPECTED else r.balls, MIN_EXPECTED or MIN_STYLE_BALLS, MEANINGFUL, r.sig)
                    for r in g.itertuples()]
    return g, kappas, level


def scoring_table(f, own, keep):
    """log( (runs/expected vs style g) / (runs/expected vs other styles) ), with innings-clustered variance."""
    ex = own.set_index(["batter_id", "cell"])["E_run"]
    f = f.join(ex, on=["batter_id", "cell"])
    f = f.dropna(subset=["E_run"])
    f = f[f.batter_id.isin(keep)]
    # E_run is a cell total; spread it over the balls in the cell so ball-level sums work
    f["E_ball"] = f.E_run / f.groupby(["batter_id", "cell"])["out"].transform("size")
    rows = []
    for s in C.GROUPS:
        inn = f.assign(Rg=np.where(f.style_group == s, f.runs_batter, 0), Eg=np.where(f.style_group == s, f.E_ball, 0.0)) \
               .groupby(["batter_id", "match_inn"]).agg(Rg=("Rg", "sum"), Eg=("Eg", "sum"), R=("runs_batter", "sum"),
                                                        E=("E_ball", "sum"), nb=("out", "size"),
                                                        ng=("style_group", lambda x: (x == s).sum())).reset_index()
        inn["Rr"], inn["Er"] = inn.R - inn.Rg, inn.E - inn.Eg
        tot = inn.groupby("batter_id")[["Rg", "Eg", "Rr", "Er", "ng"]].sum()
        tot = tot[(tot.Eg > 0) & (tot.Er > 0) & (tot.Rg > 0) & (tot.Rr > 0)]
        inn = inn.join(tot[["Rg", "Eg", "Rr", "Er"]].rename(columns=lambda c: c + "_t"), on="batter_id", how="inner")
        rho_g, rho_r = inn.Rg_t / inn.Eg_t, inn.Rr_t / inn.Er_t
        inn["ug"] = ((inn.Rg - rho_g * inn.Eg) / inn.Eg_t) ** 2
        inn["ur"] = ((inn.Rr - rho_r * inn.Er) / inn.Er_t) ** 2
        var = inn.groupby("batter_id")[["ug", "ur"]].sum()
        out = tot.join(var)
        out["y"] = np.log(out.Rg / out.Eg) - np.log(out.Rr / out.Er)
        rg, rr = out.Rg / out.Eg, out.Rr / out.Er
        out["v"] = out.ug / rg ** 2 + out.ur / rr ** 2
        k = inn.assign(kg=inn.ng > 0, kr=inn.nb > inn.ng).groupby("batter_id")[["kg", "kr"]].sum()
        out["dof"] = (k.min(axis=1) - 1).clip(lower=1)  # innings, not balls, are the independent units
        out["style_group"] = s
        out = out.reset_index().rename(columns={"ng": "balls"})
        rows.append(out[["batter_id", "style_group", "balls", "y", "v", "dof"]])
    t = pd.concat(rows, ignore_index=True)
    t["pval"] = 2 * sps.t.sf(np.abs(t.y) / np.sqrt(t.v), t.dof)
    ok = (t.balls >= MIN_STYLE_BALLS).values
    sig = np.zeros(len(t), bool)
    sig[ok] = stats.benjamini_hochberg(t.pval.values[ok], Q)
    level = stats.fcr_level(int(ok.sum()), int(sig.sum()), Q)
    z = sps.t.ppf(0.5 + level / 2, t.dof)
    z90 = sps.t.ppf(0.95, t.dof)
    t["lo90"], t["hi90"] = t.y - z90 * np.sqrt(t.v), t.y + z90 * np.sqrt(t.v)
    t["sig"], t["lo"], t["hi"] = sig, t.y - z * np.sqrt(t.v), t.y + z * np.sqrt(t.v)
    t["shrunk"] = 0.0
    for s, grp in t.groupby("style_group"):
        _, sh, _, _ = stats.normal_eb(grp.y.values, grp.v.values)
        t.loc[grp.index, "shrunk"] = sh
    t["verdict"] = [stats.verdict(r.y, r.lo, r.hi, r.balls, MIN_STYLE_BALLS, np.log(1.15), r.sig) for r in t.itertuples()]
    return t, level


def run(b, names):
    f = prepare(b)
    own = expectations(f)
    g, kappas, level_d = finish_dismissals(dismissal_table(own))
    t, level_s = scoring_table(f, own, set(g.batter_id))
    unknown_share = (b[b.faced].groupby("batter_id").style_group.apply(lambda x: (x == "unknown").mean()))
    sc = t.set_index(["batter_id", "style_group"])
    batters = {}
    for r in g.itertuples():
        e = batters.setdefault(r.batter_id, {"name": names.get(r.batter_id, r.batter_id), "D": int(r.D),
                                              "unknown_share": round(float(unknown_share.get(r.batter_id, 0)), 3),
                                              "styles": {}})
        row = {"balls": int(r.balls), "d": int(r.d), "exp": round(r.E, 2), "or": r.lor, "lo": r.lor_lo, "hi": r.lor_hi,
               "lo90": r.lor_lo90, "hi90": r.lor_hi90, "shrunk": r.lor_shrunk, "p": r.pval, "v": r.verdict, "sig": bool(r.sig)}
        if (r.batter_id, r.style_group) in sc.index:
            s = sc.loc[(r.batter_id, r.style_group)]
            row.update({"sr": s.y, "sr_lo": s.lo, "sr_hi": s.hi, "sr_lo90": s.lo90, "sr_hi90": s.hi90, "sr_shrunk": s.shrunk, "sr_v": s.verdict})
        e["styles"][r.style_group] = row
    summary = {k: int(v) for k, v in g.verdict.value_counts().items()}
    summary_sr = {k: int(v) for k, v in t.verdict.value_counts().items()}
    return {"batters": batters, "kappa": kappas, "level_d": level_d, "level_s": level_s, "tests": len(g), "testable": int(((g.E >= MIN_EXPECTED) if MIN_EXPECTED else (g.balls >= MIN_STYLE_BALLS)).sum()),
            "min_expected": MIN_EXPECTED,
            "summary": summary, "summary_scoring": summary_sr, "groups": C.GROUPS,
            "min_d": MIN_D, "min_balls": MIN_BALLS, "min_style_balls": MIN_STYLE_BALLS,
            "kappa_at_cap": [s for s, k in kappas.items() if k > 1e6]}


if __name__ == "__main__":
    b = C.load()
    names = pd.read_parquet(C.BUILD / "players.parquet")["name"]
    out = run(b, names)
    C.write_json("h1_matchups.json", out)
    print({k: out[k] for k in ("tests", "summary", "summary_scoring", "kappa", "level_d", "level_s")})
