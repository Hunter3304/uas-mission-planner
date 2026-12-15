"""Build the discrete flight graph from assessed corridor cells and connectors."""

import json
from dataclasses import dataclass
from math import ceil, hypot
from time import perf_counter

from pyproj import Transformer
from shapely.geometry import box, mapping
from shapely.ops import transform

from uas_planner.core.grid import MAX_GRID_CELLS
from uas_planner.core.validation import nonnegative


def edge_id(start, end):
    return json.dumps(sorted((start, end)), separators=(",", ":"))


def nominal_flight_parameters(scenario):
    speed = scenario.get("speed_m_s")
    power = scenario.get("cruise_power_w")
    for value, name in ((speed, "Cruise speed"), (power, "Cruise power")):
        if value is not None and nonnegative(value, name) == 0:
            raise ValueError(f"{name} must be positive.")
    if power is not None and speed is None:
        raise ValueError("Cruise power requires a cruise speed.")
    return speed, power


def nominal_traversal(length_m, speed_m_s, cruise_power_w):
    duration = None if speed_m_s is None else length_m / speed_m_s
    energy = None if cruise_power_w is None else duration * (cruise_power_w / 3600)
    return duration, energy


class GraphPreparationTimeout(RuntimeError):
    """The graph or its static scores could not be prepared before the deadline."""


@dataclass(frozen=True)
class FlightEdge:
    tail: str
    head: str
    length_m: float
    nominal_duration_s: float | None = None
    nominal_energy_wh: float | None = None

    @property
    def edge_id(self):
        return edge_id(self.tail, self.head)


@dataclass(frozen=True)
class FlightGraph:
    positions: dict
    coordinates: dict
    edges: tuple[FlightEdge, ...]
    crs: str
    source: str = "start"
    target: str = "end"


def build_flight_graph(grid, coordinates, check, *, deadline=None):
    speed, power = nominal_flight_parameters(
        grid.get("effective_scenario") or grid.get("assumptions") or {}
    )
    cells = {cell["id"]: cell for cell in grid["cells"]}
    valid = {node for node, cell in cells.items() if cell["state"] == "permitted"}
    by_position = {(cell["row"], cell["col"]): node for node, cell in cells.items()}
    forward = Transformer.from_crs(4326, grid["analysis_crs"], always_xy=True)
    positions = {
        node: cells.get(node, {}).get("center_metric", forward.transform(*point))
        for node, point in coordinates.items()
        if node in valid or node in ("start", "end")
    }

    def make_edge(u, v):
        ax, ay = positions[u]
        bx, by = positions[v]
        length = 0.0 if coordinates[u] == coordinates[v] else hypot(ax - bx, ay - by)
        duration, energy = nominal_traversal(length, speed, power)
        return FlightEdge(u, v, length, duration, energy)

    edges = []
    for candidate in grid["edges"]:
        if deadline is not None and perf_counter() >= deadline:
            raise GraphPreparationTimeout("Graph cost preparation exceeded the search deadline.")
        u, v = candidate["from"], candidate["to"]
        if candidate["state"] != "permitted" or u not in valid or v not in valid:
            continue
        a, b = cells[u], cells[v]
        if a["row"] != b["row"] and a["col"] != b["col"]:
            orthogonal = ((a["row"], b["col"]), (b["row"], a["col"]))
            if any(by_position.get(point) not in valid for point in orthogonal):
                continue
        if check([coordinates[u], coordinates[v]]) == "permitted":
            edges.append(make_edge(u, v))
    for connector in grid["connectors"]:
        if deadline is not None and perf_counter() >= deadline:
            raise GraphPreparationTimeout(
                "Connector cost preparation exceeded the search deadline."
            )
        u, v = connector["endpoint"], connector["cell"]
        if (
            connector["state"] == "permitted"
            and v in valid
            and check([coordinates[u], coordinates[v]]) == "permitted"
        ):
            edges.append(make_edge(u, v))
    return FlightGraph(positions, coordinates, tuple(edges), grid["analysis_crs"])


def corridor_cells_and_edges(boundary, cell_m, check, reverse, deadline):
    minx, miny, maxx, maxy = boundary.bounds
    nx, ny = ceil((maxx - minx) / cell_m), ceil((maxy - miny) / cell_m)
    if nx * ny > MAX_GRID_CELLS:
        return None, None, nx * ny
    cells, positions = [], {}
    for row in range(ny):
        for col in range(nx):
            if perf_counter() >= deadline:
                return None, None, "preparation exceeded 30 seconds"
            polygon = box(
                minx + col * cell_m,
                miny + row * cell_m,
                min(maxx, minx + (col + 1) * cell_m),
                min(maxy, miny + (row + 1) * cell_m),
            ).intersection(boundary)
            if polygon.is_empty or polygon.area <= 0:
                continue
            point = polygon.representative_point()
            center = list(reverse(point.x, point.y))
            ident = f"{row}:{col}"
            positions[row, col] = ident
            cells.append(
                {
                    "id": ident,
                    "row": row,
                    "col": col,
                    "center": center,
                    "center_metric": [point.x, point.y],
                    "geometry": mapping(transform(reverse, polygon)),
                    "state": check([center]) if check is not None else "unassessed",
                    "reasons": [],
                }
            )
    edges = []
    by_id = {c["id"]: c for c in cells}
    for cell in cells:
        if perf_counter() >= deadline:
            return None, None, "preparation exceeded 30 seconds"
        for dr, dc in ((0, 1), (1, -1), (1, 0), (1, 1)):
            other_id = positions.get((cell["row"] + dr, cell["col"] + dc))
            if other_id is None:
                continue
            other = by_id[other_id]
            state = (
                "unassessed"
                if check is None
                else check([cell["center"], other["center"]])
                if cell["state"] == other["state"] == "permitted"
                else "unresolved"
                if "unresolved" in (cell["state"], other["state"])
                else "blocked"
            )
            edges.append({"from": cell["id"], "to": other_id, "state": state, "reasons": []})
    return cells, edges, nx * ny
