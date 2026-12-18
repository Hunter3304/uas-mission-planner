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

## F13 — H0 provenance and benchmark comparability

The K20 municipal-rate replay and the D.3 regional-rate benchmark use
different H0 demand inputs. The audit matched all 206,601 OD pairs and
reproduced the same M4 choice probabilities to floating-point precision.
Daily demand was about 533,175 trips in the municipal replay and 445,017
trips in the regional benchmark. Attribute differences in absolute OD
flows and exposure only after checking the H0 basis. [F13 audit](../audits/PLATFORM_CODE_AUDIT.md#f13--moderate--configuration-inconsistency--h0-benchmark-comparability)

### Implementation sequence

1. **Verify the configured H0 input.** Bundle the byte-matched
   `hannover-b2-walking-rates.csv` used by the accepted directed A1's H0.
   When `study-pedestrian-demand` receives no explicit rate source,
   select this CSV and check its pinned SHA-256. Keep explicit
   `--walking-rates` and `--mid-workbook` inputs available.
2. **Record the H0 input receipt once at H.** Record the actual CSV
   checksum, effective municipality rates and any demand adjustment.
   Retain package provenance for explicit rate inputs with a supported
   adjacent manifest. Follow the existing D-to-H and E-to-D
   references when resolving that receipt. Retain the evidence available
   for historical artifacts and report missing source information
   explicitly. [H writer](../../backend/src/uas_planner/acquisition/pedestrian_demand.py#L278) · [D lineage](../../backend/src/uas_planner/acquisition/pedestrian_candidate_paths.py#L87) · [E lineage](../../backend/src/uas_planner/acquisition/pedestrian_exposure.py#L437)
3. **Check H0 before comparing absolute outputs.** Resolve both runs to
   their verified H artifact versions and input receipts. A shared
   version establishes the H input identity. If versions differ, verify
   the rate basis and compare the effective daily demand by matched
   origin ID, using the recorded cell-to-origin allocations. Report
   missing origins and demand differences with a declared tolerance.
   Record whether the pair uses a common H0 basis, different scenarios,
   or insufficient evidence. Use the common-basis result for controlled
   comparisons of absolute OD flow and exposure. Report choice
   probabilities separately from assigned trips. Keep the existing D
   weighting formula and interpret historical results using their
   recorded inputs.

### F13 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Default project run | The project entry point selects the bundled Hannover CSV, validates its pinned SHA-256 and records the actual rates and digest in H. An explicit alternative remains selectable. |
| Lineage readback | D and E resolve to the actual H version and input receipt. A missing historical receipt yields an explicit unresolved comparison status. |
| Matched D.3 replay | A replay with a verified common H0 basis reconciles effective origin demand. Compare OD probabilities and trips by matched origin and destination IDs. |
| Municipal versus regional replay | The historical K20 pair is flagged as a cross-scenario comparison even though the M4 probabilities agree. |
| Same CSV with changed demand | Changing the demand factor or population basis produces a detectable difference in effective demand by origin. |

## F13 and F12 — Closure verification

Start with the existing accepted Hannover artifacts and run receipts.
Use the shared NightFast evidence once for both findings. Record the
verified scope and any missing input before deciding whether a further
controlled replay is warranted.

### F13 — Verify the H0 basis of benchmark comparisons

1. **Verify the designated default rates and release entry point.**
   Check the bundled `hannover-b2-walking-rates.csv` against the H
   receipt embedded in the accepted directed A1. Verify that the
   released entry point selects this CSV by default and that H records
   the CSV digest and effective rates. Check explicit alternatives.
   Retain the cross-regional B2 package as evidence for the historical
   D.3 benchmark.
2. **Verify actual demand at the comparison boundary.** Match study,
   candidate version and origin identities before comparing effective
   trips per day. Reconcile shared, missing and unassigned demand on the
   represented support. For a like-for-like D.3 replay, compare
   probabilities and assigned trips by origin and destination. Use the
   archived municipal-rate comparison and a changed demand factor as
   negative controls. Check that unavailable or incompatible lineage
   yields an explicit unresolved status.
3. **Record closure evidence.** Close the released default and comparison
   behavior after the formal package and the matching and differing
   demand cases pass. Record the H0 basis of each historical result using
   its own receipt. [F13 audit](../audits/PLATFORM_CODE_AUDIT.md#f13--moderate--configuration-inconsistency--h0-benchmark-comparability)

[Downstream run lineage](../architecture/downstream-run-lineage.md)

## F06 — Verify artifact integrity before reuse and readiness

The audit reproduced a same-size payload substitution that passed
reference creation and survived republication of the correct payload.
Current Schema 2/3 flight bundles have targeted byte verification.
Extend the integrity check to the shared publication and reference paths.
Keep the existing content-version calculation and scientific payloads.
[F06 audit](../audits/PLATFORM_CODE_AUDIT.md#f06--major--missing-validation--artifact-references-and-retries)

### Implementation sequence

1. **Share the manifest-driven integrity check.** Reuse the existing
   inventory and hashing logic where applicable. Validate the manifest
   version and payload paths, then check every declared payload and
   lineage member against its SHA-256. Check recorded sizes where
   available. Report the bundle version and affected member on failure.
2. **Verify the final directory on publication and reuse.** Stage the
   completed bundle and publish it by atomic rename. If another writer
   already published the same version, check the existing manifest and
   hash the files in the final directory before returning the version.
   Surface invalid final content as a failed publication or reuse.
   [Shared publisher](https://github.com/Hunter3304/uas-mission-planner/blob/b2afb6ab64ffd9f89a83900e2b065089d7aa1aa3/backend/src/uas_planner/storage/artifacts.py#L66-L94)
3. **Verify references before readiness.** Apply the shared check in
   `bundle_reference()` for supported artifact types. Return a
   reference only after validation succeeds. Verify that callers report
   failures before recording a `ready` artifact in the logbook.
   [Reference entry point](https://github.com/Hunter3304/uas-mission-planner/blob/b2afb6ab64ffd9f89a83900e2b065089d7aa1aa3/backend/src/uas_planner/storage/artifacts.py#L96-L126)

### F06 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Same-size substitution | Change one byte in a temporary published bundle. A shared reference request and a retry with pristine staged files both reject the corrupted member. The failed artifact receives no new ready record. |
| Concurrent publication | Start two writers publishing the same bundle version. The final directory contains one complete bundle. The other writer returns that version only after verifying the published bytes. |
| Interrupted publication and retry | Abandon an incomplete staging directory and retry. The new complete bundle publishes successfully. If the final path already contains an incomplete bundle, reference creation and reuse report the failure. |
| Valid existing bundles | A valid legacy bundle and a valid bundle with lineage both verify and retain their existing content versions. The existing Schema 2/3 flight verification also passes. |

Use temporary test bundles for fault injection and concurrency checks.
Close F06 after the shared publication, reference and readiness checks
pass. The accepted Hannover A1 and A2 archives serve as read-only
references for their recorded identities.

## F02 — Contain Windows ABIT* failures and verify native lifecycle

The Windows audit observed native exception `0xc0000008` during
`SimpleSetup.setup()` after repeated ABIT* calls in one process. A
native exit can terminate the API or CLI before it records the outcome.
The cause within OMPL, its Python binding or the wrapper remains open.
[F02 audit](../audits/PLATFORM_CODE_AUDIT.md#f02--major--confirmed-implementation-failure--native-abit)

### Implementation sequence

1. **Isolate all production ABIT* calls.** Trace the API, CLI and
   regional planning entry points, including explicit seeds, generated
   seeds and automatic flight duration. Reuse the existing spawn-based
   ABIT* worker and preserve its seed receipt. Check how many native
   solves occur within one automatic-duration request. If that path
   repeatedly initializes OMPL, isolate each native solve in a fresh
   process. Keep request validation and failure reporting available in
   the parent process.
   [Worker](../../backend/src/uas_planner/core/abitstar_seed.py)
   · [Regional entry point](../../backend/src/uas_planner/core/regional_routing.py)
2. **Report the worker outcome and reclaim resources.** Distinguish an
   abnormal native exit, deadline expiry, cancellation and a completed
   search without a route. Propagate a structured failure to the API,
   CLI and logbook. Record the native exit code and the available
   initialization or solve phase and seed evidence. Close worker
   communication channels and join or terminate the process as needed.
3. **Investigate the cause in a disposable Windows process.** Pin the
   audited Python and OMPL wheel and record the Windows version.
   Exercise repeated setup, solve and teardown. Compare a minimal
   native control with the wrapper's state and motion callbacks and
   object lifetime. Use the resulting evidence to decide whether to
   change wrapper cleanup, the binding or the native build. Preserve
   the diagnostics and record whether the native exception remains
   reproducible.
   [Pinned wheel metadata](../../backend/vendor/build-info.json)

### F02 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Worker crash containment | A controlled abnormal worker exit produces a structured failure. The parent stays alive, the run reaches a terminal logbook state and a subsequent request completes. |
| Repeated Windows requests | On Windows, run the three audited weight cases and automatic duration repeatedly from a single parent process. Check seeded and unseeded entry paths and complete the backend suite. Record native exits separately from assertion failures. |
| Timeout and cancellation | Both outcomes are distinguishable from a crash and a completed search with no route. Repeated calls leave no live worker behind. |
| Successful route regression | Preserve effective seed reporting and the independent final route validation. Check the existing discrete planner regressions. |

Use temporary test cases and report the scope demonstrated by each
check. Record process containment and the underlying native diagnosis
as separate results. The accepted Hannover A1 and A2 archives remain
read-only references.

## F14 — Handle negative OSM office tags in work destination classification

The shared `destination_purposes()` predicate currently treats any
nonempty `office` value as evidence for `work`. A feature whose only
purpose tag is `office=no` can therefore enter the work destination
set. The Phase 2 audit found zero negative office values in the verified
Hannover source and traced the accepted K20 destination purposes to
that source. K6 names the same OSM inputs.
[F14 audit](../audits/PLATFORM_CODE_AUDIT.md#f14--moderate--negative-office-values-in-the-work-predicate)
· [Source and feature receipt](../audits/phase2/office.json)

### Implementation sequence

1. **Correct the shared office predicate.** Trim surrounding whitespace
   and case-fold the `office` text for this decision. Treat missing and
   blank values, plus `no`, `false`, `0`, `none` and `off`, as supplying
   no office evidence for `work`. Keep existing positive values such as
   `office=company` eligible. Preserve the independent work rules for
   qualifying `building` and `landuse` tags, the access policy selected
   by the caller, and the evidence for other purposes.
   [Shared predicate](../../backend/src/uas_planner/core/pedestrian_exposure.py#L71)
2. **Verify the destination-loading path.** Exercise
   `study_osm_features()` with saved GeoPackage and supplemental PBF
   fixtures. Verify the purposes attached to each source feature ID
   before candidate selection. An office-only negative feature should
   be absent from the destination set. A feature with independent work
   evidence should retain `work`, and a feature with evidence for a
   different purpose should retain that purpose.
   [Destination loader](../../backend/src/uas_planner/acquisition/pedestrian_network.py)
3. **Compare the frozen Hannover classifications.** Use the input
   identities from the Phase 2 receipt. Compare the old and corrected
   purpose sets by OSM element type and ID on the audited features.
   Record the input hashes, feature count and any changed purpose sets
   in the iteration outcome. Use the accepted A1, D.3 and E
   products as read-only references. The regression check compares
   classifications directly from the frozen source tags.

### F14 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Negative and empty office values | Missing, blank and all five negative values supply no work purpose on their own. Mixed-case and whitespace variants behave the same way. |
| Independent evidence and access | Positive office values retain `work`. Negative office values leave qualifying building or land-use evidence and unrelated purposes effective. Existing access decisions remain in force. |
| Downstream destination loading | Both the GeoPackage and supplemental PBF fixture paths reflect the corrected purpose sets by source feature ID. |
| Historical regression | Before-and-after purpose sets match on the verified Hannover feature set. Record any discrepancy and its source identity before closing F14. |

## F08 — Bind active pedestrian exposure snapshots to file content

The shared snapshot reader caches parsed JSON by path, file size and
modification time. A same-size replacement with the original timestamp
can leave both the map and the route cost model on an older snapshot
with the same layer identity. The reproduced case changes the saved
cell count from 1 to 2 while both consumers continue to use 1.
[F08 audit](../audits/PLATFORM_CODE_AUDIT.md#f08--moderate--confirmed-implementation-defect--pedestrian-snapshot-cache)

### Implementation sequence

1. **Hash and parse the same bytes.** In `read_pedestrian_product()`,
   open the active JSON once per read and enforce the existing byte
   limit on that read. Compute SHA-256 from the bytes returned by the
   open file. Key the bounded parsed-object cache by that digest and
   parse those same bytes on a cache miss. Cache successful parses and
   keep the existing model, study and product metadata checks. Report
   missing, oversized or invalid replacements through the established
   API error handling.
   [Snapshot reader and publisher](../../backend/src/uas_planner/acquisition/pedestrian.py)
2. **Share the layer identity across consumers.** Compose the active
   map and route layer identities from the snapshot digest and time
   window. Keep the selected snapshot fixed throughout one regional
   planning request, including automatic-duration passes. A new
   request reads the current file. Preserve the existing
   `product_key` calculation for artifact lookup and the saved E
   bundle version for explicit bundle reads.
   [Route cost model](../../backend/src/uas_planner/core/pedestrian_routing.py)
   · [Map identity check](../../frontend/src/PedestrianExposureOverlay.tsx)
3. **Record the scope of closure.** Verify the fix with temporary
   snapshots. Record the tested API and routing paths, results and
   historical evidence in the iteration outcome. The accepted A1,
   D.3, E and A2 products serve as read-only references. The prior
   A2 comparison covers the included density pieces checked against
   K6. Attribution of any further historical cached run requires
   its own input evidence.

### F08 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Same-metadata replacement | Warm the cache, atomically replace the file with different bytes of the same size, and restore its timestamp. The map count changes from 1 to 2, the route density from 100 to 200 people/km², and both consumers return the same new layer identity for the same window. |
| Concurrent publication and request consistency | Readers see a complete old or new snapshot paired with its own digest during atomic replacement. An in-progress route request keeps its selected snapshot. A new request sees the replacement. |
| Failed replacement | Invalid JSON, incompatible study or model metadata, and oversized files follow their expected error paths. A warm cache cannot return an earlier snapshot for the failed replacement. |
| Cache reuse and artifact lookup | Identical file bytes retain the same digest and reuse the parsed cache entry. Different windows keep distinct layer IDs. Artifact lookup by `product_key` and direct saved E bundle loading still resolve their recorded versions. |

## F05 — Preserve missing municipal population shares in exports

H records unsupported municipal population shares as null. Three
writers substitute `0.0` for null inside
`municipality_allocations[].population`. A cell split between a
municipality with 100 observed residents and one with missing coverage
therefore exports shares of 100 and zero. The cell coverage flag and
the corresponding missing origin allocation retain their existing
missingness semantics.
[F05 audit](../audits/PLATFORM_CODE_AUDIT.md#f05--moderate--confirmed-missing-value-substitution--partial-population)

### Implementation sequence

1. **Write the upstream values as recorded.** Remove the null-to-zero
   conversion from `spatial_cells()`, `finish_bundle()` and
   `export_a1_tables()`. Use the existing nullable nested Parquet
   population field. Preserve actual zeros, municipality IDs, share
   areas and cell coverage flags.
2. **Verify the downstream contract.** Use a synthetic cell with a
   positive share, an observed zero share and an unsupported share.
   Read the written Parquet from each affected path and compare the
   nested values with the H shares and walking origin allocations.
   Verify that H estimates departures from supported shares, A1
   records known departures from a coverage-incomplete cell as
   unassigned, and E retains a null exposure value for that cell.
3. **Check the historical scope.** Read the verified Hannover grids
   and compare coverage and share values against available upstream
   evidence. Record the input identities and any discrepancies in the
   iteration outcome. Treat accepted products as read-only references.
   Assess downstream replacement only when a specific consumed
   artifact is shown to contain an affected share.

### F05 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Parquet round trip | All three writers preserve the distinction between positive population, measured zero and null in the nested share field. |
| Partial coverage | The known population subtotal remains 100 in the synthetic case. The unsupported share remains null and the overall cell remains coverage-incomplete. Origin assignment and E exposure follow the existing missing-coverage rules. |
| Historical readback | Record the verified Hannover scope, any affected share and its actual downstream reference when available. |

## F10 — Keep the A* heuristic admissible for tolerated edge costs

`search_graph()` accepts small differences below its geometric length
and objective bounds. It uses the original scaled Euclidean heuristic
and returns on the first valid goal pop. In the audited three-node
case, A* returned a direct route costing 2.0 while exhaustive comparison
and Dijkstra found the lower cost 1.9999997.
[F10 audit](../audits/PLATFORM_CODE_AUDIT.md#f10--moderate--numerical-defect--heuristic-tolerance)

### Implementation sequence

1. **Check the bound against the actual search weights.** During
   adjacency construction, compare every accepted edge weight with
   the configured heuristic scale times its endpoint displacement.
   Apply the existing input tolerance for edge validation. Use the
   strict comparison to decide whether the scaled Euclidean estimate
   can be used. Keep the edge costs and physical lengths as supplied.
   [Discrete search](../../backend/src/uas_planner/core/flight_solve.py)
2. **Fall back for the entire search when the bound fails.** If an
   accepted edge falls below the heuristic bound, use a zero heuristic
   from the initial queue entry onward. Retain the requested A* API
   option and Dijkstra ordering in that case. Use the existing scaled
   heuristic when all edges satisfy the bound. Preserve exact-distance
   Dijkstra, route reconstruction and resource-limit reporting.
3. **Record verification and historical scope.** Compare against
   Dijkstra and enumerated paths on small fixtures. Record objective
   values and the termination status. The previously checked Hannover
   A2 serves as a read-only reference. Any claim about an additional
   historical run requires its own solver, input and result evidence.

### F10 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Audited cost counterexample | With a direct edge costing 2.0 and two legs costing 1.0000002 and 0.9999995, A* and Dijkstra both return the two-leg route at 1.9999997. |
| Tolerated physical length | A distance-only counterexample with an accepted edge slightly shorter than endpoint displacement also finds the Dijkstra optimum. Preserve the stored lengths. |
| Valid lower bound | On a normal graph, A* retains its scaled heuristic and returns the same minimum objective as Dijkstra. |
| Validation and completion | Reject violations outside the existing tolerance. Check that the fallback respects the expansion cap and deadline and reports `resource_limit` on an incomplete search. Exact-distance Dijkstra retains its existing behavior. |

## F09 — Validate walking segment lengths and continuity per path

The spatial E replay trusts the recorded segment lengths and checks
the aggregate allocation budget. In the audited case, two 10 m paths
with ten trips each have one outdoor segment per path in different
cells. Incorrect segment lengths of 15 m and 5 m shift the allocation
between cells while the aggregate still reconciles to 20.
[F09 audit](../audits/PLATFORM_CODE_AUDIT.md#f09--moderate--missing-validation--compensating-segment-errors)

### Implementation sequence

1. **Validate each segment and its position on the path.** Require
   finite, positive lengths and agreement between `segment_length_m`
   and `exit_distance_m - entry_distance_m` within an explicit
   tolerance in metres. Check that each path has a unique, contiguous
   segment order starting at zero. Require a zero initial entry,
   adjacent endpoints with no gaps or overlaps, and agreement of both
   the last exit and summed segment lengths with `path_length_m`.
   Report the affected path ID and segment order on failure.
2. **Apply the same checks at publication and consumption.** Extend
   the shared walking segment validation used by writers. Validate
   saved paths and segments before E allocation, whether replay is
   baseline or profiled. Preserve existing checksum and schema checks
   on artifact loading. In the A1 compatibility export path, verify
   saved path and segment data before copying the tables. Reject
   invalid input before publishing exposure or a compatibility export.
   [Shared writer](../../backend/src/uas_planner/acquisition/pedestrian_artifacts.py)
   · [Spatial replay](../../backend/src/uas_planner/acquisition/pedestrian_exposure.py)
3. **Verify historical scope read-only.** Use the frozen Hannover K6
   and K20 receipts to compare the stricter checks against recorded
   paths and segments. Record the input identities, numerical
   residuals and any affected path IDs. Consider replacing a downstream
   artifact only after identifying an affected version actually used
   by that consumer.

### F09 acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Compensating errors | Reject the audited 15 m and 5 m segments even though the aggregate reconciles. Correct 10 m segments retain the original per-cell allocation. |
| Invalid path structure | Reject missing, duplicate or out-of-order segments, orphan segment path IDs, gaps, overlaps, and inconsistent per-path totals. |
| Numerical tolerance | Accept valid segment partitions with normal floating-point residuals. Reject non-finite, zero or negative lengths and differences beyond the documented tolerance. |
| Consumer regression | Baseline and profiled E replay and the compatibility exporter reject invalid saved segments. Valid fixtures retain their per-cell values and coverage states. |
