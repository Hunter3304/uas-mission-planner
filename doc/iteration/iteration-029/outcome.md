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
