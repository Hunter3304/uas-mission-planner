"""Export an independent E result using the legacy A1 table layout."""

import argparse
from pathlib import Path
from shutil import copyfile

import pyarrow as pa

from uas_planner.acquisition.pedestrian_artifacts import CELLS
from uas_planner.acquisition.pedestrian_demand import load_demand
from uas_planner.acquisition.pedestrian_exposure import PATH_SCORE_STORAGE, load_exposure
from uas_planner.storage.artifacts import (
    publish_bundle,
    staging_directory,
    with_model_provenance,
    write_rows,
)


def export_a1_tables(exposure_bundle, demand_bundle, output):
    exposure = load_exposure(exposure_bundle)
    provenance = exposure.manifest["provenance"]
    demand = load_demand(demand_bundle, study_sha256=provenance["study_sha256"])
    upstream = provenance["upstream"]["D"]["provenance"]["upstream"]["H"]
    if demand.artifact_version != upstream["artifact_version"]:
        raise ValueError("Use the H bundle recorded by the selected E result.")

    def cells():
        for cell in exposure.parquet("exposure_cells.parquet").read().to_pylist():
            alloc = demand.shares[cell["cell_id"]]
            reason = cell.pop("baseline_coverage_reason")
            yield {
                **cell,
                "municipality_id": max(alloc, key=lambda a: a["area_m2"])["municipality_id"],
                "municipality_allocations": [
                    {**a, "population": 0.0 if a["population"] is None else a["population"]}
                    for a in alloc
                ],
                "coverage_status": "unresolved" if reason is not None else "known",
                "coverage_reason": reason,
            }

    with staging_directory(output, "pedestrian-a1-export") as stage:
        write_rows(
            stage / "exposure_cells.parquet", with_model_provenance(CELLS, provenance), cells()
        )
        for source, target in (
            ("exposure.parquet", "exposure_M0.parquet"),
            ("walking_segments.parquet", "walking_segments.parquet"),
            ("walking_origin_allocations.parquet", "walking_origin_allocations.parquet"),
            ("walking_demand_ledger.parquet", "walking_demand_ledger.parquet"),
        ):
            copyfile(exposure.directory / source, stage / target)
        paths = exposure.parquet("walking_paths.parquet")
        for name, schema in (
            ("walking_paths.parquet", exposure.unprofiled_path_schema),
            (
                "walking_path_profiles.parquet",
                pa.schema([("path_id", pa.string()), ("profile_id", pa.string())]),
            ),
        ):
            rows = (
                row
                for batch in paths.iter_batches(columns=schema.names)
                for row in batch.to_pylist()
            )
            write_rows(stage / name, with_model_provenance(schema, provenance), rows)
        version = publish_bundle(
            stage,
            {
                "type": "pedestrian-a1-export",
                "provenance": provenance,
                "source_exposure_version": exposure.manifest["version"],
                PATH_SCORE_STORAGE: exposure.path_score_storage,
            },
        )
        return stage.parent / version


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exposure-bundle", type=Path, required=True)
    parser.add_argument("--demand-bundle", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(export_a1_tables(args.exposure_bundle, args.demand_bundle, args.output))
