"""Compatibility import for flight.abitstar."""

import sys

from uas_planner.flight import abitstar

sys.modules[__name__] = abitstar
