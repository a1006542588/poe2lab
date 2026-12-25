import { useEffect, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { IconClose } from '../components/Icons';
import type { ExpeditionResult } from '../types/ipc';

export function ExpeditionOverlay() {
  const [result, setResult] = useState<ExpeditionResult | null>(null);
  const [error, setError] = useState('');
  const plan = result?.plan;
  const report = result?.rune_report;

  useEffect(() => {
    let active = true;
    let updated = false;
    const unsub = listenEvent<ExpeditionResult>('expedition-result', (event) => {
      if (!active || !Array.isArray(event?.plan?.decisions)) return;
      updated = true;
      setResult(event);
      setError('');
    });
    // Listen first: the window's first mount can happen after its initial result event.
    unsub.then(() => api.expeditionGetCatalogs()).then(({ last_result }) => {
      if (active && !updated) setResult(last_result);
    }).catch((err) => { if (active && !updated) setError(String(err)); });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') api.hideOverlayWindow('expedition_overlay');
    };
    window.addEventListener('keydown', onKey);
    return () => {
      active = false;
      window.removeEventListener('keydown', onKey);
      unsub.then((fn) => fn()).catch(() => {});
    };
  }, []);

  useEffect(() => {
    if (!result) return;
    const expires = Date.parse(result.timestamp) + 600_000;
    const timer = setTimeout(() => setResult(null), Math.max(0, expires - Date.now()));
    return () => clearTimeout(timer);
  }, [result]);

  return (
    <div class="expedition-canvas" style={{ overflowY: 'auto', padding: 12, fontSize: 12.5 }}>
      <div class="exp-pin recommended" style={{ position: 'sticky', top: 0, zIndex: 2, maxWidth: 'none' }}>
        <div data-tauri-drag-region style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <strong data-tauri-drag-region style={{ color: 'var(--gold)' }}>先祖炸坟</strong>
          {result && <span>{result.mode === 'local_vision' ? '本机识图' : '本地分析'} · {new Date(result.timestamp).toLocaleTimeString()}</span>}
          <button type="button" class="btn btn-sm" onClick={() => api.hideOverlayWindow('expedition_overlay')}>
            <IconClose size={12} /> Esc 关闭
          </button>
        </div>
        <div>{error || plan?.placement_summary || '暂无近期结果。请先在助手中粘贴遗迹词条、选择符文或确认本机识图。'}</div>
      </div>
      {plan?.warnings?.length ? (
        <div class="exp-pin caution" style={{ position: 'relative', maxWidth: 'none', marginTop: 8 }}>
          {plan.warnings.map((message, i) => <div key={i}>{message}</div>)}
        </div>
      ) : null}
      {/* Text input has no screen positions. Preserve card order and mark the suggested rank independently. */}
      <div class="grid-2" style={{ marginTop: 8, gap: 8 }}>
        {plan?.decisions.map((d) => (
          <div key={d.card_id} class={`exp-pin ${d.status.toLowerCase()}`} style={{ position: 'relative', maxWidth: 'none' }}>
            <strong style={{ color: d.status === 'FORBIDDEN' ? '#fecaca' : 'var(--gold-bright)' }}>
              {d.card_id} · {d.badge_text || '风险待核对'}
            </strong>
            {!!d.matched_danger_mods.length && <div style={{ color: '#fecaca' }}>{d.matched_danger_mods.join(' · ')}</div>}
            {!!d.matched_loot_mods.length && <div style={{ color: 'var(--emerald)' }}>★ {d.matched_loot_mods.join(' · ')}</div>}
            <div style={{ color: 'var(--text-2)' }}>{d.tactical_reason}</div>
          </div>
        ))}
      </div>
      {report && (
        <div class={`exp-pin ${report.lethal_traps.length ? 'forbidden' : 'recommended'}`}
          style={{ position: 'relative', maxWidth: 'none', marginTop: 8 }}>
          <strong>符文组合 · {report.overall_grade === 'DANGER' ? '请先拆开危险组合' : report.overall_grade}</strong>
          {report.warnings?.map((message, i) => <div key={i}>{message}</div>)}
          {report.lethal_traps.map((trap) => <div key={trap.combo_name}>{trap.combo_name}：{trap.advice}</div>)}
          {!report.lethal_traps.length && <div>{report.priority_order.join(' → ')}</div>}
          {!report.lethal_traps.length && report.synergy_combos.map((c) => <div key={c.combo_name}>{c.combo_name}：{c.advice}</div>)}
          {report.aldur_saga_advice && <div>{report.aldur_saga_advice.verdict} · {report.aldur_saga_advice.reason}</div>}
        </div>
      )}
    </div>
  );
}
