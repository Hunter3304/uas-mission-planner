"""Ordered flight–cell intersections and unnormalized route exposure."""

from dataclasses import dataclass
from math import isfinite

import numpy as np
from shapely import LineString, Point
from shapely.ops import substring


@dataclass(frozen=True)
class Piece:
    start_m: float
    end_m: float
    cell_id: str | None
    status: str


@dataclass(frozen=True)
class RouteScore:
    distance_m: float
    duration_s: float
    exposure_people_m_per_km2: float | None
    known_exposure_people_m_per_km2: float
    unavailable_distance_m: float


def ordered_pieces(line, tree, cell_ids, available, tolerance_m=1e-7):
    """Partition a projected route into ordered, non-overlapping cell intervals."""
    intervals = []
    offset = 0.0
    for a, b in zip(line.coords, list(line.coords)[1:]):
        segment = LineString([a, b])
        if segment.length == 0:
            continue
        hits = []
        for i in tree.query(segment, predicate="intersects"):
            intersection = tree.geometries[i].intersection(segment)
            parts = (
                intersection.geoms if hasattr(intersection, "geoms") else [intersection]
            )
            for part in parts:
                if part.geom_type != "LineString" or part.length <= tolerance_m:
                    continue
                ends = [segment.project(Point(part.coords[k])) for k in (0, -1)]
                hits.append((*sorted(ends), int(i)))
        boundaries = sorted(
            {0.0, segment.length, *(x for lo, hi, _ in hits for x in (lo, hi))}
        )
        cuts = [0.0]
        for x in boundaries[1:-1]:
            if x - cuts[-1] > tolerance_m and segment.length - x > tolerance_m:
                cuts.append(x)
        cuts.append(segment.length)
        for lo, hi in zip(cuts, cuts[1:]):
            middle = (lo + hi) / 2
            owners = [i for start, end, i in hits if start <= middle <= end]
            if len(owners) == 1:
                i = owners[0]
                cell = cell_ids[i]
                status = "known" if available[i] else "unavailable"
            else:
                cell = None
                status = "ambiguous" if owners else "outside"
            intervals.append(Piece(offset + lo, offset + hi, cell, status))
        offset += segment.length
    if not intervals:
        raise ValueError("Flight geometry must have positive length.")
    return intervals


def route_pieces(arcs, segments):
    """Assemble pieces in travel order from oriented (edge ID, reverse) pairs."""
    pieces = []
    offset = 0.0
    for edge_id, reverse in arcs:
        edge = segments[edge_id]
        length = edge[-1].end_m
        if reverse:
            oriented = (
                Piece(length - p.end_m, length - p.start_m, p.cell_id, p.status)
                for p in reversed(edge)
            )
        else:
            oriented = iter(edge)
        pieces.extend(
            Piece(offset + p.start_m, offset + p.end_m, p.cell_id, p.status)
            for p in oriented
        )
        offset += length
    return pieces


def evaluate(pieces, density, windows, departure_s, speed_m_s, *, traversal):
    """Score one model using local seconds since midnight and metres per second.

    Density is indexed by cell and window; windows specify cyclic minute bounds.
    Unknown distance is returned separately and makes total exposure unavailable.
    """
    if not isfinite(departure_s) or not isfinite(speed_m_s) or speed_m_s <= 0:
        raise ValueError("A finite departure and positive finite speed are required.")
    day = 86400
    ordered = sorted(
        ((start * 60, end * 60, key) for key, (start, end) in windows.items())
    )
    if (
        not ordered
        or ordered[-1][1] != ordered[0][0] + day
        or any(start >= end for start, end, _ in ordered)
        or any(a[1] != b[0] for a, b in zip(ordered, ordered[1:]))
    ):
        raise ValueError("Windows must partition one cyclic clock day.")
    base = ordered[0][0]
    departure = (departure_s - base) % day + base
    ends = np.array([end - base for _, end, _ in ordered])

    def window(at):
        cycle, position = divmod(at - base, day)
        index = int(np.searchsorted(ends, position, side="right"))
        return ordered[index][2], base + cycle * day + ends[index]

    static_key = window(departure)[0]
    exposure = unknown = distance = 0.0
    for p in pieces:
        if (
            not np.isclose(p.start_m, distance, atol=1e-7, rtol=0)
            or p.end_m <= p.start_m
        ):
            raise ValueError(
                "Ordered flight pieces must have positive lengths and close without gaps."
            )
        distance = p.end_m
        if p.status != "known":
            unknown += p.end_m - p.start_m
            continue
        cursor = p.start_m
        while cursor < p.end_m:
            key, stop = (
                window(departure + cursor / speed_m_s)
                if traversal
                else (static_key, None)
            )
            limit = (
                p.end_m
                if stop is None
                else min(p.end_m, (stop - departure) * speed_m_s)
            )
            if limit <= cursor:
                # The exact boundary can round back into the previous clock interval.
                key, stop = window(np.nextafter(departure + cursor / speed_m_s, np.inf))
                limit = min(p.end_m, (stop - departure) * speed_m_s)
                if limit <= cursor:
                    raise ArithmeticError("Clock partition did not advance.")
            value = density.at[p.cell_id, key]
            if np.isfinite(value) and value >= 0:
                exposure += (limit - cursor) * value
            else:
                unknown += limit - cursor
            cursor = limit
    if distance <= 0:
        raise ValueError("A route must have positive distance.")
    return RouteScore(
        distance,
        distance / speed_m_s,
        exposure if unknown == 0 else None,
        exposure,
        unknown,
    )


def direct_geometry_score(
    line, tree, cell_ids, density, windows, departure_s, speed, *, traversal
):
    """Independent window-first geometry overlay for a fully assessable route."""
    distance = line.length
    stops = [0.0, distance]
    if traversal:
        end = departure_s + distance / speed
        for day in range(int(departure_s // 86400) - 1, int(end // 86400) + 2):
            for start, _ in windows.values():
                clock = day * 86400 + start * 60
                if departure_s < clock < end:
                    stops.append((clock - departure_s) * speed)
    exposure = 0.0
    for lo, hi in zip(sorted(stops), sorted(stops)[1:]):
        segment = substring(line, lo, hi)
        clock = (departure_s + ((lo + hi) / 2 / speed if traversal else 0)) % 86400
        key = next(
            key
            for key, (a, b) in windows.items()
            if (clock - a * 60) % 86400 < (b - a) * 60
        )
        # Split into primitive segments to preserve multiplicity on retraced edges.
        for a, b in zip(segment.coords, list(segment.coords)[1:]):
            leg = LineString([a, b])
            length = 0.0
            for i in tree.query(leg, predicate="intersects"):
                overlap = leg.intersection(tree.geometries[i]).length
                if overlap > 1e-7:
                    value = density.at[cell_ids[i], key]
                    if not np.isfinite(value) or value < 0:
                        raise ValueError("Direct scorer found unavailable exposure.")
                    length += overlap
                    exposure += overlap * value
            if not np.isclose(length, leg.length, atol=1e-6, rtol=0):
                raise ValueError(
                    "Direct scorer has incomplete or overlapping coverage."
                )
    return exposure


def split_score(route, before, after, cut):
    """Vectorized one-boundary integral of O.1 ordered pieces, all four fields."""
    if before == after or cut >= route["length"]:
        return route["static"][before].copy()
    if cut <= 0:
        return route["static"][after].copy()
    left = np.maximum(0, np.minimum(route["end"], cut) - route["start"])
    right = (route["end"] - route["start"]) - left
    return left @ route["values"][:, before, :] + right @ route["values"][:, after, :]
