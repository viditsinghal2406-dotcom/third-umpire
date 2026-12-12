"""Put each claim that is about a player to every player with enough balls.

Reads the case-file results for bowling styles, death overs and chasing, and runs a per-player version of the
boundary, nineties and dot-ball tests. Anyone can be looked up, so every test is corrected across all the
players it was run on. Effects are oriented so that positive means "the claim holds for this player".
"""
import json
import sys
from pathlib import Path
from urllib.parse import unquote

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent / "hypotheses"))
import common as C  # noqa: E402
import contrast as K  # noqa: E402
import formats  # noqa: E402
import stats  # noqa: E402
import h1_matchups as H1  # noqa: E402
import h2_nineties as H2  # noqa: E402
import h3_boundary_clustering as H3  # noqa: E402
import h4_dot_pressure as H4  # noqa: E402
import h6_chasing as H6  # noqa: E402

Q = 0.10
MEAN = {"matchup_out": np.log(1.5), "matchup_sr": np.log(1.15), "boundary": formats.F["boundary"], "death": 0.5,
        "chase": np.log(1.15), "nineties_out": np.log(1.25), "nineties_sr": np.log(1.10), "dots": np.log(1.15)}
MIN_EXPECTED = 3  # expected dismissals a player needs in the situation before a test is run
MIN_EXPECTED_AFTER_DOTS = 5
MIN_DEATH_BALLS = formats.F.get("death_min", 150)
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


# ---- conditional binomial: how many of a player's dismissals fell in the situation the claim is about ----

def share_tests(t, meaningful):
    """t: columns d (dismissals in the situation), D (all dismissals compared), p (expected share). Index = player."""
    if t.empty:
        return {}
    p = t.p.clip(1e-6, 1 - 1e-6).values
    pv = [sps.binomtest(int(d), int(D), q).pvalue if D else 1.0 for d, D, q in zip(t.d, t.D, p)]
    sig, level = gate(pv)
    a = (1 - level) / 2
    out = {}
    for (pid, r), q, p_, s in zip(t.iterrows(), p, pv, sig):
        d, D = int(r.d), int(r.D)
        lo = 0.0 if d == 0 else sps.beta.ppf(a, d, D - d + 1)
        hi = 1.0 if d == D else sps.beta.ppf(1 - a, d + 1, D - d)
        ratio = lambda x: float(np.clip(H1.odds_ratio(x, q), -6, 6))
        out[pid] = test(ratio(d / D if D else q), ratio(lo), ratio(hi), meaningful, bool(s),
                        d=d, D=D, exp=round(float(q * D), 2), p=r4(p_))
    return out


# ---- nineties ----

def nineties_frame(b):
    f = H2.prepare(b)
    return f[f.band.isin([70, 80, 90])].reset_index(drop=True)


def reference_rates(f):
    """League rate per ball from scores 70-89 in the same kind of situation, leaving the batter's balls out."""
    ref = f[f.band < 90]
    tot = ref.groupby("stratum").agg(o=("out", "sum"), r=("runs_batter", "sum"), n=("out", "size"))
    own = ref.groupby(["batter_id", "stratum"]).agg(o=("out", "sum"), r=("runs_batter", "sum"), n=("out", "size"))
    j = f[["batter_id", "stratum"]].join(tot, on="stratum")
    j = j.join(own, on=["batter_id", "stratum"], rsuffix="_own").fillna({"o_own": 0, "r_own": 0, "n_own": 0})
    n = (j.n - j.n_own).where(j.n > j.n_own)
    return (j.o - j.o_own) / n, (j.r - j.r_own) / n


def nineties_tests(f):
    """Per batter: out more often, or slower, in the nineties than his own 70-89 balls would predict."""
    f = f.copy()
    f["e_out"], f["exp_rate"] = reference_rates(f)
    f = f.dropna(subset=["e_out"])
    f["in90"] = f.band == 90
    g = f.assign(E90=np.where(f.in90, f.e_out, 0.0), E=f.e_out, d=np.where(f.in90, f.out, 0), D=f.out,
                 n90=f.in90.astype(int)).groupby("batter_id")[["E90", "E", "d", "D", "n90"]].sum()
    g = g[(g.E > g.E90) & (g.E90 > 0)]
    g["p"] = g.E90 / g.E
    out_tests = share_tests(g[(g.n90 >= MIN_90S) & (g.D * g.p >= MIN_EXPECTED)][["d", "D", "p"]], MEAN["nineties_out"])

    sr_tests = {}
    t = K.contrast(f, f.in90, ~f.in90, min_each=MIN_90S)
    t = t[t.v > 0]
    if len(t):
        pv = 2 * sps.t.sf(np.abs(t.y) / np.sqrt(t.v), t.dof)
        sig, level = gate(pv)
        z = sps.t.ppf(0.5 + level / 2, t.dof)
        for (pid, r), s, zz, p_ in zip(t.iterrows(), sig, z, pv):
            half = zz * np.sqrt(r.v)
            sr_tests[pid] = test(-r.y, -r.y - half, -r.y + half, MEAN["nineties_sr"], bool(s), na=int(r.na), p=r4(p_))
    return out_tests, sr_tests


def nineties_records(b):
    """Per batter: [balls, outs, runs] faced while on 90-99."""
    f = H2.prepare(b)
    g = f[f.band == 90].groupby("batter_id").agg(n=("out", "size"), o=("out", "sum"), r=("runs_batter", "sum"))
    return {pid: [int(r.n), int(r.o), int(r.r)] for pid, r in g.iterrows()}


# ---- dot balls build pressure ----

LONG = H4.BINS[-1][1]  # how many dots in a row count as a long run in this format


def dots_frame(b):
    """Balls with each batter's and bowler's own run of dots, and the chance of a wicket from everything else."""
    f = H4.prepare(b)
    for who, col in (("batter_id", "own_bat"), ("bowler_id", "own_bowl")):
        order = f.sort_values(["match_id", "innings", who], kind="stable").index
        key = (f.match_id + "-" + f.innings.astype(str) + "-" + f[who]).loc[order].values
        f.loc[order, col] = H4.streak_before(f.runs_total.loc[order].values, key)
    X = H4.design(f, [])
    f["p"] = (stats.light_logit(f.y.values, X).fittedvalues if len(f) > stats.LARGE
              else sm.GLM(f.y, X, family=sm.families.Binomial()).fit().fittedvalues)
    return f


def dot_tests(f, who):
    after = f["own_bat" if who == "batter_id" else "own_bowl"] >= LONG
    g = f.assign(d=np.where(after, f.y, 0), E6=np.where(after, f.p, 0.0), D=f.y, E=f.p,
                 n6=after.astype(int)).groupby(who)[["d", "E6", "D", "E", "n6", ]].sum()
    wk = f.assign(w=f.y.where(after, 0)).groupby(who).w.sum()
    ok = g[(g.E6 >= MIN_EXPECTED_AFTER_DOTS) & (g.E > g.E6)]
    res = share_tests(ok.assign(p=ok.E6 / ok.E)[["d", "D", "p"]], MEAN["dots"])
    records = {pid: [int(g.n6[pid]), int(wk[pid])] for pid in g.index}
    return res, records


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
            if r["v"] != "not_enough":
                row["out"] = from_interval(r["or"], r["lo"], r["hi"], passed(r["v"]), MEAN["matchup_out"])
            if "sr" in r and r["sr_v"] != "not_enough":
                    row["sr"] = from_interval(-r["sr"], -r["sr_hi"], -r["sr_lo"], passed(r["sr_v"]), MEAN["matchup_sr"])
            styles[s] = row
        n = have.loc[pid] if pid in have.index else None
        put(pid, "1", {"styles": styles, "balls": 0 if n is None else int(n.balls), "D": 0 if n is None else int(n.D)})

    # 2. nineties
    nine = nineties_records(b)
    out_t, sr_t = nineties_tests(nineties_frame(b))
    for pid in batter_ids:
        put(pid, "2", {"in90": nine.get(pid), "out": out_t.get(pid), "sr": sr_t.get(pid)})

    # 3. boundaries
    res, pairs, balls = boundaries(H3.prepare(b))
    for pid in batter_ids:
        put(pid, "3", {"balls": balls.get(pid, 0), "after": pairs.get(pid, 0), "rate": res.get(pid)})

    # 4. dot balls, for the batter facing them and the bowler delivering them
    fd = dots_frame(b)
    for who, key, ids in (("batter_id", "bat", batter_ids), ("bowler_id", "bowl", bowler_ids)):
        res, records = dot_tests(fd, who)
        for pid in ids:
            players.setdefault(pid, {}).setdefault("4", {})[key] = {"after": records.get(pid, [0, 0]), "out": res.get(pid)}

    # 5. death overs
    if 5 in formats.F["cases"]:
        h5 = {r["id"]: r for r in read("h5_death_overs.json")["bowlers"]}
        death = b[b.over >= formats.F["death_from"]]
        over = death.groupby(["bowler_id", "match_id", "innings", "over"]).legal.sum()
        death_balls = over[over >= 4].groupby("bowler_id").sum()
        for pid in bowler_ids:
            r = h5.get(pid)
            t = None if r is None else from_interval(-r["mean"], -r["hi"], -r["lo"], passed(r["verdict"]), MEAN["death"],
                                                     econ=r4(r["econ"]), overs=r["overs"])
            put(pid, "5", {"balls": int(death_balls.get(pid, 0)), "runs": t})

    # 6. chasing
    if 6 in formats.F["cases"]:
        h6 = {r["id"]: r for r in read("h6_chasing.json")["batters"]}
        f6 = H6.prepare(b)
        need = f6[f6.gap >= H6.SLIP].groupby("batter_id").size()
        easy = f6[f6.gap < H6.EASY].groupby("batter_id").size()
        for pid in batter_ids:
            r = h6.get(pid)
            t = None if r is None else from_interval(-r["y"], -r["hi"], -r["lo"], passed(r["verdict"]), MEAN["chase"],
                                                     balls=r["balls"])
            put(pid, "6", {"behind": int(need.get(pid, 0)), "ahead": int(easy.get(pid, 0)), "sr": t})

    full = full_names()
    short = pd.read_parquet(C.BUILD / "players.parquet")["name"]
    names = {pid: [short.get(pid, pid), full.get(pid)] for pid in players}
    return {"players": players, "names": names,
            "min": {"d": H1.MIN_D, "balls": H1.MIN_BALLS, "style_balls": H1.MIN_STYLE_BALLS, "nineties": MIN_90S,
                    "boundary_balls": H3.MIN_BALLS, "boundary_pairs": BOUNDARY_MIN_PAIRS,
                    "death": MIN_DEATH_BALLS, "chase": H6.MIN_EACH, "expected": MIN_EXPECTED,
                    "dots_expected": MIN_EXPECTED_AFTER_DOTS, "long_dots": LONG,
                    "matchup_expected": H1.MIN_EXPECTED or 0},
            "tested": tested_counts(players), "styles": C.GROUPS,
            "meaningful": {k: r4(v) for k, v in MEAN.items()}}


def tested_counts(players):
    """Per claim and measure: [players tested, claim supported, clearly the opposite]."""
    n = {}
    for p in players.values():
        rows = [("1_" + k, row.get(k)) for row in p.get("1", {}).get("styles", {}).values() for k in ("out", "sr")]
        rows += [(f"{case}_{k}", p.get(case, {}).get(k))
                 for case, k in (("2", "out"), ("2", "sr"), ("3", "rate"), ("5", "runs"), ("6", "sr"))]
        rows += [(f"4_{k}", p.get("4", {}).get(k, {}).get("out")) for k in ("bat", "bowl")]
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
