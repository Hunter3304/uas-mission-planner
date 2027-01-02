
import { useEffect, useState } from 'react'
import L from 'leaflet'
import { selectionFeatureId, useMapSelection } from './mapSelection'
import { loadPedestrianLayer, type PedestrianLayer } from './pedestrianExposureLayer'
import { numberText } from './sourcePresentation'
import { pedestrianWindows, type PedestrianWindowId } from './pedestrianTime'

const colors = ['#f8f5fb', '#dfcce9', '#bc90cb', '#8d57a7', '#582d73']
const thresholds = [.05, .2, .5, 1]
const unavailable = '#9297a0'
const owner = 'pedestrian-exposure'

export default function PedestrianExposureOverlay({ map, datasetId, departureWindow, routeLayerIdentity, exposureVersion, snapshotPreview, playbackLayers, followingPlayback }: {
  map: L.Map; datasetId: string; departureWindow?: PedestrianWindowId | null; routeLayerIdentity?: string; exposureVersion?: string; snapshotPreview?: boolean
  playbackLayers?: PedestrianLayer[]; followingPlayback?: boolean
}) {
  const followsDeparture = departureWindow !== undefined
  const [manualEnabled, setManualEnabled] = useState(false)
  const [showDeparture, setShowDeparture] = useState(true)
  const [manualWindow, setManualWindow] = useState<PedestrianWindowId>('08-10')
  const enabled = Boolean(followingPlayback || (followsDeparture ? showDeparture : manualEnabled))
  const scenario = followsDeparture ? departureWindow : manualWindow
  const [revision, setRevision] = useState(0)
  const [request, setRequest] = useState<{ key: string; data?: PedestrianLayer; error?: string }>()
  const requestKey = [datasetId, scenario, revision, routeLayerIdentity, exposureVersion].join(':')
  const cached = playbackLayers?.find(layer => layer.window.id === scenario)
  const current = cached ? { key: requestKey, data: cached, error: undefined } : request?.key === requestKey ? request : undefined
  const changed = current?.data?.state === 'ready' && routeLayerIdentity !== undefined && current.data.identity !== routeLayerIdentity
  const data = enabled && !changed ? current?.data : undefined
  const maximum = data?.display_max_people ?? 0
  const manualData = playbackLayers ? undefined : data
  const { select, reconcile } = useMapSelection()

  useEffect(() => {
    if (!enabled || !scenario || playbackLayers) return
    const active = new AbortController()
    loadPedestrianLayer(datasetId, scenario, exposureVersion, active.signal)
      .then(response => {
        if (active.signal.aborted) return
        setRequest({ key: requestKey, data: response })
      })
      .catch(error => {
        if (!active.signal.aborted) setRequest({ key: requestKey, error: error.message })
      })
    return () => active.abort()
  }, [datasetId, enabled, exposureVersion, playbackLayers, requestKey, scenario])

  useEffect(() => {
    reconcile(owner, data?.layer.features ?? null, data?.identity)
    return () => reconcile(owner, null, null)
  }, [data, reconcile])

  useEffect(() => {
    const layers = playbackLayers ?? (manualData?.state === 'ready' ? [manualData] : [])
    if (!layers.length) return
    const parent = map.getPane('regional-pedestrian') ?? map.createPane('regional-pedestrian')
    parent.style.zIndex = '415'
    const rendered = layers.map(data => {
      const paneName = playbackLayers ? `regional-pedestrian-${data.window.id}` : 'regional-pedestrian'
      if (playbackLayers) {
        const pane = map.getPane(paneName) ?? map.createPane(paneName, parent)
        pane.style.visibility = 'hidden'
      }
      const renderer = L.canvas({ pane: paneName })
      const maximum = data.display_max_people ?? 0
      const context = {
        window: data.window.label,
        timezone: data.window.timezone,
        model_version: data.model_version,
      }
      const group = L.geoJSON(data.layer, {
        pane: paneName,
        style: feature => {
          const value = feature?.properties?.mean_people
          const band = typeof value === 'number' && value > 0 && maximum > 0
            ? 1 + Math.min(3, thresholds.filter(limit => value > limit * maximum).length)
            : 0
          return { renderer, stroke: false, fillColor: typeof value === 'number' ? colors[band] : unavailable, fillOpacity: .72 }
        },
        onEachFeature: (feature, layer) => layer.on('click', (event: L.LeafletMouseEvent) => {
          select({
            owner,
            source: 'Pedestrian',
            id: selectionFeatureId(feature),
            version: data.identity,
            feature,
            context,
            anchor: [event.latlng.lat, event.latlng.lng],
          })
        }),
      }).addTo(map)
      return () => {
        group.remove()
        renderer.remove()
      }
    })
    return () => rendered.forEach(remove => remove())
  }, [manualData, map, playbackLayers, select])

  useEffect(() => {
    for (const layer of playbackLayers ?? []) {
      const pane = map.getPane(`regional-pedestrian-${layer.window.id}`)
      if (pane) pane.style.visibility = enabled && data === layer ? 'visible' : 'hidden'
    }
  }, [data, enabled, map, playbackLayers])

  return <>
    <label className="map-layer-choice"><input type="checkbox" checked={enabled} disabled={followingPlayback} onChange={event => (followsDeparture ? setShowDeparture : setManualEnabled)(event.target.checked)} />Show outdoor pedestrian estimates</label>
    {enabled && <>
      {snapshotPreview && <p className="layer-help">Saved snapshot preview. The selected E model will appear when its exposure artifact is available.</p>}
      {followsDeparture ? <p className="layer-help">{scenario
        ? `${exposureVersion ? 'Route exposure window' : 'Departure window'} ${pedestrianWindows.find(([key]) => key === scenario)?.[1]}`
        : exposureVersion ? 'Select a route exposure window.' : 'Enter a valid departure time to show its exposure window.'}</p> : <div className="osm-selectors">
        <label>Pedestrian time window <select value={manualWindow} onChange={event => setManualWindow(event.target.value as PedestrianWindowId)}>
          {pedestrianWindows.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select></label>
      </div>}
      {scenario && (!current || current.error || data?.state === 'unavailable' || changed) && <div className="layer-load-state" role={current?.error || changed ? 'alert' : 'status'}>
        {changed ? 'The saved exposure layer changed. Plan again to compare the route with the current layer.' : !current ? 'Loading pedestrian estimates…' : current.error ?? data?.reason}
        {current && <button type="button" onClick={() => setRevision(n => n + 1)}>Refresh pedestrian estimates</button>}
      </div>}
      {data?.state === 'ready' && <>
        <div className="cost-legend" aria-label="Outdoor pedestrian legend">
          <strong>Mean pedestrians per 150 m cell</strong>
          <span><i style={{ background: colors[0] }} />0</span>
          {maximum > 0 && thresholds.map((limit, index) =>
            <span key={limit}><i style={{ background: colors[index + 1] }} />Up to {numberText(limit * maximum)}</span>,
          )}
          <span><i style={{ background: unavailable }} />Unavailable</span>
        </div>
      </>}
      <p className="layer-help">{exposureVersion
        ? `Route exposure artifact ${exposureVersion.slice(0, 8)}. Times use Europe/Berlin. All windows share one colour scale.`
        : 'Resident walking estimate · MiD 2023 municipal estimates and Niedersachsen profiles · all survey days pooled. Times use Europe/Berlin. All windows share one colour scale.'}</p>
    </>}
  </>
}
