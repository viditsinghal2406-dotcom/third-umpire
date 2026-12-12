"""Rebuild everything from scratch: download, parse, styles (optional), aggregates and the eight analyses."""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
STEPS = ["download.py", "parse.py", "aggregate.py"] + [f"hypotheses/{p.name}" for p in sorted((HERE / "hypotheses").glob("h*.py"))] + ["player_claims.py"]

if __name__ == "__main__":
    steps = list(STEPS)
    if "--styles" in sys.argv:  # hits Wikidata and Wikipedia; the committed CSVs are used otherwise
        steps.insert(2, "styles.py")
    for step in steps:
        print(f"== {step}", flush=True)
        subprocess.run([sys.executable, str(HERE / step)], check=True)
