"""Static public-pedestrian access policy shared by WP1 and A1 attachment."""

from uas_planner.core.pedestrian_exposure import FOOT_ACCESS, NO_ACCESS, is_walkable
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)


WP1_POLICY = "f11-public-pedestrian-v3-wp1"
WP1_ENDPOINT_POLICY = "source-approach-floor-v1"

DIRECTIONS = ((1, "forward"), (-1, "backward"))
ONEWAY = {
    None: (1, -1),
    "no": (1, -1),
    "false": (1, -1),
    "0": (1, -1),
    "yes": (1,),
    "true": (1,),
    "1": (1,),
    "-1": (-1,),
}
CONDITIONAL = {
    "foot:conditional",
    "foot:forward:conditional",
    "foot:backward:conditional",
    "access:conditional",
    "access:forward:conditional",
    "access:backward:conditional",
    "oneway:foot:conditional",
    "barrier:conditional",
    "conveying:conditional",
    "locked:conditional",
}
HARD_EXCLUSIONS = {"motorway", "motorway_link", "construction", "proposed"}
INACTIVE = {None, "", "no", "false", "0"}
WALKABLE_NODE_BARRIERS = {"bollard", "block"}
UNSUPPORTED = {"foot:both_ways", "access:both_ways", "restriction:foot"}


def vertical_connector(tags):
    return (
        tags.get("highway") == "steps"
        or tags.get("ramp") == "yes"
        or tags.get("incline") not in INACTIVE
    )


def assess_access(tags, *, direction=None):
    """Return one decision for a node or for a way traversal in source order."""
    if CONDITIONAL.intersection(tags):
        return "review_conditional_access"
    if UNSUPPORTED.intersection(tags):
        return "review_unsupported_access_tags"
    if tags.get("conveying") not in INACTIVE:
        return "review_conveying"
    if direction is None:
        if any(f"{key}:{side}" in tags for key in ("foot", "access") for _, side in DIRECTIONS):
            return "review_directional_node_access"
        keys = ("foot", "access")
    else:
        keys = (f"foot:{direction}", "foot", f"access:{direction}", "access")
    key = next((key for key in keys if key in tags), None)
    if key is not None:
        value = tags[key]
        if value in NO_ACCESS:
            return "blocked_access"
        if value in {"destination", "use_sidepath"}:
            return "review_context_dependent_access"
        if value not in FOOT_ACCESS:
            return "review_unsupported_access"
    explicit_foot = key is not None and key.startswith("foot")
    locked = tags.get("locked")
    if locked == "yes":
        return "blocked_locked_access"
    if locked not in INACTIVE:
        return "review_unsupported_lock"
    barrier = tags.get("barrier")
    if barrier not in INACTIVE and not explicit_foot:
        if direction is not None or barrier not in WALKABLE_NODE_BARRIERS:
            return "review_barrier"
    if direction is not None:
        if ";" in tags.get("level", "") and not vertical_connector(tags):
            return "review_multilevel_nonconnector"
        highway = tags.get("highway")
        if not highway or highway in HARD_EXCLUSIONS:
            return "blocked_highway"
        defaults = {key: tags.get(key) for key in ("highway", "service", "sidewalk")}
        if not explicit_foot and not is_walkable(defaults):
            return "blocked_highway_default"
    return "allowed"


def way_access(tags):
    """Apply the pedestrian one-way gate independently of directional access."""
    oneway = ONEWAY.get(tags.get("oneway:foot"))
    for sign, side in DIRECTIONS:
        reason = assess_access(tags, direction=side)
        if reason == "allowed":
            if oneway is None:
                reason = "review_unsupported_oneway"
            elif sign not in oneway:
                explicit = tags.get(f"foot:{side}") in FOOT_ACCESS
                reason = "review_direction_conflict" if explicit else "blocked_oneway"
        yield sign, reason
