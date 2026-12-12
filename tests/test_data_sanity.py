"""Data sanity tests. They re-read the raw Cricsheet JSON on their own, not through parse.py."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import parse  # noqa: E402

RAW = ROOT / "data" / "raw" / "ipl"
pytestmark = pytest.mark.skipif(not RAW.exists(), reason="run pipeline/download.py first")


@pytest.fixture(scope="module")
def balls():
    return pd.read_parquet(ROOT / "data" / "ipl" / "balls.parquet")


@pytest.fixture(scope="module")
def raw_innings():
    """(match_id, innings_no, runs, wickets, legal_balls, flags) summed straight from the JSON."""
    out = []
    for p in sorted(RAW.glob("*.json")):
        d = json.loads(p.read_text(encoding="utf8"))
        n = 0
        for inn in d["innings"]:
            if inn.get("super_over"):
                continue
            n += 1
            runs = wk = legal = 0
            for ov in inn["overs"]:
                for b in ov["deliveries"]:
                    runs += b["runs"]["total"]
                    wk += sum(1 for w in b.get("wickets", []) if w["kind"] != "retired hurt")
                    ex = b.get("extras", {})
                    legal += not ("wides" in ex or "noballs" in ex)
            out.append(dict(match_id=p.stem, innings=n, runs=runs, wickets=wk, legal=legal,
                            target=inn.get("target", {}).get("runs"),
                            miscounted="miscounted_overs" in inn, info=d["info"]))
    return out


def test_pipeline_totals_match_raw(balls, raw_innings):
    got = balls.groupby(["match_id", "innings"]).agg(runs=("runs_total", "sum"), wk=("is_dismissal", "sum"),
                                                       legal=("legal", "sum"))
    for r in raw_innings:
        g = got.loc[(r["match_id"], r["innings"])]
        assert (g.runs, g.wk, g.legal) == (r["runs"], r["wickets"], r["legal"]), r["match_id"]


def test_target_is_first_innings_plus_one(raw_innings):
    by_match = {}
    for r in raw_innings:
        by_match.setdefault(r["match_id"], {})[r["innings"]] = r
    checked = bad = 0
    for m, inns in by_match.items():
        if 2 in inns and inns[2]["target"] and "method" not in inns[2]["info"].get("outcome", {}):
            checked += 1
            bad += inns[2]["target"] != inns[1]["runs"] + 1
    assert checked > 900
    assert bad == 0


def test_outcome_margin_reconciles(raw_innings):
    by_match = {}
    for r in raw_innings:
        by_match.setdefault(r["match_id"], {})[r["innings"]] = r
    checked = 0
    for m, inns in by_match.items():
        out = inns[1]["info"].get("outcome", {})
        if 2 not in inns or "method" in out or "by" not in out:
            continue
        by = out["by"]
        if "runs" in by:
            assert inns[1]["runs"] - inns[2]["runs"] == by["runs"], m
            checked += 1
        elif "wickets" in by:
            assert inns[2]["runs"] >= inns[1]["runs"] + 1 and 10 - inns[2]["wickets"] == by["wickets"], m
            checked += 1
    assert checked > 900


def test_complete_20_over_innings_have_120_legal_balls(raw_innings):
    full = [r for r in raw_innings if r["wickets"] < 10 and not r["miscounted"] and r["legal"] >= 119]
    # innings that ran the full distance (not chased down early, not all out, not rain-shortened)
    exactly = sum(r["legal"] == 120 for r in full)
    assert exactly / len(full) > 0.97
    # Cricsheet flags umpire miscounts (e.g. a 7-ball over in match 419155); only those may exceed 120
    assert max(r["legal"] for r in raw_innings if not r["miscounted"]) == 120


def test_wide_and_noball_rules():
    d = {"info": {"season": "2024", "dates": ["2024-04-01"], "teams": ["A", "B"], "registry": {"people": {
        "x": "1", "y": "2", "z": "3"}}}, "innings": [{"team": "A", "overs": [{"over": 0, "deliveries": [
            {"batter": "x", "bowler": "y", "non_striker": "z", "runs": {"batter": 0, "extras": 1, "total": 1},
             "extras": {"wides": 1}},
            {"batter": "x", "bowler": "y", "non_striker": "z", "runs": {"batter": 4, "extras": 1, "total": 5},
             "extras": {"noballs": 1}},
            {"batter": "x", "bowler": "y", "non_striker": "z", "runs": {"batter": 0, "extras": 1, "total": 1},
             "extras": {"legbyes": 1}},
            {"batter": "x", "bowler": "y", "non_striker": "z", "runs": {"batter": 4, "extras": 0, "total": 4,
                                                                         "non_boundary": True}},
        ]}]}]}
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "m.json"
        p.write_text(json.dumps(d))
        rows, inns, _, _ = parse.parse_match(p)
    df = pd.DataFrame(rows)
    assert list(df.legal) == [False, False, True, True]
    assert list(df.faced) == [False, True, True, True]
    assert list(df.boundary) == [False, True, False, False]  # all-run four is not a boundary
    assert inns[0]["legal_balls"] == 2 and inns[0]["runs"] == 11
    assert list(df.batter_faced_before) == [0, 0, 1, 2]


def test_super_overs_excluded(balls):
    assert balls.groupby("match_id").innings.max().max() == 2


def test_player_spot_checks(balls):
    """Career totals vs a public source, with documented gaps. Numbers live in data/spot_check.json."""
    f = ROOT / "data" / "spot_check.json"
    if not f.exists():
        pytest.skip("spot_check.json not recorded")
    spot = json.loads(f.read_text())
    players = pd.read_parquet(ROOT / "data" / "ipl" / "players.parquet")["name"]
    asof = balls[balls.date <= "2026-05-31"]
    for s in (s for s in spot["players"] if s["verified"]):
        pid = players[players == s["cricsheet_name"]].index[0]
        if s["stat"] == "runs":
            ours = asof.loc[asof.batter_id == pid, "runs_batter"].sum()
        elif s["stat"] == "faced":
            ours = asof.loc[asof.batter_id == pid, "faced"].sum()
        else:
            ours = asof.loc[asof.bowler_id == pid, "bowler_wicket"].sum()
        assert abs(ours - s["public"]) <= max(5, 0.02 * s["public"]), (s, ours)
