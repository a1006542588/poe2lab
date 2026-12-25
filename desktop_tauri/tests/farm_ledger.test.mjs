// Offline, no clipboard access or native commands. Exercise the form against an IPC spy.
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { setImmediate as flush } from 'node:timers/promises';
import * as jsx from 'preact/jsx-runtime';
import ts from 'typescript';
import * as display from '../src/pages/assistant/farmDisplay.ts';
import * as hotkeys from '../src/state/hotkeys.ts';
import * as draft from '../src/pages/assistant/farmDraft.ts';

const source = readFileSync(new URL('../src/pages/assistant/FarmLedger.tsx', import.meta.url), 'utf8');
const { outputText } = ts.transpileModule(source, {
  fileName: 'FarmLedger.tsx',
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
    jsx: ts.JsxEmit.ReactJSX, jsxImportSource: 'preact' },
});
const run = run_id => ({ run_id, zone: run_id, start_time: '12:00', elapsed_sec: 10 });
const quote = { name: 'Divine Orb', quantity: 2, unit_ex: 200, source: 'global', reason: '' };
const preview = { token: 'verified', quotes: [quote], source: 'poe.ninja', updated_at: 'test' };

function nodes(tree) {
  if (Array.isArray(tree)) return tree.flatMap(nodes);
  return tree?.props ? [tree, ...nodes(tree.props.children)] : [];
}
function text(node) {
  if (Array.isArray(node)) return node.map(text).join('');
  if (node?.props) return text(node.props.children);
  return typeof node === 'string' || typeof node === 'number' ? String(node) : '';
}

function fixture({ fail = false, history = false, mismatch = false } = {}) {
  const calls = [];
  const entries = [{ ...quote, id: 'item1', run_id: 'one', at: 200, kind: 'loot' }];
  const snap = {
    realm: 'global', league: 'League', active_run: run('one'), recent_runs: [], session_id: 'session',
    farm: { scope: 'scope', entries, source: 'poe.ninja', updated_at: 'test' },
  };
  const api = {
    farmPreview: async (...args) => {
      calls.push(['preview', ...args]);
      if (fail) throw new Error('预览失败');
      return preview;
    },
    farmCommit: async (...args) => { calls.push(['commit', ...args]); return snap; },
    farmUndo: async (scope, id) => {
      calls.push(['undo', scope, id]);
      return { ...snap, farm: { ...snap.farm, entries: snap.farm.entries.filter(row => row.id !== id) } };
    },
    farmSetPrice: async (scope, id, unitEx) => {
      calls.push(['price', scope, id, unitEx]);
      if (fail) throw new Error('保存补价失败');
      const entries = snap.farm.entries.map(row =>
        row.id === id ? { ...row, unit_ex: unitEx, source: 'manual' } : row);
      if (mismatch) return { ...snap, farm: { ...snap.farm, entries: [{ ...entries[0], run_id: 'other' }] } };
      snap.farm = { ...snap.farm, entries };
      return snap;
    },
  };
  const store = {
    config: { hotkeys_enabled: true, hotkeys: { stash_scan: 'Shift+V' } },
    refreshMarket: manual => calls.push(['refresh', manual]), pushToast: () => {},
  };
  let cursor = 0;
  const memory = [];
  const hooks = {
    useState(init) {
      const i = cursor++;
      if (!(i in memory)) memory[i] = init;
      return [memory[i], next => { memory[i] = typeof next === 'function' ? next(memory[i]) : next; }];
    },
    useRef(init) { return memory[cursor++] ??= { current: init }; },
    useMemo: fn => fn(), useEffect: () => {},
  };
  const modules = {
    'preact/hooks': hooks, 'preact/jsx-runtime': jsx, '../../api/tauri': { api },
    '../../state/appStore': { useAppStore: () => store }, '../../components/Icons': { IconRefresh: () => null },
    './farmDraft': draft, './farmDisplay': display, '../../state/hotkeys': hotkeys,
  };
  const exports = {};
  new Function('exports', 'require', outputText)(exports, name => {
    assert.ok(Object.hasOwn(modules, name), `Unexpected dependency ${name}`);
    return modules[name];
  });
  function render() {
    cursor = 0;
    const form = exports.FarmLedger({ snap, activeSec: 10 });
    const child = nodes(form).find(node => node.type?.name === 'RunHistory');
    const tree = history ? child.type(child.props) : form;
    const children = nodes(tree);
    return {
      label: text(tree),
      formLabel: text(form),
      button: label => children.find(node => node.type === 'button' && text(node).trim() === label)?.props,
      input: type => children.find(node => node.type === type)?.props,
      preview: children.find(node => node.type?.name === 'PreviewRows')?.props,
    };
  }
  return { render, snap, calls };
}

test('paste never auto-commits; an in-progress map change keeps the original ID and manual edits', async () => {
  const { render, snap, calls } = fixture();
  assert.match(render().label, /Shift\+V/);
  render().input('textarea').onInput({ currentTarget: { value: '神圣石 x2' } });
  assert.deepEqual(calls, []);
  snap.recent_runs = [{ ...snap.active_run, duration_sec: 42 }];
  snap.active_run = run('two');
  assert.equal(render().input('select').value, 'one');
  render().button('预览并校对').onClick();
  await flush();
  assert.deepEqual(calls, [['preview', 'scope', 'one', '神圣石 x2']]);
  render().preview.edit(0, { quantity: '4', price: '7.25' });
  render().input('input').onInput({ currentTarget: { value: '5' } });
  render().button('刷新本服行情').onClick();
  assert.deepEqual(calls[1], ['refresh', true]);
  const confirm = render().button('确认入账');
  confirm.onClick();
  confirm.onClick();
  await flush();
  assert.deepEqual(calls.slice(2), [['commit', 'scope', 'one', 'verified', [{ index: 0, quantity: 4, unit_ex: 7.25 }], 5]]);
  assert.equal(render().input('select').value, 'two');
  assert.equal(render().input('textarea').value, '');
  assert.equal(render().button('确认入账'), undefined);
});

test('removed map, retargeting and text changes all invalidate confirmation', async () => {
  const { render, snap, calls } = fixture();
  render().input('textarea').onInput({ currentTarget: { value: '2D' } });
  render().button('预览并校对').onClick();
  await flush();
  snap.active_run = run('other');
  assert.equal(render().input('select').value, '');
  assert.equal(render().button('确认入账'), undefined);
  render().input('select').onChange({ currentTarget: { value: 'other' } });
  assert.equal(render().preview, undefined);
  render().button('预览并校对').onClick();
  await flush();
  render().input('textarea').onInput({ currentTarget: { value: '3D' } });
  assert.equal(render().button('确认入账'), undefined);
  assert.deepEqual(calls.map(row => row[0]), ['preview', 'preview']);
});

test('IPC failure, empty inputs, and overlong UTF-8 lists do not produce a fake quote', async () => {
  const { render, calls } = fixture({ fail: true });
  assert.equal(render().button('预览并校对').disabled, true);
  render().input('textarea').onInput({ currentTarget: { value: '神'.repeat(22000) } });
  assert.equal(render().button('预览并校对').disabled, true);
  render().input('textarea').onInput({ currentTarget: { value: '神圣石' } });
  render().button('预览并校对').onClick();
  await flush();
  assert.match(render().label, /预览失败/);
  assert.equal(render().button('确认入账'), undefined);
  assert.equal(calls.length, 1);
});

test('a standalone cost and individual undo each require explicit confirmation', async () => {
  const form = fixture();
  form.render().input('input').onInput({ currentTarget: { value: '1.25' } });
  assert.deepEqual(form.calls, []);
  form.render().button('确认追加投入 1.25 E').onClick();
  await flush();
  const token = form.calls[0][3];
  assert.match(token, /^cost:[\da-f-]{36}$/);
  assert.deepEqual(form.calls, [['commit', 'scope', 'one', token, [], 1.25]]);
  const history = fixture({ history: true });
  history.render().button('撤销').onClick();
  history.render().button('取消').onClick();
  assert.deepEqual(history.calls, []);
  history.render().button('撤销').onClick();
  history.render().button('确认撤销').onClick();
  assert.deepEqual(history.calls, [['undo', 'scope', 'item1']]);
});

test('only unpriced loot can be priced; a map change does not alter its original run, quantity or timestamp', async () => {
  const { render, calls, snap } = fixture({ history: true });
  const original = snap.farm.entries[0];
  assert.equal(render().button('补价'), undefined);
  snap.farm.entries = [{ ...original, unit_ex: 0 }, { ...original, id: 'cost', kind: 'cost', unit_ex: null }];
  assert.equal(render().button('补价'), undefined);
  const pending = { ...original, id: 'pending', quantity: 4, unit_ex: null, source: 'unpriced' };
  snap.farm.entries = [original, pending];
  render().button('补价').onClick();
  assert.equal(render().button('确认补价').disabled, true);
  render().input('input').onInput({ currentTarget: { value: '3.25' } });
  snap.active_run = run('next');
  assert.match(render().label, /预计 13 E/);
  assert.deepEqual(calls, []);
  const confirm = render().button('确认补价');
  confirm.onClick();
  confirm.onClick();
  await flush();
  assert.deepEqual(calls, [['price', 'scope', 'pending', 3.25]]);
  assert.deepEqual(snap.farm.entries, [original, { ...pending, unit_ex: 3.25, source: 'manual' }]);
  assert.equal(render().button('补价'), undefined);
  assert.equal(render().button('确认补价'), undefined);
});

test('supplementary pricing validates numbers, cancels without writing and treats zero as a final value', async () => {
  const { render, calls, snap } = fixture({ history: true });
  snap.farm.entries[0].unit_ex = null;
  render().button('补价').onClick();
  for (const value of ['', '  ', '-1', 'Infinity', '1e2', '1000000001']) {
    render().input('input').onInput({ currentTarget: { value } });
    assert.equal(render().button('确认补价').disabled, true);
    render().button('确认补价').onClick();
  }
  render().input('input').onInput({ currentTarget: { value: '4' } });
  render().button('取消').onClick();
  assert.deepEqual(calls, []);
  render().button('补价').onClick();
  assert.equal(render().input('input').value, '');
  render().input('input').onInput({ currentTarget: { value: '0' } });
  assert.match(render().label, /确认后忽略价值/);
  render().button('确认补价').onClick();
  await flush();
  assert.deepEqual(calls, [['price', 'scope', 'item1', 0]]);
  assert.equal(render().button('补价'), undefined);
});

test('failed or mismatched pricing keeps the draft; a refreshed non-null price closes it', async () => {
  for (const mode of ['fail', 'mismatch']) {
    const { render, calls, snap } = fixture({ history: true, [mode]: true });
    snap.farm.entries[0].unit_ex = null;
    render().button('补价').onClick();
    render().input('input').onInput({ currentTarget: { value: '.5' } });
    render().button('确认补价').onClick();
    await flush();
    assert.match(render().formLabel, mode === 'fail' ? /保存补价失败/ : /补价结果与原记录不符/);
    assert.equal(render().input('input').value, '.5');
    snap.farm.entries = [{ ...snap.farm.entries[0], unit_ex: 10 }];
    assert.equal(render().button('确认补价'), undefined);
    assert.equal(render().button('补价'), undefined);
    assert.deepEqual(calls, [['price', 'scope', 'item1', 0.5]]);
  }
});
