from fractions import Fraction

import pytest

from uas_planner.legacy.yao_o.arrival_aware import Arc
from uas_planner.legacy.yao_o.arrival_aware import search as reference_search
from uas_planner.legacy.yao_o.monotone_arrival_aware import MissionContract, search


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
