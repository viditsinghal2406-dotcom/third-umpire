"""Load the ball table and add the columns the analyses share."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
OUT = ROOT / "site" / "public" / "data"

# seven styles used for matchups; fast and fast-medium are grouped, RA medium kept apart
STYLE_GROUP = {
    "RA fast": "RA pace", "RA fast-medium": "RA pace", "RA medium": "RA medium",
    "LA fast": "LA pace", "LA fast-medium": "LA pace", "LA medium": "LA pace",
    "offbreak": "Offbreak", "legbreak": "Legbreak", "LA orthodox": "LA orthodox", "LA wrist": "LA wrist",
}
GROUPS = ["RA pace", "RA medium", "LA pace", "Offbreak", "Legbreak", "LA orthodox", "LA wrist"]
PHASES = ["powerplay", "middle", "death"]
WICKET_BANDS = ["0-2", "3-5", "6+"]
CONTEXTS = ["1st innings", "chase <8", "chase 8-10", "chase 10-12", "chase 12+"]
SEASON_BANDS = ["2008-12", "2013-17", "2018-22", "2023-26"]


def load():
    b = pd.read_parquet(DATA / "balls.parquet")
    styles = pd.read_csv(DATA / "styles.csv", dtype=str)
    b = b.merge(styles[["bowler_id", "style"]].rename(columns={"style": "bowler_style"}), on="bowler_id", how="left")
    b["bowler_style"] = b["bowler_style"].fillna("unknown")
    b["style_group"] = b["bowler_style"].map(STYLE_GROUP).fillna("unknown")
    hands = pd.read_csv(DATA / "batters.csv", dtype=str)
    b = b.merge(hands[["batter_id", "batting_hand"]], on="batter_id", how="left")
    b["batting_hand"] = b["batting_hand"].fillna("unknown")
    b["free_hit"] = b.groupby(["match_id", "innings"])["noball"].shift(1, fill_value=False).astype(bool)
    b["wkt_band"] = pd.cut(b["wickets_down"], [-1, 2, 5, 10], labels=WICKET_BANDS).astype(str)
    b["season_band"] = pd.cut(b["season"], [2007, 2012, 2017, 2022, 2030], labels=SEASON_BANDS).astype(str)
    left = b["balls_left"].where(b["balls_left"] > 0)
    b["rrr"] = np.where(b["innings"] == 2, (b["target"] - b["team_score"]) / left * 6, np.nan)
    ctx = pd.cut(b["rrr"], [-1e9, 8, 10, 12, 1e9], labels=CONTEXTS[1:]).astype(object)
    b["context"] = np.where(b["innings"] == 1, "1st innings", ctx)
    b["context"] = b["context"].where(b["context"].notna() & (b["context"] != "nan"), "chase 12+")
    b["crr"] = np.where(b["legal_before"] > 0, b["team_score"] / b["legal_before"] * 6, np.nan)
    return b


def write_json(name, obj):
    import json
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(obj, separators=(",", ":"), default=float), encoding="utf8")
