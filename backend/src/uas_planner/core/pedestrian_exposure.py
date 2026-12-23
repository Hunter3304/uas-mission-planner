"""Allocate resident walking budgets on the saved metric study grid."""

from math import hypot

import networkx as nx

from uas_planner.pedestrian.destinations.paths import (
    CANDIDATE_SELECTION_STRATEGY as CANDIDATE_SELECTION_STRATEGY,
)
from uas_planner.pedestrian.destinations.paths import (
    DESTINATION_ATTRACTIVENESS_RULE as DESTINATION_ATTRACTIVENESS_RULE,
)
from uas_planner.pedestrian.destinations.paths import (
    DESTINATION_LIMIT as DESTINATION_LIMIT,
)
from uas_planner.pedestrian.destinations.paths import (
    WALK_LIMIT_M as WALK_LIMIT_M,
)
from uas_planner.pedestrian.destinations.paths import (
    _intersected_cells as _intersected_cells,
)
from uas_planner.pedestrian.destinations.paths import (
    assign_walking_paths as assign_walking_paths,
)
from uas_planner.pedestrian.destinations.paths import (
    different_walking_anchor as different_walking_anchor,
)
from uas_planner.pedestrian.destinations.paths import (
    nearby_destinations as nearby_destinations,
)
from uas_planner.pedestrian.destinations.paths import (
    validate_destination_limit as validate_destination_limit,
)
from uas_planner.pedestrian.destinations.paths import (
    walking_neighbors as walking_neighbors,
)
from uas_planner.pedestrian.destinations.weights import (
    DISTANCE_DECAY_EXPONENT as DISTANCE_DECAY_EXPONENT,
)
from uas_planner.pedestrian.destinations.weights import (
    DISTANCE_DECAY_M as DISTANCE_DECAY_M,
)
from uas_planner.pedestrian.destinations.weights import (
    destination_weights as destination_weights,
)
from uas_planner.pedestrian.exposure.legacy_spatial import (
    ALTERNATE_DECAY_M as ALTERNATE_DECAY_M,
)
from uas_planner.pedestrian.exposure.legacy_spatial import (
    allocate as allocate,
)
from uas_planner.pedestrian.exposure.legacy_spatial import (
    split_edge as split_edge,
)
from uas_planner.pedestrian.network.access import (
    FOOT_ACCESS as FOOT_ACCESS,
)
from uas_planner.pedestrian.network.access import (
    NO_ACCESS,
    is_walkable,
    shelter_state,
)
from uas_planner.pedestrian.network.access import (
    SHELTER_KEYS as SHELTER_KEYS,
)
from uas_planner.pedestrian.network.access import (
    SIDEWALK_HIGHWAYS as SIDEWALK_HIGHWAYS,
)
from uas_planner.pedestrian.network.access import (
    WALK_HIGHWAYS as WALK_HIGHWAYS,
)
from uas_planner.pedestrian.network.attachments import (
    SNAP_LIMIT_M as SNAP_LIMIT_M,
)
from uas_planner.pedestrian.network.attachments import (
    surface_node_snapper as surface_node_snapper,
)

MODEL_VERSION = "pedestrian-exposure-150m-mid-public-v2"


def destination_purposes(tags, *, apply_legacy_access=True):
    """Use only declared land use, functions and mapped places."""
    if apply_legacy_access and tags.get("access") in NO_ACCESS:
        return ()
    amenity, building, landuse = (tags.get(key) for key in ("amenity", "building", "landuse"))
    office = tags.get("office")
    if isinstance(office, str):
        office = office.strip().casefold()
    uses = set()
    if (
        (office and office not in ("no", "false", "0", "none", "off"))
        or building in {"office", "industrial", "warehouse", "commercial"}
        or landuse in {"commercial", "industrial"}
    ):
        uses.add("work")
    education = {"school", "college", "university", "kindergarten", "childcare"}
    if amenity in education or building in education:
        uses.add("education")
    if (
        tags.get("shop") not in (None, "", "no", "vacant")
        or building in {"retail", "supermarket"}
        or landuse == "retail"
        or amenity in {"pharmacy", "clinic", "hospital", "bank", "post_office", "marketplace"}
    ):
        uses.add("errands")
    if (
        tags.get("leisure")
        in {"park", "garden", "playground", "sports_centre", "pitch", "nature_reserve"}
        or tags.get("tourism") in {"attraction", "museum", "gallery"}
        or amenity in {"restaurant", "cafe", "library", "theatre", "community_centre"}
        or landuse in {"recreation_ground", "village_green"}
    ):
        uses.add("leisure")
    return tuple(sorted(uses))


def walking_graph(features):
    """Connect shared vertices of mapped ways, keeping elevated interiors separate."""
    graph = nx.Graph()
    for geom, tags in features:
        if not is_walkable(tags) or geom is None or geom.is_empty or not geom.is_valid:
            continue
        lines = geom.geoms if geom.geom_type == "MultiLineString" else (geom,)
        for line in lines:
            if line.geom_type != "LineString":
                continue
            coords = [(x, y) for x, y, *_ in line.coords]
            level = tags.get("layer", "0")
            if level == "0" and tags.get("bridge") not in (None, "no"):
                level = "bridge"
            if level == "0" and tags.get("tunnel") not in (None, "no"):
                level = "tunnel"
            vertices = [
                (*coord, "0" if index in (0, len(coords) - 1) else level)
                for index, coord in enumerate(coords)
            ]
            shelter = shelter_state(tags)
            for start, end in zip(vertices, vertices[1:]):
                length = hypot(start[0] - end[0], start[1] - end[1])
                if length <= 0:
                    continue
                existing = graph.get_edge_data(start, end)
                state = "uncertain" if existing and existing["shelter"] != shelter else shelter
                graph.add_edge(start, end, length=length, shelter=state)
    return graph
