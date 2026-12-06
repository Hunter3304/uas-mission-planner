# Iteration 024 — Stratified walking destinations and weighted D assignment

Implementation plan with the equal-quartile revision approved on 5 December
2026. See the [outcome](../iteration/iteration-024/outcome.md) for run evidence.

## Scope

Add distance-stratified candidate destination sampling to D.1 for the saved
Hannover–Lehrte study `hannover-part1-v4`. Keep the existing network-nearest
KNN strategy as the comparison baseline. D.1 selects eligible destinations,
builds their shortest walking paths, and exports a spatial A1 bundle. D.2 uses
those candidates to calculate destination-choice weights and allocate trips.

## Candidate generation

1. Reuse the saved walking network, H0 origin inputs, OSM destination rules,
   node snapping, and path segmentation. The stratified strategy searches once
   per origin with Dijkstra up to the configured walking-network distance.
   Classify destinations by their shortest-path length and recover each
   selected path from the same search. KNN retains its nearest-first search
   and stops when K eligible destinations have been found. Both strategies
   exclude the origin node and count each reachable destination node once.
2. Provide both strategies through one independent D.1 entry point. The
   proposed CLI is `study-pedestrian-candidates`, with `--demand-bundle`,
   `--strategy knn|stratified`, `--max-destinations`, and `--walk-limit-m`.
   The Python entry point accepts the same strategy and options. Default to
   `knn`, `K=6`, and `2,500 m`. Select the strategy at run time, so users can
   switch between the two built-in methods by changing the option. Each
   strategy returns its chosen destinations, distances, and shortest-path
   information through the same interface. Both feed the shared path
   segmentation and A1 exporter. D.2 consumes the same A1 schema for either
   strategy. Preserve the existing D0 assignment entry point and historical
   bundle readers.
3. Use the fixed shares below as candidate quotas. Convert them to integer
   quotas with the largest remainder method, rotating tied remainders by the
   origin's sorted network node index. With K6, each band receives one slot
   and two rotating bands receive one additional slot. With K20, each band
   receives five slots. Sample uniformly without replacement within each
   band with a fixed reproducible seed and stable destination ordering.
   Record the effective seed and rounding rule in the manifest.
4. If a band contains fewer nodes than its quota, take all available nodes in
   that band and redistribute the unfilled slots by the same shares among
   bands with remaining candidates. Stop when K nodes have been selected or
   all reachable candidates have been used. Express each candidate's shortest
   path distance as a fraction of the configured walking limit. Use the same
   four proportional bands at every limit. The first three bands are
   left-closed and right-open. The last band includes the search limit.
   Changing the walking limit automatically scales the distance boundaries.
   Changing K recomputes the integer quotas from the same quota shares.

| Share of the configured walking-network limit | Candidate quota share | K=6 | K=20 |
| --- | ---: | ---: | ---: |
| `[0%, 25%)` | 25% | 1 or 2 | 5 |
| `[25%, 50%)` | 25% | 1 or 2 | 5 |
| `[50%, 75%)` | 25% | 1 or 2 | 5 |
| `[75%, 100%]` | 25% | 1 or 2 | 5 |

At a 2.5 km limit, the interior breakpoints are 625, 1,250, and 1,875 m.
At 5 km they are 1,250, 2,500, and 3,750 m. At 10 km they are 2,500, 5,000,
and 7,500 m. Record the ratios and effective boundaries in metres in the A1
manifest. The quota rule works with any positive integer K.

Berjisian and Habibian provide a pedestrian destination choice precedent for
stratified sampling. Rich and Mabit describe sampling alternatives by distance
bands relative to an origin in section 4.1. The cutoffs and quotas above are
the proposed Hannover experiment settings.
[Berjisian and Habibian (2019)](https://doi.org/10.1016/j.jtrangeo.2019.04.009) ·
[Rich and Mabit (2012), section 4.1](https://journals.open.tudelft.nl/ejtir/article/download/2946/3135/8226#page=10)

## D.1 spatial A1 delivery

Publish four independently readable Parquet files and one shared manifest
from the H0 inputs and D.1 candidate paths. Preserve existing names, types,
units, null conventions, and join IDs for retained fields. Version the D.1
bundle separately from the legacy A1 and exposure products.

| File | Contents |
| --- | --- |
| `exposure_cells.parquet` | Grid IDs and WKB geometry, population, area, municipality allocations, and spatial coverage status and reason. Preserve the independent `uncertain_path_shelter` flag in the D.1 schema so D.2 can reconstruct its coverage table. |
| `walking_origin_allocations.parquet` | Cell and municipality shares, allocated population, walking origin IDs, and origin assignment status. The existing H0 `daily_trips` field describes demand at the origin before destination choice. |
| `walking_paths.parquet` | One row per origin and candidate node, with `path_id`, `origin_id`, `destination_id`, `destination_type`, `path_length_m`, and the raw `destination_attractiveness`. |
| `walking_segments.parquet` | Ordered path segments, cell IDs, segment lengths and offsets, and existing segment and shelter attributes. |
| `manifest.json` | Schema and input versions, study and source identities, coordinate system and units, strategy, K, distance limit, effective bands and quotas, seed, and file checksums. |

`destination_attractiveness` is the existing raw OSM attribute. D.2 owns
destination-choice probabilities, distance decay, per-origin normalization,
and path-level `daily_trips`. Demand ledgers, behavioral path profiles, and
windowed exposure are downstream products. Export D.1 before running D.2 or E.

## D.2 weighted D delivery

1. Read each saved D.1 A1 as the input to D.2. Verify its manifest and file
   checksums and use its origin demand, candidate paths, and ordered segments.
   Reuse the candidates and their paths directly from A1, so a saved A1 can be
   weighted in a fresh process without access to the walking graph or OSM files.
2. Reuse the existing D0 Huff-type weighting function with the current scale
   of 500 m and exponent 2 for every case. The score for a candidate is its raw
   attractiveness divided by `(1 + path_length_m / 500)^2`. Normalize scores
   within each origin and multiply by the corresponding H0 walking trips per
   day. Carry demand for unresolved origins or origins without candidates into
   the existing unassigned-demand accounting. Keep sampling quotas in the
   A1 provenance and use the same D.2 weighting rule for every candidate set.
3. Publish one final D assignment bundle per A1. Keep the existing assignment
   tables and schema, including `daily_trips` in `walking_paths.parquet`.
   Publish normalized choice weights in `walking_path_weights.parquet`, keyed
   by `path_id`, so each probability can be inspected without deriving it from
   the trip count. Bind the D manifest to the exact input A1 version and record
   the effective weighting rule and parameters. Verify the bundle through
   `load_assignment()` and the existing E input interface.

## Hannover experiments and baseline reuse

Use the unscaled SAE-based H0 inputs and the same saved Hannover–Lehrte study
and OSM data across six new stratified cases and two archived KNN controls.
Use the 2.5 km cases for matched comparisons with KNN at each K. Within each
stratified K, compare the 2.5, 5, and 10 km limits with fixed proportional
boundaries and fixed quota shares.

| Strategy | K | Walking-network limit | Archive condition suffix | D.1 source |
| --- | ---: | ---: | --- | --- |
| Stratified | 6 | 2,500 m | `stratified-equal-k6-2500m` | New run |
| Stratified | 6 | 5,000 m | `stratified-equal-k6-5000m` | New run |
| Stratified | 6 | 10,000 m | `stratified-equal-k6-10000m` | New run |
| Stratified | 20 | 2,500 m | `stratified-equal-k20-2500m` | New run |
| Stratified | 20 | 5,000 m | `stratified-equal-k20-5000m` | New run |
| Stratified | 20 | 10,000 m | `stratified-equal-k20-10000m` | New run |
| KNN | 6 | 2,500 m | `knn-k6-2500m` | Archived paths and segments |
| KNN | 20 | 2,500 m | `knn-k20-2500m` | Archived paths and segments |

The K6 control contains 61,260 paths in
`iteration-023/hannover-pedestrian-h0-b2-e0-k6.zip`. Its D0 source is
`bf9314747d9117527a424b97c5da3cbadfb656831ce654b127477218c083add9`.
The K20 control contains 200,675 paths in
`iteration-022/hannover-pedestrian-k20.zip`, version
`0ac006eb2f0aad5a389d59e6de7b599b3b48913420f9e497eedafe1446862838`.
Both archives are under
`D:/Aostfalia/praxis/78/Experiment/pedestrian-sensitivity/`. Their ZIP hashes
match the published experiment records. The study and OSM input checksums,
CRS, 150 m snap limit, 2,500 m walking limit, candidate rules, 18,574 grid rows
in the shared spatial columns, and 19,511 origin allocation rows agree. The
10,478 origins with candidates are identical. All 61,260 K6 candidates and their
1,066,562 ordered segments match the corresponding K20 records. Build the two
control A1 bundles from these archived spatial rows, with grid fields from
the saved H0 and D inputs as needed. Run the same D.2 weighting procedure on
all eight A1 bundles and compare the two control assignments with their
archived D0 path-level trip allocations.
[Iteration 022 K20 outcome](../iteration/iteration-022/outcome.md#verified-a1-bundles) ·
[Iteration 023 K6 outcome](../iteration/iteration-023/outcome.md#hannover-h0d0k6e0-b2-experiment-4-december-2026)

## Shared folders and archive names

| Shared folder | Deliverable | Archive naming |
| --- | --- | --- |
| `NIGHTFAST/D/D.1/` | Spatial A1 for each case | `hannover-d1-a1-<condition>.zip` |
| `NIGHTFAST/D/D.2/` | Final weighted D assignment for the corresponding A1 | `hannover-d2-<condition>.zip` |

For example, the stratified K6, 5 km case produces
`hannover-d1-a1-stratified-equal-k6-5000m.zip` and
`hannover-d2-stratified-equal-k6-5000m.zip`. Reuse the same condition suffix on the
paired archives, and record the actual strategy, K, and limit in both
manifests. Keep the table filenames within the archives stable.

## Acceptance

1. On a focused fixture, verify the quotas at K6 and K20, exact band edges,
   an empty band, insufficient total candidates, a disconnected destination,
   duplicate OSM features on one destination node, and reproducibility with
   the same seed. Verify the automatically scaled bands at 2.5, 5, and 10 km.
2. Run the same D.1 command twice on one fixture, changing only `--strategy`.
   Verify that both A1 bundles have the same schema, record the selected
   strategy in the manifest, and can be consumed by the same D.2 entry point.
   Verify that omitting the strategy selects KNN. Verify each Hannover A1
   bundle contains the five files in the contract.
   Check at most K unique candidates per origin, distances within the limit,
   consistent candidate-to-segment and origin-to-cell joins, and agreement
   between summed segment lengths and total path lengths. Confirm path fields
   are the D.1 spatial attributes listed above and verify all file checksums.
3. Check quota fulfillment within each run using its proportional bands.
   Compare the eight cases using common absolute distance bins, the share
   of origins with at least one candidate at or above 1 km and 2 km, and
   the share with fewer than K candidates, including origins with zero
   candidates. Use the same denominator for the comparisons. Show the B2
   weighted travel-distance reference alongside the candidate-space
   diagnostics and report survey mass beyond each experiment cutoff.
   Treat the reported 1,799 m mean as a D.2 reference pending verification
   of its survey population and distance definition.
4. For every D.2 output, verify that weights sum to one per origin with
   candidates, allocated trips reconcile with H0 after accounting for
   unassigned origins, and path IDs, distances, and segments match the
   originating A1. Report the resulting trip-weighted distance distributions
   separately from the D.1 candidate counts. Verify numerical parity with the
   two archived KNN assignments.
5. Record the paired archive versions, checksums, and comparison results in
   `doc/iteration/iteration-024/`. Verify that existing D0 entry points, saved
   artifacts, and the active planner snapshot still resolve as before.
