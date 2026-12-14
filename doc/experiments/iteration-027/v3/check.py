"""Validate the v3 stair fix and compare endpoint and network outcomes on frozen ODs."""

import argparse
import csv
import io
import json
from collections import Counter
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

import networkx as nx
import pyarrow.parquet as pq
from build_network import V2_SHA, build, v2
from endpoints import eligible_arrivals, matches_facility, review_destinations
from uas_planner.core.geodata import checksum
from verify import attachments, components, distances, validate

BASELINE_SCREEN_SHA = "17df32a33ed076c1658f326cbf69fc9ff5d5b2e9888dc3f4808d22e218c01c0a"
TARGET_OD = "109239:46576"


def stair_fixture(second_level, second_incline, landing_tags=None):
    """Build the complete graph, including the case collapsed into one v1 state."""
    tags = {"highway": "steps", "level": "0;1", "incline": "up"}
    ways = {
        "10": [[4, 1, 2], tags],
        "11": [[2, 3], {**tags, "level": second_level, "incline": second_incline}],
    }
    nodes = {
        str(ref): [0, 0, (landing_tags or {}) if ref == 2 else {}]
        for ref in (1, 2, 3, 4)
    }
    states, edges = {}, []
    for way, (refs, tag) in ways.items():
        level = tag["level"]
        for index, (a, b) in enumerate(pairwise(refs)):
            u, v = (str(a), level, "0"), (str(b), level, "0")
            for ref, state in ((a, u), (b, v)):
                states[state] = {"id": state, "x": float(ref), "y": 0.0}
            edges.append(
                {
                    "key": f"{way}:{index}:1",
                    "source": u,
                    "target": v,
                    "way": way,
                    "segment": index,
                    "direction": 1,
                    "length": float(abs(a - b)),
                    "shelter": "outdoor",
                }
            )
    graph, ledger = build(
        {
            "graph": {"nodes": list(states.values()), "edges": edges},
            "source_ways": ways,
            "source_nodes": nodes,
        }
    )
    a, b = ("4", "0;1", "0"), ("3", second_level, "0")
    assert nx.has_path(graph, a, ("2", "0;1", "0", "10", "in"))
    return graph, ledger, a, b


def fixtures():
    for text in ("0;1", "1;0"):
        graph, ledger, a, b = stair_fixture(text, "up")
        assert not nx.has_path(graph, a, b)
        assert any(
            reason == "blocked_different_landings" and not allowed
            for _, _, reason, allowed in ledger
        )
    graph, _, a, b = stair_fixture("1;0", "down")
    assert nx.has_path(graph, a, b)
    graph, _, a, b = stair_fixture("0;1", "down", {"level": "0"})
    assert not nx.has_path(graph, a, b)
    graph, _, a, b = stair_fixture("0;1", None)
    assert not nx.has_path(graph, a, b)

    facility = {"tags": {"level": "2"}, "node_refs": [2]}
    nodes = {"2": [0, 0, {"entrance": "yes", "level": "2"}]}
    arrivals = {"2": {2: [(("2", "2", "0"), (10.0, 0.0))]}}
    nearby = {2: [("2", 10.0, 0.0)]}
    matched = matches_facility("way", facility, (0, 0), arrivals, nearby, nodes)
    assert matched["status"] == "matched_source_entrance"
    assert (
        matches_facility(
            "way", {**facility, "node_refs": [3]}, (0, 0), arrivals, nearby, nodes
        )["status"]
        == "nearby_same_floor_entrance_unlinked"
    )
    assert matches_facility("way", facility, (161, 0), arrivals, nearby, nodes)[
        "status"
    ] == ("no_eligible_linked_entrance")
    nodes["2"][2]["foot"] = "no"
    assert matches_facility("way", facility, (0, 0), arrivals, nearby, nodes)[
        "status"
    ] == ("no_eligible_linked_entrance")
    # A matched entrance is an endpoint, with network reachability checked separately.
    graph = nx.DiGraph([("ground", "other"), ("upper", matched["state"])])
    assert components(graph)(("ground",), (matched["state"],)) == "separate_components"
    graph.add_edge("ground", "upper")
    assert components(graph)(("ground",), (matched["state"],)) == "reachable"


def historical_paths(audit, geometry, companion):
    receipts = json.loads((audit.parent / "phase2/receipts.json").read_bytes())[
        "artifacts"
    ]
    k20 = Path(receipts["K20"]["path"])
    k6 = Path(receipts["K6"]["path"]) / "walking_paths.parquet"
    for path, digest in (
        (geometry, receipts["geometry"]["files"]["nodes.parquet"]),
        (
            companion,
            receipts["geometry"]["files"]["destination_facility_snapping.parquet"],
        ),
        (k20, receipts["K20"]["zip_sha256"]),
        (k6, receipts["K6"]["files"][k6.name]),
    ):
        if checksum(path) != digest:
            raise ValueError(f"Unexpected historical input: {path.name}")
    columns = ["path_id", "origin_id", "destination_id", "path_length_m"]
    with ZipFile(k20) as archive:
        rows = pq.read_table(
            io.BytesIO(archive.read("walking_paths.parquet")), columns=columns
        )
    return rows.to_pandas(), pq.read_table(k6, columns=columns).to_pandas()


def screen(
    rows,
    classify,
    origins,
    destinations,
    control_destinations,
    decisions,
    v2_screen,
    output,
):
    changes, former_unmapped, restored, counts, matched_by_network = (
        Counter() for _ in range(5)
    )
    control_counts, control_changes = Counter(), Counter()
    with (
        v2_screen.open(newline="", encoding="utf-8") as previous,
        output.open(
            "x",
            newline="",
            encoding="utf-8",
        ) as stream,
    ):
        writer = csv.writer(stream)
        writer.writerow(
            [
                "path_id",
                "v2_status",
                "v3_with_v2_endpoint_policy",
                "v3_status",
                "origin_reason",
                "destination_reason",
                "destination_attachment",
                "v2_old_path_break",
            ]
        )
        for row, old in zip(
            rows.itertuples(index=False), csv.DictReader(previous), strict=True
        ):
            assert row.path_id == old["path_id"]
            a, b = origins[row.origin_id], destinations[row.destination_id]
            status = classify(a, b)
            earlier = old["v2_status"]
            control = classify(a, control_destinations[row.destination_id])
            reasons = tuple(value if isinstance(value, str) else "" for value in (a, b))
            endpoint = decisions.get(str(row.destination_id), {}).get("status", "")
            counts[status] += 1
            changes[f"{earlier} -> {status}"] += 1
            control_counts[control] += 1
            control_changes[f"{earlier} -> {control}"] += 1
            if endpoint == "matched_source_entrance":
                matched_by_network[status] += 1
            if earlier == "unmapped":
                former_unmapped[status] += 1
                if status == "unmapped":
                    restored["+".join(sorted(set(filter(None, reasons))))] += 1
            writer.writerow(
                [
                    row.path_id,
                    earlier,
                    control,
                    status,
                    *reasons,
                    endpoint,
                    old["v1_old_path_break"],
                ]
            )
    assert len(rows) == 206601 and sum(former_unmapped.values()) == 4932
    return {
        "k20": dict(counts),
        "status_changes": dict(changes),
        "v3_with_v2_endpoint_policy": dict(control_counts),
        "status_changes_with_v2_endpoint_policy": dict(control_changes),
        "v2_unmapped_recheck": dict(former_unmapped),
        "v2_unmapped_remaining_reasons": dict(restored),
        "network_status_with_source_entrance": dict(matched_by_network),
    }


def probes(audit, datasets, graph, classify, origins, destinations, output):
    status_counts, thresholds = Counter(), Counter()
    max_delta = 0.0
    with (
        (audit / "od.csv").open(newline="", encoding="utf-8") as source,
        output.open(
            "x",
            newline="",
            encoding="utf-8",
        ) as stream,
    ):
        writer = csv.writer(stream)
        writer.writerow(
            [
                "archive",
                "path_id",
                "probe",
                "frozen_m",
                "v3_status",
                "v3_m",
                "origin_reason",
                "destination_reason",
                "threshold_change",
            ]
        )
        for probe in csv.DictReader(source):
            label, pid = probe["archive"], probe["path_id"]
            row = datasets[label].loc[pid]
            a, b = origins[row.origin_id], destinations[row.destination_id]
            status, length, change = classify(a, b), None, ""
            if status == "reachable":
                length, delta = distances(graph, a, b)
                assert length is not None
                max_delta = max(max_delta, delta)
                difference = length - row.path_length_m
                status = (
                    "same"
                    if abs(difference) < 1e-7
                    else "shorter"
                    if difference < 0
                    else "longer"
                )
                limit = 5000 if label == "K20" else 2500
                if (length > limit) != (row.path_length_m > limit):
                    change = "above_limit" if length > limit else "within_limit"
                    thresholds[f"{label}: {change}"] += 1
            status_counts[f"{label}: {status}"] += 1
            writer.writerow(
                [
                    label,
                    pid,
                    probe["probe"],
                    row.path_length_m,
                    status,
                    length,
                    a if isinstance(a, str) else "",
                    b if isinstance(b, str) else "",
                    change,
                ]
            )
    assert sum(status_counts.values()) == 491
    return dict(status_counts), dict(thresholds), max_delta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in (
        "v1",
        "v2",
        "v3",
        "v2-screen",
        "audit",
        "geometry",
        "companion",
        "facilities",
        "output",
    ):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    fixtures()
    for path, expected in (
        (args.v1, v2.V1_SHA),
        (args.v2, V2_SHA),
        (args.v2_screen, BASELINE_SCREEN_SHA),
    ):
        if checksum(path) != expected:
            raise ValueError(f"Unexpected frozen comparison file: {path.name}")
    baseline, artifact, facility_source = (
        json.loads(path.read_bytes()) for path in (args.v1, args.v3, args.facilities)
    )
    if (
        artifact["manifest"]["v2_sha256"] != V2_SHA
        or facility_source["pbf_sha256"] != baseline["manifest"]["pbf_sha256"]
        or facility_source["facility_companion_sha256"] != checksum(args.companion)
    ):
        raise ValueError("Mismatched graph or facility provenance")
    graph = validate(baseline, artifact)
    print(
        "Physical arc conservation and synthetic and historical stair checks passed.",
        flush=True,
    )
    k20, k6 = historical_paths(args.audit, args.geometry, args.companion)
    origins, destinations, _, legacy_origins, legacy_destinations = attachments(
        baseline,
        graph,
        args.geometry,
    )
    control = destinations.copy()
    decisions = review_destinations(
        baseline,
        graph,
        destinations,
        pq.read_table(args.companion).to_pylist(),
        facility_source["facilities"],
    )
    classify = components(graph)
    args.output.mkdir()
    results = screen(
        k20,
        classify,
        origins,
        destinations,
        control,
        decisions,
        args.v2_screen,
        args.output / "k20-screen.csv",
    )
    print("K20 v3", results["k20"], flush=True)
    print(
        "K20 v3 with v2 endpoint policy",
        results["v3_with_v2_endpoint_policy"],
        flush=True,
    )
    datasets = {"K20": k20.set_index("path_id"), "K6": k6.set_index("path_id")}
    distance_results, thresholds, max_delta = probes(
        args.audit,
        datasets,
        graph,
        classify,
        origins,
        destinations,
        args.output / "od-probes.csv",
    )
    target = datasets["K20"].loc[TARGET_OD]
    target_report = {
        "path_id": TARGET_OD,
        "endpoint": decisions[str(target.destination_id)],
        "v3_status": classify(
            origins[target.origin_id], destinations[target.destination_id]
        ),
        "v3_status_using_v1_anchors": classify(
            legacy_origins[target.origin_id],
            legacy_destinations[target.destination_id],
        ),
    }
    arrivals = eligible_arrivals(
        graph, baseline["source_ways"], baseline["source_nodes"]
    )
    for facility in target_report["endpoint"]["facilities"]:
        for hint in facility.get("nearby_unlinked", []):
            candidates = tuple(
                state
                for floor, states in arrivals.get(hint["node"], {}).items()
                if str(floor) == facility["floor"]
                for state, _ in states
            )
            hint["reachability_as_diagnostic_only"] = classify(
                origins[target.origin_id],
                candidates or "no_eligible_arrival",
            )
    (args.output / "endpoint-decisions.json").write_text(
        json.dumps(decisions, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    report = {
        "hashes": {
            key: checksum(path)
            for key, path in (
                ("v1", args.v1),
                ("v2", args.v2),
                ("v3", args.v3),
                ("v2_screen", args.v2_screen),
                ("facility_companion", args.companion),
                ("facility_extract", args.facilities),
                ("validator", Path(__file__)),
                ("endpoint_policy", Path(__file__).with_name("endpoints.py")),
            )
        },
        "graph_counts": artifact["manifest"]["counts"],
        **results,
        "destination_decisions": dict(
            Counter(item["status"] for item in decisions.values())
        ),
        "od_distance_probes": distance_results,
        "threshold_crossings": thresholds,
        "max_solver_delta_m": max_delta,
        "stair_od": target_report,
    }
    (args.output / "report.json").write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "v2_unmapped_recheck": results["v2_unmapped_recheck"],
                "stair_od": target_report,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
