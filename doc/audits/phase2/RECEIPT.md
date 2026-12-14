# Historical input receipt · December 14, 2026

Read each manifest digest as a SHA-256 of exact file bytes. A version is a producer identifier. Directory bundles have no observed enclosing ZIP. [The machine-readable receipt](receipts.json) includes paths relative to the project root, each payload digest, linked identifiers, inspected source hashes and configuration signatures. The source rows below refer to the Hannover study.

| Artifact | Version or reconstruction | Manifest SHA-256 | ZIP SHA-256 |
|---|---|---|---|
| K6 | `9a06cee550057e58b17aede2600c2cc763a02c4307c44bf47f485423b83ce90a` | `ae6323f2e3200dd38539428ea4d1ab5f8f38511a13ac76e1934cdcb866613d7e` | Directory |
| K20 | `9a550b20b3b60a0d5607d0f625e7504ab70e2598b945863d1a960eb30633d262` | `03c951c9638ff4601cb4ca88312a72d4ed17669c4707ca59a53751dfc1285a7d` | `633f95bb834cb0fbd522a99f8fe91afb1ea904be6abafd6b1ebb1527d92252c5` |
| geometry | `64159f511da4e75863d23cffac1999963b867b9b` | `82e1288a56af9f84bb93973395b081853a524f4f95027628517f56285384cb29` | `1fb309bca74e70572dc82121050b6b1744c8bb7088632f982ba1db477e6c669b` |
| A2 | `2215290679411d372887e65567f4466921313f45a1ef97a1920605d955f5a0de` | `8b620f04136fb0ce38740ad0bd1561c3d1742baca9d01f6c0fdbbccbffe117cf` | Directory |
| shopping | `bd388169aa697d4b940f351c077a762bb450fce3a57bb2121bae8273eb9c4748` | `afbe7303ca808873b43378a023f2e1756793d5837a106f2452fea060661dc29c` | Directory |
| facility | `a9796710695ef4e1d45125550e3b960264e9bfec8b020a3ea4aed6e87ef04dd8` | `1381e89cf1405cf0650bf7e90790dd6127745f78129cfb5c21431a9ee9a29f57` | Directory |
| facility_A1 | `57bba37edfa1114b13cd529fd6881e70420c265345bd2ebc3d646dfaf3c734ad` | `cfbb1ef81e03d97df39b87dd6cda68d365c25f83572d1d24099de4bb414247b2` | `dd5fabaec147aeb84e82fa56aa2d78248455694a63610addb78ec32bb24df2af` |
| facility_D2 | `ce579321d80435c7b4220a5d1bdda72fb97084da751f7497eca5cd3eb09c3b42` | `e9e6e1e708b8eff7a175a10fecbd75558e168aecc66e39cbb2ab90bb7328991c` | `d429f3a46d44e8b47feea9d1827776f201cc467556f8cb829f7f1ebaf3812311` |
| facility-D0_9cc67415 | `9cc67415ae3746c9fa28b8c3ac9c0db6e5aec2ebcf41ea6a3ebced44ece5411f` | `55fcc4d328022e4994988119acb3a8f92a5429d2dfe72747d4736a7ae9c62bfb` | Directory |
| M4_8f032fde | `8f032fdea34d340ac395af2658c4e6b9903f87c3b63449b713807e1a38dd3083` | `5dc85bb571106fa78918a5fcb644c0600dccb73897ccf22cee9f913c764df767` | Directory |
| E-B2-selected-v1.1_7e82c95d | `7e82c95d88503185599db581e9a81a2ef1f9195f02afa1df5e388fc20ec65449` | `0aa909f926ad09393269add7db54ab03fc571d2d731c90350ff3067dd5888be2` | Directory |
| D3 | `B2_D3_OD_selected_v1` | `5c9edcaf9b6b4d52e53bacb1af3e7244992484fde82987e661ee625d60e821f8` | Directory |

## Configuration and provenance

- K6 is the combined 150 m grid, 150 m snap, nearest six within 2,500 m, count model with 500 m offset and exponent 2. Versions cc312e1 and 33616b7 supply matching candidate code layouts. Both historical runs link its five files through the same manifest. Iteration 023 K6 variants are separate products.
- K20 is the spatial A1 with 150 m snap, seed 42, five draws per 1,250 m band through 5,000 m, maximum 20. Both use municipality-specific MiD SAE rates. K20 H0 factor is 1. Its embedded H version is `d49c860dc7c579f904e4529be1c348b1221216f147563e9b0edb9f618c713043`. The two candidate source trees 3a8a002 and 90f9ebc have the same normalized Python digest.
- Geometry uses EPSG:25832, signed edge IDs and cumulative exits. Its ZIP and extracted tables, README and reconstruction script match. The [paths table](receipts.json) has SHA-256 `75f4f67f90ec3d7e63c747eff645963647cf0f9a85627062359768ebf9fe33ce`. The reconstruction names commit 64159f5 and pins the K20 archive and provenance. It is secondary evidence.
- A2 is the 638-edge undirected search graph, with metric nodes, EPSG:4326 edge geometry, research mode, departure window 10–13, 30 m/s and objective weights 0.1 distance and 0.9 normalized exposure. It has no nominal duration or energy columns. The later 30 W export is separate. Both run receipts match K6 and A2. Dijkstra matches the Python digest at ab43e47 and 4c72f39. No tested candidate matches the A* digest. These are code-set comparisons, not unique producing checkouts.
- Iteration 025 lists the shopping subset separately from the full scenario in its [outcome](../../iteration/iteration-025/outcome.md). Only the latter is linked to the two facility ZIPs. Its three CSV inputs match the exact Git blobs under doc/plan at 0a437ed. Today's doc/data-sources copies match after CRLF normalization. Both digests are retained. The facility score table has SHA-256 `17034a59cc46774526fc436f4e465c985794e23647f48f91f76a46fadab1d4e4`. The embedded float A1 and separate score override D2 both name this table.
- The historical D.3 benchmark identifies B2_H0_cross_regional_v1, 0.6673575980556617 resident walk trips per person per day, excluding rbW. Its reported H0 manifest digest is `8fab082dd8e90cd676354a5d8f28dd61b943653b9b10e738dfce84dcbd31276e`. Only its own manifest and OD table were available here. The other nine listed files and the referenced H0 manifest were not verified. The OD file SHA-256 is `9c87d858380119468ddbe5ea2303b070a497f9d9bfc61035d7f01c08a3bafe54`. The K20 archive, version and embedded manifest match. The downstream Git ID and notebook and loader digests are reported by that manifest only.

## Source receipts

| Source | SHA-256 |
|---|---|
| Study file, hannover-part1-v4/study.json | `6b8a4cfadcc11395d186ee03d0d5a1da237697a624ee6f5c806f2a1e66e0898e` |
| Study config only, canonical JSON | `9e01c5e812ad2f29e1673853d36114b27704e21f404be4e2933e661ee313df8d` |
| GHSL source ZIP, raw/ghsl.zip | `736d07c99453834235d62c2c9eab9f37450809d6621b9ea8d6255e4ae7f44dd1` |
| GHS_POP_E2020_GLOBE_R2023A_54009_100_V1_0_R3_C19.tif | `2257e7522ceb7b43721021cefc84c1a6b19b0332b6bd7cd707abff63af4398bd` |
| Original native crop, population.tif | `9843e547638a9d362112aa769f858526e2efef3e4543d76b272236054cc91864` |
| BKG VG250 2025-01-01, vg250-hannover.gml | `1c328f829cbf465c147c028ab291e713a8cf917c1c3de85701c6e6376eec208a` |
| MiD 2023, MiD23_SAE_Gemeindedaten.xlsx | `036acf4cd3cf3993a8e8f0547130500fcc245087519180487bc3902a5b40462f` |
| Geofabrik niedersachsen-261003.osm.pbf, raw/osm-source.osm.pbf | `2ab20a995e07d54afcf919b77fd379aa2043923e5c9fa8a84378b930b5b1dd6d` |
| osm/features.gpkg | `6678ed0b55cb58dbfc23b570dda5474d42da78f984563cae910cde673e65e8a6` |
| LGLN DGM1, hannover-part2-terrain-v1/terrain.json | `fddb68566fc21416d078adc574ebd65337fd919ea8b145c78a3e1c9e696e2686` |

All 70 study files and 120 terrain tiles matched. GHSL source window (7507, 8723), size 323 × 135, matched the 100 m ESRI:54009 crop in values, masks, CRS and transform. The A2 study and terrain signatures match canonical JSON hashes. Canonicalization uses sorted keys, compact separators and ASCII escaping. No separately signed study configuration file is assumed.

These are local observations. For the required consumer receipts, see the [researcher review](../PLATFORM_CODE_AUDIT.md#phase-2-research-impact-verification).
