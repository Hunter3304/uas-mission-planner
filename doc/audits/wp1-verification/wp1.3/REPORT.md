# WP1.3 full-horizon flight graph

15 December 2026. Branch `codex/wp1-f01-f07` at base `2862ed5` with the
accepted WP1.1/WP1.2 changes and the WP1.3 changes in the working tree.

## Implementation

`build_full_horizon_graph` accepts a regional and terrain source, endpoint
identities or coordinate overrides, a departure, a modeled constraint policy
and physical distance or duration bounds. It uses the shared cruise duration
contract. With both hard bounds supplied, the tighter cruise duration applies.
The horizon is computed independently of any route and search budget. The
constructor accepts a positive horizon up to the platform's 24-hour scenario
limit. Resource limits apply independently of the physical horizon.

The constructor generates the candidate grid across the declared study
boundary. Candidate motions comprise neighboring cells and endpoint connectors
within twice the cell spacing. It evaluates cell points, endpoints, every
candidate motion and every connector under the full required interval.
Retention requires permitted endpoints and motions, plus the required orthogonal
support for a diagonal. The result carries candidate geometry, interval-indexed
node and motion reports, eligibility decisions and constraint provenance.
Candidate geometry is available even when constraint evidence excludes it.

The result reports `ready` if the shortest retained path is within the physical
mission bound, `disconnected` if the endpoints lack a path in the retained
graph, and `no_admissible_route` if the graph is connected but the shortest
path exceeds the allowed duration. These results are scoped to this discrete
candidate domain. A readiness check carries no optimality claim about flight
outside the declared graph. Resource failures return no partially assessed graph.

With one departure the result is departure-specific. Additional departures
evaluate the same candidate geometry under separately prepared constraint
intervals. A common fixed graph retains the intersection of eligible motions
and supporting nodes, with shared source identities, policy, geometry and
physical bounds. Common eligibility can exclude motions that would have been
usable at a particular traversal time.

`screen_flight_graph` accepts caller-selected exposure scorers for the relevant
models and windows. It returns scorer provenance and per-edge geometry support,
availability of values on the supported portion, and an optimization
eligibility decision across all supplied scorers. Known zero remains a value.
Physical eligibility is computed before screening and is independent of it.
The caller supplies the relevant windows. The screen does not derive temporal
exposure coverage from the mission horizon.

Ordinary A*/Dijkstra capture freezes the effective search scenario and keeps a
`search_snapshot` scope and original interval in each new manifest. An automatic
route can finish with complete-route timing while every associated search graph
remains a snapshot. The full-horizon graph and exposure screen are Python
interfaces. They do not publish A2 artifacts or introduce a prospective
API or CLI workflow.

## Verification

| Case | Observed outcome |
|---|---|
| Provisional seed versus a permitted detour | The straight-line estimate ends before the shortest graph route arrives. A full horizon admits the detour. A tighter physical distance limit yields `no_admissible_route`. |
| Late prohibition on an unused edge | The change occurs after shortest arrival and before maximum arrival. The shortest route remains permitted and the unused edge is removed with a prohibition reason. |
| Expiring conditional allowance | The affected edge passes the short assessment and is excluded under the full conservative assessment. |
| Connector and cell eligibility | A late notice removes a connector. A separately blocked supporting cell removes a diagonal whose direct motion remains permitted. |
| No change and disconnection controls | Unchanged constraints preserve eligibility. A late barrier disconnects the full-horizon graph. |
| Two automatic search passes | Both published test snapshots retain their own original intervals and identities. The successful final route has complete-route scope. |
| Departures and nominal duration | The common graph matches the intersection of departure-specific edge sets. Edge durations agree with metric length and the declared speed. |
| Independent exposure layers | A known zero passes. An unavailable value and partial geometry support yield separate evidence. Only the optimization mask changes. |

The focused suite ran the eight WP1.3 tests and the existing interval,
regional routing, restrictions, logbook and population routing tests.
The full backend suite also ran as a regression for the graph changes.

- Focused run. 114 passed, 7 skipped and zero failures in 49.41 seconds.
- Backend run. 480 passed, 15 skipped and zero failures in 70.81 seconds.
- Optional native OMPL remained unavailable. The related skips are recorded in
  the receipts. Ruff lint and format checks and `git diff --check` passed.
- The accepted WP1.1/WP1.2 receipts were copied byte-for-byte before implementation.
  The accepted backend result is 472 passed, 15 skipped and zero failed.
  The hashes and original JUnit counts are preserved in the adjacent evidence
  directory. No test was rerun solely to reproduce that earlier evidence.

The verification directory contains the reproduction script, execution logs,
JUnit receipts, synthetic fixture identities, SHA-256 manifest and a
WP1.3-only patch relative to the accepted WP1.1/WP1.2 working tree. The patch
was checked in reverse against the current tree without applying it.

## Remaining scope

The graph result expresses modeled eligibility under the supplied source and
policy. External restriction completeness and operational authorization require
separate evidence. The mission model is constant-speed cruise. The operational
mission envelope, departure set, source snapshots and final research policy
remain pending. No replacement Hannover A2 or prospective optimization was run.

After researcher acceptance, WP1.4 should define and version the export and
receipt contract, make the candidate, physical and exposure eligibility records
portable, and reject incompatible downstream mission requests before search.
It should bind source and payload hashes and retain explicit historical replay
semantics. Independent replacement A2 acceptance and Stage 4 authorization
remain separate research gates.
