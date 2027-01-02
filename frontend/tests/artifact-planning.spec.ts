import { expect, test } from '@playwright/test'
import { bounds, empty, geometry, setup } from './fixtures/regionalSelection'

test('dynamic weighted planning displays one route and its within-edge window crossing', async ({ page }) => {
  const exposureVersion = 'e'.repeat(64)
  const a1 = 'a'.repeat(64)
  const runId = 'c'.repeat(32)
  const exposureRequests: { window: string | null; version: string | null }[] = []
  let planRequests = 0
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
        reference_a1: { version: a1, archive: null },
        artifacts: { A1: a1 }, problems: [], arrival_aware: false, configured: true,
        exposure_models: [{ id: 'E0', available: true }, { id: 'E2-B2', available: true }],
      } })
    } else if (path.endsWith('/planning/preview')) {
      await route.fulfill({ json: {
        artifacts: { A1: a1, E: exposureVersion }, problems: [],
        flight_graph: { action: 'prepare', interval: { mission_start: '2026-10-07T15:59:30+02:00', mission_end: '2026-10-07T16:07:36.666667+02:00' }, windows: ['13-16', '16-19'] },
      } })
    } else if (path.endsWith('/planning/runs')) {
      planRequests += 1
      const request = route.request().postDataJSON()
      expect(request.exposure_model).toBe('E2-B2')
      expect(request.approach).toBe('dynamic-weighted-sum')
      expect(request.distance_budget_m).toBe('14000')
      expect(request.mission).toMatchObject({ distance_weight: 0.2, exposure_weight: 0.9 })
      await route.fulfill({ status: 202, json: { id: runId } })
    } else if (path.endsWith(`/planning/runs/${runId}`)) {
      await route.fulfill({ json: {
        id: runId, state: 'complete',
        request: { approach: 'dynamic-weighted-sum', exposure_model: 'E2-B2', preparation: 'reuse' },
        stages: {
          A1: { state: 'reused', artifact_version: a1 }, E: { state: 'reused', artifact_version: exposureVersion },
          A2: { state: 'complete', artifact_version: 'b'.repeat(64) }, screen: { state: 'complete', artifact_version: 'd'.repeat(64) }, O: { state: 'complete' },
        },
        result: { departure: '2026-10-07T15:59:30+02:00', complete: false, weighted_sum: { status: 'best_found' }, independent_mission_acceptance: false, graph_version: 'd'.repeat(64), exposure_version: exposureVersion, routes: [{
          geometry: { type: 'LineString', coordinates: [[9.8, 52.388], [9.805, 52.388]] },
          distance_m: 3600, exposure_people_m_per_km2: 14400, weighted_score: '849.6',
          playback_points: [
            { elapsed_s: 0, position: [9.8, 52.388] },
            { elapsed_s: 30, position: [9.801, 52.388] },
            { elapsed_s: 120, position: [9.805, 52.388] },
          ],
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

  const preparation = page.getByRole('combobox', { name: 'Preparation', exact: true })
  await expect(preparation).toHaveValue('reuse')
  await expect(preparation.locator('option')).toHaveText(['Use existing artifacts', 'Build from source'])
  await expect(page.getByText(`Reference A1 ${a1.slice(0, 8)}`)).toBeVisible()
  await expect(page.getByLabel('Exposure model', { exact: true })).toHaveValue('E0')
  await page.getByLabel('Exposure model', { exact: true }).selectOption('E2-B2')
  await page.getByLabel('Optimization method').selectOption('dynamic-weighted-sum')
  await page.getByLabel('Distance budget (m)', { exact: true }).fill('14000')
  await page.getByLabel('Distance weight', { exact: true }).fill('0.2')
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
  await expect(page.getByLabel('Artifact planning result')).toContainText('weighted score 849.60')
  await expect(page.getByLabel('Artifact planning result')).toContainText('Lowest weighted score among candidates found')
  await expect(page.getByRole('combobox', { name: 'Route alternative' })).toHaveCount(0)
  await page.getByLabel('Map exposure window').selectOption('16-19')
  await expect.poll(() => exposureRequests).toContainEqual({ window: '16-19', version: exposureVersion })
  await expect(page.getByRole('link', { name: 'Export planning result' })).toHaveAttribute('href', new RegExp(`${runId}/result.geojson$`))

  const replay = page.getByRole('region', { name: 'Route playback' })
  const slider = replay.getByRole('slider')
  const earlier = page.locator('.leaflet-regional-pedestrian-13-16-pane')
  const later = page.locator('.leaflet-regional-pedestrian-16-19-pane')
  await expect(slider).toBeEnabled()
  const loadedWindows = exposureRequests.length
  await slider.fill('29.9')
  await expect(earlier).toHaveCSS('visibility', 'visible')
  await expect(later).toHaveCSS('visibility', 'hidden')
  await replay.getByRole('button', { name: 'Play', exact: true }).click()
  await expect(later).toHaveCSS('visibility', 'visible')
  await replay.getByRole('button', { name: 'Pause', exact: true }).click()
  await slider.fill('30')
  await expect(replay).toContainText('16:00:00.000')
  await expect(page.locator('.regional-aircraft-marker')).toBeVisible()
  await slider.fill('29.9')
  await expect(earlier).toHaveCSS('visibility', 'visible')
  await expect(later).toHaveCSS('visibility', 'hidden')
  expect(planRequests).toBe(1)
  expect(exposureRequests).toHaveLength(loadedWindows)
  await replay.getByRole('button', { name: 'Exit playback' }).click()
  await expect(page.getByLabel('Map exposure window')).toHaveValue('16-19')

  await page.getByRole('checkbox', { name: /Locations —/ }).check()
  const endpoints = page.locator('.leaflet-regional-endpoints-pane')
  await expect(endpoints.locator('path[stroke="#12664f"]')).toBeVisible()
  await expect(endpoints.locator('path[stroke="#c15733"]')).toBeVisible()
  for (const pane of ['regional-pedestrian', 'regional-route']) {
    const overlay = page.locator(`.leaflet-${pane}-pane`)
    const overlayOrder = await overlay.evaluate(element => Number(getComputedStyle(element).zIndex))
    const endpointOrder = await endpoints.evaluate(element => Number(getComputedStyle(element).zIndex))
    expect(endpointOrder).toBeGreaterThan(overlayOrder)
  }

  await page.getByRole('combobox', { name: 'Selection method' }).selectOption('coordinates')
  for (const [label, value] of [['Start longitude', '9.80001'], ['Start latitude', '52.388'], ['End longitude', '9.805'], ['End latitude', '52.38802']])
    await page.getByLabel(label).fill(value)
  await expect(endpoints.locator('path[stroke="#12664f"]')).toBeVisible()
  await expect(endpoints.locator('path[stroke="#c15733"]')).toBeVisible()
  expect(errors).toEqual([])
})
