"""Length and pedestrian exposure on one precomputed study window."""

from math import fsum, isfinite

import pyarrow.compute as pc
from pyproj import CRS, Transformer
from shapely import STRtree, from_wkb, intersection, union_all
from shapely import length as lengths
from shapely.geometry import LineString, Point, shape
from shapely.ops import transform

from uas_planner.acquisition.pedestrian import read_pedestrian_product
from uas_planner.core.geodata import checksum, safe_file, signature
from uas_planner.core.line_parts import partition_line
from uas_planner.pedestrian.artifacts.exposure import CELL_FILE, EXPOSURE_FILE
from uas_planner.pedestrian.exposure.mit import window_metadata

OBJECTIVE = "pedestrian_exposure"
REFERENCE_DENSITY = 100.0  # people/km², fixed comparison scale across model windows
DEFAULT_DISTANCE_WEIGHT = 0.1
DEFAULT_EXPOSURE_WEIGHT = 0.9
EXPOSURE_FIELD = "pedestrian_exposure_m"
DEFAULT_GRID_M = 500
DEFAULT_SEARCH_SECONDS = 30
CONTACT_M = 1e-6


def _saved_exposure_cells(exposure, window):
    rows = exposure.parquet(EXPOSURE_FILE).read(
        columns=["window_id", "cell_id", "density_people_km2", "coverage_status", "coverage_reason"]
    )
    selected = rows.filter(pc.equal(rows["window_id"], window)).to_pylist()
    grid = exposure.parquet(CELL_FILE).read().to_pylist()
    if not grid or len(grid) != len(selected):
        raise ValueError(f"Pedestrian exposure window {window} does not cover the saved grid.")
    for cell, row in zip(grid, selected, strict=True):
        density = row["density_people_km2"]
        if (
            cell["cell_id"] != row["cell_id"]
            or (row["coverage_reason"] is None) != (density is not None)
            or row["coverage_status"] != ("known" if density is not None else "unresolved")
        ):
            raise ValueError("The pedestrian exposure and grid coverage do not agree.")
        yield (
            from_wkb(cell["geometry"]),
            cell["cell_id"],
            cell["area_m2"],
            density,
            row["coverage_reason"],
        )


class PedestrianRouteCost:
    """Cost adapter for graph and continuous search, with explicit missing support."""

    crs = CRS.from_epsg(25832)
    component_fields = (EXPOSURE_FIELD,)

    def __init__(
        self,
        directory,
        window,
        clearance,
        *,
        distance_weight=DEFAULT_DISTANCE_WEIGHT,
        exposure_weight=DEFAULT_EXPOSURE_WEIGHT,
        exposure_bundle=None,
    ):
        self.safety_distance_m = clearance
        self.distance_weight = distance_weight
        self.exposure_weight = exposure_weight
        self.forward = Transformer.from_crs(4326, self.crs, always_xy=True).transform
        self.polygons = []
        self.densities = []
        self.ids = []
        if exposure_bundle is None:
            product, identity = read_pedestrian_product(directory)
            for cell, people in zip(
                product["cells"], product["windows"][window]["mean_people"], strict=True
            ):
                area = cell["area_m2"]
                if (
                    not isfinite(area)
                    or area <= 0
                    or people is not None
                    and (not isfinite(people) or people < 0)
                ):
                    raise ValueError("Invalid pedestrian grid dimensions or count.")
                self.polygons.append(transform(self.forward, shape(cell["geometry"])))
                self.densities.append(None if people is None else people * 1_000_000 / area)
                self.ids.append(cell["id"])
            product_key = signature(product)
            model_version = product["version"]
            study_sha256 = product["study_sha256"]
        else:
            saved = exposure_bundle.manifest
            artifact = saved["provenance"]
            study_sha256 = artifact["study_sha256"]
            if study_sha256 != checksum(safe_file(directory, "study.json")):
                raise ValueError("Pedestrian exposure artifact belongs to a different study.")
            for polygon, cell_id, area, density, _ in _saved_exposure_cells(
                exposure_bundle, window
            ):
                if (
                    polygon.is_empty
                    or not isfinite(area)
                    or area <= 0
                    or density is not None
                    and (not isfinite(density) or density < 0)
                ):
                    raise ValueError("Invalid saved pedestrian grid dimensions or density.")
                self.polygons.append(polygon)
                self.densities.append(density)
                self.ids.append(cell_id)
            identity = product_key = saved["version"]
            model_version = artifact["model_history"][-1]["model"]
        self.tree = STRtree(self.polygons)
        self.provenance = {
            "rules_version": "pedestrian-distance-v2",
            "window": window_metadata(window),
            "layer_identity": f"{identity}:{window}",
            "product_key": product_key,
            "model_version": model_version,
            "study_sha256": study_sha256,
            "reference_density_people_per_km2": REFERENCE_DENSITY,
            **({"artifact_version": product_key} if exposure_bundle is not None else {}),
        }

    def evaluate(self, coordinates, *, input_crs="EPSG:4326"):
        if input_crs == "EPSG:25832":
            points = coordinates
        else:
            project = (
                self.forward
                if input_crs == "EPSG:4326"
                else Transformer.from_crs(input_crs, self.crs, always_xy=True).transform
            )
            points = [project(*point) for point in coordinates]
        geometry = Point(points[0]) if len(set(points)) == 1 else LineString(points)
        length = geometry.length
        candidates = self.tree.query(
            geometry.buffer(CONTACT_M) if not length else geometry, predicate="intersects"
        )
        unknown = []
        exposure = 0.0
        if not length:
            unknown = [self.ids[i] for i in candidates if self.densities[i] is None]
            assessed = len(candidates) > 0 and not unknown
        else:
            geometries = intersection(geometry, self.tree.geometries[candidates])
            pieces = lengths(geometries)
            known = []
            known_geometries = []
            for i, metres, piece in zip(candidates, pieces, geometries, strict=True):
                if metres <= 0:
                    continue
                density = self.densities[i]
                if density is None:
                    if metres > CONTACT_M:
                        unknown.append(self.ids[i])
                else:
                    known.append((i, metres, density))
                    known_geometries.append(piece)
            covered = fsum(metres for _, metres, _ in known)
            union_length = union_all(known_geometries).length if len(known) > 1 else covered
            if covered > union_length + CONTACT_M:
                # A line on a shared boundary counts once, at the larger density.
                remaining = geometry
                for i, _, density in sorted(known, key=lambda part: (-part[2], part[0])):
                    exposure += remaining.intersection(self.polygons[i]).length * density
                    remaining = remaining.difference(self.polygons[i])
                covered = length - remaining.length
            else:
                exposure = fsum(metres * density for _, metres, density in known)
            assessed = not unknown and abs(length - covered) <= CONTACT_M
        exposure /= REFERENCE_DENSITY
        return {
            "assessment": "assessed" if assessed else "unresolved",
            "length_m": length,
            EXPOSURE_FIELD: exposure if assessed else None,
            "objective_cost": self.distance_weight * length + self.exposure_weight * exposure
            if assessed
            else None,
            "risk_length_cost": 0.0,
            "has_default": False,
            "background_assumed": False,
            "source_ids": sorted(self.ids[i] for i in candidates),
            "unavailable_cell_ids": sorted(unknown),
        }

    def coverage_pieces(self, start, end):
        line = LineString((self.forward(*start), self.forward(*end)))
        candidates = self.tree.query(line, predicate="intersects")
        # A positive-length unknown intersection makes the edge unresolved. Keep its
        # geometry visible even if a known cell touches the same shared boundary.
        ordered = sorted(
            candidates,
            key=lambda i: (
                self.densities[i] is not None,
                -(self.densities[i] or 0),
                i,
            ),
        )
        for entry, exit_, index in partition_line(line, [(i, self.polygons[i]) for i in ordered]):
            if index is None:
                yield entry, exit_, None, "outside", None
                continue
            density = self.densities[index]
            yield (
                entry,
                exit_,
                self.ids[index],
                "unresolved" if density is None else "known",
                density,
            )

    def independently_score(self, coordinates):
        """Recompute the whole path by density-band intersection, independent of edge scores."""
        points = [self.forward(*point) for point in coordinates]
        route_length = exposure = 0.0
        for a, b in zip(points, points[1:]):
            if a == b:
                continue
            line = LineString([a, b])
            remaining = line
            groups = {}
            for i in self.tree.query(line, predicate="intersects"):
                density = self.densities[i]
                if density is None:
                    if line.intersection(self.polygons[i]).length > CONTACT_M:
                        return None
                else:
                    groups.setdefault(density, []).append(self.polygons[i])
            for density in sorted(groups, reverse=True):
                region = union_all(groups[density])
                exposure += remaining.intersection(region).length * density / REFERENCE_DENSITY
                remaining = remaining.difference(region)
            if remaining.length > CONTACT_M:
                return None
            route_length += line.length
        return {
            "length_m": route_length,
            EXPOSURE_FIELD: exposure,
            "objective_cost": self.distance_weight * route_length + self.exposure_weight * exposure,
        }
