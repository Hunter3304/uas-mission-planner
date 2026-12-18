# Iteration 029 — F04 verification

## Hannover replay

The facility-score D0 assignment
`9cc67415ae3746c9fa28b8c3ac9c0db6e5aec2ebcf41ea6a3ebced44ece5411f`
was replayed with the selected B2 E0 profile package and exported in the
A1 layout. All 206,601 path IDs, scores, and assigned trips matched the
source D table exactly, including 79,059 fractional scores. Both output
path tables used `float64`. A1 profile IDs matched the profiled E table.

| Output | Local verification version |
| --- | --- |
| E | `c83363e646aa73c85195d51ce99664813467bcbb469c8fb319f755dfb12615e1` |
| A1 | `a71ac24aef9bbdd70d7e352eef60238027ef54a7af689a16f3658796d1a08de9` |

The local outputs are under `D:/Aostfalia/tmp/iteration-029-f04/`.

The separate-score assignment
`ce579321d80435c7b4220a5d1bdda72fb97084da751f7497eca5cd3eb09c3b42`
also completed the E and A1 round trip. All 206,601 path IDs, integer
counts, and assigned trips matched D. Both manifests identify the source
D version and `destination_scores.parquet` as the weighting input.
The exposure and demand ledger tables matched the facility-score replay.

| Output | Local verification version |
| --- | --- |
| E | `cbb9e85b4457393da0dcc7fa01b81a17b20745305d68a11949858a3d81f15eb6` |
| A1 | `467ba4663f0de7bb1947af182706b4810d6c06421dad55864cd3119c09112a70` |

## Historical derivatives

A manifest scan of the local `tmp` and `outputs` trees identified 13
distinct historical E and A1 artifact versions with copied paths. None
declared a floating-score D source. The three audited historical B2 E
bundles loaded with the legacy integer schema. No historical replacement
was indicated by the scanned manifests.

## Regression checks

The 23 focused tests passed, including small E and A1 round trips for
fractional scores, integer counts, and empty floating path tables. They
also covered legacy manifest loading, unsupported declarations, and
type mismatches. Ruff lint and formatting checks passed for the changed
Python files. A separate regional-routing run hit the Windows native
ABIT* invalid-handle crash documented in the project handoff.

## F13 verified default for new H0 runs

The accepted SONIA directed A1 `81d2878d…` embeds H0 `35e5ce75…`.
The H0 receipt records `hannover-b2-walking-rates.csv` as the
explicitly supplied rate input. The verified source and the bundled
copy have SHA-256
`c7c3353dae5d0d24662791b9e000683dc66075d3e3bbfc1504c0ed622b896deb`.
New standalone H0 runs select the bundled CSV by default and verify its
digest before calculating demand. Explicit CSV and workbook overrides
remain available. The ten municipal rates are `0.6673575980556617`.
The 25 focused H0, comparison and provenance tests passed locally.

The archived positive comparison matched 10,940 origins. The municipal-rate
replay and historical D.3 differed at all 10,572 shared origins.
[Downstream run lineage](../../architecture/downstream-run-lineage.md)

## F06 local implementation and verification

The shared publisher checks declared lineage files in staging and
verifies all declared payload and lineage bytes before reusing a
published version. Reference creation uses the same content check.
A failed pedestrian reference is recorded as unavailable before the
run reports its storage error. Valid bundles retain their existing
content version.

Temporary bundle tests covered same-size data and lineage corruption,
two concurrent writers, interrupted staging, and a final bundle with
a missing payload. The focused run on the local checkout passed 17
tests. The implementation and tests overlaid on the published
`main` source passed 44 checks, including the Schema 2/3 flight graph
suite. The changes are local. The accepted research artifacts were
used as version references.

## F02 ABIT* process isolation and Windows diagnosis

The regional and saved-snapshot planners start a fresh spawned worker
for every native ABIT* solve, including each automatic-duration pass.
The parent retains the verified regional terrain and interval checks.
The worker sends coordinates back to that checker and applies the
request seed before constructing the planner. The parent records a native
exit, deadline expiry, cancellation and a completed search as distinct
outcomes. A controlled worker exit during setup preserved the exit
code, applied seed and terminal logbook result. The next request in the
same parent completed successfully. [Worker supervision](../../../backend/src/uas_planner/core/abitstar_seed.py)

A synthetic automatic-duration request forced a second search by
rejecting the first complete-interval check. Both passes applied seed
42 in different worker processes. The second pass completed the
request and the parent closed the terrain reader once.

The failing setup call leads into the OMPL native console output
handler. With Windows 11 build 26300, CPython 3.13.13 and the verified
`ompl-2.0.1+uas.1` wheel, pytest's file descriptor capture reproduced
`0xc0000008` with the project wrapper, the bare C++ planner and a call
to `OutputHandlerSTD.log` that created no planner. The logger-only
probe failed while writing a warning to stderr. The installed wheel's
source uses `_isatty(_fileno(stderr))` and `std::cerr` in that branch.
The eight installed native files matched the pinned wheel by SHA-256.
The faulting Win32 call remains undetermined. [Wheel receipt](../../../backend/vendor/build-info.json)

| Disposable process check | Observed outcome |
| --- | --- |
| Repeated wrapper setup under pytest FD capture | `0xc0000008` in two runs |
| Bare planner or direct console log under pytest FD capture | `0xc0000008` in each control |
| Direct console log with pytest Python stream capture | 80 passed |
| Bare planner under FD capture with the native output handler disabled | 80 passed |
| Wrapper setup with capture disabled | 80 passed |
| Three audited pedestrian weights in direct wrapper probes | 24 completed with each of the two seed and collection settings |

Production containment uses a fresh process with stable standard
streams and retains the pinned OMPL wheel and its warning threshold.
The two backend tests that exercise native callbacks directly also run
in disposable workers. The [capture probe](f02-native-probe.py) is
invoked explicitly in a separate process. The raw capture logs are under
`D:/Aostfalia/tmp/f02-native-diagnostics`.

The full Windows backend run completed with 500 passed and one
symlink-permission skip. It covered the three audited weight cases,
seeded CLI JSON output, automatic duration, uncooperative worker cleanup,
independent route validation and the discrete planner regressions.
The run log and JUnit report are under `D:/Aostfalia/tmp/f02-regression-final`.

### F02 Windows native file logging

Each Windows ABIT* worker installs OMPL's file output handler before
applying the seed or constructing the planner. The parent creates a
private temporary log for each solve, replays warnings through Python
logging after the worker exits, and removes the temporary directory.
The parent limits the replay to 65,536 characters and marks truncation.
The worker opens the file by its ASCII basename and restores the
original working directory before starting the solve. The Windows check
also covers a temporary directory with a Unicode name.

Under pytest file descriptor capture, the original console logger
reproduced `0xc0000008`. Using the production file handler, all 80
direct warning and minimal solve cases completed with the warning
present in the file. The two worker regression cases check that the
parent replays the warning and removes the temporary directory after
both a normal worker exit and a controlled abnormal exit.
[Capture probe](f02-native-probe.py) · [Worker implementation](../../../backend/src/uas_planner/core/abitstar_seed.py)

The focused Windows run passed 73 tests, including the seeded CLI JSON
contract, independent route validation and automatic duration. The
console and file capture probe logs are under
`D:/Aostfalia/tmp/f02-file-log-diagnostics`.

The full Windows backend run completed with 502 passed and one
symlink-permission skip. The run log and JUnit report are under
`D:/Aostfalia/tmp/f02-file-log-regression`.

## F14 — Negative OSM office tags

The shared destination classifier trims and case-folds the `office`
value. Missing and blank values and `no`, `false`, `0`, `none`, and
`off` supply no office evidence for `work`. Positive values, independent
building and land-use evidence, other purposes, and the caller's access
policy retain their existing behavior.
[Classifier](../../../backend/src/uas_planner/core/pedestrian_exposure.py#L71)

The focused Windows run passed 28 tests in the working checkout. An
isolated checkout with the released F02 file versions passed 83
pedestrian tests and all 28 F11 directed walking network tests. The
loader regression uses a real GeoPackage and a synthetic OSM XML
extract through the supplemental `.pbf` path and GDAL OSM driver. It
checks purpose sets by source feature ID.

The read-only Hannover comparison used the previous classifier at
`89a6348` and the corrected classifier on the same tags. All 19,840
frozen companion features joined by OSM element type and ID. Their
complete purpose sets matched before and after the change, and their
work membership matched all 6,739 recorded work assignments. All
326,334 saved GeoPackage features also retained their purpose sets.
The original PBF contained 15,807 office-tagged elements and zero of
the five tested negative values.
[Phase 2 office receipt](../../audits/phase2/office.json)

| Read-only input | Verified SHA-256 |
| --- | --- |
| `hannover-part1-v4/study.json` | `6b8a4cfadcc11395d186ee03d0d5a1da237697a624ee6f5c806f2a1e66e0898e` |
| `raw/osm-source.osm.pbf` | `2ab20a995e07d54afcf919b77fd379aa2043923e5c9fa8a84378b930b5b1dd6d` |
| `osm/features.gpkg` | `6678ed0b55cb58dbfc23b570dda5474d42da78f984563cae910cde673e65e8a6` |
| K20 geometry companion `manifest.json` | `82e1288a56af9f84bb93973395b081853a524f4f95027628517f56285384cb29` |
| K20 geometry companion `destination_facility_snapping.parquet` | `42f44902191316851334b92785d9fa62ef730128a8713ee1d5f4a95e99275dbf` |

The exact comparison is recorded at
`D:/Aostfalia/tmp/f14-verification/frozen-comparison.json`. Verification
used source tags and the saved feature identity table, with the
accepted research products as read-only references.

## F08 — Content identity for active pedestrian exposure snapshots

The shared reader hashes the bounded bytes read from the open snapshot
and parses those same bytes on a cache miss. The cache holds up to two
parsed snapshots keyed by SHA-256. The display and active route cost
model derive their layer identity from that digest and the time
window. The existing `product_key` still indexes the published
artifact, and explicit E bundles still use their manifest version.
[Snapshot reader](../../../backend/src/uas_planner/acquisition/pedestrian.py)
· [Route cost model](../../../backend/src/uas_planner/core/pedestrian_routing.py)

The original Windows reproduction replaced a 401-byte snapshot and
restored its exact modification timestamp. The regression failed
against the old reader because the map still returned 1 after the
replacement. With the fix, the map returned 2 and a fresh route cost
model used 200 people/km². The old model used 100 people/km². Both
consumers reported the same new layer identity.

| Temporary snapshot | SHA-256 |
| --- | --- |
| Before replacement | `06fad9c0ae6611e077eec1b0b63ffb03ae2ae026d053467c02fa8886b3383929` |
| After replacement | `a9cfdbb9bba9460b605dba7e8889ff7b6d5bcf707c1cedbe84639281166ccec2` |

The focused tests cover the map API and route model, a replacement
between reading and parsing, reuse for identical bytes, and the error
paths for invalid JSON, wrong study or model, and oversized inputs.
An automatic-duration request retained the original layer across two
passes while the next request saw the new layer. The focused run
passed eight tests. The isolated `main` baseline with the fix passed
163 pedestrian, regional routing, flight interval and provenance tests.
The exact replacement probe is recorded in
`D:/Aostfalia/tmp/f08-same-metadata-result.json`. This verification
used temporary snapshots. Historical scope follows the existing
[Phase 2 audit](../../audits/PLATFORM_CODE_AUDIT.md#f06-f08-f12-and-f13--integrity-and-consumer-attribution).

## F05 — Preserve unknown municipal population in Parquet exports

The spatial A1 writer, shared pedestrian publisher and standalone
A1 compatibility exporter now pass the H municipal shares through to
the existing nullable population field. The recorded zero value,
share area, municipality ID and cell coverage flag retain their
existing meanings.

The Windows round trip used a cell with 100 observed residents in
municipality A and missing GHSL coverage in municipality B. The saved
H input records 60 daily departures for A and null for B. All three
writers reproduced the older export of B as 0.0 before the fix. With
the correction, their Parquet readbacks all returned A = 100.0 and
B = null. The additional cell with observed zero population retained
0.0 throughout. The cross-municipal cell retained its `ghsl_coverage`
flag. Its 60 known departures stayed unassigned, its origin rows
retained the original shares and null origin IDs, and E exposure
remained null in every window.
[Regression test](../../../backend/tests/test_pedestrian_population_exports.py)

The working checkout passed 43 focused tests. The isolated `main`
baseline with the correction passed 132 tests, including the directed
A1 candidate writer for both nearest and stratified selection.

The read-only Hannover comparison verified the archive receipts and
the inspected Parquet SHA-256 values. Each of the K6, historical K20
and accepted directed A1 grids contains 18,574 cells and 19,511
municipal shares, with complete GHSL population coverage in the
inspected grid records. Historical K20 matched all 19,511 shares
against its exact H input in both population and area. Its origin
allocation table and the accepted directed A1 origin allocation table
each agreed with their own exported shares. The exact standalone H0
payload for the accepted directed A1 was unavailable for a separate
comparison. These checks found no F05 mismatch in the inspected
products.
[Phase 2 receipts](../../audits/phase2/RECEIPT.md)
· [Accepted directed A1 receipt](../../architecture/downstream-run-lineage.md)

The before-and-after Parquet digests and historical readback are
recorded in `D:/Aostfalia/tmp/f05-verification/parquet-round-trip.json`
and `D:/Aostfalia/tmp/f05-verification/frozen-population.json`.

## F10 — A* fallback for accepted edges below the heuristic bound

The discrete solver checks each accepted search weight against the
scaled straight-line displacement. If an edge falls below that
bound, A* uses a zero heuristic from the initial queue entry. The
input tolerance, stored costs and lengths, and the search limits keep
their existing behavior. Graphs that meet the bound continue to use
the scaled Euclidean heuristic.
[Discrete search](../../../backend/src/uas_planner/core/flight_solve.py)

The original weighted counterexample and the distance-only variant
both returned the direct edge at 2.0 before the fix. After the fix,
A* and Dijkstra both returned the two-leg route at 1.9999997 in
each case. The tests also check heuristic guidance on a valid graph,
out-of-tolerance inputs, the expansion cap and the search deadline.
On the current release baseline, a separate exact-distance
Dijkstra check retained its rational result of 3/10.
[Regression tests](../../../backend/tests/test_flight_solve.py)

The working checkout passed 63 focused tests. The isolated `main`
baseline with the correction passed 166 routing, exposure and
flight graph tests.

The read-only Hannover check verified the audited A2 manifest and the
SHA-256 of both graph tables before solving on the 242 stored nodes
and 638 edges. At the recorded distance weight of 0.1, 15 edge weights
fell below the strict geometric bound. The original and corrected
A* selected the same path with an objective of 4743.76752216855,
which matched Dijkstra and an independent Bellman–Ford calculation
using the stored decimal edge costs. The original A* expanded 224
nodes and the corrected search expanded 228, matching Dijkstra.
[Audited A2 receipts](../../audits/phase2/RECEIPT.md)

The before-and-after search and verified input digests are recorded in
`D:/Aostfalia/tmp/f10-verification/frozen-a2-search.json`. This check
covers the verified graph and stored objective.

## F09 — Validate walking segment lengths and continuity per path

The old E replay allocated 15 and 5 trips to two cells from two 10 m
paths with ten trips each. The combined budget still reconciled to 20.
The shared segment validator now rejects this input at the first
inconsistent path and segment. With valid 10 m segments the replay
allocates 10 trips to each cell.

Each path must have a unique ID and one contiguous group of segments
ordered from zero. The validator checks finite positive lengths, each
exit minus entry, the first entry and adjacent endpoints, the final
exit, and the accurately summed segment lengths. Distance comparisons
use an absolute tolerance of 1e-7 m. The checks run during path and
segment generation, before propagating saved A1 segments into weighted
D, during baseline and profiled E replay, and before publication of
profiled E tables and the A1 compatibility export. Existing checksum
and schema validation still applies.

The working checkout passed 25 focused tests. The isolated release
baseline at 083e5d9 with the F09 changes passed 146 pedestrian tests.
The regression coverage includes real saved D segment tables read by
both E replay paths and a compatibility export with valid Parquet
schemas and recomputed checksums around invalid segment values.
[Regression tests](../../../backend/tests/test_pedestrian_segment_validation.py)

The read-only Hannover check verified each manifest and both input
table SHA-256 digests against the recorded identities. The K20 and
directed A1 ZIP digests also matched their records. All three snapshots
passed the stricter checks. Residuals below are absolute maxima in metres.

| Frozen input | Paths | Segments | Length vs. exit minus entry | Entry vs. previous exit | Final exit vs. path length | Sum vs. path length |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Audited K6 | 61,260 | 1,066,562 | 4.423e-13 | 4.547e-13 | 2.274e-13 | 1.364e-12 |
| Audited K20 | 206,601 | 25,269,432 | 9.095e-13 | 9.095e-13 | 9.095e-13 | 9.095e-12 |
| Accepted A1 Hannover K20 S50 directed v1 | 200,024 | 23,639,180 | 9.095e-13 | 9.095e-13 | 9.095e-13 | 8.185e-12 |

No affected path IDs were found in these three snapshots. No scientific
run or artifact regeneration was needed for this verification.
[Audit digests](../../audits/phase2/receipts.json) ·
[Accepted directed A1 digests](../../architecture/downstream-run-lineage.md)
