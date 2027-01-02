"""Publish immutable, versioned Parquet bundles beside the route logbook."""

import json
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from shutil import rmtree
from tempfile import TemporaryDirectory, mkdtemp
from time import sleep

from uas_planner.core.geodata import checksum, signature
from uas_planner.storage.logbook import LogbookError, atomic_text


class PublicationBlocked(LogbookError):
    def __init__(self, staging, final, error):
        super().__init__(f"Artifact publication failed: {error}")
        self.staging = staging
        self.version = final.name


def publish_staged_directory(staging, final):
    """Publish a ready directory, allowing short-lived Windows file locks to clear."""
    for delay in (0, 0.1, 0.3, 0.8):
        if delay:
            sleep(delay)
        if final.exists():
            return False
        try:
            staging.rename(final)
        except PermissionError as exc:
            error = exc
        except OSError:
            if final.exists():
                return False
            raise
        else:
            return True
    raise PublicationBlocked(staging, final, error) from error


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
def staging_directory(logbook_directory, collection, *, retain_publication=False):
    root = Path(logbook_directory) / "artifacts" / collection
    try:
        root.mkdir(parents=True, exist_ok=True)
        if retain_publication:
            temporary = Path(mkdtemp(prefix=".staging-", dir=root))
            retain = False
            try:
                yield temporary
            except PublicationBlocked:
                retain = True
                raise
            finally:
                if not retain and temporary.exists():
                    rmtree(temporary)
            return
        with TemporaryDirectory(prefix=".staging-", dir=root) as temporary:
            yield Path(temporary)
    except OSError as exc:
        raise LogbookError(f"Artifact storage failed: {exc}") from exc


def _verify_members(directory, files, lineage, version):
    root = directory.resolve()
    members = {name: (receipt["sha256"], receipt["bytes"]) for name, receipt in files.items()}
    for name, digest in lineage.items():
        if members.setdefault(name, (digest, None))[0] != digest:
            raise LogbookError(f"Conflicting artifact payload checksums in {version}: {name}.")
    for name, (digest, size) in members.items():
        path = (root / name).resolve()
        if path.parent != root or not path.is_file():
            raise LogbookError(f"Missing or incomplete route artifact in {version}: {name}.")
        if size is not None and path.stat().st_size != size:
            raise LogbookError(f"Route artifact payload size mismatch in {version}: {name}.")
        if checksum(path) != digest:
            raise LogbookError(f"Route artifact payload checksum mismatch in {version}: {name}.")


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
    lineage = (manifest.get("lineage") or {}).get("files", {})
    # Data files were just hashed for the descriptor. Lineage digests come
    # from the caller and must also match the staged bytes before publication.
    overlapping_files = {name: files[name] for name in lineage.keys() & files.keys()}
    _verify_members(staging, overlapping_files, lineage, version)
    payload = (json.dumps(manifest, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    (staging / "manifest.json").write_bytes(payload)
    final = staging.parent / version
    if publish_staged_directory(staging, final):
        if verify_payloads:
            _verify_members(final, files, lineage, version)
        return version

    manifest_path = final / "manifest.json"
    if not manifest_path.is_file() or manifest_path.read_bytes() != payload:
        raise LogbookError(f"Existing artifact manifest does not match version {version}.")
    _verify_members(final, files, lineage, version)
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
        raw = path.read_bytes()
        manifest = json.loads(raw)
        manifest_version = manifest.pop("version")
        if manifest_version != version or signature(manifest) != version:
            raise LogbookError(f"Route artifact manifest does not match version {version}.")
        _verify_members(
            path.parent,
            manifest["files"],
            (manifest.get("lineage") or {}).get("files", {}),
            version,
        )
        return {
            "version": version,
            "manifest_path": relative.as_posix(),
            "manifest_sha256": sha256(raw).hexdigest(),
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
