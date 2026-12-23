import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { IconClose, IconGlobe, IconRefresh, IconSearch } from '../components/Icons';
import type { ParsedClipboardItem, ParsedModLine, Realm } from '../types/ipc';

interface ModState {
  selected: boolean;
  min: string;
  max: string;
}

const RARITY_COLORS: Record<string, string> = {
  传奇: '#AF6025',
  稀有: '#E6B86A',
  魔法: '#60A5FA',
  通货: '#5EEAD4',
  宝石: '#38BDF8',
  普通: '#E2E8F0',
};

const RARITY_OPTIONS: Array<{ val: string; label: string }> = [
  { val: '', label: '不限稀有度' },
  { val: 'unique', label: '传奇暗金' },
  { val: 'rare', label: '稀有黄装' },
  { val: 'magic', label: '魔法蓝装' },
  { val: 'normal', label: '普通白装' },
  { val: 'nonunique', label: '非传奇' },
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

function formatExOrDiv(ex: number, d2e: number): string {
  if (!Number.isFinite(ex) || ex <= 0) return '--';
  const div = ex / Math.max(1, d2e || 180);
  if (div >= 0.9) return `${div >= 10 ? div.toFixed(1) : div.toFixed(2)} D`;
  return `${Math.round(ex)} E`;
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

function modSelectPriority(m: ParsedModLine): number {
  if (m.affinity) return 0;
  if (m.kind === 'fractured') return 1;
  if (m.value_grade === 'S') return 2;
  if (m.value_grade === 'A') return 3;
  if (m.value_grade === 'B') return 4;
  return 5;
}

export function PricePopupOverlay() {
  const [realm, setRealm] = useState<Realm>('global');
  const [statusOpt, setStatusOpt] = useState<'available' | 'securable' | 'online' | 'any'>('available');
  const [rawText, setRawText] = useState('');
  const [parsed, setParsed] = useState<ParsedClipboardItem | null>(null);
  const [modStates, setModStates] = useState<Record<number, ModState>>({});

  // Editable core item filter chips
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

  // Waystone 4-core stats
  const [wsTierMin, setWsTierMin] = useState('');
  const [wsIirMin, setWsIirMin] = useState('');
  const [wsPackMin, setWsPackMin] = useState('');
  const [wsRareMin, setWsRareMin] = useState('');
  const [wsDropMin, setWsDropMin] = useState('');

  const [searching, setSearching] = useState(false);
  const [result, setResult] = useState<any>(null);
  const [errorMsg, setErrorMsg] = useState('');
  const [copiedId, setCopiedId] = useState('');
  const [hoveredRow, setHoveredRow] = useState<any>(null);
  const [manualInput, setManualInput] = useState('');
  const [showPasteBox, setShowPasteBox] = useState(false);

  const realmRef = useRef<Realm>('global');
  const statusRef = useRef<'available' | 'securable' | 'online' | 'any'>('available');

  useEffect(() => {
    realmRef.current = realm;
  }, [realm]);
  useEffect(() => {
    statusRef.current = statusOpt;
  }, [statusOpt]);

  const allMods: ParsedModLine[] = useMemo(() => {
    if (!parsed) return [];
    const seen = new Set<string>();
    const combined: ParsedModLine[] = [];
    for (const m of [...(parsed.enchants || []), ...(parsed.implicits || []), ...(parsed.explicits || [])]) {
      const k = `${m.kind}|${m.clean}`;
      if (!seen.has(k)) {
        seen.add(k);
        combined.push(m);
      }
    }
    return combined;
  }, [parsed]);

  function initItemState(item: ParsedClipboardItem, activeRealm: Realm) {
    setParsed(item);
    setResult(null);
    setErrorMsg('');
    setHoveredRow(null);

    const isUnique = item.rarity === '传奇';
    const isCurrency = item.rarity === '通货' || item.trade2_category === 'currency' || item.trade2_category === 'currency.omen';
    const isWaystone = item.trade2_category === 'map.waystone';
    const isTablet = item.trade2_category === 'map.tablet';
    const isCraftBase = (item.rarity === '普通' || item.rarity === '魔法') && item.ilvl >= 80 && !isWaystone && !isTablet && !isCurrency;

    const autoQuality = (item.rarity === '宝石' && item.quality >= 15) || item.quality > 20;
    setUseBase(isUnique || isCurrency || isTablet || isCraftBase || !item.trade2_category);
    setRarityFilter(isUnique ? 'unique' : isCraftBase ? '' : rarityCnToTrade(item.rarity));
    setUseIlvl(isCraftBase);
    setIlvlMin(item.ilvl >= 75 ? String(item.ilvl) : '');
    setUseQuality(autoQuality);
    setQualityMin(item.quality > 0 ? String(item.quality) : '');
    setCorruptedOpt(item.corrupted ? 'true' : 'any');

    const dpsVal = item.local_stats?.total_dps || 0;
    setUseDps(dpsVal >= 220 && !isUnique);
    setDpsMin(dpsVal > 0 ? String(Math.floor(dpsVal * 0.88)) : '');
    const esVal = item.local_stats?.energy_shield || 0;
    setUseEs(esVal >= 250 && !isUnique);
    setEsMin(esVal > 0 ? String(Math.floor(esVal * 0.88)) : '');
    const spiVal = item.local_stats?.spirit || 0;
    setUseSpirit(spiVal >= 35 && !isUnique);
    setSpiritMin(spiVal > 0 ? String(Math.floor(spiVal * 0.9)) : '');

    setWsTierMin(isWaystone && item.waystone_tier > 0 ? String(item.waystone_tier) : '');
    setWsIirMin(isWaystone && item.waystone_stats?.iir >= 20 ? String(Math.floor(item.waystone_stats.iir * 0.85)) : '');
    setWsPackMin(isWaystone && item.waystone_stats?.packsize >= 15 ? String(Math.floor(item.waystone_stats.packsize * 0.85)) : '');
    setWsRareMin(isWaystone && item.waystone_stats?.rare_monsters >= 15 ? String(Math.floor(item.waystone_stats.rare_monsters * 0.85)) : '');
    setWsDropMin(isWaystone && item.waystone_stats?.drop_chance >= 60 ? String(Math.floor(item.waystone_stats.drop_chance * 0.85)) : '');

    // Build initial mod selections (only select mods that have a real Trade2 stat_id!)
    const seen = new Set<string>();
    const flatMods: ParsedModLine[] = [];
    for (const m of [...(item.enchants || []), ...(item.implicits || []), ...(item.explicits || [])]) {
      const k = `${m.kind}|${m.clean}`;
      if (!seen.has(k)) {
        seen.add(k);
        flatMods.push(m);
      }
    }

    const nextStates: Record<number, ModState> = {};
    const maxAuto = isTablet ? 2 : 3;
    const rankedIdx = flatMods
      .map((m, idx) => ({ m, idx }))
      .filter(({ m }) => {
        if (!m.stat_id || isCurrency || isWaystone) return false;
        if (m.affinity) return true;
        if (isTablet) return true;
        return !isUnique && (m.value_grade === 'S' || m.value_grade === 'A' || m.kind === 'fractured');
      })
      .sort((a, b) => modSelectPriority(a.m) - modSelectPriority(b.m) || a.idx - b.idx);
    const autoPickSet = new Set<number>(rankedIdx.slice(0, maxAuto).map((x) => x.idx));
    flatMods.forEach((m, idx) => {
      const isAffinity = Boolean(m.affinity);
      const shouldSelect = autoPickSet.has(idx);
      const defaultMin = scaleModMin(m.roll_val, 0.85, isAffinity);
      nextStates[idx] = {
        selected: shouldSelect,
        min: defaultMin,
        max: '',
      };
    });
    setModStates(nextStates);

    // Auto-run live Trade2 search immediately (skip for pure stackable currency that already has 0ms instant price unless user clicks search)
    if (!isCurrency || !item.instant_price) {
      void runSearchWith(item, nextStates, {
        realm: activeRealm,
        status: activeRealm === 'cn' ? 'securable' : 'available',
        useBase: isUnique || isCurrency || isTablet || isCraftBase || !item.trade2_category,
        rarityFilter: isUnique ? 'unique' : isCraftBase ? '' : rarityCnToTrade(item.rarity),
        useIlvl: isCraftBase,
        ilvlMin: item.ilvl >= 75 ? String(item.ilvl) : '',
        useQuality: autoQuality,
        qualityMin: item.quality > 0 ? String(item.quality) : '',
        corruptedOpt: item.corrupted ? 'true' : 'any',
        useDps: dpsVal >= 220 && !isUnique,
        dpsMin: dpsVal > 0 ? String(Math.floor(dpsVal * 0.88)) : '',
        useEs: esVal >= 250 && !isUnique,
        esMin: esVal > 0 ? String(Math.floor(esVal * 0.88)) : '',
        useSpirit: spiVal >= 35 && !isUnique,
        spiritMin: spiVal > 0 ? String(Math.floor(spiVal * 0.9)) : '',
        wsTierMin: isWaystone && item.waystone_tier > 0 ? String(item.waystone_tier) : '',
        wsIirMin: isWaystone && item.waystone_stats?.iir >= 20 ? String(Math.floor(item.waystone_stats.iir * 0.85)) : '',
        wsPackMin: isWaystone && item.waystone_stats?.packsize >= 15 ? String(Math.floor(item.waystone_stats.packsize * 0.85)) : '',
        wsRareMin: isWaystone && item.waystone_stats?.rare_monsters >= 15 ? String(Math.floor(item.waystone_stats.rare_monsters * 0.85)) : '',
        wsDropMin: isWaystone && item.waystone_stats?.drop_chance >= 60 ? String(Math.floor(item.waystone_stats.drop_chance * 0.85)) : '',
      }, flatMods);
    }
  }

  async function handleClipboardText(txt: string, activeRealm?: Realm) {
    if (!txt.trim()) return;
    setRawText(txt);
    setErrorMsg('');
    try {
      const p = await api.parseClipboardItem(txt);
      if (p?.ok) {
        initItemState(p, activeRealm || realmRef.current);
      } else {
        setParsed(null);
        setErrorMsg(p?.error || '未识别到有效的《流放之路 2》物品文本');
      }
    } catch (err: any) {
      setErrorMsg(`解析装备文本失败：${String(err)}`);
    }
  }

  useEffect(() => {
    let activeRealm: Realm = 'global';
    api.getConfig().then((c) => {
      activeRealm = c.realm === 'cn' ? 'cn' : 'global';
      setRealm(activeRealm);
      setStatusOpt(activeRealm === 'cn' ? 'securable' : 'available');
      api.getLastPriceCheck().then((last) => {
        if (last?.raw_text) {
          void handleClipboardText(last.raw_text, activeRealm);
        }
      });
    });

    const unsubs: Array<() => void> = [];
    listenEvent<{ raw_text: string }>('price-check-request', (req) => {
      if (req?.raw_text) void handleClipboardText(req.raw_text);
    }).then((u) => unsubs.push(u));
    listenEvent<any>('config-updated', (c) => {
      if (c?.realm === 'cn' || c?.realm === 'global') {
        setRealm(c.realm);
      }
    }).then((u) => unsubs.push(u));

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') api.hideOverlayWindow('price_popup');
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      unsubs.forEach((u) => u());
    };
  }, []);

  async function runSearchWith(
    item: ParsedClipboardItem,
    mStates: Record<number, ModState>,
    opts: {
      realm: Realm;
      status: string;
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
      wsTierMin: string;
      wsIirMin: string;
      wsPackMin: string;
      wsRareMin: string;
      wsDropMin: string;
    },
    modsOverride?: ParsedModLine[],
  ) {
    const mods = modsOverride || allMods;
    const filters = mods
      .map((m, i) => ({ m, st: mStates[i] }))
      .filter(({ m, st }) => st?.selected && m.stat_id)
      .map(({ m, st }) => ({
        id: m.stat_id!,
        min: st.min.trim() !== '' && Number.isFinite(Number(st.min)) ? Number(st.min) : undefined,
        max: st.max.trim() !== '' && Number.isFinite(Number(st.max)) ? Number(st.max) : undefined,
      }));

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
      item_name: queryName,
      item_type: queryType,
      category: !opts.useBase && item.trade2_category ? item.trade2_category : undefined,
      rarity: opts.rarityFilter || undefined,
      ilvl_min: opts.useIlvl && opts.ilvlMin ? Number(opts.ilvlMin) : undefined,
      quality_min: opts.useQuality && opts.qualityMin ? Number(opts.qualityMin) : undefined,
      corrupted: opts.corruptedOpt !== 'any' ? opts.corruptedOpt : undefined,
      dps_min: opts.useDps && opts.dpsMin ? Number(opts.dpsMin) : undefined,
      es_min: opts.useEs && opts.esMin ? Number(opts.esMin) : undefined,
      spirit_min: opts.useSpirit && opts.spiritMin ? Number(opts.spiritMin) : undefined,
      map_tier_min: opts.wsTierMin ? Number(opts.wsTierMin) : undefined,
      map_iir_min: opts.wsIirMin ? Number(opts.wsIirMin) : undefined,
      map_packsize_min: opts.wsPackMin ? Number(opts.wsPackMin) : undefined,
      map_rare_monsters_min: opts.wsRareMin ? Number(opts.wsRareMin) : undefined,
      map_bonus_min: opts.wsDropMin ? Number(opts.wsDropMin) : undefined,
      stat_groups: filters.length ? [{ type: 'and', filters }] : [],
    };

    setSearching(true);
    setErrorMsg('');
    try {
      const res = await api.executeMarketSearch(params);
      if (res?.ok === false) {
        setErrorMsg(res.error || '官方市集查询返回错误');
        setResult(null);
      } else {
        setResult(res);
      }
    } catch (err: any) {
      setErrorMsg(`查价请求失败：${String(err)}`);
    } finally {
      setSearching(false);
    }
  }

  function triggerSearch(overrideRealm?: Realm, overrideStatus?: string) {
    if (!parsed) return;
    void runSearchWith(parsed, modStates, {
      realm: overrideRealm || realm,
      status: overrideStatus || statusOpt,
      useBase,
      rarityFilter,
      useIlvl,
      ilvlMin,
      useQuality,
      qualityMin,
      corruptedOpt,
      useDps,
      dpsMin,
      useEs,
      esMin,
      useSpirit,
      spiritMin,
      wsTierMin,
      wsIirMin,
      wsPackMin,
      wsRareMin,
      wsDropMin,
    });
  }

  function applyQuickTier(mode: 'strict' | 'core2' | 'core1' | 'clear') {
    const next: Record<number, ModState> = {};
    const scale = mode === 'strict' ? 0.9 : mode === 'core2' ? 0.85 : 0.8;
    const cap = mode === 'strict' ? 6 : mode === 'core2' ? 2 : mode === 'core1' ? 1 : 0;
    const ranked = allMods
      .map((m, i) => ({ m, i }))
      .filter(({ m }) => {
        if (!m.stat_id) return false;
        return mode === 'strict' ? m.value_grade !== 'C' : m.value_grade === 'S' || m.value_grade === 'A' || m.kind === 'fractured' || Boolean(m.affinity);
      })
      .sort((a, b) => modSelectPriority(a.m) - modSelectPriority(b.m) || a.i - b.i);
    const pickedSet = new Set<number>(cap > 0 ? ranked.slice(0, cap).map((x) => x.i) : []);
    allMods.forEach((m, i) => {
      const sel = pickedSet.has(i);
      const mv = scaleModMin(m.roll_val, scale, Boolean(m.affinity));
      next[i] = { selected: sel, min: mv, max: '' };
    });
    setModStates(next);
    if (parsed && mode !== 'clear') {
      void runSearchWith(parsed, next, {
        realm,
        status: statusOpt,
        useBase,
        rarityFilter,
        useIlvl,
        ilvlMin,
        useQuality,
        qualityMin,
        corruptedOpt,
        useDps,
        dpsMin,
        useEs,
        esMin,
        useSpirit,
        spiritMin,
        wsTierMin,
        wsIirMin,
        wsPackMin,
        wsRareMin,
        wsDropMin,
      });
    }
  }

  function scaleAllSelectedMods(factor: number | null) {
    setModStates((prev) => {
      const next: Record<number, ModState> = { ...prev };
      allMods.forEach((m, i) => {
        const cur = next[i] || { selected: false, min: '', max: '' };
        if (factor === null) {
          next[i] = { ...cur, min: '', max: '' };
        } else if (m.roll_val != null && !m.affinity) {
          next[i] = { ...cur, min: scaleModMin(m.roll_val, factor, Boolean(m.affinity)) };
        }
      });
      return next;
    });
  }

  async function copyWhisper(row: any) {
    const text = row.whisper || `@${row.account} Hi, I would like to buy your ${row.item_name_en || row.item_type_en}`;
    try {
      await navigator.clipboard.writeText(text);
      setCopiedId(row.id);
      setTimeout(() => setCopiedId(''), 1500);
    } catch {
      // ignore
    }
  }

  const rarityColor = RARITY_COLORS[parsed?.rarity || '稀有'] || '#E6B86A';
  const summary = result?.summary;
  const listings: any[] = result?.listings || [];
  const d2e = result?.d2e || 180;
  const matchedModCount = allMods.filter((m) => Boolean(m.stat_id)).length;

  return (
    <div class="overlay-surface" style={{ borderColor: `${rarityColor}88`, fontSize: 12.5 }}>
      {/* Header */}
      <div class="overlay-header" data-tauri-drag-region>
        <div style={{ display: 'flex', alignItems: 'center', gap: 7, minWidth: 0 }}>
          <span
            style={{
              width: 8,
              height: 8,
              borderRadius: '50%',
              background: rarityColor,
              boxShadow: `0 0 8px ${rarityColor}`,
              flexShrink: 0,
            }}
          />
          <strong style={{ color: rarityColor, fontSize: 13.5, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {parsed ? (parsed.name_cn || parsed.name || parsed.base_type_cn || parsed.base_type) : 'PoE2 Lab 极速查价 (Ctrl+D)'}
          </strong>
          {parsed && parsed.base_type && parsed.base_type !== parsed.name && (
            <span style={{ fontSize: 11.5, color: 'var(--text-3)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {parsed.base_type_cn || parsed.base_type}
            </span>
          )}
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexShrink: 0 }}>
          <button
            type="button"
            class="btn btn-sm"
            style={{
              padding: '2px 7px',
              fontSize: 11,
              borderColor: realm === 'cn' ? 'rgba(16,185,129,0.5)' : 'rgba(56,189,248,0.5)',
              color: realm === 'cn' ? 'var(--emerald)' : 'var(--cyan)',
            }}
            onClick={() => {
              const nr: Realm = realm === 'cn' ? 'global' : 'cn';
              const ns = nr === 'cn' ? 'securable' : 'available';
              setRealm(nr);
              setStatusOpt(ns);
              if (parsed) triggerSearch(nr, ns);
            }}
            title="点击切换国际服 / 腾讯国服查价"
          >
            {realm === 'cn' ? '腾讯国服' : '国际服'}
          </button>
          <button
            type="button"
            class="btn btn-sm btn-ghost"
            style={{ padding: '2px 6px', fontSize: 11 }}
            onClick={() => setShowPasteBox((v) => !v)}
            title="手动粘贴 Ctrl+C 装备文本测试查价"
          >
            粘贴
          </button>
          <button type="button" class="win-ctrl-btn" onClick={() => api.hideOverlayWindow('price_popup')} title="关闭 (ESC)">
            <IconClose size={14} />
          </button>
        </div>
      </div>

      {/* Body */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '8px 12px', display: 'flex', flexDirection: 'column', gap: 8 }}>
        {showPasteBox && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
            <textarea
              class="textarea mono"
              rows={3}
              placeholder="在此粘贴游戏内 Ctrl+C 复制的装备/通货/碑牌/引路石文本..."
              value={manualInput}
              onInput={(e) => setManualInput((e.target as HTMLTextAreaElement).value)}
            />
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 6 }}>
              <button
                type="button"
                class="btn btn-sm btn-primary"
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
          <div style={{ padding: '30px 16px', textAlign: 'center', color: 'var(--text-3)', display: 'flex', flexDirection: 'column', gap: 10, alignItems: 'center' }}>
            <div>将鼠标悬停在游戏内任意装备 / 通货 / 碑牌 / 引路石上，按下 <kbd class="mono" style={{ color: 'var(--gold)' }}>Ctrl+D</kbd> 即可秒速查价。</div>
            {errorMsg && <div class="notice notice-danger">{errorMsg}</div>}
            <button type="button" class="btn btn-sm" onClick={() => setShowPasteBox(true)}>
              手动粘贴装备文本查价
            </button>
          </div>
        ) : (
          <>
            {/* 0ms Instant Valuation Banner for Currency / Omens / Uniques / Tablets / Waystones */}
            {parsed.instant_price && (
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'linear-gradient(90deg, rgba(230,184,106,0.14), rgba(16,185,129,0.1))',
                  border: '1px solid rgba(230,184,106,0.45)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 8,
                }}
              >
                <div>
                  <div style={{ fontSize: 11, color: 'var(--text-2)' }}>
                    实时行情秒估 · {parsed.instant_price.name_cn}
                    {parsed.instant_price.stack_size > 1 ? ` ×${parsed.instant_price.stack_size}` : ''}
                  </div>
                  <div class="tabular" style={{ fontSize: 15, fontWeight: 700, color: 'var(--gold)' }}>
                    {parsed.instant_price.total_divine >= 0.5
                      ? `${parsed.instant_price.total_divine.toFixed(2)} D`
                      : `${parsed.instant_price.total_exalted.toFixed(1)} E`}
                    <span style={{ fontSize: 12, color: 'var(--cyan)', marginLeft: 8 }}>
                      ≈ {parsed.instant_price.total_chaos.toFixed(1)} C
                    </span>
                    <span style={{ fontSize: 11.5, color: 'var(--text-2)', marginLeft: 8 }}>
                      ({parsed.instant_price.total_exalted.toFixed(1)} E)
                    </span>
                  </div>
                </div>
                <span class="chip" style={{ fontSize: 10.5, borderColor: 'rgba(16,185,129,0.45)', color: 'var(--emerald)' }}>
                  {parsed.instant_price.price_source === 'custom_item'
                    ? '自定义价'
                    : realm === 'cn'
                    ? '国服参考'
                    : '国际服实时'}
                </span>
              </div>
            )}

            {/* Core Property Filter Chips (with mouse-wheel support!) */}
            <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', alignItems: 'center' }}>
              <button
                type="button"
                class={`chip ${useBase ? 'active' : ''}`}
                style={{ fontSize: 11.5, padding: '2px 7px' }}
                onClick={() => setUseBase((v) => !v)}
              >
                底材: {parsed.base_type_cn || parsed.base_type}
              </button>

              <select
                class="select"
                style={{ width: 92, padding: '2px 5px', fontSize: 11.5 }}
                value={rarityFilter}
                onChange={(e) => setRarityFilter((e.target as HTMLSelectElement).value)}
              >
                {RARITY_OPTIONS.map((o) => (
                  <option key={o.val} value={o.val}>{o.label}</option>
                ))}
              </select>

              {parsed.ilvl > 0 && (
                <label class={`chip ${useIlvl ? 'active' : ''}`} style={{ fontSize: 11.5, padding: '2px 6px', gap: 4 }}>
                  <input type="checkbox" checked={useIlvl} onChange={(e) => setUseIlvl((e.target as HTMLInputElement).checked)} />
                  <span>物等≥</span>
                  <input
                    class="input mono"
                    style={{ width: 34, padding: '1px 3px', fontSize: 11, textAlign: 'center' }}
                    value={ilvlMin}
                    onInput={(e) => setIlvlMin((e.target as HTMLInputElement).value)}
                    onWheel={(e) => {
                      e.preventDefault();
                      setIlvlMin((v) => wheelAdjust(v, e.deltaY, e.shiftKey, parsed.ilvl));
                    }}
                  />
                </label>
              )}

              <label class={`chip ${useQuality ? 'active' : ''}`} style={{ fontSize: 11.5, padding: '2px 6px', gap: 4 }}>
                <input type="checkbox" checked={useQuality} onChange={(e) => setUseQuality((e.target as HTMLInputElement).checked)} />
                <span>品质≥</span>
                <input
                  class="input mono"
                  style={{ width: 32, padding: '1px 3px', fontSize: 11, textAlign: 'center' }}
                  value={qualityMin}
                  placeholder={String(parsed.quality || 0)}
                  onInput={(e) => setQualityMin((e.target as HTMLInputElement).value)}
                  onWheel={(e) => {
                    e.preventDefault();
                    setQualityMin((v) => wheelAdjust(v, e.deltaY, e.shiftKey, parsed.quality));
                  }}
                />
              </label>

              <button
                type="button"
                class={`chip ${corruptedOpt !== 'any' ? 'active' : ''}`}
                style={{ fontSize: 11.5, padding: '2px 7px' }}
                onClick={() => setCorruptedOpt((c) => (c === 'any' ? 'false' : c === 'false' ? 'true' : 'any'))}
              >
                {corruptedOpt === 'any' ? '腐化不限' : corruptedOpt === 'true' ? '已腐化' : '未腐化'}
              </button>

              {parsed.local_stats.total_dps > 0 && (
                <label class={`chip ${useDps ? 'active' : ''}`} style={{ fontSize: 11.5, padding: '2px 6px', gap: 4 }}>
                  <input type="checkbox" checked={useDps} onChange={(e) => setUseDps((e.target as HTMLInputElement).checked)} />
                  <span>DPS≥</span>
                  <input
                    class="input mono"
                    style={{ width: 42, padding: '1px 3px', fontSize: 11, textAlign: 'center' }}
                    value={dpsMin}
                    onInput={(e) => setDpsMin((e.target as HTMLInputElement).value)}
                    onWheel={(e) => {
                      e.preventDefault();
                      setDpsMin((v) => wheelAdjust(v, e.deltaY, e.shiftKey, Math.floor(parsed.local_stats.total_dps)));
                    }}
                  />
                </label>
              )}

              {parsed.local_stats.energy_shield > 0 && (
                <label class={`chip ${useEs ? 'active' : ''}`} style={{ fontSize: 11.5, padding: '2px 6px', gap: 4 }}>
                  <input type="checkbox" checked={useEs} onChange={(e) => setUseEs((e.target as HTMLInputElement).checked)} />
                  <span>护盾≥</span>
                  <input
                    class="input mono"
                    style={{ width: 38, padding: '1px 3px', fontSize: 11, textAlign: 'center' }}
                    value={esMin}
                    onInput={(e) => setEsMin((e.target as HTMLInputElement).value)}
                    onWheel={(e) => {
                      e.preventDefault();
                      setEsMin((v) => wheelAdjust(v, e.deltaY, e.shiftKey, parsed.local_stats.energy_shield));
                    }}
                  />
                </label>
              )}

              {parsed.local_stats.spirit > 0 && (
                <label class={`chip ${useSpirit ? 'active' : ''}`} style={{ fontSize: 11.5, padding: '2px 6px', gap: 4 }}>
                  <input type="checkbox" checked={useSpirit} onChange={(e) => setUseSpirit((e.target as HTMLInputElement).checked)} />
                  <span>精魂≥</span>
                  <input
                    class="input mono"
                    style={{ width: 34, padding: '1px 3px', fontSize: 11, textAlign: 'center' }}
                    value={spiritMin}
                    onInput={(e) => setSpiritMin((e.target as HTMLInputElement).value)}
                    onWheel={(e) => {
                      e.preventDefault();
                      setSpiritMin((v) => wheelAdjust(v, e.deltaY, e.shiftKey, parsed.local_stats.spirit));
                    }}
                  />
                </label>
              )}

              <select
                class="select"
                style={{ width: 88, padding: '2px 5px', fontSize: 11.5 }}
                value={statusOpt}
                onChange={(e) => setStatusOpt((e.target as HTMLSelectElement).value as any)}
              >
                <option value="available">全部在售</option>
                <option value="securable">异步秒买</option>
                <option value="online">仅在线</option>
                <option value="any">含离线</option>
              </select>
            </div>

            {/* Waystone 4-Core Stats Row */}
            {parsed.trade2_category === 'map.waystone' && (
              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', padding: '5px 8px', borderRadius: 6, background: 'rgba(139,92,246,0.1)', border: '1px solid rgba(139,92,246,0.3)' }}>
                {[
                  { label: '阶数T≥', val: wsTierMin, set: setWsTierMin, fb: parsed.waystone_tier },
                  { label: '稀有度≥', val: wsIirMin, set: setWsIirMin, fb: parsed.waystone_stats.iir },
                  { label: '群规模≥', val: wsPackMin, set: setWsPackMin, fb: parsed.waystone_stats.packsize },
                  { label: '稀有怪≥', val: wsRareMin, set: setWsRareMin, fb: parsed.waystone_stats.rare_monsters },
                  { label: '掉率≥', val: wsDropMin, set: setWsDropMin, fb: parsed.waystone_stats.drop_chance },
                ].map((f) => (
                  <label key={f.label} style={{ display: 'inline-flex', alignItems: 'center', gap: 3, fontSize: 11.5 }}>
                    <span style={{ color: 'var(--text-2)' }}>{f.label}</span>
                    <input
                      class="input mono"
                      style={{ width: 40, padding: '1px 4px', fontSize: 11, textAlign: 'center' }}
                      value={f.val}
                      onInput={(e) => f.set((e.target as HTMLInputElement).value)}
                      onWheel={(e) => {
                        e.preventDefault();
                        f.set((v) => wheelAdjust(v, e.deltaY, e.shiftKey, f.fb));
                      }}
                    />
                  </label>
                ))}
              </div>
            )}

            {/* EE2 Quick Presets & Roll Scaling Bar */}
            {allMods.length > 0 && (
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, flexWrap: 'wrap' }}>
                <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
                  <button type="button" class="btn btn-sm" style={{ padding: '2px 7px', fontSize: 11 }} onClick={() => applyQuickTier('strict')}>
                    精准全核
                  </button>
                  <button type="button" class="btn btn-sm" style={{ padding: '2px 7px', fontSize: 11 }} onClick={() => applyQuickTier('core2')}>
                    核心双轴
                  </button>
                  <button type="button" class="btn btn-sm" style={{ padding: '2px 7px', fontSize: 11 }} onClick={() => applyQuickTier('core1')}>
                    单核保底
                  </button>
                  <button type="button" class="btn btn-sm btn-ghost" style={{ padding: '2px 6px', fontSize: 11 }} onClick={() => applyQuickTier('clear')}>
                    全不选
                  </button>
                </div>
                <div style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                  <span style={{ fontSize: 10.5, color: 'var(--text-3)' }}>滚轮调值:</span>
                  <button type="button" class="btn btn-sm btn-ghost" style={{ padding: '1px 5px', fontSize: 10.5 }} onClick={() => scaleAllSelectedMods(0.8)}>
                    80%
                  </button>
                  <button type="button" class="btn btn-sm btn-ghost" style={{ padding: '1px 5px', fontSize: 10.5 }} onClick={() => scaleAllSelectedMods(0.9)}>
                    90%
                  </button>
                  <button type="button" class="btn btn-sm btn-ghost" style={{ padding: '1px 5px', fontSize: 10.5 }} onClick={() => scaleAllSelectedMods(1.0)}>
                    原值
                  </button>
                  <button type="button" class="btn btn-sm btn-ghost" style={{ padding: '1px 5px', fontSize: 10.5 }} onClick={() => scaleAllSelectedMods(null)}>
                    清空
                  </button>
                </div>
              </div>
            )}

            {/* Grouped Mod Checklist */}
            {allMods.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <div style={{ fontSize: 11, color: 'var(--text-3)', display: 'flex', justifyContent: 'space-between' }}>
                  <span>词缀筛选（按前后缀与 T 级排序 · 已匹配官方词缀 {matchedModCount}/{allMods.length}）</span>
                </div>
                {allMods.map((m, idx) => {
                  const st = modStates[idx] || { selected: false, min: '', max: '' };
                  const canMatch = Boolean(m.stat_id);
                  const badge =
                    m.kind === 'fractured'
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
                  const badgeColor =
                    m.kind === 'fractured'
                      ? '#E6B86A'
                      : m.kind === 'implicit' || m.kind === 'enchant'
                      ? '#38BDF8'
                      : m.affix === 'prefix'
                      ? '#F59E0B'
                      : m.affix === 'suffix'
                      ? '#A78BFA'
                      : 'var(--text-3)';
                  return (
                    <div
                      key={`${idx}_${m.clean}`}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 6,
                        padding: '4px 7px',
                        borderRadius: 6,
                        background: st.selected ? 'rgba(230, 184, 106, 0.12)' : 'rgba(255,255,255,0.025)',
                        border: `1px solid ${st.selected ? 'rgba(230, 184, 106, 0.45)' : 'var(--border-subtle)'}`,
                        opacity: canMatch ? 1 : 0.55,
                      }}
                    >
                      <input
                        type="checkbox"
                        disabled={!canMatch}
                        checked={st.selected}
                        onChange={(e) =>
                          setModStates((prev) => ({
                            ...prev,
                            [idx]: { ...st, selected: (e.target as HTMLInputElement).checked },
                          }))
                        }
                      />
                      <span
                        class="mono"
                        style={{
                          fontSize: 10.5,
                          fontWeight: 700,
                          color: badgeColor,
                          minWidth: 28,
                          textAlign: 'center',
                          flexShrink: 0,
                        }}
                      >
                        {badge}
                      </span>
                      <span
                        style={{
                          flex: 1,
                          fontSize: 12,
                          color: m.value_grade === 'S' ? 'var(--gold)' : m.value_grade === 'A' ? 'var(--cyan)' : 'var(--text-1)',
                          lineHeight: 1.3,
                        }}
                        title={m.stat_id ? `${m.stat_id} | ${m.clean}` : `未映射官方词缀：${m.clean}`}
                      >
                        {m.display_cn || m.clean}
                      </span>
                      {canMatch ? (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 3, flexShrink: 0 }}>
                          <input
                            class="input mono"
                            style={{ width: 42, padding: '2px 4px', fontSize: 11, textAlign: 'center' }}
                            placeholder="下限"
                            value={st.min}
                            onInput={(e) =>
                              setModStates((prev) => ({
                                ...prev,
                                [idx]: { ...st, min: (e.target as HTMLInputElement).value },
                              }))
                            }
                            onWheel={(e) => {
                              e.preventDefault();
                              setModStates((prev) => ({
                                ...prev,
                                [idx]: { ...st, min: wheelAdjust(st.min, e.deltaY, e.shiftKey, m.roll_val ?? 0) },
                              }));
                            }}
                          />
                          <span style={{ color: 'var(--text-3)', fontSize: 10 }}>-</span>
                          <input
                            class="input mono"
                            style={{ width: 40, padding: '2px 4px', fontSize: 11, textAlign: 'center' }}
                            placeholder="上限"
                            value={st.max}
                            onInput={(e) =>
                              setModStates((prev) => ({
                                ...prev,
                                [idx]: { ...st, max: (e.target as HTMLInputElement).value },
                              }))
                            }
                            onWheel={(e) => {
                              e.preventDefault();
                              setModStates((prev) => ({
                                ...prev,
                                [idx]: { ...st, max: wheelAdjust(st.max, e.deltaY, e.shiftKey, m.roll_val ?? 0) },
                              }));
                            }}
                          />
                        </div>
                      ) : (
                        <span style={{ fontSize: 10, color: 'var(--text-3)' }}>未映射</span>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {/* Primary Search Action Row */}
            <div style={{ display: 'flex', gap: 6 }}>
              <button
                type="button"
                class="btn btn-primary"
                style={{ flex: 1, padding: '7px 10px' }}
                onClick={() => triggerSearch()}
                disabled={searching}
              >
                {searching ? <IconRefresh size={14} /> : <IconSearch size={14} />}
                <span>{searching ? '正在查询官方实时市集...' : '查询官方实时市集'}</span>
              </button>
              {result?.portal_url && (
                <button
                  type="button"
                  class="btn"
                  style={{ padding: '7px 10px' }}
                  onClick={() => api.openExternalUrl(result.portal_url)}
                  title="在浏览器中打开此官方市集检索页"
                >
                  <IconGlobe size={14} /> 官盘
                </button>
              )}
            </div>

            {errorMsg && <div class="notice notice-danger">{errorMsg}</div>}

            {/* Denoised 3-Tier Summary + 5-Bar Histogram */}
            {summary && (
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'rgba(255,255,255,0.03)',
                  border: '1px solid var(--border-subtle)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 6,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                  <div style={{ display: 'flex', gap: 14 }}>
                    <div>
                      <div style={{ fontSize: 10.5, color: 'var(--text-3)' }}>去噪最低</div>
                      <div class="tabular" style={{ fontSize: 15, fontWeight: 700, color: 'var(--emerald)' }}>
                        {formatExOrDiv(summary.fair_min_ex, d2e)}
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: 10.5, color: 'var(--text-3)' }}>去噪中位</div>
                      <div class="tabular" style={{ fontSize: 15, fontWeight: 700, color: 'var(--gold)' }}>
                        {formatExOrDiv(summary.fair_median_ex, d2e)}
                      </div>
                    </div>
                    <div>
                      <div style={{ fontSize: 10.5, color: 'var(--text-3)' }}>匹配在售</div>
                      <div class="tabular" style={{ fontSize: 15, fontWeight: 700, color: 'var(--cyan)' }}>
                        {result?.total ?? summary.total_listings ?? 0}
                      </div>
                    </div>
                  </div>
                  <div style={{ fontSize: 10.5, color: 'var(--text-3)', textAlign: 'right' }}>
                    <div>独立卖家 {summary.unique_sellers ?? 0} 人</div>
                    {result?.via_relay && <div style={{ color: 'var(--cyan)' }}>云端中转加速</div>}
                  </div>
                </div>

                {/* 5-Bar Histogram */}
                {Array.isArray(summary.histogram) && summary.histogram.length > 0 && (
                  <div style={{ display: 'flex', alignItems: 'flex-end', gap: 4, height: 34, paddingTop: 4 }}>
                    {summary.histogram.map((b: any, bi: number) => (
                      <div key={bi} style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 2 }}>
                        <div
                          style={{
                            width: '100%',
                            height: `${Math.max(4, Math.round(((b.pct || 0) / 100) * 20))}px`,
                            borderRadius: '3px 3px 0 0',
                            background: bi === 1 || bi === 2 ? 'var(--gold)' : 'rgba(56,189,248,0.55)',
                          }}
                          title={`${b.label}: ${b.count} 条`}
                        />
                        <span class="mono" style={{ fontSize: 9.5, color: 'var(--text-3)', whiteSpace: 'nowrap' }}>
                          {b.label}
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                {/* 3-Tier Sell Advice */}
                {(summary.sell_fast || summary.sell_normal || summary.sell_patient) && (
                  <div class="grid-3" style={{ gap: 5 }}>
                    {[
                      { item: summary.sell_fast, color: 'var(--emerald)' },
                      { item: summary.sell_normal, color: 'var(--gold)' },
                      { item: summary.sell_patient, color: 'var(--cyan)' },
                    ]
                      .filter((x) => x.item)
                      .map((x, xi) => (
                        <div
                          key={xi}
                          style={{
                            padding: '4px 6px',
                            borderRadius: 6,
                            background: 'rgba(0,0,0,0.28)',
                            border: '1px solid var(--border-subtle)',
                            textAlign: 'center',
                          }}
                        >
                          <div style={{ fontSize: 10, color: 'var(--text-3)' }}>{x.item.label}</div>
                          <div class="tabular" style={{ fontSize: 12.5, fontWeight: 700, color: x.color }}>
                            {x.item.price}
                          </div>
                        </div>
                      ))}
                  </div>
                )}

                {summary.denoise_warning && (
                  <div style={{ fontSize: 11, color: 'var(--amber)' }}>⚠ {summary.denoise_warning}</div>
                )}
              </div>
            )}

            {/* Hovered Seller Native Chinese Item Card */}
            {hoveredRow?.item_card && (
              <div
                style={{
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'rgba(10, 12, 18, 0.96)',
                  border: '1px solid rgba(230, 184, 106, 0.5)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 4,
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <strong style={{ color: 'var(--gold)', fontSize: 12.5 }}>
                    {hoveredRow.item_name_cn || hoveredRow.item_type_cn}
                  </strong>
                  <span class="mono" style={{ fontSize: 11, color: 'var(--text-3)' }}>
                    iLvl {hoveredRow.item_card.ilvl || '--'}
                    {hoveredRow.item_card.quality ? ` · Q+${hoveredRow.item_card.quality}%` : ''}
                    {hoveredRow.item_card.corrupted ? ' · 已腐化' : ''}
                  </span>
                </div>
                {hoveredRow.item_card.props?.length > 0 && (
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', fontSize: 11, color: 'var(--cyan)' }}>
                    {hoveredRow.item_card.props.map((p: string, pi: number) => (
                      <span key={pi}>{p}</span>
                    ))}
                  </div>
                )}
                {hoveredRow.item_card.implicits?.map((m: string, mi: number) => (
                  <div key={`imp_${mi}`} style={{ fontSize: 11.5, color: '#93C5FD' }}>
                    [基底] {m}
                  </div>
                ))}
                {hoveredRow.item_card.fractured?.map((m: string, mi: number) => (
                  <div key={`fr_${mi}`} style={{ fontSize: 11.5, color: '#FBBF24' }}>
                    [破裂] {m}
                  </div>
                ))}
                {hoveredRow.item_card.explicits?.slice(0, 6).map((m: string, mi: number) => (
                  <div key={`ex_${mi}`} style={{ fontSize: 11.5, color: 'var(--text-1)' }}>
                    {m}
                  </div>
                ))}
              </div>
            )}

            {/* Listings Table */}
            {result && listings.length === 0 && !searching && (
              <div class="notice" style={{ textAlign: 'center', fontSize: 12 }}>
                当前筛选条件下暂无在售挂单，可点「核心双轴」/「单核保底」或降低下限数值后重试。
              </div>
            )}

            {listings.length > 0 && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                <div style={{ fontSize: 10.5, color: 'var(--text-3)' }}>
                  悬停任意挂单可预览卖家中文装备卡 · 点击右侧复制私聊
                </div>
                {listings.map((row) => (
                  <div
                    key={row.id}
                    onMouseEnter={() => setHoveredRow(row)}
                    onMouseLeave={() => setHoveredRow((cur: any) => (cur?.id === row.id ? null : cur))}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 8,
                      padding: '5px 8px',
                      borderRadius: 6,
                      background: row.suspect ? 'rgba(239,68,68,0.08)' : 'rgba(255,255,255,0.03)',
                      border: `1px solid ${hoveredRow?.id === row.id ? 'rgba(230,184,106,0.5)' : 'var(--border-subtle)'}`,
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                      <strong class="tabular" style={{ color: row.suspect ? 'var(--crimson)' : 'var(--gold)', minWidth: 66 }}>
                        {row.price_amount} {row.price_currency}
                      </strong>
                      {row.is_instant && (
                        <span style={{ fontSize: 10, padding: '1px 4px', borderRadius: 4, background: 'rgba(16,185,129,0.2)', color: 'var(--emerald)' }}>
                          秒买
                        </span>
                      )}
                      {row.suspect && (
                        <span style={{ fontSize: 10, color: 'var(--crimson)' }} title={row.suspect_reason}>
                          疑压价
                        </span>
                      )}
                      <span style={{ fontSize: 11.5, color: 'var(--text-2)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {row.account || '匿名卖家'}
                      </span>
                    </div>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                      <span class="tabular" style={{ fontSize: 11, color: 'var(--text-3)' }}>
                        ≈{formatExOrDiv(row.exalted_eq, d2e)}
                      </span>
                      <button
                        type="button"
                        class="btn btn-sm"
                        style={{ padding: '2px 7px', fontSize: 11 }}
                        onClick={() => copyWhisper(row)}
                      >
                        {copiedId === row.id ? '已复制' : '私聊'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
