"""Capture execution evidence for portable, content-addressed research bundles."""

import json
import platform
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, version
from io import BytesIO
from pathlib import Path
from uuid import uuid4
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.storage.artifacts import publish_bundle
from uas_planner.storage.logbook import atomic_text
from uas_planner.storage.walking_execution import (
    attest_loaded,
    capture_repository,
    native_environment,
    verify_execution_snapshot,
    verify_revision,
)
from uas_planner.storage.walking_lineage import validate_contract

RECORD = "provenance.json"
SOURCE = "producer-source.zip"
_PACKAGE = Path(__file__).resolve().parents[1]
_RESOURCE_TYPES = {".py", ".json", ".html", ".csv", ".yaml", ".yml", ".toml"}
_DEPENDENCIES = (
    "uas-mission-planner",
    "geopandas",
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


def verified_manifest_bytes(raw):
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


def _verify_inventory(manifest, names):
    if manifest.get("contract") and set(names) != {"manifest.json", *_members(manifest)}:
        raise ValueError("Walking artifact member inventory differs from its manifest.")


def _lineage(manifest, read):
    entry = manifest.get("lineage")
    if entry is None:
        validate_contract(manifest, None, verified_manifest_bytes)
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
    validate_contract(manifest, record, verified_manifest_bytes)
    return record


def _validate_upstream(record):
    partial = bool(record["gaps"])
    for item in record["inputs"]:
        if item["kind"] != "bundle":
            continue
        upstream = item["upstream_provenance"]
        exact = item.get("manifest_json")
        if exact is not None:
            raw = exact.encode()
            manifest = verified_manifest_bytes(raw)
            if (
                _hash(raw) != item["manifest_sha256"]
                or manifest["version"] != item["version"]
                or _members(manifest) != item["files"]
                or bool(manifest.get("lineage")) != (upstream is not None)
                or (upstream is not None and manifest["lineage"]["status"] != upstream["status"])
            ):
                raise ValueError("Upstream manifest identity or inventory mismatch.")
            validate_contract(manifest, upstream, verified_manifest_bytes)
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


def bundle_evidence(role, directory, manifest, manifest_sha256, *, exact=False):
    directory = Path(directory).resolve()
    _verify_inventory(manifest, (member.name for member in directory.iterdir()))
    record = _lineage(manifest, lambda name: safe_file(directory, name).read_bytes())
    if (
        record is not None
        and checksum(safe_file(directory, SOURCE)) != record["producer"]["snapshot_sha256"]
    ):
        raise ValueError("Artifact producer source snapshot checksum mismatch.")
    raw_manifest = {}
    if exact:
        if record and record["producer"].get("loaded_modules"):
            verify_execution_snapshot(safe_file(directory, SOURCE).read_bytes(), record["producer"])
        raw = safe_file(directory, "manifest.json").read_bytes()
        if _hash(raw) != manifest_sha256 or verified_manifest_bytes(raw) != manifest:
            raise ValueError("Upstream manifest changed while capturing its identity.")
        raw_manifest["manifest_json"] = raw.decode()
        for name, receipt in manifest["files"].items():
            if safe_file(directory, name).stat().st_size != receipt["bytes"]:
                raise ValueError(f"Artifact byte count mismatch: {name}.")
    return InputEvidence(
        {
            **raw_manifest,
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


def _producer(extra=None):
    files = _producer_files()
    if extra is not None:
        root, _, _, paths = extra
        files.update({path.relative_to(root).as_posix(): data for path, data in paths.items()})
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

    def __init__(self, directory, entry_point, *, contract=None, command=(), source_paths=()):
        self.directory = Path(directory) / "provenance-runs"
        self.run_id = uuid4().hex
        self.entry_point = entry_point
        self.started_at = datetime.now(timezone.utc).isoformat()
        self.output = None
        self.inputs = []
        self.effective = None
        self.contract = contract
        self.extra_sources = (
            capture_repository(_PACKAGE, source_paths, required=bool(contract))
            if contract or command
            else None
        )
        self.execution = {"argv": list(command)} if self.extra_sources is not None else {}
        self.snapshot, self.producer, self.source_hashes = _producer(self.extra_sources)

    def add(self, *inputs):
        self.inputs.extend(inputs)

    def publish(self, stage, descriptor, *, settings, file_names=None, gaps=(), validation=None):
        self.effective = settings
        for item in self.inputs:
            item.verify()
        files = {
            _PACKAGE.parent / name: (name, payload) for name, payload in _producer_files().items()
        }
        if self.extra_sources is not None:
            root, commit, dirty, paths = self.extra_sources
            verify_revision(root, commit)
            files.update(
                {path: (path.relative_to(root).as_posix(), path.read_bytes()) for path in paths}
            )
            self.producer.update(
                git_commit=commit,
                worktree_dirty=dirty,
                snapshot_scope="package sources, participating experiment scripts and backend lock/configuration",
                lock_sha256=self.source_hashes["backend/uv.lock"],
                python_executable_sha256=checksum(Path(sys.executable)),
                native=native_environment(),
                loaded_modules=attest_loaded(files),
            )
        if self.source_hashes != {name: _hash(payload) for name, payload in files.values()}:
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
        record = {
            "schema_version": 1,
            "stage": self.entry_point,
            "status": status,
            "gaps": gaps,
            "producer": self.producer,
            "settings": settings,
            "inputs": [item.record for item in self.inputs],
        }
        if self.execution:
            record["execution"] = self.execution
        if self.contract:
            record.update(contract=self.contract, validation=validation)
            descriptor = {**descriptor, "contract": self.contract}
            (stage / "validation.json").write_bytes(_json(validation))
        if self.extra_sources is not None:
            verify_execution_snapshot(self.snapshot, self.producer)
        payload = _json(record)
        (stage / SOURCE).write_bytes(self.snapshot)
        (stage / RECORD).write_bytes(payload)
        files = {RECORD: _hash(payload), SOURCE: self.producer["snapshot_sha256"]}
        artifact = publish_bundle(
            stage,
            {**descriptor, "lineage": {"schema_version": 1, "status": status, "files": files}},
            file_names=file_names,
            validate=lambda manifest: _lineage(manifest, lambda name: (stage / name).read_bytes()),
        )
        path = stage.parent / artifact / "manifest.json"
        verified = verify_artifact(path.parent)
        self.output = {
            "artifact_version": artifact,
            "manifest_sha256": verified["manifest_sha256"],
            "lineage_status": status,
        }
        return artifact

    def _execution_receipt(self):
        output_root = self.directory.parent
        if self.entry_point in {"study-pedestrian-candidates", "study-pedestrian-demand"}:
            output_root = output_root.parent
        arguments = {
            "<output-root>": str(output_root),
        }
        for item in self.inputs:
            path = item.checks[0][0]
            role = item.record["role"]
            if role in {"study", "H", "walking_network"}:
                label = {
                    "study": "<study-directory>",
                    "H": "<H-bundle>",
                    "walking_network": "<network-bundle>",
                }[role]
                arguments[label] = str(path.parent)
            elif role == "municipal_boundaries":
                arguments["<municipal-boundaries>"] = str(path)
            elif role in {"sae", "walking_rates"}:
                arguments["<walking-rate-source>"] = str(path)
        return {
            **self.execution,
            "resolved_argv": [
                sys.executable,
                *(arguments.get(token, token) for token in self.execution["argv"][1:]),
            ],
            "cwd": str(Path.cwd()),
            "input_paths": [[str(path) for path, _ in item.checks] for item in self.inputs],
            "output_root": str(output_root),
            "environment_overrides": (
                {"UAS_DATA_DIR": str(output_root)}
                if self.entry_point == "study-pedestrian-demand"
                else {}
            ),
        }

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
                    **({"execution": self._execution_receipt()} if self.execution else {}),
                },
                stream,
                indent=2,
                sort_keys=True,
                allow_nan=False,
            )
            stream.write("\n")


@contextmanager
def artifact_run(directory, entry_point, **options):
    run = ArtifactRun(directory, entry_point, **options)
    try:
        yield run
    except BaseException as exc:
        run.finish("failed", exc)
        raise
    else:
        run.finish("success")


def measure_payload(stream):
    digest = sha256()
    size = 0
    with stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _verify(read, open_payload, names):
    raw = read("manifest.json")
    manifest = verified_manifest_bytes(raw)
    _verify_inventory(manifest, names)
    record = _lineage(manifest, read)
    for name, expected in _members(manifest).items():
        digest, size = measure_payload(open_payload(name))
        if digest != expected:
            raise ValueError(f"Artifact checksum mismatch: {name}.")
        if name in manifest["files"] and size != manifest["files"][name]["bytes"]:
            raise ValueError(f"Artifact byte count mismatch: {name}.")
    if record and record["producer"].get("loaded_modules"):
        verify_execution_snapshot(read(SOURCE), record["producer"])
    return {
        "version": manifest["version"],
        "manifest_sha256": _hash(raw),
        "lineage_status": "unverified" if record is None else record["status"],
        "provenance": record,
        **(
            {
                "verification": {
                    "byte_integrity": "verified",
                    "required_lineage": "verified",
                    "producer_attribution": "recorded",
                    "numerical_reproducibility": "not_tested",
                    "bitwise_reproducibility": "not_tested",
                }
            }
            if manifest.get("contract")
            else {}
        ),
    }


def verify_artifact(path, *, receipt=None):
    """Verify local bundle bytes and report the recorded upstream chain and gaps."""
    path = Path(path)
    if path.is_dir():
        if receipt is not None:
            raise ValueError("A delivery receipt requires a ZIP artifact.")
        return _verify(
            lambda name: safe_file(path, name).read_bytes(),
            lambda name: safe_file(path, name).open("rb"),
            (member.name for member in path.iterdir()),
        )
    try:
        with ZipFile(path) as archive:
            names = archive.namelist()
            if len(set(names)) != len(names):
                raise ValueError("Artifact ZIP contains duplicate names.")

            verified = _verify(archive.read, archive.open, names)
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
