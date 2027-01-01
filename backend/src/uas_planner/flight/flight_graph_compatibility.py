"""Validate declared missions before reusing a full-horizon flight graph."""

from fractions import Fraction
from hmac import compare_digest

from uas_planner.core.geodata import signature
from uas_planner.flight.flight_interval import interval_contains, mission_interval, utc_instant
from uas_planner.storage.flight_graph_bundle import FULL_HORIZON


def _full_horizon_mission(artifact):
    if artifact.scope != FULL_HORIZON:
        raise ValueError(
            "Prospective search requires a full-horizon graph. Use legacy mode for a search snapshot."
        )
    manifest = artifact.manifest
    if manifest["schema_version"] != 3:
        raise ValueError("Prospective search requires schema 3 interval-bound evidence.")
    return manifest["mission"]


def _departure_assessment(mission, departure):
    instant = utc_instant(departure)
    for entry in mission["assessments"]:
        if utc_instant(entry["required_interval"]["mission_start"]) == instant:
            return entry
    raise ValueError("Departure is outside the graph's declared assessment departures.")


def verify_graph_mission(
    artifact, departure, speed, budget, *, duration_limit_s, expected, acceptance_sha256=None
):
    mission = _full_horizon_mission(artifact)
    if not isinstance(expected, dict) or expected.get("acceptance_schema_version") != 1:
        raise ValueError("Prospective search requires a versioned independent acceptance receipt.")
    if not isinstance(acceptance_sha256, str) or not compare_digest(
        signature(expected), acceptance_sha256
    ):
        raise ValueError("Independent acceptance receipt digest missing or mismatched.")
    assessment = _departure_assessment(mission, departure)
    if utc_instant(expected.get("approved_departure", "")) != utc_instant(departure):
        raise ValueError("Departure is outside the independently approved mission scope.")
    comparisons = {
        "graph_version": artifact.manifest["version"],
        "assessment_identity": mission["assessment_identity"],
        "duration_model": mission["duration_model"],
        "endpoint_ids": mission["endpoint_ids"],
        "endpoints": mission["endpoints"],
        "endpoint_overrides": mission["endpoint_overrides"],
        "planning_mode": mission["planning_mode"],
        "source_identities": mission["source_identities"],
        "restriction_evidence_identity": assessment["restriction_evidence_identity"],
    }
    for key, value in comparisons.items():
        if key not in expected or expected[key] != value:
            raise ValueError(f"Graph mission compatibility mismatch: {key}.")
    coverage = _verify_limits(
        artifact, mission, assessment, departure, speed, budget, duration_limit_s
    )
    return {"verified": True, "acceptance_sha256": acceptance_sha256, **coverage}


def verify_generated_graph_mission(artifact, departure, speed, budget):
    """Verify physical coverage for a graph resolved by the local planning worker."""
    mission = _full_horizon_mission(artifact)
    assessment = _departure_assessment(mission, departure)
    return _verify_limits(artifact, mission, assessment, departure, speed, budget, None)


def _verify_limits(artifact, mission, assessment, departure, speed, budget, duration_limit_s):
    if artifact.manifest["graph_status"] != "ready":
        raise ValueError("The full-horizon graph has no route within its declared mission limits.")
    if mission["duration_model"] != "constant_speed_cruise_only":
        raise ValueError("Unsupported graph duration model.")
    duration = budget / speed
    allowed_duration = Fraction(mission["effective_duration_s"])
    if duration_limit_s is not None:
        limit = Fraction(str(duration_limit_s))
        if not duration <= limit <= allowed_duration:
            raise ValueError(
                "Requested duration limit is incompatible with the distance budget or graph horizon."
            )
    required = mission_interval(
        {
            "mission_start": departure,
            "timezone": assessment["constraint_provenance"]["scenario"].get(
                "timezone", "Europe/Berlin"
            ),
        },
        duration,
    )
    if not interval_contains(assessment["assessed_interval"], required):
        raise ValueError("Graph constraint assessment does not cover the requested arrival.")
    if speed != Fraction(str(mission["speed_m_s"])):
        raise ValueError("Requested cruise speed differs from the assessed graph speed.")
    maximum_distance = mission["maximum_distance_m"]
    if duration > allowed_duration or (
        maximum_distance is not None and budget > Fraction(str(maximum_distance))
    ):
        raise ValueError(
            "Requested physical distance or duration exceeds the graph mission limits."
        )
    return {
        "verified": True,
        "assessment_identity": mission["assessment_identity"],
        "required_interval": required,
        "assessed_interval": assessment["assessed_interval"],
        "restriction_evidence_identity": assessment["restriction_evidence_identity"],
    }
