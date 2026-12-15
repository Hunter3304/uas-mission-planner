# WP1 remediation tracker · 15 December 2026

**Researcher disposition — closed.** F01 and F07 are resolved for the
identified implementation within the verified modeled mission-horizon,
complete-route and schema-3 artifact-consumption contract. R1–R3 passed
targeted independent acceptance and are formally accepted. Stage 4 remains
paused. No historical graph, route or scientific product gains additional
coverage through this decision.

## Accepted implementation

| Record | Identity |
|---|---|
| Branch and patch base | `codex/wp1-f01-f07` at `2862ed55098797f5fac487b105a1320344966591` |
| Python implementation | `0.3.0+sha256:53f6eb6e12f87363ee4bac962ddab220dc7014e25397defc6e85e9c8417eac47` |
| WP1.5-R implementation.patch SHA-256 | `d839fe423babc55ed3572c1fa4b0628ae9a7c257b0bb295261ecac163a2e888b` |
| [Independent acceptance index](wp1-verification/wp1.5-R-independent/SHA256SUMS) SHA-256 | `5ebc00f80f533a63b86a6ad1ad124d3881706dc010d6b17012678cec101c2891` |

The patch identity covers the final corrective delta. The [independent
results](wp1-verification/wp1.5-R-independent/results.json) identify all
four ordered patches, implementation files, fixtures and receipt hashes.
The independent review verified 67 entries across five preserved checksum
indices and reconstructed all 18 implementation and test files byte-for-byte
from the base. The base alone predates remediation.

## Accepted evidence

| Phase | Accepted scope | Backend passed / skipped |
|---|---|---|
| [WP1.1–WP1.2](wp1-f01-f07-implementation.md) | UTC mission intervals, complete-arrival guard and automatic recheck. Both original late-prohibition and expiring-allowance fixtures reject short explicit intervals. | 472 / 15 |
| [WP1.3](wp1-verification/wp1.3/REPORT.md) | Full-horizon modeled physical eligibility including endpoint connectors, individual departures and common graphs. Separate exposure screening. | 480 / 15 |
| [WP1.4](wp1-verification/wp1.4/REPORT.md) | Versioned publication, payload verification and compatibility checks. Schema 2 is now archival. | 506 / 15 |
| [WP1.5](wp1-verification/wp1.5/REPORT.md) | Accepted regional guard and physical graph construction. Integrated closure held for the three findings below. | Existing receipts reviewed |
| [WP1.5-R](wp1-verification/wp1.5-R/REPORT.md) | Corrective implementation and regression suite. Focused run passed 72 with one skip. | 513 / 15 |
| [Final independent acceptance](wp1-verification/wp1.5-R-independent/REPORT.md) | Continuity, independent controls and interface inspection passed. | Existing receipts reviewed |

The WP1.5-R backend run had **513 passed, 15 skipped and zero failures**.
The runs overlap. Final independent acceptance inspected the earlier JUnit
receipts and ran only targeted controls. It did not repeat the backend suite.
Phase reports retain the status and pending actions at their original dates.

## Residual findings closed

| Finding | Original failure | Accepted correction and negative control |
|---|---|---|
| R1 | Rehashed horizon extension passed with regenerated expectations. | Schema 3 binds each assessment to candidate geometry, reports, policy and sources. Swapped bindings and unchanged evidence for a 20 to 25 s extension failed. A prohibition at second 22 removed a motion on actual reassessment. The old independent approval rejected the new graph even with regenerated expectations. |
| R2 | A 2,455 m substituted route retained a 371 m receipt. | Both publication and loading reject added waypoints, equal-length reflection, endpoint mismatch and early arrival. Complete-route scope remains route-specific. |
| R3 | Floating accumulation admitted a connected route over budget by 10⁻¹⁴ m. | Exact stored-edge selection and accumulation reject 354.95091557091087 m against a 354.95091557091088 m minimum. Equality and the next higher decimal pass. Disconnection remains distinct. |

See the [consumer contract](../flight-graph-interface.md) for limitations and
NightFast requirements. Approval of replacement Hannover A2 requires separate
researcher decisions on the mission envelope, departures, evidence and policy,
followed by independent acceptance of the actual graph and receipt.

## Evidence retention

The persistent worktree archive under `doc/audits/wp1-verification/` retains
the original unsuccessful controls, intermediate receipts, synthetic fixtures,
patches and execution logs. Git carries compact records, checksum inventories,
independent scripts and the schema-2 graph and route inputs required by the
archival regression. The indices describe the complete archive. A clone alone
does not contain all indexed bytes. Historical review scripts require the
corresponding pre-commit phase working tree at the recorded base and full
archive. Use an isolated copy for reproduction to protect accepted receipts.
