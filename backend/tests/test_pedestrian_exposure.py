import json
from contextlib import nullcontext
from math import fsum
from pathlib import Path
from types import SimpleNamespace

import networkx as nx
import pyarrow.parquet as pq
import pytest
from fastapi.testclient import TestClient
from geopandas import GeoDataFrame
from shapely.geometry import Point, box, mapping

from uas_planner.acquisition import pedestrian, pedestrian_demand, pedestrian_inputs
from uas_planner.acquisition.pedestrian import product_path, write_product
from uas_planner.acquisition.pedestrian_network import GPKG, study_osm
from uas_planner.api.app import create_app
from uas_planner.cli import main
from uas_planner.core.geodata import checksum
from uas_planner.core.mid_profiles import (
    DURATION_BINS,
    WINDOWS,
    expected_minutes,
    mean_interval_overlap,
    window_metadata,
)
from uas_planner.core.pedestrian_demand import ScaledDemand
from uas_planner.core.pedestrian_exposure import (
    DISTANCE_DECAY_M,
    MODEL_VERSION,
    allocate,
    destination_purposes,
    nearby_destinations,
)
from uas_planner.storage.artifacts import pedestrian_reference


@pytest.mark.parametrize(
    "tags, expected",
    [
        ({}, ()),
        ({"office": ""}, ()),
        ({"office": "  "}, ()),
        ({"office": "no"}, ()),
        ({"office": " FALSE "}, ()),
        ({"office": "0"}, ()),
        ({"office": "None"}, ()),
        ({"office": " Off "}, ()),
        ({"office": "company"}, ("work",)),
        ({"office": "no", "building": "office"}, ("work",)),
        ({"office": "no", "landuse": "commercial"}, ("work",)),
        ({"office": "no", "landuse": "industrial"}, ("work",)),
        ({"office": "false", "landuse": "industrial"}, ("work",)),
        ({"office": "no", "amenity": "cafe"}, ("leisure",)),
        ({"office": "company", "access": "private"}, ()),
    ],
)
def test_office_tag_work_purpose(tags, expected):
    assert destination_purposes(tags) == expected


@pytest.mark.parametrize(
    "tags, expected",
    [
        ({"office": "company"}, ("work",)),
        ({"office": "government"}, ("work",)),
        ({}, ()),
        ({"office": ""}, ()),
        ({"office": "no"}, ()),
        ({"office": "no", "building": "office"}, ("work",)),
        ({"office": "no", "landuse": "commercial"}, ("work",)),
        ({"office": "no", "landuse": "industrial"}, ("work",)),
    ],
)
def test_directed_office_tag_work_purpose(tags, expected):
    assert destination_purposes(tags, apply_legacy_access=False) == expected


def test_saved_osm_destination_purposes_respect_negative_office_tags(tmp_path):
    gpkg = tmp_path / GPKG
    gpkg.parent.mkdir()
    GeoDataFrame(
        {
            "element_type": ["node", "node"],
            "osm_id": [1, 2],
            "tags_json": [
                json.dumps({"office": "no"}),
                json.dumps({"office": "no", "building": "office"}),
            ],
        },
        geometry=[Point(10.52, 52.27), Point(10.521, 52.27)],
        crs=4326,
    ).to_file(gpkg, driver="GPKG")
    raw = tmp_path / "source.osm.pbf"
    # As in the study ingestion test, GDAL reads XML through the OSM driver.
    raw.write_text(
        """<?xml version="1.0"?>
<osm version="0.6" generator="synthetic-test">
  <node id="3" lat="52.27" lon="10.522"><tag k="office" v="off"/></node>
  <node id="4" lat="52.27" lon="10.523"><tag k="office" v="company"/></node>
  <node id="5" lat="52.27" lon="10.524">
    <tag k="office" v="false"/><tag k="amenity" v="cafe"/>
  </node>
</osm>""",
        encoding="utf-8",
    )
    manifest = {
        "config": {"bounds": {"west": 10.51, "south": 52.26, "east": 10.53, "north": 52.28}},
        "files": [
            {"path": path.relative_to(tmp_path).as_posix(), "sha256": checksum(path)}
            for path in (gpkg, raw)
        ],
        "osm_raw_paths": [raw.name],
        "sources": {"osm": {}},
    }

    evidence = {}
    _, destinations, provenance = study_osm(tmp_path, manifest, evidence=evidence)

    assert {key: uses for key, (_, _, uses) in evidence.items()} == {
        ("node", "2"): ("work",),
        ("node", "4"): ("work",),
        ("node", "5"): ("leisure",),
    }
    assert {geometry: purposes for geometry, purposes in destinations} == {
        geometry: purposes for geometry, _, purposes in evidence.values()
    }
    assert provenance["supplemental_destinations"] == 2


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


@pytest.mark.parametrize("factor", [1.0, 1.2])
def test_municipal_allocations_distinguish_partial_and_missing_population(
    tmp_path, monkeypatch, factor
):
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
        population,
        "raster",
        workbook,
        bounds,
        "fixture",
        capture_shares=shares.__setitem__,
        demand_adjustment=ScaledDemand(factor),
    )
    assert departures == [6 * factor, 0, 0]
    assert {
        cell: [(row["municipality_id"], row["daily_trips"]) for row in rows]
        for cell, rows in shares.items()
    } == {
        "partial": [(west, 6 * factor), (east, None)],
        "missing": [(east, None)],
        "zero": [(east, 0)],
    }
    assert [
        (row["coverage_status"], row["population"], row["baseline_daily_trips"])
        for rows in shares.values()
        for row in rows
    ] == [("partial", 10, 6), ("missing", None, None), ("missing", None, None), ("known", 0, 0)]


@pytest.mark.parametrize("factor", [0, -1, float("nan"), float("inf")])
def test_walking_demand_factor_requires_a_positive_finite_number(factor):
    with pytest.raises(ValueError, match="finite and strictly positive"):
        ScaledDemand(factor)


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

    def estimate(*_, capture_shares, demand_adjustment, **_inputs):
        assert demand_adjustment is None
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

    monkeypatch.setattr(pedestrian_demand, "estimate_departures", estimate)
    default = pedestrian.prepare_product(
        study, "workbook", "bounds", boundary_release="fixture", legacy_walking_network=True
    )
    snapshot = product_path(study).read_bytes()
    identity = pedestrian.prepare_product(
        study,
        "workbook",
        "bounds",
        boundary_release="fixture",
        legacy_walking_network=True,
        artifacts_only=True,
        demand_adjustment=ScaledDemand(1.0),
    )
    assert identity["artifact_version"] == default["artifact_version"]
    variant = pedestrian.prepare_product(
        study,
        "workbook",
        "bounds",
        boundary_release="fixture",
        legacy_walking_network=True,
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


def test_cell_adjustment_applies_before_merging_walk_origins(tmp_path, monkeypatch):
    monkeypatch.delenv("UAS_DATA_DIR", raising=False)
    study = tmp_path / "hannover"
    study.mkdir()
    (study / "study.json").write_text('{"config":{"region_id":"hannover-lehrte-5km"}}')
    raster = study / "population.tif"
    raster.write_bytes(b"mock GHSL")
    x, y = 550000, 5800000
    cells = [
        (box(x - 1, y - 4, x + 1, y - 2), "A", 100),
        (box(x - 1, y - 2, x + 1, y), "B", 100),
        (box(x - 1, y, x + 1, y + 2), "fallback", 20),
    ]
    footprint = box(x - 1, y - 4, x + 26, y + 2)
    population = SimpleNamespace(
        metric_population_cells=cells,
        metadata={
            "source": {"path": raster.name, "sha256": checksum(raster)},
            "observed_estimated_people": 220,
            "study_boundary_metric": mapping(footprint),
        },
    )
    code = "01234567"
    monkeypatch.setattr(pedestrian, "prepare_population_surface", lambda *_, **__: population)
    monkeypatch.setattr(
        pedestrian_inputs, "municipal_boundaries", lambda *_: ({code: footprint}, {code: "M"}, 0, 0)
    )
    monkeypatch.setattr(pedestrian_inputs, "municipal_rates", lambda *_: {code: 1.0})
    monkeypatch.setattr(pedestrian_inputs.rasterio, "open", lambda *_: nullcontext())
    graph = nx.Graph()
    graph.add_edge((x, y, "0"), (x + 25, y, "0"), length=25, shelter="outdoor")
    monkeypatch.setattr(
        pedestrian, "study_osm", lambda *_: (graph, [(Point(x + 25, y), ("work",))], {})
    )

    class CellAdjustment:
        factors = {"A": 1.2, "B": 0.9}

        def adjust(self, cell_id, municipality_id, daily_trips):
            assert municipality_id == code
            return self.factors.get(cell_id, 1.0) * daily_trips

        def configuration(self):
            return {"type": "test-cell-factors", "version": 1, "factors": self.factors}

    adjustment = CellAdjustment()
    result = pedestrian.prepare_product(
        study,
        raster,
        raster,
        boundary_release="fixture",
        legacy_walking_network=True,
        artifacts_only=True,
        demand_adjustment=adjustment,
    )
    bundle = Path(result["artifact_path"])
    origins = pq.read_table(bundle / "walking_origin_allocations.parquet").to_pylist()
    assert [row["cell_id"] for row in origins] == ["A", "B", "fallback"]
    assert [row["allocated_population"] for row in origins] == [100, 100, 20]
    assert [row["daily_trips"] for row in origins] == pytest.approx([120, 90, 20])
    paths = pq.read_table(bundle / "walking_paths.parquet").to_pylist()
    assert len(paths) == 1
    assert {row["origin_id"] for row in origins} == {paths[0]["origin_id"]}
    assert paths[0]["daily_trips"] == pytest.approx(230)
    manifest = json.loads((bundle / "manifest.json").read_bytes())
    assert manifest["parameters"]["demand_adjustment"] == adjustment.configuration()
    assert (
        "after the configured adjustment" in manifest["walking_origin_allocations"]["daily_trips"]
    )

    def reject_walking_network(*_):
        pytest.fail("The H stage must run without a walking network.")

    monkeypatch.setattr(pedestrian, "study_osm", reject_walking_network)
    monkeypatch.setattr(
        pedestrian_demand, "prepare_population_surface", lambda *_, **__: population
    )
    h0 = pedestrian_demand.prepare_demand(study, raster, raster, boundary_release="fixture")
    adjusted = pedestrian_demand.prepare_demand(
        study, raster, raster, boundary_release="fixture", demand_adjustment=adjustment
    )
    assert h0["artifact_version"] != adjusted["artifact_version"]
    original, corrected = (
        pedestrian_demand.load_demand(result["artifact_path"]) for result in (h0, adjusted)
    )
    assert original.departures == [100, 100, 20]
    assert corrected.departures == pytest.approx([120, 90, 20])
    assert corrected.shares["A"][0]["baseline_daily_trips"] == 100
    assert corrected.shares["A"][0]["coverage_status"] == "known"
    assert corrected.provenance["grid_key"] == original.provenance["grid_key"]
    assert corrected.provenance["model_history"][0]["model"] == "H0"
    assert corrected.provenance["model_history"][0]["parameters"] == {
        "demand_adjustment": adjustment.configuration()
    }
    assert pedestrian_demand.save_demand(corrected, tmp_path / ".logbuch") == Path(
        adjusted["artifact_path"]
    )
    demand_file = Path(adjusted["artifact_path"]) / "demand.parquet"
    metadata = pq.read_schema(demand_file).metadata
    assert json.loads(metadata[b"uas_model_provenance"]) == corrected.provenance
    with pytest.raises(ValueError, match="different study"):
        pedestrian_demand.load_demand(adjusted["artifact_path"], study_sha256="wrong")
    with demand_file.open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError, match="checksum mismatch: demand.parquet"):
        pedestrian_demand.load_demand(adjusted["artifact_path"])


def test_standalone_h_cli_rejects_reserved_models_before_preparation(tmp_path, capsys):
    args = [
        "study-pedestrian-demand",
        str(tmp_path),
        "--mid-workbook",
        "workbook",
        "--boundaries",
        "boundaries",
        "--boundary-release",
        "fixture",
        "--model",
        "H2",
    ]
    assert main(args) == 1
    assert "Unsupported pedestrian demand model: H2" in capsys.readouterr().err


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
