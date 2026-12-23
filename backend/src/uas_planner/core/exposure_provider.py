"""Compatibility import for pedestrian.exposure.profiles."""

import sys

from uas_planner.pedestrian.exposure import profiles

sys.modules[__name__] = profiles
