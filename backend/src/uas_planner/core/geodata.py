"""File and source-data helpers shared by regional data readers."""

import hashlib
import json
from pathlib import Path

import numpy as np
import rasterio
from pyproj import CRS, Transformer
from rasterio.windows import Window, from_bounds
from shapely.geometry import box, shape


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def checksum(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def safe_file(directory, relative):
    root = Path(directory).resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root or not path.is_file():
        raise ValueError("Experiment payload missing or outside its directory.")
    return path


def raster_metadata(path, kind):
    with rasterio.open(path) as src:
        expected = CRS.from_user_input("ESRI:54009" if kind == "ghsl" else "EPSG:25832")
        if src.crs is None or not CRS(src.crs).equals(expected):
            raise ValueError(f"Unexpected {kind} CRS.")
        spacing = 100 if kind == "ghsl" else 1
        if src.count != 1 or src.res != (spacing, spacing) or src.transform.b or src.transform.d:
            raise ValueError(f"Unexpected {kind} native grid; resampling is not accepted.")
        if src.nodata is None and kind == "ghsl":
            raise ValueError(f"Missing {kind} NoData declaration.")
        return {
            "crs": expected.to_string(),
            "crs_wkt": src.crs.to_wkt(),
            "resolution": list(src.res),
            "nodata": None if src.nodata is None else float(src.nodata),
            "effective_nodata": float(src.nodata) if src.nodata is not None else -9999.0,
            "nodata_basis": "GeoTIFF"
            if src.nodata is not None
            else "LGLN DGM product specification (-9999)",
            "bounds": list(src.bounds),
            "width": src.width,
            "height": src.height,
            "dtype": src.dtypes[0],
            "transform": list(src.transform)[:6],
        }


def native_window(src, area):
    converter = Transformer.from_crs(4326, src.crs, always_xy=True)
    bounds = converter.transform_bounds(*area.as_tuple(), densify_pts=21)
    window = from_bounds(*bounds, transform=src.transform)
    left, top = int(np.floor(window.col_off)), int(np.floor(window.row_off))
    right = int(np.ceil(window.col_off + window.width))
    bottom = int(np.ceil(window.row_off + window.height))
    return Window(left, top, right - left, bottom - top)


def validate_zones(collection, area):
    if collection.get("type") != "FeatureCollection" or not isinstance(
        collection.get("features"), list
    ):
        raise ValueError("DIPUL response must be a GeoJSON FeatureCollection.")
    crs = (collection.get("crs") or {}).get("properties", {}).get("name", "")
    if crs and crs not in (
        "urn:ogc:def:crs:OGC:1.3:CRS84",
        "urn:ogc:def:crs:EPSG::4326",
        "EPSG:4326",
    ):
        raise ValueError("DIPUL response must use longitude/latitude WGS84.")
    features = collection["features"]
    matched = collection.get("numberMatched", collection.get("totalFeatures"))
    if matched is None or str(matched) == "unknown" or int(matched) != len(features):
        raise ValueError(
            "DIPUL response completeness cannot be verified (truncated or missing count)."
        )
    if collection.get("numberReturned", len(features)) != len(features):
        raise ValueError("DIPUL returned-count mismatch.")
    ids = set()
    query = box(*area.as_tuple())
    for feature in features:
        identity = feature.get("id")
        if not isinstance(identity, (str, int)) or str(identity) in ids:
            raise ValueError("Missing or duplicate DIPUL source ID.")
        ids.add(str(identity))
        if not isinstance(feature.get("properties"), dict):
            raise ValueError("DIPUL properties must be preserved as an object.")
        geometry = shape(feature["geometry"])
        if (
            geometry.is_empty
            or not geometry.is_valid
            or geometry.geom_type not in ("Polygon", "MultiPolygon")
        ):
            raise ValueError("Invalid or unsupported DIPUL zone geometry.")
        if not geometry.intersects(query):
            raise ValueError("DIPUL geometry outside query; check axis order.")
        if not box(-180, -90, 180, 90).covers(geometry):
            raise ValueError("DIPUL coordinate range mismatch.")
    return features


def signature(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()
    ).hexdigest()
