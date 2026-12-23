"""Compatibility import for flight.flight_graph."""

import sys

from uas_planner.flight import flight_graph

sys.modules[__name__] = flight_graph
