# Iteration 031 — Implementation and verification

## Delivered on the feature branch

- The artifact planning API and Hannover regional panel support preparation
  previews, compatible artifact reuse, source builds, persisted progress,
  checkpoint retry and result GeoJSON.
- Directed facilities use the existing full facility rules with the
  destination identities of their exact A1 network. D uses M4 with the
  packaged exponent 1.297. E0 (MiT) is the default and the three B2 profiles
  are selectable when their registered inputs are available.
- O0 reads the same verified exposure bundle as the map. Qualified
  arrival-aware missions use the existing graph compatibility checks and
  report alternative routes, per-window distance and exposure, and the
  same within-edge transition times and positions used for scoring.
- The existing snapshot planning mode and unversioned layer API remain
  available. [Local setup](../../doc/setup.md#artifact-based-pedestrian-planning).

## Verified

| Check | Result |
| --- | --- |
| Fixed A1 import | Verified the archived ZIP and its extracted bundle at `81d2878d…`, containing 200,024 candidate paths and 23,639,180 segments. |
| Local timing inputs | Loaded E0 MiT and the three verified model-specific packages from the local `B2_selected_v1.1` delivery. |
| Source preparation | The Hannover H0 replay produced 445,017.119894626 daily walking trips. The WP1 builder published verified local graph `cdc10049…`. These inputs identify a local source reproduction. |
| Directed score integration | A compact directed study produced A1, positive full facility scores, a conserving M4 assignment and a verified E output. All 28 existing WP1 A1 tests passed in isolation. |
| Source orchestration | The web worker built H, network, A1, facility scores, M4 and E from a compact study, persisted each checkpoint and dispatched O0. The optimizer was substituted only at the API boundary for this test. |
| Real Hannover route | Reused local directed A1 `36c5ac55…` and its matching network `b9ff681d…`. Facility scoring covered all 12,134 selected destinations. M4 assigned 425,926.7364 daily trips and recorded 19,090.3835 unassigned. MiT E0 `ca84b4f8…` and O0 A* produced a 3,999.7467 m route with 2,122.6974 m of normalized exposure. |
| Real Hannover exposure | The same M4 assignment `fdb21bd3…` also produced E0-B2 `dcadbff1…`, E1-B2 `afa491f2…` and E2-B2 `d2666f80…`, each with 18,574 cells. |
| Reuse and retry | A web planning test reused E with embedded matching lineage while upstream bundles were absent, captured a failed O0 dispatch, then resumed and exported the run. |
| Within-edge scoring | A 3,600 m fixture crossing 16:00 gives 900 m and 2,700 m in the respective windows. The test checks the exact score, edge-endpoint behavior, the search preferring a different route under traversal costs, and the reported transition. |
| Flight graph adapter | Registered a schema 3 synthetic graph with its pinned acceptance receipt and ran prospective replay through the web adapter's selected graph. Changed flight assumptions and an unscreened E version were rejected. |
| Backend | The complete suite passed 725 tests with one skip. Later focused checks covered source orchestration and the pinned exposure layer. The final flight-graph, planning API and arrival-aware regression passed all 39 tests. |
| Frontend | Production build and ESLint passed. Chrome passed 70 browser regressions, 14 real-stack smoke tests and a final 12-case check for regional planning, map exposure and ETA. |
| Local Hannover browser and API | Verified the four enabled E choices, MiT default, the exact-network prerequisite for reference reuse and an unblocked source-build preview against locally registered inputs. |
| Before-route grid preview | Chrome regression covers the saved snapshot at departure, then the exact E artifact after preflight and its next window after an arrival-aware result. The Hannover snapshot API returned 18,574 cells for the 13:00–16:00 window. |

## Data-dependent verification

### On-demand Hannover flight graph

Live Chrome playback of Hannover run `933a13df10584c7db5895aff375c7da1`
started at 15:59:10 Berlin time. Continuous playback switched the visible E0
canvas from `13-16` to `16-19`. At exactly 50 seconds, the drone marker and
the crossing marker coincided, 256.981 m inside edge `15:19 → 16:19`.
Seeking back to 49.9 seconds restored `13-16`. Playback made no additional
planning or exposure requests. GeoJSON retained one route and included the
same coordinate at elapsed time 50 seconds. The focused backend suite passed
52 tests and the three browser regression cases passed.

The dynamic weighted-sum Chrome run `37324e95ab154b2e8ea97a9d813f5b17`
used MiT E0, departure 15:59:10, a 14,600 m budget and weights 0.1/0.9.
It selected a single 2,771.815 m route with weighted score 2,235.1198 from
the candidates found at the label cap. The 16:00 switch was 256.981 m
inside the crossing edge. The two exported window segments covered
1,500.000 m and 1,271.815 m, and their exposure values reproduced the
exported score. The result and GeoJSON contained one route each.

After configuring the local A1 baseline, the regular planning API resolved
all four saved E bundles. The MiT E0 reuse run built its first flight graph
and returned three candidates in 206 seconds. The shortest route switched
windows at 16:00, 48.376 m into an edge. A repeat with the same mission
reused both the physical graph and the exposure screen and completed in
33 seconds through the API. A live Chrome repeat showed the within-edge
transition and export link in 69 seconds. All three runs reused the ground
artifacts.

The real Chrome run resumed at MiT E0 `ca84b4f8…`, already produced from
the locally generated A1. The isolated web worker started without a flight
graph, built and validated physical A2, published the screen for 13:00–16:00
and 16:00–19:00, and ran arrival-aware search on screened graph
`43e25232…`. The inputs were Rheumapraxis Hannover–Podbielskistraße to
Medizinische Hochschule Hannover, 1 January 2027 at 15:59:10 Berlin time,
100 m AGL, 30 m/s, no additional clearance, and a 14,600 m budget.

The search found three candidates before reaching the 40,000-label cap.
The shortest displayed candidate was 2,615.3469 m. It switched at 16:00
exactly 1,500 m along the flight and 48.3761 m into the crossing edge.
Chrome displayed the transition, loaded both window layers by the same
E version, and exported the same transition in GeoJSON. An independent
geometry replay agreed with the raw traversal costs of all three
candidates. Local modeled constraint coverage was verified. Independent
mission acceptance was absent.

The flight, planning and O0 backend regression passed 96 cases. The final
graph and planning regression passed 40 cases, and 12 Chrome cases verified
regional planning, exposure and ETA. A before/after comparison of the
available historical 30 W graph with the same E2 bundle, departures,
distance budget and label cap matched all reported fields except measured
runtime. These two historical comparison replays reached their label cap
without routes.

### Reference input and independent acceptance

The original directed network `1f43ec1c…` required to rescore the reference
A1 is still unavailable in the checked local sources. The web preview
reports this when no compatible D or E can be reused. Local source builds
use a separately identified network and emit a new A1. The archived
reference remains fixed.

The researcher-approved Hannover arrival-aware mission remains open even
though a locally verified flight graph now supports the real browser case.
See the [planning scope and acceptance criteria](../../plan/iteration-031.md).
