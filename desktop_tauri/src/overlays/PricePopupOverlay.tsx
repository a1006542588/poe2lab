import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { marketInfo, quoteInfo, useOverlayConfig, useRealmMarket } from '../state/realmMarket';
import { EXTRA_LABELS, itemCriteria, TABLET_USES, tradeFeatures } from './tradeCategories';
import { PriceAiDialog } from './PriceAiDialog';
import type { ParsedClipboardItem, ParsedModLine, Realm } from '../types/ipc';
import '../styles/price_popup.css';

interface ModEntry {
  uid: string;
  section: 'pseudo' | 'implicit' | 'fractured' | 'prefix' | 'suffix' | 'other';
  isPseudo?: boolean;
  stat_id?: string | null;
  clean: string;
  display_cn: string;
  kind: string;
  affix?: string | null;
  tier?: number | null;
  roll_val?: number | null;
  value_grade: string;
  affinity?: any;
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

function rarityCnToTrade(r: string): string {
  switch (r) {
    case '传奇':
      return 'unique';
    case '稀有':
      return 'rare';
    case '魔法':
      return 'magic';
    case '普通':
      return 'normal';
    default:
      return '';
  }
}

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
  if (c.startsWith('ch')) return '混沌';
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

function scaleModMin(rollVal: number | null | undefined, factor: number, isAffinity?: boolean): string {
  if (rollVal == null || isAffinity) return '';
  if (Number.isInteger(rollVal) && Math.abs(rollVal) <= 6 && factor >= 0.75) {
    return String(rollVal);
  }
  const v = rollVal > 0 ? Math.max(1, Math.floor(rollVal * factor)) : Math.ceil(rollVal * (2 - factor));
  return String(v);
}

function modSelectPriority(m: ModEntry): number {
  if (m.affinity) return 0;
  if (m.kind === 'fractured') return 1;
  if (m.value_grade === 'S') return 2;
  if (m.isPseudo) return 2.5;
  if (m.value_grade === 'A') return 3;
  if (m.value_grade === 'B') return 4;
  return 5;
}

function buildUnifiedMods(item: ParsedClipboardItem): ModEntry[] {
  if (!tradeFeatures(item.trade2_category)('mods')) return [];
  const seen = new Set<string>();
  const rawList: ParsedModLine[] = [];
  for (const m of [...(item.enchants || []), ...(item.implicits || []), ...(item.explicits || [])]) {
    const k = `${m.kind}|${m.clean}`;
    if (!seen.has(k)) {
      seen.add(k);
      rawList.push(m);
    }
  }

  const out: ModEntry[] = [];

  // EE2 Pseudo Resistance Folding: if item has 2+ elemental resistances, add a 1-click Total Elemental Resistance pseudo line!
  let eleResSum = 0;
  let eleResCount = 0;
  for (const m of rawList) {
    const low = `${m.display_cn || ''} ${m.clean}`.toLowerCase();
    const isAllEle = low.includes('所有元素抗性') || low.includes('all elemental resistances');
    const isSingleEle =
      low.includes('火焰抗性') ||
      low.includes('冰霜抗性') ||
      low.includes('闪电抗性') ||
      low.includes('fire resistance') ||
      low.includes('cold resistance') ||
      low.includes('lightning resistance');
    if (m.roll_val && m.roll_val > 0) {
      if (isAllEle) {
        eleResSum += m.roll_val * 3;
        eleResCount += 2;
      } else if (isSingleEle) {
        eleResSum += m.roll_val;
        eleResCount += 1;
      }
    }
  }
  if (eleResCount >= 2 && eleResSum >= 30 && item.rarity !== '通货' && item.trade2_category !== 'map.waystone' && item.trade2_category !== 'map.tablet') {
    out.push({
      uid: 'pseudo_total_ele_res',
      section: 'pseudo',
      isPseudo: true,
      stat_id: 'pseudo.pseudo_total_elemental_resistance',
      clean: `+#% total Elemental Resistance`,
      display_cn: `+${Math.round(eleResSum)}% 总元素抗性（自动汇总）`,
      kind: 'pseudo',
      affix: null,
      tier: null,
      roll_val: Math.round(eleResSum),
      value_grade: eleResSum >= 70 ? 'A' : 'B',
    });
  }

  rawList.forEach((m, idx) => {
    let section: ModEntry['section'] = 'other';
    if (m.kind === 'implicit' || m.kind === 'enchant') section = 'implicit';
    else if (m.kind === 'fractured') section = 'fractured';
    else if (m.affix === 'prefix') section = 'prefix';
    else if (m.affix === 'suffix') section = 'suffix';
    out.push({
      uid: `m_${idx}_${m.clean}`,
      section,
      stat_id: m.stat_id,
      clean: m.clean,
      display_cn: m.display_cn || m.clean,
      kind: m.kind,
      affix: m.affix,
      tier: m.tier,
      roll_val: m.roll_val,
      value_grade: m.value_grade,
      affinity: m.affinity,
    });
  });

  const secOrder: Record<ModEntry['section'], number> = {
    pseudo: 0,
    implicit: 1,
    fractured: 2,
    prefix: 3,
    suffix: 4,
    other: 5,
  };
  out.sort((a, b) => {
    const so = secOrder[a.section] - secOrder[b.section];
    if (so !== 0) return so;
    return (a.tier ?? 99) - (b.tier ?? 99);
  });

  return out;
}

const SECTION_LABELS: Record<ModEntry['section'], string> = {
  pseudo: 'EE2 综合伪词缀（自动折算）',
  implicit: '基底 / 附魔词缀',
  fractured: '破裂锁词（高价值）',
  prefix: '前缀词缀（按 T 级排序）',
  suffix: '后缀词缀（按 T 级排序）',
  other: '其他词缀',
};

export function PricePopupOverlay() {
  const config = useOverlayConfig();
  return config && <PricePopup configuredRealm={config.realm} />;
}

function PricePopup({ configuredRealm }: { configuredRealm: Realm }) {
  const [realm, setRealm] = useState<Realm>(configuredRealm);
  const { market } = useRealmMarket(realm);
  const [pinned, setPinned] = useState(false);
  const [autoQuery, setAutoQuery] = useState(true);
  const [statusOpt, setStatusOpt] = useState<'available' | 'securable' | 'online' | 'any'>(realm === 'cn' ? 'securable' : 'available');
  const [currencyIdx, setCurrencyIdx] = useState(0);

  const [parsed, setParsed] = useState<ParsedClipboardItem | null>(null);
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
  const allows = tradeFeatures(parsed?.trade2_category || '');

  const [searching, setSearching] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [toastMsg, setToastMsg] = useState('');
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
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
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
    setToastMsg('');
    const status = next === 'cn' ? 'securable' : 'available';
    setStatusOpt(status);
    if (parsed) triggerSearchNow(modStates, { realm: next, status });
  }

  useLayoutEffect(() => {
    configRealmRef.current = configuredRealm;
    switchRealm(configuredRealm);
  }, [configuredRealm]);

  function flashToast(msg: string) {
    setToastMsg(msg);
    window.setTimeout(() => setToastMsg((cur) => (cur === msg ? '' : cur)), 1800);
  }

  const unifiedMods: ModEntry[] = useMemo(() => (parsed ? buildUnifiedMods(parsed) : []), [parsed]);

  function initItemState(item: ParsedClipboardItem, activeRealm: Realm) {
    setParsed(item);
    clearResults();

    const { unique: isUnique, currency: isCurrency, waystone: isWaystone, tablet: isTablet,
      craft: isCraftBase, gem, useBase: nextUseBase, extra: nextExtra, allows: can } = itemCriteria(item);
    const autoQuality = can('quality') && ((gem && item.quality > 0) || item.quality > 20);
    const nextRarity = !can('rarity') || isCraftBase ? '' : rarityCnToTrade(item.rarity);
    const nextUseIlvl = isCraftBase;
    const nextIlvlMin = item.ilvl >= 75 ? String(item.ilvl) : '';
    const nextQualityMin = item.quality > 0 ? String(item.quality) : '';
    const nextCorrupted: 'any' | 'false' | 'true' = can('corrupted') && item.corrupted ? 'true' : 'any';

    const dpsVal = item.local_stats?.total_dps || 0;
    const nextUseDps = can('dps') && dpsVal >= 220 && !isUnique;
    const nextDpsMin = dpsVal > 0 ? String(Math.floor(dpsVal * 0.88)) : '';
    const esVal = item.local_stats?.energy_shield || 0;
    const nextUseEs = can('defence') && esVal >= 250 && !isUnique;
    const nextEsMin = esVal > 0 ? String(Math.floor(esVal * 0.88)) : '';
    const spiVal = item.local_stats?.spirit || 0;
    const nextUseSpirit = can('spirit') && spiVal >= 35 && !isUnique;
    const nextSpiritMin = spiVal > 0 ? String(Math.floor(spiVal * 0.9)) : '';

    setCurrencyIdx(0);
    setStatusOpt(activeRealm === 'cn' ? 'securable' : 'available');
    setUseBase(nextUseBase);
    setRarityFilter(nextRarity);
    setUseIlvl(nextUseIlvl);
    setIlvlMin(nextIlvlMin);
    setUseQuality(autoQuality);
    setQualityMin(nextQualityMin);
    setCorruptedOpt(nextCorrupted);
    setUseDps(nextUseDps);
    setDpsMin(nextDpsMin);
    setUseEs(nextUseEs);
    setEsMin(nextEsMin);
    setUseSpirit(nextUseSpirit);
    setSpiritMin(nextSpiritMin);
    setExtra(nextExtra);

    const mods = buildUnifiedMods(item);
    const maxAuto = isTablet ? 2 : 3;
    const ranked = mods
      .filter((m) => {
        if (!m.stat_id || isCurrency || isWaystone || m.isPseudo) return false;
        if (m.affinity || isTablet) return true;
        return !isUnique && (m.value_grade === 'S' || m.value_grade === 'A' || m.kind === 'fractured');
      })
      .sort((a, b) => modSelectPriority(a) - modSelectPriority(b));
    const pickSet = new Set(ranked.slice(0, maxAuto).map((m) => m.uid));

    const nextStates: Record<string, ModState> = {};
    for (const m of mods) {
      nextStates[m.uid] = {
        selected: pickSet.has(m.uid),
        min: scaleModMin(m.roll_val, 0.85, Boolean(m.affinity)),
        max: '',
      };
    }
    setModStates(nextStates);

    if (!isCurrency || !item.instant_price || activeRealm !== configRealmRef.current) {
      void runSearchWith(
        item,
        mods,
        nextStates,
        {
          realm: activeRealm,
          status: activeRealm === 'cn' ? 'securable' : 'available',
          currency: '',
          useBase: nextUseBase,
          rarityFilter: nextRarity,
          useIlvl: nextUseIlvl,
          ilvlMin: nextIlvlMin,
          useQuality: autoQuality,
          qualityMin: nextQualityMin,
          corruptedOpt: nextCorrupted,
          useDps: nextUseDps,
          dpsMin: nextDpsMin,
          useEs: nextUseEs,
          esMin: nextEsMin,
          useSpirit: nextUseSpirit,
          spiritMin: nextSpiritMin,
          extra: nextExtra,
        },
      );
    }
  }

  async function handleClipboardText(txt: string) {
    if (!txt.trim()) return;
    const request = ++parseId.current;
    clearResults();
    try {
      const p = await api.parseClipboardItem(txt);
      if (request !== parseId.current) return;
      if (p?.ok) {
        initItemState(p, realmRef.current);
      } else {
        setParsed(null);
        setErrorMsg(p?.error || '未识别到有效的《流放之路 2》物品文本');
      }
    } catch (err: any) {
      if (request !== parseId.current) return;
      setErrorMsg(`解析装备文本失败：${String(err)}`);
    }
  }

  useEffect(() => {
    let mounted = true;
    api.getLastPriceCheck().then((payload) => {
      if (mounted && !parseId.current && payload?.raw_text) {
        void handleClipboardText(payload.raw_text);
      }
    }).catch(() => {});

    let unlisten: (() => void) | null = null;
    listenEvent<{ raw_text: string }>('price-check-request', (payload) => {
      if (mounted && payload?.raw_text) {
        void handleClipboardText(payload.raw_text);
      }
    }).then((fn) => {
      if (mounted) unlisten = fn;
      else fn();
    });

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
      if (debounceRef.current) window.clearTimeout(debounceRef.current);
      if (unlisten) unlisten();
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  async function runSearchWith(
    item: ParsedClipboardItem,
    mods: ModEntry[],
    mStates: Record<string, ModState>,
    opts: {
      realm: Realm;
      status: string;
      currency: string;
      useBase: boolean;
      rarityFilter: string;
      useIlvl: boolean;
      ilvlMin: string;
      useQuality: boolean;
      qualityMin: string;
      corruptedOpt: 'any' | 'false' | 'true';
      useDps: boolean;
      dpsMin: string;
      useEs: boolean;
      esMin: string;
      useSpirit: boolean;
      spiritMin: string;
      extra: Record<string, string>;
    },
  ) {
    const filters = mods
      .filter((m) => mStates[m.uid]?.selected && m.stat_id)
      .map((m) => {
        const st = mStates[m.uid];
        return {
          id: m.stat_id!,
          min: st.min.trim() !== '' && Number.isFinite(Number(st.min)) ? Number(st.min) : undefined,
          max: st.max.trim() !== '' && Number.isFinite(Number(st.max)) ? Number(st.max) : undefined,
        };
      });

    const { tablet_uses, ...numeric } = opts.extra;
    if (item.trade2_category === 'map.tablet' && Number(tablet_uses) > 0) {
      filters.push({ id: TABLET_USES, min: Number(tablet_uses), max: undefined });
    }
    const isUnique = item.rarity === '传奇';
    const isCn = opts.realm === 'cn';
    const queryName = isUnique ? (isCn ? item.name_cn || item.name : item.name_en || item.name) : undefined;
    const queryType = opts.useBase
      ? item.trade2_category === 'map.tablet'
        ? isCn
          ? item.tablet_canonical_cn || item.base_type_cn || item.base_type
          : item.tablet_canonical_en || item.base_type_en || item.base_type
        : isCn
        ? item.base_type_cn || item.base_type
        : item.base_type_en || item.base_type
      : undefined;

    const params: Record<string, any> = {
      realm: opts.realm,
      status: opts.status,
      price_currency: opts.currency || undefined,
      item_name: queryName,
      item_type: queryType,
      item_category: item.trade2_category,
      category: !opts.useBase && item.trade2_category ? item.trade2_category : undefined,
      rarity: opts.rarityFilter || undefined,
      ilvl_min: opts.useIlvl && opts.ilvlMin ? Number(opts.ilvlMin) : undefined,
      quality_min: opts.useQuality && opts.qualityMin ? Number(opts.qualityMin) : undefined,
      corrupted: opts.corruptedOpt !== 'any' ? opts.corruptedOpt : undefined,
      dps_min: opts.useDps && opts.dpsMin ? Number(opts.dpsMin) : undefined,
      es_min: opts.useEs && opts.esMin ? Number(opts.esMin) : undefined,
      spirit_min: opts.useSpirit && opts.spiritMin ? Number(opts.spiritMin) : undefined,
      ...Object.fromEntries(Object.entries(numeric).filter(([, val]) => Number(val) > 0).map(([key, val]) => [key, Number(val)])),
      stat_groups: filters.length ? [{ type: 'and', filters }] : [],
    };

    if (realmRef.current !== opts.realm) return;
    const request = ++searchId.current;
    setSearching(true);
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

  function currentOpts(overrides?: Partial<{
    realm: Realm;
    status: 'available' | 'securable' | 'online' | 'any';
    currency: string;
    useBase: boolean;
    rarityFilter: string;
    useIlvl: boolean;
    ilvlMin: string;
    useQuality: boolean;
    qualityMin: string;
    corruptedOpt: 'any' | 'false' | 'true';
    useDps: boolean;
    dpsMin: string;
    useEs: boolean;
    esMin: string;
    useSpirit: boolean;
    spiritMin: string;
    extra: Record<string, string>;
  }>) {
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
    if (!parsed || !autoQuery) return;
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
    const ms = nextModStates || modStates;
    const opts = currentOpts(optOverrides);
    debounceRef.current = window.setTimeout(() => {
      void runSearchWith(parsed, unifiedMods, ms, opts);
    }, 320);
  }

  function triggerSearchNow(nextModStates?: Record<string, ModState>, optOverrides?: Parameters<typeof currentOpts>[0]) {
    if (!parsed) return;
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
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
        min: scaleModMin(m.roll_val, scale, Boolean(m.affinity)),
        max: '',
      };
    }
    setModStates(next);
    if (mode !== 'clear') triggerSearchNow(next);
  }

  function scaleAllMods(factor: number | null) {
    const next: Record<string, ModState> = { ...modStates };
    for (const m of unifiedMods) {
      const cur = next[m.uid] || { selected: false, min: '', max: '' };
      if (factor === null) {
        next[m.uid] = { ...cur, min: '', max: '' };
      } else if (m.roll_val != null && !m.affinity) {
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

  async function handleBuyRow(row: any) {
    if (row.is_instant && row.hideout_token) {
      try {
        const res = await api.trade2TeleportHideout(realm, row.hideout_token);
        if (res?.ok) {
          flashToast(res.message || '⚡ 已触发藏身处直购传送！请切回游戏确认传送购买');
          return;
        }
        const errText = res?.error || '藏身处直购传送失败';
        if (row.whisper) {
          await copyText(row.whisper, `${errText}（已为您复制密语备用）`);
        } else {
          flashToast(errText);
        }
        return;
      } catch (err: any) {
        flashToast(`传送直购失败：${String(err)}`);
        return;
      }
    }
    await copyText(
      row.whisper || `@${row.account} Hi, I would like to buy your ${row.item_name_en || row.item_type_en}`,
      `已复制交易密语：${row.account || '卖家'}`,
    );
  }

  async function openInChineseMarket() {
    if (!parsed) {
      await api.showOverlayWindow('market_overlay', true);
      return;
    }
    const payload = {
      ts: Date.now(),
      realm,
      item_name: parsed.rarity === '传奇' ? (parsed.name_cn || parsed.name) : '',
      item_type: useBase ? itemCriteria(parsed).baseCn : '',
      category: parsed.trade2_category,
      extra: { ...extra, dps_min: useDps ? dpsMin : '', es_min: useEs ? esMin : '', spirit_min: useSpirit ? spiritMin : '' },
      rarity: rarityFilter,
      ilvl_min: useIlvl && ilvlMin ? ilvlMin : '',
      quality_min: useQuality && qualityMin ? qualityMin : '',
      corrupted: corruptedOpt === 'any' ? '' : corruptedOpt,
      mods: unifiedMods
        .filter((m) => modStates[m.uid]?.selected && m.stat_id)
        .map((m) => ({
          id: m.stat_id!,
          cn: m.display_cn,
          en: m.clean,
          t: m.kind,
          min: modStates[m.uid]?.min || '',
          max: modStates[m.uid]?.max || '',
        })),
    };
    try {
      localStorage.setItem('poe2lab_market_handoff_v1', JSON.stringify(payload));
    } catch {}
    await api.showOverlayWindow('market_overlay', true);
    flashToast('已带入筛选条件至中文市集');
  }

  // Group mods by section for authentic v2 section headers
  const modSections = useMemo(() => {
    const order: ModEntry['section'][] = ['pseudo', 'implicit', 'fractured', 'prefix', 'suffix', 'other'];
    return order
      .map((sec) => ({
        sec,
        label: SECTION_LABELS[sec],
        items: unifiedMods.filter((m) => m.section === sec),
      }))
      .filter((g) => g.items.length > 0);
  }, [unifiedMods]);

  const summary = result?.summary;
  const listings: any[] = result?.listings || [];
  const d2e = result?.d2e;
  // The parser uses the main window's realm. Only take its item identity, not its prices.
  const instant = useMemo(() => {
    const quote = parsed?.instant_price;
    if (!quote || !market?.available) return null;
    const row = market.items.find((it) => (quote.name_en && it.name_en === quote.name_en) || (quote.name_cn && it.name_cn === quote.name_cn));
    if (!row || row.suppressed || !(row.exalted > 0 || row.divine > 0)) return null;
    const stack = quote.stack_size || 1;
    return { name: row.name_cn || row.name_en, quote: quoteInfo(row), stale: row.stale, stack,
      divine: row.divine * stack, exalted: row.exalted * stack, chaos: row.chaos * stack };
  }, [parsed, market]);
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
    const cardW = 348;
    const cardH = 300;
    const x = Math.min(window.innerWidth - cardW - 10, Math.max(8, e.clientX - cardW / 2));
    const preferAbove = e.clientY > cardH + 46;
    const y = preferAbove ? Math.max(36, e.clientY - cardH - 14) : Math.min(window.innerHeight - cardH - 42, e.clientY + 18);
    setHoverPos({ x, y });
  }

  return (
    <div class={`hud-shell ${rarityShellClass(parsed?.rarity)}`}>
      {/* Top compact draggable chrome bar (v2 exact 32px chrome) */}
      <header class="hud-bar" data-tauri-drag-region>
        <div class="hud-brand">
          <svg class="hud-gem" viewBox="0 0 16 16" width="14" height="14" fill="none" aria-hidden="true">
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
          <span class="hud-mode">Ctrl+D</span>
        </div>

        <div class="hud-controls">
          <button
            type="button"
            class={`hud-mini-btn ${showPasteBox ? 'active' : ''}`}
            title="手动粘贴游戏内 Ctrl+C 装备文本测试查价"
            onClick={() => setShowPasteBox((v) => !v)}
          >
            粘贴
          </button>
          <button
            type="button"
            class={`hud-icon-btn ${pinned ? 'pinned' : ''}`}
            title={pinned ? '已钉住浮窗' : '钉住浮窗'}
            onClick={() => {
              setPinned((p) => !p);
              flashToast(!pinned ? '已钉住查价窗' : '已取消钉住');
            }}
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
              placeholder="在此粘贴游戏内 Ctrl+C 复制的装备 / 碑牌 / 引路石 / 通货文本..."
              value={manualInput}
              onInput={(e) => setManualInput((e.target as HTMLTextAreaElement).value)}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 5 }}>
              <button type="button" class="hud-btn" onClick={() => setShowPasteBox(false)}>
                取消
              </button>
              <button
                type="button"
                class="hud-btn hud-btn-gold"
                onClick={() => {
                  if (manualInput.trim()) {
                    setShowPasteBox(false);
                    void handleClipboardText(manualInput);
                  }
                }}
              >
                解析并查价
              </button>
            </div>
          </div>
        )}

        {!parsed ? (
          <div class="hud-empty">
            <div class="hud-empty-title">准备就绪 · 悬停装备按 Ctrl+D 查价</div>
            <div class="hud-empty-sub">
              支持前后缀 T 级分组、EE2 伪抗性自动折叠、滚轮微调上下限、去噪 5 柱直方图与悬停看卖家中文装备卡
            </div>
            {errorMsg && <div class="trade-msg warn">{errorMsg}</div>}
            <button type="button" class="hud-btn hud-btn-gold" onClick={() => setShowPasteBox(true)}>
              📋 手动粘贴装备文本查价
            </button>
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
                {parsed.corrupted && <span class="meta-pill red">已腐化</span>}
                {parsed.sockets > 0 && <span class="meta-pill mono">{parsed.sockets} 孔</span>}
                {allows('dps') && (parsed.local_stats?.total_dps || 0) > 0 && (
                  <span class="meta-pill cyan mono">DPS {Math.round(parsed.local_stats!.total_dps)}</span>
                )}
                {allows('defence') && (parsed.local_stats?.energy_shield || 0) > 0 && (
                  <span class="meta-pill cyan mono">护盾 {Math.round(parsed.local_stats!.energy_shield)}</span>
                )}
                {allows('spirit') && (parsed.local_stats?.spirit || 0) > 0 && (
                  <span class="meta-pill violet mono">精魂 {Math.round(parsed.local_stats!.spirit)}</span>
                )}
                {parsed.waystone_tier > 0 && (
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
                {allows('craft') ? '底材' : '类型'}: {parsed.base_type_cn || parsed.base_type || '同分类'}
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
                  class="qchip-num"
                  style={{ width: 34 }}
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
                      class={`mini-seg ${autoQuery ? 'auto-on' : ''}`}
                      onClick={() => setAutoQuery((v) => !v)}
                    >
                      自动查:{autoQuery ? '开' : '关'}
                    </button>
                  </div>
                </div>

                <div class="mods-list">
                  {modSections.map((grp) => (
                    <div key={grp.sec}>
                      <div class="mod-group-sep">{grp.label}</div>
                      {grp.items.map((m) => {
                        const st = modStates[m.uid] || { selected: false, min: '', max: '' };
                        const canMatch = Boolean(m.stat_id);
                        const badgeText = m.isPseudo
                          ? '综合'
                          : m.kind === 'fractured'
                          ? `碎${m.tier ? `T${m.tier}` : ''}`
                          : m.kind === 'implicit'
                          ? '基底'
                          : m.kind === 'enchant'
                          ? '附魔'
                          : m.affix === 'prefix'
                          ? `前${m.tier ? `T${m.tier}` : ''}`
                          : m.affix === 'suffix'
                          ? `后${m.tier ? `T${m.tier}` : ''}`
                          : m.tier
                          ? `T${m.tier}`
                          : '显';
                        const badgeCls = m.isPseudo
                          ? 'pseudo'
                          : m.kind === 'fractured'
                          ? 'frac'
                          : m.kind === 'implicit' || m.kind === 'enchant'
                          ? 'imp'
                          : m.value_grade === 'S' || m.tier === 1
                          ? 'hi'
                          : m.value_grade === 'A' || m.tier === 2
                          ? 'mid'
                          : '';

                        return (
                          <div
                            key={m.uid}
                            class={`mod-row ${st.selected ? 'checked' : ''} ${m.isPseudo ? 'pseudo-row' : ''} ${m.kind === 'fractured' ? 'frac-row' : ''} ${!canMatch ? 'disabled' : ''}`}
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
                            <span class={`tbadge ${badgeCls}`}>{badgeText}</span>
                            <span class="mod-txt" title={m.display_cn}>
                              {m.display_cn}
                            </span>
                            {canMatch && !m.affinity && (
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
                              style={{ height: `${Math.max(3, Math.round(((b.pct || 0) / 100) * 22))}px` }}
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
                      const age = formatAge(row.indexed);
                      const card = row.item_card || {};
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
                          onClick={() => void handleBuyRow(row)}
                        >
                          <span class="l-price">
                            {row.price_amount} {formatShortCurrency(row.price_currency)}
                          </span>
                          <span class="l-eq">{eqStr}</span>
                          <span class="l-specs">
                            {card.ilvl > 0 && `物等${card.ilvl} `}
                            {card.quality > 0 && (
                              <span class={`l-qual ${card.quality >= 20 ? 'q-max' : ''}`}>品{card.quality}</span>
                            )}{' '}
                            {card.props?.slice(0, 2).join(' · ')}
                            {card.corrupted && <span class="corr-dot"> 腐</span>}
                            {row.suspect && <span class="corr-dot"> 疑压价</span>}
                          </span>
                          <span class={`l-age ${age.cls}`}>{age.text}</span>
                          <span class="l-acct" title={row.account}>
                            {row.account || '匿名'}
                          </span>
                          <button
                            type="button"
                            class={`buy-btn ${row.is_instant ? '' : 'whisper'}`}
                            title={
                              row.is_instant
                                ? `PoE2 藏身处直购：点击直接传送到卖家藏身处商人处购买${row.fee > 0 ? `（需金币税 ${row.fee.toLocaleString()}）` : ''}`
                                : '复制标准交易密语，切回游戏粘贴私聊卖家'
                            }
                            onClick={(e) => {
                              e.stopPropagation();
                              void handleBuyRow(row);
                            }}
                          >
                            {row.is_instant ? '直购' : '密语'}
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
            <span>物等 {hoveredRow.item_card.ilvl || '--'}</span>
            {hoveredRow.item_card.quality > 0 && <span class="hc-qual">品质 +{hoveredRow.item_card.quality}%</span>}
            {hoveredRow.item_card.open_prefixes != null && hoveredRow.item_card.open_suffixes != null && (
              <span class="hc-affix-tag">
                空前 {hoveredRow.item_card.open_prefixes} · 空后 {hoveredRow.item_card.open_suffixes}
              </span>
            )}
            {hoveredRow.item_card.corrupted && <span style={{ color: '#f87171', fontWeight: 700 }}>已腐化</span>}
          </div>

          {hoveredRow.item_card.props?.length > 0 && (
            <div class="hc-props">
              {hoveredRow.item_card.props.map((p: string, pi: number) => (
                <span key={pi} class="hc-prop-pill">
                  {p}
                </span>
              ))}
            </div>
          )}

          <div class="hc-mods">
            {hoveredRow.item_card.enchants?.map((m: string, i: number) => (
              <div key={`en_${i}`} class="hc-mod-row ench">
                <span class="hc-tb imp">附魔</span>
                <span>{m}</span>
              </div>
            ))}
            {hoveredRow.item_card.implicits?.map((m: string, i: number) => (
              <div key={`im_${i}`} class="hc-mod-row imp">
                <span class="hc-tb imp">基底</span>
                <span>{m}</span>
              </div>
            ))}
            {hoveredRow.item_card.fractured?.map((m: string, i: number) => (
              <div key={`fr_${i}`} class="hc-mod-row frac">
                <span class="hc-tb frac">破裂</span>
                <span>{m}</span>
              </div>
            ))}
            {(hoveredRow.item_card.mod_details?.filter((md: any) => md.kind === 'explicit')?.length > 0
              ? hoveredRow.item_card.mod_details.filter((md: any) => md.kind === 'explicit')
              : (hoveredRow.item_card.explicits || []).map((cn: string) => ({ cn, affix: null }))
            )
              .slice(0, 8)
              .map((md: any, i: number) => (
                <div key={`ex_${i}`} class="hc-mod-row">
                  <span class={`hc-tb ${md.affix === 'prefix' ? 'hi' : ''}`}>
                    {md.affix === 'prefix' ? '前' : md.affix === 'suffix' ? '后' : '显'}
                  </span>
                  <span>{md.cn}</span>
                </div>
              ))}
            {hoveredRow.item_card.runes?.map((m: string, i: number) => (
              <div key={`ru_${i}`} class="hc-mod-row rune">
                <span class="hc-tb">符文</span>
                <span>{m}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {toastMsg && <div class="hud-toast">{toastMsg}</div>}
    </div>
  );
}
