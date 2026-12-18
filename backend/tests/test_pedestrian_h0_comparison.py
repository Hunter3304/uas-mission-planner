import json

import pytest

from uas_planner.acquisition import pedestrian_h0_comparison
from uas_planner.cli import main


@pytest.mark.parametrize(
    ("right_receipt", "right_origins", "status"),
    [
        ({"h_version": "h1"}, {"origin": 4.0}, "common_h0"),
        ({"h_version": "h2", "rate_input_sha256": "csv"}, {"origin": 4.0}, "common_h0"),
        ({"h_version": "h2", "rate_input_sha256": "csv"}, {"origin": 4.8}, "different_scenarios"),
        ({"h_version": "h2"}, {"elsewhere": 4.0}, "different_scenarios"),
        ({"reported_h0": {"rate": 0.67}}, {"origin": 3.2}, "different_scenarios"),
        ({"reported_h0": {"rate": 0.67}}, {"origin": 4.0}, "insufficient_evidence"),
        (
            {"reported_h0": {"manifest_sha256": "manifest"}},
            {"origin": 4.0},
            "common_h0",
        ),
        ({"h_version": "h1"}, None, "insufficient_evidence"),
    ],
)
def test_h0_comparison_requires_matching_effective_demand(
    monkeypatch, right_receipt, right_origins, status
):
    spatial = {"study_sha256": "study", "grid_key": "grid", "candidate_version": "candidates"}
    inputs = {
        "left": (
            {
                **spatial,
                "h_version": "h1",
                "rate_input_sha256": "csv",
                "h0_source_package": {
                    "manifest_sha256": "manifest",
                    "csv_checksum_declared": True,
                },
            },
            {"origin": 4.0},
        ),
        "right": ({**spatial, **right_receipt}, right_origins),
    }
    monkeypatch.setattr(pedestrian_h0_comparison, "_comparison_input", lambda name, _: inputs[name])
    report = pedestrian_h0_comparison.compare_h0("left", "right")
    assert report["status"] == status
    if right_origins is not None and "origin" in right_origins:
        assert report["shared_origins"] == 1
        assert report["max_origin_difference_trips_day"] == abs(4.0 - right_origins["origin"])


@pytest.mark.parametrize("with_benchmark", [False, True])
@pytest.mark.parametrize("empty_first", [False, True])
def test_cli_rejects_h0_comparison_without_shared_positive_origins(
    monkeypatch, capsys, with_benchmark, empty_first
):
    spatial = {"study_sha256": "study", "grid_key": "grid", "candidate_version": "candidates"}
    inputs = {
        "empty": (
            {
                **spatial,
                "h_version": "h1",
                **({"reported_h0": {"manifest_sha256": "manifest"}} if with_benchmark else {}),
            },
            {},
        ),
        "other": (
            {
                **spatial,
                "h_version": "h1",
                "h0_source_package": {
                    "manifest_sha256": "manifest",
                    "csv_checksum_declared": True,
                },
            },
            {"origin": 4.0} if with_benchmark else {},
        ),
    }
    monkeypatch.setattr(
        pedestrian_h0_comparison, "_comparison_input", lambda directory, _: inputs[directory.name]
    )
    sides = ["empty", "other"] if empty_first else ["other", "empty"]
    exit_code = main(["study-pedestrian-compare-h0", *sides])
    report = json.loads(capsys.readouterr().out)
    assert report["shared_origins"] == 0
    assert report["status"] == "insufficient_evidence"
    assert (
        report["reason"] == "No shared origins with positive demand were available for comparison."
    )
    assert report["max_origin_difference_trips_day"] is None
    assert exit_code == 1
