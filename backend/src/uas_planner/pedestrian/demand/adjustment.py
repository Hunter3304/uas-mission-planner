"""Adjust known daily walking departures before assigning them to network origins."""

import json
from dataclasses import dataclass
from math import isfinite
from typing import Protocol

from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)


class DemandAdjustment(Protocol):
    def adjust(self, cell_id: str, municipality_id: str, daily_trips: float) -> float:
        """Return daily walking trips for one known cell and municipality share."""
        ...

    def configuration(self) -> dict[str, object]:
        """Describe the full adjustment with a type, integer version and JSON inputs."""
        ...


@dataclass(frozen=True)
class ScaledDemand:
    factor: float = 1.0

    def __post_init__(self):
        if isinstance(self.factor, bool) or not isfinite(self.factor) or self.factor <= 0:
            raise ValueError("Walking demand factor must be finite and strictly positive.")

    def adjust(self, cell_id: str, municipality_id: str, daily_trips: float) -> float:
        corrected = daily_trips * self.factor
        if daily_trips > 0 and corrected == 0:
            raise ValueError("Walking demand factor is too small to preserve positive demand.")
        return corrected

    def configuration(self) -> dict[str, object]:
        return {"type": "scale", "version": 1, "factor": float(self.factor)}


def adjustment_configuration(adjustment: DemandAdjustment) -> dict[str, object]:
    """Validate and snapshot the configuration before model preparation."""
    value = adjustment.configuration()
    if not isinstance(value, dict):
        raise ValueError("Demand adjustment configuration must be a JSON object.")
    kind, version = value.get("type"), value.get("version")
    if not isinstance(kind, str) or not kind.strip() or type(version) is not int or version < 1:
        raise ValueError(
            "Demand adjustment configuration needs a type and positive integer version."
        )
    try:
        return json.loads(json.dumps(value, allow_nan=False, sort_keys=True))
    except (TypeError, ValueError) as exc:
        raise ValueError("Demand adjustment configuration must use finite JSON values.") from exc
