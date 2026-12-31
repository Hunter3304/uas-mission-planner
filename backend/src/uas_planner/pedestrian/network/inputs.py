"""Load the verified walking network and destinations from the saved OSM data."""

import json

import pyogrio

from uas_planner.acquisition.study import pbf_tags
from uas_planner.core.geodata import checksum, safe_file
from uas_planner.core.pedestrian_exposure import destination_purposes, walking_graph
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)

GPKG = "osm/features.gpkg"


def study_osm(directory, manifest, *, evidence=None):
    """Load the historical coordinate-based graph for legacy consumers."""
    roads, destinations, provenance = study_osm_features(directory, manifest, evidence=evidence)
    return (
        walking_graph(roads),
        [(geom, uses) for geom, _, uses in destinations.values()],
        provenance,
    )


def study_osm_features(
    directory, manifest, *, evidence=None, include_roads=True, legacy_access=True
):
    """Load saved OSM features and retain destination identity and access tags."""
    receipts = {record["path"]: record["sha256"] for record in manifest["files"]}
    bounds = tuple(manifest["config"]["bounds"][key] for key in ("west", "south", "east", "north"))
    gpkg = safe_file(directory, GPKG)
    if checksum(gpkg) != receipts.get(GPKG):
        raise ValueError("Saved OSM GeoPackage checksum mismatch.")
    road_tags = "tags_json LIKE '%\"highway\"%' OR " if include_roads else ""
    frame = pyogrio.read_dataframe(
        gpkg,
        columns=["element_type", "osm_id", "tags_json"],
        where=road_tags + "tags_json LIKE '%\"shop\"%' "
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
            destinations[key] = (geometry, tags, uses)
        if evidence is not None and (uses or tags.get("building")):
            evidence[key] = (geometry, tags, uses)

    for row in frame.itertuples(index=False):
        tags = json.loads(row.tags_json)
        if include_roads and "highway" in tags:
            roads.append((row.geometry, tags))
        uses = destination_purposes(tags, apply_legacy_access=legacy_access)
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
                uses = destination_purposes(tags, apply_legacy_access=legacy_access)
                remember(key, row.geometry, tags, uses)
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
    return roads, destinations, provenance
