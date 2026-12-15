"""Synthetic full-horizon graph regressions using the regional restriction evaluator."""

import json
from copy import deepcopy

import pytest
import test_flight_interval as flight_fixtures
import test_restrictions as restrictions
from pyproj import Transformer
from shapely import STRtree, box

from uas_planner.core import regional_routing
from uas_planner.core.flight_exposure import screen_flight_graph
from uas_planner.core.flight_graph import edge_id
from uas_planner.core.flight_interval import seed_interval, utc_instant
from uas_planner.core.full_horizon_graph import build_full_horizon_graph
from uas_planner.core.geodata import signature
from uas_planner.core.pedestrian_routing import PedestrianRouteCost
from uas_planner.storage.logbook import RouteLogbook

DEPARTURE = "2026-10-07T10:00:00+02:00"
LATE = "2026-10-07T10:00:15+02:00"
ALTERNATIVE = edge_id("0:3", "0:4")
ALTERNATIVE_BOX = box(500195, 5800020, 500205, 5800030)


@pytest.fixture
def study(monkeypatch):
    scenario = restrictions.scenario.__wrapped__()
    template = restrictions.model.__wrapped__(scenario)
    scenario.pop("mission_end")
    records = []
    opened, closed = [], []

    def prepare(directory, config, **kwargs):
        config = deepcopy(config)
        model = restrictions.model.__wrapped__(config)
        model.records = deepcopy(records)
        model.tree = STRtree([item["geometry"] for item in model.records])
        model.provenance = {
            "study_signature": "synthetic-study-400m-square",
            "terrain_signature": "synthetic-known-terrain",
            "restrictions_rules_version": "synthetic-regional-evaluator",
            "scenario": config,
            "model_signature": signature(config),
            "restriction_coverage": model.restriction_coverage,
        }
        opened.append(config["mission_end"])
        model.terrain.close = lambda: closed.append(config["mission_end"])
        return model

    monkeypatch.setattr(regional_routing, "RegionalConstraints", prepare)

    def build(**limits):
        return build_full_horizon_graph(
            "synthetic", scenario, "a", "b", planning_mode="conservative", cell_m=50, **limits
        )

    yield scenario, records, build, template
    assert closed == opened


def notice(template, geometry):
    original = deepcopy(template.records[0])
    original.update(
        source="notice/late",
        geometry=geometry,
        reviewed_notice=True,
        notice_state="prohibited",
        evidence="Synthetic reviewed prohibition",
    )
    original["properties"].update(valid_from=LATE, valid_until="2026-10-07T10:01:00+02:00")
    return original


def retained(result):
    return {edge.edge_id for edge in result.physical_graph.edges}


def test_seed_shorter_than_shortest_detour_and_physical_envelope(study):
    scenario, records, build, template = study
    records.append(template.records[0])
    seed = seed_interval(scenario, template.manifest["config"]["locations"], "a", "b")
    seed_seconds = (utc_instant(seed["mission_end"]) - utc_instant(DEPARTURE)).total_seconds()
    result = build(maximum_duration_s=20)
    assert result.status == "ready"
    assert result.shortest_distance_m / 30 > seed_seconds
    assert result.shortest_distance_m > 350
    assert result.provenance["assessments"][0]["assessed_interval"]["mission_end"] == (
        "2026-10-07T10:00:20+02:00"
    )
    for edge in result.physical_graph.edges:
        assert edge.nominal_duration_s == pytest.approx(edge.length_m / 30)
    too_short = build(maximum_distance_m=351)
    assert too_short.status == "no_admissible_route"
    assert too_short.shortest_distance_m == pytest.approx(result.shortest_distance_m)


def test_late_prohibition_removes_unused_alternative_after_shortest_arrival(study):
    _, records, build, template = study
    records.append(notice(template, ALTERNATIVE_BOX))
    short, full = build(maximum_duration_s=12), build(maximum_duration_s=20)
    assert short.status == full.status == "ready"
    assert short.shortest_distance_m == pytest.approx(full.shortest_distance_m)
    assert full.shortest_distance_m / 30 < 15
    assert ALTERNATIVE in retained(short) - retained(full)
    assert short.candidates == full.candidates
    assert len(full.edge_assessments) == len(full.candidates["edges"])
    excluded = full.edge_assessments[ALTERNATIVE]
    assert excluded["motion_by_interval"][0]["state"] == "blocked"
    assert excluded["motion_by_interval"][0]["blocked"][0]["source"] == "notice/late"
    assert excluded["ineligible_required_nodes"] == ()


def test_expiring_conditional_allowance(study):
    scenario, records, build, template = study
    item = deepcopy(template.records[0])
    item["geometry"] = ALTERNATIVE_BOX
    records.append(item)
    scenario["zone_assessments"] = {
        item["source"]: {**restrictions.assessment(), "valid_until": LATE}
    }
    assert ALTERNATIVE in retained(build(maximum_duration_s=12))
    full = build(maximum_duration_s=20)
    assert ALTERNATIVE not in retained(full)
    reason = full.edge_assessments[ALTERNATIVE]["motion_by_interval"][0]["blocked"][0]["reason"]
    assert "complete scenario interval" in reason


def test_late_connector_and_cell_eligibility_reconstruct_connectivity(study):
    _, records, build, template = study
    records.extend(
        [
            notice(template, box(500047, 5800223, 500053, 5800227)),
            notice(template, box(500073, 5800023, 500077, 5800027)),
        ]
    )
    short, full = build(maximum_duration_s=12), build(maximum_duration_s=20)
    connector = edge_id("start", "4:1")
    diagonal = edge_id("0:0", "1:1")
    assert {connector, diagonal} <= retained(short) - retained(full)
    assert full.edge_assessments[connector]["motion_by_interval"][0]["state"] == "blocked"
    assert full.node_assessments["0:1"][0]["state"] == "blocked"
    assert full.edge_assessments[diagonal]["motion_by_interval"][0]["state"] == "permitted"
    assert full.edge_assessments[diagonal]["ineligible_required_nodes"] == ("0:1",)


def test_no_temporal_change_and_full_horizon_disconnection(study):
    _, records, build, template = study
    before, after = build(maximum_duration_s=12), build(maximum_duration_s=20)
    assert retained(before) == retained(after)
    assert before.provenance["assessment_identity"] != after.provenance["assessment_identity"]
    records.append(notice(template, box(500195, 5800000, 500205, 5800400)))
    disconnected = build(maximum_duration_s=20)
    assert disconnected.status == "disconnected"
    assert disconnected.shortest_distance_m is None


def test_common_graph_intersects_departure_specific_eligibility(study):
    scenario, records, build, template = study
    records.append(notice(template, ALTERNATIVE_BOX))
    first = build(maximum_duration_s=12)
    later = "2026-10-07T10:00:20+02:00"
    common = build(maximum_duration_s=12, additional_departures=(later,))
    scenario["mission_start"] = later
    second = build(maximum_duration_s=12)
    assert retained(common) == retained(first) & retained(second)
    assert ALTERNATIVE in retained(first) - retained(common)
    assert [
        report["state"] for report in common.edge_assessments[ALTERNATIVE]["motion_by_interval"]
    ] == ["permitted", "blocked"]
    assert [
        assessment["assessed_interval"]["mission_start"]
        for assessment in common.provenance["assessments"]
    ] == [DEPARTURE, later]


def exposure_scorer(template, polygon, density):
    scorer = PedestrianRouteCost.__new__(PedestrianRouteCost)
    scorer.forward = template
    scorer.polygons = [polygon]
    scorer.ids = ["synthetic-cell"]
    scorer.densities = [density]
    scorer.tree = STRtree(scorer.polygons)
    scorer.provenance = {"input": "synthetic exposure", "density": density}
    scorer.distance_weight, scorer.exposure_weight = 0.1, 0.9
    return scorer


def test_physical_graph_is_independent_of_exposure_support_and_values(study):
    _, records, build, template = study
    records.append(notice(template, ALTERNATIVE_BOX))
    result = build(maximum_duration_s=20)
    graph = result.physical_graph
    original = retained(result)
    forward = Transformer.from_crs(4326, 25832, always_xy=True).transform
    complete = exposure_scorer(forward, template.boundary, 0)
    missing = exposure_scorer(forward, template.boundary, None)
    partial = exposure_scorer(forward, box(500000, 5800000, 500200, 5800400), 0)
    known_screen = screen_flight_graph(graph, {"known_zero": complete})
    mixed_screen = screen_flight_graph(graph, {"unknown": missing, "partial": partial})
    assert known_screen.scorer_provenance["known_zero"]["density"] == 0
    known, screened = known_screen.edge_assessments, mixed_screen.edge_assessments
    crossing = edge_id("4:3", "4:4")
    assert crossing in original and ALTERNATIVE not in original
    assert known[crossing]["optimization_eligible"]
    assert screened[crossing]["by_scorer"]["unknown"]["geometric_support"] == "complete"
    assert screened[crossing]["by_scorer"]["unknown"]["values_available_on_support"] is False
    assert screened[crossing]["by_scorer"]["partial"]["geometric_support"] == "partial"
    assert screened[crossing]["by_scorer"]["partial"]["values_available_on_support"] is True
    assert not screened[crossing]["optimization_eligible"]
    assert set(known) == set(screened) == retained(result) == original


def test_automatic_capture_keeps_each_search_interval(tmp_path, monkeypatch):
    setup = flight_fixtures.model.__wrapped__(flight_fixtures.scenario.__wrapped__())
    model, _, run = flight_fixtures.automatic.__wrapped__(setup, monkeypatch)
    cutoff = seed_interval(
        {k: v for k, v in model.scenario.items() if k != "mission_end"},
        model.manifest["config"]["locations"],
        "a",
        "b",
    )["mission_end"]
    check = regional_routing.RegionalPlanner.check
    rejected = False

    def fail_first_expanded_recheck(self, coordinates, mode):
        nonlocal rejected
        report = check(self, coordinates, mode)
        if (
            not rejected
            and len(coordinates) > 2
            and utc_instant(self.constraints.scenario["mission_end"]) > utc_instant(cutoff)
        ):
            rejected = True
            return {**report, "state": "blocked"}
        return report

    monkeypatch.setattr(regional_routing.RegionalPlanner, "check", fail_first_expanded_recheck)
    with RouteLogbook(tmp_path).record("synthetic", {}) as finish:
        route = run()
        finish(route)

    passes = route["timing"]["passes"]
    assert rejected and route["status"] == "success" and len(passes) == 2
    assert route["timing"]["assessment_scope"] == "complete_route"
    directory = tmp_path / ".logbuch" / "artifacts" / "flight-graphs"
    manifests = [json.loads(path.read_text()) for path in directory.glob("*/manifest.json")]
    assert len(manifests) == 2
    assert {m["assessment_scope"] for m in manifests} == {"search_snapshot"}
    assert sorted(m["assessed_interval"]["mission_end"] for m in manifests) == [
        item["assessed_interval"]["mission_end"] for item in passes
    ]
    assert all(
        m["assessed_interval"]["mission_end"] == m["scenario"]["mission_end"] for m in manifests
    )
    assert (
        next(m for m in manifests if m["version"] == route["graph_version"])["assessed_interval"]
        == (passes[1]["assessed_interval"])
    )
