"""Read schema-v1 walking time profiles and resolve them against D paths."""

import csv
import json
from collections import defaultdict
from dataclasses import dataclass
from hashlib import sha256
from io import StringIO
from math import ceil, floor, fsum, isclose, isfinite
from pathlib import Path
from sys import float_info

from uas_planner.core.geodata import safe_file
from uas_planner.pedestrian.exposure.mit import DAY_MINUTES, WINDOWS, mean_interval_overlap
from uas_planner.pedestrian.exposure.profiles import WindowProfile

_FILES = (
    "profiles.csv",
    "profile_rules.json",
    "expected_minutes_reference.csv",
    "resolver_test_cases.csv",
)
_COLUMNS = ("profile_id", "start_lower_min", "start_upper_min", "duration_min", "probability")


@dataclass(frozen=True)
class ProfileRule:
    profile_id: str
    lower: float
    upper: float | None


@dataclass(frozen=True)
class TemporalProfilePackage:
    model: str
    profiles: dict[str, WindowProfile]
    rules: tuple[ProfileRule, ...]
    receipt: dict

    def profile_id_for(self, path_length_m=None):
        if self.model in {"E0", "E1"}:
            return self.rules[0].profile_id
        if not _nonnegative(path_length_m):
            raise ValueError("E2 requires a finite, nonnegative path_length_m in metres.")
        matches = [
            rule.profile_id
            for rule in self.rules
            if rule.lower <= path_length_m and (rule.upper is None or path_length_m < rule.upper)
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected one profile rule for path_length_m={path_length_m}.")
        return matches[0]


def _nonnegative(value):
    return type(value) in (float, int) and 0 <= value <= float_info.max


def _json_object(content, filename):
    def unique_fields(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError(f"Duplicate JSON field in {filename}.")
        return result

    value = json.loads(content, object_pairs_hook=unique_fields)
    if not isinstance(value, dict):
        raise ValueError(f"{filename} must contain a JSON object.")
    return value


def _profile_rows(content):
    reader = csv.DictReader(StringIO(content.decode("utf-8-sig"), newline=""), strict=True)
    rows = defaultdict(dict)
    try:
        columns = reader.fieldnames or []
        if len(columns) != len(_COLUMNS) or set(columns) != set(_COLUMNS):
            raise ValueError(f"profiles.csv requires columns {', '.join(_COLUMNS)}.")
        for row in reader:
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Invalid columns in profiles.csv row {reader.line_num}.")
            profile_id = row["profile_id"].strip()
            try:
                start, end, duration, probability = (float(row[key]) for key in _COLUMNS[1:])
            except ValueError as exc:
                raise ValueError(f"Invalid number in profiles.csv row {reader.line_num}.") from exc
            if (
                not profile_id
                or not all(isfinite(x) for x in (start, end, duration, probability))
                or not 0 <= start < DAY_MINUTES
                or not start < end <= start + DAY_MINUTES
                or not 0 <= duration < DAY_MINUTES
                or not 0 <= probability <= 1
            ):
                raise ValueError(f"Invalid profile values in profiles.csv row {reader.line_num}.")
            key = (start, end, duration)
            if key in rows[profile_id]:
                raise ValueError(f"Duplicate profile row at profiles.csv line {reader.line_num}.")
            rows[profile_id][key] = probability
    except csv.Error as exc:
        raise ValueError(f"Invalid profiles.csv near line {reader.line_num}: {exc}.") from exc
    if not rows:
        raise ValueError("profiles.csv must contain at least one profile.")
    return rows


def _check_start_intervals(profile_id, rows):
    # Keep copies when different source intervals share the same periodic piece.
    pieces = [
        piece
        for start, end in {(start, end) for start, end, _ in rows}
        for piece in ((start, min(end, DAY_MINUTES)), (0, end - DAY_MINUTES))
        if piece[0] < piece[1]
    ]
    previous_end = 0
    for start, end in sorted(pieces):
        if start < previous_end:
            raise ValueError(f"Overlapping departure intervals for profile {profile_id}.")
        previous_end = end


def _periodic_windows(lower, upper, start, end):
    first = floor((start - upper) / DAY_MINUTES) + 1
    stop = ceil((end - lower) / DAY_MINUTES)
    for day in range(first, stop):
        yield lower + day * DAY_MINUTES, upper + day * DAY_MINUTES


def _window_profile(profile_id, rows):
    _check_start_intervals(profile_id, rows)
    if not isclose(fsum(rows.values()), 1, rel_tol=0, abs_tol=1e-10):
        raise ValueError(f"Probability mass for profile {profile_id} must sum to one.")
    starts, minutes = {}, {}
    for key, (lower, upper) in WINDOWS.items():
        starts[key] = 100 * fsum(
            probability * max(0.0, min(end, hi) - max(start, lo)) / (end - start)
            for (start, end, _), probability in rows.items()
            for lo, hi in _periodic_windows(lower, upper, start, end)
        )
        minutes[key] = fsum(
            probability * mean_interval_overlap(start, end, duration, lo, hi)
            for (start, end, duration), probability in rows.items()
            for lo, hi in _periodic_windows(lower, upper, start, end + duration)
        )
    mean = fsum(duration * probability for (_, _, duration), probability in rows.items())
    if not isclose(fsum(minutes.values()), mean, rel_tol=1e-10, abs_tol=1e-9):
        raise ValueError(f"Window minutes for profile {profile_id} do not match its mean duration.")
    return WindowProfile(starts, minutes)


def _profile_rules(content, profiles, model):
    config = _json_object(content, "profile_rules.json")
    rules = config.get("rules")
    if (
        config.get("schema_version") != 1
        or config.get("match_policy") != "exactly_one"
        or not isinstance(rules, list)
        or not rules
    ):
        raise ValueError("Expected schema-v1 profile rules with match_policy=exactly_one.")
    resolved = []
    for rule in rules:
        if not isinstance(rule, dict) or set(rule) != {"profile_id", "conditions"}:
            raise ValueError("Each profile rule needs a profile_id and conditions.")
        profile_id = rule["profile_id"]
        conditions = rule["conditions"]
        if not isinstance(profile_id, str) or profile_id not in profiles:
            raise ValueError(f"Profile rule references an unknown profile_id: {profile_id!r}.")
        if model in {"E0", "E1"}:
            if len(rules) != 1 or len(profiles) != 1 or conditions != {}:
                raise ValueError(f"{model} requires a single unconditional profile.")
            return (ProfileRule(profile_id, 0, None),)
        if not isinstance(conditions, dict) or set(conditions) != {"path_length_m"}:
            raise ValueError("E2 rules require conditions on path_length_m.")
        bounds = conditions["path_length_m"]
        if not isinstance(bounds, dict) or not bounds or bounds.keys() - {"gte", "lt"}:
            raise ValueError("Expected gte and/or lt operators on path_length_m.")
        lower, upper = bounds.get("gte", 0), bounds.get("lt")
        if not _nonnegative(lower) or (
            upper is not None and (not _nonnegative(upper) or upper <= lower)
        ):
            raise ValueError(f"Invalid length bounds for profile rule {profile_id}.")
        resolved.append(ProfileRule(profile_id, lower, upper))
    resolved.sort(key=lambda rule: rule.lower)
    for first, second in zip(resolved, resolved[1:]):
        if first.upper is None or second.lower < first.upper:
            raise ValueError("Overlapping E2 path_length_m rules.")
    return tuple(resolved)


def load_profile_package(directory, *, model):
    """Verify the supplied package and integrate each profile once."""
    directory = Path(directory).resolve()
    manifest_bytes = safe_file(directory, "manifest.json").read_bytes()
    manifest = _json_object(manifest_bytes, "manifest.json")
    version = manifest.get("profile_version")
    if manifest.get("schema_version") != 1 or not isinstance(version, str) or not version.strip():
        raise ValueError("Expected a schema-v1 manifest with a profile version.")
    if manifest.get("model") != model:
        raise ValueError(f"Profile package model {manifest.get('model')!r} does not match {model}.")
    if (
        manifest.get("timezone") != "Europe/Berlin"
        or manifest.get("day_minutes") != DAY_MINUTES
        or manifest.get("duration_unit") != "min"
        or manifest.get("distance_unit") != "m"
        or manifest.get("probability_unit") != "mass in [0,1] per profile"
        or manifest.get("output_windows") != {key: list(bounds) for key, bounds in WINDOWS.items()}
    ):
        raise ValueError("Unsupported profile package units, timezone or output windows.")
    if (
        manifest.get("timezone") != "Europe/Berlin"
        or manifest.get("day_minutes") != DAY_MINUTES
        or manifest.get("duration_unit") != "min"
        or manifest.get("distance_unit") != "m"
        or manifest.get("output_windows") != {key: list(window) for key, window in WINDOWS.items()}
    ):
        raise ValueError("Unsupported profile package clock, units or output windows.")
    files = manifest.get("files")
    if not isinstance(files, dict) or set(files) != set(_FILES):
        raise ValueError("Profile package manifest must list the four schema-v1 input files.")
    data = {}
    hashes = {}
    for name in _FILES:
        content = safe_file(directory, name).read_bytes()
        digest = sha256(content).hexdigest()
        receipt = files[name]
        if not isinstance(receipt, dict) or receipt.get("sha256") != digest:
            raise ValueError(f"Profile package checksum mismatch: {name}.")
        data[name] = content
        hashes[name] = digest
    profiles = {
        profile_id: _window_profile(profile_id, rows)
        for profile_id, rows in _profile_rows(data["profiles.csv"]).items()
    }
    return TemporalProfilePackage(
        model,
        profiles,
        _profile_rules(data["profile_rules.json"], profiles, model),
        {
            "type": "temporal-profile-package",
            "schema_version": 1,
            "profile_version": version,
            "manifest_sha256": sha256(manifest_bytes).hexdigest(),
            "file_sha256": hashes,
        },
    )
