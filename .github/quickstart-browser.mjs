import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { createRequire } from 'node:module'
import { resolve } from 'node:path'

const require = createRequire(resolve('frontend/package.json'))
const { chromium } = require('playwright')
const args = process.env.PLAYWRIGHT_CHANNEL ? { channel: process.env.PLAYWRIGHT_CHANNEL } : {}
const browser = await chromium.launch(args)
try {
  const page = await browser.newPage()
  const base = process.env.QUICKSTART_URL || 'http://127.0.0.1:5173'
  await page.goto(base, { waitUntil: 'domcontentloaded' })
  await page.getByLabel('Origin', { exact: true }).locator('option[value="mhh"]').waitFor({ state: 'attached' })
  await page.getByLabel('Routing mode').selectOption('pedestrian')
  await page.getByLabel('Terrain dataset').selectOption('hannover-part2-terrain-v1')
  await page.getByLabel('Origin', { exact: true }).selectOption('mhh')
  await page.getByLabel('Destination', { exact: true }).selectOption('limbach-lehrte')
  await page.getByLabel('Departure time').fill('2026-10-07T11:30')
  await page.getByLabel('Algorithm').selectOption('astar')
  const expected = new Map([
    ['Distance weight', '0.1'], ['Exposure weight', '0.9'],
    ['Altitude AGL (m)', '100'], ['Cruise speed (m/s)', '30'],
    ['Horizontal clearance (m)', '0'], ['Vertical clearance (m)', '0'],
  ])
  for (const [label, value] of expected) assert.equal(await page.getByLabel(label).inputValue(), value)
  const response = page.waitForResponse(res => res.url().endsWith('/study/route') && res.request().method() === 'POST', { timeout: 320000 })
  await page.getByRole('button', { name: 'Plan regional route' }).click()
  const route = await response
  assert.equal(route.status(), 200)
  const data = await route.json()
  assert.equal(data.status, 'success', data.message)
  assert.equal(data.pedestrian_exposure.window.id, '10-13')
  assert.equal(data.pedestrian_exposure.assessment, 'assessed')
  assert.equal(data.algorithm, 'astar')
  assert.equal(data.mission.start_id, 'mhh')
  assert.equal(data.mission.end_id, 'limbach-lehrte')
  assert.equal(data.geometry.type, 'LineString')
  assert.deepEqual(data.geometry.coordinates[0], data.start)
  assert.deepEqual(data.geometry.coordinates.at(-1), data.end)
  assert.ok(Math.abs(data.objective_cost - (0.1 * data.length_m + 0.9 * data.pedestrian_exposure_m)) < 1e-6)
  await page.getByRole('region', { name: 'Route costs' }).getByText(/Pedestrian exposure E/).waitFor()
  await page.locator('path[stroke="#12664f"][stroke-width="5"]').waitFor({ state: 'visible' })
  await page.getByText(/Effective weights: distance 0\.1.*exposure 0\.9/).waitFor()
  await page.getByText(/Exposure window.*10:00.*13:00.*assessed/).waitFor()
  const downloaded = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Export displayed result' }).click()
  const file = await downloaded
  const geojson = JSON.parse(await readFile(await file.path(), 'utf8'))
  assert.equal(geojson.type, 'FeatureCollection')
  assert.equal(geojson.features.length, 1)
  assert.deepEqual(geojson.features[0].geometry, data.geometry)
  assert.equal(geojson.features[0].properties.pedestrian_exposure_m, data.pedestrian_exposure_m)
  assert.equal(geojson.metadata.pedestrian_exposure.window.id, '10-13')
  console.log(JSON.stringify({ length_m: data.length_m, E: data.pedestrian_exposure_m, J: data.objective_cost, window: data.pedestrian_exposure.window.id }))
  await page.getByLabel('Routing mode').selectOption('existing')
  const objective = page.getByLabel('Objective', { exact: true })
  assert.equal(await objective.inputValue(), 'risk')
  await objective.selectOption('distance')
  await page.getByLabel('Include population').check()
  assert.equal(await page.getByLabel('Population weight').inputValue(), '1')
} finally {
  await browser.close()
}
