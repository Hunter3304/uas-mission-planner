# Pedestrian experiment model identifiers

Confirmed on 3 December 2026 for the Hannover pedestrian-exposure workflow.
The current default experiment is **H0–D0–E0–O0**. Record the solver
separately, for example `H0–D0–E0–O0 (solver=astar)`. The same model
combination can be run with Dijkstra or ABIT*. The four baseline methods
already run in the application. H0, D0, E0 and O0 also have verified standalone
entry points and intermediate artifacts in the
[Iteration 023 restructuring](../plan/iteration-023.md#standalone-experiment-stages).

## Model catalogue

| ID | Name | Meaning and status |
| --- | --- | --- |
| H0 | Original SAE-based walking demand | Current baseline. Multiply each GHSL residential population share by its municipality's SAE daily trips per resident and main-mode walking share, then sum by source cell. |
| H1 | National-level harmonization | Reserved. Reference statistics and calibration rule to be specified. |
| H2 | State-level harmonization | Reserved. Reference statistics and calibration rule to be specified. |
| D0 | Adapted Huff-type destination choice | Current baseline. Select reachable candidates by walking-network distance and the configured destination cap. Weight them by the project's OSM attractiveness and distance-decay function, then normalize within each origin. Further D variants depend on the assessment of MiD B2 microdata. |
| E0 | Baseline exposure model | Current baseline, historically called M0. Distribute walking activity along paths in proportion to segment length. Use the independent MiT departure-time and duration profiles to derive outdoor density for seven Berlin time windows, with coverage reasons and person-minute accounting. |
| E1 | Behavior-aware exposure model | Uses a supplied joint departure-time and duration profile for all walking paths. The B2 test profile is preliminary. |
| E2 | Distance-aware exposure model | Selects a supplied joint departure-time and duration profile using total walking network path length. The B2 test profiles are preliminary. |
| E3 | Trajectory-aware exposure model | Reserved. The method and required inputs remain open. |
| E4 | Purpose-aware exposure model | Planned. |
| O0 | Weighted-sum optimization | Current pedestrian objective. Distance and normalized pedestrian exposure have default weights of 0.1 and 0.9. The solver searches under the existing flight constraints. |
| O1 | Pareto-based optimization | Reserved for a future approach that returns multiple non-dominated alternatives. |

## Recording an experiment

- Write model IDs in H, D, E, O order. A result that stops at H records only
  H. A result that stops at E records its H, D and E lineage. Publish the
  parameter values and input versions alongside the identifiers.
- Record a global or cell-specific multiplier as a sensitivity adjustment
  to the named demand model, for example `H0 (scale=1.2)`. Plain H0
  denotes the unadjusted baseline. Assign H1 or H2 when the corresponding
  harmonization rule and reference population have been defined.
- H0 accepts direct municipal walking rates as an alternative input for
  the same resident-demand calculation. Record the direct CSV source and
  its effective rates with the run. The workbook result is the SAE reference.
- Use E0 in new experiment descriptions. Existing `exposure_M0.parquet`,
  A1 bundles and historical Logbook references retain their published names
  and identities. A1 identifies a data bundle. E0 identifies a model.
- For E package runs, record the profile package version and hashes alongside
  the model ID. E0 can use a package to reproduce the baseline. E1 and E2
  require their corresponding packages.
- Record the optimization approach, solver, weights, applicable seed and
  computational budget independently. Distinguish the pedestrian origin and
  destination in D from the aircraft endpoints in O.

### Model record for every output

Every new staged experiment output carries the actual model history through
its own stage, including upstream results loaded from disk. Copy that history
from the selected input manifest and append the current model, implementation
version and effective settings. For a cell-specific adjustment, preserve the
factor map or a versioned copy with its checksum. Record the solver for O.

Include this record in the bundle manifest. When exporting a single file,
embed the record in file metadata or deliver a companion metadata file bound
to the data file by checksum. A recipient can then identify the models used
without access to the active project configuration.
