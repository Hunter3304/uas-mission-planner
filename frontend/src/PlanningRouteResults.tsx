import { berlinDisplay } from './scenarioTime'
import type { PlanningRun, Preview } from './usePlanningRun'

const stages: Record<string, string> = {
  H: 'H0–B2 demand',
  network: 'Directed walking network',
  A1: 'Spatial A1',
  attractiveness: 'Facility attractiveness',
  D: 'M4 assignment',
  E: 'Pedestrian exposure',
  A2: 'Flight graph assessment',
  screen: 'Flight graph exposure screening',
  O: 'Flight optimization',
}
const graphActions = {
  reuse: 'Compatible flight graph available.',
  prepare: 'Prepare a flight graph for this mission.',
  screen: 'Reuse the physical graph and prepare its E screen.',
}
const weightedSearchStatus = {
  optimal: 'Lowest weighted score within the distance budget',
  best_found: 'Lowest weighted score among candidates found',
  no_feasible_route: 'No feasible route within the distance budget',
  no_candidate: 'No route found within the distance budget',
  search_limit_no_route: 'Search limit reached before finding a route',
}

export function PlanningRunProgress({ run, preview, failure, onRetry }: {
  run?: PlanningRun; preview?: Preview; failure: string; onRetry: () => void
}) {
  return <>
    {failure && <p role="alert">{failure}</p>}
    {preview?.problems.map(problem => <p role="alert" key={problem}>{problem}</p>)}
    {preview?.flight_graph && !run && <p>
      {graphActions[preview.flight_graph.action]}
      {' '}Assessment through {berlinDisplay(preview.flight_graph.interval.mission_end)} · Exposure windows {preview.flight_graph.windows.join(', ')}
    </p>}
    {preview && !run && Object.keys(preview.artifacts).length > 0 &&
      <p>Reusable stages: {Object.keys(preview.artifacts).map(stage => stages[stage]).join(', ')}</p>}
    {preview && !run && !preview.problems.length && !Object.keys(preview.artifacts).length &&
      <p>The plan requires artifact preparation.</p>}
    {run && <section aria-label="Planning progress" aria-live="polite">
      <p>Run {run.state} · {run.request.exposure_model} · {run.request.approach}</p>
      {run.stages.A1?.artifact_version && <p title={run.stages.A1.artifact_version}>
        {run.request.preparation === 'source' ? 'Generated A1' : 'Reference A1'} · {run.stages.A1.artifact_version.slice(0, 8)}
      </p>}
      <ul>{Object.entries(run.stages).map(([stage, item]) =>
        <li key={stage}>{stages[stage]} · {item?.state ?? 'waiting'}{item?.artifact_version && <> · <code title={item.artifact_version}>{item.artifact_version.slice(0, 8)}</code></>}</li>)}</ul>
      {run.error && <p role="alert">{run.error}</p>}
      {(run.state === 'failed' || run.state === 'interrupted') && <button type="button" onClick={onRetry}>Retry planning run</button>}
    </section>}
  </>
}

export default function PlanningRouteResults({ run, routeIndex, onRoute, exportUrl }: {
  run: PlanningRun; routeIndex: number; onRoute: (index: number) => void; exportUrl?: string
}) {
  const result = run.result
  if (!result) return null
  const active = result.routes?.[routeIndex]
  const weighted = result.weighted_sum
  return <section aria-label="Artifact planning result">
    {result.routes ? <>
      <p>{weighted ? weightedSearchStatus[weighted.status] : <>{result.routes.length} route alternatives · {result.complete ? 'Search complete' : 'Search limit reached'}</>}</p>
      {result.independent_mission_acceptance !== undefined && <p>
        {result.independent_mission_acceptance ? 'Independently accepted mission' : 'Local research assessment · independent acceptance pending'}
        {result.graph_version && <> · Graph <code title={result.graph_version}>{result.graph_version.slice(0, 8)}</code></>}
        {result.exposure_version && <> · E <code title={result.exposure_version}>{result.exposure_version.slice(0, 8)}</code></>}
      </p>}
      {weighted && active && <p>
        {active.distance_m.toFixed(1)} m · exposure {active.exposure_people_m_per_km2.toFixed(2)} people·m/km²
        {active.weighted_score !== undefined && <> · weighted score {Number.isFinite(Number(active.weighted_score)) ? Number(active.weighted_score).toFixed(2) : active.weighted_score}</>}
      </p>}
      {!weighted && result.routes.length > 0 && <label>Route alternative<select value={routeIndex} onChange={event => onRoute(Number(event.target.value))}>
        {result.routes.map((route, index) => <option value={index} key={index}>
          {route.distance_m.toFixed(1)} m · exposure {route.exposure_people_m_per_km2.toFixed(2)} people·m/km²
        </option>)}
      </select></label>}
      {active?.traversed_windows.map((item, index) => <p key={index}>{item.window_id} · {item.distance_m.toFixed(1)} m</p>)}
      {active?.window_crossings.map(crossing => <p key={crossing.at}>
        {berlinDisplay(crossing.at)} · {crossing.from_window} → {crossing.to_window} · {crossing.edge_offset_m.toFixed(1)} m along the edge
      </p>)}
    </> : <>
      <p>{result.status}{result.message && ` · ${result.message}`}</p>
      {result.length_m != null && <p>{result.length_m.toFixed(1)} m · exposure {result.pedestrian_exposure_m?.toFixed(2)} m · objective {result.objective_cost?.toFixed(2)}</p>}
      {result.pedestrian_exposure && <p>Departure exposure window {result.pedestrian_exposure.window.id}</p>}
    </>}
    {exportUrl && <a href={exportUrl} download>Export planning result</a>}
  </section>
}
