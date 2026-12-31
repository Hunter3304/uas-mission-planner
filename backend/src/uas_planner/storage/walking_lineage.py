"""Required evidence for prospective source-ID network and spatial A1 products."""

from collections import Counter
from hashlib import sha256
from json import dumps
from math import isfinite

from uas_planner.pedestrian.destinations.paths import DESTINATION_ATTRACTIVENESS_RULE
from uas_planner.pedestrian.destinations.selection import DEFAULT_SEED, candidate_parameters
from uas_planner.pedestrian.network.access import WP1_ENDPOINT_POLICY, WP1_POLICY
from uas_planner.pedestrian.network.attachments import SNAP_LIMIT_M

NETWORK_CONTRACT = "wp3-walking-network-v1"
A1_CONTRACT = "wp3-directed-a1-v1"
NETWORK_TYPE = "pedestrian-walking-network"
WALKING_NETWORK_LAYOUT = "pedestrian-network-v1"
DESTINATION_LAYOUT = "pedestrian-destinations-v1"
H0_BINDING_CHECK = "built-in-h0-v2"
_H0_MODULES = {
    "built-in-h0-v1": {
        "acquisition/pedestrian_demand.py",
        "acquisition/pedestrian_inputs.py",
    },
    H0_BINDING_CHECK: {
        "pedestrian/artifacts/demand.py",
        "pedestrian/demand/adjustment.py",
        "pedestrian/demand/estimation.py",
        "pedestrian/demand/inputs.py",
    },
}
GRAPH_FILE = "walking_network.json"
TOPOLOGY_FILE = "decoded_topology.json"
VALIDATION_FILE = "validation.json"
A1_FILES = {
    "exposure_cells.parquet",
    "walking_origin_allocations.parquet",
    "walking_paths.parquet",
    "walking_segments.parquet",
    "walking_path_arcs.parquet",
    VALIDATION_FILE,
}


def replay_command(contract, settings=None):
    if contract == NETWORK_CONTRACT:
        return [
            "python",
            "doc/experiments/iteration-027/v3/build_network.py",
            "--wp1",
            "--study",
            "<study-directory>",
            "--output-root",
            "<output-root>",
        ]
    argv = [
        "python",
        "-m",
        "uas_planner.cli",
        "study-pedestrian-candidates",
        "<study-directory>",
        "--demand-bundle",
        "<H-bundle>",
        "--walking-network",
        "<network-bundle>",
        "--output-root",
        "<output-root>",
        "--strategy",
        settings["strategy"],
        "--max-destinations",
        str(settings["max_destinations"]),
        "--walk-limit-m",
        str(float(settings["walk_limit_m"])),
    ]
    if settings["strategy"] == "stratified":
        argv.extend(("--seed", str(settings["seed"])))
    return argv


def demand_command(boundary_release, rate_flag, factor):
    return [
        "python",
        "-m",
        "uas_planner.cli",
        "study-pedestrian-demand",
        "<study-directory>",
        "--boundaries",
        "<municipal-boundaries>",
        "--boundary-release",
        boundary_release,
        rate_flag,
        "<walking-rate-source>",
        "--model",
        "H0",
        "--walking-demand-factor",
        str(float(factor)),
    ]


def digest_ok(value):
    return (
        isinstance(value, str)
        and len(value) == 64
        and not set(value).difference("0123456789abcdef")
    )


def require(test, message):
    if not test:
        raise ValueError(f"Walking lineage: {message}.")


def canonical_digest(value):
    raw = (dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()
    return sha256(raw).hexdigest()


def required_contract(manifest):
    if manifest.get("type") == NETWORK_TYPE:
        return NETWORK_CONTRACT
    if manifest.get("type") == "pedestrian-candidates":
        network = manifest.get("provenance", {}).get("walking_network", {})
        if network or "walking_path_arcs.parquet" in manifest["files"]:
            return A1_CONTRACT
    return None


def recorded_files(manifest, record, inventory):
    require(set(manifest["files"]) == inventory, "required artifact inventory differs")
    for item in manifest["files"].values():
        require(
            digest_ok(item.get("sha256")) and type(item.get("bytes")) is int and item["bytes"] > 0,
            "invalid artifact receipt",
        )
    validation = record["validation"]
    require(
        canonical_digest(validation) == manifest["files"][VALIDATION_FILE]["sha256"]
        and validation.get("status") == "passed",
        "validation receipt is missing, inconsistent, or did not pass",
    )
    return validation


def required_execution(record):
    producer, execution = record["producer"], record["execution"]
    code = "uas_planner/"
    scripts = "doc/experiments/iteration-027/"
    layout = execution.get("walking_network_layout")
    require(layout in (None, WALKING_NETWORK_LAYOUT), "unsupported walking network source layout")
    relocated = layout == WALKING_NETWORK_LAYOUT
    destination_layout = execution.get("destination_layout")
    require(
        destination_layout in (None, DESTINATION_LAYOUT), "unsupported destination source layout"
    )
    required = {
        "build-wp1-walking-network": {
            scripts + item
            for item in (
                "v3/build_network.py",
                "v3/source_topology.py",
                "v3/facility_refs.py",
                "reconstruct.py",
                "v2/reconstruct.py",
            )
        }
        | (
            {
                code + "pedestrian/network/access.py",
                code + "pedestrian/network/directed.py",
                code + "pedestrian/network/physical.py",
            }
            if relocated
            else {code + "core/pedestrian_access.py", scripts + "v3/wp1_access.py"}
        ),
        "study-pedestrian-candidates": {code + "core/pedestrian_exposure.py"}
        | (
            {
                code + "pedestrian/artifacts/candidates.py",
                code + "pedestrian/destinations/candidates.py",
                code + "pedestrian/destinations/paths.py",
                code + "pedestrian/destinations/selection.py",
                code + "pedestrian/destinations/weights.py",
            }
            if destination_layout == DESTINATION_LAYOUT
            else {
                code + "acquisition/pedestrian_candidate_paths.py",
                code + "core/pedestrian_candidates.py",
            }
        )
        | (
            {
                code + "pedestrian/artifacts/network.py",
                code + "pedestrian/network/access.py",
                code + "pedestrian/network/attachments.py",
                code + "pedestrian/network/directed.py",
                code + "pedestrian/network/inputs.py",
            }
            if relocated
            else {code + "acquisition/pedestrian_directed.py"}
        ),
    }
    stage = record["stage"]
    if stage == "study-pedestrian-demand":
        modules = _H0_MODULES.get(execution.get("h0_bindings"))
        require(modules is not None, "H0 built-in producer binding check is missing")
        required_modules = {code + path for path in modules | {"core/population_costs.py"}}
    else:
        required_modules = required[stage]
    require(
        required_modules <= producer.get("loaded_modules", {}).keys(),
        "required loaded producer modules are missing",
    )
    commit = producer.get("git_commit")
    require(
        isinstance(commit, str)
        and len(commit) in (40, 64)
        and set(commit) <= set("0123456789abcdef")
        and type(producer.get("worktree_dirty")) is bool,
        "producer revision or worktree capture is missing",
    )
    require(
        digest_ok(producer.get("lock_sha256"))
        and digest_ok(producer.get("python_executable_sha256"))
        and producer.get("python")
        and producer.get("platform")
        and all(
            producer.get("dependencies", {}).get(name)
            for name in ("numpy", "networkx", "pyarrow", "pyogrio", "shapely", "pyproj")
        )
        and all(
            producer.get("native", {}).get(name)
            for name in ("gdal", "rasterio_gdal", "proj", "geos", "zlib")
        )
        and digest_ok(producer["native"].get("proj_database_sha256"))
        and type(producer["native"].get("proj_network_enabled")) is bool
        and producer.get("loaded_modules")
        and all(digest_ok(value) for value in producer["loaded_modules"].values()),
        "producer code or execution environment evidence is incomplete",
    )
    require(
        isinstance(execution.get("argv"), list)
        and len(execution["argv"]) >= 2
        and all(isinstance(arg, str) and arg for arg in execution["argv"]),
        "replay command is missing",
    )


def roles(record, expected):
    items = record["inputs"]
    require(
        Counter(item["role"] for item in items) == Counter(expected), "required input roles differ"
    )
    for item in items:
        if item["role"] in {"H", "walking_network"}:
            require(
                item.get("kind") == "bundle" and item.get("manifest_json"),
                "exact upstream manifest is missing",
            )
        else:
            require(
                item.get("kind") == "file" and digest_ok(item.get("sha256")) and item.get("name"),
                "input file receipt is incomplete",
            )
    return {item["role"]: item for item in items if item["role"] != "osm"}


def validate_h(item, source_study, parse_manifest):
    h = parse_manifest(item["manifest_json"].encode())
    record = item["upstream_provenance"]
    require(
        h.get("type") == "pedestrian-demand"
        and h.get("schema_version") == 1
        and set(h["files"]) == {"grid.parquet", "demand.parquet"}
        and record
        and record["stage"] == "study-pedestrian-demand"
        and record["status"] == "recorded",
        "H input needs a recorded H0 producer and the exact H inventory",
    )
    settings = h["provenance"]
    require(
        settings == record["settings"]
        and settings.get("study_sha256") == source_study
        and settings.get("stage") == "H"
        and settings.get("crs") == "EPSG:25832"
        and settings["model_history"][-1]["model"] == "H0"
        and settings.get("grid_sha256") == h["files"]["grid.parquet"]["sha256"]
        and digest_ok(settings.get("grid_key")),
        "H0 settings, study or grid identity disagree",
    )
    source = settings["source"]
    rates = "walking_rates" if "walking_rates" in source else "sae"
    require(set(source) == {"ghsl", "boundaries", rates}, "H0 source type is ambiguous")
    expected = {
        "study": source_study,
        "population_raster": source["ghsl"]["sha256"],
        "municipal_boundaries": source["boundaries"]["sha256"],
        rates: source[rates]["sha256"],
    }
    inputs = record["inputs"]
    require(
        len(inputs) == len(expected)
        and all(row.get("kind") == "file" and digest_ok(row.get("sha256")) for row in inputs)
        and {row["role"]: row["sha256"] for row in inputs} == expected
        and digest_ok(record["producer"].get("snapshot_sha256"))
        and record["producer"].get("git_commit")
        and record["producer"].get("python"),
        "H0 source receipts or producer identity are incomplete or inconsistent",
    )
    required_execution(record)
    demand_params = settings["model_history"][-1]["parameters"]
    adjustment = demand_params.get("demand_adjustment")
    factor = (
        adjustment["factor"] if adjustment is not None else demand_params["walking_demand_factor"]
    )
    require(type(factor) in (float, int) and isfinite(factor) and factor > 0, "invalid H0 factor")
    expected_params = (
        {"walking_demand_factor": factor}
        if factor == 1
        else {"demand_adjustment": {"type": "scale", "version": 1, "factor": factor}}
    )
    if rates == "walking_rates":
        expected_params["rate_source"] = "direct-csv"
    require(
        canonical_digest(settings["model_history"])
        == canonical_digest(
            [
                {
                    "stage": "H",
                    "model": "H0",
                    "implementation_version": 1,
                    "parameters": expected_params,
                }
            ]
        ),
        "H0 model history differs from supported replay settings",
    )
    require(
        record["execution"]["argv"]
        == demand_command(
            source["boundaries"]["release"],
            "--walking-rates" if rates == "walking_rates" else "--mid-workbook",
            factor,
        ),
        "H0 replay command differs from effective settings",
    )
    return h


def validate_network(manifest, record):
    require(record["stage"] == "build-wp1-walking-network", "incompatible network producer stage")
    require(
        record["execution"]["argv"] == replay_command(NETWORK_CONTRACT),
        "network replay command differs",
    )
    validation = recorded_files(manifest, record, {GRAPH_FILE, TOPOLOGY_FILE, VALIDATION_FILE})
    inputs = roles(record, ["study", "osm_pbf", "osm_gpkg"])
    settings = record["settings"]
    require(
        settings == manifest["provenance"]
        and settings.get("policy") == WP1_POLICY
        and settings.get("endpoint_policy") == WP1_ENDPOINT_POLICY
        and settings.get("crs") == "EPSG:25832"
        and set(settings.get("bounds", {})) == {"west", "south", "east", "north"}
        and settings.get("decoder") == "osm-pbf-dense-ordered-highway-refs-v1"
        and settings.get("inventory") == "study-geopackage-highway-lines",
        "network policy, extent, decoder or CRS is incompatible",
    )
    require(
        settings["study_sha256"] == inputs["study"]["sha256"]
        and settings["pbf_sha256"] == inputs["osm_pbf"]["sha256"]
        and settings["gpkg_sha256"] == inputs["osm_gpkg"]["sha256"]
        and settings["pbf_path"] == inputs["osm_pbf"]["name"]
        and inputs["osm_gpkg"]["name"] == "osm/features.gpkg",
        "network source receipts disagree",
    )
    require(
        validation["check"] == "pbf-way-node-inventory-and-graph-arcs"
        and validation["pbf_sha256"] == settings["pbf_sha256"]
        and validation["topology_sha256"] == manifest["files"][TOPOLOGY_FILE]["sha256"]
        and validation["graph_sha256"] == manifest["files"][GRAPH_FILE]["sha256"]
        and all(
            type(validation[key]) is int and validation[key] > 0
            for key in ("source_ways", "source_nodes", "physical_arcs")
        ),
        "network validation is not bound to the PBF, decoded topology and graph",
    )


def validate_a1(manifest, record, parse_manifest):
    require(record["stage"] == "study-pedestrian-candidates", "incompatible A1 producer stage")
    validation = recorded_files(manifest, record, A1_FILES)
    inputs = roles(record, ["study", "H", "walking_network", "osm", "osm"])
    settings = manifest["provenance"]
    network = settings["walking_network"]
    upstream = inputs["walking_network"]
    net = parse_manifest(upstream["manifest_json"].encode())
    source = net["provenance"]
    require(
        record["settings"] == settings
        and net.get("contract") == NETWORK_CONTRACT
        and upstream["upstream_provenance"]
        and source["study_sha256"] == settings["study_sha256"] == inputs["study"]["sha256"]
        and network
        == {
            "graph_type": "source_id_directed_multigraph",
            "policy": WP1_POLICY,
            "endpoint_policy": WP1_ENDPOINT_POLICY,
            "sha256": net["files"][GRAPH_FILE]["sha256"],
            "artifact_version": upstream["version"],
            "manifest_sha256": upstream["manifest_sha256"],
        },
        "A1 network attribution differs from the verified directed bundle",
    )
    require(
        {item["name"]: item["sha256"] for item in record["inputs"] if item["role"] == "osm"}
        == settings["source"]["sha256"]
        == {"osm/features.gpkg": source["gpkg_sha256"], source["pbf_path"]: source["pbf_sha256"]},
        "A1 OSM inputs differ from the network and model receipts",
    )
    h = validate_h(inputs["H"], settings["study_sha256"], parse_manifest)
    require(
        settings["upstream"]["H"]
        == {"artifact_version": h["version"], "provenance": h["provenance"]}
        and settings["grid_key"] == h["provenance"]["grid_key"],
        "A1 H0 or grid attribution differs from the verified H input",
    )
    history = settings["model_history"]
    require(
        canonical_digest(history[:-1]) == canonical_digest(h["provenance"]["model_history"]),
        "A1 upstream model history differs from the verified H input",
    )
    model = history[-1]
    parameters = model["parameters"]
    require(
        settings.get("crs") == "EPSG:25832"
        and settings.get("distance_unit") == "m"
        and settings.get("geometry_encoding") == "WKB"
        and settings.get("demand_unit") == "trips/day"
        and settings.get("stage") == "D.1"
        and type(parameters["walk_limit_m"]) in (int, float),
        "A1 effective candidate settings are incomplete or incompatible",
    )
    effective = candidate_parameters(
        model["model"],
        parameters["max_destinations"],
        parameters["walk_limit_m"],
        parameters.get("seed", DEFAULT_SEED),
    )
    expected_model = {
        "stage": "D.1",
        "model": effective["strategy"],
        "implementation_version": 4,
        "parameters": {
            **effective,
            "snap_limit_m": SNAP_LIMIT_M,
            "destination_attractiveness_rule": DESTINATION_ATTRACTIVENESS_RULE,
        },
    }
    require(
        canonical_digest(model) == canonical_digest(expected_model),
        "A1 effective candidate configuration differs from supported replay settings",
    )
    require(
        record["execution"]["argv"] == replay_command(A1_CONTRACT, effective),
        "A1 replay command differs",
    )
    require(
        validation["check"] == "directed-path-and-segment-reconciliation"
        and validation["network_manifest_sha256"] == upstream["manifest_sha256"]
        and validation["path_count"] == manifest["path_count"]
        and validation["segment_count"] == manifest["segment_count"]
        and validation["arc_count"] == manifest["arc_count"]
        and all(
            type(validation[key]) is int and validation[key] >= 0
            for key in ("path_count", "segment_count", "arc_count")
        ),
        "A1 validation receipt does not match the output or network",
    )


def validate_contract(manifest, record, parse_manifest):
    expected = required_contract(manifest)
    if manifest.get("contract") is None and expected is None:
        return
    try:
        require(
            expected is not None
            and manifest.get("contract") == expected
            and manifest.get("schema_version") == 1,
            "missing or incompatible stage contract",
        )
        require(
            record is not None
            and record.get("contract") == expected
            and record.get("status") == "recorded"
            and not record["gaps"],
            "required producer lineage is incomplete",
        )
        required_execution(record)
        if expected == NETWORK_CONTRACT:
            validate_network(manifest, record)
        else:
            validate_a1(manifest, record, parse_manifest)
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError(f"Walking lineage: missing or invalid required evidence ({exc}).") from exc
