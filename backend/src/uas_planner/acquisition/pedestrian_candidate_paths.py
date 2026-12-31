"""Compatibility import for pedestrian.destinations.candidates."""

import sys

from uas_planner.pedestrian.destinations import candidates

sys.modules[__name__] = candidates
