"""Capture execution evidence for portable, content-addressed research bundles."""

import json
import platform
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import file_digest, sha256
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.storage.artifacts import publish_bundle
from uas_planner.storage.logbook import atomic_text

RECORD = "provenance.json"
SOURCE = "producer-source.zip"
_PACKAGE = Path(__file__).resolve().parents[1]
_RESOURCE_TYPES = {".py", ".json", ".html", ".csv", ".yaml", ".yml", ".toml"}
_DEPENDENCIES = (
    "uas-mission-planner",
    "numpy",
    "pandas",
    "networkx",
    "pyarrow",
    "pyogrio",
    "pyproj",
    "rasterio",
    "shapely",
    "ompl",
    "tzdata",
)


def _json(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def _hash(payload):
    return sha256(payload).hexdigest()


def _manifest(raw):
    manifest = json.loads(raw)
    descriptor = {key: value for key, value in manifest.items() if key != "version"}
    if manifest["version"] != signature(descriptor):
        raise ValueError("Artifact manifest checksum mismatch.")
    return manifest


def _members(manifest):
    return {
        **{name: item["sha256"] for name, item in manifest["files"].items()},
        **manifest.get("lineage", {}).get("files", {}),
    }


def _lineage(manifest, read):
    entry = manifest.get("lineage")
    if entry is None:
        return None
    if entry["schema_version"] != 1 or entry["files"].keys() != {RECORD, SOURCE}:
        raise ValueError("Unsupported artifact lineage schema.")
    payload = read(RECORD)
    if _hash(payload) != entry["files"][RECORD]:
        raise ValueError("Artifact provenance checksum mismatch.")
    record = json.loads(payload)
    if (
        record["schema_version"] != 1
        or record["status"] != entry["status"]
        or record["producer"]["snapshot_sha256"] != entry["files"][SOURCE]
    ):
        raise ValueError("Artifact provenance descriptor mismatch.")
    _validate_upstream(record)
    return record


def _validate_upstream(record):
    partial = bool(record["gaps"])
    for item in record["inputs"]:
        if item["kind"] != "bundle":
            continue
        upstream = item["upstream_provenance"]
        if upstream is None:
            if RECORD in item["files"]:
                raise ValueError("A captured upstream provenance record is missing.")
            partial = True
            continue
        if (
            _hash(_json(upstream)) != item["files"][RECORD]
            or upstream["producer"]["snapshot_sha256"] != item["files"][SOURCE]
        ):
            raise ValueError("Upstream provenance checksum mismatch.")
        _validate_upstream(upstream)
        partial |= upstream["status"] != "recorded"
    if record["status"] != ("partial" if partial else "recorded"):
        raise ValueError("Artifact provenance status disagrees with its upstream records.")


def read_manifest(directory):
    """Read the exact manifest bytes once for both verification and attribution."""
    raw = safe_file(directory, "manifest.json").read_bytes()
    return json.loads(raw), _hash(raw)


@dataclass(frozen=True)
class InputEvidence:
    record: dict
    checks: tuple

    def verify(self):
        for path, digest in self.checks:
            if checksum(path) != digest:
                raise ValueError(f"Provenance input changed: {path.name}.")


def file_evidence(role, path, *, expected=None, name=None):
    path = Path(path).resolve()
    digest = checksum(path) if expected is None else expected
    return InputEvidence(
        {"role": role, "kind": "file", "name": name or path.name, "sha256": digest},
        ((path, digest),),
    )


def bundle_evidence(role, directory, manifest, manifest_sha256):
    directory = Path(directory).resolve()
    record = _lineage(manifest, lambda name: safe_file(directory, name).read_bytes())
    if (
        record is not None
        and checksum(safe_file(directory, SOURCE)) != record["producer"]["snapshot_sha256"]
    ):
        raise ValueError("Artifact producer source snapshot checksum mismatch.")
    return InputEvidence(
        {
            "role": role,
            "kind": "bundle",
            "version": manifest["version"],
            "manifest_sha256": manifest_sha256,
            "files": _members(manifest),
            "upstream_provenance": record,
        },
        (
            (safe_file(directory, "manifest.json"), manifest_sha256),
            *((safe_file(directory, name), digest) for name, digest in _members(manifest).items()),
        ),
    )


def _producer_files():
    return {
        path.relative_to(_PACKAGE.parent).as_posix(): path.read_bytes()
        for path in sorted(_PACKAGE.rglob("*"), key=lambda path: path.as_posix())
        if path.suffix in _RESOURCE_TYPES and path.is_file()
    }


def _git(*args):
    try:
        result = subprocess.run(
            ["git", "-C", str(_PACKAGE), *args],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        return result.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _producer():
    files = _producer_files()
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for name, payload in files.items():
            archive.writestr(ZipInfo(name), payload, compress_type=ZIP_DEFLATED)
    snapshot = buffer.getvalue()
    checkout = _git("ls-files", "--error-unmatch", "__init__.py") is not None
    status = _git("status", "--porcelain", "--untracked-files=all", "--", ".") if checkout else None
    dependencies = {}
    for package in _DEPENDENCIES:
        try:
            dependencies[package] = version(package)
        except PackageNotFoundError:
            continue
    return (
        snapshot,
        {
            "snapshot_sha256": _hash(snapshot),
            "snapshot_scope": "uas_planner source and packaged text resources",
            "git_commit": _git("rev-parse", "HEAD") if checkout else None,
            "package_worktree_dirty": None if status is None else bool(status),
            "python": platform.python_version(),
            "platform": platform.platform(),
            "dependencies": dependencies,
        },
        {name: _hash(payload) for name, payload in files.items()},
    )


class ArtifactRun:
    """Save run-specific evidence separately from deterministic bundle content."""

    def __init__(self, directory, entry_point):
        self.directory = Path(directory) / "provenance-runs"
        self.run_id = uuid4().hex
        self.entry_point = entry_point
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.output = None
        self.inputs = []
        self.effective = None
        self.snapshot, self.producer, self.source_hashes = _producer()

    def add(self, *inputs):
        self.inputs.extend(inputs)

    def publish(self, stage, descriptor, *, settings, file_names=None, gaps=()):
        self.effective = settings
        for item in self.inputs:
            item.verify()
        if self.source_hashes != {
            name: _hash(payload) for name, payload in _producer_files().items()
        }:
            raise ValueError("Producer source changed during artifact preparation.")
        gaps = [
            *gaps,
            *(
                f"Upstream producer evidence incomplete: {item.record['role']}"
                for item in self.inputs
                if item.record["kind"] == "bundle"
                and (item.record["upstream_provenance"] or {}).get("status") != "recorded"
            ),
        ]
        status = "partial" if gaps else "recorded"
        payload = _json(
            {
                "schema_version": 1,
                "stage": self.entry_point,
                "status": status,
                "gaps": gaps,
                "producer": self.producer,
                "settings": settings,
                "inputs": [item.record for item in self.inputs],
            }
        )
        (stage / SOURCE).write_bytes(self.snapshot)
        (stage / RECORD).write_bytes(payload)
        files = {RECORD: _hash(payload), SOURCE: self.producer["snapshot_sha256"]}
        artifact = publish_bundle(
            stage,
            {**descriptor, "lineage": {"schema_version": 1, "status": status, "files": files}},
            file_names=file_names,
        )
        path = stage.parent / artifact / "manifest.json"
        verified = verify_artifact(path.parent)
        self.output = {
            "artifact_version": artifact,
            "manifest_sha256": verified["manifest_sha256"],
            "lineage_status": status,
        }
        return artifact

    def finish(self, status, error=None):
        self.directory.mkdir(parents=True, exist_ok=True)
        with atomic_text(self.directory / f"{self.run_id}.json") as stream:
            json.dump(
                {
                    "run_id": self.run_id,
                    "entry_point": self.entry_point,
                    "started_at_utc": self.started_at,
                    "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                    "status": status,
                    "error": None if error is None else str(error),
                    "producer": self.producer,
                    "settings": self.effective,
                    "inputs": [item.record for item in self.inputs],
                    "output": self.output,
                },
                stream,
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
            stream.write("\n")


@contextmanager
def artifact_run(directory, entry_point):
    run = ArtifactRun(directory, entry_point)
    try:
        yield run
    except BaseException as exc:
        run.finish("failed", exc)
        raise
    else:
        run.finish("success")


def _verify(read, digest):
    raw = read("manifest.json")
    manifest = _manifest(raw)
    record = _lineage(manifest, read)
    for name, expected in _members(manifest).items():
        if digest(name) != expected:
            raise ValueError(f"Artifact checksum mismatch: {name}.")
    return {
        "version": manifest["version"],
        "manifest_sha256": _hash(raw),
        "lineage_status": "unverified" if record is None else record["status"],
        "provenance": record,
    }


def verify_artifact(path, *, receipt=None):
    """Verify local bundle bytes and report the recorded upstream chain and gaps."""
    path = Path(path)
    if path.is_dir():
        if receipt is not None:
            raise ValueError("A delivery receipt requires a ZIP artifact.")
        return _verify(
            lambda name: safe_file(path, name).read_bytes(),
            lambda name: checksum(safe_file(path, name)),
        )
    try:
        with ZipFile(path) as archive:
            names = archive.namelist()
            if len(set(names)) != len(names):
                raise ValueError("Artifact ZIP contains duplicate names.")

            def digest(name):
                with archive.open(name) as stream:
                    return file_digest(stream, "sha256").hexdigest()

            verified = _verify(archive.read, digest)
    except BadZipFile as exc:
        raise ValueError("Invalid artifact ZIP.") from exc
    if receipt is not None:
        delivery = json.loads(Path(receipt).read_bytes())
        if (
            delivery["zip_sha256"] != checksum(path)
            or delivery["manifest_sha256"] != verified["manifest_sha256"]
            or delivery["artifact_version"] != verified["version"]
        ):
            raise ValueError("Artifact ZIP delivery receipt mismatch.")
    return verified


def pack_artifact(directory, output):
    """Package verified contents and publish an external delivery receipt."""
    directory, output = Path(directory), Path(output)
    delivery = output.with_name(output.name + ".receipt.json")
    if delivery.exists():
        raise FileExistsError(delivery)
    verified = verify_artifact(directory)
    manifest, _ = read_manifest(directory)
    with output.open("xb") as file:
        try:
            with ZipFile(file, "w", compression=ZIP_DEFLATED) as archive:
                for name in sorted({"manifest.json", *_members(manifest)}):
                    archive.write(safe_file(directory, name), name)
        except BaseException:
            file.close()
            output.unlink()
            raise
    try:
        packed = verify_artifact(output)
        if packed["manifest_sha256"] != verified["manifest_sha256"]:
            raise ValueError("Artifact manifest changed during packaging.")
        receipt = {
            "artifact_version": packed["version"],
            "manifest_sha256": packed["manifest_sha256"],
            "zip_sha256": checksum(output),
        }
        with delivery.open("xb") as stream:
            stream.write(_json(receipt))
    except BaseException:
        output.unlink()
        raise
    return {**receipt, "receipt_path": str(delivery)}
