"""Load the ball table and add the columns the analyses share."""
from pathlib import Path

import numpy as np
import pandas as pd

import formats

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BUILD = DATA / formats.NAME  # parsed tables for this format; the style CSVs in DATA are shared
OUT = ROOT / "site" / "public" / "data" / formats.NAME

# seven styles used for matchups; fast and fast-medium are grouped, RA medium kept apart
STYLE_GROUP = {
    "RA fast": "RA pace", "RA fast-medium": "RA pace", "RA medium": "RA medium",
    "LA fast": "LA pace", "LA fast-medium": "LA pace", "LA medium": "LA pace",
    "offbreak": "Offbreak", "legbreak": "Legbreak", "LA orthodox": "LA orthodox", "LA wrist": "LA wrist",
}
GROUPS = ["RA pace", "RA medium", "LA pace", "Offbreak", "Legbreak", "LA orthodox", "LA wrist"]
ASIA = {"Afghanistan", "Bangladesh", "India", "Pakistan", "Sri Lanka"}
PHASES = formats.F["phases"]
WICKET_BANDS = ["0-2", "3-5", "6+"]
CONTEXTS = formats.F["contexts"]
SEASON_BANDS = formats.F["seasons"]["labels"]


def load():
    b = pd.read_parquet(BUILD / "balls.parquet")
    styles = pd.read_csv(DATA / "styles.csv", dtype=str)
    b = b.merge(styles[["bowler_id", "style"]].rename(columns={"style": "bowler_style"}), on="bowler_id", how="left")
    b["bowler_style"] = b["bowler_style"].fillna("unknown")
    b["style_group"] = b["bowler_style"].map(STYLE_GROUP).fillna("unknown")
    hands = pd.read_csv(DATA / "batters.csv", dtype=str)
    b = b.merge(hands[["batter_id", "batting_hand"]], on="batter_id", how="left")
    b["batting_hand"] = b["batting_hand"].fillna("unknown")
    b["region"] = region_of(b) if formats.NAME != "ipl" else ""
    b["wkt_band"] = pd.cut(b["wickets_down"], [-1, 2, 5, 10], labels=WICKET_BANDS).astype(str)
    b["season_band"] = pd.cut(b["season"], formats.F["seasons"]["cuts"], labels=SEASON_BANDS).astype(str)
    if formats.LIMITED:
        b["free_hit"] = b.groupby(["match_id", "innings"])["noball"].shift(1, fill_value=False).astype(bool)
        left = b["balls_left"].where(b["balls_left"] > 0)
        b["rrr"] = np.where(b["innings"] == 2, (b["target"] - b["team_score"]) / left * 6, np.nan)
        ctx = pd.cut(b["rrr"], [-1e9, *formats.F["rrr_cuts"], 1e9], labels=CONTEXTS[1:]).astype(object)
        b["context"] = np.where(b["innings"] == 1, CONTEXTS[0], ctx)
        b["context"] = b["context"].where(b["context"].notna() & (b["context"] != "nan"), CONTEXTS[-1])
    else:
        b["free_hit"] = False
        b["rrr"] = np.nan
        b["context"] = b["innings"].clip(upper=4).map(dict(enumerate(CONTEXTS, 1)))
    for col, levels in (("phase", PHASES), ("context", CONTEXTS), ("season_band", SEASON_BANDS), ("wkt_band", WICKET_BANDS)):
        bad = ~b[col].isin(levels)
        assert not bad.any(), f"{col}: {int(bad.sum())} balls outside the known bands"
    b["crr"] = np.where(b["legal_before"] > 0, b["team_score"] / b["legal_before"] * 6, np.nan)
    return b


def region_of(b):
    """Asian conditions or not. A ground belongs to whichever side has played there most: hosts play most games."""
    m = pd.read_parquet(BUILD / "matches.parquet", columns=["venue", "team1", "team2"])
    sides = pd.concat([m[["venue", "team1"]].rename(columns={"team1": "team"}),
                       m[["venue", "team2"]].rename(columns={"team2": "team"})])
    host = sides.groupby("venue").team.agg(lambda x: x.value_counts().index[0])
    return np.where(b.venue.map(host).isin(ASIA), "asia", "elsewhere")


def write_json(name, obj):
    import json
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, separators=(",", ":"), default=float), encoding="utf8")
