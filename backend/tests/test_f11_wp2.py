"""Small saved-study checks of the public spatial A1 command and its graph contract."""

import importlib
import json
import os
import struct
import subprocess
import sys
import zlib
from pathlib import Path
from zipfile import ZipFile

import geopandas as gpd
import numpy as np
import pytest
import rasterio
from pyproj import Transformer
from shapely import LineString, Point, box

from uas_planner.acquisition import pedestrian_demand
from uas_planner.acquisition.pedestrian_assignment import load_assignment
from uas_planner.acquisition.pedestrian_candidate_paths import ARC_FILE, load_candidates
from uas_planner.acquisition.pedestrian_network import study_osm_features
from uas_planner.cli import main
from uas_planner.core.geodata import checksum, raster_metadata, signature, write_json
from uas_planner.storage.provenance import pack_artifact, verify_artifact
from uas_planner.storage.walking_lineage import GRAPH_FILE, TOPOLOGY_FILE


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


ROOT = Path(__file__).resolve().parents[2]
BUILDER = ROOT / "doc/experiments/iteration-027/v3/build_network.py"


def run_producer(args, *, data_root=None):
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join(
            filter(None, (str(ROOT / "backend/src"), os.environ.get("PYTHONPATH")))
        ),
    }
    if data_root is not None:
        env["UAS_DATA_DIR"] = str(data_root)
    result = subprocess.run(
        [sys.executable, "-B", *map(str, args)],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.fixture
def saved_study(tmp_path):
    study = tmp_path / "study"
    (study / "osm").mkdir(parents=True)
    gpkg = study / "osm/features.gpkg"
    pbf = study / "osm/source.pbf"
    nodes = {str(i): [97_000_000 + 35_000 * i, 523_800_000, {}] for i in range(1, 8)}
    nodes["1"][2] = {"shop": "supermarket"}
    nodes["3"][2] = {"shop": "supermarket", "level": "0", "access": "private", "foot": "yes"}
    nodes["5"][2] = {"shop": "supermarket", "barrier": "gate"}
    nodes["6"][2] = {"shop": "supermarket", "level": "2"}
    # The route uses the complete geometry of ways intersecting the study.
    # This vertex creates outside-grid segments between two covered endpoints.
    nodes["2"][1] = 523_760_000
    for ident, tags in {
        "8": {"shop": "supermarket"},
        "9": {"foot": "no"},
        "10": {"shop": "supermarket", "bridge": "yes"},
        "11": {"shop": "supermarket", "tunnel": "yes"},
    }.items():
        at = nodes["1" if ident == "8" else "3"]
        nodes[ident] = [*at[:2], tags]
    ways = {
        "10": ([1, 2], {"highway": "footway", "foot:backward": "no"}),
        "11": ([2, 3], {"highway": "footway", "bridge": "yes", "covered": "yes"}),
        "12": ([2, 3], {"highway": "footway", "bridge": "yes"}),
        "13": ([3, 4], {"highway": "footway", "oneway:foot": "yes"}),
        "14": ([3, 5], {"highway": "footway"}),
        "15": ([4, 7], {"highway": "footway", "oneway:foot": "yes"}),
        # Distinct coincident node 8 has an arrival only. The nonzero tail to
        # denied node 9 makes the source LineString valid without adding an arc.
        "16": ([1, 8, 9], {"highway": "footway", "oneway:foot": "yes"}),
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
    west, south, east, north = 9.698, 52.379, 9.726, 52.385
    x, y = Transformer.from_crs(4326, "ESRI:54009", always_xy=True).transform(west, south)
    raster = study / "population.tif"
    with rasterio.open(
        raster,
        "w",
        driver="GTiff",
        width=48,
        height=32,
        count=1,
        dtype="float32",
        crs="ESRI:54009",
        transform=rasterio.transform.from_origin(x - 1000, y + 2000, 100, 100),
        nodata=-200,
    ) as dst:
        dst.write(np.full((32, 48), 10, dtype="float32"), 1)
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
                "osm": {"snapshot": "synthetic directed fixture"},
                "ghsl": {"path": raster.name, "raster": raster_metadata(raster, "ghsl")},
            },
            "osm_raw_paths": ["osm/source.pbf"],
            "files": [
                {"path": path.relative_to(study).as_posix(), "sha256": checksum(path)}
                for path in (gpkg, pbf, raster)
            ],
        },
    )
    network = run_producer(
        [BUILDER, "--wp1", "--study", study, "--output-root", tmp_path / "network"]
    )
    graph = Path(network["artifact_path"])
    project = Transformer.from_crs(4326, 25832, always_xy=True).transform
    xy = {key: project(*point) for key, point in geo.items()}
    boundaries = tmp_path / "municipal.geojson"
    gpd.GeoDataFrame(
        {"ags": ["01234567"], "gen": ["Fixture"]},
        geometry=[box(west - 0.01, south - 0.01, east + 0.01, north + 0.01)],
        crs=4326,
    ).to_file(boundaries)
    rates = tmp_path / "rates.csv"
    rates.write_text("municipality_id,walking_trips_per_person_day\n01234567,1\n")
    h_bundle = run_producer(
        [
            "-m",
            "uas_planner.cli",
            "study-pedestrian-demand",
            study,
            "--boundaries",
            boundaries,
            "--boundary-release",
            "fixture",
            "--walking-rates",
            rates,
        ],
        data_root=tmp_path,
    )["artifact_path"]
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
    args = [
        *command,
        "--walking-network",
        str(graph),
        "--strategy",
        strategy,
        "--max-destinations",
        "1",
    ]
    assert main([*args, "--walk-limit-m", str(limit)]) == 0
    result = json.loads(capsys.readouterr().out)
    manifest, tables = load_candidates(result["artifact_path"])
    rows = tables["walking_paths.parquet"].read().to_pylist()
    paths = [row for row in rows if row["origin_id"] == "1@0"]
    assert len(paths) == 1
    assert all(row["path_length_m"] > 0 for row in rows)
    assert paths[0]["path_id"] == "1@0:3@0"
    graph_edges = json.loads((graph / GRAPH_FILE).read_bytes())["graph"]["edges"]
    assert any(edge["key"] == "16:0:1" and edge["length"] == 0 for edge in graph_edges)
    assert paths[0]["path_length_m"] == pytest.approx(limit)
    assert paths[0]["destination_attractiveness"] == 1
    assert manifest["provenance"]["walking_network"]["sha256"] == checksum(graph / GRAPH_FILE)
    inputs = verify_artifact(result["artifact_path"])["provenance"]["inputs"]
    assert any(
        row["role"] == "walking_network"
        and row["files"][GRAPH_FILE] == checksum(graph / GRAPH_FILE)
        for row in inputs
    )
    assert result["diagnostics"]["directed_endpoint_decisions"]["review_barrier"] == 1
    assert (
        result["diagnostics"]["directed_endpoint_decisions"]["source_node_has_no_matching_arrival"]
        == 1
    )
    assert (
        result["diagnostics"]["directed_endpoint_decisions"][
            "destination_entrance_evidence_required"
        ]
        == 3
    )
    coverage = {row["cell_id"]: row for row in tables["exposure_cells.parquet"].read().to_pylist()}
    allocations = tables["walking_origin_allocations.parquet"].read().to_pylist()
    reverse_cells = {row["cell_id"] for row in allocations if row["origin_id"] == "4@0"}
    assert reverse_cells
    assert {coverage[cell]["coverage_reason"] for cell in reverse_cells} == {
        "no_reachable_destination"
    }
    assert any(row["coverage_reason"] == "no_mapped_connection" for row in coverage.values())
    arcs = [
        row for row in tables[ARC_FILE].read().to_pylist() if row["path_id"] == paths[0]["path_id"]
    ]
    assert [row["arc_order"] for row in arcs] == [0, 1, 2]
    assert [arcs[0]["arc_id"], arcs[2]["arc_id"]] == ["10:0:1", "11:0:1"]
    assert arcs[1]["length_m"] == 0 and arcs[1]["transfer_reason"] == "retained_v1_portal"
    assert arcs[1]["first_segment_order"] is None
    segments = [
        row
        for row in tables["walking_segments.parquet"].read().to_pylist()
        if row["path_id"] == paths[0]["path_id"]
    ]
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
    _, short_tables = load_candidates(short["artifact_path"])
    assert "1@0:3@0" not in short_tables["walking_paths.parquet"].read()["path_id"].to_pylist()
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
        weighted = next(row for row in weighted_paths if row["path_id"] == paths[0]["path_id"])
        assert weighted["daily_trips"] == pytest.approx(
            sum(row["daily_trips"] for row in allocations if row["origin_id"] == "1@0")
        )
        assert weighted["daily_trips"] > 0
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
    raw = graph / GRAPH_FILE
    artifact = json.loads(raw.read_bytes())
    original = raw.read_bytes()
    unbound = graph.parent / "comparison.json"
    write_json(unbound, artifact)
    assert main([*command, "--walking-network", str(unbound)]) == 1
    assert "requires a prospective WP1 walking network bundle" in capsys.readouterr().err
    artifact["graph"]["edges"][0]["length"] += 1
    write_json(raw, artifact)
    assert main([*command, "--walking-network", str(graph)]) == 1
    assert "checksum mismatch: walking_network.json" in capsys.readouterr().err
    raw.write_bytes(original)
    topology = graph / TOPOLOGY_FILE
    with topology.open("ab") as stream:
        stream.write(b"altered")
    assert main([*command, "--walking-network", str(graph)]) == 1
    assert "checksum mismatch: decoded_topology.json" in capsys.readouterr().err


def rewrite_record(bundle, edit):
    """Update outer digests so negative tests reach contract and identity checks."""
    manifest_path = bundle / "manifest.json"
    record_path = bundle / "provenance.json"
    manifest = json.loads(manifest_path.read_bytes())
    record = json.loads(record_path.read_bytes())
    edit(manifest, record)
    record_path.write_text(json.dumps(record, sort_keys=True, indent=2) + "\n")
    manifest["lineage"]["files"]["provenance.json"] = checksum(record_path)
    manifest.pop("version")
    manifest["version"] = signature(manifest)
    write_json(manifest_path, manifest)


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("missing-network", "required input roles differ"),
        ("missing-producer-code", "required loaded producer modules are missing"),
        ("wrong-upstream-version", "Upstream manifest identity"),
        ("wrong-upstream-manifest", "Upstream manifest identity"),
        ("missing-arc-table", "required artifact inventory differs"),
        ("legacy-attribution", "A1 network attribution differs"),
        ("different-configuration", "A1 replay command differs"),
        ("different-h-history", "A1 upstream model history differs"),
        ("different-bands", "A1 effective candidate configuration differs"),
        ("different-quotas", "A1 effective candidate configuration differs"),
        ("different-remainder", "A1 effective candidate configuration differs"),
        ("false-byte-count", "Artifact byte count mismatch: walking_path_arcs"),
    ],
)
def test_directed_a1_rejects_rehashed_incomplete_or_inconsistent_records(
    saved_study, capsys, case, message
):
    command, network, _ = saved_study
    capsys.readouterr()
    assert main([*command, "--walking-network", str(network), "--strategy", "stratified"]) == 0
    bundle = Path(json.loads(capsys.readouterr().out)["artifact_path"])

    def edit(manifest, record):
        index = next(
            i for i, row in enumerate(record["inputs"]) if row["role"] == "walking_network"
        )
        if case == "missing-network":
            del record["inputs"][index]
        elif case == "missing-producer-code":
            record["producer"]["loaded_modules"] = {}
        elif case == "wrong-upstream-version":
            record["inputs"][index]["version"] = "0" * 64
        elif case == "wrong-upstream-manifest":
            record["inputs"][index]["manifest_sha256"] = "0" * 64
        elif case == "missing-arc-table":
            manifest["files"].pop(ARC_FILE)
            (bundle / ARC_FILE).unlink()
        elif case == "legacy-attribution":
            manifest["provenance"]["walking_network"]["graph_type"] = (
                "undirected_coordinate_and_layer"
            )
            record["settings"] = manifest["provenance"]
        elif case == "different-configuration":
            record["execution"]["argv"][-1] = "11"
        elif case == "false-byte-count":
            manifest["files"][ARC_FILE]["bytes"] += 1
        else:
            history = manifest["provenance"]["model_history"]
            parameters = history[-1]["parameters"]
            if case == "different-h-history":
                history[0]["parameters"]["walking_demand_factor"] = 1.2
            elif case == "different-bands":
                parameters["band_boundaries_m"][1] += 1
            elif case == "different-quotas":
                parameters["nominal_quotas"][0] += 1
            elif case == "different-remainder":
                parameters["remainder_rule"] = "A different rule"
            record["settings"] = manifest["provenance"]

    rewrite_record(bundle, edit)
    with pytest.raises(ValueError, match=message):
        verify_artifact(bundle)


def test_pbf_is_the_source_of_node_tags_and_ordered_way_refs(saved_study):
    _, network, _ = saved_study
    manifest = json.loads((network / "manifest.json").read_bytes())
    topology = json.loads((network / TOPOLOGY_FILE).read_bytes())
    assert topology["source_nodes"]["5"][2]["barrier"] == "gate"
    assert topology["source_ways"]["10"][0] == [1, 2]
    graph = json.loads((network / GRAPH_FILE).read_bytes())
    assert any(
        row[:2] == ["node", "5"] and row[-1] == "review_barrier"
        for row in graph["access_decisions"]
    )
    proof = verify_artifact(network)
    assert proof["provenance"]["validation"]["pbf_sha256"] == manifest["provenance"]["pbf_sha256"]
    assert proof["verification"]["required_lineage"] == "verified"
    assert proof["verification"]["numerical_reproducibility"] == "not_tested"


def test_each_topology_pass_checks_the_actual_pbf_bytes(saved_study, monkeypatch):
    monkeypatch.syspath_prepend(str(BUILDER.parent))
    command, _, _ = saved_study
    decoder = importlib.import_module("source_topology")
    pbf = Path(command[1]) / "osm/source.pbf"
    for read, wanted in ((decoder.decode_ways, {10}), (decoder.decode_nodes, {5})):
        with pytest.raises(ValueError, match="PBF bytes read by the topology decoder"):
            read(pbf, wanted, pbf_sha256="0" * 64)


def test_loaded_producer_code_cannot_be_attributed_to_replacement_source(tmp_path, monkeypatch):
    from types import ModuleType

    from uas_planner.storage.walking_execution import attest_loaded, remember_source

    path = tmp_path / "producer.py"
    original = b"def policy():\n    return 'original'\n"
    path.write_bytes(original)
    module = ModuleType("test_walking_loaded_producer")
    module.__file__ = str(path)
    exec(compile(original, str(path), "exec"), vars(module))
    monkeypatch.setitem(sys.modules, module.__name__, module)
    assert attest_loaded({path: (path.name, original)})[path.name] == checksum(path)
    remember_source(path)
    path.write_bytes(b"def policy():\n    return 'replacement'\n")
    with pytest.raises(ValueError, match="changed after import"):
        attest_loaded({path: (path.name, path.read_bytes())})


def test_prospective_network_zip_checks_delivery_and_member_inventory(saved_study, tmp_path):
    _, network, _ = saved_study
    archive = tmp_path / "walking-network.zip"
    receipt = pack_artifact(network, archive)
    assert verify_artifact(archive, receipt=receipt["receipt_path"]) == verify_artifact(network)
    with ZipFile(archive, "a") as package:
        package.writestr("unlisted.json", "{}")
    with pytest.raises(ValueError, match="member inventory differs"):
        verify_artifact(archive)


def test_legacy_destination_access_prefilter_is_preserved(saved_study):
    command, _, _ = saved_study
    study = Path(command[1])
    manifest = json.loads((study / "study.json").read_bytes())
    _, legacy, _ = study_osm_features(study, manifest)
    _, directed, _ = study_osm_features(study, manifest, include_roads=False, legacy_access=False)
    assert ("node", "3") not in legacy
    assert ("node", "3") in directed


def test_substituted_h0_is_partial_and_cannot_certify_directed_a1(saved_study, monkeypatch, capsys):
    command, network, _ = saved_study
    root = Path(command[-1])
    prepare_population = pedestrian_demand.prepare_population_surface
    monkeypatch.setattr(
        pedestrian_demand,
        "prepare_population_surface",
        lambda *a, **kw: prepare_population(*a, **kw),
    )
    monkeypatch.setenv("UAS_DATA_DIR", str(root))
    result = pedestrian_demand.prepare_demand(
        command[1],
        boundaries=root / "municipal.geojson",
        walking_rates=root / "rates.csv",
        boundary_release="fixture",
    )
    record = verify_artifact(result["artifact_path"])["provenance"]
    assert record["status"] == "partial"
    assert record["gaps"] == ["Substituted H0 producer callable."]
    assert "execution" not in record
    command = [result["artifact_path"] if token == command[3] else token for token in command]
    assert main([*command, "--walking-network", str(network)]) == 1
    assert "H input needs a recorded H0 producer" in capsys.readouterr().err


def test_directed_facility_scores_feed_m4_and_exposure(saved_study, tmp_path, capsys):
    from fastapi.testclient import TestClient

    from uas_planner.api.app import create_app
    from uas_planner.pedestrian.destinations.attractiveness import prepare_attractiveness
    from uas_planner.pedestrian.destinations.weighting import weight_candidates
    from uas_planner.pedestrian.exposure.estimation import prepare_exposure
    from uas_planner.planning.inputs import rate_tables

    command, network, _ = saved_study
    assert main([*command, "--walking-network", str(network), "--strategy", "stratified"]) == 0
    a1 = json.loads(capsys.readouterr().out)["artifact_path"]
    mapping, rates, full = rate_tables()
    scores = prepare_attractiveness(
        a1,
        command[1],
        mapping,
        rates,
        tmp_path / ".logbuch",
        mode="facility-based",
        full_rate_table=full,
        walking_network=network,
    )
    assert scores["numeric_destinations"] == scores["destinations"] > 0
    d = weight_candidates(
        a1, model="M4", attractiveness_bundle=scores["artifact_path"], output_root=tmp_path
    )
    assert d["assigned_daily_trips"] > 0
    assert d["provenance"]["model_history"][-1]["model"] == "M4"
    e = prepare_exposure(d["artifact_path"], output_root=tmp_path)
    assert e["cell_count"] > 0
    with TestClient(create_app(tmp_path)) as client:
        responses = [
            client.get(
                "/api/datasets/study/study/pedestrian-exposure",
                params={"scenario": window, "artifact_version": e["artifact_version"]},
            )
            for window in ("13-16", "16-19")
        ]
    assert all(response.status_code == 200 for response in responses)
    early, late = (response.json() for response in responses)
    assert early["identity"] == f"{e['artifact_version']}:13-16"
    assert late["identity"] == f"{e['artifact_version']}:16-19"
    assert early["display_max_people"] == late["display_max_people"]
    assert len(early["layer"]["features"]) == e["cell_count"]


def test_planning_source_workflow_checkpoints_all_pedestrian_stages(
    saved_study, tmp_path, monkeypatch
):
    from fastapi.testclient import TestClient

    from uas_planner.api.app import create_app
    from uas_planner.planning import workflow

    command, _, _ = saved_study
    study = Path(command[1])
    boundaries = tmp_path / "municipal.geojson"
    municipalities = gpd.read_file(boundaries)
    municipalities["ags"] = "03241001"
    municipalities.to_file(boundaries)
    config = tmp_path / ".regional-planning" / "study"
    config.mkdir(parents=True)
    write_json(
        config / "inputs.json", {"boundaries": boundaries.name, "boundary_release": "fixture"}
    )
    (tmp_path / "terrain").mkdir()

    def optimize(exposure, domain, mission, *, solver):
        assert exposure.manifest["provenance"]["model_history"][-2]["model"] == "M4"
        assert domain.directory == study and solver == "astar"
        return {"status": "no_path", "message": "Flight constraints are covered by separate tests."}

    monkeypatch.setattr(workflow, "optimize_routes", optimize)
    monkeypatch.setattr(workflow, "save_optimization", lambda *_: tmp_path / ("f" * 64))
    with TestClient(create_app(tmp_path)) as client:
        import time

        base = "/api/datasets/study/study/planning"
        request = {
            "preparation": "source",
            "mission": {
                "start_id": "start",
                "end_id": "end",
                "terrain_id": "terrain",
                "scenario": {"mission_start": "2026-10-07T15:59:30+02:00", "speed_m_s": 30},
            },
        }
        response = client.post(base + "/runs", json=request)
        assert response.status_code == 202, response.text
        url = base + "/runs/" + response.json()["id"]
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            run = client.get(url).json()
            if run["state"] in {"complete", "failed"}:
                break
            time.sleep(0.1)
        assert run["state"] == "complete", run
        assert all(stage["state"] == "complete" for stage in run["stages"].values())
        assert (
            run["stages"]["A1"]["artifact_version"]
            != "81d2878df96146cb656d016f12169f3d365e2ec2abbbbd7b9a8cd8049f2f5212"
        )


def test_fresh_process_replay_with_real_compact_h0(saved_study, tmp_path):
    command, network, _ = saved_study
    root = Path(command[-1])
    h_bundle = Path(command[3])
    a1 = run_producer(["-m", "uas_planner.cli", *command, "--walking-network", network])
    h = verify_artifact(h_bundle)
    assert h["lineage_status"] == "recorded"
    assert "uas_planner/core/population_costs.py" in h["provenance"]["producer"]["loaded_modules"]

    replayed = {}
    for bundle, receipt_dir in (
        (network, root / "network/provenance-runs"),
        (h_bundle, root / ".logbuch/provenance-runs"),
        (Path(a1["artifact_path"]), root / ".logbuch/provenance-runs"),
    ):
        verification = verify_artifact(bundle)
        receipt = next(
            row
            for path in receipt_dir.glob("*.json")
            if ((row := json.loads(path.read_bytes()))["output"] or {}).get("artifact_version")
            == verification["version"]
        )
        assert receipt["status"] == "success"
        assert receipt["execution"]["argv"] == verification["provenance"]["execution"]["argv"]
        assert receipt["output"]["manifest_sha256"] == verification["manifest_sha256"]
        args = [replayed.get(arg, arg) for arg in receipt["execution"]["resolved_argv"][1:]]
        replay_root = tmp_path / "replay"
        if "--output-root" in args:
            args[args.index("--output-root") + 1] = str(replay_root)
        result = run_producer(args, data_root=replay_root)
        assert result["artifact_version"] == verification["version"]
        replayed[str(bundle)] = result["artifact_path"]


def test_zip_rejects_rehashed_false_byte_count(saved_study, tmp_path):
    _, network, _ = saved_study
    manifest = json.loads((network / "manifest.json").read_bytes())
    manifest["files"][TOPOLOGY_FILE]["bytes"] += 1
    manifest.pop("version")
    manifest["version"] = signature(manifest)
    archive_path = tmp_path / "false-size.zip"
    with ZipFile(archive_path, "w") as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        for path in network.iterdir():
            if path.name != "manifest.json":
                archive.write(path, path.name)
    with pytest.raises(ValueError, match="Artifact byte count mismatch: decoded_topology"):
        verify_artifact(archive_path)


@pytest.mark.parametrize(
    ("case", "message"),
    [
        ("missing-binding-check", "H0 built-in producer binding check is missing"),
        ("wrong-grid-size", "Artifact byte count mismatch: grid.parquet"),
        ("wrong-h0-settings", "H0 model history differs from supported replay settings"),
    ],
)
def test_directed_a1_rejects_incomplete_h0_evidence(saved_study, capsys, case, message):
    command, network, _ = saved_study
    h_bundle = Path(command[3])

    def edit(manifest, record):
        if case == "missing-binding-check":
            del record["execution"]["h0_bindings"]
        elif case == "wrong-grid-size":
            manifest["files"]["grid.parquet"]["bytes"] += 1
        else:
            manifest["provenance"]["model_history"][0]["implementation_version"] = 2
            record["settings"] = manifest["provenance"]

    if case == "wrong-h0-settings":
        # Reach the contract independently of the unchanged Parquet metadata.
        from uas_planner.storage.provenance import verified_manifest_bytes
        from uas_planner.storage.walking_lineage import validate_h

        rewrite_record(h_bundle, edit)
        raw = (h_bundle / "manifest.json").read_text()
        item = {
            "manifest_json": raw,
            "upstream_provenance": json.loads((h_bundle / "provenance.json").read_bytes()),
        }
        study_sha = checksum(Path(command[1]) / "study.json")
        with pytest.raises(ValueError, match=message):
            validate_h(item, study_sha, verified_manifest_bytes)
    else:
        rewrite_record(h_bundle, edit)
        assert main([*command, "--walking-network", str(network)]) == 1
        assert message in capsys.readouterr().err


def test_prospective_network_rejects_substituted_decoder(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(BUILDER.parent))
    builder = importlib.import_module("build_network")
    decode = builder.source_topology.decode_ways
    monkeypatch.setattr(builder.source_topology, "decode_ways", lambda *a, **kw: decode(*a, **kw))
    with pytest.raises(ValueError, match="Substituted walking network producer callable"):
        builder.prospective_network(tmp_path / "study", tmp_path / "network")


def test_directed_a1_rejects_substituted_attachment(tmp_path, monkeypatch, capsys):
    from uas_planner.acquisition import pedestrian_candidate_paths

    attach = pedestrian_candidate_paths.attach_walking_endpoints
    monkeypatch.setattr(
        pedestrian_candidate_paths, "attach_walking_endpoints", lambda *a, **kw: attach(*a, **kw)
    )
    assert (
        main(
            [
                "study-pedestrian-candidates",
                str(tmp_path / "study"),
                "--demand-bundle",
                str(tmp_path / "H"),
                "--walking-network",
                str(tmp_path / "network"),
                "--output-root",
                str(tmp_path),
            ]
        )
        == 1
    )
    assert "Substituted directed A1 producer callable" in capsys.readouterr().err
