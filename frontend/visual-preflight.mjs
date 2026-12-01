// Run from frontend/ with Vite and the separately managed seeded backend live:
// node visual-preflight.mjs. Writes a new directory; does not change app data.
import { chromium } from '@playwright/test';
import { mkdtemp, writeFile } from 'node:fs/promises';
import { join } from 'node:path';

const output = await mkdtemp('visual-preflight-');
const browser = await chromium.launch({ channel: 'chromium' });
try {
  for (const [name, viewport] of Object.entries({ desktop: { width: 1440, height: 900 }, mobile: { width: 390, height: 844 } })) {
    const page = await browser.newPage({ viewport });
    const captures = [];
    async function capture(state) {
      await page.screenshot({ path: join(output, `${name}-${state}.png`), fullPage: true });
      const accessibility = page.accessibility?.snapshot ? await page.accessibility.snapshot() : 'Accessibility snapshot API unavailable in this Playwright version';
      const styles = await page.evaluate(() => Array.from(document.querySelectorAll('body, main, nav, h1, button, input, table')).slice(0, 40).map(element => {
        const css = getComputedStyle(element);
        return { tag: element.tagName, text: element.textContent?.trim().slice(0, 100), color: css.color, background: css.backgroundColor, font: css.font, display: css.display, width: css.width };
      }));
      captures.push({ state, url: page.url(), accessibility, styles, html: await page.content() });
    }
    await page.goto('http://127.0.0.1:5173/workspace');
    await page.getByLabel('DEVELOPMENT ROSTER OPTIONAL').waitFor();
    await capture('login');
    await page.getByLabel('DEVELOPMENT ROSTER OPTIONAL').selectOption('rohan.mehta@sectorwatch.local');
    await page.getByRole('button', { name: /enter console/i }).click();
    await page.getByRole('heading', { name: /incident queue/i }).waitFor();
    await page.getByRole('status').waitFor({ state: 'hidden' });
    await capture('queue');
    await page.getByRole('link', { name: 'STATIONS' }).click();
    await page.getByRole('heading', { name: /station registry/i }).waitFor();
    await page.getByRole('status').waitFor({ state: 'hidden' });
    await capture('stations');
    await writeFile(join(output, `${name}.txt`), JSON.stringify(captures, null, 2));
    await page.close();
  }
  console.log(`Visual preflight written to ${output}`);
} finally {
  await browser.close();
}
