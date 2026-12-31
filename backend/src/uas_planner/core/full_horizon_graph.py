"""Compatibility import for flight.full_horizon_graph."""

import sys

from uas_planner.flight import full_horizon_graph

sys.modules[__name__] = full_horizon_graph
