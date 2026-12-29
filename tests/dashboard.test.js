const {test} = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');
const html = fs.readFileSync(path.join(__dirname, '../docs/index.html'), 'utf8');
function fixture(response) {
  const c = {
    instancePayload: {instances: [{}]}, instanceMeta: {}, summaryTotal: {},
    summaryRunning: {}, summaryOther: {}, resultCount: {}, refreshButton: {},
    fetch: async () => response, formatDate: () => '-', renderInstanceCards: () => {},
    renderError: () => {}, resetCountdown: () => {}, console: {error() {}},
  };
  vm.createContext(c);
  const render = html.slice(html.indexOf('    function renderInstances('), html.indexOf('    function renderError('));
  const load = html.slice(html.indexOf('    async function loadInstances('), html.indexOf('    async function loadStatusView('));
  vm.runInContext(render + load, c);
  return c;
}
test('invalid instance JSON fails rather than showing empty or stale data', async () => {
  for (const payload of [{}, [], {instances: null}, {instances: [null]}, {instances: [[]]}]) {
    const c = fixture({ok: true, json: async () => payload});
    await c.loadInstances();
    assert.equal(c.instancesLoaded, false);
    assert.equal(c.instancePayload, null);
  }
});
test('failed refresh clears previous payload; valid empty list is accepted', async () => {
  const failed = fixture({ok: false, status: 503});
  await failed.loadInstances();
  assert.equal(failed.instancePayload, null);
  assert.equal(failed.instancesLoaded, false);
  const empty = fixture({ok: true, json: async () => ({instances: []})});
  await empty.loadInstances();
  assert.equal(empty.instancesLoaded, true);
  assert.deepEqual(empty.instancePayload.instances, []);
});
