import pytest

from uas_planner.acquisition import pedestrian_h0_comparison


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
