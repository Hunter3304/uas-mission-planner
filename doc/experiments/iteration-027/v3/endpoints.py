"""Resolve a historical endpoint only where the frozen source supports its attachment."""

from collections import defaultdict
from math import hypot

from build_network import approach_floor, v2
from uas_planner.core.pedestrian_exposure import FOOT_ACCESS, NO_ACCESS

SNAP_LIMIT_M = 150
PUBLIC_ENTRANCES = {"yes", "main", "secondary"}


def restricted(tags):
    foot = tags.get("foot")
    return foot in NO_ACCESS or (
        foot not in FOOT_ACCESS and tags.get("access") in NO_ACCESS
    )


def conditional(tags):
    return "foot:conditional" in tags or "access:conditional" in tags


def eligible_arrivals(graph, ways, nodes):
    arrivals = defaultdict(lambda: defaultdict(list))
    for state, data in graph.nodes(data=True):
        if not graph.in_degree(state) or len(state) == 5 and state[-1] != "in":
            continue
        node = state[0]
        if len(state) == 5:
            floor = approach_floor(state, ways, nodes)
        else:
            level = v2.floors(state[1])
            node_level = nodes[node][2].get("level")
            if node_level is not None:
                explicit = v2.floors(node_level)
                level = (
                    explicit
                    if explicit and (level is None or explicit <= level)
                    else None
                )
            floor = next(iter(level)) if level and len(level) == 1 else None
        if floor is not None:
            arrivals[node][floor].append((state, (data["x"], data["y"])))
    return arrivals


def matches_facility(osm_type, info, point, arrivals, entries, nodes):
    """Match exact source membership. Nearby same-floor entrances are review hints only."""
    if info is None:
        return {"status": "facility_source_unavailable"}
    tags = info["tags"]
    if restricted(tags):
        return {"status": "facility_access_denied"}
    if conditional(tags):
        return {"status": "conditional_facility_access"}
    levels = v2.floors(tags.get("level"))
    if not levels or len(levels) != 1:
        return {"status": "facility_floor_undetermined"}
    floor = next(iter(levels))
    candidates = []
    rejected = []
    for node in sorted(map(str, set(info["node_refs"])), key=int):
        source = nodes.get(node)
        if source is None:
            continue
        node_tags = source[2]
        entrance = node_tags.get("entrance")
        if entrance not in PUBLIC_ENTRANCES and (
            osm_type != "node" or entrance is not None
        ):
            continue
        if restricted(node_tags) or conditional(node_tags):
            rejected.append({"node": node, "reason": "denied_or_conditional_entrance"})
            continue
        states = arrivals.get(node, {}).get(floor, ())
        if not states:
            rejected.append({"node": node, "reason": "no_same_floor_arrival"})
            continue
        distance = hypot(point[0] - states[0][1][0], point[1] - states[0][1][1])
        if distance > SNAP_LIMIT_M:
            rejected.append({"node": node, "reason": "entrance_beyond_150_m"})
            continue
        # An entrance shared by separate structures cannot attach to all of them.
        # Ordinary same-floor approaches must represent a single incoming state or
        # be resolved by more specific source evidence.
        if len(states) != 1:
            rejected.append({"node": node, "reason": "ambiguous_arrival_state"})
            continue
        candidates.append({"node": node, "state": states[0][0], "distance_m": distance})
    if len(candidates) == 1 and not rejected:
        return {
            "status": "matched_source_entrance",
            "floor": str(floor),
            **candidates[0],
        }
    if candidates:
        return {
            "status": "ambiguous_source_entrance",
            "floor": str(floor),
            "candidates": candidates,
            "rejected": rejected,
        }
    if rejected:
        return {
            "status": "no_eligible_linked_entrance",
            "floor": str(floor),
            "rejected": rejected,
        }
    nearby = [
        {"node": node, "distance_m": distance}
        for node, x, y in entries.get(floor, ())
        if (distance := hypot(point[0] - x, point[1] - y)) <= SNAP_LIMIT_M
    ]
    nearby.sort(key=lambda item: (item["distance_m"], int(item["node"])))
    return {
        "status": "nearby_same_floor_entrance_unlinked"
        if nearby
        else "entry_evidence_required",
        "floor": str(floor),
        "nearby_unlinked": nearby[:5],
    }


def review_destinations(v1, graph, destination, rows, facilities):
    """Keep the original destination grouping and require agreement across its facilities."""
    nodes, ways = v1["source_nodes"], v1["source_ways"]
    arrivals = eligible_arrivals(graph, ways, nodes)
    entries = defaultdict(list)
    for node, by_floor in arrivals.items():
        tags = nodes[node][2]
        if (
            tags.get("entrance") in PUBLIC_ENTRANCES
            and not restricted(tags)
            and not conditional(tags)
        ):
            for floor, states in by_floor.items():
                entries[floor].append((node, *states[0][1]))
    grouped = defaultdict(list)
    for row in rows:
        key = row["snapped_a1_surface_node_id"]
        if row["present_in_a1_as_destination"] and key is not None:
            grouped[key].append(row)
    ledger = {}
    for key, group in grouped.items():
        reference = destination.get(key, "absent_endpoint")
        if reference in ("denied_endpoint", "ambiguous_source"):
            # Never resnap a denied or ambiguously identified historical source.
            continue
        evidence = [
            (f"{row['osm_element_type']}/{row['osm_id']}", row) for row in group
        ]
        elevated = any(
            level and level != {0}
            for identity, _ in evidence
            if (info := facilities.get(identity))
            and (level := v2.floors(info["tags"].get("level")))
        )
        if not isinstance(reference, str) and not elevated:
            continue
        # Missing source anchors or origin problems are distinct. A destination
        # can only use a different node through explicit facility membership.
        decisions = [
            {
                "facility": identity,
                **matches_facility(
                    row["osm_element_type"],
                    facilities.get(identity),
                    (row["representative_x_m"], row["representative_y_m"]),
                    arrivals,
                    entries,
                    nodes,
                ),
            }
            for identity, row in evidence
        ]
        statuses = {row["status"] for row in decisions}
        states = {
            row["state"]
            for row in decisions
            if row["status"] == "matched_source_entrance"
        }
        if statuses == {"matched_source_entrance"} and len(states) == 1:
            destination[key] = tuple(states)
            status = "matched_source_entrance"
        elif len(statuses) == 1 and statuses != {"matched_source_entrance"}:
            status = next(iter(statuses))
            destination[key] = status
        elif len(states) > 1:
            status = "facility_entrances_disagree"
            destination[key] = status
        else:
            status = "facility_group_evidence_incomplete"
            destination[key] = status
        ledger[str(key)] = {"status": status, "facilities": decisions}
    return ledger
