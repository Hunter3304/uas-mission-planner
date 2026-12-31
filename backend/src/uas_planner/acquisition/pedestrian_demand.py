"""Compatibility import for pedestrian.demand.estimation."""

import sys

from uas_planner.pedestrian.demand import estimation

sys.modules[__name__] = estimation
