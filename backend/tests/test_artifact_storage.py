import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from uas_planner.core.geodata import checksum, signature
from uas_planner.storage.artifacts import (
    bundle_reference,
    index_bundle,
    publish_bundle,
    staging_directory,
)
from uas_planner.storage.logbook import LogbookError, RouteLogbook, active_run

_METADATA = {"type": "pedestrian-exposure"}


def _publish(logbook, *, lineage=False):
    with staging_directory(logbook, "pedestrian") as stage:
        (stage / "sample.parquet").write_bytes(b"abc")
        metadata = _METADATA
        if lineage:
            receipt = stage / "provenance.json"
            receipt.write_bytes(b"{}")
            metadata = {
                **metadata,
                "lineage": {"files": {receipt.name: checksum(receipt)}},
            }
        return publish_bundle(stage, metadata)


@pytest.mark.parametrize("member", ["sample.parquet", "provenance.json"])
def test_same_size_corruption_blocks_reuse_and_readiness(tmp_path, member):
    logbook = RouteLogbook(tmp_path)
    directory = logbook.path.parent
    version = _publish(directory, lineage=True)
    assert _publish(directory, lineage=True) == version
    assert bundle_reference(directory, "pedestrian", version)["version"] == version
    collection = directory / "artifacts" / "pedestrian"
    product_key = "a" * 64
    index_bundle(collection, product_key, version)
    payload = collection / version / member
    original = payload.read_bytes()
    payload.write_bytes(b"X" + original[1:])

    with pytest.raises(LogbookError, match="payload checksum mismatch"):
        _publish(directory, lineage=True)
    with pytest.raises(LogbookError, match="payload checksum mismatch"):
        with logbook.record("fixture", {"objective": "pedestrian_exposure"}):
            active_run().pedestrian({"pedestrian_exposure": {"product_key": product_key}})

    with sqlite3.connect(logbook.path) as connection:
        assert connection.execute("SELECT status FROM route_artifacts").fetchall() == [
            ("unavailable",)
        ]
    assert payload.read_bytes() == b"X" + original[1:]


def test_two_publishers_reuse_the_complete_bundle(tmp_path, monkeypatch):
    both_ready = Barrier(2, timeout=10)
    rename = Path.rename

    def synchronized_rename(source, target):
        if source.name.startswith(".staging-"):
            both_ready.wait()
        return rename(source, target)

    monkeypatch.setattr(Path, "rename", synchronized_rename)
    with ThreadPoolExecutor(max_workers=2) as pool:
        versions = [pool.submit(_publish, tmp_path) for _ in range(2)]
        first, second = [future.result(timeout=15) for future in versions]

    collection = tmp_path / "artifacts" / "pedestrian"
    assert first == second
    assert list(collection.iterdir()) == [collection / first]
    assert bundle_reference(tmp_path, "pedestrian", first)["version"] == first


def test_interrupted_publication_and_retry(tmp_path):
    collection = tmp_path / "artifacts" / "pedestrian"
    abandoned = collection / ".staging-interrupted"
    abandoned.mkdir(parents=True)
    (abandoned / "sample.parquet").write_bytes(b"a")

    version = _publish(tmp_path)
    bundle = collection / version
    expected = signature(
        {
            "schema_version": 1,
            **_METADATA,
            "files": {
                "sample.parquet": {"sha256": checksum(bundle / "sample.parquet"), "bytes": 3}
            },
        }
    )
    assert version == expected
    assert _publish(tmp_path) == expected
    assert bundle_reference(tmp_path, "pedestrian", expected)["version"] == expected
    assert (abandoned / "sample.parquet").read_bytes() == b"a"

    (bundle / "sample.parquet").unlink()
    with pytest.raises(LogbookError, match="Missing or incomplete route artifact"):
        bundle_reference(tmp_path, "pedestrian", version)
    with pytest.raises(LogbookError, match="Missing or incomplete route artifact"):
        _publish(tmp_path)
