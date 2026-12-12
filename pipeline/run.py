"""Rebuild from scratch: download, parse, styles (optional), aggregates and the analyses, one format at a time.

    python pipeline/run.py                 every format
    python pipeline/run.py ipl odi         only these
    python pipeline/run.py --styles        also refresh the player style tables from Wikipedia (slow)
"""
import os
import subprocess
import sys
from pathlib import Path

import formats

HERE = Path(__file__).resolve().parent


def step(script, name, *args):
    print(f"== {name}: {script}", flush=True)
    subprocess.run([sys.executable, str(HERE / script), *args], check=True, env={**os.environ, "FMT": name})


def analyses(name):
    for p in sorted((HERE / "hypotheses").glob("h*.py")):
        if int(p.name[1]) in formats.FORMATS[name]["cases"]:
            yield f"hypotheses/{p.name}"


if __name__ == "__main__":
    names = [a for a in sys.argv[1:] if not a.startswith("-")] or list(formats.FORMATS)
    for name in names:
        step("download.py", name)
        step("parse.py", name)
    if "--styles" in sys.argv:  # hits Wikidata and Wikipedia; the committed CSVs are used otherwise
        step("styles.py", names[0])
    for name in names:
        for script in ["aggregate.py", *analyses(name), "player_claims.py"]:
            step(script, name)
    step("index_players.py", names[0])  # reads every format's published files, not just the ones rebuilt
