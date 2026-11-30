# Iteration 020 — Planning data capture and ABIT* seed control

Approved for implementation on 30 November 2026. The planning baseline is `main` at `c43b893`, the Iteration
019 release. This iteration covers the supervisor's A1, A2, and A3 requirements
from `D:\Aostfalia\praxis\plan\20261130_UAV(1).docx` and adds user-controlled
random seeds for ABIT*. From a `run_id`, a reviewer should be able to retrieve
the effective planning inputs, result, seed where applicable, the version of
the pedestrian data used, and each actual graph searched by A* or Dijkstra.

## Part 1 — Backfill the existing benchmark export

Update `D:\Aostfalia\praxis\78\Experiment\runs.csv` for the 231 recorded
`iteration-018-baseline` runs. Join the CSV, the SQLite run records, and
`routes.geojson` by `run_id`. Preserve the original rows, columns, values, and
order. Use the existing GeoJSON feature ID for `route_id` and its ordered
WGS84 geometry for `route_geometry`. Verify both against the saved results.

Add the requested A3 fields that are missing from the export. Populate
`algorithm_id` and `model_id` from the saved algorithm and exposure model,
derive `scenario_id` from the full saved effective scenario, and include the
available constraint rules version and benchmark input checksums. Retain the
recorded `code_version`, `status`, and `time_budget_s`. Expose the computation
budget with its unit and use the recorded diagnostic for `failure_reason` on
unsuccessful runs. This batch contains 231 successful runs, so its failure
reasons are empty.

Leave the historical `graph_version`, `edge_ids`, and `random_seed` empty and
document why in the experiment metadata. The graph-search results provide
ordered node IDs, and the historical runs have no exported graph with persisted
edge IDs. The historical ABIT* runs used the previous runtime integration,
which did not record applied seeds. A* and Dijkstra have no seed to report.
Reconcile all rows against the SQLite and GeoJSON sources, refresh the CSV
checksum in `experiment.json`, and verify the benchmark export manifest.

## Part 2 — Record A3 for every planning attempt

Extend the existing SQLite Logbook and batch exporter. Keep one log record per
planning attempt that reaches the recorder through the browser, API, or
corresponding offline CLI command, including each individual solve in
comparison workflows. The same `run_id` follows an attempt from its start to
success, no route, a handled validation or planning failure, or interruption.
Append new records to an existing Logbook through an additive schema migration.

| Record group | Data to retain |
| --- | --- |
| Run and route | `run_id`, `route_id` for a returned route, its ordered `route_geometry`, and ordered `edge_ids` from the selected A* or Dijkstra graph where applicable |
| Inputs and versions | `algorithm_id`, `model_id`, `scenario_id`, full effective scenario, `graph_version` where applicable, `code_version`, and the available constraint and data versions or checksums |
| Computation | `random_seed` actually applied, seed request and application status, `computational_budget` and its unit, and the existing search and runtime measurements |
| Result | `status`, `failure_reason` where applicable, distance, exposure, weights, total objective value, and the existing request and result diagnostics |

Associate each run with the applicable A1 and A2 bundles by `run_id`. Record
the role, version, relative location, and manifest checksum of each bundle.
Record the effective A1 exposure time window where applicable. Record the
order of the A2 graphs if a request searches more than one. Mark a bundle as
unavailable or inapplicable when appropriate and retain the reason. A run that
uses continuous-space ABIT* has no A2 graph. An A* or Dijkstra result that
returns before graph search likewise has no graph to reference.

Update the batch exporter to obtain these fields from the Logbook. Existing
records should export with empty values for unavailable fields. Keep full
request and result JSON and the existing links between CSV rows and GeoJSON
features. Record a storage failure as part of the attempt and surface it to
the caller according to the existing Logbook error behavior.

### ABIT* random seed

- Add an optional `random_seed` field to the browser ABIT* controls and the
  corresponding route API and CLI inputs. Accept positive 32-bit integers
  from 1 through 4,294,967,295. For an empty input, generate a seed for that
  attempt and let the user retrieve it from the route result and Logbook.
  Show the field for ABIT* and mark seeding inapplicable for A* and Dijkstra.
  Reject invalid inputs with a clear validation message.
- Run each ABIT* request in a fresh worker process and initialize the native
  OMPL seed before creating any planner or sampler. Have the worker confirm
  the applied seed to the parent before search so it can be persisted even
  if the worker later exits without a result. Return the seed with the route
  result as well. Preserve the existing search time budget and cancellation
  behavior and handle worker errors and timeouts in the parent Logbook. If
  seed application cannot be confirmed, retain the requested or generated
  value and the reason and leave the applied seed empty. The pinned Windows
  OMPL build exposes `RNG.setSeed` and `RNG.getSeed`. OMPL's seed generator
  is scoped to the process. [OMPL random number implementation](https://ompl.kavrakilab.org/RandomNumbers_8cpp_source.html)
- Record the requested and applied seed, whether it was user-supplied or
  generated, and the native runtime version. Retain the applied value even
  if the solve later fails. A fixed seed controls the random sequence. A
  wall-clock budget may end the search at different iterations and yield
  different routes even with the same seed.

## Part 3 — Export the pedestrian model data for A1

Generate a versioned A1 bundle during the existing pedestrian model
preparation workflow. Capture walk assignments and ordered pieces before
aggregation. Reuse a prepared bundle across route runs that use the same
model data. The saved paths represent model assignments.

| File | Required fields |
| --- | --- |
| `walking_paths.parquet` | `path_id`, `origin_id`, `destination_id`, `destination_type` with all retained categories, `daily_trips` with fractional values, `path_length_m` |
| `walking_segments.parquet` | `path_id`, `segment_order`, `cell_id`, `segment_length_m`, `entry_distance_m`, `exit_distance_m`, `segment_status` |
| `exposure_cells.parquet` | `cell_id`, polygon `geometry`, actual `area_m2`, residential `population`, `municipality_id`, cross-municipality allocation relationships, `coverage_status` |
| `exposure_M0.parquet` | `cell_id`, `time_start`, `time_end`, `density_people_km2`, `coverage_status` across all seven windows |

Keep repeated visits to a cell and preserve covered, outside, and uncertain
segments. An outside segment may have an empty `cell_id`. Check continuous
cumulative distances and verify that segment lengths sum to the full path
length within numerical tolerance. Use consistent cell IDs with the original
exposure grid and its clipped boundary polygons. Retain municipality
allocation shares where a cell spans boundaries. Record the Europe/Berlin
time zone and that `22:00–05:00` ends the next day. Preserve known zero density
separately from unknown density and include the applicable coverage reason.

Include a daily demand and allocation ledger covering unassigned trips,
outdoor, covered, outside, and unresolved portions. Give trip counts and
person-minutes explicit units and reconcile each total. Carry the model
parameters, version, and input checksums in the bundle manifest. Existing M0
snapshots can supply the grid and time-window backfill. Full historical walk
paths and segments require a new preparation run with their source inputs.

## Part 4 — Capture the actual A* and Dijkstra graphs for A2

Capture the feasible graph passed to each graph search after scenario
constraints, actual endpoint connections, and applicable exposure filtering
have been evaluated. Include graph spacing, coordinate reference systems,
vertical reference, the effective constraint interval and source versions in
its manifest. If the planner rebuilds and searches a graph during a request,
associate each searched graph with the run in order. Connect the selected
route's `edge_ids` to the graph that produced it.

| File | Required fields |
| --- | --- |
| `flight_nodes.parquet` | `node_id`, actual origin and destination markers, `x`, `y`, and `z` where applicable |
| `flight_edges.parquet` | `edge_id`, `from_node`, `to_node`, direction, scoring `length_m`, segment `geometry`, and `feasible` |
| `edge_cell_intersections.parquet` | `edge_id`, `cell_id`, `intersection_length_m`, `segment_order`, `entry_distance_m`, `exit_distance_m`, and an explicit coverage flag for unresolved or uncovered portions |

Record the current graph as two-dimensional, with the scenario's altitude
and vertical-reference policy in its metadata. Capture ordered intersections
using the same shared-boundary ownership and metric length rules as the
exposure scorer. Use A1's cell IDs even when the flight grid has a different
resolution. Keep an explicit diagnostic for an uncovered portion excluded
before graph search, keyed to its candidate edge, so the feasible edge table
still represents the graph actually searched. Preserve existing route
scoring and feasibility decisions when capturing diagnostics.

## Local storage and references

Store the database and Parquet bundles together under the backend data root.
It defaults to `D:\Aostfalia\develop\uas-mission-planner\data` on this
checkout and follows `UAS_DATA_DIR` when configured.

```text
<backend-data-root>/.logbuch/
  route-plans.sqlite3
  artifacts/
    pedestrian/<pedestrian-data-version>/
      manifest.json
      walking_paths.parquet
      walking_segments.parquet
      exposure_cells.parquet
      exposure_M0.parquet
      walking_demand_ledger.parquet
    flight-graphs/<graph-version>/
      manifest.json
      flight_nodes.parquet
      flight_edges.parquet
      edge_cell_intersections.parquet
```

Resolve stored paths relative to `.logbuch/` so the directory can be backed
up or moved as a unit. Each manifest identifies its files, checksums, schema,
units, coordinate reference systems where applicable, and source versions.
Write and validate a complete bundle before publishing its SQLite reference.
Reuse identical completed bundles and verify safe behavior across repeated
and concurrent requests. Keep the database and generated exports local under
the ignored data directory.

## Acceptance

- Reconcile all 231 historical runs with their SQLite records and route
  features, verify original CSV fields and row order, and check the refreshed
  export checksums. Verify that every unavailable historical field is
  identifiable as such.
- Build A1 for Hannover–Lehrte. Verify the seven windows, cross-midnight rule,
  municipality allocations, missing versus zero coverage, repeated cell
  visits, and both the per-path length and demand ledger reconciliations.
- Run A* and Dijkstra through the ordinary route entry points. Use a single
  `run_id` to locate the exact graph and A1 bundle. Verify the endpoint
  connectors and ordered route edges. Recompute the route exposure and
  objective from the referenced data. Exercise shared boundaries, uncovered
  portions, and a graph search that returns no route.
- Exercise ABIT* on the pinned Windows setup with a fixed seed, an automatically
  generated seed, an invalid seed, and two concurrent requests. Check the
  native sampling sequence under matching conditions, agreement between the
  applied seed and the Logbook, and recording of a failed or timed-out solve.
  Verify that graph algorithms still run when native OMPL is absent.
- Append to a copy of the pre-020 SQLite database. Check restart persistence,
  relative reference resolution after moving the Logbook, concurrent writes,
  and error handling for an incomplete bundle. Run the existing Linux and
  Windows backend checks and frontend checks. Record the verified platform,
  inputs, run IDs and results in `doc/iteration/iteration-020/`.

## Delivery workflow

Begin implementation after the user approves this plan. Follow the [required
workflow](../../HANDOFF.md#required-workflow) for the GitHub milestone,
`iteration/020` integration branch, and feature Issues and branches. Track
the historical backfill and A3 Logbook/export changes together, and track
A1 preparation, A2 graph capture, and ABIT* seed control as separate issues.
Assign each issue to the milestone before creating its feature branch.
Validate each feature PR, complete merged branch cleanup, update the README
and iteration evidence, and validate the integration PR to `main` as described
in the handoff.
