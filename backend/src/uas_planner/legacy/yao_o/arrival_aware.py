"""Exact rational arrival-aware prototype for bounded verification graphs."""

from bisect import bisect_right
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count
from time import perf_counter


@dataclass(frozen=True)
class Arc:
    name: str
    tail: str
    head: str
    pieces: tuple

    @property
    def length(self):
        return sum(length for _, length in self.pieces)


@dataclass(frozen=True)
class Label:
    node: str
    distance: Fraction
    exposure: Fraction
    visited: frozenset
    predecessor: object = None
    arc: Arc | None = None


def pareto(routes):
    """Keep the strictly improving exposure values in increasing distance order."""
    result = {}
    best = None
    for objectives in sorted(routes):
        exposure = objectives[1]
        if best is None or exposure < best:
            result[objectives] = routes[objectives]
            best = exposure
    return result


def edge_exposure(arc, entry_time, speed, windows, density):
    """Integrate ordered pieces with exact half-open cyclic clock arithmetic."""
    cursor = entry_time
    total = Fraction(0)
    for cell, length in arc.pieces:
        end = cursor + length / speed
        while cursor < end:
            clock = cursor % 86400
            for key, (start, stop) in windows.items():
                elapsed = (clock - start * 60) % 86400
                if elapsed < (stop - start) * 60:
                    interval_end = cursor + (stop - start) * 60 - elapsed
                    break
            else:
                raise ValueError("Clock is outside the configured windows.")
            next_clock = min(end, interval_end)
            total += (next_clock - cursor) * speed * density[cell][key]
            cursor = next_clock
    return total


def reconstruct(label):
    path = []
    while label.arc is not None:
        path.append(label.arc.name)
        label = label.predecessor
    return tuple(reversed(path))


def shortest_distances(graph, origin, costs, *, reverse=False):
    """Shortest-path potential on a relaxation that may revisit vertices."""
    adjacency = {node: [] for node in graph}
    for outgoing in graph.values():
        for arc in outgoing:
            if arc.name in costs:
                a, b = (arc.head, arc.tail) if reverse else (arc.tail, arc.head)
                adjacency[a].append((b, costs[arc.name]))
    distances = {origin: Fraction(0)}
    queue = [(Fraction(0), origin)]
    while queue:
        distance, node = heappop(queue)
        if distance != distances[node]:
            continue
        for neighbor, cost in adjacency[node]:
            candidate = distance + cost
            if candidate < distances.get(neighbor, float("inf")):
                distances[neighbor] = candidate
                heappush(queue, (candidate, neighbor))
    return distances


def exposure_potential(
    graph,
    source,
    target,
    departure,
    speed,
    windows,
    density,
    budget,
    remaining_distance,
    *,
    clock_range=False,
):
    """Shortest sum of independently minimized timed arc exposures.

    Arc cost as a function of its entry clock is continuous and piecewise
    linear. Its slope changes only when an ordered piece endpoint reaches
    a clock boundary. Include the endpoints of the admissible entry range.
    """
    day = 86400
    boundaries = [start * 60 for start, _ in windows.values()]
    lengths = {arc.name: arc.length for outgoing in graph.values() for arc in outgoing}
    earliest = shortest_distances(graph, source, lengths) if clock_range else {}
    costs = {}
    for outgoing in graph.values():
        for arc in outgoing:
            if clock_range:
                if arc.tail not in earliest or arc.head not in remaining_distance:
                    continue
                lo = departure + earliest[arc.tail] / speed
                hi = (
                    departure
                    + (budget - remaining_distance[arc.head] - lengths[arc.name])
                    / speed
                )
                if lo > hi:
                    continue
            else:
                lo, hi = Fraction(0), Fraction(day)
            candidates = {lo, hi}
            offset = Fraction(0)
            for length in (Fraction(0), *(length for _, length in arc.pieces)):
                offset += length / speed
                for boundary in boundaries:
                    phase = boundary - offset
                    first = -((phase - lo) // day)
                    last = (hi - phase) // day
                    candidates.update(phase + day * k for k in range(first, last + 1))
            costs[arc.name] = min(
                edge_exposure(arc, clock, speed, windows, density)
                for clock in candidates
            )
    return shortest_distances(graph, target, costs, reverse=True)


class Incumbents:
    """Feasible terminal skyline, sorted by distance and decreasing exposure."""

    def __init__(self):
        self.distances = []
        self.exposures = []
        self.paths = []

    def covers(self, distance, exposure):
        i = bisect_right(self.distances, distance) - 1
        return i >= 0 and self.exposures[i] <= exposure

    def add(self, distance, exposure, path):
        if self.covers(distance, exposure):
            return
        i = bisect_right(self.distances, distance)
        if i and self.distances[i - 1] == distance:
            i -= 1
        j = i
        while j < len(self.distances) and self.exposures[j] >= exposure:
            j += 1
        self.distances[i:j] = [distance]
        self.exposures[i:j] = [exposure]
        self.paths[i:j] = [path]

    def routes(self):
        return dict(zip(zip(self.distances, self.exposures), self.paths))


def search(
    graph,
    source,
    target,
    departure,
    speed,
    windows,
    density,
    budget,
    *,
    simple,
    remaining_distance=None,
    label_limit=None,
    remaining_exposure=None,
    ordering="distance",
    incumbent_paths=(),
    prune_incumbents=False,
):
    """Return one path per exact nondominated vector for the specified route space.

    The state key contains all information required by future extensions.
    A budget is required even in simple mode to keep the tested spaces explicit.
    Supplied distance and exposure potentials must be admissible. An incumbent
    is eligible only after its full path is checked and scored at traversal time.
    Queue priorities affect expansion order, not certification or termination.
    When the label cap interrupts expansion the returned front is provisional.
    """
    started = perf_counter()
    if ordering not in {"distance", "remaining_distance", "exposure", "combined"}:
        raise ValueError(f"Unknown queue ordering: {ordering}")
    if speed <= 0 or budget < 0:
        raise ValueError(
            "Require positive speed and a finite nonnegative distance budget."
        )
    if any(
        length <= 0
        for edges in graph.values()
        for arc in edges
        for _, length in arc.pieces
    ):
        raise ValueError("Require strictly positive arc-piece lengths.")
    if any(value < 0 for cells in density.values() for value in cells.values()):
        raise ValueError("Exposure densities must be nonnegative.")

    def key(label):
        base = (label.node, label.distance)
        return (*base, label.visited) if simple else base

    def bounds(label):
        dl = (
            remaining_distance.get(label.node, 0)
            if remaining_distance is not None
            else 0
        )
        el = (
            remaining_exposure.get(label.node, 0)
            if remaining_exposure is not None
            else 0
        )
        return label.distance + dl, label.exposure + el

    serial = count()

    def queue_entry(label):
        if ordering == "distance":
            rank = label.distance, label.exposure
        else:
            d, e = bounds(label)
            if ordering == "remaining_distance":
                rank = d, label.exposure
            elif ordering == "exposure":
                rank = e, label.distance
            else:
                # A dimensionless balanced priority. Zero scales fall back to one.
                rank = d / (budget or 1) + e / exposure_scale, d
        return (*rank, next(serial), label)

    exposure_scale = (
        remaining_exposure.get(source, 0) if remaining_exposure is not None else 0
    ) or 1
    seed = Label(
        source, Fraction(0), Fraction(0), frozenset({source}) if simple else frozenset()
    )
    live = {key(seed): seed}
    queue = [queue_entry(seed)]
    generated = inserted = 1
    pruned = replaced = expanded = budget_rejected = revisit_rejected = stale = 0
    peak_queue = peak_states = 1
    terminal = {}
    lower_bound_rejected = incumbent_rejected = incumbent_queue_rejected = 0
    first_discovered_seconds = first_feasible_seconds = None
    seeded_feasible = 0
    incumbents = Incumbents()
    peak_incumbents = 0
    complete = True

    @lru_cache(maxsize=4096)
    def score(arc, entry_time):
        return edge_exposure(arc, entry_time, speed, windows, density)

    if incumbent_paths:
        arc_by_name = {arc.name: arc for outgoing in graph.values() for arc in outgoing}
        for path in incumbent_paths:
            node, distance, exposure = source, Fraction(0), Fraction(0)
            visited = {source}
            for name in path:
                arc = arc_by_name.get(name)
                if (
                    arc is None
                    or arc.tail != node
                    or node == target
                    or (simple and arc.head in visited)
                    or distance + arc.length > budget
                ):
                    break
                exposure += score(arc, departure + distance / speed)
                distance += arc.length
                node = arc.head
                visited.add(node)
            else:
                if node == target:
                    seeded_feasible += 1
                    incumbents.add(distance, exposure, path)
                    peak_incumbents = max(peak_incumbents, len(incumbents.paths))
                    if first_feasible_seconds is None:
                        first_feasible_seconds = perf_counter() - started

    while queue and complete:
        _, _, _, current = heappop(queue)
        if live[key(current)] is not current:
            stale += 1
            continue
        if current.node == target:
            now = perf_counter() - started
            if first_discovered_seconds is None:
                first_discovered_seconds = now
            if first_feasible_seconds is None:
                first_feasible_seconds = now
            path = reconstruct(current)
            if prune_incumbents or seeded_feasible:
                incumbents.add(current.distance, current.exposure, path)
                peak_incumbents = max(peak_incumbents, len(incumbents.paths))
            else:
                terminal.setdefault((current.distance, current.exposure), path)
            continue
        if prune_incumbents and incumbents.covers(*bounds(current)):
            incumbent_queue_rejected += 1
            continue
        expanded += 1
        for arc in graph[current.node]:
            distance = current.distance + arc.length
            if distance > budget:
                budget_rejected += 1
                continue
            if simple and arc.head in current.visited:
                revisit_rejected += 1
                continue
            if (
                remaining_distance is not None
                and distance + remaining_distance[arc.head] > budget
            ):
                lower_bound_rejected += 1
                continue
            if label_limit is not None and generated >= label_limit:
                complete = False
                break
            exposure = current.exposure + score(
                arc, departure + current.distance / speed
            )
            state = Label(
                arc.head,
                distance,
                exposure,
                current.visited | {arc.head} if simple else current.visited,
                current,
                arc,
            )
            generated += 1
            if prune_incumbents and incumbents.covers(*bounds(state)):
                incumbent_rejected += 1
                continue
            state_key = key(state)
            old = live.get(state_key)
            if old is not None and old.exposure <= exposure:
                pruned += 1
                continue
            replaced += int(old is not None)
            inserted += 1
            live[state_key] = state
            heappush(queue, queue_entry(state))
            peak_queue = max(peak_queue, len(queue))
            peak_states = max(peak_states, len(live))
    return (
        incumbents.routes() if prune_incumbents or seeded_feasible else pareto(terminal)
    ), dict(
        generated=generated,
        inserted=inserted,
        retained=len(live),
        pruned=pruned,
        replaced=replaced,
        stale=stale,
        expanded=expanded,
        budget_rejected=budget_rejected,
        revisit_rejected=revisit_rejected,
        peak_queue=peak_queue,
        peak_states=peak_states,
        lower_bound_rejected=lower_bound_rejected,
        edge_score_cache_hits=score.cache_info().hits,
        queue_exhausted=complete,
        incumbent_rejected=incumbent_rejected,
        incumbent_queue_rejected=incumbent_queue_rejected,
        seeded_feasible=seeded_feasible,
        peak_incumbents=peak_incumbents,
        first_discovered_seconds=first_discovered_seconds,
        first_feasible_seconds=first_feasible_seconds,
    )
