# Iteration 030 — Pedestrian and flight module migration

## Code layout

The isolated `iteration/030` worktree starts at `main` revision `09f9243`.
The H command and combined preparation call the H implementation under
`uas_planner/pedestrian/demand/`. Rate and municipal input handling lives in
`inputs.py`, demand adjustments live in `adjustment.py`, and H estimation and
the standalone entry point live in `estimation.py`. The H bundle schemas,
class, reader and writer live in `pedestrian/artifacts/demand.py`. The old
Python module paths forward to the corresponding modules, including for
existing callers that replace module bindings in tests.

The default walking-rate CSV moves with the H package. Its bytes and
configured checksum match the previous resource. The H model and artifact
schema retain version 1. The provenance binding records `built-in-h0-v2`
for the relocated implementation, and validation supports the original
`built-in-h0-v1` source paths for historical bundles.

## Verification

| Check | Result |
| --- | --- |
| Hannover H before and after | The same frozen study and GHSL crop, 18 November VG250 boundary, bundled rate CSV and default demand factor produced 18,574 grid rows and 19,511 municipal demand rows. `grid.parquet` and `demand.parquet` match byte for byte. The result is 445,017.11989462597 daily departures. |
| Hannover H lineage | Baseline bundle `291501282f0d9d73ac5fb741149d0a737cac0e5ff85a59c466d87372601bf79f` and migrated checkout bundle `d3f2be03d8d108261ce4b3098ce59860b66eff48ec60ffc8ceaaeb368b772ebc` both verified. The version differs because the source and execution evidence changes. |
| Compact directed H → A1 → D | Both candidate strategies produced the same table schemas and values for their two distance-limit cases. The weighted D0 fixture also matched. Comparison covers the Parquet data and schema fields. Fixture provenance includes the respective producer and input bundle versions. |
| Historical Hannover packages | The accepted directed A1 ZIP `81d2878d…` passed full artifact provenance verification. The physical A2 `f2bca8ba…` loaded through the existing schema 3 reader. These are checks on saved packages. |
| Installed wheel | An offline wheel installation found the rate CSV at the packaged H path and verified its checksum. Running the H CLI from that installation outside a Git checkout reproduced both Hannover Parquet checksums. The source checkout run supplies the Git-bound producer evidence for directed A1. |
| Focused regression | The same 82 tests passed before and after the migration, covering walking rates, H and D/E artifact handling, directed A1 generation, and provenance. |
| Lint | Ruff passed for the backend source. |

## Historical Hannover H0 replay with the December source

Recovered `Hannover-H0-B2-qualification.zip` from the NIGHTFAST share. The
archived H0 bundle `35e5ce75…` matched the manifest and all five member
digests referenced by the accepted A1. The archived source study, GHSL crop,
walking-rate CSV and VG250 response matched the recorded digests. Both local
runs used the historical H0 settings and boundary release string.

| Comparison | Result |
| --- | --- |
| Windows main control → Windows `iteration/030` | `grid.parquet` and `demand.parquet` match byte for byte for 18,574 grid rows and 19,511 cell–municipality rows. Both runs yield 445,017.11989462597 daily trips. The branch bundle `17699078…` passed artifact verification. |
| Historical macOS H0 → Windows `iteration/030` | All table keys, coverage states and null positions match. Maximum daily trip difference per cell–municipality share is `1.83e-9`. The total is lower by `1.38e-8` trips/day. The 207 geometries with different WKB have a maximum Hausdorff distance of `7.84e-8` m, giving a different grid identity. |
| Historical macOS H0 → Windows main control | The same differences occur before the H migration. The historical producer used revision `92c29c9`, macOS ARM64, Python 3.13.16 and a different PROJ database digest. The Windows comparison controls for the migration and does not isolate a single cause of the historical differences. |

Use the verified archived `35e5ce75…` bundle when the original H0 identity is
required. The local rerun is a newly versioned output. Regeneration of the
accepted A1 and Yao's external experiment invocation remain pending.
[Historical source record](../../architecture/downstream-run-lineage.md#hannover-directed-a1)

## Walking network migration

The walking access and floor rules, directed movements, physical arcs, OSM
inputs, and origin and facility attachment now live under
`uas_planner/pedestrian/network/`. The versioned graph reader lives in
`pedestrian/artifacts/network.py`. The WP1 script at its documented path
still selects the study, decodes its PBF, and publishes the bundle. It calls
the package for graph construction. The archived V1 and V2 scripts still
provide the geometry and movement policies used by that workflow.

The existing imports of `core.pedestrian_access`,
`acquisition.pedestrian_network`, and `acquisition.pedestrian_directed`
resolve to the relocated functions. New network and directed A1 execution
records identify the relocated source layout. The verifier still checks
historical records against their original source paths. Network schema and
graph policy identifiers retain their existing versions.

| Check | Result |
| --- | --- |
| Frozen Hannover network | Rebuilt with the original PBF and GeoPackage through the documented WP1 command. The new bundle `fcaf51ac…` and the saved local Windows control `b9ff681d…` have byte-identical `decoded_topology.json`, `walking_network.json` and `validation.json`. The graph includes 439,339 physical arcs from 90,842 source ways and 280,388 source nodes. New provenance verifies under the relocated source layout. |
| Fixed-input network and A1 fixture | Building again from the same study files produced three byte-identical network payloads. The A1 CLI used the same saved H bundle with each network version. All five A1 tables matched on schema fields, row order and values. The new A1 provenance verified. |
| Candidate strategy fixtures | The before and after runs agree on the five A1 tables for `knn` and `stratified`, each under both tested walking limits. |
| Historical artifacts | The pre-migration compact and Hannover network records and the accepted Hannover A1 ZIP `81d2878d…` still pass provenance verification. The local Hannover network control is version `b9ff681d…`. |
| Installed wheel | An offline install loaded the relocated network modules. The old imports resolve to the same functions and modules. |
| Regression and lint | 129 focused tests passed. Ruff and `git diff --check` passed. |

The full accepted Hannover A1 regeneration remains pending. The fixed-input
A1 test checks the network handoff on a compact fixture. The Hannover
comparison checks the full local network against its pre-migration graph.

## Destination selection and assignment migration

`pedestrian/destinations/` now contains candidate generation, candidate
selection, shortest paths and ordered segments, attraction scoring, and both
the legacy assignment and the saved-A1 weighting workflows. The A1 and D
bundle readers and schemas live under `pedestrian/artifacts/`. Shared access,
shelter and snapping helpers now live with the walking network, with the old
imports available to existing callers. The bundled M4 and legacy impedance
JSON files retain their package paths. Existing CLI options and model defaults
are used for all comparisons.

Directed A1 records the relocated D source layout in its execution evidence.
The verifier checks both the relocated and historical source layouts. Model
versions, artifact schemas, source inputs, and Parquet contracts retain their
existing settings.

| Check | Result |
| --- | --- |
| Fixed H and network → A1 | All five Parquet files match byte for byte. The new A1 passes provenance verification. The `knn` and `stratified` fixture comparisons separately match table values and schemas under both walking limits. |
| Fixed A1 → D | D0, M4 and legacy each produce six byte-identical Parquet tables before and after the migration, with equal demand ledgers and model settings. An installed wheel also loads the packaged M4 and legacy settings and produces matching outputs. |
| Hannover A1 → M4 | Both runs consumed the same local Hannover A1 `f7ed3fdd…`. All six Parquet tables are byte-identical across 200,024 paths and 23,640,142 segments. Both runs assigned approximately 425,926.7364 daily trips and recorded approximately 19,090.3835 unassigned trips. |
| D0 → E0 | The existing E0 CLI accepts both D0 bundles, with equal table schemas and values for all three outputs. |
| Historical A1 | The separate accepted Hannover A1 ZIP `81d2878d…` still passes provenance verification. |
| Regression and lint | 192 focused tests passed. The 37 pedestrian mode tests also passed when rerun with the mock targeting the relocated snapper binding. Ruff and `git diff --check` passed. |

The Hannover M4 comparison uses the frozen local alignment replay. The full
rebuild of the accepted A1 and Yao's external experiment invocation remain
pending.

## Full Hannover A1 replay on identical local inputs

Replayed the prior Windows Hannover A1 `f7ed3fdd…` from its exact study and
OSM inputs, H0 `1606964e…` and walking network `b9ff681d…`. The recorded
command matches the baseline. It uses stratified sampling, K20, a 5,000 m
walking distance limit and seed 42. The relocated producer wrote bundle
`59922e55…`. Both bundles passed provenance and table verification.

All five Parquet files and `validation.json` have identical SHA-256 digests.
This covers 18,574 grid cells, 19,511 origin allocation rows, 200,024 candidate
paths, 23,640,142 segments and 19,728,661 arcs. The bundle version records the
new producer and source evidence.

The accepted Hannover A1 `81d2878d…` requires original H0 `35e5ce75…` and
walking network `1f43ec1c…`. The H0 package is available and verified against
the A1 reference. Its receipt names `Hannover-IV3-evidence.zip` for the
original network. The original network was unavailable in the checked local
paths and NIGHTFAST share, so replay of that input pair remains pending.

## Full A1 replay with the archived H0 and local network

Both `main` and `iteration/030` used the archived H0 `35e5ce75…`, the same
locally built walking network `b9ff681d…`, and the same study and OSM bytes.
Both ran stratified K20 with a 5,000 m limit and seed 42. The published bundles
were `071222c0…` and `36c5ac55…` respectively. All five Parquet files and the
validation JSON match byte for byte. All 200,024 candidate OD pairs,
19,511 origin allocations and 18,574 coverage rows match, with a maximum
walking distance difference of 0 m.

The accepted A1 `81d2878d…` used the same archived H0, study, OSM and
settings with network `1f43ec1c…`. Compared with that reference, the local
run has the same 200,024 paths, with 173,245 shared OD pairs and 26,779 pairs
exclusive to each output. Among shared pairs, the maximum absolute walking
distance difference is `7.99e-9` m and the mean is `8.43e-10` m. Total and
per-share walking demand, origin IDs and cell coverage statuses agree.
The local output has 962 more segments and 20 fewer arcs. The same outcomes
occur on pre-migration `main`. With H0 now held fixed, these differences
remain in the comparison with the historical producer and network.

## Exposure migration

`pedestrian/exposure/` now contains E estimation, the MiT timing profiles,
joint and packaged profiles, and the historical A1 spatial accounting.
`pedestrian/artifacts/exposure.py` owns the E bundle schemas, verified reader
and writer. The previous Python module paths forward to the relocated modules.
The E CLI, API and downstream flight readers use the relocated interfaces.

| Check | Result |
| --- | --- |
| Full Hannover E0, E1 and E2 | Each pair used the same saved D assignment `8f032fdea34d…` and the same model-specific `B2_selected_v1.1` profile package. All six Parquet tables match byte for byte per model, including 130,018 density rows from 18,574 cells across seven windows. Model history, coverage, profile assignments and people-minute accounting agree. |
| Built-in E0 | The same D assignment and built-in MiT profile produced three byte-identical Parquet tables, with equal window metadata and sensitivity outputs. |
| Historical E and A1 export | The existing E0, E1 and E2 bundles loaded. Exporting the same archived E2 and H through the existing A1 CLI produced the same bundle version `1ead5548…` and all seven table hashes matched. |
| Lineage | The frozen Hannover D assignment carries incomplete upstream producer evidence. Both E producers report the same partial lineage and verify the same input and output bytes. A compact D0 bundle with recorded lineage produced byte-identical E0 tables and retained recorded lineage. |
| Regression and lint | 161 focused tests, Ruff and `git diff --check` passed. |

The E comparisons use local platform entry points. Yao's external experiment
invocation remains untested.

## Flight graph and O migration

`uas_planner/flight/` now contains flight graph construction, assessment
intervals, full-horizon assessment, edge exposure, regional and pedestrian
routing, discrete and native solvers, O0 orchestration, and saved-graph and
saved-route replay. Existing Python import paths forward to the relocated
modules. CLI commands and API routes use the new imports. The graph and
assessment formats and their readers and writers remain under `storage/`.

| Check | Result |
| --- | --- |
| Schema 3 graph generation | The same compact study, full-horizon scenario and exposure screen yielded a byte-identical `assessment.json`. The new manifest records the relocated code identity. |
| Saved graph compatibility | The historical Hannover schema 3 A2 `f2bca8ba…` and schema 1 snapshot `22152906…` both loaded and passed their existing checks. |
| Hannover O0 | With fixed M4–E0 and the saved medical-route scenario, A* and Dijkstra both retained the same geometry, distance of 3,706.853502 m, exposure cost of 3,385.777645 m and objective cost of 3,417.885231 m before and after the move. |
| Native ABIT* | Separate Hannover processes applied seed `12345` and returned the same geometry, distance of 2,771.027313 m, exposure cost of 1,719.388173 m and objective cost of 1,824.552087 m. Runtime and callback counters varied. |
| Saved route and legacy graph replay | Static and traversal-time exposure scores match exactly. With the saved schema 1 graph and 40,000-label cap, both arrival-aware invocations used the same reference fallback and hit the cap with zero routes. The schema 3 synthetic suite also checks prospective replay and exact budgets. |
| Focused regression | 154 flight, routing, provenance and planning-control tests passed. Ruff and `git diff --check` passed. |
| Browser and real API smoke | Five Chrome tests passed against an isolated backend and frontend. They exercised weighted planning, ABIT* zero budget, route comparison, export, map endpoint selection and failure states. |
| Full backend suite | 713 tests passed and one was skipped. |

These comparisons use platform entry points and frozen local inputs. Yao's
external experiment command remains untested.

## Full Hannover physical A2 replay

Rebuilt the ten research-policy assessments for MHH to Limbach Lehrte using
the relocated `flight/full_horizon_graph.py`, the original recorded
configuration, and the same verified Hannover study and terrain files. The
replay ran each interval in its own batch and combined the new assessments
using the original batching procedure. The existing schema 3 publisher
verified the resulting bundle.

The reference `f2bca8ba…` and replay `fec247ba…` have byte-identical
`assessment.json` payloads with SHA-256 `009fccc2…`. Their manifests differ
only in `implementation` and `version`. All ten evaluation bindings and
per-interval graph summaries match. Both have 1,725 candidate nodes and
6,658 candidate edges. The common graph retains 1,725 nodes, 6,622 edges,
one connected component and 13 connectors at each endpoint. Both give the
same exact shortest distance of 13,511.377273437622 m.
