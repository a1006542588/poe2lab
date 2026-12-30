import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { marketInfo, quoteInfo, useOverlayConfig, useRealmMarket } from '../state/realmMarket';
import { copyAction, shortcut } from '../state/hotkeys';
import {
  allowsStat, defaultStatIds, EXTRA_LABELS, itemCriteria, itemDefaults, itemFilters, itemMods,
  listingInfo, modDisplay, modSelectPriority, numericBound, optionOnlyStat, scaleModMin, TABLET_USES, TOTAL_ELEMENTAL_RES, type ItemOptions,
} from './tradeCategories';
import { MOD_TINTS, modSection, type ModSection } from './modTints';
import { PriceAiDialog } from './PriceAiDialog';
import { FarmQuick } from './FarmQuick';
import { useTradeTravel } from './tradeTravel';
import type { ParsedClipboardItem, ParsedModLine, PriceCheckRequestPayload, Realm } from '../types/ipc';
import '../styles/price_popup.css';

interface ModEntry {
  uid: string;
  section: ModSection;
  isPseudo?: boolean;
  stat_id?: string | null;
  clean: string;
  display_cn: string;
  display_source?: string | null;
  source_hint?: string | null;
  kind: string;
  affix?: string | null;
  tier?: number | null;
  roll_val?: number | null;
  value_grade: string;
  affinity?: ParsedModLine['affinity'];
}

interface ModState {
  selected: boolean;
  min: string;
  max: string;
}

const RARITY_OPTIONS: Array<{ val: string; label: string }> = [
  { val: '', label: '不限稀有度' },
  { val: 'unique', label: '传奇暗金' },
  { val: 'rare', label: '稀有黄装' },
  { val: 'magic', label: '魔法蓝装' },
  { val: 'normal', label: '普通白装' },
  { val: 'nonunique', label: '非传奇' },
];

const CURRENCY_CYCLE: Array<{ val: string; label: string }> = [
  { val: '', label: '币种: 全' },
  { val: 'exalted', label: '币种: 崇高E' },
  { val: 'chaos', label: '币种: 混沌C' },
  { val: 'divine', label: '币种: 神圣D' },
];

function rarityShellClass(r?: string): string {
  switch (r) {
    case '传奇':
      return 'rarity-unique';
    case '通货':
      return 'rarity-currency';
    case '魔法':
      return 'rarity-magic';
    case '宝石':
      return 'rarity-gem';
    default:
      return '';
  }
}

function formatPriceMain(ex: number, d2e: number): { main: string; sub: string } {
  if (!Number.isFinite(ex) || ex <= 0) return { main: '--', sub: '' };
  if (!Number.isFinite(d2e) || d2e <= 0) return { main: `${ex.toFixed(1)} E`, sub: '' };
  const div = ex / d2e;
  if (div >= 0.9) {
    return {
      main: `${div >= 10 ? div.toFixed(1) : div.toFixed(2)} D`,
      sub: `${Math.round(ex)} E`,
    };
  }
  return {
    main: `${ex >= 10 ? ex.toFixed(1) : ex.toFixed(1)} E`,
    sub: `${div.toFixed(2)} D`,
  };
}

function formatShortCurrency(cur: string): string {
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

function formatAge(iso: string): { text: string; cls: string } {
  if (!iso) return { text: '--', cls: '' };
  const ts = Date.parse(iso);
  if (!Number.isFinite(ts)) return { text: '--', cls: '' };
  const mins = Math.max(0, Math.floor((Date.now() - ts) / 60000));
  if (mins < 60) return { text: `${Math.max(1, mins)}m`, cls: 'fresh' };
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return { text: `${hrs}h`, cls: hrs <= 3 ? 'fresh' : 'stale' };
  const days = Math.floor(hrs / 24);
  return { text: `${days}d`, cls: days >= 4 ? 'ancient' : 'stale' };
}

function wheelAdjust(cur: string, deltaY: number, shift: boolean, fallback = 0): string {
  const n = cur.trim() === '' ? fallback : Number(cur);
  if (!Number.isFinite(n)) return cur;
  const step = shift ? 5 : 1;
  const next = deltaY < 0 ? n + step : n - step;
  return String(Math.round(next * 10) / 10);
}

// Exact Trade2 stat suffixes shared across explicit, implicit, rune, etc.
// Count only the elemental component of dual element/chaos rolls.
const ELEMENTAL_MULTIPLIER: Record<string, number> = {
  stat_3372524247: 1, stat_4220027924: 1, stat_1671376347: 1,
  stat_378817135: 1, stat_3393628375: 1, stat_3465022881: 1,
  stat_2915988346: 2, stat_3441501978: 2, stat_4277795662: 2,
  stat_2901986750: 3,
};

function optionOnly(m: ModEntry) {
  return Boolean(m.affinity || optionOnlyStat(m.stat_id));
}

function badgeClass(m: ModEntry, hasTier: boolean) {
  switch (m.section) {
    case 'pseudo': return 'pseudo';
    case 'prefix': case 'suffix': case 'rune': case 'other':
      if (m.value_grade === 'S' || (hasTier && m.tier === 1)) return 'hi';
      if (m.value_grade === 'A' || (hasTier && m.tier === 2)) return 'mid';
      return '';
    default: return 'sourced';
  }
}

function buildUnifiedMods(item: ParsedClipboardItem): ModEntry[] {
  const rawList = itemMods(item);
  const out: ModEntry[] = [];
  let eleResSum = 0;
  let eleResCount = 0;
  for (const m of rawList) {
    if (!m.stat_id || m.roll_val == null || !Number.isFinite(m.roll_val)) continue;
    const multiplier = ELEMENTAL_MULTIPLIER[m.stat_id.split('.')[1]];
    if (!multiplier) continue;
    eleResSum += m.roll_val * multiplier;
    if (m.roll_val > 0) eleResCount += multiplier;
  }
  if (eleResCount >= 2 && eleResSum >= 30 && allowsStat(item.trade2_category, TOTAL_ELEMENTAL_RES)) {
    out.push({
      uid: 'pseudo_total_ele_res',
      section: 'pseudo',
      isPseudo: true,
      stat_id: TOTAL_ELEMENTAL_RES,
      clean: `+#% total Elemental Resistance`,
      display_cn: `+${eleResSum}% 总元素抗性（已匹配汇总）`,
      kind: 'pseudo',
      affix: null,
      tier: null,
      roll_val: eleResSum,
      value_grade: eleResSum >= 70 ? 'A' : 'B',
    });
  }

  rawList.forEach((m, idx) => {
    out.push({
      uid: `m_${idx}_${m.clean}`,
      section: modSection(m.kind, m.affix, m.display_source),
      stat_id: m.stat_id,
      clean: m.clean,
      display_cn: m.display_cn || m.clean,
      display_source: m.display_source,
      source_hint: m.source_hint,
      kind: m.kind,
      affix: m.affix,
      tier: m.tier,
      roll_val: m.roll_val,
      value_grade: m.value_grade,
      affinity: m.affinity,
    });
  });

  // Quick picks break ties in this order. A display-only annotation must not change it.
  const order = (m: ModEntry) => SECTION_ORDER.indexOf(modSection(m.kind, m.affix));
  out.sort((a, b) => {
    const so = order(a) - order(b);
    if (so !== 0) return so;
    return (a.tier ?? 99) - (b.tier ?? 99);
  });

  return out;
}

function selectedMods(mods: ModEntry[], states: Record<string, ModState>) {
  return mods.filter(m => m.stat_id && states[m.uid]?.selected).map(m => ({
    id: m.stat_id!, cn: m.display_cn, en: m.clean, t: m.kind,
    affix: m.affix, display_source: m.display_source, tier: m.tier,
    min: optionOnly(m) ? '' : states[m.uid].min,
    max: optionOnly(m) ? '' : states[m.uid].max,
  }));
}

function popupSearchParams(item: ParsedClipboardItem, mods: ModEntry[], states: Record<string, ModState>, opts: ItemOptions) {
  const { label, category, extra, ...base } = itemFilters(item, opts);
  const { tablet_uses, ...ranges } = extra;
  const filters = selectedMods(mods, states)
    .filter(m => allowsStat(category, m.id))
    .map(m => ({ id: m.id, min: numericBound(m.min), max: numericBound(m.max) }));
  if (tablet_uses) filters.push({ id: TABLET_USES, min: Number(tablet_uses), max: undefined });
  return {
    realm: base.realm, status: base.status, price_currency: base.price_currency || undefined,
    item_name: base.item_name || undefined, item_type: base.item_type || undefined,
    rarity: base.rarity || undefined, corrupted: base.corrupted || undefined,
    item_category: category || undefined,
    category: base.item_type ? undefined : category || undefined,
    ...Object.fromEntries(Object.entries(ranges).map(([key, value]) => [key, Number(value)])),
    stat_groups: filters.length ? [{ type: 'and', filters }] : [],
  };
}

const SECTION_LABELS: Record<ModEntry['section'], string> = {
  pseudo: 'EE2 综合伪词缀（自动折算）',
  implicit: '基底词缀',
  enchant: '附魔词缀',
  rune: '符文 / 增幅器',
  fractured: '破裂锁词（高价值）',
  crafted: '工艺词缀',
  desecrated: '亵渎 / 渎灵词缀',
  corrupted: '腐化词缀',
  prefix: '前缀词缀（按 T 级排序）',
  suffix: '后缀词缀（按 T 级排序）',
  other: '其他词缀',
};
const SECTION_ORDER = Object.keys(SECTION_LABELS) as ModEntry['section'][];

export function PricePopupOverlay() {
  const config = useOverlayConfig();
  const copy = copyAction(config);
  return config && <PricePopup configuredRealm={config.realm}
    initialPinned={Boolean(config.popup_pinned)}
    priceKey={shortcut(config, 'price_check') || (copy === 'price' ? 'Ctrl+C' : '')}
    farmKey={shortcut(config, 'stash_scan') || (copy === 'farm' ? 'Ctrl+C' : '')} />;
}

function PricePopup({ configuredRealm, initialPinned = false, priceKey = 'Ctrl+D', farmKey = 'Alt+V' }: {
  configuredRealm: Realm; initialPinned?: boolean; priceKey?: string; farmKey?: string;
}) {
  const [realm, setRealm] = useState<Realm>(configuredRealm);
  const { market } = useRealmMarket(realm);
  const [pinned, setPinned] = useState(initialPinned);
  const [autoQuery, setAutoQuery] = useState(true);
  const [statusOpt, setStatusOpt] = useState<'available' | 'securable' | 'online' | 'any'>(realm === 'cn' ? 'securable' : 'available');
  const [currencyIdx, setCurrencyIdx] = useState(0);

  const [parsed, setParsed] = useState<ParsedClipboardItem | null>(null);
  const [capture, setCapture] = useState({ text: '', quick: false, realm: configuredRealm });
  const lastRequest = useRef(0);
  const [modStates, setModStates] = useState<Record<string, ModState>>({});

  // Editable core EE2 chips
  const [useBase, setUseBase] = useState(true);
  const [rarityFilter, setRarityFilter] = useState('');
  const [useIlvl, setUseIlvl] = useState(false);
  const [ilvlMin, setIlvlMin] = useState('');
  const [useQuality, setUseQuality] = useState(false);
  const [qualityMin, setQualityMin] = useState('');
  const [corruptedOpt, setCorruptedOpt] = useState<'any' | 'false' | 'true'>('any');
  const [useDps, setUseDps] = useState(false);
  const [dpsMin, setDpsMin] = useState('');
  const [useEs, setUseEs] = useState(false);
  const [esMin, setEsMin] = useState('');
  const [useSpirit, setUseSpirit] = useState(false);
  const [spiritMin, setSpiritMin] = useState('');

  const [extra, setExtra] = useState<Record<string, string>>({});
  const criteria = parsed ? itemCriteria(parsed) : null;
  const allows = criteria?.allows ?? (() => false);

  const [searching, setSearching] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState('');
  const { action, toastMsg, flashToast } = useTradeTravel(realm, result, true);
  const [hoveredRow, setHoveredRow] = useState<any>(null);
  const [hoverPos, setHoverPos] = useState<{ x: number; y: number }>({ x: 16, y: 120 });
  const [manualInput, setManualInput] = useState('');
  const [showPasteBox, setShowPasteBox] = useState(false);
  const [showAi, setShowAi] = useState(false);

  const realmRef = useRef(realm);
  const configRealmRef = useRef(configuredRealm);
  const parseId = useRef(0);
  const searchId = useRef(0);
  const debounceRef = useRef<number | null>(null);

  function clearResults() {
    setShowAi(false);
    ++searchId.current;
    if (debounceRef.current !== null) window.clearTimeout(debounceRef.current);
    debounceRef.current = null;
    setResult(null);
    setHoveredRow(null);
    setSearching(false);
    setErrorMsg('');
  }

  function switchRealm(next: Realm) {
    if (next === realmRef.current) return;
    realmRef.current = next;
    clearResults();
    setRealm(next);
    flashToast('');
    const status = next === 'cn' ? 'securable' : 'available';
    setStatusOpt(status);
    if (parsed && !capture.quick) triggerSearchNow(modStates, { realm: next, status });
  }

  useLayoutEffect(() => {
    configRealmRef.current = configuredRealm;
    switchRealm(configuredRealm);
  }, [configuredRealm]);

  useEffect(() => {
    setPinned(initialPinned);
  }, [initialPinned]);

  const unifiedMods: ModEntry[] = useMemo(() => (parsed ? buildUnifiedMods(parsed) : []), [parsed]);

  function initItemState(item: ParsedClipboardItem, activeRealm: Realm, quick: boolean) {
    setParsed(item);
    clearResults();

    const defaults = itemDefaults(item);
    const status = activeRealm === 'cn' ? 'securable' : 'available';
    setCurrencyIdx(0);
    setStatusOpt(status);
    setUseBase(defaults.useBase);
    setRarityFilter(defaults.rarityFilter);
    setUseIlvl(defaults.useIlvl);
    setIlvlMin(defaults.ilvlMin);
    setUseQuality(defaults.useQuality);
    setQualityMin(defaults.qualityMin);
    setCorruptedOpt(defaults.corruptedOpt);
    setUseDps(defaults.useDps);
    setDpsMin(defaults.dpsMin);
    setUseEs(defaults.useEs);
    setEsMin(defaults.esMin);
    setUseSpirit(defaults.useSpirit);
    setSpiritMin(defaults.spiritMin);
    setExtra(defaults.extra);

    const mods = buildUnifiedMods(item);
    const picked = defaultStatIds(item);
    const nextStates: Record<string, ModState> = {};
    for (const m of mods) {
      nextStates[m.uid] = {
        selected: Boolean(m.stat_id && picked.has(m.stat_id)),
        min: scaleModMin(m.roll_val, 0.85, optionOnly(m)), max: '',
      };
    }
    setModStates(nextStates);

    if (!quick && (!itemCriteria(item).currency || !item.instant_price || activeRealm !== configRealmRef.current)) {
      void runSearchWith(item, mods, nextStates, { ...defaults, realm: activeRealm, status, currency: '' });
    }
  }

  async function handleClipboardText(txt: string, quick: boolean, source: 'game' | 'paste', captureError?: string) {
    if (!txt.trim() && !captureError) return;
    const request = ++parseId.current;
    const capturedRealm = configRealmRef.current;
    // A new game capture starts a fresh lookup, even when it opens the paste
    // fallback. Don't call switchRealm here: it would also search the old item.
    if ((source === 'game' || quick) && realmRef.current !== capturedRealm) {
      realmRef.current = capturedRealm;
      setRealm(capturedRealm);
      setStatusOpt(capturedRealm === 'cn' ? 'securable' : 'available');
    }
    clearResults();
    setParsed(null);
    setModStates({});
    setExtra({});
    flashToast('');
    setCapture({ text: '', quick, realm: capturedRealm });
    if (captureError) {
      setErrorMsg(captureError);
      setShowPasteBox(true);
      return;
    }
    try {
      const p = await api.parseClipboardItem(txt);
      if (request !== parseId.current) return;
      if (p?.ok) {
        setCapture({ text: txt, quick, realm: capturedRealm });
        initItemState(p, realmRef.current, quick);
      } else {
        setParsed(null);
        setErrorMsg(p?.error || '未识别到有效的《流放之路 2》物品文本');
        setShowPasteBox(true);
      }
    } catch (err: any) {
      if (request !== parseId.current) return;
      setErrorMsg(`解析装备文本失败：${String(err)}`);
      setShowPasteBox(true);
    }
  }

  useEffect(() => {
    let mounted = true;
    const receive = (payload: PriceCheckRequestPayload) => {
      if (!mounted || (!payload?.raw_text?.trim() && !payload?.error)) return;
      // First-window delivery is retried. An old retry must never displace
      // a newer item or reset a confirmation currently being edited.
      if (payload.request_id && payload.request_id <= lastRequest.current) return;
      if (payload.request_id) lastRequest.current = payload.request_id;
      setManualInput('');
      setShowPasteBox(false);
      void handleClipboardText(payload.raw_text || '', payload.source === 'farm_preview', 'game', payload.error);
    };

    let unlisten: (() => void) | null = null;
    const replay = () => api.getLastPriceCheck().then(payload => {
      if (mounted && payload && !parseId.current) receive(payload);
    }).catch(() => {});
    listenEvent<PriceCheckRequestPayload>('price-check-request', receive).then(fn => {
      if (!mounted) { fn(); return; }
      unlisten = fn;
      void replay();
    }, () => { if (mounted) void replay(); });

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) {
        void api.hideOverlayWindow('price_popup');
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      mounted = false;
      ++parseId.current;
      ++searchId.current;
      if (debounceRef.current !== null) window.clearTimeout(debounceRef.current);
      if (unlisten) unlisten();
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  async function runSearchWith(
    item: ParsedClipboardItem,
    mods: ModEntry[],
    mStates: Record<string, ModState>,
    opts: ItemOptions,
  ) {
    const params = popupSearchParams(item, mods, mStates, opts);
    if (realmRef.current !== opts.realm) return;
    const request = ++searchId.current;
    setSearching(true);
    setResult(null);
    setHoveredRow(null);
    setErrorMsg('');
    try {
      const res = await api.executeMarketSearch(params);
      if (request !== searchId.current) return;
      if (!res?.ok || (res.realm && res.realm !== opts.realm)) {
        setErrorMsg(res?.error || '未取得当前区服的市集结果');
        setResult(null);
      } else {
        setResult(res);
      }
    } catch (err: any) {
      if (request !== searchId.current) return;
      setResult(null);
      setErrorMsg(`查价请求失败：${String(err)}`);
    } finally {
      if (request === searchId.current) setSearching(false);
    }
  }

  function currentOpts(overrides?: Partial<ItemOptions>): ItemOptions {
    return {
      realm: overrides?.realm ?? realm,
      status: overrides?.status ?? statusOpt,
      currency: overrides?.currency ?? CURRENCY_CYCLE[currencyIdx].val,
      useBase: overrides?.useBase ?? useBase,
      rarityFilter: overrides?.rarityFilter ?? rarityFilter,
      useIlvl: overrides?.useIlvl ?? useIlvl,
      ilvlMin: overrides?.ilvlMin ?? ilvlMin,
      useQuality: overrides?.useQuality ?? useQuality,
      qualityMin: overrides?.qualityMin ?? qualityMin,
      corruptedOpt: overrides?.corruptedOpt ?? corruptedOpt,
      useDps: overrides?.useDps ?? useDps,
      dpsMin: overrides?.dpsMin ?? dpsMin,
      useEs: overrides?.useEs ?? useEs,
      esMin: overrides?.esMin ?? esMin,
      useSpirit: overrides?.useSpirit ?? useSpirit,
      spiritMin: overrides?.spiritMin ?? spiritMin,
      extra: overrides?.extra ?? extra,
    };
  }

  function scheduleAutoSearch(nextModStates?: Record<string, ModState>, optOverrides?: Parameters<typeof currentOpts>[0]) {
    clearResults();
    if (!parsed || !autoQuery || capture.quick) return;
    const ms = nextModStates || modStates;
    const opts = currentOpts(optOverrides);
    debounceRef.current = window.setTimeout(() => {
      debounceRef.current = null;
      void runSearchWith(parsed, unifiedMods, ms, opts);
    }, 320);
  }

  function triggerSearchNow(nextModStates?: Record<string, ModState>, optOverrides?: Parameters<typeof currentOpts>[0]) {
    if (!parsed) return;
    if (debounceRef.current !== null) window.clearTimeout(debounceRef.current);
    debounceRef.current = null;
    void runSearchWith(parsed, unifiedMods, nextModStates || modStates, currentOpts(optOverrides));
  }

  function applyQuickTier(mode: 'strict' | 'core2' | 'core1' | 'clear') {
    const scale = mode === 'strict' ? 0.9 : mode === 'core2' ? 0.85 : 0.8;
    const cap = mode === 'strict' ? 6 : mode === 'core2' ? 2 : mode === 'core1' ? 1 : 0;
    const ranked = unifiedMods
      .filter((m) => {
        if (!m.stat_id || m.isPseudo) return false;
        return mode === 'strict' ? m.value_grade !== 'C' : m.value_grade === 'S' || m.value_grade === 'A' || m.kind === 'fractured' || Boolean(m.affinity);
      })
      .sort((a, b) => modSelectPriority(a) - modSelectPriority(b));
    const pickSet = new Set(cap > 0 ? ranked.slice(0, cap).map((m) => m.uid) : []);
    const next: Record<string, ModState> = {};
    for (const m of unifiedMods) {
      next[m.uid] = {
        selected: pickSet.has(m.uid),
        min: scaleModMin(m.roll_val, scale, optionOnly(m)),
        max: '',
      };
    }
    setModStates(next);
    if (mode === 'clear' || capture.quick) scheduleAutoSearch(next);
    else triggerSearchNow(next);
  }

  function scaleAllMods(factor: number | null) {
    const next: Record<string, ModState> = { ...modStates };
    for (const m of unifiedMods) {
      const cur = next[m.uid] || { selected: false, min: '', max: '' };
      if (factor === null) {
        next[m.uid] = { ...cur, min: '', max: '' };
      } else if (m.roll_val != null && !optionOnly(m)) {
        next[m.uid] = { ...cur, min: scaleModMin(m.roll_val, factor, false) };
      }
    }
    setModStates(next);
    scheduleAutoSearch(next);
  }

  async function copyText(text: string, hint: string) {
    try {
      await navigator.clipboard.writeText(text);
      flashToast(hint);
    } catch {
      flashToast('复制失败，请手动选中');
    }
  }

  async function openInChineseMarket() {
    if (!parsed) {
      await api.showOverlayWindow('market_overlay', true);
      return;
    }
    const payload = {
      ts: Date.now(), ...itemFilters(parsed, currentOpts()), mods: selectedMods(unifiedMods, modStates),
    };
    try {
      localStorage.setItem('poe2lab_market_handoff_v1', JSON.stringify(payload));
    } catch {
      flashToast('暂存筛选条件失败，请重试');
      return;
    }
    await api.showOverlayWindow('market_overlay', true);
    flashToast('已带入筛选条件至中文市集');
  }

  // Group mods by section for authentic v2 section headers
  const modSections = useMemo(() => {
    return SECTION_ORDER
      .map((sec) => ({
        sec,
        label: SECTION_LABELS[sec],
        items: unifiedMods.filter((m) => m.section === sec),
      }))
      .filter((g) => g.items.length > 0);
  }, [unifiedMods]);

  const summary = result?.summary;
  const { allows: hoverAllows, mods: hoverMods, props: hoverProps } = listingInfo(hoveredRow?.item_card || {}, criteria?.category);
  const listings: any[] = result?.listings || [];
  const d2e = result?.d2e;
  // The parser uses the main window's realm. Only take its item identity, not its prices.
  const instant = useMemo(() => {
    const quote = parsed?.instant_price;
    if (!quote || !market?.available || capture.quick) return null;
    const matches = market.items.filter((it) => quote.name_en && it.name_en
      ? it.name_en === quote.name_en : quote.name_cn && it.name_cn === quote.name_cn);
    const row = matches.length === 1 ? matches[0] : null;
    if (!row || row.suppressed || !(row.exalted > 0 || row.divine > 0)) return null;
    const stack = quote.stack_size || 1;
    return { name: row.name_cn || row.name_en, quote: quoteInfo(row), stale: row.stale, stack,
      divine: row.divine * stack, exalted: row.exalted * stack, chaos: row.chaos * stack };
  }, [parsed, market, capture.quick]);
  const minFmt = formatPriceMain(summary?.fair_min_ex || 0, d2e);
  const medFmt = formatPriceMain(summary?.fair_median_ex || 0, d2e);
  const statusLabelMap: Record<string, string> = {
    available: '全部在线',
    securable: '藏身处直购',
    online: '仅在线',
    any: '含离线',
  };

  function handleRowMouseMove(e: MouseEvent, row: any) {
    setHoveredRow(row);
    const scale = Math.max(0.84, Math.min(1.56, Math.min(window.innerWidth / 520, window.innerHeight / 640)));
    const cardW = Math.min(window.innerWidth - 16, Math.round(348 * scale));
    const cardH = Math.min(window.innerHeight - 64, Math.round(300 * scale));
    const x = Math.min(window.innerWidth - cardW - 10, Math.max(8, e.clientX - cardW / 2));
    const preferAbove = e.clientY > cardH + 46;
    const y = preferAbove ? Math.max(36, e.clientY - cardH - 14) : Math.min(window.innerHeight - cardH - 42, e.clientY + 18);
    setHoverPos({ x, y });
  }

  async function togglePinned() {
    const next = !pinned;
    setPinned(next);
    const patch: Record<string, any> = { popup_pinned: next };
    if (next) {
      const pos = await api.getCurrentWindowOuterPos();
      if (pos) {
        patch.popup_x = pos.x;
        patch.popup_y = pos.y;
      }
    }
    try {
      await api.updateConfig(patch);
      flashToast(next ? '已钉住查价窗位置与尺寸' : '已取消钉住（恢复跟随光标 · 保留窗口尺寸）');
    } catch {
      flashToast(next ? '已钉住查价窗' : '已取消钉住');
    }
  }

  return (
    <div class={`hud-shell ${rarityShellClass(parsed?.rarity)}`}>
      {/* Top compact draggable chrome bar (v2 exact chrome, fluidly scaled) */}
      <header class="hud-bar" data-tauri-drag-region>
        <div class="hud-brand">
          <svg class="hud-gem" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M8 1.5L14 8L8 14.5L2 8L8 1.5Z" stroke="currentColor" stroke-width="1.5" fill="rgba(216,168,90,0.18)" />
            <circle cx="8" cy="8" r="1.8" fill="currentColor" />
          </svg>
          <span class="hud-title">流放实验室</span>
          <button
            type="button"
            class={`hud-tag ${realm === 'cn' ? 'cn' : ''}`}
            title="点击切换 国际服 / 腾讯国服 并立即重查"
            onClick={() => {
              switchRealm(realm === 'cn' ? 'global' : 'cn');
            }}
          >
            {realm === 'cn' ? '腾讯国服' : '国际服'}
          </button>
          <span class="hud-mode">{capture.quick ? farmKey || '刷图' : priceKey || '查价'}</span>
        </div>

        <div class="hud-controls">
          <button
            type="button"
            class={`hud-mini-btn ${showPasteBox ? 'active' : ''}`}
            title={capture.quick ? '手动粘贴物品文本预览记账' : '手动粘贴物品文本查价'}
            onClick={() => setShowPasteBox((v) => !v)}
          >
            粘贴
          </button>
          <button
            type="button"
            class={`hud-icon-btn ${pinned ? 'pinned' : ''}`}
            title={pinned ? '已钉住浮窗位置（点击恢复跟随光标）' : '钉住浮窗当前位置（下次查价原位弹出）'}
            onClick={() => void togglePinned()}
          >
            📌
          </button>
          <button
            type="button"
            class="hud-mini-btn"
            title="返回主界面"
            onClick={() => api.showOverlayWindow('main', true).catch((err) => flashToast(`呼出主窗口失败：${String(err)}`))}
          >
            主界面
          </button>
          <button
            type="button"
            class="hud-icon-btn hud-close"
            title="关闭 (Esc)"
            onClick={() => api.hideOverlayWindow('price_popup')}
          >
            ✕
          </button>
        </div>
      </header>

      {/* Main scrollable HUD body */}
      <main class="hud-body">
        {showPasteBox && (
          <div class="hud-paste-box">
            <textarea
              class="hud-paste-ta"
              placeholder={capture.quick ? '在此粘贴一件物品的完整文本，仅预览记账，不查询市集…' : '粘贴游戏内 Ctrl+C 复制的物品文本。含词缀阶级时，正文按 T 级染色。'}
              value={manualInput}
              onInput={(e) => setManualInput((e.target as HTMLTextAreaElement).value)}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 5 }}>
              <button type="button" class="hud-btn" onClick={() => setShowPasteBox(false)}>
                取消
              </button>
              <button
                type="button"
                class="hud-btn hud-btn-gold paste-submit"
                disabled={!manualInput.trim()}
                onClick={() => {
                  if (manualInput.trim()) {
                    setShowPasteBox(false);
                    void handleClipboardText(manualInput, capture.quick, 'paste');
                  }
                }}
              >
                {capture.quick ? '预览记账' : '解析并查价'}
              </button>
            </div>
          </div>
        )}

        {!parsed ? (
          <div class="hud-empty">
            <div class="hud-empty-title">{capture.quick
              ? farmKey ? `悬停物品按 ${farmKey} 预览记账` : '粘贴物品文本预览记账'
              : priceKey ? `悬停物品按 ${priceKey} 查价` : '粘贴物品文本查价'}</div>
            <div class="hud-empty-sub">
              {capture.quick ? '预览不会查询市集。请核对地图、数量和单价，确认后才入账。'
                : '支持前后缀 T 级分组、EE2 伪抗性自动折叠、滚轮微调上下限、去噪 5 柱直方图与悬停看卖家中文装备卡'}
            </div>
            {errorMsg && <div class="trade-msg warn" role="alert">{errorMsg}</div>}
            {!showPasteBox && <button type="button" class="hud-btn hud-btn-gold" onClick={() => setShowPasteBox(true)}>
              {capture.quick ? '手动粘贴物品预览记账' : '手动粘贴物品文本查价'}
            </button>}
          </div>
        ) : (
          <>
            {/* 1) Compact Item Identity Header */}
            <section class="item-head">
              <div class="item-head-row">
                <div class="item-title-wrap">
                  <span class="item-title">
                    {parsed.name_cn || parsed.name || parsed.base_type_cn || parsed.base_type}
                  </span>
                  {parsed.base_type && parsed.base_type !== parsed.name && (
                    <span class="item-base-sub">{parsed.base_type_cn || parsed.base_type}</span>
                  )}
                </div>
                {parsed.trade2_category && (
                  <span class="meta-pill cyan">{parsed.item_class || parsed.trade2_category}</span>
                )}
              </div>

              <div class="item-meta-pills">
                {parsed.rarity && <span class="meta-pill gold">{parsed.rarity}</span>}
                {allows('ilvl') && parsed.ilvl > 0 && <span class="meta-pill mono">物等 {parsed.ilvl}</span>}
                {allows('quality') && parsed.quality > 0 && (
                  <button
                    type="button"
                    class={`meta-pill quality-pill ${parsed.quality >= 20 ? 'q-max' : 'q-pos'}`}
                    title="点击快速切换是否按品质筛选"
                    onClick={() => {
                      const next = !useQuality;
                      setUseQuality(next);
                      scheduleAutoSearch(modStates, { useQuality: next });
                    }}
                  >
                    品质 +{parsed.quality}%
                  </button>
                )}
                {allows('corrupted') && parsed.corrupted && <span class="meta-pill red">已腐化</span>}
                {(allows('rune_sockets') || allows('gem_sockets')) && parsed.sockets > 0 && <span class="meta-pill mono">{parsed.sockets} 孔</span>}
                {allows('dps') && (parsed.local_stats?.total_dps || 0) > 0 && (
                  <span class="meta-pill cyan mono">DPS {Math.round(parsed.local_stats!.total_dps)}</span>
                )}
                {allows('defence') && (parsed.local_stats?.energy_shield || 0) > 0 && (
                  <span class="meta-pill cyan mono">护盾 {Math.round(parsed.local_stats!.energy_shield)}</span>
                )}
                {allows('spirit') && (parsed.local_stats?.spirit || 0) > 0 && (
                  <span class="meta-pill violet mono">精魂 {Math.round(parsed.local_stats!.spirit)}</span>
                )}
                {allows('waystone') && parsed.waystone_tier > 0 && (
                  <span class="meta-pill gold mono">T{parsed.waystone_tier} 引路石</span>
                )}
              </div>

              {/* Waystone 4-metric bar */}
              {parsed.trade2_category === 'map.waystone' && parsed.waystone_stats && (
                <div class="ws-metrics-bar">
                  <span class={`ws-metric-pill ${parsed.waystone_stats.iir >= 20 ? 'hi-core' : ''}`}>
                    <span class="ws-mk">稀有度</span>
                    <strong class="mono">+{parsed.waystone_stats.iir}%</strong>
                  </span>
                  <span class={`ws-metric-pill ${parsed.waystone_stats.packsize >= 15 ? 'hi-core' : ''}`}>
                    <span class="ws-mk">怪群</span>
                    <strong class="mono">+{parsed.waystone_stats.packsize}%</strong>
                  </span>
                  <span class={`ws-metric-pill ${parsed.waystone_stats.rare_monsters >= 15 ? 'hi-core' : ''}`}>
                    <span class="ws-mk">稀有怪</span>
                    <strong class="mono">+{parsed.waystone_stats.rare_monsters}%</strong>
                  </span>
                  <span class="ws-metric-pill">
                    <span class="ws-mk">掉图</span>
                    <strong class="mono">+{parsed.waystone_stats.drop_chance}%</strong>
                  </span>
                </div>
              )}
            </section>

            {realm === configuredRealm && capture.realm === configuredRealm &&
              <FarmQuick key={parseId.current} realm={configuredRealm} text={capture.text} quick={capture.quick} />}

            {/* 2) EE2 Compact Filter Chips Bar */}
            <section class="ee2-chips">
              <button
                type="button"
                class={`qchip ${useBase ? 'active' : ''}`}
                onClick={() => {
                  const next = !useBase;
                  setUseBase(next);
                  scheduleAutoSearch(modStates, { useBase: next });
                }}
              >
                {allows('craft') ? '底材' : '类型'}: {criteria?.baseCn || '同分类'}
              </button>

              {allows('rarity') && <span class={`qchip ${rarityFilter ? 'active' : ''}`} style={{ paddingRight: 4 }}>
                <select
                  class="qchip-select"
                  value={rarityFilter}
                  onChange={(e) => {
                    const v = (e.target as HTMLSelectElement).value;
                    setRarityFilter(v);
                    scheduleAutoSearch(modStates, { rarityFilter: v });
                  }}
                >
                  {RARITY_OPTIONS.map((o) => (
                    <option key={o.val} value={o.val}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </span>}

              {allows('ilvl') && parsed.ilvl > 0 && (
                <span
                  class={`qchip ${useIlvl ? 'active' : ''}`}
                  onClick={(e) => {
                    if ((e.target as HTMLElement).tagName === 'INPUT') return;
                    const next = !useIlvl;
                    setUseIlvl(next);
                    scheduleAutoSearch(modStates, { useIlvl: next });
                  }}
                >
                  <span class="qchip-lbl">物等≥</span>
                  <input
                    class="qchip-num"
                    value={ilvlMin}
                    onInput={(e) => {
                      const v = (e.target as HTMLInputElement).value;
                      setIlvlMin(v);
                      setUseIlvl(true);
                      scheduleAutoSearch(modStates, { useIlvl: true, ilvlMin: v });
                    }}
                    onWheel={(e) => {
                      e.preventDefault();
                      const v = wheelAdjust(ilvlMin, e.deltaY, e.shiftKey, parsed.ilvl || 80);
                      setIlvlMin(v);
                      setUseIlvl(true);
                      scheduleAutoSearch(modStates, { useIlvl: true, ilvlMin: v });
                    }}
                  />
                </span>
              )}

              {allows('quality') && <span
                class={`qchip ${useQuality ? 'active' : ''}`}
                onClick={(e) => {
                  if (['INPUT', 'BUTTON'].includes((e.target as HTMLElement).tagName)) return;
                  const next = !useQuality;
                  setUseQuality(next);
                  scheduleAutoSearch(modStates, { useQuality: next });
                }}
              >
                <span class="qchip-lbl">品质≥</span>
                <input
                  class="qchip-num qchip-num-sm"
                  value={qualityMin}
                  placeholder="20"
                  onInput={(e) => {
                    const v = (e.target as HTMLInputElement).value;
                    setQualityMin(v);
                    setUseQuality(Boolean(v.trim()));
                    scheduleAutoSearch(modStates, { useQuality: Boolean(v.trim()), qualityMin: v });
                  }}
                  onWheel={(e) => {
                    e.preventDefault();
                    const v = wheelAdjust(qualityMin, e.deltaY, e.shiftKey, parsed.quality || 20);
                    setQualityMin(v);
                    setUseQuality(true);
                    scheduleAutoSearch(modStates, { useQuality: true, qualityMin: v });
                  }}
                />
                <button
                  type="button"
                  class={`qchip-preset ${useQuality && qualityMin === '20' ? 'on' : ''}`}
                  onClick={() => {
                    const on = !(useQuality && qualityMin === '20');
                    setUseQuality(on);
                    setQualityMin('20');
                    scheduleAutoSearch(modStates, { useQuality: on, qualityMin: '20' });
                  }}
                >
                  20
                </button>
              </span>}

              {Object.entries(extra).map(([key, val]) => (
                <span key={key} class={`qchip ${Number(val) > 0 ? 'active' : ''}`}>
                  <span class="qchip-lbl">{EXTRA_LABELS[key]}≥</span>
                  <input class="qchip-num" value={val} placeholder="不限" onInput={(e) => {
                    const next = { ...extra, [key]: (e.target as HTMLInputElement).value };
                    setExtra(next);
                    scheduleAutoSearch(modStates, { extra: next });
                  }} />
                </span>
              ))}

              {allows('corrupted') && <button
                type="button"
                class={`qchip ${corruptedOpt === 'true' ? 'active-red' : corruptedOpt === 'false' ? 'active-cyan' : ''}`}
                onClick={() => {
                  const next: 'any' | 'false' | 'true' =
                    corruptedOpt === 'any' ? 'false' : corruptedOpt === 'false' ? 'true' : 'any';
                  setCorruptedOpt(next);
                  scheduleAutoSearch(modStates, { corruptedOpt: next });
                }}
              >
                {corruptedOpt === 'any' ? '腐化不限' : corruptedOpt === 'false' ? '未腐化' : '已腐化'}
              </button>}

              <button
                type="button"
                class="qchip active-cyan"
                title="点击切换交易模式：全部在线 / 藏身处直购（离线可传送直购）/ 仅在线 / 含离线"
                onClick={() => {
                  const order: Array<'available' | 'securable' | 'online' | 'any'> = ['available', 'securable', 'online', 'any'];
                  const next = order[(order.indexOf(statusOpt) + 1) % order.length];
                  setStatusOpt(next);
                  scheduleAutoSearch(modStates, { status: next });
                }}
              >
                {statusLabelMap[statusOpt] || '全部在线'}
              </button>

              <button
                type="button"
                class={`qchip ${currencyIdx > 0 ? 'active' : ''}`}
                onClick={() => {
                  const nextIdx = (currencyIdx + 1) % CURRENCY_CYCLE.length;
                  setCurrencyIdx(nextIdx);
                  scheduleAutoSearch(modStates, { currency: CURRENCY_CYCLE[nextIdx].val });
                }}
              >
                {CURRENCY_CYCLE[currencyIdx].label}
              </button>

              {allows('dps') && (parsed.local_stats?.total_dps || 0) >= 80 && (
                <span
                  class={`qchip ${useDps ? 'active' : ''}`}
                  onClick={(e) => {
                    if ((e.target as HTMLElement).tagName === 'INPUT') return;
                    const next = !useDps;
                    setUseDps(next);
                    scheduleAutoSearch(modStates, { useDps: next });
                  }}
                >
                  <span class="qchip-lbl">DPS≥</span>
                  <input
                    class="qchip-num"
                    value={dpsMin}
                    onInput={(e) => {
                      const v = (e.target as HTMLInputElement).value;
                      setDpsMin(v);
                      setUseDps(true);
                      scheduleAutoSearch(modStates, { useDps: true, dpsMin: v });
                    }}
                    onWheel={(e) => {
                      e.preventDefault();
                      const v = wheelAdjust(dpsMin, e.deltaY, e.shiftKey, Math.round(parsed.local_stats?.total_dps || 300));
                      setDpsMin(v);
                      setUseDps(true);
                      scheduleAutoSearch(modStates, { useDps: true, dpsMin: v });
                    }}
                  />
                </span>
              )}

              {allows('defence') && (parsed.local_stats?.energy_shield || 0) >= 120 && (
                <span
                  class={`qchip ${useEs ? 'active' : ''}`}
                  onClick={(e) => {
                    if ((e.target as HTMLElement).tagName === 'INPUT') return;
                    const next = !useEs;
                    setUseEs(next);
                    scheduleAutoSearch(modStates, { useEs: next });
                  }}
                >
                  <span class="qchip-lbl">护盾≥</span>
                  <input
                    class="qchip-num"
                    value={esMin}
                    onInput={(e) => {
                      const v = (e.target as HTMLInputElement).value;
                      setEsMin(v);
                      setUseEs(true);
                      scheduleAutoSearch(modStates, { useEs: true, esMin: v });
                    }}
                  />
                </span>
              )}

              {allows('spirit') && (parsed.local_stats?.spirit || 0) >= 25 && (
                <span
                  class={`qchip ${useSpirit ? 'active' : ''}`}
                  onClick={(e) => {
                    if ((e.target as HTMLElement).tagName === 'INPUT') return;
                    const next = !useSpirit;
                    setUseSpirit(next);
                    scheduleAutoSearch(modStates, { useSpirit: next });
                  }}
                >
                  <span class="qchip-lbl">精魂≥</span>
                  <input
                    class="qchip-num"
                    value={spiritMin}
                    onInput={(e) => {
                      const v = (e.target as HTMLInputElement).value;
                      setSpiritMin(v);
                      setUseSpirit(true);
                      scheduleAutoSearch(modStates, { useSpirit: true, spiritMin: v });
                    }}
                  />
                </span>
              )}
            </section>

            {/* 3) Grouped Mod Checklist (v2 exact toolbar + Prefix/Suffix T-tier sections) */}
            {unifiedMods.length > 0 && (
              <section class="mods-panel">
                <div class="mods-toolbar">
                  <div class="toolbar-group">
                    <button type="button" class="mini-seg" onClick={() => applyQuickTier('strict')}>
                      精准全核
                    </button>
                    <button type="button" class="mini-seg" onClick={() => applyQuickTier('core2')}>
                      核心双轴
                    </button>
                    <button type="button" class="mini-seg" onClick={() => applyQuickTier('core1')}>
                      单核底价参考
                    </button>
                  </div>
                  <div class="toolbar-group">
                    <button type="button" class="mini-seg" onClick={() => scaleAllMods(0.8)}>80%</button>
                    <button type="button" class="mini-seg" onClick={() => scaleAllMods(0.9)}>90%</button>
                    <button type="button" class="mini-seg" onClick={() => scaleAllMods(1.0)}>原值</button>
                    <button type="button" class="mini-seg" onClick={() => scaleAllMods(null)}>清空值</button>
                    <button
                      type="button"
                      class={`mini-seg ${autoQuery && !capture.quick ? 'auto-on' : ''}`}
                      disabled={capture.quick}
                      title={capture.quick ? '记账预览不自动查询市集' : undefined}
                      onClick={() => {
                        if (autoQuery && debounceRef.current !== null) clearResults();
                        if (!autoQuery) triggerSearchNow();
                        setAutoQuery(!autoQuery);
                      }}
                    >
                      自动查:{autoQuery && !capture.quick ? '开' : '关'}
                    </button>
                  </div>
                </div>

                <div class="mods-list">
                  {modSections.map((grp) => (
                    <div key={grp.sec} class="mod-group" style={MOD_TINTS[grp.sec]}>
                      <div class="mod-group-sep">{grp.label}</div>
                      {grp.items.map((m) => {
                        const st = modStates[m.uid] || { selected: false, min: '', max: '' };
                        const canMatch = Boolean(m.stat_id);
                        const badge = modDisplay(m);
                        return (
                          <div
                            key={m.uid}
                            style={badge.style}
                            class={`mod-row ${st.selected ? 'checked' : ''} ${m.isPseudo ? 'pseudo-row' : ''} ${!canMatch ? 'disabled' : ''}`}
                            onClick={(e) => {
                              if (!canMatch || (e.target as HTMLElement).tagName === 'INPUT') return;
                              const next = { ...modStates, [m.uid]: { ...st, selected: !st.selected } };
                              setModStates(next);
                              scheduleAutoSearch(next);
                            }}
                          >
                            <input
                              type="checkbox"
                              class="mod-chk"
                              disabled={!canMatch}
                              checked={st.selected}
                              onChange={(e) => {
                                const next = {
                                  ...modStates,
                                  [m.uid]: { ...st, selected: (e.target as HTMLInputElement).checked },
                                };
                                setModStates(next);
                                scheduleAutoSearch(next);
                              }}
                            />
                            <span class={`tbadge ${badgeClass(m, Boolean(badge.tier))}`}>
                              {badge.source}{badge.tier && <span class="mod-tier">{badge.tier}</span>}
                            </span>
                            <span class="mod-txt" title={[m.display_cn, m.source_hint || (!canMatch && '未匹配该分类的市集词缀，仅展示原文')].filter(Boolean).join('\n')}>
                              {m.display_cn}
                            </span>
                            {canMatch && !optionOnly(m) && (
                              <span class="mod-bounds" onClick={(e) => e.stopPropagation()}>
                                <input
                                  class="bound-inp"
                                  placeholder="下限"
                                  value={st.min}
                                  title="滚轮±1，Shift+滚轮±5"
                                  onInput={(e) => {
                                    const next = {
                                      ...modStates,
                                      [m.uid]: { ...st, selected: true, min: (e.target as HTMLInputElement).value },
                                    };
                                    setModStates(next);
                                    scheduleAutoSearch(next);
                                  }}
                                  onWheel={(e) => {
                                    e.preventDefault();
                                    const v = wheelAdjust(st.min, e.deltaY, e.shiftKey, m.roll_val ?? 0);
                                    const next = { ...modStates, [m.uid]: { ...st, selected: true, min: v } };
                                    setModStates(next);
                                    scheduleAutoSearch(next);
                                  }}
                                />
                                <span class="bound-sep">-</span>
                                <input
                                  class="bound-inp"
                                  placeholder="上限"
                                  value={st.max}
                                  onInput={(e) => {
                                    const next = {
                                      ...modStates,
                                      [m.uid]: { ...st, selected: true, max: (e.target as HTMLInputElement).value },
                                    };
                                    setModStates(next);
                                    scheduleAutoSearch(next);
                                  }}
                                  onWheel={(e) => {
                                    e.preventDefault();
                                    const v = wheelAdjust(st.max, e.deltaY, e.shiftKey, m.roll_val ?? 0);
                                    const next = { ...modStates, [m.uid]: { ...st, selected: true, max: v } };
                                    setModStates(next);
                                    scheduleAutoSearch(next);
                                  }}
                                />
                              </span>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* 4) Compact Trade Results Panel (v2 exact 4-col summary + inline teal histogram + 1-line sell strip + 6-col table) */}
            <section class="trade-panel">
              {searching && <div class="trade-loading-bar" />}

              {/* 0ms Instant Market Quote Strip */}
              {instant && (
                <div class="ref-quote-line" title={[marketInfo(market), instant.quote].filter(Boolean).join('\n')}>
                  <span>
                    {market?.stale || instant.stale ? '旧缓存估价' : '行情估价'} · {instant.name}
                    {instant.stack > 1 ? ` ×${instant.stack}` : ''}
                  </span>
                  <strong class="mono">
                    {instant.divine >= 0.5
                      ? `${instant.divine.toFixed(2)} D (${Math.round(instant.exalted)}E)`
                      : `${instant.exalted.toFixed(1)} E (${instant.chaos.toFixed(1)}C)`}
                  </strong>
                </div>
              )}

              {/* Summary + Inline 5-Bar Teal Histogram on ONE row */}
              {summary && (
                <div class={`summary-row ${!summary.histogram?.length ? 'three-col' : ''}`}>
                  <div class="stat-cell">
                    <div class="stat-lbl">在售最低</div>
                    <div class="stat-val">{minFmt.main}</div>
                    <div class="stat-sub">{minFmt.sub || ' '}</div>
                  </div>
                  <div class="stat-cell">
                    <div class="stat-lbl">中位均价</div>
                    <div class="stat-val">{medFmt.main}</div>
                    <div class="stat-sub">{medFmt.sub || ' '}</div>
                  </div>
                  <div class="stat-cell">
                    <div class="stat-lbl">在线同款</div>
                    <div class="stat-val cyan">{result?.total ?? summary.total_listings ?? 0}</div>
                    <div class="stat-sub">{statusLabelMap[statusOpt] || '全部在线'}</div>
                  </div>
                  {Array.isArray(summary.histogram) && summary.histogram.length > 0 && (
                    <div class="hist-wrap" title="去噪价格分布直方图">
                      {summary.histogram.map((b: any, bi: number) => (
                        <div key={bi} class="hist-col" title={`${b.label}: ${b.count} 条`}>
                          <div class="hist-bar-track">
                            <div
                              class="hist-bar"
                              style={{ height: `${Math.max(14, Math.min(100, Math.round(b.pct || 0)))}%` }}
                            />
                          </div>
                          <span class="hist-lbl">{String(b.label || '').replace(/\s+/g, '')}</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* 1-Line 3-Pill Sell Advice Strip (click copies ~b/o) */}
              {summary && (summary.sell_fast || summary.sell_normal || summary.sell_patient) && (
                <div class="sell-strip">
                  {[summary.sell_fast, summary.sell_normal, summary.sell_patient]
                    .filter(Boolean)
                    .map((tier: any, ti: number) => (
                      <button
                        key={ti}
                        type="button"
                        class="sell-pill"
                        title={`点击复制市集标价：${tier.note}`}
                        onClick={() => copyText(tier.note || tier.price, `已复制标价：${tier.note || tier.price}`)}
                      >
                        <span>{tier.label}</span>
                        <strong>{tier.price}</strong>
                      </button>
                    ))}
                </div>
              )}

              {summary?.denoise_warning && (
                <div class="denoise-line">⚠ {summary.denoise_warning}</div>
              )}

              {errorMsg && <div class="trade-msg warn">{errorMsg}</div>}
              {!errorMsg && result?.warning && <div class="trade-msg warn">{result.warning}</div>}

              {!errorMsg && result && listings.length === 0 && !searching && (
                <div class="trade-msg">
                  当前条件暂无在售挂单，可点上方「核心双轴」/「单核底价参考」或滚动降低下限重查。
                </div>
              )}

              {/* Dense 6-Column Tabular Listings Table */}
              {listings.length > 0 && (
                <>
                  <div class="listings-table-head">
                    <span>价格</span>
                    <span>折算</span>
                    <span>属性 (悬停看详情)</span>
                    <span style={{ textAlign: 'right' }}>上架</span>
                    <span>卖家</span>
                    <span style={{ textAlign: 'right' }}>购买</span>
                  </div>
                  <div class="listings-rows" onMouseLeave={() => setHoveredRow(null)}>
                    {listings.map((row) => {
                      const trade = action(row);
                      const age = formatAge(row.indexed);
                      const card = row.item_card || {};
                      const { allows: cardAllows, props } = listingInfo(card, criteria?.category);
                      const eqStr =
                        row.divine_eq >= 0.9
                          ? `${row.divine_eq >= 10 ? row.divine_eq.toFixed(1) : row.divine_eq.toFixed(2)}D`
                          : row.exalted_eq > 0 ? `${Math.round(row.exalted_eq)}E` : '--';
                      return (
                        <div
                          key={row.id}
                          class={`listing-row ${row.suspect ? 'suspect' : ''} ${hoveredRow?.id === row.id ? 'inspecting' : ''}`}
                          onMouseEnter={(e) => handleRowMouseMove(e as any, row)}
                          onMouseMove={(e) => handleRowMouseMove(e as any, row)}
                        >
                          <span class="l-price">
                            {row.price_amount} {formatShortCurrency(row.price_currency)}
                          </span>
                          <span class="l-eq">{eqStr}</span>
                          <span class="l-specs">
                            {cardAllows('ilvl') && card.ilvl > 0 && `物等${card.ilvl} `}
                            {cardAllows('quality') && card.quality > 0 && (
                              <span class={`l-qual ${card.quality >= 20 ? 'q-max' : ''}`}>品{card.quality}</span>
                            )}{' '}
                            {props.slice(0, 2).join(' · ')}
                            {cardAllows('corrupted') && card.corrupted && <span class="corr-dot"> 腐</span>}
                            {row.suspect && <span class="corr-dot"> 疑压价</span>}
                          </span>
                          <span class={`l-age ${age.cls}`}>{age.text}</span>
                          <span class="l-acct" title={row.account}>
                            {row.account || '匿名'}
                          </span>
                          <button
                            type="button"
                            class={`buy-btn ${row.is_instant ? '' : 'whisper'}`}
                            title={trade.title}
                            disabled={trade.disabled}
                            onClick={trade.onClick}
                            onKeyDown={trade.onKeyDown}
                          >
                            {trade.label}
                          </button>
                        </div>
                      );
                    })}
                  </div>
                </>
              )}
            </section>
          </>
        )}
      </main>

      {showAi && parsed && <PriceAiDialog item={parsed} close={() => setShowAi(false)} />}
      {/* Sticky Compact Action Footer (v2 exact 36px footer) */}
      <footer class="hud-foot">
        <div class="hud-foot-left">
          <button
            type="button"
            class="hud-btn hud-btn-gold"
            disabled={searching || !parsed}
            onClick={() => triggerSearchNow()}
          >
            {searching ? '查询中...' : '🔍 重查同款'}
          </button>
          <button type="button" class="hud-btn" disabled={!parsed?.trade2_category}
            title="可选：选择本机模型并确认本次匿名属性" onClick={() => setShowAi(true)}>
            AI 解读
          </button>
          <button
            type="button"
            class="hud-btn"
            title="带入当前装备与勾选词缀至游戏内中文市集"
            onClick={() => void openInChineseMarket()}
          >
            ⚖ 中文市集
          </button>
          <button
            type="button"
            class="hud-btn"
            title="打开当前区服官方市集 · Shift 点击用浏览器打开"
            onClick={(e) => void api.openMarketPortal(realm, result, e.shiftKey).catch(err => flashToast(String(err)))}
          >
            官盘 ↗
          </button>
        </div>
        <span class="hud-foot-hint">Esc 关</span>
      </footer>

      {/* Floating Authentic PoE2 Native Item Tooltip Hovercard */}
      {hoveredRow?.item_card && (
        <div
          class={`listing-hovercard ${
            hoveredRow.item_card.rarity === 'unique'
              ? 'hc-r-unique'
              : hoveredRow.item_card.rarity === 'magic'
              ? 'hc-r-magic'
              : ''
          }`}
          style={{ left: `${hoverPos.x}px`, top: `${hoverPos.y}px` }}
        >
          <div class="hc-head">
            <div style={{ minWidth: 0, flex: 1 }}>
              <div
                class={`hc-name ${
                  hoveredRow.item_card.rarity === 'unique'
                    ? 'hc-n-unique'
                    : hoveredRow.item_card.rarity === 'magic'
                    ? 'hc-n-magic'
                    : ''
                }`}
              >
                {hoveredRow.item_name_cn || hoveredRow.item_type_cn}
              </div>
              {hoveredRow.item_name_cn && hoveredRow.item_type_cn && hoveredRow.item_name_cn !== hoveredRow.item_type_cn && (
                <div class="hc-base">{hoveredRow.item_type_cn}</div>
              )}
            </div>
            <div class="hc-price">
              <span>
                {hoveredRow.price_amount} {formatShortCurrency(hoveredRow.price_currency)}
              </span>
              {(hoveredRow.divine_eq >= 0.9 || hoveredRow.exalted_eq > 0) && <span class="hc-price-sub">
                ≈ {hoveredRow.divine_eq >= 0.9 ? `${hoveredRow.divine_eq} D` : `${Math.round(hoveredRow.exalted_eq)} E`}
              </span>}
            </div>
          </div>

          <div class="hc-meta">
            {hoverAllows('ilvl') && hoveredRow.item_card.ilvl > 0 && <span>物等 {hoveredRow.item_card.ilvl}</span>}
            {hoverAllows('quality') && hoveredRow.item_card.quality > 0 && <span class="hc-qual">品质 +{hoveredRow.item_card.quality}%</span>}
            {hoverAllows('craft') && hoveredRow.item_card.open_prefixes != null && hoveredRow.item_card.open_suffixes != null && (
              <span class="hc-affix-tag">
                空前 {hoveredRow.item_card.open_prefixes} · 空后 {hoveredRow.item_card.open_suffixes}
              </span>
            )}
            {hoverAllows('corrupted') && hoveredRow.item_card.corrupted && <span style={{ color: '#f87171', fontWeight: 700 }}>已腐化</span>}
          </div>

          {hoverProps.length > 0 && (
            <div class="hc-props">
              {hoverProps.map((p, pi) => (
                <span key={pi} class="hc-prop-pill">
                  {p}
                </span>
              ))}
            </div>
          )}

          <div class="hc-mods">
            {hoverMods.map((md, i) => {
              const badge = modDisplay(md);
              return (
                <div key={i} class="hc-mod-row" style={badge.style}>
                  <span class="hc-tb">
                    {badge.source}{badge.tier && <span class="mod-tier">{badge.tier}</span>}
                  </span>
                  <span>{md.cn || md.en}</span>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {toastMsg && <div class="hud-toast" role="status">{toastMsg}</div>}

      {/* Tactile bottom-right resize grip (auto-scales & remembers size; double-click resets default 520x640) */}
      <div
        class="hud-resize-grip"
        title="拖拽调整窗口大小（按钮与字体自动缩放并记忆 · 双击恢复默认尺寸）"
        onMouseDown={(e) => {
          if (e.button !== 0) return;
          e.preventDefault();
          void api.startCurrentWindowResize('SouthEast');
        }}
        onDblClick={(e) => {
          e.preventDefault();
          void api.resetPricePopupSize().then(() => flashToast('已恢复查价窗口默认尺寸 (520×640)'));
        }}
      />
    </div>
  );
}
