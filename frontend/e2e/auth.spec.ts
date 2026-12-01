import { test, expect } from '@playwright/test';

test('live authentication protects the workspace, survives reload, and signs out', async ({ page }) => {
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error' && !message.text().includes('401')) errors.push(message.text());
  });
  await page.goto('/workspace');
  await expect(page).toHaveURL(/\/login$/);
  await page.getByLabel('DEVELOPMENT ROSTER OPTIONAL').selectOption('rohan.mehta@sectorwatch.local');
  await page.getByLabel('PASSWORD', { exact: true }).fill('wrong');
  await page.getByRole('button', { name: /enter console/i }).click();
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
  await page.goto('/workspace');
  await expect(page).toHaveURL(/\/login$/);
  expect(errors).toEqual([]);
});
