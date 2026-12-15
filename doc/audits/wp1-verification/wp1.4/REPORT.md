# WP1.4 flight artifact and mission compatibility report

15 December 2026. Dedicated branch `codex/wp1-f01-f07`, based on `2862ed5`.
The patch in this directory applies to the accepted WP1.1–WP1.3 working tree.
The earlier receipts and patches remain in the adjacent evidence directories.
Their SHA-256 manifests were verified. The accepted WP1.1/WP1.2 backend receipt
records 472 passed, 15 skipped and zero failed.

## Storage and scope

| Schema and type | Assessment scope | Payload and use |
|---|---|---|
| v1 `flight_graph` | `search_snapshot` | Archived Parquet files. Missing scope on historical artifacts is interpreted as a search snapshot. Newly captured graphs retain their effective search interval. |
| v2 `flight_route_assessment` | `complete_route` | `assessment.json` contains the validated route, original assessed interval, calculated arrival, and its route provenance. The manifest can refer to a captured search graph. |
| v2 `flight_graph` | `fixed_graph_full_horizon` | `assessment.json` contains candidate geometry, node and edge checks indexed by mission interval, physical eligibility, and an optional common exposure screen. |

The storage interfaces are `publish_full_horizon_graph`,
`publish_route_assessment` and `load_flight_artifact`.
Publications are immutable, content-addressed directories in
`artifacts/flight-assessments`. Each manifest binds the version to the
canonical descriptor, with payload sizes and SHA-256 digests. The v2
publisher rehashes the final payload, including when a publication already
exists. The v2 route-reference boundary also recomputes payload hashes.
The flight artifact loader checks the manifest identity, optional expected
version, and every declared payload before decoding the verified bytes.
Saved exposure input is checked by the existing E loader, and the graph
replay verifies the exact grid and density Parquet bytes it consumes.
The targeted F06 change applies to the new flight assessment format and
the flight replay reader. Existing unrelated artifact references keep
their existing behavior.

The v2 graph manifest records the construction implementation digest,
endpoint IDs and coordinates, explicit overrides, speed and duration model,
distance and duration limits, grid and connector configuration and modeled
policy. The mission assessment identity binds all declared departures, their
required and assessed intervals, and each interval's source, restriction
evidence and policy. The study's content and raw manifest identities and the
terrain and restriction rules identities are carried through the contract.
The receipt retains the per-motion decisions and unresolved assumptions. It
keeps physical eligibility separate from exposure geometry support, value
availability, and eligibility across the supplied exposure windows. The
screen is bound to the exact physical graph and to the named E artifact
versions and windows.

The route receipt and the full-horizon graph are separate artifact types.
Publishing a successful route recheck never changes the graph it references.
The v1 manifests and payloads used for historical work retain their original
bytes.

## Consumer changes

`solve_saved_graph` and `study-pedestrian-arrival-aware` default to
prospective mode. Prospective execution requires a v2 full-horizon graph
and a trusted expected mission record. The CLI accepts this as
`--mission-expectations PATH` and accepts an optional `--duration-limit-s`.
The expected record contains `graph_version`, `assessment_identity`,
`duration_model`, `endpoint_ids`, `endpoints`, `endpoint_overrides`,
`planning_mode`, `source_identities` and the selected departure's
`restriction_evidence_identity`. These values should come from the approved
research inputs and acceptance receipt. The synthetic expected record in
`fixtures/` demonstrates the format.

The gate requires the exact declared departure instant, the assessed speed
and duration model, matching identities, and departure-through-budget
constraint coverage. An explicit requested duration limit must encompass the
requested distance budget and be within the certified duration. The common
graph check validates the selected declared interval without taking a union
or bounding interval over all departures. Before search, the replay verifies
active E windows, geometry ownership, value availability and endpoint
connectivity after the common exposure screen. An explicit zero density
satisfies value availability. The certified metric distance controls the
sum of ordered exposure pieces for v2 edges.

Historical callers must select `mode="legacy"` or `--mode legacy`.
This mode replays schema-v1 snapshots and keeps the original distance
and exposure input interface. It uses the reference path when fixed
constraint applicability is unverified. Historical objective values can
still be reproduced on the frozen graph. Reference replay may have
different runtime, ties or results under an unchanged label cap compared
with an older forced-monotone invocation. It does not report a prospective
mission certificate. Route-specific receipts are outside both replay modes.

The replay reports queue exhaustion, solver exact-front certification,
modeled constraint coverage, exposure windows and operational authorization
separately. The monotone contract's fixed-constraint field comes from the
mission gate. Reference fallback remains subject to its own certification
limits. The WP1.4 adapter constructs rational inputs. It does not remediate
the separately tracked optimizer exactness issue for other callers.

## Verification

- Focused artifact, replay, solver, flight interval, graph, regional routing
  and logbook suites. 97 passed, 5 skipped and zero failures.
- Backend suite. 506 passed, 15 skipped and zero failures.
- Optional native OMPL was unavailable. Ruff lint and format checks and
  `git diff --check` passed. The WP1.4 patch passed a reverse-application check
  without being applied to the worktree. The accepted patch chain and
  the WP1.4 patch also reproduced all 17 changed code and test files in a clean
  temporary copy.

The regressions exercise valid v2 publication and reload, v1 snapshot and
route receipt separation, explicitly scoped legacy replay, exact maximum
budget, excessive budget and duration limits, slower and changed speeds,
undeclared departures within and between assessed intervals, and mismatched
endpoint, policy, source, terrain and restriction identities. They also
exercise same-size corruption at the publication and read boundaries, a
rehashed but undercovered constraint receipt, missing values versus zero,
a different E version, absent screening, queue exhaustion on legacy inputs,
and algorithmic incompleteness despite verified modeled constraints.

`verify.sh`, the JUnit and command receipts, the patch and synthetic fixture
files are kept here with SHA-256 identities. The fixtures include the v2 graph,
v2 route assessment, v1 snapshot, zero-density E bundle, source descriptor,
trusted mission example and synthetic replay result. They are test evidence.
The accepted Hannover sources and scientific products were not used to
generate any new artifact.

## Limits and WP1.5

The platform produces and consumes its own v2 format. NightFast will need
either a version-aware adapter or a verified platform handoff. Its historical
A2/Parquet inputs should keep their historical scope. A prospective adapter
should bind the accepted graph, the independently approved mission and
source specification, the directed E identity, ordered edge-cell ownership,
coverage masks and exact solver inputs. It should verify payload hashes
and preserve separate outputs for physical feasibility, scoring coverage,
search completion and exact optimizer certification.

The current prospective scorer rejects a DST-changing request and
nonpositive or inconsistent edge lengths because its cyclic clock and arc
model do not cover those cases. The modeled graph uses constant-speed cruise,
without waiting. Operational authorization and comprehensive external
restriction coverage require separate evidence. Hashes establish content
identity. Independent scientific review is required to accept the evidence.

WP1.5 should independently verify the integrated controls with separate time,
geometry and constraint references, confirm the normal API and CLI paths
where appropriate, and record a signed-off disposition tied to the exact graph,
source and exposure identities. This synthetic implementation package does
not supply that acceptance or approve the pending Hannover envelope, departure
set, source snapshot or assessment policy. Stage 4 remains paused.
