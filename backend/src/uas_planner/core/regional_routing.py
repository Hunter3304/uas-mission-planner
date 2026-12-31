"""Compatibility import for flight.regional_routing."""

import sys

from uas_planner.flight import regional_routing

sys.modules[__name__] = regional_routing
