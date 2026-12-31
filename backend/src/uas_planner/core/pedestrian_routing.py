"""Compatibility import for flight.pedestrian_routing."""

import sys

from uas_planner.flight import pedestrian_routing

sys.modules[__name__] = pedestrian_routing
