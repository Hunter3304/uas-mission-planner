"""Generate spatial A1 walking candidates from H and a walking network."""

from contextlib import ExitStack
from os import environ
from pathlib import Path

from uas_planner.acquisition.pedestrian_artifacts import (
    checked_segments,
    walking_arc_row,
    walking_origin_rows,
)
from uas_planner.core.geodata import read_json, safe_file
from uas_planner.pedestrian.artifacts.assignment import ORIGIN_FILE, PATH_FILE, SEGMENT_FILE
from uas_planner.pedestrian.artifacts.candidates import (
    ARC_FILE,
    CELL_FILE,
    COLLECTION,
    FLOAT_SCORE_SPATIAL_PATHS,
    SCHEMAS,
    SPATIAL_CELLS,
    SPATIAL_PATHS,
    candidate_schemas,
    copy_parquet,
    load_candidates,
    publish_candidates,
)
from uas_planner.pedestrian.artifacts.demand import CRS, load_demand
from uas_planner.pedestrian.artifacts.network import load_walking_network
from uas_planner.pedestrian.destinations.paths import (
    DESTINATION_ATTRACTIVENESS_RULE,
    DESTINATION_LIMIT,
    WALK_LIMIT_M,
    assign_walking_paths,
)
from uas_planner.pedestrian.destinations.selection import (
    DEFAULT_SEED,
    candidate_parameters,
    destination_selector,
)
from uas_planner.pedestrian.destinations.weighting import rescore_candidates, weight_candidates
from uas_planner.pedestrian.network.attachments import SNAP_LIMIT_M, attach_walking_endpoints
from uas_planner.pedestrian.network.inputs import study_osm, study_osm_features
from uas_planner.storage.artifacts import (
    ParquetRows,
    staging_directory,
    with_model_provenance,
    write_rows,
)
from uas_planner.storage.logbook import data_root
from uas_planner.storage.provenance import artifact_run, file_evidence, verified_manifest_bytes
from uas_planner.storage.walking_execution import callable_bindings, remember_source
from uas_planner.storage.walking_lineage import (
    A1_CONTRACT,
    DESTINATION_LAYOUT,
    WALKING_NETWORK_LAYOUT,
    replay_command,
    validate_h,
)

__all__ = [
    "ARC_FILE",
    "CELL_FILE",
    "COLLECTION",
    "FLOAT_SCORE_SPATIAL_PATHS",
    "ORIGIN_FILE",
    "PATH_FILE",
    "SCHEMAS",
    "SEGMENT_FILE",
    "SPATIAL_CELLS",
    "SPATIAL_PATHS",
    "candidate_schemas",
    "copy_parquet",
    "load_candidates",
    "prepare_candidates",
    "publish_candidates",
    "rescore_candidates",
    "spatial_cells",
    "weight_candidates",
]

remember_source(__file__)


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
            "municipality_allocations": allocations,
            "coverage_status": "unresolved" if reason else "known",
            "coverage_reason": reason,
        }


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
    retain_publication=False,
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
        if run.contract:
            run.execution["walking_network_layout"] = WALKING_NETWORK_LAYOUT
            run.execution["destination_layout"] = DESTINATION_LAYOUT
        return _prepare_candidates(
            directory,
            demand_bundle,
            parameters,
            root,
            progress,
            run,
            walking_network,
            retain_publication=retain_publication,
        )


def _prepare_candidates(
    directory,
    demand_bundle,
    parameters,
    root,
    progress,
    run,
    walking_network,
    *,
    retain_publication=False,
):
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
    with staging_directory(
        root / ".logbuch", COLLECTION, retain_publication=retain_publication
    ) as stage:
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
