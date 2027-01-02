"""API for artifact-based regional route planning."""

import logging
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Lock
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pyproj import Transformer
from shapely.geometry import mapping
from shapely.ops import transform

from uas_planner.flight.flight_interval import utc_instant
from uas_planner.flight.pedestrian_routing import _saved_exposure_cells
from uas_planner.pedestrian.artifacts.exposure import COLLECTION, EXPOSURE_FILE, load_exposure
from uas_planner.pedestrian.exposure.mit import window_metadata
from uas_planner.planning.inputs import (
    E_MODELS,
    REFERENCE_A1,
    REFERENCE_ZIP,
    STAGES,
    PlanningInputs,
)
from uas_planner.planning.workflow import PlanningWorkflow, planning_geojson
from uas_planner.storage.planning_runs import PlanningRunStore

logger = logging.getLogger(__name__)
Nonnegative = Annotated[float, Field(ge=0)]
Positive = Annotated[float, Field(gt=0)]


class FlightMission(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    start_id: str
    end_id: str
    terrain_id: str
    scenario: dict
    planning_mode: Literal["research", "conservative", "strict"] = "research"
    algorithm: Literal["astar", "dijkstra", "abitstar"] = "astar"
    profile_id: str | None = None
    start_coordinate: tuple[float, float] | None = None
    end_coordinate: tuple[float, float] | None = None
    distance_weight: Nonnegative = 0.1
    exposure_weight: Nonnegative = 0.9
    cell_m: Positive = 500
    time_budget_s: Nonnegative = 30
    corridor_margin_m: Nonnegative | None = None
    random_seed: int | None = None

    @model_validator(mode="after")
    def valid_scenario(self):
        start, speed = self.scenario.get("mission_start"), self.scenario.get("speed_m_s")
        if (
            not isinstance(start, str)
            or type(speed) not in (int, float)
            or not 0 < speed < float("inf")
        ):
            raise ValueError("Supply the mission departure and a positive cruise speed.")
        utc_instant(start)
        if (self.start_coordinate is None) != (self.end_coordinate is None):
            raise ValueError("Supply both endpoint overrides together.")
        return self


class PlanningRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    preparation: Literal["reuse", "source"] = "reuse"
    exposure_model: Literal["E0", "E0-B2", "E1-B2", "E2-B2"] = "E0"
    approach: Literal["O0", "arrival-aware", "dynamic-weighted-sum"] = "O0"
    distance_budget_m: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)] | None = None
    label_limit: Annotated[int, Field(ge=1, le=1_000_000)] = 40_000
    mission: FlightMission

    @model_validator(mode="after")
    def valid_objective(self):
        if self.approach != "O0" and self.distance_budget_m is None:
            raise ValueError("Arrival-aware planning requires a positive distance budget.")
        if (
            self.approach != "arrival-aware"
            and self.mission.distance_weight == self.mission.exposure_weight == 0
        ):
            raise ValueError("At least one route weight must be positive.")
        return self


def versioned_exposure_layer(root, study, version, window):
    inputs = PlanningInputs(root, study)
    artifact = inputs.bundle(COLLECTION, version)
    if artifact is None:
        raise ValueError("The requested exposure version is unavailable.")
    exposure = load_exposure(artifact[0], study_sha256=inputs.study_hash)
    provenance = exposure.manifest["provenance"]
    project = Transformer.from_crs(provenance["crs"], "EPSG:4326", always_xy=True).transform
    features, areas = [], {}
    for cell, cell_id, area, density, reason in _saved_exposure_cells(exposure, window):
        people = None if density is None else density * area / 1_000_000
        areas[cell_id] = area
        features.append(
            {
                "type": "Feature",
                "id": cell_id,
                "geometry": mapping(transform(project, cell)),
                "properties": {
                    "layer_kind": "pedestrian_exposure",
                    "state": "unavailable" if density is None else "known",
                    "coverage_reason": reason,
                    "mean_people": people,
                    "area_m2": area,
                    "people_per_km2": density,
                },
            }
        )
    readings = exposure.parquet(EXPOSURE_FILE).read(columns=["cell_id", "density_people_km2"])
    maximum = max(
        (
            row["density_people_km2"] * areas[row["cell_id"]] / 1_000_000
            for row in readings.to_pylist()
            if row["density_people_km2"] is not None
        ),
        default=0,
    )
    return {
        "state": "ready",
        "window": window_metadata(window),
        "identity": f"{version}:{window}",
        "model_version": provenance["model_history"][-1]["model"],
        "display_max_people": maximum,
        "layer": {"type": "FeatureCollection", "features": features},
    }


def router(root, dataset_path, restriction_scenario):
    from fastapi.responses import JSONResponse

    api = APIRouter(prefix="/api/datasets/{dataset_id}/study/planning")
    store = PlanningRunStore(root / ".logbuch" / "regional-planning-runs")
    queue = ThreadPoolExecutor(max_workers=1, thread_name_prefix="regional-planning")
    active = set()
    lock = Lock()

    def workflow(dataset_id):
        study = dataset_path(dataset_id)
        if not (study / "study.json").is_file():
            raise HTTPException(404, "Regional study not found.")
        try:
            return PlanningWorkflow(PlanningInputs(root, study), dataset_path, restriction_scenario)
        except (ValueError, KeyError, OSError) as exc:
            raise HTTPException(422, str(exc)) from exc

    def saved_run(run_id, dataset_id):
        try:
            run = store.get(run_id, dataset_id)
        except ValueError as exc:
            raise HTTPException(404, "Planning run not found.") from exc
        if run is None:
            raise HTTPException(404, "Planning run not found.")
        return run

    def enqueue(run, selected):
        def execute():
            try:
                selected.execute(run, store)
            except Exception as exc:
                logger.exception("Regional planning run failed: %s", run["id"])
                run["state"] = "failed"
                run["error"] = getattr(exc, "detail", str(exc))
                if stage := run.get("active_stage"):
                    run["stages"][stage] = {"state": "failed", "error": run["error"]}
                store.save(run)
            finally:
                with lock:
                    active.discard(run["id"])

        with lock:
            if run["id"] in active:
                raise HTTPException(409, "The planning run is already queued or running.")
            latest = store.get(run["id"], run["dataset_id"])
            if latest["state"] == "complete":
                raise HTTPException(409, "The planning run is already complete.")
            run.update(latest)
            run.update(state="queued", active_stage=None)
            run.pop("error", None)
            store.save(run)
            active.add(run["id"])
            queue.submit(execute)

    @api.get("/options")
    def options(dataset_id: str):
        selected = workflow(dataset_id)
        inputs = selected.inputs
        a1_version = inputs.a1_version
        profiles = []
        for choice in E_MODELS:
            try:
                inputs.resolve(choice, a1_version=a1_version)
                profiles.append({"id": choice, "available": True})
            except (ValueError, KeyError, OSError) as exc:
                profiles.append({"id": choice, "available": False, "reason": str(exc)})
        try:
            artifacts = inputs.resolve("E0", a1_version=a1_version)
            issues = []
        except (ValueError, KeyError, OSError) as exc:
            artifacts, issues = {}, [str(exc)]
        return {
            "reference_a1": {
                "version": a1_version,
                "archive": REFERENCE_ZIP if a1_version == REFERENCE_A1 else None,
            },
            "configured": bool(inputs.config or artifacts or inputs.reference_archive()),
            "artifacts": artifacts,
            "problems": issues,
            "exposure_models": profiles,
            "arrival_aware": True,
        }

    @api.post("/preview")
    def preview(dataset_id: str, request: PlanningRequest):
        return workflow(dataset_id).preview(request.model_dump(mode="json", exclude_none=True))

    @api.post("/runs", status_code=202)
    def start(dataset_id: str, request: PlanningRequest):
        selected = workflow(dataset_id)
        payload = request.model_dump(mode="json", exclude_none=True)
        plan = selected.preview(payload)
        if plan["problems"]:
            raise HTTPException(422, " ".join(plan["problems"]))
        stages = (*STAGES[:-1], "A2", "screen", "O") if request.approach != "O0" else STAGES
        run = store.create(dataset_id, payload, stages, a1_version=plan["reference_a1"])
        enqueue(run, selected)
        return {"id": run["id"]}

    @api.get("/runs/{run_id}")
    def get_run(dataset_id: str, run_id: str):
        run = saved_run(run_id, dataset_id)
        with lock:
            if run["state"] in {"queued", "running"} and run_id not in active:
                # Read again under the worker lock in case completion raced this request.
                run = saved_run(run_id, dataset_id)
                if run["state"] in {"queued", "running"}:
                    run.update(state="interrupted", error="The worker stopped. Retry to resume.")
        return run

    @api.post("/runs/{run_id}/retry", status_code=202)
    def retry(dataset_id: str, run_id: str):
        run = saved_run(run_id, dataset_id)
        enqueue(run, workflow(dataset_id))
        return {"id": run_id}

    @api.get("/runs/{run_id}/result.geojson")
    def export(dataset_id: str, run_id: str):
        run = saved_run(run_id, dataset_id)
        if run["state"] != "complete":
            raise HTTPException(409, "The planning result is not ready.")
        return JSONResponse(planning_geojson(run), media_type="application/geo+json")

    return api
