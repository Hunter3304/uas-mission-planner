from datetime import datetime
from fractions import Fraction
from zoneinfo import ZoneInfo

import pytest
from shapely.geometry import LineString

from uas_planner.flight.arrival_aware_replay import _route_report
from uas_planner.flight.route_search.arrival_aware import Arc, edge_exposure
from uas_planner.flight.route_search.arrival_aware import search as reference_search
from uas_planner.flight.route_search.monotone_arrival_aware import MissionContract, search
from uas_planner.pedestrian.exposure.mit import WINDOWS


@pytest.mark.parametrize(("night", "mode"), [(3, "monotone"), (1, "reference")])
def test_midnight_front_agrees_with_reference(night, mode):
    graph = {"s": [Arc("a", "s", "t", (("cell", 2),))], "t": []}
    windows = {"night": (0, 60), "day": (60, 1440)}
    density = {"cell": {"night": night, "day": 2}}
    args = (graph, "s", "t", 86399, 1, windows, density, 2)

    front, stats = search(*args, contract=MissionContract(True, True, True))
    reference, _ = reference_search(*args, simple=True)

    assert front == reference == {(2, Fraction(2 + night)): ("a",)}
    assert stats["mode"] == mode and stats["queue_exhausted"]


def test_missing_density_and_capped_search():
    graph = {"s": [Arc("a", "s", "t", (("cell", 2),))], "t": []}
    windows = {"all": (0, 1440)}
    contract = MissionContract(True, True, True)
    with pytest.raises(ValueError, match="No valid scoring inputs"):
        search(graph, "s", "t", 0, 1, windows, {}, 2, contract=contract)

    _, stats = search(
        graph,
        "s",
        "t",
        0,
        1,
        windows,
        {"cell": {"all": 1}},
        2,
        contract=contract,
        label_limit=1,
    )
    assert not stats["queue_exhausted"]


def test_window_switch_inside_an_edge_changes_the_search_and_route_report():
    departure = Fraction(15 * 3600 + 59 * 60 + 30)
    speed = Fraction(30)
    length = Fraction(3600)
    crossing = Arc("crossing", "s", "t", (("crossing", length),))
    steady = Arc("steady", "s", "t", (("steady", length),))
    densities = {
        "crossing": {key: 1 if key == "13-16" else 5 for key in WINDOWS},
        "steady": dict.fromkeys(WINDOWS, 3),
    }
    assert edge_exposure(crossing, departure, speed, WINDOWS, densities) == 900 + 2700 * 5
    assert length * densities["crossing"]["13-16"] < length * densities["steady"]["13-16"]
    graph = {"s": [crossing, steady], "t": []}
    args = (graph, "s", "t", departure, speed, WINDOWS, densities, length)
    front, _ = reference_search(*args, simple=True)
    assert front == {(length, length * 3): ("steady",)}
    assert search(*args, contract=MissionContract(True, True, True))[0] == front
    local = datetime(2026, 10, 7, 15, 59, 30, tzinfo=ZoneInfo("Europe/Berlin"))
    report = _route_report(
        ("crossing",),
        {"crossing": crossing},
        {"crossing": ("edge", LineString([(0, 0), (0, 3600)]))},
        departure,
        local,
        speed,
        densities,
        lambda x, y: (x, y),
        playback=True,
    )
    assert report["playback_points"] == [
        {"elapsed_s": 0, "position": (0, 0)},
        {"elapsed_s": 30, "position": (0, 900)},
        {"elapsed_s": 120, "position": (0, 3600)},
    ]
    assert report["window_crossings"] == [
        {
            "at": "2026-10-07T16:00:00+02:00",
            "edge_id": "edge",
            "edge_offset_m": 900.0,
            "route_offset_m": 900.0,
            "position": (0, 900),
            "from_window": "13-16",
            "to_window": "16-19",
        }
    ]
    assert [item["distance_m"] for item in report["traversed_windows"]] == [900, 2700]
    assert sum(item["exposure_people_m_per_km2"] for item in report["traversed_windows"]) == 14400
    ends_at_switch = Arc("boundary", "s", "t", (("crossing", Fraction(900)),))
    assert edge_exposure(ends_at_switch, departure, speed, WINDOWS, densities) == 900
    assert edge_exposure(ends_at_switch, departure + 30, speed, WINDOWS, densities) == 4500
