# Iteration 029 — Preserve fractional destination scores (F04)

Initial plan, December 16, 2026.

## Scope

Preserve the type and value of `destination_attractiveness` when copying
assigned D paths into profiled E bundles and exporting those paths in the
A1 layout. D already supports floating-point facility scores. The current E
writer and A1 exporter use the integer path schema, which changed 0.75 to 0
and 12.875 to 12 in the audit round trip. E uses assigned `daily_trips` for
its primary exposure calculation. The audited defect concerns the copied
score and can affect downstream reweighting. See the [F04 audit](../audits/PLATFORM_CODE_AUDIT.md#f04--major--confirmed-implementation-defect--fractional-destination-scores).

## Path score contract

| D input | Profiled E and A1 output |
| --- | --- |
| Facility scores embedded in the path column | Preserve the `float64` column and its values. |
| Historical destination counts | Preserve the existing integer column and its values. |
| Historical counts with a separate `destination_scores.parquet` override | Preserve the integer path column and the assigned trips. Identify the override table in the recorded D version as the authoritative score source. |

## Implementation sequence

1. **Select the path schema at E write time.** In
   [`save_exposure`](../../backend/src/uas_planner/acquisition/pedestrian_exposure.py#L435),
   reuse the D path schema selected by
   [`assignment_schemas`](../../backend/src/uas_planner/acquisition/pedestrian_assignment.py#L305)
   for a saved assignment. For an in-memory assignment, use its storage
   declaration and preserve floating scores when rows contain floats and
   the declaration is absent. Use the declared type for empty tables and
   the historical integer default for empty tables without a declaration.
   Reject fractional input under an explicit integer declaration before
   writing. Append `profile_id` and record the selected path score type
   in the E manifest. Preserve D provenance and score source information.
2. **Validate and read both E path formats.** In
   [`load_exposure`](../../backend/src/uas_planner/acquisition/pedestrian_exposure.py#L493),
   resolve the expected path schema from the E manifest. Use the integer
   schema for legacy packages without the new declaration. Validate the
   full schema, file checksum, and Parquet provenance. Reject unsupported
   declarations and schema mismatches. Base validation of legacy E paths
   on the legacy E format even when D used floating scores. Keep the
   existing read and write behavior for E bundles without path tables.
3. **Carry the validated type into the A1 export.** In
   [`export_a1_tables`](../../backend/src/uas_planner/acquisition/pedestrian_a1_export.py#L54),
   select `PATHS` or `FLOAT_SCORE_PATHS` from the validated E path type.
   Keep profile IDs in `walking_path_profiles.parquet` and preserve the
   original filenames, field names, units, and null conventions. Record
   the path score type in the export manifest. Floating facility scores
   use a declared A1 schema variant. Historical count exports retain the
   legacy integer type. Carry forward the D version and override table
   reference when the assignment used a separate score table.
4. **Check historical derivatives.** Identify profiled E bundles and A1
   exports with a floating-score D source. Join the path tables to that D
   version by `path_id` and report missing IDs and mismatched scores.
   For confirmed truncation, regenerate E from the original D and profile
   inputs, then regenerate A1 as a new version. Retain the old artifacts
   for comparison. Record any cases where the original inputs are
   unavailable. The three audited B2 E bundles used an integer M4
   assignment and serve as compatibility controls.

## Acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Fractional round trip | Scores 0.75 and 12.875 survive D → profiled E save and reload → A1 export exactly, with a `float64` path column in E and A1. Compare by `path_id` and verify the corresponding trips and profile IDs. |
| Historical compatibility | A legacy integer E bundle without a type declaration loads. A newly generated count-based E bundle and its A1 export retain the integer column and the original counts. |
| Separate score override | The integer path counts and assigned trips match D by path ID. The lineage identifies the D artifact version and the override table used for weighting. |
| Schema validation | The E reader rejects a declared float column stored as an integer, an unsupported declaration, and a checksum mismatch. Cover an empty floating path table and in-memory fractional rows without a storage declaration. |
| Exposure regression | Compare exposure windows and the demand ledger with the same D flows and profile inputs. Verify that E bundles without copied paths still save and load. |
| Historical impact | Record the source D and derivative versions checked, path and mismatch counts, and any replacement versions. Verify replacement scores against D by path ID. |
