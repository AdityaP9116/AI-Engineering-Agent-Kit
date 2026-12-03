import assert from 'node:assert/strict';
import { after, before, test } from 'node:test';
import { chromium } from 'playwright';

const expect = {
  visible(locator) {
    return locator.waitFor({ state: 'visible', timeout: 5000 });
  },
  focused(locator) {
    return locator.and(locator.page().locator(':focus')).waitFor({ timeout: 5000 });
  },
};

const origin = new URL(process.env.E3_BASE_URL);
assert.match(origin.href, /^http:\/\/127\.0\.0\.1:[1-9]\d*\/$/);
const queue = '/api/v1/runs';
const atlas = { 'X-E2-Identity': 'atlas' };
const beacon = { 'X-E2-Identity': 'beacon' };

let browser;
before(async () => { browser = await chromium.launch(); });
after(async () => { await browser?.close(); });

async function fixture(t, width = 1440) {
  const context = await browser.newContext({ baseURL: origin.href, viewport: { width, height: 900 } });
  t.after(() => context.close());
  const page = await context.newPage();
  page.setDefaultTimeout(5000);
  page.setDefaultNavigationTimeout(10000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  t.after(() => assert.deepEqual(errors, [], 'Uncaught browser errors'));
  return page;
}

const row = (page, id) => page.getByRole('button', { name: new RegExp(id) });
const count = (page, label) => page.getByRole('status').filter({ hasText: label });

for (const width of [320, 1440]) {
  test(`layout and keyboard navigation at ${width}px`, async t => {
    const page = await fixture(t, width);
    await page.goto('/');
    await expect.visible(count(page, /^8 of 8 runs$/));
    await page.keyboard.press('Tab');
    const identity = page.getByRole('combobox', { name: 'Local test identity' });
    await expect.focused(identity);
    assert.deepEqual(await identity.evaluate(element => {
      const { outlineWidth, outlineStyle } = getComputedStyle(element);
      return [element.matches(':focus-visible'), Number.parseFloat(outlineWidth) > 0, outlineStyle];
    }), [true, true, 'solid']);
    await page.keyboard.press('Tab');
    await expect.focused(page.getByRole('searchbox', { name: 'Search' }));
    await page.keyboard.press('Tab');
    await expect.focused(page.getByRole('combobox', { name: 'Status', exact: true }));
    const first = row(page, 'VR-101');
    await page.keyboard.press('Tab');
    await expect.focused(first);
    await page.keyboard.press('Enter');
    const detail = page.getByRole('region', { name: 'Run details' });
    await expect.visible(detail.getByRole('heading', { name: 'Database migration rehearsal' }));
    assert.equal(await first.getAttribute('aria-pressed'), 'true');

    if (width === 320) {
      await expect.focused(detail.getByRole('heading', { name: 'Run details' }));
      await page.keyboard.press('Tab');
      await expect.focused(detail.getByRole('combobox', { name: 'Update status' }));
      await page.keyboard.press('Tab');
      await expect.focused(detail.getByRole('button', { name: 'Back to selected run' }));
      await page.keyboard.press('Enter');
    }
    await expect.focused(first);
    const widths = await page.evaluate(() => [
      innerWidth, document.documentElement.scrollWidth, document.body.scrollWidth,
    ]);
    assert.deepEqual(widths, [width, width, width], 'Viewport, root and body widths');
  });
}

test('filters, saves through FastAPI, reloads and isolates fixture users', async t => {
  const page = await fixture(t);
  const route = `${queue}/VR-102`;
  await page.goto('/');
  await expect.visible(count(page, /^8 of 8 runs$/));
  const search = page.getByRole('searchbox', { name: 'Search' });
  const status = page.getByRole('combobox', { name: 'Status', exact: true });
  await search.fill('compatibility');
  await status.selectOption('running');
  await expect.visible(page.getByRole('heading', { name: 'No matching runs' }));
  await expect.visible(count(page, /^0 of 8 runs$/));
  await page.getByRole('button', { name: 'Reset filters' }).click();
  await expect.visible(count(page, /^8 of 8 runs$/));
  await search.fill('compatibility');
  await status.selectOption('fail');
  await expect.visible(count(page, /^1 of 8 runs$/));
  await row(page, 'VR-102').click();
  await page.getByRole('combobox', { name: 'Update status' }).selectOption('pass');
  try {
    const [saved] = await Promise.all([
      page.waitForResponse(response => new URL(response.url()).pathname === route
        && response.request().method() === 'PATCH'),
      page.getByRole('button', { name: 'Save status' }).click(),
    ]);
    assert.equal(saved.status(), 200);
    assert.equal((await saved.json()).status, 'pass');
    await expect.visible(count(page, /^Status saved\.$/));
    assert.equal(await status.inputValue(), '');
    await page.reload();
    await expect.visible(page.getByRole('button', { name: /VR-102.*Pass.*Atlas/ }));

    await page.getByRole('combobox', { name: 'Local test identity' }).selectOption('beacon');
    await expect.visible(count(page, /^2 of 2 runs$/));
    await expect.visible(row(page, 'VR-201'));
    await expect.visible(row(page, 'VR-202'));
    assert.equal(await row(page, 'VR-102').count(), 0);
    for (const [headers, foreign] of [[atlas, 'VR-201'], [beacon, 'VR-102']]) {
      assert.equal((await page.request.get(`${queue}/${foreign}`, { headers })).status(), 404);
      assert.equal((await page.request.patch(`${queue}/${foreign}`, {
        headers, data: { status: 'queued' },
      })).status(), 404);
    }
    await page.getByRole('combobox', { name: 'Local test identity' }).selectOption('atlas');
    await expect.visible(count(page, /^8 of 8 runs$/));
    await expect.visible(page.getByRole('button', { name: /VR-102.*Pass.*Atlas/ }));
    assert.equal(await row(page, 'VR-201').count(), 0);
  } finally {
    const reset = await page.request.patch(route, { headers: atlas, data: { status: 'fail' } });
    assert.equal(reset.status(), 200, 'Restore the synthetic seed status');
  }
});

test('announces loading and error, then retries against the live queue', async t => {
  const page = await fixture(t);
  const gate = Promise.withResolvers();
  t.after(gate.resolve);
  await page.route(`**${queue}`, async route => {
    await gate.promise;
    await route.fulfill({ status: 503, json: { detail: 'Local database unavailable' } });
  }, { times: 1 });
  await page.goto('/');
  try {
    await expect.visible(count(page, /^Loading checks…$/));
    assert.equal(await page.getByRole('searchbox', { name: 'Search' }).isDisabled(), true);
  } finally {
    gate.resolve();
  }
  await expect.visible(page.getByRole('alert').filter({ hasText: /^Could not load checks$/ }));
  const [response] = await Promise.all([
    page.waitForResponse(reply => new URL(reply.url()).pathname === queue),
    page.getByRole('button', { name: 'Retry' }).click(),
  ]);
  assert.equal(response.status(), 200);
  await expect.visible(count(page, /^8 of 8 runs$/));
  assert.equal(await page.getByRole('alert').count(), 0);
  assert.equal(await page.getByRole('searchbox', { name: 'Search' }).isEnabled(), true);
});
