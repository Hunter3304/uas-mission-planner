"""Estimate walking demand and run the standalone H stage."""

from dataclasses import replace
from math import fsum, isfinite
from os import environ
from pathlib import Path

from uas_planner.core.geodata import checksum, safe_file
from uas_planner.core.population_costs import prepare_population_surface
from uas_planner.pedestrian.artifacts.demand import (
    COLLECTION as COLLECTION,
)
from uas_planner.pedestrian.artifacts.demand import CRS, HarmonizedDemand, save_demand
from uas_planner.pedestrian.artifacts.demand import (
    DEMAND as DEMAND,
)
from uas_planner.pedestrian.artifacts.demand import (
    GRID as GRID,
)
from uas_planner.pedestrian.artifacts.demand import (
    demand_grid_key as demand_grid_key,
)
from uas_planner.pedestrian.artifacts.demand import (
    load_demand as load_demand,
)
from uas_planner.pedestrian.demand.adjustment import (
    DemandAdjustment,
    ScaledDemand,
    adjustment_configuration,
)
from uas_planner.pedestrian.demand.inputs import estimate_departures, validate_rate_source
from uas_planner.storage.logbook import data_root
from uas_planner.storage.provenance import artifact_run, file_evidence, read_manifest
from uas_planner.storage.walking_execution import callable_bindings, remember_source
from uas_planner.storage.walking_lineage import H0_BINDING_CHECK, demand_command

remember_source(__file__)


DEFAULT_H0_RATES = Path(__file__).with_name("config") / "hannover-b2-walking-rates.csv"
DEFAULT_H0_RATES_SHA256 = "c7c3353dae5d0d24662791b9e000683dc66075d3e3bbfc1504c0ed622b896deb"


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


def prepare_demand(
    directory,
    sae_data=None,
    boundaries=None,
    *,
    boundary_release,
    model="H0",
    demand_adjustment=None,
    walking_rates=None,
    output_root=None,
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
    root = data_root(output_root or environ.get("UAS_DATA_DIR") or directory.parent)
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
