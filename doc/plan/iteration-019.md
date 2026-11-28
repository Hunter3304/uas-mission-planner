# Iteration 019 — Routing code organization and first-run setup

Planning baseline is `main` at `c2cc691`, the Iteration 018 merge. A new user
should be able to clone the repository, install its dependencies, download two
data bundles and plan a real Hannover–Lehrte pedestrian exposure route by
following the root README. The code reorganization must preserve all behavior
available in Iteration 018. See the [Iteration 018 outcome](../iteration/iteration-018/outcome.md).

## Behavior compatibility

Use `c2cc691` as the reference for the browser, API, and CLI. Preserve their
existing controls, defaults, dataset selection, input validation, and failure
behavior. Preserve all routing objectives, costs, algorithms, mappings between
inputs and results, and feasibility checks. Preserve the map layers, study and
OFM views, saved experiments, logbook, and exports. Existing datasets, caches,
and logbook files must remain usable with their current schemas and locations.
Use a copy of existing data to verify loading and appending to a logbook created
before the refactor. The two new bundles provide the same study, terrain, and
exposure snapshots used in the existing setup.

## Part 1 — Move legacy routing out of `core`

- Create `backend/src/uas_planner/legacy/` for the old risk and population
  routing implementations. Move the fused-risk objective and legacy-specific
  distance/population scoring there. Move any other code used exclusively by
  the historical routing implementations after tracing its callers.
- Keep the current pedestrian exposure model and its required shared search,
  grid, terrain, restriction, and flight-interval logic in `core`. Keep one
  implementation of shared helpers. In particular, exposure preparation
  already uses GHSL raster processing from `population_costs.py`. Keep that
  processing available to the current data pipeline and move only the old
  objective or display adapters where their callers allow it.
- Limit `core` to the current study routing path and the components it needs.
  Give standalone features such as the OFM preview their own package if they
  have no role in current routing. Preserve their existing behavior and move
  any associated package data with their implementation.
- Keep objective selection at the common routing entry point and delegate old
  objectives to the legacy package. Keep **Existing planning** in the browser,
  the existing route endpoints and request and response shapes in the API, and
  the current CLI commands, flags and defaults. Preserve `risk`, `distance`,
  and `distance` with optional population weighting, including the API/CLI
  behavior when the objective is omitted. Update internal imports and packaged
  resources as needed so both source checkouts and installed builds work.
- Preserve the Hannover browser default (**Outdoor pedestrian exposure**),
  A*, Dijkstra and ABIT*, both endpoint selection methods, the current scoring
  and flight-interval checks, and the Iteration 018 logbook and export behavior.

## Part 2 — Distribute two data bundles and rewrite README

| Bundle | Required contents after extraction |
| --- | --- |
| Hannover v4 | Complete `data/hannover-part1-v4/` study and its source files, plus the matching `data/.pedestrian-exposure/hannover-part1-v4.json` |
| Hannover terrain v1 | Complete `data/hannover-part2-terrain-v1/` dataset, including `terrain.json` and all referenced terrain tiles |

The current local `data.zip` includes the study and terrain but lacks the
pedestrian exposure snapshot. Include the prepared snapshot with the matching
study and verify its study checksum. Put working download links for both bundles
in the README and verify access without the maintainer's account. Show the
expected extracted directory tree, including the hidden exposure directory.
Generate the OSM display cache locally using `study-osm-prepare`. The quickstart
uses the prepared exposure grid directly, so users can complete it without
fetching MiD/BKG input files, rebuilding the exposure model, or obtaining an OFM
snapshot.

Organize the root README around one path from a fresh clone to the first route.

1. Clone the repository. Install the pinned tools or their documented
   compatible versions and the locked backend and frontend dependencies using
   `uv` and `npm`. Run the commands from clearly identified directories.
2. Download and extract both bundles. Show how to verify the study and locate
   the terrain and exposure snapshots. Include the command to generate the OSM
   display cache.
3. Start FastAPI and Vite in two terminals. Give the backend health URL, the
   browser URL and the expected result of each check.
4. Walk through the verified Iteration 018 A* smoke case. In
   `hannover-part1-v4`, select `hannover-part2-terrain-v1`, **Outdoor pedestrian
   exposure** and **A\***. Choose **MHH** to **MVZ Labor Limbach Lehrte** and set
   the simulated departure to **7 October 2026, 11:30 Europe/Berlin**. Use
   automatic duration, 100 m AGL, 30 m/s and the default distance and exposure
   weights of 0.1 and 0.9. Describe how to see the route and its exposure score
   and export GeoJSON. See the [verified case](../iteration/iteration-018/outcome.md#verification).
5. Add short fixes for missing datasets, archive nesting, missing exposure
   data or OSM cache, and selecting A* if native OMPL is unavailable. Put
   Windows x64 ABIT*, OFM, legacy routing and data regeneration after the
   quickstart or link to their existing documentation. Keep iteration and
   benchmark history in `doc/`.

## Acceptance

- Follow the final README from a clean clone and an empty data root, using the
  published bundle links and the documented commands. Check that both bundles
  extract to the stated locations and that the display cache builds locally.
  Use a fresh backend and frontend without native OMPL or any files from the
  development checkout. Check a Windows and a Linux or macOS setup and record
  the platforms actually exercised.
- In the browser, verify that the documented route succeeds, is drawn between
  the expected sites, and reports an assessed 10:00–13:00 exposure window,
  route length, exposure `E`, both effective weights and objective `J`. Check
  the exported GeoJSON's geometry and exposure metadata and confirm the route
  has a logbook record. Record the code revision, bundle checksums, inputs and
  results in `doc/iteration/iteration-019/`.
- Exercise **Existing planning** in the browser, `risk` through the regional
  API (with an explicit and an omitted objective), and `distance` with and
  without population weighting through `study-route`. Confirm that objective
  semantics, response fields and saved-experiment route entry points retain
  their existing behavior. Reuse the existing routing, exposure, population,
  and logbook tests to check both modes after the import changes.
- Run the same representative successful and failing requests on `c2cc691`
  and the refactored build with the same data and settings. Check HTTP and CLI
  statuses, diagnostics, response fields, constraints, geometry and scores for
  deterministic cases, and the contents of logbook records and exports. Ignore
  run-generated identifiers, timestamps and measured runtimes in comparisons
  of equivalent records. For stochastic ABIT*, verify the same objective,
  budget and validation rules and independently check any returned route.
- Run the repository's backend and frontend checks. Verify the current A*,
  Dijkstra and Windows native ABIT* planners with the existing smoke coverage.
  Verify that the map and OFM display and saved experiments still work. Resolve
  behavior regressions before merging the iteration.

## Delivery workflow

Use the [repository workflow](../../HANDOFF.md#required-workflow) when moving
into implementation. Track the routing refactor and the quickstart/data bundles
as two issues in the Iteration 019 milestone. Integrate via `iteration/019`
and record the clean-clone verification before the iteration PR to `main`.
