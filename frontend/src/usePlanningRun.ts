import { useEffect, useState } from 'react'
import type { Geometry } from 'geojson'
import { getJson, postJson } from './api'
import type { PedestrianWindowId } from './pedestrianTime'
import type { FlightInterval, FlightTiming } from './scenarioTime'

export type ExposureModel = 'E0' | 'E0-B2' | 'E1-B2' | 'E2-B2'
export type Approach = 'O0' | 'arrival-aware' | 'dynamic-weighted-sum'
export interface PlaybackPoint {
  elapsed_s: number
  position: [number, number]
}
export interface WindowCrossing {
  at: string
  position: [number, number]
  edge_id?: string
  edge_offset_m: number
  from_window: PedestrianWindowId
  to_window: PedestrianWindowId
}
interface RouteAlternative {
  geometry: Geometry | null
  distance_m: number
  exposure_people_m_per_km2: number
  weighted_score?: string
  playback_points?: PlaybackPoint[]
  traversed_windows: { window_id: PedestrianWindowId; distance_m: number }[]
  window_crossings: WindowCrossing[]
}
interface PlanningResult {
  geometry?: Geometry | null
  length_m?: number | null
  status?: string
  message?: string
  pedestrian_exposure_m?: number | null
  objective_cost?: number | null
  pedestrian_exposure?: { window: { id: PedestrianWindowId }; layer_identity: string }
  routes?: RouteAlternative[]
  complete?: boolean
  weighted_sum?: {
    status: 'optimal' | 'best_found' | 'no_feasible_route' | 'no_candidate' | 'search_limit_no_route'
  }
  graph_version?: string
  exposure_version?: string
  independent_mission_acceptance?: boolean
  timing?: FlightTiming
  departure?: string
  speed_m_s?: number
  modeled_constraint_coverage?: { assessed_interval?: FlightInterval }
}
interface RunOptions {
  configured: boolean
  reference_a1: { version: string; archive: string | null }
  artifacts: Record<string, string>
  problems: string[]
  exposure_models: { id: ExposureModel; available: boolean; reason?: string }[]
  arrival_aware: boolean
}
export interface Preview {
  artifacts: Record<string, string>
  problems: string[]
  flight_graph?: { action: 'reuse' | 'prepare' | 'screen'; interval: FlightInterval; windows: PedestrianWindowId[] } | null
}
export interface PlanningRun {
  id: string
  state: 'queued' | 'running' | 'failed' | 'interrupted' | 'complete'
  request: { approach: Approach; exposure_model: ExposureModel; preparation: 'reuse' | 'source' }
  error?: string
  stages: Record<string, { state: string; artifact_version?: string; error?: string } | null>
  result?: PlanningResult
}

export function usePlanningRun(datasetId: string, enabled: boolean) {
  const url = `/api/datasets/${encodeURIComponent(datasetId)}/study/planning`
  const storageKey = `regional-planning-run:${datasetId}`
  const [id, setId] = useState(() => enabled ? sessionStorage.getItem(storageKey) : null)
  const [run, setRun] = useState<PlanningRun>()
  const [options, setOptions] = useState<RunOptions>()
  const [preview, setPreview] = useState<Preview>()
  const [failure, setFailure] = useState('')
  const [pollRevision, setPollRevision] = useState(0)

  useEffect(() => {
    if (!enabled) return
    const active = new AbortController()
    getJson<RunOptions>(`${url}/options`, active.signal)
      .then(setOptions)
      .catch(error => { if (!active.signal.aborted) setFailure(error.message) })
    return () => active.abort()
  }, [enabled, url])

  useEffect(() => {
    if (!id) return
    const active = new AbortController()
    let timer: ReturnType<typeof setTimeout> | undefined
    async function poll() {
      try {
        const next = await getJson<PlanningRun>(`${url}/runs/${id}`, active.signal)
        if (active.signal.aborted) return
        setRun(next)
        setFailure('')
        if (next.state === 'running' || next.state === 'queued') timer = setTimeout(poll, 750)
      } catch (error) {
        if (!active.signal.aborted) {
          setFailure(error instanceof Error ? error.message : 'Cannot read the planning run.')
          timer = setTimeout(poll, 3000)
        }
      }
    }
    void poll()
    return () => { active.abort(); clearTimeout(timer) }
  }, [id, pollRevision, url])

  function clear() {
    setId(null)
    setRun(undefined)
    setPreview(undefined)
    setFailure('')
    sessionStorage.removeItem(storageKey)
  }

  async function submit(request: unknown, previewOnly: boolean, signal: AbortSignal) {
    setFailure('')
    const plan = await postJson<Preview>(`${url}/preview`, request, signal)
    if (signal.aborted) return
    setPreview(plan)
    if (previewOnly || plan.problems.length) return
    const next = await postJson<{ id: string }>(`${url}/runs`, request, signal)
    if (signal.aborted) return
    setRun(undefined)
    sessionStorage.setItem(storageKey, next.id)
    setId(next.id)
  }

  async function retry() {
    if (!id) return
    try {
      await postJson<{ id: string }>(`${url}/runs/${id}/retry`, {})
      setPollRevision(value => value + 1)
    } catch (error) {
      setFailure(error instanceof Error ? error.message : 'Cannot retry the planning run.')
    }
  }

  return {
    id, run: run?.id === id ? run : undefined, options, preview, failure, clear, submit, retry,
    exportUrl: id ? `${url}/runs/${id}/result.geojson` : undefined,
  }
}
