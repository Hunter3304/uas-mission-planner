"""Compatibility import for pedestrian.destinations.assignment."""

import sys

from uas_planner.pedestrian.destinations import assignment

sys.modules[__name__] = assignment
