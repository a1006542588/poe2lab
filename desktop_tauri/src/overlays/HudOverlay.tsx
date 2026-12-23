import { useEffect, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { formatDuration } from '../components/UiKit';
import { IconLock, IconUnlock } from '../components/Icons';
import type { AppConfig, LogSnapshot } from '../types/ipc';

export function HudOverlay() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [snap, setSnap] = useState<LogSnapshot | null>(null);
  const [locked, setLocked] = useState(true);
  const [tick, setTick] = useState(0);

  useEffect(() => {
    api.getConfig().then((c) => {
      setConfig(c);
      setLocked(c.hud_locked);
    });
    api.getLogSnapshot().then(setSnap);

    const unsubs: Array<() => void> = [];
    listenEvent<AppConfig>('config-updated', (c) => {
      setConfig(c);
      setLocked(c.hud_locked);
    }).then((u) => unsubs.push(u));
    listenEvent<LogSnapshot>('log-snapshot', setSnap).then((u) => unsubs.push(u));
    listenEvent<{ locked: boolean }>('hud-lock-changed', (ev) => setLocked(Boolean(ev?.locked))).then((u) =>
      unsubs.push(u),
    );

    const timer = window.setInterval(() => setTick((t) => t + 1), 1000);
    return () => {
      window.clearInterval(timer);
      unsubs.forEach((u) => u());
    };
  }, []);

  const fields = config?.hud_fields || {};
  const show = (k: string) => fields[k] !== false;
  const nowSec = Math.floor(Date.now() / 1000);
  const elapsed = snap?.active_run
    ? Math.max(0, nowSec - Math.floor(snap.active_run.start_ts))
    : snap?.zone_start_ts && snap.zone_start_ts > 0
    ? Math.max(0, nowSec - Math.floor(snap.zone_start_ts))
    : 0;
  void tick;

  return (
    <div
      class="ticker-bar"
      data-tauri-drag-region={!locked ? '' : undefined}
      style={{
        height: '100%',
        justifyContent: 'space-between',
        padding: '6px 12px',
        background: 'rgba(10, 12, 16, 0.82)',
      }}
    >
      <div style={{ display: 'flex', alignItems: 'center', gap: 12, minWidth: 0, overflow: 'hidden' }}>
        <span style={{ color: 'var(--gold)', display: 'inline-flex', alignItems: 'center', gap: 4, fontWeight: 700, fontSize: 12 }}>
          {locked ? <IconLock size={12} color="var(--text-3)" /> : <IconUnlock size={12} color="var(--emerald)" />}
          HUD
        </span>

        {show('zone') && (
          <span style={{ fontWeight: 600, fontSize: 13, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis', maxWidth: 160 }}>
            {snap?.current_zone || '等待进图'}
          </span>
        )}

        {show('timer') && (
          <span class="tabular" style={{ color: snap?.in_map ? 'var(--cyan)' : 'var(--gold)', fontWeight: 700 }}>
            {elapsed > 0 && elapsed < 86400 ? formatDuration(elapsed) : '00:00'}
          </span>
        )}

        {show('runs') && (
          <span class="tabular" style={{ fontSize: 12.5, color: 'var(--text-2)' }}>
            {snap?.run_count ?? 0}图
          </span>
        )}

        {show('avg') && (
          <span class="tabular" style={{ fontSize: 12.5, color: 'var(--text-2)' }}>
            均 {formatDuration(snap?.avg_sec || 0)}
          </span>
        )}

        {show('div_hr') && (
          <span class="tabular" style={{ fontSize: 13, fontWeight: 700, color: 'var(--emerald)' }}>
            {(snap?.div_per_hour ?? 0).toFixed(2)} D/h
          </span>
        )}

        {show('deaths') && (snap?.total_deaths ?? 0) > 0 && (
          <span class="tabular" style={{ fontSize: 12, color: 'var(--crimson)' }}>
            {snap?.total_deaths}死
          </span>
        )}

        {show('whisper') && (snap?.trade_whisper_count ?? 0) > 0 && (
          <span class="tabular" style={{ fontSize: 12, color: 'var(--gold-bright)' }}>
            密语 {snap?.trade_whisper_count}
          </span>
        )}
      </div>

      <span style={{ fontSize: 11, color: 'var(--text-3)', whiteSpace: 'nowrap' }}>Alt+L 锁</span>
    </div>
  );
}
