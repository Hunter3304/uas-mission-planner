# Iteration 019 — Routing code organization and first-run setup

The [plan](../../plan/iteration-019.md) uses Iteration 018 commit `c2cc691` as
the behavior reference. [Milestone 17](https://github.com/Hunter3304/uas-mission-planner/milestone/17)
tracks the [code reorganization](https://github.com/Hunter3304/uas-mission-planner/issues/145)
and [data and quickstart](https://github.com/Hunter3304/uas-mission-planner/issues/146).

## Routing compatibility

Legacy objectives and saved-experiment logic moved to `uas_planner.legacy`.
The independent OFM preview and snapshot code moved to `uas_planner.ofm`.
Pedestrian routing and its shared search, exposure, constraints, and geography
helpers remain in `uas_planner.core`. The browser, API, and CLI continue to
provide the same route choices, inputs, defaults, and output formats.
[Routing refactor PR #147](https://github.com/Hunter3304/uas-mission-planner/pull/147)

- Compared six identical real-data API requests before and after the refactor.
  A* and Dijkstra pedestrian routes, legacy distance with and without GHSL
  weighting, invalid endpoint input, and zero pedestrian weights returned
  identical responses after excluding measured durations and generated IDs.
  The refactored backend appended six attempts to the SQLite logbook created
  by the baseline. The database retained all 12 attempts.
- The Windows native backend suite passed 425 tests with one skip. Ruff,
  frontend lint and build, and all 69 Chrome browser tests passed. The backend
  wheel included the relocated `ofm_region.json` and the preview HTML.
  GitHub Linux Python, Windows Python, and frontend checks passed.
  [Refactor checks](https://github.com/Hunter3304/uas-mission-planner/actions/runs/46178896732)
- The Iteration 018 three-algorithm smoke batch passed with the same input
  snapshots and budgets. A* and Dijkstra matched. Native ABIT* returned a
  route that passed independent scoring and final flight-interval validation.
  All three logbook entries reconciled with the CSV and GeoJSON exports.

## Data bundles and clean-clone quickstart

The two [public ZIPs](https://github.com/Hunter3304/uas-mission-planner/releases/tag/hannover-data-v1)
contain the same source snapshots as Iteration 018. The Hannover v4 ZIP also
includes the prepared pedestrian exposure grid. The terrain ZIP includes all
120 referenced native tiles. Both download URLs returned HTTP 200 without
GitHub authentication. GitHub reported the same SHA-256 digests as the local
archives.

| Bundle | SHA-256 |
| --- | --- |
| `hannover-part1-v4.zip` | `1e372e0246428ed8842fd7496784572d007808232159bbce9d8a3d12f64aec61` |
| `hannover-part2-terrain-v1.zip` | `1298507e9b455a10e1c002d0ae6fb367ec005d586f579c65172019e4b020dfba` |

On Windows, a clean GitHub clone of refactor commit `db1fa13` used the standard
locked backend and frontend installs. The two matching archives were extracted
into the clone and the OSM display cache was generated there from scratch.
The documented Python extraction commands also passed in an empty directory,
preserving the hidden exposure snapshot and all 120 terrain tiles.
The README exercise ran the MHH to MVZ Labor Limbach Lehrte route with A*,
simulated departure 7 October 2026 at 11:30 Europe/Berlin, 100 m AGL, 30 m/s,
and distance/exposure weights 0.1/0.9. The browser displayed the assessed
10:00–13:00 exposure window. The exported GeoJSON matched the route geometry
and exposure values and the local logbook recorded the successful attempt.

| Route result | Value |
| --- | ---: |
| Length | 18,817.36 m |
| Pedestrian exposure E | 3,180.03 m |
| Weighted objective J | 4,743.77 m |

An Ubuntu GitHub Actions runner also started with a clean checkout and empty
data root. It downloaded the two public assets, verified both hashes, used the
README extraction and setup commands, built the OSM cache, and completed the
same route in Chromium. The route was drawn on the map, its GeoJSON matched
the route response, and the local logbook contained one successful attempt.
[Ubuntu clean-clone check](https://github.com/Hunter3304/uas-mission-planner/actions/runs/46179452268)

See the [quickstart](../../../README.md) and [advanced setup](../../setup.md).
