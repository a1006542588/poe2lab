import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import type { AppConfig, MarketItemRow, MarketUpdatedPayload, Realm } from '../types/ipc';

export function hasRates(m: MarketUpdatedPayload | null): m is MarketUpdatedPayload & { available: true } {
  return !!m?.available && Number.isFinite(m.d2e) && m.d2e > 0 && Number.isFinite(m.d2c) && m.d2c > 0;
}

export function marketSource(m: MarketUpdatedPayload | null) {
  if (!m) return '正在读取行情…';
  if (!m.available) return '本区服行情暂不可用';
  const label = m.source === 'cn_live_api' ? '国服接口（域名待核实）'
    : m.source === 'poecurrency.top' && m.source_mode === 'public' ? 'poecurrency.top 公开汇总'
    : m.source === 'poecurrency.top' && m.source_mode === 'validated' ? 'poecurrency.top 校验行情' : m.source;
  const age = m.stale ? ' · 旧缓存' : (m.cached_item_count ?? 0) > 0 ? ` · 含 ${m.cached_item_count} 条旧价` : '';
  return `${label}${age}${m.is_custom_rate ? ' · 自定义汇率' : ''}`;
}

export function marketInfo(m: MarketUpdatedPayload | null) {
  const label = marketSource(m);
  return m?.available ? `${label} · 来源同步：${m.updated_at?.trim() || '未知'}` : label;
}

const PRICE_BASIS: Record<string, string> = {
  sell_avg_12h: '12h 卖均价', latest_sell1: '最新卖一', sell_avg_24h: '24h 卖均价',
  prev_sell1_fallback: '上次卖一', buy_avg_12h_fallback: '12h 买均价（回退）',
  latest_buy1_fallback: '最新买一（回退）', buy_history_fallback: '历史买价（回退）',
  exalted_identity: '崇高石基准', quarantined: '异常价已隔离',
};

export function quoteInfo(row?: MarketItemRow) {
  if (!row) return '';
  if (row.price_source === 'custom_item') return '单品自定';
  if (row.price_source === 'trade2_sample') {
    const n = row.sample_count ?? 0;
    return `本服市集 · ${n} 个卖家${n < 5 ? ' *' : ''} · 30 分钟有效`;
  }
  const basis = PRICE_BASIS[row.price_basis || ''];
  const sample = row.latest_datetime ? `采样：${row.latest_datetime}` : row.updated_at ? `报价：${row.updated_at}` : '';
  return [row.stale && '旧价', basis && (row.is_custom ? `基于${basis}` : basis), sample].filter(Boolean).join(' · ');
}

function unavailable(realm: Realm): MarketUpdatedPayload {
  return { realm, league: '', available: false, source: 'unavailable', stale: false, updated_at: '', d2e: 0, d2c: 0,
    items: [], item_count: 0, ticker_items: [], watchlist_items: [], is_custom_rate: false };
}

// CN and global feeds can supply only one name; keep search and custom price keys usable.
function normalizeRow(row: MarketItemRow): MarketItemRow {
  const en = typeof row.name_en === 'string' ? row.name_en.trim() : '';
  const cn = typeof row.name_cn === 'string' ? row.name_cn.trim() : '';
  return { ...row, name_en: en || cn, name_cn: cn || en, aliases: Array.isArray(row.aliases) ? row.aliases : [] };
}

export function matchesName(row: MarketItemRow, key: string) {
  return row.name_en === key || row.name_cn === key || row.aliases?.includes(key);
}

// Match the Rust session cache even when the user leaves the preview open
// without any market refreshes. No timers or extra trade calls per item.
function sampleExpiry(row: MarketItemRow, m: MarketUpdatedPayload, now: number) {
  if (row.price_source !== 'trade2_sample') return Infinity;
  const start = (row.sampled_at ?? 0) * 1000;
  if (row.realm !== m.realm || row.league !== m.league || !(start > 0 && start <= now)
    || !(Number.isInteger(row.sample_count) && (row.sample_count ?? 0) >= 3)) return 0;
  return start + 30 * 60 * 1000;
}

function pruneSamples(m: MarketUpdatedPayload, now: number) {
  const keep = (row: MarketItemRow) => sampleExpiry(row, m, now) > now;
  const items = m.items.filter(keep);
  return { ...m, items, item_count: items.length, ticker_items: m.ticker_items.filter(keep),
    watchlist_items: m.watchlist_items.filter(keep) };
}

// Never let cached/global rows populate an unavailable CN snapshot (or vice versa).
function validate(realm: Realm, m: MarketUpdatedPayload): MarketUpdatedPayload | null {
  if (m?.realm !== realm) return null;
  const matches = realm === 'cn' ? m.source === 'poecurrency.top' || m.source === 'cn_live_api' : m.source === 'poe.ninja';
  if (matches && hasRates(m) && Array.isArray(m.items) && m.items.length) {
    return pruneSamples({ ...m, items: m.items.map(normalizeRow), ticker_items: (m.ticker_items || []).map(normalizeRow),
      watchlist_items: (m.watchlist_items || []).map(normalizeRow) }, Date.now());
  }
  return unavailable(realm);
}

export function useRealmMarket(realm?: Realm) {
  const [snapshot, setSnapshot] = useState<MarketUpdatedPayload | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const generation = useRef(0);
  const revision = useRef(0);
  const refreshId = useRef(0);

  useEffect(() => {
    if (!snapshot) return;
    const now = Date.now();
    const expires = snapshot.items.reduce((next, row) => Math.min(next, sampleExpiry(row, snapshot, now)), Infinity);
    if (!Number.isFinite(expires)) return;
    const timer = window.setTimeout(() => {
      setSnapshot(current => current === snapshot ? pruneSamples(snapshot, Date.now()) : current);
    }, Math.max(0, expires - now));
    return () => window.clearTimeout(timer);
  }, [snapshot]);

  const accept = useCallback((m: MarketUpdatedPayload) => {
    const next = realm && validate(realm, m);
    if (!next) return;
    ++revision.current;
    setSnapshot(next);
  }, [realm]);

  useLayoutEffect(() => {
    setSnapshot(null);
    setRefreshing(false);
    if (!realm) return;
    const epoch = ++generation.current;
    const rev = revision.current;
    const listen = listenEvent<MarketUpdatedPayload>('market-updated', (m) => {
      if (epoch === generation.current) accept(m);
    });
    api.getMarketSnapshot(realm).then((m) => {
      if (epoch === generation.current && rev === revision.current) accept(m?.realm === realm ? m : unavailable(realm));
    }).catch(() => {
      if (epoch === generation.current && rev === revision.current) setSnapshot(unavailable(realm));
    });
    return () => {
      ++generation.current;
      void listen.then((unlisten) => unlisten()).catch(() => {});
    };
  }, [realm, accept]);

  const refresh = useCallback(async (manual = true) => {
    if (!realm) return;
    const epoch = generation.current;
    const id = ++refreshId.current;
    const current = () => epoch === generation.current && id === refreshId.current;
    setRefreshing(true);
    try {
      const res = await api.syncMarketNow(manual, realm);
      if (!current()) return;
      const next = res?.snapshot && validate(realm, res.snapshot);
      if (next) {
        ++revision.current;
        setSnapshot(next);
      }
      if (res?.ok !== true || !next?.available) {
        return { kind: 'err' as const, text: res?.error || '未取得当前区服的有效行情。' };
      }
      const info = next.stale || next.source === 'cn_live_api' || !next.updated_at || res.not_modified || (next.cached_item_count ?? 0) > 0;
      const label = res.not_modified ? '行情未变化' : next.stale ? '已读取缓存' : '已读取行情';
      return { kind: info ? 'info' as const : 'ok' as const, text: `${label} · ${marketInfo(next)}` };
    } catch (err) {
      if (current()) return { kind: 'err' as const, text: `行情刷新失败：${String(err)}` };
    } finally {
      if (current()) setRefreshing(false);
    }
  }, [realm]);
  return { market: snapshot?.realm === realm ? snapshot : null, refreshing, refresh, accept };
}

export function useOverlayConfig() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  useEffect(() => {
    let mounted = true;
    const listen = listenEvent<AppConfig>('config-updated', (c) => { if (mounted) setConfig(c); });
    api.getConfig().then((c) => { if (mounted) setConfig((current) => current ?? c); }).catch(() => {});
    return () => {
      mounted = false;
      void listen.then((unlisten) => unlisten()).catch(() => {});
    };
  }, []);
  return config;
}
