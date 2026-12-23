"""Compatibility import for pedestrian.destinations.attractiveness."""

import sys

from uas_planner.pedestrian.destinations import attractiveness

sys.modules[__name__] = attractiveness
