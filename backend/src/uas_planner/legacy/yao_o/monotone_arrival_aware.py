"""Experimental exact arrival-aware search on a certified monotone horizon."""

from bisect import bisect_left
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count
from time import perf_counter

from .arrival_aware import (
    Incumbents,
    edge_exposure,
    reconstruct,
    shortest_distances,
)
from .arrival_aware import (
    search as reference_search,
)


@dataclass(frozen=True)
class MissionContract:
    """Caller attests to constraints outside the graph/scorer input schema."""

    fixed_graph_and_constraints: bool = False
    no_waiting: bool = False
    upper_budget_only: bool = False


@dataclass(frozen=True)
class Label:
    node: str
    distance: Fraction
    exposure: Fraction
    predecessor: object = None
    arc: object = None


def applicability(graph, departure, speed, windows, density, budget, contract):
    """Check all owned cells in the supplied graph on the full budget horizon."""
    reasons = []
    for condition, reason in (
        (
            contract.fixed_graph_and_constraints,
            "fixed_graph_and_constraints_unverified",
        ),
        (contract.no_waiting, "no_waiting_unverified"),
        (contract.upper_budget_only, "upper_budget_only_unverified"),
    ):
        if not condition:
            reasons.append(reason)

    day = 86400
    exact = (int, Fraction)
    arcs = [arc for outgoing in graph.values() for arc in outgoing]
    cells = {cell for arc in arcs for cell, _ in arc.pieces}
    endpoints = [
        (name, start, stop)
        for name, (start, stop) in windows.items()
        if isinstance(start, exact) and isinstance(stop, exact)
    ]
    layers = sorted((start * 60, stop * 60, name) for name, start, stop in endpoints)
    valid_partition = (
        len(layers) == len(windows)
        and bool(layers)
        and 0 <= layers[0][0] < day
        and layers[-1][1] == layers[0][0] + day
        and all(start < stop for start, stop, _ in layers)
        and all(a[1] == b[0] for a, b in zip(layers, layers[1:]))
    )
    if not valid_partition:
        reasons.append("invalid_cyclic_clock_partition")

    if (
        len({a.name for a in arcs}) != len(arcs)
        or any(
            a.tail != u or a.head not in graph or not a.pieces
            for u, outgoing in graph.items()
            for a in outgoing
        )
        or any(
            not isinstance(length, exact) or length <= 0
            for a in arcs
            for _, length in a.pieces
        )
    ):
        reasons.append("invalid_exact_arc_structure")

    finish = None
    checked = []
    active = set()
    invalid = 0
    decreases = 0
    if (
        not all(isinstance(value, exact) for value in (departure, speed, budget))
        or speed <= 0
        or budget < 0
    ):
        reasons.append("invalid_exact_clock_or_budget")
    else:
        finish = Fraction(departure) + Fraction(budget) / speed
    if finish is not None and valid_partition:
        base = layers[0][0]
        events = sorted(
            (cycle * day + lo, layers[i - 1][2], name)
            for cycle in range((departure - base) // day, (finish - base) // day + 1)
            for i, (lo, _, name) in enumerate(layers)
            if departure < cycle * day + lo <= finish
        )
        initial = next(
            name
            for lo, hi, name in layers
            if lo <= (departure - base) % day + base < hi
        )
        active = {initial, *(after for _, _, after in events)}
        for cell in cells:
            series = density.get(cell, {})
            invalid += sum(
                not isinstance(series.get(key), exact) or series[key] < 0
                for key in active
            )
        if invalid:
            reasons.append("coverage_or_nonnegative_exact_density_unverified")
        else:
            for clock, before, after in events:
                down = sum(
                    density[cell][after] < density[cell][before] for cell in cells
                )
                decreases += down
                checked.append(
                    dict(
                        clock_s=str(clock),
                        before=before,
                        after=after,
                        decreasing_cells=down,
                    )
                )
            if decreases:
                reasons.append("pointwise_decrease_within_budget_horizon")
    return dict(
        enabled=not reasons,
        reasons=reasons,
        departure_s=str(departure),
        horizon_end_s=None if finish is None else str(finish),
        relevant_cells=len(cells),
        active_windows=sorted(active),
        invalid_cell_windows=invalid,
        transitions=checked,
    )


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
    contract=MissionContract(),
    label_limit=None,
):
    """Return one simple route per vector. Capped results are provisional.

    Reference fallback retains the original solver's supported inputs and
    constraints. That solver may reject malformed or unavailable input too.
    """
    if label_limit is not None and label_limit < 1:
        raise ValueError("The label cap must include the initial label.")
    started = perf_counter()
    gate = applicability(graph, departure, speed, windows, density, budget, contract)
    gate_seconds = perf_counter() - started
    if not gate["enabled"]:
        invalid_inputs = {
            "invalid_cyclic_clock_partition",
            "invalid_exact_arc_structure",
            "invalid_exact_clock_or_budget",
            "coverage_or_nonnegative_exact_density_unverified",
        }
        # A reference run on an unscorable route space cannot certify a front.
        if invalid_inputs.intersection(gate["reasons"]):
            raise ValueError(f"No valid scoring inputs for exact fallback: {gate}")
        front, stats = reference_search(
            graph,
            source,
            target,
            departure,
            speed,
            windows,
            density,
            budget,
            simple=True,
            label_limit=label_limit,
        )
        return front, dict(
            stats,
            mode="reference",
            gate=gate,
            gate_seconds=gate_seconds,
            total_seconds=perf_counter() - started,
        )

    departure, speed, budget = map(Fraction, (departure, speed, budget))
    costs = {arc.name: arc.length for outgoing in graph.values() for arc in outgoing}
    remaining = shortest_distances(graph, target, costs, reverse=True)

    @lru_cache(maxsize=4096)
    def score(arc, distance):
        return edge_exposure(arc, departure + distance / speed, speed, windows, density)

    skyline = {u: Incumbents() for u in graph}
    seed = Label(source, Fraction(0), Fraction(0))
    skyline[source].add(seed.distance, seed.exposure, seed)
    serial = count()
    queue = [(seed.distance, seed.exposure, next(serial), seed)]
    generated = inserted = 1
    expanded = pruned = replaced = stale = lower_bound_rejected = 0
    peak_queue = peak_states = states = 1
    complete = True
    while queue and complete:
        _, _, _, current = heappop(queue)
        current_front = skyline[current.node]
        index = bisect_left(current_front.distances, current.distance)
        if (
            index == len(current_front.paths)
            or current_front.paths[index] is not current
        ):
            stale += 1
            continue
        if current.node == target:
            continue
        expanded += 1
        for arc in graph[current.node]:
            distance = current.distance + costs[arc.name]
            if arc.head not in remaining or distance + remaining[arc.head] > budget:
                lower_bound_rejected += 1
                continue
            if label_limit is not None and generated >= label_limit:
                complete = False
                break
            value = current.exposure + score(arc, current.distance)
            generated += 1
            destination = skyline[arc.head]
            if destination.covers(distance, value):
                pruned += 1
                continue
            label = Label(arc.head, distance, value, current, arc)
            previous = len(destination.paths)
            destination.add(distance, value, label)
            replaced += previous + 1 - len(destination.paths)
            states += len(destination.paths) - previous
            inserted += 1
            heappush(queue, (distance, value, next(serial), label))
            peak_queue = max(peak_queue, len(queue))
            peak_states = max(peak_states, states)

    front = {
        vector: reconstruct(label) for vector, label in skyline[target].routes().items()
    }
    return front, dict(
        mode="monotone",
        gate=gate,
        gate_seconds=gate_seconds,
        total_seconds=perf_counter() - started,
        generated=generated,
        inserted=inserted,
        expanded=expanded,
        dominance_pruned=pruned,
        dominance_replaced=replaced,
        stale=stale,
        lower_bound_rejected=lower_bound_rejected,
        peak_queue=peak_queue,
        peak_states=peak_states,
        queue_exhausted=complete,
        certified_exact_front=complete,
    )
