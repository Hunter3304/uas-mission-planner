"""Local, durable records of route planning attempts."""

import csv
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from functools import cache
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

from uas_planner import __version__
from uas_planner.core.mid_profiles import departure_window

IDENTIFIER_PATTERN = r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS route_runs (
    run_id TEXT PRIMARY KEY,
    experiment_id TEXT,
    case_id TEXT,
    attempt INTEGER NOT NULL,
    entry_point TEXT NOT NULL,
    started_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    status TEXT NOT NULL,
    detail TEXT,
    code_version TEXT NOT NULL,
    request_json TEXT NOT NULL,
    result_json TEXT,
    UNIQUE (experiment_id, case_id, attempt)
)
"""

_METRICS = (
    "length_m",
    "pedestrian_exposure_m",
    "objective_cost",
    "cruise_time_s",
    "source_preparation_ms",
    "preparation_ms",
    "planner_ms",
    "runtime_ms",
)


class LogbookError(RuntimeError):
    """A route attempt could not be stored or read."""


def data_root(directory=None):
    default = Path(__file__).resolve().parents[4] / "data"
    return Path(directory or os.environ.get("UAS_DATA_DIR", default)).resolve()


@cache
def code_version():
    package = Path(__file__).resolve().parents[1]
    digest = sha256()
    for path in sorted(package.rglob("*.py")):
        digest.update(path.relative_to(package).as_posix().encode())
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
    return f"{__version__}+sha256:{digest.hexdigest()}"


def _timestamp():
    return datetime.now(timezone.utc).isoformat()


def _request_json(request):
    try:
        return json.dumps(request, ensure_ascii=False, allow_nan=False)
    except ValueError:
        # Preserve nonfinite inputs as diagnostic strings on rejected requests.
        decoded = json.loads(json.dumps(request), parse_constant=str)
        return json.dumps(decoded, ensure_ascii=False, allow_nan=False)


class RouteLogbook:
    def __init__(self, directory=None):
        self.path = data_root(directory) / ".logbuch" / "route-plans.sqlite3"

    @contextmanager
    def _connection(self, *, read_only=False):
        try:
            if read_only:
                connection = sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)
            else:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                connection = sqlite3.connect(self.path, timeout=15)
            with closing(connection), connection:
                connection.row_factory = sqlite3.Row
                if not read_only:
                    connection.execute(_SCHEMA)
                yield connection
        except (OSError, sqlite3.Error) as exc:
            raise LogbookError(f"Route logbook storage failed: {exc}") from exc

    @contextmanager
    def record(self, entry_point, request, *, experiment_id=None, case_id=None):
        """Commit the start before solving and yield a callback to commit the result."""
        run_id = uuid4().hex
        with self._connection() as connection:
            connection.execute(
                """INSERT INTO route_runs
                   (run_id, experiment_id, case_id, attempt, entry_point, started_at_utc,
                    status, code_version, request_json)
                   SELECT ?, ?, ?, COALESCE(MAX(attempt), 0) + 1, ?, ?, 'running', ?, ?
                   FROM route_runs WHERE experiment_id = ? AND case_id = ?""",
                (
                    run_id,
                    experiment_id,
                    case_id,
                    entry_point,
                    _timestamp(),
                    code_version(),
                    _request_json(request),
                    experiment_id,
                    case_id,
                ),
            )

        def finish(result):
            status = result["status"]
            detail = result.get("message") or result.get("reason")
            self._finish(
                run_id, status, detail or (status if status != "success" else None), request, result
            )

        try:
            yield finish
        except LogbookError:
            raise
        except KeyboardInterrupt:
            self._finish(run_id, "interrupted", "Planning was interrupted.", request)
            raise
        except Exception as exc:
            validation = isinstance(exc, (ValueError, KeyError, TypeError)) or (
                400 <= getattr(exc, "status_code", 500) < 500
            )
            self._finish(
                run_id,
                "invalid_request" if validation else "planner_error",
                str(exc) or type(exc).__name__,
                request,
            )
            raise

    def _finish(self, run_id, status, detail, request, result=None):
        with self._connection() as connection:
            connection.execute(
                """UPDATE route_runs SET finished_at_utc = ?, status = ?, detail = ?,
                   request_json = ?, result_json = ? WHERE run_id = ?""",
                (
                    _timestamp(),
                    status,
                    detail,
                    _request_json(request),
                    None
                    if result is None
                    else json.dumps(result, ensure_ascii=False, allow_nan=False),
                    run_id,
                ),
            )

    def records(self, experiment_id=None):
        if not self.path.exists():
            return []
        query = "SELECT * FROM route_runs"
        arguments = ()
        if experiment_id is not None:
            query += " WHERE experiment_id = ?"
            arguments = (experiment_id,)
        with self._connection(read_only=True) as connection:
            rows = connection.execute(query + " ORDER BY rowid", arguments).fetchall()
        records = []
        for row in rows:
            fields = dict(row)
            request = json.loads(fields.pop("request_json"))
            result_json = fields.pop("result_json")
            records.append(
                {
                    **fields,
                    "request": request,
                    "result": json.loads(result_json) if result_json else None,
                }
            )
        return records


def _summary(record):
    request = record["request"]
    result = record["result"] or {}
    scenario = request.get("effective_scenario") or request.get("scenario") or {}
    if not isinstance(scenario, dict):
        scenario = {}
    mission = result.get("mission") or {}
    timing = result.get("timing") or {}
    exposure = result.get("pedestrian_exposure") or {}
    window = exposure.get("window") or {}
    weights = result.get("effective_weights") or {}
    assessed = timing.get("assessed_interval") or {}
    departure = mission.get("mission_start") or scenario.get("mission_start")
    objective = result.get("effective_objective") or request.get("objective")
    selected_window = window.get("id")
    if (
        selected_window is None
        and objective == "pedestrian_exposure"
        and isinstance(departure, str)
    ):
        try:
            selected_window = departure_window(departure)
        except ValueError:
            pass
    return {
        **{key: value for key, value in record.items() if key not in {"request", "result"}},
        "dataset_id": request.get("dataset_id"),
        "terrain_id": request.get("terrain_id"),
        "start_id": request.get("start_id"),
        "end_id": request.get("end_id"),
        "start_coordinate": result.get("start") or request.get("start_coordinate"),
        "end_coordinate": result.get("end") or request.get("end_coordinate"),
        "departure_at": departure,
        "exposure_window": selected_window,
        "exposure_timezone": window.get("timezone") or scenario.get("timezone"),
        "exposure_model_version": exposure.get("model_version"),
        "exposure_layer_identity": exposure.get("layer_identity"),
        "planning_mode": result.get("planning_mode") or request.get("planning_mode"),
        "algorithm": result.get("algorithm") or request.get("algorithm"),
        "objective": objective,
        "distance_weight": weights.get("distance", request.get("distance_weight")),
        "exposure_weight": weights.get("pedestrian_exposure", request.get("exposure_weight")),
        "time_budget_s": (result.get("controls") or {}).get(
            "time_budget_s", request.get("time_budget_s")
        ),
        "agl_m": mission.get("agl_m", scenario.get("agl_m")),
        "speed_m_s": mission.get("speed_m_s", scenario.get("speed_m_s")),
        "estimated_arrival": timing.get("estimated_arrival"),
        "assessed_start": assessed.get("mission_start"),
        "assessed_end": assessed.get("mission_end"),
        **{key: result.get(key) for key in _METRICS},
    }


@contextmanager
def atomic_text(path, *, encoding="utf-8"):
    with NamedTemporaryFile(
        mode="w", encoding=encoding, newline="", dir=path.parent, delete=False
    ) as stream:
        temporary = Path(stream.name)
        try:
            yield stream
            stream.close()
            temporary.replace(path)
        finally:
            stream.close()
            temporary.unlink(missing_ok=True)


def export_batch(logbook, experiment_id, directory):
    records = logbook.records(experiment_id)
    if not records:
        raise ValueError(f"No route logbook records for experiment {experiment_id!r}.")
    directory.mkdir(parents=True, exist_ok=True)
    rows = [_summary(record) for record in records]
    csv_path = directory / "runs.csv"
    with atomic_text(csv_path, encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    features = []
    for record, properties in zip(records, rows, strict=True):
        geometry = (record["result"] or {}).get("geometry")
        if record["status"] == "success" and geometry is not None:
            features.append(
                {
                    "type": "Feature",
                    "id": record["run_id"],
                    "geometry": geometry,
                    "properties": properties,
                }
            )
    geometry_path = directory / "routes.geojson"
    with atomic_text(geometry_path) as stream:
        json.dump({"type": "FeatureCollection", "features": features}, stream, allow_nan=False)
        stream.write("\n")
    return {
        "runs": len(rows),
        "routes": len(features),
        "csv": str(csv_path),
        "geojson": str(geometry_path),
    }
