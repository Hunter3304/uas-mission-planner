import { useMemo } from 'react'
import { berlinDisplay } from './scenarioTime'
import type { RoutePlayback } from './useRoutePlayback'

export default function RoutePlaybackControls({ playback }: { playback: RoutePlayback }) {
  const ready = Boolean(playback.layers)
  const time = new Date(Math.floor(Date.parse(playback.time) / 100) * 100).toISOString()
  const clock = useMemo(() => berlinDisplay(time), [time])
  return <section className="source-card route-playback" aria-label="Route playback">
    <h4>Route playback</h4>
    {playback.error ? <p role="alert">{playback.error} <button type="button" onClick={playback.retry}>Retry loading exposure</button></p>
      : !ready && <p role="status">Loading exposure windows for playback…</p>}
    <div className="route-playback-actions">
      <button type="button" disabled={!ready} onClick={playback.running ? playback.pause : playback.play}>
        {playback.running ? 'Pause' : playback.elapsed >= playback.duration ? 'Replay' : 'Play'}
      </button>
      {playback.position && <button type="button" onClick={playback.exit}>Exit playback</button>}
    </div>
    <label>Playback position (seconds)
      <input type="range" min="0" max={playback.duration} step="any" value={playback.elapsed} disabled={!ready}
        onChange={event => playback.seek(Number(event.target.value))} aria-valuetext={clock} />
    </label>
    <p>{clock} · Exposure window <span>{playback.currentWindow}</span></p>
  </section>
}
