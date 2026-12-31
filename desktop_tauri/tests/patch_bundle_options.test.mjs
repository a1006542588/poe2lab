import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import * as runtime from 'preact/jsx-runtime';
import ts from 'typescript';
import * as bundle from '../src/pages/workshop/patchBundleOptions.ts';

const { ALERTS, patchBundleOptions } = bundle;
const profile = {
  include_affix_tiers: true, include_alt_colors: false, include_map_hazards: false,
  csd_config: { enable_gear_t1_t3: false, enable_reward_alerts: true, palette: 'sunset',
    custom_affix_rules: [{ keyword: '最大生命', badge: '', min_val: 80 }] },
  qol_config: { enable_high_value_chests: false, enable_sailing_20_islands: false },
  qol_pack: { enable_sailing_20_islands: true },
  apply_tablet_isolation: true, tablet_isolated_mode: false,
  apply_icon_overhaul: false, include_icon_overhaul: true, icon_selected: [],
};

test('standard and workshop resolve the same saved switches, nested rules and partial gameplay pack', () => {
  const resolved = patchBundleOptions(profile, 'custom');
  assert.deepEqual(patchBundleOptions(profile, 'standard_full'), resolved);
  assert.equal(resolved.include_gear_t1_t3, false);
  assert.equal(resolved.include_alt_colors, false);
  assert.equal(resolved.enable_reward_alerts, true);
  assert.equal(resolved.enable_map_hazards, false);
  assert.deepEqual(resolved.custom_affix_rules, profile.csd_config.custom_affix_rules);
  assert.equal(resolved.csd_palette, 'sunset');
  assert.equal(resolved.qol_config.enable_high_value_chests, false);
  assert.equal(resolved.qol_config.enable_sailing_20_islands, true);
  assert.equal(resolved.apply_tablet_isolation, false);
  assert.equal(resolved.apply_icon_overhaul, true);
  assert.deepEqual(resolved.icon_selected, []);
});

test('cleared rules and legacy value-only/disabled choices are not silently enabled', () => {
  const legacy = { ...profile, csd_mode: 'color_only', custom_affix_rules: [],
    include_expedition_trials: false, include_map_hazards: true, include_ocean_rumours: false,
    qol_config: {}, qol_pack: {} };
  for (const preset of ['custom', 'standard_full', 'cn_zero_rename_v3']) {
    const options = patchBundleOptions(legacy, preset);
    assert.deepEqual(options.custom_affix_rules, []);
    assert.equal(options.csd_mode, 'value_only');
    assert.equal(options.enable_sanctum_expedition_chest_monster, false);
    assert.equal(options.qol_config.enable_sailing_20_islands, false);
  }
});

test('sailing runes use their own saved switch and artwork, independent of price icons and island clues', () => {
  for (const preset of ['custom', 'standard_full', 'cn_zero_rename_v3']) {
    const defaults = patchBundleOptions({
      include_icon_overhaul: false, icon_selected: [], include_ocean_rumours: false,
    }, preset);
    assert.equal(defaults.apply_icon_overhaul, false);
    assert.equal(defaults.qol_config.enable_sailing_20_islands, false);
    assert.equal(defaults.include_expedition_runes, true);
    assert.equal(defaults.expedition_rune_style, 'banana_art');
    const off = patchBundleOptions({
      include_expedition_runes: false, expedition_rune_style: 'classic_overlay',
    }, preset);
    assert.equal(off.include_expedition_runes, false);
    assert.equal(off.expedition_rune_style, 'classic_overlay');
    assert.equal(off.apply_icon_overhaul, true);
    assert.equal(off.qol_config.enable_sailing_20_islands, true);
    assert.equal(patchBundleOptions({ expedition_rune_style: 'unknown' }, preset).expedition_rune_style, 'banana_art');
  }
  assert.equal(patchBundleOptions({ include_expedition_runes: true }, 'zh_only').include_expedition_runes, false);
});

test('gear tint defaults to Fractured-safe numeric colouring and respects explicit modes', () => {
  for (const preset of ['custom', 'standard_full', 'cn_zero_rename_v3']) {
    const defaults = patchBundleOptions({}, preset);
    assert.equal(defaults.include_gear_t1_t3, true);
    assert.equal(defaults.csd_mode, preset === 'cn_zero_rename_v3' ? 'value_only' : 'color_and_tag');
    for (const mode of ['value_only', 'line_only', 'color_only']) {
      const expected = mode === 'color_only' ? 'value_only' : mode;
      assert.equal(patchBundleOptions({ csd_config: { mode } }, preset).csd_mode, expected);
      assert.equal(patchBundleOptions({ csd_mode: mode, csd_config: { mode: 'color_and_tag' } }, preset).csd_mode, expected);
    }
  }
});

test('CN suppresses badges with Fractured-safe value_only; pure translation requests no affix edits and neither changes the draft', () => {
  const draft = { ...profile, include_gear_t1_t3: true, include_alt_colors: true, csd_mode: 'color_and_tag' };
  const original = structuredClone(draft);
  const cn = patchBundleOptions(draft, 'cn_zero_rename_v3');
  assert.equal(cn.csd_mode, 'value_only');
  assert.equal(cn.include_gear_t1_t3 && cn.include_alt_colors, true);
  assert.equal(cn.custom_affix_rules.length, 1);
  const zh = patchBundleOptions(draft, 'zh_only');
  assert.equal(zh.include_gear_t1_t3 || zh.include_alt_colors, false);
  assert.deepEqual(zh.custom_affix_rules, []);
  assert.ok(ALERTS.every(({ key }) => zh[key] === false));
  assert.ok(Object.values(zh.qol_config).every(flag => flag === false));
  assert.deepEqual(draft, original);
  assert.equal(patchBundleOptions(draft, 'standard_full').csd_mode, 'color_and_tag');
});

test('one-click analysis, preview and approval submit the same options to the bridge', async () => {
  const calls = [];
  const refreshes = [];
  const config = { realm: 'global', price_patch_options: profile };
  const modules = {
    'preact/jsx-runtime': runtime,
    'preact/hooks': { useEffect() {}, useRef: current => ({ current }), useState: v => [v, () => {}] },
    '../api/tauri': { patchGameDir: () => 'fixture', FILTER_PRESETS_DEFAULT: [], FILTER_THEMES_DEFAULT: [],
      api: {
        patchInspectGame: async () => ({ ok: true, realm: config.realm }),
        patchSyncPricesOnly: async (...args) => { refreshes.push(args); return { ok: true }; },
        patchApplyBundle: async (...args) => {
          calls.push(args);
          return args[3] ? { ok: true } : { confirmation_required: true, can_install: true };
        },
      } },
    '../state/appStore': { useAppStore: () => ({ config, pushToast() {} }) },
    '../state/hotkeys': { shortcut() {}, hotkeyStatus: () => ({}) },
    '../components/PatchConfirmation': { usePatchConfirmation: () => ({
      async runPatch(_, apply) { await apply(undefined, 'compatible'); return apply('approved', 'compatible'); },
    }) },
    './workshop/filterAppearance': { useFilterAppearance: () => ({ appearance: {} }) },
    './workshop/patchBundleOptions': bundle,
  };
  const code = readFileSync(new URL('../src/pages/OneClickCenterPage.tsx', import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(code, { fileName: 'OneClickCenterPage.tsx', compilerOptions: {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, jsxImportSource: 'preact',
  } });
  const page = {};
  new Function('exports', 'require', outputText)(page, name => modules[name] ?? {});
  function action(node, text) {
    if (Array.isArray(node)) return node.map(n => action(n, text)).find(Boolean);
    if (!node?.props) return;
    if (node.type === 'button') {
      const flat = [node.props.children].flat();
      if (flat.some(c => typeof c === 'string' && c.includes(text))) return node.props.onClick;
    }
    return action(node.props.children, text);
  }
  for (const [realm, preset, saved, mode, expZh, expFunc] of [
    ['global', 'custom', { ...profile, include_global_zh: true, expedition_rune_style: 'classic_overlay' }, 'color_and_tag', true, true],
    ['global', 'zh_only', { ...profile, include_global_zh: true, apply_functional_patch: false }, 'color_and_tag', true, false],
    ['global', 'custom', { ...profile, include_global_zh: false, apply_functional_patch: true }, 'color_and_tag', false, true],
    ['cn', 'cn_zero_rename_v3', { ...profile, cn_zero_rename_v3: true, include_gear_t1_t3: true, include_expedition_runes: false }, 'value_only', false, true],
    ['cn', 'custom', { include_gear_t1_t3: true, csd_mode: 'color_only' }, 'value_only', false, true],
  ]) {
    config.realm = realm;
    config.price_patch_options = saved;
    calls.length = 0;
    refreshes.length = 0;
    const tree = page.OneClickCenterPage();
    await action(tree, '分析已有补丁')();
    await action(tree, '检查并安装')();
    await action(tree, '仅刷新物价')();
    const basePreset = preset === 'zh_only' ? 'custom' : preset;
    const expected = {
      ...patchBundleOptions(saved, basePreset),
      apply_zh_translation: expZh,
      include_global_zh: expZh,
      apply_functional_patch: expFunc,
    };
    assert.equal(expected.csd_mode, mode);
    assert.deepEqual(calls, [undefined, undefined, 'approved'].map(token =>
      ['fixture', preset, expected, token, 'compatible']));
    assert.deepEqual(refreshes, [['fixture', undefined], ['fixture', 'approved']]);
  }
});

test('custom affix master switch, per-rule enabled flag, and font scale switch resolve independently', () => {
  const { fontScaleEnabled, rawCustomAffixRules } = bundle;
  const ppo = {
    enable_custom_affix_rules: true,
    custom_affix_rules: [
      { keyword: '最大生命', enabled: true },
      { keyword: '移动速度', enabled: false },
    ],
  };
  assert.equal(rawCustomAffixRules(ppo).length, 2);
  const partial = patchBundleOptions(ppo, 'custom');
  assert.equal(partial.enable_custom_affix_rules, true);
  assert.deepEqual(partial.custom_affix_rules.map(r => r.keyword), ['最大生命']);

  const paused = patchBundleOptions({ ...ppo, enable_custom_affix_rules: false }, 'custom');
  assert.equal(paused.enable_custom_affix_rules, false);
  assert.deepEqual(paused.custom_affix_rules, []);
  assert.equal(rawCustomAffixRules({ ...ppo, enable_custom_affix_rules: false }).length, 2);

  // Font scale independent switch preserves backwards compatibility
  assert.equal(fontScaleEnabled({}, { ui_scale: 1, tooltip_scale: 1, quad_stash_scale: 1, line_spacing: 1.2 }), false);
  assert.equal(fontScaleEnabled({}, { ui_scale: 1.2, tooltip_scale: 1, quad_stash_scale: 1, line_spacing: 1.2 }), true);
  assert.equal(fontScaleEnabled({ enable_font_scale: false }, { ui_scale: 1.25 }), false);
  assert.equal(fontScaleEnabled({}, { scale_enabled: false, ui_scale: 1.25 }), false);
  assert.equal(fontScaleEnabled({ enable_font_scale: true }, { ui_scale: 1 }), true);
});

test('one-click center exposes all 25 independent functional switches and toggles gear affix dyeing directly', () => {
  const patches = [];
  const config = {
    realm: 'cn',
    price_patch_options: { include_gear_t1_t3: true, apply_functional_patch: true },
    custom_font: { ui_scale: 1, tooltip_scale: 1, quad_stash_scale: 1, line_spacing: 1.2 },
  };
  const modules = {
    'preact/jsx-runtime': runtime,
    'preact/hooks': { useEffect() {}, useRef: current => ({ current }), useState: v => [v, () => {}] },
    '../api/tauri': { patchGameDir: () => 'fixture', FILTER_PRESETS_DEFAULT: [], FILTER_THEMES_DEFAULT: [], api: {} },
    '../state/appStore': {
      useAppStore: () => ({
        config,
        patchConfig: async (p) => { patches.push(p); },
        pushToast() {},
        setActiveNav() {},
        setWorkshopTab() {},
      }),
    },
    '../state/hotkeys': { shortcut() {}, hotkeyStatus: () => ({}) },
    '../components/PatchConfirmation': { usePatchConfirmation: () => ({ runPatch: async () => null }) },
    './workshop/filterAppearance': { useFilterAppearance: () => ({ appearance: {} }) },
    './workshop/patchBundleOptions': bundle,
  };
  const code = readFileSync(new URL('../src/pages/OneClickCenterPage.tsx', import.meta.url), 'utf8');
  const { outputText } = ts.transpileModule(code, { fileName: 'OneClickCenterPage.tsx', compilerOptions: {
    module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022, jsx: ts.JsxEmit.ReactJSX, jsxImportSource: 'preact',
  } });
  const page = {};
  new Function('exports', 'require', outputText)(page, name => modules[name] ?? {});

  const switches = [];
  const tabs = [];
  function walk(node) {
    if (!node) return;
    if (Array.isArray(node)) return node.forEach(walk);
    if (node.type === 'button' && node.props?.role === 'switch' && String(node.props?.class || '').includes('feature-pill')) {
      switches.push(node);
    }
    if (node.type === 'button' && node.props?.role === 'tab') {
      tabs.push(node);
    }
    walk(node.props?.children);
  }
  walk(page.OneClickCenterPage());
  assert.equal(switches.length, 25);
  const gearSwitch = switches.find(n => JSON.stringify(n.props.children).includes('装备词缀染色'));
  assert.ok(gearSwitch, 'missing independent switch for 装备词缀染色');
  assert.equal(gearSwitch.props['aria-checked'], true);
  gearSwitch.props.onClick();

  const catTab = tabs.find(n => JSON.stringify(n.props.children).includes('分类染色'));
  const tierTab = tabs.find(n => JSON.stringify(n.props.children).includes('T级染色'));
  assert.ok(catTab && tierTab, 'missing 分类染色 / T级染色 switcher in OneClickCenterPage');
  assert.equal(tierTab.props['aria-selected'], true);
  assert.equal(catTab.props['aria-selected'], false);
  catTab.props.onClick();

  assert.deepEqual(patches, [
    { price_patch_options: { include_gear_t1_t3: false } },
    { price_patch_options: { gear_color_scheme: 'category' } },
  ]);

  assert.equal(patchBundleOptions({}, 'custom').gear_color_scheme, 'tier');
  assert.equal(patchBundleOptions({ gear_color_scheme: 'category' }, 'custom').gear_color_scheme, 'category');
  assert.equal(patchBundleOptions({ csd_config: { gear_color_scheme: 'category' } }, 'custom').gear_color_scheme, 'category');
});
