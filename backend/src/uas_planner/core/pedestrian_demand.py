"""Compatibility import for pedestrian.demand.adjustment."""

import sys

from uas_planner.pedestrian.demand import adjustment

sys.modules[__name__] = adjustment
