import type { FeatureCollection } from 'geojson'
import { getJson } from './api'
import type { PedestrianWindow, PedestrianWindowId } from './pedestrianTime'

export interface PedestrianLayer {
  state: 'ready' | 'unavailable'
  window: PedestrianWindow
  layer: FeatureCollection
  display_max_people?: number
  model_version?: string
  identity?: string
  reason?: string
}

export async function loadPedestrianLayer(datasetId: string, scenario: PedestrianWindowId, exposureVersion: string | undefined, signal: AbortSignal) {
  const query = new URLSearchParams({ scenario })
  if (exposureVersion) query.set('artifact_version', exposureVersion)
  const response = await getJson<PedestrianLayer>(`/api/datasets/${encodeURIComponent(datasetId)}/study/pedestrian-exposure?${query}`, signal)
  if (response.window?.id !== scenario || !Array.isArray(response.layer?.features) ||
      (response.state !== 'ready' && response.state !== 'unavailable')) {
    throw new Error('The pedestrian layer response is invalid.')
  }
  return response
}
