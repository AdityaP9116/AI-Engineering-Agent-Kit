import assert from 'node:assert/strict';
import test from 'node:test';

import { listRuns, saveStatus } from './api.ts';
import { filterRuns, summarize } from './queue.ts';

const run = { id: 'VR-101', title: 'Schema replay', owner: 'Atlas', status: 'queued', evidence: '' } as const;

test('search and status intersect while totals count the full queue', () => {
  const runs = [run, { ...run, id: 'VR-102', status: 'pass' } as const];
  assert.deepEqual(filterRuns(runs, ' schema ', 'queued'), [run]);
  assert.deepEqual(filterRuns(runs, 'beacon', ''), []);
  assert.deepEqual(summarize(runs), { queued: 1, pass: 1, fail: 0, running: 0 });
});

test('the typed client sends the test selector and status-only PATCH', async t => {
  const fetch = t.mock.method(globalThis, 'fetch', async () => Response.json(run));
  await saveStatus('atlas', run.id, { status: 'queued' });
  const [url, options] = fetch.mock.calls[0].arguments;
  assert.equal(url, '/api/v1/runs/VR-101');
  assert.equal(options.headers.get('X-E2-Identity'), 'atlas');
  assert.equal(options.method, 'PATCH');
  assert.deepEqual(JSON.parse(options.body), { status: 'queued' });

  fetch.mock.mockImplementation(async () => new Response(null, { status: 503 }));
  await assert.rejects(listRuns('beacon'), /503/);
});
