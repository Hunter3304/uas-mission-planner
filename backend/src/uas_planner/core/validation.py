"""Validate numeric inputs shared by planners."""

from math import isfinite


def nonnegative(value, name):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not isfinite(value):
        raise ValueError(f"{name} must be a finite nonnegative number.")
    if value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number.")
    return float(value)
