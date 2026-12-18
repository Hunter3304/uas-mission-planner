from types import SimpleNamespace

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from uas_planner.acquisition.pedestrian_artifacts import (
    PATHS,
    SEGMENTS,
    checked_segment_rows,
    checked_segments,
)
from uas_planner.acquisition.pedestrian_assignment import (
    COVERAGE,
    COVERAGE_FILE,
    PATH_FILE,
    SEGMENT_FILE,
    UNASSIGNED,
    UNASSIGNED_FILE,
    SavedDestinationAssignment,
)
from uas_planner.acquisition.pedestrian_exposure import (
    _baseline,
    _package_exposure,
    _replay_spatial,
)
from uas_planner.core.exposure_provider import MiTTimeProfile


def segment(path_id="p1", order=0, entry=0.0, end=10.0, length=10.0, cell="a"):
    return {
        "path_id": path_id,
        "segment_order": order,
        "entry_distance_m": entry,
        "exit_distance_m": end,
        "segment_length_m": length,
        "cell_id": cell,
        "shelter_status": "outdoor",
    }


@pytest.mark.parametrize("profile_count", [1, 2])
def test_spatial_replay_rejects_compensating_segment_errors(profile_count):
    cells = [{"cell_id": name, "baseline_coverage_reason": None} for name in ("a", "b")]
    paths = [{"path_id": name, "path_length_m": 10.0} for name in ("p1", "p2")]
    quantities = [{"p1": 10.0, "p2": 10.0}] * profile_count
    budgets, unassigned = [20.0] * profile_count, [0.0] * profile_count

    with pytest.raises(ValueError, match=r"p1 segment 0 length"):
        _replay_spatial(
            cells,
            paths,
            [segment(length=15.0), segment("p2", length=5.0, cell="b")],
            quantities,
            budgets,
            unassigned,
        )

    totals = _replay_spatial(
        cells, paths, [segment(), segment("p2", cell="b")], quantities, budgets, unassigned
    )
    for outdoor, ledger in totals:
        assert outdoor == [10.0, 10.0]
        assert ledger["budget"] == ledger["outdoor_in_region"] == 20.0


@pytest.mark.parametrize(
    ("segments", "error"),
    [
        ([], r"p1 segment 0 is missing"),
        ([segment("orphan")], r"orphan.*segment 0"),
        ([segment(order=1)], r"p1 segment 0 expected order"),
        ([segment(end=5.0, length=5.0), segment(entry=5.0, length=5.0)], r"p1 segment 1"),
        (
            [segment(end=4.0, length=4.0), segment(order=1, entry=5.0, length=5.0)],
            r"gap or overlap",
        ),
        (
            [segment(end=6.0, length=6.0), segment(order=1, entry=5.0, length=5.0)],
            r"gap or overlap",
        ),
        ([segment(entry=1.0, length=9.0)], r"gap or overlap"),
        ([segment(end=9.0, length=9.0)], r"final exit"),
        ([segment(length=float("nan"))], r"finite"),
        ([segment(end=float("inf"))], r"finite"),
        ([segment(length=0.0)], r"positive"),
        ([segment(length=-1.0)], r"nonnegative"),
        ([segment(entry=2.0, end=1.0)], r"positive"),
        (
            [segment(end=5.0, length=5.000000075), segment(order=1, entry=5.0, length=5.000000075)],
            r"summed segment length",
        ),
    ],
)
def test_saved_segments_reject_invalid_geometry_or_order(segments, error):
    with pytest.raises(ValueError, match=error):
        list(checked_segment_rows([{"path_id": "p1", "path_length_m": 10.0}], segments))


def test_segment_writer_applies_the_same_absolute_tolerance():
    path = {"path_id": "p1", "path_length_m": 10.0}
    assert list(checked_segments(path, [segment(length=10.00000001)]))
    with pytest.raises(ValueError, match="p1 segment 0 length"):
        list(checked_segments(path, [segment(length=15.0)]))


def test_baseline_and_profile_package_reject_invalid_saved_d_segments(tmp_path):
    paths = [
        {"path_id": path_id, "path_length_m": 10.0, "daily_trips": 10.0} for path_id in ("p1", "p2")
    ]
    tables = (
        (COVERAGE_FILE, [], COVERAGE),
        (PATH_FILE, paths, PATHS),
        (SEGMENT_FILE, [segment(length=15.0), segment("p2", length=5.0)], SEGMENTS),
        (UNASSIGNED_FILE, [], UNASSIGNED),
    )
    for name, rows, schema in tables:
        pq.write_table(pa.Table.from_pylist(rows, schema=schema), tmp_path / name)
    assignment = SavedDestinationAssignment(
        tmp_path, {"daily_walking_departures": 20.0, "provenance": {}, "files": {}}
    )
    provider = MiTTimeProfile()
    provenance = {"model_history": [{"model": "D3"}, {"model": "E0"}]}
    package = SimpleNamespace(
        model="E0",
        profiles={"fixture": provider.profile_for()},
        profile_id_for=lambda _: "fixture",
    )
    with pytest.raises(ValueError, match=r"p1 segment 0 length"):
        _baseline(assignment, provider, provenance)
    with pytest.raises(ValueError, match=r"p1 segment 0 length"):
        _package_exposure(assignment, package, provenance)
