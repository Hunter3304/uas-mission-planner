"""Versioned flight artifact storage, with byte verification before decoding."""

import json
from dataclasses import asdict, dataclass
from fractions import Fraction
from hashlib import sha256
from math import hypot, isclose
from pathlib import Path

from uas_planner.core.geodata import safe_file, signature, write_json
from uas_planner.flight.flight_graph import FlightEdge, FlightGraph, edge_id
from uas_planner.flight.flight_interval import (
    admissible_duration,
    interval_contains,
    measured_route_length,
    mission_interval,
    route_evaluation_identity,
    route_interval,
    utc_instant,
)
from uas_planner.flight.full_horizon_graph import evaluation_identity, restriction_evidence_identity
from uas_planner.storage.artifacts import publish_bundle, staging_directory
from uas_planner.storage.logbook import code_version

COLLECTION = "flight-assessments"
FULL_HORIZON = "fixed_graph_full_horizon"
SEARCH_SNAPSHOT = "search_snapshot"
COMPLETE_ROUTE = "complete_route"
LEGACY_ROUTE_RECORD = "legacy_route_record"


@dataclass(frozen=True)
class FlightArtifact:
    manifest: dict
    payloads: dict[str, bytes]
    scope: str
    receipt: dict | None


def _check_graph(metadata, receipt):
    mission = metadata["mission"]
    model_id = mission["assessment_identity"]
    if model_id != signature(
        {key: value for key, value in mission.items() if key != "assessment_identity"}
    ):
        raise ValueError("Invalid graph assessment identity.")
    if mission["assessment_scope"] != FULL_HORIZON or not metadata["implementation"]:
        raise ValueError("Missing full-horizon graph implementation and scope.")
    if not all(
        mission["source_identities"].get(key)
        for key in (
            "study_signature",
            "study_manifest_sha256",
            "terrain_signature",
            "restrictions_rules_version",
        )
    ):
        raise ValueError("Incomplete graph source identities.")
    duration = admissible_duration(
        mission,
        maximum_distance_m=mission["maximum_distance_m"],
        maximum_duration_s=mission["maximum_duration_s"],
    )
    if duration != Fraction(mission["effective_duration_s"]) or not 0 < duration <= 86400:
        raise ValueError("Inconsistent admissible mission duration.")
    assessments = mission["assessments"]
    seen = set()
    for assessment in assessments:
        required, assessed = assessment["required_interval"], assessment["assessed_interval"]
        departure = utc_instant(required["mission_start"])
        if departure in seen or not interval_contains(assessed, required):
            raise ValueError("Duplicate or insufficient full-horizon interval assessment.")
        seen.add(departure)
        if assessment["planning_mode"] != mission["planning_mode"]:
            raise ValueError("Inconsistent constraint assessment policy.")
        evidence = assessment["constraint_provenance"]
        if assessment["restriction_evidence_identity"] != restriction_evidence_identity(
            evidence
        ) or any(
            evidence.get(key) != mission["source_identities"][key]
            for key in ("study_signature", "terrain_signature", "restrictions_rules_version")
        ):
            raise ValueError("Inconsistent assessment source or restriction evidence.")
        scenario = evidence["scenario"]
        if (
            not interval_contains(scenario, assessed)
            or scenario["speed_m_s"] != mission["speed_m_s"]
            or required
            != mission_interval({**scenario, "mission_start": required["mission_start"]}, duration)
        ):
            raise ValueError("Recorded constraint scenario does not match the required assessment.")
    if not seen:
        raise ValueError("A full-horizon graph needs at least one assessed departure.")

    candidates = receipt["candidates"]
    nodes, edges = receipt["node_assessments"], receipt["edge_assessments"]
    n = len(assessments)
    if (
        set(nodes) != set(candidates["coordinates"])
        or set(nodes) != set(candidates["positions"])
        or set(edges) != set(candidates["edges"])
        or set(edges) != set(candidates["required_nodes"])
        or any(len(reports) != n for reports in nodes.values())
        or any(
            candidates["coordinates"].get(key) != value
            for key, value in mission["endpoints"].items()
        )
    ):
        raise ValueError("Graph candidate and assessment inventories do not reconcile.")
    eligible = {
        node: all(report["state"] == "permitted" for report in reports)
        for node, reports in nodes.items()
    }
    for key, edge in candidates["edges"].items():
        required = candidates["required_nodes"][key]
        report = edges[key]
        withheld = [node for node in required if not eligible.get(node, False)]
        a, b = edge["tail"], edge["head"]
        if a not in nodes or b not in nodes:
            raise ValueError("Candidate edge refers to a missing node.")
        displacement = hypot(
            *(
                x - y
                for x, y in zip(candidates["positions"][a], candidates["positions"][b], strict=True)
            )
        )
        if (
            not isclose(edge["length_m"], displacement, rel_tol=1e-12, abs_tol=1e-9)
            or not isclose(
                edge["nominal_duration_s"],
                displacement / mission["speed_m_s"],
                rel_tol=1e-12,
                abs_tol=1e-9,
            )
            or key != edge_id(edge["tail"], edge["head"])
            or list(required[:2]) != [edge["tail"], edge["head"]]
            or len(report["motion_by_interval"]) != n
            or list(report["ineligible_required_nodes"]) != withheld
            or report["eligible"]
            != (
                not withheld
                and all(item["state"] == "permitted" for item in report["motion_by_interval"])
            )
        ):
            raise ValueError("Graph physical eligibility evidence does not reconcile.")

    if metadata["schema_version"] == 3:
        bindings = receipt.get("evaluation_bindings", ())
        if len(bindings) != n or any(
            bindings[i]
            != evaluation_identity(
                candidates,
                assessment,
                mission["source_identities"],
                {key: reports[i] for key, reports in nodes.items()},
                {key: report["motion_by_interval"][i] for key, report in edges.items()},
            )
            for i, assessment in enumerate(assessments)
        ):
            raise ValueError("Graph evaluation evidence does not bind the declared horizon.")

    exposure = receipt["exposure"]
    if exposure is not None:
        physical = {key for key, report in edges.items() if report["eligible"]}
        scorers = exposure["scorer_provenance"]
        if not scorers or any(
            not scorer.get("artifact_version")
            or scorer.get("study_sha256") != mission["source_identities"]["study_manifest_sha256"]
            or not (scorer.get("window") or {}).get("id")
            for scorer in scorers.values()
        ):
            raise ValueError("Graph exposure screening must identify a saved E bundle and window.")
        physical_nodes = {node for node, allowed in eligible.items() if allowed} | {"start", "end"}
        physical_signature = signature(
            {
                "positions": {
                    key: value
                    for key, value in candidates["positions"].items()
                    if key in physical_nodes
                },
                "coordinates": {
                    key: value
                    for key, value in candidates["coordinates"].items()
                    if key in physical_nodes
                },
                "edges": [edge for key, edge in candidates["edges"].items() if key in physical],
                "crs": metadata["node_crs"],
                "source": "start",
                "target": "end",
            }
        )
        if (
            set(exposure["edge_assessments"]) != physical
            or exposure["graph_identity"] != physical_signature
        ):
            raise ValueError("Graph exposure screening does not match the physical edges.")
        for decision in exposure["edge_assessments"].values():
            reports = decision["by_scorer"]
            if set(reports) != set(scorers) or decision["optimization_eligible"] != all(
                report["geometric_support"] == "complete"
                and report["values_available_on_support"] is True
                and report["assessment"] == "assessed"
                for report in reports.values()
            ):
                raise ValueError("Graph optimization eligibility does not reconcile.")


def _check_route(result, *, version=3):
    timing = result["timing"]
    scenario = result["provenance"]["scenario"]
    length = measured_route_length(result["geometry"])
    if not isclose(length, result["length_m"], rel_tol=1e-7, abs_tol=1e-6):
        raise ValueError("Complete-route geometry, length or mission endpoints do not reconcile.")
    if version == 3:
        evidence = result.get("route_evaluation") or {}
        if (
            evidence.get("geometry_crs") != "EPSG:4326"
            or evidence.get("metric_crs") != "EPSG:25832"
            or (evidence.get("report") or {}).get("state") != "permitted"
        ):
            raise ValueError("Missing complete-route constraint evaluation evidence.")
        geometry = result["geometry"]["coordinates"]
        mission = result["mission"]
        endpoints = {**result["catalog_endpoints"], **result["endpoint_overrides"]}
        if (
            endpoints != {"start": result["start"], "end": result["end"]}
            or geometry[0] != result["start"]
            or geometry[-1] != result["end"]
            or not mission["start_id"]
            or not mission["end_id"]
            or utc_instant(mission["mission_start"]) != utc_instant(scenario["mission_start"])
            or mission["speed_m_s"] != scenario["speed_m_s"]
        ):
            raise ValueError(
                "Complete-route geometry, length or mission endpoints do not reconcile."
            )
        if evidence["identity"] != route_evaluation_identity(result, evidence["report"]):
            raise ValueError("Complete-route geometry or mission differs from evaluated evidence.")
    if (
        result["status"] != "success"
        or result["independent_validation"] is not True
        or not result["geometry"]
        or timing["assessment_scope"] != COMPLETE_ROUTE
        or timing["estimated_interval"]
        != route_interval(scenario, length if version == 3 else result["length_m"])
        or timing["estimated_arrival"] != timing["estimated_interval"]["mission_end"]
        or not interval_contains(timing["assessed_interval"], timing["estimated_interval"])
        or not interval_contains(scenario, timing["assessed_interval"])
    ):
        raise ValueError("Only a complete-arrival route assessment can be exported.")


def _publish(directory, metadata, receipt):
    with staging_directory(directory, COLLECTION) as stage:
        write_json(stage / "assessment.json", receipt)
        version = publish_bundle(
            stage, metadata, file_names=("assessment.json",), verify_payloads=True
        )
        final = stage.parent / version
        load_flight_artifact(final, expected_version=version)
    return final


def publish_full_horizon_graph(directory, result, *, exposure_screen=None):
    """Store the assessed candidate inventory, with an optional common E screen."""
    if exposure_screen is not None and exposure_screen.graph_identity != signature(
        asdict(result.physical_graph)
    ):
        raise ValueError("Exposure screen belongs to a different physical graph.")
    metadata = {
        "type": "flight_graph",
        "schema_version": 3,
        "assessment_scope": FULL_HORIZON,
        "implementation": code_version(),
        "mission": result.provenance,
        "node_crs": result.physical_graph.crs,
        "distance_unit": "m",
        "graph_status": result.status,
        "shortest_distance_m": result.shortest_distance_m,
    }
    receipt = {
        "candidates": {
            **result.candidates,
            "edges": {key: asdict(edge) for key, edge in result.candidates["edges"].items()},
        },
        "evaluation_bindings": result.evaluation_bindings,
        "node_assessments": result.node_assessments,
        "edge_assessments": result.edge_assessments,
        "exposure": asdict(exposure_screen) if exposure_screen is not None else None,
    }
    _check_graph(metadata, receipt)
    return _publish(directory, metadata, receipt)


def publish_route_assessment(directory, result):
    """Store complete-arrival evidence as a route artifact, separate from its search graph."""
    _check_route(result)
    return _publish(
        directory,
        {
            "schema_version": 3,
            "type": "flight_route_assessment",
            "assessment_scope": COMPLETE_ROUTE,
            "implementation": code_version(),
            "search_snapshot_version": result.get("graph_version"),
        },
        result,
    )


def physical_graph(artifact):
    """Recover the verified physical graph for screening another E artifact."""
    if artifact.scope != FULL_HORIZON or artifact.manifest["schema_version"] != 3:
        raise ValueError("Exposure screening requires a schema 3 full-horizon graph.")
    receipt = artifact.receipt
    candidates = receipt["candidates"]
    nodes = {
        node
        for node, reports in receipt["node_assessments"].items()
        if all(report["state"] == "permitted" for report in reports)
    } | {"start", "end"}
    return FlightGraph(
        positions={key: value for key, value in candidates["positions"].items() if key in nodes},
        coordinates={
            key: value for key, value in candidates["coordinates"].items() if key in nodes
        },
        edges=tuple(
            FlightEdge(**edge)
            for key, edge in candidates["edges"].items()
            if receipt["edge_assessments"][key]["eligible"]
        ),
        crs=artifact.manifest["node_crs"],
    )


def publish_exposure_screen(directory, artifact, screen):
    """Publish a new screened version without rewriting the physical assessment."""
    metadata = {k: v for k, v in artifact.manifest.items() if k not in {"version", "files"}}
    receipt = {**artifact.receipt, "exposure": asdict(screen)}
    _check_graph(metadata, receipt)
    return _publish(directory, metadata, receipt)


def load_flight_artifact(directory, *, expected_version=None):
    """Verify content identity and every declared payload before interpreting the scope."""
    try:
        manifest = json.loads(safe_file(directory, "manifest.json").read_bytes())
        version = manifest["version"]
        if (
            version
            != signature({key: value for key, value in manifest.items() if key != "version"})
            or expected_version is not None
            and version != expected_version
        ):
            raise ValueError("Flight artifact manifest identity mismatch.")
        payloads = {}
        for name, metadata in manifest["files"].items():
            if Path(name).name != name or "\\" in name or name == "manifest.json":
                raise ValueError("Invalid flight artifact payload name.")
            payload = safe_file(directory, name).read_bytes()
            if (
                len(payload) != metadata["bytes"]
                or sha256(payload).hexdigest() != metadata["sha256"]
            ):
                raise ValueError(f"Flight artifact payload checksum mismatch: {name}.")
            payloads[name] = payload
        schema = manifest["schema_version"]
        kind = manifest["type"]
        scope = manifest.get("assessment_scope")
        if schema == 1 and kind == "flight_graph" and scope in (None, SEARCH_SNAPSHOT):
            if {"flight_nodes.parquet", "flight_edges.parquet"} <= payloads.keys():
                return FlightArtifact(manifest, payloads, SEARCH_SNAPSHOT, None)
        if schema in (2, 3) and set(payloads) == {"assessment.json"}:
            receipt = json.loads(payloads["assessment.json"])
            if kind == "flight_graph" and scope == FULL_HORIZON:
                _check_graph(manifest, receipt)
                return FlightArtifact(manifest, payloads, scope, receipt)
            if kind == "flight_route_assessment" and scope == COMPLETE_ROUTE:
                _check_route(receipt, version=schema)
                return FlightArtifact(
                    manifest, payloads, scope if schema == 3 else LEGACY_ROUTE_RECORD, receipt
                )
        raise ValueError("Unsupported flight artifact schema or assessment scope.")
    except (OSError, KeyError, TypeError, AttributeError) as error:
        raise ValueError(f"Invalid flight artifact: {error}") from error
