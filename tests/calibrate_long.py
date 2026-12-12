"""False-flag check for the nineties and dot-ball player tests on data where nothing is going on.

Run with FMT=test (or odi): only the longer formats have players with enough balls to be tested.
"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import common as C  # noqa: E402
import player_claims as P  # noqa: E402


def summarise(tests, hits):
    for t in tests.values():
        hits.append((t["v"] in ("strong", "some") or t["opp"], t["p"] < 0.05))


def main(rounds=6):
    b = C.load()
    rng = np.random.default_rng(7)
    dots, nine = [], []
    fd = P.dots_frame(b)
    base = P.nineties_frame(b)
    innings = fd.groupby(["match_id", "innings"], sort=False).ngroup().values
    for _ in range(rounds):
        # wickets drawn from the model, with a shared good or bad day for each innings
        day = rng.gamma(4, 0.25, innings.max() + 1)[innings]
        fd["y"] = (rng.random(len(fd)) < np.clip(fd.p.values * day, 0, 1)).astype(int)
        for who in ("batter_id", "bowler_id"):
            summarise(P.dot_tests(fd, who)[0], dots)
        # outcomes shuffled among each batter's 70-99 balls of the same kind
        f = base.copy()
        order = f.assign(k=rng.random(len(f))).sort_values(["batter_id", "stratum", "k"]).index
        target = f.sort_values(["batter_id", "stratum"], kind="stable").index
        f.loc[target, ["out", "runs_batter"]] = base.loc[order, ["out", "runs_batter"]].values
        for tests in P.nineties_tests(f):
            summarise(tests, nine)
    bad = 0
    for name, rows in (("dots", dots), ("nineties", nine)):
        n = len(rows)
        passed = sum(r[0] for r in rows) / max(n, 1)
        raw = sum(r[1] for r in rows) / max(n, 1)
        print(f"{name}: {n} null tests, {passed:.3f} passed the gate, {raw:.3f} with p < 0.05")
        bad += n > 0 and (passed > 0.03 or raw > 0.09)
    return bad


if __name__ == "__main__":
    sys.exit(main())
