# UAS Mission Planner

Plan and inspect research routes in the Hannover–Lehrte study area. This guide
starts with a fresh clone and uses A* to run a route scored by outdoor pedestrian
exposure.

For regional route validation and saved-graph replay, see the
[mission and flight-graph interface](doc/flight-graph-interface.md).

## 1. Install the application

Install [Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/),
and [Node.js 24 with npm 11](https://nodejs.org/en/download). The repository pins
[Python](.python-version) and [Node.js](.node-version). `uv` installs the pinned
Python when needed. Run these commands in a terminal. The remaining commands
in this guide assume you are at the root of the cloned repository.

```sh
git clone https://github.com/Hunter3304/uas-mission-planner.git
cd uas-mission-planner
uv python install
uv sync --project backend --locked
npm ci --prefix frontend
```

Use `npm.cmd` in place of `npm` if Windows PowerShell blocks the npm script.

## 2. Download the study and terrain

| Download | What it contains |
| --- | --- |
| [Hannover v4](https://github.com/Hunter3304/uas-mission-planner/releases/download/hannover-data-v1/hannover-part1-v4.zip) | Hannover–Lehrte study, eight saved sites, OSM, GHSL, DIPUL, and the prepared pedestrian exposure grid |
| [Hannover terrain v1](https://github.com/Hunter3304/uas-mission-planner/releases/download/hannover-data-v1/hannover-part2-terrain-v1.zip) | Terrain manifest and all 120 DGM1 tiles |

Both ZIPs contain paths under `data/`. Extract both **into the repository root**,
keeping all files and the hidden `.pedestrian-exposure` directory. Replace the
archive paths in these commands with the locations of your downloaded files.

```sh
uv run --project backend --locked python -m zipfile -e "/path/to/hannover-part1-v4.zip" .
uv run --project backend --locked python -m zipfile -e "/path/to/hannover-part2-terrain-v1.zip" .
```

```text
data/
  hannover-part1-v4/
    study.json
    population.tif
    osm/
    raw/
  .pedestrian-exposure/
    hannover-part1-v4.json
  hannover-part2-terrain-v1/
    terrain.json
    dgm1-*.tif
```

Verify the study and generate the local OSM display cache. Terrain tiles and
the exposure snapshot are verified when used by the planner.

```sh
uv run --project backend --locked uas-planner study-inspect data/hannover-part1-v4
uv run --project backend --locked uas-planner study-osm-prepare data/hannover-part1-v4
```

Wait for `"state": "ready"` and `"verified": true` from the cache command.
The two bundles provide the data needed for the first route. The release page
lists the SHA-256 checksums and data attributions. [Hannover data release](https://github.com/Hunter3304/uas-mission-planner/releases/tag/hannover-data-v1)

## 3. Start the backend and frontend

In the first terminal, start FastAPI and keep it running.

```sh
uv run --project backend --locked uvicorn uas_planner.api.app:app --host 127.0.0.1 --port 8000
```

Open [the backend health check](http://127.0.0.1:8000/api/health). It should return
`{"status":"ok"}`.

In a second terminal at the repository root, start the frontend.

```sh
npm run dev --prefix frontend
```

Open [the dataset explorer](http://127.0.0.1:5173). The **Saved dataset** selector
should show `hannover-part1-v4` and the map should show the study area and saved
sites.

## 4. Plan the first route

In the regional route panel, enter the following settings.

| Control | Value |
| --- | --- |
| Routing mode | Outdoor pedestrian exposure |
| Selection method | Choose from saved sites |
| Origin | Medizinische Hochschule Hannover (MHH) |
| Destination | MVZ Labor Limbach Lehrte |
| Terrain dataset | `hannover-part2-terrain-v1` |
| Departure time | 7 October 2026 at 11:30, Europe/Berlin |
| Algorithm | A* |
| Distance weight / Exposure weight | 0.1 / 0.9 |
| Altitude AGL / Cruise speed | 100 m / 30 m/s |
| Horizontal / Vertical clearance | 0 m / 0 m |

Select **A\*** explicitly. The browser initially selects **ABIT\***, which
requires the optional Windows native runtime. The departure here is a simulated
timestamp for reproducing a historical research case.

Click **Plan regional route** and allow a few minutes for the first run. A
successful route appears on the map. The result reports the route length,
**Pedestrian exposure E**, **Objective cost**, and an assessed **10:00–13:00**
exposure window. Select **Export displayed result** to save the route as
GeoJSON, including its exposure metadata.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| The study or terrain is missing | Check the directory tree above for an extra `data/` nesting level. Retain the complete contents of both archives, then refresh the explorer. |
| The exposure layer is unavailable | Check `data/.pedestrian-exposure/hannover-part1-v4.json` and use the study and grid from the same archive. |
| Saved OSM reports `not_prepared` or `stale` | Run `study-osm-prepare` for `data/hannover-part1-v4`. Add `--refresh` to rebuild a stale cache. |
| `planner_unavailable` | Choose **A\*** or **Dijkstra** in the Algorithm selector. |
| The frontend cannot reach the backend | Check the `/api/health` URL and keep both terminals running. See the advanced setup guide for custom ports and data paths. |

## Optional workflows

- Select **Artifact-based pedestrian planning** for the directed Hannover A1,
  M4 assignment, four selectable exposure models and persisted planning runs.
  **Dynamic weighted sum** selects one route within the distance budget.
  **Route playback** moves the drone along that route and switches exposure
  windows at the recorded flight times.
  [Register planning inputs](doc/setup.md#artifact-based-pedestrian-planning).
- Windows x64 native ABIT*, custom data directories and ports, and the
  independent OFM page. [Advanced setup](doc/setup.md)
- Older `risk` and `distance` routing via the **Existing planning** selector.
  [Regional objectives and planning controls](doc/setup.md#regional-routing)
- Rebuild the outdoor pedestrian exposure grid from the public inputs.
  [Pedestrian data preparation](doc/experiments/iteration-016.md)
- Prepare versioned A1 bundles for different walking destination caps, with the
  GHSL origin allocation table, raw destination attractiveness on walking paths,
  and model rules in each manifest.
  [Independent A1 preparation](doc/plan/iteration-021.md#preparation-and-packaging)
- Run demand, destination choice, exposure, and route optimization as
  independent stages. Reuse a saved stage bundle when changing an input or
  model for a later stage. [Stage commands and examples](doc/iteration/iteration-023/outcome.md)
- Select nearest or distance-stratified walking destinations, export spatial
  A1, and apply destination weights from the saved A1 bundle.
  [D.1 and D.2 commands](doc/iteration/iteration-024/outcome.md#running-d1-and-d2)
- Find the Parquet bundles used by a run, inspect or reuse its ABIT* seed, and
  export recorded attempts.
  [Route logbook](doc/setup.md#route-logbook) · [Benchmark](doc/iteration/iteration-018/outcome.md)
- Run development checks and inspect the planner's rules.
  [Development and reference](doc/setup.md#development)
