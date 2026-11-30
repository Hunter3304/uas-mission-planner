import csv
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from uas_planner.api.app import create_app
from uas_planner.cli import main
from uas_planner.core import regional_routing
from uas_planner.storage.logbook import RouteLogbook, active_run, export_batch


def test_regional_api_logbook_and_export(tmp_path, monkeypatch):
    (tmp_path / "study").mkdir()
    route = {
        "status": "success",
        "geometry": {"type": "LineString", "coordinates": [[9.8, 52.4], [9.9, 52.4]]},
        "length_m": 7000,
        "pedestrian_exposure_m": 549.113,
        "cruise_time_s": 233.33333333333334,
        "objective_cost": 1194.2017,
        "source_preparation_ms": 400,
        "preparation_ms": 500,
        "planner_ms": 435,
        "runtime_ms": 956,
    }
    monkeypatch.setattr(regional_routing, "plan_regional_route", lambda *a, **k: route)
    body = {"start_id": "a", "end_id": "b", "scenario": {"speed_m_s": 30}}
    headers = {"X-UAS-Experiment-ID": "test-batch", "X-UAS-Case-ID": "case-1"}
    with TestClient(create_app(tmp_path)) as client:
        endpoint = "/api/datasets/study/study/route"
        assert client.post(endpoint, json=body, headers=headers).json() == route
        failure = client.post(endpoint, json={**body, "unknown": 42}, headers=headers)
        assert failure.status_code == 422

    logbook = RouteLogbook(tmp_path)
    saved, rejected = logbook.records("test-batch")
    assert saved["request"]["dataset_id"] == "study"
    assert saved["result"] == route
    assert rejected["attempt"] == 2
    assert rejected["status"] == "invalid_request"
    assert "Unknown regional route controls" in rejected["detail"]
    assert rejected["result"] is None
    output = tmp_path / "output"
    for _ in range(2):
        assert export_batch(logbook, "test-batch", output)["runs"] == 2
    with (output / "runs.csv").open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for field in ("length_m", "pedestrian_exposure_m", "cruise_time_s", "planner_ms", "runtime_ms"):
        assert float(rows[0][field]) == route[field]
        assert rows[1][field] == ""
    features = json.loads((output / "routes.geojson").read_text(encoding="utf-8"))["features"]
    assert len(features) == 1
    assert features[0]["id"] == rows[0]["run_id"] == saved["run_id"]
    assert features[0]["geometry"] == route["geometry"]
    assert logbook.records("test-batch") == [saved, rejected]
    assert rows[0]["route_id"] == saved["run_id"]
    assert json.loads(rows[0]["route_geometry"]) == route["geometry"]
    assert rows[0]["scenario_id"]
    assert rows[1]["failure_reason"] == rejected["detail"]


def test_logbook_appends_evidence_to_existing_database(tmp_path):
    logbook = RouteLogbook(tmp_path)
    with logbook.record("test", {"algorithm": "astar"}) as finish:
        finish({"status": "no_path_on_grid"})
    with sqlite3.connect(logbook.path) as connection:
        connection.execute("DROP TABLE route_evidence")
        connection.execute("DROP TABLE route_artifacts")
    with logbook.record("test", {"algorithm": "abitstar", "time_budget_s": 30}) as finish:
        run = active_run()
        run.artifact("flight_graph", "inapplicable", detail="Continuous-space search.")
        run.seed({"requested_seed": 12345, "applied_seed": 12345, "status": "applied"})
        with sqlite3.connect(logbook.path) as connection:
            assert connection.execute("SELECT random_seed FROM route_evidence").fetchone() == (
                12345,
            )
        finish({"status": "timeout", "message": "Search budget elapsed."})
    assert active_run() is None
    assert len(logbook.records()) == 2
    with sqlite3.connect(logbook.path) as connection:
        assert connection.execute(
            "SELECT random_seed, computational_budget, computational_budget_unit, failure_reason "
            "FROM route_evidence WHERE run_id = ?",
            (run.run_id,),
        ).fetchone() == (12345, 30, "s", "Search budget elapsed.")
        assert connection.execute(
            "SELECT run_id, role, status FROM route_artifacts WHERE role = 'flight_graph'"
        ).fetchone() == (
            run.run_id,
            "flight_graph",
            "inapplicable",
        )


def test_concurrent_attempts_and_interruption(tmp_path):
    def attempt(_index):
        logbook = RouteLogbook(tmp_path)
        with logbook.record("test", {}, experiment_id="batch", case_id="case") as finish:
            finish({"status": "resource_limit", "message": "Timed out."})

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(attempt, range(18)))
    logbook = RouteLogbook(tmp_path)
    with pytest.raises(KeyboardInterrupt), logbook.record("test", {}):
        raise KeyboardInterrupt
    # A process that exits without recording a result leaves a resumable start row.
    with logbook.record("test", {}):
        assert logbook.records()[-1]["status"] == "running"
    rows = logbook.records("batch")
    assert sorted(row["attempt"] for row in rows) == list(range(1, 19))
    assert len({row["run_id"] for row in rows}) == 18
    assert all(row["status"] == "resource_limit" for row in rows)
    assert logbook.records()[-2]["status"] == "interrupted"


def test_storage_failure_is_reported_by_api(tmp_path):
    (tmp_path / ".logbuch").write_text("This file prevents creation of the directory.")
    with TestClient(create_app(tmp_path)) as client:
        response = client.post("/api/datasets/study/study/route", json={})
    assert response.status_code == 503
    assert "Route logbook storage failed" in response.json()["detail"]


def test_regional_cli_shares_configured_logbook(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("UAS_DATA_DIR", str(tmp_path / "data-root"))
    scenario = tmp_path / "scenario.json"
    scenario.write_text('{"agl_m": 100}', encoding="utf-8")
    result = {"status": "no_path_on_grid", "message": "No valid route."}
    monkeypatch.setattr(regional_routing, "plan_regional_route", lambda *a, **k: result)
    assert (
        main(
            [
                "study-route",
                str(tmp_path / "study"),
                "--scenario",
                str(scenario),
                "--start-id",
                "a",
                "--end-id",
                "b",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out) == result
    row = RouteLogbook().records()[0]
    assert row["entry_point"] == "regional_cli"
    assert row["request"]["scenario"] == {"agl_m": 100}
    assert row["status"] == "no_path_on_grid"
