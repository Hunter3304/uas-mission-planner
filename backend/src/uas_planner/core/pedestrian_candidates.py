"""Compatibility import for pedestrian.destinations.selection."""

import sys

from uas_planner.pedestrian.destinations import selection

sys.modules[__name__] = selection
