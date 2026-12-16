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
