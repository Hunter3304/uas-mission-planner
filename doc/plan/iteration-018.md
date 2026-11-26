# Iteration 018 — Route logbook and pedestrian exposure benchmark

Authorized for implementation on 26 November 2026. Baseline `main` at
`b3fa7d9`. Add the route logbook first, then use it to compare A*, Dijkstra and
native ABIT* over the seven existing Hannover–Lehrte pedestrian exposure
windows. [Milestone 16](https://github.com/Hunter3304/uas-mission-planner/milestone/16)
tracks the [logbook](https://github.com/Hunter3304/uas-mission-planner/issues/140)
and [benchmark](https://github.com/Hunter3304/uas-mission-planner/issues/141).

## Part 1 — Route logbook

Keep a single SQLite database at `.logbuch/route-plans.sqlite3` under the
backend data root, which defaults to the repository's `data/` directory and
follows `UAS_DATA_DIR` when configured. The database stays local and outside
version control. It must survive application restarts.

Automatically record route planning submissions from the website and API,
including the regional planner and the saved-experiment planner. Use the same
recorder for the corresponding offline CLI commands. Record each individual
solve in an existing comparison run. The Iteration 018 benchmark will use
the normal regional route API. Record successful and unsuccessful attempts,
including no route, resource limits, handled validation failures and planner
errors. Assign each attempt a unique `run_id` and give benchmark attempts an
`experiment_id`, a case ID and an attempt number. Keep prior attempts when
retrying. Store records safely across concurrent requests and retain enough
status information to identify an interrupted run after restart. Surface
storage errors to the caller. Treat reads and exports of saved results as
read-only operations.

| Record group | Required data |
| --- | --- |
| Identity and execution | `run_id`, experiment and case identifiers where applicable, attempt number, entry point, actual run start and finish timestamps, result status and diagnostic message |
| Requested and effective inputs | Dataset and terrain identifiers, endpoint IDs and resolved WGS84 coordinates when available, simulated departure timestamp and `Europe/Berlin` time window, planning mode, objective, algorithm, both weights, search budget, speed, altitude and applicable feasibility settings |
| Flight distance | `length_m`, horizontal route length in metres |
| Pedestrian exposure | `pedestrian_exposure_m`, integrated exposure `E` in metres at a reference density of 100 people/km², and the exposure model version and layer identity |
| Flight time | `cruise_time_s`, estimated cruise duration in seconds, and the estimated arrival and assessed flight interval when available |
| Computation time | `source_preparation_ms`, `preparation_ms`, `planner_ms` and `runtime_ms` when available. Source preparation is already included in preparation time. Keep the requested search budget in seconds as a separate field. |
| Other result and provenance | `objective_cost` (`J` in metres for this objective), feasibility findings, geometry for successful routes, route request and result data, and code and dataset snapshot identifiers or checksums |

Use null for unavailable metrics and keep a reason with unsuccessful records.
Keep estimated cruise duration separate from measured computation time. Flight
time covers the model's constant-speed cruise. Takeoff and landing are outside
that estimate.

Provide a local export by experiment batch. `runs.csv` contains one row per
selected attempt, including failures. `routes.geojson` contains the successful
route geometries. Both exports carry `run_id` and the case identifiers. Retain
the pinned benchmark configuration and source versions alongside the exports
so another run can use the same inputs. Export the final Iteration 018 batch
to `D:\Aostfalia\praxis\78\Experiment`.

### Logbook acceptance

- Verify successful and unsuccessful web/API submissions, offline CLI
  recording, and individual results from a comparison. Test restart
  persistence and concurrent writes. Confirm a storage failure is visible
  and two attempts for the same case remain distinguishable.
- Compare recorded distance, exposure, cruise duration, planner timings and
  geometry against the API response. Confirm unavailable values stay null.
- Export a batch that contains a failure. Reconcile every CSV row with its
  database record and every GeoJSON feature with its successful CSV row by
  `run_id`. Confirm that repeating an export adds no planning records.

## Part 2 — One-day benchmark

Use the saved MHH site (`mhh`) as origin and MVZ Labor Limbach Lehrte
(`limbach-lehrte`) as destination, in that direction for every case. Pin
`hannover-part1-v4`, `hannover-part2-terrain-v1` and the pedestrian exposure
snapshot before running. Reuse the Iteration 017 long-case research settings,
including automatic flight duration, 100 m AGL, 30 m/s cruise speed, a 1,000 m
initial corridor margin and a 500 m graph spacing for A* and Dijkstra. Save
the full effective scenario and building and restriction settings. Record
the benchmark machine, software versions and native OMPL runtime. See the
[Iteration 017 comparison](../iteration/iteration-017/outcome.md#real-hannover-comparison).

Use one representative simulated date because the current exposure model
pools the survey days. Use 7 October 2026 (`+02:00`), the
date used in the Iteration 017 long case. Every algorithm and weight pair
uses the same timestamp within a window. The full path is scored with the
departure window and remains subject to the existing flight-interval checks.
Interpret the results as a comparison across seven modelled intensities on
the pooled representative day. See the
[model's seven windows](../iteration/iteration-016/outcome.md#real-input-acceptance-run).

| Europe/Berlin exposure window | Departure on the representative date |
| --- | --- |
| 05:00–08:00 | 06:30 |
| 08:00–10:00 | 09:00 |
| 10:00–13:00 | 11:30 |
| 13:00–16:00 | 14:30 |
| 16:00–19:00 | 17:30 |
| 19:00–22:00 | 20:30 |
| 22:00–05:00 the next day | 23:30 |

Use eleven exposure weights from 0.0 to 1.0 inclusive in steps of 0.1. Set
the distance weight to `1 − exposure_weight`. Use the existing objective
`J = distance_weight × L + exposure_weight × E` and preserve the exposure
coverage requirement at both weight extremes.

Run A*, Dijkstra and ABIT* once per window and weight pair, for **231 planned
cases**, 77 per algorithm. Set the ABIT* experiment search budget to **60 s**
per case. Use the existing 30 s graph-search budget for both A*
and Dijkstra. The 77 ABIT* cases have a nominal combined search budget of
1 h 17 min. Preparation and validation also contribute to wall-clock time.
Keep smoke runs outside the baseline batch, run baseline cases sequentially
on the same host, and record the run order. Resume missing cases from the
logbook and retain any retry under its original case ID with a new attempt
number. Report coverage by case and distinguish retries from the 231 planned
cases. Report ABIT* as one finite-budget observation per case. Estimating
its run-to-run variability would require repeated trials.

### Benchmark acceptance and reporting

- Before the full run, verify native OMPL and exercise a small end-to-end
  batch through the logbook and both exports. Check the case matrix for seven
  windows, eleven complementary weight pairs and three algorithms, including
  both extremes and the 60 s ABIT* budget.
- Account for every planned case in the final batch, including failed solves
  and timeouts. Verify successful routes passed the route and flight-interval
  checks. Recompute sample values of `E` and `J`, confirm the reported cruise
  estimate matches distance divided by speed, and reconcile the files in
  `D:\Aostfalia\praxis\78\Experiment` with the logbook.
- Compare solve status, flight distance, exposure, cruise duration, search
  time and total runtime by window, weight and algorithm. Compare `J` between
  algorithms at the same window and weight pair. Across weights, inspect the
  trade-off between `L` and `E`. Check A* and Dijkstra cost agreement when both
  solve the same graph. Interpret ABIT* as a finite-budget continuous-space
  result and report the configured budgets alongside timing comparisons.

## Delivery workflow

After the plan review and implementation authorization, use the
[HANDOFF workflow](../../HANDOFF.md#required-workflow). Create the GitHub
milestone and the `iteration/018` integration branch. Track the logbook and
benchmark in that milestone and assign each issue to it before creating its
feature branch from `iteration/018`. Verify the Linux and Windows Python
checks and frontend checks before merging each feature PR into the iteration
branch. Close its issue as needed, then verify the merged branch cleanup
locally and on GitHub as specified in `HANDOFF.md`. Update the README and
record benchmark settings, results and limitations in
`doc/iteration/iteration-018/` before the iteration PR to `main`. Verify the
integrated checks and retain `iteration/018`.
