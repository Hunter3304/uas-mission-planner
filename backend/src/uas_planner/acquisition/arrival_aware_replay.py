"""Compatibility import for flight.arrival_aware_replay."""

import sys

from uas_planner.flight import arrival_aware_replay

sys.modules[__name__] = arrival_aware_replay
