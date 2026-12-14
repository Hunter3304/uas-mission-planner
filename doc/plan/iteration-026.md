# Iteration 026 — D.2 model selection and O planning interfaces

Initial plan, 10 December 2026.

## Scope

Make Yao Yao's classical Huff model (M4) the default for standalone D.2
replay and retain explicit selection of the original project D0 and Yao Yao's
legacy decay. All three options consume the same verified spatial
A1 bundle from D.1, with its origins, candidate destinations, walking paths,
and demand. D.2 allocates demand across those candidates. Outputs feed the
existing E exposure and O routing stages.

## Model selection and calculation

Package both D.3 JSON files with the backend. Make the standalone
`study-pedestrian-weight` CLI default to the bundled `distance_impedance.json`.
Support `--decay-config <JSON path>` for explicit config selection and
`--model D0|M4|legacy` for the bundled options. Treat those two options as
mutually exclusive. Pass the resolved selection into `weight_candidates()`
and preserve its existing D0 default for direct Python callers.

```powershell
study-pedestrian-weight --a1-bundle <spatial-A1> --model D0 --output-root <D0-output>
study-pedestrian-weight --a1-bundle <spatial-A1> --output-root <M4-output>
study-pedestrian-weight --a1-bundle <spatial-A1> --model legacy --output-root <legacy-output>
```

For origin $i$ and candidate destination $j$, let $d_{ij}$ be walking
network path length in metres and $A_j$ the applied destination attractiveness.
Use the existing D0 parameters and the selected M4 parameters recorded in
[D.3](https://cloud.sonia.de/s/KqZnpzz2cwcnNbd?dir=/D/D.3).

| Model | Distance function | Candidate weight |
| --- | --- | --- |
| D0 | Shifted inverse power, 500 m scale, exponent 2 | $w_{ij}=A_j/(1+d_{ij}/500)^2$ |
| M4 | Inverse power, exponent 1.297 | $w_{ij}=A_j/d_{ij}^{1.297}$ |
| Yao legacy | Shifted inverse power, exponent 2, raw offset 0.5 | $w_{ij}=A_j/(d_{ij}+d_0)^2$ |

For the bundled legacy profile, interpret `d0=0.5` as kilometres to match
the project's historical 500 m offset. The upstream JSON omits its unit.
The CLI accepts `--decay-offset-unit m|km` for explicit selection and
requires it with a user-supplied shifted JSON. Record the original and
effective values.

All three use attractiveness exponent 1. With $C_i$ the candidate set and $Q_i$
the origin's daily walking departures, reuse the existing normalization
and allocation:

$$
P_{ij}=\frac{w_{ij}}{\sum_{k\in C_i}w_{ik}},
\qquad T_{ij}=Q_iP_{ij}.
$$

1. Select the weight function at the D.2 entry point. Reuse the current
   origin grouping, score loading, coverage ledger, and output writing.
   For M4, require strictly positive path lengths and identify the affected
   path in any validation error.
2. Record the selected model, decay function, source JSON identity when
   applicable, effective parameters and units, attractiveness source,
   spatial A1 version, and demand lineage in the output provenance. Keep
   the A1-compatible table layout and verify historical D0 bundle reads.
3. Check D-to-E loading and distance-decay sensitivity reporting. Make
   diagnostics model-aware so the M4 assignment carries its own settings
   through E and O.

## Validation and deliverables

1. Replay D0 on the same legacy-score and facility-score inputs as before.
   Compare explicit D0 with the existing D0 reference probabilities, daily
   trips, and coverage ledger. Verify that the CLI default and explicit
   selection of the M4 JSON produce the same results.
2. Reproduce the D.3 M4 benchmark on the exact Hannover `K20_S50` candidate
   archive identified by its manifest. Confirm archive identity and candidate
   keys. Use the original OSM purpose-count attractiveness and match
   `destination_probability` by origin and destination with a documented
   floating-point tolerance. Align H0 demand and origin coverage before
   comparing `daily_trips`. Check that probabilities sum to one per assigned
   origin and that assigned plus unassigned trips reconcile to input demand.
3. Validate the legacy profile on the same candidates against the shifted
   inverse-power formula. If the confirmed offset is 500 m, compare the
   probabilities and trip allocations with explicit D0.
4. Run a paired D0/M4 comparison with the same H0 demand, candidate paths,
   and OSM scores. Run the same E configuration on both and replay O with
   the same endpoints and solver settings. Record the actual model lineage
   and any differences in trip allocation, exposure, and route metrics.
5. Deliver the verified D.2 bundles and an outcome note with run
   commands, input identities, and comparison results. A facility-based M4
   run can follow as a separate scenario using the transferred exponent.
   The D.3 calibration used the original OSM attractiveness scores.

The [Iteration 025 inputs](iteration-025.md#rate-evidence) document the
optional facility-based attractiveness rules. The first M4 benchmark replay
uses the original OSM scores carried by the reference A1 bundle.

## O stage — Flight Graph, Exposure and Solve

Design added 11 December 2026. First extract the existing O0 discrete
graph path used by A* and Dijkstra. Keep the existing ABIT* branch and
the current CLI and export contracts. Use `RegionalPlanner.plan()` to
coordinate the three stages, corridor retries and final route validation.

| Module | Inputs | Outputs |
| --- | --- | --- |
| `flight_graph.py` | Search corridor, scenario constraints, start and target, grid spacing, segment validator | Nodes and directed flight edges with stable IDs, endpoints, ordered geometry, metric length and CRS. Include exact endpoint connectors. |
| `flight_exposure.py` | Saved E bundle, flight timing and speed, flight edge and edge entry time | Exposure value and unit, coverage status and unavailable distance. Static O0 can precompute scores for the departure window. Arrival-aware scoring can split an edge at time-window boundaries. |
| `flight_solve.py` | Flight graph, scorer or precomputed scores, objective and solver settings, applicable weights or distance budget | A route collection with edge IDs, distance, exposure and unit, objective cost when applicable, plus search status, completeness and statistics. |

Extract flight feasibility and geometric edge selection from
`RegionalPlanner.grid()`, endpoint attachment and `plan_route()`. Move any
E-dependent connector eligibility and edge exclusion into the O0 scoring
and selection workflow. Preserve connector selection order and tie-breaking
so the extracted O0 yields the same assessed graph. Keep feasible edges
with missing E coverage in the flight graph and report their exclusion
from the O0 search separately.

Use the existing `PedestrianRouteCost` and `search_graph()` for the first
implementation. O0 combines distance with normalized exposure using its
current weights and returns its successful route as a one-item collection.
Adapt that result to the existing single-route CLI and export schema.
The common mission request should express scoring mode and objective
separately. Record the distance budget, if used, and distinguish a complete
search for one weighted objective from a complete Pareto search.

### Constraint enforcement and time dependence

Classify each rule on two axes: hard or soft enforcement, and
time-independent or time-dependent evaluation.

| | Time-independent | Time-dependent |
| --- | --- | --- |
| Hard | Fixed clearance and permanent restrictions screen edges. Maximum distance and fixed mission-duration limits apply to the accumulated route. | Temporary restrictions and timed permissions must cover the actual traversal interval. Energy availability is a hard budget, with consumption evaluated at traversal time when conditions vary. |
| Soft | Fixed distance, nominal duration, and fixed energy or avoidance costs can be edge attributes and route objectives. | Evaluate pedestrian exposure, noise penalties or weather-dependent flight costs at the actual traversal time where the model supports it. |

Keep the frozen A2 flight graph as the research baseline for comparing
distance and exposure. Record the scenario and feasibility assumptions used
to freeze it. Flight Graph supplies geometry, distance, and available time
and energy attributes for edges. Store timed rules with their validity
intervals. Where an edge is conditionally available, evaluate its full
traversal interval during search. Solve tracks cumulative distance, elapsed
time and energy as required by the mission, applies hard budgets and uses soft
costs for ranking or Pareto dominance. Exposure supplies the exposure cost
for the relevant traversal times. Preserve distinct arrival states when
their feasible continuations or future costs can differ.

For the first integration, keep the frozen A2 comparison focused on
distance and pedestrian exposure. Validate any newly introduced temporal
hard rule with an edge whose entry is allowed but whose traversal overlaps
a restricted interval. Use separate cases for resource-budget rejection
and for a soft penalty that changes route ranking.

### Follow-on integration with Yao Yao's O code

| Source file | Integration boundary | Adapter work |
| --- | --- | --- |
| `route_exposure.py` | Exposure | Map flight geometry and E density windows into the ordered grid overlay. Match CRS, clock, coverage policy and units. Keep the raw density integral separate from O0 normalized exposure. |
| `route_optimization.py` | Static Solve | Supply a graph with fixed integer edge lengths and exposure costs. Define quantization and assess its effect on ranking. Convert weighted-sum or Pareto paths to the common result. |
| `arrival_aware.py` | Time-dependent Exposure and Solve | Supply ordered edge–cell pieces, the mission clock and speed, and a distance budget. Validate rational arithmetic and search limits on bounded graphs. Preserve provisional results when search stops early. |

The project supplies flight graph generation, flight constraints and route
validation. Adapt the [shared O source](https://cloud.sonia.de/s/KqZnpzz2cwcnNbd?dir=/O)
after the O0 extraction. Agree on whether each distance-constrained request
returns the minimum-exposure route or all nondominated routes within the
budget. Both use the same route collection contract.

### O0 acceptance

Capture a baseline using the same saved Hannover E bundle, scenario, terrain,
endpoints and settings for both A* and Dijkstra. Compare feasible edges,
endpoint connectors, exposure exclusions, selected route, distance,
exposure, objective cost and independent validation before and after the
extraction. Check the existing CLI and exported route formats and smoke-test
the ABIT* entry point. Record the results before enabling any new search or
scoring implementation.

## Yao Yao's O algorithms — integration and reproduction plan

### Local mission planning options

Use the existing `study-pedestrian-optimize` command and add selectable
approaches. The names below are proposed CLI values. Record the selected
approach, solver, E bundle version, objective, units and effective constraints
in the result. Preserve the existing O0 CLI and single-route export format.
Use a route collection for the new approaches.

| Proposed option | Scoring and objective | Result |
| --- | --- | --- |
| `--approach O0` (default) | Current static exposure and weighted sum | One route through the existing interface |
| `--approach static-pareto` | Fixed edge exposure, minimizing distance and exposure | Static Pareto route set |
| `--approach arrival-aware --distance-budget-m <metres>` | Score each edge at entry time and search within the distance budget | Pareto route set within the budget |

### Implementation order

1. **Exposure adapter.** Integrate `route_exposure.py` and rescore a saved O0
   route using the same M4–E2 grid. Compare static departure-window scoring
   with traversal-time scoring. Align metric CRS, cell intersection policy,
   window boundaries and missing coverage. Report the raw density integral
   and O0 normalized exposure as distinct metrics with units.
2. **Static Solve adapter.** Reuse the project's feasible flight graph. Map
   static scores and lengths onto the integer graph required by
   `route_optimization.py`. Document quantization and compare
   `weighted_astar()` against the existing solver on identical quantized
   costs. Integrate `label_setting()` for Pareto search and verify objective
   vectors with `epsilon_resource_search()` or exhaustive small-graph checks.
   Recheck returned routes with full-precision costs and flight constraints.
3. **Arrival-aware Exposure and Solve.** Pass ordered edge–cell pieces, the
   mission clock, speed and distance budget to `arrival_aware.py`. Compute
   entry time from departure plus distance already flown divided by speed.
   Check time-window boundaries, midnight rollover and different arrival
   times at a common node. Begin with bounded graphs, then replay on a
   limited Hannover corridor. Mark the returned front provisional when
   search reaches its resource limit.

### Acceptance and experiment reproduction

- **Integration parity.** Compare the upstream functions and the adapters on
  identical inputs. Cover static scoring, traversal across a window
  boundary, missing exposure coverage and a small static Pareto graph.
  Compare objective vectors before checking geometries because distinct paths
  can have the same objectives. Check O0 against its saved baseline.
- **Hannover replay.** Use the locally generated `M4–E2` exposure bundle from
  `B2_selected_v1.1` for the first comparison. Pin the graph, study, terrain,
  endpoints, departure time, speed, weights and budgets as applicable.
  Verify feasibility, distance constraints and independently scored route
  exposure. Record the input identities and whether each search completed.
- **Yao Yao's original O benchmark.** Obtain the original flight graph,
  E exposure grid or exact inputs to regenerate it, mission parameters,
  quantization rules and reference routes or objective vectors. Confirm the
  identities of those inputs before comparing published results. The local
  Hannover replay verifies integration against the project's own inputs.

The first delivery covers both scores for one saved route and a verified
static Pareto result on a small graph. Arrival-aware search follows after
those checks pass.

### Monotone arrival-aware extension

Integrate `monotone_arrival_aware.py` with its reference dependency
`arrival_aware.py` behind the planned `arrival-aware` approach. The two
downloaded copies of `arrival_aware.py` have identical SHA-256 hashes.
Use `o3_4c_monotone_solver.py` as a verification reference for synthetic
cases and frozen A2 replays.

1. Reuse the project's frozen A2 graph and map each directed edge to its
   ordered cell IDs and lengths. Supply departure time, constant speed,
   distance budget and exact densities from the selected E bundle. Define
   and record the conversion to rational values.
2. Verify the mission contract and the density coverage and monotonicity on
   the full budget horizon. Use monotone pruning on eligible missions and
   the reference search when densities decrease on otherwise supported
   inputs. Report the selected mode and gate reasons. Mark label-capped
   fronts provisional. Keep permissions, time-varying speed and battery
   constraints outside this first frozen-graph comparison.
3. Compare complete Pareto objective vectors on identical reference and
   monotone runs. Independently rescore returned routes and record the
   search statistics. Replay decreasing-density, missing-coverage,
   cross-midnight and label-cap cases.
4. Investigate the reported change from 4.59 to 5.01. Confirm the units,
   E version, departure times, and route identities. Rescore fixed geometry
   on both sides of the relevant boundary under static and traversal-time
   policies. Separately compare the selected paths, objective vectors and
   completion status when reoptimizing.

## Flight Graph — nominal traversal attributes

Extend `FlightEdge` with three attributes. Populate them in
`build_flight_graph()` for both grid links and endpoint connectors.

| Attribute | Definition |
| --- | --- |
| `edge_id` | Reuse the identifier already written to `flight_edges.parquet`, generated from the sorted endpoint IDs. Both traversal directions share that identifier. |
| `nominal_duration_s` | Divide the existing `length_m` by the mission's fixed `speed_m_s`. |
| `nominal_energy_wh` | Multiply `nominal_duration_s` by the optional `cruise_power_w` and divide by 3,600. Leave energy null when cruise power is unavailable. |

Use the existing mission speed and accept optional cruise power. Validate
supplied inputs as finite and positive. Record the effective speed and
power in the graph manifest. Share the existing identifier logic between
the graph builder and exporter. Write duration and energy to
`flight_edges.parquet`. Keep historical graphs readable and treat missing
columns as unknown.

### Acceptance

- Check a 300 m edge at 30 m/s and 600 W. It yields 10 s and approximately
  1.667 Wh. With cruise power omitted, it still yields 10 s and energy is null.
- Compare identifiers against an existing graph built from the same
  inputs, then verify all three attributes after export and readback.
- Load an existing graph whose edge table predates the new columns.

This increment delivers the graph attributes and their persisted values.
Mission-level battery budgets and their use in route search are follow-on work.
