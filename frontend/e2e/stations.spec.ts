import { test, expect } from '@playwright/test';

test('engineer registers and updates a station, then the shift audit shows the real changes', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => { if (message.type() === 'error') errors.push(message.text()); });
  await page.goto('/workspace/stations');
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel('DEVELOPMENT ROSTER OPTIONAL').selectOption('tomas.novak@sectorwatch.local');
  await page.getByRole('button', { name: /enter console/i }).click();
  await page.getByRole('link', { name: 'STATIONS' }).click();
  await expect(page.getByRole('heading', { name: /station registry/i })).toBeVisible();
  await page.getByRole('button', { name: /register station/i }).click();
  const code = `GS-E2E-${Date.now()}`;
  await page.getByLabel('Station code').fill(code);
  await page.getByLabel('Region').fill('Test sector');
  await page.getByLabel('Latitude').fill('45');
  await page.getByLabel('Longitude').fill('-110');
  await page.getByLabel('Uplink band').fill('X-band');
  await page.getByLabel('Packet-loss threshold %').fill('6');
  const createdResponse = page.waitForResponse((response) => response.url().endsWith('/api/v1/stations') && response.request().method() === 'POST');
  await page.getByRole('button', { name: 'REGISTER STATION', exact: true }).click();
  const created = await createdResponse;
  expect(created.status()).toBe(201);
  const station = await created.json();
  expect(station.code).toBe(code);
  // Station pages are sorted; navigate until the newly created record is visible.
  while (!(await page.getByText(code, { exact: true }).isVisible()) && await page.getByRole('button', { name: 'NEXT' }).isEnabled()) {
    const listing = page.waitForResponse((response) => response.url().includes('/api/v1/stations?') && response.request().method() === 'GET');
    await page.getByRole('button', { name: 'NEXT' }).click();
    await listing;
    await expect(page.getByRole('status')).toHaveCount(0);
  }
  await expect(page.getByText(code, { exact: true })).toBeVisible();
  await page.getByLabel(`Threshold for ${code}`).fill('9');
  await page.getByLabel(`Status for ${code}`).selectOption('Maintenance');
  const updatedResponse = page.waitForResponse((response) => response.url().endsWith(`/api/v1/stations/${station.id}`) && response.request().method() === 'PATCH');
  await page.getByRole('row').filter({ hasText: code }).getByRole('button', { name: 'SAVE SETTINGS' }).click();
  expect((await updatedResponse).status()).toBe(200);
  await page.getByRole('link', { name: 'SHIFT AUDIT' }).click();
  await expect(page.getByRole('row').filter({ hasText: code }).filter({ hasText: 'threshold' })).toContainText('9');
  await expect(page.getByRole('row').filter({ hasText: code }).filter({ hasText: 'status' })).toContainText('Maintenance');
  await page.reload();
  await expect(page.getByRole('row').filter({ hasText: code }).filter({ hasText: 'threshold' })).toContainText('Tomas Novak');
  expect(errors).toEqual([]);
});
