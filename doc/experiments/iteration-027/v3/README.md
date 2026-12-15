# Iteration 027 F11 experimental v3

This follow-up addresses stair landing transfers and destination entrance evidence. The graph remains an isolated experiment. The frozen graph, experimental v1 and v2, and the formal A1 producer remain the comparison baseline and downstream workflow.

## Stair landing correction

Split a shared OSM node into approach states when it has separate incident ways and at least one multi-floor stair or tagged ramp. Do this even if v1 represented every approach with one node state. Evaluate the landing of each vertical approach before applying a state or level-token match to a cross-way turn. An explicit node floor must agree with the way and with any supported incline inference. Infer a landing from incline only at an endpoint of a connector spanning two adjacent explicit floors. Unknown or contradictory landing evidence requires review.

Movement along the same physical way remains available in its recorded direction. V3 retains all 466,011 v2 physical directed arcs and their source references, lengths, and shelter values. The graph contains 222,092 states and 14,389 transfer arcs. Its ledger records 18 rejected movements between different resolved landings. That is a count of v3 decisions, not a count of confirmed historically traveled false turns.

Full-graph fixtures reject turns between different landings with identical `0;1` tags and with `0;1` versus `1;0`. They accept matching resolved landings and reject cases with incompatible or missing evidence. The known stair landings, all three building-passage approaches, the same-level tunnel, and the bridge portal from v2 still pass. The independent physical-arc comparison and 491 historical distance probes passed. Two v3 builds produced the same SHA-256, `ec67069da7f40c60fd7e35b2170f10b7910f0d7482cf7a91a794d9153b8dec62`.

## Endpoint evidence and reachability

The facility scan recovered the raw tags and relevant node references for all 18,794 facilities in the historical destination companion. For a newly reviewed multi-level or unresolved destination, a candidate needs a source-supported facility-to-entrance link, one matching explicit floor, an eligible arrival state, and a distance within 150 m of the facility representative point. A qualifying link can be an original entrance node on a facility way, an explicitly named entrance node member of a facility relation, or a facility node that is itself a matching network node. Nearby entrances are diagnostic hints. They do not produce new access edges. A historical destination grouping can use a new entrance only if its contributing facilities substantiate one common arrival state.

The screen preserves denied or ambiguous historical source identities and retains the v2 origin approach policy. It keeps existing ground destination anchors outside the targeted review. The new review identifies when a previously used ground anchor has upper-floor facility evidence but lacks a qualifying entrance. Directed network reachability is checked after endpoint selection.

| Screen of 206,601 K20 pairs | v2 | V3 graph with v2 endpoint policy | V3 with entrance review |
|---|---:|---:|---:|
| Reachable without distance limit | 200,435 | 200,435 | 198,760 |
| Different weak components | 1,217 | 1,217 | 1,206 |
| Direction only | 17 | 17 | 17 |
| Unmapped | 4,932 | 4,932 | 6,618 |

With the v2 endpoint policy, every OD retained its previous reachability classification. The stricter entrance evidence changes the classification of 1,686 previously mapped ODs to unmapped. That includes 1,675 previously reachable ODs and 11 previously in separate components. None of the 4,932 previously unmapped pairs gained a source-supported complete match. Their updated reason combinations are in the [aggregate report](report.json) and per-OD screen. The endpoint policy succeeds on synthetic positive controls with a linked same-floor entrance and reports network reachability independently. The Hannover results identify remaining evidence and access gaps.

For `109239:46576`, source facility way `1553635230` is tagged `level=2`. The PBF records its original polygon references. None joins the four nearby same-level entrance candidates to the facility, including entrance `14135124009` on footway `1553635229`. All four candidate approaches also lie in different weak components from the origin. The destination remains unmapped, and the historical level-2 anchor remains unreachable. This case needs both facility-to-entrance evidence and a reachable public approach.

## Reproduce

Run from the repository root with the archived Hannover inputs, both baseline graph artifacts, and the v2 screen available. Use new paths for outputs.

```powershell
$python = 'backend/.venv/Scripts/python.exe'
$case = 'doc/experiments/iteration-027/v3'
$geo = '../../outputs/hannover-a1-k20-s50-seed42-geometry'
$v1 = '../../tmp/f11-iteration027-network.json'
$v2 = '../../tmp/f11-iteration027-v2.json'
$v3 = '../../tmp/f11-iteration027-v3-network.json'
$facilityData = '../../tmp/f11-iteration027-v3-facilities.json'
& $python -B "$case/build_network.py" --v1 $v1 --v2 $v2 --study data/hannover-part1-v4 --output $v3
& $python -B "$case/facility_refs.py" --study data/hannover-part1-v4 --companion "$geo/destination_facility_snapping.parquet" --output $facilityData
& $python -B "$case/check.py" --v1 $v1 --v2 $v2 --v3 $v3 --v2-screen ../../tmp/f11-iteration027-v2-comparison/k20-screen.csv --audit doc/audits/f11-recheck --geometry "$geo/nodes.parquet" --companion "$geo/destination_facility_snapping.parquet" --facilities $facilityData --output ../../tmp/f11-iteration027-v3-verified
```

The verification output contains the full K20 screen, the reviewed destination decisions, distance probes, and the aggregate report. The execution uses the frozen extract's dense-node PBF format. Assigning new entrances in formal A1 or integrating the graph into production is outside the scope of this follow-up.

## WP1 experimental policy

The report and counts above describe the archived v3 run. To reproduce its original builder digest, use the audited commit `2862ed5`. The current builder keeps the comparison mode as its default. Pass `--wp1` and a new output path to select the revised policy `f11-public-pedestrian-v3-wp1`. Its separate graph schema includes `access_decisions` as rows of element kind, source identifier, direction (forward `1`, reverse `-1`, or null), and reason. A way-direction marked allowed is eligible for arc creation. Denied or unresolved nodes and unusable physical segments can still prevent an arc.

- **Static access.** In each source-way direction, use the first present value from directional `foot`, undirected `foot`, directional `access`, then undirected `access`. For nodes use `foot` then `access`, with directional node access reserved for review. Explicit pedestrian permission can allow a normally ineligible highway class, subject to the hard motorway, construction, proposed, and missing-highway exclusions. Without explicit pedestrian permission, retain the inherited highway, service-road, and sidewalk defaults. An ineligible node removes all incident arcs.
- **Direction.** Enforce `oneway:foot` independently of access. An explicit directional pedestrian permission that conflicts with it is withheld and logged for review on that arc. Vehicle one-way and vehicle-only access tags impose no walking direction.
- **Barriers and uncertainty.** Ordinary public bollards and blocks are traversable under the node defaults. Other barriers require explicit pedestrian permission. A tagged lock blocks traversal. Recognized conditional restrictions, active conveying, unresolved access values and selected unsupported restrictions are excluded with review reasons. Crossing tags do not grant access through barriers. Conditional rules apply conservatively to the whole affected node or way because this profile has no time or user context.
- **Vertical turns.** A multi-floor stair, ramp, or inclined way is split into way-specific approaches at shared junctions. Equal floor strings cannot bypass the landing check. Infer a landing at a unique way endpoint for two adjacent explicit floors using `up`, `down`, or a signed nonzero percent or degree slope in source order. A consistent explicit node floor can qualify a landing. Unknown or contradictory landings block the cross-way turn and enter the movement ledger. Multi-floor ways without a connector tag and multi-floor ways that revisit a source node are withheld for review. Keep the existing ordinary shared-node, building-passage, and verified portal rules.
- **Scope.** The policy uses the archived decoder's highway-way inventory. Route relations, time-dependent access, unmapped structures, elevators, and independent field verification remain outside it. A review reason records a conservative modeling decision. It does not establish a physical closure. The historical OD checker expects v3 physical arc conservation, so use it with the original policy only. The WP2 interface below consumes the WP1 graph explicitly.

From the repository root with the backend environment active, the focused synthetic tests run without Hannover data.

```sh
python -B -m pytest -q -p no:cacheprovider backend/tests/test_f11_wp1.py
```

## WP2 spatial A1 interface

For prospective production, supply the WP3 network **bundle directory** using `--walking-network`. A standalone WP2 graph JSON remains an experimental comparison file. For coordinate-based historical replay pass `--legacy-walking-network` explicitly. The command requires one mode and rejects invalid WP1 input instead of falling back. The separate historical combined preparation and standalone D0 assignment retain their existing inputs.

Origins use eligible ground departure states. Destinations with an original source node use its matching eligible arrival floor. An exact source node without an eligible arrival is unresolved. Other ground facilities may attach to a unique nearest ground arrival within 150 m. Ground proximity is insufficient for a non-network elevated or indoor facility or for a facility with other structural or entrance evidence. Those cases are counted as unresolved. A tied nearest ground attachment is also unresolved. Multiple approaches at one source node and floor may share a terminal when the recorded movements support the group. Arrival and departure terminals have one-way links that cannot connect approaches for through traffic.

The four existing spatial A1 tables keep their filenames, schemas and units. WP1 origin and destination IDs are opaque strings of the form `OSM node ID@floor` and differ from the historical coordinate-node ordinals. Keep joins within an A1 version. Paths use directed shortest physical distance and the inclusive configured limit in both k-nearest and stratified selection. Equal-distance paths use deterministic state and original arc order. Transfers and attachment links contribute zero distance.

New WP1 bundles add `walking_path_arcs.parquet`, keyed by `path_id, arc_order`. It includes source and target state, physical arc ID `way:segment:direction` or a stable movement ID, shelter or transfer reason, cumulative offsets, and the range of matching `segment_order` rows. A transfer has zero segment rows. Internal attachment links are omitted. Physical arcs retain their shelter even in uncovered portions, where the segment status remains `outside`. Historical A1 remains readable. D.2 uses the existing A1 tables and records the exact input A1 bundle. The facility-attractiveness command remains pinned to its historical Hannover A1 and cannot score the new anchors in this work package.

The WP1 access exclusions and vertical-structure limitations above still apply. The compact production tests exercise the supported commands and contract. The Hannover build, data acceptance and scientific A1 generation are separate steps.


## WP3 prospective network-to-A1 delivery

Use the repository source checkout and the locked backend environment. Substitute the version directories printed by the H and network producers. These commands illustrate the workflow. The WP3 implementation tests use compact fixtures.

```sh
uv run --project backend --locked python -B doc/experiments/iteration-027/v3/build_network.py --wp1 --study <study-directory> --output-root <network-output-root>
uv run --project backend --locked uas-planner study-pedestrian-demand <study-directory> --boundaries <municipal-boundaries> --boundary-release <release> --walking-rates <rates.csv>
uv run --project backend --locked uas-planner study-pedestrian-candidates <study-directory> --demand-bundle <H-bundle> --walking-network <network-bundle> --output-root <A1-output-root>
uv run --project backend --locked uas-planner artifact-provenance-verify <A1-bundle>
```

- **Network.** The producer reads the original PBF selected by the study and records the checksum of bytes consumed by each topology pass. It decodes the original node IDs, way IDs, ordered references and tags and reconciles the selected highway LineStrings with the GeoPackage. The graph uses that decode directly. The prospective command accepts no decoded JSON or v1/v2 graph input. The manifest binds study, GeoPackage, original PBF, CRS, study bounds, inventory, access and endpoint policies. Required payloads are `decoded_topology.json`, `walking_network.json` and `validation.json`. The validation checks the physical arc inventory, original ordered way segments, projected node positions, shelter and movement structure.
- **H.** Directed A1 requires recorded H0 with both `grid.parquet` and `demand.parquet`, a matching study and grid identity, producer and replay evidence, and receipts for the raster, municipality boundaries, and exactly one walking-rate source. Build H with the supported checkout and built-in demand configuration. A historical H with incomplete evidence remains readable by historical consumers. It cannot certify a prospective A1.
- **A1.** The manifest requires `exposure_cells.parquet`, `walking_origin_allocations.parquet`, `walking_paths.parquet`, `walking_segments.parquet`, `walking_path_arcs.parquet` and `validation.json`. The producer binds both exact upstream manifest bytes, content versions, producer records and member digests. The verified network and the A1 study and OSM receipts must agree. The validation records path, segment and arc reconciliation and the consumed network manifest. Endpoint IDs remain opaque strings in the form `OSM node ID@floor`. Joins must use the same A1 version. The facility-attractiveness command still requires the fixed historical Hannover A1 and historical ordinal IDs. An accepted regenerated A1 requires a separate compatible facility-scoring decision if that model is used.
- **Execution evidence.** The source archive includes the participating code, the backend lockfile and project configuration. The recorded producer includes the checkout revision and dirtiness, loaded module and Python executable digests, installed dependency versions, native geospatial library versions, PROJ data identity and network mode. The bundle records canonical argv with input roles. The local run receipt binds those arguments to paths and records the command, output identity and status.
- **Interpretation.** Verification checks byte integrity and the required lineage contract. Producer attribution is recorded from a controlled checkout, including resident-code and import checks for the measured scope. It is not a signature or complete process attestation. Keep the separately verified upstream bundles and original source inputs for independent validation and replay. Use a trusted delivery digest or an external ZIP receipt to identify the intended artifact. The verifier does not rerun routing, regenerate numerical outputs, or establish bitwise reproducibility. The compact tests compare specific synthetic outputs and do not establish Hannover acceptance.

The decoder supports the frozen study layout with dense nodes, packed way references, and default PBF granularity and offsets. Unsupported formats or a road inventory mismatch fail explicitly. WP1 access and vertical limitations remain in effect. Historical producers and deliveries retain their existing attribution.

## WP4 residual corrections

- At a shared source node, explicit node-floor evidence can veto an ordinary cross-way turn. Contradictions or unresolved explicit node floors are recorded as `review_conflicting_node_floor`. Same-way traversal and compatible shared ground, tunnel and portal cases retain the existing rules.
- In directed A1, classify destination purposes before applying the shared pedestrian access rule. Active bridge and tunnel tags require structural attachment evidence. The legacy destination filter continues to apply during explicit legacy replay.
- Both directed candidate selectors require positive shortest-path distance before counting an alternative or allocating a quota. Zero-length movements still connect valid approaches and appear in the ordered arc table for positive-length paths.
- The verifier reconciles A1's complete H model history and D.1 candidate settings with the recorded H bundle and the supported replay command. It verifies actual sizes and SHA-256 for declared payloads. Prospective H0 inputs require a recorded check of the built-in H0 callable bindings. The H producer records partial lineage and omits the replay command if those bindings are substituted. The prospective network and directed A1 producers reject substitutions in their checked bindings.
- For acceptance replay, run each producer in a fresh process from the reviewed checkout with the declared backend environment and retain its resolved run receipt. The compact replay uses a real GeoTIFF, municipal boundaries and walking-rate file. Binding checks cover the main callables in each producer and supplement the existing source measurements. They do not attest the entire Python process.
