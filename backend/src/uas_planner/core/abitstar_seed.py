"""Compatibility import for flight.abitstar_seed."""

import sys

from uas_planner.flight import abitstar_seed

sys.modules[__name__] = abitstar_seed
