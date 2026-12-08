"""Load the verified walking network and destinations from the saved OSM data."""

import json

import pyogrio

from uas_planner.acquisition.study import pbf_tags
from uas_planner.core.geodata import checksum, safe_file
from uas_planner.core.pedestrian_exposure import destination_purposes, walking_graph

GPKG = "osm/features.gpkg"


def study_osm(directory, manifest, *, evidence=None):
    """Reuse all roads and destinations already saved in the study, then add POIs."""
    receipts = {record["path"]: record["sha256"] for record in manifest["files"]}
    bounds = tuple(manifest["config"]["bounds"][key] for key in ("west", "south", "east", "north"))
    gpkg = safe_file(directory, GPKG)
    if checksum(gpkg) != receipts.get(GPKG):
        raise ValueError("Saved OSM GeoPackage checksum mismatch.")
    frame = pyogrio.read_dataframe(
        gpkg,
        columns=["element_type", "osm_id", "tags_json"],
        where="tags_json LIKE '%\"highway\"%' OR tags_json LIKE '%\"shop\"%' "
        "OR tags_json LIKE '%\"office\"%' OR tags_json LIKE '%\"amenity\"%' "
        "OR tags_json LIKE '%\"leisure\"%' OR tags_json LIKE '%\"tourism\"%' "
        "OR tags_json LIKE '%\"landuse\"%' OR tags_json LIKE '%\"building\"%'",
    ).to_crs(25832)
    roads = []
    destinations = {}

    def remember(key, geometry, tags, uses):
        if geometry is None or geometry.is_empty or not geometry.is_valid:
            return
        if uses:
            destinations[key] = (geometry, uses)
        if evidence is not None and (uses or tags.get("building")):
            evidence[key] = (geometry, tags, uses)

    for row in frame.itertuples(index=False):
        tags = json.loads(row.tags_json)
        if "highway" in tags:
            roads.append((row.geometry, tags))
        uses = destination_purposes(tags)
        remember((row.element_type, str(row.osm_id)), row.geometry, tags, uses)

    supplemental = 0
    source_kind = "saved_geopackage"
    for raw in manifest.get("osm_raw_paths", []):
        if not raw.endswith(".pbf"):
            continue
        path = safe_file(directory, raw)
        if checksum(path) != receipts.get(raw):
            raise ValueError("Saved OSM PBF checksum mismatch.")
        source_kind = "saved_geopackage_and_pbf"
        for layer, query in (
            (
                "points",
                " OR ".join(
                    f'''other_tags LIKE '%"{key}"=>%' '''
                    for key in ("amenity", "shop", "office", "leisure", "tourism")
                ),
            ),
            (
                "multipolygons",
                " OR ".join(
                    f"{key} IS NOT NULL"
                    for key in ("amenity", "shop", "office", "leisure", "tourism")
                ),
            ),
        ):
            source = pyogrio.read_dataframe(path, layer=layer, bbox=bounds, where=query).to_crs(
                25832
            )
            for _, row in source.iterrows():
                way = row.get("osm_way_id")
                key = (
                    ("node", str(row["osm_id"]))
                    if layer == "points"
                    else ("way", way)
                    if isinstance(way, str) and way
                    else ("relation", str(row["osm_id"]))
                )
                if key in destinations:
                    continue
                tags = pbf_tags(row)
                remember(key, row.geometry, tags, destination_purposes(tags))
                supplemental += key in destinations
        if checksum(path) != receipts[raw]:
            raise ValueError("Saved OSM PBF changed during preparation.")
    if checksum(gpkg) != receipts[GPKG]:
        raise ValueError("Saved OSM GeoPackage changed during preparation.")
    provenance = {
        **manifest["sources"]["osm"],
        "input": source_kind,
        "sha256": {
            path: receipts[path]
            for path in (GPKG, *manifest.get("osm_raw_paths", []))
            if path == GPKG or path.endswith(".pbf")
        },
        "supplemental_destinations": supplemental,
        "destination_features": len(destinations),
    }
    return walking_graph(roads), list(destinations.values()), provenance
