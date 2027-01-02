import { useEffect, useState } from 'react'
import { loadPedestrianLayer, type PedestrianLayer } from './pedestrianExposureLayer'
import type { PedestrianWindowId } from './pedestrianTime'
import type { PlaybackPoint, WindowCrossing } from './usePlanningRun'

interface PlaybackRoute {
  points: PlaybackPoint[]
  crossings: WindowCrossing[]
  windows: PedestrianWindowId[]
  departure: string
  version: string
}

function positionAt(points: PlaybackPoint[], elapsed: number): PlaybackPoint['position'] {
  const next = points.findIndex(point => point.elapsed_s >= elapsed)
  if (next <= 0) return points[next === 0 ? 0 : points.length - 1].position
  const a = points[next - 1], b = points[next]
  const fraction = (elapsed - a.elapsed_s) / (b.elapsed_s - a.elapsed_s)
  return [a.position[0] + (b.position[0] - a.position[0]) * fraction,
    a.position[1] + (b.position[1] - a.position[1]) * fraction]
}

export function useRoutePlayback(datasetId: string, runId: string | undefined, route: PlaybackRoute | undefined) {
  const key = route && runId ? `${datasetId}:${runId}:${route.version}` : undefined
  const [revision, retry] = useState(0)
  const loadKey = key ? `${key}:${revision}` : undefined
  const version = route?.version
  const windowKey = route?.windows.join(',')
  const [loaded, setLoaded] = useState<{ key: string; layers?: PedestrianLayer[]; error?: string }>()
  useEffect(() => {
    if (!loadKey || !version || !windowKey) return
    const request = new AbortController()
    const windows = [...new Set(windowKey.split(',') as PedestrianWindowId[])]
    Promise.all(windows.map(async window => {
      const layer = await loadPedestrianLayer(datasetId, window, version, request.signal)
      if (layer.state !== 'ready' || layer.identity !== `${version}:${window}`)
        throw new Error(`Playback exposure for ${window} is unavailable.`)
      return layer
    })).then(layers => {
      if (!request.signal.aborted) setLoaded({ key: loadKey, layers })
    }).catch(error => {
      if (!request.signal.aborted) setLoaded({ key: loadKey, error: error.message })
    })
    return () => request.abort()
  }, [datasetId, loadKey, version, windowKey])

  const current = loaded?.key === loadKey ? loaded : undefined
  const [cursor, setCursor] = useState<{ key: string; elapsed: number; running: boolean }>()
  const active = cursor?.key === key ? cursor : undefined
  const elapsed = active?.elapsed ?? 0
  const duration = route?.points.at(-1)?.elapsed_s ?? 0
  const running = Boolean(active?.running && elapsed < duration)
  useEffect(() => {
    if (!running || !key) return
    let frame: number
    let last = performance.now()
    const tick = (now: number) => {
      const delta = Math.max(0, now - last) / 1000
      last = now
      setCursor(previous => {
        if (previous?.key !== key || !previous.running) return previous
        const next = Math.min(duration, previous.elapsed + delta)
        return { key, elapsed: next, running: next < duration }
      })
      frame = requestAnimationFrame(tick)
    }
    frame = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(frame)
  }, [duration, key, running])

  if (!route || !key || duration <= 0) return undefined
  const departure = Date.parse(route.departure)
  const seconds = departure + elapsed * 1000
  let currentWindow = route.windows[0]
  for (const crossing of route.crossings) {
    if (elapsed < (Date.parse(crossing.at) - departure) / 1000) break
    currentWindow = crossing.to_window
  }
  return {
    elapsed, duration, running, currentWindow,
    time: new Date(seconds).toISOString(),
    position: active ? positionAt(route.points, elapsed) : undefined,
    layers: current?.layers,
    error: current?.error,
    retry: () => retry(previous => previous + 1),
    play: () => setCursor({ key, elapsed: elapsed >= duration ? 0 : elapsed, running: true }),
    pause: () => setCursor({ key, elapsed, running: false }),
    seek: (value: number) => setCursor({ key, elapsed: Math.min(duration, Math.max(0, value)), running: false }),
    exit: () => setCursor(undefined),
  }
}

export type RoutePlayback = NonNullable<ReturnType<typeof useRoutePlayback>>
