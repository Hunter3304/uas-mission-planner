"""Compatibility import for flight.flight_exposure."""

import sys

from uas_planner.flight import flight_exposure

sys.modules[__name__] = flight_exposure
