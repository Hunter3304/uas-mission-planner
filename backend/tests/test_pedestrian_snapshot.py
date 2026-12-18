import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from shapely.geometry import box, mapping

from uas_planner.acquisition import pedestrian
from uas_planner.api.app import create_app
from uas_planner.core.geodata import checksum, signature
from uas_planner.core.pedestrian_routing import PedestrianRouteCost

WINDOW = "08-10"
ENDPOINT = "/api/datasets/hannover/study/pedestrian-exposure"


@pytest.fixture
def snapshot(tmp_path):
    study = tmp_path / "hannover"
    study.mkdir()
    manifest = study / "study.json"
    manifest.write_text("{}", encoding="utf-8")
    cell = {
        "id": "test-cell",
        "area_m2": 10_000,
        "geometry": mapping(box(9, 52, 9.001, 52.001)),
        "coverage_reason": None,
    }

    def product(people):
        return {
            "version": pedestrian.MODEL_VERSION,
            "study_sha256": checksum(manifest),
            "input_kind": "mid-public",
            "display_max_people": people,
            "cells": [cell],
            "windows": {WINDOW: {"mean_people": [people]}, "22-05": {"mean_people": [people]}},
        }

    path = pedestrian.product_path(study)
    pedestrian.write_product(path, product(1))
    return study, path, product


def test_same_size_and_mtime_replacement_refreshes_map_and_route(snapshot):
    study, path, product = snapshot
    with TestClient(create_app(study.parent)) as client:
        before = client.get(ENDPOINT, params={"scenario": WINDOW}).json()
        original_cost = PedestrianRouteCost(study, WINDOW, 0)
        stamp = path.stat()
        pedestrian.write_product(path, product(2))
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        current = path.stat()
        assert (current.st_size, current.st_mtime_ns) == (stamp.st_size, stamp.st_mtime_ns)

        after = client.get(ENDPOINT, params={"scenario": WINDOW}).json()
        other_window = client.get(ENDPOINT, params={"scenario": "22-05"}).json()
        new_cost = PedestrianRouteCost(study, WINDOW, 0)

    assert before["layer"]["features"][0]["properties"]["mean_people"] == 1
    assert after["layer"]["features"][0]["properties"]["mean_people"] == 2
    assert original_cost.densities == [100]
    assert new_cost.densities == [200]
    digest = checksum(path)
    assert after["identity"] == new_cost.provenance["layer_identity"] == f"{digest}:{WINDOW}"
    assert before["identity"] == original_cost.provenance["layer_identity"] != after["identity"]
    assert other_window["identity"] == f"{digest}:22-05"
    loaded, _ = pedestrian.read_pedestrian_product(study)
    assert new_cost.provenance["product_key"] == signature(loaded)


def test_replacement_during_read_keeps_payload_and_identity_together(snapshot, monkeypatch):
    study, path, product = snapshot
    previous_digest = checksum(path)
    parse = pedestrian._load_product

    with ThreadPoolExecutor(max_workers=1) as writer:

        def publish_before_parse(payload, identity):
            writer.submit(pedestrian.write_product, path, product(2)).result(timeout=5)
            return parse(payload, identity)

        with monkeypatch.context() as patch:
            patch.setattr(pedestrian, "_load_product", publish_before_parse)
            before, identity = pedestrian.read_pedestrian_product(study)

    assert before["display_max_people"] == 1
    assert identity == previous_digest
    after, new_identity = pedestrian.read_pedestrian_product(study)
    assert after["display_max_people"] == 2
    assert new_identity == checksum(path) != identity


def test_identical_snapshot_bytes_reuse_parsed_object(snapshot):
    study, path, product = snapshot
    first, identity = pedestrian.read_pedestrian_product(study)
    pedestrian.write_product(path, product(1))
    second, same_identity = pedestrian.read_pedestrian_product(study)
    assert second is first
    assert same_identity == identity == checksum(path)


@pytest.mark.parametrize(
    ("failure", "status"),
    [("json", 422), ("oversized", 422), ("study", 200), ("model", 200)],
)
def test_failed_snapshot_replacement_never_returns_cached_product(
    snapshot, monkeypatch, failure, status
):
    study, path, product = snapshot
    pedestrian.read_pedestrian_product(study)
    if failure == "json":
        stamp = path.stat()
        replacement = path.with_suffix(".tmp")
        replacement.write_bytes(b"[" + path.read_bytes()[1:])
        replacement.replace(path)
        os.utime(path, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
    elif failure == "oversized":
        monkeypatch.setattr(pedestrian, "MAX_BYTES", path.stat().st_size - 1)
    else:
        key = "study_sha256" if failure == "study" else "version"
        pedestrian.write_product(path, {**product(1), key: "invalid"})

    with TestClient(create_app(study.parent)) as client:
        response = client.get(ENDPOINT, params={"scenario": WINDOW})
    assert response.status_code == status
    if status == 200:
        assert response.json()["state"] == "unavailable"
