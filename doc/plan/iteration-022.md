# Iteration 022 — Raw destination attractiveness in walking paths

Approved for implementation on 2 December 2026. Iteration 021 at `67752d9`
is the baseline for the Hannover–Lehrte study and comparison bundles. The
user narrowed the delivery to caps `20` and `50` during preparation.
[Milestone 20](https://github.com/Hunter3304/uas-mission-planner/milestone/20)
and [Issue #162](https://github.com/Hunter3304/uas-mission-planner/issues/162)
track the change.

## Export contract

Append `destination_attractiveness` as an `int64` field to `walking_paths.parquet`
for every A1 preparation. Copy the destination node's existing `capacity`
directly into the path row. Its value sums the number of eligible purpose
categories contributed by each mapped OSM destination feature snapped to the
node. Separate features can contribute the same category. Record this raw count
before distance decay and per-origin weight normalization. Describe the field
in the bundle manifest. A destination node has the same value wherever it
appears within a preparation based on the same saved network and features.

## Preparation and acceptance

1. Implement the column in the path capture and Parquet writer. Check a fixture
   where two features on the same node share a purpose. Verify the raw count
   and confirm that the original weighted trip split still reconciles.
2. Use the existing `study-pedestrian-prepare --artifacts-only` workflow with
   `--max-destinations` set to `20` and `50` in sequence. Reuse the saved
   study and identical inputs from [Iteration 021](../iteration/iteration-021/outcome.md).
3. Compare every original walking path field and row with its earlier version.
   Reconstruct raw destination counts from the saved OSM features and verify
   every added value. Verify source receipts, manifest versions and checksums
   for all six Parquet files. Confirm the two artifact-only runs retain the
   active snapshot and lookup used by normal planning.
4. Validate the two new archives member by member. Deliver them under
   `D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/iteration-022/`.
   Retain the prior archives as the comparison baseline. Record the new
   versions, checksums and verification in `doc/iteration/iteration-022/`.

The campaign scope is A1 preparation and delivery. Follow the project
[handoff workflow](../../HANDOFF.md#required-workflow) for tracking, validation,
feature branch cleanup and main integration.
