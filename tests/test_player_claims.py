"""Direction of per-player verdicts, and false-flag checks for the per-player tests on data with no effect."""
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "pipeline"))
import stats  # noqa: E402

DATA = (ROOT / "data" / "ipl" / "balls.parquet").exists()
needs_data = pytest.mark.skipif(not DATA, reason="ball table not built")


def test_claim_verdict_follows_direction():
    assert stats.claim_verdict(0.5, 0.3, 0.7, 0.2, True) == "strong"
    assert stats.claim_verdict(0.3, 0.1, 0.5, 0.2, True) == "some"
    assert stats.claim_verdict(-0.5, -0.7, -0.3, 0.2, True) == "myth"  # clearly the opposite
    assert stats.claim_verdict(0.1, -0.3, 0.5, 0.2, False) == "cant_tell"
    assert stats.claim_verdict(0.0, -0.1, 0.1, 0.2, False) == "myth"


@pytest.fixture(scope="module")
def balls():
    import common as C
    return C.load()


def flagged(tests):
    return sum(t["v"] in ("strong", "some") or t["opp"] for t in tests.values()), len(tests)


@needs_data
def test_boundary_tests_quiet_when_order_is_random(balls):
    import player_claims as P
    base = P.H3.prepare(balls)
    rng = np.random.default_rng(3)
    hits = n = 0
    for _ in range(3):
        f = base.copy()
        f["boundary"] = stats.shuffle_within(f.boundary.values, pd.factorize(f.block.values)[0], rng)
        h, m = flagged(P.boundaries(f, reps=1500, seed=int(rng.integers(1e6)))[0])
        hits, n = hits + h, n + m
    assert n > 200
    assert hits / n < 0.02
    # the gate passing nothing is easy; the raw p-values must also be honest on null data
    raw = [t["p"] for t in P.boundaries(base.assign(boundary=stats.shuffle_within(
        base.boundary.values, pd.factorize(base.block.values)[0], rng)), reps=1500)[0].values()]
    assert 0.01 < np.mean(np.array(raw) < 0.05) < 0.10


@pytest.mark.parametrize("fmt", ["odi", "test"])
def test_long_format_player_tests_quiet_on_noise(fmt):
    if not (ROOT / "data" / fmt / "balls.parquet").exists():
        pytest.skip("ball table not built")
    run = subprocess.run([sys.executable, str(ROOT / "tests" / "calibrate_long.py")], capture_output=True, text=True,
                         env={**os.environ, "FMT": fmt})
    assert run.returncode == 0, run.stdout + run.stderr[-2000:]
