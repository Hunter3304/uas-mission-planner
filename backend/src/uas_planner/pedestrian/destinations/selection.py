"""Destination selection for the independent walking path generator."""

from bisect import bisect_right
from functools import partial
from heapq import heappop, heappush
from math import inf, isfinite
from random import Random

from uas_planner.pedestrian.destinations.paths import (
    CANDIDATE_SELECTION_STRATEGY,
    different_walking_anchor,
    nearby_destinations,
    validate_destination_limit,
    walking_neighbors,
)
from uas_planner.storage.walking_execution import remember_source

remember_source(__file__)

STRATEGIES = ("knn", "stratified")
BAND_BOUNDARY_PERCENT = (25, 50, 75)
QUOTA_PERCENT = (25, 25, 25, 25)
DEFAULT_SEED = 42


def candidate_parameters(strategy, max_destinations, walk_limit_m, seed):
    validate_destination_limit(max_destinations)
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown candidate strategy: {strategy}. Choose knn or stratified.")
    if not isfinite(walk_limit_m) or walk_limit_m <= 0:
        raise ValueError("walk_limit_m must be finite and positive.")
    if type(seed) is not int:
        raise ValueError("Candidate sampling seed must be an integer.")
    parameters = {
        "strategy": strategy,
        "max_destinations": max_destinations,
        "walk_limit_m": walk_limit_m,
        "candidate_selection_strategy": CANDIDATE_SELECTION_STRATEGY,
    }
    if strategy == "stratified":
        parameters.update(
            candidate_selection_strategy="Uniform sampling without replacement in distance bands.",
            sampling_scheme="equal-quartiles",
            remainder_rule="Rotate tied remainders by the origin's sorted network node index.",
            band_boundaries_percent=[0, *BAND_BOUNDARY_PERCENT, 100],
            band_boundaries_m=[
                0,
                *(walk_limit_m * (percent / 100) for percent in BAND_BOUNDARY_PERCENT),
                walk_limit_m,
            ],
            quota_percent=list(QUOTA_PERCENT),
            nominal_quotas=band_quotas(max_destinations, [max_destinations] * len(QUOTA_PERCENT)),
            seed=seed,
        )
    return parameters


def band_quotas(count, capacities, *, rotation=0):
    """Apportion by largest remainders and refill bands with spare capacity."""
    quotas = [0] * len(QUOTA_PERCENT)
    remaining = min(count, sum(capacities))
    while remaining:
        active = [index for index, size in enumerate(capacities) if quotas[index] < size]
        total_share = sum(QUOTA_PERCENT[index] for index in active)
        divisions = {
            index: divmod(remaining * QUOTA_PERCENT[index], total_share) for index in active
        }
        remainder_count = remaining - sum(whole for whole, _ in divisions.values())
        remainder_order = sorted(
            active,
            key=lambda index: (-divisions[index][1], (index - rotation) % len(QUOTA_PERCENT)),
        )
        extra = set(remainder_order[:remainder_count])
        for index in active:
            slots = divisions[index][0] + (index in extra)
            used = min(slots, capacities[index] - quotas[index])
            quotas[index] += used
            remaining -= used
    return quotas


def destination_selector(graph, parameters):
    if parameters["strategy"] == "knn":
        return partial(nearby_destinations, walk_limit_m=parameters["walk_limit_m"])
    return StratifiedDestinations(graph, parameters)


class StratifiedDestinations:
    """Find all reachable alternatives using a compact indexed walking graph."""

    def __init__(self, graph, parameters):
        self.nodes = sorted(graph)
        self.indexes = {node: index for index, node in enumerate(self.nodes)}
        self.graph = graph
        self.adjacency = [
            [
                (self.indexes[other], length, pred)
                for other, length, pred in walking_neighbors(graph, node)
            ]
            for node in self.nodes
        ]
        self.walk_limit_m = parameters["walk_limit_m"]
        self.boundaries = parameters["band_boundaries_m"][1:-1]
        self.seed = parameters["seed"]
        self.destination_nodes = None
        self.capacities = []

    def __call__(self, _graph, origin, destination_nodes, *, max_destinations):
        if self.destination_nodes is not destination_nodes:
            self.destination_nodes = destination_nodes
            self.capacities = [destination_nodes.get(node, 0) for node in self.nodes]
        start = self.indexes[origin]
        distances = [inf] * len(self.nodes)
        parents = [None] * len(self.nodes)
        distances[start] = 0.0
        queue = [(0.0, start)]
        bands = [[] for _ in QUOTA_PERCENT]
        while queue:
            distance, node = heappop(queue)
            if distance != distances[node]:
                continue
            capacity = self.capacities[node]
            if (
                capacity
                and (distance > 0 or not self.graph.is_multigraph())
                and different_walking_anchor(self.graph, origin, self.nodes[node])
            ):
                bands[bisect_right(self.boundaries, distance)].append((distance, node, capacity))
            for other, length, predecessor in self.adjacency[node]:
                reached = distance + length
                if reached <= self.walk_limit_m and reached < distances[other]:
                    distances[other] = reached
                    parents[other] = (node, predecessor)
                    heappush(queue, (reached, other))
        return self.sample(origin, start, bands, parents, max_destinations)

    def sample(self, origin, start, bands, parents, max_destinations):
        quotas = band_quotas(max_destinations, [len(band) for band in bands], rotation=start)
        random = Random(f"{self.seed}:{origin!r}")
        sampled = sorted(
            candidate
            for band, quota in zip(bands, quotas, strict=True)
            for candidate in random.sample(band, quota)
        )
        candidates = [(distance, self.nodes[node], score) for distance, node, score in sampled]
        previous = {}
        for _, node, _ in sampled:
            current = self.nodes[node]
            while node != start and current not in previous:
                node, predecessor = parents[node]
                previous[current] = predecessor
                current = self.nodes[node]
        return candidates, previous
