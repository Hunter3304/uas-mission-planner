"""Compatibility import for flight.static_pareto."""

import sys

from uas_planner.flight import static_pareto

sys.modules[__name__] = static_pareto
