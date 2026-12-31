"""Compatibility import for pedestrian.network.inputs."""

import sys

from uas_planner.pedestrian.network import inputs

sys.modules[__name__] = inputs
