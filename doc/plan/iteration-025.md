# Iteration 025 — D.1 destination attractiveness

## Fixed input

Use only `hannover-d1-a1-stratified-equal-k20-5000m.zip` from SONIA
`NIGHTFAST/D/D.1/`. The A1 version is
`9a550b20b3b60a0d5607d0f625e7504ab70e2598b945863d1a960eb30633d262`
and the ZIP SHA-256 is
`633f95bb834cb0fbd522a99f8fe91afb1ea904be6abafd6b1ebb1527d92252c5`.
Expect 206,601 path rows. Derive the target set from distinct destination IDs
in the verified paths table. Use the Hannover OSM snapshot recorded by the A1
manifest and check the recorded source hashes. D.2 is outside this iteration.

## Part 1 — Shopping scoring and verified destination matching

1. Reuse the A1 loader and the existing OSM graph and snapping logic. Expose
   original OSM element type, ID, tags, geometry and snap evidence to the scoring
   step. Recompute legacy node scores and compare every selected destination
   against all its A1 path rows before accepting the node mapping.
2. Add a standalone D.1 scoring entry point, proposed as
   `study-pedestrian-attractiveness --a1-bundle <verified-directory> --study <study-directory> --tag-mapping doc/data-sources/iteration-025-osm-tag-mapping.csv --rates doc/data-sources/iteration-025-attraction-rates.csv --attractiveness legacy|facility-based --output-root <directory>`.
   Default to legacy. Reuse the fixed path IDs and candidates. Write a versioned
   sidecar bundle keyed by destination ID and preserve the original A1 columns,
   types and files as specified in HANDOFF.
3. Load the published daily-shopping tag inventory and a separate rate table.
   Match raw OSM tags to purposes, then resolve one applicable rate per
   deduplicated facility and purpose from its specific type. A generic
   retail land-use match has no rate by itself. A supermarket receives the
   supermarket rate unless positive subtype evidence supports an applicable
   subtype rule. Generic or competing matches without evidence remain unresolved.
   The starter mapping deliberately leaves unspecified subtype links empty.
4. Calculate size using the actual occupied facility polygon and credible floor
   information. Keep footprint, occupied floor area and imputed area distinct.
   A point may inherit area from a uniquely attributable building or a sourced
   typical area. Record multiple plausible buildings, partial occupancy and
   missing size explicitly. Deduplicate representations of the same facility
   using OSM identity and corroborated spatial and descriptive evidence. Record
   the survivor and discarded representations. Keep separate shops sharing a node.
5. Calculate each contribution as eligible size times the applicable rate.
   Preserve purpose and units. Do not mix customers, students or workplaces
   into a node total unless sourced conversion rules express them on a common,
   non-overlapping daily trip-end basis. The published daily-shopping profile
   yields a shopping-only score. Keep uncovered purposes visible with coverage
   fields. A profile with missing inputs exports the known subtotal and a null
   final score. Preserve full precision in the new sidecar.

Part 1 is complete when the fixed A1 destination mapping reproduces the legacy
scores, the published shopping examples reconcile, and each target destination
has an auditable shopping result or a specific reason it could not be scored.

## Part 2 — Full destination scoring

1. Inventory all non-shopping facilities joined to the fixed A1 destinations.
   Record observed raw tags, facility subtypes, geometry availability, and
   purpose matches. Reuse published author filters where appropriate and
   explicitly document mappings added for the observed Hannover facilities.
2. Extend the versioned rate and size tables for every observed facility type.
   Use the paper's purpose-specific measures and seek sourced local counts,
   empirical rates or reference sizes where the paper supplies none. Standardize
   fitted and fallback coefficients to estimated daily trip ends. Record source,
   size denominator, reference population and mode, and whether the value is
   observed, transferred, or estimated. Define and test a documented fallback
   for missing size or subtype where the evidence supports one.
3. Score all observed purposes and produce one comparable total per fixed A1
   destination. Retain the component scores and identify fallback contributions.
   Resolve overlapping uses at facility level before summing so that one
   estimated trip end is counted once. Keep the legacy selector and verify that
   both modes cover the same fixed A1 key set.
4. Run the full fixed A1 export, reconcile feature rows, type subtotals and
   destination totals, and verify the SONIA delivery. Report the share scored
   using direct inputs and using each fallback, plus any unresolved facilities
   or destinations.

Part 2 is the iteration acceptance point. Every fixed A1 destination must have
a finite numeric facility-based score with traceable contributions or an
explicitly sourced fallback. A missing input is not a zero. If any destination
still lacks a defensible estimate, report it as unresolved and keep the full
coverage requirement open. A shopping-only result is the Part 1 milestone.

Run Part 2 with the same command and add
`--full-rate-table doc/data-sources/iteration-025-full-profile.csv`. The table is ordered
from specific tag rules to legacy-purpose fallbacks. Each retained facility
uses one primary purpose. For example, an explicit supermarket use takes
precedence over the generic work use inferred from a commercial building tag.
The output records all original legacy purposes alongside the chosen purpose.

The full profile is a scenario for estimated arrivals per day across modes.
Use reported OSM student or employee capacity where available, eligible floor
area for floor-based rates, and the CSV's documented reference size or
facility-level estimate otherwise. Primary school reference enrollment draws
on the [Hannover school statistics](https://www.hannover.de/content/download/1055734/file/LHH%2520AST%25202025_26.pdf#page=7).
The workplace arrival fraction transfers an 85% attendance input from an
[Ainring Ver_Bau example](https://www.ainring.de/cdn/uploads/6-7-anhang-3-neuverkehre-bplan.pdf#page=1).
Gross floor-area conversions and other unsupported facility-size or rate
parameters are explicit scenario assumptions. The export differentiates
published shopping rates, transferred attendance, attendance assumptions,
and scenario rates. Numeric coverage measures the implementation and does not
establish that these parameters predict measured Hannover walking arrivals.

## Rate evidence

Table 1 of the 2021 paper publishes daily-shopping tag matches. Table 3 gives
six facility-type rates in customers per square metre of floor area per day.
For example shop=supermarket maps to 1.2 and shop=bakery or shop=butcher maps
to 3.3. The label “Other” gives beverages as an example and is not a default
for every unresolved shop. Match a discounter or superstore only when its
subtype is supported by evidence. Table 2 describes the other 11 purposes and
their attraction measures. It does not provide their numeric rates.

Work and business use workplaces. Service uses transport trips. Private
business uses customers, and private visits use visitors. Primary, secondary
and tertiary education use students. Long-term shopping uses customers.
Cultural activity and sports or outdoor recreation use visitors. Acquire
category-specific reference counts or rates before expanding scored coverage.
Document the population, travel modes, period and size denominator for each
source. The authors' 2026 repository includes broader filter definitions and
placeholder rates. Pin any reused filter version and distinguish it from the
2021 table. Use the 2023 study to guide coverage checks.

Sources [2021 methodology and tables](https://journals.sagepub.com/doi/10.1177/0361198121997415),
[2023 POI quality assessment](https://journals.sagepub.com/doi/full/10.1177/03611981231169280),
[2026 workflow](https://zenodo.org/records/21534052),
[author configuration](https://github.com/kit-ifv/OSM2Attractiveness).

## Export contract

Use the actual machine-readable field names defined by the implemented export
schemas. Preserve existing A1 field names verbatim wherever reused, including
`destination_id` and `destination_attractiveness`. Sample table headings and
translated display labels are for explanation only. Record the exact field
names, types, units and null conventions in the final manifest, and validate
the exported Parquet schemas against it before delivery.

| File | Grain | Fields |
| --- | --- | --- |
| `destination_attractiveness.parquet` | One row per destination ID | Node coordinates and CRS, legacy types and score, matched purposes and types, source object and unique facility counts, scored and unresolved counts, eligible area totals, known subtotal, final score, profile, unit and status |
| `destination_attractiveness_by_type.parquet` | Destination ID, purpose and facility type | Object and facility counts, footprint and floor area, quantities by size unit, scored and unresolved counts, rate IDs, subtotal, unit and status |
| `destination_attractiveness_features.parquet` | Destination ID, OSM object and purpose match | OSM element type and ID, full tags, original geometry type, snap coordinates and distance, matching rule IDs, deduplication decision and survivor, linked building, footprint, raw and used floors, occupancy, eligible size, size source, rate ID and value, unit, source and contribution, inclusion status and reason |
| `manifest.json` | Bundle | A1 and OSM identities, input rule and rate hashes, profile coverage, code and schema versions, units, row counts and checksums |
| `validation.json` | Run | Coverage by purpose and type, fallback and exclusion counts, parity and reconciliation checks |

## Verification and delivery

- Check exact destination-key coverage, legacy parity, and uniqueness at each
  table grain. Validate that one facility contributes once per supported
  purpose and that details reconcile to type subtotals and node totals.
- Test supermarket, bakery, generic retail, an ambiguous subtype, a point and
  polygon representing the same shop, two independent tenants, and unavailable
  area or rate. An example node with a 1,000 m² supermarket and a 50 m² bakery
  has shopping subtotal `1000 × 1.2 + 50 × 3.3 = 1365`.
- Save the two review CSVs under `NIGHTFAST/D/A/`. Save the verified final
  iteration exports under `NIGHTFAST/D/A/destination_attractiveness/`. Verify
  filenames and content checksums after upload and record the results in
  `doc/iteration/iteration-025/outcome.md` once an actual run exists.
