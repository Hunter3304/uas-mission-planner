# Iteration 024 — Candidate paths and destination assignment

## Running D.1 and D.2

Run the commands from the repository root with a saved H bundle. D.1 accepts
`knn` (the default) and `stratified` through the same command and Python
interface. The example uses stratified K6, a 5 km limit, and the default
sampling seed of 42.

```powershell
uv run --project backend --locked uas-planner study-pedestrian-candidates `
  data/hannover-part1-v4 --demand-bundle <H-bundle> --strategy stratified `
  --max-destinations 6 --walk-limit-m 5000 --output-root <artifact-root>

uv run --project backend --locked uas-planner study-pedestrian-weight `
  --a1-bundle <A1-artifact-path> --model D0 --output-root <artifact-root>
```

Dijkstra determines walkable destinations and their shortest-path distances
within the limit. The stratified strategy samples from those destinations
without replacement within four equal-width bands. Each band has a 25%
candidate quota. For K values indivisible by four, remaining slots rotate by
origin. The selected destinations use the Dijkstra paths computed during the
search. The A1 manifest records the effective limits, candidate quotas, and seed.

The D.2 command reads the four A1 tables, verifies their checksums, and uses
the existing D0 Huff-type weighting. Its final assignment bundle records the
exact upstream A1 version and includes `walking_path_weights.parquet` with
`path_id` and `selection_weight`. The legacy `study-pedestrian-assign` command
continues to accept the original arguments.

## Hannover experiment results

See the [plan](../../plan/iteration-024.md) for all six stratified cases and
the two archived KNN controls. Both controls were repackaged into the D.1 A1
contract using their original candidate paths and segments. Each D.2 replay
matched the archived KNN `daily_trips` values exactly on every path.

Candidate coverage uses 10,940 snapped origins with positive demand as its
denominator, including origins without an eligible destination. D.2 distance
statistics use assigned daily trips as weights. The preliminary B2 reference
for Niedersachsen has 24.70% below 500 m, 28.04% at 500–1,000 m, 20.42% at
1–2 km, 20.31% at 2–5 km, 4.82% at 5–10 km, and 1.71% at 10 km or more.
The 2–5 km B2 bin crosses 2.5 km, so the survey share at or above 2.5 km is
bounded by 6.53% and 26.84% on these grouped data. D.1 uses B2 for distance
coverage diagnosis. D.2 applies the existing D0 weights, with the reported
1,799 m Hannover mean still pending verification of its survey definition.

## Archive verification

The campaign produced eight spatial A1 archives and eight corresponding final
D archives, including the two repackaged KNN controls. Archive names record
the strategy, K, and limit in metres. The equal-quartile variant includes
`stratified-equal` in its filename. The ZIP members match their manifest
checksums. D.2 preserves the A1 path attributes and ordered segments, verifies
the weight sum at each origin, and reconciles assigned and unassigned trips
against H0. The archive delivery contains only the stage ZIPs.

The final 10 km runs used a local accelerated implementation of the same
Dijkstra recurrence and node tie order. It called the repository's sampling
and path reconstruction logic and compared its results with the Python
search every 97th origin. The accelerated and Python A1 and D.2 artifact
versions matched for the full K6 comparison at 2.5 km and for both K6 and K20
at 10 km.
The standard CLI remains the portable way to reproduce the runs.

## Compatibility checks

The candidate and weighting tests include both command-line strategies,
arbitrary positive K quotas, exact band edges, insufficient candidates,
coverage reconstruction, and parity with the legacy weighted result.
The focused pedestrian and CLI run passed 57 tests with one API test
deselected. Ruff lint and formatting passed. The wider offline regression
run passed 175 tests before the equal-quartile revision. A full regression
pass remains unverified because native OMPL tests hung or terminated with
Windows exception `0xc0000008` in this environment.

Real E0 smoke commands accepted the replayed KNN K6 assignment and the
equal-quartile K6 assignment at 2.5 km. The active Hannover snapshot retained
SHA-256 `6cd96fd7bf0a76c23cc538c57b22c5be2c1ca1e0581ec49c3fb714cc54c010e8`.
The historical Iteration 022 artifact references resolved successfully.
