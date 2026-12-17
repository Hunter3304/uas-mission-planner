"""Compute, persist and reload the standalone H stage."""

from dataclasses import dataclass, replace
from math import fsum, isclose, isfinite
from os import environ
from pathlib import Path
from shutil import copyfile

import pyarrow as pa
import pyarrow.parquet as pq
from shapely import from_wkb

from uas_planner.acquisition.pedestrian_inputs import estimate_departures, validate_rate_source
from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.core.pedestrian_demand import (
    DemandAdjustment,
    ScaledDemand,
    adjustment_configuration,
)
from uas_planner.core.population_costs import prepare_population_surface
from uas_planner.storage.artifacts import (
    publish_bundle,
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
)
from uas_planner.storage.walking_execution import callable_bindings, remember_source
from uas_planner.storage.walking_lineage import H0_BINDING_CHECK, demand_command

remember_source(__file__)


COLLECTION = "pedestrian-demand"
DEFAULT_H0_RATES = Path(__file__).with_name("config") / "hannover-b2-walking-rates.csv"
DEFAULT_H0_RATES_SHA256 = "c7c3353dae5d0d24662791b9e000683dc66075d3e3bbfc1504c0ed622b896deb"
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


def _municipal_walking_demand(population, sae_data, mobility_statistics, **inputs):
    return estimate_departures(population, workbook=sae_data, **inputs)


_MODELS = {"H0": (1, _municipal_walking_demand)}


def _demand_model(model):
    try:
        return _MODELS[model]
    except KeyError as exc:
        available = ", ".join(sorted(_MODELS))
        raise ValueError(
            f"Unsupported pedestrian demand model: {model}. Available: {available}."
        ) from exc


def harmonize_demand(
    population,
    sae_data=None,
    mobility_statistics=None,
    *,
    model="H0",
    raster,
    boundaries,
    boundary_release,
    demand_adjustment: DemandAdjustment | None = None,
    study_sha256=None,
    walking_rates=None,
):
    """Run a demand model on a prepared population grid and municipal inputs."""
    implementation_version, compute = _demand_model(model)
    validate_rate_source(sae_data, walking_rates)
    if type(demand_adjustment) is ScaledDemand and demand_adjustment.factor == 1.0:
        demand_adjustment = None
    parameters = (
        {"walking_demand_factor": 1.0}
        if demand_adjustment is None
        else {"demand_adjustment": adjustment_configuration(demand_adjustment)}
    )
    rate_key = "sae" if walking_rates is None else "walking_rates"
    if walking_rates is not None:
        parameters["rate_source"] = "direct-csv"
    shares = {}
    source = population.metadata["source"]
    try:
        departures, coverage = compute(
            population,
            sae_data,
            mobility_statistics,
            raster=Path(raster),
            boundaries_path=Path(boundaries),
            boundary_release=boundary_release,
            capture_shares=shares.__setitem__,
            demand_adjustment=demand_adjustment,
            walking_rates=walking_rates,
        )
        total = fsum(departures)
    except OverflowError as exc:
        raise ValueError("Walking demand is too large to represent finite daily trips.") from exc
    if not isfinite(total):
        raise ValueError("Walking demand is too large to represent finite daily trips.")
    if checksum(raster) != source["sha256"]:
        raise ValueError("Population raster changed during demand preparation.")
    provenance = {
        "stage": "H",
        "model_history": [
            {
                "stage": "H",
                "model": model,
                "implementation_version": implementation_version,
                "parameters": parameters,
            }
        ],
        "study_sha256": study_sha256,
        "crs": CRS,
        "demand_unit": "trips/day",
        "geometry_encoding": "WKB",
        "source": {
            "ghsl": source,
            rate_key: coverage[rate_key],
            "boundaries": coverage["boundaries"],
        },
    }
    return HarmonizedDemand(
        tuple(population.metric_population_cells), shares, departures, coverage, provenance
    )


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


def prepare_demand(
    directory,
    sae_data=None,
    boundaries=None,
    *,
    boundary_release,
    model="H0",
    demand_adjustment=None,
    walking_rates=None,
):
    """Prepare and publish only H from the saved study inputs."""
    directory = Path(directory).resolve()
    _demand_model(model)
    default_rates = sae_data is None and walking_rates is None
    if default_rates:
        walking_rates = DEFAULT_H0_RATES
    validate_rate_source(sae_data, walking_rates)
    if boundaries is None:
        raise ValueError("Municipal boundaries are required to prepare walking demand.")
    root = data_root(environ.get("UAS_DATA_DIR") or directory.parent)
    command = ()
    builtin_bindings = _h0_bindings() == _BUILTIN_H0_BINDINGS
    if builtin_bindings and (demand_adjustment is None or type(demand_adjustment) is ScaledDemand):
        command = demand_command(
            boundary_release,
            "--walking-rates" if walking_rates else "--mid-workbook",
            1.0 if demand_adjustment is None else demand_adjustment.factor,
        )
    with artifact_run(root / ".logbuch", "study-pedestrian-demand", command=command) as run:
        study = file_evidence("study", safe_file(directory, "study.json"))
        rates = file_evidence(
            "walking_rates" if walking_rates else "sae", walking_rates or sae_data
        )
        if default_rates and rates.record["sha256"] != DEFAULT_H0_RATES_SHA256:
            raise ValueError(f"Default H0 rate CSV checksum mismatch: {walking_rates}.")
        municipal = file_evidence("municipal_boundaries", boundaries)
        run.add(study, rates, municipal)
        package_receipt = None
        if walking_rates is not None:
            csv_path = Path(walking_rates)
            if (
                csv_path.name == "walking_demand.csv"
                and (csv_path.parent / "manifest.json").is_file()
            ):
                package, manifest_sha = read_manifest(csv_path.parent)
                listed = package.get("files", {}).get(csv_path.name)
                expected = listed.get("sha256") if isinstance(listed, dict) else listed
                if expected is None:
                    expected = package.get("csv_sha256")
                if expected is not None and expected != rates.record["sha256"]:
                    raise ValueError(f"H0 package CSV checksum mismatch: {csv_path}.")
                run.add(
                    file_evidence(
                        "h0_source_manifest",
                        safe_file(csv_path.parent, "manifest.json"),
                        expected=manifest_sha,
                    )
                )
                package_receipt = {
                    "package_id": csv_path.parent.name,
                    "manifest_sha256": manifest_sha,
                    "csv_sha256": rates.record["sha256"],
                    "csv_checksum_declared": expected is not None,
                    "rate_basis": package.get("basis", "walking_trips_per_person_day"),
                }
        population = prepare_population_surface(directory, cell_m=150)
        source = population.metadata["source"]
        raster = safe_file(directory, source["path"])
        run.add(file_evidence("population_raster", raster, expected=source["sha256"]))
        result = harmonize_demand(
            population,
            sae_data,
            model=model,
            raster=raster,
            boundaries=boundaries,
            boundary_release=boundary_release,
            demand_adjustment=demand_adjustment,
            walking_rates=walking_rates,
            study_sha256=study.record["sha256"],
        )
        if package_receipt is not None:
            result = replace(
                result, provenance={**result.provenance, "h0_source_package": package_receipt}
            )
        if any(
            result.coverage[key]["sha256"] != evidence.record["sha256"]
            for key, evidence in (
                (rates.record["role"], rates),
                ("boundaries", municipal),
            )
        ):
            raise ValueError("Demand input changed before it was read.")
        gaps = []
        if not builtin_bindings or _h0_bindings() != _BUILTIN_H0_BINDINGS:
            gaps.append("Substituted H0 producer callable.")
            run.execution.clear()
        elif run.execution:
            run.execution["h0_bindings"] = H0_BINDING_CHECK
        if demand_adjustment is not None and type(demand_adjustment) is not ScaledDemand:
            gaps.append("Unsupported walking demand adjustment for recorded H0 replay.")
        path = save_demand(result, root / ".logbuch", run=run, gaps=gaps)
    return {
        "artifact_path": str(path),
        "artifact_version": path.name,
        "model_history": result.provenance["model_history"],
        "cell_count": len(result.cells),
        "daily_walking_departures": fsum(result.departures),
    }


def _h0_bindings():
    """Track callable identities and code for the main built-in H0 stages."""
    return callable_bindings(
        prepare_population_surface,
        estimate_departures,
        _demand_model,
        _MODELS["H0"][1],
        harmonize_demand,
        save_demand,
        ScaledDemand.adjust,
        ScaledDemand.configuration,
    )


_BUILTIN_H0_BINDINGS = _h0_bindings()
