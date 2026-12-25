import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import {
  amount, farmClock, farmEarnings, farmRuns, farmSource, formatHms, logStatus, mergeLogSnapshot, runTotals, scopedSnapshot,
} from '../src/pages/assistant/farmDisplay.ts';
import { farmDraft, farmPlan, parseEx, readEdit } from '../src/pages/assistant/farmDraft.ts';

const config = { realm: 'global', global_league: 'League A', cn_league: '赛季甲' };
const current = { run_id: 'active', zone: 'Map', start_ts: 100, elapsed_sec: 75 };
const snap = {
  realm: 'global', league: 'League A', sampled_at: 1000.25, status: 'live', in_map: true,
  total_map_sec: 90, active_run: current, zone_start_ts: 950, recent_runs: [{ run_id: 'last' }],
};
const preview = {
  token: 'preview', source: 'poe.ninja', updated_at: 'sample',
  quotes: [
    { name: 'Divine Orb', quantity: 2, unit_ex: 331, source: 'global' },
    { name: 'Excluded', quantity: 4, unit_ex: 200, source: 'global' },
    { name: 'Unlisted', quantity: 1, unit_ex: null, source: 'unpriced' },
  ],
};

test('ticks reuse only the exact book revision and the HUD accepts compact summaries', () => {
  const prev = { farm: { scope: 's', revision: 1, entries: [{ id: 'item' }] } };
  const tick = { farm: { scope: 's', revision: 1, entries: [], entries_omitted: true, net_ex: 12, priced: 1 } };
  assert.equal(farmEarnings(tick.farm).net, '12 E');
  assert.equal(mergeLogSnapshot(prev, tick).farm.entries, prev.farm.entries);
  assert.equal(mergeLogSnapshot(null, tick), null);
  assert.equal(mergeLogSnapshot(prev, { farm: { ...tick.farm, scope: 'other' } }), null);
  assert.equal(mergeLogSnapshot(prev, { farm: { ...tick.farm, revision: 2 } }), null);
  assert.equal(mergeLogSnapshot(prev, prev), prev);
});

test('assistant and HUD reject old realm or league snapshots on either transition', () => {
  assert.equal(scopedSnapshot(config, snap), snap);
  assert.equal(scopedSnapshot({ ...config, realm: 'cn' }, snap), null);
  assert.equal(scopedSnapshot({ ...config, global_league: 'League B' }, snap), null);
  assert.equal(scopedSnapshot(config, { ...snap, league: '' }), null);
  assert.equal(scopedSnapshot(config, { ...snap, realm: 'cn', league: '赛季甲' }), null);
  assert.equal(scopedSnapshot(null, snap), null);
  assert.equal(scopedSnapshot(config, null), null);
});

test('active elapsed comes from the sample, not the wall-clock start or the old map duration', () => {
  assert.deepEqual(farmClock(snap, 1004.25), { live: true, running: true, active: 79, zone: 54, total: 169 });
  assert.equal(farmClock(snap, 999).active, 75);
  assert.equal(farmClock({ ...snap, active_run: null, in_map: false, total_map_sec: 165 }, 1010).total, 165);
  assert.equal(farmClock({ ...snap, in_map: false }, 2000).total, 165);
  assert.equal(farmClock(null, 1000).total, 0);
  assert.equal(formatHms(90061), '25:01:01');
  assert.equal(formatHms(179), '02:59');
  for (const status of ['idle', 'missing', 'offline', 'error']) {
    const inactive = { ...snap, status };
    assert.ok(logStatus(inactive));
    assert.deepEqual(farmClock(inactive, 2000), { live: false, running: false, active: 75, zone: 0, total: 165 });
  }
});

test('map picker uses the active ID first, otherwise the most recent; no duplicate IDs', () => {
  assert.deepEqual(farmRuns({ ...snap, recent_runs: [...snap.recent_runs, current, { run_id: '' }] })
    .map(r => r.run_id), ['active', 'last']);
  assert.equal(farmRuns({ ...snap, active_run: null })[0].run_id, 'last');
  assert.deepEqual(farmRuns(null), []);
});

test('no estimated income: separate empty, unpriced, genuine zero, loss, and missing currency rates', () => {
  const farm = {
    entries: [{}], elapsed_sec: 1800, priced: 1, unpriced: 0, net_ex: -50,
    cost_ex: 80, d2e: 200, div_per_hour: -0.5, ex_per_hour: -100,
  };
  assert.equal(farmEarnings().net, '尚未记账');
  assert.equal(farmEarnings({ ...farm, entries: [] }).hourly, '—');
  assert.equal(farmEarnings({ ...farm, priced: 0, unpriced: 1, cost_ex: 0 }).net, '待估价');
  assert.equal(farmEarnings({ ...farm, net_ex: 0 }).net, '0 E');
  assert.equal(farmEarnings({ ...farm, priced: 0 }).negative, true);
  assert.equal(farmEarnings({ ...farm, elapsed_sec: 59 }).hourly, '—');
  assert.equal(farmEarnings(farm).hourly, '-0.5 D/h');
  assert.equal(farmEarnings({ ...farm, d2e: null }).hourly, '-100 E/h');
  assert.equal(farmEarnings({ ...farm, d2e: 0 }).hourly, '-100 E/h');
  assert.equal(amount(0.000001), '0.000001 E');
  assert.equal(amount(NaN), '—');
  assert.equal(farmSource('manual'), '手填');
});

test('per-map totals preserve unpriced items, additional costs and undo by entry ID', () => {
  const entries = [
    { run_id: 'a', kind: 'cost', id: '1', unit_ex: 20, quantity: 1 },
    { run_id: 'a', kind: 'cost', id: '2', unit_ex: 0.5, quantity: 1 },
    { run_id: 'a', kind: 'loot', id: '3', unit_ex: 12.5, quantity: 4 },
    { run_id: 'b', kind: 'loot', id: '4', unit_ex: null, quantity: 10 },
    { run_id: 'b', kind: 'loot', id: '5', unit_ex: 0, quantity: 2 },
  ];
  const totals = runTotals(entries);
  assert.deepEqual(totals.get('a'), { cost: 20.5, income: 50, unpriced: 0, count: 3 });
  assert.deepEqual(totals.get('b'), { cost: 0, income: 0, unpriced: 1, count: 2 });
  assert.equal(runTotals(entries.filter(e => e.id !== '1')).get('a').cost, 0.5);
});

test('preview edits preserve original indices; empty prices stay pending, zero is deliberate', () => {
  const draft = farmDraft('session', 'active', 'text', 1000, preview);
  draft.edits[0].quantity = '3';
  draft.edits[1].selected = false;
  const plan = () => farmPlan('session', 'active', 'text', '15.5', draft, 2000);
  assert.deepEqual(plan(), {
    token: 'preview', rows: [{ index: 0, quantity: 3, unit_ex: 331 }, { index: 2, quantity: 1, unit_ex: null }],
    costEx: 15.5, income: 993, unpriced: 1,
  });
  draft.edits[2].price = '0';
  assert.equal(plan().unpriced, 0);
  assert.equal(plan().rows[1].unit_ex, 0);
  draft.edits[2].price = '6.75';
  assert.equal(plan().income, 999.75);
  assert.equal(preview.quotes[2].unit_ex, null);
});

test('expired tokens, switched maps, altered input and missing session block commits', () => {
  const draft = farmDraft('session', 'active', 'text', 1000, preview);
  assert.throws(() => farmDraft('session', 'active', 'text', 0, { ...preview, token: '' }));
  assert.throws(() => farmDraft('session', 'active', 'text', 0, { ...preview, quotes: Array(101).fill(preview.quotes[0]) }));
  assert.ok(farmPlan('session', 'active', 'text', '', draft, 300999).token);
  for (const args of [
    ['session', 'active', 'text', '', draft, 301000],
    ['session', 'active', 'text', '', draft, 999],
    ['session', 'other', 'text', '', draft, 2000],
    ['another', 'active', 'text', '', draft, 2000],
    ['session', 'active', 'changed', '', draft, 2000],
    ['session', 'active', 'text', '1', null, 2000],
    ['session', '', '', '1', null, 2000],
    ['', 'active', '', '1', null, 2000],
  ]) assert.ok(farmPlan(...args).error);
  draft.edits.forEach(r => { r.selected = false; });
  assert.ok(farmPlan('session', 'active', 'text', '2', draft, 2000).error);
});

test('only a positive standalone cost bypasses a text preview; numeric limits mirror IPC', () => {
  assert.deepEqual(farmPlan('session', 'active', '', '.25', null, 2000),
    { token: '', rows: [], costEx: 0.25, income: 0, unpriced: 0 });
  assert.ok('error' in farmPlan('session', 'active', '', '0', null, 2000));
  for (const x of ['1e3', '-1', '0x12', 'Infinity', '1,23', '1.5E', '1000000001']) {
    assert.ok(Number.isNaN(parseEx(x)));
    assert.ok(farmPlan('session', 'active', '', x, null, 2000).error);
  }
  for (const quantity of ['0', '-1', '2.5', '', '1000001', '1e2']) assert.equal(readEdit({ quantity, price: '1' }).valid, false);
  assert.equal(readEdit({ quantity: '1000000', price: '1000000000' }).valid, true);
});
