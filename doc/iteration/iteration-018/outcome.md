# Iteration 018 — Route logbook and pedestrian exposure benchmark

The [approved plan](../../plan/iteration-018.md) is tracked by
[Milestone 16](https://github.com/Hunter3304/uas-mission-planner/milestone/16).
[Issue #140](https://github.com/Hunter3304/uas-mission-planner/issues/140)
covers the route logbook and
[Issue #141](https://github.com/Hunter3304/uas-mission-planner/issues/141)
covers the benchmark.

## Run and resume

Use the verified Hannover study, terrain and prepared public pedestrian
exposure data with the supported Windows native OMPL runtime. Run from the
repository root with the locked backend development environment. This uses
the regional FastAPI route entry point in-process. The smoke batch selects one
case per algorithm. The baseline schedules 231 cases sequentially on one host.

```powershell
uv run --project backend --locked --extra ompl-windows python doc/experiments/iteration-018/benchmark.py --smoke --output .cache/iteration-018-smoke-export
uv run --project backend --locked --extra ompl-windows python doc/experiments/iteration-018/benchmark.py --output 'D:\Aostfalia\praxis\78\Experiment'
```

The runner pins its input checksums, model environment and requests when the
batch starts. Run the same command again to resume missing or interrupted
cases with the same inputs. The SQLite logbook retains all attempts. At the
end the runner verifies the route and score samples, joins the CSV and GeoJSON
exports to the saved run IDs and writes `experiment.json` with the pinned
case configuration, data identities, summary and export checksums.

## Verification

The Windows backend suite with native OMPL passed 425 tests with one skip.
A final focused logbook and comparison run passed five tests. Ruff lint and
formatting, frontend lint, the production build and all 69 Chrome browser
tests passed.

The separate `iteration-018-smoke` batch ran the saved MHH to MVZ Labor
Limbach Lehrte endpoints at `2026-10-07T11:30:00+02:00`, with distance weight
0.1 and exposure weight 0.9. All three routes passed independent scoring
and full flight-interval checks. The three logbook rows matched all three
CSV rows and GeoJSON features by run ID.

| Planner | Distance (m) | Exposure E (m) | Cruise (s) | Search (s) | Backend total (s) |
| --- | ---: | ---: | ---: | ---: | ---: |
| A* | 18,817.36 | 3,180.03 | 627.25 | 0.60 | 61.40 |
| Dijkstra | 18,817.36 | 3,180.03 | 627.25 | 0.48 | 58.94 |
| ABIT* | 17,215.68 | 1,631.22 | 573.86 | 60.03 | 107.80 |

Use the full baseline exports for conclusions across windows and weights.

## Baseline results

The `iteration-018-baseline` batch ran from 22:24:41 on 26 November 2026 to
02:59:46 on 27 November 2026 in Europe/Berlin. All 231 cases succeeded in
4 h 35 min. The logbook contains one attempt per case, with 33 successful
cases per exposure window and 77 per algorithm.

| Planner | Successful cases | Median distance (m) | Median exposure E (m) | Median cruise (s) | Median search (s) | Median backend total (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A* | 77/77 | 15,281.83 | 3,343.98 | 509.39 | 0.350 | 54.78 |
| Dijkstra | 77/77 | 15,281.83 | 3,343.98 | 509.39 | 0.349 | 54.60 |
| ABIT* | 77/77 | 13,835.19 | 2,113.94 | 461.17 | 60.044 | 102.88 |

A* and Dijkstra matched objective cost in all 77 comparisons on the same
graph. ABIT* achieved a lower objective in all 77 paired comparisons with
A*, with a median relative reduction of 11.17%. Each pair used the same
departure window and weight combination. The comparison covers the selected
route and search budgets. ABIT* supplied one finite-budget result per case
in the continuous search space.

The runner recalculated exposure from the route segments for 21 successful
samples, one per algorithm and exposure window. The final audit verified
the case matrix, effective weights, budgets, selected exposure windows,
flight checks, cruise estimates and objective formula for all 231 cases.
It reconciled all 231 CSV rows and 231 GeoJSON features against the SQLite
logbook by run ID, including geometry and the required numeric fields.

`D:\Aostfalia\praxis\78\Experiment` contains `runs.csv`, `routes.geojson`
and `experiment.json`. The CSV and GeoJSON checksums match the values in
`experiment.json`, which also records the full configuration, source
checksums, environment and benchmark summary.
