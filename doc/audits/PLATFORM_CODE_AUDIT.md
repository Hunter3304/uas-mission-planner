# NIGHT-FAST platform correctness audit

December 14, 2026 · Phase 1 · Independent inspection and controlled verification

**Phase 2 update, December 14, 2026.** See the [research impact assessment](#phase-2-research-impact-verification), [historical input receipt](phase2/RECEIPT.md) and [verification guide](phase2/README.md). The summary below describes Phase 1.

## Researcher disposition · 15 December 2026

**F01 and F07 closed.** The researcher accepted WP1.1–WP1.4 and the targeted
independent resolution of R1–R3 for the [identified implementation and
evidence](wp1-remediation-tracker.md). This disposition supersedes the
F01/F07 action status in the historical matrix and priority plan below.
The original observations, severity, historical A2 scope and other findings
remain as recorded. The [schema-3 interface](../flight-graph-interface.md)
requires independent approval for prospective use. Replacement Hannover A2
and Stage 4 release remain separate decisions.

## Executive summary

The inspected Hannover bundles reconcile internally. The original K6 ledger and spatial K20 demand totals balanced. Both A1 files passed identifier and segment checks, including all 26,335,994 segments. Independent costs on the saved A2 graph reproduced both original routes' objective within 1e-5 m. These results support the stated numerical checks on these particular files. Operational validity and source modeling require separate evidence.

**One Critical and four Major findings require priority review.** F07 reproduced a successful explicit-interval route whose actual duration crossed a modeled prohibition. F01 shows that the saved graph's constraint interval ended before the estimated arrival of both planned routes. Both automatic runs rechecked the selected geometry to arrival under research assumptions, with 324 unresolved zone decisions. That evidence does not extend to other routes on the graph. F04 reproduced silent truncation of fractional scores in profiled E output. F06 reproduced acceptance of same-size artifact corruption. F02 reproduced a native Windows process crash.

Eight Moderate findings cover precision, missing-value handling, stale cache reads, per-path validation, search bounds, topology assumptions, lineage and benchmark demand comparability. No current HDEO result change has been established. The D.3 benchmark references the exact K20 ZIP and uses a different H0 demand basis. The current HDEO run inputs and graph interpretation remain unverified. Prioritize the timing contract and consumer linkage before deciding on any regenerated artifacts or recalculations.

The coverage matrix distinguishes targeted logic inspection, interface scans and inventory. The audit includes the local working tree and selected historical records. It does not certify every branch, other study areas, ground truth, external regulatory status, or unexamined archive variants.

## Baseline and execution inventory

Local main tracking origin/main at `9582ed8b2997c9b1bb5fbeea312e4f1a81402580`. Initial `git status -sb` showed only two untracked files, data.zip and backend/src/uas_planner/acquisition/pedestrian_a1_export.py (SHA-256 7ed94ea87135ee0d782ad20c4c0f149710448b7c29cf32e7667d584a1f4b1d21). Treat that exporter separately from release code. Inventory via git ls-files plus local exporter. No tracked notebooks. The vendor wheel and generated evidence are dependencies or observations. No sprint or platform changes.

- backend/pyproject.toml → uas_planner.cli.main → acquisition/study, terrain, restrictions, OSM and external sources → dataset, study and logbook stores. Local API via api/app.py, separate OFM preview. frontend/src/main.tsx → App → api.ts → FastAPI. Tests include mock browser and sample server flows.
- Study → pedestrian inputs, network and H demand → D candidates → D assignment → E time and density → O scoring and planning. Original combined M0 and standalone stages have distinct contracts. Legacy includes reachable adapters. Repository experiment scripts are offline entry points.
- Regional requests → automatic or explicit intervals → regional constraints → discrete or native planning → validation, graph capture and logbook. Saved graph replay and research adapters have separate admissibility conditions.

Original local bundles under data/.logbuch/artifacts are pedestrian/9a06cee550057e58b17aede2600c2cc763a02c4307c44bf47f485423b83ce90a (K6, 2500 m, 150 m snap, 500 m decay) and flight-graphs/2215290679411d372887e65567f4466921313f45a1ef97a1920605d955f5a0de. Iteration 020 outcome identifies PRs 155 and 157. Iteration 024 spatial archive at D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/iteration-024/D/D.1/hannover-d1-a1-stratified-equal-k20-5000m.zip corresponds by case to commit 3a8a002, released at 90f9ebc. Exact generating checkout requires producer evidence.

## Consolidated A1/A2 impact assessment

Yes means observed or required on the evidence specified. No means excluded for that scope. Potentially indicates a specific conditional dependency. Not yet verified identifies a missing comparison. Not applicable indicates no corresponding stage. Historical A1 includes the original K6 and the explicitly labeled spatial K20. A2 refers to the saved 638-edge graph. Regeneration and recalculation refer to existing products. All findings are open unless expressly closed.

| Finding ID | Severity | Affected component | Confirmed or potential defect | Current platform affected? | Historical A1 affected? | Historical A2 affected? | Current HDEO research results affected? | Additional verification required? | Artifact regeneration required? | HDEO recalculation required? | Supporting evidence | Recommended action |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| F01 | Major | Flight feasibility and graph reuse | Confirmed interval gap, potential infeasibility | Yes, replay | No | Yes, provisional horizon. No known modeled change | Potentially, if treated as operational | Yes, consumer scope and any new coverage | Potentially, if topology changes | Potentially, if used routes change | Both logs, replay and [horizon scan](phase2/horizon.json) | Keep fixed-graph scope explicit. Require a matching horizon for feasibility |
| F02 | Major | Native planner availability | Confirmed crash | Yes, Windows | No | No, discrete | Not yet verified | Yes, process lifetime | No | Not applicable | Windows exception at setup | Isolate native lifecycle |
| F03 | Moderate | Edge geometry and Pareto membership | Confirmed sensitivity, potential interpretation error | Yes, replay | No | Yes, nanometer-scale edge residuals | Potentially, if strict membership drives claims | Yes, if practical resolution matters | No, sensitivity uses existing edges | Potentially, if claims depend on ties | V2 and six replay distances | Keep exact results and request precision policy |
| F04 | Major | Candidate attractiveness, E and A1 export | Confirmed float truncation | Yes, profiled facility input | No, inspected K6, K20 and both facility D variants | No | Potentially, if copied scores reused | Yes, Yao’s applied score and flow receipts | Potentially, affected copies | Potentially, if reweighted | [Score checks](phase2/scores.json). Both facility assignments match exactly | Preserve floats and name the authoritative field. Trace reweighting first |
| F05 | Moderate | Municipal population and origin mapping | Confirmed null conversion | Yes, partial coverage | No, inspected grids | No | Potentially, other grids | Yes, incomplete shares | Potentially, missing shares | Potentially, if used as zeros | Null versus nested zero probe | Preserve missingness |
| F06 | Major | Storage and artifact integrity | Confirmed validation gap | Yes | No, inspected A1 bytes match | No, inspected A2 bytes match | Not yet verified | Yes, verify consumer copies | No, verified local copies | Not yet verified | [Rehashed payloads and receipts](phase2/receipts.json). Same-size retry probe | Verify hashes on reuse and consumer import |
| F07 | Critical | Complete route feasibility | Confirmed interval validation gap | Yes, explicit mode | No | No, logged automatic runs | Not yet verified, explicit consumers unknown | Yes, identify explicit users | Potentially, explicit runs only | Potentially, dependent results | [Both F07 regressions](phase2/horizon.json) blocked at arrival | Reject, expand or qualify undersized intervals |
| F08 | Moderate | Display and routing cache | Confirmed stale cache | Yes, preserved metadata | No, direct archive read bypasses cache | Not yet verified, included densities agree with K6 | Potentially, cached product readers only | Yes, identify actual loader and generation | Potentially, only if stale input proven | Potentially, if used | F08 probe, V2, archived layer identity | Bind cache keys to content. Verify historical readers |
| F09 | Moderate | Walking distances, ordered segments and coverage | Closed: per-path validation | Yes, prior replay | No, frozen K6 and K20 passed | No, accepted directed A1 passed | No discrepancy in verified snapshots | Unexamined derivatives | No, checked files | Closed for the validation defect | Compensating error regression and frozen readback | Reject malformed segments before allocation or publication |
| F10 | Moderate | A* objective | Confirmed tolerance counterexample | Yes, near-bound costs | Not applicable | No, V2 checked optimum | Not yet verified, official solver unknown | Yes, near ties | No | No, verified A2 runs only | Enumerated three-node graph | Confirm solver receipt and bound policy |
| F11 | Moderate | Topology, shelter and candidate reachability | Confirmed source inconsistencies, conditional physical impact | Yes, active builder. Isolated v2 partially corrected | Yes, K20. K6 conditional on reconstructed graph | Potentially, through K6 exposure only | Potentially, selected paths or reachable support | Yes, remaining floor transitions, endpoint policy and integration | Potentially, after policy review | Potentially, if relied on | [Phase 2](phase2/topology.json), [v1 recheck](f11-recheck/README.md), [v2 comparison](../experiments/iteration-027/v2/README.md) | Review unresolved endpoints and stair OD before adoption |
| F12 | Moderate | Exported scientific inputs and run lineage | Confirmed provenance gap | Yes | Yes, candidate producers only | Yes, A* digest unmatched | Not yet verified | Yes, recover producer and consumer receipts | No, recover metadata first | Not yet verified | [Source candidates and receipts](phase2/receipts.json) | Collect immutable run-to-input links |
| F13 | Moderate | H0 demand and benchmark OD flow | Confirmed scenario difference, potential misuse | Yes, comparison | Yes, K20 municipal demand differs from benchmark | Not applicable, separate K6 run | Not yet verified, selected H0 unknown | Yes, H0 manifest and applied OD | No, both internally consistent | Potentially, if scenarios conflated | [Independent demand and M4 checks](phase2/scores.json) | Compare only within a declared H0 basis |
| F14 | Moderate | Work destination classification | Confirmed predicate weakness, future inputs | Yes, truthy negative | No, source absent | No, same source | No, for this mechanism with the verified source | Potentially, other extracts | No | No | [Full PBF and feature join](phase2/office.json) | Review negative values before future imports |

## Phase 2 research impact verification

December 14, 2026 · Targeted historical readback at `9582ed8b2997c9b1bb5fbeea312e4f1a81402580`

**Research decision.** Prioritize F11 and consumer lineage before approving remediation. The historical K20 geometry has 431 paths with a source-identity or pedestrian-access discrepancy. Two additional local junction probes found shorter alternatives. These observations change the evidence for F11 while retaining its Moderate platform severity. The effect on a published objective, ranking or conclusion remains unmeasured. No automatic regeneration or HDEO recalculation is justified by these counts alone.

The [historical receipt](phase2/RECEIPT.md), [per-file hashes](phase2/receipts.json), [reproduction guide](phase2/README.md) and [original matrix](phase1/impact-matrix.md) accompany this update. The original report SHA-256 was `ab8e753edb0008d612583aeec90ffdc7822029b9b752adb0bd9221092ed9c1c7`. The updated matrix above supersedes its impact judgments. The original findings, revision, tests, evidence and original plan below are preserved. F14 is a separate Phase 2 classification check requested during the review. No HDEO repository state, D-IV decision or consumer lineage is inferred from local experiments.

### F11 recheck of the local Iteration 027 experiment

**Open, partial experimental correction.** The [independent recheck](f11-recheck/README.md) confirms the explicit denials, pedestrian direction and separate stair identities in the local experimental graph. The production A1 builder remains unchanged. Of the 431 historical K20 probes, 337 lengthened, 79 became unreachable and 15 lacked a unique eligible mapping. A further 2,757 pairs outside this list fell in different weak components. In 1,723 of those cases all directed segments of the old chain survive, but the transfers do not. Resolve the floor and landing rules before adoption. The original historical conclusions below remain the baseline.

### F11 controlled experimental v2 update

**Open, partial experimental correction.** [The v2 comparison](../experiments/iteration-027/v2/README.md) preserves the 466,011 v1 physical arcs and verifies the two stair landings and all three passage approaches. The full K20 connectivity screen found 779 newly reachable pairs when endpoint anchors were held to the v1 policy. The separate v2 endpoint policy yields 200,435 reachable, 1,217 in separate weak components, 17 direction-only disconnections, and 4,932 unmapped. The historical stair OD 109239:46576 remains disconnected with v1 anchors and lacks destination entrance evidence under the v2 policy. The production A1 builder and historical outcomes retain their prior interpretation. Review the remaining floor and entrance cases before integration.

### F11 experimental v3 stair and entrance follow-up

[V3](../experiments/iteration-027/v3/README.md) splits vertical approaches before evaluating cross-way turns and checks resolved landing floors before applying same-state compatibility. Full-graph regressions now reject the identical-floor-tag shortcut. Keeping the v2 endpoint policy reproduces its classification for all 206,601 K20 pairs. The separate entrance review retains the 4,932 previously unmapped pairs and flags 1,686 more for insufficient endpoint evidence. OD 109239:46576 remains open. Its level-2 facility has no source link to the nearby level-2 entrances, and those approaches are in components separate from the origin. The formal A1 entry point was outside the scope of this follow-up.

### F11 · Historical pedestrian topology

**Evidence boundary.** K20 stores candidate paths and ordered grid segments. Its signed edge sequences and per-feature identities come from a later reconstruction that passed the frozen segment comparison in V4. The K6 bundle lacks original node and edge sequences. For both, the original study and OSM hashes match. K6 graph counts match the companion. This supports a conditional K6 comparison, with stronger corroboration for specific paths below. The OSM extract documents mapped connectivity and tags. It cannot certify physical access or an individual's eligibility.

**Source join.** Read all 90,842 highway line ways in the study GeoPackage from the original PBF by OSM way ID. All 280,388 referenced node IDs were available. Way vertex order and coordinates agreed at the source's 1e-7 degree resolution. No mismatch was found in the selected walkability, layer, shelter and direction tags listed in [match.py](phase2/match.py). Match the 61,857 included ways against existing metric endpoints and layer keys, then identify the original node on each side of each signed traversal. This accounted for all 211,509 companion vertices and 233,953 edges. No replacement graph or candidate archive was produced.

- Of 3,175 multiway junctions involving a nonzero effective layer, 3,170 had a common OSM identity. For example, ways 26572743 and 26805269 share node 562882372 at vertex 383. A layer transition here is consistent with the source. Overall, eight companion vertices combine distinct source IDs at identical coordinates, five involving nonzero effective layers. These include step endpoints, a tunnel endpoint and overlapping spiral stairs. Merely touching one of the eight vertices (203 interior path visits counted by unique path) does not establish an artificial turn.
- Six edges have multiple source representations. In particular, edge 51988 merges steps on ways 1553635247 and 1553635249 between vertices 46641 and 46684. The source endpoints are 14135124076/14135124077 and 14135124078/14135124079, respectively. Their layer and cover attributes differ. The frozen sequence 51976 → 51988 → 52038 (11 paths) or its signed reverse (19 paths) requires a transfer between separate identities. Each adjacent pair can appear plausible in isolation. No single choice of source way realizes the whole sequence. The second overlapping stair edge 53409 has no selected K20 traversals.
- The [direct readback](phase2/crosscheck.json) matches 50,170 edge exits to 60,697 original segment rows on the 431 flagged paths, with maximum exit discrepancy 9.10e-13 m or less and matching shelter at each exit. All 30 K20 uncertain segments and all four K6 uncertain segments occur in cell `population150:39:30` at length 2.4214778869027795 m, the length of edge 51988. This is strong independent corroboration of that merge. It does not uniquely reconstruct every K6 edge.
- Seven of 27 mapped `foot=no` vertices have through traffic. Vertex 149297, OSM 4825656515, connects edges 166741 and 166800 on 213 such paths. Another 39 paths have a denied vertex as an endpoint and are excluded from the through count. Way 778922926 has `oneway:foot=yes`. Its reversed edges are −64207, −64405 and −64453. Ordinary motor-vehicle direction tags were not interpreted as pedestrian prohibitions.

| K20 source discrepancy | Paths | Origins | Destinations | Origin population | Municipal M4 path trips/day | D.3 regional path trips/day |
|---|---:|---:|---:|---:|---:|---:|
| Through a node tagged foot=no | 370 | 235 | 192 | 16,507.07 | 1,055.52 | 861.62 |
| Reverse pedestrian one-way | 31 | 31 | 2 | 3,012.29 | 71.17 | 57.94 |
| No consistent OSM stair sequence | 30 | 19 | 16 | 1,884.01 | 140.64 | 114.49 |
| Unique union | 431 | 284 | 210 | 21,314.80 | 1,267.34 | 1,034.06 |

The union is 0.209% of 206,601 K20 paths. Population and the corresponding 17,337.39 municipal trips/day cover entire distinct origins. The last two columns sum assigned flow on those specific OD records. They measure existing support, not lost trips, demand attributable to a defect or changes to density. Reweighting, candidate replacement and network changes could also affect other paths. [Path events](phase2/path_events.csv) identify each path and signed edges. [Topology details](phase2/topology.json) include OSM mappings, counts, per-class path-set digests, individual K6 IDs and targeted distances.

**Independent distance probes.** A heap search on frozen edge incidences reproduced each sampled baseline within 1e-7 m. Apply one diagnostic condition at a time. On 10009:12912, excluding transit through denied nodes raises 1,151.904 m to 1,219.432 m. Three reverse one-way samples lose connectivity. For 109239:46576, retaining original node identity through coincident edges raises 4,780.957 m to 4,792.377 m. The two other staircase samples also lengthen by 11.4204 m. These are local sensitivities, with no change made to production rules.

**Split junctions.** The reverse comparison found 285 OSM nodes split across multiple companion vertices. Of these, 207 have a single effective source level across the incident ways. The platform forces endpoints to layer zero while retaining interior layers. The 8,420 paths traversing a split vertex are a screening set. They do not measure lost connections. Two matching-level tunnel cases were tested by allowing one hypothetical zero-distance transfer at the same OSM ID, with each approach limited to 1,500 m.

| OSM node | Companion vertices | Existing distance between vertices | Shorter K20 / K6 paths found | K20 origins / destinations | K20 population | Municipal / regional path trips per day |
|---|---|---:|---:|---:|---:|---:|
| 26882835, building passages | 129908 and 129909 | 48.341 m | 19 / 4 | 18 / 19 | 2,414.36 | 129.13 / 105.12 |
| 267283338, layer −1 footways | 61320 and 61321 | 176.386 m | 2 / 1 | 2 / 2 | 288.67 | 13.90 / 11.32 |

At the second junction, both source ways 24586851 and 437726103 identify the same level −1 tunnel node. K6 path 60217:60848 falls from 107.891 m to 68.496 m in this sensitivity. The table gives lower bounds for the two local probes. No such transfer is assumed for all 285 IDs. Private, customer, permit, conditional, `foot=destination`, `foot=use_sidepath`, conveying direction, barrier exceptions and alternate snapping require a declared access model. Their separate counts in the JSON overlap. They are excluded from the direct discrepancy total. Turn relations and field conditions were outside this source comparison.

**K6 and A2.** For K6, screen the 61,260 frozen OD lengths using bounded distances to the specific 27 denied vertices, three reversed edges and eight merged vertices. Independently search only the 42 flagged pairs. All baseline distances matched. With source consistency imposed separately, 24 denied-node paths changed (17 longer and seven unreachable), six reverse paths became unreachable, and four of 12 merge candidates lengthened. The other eight merge candidates retained their lengths. These 34 sensitive paths cover 19 origins, 25 destinations and 522.095061 recorded trips/day. The population proxy is 2,122.30 from K20 allocations at those origin IDs. K6 has no equivalent origin table. The five additional split sensitivities above were evaluated separately.

Three shared K6/K20 IDs, 10231:9590, 132805:126919 and 132805:129722, matched across all 103 ordered segments within 1e-8 m. Their 36.648736 K6 trips/day are included in the 34-path result. None of those 34 paths' 47 distinct outdoor cells, or the uncertain staircase cell, intersect a retained A2 edge by cell ID. This excludes direct overlap of those observed cells only. A changed route, a reallocated origin, new coverage or a different E product can affect other cells. The static graph objective in V2 still reconciles for the original densities.

### F01 and F07 · Fixed optimization and flight feasibility

The [horizon record](phase2/horizon.json) binds the graph scenario to both logged provisional intervals, independent elapsed-time arithmetic, the final assessments and the saved replay. All rows start at 11:30:00 on October 7, 2026 in Berlin (+02:00), at 30 m/s.

| Evidence | Seconds from departure | Extension beyond graph | What was verified |
|---|---:|---:|---|
| A2 graph, ending 11:37:13.788316 | 433.788316 | 0 | Search interval only |
| Each original A* and Dijkstra solution | 627.245461 | 193.457145 s of travel | Both selected geometries rechecked through 11:40:27.245462, rounded upward by less than 1 µs |
| Six recorded alternatives | 485.824105 | 52.035789 s | Fixed graph and E2 scoring only |
| 14,600 m budget | 486.666667 | 52.878351 s | Full budget horizon would extend through 11:38:06.666667 |

For fixed study data, geometry, AGL, buffers, building assumptions, terrain and vertical datum policy, static intersections and vertical comparisons are invariant to the end-time change. Departure and speed determine arrival. The static exposure objective uses the departure window. Traversal-time scoring uses elapsed time and E windows. Exposure coverage and constraint eligibility are separate checks. In core/restrictions.py, reviewed notice overlap uses the full interval, and conditional evidence must cover the flight and applicable phase. An expiring authorization can lose effect. In core/regional.py, coverage age, temporary data and the mode's treatment of unresolved decisions also matter.

All 31 DIPUL responses and 324 features were read from checksum-verified pages. No non-null schedule or validity field appeared. The saved scenario contains no zone assessments. Both reports record zero reviewed notices, zero temporary features, zero prohibitions, zero conditional allowances and 324 unresolved decisions. For the same departure and frozen research assumptions, no modeled state change was identified through the longer of the budget and the original arrivals. This follows from the actual inputs and time branches. No new edge-by-edge operational assessment was performed. The logs' research-mode state `permitted` does not establish authorization. Temporary and NOTAM completeness remain unverified. A different departure, evidence set or operating policy requires its own assessment.

**F07 regression evidence.** [horizon.py](phase2/horizon.py) exercises a prohibition beginning at second 12 and a conditional allowance expiring at second 12. Both 10 s explicit checks returned success with independent validation on a 432.842712 m detour. The complete 14.428091 s recheck blocked both. Automatic mode blocked both on expansion and returned no successful route. The historical runs used automatic mode. A future regression should require rejection, a successful full-interval check, or an explicit interval-only status that cannot be mistaken for full-flight success. Retain the automatic negative controls. The present script records the observed defect without altering the solver.

### F04 · Applied scores versus exported scores

[Independent score verification](phase2/scores.json) distinguishes the two facility representations from the count-based baseline. All 18,791 scored feature contributions equal recorded quantity times rate. Three excluded duplicates are outside that calculation. Destination sums from features and type subtotals agree within 2.28e-13. Of 12,728 positive facility scores, 4,915 are fractional. They appear in 79,059 path rows with a minimum score of 0.85. Physical calibration and fallback rates remain scenario assumptions.

| Stage | Score used for probabilities | Stored score and flow | Verified consequence |
|---|---|---|---|
| K6 combined | Historical count model | Flow present, no score column | No fractional score export mechanism in this file |
| K20 spatial 9a550b20 | No assignment yet | Original purpose counts, no OD flows | All scores match feature purpose counts |
| Full scenario a9796710 → facility A1 57bba37e | No assignment yet | Embedded float64 on every path | Exact destination score join |
| K20 plus separate override → D2 ce579321 | Full floating-point destination_scores table | Path column intentionally retains original integer counts. Trips use the override | Count field is a legacy field. It is not a truncated facility value |
| Facility A1 → D0 9cc67415 | Embedded float64 | Same float and assigned trips | All probabilities and flows exactly equal the separate override branch |
| Count D0, legacy and both M4 bundles | Count × model-specific distance factor | Integer count plus assigned trips | Independent normalization matched within 2.78e-16 |
| Profiled B2 E0/E1/E2 | No new OD weighting | All three use count M4 8f032fde. Copied scores and trips match by ID | Profiled allocation uses assigned trips and path length. No observed truncation |
| Unprofiled E-D0 and E-M4 | Primary uses assigned trips | No copied path table | D0 alternate decay can reuse D scores, preferring the separate override table |
| Local compatibility exporter | No weighting | Rewrites integer paths and copies exposure and segments | Conditional loss for float input. No facility-derived instance demonstrated |
| Historical D.3 benchmark | Original K20 count × distance to power −1.297 | Count values in a floating column and regional H0 flows | No facility-score dependency observed |

For both facility D0 assignments, normalize score × (distance + 500)⁻² within origin and multiply by the recorded origin trips. Maximum independent errors were 2.23e-16 in probability and 4.27e-14 trips/day. The historical facility D2 count field must never be treated as its applied score. An in-memory conversion of the actual inline D0 scores through the two integer field types would change 79,059 rows across 10,458 origins, including 794 zeros across 760 origins. This is a counterfactual schema check. No facility E archive was generated.

The profiled branch groups existing trips before serialization. The compatibility exporter does not recalculate density. Standalone D0 sensitivity does reuse scores upstream of packaging. No inspected OD flow or density calculation was shown to consume truncated values. This conclusion concerns F04 alone. Independent evidence is still required for any later reweighting, especially O.5.2 and O.5.4a. No mapping from local variants to those research stages has been assumed.

### F14 · Moderate · Negative office values in the work predicate

**Resolution.** F14 is closed for prospective destination classification. The verified Hannover purpose sets matched before and after the correction. [Iteration 029 verification](../iteration/iteration-029/outcome.md#f14--negative-osm-office-tags)


The historical `destination_purposes` predicate at 3a8a002 and the inspected implementation in core/pedestrian_exposure.py accept any truthy office value after the access exclusion. With only `office=no`, the synthetic classification returns work. Removing the tag returns no category. An eligible building or land-use tag can independently justify work. The probe tests the office-only case.

[Independent PBF readback](phase2/office.json) scanned the original extract, including supplemental features outside the primary GeoPackage filter. The full regional file contains 13,074 nodes, 2,671 ways and 62 relations with an office key. Zero values matched `no`, `false`, `0`, `none` or `off` after trimming and case folding. The study GeoPackage contained 183 office-tagged records and zero such negatives.

All 19,840 companion feature identities joined to original source tags. Of these, 1,920 had an office tag and 6,739 had work among their purposes. The independent work predicate reproduced all classifications. No negative tag independently added work, reached a selected destination, changed a destination score or affected a candidate path. All 12,728 selected node scores and purpose unions matched the 206,601 K20 rows. The 18,794 full-scenario feature records contained no negative office tag. K6 names the same OSM inputs. This excludes the tested negative-value mechanism for those inputs. Other interpretations of office activity and unexamined inputs remain outside the check. The Moderate rating is a new platform assessment for future inputs. No D-IV decision or classification rule changed.

### F06, F08, F12 and F13 · Integrity and consumer attribution

The [receipt](phase2/RECEIPT.md) identifies source materials, archives, geometry, facility configurations and provenance limits. All available listed payloads checked against their manifests. Both original SQLite run references matched the K6 and A2 manifest bytes. The local D.3 copy contains only its manifest and OD file. The other nine listed files and the original cross-regional H0 manifest are unavailable in that copy. No failed hash comparison was masked by a size-only check.

The A2 product key matches K6. All 3,673 included non-null pieces exactly match K6 density at 10–13. The historical metadata key records 7,602,292 bytes. The current display JSON has 7,602,727 bytes and cannot identify the original cache contents. A2 sampling shows no mismatch on the included pieces. Saved-graph E2 replay reads the exposure bundle via `load_exposure` instead of the display cache. No equivalent claim is made for unknown consumers.

The local benchmark references the exact K20 ZIP and embedded manifest. At equal count-based M4 probabilities, the municipal total is 533,175.035847 trips/day with 516,728.861376 assigned. The regional H0 benchmark has 445,017.119895 with 431,341.040126 assigned. Its observed OD flows match independent regional allocation within 7.11e-14 trips/day. This is an input scenario distinction. The benchmark cannot establish the demand used for current HDEO research.

### Researcher assessment and remediation proposal

| Priority | Decision or follow-up | Approval threshold |
|---|---|---|
| P0 · F01/F07 | Preserve the fixed-graph interpretation. Require start-to-arrival coverage for flight claims and start-to-budget for full-graph eligibility claims. Add the two regression cases to implementation tests | Approve platform changes separately. Review missing operational coverage only if a feasibility claim is intended |
| P1 · F11 | Review the two stair sequences, explicit pedestrian access and direction policy, and shared-level tunnel splits with the researcher. Compare affected OD support against the actual consumed files | Approve a bounded sensitivity on identified cases first. Consider wider reselection only if the accepted topology changes reachable candidates or reported metrics |
| P1 · F06/F08/F12/F13 | Establish the exact consumer linkage below. Verify full byte hashes at import and reuse, and key caches by content | Request consumer receipts first. Investigate stale generations or H0 differences only where a real run depends on them |
| P1 · F04/F05/F09 | Preserve floating scores and missing shares, label authoritative score fields, and check individual path segments | Require a downstream reweighting or field mismatch before proposing replacement derivatives |
| P1 · F02 | Isolate native planner lifetime and diagnose repeated initialization | Operational reliability work. No dependency in the discrete A2 evidence |
| P2 · F03/F10/F14 | Keep strict Pareto membership and separately disclose practical resolution. Confirm the solver and bound policy. Test negative office tags with and without independent work evidence | Seek a scientific decision before changing precision or classification. No historical correction for F14 |

**Minimum receipts requested from Yao.** Supply the following for each result under review, including the relevant D-IV, O.5.2 and O.5.4a cases where applicable.

1. Result ID, output hash, run manifest, producing revision and local patch or notebook digest. Identify the actual loader, solver, dominance rule and numerical precision.
2. Consumed A1 ZIP and internal manifest SHA-256, path, segment and geometry hashes, and any filtered candidate or signed-path mapping. Record whether the paths were retained or rebuilt.
3. Applied count or facility score source and hash, path or override column, transformation or reweighting steps, H0 manifest and basis, origin totals, applied OD table hash, E profile, density table hash and cache generation if used.
4. A2 version, manifest and edge hashes, derived cost or feasibility mask, departure, speed, budget, weight and time conventions. State whether the claim is fixed-graph optimization or operational feasibility and attach any later assessment if relied on.

No software, scientific configuration, frozen artifact or HDEO result was changed. No complete graph, candidate archive or experiment was regenerated.

## Evidence log

Backend module paths are relative to backend/src/uas_planner. Frontend component paths are relative to frontend/src. Line numbers refer to the inspected working tree. V sections report verification results. F sections report findings, all open pending review.

### F01 · Major · Missing validation · Saved-graph horizon

core/routing.py:238–249 plan_route captures the actual search graph, storage/logbook.py:136–160 RouteCapture.flight_graphs retains it, and storage/flight_artifacts.py:95–154 record_graph writes feasible flags and search assumptions. core/flight_interval.py:125–149 automatic_route expands the interval and checks the chosen geometry. acquisition/arrival_aware_replay.py:38–77,107–131 solve_saved_graph accepts a new departure, speed and budget on the saved topology. Its completeness flag describes search exhaustion. It checks signatures, dimensions of the request and coverage but gives no indication of the interval mismatch. A fixed-graph comparison is defined. Any interpretation as a newly constraint-checked mission requires a matching assessment.

Read the graph scenario and constraints, then join route_runs, route_evidence and route_artifacts by run_id in data/.logbuch/route-plans.sqlite3 read-only. For b90a7700b7a4488c810b85b6eb588702 (Dijkstra, code digest f3619c59a28764b4bbfbd9f10997f9d6e964838ab8b4c73dc84071960d4926d2) and fe1fed2d988c44cea1ca016d02a3e4be (A*, 206964263fd7202a9009bea44ee6e636a42678c23ac60e31370c42708e0bae91), departure was 2026-10-07 11:30:00 +02:00, graph end 11:37:13.788316. Each 18,817.36383978 m route at 30 m/s took 627.245461 s. Both logs explicitly recheck through 11:40:27.245462 with state permitted. The graph interval is short by 193.457146 s for those trips. It establishes no corresponding extension for arbitrary alternative edges.

D:/Aostfalia/tmp/iteration-026-verify/arrival-14600-monotone.json names the same graph, departure and speed. Budget / speed = 486.666667 s. Its six routes near 14,574.723 m take 485.8241 s. solve_saved_graph:110 passes MissionContract(True, True, True) to legacy/yao_o/monotone_arrival_aware.py:41–131 applicability, attesting fixed constraints for the research comparison. The exposure gate covers the budget, while graph feasibility beyond 433.788316 s is unverified. No changed restriction or infeasible historical route has been demonstrated. For a feasibility claim, check the full departure-to-budget interval or revalidate each alternative and explicitly flag scope. Test a restriction becoming active only in the extension. Rebuild only if affected eligibility changes or the study requires a full-horizon graph.

### F02 · Major · Confirmed implementation failure · Native ABIT*

**Resolution.** F02 is closed for production process containment and the reproduced Windows console logging failure. The implementation and verification are recorded in [Iteration 029](../iteration/iteration-029/outcome.md#f02-abit-process-isolation-and-windows-diagnosis).


The aggregate Windows suite terminated with 0xc0000008 at core/abitstar.py:177 (initialize, simple_setup.setup), called by run:284, plan_abitstar:341, core/regional_routing.py:468 and core/flight_interval.py:111. A native failure can end the host before normal error handling or log completion. Expected a result or structured failure. See the exact aggregate command below. HANDOFF.md:16–20 independently describes repeated native failures. Process isolation tests the individual cases. Underlying library versus wrapper ownership remains unresolved. Reproduce in a disposable process with repeated setup and teardown before trusting persistent native workers. A2 here uses discrete search.

### V1 · A1 readback and demand reconciliation

Read-only verification with PyArrow, pandas and Shapely. Read the original directory and the spatial ZIP directly in memory. All nine Parquet file SHA-256 values match their respective manifests. K20 ZIP SHA-256 633f95bb834cb0fbd522a99f8fe91afb1ea904be6abafd6b1ebb1527d92252c5 and version 9a550b20b3b60a0d5607d0f625e7504ab70e2598b945863d1a960eb30633d262 match the geometry companion receipt. H0 factor 1, equal 1,250 m bands, five slots each, seed 42. Each grid has 18,574 unique IDs, all valid WKB polygons, no null populations, matching stored areas and 666,834.574434 residents.

| Check | K6 combined | K20 spatial |
|---|---:|---:|
| Unique path IDs, no duplicate OD | 61,260 | 206,601 |
| Min to max distance in meters | 0.575224 to 2,499.672352 | 1.278429 to 4,999.966396 |
| Maximum candidates | 6 | 20 |
| Ordered segments checked | 1,066,562 | 25,269,432 |
| Outdoor / covered / uncertain | 1,062,757 / 3,801 / 4 | 25,140,196 / 129,206 / 30 |
| Max absolute endpoint error in meters | 2.28e-13 or less | 9.10e-13 or less |

Stream in 200,000-row batches, retaining previous ID, exit, and order. Require contiguous unique groups, exact path set, start at zero, unit order increments, positive lengths, valid cell keys and null cell iff outside. Compare successive exits to entries and exit minus entry to length, then last exit to path length. All errors under 1e-12 m. This checks exported continuity, not original OSM topology. Both copies of 899:943 measure 98.33301115127733 m with leisure purpose. K6 starts with 16.84497698882438 m outside, outdoor, null cell, and assigns 0.07438228028933 trips/day to the path. K20 records attractiveness 1. See core/pedestrian_exposure.py:277–326 and acquisition/pedestrian_artifacts.py:83–91 for reconstruction and numbering. Original K6 has five tables and lacks the later origin table and attractiveness field.

K6 trips/day sum to 516,571.503114 assigned plus 16,603.532733 unassigned against 533,175.035847 total. Of 130,018 distinct cell-window rows, 122,017 have known density including 40,320 zeros, 8,001 unresolved have null density. K20 shares have unique cell/municipality pairs, one non-null origin at most per cell, up to four cells per origin, maximum cell population residual 2.85e-14 people or less. All path origins exist. Minimum attractiveness 1, none null. Of 533,175.035847 trips/day, 2,662.244626 have null origin and another 13,783.929845 attach to an origin with no path. This agrees with diagnostics. The latter are assigned to a node by contract (acquisition/pedestrian_artifacts.py:237), and must be excluded from routable totals. No historical dropped demand demonstrated.

### V2 · A2 readback and independent objective

All three A2 table hashes match. Unique IDs, 242 nodes, one start and one end, 638 distinct undirected edges, one connected component among edge endpoints. Match EPSG:4326 WKB endpoints to EPSG:25832 nodes using always-XY projection, then compare Euclidean lengths. Maximum endpoint and length errors 1.87e-9 and 2.80e-9 m or less. For 5,127 intersections, retain in_search_graph for the edge join. Excluded intersections include 359 unresolved rows. Included edges have 3,673 known pieces and 112 outside totaling 1.95e-8 m or less. All included IDs match, order exact, contiguity and length residuals under 3.30e-10 m. Every included non-null cell density matches K6 at 10–13 exactly.

Compute E = sum(known piece meters × density)/100, J = 0.1 L + 0.9 E. Outside residuals are separately counted. Maximum edge objective error 1.74e-9 m or less. A NetworkX Bellman–Ford reference on those costs gives 4,743.76752216911 m. Both logged 34-edge sequences sum to L = 18,817.363839780865 m and E = 3,180.034597990026 m and match that reference within 1e-5 m. This supports optimality for that static graph and objective only. The first exported edge 0:0 to 0:1 has L = 500 m and J = 80.37377488136727 m. storage/flight_artifacts.py:87–133 writes the endpoints and ordered pieces. The original schema predates nominal duration and energy.

### F03 · Moderate · Numerical sensitivity · Arrival-aware Pareto membership

acquisition/arrival_aware_replay.py:73–93 solve_saved_graph converts projected floating offsets into exact rational differences. The telescoping safeguard avoids further piece summation drift. Exact comparisons retain tiny spatial differences. Read the six routes in F01 and sum the corresponding undirected A2 lengths with math.fsum. The same six values span 14574.72315265957 to 14574.723152661545 m, less than the measured geometry residual scale in V2. Exposure falls from 559321.97 to 458881.64 people·m/km². At a diagnostic 1 µm distance resolution all six tie and only the lowest exposure survives among these six. This is a sensitivity check, not an approved change to exact dominance. Report precision and verify physical distinguishability before interpreting front size. Historical geometry agrees with the stored lengths at ordinary metric precision.

### V3 · Acquisition, identity and population

The Hannover study saved 2026-10-05T18:37:07.909789Z identifies Geofabrik niedersachsen-261003.osm.pbf, GDAL 3.12.4, 326,334 features, zero reported duplicate layer representations, empty source base timestamps, DIPUL WFS 2.0.0, and GHSL R2023A V1.0 E2020 R3_C19. Verify SHA-256 for each study.files path (70/70), terrain.tiles path (120/120), VG250 Hannover 2025-01-01 GML and MiD 2023 SAE November 2025 workbook against K6 receipts (2/2). Both logbook runs also match both manifest hashes. These checks establish local snapshot identity only. No live publisher refresh, NOTAM completeness, legal authorization or external demographic calibration was assessed.

acquisition/study.py:150–233 keys requests, checks cached bytes and records reuse. Overpass remarks block incomplete saves. Lines 385–440 prefer one representation per type/ID. Lines 467–541 and core/geodata.py:72–105 check pagination counts, IDs, polygon validity and WGS84 bounds. Whole intersecting OSM features may extend beyond the study. study.py:565–605 crops native cells with outward rounding and rejects invalid unmasked data. Local float64 ESRI:54009 crop is 323 × 135 at 100 m, origin (709700,6127700), NoData −200, observed range 0–258.642303. core/population_costs.py:58–165 uses native area / 10,000 and densified 25 m transformations for 150 and 250 m targets. acquisition/pedestrian_inputs.py:107–273 checks administrative union gaps and overlaps (0.1 m²), splits counts in the native plane, rescales within relative 1e-5 or absolute 0.005 people, then applies municipal rates before cell aggregation. Uniform within-pixel support, rate transferability and representative-day assumptions remain model choices.

A three-pixel reference [80, 0, −200] on a 100 m lattice gave 20 and 60 people on x intervals [0,25] and [25,200] at full height, known zero on [100,200], and null total with 40 observed, 10,000 m² missing and 5,000 m² outside on [50,350]. Scalar and vectorized paths agreed exactly. In core/mid_profiles.py:102–118 a uniform departure on [0,10] with duration 5 overlaps [10,15] by a triangle of area 12.5 divided by 10, matching 1.25 minutes.

### F04 · Major · Confirmed implementation defect · Fractional destination scores

acquisition/pedestrian_candidate_paths.py:291–334,418–483 (rescore_candidates and weight_candidates) supports float64 facility scores. acquisition/pedestrian_exposure.py:57–60,284–296,414–448 (_PACKAGE_SCHEMAS, _package_exposure and save_exposure) passes profiled paths through the integer PATHS schema from acquisition/pedestrian_artifacts.py:10–19. storage/artifacts.py:35–46 converts Python values using that schema. A round trip through write_rows with the package path schema mapped 0.75 and 12.875 to 0 and 12. Expected exact float64 preservation or rejection. The reloaded integer schema passes load_exposure:470–507. The untracked exporter repeats the integer choice at pedestrian_a1_export.py:54–68. The defect affects copied scores. E computes from previously assigned trips, so a change to density cannot be inferred. Reusing the copied scores could alter probabilities or trigger a positivity failure.

In the local iteration-026-verify facility-D0 assignment 9cc6741…, 79,059 of 206,601 rows are fractional, minimum 0.85. The three B2 E bundles examined reference integer M4 assignment 8f032fd…, not this branch. Preserve type across D, E, reader and compatibility export or carry a separate scored table with an explicit reference. Compare by path ID before any replacement.

### F05 · Moderate · Confirmed missing-value substitution · Partial population

**Resolution.** F05 is closed for municipal population export. All three writers preserve unknown shares as null and measured zero shares as zero. The Hannover readback found no affected records in the inspected products. [Iteration 029 verification](../iteration/iteration-029/outcome.md#f05--preserve-unknown-municipal-population-in-parquet-exports)


acquisition/pedestrian_inputs.py:250–267 estimate_departures emits null for unsupported shares. acquisition/pedestrian_candidate_paths.py:109–125 spatial_cells, acquisition/pedestrian_artifacts.py:161–180 finish_bundle and local pedestrian_a1_export.py:28–41 export_a1_tables change this to 0.0 in municipality_allocations. A single missing 10 m² share with ghsl_coverage produced nested zero but null allocated_population via walking_origin_rows:101–113. Cell-level unresolved flags remain. Consumers aggregating the nested field can mistake unknown for measured absence. Preserve nullable shares or add explicit share status in a compatibility table. Both examined grids have complete population, so no affected missing cell was observed.

### F06 · Major · Missing validation · Artifact references and retries

storage/artifacts.py:66–86 publish_bundle accepts an existing version on matching manifest bytes. bundle_reference:89–112 checks the manifest signature, paths and sizes. A temporary bundle with a one-byte substitution at constant size still returned a reference. Republishing the pristine file returned the same version and left the altered payload in place. Expected checksum rejection before claiming reuse. storage/logbook.py:148–160 can mark that reference ready. Full readers such as load_assignment and load_exposure separately hash files, limiting exposure. Verify every listed payload on reuse or before ready, test simultaneous publication and interrupted writers. V1 and V2 excluded this specific corruption in the inspected bundles.

### V4 · Historical paths, topology, selection and scores

The original GHSL ZIP's raster window (column 7507, row 8723, 323 × 135) matched the local crop value for value with matching NoData mask mode. The local geometry companion at D:/Aostfalia/outputs/hannover-a1-k20-s50-seed42-geometry cites reconstruction revision 64159f511da4e75863d23cffac1999963b867b9b. Its listed checksums matched. It is secondary evidence constructed from the frozen selection. git diff 3a8a002 HEAD shows that the older snap function separately checked returned distance, while the current helper uses the tree cutoff.

- Of 18,574 cells, 15,768 snapped and 2,806 exceeded 150 m. All frozen origin IDs, including nulls, match the companion and all allocation rows. Of 19,840 facilities, 19,771 snapped and 69 exceeded the limit. Recomputed Euclidean distances and cutoff decisions agreed for all rows. Brute-force minima over surface nodes for every 500th row agreed within 1e-7 m. A current STRtree query on both coordinate sets returned no distances above 150. A midpoint tie chose the lower sorted node, 150 m was accepted and 150.001 m rejected. Connectors are excluded from network lengths. Stable joins require the same sorted surface-node universe.
- For every K20 path, take absolute edge IDs for lookup, reverse negative edges, verify adjacency, surface endpoint IDs, cumulative differences and independently reduced length. Among 206,601 paths none were missing, with maximum error 9.10e-12 m or less. All 233,953 unique edge WKB lengths agree within 1.14e-13 m. There were 2,161 edge-connected components and two uncertain edges. Bidirectional Dijkstra independently matched path rows 0, 40960, 81920, 122880, 163840 and 204800 within 1e-7 m, including 899:943 and 4752:36066 (3,941.095905 m).
- The sum of purpose counts grouped by accepted destination matched every K20 path score. core/pedestrian_candidates.py:21–141 uses strict relaxation, inclusive radius, upper-band ownership of internal boundaries, rotating largest-remainder quotas, and origin-specific seeded draws without replacement. A 100 m chain gave nearest distances 100 and 200 at inclusive cutoff 200, stratified K4 returned 100–400, and K6 with capacities [1,0,10,10] gave [1,0,3,2]. Sampling reproducibility is conditional on graph, node representation and runtime. Full candidate reselection was outside the lightweight checks.
- For all K20 OD keys in the two local M4, D0, legacy and facility-D0 assignments, normalize attractiveness × distance^−1.297 or attractiveness × (distance + 500)^−2 within origin. Multiply by aggregate K20 origin demand. Maximum probability error 2.78e-16 or less, trip error 5.69e-14 per day or less, zero path-length delta. Total 516,728.861376 assigned trips/day. The independent computation takes facility scores as inputs. acquisition/pedestrian_attractiveness.py:370–449 rechecks legacy nodes and purpose parity, with polygon, name and containing-building links. pedestrian_attractiveness_full.py:12–60,70–193 uses positive rates, ordered rules, quantity proxies and defaults. Occupied areas, duplicate identity and empirical arrivals remain uncertain. CLI weighting defaults to M4 (cli.py:104), Python to D0 (pedestrian_candidate_paths.py:409). Custom function configuration selects the effective model. Pin the recorded function, exponent and units for comparisons.
- K6 sum of density × area × window minutes / 1e6 matched outdoor person-minutes for every window within 2.33e-10. Ledger components matched each budget within 4.66e-10 person-minutes. A straight 4 m segment from (−1,1) to (3,1) along adjacent unit squares with one common edge gave four successive 1 m intervals, outside, first owner, next owner, outside. Reversing endpoints reversed owners. Segment tests do not establish original feature correctness.

### F07 · Critical · Missing validation · Explicit duration can under-cover a successful flight

core/regional.py:47–77 validate_scenario validates ordered timestamps and speed. core/regional_routing.py:580–590,645–705,726–781 (RegionalPlanner.plan and plan_regional_route) sets independent validation and computes cruise time without comparing it to the explicit interval. api/app.py:349–425 regional_route passes through a request omitting duration_mode to that explicit default. Reuse backend/tests/test_flight_interval.py:114–133 notice and automatic fixture with the same conservative model. Set explicit end to 10:00:10 +02:00, departure 10:00:00 and notice start 10:00:12. A 432.842712474619 m synthetic route at 30 m/s returned success and independent_validation true. The same geometry was blocked after expanding assessment through the calculated 10:00:14.428091 arrival. Automatic mode expanded, blocked the candidate and ended invalid_endpoint. The browser requests automatic mode. The original two recorded runs did too.

Iteration 013 plan lines 392–411 explicitly preserves fixed historical scenarios. The defect is the absence of a full-flight validity distinction when the assessment is shorter than traversal. Preserve historical reproduction with an explicit scope result. Require matching validity before reporting complete feasibility. Test before, at and after interval end for both modes. No historical infeasible flight has been established.

### F08 · Moderate · Confirmed implementation defect · Pedestrian snapshot cache

**Resolution.** F08 is closed for active snapshot cache freshness and shared layer identity. See the [replacement regression and historical scope](../iteration/iteration-029/outcome.md#f08--content-identity-for-active-pedestrian-exposure-snapshots).


acquisition/pedestrian.py:281–311 read_pedestrian_product keys _load_product on path, modification nanoseconds and size. In a temporary root write a matching study and product with display_max_people 1, read once, atomically replace with 2, restore original mtime with os.utime and read again. Disk held 2, the process returned 1 with unchanged identity. Model and study checks pass on the cached object. A same-size restore preserving timestamps can serve stale map and routing data (core/pedestrian_routing.py:70–88). Use a content-bound generation key or validate replacement identity. No stale historical request demonstrated.

### F09 · Moderate · Missing validation · Compensating segment errors

**Resolution.** F09 is closed for the compensating segment error validation defect.
Walking segment writers, weighted D publication, baseline and profiled E replay,
and A1 compatibility export apply the shared per-path checks. The audited K6, K20
and accepted directed A1 tables passed read-only verification.
[Implementation and evidence](../iteration/iteration-029/outcome.md#f09--validate-walking-segment-lengths-and-continuity-per-path).

acquisition/pedestrian_artifacts.py:83–91 checked_segments checks entries and final exit. acquisition/pedestrian_candidate_paths.py:220–253 and pedestrian_assignment.py:317–344 verify signatures, schemas and payload hashes. acquisition/pedestrian_exposure.py:121–169 _replay_spatial trusts segment_length_m and checks aggregate budget. Supply two 10 m paths with ten trips each and one outdoor piece each in distinct known cells. Give lengths 15 and 5. Expected rejection or 10 and 10. Replay returned 15 and 5 and accepted the 20-trip total. Content signatures protect transmitted bytes, not a producer's arithmetic. Validate positive lengths, exit minus entry, unique contiguous groups and per-path totals at import. V1 excludes this case for the two inspected A1 tables.

### F10 · Moderate · Numerical defect · Heuristic tolerance

**Resolution.** F10 is closed for the discrete A* tolerance defect. A* falls back to a zero heuristic when an accepted edge undercuts its geometric bound. See the [regression and frozen Hannover graph comparison](../iteration/iteration-029/outcome.md#f10--a-fallback-for-accepted-edges-below-the-heuristic-bound).


core/flight_solve.py:51–108 search_graph accepts a cost up to 1e-6 below its distance bound, then uses the unadjusted bound and terminates on first goal pop. For collinear s,m,t at x = 0,1,2 with scale 1, direct cost 2 and unit leg costs 1.0000002 and 0.9999995, enumeration yields 1.9999997. Dijkstra agreed. A* returned 2. For ordinary costs 5 direct and 1 + 2 via m both returned 3. Exact lower bounds make the Euclidean heuristic admissible by triangle inequality. Fall back to zero or a proven scale on tolerated violations. This counterexample uses synthetic input accepted by the graph function. The V2 reference excludes a material optimum discrepancy on that historical run.

### F11 · Moderate · Scientific modeling assumption · Pedestrian connectivity

core/pedestrian_exposure.py:45–69,104–132 (is_walkable, shelter_state and walking_graph) uses undirected coordinate adjacency, recognizes selected access, sidewalk and shelter tags, assigns interior levels but forces every endpoint to surface level. Two 10 m two-vertex footways with coincident ends, layer +1 bridge and −1 tunnel, produced a connected 20 m path. Distinct OSM node identities and foot direction restrictions cannot be reconstructed from these keys. Shared endpoints can also be legitimate ramps. Duplicate endpoint pairs collapse, with conflicting shelter marked uncertain. No interior connection is inserted at an unvertexed crossing. Check a sample against original way/node references, especially split structures and one-way foot tags, before judging actual false connections. V4 supports internal consistency only.

### V5 · Solver and integration checks

- Recomputing ten municipal rates from the SAE workbook as trips × walking percentage / 100 and multiplying by every spatial K20 share reproduced all 19,511 row demands exactly, including 924 cells split across municipalities. No missing rate. Meeting a ledger identity does not validate survey estimates.
- Flight graphs use clipped metric cell representative points, neighbor pairs, orthogonal support for diagonals and checked connectors. core/flight_graph.py:63–166 and core/flight_exposure.py:17–34 retain permitted motions and exclude unresolved scores. core/regional.py:247–379,734–905 uses terrain window extrema, study coverage, building clearance and zone decisions. core/restrictions.py:202–370 distinguishes source datum, engineering NHN offset bounds, compatible MSL and AGL limits, reviewed time intervals and conditional evidence. Temporary coverage remains unresolved in strict mode. Conservative exclusions and research assumptions are policy choices. Vertical and speed limits are 100–120 m AGL and 25–35 m/s in the regional scenario. Nominal energy = W × seconds / 3600. A battery budget is not enforced by O0.
- Distance search uses meters. Fused paper risk combines three OSM classes at 0.15 each, population 0.45 and distance 0.10. The optional 250 m population objective adds a nonnegative weighted class integral to distance. O0 uses nonnegative raw weights with at least one positive and static departure density, including at a window crossing. Flight scoring uses the larger known density once on overlaps. Reference replay marks multiple owners ambiguous. Route replay reports raw people·m/km² and normalization by 100. Verify boundary ownership before comparing these modes.
- Exhaustive two-route example at second 58, speed 1 m/s, boundary at second 60, budget 4 m. Direct length 3 at density 4 gives (3,12). Two 2 m legs at densities 1 then 2 give (4,6). Increasing density selected monotone search, decreasing 2 then 1 selected reference fallback. Both returned exactly those vectors, both reported incomplete with a one-label cap. The static millimeter adapter returned both vectors with corresponding normalized input costs. The integer front can differ from an unquantized front. Disconnected A* and Dijkstra both returned no_path_on_grid, or resource_limit at zero expansions. The native solver requires an exact endpoint solution within budget and separately validates motions, without a finite-run global optimality guarantee.
- RegionalRouting.tsx:147–210 aborts obsolete work, validates inputs and submits automatic timing and explicit weights. scenarioTime.ts:44–50 checks arrival against speed, length and interval. api/app.py:349–425 filters keys and records success or errors. logbook.py:215–337 commits starts, records captures separately and commits results and evidence in a transaction. Process death can leave running rows. ABIT* with an active run or explicit seed normally uses a spawned worker (core/abitstar_seed.py:21–25,86–159), limiting F02 to observed in-process paths. No service-wide crash was demonstrated. Browser recovery, cancellation, stale selection and sample exports were exercised. Concurrent high-load, power-loss and native worker stress were outside this phase.

### F12 · Moderate · Missing provenance validation · Producer and consumer linkage

**Iteration 027 forward remediation.** A synthetic frozen-source H0 → A1 → M4 → E0 → saved-route score run verified the new producer records and pinned consumer references. The delivered A1 ZIP and the downstream result resolve to the same manifest SHA-256. Missing producer records propagate as partial lineage. Historical A1, A2, and HDEO attribution remains subject to the original evidence limits. [Implementation and verification record](../iteration/iteration-027/f12.md)

storage/logbook.py:98–105 code_version hashes sorted Python paths and normalized bytes. storage/artifacts.py:66–80 signs each descriptor, and storage/flight_artifacts.py:135–156 records graph inputs. Standalone manifests lack a unique producer checkout. The A2 objective weights are recovered from the linked runs. Recompute the Windows-sorted source digest with git archive on backend/src/uas_planner, ignoring non-Python files. ab43e47 and PR merge 4c72f39 match the Dijkstra digest in F01. A* has a different digest despite identical referenced artifacts. cc312e1 and 33616b7 share digest 82bc0bfd008805d146754c0ecc0b1291b6b346091aa6cd0a47d8ebd5daa2d53c. K20 candidates 3a8a002 and 90f9ebc share 630883052908b5f02067c9ea6fa55c0c7b9c4b3985077d1c3f9c61e80c83836a. Those pairs identify plausible source sets without establishing a unique A1 producer. No authoritative current HDEO consumption manifest was identified in the project materials, related local experiment outputs or targeted Drive name searches. The geometry companion records a later reconstruction. Preserve producer commit, dirty patch digest, packaged resources, weights, execution environment and consumer receipts together. No byte corruption follows from provenance uncertainty.

### V6 · Independent clipping and downstream benchmark

For every A2 edge, intersect the parametric line between metric nodes with each candidate cell's x and y slabs by solving the four linear inequalities. All candidate polygons on these edges were rectangles. Retain lengths above 1e-7 m, sort by entry parameter and compare ordered IDs and lengths against in-search, non-null pieces above the same threshold. All 638 edges and 3,664 retained pieces matched with maximum absolute length error 3.34e-9 m or less. V2 additionally accounts for the smaller fragments.

### F13 · Moderate · Configuration inconsistency · H0 benchmark comparability

The local D.3 benchmark at D:/Aostfalia/tmp/iteration-026-verify/D.3/benchmark/manifest.json:67–116 identifies B2_D3_OD_selected_v1 at downstream revision 062649df29428619e4a6fe14f0f6bc7297be619a and H0 rate 0.6673575980556617. Its OD payload checksum, referenced ZIP checksum and embedded candidate manifest checksum match. acquisition/pedestrian_inputs.py:33–49 municipal_rates and estimate_departures:137–268 use municipality-specific rates for the examined A1 instead. acquisition/pedestrian_candidate_paths.py:452–468 weight_candidates sums those saved demands by origin. Both are legitimate scenarios. Equal normalized probabilities alone cannot establish equal flow.

Join on origin and destination with one-to-one validation. All 206,601 OD pairs across 10,572 origins matched, with identical distances and scores. Independently normalized M4 probabilities differed by at most 6.67e-16. Multiplying each origin's allocated population by the benchmark rate reproduced its daily demand within 2.85e-14 and OD flows within 7.11e-14 trips/day. The benchmark total is 445,017.119895 with 431,341.040126 assigned, versus 533,175.035847 with 516,728.861376 assigned in the local municipal M4 case. For 899:943 the benchmark probability is 0.4446909551 and flow 0.1783479373 trips/day. The benchmark uses a strict cutoff while the generator includes equality. All examined lengths are below 5,000 m.

The H0 difference reflects the recorded scenario choices. Label comparisons by H0 receipt and reconcile demand before comparing absolute exposure. The D.3 record establishes this benchmark's dependency on the K20 archive. It cannot identify which run produced any current HDEO research result.

### Historical source cross-checks

Using git show on the candidate historical revisions establishes the following code paths independently of HEAD.

- At 33616b7, core/pedestrian_exposure.py:170,227–243,293–300 handles snapping, walking edge orientation, shelter and OD keys. acquisition/pedestrian_artifacts.py:72–77,90–123 numbers pieces and writes K6 cells, exposure and ledger. At 3a8a002, acquisition/pedestrian_candidate_paths.py:140–205 prepare_candidates captures origin IDs and streams spatial paths. These match the observed layouts. F12 describes the remaining producer uncertainty.
- At 4c72f39, core/routing.py:345–360 runs the discrete search and captures its graph. storage/flight_artifacts.py:96,130–142 writes the search assumptions, feasibility and CRS. core/flight_interval.py:111,134–144 separately expands time and rechecks the solution. git diff 4c72f39 HEAD shows no changes in that interval module or core/restrictions.py. This comparison supports the interpretation of the Dijkstra log, whose source digest matched.
- Inspecting all pages listed in hannover-part1-v4/study.json under sources.dipul.responses found 324 features across 31 layer responses. No non-null schedule or validity field appeared. The A2 scenario has empty zone_assessments and no reviewed notices. Both linked runs used research mode and reported 324 unresolved decisions, zero prohibitions and zero conditional allowances. The temporal branches at core/restrictions.py:244–246,306–352 and core/regional.py:446–477 therefore reveal no modeled eligibility transition in the extra 52.04 seconds needed by the six alternatives. This narrows F01 to a demonstrated interval limitation and a conditional replay risk. Actual temporary coverage remains unverified. No evidence here mandates rebuilding this A2 graph.

## Test and verification matrix

Windows 11 build 26300 AMD64, Python 3.13.13, pytest 9.1.1, NumPy 2.5.3, Arrow 26.0.1, Rasterio 1.5.1, NetworkX 3.7, pandas 3.0.6, GeoPandas 1.1.4, Shapely 2.1.2, pyproj 3.8.0, pyogrio 0.13.0, FastAPI 0.141.1, OMPL 2.0.1+uas.1, Node 24.14.1, Playwright 1.63.0, Edge 158.0.4370.61. Existing installations. Data root isolated by backend/tests/conftest.py. Commands use repository root except browser commands in frontend. Temporary audit directory T = D:/Aostfalia/tmp/nightfast-audit-1214. Use new empty paths for a future run because pytest clears its own basetemp.

| Execution | Result | Interpretation |
|---|---|---|
| Aggregate pytest | Aborted during automatic native setup | F02, no complete suite result |
| Forty backend files individually | 39 completed, regional_routing crashed after seven cases | Same Windows code at test_regional_routing.py:202 |
| Recovery of regional_routing | 25 passed plus three isolated passes | No duplicate counting of interrupted attempts |
| Combined disjoint JUnit reports | 477 cases, 476 passed, 1 skipped, 0 assertion failures or errors in completed runs | Symlink creation unavailable at test_api.py:130, also skipped on direct retry. Starlette TestClient emitted a deprecation warning |
| Browser | 69/69 passed on alternate loopback port, 40.7 s | Initial sandbox launch produced 64 Edge launch errors. Original runner was interrupted during cleanup. First external retry encountered occupied port 5174 |
| Sample API smoke | 14/14 passed, 44.6 s | One worker, synthetic API, existing environment. Native k-nearest naming warning |
| Independent probes | V1–V6 and F01–F13 | Historical readback, analytical fixtures and deliberately adverse inputs. No full-size regeneration or downstream experiment |

### Commands and reproducibility

```powershell
backend/.venv/Scripts/python.exe -B -m pytest backend/tests -q -ra -p no:cacheprovider --basetemp=D:/Aostfalia/tmp/nightfast-audit-1214/pytest --junitxml=D:/Aostfalia/tmp/nightfast-audit-1214/backend.xml
backend/.venv/Scripts/python.exe -B -m pytest -q -ra -p no:cacheprovider --basetemp=D:/Aostfalia/tmp/nightfast-audit-1214/symlink backend/tests/test_api.py::test_external_symlink_is_not_exposed
```

Per-file and recovery subprocesses ran from the backend virtual interpreter using `-X utf8 -B -c` with these Python bodies. T contains the logs and XML. The aggregate command and these runs are separate observations.

```python
from pathlib import Path
import sys, subprocess
t=Path('D:/Aostfalia/tmp/nightfast-audit-1214')
for p in sorted(Path('backend/tests').glob('test_*.py')):
    with (t/(p.stem+'.txt')).open('wb') as log:
        rc=subprocess.call([sys.executable,'-B','-m','pytest',str(p),'-q','-ra','-p','no:cacheprovider','--basetemp='+str(t/p.stem),'--junitxml='+str(t/(p.stem+'.xml'))],stdout=log,stderr=subprocess.STDOUT)
        if rc:print(p,rc,flush=True)
import sys
p='backend/tests/test_regional_routing.py'
for i,selection in enumerate([['-k','not (pedestrian_routes_keep_exact_coordinates_and_weights and abitstar)']]+[[p+'::test_pedestrian_routes_keep_exact_coordinates_and_weights['+w+'-abitstar]'] for w in ['0.25-1.75','0-2','2-0']]):
 name='regional'+str(i)
 subprocess.run([sys.executable,'-B','-m','pytest','-q','-ra','-p','no:cacheprovider','--basetemp='+str(t/name),'--junitxml='+str(t/(name+'.xml'))]+([p] if i==0 else [])+selection,check=True)
```

Browser commands, in order, from frontend. The temporary configuration used frontend/tests with three workers on port 15174 and frontend/smoke with one worker on 15175. Both launched Vite with npm run dev. Smoke pointed UAS_API_URL to the repository sample server on 127.0.0.1:8011 using backend/.venv/Scripts/python.exe -B backend/tests/serve_sample.py. This avoids changing dependency versions.

```powershell
$env:PLAYWRIGHT_CHANNEL='msedge'
node node_modules/@playwright/test/cli.js test --workers=3 --reporter=list --output=D:/Aostfalia/tmp/nightfast-audit-1214/browser
$env:PLAYWRIGHT_CHANNEL='msedge'
node node_modules/@playwright/test/cli.js test --workers=3 --reporter=list --output=D:/Aostfalia/tmp/nightfast-audit-1214/edge
node node_modules/@playwright/test/cli.js test --config=D:/Aostfalia/tmp/nightfast-audit-1214/browser.cjs --output=D:/Aostfalia/tmp/nightfast-audit-1214/isolated --reporter=list
$env:AUDIT_SMOKE='1'
node node_modules/@playwright/test/cli.js test --config=D:/Aostfalia/tmp/nightfast-audit-1214/browser.cjs --output=D:/Aostfalia/tmp/nightfast-audit-1214/smoke --reporter=list
```

Readback and verification scripts are temporary local fixtures. Their inputs and numerical acceptance criteria are described in the evidence log. The second interval check used the same body with 10:00:20 replaced by 10:00:14.428091 for the recheck.

```powershell
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/sources.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/walk.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/geometry.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/flight.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/join.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/probes.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/interval.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/additional.py
backend/.venv/Scripts/python.exe -X utf8 -B D:/Aostfalia/tmp/nightfast-audit-1214/reference.py
```

## Module coverage matrix

The inventory covers 383 tracked paths plus the standalone Python exporter and the separate untracked archive. The tables list 266 code, fixture, configuration, tooling and evidence paths, including the local exporter. The other tracked paths are 115 Markdown records and three vendor license texts. The 274-member data.zip was inspected by directory listing only. No A1 or A2 manifest was identified there. Study products and derived archives are sampled separately in V1–V6. Git history, handoff and iteration records are contextual evidence.

Backend test names omit test_ and .py, and browser references omit .spec.ts. The review column records the highest level performed on the indicated path. Targeted logic covers selected branches or guards. Interface scan covers definitions, dependencies or caller behavior. Inventory indicates identification only. Related tests are evidence pointers, not measured line coverage. A dash indicates no independent comparison. V references apply only to the named cross-module observations. F references include negative tests and limitations. No blanket verification is assigned. The legacy directory supplies reachable small-area and regional adapters as well as experimental solvers. Historical scripts, probes and archived evidence were excluded from execution. No unused status was inferred solely from directory names.

### Backend under backend/src/uas_planner

| File | Component and role | Status | Review | Related tests | Independent evidence | Limit |
|---|---|---|---|---|---|---|
| `__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `acquisition/__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `acquisition/arrival_aware_replay.py` | Frozen graph and rational time replay | Research adapter | Targeted logic | monotone_arrival_aware yao_route_integration | F01 F03 V5 | Evidence limited to cited cases |
| `acquisition/external.py` | Small-area source downloads and resume | Small-area or shared | Targeted logic | external_acquisition experiment | — | No independent oracle |
| `acquisition/ofm.py` | AIRAC download and offline rebuild | Preview | Targeted logic | ofm | — | No independent oracle |
| `acquisition/osm.py` | OSMnx tag fetch and cache lock | Small-area or shared | Targeted logic | acquisition | — | No independent oracle |
| `acquisition/pedestrian.py` | Combined product and active snapshot | Regional or shared | Targeted logic | pedestrian_exposure | V1 F08 | Evidence limited to cited cases |
| `acquisition/pedestrian_a1_export.py` | Standalone compatibility export | Untracked standalone | Targeted logic | none | F04 F05 | No full export executed |
| `acquisition/pedestrian_artifacts.py` | Parquet schemas and ledgers | Regional or shared | Targeted logic | pedestrian_exposure | V1 F05 F09 | Evidence limited to cited cases |
| `acquisition/pedestrian_assignment.py` | D assignment and reader | Regional or shared | Targeted logic | pedestrian_assignment | V4 F09 | Evidence limited to cited cases |
| `acquisition/pedestrian_attractiveness.py` | Feature deduplication and scoring | Regional or shared | Targeted logic | pedestrian_attractiveness | V4 | Facility truth unverified |
| `acquisition/pedestrian_attractiveness_full.py` | Capacity and rate fallback | Regional or shared | Targeted logic | pedestrian_attractiveness | V4 | Facility truth unverified |
| `acquisition/pedestrian_candidate_paths.py` | D.1 generation and D.2 weighting | Regional or shared | Targeted logic | pedestrian_assignment | V4 F04 F05 | Evidence limited to cited cases |
| `acquisition/pedestrian_demand.py` | H grid, shares and loader | Regional or shared | Targeted logic | pedestrian_walking_rates | V3 V5 | Evidence limited to cited cases |
| `acquisition/pedestrian_exposure.py` | E profiles, spatial replay and writer | Regional or shared | Targeted logic | pedestrian_exposure_stage | V4 F04 F09 | Evidence limited to cited cases |
| `acquisition/pedestrian_inputs.py` | Administrative splits and rates | Regional or shared | Targeted logic | pedestrian_walking_rates | V3 V5 | Evidence limited to cited cases |
| `acquisition/pedestrian_network.py` | GPKG roads and supplemental PBF POIs | Regional or shared | Targeted logic | pedestrian_assignment | V4 F11 | Evidence limited to cited cases |
| `acquisition/pedestrian_optimization.py` | O0 controls, pinned E and route output | Regional or shared | Targeted logic | regional_routing | V5 | Evidence limited to cited cases |
| `acquisition/restrictions.py` | DIPUL acquisition and notice evidence | Regional or shared | Targeted logic | restrictions study | V3 | Evidence limited to cited cases |
| `acquisition/route_exposure_replay.py` | Saved route clock and density lookup | Research adapter | Targeted logic | yao_route_integration | V5 | Evidence limited to cited cases |
| `acquisition/study.py` | Regional inputs and reconstruction | Regional or shared | Targeted logic | study study_catalog | V3 | Evidence limited to cited cases |
| `acquisition/temporal_profile_package.py` | Time mass and profile rules | Regional or shared | Targeted logic | pedestrian_exposure_stage | V3 | Evidence limited to cited cases |
| `acquisition/terrain.py` | Tile plan and resume | Regional or shared | Targeted logic | regional | V3 | Evidence limited to cited cases |
| `api/__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `api/app.py` | FastAPI routes and control validation | Regional or shared | Targeted logic | api regional_routing scenario_layers | F07 V5 | Evidence limited to cited cases |
| `api/ofm.py` | Preview and snapshot API | Preview | Interface scan | ofm | — | No independent oracle |
| `api/osm_display.py` | Selection and detail responses | Regional or shared | Interface scan | osm_display | — | No independent oracle |
| `cli.py` | Command dispatcher and default parameters | Regional or shared | Targeted logic | cli planning_controls | V4 V5 | Evidence limited to cited cases |
| `core/__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `core/abitstar.py` | Native search and final check | Regional or shared | Targeted logic | abitstar | F02 | Evidence limited to cited cases |
| `core/abitstar_seed.py` | Worker lifecycle and seed receipt | Regional or shared | Targeted logic | abitstar_seed | F02 | Evidence limited to cited cases |
| `core/area.py` | WGS84 bounds and area budget | Small-area or shared | Interface scan | acquisition study | — | No independent oracle |
| `core/costs.py` | Ordinal OSM category mapping | Regional or shared | Targeted logic | costs | — | No independent oracle |
| `core/exposure_provider.py` | Window mass to people and sensitivity | Regional or shared | Targeted logic | pedestrian_exposure_stage | V4 | Evidence limited to cited cases |
| `core/flight_exposure.py` | Edge scoring and exclusions | Regional or shared | Targeted logic | regional_routing | V2 | Evidence limited to cited cases |
| `core/flight_graph.py` | Lattice and nominal traversal | Regional or shared | Targeted logic | regional_routing grid_contract | V2 V5 | Evidence limited to cited cases |
| `core/flight_interval.py` | UTC arrival and bounded revalidation | Regional or shared | Targeted logic | flight_interval | F01 F07 | Evidence limited to cited cases |
| `core/flight_solve.py` | Discrete solver and reconstruction | Regional or shared | Targeted logic | routing | V2 F10 | Evidence limited to cited cases |
| `core/geodata.py` | CRS, source receipts and bounds | Regional or shared | Targeted logic | study experiment | V3 | Evidence limited to cited cases |
| `core/grid.py` | Cell size validation | Regional or shared | Interface scan | grid | — | No independent oracle |
| `core/line_parts.py` | Boundary ownership and gaps | Regional or shared | Targeted logic | grid_contract pedestrian_routing | V4 | Evidence limited to cited cases |
| `core/mid_profiles.py` | MiT bins and periodic overlap | Regional or shared | Targeted logic | pedestrian_exposure | V3 | Evidence limited to cited cases |
| `core/osm_display.py` | Viewport index and stale data checks | Regional or shared | Targeted logic | osm_display osm_display_costs | — | No independent oracle |
| `core/pedestrian_candidates.py` | Banded sampling and quotas | Regional or shared | Targeted logic | pedestrian_assignment | V4 | Evidence limited to cited cases |
| `core/pedestrian_demand.py` | Scaling and adjustment metadata | Regional or shared | Targeted logic | pedestrian_walking_rates | V5 | Evidence limited to cited cases |
| `core/pedestrian_exposure.py` | Walkability, snapping, OD and segments | Regional or shared | Targeted logic | pedestrian_exposure pedestrian_assignment | V1 V4 F11 | Evidence limited to cited cases |
| `core/pedestrian_routing.py` | Static O0 and independent rescoring | Regional or shared | Targeted logic | pedestrian_routing | V2 F08 | Evidence limited to cited cases |
| `core/population_costs.py` | Extensive transfer and classes | Regional or shared | Targeted logic | population_costs grid_contract | V3 | Evidence limited to cited cases |
| `core/regional.py` | Terrain, buildings and constraints | Regional or shared | Targeted logic | regional restrictions | V3 F07 | Evidence limited to cited cases |
| `core/regional_routing.py` | Search domains, modes and validation | Regional or shared | Targeted logic | regional_routing | F01 F07 | Evidence limited to cited cases |
| `core/restrictions.py` | Evidence, validity and profile decisions | Regional or shared | Targeted logic | restrictions | F07 | Evidence limited to cited cases |
| `core/routing.py` | Shared graph path and geometry export | Regional or shared | Targeted logic | routing | V2 F01 | Evidence limited to cited cases |
| `core/static_pareto.py` | Integer static Pareto adapter | Research adapter | Targeted logic | yao_route_integration | V5 | Evidence limited to cited cases |
| `core/validation.py` | Finite numeric gate | Regional or shared | Targeted logic | routing regional_routing | F10 | Evidence limited to cited cases |
| `legacy/__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `legacy/comparison.py` | Common-model route rescore | Compatibility adapter | Targeted logic | planning_controls | — | No independent oracle |
| `legacy/experiment.py` | Small-area source loading | Compatibility adapter | Targeted logic | experiment | — | No independent oracle |
| `legacy/grid.py` | Small-area constraints and cells | Compatibility adapter | Interface scan | grid | — | No independent oracle |
| `legacy/paper_risk.py` | Fused 150 m preference surface | Compatibility adapter | Targeted logic | paper_risk | — | No independent oracle |
| `legacy/planning.py` | Saved experiment dispatch | Compatibility adapter | Targeted logic | planning_controls | — | No independent oracle |
| `legacy/population_routing.py` | Class integrals and weighted objective | Compatibility adapter | Targeted logic | population_routing | — | No independent oracle |
| `legacy/regional_costs.py` | Regional cost adapters | Compatibility adapter | Interface scan | regional_routing paper_risk | — | No independent oracle |
| `legacy/research.py` | Research grid and readiness | Compatibility adapter | Targeted logic | research_planning | — | No independent oracle |
| `legacy/risk.py` | Building risk intersections | Compatibility adapter | Targeted logic | risk | — | No independent oracle |
| `legacy/risk_routing.py` | Building route wrapper | Compatibility adapter | Interface scan | risk routing | — | No independent oracle |
| `legacy/static_experiments.py` | Historical evaluation matrix | Research adapter | Interface scan | static_experiments | — | No independent oracle |
| `legacy/yao_o/__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `legacy/yao_o/arrival_aware.py` | Exact reference search and potential | Research adapter | Targeted logic | monotone_arrival_aware | V5 | Evidence limited to cited cases |
| `legacy/yao_o/monotone_arrival_aware.py` | Horizon gate and label pruning | Research adapter | Targeted logic | monotone_arrival_aware | V5 F01 | Evidence limited to cited cases |
| `legacy/yao_o/route_exposure.py` | Oriented geometry and timed score | Research adapter | Targeted logic | yao_route_integration | F03 | Evidence limited to cited cases |
| `legacy/yao_o/route_optimization.py` | Integer fronts and weighted references | Research adapter | Targeted logic | yao_route_integration | V5 | Evidence limited to cited cases |
| `ofm/__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `ofm/preview.py` | Offline HTML payload | Preview | Interface scan | ofm | — | No independent oracle |
| `ofm/snapshot.py` | OFMX schema, geometry and receipts | Preview | Targeted logic | ofm | — | No independent oracle |
| `route_demo.py` | Synthetic planning dataset | Fixture CLI | Interface scan | planning_controls | — | No independent oracle |
| `sample.py` | Offline sample generator | Fixture CLI | Interface scan | sample | — | No independent oracle |
| `storage/__init__.py` | Package or version declaration | Package | Structure | version | — | No numerical check |
| `storage/artifacts.py` | Publishing and bundle indexes | Regional or shared | Targeted logic | logbook pedestrian_assignment | F06 | No concurrent fault injection |
| `storage/dataset.py` | GeoPackage export and identity | Small-area or shared | Targeted logic | storage | V3 | No concurrent fault injection |
| `storage/flight_artifacts.py` | Search graph and intersection export | Regional or shared | Targeted logic | logbook | V2 F01 | No concurrent fault injection |
| `storage/logbook.py` | Run, evidence and artifact transactions | Regional or shared | Targeted logic | logbook | F06 F12 | No concurrent fault injection |

### Frontend under frontend/src

| File | Component and role | Status | Review | Related tests | Independent evidence | Limit |
|---|---|---|---|---|---|---|
| `App.tsx` | Dataset and service state | Browser | Interface scan | explorer | — | Mock or sample data |
| `BuildingCosts.tsx` | Building classification presentation | Browser | Interface scan | roundtrip | — | Mock or sample data |
| `CollapsiblePanel.tsx` | Panel state | Browser | Interface scan | panels | — | Mock or sample data |
| `ExperimentMap.tsx` | Small-area planner and layers | Browser | Interface scan | planning routing | — | Mock or sample data |
| `MapCanvas.tsx` | Layer visibility and map selection | Browser | Interface scan | explorer | — | Mock or sample data |
| `OsmObjectDetails.tsx` | Source object popup | Browser | Interface scan | regional-details | — | Mock or sample data |
| `PedestrianExposureOverlay.tsx` | Exposure identity and missing data | Browser | Targeted logic | pedestrian-exposure | V5 integration | Mock or sample data |
| `PopulationCostOverlay.tsx` | Population classes and viewport | Browser | Interface scan | population-costs | — | Mock or sample data |
| `RegionalMap.tsx` | Regional map composition | Browser | Interface scan | regional | — | Mock or sample data |
| `RegionalOsm.tsx` | OSM viewport data | Browser | Interface scan | regional-osm | — | Mock or sample data |
| `RegionalOsmCosts.tsx` | OSM cost styling | Browser | Interface scan | regional-osm | — | Mock or sample data |
| `RegionalRouting.tsx` | Mission submission, response and export | Browser | Targeted logic | regional flight-time route-recovery | V5 integration | Mock or sample data |
| `RegionalSelection.tsx` | Feature selection lifecycle | Browser | Interface scan | regional-selection | — | Mock or sample data |
| `RegionalSourceDetails.tsx` | Evidence panel | Browser | Interface scan | regional-details | — | Mock or sample data |
| `RestrictionProfiles.tsx` | Profile selection and revision | Browser | Interface scan | restrictions | — | Mock or sample data |
| `SourceFacts.tsx` | Source attribute formatting | Browser | Interface scan | regional-details | — | Mock or sample data |
| `api.ts` | HTTP errors and downloads | Browser | Targeted logic | explorer route-recovery | V5 integration | Mock or sample data |
| `external.ts` | Population colors | Browser | Interface scan | external | — | Mock or sample data |
| `main.tsx` | React mount | Browser | Interface scan | explorer | — | Mock or sample data |
| `mapSelection.ts` | Snapshot and selected feature keys | Browser | Interface scan | regional-selection | — | Mock or sample data |
| `osmStyles.ts` | Style precedence | Browser | Interface scan | osmStyles | — | Mock or sample data |
| `pedestrianTime.ts` | Departure window lookup | Browser | Interface scan | pedestrian-exposure | — | Mock or sample data |
| `regionalLayers.ts` | Constraint layer grouping | Browser | Interface scan | regional-controls | — | Mock or sample data |
| `restrictionProfiles.css` | Styles and layout | UI | Inventory | panels | — | No visual oracle |
| `scenarioTime.ts` | Berlin timestamps and interval check | Browser | Targeted logic | scenarioTime flight-time | V5 integration | Mock or sample data |
| `sourcePresentation.ts` | Source labels and classification | Browser | Interface scan | regional-details | — | Mock or sample data |
| `styles.css` | Styles and layout | UI | Inventory | panels | — | No visual oracle |
| `types.ts` | Dataset and feature types | Browser | Interface scan | explorer | — | Mock or sample data |
| `useScenarioLayers.ts` | Request coordination and caching | Browser | Targeted logic | regional-controls | V5 integration | Mock or sample data |

### Backend tests and controlled fixtures under backend/tests

| File | Component and role | Status | Review | Related tests | Independent evidence | Limit |
|---|---|---|---|---|---|---|
| `conftest.py` | Isolation or data fixture | Test support | Fixture inventory | pytest or smoke | — | Synthetic only |
| `experiment_fixture.py` | Isolation or data fixture | Test support | Fixture inventory | pytest or smoke | — | Synthetic only |
| `ofm_fixture.py` | Isolation or data fixture | Test support | Fixture inventory | pytest or smoke | — | Synthetic only |
| `serve_sample.py` | Isolation or data fixture | Test support | Fixture inventory | pytest or smoke | — | Synthetic only |
| `test_abitstar.py` | unavailable and preflight / invalid budget | Regression | 12 passed | 12 cases | — | Fixture scope |
| `test_abitstar_seed.py` | seed controls validate uint32 and algorithm / seed is applied and isolated even when solves fail | Regression | 2 passed | 2 cases | — | Fixture scope |
| `test_acquisition.py` | invalid bounds / acquisition preserves identity and bbox order | Regression | 12 passed | 12 cases | — | Fixture scope |
| `test_api.py` | list details features and downloads / all tag costs analyze standalone features | Regression | 8 passed, 1 skipped | 9 cases | — | Symlink privilege |
| `test_cli.py` | fetch then inspect without network / invalid bounds fail before network | Regression | 5 passed | 5 cases | — | Fixture scope |
| `test_costs.py` | independent layers include nonbuildings and keep flags separate / paper examples | Regression | 22 passed | 22 cases | — | Fixture scope |
| `test_experiment.py` | repeatable reload native values and heights / invalid mission | Regression | 17 passed | 17 cases | — | Fixture scope |
| `test_external_acquisition.py` | bounded acquisition and explicit verified resume / resume rejects changed config or bytes | Regression | 2 passed | 2 cases | — | Fixture scope |
| `test_flight_interval.py` | elapsed utc time fractional midnight and dst / actual detour expands interval without reloading or second search | Regression | 24 passed | 24 cases | — | Fixture scope |
| `test_grid.py` | grid validation and rebuild / bad size | Regression | 7 passed | 7 cases | — | Fixture scope |
| `test_grid_contract.py` | population transfer preserves counts and outside support / grid edges lengths limits and exact connectors | Regression | 4 passed | 4 cases | — | Fixture scope |
| `test_logbook.py` | regional api logbook and export / logbook appends evidence to existing database | Regression | 5 passed | 5 cases | — | Fixture scope |
| `test_monotone_arrival_aware.py` | midnight front agrees with reference / missing density and capped search | Regression | 3 passed | 3 cases | — | Fixture scope |
| `test_ofm.py` | default region matches the saved eight site study / region selection retains height references and unresolved geometry | Regression | 13 passed | 13 cases | — | Fixture scope |
| `test_osm_display.py` | preparation summary and originals / spatial queries agree with independent intersections | Regression | 25 passed | 25 cases | — | Fixture scope |
| `test_osm_display_costs.py` | compact and detail agree with existing demo / cost flags stay independent and membership is not classification | Regression | 14 passed | 14 cases | — | Fixture scope |
| `test_paper_risk.py` | paper weights have hand computed 235 objective / natural fallback and lines are rasterized without invented width | Regression | 17 passed | 17 cases | — | Fixture scope |
| `test_pedestrian_assignment.py` | standalone d0 replays saved demand and preserves coverage / stratified selection scales each band and obeys the limit | Regression | 8 passed | 8 cases | — | Fixture scope |
| `test_pedestrian_attractiveness.py` | shopping facility scores reconcile without double counting / point can use unambiguous named building | Regression | 4 passed | 4 cases | — | Fixture scope |
| `test_pedestrian_exposure.py` | public timing partitions a day and credits window overlap / spatial allocation reconciles outdoor covered outside and unavailable | Regression | 14 passed | 14 cases | — | Fixture scope |
| `test_pedestrian_exposure_stage.py` | joint profile accounts for walking across midnight and rejects bad densities / e0 custom profile preserves ledger and serializes actual model | Regression | 3 passed | 3 cases | — | Fixture scope |
| `test_pedestrian_routing.py` | shared boundary overlap cannot hide uncovered length / half open berlin departure windows | Regression | 14 passed | 14 cases | — | Fixture scope |
| `test_pedestrian_walking_rates.py` | invalid municipal rate csv / h0 cli requires exactly one rate source | Regression | 14 passed | 14 cases | — | Fixture scope |
| `test_planning_controls.py` | compatible default and weighted detour / api parameters exports and unresolved | Regression | 8 passed | 8 cases | — | Fixture scope |
| `test_population_costs.py` | uniform 100 to 625 and actual clipped area / nonuniform fractional intersections conserve counts | Regression | 14 passed | 14 cases | — | Fixture scope |
| `test_population_routing.py` | length times class diagonals repeated traversal and zero / shared edge maximum counted once and unknown point touch | Regression | 22 passed | 22 cases | — | Fixture scope |
| `test_regional.py` | population area weighting zero missing and crossed cells / population line is crossed cells not area population | Regression | 28 passed | 28 cases | — | Fixture scope |
| `test_regional_routing.py` | weighted graph agreement and distance baseline / unresolved and blocked preflight | Regression | 28 passed | 28 cases | — | Fixture scope |
| `test_research_planning.py` | strict readiness precedes zero budget and native import / research routes match and cached strict grid is unchanged | Regression | 9 passed | 9 cases | — | Fixture scope |
| `test_restrictions.py` | assessments expire change source and do not grant transit / reviewed notice time height boundaries and unsupported schedule | Regression | 26 passed | 26 cases | — | Fixture scope |
| `test_risk.py` | hand calculated lengths and subdivision / overlap maximum duplicates and background not added under buildings | Regression | 29 passed | 29 cases | — | Fixture scope |
| `test_routing.py` | hand calculated cardinal diagonal and equal cost alternatives / forced detour disconnection and resource limit | Regression | 14 passed | 14 cases | — | Fixture scope |
| `test_sample.py` | offline sample roundtrip and api | Regression | 1 passed | 1 cases | — | Fixture scope |
| `test_scenario_layers.py` | parallel scenario preparation is rejected and slot reopens / failed scenario preparation releases slot | Regression | 2 passed | 2 cases | — | Fixture scope |
| `test_static_experiments.py` | analytic checker rejects cost and endpoint corruption / boundary expansion changes feasibility without moving endpoints | Regression | 6 passed | 6 cases | — | Fixture scope |
| `test_storage.py` | roundtrip preserves tags identity geometry crs / empty dataset roundtrip | Regression | 18 passed | 18 cases | — | Fixture scope |
| `test_study.py` | hannover region covers every site and chunks partition it / mission parameter validation | Regression | 18 passed | 18 cases | — | Fixture scope |
| `test_study_catalog.py` | catalog is bounded unverified metadata and full inspection stays default | Regression | 1 passed | 1 cases | — | Fixture scope |
| `test_version.py` | release versions agree | Regression | 1 passed | 1 cases | — | Fixture scope |
| `test_yao_route_integration.py` | reference exposure switches at window boundary and keeps missing coverage / static pareto returns tradeoff and ignores unscored edge | Regression | 2 passed | 2 cases | — | Fixture scope |

### Browser and smoke tests under frontend

| File | Component and role | Status | Review | Related tests | Independent evidence | Limit |
|---|---|---|---|---|---|---|
| `smoke/external.spec.ts` | external native layers preserve zero, unknown, source IDs and OSM behavior | Sample API | 1 passed | 1 cases | — | Synthetic or mocked |
| `smoke/grid.spec.ts` | constraint grid rebuilds and exposes cell and connector uncertainty | Sample API | 1 passed | 1 cases | — | Synthetic or mocked |
| `smoke/ofm.spec.ts` | independent OFM preview preserves references, source text, layers and exports | Sample API | 2 passed | 2 cases | — | Synthetic or mocked |
| `smoke/panels.spec.ts` | feature panels remain available, auto-open for selections and collapse independently | Sample API | 2 passed | 2 cases | — | Synthetic or mocked |
| `smoke/planning.spec.ts` | weighted controls reach the API and export the displayed result without another solve | Sample API | 4 passed | 4 cases | — | Synthetic or mocked |
| `smoke/roundtrip.spec.ts` | standalone road, land use and natural costs switch independently | Sample API | 3 passed | 3 cases | — | Synthetic or mocked |
| `smoke/routing.spec.ts` | route success, exact selection, export, invalidation and explicit failure | Sample API | 1 passed | 1 cases | — | Synthetic or mocked |
| `tests/explorer.spec.ts` | layers use union counts, features remain usable without basemap, tags are safe | Browser | 9 passed | 9 cases | — | Synthetic or mocked |
| `tests/fixtures/flightInterval.ts` | Mock response factory | Test support | Fixture inventory | Browser suite | — | Mock only |
| `tests/fixtures/populationCosts.ts` | Mock response factory | Test support | Fixture inventory | Browser suite | — | Mock only |
| `tests/fixtures/regionalSelection.ts` | Mock response factory | Test support | Fixture inventory | Browser suite | — | Mock only |
| `tests/flight-time.spec.ts` | departure-only request uses actual cruise arrival, completed assessment refreshes layers and export | Browser | 9 passed | 9 cases | — | Synthetic or mocked |
| `tests/osmStyles.spec.ts` | overlapping category precedence matches the demo and follows visibility | Browser | 3 passed | 3 cases | — | Synthetic or mocked |
| `tests/pedestrian-exposure.spec.ts` | outdoor pedestrian layer shows the public estimate, shared scale and coverage states | Browser | 2 passed | 2 cases | — | Synthetic or mocked |
| `tests/population-costs.spec.ts` | population class layer retries, caches visibility, clears selection and replaces native green bins | Browser | 4 passed | 4 cases | — | Synthetic or mocked |
| `tests/population-routing.spec.ts` | population defaults off, enabling clears route/ETA without solving or loading display data | Browser | 8 passed | 8 cases | — | Synthetic or mocked |
| `tests/regional-controls.spec.ts` | first enable loads shared data, ten visibility and fold cycles use the cache | Browser | 6 passed | 6 cases | — | Synthetic or mocked |
| `tests/regional-details.spec.ts` | OSM source facts preserve heights, address, independent costs, defaults and safely nested original tags | Browser | 9 passed | 9 cases | — | Synthetic or mocked |
| `tests/regional-osm.spec.ts` | overview, category colors, original tags and independent route updates | Browser | 5 passed | 5 cases | — | Synthetic or mocked |
| `tests/regional-selection.spec.ts` | selection outlines preserve map layout, hit testing and focus, popup close and fold keep selection | Browser | 9 passed | 9 cases | — | Synthetic or mocked |
| `tests/regional.spec.ts` | regional controls preserve weighted defaults, invalidate results and export without another solve | Browser | 2 passed | 2 cases | — | Synthetic or mocked |
| `tests/restrictions.spec.ts` | default research policy, saved evidence revision, scoped request and invalidation | Browser | 1 passed | 1 cases | — | Synthetic or mocked |
| `tests/route-recovery.spec.ts` | scenario validation, explicit research assumptions and endpoint selection reach the API | Browser | 1 passed | 1 cases | — | Synthetic or mocked |
| `tests/scenarioTime.spec.ts` | Berlin wall time handles both offsets and rejects impossible or ambiguous dates | Browser | 1 passed | 1 cases | — | Synthetic or mocked |

### Processing scripts, configuration, supporting evidence and dependencies

| File | Component and role | Status | Review | Related tests | Independent evidence | Limit |
|---|---|---|---|---|---|---|
| `.github/workflows/checks.yml` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `.gitignore` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `.node-version` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `.python-version` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `backend/pyproject.toml` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `backend/src/uas_planner/acquisition/config/distance_impedance.json` | Distance impedance | D weighting | Parameters | pedestrian_assignment | V4 | Bundled models only |
| `backend/src/uas_planner/acquisition/config/distance_impedance_legacy.json` | Distance impedance | D weighting | Parameters | pedestrian_assignment | V4 | Bundled models only |
| `backend/src/uas_planner/api/ofm_preview.html` | Preview template or region | Preview | Inventory | ofm | — | No AIRAC truth check |
| `backend/src/uas_planner/core/cost_rules.json` | OSM rule table | Runtime | Inventory | costs | — | No policy validation |
| `backend/src/uas_planner/ofm/ofm_region.json` | Preview template or region | Preview | Inventory | ofm | — | No AIRAC truth check |
| `backend/uv.lock` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `backend/vendor/build-info.json` | Native build or wheel | Vendor | Inventory | abitstar | F02 | Binary internals excluded |
| `backend/vendor/ompl-2.0.1+uas.1-cp313-cp313-win_amd64.whl` | Native build or wheel | Vendor | Inventory | abitstar | F02 | Binary internals excluded |
| `doc/data-sources/iteration-025-attraction-rates.csv` | Facility scenario input | Research input | Inventory | pedestrian_attractiveness | — | No coefficient calibration |
| `doc/data-sources/iteration-025-full-profile.csv` | Facility scenario input | Research input | Inventory | pedestrian_attractiveness | — | No coefficient calibration |
| `doc/data-sources/iteration-025-osm-tag-mapping.csv` | Facility scenario input | Research input | Inventory | pedestrian_attractiveness | — | No coefficient calibration |
| `doc/experiments/braunschweig-part1.json` | Study or scenario example | Example | Inventory | study or experiment | — | No rerun |
| `doc/experiments/iteration-008/hannover-overpass.json` | Study or scenario example | Example | Inventory | study or experiment | — | No rerun |
| `doc/experiments/iteration-008/hannover-scenario.json` | Study or scenario example | Example | Inventory | study or experiment | — | No rerun |
| `doc/experiments/iteration-008/hannover-study.json` | Study or scenario example | Example | Inventory | study or experiment | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/amedes-georg.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/amedes-schiffgraben.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/friederikenstift.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/henriettenstift.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/limbach-lehrte.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/mhh.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/rheuma-lister.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/location-evidence/rheuma-podbi.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/locations.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-008/report-part5.py` | Historical report part5 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-008/run-part5.py` | Historical run part5 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-008/verify-part2.py` | Historical verify part2 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-008/verify-part3.py` | Historical verify part3 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-009/verify-real-routes.py` | Historical verify real routes script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-009/verify-real-ui.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-010/audit-dipul.py` | Historical audit dipul script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-010/verify-nhn-agl.py` | Historical verify nhn agl script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-010/verify-real-modes.py` | Historical verify real modes script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-012/verify-part1.py` | Historical verify part1 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-012/verify-part2.py` | Historical verify part2 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-012/verify-part3-ui.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-012/verify-part4.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-012/verify-part4.py` | Historical verify part4 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part1.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part1.py` | Historical verify part1 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part2.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part2.py` | Historical verify part2 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part3.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part3.py` | Historical verify part3 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part4.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-013/verify-part4.py` | Historical verify part4 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-014/verify-part1.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-014/verify-part2.py` | Historical verify part2 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-014/verify-part3.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-014/verify-part4.mjs` | Historical browser check | Historical | Inventory | — | — | No rerun |
| `doc/experiments/iteration-014/verify-part4.py` | Historical verify part4 script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-015/verify.py` | Historical verify script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-018/benchmark.py` | Historical benchmark script | Historical | Entry point scan | — | — | No rerun |
| `doc/experiments/iteration-020/backfill.py` | Historical backfill script | Historical | Entry point scan | — | — | No rerun |
| `doc/iteration/iteration-006/part3-real-unresolved.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-006/part3-synthetic-comparison.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-006/windows-probe/build.py` | Historical native build or patch | Historical | Entry point scan | — | — | No rerun |
| `doc/iteration/iteration-006/windows-probe/ompl-2.0.1-uas.1.patch` | Historical native build or patch | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-006/windows-probe/ompl-2.0.1-windows-abit.patch` | Historical native build or patch | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-006/windows-probe/probe-result.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-006/windows-probe/probe.py` | Historical native build or patch | Historical | Entry point scan | — | — | No rerun |
| `doc/iteration/iteration-006/windows-probe/wheel-artifact.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-006/windows-probe/wheel.py` | Historical native build or patch | Historical | Entry point scan | — | — | No rerun |
| `doc/iteration/iteration-007/connected-real-validation.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-007/independent-verification.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-007/real-validation.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-008/part1-evidence.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-008/part2-evidence.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-008/part3-evidence.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-008/part5-evidence-20261008.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-008/part5-evidence.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-009/evidence.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-009/ui-evidence.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `doc/iteration/iteration-011/evidence.json` | Archived experiment evidence | Historical | Inventory | — | — | No rerun |
| `frontend/.prettierrc.json` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `frontend/eslint.config.js` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `frontend/index.html` | Browser mount | UI | Inventory | explorer | — | No independent build |
| `frontend/package-lock.json` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `frontend/package.json` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `frontend/playwright.config.ts` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `frontend/playwright.smoke.config.ts` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `frontend/tsconfig.json` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |
| `frontend/vite.config.ts` | Build or runtime settings | Tooling | Inventory | CI or startup | — | No independent build |

## Test case index

Each row describes a collected test family using its source name or browser title. Counts include parameter combinations. The paths and lines identify the exact assertions and fixture conditions. Numeric settings list explicit tolerance keywords where present. Other assertions use the local test expression or framework default. The index records regression scope. V1–V6 provide the independent comparisons.

<details>
<summary>Backend case families, 477 collected cases across 40 files</summary>

| Test file and line | Condition or property under test | Cases | Explicit tolerance arguments |
|---|---|---:|---|
| `test_abitstar.py:66` | unavailable and preflight | 1 | — |
| `test_abitstar.py:82` | invalid budget | 4 | — |
| `test_abitstar.py:87` | unassessed and expired preparation | 1 | — |
| `test_abitstar.py:99` | saved snapshot entrypoint and unresolved policy | 1 | — |
| `test_abitstar.py:118` | actual detour callbacks and independent revalidation | 1 | abs_tol=1e-06 |
| `test_abitstar.py:161` | cancellation during native search and impossible wall | 1 | — |
| `test_abitstar.py:179` | zero length and concurrent independent tasks | 1 | — |
| `test_abitstar.py:196` | approximate candidate is never success and final validation failure | 1 | — |
| `test_abitstar.py:231` | actual final validator rejects obstacle crossing | 1 | — |
| `test_abitstar_seed.py:17` | seed controls validate uint32 and algorithm | 1 | — |
| `test_abitstar_seed.py:28` | seed is applied and isolated even when solves fail | 1 | — |
| `test_acquisition.py:26` | invalid bounds | 7 | — |
| `test_acquisition.py:32` | acquisition preserves identity and bbox order | 2 | — |
| `test_acquisition.py:50` | network and malformed response are not empty success | 2 | — |
| `test_acquisition.py:56` | empty matches are valid | 1 | — |
| `test_api.py:31` | list details features and downloads | 1 | — |
| `test_api.py:51` | all tag costs analyze standalone features | 1 | — |
| `test_api.py:68` | missing and invalid dataset ids | 1 | — |
| `test_api.py:75` | corrupt dataset has explicit error | 1 | — |
| `test_api.py:84` | empty dataset and missing root | 1 | — |
| `test_api.py:93` | building analysis is opt in and preserves downloads | 1 | — |
| `test_api.py:115` | manifest malformed is reported | 1 | — |
| `test_api.py:123` | external symlink is not exposed (skipped) | 1 | — |
| `test_api.py:136` | missing query bounds is reported | 1 | — |
| `test_cli.py:10` | fetch then inspect without network | 1 | — |
| `test_cli.py:46` | invalid bounds fail before network | 1 | — |
| `test_cli.py:70` | existing output fails before network | 1 | — |
| `test_cli.py:93` | malformed manifest cli exits cleanly | 1 | — |
| `test_cli.py:99` | cancelled inspection exits cleanly | 1 | — |
| `test_costs.py:14` | independent layers include nonbuildings and keep flags separate | 1 | — |
| `test_costs.py:49` | paper examples | 5 | — |
| `test_costs.py:58` | absent buildings are not assigned zero | 6 | — |
| `test_costs.py:62` | unknown and known medium are distinct | 1 | — |
| `test_costs.py:73` | obstruction is independent of numeric cost | 1 | — |
| `test_costs.py:83` | other tags do not change building cost or infer use | 1 | — |
| `test_costs.py:106` | multiple values preserve unknown and obstruction evidence | 1 | — |
| `test_costs.py:124` | transcription corrections are explained | 4 | — |
| `test_costs.py:133` | summary and source preservation | 1 | — |
| `test_costs.py:161` | config has unique categories and valid costs | 1 | — |
| `test_experiment.py:32` | repeatable reload native values and heights | 1 | — |
| `test_experiment.py:70` | invalid mission | 10 | — |
| `test_experiment.py:78` | corruption and path escape | 1 | — |
| `test_experiment.py:91` | missing payload and unregistered raster | 1 | — |
| `test_experiment.py:99` | invalid raster resolution and crs | 1 | — |
| `test_experiment.py:111` | dipul empty null crs truncation duplicate and axis order | 1 | — |
| `test_experiment.py:137` | api layers height legacy and bounds | 1 | — |
| `test_experiment.py:167` | cli offline inspection and resume refuses complete | 1 | — |
| `test_external_acquisition.py:13` | bounded acquisition and explicit verified resume | 1 | — |
| `test_external_acquisition.py:63` | resume rejects changed config or bytes | 1 | — |
| `test_flight_interval.py:83` | elapsed utc time fractional midnight and dst | 5 | — |
| `test_flight_interval.py:87` | actual detour expands interval without reloading or second search | 1 | — |
| `test_flight_interval.py:114` | notice activating during detour rejects candidate | 1 | — |
| `test_flight_interval.py:136` | evidence expiring during flight cannot retain permission | 1 | — |
| `test_flight_interval.py:159` | zero length is instantaneous but endpoint is checked | 1 | — |
| `test_flight_interval.py:185` | automatic native and graph compatibility | 3 | — |
| `test_flight_interval.py:202` | bounded nonconvergence and one shared search budget | 2 | — |
| `test_flight_interval.py:226` | search budget limits for automatic requests | 1 | — |
| `test_flight_interval.py:234` | shared request deadline releases terrain | 1 | — |
| `test_flight_interval.py:254` | invalid automatic inputs are rejected | 6 | — |
| `test_flight_interval.py:261` | auto api and explicit compatibility | 1 | — |
| `test_flight_interval.py:294` | automatic preview is provisional and matches verified interval | 1 | — |
| `test_grid.py:10` | grid validation and rebuild | 1 | — |
| `test_grid.py:30` | bad size | 5 | — |
| `test_grid.py:35` | vertical applicability is conditional | 1 | — |
| `test_grid_contract.py:17` | population transfer preserves counts and outside support | 1 | abs=1e-05 |
| `test_grid_contract.py:38` | grid edges lengths limits and exact connectors | 1 | — |
| `test_grid_contract.py:58` | api grid cache revalidates sources and mission | 1 | — |
| `test_grid_contract.py:84` | zone crossed between centers is reported | 1 | — |
| `test_logbook.py:15` | regional api logbook and export | 1 | — |
| `test_logbook.py:65` | logbook appends evidence to existing database | 1 | — |
| `test_logbook.py:98` | concurrent attempts and interruption | 1 | — |
| `test_logbook.py:119` | storage failure is reported by api | 1 | — |
| `test_logbook.py:127` | regional cli shares configured logbook | 1 | — |
| `test_monotone_arrival_aware.py:11` | midnight front agrees with reference | 2 | — |
| `test_monotone_arrival_aware.py:24` | missing density and capped search | 1 | — |
| `test_ofm.py:26` | default region matches the saved eight site study | 1 | — |
| `test_ofm.py:37` | region selection retains height references and unresolved geometry | 1 | — |
| `test_ofm.py:58` | offline rebuild preserves derivatives and refuses overwrite | 1 | — |
| `test_ofm.py:74` | rejects malformed or entity xml | 2 | — |
| `test_ofm.py:79` | conflicting duplicate semantics are quarantined | 1 | — |
| `test_ofm.py:100` | publication cycle and url validation | 1 | — |
| `test_ofm.py:113` | api independence exports and corruption failure | 1 | — |
| `test_ofm.py:132` | standalone export escapes source text and does not overwrite | 1 | — |
| `test_ofm.py:144` | manifest file inventory cannot escape snapshot | 1 | — |
| `test_ofm.py:154` | download limit and redirect host are enforced | 1 | — |
| `test_ofm.py:182` | empty aerodrome layer is valid without region expansion | 1 | — |
| `test_ofm.py:199` | unsupported schema cannot create a completed snapshot | 1 | — |
| `test_osm_display.py:60` | preparation summary and originals | 1 | — |
| `test_osm_display.py:87` | spatial queries agree with independent intersections | 5 | — |
| `test_osm_display.py:103` | categories unique ids and clamped coverage | 1 | — |
| `test_osm_display.py:114` | overview counts each drawable object once | 1 | — |
| `test_osm_display.py:138` | query budgets are explicit not false complete | 4 | — |
| `test_osm_display.py:149` | warm catalog and queries never full load or rehash | 1 | — |
| `test_osm_display.py:164` | source corruption and metadata changes cannot return stale verified data | 1 | — |
| `test_osm_display.py:178` | restart verifies cache and corruption requires explicit refresh | 1 | — |
| `test_osm_display.py:191` | partial build and prepare lock are not ready | 1 | — |
| `test_osm_display.py:203` | rule change invalidates display | 1 | — |
| `test_osm_display.py:210` | source changed during query is rejected | 1 | — |
| `test_osm_display.py:225` | api validation readiness sparse legacy and catalog | 1 | — |
| `test_osm_display.py:270` | bounded query capacity | 1 | — |
| `test_osm_display.py:283` | cli preparation and reuse | 1 | — |
| `test_osm_display.py:293` | bounds and geometry header validation | 1 | — |
| `test_osm_display.py:299` | corrupt cache api does not leak paths | 1 | — |
| `test_osm_display.py:311` | same size source edit with restored mtime invalidates checksum | 1 | — |
| `test_osm_display.py:326` | empty source produces ready empty display | 1 | — |
| `test_osm_display_costs.py:63` | compact and detail agree with existing demo | 4 | — |
| `test_osm_display_costs.py:94` | cost flags stay independent and membership is not classification | 1 | — |
| `test_osm_display_costs.py:117` | diagnostics remain inspectable without source repair | 2 | — |
| `test_osm_display_costs.py:128` | warm costs and details use indexed reads | 1 | — |
| `test_osm_display_costs.py:144` | cost queries keep resource limits | 1 | — |
| `test_osm_display_costs.py:153` | geometry budget does not prevent tag diagnostic inspection | 1 | — |
| `test_osm_display_costs.py:170` | detail expansion and response budgets are explicit | 1 | — |
| `test_osm_display_costs.py:185` | api cost style ids and detail errors | 1 | — |
| `test_osm_display_costs.py:214` | schema upgrade requires explicit preparation | 1 | — |
| `test_osm_display_costs.py:222` | source changed during detail is rejected | 1 | — |
| `test_paper_risk.py:36` | paper weights have hand computed 235 objective | 1 | — |
| `test_paper_risk.py:51` | natural fallback and lines are rasterized without invented width | 1 | — |
| `test_paper_risk.py:62` | duplicate overlap max background and provisional score | 1 | — |
| `test_paper_risk.py:76` | shared edge selects one fused cell and preserves components | 1 | — |
| `test_paper_risk.py:89` | unknown corner zero length and invalid source are not background | 1 | — |
| `test_paper_risk.py:103` | points use one stable cell and deadline is bounded | 1 | — |
| `test_paper_risk.py:113` | 150m population has independent identity and preserves 250m | 1 | abs=0.001 |
| `test_paper_risk.py:133` | batched native intersections match independent scalar aggregation | 2 | — |
| `test_paper_risk.py:154` | road or landuse alone changes route choice | 4 | abs=1e-05 |
| `test_paper_risk.py:227` | independent validation rejects changed component | 4 | — |
| `test_pedestrian_assignment.py:20` | standalone d0 replays saved demand and preserves coverage | 1 | — |
| `test_pedestrian_assignment.py:168` | stratified selection scales each band and obeys the limit | 6 | — |
| `test_pedestrian_assignment.py:200` | equal band quotas rotate extra slots and refill empty bands | 1 | — |
| `test_pedestrian_attractiveness.py:13` | shopping facility scores reconcile without double counting | 1 | — |
| `test_pedestrian_attractiveness.py:52` | point can use unambiguous named building | 1 | — |
| `test_pedestrian_attractiveness.py:72` | retail site polygon is not floor area | 1 | — |
| `test_pedestrian_attractiveness.py:95` | full profile uses type specific size and one primary purpose | 1 | — |
| `test_pedestrian_exposure.py:35` | public timing partitions a day and credits window overlap | 1 | — |
| `test_pedestrian_exposure.py:50` | spatial allocation reconciles outdoor covered outside and unavailable | 1 | — |
| `test_pedestrian_exposure.py:83` | capture keeps repeated covered and outside walking segments | 1 | — |
| `test_pedestrian_exposure.py:114` | candidate cap uses network distance and deterministic ties | 1 | — |
| `test_pedestrian_exposure.py:138` | municipal allocations distinguish partial and missing population | 2 | — |
| `test_pedestrian_exposure.py:201` | walking demand factor requires a positive finite number | 4 | — |
| `test_pedestrian_exposure.py:206` | preparation links default and exports alternative bundle | 1 | — |
| `test_pedestrian_exposure.py:315` | cell adjustment applies before merging walk origins | 1 | — |
| `test_pedestrian_exposure.py:422` | standalone h cli rejects reserved models before preparation | 1 | — |
| `test_pedestrian_exposure.py:439` | precomputed api uses common scale and reports stale or missing product | 1 | — |
| `test_pedestrian_exposure_stage.py:20` | joint profile accounts for walking across midnight and rejects bad densities | 1 | — |
| `test_pedestrian_exposure_stage.py:45` | e0 custom profile preserves ledger and serializes actual model | 1 | — |
| `test_pedestrian_exposure_stage.py:122` | exposure cli rejects reserved model before loading assignment | 1 | — |
| `test_pedestrian_routing.py:15` | shared boundary overlap cannot hide uncovered length | 1 | — |
| `test_pedestrian_routing.py:41` | half open berlin departure windows | 7 | — |
| `test_pedestrian_routing.py:54` | trade off and independent coverage | 6 | — |
| `test_pedestrian_walking_rates.py:35` | invalid municipal rate csv | 12 | — |
| `test_pedestrian_walking_rates.py:42` | h0 cli requires exactly one rate source | 1 | — |
| `test_pedestrian_walking_rates.py:57` | csv h0 reconciles boundary cells and records the rate source | 1 | — |
| `test_planning_controls.py:34` | compatible default and weighted detour | 1 | — |
| `test_planning_controls.py:58` | api parameters exports and unresolved | 1 | — |
| `test_planning_controls.py:92` | cli controls and no overwrite | 1 | — |
| `test_planning_controls.py:120` | unavailable comparison and budget limits | 1 | — |
| `test_planning_controls.py:148` | comparison rejects corrupted costs and wrong endpoints | 1 | — |
| `test_planning_controls.py:177` | native comparison and distance without risk assessment | 1 | — |
| `test_planning_controls.py:190` | callback lifetime does not retain owner | 1 | — |
| `test_planning_controls.py:201` | native cli stdout is json | 1 | — |
| `test_population_costs.py:65` | uniform 100 to 625 and actual clipped area | 1 | — |
| `test_population_costs.py:76` | nonuniform fractional intersections conserve counts | 1 | — |
| `test_population_costs.py:88` | nodata partial and outside support are unknown | 1 | — |
| `test_population_costs.py:103` | exact bin boundaries and their adjacent floats | 2 | — |
| `test_population_costs.py:117` | full study reference identity subsets and defensive copies | 1 | abs=0.001 |
| `test_population_costs.py:147` | zero study and no complete cells | 2 | — |
| `test_population_costs.py:156` | invalid source values and window budget | 1 | — |
| `test_population_costs.py:167` | source verification before cache and policy identity | 1 | — |
| `test_population_costs.py:182` | bounds and rule changes invalidate cached population | 1 | — |
| `test_population_costs.py:198` | population cache evicts third study without changing rebuilt reference | 1 | — |
| `test_population_costs.py:216` | preparation limits cancel and display limits | 1 | — |
| `test_population_costs.py:237` | api bounds source verification and unchanged inspection contract | 1 | — |
| `test_population_routing.py:65` | length times class diagonals repeated traversal and zero | 1 | abs=1e-05 |
| `test_population_routing.py:85` | shared edge maximum counted once and unknown point touch | 1 | — |
| `test_population_routing.py:103` | missing or outside population cannot be filled by building background | 1 | — |
| `test_population_routing.py:170` | calculable route choice threshold | 2 | abs=1e-05 |
| `test_population_routing.py:197` | regional distance population is separate and changes route | 1 | — |
| `test_population_routing.py:222` | regional risk has fixed weights and cannot double count population | 3 | — |
| `test_population_routing.py:251` | inactive population skips preparation and hidden invalid weight | 1 | — |
| `test_population_routing.py:273` | unknown endpoint zero route and resource limit | 1 | — |
| `test_population_routing.py:293` | failed population validation clears all costs | 1 | — |
| `test_population_routing.py:317` | api controls and failure exports | 1 | — |
| `test_population_routing.py:348` | native population costs and budget | 1 | — |
| `test_population_routing.py:373` | objective overflow and deadline | 1 | — |
| `test_population_routing.py:382` | corridor retries keep one population reference | 1 | — |
| `test_population_routing.py:407` | unknown edges are not reported as proven infeasibility | 1 | — |
| `test_population_routing.py:425` | automatic duration preserves population identity and costs | 1 | — |
| `test_population_routing.py:457` | automatic nonconvergence retains population diagnostics | 1 | — |
| `test_population_routing.py:497` | population preparation uses deadline even on warm cache | 1 | — |
| `test_population_routing.py:507` | explicit timeout preserves request metadata and closes sources | 1 | — |
| `test_population_routing.py:533` | cli population controls match core | 1 | — |
| `test_regional.py:60` | population area weighting zero missing and crossed cells | 1 | — |
| `test_regional.py:75` | population line is crossed cells not area population | 1 | — |
| `test_regional.py:85` | population preview is native and preserves missing | 1 | — |
| `test_regional.py:96` | population grid edge queries include both adjacent cells | 1 | — |
| `test_regional.py:106` | regional population api queries and invalid geometry | 1 | — |
| `test_regional.py:167` | terrain bounds include peak away from endpoints and unknown | 1 | — |
| `test_regional.py:184` | vertical altitude units boundaries and datum | 1 | — |
| `test_regional.py:216` | building height is not inferred from levels | 7 | — |
| `test_regional.py:255` | complete motion and endpoint connectors cross building | 1 | — |
| `test_regional.py:270` | safety buffer and height exclusion preserve exact endpoint | 1 | — |
| `test_regional.py:283` | soft risk remains separate from obstacles and ghsl | 1 | — |
| `test_regional.py:300` | invalid geometry stays diagnostic and blocks risk support | 1 | — |
| `test_regional.py:325` | zone assessment is scoped and requires evidence | 1 | — |
| `test_regional.py:348` | scenario requires explicit time and valid bounds | 1 | — |
| `test_regional.py:359` | bounded terrain requests and verified resume | 1 | — |
| `test_regional.py:402` | terrain interruption preserves bytes and explicit resume | 1 | — |
| `test_regional.py:444` | constraint layers keep obstacles separate from region uncertainty | 1 | — |
| `test_regional.py:475` | constraint layer api rejects path and unknown controls | 1 | — |
| `test_regional.py:489` | research height requires explicit estimate and preserves known obstacles | 1 | — |
| `test_regional.py:507` | derived geometry localizes points and keeps original strict gate | 1 | — |
| `test_regional.py:543` | repaired polygon retains known height and source receipt | 1 | — |
| `test_regional.py:575` | terrain catalog does not advertise incomplete or unsafe sources | 1 | — |
| `test_regional_routing.py:129` | weighted graph agreement and distance baseline | 1 | — |
| `test_regional_routing.py:149` | unresolved and blocked preflight | 3 | — |
| `test_regional_routing.py:158` | native shared checker and validation | 1 | — |
| `test_regional_routing.py:180` | pedestrian routes keep exact coordinates and weights | 9 | — |
| `test_regional_routing.py:230` | standalone o0 uses explicit version and respects missing density | 1 | — |
| `test_regional_routing.py:370` | invalid pedestrian weights | 3 | — |
| `test_regional_routing.py:381` | grid limit and inputs | 1 | — |
| `test_regional_routing.py:389` | subdivision checks entire motion | 1 | — |
| `test_regional_routing.py:399` | api and cli share core | 2 | abs=1e-08 |
| `test_regional_routing.py:482` | independent validation rejects corruption | 1 | — |
| `test_regional_routing.py:496` | speed changes only time and same site | 1 | — |
| `test_regional_routing.py:506` | preparation deadline is explicit | 1 | — |
| `test_regional_routing.py:513` | native unavailability and zero budget | 1 | — |
| `test_regional_routing.py:530` | explicit endpoint override is validated and exported | 1 | — |
| `test_regional_routing.py:543` | corridor expands after no path and reports attempts | 1 | — |
| `test_research_planning.py:28` | strict readiness precedes zero budget and native import | 3 | — |
| `test_research_planning.py:48` | research routes match and cached strict grid is unchanged | 1 | — |
| `test_research_planning.py:76` | research retains obstacles terrain and corner checks | 1 | — |
| `test_research_planning.py:93` | search budget is not reduced by preparation | 1 | — |
| `test_research_planning.py:123` | api mode validation and export | 1 | — |
| `test_research_planning.py:137` | nonpolygon building policy is explicit and preserves diagnostics | 1 | — |
| `test_research_planning.py:165` | unassessed grid connector reports local reason before search | 1 | — |
| `test_restrictions.py:75` | assessments expire change source and do not grant transit | 1 | — |
| `test_restrictions.py:94` | reviewed notice time height boundaries and unsupported schedule | 1 | — |
| `test_restrictions.py:128` | active notice prohibition cannot be downgraded by an allowance | 4 | — |
| `test_restrictions.py:147` | profiles are immutable and integrity checked | 1 | — |
| `test_restrictions.py:174` | profile api revisions and validation | 1 | — |
| `test_restrictions.py:198` | empty temporary response and source age never certify completeness | 1 | — |
| `test_restrictions.py:216` | invalid and unreviewed notices are rejected | 1 | — |
| `test_restrictions.py:238` | official acquisition preserves originals and requires review | 1 | — |
| `test_restrictions.py:350` | full motion and map policy separate from prohibition | 1 | — |
| `test_restrictions.py:365` | saved profile is applied to real api routing and expires | 1 | — |
| `test_restrictions.py:429` | explicit nhn agl comparison uses aircraft height and keeps source | 4 | — |
| `test_restrictions.py:465` | nhn uncertainty full motion and unknown support are not bypassed | 1 | — |
| `test_restrictions.py:506` | reviewed msl notice blocks with nhn assumption | 1 | — |
| `test_restrictions.py:544` | invalid nhn reference controls are rejected | 4 | — |
| `test_restrictions.py:553` | three algorithms avoid zone with independent geometry | 3 | — |
| `test_risk.py:48` | hand calculated lengths and subdivision | 1 | — |
| `test_risk.py:61` | overlap maximum duplicates and background not added under buildings | 1 | — |
| `test_risk.py:72` | unknown support default classification and obstruction only | 1 | — |
| `test_risk.py:84` | point support zero length and outside domain | 1 | — |
| `test_risk.py:93` | invalid and nonpolygon buildings are explicit | 1 | — |
| `test_risk.py:108` | invalid configuration | 16 | — |
| `test_risk.py:113` | weighted search admissible heuristic and separate distance | 1 | — |
| `test_risk.py:125` | buffered partial overlap complete motion and boundary | 1 | — |
| `test_risk.py:144` | clearance circle approximation is conservative | 1 | — |
| `test_risk.py:156` | overflow and result provenance isolation | 1 | — |
| `test_risk.py:172` | full route risk detour connectors and oracle | 1 | — |
| `test_risk.py:202` | risk missing support and zero route flags | 1 | — |
| `test_risk.py:215` | snapshot cache identity and integrity before cache | 1 | — |
| `test_risk.py:238` | real policy stays unresolved with explicit background | 1 | — |
| `test_routing.py:68` | hand calculated cardinal diagonal and equal cost alternatives | 2 | — |
| `test_routing.py:79` | forced detour disconnection and resource limit | 1 | — |
| `test_routing.py:91` | route exact endpoints length and zero | 1 | abs=1e-06 |
| `test_routing.py:112` | thin crossing boundary contact and diagonal corner | 1 | — |
| `test_routing.py:131` | unresolved and invalid endpoints even when equal | 1 | — |
| `test_routing.py:146` | bad edge weight rejected | 4 | — |
| `test_routing.py:151` | synthetic api export repeatability resolution and integrity | 1 | abs=1e-06 |
| `test_routing.py:181` | real fixture cannot be promoted and exports explicit failure | 1 | — |
| `test_routing.py:194` | synthetic blockage and cli | 1 | — |
| `test_routing.py:213` | missing synthetic terrain remains unresolved | 1 | — |
| `test_sample.py:11` | offline sample roundtrip and api | 1 | — |
| `test_scenario_layers.py:13` | parallel scenario preparation is rejected and slot reopens | 1 | — |
| `test_scenario_layers.py:45` | failed scenario preparation releases slot | 1 | — |
| `test_static_experiments.py:25` | analytic checker rejects cost and endpoint corruption | 1 | — |
| `test_static_experiments.py:38` | boundary expansion changes feasibility without moving endpoints | 1 | — |
| `test_static_experiments.py:49` | speed changes only estimates for deterministic graph | 1 | — |
| `test_static_experiments.py:64` | failure summary has no successful variation or graph agreement | 1 | — |
| `test_static_experiments.py:79` | summary rejects graph disagreement | 1 | — |
| `test_static_experiments.py:91` | speed sweep preserves previous records and signs changed metadata | 1 | — |
| `test_storage.py:32` | roundtrip preserves tags identity geometry crs | 1 | — |
| `test_storage.py:47` | empty dataset roundtrip | 1 | — |
| `test_storage.py:56` | sparse tags preserve unknown values without null column expansion | 1 | — |
| `test_storage.py:73` | corrupted dataset is rejected | 1 | — |
| `test_storage.py:82` | metadata count mismatch is rejected | 1 | — |
| `test_storage.py:93` | duplicate identity rejected before output | 1 | — |
| `test_storage.py:114` | malformed manifest is rejected | 9 | — |
| `test_storage.py:127` | malformed stored tags are rejected | 3 | — |
| `test_study.py:89` | hannover region covers every site and chunks partition it | 1 | abs=1e-10, rel=0 |
| `test_study.py:115` | mission parameter validation | 5 | — |
| `test_study.py:122` | acquire offline inspection rebuild and original integrity | 1 | — |
| `test_study.py:153` | resume and cache do not redownload and refuse changed inputs | 1 | — |
| `test_study.py:184` | overpass error never marks snapshot complete | 1 | — |
| `test_study.py:199` | dipul pagination rejects duplicate and unknown counts | 1 | — |
| `test_study.py:229` | ghsl wrong tile coverage is rejected | 1 | — |
| `test_study.py:239` | failed derivation can rebuild offline from progress | 1 | — |
| `test_study.py:257` | inspection rejects changed scope and missing layer | 1 | — |
| `test_study.py:276` | bounded transport retry records actual mirror and preserves partial | 1 | — |
| `test_study.py:321` | interrupted transfer never publishes final payload | 1 | — |
| `test_study.py:351` | adaptive subdivision preserves full coverage and can rebuild | 1 | — |
| `test_study.py:376` | gdal osm parser retains source tags and way identity | 1 | — |
| `test_study.py:409` | publisher osm workflow checksum coverage and offline rebuild | 1 | — |
| `test_study_catalog.py:13` | catalog is bounded unverified metadata and full inspection stays default | 1 | — |
| `test_version.py:9` | release versions agree | 1 | — |
| `test_yao_route_integration.py:11` | reference exposure switches at window boundary and keeps missing coverage | 1 | — |
| `test_yao_route_integration.py:28` | static pareto returns tradeoff and ignores unscored edge | 1 | — |

</details>

<details>
<summary>Browser and smoke test cases, 83 total</summary>

| Frontend path and line | Behavior exercised |
|---|---|
| `tests/explorer.spec.ts:94` | layers use union counts, features remain usable without basemap, tags are safe |
| `tests/explorer.spec.ts:123` | downloads are complete even when a layer is hidden, mobile fits viewport |
| `tests/explorer.spec.ts:155` | handles missing data |
| `tests/explorer.spec.ts:155` | handles empty data |
| `tests/explorer.spec.ts:155` | handles corrupt data |
| `tests/explorer.spec.ts:155` | handles error data |
| `tests/explorer.spec.ts:169` | actionable network response with retry |
| `tests/explorer.spec.ts:169` | actionable html response with retry |
| `tests/explorer.spec.ts:189` | failed or HTML download is reported and does not download a bogus file |
| `tests/flight-time.spec.ts:11` | departure-only request uses actual cruise arrival, completed assessment refreshes layers and export |
| `tests/flight-time.spec.ts:50` | cruise arrival crosses UTC/calendar boundaries from 2026-03-29T01:59:30 |
| `tests/flight-time.spec.ts:50` | cruise arrival crosses UTC/calendar boundaries from 2026-10-07T23:59:30 |
| `tests/flight-time.spec.ts:57` | fallback offset and fractional arrival formatting use the returned instant |
| `tests/flight-time.spec.ts:62` | a 0 m route preserves zero or fractional cruise duration |
| `tests/flight-time.spec.ts:62` | a 1000 m route preserves zero or fractional cruise duration |
| `tests/flight-time.spec.ts:82` | invalid complete-interval metadata and failed routes never display an ETA |
| `tests/flight-time.spec.ts:99` | a delayed route cannot restore old arrival after endpoint edits |
| `tests/flight-time.spec.ts:111` | route planning waits for in-flight preview preparation instead of overlapping it |
| `tests/osmStyles.spec.ts:6` | overlapping category precedence matches the demo and follows visibility |
| `tests/osmStyles.spec.ts:14` | known costs, provisional mixed costs and costless/excluded scores retain demo colors |
| `tests/osmStyles.spec.ts:23` | selected category score alone controls cost outlines, gray dashes and fill |
| `tests/pedestrian-exposure.spec.ts:5` | outdoor pedestrian layer shows the public estimate, shared scale and coverage states |
| `tests/pedestrian-exposure.spec.ts:77` | Hannover opens in weighted pedestrian mode with exact endpoints and a configurable native budget |
| `tests/population-costs.spec.ts:5` | population class layer retries, caches visibility, clears selection and replaces native green bins |
| `tests/population-costs.spec.ts:36` | bounded display follows the viewport while preserving full-study thresholds |
| `tests/population-costs.spec.ts:58` | initial map movement and hide/show preserve a slow first preparation |
| `tests/population-costs.spec.ts:82` | five colored risk classes and gray NoData render together on desktop and mobile |
| `tests/population-routing.spec.ts:55` | population defaults off, enabling clears route/ETA without solving or loading display data |
| `tests/population-routing.spec.ts:77` | distance plus population displays separate effective costs and exports the displayed result |
| `tests/population-routing.spec.ts:113` | empty/negative weights block active submission, hidden values are ignored, and zero stays inactive |
| `tests/population-routing.spec.ts:136` | risk directly uses fixed fusion with research and zero background defaults |
| `tests/population-routing.spec.ts:173` | editing population checkbox cancels a delayed solve and prevents stale route/ETA |
| `tests/population-routing.spec.ts:173` | editing population weight cancels a delayed solve and prevents stale route/ETA |
| `tests/population-routing.spec.ts:196` | unresolved population is diagnostic only, failed export has no geometry or measured costs |
| `tests/population-routing.spec.ts:212` | population controls fit mobile and preserve the selected weight across objective changes |
| `tests/regional-controls.spec.ts:44` | first enable loads shared data, ten visibility and fold cycles use the cache |
| `tests/regional-controls.spec.ts:80` | one preparation at a time and late results cannot replace the newest scenario |
| `tests/regional-controls.spec.ts:100` | a result finishing while hidden is retained, valid empty results are cached |
| `tests/regional-controls.spec.ts:118` | failed preparation offers retry and is never cached as an empty success |
| `tests/regional-controls.spec.ts:127` | GHSL cells remain cached across visibility and group folding without requiring a scenario |
| `tests/regional-controls.spec.ts:144` | endpoint modes have study bounds, active coordinates, isolated layout and matching export |
| `tests/regional-details.spec.ts:5` | OSM source facts preserve heights, address, independent costs, defaults and safely nested original tags |
| `tests/regional-details.spec.ts:44` | missing OSM facts remain absent rather than becoming measured zeroes or supplied costs |
| `tests/regional-details.spec.ts:55` | 250 m GHSL zero has ordinal colors, density, epoch and support |
| `tests/regional-details.spec.ts:55` | 250 m GHSL positive lowest class has ordinal colors, density, epoch and support |
| `tests/regional-details.spec.ts:55` | 250 m GHSL NoData has ordinal colors, density, epoch and support |
| `tests/regional-details.spec.ts:55` | 250 m GHSL highest class has ordinal colors, density, epoch and support |
| `tests/regional-details.spec.ts:86` | DIPUL assessment separates policy, original limits, scoped height/time and nested provenance |
| `tests/regional-details.spec.ts:115` | missing DIPUL limits never imply zero height, and color help explains display changes and overview limits |
| `tests/regional-details.spec.ts:130` | derived building findings retain source identity, clearance and a validated original-object link |
| `tests/regional-osm.spec.ts:192` | overview, category colors, original tags and independent route updates |
| `tests/regional-osm.spec.ts:241` | bounded detail falls back to labelled overview, diagnostic originals remain inspectable |
| `tests/regional-osm.spec.ts:276` | readiness, structured capacity errors, retry and snapshot mismatch never masquerade as empty |
| `tests/regional-osm.spec.ts:317` | obsolete requests, empty view, category changes and outside coverage |
| `tests/regional-osm.spec.ts:365` | cached views still recheck readiness, closing details rejects late original-object responses |
| `tests/regional-selection.spec.ts:4` | selection outlines preserve map layout, hit testing and focus, popup close and fold keep selection |
| `tests/regional-selection.spec.ts:45` | OSM, DIPUL and GHSL replace one shared selection without extra loads, mobile uses one sheet |
| `tests/regional-selection.spec.ts:82` | late original details cannot overwrite a new selection, geometry diagnostics have no invented outline |
| `tests/regional-selection.spec.ts:103` | aggregate cells are labelled, zoom to objects, and object selection survives a small pan only while present |
| `tests/regional-selection.spec.ts:126` | changed original identity clears selected geometry and reports the stale source |
| `tests/regional-selection.spec.ts:139` | dataset refresh removes old selection and its popup without map cleanup errors |
| `tests/regional-selection.spec.ts:152` | a changed display snapshot clears the old selection before replacement geometry arrives |
| `tests/regional-selection.spec.ts:184` | selected line follows original geometry instead of a bounding rectangle |
| `tests/regional-selection.spec.ts:184` | selected multipart with hole follows original geometry instead of a bounding rectangle |
| `tests/regional.spec.ts:5` | regional controls preserve weighted defaults, invalidate results and export without another solve |
| `tests/regional.spec.ts:53` | eight catalog endpoints, independent layers, successful route export and parameter invalidation |
| `tests/restrictions.spec.ts:4` | default research policy, saved evidence revision, scoped request and invalidation |
| `tests/route-recovery.spec.ts:4` | scenario validation, explicit research assumptions and endpoint selection reach the API |
| `tests/scenarioTime.spec.ts:4` | Berlin wall time handles both offsets and rejects impossible or ambiguous dates |
| `smoke/external.spec.ts:3` | external native layers preserve zero, unknown, source IDs and OSM behavior |
| `smoke/grid.spec.ts:3` | constraint grid rebuilds and exposes cell and connector uncertainty |
| `smoke/ofm.spec.ts:5` | independent OFM preview preserves references, source text, layers and exports |
| `smoke/ofm.spec.ts:46` | downloaded OFM preview opens offline with details and no source-script execution |
| `smoke/panels.spec.ts:3` | feature panels remain available, auto-open for selections and collapse independently |
| `smoke/panels.spec.ts:38` | main panels fold without hiding the map or losing planner inputs and results |
| `smoke/planning.spec.ts:3` | weighted controls reach the API and export the displayed result without another solve |
| `smoke/planning.spec.ts:38` | ABIT* zero budget is explicit and exports no successful geometry |
| `smoke/planning.spec.ts:57` | comparison recomputes comparable costs and supports mobile and report export |
| `smoke/planning.spec.ts:96` | research mode explains readiness, exports assumptions and invalidates results on mode change |
| `smoke/roundtrip.spec.ts:4` | standalone road, land use and natural costs switch independently |
| `smoke/roundtrip.spec.ts:47` | offline CLI sample -> real API -> map -> verified downloads |
| `smoke/roundtrip.spec.ts:94` | building costs retain tag evidence, unknowns, flags and map/table consistency |
| `smoke/routing.spec.ts:3` | route success, exact selection, export, invalidation and explicit failure |

</details>

## Prioritized remediation and verification plan

1. **P0 · F07 and F01.** Establish two separate acceptance checks for scenario reproduction and complete flight feasibility. Reject or qualify short assessments, include the graph interval in replay outputs and compare every claimed operational horizon with that interval. For the six recorded alternatives, retain the evidence above on the additional 52.04 seconds and test the same replay gate against a changing synthetic profile. If eligibility changes, invalidate affected routes and review the graph scope. Require a regression with a late notice and one with an expiring allowance.
2. **P1 · F12, F13 and F06.** Match HDEO run receipts to exact input SHA-256 values, source versions, H0 rate basis, objectives and time settings. Validate existing payload checksums on reuse. Test a same-length substitution and two writers publishing the same descriptor. Recover the original producer records before assigning historical effects to a specific implementation.
3. **P1 · F04, F05 and F09.** Round-trip fractional scores, null population shares and deliberately compensating segment errors from H through profiled E and the compatibility exporter. Compare per-path values and per-cell support before and after the separately approved correction. Preserve the originals. Replace only proven affected derivatives.
4. **P1 · F02.** Establish reliable repeated native initialization and teardown in an isolated Windows harness. Rerun the aggregate suite and the three weight cases in one process. Keep aborts separate from assertion failures.
5. **P2 · F03, F08, F10 and F11.** Compare full and declared metric precision, test same-metadata replacement, enforce admissible lower bounds, and inspect original OSM junction identities at split structures. Obtain the missing symlink test result on a host that permits the fixture. Expand interface-only reviews before claiming exhaustive coverage.
6. **Decision on downstream results.** For each consumed artifact, preserve the original run ID and compare the affected field or eligibility set to the independently checked reference. If a changed value enters a reported result, scope a separate approved recalculation to those runs and their dependents. Matching unaffected inputs need no replacement on the evidence here. No substantive correction, regeneration or HDEO recalculation was performed.
