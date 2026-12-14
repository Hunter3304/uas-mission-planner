# Iteration 027 F11 experimental v2

## Implementation and policy

The builder pins the audited v1 SHA-256 and rechecks the frozen study, PBF, and GeoPackage hashes. It preserves all 466,011 physical directed arcs, including their original way, segment, direction, length, and shelter. At previously split source nodes, it represents incoming and outgoing approaches separately. A permitted movement joins an incoming approach to an outgoing approach. Another movement at the same node requires an intervening physical traversal. This prevents a third approach from serving as an artificial connector between incompatible approaches.

Floor tokens are parsed as sets of finite numeric values. Missing and malformed values remain unknown. The graph retains v1 same-state and portal decisions. New movements require one of these rules:

- Equivalent explicit floor token sets on the same effective layer.
- A two-floor stair with an explicit up or down incline, a shared way endpoint, and an approach whose single explicit floor matches the inferred landing.
- A shared endpoint of a building passage with the same passage structure and an explicit zero-floor approach.
- A shared endpoint of ordinary outdoor pedestrian approaches on effective layer zero, with one explicit zero floor and one unspecified floor. Bridge, tunnel, indoor, incline, and ramp tags exclude this rule.

The last three rules are research assumptions grounded in source evidence. Their application is recorded per directed approach pair. Raw OSM cannot independently establish the physical landing or public access. Different layers, other overlapping floor sets, and uncorroborated unknown floors remain under review. Existing conditional access and relation limitations remain open. Of the recorded movements, 574 newly permitted directed approach pairs use the four v2 rules. Another 2,014 remain under review and 130 with incompatible explicit floors are blocked. Movement counts depend on the approach-state representation.

Endpoint screening matches historical anchors to a unique source ID. It distinguishes departure and arrival eligibility from through movement. It checks eligible ground approaches at the matched ID with the 150 m cap. Multiple base states require mutual movement evidence. A separate floor, a denied node, or a missing source remains unresolved without entrance evidence. The experiment performs no new nearest-node search and does not infer a new facility entrance or population access point.

## Comparison and acceptance

| Metric | Frozen K20 companion | v1 | v2 |
|---|---:|---:|---:|
| Graph nodes or states | 211,509 | 214,091 | 222,059 |
| Physical directed arcs | 467,906 equivalent from undirected edges | 466,011 | 466,011 |
| Explicit transfer arcs | Incorporated in coordinate-key junctions | 5,084 | 14,193 |
| Weak components | 2,161 | 2,879 | 2,669 |
| Strong components | 2,161 under bidirectional interpretation | 2,882 | 2,672 |
| Largest weak component | 200,674 | 199,431 | 206,839 |
| Reachable K20 pairs without a distance limit | 206,601 stored paths | 195,349 | 200,435 |
| Different weak components | 0 within stored paths | 2,807 | 1,217 |
| Direction only | 0 within stored paths | 29 | 17 |
| Unmapped | 0 within stored paths | 8,416 | 4,932 |

The [machine-readable report](report.json) contains absolute and relative changes and the full status cross-tabulation. Node and transfer counts reflect the expanded movement representation. Using only the v1 anchor policy, v2 changed 779 screened pairs from disconnected to reachable and preserved reachability for all previously reachable pairs. Under the v2 endpoint policy, 5,142 previously unmapped pairs became reachable, while 630 previously reachable pairs no longer had a policy-qualified endpoint. Those effects should be distinguished from topology changes.

Of the 553 historical transition-only pairs whose original breaks all involved unspecified versus zero floor, 408 are reachable using v1 anchors. Under the v2 endpoint policy, 395 are reachable, 141 remain in separate components, and 17 are unmapped. Of all 1,723 transition-only pairs, 485 are reachable under the v2 endpoint policy, 188 remain in separate components, and 1,050 are unmapped. The per-OD screen retains original break categories and both v2 classifications. It does not attribute all remaining disconnections to one rule.

Both named stair landings, all three approaches at node 26882835, the same-level tunnel at 267283338, and the bridge portal at 562882372 passed the structural checks. The historical artificial stair transfer remains forbidden. The 109239:46576 stair OD remains in separate components using v1 anchors. The v2 endpoint policy also leaves its explicit level-2 destination unmapped without entrance evidence. It therefore remains an open case even though the two local landings now connect.

The probe set contains 491 records covering the 431 original K20 flags, 34 K6 sensitivities, and 26 split-junction probes. Independent A* and bidirectional Dijkstra implementations agreed within 2.73e-12 m on mapped finite-distance probes. No mapped finite-distance probe crossed its archived distance limit under the v2 endpoint policy. The complete OD screen checks reachability without a distance limit.

**Recommendation.** Keep v2 experimental. Review the remaining stair OD and the unqualified or ambiguous endpoints before controlled A1 integration. Review the retained portal rules and survey representative unresolved floor and structural cases. No downstream research artifact was regenerated.

## Reproduction

Run from the repository root with the frozen source, audited v1 graph, and historical geometry companion available. Use new output paths for each run. The scripts do not write into the independent audit directory.

```powershell
backend/.venv/Scripts/python.exe -B doc/experiments/iteration-027/v2/reconstruct.py --v1 ../../tmp/f11-iteration027-network.json --study data/hannover-part1-v4 --output ../../tmp/f11-iteration027-v2.json
backend/.venv/Scripts/python.exe -B doc/experiments/iteration-027/v2/verify.py --v1 ../../tmp/f11-iteration027-network.json --v2 ../../tmp/f11-iteration027-v2.json --audit doc/audits/f11-recheck --geometry ../../outputs/hannover-a1-k20-s50-seed42-geometry/nodes.parquet --output ../../tmp/f11-iteration027-v2-comparison
```

Two v2 builds produced identical SHA-256 hashes, `7d32f168915ec951def52fe4195f32486b03d123a4904b30c07f8d9676254f28`. The graph and movement ledger were saved in the temporary graph file. The report directory contains the aggregate report, full K20 OD screen, and distance probes.
