"""Static graph solvers extracted from the verified O notebook.

The historical cells remain available for replay. Exact integer arithmetic,
dominance and deterministic tie-breaking retain the original definitions.
"""

from collections import defaultdict
from fractions import Fraction
from heapq import heappop, heappush
from itertools import count


def validate_graph(graph, source, target):
    assert source in graph and target in graph and source != target
    for u, edges in graph.items():
        assert len({v for v, _, _ in edges}) == len(edges), "Parallel edges not supported"
        for v, length, exposure in edges:
            assert v in graph and isinstance(length, int) and length > 0
            assert isinstance(exposure, int) and exposure >= 0


def weakly_dominates(a, b):
    return a[0] <= b[0] and a[1] <= b[1]


def pareto_vectors(vectors):
    # Exact 2D minimization; one representative per objective vector.
    result, best_e = [], float("inf")
    for distance, e in sorted(set(vectors)):
        if e < best_e:
            result.append((distance, e))
            best_e = e
    return result


def label_setting(graph, source, target, *, observe=None):
    validate_graph(graph, source, target)
    serial = count()
    # label id -> (vertex, length, exposure, predecessor id)
    records = {}
    active = defaultdict(set)
    queue = []
    expanded = generated = rejected = removed = 0

    def insert(u, distance, e, parent):
        nonlocal generated, rejected, removed
        generated += 1
        z = (distance, e)
        if any(weakly_dominates(records[i][1:3], z) for i in active[u]):
            rejected += 1
            return
        for i in list(active[u]):
            if weakly_dominates(z, records[i][1:3]):
                active[u].remove(i)
                removed += 1
        i = next(serial)
        records[i] = (u, distance, e, parent)
        active[u].add(i)
        heappush(queue, (distance, e, i))
        if observe is not None:
            observe(len(active[u]))

    insert(source, 0, 0, None)
    while queue:
        distance, e, i = heappop(queue)
        u, _, _, _ = records[i]
        if i not in active[u] or u == target:
            continue
        if any(weakly_dominates(records[j][1:3], (distance, e)) for j in active[target]):
            continue
        expanded += 1
        for v, dl, de in graph[u]:
            insert(v, distance + dl, e + de, i)
    solutions = {}
    for i in active[target]:
        z = records[i][1:3]
        path = []
        while i is not None:
            u, _, _, i = records[i]
            path.append(u)
        solutions[z] = tuple(reversed(path))
    return solutions, {
        "expanded": expanded,
        "generated": generated,
        "rejected": rejected,
        "removed": removed,
        "stored": len(records),
    }


def weighted_astar(graph, source, target, weight, lower_bound=None):
    # Exact integer scalarization for rational omega; lexicographic tie-break by L,E.
    w = Fraction(weight)
    assert 0 <= w <= 1
    a, b = w.denominator - w.numerator, w.numerator
    h = lower_bound or (lambda u: 0)
    serial = count()
    best = {source: (0, 0, 0)}
    queue = [(a * h(source), 0, 0, 0, next(serial), source, (source,))]
    expanded = 0
    incumbent = None
    while queue:
        f, cost, distance, e, _, u, path = heappop(queue)
        if incumbent is not None and f > incumbent[0]:
            break
        if best.get(u) != (cost, distance, e):
            continue
        if u == target:
            if incumbent is None or (cost, distance, e) < incumbent[:3]:
                incumbent = (cost, distance, e, path)
            continue
        expanded += 1
        for v, dl, de in graph[u]:
            z = (cost + a * dl + b * de, distance + dl, e + de)
            if v not in best or z < best[v]:
                best[v] = z
                heappush(queue, (z[0] + a * h(v), *z, next(serial), v, path + (v,)))
    if incumbent is None:
        return {}, {"expanded": expanded}
    return {(incumbent[1], incumbent[2]): incumbent[3]}, {"expanded": expanded}


def epsilon_resource_search(graph, source, target):
    # One expanded-state Dijkstra computes all integer exposure budgets up to
    # the exposure of a shortest-length path, sufficient for the entire front.
    shortest, stats = weighted_astar(graph, source, target, Fraction(0))
    if not shortest:
        return {}, {"expanded": stats["expanded"], "budget": 0}
    bound = next(iter(shortest))[1]
    serial = count()
    start = (source, 0)
    best = {start: 0}
    parent = {start: None}
    queue = [(0, next(serial), start)]
    expanded = stats["expanded"]
    while queue:
        distance, _, state = heappop(queue)
        if best[state] != distance:
            continue
        u, e = state
        if u == target:
            continue
        expanded += 1
        for v, dl, de in graph[u]:
            en = e + de
            if en > bound:
                continue
            nxt = (v, en)
            if distance + dl < best.get(nxt, float("inf")):
                best[nxt] = distance + dl
                parent[nxt] = state
                heappush(queue, (distance + dl, next(serial), nxt))
    solutions = {}
    for distance, e in pareto_vectors(
        (distance, e) for (u, e), distance in best.items() if u == target
    ):
        path, state = [], (target, e)
        while state is not None:
            path.append(state[0])
            state = parent[state]
        solutions[(distance, e)] = tuple(reversed(path))
    return solutions, {"expanded": expanded, "budget": bound, "stored": len(best)}
