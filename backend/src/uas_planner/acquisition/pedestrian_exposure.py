"""Compatibility import for pedestrian.exposure.estimation."""

import sys

from uas_planner.pedestrian.exposure import estimation

sys.modules[__name__] = estimation
