"""Score the fixed spatial A1 destinations with the published shopping profile."""

import json
from collections import Counter, defaultdict
from csv import DictReader
from math import fsum, hypot, isclose, isfinite
from pathlib import Path

import pyarrow as pa
from shapely import STRtree

from uas_planner.core.geodata import checksum, read_json, safe_file
from uas_planner.pedestrian.artifacts.candidates import PATH_FILE, load_candidates
from uas_planner.pedestrian.destinations.attractiveness_full import (
    ARRIVALS,
    FULL_PROFILE,
    facility_label,
    full_facility_row,
    load_full_rules,
    named_site_links,
    resolve_rule,
)
from uas_planner.pedestrian.network.attachments import surface_node_snapper
from uas_planner.pedestrian.network.inputs import study_osm
from uas_planner.storage.artifacts import staging_directory, write_rows
from uas_planner.storage.provenance import artifact_run, file_evidence

COLLECTION = "pedestrian-destination-attractiveness"
A1_VERSION = "9a550b20b3b60a0d5607d0f625e7504ab70e2598b945863d1a960eb30633d262"
PURPOSE = "shopping_daily"
SCORE_UNIT = "customers/day"
STR = pa.string()
FLOAT = pa.float64()
INT = pa.int64()
LIST = pa.list_(STR)
SCHEMAS = {
    "destination_attractiveness.parquet": pa.schema(
        [
            ("destination_id", STR),
            ("destination_type", LIST),
            ("destination_x", FLOAT),
            ("destination_y", FLOAT),
            ("crs", STR),
            ("matched_purposes", LIST),
            ("matched_facility_types", LIST),
            ("osm_feature_count", INT),
            ("facility_count", INT),
            ("scored_facility_count", INT),
            ("fallback_facility_count", INT),
            ("unresolved_facility_count", INT),
            ("effective_floor_area_m2", FLOAT),
            ("legacy_destination_attractiveness", INT),
            ("known_score_subtotal", FLOAT),
            ("destination_attractiveness", FLOAT),
            ("scoring_rule", STR),
            ("score_unit", STR),
            ("score_status", STR),
        ]
    ),
    "destination_attractiveness_by_type.parquet": pa.schema(
        [
            ("destination_id", STR),
            ("trip_purpose", STR),
            ("facility_type", STR),
            ("osm_feature_count", INT),
            ("facility_count", INT),
            ("scored_facility_count", INT),
            ("fallback_facility_count", INT),
            ("unresolved_facility_count", INT),
            ("footprint_area_m2", FLOAT),
            ("effective_floor_area_m2", FLOAT),
            ("size_quantity", FLOAT),
            ("size_unit", STR),
            ("rate_ids", LIST),
            ("type_score_subtotal", FLOAT),
            ("score_unit", STR),
            ("score_status", STR),
        ]
    ),
    "destination_attractiveness_features.parquet": pa.schema(
        [
            ("destination_id", STR),
            ("facility_id", STR),
            ("osm_element_type", STR),
            ("osm_id", STR),
            ("osm_tags_json", STR),
            ("geometry_type", STR),
            ("snap_x", FLOAT),
            ("snap_y", FLOAT),
            ("snap_distance_m", FLOAT),
            ("trip_purpose", STR),
            ("facility_type", STR),
            ("matched_rule_ids", LIST),
            ("dedup_status", STR),
            ("retained_osm_element_type", STR),
            ("retained_osm_id", STR),
            ("building_osm_element_type", STR),
            ("building_osm_id", STR),
            ("footprint_area_m2", FLOAT),
            ("building_levels_raw", STR),
            ("building_levels_used", FLOAT),
            ("occupancy_fraction", FLOAT),
            ("effective_floor_area_m2", FLOAT),
            ("area_source", STR),
            ("size_quantity", FLOAT),
            ("size_unit", STR),
            ("size_source", STR),
            ("rate_id", STR),
            ("rate_value", FLOAT),
            ("rate_unit", STR),
            ("rate_source", STR),
            ("fallback_method", STR),
            ("score_contribution", FLOAT),
            ("score_unit", STR),
            ("score_status", STR),
            ("score_reason", STR),
            ("rate_evidence", STR),
            ("size_reference", STR),
            ("matched_legacy_purposes", LIST),
        ]
    ),
}


def read_rules(mapping, rates):
    with Path(mapping).open(encoding="utf-8-sig", newline="") as stream:
        rules = list(DictReader(stream))
    with Path(rates).open(encoding="utf-8-sig", newline="") as stream:
        source_rows = list(DictReader(stream))
    coefficients = {}
    for row in source_rows:
        if row["trip_purpose"] != PURPOSE or row["status"] != "published":
            continue
        value = float(row["rate"])
        key = row["rate_id"]
        if not key or key in coefficients or not isfinite(value) or value <= 0:
            raise ValueError(f"Invalid or duplicate shopping rate: {key}")
        if (row["size_unit"], row["output_unit"]) != ("floor_m2", "customers_per_day"):
            raise ValueError(f"Incompatible shopping rate units: {key}")
        coefficients[key] = (value, row["source"])
    if not rules or not coefficients or len({row["rule_id"] for row in rules}) != len(rules):
        raise ValueError("Missing or duplicate shopping rules.")
    if any(row["rate_id"] and row["rate_id"] not in coefficients for row in rules):
        raise ValueError("A shopping tag rule references an unknown rate.")
    return [row for row in rules if row["trip_purpose"] == PURPOSE], coefficients


def matched_rules(tags, rules):
    return [rule for rule in rules if tags.get(rule["osm_key"]) == rule["osm_value"]]


def named_facility(tags):
    return " ".join(tags.get("name", "").casefold().split())


def polygon_links(features, matches):
    """Match point and polygon representations using containment and specific evidence."""
    polygons = [key for key in matches if features[key][0].geom_type in {"Polygon", "MultiPolygon"}]
    tree = STRtree([features[key][0] for key in polygons])
    links = {}
    for key in matches:
        geom, tags, _ = features[key]
        if geom.geom_type != "Point" or not tags.get("shop"):
            continue
        options = []
        for index in tree.query(geom, predicate="covered_by"):
            polygon = polygons[index]
            polygon_tags = features[polygon][1]
            if tags["shop"] != polygon_tags.get("shop"):
                continue
            left, right = named_facility(tags), named_facility(polygon_tags)
            if left and right and left != right:
                continue
            options.append(polygon)
        if options:
            links[key] = options
    counts = Counter(polygon for options in links.values() for polygon in options)
    return {
        key: options[0] if len(options) == 1 and counts[options[0]] == 1 else None
        for key, options in links.items()
    }


def _level_count(raw):
    try:
        levels = float(raw)
    except (TypeError, ValueError):
        return None
    return levels if isfinite(levels) and levels > 0 else None


def named_building_links(features, matches, duplicates):
    buildings = [
        key
        for key, (geom, tags, _) in features.items()
        if geom.geom_type in {"Polygon", "MultiPolygon"}
        and tags.get("building") not in (None, "no")
        and not tags.get("shop")
        and named_facility(tags)
    ]
    tree = STRtree([features[key][0] for key in buildings])
    links = {}
    for key in matches.keys() - duplicates.keys():
        geom, tags, _ = features[key]
        name = named_facility(tags)
        if geom.geom_type != "Point" or not name or not tags.get("shop"):
            continue
        candidates = [
            buildings[index]
            for index in tree.query(geom, predicate="covered_by")
            if named_facility(features[buildings[index]][1]) == name
        ]
        if len(candidates) == 1:
            links[key] = candidates[0]
    counts = Counter(links.values())
    return {key: building for key, building in links.items() if counts[building] == 1}


def indoor_shop_links(features, matches):
    buildings = [
        key
        for key, (geom, tags, _) in features.items()
        if geom.geom_type in {"Polygon", "MultiPolygon"}
        and tags.get("building") not in (None, "no")
    ]
    tree = STRtree([features[key][0] for key in buildings])
    links = {}
    for key in matches:
        geom, tags, _ = features[key]
        if geom.geom_type not in {"Polygon", "MultiPolygon"} or tags.get("building"):
            continue
        candidates = tree.query(geom, predicate="covered_by")
        if len(candidates) == 1:
            links[key] = buildings[candidates[0]]
    return links


def facility_row(key, feature, rules, coefficients, links, building_match, location):
    geom, tags, uses = feature
    destination_id, point, distance = location
    shop = tags.get("shop")
    facility_type = shop or (rules[0]["osm_value"] if rules else "/".join(uses))
    ids = {rule["rate_id"] for rule in rules if rule["rate_id"]}
    rate_id = next(iter(ids)) if len(ids) == 1 else None
    rate, source = coefficients.get(rate_id, (None, None))
    retained = links.get(key, key)
    duplicate = retained is not None and retained != key
    building_key, building_feature = building_match or (key, feature)
    building_geom, building_tags, _ = building_feature
    raw_levels = building_tags.get("building:levels")
    own_area = geom.area if geom.geom_type in {"Polygon", "MultiPolygon"} else None
    building = building_tags.get("building") not in (None, "no")
    levels = _level_count(raw_levels) if building else None
    # A mapped shop polygon is its own occupied footprint. A multi-storey
    # footprint alone does not establish how many floors the shop occupies.
    point_building = building_match is not None and geom.geom_type == "Point"
    footprint = building_geom.area if point_building else own_area
    area = footprint if footprint and building and shop and shop != "mall" else None
    area_source = "named_containing_building" if point_building else "mapped_shop_polygon"
    reason = None
    if not rules:
        reason = "outside_shopping_profile"
    elif duplicate:
        reason = "duplicate_point_representation"
    elif retained is None:
        reason = "ambiguous_polygon_match"
    elif rate is None:
        reason = "missing_rate"
    elif area is None:
        reason = "missing_occupied_area"
    contribution = area * rate if reason is None else None
    return {
        "destination_id": destination_id,
        "facility_id": "/".join(retained or key),
        "osm_element_type": key[0],
        "osm_id": key[1],
        "osm_tags_json": json.dumps(tags, sort_keys=True, ensure_ascii=False),
        "geometry_type": geom.geom_type,
        "snap_x": point.x,
        "snap_y": point.y,
        "snap_distance_m": distance,
        "trip_purpose": PURPOSE if rules else None,
        "facility_type": facility_type,
        "matched_rule_ids": [rule["rule_id"] for rule in rules],
        "dedup_status": "duplicate"
        if duplicate
        else "ambiguous"
        if retained is None
        else "retained",
        "retained_osm_element_type": retained[0] if retained else None,
        "retained_osm_id": retained[1] if retained else None,
        "building_osm_element_type": building_key[0] if building else None,
        "building_osm_id": building_key[1] if building else None,
        "footprint_area_m2": footprint,
        "building_levels_raw": raw_levels,
        "building_levels_used": 1.0 if area else None,
        "occupancy_fraction": 1 / levels if area and levels else None,
        "effective_floor_area_m2": area,
        "area_source": area_source if area else None,
        "size_quantity": area,
        "size_unit": "floor_m2" if area else None,
        "size_source": area_source if area else None,
        "rate_id": rate_id,
        "rate_value": rate,
        "rate_source": source,
        "rate_unit": "customers/m2/day" if rate is not None else None,
        "fallback_method": (
            area_source
            if area and point_building
            else "single_floor_footprint"
            if area and building and levels != 1
            else None
        ),
        "score_contribution": contribution,
        "score_unit": SCORE_UNIT if rate is not None else None,
        "score_status": "scored"
        if reason is None
        else "excluded"
        if duplicate or not rules
        else "unresolved",
        "score_reason": reason,
    }


def target_scores(paths):
    expected = {}
    for batch in paths.iter_batches(
        columns=["destination_id", "destination_type", "destination_attractiveness"]
    ):
        for row in batch.to_pylist():
            node = row["destination_id"]
            pair = (row["destination_attractiveness"], sorted(row["destination_type"]))
            if expected.setdefault(node, pair) != pair:
                raise ValueError(f"Inconsistent A1 legacy score or type for destination {node}")
    return expected


def subtotal(rows, field):
    values = [row[field] for row in rows if row[field] is not None]
    return fsum(values) if values else None


def summarize(rows, *, full=False):
    eligible = rows if full else [row for row in rows if row["trip_purpose"] == PURPOSE]
    retained = [row for row in eligible if row["dedup_status"] != "duplicate"]
    scored = [row for row in retained if row["score_status"] == "scored"]
    unresolved = len(retained) - len(scored)
    return {
        "osm_feature_count": len({(row["osm_element_type"], row["osm_id"]) for row in rows}),
        "facility_count": len(retained),
        "scored_facility_count": len(scored),
        "fallback_facility_count": sum(row["fallback_method"] is not None for row in scored),
        "unresolved_facility_count": unresolved,
        "effective_floor_area_m2": subtotal(retained, "effective_floor_area_m2"),
        "score_status": (
            "complete"
            if scored and not unresolved
            else "partial"
            if scored
            else "unresolved"
            if retained
            else "representation_only"
            if full and eligible
            else "no_match"
            if full
            else "no_shopping_match"
        ),
    }


def score_destinations(
    expected,
    graph,
    features,
    rules,
    coefficients,
    mode,
    crs,
    *,
    full_rules=None,
    directed_locations=None,
):
    """Score the selected A1 destinations with the original facility rules."""
    matches = {
        key: found
        for key, (_, tags, _) in features.items()
        if (found := matched_rules(tags, rules))
    }
    links = polygon_links(features, matches)
    building_links = indoor_shop_links(features, matches)
    building_links.update(named_building_links(features, matches, links))
    legacy_counts = Counter()
    legacy_types = defaultdict(set)
    details = defaultdict(list)
    if directed_locations is None:
        nodes, snap = surface_node_snapper(graph)
        indices = {node: str(index) for index, node in enumerate(nodes)}
        directed_locations = {}
        for key, (geom, _, uses) in features.items():
            if not uses and key not in matches:
                continue
            point = geom.representative_point()
            node = snap(point)
            if node is not None:
                directed_locations[key] = (
                    indices[node],
                    point,
                    hypot(point.x - node[0], point.y - node[1]),
                    node[:2],
                )
    coordinates = {}
    locations = {}
    for key, (destination_id, point, distance, xy) in directed_locations.items():
        if destination_id not in expected:
            continue
        uses = features[key][2]
        legacy_counts[destination_id] += len(uses)
        legacy_types[destination_id].update(uses)
        locations[key] = (destination_id, point, distance)
        coordinates[destination_id] = xy

    full = full_rules is not None
    assignments = {}
    duplicates = {}
    if full:
        assignments = {
            key: resolve_rule(features[key][1], features[key][2], matches.get(key, ()), full_rules)
            for key in locations
        }
        labels = {
            key: (rule["trip_purpose"], facility_label(rule, features[key][1], ""))
            for key, rule in assignments.items()
            if rule is not None
        }
        duplicates = named_site_links(
            features, labels, {key: loc[0] for key, loc in locations.items()}
        )
        # If the polygon did not make the fixed candidate set, keep the point
        # as the representative instead of dropping a selected destination.
        links = {key: owner for key, owner in links.items() if owner is None or owner in locations}
    for key, location in locations.items():
        feature = features[key]
        linked_building = building_links.get(key)
        row = facility_row(
            key,
            feature,
            matches.get(key, ()),
            coefficients,
            links,
            (linked_building, features[linked_building]) if linked_building else None,
            location,
        )
        row["matched_legacy_purposes"] = list(feature[2])
        if full:
            row = full_facility_row(row, feature[1], assignments[key], duplicates.get(key))
        details[location[0]].append(row)
    totals, types = [], []
    score_unit = ARRIVALS if full else SCORE_UNIT

    def destination_order(item):
        key = item[0]
        return (0, int(key)) if key.isdecimal() else (1, key)

    for destination_id, (old, purposes) in sorted(expected.items(), key=destination_order):
        if legacy_counts[destination_id] != old or sorted(legacy_types[destination_id]) != purposes:
            raise ValueError(f"Legacy A1 parity failed for destination {destination_id}")
        rows = details[destination_id]
        groups = defaultdict(list)
        for row in rows:
            groups[row["trip_purpose"], row["facility_type"]].append(row)
        for (purpose, facility_type), group in sorted(
            groups.items(), key=lambda item: str(item[0])
        ):
            retained = [row for row in group if row["dedup_status"] != "duplicate"]
            summary = summarize(group, full=full)
            area = summary["effective_floor_area_m2"]
            units = {row["size_unit"] for row in retained if row["size_unit"] is not None}
            types.append(
                {
                    **summary,
                    "destination_id": destination_id,
                    "trip_purpose": purpose,
                    "facility_type": facility_type,
                    "footprint_area_m2": subtotal(retained, "footprint_area_m2"),
                    "size_quantity": subtotal(retained, "size_quantity")
                    if full and len(units) == 1
                    else None
                    if full
                    else area,
                    "size_unit": next(iter(units)) if len(units) == 1 else None,
                    "rate_ids": sorted({row["rate_id"] for row in group if row["rate_id"]}),
                    "type_score_subtotal": subtotal(group, "score_contribution"),
                    "score_unit": score_unit if purpose is not None else None,
                }
            )
        total = subtotal(rows, "score_contribution")
        summary = summarize(rows, full=full)
        x, y = coordinates[destination_id]
        totals.append(
            {
                **summary,
                "destination_id": destination_id,
                "destination_type": purposes,
                "destination_x": x,
                "destination_y": y,
                "crs": crs,
                "matched_purposes": sorted(
                    {row["trip_purpose"] for row in rows if row["trip_purpose"]}
                ),
                "matched_facility_types": sorted(
                    {row["facility_type"] for row in rows if row["trip_purpose"]}
                ),
                "legacy_destination_attractiveness": old,
                "known_score_subtotal": total,
                "destination_attractiveness": old
                if mode == "legacy"
                else total
                if summary["score_status"] == "complete"
                else 0.0
                if summary["score_status"] == "representation_only"
                else None,
                "score_unit": "legacy_purpose_count" if mode == "legacy" else score_unit,
                "scoring_rule": mode,
            }
        )
    return totals, types, [row for total in totals for row in details[total["destination_id"]]]


def prepare_attractiveness(
    a1_bundle,
    study,
    mapping,
    rates,
    output_root,
    *,
    mode="legacy",
    full_rate_table=None,
    walking_network=None,
):
    """Score a historical A1 or a directed A1 with its exact walking network."""
    out = Path(output_root).resolve()
    with artifact_run(out, "study-pedestrian-attractiveness") as run:
        return _prepare_attractiveness(
            a1_bundle,
            study,
            mapping,
            rates,
            out,
            mode=mode,
            full_rate_table=full_rate_table,
            walking_network=walking_network,
            run=run,
        )


def _prepare_attractiveness(
    a1_bundle, study, mapping, rates, out, *, mode, full_rate_table, walking_network, run
):
    manifest, tables = load_candidates(a1_bundle, run=run)
    if walking_network is None and manifest["version"] != A1_VERSION:
        raise ValueError("This iteration requires the fixed Hannover stratified K20 5 km A1.")
    provenance = manifest["provenance"]
    study = Path(study)
    study_file = study / "study.json"
    if checksum(study_file) != provenance["study_sha256"]:
        raise ValueError("Study does not match the fixed spatial A1.")
    run.add(file_evidence("study", study_file, expected=provenance["study_sha256"]))
    expected = target_scores(tables[PATH_FILE])
    input_files = [Path(path) for path in (mapping, rates, full_rate_table) if path is not None]
    input_hashes = {path.name: checksum(path) for path in input_files}
    if len(input_hashes) != len(input_files):
        raise ValueError("Attractiveness configuration filenames must be distinct.")
    run.add(
        *(
            file_evidence("attractiveness_configuration", path, expected=input_hashes[path.name])
            for path in input_files
        )
    )
    rules, coefficients = read_rules(mapping, rates)
    full_rules = load_full_rules(full_rate_table) if full_rate_table else None
    study_manifest = read_json(study_file)
    locations = None
    if walking_network is None:
        features = {}
        graph, _, source = study_osm(study, study_manifest, evidence=features)
    else:
        from uas_planner.pedestrian.artifacts.network import load_walking_network
        from uas_planner.pedestrian.network.attachments import attach_walking_endpoints
        from uas_planner.pedestrian.network.inputs import study_osm_features

        graph, access, evidence, network = load_walking_network(
            walking_network, provenance["study_sha256"], study_manifest
        )
        if network != provenance.get("walking_network"):
            raise ValueError("Facility scoring requires the exact directed network of the A1.")
        run.add(evidence)
        features = {}
        _, facilities, source = study_osm_features(
            study, study_manifest, evidence=features, include_roads=False, legacy_access=False
        )
        locations = {}
        attach_walking_endpoints(graph, access, facilities, facility_locations=locations)
    if source["sha256"] != provenance["source"]["sha256"]:
        raise ValueError("OSM source does not match the fixed spatial A1.")
    run.add(
        *(
            file_evidence("osm", safe_file(study, name), expected=digest, name=name)
            for name, digest in source["sha256"].items()
        )
    )
    totals, types, details = score_destinations(
        expected,
        graph,
        features,
        rules,
        coefficients,
        mode,
        provenance["crs"],
        full_rules=full_rules,
        directed_locations=locations,
    )
    if any(checksum(path) != input_hashes[path.name] for path in input_files):
        raise ValueError("An attractiveness configuration changed during scoring.")
    if not isclose(
        fsum(row["known_score_subtotal"] or 0 for row in totals),
        fsum(row["type_score_subtotal"] or 0 for row in types),
        rel_tol=1e-12,
    ):
        raise ValueError("Destination and facility-type scores do not reconcile.")
    validation = {
        "destinations": len(expected),
        "legacy_parity_destinations": len(totals),
        "scoring_status_counts": dict(Counter(row["score_status"] for row in totals)),
        "feature_reason_counts": dict(Counter(row["score_reason"] or "scored" for row in details)),
        "detail_rows": len(details),
        "type_rows": len(types),
        "scored_fallback_facilities": sum(row["fallback_facility_count"] for row in totals),
        "scored_facilities_by_purpose": dict(
            Counter(row["trip_purpose"] for row in details if row["score_status"] == "scored")
        ),
        "rate_evidence_counts": dict(
            Counter(row["rate_evidence"] for row in details if row.get("rate_evidence"))
        ),
        "fallback_method_counts": dict(
            Counter(
                row["fallback_method"]
                for row in details
                if row["score_status"] == "scored" and row["fallback_method"]
            )
        ),
        "numeric_destinations": sum(
            row["destination_attractiveness"] is not None for row in totals
        ),
    }
    schema_manifest = {
        name: [
            {"name": field.name, "type": str(field.type), "nullable": field.nullable}
            for field in schema
        ]
        for name, schema in SCHEMAS.items()
    }
    with staging_directory(out, COLLECTION) as stage:
        for (name, schema), rows in zip(SCHEMAS.items(), (totals, types, details), strict=True):
            write_rows(stage / name, schema, rows)
        (stage / "validation.json").write_text(
            json.dumps(validation, indent=2) + "\n", encoding="utf-8"
        )
        version = run.publish(
            stage,
            {
                "type": COLLECTION,
                "a1_version": manifest["version"],
                "stage": "D.1",
                "implementation_version": 2 if walking_network is None else 3,
                "study_sha256": provenance["study_sha256"],
                "osm_sha256": source["sha256"],
                "profile": FULL_PROFILE if full_rules is not None else PURPOSE,
                "scoring_rule": mode,
                "crs": provenance["crs"],
                "units": {
                    "area": "m2",
                    "distance": "m",
                    "facility_score": ARRIVALS if full_rules is not None else SCORE_UNIT,
                },
                "null_convention": "Unavailable, not applicable, or incomplete profile score.",
                "inputs": input_hashes,
                "row_counts": dict(zip(SCHEMAS, map(len, (totals, types, details)), strict=True)),
                "schemas": schema_manifest,
            },
            settings={
                "mode": mode,
                "profile": FULL_PROFILE if full_rules is not None else PURPOSE,
                "crs": provenance["crs"],
            },
            file_names=[*SCHEMAS, "validation.json"],
        )
    return {"artifact_path": str(out / "artifacts" / COLLECTION / version), **validation}
