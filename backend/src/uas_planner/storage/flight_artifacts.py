"""Capture the graph actually passed to A* or Dijkstra and its exposure intersections."""

from shapely import LineString

from uas_planner.flight.flight_graph import edge_id as edge_id
from uas_planner.flight.flight_graph import nominal_flight_parameters, nominal_traversal
from uas_planner.storage.artifacts import (
    ParquetRows,
    bundle_reference,
    publish_bundle,
    staging_directory,
    write_rows,
)


def record_graph(directory, graph, inputs):
    import pyarrow as pa

    positions, edges, excluded, coordinates, grid, model = graph
    search_scenario = grid.get("effective_scenario") or grid.get("assumptions")
    scenario = search_scenario or inputs.get("effective_scenario") or inputs.get("scenario")
    interval_keys = ("mission_start", "mission_end")
    assessed_interval = (
        {key: search_scenario[key] for key in interval_keys}
        if search_scenario and all(key in search_scenario for key in interval_keys)
        else None
    )
    speed, power = nominal_flight_parameters(scenario or grid.get("assumptions") or {})
    flight_edges = {edge.edge_id: edge for edge in grid.get("_flight_edges", ())}
    text, number = pa.string(), pa.float64()
    nodes_schema = pa.schema(
        [
            ("node_id", text),
            ("x", number),
            ("y", number),
            ("z", number),
            ("is_start", pa.bool_()),
            ("is_end", pa.bool_()),
        ]
    )
    edge_schema = pa.schema(
        [
            ("edge_id", text),
            ("from_node", text),
            ("to_node", text),
            ("direction", text),
            ("length_m", number),
            ("nominal_duration_s", number),
            ("nominal_energy_wh", number),
            ("objective_cost", number),
            ("geometry", pa.binary()),
            ("feasible", pa.bool_()),
            ("coverage_status", text),
        ]
    )
    intersection_schema = pa.schema(
        [
            ("edge_id", text),
            ("cell_id", text),
            ("segment_order", pa.int64()),
            ("intersection_length_m", number),
            ("entry_distance_m", number),
            ("exit_distance_m", number),
            ("coverage_status", text),
            ("density_people_km2", number),
            ("in_search_graph", pa.bool_()),
        ]
    )
    has_exposure = hasattr(model, "coverage_pieces")
    with staging_directory(directory, "flight-graphs") as stage:
        write_rows(
            stage / "flight_nodes.parquet",
            nodes_schema,
            (
                {
                    "node_id": node,
                    "x": x,
                    "y": y,
                    "is_start": node == "start",
                    "is_end": node == "end",
                }
                for node, (x, y) in sorted(positions.items())
            ),
        )
        with (
            ParquetRows(stage / "flight_edges.parquet", edge_schema) as graph_edges,
            ParquetRows(
                stage / "edge_cell_intersections.parquet", intersection_schema
            ) as intersections,
        ):

            def save(start, end, length, cost, included):
                identifier = edge_id(start, end)
                if included:
                    edge = flight_edges.get(identifier)
                    if edge is None:
                        duration, energy = nominal_traversal(length, speed, power)
                    else:
                        duration, energy = edge.nominal_duration_s, edge.nominal_energy_wh
                    graph_edges.append(
                        {
                            "edge_id": identifier,
                            "from_node": start,
                            "to_node": end,
                            "length_m": length,
                            "nominal_duration_s": duration,
                            "nominal_energy_wh": energy,
                            "objective_cost": cost,
                            "direction": "both",
                            "geometry": LineString((coordinates[start], coordinates[end])).wkb,
                            "feasible": True,
                            "coverage_status": "assessed" if has_exposure else "inapplicable",
                        }
                    )
                pieces = (
                    model.coverage_pieces(coordinates[start], coordinates[end])
                    if has_exposure
                    else ()
                )
                for order, (entry, exit_, cell, coverage, density) in enumerate(pieces):
                    intersections.append(
                        {
                            "edge_id": identifier,
                            "cell_id": cell,
                            "segment_order": order,
                            "intersection_length_m": exit_ - entry,
                            "entry_distance_m": entry,
                            "exit_distance_m": exit_,
                            "coverage_status": coverage,
                            "density_people_km2": density,
                            "in_search_graph": included,
                        }
                    )

            for start, end, length, *weights in edges:
                save(start, end, length, weights[0] if weights else length, True)
            for start, end in excluded:
                save(start, end, None, None, False)

        version = publish_bundle(
            stage,
            {
                "type": "flight_graph",
                "node_crs": grid["analysis_crs"],
                "edge_geometry_crs": "EPSG:4326",
                "geometry_encoding": "WKB",
                "distance_unit": "m",
                "dimensions": 2,
                "cell_size_m": grid["cell_size_m"],
                "constraints": grid.get("assumptions"),
                "source_versions": grid.get("evidence_sources"),
                "scenario": scenario,
                "assessment_scope": "search_snapshot",
                "assessed_interval": assessed_interval,
                "nominal_flight_parameters": {"speed_m_s": speed, "cruise_power_w": power},
                "dataset_id": inputs.get("dataset_id"),
                "terrain_id": inputs.get("terrain_id"),
                "feasible_edges_only": True,
                "undirected": True,
                "exposure_coverage": "evaluated" if has_exposure else "inapplicable",
                "exposure_model": model.provenance if has_exposure else None,
            },
        )
    return bundle_reference(directory, "flight-graphs", version)
