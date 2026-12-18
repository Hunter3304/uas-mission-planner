from dataclasses import replace

import networkx as nx
import pyarrow.parquet as pq
from shapely.geometry import Point, box

from uas_planner.acquisition.pedestrian_a1_export import export_a1_tables
from uas_planner.acquisition.pedestrian_artifacts import CELLS, finish_bundle, writers
from uas_planner.acquisition.pedestrian_assignment import assign_destinations
from uas_planner.acquisition.pedestrian_candidate_paths import SPATIAL_CELLS, spatial_cells
from uas_planner.acquisition.pedestrian_demand import (
    CRS,
    HarmonizedDemand,
    load_demand,
    save_demand,
)
from uas_planner.acquisition.pedestrian_exposure import estimate_exposure, save_exposure
from uas_planner.core.pedestrian_exposure import MODEL_VERSION
from uas_planner.storage.artifacts import staging_directory, write_rows
from uas_planner.storage.provenance import artifact_run


def test_population_exports_preserve_missing_municipal_share(tmp_path):
    logbook = tmp_path / "logbook"
    cells = ((box(-1, -1, 1, 1), "cross-municipal", None), (box(24, -1, 26, 1), "zero", 0))
    a, b = "01234567", "01234568"

    def share(municipality, area, population, trips):
        return {
            "municipality_id": municipality,
            "area_m2": area,
            "population": population,
            "baseline_daily_trips": trips,
            "daily_trips": trips,
            "coverage_status": "missing" if population is None else "known",
        }

    h_path = save_demand(
        HarmonizedDemand(
            cells,
            {
                "cross-municipal": [share(a, 2, 100, 60), share(b, 2, None, None)],
                "zero": [share(a, 4, 0, 0)],
            },
            [60, 0],
            {"sae": {}, "boundaries": {}},
            {
                "model_history": [{"stage": "H", "model": "H0"}],
                "study_sha256": "fixture",
                "crs": CRS,
                "demand_unit": "trips/day",
            },
        ),
        logbook,
    )
    demand = load_demand(h_path)
    assert [row["population"] for row in demand.shares["cross-municipal"]] == [100, None]
    assert demand.departures == [60, 0]
    graph = nx.Graph()
    graph.add_edge((0, 0, "0"), (25, 0, "0"), length=25, shelter="outdoor")
    assignment = assign_destinations(demand, [(Point(25, 0), ("work",))], graph)
    assert assignment.paths == []
    assert [(row["reason"], row["daily_trips"]) for row in assignment.unassigned] == [
        ("incomplete_ghsl", 60)
    ]

    candidates_cells = tmp_path / "candidate_cells.parquet"
    write_rows(candidates_cells, SPATIAL_CELLS, spatial_cells(demand, assignment.coverage))

    exposure = estimate_exposure(assignment)
    model = {
        "version": MODEL_VERSION,
        "study_sha256": "fixture",
        "source": {"profiles": {}},
        "coverage": demand.coverage,
        "allocation": {
            "daily_walking_departures": exposure.daily_demand,
            "unresolved_origin_daily_departures": {"incomplete_ghsl": exposure.unassigned},
        },
        "cells": [
            {
                "id": row["cell_id"],
                "area_m2": row["area_m2"],
                "coverage_reason": row["baseline_coverage_reason"],
            }
            for row in exposure.cells
        ],
        "windows": exposure.windows,
    }
    with (
        artifact_run(logbook, "population-export-fixture") as run,
        staging_directory(logbook, "pedestrian") as stage,
    ):
        paths, segments = writers(stage)
        with paths, segments:
            pass
        version = finish_bundle(
            stage,
            demand.cells,
            demand.shares,
            model,
            exposure.walking_minutes,
            exposure.assigned,
            origin_ids={row["cell_id"]: row["origin_id"] for row in assignment.origins},
            run=run,
            gaps=(),
        )
    published = stage.parent / version

    # This fixture has no assigned paths. Include the empty profiled tables for the A1 exporter.
    e_path = save_exposure(replace(exposure, assignment=assignment, profiled_paths=[]), logbook)
    exported = export_a1_tables(e_path, h_path, tmp_path / "export")
    expected_shares = {
        key: [
            {field: row[field] for field in ("municipality_id", "area_m2", "population")}
            for row in shares
        ]
        for key, shares in demand.shares.items()
    }
    for path in (candidates_cells, *(p / "exposure_cells.parquet" for p in (published, exported))):
        table = pq.read_table(path)
        assert table.schema.field("municipality_allocations") == CELLS.field(
            "municipality_allocations"
        )
        mixed, zero = table.to_pylist()
        assert mixed["municipality_allocations"] == expected_shares["cross-municipal"], path
        assert mixed["population"] is None
        assert (mixed["coverage_status"], mixed["coverage_reason"]) == (
            "unresolved",
            "ghsl_coverage",
        )
        assert zero["municipality_allocations"] == expected_shares["zero"]

    for directory in (published, exported):
        origins = pq.read_table(directory / "walking_origin_allocations.parquet").to_pylist()
        assert origins[:2] == [
            {
                "cell_id": "cross-municipal",
                "municipality_id": municipality,
                "origin_id": None,
                "allocated_population": population,
                "daily_trips": trips,
                "allocation_status": "unresolved",
            }
            for municipality, population, trips in ((a, 100, 60), (b, None, None))
        ]
        densities = pq.read_table(directory / "exposure_M0.parquet").to_pylist()
        assert {
            row["density_people_km2"] for row in densities if row["cell_id"] == "cross-municipal"
        } == {None}
        assert {row["density_people_km2"] for row in densities if row["cell_id"] == "zero"} == {0}
