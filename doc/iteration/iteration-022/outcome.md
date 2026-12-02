# Iteration 022 — Raw destination attractiveness in walking paths

The [approved plan](../../plan/iteration-022.md) and [Issue #162](https://github.com/Hunter3304/uas-mission-planner/issues/162)
cover the new walking path field and the Hannover `k=20` and `k=50` bundles.
The runs used the saved Iteration 021 inputs and the implementation at `dde52ba`.
The `k=100` preparation was canceled before publication when delivery was
reduced to the two requested caps. Its temporary stage was removed.

## Verified A1 bundles

`walking_paths.parquet` now includes the `int64` field
`destination_attractiveness`. It records the raw sum of eligible purpose
categories contributed by OSM features snapped to the destination node. The
stored count is taken before distance decay and per-origin normalization.
Each bundle manifest explains the same definition.

| Cap | Preparation (s) | Walking paths checked | Ordered segments | Raw count range |
| ---: | ---: | ---: | ---: | ---: |
| 20 | 221.53 | 200,675 | 5,352,505 | 1–38 |
| 50 | 274.26 | 485,048 | 17,880,911 | 1–38 |

The independent check reconstructed counts for 13,380 destination nodes from
the saved OSM network and features. Both bundles matched the raw count for
every exported path. All original path fields and row order matched the
corresponding Iteration 021 files, and the five other Parquet files matched
their previous SHA-256 checksums. The two runs retained the active snapshot
and lookup. The earlier delivery archives matched their recorded checksums.

## Delivery archives

Both ZIPs are in
`D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/iteration-022/`.
Each contains its new version directory, manifest and all six Parquet files.
Every member was verified against its saved checksum.

| Cap | Bundle version |
| ---: | --- |
| 20 | `0ac006eb2f0aad5a389d59e6de7b599b3b48913420f9e497eedafe1446862838` |
| 50 | `d072e6ba6b1044a0d83d783f81f2641c8437d845b683c8303d4e396c2aed2576` |

| Archive | Bytes | SHA-256 |
| --- | ---: | --- |
| `hannover-pedestrian-k20.zip` | 60,905,384 | `83da423f6cc92abdd7e8e27355fadb942dab64da2a9378c566867739e4a7f3fc` |
| `hannover-pedestrian-k50.zip` | 158,840,351 | `f466f96d2662f497cf071f72b030fd740fd77a1825bd09981f4bce2d5c94b398` |

## Regression checks

Ruff lint and formatting passed. Seven focused tests passed, including a
destination where separate OSM features contribute the same purpose. The
Windows backend suite passed 433 tests with one skip. Linux, Windows and
frontend checks passed on the [feature PR](https://github.com/Hunter3304/uas-mission-planner/pull/163)
and the [iteration merge](https://github.com/Hunter3304/uas-mission-planner/actions/runs/46889691190).
The merged feature branch was removed locally and remotely after verification.
