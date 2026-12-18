import pytest

from uas_planner.core import flight_solve
from uas_planner.core.flight_solve import search_graph

POSITIONS = {"s": (0, 0), "m": (1, 0), "t": (2, 0)}
DISTANCE_EDGES = [("s", "t", 2), ("s", "m", 1.0000002), ("m", "t", 0.9999995)]
RISK_EDGES = [("s", "t", 2, 2), ("s", "m", 1, 1.0000002), ("m", "t", 1, 0.9999995)]


@pytest.mark.parametrize(
    ("objective", "edges", "length"),
    [
        ("risk", RISK_EDGES, 2.0),
        ("distance", DISTANCE_EDGES, 1.9999997),
    ],
)
def test_astar_returns_optimum_within_edge_validation_tolerance(objective, edges, length):
    results = [
        search_graph(
            POSITIONS, edges, "s", "t", algorithm=method, objective=objective, distance_weight=1
        )
        for method in ("astar", "dijkstra")
    ]
    edge_costs = [edge[-1] for edge in edges]
    optimum = min(edge_costs[0], sum(edge_costs[1:]))
    assert results[0] == results[1]
    assert results[0]["status"] == "success"
    assert results[0]["nodes"] == ["s", "m", "t"]
    assert results[0]["objective_cost"] == pytest.approx(optimum, abs=1e-12, rel=0)
    assert results[0]["length_m"] == pytest.approx(length, abs=1e-12, rel=0)


def test_astar_keeps_heuristic_for_a_valid_lower_bound():
    positions = {**POSITIONS, "detour": (0, 0.5)}
    edges = [("s", "m", 1, 0.5), ("m", "t", 1, 0.5), ("s", "detour", 0.5, 0.25)]
    options = {"objective": "risk", "distance_weight": 0.5}
    astar = search_graph(positions, edges, "s", "t", **options)
    dijkstra = search_graph(positions, edges, "s", "t", algorithm="dijkstra", **options)
    assert astar["nodes"] == dijkstra["nodes"] == ["s", "m", "t"]
    assert astar["objective_cost"] == dijkstra["objective_cost"] == 1
    assert astar["expanded"] < dijkstra["expanded"]


@pytest.mark.parametrize(
    ("objective", "edge", "message"),
    [
        ("distance", ("s", "m", 0.999998), "metric displacement"),
        ("risk", ("s", "m", 1, 0.999998), "distance lower bound"),
    ],
)
def test_edges_outside_validation_tolerance_still_fail(objective, edge, message):
    with pytest.raises(ValueError, match=message):
        search_graph(POSITIONS, [edge], "s", "m", objective=objective, distance_weight=1)


def test_fallback_respects_search_budget_and_deadline(monkeypatch):
    assert search_graph(POSITIONS, DISTANCE_EDGES, "s", "t", max_expansions=2) == {
        "status": "resource_limit",
        "expanded": 2,
    }

    times = iter((0.0, 1.0))
    monkeypatch.setattr(flight_solve, "perf_counter", times.__next__)
    assert search_graph(POSITIONS, DISTANCE_EDGES, "s", "t", deadline=1) == {
        "status": "resource_limit",
        "expanded": 1,
    }
