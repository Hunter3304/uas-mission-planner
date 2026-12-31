"""Time profiles and time-window accounting for pedestrian exposure."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from math import ceil, fsum, isclose, isfinite
from typing import Protocol

from uas_planner.pedestrian.exposure.mit import (
    DAY_MINUTES,
    DURATION_WEIGHTED_BASE,
    START_WEIGHTED_BASE,
    TAIL_SENSITIVITY_MINUTES,
    WINDOWS,
    expected_minutes,
    source_metadata,
    window_metadata,
)


@dataclass(frozen=True)
class WindowProfile:
    start_percentages: dict[str, float]
    walking_minutes: dict[str, float]

    def __post_init__(self):
        for values in (self.start_percentages, self.walking_minutes):
            if values.keys() != WINDOWS.keys() or any(
                not isfinite(value) or value < 0 for value in values.values()
            ):
                raise ValueError(
                    "A walking profile needs finite, nonnegative values for every window."
                )
        if not isclose(fsum(self.start_percentages.values()), 100):
            raise ValueError("Walking departure percentages must sum to 100.")
        if not isfinite(fsum(self.walking_minutes.values())):
            raise ValueError("Expected walking minutes must be finite.")


class WalkingTimeProfile(Protocol):
    def profile_for(
        self, *, origin_id: str | None = None, destination_id: str | None = None
    ) -> WindowProfile:
        """Return window shares and minutes per trip for the given context."""
        ...

    def configuration(self) -> dict:
        """Describe the profile and input versions for reproducibility."""
        ...


@dataclass(frozen=True)
class MiTTimeProfile:
    def profile_for(self, *, origin_id=None, destination_id=None):
        return WindowProfile(source_metadata()["start_percentages"], expected_minutes())

    def configuration(self):
        return {"type": "mit-independent", "version": 1, "source": source_metadata()}


@dataclass(frozen=True)
class JointDensityTimeProfile:
    """Approximate a normalized local-clock departure and duration density."""

    pdf: Callable[[float, float], float]
    source_id: str
    max_duration_minutes: float
    step_minutes: float = 5.0
    parameters: dict = field(default_factory=dict)

    def configuration(self):
        return {
            "type": "joint-density",
            "version": 1,
            "source_id": self.source_id,
            "parameters": self.parameters,
            "max_duration_minutes": self.max_duration_minutes,
            "step_minutes": self.step_minutes,
            "integration": "midpoint",
        }

    def profile_for(self, *, origin_id=None, destination_id=None):
        if not self.source_id.strip():
            raise ValueError("Supply the source or version of the joint density.")
        if not 0 < self.max_duration_minutes <= DAY_MINUTES:
            raise ValueError("Maximum walking duration must be in (0, 1440] minutes.")
        if not isfinite(self.step_minutes) or self.step_minutes <= 0:
            raise ValueError("Joint density integration step must be positive and finite.")
        starts = dict.fromkeys(WINDOWS, 0.0)
        walking = dict.fromkeys(WINDOWS, 0.0)
        mean_duration = 0.0
        durations = list(_midpoints(0, self.max_duration_minutes, self.step_minutes))
        for key, (lower, upper) in WINDOWS.items():
            intervals = [(lower, min(upper, DAY_MINUTES))]
            if upper > DAY_MINUTES:
                intervals.append((0, upper - DAY_MINUTES))
            for start_lo, start_hi in intervals:
                for start, start_width in _midpoints(start_lo, start_hi, self.step_minutes):
                    for duration, duration_width in durations:
                        density = self.pdf(start, duration)
                        if not isfinite(density) or density < 0:
                            raise ValueError(
                                "The joint walking density must be finite and nonnegative."
                            )
                        mass = density * start_width * duration_width
                        starts[key] += mass
                        mean_duration += mass * duration
                        if mass:
                            end = start + duration
                            for window, (lo, hi) in WINDOWS.items():
                                walking[window] += mass * fsum(
                                    max(0.0, min(end, hi + shift) - max(start, lo + shift))
                                    for shift in (-DAY_MINUTES, 0, DAY_MINUTES)
                                )
        total = fsum(starts.values())
        if not isclose(total, 1.0, abs_tol=0.005):
            raise ValueError(f"Integrated joint density must be close to one (got {total:.8g}).")
        if not isclose(fsum(walking.values()), mean_duration):
            raise ValueError("Joint profile window minutes do not reconcile to walking duration.")
        return WindowProfile(
            {key: value * 100 / total for key, value in starts.items()},
            {key: value / total for key, value in walking.items()},
        )


def _midpoints(lower, upper, step):
    count = ceil((upper - lower) / step)
    width = (upper - lower) / count
    return ((lower + (i + 0.5) * width, width) for i in range(count))


def profile_configuration(profile):
    value = profile.configuration()
    if not isinstance(value, dict):
        raise ValueError("Walking profile configuration must be a JSON object.")
    try:
        return json.loads(json.dumps(value, sort_keys=True, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ValueError("Walking profile configuration must use finite JSON values.") from exc


def exposure_windows(outdoor, ledger, profile):
    windows = {}
    for key in WINDOWS:
        minutes = profile.walking_minutes[key]
        window = window_metadata(key)
        scale = minutes / window["minutes"]
        windows[key] = {
            **window,
            "mean_people": [None if value is None else value * scale for value in outdoor],
            "expected_daily_walking_departures": (
                ledger["budget"] * profile.start_percentages[key] / 100
            ),
            "mean_outdoor_people_in_region": ledger["outdoor_in_region"] * scale,
            "ledger": {category: budget * minutes for category, budget in ledger.items()},
        }
    return windows


def distance_decay_sensitivity(outdoor, alternate, windows, base_minutes, alternate_decay_m):
    alt_outdoor, alt_ledger = alternate
    return {
        "alternate_m": alternate_decay_m,
        "outdoor_mean_people_by_window": {
            key: alt_ledger["outdoor_in_region"] * minutes / windows[key]["minutes"]
            for key, minutes in base_minutes.items()
        },
        "total_absolute_change_in_cell_departure_equivalents": fsum(
            abs(first - second)
            for first, second in zip(outdoor, alt_outdoor, strict=True)
            if first is not None and second is not None
        ),
    }


def mit_timing_sensitivity(spatial_ledger, windows):
    return {
        "open_duration_bin": [
            {
                "minutes": tail,
                "mean_trip_minutes": fsum(alternate.values()),
                "outdoor_mean_people_by_window": {
                    key: spatial_ledger["outdoor_in_region"] * mins / windows[key]["minutes"]
                    for key, mins in alternate.items()
                },
            }
            for tail in TAIL_SENSITIVITY_MINUTES
            for alternate in (expected_minutes(tail),)
        ],
        "start_record_availability": {
            "factor": START_WEIGHTED_BASE / DURATION_WEIGHTED_BASE,
            "basis": "Start-table weighted bases relative to duration table, a sensitivity check for time-record coverage only",
            "outdoor_mean_people_by_window": {
                key: window["mean_outdoor_people_in_region"]
                * START_WEIGHTED_BASE
                / DURATION_WEIGHTED_BASE
                for key, window in windows.items()
            },
        },
    }
