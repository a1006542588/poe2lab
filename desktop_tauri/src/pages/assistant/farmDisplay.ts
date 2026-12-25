import type {
  ActiveMapRun, AppConfig, FarmEntry, FarmSummary, LogSnapshot, MapRunRecord,
} from '../../types/ipc';

const statuses = {
  live: '监听中', idle: '等待新日志', missing: '未找到日志', offline: '游戏离线', error: '读取异常',
};

export function logStatus(snap: LogSnapshot | null) {
  return snap ? statuses[snap.status] || '等待读取日志' : '正在同步日志';
}

// Configuration and log snapshots arrive on separate event channels.
export function scopedSnapshot(config: AppConfig | null, snap: LogSnapshot | null) {
  if (!config || !snap || config.realm !== snap.realm) return null;
  const league = config.realm === 'cn' ? config.cn_league : config.global_league;
  return (league ?? '').trim().toLowerCase() === (snap.league ?? '').trim().toLowerCase() ? snap : null;
}

export function formatHms(sec: number) {
  const s = Number.isFinite(sec) ? Math.max(0, Math.floor(sec)) : 0;
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${s >= 3600 ? pad(Math.floor(s / 3600)) + ':' : ''}${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
}

export function farmClock(snap: LogSnapshot | null, nowSec: number) {
  const sampled = snap?.sampled_at || 0;
  const live = snap?.status === 'live' && sampled > 0;
  const running = Boolean(live && snap?.in_map && snap.active_run);
  // The log parser has already deducted breaks in town. start_ts is wall time.
  const delta = running ? Math.max(0, nowSec - sampled) : 0;
  const active = snap?.active_run ? Math.max(0, Math.floor(snap.active_run.elapsed_sec + delta)) : 0;
  const zone = live && snap.zone_start_ts && snap.zone_start_ts > 0
    ? Math.max(0, Math.floor(nowSec - snap.zone_start_ts)) : 0;
  return { live, running, active, zone, total: (snap?.total_map_sec || 0) + active };
}

export type FarmRun = ActiveMapRun | MapRunRecord;

export function farmRuns(snap: LogSnapshot | null): FarmRun[] {
  if (!snap) return [];
  const list = snap.active_run ? [snap.active_run, ...snap.recent_runs] : snap.recent_runs;
  const seen = new Set<string>();
  return list.filter(run => {
    if (!run.run_id || seen.has(run.run_id)) return false;
    seen.add(run.run_id);
    return true;
  });
}

export function runLabel(run?: FarmRun) {
  return run ? `${run.zone || run.zone_cn} · ${run.start_time}` : '更早的地图';
}

export function amount(value: number | null | undefined, unit = 'E') {
  if (value == null || !Number.isFinite(value)) return '—';
  const text = value && Math.abs(value) < 0.01 ? value.toPrecision(3) : value.toFixed(2);
  return `${Number(text)} ${unit}`;
}

export function farmEarnings(farm?: FarmSummary) {
  const any = Boolean(farm?.entries.length || farm?.entries_omitted);
  const known = Boolean(any && farm && (farm.priced > 0 || farm.cost_ex > 0));
  const hasRate = Boolean(farm && farm.d2e != null && Number.isFinite(farm.d2e) && farm.d2e > 0);
  const net = !known ? (any ? '待估价' : '尚未记账') : amount(farm?.net_ex);
  const hourly = known && farm && farm.elapsed_sec >= 60
    ? hasRate && farm.div_per_hour != null ? amount(farm.div_per_hour, 'D/h') : amount(farm.ex_per_hour, 'E/h')
    : '—';
  return { net, hourly, known, hasRate, negative: known && (farm?.net_ex ?? 0) < 0 };
}

// A timer tick intentionally omits potentially thousands of unchanged rows.
// Never carry entries across sessions, edits, undo or a change in realm.
export function mergeLogSnapshot(prev: LogSnapshot | null, next: LogSnapshot): LogSnapshot | null {
  if (!next.farm.entries_omitted) return next;
  if (!prev || prev.farm.entries_omitted || prev.farm.scope !== next.farm.scope ||
      prev.farm.revision !== next.farm.revision) return null;
  return { ...next, farm: { ...next.farm, entries_omitted: false, entries: prev.farm.entries } };
}

export function runTotals(entries: FarmEntry[]) {
  const totals = new Map<string, { income: number; cost: number; unpriced: number; count: number }>();
  for (const row of entries) {
    const t = totals.get(row.run_id) ?? { income: 0, cost: 0, unpriced: 0, count: 0 };
    t.count++;
    if (row.unit_ex == null) t.unpriced++;
    else if (row.kind === 'cost') t.cost += row.quantity * row.unit_ex;
    else t.income += row.quantity * row.unit_ex;
    totals.set(row.run_id, t);
  }
  return totals;
}

const sources: Record<string, string> = {
  manual: '手填', custom_item: '单品自定', trade2_sample: '市集样本', cn_live_api: '国服接口',
  global: '国际服行情', cn_live: '国服行情', custom_rate: '自定汇率', custom_category: '分类调价',
  unavailable: '暂无行情', unpriced: '待估价', ignored: '已忽略', exalted_identity: '崇高石基准',
};
export function farmSource(source?: string) {
  return source ? sources[source] ?? source : '未提供来源';
}
