"""Score saved flight geometry against a verified E bundle."""

from dataclasses import asdict
from datetime import datetime
from math import nan
from zoneinfo import ZoneInfo

from pyproj import Transformer
from shapely import STRtree, from_wkb
from shapely.geometry import shape
from shapely.ops import transform

from uas_planner.acquisition.pedestrian_exposure import CELL_FILE, EXPOSURE_FILE, load_exposure
from uas_planner.core.mid_profiles import WINDOWS
from uas_planner.core.pedestrian_routing import REFERENCE_DENSITY
from uas_planner.legacy.yao_o.route_exposure import evaluate, ordered_pieces


class _DensityLookup(dict):
    """Provide the scalar cell/window access expected by the reference scorer."""

    @property
    def at(self):
        return self


def score_saved_route(exposure_directory, route, departure, speed_m_s):
    """Score one WGS84 flight line under both reference time policies."""
    bundle = load_exposure(exposure_directory)
    geometry = shape(route.get("geometry") or route)
    if geometry.geom_type != "LineString" or geometry.is_empty:
        raise ValueError("A nonempty WGS84 LineString is required.")
    instant = datetime.fromisoformat(departure)
    if instant.utcoffset() is None:
        raise ValueError("The departure timestamp must include a UTC offset.")
    local = instant.astimezone(ZoneInfo(bundle.manifest["provenance"]["timezone"]))
    departure_s = (local.hour * 60 + local.minute) * 60 + local.second + local.microsecond / 1e6
    projection = Transformer.from_crs(
        "EPSG:4326", bundle.manifest["provenance"]["crs"], always_xy=True
    )
    line = transform(projection.transform, geometry)
    cells = bundle.parquet(CELL_FILE).read(columns=["cell_id", "geometry"]).to_pylist()
    tree = STRtree([from_wkb(cell["geometry"]) for cell in cells])
    ids = [cell["cell_id"] for cell in cells]
    rows = bundle.parquet(EXPOSURE_FILE).read(
        columns=["cell_id", "window_id", "density_people_km2"]
    )
    density = _DensityLookup(
        {
            (row["cell_id"], row["window_id"]): (
                nan if row["density_people_km2"] is None else row["density_people_km2"]
            )
            for row in rows.to_pylist()
        }
    )
    pieces = ordered_pieces(line, tree, ids, [True] * len(ids))
    scores = {}
    for mode, traversal in (("static", False), ("traversal", True)):
        score = asdict(
            evaluate(pieces, density, WINDOWS, departure_s, speed_m_s, traversal=traversal)
        )
        value = score["exposure_people_m_per_km2"]
        score["normalized_exposure_m"] = None if value is None else value / REFERENCE_DENSITY
        scores[mode] = score
    return {
        "exposure_artifact_version": bundle.manifest["version"],
        "departure": local.isoformat(),
        "speed_m_s": speed_m_s,
        "reference_density_people_per_km2": REFERENCE_DENSITY,
        **scores,
    }
