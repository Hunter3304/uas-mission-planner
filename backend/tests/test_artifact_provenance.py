import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pyarrow.parquet as pq
import pytest
import rasterio
from pyproj import Transformer
from rasterio.transform import from_origin
from shapely.geometry import LineString, Point, box, mapping

from uas_planner.acquisition.pedestrian_candidate_paths import prepare_candidates, weight_candidates
from uas_planner.acquisition.pedestrian_demand import prepare_demand
from uas_planner.acquisition.pedestrian_exposure import prepare_exposure
from uas_planner.acquisition.route_exposure_replay import publish_route_score
from uas_planner.core.geodata import checksum, raster_metadata, write_json
from uas_planner.storage.artifacts import publish_bundle, staging_directory
from uas_planner.storage.provenance import (
    artifact_run,
    bundle_evidence,
    pack_artifact,
    read_manifest,
    verify_artifact,
)


def test_f12_a1_to_route_score_from_frozen_fixture(tmp_path, monkeypatch):
    monkeypatch.setenv("UAS_DATA_DIR", str(tmp_path))
    study = tmp_path / "study"
    (study / "osm").mkdir(parents=True)
    west, south, east, north = 9.7, 52.38, 9.705, 52.384
    road = LineString([(west + 0.0005, 52.382), (9.7025, 52.382), (east - 0.0005, 52.382)])
    gpkg = study / "osm" / "features.gpkg"
    gpd.GeoDataFrame(
        {
            "element_type": ["way", "node"],
            "osm_id": ["1", "2"],
            "tags_json": ['{"highway":"footway"}', '{"shop":"supermarket"}'],
        },
        geometry=[road, Point(road.coords[-1])],
        crs=4326,
    ).to_file(gpkg, driver="GPKG")
    x, y = Transformer.from_crs(4326, "ESRI:54009", always_xy=True).transform(west, south)
    raster = study / "population.tif"
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        width=16,
        height=16,
        count=1,
        dtype="float32",
        crs="ESRI:54009",
        transform=from_origin(x - 800, y + 1000, 100, 100),
        nodata=-200,
    ) as dst:
        dst.write(np.full((16, 16), 10, dtype="float32"), 1)
    write_json(
        study / "study.json",
        {
            "schema_version": 1,
            "kind": "regional-source-study",
            "config": {
                "bounds": {"west": west, "south": south, "east": east, "north": north},
                "ghsl_epoch": 2020,
            },
            "sources": {
                "osm": {"snapshot": "synthetic-frozen-fixture"},
                "ghsl": {"path": "population.tif", "raster": raster_metadata(raster, "ghsl")},
            },
            "files": [
                {"path": path.relative_to(study).as_posix(), "sha256": checksum(path)}
                for path in (gpkg, raster)
            ],
        },
    )
    boundaries = tmp_path / "municipal.geojson"
    gpd.GeoDataFrame(
        {"ags": ["01234567"], "gen": ["Fixture"]},
        geometry=[box(9.69, 52.37, 9.72, 52.39)],
        crs=4326,
    ).to_file(boundaries)
    rates = tmp_path / "walking-rates.csv"
    rates.write_text("municipality_id,walking_trips_per_person_day\n01234567,0.5\n")
    h = prepare_demand(
        study, boundaries=boundaries, walking_rates=rates, boundary_release="fixture"
    )
    a1 = prepare_candidates(
        study, h["artifact_path"], legacy_walking_network=True, output_root=tmp_path
    )
    assert a1["path_count"] > 0
    a1_dir = Path(a1["artifact_path"])
    verified = verify_artifact(a1_dir)
    assert verified["lineage_status"] == "recorded"
    inputs = {item["role"]: item for item in verified["provenance"]["inputs"]}
    assert inputs["osm"]["sha256"] == checksum(gpkg)
    assert inputs["H"]["manifest_sha256"] == checksum(Path(h["artifact_path"]) / "manifest.json")
    h_inputs = {item["role"]: item for item in inputs["H"]["upstream_provenance"]["inputs"]}
    assert h_inputs["population_raster"]["sha256"] == checksum(raster)
    assert h_inputs["walking_rates"]["sha256"] == checksum(rates)
    assert h_inputs["municipal_boundaries"]["sha256"] == checksum(boundaries)

    repeated = prepare_candidates(
        study, h["artifact_path"], legacy_walking_network=True, output_root=tmp_path
    )
    assert repeated["artifact_version"] == a1["artifact_version"]
    archive = tmp_path / "example-a1.zip"
    delivery = pack_artifact(a1_dir, archive)
    assert verify_artifact(archive, receipt=delivery["receipt_path"]) == verified

    d = weight_candidates(a1_dir, output_root=tmp_path, model="M4")
    e = prepare_exposure(d["artifact_path"])
    route = tmp_path / "route.geojson"
    write_json(route, mapping(road))
    o = publish_route_score(
        e["artifact_path"], route, "2026-10-07T11:30:00+02:00", 30, tmp_path / ".logbuch"
    )
    record = verify_artifact(o["artifact_path"])["provenance"]
    e_input = next(item for item in record["inputs"] if item["role"] == "E")
    d_input = next(item for item in e_input["upstream_provenance"]["inputs"] if item["role"] == "D")
    a1_input = next(
        item for item in d_input["upstream_provenance"]["inputs"] if item["role"] == "A1"
    )
    assert a1_input["manifest_sha256"] == verified["manifest_sha256"]
    assert a1_input["upstream_provenance"] == verified["provenance"]
    assert pq.read_table(a1_dir / "walking_paths.parquet").num_rows == a1["path_count"]
    assert record["status"] == "recorded"

    payload = (a1_dir / "provenance.json").read_bytes()
    (a1_dir / "provenance.json").write_bytes(payload.replace(b'"knn"', b'"abc"', 1))
    with pytest.raises(ValueError, match="provenance checksum mismatch"):
        verify_artifact(a1_dir)
    (a1_dir / "provenance.json").write_bytes(payload)
    payload = (a1_dir / "walking_paths.parquet").read_bytes()
    (a1_dir / "walking_paths.parquet").write_bytes(b"X" + payload[1:])
    with pytest.raises(ValueError, match="checksum mismatch: walking_paths.parquet"):
        verify_artifact(a1_dir)
    (a1_dir / "walking_paths.parquet").write_bytes(payload)


def test_f12_records_legacy_gap_and_rejects_replaced_input(tmp_path):
    with staging_directory(tmp_path, "upstream") as stage:
        (stage / "payload").write_bytes(b"old")
        version = publish_bundle(stage, {"type": "legacy"}, file_names=["payload"])
    original = stage.parent / version
    manifest, digest = read_manifest(original)
    assert verify_artifact(original)["lineage_status"] == "unverified"
    with artifact_run(tmp_path, "consumer") as run:
        run.add(bundle_evidence("legacy_bundle", original, manifest, digest))
        with staging_directory(tmp_path, "consumer") as stage:
            (stage / "payload").write_bytes(b"output")
            result = run.publish(stage, {"type": "consumer"}, settings={}, file_names=["payload"])
    assert verify_artifact(stage.parent / result)["lineage_status"] == "partial"

    with pytest.raises(ValueError, match="Provenance input changed: payload"):
        with artifact_run(tmp_path, "consumer") as run:
            run.add(bundle_evidence("legacy_bundle", original, manifest, digest))
            (original / "payload").write_bytes(b"new")
            with staging_directory(tmp_path, "consumer") as stage:
                (stage / "payload").write_bytes(b"bad")
                run.publish(stage, {"type": "consumer"}, settings={}, file_names=["payload"])
    outcomes = [
        json.loads(path.read_bytes()) for path in (tmp_path / "provenance-runs").glob("*.json")
    ]
    failures = [row for row in outcomes if row["status"] == "failed"]
    assert len(failures) == 1 and failures[0]["output"] is None
