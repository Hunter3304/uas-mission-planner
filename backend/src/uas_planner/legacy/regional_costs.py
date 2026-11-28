"""Cost models for the existing regional routing objectives."""

from copy import copy, deepcopy
from time import perf_counter

from pyproj import Transformer
from shapely.geometry import mapping, shape
from shapely.ops import transform

from uas_planner.core.geodata import signature
from uas_planner.legacy.paper_risk import prepare_paper_model
from uas_planner.legacy.population_routing import PopulationEvaluator, PopulationRiskModel
from uas_planner.legacy.risk import RiskModel


def regional_cost(
    planner,
    boundary,
    result,
    *,
    objective,
    planning_mode,
    background_cost,
    population_active,
    population_weight,
):
    if objective == "risk":
        key = (planning_mode, background_cost)
        if planner._paper is None or planner._paper_key != key:
            phase_started = perf_counter()
            try:
                surface = planner.population_surface(150)
            finally:
                result["population_preparation_ms"] += (perf_counter() - phase_started) * 1000
            if not shape(surface.metadata["study_boundary_metric"]).equals_exact(
                planner.constraints.boundary, 1e-7
            ):
                raise ValueError("Population and constraint study boundaries differ.")
            phase_started = perf_counter()
            try:
                planner._paper = prepare_paper_model(
                    planner.constraints,
                    surface,
                    mode=planning_mode,
                    background=background_cost,
                    deadline=planner._request_deadline,
                )
            finally:
                result["fusion_preparation_ms"] += (perf_counter() - phase_started) * 1000
            planner._population = planner._paper.population
            planner._paper_key = key
        planner._population = planner._paper.population
        result["population_model"] = deepcopy(planner._population.metadata)
        result["provenance"].update(
            ghsl_routing_cost=True,
            population_model_identity=planner._population.metadata["identity"],
        )
        model = copy(planner._paper)
        model.boundary = boundary
        model.deadline = planner._request_deadline
        model.provenance = deepcopy(planner._paper.provenance)
        model.provenance["source"] = deepcopy(planner.constraints.provenance)
        model.provenance["search_boundary_sha256"] = signature(mapping(boundary))
        model.provenance.pop("model_signature", None)
        model.provenance["model_signature"] = signature(model.provenance)
        return model
    if not population_active:
        return None
    if planner._population is None or planner._population.metadata.get("cell_size_m") != 250:
        surface = planner.population_surface()
        candidate = PopulationEvaluator(surface)
        if not shape(candidate.metadata["study_boundary_metric"]).equals_exact(
            planner.constraints.boundary, 1e-7
        ):
            raise ValueError("Population and constraint study boundaries differ.")
        planner._population = candidate
    result["population_model"] = deepcopy(planner._population.metadata)
    result["provenance"].update(
        ghsl_routing_cost=True,
        population_model_identity=planner._population.metadata["identity"],
    )
    base = RiskModel(
        {"type": "FeatureCollection", "features": []},
        mapping(boundary),
        input_crs="EPSG:25832",
        background_cost=0,
        risk_weight=0,
        distance_weight=1,
        safety_distance_m=planner.constraints.scenario.get("clearance_m", 0),
        source=planner.constraints.provenance,
    )
    return PopulationRiskModel(
        base,
        planner._population,
        objective=objective,
        population_weight=population_weight,
        deadline=planner._request_deadline,
    )


def native_distance_cost(boundary, clearance_m):
    return RiskModel(
        {"type": "FeatureCollection", "features": []},
        boundary,
        background_cost=0,
        risk_weight=0,
        distance_weight=1,
        safety_distance_m=clearance_m,
    )


def building_risk_cost(
    constraints,
    *,
    background_cost=None,
    mode="strict",
    risk_weight=0.9,
    distance_weight=0.1,
    search_boundary=None,
    _allow_zero_weights=False,
):
    """Reuse approved soft semantics; unsafe source support remains explicit."""
    if mode not in ("strict", "research", "conservative"):
        raise ValueError("Unknown planning mode.")
    derived = (
        mode in {"research", "conservative"}
        and constraints.scenario.get("research_geometry") == "derived"
    )
    if not derived and any(
        d["building"] and (mode == "strict" or d["status"] != "non_polygon_building")
        for d in constraints.diagnostics
    ):
        raise ValueError("Building risk support unresolved; invalid buildings cannot be omitted.")
    reverse = Transformer.from_crs(25832, 4326, always_xy=True).transform
    boundary = transform(
        reverse, constraints.boundary if search_boundary is None else search_boundary
    )
    selected = [
        constraints.research_risk_records[int(i)]
        for i in constraints.risk_tree.query(boundary, predicate="intersects")
    ]
    if not derived:
        original_ids = {(r[2], r[3]) for r in constraints.risk_records}
        selected = [r for r in selected if (r[2], r[3]) in original_ids]
    return RiskModel(
        {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": mapping(g),
                    "properties": {**tags, "element_type": element, "osm_id": ident},
                }
                for g, tags, element, ident in selected
            ],
        },
        mapping(boundary),
        background_cost=background_cost,
        source=constraints.provenance,
        risk_weight=risk_weight,
        distance_weight=distance_weight,
        _allow_zero_weights=_allow_zero_weights,
        safety_distance_m=constraints.scenario.get("clearance_m", 0),
    )
