import json

import networkx as nx
import pytest
from shapely.geometry import Point, box

from uas_planner.acquisition.pedestrian_assignment import assign_destinations
from uas_planner.acquisition.pedestrian_demand import HarmonizedDemand
from uas_planner.acquisition.pedestrian_exposure import (
    EXPOSURE_FILE,
    LEDGER_FILE,
    estimate_exposure,
    load_exposure,
    save_exposure,
)
from uas_planner.cli import main
from uas_planner.core.exposure_provider import JointDensityTimeProfile


def test_joint_profile_accounts_for_walking_across_midnight_and_rejects_bad_densities():
    def midnight(start, duration):
        return 1 / 25 if 1435 <= start < 1440 and 10 <= duration < 15 else 0

    profile = JointDensityTimeProfile(midnight, "midnight-fixture", 15).profile_for()
    assert profile.start_percentages["22-05"] == 100
    assert profile.walking_minutes["22-05"] == pytest.approx(12.5)
    assert sum(profile.walking_minutes.values()) == pytest.approx(12.5)

    def correlated(start, duration):
        long_early = 475 <= start < 480 and 20 <= duration < 25
        short_late = 500 <= start < 505 and 5 <= duration < 10
        return 1 / 50 if long_early or short_late else 0

    profile = JointDensityTimeProfile(correlated, "correlated-fixture", 25).profile_for()
    assert profile.start_percentages["05-08"] == pytest.approx(50)
    assert profile.start_percentages["08-10"] == pytest.approx(50)
    assert profile.walking_minutes["05-08"] == pytest.approx(1.25)
    assert profile.walking_minutes["08-10"] == pytest.approx(13.75)
    with pytest.raises(ValueError, match="nonnegative"):
        JointDensityTimeProfile(lambda *_: -1, "negative", 15).profile_for()
    with pytest.raises(ValueError, match="close to one"):
        JointDensityTimeProfile(lambda *_: 0.1, "unnormalized", 15).profile_for()


def test_e0_custom_profile_preserves_ledger_and_serializes_actual_model(tmp_path):
    cells = (
        (box(-1, -2, 1, 2), "origin", 50),
        (box(25, -2, 50, 2), "outdoor", 0),
        (box(50, -2, 75, 2), "missing", None),
        (box(399, -2, 401, 2), "unassigned", 10),
    )
    departures = [50.0, 0.0, 0.0, 10.0]
    demand = HarmonizedDemand(
        cells,
        {
            cell_id: [
                {
                    "municipality_id": "00000001",
                    "population": population,
                    "daily_trips": trips if population is not None else None,
                }
            ]
            for (_, cell_id, population), trips in zip(cells, departures, strict=True)
        },
        departures,
        {},
        {"model_history": [{"stage": "H", "model": "H0"}], "study_sha256": "fixture"},
    )
    graph = nx.Graph()
    for i, shelter in enumerate(("covered", "outdoor", "outdoor", "outdoor", "uncertain")):
        graph.add_edge((25 * i, 0, "0"), (25 * (i + 1), 0, "0"), length=25, shelter=shelter)
    assignment = assign_destinations(demand, [(Point(125, 0), ("work",))], graph)

    def morning(start, duration):
        return 1 / 25 if 475 <= start < 480 and 20 <= duration < 25 else 0

    provider = JointDensityTimeProfile(
        morning, "morning-fixture", 25, parameters={"duration": "20-25"}
    )
    result = estimate_exposure(assignment, provider, model="E0")
    assert result.walking_minutes["05-08"] == pytest.approx(2.5)
    assert result.walking_minutes["08-10"] == pytest.approx(20)
    assert result.windows["05-08"]["expected_daily_walking_departures"] == 60
    assert result.windows["08-10"]["expected_daily_walking_departures"] == 0
    interval = result.windows["08-10"]["mean_people"]
    assert interval[:2] == pytest.approx([0.0, 200 / 120])
    assert interval[2:] == [None, None]
    path = save_exposure(result, tmp_path / ".logbuch")
    assert save_exposure(result, tmp_path / ".logbuch") == path
    assert save_exposure(estimate_exposure(assignment), tmp_path / ".logbuch") != path
    bundle = load_exposure(path, study_sha256="fixture")
    ledger = {
        row["category"]: row["amount"]
        for row in bundle.parquet(LEDGER_FILE).read().to_pylist()
        if row["window_id"] == "08-10"
    }
    assert ledger == pytest.approx(
        {
            "budget": 1200,
            "covered": 200,
            "outside_region": 200,
            "unresolved": 400,
            "unassigned": 200,
            "outdoor_in_region": 200,
        }
    )
    density = bundle.parquet(EXPOSURE_FILE)
    provenance = json.loads(density.schema_arrow.metadata[b"uas_model_provenance"])
    assert [entry["model"] for entry in provenance["model_history"]] == ["H0", "D0", "E0"]
    assert provenance["model_history"][-1]["parameters"]["time_profile"] == provider.configuration()
    assert provenance["model_history"][-1]["parameters"]["window_profile"][
        "walking_minutes_per_trip"
    ]["08-10"] == pytest.approx(20)
    with pytest.raises(ValueError, match="different study"):
        load_exposure(path, study_sha256="different")
    with (path / EXPOSURE_FILE).open("ab") as stream:
        stream.write(b"altered")
    with pytest.raises(ValueError, match="checksum mismatch: exposure.parquet"):
        load_exposure(path)


def test_exposure_cli_rejects_reserved_model_before_loading_assignment(tmp_path, capsys):
    assert (
        main(["study-pedestrian-exposure", "--assignment-bundle", str(tmp_path), "--model", "E3"])
        == 1
    )
    assert "Unsupported pedestrian exposure model: E3" in capsys.readouterr().err
