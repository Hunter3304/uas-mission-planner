"""Compatibility import for flight.flight_interval."""

import sys

from uas_planner.flight import flight_interval

sys.modules[__name__] = flight_interval
