# Reproducing the Phase 2 audit

The [platform report](../PLATFORM_CODE_AUDIT.md) records the interpretation. [RECEIPT.md](RECEIPT.md) identifies the inspected material. [SHA256SUMS](SHA256SUMS) pins the local report, scripts and aggregate evidence using paths relative to doc/audits. No external service, producer checkout change or dependency installation is needed for the evidence-only check.

## Evidence-only check

From the repository root in PowerShell, run the following command using the existing interpreter. The checker uses only the standard library. It reconstructs the Phase 1 report in memory and verifies its original SHA-256, the consolidated matrix, local links, key aggregate counts and the evidence index.

```powershell
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/verify_record.py
```

## Verification against original inputs

The audit used Windows, the backend virtual environment and the data layout in [inputs.py](inputs.py). The repository root was D:/Aostfalia/develop/uas-mission-planner. Paths starting with ../../ resolve under D:/Aostfalia. See [receipts.json](receipts.json) for exact versions and per-file hashes. The scripts use the existing logbook with SQLite read-only immutable mode. Use a quiescent copy and retain the original Git history. Do not disable Python assertions.

The following are the Phase 2 commands, grouped in dependency order. Six analysis commands write audit outputs beside their scripts. The PBF decoder writes only the scratch file named in the command. For a fresh comparison, copy this phase2 directory to a separate writable location and substitute that directory for doc/audits/phase2 in the commands. Use an empty scratch location. Keep the project root as the working directory. Compare outputs with the preserved evidence before accepting them. No original archive is extracted over a working file.

```powershell
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/horizon.py
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/receipts.py
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/osm_ids.py ../../tmp/nightfast-audit-1214/osm-ids.json
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/paths.py ../../tmp/nightfast-audit-1214/osm-ids.json
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/crosscheck.py
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/scores.py
backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase2/office.py
```

The intermediate JSON contains original source identities and is reproducible from the two OSM files. It is intentionally excluded from the permanent record. The original source archives and benchmark copies remain at their observed locations. Should any temporary input disappear, recover the exact files by the recorded hashes. The aggregate record remains reviewable without them. The PBF decoder targets this extract's zlib, packed ways, dense nodes and default coordinate scaling. It is not a general OSM reader. The filesystem and Git source digest comparison uses Windows path ordering.

## Acceptance and interpretation

| Record | Acceptance and observed limits |
|---|---|
| [Flight intervals](horizon.json) | Match both runs to the graph, provisional and complete intervals. Require upward rounding of less than 1 µs. Count all 324 source features and preserve coverage flags. Both explicit false positives are expected reproductions at the inspected revision. An implementation fix should change this expectation. |
| [Source and artifact receipt](receipts.json) | Require exact byte hashes for available payloads. Validate all study and terrain entries and both signed descriptors. Require native crop values and masks to match exactly. Compare config signatures separately from file bytes. Record missing D.3 members explicitly. |
| [Network evidence](topology.json) | Match way IDs and source coordinate order, then account for every frozen node and edge via [match.py](match.py). Check all signed path IDs and lengths against K20. Require baseline shortest distances within 1e-7 m. Null means no route under the specific diagnostic restriction. The hypothetical local transfer tests use two 1,500 m searches each. No reranking or OD generation. |
| [Path events](path_events.csv) | Each record is a traversal event. Count unique path IDs. A zero incoming edge denotes an edge-direction test. For a staircase, the row identifies the entry to the collapsed edge. The complete triples are in crosscheck.json. The JSON path-set digests hash lexicographically sorted unique UTF-8 IDs separated by LF with no trailing LF. |
| [Direct segment readback](crosscheck.json) | Require each flagged edge exit within 1e-7 m and matching shelter. Require exact agreement on included non-null A2/K6 densities. No inference about unobserved segments, current consumers or alternative routes. |
| [Score propagation](scores.json) | Require exact score and OD-key joins, feature and subtotal errors at most 1e-8, probability errors at most 1e-12 and flows within 1e-9 trips/day. Compare the two facility representations exactly. The integer conversion is in memory only. |
| [Office evidence](office.json) | Check raw tags by element type and ID, independent work membership, frozen node score and purpose parity. Any negative value needs a separate alternative-trigger and selected-support check. The fixture with only office=no exposes the weakness. |

K6 screens use origin and destination surface IDs and recorded lengths. For an interior vertex, the two bounded distances must sum to the frozen length within 1e-7 m. For a reversed edge, include its oriented traversal length. Recheck only the screened pairs with one condition changed. A tie that survives this comparison is not counted as a changed distance. The path events apply to K20. The K6 pair list is in topology.json. Its population proxy uses the K20 origin mapping.

## Preserved Phase 1 material

The [original impact matrix](../phase1/impact-matrix.md) and nine original verification scripts are preserved under doc/audits/phase1. For example, the original read-only graph check can be invoked with `backend/.venv/Scripts/python.exe -X utf8 -B doc/audits/phase1/flight.py`. The same invocation applies to walk.py, geometry.py, reference.py, join.py, additional.py and sources.py. The optional interval.py and probes.py use temporary synthetic fixtures under the original scratch directory. These files retain their original location assumptions, including the first flight-graph directory. Verify the selected version before reuse. Only the original Phase 1 results are claimed for those scripts. Current receipts and Phase 2 checks pin the inspected graph separately.

OSM data © OpenStreetMap contributors, ODbL. The source receipt identifies the Geofabrik snapshot, BKG municipal boundaries, GHSL and terrain inputs. No source dataset or complete path archive is redistributed here.
