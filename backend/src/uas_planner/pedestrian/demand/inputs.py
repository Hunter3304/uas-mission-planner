"""Reconcile municipal walking rates with the native GHSL count raster."""

import csv
from collections import defaultdict
from hashlib import sha256
from io import StringIO
from math import fsum, isclose, isfinite
from pathlib import Path

import pyogrio
import rasterio
from pyproj import Transformer
from shapely import STRtree, segmentize, union_all
from shapely.geometry import shape
from shapely.ops import transform

from uas_planner.core.geodata import checksum
from uas_planner.core.population_costs import aggregate_native
from uas_planner.pedestrian.demand.adjustment import DemandAdjustment
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)

SAE_SHEET = "SAE-Ergebnisse-Gem. > 10.000 EW"
SAE_FIELDS = ("GKZ", "SAE\nAnzahl Wege", "SAE\nAnteil Fuß-Wege\n(in %)")
SAE_URL = (
    "https://www.mobilitaet-in-deutschland.de/pdf/"
    "MiD23_SAE_Regionalisierung-von-MiD-Ergebnissen_Gemeindedaten.xlsx"
)
BKG_WFS = "https://sgx.geodatenzentrum.de/wfs_vg250"
BKG_ATTRIBUTION = "© BKG, dl-de/by-2-0"
AREA_TOLERANCE_M2 = 0.1
WALKING_RATE_FIELDS = ("municipality_id", "walking_trips_per_person_day")


def municipal_rates(path, expected_codes):
    """Read only the required municipal walking rates from the published workbook."""
    frame = pyogrio.read_dataframe(path, layer=SAE_SHEET, columns=SAE_FIELDS, read_geometry=False)
    rates = {}
    for code, trips, walking_pct in frame.loc[:, list(SAE_FIELDS)].itertuples(
        index=False, name=None
    ):
        code = str(code).zfill(8)
        if code not in expected_codes:
            continue
        trips, walking_pct = float(trips), float(walking_pct)
        if code in rates or not isfinite(trips) or trips < 0 or not 0 <= walking_pct <= 100:
            raise ValueError(f"Invalid or duplicate MiD municipal rates for AGS {code}.")
        rates[code] = trips * walking_pct / 100
    if missing := expected_codes - rates.keys():
        raise ValueError(
            f"MiD municipal walking estimates missing for AGS {', '.join(sorted(missing))}."
        )
    return rates


def validate_rate_source(workbook, walking_rates):
    if (workbook is None) == (walking_rates is None):
        raise ValueError("Supply exactly one rate source: SAE workbook or walking rates CSV.")


def csv_municipal_rates(path, expected_codes):
    """Read direct walking rates and fingerprint the exact input bytes."""
    content = path.read_bytes()
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("The walking rates CSV must use UTF-8.") from exc
    reader = csv.DictReader(StringIO(text, newline=""), strict=True)
    rates = {}
    try:
        fields = reader.fieldnames or []
        if len(fields) != len(WALKING_RATE_FIELDS) or set(fields) != set(WALKING_RATE_FIELDS):
            raise ValueError(
                f"Walking rates CSV requires columns: {', '.join(WALKING_RATE_FIELDS)}."
            )
        for row in reader:
            line = reader.line_num
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"Malformed walking rates CSV row {line}: expected two columns.")
            code = row["municipality_id"].strip()
            if len(code) != 8 or not code.isascii() or not code.isdecimal():
                raise ValueError(
                    f"Invalid municipality_id at CSV row {line}: expected an eight-digit AGS."
                )
            if code in rates:
                raise ValueError(f"Duplicate municipality_id {code} at CSV row {line}.")
            try:
                rate = float(row["walking_trips_per_person_day"])
            except ValueError as exc:
                raise ValueError(f"Invalid walking rate for AGS {code} at CSV row {line}.") from exc
            if not isfinite(rate) or rate < 0:
                raise ValueError(
                    f"Walking rate for AGS {code} at CSV row {line} must be finite and nonnegative."
                )
            rates[code] = rate
    except csv.Error as exc:
        raise ValueError(f"Malformed walking rates CSV near row {reader.line_num}: {exc}.") from exc
    if missing := expected_codes - rates.keys():
        raise ValueError(f"Walking rates CSV missing AGS {', '.join(sorted(missing))}.")
    effective = {code: rates[code] for code in sorted(expected_codes)}
    return effective, {
        "file": path.name,
        "sha256": sha256(content).hexdigest(),
        "rate_unit": "walking_trips_per_person_day",
        "municipal_rates": effective,
    }


def municipal_boundaries(path, study_boundary):
    frame = pyogrio.read_dataframe(path, columns=["ags", "gen"])
    if frame.crs is None:
        raise ValueError("Municipal boundaries need a declared coordinate system.")
    geometries = defaultdict(list)
    names = {}
    for code, name, geom in (
        frame.to_crs(25832).loc[:, ["ags", "gen", "geometry"]].itertuples(index=False, name=None)
    ):
        code = str(code).zfill(8)
        if geom is None or geom.is_empty:
            continue
        if not geom.is_valid or geom.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(f"Invalid BKG municipality geometry for AGS {code}.")
        clipped = geom.intersection(study_boundary)
        if clipped.area > 0:
            geometries[code].append(clipped)
            names[code] = str(name)
    if not geometries:
        raise ValueError("Municipal boundaries do not intersect the saved study area.")
    boundaries = {code: union_all(geometries[code]) for code in sorted(geometries)}
    covered = union_all(list(boundaries.values())).area
    gap = max(0, study_boundary.area - covered)
    overlap = max(0, fsum(g.area for g in boundaries.values()) - covered)
    if max(gap, overlap) > AREA_TOLERANCE_M2:
        raise ValueError(
            f"Municipal geometry leaves {gap:.2f} m² uncovered and {overlap:.2f} m² overlapping."
        )
    return boundaries, names, gap, overlap


def estimate_departures(
    population,
    raster,
    workbook,
    boundaries_path,
    boundary_release,
    *,
    capture_shares=None,
    demand_adjustment: DemandAdjustment | None = None,
    walking_rates=None,
):
    """Multiply count-conserving residents by municipality-specific walking rates."""
    validate_rate_source(workbook, walking_rates)
    cells = population.metric_population_cells
    study_boundary = shape(population.metadata["study_boundary_metric"])
    boundary_hash = checksum(boundaries_path)
    boundaries, names, gap, overlap = municipal_boundaries(boundaries_path, study_boundary)
    expected_codes = set(boundaries)
    if walking_rates is None:
        rate_path = Path(workbook)
        rate_hash = checksum(rate_path)
        rates = municipal_rates(rate_path, expected_codes)
        rate_source = {
            "sae": {
                "title": "MiD 2023 municipal small-area estimates, November 2025",
                "url": SAE_URL,
                "file": rate_path.name,
                "sha256": rate_hash,
                "table": SAE_SHEET,
                "fields": [" ".join(field.split()) for field in SAE_FIELDS],
            }
        }
    else:
        rate_path = Path(walking_rates)
        rates, receipt = csv_municipal_rates(rate_path, expected_codes)
        rate_hash = receipt["sha256"]
        rate_source = {"walking_rates": receipt}
    codes = list(boundaries)
    tree = STRtree(list(boundaries.values()))
    project_native = Transformer.from_crs(25832, "ESRI:54009", always_xy=True).transform
    population_by_code = defaultdict(float)
    metric_known_area = partition_adjustment = 0.0
    split_cells = 0
    departures = []

    with rasterio.open(raster) as src:
        for polygon, cell_id, residents in cells:
            parts = []
            for index in sorted(tree.query(polygon, predicate="intersects")):
                part = polygon.intersection(tree.geometries[index])
                if part.area > 0:
                    parts.append((codes[index], part))
            if not parts:
                raise ValueError("A study cell has no municipal coverage.")
            known_cell_area = None
            if residents is None:
                native = transform(project_native, segmentize(polygon, 25))
                aggregate = aggregate_native(src, native, vectorized=True)
                residents = aggregate["observed_estimated_people"]
                known_cell_area = aggregate["known_area_m2"]
                metric_known_area += polygon.area * known_cell_area / native.area
            else:
                metric_known_area += polygon.area

            part_counts = {}
            if len(parts) > 1 and (residents > 0 or known_cell_area):
                part_counts = {
                    code: aggregate_native(
                        src, transform(project_native, segmentize(part, 25)), vectorized=True
                    )
                    for code, part in parts
                }
            if len(parts) == 1 or residents == 0:
                shares = {parts[0][0]: residents}
            else:
                split_cells += 1
                shares = {
                    code: count["observed_estimated_people"] for code, count in part_counts.items()
                }
                subtotal = fsum(shares.values())
                if subtotal <= 0 or not isclose(subtotal, residents, rel_tol=1e-5, abs_tol=0.005):
                    raise ValueError("GHSL municipality split does not conserve the cell count.")
                partition_adjustment += abs(residents - subtotal)
                shares = {code: residents * value / subtotal for code, value in shares.items()}

            for code, count in shares.items():
                population_by_code[code] += count
            if known_cell_area is None:
                supported = {code for code, _ in parts}
            elif len(parts) == 1:
                supported = {parts[0][0]} if known_cell_area > 0 else set()
            else:
                supported = {
                    code for code, count in part_counts.items() if count["known_area_m2"] > 0
                }

            baseline_trips = {}
            daily_trips = {}
            for code, _ in parts:
                if code not in supported:
                    continue
                trips = shares.get(code, 0.0) * rates[code]
                if not isfinite(trips):
                    raise ValueError(
                        f"Non-finite baseline walking trips for cell {cell_id}, AGS {code}."
                    )
                baseline_trips[code] = trips
                if demand_adjustment is not None:
                    trips = demand_adjustment.adjust(cell_id, code, trips)
                if isinstance(trips, bool) or not isfinite(trips) or trips < 0:
                    raise ValueError(f"Invalid daily walking trips for cell {cell_id}, AGS {code}.")
                daily_trips[code] = trips
            if capture_shares is not None:
                capture_shares(
                    cell_id,
                    [
                        {
                            "municipality_id": code,
                            "area_m2": part.area,
                            "population": shares.get(code, 0.0) if code in supported else None,
                            "baseline_daily_trips": baseline_trips.get(code),
                            "daily_trips": daily_trips.get(code),
                            "coverage_status": (
                                "missing"
                                if code not in supported
                                else "known"
                                if known_cell_area is None
                                or part_counts.get(code, {}).get("status") == "known"
                                else "partial"
                            ),
                        }
                        for code, part in parts
                    ],
                )
            departures.append(fsum(daily_trips.values()))

    observed = population.metadata["observed_estimated_people"]
    if not isclose(fsum(population_by_code.values()), observed, abs_tol=1e-6):
        raise ValueError("GHSL population does not reconcile across municipalities.")
    if checksum(rate_path) != rate_hash or checksum(boundaries_path) != boundary_hash:
        raise ValueError("Municipal inputs changed during preparation.")
    return departures, {
        "municipalities": [
            {"ags": code, "name": names[code], "area_m2": boundaries[code].area} for code in codes
        ],
        "study_area_m2": study_boundary.area,
        "municipality_uncovered_area_m2": gap,
        "municipality_overlap_area_m2": overlap,
        "ghsl_known_area_m2": min(metric_known_area, study_boundary.area),
        "ghsl_residents_reconciled": observed,
        "populated_cells_split_by_municipal_boundary": split_cells,
        "native_intersection_residual_residents_before_normalization": partition_adjustment,
        **rate_source,
        "boundaries": {
            "title": "VG250 (municipalities)",
            "release": boundary_release,
            "url": BKG_WFS,
            "file": boundaries_path.name,
            "sha256": boundary_hash,
            "attribution": BKG_ATTRIBUTION,
        },
    }
