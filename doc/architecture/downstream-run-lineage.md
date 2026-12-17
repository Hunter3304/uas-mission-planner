# Trace the inputs of a downstream NightFast run

Start with a published result or a specific manuscript case. Identify its route
run or score artifact, then follow the recorded consumer inputs back to the
study and rate files. Use the versions recorded by that run. A current default,
an active snapshot or a later replay identifies a different source of evidence.

## Follow both input branches

| Start from | Resolve and record |
| --- | --- |
| Route run or route score | Result identifier, producer revision or source snapshot, effective OD, departure and timezone, objective, solver settings, route edge IDs, and the versions actually loaded for physical A2, E and any common-support screen. |
| Common exposure support | The exact A2 and E versions consumed by the screen, the screen's output hash, and the spatial or temporal coverage used when including or excluding edges. |
| Physical A2 | Graph and assessment versions and manifest hashes, study and terrain identities, and applicable restriction and mission-horizon evidence. |
| E exposure | E manifest and the exact D or D.3 assignment it consumed, plus the time-profile package, study and grid identity, and exposure-window settings. |
| D assignment or D.3 OD table | The A1 candidate version and associated H0 basis, the effective weighting model and any score override, and the payload hashes of the assigned OD flows. Read the actual benchmark receipt when D.3 was produced outside the platform. |
| A1 candidates | The exact H artifact and directed walking-network version, effective selection and attachment settings, and the source study and OSM identities. |
| H0 demand | H artifact version and actual rate input name and SHA-256, municipal boundary and population source identities, demand factor, study and grid identity, and effective rates. |

For each link, record the consumer evidence location, the upstream version and
manifest SHA-256, and the hashes of the relevant payloads. Keep the delivery
ZIP digest distinct from the embedded manifest digest. Where possible, check the
supplied bytes against the recorded hashes. A producer record establishes what
was created. A consumer receipt establishes what the downstream run loaded.

## Verify and report

1. Verify supported platform bundles with
   `uas-planner artifact-provenance-verify <bundle-or-zip>`. For a ZIP
   with an external delivery receipt, also pass `--receipt <receipt.json>`.
2. Walk every upstream link from the result. For external NightFast stages,
   use the corresponding run or checkpoint records and verify the referenced
   manifests and payloads when accessible.
3. Record the status of each link. Use **verified** for matching evidence and
   accessible bytes, **reported** for a recorded identity or acceptance whose
   referenced bytes are unavailable, **unresolved** for missing attribution,
   and **mismatch** when available evidence disagrees. State the scope of any
   verification and keep byte verification separate from numerical validation.
4. For absolute OD or exposure comparisons, also check the effective H0
   demand basis by origin. F12 establishes which inputs were consumed. F13
   checks whether the compared results have a common demand basis.

## Hannover reference and open link

The accepted directed A1 `81d2878d…` embeds H0 `35e5ce75…`. Its H0 receipt
identifies `hannover-b2-walking-rates.csv` with SHA-256
`c7c3353dae5d0d24662791b9e000683dc66075d3e3bbfc1504c0ed622b896deb`.
The archived A1 and this input identity have been verified. NightFast acceptance
is recorded for checkpoint `fbb82b4f…`. Independent attribution of the reported
routes still requires that checkpoint's D.3, E, common-support and route run
records. The historical K20 D.3 benchmark and local E replay have separate
lineage. [Hannover artifact findings](../audits/PLATFORM_CODE_AUDIT.md)
· [Iteration 029 verification](../iteration/iteration-029/outcome.md#f13-verified-default-for-new-h0-runs)

[F12 verification procedure](../iteration/iteration-027/f12.md)
