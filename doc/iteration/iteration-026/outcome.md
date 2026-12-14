# Iteration 026 — D.2 destination-choice verification

## Reproducible runs

Run the following command against the verified spatial A1 directory. Use
`--model D0` or `--model legacy` for the other two configurations and
select a separate output root for each replay.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-weight `
  --a1-bundle <K20_S50-A1-directory> --output-root <M4-output-root>
```

The local candidate ZIP SHA-256 matched the D.3 benchmark manifest:
`633f95bb834cb0fbd522a99f8fe91afb1ea904be6abafd6b1ebb1527d92252c5`.
The A1 version was
`9a550b20b3b60a0d5607d0f625e7504ab70e2598b945863d1a960eb30633d262`.
The K20_S50 case has up to 20 destinations per origin, a 5,000 m network
limit and four equal-width distance bands with five nominal slots per band.

## Results

- M4 matched all 206,601 benchmark origin–destination keys, walking
  distances and OSM attractiveness values. The maximum absolute probability
  difference was `6.66e-16`. All three configurations assigned 516,728.86
  trips/day and reported 16,446.17 unassigned trips/day. The maximum
  per-origin deviation from a probability sum of one was `2.22e-16`
  across 10,572 assigned origins.
- The A1 replay used 533,175.04 daily trips and the benchmark used
  445,017.12. Reapplying the benchmark's per-origin daily demand to the
  replayed probabilities reproduced benchmark daily trips with maximum
  absolute difference `8.53e-14` trips/day.
- Explicit D0 reproduced the existing artifact version
  `91f2dcf9c0afc01b546cf9f60b37eb160c00a583ceb87873078654df63f82883`.
  The Iteration 025 facility-score A1 replay also reproduced version
  `9cc67415ae3746c9fa28b8c3ac9c0db6e5aec2ebcf41ea6a3ebced44ece5411f`.
  The bundled legacy configuration with the 0.5 km offset interpretation
  produced identical path probabilities and daily trips to D0. The source
  JSON leaves the offset unit unspecified.
- E0 accepted the saved M4 and D0 assignments. Targeted assignment,
  exposure and attractiveness tests passed (26 tests).

## Downstream route replay

Both O0 A* runs passed independent validation using the saved Iteration 023
Hannover scenario, endpoints `rheuma-podbi` and `mhh`, the same terrain,
and matched settings. Route metrics use the corresponding E0 exposure bundle.

| D model | Route length (m) | Exposure cost (m) | Objective cost (m) |
| --- | ---: | ---: | ---: |
| M4 | 3,706.85 | 3,385.78 | 3,417.89 |
| D0 | 3,706.85 | 3,415.24 | 3,444.40 |

Run summaries and verified bundles are under
`D:/Aostfalia/tmp/iteration-026-verify/`.

## O0 discrete planning interfaces

The discrete O0 path now builds the feasible graph, prepares static exposure
and objective scores, and calls the existing A* or Dijkstra search through
the route collection interface. The regional planner retains corridor
selection and the endpoint attachment policy. The route adapter retains
the single-route output and the existing final validation.

On the saved Hannover M4–E0 case, A* and Dijkstra each reproduced their
pre-extraction route geometry, distance (3,706.85 m), normalized exposure
cost (3,385.78 m), and objective cost (3,417.89 m). Both passed independent
route validation. This replay compared the exported route and costs.

The native ABIT* branch still uses its existing interface. The Windows
invalid-handle exception (`0xc0000008`) in the native pedestrian-routing
test also reproduced with the pre-extraction routing modules.

## Yao Yao's O adapters — first integration checks

`study-pedestrian-score-route` scores the same saved route under both
reference time policies. It reads a verified E bundle and accepts an O
`route.json` or WGS84 GeoJSON line geometry, a departure timestamp with UTC
offset, and speed in metres per second.

On the saved Hannover route and the local M4–E2 selected-v1.1 product, a
15:59:30 Berlin departure at 30 m/s crossed the 16:00 boundary.
Normalized exposure was 2,838.36 m in static mode and 2,683.17 m in
traversal mode. The upstream independent geometry overlay agreed with
both raw integrals to within `1.2e-9` people·m/km².

The static Pareto Python adapter reproduced the upstream epsilon reference
on a four-node graph. The two objective vectors were (2 m, 18 m normalized
exposure) and (5 m, 1 m normalized exposure). Weighted A* chose the same
path as the project search on this fixture. Sixteen targeted tests passed.
Mission-level approach selection and arrival-aware search integration
remain follow-on work.

## Frozen-graph arrival-aware command

The `study-pedestrian-arrival-aware` command loads a saved flight graph
and verified E bundle. It overlays directed edge geometry on the E grid
and retains the grid pieces in flight order. Decimal representations of
projected offsets, densities, speed and budget become exact fractions
for search. The command reports the requested method's actual search
mode, gate diagnostics, objective vectors and completion status.

The saved Hannover graph `2215290679411d372887e65567f4466921313f45a1ef97a1920605d955f5a0de`
and M4–E2 were replayed at 11:30 local time with 30 m/s speed, a
14,600 m distance budget and a 40,000-label cap. Monotone search completed
with six routes after generating 158 labels. All six agreed with the
independent traversal scorer. The reference run hit the label cap before
finding a route. Complete monotone/reference agreement was verified on
the synthetic cross-midnight fixtures, including the fallback case.

The command uses the recorded graph as a fixed route space. Mission
dispatch through `study-pedestrian-optimize` and reproduction of the
reported 4.59 to 5.01 jump remain separate work.
