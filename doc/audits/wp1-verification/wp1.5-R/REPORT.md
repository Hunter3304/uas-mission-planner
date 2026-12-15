# WP1.5-R corrective implementation and verification

15 December 2026 · codex/wp1-f01-f07 · researcher acceptance pending

## R1 · Evaluated horizon and independent authorization

The schema-3 graph payload carries an evaluation identity for each interval.
The identity records the candidate inventory and coordinates, the actual
interval and constraint provenance, common source identities and policy, and
the node and motion reports produced during that evaluation. Loading
reconciles these bindings with the manifest and recomputes physical eligibility
from the reports, then reconciles the exposure screen with the physical graph.
An unsupported metadata-only extension fails even with a recomputed manifest
hash. This is a producer evidence binding that detects inconsistent claims.
Scientific acceptance requires independent review of the actual evaluations.

Prospective Python and CLI replay require a schema-3 graph, a version-1
acceptance receipt and its separately retained canonical SHA-256 pin.
NightFast should obtain the pin through the accepted research record and pass
it independently of the graph and receipt under review. The receipt contains
`acceptance_schema_version: 1`, `approved_departure`, graph version, assessment
identity, duration model, endpoint IDs, endpoint coordinates and overrides,
policy, source identities and the departure-specific restriction evidence
identity. The approved graph version binds the physical bounds, graph payload,
and compatible exposure screen. Replay additionally checks the requested speed,
distance, duration, actual arrival coverage and selected E identity and windows.
For a common graph use one departure-specific receipt per approved mission.
Canonical identity is SHA-256 of compact, sorted-key JSON using the platform
serialization convention. The Python argument is `acceptance_sha256` and the
CLI argument is `--acceptance-sha256`, with the JSON supplied separately through
`--mission-expectations`. Schema-1 snapshots retain explicit legacy replay.
Schema-2 graph fixtures remain inspectable archival evidence.

The synthetic control retains an original approval before attempting an
extension from 20 to 25 seconds. A real synthetic restriction starts at
second 22. Reassessing through second 25 removes motions that were permitted
through second 20. The unchanged assessment payload and rehashed manifest
fail loading. The genuinely reassessed graph can load and still fails under
the original independent authorization. A receipt derived from that incoming
graph without a pin fails. A self-derived receipt tested against the original
pin also fails. The acceptance digest has authority when the caller receives
it from a trusted independent source. Allowing an incoming artifact to
supply both its receipt and its pin would discard that trust boundary.

## R2 · Complete-route reconciliation

The regional planner records the permitted constraint check and freezes a
producer identity over the checked geometry, endpoints and overrides,
mission, effective policy, interval and provenance. Automatic planning does
so after its final complete-arrival check. Publication and loading project
the geographic LineString from EPSG:4326 longitude/latitude to EPSG:25832,
sum metric segment lengths with `math.fsum`, reconcile endpoints and the
supplied route length, and recompute arrival using elapsed UTC rounded up to
a microsecond. The geometric reconciliation uses 1e-6 m absolute and 1e-7
relative tolerance, consistent with regional route validation. The reconciled
geometry supplies the arrival calculation. Timing, containment and the
producer evidence identity must agree. Independent route assessment still
depends on trusting the planner that generated the check.

Both publication and loading reject the modified-waypoint fixture. An
equal-length reflection also fails because the checked geometry identity
changes. A schema-3 route receipt has complete-route scope. The existing
schema-2 route can be read as a legacy route record. Neither receipt type is
eligible for prospective full-horizon graph use.

## R3 · Exact physical-budget readiness

Distance-only Dijkstra uses rational stored-edge weights throughout path
selection and accumulation. Each stored numeric value is converted using
`Fraction(str(value))`. The duration bound uses the tighter applicable
distance or duration limit. The comparison uses the exact distance and the
rational allowed cruise distance. Decimal strings preserve sub-float budget
thresholds. `shortest_distance_exact_m` records the rational result and the
existing floating-point distance remains available for display. Geometric
coordinate reconciliation tolerances stay outside the hard-budget comparison.

The original synthetic start override and 354.95091557091087 m budget
produce `no_admissible_route`. The exact minimum is
354.95091557091088 m. Equality and the immediately higher decimal budget
354.95091557091089 m produce `ready`. Existing disconnection cases retain
their distinct status.

## Verification and targeted independent acceptance

Focused regression suite. 72 passed, 1 skipped and zero failures.
Full backend suite. 513 passed, 15 skipped and zero failures.

The patch chain reproduces 18 changed implementation and test files
byte-for-byte in an isolated copy. The prior WP1.1–WP1.5 checksum indices
remain part of the evidence. The verification directory holds the patch,
the file identities, test commands and JUnit receipts, and schema-3
synthetic fixtures including a separate example pin.

For targeted independent acceptance, reconstruct the patch chain, verify the
fixture and package identities, repeat the late-transition extension and
original-pin controls, and replay both route substitutions at publication
and loading. Independently recompute the boundary distance and compare
readiness below, on and above the exact budget. Inspect the NightFast handoff
to confirm that the approved pin arrives independently of the incoming
artifact. An example pin for the synthetic fixture confers no Hannover
acceptance.

DST-changing exposure requests remain outside the supported scoring domain.
Nonpositive scoring edges remain configuration-dependent. Optional native
OMPL was unavailable. External restriction completeness and operational
authorization require distinct evidence. The production Hannover mission,
source set and policy await researcher decision. Stage 4 remains paused.
