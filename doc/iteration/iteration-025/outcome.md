# Iteration 025 — D.1 destination attractiveness

## Part 1 daily shopping replay

The facility-based CLI completed against the fixed Hannover spatial A1,
stratified K20 with a 5,000 m network limit. See the [implementation plan](../../plan/iteration-025.md)
for the command and source tables. The run reused 206,601 path rows and
reproduced the legacy score and purpose list for all 12,728 destination IDs.

| Shopping profile result | Destination count |
| --- | ---: |
| Complete shopping score | 87 |
| Partial shopping subtotal | 12 |
| Shopping match with no score | 1,031 |
| No daily-shopping rule match | 11,598 |

The bundle contains 12,728 destination rows, 15,571 type rows and 18,794
feature rows. Of those features, 100 contributed a score, 646 lacked a mapped
rate and 485 lacked a supported occupied area. The remaining feature rows are
outside the shopping profile. Of the 100 scored facilities, 64 use an explicitly
logged area fallback. The area policy requires a building footprint or a
shop polygon covered by a building. A point can use an unambiguous same-name
containing building. When occupation by floor is unverified, the footprint
provides a one-floor estimate. Large retail-site polygons without suitable
building evidence retain their geometry area in the audit table.

The artifact version is
`bd388169aa697d4b940f351c077a762bb450fce3a57bb2121bae8273eb9c4748`.
Read-back checks verified hashes, schemas, destination and detail keys,
per-feature area-times-rate calculations, and per-destination reconciliation.
Destination `48502` has 7,085.271957 m² at the supermarket rate of 1.2
and a shopping score of 8,502.326348 customers/day.

The targeted backend run passed 24 tests. One existing API test was excluded
from that run after it stalled in the broader selection. Ruff passed for the
changed Python files. The shopping artifact is local. The reserved SONIA
delivery folder is for the final full-destination export.

## Part 2 full-destination scenario

The `facility-based` command with
`--full-rate-table doc/data-sources/iteration-025-full-profile.csv` ran on the same
206,601 A1 paths. All 12,728 destinations have positive scenario scores and
match the legacy values in A1 when replayed. The final artifact version is
`a9796710695ef4e1d45125550e3b960264e9bfec8b020a3ea4aed6e87ef04dd8`.

| Output or evidence | Count |
| --- | ---: |
| Destination totals | 12,728 |
| Destination and facility-type subtotals | 16,591 |
| Feature audit records | 18,794 |
| Scored facilities | 18,791 |
| Duplicate named representations excluded | 3 |
| Published Table 3 rate, including imputed floor areas | 585 |
| Transferred workplace attendance | 5,795 |
| Education attendance assumption | 1,612 |
| Other scenario rate assumptions | 10,799 |
| Scored facilities using a fallback for size or rate | 18,755 |

Observed facilities were classified into 13 purpose buckets, including explicit
preschool and unspecified school or shopping groups. Broad default parameters
are scenario inputs. This export measures estimated arrivals across transport
modes, with incomplete empirical calibration for Hannover walking arrivals.
It preserves the source and status of each size and rate.

Independent Parquet read-back checked input and artifact hashes, schemas and
row keys against the fixed A1, every size-times-rate contribution, and every
type and destination subtotal. The targeted suite passed 25 tests, with the
same precomputed API test deselected. Ruff and the diff whitespace check passed.

The three Parquet files, manifest and validation report were uploaded to
`NIGHTFAST/D/A/destination_attractiveness/`. The full profile CSV was uploaded
to `NIGHTFAST/D/A/` alongside the Part 1 inputs. All six uploaded files were
read back and matched byte-for-byte.

## D.2 replay with the full-destination scores

Run `study-pedestrian-weight --a1-bundle <fixed-a1-directory> --model D0
--attractiveness-bundle <full-scenario-directory> --output-root <directory>`.
The replay preserves the K20, 5 km candidate set, paths, walking demand, and
D0 distance decay of 500 m with exponent 2. It applies the new scores by
`destination_id` at full precision. The assignment includes the exact applied
scores in `destination_scores.parquet`, and the A1-compatible
`walking_paths.parquet` retains its original integer score field. The latter
also contains the trip allocations calculated with the new scores.

Independent checks verified the source score join, all 206,601 path weights
and trip allocations by origin, demand conservation, and archive file hashes.
The assignment version is
`ce579321d80435c7b4220a5d1bdda72fb97084da751f7497eca5cd3eb09c3b42`.

Uploaded `hannover-d2-stratified-equal-k20-5000m-facility-based.zip` to
`NIGHTFAST/D/D.2/` and verified the remote size and SHA-256.

## Standalone A1 with embedded facility attractiveness

Run `study-pedestrian-rescore-a1 --a1-bundle <fixed-a1-directory>
--attractiveness-bundle <full-scenario-directory> --output-root <directory>`.
The resulting spatial A1 contains the original four table filenames and column
names. Only the values and type of `walking_paths.destination_attractiveness`
change. The column uses float64 for the full-precision values. The manifest
and table metadata identify the base A1 and scoring artifact.

The artifact version is
`57bba37edfa1114b13cd529fd6881e70420c265345bd2ebc3d646dfaf3c734ad`.
Checked the values of all other columns and the exact score join. Replaying
this A1 with `study-pedestrian-weight --model D0` reproduced every path probability
and daily allocation from the facility-based D.2 delivered above.

Uploaded `hannover-d1-a1-stratified-equal-k20-5000m-NEW-facility-attractiveness.zip`
to `NIGHTFAST/D/D.1/` and verified the remote size and SHA-256.
