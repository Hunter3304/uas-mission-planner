# Iteration 020 — Planning data capture and ABIT* seed control

## Historical A3 backfill

All 231 `iteration-018-baseline` runs joined by `run_id` across SQLite,
`runs.csv`, and `routes.geojson`. The backfill preserved the original CSV
columns, values, and row order. It added route IDs and geometry, scenario and
provenance fields, and the computation budget with its unit. The benchmark
manifest preserves the original CSV checksum and records the revised checksum.
It also explains the empty historical seeds, graph versions, and edge IDs.
The recorded routes all succeeded. The original GeoJSON checksum still matches.
[A3 implementation and verification](https://github.com/Hunter3304/uas-mission-planner/pull/154)

The revised CSV is under `D:\Aostfalia\praxis\78\Experiment`. Its SHA-256 is
`e75e34a08de397cd00bc58953e619d792a66b5974f10c88bb3790238784b587e`.
The backfill was verified on a staged copy and produced the same bytes when
repeated.

## Hannover A1 data

The saved Hannover–Lehrte inputs reproduced the existing M0 snapshot
byte-for-byte and generated bundle
`9a06cee550057e58b17aede2600c2cc763a02c4307c44bf47f485423b83ce90a`.
The five Parquet files match the checksums in the manifest.
[A1 implementation and verification](https://github.com/Hunter3304/uas-mission-planner/pull/155)

| Data | Rows |
| --- | ---: |
| Modelled walking paths | 61,260 |
| Ordered walking segments | 1,066,562 |
| Exposure cells | 18,574 |
| Cell and window combinations | 130,018 |
| Demand ledger | 45 |

The seven windows retain 40,320 known zero-density rows. Unknown densities
remain null with their coverage state. The `22-05` rows identify the
next-day end. Preparation checks each captured path's length reconciliation
and each window's person-minute budget.

## Hannover A2 graphs

The existing MHH to MVZ Labor Limbach Lehrte configuration succeeded through
the regional API for A* and Dijkstra. Both used the 11:30 Europe/Berlin
departure on 7 October 2026, the 500 m flight graph, the 150 m exposure grid,
100 m AGL, 30 m/s, and weights 0.1 for distance and 0.9 for exposure.
[A2 implementation and verification](https://github.com/Hunter3304/uas-mission-planner/pull/157)

| Algorithm | Logbook `run_id` | Length (m) | Exposure E (m) | Objective J (m) |
| --- | --- | ---: | ---: | ---: |
| A* | `fe1fed2d988c44cea1ca016d02a3e4be` | 18,817.363840 | 3,180.034598 | 4,743.767522 |
| Dijkstra | `b90a7700b7a4488c810b85b6eb588702` | 18,817.363840 | 3,180.034598 | 4,743.767522 |

Both runs reference the same 638-edge graph and the A1 bundle. Both actual
endpoints were marked in the node export. A separate computation joined the
34 route edges and 187 intersection pieces to exposure window `10-13` through
their stored IDs. The independently recomputed length, exposure, and objective
agree with the response within `1e-5` m. The selected route's five outside
fragments total less than `1e-6` m and remain explicitly flagged. A synthetic
`no_path_on_grid` attempt retained its graph, and its manifest resolved after
copying `.logbuch` to a different directory.

## Native random seed

The real Hannover regional API ran ABIT* from Rheumapraxis Podbielskistraße to
MHH with the same exposure window, a 30 s search budget, and user seed
`12345`. Native OMPL `2.0.1+uas.1` confirmed the seed before search. The route
succeeded at 3,126.319636 m with exposure E of 1,833.826249 m. The response and
SQLite `route_evidence` agreed on the seed for run
`22e7a90b44fb461286681c3b11a878c3`. The run references the A1 bundle, and its
flight graph role is inapplicable. [Seed implementation and verification](https://github.com/Hunter3304/uas-mission-planner/pull/156)

Focused tests verified that two concurrent workers given the same seed
produced the same native samples, automatic seeds were retained, invalid
seeds were rejected, and an applied seed remained queryable for a timeout.
The command-line route response remained valid JSON. A wall-clock budget can
still stop otherwise equivalent searches at different iterations.

## Regression checks

The A3, A1, A2, and seed pull requests passed their Linux Python, Windows
Python, and frontend jobs before merging into `iteration/020`. Frontend
lint and production build passed locally, as did all 69 Chrome browser
tests. The Windows study checks used the pinned native OMPL build. The
Linux checks covered the graph routing path without that optional runtime.
