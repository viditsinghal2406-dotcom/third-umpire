"""Counts for the Player x Situation explorer and head-to-head pages.

Everything the browser needs is a count table. Rates and intervals are computed in the page.
Row layout is documented in site/src/data.ts and must match.
"""
import json

import numpy as np
import pandas as pd

import common as C
import formats
import stats

BAT_COLS = ["phase", "style_group", "wkt_band", "context", "season_band"]
BOWL_COLS = ["phase", "batting_hand", "wkt_band", "context", "season_band"]
HANDS = ["RHB", "LHB", "unknown"]
MIN_BALLS = 30


def codes(df, col, levels):
    return df[col].map({v: i for i, v in enumerate(levels)}).fillna(len(levels) - 1).astype(int)


def batter_rows(f, keys):
    g = f.groupby(keys, sort=False).agg(balls=("faced", "sum"), runs=("runs_batter", "sum"),
                                         runs2=("r2", "sum"), outs=("out_b", "sum"), dots=("dot_batter", "sum"),
                                         bnd=("boundary", "sum")).reset_index()
    return g


def bowler_rows(f, keys):
    return f.groupby(keys, sort=False).agg(balls=("legal", "sum"), runs=("runs_bowler", "sum"),
                                            runs2=("rb2", "sum"), wkts=("bowler_wicket", "sum"),
                                            dots=("dot_bowler", "sum"), bnd=("boundary", "sum")).reset_index()


def encode(g, cols, levels):
    out = g.copy()
    for c, lv in zip(cols, levels):
        out[c] = codes(out, c, lv)
    return out


def main():
    b = C.load()
    b["r2"] = b["runs_batter"] ** 2
    b["rb2"] = b["runs_bowler"] ** 2
    b["out_b"] = b["batter_out"] & b["bowler_wicket"]
    fb = b[b.faced]  # balls the batter faced (wides excluded)
    names = pd.read_parquet(C.BUILD / "players.parquet")["name"]
    group_levels = C.GROUPS + ["unknown"]
    bat_levels = [C.PHASES, group_levels, C.WICKET_BANDS, C.CONTEXTS, C.SEASON_BANDS]
    bowl_levels = [C.PHASES, HANDS, C.WICKET_BANDS, C.CONTEXTS, C.SEASON_BANDS]

    bat_all = encode(batter_rows(fb, ["batter_id"] + BAT_COLS), BAT_COLS, bat_levels)
    bowl_all = encode(bowler_rows(b, ["bowler_id"] + BOWL_COLS), BOWL_COLS, bowl_levels)
    venues = sorted(b.venue.unique())
    vi = {v: i for i, v in enumerate(venues)}

    def venue_rows(f, who, fn):
        g = fn(f, [who, "venue", "season_band"])
        g["venue"] = g["venue"].map(vi)
        g["season_band"] = codes(g, "season_band", C.SEASON_BANDS)
        return g

    bat_v = venue_rows(fb, "batter_id", batter_rows)
    bowl_v = venue_rows(b, "bowler_id", bowler_rows)

    metric = ["balls", "runs", "runs2", "outs", "dots", "bnd"]
    metric_b = ["balls", "runs", "runs2", "wkts", "dots", "bnd"]
    players = {}
    for role, allg, vg, key, cols, met in [("bat", bat_all, bat_v, "batter_id", BAT_COLS, metric),
                                          ("bowl", bowl_all, bowl_v, "bowler_id", BOWL_COLS, metric_b)]:
        (C.OUT / ("batters" if role == "bat" else "bowlers")).mkdir(parents=True, exist_ok=True)
        tot = allg.groupby(key)["balls"].sum()
        for pid in tot[tot >= MIN_BALLS].index:
            rows = allg[allg[key] == pid][cols + met].astype(int).values.tolist()
            vrows = vg[vg[key] == pid][["venue", "season_band"] + met].astype(int).values.tolist()
            folder = "batters" if role == "bat" else "bowlers"
            C.write_json(f"{folder}/{pid}.json", {"r": rows, "v": vrows})
            players.setdefault(pid, {"id": pid, "name": names.get(pid, pid)})[role] = int(tot[pid])
    league_bat = allg_sum(bat_all, cols=BAT_COLS, met=metric)
    league_bowl = allg_sum(bowl_all, cols=BOWL_COLS, met=metric_b)
    lvb = bat_v.groupby(["venue", "season_band"])[metric].sum().reset_index().astype(int).values.tolist()
    lvw = bowl_v.groupby(["venue", "season_band"])[metric_b].sum().reset_index().astype(int).values.tolist()
    C.write_json("league.json", {"bat": league_bat, "bowl": league_bowl, "bat_v": lvb, "bowl_v": lvw})

    # coverage for this format: the style list is shared by all of them, the ball counts are not
    styles = b.groupby("bowler_id").size().rename("balls").reset_index()
    listed = pd.read_csv(C.DATA / "styles.csv", dtype=str)[["bowler_id", "style"]]
    styles = styles.merge(listed, on="bowler_id", how="left").fillna({"style": "unknown"})
    known = styles[styles["style"] != "unknown"]
    share = fb.runs_batter.clip(upper=6).value_counts(normalize=True)
    meta = {
        # order: runs, dismissals, boundaries, dots
        "deff": {"bat": design_effects(fb, "batter_id", ["runs_batter", "out_b", "boundary", "dot_batter"]),
                 "bowl": design_effects(b[b.legal], "bowler_id", ["runs_bowler", "bowler_wicket", "boundary", "dot_bowler"])},
        "run_dist": [[int(k), round(float(v), 5)] for k, v in share.sort_index().items()],
        "dims": {"phase": C.PHASES, "style": group_levels, "hand": HANDS, "wickets": C.WICKET_BANDS,
                 "context": C.CONTEXTS, "seasons": C.SEASON_BANDS, "venues": venues},
        "players": sorted(players.values(), key=lambda p: -(p.get("bat", 0) + p.get("bowl", 0))),
        "coverage": {"bowlers": int(len(styles)), "bowlers_known": int(len(known)),
                     "balls_share_known": float(known.balls.sum() / styles.balls.sum())},
        "format": formats.NAME, "label": formats.F["label"], "cases": formats.F["cases"],
        "first_date": str(b.date.min()), "matches": int(b.match_id.nunique()), "balls": int(len(b)),
        "last_date": str(b.date.max()), "min_balls": MIN_BALLS,
    }
    C.write_json("meta.json", meta)
    pairs(b, names)
    print(len(players), "players", len(meta["players"]))


def design_effects(f, who, cols):
    """How much wider a range should be because balls come in innings bunches: median over heavy players
    of (innings-clustered variance / independent-ball variance), never below 1."""
    out = []
    heavy = f.groupby(who).size()
    f = f[f[who].isin(heavy[heavy >= 1000].index)]
    for col in cols:
        inn = f.groupby([who, "match_id"])[col].agg(["sum", "size"]).reset_index()
        rate = f.groupby(who)[col].mean()
        inn["u"] = (inn["sum"] - inn[who].map(rate) * inn["size"]) ** 2
        clustered = inn.groupby(who).u.sum() / heavy[rate.index] ** 2
        independent = f.groupby(who)[col].var() / heavy[rate.index]
        out.append(round(float(max(1.0, (clustered / independent).median())), 3))
    return out


def allg_sum(g, cols, met):
    return g.groupby(cols)[met].sum().reset_index().astype(int).values.tolist()


def pairs(b, names):
    """Batter-vs-bowler pairs with shrinkage toward what each player's overall rate would suggest."""
    fb = b[b.faced].copy()
    fb["out_b"] = fb["batter_out"] & fb["bowler_wicket"]
    league = fb.out_b.mean()
    bat_rate = fb.groupby("batter_id").out_b.mean()
    bowl_rate = fb.groupby("bowler_id").out_b.mean()
    g = fb.groupby(["batter_id", "bowler_id"]).agg(balls=("faced", "sum"), runs=("runs_batter", "sum"),
                                                   outs=("out_b", "sum"), dots=("dot_batter", "sum"),
                                                   bnd=("boundary", "sum")).reset_index()
    g = g[g.balls >= 6].copy()
    # expected rate: log-additive combination of the two players' overall dismissal rates
    g["exp"] = (g.batter_id.map(bat_rate) * g.bowler_id.map(bowl_rate) / league).clip(1e-4, 0.5)
    big = g[g.balls >= 12]
    kappa = stats.fit_concentration(big.outs.values, big.balls.values, big.exp.values)
    post = [stats.beta_posterior(o, n, e, kappa, 0.90) for o, n, e in zip(g.outs, g.balls, g.exp)]
    g["shrunk"], g["lo"], g["hi"] = zip(*post)
    ids = sorted(set(g.batter_id) | set(g.bowler_id))
    ix = {p: i for i, p in enumerate(ids)}
    rows = [[ix[r.batter_id], ix[r.bowler_id], int(r.balls), int(r.runs), int(r.outs), int(r.dots), int(r.bnd),
             round(r.exp, 5), round(r.shrunk, 5), round(r.lo, 5), round(r.hi, 5)] for r in g.itertuples()]
    C.write_json("pairs.json", {"ids": ids, "names": [names.get(i, i) for i in ids], "kappa": kappa,
                                "rows": rows, "league_rate": league})
    print("pairs", len(rows), "kappa", round(kappa))


if __name__ == "__main__":
    main()
