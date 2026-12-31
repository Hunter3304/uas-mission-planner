"""Compatibility import for pedestrian.exposure.profile_package."""

import sys

from uas_planner.pedestrian.exposure import profile_package

sys.modules[__name__] = profile_package
