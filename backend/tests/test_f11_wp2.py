"""Small saved-study checks of the public spatial A1 command and its graph contract."""

import importlib
import json
import struct
import sys
import zlib
from pathlib import Path

import geopandas as gpd
import pytest
from pyproj import Transformer
from shapely import LineString, Point, box
from uas_planner.acquisition.pedestrian_assignment import load_assignment
from uas_planner.acquisition.pedestrian_candidate_paths import ARC_FILE, load_candidates
from uas_planner.acquisition.pedestrian_demand import HarmonizedDemand, save_demand
from uas_planner.cli import main
from uas_planner.core.geodata import checksum, write_json
from uas_planner.storage.provenance import verify_artifact


def varint(value):
    encoded = bytearray()
    while value >= 128:
        encoded.append((value & 127) | 128)
        value >>= 7
    return bytes(encoded) + bytes([value])


def message(field, payload):
    return varint(field << 3 | 2) + varint(len(payload)) + payload


def packed(field, values):
    return message(field, b"".join(map(varint, values)))


def deltas(values):
    previous = 0
    for value in values:
        delta = value - previous
        yield 2 * abs(delta) - (delta < 0)
        previous = value


def block(name, payload):
    blob = varint(2 << 3) + varint(len(payload)) + message(3, zlib.compress(payload))
    header = message(1, name) + varint(3 << 3) + varint(len(blob))
    return struct.pack(">I", len(header)) + header + blob


def write_pbf(path, nodes, ways):
    # Minimal OSM PBF with dense nodes and ordered way refs. GDAL reads the
    # actual file in the production destination loader.
    strings = [""]
    for _, _, tags in nodes.values():
        for key, value in tags.items():
            strings.extend((key, value))
    for _, tags in ways.values():
        for key, value in tags.items():
            strings.extend((key, value))
    strings = list(dict.fromkeys(strings))
    indexes = {value: index for index, value in enumerate(strings)}
    dense_tags = []
    for _, _, tags in nodes.values():
        for key, value in tags.items():
            dense_tags.extend((indexes[key], indexes[value]))
        dense_tags.append(0)
    dense = (
        packed(1, deltas(map(int, nodes)))
        + packed(8, deltas(y for _, y, _ in nodes.values()))
        + packed(9, deltas(x for x, _, _ in nodes.values()))
        + packed(10, dense_tags)
    )
    way_group = b""
    for way, (refs, tags) in ways.items():
        way_blob = (
            varint(1 << 3)
            + varint(int(way))
            + packed(2, (indexes[key] for key in tags))
            + packed(3, (indexes[value] for value in tags.values()))
            + packed(8, deltas(refs))
        )
        way_group += message(3, way_blob)
    primitive = message(1, b"".join(message(1, word.encode()) for word in strings))
    primitive += message(2, message(2, dense)) + message(2, way_group)
    bounds = (9_690_000_000, 9_730_000_000, 52_390_000_000, 52_370_000_000)
    bbox = b"".join(varint(i << 3) + varint(value * 2) for i, value in enumerate(bounds, 1))
    header = message(1, bbox) + message(4, b"OsmSchema-V0.6") + message(4, b"DenseNodes")
    path.write_bytes(block(b"OSMHeader", header) + block(b"OSMData", primitive))


@pytest.fixture
def saved_study(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "doc/experiments/iteration-027/v3"))
    builder = importlib.import_module("build_network")
    study = tmp_path / "study"
    (study / "osm").mkdir(parents=True)
    gpkg = study / "osm/features.gpkg"
    pbf = study / "osm/source.pbf"
    nodes = {str(i): [97_000_000 + 35_000 * i, 523_800_000, {}] for i in range(1, 8)}
    nodes["1"][2] = {"shop": "supermarket"}
    nodes["3"][2] = {"shop": "supermarket", "level": "0"}
    nodes["5"][2] = {"shop": "supermarket", "barrier": "gate"}
    nodes["6"][2] = {"shop": "supermarket", "level": "2"}
    ways = {
        "10": ([1, 2], {"highway": "footway", "foot:backward": "no"}),
        "11": ([2, 3], {"highway": "footway", "bridge": "yes", "covered": "yes"}),
        "12": ([2, 3], {"highway": "footway", "bridge": "yes"}),
        "13": ([3, 4], {"highway": "footway", "oneway:foot": "yes"}),
        "14": ([3, 5], {"highway": "footway"}),
        "15": ([4, 7], {"highway": "footway", "oneway:foot": "yes"}),
    }
    geo = {key: (x / 1e7, y / 1e7) for key, (x, y, _) in nodes.items()}
    rows = [
        {
            "osm_id": key,
            "element_type": "node",
            "tags_json": json.dumps(tags),
            "geometry": Point(geo[key]),
        }
        for key, (_, _, tags) in nodes.items()
        if tags
    ] + [
        {
            "osm_id": key,
            "element_type": "way",
            "tags_json": json.dumps(tags),
            "geometry": LineString([geo[str(ref)] for ref in refs]),
        }
        for key, (refs, tags) in ways.items()
    ]
    gpd.GeoDataFrame(rows, crs=4326).to_file(gpkg, driver="GPKG")
    write_pbf(pbf, nodes, ways)
    study_file = study / "study.json"
    write_json(
        study_file,
        {
            "config": {"bounds": {"west": 9.69, "south": 52.37, "east": 9.73, "north": 52.39}},
            "sources": {"osm": {"snapshot": "synthetic WP2"}},
            "osm_raw_paths": ["osm/source.pbf"],
            "files": [
                {"path": path.relative_to(study).as_posix(), "sha256": checksum(path)}
                for path in (gpkg, pbf)
            ],
        },
    )
    v1, v2 = tmp_path / "v1.json", tmp_path / "v2.json"
    write_json(
        v1,
        {
            "manifest": {
                "crs": "EPSG:25832",
                "study_sha256": checksum(study_file),
                "gpkg_sha256": checksum(gpkg),
                "pbf_sha256": checksum(pbf),
            },
            "source_ways": ways,
            "source_nodes": nodes,
            "decisions": [],
        },
    )
    write_json(v2, {})
    monkeypatch.setattr(builder.v2, "V1_SHA", checksum(v1))
    monkeypatch.setattr(builder, "V2_SHA", checksum(v2))
    graph = tmp_path / "wp1.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_network.py",
            "--wp1",
            "--v1",
            str(v1),
            "--v2",
            str(v2),
            "--study",
            str(study),
            "--output",
            str(graph),
        ],
    )
    builder.main()
    project = Transformer.from_crs(4326, 25832, always_xy=True).transform
    xy = {key: project(*point) for key, point in geo.items()}
    x1, y1 = xy["1"]
    x2, y2 = xy["2"]
    x3, y3 = xy["3"]
    x4, y4 = xy["4"]
    # Origin cells are centered on their resident nodes. Only part of the
    # route is covered by the cells, so the outside interval must be retained.
    cells = [
        (box(x1 - 20, y1 - 20, x1 + 20, y1 + 20), "start", 10.0),
        (box(x2 - 20, y2 - 20, x2 + 20, y2 + 20), "middle", 0.0),
        (box(x3 - 20, y3 - 20, x3 + 20, y3 + 20), "end", 0.0),
        (box(x4 - 20, y4 - 20, x4 + 20, y4 + 20), "reverse", 5.0),
        (box(x1, y1 + 400, x1 + 10, y1 + 410), "unsnapped", 3.0),
    ]
    trips = [10.0, 0.0, 0.0, 5.0, 3.0]
    h = HarmonizedDemand(
        cells,
        {
            cell_id: [
                {
                    "municipality_id": "test",
                    "area_m2": polygon.area,
                    "population": pop,
                    "daily_trips": daily,
                }
            ]
            for (polygon, cell_id, pop), daily in zip(cells, trips, strict=True)
        },
        trips,
        {},
        {
            "stage": "H",
            "model_history": [{"stage": "H", "model": "H0"}],
            "study_sha256": checksum(study_file),
            "crs": "EPSG:25832",
            "demand_unit": "trips/day",
            "geometry_encoding": "WKB",
        },
    )
    h_bundle = save_demand(h, tmp_path / ".logbuch")
    command = [
        "study-pedestrian-candidates",
        str(study),
        "--demand-bundle",
        str(h_bundle),
        "--output-root",
        str(tmp_path),
    ]
    return command, graph, xy


@pytest.mark.parametrize("strategy", ["knn", "stratified"])
def test_wp1_a1_command_preserves_directed_arcs_and_compatible_tables(
    saved_study, capsys, strategy
):
    from math import dist

    command, graph, xy = saved_study
    capsys.readouterr()
    limit = dist(xy["1"], xy["2"]) + dist(xy["2"], xy["3"])
    args = [*command, "--walking-network", str(graph), "--strategy", strategy]
    assert main([*args, "--walk-limit-m", str(limit)]) == 0
    result = json.loads(capsys.readouterr().out)
    manifest, tables = load_candidates(result["artifact_path"])
    paths = tables["walking_paths.parquet"].read().to_pylist()
    assert len(paths) == 1
    assert paths[0]["path_id"] == "1@0:3@0"
    assert paths[0]["path_length_m"] == pytest.approx(limit)
    assert paths[0]["destination_attractiveness"] == 1
    assert manifest["provenance"]["walking_network"]["sha256"] == checksum(graph)
    inputs = verify_artifact(result["artifact_path"])["provenance"]["inputs"]
    assert any(
        row["role"] == "walking_network" and row["sha256"] == checksum(graph) for row in inputs
    )
    assert result["diagnostics"]["directed_endpoint_decisions"]["review_barrier"] == 1
    assert (
        result["diagnostics"]["directed_endpoint_decisions"]["source_node_has_no_matching_arrival"]
        == 2
    )
    coverage = {row["cell_id"]: row for row in tables["exposure_cells.parquet"].read().to_pylist()}
    assert coverage["reverse"]["coverage_reason"] == "no_reachable_destination"
    assert coverage["unsnapped"]["coverage_reason"] == "no_mapped_connection"
    arcs = tables[ARC_FILE].read().to_pylist()
    assert [row["arc_order"] for row in arcs] == [0, 1, 2]
    assert [arcs[0]["arc_id"], arcs[2]["arc_id"]] == ["10:0:1", "11:0:1"]
    assert arcs[1]["length_m"] == 0 and arcs[1]["transfer_reason"] == "retained_v1_portal"
    assert arcs[1]["first_segment_order"] is None
    segments = tables["walking_segments.parquet"].read().to_pylist()
    assert sum(row["segment_length_m"] for row in segments) == pytest.approx(limit)
    assert any(row["segment_status"] == "outside" for row in segments)
    for arc, status in ((arcs[0], "outdoor"), (arcs[2], "covered")):
        first, count = arc["first_segment_order"], arc["segment_count"]
        assert {piece["shelter_status"] for piece in segments[first : first + count]} == {status}
    assert [row["segment_order"] for row in segments] == list(range(len(segments)))
    assert main([*args, "--walk-limit-m", str(limit)]) == 0
    assert json.loads(capsys.readouterr().out)["artifact_version"] == result["artifact_version"]
    assert main([*args, "--walk-limit-m", str(limit - 0.01)]) == 0
    short = json.loads(capsys.readouterr().out)
    assert short["path_count"] == 0
    assert "daily_trips" not in tables["walking_paths.parquet"].schema_arrow.names
    if strategy == "knn":
        assert (
            main(
                [
                    "study-pedestrian-weight",
                    "--model",
                    "D0",
                    "--a1-bundle",
                    result["artifact_path"],
                    "--output-root",
                    command[-1],
                ]
            )
            == 0
        )
        assignment = load_assignment(json.loads(capsys.readouterr().out)["artifact_path"])
        weighted_paths = assignment.parquet("walking_paths.parquet").read().to_pylist()
        assert weighted_paths[0]["path_id"] == paths[0]["path_id"]
        assert weighted_paths[0]["daily_trips"] == 10.0
    sidecar = Path(result["artifact_path"]) / ARC_FILE
    with sidecar.open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError, match="checksum mismatch: walking_path_arcs"):
        load_candidates(result["artifact_path"])


def test_a1_requires_explicit_mode_and_rejects_wrong_or_damaged_wp1_graph(saved_study, capsys):
    command, graph, _ = saved_study
    capsys.readouterr()
    with pytest.raises(SystemExit) as missing:
        main(command)
    assert missing.value.code == 2
    assert "--walking-network" in capsys.readouterr().err
    artifact = json.loads(graph.read_bytes())
    original = graph.read_bytes()
    artifact["manifest"]["policy"] = "f11-public-pedestrian-v3"
    write_json(graph, artifact)
    assert main([*command, "--walking-network", str(graph)]) == 1
    assert "requires a WP1 directed walking graph" in capsys.readouterr().err
    artifact = json.loads(original)
    artifact["manifest"]["study_sha256"] = "0" * 64
    write_json(graph, artifact)
    assert main([*command, "--walking-network", str(graph)]) == 1
    assert "does not match the saved study" in capsys.readouterr().err
    graph.write_bytes(original)
    artifact = json.loads(original)
    artifact["graph"]["edges"][0]["length"] += 1
    write_json(graph, artifact)
    assert main([*command, "--walking-network", str(graph)]) == 1
    assert "Invalid WP1" in capsys.readouterr().err
