from math import nan

from uas_planner.acquisition.route_exposure_replay import _DensityLookup
from uas_planner.core.flight_exposure import ScoredFlightGraph
from uas_planner.core.flight_graph import FlightGraph
from uas_planner.core.mid_profiles import WINDOWS
from uas_planner.core.static_pareto import solve_static_pareto
from uas_planner.flight.route_search.route_exposure import Piece, evaluate


def test_reference_exposure_switches_at_window_boundary_and_keeps_missing_coverage():
    pieces = [Piece(0, 60, "grid", "known")]
    density = _DensityLookup({("grid", "13-16"): 10, ("grid", "16-19"): 20})
    departure = 16 * 3600 - 30

    static = evaluate(pieces, density, WINDOWS, departure, 1, traversal=False)
    timed = evaluate(pieces, density, WINDOWS, departure, 1, traversal=True)
    assert static.exposure_people_m_per_km2 == 600
    assert timed.exposure_people_m_per_km2 == 900

    density["grid", "16-19"] = nan
    partial = evaluate(pieces, density, WINDOWS, departure, 1, traversal=True)
    assert partial.exposure_people_m_per_km2 is None
    assert partial.known_exposure_people_m_per_km2 == 300
    assert partial.unavailable_distance_m == 30


def test_static_pareto_returns_tradeoff_and_ignores_unscored_edge():
    graph = FlightGraph(
        {"start": (0, 0), "a": (1, 0), "b": (1, 1), "end": (2, 0)},
        {},
        (),
        "EPSG:25832",
    )
    scored = ScoredFlightGraph(
        [("start", "a", 1, 5), ("a", "end", 1, 5), ("start", "b", 2, 1.5), ("b", "end", 3, 1.5)],
        [("start", "end")],
        {("a", "start"): 9, ("a", "end"): 9, ("b", "start"): 1, ("b", "end"): 0},
    )

    result = solve_static_pareto(graph, scored)

    assert result.complete and result.status == "success"
    assert [(r.nodes, r.length_m, r.pedestrian_exposure_m) for r in result.routes] == [
        (("start", "a", "end"), 2, 18),
        (("start", "b", "end"), 5, 1),
    ]
