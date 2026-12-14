# F11 recheck of the Iteration 027 local graph

December 14, 2026 · Platform revision 9582ed8b2997c9b1bb5fbeea312e4f1a81402580 plus untracked experiment · Moderate · Open

**Verdict.** The experimental graph corrects the documented false stair transfer, explicit node denials and reversed pedestrian one-way arcs. One audited passage remains partly disconnected. The experiment also separates many same-node transitions on the basis of raw floor strings. Further review is needed before adopting this graph for candidate selection. No historical artifact, production implementation or scientific result was changed.

## What was tested

The local [builder](../../experiments/iteration-027/reconstruct.py) was checked against two existing, byte-identical graph outputs with SHA-256 `15a8b1e89d68b89f423a785a0cdc5b6d54d8259446738ce2a4ebb0e934ae243d`. The output binds the builder hash, study, PBF, GeoPackage and decoded input. The decoded input matched the preserved Phase 2 scratch copy byte for byte. [Source and graph checks](results.json) give the full receipts. This verifies the supplied files. It does not rerun the full builder.

The existing [validator](../../experiments/iteration-027/validate.py) passed. The independent audit matched the full expected set of directed physical arcs against source way, sequence index and direction, checked projected distances, shelter, access exclusions, portal symmetry, and repeated hash equality. There were 214,091 states, 466,011 physical arcs and 5,084 directed zero-length transfers. The graph had 2,879 weak components, the largest containing 199,431 states, and 2,882 strong components. Physical arc and solver tolerances were 1e-7 m.

The platform's active path still runs from pedestrian_candidate_paths.py:166 through pedestrian_network.py:104 to core/pedestrian_exposure.py:104. The study loader still passes geometry and tags to the old undirected builder. Its inspected source hashes match Phase 2. The new policy `f11-public-pedestrian-v1` is isolated. The original K20 and K6 controls retain their original meaning.

## Findings by mechanism

| Probe | Result |
|---|---|
| Node access | All 27 old foot=no nodes, including the seven with observed through traffic, are absent. All 2,023 source nodes excluded under the broader v1 public policy are also absent. Origin or destination access is excluded as well. |
| Direction | Way 778922926 has exactly its three forward arcs and no reverse arcs. |
| Stair identity | Ways 1553635247 and 1553635249 retain four distinct source identities and separate outdoor and covered classifications. The old transfer through collapsed edge 51988 cannot occur. |
| Stair continuity | At 14135124076, the step with level 0;1 and a level 1 approach are in separate weak components. At 14135124079, the other step with level 0;1 is separated from a level 0 approach. The raw floor strings differ although the floor sets overlap. Missing connector evidence requires review. |
| Tunnel 267283338 | Ways 24586851 and 437726103 now share one state at floor −1 and layer −1. The local join passes. This does not imply complete OD connectivity. |
| Passage 26882835 | Ways 32954903 and 773815393 share a state. Way 29320720 has level 0 while the others have no level. It remains in another weak component. The supplied validator only requires two ways on any one state here. |
| Bridge 562882372 | The same-source approach and bridge are connected by a bidirectional portal. |
| Other split nodes | Of 285 previously split IDs, 200 now have one state and 85 require further review. A split can be intentional. |

The primary implementation issue is the use of unparsed `level` values as part of the node key at reconstruct.py:64–70 and 110–112. The portal condition at lines 147–165 requires identical floor strings. Of 1,244 pairs flagged for level review, 755 are on the same effective layer. These include 345 pairs with a common explicit floor token and 123 unspecified versus explicit zero pairs. All 468 of these pairs are in separate weak components. An unspecified floor is uncertain. A multilevel stair needs endpoint evidence to determine the appropriate landing. Neither class warrants unconditional merging.

## Matched historical OD probes

[Individual comparisons](od.csv) preserve the historical path ID, probe, original length, v1 length when available and endpoint mapping. Match the historical surface node to a unique eligible OSM identity at the source coordinates and require a unique v1 state. No resnapping or candidate generation was performed. Unmapped means the policy excludes an endpoint or the state is ambiguous. A unique state is a diagnostic anchor only. It may fail a future access or snapping policy.

| Historical probe | Longer | Shorter | Unreachable | Unmapped |
|---|---:|---:|---:|---:|
| K20 denied transit, 370 | 337 | 0 | 22 | 11 |
| K20 pedestrian direction, 31 | 0 | 0 | 30 | 1 |
| K20 staircase, 30 | 0 | 0 | 27 | 3 |
| **K20 direct total, 431** | **337** | **0** | **79** | **15** |
| K6 earlier sensitivities, 34 | 16 | 0 | 16 | 2 |
| K20 separate split probes, 21 | 5 | 11 | 2 | 3 |
| K6 separate split probes, 5 | 0 | 2 | 1 | 2 |

The 15 unmapped direct cases include 11 multiple-state endpoints and four denied endpoints. The 79 unreachable cases include 50 in separate weak components and 29 with direction-only disconnection. For all mapped probes, an independent Euclidean A* on directed arcs and NetworkX bidirectional Dijkstra agreed on reachability. Maximum absolute finite distance difference was 4.55e-12 m or less. Recovered edge lengths were added independently. Only the shortest-distance calculation uses a minimum-weight parallel-edge projection in the reference implementation. The full graph is retained for identity and shelter checks.

For 38739:101181 the distance rises from 4,815.402 m to 5,053.592 m, crossing the 5,000 m limit. For 109239:46576 the earlier identity-only probe had a 4,792.377 m alternative. The full v1 policy leaves this OD disconnected. These tests vary more than one rule and cannot individually attribute the entire distance change to a single policy. Prior K6 evidence remains conditional on reconstructed endpoint identity.

## Wider connectivity screen

[Component screening](screen.json) used the strong-component condensation of the existing v1 graph to inspect reachability for the 206,601 K20 OD pairs. It did not compute all shortest paths. Of these pairs, 195,349 were reachable without a distance limit, 2,807 fell in different weak components, 29 were separated by direction, and 8,416 could not be mapped uniquely under the stated rule. Reachability alone does not establish a path under 5 km.

Outside the 431 direct flags, 2,757 pairs were disconnected with identifiable endpoints. [Original path traces](disconnects.csv) and [cause counts](trace.json) classify the broken pieces on each original signed path.

| Observed break on the old path | Pairs |
|---|---:|
| All original directed arcs present, transition missing | 1,723 |
| Only excluded nodes observed | 849 |
| Both excluded nodes and missing transitions | 185 |

Of the 1,723 transition-only pairs, 553 encounter only missing versus zero floor differences. For example, 32693:54678 breaks at shared source node 270236103 between way 644591734 (no level) and way 24868275 (level 0). Both use the same effective layer. These 2,757 pairs are a review list. Some disappearances are intended under public access restrictions, and other discrepancies may reflect missing source metadata. They are not 2,757 confirmed implementation defects or lost trips.

## Acceptance recommendation

1. Keep the identity, direction and access checks. Add explicit required way pairs and forbidden transfers to the validator, including both stair landings and all three passage ways. Check connectivity and retained shelter separately.
2. Review missing floors and multilevel landings using source endpoint, incline, entrances and adjacent structures. Keep unsupported links unresolved. Decide how to treat ambiguous or excluded OD endpoints before integration.
3. Recheck the supplied OD probes after policy review. Confirm production integration separately before claiming an A1 correction. No conclusion about HDEO flow, density, route ranking or the need for regeneration follows from this structural screen.

## Commands

Run from the repository root with the original input layout in the [Phase 2 guide](../phase2/README.md). These scripts only read the graph and source artifacts. For replay, use a separate copy of the audit directory so the evidence outputs can be compared. The original experiment and the Phase 2 scratch decoder output must both be available.

```powershell
backend/.venv/Scripts/python.exe -X utf8 -B doc/experiments/iteration-027/validate.py --artifact ../../tmp/f11-iteration027-network.json
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/f11-recheck/check.py
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/f11-recheck/screen.py
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/f11-recheck/trace.py
```

The check uses Phase 2's source decoding and the trace uses its original edge-to-way match. The solver and arc inventory checks are independent of the experimental builder. The original frozen inputs, OD archives, study and consumer files remain untouched.
