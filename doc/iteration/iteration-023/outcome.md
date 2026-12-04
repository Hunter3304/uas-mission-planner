# Iteration 023 — Pedestrian demand adjustment

## Hannover H0–D0/K6–E0 B2 experiment (4 December 2026)

Reused the original H0 demand and D0 K6 assignment to run the matched B2
baseline `E0-B2-matched-v1`. The timing profile uses the product of the
departure-time and duration marginals from the same B2 sample used by
B2 E1 and E2. The E bundle version is
`64c2a3a33038c93099ed6805f40d47b932739c14ad46bbc8e0754f6e67f44998`.

The field has 130,018 cell-window rows, with 1,143 unresolved cells
retaining null density. All seven reference minutes and six resolver
cases matched. The mean is 31.22379454 walking minutes per trip.
The delivery ZIP contains the six Parquet tables, the manifest and the
verification report. Its six table checksums and the uploaded ZIP hash
were verified. The file is `hannover-pedestrian-h0-b2-e0-k6.zip` in the
SONIA `pedestrian` share, with SHA-256
`b5a5dd998b468491b07efe267c460a95bf106ae2d82907e76c609a47ca77b4d9`.

## E temporal profile packages (4 December 2026)

Pass the model subdirectory inside `temporal_profiles_v1`. Point all three
runs at the same saved D bundle when comparing models.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-exposure `
  --assignment-bundle $dBundle --model E2 --profile-package $e2Package
```

In Python, call
`estimate_exposure(d_bundle, model="E2", profile_package=package_directory)`.
Use `E0_baseline`, `E1_preliminary` or `E2_preliminary` with its corresponding
model ID. E0 continues to use the built-in MiT profile when neither a package
nor a Python time provider is supplied.

Each package run publishes a separate E bundle containing
`walking_paths.parquet` with `profile_id`, walking segments, origin allocations,
the exposure grid, the seven density windows and the demand ledger. The model
record includes the package version and hashes, the allocation engine version,
and the path counts, trip totals and window minutes by profile.

E2 uses total network length to select profiles for assigned paths. Its
daily ledger still reports unassigned trips. Their window person-minutes
are null because those trips have no path length. Known contributions in
unresolved cells follow the existing E ledger policy.

### Hannover K6 package verification

Ran the three SONIA packages against the same saved D0 assignment
`bf9314747d9117527a424b97c5da3cbadfb656831ce654b127477218c083add9`.
The assignment has a cap of six destinations per origin, a 2.5 km walking
limit, 61,260 paths and 1,066,562 segments.

| Model | Expected-minute references | Resolver fixtures | E artifact version |
| --- | ---: | ---: | --- |
| E0 | 7/7 | 6/6 | `b03b94128adbf9891a9a91a24e2f7a2ad0d82086e4b2a3317e067707745d78a4` |
| E1 | 7/7 | 6/6 | `55846c21542483155cc78b71d111a006251d89278f64ca99887001bf382af003` |
| E2 | 42/42 | 18/18 | `f394deda8aae775d63fbb44d31601b58d014756d893138b1061e5eae64c87150` |

All 56 integrated values matched their reference numbers as parsed. An
independent replay of the D segments and reference minutes reproduced
every model's 130,018 cell-window values within `2.28e-13` people/km².
The three masks match the legacy E0 mask, including 1,143 unresolved cells.
Each bundle reloaded with verified file hashes and its original H and D
lineage. All 15 invalid-input cases were rejected.

Package E0 reproduced the 31.13301808980022-minute mean. Its maximum
differences from built-in E0 were `2.28e-13` people/km² and `4.66e-10`
person-minutes. Running built-in E0 reproduced the original artifact
version. E1 used one profile for all paths and had a 31.22379454-minute mean.
E2 assigned 46,418, 10,727, 3,498 and 617 paths to its first four distance
bands. The two bands starting at 5 km had no paths under the K6 walking
limit. Both bands passed the resolver fixtures.

The ledger balanced in every window for all three models. E2 retained
16,603.53273 unassigned trips per day in the daily ledger, with null
windowed minutes for those trips. Its timed budget for assigned paths was
5,615,795.64 person-minutes per day.

The existing workbook-based A1 CLI reproduced the original manifest and
all six table checksums at
`250305ae65d4f016b0fae4442b1e29f0551bf4947e8475642cc51031109fdccd`.
The active Hannover snapshot retained its SHA-256 and both historical
artifact lookups succeeded. The Windows backend suite passed 459 tests
with one symlink-permission skip. Ruff lint and format passed.

The downloaded packages, `verification.json`, `profile-summary.csv`,
`window-ledger.csv` and the four separately versioned E bundles are under
`D:/Aostfalia/tmp/uas-iteration-023-temporal-profile-packages/`.

## Direct H0 municipal walking-rate input (3 December 2026)

The standalone H0 command accepts a UTF-8 CSV with the header
`municipality_id,walking_trips_per_person_day`. Select the CSV or the SAE
workbook as the rate source.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-demand `
  data/hannover-part1-v4 --walking-rates $ratesCsv `
  --boundaries data/.pedestrian-inputs/vg250-hannover.gml `
  --boundary-release 'VG250, 2025-01-01 (BKG catalogue)' --model H0
```

In Python, pass `walking_rates=path` to `harmonize_demand()` or
`prepare_demand()`. The rate already represents walking trips per resident
per day. The calculation applies it to each cell–municipality's GHSL resident
share and applies any optional demand adjustment afterwards.

The CSV parser preserves eight-digit AGS codes and accepts UTF-8 with a BOM.
It checks the header, row shape, duplicate codes, finite nonnegative rates,
and completeness for the study's municipalities. Valid extra municipalities
are accepted, and only the matched rates are used. The output retains the H0
schema and records `direct-csv`, the file checksum and matched rates in both
the manifest and Parquet provenance.

### Equivalent-rate comparison

The validation CSV used the full-precision rates from the current SAE
workbook for all ten Hannover–Lehrte municipalities.

| Input and correction | H artifact version | Daily walking trips |
| --- | --- | ---: |
| SAE workbook, 1.0 | `d49c860dc7c579f904e4529be1c348b1221216f147563e9b0edb9f618c713043` | 533,175.03585 |
| Direct CSV, 1.0 | `22d59ee5eec45e3096af52eb3b359c3675dd9e3ea55222d171c79c894db06381` | 533,175.03585 |
| Direct CSV, 1.2 | `031b6cb6292694e1297c71a0806033cab6ca9fd574d8c3bd0cf6eaf8bbaca47d` | 639,810.04302 |

Both CSV runs reproduced the corresponding SAE values in all 19,511
cell–municipality share rows and all 18,574 grid rows. The baseline workbook
run retained its artifact identity.

D0 consumed the CSV demand bundle and reproduced the values in all five
assignment tables, including 61,260 paths and 1,066,562 segments. Its
provenance retained the CSV demand version, source checksum and matched
rates. The workbook-based A1 run reproduced its artifact version and all
six table checksums. The active snapshot hash was unchanged and both
historical artifact lookups succeeded.

The backend suite passed 459 tests with one skip. A focused rerun of the CSV
and assignment tests passed all 15 tests, including the overflow check. The
sample CSV, H and D bundles, and `verification.json` are under
`D:/Aostfalia/tmp/uas-iteration-023-h-csv/`.

## Standalone O stage (3 December 2026)

Run O0 against a selected E bundle and a saved flight study.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-optimize `
  data/hannover-part1-v4 --exposure-bundle $eBundle --scenario $scenarioFile `
  --terrain data/hannover-part2-terrain-v1 --start-id rheuma-podbi --end-id mhh `
  --approach O0 --solver astar
```

Set `$eBundle` to an `artifact_path` returned by
`study-pedestrian-exposure` and `$scenarioFile` to a flight scenario JSON.
The CLI defaults to automatic duration. It also accepts explicit duration,
exact coordinate overrides, the existing planning modes, the two weights,
solver budgets and an optional ABIT* seed.

The Python entry point is
`optimize_routes(exposure, FlightDomain(study, terrain), flight_request, approach="O0", solver="astar")`
in `uas_planner.acquisition.pedestrian_optimization`. The request holds the
scenario, the start and end IDs, and optional planning controls. The
standalone scorer verifies study compatibility and uses the selected E
bundle's metric geometry, departure-window densities and coverage mask.
The existing regional solver and independent route validation remain in
the calculation.

The command writes `route.json`, `route.geojson` and `manifest.json` to
`artifacts/pedestrian-optimization/<version>/` in the local Route Logbook
directory. Both route exports record the actual H–D–E–O model chain, the
selected E version, the solver, effective weights and seed information.
The manifest binds the exports by checksum.

### Hannover route verification

| H factor in selected E | Solver | Length (m) | Exposure cost (m) | O0 objective (m) |
| --- | --- | ---: | ---: | ---: |
| 1.0 | A* | 2,999.75 | 3,281.64 | 3,253.45 |
| 1.0 | Dijkstra | 2,999.75 | 3,281.64 | 3,253.45 |
| 1.2 | A* | 2,999.75 | 3,937.97 | 3,844.15 |
| 1.2 | ABIT*, seed 12345 | 3,355.85 | 2,572.95 | 2,651.24 |

All four routes passed independent scoring and the complete-flight-interval
assessment. Grid A* and Dijkstra matched for the baseline. A* used the same
geometry in both variants, so switching to the `1.2` E bundle increased its
exposure cost by exactly 20% within floating-point tolerance. Re-scoring
the baseline geometry against the active legacy grid agreed within
`1e-8` objective metres. The active snapshot hash and both historical
pedestrian artifact lookups were verified. A synthetic case confirmed a
detour around a cell whose saved E density was null.

The existing Hannover map API still returned 18,574 cells and the active
snapshot A* route reproduced its previous result. Frontend lint and build
passed, along with 69 Chrome regression tests and 14 real-stack smoke tests.
Ruff lint and format passed. The Windows backend regression passed 445 tests
with one skip.

The local scenario and artifact paths are recorded under
`D:/Aostfalia/tmp/uas-iteration-023-standalone-o/`.

## Standalone E stage (3 December 2026)

Run E0 with the directory of a saved D bundle.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-exposure `
  --assignment-bundle $dBundle --model E0
```

Set `$dBundle` to the `artifact_path` returned by
`study-pedestrian-assign`. The command verifies and reads the selected D
artifact. It publishes only the exposure result under
`artifacts/pedestrian-exposure/<version>/` in the local Route Logbook
directory. The active planning snapshot remains available for regular use.

| Output | Contents |
| --- | --- |
| `exposure_cells.parquet` | Study grid with the D coverage evidence and population. |
| `exposure.parquet` | Estimated outdoor people/km² by cell and Berlin time window, with explicit coverage status and null density for unresolved cells. |
| `walking_demand_ledger.parquet` | Daily trip totals and reconciled people-minutes by window for outdoor, covered, outside, unresolved and unassigned activity. |

Each Parquet file embeds the H–D–E model history, the selected D version, the
effective timing profile and the study grid identity. The manifest contains
file checksums, window summaries, and sensitivity results.
`load_exposure()` verifies the result before its tables are read.

### Replace the two-dimensional time profile

The default provider uses the existing MiT departure-time and duration
marginals. Python callers can supply a `WalkingTimeProfile` or use the joint
density adapter with a normalized `pdf(start_minute, duration_minute)`.
The start minute is local clock time in `[0, 1440)`. The adapter integrates
the density over its declared duration support with midpoint quadrature.
Use a step small enough to resolve the supplied distribution. The provider
validates probability mass and checks that walking minutes reconcile across
the seven time windows.

```python
from uas_planner.acquisition.pedestrian_exposure import estimate_exposure
from uas_planner.core.exposure_provider import JointDensityTimeProfile

profile = JointDensityTimeProfile(
    pdf, source_id="walking-density-v1", max_duration_minutes=120, step_minutes=5
)
result = estimate_exposure(d_bundle, mobility_profiles=profile, model="E0")
```

The interface accepts optional origin and destination context for later
spatially conditioned profiles. E0 uses a shared profile for the whole
assignment. Tests cover a correlated density, boundary and overnight minutes,
bad density values, and saved output provenance.

### Hannover replay

| H factor | E artifact version |
| --- | --- |
| 1.0 | `6a61cd0deb078bdc12fd60733f84cebf9924e4028f2201db467382cab22ad2ec` |
| 1.2 | `4bcb9a72302f3b3ed6ebc1b6eeec1df06a0b9b7737c5d378e2bffd9ce7988687` |

Both CLI runs read saved D bundles and produced 130,018 cell-window rows
across 18,574 grid cells and seven windows. Their metadata identifies the
selected D and H versions. The baseline preserved 1,143 unresolved cells
and agreed with legacy A1 within `1.5e-12` people/km² and `1.1e-10`
person-minutes. All window budgets and the existing sensitivity results
reconciled. The 1.2 case scaled known densities and ledger quantities by 1.2.

The full preparation using the shared window and ledger logic produced the
original A1 version and identical checksums for its six tables. The current
planning snapshot and both historical artifact lookups were verified. The
standalone verification bundles are under
`D:/Aostfalia/tmp/uas-iteration-023-standalone-e/artifact-root/.logbuch/artifacts/pedestrian-exposure/`.
Ruff lint and format passed. The Windows backend regression passed 444 tests
with one skip. Frontend lint and build, all 69 Chrome regression tests, and
all 14 real-stack smoke tests passed.

## Standalone D stage (3 December 2026)

Run D0 with the directory of a saved H bundle.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-assign `
  data/hannover-part1-v4 --demand-bundle $hBundle --model D0
```

Set `$hBundle` to the `artifact_path` returned by
`study-pedestrian-demand`. The assignment command reads that exact version
and verifies that it belongs to the saved OSM study. It publishes these tables
under `artifacts/pedestrian-assignment/<version>/` in the local Route Logbook
directory.

| Output | Contents |
| --- | --- |
| `walking_origin_allocations.parquet` | Source cell and municipality shares, assigned network node and effective daily trips. |
| `walking_paths.parquet` | OD daily trips, path length, purpose categories and raw destination attractiveness. |
| `walking_segments.parquet` | Ordered path segments with cell ownership, cumulative distances and shelter classifications. |
| `walking_unassigned_demand.parquet` | Known daily trips left unassigned by source cell and reason. |
| `walking_coverage.parquet` | Grid geometry, population, the full-network uncertain-shelter flag and the baseline coverage reason. |

Each Parquet file embeds the H and D model history, the selected H artifact
version and parameters, the grid identity and the OSM source receipts. The
manifest also records the file checksums and reconciled trip totals.
`load_assignment()` verifies the manifest, table checksums and schemas in a
fresh process. Use its `parquet()` method to read whole tables or batches.
The Python `assign_destinations()` interface returns an in-memory result.

The full pedestrian preparation uses the same D0 search and keeps its
original spatial accounting and A1 schemas.

### Hannover verification

Ran both saved H0 inputs through D0 with the default destination cap and
walking limit. The study copy contained only the manifest and saved OSM files.
Both assignment bundles reloaded in a fresh process with their original H
versions and parameters.

| H factor | D artifact version | Assigned trips/day | Unassigned trips/day |
| --- | --- | ---: | ---: |
| 1.0 | `bf9314747d9117527a424b97c5da3cbadfb656831ce654b127477218c083add9` | 516,571.50311 | 16,603.53273 |
| 1.2 | `751a5bcd9710e458190687c45f634f796380a27b11cf501d47c950a214457d78` | 619,885.80374 | 19,924.23928 |

Both runs contained 61,260 paths and 1,066,562 ordered segments. The baseline
origin, path and segment rows matched A1 exactly. The 1.2 run retained the same
paths, coverage and unassigned reasons, and scaled all trip quantities by 1.2
within floating-point tolerance. Daily demand reconciled in both runs.

The full-network coverage evidence retained both uncertain-shelter cells.
`population150:38:31` was absent from the uncertain pieces of the selected
paths. An independent replay from the saved D tables reproduced the seven E0
density windows with maximum absolute error below `1.5e-12` people/km² and
reproduced the 750 m alternate-decay outdoor totals.

The shared D0 search reproduced the original A1 version and all six table
checksums. The active planning snapshot and both historical pedestrian
artifact lookups were verified. Ruff lint and format passed. The Windows
backend regression passed 441 tests with one skip.

The local D verification bundles are under
`D:/Aostfalia/tmp/uas-iteration-023-standalone-d/artifact-root/.logbuch/artifacts/pedestrian-assignment/`.

### Compatibility follow-up

Rechecked the existing workflows on the H/D implementation. Frontend lint and
production build passed. Chrome passed all 69 regression tests and 14
real-stack smoke tests, including the offline sample CLI, map layers, route
planning, and verified downloads.

The existing Hannover pedestrian-exposure API served all 18,574 grid cells
for 13:00–16:00 from the active snapshot. For the saved `rheuma-podbi` to
`mhh` research case, A*, Dijkstra and native ABIT* all returned successful
routes that passed independent validation. A* and Dijkstra reproduced the
previous length of 2,999.75 m and objective of 3,253.45 m. The 30-second
ABIT* run gave a length of 3,261.76 m and an objective of 2,483.06 m.

## Standalone H stage (3 December 2026)

Run the H0 model directly from the repository root.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-demand `
  data/hannover-part1-v4 `
  --mid-workbook data/.pedestrian-inputs/MiD23_SAE_Gemeindedaten.xlsx `
  --boundaries data/.pedestrian-inputs/vg250-hannover.gml `
  --boundary-release 'VG250, 2025-01-01 (BKG catalogue)' `
  --model H0
```

Add `--walking-demand-factor 1.2` for a sensitivity run. Python callers can use
`harmonize_demand(..., model="H0", demand_adjustment=...)` on a prepared
population grid. The CLI returns the bundle directory. Pass that directory to
`load_demand()` from `uas_planner.acquisition.pedestrian_demand` to restore the
grid, municipal shares and daily demand in a fresh process. The existing
`study-pedestrian-prepare` workflow uses the same H computation.

The bundle contains `demand.parquet`, `grid.parquet` and `manifest.json`.
The demand table stores the source cell and municipality, population share,
baseline and effective daily trips, and coverage status. Missing shares have
null population and trips. Both tables embed the actual H model, effective
settings and source receipts. The demand metadata references its companion grid
by checksum. The geometry key stays the same when only the coefficients change.

| Factor | Saved H artifact version | Daily walking trips |
| --- | --- | ---: |
| 1.0 | `d49c860dc7c579f904e4529be1c348b1221216f147563e9b0edb9f618c713043` | 533,175.03585 |
| 1.2 | `3893f607b05fec437c325950e8cfd34960ab7af2f998ee1a3f093d4cc3e1f450` | 639,810.04302 |

Both CLI runs used a Hannover study copy containing the manifest and GHSL
raster, with the SAE workbook and BKG boundaries supplied separately. Both
bundles reloaded in a fresh process with their original model histories,
18,574 grid cells and 19,511 cell–municipality rows.

Every H0 demand share matched the corresponding pre-destination origin audit
row in the legacy A1 bundle. The adjusted version scaled every known share by
1.2 while retaining its baseline value, population and coverage. Full
preparation through the shared H entry point reproduced all six Iteration 022
A1 files under version
`250305ae65d4f016b0fae4442b1e29f0551bf4947e8475642cc51031109fdccd`.
The active planning snapshot hash was unchanged. Ruff lint and format passed.
The Windows backend regression passed 440 tests with one skip.

The local H verification bundles are under
`D:/Aostfalia/tmp/uas-iteration-023-standalone-h/artifact-root/.logbuch/artifacts/pedestrian-demand/`.

## Implementation

The [implementation plan](../../plan/iteration-023.md) adds an optional
adjustment between calculating each cell–municipality share's daily walking
demand and snapping it to the walking network. The adjustment receives the
source cell ID and the municipality ID. The corrected share supplies both the
origin audit row and the total passed to spatial allocation. The raw GHSL
population and the source receipts remain the original inputs.

Use the existing `study-pedestrian-prepare` command with
`--walking-demand-factor 1.2 --artifacts-only` for an independent sensitivity
run. The factor must be finite and positive. Omission and explicit `1.0` use
the existing model representation. Corrected preparations record the
adjustment configuration under `parameters.demand_adjustment` in the bundle
manifest. All six Parquet schemas are retained.

Python callers can pass an object implementing `DemandAdjustment` as the
`demand_adjustment` keyword to `prepare_product()`. For example, an experiment
can provide the following rule and pass `CellFactors()` to that entry point.
The IDs below are illustrative and belong to the selected study grid.

```python
class CellFactors:
    factors = {"population150:38:31": 1.2, "population150:39:30": 0.9}

    def adjust(self, cell_id, municipality_id, daily_trips):
        return daily_trips * self.factors.get(cell_id, 1.0)

    def configuration(self):
        return {"type": "cell-factors", "version": 1, "factors": self.factors}
```

The test fixture verifies that two source cells are scaled separately before
their demand is combined at a shared walking node. A third cell uses the
fallback factor. The coverage fixture verifies known zero, partial and missing
GHSL counts. The CLI rejects non-finite factors before preparing artifacts.

## Hannover A1 comparison

Rebuilt the reference from release `2a52329` using the saved
`hannover-part1-v4` sources, cap `6`, and the 2,500 m walking limit. The current
code, with the factor omitted and with explicit `1.0`, returned the same
reference version and matching checksums for all six Parquet tables. The
comparison used `--artifacts-only` with an isolated `UAS_DATA_DIR`.

| Preparation | Artifact version | Daily walking trips |
| --- | --- | ---: |
| Iteration 022, omitted factor, and explicit `1.0` | `250305ae65d4f016b0fae4442b1e29f0551bf4947e8475642cc51031109fdccd` | 533,175.03585 |
| Factor `1.2` | `3a670239c25447509dd7023330a7ff541f92f7d3a950c989e0bbedbbc313974c` | 639,810.04302 |

The `1.2` preparation kept identical exposure-cell and walking-segment files.
It retained 18,574 grid cells, 61,260 paths, and 1,066,562 segments. The
independent comparison verified every origin trip count, path trip count,
known M0 density, and ledger amount against the factor, with maximum
absolute rounding differences below `5e-10`. It verified all seven time windows,
`null` placement, and daily and person-minute accounting. The 1,143 unresolved
cells kept their original coverage reasons.

The local comparison bundles are under
`D:/Aostfalia/tmp/uas-iteration-023-demand/artifacts-root/.logbuch/artifacts/pedestrian/`.
The active planning snapshot SHA-256 remained
`6cd96fd7bf0a76c23cc538c57b22c5be2c1ca1e0581ec49c3fb714cc54c010e8`.
Both pre-existing pedestrian lookups and the artifact manifest referenced by
historical Route Logbook runs resolved after the comparison.

## Regression checks

- Ruff lint and format passed. The full Windows backend run passed 439 tests
  with one skip. Native OMPL was run on the Windows host after the sandbox
  encountered an invalid handle during initialization.
- Frontend lint and production build passed. All 69 Chrome regression tests
  and 14 real-stack smoke tests passed. The production build reported the
  existing bundle-size advisory.
- The active Hannover pedestrian map API returned 18,574 cells for the
  13:00–16:00 window. On the saved `rheuma-podbi` to `mhh` case, A*, Dijkstra,
  and native ABIT* all returned successful routes and passed independent
  validation. A* and Dijkstra matched at length 2,999.75 m and objective
  3,253.45 m. The 30-second ABIT* run gave length 3,174.58 m and objective
  2,254.23 m.
