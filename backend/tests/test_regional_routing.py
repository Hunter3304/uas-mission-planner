"""Independent costs, constraints, shared adapters and explicit regional outcomes."""

import json
from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pyproj import Transformer
from shapely.geometry import LineString, Point, box, mapping
from shapely.ops import transform

from uas_planner.acquisition.pedestrian_exposure import ExposureResult, save_exposure
from uas_planner.acquisition.pedestrian_optimization import FlightDomain, optimize_routes
from uas_planner.cli import main
from uas_planner.core import pedestrian_routing
from uas_planner.core import regional_routing as routing
from uas_planner.core.geodata import checksum, write_json
from uas_planner.core.mid_profiles import window_metadata
from uas_planner.core.routing import route_geojson
from uas_planner.legacy.risk import RiskModel


@pytest.fixture
def planner(monkeypatch):
    reverse = Transformer.from_crs(25832, 4326, always_xy=True).transform

    class FixtureConstraints:
        def __init__(self, directory, scenario, **kwargs):
            self.terrain = SimpleNamespace(close=lambda: None)
            self.scenario = deepcopy(scenario)
            self.boundary = box(500000, 5800000, 500400, 5800400)
            self.manifest = {
                "config": {
                    "locations": [
                        {"id": ident, "longitude": reverse(x, y)[0], "latitude": reverse(x, y)[1]}
                        for ident, x, y in (("a", 500025, 5800225), ("b", 500375, 5800225))
                    ]
                }
            }
            self.provenance = {
                "synthetic": True,
                "model_signature": "synthetic-regional-test",
                "scenario": self.scenario,
                "osm_sha256": "synthetic-regional-test",
            }
            self.queries = []
            self.forced = None

        def check(self, coordinates, mode="strict"):
            self.queries.append(coordinates)
            points = [
                Transformer.from_crs(4326, 25832, always_xy=True).transform(*p) for p in coordinates
            ]
            geometry = Point(points[0]) if len(points) == 1 else LineString(points)
            state = self.forced or ("permitted" if self.boundary.covers(geometry) else "blocked")
            return {
                "state": state,
                "blocked": [{"reason": "synthetic blocked"}] if state == "blocked" else [],
                "unresolved": [{"reason": "synthetic missing terrain"}]
                if state == "unresolved"
                else [],
                "assumptions": [],
            }

        def risk_model(self, **kwargs):
            kwargs.pop("mode", None)
            kwargs.pop("search_boundary", None)
            return RiskModel(
                {
                    "type": "FeatureCollection",
                    "features": [
                        {
                            "type": "Feature",
                            "geometry": mapping(
                                transform(reverse, box(500100, 5800100, 500300, 5800300))
                            ),
                            "properties": {"building": "hospital"},
                        }
                    ],
                },
                mapping(transform(reverse, self.boundary)),
                safety_distance_m=self.scenario.get("clearance_m", 0),
                **kwargs,
            )

        def paper_features(self, mode):
            return [(box(500100, 5800100, 500300, 5800300), {"building": "hospital"}, "building/1")]

    monkeypatch.setattr(routing, "RegionalConstraints", FixtureConstraints)
    result = routing.RegionalPlanner(
        "unused",
        {
            "agl_m": 100,
            "speed_m_s": 30,
            "clearance_m": 0,
            "mission_start": "2026-10-07T08:00:00+02:00",
            "mission_end": "2026-10-07T08:20:00+02:00",
        },
    )

    def population(*args, **kwargs):
        from math import ceil, floor

        from uas_planner.core.geodata import signature

        boundary = result.constraints.boundary
        x0, y0, x1, y1 = boundary.bounds
        spacing = kwargs.get("cell_m", 250)
        x0, y0 = floor(x0 / spacing) * spacing, floor(y0 / spacing) * spacing
        cells = []
        for row in range(ceil((y1 - y0) / spacing)):
            for col in range(ceil((x1 - x0) / spacing)):
                g = box(
                    x0 + col * spacing,
                    y0 + row * spacing,
                    x0 + (col + 1) * spacing,
                    y0 + (row + 1) * spacing,
                ).intersection(boundary)
                if g.area:
                    cells.append((g, f"population{spacing}:{row}:{col}", 0))
        return SimpleNamespace(
            metadata={
                "identity": signature(mapping(boundary)),
                "study_boundary_metric": mapping(boundary),
                "cell_size_m": spacing,
                "normalization_scope": "complete_saved_study",
            },
            metric_cells=cells,
        )

    monkeypatch.setattr(routing, "prepare_population_surface", population)
    return result


def test_weighted_graph_agreement_and_distance_baseline(planner):
    options = {"cell_m": 50, "background_cost": 0}
    a = planner.plan("a", "b", algorithm="astar", **options)
    d = planner.plan("a", "b", algorithm="dijkstra", **options)
    baseline = planner.plan("a", "b", objective="distance", **options)
    assert a["status"] == d["status"] == baseline["status"] == "success"
    assert a["independent_validation"]
    assert a["objective_cost"] == pytest.approx(d["objective_cost"])
    assert a["objective_cost"] == pytest.approx(0.9 * a["risk_length_cost"] + 0.1 * a["length_m"])
    risk = planner.constraints.risk_model(background_cost=0)
    path = baseline["geometry"]["coordinates"]
    assert a["building_length_cost"] < sum(
        risk.evaluate([u, v])["risk_length_cost"] for u, v in zip(path, path[1:])
    )
    assert a["length_m"] > baseline["length_m"]
    assert a["cruise_time_s"] == pytest.approx(a["length_m"] / 30)
    assert json.loads(json.dumps(route_geojson(a)))["metadata"]["mission"]["start_id"] == "a"


@pytest.mark.parametrize("algorithm", ["astar", "dijkstra", "abitstar"])
def test_unresolved_and_blocked_preflight(planner, algorithm):
    planner.constraints.forced = "unresolved"
    result = planner.plan("a", "b", algorithm=algorithm)
    assert result["status"] == "unresolved_input" and result["planner_ms"] == 0
    planner.constraints.forced = "blocked"
    assert planner.plan("a", "b", algorithm=algorithm)["status"] == "invalid_endpoint"


@pytest.mark.skipif(find_spec("ompl") is None, reason="Optional native OMPL absent")
def test_native_shared_checker_and_validation(planner):
    result = planner.plan("a", "b", algorithm="abitstar", background_cost=0, time_budget_s=0.5)
    assert result["status"] == "success"
    assert result["independent_validation"]
    assert result["geometry"]["coordinates"][0] == result["start"]
    assert result["randomness"]["seed_supported"] is True
    assert result["randomness"]["applied_seed"] == result["randomness"]["selected_seed"]


@pytest.mark.parametrize(
    "algorithm",
    [
        "astar",
        "dijkstra",
        pytest.param(
            "abitstar",
            marks=pytest.mark.skipif(
                find_spec("ompl") is None, reason="Optional native OMPL absent"
            ),
        ),
    ],
)
@pytest.mark.parametrize(("distance_weight", "exposure_weight"), [(0.25, 1.75), (0, 2), (2, 0)])
def test_pedestrian_routes_keep_exact_coordinates_and_weights(
    planner, monkeypatch, algorithm, distance_weight, exposure_weight
):
    boundary = planner.constraints.boundary
    product = {
        "version": "fixture",
        "study_sha256": "fixture-study",
        "cells": [
            {
                "id": "covered",
                "area_m2": boundary.area,
                "geometry": mapping(transform(planner.reverse, boundary)),
            }
        ],
        "windows": {"08-10": {"mean_people": [boundary.area / 10000]}},
    }
    monkeypatch.setattr(
        pedestrian_routing, "read_pedestrian_product", lambda _: (product, "fixture")
    )
    planner.constraints.scenario["mission_start"] = "2026-10-07T08:00:00+02:00"
    start = list(planner.reverse(500043, 5800227))
    end = list(planner.reverse(500346, 5800251))
    result = planner.plan(
        "a",
        "b",
        algorithm=algorithm,
        objective="pedestrian_exposure",
        start_coordinate=start,
        end_coordinate=end,
        distance_weight=distance_weight,
        exposure_weight=exposure_weight,
        cell_m=100,
        time_budget_s=1,
    )
    assert result["status"] == "success", result.get("message")
    coordinates = result["geometry"]["coordinates"]
    assert coordinates[0] == start and coordinates[-1] == end
    assert result["independent_validation"]
    assert result["effective_weights"] == {
        "distance": distance_weight,
        "pedestrian_exposure": exposure_weight,
    }
    assert result["pedestrian_exposure_m"] == pytest.approx(result["length_m"])
    assert result["objective_cost"] == pytest.approx(2 * result["length_m"])
    assert (
        route_geojson(result)["features"][0]["properties"]["effective_weights"]
        == result["effective_weights"]
    )


def test_standalone_o0_uses_explicit_version_and_respects_missing_density(
    planner, tmp_path, monkeypatch, capsys
):
    monkeypatch.delenv("UAS_DATA_DIR", raising=False)

    def reject_active_snapshot(*_):
        pytest.fail("O0 must score the saved exposure bundle.")

    monkeypatch.setattr(pedestrian_routing, "read_pedestrian_product", reject_active_snapshot)
    study = tmp_path / "study"
    study.mkdir()
    (study / "study.json").write_text("{}", encoding="utf-8")
    study_hash = checksum(study / "study.json")
    boundary = planner.constraints.boundary
    crossing = box(500160, 5800200, 500240, 5800250)
    logbook = tmp_path / ".logbuch"

    def exposure(factor, unresolved=False):
        cells, people = [], []
        for cell_id, geometry in (("crossing", crossing), ("outer", boundary.difference(crossing))):
            unknown = unresolved and cell_id == "crossing"
            cells.append(
                {
                    "cell_id": cell_id,
                    "geometry": geometry.wkb,
                    "area_m2": geometry.area,
                    "population": 0.0,
                    "uncertain_path_shelter": unknown,
                    "baseline_coverage_reason": "uncertain_path_shelter" if unknown else None,
                }
            )
            people.append(None if unknown else geometry.area * factor / 10_000)
        provenance = {
            "stage": "E",
            "model_history": [
                {"stage": "H", "model": "H0", "parameters": {"factor": factor}},
                {"stage": "D", "model": "D0"},
                {"stage": "E", "model": "E0"},
            ],
            "study_sha256": study_hash,
            "grid_key": "fixture",
            "crs": "EPSG:25832",
            "density_unit": "people/km2",
            "timezone": "Europe/Berlin",
        }
        windows = {
            "08-10": {
                **window_metadata("08-10"),
                "mean_people": people,
                "ledger": {"budget": 0.0, "unallocated": 0.0},
            }
        }
        return save_exposure(
            ExposureResult(provenance, cells, windows, {}, {"08-10": 0.0}, 0, 0, 0),
            logbook,
        )

    baseline, adjusted, with_gap = exposure(1), exposure(1.2), exposure(1, unresolved=True)
    scenario = {
        **planner.constraints.scenario,
        "mission_start": "2026-10-07T08:00:00+02:00",
        "mission_end": "2026-10-07T08:20:00+02:00",
    }
    request = {
        "scenario": scenario,
        "start_id": "a",
        "end_id": "b",
        "cell_m": 50,
        "duration_mode": "explicit",
    }
    first = optimize_routes(baseline, FlightDomain(study), request)
    assert first["status"] == "success"
    assert first["pedestrian_exposure"]["artifact_version"] == baseline.name
    assert first["pedestrian_exposure_m"] == pytest.approx(first["length_m"])
    assert first["independent_validation"]

    scenario_path = tmp_path / "scenario.json"
    write_json(scenario_path, scenario)
    assert (
        main(
            [
                "study-pedestrian-optimize",
                str(study),
                "--exposure-bundle",
                str(adjusted),
                "--scenario",
                str(scenario_path),
                "--start-id",
                "a",
                "--end-id",
                "b",
                "--approach",
                "O0",
                "--solver",
                "dijkstra",
                "--duration-mode",
                "explicit",
                "--cell-m",
                "50",
            ]
        )
        == 0
    )
    summary = json.loads(capsys.readouterr().out)
    bundle = Path(summary["artifact_path"])
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    exported = json.loads((bundle / "route.json").read_bytes())
    geojson = json.loads((bundle / "route.geojson").read_bytes())
    assert summary["status"] == "success"
    assert summary["pedestrian_exposure_m"] == pytest.approx(1.2 * first["pedestrian_exposure_m"])
    assert summary["objective_cost"] == pytest.approx(
        0.1 * summary["length_m"] + 0.9 * summary["pedestrian_exposure_m"]
    )
    provenance = manifest["provenance"]
    assert provenance == exported["provenance"] == geojson["metadata"]["provenance"]
    assert [entry["model"] for entry in provenance["model_history"]] == ["H0", "D0", "E0", "O0"]
    assert provenance["upstream"]["E"]["artifact_version"] == adjusted.name
    assert provenance["model_history"][-1]["parameters"]["solver"] == "dijkstra"
    assert exported["prepared_identity"] != first["prepared_identity"]
    for filename in ("route.json", "route.geojson"):
        assert manifest["files"][filename]["sha256"] == checksum(bundle / filename)

    detour = optimize_routes(with_gap, FlightDomain(study), request)
    assert detour["status"] == "success"
    assert detour["length_m"] > first["length_m"]
    assert detour["independent_validation"]
    metric = LineString([planner.forward(*point) for point in detour["geometry"]["coordinates"]])
    assert metric.intersection(crossing).length <= pedestrian_routing.CONTACT_M

    with pytest.raises(ValueError, match="Unsupported route optimization approach: O1"):
        optimize_routes(baseline, FlightDomain(study), request, approach="O1")
    (study / "study.json").write_text('{"different":true}', encoding="utf-8")
    with pytest.raises(ValueError, match="different study"):
        optimize_routes(baseline, FlightDomain(study), request)


@pytest.mark.parametrize(
    ("distance_weight", "exposure_weight", "message"),
    [(0, 0, "positive"), (-1, 1, "Distance weight"), (1, None, "Exposure weight")],
)
def test_invalid_pedestrian_weights(planner, distance_weight, exposure_weight, message):
    with pytest.raises(ValueError, match=message):
        planner.plan(
            "a",
            "b",
            objective="pedestrian_exposure",
            distance_weight=distance_weight,
            exposure_weight=exposure_weight,
        )


def test_grid_limit_and_inputs(planner):
    assert planner.plan("a", "b", cell_m=0.1, objective="distance")["status"] == "resource_limit"
    with pytest.raises(ValueError):
        planner.plan("missing", "b")
    with pytest.raises(ValueError):
        planner.plan("a", "b", time_budget_s=61)


def test_subdivision_checks_entire_motion(planner):
    reverse = planner.reverse
    planner.check([reverse(500000, 5800000), reverse(502000, 5802000)], "research")
    assert len(planner.constraints.queries) == 6
    for piece in planner.constraints.queries:
        line = transform(planner.forward, LineString(piece))
        assert line.length <= 500.000001


@pytest.mark.parametrize("cruise_power_w", [None, 600])
def test_api_and_cli_share_core(planner, tmp_path, monkeypatch, capsys, cruise_power_w):
    from uas_planner.api.app import create_app
    from uas_planner.cli import main

    monkeypatch.setattr(routing, "RegionalPlanner", lambda *a, **kw: planner)
    if cruise_power_w is not None:
        planner.constraints.scenario["cruise_power_w"] = cruise_power_w
    (tmp_path / "study").mkdir()
    request = {
        "scenario": planner.constraints.scenario,
        "start_id": "a",
        "end_id": "b",
        "cell_m": 50,
        "background_cost": 0,
    }
    with TestClient(create_app(tmp_path)) as client:
        result = client.post("/api/datasets/study/study/route", json=request)
        assert result.status_code == 200 and result.json()["status"] == "success"
        version = result.json()["graph_version"]
        selected_edges = result.json()["edge_ids"]
        exported = client.post("/api/datasets/study/study/route", json={**request, "export": True})
        assert exported.json()["metadata"]["objective_cost"] == pytest.approx(
            result.json()["objective_cost"]
        )
        assert (
            client.post(
                "/api/datasets/study/study/route", json={**request, "terrain_id": "../escape"}
            ).status_code
            == 404
        )
    import pyarrow.parquet as pq

    graph = tmp_path / ".logbuch" / "artifacts" / "flight-graphs" / version
    nodes = pq.read_table(graph / "flight_nodes.parquet").to_pylist()
    edges = pq.read_table(graph / "flight_edges.parquet").to_pylist()
    assert {node["node_id"] for node in nodes if node["is_start"] or node["is_end"]} == {
        "start",
        "end",
    }
    assert set(selected_edges) <= {edge["edge_id"] for edge in edges}
    speed = request["scenario"]["speed_m_s"]
    assert json.loads((graph / "manifest.json").read_text())["nominal_flight_parameters"] == {
        "speed_m_s": speed,
        "cruise_power_w": cruise_power_w,
    }
    for edge in edges:
        assert edge["nominal_duration_s"] == pytest.approx(edge["length_m"] / speed, abs=1e-8)
        if cruise_power_w is None:
            assert edge["nominal_energy_wh"] is None
        else:
            assert edge["nominal_energy_wh"] == pytest.approx(
                edge["nominal_duration_s"] * cruise_power_w / 3600
            )
    if cruise_power_w is not None:
        assert result.json()["nominal_energy_wh"] == pytest.approx(
            result.json()["cruise_time_s"] * cruise_power_w / 3600
        )
    scenario = tmp_path / "scenario.json"
    scenario.write_text(json.dumps(request["scenario"]))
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
                "--cell-m",
                "50",
                "--background-cost",
                "0",
            ]
        )
        == 0
    )
    assert json.loads(capsys.readouterr().out)["objective_cost"] == pytest.approx(
        result.json()["objective_cost"]
    )


def test_independent_validation_rejects_corruption(planner, monkeypatch):
    original = routing.plan_route

    def corrupt(*args, **kwargs):
        result = original(*args, **kwargs)
        result["objective_cost"] += 1
        return result

    monkeypatch.setattr(routing, "plan_route", corrupt)
    result = planner.plan("a", "b", cell_m=50, background_cost=0)
    assert result["status"] == "computational_failure"
    assert result["geometry"] is None and result["length_m"] is None


def test_speed_changes_only_time_and_same_site(planner):
    a = planner.plan("a", "b", cell_m=50, objective="distance")
    planner.constraints.scenario["speed_m_s"] = 35
    b = planner.plan("a", "b", cell_m=50, objective="distance")
    assert a["geometry"] == b["geometry"] and a["objective_cost"] == b["objective_cost"]
    assert b["cruise_time_s"] == pytest.approx(b["length_m"] / 35)
    same = planner.plan("a", "a", cell_m=50, objective="distance")
    assert same["status"] == "success" and same["length_m"] == 0


def test_preparation_deadline_is_explicit(planner, monkeypatch):
    ticks = iter([0, 31])
    monkeypatch.setattr(routing, "perf_counter", lambda: next(ticks))
    grid, reason = planner.grid({}, 50, "strict", lambda points: "permitted")
    assert grid is None and "30 seconds" in reason


def test_native_unavailability_and_zero_budget(planner, monkeypatch):
    from test_abitstar_seed import unavailable_worker

    from uas_planner.core import abitstar_seed

    monkeypatch.setattr(abitstar_seed, "_worker", unavailable_worker)
    result = planner.plan("a", "b", algorithm="abitstar", objective="distance")
    assert result["status"] == "planner_unavailable"
    assert (
        planner.plan("a", "b", algorithm="abitstar", objective="distance", time_budget_s=0)[
            "status"
        ]
        == "timeout"
    )


def test_explicit_endpoint_override_is_validated_and_exported(planner):
    original = planner.constraints.manifest["config"]["locations"][0]
    override = list(planner.reverse(500040, 5800200))
    result = planner.plan("a", "b", objective="distance", cell_m=50, start_coordinate=override)
    assert result["status"] == "success"
    assert result["geometry"]["coordinates"][0] == override
    assert result["endpoint_overrides"]["start"] == override
    assert result["catalog_endpoints"]["start"] == [original["longitude"], original["latitude"]]
    with pytest.raises(ValueError):
        planner.plan("a", "b", start_coordinate=[190, 52])
    assert planner.plan("a", "b", start_coordinate=[9, 52])["status"] == "invalid_endpoint"


def test_corridor_expands_after_no_path_and_reports_attempts(planner, monkeypatch):
    original = routing.plan_route
    calls = 0

    def first_failure(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return {
                "status": "no_path_on_grid",
                "message": "Initial corridor has no path.",
                "geometry": None,
                "length_m": None,
                "objective_cost": None,
                "risk_length_cost": None,
            }
        return original(*args, **kwargs)

    monkeypatch.setattr(routing, "plan_route", first_failure)
    result = planner.plan("a", "b", objective="distance", cell_m=50, corridor_margin_m=100)
    assert result["status"] == "success"
    assert len(result["search_attempts"]) == 2
    assert result["independent_validation"]
    assert "message" not in result
