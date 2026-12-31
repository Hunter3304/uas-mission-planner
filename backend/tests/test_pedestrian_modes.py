"""Guard the explicit legacy and directed pedestrian entry points."""

import networkx as nx
import pytest
from shapely.geometry import Point, box

from uas_planner.acquisition.pedestrian import prepare_product
from uas_planner.acquisition.pedestrian_assignment import prepare_assignment
from uas_planner.acquisition.pedestrian_candidate_paths import prepare_candidates
from uas_planner.cli import main
from uas_planner.core import pedestrian_exposure as exposure
from uas_planner.pedestrian.destinations import paths


@pytest.mark.parametrize(
    ("graph", "attachments"),
    [
        (nx.Graph(), ({}, lambda _: None)),
        (nx.MultiGraph(), None),
        (nx.DiGraph(), None),
        (nx.DiGraph(), ({}, lambda _: None)),
        (nx.MultiDiGraph(), None),
    ],
)
def test_assignment_rejects_graph_attachment_mode_mismatch(graph, attachments):
    with pytest.raises(ValueError, match="graph"):
        exposure.assign_walking_paths([], [], graph, [], directed_attachments=attachments)


@pytest.mark.parametrize("attachments", [False, {}, ({},), ({}, None), ([], lambda _: None)])
def test_directed_assignment_rejects_malformed_attachments(attachments):
    with pytest.raises(ValueError, match="mapping and a snap callable"):
        exposure.assign_walking_paths(
            [], [], nx.MultiDiGraph(), [], directed_attachments=attachments
        )


@pytest.mark.parametrize("graph", [nx.MultiGraph(), nx.DiGraph(), nx.MultiDiGraph()])
def test_legacy_snapper_rejects_nonlegacy_graphs(graph):
    with pytest.raises(ValueError, match="undirected simple graph"):
        exposure.surface_node_snapper(graph)


@pytest.mark.parametrize(
    "node",
    [
        "1@0",
        (0, 0),
        (0, 0, "0", "extra"),
        (0, 0, "1", "0", "0"),
        (0, 0, 0),
        (float("inf"), 0, "0"),
        ("0", 0, "0"),
        (True, 0, "0"),
    ],
)
def test_legacy_snapper_rejects_invalid_nodes_even_if_not_on_surface(node):
    graph = nx.Graph()
    graph.add_node(node)
    with pytest.raises(ValueError, match="layer"):
        exposure.surface_node_snapper(graph)


def test_legacy_snapper_preserves_historical_ties_and_threshold():
    graph = nx.Graph()
    graph.add_nodes_from([(150, 0, "0"), (-150, 0, "0"), (0, 0, "bridge")])
    nodes, snap = exposure.surface_node_snapper(graph)
    assert nodes == [(-150, 0, "0"), (150, 0, "0")]
    assert snap(Point(0, 0)) == nodes[0]
    assert snap(Point(0, 1)) is None


def test_directed_assignment_bypasses_legacy_snapper(monkeypatch):
    def forbidden(*args):
        pytest.fail("Directed assignment called the legacy surface snapper")

    monkeypatch.setattr(paths, "surface_node_snapper", forbidden)
    origin = (0, 0, "1", "0", "0")
    destination = (10, 0, "2", "0", "0")
    graph = nx.MultiDiGraph()
    graph.add_edge(origin, destination, length=10, shelter="outdoor")
    mapping, visited = {}, []
    unavailable, diagnostics, unassigned, _ = exposure.assign_walking_paths(
        [(box(-1, -1, 1, 1), "cell", 5)],
        [3],
        graph,
        [(destination, ["work"])],
        directed_attachments=({origin: "1@0", destination: "2@0"}, lambda _: origin),
        capture_origin=mapping.__setitem__,
        visit_origin=lambda *args: visited.append(args),
    )
    assert mapping == {"cell": "1@0"}
    assert diagnostics["residential_origin_nodes"] == 1
    assert not unavailable and not unassigned
    assert len(visited) == 1
    assert visited[0][0] == origin
    assert visited[0][-1] == 3


@pytest.mark.parametrize(
    ("walking_network", "legacy"),
    [
        (None, False),
        ("network", True),
        (None, None),
        (None, 1),
        ("network", 0),
        (None, "true"),
        ("network", "false"),
    ],
)
def test_candidates_reject_invalid_mode_before_reading_inputs(walking_network, legacy):
    with pytest.raises(ValueError, match="Boolean|exactly one"):
        prepare_candidates(
            "missing", "missing", walking_network=walking_network, legacy_walking_network=legacy
        )


@pytest.mark.parametrize("legacy", [False, None, 1, "true"])
def test_historical_python_interfaces_require_explicit_true(legacy):
    with pytest.raises(ValueError, match="legacy_walking_network=True"):
        prepare_assignment("missing", "missing", legacy_walking_network=legacy)
    with pytest.raises(ValueError, match="legacy_walking_network=True"):
        prepare_product(
            "missing",
            "missing",
            "missing",
            boundary_release="fixture",
            legacy_walking_network=legacy,
        )


@pytest.mark.parametrize(
    "command",
    [
        ["study-pedestrian-assign", "missing", "--demand-bundle", "missing"],
        [
            "study-pedestrian-prepare",
            "missing",
            "--mid-workbook",
            "missing",
            "--boundaries",
            "missing",
            "--boundary-release",
            "fixture",
        ],
    ],
)
def test_historical_cli_requires_explicit_legacy_flag(command, capsys):
    with pytest.raises(SystemExit) as exc:
        main(command)
    assert exc.value.code == 2
    assert "--legacy-walking-network" in capsys.readouterr().err


def test_preparation_cli_forwards_explicit_legacy_flag(monkeypatch, capsys):
    from uas_planner.acquisition import pedestrian

    received = {}

    def prepare(*args, **kwargs):
        received.update(kwargs)
        return {"artifact_version": "fixture"}

    monkeypatch.setattr(pedestrian, "prepare_product", prepare)
    assert (
        main(
            [
                "study-pedestrian-prepare",
                "fixture",
                "--mid-workbook",
                "fixture",
                "--boundaries",
                "fixture",
                "--boundary-release",
                "fixture",
                "--legacy-walking-network",
            ]
        )
        == 0
    )
    assert received["legacy_walking_network"] is True
    assert "fixture" in capsys.readouterr().out
