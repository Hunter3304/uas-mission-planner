"""Bounds for the regional search grid."""

from math import isfinite

MAX_GRID_CELLS = 10000


def validate_cell_size(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError("Grid cell size must be a finite positive number of metres.")
    if value <= 0:
        raise ValueError("Grid cell size must be positive.")
    return float(value)
