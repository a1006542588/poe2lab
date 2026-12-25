// Offline only: exercise the production settings handlers and IPC with spies.
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { setImmediate as flush } from 'node:timers/promises';
import * as jsx from 'preact/jsx-runtime';
import ts from 'typescript';
import * as keys from '../src/state/hotkeys.ts';

const config = {
  realm: 'cn', hotkeys_enabled: true, hotkeys_game_only: true,
  cn_system_hotkeys: true, cn_copy_action: 'off', hotkeys: { price_check: 'Alt+Q' },
};
const stats = {
  ok: true, dll_loaded: false, system_mode: true, system_running: true, system_active: false,
  system_registered: 0, system_triggered: 5, system_conflicts: [], last_action: '悬停查价', last_error: '',
};

test('shortcut validation rejects unsupported combinations and respects disabled bindings', () => {
  assert.equal(keys.HOTKEYS.length, 10);
  for (const { fallback } of keys.HOTKEYS) assert.equal(keys.normalizeHotkey(fallback), fallback);
  for (const invalid of ['D', '1', 'Ctrl', 'Ctrl+D+A', 'Ctrl++D', 'D+Ctrl', 'Alt+Alt+D',
    'Win+D', 'Alt+Tab', 'Alt+F4', 'Ctrl+V', 'Control+C', 'Ctrl+Alt+Del', 'F12', 'Ctrl+F12']) {
    assert.equal(keys.normalizeHotkey(invalid), null, invalid);
  }
  assert.equal(keys.normalizeHotkey('shift + menu + control + f11'), 'Ctrl+Alt+Shift+F11');
  assert.equal(keys.normalizeHotkey('Ctrl+Return'), 'Ctrl+Enter');
  assert.equal(keys.normalizeHotkey('Shift+~'), 'Shift+`');
  assert.equal(keys.shortcut(config, 'stash_scan'), 'Alt+V');
  for (const price_check of ['off', '', '禁用', 'DISABLED', 'none']) {
    assert.equal(keys.shortcut({ ...config, hotkeys: { price_check } }, 'price_check'), '');
  }
  assert.equal(keys.shortcut({ ...config, hotkeys_enabled: false }, 'price_check'), '');
});

test('binding plan handles alias collisions, simultaneous swaps, and unrelated legacy values', () => {
  assert.match(keys.bindingPlan({}, { stash_scan: 'control + d' }).errors.join(), /Ctrl\+D/);
  const saved = { old_action: 'Ctrl+D', toggle_show: 'F12' };
  const swap = keys.bindingPlan(saved, { stash_scan: 'control+d', price_check: 'Alt+V', hideout: '' });
  assert.deepEqual(swap.errors, []);
  assert.equal(swap.existing.length, 1);
  assert.deepEqual(swap.patch, { stash_scan: 'Ctrl+D', price_check: 'Alt+V', hideout: 'off' });
  assert.deepEqual(saved, { old_action: 'Ctrl+D', toggle_show: 'F12' });
  assert.deepEqual(keys.bindingPlan({}, { price_check: 'control + d' }).patch, {});
  assert.equal(keys.recordedCombo({ key: 'q', code: 'KeyQ', altKey: true }), 'Alt+Q');
  assert.equal(keys.recordedCombo({ key: 'v', code: 'KeyV', ctrlKey: true }), undefined);
  assert.equal(keys.recordedCombo({ key: 'F11', code: 'F11' }), 'F11');
});

test('Windows and DLL diagnostics are distinct; copy requires CN foreground-only but not Windows mode', () => {
  const active = { ...stats, system_active: true, system_registered: 10 };
  const dll = { ...stats, dll_loaded: true, system_mode: false, stats: { enabled: 1, hook_alive: 1 } };
  assert.equal(keys.hotkeyStatus(config, stats).label, '待进游戏');
  assert.equal(keys.hotkeyStatus(config, active).ready, true);
  assert.equal(keys.hotkeyStatus(config, { ...stats, system_conflicts: ['Alt+Q'] }).label, '有冲突');
  assert.equal(keys.hotkeyStatus(config, { ...active, system_running: false }).ready, false);
  assert.equal(keys.hotkeyStatus({ ...config, realm: 'global' }, active).ready, false);
  assert.equal(keys.hotkeyStatus({ ...config, realm: 'global' }, dll).ready, true);
  assert.equal(keys.hotkeyStatus({ ...config, cn_system_hotkeys: false }, dll).ready, true);
  assert.equal(keys.hotkeyStatus({ ...config, hotkeys_enabled: false }, active).label, '已关闭');
  assert.equal(keys.copyAction(config), 'off');
  for (const cn_copy_action of ['price', 'farm']) {
    const cn = { ...config, cn_system_hotkeys: false, cn_copy_action };
    assert.equal(keys.copyAction(cn), cn_copy_action);
    for (const extra of [{ realm: 'global' }, { hotkeys_enabled: false }, { hotkeys_game_only: false }]) {
      assert.equal(keys.copyAction({ ...cn, ...extra }), 'off');
    }
  }
});

function load(file, modules, window = {}) {
  const source = readFileSync(new URL(`../src/${file}`, import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(source, {
    fileName: file, compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX, jsxImportSource: 'preact' },
  });
  const exports = {};
  new Function('exports', 'require', 'window', outputText)(exports, name => {
    assert.ok(Object.hasOwn(modules, name), `Unexpected dependency ${name}`);
    return modules[name];
  }, window);
  return exports;
}

function settings(realm) {
  const calls = [], toasts = [], memory = [], recording = [];
  let cleanup;
  let cursor = 0;
  const store = {
    config: { ...config, realm },
    hotkeyStats: { ...stats, system_conflicts: ['Alt+Q 已被占用'], last_game_count: 0, game_higher: true },
    patchConfig: async patch => { calls.push(patch); return config; },
    refreshHotkeys: async () => {},
    pushToast: (...args) => toasts.push(args),
  };
  const hooks = {
    useEffect(fn) { cleanup = fn(); },
    useState(init) {
      const i = cursor++;
      if (!(i in memory)) memory[i] = init;
      return [memory[i], next => { memory[i] = typeof next === 'function' ? next(memory[i]) : next; }];
    },
    useRef: init => memory[cursor++] ??= { current: init },
  };
  const { HotkeySettings } = load('pages/HotkeySettings.tsx', {
    'preact/hooks': hooks, 'preact/jsx-runtime': jsx, '../components/UiKit': { ToggleSwitch: 'toggle' },
    '../state/hotkeys': keys, '../state/appStore': { useAppStore: () => store },
    '../api/tauri': { api: {
      reloadHotkeys: async () => ({ ok: false, error: '未加载' }),
      setHotkeyRecording: async active => recording.push(active),
    } },
  });
  function render() {
    cursor = 0;
    const nodes = [];
    function visit(n) {
      if (Array.isArray(n)) n.forEach(visit);
      else if (n?.props) { nodes.push(n); visit(n.props.children); }
    }
    visit(HotkeySettings());
    return {
      select: nodes.find(n => n.type === 'select')?.props,
      system: nodes.find(n => n.type === 'toggle' && n.props.label.includes('Windows'))?.props,
      input: nodes.find(n => n.props['aria-label'] === '悬停快速查价')?.props,
      alert: nodes.find(n => n.props.role === 'alert')?.props,
      hints: nodes.flatMap(n => n.props.children).filter(c => typeof c === 'string').join(''),
      button: label => nodes.find(n => n.type === 'button' && n.props.children === label)?.props,
    };
  }
  return { calls, toasts, render, store, recording, unmount: () => cleanup() };
}

test('shortcut fields release existing bindings during editing and restore on blur or navigation', () => {
  const { render, recording, unmount } = settings('cn');
  const { input } = render();
  const focus = { currentTarget: { select() {} } };
  input.onFocus(focus);
  input.onBlur();
  input.onFocus(focus);
  unmount();
  assert.deepEqual(recording, [true, false, true, false]);
});

test('CN options are opt-in patches and the international settings have no CN controls', async () => {
  const global = settings('global');
  assert.equal(global.render().system, undefined);
  assert.equal(global.render().select, undefined);
  assert.doesNotMatch(global.render().hints, /上次游戏内注册|游戏权限高于工具/);
  assert.deepEqual(global.calls, []);
  const { render, calls, store } = settings('cn');
  assert.match(render().alert.children.join(''), /上次游戏内注册冲突.*Alt\+Q/);
  assert.match(render().hints, /上次游戏内注册 0 项/);
  assert.match(render().hints, /游戏权限高于工具/);
  store.hotkeyStats.system_active = true;
  assert.doesNotMatch(render().hints, /上次游戏内注册 \d+ 项/);
  assert.equal(render().select.value, 'off');
  assert.deepEqual(calls, []);
  render().system.onChange(false);
  await flush();
  render().select.onChange({ currentTarget: { value: 'farm' } });
  await flush();
  assert.deepEqual(calls, [{ cn_system_hotkeys: false }, { cn_copy_action: 'farm' }]);
  store.config.hotkeys_game_only = false;
  assert.equal(render().system.disabled, true);
  assert.equal(render().select.children[1].props.disabled, true);
});

test('draft recording, invalid/conflicting bindings, cancellation and reload errors do not silently save', async () => {
  const { render, calls, toasts } = settings('cn');
  for (const value of ['Alt+V', 'Ctrl+C', 'Ctrl+Alt+Del']) {
    render().input.onInput({ currentTarget: { value } });
    assert.equal(render().button('保存改键').disabled, true);
  }
  render().button('取消改键').onClick();
  assert.equal(render().input.value, 'Alt+Q');
  render().input.onKeyDown({ key: 'g', code: 'KeyG', ctrlKey: true, stopPropagation() {}, preventDefault() {} });
  assert.equal(render().input.value, 'Ctrl+G');
  assert.deepEqual(calls, []);
  render().button('保存改键').onClick();
  await flush();
  assert.deepEqual(calls, [{ hotkeys: { price_check: 'Ctrl+G' } }]);
  render().button('重载热键').onClick();
  await flush();
  assert.deepEqual(toasts.at(-1), ['未加载', 'err']);
});

test('only the item delivery listener is directed to the price_popup webview', async () => {
  const calls = [], received = [];
  const { listenEvent } = load('api/tauri.ts', {
    '@tauri-apps/api/core': {}, '@tauri-apps/api/window': {}, '@tauri-apps/plugin-dialog': {},
    '@tauri-apps/plugin-opener': {}, '../data/vfxPresets.json': {},
    '@tauri-apps/api/event': { listen: async (...args) => { calls.push(args); return () => {}; } },
  }, { __TAURI_INTERNALS__: {} });
  await listenEvent('price-check-request', payload => received.push(payload));
  await listenEvent('hotkey-error', payload => received.push(payload));
  assert.deepEqual(calls[0][2], { target: 'price_popup' });
  assert.equal(calls[1].length, 2);
  calls[0][1]({ payload: { request_id: 1, raw_text: '', error: '未复制' } });
  calls[1][1]({ payload: '发送失败' });
  assert.deepEqual(received, [{ request_id: 1, raw_text: '', error: '未复制' }, '发送失败']);
});
