# Iteration 021 — Pedestrian destination-cap sensitivity and origin allocations

Approved for implementation on 2 December 2026. The baseline is Iteration 020
at `4c65ae9` and the saved Hannover–Lehrte study `hannover-part1-v4`.
[Milestone 19](https://github.com/Hunter3304/uas-mission-planner/milestone/19)
and [Issue #159](https://github.com/Hunter3304/uas-mission-planner/issues/159)
track the implementation and data delivery.

## Deliverables

Prepare three complete A1 pedestrian bundles with `max_destinations` set to
`20`, `50`, and `100`. Treat each value as an upper limit per walking origin.
An origin can have fewer destinations within the existing walk-distance limit.
Use the same saved GHSL, OSM, MiD and BKG inputs for all three variants. Hold all
other model rules fixed so differences can be attributed to the destination cap.
Keep `6` as the ordinary preparation default and use the existing Iteration 020
bundle as the baseline for comparison.

Each bundle contains `manifest.json`, the five existing A1 Parquet files, and
the new `walking_origin_allocations.parquet`. The campaign runs the pedestrian
data preparation command offline. Its walking-network searches are required to
assign modelled trips and build M0. The campaign scope ends with the A1 bundles,
their validation, and their delivery archives.

## Destination cap and manifest parameters

Pass the effective `max_destinations` through `study-pedestrian-prepare`,
`prepare_product`, `allocate`, and the nearest-destination graph search.
Use one validated positive integer throughout each preparation. Record it in
the model metadata and the bundle manifest. Keep `destination_limit` as the
existing compatibility field with the same value.

Add the following effective parameters under `manifest.json` → `parameters`.

| Parameter | Value to record |
| --- | --- |
| `distance_decay_exponent` | `2`. Each candidate weight is `a / (1 + d / s)^2`, where `d` is walking-network distance in metres and `a` is the candidate node's attractiveness. The base scale `s` is 500 m and the existing sensitivity scale is 750 m. Normalize weights over the selected candidates at each origin. A1 path trips and M0 use the 500 m scale. |
| `candidate_selection_strategy` | Select up to `max_destinations` unique eligible destination nodes in increasing shortest walking-network distance, excluding the origin itself. The 2,500 m network-distance limit and 150 m snap limit still apply. Retain the existing deterministic node-order tie handling. |
| `destination_attractiveness_rule` | Sum the number of eligible purpose categories contributed by each mapped OSM destination feature snapped to the candidate node. The same purpose can contribute again through a different feature. Keep the union of purpose labels on the exported path. Attractiveness affects trip weights after candidate selection. |

Use the same exponent and rule definitions in the allocator and manifest
generation. Keep the current source receipts, CRS, units, coverage metadata and
time zone. Include the effective cap, parameters and new Parquet checksum in the
versioned artifact identity.

## GHSL walking origin allocations

Export the table once per pedestrian preparation, including ordinary future
preparations with cap `6`. Capture the GHSL-to-municipality population split and
the per-municipality walking-demand contribution in `pedestrian_inputs.py`.
Capture the resulting origin node assignment in `pedestrian_exposure.py` before
grouping demand by walking origin. Use the same node IDs as `walking_paths.parquet`.

The row grain is one row per existing 150 m A1 source cell and
intersecting SAE municipality. A source cell crossing a municipal boundary can
produce multiple rows, each with its own share and municipal walking rate. The
same walking node may receive contributions from multiple rows.

| Field | Type | Meaning |
| --- | --- | --- |
| `cell_id` | string | Population source cell. Use the existing 150 m A1 cell ID shared with `exposure_cells.parquet`. The cell population is derived from the native GHSL raster. |
| `municipality_id` | string | Eight-digit SAE municipality code, including leading zeroes. |
| `origin_id` | nullable string | Stable walking-network origin node ID. Null when there is no verified origin assignment. |
| `allocated_population` | nullable float64 | Fractional GHSL population share represented by the row, in people. On an unresolved row, a known amount remains available for reconciliation. |
| `daily_trips` | nullable float64 | The share multiplied by the municipality's MiD walking rate, in trips/day, before destination allocation. A known zero is stored as zero. |
| `allocation_status` | string | `assigned` when the GHSL contribution is attached to a valid walking origin and `unresolved` when source coverage or the origin connection prevents that assignment. |

Retain unresolved contributions and distinguish a fully unknown GHSL value from
a known zero. Where GHSL coverage is partial, retain the quantified part with
unresolved status and preserve the existing treatment of that demand in the
ledger. Evaluate audit rows with zero demand using the same snap rule without
adding trips to the model. A snapped origin with no reachable destination stays
`assigned` in this table. Its demand remains unassigned in
`walking_demand_ledger.parquet` and generates no walking paths.

Reuse the current count-conserving municipal splits, MiD rates and snap logic.
Use the existing batched Parquet writer and add the file to the manifest with
its checksum, row grain and field semantics. Retain the six fields in the request.

## Preparation and packaging

1. Extend the existing preparation command with `--max-destinations` and
   `--artifacts-only`. Complete the program changes and focused verification
   before starting the three study preparations. The campaign uses both flags.
   The artifact-only path builds M0 in the bundle and publishes the completed version under
   `data/.logbuch/artifacts/pedestrian/<version>/`. The ordinary preparation
   path keeps publishing the active study snapshot and its lookup index. The
   campaign leaves the active snapshot, its index, and the historical runs intact.
2. Verify the saved input hashes against the baseline receipts. Run the three
   preparations sequentially against those same inputs. Stream path and segment
   rows through the existing writer. Capture the effective cap, bundle version,
   elapsed time, row counts and file sizes from each preparation. Use the first
   run to assess disk and time requirements for the larger variants.
3. Validate each completed directory and archive it as
   `hannover-pedestrian-k20.zip`, `hannover-pedestrian-k50.zip` or
   `hannover-pedestrian-k100.zip`. Proposed delivery directory is
   `D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/`. Include the
   version directory and its manifest in each ZIP. Check the archived members
   against the manifest and report the three bundle versions with the archives.

After the command changes are implemented, run from the repository root in
PowerShell with the pinned Windows environment and the saved input files.
The optional OMPL extra preserves the installed environment for other project
work. The pedestrian preparation does not invoke it.

```powershell
foreach ($pedestrianCap in 20, 50, 100) {
    uv run --project backend --locked --extra ompl-windows uas-planner study-pedestrian-prepare `
        data/hannover-part1-v4 `
        --mid-workbook data/.pedestrian-inputs/MiD23_SAE_Gemeindedaten.xlsx `
        --boundaries data/.pedestrian-inputs/vg250-hannover.gml `
        --boundary-release 'VG250, 2025-01-01 (BKG catalogue)' `
        --max-destinations $pedestrianCap `
        --artifacts-only
    if ($LASTEXITCODE -ne 0) { throw "Pedestrian preparation failed for k=$pedestrianCap" }
}
```

## Acceptance

- Verify a focused `k=6` regression against the existing algorithm and check
  nearest-network selection, deterministic ties, the 2,500 m cutoff and an
  origin with fewer destinations than the cap. On the saved inputs, the cap
  `6` baseline remains available for numerical comparison.
- Check that all three manifests have the requested cap, the three new model
  parameters, identical source receipts and a distinct bundle version. Check
  all six Parquet checksums and verify that no origin exceeds its cap. Report
  actual destination counts so the effective support can be compared.
- Check origin allocation uniqueness by cell and municipality, shared IDs,
  cross-municipality splits, known zeroes and unresolved rows. Reconcile
  quantified population to the GHSL municipal split and daily trips to the
  total demand ledger. Reconcile each routed origin's path trips with its
  input contribution and account for origins without reachable destinations
  through the unassigned demand totals.
- Check that ordered segment lengths reconcile to path lengths and that all
  seven M0 windows, their coverage states and person-minute budgets reconcile.
  Verify that the origin allocation rows agree across the three variants.
  The cap takes effect after origin assignment.
- Verify that the active `k=6` snapshot and its artifact reference stay fixed
  throughout the three-variant campaign and that historical references still
  resolve to their original bundles. Run focused backend
  checks for the preparation and export changes. Flight-route planning,
  flight-graph exports and route benchmarks are outside this run.

## Route Logbook and the active study

The confirmed `cell_id` is the current A1 150 m source cell. The confirmed
`allocation_status` describes assignment to a walking origin node.

A1 Parquet files and manifest parameters belong to pedestrian data preparation.
A route request that uses the prepared pedestrian model records its own run ID,
the A1 bundle reference and the selected exposure window through the existing
Logbook. Requests using the same snapshot reference the same bundle. This lets
each applicable run resolve the allocation table and parameter values without
regenerating them. The 20, 50 and 100 artifacts remain separate from the active
study snapshot.

To make the new fields available to ordinary pedestrian routes, publish one
new default-cap `6` snapshot through the standard preparation workflow after
the implementation is verified. This is a separate activation step for the
default study. Use a new snapshot identity and bundle version and retain the
existing references for historical runs. The three-variant campaign can be run
and delivered independently of default-study activation.

## Estimated elapsed time

The earlier `k=6` model preparation took about 204 seconds on the Windows host
before A1 Parquet capture was introduced. Use this as a reference only. The
number and length of reachable paths, segment export and verification will
govern the runtime of the larger caps.

| Work | Initial estimate |
| --- | --- |
| Implementation and focused verification | 1.5–3 hours |
| Preparation for `k=20` | 10–20 minutes |
| Preparation for `k=50` | 20–45 minutes |
| Preparation for `k=100` | 35–90 minutes |
| Bundle validation and packaging | 15–30 minutes |

Allow approximately 3–6 hours for the implementation and three-bundle
delivery. Refine the estimate for `k=50` and `k=100` after timing `k=20` and
counting its paths and segments.

Follow the [handoff workflow](../../HANDOFF.md#required-workflow) after the plan
is approved. References for the baseline are the [pedestrian preparation guide](../experiments/iteration-016.md)
and the [Iteration 020 verification record](../iteration/iteration-020/outcome.md).
