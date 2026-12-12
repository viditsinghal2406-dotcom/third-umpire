"""Put each claim that is about a player to every player with enough balls.

Reads the case-file results for bowling styles, death overs and chasing, and runs a per-player version of the
boundary test. Anyone can be looked up, so every test is corrected across all the players it was run on.
Effects are oriented so that positive means "the claim holds for this player". For the nineties and dot balls
no player has faced enough deliveries to test, so only the record is written out.
"""
import json
import sys
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "hypotheses"))
import common as C  # noqa: E402
import stats  # noqa: E402
import h1_matchups as H1  # noqa: E402
import h2_nineties as H2  # noqa: E402
import h3_boundary_clustering as H3  # noqa: E402
import h4_dot_pressure as H4  # noqa: E402
import h6_chasing as H6  # noqa: E402

Q = 0.10
MEAN = {"matchup_out": np.log(1.5), "matchup_sr": np.log(1.15), "boundary": 0.02, "death": 0.5, "chase": np.log(1.15)}
MIN_DEATH_BALLS = 150
MIN_90S = 60  # balls in the nineties one batter would need; the same bar as for one bowling style
BOUNDARY_MIN_PAIRS = 20


def r4(x):
    return round(float(x), 4)


def test(est, lo, hi, meaningful, sig, **extra):
    """One measure for one player, already oriented towards the claim."""
    return {"v": stats.claim_verdict(est, lo, hi, meaningful, sig), "opp": bool(sig and hi < 0),
            "est": r4(est), "lo": r4(lo), "hi": r4(hi), **extra}


def gate(p, q=Q):
    """BH decision and the matching FCR interval level for one family of tests."""
    sig = stats.benjamini_hochberg(np.asarray(p), q)
    return sig, stats.fcr_level(len(sig), int(sig.sum()), q)


# ---- one boundary brings another ----

def boundaries(f, reps=5000, seed=17):
    labels = f.boundary.values.astype(int)
    nxt = H3.pair_index(f.batter_id.values, f.over_key.values)
    blocks = pd.factorize(f.block.values)[0]
    bid, ids = pd.factorize(f.batter_id.values[nxt])
    obs, null, _ = H3.permutation_test(labels, nxt, blocks, reps, np.random.default_rng(seed), by=bid, n_by=len(ids))
    _, n1, n0 = H3.diff_stat(labels, nxt, by=bid, n_by=len(ids))
    balls = f.groupby("batter_id").size()
    mean, sd = null.mean(axis=0), null.std(axis=0)
    ok = np.array([balls[x] >= H3.MIN_BALLS for x in ids]) & (n1 >= BOUNDARY_MIN_PAIRS) & (n0 >= BOUNDARY_MIN_PAIRS) & (sd > 0)
    excess = obs - mean
    # two-sided around the player's own shuffled mean, which is not zero
    pv = (1 + (np.abs(null - mean) >= np.abs(excess)).sum(axis=0)) / (1 + reps)
    sig, level = gate(pv[ok])
    z = sps.norm.ppf(0.5 + level / 2)
    res = {}
    for i, s in zip(np.flatnonzero(ok), sig):
        res[ids[i]] = test(excess[i], excess[i] - z * sd[i], excess[i] + z * sd[i], MEAN["boundary"], bool(s), p=r4(pv[i]),
                           after=int(n1[i]), gap=r4(obs[i]), usual=r4(mean[i]))
    pairs = {ids[i]: int(n1[i]) for i in range(len(ids))}
    return res, pairs, {k: int(v) for k, v in balls.items()}


# ---- nineties and dot balls: no player has faced enough to test, so only the record is kept ----

def nineties_records(b):
    """Per batter: [balls, outs, runs] faced while on 90-99, and the same while on 70-89."""
    f = H2.prepare(b)
    out = {}
    for key, mask in (("in90", f.band == 90), ("before", f.band.isin([70, 80]))):
        g = f[mask].groupby("batter_id").agg(n=("out", "size"), o=("out", "sum"), r=("runs_batter", "sum"))
        for pid, r in g.iterrows():
            out.setdefault(pid, {})[key] = [int(r.n), int(r.o), int(r.r)]
    return out


def dot_records(f, who):
    """Per player: [balls, wickets] straight after six or more dots, and over all balls."""
    g = f.assign(n6=(f.streak >= 6).astype(int), w6=f.y.where(f.streak >= 6, 0)).groupby(who).agg(
        n6=("n6", "sum"), w6=("w6", "sum"), n=("y", "size"), w=("y", "sum"))
    return {pid: {"after": [int(r.n6), int(r.w6)], "all": [int(r.n), int(r.w)]} for pid, r in g.iterrows()}


# ---- results already computed for the case files ----

def from_interval(est, lo, hi, passed, meaningful, **extra):
    """Re-orient a case-file row. `passed` means its own verdict was 'strong' or 'some'."""
    return test(est, lo, hi, meaningful, passed, **extra)


def passed(v):
    return v in ("strong", "some")


def full_names():
    """Names as the Wikipedia article titles give them, so that a search for a first name works."""
    out = {}
    for file, key in (("styles.csv", "bowler_id"), ("batters.csv", "batter_id")):
        src = pd.read_csv(C.DATA / file, dtype=str)
        if "source_url" not in src:
            continue
        src = src.dropna(subset=["source_url"])
        src = src[src.source_url.str.contains("wikipedia.org/wiki/")]
        for pid, url in zip(src[key], src.source_url):
            out[pid] = unquote(url.rsplit("/", 1)[-1]).replace("_", " ").split(" (")[0]
    return out


def read(name):
    return json.loads((C.OUT / name).read_text(encoding="utf8"))


def build(b):
    players = {}

    def put(pid, case, value):
        players.setdefault(pid, {})[case] = value

    faced = b[b.faced]
    batter_ids = sorted(set(faced.batter_id))
    bowler_ids = sorted(set(b.bowler_id))

    # 1. bowling styles
    h1 = read("h1_matchups.json")["batters"]
    f1 = H1.prepare(b)
    have = f1.groupby("batter_id").agg(balls=("out", "size"), D=("out", "sum"))
    for pid in batter_ids:
        styles = {}
        mine = h1.get(pid, {}).get("styles", {})
        total = sum(r["exp"] for r in mine.values())
        for s, r in mine.items():
            row = {"balls": r["balls"], "d": r["d"], "exp": round(h1[pid]["D"] * r["exp"] / total, 2)}
            if r["balls"] >= H1.MIN_STYLE_BALLS:
                row["out"] = from_interval(r["or"], r["lo"], r["hi"], passed(r["v"]), MEAN["matchup_out"])
                if "sr" in r:
                    row["sr"] = from_interval(-r["sr"], -r["sr_hi"], -r["sr_lo"], passed(r["sr_v"]), MEAN["matchup_sr"])
            styles[s] = row
        n = have.loc[pid] if pid in have.index else None
        put(pid, "1", {"styles": styles, "balls": 0 if n is None else int(n.balls), "D": 0 if n is None else int(n.D)})

    # 2. nineties
    nine = nineties_records(b)
    for pid in batter_ids:
        put(pid, "2", nine.get(pid, {}))

    # 3. boundaries
    res, pairs, balls = boundaries(H3.prepare(b))
    for pid in batter_ids:
        put(pid, "3", {"balls": balls.get(pid, 0), "after": pairs.get(pid, 0), "rate": res.get(pid)})

    # 4. dot balls, for the batter facing them and the bowler at the other end
    fd = H4.prepare(b)
    for who, key in (("batter_id", "bat"), ("bowler_id", "bowl")):
        for pid, rec in dot_records(fd, who).items():
            players.setdefault(pid, {}).setdefault("4", {})[key] = rec

    # 5. death overs
    h5 = {r["id"]: r for r in read("h5_death_overs.json")["bowlers"]}
    death = b[b.over >= 15]
    over = death.groupby(["bowler_id", "match_id", "innings", "over"]).legal.sum()
    death_balls = over[over >= 4].groupby("bowler_id").sum()
    for pid in bowler_ids:
        r = h5.get(pid)
        t = None if r is None else from_interval(-r["mean"], -r["hi"], -r["lo"], passed(r["verdict"]), MEAN["death"],
                                                 econ=r4(r["econ"]), overs=r["overs"])
        put(pid, "5", {"balls": int(death_balls.get(pid, 0)), "runs": t})

    # 6. chasing
    h6 = {r["id"]: r for r in read("h6_chasing.json")["batters"]}
    f6 = H6.prepare(b)
    need = f6[f6.gap >= 2].groupby("batter_id").size()
    easy = f6[f6.gap < 0].groupby("batter_id").size()
    for pid in batter_ids:
        r = h6.get(pid)
        t = None if r is None else from_interval(-r["y"], -r["hi"], -r["lo"], passed(r["verdict"]), MEAN["chase"],
                                                 balls=r["balls"])
        put(pid, "6", {"behind": int(need.get(pid, 0)), "ahead": int(easy.get(pid, 0)), "sr": t})

    full = full_names()
    short = pd.read_parquet(C.DATA / "players.parquet")["name"]
    names = {pid: [short.get(pid, pid), full.get(pid)] for pid in players}
    return {"players": players, "names": names,
            "min": {"d": H1.MIN_D, "balls": H1.MIN_BALLS, "style_balls": H1.MIN_STYLE_BALLS, "nineties": MIN_90S,
                    "boundary_balls": H3.MIN_BALLS, "boundary_pairs": BOUNDARY_MIN_PAIRS,
                    "death": MIN_DEATH_BALLS, "chase": H6.MIN_EACH},
            "tested": tested_counts(players), "styles": C.GROUPS,
            "meaningful": {k: r4(v) for k, v in MEAN.items()}}


def tested_counts(players):
    """Per claim and measure: [players tested, claim supported, clearly the opposite]."""
    n = {}
    for p in players.values():
        rows = [("1_" + k, row.get(k)) for row in p.get("1", {}).get("styles", {}).values() for k in ("out", "sr")]
        rows += [(f"{case}_{k}", p.get(case, {}).get(k)) for case, k in (("3", "rate"), ("5", "runs"), ("6", "sr"))]
        for key, t in rows:
            if t:
                tally(n.setdefault(key, [0, 0, 0]), t)
    return n


def tally(row, t):
    """[tested, claim supported, clearly the opposite]."""
    row[0] += 1
    row[1] += t["v"] in ("strong", "some")
    row[2] += t["opp"]


if __name__ == "__main__":
    out = build(C.load())
    C.write_json("player_claims.json", out)
    print(len(out["players"]), out["tested"])
