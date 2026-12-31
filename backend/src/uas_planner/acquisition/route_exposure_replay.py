"""Compatibility import for flight.route_exposure_replay."""

import sys

from uas_planner.flight import route_exposure_replay

sys.modules[__name__] = route_exposure_replay
