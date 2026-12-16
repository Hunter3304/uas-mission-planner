# Hannover OSM buildings and grid allocation

## Summary

**The accepted A1, H, D, E and Research A2 products can remain frozen.** The 150 m population grid allocates GHSL raster counts by area. Directed A1 attaches destinations by OSM feature identity and assigns shelter from walking-way tags. Research A2 tests flight motions against source-derived obstacle geometry. A building spanning several cells does not by itself duplicate residents, walking demand, destination attractiveness or a flight obstacle.

The fields `osm_buildings_count` and `osm_building_coverage_m2` were absent from the accepted A1 cell table, the accepted H grid writer and the verified producer code. Neither field name was found in the available platform Git history. Their aggregation semantics remain **unverified**. If the manuscript uses either field from a separate export, obtain that export's producer and schema before describing its count or area rule.

The [program impact register](hannover-spatial-allocation-impact-register.md) documents additional findings on zero-valued OSM heights, clipped cells, access and shelter flags, and the distinction between physical and exposure-supported routing.

## 1. Production evidence

| Product | Pinned evidence |
|---|---|
| Directed Hannover A1 and H0 input | A1 version `81d2878df96146cb656d016f12169f3d365e2ec2abbbbd7b9a8cd8049f2f5212`, producer commit `92c29c9dd2451565b6ca05236e5f5774fa1bbcb8`. The relevant A1 archive members and source hashes were verified. The embedded walking-network receipt records the same commit, and the shelter-related Git blobs match the receipt's hashes. |
| Replacement Research A2 | Version `f2bca8ba80e33bec8fd5e5ec1ea03b95fb530034cdaff140a8d9144c028e0069`, producer commit `934e2b7beccc389854d4d91a7aca076a76e5869c`, implementation fingerprint `0.3.0+sha256:a4168e0fdda68649b1947ad52333e0d5dfb05d77e3534d0bb3a499a761ae5ad7`. The relevant source files match the producer inventory. The Henriettenstift delivery records the same implementation and source pins. |

The code references below use the respective pinned revisions. The independent geometry checks used the frozen OSM GeoPackage and the accepted A1 cell polygons. [Accepted A1 archive](artifact-lineage.json) · [Research A2 evidence](artifact-lineage.json) · [Henriettenstift A2 evidence](artifact-lineage.json) · [Frozen OSM GeoPackage](frozen-sources/study.json)

## 2. Source footprints and grid aggregation

**A — source geometry preservation.** The frozen GeoPackage retains whole intersecting source features in WGS84. The PBF extraction deduplicates by `(element_type, osm_id)` and prefers polygon or multipolygon geometry when the same closed way appears as both a line and an area. Distinct ways and relations remain distinct even when their footprints overlap. See `acquisition/study.py::pbf_frame`, lines 385–439, and `build_derived`, lines 653–685. [Frozen study descriptor](frozen-sources/study.json)

**C — provenance of the named fields if used separately.** The H grid writer emits `cell_id`, `geometry`, `area_m2` and `population`. The accepted A1 table adds municipal allocations and coverage information. The two products contain no building-to-cell count or footprint-coverage calculation. Their schemas establish no boundary-contact, single-cell assignment or overlap-dissolution rule for the named fields. See `acquisition/pedestrian_demand.py`, lines 53–59 and 167–185, and `acquisition/pedestrian_candidate_paths.py`, lines 319–335.

A separate OSM display overview assigns each valid feature to one display bin using a representative point of its intersection with the display coverage. Its `objects` and `category_counts` describe those bins. They do not establish the semantics of scientific 150 m grid attributes. [Pinned OSM display implementation](https://github.com/Hunter3304/uas-mission-planner/blob/934e2b7beccc389854d4d91a7aca076a76e5869c/backend/src/uas_planner/core/osm_display.py#L392)

## 3. Residential population and walking origins

**A — population and H0 demand.** The producer clips the 150 m lattice to the study boundary in EPSG:25832. It densifies cell edges to at most 25 m before transforming them into the GHSL native CRS, ESRI:54009. For a known cell, the population is the sum of each intersected native pixel's population multiplied by the intersection area divided by the native pixel area of 10,000 m². This area integration uses the native raster CRS. Municipal splits use the same raster evidence and reconcile to the cell total before applying walking rates. Local OSM building footprints, counts and floor areas do not enter this calculation. See `core/population_costs.py::aggregate_native` and `PopulationSurface`, lines 58–105 and 123–172, and `acquisition/pedestrian_inputs.py::estimate_departures`, lines 181–272. [Population-cost methodology](https://github.com/Hunter3304/uas-mission-planner/blob/92c29c9dd2451565b6ca05236e5f5774fa1bbcb8/doc/rules/population-costs.md#L31)

**B — origin attachment.** A1 snaps each cell representative point to a unique eligible ground departure within 150 m. It retains each cell's demand contribution when multiple cells share a departure and sums the contributions at the origin. A cell without a qualifying connection is recorded as unavailable. Neither the cell population nor its demand is allocated to individual buildings. See `core/pedestrian_exposure.py::assign_walking_paths`, lines 242–275 and 351–359, `acquisition/pedestrian_directed.py`, lines 248–259 and 273–310, and `acquisition/pedestrian_artifacts.py::walking_origin_rows`, lines 137–149.

## 4. Destination identification and attractiveness

**B — feature identity and attachment.** The directed loader builds one feature inventory keyed by `(element_type, osm_id)` from the frozen GeoPackage and supplemental points and multipolygons from the same PBF. A key already loaded from the GeoPackage is skipped when encountered in the PBF supplement. A node, way and relation with the same numeric ID remain distinct. A `building:part` tag alone defines no destination purpose. A part or facility can qualify independently when its own tags support a purpose. See `acquisition/pedestrian_network.py::study_osm_features`, lines 24–102, and `core/pedestrian_exposure.py::destination_purposes`, lines 71–101.

An eligible polygon or multipolygon supplies one representative point in EPSG:25832 for the whole feature. A ground-level polygon without structural tags requiring entrance evidence can snap to a unique eligible ground arrival within 150 m. A tagged OSM node present in network evidence follows the source-node and floor matching rule. Each feature can attach at most once, however many cells it spans. See `acquisition/pedestrian_directed.py::attach_walking_endpoints`, lines 273–350.

At a shared arrival, A1 sums the number of classified purposes per attached feature and stores the union of purpose labels. Separately mapped businesses or services using the same arrival can therefore contribute independently. See `core/pedestrian_exposure.py`, lines 277–284 and 366–379.

**C — possible semantic duplicates.** Distinct OSM keys can describe the same real facility. The baseline directed implementation has no rule for merging distinct keys by name, containment or proximity. A verified duplicate could affect A1 attractiveness and candidate selection, then influence how D allocates trips and where E places exposure. The H0 demand total would be unaffected. This targeted review did not establish that a specific duplicated representation affected the accepted result.

The separate facility-rescoring code has polygon-linking and floor-area methods. The accepted directed A1 generation used the purpose-count rule above. The available accepted tables preserve destination IDs used by saved paths, while the original feature-to-arrival join was not retained in accessible records. See `acquisition/pedestrian_attractiveness.py`, lines 156–181 and 371–419. [Attachment retention audit](a1-attachment-audit.md)

## 5. Walking geometry and shelter

**B — document the classification separately from the cell overlay.** The accepted walking-network producer labels each physical arc from the source walking way's `covered`, `tunnel` and `indoor` tags. An explicit `unknown` or `uncertain` value takes precedence. Otherwise, an active value yields `covered`, and the default is `outdoor`. The label remains independent of building footprints and cell attributes. See `doc/experiments/iteration-027/reconstruct.py`, lines 113–140, `v3/wp1_access.py::rebuild_physical`, lines 21–67, and `core/pedestrian_exposure.py::shelter_state`, lines 42 and 62–68, at the verified walking producer revision.

A1 partitions each metric arc across cell polygons. Each piece inherits the parent arc's shelter status. The partition removes each assigned piece before considering the next cell, so a line following a shared boundary contributes its length once. Point-only contacts add no length. A separate `intersects`-based cell flag for uncertain shelter can record a geometric contact without allocating duplicate length. The platform exposure ledger uses the stored shelter status and segment length for outdoor, covered, outside-domain and unallocated contributions. See `core/pedestrian_exposure.py`, lines 288–306, 319–347 and 486–489, `core/line_parts.py::partition_line`, lines 16–34, and `acquisition/pedestrian_exposure.py`, lines 139–169.

## 6. Research A2 obstacles

**B — document full-feature obstacle queries and uncertain geometry.** The A2 producer projects source building geometries to EPSG:25832 and spatially indexes them. It clips the 500 m flight cells to the study boundary to construct the candidate grid. Obstacle features remain whole across both grid systems. Candidate points and motions use `intersects` against the obstacle index, so a boundary contact can trigger a check. Long motions may be divided into bounded query pieces, and any blocking piece blocks the motion. There is no summed building-area term in eligibility. Repeated reason entries across pieces are report occurrences.

Valid multipolygons retain their components. The pinned Research settings can recover polygon parts from invalid or mixed geometries and apply the configured 20 m uncertainty buffer to locatable nonpolygon remnants. A record carrying only `building:part` does not qualify as a building obstacle through the `building` classifier. Tagged `height` supplies a height bound when parseable, and `building:levels` does not substitute for it. The Research scenario records a 30 m proxy where its missing-height rule applies. Friederikenstift `relation/4283065` is an observed example where the nonpolygon remainder triggered the existing uncertainty exclusion. See `core/costs.py::classify_layer`, lines 100–115, `core/regional.py`, lines 382–394, 495–635 and 734–850, and `core/regional_routing.py::RegionalPlanner.check`, lines 80–116. [Pinned obstacle implementation](https://github.com/Hunter3304/uas-mission-planner/blob/934e2b7beccc389854d4d91a7aca076a76e5869c/backend/src/uas_planner/core/regional.py#L518) · [Archived Friederikenstift obstacle evidence](missions/friederikenstift-origin-obstacle.json)

## 7. Independent geometric checks

The checks projected the frozen geometries to EPSG:25832 and intersected them directly with the accepted A1 cell WKB. A separate intersection with the projected study boundary checked the area sum. The table gives reconstructed areas. Recorded values for the two named building fields were unavailable for every cell.

| Frozen feature | Accepted 150 m cell | Intersection, m² |
|---|---|---:|
| `way/31302911`, MHH K11, `building=hospital`, `height=17`, `building:levels=4` | `population150:46:70` | 1,227.663499 |
| | `population150:47:70` | 3,408.012823 |
| | `population150:47:71` | 613.174238 |
| **K11 total** | **3 positive-area cells** | **5,248.850559** |
| `relation/181023`, Vorklinisches Lehrgebäude/Hörsäle A‑E, `type=multipolygon`, `building=public`, `amenity=university` | `population150:49:69` | 239.946044 |
| | `population150:49:70` | 3,349.701857 |
| | `population150:50:69` | 857.245990 |
| | `population150:50:70` | 2,567.459050 |
| **Teaching facility total** | **4 positive-area cells** | **7,014.352942** |

Both features are valid multipolygons in the GeoPackage. For each, the unrounded cell sum matched the separately calculated in-study footprint within 10⁻⁸ m². Neither example produced a boundary-only cell contact.

- **K11 and demand.** There is one source building key and three positive-area intersections. The three accepted A1 cells contain **443.048303** estimated residents and **295.671651** daily trips in total. The archived origin allocations agree with the cell populations and the H0 walking rate. These values apply to the cells as a whole. K11's tags yield no baseline walking destination purpose.
- **Teaching facility and destination representation.** Four footprint intersections yield one `education` feature. Its independently reconstructed representative point is approximately **9.80467339° E, 52.38569720° N**, in `population150:49:70`. It can contribute one unit of attractiveness if it secures an eligible arrival. The actual feature-to-arrival ID is unavailable in the accepted records.
- **Overlapping footprints.** In `population150:42:42`, Ernst-August-Carree `relation/3291962` (`building=retail`) and roof `way/1490623991` (`building=roof`) contribute **1,968.883298 m²** and **824.008822 m²** of clipped area. For this pair, the sum is **2,792.892120 m²**, the union is **2,566.021274 m²**, and the difference is their **226.870845 m²** overlap. This was an independent geometric check. The accepted production attributes provide no basis for choosing either definition for `osm_building_coverage_m2`.

## 8. Scientific disposition

| Classification | Finding |
|---|---|
| **A. Correct and documented** | The source geometry policy and building-independent GHSL/H0 allocation are documented and consistent with the accepted records. |
| **B. Correct, needs documentation** | Specify cell-based origin attachment, one attachment per eligible OSM destination feature, inherited arc shelter, and full-feature flight obstacle queries in the manuscript. |
| **C. Targeted verification** | Trace the two named fields to their actual exporter before using them in a scientific claim. Semantic duplication across distinct destination keys warrants a targeted check if a concrete candidate duplicate is identified. |
| **D. Confirmed defect** | No cross-cell building defect was demonstrated in the accepted products. |

### Suggested Methods wording

> Residential population was allocated from native 100 m GHSL pixels to a clipped 150 m grid by fractional pixel area. Walking demand was assigned from cell representative points to eligible directed-network departure states. OSM destination features were keyed by element type and ID. Eligible polygon features used one representative point for network attachment, and multiple eligible features sharing an arrival contributed to its attractiveness. Walking shelter was determined from source way tags and preserved when walking arcs were partitioned by exposure cell. Flight obstacle eligibility was evaluated against indexed source-derived building geometries and the documented Research uncertainty rules.

The investigation was read-only. No scientific products were regenerated, and no route optimisation or remediation was performed.
