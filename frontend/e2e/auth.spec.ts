import { test, expect } from '@playwright/test';

test('live authentication protects the workspace, survives reload, and signs out', async ({ page }) => {
  const errors: string[] = [];
  const failedRequests: string[] = [];
  page.on('requestfailed', request => failedRequests.push(`${request.method()} ${request.url()}: ${request.failure()?.errorText}`));
  const expectedLoginErrors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() !== 'error') return;
    const url = message.location().url;
    if (url.endsWith('/api/v1/auth/login') && /^Failed to load resource: the server responded with a status of 401\b/.test(message.text())) {
      expectedLoginErrors.push(message.text());
    } else errors.push(`${url}: ${message.text()}`);
  });
  await page.goto('/workspace');
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel('DEVELOPMENT ROSTER OPTIONAL').selectOption('rohan.mehta@sectorwatch.local');
  await page.getByLabel('PASSWORD', { exact: true }).fill('wrong');
  const rejected = page.waitForResponse(response => response.url().endsWith('/api/v1/auth/login') && response.request().method() === 'POST');
  await page.getByRole('button', { name: /enter console/i }).click();
  expect((await rejected).status()).toBe(401);
  await expect(page.getByRole('alert')).toContainText('Invalid email or password');
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel('PASSWORD', { exact: true }).fill('watch-demo-only');
  const loginResponse = page.waitForResponse((response) => response.url().endsWith('/api/v1/auth/login') && response.status() === 200);
  await page.getByRole('button', { name: /enter console/i }).click();
  const body = await (await loginResponse).json();
  expect(body.user.email).toBe('rohan.mehta@sectorwatch.local');
  expect(body.user.role).toBe('watch_officer');
  await expect(page).toHaveURL(/\/workspace$/);
  await expect(page.getByText('Rohan Mehta')).toBeVisible();
  await expect(page.getByText('Watch Officer')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Rohan Mehta')).toBeVisible();
  await page.getByRole('button', { name: /sign out/i }).click();
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByLabel('OPERATOR EMAIL')).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.getItem('sectorwatch.token'))).toBeNull();
  await page.reload();
  await expect(page).toHaveURL(/\/login$/);
  expect(expectedLoginErrors).toHaveLength(1);
  expect(failedRequests).toEqual([]);
  expect(errors).toEqual([]);
});

test('sign out works from stations and audit on a mobile viewport', async ({ page }) => {
  const errors: string[] = [];
  const failedRequests: string[] = [];
  page.on('requestfailed', request => failedRequests.push(`${request.method()} ${request.url()}: ${request.failure()?.errorText}`));
  page.on('pageerror', error => errors.push(error.message));
  page.on('console', message => { if (message.type() === 'error') errors.push(message.text()); });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/workspace');
  for (const [link, heading] of [['STATIONS', /station registry/i], ['SHIFT AUDIT', /shift audit/i]] as const) {
    await page.getByLabel('DEVELOPMENT ROSTER OPTIONAL').selectOption('rohan.mehta@sectorwatch.local');
    const response = page.waitForResponse(r => r.url().endsWith('/api/v1/auth/login') && r.request().method() === 'POST');
    await page.getByRole('button', { name: /enter console/i }).click();
    expect((await response).status()).toBe(200);
    await page.getByRole('link', { name: link }).click();
    await expect(page.getByRole('heading', { name: heading })).toBeVisible();
    await expect(page.getByRole('status')).toHaveCount(0);
    if (link === 'STATIONS') {
      await expect(page.getByRole('button', { name: /register station/i })).toHaveCount(0);
      await expect(page.getByRole('button', { name: /decommission/i })).toHaveCount(0);
    }
    await page.getByRole('button', { name: /sign out/i }).click();
    await expect(page).toHaveURL(/\/login$/);
    await expect(page.getByLabel('OPERATOR EMAIL')).toBeVisible();
  }
  expect(failedRequests).toEqual([]);
  expect(errors).toEqual([]);
});
