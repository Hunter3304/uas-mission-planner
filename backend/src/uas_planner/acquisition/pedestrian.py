"""Prepare and serve local, precomputed Hannover pedestrian layers."""

import json
from collections import OrderedDict
from hashlib import sha256
from math import fsum, isfinite
from os import environ
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock

from pyproj import Transformer
from shapely.geometry import mapping
from shapely.ops import transform

from uas_planner.core.geodata import checksum, read_json, safe_file, signature
from uas_planner.core.pedestrian_exposure import (
    CANDIDATE_SELECTION_STRATEGY,
    DESTINATION_ATTRACTIVENESS_RULE,
    DESTINATION_LIMIT,
    DISTANCE_DECAY_EXPONENT,
    DISTANCE_DECAY_M,
    MODEL_VERSION,
    SNAP_LIMIT_M,
    WALK_LIMIT_M,
    validate_destination_limit,
)
from uas_planner.core.population_costs import prepare_population_surface
from uas_planner.pedestrian.demand.adjustment import DemandAdjustment
from uas_planner.pedestrian.demand.estimation import harmonize_demand
from uas_planner.pedestrian.exposure.legacy_spatial import ALTERNATE_DECAY_M, allocate
from uas_planner.pedestrian.exposure.mit import (
    WINDOWS,
    expected_minutes,
    source_metadata,
    window_metadata,
)
from uas_planner.pedestrian.exposure.profiles import (
    WindowProfile,
    distance_decay_sensitivity,
    exposure_windows,
    mit_timing_sensitivity,
)
from uas_planner.pedestrian.network.inputs import study_osm

MAX_BYTES = 50_000_000
_PRODUCT_CACHE_SIZE = 2
_product_cache = OrderedDict()
_product_cache_lock = Lock()


def write_product(path, value):
    """Publish a complete snapshot with one atomic replacement."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, encoding="utf-8", mode="w", delete=False) as stream:
        temp = Path(stream.name)
        try:
            json.dump(value, stream, separators=(",", ":"), allow_nan=False)
            stream.write("\n")
        except BaseException:
            stream.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def product_path(directory):
    directory = Path(directory).resolve()
    root = directory.parent
    path = (root / ".pedestrian-exposure" / (directory.name + ".json")).resolve()
    if not path.is_relative_to(root) or path.is_relative_to(directory):
        raise ValueError("Pedestrian product path must be inside the local data root.")
    return path


def prepare_product(
    directory,
    workbook,
    boundaries,
    *,
    boundary_release,
    legacy_walking_network=False,
    max_destinations=DESTINATION_LIMIT,
    artifacts_only=False,
    progress=print,
    demand_adjustment: DemandAdjustment | None = None,
):
    """Explicit historical undirected preparation with optional demand adjustment."""
    if legacy_walking_network is not True:
        raise ValueError("Historical preparation requires legacy_walking_network=True.")
    from uas_planner.storage.artifacts import staging_directory
    from uas_planner.storage.logbook import data_root
    from uas_planner.storage.provenance import artifact_run

    validate_destination_limit(max_destinations)
    directory = Path(directory).resolve()
    root = data_root(environ.get("UAS_DATA_DIR") or directory.parent)
    try:
        with (
            artifact_run(root / ".logbuch", "study-pedestrian-prepare") as run,
            staging_directory(root / ".logbuch", "pedestrian") as stage,
        ):
            return _prepare_product(
                directory,
                workbook,
                boundaries,
                boundary_release,
                progress,
                stage,
                run=run,
                max_destinations=max_destinations,
                artifacts_only=artifacts_only,
                demand_adjustment=demand_adjustment,
            )
    except OverflowError as exc:
        raise ValueError("Walking demand is too large to prepare a finite exposure model.") from exc


def _prepare_product(
    directory,
    workbook,
    boundaries,
    boundary_release,
    progress,
    stage,
    *,
    run,
    max_destinations,
    artifacts_only,
    demand_adjustment,
):
    from uas_planner.acquisition.pedestrian_artifacts import (
        checked_segments,
        finish_bundle,
        writers,
    )
    from uas_planner.storage.artifacts import index_bundle
    from uas_planner.storage.provenance import file_evidence

    study = safe_file(directory, "study.json")
    study_input = file_evidence("study", study)
    study_hash = study_input.record["sha256"]
    run.add(study_input)
    manifest = read_json(study)
    if manifest.get("config", {}).get("region_id") != "hannover-lehrte-5km":
        raise ValueError("Pedestrian exposure is prepared for the saved Hannover–Lehrte study.")
    progress("Aggregating the saved GHSL raster on the 150 m grid.")
    population = prepare_population_surface(directory, cell_m=150)
    raster = safe_file(directory, population.metadata["source"]["path"])
    progress("Joining the public MiD municipal estimates and BKG boundaries.")
    demand = harmonize_demand(
        population,
        workbook,
        raster=raster,
        boundaries=boundaries,
        boundary_release=boundary_release,
        demand_adjustment=demand_adjustment,
        study_sha256=study_hash,
    )
    run.add(
        file_evidence("population_raster", raster, expected=population.metadata["source"]["sha256"])
    )
    gaps = []
    for role, name, path in (
        ("sae", "sae", workbook),
        ("municipal_boundaries", "boundaries", boundaries),
    ):
        if digest := demand.coverage[name].get("sha256"):
            run.add(file_evidence(role, path, expected=digest))
        else:
            gaps.append(f"Input bytes were not identified by the loader: {role}")
    cells, shares, departures, municipality = (
        demand.cells,
        demand.shares,
        demand.departures,
        demand.coverage,
    )
    adjustment = demand.provenance["model_history"][0]["parameters"].get("demand_adjustment")
    base_minutes = expected_minutes()
    if not isfinite(fsum(departures) * fsum(base_minutes.values())):
        raise ValueError("Walking demand is too large to prepare a finite exposure model.")
    progress(
        f"Joined {len(municipality['municipalities'])} municipalities across the saved footprint."
    )
    progress("Reading saved OSM roads and destinations.")
    graph, destinations, osm = study_osm(directory, manifest)
    osm_hashes = osm.get("sha256", {})
    run.add(
        *(
            file_evidence("osm", safe_file(directory, name), expected=digest, name=name)
            for name, digest in osm_hashes.items()
        )
    )
    if not osm_hashes:
        gaps.append("OSM source bytes were not identified by the loader.")
    if demand_adjustment is not None and not type(demand_adjustment).__module__.startswith(
        "uas_planner."
    ):
        gaps.append("External walking demand adjustment implementation.")
    if not graph or not destinations:
        raise ValueError(
            "The saved OSM sources yielded no usable pedestrian network or destinations."
        )
    progress(
        f"Allocating walking budgets on {graph.number_of_edges():,} mapped edges "
        f"with up to {max_destinations} destinations per origin."
    )
    assigned = []
    origin_ids = {}
    path_output, segment_output = writers(stage)
    with path_output, segment_output:

        def capture(path, pieces):
            path_output.append(path)
            assigned.append(path["daily_trips"])
            for segment in checked_segments(path, pieces):
                segment_output.append(segment)

        allocations, unavailable, diagnostics = allocate(
            cells,
            departures,
            graph,
            destinations,
            max_destinations=max_destinations,
            capture=capture,
            capture_origin=origin_ids.__setitem__,
        )
    outdoor, spatial_ledger = allocations[DISTANCE_DECAY_M]
    profile_source = source_metadata()
    reverse = Transformer.from_crs(25832, 4326, always_xy=True).transform
    geometry = []
    for i, (polygon, cell_id, _) in enumerate(cells):
        geometry.append(
            {
                "id": cell_id,
                "geometry": mapping(transform(reverse, polygon)),
                "area_m2": polygon.area,
                "coverage_reason": unavailable.get(i),
            }
        )
    profile = WindowProfile(profile_source["start_percentages"], base_minutes)
    windows = exposure_windows(outdoor, spatial_ledger, profile)
    sensitivity = {
        **mit_timing_sensitivity(spatial_ledger, windows),
        "distance_decay": distance_decay_sensitivity(
            outdoor, allocations[ALTERNATE_DECAY_M], windows, base_minutes, ALTERNATE_DECAY_M
        ),
    }
    if checksum(study) != study_hash or checksum(raster) != population.metadata["source"]["sha256"]:
        raise ValueError("Saved study or population input changed during pedestrian preparation.")
    representation = {
        "version": MODEL_VERSION,
        "study_sha256": study_hash,
        "input_kind": "mid-public",
        "source": {
            "profiles": profile_source,
            "ghsl": population.metadata["source"],
            "osm": osm,
        },
        "coverage": {
            **municipality,
            "known_estimate_cells": len(cells) - len(unavailable),
            "unavailable_area_m2": fsum(cells[i][0].area for i in unavailable),
        },
        "allocation": {
            "walk_limit_m": WALK_LIMIT_M,
            "snap_limit_m": SNAP_LIMIT_M,
            "destination_limit": max_destinations,
            "max_destinations": max_destinations,
            "distance_decay_m": DISTANCE_DECAY_M,
            "distance_decay_exponent": DISTANCE_DECAY_EXPONENT,
            "candidate_selection_strategy": CANDIDATE_SELECTION_STRATEGY,
            "destination_attractiveness_rule": DESTINATION_ATTRACTIVENESS_RULE,
            "spatial_rule": "Fixed paths and travel minutes in proportion to segment length",
            "mean_trip_minutes": fsum(base_minutes.values()),
            "daily_walking_departures": spatial_ledger["budget"],
            **({"demand_adjustment": adjustment} if adjustment is not None else {}),
            **diagnostics,
        },
        "sensitivity": sensitivity,
        "display_max_people": max(
            (
                value
                for window in windows.values()
                for value in window["mean_people"]
                if value is not None
            ),
            default=0,
        ),
        "cells": geometry,
        "windows": windows,
    }
    path = None if artifacts_only else product_path(directory)
    collection = stage.parent
    version = finish_bundle(
        stage,
        cells,
        shares,
        representation,
        base_minutes,
        fsum(assigned),
        origin_ids=origin_ids,
        run=run,
        gaps=gaps,
    )
    if path is not None:
        index_bundle(collection, signature(representation), version)
        write_product(path, representation)
    return {
        "path": str(path) if path is not None else None,
        "artifact_version": version,
        "artifact_path": str(collection / version),
        "input_kind": representation["input_kind"],
        "cell_count": len(cells),
        "shared_display_max_people": representation["display_max_people"],
        "coverage": representation["coverage"],
        "allocation": representation["allocation"],
        "sensitivity": sensitivity,
        "windows": {
            key: {name: value for name, value in window.items() if name != "mean_people"}
            for key, window in windows.items()
        },
    }


def _load_product(payload, identity):
    with _product_cache_lock:
        if identity not in _product_cache:
            _product_cache[identity] = json.loads(payload.decode("utf-8"))
            if len(_product_cache) > _PRODUCT_CACHE_SIZE:
                _product_cache.popitem(last=False)
        _product_cache.move_to_end(identity)
        return _product_cache[identity]


class PedestrianProductUnavailable(ValueError):
    """The requested study has no current public exposure product."""


def read_pedestrian_product(directory):
    """Share the same saved snapshot and identity between display and routing."""
    path = product_path(directory)
    if not path.is_file():
        raise PedestrianProductUnavailable("No prepared pedestrian layer for this study.")
    try:
        with path.open("rb") as stream:
            payload = stream.read(MAX_BYTES + 1)
    except FileNotFoundError as exc:
        raise PedestrianProductUnavailable("No prepared pedestrian layer for this study.") from exc
    if len(payload) > MAX_BYTES:
        raise ValueError("Pedestrian product exceeds the supported size.")
    identity = sha256(payload).hexdigest()
    snapshot = _load_product(payload, identity)
    if snapshot["version"] != MODEL_VERSION:
        raise PedestrianProductUnavailable("Prepare this study with the current pedestrian model.")
    if snapshot["study_sha256"] != checksum(safe_file(directory, "study.json")):
        raise PedestrianProductUnavailable("Study inputs changed. Prepare the layer again.")
    maximum = snapshot["display_max_people"]
    if snapshot["input_kind"] != "mid-public" or not isfinite(maximum) or maximum < 0:
        raise ValueError("Invalid pedestrian product metadata.")
    return snapshot, identity


def display_product(directory, scenario):
    """Serve one precomputed window from the product pinned to this study."""
    if scenario not in WINDOWS:
        raise ValueError("Unsupported pedestrian time window.")
    base = {
        "window": window_metadata(scenario),
        "layer": {"type": "FeatureCollection", "features": []},
    }
    try:
        snapshot, identity = read_pedestrian_product(directory)
    except PedestrianProductUnavailable as exc:
        return {**base, "state": "unavailable", "reason": str(exc)}
    window = snapshot["windows"][scenario]
    features = []
    for cell, people in zip(snapshot["cells"], window["mean_people"], strict=True):
        area = cell["area_m2"]
        features.append(
            {
                "type": "Feature",
                "id": cell["id"],
                "geometry": cell["geometry"],
                "properties": {
                    "layer_kind": "pedestrian_exposure",
                    "state": "unavailable" if people is None else "known",
                    "coverage_reason": cell["coverage_reason"],
                    "mean_people": people,
                    "area_m2": area,
                    "people_per_km2": None if people is None else people * 1_000_000 / area,
                },
            }
        )
    return {
        **base,
        "state": "ready",
        "input_kind": snapshot["input_kind"],
        "display_max_people": snapshot["display_max_people"],
        "model_version": MODEL_VERSION,
        "identity": f"{identity}:{scenario}",
        "layer": {"type": "FeatureCollection", "features": features},
    }
