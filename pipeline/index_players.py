"""One list of everyone who appears in any format, for the player search and the all-formats table.

Reads what the site already publishes, so it never needs the raw data: {id: [short name, full name, {format: balls}]}.
"""
import json
from pathlib import Path

import formats

DATA = Path(__file__).resolve().parent.parent / "site" / "public" / "data"


def build(data=DATA):
    players = {}
    for fmt in formats.FORMATS:
        claims = data / fmt / "player_claims.json"
        if not claims.exists():
            continue
        meta = json.loads((data / fmt / "meta.json").read_text(encoding="utf8"))
        balls = {p["id"]: p.get("bat", 0) + p.get("bowl", 0) for p in meta["players"]}
        for pid, (short, full) in json.loads(claims.read_text(encoding="utf8"))["names"].items():
            row = players.setdefault(pid, [short, full, {}])
            if not row[1] or row[1] == row[0]:
                row[1] = full
            row[2][fmt] = balls.get(pid, 0)
    return players


if __name__ == "__main__":
    out = build()
    (DATA / "players.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf8", newline="\n")
    print(f"{len(out)} players in the index")
