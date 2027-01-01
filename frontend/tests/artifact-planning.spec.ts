import { expect, test } from '@playwright/test'
import { bounds, empty, geometry, setup } from './fixtures/regionalSelection'

test('arrival-aware planning shows the within-edge crossing and loads its exact E window', async ({ page }) => {
  const exposureVersion = 'e'.repeat(64)
  const a1 = 'a'.repeat(64)
  const runId = 'c'.repeat(32)
  const exposureRequests: { window: string | null; version: string | null }[] = []
  const locations = [
    { id: 'rheuma-podbi', name: 'Origin', longitude: 9.8, latitude: 52.388 },
    { id: 'mhh', name: 'Destination', longitude: 9.805, latitude: 52.388 },
  ]
  const { errors } = await setup(page, async (route, path) => {
    if (path === '/api/datasets') {
      await route.fulfill({ json: { datasets: [{ id: 'hannover-part1-v4', has_study: true }] } })
    } else if (path.endsWith('/study')) {
      await route.fulfill({ json: { region_id: 'hannover-lehrte-5km', config: { bounds, locations }, sources: {} } })
    } else if (path.endsWith('/planning/options')) {
      await route.fulfill({ json: {
        reference_a1: { version: a1, archive: 'A1_Hannover_K20_S50_directed_v1.zip' },
        artifacts: { A1: a1 }, problems: [], arrival_aware: false, configured: true,
        exposure_models: [{ id: 'E0', available: true }, { id: 'E2-B2', available: true }],
      } })
    } else if (path.endsWith('/planning/preview')) {
      await route.fulfill({ json: {
        artifacts: { A1: a1, E: exposureVersion }, problems: [],
        flight_graph: { action: 'prepare', interval: { mission_start: '2026-10-07T15:59:30+02:00', mission_end: '2026-10-07T16:07:36.666667+02:00' }, windows: ['13-16', '16-19'] },
      } })
    } else if (path.endsWith('/planning/runs')) {
      const request = route.request().postDataJSON()
      expect(request.exposure_model).toBe('E2-B2')
      expect(request.approach).toBe('arrival-aware')
      await route.fulfill({ status: 202, json: { id: runId } })
    } else if (path.endsWith(`/planning/runs/${runId}`)) {
      await route.fulfill({ json: {
        id: runId, state: 'complete',
        request: { approach: 'arrival-aware', exposure_model: 'E2-B2', preparation: 'reuse' },
        stages: {
          A1: { state: 'reused', artifact_version: a1 }, E: { state: 'reused', artifact_version: exposureVersion },
          A2: { state: 'complete', artifact_version: 'b'.repeat(64) }, screen: { state: 'complete', artifact_version: 'd'.repeat(64) }, O: { state: 'complete' },
        },
        result: { complete: true, independent_mission_acceptance: false, graph_version: 'd'.repeat(64), exposure_version: exposureVersion, routes: [{
          geometry: { type: 'LineString', coordinates: [[9.8, 52.388], [9.805, 52.388]] },
          distance_m: 3600, exposure_people_m_per_km2: 14400,
          traversed_windows: [{ window_id: '13-16', distance_m: 900 }, { window_id: '16-19', distance_m: 2700 }],
          window_crossings: [{
            at: '2026-10-07T16:00:00+02:00', position: [9.801, 52.388], edge_offset_m: 900,
            from_window: '13-16', to_window: '16-19',
          }],
        }] },
      } })
    } else if (path.endsWith('/pedestrian-exposure')) {
      const query = new URL(route.request().url()).searchParams
      const window = query.get('scenario')
      const version = query.get('artifact_version')
      exposureRequests.push({ window, version })
      await route.fulfill({ json: {
        state: 'ready', window: { id: window, label: window, timezone: 'Europe/Berlin' },
        identity: `${version ?? 'snapshot'}:${window}`, display_max_people: 3,
        layer: { ...empty, features: [{ type: 'Feature', id: 'cell', geometry, properties: { mean_people: 3 } }] },
      } })
    } else return false
    return true
  })

  await expect(page.getByLabel('Exposure model', { exact: true })).toHaveValue('E0')
  await page.getByLabel('Exposure model', { exact: true }).selectOption('E2-B2')
  await page.getByLabel('Optimization method').selectOption('arrival-aware')
  await page.getByLabel('Departure time', { exact: true }).fill('2026-10-07T15:59:30')
  await expect(page.getByText('Saved snapshot preview.', { exact: false })).toBeVisible()
  await expect(page.getByLabel('Outdoor pedestrian legend')).toBeVisible()
  await expect.poll(() => exposureRequests).toContainEqual({ window: '13-16', version: null })
  await page.getByRole('button', { name: 'Check available artifacts' }).click()
  await expect(page.getByText('Reusable stages: Spatial A1, Pedestrian exposure')).toBeVisible()
  await expect(page.getByText('Prepare a flight graph for this mission.', { exact: false })).toBeVisible()
  await expect.poll(() => exposureRequests).toContainEqual({ window: '13-16', version: exposureVersion })
  await expect(page.getByText('Saved snapshot preview.', { exact: false })).toHaveCount(0)
  await page.getByRole('button', { name: 'Plan regional route' }).click()
  await expect(page.getByLabel('Planning progress')).toContainText('Flight graph assessment · complete')
  await expect(page.getByLabel('Planning progress')).toContainText('Flight graph exposure screening · complete')
  await expect(page.getByLabel('Artifact planning result')).toContainText('Local research assessment')
  await expect(page.getByLabel('Artifact planning result')).toContainText('900.0 m along the edge')
  await page.getByLabel('Map exposure window').selectOption('16-19')
  await expect.poll(() => exposureRequests).toContainEqual({ window: '16-19', version: exposureVersion })
  await expect(page.getByRole('link', { name: 'Export planning result' })).toHaveAttribute('href', new RegExp(`${runId}/result.geojson$`))
  expect(errors).toEqual([])
})
