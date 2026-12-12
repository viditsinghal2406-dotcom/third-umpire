"""Null calibration: feed each test data with no real effect and check it rarely claims one.

Every case builds synthetic data where the null is true by construction and runs the same function the site
numbers come from. Bounds are nominal rate plus about three Monte Carlo standard errors.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
sys.path.insert(0, str(ROOT / "pipeline" / "hypotheses"))
import contrast as K  # noqa: E402
import h1_matchups as h1  # noqa: E402
import h2_nineties as h2  # noqa: E402
import h3_boundary_clustering as h3  # noqa: E402
import h4_dot_pressure as h4  # noqa: E402
import h5_death_overs as h5  # noqa: E402
import h7_impact_player as h7  # noqa: E402
import h8_toss_venue as h8  # noqa: E402
import stats  # noqa: E402

RUNS = np.array([0, 1, 2, 3, 4, 6])
P_RUNS = np.array([0.40, 0.37, 0.07, 0.01, 0.10, 0.05])


def matchup_balls(rng, batters=40, per_batter=500, innings_len=20):
    """Batters differ in ability, styles differ in difficulty, but no batter has a style weakness."""
    n = batters * per_batter
    batter = np.repeat(np.arange(batters).astype(str), per_batter)
    inning = np.tile(np.arange(per_batter) // innings_len, batters)
    style = rng.choice(["a", "b", "c", "d"], n, p=[0.45, 0.25, 0.2, 0.1])
    phase = rng.choice(["powerplay", "middle", "death"], n, p=[0.3, 0.45, 0.25])
    base = pd.Series(style).map({"a": 0.04, "b": 0.05, "c": 0.06, "d": 0.05}).values
    base = base * pd.Series(phase).map({"powerplay": 0.9, "middle": 0.9, "death": 1.5}).values
    ability = np.repeat(rng.uniform(0.7, 1.4, batters), per_batter)
    f = pd.DataFrame({"batter_id": batter, "style_group": style, "phase": phase, "bf_band": "0-9",
                      "out": (rng.random(n) < base * ability).astype(int),
                      "runs_batter": rng.choice(RUNS, n, p=P_RUNS)})
    f["cell"] = f.style_group + "|" + f.phase + "|" + f.bf_band
    f["match_inn"] = f.batter_id + "-" + pd.Series(inning).astype(str)
    return f


def test_matchup_dismissals_and_scoring():
    rng = np.random.default_rng(1)
    h1.C.GROUPS = ["a", "b", "c", "d"]
    reps, any_d, any_s, raw_d, raw_s = 60, 0, 0, [], []
    for _ in range(reps):
        f = matchup_balls(rng)
        own = h1.expectations(f)
        g, _, _ = h1.finish_dismissals(h1.dismissal_table(own))
        t, _ = h1.scoring_table(f, own, set(g.batter_id))
        any_d += g.sig.any()
        any_s += t.sig.any()
        raw_d.append((g.pval < 0.05).mean())
        raw_s.append((t.pval < 0.05).mean())
    assert any_d / reps <= 0.22          # family-wise rate under the global null is at most about q=0.10
    assert np.mean(raw_d) <= 0.06        # exact test: conservative is fine
    assert any_s / reps <= 0.25
    assert np.mean(raw_s) <= 0.08


def nineties_balls(rng, innings=1200, hazard=0.035):
    rows = []
    for i in range(innings):
        length = min(rng.geometric(hazard), 100)
        runs = rng.choice(RUNS, length, p=[0.25, 0.33, 0.08, 0.01, 0.20, 0.13])
        out = np.zeros(length, bool)
        out[-1] = length < 100
        rows.append(pd.DataFrame({"match_id": str(i), "innings": 1, "batter_id": "x", "batter_out": out,
                                  "runs_batter": runs, "faced": True, "phase": "middle"}))
    return pd.concat(rows, ignore_index=True)


def test_nineties_at_risk_design_has_no_survivor_bias():
    rng = np.random.default_rng(2)
    reps, hit_h, hit_r = 60, 0, 0
    for _ in range(reps):
        f = h2.prepare(nineties_balls(rng))
        tar, ref = h2.band_arrays(f[f.band < 100], 90, (70, 80))
        _, boots = h2.smr_boot(tar, ref, 300, rng)
        lo, hi = np.percentile(boots, [2.5, 97.5], axis=0)
        hit_h += not (lo[0] <= 0 <= hi[0])
        hit_r += not (lo[1] <= 0 <= hi[1])
    assert hit_h / reps <= 0.16
    assert hit_r / reps <= 0.16


def test_boundary_clustering_permutation():
    rng = np.random.default_rng(3)
    reps, hits = 200, 0
    batter = np.repeat(np.arange(300), 6)
    over = batter.copy()
    nxt = h3.pair_index(batter, over)
    for _ in range(reps):
        rate = np.repeat(rng.uniform(0.05, 0.4, 300), 6)  # hot and cold spells, but no order effect
        labels = (rng.random(len(batter)) < rate).astype(int)
        _, _, p = h3.permutation_test(labels, nxt, batter, 199, rng)
        hits += p <= 0.05
    assert 0.005 <= hits / reps <= 0.10


def test_dot_streak_logistic():
    rng = np.random.default_rng(4)
    reps, hits, n = 200, 0, 6000
    groups = np.repeat(np.arange(60), 100)
    for _ in range(reps):
        streak = rng.geometric(0.25, n) - 1
        faced = rng.integers(0, 40, n)
        y = (rng.random(n) < 0.04 + 0.03 * (faced < 6)).astype(int)
        covars = np.column_stack([np.log1p(faced), (faced < 6)])
        *_, p = h4.streak_effect(y, streak, covars, groups)
        hits += p < 0.05
    assert 0.01 <= hits / reps <= 0.11


def test_death_over_bowlers():
    rng = np.random.default_rng(5)
    reps, any_sig, raw = 200, 0, []
    overs = rng.integers(25, 150, 100)
    who = np.repeat(np.arange(100), overs)
    for _ in range(reps):
        runs = rng.gamma(5, 2, len(who)).round()
        over = pd.DataFrame({"bowler_id": who, "resid": runs - 10, "runs": runs, "legal": 6})
        g, _, _, sig = h5.score_bowlers(over)
        any_sig += sig.any()
        raw.append((g.p < 0.05).mean())
    assert any_sig / reps <= 0.19
    assert 0.03 <= np.mean(raw) <= 0.075


def test_chase_contrast():
    rng = np.random.default_rng(6)
    raw, any_sig, reps = [], 0, 60
    for _ in range(reps):
        f = matchup_balls(rng)
        f["cell"] = f.phase
        f["cluster"] = f.match_inn
        f["exp_rate"] = K.loo_expected(f, "cell")
        t = K.contrast(f, f.style_group == "a", f.style_group == "b", min_each=30)
        p = 2 * h8.sps.t.sf(np.abs(t.y) / np.sqrt(t.v), t.dof)
        raw.append((p < 0.05).mean())
        any_sig += stats.benjamini_hochberg(p, 0.10).any()
    assert np.mean(raw) <= 0.08
    assert any_sig / reps <= 0.25


def test_venue_chasing():
    rng = np.random.default_rng(7)
    reps, any_sig, raw = 600, 0, []
    sizes = rng.integers(30, 130, 13)
    for _ in range(reps):
        p = []
        for n in sizes:
            exp = rng.uniform(0.45, 0.65, n)
            p.append(h8.venue_test(rng.random(n) < exp, exp)[2])
        p = np.array(p)
        any_sig += stats.benjamini_hochberg(p, 0.10).any()
        raw.append((p < 0.05).mean())
    assert any_sig / reps <= 0.14
    assert 0.03 <= np.mean(raw) <= 0.07


def test_impact_player_trend():
    rng = np.random.default_rng(8)
    reps, hits = 1000, 0
    season = np.arange(2008, 2027)
    away = np.where(np.isin(season, [2009, 2020]), 1.0, 0.0)
    for _ in range(reps):
        t = pd.DataFrame({"season": season, "away_share": away,
                          "first": 160 + 0.8 * (season - 2015) + rng.normal(0, 6, len(season))})
        e, se, df, *_ = h7.excess(t, "first", "linear")
        hits += 2 * h7.sps.t.sf(abs(e / se), df) < 0.05
    assert 0.02 <= hits / reps <= 0.08
