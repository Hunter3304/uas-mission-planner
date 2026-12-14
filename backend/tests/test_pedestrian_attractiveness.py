from pathlib import Path

import networkx as nx
import pytest
from shapely.geometry import Point, box

from uas_planner.acquisition.pedestrian_attractiveness import read_rules, score_destinations
from uas_planner.acquisition.pedestrian_attractiveness_full import load_full_rules

DATA_SOURCES = Path(__file__).resolve().parents[2] / "doc" / "data-sources"


def test_shopping_facility_scores_reconcile_without_double_counting():
    rules, rates = read_rules(
        DATA_SOURCES / "iteration-025-osm-tag-mapping.csv",
        DATA_SOURCES / "iteration-025-attraction-rates.csv",
    )
    graph = nx.Graph()
    graph.add_nodes_from([(0, 0, "0"), (400, 0, "0"), (800, 0, "0")])
    features = {
        ("way", "1"): (
            box(-25, -10, 25, 10),
            {"shop": "supermarket", "building": "yes"},
            ("errands",),
        ),
        ("node", "2"): (Point(0, 0), {"shop": "supermarket"}, ("errands",)),
        ("way", "3"): (box(0, 12, 10, 17), {"shop": "bakery", "building": "yes"}, ("errands",)),
        ("node", "4"): (Point(400, 0), {"shop": "supermarket"}, ("errands",)),
        ("way", "5"): (box(395, 10, 405, 15), {"shop": "bakery", "building": "yes"}, ("errands",)),
        ("way", "6"): (box(795, -5, 805, 5), {"landuse": "retail"}, ("errands",)),
    }
    expected = {"0": (3, ["errands"]), "1": (2, ["errands"]), "2": (1, ["errands"])}
    totals, types, details = score_destinations(
        expected, graph, features, rules, rates, "facility-based", "EPSG:25832"
    )
    assert totals[0]["destination_attractiveness"] == pytest.approx(1365)
    assert totals[0]["scored_facility_count"] == 2
    assert totals[1]["destination_attractiveness"] is None
    assert totals[1]["known_score_subtotal"] == pytest.approx(165)
    assert totals[2]["score_status"] == "unresolved"
    assert sum(row["type_score_subtotal"] or 0 for row in types) == pytest.approx(1530)
    reasons = {row["osm_id"]: row["score_reason"] for row in details}
    assert reasons["2"] == "duplicate_point_representation"
    assert reasons["4"] == "missing_occupied_area"
    assert reasons["6"] == "missing_rate"
    legacy, _, _ = score_destinations(
        expected, graph, features, rules, rates, "legacy", "EPSG:25832"
    )
    assert [row["destination_attractiveness"] for row in legacy] == [3, 2, 1]


def test_point_can_use_unambiguous_named_building():
    rules, rates = read_rules(
        DATA_SOURCES / "iteration-025-osm-tag-mapping.csv",
        DATA_SOURCES / "iteration-025-attraction-rates.csv",
    )
    graph = nx.Graph()
    graph.add_node((0, 0, "0"))
    features = {
        ("way", "1"): (box(-25, -10, 25, 10), {"building": "yes", "name": "Shop A"}, ()),
        ("node", "2"): (Point(0, 0), {"shop": "supermarket", "name": "Shop A"}, ("errands",)),
    }
    totals, _, details = score_destinations(
        {"0": (1, ["errands"])}, graph, features, rules, rates, "facility-based", "EPSG:25832"
    )
    assert totals[0]["destination_attractiveness"] == pytest.approx(1200)
    assert totals[0]["fallback_facility_count"] == 1
    assert details[0]["building_osm_id"] == "1"
    assert details[0]["area_source"] == "named_containing_building"


def test_retail_site_polygon_is_not_floor_area():
    rules, rates = read_rules(
        DATA_SOURCES / "iteration-025-osm-tag-mapping.csv",
        DATA_SOURCES / "iteration-025-attraction-rates.csv",
    )
    graph = nx.Graph()
    graph.add_node((0, 0, "0"))
    features = {
        ("way", "1"): (
            box(-200, -50, 200, 50),
            {"shop": "supermarket", "landuse": "retail"},
            ("errands",),
        ),
    }
    totals, _, details = score_destinations(
        {"0": (1, ["errands"])}, graph, features, rules, rates, "facility-based", "EPSG:25832"
    )
    assert totals[0]["destination_attractiveness"] is None
    assert details[0]["footprint_area_m2"] == 40000
    assert details[0]["effective_floor_area_m2"] is None
    assert details[0]["score_reason"] == "missing_occupied_area"


def test_full_profile_uses_type_specific_size_and_one_primary_purpose():
    rules, rates = read_rules(
        DATA_SOURCES / "iteration-025-osm-tag-mapping.csv",
        DATA_SOURCES / "iteration-025-attraction-rates.csv",
    )
    full_rules = load_full_rules(DATA_SOURCES / "iteration-025-full-profile.csv")
    graph = nx.Graph()
    graph.add_node((0, 0, "0"))
    features = {
        ("way", "1"): (
            box(-25, -10, 25, 10),
            {"shop": "supermarket", "building": "commercial"},
            ("errands", "work"),
        ),
        ("node", "2"): (
            Point(0, 0),
            {"amenity": "school", "isced:level": "1", "capacity:students": "200"},
            ("education",),
        ),
        ("node", "3"): (Point(0, 0), {"office": "company", "employees": "20"}, ("work",)),
        ("node", "4"): (Point(0, 0), {"leisure": "playground"}, ("leisure",)),
        ("node", "5"): (Point(0, 0), {"shop": "kiosk"}, ("errands",)),
    }
    totals, types, details = score_destinations(
        {"0": (6, ["education", "errands", "leisure", "work"])},
        graph,
        features,
        rules,
        rates,
        "facility-based",
        "EPSG:25832",
        full_rules=full_rules,
    )
    assert totals[0]["destination_attractiveness"] == pytest.approx(1509.5)
    assert totals[0]["score_unit"] == "estimated_arrivals/day"
    assert len(types) == 5
    by_id = {row["osm_id"]: row for row in details}
    assert by_id["1"]["rate_evidence"] == "published_table_3"
    assert by_id["2"]["size_source"] == "osm:capacity:students"
    assert by_id["3"]["score_contribution"] == pytest.approx(17)
    assert by_id["5"]["fallback_method"] == "default_floor_m2"
