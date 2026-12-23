"""Compatibility import for flight.routing."""

import sys

from uas_planner.flight import routing

sys.modules[__name__] = routing
