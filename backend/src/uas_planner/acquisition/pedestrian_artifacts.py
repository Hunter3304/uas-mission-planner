"""A1 Parquet schemas and the walking allocation export."""

from math import fsum, isclose, isfinite

import pyarrow as pa

from uas_planner.core.geodata import signature
from uas_planner.storage.artifacts import ParquetRows, write_rows

S, F, INTEGER = pa.string(), pa.float64(), pa.int64()
PATHS = pa.schema(
    [
        ("path_id", S),
        ("origin_id", S),
        ("destination_id", S),
        ("destination_type", pa.list_(S)),
        ("daily_trips", F),
        ("path_length_m", F),
        ("destination_attractiveness", INTEGER),
    ]
)
SEGMENTS = pa.schema(
    [
        ("path_id", S),
        ("segment_order", INTEGER),
        ("cell_id", S),
        ("segment_length_m", F),
        ("entry_distance_m", F),
        ("exit_distance_m", F),
        ("segment_status", S),
        ("shelter_status", S),
    ]
)
WALKING_ARCS = pa.schema(
    [
        ("path_id", S),
        ("arc_order", INTEGER),
        ("arc_id", S),
        ("source_state", pa.list_(S)),
        ("target_state", pa.list_(S)),
        ("length_m", F),
        ("entry_distance_m", F),
        ("exit_distance_m", F),
        ("shelter_status", S),
        ("transfer_reason", S),
        ("first_segment_order", INTEGER),
        ("segment_count", INTEGER),
    ]
)


def walking_arc_row(path_id, order, start, end, key, edge, offset, segment_order, count):
    transfer = edge.get("transfer")
    return {
        "path_id": path_id,
        "arc_order": order,
        "arc_id": f"movement/{signature([start, end])}" if transfer else key,
        "source_state": start,
        "target_state": end,
        "length_m": edge["length"],
        "entry_distance_m": offset,
        "exit_distance_m": offset + edge["length"],
        "shelter_status": edge.get("shelter"),
        "transfer_reason": transfer,
        "first_segment_order": segment_order if count else None,
        "segment_count": count,
    }


CELLS = pa.schema(
    [
        ("cell_id", S),
        ("geometry", pa.binary()),
        ("area_m2", F),
        ("population", F),
        ("municipality_id", S),
        (
            "municipality_allocations",
            pa.list_(
                pa.struct(
                    [
                        ("municipality_id", S),
                        ("area_m2", F),
                        ("population", F),
                    ]
                )
            ),
        ),
        ("coverage_status", S),
        ("coverage_reason", S),
    ]
)
EXPOSURE = pa.schema(
    [
        ("cell_id", S),
        ("window_id", S),
        ("time_start", S),
        ("time_end", S),
        ("ends_next_day", pa.bool_()),
        ("timezone", S),
        ("density_people_km2", F),
        ("coverage_status", S),
        ("coverage_reason", S),
    ]
)
LEDGER = pa.schema([("window_id", S), ("category", S), ("amount", F), ("unit", S)])
ORIGIN_ALLOCATIONS = pa.schema(
    [
        ("cell_id", S),
        ("municipality_id", S),
        ("origin_id", S),
        ("allocated_population", F),
        ("daily_trips", F),
        ("allocation_status", S),
    ]
)


def checked_segments(path, pieces):
    previous = 0.0
    for order, piece in enumerate(pieces):
        if not isclose(previous, piece["entry_distance_m"], abs_tol=1e-7):
            raise ValueError("Walking segment distances have a gap or overlap.")
        yield {**piece, "path_id": path["path_id"], "segment_order": order}
        previous = piece["exit_distance_m"]
    if not isclose(previous, path["path_length_m"], abs_tol=1e-7):
        raise ValueError("Walking segment lengths do not reconcile with the path.")


def writers(stage):
    return (
        ParquetRows(stage / "walking_paths.parquet", PATHS),
        ParquetRows(stage / "walking_segments.parquet", SEGMENTS),
    )


def walking_origin_rows(shares, origin_ids):
    for cell_id, allocations in shares.items():
        origin_id = origin_ids[cell_id]
        for allocation in allocations:
            trips = allocation["daily_trips"]
            yield {
                "cell_id": cell_id,
                "municipality_id": allocation["municipality_id"],
                "origin_id": origin_id,
                "allocated_population": allocation["population"] if trips is not None else None,
                "daily_trips": trips,
                "allocation_status": "assigned" if origin_id is not None else "unresolved",
            }


def exposure_rows(cells, windows):
    for key, window in windows.items():
        for cell, people in zip(cells, window["mean_people"], strict=True):
            density = None if people is None else people * 1e6 / cell["area_m2"]
            if density is not None and not isfinite(density):
                raise ValueError(f"Non-finite pedestrian density for cell {cell['id']}.")
            yield {
                "cell_id": cell["id"],
                "window_id": key,
                "time_start": f"{window['start_hour']:02}:00",
                "time_end": f"{window['end_hour']:02}:00",
                "ends_next_day": window["overnight"],
                "timezone": window["timezone"],
                "density_people_km2": density,
                "coverage_status": "unresolved" if people is None else "known",
                "coverage_reason": cell["coverage_reason"],
            }


def ledger_rows(windows, base_minutes, *, demand, assigned, unassigned):
    for category, amount in (
        ("daily_demand", demand),
        ("assigned", assigned),
        ("unassigned", unassigned),
    ):
        yield {"category": category, "amount": amount, "unit": "trips/day"}
    for key, window in windows.items():
        ledger = dict(window["ledger"])
        unassigned_minutes = None if base_minutes is None else unassigned * base_minutes[key]
        ledger["unresolved"] = max(0.0, ledger.pop("unallocated") - (unassigned_minutes or 0.0))
        ledger["unassigned"] = unassigned_minutes
        budget = ledger["budget"]
        if not isclose(
            budget, fsum(v for k, v in ledger.items() if k != "budget" and v is not None)
        ):
            raise ValueError("Window person-minutes do not reconcile.")
        for category, amount in ledger.items():
            yield {
                "window_id": key,
                "category": category,
                "amount": amount,
                "unit": "person-minutes",
            }


def finish_bundle(stage, cells, shares, model, base_minutes, assigned, *, origin_ids, run, gaps):
    def cell_rows():
        for polygon, cell_id, population in cells:
            reason = reasons[cell_id]
            allocation = shares[cell_id]
            yield {
                "cell_id": cell_id,
                "geometry": polygon.wkb,
                "area_m2": polygon.area,
                "population": population,
                "municipality_id": max(allocation, key=lambda a: a["area_m2"])["municipality_id"],
                "municipality_allocations": [
                    {
                        **item,
                        "population": 0.0 if item["population"] is None else item["population"],
                    }
                    for item in allocation
                ],
                "coverage_status": "unresolved" if reason else "known",
                "coverage_reason": reason,
            }

    reasons = {cell["id"]: cell["coverage_reason"] for cell in model["cells"]}
    demand = model["allocation"]["daily_walking_departures"]
    unassigned = fsum(model["allocation"]["unresolved_origin_daily_departures"].values())
    if not isclose(demand, assigned + unassigned, abs_tol=1e-7):
        raise ValueError("Daily walking demand does not reconcile with captured paths.")
    write_rows(stage / "exposure_cells.parquet", CELLS, cell_rows())
    write_rows(
        stage / "exposure_M0.parquet", EXPOSURE, exposure_rows(model["cells"], model["windows"])
    )
    write_rows(
        stage / "walking_demand_ledger.parquet",
        LEDGER,
        ledger_rows(
            model["windows"], base_minutes, demand=demand, assigned=assigned, unassigned=unassigned
        ),
    )
    write_rows(
        stage / "walking_origin_allocations.parquet",
        ORIGIN_ALLOCATIONS,
        walking_origin_rows(shares, origin_ids),
    )
    return run.publish(
        stage,
        {
            "type": "pedestrian",
            "model_version": model["version"],
            "crs": "EPSG:25832",
            "product_key": signature(model),
            "geometry_encoding": "WKB",
            "density_unit": "people/km2",
            "distance_unit": "m",
            "study_sha256": model["study_sha256"],
            "source": model["source"],
            "parameters": model["allocation"],
            "walking_paths": {
                "file": "walking_paths.parquet",
                "destination_attractiveness": (
                    "Raw count of eligible OSM purpose categories contributed by features "
                    "snapped to the destination node, before distance decay and normalization."
                ),
            },
            "walking_origin_allocations": {
                "file": "walking_origin_allocations.parquet",
                "row_key": ["cell_id", "municipality_id"],
                "cell_id": "Population source cell. Uses the 150 m A1 exposure cell ID.",
                "municipality_id": "Eight-digit SAE municipality code.",
                "origin_id": "Walking-network origin node ID shared with walking paths.",
                "allocated_population": "Quantified GHSL population share in people, null when unknown.",
                "daily_trips": (
                    "Daily walking demand after the configured adjustment and before destination allocation, in trips/day."
                    if "demand_adjustment" in model["allocation"]
                    else "Population share multiplied by the municipal MiD walking rate, in trips/day."
                ),
                "allocation_status": {
                    "assigned": "Attached to a walking origin node, including nodes with no reachable destination.",
                    "unresolved": "GHSL coverage or the origin connection prevents origin assignment.",
                },
            },
            "municipal_inputs": {key: model["coverage"][key] for key in ("sae", "boundaries")},
            "timezone": "Europe/Berlin",
        },
        settings={
            "model_version": model["version"],
            "allocation": model["allocation"],
            "profiles": model["source"]["profiles"],
        },
        gaps=gaps,
    )
