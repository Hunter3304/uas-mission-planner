"""Compatibility import for flight.route_search.arrival_aware."""

import sys

from uas_planner.flight.route_search import arrival_aware

sys.modules[__name__] = arrival_aware
