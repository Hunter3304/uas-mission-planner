import json
from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import Point, box

from uas_planner.acquisition import pedestrian_assignment as assignment
from uas_planner.acquisition.pedestrian_demand import HarmonizedDemand, save_demand
from uas_planner.cli import main
from uas_planner.core.geodata import checksum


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
    assign_cmd = ["study-pedestrian-assign", str(study), "--model", "D0", "--demand-bundle"]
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

    with pytest.raises(ValueError, match="different study"):
        assignment.load_assignment(baseline["artifact_path"], study_sha256="wrong")
    with (Path(baseline["artifact_path"]) / assignment.SEGMENT_FILE).open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError, match="checksum mismatch: walking_segments.parquet"):
        assignment.load_assignment(baseline["artifact_path"])
