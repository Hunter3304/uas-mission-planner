"""Compatibility imports for the directed walking network."""

from uas_planner.pedestrian.artifacts.network import load_walking_network as load_walking_network
from uas_planner.pedestrian.network.access import floor_label as floor_label
from uas_planner.pedestrian.network.attachments import (
    attach_walking_endpoints as attach_walking_endpoints,
)
from uas_planner.pedestrian.network.attachments import (
    nearest_ground as nearest_ground,
)
from uas_planner.pedestrian.network.attachments import (
    terminal as terminal,
)
from uas_planner.pedestrian.network.directed import (
    decode_walking_graph as decode_walking_graph,
)
from uas_planner.pedestrian.network.directed import (
    validate_graph_topology as validate_graph_topology,
)
