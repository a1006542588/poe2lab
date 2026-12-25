import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import { shortcut } from '../state/hotkeys';
import { hasRates, marketInfo, useOverlayConfig, useRealmMarket } from '../state/realmMarket';
import {
  allowsStat, CATEGORIES, defaultStatIds, itemDefaults, itemFilters, itemMods, listingInfo, matchesMod, modDisplay,
  numericBound as num, optionOnlyStat, scaleModMin, TABLET_USES, TOTAL_ELEMENTAL_RES, tradeFeatures,
} from './tradeCategories';
import { MarketPatternMenu, useLocalMatches } from './MarketPatternMenu';
import { marketItemText } from './marketPatterns';
import type { AppConfig, ParsedClipboardItem, Realm } from '../types/ipc';
import '../styles/market_overlay.css';

interface StatRow {
  uid: string;
  id: string;
  cn: string;
  en: string;
  t: string;
  affix?: string | null;
  display_source?: string | null;
  tier?: number | null;
  min: string;
  max: string;
  weight: string;
  disabled: boolean;
}

interface StatGroup {
  id: string;
  type: 'and' | 'not' | 'if' | 'count' | 'weight' | 'weight2';
  min: string;
  max: string;
  disabled: boolean;
  rows: StatRow[];
}

interface SearchTab {
  id: string;
  title: string;
  itemQuery: string;
  selectedItem: { name: string; type: string; cn: string; unique?: boolean } | null;
  imported?: boolean;
  category: string;
  rarity: string;
  status: string;
  sort: string;
  priceCurrency: string;
  priceMin: string;
  priceMax: string;
  indexed: string;
  account: string;
  collapse: boolean;
  saleType: string;
  feeMax: string;
  // Equip / Req / Endgame / Misc
  ilvlMin: string;
  ilvlMax: string;
  qualityMin: string;
  qualityMax: string;
  dpsMin: string;
  pdpsMin: string;
  edpsMin: string;
  esMin: string;
  arMin: string;
  evMin: string;
  blockMin: string;
  spiritMin: string;
  socketsMin: string;
  reqLvlMax: string;
  mapTierMin: string;
  mapTierMax: string;
  mapIirMin: string;
  mapPackMin: string;
  mapRareMin: string;
  mapBonusMin: string;
  gemLvlMin: string;
  gemLvlMax: string;
  gemSocketsMin: string;
  areaMin: string;
  stackMin: string;
  corrupted: string;
  fracturedItem: string;
  desecrated: string;
  sanctified: string;
  mirrored: string;
  groups: StatGroup[];
  // Results state per tab
  loading: boolean;
  loadingMore: boolean;
  error: string;
  result: any;
  listings: any[];
  resultIds: string[];
  dirty?: boolean;
  localPattern: string;
  liveEnabled: boolean;
  liveNewIds: string[];
}

const STAT_GROUP_OPERATORS: Array<{ id: StatGroup['type']; label: string; hint: string }> = [
  { id: 'and', label: '与（全部满足）', hint: '组内已勾选词缀必须全部满足' },
  { id: 'not', label: '非（排除以下）', hint: '排除包含组内任意词缀的物品' },
  { id: 'if', label: '如果（有则须达标）', hint: '物品若含该词缀则须满足数值区间' },
  { id: 'count', label: '数量（至少/至多满足）', hint: '满足指定条数区间（例：3选2抗性）' },
  { id: 'weight', label: '加权求和（越界淘汰）', hint: '总分=Σ(数值×权重)，单条越界淘汰' },
  { id: 'weight2', label: '加权求和 v2（越界记0）', hint: '总分=Σ(数值×权重)，单条越界记0分' },
];

const QUICK_PSEUDOS: Array<{ key: string; label: string; id: string; cn: string; en: string; min: string }> = [
  { key: 'ep', label: '+空前缀', id: 'pseudo.pseudo_number_of_empty_prefix_mods', cn: '# 个空前缀位', en: '# Empty Prefix Modifiers', min: '1' },
  { key: 'es', label: '+空后缀', id: 'pseudo.pseudo_number_of_empty_suffix_mods', cn: '# 个空后缀位', en: '# Empty Suffix Modifiers', min: '1' },
  { key: 'er', label: '+总元素抗', id: TOTAL_ELEMENTAL_RES, cn: '+#% 总元素抗性', en: '+#% total Elemental Resistance', min: '60' },
  { key: 'lf', label: '+总生命', id: 'pseudo.pseudo_total_life', cn: '+# 最大生命值', en: '+# total maximum Life', min: '80' },
  { key: 'tb', label: '+碑牌次数≥10', id: TABLET_USES, cn: '碑牌剩余使用次数 #', en: '# uses remaining (Tablets)', min: '10' },
  { key: 'ws', label: '+6词引路石', id: 'pseudo.pseudo_number_of_affix_mods', cn: '# 条总词缀', en: '# Modifiers', min: '6' },
];

const QUICK_PRESETS: Array<{ label: string; tag: string; patch: Partial<SearchTab> }> = [
  { label: '猎首', tag: 'T0暗金', patch: { title: '猎首', itemQuery: '猎首', selectedItem: { name: 'Headhunter', type: 'Heavy Belt', cn: '猎首 · 重革腰带', unique: true }, rarity: 'unique', category: 'accessory.belt' } },
  { label: '独创腰带', tag: '暗金', patch: { title: '独创', itemQuery: '独创', selectedItem: { name: 'Ingenuity', type: 'Utility Belt', cn: '独创 · 实用腰带', unique: true }, rarity: 'unique', category: 'accessory.belt' } },
  { label: '先祖秘藏石板', tag: '碑牌', patch: { title: '先祖碑牌', itemQuery: '先祖秘藏石板', selectedItem: { name: '', type: 'Expedition Tablet', cn: '先祖秘藏石板' }, category: 'map.tablet', rarity: '' } },
  { label: '裂隙碑牌', tag: '碑牌', patch: { title: '裂隙碑牌', itemQuery: '裂隙碑牌', selectedItem: { name: '', type: 'Breach Tablet', cn: '裂隙碑牌' }, category: 'map.tablet', rarity: '' } },
  { label: '消减预兆', tag: '工艺', patch: { title: '消减预兆', itemQuery: '消减预兆', selectedItem: { name: '', type: 'Omen of Whittling', cn: '消减预兆' }, category: 'currency.omen', rarity: '' } },
  { label: '82+ 双子弓底材', tag: '做装底', patch: { title: '82双子弓', itemQuery: '双子弓', selectedItem: { name: '', type: 'Gemini Bow', cn: '双子弓' }, ilvlMin: '82', rarity: 'nonunique', category: 'weapon.bow' } },
  { label: 'T15 高收益引路石', tag: '刷图', patch: { title: 'T15引路石', itemQuery: '', selectedItem: null, category: 'map.waystone', mapTierMin: '15', mapIirMin: '25', rarity: '' } },
  { label: '神圣石', tag: '通货', patch: { title: '神圣石', itemQuery: '神圣石', selectedItem: { name: '', type: 'Divine Orb', cn: '神圣石' }, category: 'currency', rarity: '' } },
];

// Feature, label, API parameter, minimum/maximum inputs. Share rendering and serialization.
const RANGES = [
  ['ilvl', '物等', 'ilvl', 'ilvlMin', 'ilvlMax'],
  ['quality', '品质%', 'quality', 'qualityMin', 'qualityMax'],
  ['req', '需求等级', 'req_lvl', '', 'reqLvlMax'],
  ['dps', '总秒伤', 'dps', 'dpsMin', ''],
  ['dps', '物理秒伤', 'pdps', 'pdpsMin', ''],
  ['dps', '元素秒伤', 'edps', 'edpsMin', ''],
  ['defence', '护盾值', 'es', 'esMin', ''],
  ['defence', '护甲', 'ar', 'arMin', ''],
  ['defence', '闪避', 'ev', 'evMin', ''],
  ['block', '格挡%', 'block', 'blockMin', ''],
  ['spirit', '精魂', 'spirit', 'spiritMin', ''],
  ['rune_sockets', '符文孔', 'rune_sockets', 'socketsMin', ''],
  ['waystone', '引路阶', 'map_tier', 'mapTierMin', 'mapTierMax'],
  ['waystone', '稀有度%', 'map_iir', 'mapIirMin', ''],
  ['waystone', '怪群%', 'map_packsize', 'mapPackMin', ''],
  ['waystone', '稀有怪%', 'map_rare_monsters', 'mapRareMin', ''],
  ['waystone', '掉图%', 'map_bonus', 'mapBonusMin', ''],
  ['area_level', '区域等级', 'area_level', 'areaMin', ''],
  ['gem_level', '宝石等级', 'gem_level', 'gemLvlMin', 'gemLvlMax'],
  ['gem_sockets', '辅助孔', 'gem_sockets', 'gemSocketsMin', ''],
  ['stack_size', '堆叠数', 'stack_size', 'stackMin', ''],
] as const;

function applyItemRanges(tab: SearchTab, extra: Record<string, string> = {}) {
  const can = tradeFeatures(tab.category);
  for (const [feature, , key, min] of RANGES) {
    const value = Number(extra[key + '_min']);
    if (can(feature) && min && Number.isFinite(value) && value > 0) tab[min] = String(value);
  }
  if (tab.category === 'map.tablet' && Number.isFinite(Number(extra.tablet_uses)) && Number(extra.tablet_uses) > 0 &&
      !tab.groups[0].rows.some(r => r.id === TABLET_USES)) {
    const pseudo = QUICK_PSEUDOS.find((r) => r.id === TABLET_USES)!;
    tab.groups[0].rows.unshift({ ...pseudo, t: 'pseudo', uid: 'tablet_uses', min: String(extra.tablet_uses), max: '', weight: '1', disabled: false });
  }
}

function savedFilters(tab: SearchTab) {
  // Only persist inputs. Result rows, query IDs and live-poll state are realm-specific.
  const { id, title, status, loading, loadingMore, error, result, listings, resultIds, dirty, liveEnabled, liveNewIds, localPattern, ...inputs } = tab;
  return inputs;
}

const LS_BM_KEY = 'poe2lab_mkt_bookmarks_v2';
const LS_HIST_KEY = 'poe2lab_mkt_history_v2';
const LS_BL_KEY = 'poe2lab_mkt_blacklist_v2';

let tabSeq = 1;
let grpSeq = 1;

function makeEmptyGroup(type: StatGroup['type'] = 'and'): StatGroup {
  return { id: `sg_${grpSeq++}`, type, min: '', max: '', disabled: false, rows: [] };
}

function makeEmptyTab(realm: Realm, title?: string): SearchTab {
  const id = `tab_${tabSeq++}`;
  return {
    id,
    title: title || `搜索 #${tabSeq - 1}`,
    itemQuery: '',
    selectedItem: null,
    category: '',
    rarity: '',
    status: realm === 'cn' ? 'securable' : 'available',
    sort: 'price_asc',
    priceCurrency: '',
    priceMin: '',
    priceMax: '',
    indexed: '',
    account: '',
    collapse: false,
    saleType: '',
    feeMax: '',
    ilvlMin: '',
    ilvlMax: '',
    qualityMin: '',
    qualityMax: '',
    dpsMin: '',
    pdpsMin: '',
    edpsMin: '',
    esMin: '',
    arMin: '',
    evMin: '',
    blockMin: '',
    spiritMin: '',
    socketsMin: '',
    reqLvlMax: '',
    mapTierMin: '',
    mapTierMax: '',
    mapIirMin: '',
    mapPackMin: '',
    mapRareMin: '',
    mapBonusMin: '',
    gemLvlMin: '',
    gemLvlMax: '',
    gemSocketsMin: '',
    areaMin: '',
    stackMin: '',
    corrupted: '',
    fracturedItem: '',
    desecrated: '',
    sanctified: '',
    mirrored: '',
    groups: [makeEmptyGroup('and')],
    loading: false,
    loadingMore: false,
    error: '',
    result: null,
    listings: [],
    resultIds: [],
    localPattern: '',
    liveEnabled: false,
    liveNewIds: [],
  };
}

type ImportedFilters = ReturnType<typeof itemFilters> & {
  mods: (Pick<StatRow, 'id' | 'cn' | 'en' | 't' | 'affix' | 'display_source' | 'tier' | 'min' | 'max'> & { disabled?: boolean })[];
  ilvl_min?: string;
  quality_min?: string;
};

function tabFromItem(data: ImportedFilters, realm: Realm) {
  const label = data.label || data.item_name || data.item_type || '';
  const tab = makeEmptyTab(realm, label || '查价带入');
  tab.imported = true;
  tab.itemQuery = label;
  tab.selectedItem = data.item_name || data.item_type
    ? { name: data.item_name || '', type: data.item_type || '', cn: label, unique: Boolean(data.item_name) }
    : null;
  tab.category = data.category || '';
  const can = tradeFeatures(tab.category);
  tab.status = data.status || tab.status;
  tab.priceCurrency = data.price_currency || '';
  tab.rarity = can('rarity') ? data.rarity || '' : '';
  tab.corrupted = can('corrupted') ? data.corrupted || '' : '';
  const seen = new Set<string>();
  for (const m of data.mods || []) {
    if (!allowsStat(tab.category, m.id) || seen.has(m.id)) continue;
    seen.add(m.id);
    tab.groups[0].rows.push({
      uid: `item_${m.id}`, id: m.id, cn: m.cn || m.en, en: m.en || m.cn, t: m.t || m.id.split('.')[0],
      affix: m.affix, display_source: m.display_source, tier: m.tier,
      min: optionOnlyStat(m.id) ? '' : String(m.min ?? ''), max: optionOnlyStat(m.id) ? '' : String(m.max ?? ''),
      weight: '1', disabled: Boolean(m.disabled),
    });
  }
  applyItemRanges(tab, { ilvl_min: data.ilvl_min || '', quality_min: data.quality_min || '', ...data.extra });
  return tab;
}

function tabFromClipboard(item: ParsedClipboardItem, realm: Realm) {
  const picked = defaultStatIds(item);
  const data = itemFilters(item, {
    ...itemDefaults(item), realm, currency: '', status: realm === 'cn' ? 'securable' : 'available',
  });
  const mods = itemMods(item).filter(m => m.stat_id).map(m => ({
    id: m.stat_id!, cn: m.display_cn || m.clean, en: m.clean, t: m.kind,
    affix: m.affix, display_source: m.display_source, tier: m.tier,
    min: scaleModMin(m.roll_val, 0.85, Boolean(m.affinity)), max: '', disabled: !picked.has(m.stat_id!),
  }));
  const tab = tabFromItem({ ...data, mods }, realm);
  tab.title = item.name_cn || item.base_type_cn || item.name || tab.title;
  return tab;
}

function tabFromSnapshot(snapshot: SearchTab, title: string, id: string, realm: Realm) {
  const tab = { ...makeEmptyTab(realm, title), ...savedFilters(snapshot), id };
  const can = tradeFeatures(tab.category);
  if ((tab.sort === 'dps_desc' && !can('dps')) || (tab.sort === 'es_desc' && !can('defence')) ||
      (tab.sort === 'statgroup_0_desc' && !can('mods'))) tab.sort = 'price_asc';
  tab.groups = tab.groups?.length ? tab.groups.map(group => ({
    ...group, id: `sg_${grpSeq++}`, rows: group.rows.filter(row => allowsStat(tab.category, row.id)),
  })) : [makeEmptyGroup()];
  return tab;
}

function compatibleCategory(category: string, other: string) {
  return !category || !other || category === other || category.startsWith(`${other}.`) || other.startsWith(`${category}.`);
}

function buildSearchParams(tab: SearchTab, activeRealm: Realm) {
  const can = tradeFeatures(tab.category);
  const stat_groups = tab.groups
    .filter((g) => !g.disabled)
    .map((g) => ({
      type: g.type,
      min: g.type === 'count' || g.type.startsWith('weight') ? num(g.min) : undefined,
      max: g.type === 'count' || g.type.startsWith('weight') ? num(g.max) : undefined,
      filters: g.rows
        .filter((r) => !r.disabled && allowsStat(tab.category, r.id))
        .map((r) => ({
          id: r.id,
          min: optionOnlyStat(r.id) ? undefined : num(r.min),
          max: optionOnlyStat(r.id) ? undefined : num(r.max),
          weight: g.type.startsWith('weight') ? num(r.weight) : undefined,
        })),
    }))
    .filter((g) => g.filters.length > 0);

  const numeric: Record<string, number | undefined> = {};
  for (const [feature, , key, min, max] of RANGES) {
    if (!can(feature)) continue;
    if (min) numeric[key + '_min'] = num(tab[min]);
    if (max) numeric[key + '_max'] = num(tab[max]);
  }

  return {
    realm: activeRealm,
    status: tab.status || (activeRealm === 'cn' ? 'securable' : 'available'),
    sort: tab.sort || 'price_asc',
    item_name: tab.selectedItem?.unique && tab.rarity && tab.rarity !== 'unique' ? undefined : tab.selectedItem?.name || undefined,
    item_type: tab.selectedItem?.type || (!tab.selectedItem && tab.itemQuery.trim() ? tab.itemQuery.trim() : undefined),
    item_category: tab.category || undefined,
    category: tab.selectedItem?.type ? undefined : tab.category || undefined,
    rarity: can('rarity') ? tab.rarity || undefined : undefined,
    price_currency: tab.priceCurrency || undefined,
    price_min: num(tab.priceMin),
    price_max: num(tab.priceMax),
    indexed: tab.indexed || undefined,
    account: tab.account.trim() || undefined,
    collapse: tab.collapse || undefined,
    sale_type: tab.saleType || undefined,
    fee_max: num(tab.feeMax),
    ...numeric,
    corrupted: can('corrupted') ? tab.corrupted || undefined : undefined,
    fractured_item: can('craft') ? tab.fracturedItem || undefined : undefined,
    desecrated: can('craft') ? tab.desecrated || undefined : undefined,
    sanctified: can('craft') ? tab.sanctified || undefined : undefined,
    mirrored: can('craft') ? tab.mirrored || undefined : undefined,
    stat_groups: can('mods') ? stat_groups : [],
  };
}

function formatCnCurrency(cur: string): string {
  const c = (cur || '').toLowerCase();
  if (c.startsWith('div')) return '神圣';
  if (c.startsWith('ex')) return '崇高';
  if (c === 'ch' || c === 'chaos') return '混沌';
  if (c === 'mirror') return '魔镜';
  if (c === 'annul') return '剥离';
  if (c === 'vaal') return '瓦尔';
  if (c === 'alch') return '点金';
  if (c === 'regal') return '富豪';
  if (c === 'chance') return '机会';
  return cur;
}

function formatRelativeAge(iso: string): string {
  if (!iso) return '';
  const ts = Date.parse(iso);
  if (!Number.isFinite(ts)) return '';
  const mins = Math.max(0, Math.floor((Date.now() - ts) / 60000));
  if (mins < 1) return '刚刚';
  if (mins < 60) return `${mins} 分钟前`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs} 小时前`;
  return `${Math.floor(hrs / 24)} 天前`;
}

function playLiveChime() {
  try {
    const ctx = new (window.AudioContext || (window as any).webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(880, ctx.currentTime);
    osc.frequency.exponentialRampToValueAtTime(1320, ctx.currentTime + 0.14);
    gain.gain.setValueAtTime(0.08, ctx.currentTime);
    gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.25);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.26);
  } catch {}
}

export function MarketOverlay() {
  const config = useOverlayConfig();
  return config && <MarketSearch config={config} />;
}

function MarketSearch({ config }: { config: AppConfig }) {
  const [realm, setRealm] = useState<Realm>(config.realm);
  const realmRef = useRef(realm);
  const epoch = useRef(0);
  const { market } = useRealmMarket(realm);
  const league = market?.league || (realm === 'cn' ? config.cn_league : config.global_league);
  const [bilingual, setBilingual] = useState(false);
  const [opacityIdx, setOpacityIdx] = useState(0);
  const [pinned, setPinned] = useState(false);
  const [hideSuspects, setHideSuspects] = useState(false);
  const [liveInterval, setLiveInterval] = useState(30);
  const [liveSound, setLiveSound] = useState(true);

  const [tabs, setTabs] = useState<SearchTab[]>(() => [makeEmptyTab(realm, '默认搜索')]);
  const [activeTabId, setActiveTabId] = useState<string>(() => tabs[0].id);

  // Popovers
  const [openDrawer, setOpenDrawer] = useState<'bookmarks' | 'patterns' | 'history' | 'blacklist' | null>(null);
  const [bookmarks, setBookmarks] = useState<any[]>(() => {
    try { return JSON.parse(localStorage.getItem(LS_BM_KEY) || '[]'); } catch { return []; }
  });
  const [historyList, setHistoryList] = useState<any[]>(() => {
    try { return JSON.parse(localStorage.getItem(LS_HIST_KEY) || '[]'); } catch { return []; }
  });
  const [blacklist, setBlacklist] = useState<string[]>(() => {
    try { return JSON.parse(localStorage.getItem(LS_BL_KEY) || '[]'); } catch { return []; }
  });

  // Autocomplete states
  const [itemSugs, setItemSugs] = useState<any[]>([]);
  const [statQueries, setStatQueries] = useState<Record<string, string>>({});
  const [statSugs, setStatSugs] = useState<{ gid: string; rows: any[] }>({ gid: '', rows: [] });
  const [toastMsg, setToastMsg] = useState('');
  const [copiedId, setCopiedId] = useState('');

  const liveTimerRef = useRef<number | null>(null);
  const searches = useRef(new Map<string, number>());
  const suggestionId = useRef(0);
  const itemTimer = useRef<number | null>(null);
  const clipboardId = useRef(0);
  const liveRequest = useRef(0);

  const activeTab = useMemo(
    () => tabs.find((t) => t.id === activeTabId) || tabs[0],
    [tabs, activeTabId],
  );
  const allows = tradeFeatures(activeTab.category);
  const rangeRows = RANGES.filter(([feature]) => allows(feature));

  function flashToast(msg: string) {
    setToastMsg(msg);
    window.setTimeout(() => setToastMsg((cur) => (cur === msg ? '' : cur)), 2000);
  }

  function updateTab(tabId: string, updater: (t: SearchTab) => SearchTab) {
    setTabs((prev) => prev.map((t) => (t.id === tabId ? updater(t) : t)));
  }

  function patchActive(patch: Partial<SearchTab>) {
    if ('localPattern' in patch || 'liveEnabled' in patch) {
      ++liveRequest.current;
      updateTab(activeTab.id, (t) => ({ ...t, ...patch }));
      return;
    }
    ++clipboardId.current;
    searches.current.set(activeTab.id, (searches.current.get(activeTab.id) || 0) + 1);
    // Keep old rows available for multi-click stat picking, never as a new item's results.
    updateTab(activeTab.id, (t) => ({
      ...t, ...patch, loading: false, loadingMore: false, error: '', liveNewIds: [],
      ...('itemQuery' in patch ? { result: null, listings: [], resultIds: [], dirty: false } : { dirty: Boolean(t.result) }),
    }));
  }

  function resetSuggestions() {
    ++suggestionId.current;
    ++clipboardId.current;
    if (itemTimer.current !== null) window.clearTimeout(itemTimer.current);
    itemTimer.current = null;
    setItemSugs([]);
    setStatQueries({});
    setStatSugs({ gid: '', rows: [] });
  }

  useLayoutEffect(() => {
    resetSuggestions();
    return () => {
      ++liveRequest.current;
      ++suggestionId.current;
      ++clipboardId.current;
      if (itemTimer.current !== null) window.clearTimeout(itemTimer.current);
    };
  }, [activeTab.id, realm]);

  function changeCategory(category: string, selection?: Partial<SearchTab>) {
    resetSuggestions();
    searches.current.set(activeTab.id, (searches.current.get(activeTab.id) || 0) + 1);
    updateTab(activeTab.id, (t) => {
      const reset = makeEmptyTab(realm, '新搜索');
      return {
        ...reset, category, status: t.status, priceCurrency: t.priceCurrency,
        priceMin: t.priceMin, priceMax: t.priceMax, indexed: t.indexed, account: t.account,
        collapse: t.collapse, saleType: t.saleType, feeMax: t.feeMax, ...selection, id: t.id,
      };
    });
  }

  function switchRealm(next: Realm) {
    if (next === realmRef.current) return;
    ++epoch.current;
    realmRef.current = next;
    setRealm(next);
    setOpenDrawer(null);
    setToastMsg('');
    setCopiedId('');
    setTabs((prev) => prev.map((t) => ({
      ...t, status: next === 'cn' ? 'securable' : 'available',
      result: null, listings: [], resultIds: [], localPattern: '', liveNewIds: [], loading: false, loadingMore: false, error: '', dirty: false,
    })));
  }

  useLayoutEffect(() => { switchRealm(config.realm); }, [config.realm]);

  // Handoff from PricePopupOverlay can deliberately select another realm.
  useEffect(() => {
    const checkHandoff = () => {
      try {
        const raw = localStorage.getItem('poe2lab_market_handoff_v1');
        if (!raw) return;
        localStorage.removeItem('poe2lab_market_handoff_v1');
        const data = JSON.parse(raw);
        if (!Number.isFinite(data?.ts) || Math.abs(Date.now() - data.ts) > 15000) return;
        const nextR: Realm = data.realm === 'cn' ? 'cn' : 'global';
        switchRealm(nextR);
        resetSuggestions();
        const newTab = tabFromItem(data, nextR);
        setTabs((prev) => [...prev.slice(0, 5), newTab]);
        setActiveTabId(newTab.id);
        void runSearchForTab(newTab, nextR);
      } catch {}
    };

    checkHandoff();
    window.addEventListener('focus', checkHandoff);
    window.addEventListener('storage', checkHandoff);
    return () => {
      ++epoch.current;
      window.removeEventListener('focus', checkHandoff);
      window.removeEventListener('storage', checkHandoff);
    };
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        if (openDrawer) setOpenDrawer(null);
        else void api.hideOverlayWindow('market_overlay');
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [openDrawer]);

  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const tag = (document.activeElement?.tagName || '').toUpperCase();
      if (tag === 'INPUT' || tag === 'TEXTAREA') return;
      const txt = e.clipboardData?.getData('text') || '';
      if (txt.includes('--------')) {
        e.preventDefault();
        void importClipboardText(txt);
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, [realm, activeTab]);

  // Live search polling timer
  useLayoutEffect(() => {
    if (liveTimerRef.current) {
      window.clearInterval(liveTimerRef.current);
      liveTimerRef.current = null;
    }
    if (!activeTab?.liveEnabled || activeTab.loading || activeTab.loadingMore) return;
    liveTimerRef.current = window.setInterval(() => {
      void runSearchForTab(activeTab, realm, true);
    }, Math.max(15, liveInterval) * 1000);
    return () => {
      if (liveTimerRef.current) window.clearInterval(liveTimerRef.current);
    };
  }, [activeTab, liveInterval, realm, liveSound]);

  function onItemInput(value: string) {
    const replacing = activeTab.selectedItem || activeTab.imported;
    const category = replacing ? '' : activeTab.category;
    if (replacing) changeCategory('', { itemQuery: value });
    else {
      resetSuggestions();
      patchActive({ itemQuery: value, selectedItem: null });
    }
    const q = value.trim();
    if (!q) return;
    const request = suggestionId.current;
    itemTimer.current = window.setTimeout(async () => {
      itemTimer.current = null;
      if (suggestionId.current !== request) return;
      try {
        const res = await api.marketSuggestItems(q, 14, category);
        if (request === suggestionId.current) {
          setItemSugs(Array.isArray(res) ? res.filter(it => compatibleCategory(category, it.category || it.g)) : []);
        }
      } catch {
        if (request === suggestionId.current) setItemSugs([]);
      }
    }, 150);
  }

  async function runSearchForTab(tab: SearchTab, activeRealm = realm, isLivePoll = false) {
    if (activeRealm !== realmRef.current) return;
    if (!isLivePoll) resetSuggestions();
    const liveTick = liveRequest.current;
    const requestEpoch = epoch.current;
    const request = (searches.current.get(tab.id) || 0) + 1;
    searches.current.set(tab.id, request);
    const stale = () => requestEpoch !== epoch.current || searches.current.get(tab.id) !== request ||
      (isLivePoll && liveTick !== liveRequest.current);
    const titleLabel =
      tab.selectedItem?.cn ||
      tab.itemQuery.trim() ||
      CATEGORIES.find((c) => c.val === tab.category)?.label.split(' · ').pop() ||
      tab.title;

    updateTab(tab.id, (t) => ({
      ...t, loading: !isLivePoll, loadingMore: false, error: '', title: titleLabel,
      ...(!isLivePoll && { result: null, resultIds: [], listings: [], dirty: false, liveNewIds: [] }),
    }));
    try {
      const res = await api.executeMarketSearch(buildSearchParams(tab, activeRealm));
      if (stale()) return;
      if (!res?.ok || (res.realm && res.realm !== activeRealm)) {
        updateTab(tab.id, (t) => ({ ...t, loading: false, error: res?.error || '未取得当前区服的市集结果' }));
        return;
      }
      const rAny: any = res;

      const newListings: any[] = rAny?.listings || [];
      const prevIds = new Set((tab.listings || []).map((x) => x.id));
      let fresh = isLivePoll && !tab.dirty ? newListings.filter((x) => !prevIds.has(x.id) &&
        !blacklistSet.has((x.account || '').toLowerCase()) && !(hideSuspects && x.suspect)) : [];
      if (fresh.length && tab.localPattern) {
        const ids = await api.matchMarketText(tab.localPattern, fresh.map(marketItemText));
        if (stale()) return;
        fresh = ids.map(i => fresh[i]);
      }
      const freshIds = fresh.map(x => x.id);
      if (isLivePoll && freshIds.length > 0 && liveSound) {
        playLiveChime();
        flashToast(`🚨 实时盯盘发现 ${freshIds.length} 条新上架挂单！`);
      }

      updateTab(tab.id, (t) => ({
        ...t,
        loading: false,
        dirty: false,
        error: '',
        result: rAny,
        listings: newListings,
        // A sold listing may disappear between search and fetch. Advance
        // through requested IDs, never by the number of surviving rows.
        resultIds: (rAny?.result_ids || []).slice(10),
        liveNewIds: freshIds.length > 0 ? [...freshIds, ...t.liveNewIds].slice(0, 30) : t.liveNewIds,
      }));

      if (!isLivePoll) {
        const entry = {
          ts: Date.now(),
          title: titleLabel,
          realm: activeRealm,
          snapshot: savedFilters(tab),
        };
        setHistoryList((prev) => {
          const next = [entry, ...prev.filter((h) => h.title !== titleLabel)].slice(0, 20);
          try { localStorage.setItem(LS_HIST_KEY, JSON.stringify(next)); } catch {}
          return next;
        });
      }
    } catch (err: any) {
      if (stale()) return;
      updateTab(tab.id, (t) => ({ ...t, loading: false, error: `查询异常：${String(err)}` }));
    }
  }

  async function loadMore() {
    const requestEpoch = epoch.current;
    const tab = activeTab;
    const request = searches.current.get(tab.id);
    const nextBatch = tab.resultIds.slice(0, 10);
    if (tab.loading || tab.dirty || tab.loadingMore || !nextBatch.length || !tab.result?.query_id) return;
    updateTab(tab.id, (t) => ({ ...t, loadingMore: true }));
    try {
      const res = await api.executeMarketSearch({
        realm,
        league: tab.result.league,
        query_id: tab.result.query_id,
        item_category: tab.category || undefined,
        fetch_ids: nextBatch,
        total: tab.result.total,
      });
      if (requestEpoch !== epoch.current || searches.current.get(tab.id) !== request) return;
      const moreRows: any[] = (res as any)?.listings || [];
      if (res?.ok && (!res.realm || res.realm === realm)) {
        updateTab(tab.id, (t) => ({
          ...t,
          loadingMore: false,
          resultIds: t.resultIds.slice(nextBatch.length),
          result: { ...t.result, warning: res.warning || t.result?.warning },
          listings: [...t.listings, ...moreRows],
        }));
      } else {
        updateTab(tab.id, (t) => ({ ...t, loadingMore: false }));
        flashToast(res?.error || '加载更多失败，请重试。');
      }
    } catch {
      if (requestEpoch !== epoch.current || searches.current.get(tab.id) !== request) return;
      updateTab(tab.id, (t) => ({ ...t, loadingMore: false }));
      flashToast('加载更多失败，请重试。');
    }
  }

  async function importClipboardText(raw?: string) {
    resetSuggestions();
    const clip = clipboardId.current;
    const requestEpoch = epoch.current;
    const stale = () => clip !== clipboardId.current || requestEpoch !== epoch.current;
    try {
      const txt = raw ?? (await navigator.clipboard.readText());
      if (stale()) return;
      if (!txt.trim()) {
        flashToast('剪贴板为空，请先在游戏内对装备按 Ctrl+C');
        return;
      }
      const p = await api.parseClipboardItem(txt);
      if (stale()) return;
      if (!p?.ok) {
        flashToast(p?.error || '未识别到有效的 PoE2 装备文本');
        return;
      }
      const nextTab = tabFromClipboard(p, realm);
      nextTab.id = activeTab.id;
      updateTab(activeTab.id, () => nextTab);
      flashToast(`已导入：${nextTab.title}（匹配 ${nextTab.groups[0].rows.filter(r => r.t !== 'pseudo').length} 条词缀）`);
      void runSearchForTab(nextTab);
    } catch {
      if (!stale()) flashToast('读取剪贴板失败，可直接在窗口空白处按 Ctrl+V');
    }
  }

  async function onStatSearchInput(gid: string, val: string) {
    const request = ++suggestionId.current;
    ++clipboardId.current;
    setItemSugs([]);
    setStatSugs({ gid: '', rows: [] });
    setStatQueries((p) => ({ ...p, [gid]: val }));
    const q = val.trim();
    if (!q) return;
    try {
      const res = await api.marketSuggestStats(q, 16, `category:${activeTab.category}:${activeTab.rarity}`);
      if (request !== suggestionId.current) return;
      setStatSugs({ gid, rows: Array.isArray(res) ? res.filter(st => allowsStat(activeTab.category, st.id)) : [] });
    } catch {
      if (request === suggestionId.current) setStatSugs({ gid: '', rows: [] });
    }
  }

  function addStatToGroup(gid: string, st: Pick<StatRow, 'id' | 'cn'> & Partial<StatRow>, fromListing = false) {
    if (!allowsStat(activeTab.category, st.id)) return;
    ++suggestionId.current;
    setItemSugs([]);
    setStatQueries((p) => ({ ...p, [gid]: '' }));
    setStatSugs({ gid: '', rows: [] });
    const existing = activeTab.groups.find(g => g.id === gid)?.rows.find(r => r.id === st.id);
    if (existing) {
      patchActive({
        groups: activeTab.groups.map(g => g.id !== gid ? g : {
          ...g, rows: g.rows.map(r => r !== existing ? r : {
            ...r, disabled: false, min: st.min ?? r.min,
            // A stat ID can occur on many items with different tiers. Replace
            // the display evidence together, preserving the user's query bounds.
            ...(fromListing ? {
              cn: st.cn, en: st.en || st.cn, t: st.t || r.t,
              affix: st.affix, display_source: st.display_source, tier: st.tier,
            } : {}),
          }),
        }),
      });
      return;
    }
    patchActive({
      groups: activeTab.groups.map((g) =>
        g.id === gid
          ? {
              ...g,
              rows: [
                ...g.rows,
                {
                  uid: `r_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
                  id: st.id,
                  cn: st.cn,
                  en: st.en || st.cn,
                  t: st.t || st.id.split('.')[0],
                  affix: st.affix,
                  display_source: st.display_source,
                  tier: st.tier,
                  min: st.min || '',
                  max: '',
                  weight: '1',
                  disabled: false,
                },
              ],
            }
          : g,
      ),
    });
  }

  function relaxGroupMin(gid: string, factor: number) {
    patchActive({
      groups: activeTab.groups.map((g) =>
        g.id === gid
          ? {
              ...g,
              rows: g.rows.map((r) => {
                const n = Number(r.min);
                if (num(r.min) === undefined || optionOnlyStat(r.id)) return r;
                return { ...r, min: scaleModMin(n, factor) };
              }),
            }
          : g,
      ),
    });
  }

  function saveBookmark() {
    const title = activeTab.selectedItem?.cn || activeTab.itemQuery.trim() || activeTab.title;
    const item = {
      id: `bm_${Date.now()}`,
      title,
      realm,
      snapshot: savedFilters(activeTab),
    };
    const next = [item, ...bookmarks.filter((b) => b.title !== title)].slice(0, 30);
    setBookmarks(next);
    try { localStorage.setItem(LS_BM_KEY, JSON.stringify(next)); } catch {}
    flashToast(`已收藏搜索：${title}`);
  }

  function blockSeller(acct: string) {
    if (!acct) return;
    if (!blacklist.includes(acct)) {
      const next = [acct, ...blacklist];
      setBlacklist(next);
      try { localStorage.setItem(LS_BL_KEY, JSON.stringify(next)); } catch {}
      flashToast(`已屏蔽卖家：${acct}`);
    }
  }

  async function copyWhisper(row: any) {
    const txt = row.whisper || `@${row.account} Hi, I would like to buy your ${row.item_name_en || row.item_type_en}`;
    try {
      await navigator.clipboard.writeText(txt);
      setCopiedId(row.id);
      flashToast(`已复制交易密语：${row.account || '卖家'}`);
      window.setTimeout(() => setCopiedId((cur) => (cur === row.id ? '' : cur)), 1500);
    } catch {}
  }

  async function handleDirectBuy(row: any) {
    if (row.is_instant && row.hideout_token) {
      try {
        const res = await api.trade2TeleportHideout(realm, row.hideout_token);
        if (res?.ok) {
          flashToast(res.message || '⚡ 已发送藏身处直购传送请求！请切回游戏确认传送');
          return;
        }
        const errMsg = res?.error || '藏身处直购传送失败';
        if (row.whisper) {
          await copyWhisper(row);
          flashToast(`${errMsg}（已自动复制密语备用）`);
        } else {
          flashToast(errMsg);
        }
        return;
      } catch (err: any) {
        flashToast(`藏身处直购失败：${String(err)}`);
        return;
      }
    }
    await copyWhisper(row);
  }

  const blacklistSet = useMemo(() => new Set(blacklist.map((s) => s.toLowerCase())), [blacklist]);
  const local = useLocalMatches(activeTab.listings, activeTab.localPattern);
  const visibleListings = useMemo(() => {
    return (activeTab.listings || []).filter((row, index) => {
      if (local.matches && !local.matches.has(index)) return false;
      if (blacklistSet.has((row.account || '').toLowerCase())) return false;
      if (hideSuspects && row.suspect) return false;
      return true;
    });
  }, [activeTab.listings, blacklistSet, hideSuspects, local.matches]);

  const summary = activeTab.result?.summary;
  const hasMore = !activeTab.dirty && activeTab.resultIds.length > 0;
  function openPortal(e: MouseEvent) {
    if (activeTab.dirty) return flashToast('筛选已修改，请先重新搜索');
    void api.openMarketPortal(realm, activeTab.result, e.shiftKey).catch(err => flashToast(String(err)));
  }
  const OPACITIES = [1.0, 0.9, 0.8];

  return (
    <div class="mkt-shell" style={{ opacity: OPACITIES[opacityIdx] }}>
      {/* Top draggable HUD header (exact v2 40px bar) */}
      <header class="mkt-topbar" data-tauri-drag-region>
        <div class="mkt-brand">
          <span class="mkt-gem" aria-hidden="true">◆</span>
          <span class="mkt-title">流放实验室 · 游戏内中文市集</span>
          <span class="mkt-hk-pill mono">{shortcut(config, 'market_search') || '快捷键已禁用'}</span>
          <button
            type="button"
            class={`mkt-realm-pill ${realm === 'cn' ? 'is-cn' : ''}`}
            title="点击切换 国际服 / 腾讯国服"
            onClick={() => {
              const nr: Realm = realm === 'cn' ? 'global' : 'cn';
              switchRealm(nr);
              flashToast(`已切换至 ${nr === 'cn' ? '腾讯国服' : '国际服'}`);
            }}
          >
            {realm === 'cn' ? '腾讯国服' : '国际服'}{league && ` · ${league}`}
          </button>
          <span class="mkt-rate-pill mono" title={marketInfo(market)}>
            {hasRates(market) ? `${market.stale ? '旧缓存 · ' : ''}1神 ≈ ${Math.round(market.d2e)}崇` : '暂无汇率'}
          </span>
        </div>

        <div class="mkt-controls">
          <div class="mkt-seg" role="group" aria-label="词缀显示语言">
            <button type="button" class={`mkt-seg-btn ${!bilingual ? 'is-active' : ''}`} onClick={() => setBilingual(false)}>
              简体
            </button>
            <button type="button" class={`mkt-seg-btn ${bilingual ? 'is-active' : ''}`} onClick={() => setBilingual(true)}>
              中英
            </button>
          </div>
          <button
            type="button"
            class="mkt-icon-btn"
            title="切换透明度 (100% / 90% / 80%)"
            onClick={() => setOpacityIdx((i) => (i + 1) % OPACITIES.length)}
          >
            透
          </button>
          <button
            type="button"
            class={`mkt-icon-btn ${pinned ? 'is-on' : ''}`}
            title="固定浮窗"
            onClick={() => setPinned((p) => !p)}
          >
            📌
          </button>
          <button
            type="button"
            class="mkt-mini-btn"
            onClick={() => api.showOverlayWindow('main', true).catch((err) => flashToast(`呼出主窗口失败：${String(err)}`))}
          >
            主界面
          </button>
          <button
            type="button"
            class="mkt-icon-btn mkt-close"
            title="隐藏浮窗 (Esc)"
            onClick={() => api.hideOverlayWindow('market_overlay')}
          >
            ✕
          </button>
        </div>
      </header>

      {/* Multi-Tab Comparison Bar (up to 6 tabs) */}
      <nav class="mkt-tabbar" aria-label="多标签比价栏">
        <div class="mkt-tablist" role="tablist">
          {tabs.map((t) => {
            const sel = t.id === activeTab.id;
            return (
              <div key={t.id} class={`mkt-tab-wrap ${sel ? 'is-selected' : ''}`}>
                <button
                  type="button"
                  role="tab"
                  aria-selected={sel}
                  class="mkt-tab-btn"
                  onClick={() => setActiveTabId(t.id)}
                >
                  {t.liveEnabled && <span class="mkt-tab-live-dot" />}
                  <span class="mkt-tab-title">{t.title}</span>
                </button>
                {tabs.length > 1 && (
                  <button
                    type="button"
                    class="mkt-tab-close"
                    onClick={() => {
                      const next = tabs.filter((x) => x.id !== t.id);
                      searches.current.delete(t.id);
                      setTabs(next);
                      if (sel && next[0]) setActiveTabId(next[0].id);
                    }}
                  >
                    ✕
                  </button>
                )}
              </div>
            );
          })}
        </div>
        <div class="mkt-tab-actions">
          <button
            type="button"
            class="mkt-tab-act-btn"
            disabled={tabs.length >= 6}
            onClick={() => {
              if (tabs.length >= 6) return;
              const nt = makeEmptyTab(realm);
              setTabs((p) => [...p, nt]);
              setActiveTabId(nt.id);
            }}
          >
            +
          </button>
          <button
            type="button"
            class="mkt-tab-act-btn"
            disabled={tabs.length >= 6}
            onClick={() => {
              if (tabs.length >= 6) return;
              const dup: SearchTab = {
                ...activeTab,
                id: `tab_${tabSeq++}`,
                title: `${activeTab.title} (副本)`,
                loading: false,
                loadingMore: false,
                liveEnabled: false,
                groups: activeTab.groups.map((g) => ({ ...g, id: `sg_${grpSeq++}`, rows: g.rows.map((r) => ({ ...r })) })),
              };
              setTabs((p) => [...p, dup]);
              setActiveTabId(dup.id);
            }}
          >
            ⧉ 复制当前页
          </button>
        </div>
      </nav>

      {/* Quick Presets + Bookmarks / History / Blacklist Bar */}
      <section class="mkt-quickbar">
        <div class="mkt-presets-scroll">
          {QUICK_PRESETS.map((p) => (
            <button
              key={p.label}
              type="button"
              class="mkt-preset-chip"
              onClick={() => {
                setItemSugs([]);
                const next: SearchTab = { ...makeEmptyTab(realm, p.label), id: activeTab.id, ...p.patch };
                updateTab(activeTab.id, () => next);
                void runSearchForTab(next);
              }}
            >
              <span class="mkt-preset-tag">{p.tag}</span>
              <span>{p.label}</span>
            </button>
          ))}
        </div>

        <div class="mkt-quick-actions">
          <div class="mkt-pop-wrap">
            <button
              type="button"
              class="mkt-chip-btn"
              title="收藏搜索或管理常用正则"
              onClick={() => setOpenDrawer(d => (d === 'bookmarks' || d === 'patterns') ? null : activeTab.localPattern ? 'patterns' : 'bookmarks')}
            >
              ⭐ {activeTab.localPattern ? '正则中' : '收藏'} <span class="mono">{bookmarks.length}</span>
            </button>
            {openDrawer === 'patterns' && (
              <div class="mkt-dropdown-panel">
                <div class="mkt-dd-head">
                  <span>本地正则 · 仅已载入物品</span>
                  <button type="button" class="mkt-link-btn" onClick={() => setOpenDrawer('bookmarks')}>返回收藏</button>
                </div>
                <MarketPatternMenu key={`${realm}:${activeTab.id}`} realm={realm} pattern={activeTab.localPattern}
                  flash={flashToast} apply={s => {
                    if (realmRef.current !== realm) return;
                    patchActive({ localPattern: s });
                    setOpenDrawer(null);
                  }} />
              </div>
            )}
            {openDrawer === 'bookmarks' && (
              <div class="mkt-dropdown-panel">
                <div class="mkt-dd-head">
                  <span>搜索收藏</span>
                  <button type="button" class="mkt-link-btn" onClick={() => setOpenDrawer('patterns')}>常用正则</button>
                  <button type="button" class="mkt-link-btn" onClick={saveBookmark}>
                    + 收藏当前
                  </button>
                </div>
                <div class="mkt-dd-list">
                  {bookmarks.length === 0 && <div class="mkt-dd-empty">暂无收藏，点击右上角保存当前条件</div>}
                  {bookmarks.map((bm) => (
                    <div
                      key={bm.id}
                      class="mkt-dd-item"
                      onClick={() => {
                        const next = tabFromSnapshot(bm.snapshot, bm.title, activeTab.id, realm);
                        updateTab(activeTab.id, () => next);
                        setOpenDrawer(null);
                        void runSearchForTab(next);
                      }}
                    >
                      <span style={{ fontSize: 12, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {bm.title}
                      </span>
                      <button
                        type="button"
                        class="mkt-dd-del"
                        onClick={(e) => {
                          e.stopPropagation();
                          const next = bookmarks.filter((x) => x.id !== bm.id);
                          setBookmarks(next);
                          try { localStorage.setItem(LS_BM_KEY, JSON.stringify(next)); } catch {}
                        }}
                      >
                        ✕
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div class="mkt-pop-wrap">
            <button
              type="button"
              class="mkt-chip-btn"
              onClick={() => setOpenDrawer((d) => (d === 'history' ? null : 'history'))}
            >
              🕘 最近
            </button>
            {openDrawer === 'history' && (
              <div class="mkt-dropdown-panel">
                <div class="mkt-dd-head"><span>最近搜索记录</span></div>
                <div class="mkt-dd-list">
                  {historyList.length === 0 && <div class="mkt-dd-empty">暂无搜索记录</div>}
                  {historyList.map((h, i) => (
                    <div
                      key={i}
                      class="mkt-dd-item"
                      onClick={() => {
                        const next = tabFromSnapshot(h.snapshot, h.title, activeTab.id, realm);
                        updateTab(activeTab.id, () => next);
                        setOpenDrawer(null);
                        void runSearchForTab(next);
                      }}
                    >
                      <span style={{ fontSize: 12 }}>{h.title}</span>
                      <span style={{ fontSize: 10.5, color: 'var(--m-dim)' }}>{h.realm === 'cn' ? '国服' : '国际服'}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div class="mkt-pop-wrap">
            <button
              type="button"
              class="mkt-chip-btn mkt-chip-bl"
              onClick={() => setOpenDrawer((d) => (d === 'blacklist' ? null : 'blacklist'))}
            >
              🚫 黑名单 <span class="mono">{blacklist.length}</span>
            </button>
            {openDrawer === 'blacklist' && (
              <div class="mkt-dropdown-panel">
                <div class="mkt-dd-head">
                  <span>已屏蔽卖家</span>
                  <span style={{ fontSize: 10.5, color: 'var(--m-dim)' }}>结果中自动隐藏</span>
                </div>
                <div class="mkt-dd-list">
                  {blacklist.length === 0 && <div class="mkt-dd-empty">暂无屏蔽账号</div>}
                  {blacklist.map((acct) => (
                    <div key={acct} class="mkt-dd-item">
                      <span style={{ fontSize: 12 }}>{acct}</span>
                      <button
                        type="button"
                        class="mkt-dd-del"
                        onClick={() => {
                          const next = blacklist.filter((x) => x !== acct);
                          setBlacklist(next);
                          try { localStorage.setItem(LS_BL_KEY, JSON.stringify(next)); } catch {}
                        }}
                      >
                        移除
                      </button>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Main 2-Column Split Workbench */}
      <div class="mkt-workspace">
        {/* LEFT SIDEBAR: Search Filter Workbench */}
        <aside class="mkt-sidebar">
          <div class="mkt-sidebar-scroll">
            {/* 1. Item Name / Base Type Autocomplete + Clipboard Paste */}
            <div class="mkt-block">
              <div class="mkt-block-head">
                <label class="mkt-label" style={{ margin: 0 }}>物品名 / 底材 / 俗称（支持简中/英文）</label>
                <button type="button" class="mkt-paste-btn" title="粘贴带词缀阶级的物品文本，可按 T 级染色" onClick={() => void importClipboardText()}>
                  📋 粘贴装备填表
                </button>
              </div>
              <div class="mkt-combo-wrap">
                <input
                  type="text"
                  class="mkt-input mkt-input-hero"
                  placeholder="输入中文或英文，如：猎首、双子弓、神圣石、消减预兆…"
                  value={activeTab.itemQuery}
                  onInput={(e) => onItemInput((e.target as HTMLInputElement).value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      setItemSugs([]);
                      void runSearchForTab(activeTab);
                    }
                  }}
                />
                {activeTab.itemQuery && (
                  <button
                    type="button"
                    class="mkt-input-clear"
                    onClick={() => onItemInput('')}
                  >
                    ✕
                  </button>
                )}
                {itemSugs.length > 0 && (
                  <div class="mkt-suggest-list">
                    {itemSugs.map((it, idx) => (
                      <div
                        key={idx}
                        class="mkt-sug-row"
                        onClick={() => {
                          const category = it.category === it.g && activeTab.category.startsWith(`${it.g}.`)
                            ? activeTab.category : it.category || activeTab.category || it.g || '';
                          const selection = {
                            itemQuery: it.cn || it.name || it.type,
                            selectedItem: { name: it.name || '', type: it.type || '', cn: it.cn || it.name || it.type, unique: Boolean(it.unique) },
                            rarity: it.unique ? 'unique' : '',
                          };
                          if (category !== activeTab.category || activeTab.imported) changeCategory(category, selection);
                          else {
                            resetSuggestions();
                            patchActive(selection);
                          }
                        }}
                      >
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div class={`mkt-sug-cn ${it.unique ? 'is-unique' : ''}`}>{it.cn}</div>
                          <div class="mkt-sug-en">{it.en}</div>
                        </div>
                        <span class={`mkt-sug-badge ${it.unique ? 'badge-unique' : 'badge-base'}`}>
                          {it.unique ? '传奇' : '底材'}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
              {activeTab.selectedItem && (
                <div class="mkt-selected-item-chip">
                  <span>已选：{activeTab.selectedItem.cn}</span>
                  <button
                    type="button"
                    class="mkt-dd-del"
                    onClick={() => changeCategory('')}
                  >
                    ✕
                  </button>
                </div>
              )}
            </div>

            {/* 2. Core 2x2 Grid: Category / Rarity / Status / Sort */}
            <div class="mkt-block mkt-grid-2">
              <div>
                <label class="mkt-label">物品分类</label>
                <select class="mkt-select" value={activeTab.category} onChange={(e) => changeCategory((e.target as HTMLSelectElement).value)}>
                  {CATEGORIES.map((c) => (
                    <option key={c.val} value={c.val}>{c.label}</option>
                  ))}
                </select>
              </div>
              {allows('rarity') && <div>
                <label class="mkt-label">稀有度</label>
                <select class="mkt-select" value={activeTab.rarity} onChange={(e) => {
                  resetSuggestions();
                  patchActive({ rarity: (e.target as HTMLSelectElement).value });
                }}>
                  <option value="">不限稀有度</option>
                  <option value="unique">传奇暗金</option>
                  <option value="rare">稀有黄装</option>
                  <option value="magic">魔法蓝装</option>
                  <option value="normal">普通白装</option>
                  <option value="nonunique">非传奇</option>
                </select>
              </div>}
              <div>
                <label class="mkt-label">交易模式</label>
                <select class="mkt-select" value={activeTab.status} onChange={(e) => patchActive({ status: (e.target as HTMLSelectElement).value })}>
                  <option value="available">全部在线/可买</option>
                  <option value="securable">藏身处直购（免密语）</option>
                  <option value="online">仅当前在线</option>
                  <option value="any">全部（含离线）</option>
                </select>
              </div>
              <div>
                <label class="mkt-label">排序方式</label>
                <select class="mkt-select" value={activeTab.sort} onChange={(e) => patchActive({ sort: (e.target as HTMLSelectElement).value })}>
                  <option value="price_asc">价格从低到高</option>
                  <option value="price_desc">价格从高到低</option>
                  <option value="indexed_desc">最新上架</option>
                  {allows('dps') && <option value="dps_desc">总秒伤从高到低</option>}
                  {allows('defence') && <option value="es_desc">能量护盾从高到低</option>}
                  {allows('mods') && <option value="statgroup_0_desc">按加权总分排序</option>}
                </select>
              </div>
            </div>

            {/* 3. Stat Filter Groups (All 6 Operators + Quick Pseudo Capsules) */}
            {allows('mods') && <div class="mkt-block">
              <div class="mkt-block-head">
                <span class="mkt-label" style={{ margin: 0 }}>词缀筛选（与/非/如果/数量/加权 v1·v2）</span>
                <button
                  type="button"
                  class="mkt-link-btn"
                  onClick={() => patchActive({ groups: [...activeTab.groups, makeEmptyGroup('and')] })}
                >
                  + 新增词缀组
                </button>
              </div>
              <div class="mkt-pseudo-bar">
                {QUICK_PSEUDOS.filter((qp) => allowsStat(activeTab.category, qp.id) && (qp.key === 'tb' ? allows('tablet') : qp.key === 'ws'
                  ? allows('waystone') : allows('craft') || activeTab.category === 'jewel')).map((qp) => (
                  <button
                    key={qp.key}
                    type="button"
                    class="mkt-pseudo-pill"
                    onClick={() => addStatToGroup(activeTab.groups[0].id, { id: qp.id, cn: qp.cn, en: qp.en, t: 'pseudo', min: qp.min })}
                  >
                    {qp.label}
                  </button>
                ))}
              </div>
              <div class="mkt-stat-groups">
                {activeTab.groups.map((grp) => {
                  const opMeta = STAT_GROUP_OPERATORS.find((o) => o.id === grp.type) || STAT_GROUP_OPERATORS[0];
                  const isWeighted = grp.type === 'weight' || grp.type === 'weight2';
                  const hasGroupMinMax = grp.type === 'count' || isWeighted;
                  return (
                    <div key={grp.id} class={`mkt-stat-group ${grp.disabled ? 'is-disabled' : ''}`}>
                      <div class="mkt-sg-head">
                        <select
                          class="mkt-select mkt-sg-type"
                          value={grp.type}
                          onChange={(e) =>
                            patchActive({
                              groups: activeTab.groups.map((g) =>
                                g.id === grp.id ? { ...g, type: (e.target as HTMLSelectElement).value as StatGroup['type'] } : g,
                              ),
                            })
                          }
                        >
                          {STAT_GROUP_OPERATORS.map((op) => (
                            <option key={op.id} value={op.id}>{op.label}</option>
                          ))}
                        </select>
                        {hasGroupMinMax && (
                          <>
                            <input
                              class="mkt-num mkt-sg-min"
                              placeholder="下限"
                              value={grp.min}
                              onInput={(e) =>
                                patchActive({
                                  groups: activeTab.groups.map((g) =>
                                    g.id === grp.id ? { ...g, min: (e.target as HTMLInputElement).value } : g,
                                  ),
                                })
                              }
                            />
                            <input
                              class="mkt-num mkt-sg-max"
                              placeholder="上限"
                              value={grp.max}
                              onInput={(e) =>
                                patchActive({
                                  groups: activeTab.groups.map((g) =>
                                    g.id === grp.id ? { ...g, max: (e.target as HTMLInputElement).value } : g,
                                  ),
                                })
                              }
                            />
                          </>
                        )}
                        {activeTab.groups.length > 1 && (
                          <button
                            type="button"
                            class="mkt-dd-del"
                            onClick={() => {
                              resetSuggestions();
                              patchActive({ groups: activeTab.groups.filter((g) => g.id !== grp.id) });
                            }}
                          >
                            ✕
                          </button>
                        )}
                      </div>

                      <div class="mkt-sg-subbar">
                        <span>{opMeta.hint}</span>
                        {grp.rows.length > 0 && (
                          <span class="mkt-sg-relax">
                            <button type="button" class="mkt-sg-relax-btn" onClick={() => relaxGroupMin(grp.id, 0.8)}>80%</button>
                            <button type="button" class="mkt-sg-relax-btn" onClick={() => relaxGroupMin(grp.id, 0.9)}>90%</button>
                          </span>
                        )}
                      </div>

                      <div class="mkt-sg-rows">
                        {grp.rows.map((r) => {
                          const badge = modDisplay({ ...r, kind: r.t });
                          return <div key={r.uid} class={`mkt-stat-row ${isWeighted ? 'has-weight' : ''} ${r.disabled ? 'is-disabled' : ''}`}>
                            <input
                              type="checkbox"
                              checked={!r.disabled}
                              onChange={(e) =>
                                patchActive({
                                  groups: activeTab.groups.map((g) =>
                                    g.id === grp.id
                                      ? { ...g, rows: g.rows.map((x) => (x.uid === r.uid ? { ...x, disabled: !(e.target as HTMLInputElement).checked } : x)) }
                                      : g,
                                  ),
                                })
                              }
                            />
                            <span class="mkt-stat-label" title={r.cn} style={badge.style}>
                              <span class={`mkt-sug-badge badge-${r.t}`}>
                                {badge.source}{badge.tier && <span class="mod-tier">{badge.tier}</span>}
                              </span>
                              <span class="mkt-stat-txt">{r.cn}</span>
                            </span>
                            {isWeighted && (
                              <input
                                class="mkt-num mkt-stat-weight"
                                placeholder="权重"
                                value={r.weight}
                                onInput={(e) =>
                                  patchActive({
                                    groups: activeTab.groups.map((g) =>
                                      g.id === grp.id
                                        ? { ...g, rows: g.rows.map((x) => (x.uid === r.uid ? { ...x, weight: (e.target as HTMLInputElement).value } : x)) }
                                        : g,
                                    ),
                                  })
                                }
                              />
                            )}
                            <input
                              class="mkt-num"
                              disabled={optionOnlyStat(r.id)}
                              placeholder={optionOnlyStat(r.id) ? '-' : '最小'}
                              value={r.min}
                              onInput={(e) =>
                                patchActive({
                                  groups: activeTab.groups.map((g) =>
                                    g.id === grp.id
                                      ? { ...g, rows: g.rows.map((x) => (x.uid === r.uid ? { ...x, min: (e.target as HTMLInputElement).value } : x)) }
                                      : g,
                                  ),
                                })
                              }
                            />
                            <input
                              class="mkt-num"
                              disabled={optionOnlyStat(r.id)}
                              placeholder={optionOnlyStat(r.id) ? '-' : '最大'}
                              value={r.max}
                              onInput={(e) =>
                                patchActive({
                                  groups: activeTab.groups.map((g) =>
                                    g.id === grp.id
                                      ? { ...g, rows: g.rows.map((x) => (x.uid === r.uid ? { ...x, max: (e.target as HTMLInputElement).value } : x)) }
                                      : g,
                                  ),
                                })
                              }
                            />
                            <button
                              type="button"
                              class="mkt-dd-del"
                              onClick={() =>
                                patchActive({
                                  groups: activeTab.groups.map((g) =>
                                    g.id === grp.id ? { ...g, rows: g.rows.filter((x) => x.uid !== r.uid) } : g,
                                  ),
                                })
                              }
                            >
                              ✕
                            </button>
                          </div>;
                        })}
                      </div>

                      <div class="mkt-combo-wrap">
                        <input
                          type="text"
                          class="mkt-input"
                          placeholder="+ 搜索添加中文词缀（如：近战技能、移速、攻速、总元素抗…）"
                          value={statQueries[grp.id] || ''}
                          onInput={(e) => void onStatSearchInput(grp.id, (e.target as HTMLInputElement).value)}
                        />
                        {statSugs.gid === grp.id && statSugs.rows.length > 0 && (
                          <div class="mkt-suggest-list">
                            {statSugs.rows.map((st, si) => {
                              const badge = modDisplay({ ...st, kind: st.t });
                              return <div key={si} class="mkt-sug-row" style={badge.style} onClick={() => addStatToGroup(grp.id, st)}>
                                <div style={{ minWidth: 0, flex: 1 }}>
                                  <div class="mkt-sug-cn">{st.cn}</div>
                                  <div class="mkt-sug-en">{st.en}</div>
                                </div>
                                <span class={`mkt-sug-badge badge-${st.t}`}>
                                  {badge.source}{badge.tier && <span class="mod-tier">{badge.tier}</span>}
                                </span>
                              </div>;
                            })}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>}

            {/* 4. Price & Trade Filters */}
            <div class="mkt-block">
              <div class="mkt-block-head">
                <span class="mkt-label" style={{ margin: 0 }}>价格与交易筛选</span>
                <label class="mkt-inline-check">
                  <input type="checkbox" checked={activeTab.collapse} onChange={(e) => patchActive({ collapse: (e.target as HTMLInputElement).checked })} />
                  <span>每账号仅显1条</span>
                </label>
              </div>
              <div class="mkt-price-row">
                <select class="mkt-select" value={activeTab.priceCurrency} onChange={(e) => patchActive({ priceCurrency: (e.target as HTMLSelectElement).value })}>
                  <option value="">不限币种</option>
                  <option value="exalted">崇高石 (E)</option>
                  <option value="chaos">混沌石 (C)</option>
                  <option value="divine">神圣石 (D)</option>
                </select>
                <input class="mkt-num" placeholder="最低价" value={activeTab.priceMin} onInput={(e) => patchActive({ priceMin: (e.target as HTMLInputElement).value })} />
                <span class="mkt-dash">–</span>
                <input class="mkt-num" placeholder="最高价" value={activeTab.priceMax} onInput={(e) => patchActive({ priceMax: (e.target as HTMLInputElement).value })} />
              </div>
              <div class="mkt-grid-2" style={{ marginTop: 6 }}>
                <select class="mkt-select" value={activeTab.indexed} onChange={(e) => patchActive({ indexed: (e.target as HTMLSelectElement).value })}>
                  <option value="">上架时间不限</option>
                  <option value="1hour">1 小时内</option>
                  <option value="3hours">3 小时内</option>
                  <option value="12hours">12 小时内</option>
                  <option value="1day">24 小时内</option>
                  <option value="3days">3 天内</option>
                </select>
                <input class="mkt-input" placeholder="指定卖家账号" value={activeTab.account} onInput={(e) => patchActive({ account: (e.target as HTMLInputElement).value })} />
              </div>
            </div>

            {rangeRows.length > 0 && <details class="mkt-fold" key={activeTab.category} open={Boolean(activeTab.category)}>
              <summary class="mkt-fold-sum">{CATEGORIES.find(c => c.val === activeTab.category)?.label || '物品'} · 属性筛选</summary>
              <div class="mkt-fold-body">
                <div class="mkt-rng-grid">
                  {rangeRows.map(([, label, key, min, max]) => (
                    <div key={key} class="mkt-rng-item"><span>{label}</span>
                      {[min, max].map((field, i) => field ? (
                        <input key={field} class="mkt-num" placeholder={i ? '最高' : '最低'} value={activeTab[field]}
                          onInput={(e) => patchActive({ [field]: (e.target as HTMLInputElement).value })} />
                      ) : <input key={i} class="mkt-num" disabled placeholder="-" />)}
                    </div>
                  ))}
                </div>
              </div>
            </details>}
            {(allows('corrupted') || allows('craft')) && <details class="mkt-fold">
              <summary class="mkt-fold-sum">物品状态{allows('craft') && '与工艺'}</summary>
              <div class="mkt-fold-body">
                <div class="mkt-grid-3">
                  {([['corrupted', '腐化'], ['fracturedItem', '分裂/破裂'], ['desecrated', '亵渎'], ['sanctified', '圣化'], ['mirrored', '镜像']] as const)
                    .filter(([field]) => allows(field === 'corrupted' ? 'corrupted' : 'craft'))
                    .map(([field, label]) => (
                      <div key={field}>
                        <label class="mkt-label">{label}</label>
                        <select class="mkt-select" value={activeTab[field]} onChange={(e) => patchActive({ [field]: (e.target as HTMLSelectElement).value })}>
                          <option value="">不限</option><option value="true">是</option><option value="false">否</option>
                        </select>
                      </div>
                    ))}
                </div>
              </div>
            </details>}
          </div>

          {/* Sticky Left CTA Footer */}
          <footer class="mkt-sidebar-foot">
            <button
              type="button"
              class="mkt-btn mkt-btn-primary"
              disabled={activeTab.loading}
              onClick={() => void runSearchForTab(activeTab)}
            >
              {activeTab.loading ? '搜索中…' : '🔍 搜索市集'}
            </button>
            <button type="button" class="mkt-btn" onClick={saveBookmark}>
              ⭐ 收藏
            </button>
            <button
              type="button"
              class="mkt-btn"
              onClick={() => changeCategory('', makeEmptyTab(realm, '默认搜索'))}
            >
              ↺ 重置
            </button>
            <button
              type="button"
              class="mkt-btn"
              title="打开当前区服官方市集 · Shift 点击用浏览器打开"
              onClick={openPortal}
            >
              官盘 ↗
            </button>
          </footer>
        </aside>

        {/* RIGHT PANE: Live Chinese Results Feed */}
        <main class="mkt-results-pane">
          <div class="mkt-results-bar">
            <div class="mkt-results-meta">
              <span class="mkt-meta-main">
                {activeTab.dirty ? '筛选已修改 · 当前显示上次结果，请重新搜索' : activeTab.result
                  ? `共匹配 ${activeTab.result.total ?? activeTab.listings.length} 条（载入 ${activeTab.listings.length} · 显示 ${visibleListings.length}）`
                  : '就绪 · 可在收藏中设置常用正则'}
              </span>
              {activeTab.result?.via_relay && <span class="mkt-meta-note">云端中转加速</span>}
            </div>
            <div class="mkt-results-tools">
              <div class="mkt-live-box">
                <button
                  type="button"
                  class={`mkt-live-btn ${activeTab.liveEnabled ? 'is-live' : ''}`}
                  onClick={() => {
                    const next = !activeTab.liveEnabled;
                    patchActive({ liveEnabled: next });
                    flashToast(next ? `🚨 已开启每 ${liveInterval} 秒实时盯盘` : '已停止实时盯盘');
                  }}
                >
                  🚨 {activeTab.liveEnabled ? '盯盘中' : '实时盯盘'}
                </button>
                <select
                  class="mkt-live-sel"
                  value={String(liveInterval)}
                  onChange={(e) => setLiveInterval(Number((e.target as HTMLSelectElement).value))}
                >
                  <option value="20">20秒</option>
                  <option value="30">30秒</option>
                  <option value="60">60秒</option>
                </select>
                <button
                  type="button"
                  class={`mkt-live-btn ${liveSound ? 'is-live' : ''}`}
                  style={{ padding: '2px 5px' }}
                  onClick={() => setLiveSound((s) => !s)}
                >
                  {liveSound ? '🔊' : '🔇'}
                </button>
              </div>
            </div>
          </div>

          {/* Price Distribution & Denoise Stats Bar */}
          {summary && activeTab.listings.length > 0 && (
            <div class="mkt-price-stats-bar">
              <div class="mkt-ps-metrics">
                <span class="mkt-ps-kv">
                  去噪最低 <strong class="mono">{summary.fair_min_div >= 0.9 ? `${summary.fair_min_div} D` : summary.fair_min_ex > 0 ? `${Math.round(summary.fair_min_ex)} E` : '--'}</strong>
                </span>
                <span class="mkt-ps-kv is-med">
                  中位均价 <strong class="mono">{summary.fair_median_div >= 0.9 ? `${summary.fair_median_div} D` : summary.fair_median_ex > 0 ? `${Math.round(summary.fair_median_ex)} E` : '--'}</strong>
                </span>
                <span class="mkt-ps-kv">
                  独立卖家 <strong class="mono">{summary.unique_sellers}</strong>
                </span>
              </div>
              {Array.isArray(summary.histogram) && summary.histogram.length > 0 && (
                <div class="mkt-ps-hist" title="去噪价格分布直方图">
                  {summary.histogram.map((b: any, i: number) => (
                    <div key={i} class="mkt-ps-bar-wrap" title={`${b.label}: ${b.count} 条`}>
                      <div class="mkt-ps-bar" style={{ height: `${Math.max(2, Math.round(((b.pct || 0) / 100) * 16))}px` }} />
                    </div>
                  ))}
                </div>
              )}
              <label class="mkt-inline-check mkt-suspect-toggle">
                <input type="checkbox" checked={hideSuspects} onChange={(e) => setHideSuspects((e.target as HTMLInputElement).checked)} />
                <span>隐藏疑似压价单 ({summary.suspect_count || 0})</span>
              </label>
            </div>
          )}

          {/* Results Cards Scroll */}
          <div class="mkt-results-scroll">
            {!activeTab.error && activeTab.result?.warning && <div class="mkt-error-box">{activeTab.result.warning}</div>}
            {'error' in local && local.error && <div class="mkt-error-box">{local.error}</div>}
            {activeTab.error && (
              <div class="mkt-error-box">
                <div style={{ fontWeight: 700, marginBottom: 4 }}>市集查询失败</div>
                <div style={{ fontSize: 12 }}>{activeTab.error}</div>
              </div>
            )}

            {!activeTab.result && !activeTab.loading && !activeTab.error && (
              <div class="mkt-empty-state">
                <div class="mkt-empty-icon">⚖</div>
                <div class="mkt-empty-title">PoE2 1.0 游戏内中文市集（全 6 种官盘运算符 · 0 注入）</div>
                <div class="mkt-empty-desc">
                  支持<strong>简体中文物品名 / 俗称 / 词缀</strong>、<strong>📋 粘贴装备秒填表 (Ctrl+V)</strong>、
                  <strong>6 标签横向比价</strong>与<strong>🚨 实时盯盘扫货</strong>。<br />
                  悬停任意挂单词缀点击右侧 <strong>+</strong> 可直接加入左侧筛选，按 <strong>Esc</strong> 秒回游戏。
                </div>
                <div class="mkt-welcome-tips">
                  <span>⚖ 全 6 种词缀组</span>
                  <span>📋 Ctrl+V 秒填表</span>
                  <span>📑 6 标签比价 + 🚨 盯盘</span>
                  <span>🛡️ 反压价去噪 + 🚫 黑名单</span>
                </div>
              </div>
            )}

            {visibleListings.length > 0 && (
              <div class="mkt-cards-list">
                {visibleListings.map((row) => {
                  const card = row.item_card || {};
                  const rCls = `rarity-${card.rarity || 'rare'}`;
                  const isNew = activeTab.liveNewIds.includes(row.id);
                  const { allows: cardAllows, category: cardCategory, mods: details, props } = listingInfo(card, activeTab.category);
                  return (
                    <article
                      key={row.id}
                      class={`mkt-card ${rCls} ${row.suspect ? 'is-suspect' : ''} ${isNew ? 'is-live-new' : ''}`}
                    >
                      {/* Left Icon Column */}
                      <div class="mkt-card-visual">
                        <div class="mkt-icon-box">
                          {row.icon ? <img src={row.icon} alt="" loading="lazy" /> : '◆'}
                        </div>
                        {cardAllows('ilvl') && card.ilvl > 0 && <span class="mkt-ilvl-pill mono">物等 {card.ilvl}</span>}
                      </div>

                      {/* Middle Info & Mods Column */}
                      <div class="mkt-card-info">
                        <div class="mkt-card-title-row">
                          <span class="mkt-item-name">{row.item_name_cn || row.item_type_cn}</span>
                          {row.item_name_cn && row.item_type_cn && row.item_name_cn !== row.item_type_cn && (
                            <span class="mkt-item-base">{row.item_type_cn}</span>
                          )}
                          {row.suspect && <span class="mkt-suspect-pill" title={row.suspect_reason}>⚠ 疑压价</span>}
                        </div>
                        {bilingual && (row.item_name_en || row.item_type_en) && (
                          <div class="mkt-item-en-sub">
                            {[row.item_name_en, row.item_type_en].filter(Boolean).join(' · ')}
                          </div>
                        )}

                        <div class="mkt-badges-row">
                          {cardAllows('quality') && card.quality > 0 && <span class="mkt-stat-pill mono">品质+{card.quality}%</span>}
                          {(cardAllows('rune_sockets') || cardAllows('gem_sockets')) && card.sockets > 0 && <span class="mkt-stat-pill mono">{card.sockets} 孔</span>}
                          {props.map((p, pi) => (
                            <span key={pi} class="mkt-stat-pill mono">{p}</span>
                          ))}
                          {cardAllows('craft') && card.open_prefixes != null && card.open_suffixes != null && (
                            <span class="mkt-open-slot-pill mono">
                              空前 {card.open_prefixes} · 空后 {card.open_suffixes}
                            </span>
                          )}
                          {cardAllows('corrupted') && card.corrupted && <span class="mkt-flag-pill">已腐化</span>}
                          {cardAllows('craft') && card.fractured_item && <span class="mkt-flag-pill">已分裂</span>}
                          {cardAllows('craft') && card.desecrated && <span class="mkt-flag-pill">已亵渎</span>}
                        </div>

                        <div class="mkt-mods-list">
                          {details.map((md, mi) => {
                            const badge = modDisplay(md);
                            return (
                              <div key={mi} class="mkt-mod-line" style={badge.style}>
                                <div class="mkt-mod-content">
                                  <span class="mkt-tier-tag">
                                    {badge.source}{badge.tier && <span class="mod-tier">{badge.tier}</span>}
                                  </span>
                                  <span class="mkt-mod-cn">{md.cn || md.en}</span>
                                  {bilingual && md.en && md.en !== md.cn && <span class="mkt-mod-en">{md.en}</span>}
                                </div>
                                {md.stat_id && compatibleCategory(activeTab.category, cardCategory) &&
                                  matchesMod(cardCategory, md) && allowsStat(activeTab.category, md.stat_id, true) && (
                                  <button
                                    type="button"
                                    class="mkt-mod-add"
                                    title="点击将此词缀添加到左侧筛选"
                                    onClick={() => {
                                      addStatToGroup(activeTab.groups[0].id, {
                                        id: md.stat_id!,
                                        cn: md.cn,
                                        en: md.en || md.cn,
                                        t: md.kind || 'explicit',
                                        affix: md.affix,
                                        display_source: md.display_source,
                                        tier: md.tier,
                                      }, true);
                                      flashToast(`已加入筛选：${md.cn}`);
                                    }}
                                  >
                                    +
                                  </button>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </div>

                      {/* Right Price & Trade Actions Column */}
                      <div class="mkt-card-trade">
                        <div class="mkt-price-box">
                          <div class="mkt-price-main mono">
                            {row.price_amount} {formatCnCurrency(row.price_currency)}
                          </div>
                          {(row.divine_eq >= 0.9 || row.exalted_eq > 0) && <div class="mkt-price-eq mono">
                            ≈ {row.divine_eq >= 0.9 ? `${row.divine_eq} 神圣` : `${Math.round(row.exalted_eq)} 崇高`}
                          </div>}
                        </div>

                        <div class="mkt-seller-box">
                          {row.is_instant ? (
                            <span class="mkt-instant-pill" title="PoE2 藏身处直购：卖家离线也可直接传送至其藏身处商人处购买">
                              ⚡ 藏身处直购{row.fee > 0 ? ` · ${row.fee.toLocaleString()}金` : ''}
                            </span>
                          ) : row.online_status === 'online' ? (
                            <span class="mkt-online-pill">● 在线</span>
                          ) : (
                            <span class="mkt-offline-pill">○ 离线</span>
                          )}
                          <div class="mkt-seller-row">
                            <span class="mkt-seller-ign" title={row.account}>
                              {row.account || '匿名卖家'}
                            </span>
                            {row.account && (
                              <button
                                type="button"
                                class="mkt-block-btn"
                                title="屏蔽此卖家（结果中自动隐藏）"
                                onClick={() => blockSeller(row.account)}
                              >
                                🚫
                              </button>
                            )}
                          </div>
                          <span class="mkt-listed-time">{formatRelativeAge(row.indexed)}</span>
                        </div>

                        <div class="mkt-trade-btns">
                          <button
                            type="button"
                            class={`mkt-act-primary ${row.is_instant ? 'is-instant' : ''}`}
                            title={
                              row.is_instant
                                ? '直接向游戏发送传送请求，前往卖家藏身处商人处免密语购买'
                                : '复制标准交易密语，切回游戏粘贴私聊卖家'
                            }
                            onClick={() => void handleDirectBuy(row)}
                          >
                            {copiedId === row.id
                              ? '✓ 已复制密语'
                              : row.is_instant
                              ? '⚡ 传送藏身处直购'
                              : '📋 复制交易密语'}
                          </button>
                          <div class="mkt-act-subrow">
                            <button
                              type="button"
                              class="mkt-act-sub"
                              onClick={() => void copyWhisper(row)}
                            >
                              复制密语
                            </button>
                            <button
                              type="button"
                              class="mkt-act-sub"
                              title="打开官方结果 · Shift 点击用浏览器打开"
                              onClick={openPortal}
                            >
                              官盘 ↗
                            </button>
                          </div>
                        </div>
                      </div>
                    </article>
                  );
                })}
              </div>
            )}

            {hasMore && (
              <div class="mkt-loadmore-wrap">
                <button
                  type="button"
                  class="mkt-btn mkt-btn-loadmore"
                  disabled={activeTab.loadingMore}
                  onClick={() => void loadMore()}
                >
                  {activeTab.loadingMore ? '加载中…' : '加载更多 (+10 条)'}
                </button>
              </div>
            )}
          </div>
        </main>
      </div>

      {toastMsg && <div class="mkt-toast">{toastMsg}</div>}
    </div>
  );
}
