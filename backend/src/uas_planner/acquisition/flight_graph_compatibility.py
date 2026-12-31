"""Compatibility import for flight.flight_graph_compatibility."""

import sys

from uas_planner.flight import flight_graph_compatibility

sys.modules[__name__] = flight_graph_compatibility
