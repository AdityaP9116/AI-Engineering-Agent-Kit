import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { pathToFileURL } from 'node:url';

import { stageMonitor } from '../web/build-monitor.mjs';
import { report } from './monitor-fixture.mjs';

class MinimalNode {
  children = [];
  #text = '';
  files = [];
  listeners = {};
  set innerHTML(_) { throw new Error('HTML rendering is forbidden'); }
  set textContent(value) { this.#text = value; this.children = []; }
  get textContent() { return this.#text + this.children.map(child => child.textContent).join('\n'); }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; this.#text = ''; }
  addEventListener(event, callback) { this.listeners[event] = callback; }
  async change(value) {
    const serialized = JSON.stringify(value);
    this.files = [{ size: Buffer.byteLength(serialized), text: async () => serialized }];
    await this.listeners.change();
  }
}

test('staged module rejects unsafe report fields and keeps current, historical and known-zero evidence apart', async () => {
  const dir = await mkdtemp(join(tmpdir(), 'aek-monitor-module-'));
  const saved = { document: globalThis.document, fetch: globalThis.fetch };
  try {
    await stageMonitor(dir);
    const html = await readFile(join(dir, 'monitor.html'), 'utf8');
    assert.match(html, /connect-src 'none'/);
    assert.match(html, /form-action 'none'/);
    const picker = new MinimalNode();
    const feedback = new MinimalNode();
    const content = new MinimalNode();
    const nodes = { '#report-file': picker, '#report-feedback': feedback, '#report-content': content };
    let outbound = 0;
    globalThis.fetch = () => { outbound += 1; throw new Error('Unexpected network request'); };
    globalThis.document = {
      querySelector: selector => nodes[selector],
      createElement: () => new MinimalNode(),
      createDocumentFragment: () => new MinimalNode(),
    };
    await import(pathToFileURL(join(dir, 'assets/monitor.mjs')).href);
    const onDisk = process.env.AEK_MONITOR_REPORT ? JSON.parse(await readFile(process.env.AEK_MONITOR_REPORT, 'utf8')) : null;
    if (onDisk) {
      await picker.change(onDisk);
      assert.match(feedback.textContent, /Local report loaded/);
      assert.match(content.textContent, /Evidence limits/);
    }
    await picker.change({ ...report, graphs: [], capture: 'unavailable' });
    assert.match(content.textContent, /No scheduler graphs/);
    await picker.change(report);
    assert.match(feedback.textContent, /Local report loaded/);
    assert.match(content.textContent, /Current attempt: 2(.|\n)*?Total tokens\nUnavailable/);
    assert.match(content.textContent, /Historical attempt: 1(.|\n)*?Total tokens\n8/);
    assert.match(content.textContent, /Provider tool calls\n0/);
    assert.match(content.textContent, /Independent native verification not observed/);
    const malicious = '<img src=https://fixture.invalid/unknown-marker><script>throw 1</script>';
    await picker.change({ ...report, graphs: [{ ...report.graphs[0], raw: malicious }] });
    assert.match(feedback.textContent, /not a supported monitoring report/);
    assert.equal(content.textContent, '');
    const changed = structuredClone(report);
    changed.graphs[0].scope = malicious;
    await picker.change(changed);
    assert.equal(content.textContent, '');
    assert.equal(outbound, 0);
  } finally {
    globalThis.document = saved.document;
    globalThis.fetch = saved.fetch;
    await rm(dir, { recursive: true, force: true });
  }
});
