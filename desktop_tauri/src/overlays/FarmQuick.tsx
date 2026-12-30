import { useEffect, useRef, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import type { LogSnapshot, Realm } from '../types/ipc';
import { amount, farmRuns, runLabel, farmSource } from '../pages/assistant/farmDisplay';
import { farmDraft, farmPlan, readEdit, type FarmDraft, type FarmEdit } from '../pages/assistant/farmDraft';

// Ctrl+D opens this only on request. Alt+V starts the same preview directly.
// The component is keyed by capture, never by the item name (two equal stacks
// are distinct actions, whereas one hotkey delivery can be retried).
function destination(s: LogSnapshot, realm: Realm) {
  if (s.realm !== realm || !s.farm?.scope || !s.watching || s.status === 'offline') {
    throw new Error('请确认工具区服与游戏一致并绑定正在使用的 Client.txt。');
  }
  const run = farmRuns(s)[0];
  if (!run) throw new Error('本轮还没有地图。进入异界后再试。');
  const label = `${s.realm === 'cn' ? '国服' : '国际服'} · ${s.league} · ${s.in_map ? '本图' : '上一图'} ${runLabel(run)}`;
  return { scope: s.farm.scope, runId: run.run_id, label };
}

export function FarmQuick({ realm, text, quick }: { realm: Realm; text: string; quick: boolean }) {
  const [draft, setDraft] = useState<FarmDraft | null>(null);
  const [label, setLabel] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [done, setDone] = useState(false);
  const active = useRef(true);
  const lock = useRef(false);

  async function perform(fn: () => Promise<void>) {
    if (lock.current || done) return;
    lock.current = true;
    setBusy(true); setError('');
    try { await fn(); }
    catch (e) { if (active.current) setError(String(e).replace(/^Error: /, '')); }
    finally { lock.current = false; if (active.current) setBusy(false); }
  }

  function preview() {
    void perform(async () => {
      setDraft(null);
      const snap = await api.getLogSnapshot();
      if (!active.current) return;
      const target = destination(snap, realm);
      const started = Date.now();
      const result = await api.farmPreview(target.scope, target.runId, text);
      if (!active.current) return;
      if (result.quotes.length !== 1) throw new Error('多件物品请在刷图面板粘贴清单。');
      setLabel(target.label);
      setDraft(farmDraft(target.scope, target.runId, text, started, result));
    });
  }

  useEffect(() => {
    if (quick) preview();
    return () => { active.current = false; };
  }, []);

  function edit(patch: Partial<FarmEdit>) {
    setDraft(prev => prev && { ...prev, edits: [{ ...prev.edits[0], ...patch }] });
  }

  function commit() {
    if (!draft) return;
    void perform(async () => {
      const snap = await api.getLogSnapshot();
      if (!active.current) return;
      const { scope, runId } = destination(snap, realm);
      if (scope !== draft.scope || runId !== draft.runId) {
        setDraft(null);
        throw new Error('地图或会话已变化。请重新预览，或在刷图面板选择原地图。');
      }
      const plan = farmPlan(scope, runId, text, '', draft, Date.now());
      if ('error' in plan) throw new Error(plan.error);
      const result = await api.farmCommit(scope, runId, plan.token, plan.rows, 0);
      if (!active.current) return;
      if (result.farm.scope !== scope) throw new Error('已切换会话，请核对原账本。');
      setDone(true); setDraft(null);
    });
  }

  const q = draft?.preview.quotes[0];
  const row = draft?.edits[0];
  const calc = row && readEdit(row);
  return (
    <div class="ee2-chips" style={{ alignItems: 'center', flexWrap: 'wrap' }}>
      {done ? <span style={{ color: 'var(--p-emerald)' }}>已记入 {label} · 可在刷图面板撤销</span>
        : !draft || !q || !row || !calc ? (
          <button type="button" class="hud-mini-btn farm-preview" disabled={busy} onClick={preview}>
            {busy ? '正在核对…' : '记到本图'}
          </button>
        ) : <>
          <div style={{ flexBasis: '100%', color: 'var(--p-gold-bright)' }}>{label}</div>
          <div style={{ flexBasis: '100%' }}>
            {q.name} · {calc.price !== q.unit_ex ? `手动修改 · 原价 ${amount(q.unit_ex)}` : `${farmSource(q.source)} · ${q.reason}`}
            {q.unit_ex != null && ` · ${draft.preview.updated_at}`}
          </div>
          <label class="qchip">数量 <input class="qchip-num farm-count" inputMode="numeric" style={{ width: '4.2em' }}
            disabled={busy} value={row.quantity} onInput={e => edit({ quantity: e.currentTarget.value })} /></label>
          <label class="qchip">单价 E <input class="qchip-num farm-unit" inputMode="decimal" style={{ width: '6.4em' }}
            disabled={busy} placeholder="可手填" value={row.price} onInput={e => edit({ price: e.currentTarget.value })} /></label>
          <button type="button" class="hud-btn hud-btn-gold farm-confirm" disabled={busy || !calc.valid} onClick={commit}>
            {!calc.valid ? '请核对输入' : calc.total == null ? '确认记为待估' : `确认入账 ${amount(calc.total)}`}
          </button>
          <button type="button" class="hud-mini-btn" disabled={busy} onClick={preview}>重估</button>
          <button type="button" class="hud-mini-btn" disabled={busy} onClick={() => { setDraft(null); setError(''); }}>取消</button>
        </>}
      {error && <div role="alert" style={{ color: 'var(--p-amber)' }}>{error}</div>}
    </div>
  );
}
