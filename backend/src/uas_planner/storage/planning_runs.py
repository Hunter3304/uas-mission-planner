"""Persist regional planning jobs and their last completed steps."""

import json
from threading import Lock
from uuid import UUID, uuid4

from uas_planner.core.geodata import read_json
from uas_planner.storage.logbook import atomic_text


class PlanningRunStore:
    def __init__(self, directory):
        self.directory = directory
        self.lock = Lock()

    def _path(self, run_id):
        if UUID(run_id).hex != run_id:
            raise ValueError("Invalid planning run ID.")
        return self.directory / f"{run_id}.json"

    def create(self, dataset_id, request, stages, *, a1_version=None):
        run = {
            "id": uuid4().hex,
            "dataset_id": dataset_id,
            "request": request,
            "state": "queued",
            "stages": dict.fromkeys(stages),
        }
        if a1_version is not None:
            run["a1_version"] = a1_version
        self.save(run)
        return run

    def get(self, run_id, dataset_id):
        path = self._path(run_id)
        with self.lock:
            if not path.is_file():
                return None
            run = read_json(path)
        return run if run["dataset_id"] == dataset_id else None

    def save(self, run):
        self.directory.mkdir(parents=True, exist_ok=True)
        with self.lock, atomic_text(self._path(run["id"])) as stream:
            json.dump(run, stream, ensure_ascii=False, allow_nan=False)
