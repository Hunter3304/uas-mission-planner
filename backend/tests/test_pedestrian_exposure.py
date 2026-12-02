import json
from contextlib import nullcontext
from math import fsum
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from shapely.geometry import Point, box, mapping

from uas_planner.acquisition import pedestrian, pedestrian_inputs
from uas_planner.acquisition.pedestrian import product_path, write_product
from uas_planner.api.app import create_app
from uas_planner.core.geodata import checksum
from uas_planner.core.mid_profiles import (
    DURATION_BINS,
    WINDOWS,
    expected_minutes,
    mean_interval_overlap,
    window_metadata,
)
from uas_planner.core.pedestrian_exposure import (
    DISTANCE_DECAY_M,
    MODEL_VERSION,
    allocate,
    nearby_destinations,
)
from uas_planner.storage.artifacts import pedestrian_reference


def test_public_timing_partitions_a_day_and_credits_window_overlap():
    base = expected_minutes()
    assert sum(window_metadata(key)["minutes"] for key in WINDOWS) == 1440
    assert tuple(base) == tuple(WINDOWS)
    assert window_metadata("22-05")["overnight"] is True
    assert mean_interval_overlap(0, 60, 30, 60, 90) == pytest.approx(7.5)
    assert mean_interval_overlap(22 * 60, 24 * 60, 60, 24 * 60, 25 * 60) == pytest.approx(15)
    assert fsum(base.values()) == pytest.approx(
        fsum(((lo + hi) / 2 if hi is not None else 90) * p / 100 for lo, hi, p in DURATION_BINS)
    )
    assert fsum(expected_minutes(120).values()) - fsum(
        expected_minutes(60).values()
    ) == pytest.approx(60 * DURATION_BINS[-1][2] / 100)


def test_spatial_allocation_reconciles_outdoor_covered_outside_and_unavailable():
    cells = [
        (box(0, -10, 50, 10), "origin", 50),
        (box(50, -10, 75, 10), "outdoor", 0),
        (box(75, -10, 100, 10), "unknown", None),
        (box(300, -10, 350, 10), "unconnected", 10),
    ]
    graph = nx.Graph()
    for start in (25, 50, 75, 100):
        graph.add_edge(
            (start, 0, "0"),
            (start + 25, 0, "0"),
            length=25,
            shelter="covered" if start == 25 else "outdoor",
        )
    placements, unavailable, diagnostics = allocate(
        cells, [60, 0, 0, 10], graph, [(Point(125, 0), ("work",))]
    )
    values, ledger = placements[DISTANCE_DECAY_M]
    assert values == [0, 15, None, None]
    assert unavailable == {2: "ghsl_coverage", 3: "no_mapped_connection"}
    assert diagnostics["unresolved_origin_daily_departures"] == {"no_mapped_connection": 10}
    assert ledger == pytest.approx(
        {
            "budget": 70,
            "outdoor_in_region": 15,
            "covered": 15,
            "unallocated": 25,
            "outside_region": 15,
        }
    )


def test_capture_keeps_repeated_covered_and_outside_walking_segments():
    graph = nx.Graph()
    nodes = [(1, 0, "0"), (12, 0, "1"), (12, 2, "1"), (3, 2, "0")]
    for (a, b), length, shelter in zip(
        zip(nodes, nodes[1:]), [11, 2, 9], ["covered", "uncertain", "outdoor"], strict=True
    ):
        graph.add_edge(a, b, length=length, shelter=shelter)
    cells = [(box(0, -1, 2, 1), "origin", 10), (box(2, -1, 10, 3), "walk", 0)]
    recorded = []
    allocate(
        cells,
        [12, 0],
        graph,
        [(Point(3, 2), ("work", "leisure"))],
        capture=lambda path, pieces: recorded.append((path, list(pieces))),
    )
    ((path, pieces),) = recorded
    assert path["destination_type"] == ["leisure", "work"]
    assert path["daily_trips"] == 12
    assert path["path_length_m"] == 22
    assert fsum(piece["segment_length_m"] for piece in pieces) == pytest.approx(22)
    assert [piece["segment_status"] for piece in pieces if piece["cell_id"] == "walk"] == [
        "covered",
        "outdoor",
    ]
    assert any(
        piece["segment_status"] == "outside" and piece["shelter_status"] == "uncertain"
        for piece in pieces
    )


def test_candidate_cap_uses_network_distance_and_deterministic_ties():
    origin = (0, 0, "0")
    nearest = (40, 0, "0")
    tie_first, tie_second = (-30, 0, "0"), (30, 0, "0")
    limit, beyond = (3, 0, "0"), (2, 0, "0")
    graph = nx.Graph()
    for node, distance in (
        (beyond, 2501),
        (tie_second, 50),
        (nearest, 40),
        (tie_first, 50),
        (limit, 2500),
    ):
        graph.add_edge(origin, node, length=distance)
    destinations = dict.fromkeys(graph, 1)
    for cap, expected in (
        (2, [nearest, tie_first]),
        (20, [nearest, tie_first, tie_second, limit]),
    ):
        chosen, _ = nearby_destinations(graph, origin, destinations, max_destinations=cap)
        assert [node for _, node, _ in chosen] == expected


def test_municipal_allocations_distinguish_partial_and_missing_population(tmp_path, monkeypatch):
    workbook, bounds = tmp_path / "workbook", tmp_path / "boundaries"
    for path in (workbook, bounds):
        path.write_text("fixture", encoding="utf-8")
    population = SimpleNamespace(
        metric_population_cells=[
            (box(550000, 5800000, 550010, 5800010), "partial", None),
            (box(550010, 5800000, 550020, 5800010), "missing", None),
            (box(550020, 5800000, 550030, 5800010), "zero", 0),
        ],
        metadata={
            "observed_estimated_people": 10,
            "study_boundary_metric": mapping(box(550000, 5800000, 550030, 5800010)),
        },
    )
    west, east = "01234567", "01234568"
    boundaries = {
        west: box(550000, 5800000, 550005, 5800010),
        east: box(550005, 5800000, 550030, 5800010),
    }
    monkeypatch.setattr(
        pedestrian_inputs,
        "municipal_boundaries",
        lambda *_: (boundaries, dict.fromkeys(boundaries, "Municipality"), 0, 0),
    )
    monkeypatch.setattr(pedestrian_inputs, "municipal_rates", lambda *_: {west: 0.6, east: 0.5})
    monkeypatch.setattr(pedestrian_inputs.rasterio, "open", lambda *_: nullcontext())
    aggregates = iter((people, area) for people, area in ((10, 50), (10, 50), (0, 0), (0, 0)))

    def counts(*_, **__):
        people, area = next(aggregates)
        return {"observed_estimated_people": people, "known_area_m2": area}

    monkeypatch.setattr(pedestrian_inputs, "aggregate_native", counts)
    shares = {}
    departures, _ = pedestrian_inputs.estimate_departures(
        population, "raster", workbook, bounds, "fixture", capture_shares=shares.__setitem__
    )
    assert departures == [6, 0, 0]
    assert {
        cell: [(row["municipality_id"], row["daily_trips"]) for row in rows]
        for cell, rows in shares.items()
    } == {"partial": [(west, 6), (east, None)], "missing": [(east, None)], "zero": [(east, 0)]}


def test_preparation_links_default_and_exports_alternative_bundle(tmp_path, monkeypatch):
    monkeypatch.delenv("UAS_DATA_DIR", raising=False)
    study = tmp_path / "hannover"
    study.mkdir()
    (study / "study.json").write_text('{"config":{"region_id":"hannover-lehrte-5km"}}')
    raster = study / "population.tif"
    raster.write_bytes(b"mock GHSL")
    cells = [
        (box(-2, -2, 2, 2), "residential", 30),
        (box(22, -2, 28, 2), "zero", 0),
        (box(498, -2, 502, 2), "orphan", 10),
        (box(38, -2, 42, 2), "partial", None),
        (box(43, -2, 47, 2), "missing", None),
    ]
    population = SimpleNamespace(
        metric_population_cells=cells,
        metadata={"source": {"path": raster.name, "sha256": checksum(raster)}},
    )
    monkeypatch.setattr(pedestrian, "prepare_population_surface", lambda *_, **__: population)
    graph = nx.Graph()
    for a, b in ((0, 25), (25, 40), (500, 510)):
        graph.add_edge((a, 0, "0"), (b, 0, "0"), length=b - a, shelter="outdoor")
    destinations = [
        (Point(25, 0), ("work",)),
        (Point(40, 0), ("leisure", "work")),
        (Point(40, 0), ("work",)),
    ]
    monkeypatch.setattr(pedestrian, "study_osm", lambda *_: (graph, destinations, {}))

    def estimate(*_, capture_shares):
        for (_, cell_id, _), contributions in zip(
            cells, [[(20, 8), (10, 4)], [(0, 0)], [(10, 9)], [(4, 3)], [(0, None)]], strict=True
        ):
            capture_shares(
                cell_id,
                [
                    {
                        "municipality_id": f"{i:08d}",
                        "area_m2": 1,
                        "population": people,
                        "daily_trips": trips,
                    }
                    for i, (people, trips) in enumerate(contributions)
                ],
            )
        return [12, 0, 9, 3, 0], {"sae": {}, "boundaries": {}, "municipalities": []}

    monkeypatch.setattr(pedestrian, "estimate_departures", estimate)
    default = pedestrian.prepare_product(study, "workbook", "bounds", boundary_release="fixture")
    snapshot = product_path(study).read_bytes()
    variant = pedestrian.prepare_product(
        study,
        "workbook",
        "bounds",
        boundary_release="fixture",
        max_destinations=1,
        artifacts_only=True,
    )
    default_bundle, variant_bundle = (
        Path(result["artifact_path"]) for result in (default, variant)
    )
    assert product_path(study).read_bytes() == snapshot
    assert variant["path"] is None
    assert default_bundle != variant_bundle
    origin_file = "walking_origin_allocations.parquet"
    origins = pq.read_table(default_bundle / origin_file).to_pylist()
    assert origins == pq.read_table(variant_bundle / origin_file).to_pylist()
    assert [
        (row["cell_id"], row["origin_id"], row["allocated_population"], row["allocation_status"])
        for row in origins
    ] == [
        ("residential", "0", 20, "assigned"),
        ("residential", "0", 10, "assigned"),
        ("zero", "1", 0, "assigned"),
        ("orphan", "3", 10, "assigned"),
        ("partial", None, 4, "unresolved"),
        ("missing", None, None, "unresolved"),
    ]
    assert [row["daily_trips"] for row in origins] == [8, 4, 0, 9, 3, None]
    for bundle, cap, count in ((default_bundle, 6, 2), (variant_bundle, 1, 1)):
        manifest = json.loads((bundle / "manifest.json").read_bytes())
        assert manifest["parameters"]["max_destinations"] == cap
        assert manifest["parameters"]["distance_decay_exponent"] == 2
        assert manifest["files"][origin_file]["sha256"] == checksum(bundle / origin_file)
        paths_table = pq.read_table(bundle / "walking_paths.parquet")
        assert str(paths_table.schema.field("destination_attractiveness").type) == "int64"
        paths = paths_table.to_pylist()
        assert len(paths) == count
        assert {path["origin_id"] for path in paths} == {"0"}
        assert [path["destination_attractiveness"] for path in paths] == [1, 3][:count]
        assert paths[-1]["destination_type"] == (["leisure", "work"] if cap == 6 else ["work"])
        assert fsum(path["daily_trips"] for path in paths) == pytest.approx(12)
        reference = pedestrian_reference(tmp_path / ".logbuch", manifest["product_key"])
        if cap == 6:
            assert reference["version"] == bundle.name
        else:
            assert reference is None


def test_precomputed_api_uses_common_scale_and_reports_stale_or_missing_product(tmp_path):
    study = tmp_path / "hannover"
    study.mkdir()
    manifest = study / "study.json"
    manifest.write_text("{}", encoding="utf-8")
    client = TestClient(create_app(tmp_path))
    endpoint = "/api/datasets/hannover/study/pedestrian-exposure"
    assert client.get(endpoint, params={"scenario": "other"}).status_code == 422
    assert client.get(endpoint, params={"scenario": "08-10"}).json()["state"] == "unavailable"
    product = {
        "version": MODEL_VERSION,
        "input_kind": "mid-public",
        "study_sha256": checksum(manifest),
        "display_max_people": 6,
        "cells": [
            {
                "id": str(i),
                "area_m2": 22_500,
                "geometry": mapping(box(0, 0, 1, 1)),
                "coverage_reason": "ghsl_coverage" if i == 2 else None,
            }
            for i in range(3)
        ],
        "windows": {
            "08-10": {"mean_people": [0, 3, None]},
            "22-05": {"mean_people": [0, 6, None]},
        },
    }
    write_product(product_path(study), product)
    morning = client.get(endpoint, params={"scenario": "08-10"}).json()
    night = client.get(endpoint, params={"scenario": "22-05"}).json()
    assert morning["input_kind"] == "mid-public"
    assert morning["display_max_people"] == night["display_max_people"] == 6
    cells = [feature["properties"] for feature in morning["layer"]["features"]]
    assert [(cell["state"], cell["mean_people"]) for cell in cells] == [
        ("known", 0),
        ("known", 3),
        ("unavailable", None),
    ]
    assert cells[1]["people_per_km2"] == pytest.approx(3 / 0.0225)
    assert cells[2]["coverage_reason"] == "ghsl_coverage"
    manifest.write_text('{"different":true}', encoding="utf-8")
    assert client.get(endpoint, params={"scenario": "08-10"}).json()["state"] == "unavailable"
