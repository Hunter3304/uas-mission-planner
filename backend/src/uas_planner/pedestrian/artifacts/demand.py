"""Read and publish versioned H demand bundles."""

from dataclasses import dataclass
from math import fsum, isclose
from pathlib import Path
from shutil import copyfile

import pyarrow as pa
import pyarrow.parquet as pq
from shapely import from_wkb

from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.storage.artifacts import (
    publish_bundle,
    staging_directory,
    with_model_provenance,
    write_rows,
)
from uas_planner.storage.provenance import bundle_evidence, read_manifest
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)

COLLECTION = "pedestrian-demand"
CRS = "EPSG:25832"
DEMAND = pa.schema(
    [
        ("cell_id", pa.string()),
        ("municipality_id", pa.string()),
        ("area_m2", pa.float64()),
        ("population", pa.float64()),
        ("baseline_daily_trips", pa.float64()),
        ("daily_trips", pa.float64()),
        ("coverage_status", pa.string()),
    ]
)
GRID = pa.schema(
    [
        ("cell_id", pa.string()),
        ("geometry", pa.binary()),
        ("area_m2", pa.float64()),
        ("population", pa.float64()),
    ]
)


@dataclass(frozen=True)
class HarmonizedDemand:
    cells: tuple
    shares: dict
    departures: list[float]
    coverage: dict
    provenance: dict
    artifact_version: str | None = None
    saved_manifest: tuple | None = None


def demand_grid_key(cells):
    return signature([(cell_id, polygon.wkb_hex) for polygon, cell_id, _ in cells])


def save_demand(result, logbook_directory, *, run=None, gaps=()):
    """Write demand and its exact grid as an immutable, versioned bundle."""
    grid_provenance = dict(result.provenance)
    grid_provenance.pop("grid_sha256", None)
    grid_provenance["grid_key"] = demand_grid_key(result.cells)
    with staging_directory(logbook_directory, COLLECTION) as stage:
        write_rows(
            stage / "grid.parquet",
            with_model_provenance(GRID, grid_provenance),
            (
                {
                    "cell_id": cell_id,
                    "geometry": polygon.wkb,
                    "area_m2": polygon.area,
                    "population": population,
                }
                for polygon, cell_id, population in result.cells
            ),
        )
        provenance = {**grid_provenance, "grid_sha256": checksum(stage / "grid.parquet")}
        write_rows(
            stage / "demand.parquet",
            with_model_provenance(DEMAND, provenance),
            (
                {**share, "cell_id": cell_id}
                for cell_id, shares in result.shares.items()
                for share in shares
            ),
        )
        descriptor = {
            "type": COLLECTION,
            "provenance": provenance,
            "coverage": result.coverage,
            "daily_walking_departures": fsum(result.departures),
        }
        if run is not None:
            version = run.publish(stage, descriptor, settings=provenance, gaps=gaps)
        else:
            if result.saved_manifest is not None:
                directory, original, manifest_sha256 = result.saved_manifest
                if (
                    "lineage" in original
                    and all(original.get(key) == value for key, value in descriptor.items())
                    and all(
                        checksum(stage / name) == receipt["sha256"]
                        for name, receipt in original["files"].items()
                    )
                ):
                    bundle_evidence("H", directory, original, manifest_sha256).verify()
                    descriptor["lineage"] = original["lineage"]
                    for name in descriptor["lineage"]["files"]:
                        copyfile(safe_file(directory, name), stage / name)
            version = publish_bundle(stage, descriptor)
        return stage.parent / version


def load_demand(directory, *, study_sha256=None, run=None):
    """Restore a saved H result without its original raster, workbook or network."""
    directory = Path(directory).resolve()
    manifest, manifest_sha = read_manifest(directory)
    version = manifest.get("version")
    if manifest.get("type") != COLLECTION or manifest.get("schema_version") != 1:
        raise ValueError("Unsupported pedestrian demand artifact schema.")
    if version != signature({key: value for key, value in manifest.items() if key != "version"}):
        raise ValueError("Pedestrian demand manifest checksum mismatch.")
    provenance = manifest["provenance"]
    if provenance["crs"] != CRS or provenance["demand_unit"] != "trips/day":
        raise ValueError("Unsupported pedestrian demand CRS or units.")
    if study_sha256 is not None and provenance["study_sha256"] != study_sha256:
        raise ValueError("Pedestrian demand artifact belongs to a different study.")
    grid_provenance = dict(provenance)
    grid_sha256 = grid_provenance.pop("grid_sha256")
    if grid_sha256 != manifest["files"]["grid.parquet"]["sha256"]:
        raise ValueError("Pedestrian demand grid identity mismatch.")
    tables = []
    for filename, schema, expected in (
        ("grid.parquet", GRID, grid_provenance),
        ("demand.parquet", DEMAND, provenance),
    ):
        path = safe_file(directory, filename)
        if checksum(path) != manifest["files"][filename]["sha256"]:
            raise ValueError(f"Pedestrian demand checksum mismatch: {filename}.")
        table = pq.read_table(path)
        if not table.schema.equals(with_model_provenance(schema, expected), check_metadata=True):
            raise ValueError(f"Pedestrian demand schema or provenance mismatch: {filename}.")
        tables.append(table)
    grid, demand = tables
    cells = tuple(
        (from_wkb(row["geometry"]), row["cell_id"], row["population"]) for row in grid.to_pylist()
    )
    if demand_grid_key(cells) != provenance["grid_key"]:
        raise ValueError("Saved pedestrian demand grid geometry does not match its identity.")
    shares = {cell_id: [] for _, cell_id, _ in cells}
    for row in demand.to_pylist():
        shares[row.pop("cell_id")].append(row)
    departures = [
        fsum(row["daily_trips"] for row in rows if row["daily_trips"] is not None)
        for rows in shares.values()
    ]
    if not isclose(fsum(departures), manifest["daily_walking_departures"]):
        raise ValueError("Saved pedestrian demand does not reconcile with its manifest.")
    if run is not None or "lineage" in manifest:
        evidence = bundle_evidence(
            "H", directory, manifest, manifest_sha, exact=bool(run and run.contract)
        )
        if run is not None:
            run.add(evidence)
    return HarmonizedDemand(
        cells,
        shares,
        departures,
        manifest["coverage"],
        provenance,
        version,
        (directory, manifest, manifest_sha),
    )
