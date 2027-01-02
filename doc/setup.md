# Advanced setup and project reference

The [Hannover quickstart](../README.md) covers a fresh installation and first
route. The sections below cover optional runtimes, source acquisition, and
the planner's operational controls.

## Windows x64 native ABIT*

Install the optional [patched Windows wheel](../backend/vendor/README.md)
and run the backend with the same extra. The Microsoft Visual C++ runtime
must be available.

```powershell
uv sync --project backend --locked --extra ompl-windows
uv run --project backend --locked --extra ompl-windows uvicorn uas_planner.api.app:app --host 127.0.0.1 --port 8000
```

Keep `--extra ompl-windows` on subsequent `uv sync` and `uv run` commands so
they retain the optional solver. Use A* or Dijkstra on macOS and Linux.

## OpenFlightMaps

The independent [OFM page](http://127.0.0.1:8000/ofm) is served by the backend.
It uses one complete `.ofm/<snapshot_id>/` snapshot under the data root and
has its own dataset selector. See the [OFM import and acquisition guide](experiments/iteration-011.md).
The same backend serves [interactive API docs](http://127.0.0.1:8000/docs).

## Regional routing

The pedestrian objective integrates `E` along the route using 150 m cells
and a 100 people/km² reference density. The entire path uses the Berlin
departure window. Display matching estimates in the **Outdoor pedestrians**
map panel. See the [exposure model and objective](plan/iteration-017.md).


Switch **Routing mode** to **Existing planning** for the regional `risk` and
`distance` objectives. In this mode, enable **GHSL — population risk (250 m)**
to display population classes. Use **Include population** to add a separately
weighted population term to the `distance` objective.

The regional `risk` objective uses a **fixed 150 m fused cost grid**.

```text
J = 0.15 × building + 0.15 × land use + 0.15 × roads
    + 0.45 × population + 0.10 × route length
```

Each risk component is integrated as score × travelled metres. The three OSM
categories contribute equally to OSM risk; OSM and population each supply half
of fused risk, then the objective combines 0.9 × fused risk + 0.1 × length.
Population is mandatory and weights are fixed in `risk`. Background 0 is an
explicit assumption for unscored OSM cells, not observed absence of risk.

`distance` retains its optional, separately weighted 250 m population term.
The **150 m fusion grid**, **250 m population display** and configurable
**A*/Dijkstra search spacing** serve different purposes. Increasing search
spacing does not change the fusion resolution. ABIT* searches continuous space
and does not use graph spacing. See the [fused-risk rules](rules/paper-risk-routing.md)
and [population rules](rules/population-costs.md).

### Planning time and resource limits

| Stage | Limit / behavior |
| --- | --- |
| Build an A*/Dijkstra graph, including an expanded corridor | At most **30 s per graph preparation**, also subject to the remaining request time and candidate-cell limit |
| Graph cost/connector preparation and A*/Dijkstra search | Share one deadline. Pedestrian mode uses 30 s in the website. Existing planning defaults to 3 s with a 60 s maximum |
| Native ABIT* solve | Pedestrian mode defaults to 30 s and allows up to 120 s. Existing planning defaults to 3 s and allows up to 60 s. The remaining request time also bounds native search |
| Entire regional backend request | **300 s**, including source/cost preparation and flight-interval checks |
| Browser wait for a regional route response | **310 s**; other API calls retain 120 s |

These limits are independent. Setting Search budget to 60 s does **not** extend
the 30 s graph-preparation cap. `Expanded preparation refused (preparation
exceeded 30 seconds)` means a wider retry graph could not be prepared in time;
it does not establish that no route exists. Increase **Grid spacing** explicitly
(for example, 250 → 500 m) and retry. If 500 m still exceeds the cap, preparation
needs investigation on that machine; increasing only Search budget or the total
request limit cannot remove that cap. Coarser grids can miss narrow passages.
The fixed fusion surface and population preparation also have bounded work;
300 s is an outer ceiling, not a promise that every stage receives 300 s.

### Route logbook

The regional and saved-experiment planners record each solve automatically,
including unsuccessful attempts, in `.logbuch/route-plans.sqlite3` under the
backend data directory. The web/API and offline route commands share this file
when they use the same `UAS_DATA_DIR`. It stores inputs, outputs, status and
timings. A storage failure appears as an error in the route workflow.

Open `route-plans.sqlite3` in a local SQLite browser. `route_runs` shows each
attempt and its full request and result. `route_evidence` exposes route IDs,
geometry, edge IDs, versions, the applied seed, budgets, and failure reasons.
`route_artifacts` links a `run_id` to the pedestrian data and the graphs actually
searched. Use `search_order` when one run used multiple graphs.

```sql
SELECT role, search_order, status, version, manifest_path, exposure_window, detail
FROM route_artifacts
WHERE run_id = '<run-id>'
ORDER BY role, search_order;
```

Resolve `manifest_path` relative to the directory containing the SQLite file.
Under `artifacts/pedestrian/`, each version includes walking paths, ordered
segments, the 150 m cells, all seven M0 windows, and the demand ledger. Generate
it with [pedestrian data preparation](experiments/iteration-016.md). A route
using an older prepared exposure snapshot can log an unavailable A1 bundle
until the matching model data is prepared. Under `artifacts/flight-graphs/`,
each version includes nodes, edges, and their exposure-grid intersections where
applicable. Back up `.logbuch` as a directory to retain the references and data.

New pedestrian bundles also include `walking_origin_allocations.parquet` and
the effective destination cap, distance decay exponent, selection strategy,
and attractiveness rule in `manifest.json`. Follow the manifest reference for
the exact rules used by a run. `walking_paths.parquet` carries the raw
`destination_attractiveness` count before distance decay and normalization.
Use `--max-destinations` and `--artifacts-only`
with `study-pedestrian-prepare` to publish a separate A1 bundle for comparison.

Choose **ABIT\*** and fill **Random seed** with an integer from 1 through
4,294,967,295 to use that seed. Leave the field empty to generate a seed for
the attempt. The route API accepts `random_seed`, and `study-route` and
`experiment-route` accept `--random-seed`. The result and Logbook record the
applied seed, including when a later solve times out. A fixed seed controls
sampling. A wall-clock budget can stop the run at different iterations.

Regional API submissions can set both `X-UAS-Experiment-ID` and
`X-UAS-Case-ID` to group a benchmark and distinguish cases. Repeated
submissions keep separate run IDs and attempt numbers. Export a batch with
the following command. `runs.csv` includes failures, while `routes.geojson`
contains successful route geometries. Both files use `run_id` to join records.
Treat the local SQLite file and exports as planning data when backing up or
sharing them.

```sh
uv run --project backend --locked uas-planner logbook-export --experiment-id my-batch --output my-export
```

The [Iteration 018 benchmark](iteration/iteration-018/outcome.md) uses this
logbook for a reproducible Hannover route comparison.

## What loads automatically?

Source acquisition is done beforehand by CLI or by copying complete snapshots.
Opening a page does not download missing source datasets.

| Trigger | Data loaded or prepared |
| --- | --- |
| Open explorer / select Hannover | Dataset metadata, terrain catalog, lightweight study bounds and eight-site catalog |
| Regional map opens, pans or zooms with saved OSM enabled | OSM cache summary and bounded overview/object requests; the full regional OSM collection is not sent to the browser |
| Street basemap enabled (default) | Online OpenStreetMap tiles; independent of the saved OSM snapshot |
| Valid departure, endpoints, terrain and scenario inputs, with a scenario layer enabled | Automatically prepared OSM/DIPUL constraint layers and height checks using study + terrain; before routing, the interval is provisional |
| Enable GHSL population display | Derived 250 m population class layer from the study's local GHSL raster |
| Click Plan regional route | Verified source/terrain preparation, cost model, search and flight-interval reassessment; no route is computed on initial page load |
| Open `/ofm` / select a snapshot | OFM catalog, selected snapshot metadata, airspaces, aerodromes and diagnostics; object details load on selection |

After installation and acquisition, disable **Street basemap** for offline use.
Saved vectors, terrain, planning and OFM work from local files. OFM uses no online
street tiles. Its **Download offline preview** exports a standalone HTML view
that also works without running the backend.

## Artifact-based pedestrian planning

Select **Artifact-based pedestrian planning** in the Hannover regional panel.
Use **Check available artifacts** to preview which steps can be reused, then
submit the route. **Use existing artifacts** starts from the closest
compatible E, D or configured A1. **Build from source** generates a separately
versioned H0–B2, directed network and A1 before running the downstream stages.
The source build uses the repository checkout and its WP1 network builder.

The default reference is `A1_Hannover_K20_S50_directed_v1.zip` with version
`81d2878df96146cb656d016f12169f3d365e2ec2abbbbd7b9a8cd8049f2f5212`.
Place the verified archive in
`<data-root>/.regional-planning/hannover-part1-v4/` or specify it in that
directory's `inputs.json`. All registration paths are relative to the data
root. The workflow discovers compatible Parquet artifact bundles by type
and version in `<data-root>/.logbuch/artifacts/`. A compatible self-contained
D or E can be used without installing its upstream A1 ZIP. The stored
lineage must identify the selected A1 and the configured full facility and
M4 settings.

Set `a1_version` to the full version of an installed A1 bundle to use that
baseline for new reuse runs. For the verified local Hannover replay, use
`36c5ac5536a324ff7d2251d4f3b642c7bfc2a2a15b9fb06b73ca2c01a71716ea`
with its matching `b9ff681d…` network and downstream bundles. Select the
original version above to return to the historical baseline. Existing jobs
keep the version recorded at creation. With no configured version or
installed reference A1, a successful source preparation supplies the fallback
A1 for subsequent reuse runs.

For source builds, register the boundary data and release. The application
uses the packaged H0–B2 rate CSV by default and validates any supplied rate
CSV against the archived B2 identity. To score facilities directly from the
reference A1, register its exact directed network bundle. A local
replacement network is usable for a newly generated A1. It cannot provide
attachment evidence for the original A1.

Use this layout for the registration file.

```json
{
  "reference_archive": ".regional-planning/hannover-part1-v4/A1_Hannover_K20_S50_directed_v1.zip",
  "boundaries": "research/municipal-boundaries.gml",
  "boundary_release": "Release ID from the boundary receipt",
  "profiles": {
    "E0-B2": {
      "path": "research/B2_selected_v1.1/E0",
      "manifest_sha256": "<approved E0 package manifest SHA-256>"
    },
    "E1-B2": {
      "path": "research/B2_selected_v1.1/E1",
      "manifest_sha256": "<approved E1 package manifest SHA-256>"
    },
    "E2-B2": {
      "path": "research/B2_selected_v1.1/E2",
      "manifest_sha256": "<approved E2 package manifest SHA-256>"
    }
  },
  "flight_graphs": []
}
```

The B2 package paths refer to the directories containing their manifests.
The default E0 uses the packaged MiT data and needs no B2 timing package.
Choose **Dynamic weighted sum** and enter the distance budget and weights to
return one route. The score uses distance and traversal exposure divided by
100 people/km². A capped search reports the best candidate it found.
New dynamic weighted-sum results also offer **Route playback**. After the
traversed windows load, play or seek on the Europe/Berlin flight clock. The
drone marker and exposure layer follow that clock, including within-edge
window changes. Exit playback to return to manual window selection.
For dynamic optimization, the web worker can build and validate a
local flight graph when a matching graph is unavailable. The preparation
preview shows the assessment interval and required E windows. The worker
keeps generated graphs and exposure screens in its own local cache.
To reuse an independently accepted schema 3 graph, register it with
`path`, `acceptance` and `acceptance_sha256` under `flight_graphs`.
Its mission and exposure screen must cover the selected inputs. For
reference scoring, `walking_network` may point to a verified
bundle directory. A missing input is reported by the planning preview.
[Flight graph compatibility](flight-graph-interface.md).

Run the local API with one server process for the planning queue. Completed
stages survive a page reload or API restart. Retry an interrupted run to
resume from its recorded artifacts. The GeoJSON export includes run and
artifact identities and, for arrival-aware routes, window transition times
and positions. If Windows blocks publication of a completed source-built A1,
the run retains the staged bundle and retry attempts publication again.

## Configuration and troubleshooting

The backend reads `data/` by default. To use another location, set this in the
**backend terminal before startup**; place the study, terrain, `.pedestrian-exposure`, and `.osm-display` under
that same root. OFM uses `.ofm` when configured.

**PowerShell:**

```powershell
$env:UAS_DATA_DIR = 'D:/uas-datasets'
```

**macOS/Linux:**

```sh
export UAS_DATA_DIR="$HOME/uas-datasets"
```

When preparing OSM there, pass the actual study path, for example
`uas-planner study-osm-prepare D:/uas-datasets/hannover-part1-v4` with the same
`uv run` prefix as above. The default cache location is the study's sibling
`.osm-display` directory. Dataset names use at most 100 ASCII letters/digits,
underscores or hyphens and must start with a letter/digit. Refresh the explorer
after adding a dataset.

Vite proxies `/api` to port 8000. For another backend port, change uvicorn's
`--port` and set this in the **frontend terminal before starting Vite**:

```powershell
$env:UAS_API_URL = 'http://127.0.0.1:8001'
```

On macOS/Linux, use `export UAS_API_URL='http://127.0.0.1:8001'` instead.

Open OFM on that backend port too. These variables are read from the process
environment; this setup does not require an `.env` file.

| Symptom | Check / action |
| --- | --- |
| No saved datasets / Hannover absent | Download the [two quickstart bundles](../README.md#2-download-the-study-and-terrain), check `UAS_DATA_DIR`, then Refresh. |
| Saved OSM reports `not_prepared` or `stale` | Run `study-osm-prepare` for the selected study; use `--refresh` after source/rule changes. |
| Terrain selector missing or awaiting catalog | Check root and `terrain.json`; retain every referenced tile. The MHH probe is not a full-region replacement. |
| Scenario layers waiting | Enter departure, choose available terrain and valid endpoints, and leave at least one scenario layer enabled. |
| No local OFM snapshots | Check `{data_root}/.ofm/{snapshot_id}/ofm.json`; copy the whole snapshot or run `ofm-fetch`. |
| `planner_unavailable` / `No module named 'ompl'` for ABIT* | On macOS/Linux select `astar` / `dijkstra`; a compatible native OMPL installation is not provided or verified. On supported Windows x64 Python 3.13 install/retain `--extra ompl-windows`, then restart the backend. |
| `Graph cost preparation exceeded the search deadline` | Increase Search budget from the 3 s default toward 60 s and/or increase graph spacing; graph cost work shares this deadline with search. |
| `Expanded preparation refused (preparation exceeded 30 seconds)` | Increase Grid spacing; 60 s search and 300 s total limits do not override the separate 30 s graph cap. See planning limits above. |
| Cannot reach data service | Check backend terminal and `/api/health`; verify Vite's proxy target. |
| Backend `/` says Not Found | Open port 5173 for the explorer or backend `/ofm` for OFM. |
| Basemap unavailable | Disable Street basemap; local saved data remains usable. |
| Snapshot fails verification | Inspect it with the matching CLI command; restore missing/corrupt originals. Do not edit checksums to bypass verification. |
| Port 8000 / 5173 occupied | Check for an existing project server; reuse it or stop it with Ctrl+C in its terminal. |

## Acquire source data

Internet access to the source services is required. The committed
[Hannover configuration](experiments/iteration-008/hannover-study.json)
defines the eight sites, study bounds and source parameters. No API key is
configured for this workflow.

First acquire the regional OSM + GHSL + DIPUL study:

```sh
uv run --project backend --locked uas-planner study-fetch --config doc/experiments/iteration-008/hannover-study.json --output data/hannover-part1-v4 --cache .cache/source-downloads
uv run --project backend --locked uas-planner study-inspect data/hannover-part1-v4
```

This uses a dated Niedersachsen Geofabrik OSM extract, GHSL GHS-POP R2023A
(2020, native 100 m, tile R3_C19) and DIPUL WFS layers. The original PBF alone is
about 483 MiB. Services must still offer the configured products; newly acquired
responses may differ from the existing snapshot. For exact historical
reproduction, use Option A.

If the dated PBF is unavailable, the committed
[Overpass configuration](experiments/iteration-008/hannover-overpass.json)
can be supplied to `--config` with a **new** output directory. This fetches a new
OSM snapshot and does not reproduce the dated extract. See the
[source acquisition guide](experiments/iteration-008/README.md).

Next acquire terrain for exactly the same study bounds and prepare OSM display.
In **PowerShell**:

```powershell
$studyConfig = Get-Content doc/experiments/iteration-008/hannover-study.json -Raw | ConvertFrom-Json
uv run --project backend --locked uas-planner terrain-fetch --bounds $studyConfig.bounds.west $studyConfig.bounds.south $studyConfig.bounds.east $studyConfig.bounds.north --output data/hannover-part2-terrain-v1 --workers 3
uv run --project backend --locked uas-planner study-osm-prepare data/hannover-part1-v4
```

In **macOS/Linux bash or zsh**, use the same bounds from the configuration:

```sh
study_bounds=($(node -e 'const b=require("./doc/experiments/iteration-008/hannover-study.json").bounds; console.log([b.west,b.south,b.east,b.north].join(" "))'))
uv run --project backend --locked uas-planner terrain-fetch --bounds "${study_bounds[@]}" --output data/hannover-part2-terrain-v1 --workers 3
uv run --project backend --locked uas-planner study-osm-prepare data/hannover-part1-v4
```

Finally acquire one independent OFM snapshot:

```sh
uv run --project backend --locked uas-planner ofm-fetch --cycle 2610 --output data/.ofm/hannover-2610-new
uv run --project backend --locked uas-planner ofm-inspect data/.ofm/hannover-2610-new
```

`2610` is the historical example, valid from **2026-10-01 to 2026-10-29**;
it is not an automatically current cycle. Choose an explicitly available cycle
and matching folder name for another period. Re-fetching the same cycle can
return a different revision. The default OFM region is packaged with the backend,
so OFM alone does not require study or terrain downloads. See the
[OFM acquisition and offline import guide](experiments/iteration-011.md).

Acquisition commands require **new output directories**. For interrupted
`study-fetch` or `terrain-fetch`, repeat the identical command with `--resume`.
Completed snapshots cannot be resumed or overwritten; inspect them or choose
new output names. Resolve missing or failed downloads before use.

## Development

The independent Python core is shared by CLI and API; it does not depend on React
or FastAPI. Source is in `backend/src/uas_planner/` and `frontend/src/`.
Run these checks after code changes:

```sh
uv run --project backend --locked pytest backend/tests -q
uv run --project backend --locked ruff check backend/src backend/tests
uv run --project backend --locked ruff format --check backend/src backend/tests
npm --prefix frontend run lint
npm --prefix frontend run build
```

For browser tests, install Chromium once, then run the suites:

```powershell
Push-Location frontend
npx playwright install chromium
npm run test:e2e
npm run test:smoke
Pop-Location
```

On macOS/Linux, use `cd frontend` and `cd ..` in place of `Push-Location` and
`Pop-Location`. The browser suites use ports 5174 and 8011/5175. Add the Windows
OMPL extra to the Python check commands when verifying native ABIT* there.

- [Regional acquisition and CLI guide](experiments/iteration-008/README.md)
- [OFM acquisition, API and offline preview](experiments/iteration-011.md)
- [Map controls and source inspection](experiments/iteration-013/README.md)
- [Population display and routing](experiments/iteration-014/README.md)
- [Regional fused-risk objective](rules/paper-risk-routing.md)
- [Building-risk routing model](rules/risk-weighted-routing.md)
- [Planning modes and assumptions](rules/planning-modes.md)
- [Source attribution, access and methodology](data-sources/README.md)
- [Release history](../CHANGELOG.md), [development handoff](../HANDOFF.md) and
  [iteration records](iteration/)

This is a research prototype. Saved snapshots and integrity checks do not prove
current flight permission, complete temporary-restriction coverage or geographic
accuracy. Research uses explicit geometry, height and vertical-reference
assumptions; missing terrain and known obstacles remain constraints. OFM is an
independent inspection source and does not authorize or alter planned routes.
Preserve attribution and check recorded licenses before redistributing local
datasets or exported previews.
