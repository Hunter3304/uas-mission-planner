"""Enrich the saved Iteration 018 A3 export using its original SQLite records."""

import argparse
import csv
import io
import json
from hashlib import sha256
from pathlib import Path

from uas_planner.storage.logbook import RouteLogbook, a3_fields, atomic_text


def index(items, key):
    result = {}
    for item in items:
        identifier = key(item)
        if not identifier or identifier in result:
            raise ValueError(f"Missing or duplicate run ID: {identifier!r}")
        result[identifier] = item
    return result


def backfill(directory, logbook):
    csv_path = directory / "runs.csv"
    routes_path = directory / "routes.geojson"
    experiment_path = directory / "experiment.json"
    experiment = json.loads(experiment_path.read_text(encoding="utf-8"))
    original = csv_path.read_bytes()
    routes = routes_path.read_bytes()
    original_sha = sha256(original).hexdigest()
    if experiment["exported_sha256"] != {
        "runs.csv": original_sha,
        "routes.geojson": sha256(routes).hexdigest(),
    }:
        raise ValueError("Benchmark exports differ from the saved checksums.")

    reader = csv.DictReader(io.StringIO(original.decode("utf-8-sig"), newline=""))
    original_fields = reader.fieldnames
    rows = index(reader, lambda row: row["run_id"])
    records = index(
        logbook.records(experiment["experiment_id"]), lambda row: row["run_id"]
    )
    features = index(
        json.loads(routes)["features"], lambda feature: feature["properties"]["run_id"]
    )
    succeeded = {key for key, row in records.items() if row["status"] == "success"}
    if rows.keys() != records.keys() or features.keys() != succeeded:
        raise ValueError("CSV, Logbook, and GeoJSON run IDs do not reconcile.")

    additions = {}
    for run_id, row in rows.items():
        record = records[run_id]
        if any(
            str(record[name]) != row[name]
            for name in ("case_id", "status", "code_version")
        ):
            raise ValueError(f"CSV provenance does not match Logbook for {run_id}.")
        fields = a3_fields(record)
        if run_id in features:
            feature = features[run_id]
            if feature["geometry"] != json.loads(fields["route_geometry"]):
                raise ValueError(f"GeoJSON and Logbook geometry differ for {run_id}.")
            fields["route_id"] = feature["id"]
        files = experiment["files_sha256"]
        fields.update(
            study_version=files.get(f"{row['dataset_id']}/study.json"),
            terrain_version=files.get(f"{row['terrain_id']}/terrain.json"),
            exposure_data_version=files.get(
                f".pedestrian-exposure/{row['dataset_id']}.json"
            ),
        )
        additions[run_id] = fields

    fieldnames = list(
        dict.fromkeys([*original_fields, *next(iter(additions.values()))])
    )
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for run_id, row in rows.items():
        writer.writerow({**additions[run_id], **row})
    output = buffer.getvalue()
    revised_sha = sha256(output.encode("utf-8-sig")).hexdigest()
    if original_sha == revised_sha:
        return len(rows)

    experiment["a3_backfill"] = {
        "original_runs_sha256": original_sha,
        "unavailable_historical_fields": {
            "graph_version": "The graph snapshot was not retained.",
            "edge_ids": "Saved graph-search results provide ordered node IDs only.",
            "random_seed": "Historical ABIT* seeds were not recorded. Graph search uses no seed.",
        },
        "version_fields": "Study, terrain, and exposure versions are input SHA-256 checksums.",
    }
    experiment["exported_sha256"]["runs.csv"] = revised_sha
    with atomic_text(csv_path, encoding="utf-8-sig") as stream:
        stream.write(output)
    try:
        with atomic_text(experiment_path) as stream:
            stream.write(json.dumps(experiment, indent=2, allow_nan=False) + "\n")
    except OSError:
        with atomic_text(csv_path, encoding="utf-8-sig") as stream:
            stream.write(original.decode("utf-8-sig"))
        raise
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-dir", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path, required=True)
    args = parser.parse_args()
    print(
        f"Verified A3 data for {backfill(args.experiment_dir, RouteLogbook(args.data_dir))} runs."
    )


if __name__ == "__main__":
    main()
