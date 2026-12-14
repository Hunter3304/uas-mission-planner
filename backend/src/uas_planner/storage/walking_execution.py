"""Measure the producer of a prospective walking-network or A1 run."""

import inspect
import subprocess
import sys
import zlib
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from types import CodeType
from zipfile import BadZipFile, ZipFile

from uas_planner.core.geodata import checksum

_IMPORT_DIGESTS = {}


def remember_source(path):
    """Measure critical project modules as their definitions are loaded."""
    path = Path(path).resolve()
    _IMPORT_DIGESTS[path] = checksum(path)


def callable_bindings(*functions):
    """Snapshot callable identity and current code for a producer's critical bindings."""
    return tuple((function, getattr(function, "__code__", None)) for function in functions)


def git(root, *args):
    return subprocess.check_output(
        ["git", "-C", str(root), *args],
        text=True,
        timeout=10,
    ).strip()


def capture_repository(package, extra, *, required):
    try:
        root = Path(git(package, "rev-parse", "--show-toplevel"))
        commit = git(root, "rev-parse", "HEAD")
        dirty = bool(git(root, "status", "--porcelain", "--untracked-files=all"))
        paths = [root / "backend/uv.lock", root / "backend/pyproject.toml", *map(Path, extra)]
        return root, commit, dirty, {path.resolve(): path.read_bytes() for path in paths}
    except (OSError, subprocess.SubprocessError) as exc:
        if required:
            raise ValueError(
                "Prospective walking provenance requires a Git source checkout."
            ) from exc
        return None


def verify_revision(root, commit):
    if git(root, "rev-parse", "HEAD") != commit:
        raise ValueError("Producer Git revision changed during artifact preparation.")


def nested_code(code):
    yield code
    for value in code.co_consts:
        if isinstance(value, CodeType):
            yield from nested_code(value)


def resident_code(module):
    owner = module.__name__
    for item in tuple(vars(module).values()):
        if getattr(item, "__module__", None) != owner:
            continue
        members = vars(item).values() if inspect.isclass(item) else (item,)
        for member in members:
            if isinstance(member, (classmethod, staticmethod)):
                member = member.__func__
            func = inspect.unwrap(member) if callable(member) else member
            if inspect.isfunction(func) and func.__module__ == owner:
                yield func.__code__


def attest_loaded(files):
    """Check resident project functions against the archived source text."""
    measured = {}
    seen = set()
    for module in tuple(sys.modules.values()):
        name = getattr(module, "__file__", None)
        if not name or not name.endswith(".py"):
            continue
        path = Path(name).resolve()
        if path not in files or (module.__name__, path) in seen:
            continue
        seen.add((module.__name__, path))
        archive_name, raw = files[path]
        digest = sha256(raw).hexdigest()
        if path in _IMPORT_DIGESTS and _IMPORT_DIGESTS[path] != digest:
            raise ValueError(f"Producer source changed after import: {archive_name}")
        candidates = set(nested_code(compile(raw, name, "exec", dont_inherit=True)))
        for code in resident_code(module):
            # Dynamically generated functions have no source location in this file.
            if code.co_filename == name and code not in candidates:
                raise ValueError(
                    f"Loaded producer code differs from captured source: {archive_name}"
                )
        measured[archive_name] = digest
    return dict(sorted(measured.items()))


def native_environment():
    import pyogrio
    import pyproj
    import rasterio
    import shapely

    data = Path(pyproj.datadir.get_data_dir()) / "proj.db"
    return {
        "gdal": pyogrio.__gdal_version_string__,
        "rasterio_gdal": rasterio.__gdal_version__,
        "proj": pyproj.proj_version_str,
        "proj_database_sha256": checksum(data),
        "proj_network_enabled": pyproj.network.is_network_enabled(),
        "geos": shapely.geos_version_string,
        "zlib": zlib.ZLIB_RUNTIME_VERSION,
    }


def verify_execution_snapshot(raw, producer):
    try:
        with ZipFile(BytesIO(raw)) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)):
                raise ValueError("Walking producer snapshot contains duplicate members.")
            expected = {**producer["loaded_modules"], "backend/uv.lock": producer["lock_sha256"]}
            for name, digest in expected.items():
                if sha256(archive.read(name)).hexdigest() != digest:
                    raise ValueError(f"Walking producer snapshot member differs: {name}")
    except (BadZipFile, KeyError) as exc:
        raise ValueError("Walking producer snapshot is invalid or incomplete.") from exc
