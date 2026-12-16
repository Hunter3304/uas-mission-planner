# Hannover directed A1 attachment retention check

Paths marked `<local-workspace>` identify archive locations at the time of review. [Published source and artifact identities](artifact-lineage.json).

16 December 2026

**Finding.** The accepted directed A1 bundle retains aggregate attachment
decisions and the destination IDs used by saved paths. No feature-level
facility-to-arrival mapping or attachment sidecar tied to this run was
found in the available records. The archived producer discards the
facility key after choosing an arrival, before publication. No original
feature-level export was produced for this review.

## Run and evidence identities

| Record | Identity |
| --- | --- |
| Study | `hannover-part1-v4` |
| Accepted directed A1 | `81d2878df96146cb656d016f12169f3d365e2ec2abbbbd7b9a8cd8049f2f5212` |
| Accepted archive copy | `<local-workspace>/tmp/yao-a1-aligned-run/yao-reference.zip` |
| Archive SHA-256 | `96131099aed2ddf88b0ec785785b9b77f75588901b2749c71b3eeb14c7249e5c` |
| A1 `manifest.json` SHA-256 | `c5d555606846597d7c2682e549dcb849d6e7074f7fa8af558d65c6056bd4d403` |
| Recorded producer revision | `92c29c9dd2451565b6ca05236e5f5774fa1bbcb8`, clean macOS arm64 checkout, Python 3.13.16 |
| A1 `producer-source.zip` SHA-256 | `111250e94ffcf3c1a4126b5a674f8dd0d083a1808dd5c760e53ec38675227508` |
| A1 `provenance.json` SHA-256 | `fe981b0e8d5aaf4180e263120f673e6c3bcf04b13a0e5c95dfb826cdad4812fe` |
| Frozen `study.json` SHA-256 | `6b8a4cfadcc11395d186ee03d0d5a1da237697a624ee6f5c806f2a1e66e0898e` |
| Frozen `osm/features.gpkg` SHA-256 | `6678ed0b55cb58dbfc23b570dda5474d42da78f984563cae910cde673e65e8a6` |
| Frozen `raw/osm-source.osm.pbf` SHA-256 | `2ab20a995e07d54afcf919b77fd379aa2043923e5c9fa8a84378b930b5b1dd6d` |
| Consumed directed walking network | `1f43ec1c2a75d6bd41aa5de6b50d0226d0dd8fed7e21e9619bb58bb694b52d59`, endpoint policy `source-approach-floor-v1` |
| Consumed network manifest SHA-256 | `b9fd235bd5f649ec0d7649bd804c4a15931e426f1462814237de7e5fc3ab7b75` |
| Consumed `walking_network.json` SHA-256 | `cf0ad30b0ac282afe9574dece46b0af30303dadb52e481dce08a17a681a215f5` |
| Consumed `decoded_topology.json` SHA-256 | `2b66e6e03765e545580e8493fb67a5038ffd91c5c964c0ed0a1406dae8a02060` |

The archive copy was inspected read-only. The canonical A1 version and
all six declared payloads and two lineage member hashes were verified.
The three frozen study/OSM files match the producer's recorded hashes.
The network manifest bytes embedded in A1 provenance match their recorded
hash. The original Mac's scratch files and live process state were
unavailable. The file search covered the relevant local run directories,
available manifests and 64 candidate ZIP inventories. Results are scoped
to the material available for review.

## What survives and what is missing

| Requested evidence | What the accepted run retains |
| --- | --- |
| Original OSM element type, ID and tags | The frozen OSM inputs retain feature evidence. The archived loader combines the GeoPackage `element_type`, `osm_id`, `tags_json` and geometry with supplemental PBF features, keyed on `(element_type, osm_id)`. There is no saved run output linking these keys to individual attachment decisions. |
| Facility category | `walking_paths.parquet` retains `destination_type` as a list of the combined purposes of all features contributing to a destination. Its `destination_attractiveness` is the sum of those features' eligible purpose counts. The individual contributing features and their purpose lists are unavailable. |
| Directed destination or arrival state | `walking_paths.parquet` retains string `destination_id` values such as `OSM node ID@floor`, with 12,136 distinct IDs across 200,024 saved paths. `walking_path_arcs.parquet` has `path_id`, `arc_order` and string-list `source_state`/`target_state` for the routed arcs. These tables preserve route and destination evidence for selected paths, with no OSM facility foreign key. |
| Snap point and attachment distance | The exact producer uses the projected feature representative point, a matched source-node arrival or a unique nearest ground arrival within 150 m. It does not publish per-feature representative coordinates, snapped coordinates or distances. Route length and arc length are separate quantities. |
| Eligibility, rejected and unresolved attachments | `manifest.json` retains aggregate `diagnostics.directed_endpoint_decisions`. It records 20,598 destination features, of which 19,090 attached to 12,938 destination nodes before candidate selection. The remaining feature decisions were 757 blocked access, 596 requiring entrance evidence, 70 with no unique ground arrival within the snap limit, 53 barrier reviews, 18 unresolved floors, 7 source nodes without a matching arrival, 5 unsupported access reviews and 2 context-dependent access reviews. The 298 ambiguous approach groups are a separate graph-level count. |

Relevant Parquet SHA-256 values are
`2538d72a6b00c12c62dee2a80571f27a8c3ca1d835a2946adbda5e39e0ce819b`
for `walking_paths.parquet` and
`b5f2f6e663f1f7fe34c7503369bc430e8fabb5ef1e4f7749bda8a4b19bd813fb`
for `walking_path_arcs.parquet`.

The source archive shows where the join was lost.

- `uas_planner/acquisition/pedestrian_network.py` lines 24–102 load and
  retain facility identities, tags, geometry and classified purposes in memory.
- `uas_planner/acquisition/pedestrian_directed.py` lines 273–350 apply
  access, floor and approach rules, increment counters on failures and
  append only `(node, uses)` on success. Multiple matching facilities
  produce multiple contributions, even at the same arrival.
- `uas_planner/core/pedestrian_exposure.py` lines 277–284 consolidate
  those contributions into a purpose union and an attractiveness sum
  at each destination. `uas_planner/acquisition/pedestrian_candidate_paths.py`
  lines 252–263 and 287–337 show the returned values and the published
  path, segment, arc, origin and cell outputs.

Two nearby products have different lineage. The local aligned directed A1
has version `f7ed3fdd353b602c4f52e23557dc78d0c57e1d559c589b06b82a4d3b0af94cbd`.
It has the same attachment counters but a different directed network
version and different path-table bytes. The local network
`b9ff681dc40bbc6c305a5488c3f35d162e31cc8991c88a15265ed022c224af7c`
has byte-identical decoded topology but its graph payload SHA-256 is
`f69c88f9961604d67726db499d3e9c902d0219ad333f03a8d98fc432a97d6385`,
which differs from the accepted run's graph. The file
`<local-workspace>/outputs/hannover-a1-k20-s50-seed42-geometry/destination_facility_snapping.parquet`
has 19,840 rows and SHA-256
`42f44902191316851334b92785d9fa62ef730128a8713ee1d5f4a95e99275dbf`.
Its manifest binds it to older A1 version
`9a550b20b3b60a0d5607d0f625e7504ab70e2598b945863d1a960eb30633d262`,
with ordinal or surface-node IDs. It cannot supply the directed-run mapping.

## Attachment-only reconstruction

An attachment-only reconstruction is feasible in principle using the
verified frozen PBF and GeoPackage, the exact consumed directed network
bundle and the archived producer's loader and attachment rules. The
exact graph bytes were not located in the accessible records, so an
exact-input reconstruction remains conditional on recovering that
bundle or reproducing and verifying its payload identity. The matching
decoded topology alone establishes an upstream input match.

A separate attachment-only reader could record one row per original
OSM element across the full study destination inventory. It could
retain original tags, classified purposes, decision reason, the full
directed arrival state and exported destination ID, metric representative
and snapped coordinates, and snap distance. Rejected features would keep
their reason and leave attachment fields null where no arrival was
selected. Preserve multiple feature keys per destination and avoid
exposure-cell filtering. Reconcile the feature decisions and destination
aggregates against the accepted manifest and saved paths and label the
result as reconstructed. This requires neither path selection nor A1
publication. This review did not execute a reconstruction or change any
producer, accepted product or input snapshot.
