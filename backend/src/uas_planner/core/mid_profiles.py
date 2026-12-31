"""Compatibility import for pedestrian.exposure.mit."""

import sys

from uas_planner.pedestrian.exposure import mit

sys.modules[__name__] = mit
