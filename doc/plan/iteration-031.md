# Iteration 031 — Regional planning with H–D–E–O artifacts

Status: feature implementation in review.

## Goal and scope

Update the Hannover regional planner so a user can choose an exposure model
and a flight optimization method, then plan with saved artifacts or build
the pipeline from its source inputs. Show the data actually used by the
map, the optimizer and the exported result. Keep the existing regional
planning controls and other dataset workflows available.

## Reference inputs and model defaults

| Stage | Iteration 031 setting |
| --- | --- |
| H | Fixed H0–B2, with archived H artifact `35e5ce75…`. It applies the B2 municipal rate CSV to GHSL residential population shares. The archived rate is about 0.66736 walking trips per resident per day. |
| A1 | The original reference remains `NIGHTFAST-Handover/A1/A1_Hannover_K20_S50_directed_v1.zip`, artifact `81d2878df96146cb656d016f12169f3d365e2ec2abbbbd7b9a8cd8049f2f5212`. Configure the verified local A1 `36c5ac55…` for routine planning while the original walking network is unavailable. |
| D.1 | Read the directed paths and ordered segments in A1. The reference uses stratified K20, a 5,000 m walking-network limit, four equal-width distance bands, five nominal places per band and seed 42. A source build uses the same settings. |
| D.2 | Apply the Iteration 025 full facility-based attractiveness rules to the directed destinations. Fix distance impedance to Yao Yao's M4 inverse-power model with exponent 1.297. Record the score artifact and the effective M4 configuration independently. |
| E | Offer E0 (MiT), E0-B2, E1-B2 and E2-B2. Default to E0 (MiT). Resolve all four from the same D assignment in a model comparison. |
| O | Default to O0 weighted sum with initial distance and exposure weights of 0.1 and 0.9. Offer Yao Yao's arrival-aware search for compatible flight missions. |

The reference A1 is a spatial input. Aircraft origin, destination and
departure time can change while its identity stays fixed. The historical
A1 already contains legacy attractiveness values. Store the new facility
scores as a separate versioned artifact keyed to this exact A1, and apply
them during D.2 weighting. The existing facility scorer uses historical
undirected destination IDs. Extend it to use verified directed facility
attachments and destination identities, and reconcile facility scores,
candidate paths and assigned trips before publication.

For each origin, M4 weights each candidate by its facility attractiveness
divided by its positive walking-network distance raised to 1.297. Normalize
the weights within that origin and multiply them by its daily departures.
Pin the bundled M4 configuration and reject zero-length candidate paths
through the existing M4 validation. Record the M4 configuration identity
with each D artifact. D artifacts produced with other impedance settings
require new weighting before downstream reuse under this plan.

See the [H0 and accepted A1 record](../architecture/downstream-run-lineage.md#hannover-reference-and-open-link)
and the [full facility attractiveness and D.2 replay](../iteration/iteration-025/outcome.md).
See the [bundled M4 configuration](../../backend/src/uas_planner/acquisition/config/distance_impedance.json)
and [M4 verification](../iteration/iteration-026/outcome.md).

### Exposure choices

| UI label | Model and timing input |
| --- | --- |
| E0 (MiT) | E0 with built-in weighted MiT 2023 Niedersachsen walking departure and duration distributions, treated as independent. |
| E0-B2 | E0 with the product of the corresponding B2 sample's departure and duration marginals. |
| E1-B2 | E1 with a B2 joint departure-duration distribution shared across paths. |
| E2-B2 | E2 with B2 joint distributions selected by each path's walking-network length. |

Pin the three model-specific B2 profile packages, using
`B2_selected_v1.1` as the proposed release baseline. Validate their
manifests, content hashes and model IDs before enabling them. Each E
artifact contains the seven Europe/Berlin windows. The E model determines
the density in those windows. The O method determines when they are used.

See the [MiT inputs](../../backend/src/uas_planner/pedestrian/exposure/mit.py)
and [Hannover E verification](../iteration/iteration-030/outcome.md#exposure-migration).

## Two ways to plan

### Use existing artifacts

Resolve from the selected E configuration back to the fixed A1. Resume
from the furthest downstream stage whose exact upstream identities and
effective model settings match this request.

| Available compatible artifact | Work to run |
| --- | --- |
| E | Plan with O using that E version. |
| D | Build the chosen E, then plan. |
| Reference A1 | Reuse or compute the directed facility scores, build D and E, then plan. |
| Reference A1 archive is available but unregistered | Validate and register the archive, then resume at A1. |
| Reference A1 is unavailable | Show the missing input and offer the source build. |

A study ID or the label E0 alone is insufficient to identify a reusable
artifact. Match the study and grid, A1 and D identities, the score artifact
and impedance settings, and the E model and timing package. Treat invalid
bundles as unavailable and report the validation reason. Changing only
aircraft endpoints or departure within the supported study can reuse H,
A1, D and the selected E. Changing the E choice can reuse H, A1 and D.
For arrival-aware runs, resolve the flight graph independently. A missing
matching graph should trigger on-demand mission assessment when the source
inputs are available.

### Build from source

1. Check the study and source files, including GHSL, municipal boundaries,
   the B2 walking-rate CSV, and the OSM files for the directed network and
   facility scoring. Check the selected timing package for B2 and the
   terrain and mission inputs for O.
2. Generate H0–B2 and the directed walking network from the configured
   sources. Build the stratified spatial A1 with the fixed settings.
3. Score the directed facilities and destinations, then build the D.2
   assignment and the selected E artifact.
4. Run the selected O method when the flight inputs are eligible. Publish
   each completed stage and save a checkpoint so a retry can resume from
   the last verified output with the same settings.

Keep the output of a source build versioned separately from the reference.
Show its actual A1 ID and source identities before planning, including
whether it matches the archived inputs. Exact reproduction of the reference
requires the original directed network `1f43ec1c…` and the archived H
inputs. The network was unavailable in the checked paths and share. Using
the archived H with the local network reproduced total and per-share
demand, but 26,779 candidate pairs were exclusive to each of the reference
and local outputs. The source-build workflow can run with a compatible
network and explicitly report the resulting A1 version.
[Reference versus local rebuild](../iteration/iteration-030/outcome.md#full-a1-replay-with-the-archived-h0-and-local-network).

## Frontend

Extend the existing regional routing panel and map.

- Provide a preparation choice, **Use existing artifacts** by default and
  **Build from source** as an explicit action. Before starting, show the
  resolved starting stage and any missing inputs.
- Show fixed H0–B2, A1 and D settings in a compact data summary. Show
  **Reference A1** or **Generated A1** and the actual version. Put hashes
  and profile receipts in expandable run details.
- Add **Exposure model** and **Optimization method** selectors. Keep the
  existing aircraft endpoints, departure time, terrain and flight inputs.
  Show weights and solver controls for O0, and the applicable distance
  budget and eligible flight mission for arrival-aware search.
- Show each stage as reused, queued, running, complete, failed or blocked.
  A user can reload the page to recover progress and retry a failed run
  from its last valid checkpoint. Show the failed stage and what is missing
  or invalid.
- For arrival-aware runs, show the calculated assessment horizon and whether
  the graph will be reused or generated. Show separate progress for physical
  graph assessment, screening against the selected E, and route search.
  Label locally generated results with their research status and show
  independent acceptance only when a matching receipt exists.
- For O0, show the route, distance, exposure, weighted objective and the
  departure window used throughout the route. For arrival-aware search,
  show the route alternatives, distance and exposure for each, and the
  windows traversed by the selected route. Show whether search completed.
- Fetch map density by the exact E artifact version and window. For a route
  spanning multiple windows, let the user inspect each window and show
  where the route switches windows. Clear or mark obsolete results when
  model or mission inputs change, so the map and result never imply a
  different exposure source. Include the same lineage in the result export.

## Backend interfaces

The current regional route API accepts mission inputs and an objective.
The map exposure API reads the active snapshot for a requested time window.
The staged CLI and Python services already provide the underlying H, A1,
D, E and O entry points. Add a thin orchestration and artifact-selection
layer that calls those services. The following routes are proposed, relative
to `/api/datasets/{dataset_id}/study`.

| Interface | Responsibilities |
| --- | --- |
| `GET /planning/options` | Return the pinned reference and input status, four E choices, supported O methods, defaults, and available artifact IDs for the study. Include unavailable reasons. |
| `POST /planning/preview` | Validate a draft request and resolve its reuse or source-build steps. Return compatible inputs, the planned first stage, and missing prerequisites without starting a job. |
| `POST /planning/runs` | Accept the chosen preparation mode, E configuration, mission and O settings. Validate compatibility again and return a run ID and initial stage states. |
| `GET /planning/runs/{run_id}` | Return persisted progress, stage input/output IDs, diagnostics and the final result when available. |
| `POST /planning/runs/{run_id}/retry` | Resume with original settings and revalidate the checkpoint artifacts. |
| `GET /pedestrian-exposure?scenario={window}&artifact_version={id}` | Load the specified E artifact and return window geometry, density and identity. Retain the existing active-snapshot behavior for callers that omit the version. |
| `GET /planning/runs/{run_id}/result.geojson` | Export the chosen route or route alternatives with exposure, objective values and the actual H, network, A1, score, D, E and flight input identities. |

Run preparation and optimization outside the request thread. Persist the
input fingerprint and stage references using the existing artifact and
Logbook facilities where appropriate. Validate again before publishing
completed artifacts. Deduplicate concurrent builds for an identical
stage input fingerprint. Resolve API artifact IDs through registered data
roots and retain verified manifests and payload hashes. A preview is
informational, and starting or resuming a run rechecks the input identities.

### Flight optimization dispatch

**O0** should use the existing weighted objective and its route validation,
but load the run's explicit E version. Its exposure is evaluated with the
departure window along the entire route.

**Arrival-aware** uses the existing search and evaluates each route portion
at traversal time. Reuse an existing compatible graph when available and
build one for the requested mission when needed. The pedestrian preparation
choice determines the H–D–E inputs. Both choices can build a missing flight
graph if the mission sources are available.

#### Build and validate a flight graph for the selected mission

1. **Resolve the mission and assessment horizon.** Use the chosen departure,
   endpoints or coordinate overrides, terrain, altitude, speed, clearances,
   physical distance budget, restriction profile and planning assumptions.
   At constant cruise speed, the distance budget divided by speed gives the
   required assessment duration unless a supported stricter physical limit
   also applies. Derive time in UTC and use Europe/Berlin for exposure
   windows. Preserve precise decimal inputs for budget checks. Keep
   computation budgets independent from physical flight limits.
2. **Prepare physical A2.** Reuse the current `build_full_horizon_graph`
   and schema 3 publisher. Assess terrain, building obstacles, restrictions,
   nodes, edges and endpoint connectors for the entire required interval.
   Save the graph as a versioned checkpoint. Reject an incompatible cached
   graph, an invalid endpoint, missing physical evidence or a horizon outside
   the supported contract with a stage-specific diagnostic.
3. **Screen with E.** Verify the selected E version, then screen the graph
   with `screen_flight_graph` for every exposure window intersecting the
   assessment interval. Keep physical eligibility, E coverage and E values
   visible in diagnostics. Preserve a reusable physical graph when only
   the E model changes. Publish and reload the screened graph and check its
   bindings to the exact mission, physical assessment and E version.
4. **Run dynamic O and validate its results.** Invoke the existing
   arrival-aware search with the verified graph, speed and budget. Check
   route continuity, endpoint and interval coverage, precise budget limits
   and traversal exposure. Use the existing within-edge splitting and the
   same E version for the map and GeoJSON. Report incomplete search and
   distinguish disconnected endpoints from a connected graph with no route
   within budget.

Implement locally generated **research planning** as an explicit path for
graphs produced by this run after full validation. Share the existing
mission, coverage and graph verification logic. Keep the independently
accepted workflow for qualified missions and its external receipt checks.
Do not derive an acceptance receipt from the generated graph. Report
modeled constraint coverage, independent mission acceptance and operational
authorization as separate fields. A new local graph cannot take the place
of the pending approval for the replacement Hannover A2.

Use the existing planning API to preview reusable graph stages, queue graph
preparation, expose checkpoints and retry from the last verified stage.
Cache physical graph assessment by mission and physical input identities.
Cache exposure screening by physical graph, E version and window set.
Changing endpoints, departure or a physical constraint requires a compatible
assessment for the new mission. Changing only E can reuse the physical
assessment when its mission still matches. Scope local research results to
the graph generated and controlled by the job.
[Flight graph and mission compatibility](../flight-graph-interface.md).

#### Real Hannover integration case

Use Rheumapraxis Hannover–Podbielskistraße to Medizinische Hochschule
Hannover, 1 January 2027 at 15:59:10 Europe/Berlin, 100 m AGL, 30 m/s,
zero horizontal and vertical clearance, and a 14,600 m distance budget.
Use an E artifact available for the test study, with its precise A1 lineage
recorded. The budget calls for about 8 minutes 6.667 seconds of assessment.
The screen must include 13:00–16:00 and 16:00–19:00. If a valid candidate
flies for more than 50 seconds, verify its transition at 16:00, around
1,500 m of constant-speed cruise from departure. If the selected mission
cannot produce an eligible route, retain the stage diagnostics and use
a separate assessable Hannover case for the end-to-end success check.

#### Exposure window changes within an edge

During arrival-aware search, use the actual traversal time for each part of
an edge. When a Europe/Berlin exposure window changes during traversal,
split the edge's exposure calculation at the position reached at that
instant, even if the boundary falls between graph nodes. Score the
distance before the boundary with the earlier window and the remaining
distance with the later window from the same E artifact. The new window
starts at the boundary instant. Apply these costs during route search.
The map and export show the same transition time and position.

Use this acceptance fixture with E2-B2. Start a single 3,600 m edge at
15:59:30 Berlin time at a constant 30 m/s and reach its end at 16:01:30.
Place the whole edge in a fixture with uniform density within each window
and distinct density values between the two windows.

| Traversal on the same edge | Distance | Exposure window |
| --- | ---: | --- |
| 15:59:30 to 16:00:00 | 900 m | 13:00–16:00 |
| 16:00:00 to 16:01:30 | 2,700 m | 16:00–19:00 |

Verify that the raw exposure equals 900 times the earlier density plus
2,700 times the later density, and that reported normalized exposure
agrees with an independent traversal score using the recorded
normalization. In a separate fixture with competing routes, choose
densities so the split changes the preferred route at the same distance,
and verify the arrival-aware search returns the independently expected
result. Also test a window boundary exactly at an edge endpoint and
confirm that neither distance nor exposure is counted twice. On the
single-edge fixture, O0 should score all 3,600 m with the departure window.

## Delivery sequence and acceptance

| Step | Deliverable | Acceptance check |
| --- | --- | --- |
| 1. Pin and verify inputs | Register the reference A1, H lineage and timing packages. Add compatibility resolution. | The archive matches the pinned A1 and H identities. Reject wrong study, corrupt payload and wrong timing profile. Show an actionable reason when the archive is missing. |
| 2. Prepare the downstream artifacts | Add directed facility score binding. Apply the fixed M4 configuration and produce D and the four E choices from the same reference A1. | The reference A1 tables remain unchanged. Scores reconcile by directed destination, M4 weights match independent recomputation, and assignments conserve trips. Reject zero-length candidate paths and detect stale D artifacts with a different impedance. The four E artifacts preserve common coverage and record the correct package, including MiT for default E0. |
| 3. Deliver saved-artifact planning and O0 | Add run and map APIs, expose the selectors and connect O0 to the chosen E. | Test starting from E, D and A1. Verify route, overlay and GeoJSON reference the same E version. Changing aircraft departure or endpoints reuses compatible pedestrian artifacts. Existing route API and other datasets still pass their checks. |
| 4. Deliver source build and resume | Connect H, network, A1, D, E and O to job progress and checkpointing. | Run end to end on a compact directed fixture and verify a Hannover run with available source inputs. Fail a stage, reload and retry. Confirm a generated A1 has its own identity and cannot replace the reference. |
| 5. Add arrival-aware results | Connect compatible mission validation, saved-graph search and route comparison. | Verify the within-edge split, the route choice affected by the split, and the edge-endpoint boundary cases above. Verify the map and export report the transition at 16:00 and 900 m on the fixture edge. Exercise a qualified graph and a missing or incompatible graph. Display search completion and export each route with its actual graph and E versions. |
| 6. Build a missing mission graph on demand | Add physical A2 preparation, E screening and local research dispatch to the persisted planning workflow. | Start with E and no flight graph, build and verify the graph, then complete a dynamic search and export. Verify reuse on a repeated mission and physical graph reuse when only E changes. Verify changed mission inputs, missing E window coverage, insufficient assessment, an invalid endpoint, and an over-budget route are handled at the correct step. Exercise the Hannover crossing case above. |

The local B2 profile archives have been registered and verified. The
reference A1 still requires its original walking network or compatible
downstream artifacts for reuse. Independent Hannover acceptance remains a
separate check from locally generated research planning.

## Reusing the local Hannover baseline

Keep the two preparation modes in the regional panel. Configure the default
A1 in the backend, initially using the verified local directed A1 and its
matching network, facility scores, M4 and four E bundles. The original
archive remains the historical baseline and can be selected in configuration
once its exact network or compatible downstream bundles are available.
Pin the baseline for each new reuse run and resume from the latest compatible
artifact. For source runs, preserve a prepared A1 when Windows blocks
directory publication so a retry can finish that step.

## Dynamic weighted sum

Keep the two preparation modes and offer dynamic weighted sum beside static
O0. Reuse arrival-aware search and select one budget-feasible candidate by
distance weight times distance plus exposure weight times traversal exposure
divided by the existing density reference of 100 people/km². Break score ties
by shorter distance. A limited search reports the best candidate found.
Certify a budget-optimal result only when the solver certifies the exact front.
Return the selected route and its within-edge window changes in both the web
result and GeoJSON. Replay Hannover at 15:59:10 to verify the split at 16:00.

## Route playback

Include elapsed-time coordinates in new dynamic weighted-sum results. Place
the drone and select the exposure layer from one playback clock, and preload
the traversed windows from the run's E version. Keep the two preparation modes.
In Hannover, start at 15:59:10 and verify continuous play across 16:00, the
within-edge position at 50 seconds, and a reverse seek to the previous layer.
