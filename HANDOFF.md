# UAS Mission Planner — Handoff

## Current status

### Iteration 031 regional planning

- New dynamic weighted-sum results include route playback. The drone and
  preloaded E layers use the same flight clock. Live Chrome verified the
  Hannover 15:59:10 route at the 16:00 within-edge crossing and a reverse
  seek, with no new planning or exposure requests during playback.
- The regional map draws saved and exact-coordinate start and destination
  markers in a dedicated Leaflet pane above route and exposure layers.
- The web planner offers dynamic weighted sum beside static O0. It keeps
  both preparation modes and returns one budget-feasible candidate ranked
  by distance and traversal exposure. Historical arrival-aware requests
  retain their route sets. The Hannover 15:59:10 run used a 14,600 m budget
  and weights 0.1/0.9. Its single result crossed 16:00 inside a flight edge,
  and its GeoJSON score was verified from the two exposure windows. The
  focused backend regression passed 52 tests.
- Yao Yao's O adapters now live in `uas_planner.flight.route_search`. The
  planning and replay code imports them there. Historical imports under
  `uas_planner.legacy.yao_o` are compatibility aliases to the same modules.
  The affected regression passed 46 tests. Replaying the saved Hannover
  graph produced the same three routes, exposure values and window crossings.
- The local Hannover web dataset now selects directed A1 `36c5ac55…` through
  `inputs.json`. Its matching `b9ff681d…` network, facility scores, M4 and all
  four E bundles are registered in the workspace logbook. The panel retains
  the two preparation modes. Reuse jobs pin their A1 when queued and resume at
  the latest compatible artifact. The original archive remains selectable in
  backend configuration. Source jobs retain a prepared A1 when Windows blocks
  its final directory rename, so retry can continue at publication.
  The backend regression passed 731 tests with one skip. Live Chrome
  verified the unchanged two modes and a cached cross-window Hannover route.
- The [implementation plan](doc/plan/iteration-031.md) pins the accepted
  Hannover directed A1, full facility attractiveness and M4. [Issue #187](https://github.com/Hunter3304/uas-mission-planner/issues/187)
  is assigned to the Iteration 31 milestone. The integration branch is
  `iteration/031` and implementation is on `feature/187-regional-planning-artifacts`.
  [Draft PR #188](https://github.com/Hunter3304/uas-mission-planner/pull/188) targets the integration branch.
- The artifact planning panel supports reuse, source preparation, resumable
  runs, explicit E versions, O0 and qualified arrival-aware search. The
  arrival-aware result reports within-edge window transition times and
  positions from the same slicing function used by search.
- The departure-window overlay now displays a labeled saved-snapshot
  preview before the selected E artifact is available. It switches to
  the exact artifact when preflight or a planning run resolves that E.
- Arrival-aware web runs now build a missing schema 3 flight graph in the
  local planning cache, validate its mission horizon and screen all active
  E windows before search. The independently accepted and historical
  replay entry points retain their existing contract.
- Real Hannover Chrome verification resumed from a saved E with an empty
  flight graph cache. It returned three cross-window candidates before the
  40,000-label limit. The shortest displayed route switched at 16:00
  Berlin time, 1,500 m after departure and inside a flight edge.
- The reference archive and three B2 profiles are registered locally and
  their identities were verified. A local directed A1 replay produced all
  four E versions from the same facility-based M4 assignment and an O0
  Hannover route. Direct facility rescoring of the reference
  still requires its original directed network `1f43ec1c…` or compatible
  downstream artifacts. No independently accepted Hannover arrival-aware
  mission is registered locally.
  [Verification and remaining conditions](doc/iteration/iteration-031/outcome.md)

### Iteration 029 F09 local implementation

- Walking segment writers, weighted D publication, baseline and profiled
  E replay, and the A1 compatibility export validate segment lengths
  and continuity per path. The audited compensating errors are rejected.
  Frozen Hannover K6, K20 and accepted directed A1 passed read-only checks.
  [F09 verification](doc/iteration/iteration-029/outcome.md#f09--validate-walking-segment-lengths-and-continuity-per-path)

### WP1 · Researcher closure (2026-12-15)

F01/F07 and R1–R3 are closed within the [verified modeled contract](doc/audits/wp1-remediation-tracker.md).
Saved-graph consumers must follow the [schema-3 handoff](doc/flight-graph-interface.md).
Earlier snapshot replay requires explicit legacy mode. Hannover replacement
approval is pending and Stage 4 remains paused.

### Iteration 026 local implementation and verification (2026-12-14)

- The standalone `study-pedestrian-weight` command defaults to Yao Yao's
  M4 inverse-power model with exponent 1.297. Use `--model D0` for the
  original project model or `--model legacy` for the shifted config.
  The bundled legacy profile interprets its unlabeled offset as 0.5 km.
  Both JSON files ship from `backend/src/uas_planner/acquisition/config/`.
  The Hannover K20_S50 replay matched all 206,601 D.3 benchmark path
  probabilities to within floating-point precision.
- Three local E bundles generated from the same M4 assignment use Yao's
  `B2_selected_v1.1` E0, E1, and E2 profiles. Each bundle contains 18,574
  cells across seven windows. Their paths are in the `artifact_path`
  fields of `E0.json`, `E1.json`, and `E2.json` under
  `D:/Aostfalia/tmp/iteration-026-verify/E-B2-selected-v1.1/`.
- The discrete O0 path now uses `flight_graph.py`, `flight_exposure.py`,
  and `flight_solve.py`. Hannover A* and Dijkstra reproduced the
  pre-extraction routes and costs. ABIT* passed a standalone Hannover run
  and isolated tests. Repeated native calls in one Windows test process
  can still crash with an invalid-handle error also seen before extraction.
- `study-pedestrian-score-route` compares static and traversal-time exposure
  on saved geometry. The static Pareto Python adapter was verified on a
  small graph. `study-pedestrian-arrival-aware` runs the monotone or
  reference solver on a saved flight graph and E bundle. On the frozen
  Hannover graph with M4–E2, a 14,600 m budget, and a 40,000-label cap, the
  monotone run completed with six independently rescored routes after
  generating 158 labels. The reference run hit the cap before finding a
  route. Both methods agreed on complete synthetic cases.
- Flight graph exports now record stable edge IDs, nominal duration, and
  optional cruise energy. A local Hannover graph rebuilt at 30 m/s and 30 W
  retained all 638 edge IDs. Its E0, E1, and E2 cost tables each contain
  4,466 assessed edge–window rows under
  `D:/Aostfalia/tmp/iteration-026-verify/flight-graph-30w/edge-costs-B2-selected-v1.1/`.
- Pending work includes selecting the new methods through
  `study-pedestrian-optimize`, applying battery budgets in search, and
  reproducing the reported 4.59 to 5.01 exposure change
  once the original route, departure times, and metric units are identified.
  See the [plan](doc/plan/iteration-026.md) and
  [verification record](doc/iteration/iteration-026/outcome.md).

### Iteration 024 walking destination implementation and local verification (2026-12-05)

- The [release PR #170](https://github.com/Hunter3304/uas-mission-planner/pull/170)
  merged into `main` at `90f9ebc` on 6 December 2026 after the Linux,
  Windows, and frontend checks passed. Feature PR #169 is merged and its
  feature branch was removed locally and remotely. `iteration/024` is retained
  at `36e06cb`. Issue #168 and Milestone 22 are closed.
- The [plan](doc/plan/iteration-024.md) records six stratified cases, with K6
  and K20 each run at 2.5, 5, and 10 km. The revised strategy uses four equal
  distance bands and equal candidate quota shares. Tied remainder slots
  rotate by origin when K is indivisible by four.
  Keep the existing D0 weighting rule for the D.2 replay of each D.1 spatial A1.
- Select `knn` or `stratified` at run time through `study-pedestrian-candidates`.
  Both strategies share the spatial A1 schema and the `study-pedestrian-weight`
  D.2 consumer. The [outcome](doc/iteration/iteration-024/outcome.md) records
  usage and verification of the eight cases.
- Use `NIGHTFAST/D/D.1/` for spatial A1 and `NIGHTFAST/D/D.2/` for the
  corresponding weighted D assignments. Archive filenames identify the
  strategy, K, and walking-network distance limit.
- The Iteration 023 K6 archive and Iteration 022 K20 archive were checked
  against their recorded checksums. Study and OSM inputs, origin allocations,
  and the K6 subset of K20 paths and segments match. Both controls reproduced
  their archived path-level trip allocations exactly under D.2 replay.

### Default A1-compatible exports (2026-12-04)

- Use the original A1 layout as the default delivery format for future
  pedestrian experiments, including standalone H, D, E and O exports.
  Preserve the filenames, column names, types, units and null conventions
  of the corresponding legacy A1 tables. Include the tables available at
  the requested stage. Record the model and input versions in the manifest
  and put additional fields in separate tables when needed for compatibility.
- Keep `coverage_status`, `coverage_reason` and
  `municipality_allocations` in `exposure_cells.parquet`, and deliver
  windowed densities as `exposure_M0.parquet`. Record the actual E model in
  the manifest and path-level profile selection in `walking_path_profiles.parquet`.
- Use the original A1 tables as the compatibility reference. O route outputs
  have no corresponding table in the original A1 bundle, so document which
  compatible A1 inputs accompany the route output.
- This is the delivery convention. The E compatibility exporter is available.
  Wiring this convention into default standalone export entry points is
  separate implementation work.

### Iteration 023 release approved (2026-12-04)

- The user authorized pushing the staged pedestrian model interfaces and
  merging Iteration 023 through a pull request.
- The [matched B2 experiment](doc/iteration/iteration-023/outcome.md#hannover-h0d0k6e0-b2-experiment-4-december-2026)
  records the independently verified K6 exposure bundle and the ZIP
  delivered to the SONIA shared drive.

### Iteration 023 E temporal profile packages verified locally (2026-12-04)

- Use `study-pedestrian-exposure --assignment-bundle <D bundle> --model E0|E1|E2 --profile-package <directory>`
  for package experiments. E0 without a package uses the built-in profile.
  The new package branch records selected profiles and preserves the D
  coverage mask and proportional segment allocation.
- The [Hannover K6 verification](doc/iteration/iteration-023/outcome.md#hannover-k6-package-verification)
  records 56 matching expected minutes, 30 successful resolver cases,
  identical coverage masks and reconciled ledgers for all three models.
  The built-in E0 replay retained its earlier artifact version. Legacy A1
  reproduced its manifest and all six table checksums. The backend suite
  passed 459 tests with one symlink-permission skip.

### Iteration 023 direct H0 walking rates verified locally (2026-12-03)

- `study-pedestrian-demand --walking-rates <csv> --model H0` accepts
  `municipality_id,walking_trips_per_person_day`. The H bundle records the
  CSV checksum and matched rates. `--mid-workbook` remains supported.
- The [outcome](doc/iteration/iteration-023/outcome.md#direct-h0-municipal-walking-rate-input-3-december-2026)
  records identical demand values and D0 assignments from equivalent
  Hannover rates, D0 lineage back to the CSV, and exact legacy A1 output
  checksums. The backend suite passed 459 tests with one skip.

### Iteration 023 standalone O verified locally (2026-12-03)

- `study-pedestrian-optimize --exposure-bundle <path> --approach O0` plans
  from a verified E version with A*, Dijkstra or ABIT*. The route JSON,
  GeoJSON and manifest record the actual H–D–E–O model chain, weights and
  solver, with an applied ABIT* seed when supplied.
- The [outcome](doc/iteration/iteration-023/outcome.md#standalone-o-stage-3-december-2026)
  records four Hannover routes validated against two E versions and a
  synthetic detour around missing exposure. The existing map API, active
  snapshot route and historical lookups were verified. The backend passed
  445 tests with one skip. Chrome passed 69 regression and 14 smoke tests.

### Iteration 023 standalone E verified locally (2026-12-03)

- `study-pedestrian-exposure --assignment-bundle <path> --model E0` replays a
  selected D artifact. It publishes the grid, seven density windows, the
  people-minute ledger and the actual H–D–E model history. Python supports
  the current MiT profile and a replaceable two-dimensional joint density.
- The [outcome](doc/iteration/iteration-023/outcome.md#standalone-e-stage-3-december-2026)
  records 130,018 verified cell-window rows for each H factor and exact
  legacy A1 checksums. The active snapshot and historic artifact lookups
  were verified. The backend passed 444 tests with one skip. Chrome passed
  69 regression and 14 real-stack smoke tests.

### Iteration 023 standalone D verified locally (2026-12-03)

- `study-pedestrian-assign --demand-bundle <path> --model D0` loads a selected H
  artifact, publishes walking assignments and coverage evidence, and records
  the actual H–D history in every table. `load_assignment()` verifies the
  bundle before replay.
- The [outcome](doc/iteration/iteration-023/outcome.md#standalone-d-stage-3-december-2026)
  records 61,260 paths and 1,066,562 segments for each Hannover H factor,
  exact baseline A1 parity and successful E0 reconstruction from D evidence.
  The active snapshot and historical lookups were verified. The backend
  passed 441 tests with one skip.
- The [compatibility follow-up](doc/iteration/iteration-023/outcome.md#compatibility-follow-up)
  also passed 69 Chrome regression tests and 14 real-stack smoke tests.
  The active Hannover map API and the saved short-route case passed with
  A*, Dijkstra and native ABIT*.

### Iteration 023 standalone H verified locally (2026-12-03)

- `study-pedestrian-demand --model H0` independently publishes demand, the
  grid and model provenance. `load_demand()` restores the verified result.
  The existing full preparation shares the H computation.
- The [outcome](doc/iteration/iteration-023/outcome.md#standalone-h-stage-3-december-2026)
  records 19,511 shares reconciled against A1, two factors tested without OSM
  inputs, unchanged default A1 checksums and 440 backend passes with one skip.

### Iteration 023 stage design and model names recorded (2026-12-03)

- The [model catalogue](doc/decisions/pedestrian-model-stages.md) records the
  confirmed H0–D0–E0–O0 pedestrian baseline and the reserved research variants.
- The [revised plan](doc/plan/iteration-023.md#standalone-experiment-stages)
  prioritizes standalone H output, then D, E and O replay from compatible saved
  inputs. The 2 December adjustment remains the implemented first increment.
- Every new staged output must retain the actual model chain and effective
  settings when exported or resumed from saved inputs.

### Iteration 023 walking-demand interface verified locally (2026-12-02)

- The [plan](doc/plan/iteration-023.md) and
  [verification record](doc/iteration/iteration-023/outcome.md) cover the first
  interface. `study-pedestrian-prepare --walking-demand-factor` applies a
  uniform multiplier. Python callers can supply a cell-specific rule.
- Omission and explicit `1.0` reproduced the Iteration 022 A1 artifact. The
  `1.2` comparison verified all six tables, all seven M0 windows, and the
  demand ledger. The active snapshot and historical Logbook lookups held.
- Ruff, 439 Windows backend tests with one skip, 69 Chrome regression checks,
  and 14 real-stack smoke checks passed. A*, Dijkstra, and ABIT* passed
  independent validation on the saved Hannover short route. The joint timing
  profile and route objective interfaces remain follow-up designs.

### Iteration 022 walking-distance experiments verified (2026-12-02)

- Prepared two Hannover A1 bundles from `iteration/022` at `ece6d94`, with
  `k=50` and walking-network limits of 5,000 m and 10,000 m. Both used the
  previous saved study and artifact-only preparation. The 5 km bundle is
  `7abca18ddb640dcd15a5cdaf6b246bd841604416ca623e760a382fb920b6106d` and the
  10 km bundle is
  `d0f31815f13834e735aaefb6a60ceb0ab1a138e945efa944cc380cbfdc5fd05a`.
- The 5 km bundle has 512,177 paths, with 27,129 beyond 2.5 km and a maximum
  length of 4,999.25 m. The 10 km bundle has 518,410 paths, with 6,233 beyond
  5 km and a maximum length of 9,998.73 m. Shorter-limit candidate IDs,
  lengths and raw attractiveness matched the corresponding subsets in the
  wider bundles. All path pieces, seven M0 windows, demand ledgers and ZIP
  member checksums passed verification.
- ZIPs are under
  `D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/iteration-022/distance-limits/`.
  Each preparation restored its process-local settings to 2,500 m. A fresh
  default search and the active snapshot verified the 2,500 m cutoff and
  the initial active snapshot hash and lookup.

### Iteration 022 merged and two Hannover A1 data bundles delivered (2026-12-02)

- [Release PR #164](https://github.com/Hunter3304/uas-mission-planner/pull/164)
  merged at `2a52329` after the release PR and iteration push passed Linux,
  Windows and frontend checks. The retained `iteration/022` head is `ece6d94`.
  The local main matches `origin/main`, and Issue #162 and Milestone 20 are
  closed. [Feature PR #163](https://github.com/Hunter3304/uas-mission-planner/pull/163)
  merged at `4d1f5f7` and its feature branch was removed locally and remotely.
- Each newly prepared `walking_paths.parquet` carries the raw
  `destination_attractiveness` count. Both completed variants matched the
  independently reconstructed OSM counts on every path. Original path fields
  and the other five Parquet files matched Iteration 021. The Windows backend
  passed 433 tests with one skip.
- The verified `k=20` and `k=50` ZIPs are in
  `D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/iteration-022/`.
  The user removed `k=100` from the delivery, and its incomplete stage was
  stopped and removed. The [outcome](doc/iteration/iteration-022/outcome.md)
  records package versions, checksums and validation.

### Iteration 021 merged and Hannover A1 data delivered (2026-12-02)

- [Release PR #161](https://github.com/Hunter3304/uas-mission-planner/pull/161)
  merged at `67752d9` after Linux, Windows and frontend checks passed for the
  release PR and the `iteration/021` push. The retained iteration head is
  `6f246fc`, and its tree matches the merged main tree. The active checkout
  matches `origin/main`. Issue #159 and Milestone 19 are closed.
- [Feature PR #160](https://github.com/Hunter3304/uas-mission-planner/pull/160)
  merged into `iteration/021` at `5654b51` after Linux, Windows and frontend
  checks passed. Both feature refs were removed and verified. The local
  Windows backend passed 433 tests with one skip.
- The default `k=6` snapshot is active with the new GHSL origin table and
  manifest rules. The five original Parquet files match the Iteration 020
  checksums, and the earlier run references still resolve. The three
  artifact-only runs retained the active snapshot hash and lookup.
- The `k=20`, `k=50` and `k=100` bundles and their verified ZIPs are complete.
  The ZIPs are under `D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/`.
  See the [outcome](doc/iteration/iteration-021/outcome.md) for all versions,
  path and segment counts, timings, checksums and reconciliations.

### Iteration 020 merged into main (2026-11-30)

- [Release PR #158](https://github.com/Hunter3304/uas-mission-planner/pull/158)
  merged at `4c65ae9` after Linux, Windows, and frontend checks passed. The
  retained `iteration/020` head is `3108381`. Milestone 18 and all four
  feature issues are closed. The merged feature branches were removed locally
  and remotely, and the active checkout was synchronized with `origin/main`.
- The [implementation plan](doc/plan/iteration-020.md) and
  [verification record](doc/iteration/iteration-020/outcome.md) cover the
  231 historical A3 rows, the Hannover A1 and A2 Parquet bundles, and the
  SQLite links. The real ABIT* smoke route recorded applied seed `12345`.
  The combined Windows backend passed 430 tests with one skip, and Chrome
  passed all 69 tests.
- The historical CSV is in `D:\Aostfalia\praxis\78\Experiment`.
  A1 and A2 Parquet bundles and the three verification runs are in the active
  checkout's `data/.logbuch/`. The locked Windows environment now includes
  PyArrow and the native OMPL wheel.

### Iteration 019 merged into main (2026-11-28)

- [Release PR #149](https://github.com/Hunter3304/uas-mission-planner/pull/149)
  merged at `c43b893` after the Linux, Windows, and frontend checks passed.
  The two feature PRs merged into retained `iteration/019` at `e5679c8`.
  Issues #145 and #146 are closed and both feature branches were removed.
- Existing web, API, and CLI routing entries passed regression checks against
  Iteration 018. The two [public Hannover ZIPs](https://github.com/Hunter3304/uas-mission-planner/releases/tag/hannover-data-v1)
  passed the new README's first-route exercise in Windows and Ubuntu clean
  checkouts. See the [verification record](https://github.com/Hunter3304/uas-mission-planner/blob/main/doc/iteration/iteration-019/outcome.md).
- Implementation and verification used isolated worktrees. This checkout's
  pre-existing local edits and `data.zip` were preserved.

### Iteration 018 merged into main (2026-11-28)

- [Logbook PR #142](https://github.com/Hunter3304/uas-mission-planner/pull/142)
  and [benchmark PR #143](https://github.com/Hunter3304/uas-mission-planner/pull/143)
  merged into `iteration/018` after Linux Python, Windows Python and frontend
  checks passed. The retained iteration head is `3587e14`.
- [Release PR #144](https://github.com/Hunter3304/uas-mission-planner/pull/144)
  merged into `main` at `c2cc691`. The
  [iteration push](https://github.com/Hunter3304/uas-mission-planner/actions/runs/46173226449),
  [release PR](https://github.com/Hunter3304/uas-mission-planner/actions/runs/46173304472)
  and [merged-main push](https://github.com/Hunter3304/uas-mission-planner/actions/runs/46173642724)
  passed all three checks. The main tree matches the verified iteration tree.
- Issues #140 and #141 and Milestone 16 are closed as completed. Both merged
  feature branches were removed locally and on GitHub, and prune and ref
  checks verified cleanup. The local `main` matches `origin/main`, and the
  benchmark exports remain at `D:\Aostfalia\praxis\78\Experiment`.

### Iteration 018 benchmark completed and verified (2026-11-27)

- [Milestone 16](https://github.com/Hunter3304/uas-mission-planner/milestone/16)
  tracks [Issue #140](https://github.com/Hunter3304/uas-mission-planner/issues/140)
  for the logbook and
  [Issue #141](https://github.com/Hunter3304/uas-mission-planner/issues/141)
  for the [benchmark](doc/plan/iteration-018.md). Both issues were assigned to
  the milestone before their local feature branches were created.
- The logbook implementation is at `df95c39`, and the benchmark ran from
  commit `78b307e`. The backend passed 425 tests with one skip, the final
  focused suite passed five, and all 69
  Chrome tests passed. The three real-input smoke routes and their exports
  reconciled. See the [verification record](doc/iteration/iteration-018/outcome.md).
- All 231 `iteration-018-baseline` cases succeeded in 4 h 35 min, with 77
  per algorithm and 33 per exposure window. The 231 CSV rows and 231 GeoJSON
  features matched the SQLite logbook by run ID. The output checksums matched
  `experiment.json`. All three exports are in
  `D:\Aostfalia\praxis\78\Experiment`.
- A* and Dijkstra objectives matched for all 77 paired configurations.
  ABIT* returned a lower objective in all 77 matches against A*, with a
  median paired reduction of 11.17%.

### Iteration 017 merged into main (2026-11-21)

- [Feature PR #138](https://github.com/Hunter3304/uas-mission-planner/pull/138)
  merged into `iteration/017` at `6d0d735`.
  [Release PR #139](https://github.com/Hunter3304/uas-mission-planner/pull/139)
  merged into `main` at `b3fa7d9` and closed
  [Issue #137](https://github.com/Hunter3304/uas-mission-planner/issues/137).
- Frontend and both Python jobs passed for the
  [feature PR](https://github.com/Hunter3304/uas-mission-planner/actions/runs/44925668254),
  the [iteration push](https://github.com/Hunter3304/uas-mission-planner/actions/runs/44926023849)
  and the [release PR](https://github.com/Hunter3304/uas-mission-planner/actions/runs/44926097553).
  The published main tree matches the verified feature and iteration trees.
- The local checkout is on synchronized `main`. The merged feature branch was
  deleted locally and on GitHub. Remote-tracking refs were pruned, and local
  and remote branch listings confirmed the cleanup. `iteration/017` is retained.

### Iteration 017 implemented and validated locally (2026-11-20)

- The [approved plan](doc/plan/iteration-017.md) is tracked by
  [Issue #137](https://github.com/Hunter3304/uas-mission-planner/issues/137)
  under [Milestone 15](https://github.com/Hunter3304/uas-mission-planner/milestone/15).
  The local `iteration/017` branch started at `fab46ce` and the implementation
  was prepared on `feature/137-weighted-pedestrian-routing`.
- Hannover Part 1 v4 now opens in outdoor pedestrian exposure mode with native
  ABIT* selected. A*, Dijkstra and ABIT* share the weighted objective and the
  saved-site and exact-coordinate workflows. Defaults are 0.1 for distance and
  0.9 for exposure. Pedestrian ABIT* defaults to 30 seconds and accepts up to
  120 seconds. Outdoor pedestrians and DIPUL share a row on wide screens.
- The short and long Hannover cases passed all ten route requests, including
  six native ABIT* runs. The separate 120-second request with manually entered
  endpoints and custom weights also passed. Backend regression was 412
  passed and one skipped, with 12 final focused cases passing. Frontend lint,
  build and all 69 browser tests passed. See the [outcome](doc/iteration/iteration-017/outcome.md).

### Iteration 016 merged into main (2026-11-20)

- [Feature PR #135](https://github.com/Hunter3304/uas-mission-planner/pull/135)
  merged into `iteration/016` at `c995010`. The merged feature branch was
  deleted locally and on GitHub, and remote refs were pruned and verified.
- [Release PR #136](https://github.com/Hunter3304/uas-mission-planner/pull/136)
  merged into `main` at `fab46ce`. Both PR checks passed frontend and Python
  on Linux and Windows. The verified runs are
  [44780460801](https://github.com/Hunter3304/uas-mission-planner/actions/runs/44780460801)
  and [44781108606](https://github.com/Hunter3304/uas-mission-planner/actions/runs/44781108606).
- The local checkout is on `main` and matches the remote commit. The remote
  main tree matches the tested feature tree. `iteration/016` is retained and
  issue #134 closed with the main merge. The local dataset and archive remain
  available for the reproduction workflow.

### Iteration 016 release approved (2026-11-20)

- The user authorized publishing the verified public-data pedestrian exposure
  and routing work and merging it into `main`. Release tracking is in
  [Issue #134](https://github.com/Hunter3304/uas-mission-planner/issues/134)
  and [Milestone 14](https://github.com/Hunter3304/uas-mission-planner/milestone/14).
- The release contains the implementation, tests, preparation guide and
  iteration evidence. The public inputs and prepared grids are acquired locally
  through the documented study-data workflow.

### Iteration 016 local route error diagnosed (2026-11-19)

- Replayed the reported Rheumapraxis Hannover–Podbielskistraße to MHH route
  at `2026-11-18T14:07:23+01:00`, 100 m AGL and 30 m/s. The default backend
  on port 8000 returned HTTP 500. It started before the Phase 2 source changes
  and was launched without automatic reload.
- The current Phase 2 planner produced a 2,999.75 m route on the 13:00–16:00
  exposure window and passed independent scoring and full-interval checks.
  The updated preview is on 5187 with backend 8017. Restart the 8000 backend
  before reusing the default 5173 frontend with the Phase 2 code.

### Iteration 016 Phase 2 implemented locally (2026-11-19)

- The approved pedestrian-routing mode is on `feature/134-public-pedestrian-map`
  with the Phase 1 changes. The regional API and shared map use the same saved
  exposure snapshot and the Berlin departure window. The default **Existing
  planning** workflow and route objectives remain available.
- The new mode uses A* on a 500 m search lattice and scores the 150 m exposure
  cells. It integrates `E` with a fixed reference of 100 people/km² and
  `J = L + E`. Missing exposure support excludes an edge, and independent
  scoring and complete-flight-interval checks gate successful results.
- The real MHH to MVZ Labor Limbach Lehrte case passed at 08:00 and 12:55 Berlin
  time on 7 October 2026. Both selected the same 15,281.83 m route. The exposure
  terms were 3,343.98 m and 4,341.76 m respectively. The later route arrived at
  13:03:29 and retained its departure window for exposure scoring.
- Backend 402 passed with one existing skip. Frontend lint/build and 69
  browser regression tests passed. Separate segment-by-segment recomputation
  matched all route components. The live browser reproduced the 12:55 route,
  matching map window, arrival notice and GeoJSON exposure score. See the
  [Phase 2 outcome](doc/iteration/iteration-016/phase-2.md).
  Remote publication remains separate from this local implementation.

### Iteration 016 Phase 1 implemented and validated locally (2026-11-18)

- Implemented the approved public-data [plan](doc/plan/iteration-016.md) on
  `feature/134-public-pedestrian-map` from `iteration/016` at `bb2baa6`.
  Existing Issue #134 remains open under Milestone 14. The original feature
  branch and rollback archive are retained. No remote changes were made.
- The local `data/.pedestrian-exposure/hannover-part1-v4.json` is from the
  verified public MiD workbook and Niedersachsen time and grouped-duration
  tables, BKG boundaries and the saved GHSL and OSM sources. There are seven
  windows across 18,574 cells. Municipal and GHSL coverage is complete, and
  17,431 cells across 93.87% of the map area have estimates. The map and API
  label the other 1,143 cells as unavailable. The person-minute ledger
  reconciles and a repeat offline build produced an identical snapshot.
- Backend regression suite 394 passed with one existing skip. Ruff checks,
  frontend lint/build, 68 mocked browser tests, and the live seven-window
  API/browser check passed. See the [Phase 1 outcome](doc/iteration/iteration-016/outcome.md),
  [preparation guide](doc/experiments/iteration-016.md) and
  [source inventory](doc/data-sources/07-mid-2023.md).
- Phase 2 covers the route objective and new planning mode. The seven windows
  pool all survey days and use a fixed spatial walking pattern. The archived
  microdata-dependent approach is historical.

### Iteration 016 rolled back at the user's request (2026-11-18)

- The user cancelled the approach because no pedestrian observation source was
  verified for the entire Hannover-Lehrte study area. The active local project
  is back on main `bb2baa6`, the merged Iteration 015 baseline.
- The cancelled implementation is retained locally at `8883adf` on
  `feature/134-hannover-pedestrian-map`. Follow-up documentation edits are in
  stash `a830470`. The prior handoff and Iteration 016 runtime and reference
  files are archived at `D:/Aostfalia/tmp/iteration-016-rollback-2026-11-18/`.
- The committed baseline and the saved source datasets are the active project
  state. The archive receipt lists the moved files and their hashes.
- The restored frontend build passed. All 32 selected backend regression
  tests for route costs, population and the study catalog passed.

### Presentation map pages and complete bilingual speech (2026-11-02)

- User requested dedicated OSM and DIPUL map pages comparable to the existing
  GHSL page, removal of visible development-status/iteration text, then explicitly
  requested removing the LGLN introduction and a German speech with full Chinese
  translation. This is a presentation change; terrain data/code remain intact.
- Updated deck has **11 slides**: OSM map 6, dedicated GHSL map 7, DIPUL map 8,
  original two-minute ABIT* hospital-to-laboratory video 9, matching results 10,
  next steps 11. Removed the LGLN row from the source table and all visible
  iteration labels, including the status sentence and old figure captions.
  Cover date now 2 November 2026; the original dark cover style is preserved.
- New OSM/DIPUL images are genuine map-region crops from the retained demo
  at 00:41.5 and 01:24.5, with editable labels/legends. No source geometry was
  changed. GHSL retains its existing map image; its text now explains population
  content, classes and planning use. DIPUL orange explicitly means unresolved
  scenario applicability, not a blanket prohibition.
- Full German speech plus paragraph-by-paragraph Chinese translation covers
  every slide, with six timed segments for the silent/subtitle-free demo. About
  1001 German words; suggested segment times total 10:25, allowing transitions
  within the requested 10–12 minutes. German slide notes match the new speech.
- Outputs in `D:/Aostfalia/outputs/drone_zwischenpraesentation_2026-11-02_maps/final/`:
  `UAS_Mission_Planner_Zwischenpraesentation_mit_Demo.pptx` and
  `Vortrag_DE_mit_chinesischer_Uebersetzung.md`. Validated outputs also copied
  unchanged to the previously delivered PPTX/script paths. Original nine-slide
  deck and prior script are preserved privately in this task's `.build/`.
- Used Artifact Tool for content and native tables, and PowerPoint to merge
  edited/new pages while preserving the embedded video. All eleven renders
  reviewed; package/layout/font/native-table checks and Artifact Tool import pass.
  Above-footer renders of unaffected slides match the prior version. Final
  PowerPoint video playback at slide 9 advanced 631 → 2147 ms. The embedded
  video hash is unchanged (`91893077d0261d5d6d2a8b9ef77cc8665b95083b646e916ab9dd391245deb929`).
  Final PPTX SHA256: `9da2f3dd6465dc1b570bfcc8a9b391ff99964718c9b70cf4584a534005aa9967`.
- No application, dataset or remote-publication changes were part of this task.

### Iteration 015 published and merged (2026-11-02)

- User authorized publishing the latest `iteration/015` feature work and merging
  it into `main`. Fresh local checks pass: backend 391 passed / one existing skip
  (168.86 s), Ruff/format, frontend lint/build and 67 mocked browser cases.
  All 14 distinct smoke cases pass; one Chrome launch needed an isolated rerun.
  Both the branch-push and PR GitHub Checks runs passed Linux Python, Windows
  Python and frontend jobs before merging.
- Published `iteration/015` at `26d430b`; [PR #133](https://github.com/Hunter3304/uas-mission-planner/pull/133)
  merged into `main` at `bb2baa6`. The resulting main tree exactly matches the
  validated iteration tree. Local main now tracks the same remote head; the
  iteration branch is retained. No dataset or ZIP payload is in the commit scope.
  Remote check runs: `41416507776` (push) and `41416592137` (PR).
- README now describes the implemented fixed 150 m fused-risk objective,
  mandatory population in risk mode and ABIT*/Research/background-0 defaults.
  Standard installation/start commands omit the optional Windows wheel, with a
  separate Windows ABIT* path and explicit macOS A*/Dijkstra instructions.
  A macOS OMPL build or successful macOS route run has not been verified.
- Documented independent 30 s graph-preparation, selected search-budget and
  300 s request / 310 s browser limits. This publication retains the 30 s cap;
  it does not itself resolve the professor's expanded-graph timeout.
- Source snapshots and `data.zip` remain outside publication. README preserves
  the separately supplied dataset link workflow (Option A) and reacquisition
  alternative (Option B). Historical October 27 checks are labelled separately
  from the new release checks in the Iteration 015 outcome.

### Longer hospital-to-laboratory ABIT* risk demo (2026-11-01)

- User rejected the straight-looking short-site demo, requested more computation
  before recording, and explicitly selected a longer experiment using hospitals
  or laboratories with ABIT*. Current accepted direction is **MHH hospital →
  MVZ Labor Limbach Lehrte**, saved IDs `mhh` / `limbach-lehrte`. No endpoint
  overrides. Catalogue-point straight-line distance is about 13,013.6 m.
- Recomputed in the actual application: ABIT*, `objective=risk`, **60 s actual
  search budget** (existing supported maximum), Research mode, 100 m AGL,
  30 m/s, 2026-10-07 departure, unchanged fixed 150 m fusion weights.
  Successful genuine route: **18 nodes**, **15,022.068553 m**, fused F
  **12,833.419178**, J **13,052.284115**, population term **996.295052**.
  Total request 114.864 s. Independent full-path/component checks and complete
  automatic flight-interval assessment passed, with documented Research assumptions.
  Estimated cruise arrival 10:08:20.735619 Europe/Berlin.
- Straight-route audit: old raw geometry really had only two endpoints; display
  did not drop intermediate vertices. ABIT* found that initial feasible solution
  before sampling and did not improve it within the old finite budget. A separate
  60 s short-pair diagnostic found eight nodes / J 4388.590186; another stochastic
  60 s UI short-pair run stayed straight. Do not claim that a risk objective must
  always bend or that a successful finite run proves global optimality.
- Re-recorded real browser inputs and OSM/GHSL/DIPUL inspections for the new case.
  The full route is clearly non-straight; final scene includes a genuine enlarged
  section. Two native dropdown popup shots use actual browser screenshots because
  Chromium screencast omits those surfaces. Final video: exactly 120 s, 1920×1080,
  H.264/25 fps, no subtitles/audio, no planning/waiting footage or fabricated route.
- Updated slide 7 video/notes and slide 8 to the **new demo's results**, replacing
  the obsolete short-pair algorithm table. German narration and Q&A are consistent
  with the new route and 60 s search. Deck remains nine slides. Slides 1–6 and 9
  render pixel-identically to the previous version.
- New final folder: `D:/Aostfalia/outputs/drone_zwischenpraesentation_2026-11-01_risk/final/`.
  Validated files also copied unchanged to prior `2026-11-01_sites`,
  `2026-11-01_video` deliverables and original `2026-10-31` PPTX/script paths.
  Previous PPTX, MP4 and script preserved privately in the new `.build/`.
- Final package/layout/reference-font/native-table checks and Artifact Tool
  re-import pass. Full MP4 decode is 3000 frames / 120 s. Embedded MP4 hash equals
  standalone. Exact final native PowerPoint playback advanced 643 → 2201 ms.
  PPTX SHA256: `4de09a325c6f708fb331d86b7b06f922a4d8cd519aea01735602f258f0b7028c`.
  MP4 SHA256: `91893077d0261d5d6d2a8b9ef77cc8665b95083b646e916ab9dd391245deb929`.
- No application algorithm, budget-limit, weights or source-data edits were
  necessary. Existing Iteration 015 changes preserved. Supersedes the short
  Rheumapraxis→MHH video example in the previous records.

### Demo revised to select two saved experiment sites (2026-11-01)

- User requested a route example chosen from the experimental-site catalogue.
  Recomputed the genuine local Research / ABIT* / fused-risk route with
  `Selection method = sites`, origin `rheuma-podbi` (Rheumapraxis Hannover –
  Podbielskistraße), destination `mhh` (Medizinische Hochschule Hannover).
  No coordinate override. The catalogue points equal the previous explicit
  coordinates; the successful result remains 2394.488085 m and J 4403.732154.
- Re-recorded the two-minute browser demo, including both named endpoint
  dropdowns, parameters, OSM, GHSL, DIPUL, and precomputed result. Chromium's
  screencast omits native select popup surfaces, so the two open menus use
  genuine screenshots from the same browser/controls at 14.2–16 s and
  17.2–19 s. Selecting the already-current options preserved the actual route.
  No subtitles/audio; no calculation/waiting footage or invented map data.
- Updated German narration in slide 7 notes and companion script through
  Artifact Tool. Preserved original slide parts when merging notes; replaced
  native embedded video through PowerPoint. Slides 1–6 and 8–9 render pixel-
  identically to the prior accepted version. Deck remains nine slides.
- New outputs: `D:/Aostfalia/outputs/drone_zwischenpraesentation_2026-11-01_sites/final/`.
  Also copied validated files unchanged to prior 2026-11-01_video delivery
  paths and the originally delivered 2026-10-31 PPTX/script. Previous PPTX
  and MP4 retained in the new private `.build/` directory.
- Full MP4 decode: 3000 frames, exactly 120 s. Final package/layout/font/
  native-table checks and Artifact Tool re-import pass. Embedded video hash
  matches standalone; exact final PPTX playback advanced 637 → 2152 ms.
  PPTX SHA256: `70afa00fe421109ed700dd04874119fa491426cfb078640795be415cd8975c6c`.
  MP4 SHA256: `97fc34e17eea0deac3cf2c217c45e18016e4e730b4093710a87c4b86cafe6018`.
- No application/source-data changes. Existing Iteration 015 edits preserved.
  This supersedes the coordinate-input choice in the previous demo record.

### Two-minute demo embedded in interim presentation (2026-11-01)

- User approved production and embedding. Final clarification: show the preset
  input fields as well as OSM, GHSL, DIPUL and the precomputed route; do not show
  route calculation or waiting. User explicitly declined German subtitles.
- Calculated a real local Research / fused-risk / ABIT* route before recording,
  using the retained 2026-10-07 scenario, 100 m AGL, 30 m/s, 20 s search budget
  and previously verified explicit coordinates. API success: length 2394.488085 m,
  J 4403.732154. No mock data or replacement route geometry was used.
- Recorded the actual browser UI and original object/cell/zone inspection.
  Final MP4 is exactly 120 s, 1920 x 1080, H.264, 25 fps, with no subtitles or
  audio. Only a cursor highlight supplements the interface. The result scene
  collapses raw diagnostics through the existing UI.
- Removed original slides 8 and 9, embedded the video in new slide 7 after
  original slide 6, retained results/next steps, and updated numbering to 9
  slides. German narration remains in the demo slide notes and revised script.
  Native media is embedded, with no external-video link dependency.
- Final outputs: `D:/Aostfalia/outputs/drone_zwischenpraesentation_2026-11-01_video/final/`
  contains the revised PPTX, standalone MP4 and DE/ZH script with retained Q&A.
  Updated the originally delivered PPTX and script in the 2026-10-31 `final/`
  directory to the same accepted version; original backups remain in the new
  task's private `.build/` directory.
- All nine PowerPoint renders inspected. Packaged structure/layout/reference-
  font/native-table checks and Artifact Tool re-import pass. The complete MP4
  decodes without errors, embedded MP4 hash matches the standalone file, and
  playback advances in installed PowerPoint on the exact final PPTX. Final
  PPTX SHA256: `100d0743a8a35da5aac54c244934d0de4cd0b73180c21fa3506422c6609d5288`.
- Application code and original source inputs were not edited; no remote
  publication or flight trial was performed. This supersedes the draft video
  direction below, especially its earlier exclusion of input-field footage.

### Interim-presentation video direction (2026-11-01)

- User proposes removing original slides 8 (validation) and 9 (limits) from
  the main presentation and adding an approximately two-minute video demo.
  No deck edit, recording or video embedding has been performed yet.
- Confirmed video preference: calculate a valid route before recording; show
  the resulting route without input, search or waiting footage. Emphasize
  OSM, GHSL and DIPUL map layers and their object/cell detail inspection.
- Draft script direction: overview, OSM categories/object attributes, GHSL
  relative population classes/cell details, scenario-specific DIPUL zone
  assessment, then route geometry and result values. Keep one precomputed
  mission fixed while changing display layers. The script remains a proposal
  for user review; do not claim a video already exists.

### German interim presentation prepared (2026-10-31)

- User requested a German presentation for their professor and confirmed
  10–12 minutes, approximately 9–10 slides, using the project under `develop`.
- Created 10 editable slides, with German speaker notes, plus a separate
  German script with Chinese preparation hints and seven anticipated questions.
  Final deliverables are under
  `D:/Aostfalia/outputs/drone_zwischenpraesentation_2026-10-31/final/`.
- Content uses the documented 2026-10-27 state. It distinguishes local Iteration
  015 validation from remote delivery, the historical 2026-10-07 scenario from
  current flight availability, the 20 s algorithm-comparison run from the 3 s
  complete-request measurement, and model costs from accident probabilities.
- The PPTX passed packaged structure/layout/font/native-table checks and
  Artifact Tool re-import. Opened the final file in installed PowerPoint and
  inspected all ten exported slide images. No application changes, new source
  acquisition, project test rerun, remote publication or flight trials were
  performed for the presentation. Suggested next steps remain proposals.

### Iteration 015 local fused-risk implementation (2026-10-27)

- User approved implementation after plan review, requiring direct replacement
  of regional risk, fixed weight explanation, background 0 and research default.
  Updated `doc/plan/iteration-015.md`; local branch `iteration/015` starts from
  main `2b3efce`. Application changes remain local; no remote tracking, push,
  PR, CI or merge is claimed.
- Regional risk now uses a shared 150 m model with weights B/LU/H/P/L =
  0.15/0.15/0.15/0.45/0.1. Natural fills unscored landuse cells. Population is
  mandatory for risk; legacy coefficient arguments cannot double-count it.
  The page keeps risk/distance and its layout, defaults to native ABIT*, and
  removes old risk weight controls. Distance population remains optional;
  the original 250 m population display remains independent.
- User subsequently authorized a 300 s total limit. Regional backend requests
  now use 300 s and browser requests 310 s with response grace; ABIT* search
  budgets remain separate. 150 m native aggregation is batched without changing
  the 250 m preparation path. All component costs, F/J and failure clearing are
  shared by API/CLI, graph/native search, automatic arrival and export.
- Full backend regression: 391 passes / one existing skip (179.81 s). The final
  regional deadline adjustment passes 81 targeted tests; metadata correction
  passes 17 fused-risk tests. Browser suite 67 passes; 14 real-backend smoke
  passes; Ruff/format, frontend lint/build and desktop/mobile review pass.
- Real Hannover A*/Dijkstra/ABIT* succeed with independently re-scored components;
  graph J agrees at 4851.026076. Automatic interval/ETA succeeds; unchanged
  conservative catalog endpoints remain invalid. Optimized fresh 3 s ABIT*
  complete requests take 97.979 s and 119.675 s. Final worker peak 1332.03 MiB;
  192 originals still match saved receipts. See rules, reproduction script and
  `doc/iteration/iteration-015/outcome.md` for actual scope and limitations.

### UI follow-up: Feature category only for Hannover OSM (2026-10-27)

- User requested removing Category cost from the Hannover OSM color view while
  keeping everything else unchanged. `fix/osm-feature-category-only` fixes the
  map style to Feature category and removes cost-view controls, state and legend.
  Layer toggles, refresh, original-object details/cost cards, population colors,
  routing objectives and backend APIs remain unchanged.
- Updated affected existing tests and current operation notes. Local frontend
  lint/build and 27 browser tests pass in installed Edge (22.9 s), including OSM
  categories, stale requests, shared selection, DIPUL details and population colors.

### UI follow-up: remove the scenario coverage panel (2026-10-26)

- User requested removing only the Hannover Scenario coverage & diagnostics
  panel, implementing it on `fix/remove-scenario-coverage-panel`, and publishing
  to main after successful checks. Removed that panel's markup; DIPUL, OSM,
  population controls and backend constraint/coverage assessments are unchanged.
- Updated the affected existing browser cases and operation guide. Local lint
  and production build pass; all 17 affected browser tests pass in Edge (14.9 s).
  The first browser attempt could not launch because the default Playwright
  Chromium was absent; rerunning with installed Edge required no application fix.

### Iterations 013 and 014 delivered to main (2026-10-25)

- User explicitly requested publishing the accepted final work to main. Published
  Part 4 head `50083570aee786b69395795aa2dd85a3c1462036`; PR #129 passed Checks
  `40216146234`: Windows 375 passes (158.09 s), Linux 364 passes / 11 skips
  (214.50 s), frontend 68 browser (59.9 s) and 14 smoke (39.7 s), plus lint/build.
  PR #129 merged into iteration/014 at `fb8ee00a2f9490424ee743766825d1ca3566f527`.
  Issue #128 is closed. Local iteration/014 fast-forwarded; merged application
  trees equal the accepted final Part 4 implementation. Feature refs are retained.
- Main previously remained at Iteration 012 (`4ed0023`), so the requested current-version
  publication includes the already completed Iteration 013 ancestor. Verified
  full ancestry and opened PR #130 (`iteration/014` -> `main`) with an independent
  full-integration Checks gate on exact head `fb8ee00`. Checks `40216570440` passed:
  Windows 375 tests (147.76 s), Linux 364 / 11 skips (226.34 s), frontend 68 browser
  (46.6 s) and 14 smoke (26.7 s), plus lint/format/build. PR #130 merged to main at
  `7c79b88ce7374225d87783978a15be910ff6cf28`; GitHub and fetched Git history agree.
  The entire merged tree equals accepted Part 4 `5008357`, with completed
  Iteration 013 and all four Iteration 014 Parts in its ancestry. Local main is
  synchronized. Milestones 12/13 are closed, each with zero open/four closed issues.
  This closeout updates documentation only; application trees remain unchanged.

### Earlier: Iteration 014 Part 4 locally accepted (2026-10-25)

- User requested implementing the final Part 4 after Parts 2-3 delivery. Assigned
  Issue #128 in Milestone 13; local `feature/128-population-acceptance` starts at
  delivered `iteration/014` / `38f1b1d`. Base Checks `40212518930` passed all jobs.
- Reproduced/fixed lost population endpoint diagnostics when automatic arrival
  refreshed hard constraints. Success/export regression now checks both endpoints.
  Added changed-bounds/rule invalidation and two-entry LRU eviction/rebuild checks.
  Added candidate/complete-interval validation timing diagnostics, preserving all
  cost, population reference and hard-constraint semantics. Backend base `663f493`.
- Final image inspection found stale map/inspector text claiming population could
  not affect routing; corrected it to distinguish display from Include population.
  Updated the existing assertion; final frontend lint/build and 68 browser tests
  passed (56.9 s). Backend 374 passed / one existing skip (210.33 s), focused 36
  passed (49.44 s), real-backend smoke 14 passed (45.7 s); Ruff/format/script checks pass.
- Sequential isolated real core campaign `.cache/iteration014-part4-core-v2/`:
  nine successful requests, actual A*/Dijkstra/ABIT* off/on plus A* distance+population;
  A* risk repeats preserve costs/reference. Independent population re-scores,
  final constraints, automatic ETA and endpoint/export diagnostics pass. All 127
  original study/population/OSM/terrain files retain their hashes. Separate real
  saved-address conservative off/on both return invalid_endpoint without accepted
  route/cost/ETA or population preparation (`iteration014-part4-catalog-v1`).
- Population cold 14.557 s; verified warm hits median 4.710 ms. Active A* total
  85.019/69.797 s, with source preparation still dominant. Full worker peak working
  sets 1333.84-1360.77 MiB; single paired runs do not establish a latency/memory guarantee.
- Final `.cache/iteration014-part4-display-v2/`: first view 30.132 s, decoded body
  5,047,456 bytes, ten cached cycles median 233.807 ms, one population request and
  zero solves. Renderer JS heap after GC 30.374 -> 31.881 MiB (+4.96%), stable
  listeners; excludes native/browser/GPU memory and long-run leak claims. Final
  desktop/mobile images inspected; original hashes unchanged, owned services stopped.
- Operating guide, rules/README and `doc/iteration/iteration-014/part4.md` / `outcome.md`
  now record coverage, methods, failures and actual limits. No Part 4 push/PR/remote
  CI/merge is claimed. Issue #128 and Milestone 13 remain open pending publication
  and independent iteration/main delivery gates. Main remains `4ed0023`.

### Iteration 014 Parts 2-3 delivered to iteration/014 (2026-10-25)

- User explicitly requested pushing and merging the accepted work. Part 2 PR #126
  merged at `0a174f84b507884fd5b442b07e5d55d3282b81a4`; exact-head Checks
  `40209689283` and integration Checks `40211386802` passed all three jobs.
  Issue #124 is closed as completed.
- Part 3 published head `faf2f2dc71c78d500494129c521e77d3b5880e41` on the existing
  feature; PR #127 targeted iteration/014. Exact-head Checks `40211460838` passed
  Windows Python, Linux Python and frontend, including test steps. Browser
  installation was slow but completed without a retry or application changes.
  PR #127 merged at `3bcb7130045bec63e86b66f8e0b0c3d274a4b3f6`; Issue #125 is closed.
- Local iteration/014 fast-forwarded to the verified Part 3 merge. Exact merged
  tree equals the checked Part 3 head; backend/frontend trees equal the accepted
  local Part 3 implementation `7684638`. This closeout changes documentation only.
  Feature refs are retained. Main remains `4ed0023`; Milestone 13 remains open
  for Part 4 broader integrated/resource acceptance. No main delivery is claimed.
- See `doc/iteration/iteration-014/part3.md` for validation and delivery evidence,
  and `doc/experiments/iteration-014/README.md` for the operation/verification guide.

### Earlier: Part 2 delivered; Part 3 publication authorized (2026-10-25)

- User explicitly requested pushing and merging the prepared work. After verifying
  exact head and green Checks run `40209689283`, PR #126 merged into iteration/014
  at `0a174f84b507884fd5b442b07e5d55d3282b81a4`. Issue #124 is closed as completed.
- Part 3 incorporated the verified integration merge with no file changes.
  Backend/frontend Git trees still match accepted Part 3 `7684638`. Publish its
  existing feature, require final-head remote CI, then merge into iteration/014.
  Main and Part 4 remain outside this delivery. Feature refs are retained.

### Earlier: Part 2 published; Part 3 locally accepted (2026-10-25)

- User requested checking/pushing Part 2 and completing Part 3. Published Part 2
  `8dac2a6d608e04935c6d4750f60d507013e38e0c` on its existing feature and opened
  PR #126 to iteration/014. Exact-head Checks run `40209689283` passed Windows
  Python, Linux Python and frontend, including test steps. Pre-push Ruff/format
  and 22 population routing tests (35.16 s) passed. PR #126 / Issue #124 remain
  open; no Part 2 merge or deletion is claimed. Main remains `4ed0023`;
  iteration/014 remains `d3b0154`, the verified Part 1 merge.
- Part 3: Issue #125 / `feature/125-population-routing-ui`, stacked locally on
  the published Part 2 head. Default-off Include population beside the regional
  objective, conditional weight, inactive/zero/invalid input handling, stale solve
  cancellation, separate result costs/effective weights and displayed-result export
  are implemented. Map visibility and weighting remain independent. Rules and
  operation guide updated. No backend/source-data changes in Part 3.
- Final frontend 68 browser passes (48.5 s), including eight new population cases;
  real-backend smoke 14 passes (37.4 s); TypeScript/Vite build, ESLint and script
  syntax/diff checks pass. Installed Chrome was used locally. Real Hannover UI
  risk+population and distance+population both succeed, matching displayed/exported
  costs, source identity and automatic ETA. Exactly two solves, zero population
  display requests, no source hash changes or browser errors. Desktop/mobile
  images inspected; owned verification services stopped. See Part 3 outcome and
  `.cache/iteration014-part3-real-v1/`.
- Part 3 remains local only: no push/PR/remote CI/merge is claimed. Part 4 broader
  integrated/resource acceptance remains planned. See `doc/iteration/iteration-014/part3.md`
  and `doc/experiments/iteration-014/README.md` before continuing.

### Earlier: Part 1 delivered; Part 2 implemented locally (2026-10-25)

- User requested pushing Part 1 before completing Part 2. Published accepted
  `e7459c6` on `origin/feature/122-population-surface`; PR #123 targets iteration/014.
  Exact-head Checks run `40189193801` passed Linux Python, Windows Python and
  frontend including test steps. The user subsequently explicitly approved
  merging into iteration/014, superseding the earlier automatic approval block.
  PR #123 merged at `d3b01542252b7fdf66d2cabc722e0a66e20c3de5`;
  Issue #122 was explicitly closed as completed. Milestone 13 remains open.
- Local iteration/014 tracks the verified remote merge. Part 2 incorporated that
  merge locally with identical backend/frontend Git trees and no file changes.
  Main remains `4ed0023`. The user explicitly approved branch cleanup after the
  earlier automatic deletion block. The merged Part 1 feature was deleted
  remotely with an exact-head lease and locally; fetch/prune, local ref checks
  and ls-remote verified cleanup. Part 2's local feature remains intact.
- Part 2 is Issue #124 / `feature/124-population-routing`, stacked locally on
  the published Part 1 head. Shared indexed population evaluator/combined model,
  regional API/CLI controls, all three planners/connectors/final validation,
  provenance/exports, deadline-aware source preparation and automatic interval
  handling are implemented. Part 3 routing UI remains deferred. Rules updated.
- Final backend 372 passes / one existing skip (133.09 s); focused 58 passes
  (63.29 s); 14 smoke passes (35.8 s); lint/build/format pass. Real Hannover
  baseline/risk+population/distance+population all succeed, original hashes
  unchanged and independent P differs by under 0.000001 score-metres. See
  `doc/iteration/iteration-014/part2.md` and `.cache/iteration014-part2-real-v1/`.
  No Part 2 remote publication/CI/merge is claimed.

### Iteration 014 publication and Part 2 authorized (2026-10-25)

- User explicitly requested publishing accepted Part 1 to the existing origin
  `Hunter3304/uas-mission-planner`, then implementing Part 2. Local GitHub
  credentials are available outside the restricted sandbox; the earlier local
  tracking limitation is resolved. Created verified Milestone 13, remote
  `iteration/014` at `d0782d3`, and assigned Part 1 Issue #122.
- Rename the local feature to `feature/122-population-surface` for publication.
  Preserve accepted Part 1 application behavior and run final-head remote CI
  before any iteration integration. Part 2 gets a separate issue/feature.

### Iteration 014 Part 1 local acceptance (2026-10-25)

- User authorized Part 1 and colored population grids, then explicitly replaced
  the old Hannover green native-count display with five green-to-red risk classes
  and gray NoData. Plan: `doc/plan/iteration-014.md`; implemented rules:
  `doc/rules/population-costs.md`; acceptance: `doc/iteration/iteration-014/part1.md`.
- Fixed 250 m study lattice, area-weighted native GHSL counts, complete-support
  density, full-study maximum and deterministic classes 0-4. New source-verified,
  cached/bounded `/study/population-costs` inspection API and shared-map inspector.
  Original native APIs/small-area behavior remain. Routing integration is Part 2;
  routing checkbox/weight is Part 3. No population objective is active yet.
- Local backend 350 passes / one existing skip; final focused 12 passes; final
  browser 60 passes; real-stack smoke 14 passes; lint/build/format/diff checks pass.
  Real Hannover: 6,759 supported cells; class counts 5322/1051/295/68/23; first
  visible load 28.673 s; one population request for ten visibility cycles; zero
  route requests; original source hashes unchanged. Actual desktop/mobile images
  in `.cache/iteration014-real/` were inspected. Independent count conservation
  differs by approximately 0.000011 people. See Part 1 outcome for measurement scope.
- Local `iteration/014` and `feature/iteration014-population-surface` derive from
  `d0782d3`. GitHub connector lacks milestone creation; local credential fallback
  was unavailable. No remote milestone/issue/PR/push/CI/merge is claimed. Record
  actual remote tracking and complete normal publication gates before publication.
  Iteration 013/main state below is unchanged. Original data and user services
  were preserved; isolated owned verification services were stopped.

### Iteration 013 Part 4 verified delivery (2026-10-23)

- User's explicit publication approval superseded the earlier automatic block.
  PR #121 merged into iteration/013 at
  `81ec0287e65b4a7b87b1c0d0dd04c38cefefc68a`. Checks run `39947203136`
  completed successfully on final head `500d49634f9945f0a2eb043d20661a4f6f017cb9`:
  Windows 339 passes (81.61 s); Linux 329 passes / 10 skips (109.86 s);
  frontend lint/build, 55 browser (52.5 s) and 14 smoke (44.3 s) passes.
- Local iteration/013 fast-forwarded to the merge. Feature ancestry and identical
  backend/frontend Git trees versus the accepted final head were verified.
  All 21 real-acceptance application hashes match after checkout-only line-ending
  restoration. No logical application changes were introduced by integration.
- Issue #120 explicitly closed as completed. The merged feature was deleted
  remotely with an exact expected-head lease and locally; fetch/prune, branch -a
  and ls-remote confirm cleanup. Historical iterations and feature #75 remain.
- All four Parts are delivered to iteration/013. Main remains `4ed0023` and
  Milestone 12 remains open for the separate complete-iteration/main CI gate.
  This session publishes Part 4 and records its verified iteration delivery;
  no complete-iteration/main merge is claimed.

### Iteration 013 Part 4 publication authorized (2026-10-23)

- The user explicitly approved pushing the prepared Part 4 to
  `Hunter3304/uas-mission-planner`, in response to the destination-specific
  request to publish, pass CI and merge into iteration/013. This supersedes the
  publication block recorded below. Continue the existing feature; application
  code and accepted evidence remain unchanged. Require final-head CI before
  merging, then close Issue #120 and verify local/remote feature cleanup.

### Iteration 013 Part 4 implementation (2026-10-22)

- Local implementation commit: `1c1ecaa` on
  `feature/120-automatic-flight-interval`. Publication was attempted only after
  local regression and integrated acceptance passed. Automatic approval review
  rejected the push to `Hunter3304/uas-mission-planner`: it requires explicit
  user authorization for publishing the complete feature to that destination.
  Do not bypass this rejection. No Part 4 push/PR/remote CI/merge has occurred.
  Obtain destination-specific publication authorization, then continue the
  existing feature delivery and independent iteration/main gates below.
- User requested Part 4. Verified open Milestone 12 / assigned Issue #120 precede
  `feature/120-automatic-flight-interval`, created from iteration/013 at `289c60c`.
  Parts 1-3 remain delivered; no main merge has occurred in this Part yet.
- Added explicit `duration_mode: automatic`; historical explicit intervals remain
  the default core/API/CLI contract. Automatic requests omit scenario.mission_end.
  Seed uses EPSG:25832 distance between actual endpoints / validated cruise speed;
  a verified catalog is checked after request-local source preparation.
- Prepare sources once per automatic request. On candidate duration extension,
  only expand mission_end, refresh temporal decisions/coverage/provenance and
  check the complete candidate. Replan only on conflict. At most three candidate
  passes share the requested search budget and a cooperative 110 s overall
  deadline below the unchanged 120 s browser timeout. No accepted route/ETA on
  timeout/nonconvergence/failed validation. All source geometry/index/risk inputs
  and non-time scenario controls remain fixed within the request.
- UTC elapsed arithmetic then declared-zone formatting handles fractional
  seconds, midnight and DST. Timestamps round upward to microseconds. Actual
  zero-length cruise is instantaneous; endpoint assessment conservatively spans
  one microsecond, explicitly recorded rather than inventing flight time.
- Regional UI now has Departure time only. It verifies returned L/v, arrival,
  containing assessment interval and mission metadata before displaying success.
  Preview is marked provisional with its inspection interval. Successful routing
  promotes enabled layers to the returned assessed interval; stale previews/ETAs
  disappear on edits. In-flight layer preparation is awaited before routing;
  starting a solve suppresses queued preview loads, avoiding overlapping jobs.
  Evidence editor defaults explicitly name preview/completed scope and retain
  independently editable evidence validity. Export uses the displayed result.
- Final local regression: 338 backend passes / one existing Windows skip (99.57 s),
  including 22 new temporal/API/budget cases; 55 browser checks (36.7 s), including
  nine new arrival/UTC/export/stale-result cases; 14 real-stack smoke (33.4 s).
  Ruff/format, ESLint/build and experiment syntax pass. A*/Dijkstra/native ABIT*
  remain compatible; finite-budget native timeout is a valid unsuccessful result.
- Integrated Hannover campaign `.cache/iteration013-part4-real-v1/` passes:
  all 21 application hashes match, originals are unchanged and owned services
  stopped. Desktop/mobile screenshots were inspected. Ten selection cycles have
  zero map shift; ten initial and ten final visibility cycles add no loads.
  Preview 74.268 s; conservative invalid_endpoint 40.246 s with no ETA; automatic
  research success 50.185 s; independent explicit baseline 50.595 s with identical
  geometry/cost/source signature; final assessed layers 74.498 s. Actual route
  3715.5915279316932 m / 30 m/s = 123.85305093105644 s, arriving
  2026-10-07T10:02:03.853051+02:00; full expanded interval passes revalidation.
  Export, final layer scope and edit invalidation pass; two scenario loads, one
  GHSL load and no browser errors. Feature PR/CI/integration/Issue closure/verified cleanup are pending;
  full iteration/main integration needs its independent CI gate.

### Iteration 013 Part 3 verified delivery (2026-10-22)

- PR #119 merged Part 3 into `iteration/013` at
  `db0d40bacf4548cf45d2ef265680f1051a826f48`. Checks run `39818431931` explicitly
  completed Linux Python, Windows Python and frontend successfully on reviewed
  head `c9c372e3102e9c5ea5378d1d8a1d797559dba79b`. Windows: 317 passes;
  Linux: 308 passes / 9 skips; frontend: lint/build, 46 browser and 14 smoke passes.
  This supersedes pending delivery notes below.
- Local integration fast-forwarded to the merge; feature ancestry and identical
  backend/frontend trees versus accepted `c9c372e` were verified. Current byte
  hashes match all eleven measured application files after restoring checkout-only
  LF endings, with no logical source diff. Final real evidence
  `.cache/iteration013-part3-final-v3/` passes: readable source cards, matched rules,
  aggregate/diagnostic inspection, ten selection cycles, zero layout shift, one
  scenario load (85.778 s), one cached GHSL request, zero routes/browser errors,
  desktop/mobile, unchanged original hashes and owned services stopped.
- Issue #118 explicitly closed as completed. Merged feature deleted remotely
  with an expected-head lease and locally. Fetch/prune, branch -a and ls-remote
  verify cleanup. Milestone 12 and iteration/013 remain for Part 4; main is still
  `4ed0023`. Preserve historical iterations and original feature #75.
- README/plan/outcome and operation guide record actual delivery. This follow-up
  changes delivery records only. No backend/scoring/source/profile/planner changes;
  Part 4 departure/arrival and full iteration/main integration remain deferred.

### Iteration 013 Part 3 implementation (2026-10-22)

- User requested Part 3. Verified open Milestone 12 and assigned Issue #118
  precede `feature/118-readable-regional-details`, created from `iteration/013`
  at `516ffcb`. Parts 1-2 remain delivered; Part 4/main integration are deferred.
- Added common source cards, nested readable attribute lists and closed advanced
  raw JSON disclosures. OSM names/types, memberships, available original height/
  address tags and independent labelled costs show first; matched rules and
  provenance expand separately. Missing fields/default costs and historical
  obstruction flags are explicit; no levels-to-height or permission inference.
- DIPUL/derived cards separate decision/reason, policy uncertainty, clearance and
  assessed time/height scope from supplied source limits/validity/legal references.
  Missing original zone fields remain unavailable; no raw DIPUL source fetch was
  added. GHSL shows rounded estimates/native resolution/epoch/cell identity and
  query coverage, with zero, small positive values and NoData distinguished.
- OSM choices now read Feature category / Category cost, with contextual help
  for precedence, independent ordinal 0-4 scores, gray default/unscored outlines,
  aggregate-only overview, local refresh and extent-only Fit study. Actual GHSL
  renderer uses pale green zero / gray NoData; corrected help matches these
  existing shared colors rather than the old inaccurate white/pink wording.
- Local acceptance: 46 browser tests (35.5 s), 14 real-stack smoke (36.1 s),
  ESLint/build, experiment syntax/Ruff/format and diff checks pass. Nine new
  source-detail cases cover units, nested/long/untrusted values, missing fields,
  zero/NoData/small positives, independent defaults, policy scope and help.
  Real-data source-hashed acceptance passes under
  `.cache/iteration013-part3-final-v3/`: current implementation hashes match,
  original OSM/study hashes are unchanged and owned services stopped. Ten
  selection cycles retain one outline/summary and zero layout shift; actual
  readable cards/matched rules, desktop/mobile and closed JSON pass. One scenario
  load (85.778 s), one cached GHSL load, zero routes/browser errors. Screenshots
  were visually checked, including complete popup bounds/visible inspector top.
  The first campaign passed functional checks (86.680 s scenario load), but image
  review found a clipped edge summary and long-inspector heading. Final layout
  reserves more popup/viewport space and adds explicit real-layout assertions.
  v2 passes these layout assertions; v3 records the final added validated original
  OSM identity link for derived building findings, also covered by browser tests.
- No backend/planner/source data changes. Feature publication, final-head CI,
  iteration merge, explicit Issue closure and verified feature cleanup remain
  pending. Preserve private profiles, originals, user services and historical refs.

### Iteration 013 Part 2 verified delivery (2026-10-22)

- PR #117 merged Part 2 into `iteration/013` at
  `370f1d72be3ec86818faa49bf023d2e5f8edcae7`. Final Checks run `39813456762`
  explicitly completed Linux Python, Windows Python and frontend successfully on
  reviewed head `64129d60e4d4f59fcc0fdb17084f9208f9890139`. Windows: 317 Python
  passes; Linux: 308 passes / 9 skips; frontend: 37 browser and 14 smoke passes,
  with lint/build. Earlier CI-pending notes below are historical and superseded.
- Local integration fast-forwarded to the merge. Feature ancestry and identical
  backend/frontend application trees versus accepted `739fe03` were verified.
  Original byte hashes match final real acceptance after restoring only Windows
  checkout's LF/CRLF changes in two new files; no logical application diff.
- Issue #116 explicitly closed as completed. Merged feature deleted remotely
  with an expected-head lease and locally; fetch/prune, branch -a and ls-remote
  verify cleanup. Keep Milestone 12 / iteration/013 for Parts 3-4. Main remains
  `4ed0023`; historical iterations and existing feature #75 are preserved.
- Final evidence `.cache/iteration013-part2-final-v2/` passes with ten selection
  cycles, zero map displacement, real OSM/DIPUL/GHSL and nondrawable diagnostics,
  desktop/mobile screenshots, one scenario load (85.289 s), cached GHSL reuse,
  zero routes/browser errors, unchanged original hashes and owned services stopped.
  This follow-up records delivery only; Parts 3-4 and main integration are deferred.

### Iteration 013 Part 2 implementation (2026-10-22)

- User requested Part 2. Verified open Milestone 12 and assigned Issue #116
  precede `feature/116-regional-selection-inspector`, created from `iteration/013`
  at `515ccda`. Main/Parts 3-4 remain deferred; Part 1 delivery is unchanged.
- Implemented shared OSM/DIPUL/GHSL/scenario selection, noninteractive actual
  black/white geometry outlines, one portal inspector in the existing left
  sidebar, small map summaries with focus action and a single mobile detail sheet.
  OSM original details moved out of the above-map controls. Group/popup closure
  retains selection; hidden layers, dataset refresh, identity/collection changes
  and overview replacement clear it. Late responses are aborted/identity-checked.
- Local regression: 37 browser tests and 14 real-stack smoke checks pass;
  lint/build/Ruff/syntax checks pass. No backend/planner/source changes. Nine new
  cases cover layout, focus, hit testing, cross-source/mobile selection, diagnostics,
  stale responses/identities, dataset refresh, pan/overview, lines and polygon holes.
- Exploratory real run `.cache/iteration013-part2-real-v1/` passed ten cycles,
  zero layout shift, one cached GHSL/scenario load, zero route calls, no browser
  errors and unchanged original hashes, with owned services stopped. First final
  attempt `.cache/iteration013-part2-final/` hit the existing bounded-query
  fallback; its driver waited for detail rather than zooming further and failed.
  It is not accepted evidence; services stopped. The driver now permits up to two
  further zooms, preserving query budgets. Final acceptance
  `.cache/iteration013-part2-final-v2/` passes with current implementation hashes:
  ten selection cycles, diagnostic relation/49267, zero map displacement, one
  scenario load (85.289 s), one cached GHSL load, zero routes/browser errors and
  unchanged original hashes. No further zoom was needed in this run. Desktop and
  mobile expanded/collapsed screenshots were visually checked; owned services
  stopped. Final browser regression is 37 passes in 29.4 s; smoke 14 in 35.8 s.
- Implementation/local acceptance are committed at `739fe03` and published on
  the feature branch. [PR #117](https://github.com/Hunter3304/uas-mission-planner/pull/117)
  targets `iteration/013`. Verify completed/successful Linux Python, Windows Python
  and frontend checks on the final reviewed head before merging. Then explicitly
  close Issue #116 and verify merged-feature cleanup locally/remotely. These gates
  are pending; no main merge is included. See Part 2 outcome and operation guide.
  Original data/private profiles and user-owned services are preserved.
- Initial PR CI exposed a timing-dependent test: a negative Loading assertion
  could pass before the replacement collection was rendered. The test now waits
  for the exact one-object result, reopens its remounted list and establishes the
  selected outline before testing click-through. Ten repetitions pass (16.3 s),
  as does ESLint. Application files and final
  real acceptance hashes are unchanged. Verify all jobs on the amended head.

### Iteration 013 Part 1 verified feature delivery (2026-10-22)

- PR #115 merged Part 1 into `iteration/013` at
  `3fcafdbea1448be0a2da7082855989e4e7a4cc4c`, after Checks run `39801851963`
  explicitly completed Linux Python, Windows Python and frontend successfully on
  reviewed head `bb0f8698a333081bb287e3860af76ad741995e7e`. Issue #114 was
  explicitly closed as completed. Earlier publication/CI-pending notes below are
  historical and superseded by this verified delivery.
- Local integration fast-forwarded to the merge; feature ancestry and identical
  backend/frontend trees versus measured `c5e8806` were checked. The merged feature
  was deleted remotely with an expected-head lease and locally; fetch/prune,
  branch -a and ls-remote verify cleanup. Main remains `4ed0023`; pre-existing
  feature #75 and all historical iteration branches are retained.
- README, plan and Part 1 outcome now record actual delivery. Keep Milestone 12
  and `iteration/013` for Parts 2-4; no main integration is included. Local source
  snapshots, private profiles, owned-service cleanup and final real evidence
  `.cache/iteration013-part1-final/` remain intact. This documentation follow-up
  changes no application code or measured behavior.

### Iteration 013 Part 1 publication and feature merge authorized (2026-10-22)

- The user explicitly approved pushing `iteration/013` and
  `feature/114-hannover-map-controls` to
  `https://github.com/Hunter3304/uas-mission-planner`, creating the feature PR and
  merging into `iteration/013` after successful CI. This supersedes the earlier
  automatic publication rejection below. Main integration remains deferred.
- Publish the reviewed Part 1 result plus this authorization record, verify the
  final head's Linux Python, Windows Python and frontend checks, then merge, close
  Issue #114 explicitly if needed and perform verified merged-feature cleanup.
  Retain Milestone 12, `iteration/013`, main and historical branches. All local
  acceptance remains valid: backend/frontend code is identical to `c5e8806`.

### Iteration 013 Part 1 local completion and publication gate (2026-10-22)

- Implementation and all local acceptance are committed at `c5e8806` on
  `feature/114-hannover-map-controls`. Final evidence is
  `.cache/iteration013-part1-final/`; current implementation byte hashes match
  the campaign, original OSM/study hashes are unchanged and owned services stopped.
- Automatic approval review rejected `git push --set-upstream origin iteration/013
  feature/114-hannover-map-controls` before execution. Stated reason: the user
  authorized local implementation, but did not explicitly authorize publishing
  committed code/documentation to the public repository
  `https://github.com/Hunter3304/uas-mission-planner`. The push was not executed
  or retried, and no alternate publication mechanism was used.
- No Part 1 PR, remote feature CI, merge or branch cleanup has occurred. Keep
  assigned Issue #114 open in verified Milestone 12 and retain both local branches.
  Main remains `4ed0023`. Ask for explicit authorization to push these reviewed
  branches, create the feature PR and merge into `iteration/013` after all required
  checks pass. This is a publication gate, not unfinished local implementation.
- This follow-up records delivery status only; application code and acceptance
  remain unchanged. Parts 2-4 and full iteration/main integration are deferred.

### Iteration 013 Part 1 implementation and acceptance (2026-10-22)

- User approved the full plan and requested Part 1 only. Verified Milestone 12 /
  assigned Issue #114 precede `feature/114-hannover-map-controls`, created from
  `iteration/013` at main `4ed0023`. Parts 2-4 and main integration remain deferred.
- Implemented one collapsible source-grouped control area, removal of the raw
  DIPUL display/fetch path and old load/coordinate-checkbox controls, dedicated
  eight-site/exact-coordinate section with study bounds, active endpoint markers/
  focus/export, and compact OSM source-count disclosure with one fit action.
- Successful shared scenario responses (hidden/empty collections included) and
  GHSL cells survive visibility/fold changes. Only actual scenario changes reload;
  serial browser preparation/debounce/identity checks prevent stale presentation.
  Backend semaphore limits real constraint preparation to one job per app process,
  including after browser disconnects; contextual retry handles occupied slots.
- Final regression: backend 316 passes / one existing Windows permission skip,
  100.03 s; 28 mocked browser tests, 19.9 s; 14 real-stack smoke passes, 34.4 s;
  ESLint/build and Ruff pass. New concurrency tests verify slot release/cleanup.
- Real functional campaign `.cache/iteration013-part1-real-v2/` passes: 10 cycles,
  zero additional requests, GHSL cache reuse, separate 162,011 building findings /
  324 DIPUL findings, exact-coordinate 3,715.6 m research route/export and mobile.
  Original OSM/study hashes unchanged; owned services stopped. Final source-hashed
  acceptance `.cache/iteration013-part1-final/` also passes, with matching current
  application hashes, visually inspected desktop/mobile, 79.940 s initial load /
  50.982 s route and zero toggle requests. Each existing full scenario response is
  ~85.75 MB; no preparation/payload/memory redesign is claimed. v1's DevTools-body retention failure
  is diagnostic only. See `doc/iteration/iteration-013/part1.md` and operation guide.
- Cache lifetime is the current page/dataset session. Use sidebar Refresh after
  replacing sources. Initial scenario preparation (~88 s in v2), large existing
  building collections and route preparation remain explicit costs. Start/end
  inputs remain until Part 4; details/selection behavior remains until Parts 2-3.
- Implementation/local acceptance are complete; feature publication/CI/merge
  remain pending. Preserve original sources, private profiles, user-owned services,
  historical branches and the iteration milestone. Earlier planning-only notes
  below describe the prior session and are superseded by this authorized work.

### Iteration 013 UI and estimated-arrival plan (2026-10-22)

- User requested requirements clarification and a plan, based on three UI
  screenshots: one source-grouped layer area, removal of legacy uniform-color
  OSM display, black selected outlines, left-side readable details, color-mode
  explanations and departure-only input with estimated arrival.
- User explicitly confirmed Hannover first (preserve other pages), one shared
  left inspector for OSM/DIPUL/GHSL plus short map summaries, and constant-speed
  cruise-only estimates from actual route length. No takeoff/landing allowance.
- Follow-up requirements are included in Part 1: a dedicated endpoint row with
  one Selection method dropdown, defaulting to the eight saved sites; exact
  coordinate mode alone reveals four coordinate inputs and current study bounds.
  Remove the old `Use explicitly selected launch/landing coordinates` checkbox.
  Keep endpoints separate from other parameters, and use active-mode coordinates
  consistently for markers/focus, planning, ETA invalidation and exports.
- User also requested removing the Original DIPUL purple raw-zone switch and
  its separate overlay from the Hannover UI. Part 1 now retains assessed decision
  layers only, with original attributes available for provenance/details. Remove
  overlay-only fetching; preserve original data, planner use and other pages/APIs.
- User clarified that scenario overlays (for example orange exclusions) should
  load immediately on enabling and refresh automatically on relevant input changes.
  Remove `Load scenario layers`, not `Plan regional route`. Part 1 includes
  dependency-aware shared loading, pending/error states, debounce, bounded stale
  work and late-response rejection; Part 4 automatically promotes preview layers
  to the successful route's assessed interval. Layer toggles never trigger routing.
- Further clarified: after the first successful layer load, cache all returned
  collections (including hidden and valid empty ones). For unchanged scenario/
  source identity, later checks/unchecks only show/hide, with no network request,
  source verification or preparation. Hiding all layers or collapsing groups must
  retain the current-scenario cache. Relevant input/source changes invalidate it;
  Part 1 acceptance now checks repeated toggles and shared-response cache reuse.
- Local draft: `doc/plan/iteration-013.md`, in four Parts with acceptance criteria.
  Source grouping must separate mixed OSM building/DIPUL/coverage derivatives.
  The current Category-mode brown building color is not the obsolete uniform-color
  renderer requested for removal. The inspected regional controls already use the
  bounded display path; do not restore full-region OSM queries.
- Automatic arrival needs backend interval reassessment and consistent profile,
  restriction, preview and export semantics; simply hiding `mission_end` is not
  sufficient. The draft proposes bounded expanding-interval passes and retains
  explicit historical interval requests. Actual timing/budget feasibility remains
  an implementation gate, not an accepted performance claim.
- Planning only: no application changes, tests, services, data, remote tracking,
  branches, commits, push or merge. Baseline main is `4ed0023`; Iteration 012
  verified delivery below remains current application behavior.

### Iteration 012 verified main delivery (2026-10-22)

- Main PR #112 merged the complete four-part iteration at
  `b1fe9ca68fc9027659c03b679b32b6e38ac64c4f`, after independent Checks run
  `39767504376` explicitly completed Linux Python, Windows Python and frontend
  successfully on reviewed iteration head `89e90ac7a083d2ba85d345d0203c56df5ca8c72f`.
  This supersedes all Part 4/main-integration-pending notes below.
- Local main synchronized to the verified merge; iteration-head ancestry and
  identical backend/frontend trees versus measured feature `af80714` were checked.
  Historical `iteration/012` is retained and fast-forwarded for this documentation
  closeout, matching the existing delivery-record convention. No application code,
  dependency, source data, private profile or user service changed after acceptance.
- Feature PR #111 and its verified cleanup/closed Issue #110 remain recorded below.
  Main now includes all four Parts: bounded local display access, shared category/
  cost styles and original details, regional UI, and measured real-data acceptance.
  Cold initial fit/first detail (~11 s), repeated route preparation (~52 s total),
  startup/planner and full Braunschweig analysis memory remain explicit limits.
- README, plan and outcome now record actual main delivery. Detailed source/cache/
  browser/process evidence remains local under `.cache/iteration012-part4-final/`.
  Isolated services are stopped; original sources, user services and all historical
  iteration branches are preserved. This follow-up contains delivery records only.

### Iteration 012 Part 4 verified feature delivery (2026-10-22)

- PR #111 merged Part 4 into `iteration/012` at `db7427f`, after Checks run
  `39766913176` explicitly completed Linux Python, Windows Python and frontend
  successfully on reviewed head `af80714143c482267f80cab2df481e0f1a4948a3`.
  Issue #110 is explicitly closed as completed. This supersedes Part 4 remote
  publication/feature-CI-pending notes below.
- Local iteration fast-forwarded to the verified merge. Feature ancestry was
  confirmed before expected-head remote deletion and local feature deletion;
  fetch/prune, branch -a and ls-remote verify cleanup. Historical iteration
  branches, Milestone 11, main and pre-existing feature #75 are preserved.
- All four Parts have passed local real-data/functional acceptance and their
  feature CI. Main integration still requires its independent PR/checks. This
  delivery record is prepared on the existing iteration before that final gate.
  No application code has changed since the measured/reviewed feature head.
  Outcome and reproducible operation notes retain cold startup, route source
  preparation and full Braunschweig memory limits. User services/data intact.

### Iteration 012 Part 4 implementation and acceptance (2026-10-22)

- User requested project review and Part 4 completion if sound. Assigned Issue
  #110 in verified Milestone 11 precedes `feature/110-osm-real-acceptance` from
  `iteration/012` at `aba6a4e`. Preserve Parts 1-3 and main `a034bc0` until the
  independent integration gate. Earlier Part-4-unstarted notes below are history.
- Review found an initial-label bottleneck: `/study` fully inspected all regional
  payloads just to return locations. The map now uses bounded
  `/study?catalog_only=true`, explicitly `verified: false` / catalog metadata
  scope. Full/default study inspection, planner/source-layer checks and all OSM
  classification/source semantics remain unchanged. New backend regression and
  frontend request assertions verify that separation.
- Final local backend 314 passes / one existing Windows permission skip,
  104.40 s; Ruff, frontend lint/build, all 22 browser checks, five focused OSM
  checks after their new assertion, and all 14 real-stack smoke checks pass.
  Native OMPL and TestClient require host execution because the Windows sandbox
  terminates native handles / blocks its local socket loop; these gates passed
  outside that sandbox, using only isolated test services and new local outputs.
- Fresh independent real evidence `.cache/iteration012-part4-independent-real/`:
  20 spatial windows, 80 cost responses (ASGI p95 0.07049 s), 221 original details,
  all 23 diagnostic originals agree; source unchanged. Final production/TCP/
  browser/resource/route campaign passes under `.cache/iteration012-part4-final/`:
  fresh preparation 73.267 s; warm TCP p95 0.1651 s; 20-view browser p95 0.9803 s;
  50 bounded cycles with +3.02% retained heap and stable layers/listeners. Initial
  fit 10.96 s / first-view max 11.08 s remain explicit cold limits. Route off/on
  medians 51.9728/51.8365 s (-0.2623% overhead), identical geometry/cost/diagnostics
  and displayed exports, zero route-caused OSM requests; conservative endpoint
  rejection preserved. Real Braunschweig/mobile/external inspection pass with
  no page errors/overflow. Source byte hashes unchanged; test services stopped.
  Diagnostic v1/v2/v3 runs are superseded and not complete acceptance passes.
- New reproducible harness/operating notes are under
  `doc/experiments/iteration-012/`; outcome is
  `doc/iteration/iteration-012/outcome.md`. Detailed evidence/cache/screenshots
  stay local. Remote Part 4 CI/publication/integration have not run at this record.
  Original sources, private profiles and user-owned services remain intact.

### Iteration 012 Part 3 verified feature delivery (2026-10-21)

- PR #109 merged Part 3 into `iteration/012` at `cf23506`, after Checks run
  `39670301509` explicitly passed Linux Python, Windows Python and frontend on
  reviewed head `d33763a`. Issue #108 was explicitly closed as completed.
- Local `iteration/012` fast-forwarded to the verified merge. Confirmed feature
  ancestry before removing the remote branch with an expected-head lease and
  deleting the local feature. Fetch/prune, branch -a and ls-remote verify cleanup.
  Retain Milestone 11 and `iteration/012` for Part 4. Main remains `a034bc0`.
- README, plan and Part 3 acceptance record actual delivery. Earlier Part 3
  publication/CI/integration-pending notes below are historical and superseded.
  Part 4's browser latency/resource campaign and off/on route comparison remain
  pending, together with full iteration/main integration. Original data, private
  profiles and user-owned services remain intact; isolated test services stopped.

### Iteration 012 Part 3 implementation and local acceptance (2026-10-21)

- User requested Part 3 completion and confirmed continuing that task. Assigned
  Issue #108 in Milestone 11 precedes `feature/108-regional-osm-map`, created from
  `iteration/012` at `d5002c3`. Parts 1-2 delivery remains intact.
- Implemented bounded regional overview/detail loading, four category toggles,
  shared category/cost styles and legends, original-object details/diagnostics,
  debounce/cancellation/generation/source checks and bounded nearby-view reuse.
  Every cache reuse rechecks backend readiness. Partial detail falls back to a
  labelled aggregate grid; no legacy full Hannover request is used.
- Independent OSM/route/reference/external-layer lifecycles preserve map position,
  route results and unchanged OSM selection. Shared Canvas hit testing and a
  noninteractive SVG route preserve source clicks; boundary is noninteractive.
  Fixed street-tile cleanup to retain Leaflet's internal remove listeners.
- Local backend 313 passes / one existing Windows permission skip; Ruff,
  frontend lint/build, 22 browser tests and 14 real-stack smoke passes. Real
  Hannover evidence: `.cache/iteration012-part3-ui-final/`; full overview, four
  category/cost selections, original details, historical research route/export
  with OSM on, desktop/mobile and unchanged source bytes. Route updates do not
  issue OSM requests. See `doc/iteration/iteration-012/part3.md`.
- Feature code/local acceptance is committed at `b826f9d` and published through
  PR #109 targeting `iteration/012`. Successful Linux/Windows/frontend CI and
  verified feature integration/cleanup remain pending at this record.
  Part 4 still owns full browser/resource/off-on route acceptance and main
  integration. Main remains `a034bc0`. Preserve original data, private profiles,
  user services and Milestone 11. Prior Parts 3-4-unstarted notes below are history.

### Iteration 012 Part 2 verified feature delivery (2026-10-21)

- PR #107 merged Part 2 into `iteration/012` at `70ef8f4` after Checks run
  `39648870309` passed Linux Python, Windows Python and frontend on the reviewed
  feature head `c67ea50`. All three jobs explicitly completed successfully before
  the merge. Issue #106 was explicitly closed as completed.
- Local `iteration/012` fast-forwarded to the verified merge. After confirming
  PR merge and feature-head ancestry, removed the merged feature remotely with
  an expected-head lease and locally; fetch/prune, branch -a and ls-remote checks
  confirmed cleanup. Keep Milestone 11 and `iteration/012` for Parts 3-4.
- README/plan/Part 2 outcome now record the actual delivery. Earlier publication
  blocks and pending-delivery notes below are historical and superseded. Main
  remains `a034bc0`; the regional viewport UI and full iteration acceptance are
  still pending. Original data, private profiles and user services remain intact.
- The merged code is on remote `iteration/012` at `70ef8f4`. A separate local
  documentation commit records the verified delivery and cleanup. Automatic
  approval review rejected pushing this additional post-merge documentation to
  the shared iteration branch, stating that the authorized feature push/PR/merge
  did not cover this new remote payload. That documentation push was not executed
  or retried. Preserve the local documentation commit pending explicit permission;
  do not mistake the completed code merge for a blocked Part 2 implementation.

### Iteration 012 Part 2 publication and integration authorized (2026-10-21)

- User explicitly authorized pushing the completed Part 2 branch to
  `https://github.com/Hunter3304/uas-mission-planner`, creating its PR and merging
  into `iteration/012` after successful Linux/Windows/frontend CI. This supersedes
  the earlier Part 2 publication block below. Main integration and Parts 3-4
  remain outside this delivery.
- Publish `feature/106-osm-classification-details`, verify all checks on its final
  reviewed head, merge the feature PR, explicitly close Issue #106 as needed and
  perform verified remote/local feature cleanup. Preserve Milestone 11 and the
  iteration branch for remaining work.

### Iteration 012 Part 2 implementation and local acceptance (2026-10-21)

- User requested Part 1 review, then Part 2 if no blocking issue was found.
  Review passed 47 focused tests and 20 real independent Hannover viewports
  (API p95 0.169 s), with unchanged source bytes and no blocking issue found.
- Created Issue #106 in verified Milestone 11, assigned to Hunter3304, before
  `feature/106-osm-classification-details` from `iteration/012` at `80037e6`.
- Implemented shared primary-layer classification, streamed schema-2 cached
  scores, compact selected-category cost queries and bounded original-object
  details/explanations by indexed identity/source fid. Shared `osmStyles.ts`
  now supplies demo palettes, category precedence, unknown dashes and historical
  obstruction styling. Original rules/data/planner semantics remain intact.
- Final real evidence: `.cache/iteration012-part2-real-final/`: 80 complete
  category-cost queries agree with independently selected original tags/demo
  analysis, p95 0.072 s / max 0.139 s; 221 exact original-object detail checks;
  all 23 invalid/unsupported diagnostic objects inspectable; source unchanged.
  These are ASGI timings, excluding TCP/browser/route-overhead acceptance.
- Backend 313 passes / one existing Windows permission skip; final focused
  Part 2 14 passes; Ruff, frontend lint/build, 17 frontend tests and 14 real-stack
  smoke passes with installed Chrome. User services/private profiles intact.
- Local implementation/acceptance complete; feature publication/CI/integration
  pending. See `doc/iteration/iteration-012/part2.md` and the expanded API guide.
  Re-run explicit `study-osm-prepare` for schema 2; schema-1 caches are preserved.
  Part 3 regional viewport UI and Part 4 browser/route acceptance remain pending;
  no full sprint integration to main is included in Part 2.
- Implementation and acceptance committed locally at `4309115`. Automatic
  approval review rejected pushing `feature/106-osm-classification-details` to
  `https://github.com/Hunter3304/uas-mission-planner.git`: private project code
  publication to that external destination requires explicit authorization for
  this payload. The earlier authorization recorded below was specific to Part 1.
  The push was not executed or retried; no Part 2 PR, remote CI, merge or cleanup
  occurred. Request explicit authorization for this Part 2 push/PR/CI-gated merge
  into `iteration/012`. Keep Issue #106 open and preserve the local feature.

### Iteration 012 Part 1 verified feature delivery (2026-10-21)

- PR #105 merged Part 1 into `iteration/012` at `64fff6a`, after Checks run
  `39628187365` attempt 2 passed Linux Python, Windows Python and frontend on
  the reviewed feature head `0338388`. Issue #104 is explicitly closed.
- The first attempt completed every frontend step but retained a stale running
  frontend check despite a successful workflow conclusion. Reran that job and
  verified all three checks explicitly completed successfully before merging.
- Local `iteration/012` fast-forwarded to the verified merge. The merged feature
  branch was removed remotely with an expected-head lease and locally after
  ancestry verification; fetch/prune, branch -a and ls-remote checks confirm
  cleanup. Keep `iteration/012` and Milestone 11 for the remaining Parts.
- README/plan/outcome record the Part 1 integration. Main remains `a034bc0`;
  Parts 2-4 have not started. Original data/private profiles and user services
  remain intact. The earlier approval block and pending-publication notes below
  are superseded by the explicit authorization and this verified delivery.

### Iteration 012 Part 1 publication authorized (2026-10-21)

- User explicitly authorized pushing `iteration/012` and
  `feature/104-osm-display-access` to
  `https://github.com/Hunter3304/uas-mission-planner`, creating the feature PR,
  and merging Part 1 into `iteration/012` after successful CI. This supersedes
  the prior publication-approval block below. Main integration remains outside
  this Part 1 delivery.
- Verified repository identity/push permission through the GitHub connector and
  remote main at `a034bc0`; neither new branch existed remotely before publication.
  Publish the reviewed code/local acceptance with this authorization record,
  verify the final feature head's Linux/Windows/frontend CI, then merge and
  perform the mandatory verified feature-branch cleanup. Keep Milestone 11 open
  for later Parts; close Issue #104 after Part 1 integration is verified.

### Iteration 012 Part 1 implementation and local acceptance (2026-10-21)

- User reviewed the plan and requested Part 1 completion. Milestone 11 / Issue
  #104 precede `feature/104-osm-display-access` from new `iteration/012` at main
  `a034bc0`. Part 1 authorization supersedes its earlier planning-only status.
  Parts 2-4 remain planned; no full sprint merge to main is included yet.
- Implemented explicit `study-osm-prepare`, a streamed checksummed SQLite/R-tree
  display cache, readiness, category-only viewport/summary/overview APIs, bounded
  responses/concurrency, source/rule invalidation and guarded legacy regional
  responses. Warm regional catalog reads avoid full GeoDataFrames. The explorer
  integrity badge respects metadata-only `verified: false` entries.
- Real Hannover final evidence: `.cache/iteration012-part1-real-final/`.
  326,334 original / 326,311 drawable records; 13 invalid and 10 unsupported
  geometries remain diagnosed. All 20 viewports agree with independent original
  source selection; API p95 0.191 s / max 0.322 s, overview 1,580 cells / 591,227
  bytes, explicit preparation 68.90 s. Source checksums unchanged. API timings
  exclude real TCP/browser rendering; no colored-map completion is claimed.
- Local backend 299 passes / one existing Windows permission skip; focused
  API/display 33 passes / one skip; Ruff, frontend lint/build, 14 mocked browser
  and 14 real-stack smoke passes. Local browser tests use `PLAYWRIGHT_CHANNEL=chrome`
  because the bundled Chromium executable is absent. No user service was stopped.
- Code/local acceptance committed at `ccfcd31`. Automatic approval review rejected
  pushing `iteration/012` and `feature/104-osm-display-access` to
  `https://github.com/Hunter3304/uas-mission-planner.git`, citing lack of explicit
  authorization to publish code to that specific remote/create two branches.
  No push was executed or retried. User approval is needed for publication; no
  feature PR/remote CI/merge/cleanup has occurred. Issue #104 remains open.
- Outcome: `doc/iteration/iteration-012/part1.md`; operation/reproduction:
  `doc/experiments/iteration-012/README.md` and `verify-part1.py`. Feature CI and
  integration are pending publication approval. Original data/cache evidence stay
  local; Part 2 classification/detail and Part 3 map integration remain pending.

### Iteration 012 OSM display plan requested (2026-10-21)

- User requested an Iteration 012 plan and a Chinese report for Hannover OSM
  loading and demo-equivalent category/cost colors. Draft:
  `doc/plan/iteration-012.md`. Current work is local planning only; implementation
  and remote tracking/publication have not started under this request.
- Read-only inspection confirms 326,334 Hannover objects / 1,481 tag fields.
  The `/features` sparse branch checks only `experiment.json`; regional data
  expands absent tags. RegionalMap also loads the whole collection, colors OSM
  uniformly brown and rebuilds OSM layers on unrelated route/state changes.
- Proposed four Parts: bounded spatial access/cache and overview; shared colors
  and object details; viewport-driven regional map; real-data/performance acceptance.
  Reuse the saved Hannover eight-site bounds and current classification rules.
  Include source verification/cache invalidation and OSM-on route acceptance.
- Initial full-region view gets a labelled aggregate overview; individual colored
  objects load at detail scale with explicit response budgets. Full multizoom
  tiles/WebGL are deferred pending measurements. All performance gates in the
  plan are proposed targets, not results. Original sources and planner semantics
  remain the baseline. No application code, services or source data changed.

### Iteration 011 verified main delivery (2026-10-16)

- Main PR #102 merged at `0c29142` after independent Linux/Windows/frontend run `38892111216` passed on reviewed `388bb05`.
  Issues #98/#100 and Milestone 10 are closed. The approved display scope is
  delivered; prior draft/implementation-only limits below are historical.
- Feature PR #101 merged at `4338849` after Linux/Windows/frontend run
  `38891678564` passed on reviewed `7c172ed`. Issue #100 is explicitly closed.
  Merged feature cleanup was verified locally/remotely with fetch/prune and
  branch/remote checks. Issue #98 is also closed; iteration history remains.
- Local implementation/acceptance was completed on `feature/100-ofm-visualization`,
  created after Issue #100 in Milestone 10. Planning Issue #98 / PR #99 passed
  run `38889659526` and merged at `fcae27c`; the merged documentation branch was
  removed locally/remotely with fetch/prune and branch/remote verification.
- New CLI: `ofm-fetch/import/inspect/rebuild/preview`; storage `data/.ofm/{id}`;
  read-only `/api/ofm/snapshots...`; standalone backend `/ofm` and downloadable
  self-contained HTML. No main-map or planner integration. The eight-site default
  is packaged and regression-checked against the saved study configuration.
- Real official acquisition `data/.ofm/hannover-2610-v2`: five drawable airspaces,
  five invalid regional bbox candidates, four OFM aerodrome/helipad points and
  eight project reference sites. Twenty-two diagnostics retain invalid/unknown
  records and duplicate/variant issues. Offline rebuild file hashes match exactly.
- Current checks: 274 backend passes / one existing Windows permission skip;
  13 OFM checks, Ruff, frontend lint/build, 14 mocked browser and 14 real-stack
  smoke passes with clean exits. Real desktop/mobile preview has no page errors
  or horizontal overflow. Outcome: `doc/iteration/iteration-011/outcome.md`;
  operation/API guide: `doc/experiments/iteration-011.md`.
- Source/derived real data, screenshots and raw receipt evidence remain local.
  Offline wheel build also passes and includes the HTML/default-region resources.
  Full license archival, unsupported raw/derived geometry and OFM legal decisions
  remain explicit limitations. No user-owned services were stopped. Feature and
  independent main gates passed; implementation/cleanup is complete.
- User explicitly requested starting the approved OFM visualization plan under
  the standard workflow. This supersedes prior draft/documentation-only notes.
- Implement the independent snapshot/import layer, bounded read-only API and
  standalone offline preview for the saved Hannover eight-site region. Retain
  existing main explorer and planner contracts; no OFM route/legal integration.
- Follow milestone -> iteration/011 -> issue-before-feature -> successful feature
  CI/merge/cleanup -> independent main PR gate and final documentation workflow.
- The previously published `docs/iteration011-plan` branch predates implementation
  authorization. Integrate its approved documentation with separate tracking/CI;
  preserve raw data, private profiles and user-owned development services.


### Iteration 011 documentation publication authorized (2026-10-16)

- User explicitly requested committing and pushing the existing OFM documentation.
  Publish the draft plan, feasibility note, source index and handoff together on
  `docs/iteration011-plan`; this is documentation publication only.
- The plan contains six ordered implementation steps, not five formally scoped
  Parts. The five items in the Chinese explanation summarized the proposed work.
- Implementation remains unstarted. Keep the plan in draft review status and do
  not create implementation tracking, alter application code or merge into main
  on the strength of this documentation-push request alone.

### OpenFlightMaps visualization plan requested (2026-10-15)

- User requested a plan and Chinese explanation before starting implementation.
  Draft: `doc/plan/iteration-011.md`. Only planning/documentation is authorized;
  do not start acquisition/import/API/preview code or implementation tracking.
  Documentation publication was subsequently authorized on 2026-10-16 above.
- First delivery is an independent OFM layer with a standalone visualization
  preview, source information inventory and documented interfaces. Interpret the
  request to defer map integration as keeping the current main explorer unchanged.
  Show the study boundary and eight reference sites without requiring a basemap.
- Display airspace name/ID/type/class, original lower/upper units and references,
  available schedules/remarks and snapshot/quality metadata. Aerodromes can be a
  separate point sublayer when present; runway/frequency/navigation information
  is inventoried with priorities in the plan. Proposed APIs are not existing ones.
- Route-intersection analysis, automatic OFM constraints, DIPUL fusion and existing
  main-map integration are deferred. This narrows the earlier research suggestion;
  the visualization plan is the current intended scope.

### Standing default study and map scope (user-confirmed 2026-10-15)

- Unless a later user instruction selects another region, default to the existing
  Hannover/Lehrte eight-site study `hannover-lehrte-5km`, matching saved
  `hannover-part1-v4`. Canonical versioned configuration:
  `doc/experiments/iteration-008/hannover-study.json`; retain its 5,000 m margin.
- WGS84 bounds, in west/south/east/north order:
  `9.650495867959657, 52.32042221571155, 10.068841103123809, 52.45032927853548`.
  Reuse these exact saved bounds; do not substitute Hannover city limits, a fresh
  point bounding box, nationwide scope or an automatically enlarged region.
- Eight sites: `mhh`, `henriettenstift`, `rheuma-lister`, `rheuma-podbi`,
  `limbach-lehrte`, `amedes-georg`, `amedes-schiffgraben`, `friederikenstift`.
- Subsequent layer selection/processing and initial map/preview extent use this
  region by default. Fit the view to the study boundary and keep all sites visible.
  Panning/zooming does not acquire/expand data; source download extent may be
  larger, but display responses stay region-bounded. This is not a pan/zoom lock.
- Historical Braunschweig data and original snapshots remain unchanged and can
  be selected explicitly. This session records the default policy only; no runtime
  map/default-setting code is changed before implementation authorization.

### OpenFlightMaps feasibility research (2026-10-15)

- User requested feasibility research for this week's OFM task, before implementation.
  Reviewed official distribution/docs and downloaded one bounded public Germany
  AIRAC 2610 OFMX snapshot. No application code, original dataset, issue, milestone,
  branch, commit or remote publication was changed by this research.
- Source note: `doc/data-sources/02-openflightmaps.md`. Retained receipts/probes at
  `.cache/ofm-feasibility-20261015/`. ZIP 7,709,535 bytes; isolated version 0.1:
  1,056 airspaces, 1,048 boundaries, 1,360 aerodromes. XML effective 2026-10-12;
  cycle validity alone does not cover the 2026-10-07 historical scenario.
- Supplied isolated shape-extension probe: 1,022 valid / 26 invalid candidates,
  five valid intersections with the retained study and five invalid overlapping
  bounding boxes. No source-wide geometry or XSD validation is claimed.
- Hannover CTR HEI 0 FT -> ALT 2500 FT is present; original refs, FL, schedules,
  raw arcs/frontiers/shared geometry and duplicate DIPUL semantics need explicit
  handling. Full historical GUL link is 404; complete license archival is outstanding.
- Recommended first scope: pinned offline acquisition/import, separate bounded map
  layer and property/intersection diagnostics. Shared automatic planner constraints
  need an agreed subsequent semantic scope. No implementation sprint is approved.
- Documentation-only research updates; no application regression rerun is needed.


### Iteration 008 Part 5 verified main delivery (2026-10-15)

- User authorized merging Part 5, updating README/HANDOFF and matching the latest
  engine. Issue #78 was explicitly closed at the user's request on 2026-10-15;
  its final body now links the verified main delivery and current acceptance.
- Original feature `51e1508` is reconciled with main `633b16e`. Adapted synthetic
  risk support to the current bounded-search interface; runner closes terrain
  readers. Iterations 009/010 production planners and private/source data remain.
- Fresh offline acceptance at `.cache/part5-current-20261015/`: 600 matrix records,
  360 real unresolved preflights, 170 independently checked synthetic successes,
  28 graph no-path results and 42 native timeouts; six real research preflights
  unresolved. Twelve deterministic invariance groups and input hashes verified.
- Primary `part5-evidence.json` now reflects 2026-10-15 on the current engine.
  Original `part5-evidence-20261008.json` and `.cache/part5-full-v2/` are retained
  unchanged and reverified. Default strict inputs do not enable Iteration 009's
  geometry/height/background research assumptions; its successful routes remain valid.
- Current checks: 261 backend passes / one existing permission skip (100.12 s),
  six focused experiment passes, Ruff, frontend lint/build, 14 mocked browser and
  12 real-stack smoke passes with clean exits. Outcome/reproduction:
  `doc/iteration/iteration-008/part5.md`. Feature PR #95 merged at `785f7b9`
  after run `38758844339` passed Linux/Windows/frontend on `621d996`. Its merged
  feature branch was removed locally/remotely, with fetch/prune and local/remote
  branch verification. Main PR #96 merged at `1feff34` after independent
  run `38759403011` passed all three jobs on reviewed `59f2987`. Issue #78 and
  Milestone 7 are closed; no Part 5 feature work remains pending.
- Iteration 010 is fully delivered: #92 merged at `633b16e`, merged-main run
  `38159165262` passed, Issue #91 and Milestone 9 closed (reverified 2026-10-15).
- No user-owned service was stopped. Original data, permission profiles and
  iteration history remain. OSM performance, mission-duration feasibility,
  complete NOTAM/permissions and 3D/phase modeling remain follow-up work.

## Historical handoff records

The dated entries below preserve earlier decisions and intermediate states.
Pending-delivery and deferred-Part-5 statements are superseded by the current
status above; they are not instructions to repeat already completed work.

### Iteration 010 final delivery gate (2026-10-11)

- Comparison smoke correction PR #94 merged into iteration/010 at `3eca995`
  after run `38158666846` passed frontend and Linux/Windows backend on reviewed
  `350e02a`. Issue #93 is closed. Verified merged fix branch was removed locally
  and remotely, followed by fetch/prune, branch -a and ls-remote checks.
- PR #92 now contains final delivery records plus this acceptance correction;
  it requires a fresh independent main-PR gate on its final head. The earlier
  functional main merge is PR #90 at `2163974`; NHN + AGL is already delivered.
  Check the final merged-main push before closing Issue #91 and Milestone 9.
- Production source/algorithms and original/private data are unchanged by the
  smoke correction. The 255 backend / one permission skip, 14 mocked browser
  and 12 real-stack local acceptance results remain retained. User services
  were not stopped; restart backend and refresh frontend to load merged code.

### Iteration 010 post-merge smoke deadline correction (2026-10-11)

- Main push run `38158032394` and documentation push run `38158287944` exposed
  the existing comparison smoke test's five-second DOM deadline while four real
  solves were still running. Both backend jobs and mocked browser checks passed.
- Issue #93 was assigned to Milestone 9 before `fix/93-comparison-smoke-wait`.
  Await the real comparison API response, check successful HTTP status, then
  assert the rendered costs and exact displayed/exported report. Production
  algorithms, constraints and UI behavior remain unchanged.
- A six-worker local stress run passed the corrected comparison case but exposed
  the same short deadline in two unrelated readiness checks. Real-stack smoke
  acceptance now uses one worker for its shared CPU-bound backend; mocked browser
  concurrency is unchanged. Frontend lint and all 12 real-stack smoke cases pass
  with clean exits locally (34.1 s) before publication.
- Keep PR #92 pending until the correction passes its feature and main gates.
  Final merged-main success and verified correction-branch cleanup are required
  before closing Issues #91/#93 and the milestone. No user service was stopped.

### Iteration 010 verified main delivery (2026-10-11)

- Complete functional delivery, including the user-requested NHN + AGL supplement,
  merged to main through PR #90 at `2163974`. Independent main-PR run `38157731109`
  passed Linux Python, Windows Python and frontend before merge; iteration push
  run `38157643292` also passed. Local main was fast-forwarded to the verified merge.
- Feature PR #87 / run `38155429114` and supplement PR #89 / run `38157301971`
  each passed their own gates. Issues #85/#86/#88 are closed; both merged feature
  branches were verified and removed locally/remotely with prune/branch/remote
  checks. Historical iteration/feature branches and all original/private data remain.
- Final local acceptance: 255 backend passes / one existing permission skip;
  Ruff/frontend lint/build, 14 mocked browser and 12 real-stack smoke pass. Real
  three-mode and NHN comparison evidence remains local with reproducible scripts.
- Default regional conservative/research UI can compare NHN ground + AGL under an
  explicit offset/uncertainty policy. At 100 m AGL/zero offset, primary endpoints
  156.747/157.035 m and direct-motion 152.899–160.694 m overlap the control-zone
  band 155.700–762 m. Overlap does not establish prohibition or permission; strict
  reference/coverage gates and operational evidence limitations remain intact.
- Issue #91 tracks the final delivery record. Merged-main push run `38158032394`
  exposed the old comparison smoke deadline, corrected through Issue #93 / PR #94
  as recorded above. Final PR #92 and merged-main checks gate the delivery response.
- Restart the user backend and refresh the frontend to load merged code. No
  user-owned service was stopped. Keep the problematic full OSM overlay off;
  unrelated performance/time-feasibility and full legal/NOTAM/flight-phase work
  remain outside this completed functional iteration.

### Iteration 010 feature gates complete; main integration (2026-10-11)

- Base PR #87 merged at `e4889f8`; NHN supplement PR #89 merged at `d453961` after
  run `38157301971` passed Linux Python, Windows Python and frontend on reviewed
  `8d0de63`. Both features have independent successful-CI gates.
- Issues #85/#86/#88 are closed. Both corresponding merged feature branches were
  verified, removed locally/remotely and checked with fetch/prune, branch -a and
  ls-remote. Keep iteration/010, history, original sources and private profiles.
- Local final acceptance: 255 backend passes / one existing permission skip;
  Ruff, frontend lint/build, all 14 mocked browser and 12 real-stack smoke pass.
  Final numerical-display tests pass. No user-owned service was stopped.
- Three-mode and reference-policy contracts are in `doc/rules/planning-modes.md`
  and `doc/rules/vertical-references.md`; source/permission/coverage limitations
  remain explicit. NHN + AGL is an engineering policy, not verified datum equivalence.
- Main integration follows with its own successful-CI gate. Record final main
  delivery facts only after verification; earlier pending publication text is history.

### Iteration 010 NHN + AGL supplement (2026-10-11)

- User explicitly requested NHN terrain + AGL comparison with MSL limits during
  remote delivery. Issue #88 was assigned to Milestone 9 before creating
  `feature/88-nhn-agl-comparison` from verified iteration merge `e4889f8`.
- Explicit engineering policy, offset/uncertainty, full-motion native terrain
  bounds, original datum preservation, endpoint numerical diagnostics/export and
  UI result invalidation implemented. Regional conservative/research UI enables
  the requested zero-offset approximation; strict and API/core defaults retain
  source-reference verification. Rules version `regional-restrictions-v3`.
- Real origin/destination: 56.747/57.035 m NHN ground + 100 m AGL = 156.747/157.035 m
  comparison heights. Full direct-motion interval 152.899–160.694 m. All overlap
  control-zone limits 155.700–762 m MSL under the declared assumption. This does
  not satisfy zone applicability/permission. Original data remain unchanged.
- Nine real mode/query checks saved in `.cache/iteration010-nhn-real-evidence.json`.
  Reproduction and rules: `doc/experiments/iteration-010/verify-nhn-agl.py` and
  `doc/rules/vertical-references.md`. Local backend full: 255 passed / one existing
  Windows permission skip; 14 mocked browser and 12 real-stack smoke pass cleanly.
  Final numerical-display scoped checks pass: 26 restriction cases, all 14 browser
  cases and frontend lint/build. Supplemental publication follows.
- Base feature PR #87 merged at `e4889f8` after run `38155429114` passed all three
  Linux/Windows/frontend jobs at reviewed `efbd279`. Issues #85/#86 are closed.
  Verified merged feature was removed locally/remotely; fetch/prune, branch -a and
  ls-remote confirmed cleanup. Historical branches and source/profile data retained.
- Main integration was deferred for this user-requested supplement; do not merge
  main until its feature and integration CI gates pass. User-owned services remain
  untouched. Earlier no-publication/height-comparison limitations below are history.

### Iteration 010 completion and remote delivery authorized (2026-10-11)

- User explicitly requested completion of Iteration 010 and outstanding remote
  delivery. This authorizes code push, PR creation, CI-gated feature -> iteration/010
  -> main integration, required documentation and verified merged-feature cleanup.
  Earlier publication rejection/local-only statements below are historical.
- Completed the 31-layer/324-feature and four-endpoint source audit with 63 original
  DIPUL checksum checks: `doc/data-sources/iteration-010-dipul-audit.md`. Reproduction
  scripts are under `doc/experiments/iteration-010/`; original geometries are not
  exported and all original data/profile files remain outside Git.
- Fixed active reviewed-notice precedence: a generic/expired/changed-source/launch
  allowance cannot downgrade an independently applicable prohibition. Added four
  regressions and real API saved-profile routing/expiration/source-change checks.
  Rules version `regional-restrictions-v2`; no real permissions were invented.
- Local backend: 245 passed / one existing Windows permission skip. Ruff passes.
  Final frontend lint/build, all 14 mocked browser and 12 real-stack smoke cases
  pass with clean exits before publication.
  No unrelated performance/time feasibility or flight-phase scope was added.
- Final real mode verification: nine conservative `invalid_endpoint`, three strict
  `unresolved_input`, three accepted primary research routes. A*/Dijkstra distance
  2,840.88 m; native ABIT* 2,394.49 m on this finite-budget run. Independent checks
  pass. Evidence: `.cache/iteration010-closeout-modes/` and source audit JSON.
- Complete NOTAM access, substantive legal condition automation, real permit
  evidence and independent takeoff/landing modeling remain explicit limitations
  of the scoped delivery, not claims of completed operational clearance.
- Feature publication and separate integration/main CI gates follow. Do not stop
  user-owned services. Record verified PR/merge/check/issue/cleanup facts afterwards.

### Iteration 010 mode documentation and status clarification (2026-10-11)

- User asked for remaining work/next steps and explicit documentation of the three
  modes. Added `doc/rules/planning-modes.md`, including the requested comparison,
  UI/CLI versus API defaults, shared checks and real Hannover failure interpretation.
  Linked it from the rule and outcome documents.
- Added `doc/iteration/iteration-010/status.md` mapping the approved plan to actual
  delivery and gaps. The current engine checks supported time/height and supplied
  evidence; the 31-layer review-topic table is not full legal-rule automation.
  No real permission profiles or exhaustive NOTAM source have been supplied, and
  no real conservative target route has been established. Independent takeoff/
  landing phase modeling is not implemented; stored phase scope never grants transit.
- Recommended next work: finish local mode acceptance, audit the primary pair's
  four endpoint-related zones and enter genuine reviewed evidence where available,
  then inspect remaining corridor restrictions. Additional automatic rules/source/
  phase modeling needs an agreed scope. Existing performance/time-feasibility
  deferrals remain unchanged.
- Documentation-only changes; implementation remains at local `e2813fa`. Verify
  document links and diff; no repeated runtime tests required. The earlier automatic
  publication rejection still applies: no remote code push/PR/merge is authorized
  by this documentation request. Continue local documentation only.

### Iteration 010 local restriction delivery (2026-10-11)

- User approved the Chinese plan and authorized implementation. Approved English
  plan: `doc/plan/iteration-010.md`. Milestone 9 / assigned Issues #85 and #86 were
  created before `feature/85-regional-restrictions`, from `iteration/010` at main
  `89afe54`. Original snapshots and historical branches remain intact.
- Default conservative regional avoidance excludes unresolved DIPUL footprints;
  strict/research remain explicit alternatives. All three planners use shared
  full-motion/connector/final-path checks. Prohibited, conditional, inapplicable,
  unresolved and engineering exclusions are separately counted from buildings.
- Immutable local evidence profiles, UI review/import/save/export, phase/time/AGL
  scoping, expiration/source-change invalidation, reviewed official notices and
  coverage/freshness diagnostics implemented. See `doc/rules/restriction-decisions.md`
  and `doc/iteration/iteration-010/outcome.md`. Source rules are review topics;
  substantive permission conditions still need evidence, not automatic legal approval.
- `restrictions-fetch` preserves bounded official WFS temporary responses and
  requested notice originals/receipts, with an unreviewed profile template. Fresh
  Hannover acquisition returned zero features; NOTAM completeness remains unverified.
  New evidence: `.cache/iteration010-temporary-snapshot/`; originals unchanged.
- Final real 100 m historical scenario: 0 prohibited / 0 conditional / 0 inactive /
  324 unresolved DIPUL features. Seven of eight exact sites are conservatively
  blocked; limbach-lehrte passes its point check. Nine real representative-pair/
  algorithm cases report `invalid_endpoint`, including MHH conflicts. No sites
  were moved or restrictions removed. Evidence: `.cache/iteration010-real-evidence.json`.
- Local validation: 240 backend passes / one existing Windows permission skip;
  Ruff and frontend ESLint/TypeScript/build pass. All 14 mocked browser cases and
  12 real-stack smoke cases pass with clean exits. Independent synthetic geometry
  verifies A*/Dijkstra/native ABIT* detours and rejection of a prohibited wall.
  Mobile profile rendering inspected; final scoped popup/layout checks pass.
- No real permission profiles or authenticated exhaustive NOTAM feed are supplied.
  Strict global coverage remains unresolved; conservative successes are engineering
  candidates. OSM payload performance and mission-duration feasibility remain
  deferred. Do not stop user-owned services; restart backend/refresh UI for use.
- Work is on the local feature branch. Automatic approval rejected the combined
  commit/push command before execution because the user's implementation approval
  did not explicitly authorize this specific remote source publication. No code
  push, remote iteration/feature branch, PR or merge occurred. Local-only commit
  preparation is the safe continuation; remote publication requires user approval.
  Milestone 9 and Issues #85/#86 were already created successfully. Keep iteration
  history and the separate Part 5 evidence; do not bypass the publication rejection.

### Iteration 009 supplemental feature delivery (2026-10-11)

- PR #83 merged the retained basemap and closeout documentation into `iteration/009`
  at `4192b9d`. Reviewed feature commit: `1572f94`; run `38141503242` passed Linux
  Python, Windows Python and frontend before merge. Issue #82 is explicitly closed.
- The verified merged `feature/iteration009-basemap-handoff` was deleted remotely
  and locally after switching/synchronizing the target; fetch/prune and local/remote
  branch checks confirmed cleanup. Keep `iteration/009` and historical branches.
- README, the approved plan and outcome include current behavior and deferred
  issues. No backend/source changes or additional time-feasibility optimization
  were introduced. Main publication uses its own CI gate; final PR/merge facts
  are reported in the delivery response. Earlier authorization notes are history.

### Iteration 009 supplemental delivery authorized (2026-10-11)

- User accepted the iteration as substantially complete and authorized publishing
  remaining local changes, CI-gated integration to main and handoff/documentation
  updates. Scope is the retained regional street-basemap toggle, tile-failure
  feedback, offline-overlay browser coverage and the diagnostic record below.
- Milestone 8 / assigned Issue #82 precede `feature/iteration009-basemap-handoff`,
  created from `iteration/009` fast-forwarded to verified main `329ca6c`.
  No backend or source-snapshot change is included in this supplemental delivery.
- Main route recovery is already delivered through PR #81 at `329ca6c`; its
  merged-main run `37810854105` passed Linux Python, Windows Python and frontend.
  Earlier descriptions of pending main integration below are historical records.
- Full-region OSM payload expansion, bounded layer rendering, request cancellation
  and terrain-only entries marked `needs attention` remain follow-up issues.
  User explicitly deferred automatic mission-end calculation and mission-duration
  feasibility enforcement. A route can succeed with cruise time exceeding the
  entered scenario interval; current `success` does not certify deadline feasibility.
- Original snapshots, `.cache/iteration009-*`, historical iteration branches and
  the separate Iteration 008 Part 5 branch/evidence remain intact. User-owned
  development services are not stopped for publication or validation.
- Local validation: frontend ESLint/TypeScript/production build pass; 13 mocked
  browser tests (8.8 s) and 12 real-stack smoke tests (30.4 s) pass with clean
  runner exits. Remote Linux/Windows/frontend CI gates each integration PR.
  Final supplemental PR/merge facts are recorded in the delivery response.

### Route timeout and regional overlay diagnostic (2026-10-11)

- User reported the frontend's 120-second timeout for primary-pair A* research
  planning at 120 m AGL, 250 m grid and 2026-10-07 17:20–17:25 Berlin time, then
  persistent OSM overlay loading and asked about local data storage.
- Confirmed a regional display defect: `/features` uses sparse output only for
  `experiment.json`, not `study.json`. Hannover's 326,334 objects are expanded
  to all 1,481 tag keys: 483,300,654 property positions. A read-only 256-row
  sample estimates about 11 GiB of properties JSON alone, excluding geometry.
  This is an estimate, not a completed full-response measurement.
- The running user backend reached approximately 18 GiB working-set memory and
  its health request did not respond within five seconds. Full source validation
  and model preparation are repeated per route request. Client aborts do not
  cooperatively stop the synchronous backend calculation. A layer completion or
  visibility change also aborts/restarts other in-flight layer requests through
  the shared map effect/controller. These can amplify concurrent backend load.
- All retained planning sources are already local. Actual storage: source study
  0.674 decimal GB; complete 120-tile terrain 1.315 GB; together about 1.99 GB.
  All 31 saved DIPUL pages are readable and contain 324 features. Street basemap
  tiles alone use the online OSM tile service.
- No application code, original data, remote objects or user-owned services were
  changed. Avoid issuing another full OSM request while that work occupies RAM.
  An isolated 120 m route timing and end-to-end layer timings remain unmeasured
  under a cleared backend; the previous verified 100 m route took about 53 s.
  Recovery for testing is to disable the OSM overlay, restart the user backend
  in its own terminal and test only the route. Permanent fixes require sparse
  regional serialization, bounded map payloads and request/cancellation management.

### Iteration 009 feature delivery and main integration (2026-10-08)

- Feature PR #80 merged into `iteration/009` at `4b3c278` after all three checks
  passed in run `37809752912` (Linux Python, Windows Python, frontend). Reviewed
  implementation commit: `8b87d38`. Issue #79 is explicitly closed in Milestone 8.
- The merged feature branch was deleted remotely and locally after verified PR
  merge and target synchronization. Existing local map/test edits were preserved
  through a scoped stash and restored. Keep `iteration/009`, other iteration
  history, the separate Part 5 feature and all original snapshots/evidence.
- Main integration is PR #81 and has its own successful-CI gate. The user's
  request to complete the HANDOFF workflow authorizes this delivery. Final main
  merge commit and CI results are reported in the final chat response.
- Required local checks and seven independently accepted real research routes
  are recorded below and in `doc/iteration/iteration-009/outcome.md`. Strict
  preflight remains unresolved. Only isolated verification services were stopped;
  user-owned services remain running and require backend restart/UI refresh.

### Iteration 009 route recovery local acceptance (2026-10-08)

- User approved the Chinese review plan and requested its English plan plus the
  HANDOFF delivery workflow. Plan: `doc/plan/iteration-009.md`; Milestone 8 /
  assigned Issue #79 precede `feature/iteration009-route-recovery`, based on
  `iteration/009` from main `17d9b27`. Initial local preparation preceded tracking
  while normal CLI login was being completed. Automatic review rejected reading
  Git credential tokens; normal `gh auth login` resolved access, without that action.
- Real Hannover research routing succeeds for all three exact catalog pairs.
  Primary weighted A*/Dijkstra: 3,715.59 m / objective 1,453.49 (250 m graph).
  Other pairs: 8,431.17 and 18,096.34 m at 500 m. All seven successful final
  cases, including native ABIT*, pass independent metric/obstacle/terrain/cost
  checks; strict preflight remains `unresolved_input`.
- Explicit derived geometry/30 m missing-height assumptions, 20 m uncertain
  extent exclusion, bounded expanding corridors, checked nearby connectors,
  explicit endpoint overrides, request-scoped terrain readers, Berlin date/time
  inputs and terrain selector implemented. Original snapshots are untouched.
- Local validation: 229 backend passes / one existing Windows permission skip;
  13 mocked browser and 12 real-stack smoke passes, clean exits; Ruff and frontend
  lint/build pass. Real Hannover browser planning/export/mobile checked with no
  page errors (53.15 s). Evidence: `.cache/iteration009-final-v2/` and
  `.cache/iteration009-ui-v1/`; see `doc/iteration/iteration-009/outcome.md`.
- Preserve pre-existing local street-basemap edits in `RegionalMap.tsx` and its
  browser-test hunk; they are excluded from this iteration's commits. The local
  canvas assertion was corrected to reflect Leaflet's existing canvas renderer.
  Part 5's separate feature branch/evidence remain untouched.
- Feature/integration PR publication and CI-gated merges follow next. Do not stop
  user-owned development services. Only isolated 8012/5176 verification servers
  were started for this task; restart the user backend and refresh the UI after delivery.

### Iteration 008 Part 4 feature delivery (2026-10-08)

- PR #76 merged Part 4 into iteration/008 at 8eaee93 after Windows/Linux backend
  and frontend CI all passed in run 37798466570. Issue #75 closed as completed.
- Main integration is authorized with its own successful-CI gate. Final main
  merge facts are reported in the delivery response. Part 5 remains deferred.
- Automatic approval review rejected the command containing remote/local feature
  branch deletion because deletion was not explicitly approved. The branch is
  retained pending explicit user approval; no cleanup is claimed.
- Keep iteration/008 and all local source/terrain snapshots. Earlier local-only
  and authorization records below describe prior stages.


### Iteration 008 Part 4 integration authorized (2026-10-08)

- User authorized remote publication and integration through feature ->
  iteration/008 -> main, with successful CI required before each merge.
- Reviewed implementation commit: c574a57. Local validation: 223 backend passes /
  one existing Windows permission skip, 11 mocked browser and 12 real API/browser
  smoke passes. Ruff and frontend lint/build rechecked successfully before commit.
- Include Part 4 only; Part 5 remains deferred. Preserve source snapshots and
  iteration/008. Verify merged PR and remote synchronization before removing
  feature/75-regional-visualization locally/remotely.


### Iteration 008 Part 4 commit authorized (2026-10-08)

- User authorized committing Part 4 after review. Reviewed implementation and
  retained validation evidence; backend Ruff lint/format and frontend lint/build
  rechecked successfully. No blocking finding identified.
- Commit on feature/75-regional-visualization includes implementation, tests and
  English delivery/operation documentation. Source datasets and local evidence
  caches remain outside Git. No remote push, PR or integration merge requested.
- Prior full validation: 223 backend passes / one existing permission skip,
  11 mocked browser passes and 12 real API/browser smoke passes with clean exit.
  Real Hannover layers preserve unresolved applicability; Part 5 remains deferred.


### Iteration 008 Part 4 local implementation (2026-10-07)

- User authorized Part 4. Milestone 7 / Issue #75 created and assigned before
  feature/75-regional-visualization; iteration/008 fast-forwarded to main 77cb64b.
- Eight-site selectors, regional map with independent source/constraint/unknown/
  population/route layers, legends, complete mission/cost/timing display and
  displayed-result exports implemented. Input changes invalidate results; scenario
  changes invalidate constraint layers. Historical Braunschweig behavior retained.
- Initial regional load avoids full tag-cost analysis; large source overlays load
  on demand. Layer API preserves original DIPUL and shared scenario uncertainty.
- Backend: 223 passed / one existing Windows permission skip. Frontend lint/build
  and all 11 mocked browser checks pass; all 12 real API/browser smoke tests pass
  with clean exit (30.5 s); mobile rendering inspected. Offline real
  layer preparation: 8 sites, 1 blocked / 162,335 unknown features, 91 diagnostics,
  74.77 s; finite JSON. No feasible real route or flight permission is claimed.
- See doc/iteration/iteration-008/part4.md. Work remains local/uncommitted;
  no push/PR/merge. Preserve source/terrain snapshots. Part 5 remains deferred.


### Iteration 008 Part 3 feature integration delivery (2026-10-07)

- PR #73 merged Part 3 into iteration/008 at `e7544d5` after all Windows/Linux
  backend and frontend jobs passed in Actions run `37663352235`.
- Final local backend: 221 passed / one existing Windows permission skip;
  Ruff and frontend lint/build pass. With normal Windows process permissions,
  all 10 mocked browser tests exit cleanly (6.2 s) and all 12 real-stack smoke
  tests exit cleanly (31.5 s). Earlier teardown notes describe sandbox limits.
- User authorized final main integration; its PR has a separate successful-CI
  gate. Final main merge facts are reported in the delivery response. Keep
  iteration/008 and local source snapshots; Parts 4/5 remain deferred.

### Iteration 008 Part 3 integration authorized (2026-10-07)

- User authorized final review, commit/push and feature -> iteration/008 -> main
  integration after successful checks. Deliver Part 3 only; Parts 4/5 remain deferred.
- Final backend regression: 221 passed / one existing Windows permission skip
  (83.40 s); Ruff lint/format and frontend lint/build pass. Native routing and
  all browser checks are reverified before publication; remote CI gates each PR.
- Windows Playwright uses taskkill for process-tree cleanup and waits for child
  pipe closure. Restricted-process execution can stall teardown after every
  assertion passes; normal Windows process-permission verification is recorded
  in part3.md. This concerns the test harness, not application request execution.
- Retain source/terrain snapshots locally and outside Git. Retain iteration/008;
  delete only the merged Part 3 feature branch after integration is confirmed.
  Earlier local-only records below are historical.

### Iteration 008 Part 3 local implementation (2026-10-06)

- User authorized Part 3 implementation. Milestone 7 / Issue #72 created and
  assigned before `feature/72-regional-routing`. iteration/008 fast-forwarded
  to main Part 2 merge `848763a`; Parts 1/2 are delivered to main.
- Shared regional routing uses catalog endpoints and Part 2 full-motion checks
  for A*, Dijkstra and native ABIT*, weighted building costs and distance baseline.
  Bounded graph/motion preparation, explicit preflight, independent final validation,
  source/mission/cost/timing exports and CLI/API/basic frontend controls implemented.
- Full regression initially 219 passed / one existing Windows permission skip;
  final 12-case regional suite passes, including preparation deadlines and native
  failure contracts. Frontend lint/build and 10 mocked browser tests pass; all 12
  real API/browser checks pass individually with one worker, but Windows auxiliary
  server teardown stalled and the runner was interrupted. Do not claim clean
  smoke-runner exit. Mobile panel rendered/inspected with no horizontal overflow.
  Offline 24-combination Hannover verification retains unresolved inputs and does
  not search. Native synthetic integration demonstrates weighted graph agreement
  and successful ABIT*. See doc/iteration/iteration-008/part3.md and evidence.
- Changes remain local/uncommitted; no push, PR or merge. Keep source/terrain
  snapshots unchanged and excluded from Git. Parts 4/5 remain deferred.

### Iteration 008 Part 2 feature integration delivery (2026-10-06)

- PR #70 merged Part 2 into iteration/008 at `05c0db5` after all Windows/Linux
  backend and frontend jobs passed in Actions run `37465730389`. Reviewed local
  regression: 209 passed / one existing Windows permission skip; 22 Part 2 cases.
- Issue #69 is closed. Merged `feature/69-regional-constraints` was deleted locally
  and remotely; fetch/prune, branch -a and ls-remote confirmed cleanup. Keep iteration/008.
- Main delivery is tracked by PR #71 and requires all integration checks to pass.
  Its final main merge commit and CI results are reported in the final chat response.
- Part 2 is complete; Parts 3–5 remain deferred. Native terrain/source snapshots
  remain unchanged and excluded from Git. Earlier publication/pending notes are history.

### Iteration 008 Part 2 integration authorized (2026-10-06)

- User accepted Part 2 and authorized final review, commit/push and integration
  through feature -> iteration/008 -> main PRs after successful CI.
- Final review fixed native GHSL point/line queries on cell edges to include both
  neighbouring cells; added an independent boundary regression. Area-weighted region
  and corridor results remain unchanged. Required checks run on the reviewed source.
- Final reviewed backend regression: 209 passed / one existing Windows permission
  skip (63.38 s); Ruff lint/format pass. Previous frontend lint/build and offline
  source evidence remain applicable. Remote Windows/Linux/frontend CI gates both PRs.
- Keep original study/terrain data local and excluded from Git. Deliver Part 2 only;
  Parts 3–5 remain deferred. Retain iteration/008 and clean the merged feature branch
  after confirming integration/synchronization. Earlier local-only notes are history.

### Iteration 008 Part 2 local delivery (2026-10-06)

- User authorized Part 2 implementation. Milestone 7 / Issue #69 was created
  before `feature/69-regional-constraints`, based on existing `iteration/008`.
  Part 1 main delivery is confirmed locally at PR #68 merge `cea5b0e`.
- Implemented offline indexed fixed-AGL constraints, explicit timed scenario,
  building-height/clearance policies, original geometry diagnostics, compatible
  vertical-reference checks and source-signature/evidence-scoped zone decisions.
  Point, full motion, polyline and endpoint connectors share the same checks.
- Native terrain: bounded 2 km requests, up to three workers, checksummed WCS
  originals/metadata, explicit verified resume and complete-marker gating. Full
  `data/hannover-part2-terrain-v1` completed 120/120 tiles (1,314,968,709 TIFF bytes),
  covering the complete study region. A server 502 after 86 tiles was recovered
  with two-worker resume. Earlier MHH one-kilometre probe remains separate evidence.
- Complete conservative terrain windows retain NoData and 4,000,000-pixel query
  limits; NHN is not implicitly MSL. Known terrain does not establish 3D clearance.
- GHSL native region/corridor/crossed-cell queries and SVG/cell-GeoJSON inspection
  are independent of routing cost. Existing soft building max-overlap/background
  semantics and risk/distance weights 0.9/0.1 are preserved through `RiskModel`.
- CLI: `terrain-fetch`, `study-prepare`, `study-check`, `study-population`.
  Read-only API: `/api/datasets/{id}/study` and `/study/population`. Frontend
  selectors/layer controls and regional algorithm integration remain Parts 3/4.
- 208 backend passes / one existing Windows permission skip; 21 new cases also
  passed after final bounds checks. Ruff, ESLint and frontend build passed. Native
  SVG rendered/inspected in installed Chrome without adding a dependency.
- Offline real verification forbade network access: 100/120 m scenarios (~37.66 /
  37.59 s), all eight addresses and three representative motions have known complete
  terrain support. All remain unresolved due to retained building/source uncertainty.
  Source reports one 282 m building, 162,010 polygon buildings without usable height,
  13 invalid geometries, 10 collections and 67 non-polygon building diagnostics.
- Regional population estimate ~666,980 (2020, uniform native-cell weighting);
  41,725 intersecting native cells, 20,415 known zeros, no missing support. Counts
  and native-plane area are distinct from full crop/geodesic study-area totals.
- Rules: `doc/rules/regional-constraints.md`; outcome/evidence:
  `doc/iteration/iteration-008/part2.md` / `part2-evidence.json`; operating guide
  and offline verification script in `doc/experiments/iteration-008/`.
- Part 2 is implemented locally, with no commit/push/PR/merge requested here.
  Issue #69 remains open for delivery. Original Part 1 study, terrain files and
  caches remain local and excluded from Git. Parts 3–5 remain deferred. Earlier
  Part 2 deferred notes below are historical.

### Iteration 008 Part 1 integration delivery (2026-10-06)

- PR #67 merged Part 1 into `iteration/008` at `f270ed7` after Windows/Linux
  backend and frontend CI all passed (run `37450930456`). Issue #66 is closed.
- Initial Linux CI exposed a few-ULP coordinate comparison; the regression now
  uses 1e-10 degree absolute tolerance while retaining independent coverage checks.
  Production code and saved coordinates were unchanged by this fix.
- Merged feature branch `feature/66-hannover-acquisition` deleted locally/remotely;
  fetch/prune, branch -a and ls-remote verified cleanup. Retain `iteration/008`.
- Main delivery is tracked by PR #68 and requires all integration checks to pass.
  The final main merge commit and CI results are reported in the final chat response.
- Part 1 is complete; Parts 2–5 remain deferred. Local source snapshots remain
  unchanged and excluded from Git. Earlier authorization/pending notes are history.


### Iteration 008 Part 1 integration authorized (2026-10-06)

- User authorized review and merging the published Part 1 into main through the
  existing feature -> iteration -> main PR workflow. Parts 2–5 remain deferred.
- Feature head before integration documentation: `e791783`.
- CI must pass on each PR before merge. Retain `iteration/008` as history and
  remove the feature branch only after confirming its merge and synchronization.
- Final PR/merge commits and cleanup checks are reported in the final chat response.
  Earlier publication-only restrictions below are historical.


### Iteration 008 Part 1 publication authorized (2026-10-06)

- User accepted Part 1 and explicitly authorized its commit and remote push.
- Publication branch: `feature/66-hannover-acquisition`; include implementation,
  tests, English plan, workflow guide and recorded validation evidence.
- Retain local source datasets and download caches outside Git. No application
  changes since the verified 187-pass delivery; only publication records updated.
- Push result and remote-head verification are reported in the final chat response.
  Pull request creation and integration merges are not included in this request.
- Earlier local-only statements below are historical delivery records.


### Iteration 008 Part 1 local delivery (2026-10-05)

- User authorized Part 1 implementation only. Milestone 7 / Issue #66 precede
  `iteration/008` and `feature/66-hannover-acquisition`; no commit/push/PR/merge.
- Completed `data/hannover-part1-v4`: eight verified address points, a 5 km detour
  allowance and 411.74 km² Hannover/Lehrte region. Default configuration and guide
  are in `doc/experiments/iteration-008/`; evidence in
  `doc/iteration/iteration-008/part1.md` and `part1-evidence.json`.
- `study-fetch/inspect/rebuild/configure` acquire, verify, rebuild offline and
  regenerate boundaries. Regional scope is explicit; legacy 25 km² queries remain.
- Overpass partial acquisition encountered repeated 504/timeouts. Optional bounded
  requests, recorded subdivisions and verified resume remain supported. Default
  OSM input is dated Geofabrik Niedersachsen PBF, with publisher MD5, SHA-256,
  original extract polygon and local GDAL selection; no new runtime dependency.
- Regional OSM tags are sparse JSON objects, not a wide null-filled dataframe.
  Real snapshot: 326,334 objects, 1,481 tag keys; 13 invalid geometries and 10
  GeometryCollections remain explicitly recorded for Part 2 treatment.
- DIPUL: all 31 advertised layers, 324 features; temporary layer returned zero,
  without claiming temporal/legal/NOTAM completeness. GHSL crop: 43,605 native
  cells, 21,935 known zeros, no NoData; values/masks match original ZIP exactly.
- Offline inspection verifies all 70 files. Raw-receipt offline rebuild succeeded.
  Regression: 187 passed / one existing Windows permission skip; Ruff, ESLint and
  frontend build passed. Evidence is local; source payloads remain excluded from Git.
- Part 2 must prepare constraints and bounded terrain/vertical-reference support.
  The source study is not yet a flight experiment or route-ready UI dataset.
  Parts 2–5 remain deferred; preserve inherited building risk/distance weights
  0.9/0.1. Configured altitude/speed: 100 m AGL / 30 m/s, ranges 100–120 / 25–35.
- All version-controlled iteration/project documentation is English.

### Iteration 008 planning draft (2026-10-05)

- Draft: `doc/plan/iteration-008.md`; pending user review, implementation not started.
- Scope: predefined Hannover/Lehrte region covering all eight supplied sites plus
  detour space; reproducible OSM/DIPUL/GHSL snapshots; fixed-altitude 2D routing
  at 100–120 m and constant cruise speed 25–35 m/s; listed origins/destinations.
- Retain the approved building risk/distance objective (0.9/0.1) in A*, Dijkstra
  and ABIT*. Distance-only is a comparison baseline. GHSL inspection is included;
  population costs/fusion remain deferred.
- User reaffirmed that all version-controlled iteration/project documents must
  be English. Draft translated accordingly; Chinese review text stays in chat.
- Iteration 007 historical plan preserved. No acquisition, application changes,
  GitHub objects, commit, push or merge performed during this planning session.

### Iteration 007 Parts 1/2 local delivery (2026-10-03)

- User authorized writing the Iteration 007 plan and implementing Parts 1/2 only.
- Shared planner adds explicit strict/research mode, readiness before native setup,
  separate preparation/planner timing and full ABIT* search budget after preparation.
- Research retains strict source data/cache integrity, obstacles, unknown terrain,
  boundaries, clearance and unscored polygon support. It explicitly assumes unresolved
  DIPUL applicability and polygon-only building risk; omitted non-polygon IDs remain
  in risk provenance. CLI/API/UI/comparisons/export carry the selected mode.
- Real 50 m Braunschweig weighted A*/Dijkstra demonstration succeeded (~2,997 m,
  objective ~316.333). Original screenshot endpoints also succeeded with native ABIT*
  at 3 s; their graph start connector crosses unscored way/49170599 and is explained.
- Strict real inputs remain unresolved. Source acquisition/legal applicability,
  updated mission scheduling and Part 3 are deferred. Saved dates are historical.
- Plan: doc/plan/iteration-007.md; evidence: doc/iteration/iteration-007/outcome.md.
- Remote feature-branch publication authorized on 2026-10-04. Local obsolete datasets
  braunschweig-demo, incomplete braunschweig-part1 and duplicated braunschweig-part1-osm
  removed; the latter GeoPackage matched v2/osm SHA-256 exactly. Kept v2 and the three
  independently useful synthetic/offline fixtures. Superseded Iteration 005 draft removed.
  Publication result is recorded in the final chat response. No PR or merge requested.


### Main delivery completed (2026-10-03)

- Accepted native planning, Part 3 controls and collapsible UI delivered through
  PR #62 -> PR #63 -> PR #64. Main merge commit: 31f4930.
- PR #63 and #64 Windows/Linux Python and frontend CI passed before merge.
- Issues #59, #60 and #61 verified closed as completed after main merge.
- feature/59-ompl-abitstar, feature/60-planner-controls and
  feature/61-collapsible-panels removed locally; the published feature/60 and
  feature/61 branches removed remotely. Remote refs pruned. iteration/006 retained.
- Local workspace synchronized to main, with no application changes during
  integration. Earlier pending-state sections below are historical.


### Accepted delivery integration (2026-10-03)

- User accepted the implementation and explicitly authorized remote merge.
- PR #62 merged UI into the planner branch at 65c7580; its Windows/Linux Python
  and frontend CI passed. UI feature branch deleted locally/remotely.
- PR #63 integrates native Part 2, Part 3 controls and accepted UI into
  iteration/006 before the final main delivery PR. Earlier pending/uncommitted
  statements below are historical snapshots.
- No runtime behavior changed during integration; validation is recorded in
  part3-validation.md and ui-panels.md. Retain iteration branches as history.


### Explorer panel refinement (2026-10-02)

- Issue #61, assigned to Hunter3304 in Milestone 6, tracks the user-requested UI
  refinement. Branch `feature/61-collapsible-panels` builds on the published
  `feature/60-planner-controls`; parent integration is still pending.
- Six panels fold independently while the map remains available. Feature panels
  are always present, initially collapsed, manually expandable and both open on
  selection of any feature. Clearing selection collapses them.
- Distance hides only the three risk inputs; switching objectives restores
  values. Folding preserves inputs/results.
- ESLint and production build passed; 9 mocked browser tests and all 11 real API
  smoke tests passed. Mobile screenshot reviewed with no horizontal overflow.
- Evidence and operation: `doc/iteration/iteration-006/ui-panels.md`.
- UI changes are prepared for a separate PR into the parent planner branch; no
  integration merge or branch deletion has been performed.


### Feature-branch publication authorized (2026-10-02)

- User requested commit and remote push of the reviewed local implementation.
  Publication branch: `feature/60-planner-controls`, including the retained Part 2
  native dependency/adapter and Part 3 controls, comparisons, tests and evidence.
- PR creation and integration merges are not part of this push request. Earlier
  local/uncommitted statements below describe the 2026-10-01 validation state.

### Iteration 006 Part 3 local implementation (2026-10-01, latest)

- User authorized Part 3 and explicitly approved Issue #60 creation/assignment
  to Hunter3304 in Milestone 6. `feature/60-planner-controls` preserves all
  uncommitted Part 2 changes on the existing iteration/006 base.
- Shared planner controls power compatible CLI/API distance/risk requests and
  map controls/status/assumptions. UI exports the displayed snapshot without
  another solve; changing parameters invalidates results. Mobile reports wrap.
- Synthetic low-risk demo and four-planner comparisons independently verify
  endpoints/constraints/costs; report bounded native repeats, distributions,
  environment versions and unsupported per-task seeds.
- Native callback cycles fixed with weak ownership while retaining OMPL metric
  arithmetic. CLI native stdout is JSON, tested in a bounded subprocess.
- Measurements and separate real unresolved/timeout evidence are under
  `doc/iteration/iteration-006/`; see `part3.md` for operation and limitations.
- Validation: full backend regression 158 passed / 1 existing Windows symlink
  permission skip (44.16 s); after independent requested-endpoint verification
  tightening, all 8 planner-control tests passed (21.24 s), including injected
  cost/endpoint corruption. Ruff check/format passed. Frontend ESLint/build,
  9 mocked Chrome checks and 9 real API Chrome smoke checks passed (30.5 s).
  Detailed commands/evidence: `doc/iteration/iteration-006/part3-validation.md`.
- Changes remain local/uncommitted. No push, PR, integration merge, acquisition
  or branch deletion performed. Remote CI, Linux native runtime and a clean
  second Windows host remain unverified. Earlier sections preserve history.

### Iteration 006 Part 2 implementation (2026-10-01, latest)

- User resumed Part 2 after the verified native Windows route and requested
  README dependency instructions. Issue #59 created in Milestone 6 before
  `feature/59-ompl-abitstar`; iteration/006 fast-forwarded to main e54e245.
- Implemented `core/abitstar.py`: official C++ ABIT*, per-task native setup and
  callbacks, shared metric geometry/risk costs and admissible heuristics,
  cooperative budget/cancellation, explicit exact/approximate/timeout/unresolved/
  unavailable/failure outcomes, full final revalidation and cost recomputation.
  Saved-data entry point: `plan_risk_route(..., algorithm="abitstar")`.
- Optional `ompl-windows` extra now pins repository wheel `2.0.1+uas.1` by hash
  in uv.lock. Installed into backend venv. Wheel is ~4.7 MB, includes Boost DLL
  and licenses; vendor build-info and complete source patch record provenance.
  README records dependencies and `--extra ompl-windows` installation/use.
- Local validation: 151 backend passes and one existing Windows permission skip;
  Ruff check/format, frontend ESLint/build and nine mocked Chrome checks passed.
  Twelve new tests exercise actual native ABIT* and failure/concurrency contracts.
  Detailed validation/status in doc/iteration/iteration-006/part2.md.
  CI configured to exercise native Windows tests while retaining Linux baseline;
  remote CI, Linux ABIT* and a second clean Windows host remain unverified.
- Local changes are not committed/pushed/merged. Preserve all earlier unrelated
  HANDOFF additions. No Part 3 controls or real-data acquisition implemented.

### Official OMPL native Windows route (2026-10-01, latest decision)

- User explicitly deferred native Python ABIT* and requested plan revision first,
  then native Windows verification of official OMPL. The revised iteration-006
  plan supersedes both the Python route and earlier WSL proposal below.
- Verification record: `doc/iteration/iteration-006/part2-windows-verification.md`.
  Official 2.0.1 source pinned to `c509861210a63ec962bbec72c52823abc16b102e`;
  Nanobind submodules and build helpers prepared only under
  `D:/Aostfalia/tmp/ompl-windows-probe`. Project dependencies/venv unchanged.
- Actual CMake preflight failed for both VS 2022 (no Visual Studio instance)
  and Ninja (no C++ compiler). This is missing tooling, not demonstrated
  incompatibility of OMPL with Windows.
- Source audit confirms official C++ ABITstar exists but Python ABITstar is not
  registered in 2.0.1. The motion-validator last-valid overload also needs
  verification/repair. Binding patches are now compiled and runtime-tested.
- User explicitly approved MSVC/SDK installation. Microsoft-signed Build Tools
  installer returned 0 through UAC elevation; VS 2022 17.14.37710.0, MSVC
  14.44.35207 and SDK 10.0.26100.0 installed. No automatic reboot. Isolated
  vcpkg dependencies built successfully. Official C++ core and patched Python
  3.13 x64 extension compiled; wheel built and installed offline into a new
  isolated environment. ABIT* exact obstacle-detour solve passed in 3.0003 s,
  with custom geometry/cost/heuristic callbacks, last-valid checks, independent
  path/cost validation and immediate cancellation (0.000084 s).
- Patches, build/probe scripts, result and artifact SHA256 saved under
  `doc/iteration/iteration-006/windows-probe`; README now documents the added
  native build/runtime dependencies. Application venv and lock remain unchanged.
  Linux runtime and a second clean Windows machine remain unverified.
- Part 2 remains incomplete; no application adapter, new OS runtime, commit,
  push or merge. Preserve historical investigation notes and unrelated edits.

### Native Python ABIT* decision and survey (2026-10-01)

- User declined Linux runtime setup and explicitly authorized native Python
  ABIT*, requesting discovery of validated reusable implementations first.
  This supersedes the pending WSL proposal below; no runtime approval is needed
  for the selected native Python implementation. Part 3 remains deferred.
- Survey: `doc/iteration/iteration-006/part2-python-survey.md`. Reviewed three
  public Python candidates and academic Python baseline evidence. No reviewed
  candidate establishes a validated drop-in risk-weighted ABIT* implementation.
- Reproduced robotics-study/navigation_basic's six ABIT* tests on Windows Python
  3.13.13: 6 passed in 1.20 s with `-X utf8`; default GBK decoding fails before
  algorithm execution. Isolated checkout at `D:/Aostfalia/tmp/abit-research-navigation`,
  revision `a98698104edf66329a1fa5c4d6b4e07dc4397903`. No package installed.
- That candidate has simplified scheduling, distance-only objective, no time
  budget/cancellation and no identified redistribution license. Do not vendor it
  or claim formal correctness from six tests. Implement independently from the
  original ABIT* specification and reuse Part 1 cost/constraint functions.
- Plan updated for the explicit native Python decision. Application implementation
  remains outstanding; issue assignment must precede the Part 2 feature branch.

### Iteration 006 Part 2 dependency gate (2026-10-01)

- User authorized Part 2 implementation. Local main is `e54e245`, including
  merged Part 1 integration PR #58. Part 3 remains deferred.
- Actual native Windows CPython 3.13.13 OMPL 2.0.1 binary-install dry-run failed:
  no matching `win_amd64` wheel. Linux x86-64 cross-platform dry-run resolves,
  but actual Linux imports/ABIT* callbacks/solving have not been executed.
- No Docker executable found; WSL reports that it is not installed. No new
  runtime, package dependency, lockfile change or algorithm adapter was installed.
- Per the approved plan's dependency gate, prepared concrete WSL 2 / Ubuntu
  24.04 / Python 3.13.13 / OMPL 2.0.1 proposal for review in
  `doc/iteration/iteration-006/part2-runtime-gate.md`. Await runtime approval
  before host installation; Part 2 is not complete. Create/assign its issue
  before creating a feature branch when implementation resumes.
- Preserved pre-existing HANDOFF edits; this investigation is local documentation
  only, with no commit, push, PR or merge. Application code is unchanged.

### Open work — Real Braunschweig route validation (2026-09-30)

Part 3's search/UI/export implementation is delivered, but a validated route on
the real `braunschweig-part1-v2` data has **not** been achieved. The user requested
that this unfinished real-data status be recorded for continuation.

- The saved DIPUL snapshot contains only control zones, railway facilities,
  federal roads and nature reserves. It does not contain the temporary operating
  restriction layer. The existing global "Temporary restriction coverage
  unverified" reason is a preparation-policy uncertainty, not an observed ban
  across Braunschweig. Changing endpoints alone cannot bypass it: all real
  connections remain excluded by `block_unresolved`.
- Mission interval: 2026-10-01 10:00–10:15 Europe/Berlin, equivalent to
  08:00–08:15 UTC, civil scenario, 60 m AGL. No finding of "no applicable
  temporary restrictions" has been established for this interval and area.
- Next: verify current DIPUL capabilities/schema, query bounded temporary
  restriction geometry and inspect effective dates, activation schedules,
  vertical limits and applicability. Official documentation lists
  `dipul:temporaere_betriebseinschraenkungen` and
  `dipul:inaktive_temporaere_betriebseinschraenkungen`; the saved capabilities
  confirmed the former only. Verify the latter's actual availability and semantics
  before claiming coverage of inactive/future restrictions. Include all relevant
  published restrictions overlapping the mission interval, not merely those
  active at download time.
- Cross-check with an official DFS NOTAM briefing and relevant AIP supplements
  for the area/time/height. Preserve original responses, briefing references,
  retrieval time, query scope, source versions and checksums. Any coverage finding
  is limited to information published at the time of checking; refresh near the
  mission. This session inspected documentation and existing payloads only;
  temporary-layer acquisition, NOTAM verification and time-applicability
  implementation remain unfinished.
- Resolve the independent static-zone legal/scenario conditions and MSL terrain
  profile limitations as well. Verifying temporary coverage alone does not make
  every zone or connection permitted. Extend the explicit constraint model,
  test time/height interpretations, then select connected real endpoints and
  revalidate the final route. Do not silently mark unknown inputs permitted or
  promote a synthetic route to a real-source validated result.
- Official references: [DIPUL WFS/WMS layers](https://www.dipul.de/homepage/de/informationen/geografische-gebiete/wfs-wms/),
  [temporary restrictions](https://www.dipul.de/homepage/de/temporaere-betriebseinschraenkungen/),
  [DFS NOTAM guide](https://www.dfs.de/homepage/de/medien/ifr-vfr-informationen/vfr-informationen/21-10-2022-notam-von-a-bis-z/2823-notam-heftchen-neu-2022-web-ds.pdf?cid=hmg).

`synthetic-route-demo` occupies the geographic rectangle west 10.519, south
52.269, east 10.522, north 52.272 (EPSG:4326) in Braunschweig: approximately
205 m east–west by 334 m north–south, geodesic area 0.06836 km² (6.84 hectares).
Its OSM-like
features, population raster, terrain and restriction wall are generated test
data, not acquired observations. The optional OSM basemap is real map context
only. See `backend/src/uas_planner/route_demo.py` and `sample.py`.

### Delivered implementation and historical evidence

- Part 3 was authorized on 2026-09-30. Issue #51 in existing Milestone #5 was
  created before `feature/51-constrained-routing`, based on iteration/005
  synchronized to main. Implementation adds deterministic distance-only A*,
  Dijkstra verification, exact endpoint selection, final vector segment checks,
  explicit route outcomes and GeoJSON provenance export through core/CLI/API/UI.
  `route-demo` creates a separate synthetic experiment for successful search.
  Real Braunschweig inputs retain conservative `unresolved_input` behavior.
  See `doc/iteration/iteration-005/part3.md` for reproducible operations and limits.
  Local gate: 110 Python passes, one Windows symlink-permission skip; 9 mocked
  browser checks and 6 real-stack checks passed; Ruff check/format, ESLint, build
  and diff whitespace checks passed. Real 100 m CLI returns unresolved_input;
  synthetic 50 m detour is 276.222 m and 200 m gives no_path_on_grid.
  Feature PR #52 passed all three CI jobs in run `36747282565` and merged into
  iteration/005 at `dc04c01cdd6a60b87c9203eccc664398dad14693`. Issue #51 is closed.
  Feature ancestry was confirmed in synchronized iteration/005 before deleting
  the local/remote feature branch; fetch/prune, branch -a and ls-remote verified
  cleanup. Main integration PR #53 delivered Part 3 at
  `a097e4b7c1233a38399ffefe0e819b4cfe05df4c` on 2026-09-30. PR run
  `36747782585` and iteration push run `36747776576` passed all three jobs.
  Main merge run `36748035762` also passed all three jobs.
  Final delivery documentation is tracked by Issue #54. Retain iteration branches
  and v0.3.0. Restart backend, refresh frontend and select `synthetic-route-demo`
  for successful routing, or `braunschweig-part1-v2` for explicit unresolved data.

- Iteration 005 Part 2 is delivered to `main` through PR #48 at
  `8815f8c10f787b38fc8644691855851b7a5d344d` on 2026-09-30.
  PR CI run `36737388087` and iteration push run `36737380659` passed all
  Windows/Linux Python and frontend checks. Issue #46 is closed in Milestone #5;
  documentation follow-up is tracked by Issue #49.
  Main merge CI run `36737709390` also passed all three jobs. README records
  the delivered Part 2 scope, operation, validation and cold preparation time.
  Feature branch `feature/46-grid-constraints` was created from `iteration/005`
  after issue assignment and synchronization to main's Part 1 maintenance.
  Implementation had already been prepared locally. The user authorized the
  Part 2 handoff workflow on 2026-09-30; Part 3 was deferred at that delivery.
- Part 2 adds configurable EPSG:25832 cells (50 m default, 10,000 maximum),
  area-weighted native GHSL estimates, conservative DIPUL diagnostics, candidate
  connections and exact endpoint connectors. No routing or flight permission.
  MSL checks across cells/segments remain unresolved because center terrain
  samples cannot bound the profile. Temporary coverage/legal applicability
  remains unresolved and `block_unresolved` excludes every connection.
- Part 2 validation covers population conservation, missing support, exact
  endpoints, metric lengths, source/config cache invalidation, integrity rechecks
  and a zone crossed between centers. Browser tests cover grid rebuilding,
  cell/connection inspection, invalid input and real-snapshot mobile layout.
- Restart the backend and refresh the frontend, select `braunschweig-part1-v2`,
  enable Constraint grid and click a cell. Real 50 m preparation: 3,809 cells,
  14,867 candidate edges, all unresolved; cold preparation about 35 seconds
  locally. At 100 m: 978 cells, 3,726 edges, about 10 seconds. Endpoint coordinates
  remain [10.505, 52.254] and [10.54, 52.273]. Source snapshots are unchanged.
- Feature PR #47 merged into `iteration/005` at
  `b5be7732ee6df183fb58646b9c0e76555c233dfa`. CI run `36736745505` passed
  Windows/Linux Python and frontend checks. Issue #46 was explicitly closed.
  Its feature branch was deleted locally/remotely after confirming ancestry in
  the synchronized target; fetch/prune, branch -a and ls-remote confirmed cleanup.
  Local validation: 96 Python tests passed, one symlink-permission skip; 9 mocked
  and 5 real-stack browser tests, Ruff lint/format, ESLint and build passed.
  Retain iteration branches and v0.3.0. Part 3 route search was deferred at that delivery.

- Iteration 005 Part 1 is delivered to `main` through sprint PR #39 at
  `1469af7ded55782cf1c67fded3b2c7b8c60e50e9`. Feature PR #38 merged into
  `iteration/005` at `89796b130f6d31ed7efcdfa0200427fafa3b1a6d`.
  Issue #37 is closed in Milestone #5. Part 2 was subsequently authorized;
  Part 3 remains deferred.
- Post-merge feature branch cleanup is complete: the user explicitly authorized
  deletion, the exact commit was confirmed in `iteration/005`, and local/remote
  references were pruned and checked after removal.
- Approved experiment: civil, bounds (10.50, 52.25, 10.545, 52.277), 60 m AGL,
  2026-10-01 10:00–10:15 Europe/Berlin, GHSL 2020 estimate. Full details and
  reproduction commands: `doc/experiments/part1.md`.
- Real snapshot: `data/braunschweig-part1-v2`, with a matching OSM snapshot under
  `osm/`. Original tiny samples remain unchanged. First failed terrain snapshot
  remains in `data/braunschweig-part1` for diagnosis; do not use it for the demo.
- GHSL original ZIP/native window, bounded DIPUL WFS responses/schemas and LGLN
  DGM1 terrain are preserved with checksums. Independent UI layers and location
  height inspection are implemented; no routing or constraint evaluation.
- Terrain response omits NoData and its WCS metadata gives an incorrect unit.
  Explicitly use the official product's -9999 NoData and metres NHN/DHHN2016;
  preserve and document the original metadata. DIPUL coverage is partial and
  temporary restrictions, validity, buffers/applicability remain unresolved.
- Large-area UI verification exposed excessive empty OSM tag expansion. API
  reads now use compact tag dictionaries; experiment display omits absent tags,
  while legacy responses and all original downloads retain their prior contract.
- Local validation: 85 Python tests passed, one Windows symlink-permission skip;
  9 mocked browser tests and 12 repeated real-stack smoke runs passed; Ruff,
  ESLint and production build passed. PRs #38 and #39 passed Windows/Linux
  Python and frontend CI; the main merge commit also passed all three jobs.
  Real-data Chrome inspection succeeded with no page errors, and original GHSL
  ZIP values equal saved-window values at both endpoints.
- Known non-failing dependency warnings: Starlette/httpx and Rasterio/Affine.
- Restart the backend and refresh the frontend; select `braunschweig-part1-v2`.
  Use GHSL/DIPUL switches and Inspect start/end. External originals are local-only;
  existing download buttons continue to export OSM only.

### Historical planning and previous iteration notes

- Latest scope update (2026-09-29): user excluded SORA from this iteration and
  requested algorithm options plus three delivery parts. Draft now separates
  (1) data/independent layers, (2) grid/constraints, (3) shortest-route demo.
  A* for planning and Dijkstra for verification are now user-confirmed.
  Their planned contract is recorded in `doc/rules/routing-algorithms.md`;
  implementation remains deferred.
  Planning-only changes; no adapters, routing code or remote objects created.

- Latest planning decisions (2026-09-29): AGL height, with ground elevation and
  corresponding aircraft altitude displayed; user-configurable 2D grid default
  50 m; first planner optimizes distance under constraints. Draft updated.
- Height display requires an additional terrain-elevation source and verified
  vertical datum. Source choice and numeric AGL/time remain unresolved. Population
  optimization is a later extension; implementation is still deferred.

- Follow-up on 2026-09-29: user confirmed GHSL + DIPUL as first sources, with
  altitude/time fixed initially and potentially optimized later. Implementation
  remains explicitly deferred pending discussion.
- Read relevant Ramke thesis sections and recorded proposed sequencing, spatial
  model and unresolved decisions in the former Iteration 005 draft (removed on
  2026-10-04 after being superseded by `doc/plan/iteration-005.md`). At that time
  no milestone/issues/branches were created.
- Created the Chinese six-source PDF report at
  `D:/Aostfalia/praxis/datasource/六项数据源评估报告_2026-09-29.pdf`.
- PDF validation: 9 pages, embedded Chinese fonts, 17 external reference links;
  rendered pages inspected, text bounds checked. Documentation diff whitespace
  checks passed. No application tests run because application code is unchanged.

- 2026-09-29: user requested assessment of six external sources and a dedicated
  documentation folder. Added `doc/data-sources/` with overview, six source notes
  and an integration recommendation based on current official web material.
- This session is documentation-only: no new sprint, GitHub objects, acquisition,
  source adapter or routing implementation. Changes remain local and uncommitted.
- Key finding: current DIPUL documentation includes vector downloads, WFS and
  registered ED-318 API access. GHSL and DIPUL are first validation candidates;
  Droniq access remains conditional; SORA/EGRED are methodological inputs.
- Live payload validation remains pending. See assessment verification limits,
  including failed capabilities fetches and unverified latest EGRED revision.

- Iteration 004 implements independent explainable costs for building, highway,
  landuse and natural tags. User approved implementation and GitHub integration.
- Delivered to main through sprint PR #34 at
  `7d516065a05e807e26092db1c1c7e969e0211c90` on 2026-09-28.
- Feature PR #33 merged into iteration/004; implementation Issue #32 is closed.
  Feature branch was deleted locally/remotely, pruned and verified. Retain
  iteration/001 through iteration/004 as history.
- Feature PR CI run 36446412570, iteration push run 36446647516 and sprint PR
  run 36446678245 passed all Windows/Linux Python and frontend checks.
- Main push CI run 36446895517 also passed for the sprint merge commit.
- Final delivery documentation is tracked by Issue #35 in Milestone #4.
- Local validation: 66 Python tests passed, one Windows symlink-permission skip;
  9 mocked and 3 real-stack browser tests passed; Ruff, ESLint and build passed.
- Published release remains v0.3.0; Iteration 004 does not move its tag or create
  a new release. CHANGELOG records these capabilities under Unreleased.
- Existing saved datasets are unchanged. Analysis requires no new acquisition.
- See `doc/plan/iteration-004.md`, `doc/iteration/iteration-004/feedback.md`,
  and `doc/rules/independent-costs.md` for scope, verification and rules.

## Local commands and demonstration

- Install dependencies: `uv sync --project backend --locked` and `npm ci --prefix frontend`.
- Run tests: `uv run --project backend --locked pytest backend/tests -q`.
- Command help: `uv run --project backend --locked uas-planner --help`.
- Reload live sample: `uv run --project backend --locked uas-planner inspect data/braunschweig-demo`.
- Sample files: `data/braunschweig-demo/features.gpkg` and `metadata.json` (excluded from Git).
- GitHub CLI: `D:\Aostfalia\app\GitHubCLI\bin\gh.exe`, version 2.101.0. Normal `gh auth login` was completed by the user; use normal CLI authentication and never print or persist credential values. No global PATH change was made.
- See README and `doc/iteration/iteration-001/feedback.md` for commands and limitations.

## Agreed architecture

- One repository with clearly separated `frontend/` and `backend/` directories.
- Frontend: React, TypeScript, Vite, and Leaflet.
- Backend: Python, FastAPI, and a reusable Python research core.
- Frontend and backend run separately. The frontend calls the backend through HTTP APIs.
- The Python core must not depend on the frontend or FastAPI; experiments can call it directly.
- Initial geospatial stack: OpenStreetMap, OSMnx/Overpass, GeoPandas, Shapely, and pyproj.
- Initial storage: GeoPackage, GeoJSON exports, and JSON metadata.
- Local development with VS Code; GitHub provides version control and automated checks.
- Default language for code, project documents, issues, and pull requests: English.

## Required workflow

1. Read this file before starting work and verify it against the actual repository state.
2. Discuss each new sprint plan with the user before creating the sprint.
3. Record the agreed plan in `doc/plan/iteration-NNN.md`.
4. Represent each sprint with a GitHub Milestone and an `iteration/NNN` integration branch.
5. Create each Issue and assign it to its Milestone before creating its feature branch.
6. Create feature branches from the corresponding iteration branch.
7. Validate changes and merge feature pull requests into the iteration branch. Close the corresponding Issue explicitly if necessary; retain its history. Immediately delete the merged feature branch both locally and on GitHub, following the mandatory cleanup procedure below.
8. Validate the complete sprint and merge the iteration branch into `main` through a pull request.
9. Prepare sprint feedback in `doc/iteration/iteration-NNN/` and update README before the sprint merge. Record post-merge facts or further feedback through a documentation update as needed.
10. Update this file at the end of every work session, including incomplete or blocked sessions.

### Mandatory post-merge branch cleanup

- Applies to every merged feature branch and temporary documentation/fix branch, including the branch used to change this document.
- Verify that the intended PR is merged before deleting its source branch. Never delete a branch with unmerged work merely to make the branch list shorter.
- Switch to the target branch and synchronize it, delete the source branch on GitHub, and delete the corresponding local branch.
- Run `git fetch --prune origin` to remove stale remote-tracking references.
- Verify both `git branch -a` and `git ls-remote --heads origin`. Do not report cleanup as complete based only on a PR merge or the local branch list.
- Keep `main`. Iteration integration branches such as `iteration/001` are separate from feature branches and remain historical references under the current convention; changing their retention requires an explicit user decision.
- For squash merges, Git ancestry alone may not mark the local feature branch merged. Confirm the merged PR and synchronized changes before deleting that local branch.

## Documentation locations

- `doc/data-sources/`: external data/methodology assessments and integration options.
- `doc/plan/`: agreed sprint plans.
- `doc/iteration/`: sprint outcomes and retrospectives.
- `doc/decisions/`: architecture and technical decisions.
- `doc/research/`: literature notes and experiment methodology.

## Open questions and pending decisions

- Iteration 004 implementation is delivered. Further feature work requires a subsequent agreed plan.
- Runtime baseline is approved and validated: Python 3.13.13, Node.js 24.14.1, npm 11.11.0, uv 0.11.6. Git is 2.45.1.windows.1.
- OSMnx may retry after service backoff without an overall deadline; Ctrl+C cancels acquisition. HTTP timeout is not a total execution limit.
- Geometries are complete source features, not clipped. Invalid geometries are retained and counted. Unknown tags are preserved as JSON-compatible values.
- Acquisition timestamps may describe a cache read, not the original source download/edit. Source snapshots require preserving the local dataset.
- Frontend and read-only API are implemented. Acquisition remains a CLI operation; refresh the UI after saving new data.
- The current API loads and verifies complete small datasets per request; large-data performance remains future scope.

## Session outcome

- Added independent tag-cost core/API and category switching in the explorer.
- Original features/downloads and dataset schema remain compatible. Historical
  paper obstruction flags are distinct from numeric costs and current regulation.
- Unknown values use explicitly marked provisional cost 2. No undocumented rule
  was added to classify natural=tree as natural=wood.
- Expanded-area acquisition was canceled at the user's request and not resumed.
  Basemap imagery is context; moving the map does not acquire analysis features.
- All current changes were prepared locally before remote tracking was established;
  Issue #32 was created before the feature branch. The plan records this sequence.
- Do not stop user-owned development services. Browser tests use 8011/5174/5175.
- Restart the backend after updating, then refresh the browser. In Cost category,
  select Buildings, Roads & paths, Land use or Natural features and enable its map.
- Known dependency warning: Starlette deprecates the current httpx TestClient
  integration. It does not fail the verified tests.

## Start the interface

Run from the repository root in two terminals:

```powershell
uv run --project backend --locked uvicorn uas_planner.api.app:app --host 127.0.0.1 --port 8000
npm --prefix frontend run dev
```

Open http://127.0.0.1:5173. Dataset files are local and excluded from Git. See README for acquisition and verification commands.

For a network-free example after installing dependencies: `uv run --project backend --locked uas-planner sample --output data/offline-sample`. Existing directories are not overwritten. Test with `npm --prefix frontend run test:smoke`.

- Follow-up Issue #42 addressed the Part 1 UI timeout on the 31,496-feature
  local snapshot: the tag-analysis response is ~85.5 MB and measured 26.2 seconds.
  Frontend request timeout was raised from 30 to 120 seconds with no backend or
  data contract change. ESLint and the production build passed locally; the
  response duration and size were measured against the saved experiment API.
- PR #43 merged to `main` at `063905eed8254ea9816686696b3ec5453be34301`.
  GitHub Actions run `36693434334` passed. Issue #42 closed with the merge.
  Branch `fix/42-large-dataset-timeout` was deleted locally and remotely, then
  pruned; `git branch -a` and `git ls-remote --heads origin` confirmed cleanup.

## Iteration 006 Part 1 (2026-09-30)

- User approved `doc/plan/iteration-006.md`, authorized Part 1, and requested calculation rules under `doc/rules/`. Parts 2 and 3 remain deferred.
- Milestone 6 / Issue #56 precede `iteration/006` and `feature/56-risk-weighted-routing`, based on main `42db227`.
- Confirmed: metric units; centreline intersection length times risk; buffered point/motion intersection collision checks; initial risk/length weights 0.9/0.1.
- Verified existing OSM acquisition, 0–4 building/tag classifications, EPSG:25832 grid and distance-only A*/Dijkstra. Reuse them rather than importing the archive wholesale.
- Approved: building-only first objective, maximum score in overlaps, explicit background assessment policy, safety-distance default 0 m with configurable positive clearance. Population and cross-layer fusion deferred.
- OMPL Python 3.13 Windows/Linux compatibility remains unverified and is an implementation dependency gate. Real-data constraint uncertainty remains unchanged.
- Implemented core: `risk.py`, `risk_routing.py`, weighted A*/Dijkstra in `routing.py`; documented calculations in `doc/rules/risk-weighted-routing.md`. Existing CLI/API/UI remain distance-only defaults; Python entry point is `plan_risk_route`.
- Prepared risk models verify saved OSM before cache access; signatures include source/rules/manifest/grid/CRS/weights/background/clearance. Final route costs and full geometry are rechecked.
- Local validation: 139 Python tests passed, one Windows permission skip; Ruff, ESLint and frontend build passed. Six real-stack browser cases passed and Playwright exited successfully after stopping its test servers during Windows teardown.
- Saved real `braunschweig-part1-v2` at 100 m remains `unresolved_input`; four in-boundary building objects have unsupported non-polygon geometry, explicitly recorded without invented footprints. Synthetic 100 m returns `no_path_on_grid`; use finer cells for successful demos.
- Saved synthetic 50 m succeeds for weighted A* and Dijkstra: 276.22166570077525 m, risk-length 71.90458069004399, objective 92.33628919111712, explicit background 0 assumption.
- Part 1 implementation and local validation are complete. On 2026-10-01 the user explicitly authorized publication and merges to `Hunter3304/uas-mission-planner`. Feature PR #57 merged into `iteration/006` at `02ef32a5c0035b83749e996b78f8d63273ac4093` after all three CI jobs passed in run `36836063414`. Issue #56 is closed; the merged feature branch was deleted locally/remotely after verified ancestry, followed by fetch/prune, branch -a and ls-remote checks.
- Main integration is tracked by PR #58. Its initial CI run `36836528007` and iteration push run `36836402950` passed all three jobs. This delivery record follows the same existing iteration/PR; no additional documentation issue or branch is created.
- Existing 51-line real-route handoff addition predates this task and is preserved unstaged; it is excluded from this task's commit. No OMPL dependency, population objective, new acquisition or weighted UI controls implemented.
