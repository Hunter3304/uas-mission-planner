"""Compatibility import for pedestrian.network.physical."""

import sys

from uas_planner.pedestrian.network import physical

sys.modules[__name__] = physical
