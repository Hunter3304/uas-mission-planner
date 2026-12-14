"""Build the isolated F11 network from the frozen audit's decoded OSM records."""

import argparse
import json
from collections import Counter, defaultdict
from itertools import combinations, pairwise
from math import hypot, isfinite
from pathlib import Path

import networkx as nx
import pyogrio
from pyproj import Transformer
from uas_planner.core.geodata import checksum, safe_file
from uas_planner.core.pedestrian_exposure import (
    FOOT_ACCESS,
    NO_ACCESS,
    is_walkable,
    shelter_state,
)

POLICY = "f11-public-pedestrian-v1"
DIRECTION = {
    None: (1, -1),
    "no": (1, -1),
    "0": (1, -1),
    "false": (1, -1),
    "yes": (1,),
    "1": (1,),
    "true": (1,),
    "-1": (-1,),
}
UNRESOLVED = {
    "foot:conditional",
    "access:conditional",
    "oneway:foot:conditional",
    "conveying",
    "barrier",
    "restriction",
}
SPECIAL_ACCESS = {
    "private",
    "customers",
    "permit",
    "delivery",
    "destination",
    "use_sidepath",
}
INACTIVE = {None, "", "no", "0", "false"}


def denied(tags):
    foot = tags.get("foot")
    return foot in NO_ACCESS or (
        foot not in FOOT_ACCESS and tags.get("access") in NO_ACCESS
    )


def structure(tags):
    return next(
        (key for key in ("bridge", "tunnel") if tags.get(key) not in INACTIVE), ""
    )


def level(tags):
    # Explicit layer values take precedence. An unnumbered structure still
    # requires evidence of a shared portal before attaching to a surface way.
    layer = tags.get("layer", "0")
    if layer == "0":
        layer = structure(tags) or layer
    return tags.get("level", ""), layer


def build_network(ways, nodes, invalid_ways=()):
    """Return a source-keyed directed multigraph and a policy decision ledger."""
    graph = nx.MultiDiGraph()
    incident = defaultdict(set)
    ledger = []
    transform = Transformer.from_crs(4326, 25832, always_xy=True)
    ids = sorted(nodes, key=int)
    xs, ys = transform.transform(
        [nodes[node][0] / 1e7 for node in ids], [nodes[node][1] / 1e7 for node in ids]
    )
    coordinates = dict(zip(ids, zip(xs, ys, strict=True), strict=True))
    for node in ids:
        tags = nodes[node][2]
        if denied(tags):
            ledger.append(("node", node, "excluded_access"))
        if UNRESOLVED.intersection(tags) or SPECIAL_ACCESS.intersection(
            (tags.get("foot"), tags.get("access"))
        ):
            ledger.append(("node", node, "access_or_structure_review"))

    for way in sorted(ways, key=int):
        refs, tags = ways[way]
        direction = DIRECTION.get(tags.get("oneway:foot"))
        if UNRESOLVED.intersection(tags) or SPECIAL_ACCESS.intersection(
            (tags.get("foot"), tags.get("access"))
        ):
            ledger.append(("way", way, "access_or_structure_review"))
        if way in invalid_ways or not is_walkable(tags) or direction is None:
            reason = (
                "invalid_geometry"
                if way in invalid_ways
                else (
                    "unknown_direction" if direction is None else "excluded_walkability"
                )
            )
            ledger.append(("way", way, reason))
            continue
        floor, layer = level(tags)
        for index, (first, last) in enumerate(pairwise(map(str, refs))):
            start, end = (first, floor, layer), (last, floor, layer)
            if denied(nodes[first][2]) or denied(nodes[last][2]):
                ledger.append(("segment", f"{way}:{index}", "excluded_node_access"))
                continue
            x1, y1 = coordinates[first]
            x2, y2 = coordinates[last]
            length = hypot(x2 - x1, y2 - y1)
            if not isfinite(length):
                raise ValueError(f"Nonfinite segment length for {way}:{index}")
            if first == last:
                ledger.append(("segment", f"{way}:{index}", "repeated_node"))
                continue
            for state, position in ((start, index), (end, index + 1)):
                graph.add_node(
                    state, x=coordinates[state[0]][0], y=coordinates[state[0]][1]
                )
                incident[state].add((way, position in (0, len(refs) - 1)))
            for sign in direction:
                u, v = (start, end) if sign == 1 else (end, start)
                graph.add_edge(
                    u,
                    v,
                    key=f"{way}:{index}:{sign}",
                    way=way,
                    segment=index,
                    direction=sign,
                    length=length,
                    shelter=shelter_state(tags),
                )

    states_by_node = defaultdict(list)
    for state in sorted(graph):
        states_by_node[state[0]].append(state)
    for node, states in states_by_node.items():
        for left, right in combinations(states, 2):
            # A bridge/tunnel portal may join a surface approach at its source
            # endpoint. Explicitly different floors need an encoded connector.
            surface, elevated = (left, right) if left[2] == "0" else (right, left)
            portal = (
                surface[2] == "0"
                and elevated[2] != "0"
                and surface[1] == elevated[1]
                and all(
                    endpoint and structure(ways[way][1])
                    for way, endpoint in incident[elevated]
                )
            )
            if portal:
                for u, v in ((left, right), (right, left)):
                    graph.add_edge(
                        u, v, key="portal", length=0.0, transfer="shared_structure_end"
                    )
            ledger.append(
                ("junction", [left, right], "portal" if portal else "level_review")
            )
    return graph, ledger


def load_frozen(study, decoded):
    manifest_path = study / "study.json"
    manifest = json.loads(manifest_path.read_bytes())
    receipts = {item["path"]: item["sha256"] for item in manifest["files"]}
    with decoded.open("rb") as stream:
        source = json.load(stream)
    paths = [item for item in manifest["osm_raw_paths"] if item.endswith(".pbf")]
    if len(paths) != 1:
        raise ValueError("This frozen-source adapter requires exactly one original PBF")
    for key, name in (("pbf", paths[0]), ("gpkg", "osm/features.gpkg")):
        if (
            checksum(safe_file(study, name)) != receipts[name]
            or source[key] != receipts[name]
        ):
            raise ValueError(f"Source mismatch for {name}")

    frame = pyogrio.read_dataframe(
        study / "osm/features.gpkg",
        columns=["osm_id", "tags_json"],
        where="""element_type='way' AND tags_json LIKE '%"highway"%'""",
    )
    frame = frame[frame.geom_type == "LineString"]
    if (
        len(frame) != len(source["ways"])
        or set(map(str, frame.osm_id)) != source["ways"].keys()
    ):
        raise ValueError("Frozen highway way inventory differs")
    if frame.crs is None or frame.crs.to_epsg() != 4326:
        raise ValueError("Expected the frozen study's original geographic CRS")
    invalid = set()
    for row in frame.itertuples(index=False):
        way = str(row.osm_id)
        refs, tags = source["ways"][way]
        for (x, y), ref in zip(row.geometry.coords, refs, strict=True):
            if [round(x * 1e7), round(y * 1e7)] != source["nodes"][str(ref)][:2]:
                raise ValueError(
                    f"Source geometry or reference order differs on way {way}"
                )
        saved = json.loads(row.tags_json)
        if any(
            saved.get(key) != tags.get(key)
            for key in (
                "highway",
                "foot",
                "access",
                "service",
                "sidewalk",
                "layer",
                "bridge",
                "tunnel",
                "covered",
                "indoor",
                "oneway:foot",
                "level",
            )
        ):
            raise ValueError(f"Source policy tags differ on way {way}")
        if not row.geometry.is_valid:
            invalid.add(way)
    return (
        source,
        invalid,
        {
            "policy": POLICY,
            "schema_version": 1,
            "crs": "EPSG:25832",
            "bounds": manifest["config"]["bounds"],
            "study_sha256": checksum(manifest_path),
            "pbf_sha256": source["pbf"],
            "gpkg_sha256": source["gpkg"],
            "decoded_sha256": checksum(decoded),
            "builder_sha256": checksum(Path(__file__)),
        },
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", required=True, type=Path)
    parser.add_argument("--decoded", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    source, invalid, manifest = load_frozen(args.study, args.decoded)
    graph, ledger = build_network(source["ways"], source["nodes"], invalid)
    manifest["counts"] = {
        "source_ways": len(source["ways"]),
        "source_nodes": len(source["nodes"]),
        "states": len(graph),
        "arcs_including_portals": graph.number_of_edges(),
        "weak_components": nx.number_weakly_connected_components(graph),
        "strong_components": nx.number_strongly_connected_components(graph),
        "decisions": dict(sorted(Counter(item[-1] for item in ledger).items())),
    }
    artifact = {
        "manifest": manifest,
        "source_ways": source["ways"],
        "source_nodes": source["nodes"],
        "graph": nx.node_link_data(graph, edges="edges"),
        "decisions": ledger,
    }
    # Exclusive creation protects existing results, including the frozen baseline.
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(
            artifact, stream, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        stream.write("\n")
    print(json.dumps(manifest["counts"], indent=2))


if __name__ == "__main__":
    main()
