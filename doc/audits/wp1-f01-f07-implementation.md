# WP1.1 and WP1.2 implementation and verification

15 December 2026. Dedicated branch `codex/wp1-f01-f07`, based on `2862ed5`.
The implementation and verification record are unstaged.

## Mission timing and public route results

- The shared timing functions calculate a provisional interval, a route arrival
  interval from length and cruise speed, and a maximum admissible interval from
  caller-supplied hard distance or duration limits. With both limits supplied,
  the shorter cruise duration applies. All timestamp arithmetic and containment
  comparisons use UTC instants. Arrival rounds upward to a microsecond and is
  rendered in the scenario timezone.
- Public explicit planning requires the actual cruise interval to fit inside the
  interval used for constraint evaluation. An undersized interval yields
  `insufficient_assessment_interval`, `independent_validation: false`, and
  `timing.assessment_scope: interval_only`. Timing records both the required
  arrival and the original assessment interval. The result carries no route
  geometry and a GeoJSON export has no features.
- The API, the regional CLI and direct Python callers use the same public guard.
  The API and CLI keep their existing transport conventions for planning outcomes.
  Consumers should read the route status in the response or GeoJSON metadata.
- Automatic search uses an internal provisional candidate. Its independent
  validation flag is false and its scope is `provisional`. The automatic
  wrapper rechecks the geometry under an assessment that covers arrival before
  publishing `complete_route`. Successful explicit results carry the same
  complete route scope. The search time budget is independent of these intervals.

## Regression evidence

| Case | Expected and observed result |
|---|---|
| Original late-prohibition and expiring-allowance fixtures | Both reject the 10-second explicit assessment. Required arrival is 10:00:14.428091 for both. In automatic mode the complete interval recheck blocks both candidates. |
| Direct planner with shorter, equal and longer assessments | Short intervals are rejected, including a one-microsecond shortfall. Exact equality and longer assessed intervals succeed for the permitted route. |
| API default and regional CLI | The request without a duration mode is rejected as a route outcome. GeoJSON has no features and preserves timing diagnostics. |
| Automatic permitted detour, zero-length route and bounded retries | Arrival extension and revalidation succeed when permitted. The endpoint check for an instantaneous route and the bounded failure path remain covered. |
| UTC, midnight, DST and rounding | Calendar rollover, spring transition, fall transition and containment across the repeated hour pass. Fractional arrival rounds upward. |
| Caller-supplied mission envelope | Distance and duration limits use the tighter bound. An envelope request without either limit is rejected. |

Execution used Python 3.13.16 on macOS arm64 with the worktree source on
`PYTHONPATH` and the existing repository virtual environment.

- Focused timing, regional routing, restrictions and logbook suites.
  85 passed and 6 skipped.
- Full backend suite. 472 passed, 15 skipped and no failures in 68.68 seconds.
- Optional native OMPL was unavailable. The skips cover that dependency,
  including the continuous regional planner test.
- Ruff lint and format checks passed for the five changed Python files.
  `git diff --check` passed and the Git index was empty.

The final full-suite command was:

```sh
PYTHONPATH=backend/src <existing-venv>/bin/python -B -m pytest -q -ra \
  -p no:cacheprovider --junitxml=/private/tmp/wp1-f01-f07-verification.xml backend/tests
```

Persistent copies of the JUnit receipts and their SHA-256 identities are in
[WP1.1/WP1.2 verification](wp1-verification/wp1.1-wp1.2/).
Optional native OMPL was unavailable during these accepted runs.

## Remaining work for WP1.3

Route validation covers the platform's constant-speed cruise model under the
chosen scenario and evidence policy. External constraint completeness,
non-cruise phases and reusable graph certification are outside this result.
The mission envelope values, departure set, regional evidence and final
research assessment policy require researcher decisions before a Hannover
replacement can be produced.

After researcher acceptance of this package, implement graph-wide assessment
for every retained edge and connector over each declared admissible horizon.
Preserve separate departure configurations and the option of a conservative
common fixed graph. Distinguish historical search snapshots from full-horizon
artifacts. Record physical eligibility, exposure support, exposure-value
availability and common optimization eligibility separately. Version the
provenance and require downstream compatibility checks and independent
replacement acceptance. Stage 4 remains paused.
