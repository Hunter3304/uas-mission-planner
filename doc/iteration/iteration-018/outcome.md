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

## Baseline status

The native Windows baseline was started on 26 November 2026 with
`experiment_id=iteration-018-baseline`. The local logbook retains progress
throughout the run. The export verifies the finished batch and records the
final case counts and results in `experiment.json`.
