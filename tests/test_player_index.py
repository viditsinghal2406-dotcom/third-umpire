"""The cross-format player list must match the per-format files it is built from."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "pipeline"))
import index_players  # noqa: E402


def test_index_is_up_to_date():
    saved = json.loads((index_players.DATA / "players.json").read_text(encoding="utf8"))
    assert saved == index_players.build()


def test_every_format_entry_has_a_record():
    saved = json.loads((index_players.DATA / "players.json").read_text(encoding="utf8"))
    for fmt in ("ipl", "t20i", "odi", "test"):
        names = json.loads((index_players.DATA / fmt / "player_claims.json").read_text(encoding="utf8"))["names"]
        assert {pid for pid, row in saved.items() if fmt in row[2]} == set(names)
