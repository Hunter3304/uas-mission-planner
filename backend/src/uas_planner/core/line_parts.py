"""Split straight metric edges without double-counting shared boundaries."""

from shapely import Point


def _lines(geometry):
    if geometry.is_empty:
        return
    if geometry.geom_type == "LineString":
        yield geometry
    elif hasattr(geometry, "geoms"):
        for part in geometry.geoms:
            yield from _lines(part)


def partition_line(line, cells):
    """Assign overlaps in the caller's priority order and retain uncovered gaps."""
    remaining = line
    intervals = []

    def add(geometry, cell):
        for part in _lines(geometry):
            start = line.project(Point(part.coords[0]))
            end = line.project(Point(part.coords[-1]))
            if start != end:
                intervals.append((min(start, end), max(start, end), cell))

    for cell, polygon in cells:
        add(remaining.intersection(polygon), cell)
        remaining = remaining.difference(polygon)
        if remaining.is_empty:
            break
    add(remaining, None)
    return sorted(intervals, key=lambda item: item[:2])
