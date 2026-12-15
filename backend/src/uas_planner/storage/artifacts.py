"""Publish immutable, versioned Parquet bundles beside the route logbook."""

import json
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from uas_planner.core.geodata import checksum, signature
from uas_planner.storage.logbook import LogbookError, atomic_text


class ParquetRows:
    def __init__(self, path, schema):
        from pyarrow.parquet import ParquetWriter

        self.schema = schema
        self.writer = ParquetWriter(path, schema, compression="zstd")
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *_):
        try:
            if exc_type is None:
                self.flush()
        finally:
            self.writer.close()

    def append(self, row):
        self.rows.append(row)
        if len(self.rows) >= 4096:
            self.flush()

    def flush(self):
        from pyarrow import Table

        if self.rows:
            self.writer.write_table(Table.from_pylist(self.rows, schema=self.schema))
            self.rows.clear()


def write_rows(path, schema, rows):
    with ParquetRows(path, schema) as output:
        for row in rows:
            output.append(row)


def with_model_provenance(schema, provenance):
    return schema.with_metadata(
        {"uas_model_provenance": json.dumps(provenance, sort_keys=True, allow_nan=False)}
    )


@contextmanager
def staging_directory(logbook_directory, collection):
    root = Path(logbook_directory) / "artifacts" / collection
    try:
        root.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".staging-", dir=root) as temporary:
            yield Path(temporary)
    except OSError as exc:
        raise LogbookError(f"Artifact storage failed: {exc}") from exc


def publish_bundle(staging, metadata, *, file_names=None, validate=None, verify_payloads=False):
    paths = (
        staging.glob("*.parquet") if file_names is None else (staging / name for name in file_names)
    )
    files = {
        file.name: {"sha256": checksum(file), "bytes": file.stat().st_size}
        for file in sorted(paths)
    }
    descriptor = {"schema_version": 1, **metadata, "files": files}
    version = signature(descriptor)
    manifest = {**descriptor, "version": version}
    if validate is not None:
        validate(manifest)
    payload = (json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    (staging / "manifest.json").write_bytes(payload)
    final = staging.parent / version
    try:
        staging.rename(final)
    except OSError:
        manifest_path = final / "manifest.json"
        if not manifest_path.is_file() or manifest_path.read_bytes() != payload:
            raise
    if verify_payloads:
        for name, receipt in files.items():
            path = final / name
            if path.stat().st_size != receipt["bytes"] or checksum(path) != receipt["sha256"]:
                raise LogbookError(f"Published artifact payload checksum mismatch: {name}.")
    return version


def bundle_reference(logbook_directory, collection, version):
    if not isinstance(version, str) or len(version) != 64 or set(version) - set("0123456789abcdef"):
        raise LogbookError("Invalid route artifact version.")
    root = Path(logbook_directory).resolve()
    relative = Path("artifacts") / collection / version / "manifest.json"
    path = (root / relative).resolve()
    if not path.is_relative_to(root):
        raise LogbookError("Route artifact reference points outside the logbook directory.")
    try:
        manifest = json.loads(path.read_bytes())
        manifest_version = manifest.pop("version")
        if manifest_version != version or signature(manifest) != version:
            raise LogbookError(f"Route artifact manifest does not match version {version}.")
        verify_bytes = manifest.get("schema_version") in (2, 3) and manifest.get("type") in {
            "flight_graph",
            "flight_route_assessment",
        }
        for name, metadata in manifest["files"].items():
            file = (path.parent / name).resolve()
            if file.parent != path.parent or file.stat().st_size != metadata["bytes"]:
                raise LogbookError(f"Missing or incomplete route artifact {name}.")
            if verify_bytes and checksum(file) != metadata["sha256"]:
                raise LogbookError(f"Route artifact payload checksum mismatch: {name}.")
        return {
            "version": version,
            "manifest_path": relative.as_posix(),
            "manifest_sha256": checksum(path),
        }
    except (OSError, KeyError, ValueError) as exc:
        raise LogbookError(f"Route artifact could not be verified: {exc}") from exc


def index_bundle(collection_directory, product_key, version):
    index = collection_directory / "index" / f"{product_key}.json"
    index.parent.mkdir(exist_ok=True)
    with atomic_text(index) as stream:
        json.dump({"version": version}, stream)


def pedestrian_reference(logbook_directory, product_key):
    if not isinstance(product_key, str) or len(product_key) != 64:
        return None
    if set(product_key) - set("0123456789abcdef"):
        raise LogbookError("Invalid pedestrian model snapshot key.")
    path = Path(logbook_directory) / "artifacts" / "pedestrian" / "index" / f"{product_key}.json"
    try:
        version = json.loads(path.read_bytes())["version"]
    except FileNotFoundError:
        return None
    except (OSError, KeyError, ValueError) as exc:
        raise LogbookError(f"Pedestrian artifact index could not be read: {exc}") from exc
    return bundle_reference(logbook_directory, "pedestrian", version)
