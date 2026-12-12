"""Cricsheet JSON -> data/balls.parquet (one row per delivery) and data/matches.parquet.

Rules (also in the README):
- wides are not legal balls and are not faced by the batter
- no-balls are not legal balls for the bowler's over, but the batter does face them
- byes and leg-byes are legal balls
- super-over innings are dropped
- a four or six flagged non_boundary (all run) is not a boundary
"""
import json
from pathlib import Path

import pandas as pd

import formats

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "raw"
BOWLER_WICKETS = {"bowled", "caught", "caught and bowled", "lbw", "stumped", "hit wicket"}
NOT_DISMISSALS = {"retired hurt", "retired not out"}
SEASON_FIX = {"2007/08": 2008, "2009/10": 2010, "2020/21": 2020}
UAE_CITIES = {"Dubai", "Abu Dhabi", "Sharjah"}


def season_year(s):
    s = str(s)
    return (formats.NAME == "ipl" and SEASON_FIX.get(s)) or int(s[:4])


def host_of(year, city):
    if year == 2009:
        return "South Africa"
    return "UAE" if city in UAE_CITIES else "India"


def parse_match(path):
    d = json.loads(Path(path).read_text(encoding="utf8"))
    info = d["info"]
    ids = info["registry"]["people"]
    # international "2023/24" seasons span a new year, so use the date played
    year = season_year(info["season"]) if formats.NAME == "ipl" else int(str(info["dates"][0])[:4])
    city = info.get("city") or ""
    match_id = Path(path).stem
    rows, innings_meta = [], []
    inn_no = 0
    for inn in d["innings"]:
        if inn.get("super_over") or not inn.get("overs"):
            continue
        inn_no += 1
        target = inn.get("target", {})
        n_overs = 0  # no limit
        if formats.LIMITED:
            n_overs = target.get("overs", info.get("overs", formats.F["overs"]))
            n_overs = int(float(n_overs)) if n_overs else formats.F["overs"]
        innings_balls = n_overs * 6
        score = wkts = legal_n = 0
        faced = {}
        for ov in inn["overs"]:
            for k, b in enumerate(ov["deliveries"]):
                ex = b.get("extras", {})
                wide, noball = "wides" in ex, "noballs" in ex
                legal = not (wide or noball)
                bat = b["batter"]
                runs = b["runs"]
                wk = b.get("wickets", [])
                kinds = [w["kind"] for w in wk]
                real = [w for w in wk if w["kind"] not in NOT_DISMISSALS]
                rows.append({
                    "match_id": match_id, "season": year, "innings": inn_no,
                    "over": ov["over"], "ball_idx": k,
                    "batter_id": ids[bat], "bowler_id": ids[b["bowler"]],
                    "non_striker_id": ids[b["non_striker"]],
                    "runs_batter": runs["batter"], "runs_extras": runs["extras"],
                    "runs_total": runs["total"],
                    "runs_bowler": runs["total"] - ex.get("byes", 0) - ex.get("legbyes", 0) - ex.get("penalty", 0),
                    "legal": legal, "wide": wide, "noball": noball,
                    "faced": not wide,
                    "boundary": runs["batter"] in (4, 6) and not runs.get("non_boundary", False),
                    "six": runs["batter"] == 6,
                    "dot_batter": (runs["batter"] == 0) and not wide,
                    "dot_bowler": legal and runs["total"] == 0,
                    "is_dismissal": bool(real),
                    "bowler_wicket": any(w["kind"] in BOWLER_WICKETS for w in wk),
                    "wicket_kind": kinds[0] if kinds else "",
                    "batter_out": any(w["player_out"] == bat for w in real),
                    "wickets_down": wkts, "team_score": score,
                    "legal_before": legal_n,
                    "balls_left": innings_balls - legal_n if innings_balls else 0,
                    "batter_faced_before": faced.get(bat, 0),
                    "target": target.get("runs", 0),
                })
                score += runs["total"]
                wkts += len(real)
                legal_n += legal
                if not wide:
                    faced[bat] = faced.get(bat, 0) + 1
        innings_meta.append({"match_id": match_id, "innings": inn_no, "runs": score, "wickets": wkts,
                             "legal_balls": legal_n, "target": target.get("runs", 0),
                             "target_overs": n_overs, "team": inn["team"]})
    out = info.get("outcome", {})
    toss = info.get("toss", {})
    match = {
        "match_id": match_id, "season": year, "venue_raw": info.get("venue", ""), "city": city,
        "host": host_of(year, city), "date": info["dates"][0],
        "team1": info["teams"][0], "team2": info["teams"][1],
        "toss_winner": toss.get("winner", ""), "toss_decision": toss.get("decision", ""),
        "winner": out.get("winner", ""), "result": out.get("result", "win" if out.get("winner") else ""),
        "method": out.get("method", ""), "by_runs": out.get("by", {}).get("runs", 0),
        "by_wickets": out.get("by", {}).get("wickets", 0),
        "first_batting": innings_meta[0]["team"] if innings_meta else "",
    }
    names = {ids[n]: n for n in ids}
    return rows, innings_meta, match, names


# Same ground, renamed. Cricsheet lists each name separately.
RENAMED = {
    "Feroz Shah Kotla": "Arun Jaitley Stadium",
    "Sardar Patel Stadium": "Narendra Modi Stadium",
    "Punjab Cricket Association Stadium": "Punjab Cricket Association IS Bindra Stadium",
}


def canonical_venue(v):
    v = v.split(",")[0].strip().replace("M.Chinnaswamy", "M Chinnaswamy")
    return RENAMED.get(v, v)


def phase_of(over):
    edges = formats.F["phase_edges"]
    return pd.cut(over.clip(upper=edges[-1]), edges, labels=formats.F["phases"]).astype(str)


def wanted(match, innings):
    if not formats.F["members_only"]:
        members = True
    else:
        members = {match["team1"], match["team2"]} <= formats.FULL_MEMBERS
    # rain-shortened internationals have different phases and targets, so they are left out
    shortened = formats.NAME != "ipl" and formats.LIMITED and (
        match["method"] or any(i["target_overs"] < formats.F["overs"] for i in innings))
    return members and not shortened


def main():
    all_rows, inns, matches, names = [], [], [], {}
    for p in sorted((RAW / formats.NAME).glob("*.json")):
        r, i, m, n = parse_match(p)
        if not r or not wanted(m, i):
            continue
        all_rows += r; inns += i; matches.append(m); names.update(n)
    balls = pd.DataFrame(all_rows)
    matches = pd.DataFrame(matches)
    matches["venue"] = matches["venue_raw"].map(canonical_venue)
    balls = balls.merge(matches[["match_id", "venue", "date"]], on="match_id")
    balls["phase"] = phase_of(balls["over"])
    build = ROOT / "data" / formats.NAME
    build.mkdir(parents=True, exist_ok=True)
    balls.to_parquet(build / "balls.parquet")
    matches.to_parquet(build / "matches.parquet")
    pd.DataFrame(inns).to_parquet(build / "innings.parquet")
    pd.Series(names, name="name").rename_axis("player_id").to_frame().to_parquet(build / "players.parquet")
    print(formats.NAME, len(balls), "balls", len(matches), "matches")


if __name__ == "__main__":
    main()
