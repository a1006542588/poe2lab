import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import { api } from '../../api/tauri';
import { IconRefresh } from '../../components/Icons';
import { useAppStore } from '../../state/appStore';
import { copyAction, shortcut } from '../../state/hotkeys';
import type { LogSnapshot } from '../../types/ipc';
import {
  amount, farmEarnings, farmRuns, farmSource, formatHms, runLabel, runTotals,
} from './farmDisplay';
import { farmDraft, farmPlan, MAX_TEXT_BYTES, parseEx, readEdit, type FarmDraft, type FarmEdit } from './farmDraft';

const rowStyle = { display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' as const };
const scrollStyle = { overflow: 'auto', maxHeight: 260, border: '1px solid var(--border-subtle)', borderRadius: 8 };
const hint = { fontSize: 12, color: 'var(--text-3)' };

function PreviewRows({ draft, edit }: { draft: FarmDraft; edit: (index: number, next: Partial<FarmEdit>) => void }) {
  return (
    <>
      <p class="panel-sub">
        预览 · {farmSource(draft.preview.source)} · 行情更新：{draft.preview.updated_at || '时间未知'} · 5 分钟内有效。
        单价留空记为待估，不计入收入；填 0 表示忽略价值。
      </p>
      <div style={scrollStyle}>
        <table class="data-table">
          <thead>
            <tr><th>计入 / 物品</th><th>数量</th><th>单价 E</th><th>小计</th><th>报价依据</th></tr>
          </thead>
          <tbody>
            {draft.preview.quotes.map((quote, index) => {
              const row = draft.edits[index];
              const parsed = readEdit(row);
              const changed = parsed.price !== quote.unit_ex;
              return (
                <tr key={index} style={{ opacity: row.selected ? 1 : 0.55 }}>
                  <td><label>
                    <input type="checkbox" checked={row.selected}
                      onChange={e => edit(index, { selected: e.currentTarget.checked })} /> {quote.name}
                  </label></td>
                  <td><input class="input tabular" style={{ width: 92 }} inputMode="numeric"
                    aria-label={`${quote.name} 数量`} disabled={!row.selected} value={row.quantity}
                    onInput={e => edit(index, { quantity: e.currentTarget.value })} /></td>
                  <td><input class="input tabular" style={{ width: 112 }} inputMode="decimal"
                    aria-label={`${quote.name} 单价 E`} disabled={!row.selected} value={row.price} placeholder="可手填"
                    onInput={e => edit(index, { price: e.currentTarget.value })} /></td>
                  <td class="tabular">{!row.selected ? '—' : !parsed.valid ? '请核对'
                    : parsed.total == null ? '待估' : amount(parsed.total)}</td>
                  <td style={hint}>
                    {changed ? `${parsed.price === null ? '待估' : '手填'} · 原价 ${amount(quote.unit_ex)}` : farmSource(quote.source)}
                    {quote.reason && <div>{quote.reason}</div>}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

type HistoryAction = { kind: 'undo'; id: string } | { kind: 'price'; id: string; value: string };

function RunHistory({ snap, activeSec, undo, setPrice }: {
  snap: LogSnapshot; activeSec: number; undo: (id: string) => void;
  setPrice: (id: string, unitEx: number) => void;
}) {
  const [filter, setFilter] = useState('');
  const [page, setPage] = useState(0);
  const [action, setAction] = useState<HistoryAction | null>(null);
  const runs = farmRuns(snap);
  const entries = snap.farm.entries;
  const totals = useMemo(() => runTotals(entries), [entries]);
  const labels = new Map(runs.map(run => [run.run_id, runLabel(run)]));
  const shown = filter ? entries.filter(entry => entry.run_id === filter) : entries;
  const pageSize = 25;
  const lastPage = Math.max(0, Math.ceil(shown.length / pageSize) - 1);
  const pageIndex = Math.min(page, lastPage);
  const visible = shown.slice(pageIndex * pageSize, (pageIndex + 1) * pageSize);
  function changePage(next: number) {
    setPage(next);
    setAction(null);
  }
  return (
    <>
      {runs.length > 0 && <div style={scrollStyle}>
        <table class="data-table">
          <thead>
            <tr>
              <th>地图区域</th><th>开始</th><th>有效耗时</th><th>传送门</th><th>死亡</th><th>密语</th>
              <th>收入</th><th>投入</th><th>净额</th><th>明细</th>
            </tr>
          </thead>
          <tbody>
            {runs.map(run => {
              const t = totals.get(run.run_id);
              const active = 'elapsed_sec' in run;
              const known = t && t.count > t.unpriced;
              return (
                <tr key={run.run_id}>
                  <td>{run.zone || run.zone_cn}{active && (snap.in_map ? ' · 当前' : ' · 暂停')}</td>
                  <td>{run.start_time}</td>
                  <td class="tabular">{formatHms(active ? activeSec : run.duration_sec)}</td>
                  <td>{active ? '—' : run.portals}</td>
                  <td style={{ color: run.deaths ? 'var(--crimson)' : undefined }}>{run.deaths}</td>
                  <td>{active ? '—' : run.whispers}</td>
                  <td>{known ? amount(t.income) : '—'}</td>
                  <td>{t ? amount(t.cost) : '—'}</td>
                  <td>{known ? amount(t.income - t.cost) : '—'}
                    {!!t?.unpriced && <div style={hint}>{t.unpriced} 条待估</div>}
                  </td>
                  <td>
                    {t ? <button type="button" class={`btn btn-sm ${filter === run.run_id ? 'btn-primary' : ''}`}
                      onClick={() => { setFilter(filter === run.run_id ? '' : run.run_id); changePage(0); }}>
                      {t.count} 条
                    </button> : '未记账'}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>}
      {(entries.length > 0 || filter) && <div style={rowStyle}>
        <strong>{filter ? labels.get(filter) || '更早的地图' : '本轮明细'} · {shown.length} 条</strong>
        {filter && <button type="button" class="btn btn-sm" onClick={() => { setFilter(''); changePage(0); }}>查看本轮全部</button>}
        {lastPage > 0 && <>
          <button type="button" class="btn btn-sm" disabled={!pageIndex} onClick={() => changePage(pageIndex - 1)}>上一页</button>
          <span class="tabular">{pageIndex + 1} / {lastPage + 1}</span>
          <button type="button" class="btn btn-sm" disabled={pageIndex === lastPage} onClick={() => changePage(pageIndex + 1)}>下一页</button>
        </>}
      </div>}
      {shown.length > 0 && <div style={scrollStyle}>
        <table class="data-table">
          <thead><tr><th>记账时间 / 归属地图</th><th>物品或投入</th><th>数量 × 单价</th><th>小计</th><th>依据</th><th>操作</th></tr></thead>
          <tbody>
            {visible.map(entry => {
              const cost = entry.kind === 'cost';
              const canPrice = !!snap.farm.scope && entry.kind === 'loot' && entry.unit_ex === null;
              const editing = canPrice && action?.kind === 'price' && action.id === entry.id ? action : null;
              const price = editing && parseEx(editing.value);
              const valid = price !== null && Number.isFinite(price);
              return (
                <tr key={entry.id}>
                  <td>
                    {entry.at > 0 && new Date(entry.at * 1000).toLocaleTimeString('zh-CN', { hour12: false })}
                    <div style={hint}>{labels.get(entry.run_id) || '更早的地图'}</div>
                  </td>
                  <td>{cost ? '单图投入' : entry.name}</td>
                  <td>{entry.quantity} × {editing ? (
                    <label>
                      <input class="input tabular" style={{ width: 96 }} inputMode="decimal"
                        aria-label={`${entry.name} 补填单价 E`} placeholder="单价" value={editing.value}
                        onInput={e => setAction({ ...editing, value: e.currentTarget.value })} /> E
                    </label>
                  ) : entry.unit_ex == null ? '待估' : amount(entry.unit_ex)}</td>
                  <td class="tabular" style={{ color: cost ? 'var(--crimson)' : undefined }}>
                    {editing ? (valid ? `预计 ${amount(price * entry.quantity)}` : '请输入 0 至 10 亿 E')
                      : entry.unit_ex == null ? '—' : amount(entry.unit_ex * entry.quantity * (cost ? -1 : 1))}
                    {editing && price === 0 && <div style={hint}>确认后忽略价值</div>}
                  </td>
                  <td style={hint}>{farmSource(entry.source)}{entry.reason && <div>{entry.reason}</div>}</td>
                  <td><div style={rowStyle}>
                    {editing ? <>
                      <button type="button" class="btn btn-sm btn-primary" disabled={!valid}
                        onClick={() => { if (valid) setPrice(entry.id, price); }}>确认补价</button>
                      <button type="button" class="btn btn-sm" onClick={() => setAction(null)}>取消</button>
                    </> : action?.kind === 'undo' && action.id === entry.id ? <>
                      <button type="button" class="btn btn-sm btn-danger"
                        onClick={() => { setAction(null); undo(entry.id); }}>确认撤销</button>
                      <button type="button" class="btn btn-sm" onClick={() => setAction(null)}>取消</button>
                    </> : <>
                      {canPrice && <button type="button" class="btn btn-sm btn-cyan"
                        onClick={() => setAction({ kind: 'price', id: entry.id, value: '' })}>补价</button>}
                      <button type="button" class="btn btn-sm"
                        onClick={() => setAction({ kind: 'undo', id: entry.id })}>撤销</button>
                    </>}
                  </div></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>}
    </>
  );
}

/** Keyed by scope: a draft never crosses realm, league, log directory or session boundaries. */
export function FarmLedger({ snap, activeSec }: { snap: LogSnapshot; activeSec: number }) {
  const { config, pushToast, refreshMarket, refreshingMarket } = useAppStore();
  const farmKey = shortcut(config, 'stash_scan');
  const priceKey = shortcut(config, 'price_check');
  const copy = copyAction(config);
  const { farm } = snap;
  const { scope } = farm;
  const runs = farmRuns(snap);
  const earnings = farmEarnings(farm);
  const [pinned, setPinned] = useState('');
  const [text, setText] = useState('');
  const [cost, setCost] = useState('');
  const [draft, setDraft] = useState<FarmDraft | null>(null);
  const [busy, setBusy] = useState('');
  const [error, setError] = useState('');
  const mounted = useRef(true);
  const pending = useRef(false);
  const costToken = useRef('');
  useEffect(() => () => { mounted.current = false; }, []);

  // Freeze the target on first edit, not just at preview time. Switching maps
  // during a paste must not silently assign a previous drop or cost to a new run.
  const target = pinned ? runs.find(r => r.run_id === pinned) : runs[0];
  const runId = target?.run_id || '';
  const tooLarge = useMemo(() => text.length > MAX_TEXT_BYTES ||
    new TextEncoder().encode(text).length > MAX_TEXT_BYTES, [text]);
  const compile = () => farmPlan(scope, runId, text, cost, draft, Date.now());
  const plan = compile();

  function clear() {
    costToken.current = '';
    setCost(''); setText(''); setPinned(''); setDraft(null); setError('');
  }
  function edit(index: number, patch: Partial<FarmEdit>) {
    setError('');
    setDraft(prev => prev && { ...prev, edits: prev.edits.map((row, i) => i === index ? { ...row, ...patch } : row) });
  }
  async function perform(label: string, fn: () => Promise<void>) {
    if (pending.current) return;
    pending.current = true;
    setBusy(label); setError('');
    try {
      await fn();
    } catch (e) {
      if (mounted.current) setError(String(e));
    } finally {
      pending.current = false;
      if (mounted.current) setBusy('');
    }
  }
  function preview() {
    if (!scope || !runId || !text.trim() || tooLarge) return;
    void perform('正在预览…', async () => {
      setDraft(null);
      const started = Date.now();
      const result = await api.farmPreview(scope, runId, text);
      if (mounted.current) setDraft(farmDraft(scope, runId, text, started, result));
    });
  }
  function commit() {
    const next = compile();
    if ('error' in next || !target) return;
    void perform('正在入账…', async () => {
      const token = next.token || (costToken.current ||= `cost:${crypto.randomUUID()}`);
      const result = await api.farmCommit(scope, runId, token, next.rows, next.costEx);
      if (!mounted.current) return;
      if (result?.farm?.scope !== scope) throw new Error('当前记录已变化，请核对明细后再操作。');
      clear();
      pushToast(`已记入 ${runLabel(target)}`, 'ok');
    });
  }
  function undo(id: string) {
    void perform('正在撤销…', async () => {
      const result = await api.farmUndo(scope, id);
      if (!mounted.current) return;
      if (result?.farm?.scope !== scope || result.farm.entries.some(row => row.id === id)) {
        throw new Error('请重新核对本轮明细。');
      }
      pushToast('已撤销该条记录。', 'ok');
    });
  }
  function setPrice(id: string, unitEx: number) {
    const entry = farm.entries.find(row => row.id === id);
    if (!scope || entry?.kind !== 'loot' || entry.unit_ex !== null) return;
    void perform('正在补价…', async () => {
      const result = await api.farmSetPrice(scope, id, unitEx);
      if (!mounted.current) return;
      const saved = result?.farm?.entries.find(row => row.id === id);
      if (result?.farm?.scope !== scope || saved?.kind !== 'loot' || saved.unit_ex !== unitEx ||
          saved.run_id !== entry.run_id || saved.quantity !== entry.quantity || saved.at !== entry.at) {
        throw new Error('补价结果与原记录不符，请核对本轮明细。');
      }
      pushToast(`${entry.name} 已补价，合计 ${amount(unitEx * entry.quantity)}。`, 'ok');
    });
  }

  return (
    <fieldset disabled={Boolean(busy)} style={{ display: 'flex', flexDirection: 'column', gap: 10, minWidth: 0, border: 0, padding: 0, margin: 0 }}>
      <div>
        <div style={{ ...rowStyle, justifyContent: 'space-between' }}>
          <h4 class="panel-title">本轮记账 · {snap.realm === 'cn' ? '国服' : '国际服'} {snap.league}</h4>
          <button type="button" class="btn btn-sm" disabled={!config || refreshingMarket} onClick={() => refreshMarket(true)}>
            <IconRefresh size={13} /> {refreshingMarket ? '刷新中…' : '刷新本服行情'}
          </button>
        </div>
        <p class="panel-sub">
          Client.txt 不含完整掉落。仅统计你确认的物品和投入，交易密语不代表成交。
          净额按已计价收入减投入计算；有效刷图满 60 秒后显示每小时净额，不含藏身处。
        </p>
        <p class="panel-sub">
          {farmSource(farm.source)} · 行情更新：{farm.updated_at || '未知'} ·
          {earnings.hasRate ? ` 1 D = ${amount(farm.d2e)}` : ' 暂无 D/E 汇率，按 E 统计'}。
          刷新后请重新预览，已入账单价保持不变。
        </p>
        <p class="panel-sub">
          {farmKey && `游戏内悬停物品，按 ${farmKey} 预览。`}
          {priceKey && `在 ${priceKey} 查价窗点「记到本图」。`}
          {copy !== 'off' && `国服游戏内 Ctrl+C 已关联${copy === 'farm' ? '记账预览' : '市集查价'}。`}
          也可在下方粘贴清单，确认后才入账。
        </p>
      </div>
      {farm.warning && <div class="notice notice-warn">{farm.warning}</div>}
      {farm.entries.length > 0 && <div class="chip-row">
        <span class="chip">已计价收入 {farm.priced ? amount(farm.income_ex) : '—'}</span>
        <span class="chip">投入 {amount(farm.cost_ex)}</span>
        <span class="chip">净额 {earnings.net}{earnings.known && earnings.hasRate && farm.net_div != null ? ` ≈ ${amount(farm.net_div, 'D')}` : ''}</span>
        {!!farm.unpriced && <span class="chip">待估 {farm.unpriced} 条 · 可在明细中补价</span>}
      </div>}
      {!runs.length && <div class="notice">本轮尚无可记账地图。请确认当前区服的日志路径，进入地图后再记账。</div>}
      {scope && (runs.length > 0 || pinned) && <>
        <div class="grid-2" style={{ gap: 12 }}>
          <label class="field">
            <span class="field-label">物品清单 · 可在此 Ctrl+V 粘贴完整物品文本</span>
            <textarea class="textarea" spellcheck={false} rows={4} value={text}
              placeholder={'每行一个准确的中英文物品名，最多 100 条。例如：\n神圣石 x2\n5x Exalted Orb'}
              onInput={e => {
                setPinned(pinned || runId); setText(e.currentTarget.value); setDraft(null); setError('');
              }} />
          </label>
          <div class="field">
            <label class="field">
              <span class="field-label">归属地图 · 编辑后固定，切换归属需重新预览</span>
              <select class="select" value={runId} onChange={e => {
                costToken.current = ''; setPinned(e.currentTarget.value); setDraft(null); setError('');
              }}>
                {!runId && <option value="" disabled>原地图已离开记录，请重新选择</option>}
                {runs.map(run => <option key={run.run_id} value={run.run_id}>
                  {run.run_id === snap.active_run?.run_id ? '本图 · ' : ''}{runLabel(run)}
                </option>)}
              </select>
            </label>
            <label class="field">
              <span class="field-label">本次追加投入（E，可单独记账）</span>
              <input class="input tabular" inputMode="decimal" value={cost} placeholder="留空不追加"
                onInput={e => { costToken.current = ''; setPinned(pinned || runId); setCost(e.currentTarget.value); setError(''); }} />
            </label>
          </div>
        </div>
        <div style={rowStyle}>
          <button type="button" class="btn btn-sm btn-cyan" disabled={!runId || !text.trim() || tooLarge || refreshingMarket} onClick={preview}>
            {draft ? '重新预览报价' : '预览并校对'}
          </button>
          <button type="button" class="btn btn-sm" disabled={!text && !cost && !pinned} onClick={clear}>清空待记</button>
          <span style={hint}>换图时保持已选地图，清空待记后默认选择当前图或最近一图。</span>
        </div>
        {draft && draft.preview.updated_at !== farm.updated_at &&
          <div class="notice notice-warn">行情时间已变化，当前预览仍使用原报价。重新预览会重置待记行的修改，不影响历史记录。</div>}
        {draft && <PreviewRows draft={draft} edit={edit} />}
        {tooLarge ? <div class="notice notice-warn">清单超过 64 KiB，请分批粘贴。</div>
          : 'error' in plan ? plan.error && <div class="panel-sub">{plan.error}</div>
            : <div style={rowStyle}>
              <span>{runLabel(target)} · {plan.rows.length} 条掉落 · 已计价 {amount(plan.income)} · 追加投入 {amount(plan.costEx)}</span>
              {plan.unpriced > 0 && <span style={{ color: 'var(--amber)' }}>{plan.unpriced} 条待估</span>}
              <button type="button" class="btn btn-primary" onClick={commit}>
                {plan.rows.length ? '确认入账' : `确认追加投入 ${amount(plan.costEx)}`}
              </button>
            </div>}
      </>}
      {busy && <span role="status" style={hint}>{busy}</span>}
      {error && <div class="notice notice-danger" role="alert">{error}</div>}
      <RunHistory snap={snap} activeSec={activeSec} undo={undo} setPrice={setPrice} />
    </fieldset>
  );
}
