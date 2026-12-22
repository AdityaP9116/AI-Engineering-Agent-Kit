import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';

import { stageMonitor } from '../web/build-monitor.mjs';

import { report } from "./monitor-fixture.mjs";

async function upload(page, value) {
  await page.locator('#report-file').setInputFiles({
    name: 'local-report.json', mimeType: 'application/json', buffer: Buffer.from(JSON.stringify(value)),
  });
}

test('offline monitor is read-only, scoped and refuses arbitrary report payloads', async () => {
  const playwright = process.env.AEK_PLAYWRIGHT_PACKAGE
    ? await import(pathToFileURL(process.env.AEK_PLAYWRIGHT_PACKAGE).href) : await import('playwright');
  const browser = await playwright.chromium.launch({
    executablePath: process.env.AEK_CHROMIUM_PATH || undefined, args: ['--no-sandbox', '--disable-background-networking'],
  });
  const files = await mkdtemp(join(tmpdir(), 'aek-monitor-browser-'));
  try {
    await stageMonitor(files);
    const context = await browser.newContext({ serviceWorkers: 'block' });
    const page = await context.newPage();
    const requests = [];
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const payloadCanary = '<img src="https://fixture.invalid/aek-raw"><script>globalThis.raw=true</script>';
    const assets = {
      '/monitor.html': 'text/html', '/assets/monitor.mjs': 'text/javascript', '/assets/style.css': 'text/css',
    };
    await context.route('**/*', async route => {
      const url = new URL(route.request().url());
      requests.push([route.request().method(), url.origin, url.pathname]);
      if (url.origin !== 'https://monitor.test' || !Object.hasOwn(assets, url.pathname)) {
        await route.abort();
      } else {
        await route.fulfill({
          contentType: assets[url.pathname], body: await readFile(join(files, url.pathname.slice(1))),
        });
      }
    });
    await page.goto('https://monitor.test/monitor.html');
    await page.getByText('No report loaded.').waitFor();
    const empty = {
      ...report, capture: 'unavailable', graphs: [],
    };
    await upload(page, empty);
    await page.getByText('No scheduler graphs in this report.').waitFor();
    const onDisk = process.env.AEK_MONITOR_REPORT ? JSON.parse(await readFile(process.env.AEK_MONITOR_REPORT, 'utf8')) : null;
    if (onDisk) {
      await upload(page, onDisk);
      await page.getByText('Local report loaded. Nothing was uploaded.').waitFor();
      assert.equal(await page.locator('.monitor-graph').count(), onDisk.graphs.length + 1);
    }
    await upload(page, report);
    await page.getByText('Current attempt: 2').waitFor();
    await page.getByText('Historical attempt: 1').waitFor();
    const current = page.locator('.monitor-attempt').filter({ hasText: 'Current attempt: 2' });
    const old = page.locator('.monitor-attempt').filter({ hasText: 'Historical attempt: 1' });
    const workflow = page.locator('.monitor-attempt').filter({ hasText: 'stream-a' });
    assert.equal(await current.locator('dt', { hasText: 'Total tokens' }).evaluate(e => e.nextSibling.textContent), 'Unavailable');
    assert.equal(await old.locator('dt', { hasText: 'Total tokens' }).evaluate(e => e.nextSibling.textContent), '8');
    assert.equal(await workflow.locator('dt', { hasText: 'Provider tool calls' }).evaluate(e => e.nextSibling.textContent), '0');
    await page.getByText('Independent native verification not observed.').waitFor();
    await upload(page, { ...report, graphs: [{ ...report.graphs[0], raw: payloadCanary }] });
    await page.getByText('This file is not a supported monitoring report.').waitFor();
    assert.equal(await page.locator('#report-content').textContent(), '');
    assert.ok(!(await page.content()).includes('aek-raw'));
    const spoofed = structuredClone(report);
    spoofed.graphs[0].nodes[0].role = payloadCanary;
    await upload(page, spoofed);
    await page.getByText('This file is not a supported monitoring report.').waitFor();
    assert.equal(await page.locator('img').count(), 0);
    assert.equal(await page.evaluate(() => globalThis.raw), undefined);
    assert.deepEqual(await context.storageState(), { cookies: [], origins: [] });
    assert.deepEqual(errors, []);
    assert.equal(requests.length, 3);
    assert.ok(requests.every(([method, origin]) => method === 'GET' && origin === 'https://monitor.test'));
  } finally {
    await browser.close();
    await rm(files, { recursive: true, force: true });
  }
});
