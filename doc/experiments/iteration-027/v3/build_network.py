"""Build the isolated v3 graph with per-approach stair landing checks."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from importlib import import_module
from itertools import product
from pathlib import Path

import facility_refs
import networkx as nx
import source_topology
import wp1_access
from uas_planner.acquisition.pedestrian_directed import (
    decode_walking_graph,
    validate_graph_topology,
)
from uas_planner.core import pedestrian_access
from uas_planner.core.geodata import checksum, safe_file
from uas_planner.storage.artifacts import staging_directory
from uas_planner.storage.provenance import artifact_run, file_evidence
from uas_planner.storage.walking_execution import callable_bindings, remember_source
from uas_planner.storage.walking_lineage import (
    GRAPH_FILE,
    NETWORK_CONTRACT,
    NETWORK_TYPE,
    TOPOLOGY_FILE,
    VALIDATION_FILE,
    replay_command,
)

remember_source(__file__)


V2_SCRIPTS = Path(__file__).resolve().parents[1] / "v2"
sys.path.insert(0, str(V2_SCRIPTS))
v2 = import_module("reconstruct")

V2_SHA = "7d32f168915ec951def52fe4195f32486b03d123a4904b30c07f8d9676254f28"
POLICY = "f11-public-pedestrian-v3"
V1_BUILDER = V2_SCRIPTS.parent / "reconstruct.py"


def incline_direction(value, *, wp1):
    if value in ("up", "down"):
        return value
    if wp1 and value and re.fullmatch(r"[+-]?[0-9]+(?:\.[0-9]+)?[%°]", value):
        slope = Decimal(value[:-1])
        if slope:
            return "up" if slope > 0 else "down"
    return None


def vertical_way(tags, *, wp1=False):
    connector = (
        pedestrian_access.vertical_connector(tags)
        if wp1
        else tags.get("highway") == "steps" or tags.get("ramp") == "yes"
    )
    return ";" in tags.get("level", "") and connector


def endpoint_floor(node, refs, tags, node_tags, *, wp1=False):
    """Infer a landing only at an endpoint, with consistent source evidence."""
    values = v2.floors(tags.get("level"))
    if not values or refs[0] == refs[-1] or int(node) not in (refs[0], refs[-1]):
        return None
    if wp1 and refs.count(int(node)) != 1:
        return None
    explicit = v2.floors(node_tags.get("level"))
    inferred = None
    incline = incline_direction(tags.get("incline"), wp1=wp1)
    if len(values) == 2 and max(values) - min(values) == 1 and incline is not None:
        upper = (int(node) == refs[-1]) == (incline == "up")
        inferred = max(values) if upper else min(values)
    if node_tags.get("level") is not None:
        if not explicit or len(explicit) != 1 or not explicit <= values:
            return None
        floor = next(iter(explicit))
        return floor if inferred is None or inferred == floor else None
    return inferred


def approach_floor(state, ways, nodes, *, wp1=False):
    node, raw, _, way = state[:4]
    refs, tags = ways[way]
    if vertical_way(tags, wp1=wp1):
        return endpoint_floor(node, refs, tags, nodes[node][2], wp1=wp1)
    return ordinary_floor(raw, nodes[node][2])


def ordinary_floor(raw, node_tags):
    values = v2.floors(raw)
    tag = node_tags.get("level")
    if tag is not None:
        explicit = v2.floors(tag)
        if not explicit or len(explicit) != 1 or (values is not None and not explicit <= values):
            return None
        return next(iter(explicit))
    return next(iter(values)) if values and len(values) == 1 else None


def movement(left, right, ways, nodes, portals, *, wp1=False):
    a_way, b_way = left[3], right[3]
    vertical = tuple(vertical_way(ways[way][1], wp1=wp1) for way in (a_way, b_way))
    if a_way == b_way:
        return v2.decision(left, right, ways, portals)
    if not any(vertical):
        if (
            wp1
            and "level" in nodes[left[0]][2]
            and any(approach_floor(state, ways, nodes, wp1=True) is None for state in (left, right))
        ):
            return "review_conflicting_node_floor"
        return v2.decision(left, right, ways, portals)
    a, b = (approach_floor(state, ways, nodes, wp1=wp1) for state in (left, right))
    if a is None or b is None:
        return "review_unresolved_landing"
    if a != b:
        return "blocked_different_landings"
    if left[2] != right[2]:
        if (left[:3], right[:3]) in portals:
            return "retained_v1_portal"
        return "review_different_layer"
    if all(vertical):
        return "same_vertical_landing"
    return "matched_vertical_landing" if wp1 else "incline_supported_stair_landing"


def attachment_floor(state, way, ways, nodes, incident_ways):
    """Retain a source-supported floor for each endpoint approach."""
    node, raw, layer = state
    floor = approach_floor((*state, way), ways, nodes, wp1=True)
    if floor is not None:
        return str(floor.normalize()) if floor else "0"
    if (
        not raw
        and layer == "0"
        and "level" not in nodes[node][2]
        and all(
            ways[other][1].get("indoor") in pedestrian_access.INACTIVE for other in incident_ways
        )
    ):
        return "0"
    return None


def build(v1):
    """Build the historical v3 comparison graph and movement ledger."""
    return build_movements(v1, v1["graph"])


def build_wp1(v1):
    """Reevaluate original source tags before building physical arcs and movements."""
    physical_graph, access = wp1_access.rebuild_physical(v1, v1_builder_path=V1_BUILDER)
    graph, movements = build_movements(v1, physical_graph, wp1=True)
    return graph, movements, access


def build_movements(v1, physical_graph, *, wp1=False):
    states = {tuple(row["id"]): row for row in physical_graph["nodes"]}
    split = {node for node, count in Counter(state[0] for state in states).items() if count > 1}
    ways, nodes = v1["source_ways"], v1["source_nodes"]
    physical = [edge for edge in physical_graph["edges"] if "way" in edge]
    incident = defaultdict(set)
    vertical = {way for way, (_, tags) in ways.items() if vertical_way(tags, wp1=wp1)}
    for edge in physical:
        incident[edge["source"][0]].add(edge["way"])
        incident[edge["target"][0]].add(edge["way"])
    split.update(
        node
        for node, incident_ways in incident.items()
        if len(incident_ways) > 1
        and (
            incident_ways & vertical
            or wp1
            and "level" in nodes[node][2]
            and any(
                ordinary_floor(ways[way][1].get("level"), nodes[node][2]) is None
                for way in incident_ways
            )
        )
    )
    portals = {
        (tuple(edge["source"]), tuple(edge["target"]))
        for edge in physical_graph["edges"]
        if "transfer" in edge
    }
    incoming, outgoing = defaultdict(set), defaultdict(set)
    graph = nx.MultiDiGraph()
    for edge in physical:
        original_a, original_b = tuple(edge["source"]), tuple(edge["target"])
        way = edge["way"]
        endpoints = []
        for state, direction, inventory in (
            (original_a, "out", outgoing),
            (original_b, "in", incoming),
        ):
            key = state
            if state[0] in split:
                key = (*state, way, direction)
                inventory[state[0]].add(key)
            if key not in graph:
                attrs = {axis: states[state][axis] for axis in ("x", "y")}
                if len(key) == 5 and way in vertical:
                    floor = approach_floor(key, ways, nodes, wp1=wp1)
                    attrs["landing_floor"] = None if floor is None else str(floor)
                if wp1:
                    attrs["endpoint_floor"] = attachment_floor(
                        state,
                        way,
                        ways,
                        nodes,
                        {way} if len(key) == 5 else incident[state[0]],
                    )
                graph.add_node(key, **attrs)
            endpoints.append(key)
        attrs = {
            key: value for key, value in edge.items() if key not in {"key", "source", "target"}
        }
        graph.add_edge(*endpoints, key=edge["key"], **attrs)

    ledger = []
    for node in sorted(split, key=int):
        for a, b in product(sorted(incoming[node]), sorted(outgoing[node])):
            reason = movement(a, b, ways, nodes, portals, wp1=wp1)
            allowed = not reason.startswith(("review_", "blocked_"))
            ledger.append((a, b, reason, allowed))
            if allowed:
                graph.add_edge(a, b, key="movement", length=0.0, transfer=reason)
    return graph, ledger


def write_payload(path, payload):
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(payload, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")


def _network_bindings():
    return callable_bindings(
        source_topology.read_source_topology,
        source_topology.decode_nodes,
        source_topology.decode_ways,
        build_wp1,
        wp1_access.rebuild_physical,
        build_movements,
        validate_graph_topology,
        decode_walking_graph,
    )


def _require_network_bindings():
    if _network_bindings() != _BUILTIN_NETWORK_BINDINGS:
        raise ValueError("Substituted walking network producer callable.")


def prospective_network(study, output_root):
    _require_network_bindings()
    outputs = [GRAPH_FILE, TOPOLOGY_FILE, VALIDATION_FILE]
    producer_sources = (
        Path(__file__),
        Path(v2.__file__),
        V1_BUILDER,
        Path(wp1_access.__file__),
        Path(source_topology.__file__),
        Path(facility_refs.__file__),
    )
    command = replay_command(NETWORK_CONTRACT)
    with artifact_run(
        output_root,
        "build-wp1-walking-network",
        contract=NETWORK_CONTRACT,
        command=command,
        source_paths=producer_sources,
    ) as run:
        study_path = safe_file(study, "study.json")
        study_input = file_evidence("study", study_path)
        manifest = json.loads(study_path.read_bytes())
        study_input.verify()
        paths = [name for name in manifest["osm_raw_paths"] if name.endswith(".pbf")]
        if len(paths) != 1:
            raise ValueError("A prospective network requires exactly one original PBF.")
        (pbf_name,) = paths
        gpkg_name = "osm/features.gpkg"
        receipts = {item["path"]: item["sha256"] for item in manifest["files"]}
        pbf, gpkg = safe_file(study, pbf_name), safe_file(study, gpkg_name)
        pbf_input = file_evidence("osm_pbf", pbf, name=pbf_name)
        gpkg_input = file_evidence("osm_gpkg", gpkg, name=gpkg_name)
        if any(
            item.record["sha256"] != receipts[item.record["name"]]
            for item in (pbf_input, gpkg_input)
        ):
            raise ValueError("Original PBF or GeoPackage differs from the study receipt.")
        run.add(study_input, pbf_input, gpkg_input)
        topology = source_topology.read_source_topology(
            pbf, gpkg, pbf_sha256=pbf_input.record["sha256"]
        )
        settings = {
            "policy": pedestrian_access.WP1_POLICY,
            "endpoint_policy": pedestrian_access.WP1_ENDPOINT_POLICY,
            "decoder": "osm-pbf-dense-ordered-highway-refs-v1",
            "inventory": "study-geopackage-highway-lines",
            "crs": "EPSG:25832",
            "bounds": manifest["config"]["bounds"],
            "study_sha256": study_input.record["sha256"],
            "pbf_path": pbf_name,
            "pbf_sha256": pbf_input.record["sha256"],
            "gpkg_sha256": gpkg_input.record["sha256"],
        }
        graph, movements, access = build_wp1(topology)
        with staging_directory(output_root, NETWORK_TYPE) as stage:
            write_payload(stage / TOPOLOGY_FILE, topology)
            payload = {
                "manifest": {
                    **settings,
                    "schema_version": 4,
                    "topology_sha256": checksum(stage / TOPOLOGY_FILE),
                },
                "graph": nx.node_link_data(graph, edges="edges"),
                "access_decisions": access,
                "movements": movements,
            }
            write_payload(stage / GRAPH_FILE, payload)
            del graph, access, movements
            validation = validate_graph_topology(payload, topology)
            decode_walking_graph(payload)
            validation.update(
                check="pbf-way-node-inventory-and-graph-arcs",
                status="passed",
                pbf_sha256=settings["pbf_sha256"],
                topology_sha256=payload["manifest"]["topology_sha256"],
                graph_sha256=checksum(stage / GRAPH_FILE),
            )
            _require_network_bindings()
            version = run.publish(
                stage,
                {"type": NETWORK_TYPE, "provenance": settings},
                file_names=outputs,
                settings=settings,
                validation=validation,
            )
    return {"artifact_path": str(stage.parent / version), "artifact_version": version}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    for name in ("v1", "v2", "output", "output-root"):
        parser.add_argument(f"--{name}", type=Path)
    parser.add_argument(
        "--wp1", action="store_true", help="Apply the WP1 access and landing policy"
    )
    args = parser.parse_args()
    if args.output_root is not None:
        if not args.wp1 or any((args.v1, args.v2, args.output)):
            parser.error("--output-root requires --wp1 and the original saved study only")
        print(json.dumps(prospective_network(args.study, args.output_root), indent=2))
        return
    if not all((args.v1, args.v2, args.output)):
        parser.error("comparison mode requires --v1, --v2 and --output")
    if checksum(args.v1) != v2.V1_SHA or checksum(args.v2) != V2_SHA:
        raise ValueError("Unexpected baseline artifact")
    baseline = json.loads(args.v1.read_bytes())
    original = baseline["manifest"]
    study = args.study / "study.json"
    manifest = json.loads(study.read_bytes())
    (pbf,) = (name for name in manifest["osm_raw_paths"] if name.endswith(".pbf"))
    for name, path in (
        ("study", study),
        ("pbf", safe_file(args.study, pbf)),
        ("gpkg", safe_file(args.study, "osm/features.gpkg")),
    ):
        if checksum(path) != original[f"{name}_sha256"]:
            raise ValueError(f"Frozen {name} differs from the baseline")
    if args.wp1:
        graph, ledger, access = build_wp1(baseline)
    else:
        graph, ledger = build(baseline)
    counts = {
        "states": len(graph),
        "physical_arcs": sum("way" in data for _, _, data in graph.edges(data=True)),
        "transfer_arcs": sum("transfer" in data for _, _, data in graph.edges(data=True)),
        "weak_components": nx.number_weakly_connected_components(graph),
        "strong_components": nx.number_strongly_connected_components(graph),
        "largest_weak_component": max(map(len, nx.weakly_connected_components(graph)), default=0),
        "movements": dict(sorted(Counter(reason for _, _, reason, _ in ledger).items())),
    }
    artifact = {
        "manifest": {
            **original,
            "schema_version": 4 if args.wp1 else 3,
            "policy": pedestrian_access.WP1_POLICY if args.wp1 else POLICY,
            "counts": counts,
            "v1_sha256": v2.V1_SHA,
            "v2_sha256": V2_SHA,
            "builder_sha256": checksum(Path(__file__)),
            "v2_policy_source_sha256": checksum(Path(v2.__file__)),
        },
        "graph": nx.node_link_data(graph, edges="edges"),
        "movements": ledger,
    }
    if args.wp1:
        counts["access_decisions"] = dict(sorted(Counter(row[-1] for row in access).items()))
        artifact["manifest"]["endpoint_policy"] = pedestrian_access.WP1_ENDPOINT_POLICY
        artifact["manifest"]["wp1_access_source_sha256"] = checksum(Path(wp1_access.__file__))
        artifact["manifest"]["v1_geometry_source_sha256"] = checksum(V1_BUILDER)
        artifact["manifest"]["access_rules_source_sha256"] = checksum(
            Path(pedestrian_access.__file__)
        )
        artifact["access_decisions"] = access
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(artifact, stream, sort_keys=True, separators=(",", ":"), allow_nan=False)
        stream.write("\n")
    print(json.dumps(counts, indent=2))


_BUILTIN_NETWORK_BINDINGS = _network_bindings()


if __name__ == "__main__":
    main()
