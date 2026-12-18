import json
from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import Point, box

from uas_planner.acquisition import pedestrian_assignment as assignment
from uas_planner.acquisition import pedestrian_candidate_paths as candidates
from uas_planner.acquisition.pedestrian_demand import HarmonizedDemand, save_demand
from uas_planner.cli import main
from uas_planner.core.geodata import checksum
from uas_planner.core.pedestrian_candidates import (
    band_quotas,
    candidate_parameters,
    destination_selector,
)


def test_standalone_d0_replays_saved_demand_and_preserves_coverage(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("UAS_DATA_DIR", raising=False)
    study = tmp_path / "study"
    study.mkdir()
    (study / "study.json").write_text("{}", encoding="utf-8")
    study_sha256 = checksum(study / "study.json")
    cells = (
        (box(-2, -2, 2, 2), "origin", 10),
        (box(3, -2, 7, 2), "shared", 10),
        (box(24, -2, 27, 2), "destination", 0),
        (box(40, 0, 46, 3), "unselected_uncertainty", 0),
        (box(49, -2, 52, 2), "partial", None),
        (box(499, -2, 502, 2), "stranded", 5),
        (box(799, -2, 802, 2), "unsnapped", 6),
    )
    departures = [8, 2, 0, 0, 3, 5, 6]
    graph = nx.Graph()
    for start, end, shelter in ((0, 25, "outdoor"), (25, 50, "uncertain"), (500, 510, "outdoor")):
        graph.add_edge((start, 0, "0"), (end, 0, "0"), length=end - start, shelter=shelter)
    destinations = [(Point(25, 0), ("work", "leisure"))]
    monkeypatch.setattr(
        assignment, "study_osm", lambda *_: (graph, destinations, {"osm": "fixture"})
    )

    def save_h(factor):
        shares = {
            cell_id: [
                {
                    "municipality_id": "00000001",
                    "population": population if population is not None else 4,
                    "area_m2": polygon.area,
                    "baseline_daily_trips": trips,
                    "daily_trips": trips * factor,
                    "coverage_status": "known" if population is not None else "partial",
                }
            ]
            for (polygon, cell_id, population), trips in zip(cells, departures, strict=True)
        }
        demand = HarmonizedDemand(
            cells,
            shares,
            [trips * factor for trips in departures],
            {},
            {
                "stage": "H",
                "model_history": [
                    {
                        "stage": "H",
                        "model": "H0",
                        "implementation_version": 1,
                        "parameters": {"walking_demand_factor": factor},
                    }
                ],
                "study_sha256": study_sha256,
                "crs": "EPSG:25832",
                "demand_unit": "trips/day",
                "geometry_encoding": "WKB",
            },
        )
        return demand, save_demand(demand, tmp_path / ".logbuch")

    demand, h0 = save_h(1.0)
    _, adjusted_h = save_h(1.2)
    in_memory = assignment.assign_destinations(demand, destinations, graph)
    assert in_memory.assigned_daily_trips == 10
    assert len(in_memory.paths) == 1
    assert {row["shelter_status"] for row in in_memory.segments} == {"outdoor"}
    assert in_memory.paths[0]["destination_attractiveness"] == 2
    assign_cmd = [
        "study-pedestrian-assign",
        str(study),
        "--legacy-walking-network",
        "--model",
        "D0",
        "--demand-bundle",
    ]
    assert main([*assign_cmd, str(h0)]) == 0
    baseline = json.loads(capsys.readouterr().out)
    assert main([*assign_cmd, str(adjusted_h)]) == 0
    adjusted = json.loads(capsys.readouterr().out)

    assert baseline["artifact_version"] != adjusted["artifact_version"]
    for result, input_h, factor in ((baseline, h0, 1.0), (adjusted, adjusted_h, 1.2)):
        bundle = assignment.load_assignment(result["artifact_path"], study_sha256=study_sha256)
        provenance = bundle.manifest["provenance"]
        assert [model["model"] for model in provenance["model_history"]] == ["H0", "D0"]
        assert provenance["upstream"]["H"]["artifact_version"] == input_h.name
        assert provenance["model_history"][0]["parameters"]["walking_demand_factor"] == factor
        assert result["assigned_daily_trips"] == pytest.approx(10 * factor)
        assert result["unassigned_daily_trips"] == pytest.approx(14 * factor)
        coverage = {
            row["cell_id"]: row
            for row in bundle.parquet(assignment.COVERAGE_FILE).read().to_pylist()
        }
        assert coverage["unselected_uncertainty"]["uncertain_path_shelter"]
        assert (
            coverage["unselected_uncertainty"]["baseline_coverage_reason"]
            == "uncertain_path_shelter"
        )
        assert coverage["partial"]["uncertain_path_shelter"]
        assert coverage["partial"]["baseline_coverage_reason"] == "ghsl_coverage"
        assert {
            row["cell_id"]: row["reason"]
            for row in bundle.parquet(assignment.UNASSIGNED_FILE).read().to_pylist()
        } == {
            "partial": "incomplete_ghsl",
            "stranded": "no_reachable_destination",
            "unsnapped": "no_mapped_connection",
        }
        paths = bundle.parquet(assignment.PATH_FILE)
        assert json.loads(paths.schema_arrow.metadata[b"uas_model_provenance"]) == provenance
        assert paths.read()["daily_trips"].to_pylist() == pytest.approx([10 * factor])

    monkeypatch.setattr(candidates, "study_osm", assignment.study_osm)
    spatial_cmd = [
        "study-pedestrian-candidates",
        str(study),
        "--demand-bundle",
        str(h0),
        "--legacy-walking-network",
    ]
    for strategy, args in (("knn", []), ("stratified", ["--strategy", "stratified"])):
        assert main([*spatial_cmd, *args]) == 0
        spatial = json.loads(capsys.readouterr().out)
        manifest, tables = candidates.load_candidates(spatial["artifact_path"])
        assert manifest["provenance"]["model_history"][-1]["model"] == strategy
        assert "daily_trips" not in tables[assignment.PATH_FILE].schema_arrow.names
        assert (
            main(
                [
                    "study-pedestrian-weight",
                    "--a1-bundle",
                    spatial["artifact_path"],
                    "--output-root",
                    str(tmp_path),
                ]
            )
            == 0
        )
        weighted = json.loads(capsys.readouterr().out)
        final = assignment.load_assignment(weighted["artifact_path"])
        expected = assignment.load_assignment(baseline["artifact_path"])
        for name in (assignment.PATH_FILE, assignment.SEGMENT_FILE, assignment.COVERAGE_FILE):
            assert final.parquet(name).read().equals(expected.parquet(name).read())
        assert final.parquet(assignment.WEIGHTS_FILE).read()["selection_weight"].to_pylist() == [1]
        assert final.manifest["unassigned_daily_trips"] == 14
        assert (
            final.manifest["provenance"]["upstream"]["D.1"]["artifact_version"]
            == manifest["version"]
        )

    with pytest.raises(ValueError, match="different study"):
        assignment.load_assignment(baseline["artifact_path"], study_sha256="wrong")
    with (Path(baseline["artifact_path"]) / assignment.SEGMENT_FILE).open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError, match="checksum mismatch: walking_segments.parquet"):
        assignment.load_assignment(baseline["artifact_path"])


@pytest.mark.parametrize("limit", [2500, 5000, 10000])
@pytest.mark.parametrize("cap, expected", [(6, [2, 2, 1, 1]), (20, [5, 5, 5, 5])])
def test_stratified_selection_scales_each_band_and_obeys_the_limit(limit, cap, expected):
    origin = (0, 0, "0")
    graph = nx.Graph()
    eligible = {origin: 10}
    starts = [0, limit * 0.25, limit * 0.50, limit * 0.75]
    ends = [*starts[1:], limit]
    for start, end in zip(starts, ends, strict=True):
        for index in range(10):
            length = start + (end - start) * index / 10
            node = (length, 1, "0")
            graph.add_edge(origin, node, length=length)
            eligible[node] = 2
    at_limit = (limit, 1, "0")
    outside = (limit + 1, 1, "0")
    graph.add_edge(origin, at_limit, length=limit)
    graph.add_edge(origin, outside, length=limit + 1)
    eligible.update({at_limit: 2, outside: 2, (10, 10, "0"): 2})
    parameters = candidate_parameters("stratified", cap, limit, 42)
    select = destination_selector(graph, parameters)
    chosen, predecessors = select(graph, origin, eligible, max_destinations=cap)
    assert select(graph, origin, eligible, max_destinations=cap) == (chosen, predecessors)
    assert [
        sum(start <= distance < end or distance == end == limit for distance, _, _ in chosen)
        for start, end in zip(starts, ends, strict=True)
    ] == expected
    assert all(predecessors[node] == origin for _, node, _ in chosen)
    sparse = destination_selector(graph, parameters)
    assert sparse(graph, origin, {at_limit: 2, outside: 2}, max_destinations=cap)[0] == [
        (limit, at_limit, 2)
    ]


def test_equal_band_quotas_rotate_extra_slots_and_refill_empty_bands():
    rotations = [band_quotas(6, [10, 10, 10, 10], rotation=offset) for offset in range(4)]
    assert rotations == [[2, 2, 1, 1], [1, 2, 2, 1], [1, 1, 2, 2], [2, 1, 1, 2]]
    assert band_quotas(6, [0, 9, 9, 9]) == [0, 2, 2, 2]
    for cap in (1, 3, 7, 9, 23):
        quotas = band_quotas(cap, [cap] * 4)
        assert sum(quotas) == cap
        assert max(quotas) - min(quotas) <= 1
