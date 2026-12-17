import sqlite3
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from multiprocessing import active_children
from os import _exit, getcwd, getpid
from pathlib import Path
from sys import platform
from tempfile import TemporaryDirectory
from time import sleep

import pytest

from uas_planner.core import abitstar, abitstar_seed
from uas_planner.core.abitstar_seed import seeded_call, validate_seed
from uas_planner.storage.logbook import RouteLogbook

native = pytest.mark.skipif(find_spec("ompl") is None, reason="Native OMPL unavailable")


def native_probe():
    from ompl import util

    return {
        "status": "timeout",
        "pid": getpid(),
        "samples": [util.RNG().uniform01() for _ in range(5)],
    }


def exit_during_setup(*args, cancel, report_phase, **options):
    report_phase("setup")
    _exit(23)


def unavailable_worker(connection, *_):
    with connection:
        connection.send(("unavailable", "Test unavailable native runtime"))


def uncooperative_probe(marker):
    marker.write_text(str(getpid()), encoding="utf-8")
    sleep(60)


def native_warning_probe(crash):
    from ompl import util

    util.OMPL_WARN("F02 native file log probe")
    if crash:
        _exit(23)
    return {"status": "success", "cwd": getcwd()}


def test_seed_controls_validate_uint32_and_algorithm():
    validate_seed(None, "astar")
    validate_seed(2**32 - 1, "abitstar")
    for seed in (False, 0, 1.5, 2**32):
        with pytest.raises(ValueError, match="integer"):
            validate_seed(seed, "abitstar")
    with pytest.raises(ValueError, match="ABIT"):
        validate_seed(42, "dijkstra")


@native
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
    assert len({first["pid"], second["pid"], automatic["pid"], getpid()}) == 4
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


@native
def test_native_exit_returns_terminal_route_evidence_and_parent_recovers(tmp_path, monkeypatch):
    from test_abitstar import fixture

    grid, risk, endpoints, *_ = fixture()
    logbook = RouteLogbook(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(abitstar, "_solve_native", exit_during_setup)
        with logbook.record("test", {"algorithm": "abitstar", "random_seed": 42}) as finish:
            with abitstar_seed.request_seed("abitstar", 42):
                result = abitstar.plan_abitstar(grid, risk, endpoints)
            finish(result)
    assert result["status"] == "computational_failure"
    assert result["geometry"] is result["length_m"] is None
    assert result["native_worker"] == {"phase": "setup", "exit_code": 23}
    assert "0x00000017" in result["message"]
    assert result["randomness"]["applied_seed"] == 42
    with sqlite3.connect(logbook.path) as connection:
        applied = connection.execute(
            """SELECT route_runs.status, random_seed, failure_reason
               FROM route_evidence JOIN route_runs USING (run_id)"""
        ).fetchone()
    assert applied == ("computational_failure", 42, result["message"])
    monkeypatch.setattr(abitstar, "_load_ompl", lambda: pytest.fail("Parent imported native OMPL"))
    recovered = abitstar.plan_abitstar(grid, risk, endpoints, time_budget_s=0.5)
    assert recovered["status"] == "success", recovered


@native
@pytest.mark.skipif(platform != "win32", reason="Windows native log handling")
@pytest.mark.parametrize("crash", [False, True])
def test_native_warning_is_replayed_after_worker_exit(tmp_path, monkeypatch, caplog, crash):
    log_root = tmp_path / "日志"
    log_root.mkdir()

    def temporary_directory(**options):
        return TemporaryDirectory(dir=log_root, **options)

    monkeypatch.setattr(abitstar_seed, "TemporaryDirectory", temporary_directory)
    result = seeded_call(native_warning_probe, (crash,), {}, 42)
    assert result["status"] == ("computational_failure" if crash else "success"), result
    if crash:
        assert result["native_worker"]["exit_code"] == 23
    else:
        assert Path(result["cwd"]) == Path.cwd()
    assert caplog.text.count("F02 native file log probe") == 1
    assert list(log_root.iterdir()) == []


@native
@pytest.mark.parametrize("cancelled", [True, False])
def test_uncooperative_worker_is_reclaimed(tmp_path, monkeypatch, cancelled):
    marker = tmp_path / "pid"
    monkeypatch.setattr(abitstar_seed, "SEARCH_GRACE_S", 1.0)
    result = seeded_call(
        uncooperative_probe,
        (marker,),
        {},
        None,
        cancel=marker.exists if cancelled else None,
        search_budget_s=0,
    )
    assert result["status"] == ("cancelled" if cancelled else "resource_limit"), result
    pid = int(marker.read_text(encoding="utf-8"))
    assert pid not in [process.pid for process in active_children()]
