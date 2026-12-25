// Offline: exercise the panel and its real two-step confirmation hook, with no Tauri runtime.
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import * as runtime from 'preact/jsx-runtime';
import ts from 'typescript';
import * as preferences from '../src/pages/workshop/vfxPreferences.ts';

function load(file, modules, extra = '') {
  const code = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8') + extra;
  const { outputText } = ts.transpileModule(code, {
    fileName: file,
    compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX, jsxImportSource: 'preact',
    },
  });
  const exports = {};
  new Function('exports', 'require', outputText)(exports, name => {
    assert.ok(Object.hasOwn(modules, name), `Unexpected dependency ${name}`);
    return modules[name];
  });
  return exports;
}

function findAction(vnode) {
  if (Array.isArray(vnode)) return vnode.map(findAction).find(Boolean);
  if (!vnode?.props) return;
  if (vnode.type === 'button' && vnode.props.children === '检查并预览方案') return vnode.props;
  return findAction(vnode.props.children);
}

function fixture(prefs, token = 'fixture-token') {
  const calls = [];
  let prompt;
  const modules = {
    'preact/jsx-runtime': runtime,
    'preact/hooks': {
      useState: init => [typeof init === 'function' ? init() : init, next => {
        if (next?.respond) prompt = next;
      }],
      useRef: current => ({ current }),
      useLayoutEffect: init => init(),
    },
    '../../components/UiKit': { SegmentedControl: () => null },
    '../../state/appStore': { useAppStore: () => ({ pushToast: () => {} }) },
    './vfxPreferences': { ...preferences, readVfxPreferences: () => ({ prefs, warning: '' }) },
    '../../api/tauri': { api: { vfxApplyPatch: async (...args) => {
      calls.push(args);
      return args[2] ? { ok: true } : {
        ok: false, status: 'compatible', confirmation_required: true, plan_token: token,
      };
    } } },
  };
  modules['../../components/PatchConfirmation'] = load('components/PatchConfirmation.tsx', modules);
  const { VfxPanel } = load('pages/workshop/VfxPerfTab.tsx', modules, '\nexport { VfxPanel };');
  const tree = VfxPanel({ realm: 'cn', activeGameDir: 'fixture-cn', presets: [{ id: 'custom-group' }] });
  return { calls, action: findAction(tree), prompt: () => prompt };
}

test('empty selection or invalid preview token never reaches the write step', async () => {
  const empty = fixture(preferences.vfxProfile('conservative'));
  assert.equal(empty.action.disabled, true);
  await empty.action.onClick();
  assert.deepEqual(empty.calls, []);
  const invalid = fixture(preferences.vfxProfile('environment'), '');
  await invalid.action.onClick();
  assert.equal(invalid.calls.length, 1);
  assert.equal(invalid.prompt(), undefined);
});

test('manual and environment plans only pass the same snapshot and token on explicit approval', async () => {
  for (const profile of ['balanced', 'environment']) for (const approved of [false, true]) {
    const { action, calls, prompt } = fixture(preferences.vfxProfile(profile, ['custom-group']));
    assert.equal(action.disabled, false);
    const pending = action.onClick();
    await Promise.resolve();
    assert.equal(calls.length, 1);
    assert.equal(calls[0][0], 'fixture-cn');
    assert.equal(calls[0][2], undefined);
    assert.deepEqual(calls[0][1].enabled_bd_presets, profile === 'environment' ? [] : ['custom-group']);
    assert.match(prompt().title, /国服/);
    prompt().respond(approved);
    await pending;
    assert.equal(calls.length, approved ? 2 : 1);
    if (approved) assert.deepEqual(calls[1], ['fixture-cn', calls[0][1], 'fixture-token']);
  }
});
