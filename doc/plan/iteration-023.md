# Iteration 023 — Pedestrian demand adjustment and independent experiment stages

The 2 December demand adjustment is [implemented and verified locally](../iteration/iteration-023/outcome.md).
The 3 December standalone H delivery is
[implemented and verified locally](../iteration/iteration-023/outcome.md#standalone-h-stage-3-december-2026).
The standalone D delivery is also
[implemented and verified locally](../iteration/iteration-023/outcome.md#standalone-d-stage-3-december-2026).
The standalone E0 delivery and replaceable two-dimensional time profile are
[implemented and verified locally](../iteration/iteration-023/outcome.md#standalone-e-stage-3-december-2026).
The standalone O0 delivery is
[implemented and verified locally](../iteration/iteration-023/outcome.md#standalone-o-stage-3-december-2026).
The four baseline model IDs and the
reserved variants are defined in the [model catalogue](../decisions/pedestrian-model-stages.md).

## Scope and baseline

Use the Iteration 022 release at `2a52329` and the saved Hannover–Lehrte study
`hannover-part1-v4` as the comparison baseline. Implement the first extension
interface in this iteration. It adjusts modelled daily walking departures
before they are assigned to the walking network.

The baseline multiplies a grid cell's 2020 GHSL resident population share in
each municipality by that municipality's MiD 2023 daily walking rate. The rate
is the estimated daily trips per resident multiplied by the share of trips made
on foot. The MiD municipal estimates are attributed by residence. MiT is the
tabulation tool used to obtain the separate departure-time and duration profiles
from the MiD survey. Walking from employment sites and other non-residential
origins can be underrepresented by a residential origin model. Treat the size
and spatial pattern of that difference as empirical questions. A global factor
is a sensitivity parameter until calibrated against comparable observations.
[Project source inventory](../data-sources/07-mid-2023.md) ·
[MiD SAE methods, page 6](https://www.mobilitaet-in-deutschland.de/pdf/MiD2023_SAE-Bericht.pdf#page=6) ·
[GHSL product description](https://human-settlement.emergency.copernicus.eu/ghs_pop2023.php).

## Demand adjustment interface

Add `DemandAdjustment` as a Python protocol in `core/pedestrian_demand.py`.
Its method takes the source `cell_id`, the municipality ID, and the baseline
`daily_trips` in trips per day. It returns corrected daily trips for that cell
and municipality. Each implementation supplies versioned, serializable
configuration for reproducibility. Expose one implementation, `ScaledDemand`,
with a default factor of `1.0` and a CLI option named `--walking-demand-factor`
on the existing `study-pedestrian-prepare` command.

```text
baseline_daily_trips = GHSL residents in the cell–municipality share × MiD walking rate
corrected_daily_trips = baseline_daily_trips × walking_demand_factor
```

Require a finite, strictly positive factor. Validate corrected values and totals
before publication. Preserve the difference between a known zero and a missing
value. The built-in factor scales known demand, including the quantified part of
partially covered cells, with existing coverage handling. The input GHSL
population, official MiD rates, and source receipts remain the original values.
A uniform factor changes the scale of demand and preserves its spatial shares.
An office cell with zero baseline demand still has zero demand under
multiplicative scaling. A new demand source for an uncovered area would also
need its own coverage and origin assignment rules.

### Cell-specific factors

Allow Python callers to pass a `DemandAdjustment` to `prepare_product()`.
A cell-specific implementation can look up a factor by the source `cell_id`
in the selected study, for example `1.2` for one cell and `0.9` for another.
Use `1.0` as the fallback for cells absent from the example mapping. Apply the
same cell factor to each of that cell's municipal shares. The municipality ID
in the interface also permits a future implementation to distinguish between
shares in a boundary cell. Resolve the factor before grouping contributions
by snapped origin, since two cells can share one walking node.

The factor changes trips **starting** in a cell. It can therefore change
exposure in other cells reached by those trips. It leaves the source GHSL
population unchanged. Verify cell-specific behavior through the Python
interface in this iteration. The command-line option exposes the uniform factor.

## Integration and artifact contract

1. Pass the adjustment from `cli.py` through `acquisition/pedestrian.py` into
   `acquisition/pedestrian_inputs.py::estimate_departures`. Apply it once per
   cell–municipality share after the GHSL population split and before snapping
   origins or grouping their demand. Use the same corrected share to form the
   cell total and populate the origin audit row.
2. Carry corrected daily trips through candidate weight allocation, M0, and the
   demand ledger. The existing network, snap and walking-distance limits,
   destination selection, relative destination weights, shelter rules, and MiT
   time profiles continue to apply. Keep the existing rules for unresolved
   coverage and unassigned demand.
3. Keep the six A1 Parquet schemas. For corrected preparations,
   `walking_origin_allocations.parquet.daily_trips` is the adjusted daily demand
   before destination allocation. `allocated_population` still holds the GHSL
   share. Document that distinction in the manifest and record the adjustment
   type, version, and effective factor in the model and bundle identity. A
   changed factor produces a separately identifiable artifact. Omitted and
   explicit `1.0` must follow the same baseline behavior and resolve to the
   same artifact as each other.
4. Reuse normal preparation and `--artifacts-only`. Run the experimental
   comparison in artifact-only mode. Verify the active planning snapshot and
   Route Logbook lookup before and after the comparison. Existing bundle versions
   and historical run references must remain readable.

## Acceptance

1. On a focused fixture, verify mixed municipal shares, a known zero, partial
   and missing GHSL coverage, an unsnapped origin, and an origin with no reachable
   destination. Confirm that each applicable share is scaled once, partial
   known quantities remain in the existing unresolved demand accounting, and
   invalid factors fail before publication. Inject a cell-specific adjustment
   with different factors for two cells that snap to the same origin. Check
   their individual audit rows and the sum of their corrected trips at the
   shared node. Include an unlisted cell to check the fallback.
2. Prepare the reference A1 bundle from `2a52329` in artifact-only mode with
   the saved Hannover–Lehrte inputs, destination cap `6`, and 2,500 m walking
   network limit. Use those settings to compare an omitted factor and explicit
   `1.0` with the reference for all six A1 tables, seven M0 windows, coverage
   reasons, and ledger totals. Record artifact IDs and checksums and verify that
   historical references still resolve.
3. Prepare one artifact-only comparison with factor `1.2`. Use it as a
   synthetic validation case. Confirm that path IDs, distances, raw destination
   attractiveness, segment geometry assignments, population and coverage match
   the equivalent baseline. Confirm that daily trip allocation, known M0
   densities and demand-ledger amounts scale by `1.2` within floating-point
   tolerance. Check that `null` densities and missing audit values remain `null`.
   Reconcile total daily demand against assigned and unassigned trips, and
   reconcile the person-minute categories to the budget in each time window.
4. Run existing backend and frontend regression checks. Verify the current CLI,
   API, and map behavior with the default snapshot. Check the existing route
   objectives, including pedestrian exposure with A*, Dijkstra, and ABIT*.
   Record evidence in `doc/iteration/iteration-023/` when implementing the plan.

## Standalone experiment stages

Proposed on 3 December. Deliver replaceable interfaces and runnable adapters
for H0, D0, E0 and O0. The catalogue reserves the other identifiers for later
research. Selecting a reserved model should give an explicit unsupported-model
error. The existing preparation and route commands remain compatibility entry
points. Keep stage exports opt-in while establishing baseline parity.

### First delivery — stop after H

1. Expose `harmonize_demand(population, sae_data, mobility_statistics=None, model="H0", ...)`
   as the H entry point in the acquisition layer. Inputs include the study grid
   and municipal boundaries. H0 uses the existing GHSL/SAE calculation in
   `pedestrian_inputs.py`. A future H implementation may first derive regional
   coefficients from a whole reference dataset. Reuse `DemandAdjustment` for
   the existing global and per-cell sensitivities after baseline estimation.
2. Return a demand result and support publishing it on its own. Propose
   `demand.parquet` with one row per source cell and municipality, including
   allocated residents, baseline and effective trips/day, and source coverage.
   The manifest references the exact cell grid, geometry, CRS and areas used by
   D. Preserve municipal splits, known zeroes, missing shares and quantified
   partial coverage. Summing supported shares gives the cell demand. Walking
   origin IDs and destination reachability are determined later by D.
3. Offer a standalone CLI operation, provisionally `study-pedestrian-demand`.
   It can stop after writing the H artifact and printing its location and version.
   Make `prepare_product()` use the same H computation internally. Its existing
   `--artifacts-only` switch continues to produce a complete A1 bundle.
4. Accept H when it runs with the walking network, destinations, time profiles
   and flight planner unavailable. Reload the saved H output in a fresh process.
   Reconcile Hannover H0 with the verified 533,175.03585 trips/day and compare
   every share with the baseline origin audit before snapping. Repeat the shared
   origin and partial-coverage fixtures with custom factors. A second call with
   different factors must produce a distinct artifact.

### H0 municipal walking-rate CSV

Implemented and verified with Hannover data. See the
[implementation outcome](../iteration/iteration-023/outcome.md#direct-h0-municipal-walking-rate-input-3-december-2026).

Add a direct municipal rate input to the standalone H0 command and Python
interface. The existing SAE workbook workflow remains the reference. Both
inputs supply the same municipal rate map to the existing demand calculation.

```csv
municipality_id,walking_trips_per_person_day
03241001,0.82
```

#### Input and calculation

1. Add `--walking-rates <csv>` to `study-pedestrian-demand`. Require exactly
   one rate source, either the new CSV or the existing `--mid-workbook`.
   Keep the study and municipal boundary inputs. Add an equivalent keyword
   to the Python H0 entry point and preserve existing workbook calls.
2. Read comma-delimited UTF-8, including an optional BOM. Interpret
   `municipality_id` as an eight-digit German municipality code (AGS) and
   preserve leading zeroes. A rate is a finite nonnegative number expressed
   in walking trips per resident per day. Accept zero. Reject duplicate
   municipality codes, invalid rates, and missing rates for municipalities
   intersecting the study. Report the affected codes or CSV row numbers.
   A valid file may include municipalities outside the study.
3. Multiply each cell–municipality's GHSL resident share by the supplied
   walking rate. The CSV already expresses walking trips, so apply the rate
   directly. Calculate each municipal share separately for cells spanning a
   boundary. Apply an optional global or cell-specific demand correction
   afterwards, once per share. Preserve the existing coverage and null rules.

#### Outputs and provenance

- Keep `demand.parquet`, `grid.parquet` and their existing schemas. Keep
  their model metadata readable by the current D loader. D, E and O use the
  resulting H artifact through the established stage interfaces.
- For a CSV run, label the source as `direct-csv` in the H model record.
  Record the input filename, SHA-256, rate unit and effective study
  municipality rates in the manifest and Parquet provenance. Confirm the
  input content is stable during preparation. Record any demand correction
  separately from the input rates.
- Keep H0 as the calculation identifier for this direct-input option. An
  experiment with a different supplied rate series should identify its
  source when reported. The original workbook remains the SAE reference,
  and H1 and H2 retain their definitions as harmonization methods.

#### Acceptance

1. Derive a CSV from the saved Hannover SAE workbook at full floating-point
   precision. Run both methods on the same grid and compare every population
   share, baseline and adjusted trip count, coverage flag and total.
   Identical rates must give identical demand values and the same grid
   identity. The CSV result has a distinct artifact identity and source metadata.
2. Test a boundary cell with two different municipal rates, a zero rate,
   an extra valid municipality outside the study, and an optional correction.
   Verify that missing, duplicate, malformed and non-finite inputs fail before
   an artifact is published.
3. Read the CSV-sourced artifact in a fresh process and run D0 from it. Check
   that the source and H artifact version carry forward. Verify the default
   SAE H0 artifact and the existing full A1 workflow against their current
   reference versions. Keep the active planning snapshot and historical
   lookups available.

### E temporal profile packages

Implemented on 4 December. See the [usage and artifact notes](../iteration/iteration-023/outcome.md#e-temporal-profile-packages-4-december-2026).

The 4 December extension accepts the SONIA `temporal_profiles_v1` packages
through `study-pedestrian-exposure --assignment-bundle <D bundle> --model E0|E1|E2 --profile-package <directory>`
and the equivalent Python keyword. The directory is one model package.
The existing no-package E0 CLI, Python time providers, A1 preparation and O0
reader keep their existing contracts. E1 and E2 require a matching package.

1. Read the schema-v1 manifest and verify the four input SHA-256 receipts.
   Validate units, Berlin clock windows, CSV row structure, probability mass,
   distinct departure interval coverage modulo 1440, and rule definitions.
   Integrate uniform starts with fixed representative durations using the
   existing overlap kernel and its periodic day handling. Compute the profile
   values from the probability rows. Keep the two reference CSVs available
   as independently supplied acceptance fixtures.
2. Resolve exactly one rule per path before allocating. E0 and E1 select a
   single unconditional profile. E2 uses inclusive lower and exclusive upper
   bounds on the total walking network length from D. Reject unsupported
   rule fields, missing or invalid lengths, and ambiguous or absent matches.
3. Keep the D assignment, proportional segment allocation, shelter accounting
   and unresolved cell masks. Group path contributions by selected profile,
   then apply each group's expected minutes to the seven windows. Reconcile
   the applicable person-minute budgets. For E2, trips without a path retain
   their daily ledger count, and their window person-minutes are unknown
   because a length-dependent profile cannot be selected.
4. Publish versioned, independent E artifacts. Package runs include annotated
   walking paths, the unchanged origin and segment data, the exposure grid,
   windowed densities and ledger. Record the package version, input hashes,
   allocation implementation version, resolved path counts and daily trips
   by profile. Keep the D artifact and existing E versions reusable.

#### Package acceptance

The package runs, independent comparisons and backend regression results
are recorded in the [4 December outcome](../iteration/iteration-023/outcome.md#hannover-k6-package-verification).

- Fix the same saved Hannover K6 D0 artifact for all three models. Compare
  all expected window minutes with the supplied reference at an absolute
  tolerance of `1e-9` minutes and check the resolver fixture boundaries.
- Compare package E0 with built-in E0, including the 31.13301808980022-minute
  mean duration, cell density and identical masks. Check E1 single-profile
  selection and E2 path-specific person-minute reconciliation. Try invalid
  hash, probability, interval and rule fixtures.
- Check the existing E0 Python provider, no-package CLI, A1 and O0 against
  their compatibility checks. Reuse the active snapshot and saved artifacts.

### Subsequent deliveries

| Stage and proposed entry point | Standalone result | Implementation and acceptance |
| --- | --- | --- |
| D: `assign_destinations(demand, destinations, walking_network, model="D0")` | Origin assignments linked to H shares, OD trips/day, ordered path and segment tables, unassigned demand by reason, and grid-level evidence needed to determine exposure coverage. | Extract D0 from `core/pedestrian_exposure.py::allocate`. Preserve origin snapping, shared nodes, candidate limits, raw attractiveness, distance decay and deterministic ties. Carry shelter-uncertainty intersections for the full walking graph, including edges absent from selected paths. Load a saved H and reconcile assigned plus unassigned trips to demand. Stop before time-window calculations. |
| E: `estimate_exposure(assignment, mobility_profiles, model="E0")` | Exposure grid with area, density in people/km² by time window, coverage status/reason, and person-minute ledger. | Use `exposure_provider.py` as the E boundary. Its timing component can later accept a two-dimensional distribution, with optional origin and destination context for a four-dimensional model. Replay E0 from saved D without walking-network search. Preserve covered, outdoor, outside, unresolved and unassigned accounting, boundary ownership and legacy sensitivity results. Compare all seven windows and the coverage mask with the saved baseline. |
| O: `optimize_routes(exposure, flight_domain, flight_request, approach="O0", solver=...)` | Route geometry, objective components and values, validation and solver metrics. The result contract can later carry a Pareto set. | Adapt the existing regional planner and `PedestrianRouteCost` to consume an explicit E version, including non-active experimental versions. Carry its coverage mask through feasibility checks. Retain the graph and continuous-space solvers and independent route validation. Changing only weights, solver or flight endpoints reuses the saved E. |

The existing allocator performs destination search and spatial exposure accounting
in the same loop. Separate their responsibilities while preserving streamed Parquet
output. Give D artifacts the grid identity, source coverage, origin diagnostics and
raw candidate information E needs. Verify legacy alternate-decay results using
the saved candidates and attractiveness. A paths-only replay can miss cells
flagged by another uncertain edge in the full network.

### Reuse, provenance and compatibility

Each proposed stage can return its result in process or publish an immutable
result that the next stage can load by version. Reuse the repository's artifact
writer and manifest checksums. Record stage and model ID, implementation and
schema version, effective configuration, direct input fingerprints and upstream
artifact versions. Check compatible study, grid, CRS, units and schema on load.
Keep experiment runs separate from activation of the default snapshot.

Apply the [per-output model record](../decisions/pedestrian-model-stages.md#model-record-for-every-output)
to each stage bundle and standalone export. For acceptance, generate two H
artifacts with different factors, select the earlier one for D, and verify in
a fresh process that both the D manifest and its standalone export identify
the selected H version and factors. Repeat the lineage check through E and O,
including the solver in the route result.

| Experiment change | Reuse | Run to answer the experiment |
| --- | --- | --- |
| H adjustment or harmonization data | Grid and applicable population inputs | H alone for daily demand. To obtain a new final route, continue with D, E and O. |
| D model, network or candidate settings | Compatible H | D alone for OD paths. Continue with E and O when a final route is needed. |
| E model or temporal profile | Compatible D and its H lineage | E alone for a new exposure map. Run O only when a route is requested. |
| O approach, solver or flight request | Compatible E | O alone. |

Use the nearest *sufficient* saved input. For example, a future purpose-aware model
may require data absent from a D0 artifact. Report the missing field and earliest
stage or source to refresh. Never silently substitute the active snapshot.
Test stop/resume in fresh processes with upstream builders disabled, reject an
incompatible or altered artifact, and compare the recomposed baseline to all six
legacy A1 tables, the map and the route checks. Keep default CLI/API/UI behavior,
historical Logbook references and six-table A1 identities covered by regression.

## Project workflow

Use the [handoff workflow](../../HANDOFF.md#required-workflow) for implementation
tracking, testing, and delivery. Keep the comparison artifacts separate from the
active study and record the inputs and configuration with the verification results.
