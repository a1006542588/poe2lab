// Offline: node --test tests/trade_overlay.test.mjs
import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import ts from 'typescript';

const read = path => readFileSync(new URL(path, import.meta.url), 'utf8');
const stats = JSON.parse(read('../src-tauri/resources/trade2_stats_map.json'));
const catalog = JSON.parse(read('../src-tauri/src/market_client/categories.json'));
const modules = {
  '../../crates/poe2lab_engines/src/affix_colors.json': JSON.parse(read('../crates/poe2lab_engines/src/affix_colors.json')),
  '../../crates/poe2lab_engines/src/affix_tiers.json': JSON.parse(read('../crates/poe2lab_engines/src/affix_tiers.json')),
  '../../src-tauri/src/market_client/categories.json': catalog,
  '../styles/market_overlay.css': {}, '../styles/price_popup.css': {}, './PriceAiDialog': {},
  './marketPatterns': {}, './MarketPatternMenu': { useLocalMatches: () => ({}) },
  '../state/realmMarket': { useRealmMarket: () => ({}), marketInfo: () => '', hasRates: () => false },
};
function load(file, expose = '', mocks = {}) {
  const source = read(`../src/overlays/${file}`) + (expose ? `\nexport {${expose}};` : '');
  const { outputText } = ts.transpileModule(source, {
    fileName: file, compilerOptions: {
      module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022,
      jsx: ts.JsxEmit.ReactJSX, jsxImportSource: 'preact', esModuleInterop: true,
    },
  });
  const exports = {};
  const deps = { 'preact/hooks': {}, 'preact/jsx-runtime': {}, '../api/tauri': {}, ...modules, ...mocks };
  new Function('exports', 'require', 'window', 'localStorage', 'navigator', 'Date', outputText)(exports, name => {
    assert.ok(Object.hasOwn(deps, name), `Unexpected dependency: ${name}`);
    return deps[name];
  }, mocks.window, mocks.localStorage, mocks.navigator, mocks.Date ?? Date);
  return exports;
}
const tints = modules['./modTints'] = load('modTints.ts');
const trade = modules['./tradeCategories'] = load('tradeCategories.ts');
modules['../state/hotkeys'] = load('../state/hotkeys.ts');
modules['../pages/assistant/farmDisplay'] = load('../pages/assistant/farmDisplay.ts');
modules['../pages/assistant/farmDraft'] = load('../pages/assistant/farmDraft.ts');
modules['./FarmQuick'] = load('FarmQuick.tsx');
modules['./tradeTravel'] = load('tradeTravel.ts');
const market = load('MarketOverlay.tsx', 'tabFromClipboard,tabFromItem,tabFromSnapshot,buildSearchParams,QUICK_PSEUDOS');
const popup = load('PricePopupOverlay.tsx', 'buildUnifiedMods,popupSearchParams,selectedMods');
const compact = value => JSON.parse(JSON.stringify(value));

test('trade samples expire across previews and pins, independently of primary and custom prices', () => {
  const { pruneSamples, quoteInfo } = load('../state/realmMarket.ts', 'pruneSamples');
  const sample = { realm: 'cn', league: 'A', price_source: 'trade2_sample', sampled_at: 200, sample_count: 3 };
  const manual = { price_source: 'custom_item' };
  const live = { price_source: 'cn_live' };
  const items = [sample, manual, live, { ...sample, realm: 'global' }, { ...sample, league: 'B' },
    { ...sample, sample_count: 2 }, { ...sample, sampled_at: 3000 }];
  const m = { realm: 'cn', league: 'A', items, ticker_items: items, watchlist_items: items };
  const active = pruneSamples(m, 1999999);
  assert.deepEqual(active.items, [sample, manual, live]);
  assert.match(quoteInfo(active.items[0]), /3 个卖家 \*/);
  const expired = pruneSamples(active, 2000000);
  for (const key of ['items','ticker_items','watchlist_items']) assert.deepEqual(expired[key], [manual, live]);
  assert.equal(expired.item_count, 2);
});

function mod(stat_id, roll_val, clean = '抗性', kind = stat_id?.split('.')[0] || 'explicit') {
  return { stat_id, roll_val, clean, display_cn: clean, kind, value_grade: 'A' };
}
function item(category, patch = {}) {
  return {
    ok: true, trade2_category: category, rarity: '稀有', ilvl: 83, quality: 21, corrupted: true,
    name_en: 'Name', name_cn: '名字', base_type_cn: '底材', base_type_en: 'Base',
    tablet_canonical_cn: '碑牌', tablet_canonical_en: 'Tablet', tablet_uses: 8,
    sockets: 3, gem_level: 19, area_level: 79, waystone_tier: 15,
    waystone_stats: { iir: 40, drop_chance: 100, packsize: 20, rare_monsters: 30 },
    local_stats: { armour: 190, evasion: 260, block: 26, energy_shield: 300, total_dps: 400, spirit: 50 },
    implicits: [], explicits: [], enchants: [], fractured: [], ...patch,
  };
}

test('mod tints use the actual source before a prefix/suffix and leave unknown and pseudo rows alone', () => {
  const color = (...parts) => tints.MOD_TINTS[tints.modSection(...parts)]?.['--mod-tint'];
  assert.equal(color('explicit', 'prefix'), '#8BC4FF');
  assert.equal(color('explicit', 'suffix'), '#87E6A2');
  for (const [kind, expected] of Object.entries({
    crafted: '#8FE9FF', fractured: '#FFD068', desecrated: '#DBA1FF', corrupted: '#FF8388',
    rune: '#55DECF', augment: '#55DECF', implicit: 'var(--mod-implicit)', enchant: 'var(--mod-enchant)',
  })) {
    for (const side of [null, 'prefix', 'suffix']) assert.equal(color(kind, side), expected);
  }
  assert.equal(color('explicit', null), undefined);
  assert.equal(color('unknown', 'prefix'), undefined);
  assert.equal(color('pseudo', 'suffix'), undefined);
  assert.equal(color('explicit', 'prefix', 'unrecognized'), '#8BC4FF');
});

test('tier colors require an actual positive integer on a physical modifier, independent of source and grade', () => {
  assert.deepEqual([1, 2, 3, 4, 5, 12].map(tints.tierColor),
    ['#FFD45C', '#D7A1FF', '#68DEFF', '#92E6A7', '#C1C9DA', '#C1C9DA']);
  const line = { kind: 'fractured', affix: 'suffix', value_grade: 'S', cn: '[T1] +35% 火焰抗性' };
  assert.deepEqual(trade.modDisplay({ ...line, tier: 6 }), {
    source: '破裂后', tier: 'T6', style: { '--mod-tint': '#FFD068', '--mod-tier': '#C1C9DA' },
  });
  for (const tier of [null, undefined, false, 0, -1, 1.5, Infinity, NaN, '1', 'T1', Number.MAX_SAFE_INTEGER + 1]) {
    assert.equal(tints.tierColor(tier), undefined);
    assert.deepEqual(trade.modDisplay({ ...line, tier }), {
      source: '破裂后', tier: '', style: { '--mod-tint': '#FFD068' },
    });
  }
  for (const kind of ['pseudo', 'unknown', 'unrecognized', undefined]) {
    const view = trade.modDisplay({ ...line, kind, tier: 1 });
    assert.equal(view.tier, '');
    assert.equal(view.style?.['--mod-tier'], undefined);
  }
  assert.deepEqual(trade.modDisplay({ kind: 'explicit', tier: 3 }), {
    source: '显', tier: 'T3', style: { '--mod-tier': '#68DEFF' },
  });
});

test('per-line corruption survives paste and handoff without changing implicit or enchant search filters', () => {
  const p = item('armour.shield', {
    implicits: [{ ...mod('implicit.stat_275498888', 20), display_source: 'corrupted' }],
    enchants: [{ ...mod('enchant.stat_3791899485', 20), display_source: 'corrupted' }],
    explicits: [{ ...mod('explicit.stat_1050105434', 20), affix: 'prefix', tier: 4 }],
  });
  const mods = popup.buildUnifiedMods(p);
  assert.deepEqual(mods.map(m => m.section), ['corrupted', 'corrupted', 'prefix']);
  assert.deepEqual(mods.map(trade.modBadge), ['腐化', '腐化', '前T4']);
  const states = Object.fromEntries(mods.map(m => [m.uid, { selected: true, min: '17', max: '' }]));
  const opts = { ...trade.itemDefaults(p), realm: 'cn', status: 'securable', currency: '' };
  const data = { ...trade.itemFilters(p, opts), mods: popup.selectedMods(mods, states) };
  const implicit = { id: 'implicit.stat_275498888', min: 17 };
  const enchant = { id: 'enchant.stat_3791899485', min: 17 };
  const explicit = { id: 'explicit.stat_1050105434', min: 17 };
  assert.deepEqual(compact(popup.popupSearchParams(p, mods, states, opts)).stat_groups[0].filters, [implicit, enchant, explicit]);
  for (const [tab, expected] of [
    [market.tabFromClipboard(p, 'cn'), [enchant, implicit, explicit]],
    [market.tabFromItem(compact(data), 'cn'), [implicit, enchant, explicit]],
  ]) {
    assert.deepEqual(tab.groups[0].rows.map(r => tints.modSection(r.t, r.affix, r.display_source)), ['corrupted', 'corrupted', 'prefix']);
    assert.deepEqual(tab.groups[0].rows.map(r => r.tier), [undefined, undefined, 4]);
    assert.deepEqual(compact(market.buildSearchParams(tab, 'cn')).stat_groups[0].filters, expected);
  }
});

test('Ctrl+D, direct paste and handoff agree on active attributes in both realms for every item class', () => {
  for (const [category] of catalog.categories) for (const realm of ['cn', 'global']) {
    const p = item(category);
    const opts = { ...trade.itemDefaults(p), realm, currency: '', status: realm === 'cn' ? 'securable' : 'available' };
    const params = compact(popup.popupSearchParams(p, [], {}, opts));
    const paste = market.tabFromClipboard(p, realm);
    const handoff = market.tabFromItem({ ...trade.itemFilters(p, opts), mods: [] }, realm);
    for (const tab of [paste, handoff]) {
      const { sort, ...sent } = compact(market.buildSearchParams(tab, realm));
      assert.deepEqual(sent, params, `${category} / ${realm}`);
    }
    if (category === 'map.tablet') {
      assert.equal(params.item_type, realm === 'cn' ? '碑牌' : 'Tablet');
      assert.deepEqual(params.stat_groups[0].filters, [{ id: trade.TABLET_USES, min: 8 }]);
    } else {
      assert.notEqual(params.item_type, realm === 'cn' ? '碑牌' : 'Tablet');
      assert.deepEqual(params.stat_groups, []);
    }
  }
});

test('edited unique name, currency and trade status survive handoff without hidden cross-class ranges', () => {
  const p = item('accessory.belt', { rarity: '传奇' });
  const opts = {
    ...trade.itemDefaults(p), realm: 'global', status: 'any', currency: 'divine', useQuality: true, qualityMin: '23',
    useDps: true, useSpirit: true, useEs: true, extra: { map_tier_min: '15', tablet_uses: '7', ar_min: '9' },
  };
  const data = trade.itemFilters(p, opts);
  assert.deepEqual(data.extra, { quality_min: '23' });
  const tab = market.tabFromItem({ ...data, mods: [] }, 'global');
  assert.equal(tab.itemQuery, '名字');
  const params = compact(market.buildSearchParams(tab, 'global'));
  assert.equal(params.status, 'any');
  assert.equal(params.price_currency, 'divine');
  assert.equal(params.item_name, 'Name');
  assert.equal(params.item_type, 'Base');
  assert.equal(params.quality_min, 23);
  assert.equal(trade.itemFilters(p, { ...opts, rarityFilter: 'rare' }).item_name, '');
  assert.deepEqual(trade.itemCriteria(item('unrecognized')).extra, {});
  assert.deepEqual(trade.itemCriteria(item('armour.shield', { local_stats: undefined })).extra, { rune_sockets_min: '3' });
});

test('Expedition Tablet: toggling exact type keeps the screenshot filters across search and handoff', () => {
  const p = item('map.tablet', {
    name_cn: '巨岩 计划', base_type_cn: '先祖秘藏石板', tablet_canonical_cn: '探险碑牌',
    tablet_canonical_en: 'Expedition Tablet', tablet_uses: 10, corrupted: false,
    explicits: [mod('explicit.stat_779964546', 35, '双倍怪'), mod('explicit.stat_1083387327', 20, '日志')],
  });
  const mods = popup.buildUnifiedMods(p);
  const states = Object.fromEntries(mods.map(m => [m.uid, {
    selected: true, min: trade.scaleModMin(m.roll_val, 0.85), max: '',
  }]));
  for (const realm of ['cn', 'global']) for (const useBase of [false, true]) {
    const opts = { ...trade.itemDefaults(p), realm, useBase, status: 'securable', currency: '' };
    const params = compact(popup.popupSearchParams(p, mods, states, opts));
    const tab = market.tabFromItem({ ...trade.itemFilters(p, opts), mods: popup.selectedMods(mods, states) }, realm);
    const { sort, ...sent } = compact(market.buildSearchParams(tab, realm));
    assert.equal(params.item_name, undefined);
    assert.equal(params.item_type, useBase ? (realm === 'global' ? 'Expedition Tablet' : '探险碑牌') : undefined);
    assert.equal(params.category, useBase ? undefined : 'map.tablet');
    for (const q of [params, sent]) {
      assert.equal(q.status, 'securable');
      assert.equal(q.rarity, 'rare');
      assert.deepEqual(Object.fromEntries(q.stat_groups[0].filters.map(f => [f.id, f.min])), {
        'explicit.stat_779964546': 29, 'explicit.stat_1083387327': 17, [trade.TABLET_USES]: 10,
      });
    }
    assert.equal(sent.item_type, params.item_type);
    assert.equal(sent.category, params.category);
  }
});

test('same-text ring modifiers retain their source sections; ambiguous copies remain visible only', () => {
  const p = item('accessory.ring', { explicits: [
    { ...mod('crafted.stat_3917489142', 15, '稀有度'), affix: 'suffix' },
    { ...mod('explicit.stat_3917489142', 16, '稀有度'), affix: 'prefix' },
    mod(null, 16, '稀有度', 'unknown'), mod(null, 16, '稀有度', 'unknown'),
  ] });
  const lines = popup.buildUnifiedMods(p);
  assert.equal(lines.length, 4);
  assert.equal(lines[0].section, 'crafted');
  assert.equal(trade.modBadge(lines[0]), '工艺后');
  assert.equal(lines[1].section, 'prefix');
  assert.ok(lines.slice(2).every(m => !m.stat_id && trade.modBadge(m) === '待辨'));
  assert.deepEqual([...trade.defaultStatIds(p)], ['crafted.stat_3917489142', 'explicit.stat_3917489142']);
});

test('total resistance uses only exact matched IDs, accounting for dual, all, negative and duplicate lines', () => {
  const frac = mod('fractured.stat_3372524247', 23, '火焰抗性 +23%');
  const p = item('armour.shield', { fractured: [frac], explicits: [
    frac, mod('implicit.stat_2915988346', 10), mod('explicit.stat_2901986750', 12),
    mod('crafted.stat_4220027924', -8), mod('desecrated.stat_3465022881', 11),
    mod('rune.stat_1671376347', 8, '闪电抗性', 'augment'),
    mod('explicit.stat_4095671657', 20, '火焰抗性上限'), mod(null, 60, '召唤物所有元素抗性'),
    mod('pseudo.pseudo_count_elemental_resistances', 1000, '所有元素抗性'),
    mod('explicit.stat_3372524247', 100, '火焰抗性', 'implicit'),
  ] });
  const mods = popup.buildUnifiedMods(p);
  assert.equal(mods.filter(m => m.kind === 'fractured').length, 1);
  assert.equal(mods.find(m => m.isPseudo)?.roll_val, 23 + 2 * 10 + 3 * 12 - 8 + 11 + 8);
  assert.equal(mods.filter(m => !m.stat_id).length, 3);
  assert.equal(mods.find(m => m.isPseudo)?.stat_id, trade.TOTAL_ELEMENTAL_RES);
  assert.ok(!trade.defaultStatIds(p).has(trade.TOTAL_ELEMENTAL_RES));
  for (const category of ['map.waystone', 'map.tablet', 'map.barya', 'flask', 'gem.activegem', 'currency']) {
    assert.ok(!popup.buildUnifiedMods({ ...p, trade2_category: category }).some(m => m.isPseudo));
  }
});

test('paste keeps selectable matched rows and option IDs, without adding numeric limits to option filters', () => {
  const affinity = { ...mod('explicit.stat_1867001943|1', 10), affinity: {} };
  const p = item('jewel', { rarity: '传奇', explicits: [affinity, mod('explicit.stat_3372524247', 20), mod(null, 3)] });
  const tab = market.tabFromClipboard(p, 'cn');
  assert.equal(tab.groups[0].rows.length, 2);
  assert.equal(tab.groups[0].rows[1].disabled, true);
  tab.groups[0].rows[0].min = '8';
  assert.deepEqual(compact(market.buildSearchParams(tab, 'cn')).stat_groups[0].filters, [{ id: affinity.stat_id }]);
  const mods = popup.buildUnifiedMods(p);
  const states = { [mods.find(m => m.affinity).uid]: { selected: true, min: '8', max: '9' } };
  assert.equal(popup.selectedMods(mods, states)[0].min, '');
  for (const v of [-12, -0.3, 0.3, 7.2, 10]) {
    assert.ok(Number(trade.scaleModMin(v, 0.85)) <= v);
    assert.equal(trade.scaleModMin(v, 1), String(v));
  }
  assert.equal(trade.scaleModMin(Infinity, 1), '');
  assert.equal(trade.scaleModMin(1, 0.85, true), '');
});

test('listing class, saved queries and manual stat IDs stay scoped; every shipped Trade2 ID remains available', () => {
  assert.deepEqual(stats.filter(s => !trade.allowsStat('', s.id)), []);
  for (const pseudo of market.QUICK_PSEUDOS) assert.ok(stats.some(s => s.id === pseudo.id));
  const props = ['物DPS 400', '护甲 125', '格挡 20%', '精魂 33', '群规模 25%'];
  const info = trade.listingInfo({ trade2_category: 'armour.shield', props, mod_details: [mod('crafted.stat_3372524247', 12)] }, 'weapon.bow');
  assert.deepEqual(info.props, ['护甲 125', '格挡 20%']);
  assert.equal(info.mods[0].kind, 'crafted');
  assert.equal(trade.modBadge({ kind: 'explicit', tier: 3, affix: 'suffix' }), '后T3');
  assert.equal(trade.modBadge({ kind: 'crafted', tier: null }), '工艺');
  assert.equal(trade.modBadge({ kind: 'desecrated', tier: 2 }), '亵渎T2');
  assert.equal(trade.modBadge({ kind: 'augment' }), '符文');
  assert.ok(!trade.allowsStat('flask', 'pseudo.pseudo_number_of_empty_prefix_mods'));
  assert.ok(!trade.allowsStat('weapon.bow', 'explicit.stat_1867001943|1'));
  const currency = trade.listingInfo({ trade2_category: 'currency', props, mod_details: info.mods });
  assert.deepEqual(currency.props, []);
  assert.deepEqual(currency.mods, []);
  const old = market.tabFromClipboard(item('map.tablet'), 'cn');
  old.category = 'weapon.bow';
  old.sort = 'es_desc';
  old.result = { query_id: 'stale' };
  const restored = market.tabFromSnapshot(old, '弓', 'test', 'global');
  assert.equal(restored.result, null);
  assert.equal(restored.status, 'available');
  assert.equal(restored.sort, 'price_asc');
  assert.deepEqual(restored.groups[0].rows, []);
  assert.deepEqual(market.buildSearchParams(old, 'cn').stat_groups, []);
});

test('numeric option templates keep numeric bounds and weights; categorical options never gain a range', () => {
  for (const entry of stats.filter(s => s.id.includes('|'))) {
    assert.equal(trade.optionOnlyStat(entry.id), !entry.en.includes('#'), entry.id);
  }
  const id = 'explicit.stat_448592698|12';
  const p = item('weapon.wand', { explicits: [mod(id, 3)] });
  const mods = popup.buildUnifiedMods(p);
  const states = { [mods[0].uid]: { selected: true, min: '3', max: '5' } };
  const opts = { ...trade.itemDefaults(p), realm: 'global', status: 'any', currency: '' };
  const direct = popup.popupSearchParams(p, mods, states, opts);
  assert.deepEqual(direct.stat_groups[0].filters, [{ id, min: 3, max: 5 }]);
  const tab = market.tabFromItem({ ...trade.itemFilters(p, opts), mods: popup.selectedMods(mods, states) }, 'global');
  Object.assign(tab.groups[0], { type: 'weight2', min: '1.5', max: 'Infinity' });
  tab.groups[0].rows[0].weight = '-0.25';
  assert.deepEqual(compact(market.buildSearchParams(tab, 'global').stat_groups), [
    { type: 'weight2', min: 1.5, filters: [{ id, min: 3, max: 5, weight: -0.25 }] },
  ]);
  for (const value of [null, '', ' ', 'NaN', Infinity, {}, []]) assert.equal(trade.numericBound(value), undefined);
  assert.equal(trade.numericBound('0'), 0);
});

// Run actual handlers with a tiny in-memory hook/JSX harness: no browser,
// clipboard, Tauri window, timers, model, or network access.
function harness(api, globals = {}) {
  const slots = [], pending = [], timers = new Map(), events = new Map();
  let index, timer = 0;
  const apply = (x, prev) => typeof x === 'function' ? x(prev) : x;
  function useState(initial) {
    const i = index++;
    if (!(i in slots)) slots[i] = apply(initial);
    return [slots[i], v => { slots[i] = apply(v, slots[i]); }];
  }
  function effect(fn, deps) {
    const i = index++;
    if (!slots[i] || deps.some((d, j) => d !== slots[i].deps[j])) {
      pending.push(() => {
        slots[i]?.cleanup?.();
        slots[i] = { deps, cleanup: fn() };
      });
    }
  }
  const jsx = (type, props) => ({ type, props });
  const mocks = {
    'preact/jsx-runtime': { jsx, jsxs: jsx },
    'preact/hooks': { useState, useRef: x => useState(() => ({ current: x }))[0], useMemo: fn => fn(),
      useLayoutEffect: effect, useEffect: effect },
    '../api/tauri': { api, listenEvent: async (key, fn) => { events.set(key, fn); return () => events.delete(key); } },
    localStorage: { getItem: () => null, setItem() {} },
    window: {
      addEventListener(key, fn) { events.set(key, fn); },
      removeEventListener(key) { events.delete(key); },
      setTimeout(fn) { timers.set(++timer, fn); return timer; },
      clearTimeout(id) { timers.delete(id); },
    },
    ...globals,
  };
  mocks['./tradeTravel'] = load('tradeTravel.ts', '', mocks);
  function render(component, props) {
    index = 0;
    const nodes = [];
    function visit(tree) {
      if (Array.isArray(tree)) tree.forEach(visit);
      else if (tree?.props) { nodes.push(tree.props); visit(tree.props.children); }
    }
    visit(component(props));
    pending.splice(0).forEach(fn => fn());
    return cls => nodes.filter(p => p.class?.split(' ').includes(cls));
  }
  return { mocks, render, events, tick: () => { for (const fn of [...timers.values()]) fn(); timers.clear(); } };
}
const flush = () => new Promise(resolve => setImmediate(resolve));

// Exercise both real entry points, including their search/realm lifecycles.
// Reuse listing and travel IDs across searches to catch stale confirmations.
async function travelView(entry, reply = () => ({ ok: true })) {
  const price = entry === 'Ctrl+D';
  const calls = [], copies = [], portals = [];
  let now = Date.now(), query = 0;
  const h = harness({
    getLastPriceCheck: async () => null,
    parseClipboardItem: async () => item('armour.shield'),
    executeMarketSearch: async ({ realm, query_id, fetch_ids }) => fetch_ids ? ({
      ok: true, realm, league: 'League', query_id, warning: '分页提示',
      listings: fetch_ids.map(id => ({ id, is_instant: true, travel_id: 'handle-C', travel_ready: true })),
    }) : ({
      ok: true, realm, league: 'League', query_id: `query-${++query}`, total: 11,
      result_ids: ['direct', 'verify', 'legacy', 'normal', ...Array.from({ length: 6 }, (_, i) => `sold-${i}`), 'next-page'],
      listings: [
        { id: 'direct', is_instant: true, travel_id: 'handle-A', travel_ready: true, whisper: 'no auto-copy' },
        { id: 'verify', is_instant: true, travel_id: 'handle-B', travel_ready: false },
        { id: 'legacy', is_instant: true, fee: 123, whisper: 'not a whisper sale' },
        { id: 'normal', is_instant: false, whisper: '@seller Buy shield' },
      ],
    }),
    trade2TeleportHideout: async (...args) => { calls.push(args); return reply(...args); },
    openMarketPortal: async (realm, result, external) => portals.push([realm, result.query_id, external]),
  }, {
    navigator: { clipboard: { writeText: async text => copies.push(text) } },
    Date: class extends Date { static now() { return now; } },
  });
  const component = price
    ? load('PricePopupOverlay.tsx', 'PricePopup', h.mocks).PricePopup
    : load('MarketOverlay.tsx', 'MarketSearch', h.mocks).MarketSearch;
  const render = () => h.render(component, price ? { configuredRealm: 'cn' } : { config: { realm: 'cn' } });
  const buttons = () => render()(price ? 'buy-btn' : 'mkt-act-primary');
  const search = () => price
    ? render()('hud-btn-gold').at(-1).onClick()
    : render()('mkt-input-hero')[0].onKeyDown({ key: 'Enter' });
  if (price) {
    render();
    h.events.get('price-check-request')({ request_id: 1, raw_text: 'shield' });
  } else search();
  await flush();
  assert.equal(buttons().length, 4);
  if (price) assert.equal(render()('listing-row')[0].onClick, undefined, 'only the explicit button should travel');
  return {
    buttons, calls, copies, portals, search,
    loadMore: () => render()('mkt-btn-loadmore')[0].onClick(),
    toast: () => render()(price ? 'hud-toast' : 'mkt-toast')[0]?.children,
    advance: (ms = 1000) => { now += ms; },
    switchRealm() {
      render()(price ? 'hud-tag' : 'mkt-realm-pill')[0].onClick();
      if (!price) search(); // Ctrl+D automatically searches again after a realm change.
    },
  };
}

test('Alt+S: loading more rows retains the first listing’s pending travel confirmation', async () => {
  const v = await travelView('Alt+S', (_realm, _id, confirmed) => confirmed
    ? { ok: true, message: '请求已发送' } : { ok: false, confirm: true });
  v.buttons()[0].onClick();
  await flush();
  assert.match(v.buttons()[0].children, /确认/);
  v.loadMore();
  await flush();
  assert.equal(v.buttons().length, 5);
  v.advance();
  const rows = v.buttons();
  assert.match(rows[0].children, /确认/);
  assert.doesNotMatch(rows[4].children, /确认/);
  assert.deepEqual(v.calls, [['cn', 'handle-A', false]]);
  rows[0].onClick();
  await flush();
  assert.deepEqual(v.calls, [['cn', 'handle-A', false], ['cn', 'handle-A', true]]);
  assert.match(v.toast(), /请求已发送/);
});

for (const entry of ['Alt+S', 'Ctrl+D']) {
  test(`${entry}: a missing travel handle opens the matching portal; only a whisper sale copies`, async () => {
    const v = await travelView(entry);
    assert.match(v.buttons()[2].children, /官盘/);
    v.buttons()[2].onClick();
    await flush();
    assert.deepEqual(v.portals, [['cn', 'query-1', false]]);
    assert.deepEqual(v.copies, []);
    v.buttons()[3].onClick();
    await flush();
    assert.deepEqual(v.copies, ['@seller Buy shield']);
    assert.deepEqual(v.calls, []);
  });

  test(`${entry}: direct travel is single-flight and rejects failed requests without copying`, async () => {
    const pending = Promise.withResolvers();
    const v = await travelView(entry, () => pending.promise);
    const click = v.buttons()[0].onClick;
    click(); click(); // before the disabled button has rendered
    v.advance();
    click(); // still pending even after the double-click guard interval
    assert.equal(v.buttons()[0].disabled, true);
    assert.deepEqual(v.calls, [['cn', 'handle-A', false]]);
    pending.resolve({ ok: false, error: '挂单已下架' });
    await flush();
    assert.match(v.toast(), /下架/);
    assert.deepEqual(v.copies, []);
    assert.deepEqual(v.portals, []);
    assert.equal(v.calls.length, 1);
  });

  test(`${entry}: verification requires an explicit, delayed second click for that listing`, async () => {
    const v = await travelView(entry, (_realm, _id, confirmed) => confirmed
      ? { ok: true, message: '请求已发送' } : { ok: false, confirm: true, message: '请确认' });
    assert.match(v.buttons()[1].children, /核验/);
    v.buttons()[1].onClick();
    await flush();
    assert.match(v.buttons()[1].children, /确认/);
    assert.doesNotMatch(v.buttons()[0].children, /确认/);
    v.buttons()[1].onClick(); // trailing click of a double-click
    await flush();
    v.advance();
    assert.deepEqual(v.calls, [['cn', 'handle-B', false]]);
    v.buttons()[1].onClick();
    await flush();
    assert.deepEqual(v.calls, [['cn', 'handle-B', false], ['cn', 'handle-B', true]]);
    assert.match(v.toast(), /请求已发送/);
    assert.doesNotMatch(v.buttons()[1].children, /确认/);
    assert.deepEqual(v.copies, []);
  });

  test(`${entry}: a new search and a realm change each invalidate pending confirmation`, async () => {
    const v = await travelView(entry, () => ({ ok: false, confirm: true, message: '请确认' }));
    for (const reset of [v.search, v.switchRealm]) {
      v.buttons()[1].onClick();
      await flush();
      const oldButton = v.buttons()[1];
      assert.match(oldButton.children, /确认/);
      v.advance();
      reset();
      await flush();
      assert.doesNotMatch(v.buttons()[1].children, /确认/);
      oldButton.onClick();
      await flush();
    }
    v.buttons()[1].onClick();
    await flush();
    assert.deepEqual(v.calls, [
      ['cn', 'handle-B', false], ['cn', 'handle-B', false], ['global', 'handle-B', false],
    ]);
  });

  test(`${entry}: a delayed timer cannot keep an expired confirmation actionable`, async () => {
    const v = await travelView(entry, () => ({ ok: false, confirm: true }));
    v.buttons()[1].onClick();
    await flush();
    const confirm = v.buttons()[1];
    assert.match(confirm.children, /确认/);
    v.advance(21_000); // simulated pause with the rendered button and no timer ticks
    confirm.onClick();
    await flush();
    assert.deepEqual(v.calls, [['cn', 'handle-B', false]]);
    assert.match(v.toast(), /过期/);
  });
}

test('price groups, hover rows, market results and picked filters share tints, retaining grades and bilingual text', async () => {
  const mods = [
    { ...mod('explicit.stat_1050105434', 20, '+20 魔力上限'), affix: 'prefix', tier: 1 },
    { ...mod('explicit.stat_3372524247', 20, '+20% 火焰抗性'), affix: 'suffix', tier: 2 },
    { ...mod('crafted.stat_1940865751', 8, '附加 6 至 10 物理伤害'), affix: 'prefix' },
  ];
  const listing = { id: 'sale', item_card: { corrupted: true, mod_details: mods.map(m => ({ ...m, cn: m.clean, en: 'English' })) } };
  const api = {
    getLastPriceCheck: async () => null,
    parseClipboardItem: async () => item('armour.shield', { explicits: mods }),
    executeMarketSearch: async () => ({ ok: true, listings: [listing] }),
  };
  const tint = node => node.style?.['--mod-tint'];
  const tier = node => node.style?.['--mod-tier'];
  const price = harness(api);
  const { PricePopup } = load('PricePopupOverlay.tsx', 'PricePopup', price.mocks);
  const renderPrice = () => price.render(PricePopup, { configuredRealm: 'cn' });
  renderPrice();
  price.events.get('price-check-request')({ raw_text: 'shield' });
  await flush();
  const rows = renderPrice();
  assert.deepEqual(rows('mod-group').map(tint), ['#8FE9FF', '#8BC4FF', '#87E6A2']);
  assert.deepEqual(rows('mod-group').map(tier), [undefined, undefined, undefined]);
  assert.deepEqual(rows('mod-row').map(tier), [undefined, '#FFD45C', '#D7A1FF']);
  assert.deepEqual(rows('tbadge').map(p => p.children[0]), ['工艺前', '前', '后']);
  assert.deepEqual(rows('mod-tier').map(p => p.children), ['T1', 'T2']);
  assert.ok(rows('tbadge')[1].class.includes('hi'));
  assert.ok(rows('tbadge')[2].class.includes('mid'));
  rows('listing-row')[0].onMouseEnter({ clientX: 50, clientY: 50 });
  const expected = ['#8BC4FF', '#87E6A2', '#8FE9FF'];
  const expectedTiers = ['#FFD45C', '#D7A1FF', undefined];
  assert.deepEqual(renderPrice()('hc-mod-row').map(tint), expected);
  assert.deepEqual(renderPrice()('hc-mod-row').map(tier), expectedTiers);
  assert.deepEqual(renderPrice()('hc-tb').map(p => p.children[1]?.props?.children), ['T1', 'T2', undefined]);

  const search = harness(api);
  const { MarketSearch } = load('MarketOverlay.tsx', 'MarketSearch', search.mocks);
  const renderMarket = () => search.render(MarketSearch, { config: { realm: 'cn' } });
  renderMarket()('mkt-input-hero')[0].onKeyDown({ key: 'Enter' });
  await flush();
  renderMarket()('mkt-seg-btn').find(p => p.children === '中英').onClick();
  const results = renderMarket();
  assert.deepEqual(results('mkt-mod-line').map(tint), expected);
  assert.deepEqual(results('mkt-mod-line').map(tier), expectedTiers);
  assert.deepEqual(results('mod-tier').map(p => p.children), ['T1', 'T2']);
  assert.deepEqual(results('mkt-mod-cn').map(p => p.children), mods.map(m => m.clean));
  assert.equal(results('mkt-mod-en').length, mods.length);
  for (let i = 0; i < mods.length; ++i) renderMarket()('mkt-mod-add')[i].onClick();
  assert.deepEqual(renderMarket()('mkt-stat-label').map(tint), expected);
  assert.deepEqual(renderMarket()('mkt-stat-label').map(tier), expectedTiers);
  assert.deepEqual(renderMarket()('mod-tier').map(p => p.children), ['T1', 'T2', 'T1', 'T2']);
  // Reusing a stat from a different result must not inherit the previous item's tier.
  Object.assign(listing.item_card.mod_details[0], { cn: '+12 魔力上限', tier: 4 });
  renderMarket()('mkt-mod-add')[0].onClick();
  assert.equal(tier(renderMarket()('mkt-stat-label')[0]), '#92E6A7');
  assert.equal(renderMarket()('mkt-stat-txt')[0].children, '+12 魔力上限');
  listing.item_card.mod_details[0].tier = null;
  renderMarket()('mkt-mod-add')[0].onClick();
  assert.equal(tier(renderMarket()('mkt-stat-label')[0]), undefined);
  assert.equal(tint(renderMarket()('mkt-stat-label')[0]), expected[0]);
});

test('a realm override lasts for one lookup; new game captures reset it before parsing and ignore stale results', async () => {
  const delayed = Promise.withResolvers(), oldSearch = Promise.withResolvers();
  const searches = [];
  const h = harness({
    getLastPriceCheck: async () => null,
    parseClipboardItem: txt => txt === 'second' ? delayed.promise : Promise.resolve(item('map.tablet')),
    executeMarketSearch: async p => {
      searches.push([p.realm, p.status, p.item_type]);
      if (searches.length === 2) return oldSearch.promise;
      return { ok: true, listings: [] };
    },
  });
  const { PricePopup } = load('PricePopupOverlay.tsx', 'PricePopup', h.mocks);
  const render = () => h.render(PricePopup, { configuredRealm: 'cn' });
  render();
  const receive = h.events.get('price-check-request');
  const event = { request_id: 1, source: 'hotkey_ctrl_d', raw_text: 'first' };
  receive(event);
  await flush();
  render()('hud-tag')[0].onClick();
  receive(event); // a delivery retry must not reset a temporary override
  assert.equal(render()('hud-tag')[0].children, '国际服');
  receive({ ...event, request_id: 2, raw_text: 'second' });
  assert.equal(render()('hud-tag')[0].children, '腾讯国服');
  assert.equal(render()('item-head').length, 0);
  delayed.resolve(item('map.tablet'));
  await flush();
  oldSearch.resolve({ ok: true, listings: [{ id: 'stale' }] });
  await flush();
  assert.equal(render()('listing-row').length, 0);
  assert.deepEqual(searches, [
    ['cn', 'securable', '碑牌'], ['global', 'available', 'Tablet'], ['cn', 'securable', '碑牌'],
  ]);
});

test('game capture errors use the latest configured realm, while manual paste and pending parses honor a new override', async () => {
  const delayed = Promise.withResolvers(), searches = [];
  const h = harness({
    getLastPriceCheck: async () => null,
    parseClipboardItem: txt => txt === 'pending' ? delayed.promise : Promise.resolve(item('map.tablet')),
    executeMarketSearch: async p => { searches.push(p.realm); return { ok: true, listings: [] }; },
  });
  const { PricePopup } = load('PricePopupOverlay.tsx', 'PricePopup', h.mocks);
  const render = (configuredRealm = 'global') => h.render(PricePopup, { configuredRealm });
  render('cn');
  const receive = h.events.get('price-check-request');
  render(); // the long-lived event listener must not use its initial realm
  render()('hud-tag')[0].onClick();
  assert.equal(render()('hud-tag')[0].children, '腾讯国服');
  receive({ request_id: 1, source: 'hotkey_ctrl_d', raw_text: '', error: '复制失败' });
  assert.equal(render()('hud-tag')[0].children, '国际服');
  assert.equal(render()('trade-msg')[0].children, '复制失败');
  render()('hud-tag')[0].onClick();
  render()('hud-paste-ta')[0].onInput({ target: { value: 'manual' } });
  render()('paste-submit')[0].onClick();
  await flush();
  assert.deepEqual(searches, ['cn']);
  receive({ request_id: 2, source: 'hotkey_ctrl_d', raw_text: 'pending' });
  assert.equal(render()('hud-tag')[0].children, '国际服');
  render()('hud-tag')[0].onClick();
  delayed.resolve(item('map.tablet'));
  await flush();
  assert.deepEqual(searches, ['cn', 'cn']);
});

test('Alt+V opens a draft without trade searches; stale and repeated hotkey deliveries are ignored', async () => {
  const parsed = [], searches = [];
  const h = harness({
    getLastPriceCheck: async () => null, executeMarketSearch: async p => { searches.push(p); },
    parseClipboardItem: async txt => { parsed.push(txt); return item('armour.shield'); },
  });
  const { PricePopup } = load('PricePopupOverlay.tsx', 'PricePopup', h.mocks);
  const render = () => h.render(PricePopup, { configuredRealm: 'global' });
  render();
  const receive = h.events.get('price-check-request');
  receive({ request_id: 2, raw_text: 'new', source: 'farm_preview' });
  receive({ request_id: 2, raw_text: 'new', source: 'farm_preview' });
  receive({ request_id: 1, raw_text: 'old', source: 'hotkey_ctrl_d' });
  await flush();
  assert.equal(render()('item-head').length, 1);
  assert.deepEqual(parsed, ['new']);
  assert.equal(searches.length, 0);
});

test('a capture error clears old results, keeps farm mode on manual paste and ignores retries', async () => {
  const parsed = [], searches = [];
  const old = Promise.withResolvers();
  const h = harness({
    getLastPriceCheck: async () => null,
    executeMarketSearch: p => { searches.push(p); return old.promise; },
    parseClipboardItem: async txt => {
      parsed.push(txt);
      return item('armour.shield', { explicits: [mod('explicit.stat_3372524247', 35)] });
    },
  });
  const { PricePopup } = load('PricePopupOverlay.tsx', 'PricePopup', h.mocks);
  const render = () => h.render(PricePopup, { configuredRealm: 'cn', priceKey: 'Alt+Q', farmKey: 'F10' });
  assert.equal(render()('hud-mode')[0].children, 'Alt+Q');
  const receive = h.events.get('price-check-request');
  receive({ request_id: 1, raw_text: 'first', source: 'hotkey_ctrl_d' });
  await flush();
  assert.equal(render()('item-head').length, 1);
  const failure = { request_id: 2, raw_text: '', source: 'farm_preview', error: '未复制到物品' };
  receive(failure);
  old.resolve({ ok: true, listings: [{ id: 'stale' }] });
  await flush();
  assert.equal(render()('item-head').length, 0);
  assert.equal(render()('listing-row').length, 0);
  assert.equal(render()('trade-msg')[0].children, '未复制到物品');
  assert.equal(render()('hud-mode')[0].children, 'F10');
  assert.equal(render()('paste-submit')[0].children, '预览记账');
  assert.equal(render()('paste-submit')[0].disabled, true);
  render()('hud-paste-ta')[0].onInput({ target: { value: 'manual' } });
  receive(failure);
  receive({ request_id: 1, raw_text: 'late', source: 'hotkey_ctrl_d' });
  assert.equal(render()('hud-paste-ta')[0].value, 'manual');
  render()('paste-submit')[0].onClick();
  await flush();
  assert.equal(render()('item-head').length, 1);
  assert.equal(render()('hud-paste-ta').length, 0);
  render()('mod-chk')[0].onChange({ target: { checked: false } });
  render()('hud-tag')[0].onClick();
  h.tick();
  await flush();
  assert.deepEqual(parsed, ['first', 'manual']);
  assert.equal(searches.length, 1);
});

test('first-window error replay allows a manual price lookup and a newer failure cancels a pending parse', async () => {
  const pending = Promise.withResolvers();
  const searches = [];
  const h = harness({
    getLastPriceCheck: async () => ({ request_id: 1, raw_text: '', source: 'hotkey_ctrl_d', error: '复制失败' }),
    executeMarketSearch: async p => { searches.push(p); return { ok: true, listings: [] }; },
    parseClipboardItem: txt => txt === 'pending' ? pending.promise : Promise.resolve(item('armour.shield')),
  });
  const { PricePopup } = load('PricePopupOverlay.tsx', 'PricePopup', h.mocks);
  const render = () => h.render(PricePopup, { configuredRealm: 'global' });
  render();
  await flush();
  assert.equal(render()('paste-submit')[0].children, '解析并查价');
  render()('hud-paste-ta')[0].onInput({ target: { value: 'shield' } });
  render()('paste-submit')[0].onClick();
  await flush();
  assert.equal(searches.length, 1);
  const receive = h.events.get('price-check-request');
  receive({ request_id: 2, raw_text: 'pending', source: 'hotkey_ctrl_d' });
  receive({ request_id: 3, raw_text: 'ignore on error', source: 'farm_preview', error: '没有新物品' });
  pending.resolve(item('armour.shield'));
  await flush();
  assert.equal(searches.length, 1);
  assert.equal(render()('item-head').length, 0);
  assert.equal(render()('hud-paste-ta')[0].value, '');
  assert.equal(render()('trade-msg')[0].children, '没有新物品');
});

test('loot capture requires confirmation, allows manual edits, blocks double click and changing maps', async () => {
  let id = 'a';
  const commits = [];
  const snap = () => ({ realm: 'global', league: 'L', status: 'live', watching: true, in_map: true,
    active_run: { run_id: id, zone: 'Map', start_time: '12:34' }, recent_runs: [], farm: { scope: 's' } });
  const h = harness({
    getLogSnapshot: async () => snap(),
    farmPreview: async () => ({ token: 'token', quotes: [{ name: 'Orb', quantity: 3, unit_ex: null }] }),
    farmCommit: async (...args) => { commits.push(args); return snap(); },
  });
  const { FarmQuick } = load('FarmQuick.tsx', '', h.mocks);
  const render = () => h.render(FarmQuick, { realm: 'global', text: 'Orb', quick: false });
  assert.equal(render()('farm-confirm').length, 0);
  render()('farm-preview')[0].onClick();
  await flush();
  id = 'b';
  render()('farm-confirm')[0].onClick();
  await flush();
  assert.equal(commits.length, 0);
  render()('farm-preview')[0].onClick();
  await flush();
  render()('farm-unit')[0].onInput({ currentTarget: { value: '4.2' } });
  const confirm = render()('farm-confirm')[0].onClick;
  confirm(); confirm();
  await flush();
  assert.deepEqual(commits, [['s', 'b', 'token', [{ index: 0, quantity: 3, unit_ex: 4.2 }], 0]]);
  assert.equal(render()('farm-confirm').length, 0);
});

test('delayed item/stat suggestions cannot reopen after Enter, category change or tab switching', async () => {
  const itemResult = Promise.withResolvers(), statResult = Promise.withResolvers(), search = Promise.withResolvers();
  const h = harness({
    marketSuggestItems: () => itemResult.promise, marketSuggestStats: () => statResult.promise,
    executeMarketSearch: () => search.promise,
  });
  const { MarketSearch } = load('MarketOverlay.tsx', 'MarketSearch', h.mocks);
  const render = () => h.render(MarketSearch, { config: { realm: 'global' } });
  render()('mkt-input-hero')[0].onInput({ target: { value: 'Bow' } });
  h.tick();
  render()('mkt-input-hero')[0].onKeyDown({ key: 'Enter' });
  itemResult.resolve([{ category: 'weapon.bow', cn: '弓' }]);
  await flush();
  assert.equal(render()('mkt-sug-row').length, 0);
  render()('mkt-select')[0].onChange({ target: { value: 'armour.shield' } });
  search.resolve({ ok: true, listings: [{ id: 'old-bow' }] });
  await flush();
  assert.equal(render()('mkt-card').length, 0);
  render()('mkt-input').find(input => input.placeholder?.includes('搜索添加')).onInput({ target: { value: '格挡' } });
  render()('mkt-tab-act-btn')[0].onClick();
  render();
  statResult.resolve([{ id: 'explicit.stat_3372524247', cn: '火焰抗性' }]);
  await flush();
  render()('mkt-tab-btn')[0].onClick();
  assert.equal(render()('mkt-sug-row').length, 0);
});

test('Ctrl+D drops stale results during debounce and clears old item immediately when parsing fails', async () => {
  const search = Promise.withResolvers();
  const h = harness({
    getLastPriceCheck: async () => null, executeMarketSearch: () => search.promise,
    parseClipboardItem: async txt => {
      if (txt === 'bad') throw new Error('bad input');
      return item('armour.shield', { explicits: [mod('explicit.stat_3372524247', 35)] });
    },
  });
  const { PricePopup } = load('PricePopupOverlay.tsx', 'PricePopup', h.mocks);
  const render = () => h.render(PricePopup, { configuredRealm: 'global' });
  render();
  h.events.get('price-check-request')({ raw_text: 'shield' });
  await flush();
  render()('mod-chk')[0].onChange({ target: { checked: false } });
  search.resolve({ ok: true, listings: [{ id: 'stale' }] });
  await flush();
  assert.equal(render()('listing-row').length, 0);
  h.events.get('price-check-request')({ raw_text: 'bad' });
  assert.equal(render()('item-head').length, 0);
  await flush();
  h.tick();
  assert.equal(render()('trade-msg').length, 1);
  assert.equal(render()('listing-row').length, 0);
});
