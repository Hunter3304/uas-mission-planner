"""Source-ref fixtures for the experimental WP1 walking network."""

import importlib
import json
import sys
from hashlib import sha256
from pathlib import Path

import networkx as nx
import pytest


@pytest.fixture
def builder(monkeypatch):
    root = Path(__file__).resolve().parents[2]
    monkeypatch.syspath_prepend(str(root / "doc/experiments/iteration-027/v3"))
    return importlib.import_module("build_network")


@pytest.fixture
def build_wp1(builder):
    return builder.build_wp1


def source(ways, *, tags=None, coincident=None, decisions=()):
    refs = {node for nodes, _ in ways.values() for node in nodes}
    return {
        "source_ways": ways,
        "source_nodes": {
            str(node): [
                97_000_000 + 100 * (coincident or {}).get(node, node),
                523_800_000,
                (tags or {}).get(node, {}),
            ]
            for node in refs
        },
        "decisions": decisions,
    }


def physical_edges(graph):
    return {
        key: (start[0], end[0], data["shelter"])
        for start, end, key, data in graph.edges(keys=True, data=True)
        if "way" in data
    }


def reachable(graph, start, end):
    return any(
        nx.has_path(graph, a, b) for a in graph if a[0] == start for b in graph if b[0] == end
    )


@pytest.mark.parametrize(
    ("tags", "expected", "reason"),
    [
        ({"foot:backward": "no"}, {1}, "blocked_access"),
        ({"foot:forward": "no"}, {-1}, "blocked_access"),
        ({"foot": "no", "foot:forward": "yes"}, {1}, "blocked_access"),
        ({"access": "private", "foot": "permissive"}, {1, -1}, None),
        ({"access": "yes", "foot": "private"}, set(), "blocked_access"),
        ({"access:backward": "no"}, {1}, "blocked_access"),
        ({"access:backward": "no", "foot": "yes"}, {1, -1}, None),
        ({"oneway": "yes", "vehicle:forward": "no"}, {1, -1}, None),
        ({"oneway:foot": "-1"}, {-1}, "blocked_oneway"),
        ({"oneway:foot": "yes", "foot:backward": "yes"}, {1}, "review_direction_conflict"),
        ({"oneway:foot": "sometimes"}, set(), "review_unsupported_oneway"),
        ({"oneway:foot:conditional": "yes @ (Mo)"}, set(), "review_conditional_access"),
        ({"foot:forward:conditional": "no @ (Mo)"}, set(), "review_conditional_access"),
        ({"foot": "destination"}, set(), "review_context_dependent_access"),
        ({"foot": "use_sidepath"}, set(), "review_context_dependent_access"),
        ({"foot": "unknown"}, set(), "review_unsupported_access"),
        ({"conveying": "forward"}, set(), "review_conveying"),
    ],
)
def test_directed_access(build_wp1, tags, expected, reason):
    ways = {"10": ([1, 2], {"highway": "footway", **tags})}
    graph, _, access = build_wp1(source(ways))
    oriented = {1: ("1", "2", "outdoor"), -1: ("2", "1", "outdoor")}
    assert physical_edges(graph) == {f"10:0:{sign}": oriented[sign] for sign in expected}
    decisions = {(sign, status) for kind, _, sign, status in access if kind == "way"}
    assert decisions == {(sign, "allowed" if sign in expected else reason) for sign in (1, -1)}


@pytest.mark.parametrize(
    ("tags", "status"),
    [
        ({"foot": "no", "access": "yes"}, "blocked_access"),
        ({"foot": "yes", "access": "private", "barrier": "gate"}, "allowed"),
        ({"barrier": "gate", "foot": "yes", "locked": "yes"}, "blocked_locked_access"),
        ({"barrier": "gate"}, "review_barrier"),
        ({"barrier": "bollard"}, "allowed"),
        ({"highway": "crossing", "barrier": "gate"}, "review_barrier"),
        ({"foot": "yes", "access:conditional": "no @ (Mo)"}, "review_conditional_access"),
        ({"foot:forward": "no"}, "review_directional_node_access"),
    ],
)
def test_shared_node_access(build_wp1, tags, status):
    ways = {"10": ([1, 2], {"highway": "footway"}), "11": ([2, 3], {"highway": "footway"})}
    graph, _, access = build_wp1(source(ways, tags={2: tags}))
    assert ("node", "2", None, status) in access
    assert reachable(graph, "1", "3") == (status == "allowed")
    if status != "allowed":
        assert all(state[0] != "2" for state in graph)


@pytest.mark.parametrize(
    ("second", "node_tags", "reason"),
    [
        ({"level": "0;1", "incline": "up"}, {}, "blocked_different_landings"),
        ({"level": "1;0", "incline": "+8%"}, {}, "blocked_different_landings"),
        ({"level": "1;0", "incline": "-8%"}, {}, "same_vertical_landing"),
        ({"level": "1;0", "incline": "down"}, {"level": "0"}, "review_unresolved_landing"),
        ({"level": "0;1", "incline": "yes"}, {}, "review_unresolved_landing"),
        ({"level": "0;1", "incline": "yes"}, {"level": "1"}, "same_vertical_landing"),
        ({"level": "1"}, {}, "matched_vertical_landing"),
        ({"level": "0"}, {}, "blocked_different_landings"),
    ],
)
def test_untagged_ramp_uses_landing_checks(build_wp1, second, node_tags, reason):
    ways = {
        "10": ([1, 2], {"highway": "footway", "level": "0;1", "incline": "up"}),
        "11": ([2, 3], {"highway": "footway", **second}),
    }
    graph, movements, _ = build_wp1(source(ways, tags={2: node_tags}))
    allowed = reason in {"same_vertical_landing", "matched_vertical_landing"}
    assert reachable(graph, "1", "3") == allowed
    assert reachable(graph, "1", "2")
    assert any(
        a[3] == "10" and b[3] == "11" and result == reason and included == allowed
        for a, b, result, included in movements
    )


def test_different_source_ids_and_parallel_shelter_are_preserved(build_wp1):
    ways = {
        "10": ([1, 2], {"highway": "steps"}),
        "11": ([1, 2], {"highway": "steps", "covered": "yes"}),
        "12": ([3, 4], {"highway": "steps", "covered": "yes"}),
    }
    graph, _, _ = build_wp1(source(ways, coincident={3: 2}))
    edges = physical_edges(graph)
    assert edges["10:0:1"] == ("1", "2", "outdoor")
    assert edges["11:0:1"] == ("1", "2", "covered")
    assert edges["12:0:1"] == ("3", "4", "covered")
    assert not reachable(graph, "1", "4")


@pytest.mark.parametrize(
    ("first_tags", "second_tags", "expected"),
    [
        (
            {"tunnel": "yes", "layer": "-1", "level": "-1"},
            {"tunnel": "yes", "layer": "-1", "level": "-1"},
            True,
        ),
        ({"tunnel": "building_passage"}, {"tunnel": "building_passage", "level": "0"}, True),
        ({}, {"bridge": "yes", "layer": "1"}, True),
        ({"level": "0"}, {"level": "1"}, False),
    ],
)
def test_shared_structures(build_wp1, first_tags, second_tags, expected):
    ways = {
        "10": ([1, 2], {"highway": "footway", **first_tags}),
        "11": ([2, 3], {"highway": "footway", **second_tags}),
    }
    graph, _, _ = build_wp1(source(ways))
    assert reachable(graph, "1", "3") is expected
    assert reachable(graph, "3", "1") is expected


def test_unresolved_multilevel_ways_and_historical_invalid_geometry(build_wp1):
    ways = {
        "10": ([1, 2], {"highway": "footway", "level": "0;1"}),
        "11": ([2, 3, 2, 4], {"highway": "steps", "level": "0;1", "incline": "up"}),
        "12": ([4, 5], {"highway": "footway", "foot:forward": "yes"}),
    }
    graph, _, access = build_wp1(source(ways, decisions=[("way", "12", "invalid_geometry")]))
    assert not physical_edges(graph)
    assert ("way", "10", 1, "review_multilevel_nonconnector") in access
    assert ("way", "11", 1, "review_repeated_multilevel_node") in access
    assert ("way", "12", 1, "blocked_invalid_geometry") in access


def test_wp1_command_writes_separate_policy_artifact(builder, tmp_path, monkeypatch):
    study = tmp_path / "study"
    (study / "osm").mkdir(parents=True)
    source_files = {
        "study": study / "study.json",
        "pbf": study / "source.pbf",
        "gpkg": study / "osm/features.gpkg",
    }
    source_files["study"].write_text('{"osm_raw_paths": ["source.pbf"]}')
    source_files["pbf"].write_bytes(b"synthetic pinned input")
    source_files["gpkg"].write_bytes(b"synthetic pinned input")
    baseline = source({"10": ([1, 2], {"highway": "footway", "foot:backward": "no"})})
    baseline["manifest"] = {
        f"{key}_sha256": sha256(path.read_bytes()).hexdigest() for key, path in source_files.items()
    }
    v1, v2 = tmp_path / "v1.json", tmp_path / "v2.json"
    v1.write_text(json.dumps(baseline))
    v2.write_text("{}")
    monkeypatch.setattr(builder.v2, "V1_SHA", sha256(v1.read_bytes()).hexdigest())
    monkeypatch.setattr(builder, "V2_SHA", sha256(v2.read_bytes()).hexdigest())
    output = tmp_path / "wp1.json"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "build_network.py",
            "--wp1",
            "--v1",
            str(v1),
            "--v2",
            str(v2),
            "--study",
            str(study),
            "--output",
            str(output),
        ],
    )
    builder.main()
    artifact = json.loads(output.read_bytes())
    assert artifact["manifest"]["policy"] == "f11-public-pedestrian-v3-wp1"
    assert artifact["manifest"]["schema_version"] == 4
    assert artifact["manifest"]["counts"]["physical_arcs"] == 1
    assert ["way", "10", -1, "blocked_access"] in artifact["access_decisions"]
    payload = output.read_bytes()
    with pytest.raises(FileExistsError):
        builder.main()
    assert output.read_bytes() == payload


@pytest.mark.parametrize(
    ("way_levels", "node_floor", "allowed"),
    [
        ((None, "0"), "1", False),
        (("0", "0"), "1", False),
        ((None, "0"), "0", True),
        (("0", "0"), "0", True),
    ],
)
@pytest.mark.parametrize("passage", [False, True])
def test_shared_node_floor_applies_to_ordinary_turns(
    build_wp1, way_levels, node_floor, allowed, passage
):
    tags = {"highway": "footway"}
    if passage:
        tags["tunnel"] = "building_passage"
    ways = {
        way: (refs, tags if level is None else {**tags, "level": level})
        for (way, refs), level in zip((("10", [1, 2]), ("11", [2, 3])), way_levels, strict=True)
    }
    graph, movements, _ = build_wp1(source(ways, tags={2: {"level": node_floor}}))
    assert reachable(graph, "1", "3") == allowed
    assert reachable(graph, "3", "1") == allowed
    if not allowed:
        assert any(reason == "review_conflicting_node_floor" for _, _, reason, _ in movements)
