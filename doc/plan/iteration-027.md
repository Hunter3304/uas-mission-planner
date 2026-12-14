# Iteration 027 — F11 pedestrian network reconstruction and F12 provenance

Initial plan, December 14, 2026.

## F11 scope

Use the same frozen OSM PBF, study boundary, and projection to reconstruct an independent, traceable experimental pedestrian network. Use original OSM node references to establish topology, pedestrian access rules to determine allowed movements, and projected geometry to measure distances and positions. Preserve the historical network, configuration, and results as frozen controls. Store experimental artifacts under separate versions and paths.

The first acceptance milestone is the network and its independent validation. Retain the frozen H–D–E–O mathematical framework, destination-choice rules, parameters, and demand inputs. Leave parameter recalibration, full candidate generation, demand reallocation, exposure estimation, and route recalculation to a later research decision.

## Source evidence and architecture

The current [OSM ingestion](../../backend/src/uas_planner/acquisition/pedestrian_network.py) reads feature IDs and tags from the GeoPackage and passes road geometry and tags to the [graph builder](../../backend/src/uas_planner/core/pedestrian_exposure.py#L104). Coordinate and level keys cannot recover original node identities, node-level access tags, or way direction. The F11 audit recovered all 280,388 node IDs referenced by the 90,842 historical highway ways from the frozen PBF and checked their coordinate order against the GeoPackage. The frozen source supports identity reconstruction for the audited highway set. Inventory completeness for additional relations and feature classes remains open. See the [F11 audit](../audits/PLATFORM_CODE_AUDIT.md#f11--historical-pedestrian-topology).

1. **Preserve source references.** Read original way IDs, ordered node references, node and way tags, and coordinates from the frozen PBF. Inventory relevant relations and members and state which enter the access policy. Reconcile the road inventory and study selection against the GeoPackage. Report missing references, duplicate records, and scope differences. Keep clipping points distinct and record the source segment and position of each.
2. **Build a traceable directed multigraph.** Record the way ID, segment index, direction, endpoint node IDs, length, geometry, access decision, and shelter classification for every arc. Retain parallel edges separately. If a source node needs multiple graph states for floor or access restrictions, retain its original ID and record the basis for permitted transfers.
3. **Define the experimental interface.** Downstream consumers will need directed searches, path reconstruction by edge ID, and level-aware attachments. Validate these interfaces using small facility and origin–destination (OD) fixtures. Coordinate keys, single-edge lookups, and ground-only snapping assumptions in existing consumers are future integration points.
4. **Preserve reproducibility evidence.** Record frozen input hashes, study manifest, projection, boundary rules, parser and builder versions, and access policy. Keep source IDs and reasons for included, excluded, and ambiguous edges, transfers, and attachments. Verify baseline checksums before and after the experiment.

## Connectivity and access rules

| Case | Experimental rule |
|---|---|
| Coincident coordinates and geometric crossings | Keep distinct OSM node IDs separate. Create a junction only where the ways share a source node. |
| Shared node | Use a shared node ID to identify a candidate transfer, then apply floor, layer, and access checks. Verify same-level connections between a way endpoint and another way's interior vertex. Record conflicts and their disposition. |
| Bridges, tunnels, stairs, and ramps | Remove blanket assignment of way endpoints to ground level. Preserve source-supported same-level junctions and mapped connections between levels. Use `layer` for relative ordering and use explicit floor, entrance, ramp, or stair evidence to assess access. Preserve the source and shelter classification of overlapping segments. |
| Access | Define a public pedestrian profile and precedence for node and way tags. Enforce explicit `foot=no` for through movement and define endpoint eligibility separately. Distinguish explicit restrictions, defaults, and ambiguity. |
| Pedestrian direction | Interpret `oneway:foot` using the original way order and emit arcs in permitted directions. Ordinary vehicle one-way tags alone impose no pedestrian restriction. Record conditional direction and conveying separately. |
| Origin, facility, and entrance attachment | Determine eligibility before matching by distance. Use available entrance and floor evidence. Proximity to a bridge or tunnel alone does not establish access. Report failed and ambiguous attachments. |

**Confirmed implementation defects.** The historical graph merged some distinct source nodes with identical coordinates, split some legitimate same-level shared nodes, collapsed separate overlapping stair edges, and permitted observed movements contrary to explicit pedestrian access or direction tags.

**Source limitations and unresolved interpretations.** OSM may have missing entrances, incorrect or missing node connections, and incomplete floor or shelter tags. Declare how the study handles `private`, `customers`, `permit`, `foot=destination`, `foot=use_sidepath`, conditional access, barrier exceptions, conveying, and applicable relations. Acceptance establishes consistency with the frozen extract and declared policy. Physical access requires independent evidence.

## F11 network acceptance criteria

| Gate | Pass criterion |
|---|---|
| Source integrity | Frozen input hashes match. Each edge traces to its source way, ordered nodes, and direction. Derived vertices and transfers have recorded reasons. Report missing references and account for road inventory differences. |
| False connections and parallel structures | The two 10 m bridge and tunnel segments cannot form a 20 m through route. An unvertexed crossing creates no junction. The historical stair sequence through edge 51988 cannot switch between distinct source identities. Parallel stairs retain their individual shelter attributes. |
| Legitimate junctions | Verify same-level junctions at OSM nodes 26882835 and 267283338. Test a valid ramp or bridge approach and a conflicting level case. Use the audit probe distances as comparison evidence. The full graph can expose other legitimate paths. |
| Access and direction | Check the seven audited `foot=no` nodes with observed through traffic and test endpoint rules separately. Way 778922926 permits only the recorded pedestrian direction. Test ordinary vehicle one-way tags, tag precedence, and ambiguous cases. |
| Independent path validation | A reference search agrees on reachability and distance for the fixtures and audited OD probes within the declared tolerance. Reconcile edge direction, transfers, and length sums. Use K20 as the primary historical probe and K6 as a sensitivity check with weaker edge-sequence evidence. |
| Whole-network diagnostics | Report node and edge counts, components, access restrictions, and ambiguous cases. Sample ordinary junctions, grade-separated structures, and the study boundary. Explain unexpected fragmentation and large reachability changes before acceptance. |
| Isolation and reproducibility | Repeated builds with identical inputs and policies produce identical canonical graph records. Record build time, peak memory, artifact size, and sample query time. Verify frozen baseline checksums. Downstream recalculations are outside this milestone. |

Use the 431 K20 discrepancies and 34 conditional K6 sensitivities to select probes. Five additional K6 paths shortened in the two same-level junction tests. These figures describe observed path differences. Exposure effects and ranking changes require separate analysis.

## Later F11 impact assessment

| Stage | Controlled comparison |
|---|---|
| Candidate generation | Compare attachments, reachable candidates, distance bands, and replacements caused by candidate limits. |
| Shortest paths | Compare reachability, length, directed edge sequences, and shelter. Equal-length alternatives can traverse different cells or outdoor segments. |
| A1, destination choice, and calibration | Compare facility assignment, attachment, and attractiveness totals. Hold the choice equation, coefficients, and attractiveness rules fixed while measuring the effect of changed candidate sets and distances. Assess parameter transfer and recalibration separately. |
| Demand allocation | Keep demand inputs fixed, compare flows and unassigned demand, and reconcile total demand. |
| Exposure and optimization | Compare windowed outdoor density and coverage. Trace changes to the cells, windows, and edge costs actually used by A2 or route runs before setting recalculation scope. |

The main costs are PBF parsing and indexing, retaining directed edges and source references, and adapting existing consumers. Benchmark source loading, graph construction, and sample searches separately. Full candidate generation is a later workload.

Record topology, access, attachment, and shelter decisions separately so that changes can be attributed. Match variants on source node and facility identities. Record deterministic tie-breaking for equal-length paths and preserve unresolved OSM cases for review.

## F11 Phase 2 — v2 transfers and endpoint remediation

Keep the historical graph and experimental v1 as controls and build a separately versioned v2. Retain verified source identities, independent overlapping stairs, directed parallel edges, shelter classifications, explicit pedestrian access and direction restrictions, source traceability, and deterministic construction. Limit implementation and validation to the isolated experiment. Preserve A1, A2, HDEO, historical outputs, and the approved destination choice, attractiveness, demand, and scientific parameters. [Independent re-audit](../audits/f11-recheck/README.md)

### Shared-node transfers

1. **Parse floors and evaluate each approach pair.** Treat `0;1` and `1;0` as equivalent sets and preserve negative and unknown floors. Use `layer` for relative ordering. For a specific incoming and outgoing way at a shared source node, use way endpoints, landings, ramps, entrances, and bridge or tunnel evidence to classify the transfer as allowed, prohibited, or unresolved. Keep unspecified floors unknown. Use floor overlap as one piece of evidence. A transition between explicitly different floors needs source-supported vertical access.
2. **Prioritize transition-only failures.** Of the 2,757 additional disconnected historical OD pairs, start with the 1,723 with only missing transfers and prioritize the 553 involving only unspecified versus explicit zero floors. Distinguish intended access restrictions, missing mapping, incorrect metadata interpretation, and unresolved access. Use historical reachability for comparison. Document source evidence for each restored connection.
3. **Check specific junctions.** Check all three approaches at node `26882835`, including the explicit zero floor on way `29320720`. Check the landings of stair ways `1553635247` and `1553635249`, especially nodes `14135124076` and `14135124079`, while retaining all four source identities. Preserve the same-level tunnel connection at `267283338` and the source-supported bridge approach at `562882372`. Inspect the path and source trace for OD `109239:46576`. Use historical diagnostic distances as references.

### Endpoint and through-movement eligibility

Define origin attachment, destination attachment, through movement, and structural transfer separately. For the 8,416 unmapped historical OD pairs, distinguish multiple eligible states, explicit denial, missing endpoints, and ambiguous source identity. Retain the 150 m snapping threshold and select deterministically among states with access evidence. Record unresolved attachments. Use historical population, facility, entrance, and above- and below-ground samples for validation. A complete A1 candidate archive is outside this phase.

### Independent validation and acceptance

- Test required and forbidden way-to-way movements, including the third approach at a shared junction, stair landings, same-level tunnels, bridge approaches, incompatible floors, restricted endpoints, and shelter on parallel edges. Compare reachability and distance with independent searches at a tolerance of `1e-7 m`.
- Recheck the 431 flagged K20 paths, 34 K6 sensitivities, and additional 21 K20 and five K6 split-junction probes. Review the 2,757 additional disconnected pairs and 8,416 unmapped pairs. Screen all 206,601 K20 pairs for reachability and report crossings of the 5,000 m limit on distance-tested samples.
- Compare the frozen graph, experimental v1, and experimental v2 side by side. Record physical arcs, transfers, components, reachability, endpoint classes, distance changes, and unresolved cases. Retain source and artifact hashes, versions, commands, per-path comparison records, and source evidence for transfers. Preserve original audit evidence and distinguish implementation fixes from new modeling assumptions.
- Implement approach transfers and junction checks first, then endpoint matching, then the full reachability comparison. Base any recommendation for controlled A1 integration on both structural and endpoint evidence. Aggregate reachability and the original defect checks alone are insufficient for acceptance.

## F12 — Source-to-output provenance for future A1 releases

### Scope and first deliverable

Make future A1 packages verifiable from the delivered tables back to the actual source data, intermediate products, execution code, environment, and effective settings. Then validate one downstream run that binds its result to the exact A1 package it consumed. Start with one newly generated small A1 package, its provenance record, and a local verification command. Reuse the existing [bundle publisher](../../backend/src/uas_planner/storage/artifacts.py#L66) and [A1 loader checks](../../backend/src/uas_planner/acquisition/pedestrian_candidate_paths.py#L220). Keep historical gaps explicitly unverified. Historical A1, A2, and HDEO regeneration is outside this work. [F12 audit](../audits/PLATFORM_CODE_AUDIT.md#f12--moderate--missing-provenance-validation--producer-and-consumer-linkage)

### Package records

| Record | Required content |
|---|---|
| `manifest.json` | Bundle version, table schemas or schema versions, units, output file SHA-256 values, and the SHA-256 of `provenance.json`. |
| `provenance.json` | Versioned record of each generation step, the role, identifier and hash of each input and intermediate product, the effective configuration, and the identity of the executed code and environment. Record filtering, score overrides, reweighting, and format conversion as distinct steps when they occur. |
| ZIP delivery receipt | SHA-256 of the completed ZIP and of its embedded manifest. Generate this receipt outside the archive after packaging. |

Capture the actual Git commit and source digest, and retain a retrievable patch or source snapshot for local changes. For an installed distribution, record its version and digest. Record relevant dependency versions, the command or entry point, configuration resource hashes, and resolved settings. For A1, include the study boundary and grid, graph version and access policy, snapping threshold, H0 demand basis, candidate strategy, K, distance limit, seed where applicable, and actual score source and column. For a consumed upstream bundle, record its manifest hash and payload hashes and reference its own provenance. Disclose any link whose producer provenance is unavailable.

### Capture and publish

1. **At input load.** Capture the identity and hashes from the verified files actually opened. Use a fixed snapshot for replaceable inputs, or detect changes and stop verified publication. Retain references captured by the loader when completing the run.
2. **Before calculation.** Record the executed code, environment, and effective settings after resolving defaults. Associate them with a run ID. Keep run-specific timestamps and local paths in the run record so they do not determine the bundle's content version.
3. **After calculation.** Stage the tables, hash them, write the provenance and manifest, and publish the verified bundle. Write the ZIP receipt after packaging. A failed run keeps an error record without a success link to an unpublished artifact.
4. **At a downstream consumer.** Record the exact A1 hash at load time and connect it to the result or to the verified D and E inputs carried into O. Record any derived table or graph used and the applicable effective solver, weights, time convention, budget, and seed. The first downstream acceptance case is a controlled run such as A1 to D.2 to E to O.

### Acceptance criteria

- **Traceable.** Starting at an A1 output table, the verifier identifies the generating step, direct inputs, and frozen source chain. Starting at the downstream result, it identifies the exact A1 package consumed and follows the same chain.
- **Verifiable.** A same-name, same-size substitution of an input or output fails hash validation. Changing an active index after a file was loaded does not change the recorded input for that run.
- **Reproducible.** A second operator can retrieve the recorded source files, code, environment, and settings and reproduce the test outputs within the declared numerical tolerance.
- **Honest about gaps.** Missing upstream producer records are identified at the affected link. A package that depends on one of those records is reported as partially verified. Existing packages remain readable, and failed runs retain diagnostic evidence.
