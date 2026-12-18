"""Export spatial A1 paths and replay destination choice."""

from collections import defaultdict
from contextlib import ExitStack
from hashlib import sha256
from itertools import groupby
from json import loads
from math import fsum, isclose, isfinite
from os import environ
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from uas_planner.acquisition.pedestrian_artifacts import (
    CELLS,
    ORIGIN_ALLOCATIONS,
    PATHS,
    SEGMENTS,
    WALKING_ARCS,
    checked_segments,
    walking_arc_row,
    walking_origin_rows,
)
from uas_planner.acquisition.pedestrian_assignment import (
    COLLECTION as ASSIGNMENT_COLLECTION,
)
from uas_planner.acquisition.pedestrian_assignment import (
    COVERAGE,
    COVERAGE_FILE,
    DESTINATION_SCORES,
    DESTINATION_SCORES_FILE,
    FLOAT_SCORE_PATHS,
    ORIGIN_FILE,
    PATH_FILE,
    SEGMENT_FILE,
    UNASSIGNED,
    UNASSIGNED_FILE,
    WEIGHTS,
    WEIGHTS_FILE,
)
from uas_planner.acquisition.pedestrian_demand import CRS, load_demand
from uas_planner.acquisition.pedestrian_directed import (
    attach_walking_endpoints,
    load_walking_network,
)
from uas_planner.acquisition.pedestrian_network import study_osm, study_osm_features
from uas_planner.core.geodata import checksum, read_json, safe_file, signature
from uas_planner.core.pedestrian_candidates import (
    DEFAULT_SEED,
    candidate_parameters,
    destination_selector,
)
from uas_planner.core.pedestrian_exposure import (
    DESTINATION_ATTRACTIVENESS_RULE,
    DESTINATION_LIMIT,
    DISTANCE_DECAY_EXPONENT,
    DISTANCE_DECAY_M,
    SNAP_LIMIT_M,
    WALK_LIMIT_M,
    assign_walking_paths,
    destination_weights,
)
from uas_planner.storage.artifacts import (
    ParquetRows,
    staging_directory,
    with_model_provenance,
    write_rows,
)
from uas_planner.storage.logbook import data_root
from uas_planner.storage.provenance import (
    artifact_run,
    bundle_evidence,
    file_evidence,
    read_manifest,
    verified_manifest_bytes,
)
from uas_planner.storage.walking_execution import callable_bindings, remember_source
from uas_planner.storage.walking_lineage import (
    A1_CONTRACT,
    VALIDATION_FILE,
    replay_command,
    validate_h,
)

remember_source(__file__)


COLLECTION = "pedestrian-candidates"
CELL_FILE = "exposure_cells.parquet"
ARC_FILE = "walking_path_arcs.parquet"
SPATIAL_PATHS = PATHS.remove(PATHS.get_field_index("daily_trips"))
FLOAT_SCORE_SPATIAL_PATHS = FLOAT_SCORE_PATHS.remove(
    FLOAT_SCORE_PATHS.get_field_index("daily_trips")
)
SPATIAL_CELLS = CELLS.append(pa.field("uncertain_path_shelter", pa.bool_()))
SCHEMAS = {
    CELL_FILE: SPATIAL_CELLS,
    ORIGIN_FILE: ORIGIN_ALLOCATIONS,
    PATH_FILE: SPATIAL_PATHS,
    SEGMENT_FILE: SEGMENTS,
}


def candidate_schemas(provenance):
    schemas = dict(SCHEMAS)
    if provenance.get("walking_network", {}).get("graph_type") == "source_id_directed_multigraph":
        schemas[ARC_FILE] = WALKING_ARCS
    if provenance.get("destination_attractiveness_storage") == "float64":
        schemas[PATH_FILE] = FLOAT_SCORE_SPATIAL_PATHS
    return schemas


def candidate_provenance(demand, parameters, source):
    upstream = demand.provenance
    return {
        "stage": "D.1",
        "model_history": [
            *upstream["model_history"],
            {
                "stage": "D.1",
                "model": parameters["strategy"],
                "implementation_version": 2 if parameters["strategy"] == "stratified" else 1,
                "parameters": {
                    **parameters,
                    "snap_limit_m": SNAP_LIMIT_M,
                    "destination_attractiveness_rule": DESTINATION_ATTRACTIVENESS_RULE,
                },
            },
        ],
        "upstream": {"H": {"artifact_version": demand.artifact_version, "provenance": upstream}},
        "study_sha256": upstream["study_sha256"],
        "grid_key": upstream["grid_key"],
        "crs": CRS,
        "demand_unit": "trips/day",
        "distance_unit": "m",
        "geometry_encoding": "WKB",
        "source": source,
    }


def spatial_cells(demand, coverage_rows):
    for row in coverage_rows:
        allocations = demand.shares[row["cell_id"]]
        reason = row["baseline_coverage_reason"]
        yield {
            **row,
            "municipality_id": max(allocations, key=lambda a: a["area_m2"])["municipality_id"],
            "municipality_allocations": [
                {
                    **share,
                    "population": 0.0 if share["population"] is None else share["population"],
                }
                for share in allocations
            ],
            "coverage_status": "unresolved" if reason else "known",
            "coverage_reason": reason,
        }


def copy_parquet(source, target, schema):
    """Project and restamp a table in record batches."""
    with pq.ParquetWriter(target, schema, compression="zstd") as writer:
        for batch in source.iter_batches(columns=schema.names):
            writer.write_batch(batch.replace_schema_metadata(schema.metadata))


def publish_candidates(stage, demand, provenance, *, run, diagnostics=None, gaps=()):
    descriptor = {
        "type": COLLECTION,
        "provenance": provenance,
        "daily_walking_departures": fsum(demand.departures),
        "diagnostics": diagnostics or {},
        "path_count": pq.ParquetFile(stage / PATH_FILE).metadata.num_rows,
        "segment_count": pq.ParquetFile(stage / SEGMENT_FILE).metadata.num_rows,
    }
    settings = dict(provenance)
    settings.setdefault(
        "walking_network",
        {
            "builder": "uas_planner.core.pedestrian_exposure.walking_graph",
            "access_policy": "uas_planner.core.pedestrian_exposure.is_walkable",
            "graph_type": "undirected_coordinate_and_layer",
        },
    )
    options = {}
    if run.contract:
        descriptor["arc_count"] = pq.ParquetFile(stage / ARC_FILE).metadata.num_rows
        options = {
            "file_names": [*candidate_schemas(provenance), VALIDATION_FILE],
            "validation": {
                "check": "directed-path-and-segment-reconciliation",
                "status": "passed",
                "network_manifest_sha256": provenance["walking_network"]["manifest_sha256"],
                **{name: descriptor[name] for name in ("path_count", "segment_count", "arc_count")},
            },
        }
    version = run.publish(stage, descriptor, settings=settings, gaps=gaps, **options)
    return {**descriptor, "artifact_path": str(stage.parent / version), "artifact_version": version}


def prepare_candidates(
    directory,
    demand_bundle,
    *,
    walking_network=None,
    legacy_walking_network=False,
    strategy="knn",
    max_destinations=DESTINATION_LIMIT,
    walk_limit_m=WALK_LIMIT_M,
    seed=DEFAULT_SEED,
    output_root=None,
    progress=print,
):
    """Prepare A1 using the selected strategy, without weighting any path."""
    if type(legacy_walking_network) is not bool:
        raise ValueError("legacy_walking_network must be a Boolean.")
    if (walking_network is not None) == legacy_walking_network:
        raise ValueError("Select exactly one WP1 walking network or explicit legacy replay.")
    # The replay CLI parses the walk limit as a float, including integral defaults.
    if walking_network is not None and type(walk_limit_m) is int:
        walk_limit_m = float(walk_limit_m)
    parameters = candidate_parameters(strategy, max_destinations, walk_limit_m, seed)
    directory = Path(directory).resolve()
    root = data_root(output_root or environ.get("UAS_DATA_DIR") or directory.parent)
    options = {}
    if walking_network is not None:
        _require_candidate_bindings()
        options = {
            "contract": A1_CONTRACT,
            "command": replay_command(A1_CONTRACT, parameters),
        }
    with artifact_run(root / ".logbuch", "study-pedestrian-candidates", **options) as run:
        return _prepare_candidates(
            directory, demand_bundle, parameters, root, progress, run, walking_network
        )


def _prepare_candidates(directory, demand_bundle, parameters, root, progress, run, walking_network):
    study = safe_file(directory, "study.json")
    evidence = file_evidence("study", study)
    run.add(evidence)
    manifest = read_json(study)
    evidence.verify()
    demand = load_demand(demand_bundle, study_sha256=evidence.record["sha256"], run=run)
    attachments = None
    if walking_network is not None:
        h_input = next(item.record for item in run.inputs if item.record["role"] == "H")
        validate_h(h_input, evidence.record["sha256"], verified_manifest_bytes)
    if walking_network is None:
        progress("Reading saved OSM roads and destinations for explicit legacy replay.")
        graph, destinations, source = study_osm(directory, manifest)
    else:
        progress("Verifying the WP1 directed walking graph and attaching saved OSM destinations.")
        graph, access, graph_evidence, network = load_walking_network(
            walking_network, evidence.record["sha256"], manifest
        )
        run.add(graph_evidence)
        _, facilities, source = study_osm_features(
            directory, manifest, include_roads=False, legacy_access=False
        )
        node_ids, snap, destinations, attachment_diagnostics = attach_walking_endpoints(
            graph, access, facilities
        )
        attachments = (node_ids, snap)
    if not graph or (walking_network is None and not destinations):
        raise ValueError("The saved OSM sources yielded no usable walking network or destinations.")
    osm_hashes = source.get("sha256", {})
    run.add(
        *(
            file_evidence("osm", safe_file(directory, name), expected=digest, name=name)
            for name, digest in osm_hashes.items()
        )
    )
    gaps = () if osm_hashes else ("OSM source bytes were not identified by the loader.",)
    provenance = candidate_provenance(demand, parameters, source)
    if walking_network is not None:
        provenance["walking_network"] = network
        provenance["model_history"][-1]["implementation_version"] = 4
    schemas = {
        name: with_model_provenance(schema, provenance)
        for name, schema in candidate_schemas(provenance).items()
    }
    origin_ids = {}
    progress(
        f"Selecting {parameters['strategy']} walking candidates "
        f"on {graph.number_of_edges():,} mapped edges."
    )
    with staging_directory(root / ".logbuch", COLLECTION) as stage:
        with ExitStack() as stack:
            paths = stack.enter_context(ParquetRows(stage / PATH_FILE, schemas[PATH_FILE]))
            segments = stack.enter_context(ParquetRows(stage / SEGMENT_FILE, schemas[SEGMENT_FILE]))
            capture_arc = None
            if ARC_FILE in schemas:
                arcs = stack.enter_context(ParquetRows(stage / ARC_FILE, schemas[ARC_FILE]))

                def capture_arc(*arc):
                    arcs.append(walking_arc_row(*arc))

            def capture(path, pieces):
                paths.append(path)
                for piece in checked_segments(path, pieces):
                    segments.append(piece)

            unavailable, diagnostics, _, uncertain = assign_walking_paths(
                demand.cells,
                demand.departures,
                graph,
                destinations,
                max_destinations=parameters["max_destinations"],
                select_destinations=destination_selector(graph, parameters),
                capture=capture,
                capture_origin=origin_ids.__setitem__,
                weight_paths=False,
                directed_attachments=attachments,
                capture_arc=capture_arc,
            )
        if attachments is not None:
            diagnostics["directed_endpoint_decisions"] = attachment_diagnostics
            _require_candidate_bindings()
        coverage = (
            {
                "cell_id": cell_id,
                "geometry": polygon.wkb,
                "area_m2": polygon.area,
                "population": population,
                "baseline_coverage_reason": unavailable.get(index),
                "uncertain_path_shelter": index in uncertain,
            }
            for index, (polygon, cell_id, population) in enumerate(demand.cells)
        )
        write_rows(stage / CELL_FILE, schemas[CELL_FILE], spatial_cells(demand, coverage))
        write_rows(
            stage / ORIGIN_FILE,
            schemas[ORIGIN_FILE],
            walking_origin_rows(demand.shares, origin_ids),
        )
        return publish_candidates(
            stage, demand, provenance, run=run, diagnostics=diagnostics, gaps=gaps
        )


def load_candidates(directory, *, run=None):
    directory = Path(directory).resolve()
    manifest, manifest_sha = read_manifest(directory)
    content = {key: value for key, value in manifest.items() if key != "version"}
    if manifest.get("type") != COLLECTION or manifest.get("schema_version") != 1:
        raise ValueError("Unsupported spatial A1 bundle schema.")
    provenance = manifest["provenance"]
    schemas = candidate_schemas(provenance)
    inventory = set(schemas)
    if manifest.get("contract") == A1_CONTRACT:
        inventory.add(VALIDATION_FILE)
    if manifest.get("version") != signature(content) or manifest["files"].keys() != inventory:
        raise ValueError("Spatial A1 manifest checksum or table list mismatch.")
    if (provenance["crs"], provenance["distance_unit"], provenance["demand_unit"]) != (
        CRS,
        "m",
        "trips/day",
    ):
        raise ValueError("Unsupported spatial A1 CRS or units.")
    tables = {}
    for name, schema in schemas.items():
        path = safe_file(directory, name)
        if checksum(path) != manifest["files"][name]["sha256"]:
            raise ValueError(f"Spatial A1 checksum mismatch: {name}.")
        table = pq.ParquetFile(path)
        expected = with_model_provenance(schema, provenance)
        if (
            not table.schema_arrow.equals(schema)
            or table.schema_arrow.metadata != expected.metadata
        ):
            raise ValueError(f"Spatial A1 schema or provenance mismatch: {name}.")
        tables[name] = table
    if run is not None or "lineage" in manifest:
        evidence = bundle_evidence(
            "A1", directory, manifest, manifest_sha, exact=manifest.get("contract") == A1_CONTRACT
        )
        if manifest.get("contract") == A1_CONTRACT:
            evidence.verify()
        if run is not None:
            run.add(evidence)
    return manifest, tables


def _read_facility_scores(directory, a1, paths, *, run):
    directory = Path(directory).resolve()
    manifest, manifest_sha = read_manifest(directory)
    content = {key: value for key, value in manifest.items() if key != "version"}
    if (
        manifest.get("version") != signature(content)
        or manifest.get("type") != "pedestrian-destination-attractiveness"
        or manifest.get("profile") != "full_destination_scenario"
        or manifest.get("scoring_rule") != "facility-based"
        or manifest.get("a1_version") != a1["version"]
    ):
        raise ValueError("Facility scores must come from the full scoring run for this A1.")
    name = "destination_attractiveness.parquet"
    path = safe_file(directory, name)
    if checksum(path) != manifest["files"][name]["sha256"]:
        raise ValueError("Facility score checksum mismatch.")
    rows = pq.read_table(path, columns=DESTINATION_SCORES.names)
    if not rows.schema.equals(DESTINATION_SCORES, check_metadata=False):
        raise ValueError("Unexpected facility score columns or types.")
    scores = {}
    for row in rows.to_pylist():
        key, value = row["destination_id"], row["destination_attractiveness"]
        if not key or key in scores or value is None or not isfinite(value) or value <= 0:
            raise ValueError(f"Missing, duplicate, or invalid facility score for {key}.")
        scores[key] = value
    expected = {
        key
        for batch in paths.iter_batches(columns=["destination_id"])
        for key in batch.column(0).to_pylist()
    }
    if scores.keys() != expected:
        raise ValueError("Facility scores do not cover the exact A1 destination set.")
    run.add(bundle_evidence("destination_attractiveness", directory, manifest, manifest_sha))
    return scores, {
        "artifact_version": manifest["version"],
        "sha256": manifest["files"][name]["sha256"],
    }


def rescore_candidates(a1_bundle, attractiveness_bundle, *, output_root=None):
    """Make a self-contained spatial A1 with the exact full-profile scores."""
    root = data_root(output_root or environ.get("UAS_DATA_DIR"))
    with artifact_run(root / ".logbuch", "study-pedestrian-rescore-a1") as run:
        return _rescore_candidates(a1_bundle, attractiveness_bundle, root, run)


def _rescore_candidates(a1_bundle, attractiveness_bundle, root, run):
    manifest, tables = load_candidates(a1_bundle, run=run)
    scores, receipt = _read_facility_scores(
        attractiveness_bundle, manifest, tables[PATH_FILE], run=run
    )
    original = manifest["provenance"]
    model = original["model_history"][-1]
    provenance = {
        **original,
        "destination_attractiveness_storage": "float64",
        "model_history": [
            *original["model_history"][:-1],
            {
                **model,
                "parameters": {
                    **model["parameters"],
                    "destination_attractiveness_rule": "full_destination_scenario",
                },
            },
        ],
        "upstream": {
            **original["upstream"],
            "base_D.1": {"artifact_version": manifest["version"]},
            "destination_attractiveness": receipt,
        },
    }
    descriptor = {
        key: manifest[key]
        for key in (
            "type",
            "daily_walking_departures",
            "diagnostics",
            "path_count",
            "segment_count",
        )
    }
    descriptor["provenance"] = provenance
    with staging_directory(root / ".logbuch", COLLECTION) as stage:
        for name, base in candidate_schemas(provenance).items():
            if name != PATH_FILE:
                copy_parquet(tables[name], stage / name, with_model_provenance(base, provenance))
                continue
            schema = with_model_provenance(FLOAT_SCORE_SPATIAL_PATHS, provenance)
            index = schema.get_field_index("destination_attractiveness")
            with pq.ParquetWriter(stage / name, schema, compression="zstd") as target:
                for batch in tables[name].iter_batches():
                    ids = batch.column(batch.schema.get_field_index("destination_id"))
                    values = pa.array([scores[key] for key in ids.to_pylist()], type=pa.float64())
                    columns = list(batch.columns)
                    columns[index] = values
                    target.write_batch(pa.RecordBatch.from_arrays(columns, schema=schema))
        version = run.publish(stage, descriptor, settings=provenance)
        return {
            **descriptor,
            "artifact_version": version,
            "artifact_path": str(stage.parent / version),
        }


def _decay_settings(model, config, offset_unit, *, run):
    if model not in {"D0", "M4", "legacy"}:
        raise ValueError(f"Unknown destination model: {model}")
    if model == "D0" and config is None:
        if offset_unit is not None:
            raise ValueError("D0 already specifies its distance scale in metres.")
        return "D0", {
            "distance_decay_m": DISTANCE_DECAY_M,
            "distance_decay_exponent": DISTANCE_DECAY_EXPONENT,
        }

    if config is None:
        filename = (
            "distance_impedance_legacy.json" if model == "legacy" else "distance_impedance.json"
        )
        config = Path(__file__).with_name("config") / filename
        if model == "legacy" and offset_unit is None:
            offset_unit = "km"
    config = Path(config)
    raw = config.read_bytes()
    run.add(file_evidence("distance_decay_config", config, expected=sha256(raw).hexdigest()))
    document = loads(raw)
    if not isinstance(document, dict) or not isinstance(document.get("parameters"), dict):
        raise ValueError("Distance decay JSON must contain a function and parameters object.")
    function = document.get("function")
    values = document["parameters"]
    gamma = values.get("gamma")
    if type(gamma) not in (int, float) or not isfinite(gamma) or gamma <= 0:
        raise ValueError("Distance decay gamma must be a positive finite number.")
    settings = {
        "distance_decay_function": function,
        "distance_decay_exponent": gamma,
        "distance_decay_config": {"name": config.name, "sha256": sha256(raw).hexdigest()},
    }
    if function == "inverse_power":
        if set(values) != {"gamma"} or offset_unit is not None:
            raise ValueError("Inverse power accepts only gamma.")
        return "M4", settings
    if function != "shifted_inverse_power":
        raise ValueError(f"Unknown distance decay function: {function!r}")
    offset = values.get("d0")
    if set(values) != {"gamma", "d0"} or type(offset) not in (int, float):
        raise ValueError("Shifted inverse power requires numeric gamma and d0.")
    if offset_unit not in {"m", "km"}:
        raise ValueError("Specify --decay-offset-unit m or km for the supplied shifted config.")
    offset_m = offset * (1000 if offset_unit == "km" else 1)
    if not isfinite(offset_m) or offset_m <= 0:
        raise ValueError("Distance decay offset must be positive and finite in metres.")
    return "legacy", {
        **settings,
        "distance_decay_m": offset_m,
        "distance_decay_offset": {"value": offset, "unit": offset_unit},
    }


def weight_candidates(
    a1_bundle,
    *,
    output_root=None,
    attractiveness_bundle=None,
    model="D0",
    decay_config=None,
    decay_offset_unit=None,
):
    """Publish the final D assignment from the spatial A1 and H0 origin demand."""
    root = data_root(output_root or environ.get("UAS_DATA_DIR"))
    with artifact_run(root / ".logbuch", "study-pedestrian-weight") as run:
        model_id, decay_parameters = _decay_settings(
            model, decay_config, decay_offset_unit, run=run
        )
        return _weight_candidates(
            a1_bundle, attractiveness_bundle, model_id, decay_parameters, root, run
        )


def _weight_candidates(a1_bundle, attractiveness_bundle, model_id, decay_parameters, root, run):
    a1, tables = load_candidates(a1_bundle, run=run)
    upstream = a1["provenance"]
    source_parameters = upstream["model_history"][-1]["parameters"]
    inline_float = upstream.get("destination_attractiveness_storage") == "float64"
    provenance = {
        **upstream,
        "stage": "D",
        "model_history": [
            *upstream["model_history"],
            {
                "stage": "D",
                "model": model_id,
                "implementation_version": 2 if inline_float else 1,
                "parameters": {
                    **source_parameters,
                    **decay_parameters,
                },
            },
        ],
        "upstream": {**upstream["upstream"], "D.1": {"artifact_version": a1["version"]}},
    }
    facility_scores = None
    if attractiveness_bundle is not None:
        facility_scores, receipt = _read_facility_scores(
            attractiveness_bundle,
            a1,
            tables[PATH_FILE],
            run=run,
        )
        provenance["upstream"]["destination_attractiveness"] = receipt
        model = provenance["model_history"][-1]
        model["implementation_version"] = 2
        model["parameters"].update(
            {
                "destination_attractiveness_rule": "full_destination_scenario",
                "destination_attractiveness_input_table": DESTINATION_SCORES_FILE,
                "walking_paths_attractiveness_column": "legacy_a1_count",
            }
        )
    cells = tables[CELL_FILE].read().to_pylist()
    population = {row["cell_id"]: row["population"] for row in cells}
    origin_totals = defaultdict(list)
    cell_totals = defaultdict(list)
    origin_by_cell = {}
    for row in tables[ORIGIN_FILE].read().to_pylist():
        cell_id, origin = row["cell_id"], row["origin_id"]
        if cell_id not in population or origin_by_cell.setdefault(cell_id, origin) != origin:
            raise ValueError("Spatial A1 origin mapping does not match the grid.")
        trips = row["daily_trips"]
        if trips is not None:
            if not isfinite(trips) or trips < 0:
                raise ValueError("Spatial A1 contains invalid daily trips.")
            cell_totals[cell_id].append(trips)
    demand_by_cell = {cell_id: fsum(amounts) for cell_id, amounts in cell_totals.items()}
    for cell_id, trips in demand_by_cell.items():
        if trips and population[cell_id] is not None and origin_by_cell[cell_id] is not None:
            origin_totals[origin_by_cell[cell_id]].append(trips)

    def schema(base):
        return with_model_provenance(base, provenance)

    with staging_directory(root / ".logbuch", ASSIGNMENT_COLLECTION) as stage:
        assigned = _weight_paths(
            tables[PATH_FILE],
            origin_totals,
            source_parameters,
            stage,
            schema,
            decay_parameters=decay_parameters,
            facility_scores=facility_scores,
            path_schema=FLOAT_SCORE_PATHS if inline_float else PATHS,
        )
        if facility_scores is not None:
            write_rows(
                stage / DESTINATION_SCORES_FILE,
                schema(DESTINATION_SCORES),
                (
                    {"destination_id": key, "destination_attractiveness": score}
                    for key, score in sorted(facility_scores.items())
                ),
            )
        unassigned = []
        for cell_id, amount in demand_by_cell.items():
            origin = origin_by_cell[cell_id]
            if not amount or origin in assigned:
                continue
            if population[cell_id] is None:
                reason = "incomplete_ghsl"
            elif origin is None:
                reason = "no_mapped_connection"
            else:
                reason = "no_reachable_destination"
            unassigned.append({"cell_id": cell_id, "reason": reason, "daily_trips": amount})
        assigned_total = fsum(assigned.values())
        unassigned_total = fsum(row["daily_trips"] for row in unassigned)
        total = a1["daily_walking_departures"]
        if not isclose(total, assigned_total + unassigned_total, abs_tol=1e-7):
            raise ValueError("D.2 assignment does not reconcile with the A1 daily demand.")
        write_rows(stage / UNASSIGNED_FILE, schema(UNASSIGNED), unassigned)
        write_rows(
            stage / COVERAGE_FILE,
            schema(COVERAGE),
            ({**row, "baseline_coverage_reason": row["coverage_reason"]} for row in cells),
        )
        copy_parquet(tables[SEGMENT_FILE], stage / SEGMENT_FILE, schema(SEGMENTS))
        copy_parquet(tables[ORIGIN_FILE], stage / ORIGIN_FILE, schema(ORIGIN_ALLOCATIONS))
        descriptor = {
            "type": ASSIGNMENT_COLLECTION,
            "provenance": provenance,
            "diagnostics": a1["diagnostics"],
            "daily_walking_departures": total,
            "assigned_daily_trips": assigned_total,
            "unassigned_daily_trips": unassigned_total,
            "path_count": a1["path_count"],
            "segment_count": a1["segment_count"],
        }
        version = run.publish(stage, descriptor, settings=provenance)
        return {
            **descriptor,
            "artifact_path": str(stage.parent / version),
            "artifact_version": version,
        }


def _weight_paths(
    table,
    origin_totals,
    parameters,
    stage,
    schema,
    *,
    decay_parameters,
    facility_scores=None,
    path_schema=PATHS,
):
    assigned = {}
    inverse_power = decay_parameters.get("distance_decay_function") == "inverse_power"
    exponent = decay_parameters["distance_decay_exponent"]
    rows = (row for batch in table.iter_batches() for row in batch.to_pylist())
    with (
        ParquetRows(stage / PATH_FILE, schema(path_schema)) as paths,
        ParquetRows(stage / WEIGHTS_FILE, schema(WEIGHTS)) as probabilities,
    ):
        for origin, group in groupby(rows, key=lambda row: row["origin_id"]):
            candidates = list(group)
            if origin in assigned or origin not in origin_totals:
                raise ValueError("Spatial A1 paths must be grouped by a valid origin with demand.")
            destinations = {row["destination_id"] for row in candidates}
            if (
                len(destinations) != len(candidates)
                or len(candidates) > parameters["max_destinations"]
            ):
                raise ValueError("Spatial A1 contains duplicate or excess destination candidates.")
            scores = []
            for row in candidates:
                length, attractiveness = row["path_length_m"], row["destination_attractiveness"]
                if facility_scores is not None:
                    attractiveness = facility_scores[row["destination_id"]]
                if (
                    row["destination_id"] == origin
                    or not isfinite(length)
                    or not 0 <= length <= parameters["walk_limit_m"]
                    or attractiveness <= 0
                ):
                    raise ValueError("Spatial A1 contains an invalid candidate path.")
                if inverse_power and length == 0:
                    raise ValueError(
                        f"Inverse power requires a positive length for {row['path_id']}."
                    )
                scores.append((length, row["destination_id"], attractiveness))
            if inverse_power:
                weights = [score / length**exponent for length, _, score in scores]
                weight_sum = fsum(weights)
            else:
                weights, weight_sum = destination_weights(
                    scores, decay_parameters["distance_decay_m"], exponent=exponent
                )
            departures = fsum(origin_totals[origin])
            allocated = []
            for row, weight in zip(candidates, weights, strict=True):
                trips = departures * weight / weight_sum
                paths.append({**row, "daily_trips": trips})
                probabilities.append(
                    {"path_id": row["path_id"], "selection_weight": weight / weight_sum}
                )
                allocated.append(trips)
            assigned[origin] = fsum(allocated)
    return assigned


def _candidate_bindings():
    return callable_bindings(
        _prepare_candidates,
        load_demand,
        load_walking_network,
        study_osm_features,
        attach_walking_endpoints,
        destination_selector,
        assign_walking_paths,
        publish_candidates,
    )


def _require_candidate_bindings():
    if _candidate_bindings() != _BUILTIN_CANDIDATE_BINDINGS:
        raise ValueError("Substituted directed A1 producer callable.")


_BUILTIN_CANDIDATE_BINDINGS = _candidate_bindings()
