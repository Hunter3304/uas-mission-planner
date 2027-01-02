import json
import time
from importlib.resources import files
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from uas_planner.api.app import create_app
from uas_planner.api.planning import PlanningRequest
from uas_planner.core.geodata import checksum
from uas_planner.pedestrian.artifacts.exposure import COLLECTION
from uas_planner.pedestrian.exposure.profiles import MiTTimeProfile, profile_configuration
from uas_planner.planning import workflow
from uas_planner.planning.inputs import REFERENCE_A1, PlanningInputs, rate_tables
from uas_planner.storage import artifacts


@pytest.mark.parametrize(
    ("weights", "budget", "certified", "complete", "selected", "score", "status"),
    [
        ((1, 0), "6", True, True, 4, "4", "optimal"),
        ((0, 1), "6", True, True, 6, "1", "optimal"),
        ((0.1, 0.9), "6", False, False, 6, "1.5", "best_found"),
        ((0.5, 0.5), "6", True, True, 4, "3.5", "optimal"),
        ((0.1, 0.9), "5.999999999999999999", True, True, 4, "3.1", "best_found"),
        ((1, 0), "3", False, False, None, None, "search_limit_no_route"),
        ((1, 0), "3", True, True, None, None, "no_feasible_route"),
    ],
)
def test_dynamic_weighted_selection_and_geojson(
    weights, budget, certified, complete, selected, score, status
):
    mission = dict(zip(("distance_weight", "exposure_weight"), weights, strict=True))
    routes = [
        {
            "exact_objectives": [str(distance), str(exposure)],
            "distance_m": distance,
            "geometry": None,
        }
        for distance, exposure in [(4, 300), (6, 100)]
        if status != "no_feasible_route"
    ]
    result = workflow.select_dynamic_weighted_route(
        {"routes": routes, "optimizer_certified_exact_front": certified, "complete": complete},
        mission,
        budget,
    )
    run = {
        "id": "fixture",
        "dataset_id": "hannover",
        "stages": {},
        "request": {"approach": "dynamic-weighted-sum", "mission": mission},
        "result": result,
    }
    export = workflow.planning_geojson(run)
    assert export["metadata"]["weighted_sum"]["status"] == status
    assert len(result["routes"]) == len(export["features"]) == int(selected is not None)
    if selected is not None:
        route = export["features"][0]["properties"]
        assert route["distance_m"] == selected and route["weighted_score"] == score


def test_dynamic_weighted_request_requires_budget_and_positive_weight():
    mission = {
        "start_id": "start",
        "end_id": "end",
        "terrain_id": "terrain",
        "scenario": {"mission_start": "2027-01-01T15:59:10+01:00", "speed_m_s": 30},
    }
    request = {"approach": "dynamic-weighted-sum", "mission": mission}
    with pytest.raises(ValueError, match="positive distance budget"):
        PlanningRequest.model_validate(request)
    request["distance_budget_m"] = "14600"
    assert PlanningRequest.model_validate(request).mission.exposure_weight == 0.9
    mission.update(distance_weight=0, exposure_weight=0)
    with pytest.raises(ValueError, match="weight must be positive"):
        PlanningRequest.model_validate(request)


@pytest.mark.parametrize("a1_version", [REFERENCE_A1, "1" * 64])
def test_web_run_reuses_standalone_e_and_reports_missing_source_inputs(
    tmp_path, monkeypatch, a1_version
):
    study = tmp_path / "hannover-part1-v4"
    study.mkdir()
    (study / "study.json").write_text("{}", encoding="utf-8")
    (tmp_path / "terrain").mkdir()
    inputs = PlanningInputs(tmp_path, study)
    config_path = inputs.directory / "inputs.json"
    if a1_version != REFERENCE_A1:
        inputs.directory.mkdir(parents=True)
        config_path.write_text(json.dumps({"a1_version": a1_version}), encoding="utf-8")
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
            "D.1": {"artifact_version": a1_version},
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
        assert preview["reference_a1"] == a1_version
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
        if a1_version != REFERENCE_A1:
            config_path.write_text(json.dumps({"a1_version": REFERENCE_A1}), encoding="utf-8")
            assert "E" not in client.post(base + "/preview", json=payload).json()["artifacts"]
        assert client.post(url + "/retry").status_code == 202
        complete = wait_for("complete")
        assert complete["stages"]["A1"]["artifact_version"] == a1_version
        assert (
            client.get(url + "/result.geojson").json()["metadata"]["planning_run"]["id"]
            == complete["id"]
        )
        if a1_version != REFERENCE_A1:
            config_path.write_text(json.dumps({"a1_version": a1_version}), encoding="utf-8")
            (e_path / "manifest.json").unlink()
            d_version = "d" * 64
            d_path = inputs.collection(workflow.ASSIGNMENTS) / d_version
            d_path.mkdir(parents=True)
            (d_path / "manifest.json").write_text(
                json.dumps(
                    {"type": workflow.ASSIGNMENTS, "version": d_version, "provenance": demand}
                ),
                encoding="utf-8",
            )
            preview = client.post(base + "/preview", json=payload).json()
            assert preview["problems"] == []
            assert preview["artifacts"]["D"] == d_version and "E" not in preview["artifacts"]
    assert verified == [e_path, e_path]


def test_blocked_a1_publication_resumes_from_prepared_bundle(tmp_path, monkeypatch):
    study = tmp_path / "study"
    study.mkdir()
    (study / "study.json").write_text("{}", encoding="utf-8")
    inputs = PlanningInputs(tmp_path, study)
    planner = workflow.PlanningWorkflow(inputs, None, None)
    with monkeypatch.context() as blocked:

        def lock_directory(*_):
            raise PermissionError("fixture: directory is temporarily locked")

        blocked.setattr(Path, "rename", lock_directory)
        blocked.setattr(artifacts, "sleep", lambda _: None)
        with pytest.raises(artifacts.PublicationBlocked) as failed:
            with artifacts.staging_directory(
                inputs.logbook, workflow.CANDIDATES, retain_publication=True
            ) as staged:
                artifacts.publish_bundle(staged, {"type": workflow.CANDIDATES})

    assert (staged / "manifest.json").is_file()
    checkpoint = {"staging": staged.name, "version": failed.value.version}
    final = planner._resume_a1_publication(checkpoint)
    assert final.name == checkpoint["version"] and not staged.exists()
    assert planner._resume_a1_publication(checkpoint) == final
    inputs.remember_source_a1(final.name)
    assert inputs.a1_version == final.name
