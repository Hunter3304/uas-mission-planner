"""Compatibility import for flight.route_search.route_exposure."""

import sys

from uas_planner.flight.route_search import route_exposure

sys.modules[__name__] = route_exposure
