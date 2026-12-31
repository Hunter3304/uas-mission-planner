import json
import time
from importlib.resources import files
from types import SimpleNamespace

from fastapi.testclient import TestClient

from uas_planner.api.app import create_app
from uas_planner.core.geodata import checksum
from uas_planner.pedestrian.artifacts.exposure import COLLECTION
from uas_planner.pedestrian.exposure.profiles import MiTTimeProfile, profile_configuration
from uas_planner.planning import workflow
from uas_planner.planning.inputs import REFERENCE_A1, PlanningInputs, rate_tables


def test_web_run_reuses_standalone_e_and_reports_missing_source_inputs(tmp_path, monkeypatch):
    study = tmp_path / "hannover-part1-v4"
    study.mkdir()
    (study / "study.json").write_text("{}", encoding="utf-8")
    (tmp_path / "terrain").mkdir()
    inputs = PlanningInputs(tmp_path, study)
    e_version = "e" * 64
    e_path = inputs.collection(COLLECTION) / e_version
    e_path.mkdir(parents=True)
    config = files("uas_planner.acquisition").joinpath("config", "distance_impedance.json")
    demand = {
        "grid_key": "test-grid",
        "study_sha256": inputs.study_hash,
        "model_history": [
            {
                "stage": "D",
                "model": "M4",
                "parameters": {
                    "distance_decay_config": {"sha256": checksum(config)},
                    "distance_decay_exponent": 1.297,
                    "distance_decay_function": "inverse_power",
                },
            }
        ],
        "upstream": {
            "H": {"artifact_version": "a" * 64},
            "D.1": {"artifact_version": REFERENCE_A1},
            "destination_attractiveness": {
                "artifact_version": "b" * 64,
                "profile": "full_destination_scenario",
                "implementation_version": 3,
                "inputs": {path.name: checksum(path) for path in rate_tables()},
            },
        },
        "walking_network": {"artifact_version": "c" * 64},
    }
    e_manifest = {
        "type": COLLECTION,
        "version": e_version,
        "provenance": {
            "grid_key": demand["grid_key"],
            "study_sha256": inputs.study_hash,
            "upstream": {"D": {"artifact_version": "d" * 64, "provenance": demand}},
            "model_history": [
                {
                    "stage": "E",
                    "model": "E0",
                    "parameters": {
                        "time_profile": profile_configuration(MiTTimeProfile()),
                    },
                }
            ],
        },
    }
    (e_path / "manifest.json").write_text(json.dumps(e_manifest), encoding="utf-8")
    verified = []
    monkeypatch.setattr(workflow, "verify_artifact", lambda path: verified.append(path))
    monkeypatch.setattr(
        workflow, "load_exposure", lambda path, **_: SimpleNamespace(directory=path)
    )
    monkeypatch.setattr(workflow, "save_optimization", lambda *_: tmp_path / ("f" * 64))
    calls = []

    def optimize(exposure, domain, mission, *, solver):
        assert exposure.directory == e_path and domain.directory == study
        assert mission["scenario"]["mission_start"] == "2026-10-07T15:59:30+02:00"
        assert solver == "astar"
        calls.append(exposure.directory)
        if len(calls) == 1:
            raise ValueError("fixture failure")
        return {"status": "no_path", "message": "fixture"}

    monkeypatch.setattr(workflow, "optimize_routes", optimize)
    with TestClient(create_app(tmp_path)) as client:
        base = "/api/datasets/hannover-part1-v4/study/planning"
        payload = {
            "mission": {
                "start_id": "start",
                "end_id": "end",
                "terrain_id": "terrain",
                "scenario": {"mission_start": "2026-10-07T15:59:30+02:00", "speed_m_s": 30},
            }
        }
        preview = client.post(base + "/preview", json=payload).json()
        assert preview["problems"] == [] and preview["artifacts"]["E"] == e_version
        source = client.post(base + "/preview", json={**payload, "preparation": "source"}).json()
        assert any("municipal boundaries" in problem for problem in source["problems"])
        response = client.post(base + "/runs", json=payload)
        assert response.status_code == 202
        url = base + "/runs/" + response.json()["id"]

        def wait_for(state):
            for _ in range(100):
                result = client.get(url).json()
                if result["state"] == state:
                    return result
                time.sleep(0.01)
            raise AssertionError(result)

        failed = wait_for("failed")
        assert failed["error"] == "fixture failure" and failed["stages"]["E"]["state"] == "reused"
        assert client.post(url + "/retry").status_code == 202
        complete = wait_for("complete")
        assert complete["stages"]["A1"]["artifact_version"] == REFERENCE_A1
        assert (
            client.get(url + "/result.geojson").json()["metadata"]["planning_run"]["id"]
            == complete["id"]
        )
    assert verified == [e_path, e_path]
