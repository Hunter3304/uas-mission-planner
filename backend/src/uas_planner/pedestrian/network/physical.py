"""Static public-pedestrian access policy for the source-ID WP1 experiment."""

import sys
from importlib.util import module_from_spec, spec_from_file_location
from itertools import groupby

import networkx as nx

from uas_planner.pedestrian.network.access import assess_access, way_access
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)


def revisits_node(refs):
    # Consecutive duplicates add no topology. Revisited nodes can collapse
    # distinct positions within a multi-floor connector into one approach.
    ordered = [node for node, _ in groupby(refs)]
    return len(ordered) != len(set(ordered))


def rebuild_physical(v1, *, v1_builder_path):
    """Reuse the original geometry builder with resolved access and direction inputs."""
    spec = spec_from_file_location("f11_v1_geometry", v1_builder_path)
    builder = module_from_spec(spec)
    sys.modules[spec.name] = builder
    spec.loader.exec_module(builder)

    ways, nodes = v1["source_ways"], v1["source_nodes"]
    invalid = {
        identifier
        for kind, identifier, reason in v1["decisions"]
        if kind == "way" and reason == "invalid_geometry"
    }
    resolved_ways = {}
    ledger = []
    for way in sorted(ways, key=int):
        refs, tags = ways[way]
        repeated_connector = ";" in tags.get("level", "") and revisits_node(refs)
        directions = []
        for sign, reason in way_access(tags):
            if way in invalid:
                reason = "blocked_invalid_geometry"
            elif repeated_connector and reason == "allowed":
                reason = "review_repeated_multilevel_node"
            if reason == "allowed":
                directions.append(sign)
            ledger.append(("way", way, sign, reason))
        if directions:
            # Only the geometry builder sees the normalized tags. Transfer and
            # landing decisions still see the original source tags and references.
            oneway = {(-1,): "-1", (1,): "yes", (1, -1): "no"}[tuple(directions)]
            resolved_ways[way] = (refs, {**tags, "foot": "yes", "oneway:foot": oneway})

    resolved_nodes = {}
    for node in sorted(nodes, key=int):
        x, y, tags = nodes[node]
        reason = assess_access(tags)
        resolved_nodes[node] = (x, y, {} if reason == "allowed" else {"foot": "no"})
        ledger.append(("node", node, None, reason))

    graph, geometry_decisions = builder.build_network(resolved_ways, resolved_nodes)
    ledger.extend(
        (kind, identifier, None, reason)
        for kind, identifier, reason in geometry_decisions
        if kind == "segment"
    )
    return nx.node_link_data(graph, edges="edges"), ledger
