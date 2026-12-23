"""Compatibility import for pedestrian.demand.inputs."""

import sys

from uas_planner.pedestrian.demand import inputs

sys.modules[__name__] = inputs
