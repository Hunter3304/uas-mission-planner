"""Compatibility import for flight.route_search.route_optimization."""

import sys

from uas_planner.flight.route_search import route_optimization

sys.modules[__name__] = route_optimization
