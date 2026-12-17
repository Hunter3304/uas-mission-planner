import json
from contextlib import nullcontext
from itertools import cycle
from types import SimpleNamespace

import pytest
from shapely.geometry import box, mapping

from uas_planner.acquisition import pedestrian_demand, pedestrian_inputs
from uas_planner.cli import main
from uas_planner.core.geodata import checksum

HEADER = "municipality_id,walking_trips_per_person_day\n"
WEST = "01234567"
EAST = "03241001"


@pytest.mark.parametrize(
    ("contents", "message"),
    [
        ("municipality_id,rate\n" + WEST + ",0.82\n", "requires columns"),
        (HEADER + "1234567,0.82\n", "eight-digit AGS"),
        (HEADER + WEST + ",0.82\n" + WEST + ",0.9\n", f"Duplicate municipality_id {WEST}"),
        (HEADER + WEST + ",-1\n", "finite and nonnegative"),
        (HEADER + WEST + ",nan\n", "finite and nonnegative"),
        (HEADER + WEST + ",inf\n", "finite and nonnegative"),
        (HEADER + WEST + ",not-a-rate\n", "Invalid walking rate"),
        (HEADER + WEST + ",\n", "Invalid walking rate"),
        (HEADER + WEST + "\n", "Malformed walking rates CSV row 2"),
        (HEADER + WEST + ",0.82,extra\n", "Malformed walking rates CSV row 2"),
        (HEADER + WEST + ',"unclosed\n', "Malformed walking rates CSV"),
        (HEADER + EAST + ",0.82\n", f"missing AGS {WEST}"),
    ],
)
def test_invalid_municipal_rate_csv(tmp_path, contents, message):
    rates = tmp_path / "rates.csv"
    rates.write_text(contents, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        pedestrian_inputs.csv_municipal_rates(rates, {WEST})


def test_h0_cli_accepts_at_most_one_rate_override(tmp_path):
    args = [
        "study-pedestrian-demand",
        str(tmp_path),
        "--boundaries",
        "bounds.gml",
        "--boundary-release",
        "fixture",
    ]
    with pytest.raises(SystemExit) as exc:
        main([*args, "--mid-workbook", "workbook.xlsx", "--walking-rates", "rates.csv"])
    assert exc.value.code == 2


def test_bundled_hannover_rates_match_the_accepted_a1_input():
    path = pedestrian_demand.DEFAULT_H0_RATES
    assert checksum(path) == "c7c3353dae5d0d24662791b9e000683dc66075d3e3bbfc1504c0ed622b896deb"


def test_csv_h0_reconciles_boundary_cells_and_records_the_rate_source(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.delenv("UAS_DATA_DIR", raising=False)
    study = tmp_path / "study"
    study.mkdir()
    (study / "study.json").write_text("{}", encoding="utf-8")
    raster = study / "population.tif"
    raster.write_bytes(b"fixture raster")
    boundaries_path = tmp_path / "bounds.gml"
    boundaries_path.write_text("fixture", encoding="utf-8")
    package = tmp_path / "B2_H0_cross_regional_v1"
    package.mkdir(parents=True)
    rates = package / "walking_demand.csv"
    rates.write_text(HEADER + f"{WEST},0.5\n{EAST},0\n09876543,1.3\n", encoding="utf-8-sig")
    monkeypatch.setattr(pedestrian_demand, "DEFAULT_H0_RATES", rates)
    monkeypatch.setattr(pedestrian_demand, "DEFAULT_H0_RATES_SHA256", checksum(rates))
    manifest = package / "manifest.json"
    manifest.write_text(
        json.dumps({"files": {rates.name: {"sha256": checksum(rates)}}}), encoding="utf-8"
    )
    x, y = 550000, 5800000
    bounds = box(x, y, x + 30, y + 10)
    boundaries = {
        WEST: box(x, y, x + 5, y + 10),
        EAST: box(x + 5, y, x + 30, y + 10),
    }
    cells = (
        (box(x, y, x + 10, y + 10), "split", 100),
        (box(x + 10, y, x + 20, y + 10), "zero", 25),
        (box(x + 20, y, x + 30, y + 10), "missing", None),
    )
    population = SimpleNamespace(
        metric_population_cells=cells,
        metadata={
            "source": {"path": raster.name, "sha256": checksum(raster)},
            "observed_estimated_people": 125,
            "study_boundary_metric": mapping(bounds),
        },
    )
    monkeypatch.setattr(
        pedestrian_demand, "prepare_population_surface", lambda *_, **__: population
    )
    monkeypatch.setattr(
        pedestrian_inputs,
        "municipal_boundaries",
        lambda *_: (boundaries, dict.fromkeys(boundaries, "Municipality"), 0, 0),
    )
    monkeypatch.setattr(pedestrian_inputs.rasterio, "open", lambda *_: nullcontext())
    counts = cycle(((40, 50), (60, 50), (0, 0)))

    def aggregate(*_, **__):
        people, area = next(counts)
        return {"observed_estimated_people": people, "known_area_m2": area}

    monkeypatch.setattr(pedestrian_inputs, "aggregate_native", aggregate)
    raw = pedestrian_demand.harmonize_demand(
        population,
        walking_rates=rates,
        raster=raster,
        boundaries=boundaries_path,
        boundary_release="fixture",
    )
    assert raw.departures == [20, 0, 0]
    assert (
        main(
            [
                "study-pedestrian-demand",
                str(study),
                "--boundaries",
                str(boundaries_path),
                "--boundary-release",
                "fixture",
                "--walking-demand-factor",
                "1.2",
            ]
        )
        == 0
    )
    exported = json.loads(capsys.readouterr().out)
    result = pedestrian_demand.load_demand(exported["artifact_path"])
    assert result.departures == [24, 0, 0]
    assert [
        (row["municipality_id"], row["population"], row["baseline_daily_trips"], row["daily_trips"])
        for row in result.shares["split"]
    ] == [(WEST, 40, 20, 24), (EAST, 60, 0, 0)]
    assert result.shares["zero"][0]["daily_trips"] == 0
    assert result.shares["missing"][0]["daily_trips"] is None
    receipt = result.provenance["source"]["walking_rates"]
    assert receipt == {
        "file": rates.name,
        "sha256": checksum(rates),
        "rate_unit": "walking_trips_per_person_day",
        "municipal_rates": {WEST: 0.5, EAST: 0.0},
    }
    parameters = result.provenance["model_history"][0]["parameters"]
    assert parameters["rate_source"] == "direct-csv"
    assert parameters["demand_adjustment"]["factor"] == 1.2
    assert result.provenance["h0_source_package"] == {
        "package_id": "B2_H0_cross_regional_v1",
        "manifest_sha256": checksum(manifest),
        "csv_sha256": checksum(rates),
        "csv_checksum_declared": True,
        "rate_basis": "walking_trips_per_person_day",
    }

    collection = tmp_path / ".logbuch" / "artifacts" / pedestrian_demand.COLLECTION
    published = set(collection.iterdir())
    rates.write_text(HEADER + f"{WEST},0.5\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Default H0 rate CSV checksum mismatch"):
        pedestrian_demand.prepare_demand(
            study, boundaries=boundaries_path, boundary_release="fixture"
        )
    with pytest.raises(ValueError, match="H0 package CSV checksum mismatch"):
        pedestrian_demand.prepare_demand(
            study, walking_rates=rates, boundaries=boundaries_path, boundary_release="fixture"
        )
    manifest.unlink()
    with pytest.raises(ValueError, match=f"missing AGS {EAST}"):
        pedestrian_demand.prepare_demand(
            study, walking_rates=rates, boundaries=boundaries_path, boundary_release="fixture"
        )

    class ZeroAdjustment:
        def adjust(self, *_):
            return 0

        def configuration(self):
            return {"type": "zero", "version": 1}

    rates.write_text(HEADER + f"{WEST},1e308\n{EAST},0\n", encoding="utf-8")
    with pytest.raises(
        ValueError, match=f"Non-finite baseline walking trips for cell split, AGS {WEST}"
    ):
        pedestrian_demand.prepare_demand(
            study,
            walking_rates=rates,
            boundaries=boundaries_path,
            boundary_release="fixture",
            demand_adjustment=ZeroAdjustment(),
        )
    assert set(collection.iterdir()) == published
