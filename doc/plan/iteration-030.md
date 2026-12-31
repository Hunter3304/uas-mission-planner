# Iteration 030 — Organize the pedestrian and flight code by responsibility

H, the walking network, D, E, and the flight modules have been migrated on
`iteration/030`. Local verification is complete. The verification record
lists the outstanding historical and external experiment checks.
See the [verification record](../iteration/iteration-030/outcome.md).

## Scope

Make the H–D–E–O workflow easier to find and follow in the backend. Group
the pedestrian modules by stage, give the directed walking network its own
package, and group flight graph assessment and route optimization under
`flight/`. Keep the existing computations, model defaults, scientific inputs,
CLI commands, API routes, and artifact contracts compatible. Use frozen
research artifacts as read-only controls and write verification runs to a
separate output root.

The [handoff](../../HANDOFF.md) records the current walking segment checks,
H–D–E–O entry points, and the schema 3 flight-graph contract. The Hannover
replacement A2 approval and Stage 4 status follow the existing
[flight-graph handoff](../flight-graph-interface.md).

## Target structure

```text
backend/src/uas_planner/
├── cli.py / api/                command and HTTP entry points
├── pedestrian/
│   ├── demand/                  H input readers, adjustments and estimation
│   ├── network/
│   │   ├── access.py            pedestrian access and endpoint eligibility rules
│   │   ├── directed.py          directed graph construction and topology
│   │   └── attachments.py       attach walking origins and destination facilities
│   ├── destinations/            D attractiveness, candidates, paths and assignment
│   ├── exposure/                E time profiles and exposure estimation
│   └── artifacts/               H, walking network, A1, D and E bundle interfaces
├── flight/                      flight graphs, full-horizon assessment,
│                                exposure costs, solvers and O orchestration
├── acquisition/                 study, OSM, terrain and airspace inputs
├── storage/                     shared publication, flight-graph bundles,
│                                Logbook and provenance
├── core/                        shared geometry, grids and validation
├── ofm/                         OFM snapshots and previews
└── legacy/                      historical workflows and compatibility
```

Treat the tree as the target module ownership. Keep cohesive existing
implementations together and split mixed modules where the separation makes
their callers easier to follow.

## Workflow boundaries

```text
GHSL + municipal boundaries + walking rates -> H0 demand ----+
OSM + study -> directed network -> endpoint attachment ------+-> spatial A1
                                                                   |
                                                                   v
                                                       D assignment -> E density

Study + terrain + buildings + airspace + flight scenario -> physical A2
Physical A2 + E density -> flight edge exposure -> O optimization
```

The network package provides access, topology, and attachment. The D
candidate producer calls attachment before selecting destinations by walking
distance, then records candidate paths and ordered segments in spatial A1.
D weighting consumes that A1 version and can be replayed independently.
Keep the historical A1-compatible export with its windowed exposure table
available through its existing entry point. Physical A2 is built from the
flight scenario and physical inputs. E enters when scoring the flight edges.
[Directed A1 workflow](../experiments/iteration-027/v3/README.md#wp3-prospective-network-to-a1-delivery) ·
[A1 compatibility export](../../backend/src/uas_planner/acquisition/pedestrian_a1_export.py) ·
[Physical A2 builder](../../backend/src/uas_planner/core/full_horizon_graph.py)

## Implementation sequence

Use the isolated `iteration/030` worktree branched from `main` for the
refactor and verification. Keep the branch separate from `main` through
compatibility review and the merge decision.

1. **Capture a baseline.** Inventory the CLI, API, Python imports, documented
   script paths, packaged resources and bundle readers used by the workflows.
   Record a small end-to-end case and the exact versions of the frozen Hannover
   controls available locally. Check with Yao which commands, imports and input
   versions her experiments use and add a representative invocation when
   available. Record unavailable inputs and checks explicitly.
2. **Move H first.** Group municipal rate readers, estimation and adjustment
   under `pedestrian/demand/` and locate H bundle I/O under `artifacts/`.
   Preserve existing entry points with forwarding modules where callers need
   the old import paths. Check the installed wheel can load the bundled rate
   CSV and H can still write a bundle accepted by the directed A1 producer.
3. **Group the network and D.** Move access, graph construction and attachment
   into `pedestrian/network/`. Keep the documented WP1 build script callable
   from its current path. Group D candidate selection, path reconstruction,
   attractiveness and weighting under `destinations/`. Preserve the directed
   and explicit legacy modes, existing attachment policy, deterministic
   tie-breaking, packaged distance-impedance configs and separate D entry
   points. Check the resulting dependency direction from D to the network.
4. **Group E and flight code.** Move E profiles and estimation, then group
   flight graph construction, assessment, scoring and solving in `flight/`.
   Keep both the staged and combined entry points wired to the existing
   computations. Preserve the schema 3 builder and reader and explicit legacy
   snapshot replay. Keep CLI and API reorganization limited to wiring needed
   by these moves.
5. **Verify provenance before merging.** The current producer records include
   source and module identities, and some lineage checks name specific paths.
   Update these checks for the relocated producers while preserving historical
   validation against the original evidence. Verify both old and new records.
   Keep fresh runs bound to their actual sources and settings. Report any
   expected producer identity or bundle version changes separately from
   changes in computational output.

## Acceptance criteria

| Check | Expected evidence |
| --- | --- |
| Entry points | Existing CLI arguments, API calls and documented scripts work. Verify legacy imports used by callers and packaged H/D resources in an installed wheel. |
| H and A1 | Same inputs yield the same cell and municipality demand, candidate IDs, ordered arcs and segments, path lengths, and coverage. Exercise a directed fixture and historical readers. |
| D and E | Match assignments by path ID and exposure by cell and time window. Preserve scores and score types, trip totals, coverage and null semantics, and person-minute accounting. Verify the existing A1-layout export. |
| A2 and O | Saved schema 3 graphs and the explicit historical replay still load. Compare physical edges, assessment results and deterministic A*/Dijkstra route and cost results using fixed inputs. Check ABIT* separately in an environment with the supported native build. |
| Provenance | Verify frozen H/A1/D/E and A2 packages where available with their relevant readers and validators. Verify a new directed A1 and one downstream run link back to the exact inputs used. |
| Regression | Run backend tests and lint. Exercise the regional planning API and map workflow. Record which of Yao's downstream invocations were verified and any unverified dependency. |

## Input continuity and handoff

Pin the baseline input bytes and effective model settings for before/after
comparisons. For Hannover H, record the exact BKG VG250 response identity
alongside the GHSL and walking-rate receipts. The accepted directed A1
references the 14 December WFS response, whose raw bytes are unavailable
locally and whose product edition is unresolved in the current record. Use
that A1 as a read-only control. If its recorded H inputs cannot be recovered,
use a fixed available fixture for producer parity and report that the
Hannover H input replay could not be verified.
[Hannover source and lineage record](../architecture/downstream-run-lineage.md#hannover-directed-a1)

Record old and new entry points, baseline artifacts used, comparison results,
and outstanding downstream checks in `doc/iteration/iteration-030/outcome.md`
during implementation. Flag any proposed scientific input or artifact change
explicitly in the handoff so consumers can identify which versions they used.
