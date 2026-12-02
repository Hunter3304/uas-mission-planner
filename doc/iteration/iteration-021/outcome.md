# Iteration 021 — Pedestrian destination-cap sensitivity and origin allocations

The [approved plan](../../plan/iteration-021.md) and [Issue #159](https://github.com/Hunter3304/uas-mission-planner/issues/159)
cover the A1 preparation changes and the three Hannover–Lehrte bundles. The
campaign used the implementation at `2590be6`, Python 3.13.13 and PyArrow 26.0.1
from the installed Windows backend environment. The study manifest, GHSL raster,
two OSM files, MiD workbook and BKG boundary checksums matched Iteration 020.

## Prepared bundles

Preparation timings exclude independent verification and ZIP creation.

| Cap | Preparation (s) | Walking paths | Ordered segments | Routed origins at the cap |
| ---: | ---: | ---: | ---: | ---: |
| 6, active default | 173.31 | 61,260 | 1,066,562 | 10,076 |
| 20 | 205.63 | 200,675 | 5,352,505 | 9,816 |
| 50 | 265.90 | 485,048 | 17,880,911 | 9,201 |
| 100 | 384.65 | 925,281 | 43,151,202 | 8,536 |

Raw bundles are under `data/.logbuch/artifacts/pedestrian/<version>/`. Each
experimental ZIP contains its version directory with `manifest.json` and all
six Parquet files. ZIPs were verified member by member and delivered locally
under `D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/`.

| Cap | Bundle version |
| ---: | --- |
| 6 | `283d98e455feb7906057796996c9a26e7176303f71b183d9e3bd80c034cef6b9` |
| 20 | `f35f423821fe2dd2a998cc960bf80f1fbd35ed285dbc26367f610b77584c2fc7` |
| 50 | `eb7e704e9b37ef8601e0c85ab2f1aa3723c9e6d18b154071008f455a6fba71b5` |
| 100 | `8cb66f959228d5290a811b9b253075ff0e05e10149f11f1b86f76c80fe551e7f` |

| Archive | Bytes | SHA-256 |
| --- | ---: | --- |
| `hannover-pedestrian-k20.zip` | 60,851,243 | `f967c9dea84a140821394af2fc36b33232b7f899a4d7c306dca414e646e1f134` |
| `hannover-pedestrian-k50.zip` | 158,707,771 | `48f9408c2d8d2cab1336277af4aad3223a77359e3098735bb05a59910b5f1e26` |
| `hannover-pedestrian-k100.zip` | 355,138,882 | `cf3b7311d9c3e0e6cf698eade98bfafaef2f2d10d503de5d0b2d197e7342a066` |

## Reconciliation

- Every manifest recorded the effective cap, decay exponent `2`, the
  nearest-network-node strategy, and the OSM purpose-count attractiveness
  rule. Manifest and Parquet checksums matched the saved files.
- The origin allocation table was byte-identical across all four caps. Its
  19,511 rows cover 18,574 source cells, including 924 cells divided across
  municipalities. There were 16,532 assigned rows, 2,979 unresolved rows and
  7,187 known zero-population rows. The saved Hannover raster supports all
  these population shares. Focused fixtures also cover partial and unknown
  source values, and a snapped origin with no reachable destination.
- The origin shares reconciled to 666,834.574434 GHSL people and 533,175.035847
  modelled trips per day. All four variants reconcile 516,571.503114 assigned
  and 16,603.532733 unassigned trips per day. All 10,478 routed origins stayed
  within their respective caps and reconciled path trips to input demand.
- Every path's ordered pieces reconciled to its length. Each bundle had
  130,018 cell-window rows across seven Europe/Berlin windows. The coverage
  states, cross-midnight window and person-minute budgets reconciled.

## Default activation and regression

The normal preparation command activated a new `k=6` snapshot and lookup
index. Its five original Parquet files were byte-identical to the Iteration 020
files. Snapshot data outside allocation metadata matched the saved baseline.
The active runtime model resolved the new manifest and origin table. The
historical bundle and all three Iteration 020 verification-run references
still resolved to the original version. All three artifact-only runs left
the active snapshot hash and lookup unchanged.

Ruff lint and formatting passed. The local Windows backend ran 433 passing
tests and one skip. Linux, Windows and frontend checks passed for the
[feature PR](https://github.com/Hunter3304/uas-mission-planner/pull/160)
and the [integrated code](https://github.com/Hunter3304/uas-mission-planner/actions/runs/46847898087).
The merged feature branch was removed locally and remotely after verification.
