"""Scenario rates for observed facilities without a published shopping coefficient."""

from csv import DictReader
from math import isfinite
from pathlib import Path

from shapely import STRtree

FULL_PROFILE = "full_destination_scenario"
ARRIVALS = "estimated_arrivals/day"


def load_full_rules(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        rules = list(DictReader(stream))
    ids = set()
    for rule in rules:
        key = rule["rule_id"]
        if not key or key in ids or not rule["rate_evidence"] or not rule["size_reference"]:
            raise ValueError(f"Missing evidence or duplicate scenario rule: {key}")
        ids.add(key)
        for field in ("default_size", "area_per_unit", "rate"):
            if field == "area_per_unit" and not rule[field]:
                rule[field] = None
                continue
            n = positive_number(rule[field])
            if n is None:
                raise ValueError(f"Invalid {field} for scenario rule {key}")
            rule[field] = n
        rule["osm_values"] = rule["osm_values"].split("|")
    if not rules:
        raise ValueError("Full profile rate table is empty.")
    return rules


def positive_number(value):
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    return n if isfinite(n) and n > 0 else None


def resolve_rule(tags, legacy_purposes, shopping_matches, rules):
    for rule in rules:
        if rule["legacy_purpose"] and rule["legacy_purpose"] not in legacy_purposes:
            continue
        key = rule["osm_key"]
        if key == "$daily":
            if not shopping_matches or (
                tags.get("shop") and not any(m["osm_key"] == "shop" for m in shopping_matches)
            ):
                continue
        elif (
            key
            and tags.get(key) not in rule["osm_values"]
            and not ("*" in rule["osm_values"] and tags.get(key))
        ):
            continue
        return rule
    return None


def facility_label(rule, tags, current):
    label = rule["facility_type"]
    if label == "$shopping":
        return current
    return tags.get(label[1:], current) if label.startswith("$") else label


def named_site_links(features, labels, retained_nodes):
    """Collapse corroborating names only within the same destination node."""
    polygons = [
        key
        for key in labels
        if key in retained_nodes and features[key][0].geom_type in {"Polygon", "MultiPolygon"}
    ]
    tree = STRtree([features[key][0] for key in polygons])
    duplicates = {}
    for key in labels.keys() & retained_nodes.keys():
        geom, tags, _ = features[key]
        name = " ".join(tags.get("name", "").casefold().split())
        if not name or geom.geom_type != "Point":
            continue
        matches = [
            polygons[index]
            for index in tree.query(geom, predicate="covered_by")
            if retained_nodes[polygons[index]] == retained_nodes[key]
            and labels[polygons[index]] == labels[key]
            and " ".join(features[polygons[index]][1].get("name", "").casefold().split()) == name
        ]
        if len(matches) == 1:
            duplicates[key] = matches[0]
    return duplicates


def full_facility_row(row, tags, rule, duplicate):
    row["score_unit"] = ARRIVALS
    row["matched_rule_ids"] = [*row["matched_rule_ids"], *([rule["rule_id"]] if rule else [])]
    # The published rate applies only when its specific tag match controls the
    # facility purpose. A retail land-use match alone does not override a service.
    published = row["rate_value"] is not None and rule and rule["trip_purpose"] == "shopping_daily"
    if rule:
        row["trip_purpose"] = rule["trip_purpose"]
        row["facility_type"] = facility_label(rule, tags, row["facility_type"])
    if duplicate is not None:
        row.update(
            facility_id="/".join(duplicate),
            dedup_status="duplicate",
            retained_osm_element_type=duplicate[0],
            retained_osm_id=duplicate[1],
            score_status="excluded",
            score_reason="duplicate_named_facility",
            score_contribution=None,
        )
        return row
    if row["dedup_status"] == "duplicate":
        row["score_contribution"] = None
        return row
    if not rule:
        row.update(
            score_status="unresolved",
            score_reason="no_full_profile_rule",
            score_contribution=None,
        )
        return row

    unit = "floor_m2" if published else rule["size_unit"]
    fallback = row["fallback_method"]
    area = row["effective_floor_area_m2"]
    quantity = None
    size_source = None
    if unit == "floor_m2":
        quantity, size_source = area, row["size_source"]
    elif unit in {"workplaces", "students"}:
        candidates = (
            ("employees",)
            if unit == "workplaces"
            else ("students", "capacity:students", "capacity:pupils", "capacity")
        )
        for tag in candidates:
            if (n := positive_number(tags.get(tag))) is not None:
                quantity, size_source = n, f"osm:{tag}"
                break
        if quantity is None and rule["area_per_unit"]:
            if area is None and tags.get("building") not in (None, "no"):
                footprint = row["footprint_area_m2"]
                levels = positive_number(tags.get("building:levels")) or 1
                if footprint:
                    area = footprint * levels
                    row.update(
                        effective_floor_area_m2=area,
                        area_source="building_footprint_times_levels",
                        building_levels_used=levels,
                        occupancy_fraction=1.0,
                    )
            if area:
                quantity = max(1.0, area / rule["area_per_unit"])
                size_source = "floor_area_divided_by_scenario_area_per_unit"
                fallback = "area_to_capacity"
    elif unit == "facility":
        quantity, size_source = 1.0, "mapped_osm_facility"
    if quantity is None:
        quantity, size_source = rule["default_size"], "scenario_default_size"
        fallback = f"default_{unit}"

    rate = row["rate_value"] if published else rule["rate"]
    status = "published_table_3" if published else rule["rate_evidence"]
    source = (
        row["rate_source"]
        if published
        else "https://www.ainring.de/cdn/uploads/6-7-anhang-3-neuverkehre-bplan.pdf#page=1"
        if status == "transferred_attendance"
        else "iteration-025-full-profile.csv"
    )
    if not published:
        fallback = fallback or "scenario_rate"
    row.update(
        size_quantity=quantity,
        size_unit=unit,
        size_source=size_source,
        rate_id=row["rate_id"] if published else rule["rule_id"],
        rate_value=rate,
        rate_unit=f"arrivals/{unit}/day",
        rate_source=source,
        rate_evidence=status,
        size_reference=rule["size_reference"],
        fallback_method=fallback,
        score_contribution=quantity * rate,
        score_status="scored",
        score_reason=None,
    )
    return row
