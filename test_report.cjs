const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const html = fs.readFileSync(path.join(__dirname, 'index.html'), 'utf8');
const script = html.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
const timestamp = '2026-12-02T13:30:00.000Z';
const meta = {schema: 'droplog.v1', interval: 2, host: 'example.com', started: timestamp};
const row = (elapsed, wifi = 'up', gateway = 'up', https = 'up') => {
  return {elapsed, wifi, gateway, https, timestamp, http: https === 'up' ? 200 : null};
};

function harness(embedded = null) {
  const nodes = new Map();
  function node() {
    return {
      textContent: '', children: [], style: {}, dataset: {}, attributes: {},
      setAttribute(name, value) { this.attributes[name] = String(value); },
      append(...children) { this.children.push(...children); },
      replaceChildren(...children) { this.children = children; },
      click() { this.clicked = true; },
      focus() {},
      remove() {}
    };
  }
  const get = id => {
    if (!nodes.has(id)) nodes.set(id, node());
    return nodes.get(id);
  };
  get('capture').textContent = JSON.stringify(embedded);
  let nextFrame;
  let clipboard;
  let downloaded;
  const body = node();
  const context = vm.createContext({
    document: {getElementById: get, createElement: node, body},
    navigator: {clipboard: {writeText: value => { clipboard = value; }}},
    requestAnimationFrame: callback => { nextFrame = callback; return 1; },
    cancelAnimationFrame() {}, performance: {now: () => 0}, setTimeout() {},
    Blob, URL: {createObjectURL: blob => { downloaded = blob; return 'blob:test'; }}
  });
  vm.runInContext(script, context);
  return {
    get, context, body,
    replayAt: ms => nextFrame(ms),
    copy: () => clipboard,
    download: () => downloaded,
    open: text => vm.runInContext('openCaptures', context)([{text: () => Promise.resolve(text)}]),
    openMany: files => vm.runInContext('openCaptures', context)(files)
  };
}

test('sample groups failures, seeks to both incidents, and exports the same evidence', async () => {
  const ui = harness();
  assert.equal(ui.get('kind').textContent, 'SIMULATED TRACE');
  assert.equal(ui.get('total-incidents').textContent, 2);
  assert.equal(ui.get('longest').textContent, '~12s');
  const [wireless, https] = ui.get('incidents').children;
  assert.match(wireless.children[0].children[0].textContent, /Wi-Fi adapter went down/);
  assert.match(https.children[0].children[0].textContent, /HTTPS failed while local checks passed/);
  https.children[0].onclick();
  assert.equal(ui.get('position').textContent, '36s / 60s');
  assert.equal(https.children[0].attributes['aria-pressed'], 'true');
  assert.deepEqual(ui.get('snapshot').children.map(tag => tag.dataset.state), ['up', 'up', 'down']);
  ui.get('play').onclick();
  ui.replayAt(2_000);
  assert.equal(ui.get('position').textContent, '12s / 60s');
  assert.deepEqual(ui.get('snapshot').children.map(tag => tag.dataset.state), ['down', 'skipped', 'down']);
  await ui.get('copy').onclick();
  ui.get('download').onclick();
  assert.equal(ui.body.children[0].download, 'droplog-simulated-summary.txt');
  assert.equal(await ui.download().text(), ui.copy());
  assert.match(ui.copy(), /6 skipped/);
  assert.match(ui.copy(), /Recovery observed at 44s/);
});

test('long gaps and unknown recovery never imply a complete outage duration', () => {
  const ui = harness({
    kind: 'capture', meta,
    samples: [row(0), row(2, 'down', 'skipped', 'down'), row(16, 'down', 'skipped', 'down'), row(18, 'unknown', 'skipped', 'up')]
  });
  assert.equal(ui.get('total-incidents').textContent, 2);
  assert.equal(ui.get('longest').textContent, '—');
  const summary = ui.get('summary-text').textContent;
  assert.equal(summary.match(/Recovery unobserved/g).length, 2);
  ui.get('seek').oninput({target: {value: '10'}});
  assert.deepEqual(ui.get('snapshot').children.map(tag => tag.dataset.state), ['unknown', 'unknown', 'unknown']);
});

test('private import accepts an old capture and returns to the sample', async () => {
  const ui = harness();
  await ui.open([meta, row(0), row(2, 'up', 'down', 'down'), row(4)].map(JSON.stringify).join('\n') + '\n{"timestamp":');
  assert.equal(ui.get('kind').textContent, 'LOCAL CAPTURE');
  assert.equal(ui.get('total-incidents').textContent, 1);
  assert.match(ui.get('summary-text').textContent, /Gateway and HTTPS checks failed/);
  assert.equal(ui.get('longest').textContent, '~2s');
  await ui.open([meta, row(0, 'not-a-status')].map(JSON.stringify).join('\n'));
  assert.equal(ui.get('import-error').hidden, false);
  assert.equal(ui.get('total-incidents').textContent, 1);
  ui.get('show-sample').onclick();
  assert.equal(ui.get('kind').textContent, 'SIMULATED TRACE');
  assert.equal(ui.get('total-incidents').textContent, 2);
  assert.equal(ui.get('import-error').hidden, true);
});

test('workbench compares before and after using measured checks and can switch sessions', () => {
  const ui = harness();
  assert.equal(ui.get('session-rows').children.length, 2);
  const [wifi, gateway, https] = ui.get('compare-rows').children;
  assert.equal(wifi.children[1].textContent, '6/31 (19.4%)');
  assert.equal(gateway.children[1].textContent, '0/25 (0.0%)');
  assert.equal(https.children[1].textContent, '10/31 (32.3%)');
  assert.equal(https.children[2].textContent, '1/31 (3.2%)');
  assert.equal(https.children[3].textContent, '-29.0 pp');
  ui.get('session-rows').children[1].children[0].children[0].onclick();
  assert.equal(ui.get('total-incidents').textContent, 1);
  assert.match(ui.get('report-title').textContent, /After change/);
});

test('batch import retains valid sessions, reports invalid files, and exports safe CSV', async () => {
  const ui = harness();
  const file = (name, entries) => ({name, text: async () => entries.map(JSON.stringify).join('\n')});
  await ui.openMany([
    file('before.ndjson', [{...meta, label: '=2+2'}, row(0, 'up', 'skipped', 'down'), row(2)]),
    file('bad.ndjson', [{}]),
    file('after.ndjson', [{...meta, host: 'other.example'}, row(0), row(2)])
  ]);
  assert.equal(ui.get('session-rows').children.length, 4);
  assert.match(ui.get('import-error').textContent, /bad.ndjson/);
  assert.equal(ui.get('baseline').value, 'capture-1');
  assert.equal(ui.get('comparison').value, 'capture-2');
  assert.match(ui.get('compare-note').textContent, /hostnames differ/);
  assert.equal(ui.get('compare-rows').children[2].children[3].textContent, '—');
  ui.get('download-csv').onclick();
  assert.equal(ui.body.children[0].download, 'droplog-sessions.csv');
  const csv = await ui.download().text();
  assert.match(csv, /"'=2\+2","local"/);
  assert.match(csv, /"https_failure_pct"/);
  assert.match(csv, /"simulated"/);
});
