"""Compatibility import for flight.flight_solve."""

import sys

from uas_planner.flight import flight_solve

sys.modules[__name__] = flight_solve
