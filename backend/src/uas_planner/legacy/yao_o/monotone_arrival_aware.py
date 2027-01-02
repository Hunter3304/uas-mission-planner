"""Compatibility import for flight.route_search.monotone_arrival_aware."""

import sys

from uas_planner.flight.route_search import monotone_arrival_aware

sys.modules[__name__] = monotone_arrival_aware
