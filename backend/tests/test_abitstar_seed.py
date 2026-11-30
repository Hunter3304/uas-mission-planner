import sqlite3
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec

import pytest

from uas_planner.core.abitstar_seed import seeded_call, validate_seed
from uas_planner.storage.logbook import RouteLogbook


def native_probe():
    from ompl import util

    return {"status": "timeout", "samples": [util.RNG().uniform01() for _ in range(5)]}


def test_seed_controls_validate_uint32_and_algorithm():
    validate_seed(None, "astar")
    validate_seed(2**32 - 1, "abitstar")
    for seed in (False, 0, 1.5, 2**32):
        with pytest.raises(ValueError, match="integer"):
            validate_seed(seed, "abitstar")
    with pytest.raises(ValueError, match="ABIT"):
        validate_seed(42, "dijkstra")


@pytest.mark.skipif(find_spec("ompl") is None, reason="Native OMPL unavailable")
def test_seed_is_applied_and_isolated_even_when_solves_fail(tmp_path):
    logbook = RouteLogbook(tmp_path)

    def run(seed):
        with logbook.record("test", {"algorithm": "abitstar", "random_seed": seed}) as finish:
            result = seeded_call(native_probe, (), {}, seed)
            finish(result)
            return result

    with ThreadPoolExecutor(max_workers=2) as pool:
        first, second = pool.map(run, (12345, 12345))
    automatic = run(None)
    assert first["samples"] == second["samples"]
    assert first["randomness"]["applied_seed"] == 12345
    assert automatic["randomness"]["source"] == "generated"
    chosen = automatic["randomness"]["applied_seed"]
    assert 1 <= chosen <= 2**32 - 1
    with sqlite3.connect(logbook.path) as connection:
        applied = connection.execute(
            "SELECT random_seed FROM route_evidence ORDER BY rowid"
        ).fetchall()
    assert applied == [(12345,), (12345,), (chosen,)]
