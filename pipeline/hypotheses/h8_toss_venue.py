"""H8: does chasing win more often at some grounds?

For each match with a winner, the chance that the side batting second wins is set from that season's
chase-win rate in every OTHER venue (so a ground never sets its own bar, and eras with different rules or
conditions are not mixed). A venue's chase wins are compared with the sum of those chances by a normal
approximation to the sum of independent Bernoulli outcomes. BH across venues with 30+ decided matches.
Toss: teams choose to chase where chasing looks easier, so this mixes the ground with captains' choices.
The cleaner look is matches where the chasing side lost the toss and was sent in, reported separately.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats as sps

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common as C  # noqa: E402
import stats  # noqa: E402

MIN_MATCHES = 30
MEANINGFUL = 0.07
Q = 0.10


def venue_test(wins, expected):
    """wins: 0/1 chase wins, expected: chase-win probabilities. Returns excess rate, se, two-sided p."""
    wins, expected = np.asarray(wins, float), np.asarray(expected, float)
    n = len(wins)
    diff = wins.sum() - expected.sum()
    var = (expected * (1 - expected)).sum()
    z = diff / np.sqrt(var)
    return diff / n, np.sqrt(var) / n, 2 * sps.norm.sf(abs(z))


def expected_chase(m):
    """Season chase-win rate in other venues, per match."""
    out = np.zeros(len(m))
    for i, (s, v) in enumerate(zip(m.season, m.venue)):
        others = m[(m.season == s) & (m.venue != v)].chase_win
        out[i] = others.mean() if len(others) >= 10 else m[m.venue != v].chase_win.mean()
    return out


def prepare(matches):
    m = matches[(matches.winner != "") & (matches.result == "win")].copy()
    m["chasing"] = np.where(m.first_batting == m.team1, m.team2, m.team1)
    m["chase_win"] = (m.winner == m.chasing).astype(int)
    m["chasing_lost_toss"] = m.toss_winner != m.chasing
    m["expected"] = expected_chase(m)
    return m


def run(matches):
    m = prepare(matches)
    rows = []
    for v, g in m.groupby("venue"):
        if len(g) < MIN_MATCHES:
            continue
        ex, se, p = venue_test(g.chase_win, g.expected)
        forced = g[g.chasing_lost_toss]
        fx = venue_test(forced.chase_win, forced.expected) if len(forced) >= 10 else (None, None, None)
        rows.append({"venue": v, "matches": len(g), "chase_wins": int(g.chase_win.sum()), "rate": float(g.chase_win.mean()),
                     "expected": float(g.expected.mean()), "excess": float(ex), "se": float(se), "p": float(p),
                     "chose_to_chase": int((~g.chasing_lost_toss).sum()),
                     "forced_n": len(forced), "forced_wins": int(forced.chase_win.sum()),
                     "forced_excess": None if fx[0] is None else float(fx[0]), "forced_se": None if fx[1] is None else float(fx[1])})
    p = np.array([r["p"] for r in rows])
    sig = stats.benjamini_hochberg(p, Q)
    level = stats.fcr_level(len(rows), int(sig.sum()), Q)
    z = sps.norm.ppf(0.5 + level / 2)
    for r, s in zip(rows, sig):
        r["lo"], r["hi"] = r["excess"] - z * r["se"], r["excess"] + z * r["se"]
        r["lo90"], r["hi90"] = r["excess"] - 1.645 * r["se"], r["excess"] + 1.645 * r["se"]
        r["sig"] = bool(s)
        if r["forced_excess"] is not None:
            r["forced_lo"], r["forced_hi"] = r["forced_excess"] - z * r["forced_se"], r["forced_excess"] + z * r["forced_se"]
        r["verdict"] = stats.verdict(r["excess"], r["lo"], r["hi"], r["matches"] * 12, MIN_MATCHES * 12, MEANINGFUL, bool(s))
    rows.sort(key=lambda r: -r["excess"])
    return {"venues": rows, "tests": len(rows), "passed_bh": int(sig.sum()), "level": level,
            "league_chase_rate": float(m.chase_win.mean()), "matches": len(m),
            "excluded": {"ties_or_no_result": int(len(matches) - len(m))}, "min_matches": MIN_MATCHES,
            "meaningful": MEANINGFUL, "summary": {k: int(v) for k, v in pd.Series([r["verdict"] for r in rows]).value_counts().items()}}


if __name__ == "__main__":
    out = run(pd.read_parquet(C.BUILD / "matches.parquet"))
    C.write_json("h8_toss_venue.json", out)
    print({k: v for k, v in out.items() if k != "venues"})
    for r in out["venues"]:
        print(r["venue"][:30], r["matches"], round(r["rate"], 2), round(r["expected"], 2), round(r["excess"], 3), round(r["p"], 3), r["verdict"])
