"""Compatibility import for pedestrian.destinations.attractiveness_full."""

import sys

from uas_planner.pedestrian.destinations import attractiveness_full

sys.modules[__name__] = attractiveness_full
