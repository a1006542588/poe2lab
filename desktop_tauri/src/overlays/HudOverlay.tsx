import { useEffect, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { shortcut } from '../state/hotkeys';
import { IconLock, IconUnlock } from '../components/Icons';
import type { AppConfig, LogSnapshot } from '../types/ipc';
import { amount, farmClock, farmEarnings, formatHms, logStatus, scopedSnapshot } from '../pages/assistant/farmDisplay';

export function HudOverlay() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [latest, setSnap] = useState<LogSnapshot | null>(null);
  const [locked, setLocked] = useState(true);
  const [now, setNow] = useState(() => Date.now() / 1000);

  useEffect(() => {
    let mounted = true;
    let configEvent = false;
    let lockEvent = false;
    const subscriptions = [
      listenEvent<AppConfig>('config-updated', c => {
        if (!mounted) return;
        configEvent = true;
        setConfig(c);
        setLocked(c.hud_locked);
      }),
      listenEvent<LogSnapshot>('log-snapshot', event => {
        if (mounted) setSnap(event);
      }),
      listenEvent<{ locked: boolean }>('hud-lock-changed', ev => {
        lockEvent = true;
        if (mounted) setLocked(Boolean(ev?.locked));
      }),
    ];
    api.getConfig().then(c => {
      if (!mounted || configEvent) return;
      setConfig(c);
      if (!lockEvent) setLocked(c.hud_locked);
    }).catch(() => {});
    api.getLogSnapshot().then(s => { if (mounted) setSnap(prev => prev ?? s); }).catch(() => {});
    const timer = window.setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => {
      mounted = false;
      window.clearInterval(timer);
      subscriptions.forEach(p => void p.then(stop => stop()).catch(() => {}));
    };
  }, []);

  const fields = config?.hud_fields || {};
  const lockKey = shortcut(config, 'hud_lock');
  const show = (k: string) => fields[k] !== false;
  const snap = scopedSnapshot(config, latest);
  const clock = farmClock(snap, now);
  const earnings = farmEarnings(snap?.farm);
  const row = { display: 'flex', alignItems: 'center', gap: 10, minWidth: 0, whiteSpace: 'nowrap' as const };
  const color = earnings.negative ? 'var(--crimson)' : earnings.known ? 'var(--emerald)' : 'var(--text-2)';

  return (
    <div
      class="ticker-bar"
      data-tauri-drag-region={!locked ? '' : undefined}
      style={{
        height: '100%',
        flexDirection: 'column',
        alignItems: 'stretch',
        justifyContent: 'center',
        padding: '5px 10px',
        fontSize: 12,
        color: 'var(--text-2)',
        background: 'rgba(10, 12, 16, 0.82)',
      }}
    >
      <div class="tabular" style={row}>
        <span style={{ color: 'var(--gold)', display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 700, fontSize: 12 }}>
          {locked ? <IconLock size={12} color="var(--text-3)" /> : <IconUnlock size={12} color="var(--emerald)" />}
          {config?.realm === 'cn' ? '国服' : config ? '国际服' : 'HUD'}
        </span>
        {(!clock.live || show('zone')) && (
          <span style={{ fontWeight: 600, fontSize: 13, overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 155 }}>
            {clock.live ? snap?.current_zone || '等待进图' : logStatus(snap)}
          </span>
        )}
        {show('timer') && (
          <span style={{ color: clock.running ? 'var(--cyan)' : 'var(--gold)', fontWeight: 700 }}>
            {snap?.active_run ? `${clock.running ? '本图' : '暂停'} ${formatHms(clock.active)}`
              : clock.live ? `停留 ${formatHms(clock.zone)}` : '—'}
          </span>
        )}
        {show('runs') && <span>{snap?.run_count ?? 0} 图</span>}
        {show('avg') && !!snap?.run_count && <span>均 {formatHms(snap.avg_sec)}</span>}
        {show('mph') && !!snap?.run_count && <span>{snap.maps_per_hour} 图/h</span>}
        {show('deaths') && !!snap?.total_deaths && <span style={{ color: 'var(--crimson)' }}>{snap.total_deaths} 死</span>}
        {show('whisper') && !!snap?.trade_whisper_count && <span>密语 {snap.trade_whisper_count}</span>}
        {lockKey && <span style={{ marginLeft: 'auto', fontSize: 11, color: 'var(--text-3)' }}>{lockKey} 锁</span>}
      </div>
      <div class="tabular" style={row}>
        {show('timer') && <span>累计 {formatHms(clock.total)}</span>}
        {show('profit') && <span style={{ color }}>{earnings.known ? `净 ${earnings.net}` : earnings.net}</span>}
        {show('div_hr') && earnings.known && (
          <strong style={{ fontSize: 13, color }}>
            {earnings.hourly === '—' ? '时薪待统计' : earnings.hourly}
          </strong>
        )}
        {show('div_hr') && !show('profit') && !earnings.known && <span>{earnings.net}</span>}
        {(show('profit') || show('div_hr')) && !!snap?.farm?.unpriced && (
          <span style={{ color: 'var(--gold)' }}>待估 {snap.farm.unpriced} 条</span>
        )}
        {show('cost') && !!snap?.farm?.cost_ex && <span>投入 {amount(snap.farm.cost_ex)}</span>}
      </div>
    </div>
  );
}
