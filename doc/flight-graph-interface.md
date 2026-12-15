# Regional mission and saved flight-graph interface

[WP1 closure and verified identities](audits/wp1-remediation-tracker.md)

## Planning and artifact scope

The regional API, CLI and direct planner require the actual constant-speed
cruise interval to fit inside the evaluated interval. Explicit short requests
return `insufficient_assessment_interval` with `interval_only` scope and no
validated geometry. Automatic candidates remain provisional until the final
arrival recheck. Compute elapsed time in UTC and round required arrival up
to a microsecond. Search time and label limits are computational controls.

| Artifact | Allowed use |
|---|---|
| Schema 1 search snapshot | Explicit `--mode legacy` for historical reproduction. Modeled coverage remains unverified. |
| Schema 2 assessments | Archival inspection only. |
| Schema 3 `complete_route` | One checked route. Publication and loading reconcile endpoints, mission, permitted report, validated geometry and arrival. Project EPSG:4326 longitude/latitude to EPSG:25832 and sum segment lengths with `math.fsum`. Length reconciliation uses relative tolerance 1e-7 and absolute tolerance 1e-6 m. |
| Schema 3 `fixed_graph_full_horizon` | Eligible for prospective compatibility checks under the declared intervals. Route rechecks cannot promote a snapshot. |

## Minimum NightFast handoff

1. Use `storage.flight_graph_bundle.load_flight_artifact` or equivalent
   verification. Require the approved graph version, canonical manifest
   identity, payload sizes and actual SHA-256 of payload bytes. Verify
   interval-specific bindings to candidate geometry, node and motion reports,
   policy, study, terrain and restriction evidence. Reconcile retained
   physical edges, supporting nodes and endpoint connectors for every
   constituent interval. Rehashing metadata cannot extend assessment.
2. Supply one acceptance receipt per approved departure. For
   `study-pedestrian-arrival-aware` pass `--mission-expectations` and
   `--acceptance-sha256`. Python callers use
   `acquisition.arrival_aware_replay.solve_saved_graph` with
   `expected_mission` and `acceptance_sha256`. Both default to prospective
   mode. The digest must come from an independently retained researcher
   approval record. Never derive the trusted value from incoming files.
   Producer hashes establish consistency. Researcher review establishes
   scientific acceptance. Synthetic pins convey no Hannover approval.
3. Require `acceptance_schema_version` 1 and compare `approved_departure`,
   `graph_version`, `assessment_identity`, `duration_model`, `endpoint_ids`,
   `endpoints`, `endpoint_overrides`, `planning_mode`, `source_identities`
   and `restriction_evidence_identity`. Compute the candidate receipt digest
   with SHA-256 over UTF-8 bytes of Python
   `json.dumps(receipt, sort_keys=True, allow_nan=False, separators=(",", ":"))`.
   Compare to the independent digest before search.
4. Require a ready graph and exact declared UTC departure. A common graph
   preserves each assessed interval separately. Never interpolate departures
   or bridge gaps. Match speed and cruise model. Check requested distance,
   duration and required arrival against the approved physical limits and
   applicable interval. The tighter of distance divided by speed and duration
   bounds the graph horizon. A requested duration limit must cover the
   requested distance at that speed and fit the assessed envelope.
5. Verify the E bundle, study identity, payload hashes and every active
   window. Distinguish physical eligibility, geometric exposure support,
   value availability and common optimization eligibility. Missing values
   cannot stand for explicit zero. Reject incompatible requests before search.
6. Retain decimal inputs. Convert each stored edge, speed and budget with
   `Fraction(str(value))` before calculation. Use rational Dijkstra selection,
   accumulation and hard comparisons. Replay slices must sum exactly to the
   certified edge length. Equality is feasible and any excess fails regardless
   of geometric tolerance. Preserve `shortest_distance_exact_m` and
   `exact_objectives` alongside original decimal requests. Display floats
   can lose boundary precision. Distinguish `disconnected` from
   `no_admissible_route`.
7. Keep `complete`, `optimizer_certified_exact_front`,
   `modeled_constraint_coverage.verified` and `operational_authorization`
   separate. Queue exhaustion alone supplies no other certification.

Prospective exposure scoring across DST transitions is unsupported.
Zero-length compatibility depends on configuration. The prospective scorer
rejects nonpositive or inconsistent certified edge lengths. Optional native
OMPL remains unqualified. External restriction completeness and operational
flight authorization need separate evidence. Replacement Hannover A2 approval
is pending and Stage 4 remains paused.
