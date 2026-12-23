"""Compatibility import for flight.optimization."""

import sys

from uas_planner.flight import optimization

sys.modules[__name__] = optimization
