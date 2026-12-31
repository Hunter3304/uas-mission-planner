"""Compatibility import for pedestrian.network.access."""

import sys

from uas_planner.pedestrian.network import access

sys.modules[__name__] = access
