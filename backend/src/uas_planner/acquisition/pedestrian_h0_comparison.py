"""Verify the demand basis of saved pedestrian results before comparing flows."""

from collections import defaultdict
from math import fsum, isclose, isfinite

import pyarrow.parquet as pq

from uas_planner.acquisition.pedestrian_assignment import ORIGIN_FILE, load_assignment
from uas_planner.acquisition.pedestrian_exposure import load_exposure
from uas_planner.core.geodata import checksum, safe_file
from uas_planner.storage.provenance import read_manifest

_ABS_TOL = 1e-9


def _origin_demand(table, *, benchmark=False):
    trips_column = "origin_daily_trips" if benchmark else "daily_trips"
    groups = defaultdict(list)
    for batch in table.iter_batches(columns=["origin_id", trips_column]):
        for origin, trips in zip(
            batch.column(0).to_pylist(), batch.column(1).to_pylist(), strict=True
        ):
            if trips is None and not benchmark:
                continue
            if trips is None or not isfinite(trips) or trips < 0:
                raise ValueError("Invalid daily trips in origin demand comparison.")
            if origin is not None and (benchmark or trips > 0):
                groups[origin].append(trips)
    if benchmark:
        if any(min(values) != max(values) for values in groups.values()):
            raise ValueError("D.3 has inconsistent daily demand within an origin.")
        return {origin: values[0] for origin, values in groups.items() if values[0] > 0}
    return {origin: fsum(values) for origin, values in groups.items()}


def _comparison_input(directory, assignment_directory):
    manifest, _ = read_manifest(directory)
    kind = manifest["type"]
    if kind == "pedestrian-od-allocation":
        name = "od_allocation.parquet"
        path = safe_file(directory, name)
        if checksum(path) != manifest["files"][name]["sha256"]:
            raise ValueError("D.3 OD allocation checksum mismatch.")
        h0 = manifest["h0"]
        return {
            "artifact_version": manifest["version"],
            "reported_h0": h0,
            "candidate_version": manifest.get("candidate_archive", {}).get("version"),
            "origin_scope": "origins represented in the D.3 OD table",
        }, _origin_demand(pq.ParquetFile(path), benchmark=True)

    table = None
    if kind == "pedestrian-exposure":
        bundle = load_exposure(directory)
        d = manifest["provenance"]["upstream"]["D"]
        provenance = d["provenance"]
        if ORIGIN_FILE in manifest["files"]:
            table = bundle.parquet(ORIGIN_FILE)
        elif assignment_directory is not None:
            assignment = load_assignment(assignment_directory)
            if assignment.manifest["version"] != d["artifact_version"]:
                raise ValueError("The supplied D bundle is not the E bundle's recorded assignment.")
            table = assignment.parquet(ORIGIN_FILE)
    elif kind == "pedestrian-assignment":
        assignment = load_assignment(directory)
        provenance = assignment.manifest["provenance"]
        table = assignment.parquet(ORIGIN_FILE)
    else:
        raise ValueError(f"Unsupported H0 comparison artifact: {kind}.")

    h = provenance.get("upstream", {}).get("H", {})
    source = h.get("provenance", {})
    rates = source.get("source", {})
    rate_input = rates.get("walking_rates") or rates.get("sae") or {}
    return {
        "artifact_version": manifest["version"],
        "h_version": h.get("artifact_version"),
        "candidate_version": provenance.get("upstream", {}).get("D.1", {}).get("artifact_version"),
        "study_sha256": provenance.get("study_sha256"),
        "grid_key": provenance.get("grid_key"),
        "h0_source_package": source.get("h0_source_package"),
        "rate_input_sha256": rate_input.get("sha256"),
    }, _origin_demand(table) if table is not None else None


def compare_h0(left, right, *, left_assignment=None, right_assignment=None):
    """Compare the effective demand and identify the provenance of each input."""
    left_receipt, lhs = _comparison_input(left, left_assignment)
    right_receipt, rhs = _comparison_input(right, right_assignment)
    report = {
        "left": left_receipt,
        "right": right_receipt,
        "absolute_tolerance_trips_day": _ABS_TOL,
    }
    if lhs is None or rhs is None:
        return {
            **report,
            "status": "insufficient_evidence",
            "reason": "Supply the recorded D bundle for an E input without copied origin allocations.",
        }

    benchmark = left_receipt.get("reported_h0") or right_receipt.get("reported_h0")
    if benchmark and (
        not left_receipt.get("candidate_version")
        or left_receipt["candidate_version"] != right_receipt.get("candidate_version")
    ):
        return {
            **report,
            "status": "insufficient_evidence",
            "reason": "The D.3 origin IDs require a match to its recorded candidate artifact.",
        }

    left_only = sorted(lhs.keys() - rhs.keys())
    right_only = sorted(rhs.keys() - lhs.keys())
    shared = lhs.keys() & rhs.keys()
    errors = {key: abs(lhs[key] - rhs[key]) for key in shared}
    mismatches = sorted(
        key for key in shared if not isclose(lhs[key], rhs[key], rel_tol=0, abs_tol=_ABS_TOL)
    )
    same_study = all(
        left_receipt.get(key) and left_receipt[key] == right_receipt.get(key)
        for key in ("study_sha256", "grid_key")
    )
    same_h = left_receipt.get("h_version") and left_receipt["h_version"] == right_receipt.get(
        "h_version"
    )
    same_rates = left_receipt.get("rate_input_sha256") and left_receipt[
        "rate_input_sha256"
    ] == right_receipt.get("rate_input_sha256")
    package = left_receipt.get("h0_source_package") or right_receipt.get("h0_source_package") or {}
    benchmark_only = left_only if left_receipt.get("reported_h0") else right_only
    same_benchmark_basis = (
        benchmark
        and benchmark.get("manifest_sha256")
        and benchmark["manifest_sha256"] == package.get("manifest_sha256")
        and package.get("csv_checksum_declared")
        and not benchmark_only
    )
    if mismatches or ((left_only or right_only) and not benchmark):
        status = "different_scenarios"
    elif not shared:
        status = "insufficient_evidence"
        report["reason"] = "No shared origins with positive demand were available for comparison."
    elif (same_study and (same_h or same_rates)) or same_benchmark_basis:
        status = "common_h0"
    else:
        status = "insufficient_evidence"
    return {
        **report,
        "status": status,
        "comparison_scope": "D.3 OD origins" if benchmark else "positive attached walking demand",
        "shared_origins": len(shared),
        "left_only_origins": left_only,
        "right_only_origins": right_only,
        "mismatched_origins": mismatches,
        "max_origin_difference_trips_day": max(errors.values(), default=None),
        "left_origin_trips_day": fsum(lhs.values()),
        "right_origin_trips_day": fsum(rhs.values()),
    }
