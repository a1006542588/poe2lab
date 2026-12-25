import { useEffect, useRef, useState } from 'preact/hooks';
import { api, EXPEDITION_33_RUNES } from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { shortcut } from '../state/hotkeys';
import { marketInfo, matchesName, quoteInfo } from '../state/realmMarket';
import { formatShortPrice, SectionHeader, SegmentedControl, ToggleSwitch } from '../components/UiKit';
import { IconRefresh, IconTarget, IconZap } from '../components/Icons';
import type { ExpeditionIsland, RuneAdvisorReport } from '../types/ipc';
import { FarmLedger } from './assistant/FarmLedger';
import { farmClock, farmEarnings, formatHms, logStatus, scopedSnapshot } from './assistant/farmDisplay';

const BD_AVOID_OPTIONS: Array<{ tag: string; label: string }> = [
  { tag: 'physical', label: '免疫物理伤害' },
  { tag: 'fire', label: '免疫火焰伤害' },
  { tag: 'cold', label: '免疫冰霜伤害' },
  { tag: 'lightning', label: '免疫闪电伤害' },
  { tag: 'chaos', label: '免疫混沌伤害' },
  { tag: 'crit', label: '无法被暴击' },
  { tag: 'leech', label: '无法被偷取' },
  { tag: 'curse', label: '免疫诅咒' },
  { tag: 'ailment', label: '免疫元素异常' },
  { tag: 'cull_20', label: '20% 生命斩杀' },
  { tag: 'armour', label: '压制物理减伤 / 破甲' },
  { tag: 'flask', label: '禁药剂充能' },
];

export function AssistantHubPage() {
  const { config, market, logSnapshot: latest, expeditionPlan, patchConfig, refreshMarket, refreshingMarket, pushToast } = useAppStore();
  const logSnapshot = scopedSnapshot(config, latest);

  // Watchlist group & search state
  const [activeGroupId, setActiveGroupId] = useState(config?.live_price_watchlist?.groups?.[0]?.id || 'currency');
  const [searchItem, setSearchItem] = useState('');
  const [newGroupName, setNewGroupName] = useState('');

  // Expedition Advisor state
  const [priorityMode, setPriorityMode] = useState<'max_loot' | 'logbook_hunt' | 'safe_clear'>('max_loot');
  const [selectedRunes, setSelectedRunes] = useState<string[]>([]);
  const [digSites, setDigSites] = useState<number | null>(null);
  const [islandId, setIslandId] = useState<string>('');
  const [islands, setIslands] = useState<ExpeditionIsland[]>([]);
  const [runes, setRunes] = useState(EXPEDITION_33_RUNES);
  const [avoidOptions, setAvoidOptions] = useState(BD_AVOID_OPTIONS);
  const [boardText, setBoardText] = useState('');
  const [useVision, setUseVision] = useState(false);
  const [models, setModels] = useState<string[]>([]);
  const [model, setModel] = useState('');
  const [expError, setExpError] = useState('');
  const mounted = useRef(false);
  const island = islands.find((entry) => entry.id === islandId);
  const [runeReport, setRuneReport] = useState<RuneAdvisorReport | null>(null);
  const [scanningExp, setScanningExp] = useState(false);

  // Live 1-second clock + Manual Mapping Stopwatch (ticks live even between Client.txt events!)
  const [nowSec, setNowSec] = useState(() => Date.now() / 1000);
  const [swRunning, setSwRunning] = useState(false);
  const [swStartMs, setSwStartMs] = useState<number | null>(null);
  const [swBaseSec, setSwBaseSec] = useState(0);
  const [swLaps, setSwLaps] = useState<Array<{ idx: number; sec: number; at: string }>>([]);

  useEffect(() => {
    const t = setInterval(() => setNowSec(Date.now() / 1000), 1000);
    return () => clearInterval(t);
  }, []);

  const swElapsedSec = swRunning && swStartMs ? swBaseSec + Math.max(0, Math.floor((Date.now() - swStartMs) / 1000)) : swBaseSec;
  const clock = farmClock(logSnapshot, nowSec);
  const earnings = farmEarnings(logSnapshot?.farm);

  function toggleStopwatch() {
    if (swRunning) {
      setSwBaseSec(swElapsedSec);
      setSwStartMs(null);
      setSwRunning(false);
    } else {
      setSwStartMs(Date.now());
      setSwRunning(true);
    }
  }

  function recordStopwatchLap() {
    if (swElapsedSec <= 0) return;
    const nowStr = new Date().toLocaleTimeString('zh-CN', { hour12: false });
    setSwLaps((prev) => [{ idx: prev.length + 1, sec: swElapsedSec, at: nowStr }, ...prev].slice(0, 10));
    setSwBaseSec(0);
    setSwStartMs(swRunning ? Date.now() : null);
  }

  function resetStopwatch() {
    setSwRunning(false);
    setSwStartMs(null);
    setSwBaseSec(0);
    setSwLaps([]);
  }

  async function pickClientTxt() {
    try {
      const p = await api.pickFile('手动选择《流放之路 2》logs\\Client.txt', ['txt']);
      if (!p || !mounted.current) return;
      const result = await api.setClientTxtPath(p);
      const invalid = result.status === 'missing' || result.status === 'error';
      pushToast(`Client.txt · ${logStatus(result)}`, invalid ? 'err' : 'ok');
    } catch (e) {
      pushToast(`绑定日志失败：${String(e)}`, 'err');
    }
  }

  const ticker = config?.live_price_ticker;
  const watchlist = config?.live_price_watchlist;
  const bdAvoid = config?.expedition_bd_avoid || [];

  useEffect(() => {
    mounted.current = true;
    api.expeditionGetCatalogs().then((catalogs) => {
      if (!mounted.current) return;
      setIslands(catalogs.islands);
      setRunes(catalogs.runes);
      const options = [...BD_AVOID_OPTIONS];
      for (const r of catalogs.remnants) {
        if (!['special', 'loot'].includes(r.bd_tag) && !options.some((opt) => opt.tag === r.bd_tag)) {
          options.push({ tag: r.bd_tag, label: r.name_zh });
        }
      }
      setAvoidOptions(options);
    }).catch((err) => { if (mounted.current) setExpError(String(err)); });
    return () => { mounted.current = false; };
  }, []);

  useEffect(() => {
    if (!useVision) return;
    let current = true;
    setModel('');
    setModels([]);
    api.expeditionLocalModels().then((names) => {
      if (current) setModels(names);
    }).catch((err) => { if (current) setExpError(String(err)); });
    return () => { current = false; };
  }, [useVision]);

  useEffect(() => {
    let current = true;
    setRuneReport(null);
    api
      .expeditionOptimizeRunes({
        runes: selectedRunes,
        logbook_dig_sites: digSites,
        island_id: islandId || null,
      })
      .then((next) => { if (current) setRuneReport(next); })
      .catch((err) => { if (current) setExpError(String(err)); });
    return () => { current = false; };
  }, [selectedRunes, digSites, islandId]);

  const allItems = market?.items || [];
  const filteredSearch = searchItem.trim()
    ? allItems
        .filter(
          (i) =>
            i.name_cn.includes(searchItem.trim()) ||
            i.name_en.toLowerCase().includes(searchItem.trim().toLowerCase()),
        )
        .slice(0, 8)
    : [];

  const activeGroup = watchlist?.groups?.find((g) => g.id === activeGroupId) || watchlist?.groups?.[0];

  async function addItemToWatchlist(nameEn: string) {
    if (!watchlist || !activeGroup) return;
    const groups = watchlist.groups.map((g) =>
      g.id === activeGroup.id && !g.items.includes(nameEn) ? { ...g, items: [...g.items, nameEn] } : g,
    );
    const pinned = watchlist.pinned_items.includes(nameEn)
      ? watchlist.pinned_items
      : [...watchlist.pinned_items, nameEn];
    await patchConfig({ live_price_watchlist: { ...watchlist, groups, pinned_items: pinned } });
    setSearchItem('');
  }

  async function removeItemFromWatchlist(nameEn: string) {
    if (!watchlist || !activeGroup) return;
    const groups = watchlist.groups.map((g) =>
      g.id === activeGroup.id ? { ...g, items: g.items.filter((x) => x !== nameEn) } : g,
    );
    await patchConfig({ live_price_watchlist: { ...watchlist, groups } });
  }

  async function createWatchlistGroup() {
    if (!watchlist || !newGroupName.trim()) return;
    const id = `grp_${Date.now()}`;
    const groups = [...watchlist.groups, { id, name: newGroupName.trim(), items: [] }];
    await patchConfig({ live_price_watchlist: { ...watchlist, groups } });
    setActiveGroupId(id);
    setNewGroupName('');
    pushToast(`已新建关注分组「${newGroupName.trim()}」`, 'ok');
  }

  async function toggleTickerItem(nameEn: string) {
    if (!ticker) return;
    const exists = ticker.pinned_items.includes(nameEn);
    if (!exists && ticker.pinned_items.length >= 10) {
      pushToast('常驻透明物价条最多置顶 10 件物品，保持画面简洁。', 'info');
      return;
    }
    const next = exists
      ? ticker.pinned_items.filter((x) => x !== nameEn)
      : [...ticker.pinned_items, nameEn];
    await patchConfig({ live_price_ticker: { ...ticker, pinned_items: next } });
    await api.syncTickerOverlay();
  }

  async function updateTicker(partial: Record<string, any>) {
    if (!ticker) return;
    await patchConfig({ live_price_ticker: { ...ticker, ...partial } });
    await api.syncTickerOverlay();
  }

  async function toggleBdAvoid(tag: string) {
    const next = bdAvoid.includes(tag) ? bdAvoid.filter((t) => t !== tag) : [...bdAvoid, tag];
    await patchConfig({ expedition_bd_avoid: next });
  }

  function toggleRune(key: string) {
    setSelectedRunes((prev) => (prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]));
  }

  async function runExpeditionScan() {
    if (scanningExp) return;
    setScanningExp(true);
    setExpError('');
    try {
      if (useVision) {
        if (!model || (await window.confirm(
          `请确认：切回游戏，约 3 秒后截取一次主屏幕全屏（可能包含其他窗口），仅发送给本机 Ollama 的 ${model} 识图。工具不保存截图。`
        )) !== true) return;
        await new Promise((resolve) => setTimeout(resolve, 3000));
        if (!mounted.current) return;
      }
      const { plan, rune_report } = await api.expeditionScanScreen({
        bdAvoidTags: bdAvoid,
        priorityMode,
        manualRunes: selectedRunes,
        islandId: islandId || null,
        logbookDigSites: digSites,
        preferAi: useVision,
        ...(useVision ? { model, confirmed: true } : { fallbackText: boardText }),
      });
      if (!mounted.current) return;
      if (rune_report) setSelectedRunes(rune_report.resolved_runes.map((r) => r.key));
      pushToast(plan.decisions.length ? plan.placement_summary : '已分析符文组合，请核对风险提示。', 'info');
    } catch (err) {
      if (mounted.current) setExpError(String(err));
    } finally {
      setScanningExp(false);
    }
  }

  async function sendCmd(cmd: string) {
    const res = await api.sendGameCommand(cmd);
    pushToast(res?.message || res?.error || `已触发 ${cmd}`, res?.ok ? 'ok' : 'err');
  }

  const rareRunes = runes.filter((r) => r.is_rare);
  const normalRunes = runes.filter((r) => !r.is_rare);

  return (
    <div class="stage-inner">
      <SectionHeader
        title="游戏内助手指挥台"
        description="统一掌管实时物价双浮窗、先祖炸坟最优序号与 33 枚符文决策，以及实时刷图效率面板。"
      />

      {/* SECTION 1: Live Price Dual-Overlay Console (3 crisp blocks) */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">实时物价双浮窗控制台</h3>
            <p class="panel-sub">
              自由组合「多物品行情看板」与「屏幕边缘常驻透明物价条」，并支持国际服 / 国服独立智能刷新频率。
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" class="btn btn-sm" onClick={() => api.toggleOverlayWindow('watchlist_overlay')}>
              唤出行情看板
            </button>
            <button type="button" class="btn btn-sm btn-primary" disabled={!config || refreshingMarket} onClick={() => refreshMarket(true)}>
              <IconRefresh size={13} /> {refreshingMarket ? '刷新中…' : '立即刷新行情'}
            </button>
          </div>
        </div>

        {/* Block 1: Watchlist (Alt+M) + Block 2: Transparent Ticker */}
        <div class="grid-2">
          {/* Block 1 */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--gold)' }}>
              块 1 · 多物品行情看板 ({shortcut(config, 'watchlist_toggle') || '快捷键已禁用'})
            </div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {(watchlist?.groups || []).map((g) => (
                <button
                  key={g.id}
                  type="button"
                  class={`chip ${activeGroup?.id === g.id ? 'active' : ''}`}
                  onClick={() => setActiveGroupId(g.id)}
                >
                  {g.name} ({g.items.length})
                </button>
              ))}
            </div>

            <div style={{ display: 'flex', gap: 6 }}>
              <input
                class="input"
                placeholder="搜索添加关注物品（中文或英文名）..."
                value={searchItem}
                onInput={(e) => setSearchItem((e.target as HTMLInputElement).value)}
              />
              <input
                class="input"
                style={{ maxWidth: 130 }}
                placeholder="新建分组名"
                value={newGroupName}
                onInput={(e) => setNewGroupName((e.target as HTMLInputElement).value)}
              />
              <button type="button" class="btn btn-sm" onClick={createWatchlistGroup}>
                + 分组
              </button>
            </div>

            {filteredSearch.length > 0 && (
              <div class="chip-row">
                {filteredSearch.map((it) => (
                  <button
                    key={it.name_en}
                    type="button"
                    class="chip"
                    onClick={() => addItemToWatchlist(it.name_en)}
                  >
                    + {it.name_cn} ({formatShortPrice(it)})
                  </button>
                ))}
              </div>
            )}

            <div style={{ maxHeight: 190, overflowY: 'auto', border: '1px solid var(--border-subtle)', borderRadius: 8 }}>
              <table class="data-table">
                <thead>
                  <tr>
                    <th>物品</th>
                    <th>参考价</th>
                    <th style={{ textAlign: 'right' }}>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {(activeGroup?.items || []).map((nameEn) => {
                    const row = allItems.find((i) => matchesName(i, nameEn));
                    const inTicker = ticker?.pinned_items.includes(nameEn);
                    return (
                      <tr key={nameEn}>
                        <td>
                          <div style={{ fontWeight: 600 }}>{row?.name_cn || nameEn}</div>
                        </td>
                        <td class="tabular" title={quoteInfo(row)} style={{ color: 'var(--gold)' }}>
                          {row ? formatShortPrice(row) : '--'}{row?.stale && '（旧）'}
                        </td>
                        <td style={{ textAlign: 'right' }}>
                          <button
                            type="button"
                            class={`btn btn-sm ${inTicker ? 'btn-emerald' : ''}`}
                            style={{ marginRight: 6 }}
                            onClick={() => toggleTickerItem(nameEn)}
                          >
                            {inTicker ? '已在物价条' : '钉到物价条'}
                          </button>
                          <button
                            type="button"
                            class="btn btn-sm btn-ghost"
                            onClick={() => removeItemFromWatchlist(nameEn)}
                          >
                            移除
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Block 2 */}
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--cyan)' }}>
              块 2 · 常驻透明框物价条（当前置顶 {ticker?.pinned_items.length || 0} / 10）
            </div>
            <ToggleSwitch
              checked={Boolean(ticker?.enabled)}
              onChange={(v) => updateTicker({ enabled: v })}
              label="启用常驻透明框物价条"
              hint="刷图时无边框悬停显示核心通货与大货价格"
            />
            <div class="grid-2" style={{ gap: 10 }}>
              <div class="field">
                <label class="field-label">排列方向</label>
                <SegmentedControl<'horizontal' | 'vertical'>
                  value={(ticker?.orientation === 'vertical' ? 'vertical' : 'horizontal')}
                  onChange={(o) => updateTicker({ orientation: o })}
                  options={[
                    { value: 'horizontal', label: '横向条' },
                    { value: 'vertical', label: '竖向侧栏' },
                  ]}
                />
              </div>
              <div class="field">
                <label class="field-label">
                  <span>透明度</span>
                  <span class="tabular">{Math.round((ticker?.opacity ?? 0.86) * 100)}%</span>
                </label>
                <input
                  class="range"
                  type="range"
                  min={10}
                  max={95}
                  value={Math.round((ticker?.opacity ?? 0.86) * 100)}
                  onInput={(e) => updateTicker({ opacity: Number((e.target as HTMLInputElement).value) / 100 })}
                />
              </div>
            </div>

            <div class="grid-2" style={{ gap: 10 }}>
              <div class="field">
                <label class="field-label">
                  <span>字号缩放</span>
                  <span class="tabular">{(ticker?.scale ?? 1.0).toFixed(2)}×</span>
                </label>
                <input
                  class="range"
                  type="range"
                  min={75}
                  max={145}
                  value={Math.round((ticker?.scale ?? 1.0) * 100)}
                  onInput={(e) => updateTicker({ scale: Number((e.target as HTMLInputElement).value) / 100 })}
                />
              </div>
              <div class="field">
                <label class="field-label">屏幕坐标 (X, Y) 立刻定位</label>
                <div style={{ display: 'flex', gap: 6 }}>
                  <input
                    class="input mono"
                    type="number"
                    value={ticker?.x ?? 24}
                    onChange={(e) => updateTicker({ x: Number((e.target as HTMLInputElement).value) })}
                  />
                  <input
                    class="input mono"
                    type="number"
                    value={ticker?.y ?? 18}
                    onChange={(e) => updateTicker({ y: Number((e.target as HTMLInputElement).value) })}
                  />
                </div>
              </div>
            </div>

            <div class="grid-2" style={{ gap: 10 }}>
              <ToggleSwitch
                checked={Boolean(ticker?.click_through)}
                onChange={(v) => updateTicker({ click_through: v })}
                label="鼠标穿透锁定"
              />
              <ToggleSwitch
                checked={Boolean(ticker?.only_in_game)}
                onChange={(v) => updateTicker({ only_in_game: v })}
                label="仅游戏前台显示"
              />
            </div>
          </div>
        </div>

        <hr class="divider" />

        {/* Block 3: Dual-Realm Smart Refresh Interval */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 14, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 13, fontWeight: 700, color: 'var(--text-1)' }}>块 3 · 双服智能刷新频率</span>
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--text-2)' }}>
              <span>国际服：</span>
              <select
                class="select"
                style={{ width: 112, padding: '5px 8px' }}
                value={watchlist?.refresh_minutes_global ?? 15}
                onChange={(e) =>
                  watchlist &&
                  patchConfig({
                    live_price_watchlist: {
                      ...watchlist,
                      refresh_minutes_global: Number((e.target as HTMLSelectElement).value),
                    },
                  })
                }
              >
                <option value={5}>每 5 分钟</option>
                <option value={15}>每 15 分钟</option>
                <option value={30}>每 30 分钟</option>
                <option value={60}>每 60 分钟</option>
                <option value={0}>仅手动</option>
              </select>
            </label>
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--text-2)' }}>
              <span>腾讯国服：</span>
              <select
                class="select"
                style={{ width: 112, padding: '5px 8px' }}
                value={watchlist?.refresh_minutes_cn ?? 30}
                onChange={(e) =>
                  watchlist &&
                  patchConfig({
                    live_price_watchlist: {
                      ...watchlist,
                      refresh_minutes_cn: Number((e.target as HTMLSelectElement).value),
                    },
                  })
                }
              >
                <option value={15}>每 15 分钟</option>
                <option value={30}>每 30 分钟</option>
                <option value={60}>每 60 分钟</option>
                <option value={0}>仅手动</option>
              </select>
            </label>
          </div>
          <div class="tabular" style={{ fontSize: 12, color: 'var(--text-3)' }}>
            {marketInfo(market)}{market?.available && ` · 共载入 ${market.item_count} 条行情`}
          </div>
        </div>
      </section>

      {/* SECTION 2: Expedition Optimal Detonation & 33-Rune Advisor (Alt+F) */}
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">
              <IconTarget size={16} color="var(--gold)" />
              <span>炸坟顺序与符文组合 ({shortcut(config, 'expedition_overlay') || '快捷键已禁用'})</span>
            </h3>
            <p class="panel-sub">
              勾选流派禁忌，按收益和风险排序。致命词条始终排除。
            </p>
          </div>
          <button
            type="button"
            class="btn btn-primary btn-lg"
            onClick={runExpeditionScan}
            disabled={scanningExp || (useVision ? !model : !boardText.trim() && !selectedRunes.length)}
          >
            <IconTarget size={15} />
            {scanningExp ? '分析中…' : useVision ? '确认本次识图' : '本地分析并显示浮层'}
          </button>
        </div>

        <div class="grid-2">
          <div class="field">
            <label class="field-label">当前流派禁忌（选中后自动排除）</label>
            <div class="chip-row">
              {avoidOptions.map((opt) => (
                <button
                  key={opt.tag}
                  type="button"
                  class={`chip ${bdAvoid.includes(opt.tag) ? 'danger' : ''}`}
                  disabled={scanningExp}
                  onClick={() => toggleBdAvoid(opt.tag)}
                >
                  {bdAvoid.includes(opt.tag) ? '⛔ ' : ''}
                  {opt.label}
                </button>
              ))}
            </div>
          </div>

          <div class="field">
            <label class="field-label">引爆收益优先级模式</label>
            <SegmentedControl<'max_loot' | 'logbook_hunt' | 'safe_clear'>
              value={priorityMode}
              onChange={setPriorityMode}
              options={[
                { value: 'max_loot', label: '综合收益' },
                { value: 'logbook_hunt', label: '秘藏日志' },
                { value: 'safe_clear', label: '稳健清场' },
              ]}
            />
            <ToggleSwitch checked={useVision} disabled={scanningExp}
              onChange={(active) => { setUseVision(active); setExpError(''); }}
              label="可选：本机 Ollama 识图" hint="关闭时只读取下方输入，不截图；开启后每次单独确认。" />
            {useVision ? (
              <select class="select" value={model} disabled={scanningExp}
                onChange={(e) => setModel(e.currentTarget.value)} aria-label="本机视觉模型">
                <option value="">请选择已安装且支持图片的模型</option>
                {models.map((name) => <option key={name} value={name}>{name}</option>)}
              </select>
            ) : (
              <textarea class="input" rows={4} maxLength={12000} value={boardText} disabled={scanningExp}
                onInput={(e) => setBoardText(e.currentTarget.value)}
                aria-label="遗迹词条与符文"
                placeholder={'每行一条词缀，用空行或 --- 分隔遗迹。\n可另起一行：符文：力量符文 丰饶符文 时间符文'} />
            )}
            <small class="muted">识别到的符文列表优先；未提供列表时使用下方手选符文。</small>
            {expError && <div class="notice notice-danger">{expError}</div>}
            {expeditionPlan && (
              <div class="notice" style={{ marginTop: 6 }}>
                上次分析：{expeditionPlan.placement_summary}
                {expeditionPlan.warnings?.map((text) => <div key={text}>{text}</div>)}
              </div>
            )}
          </div>
        </div>

        <hr class="divider" />

        {/* 33-Rune Interactive Selector */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 10 }}>
            <div style={{ fontSize: 13.5, fontWeight: 700 }}>
              33 枚航海炸坟符文协同推演（已选 {selectedRunes.length} 枚）
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--text-2)' }}>
                <span>挖坟岛坑数：</span>
                <input
                  class="input mono"
                  style={{ width: 64, padding: '4px 8px' }}
                  type="number"
                  min={0}
                  max={6}
                  step={1}
                  disabled={island?.digs === 0 || scanningExp}
                  value={digSites ?? ''}
                  placeholder={String(island?.digs ?? '—')}
                  onInput={(e) => {
                    const n = e.currentTarget.valueAsNumber;
                    setDigSites(Number.isFinite(n) ? Math.max(0, Math.min(6, Math.trunc(n))) : null);
                  }}
                />
              </label>
              <select
                class="select"
                style={{ width: 170, padding: '5px 8px' }}
                value={islandId}
                disabled={scanningExp}
                onChange={(e) => { setIslandId(e.currentTarget.value); setDigSites(null); }}
              >
                <option value="">选择海岛 / 手动填坑数</option>
                {islands.map((entry) => (
                  <option key={entry.id} value={entry.id}>
                    {entry.grade} · {entry.name} · {entry.digs} 坑 · {entry.detail}
                  </option>
                ))}
              </select>
              <button type="button" class="btn btn-sm btn-ghost" disabled={scanningExp} onClick={() => setSelectedRunes([])}>
                清空已选
              </button>
            </div>
          </div>

          <div class="field">
            <div class="field-label">{rareRunes.length} 枚稀有大符文（悬停查看原名和效果）</div>
            <div class="chip-row">
              {rareRunes.map((r) => (
                <button
                  key={r.key}
                  type="button"
                  class={`chip ${selectedRunes.includes(r.key) ? 'active' : ''}`}
                  title={[r.game_name, r.desc].filter(Boolean).join(' · ')}
                  disabled={scanningExp}
                  onClick={() => toggleRune(r.key)}
                >
                  <span style={{ color: 'var(--gold)' }}>★</span> {r.zh}
                  <span style={{ opacity: 0.6 }}>{r.tier}</span>
                </button>
              ))}
            </div>
          </div>

          <div class="field">
            <div class="field-label">{normalRunes.length} 枚普通符文（红色标记为高危陷阱）</div>
            <div class="chip-row">
              {normalRunes.map((r) => {
                const picked = selectedRunes.includes(r.key);
                const isTrap = r.tier === 'TRAP';
                return (
                  <button
                    key={r.key}
                    type="button"
                    class={`chip ${picked ? (isTrap ? 'danger' : 'active') : ''}`}
                    title={[r.game_name, r.desc].filter(Boolean).join(' · ')}
                    disabled={scanningExp}
                    onClick={() => toggleRune(r.key)}
                  >
                    {isTrap && <span style={{ color: 'var(--crimson)' }}>⚠</span>} {r.zh}
                  </button>
                );
              })}
            </div>
          </div>

          {runeReport && (
            <div class="grid-2" style={{ gap: 10 }}>
              <div class={`notice ${runeReport.lethal_traps.length ? 'notice-danger' : ''}`}>
                <div style={{ fontWeight: 700, marginBottom: 4 }}>
                  {runeReport.lethal_traps.length ? '危险组合：请先拆开再排序' :
                    runeReport.priority_order.length ? `评级 ${runeReport.overall_grade} · ${runeReport.priority_order.join(' → ')}` : '请在上方点选符文'}
                </div>
                {runeReport.warnings?.map((message, i) => <div key={i}>{message}</div>)}
                {!runeReport.lethal_traps.length && runeReport.synergy_combos.map((c) => (
                  <div key={c.combo_name} style={{ marginTop: 4 }}>
                    <strong>{c.combo_name}</strong>：{c.advice}
                  </div>
                ))}
                {runeReport.aldur_saga_advice && (
                  <div style={{ marginTop: 6, color: runeReport.aldur_saga_advice.should_invest ? 'var(--emerald)' : 'var(--amber)' }}>
                    <strong>{runeReport.aldur_saga_advice.verdict}</strong> — {runeReport.aldur_saga_advice.reason}
                  </div>
                )}
              </div>

              <div class={`notice ${runeReport.lethal_traps.length ? 'notice-danger' : ''}`}>
                <div style={{ fontWeight: 700, marginBottom: 4 }}>高危暴毙组合检测</div>
                {runeReport.lethal_traps.length === 0 ? (
                  <div>尚未命中已知危险组合，仍需核对流派与实际词条。</div>
                ) : (
                  runeReport.lethal_traps.map((t) => (
                    <div key={t.combo_name} style={{ marginTop: 4 }}>
                      <strong>{t.combo_name}</strong>：{t.advice}
                    </div>
                  ))
                )}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* SECTION 3: Live Mapping Profit, Real-Time Stopwatch & Compliant Single-Action Buttons */}
      <section class="panel">
        <div class="panel-head" style={{ flexWrap: 'wrap' }}>
          <div>
            <h3 class="panel-title">刷图计时与收益统计 · {logStatus(logSnapshot)}</h3>
            <p class="panel-sub" title={logSnapshot?.path}>
              {clock.live ? '当前区域' : '最近区域'}：<strong>{logSnapshot?.current_zone || '等待进入游戏'}</strong>
              {clock.zone > 0 ? ` · 停留 ${formatHms(clock.zone)}` : ''}
              {logSnapshot?.detected_character ? ` · 角色 ${logSnapshot.detected_character}` : ''}
              {logSnapshot?.status === 'missing' && ' · 请手动选择对应区服的 Client.txt'}
              {logSnapshot?.status === 'error' && ' · 请检查日志路径与读取权限'}
              {logSnapshot?.status === 'idle' && ' · 尚无新区域事件'}
              {logSnapshot?.status === 'offline' && ' · 计时已停止'}
            </p>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <button type="button" class="btn btn-sm btn-cyan" onClick={() => api.toggleOverlayWindow('hud_overlay')}>
              唤出 HUD ({shortcut(config, 'map_hud') || '快捷键已禁用'})
            </button>
            <button type="button" class="btn btn-sm" onClick={pickClientTxt}>
              选择 Client.txt
            </button>
            <button type="button" class="btn btn-sm" onClick={() => sendCmd('/hideout')}>
              <IconZap size={13} /> 回藏身处 ({shortcut(config, 'hideout') || '快捷键已禁用'})
            </button>
            <button type="button" class="btn btn-sm" onClick={() => sendCmd('/reloaditemfilter')}>
              重载过滤 ({shortcut(config, 'reload_filter') || '快捷键已禁用'})
            </button>
            <button type="button" class="btn btn-sm" onClick={() => sendCmd('/remaining')}>
              查剩余怪
            </button>
          </div>
        </div>

        {/* Live Stopwatch + Real-Time Map Duration Row */}
        <div class="grid-4">
          <div class="panel" style={{ padding: 12, background: 'var(--bg-input)', borderColor: clock.running ? 'rgba(56, 189, 248, 0.45)' : undefined }}>
            <div style={{ fontSize: 12, color: 'var(--text-2)', display: 'flex', justifyContent: 'space-between' }}>
              <span>{clock.running ? '本图有效耗时' : logSnapshot?.active_run ? '本图已暂停' : '当前区域停留'}</span>
              <span style={{ fontSize: 11, color: 'var(--text-3)' }}>均 {logSnapshot?.run_count ? formatHms(logSnapshot.avg_sec) : '—'}</span>
            </div>
            <div class="tabular mono" style={{ fontSize: 22, fontWeight: 700, color: clock.running ? 'var(--cyan)' : 'var(--text-1)', marginTop: 2 }}>
              {logSnapshot?.active_run ? formatHms(clock.active) : clock.live ? formatHms(clock.zone) : '—'}
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
              最快 {logSnapshot?.run_count ? formatHms(logSnapshot.fast_sec) : '—'} · 藏身处占比 {logSnapshot?.hideout_pct ?? 0}%
            </div>
          </div>

          <div class="panel" style={{ padding: 12, background: 'var(--bg-input)' }}>
            <div style={{ fontSize: 12, color: 'var(--text-2)', display: 'flex', justifyContent: 'space-between' }}>
              <span>累计有效刷图时长</span>
              <span style={{ fontSize: 11, color: 'var(--cyan)' }}>{logSnapshot?.run_count ? logSnapshot.maps_per_hour : '—'} 图/h</span>
            </div>
            <div class="tabular mono" style={{ fontSize: 22, fontWeight: 700, color: 'var(--gold)', marginTop: 2 }}>
              {formatHms(clock.total)}
              <span style={{ fontSize: 12.5, color: 'var(--text-2)', marginLeft: 8 }}>已结束 {logSnapshot?.run_count ?? 0} 图</span>
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
              藏身处累计 {formatHms(logSnapshot?.hideout_sec || 0)}
            </div>
          </div>

          <div class="panel" style={{ padding: 12, background: 'var(--bg-input)' }}>
            <div style={{ fontSize: 12, color: 'var(--text-2)' }}>每小时净额 · 仅已计价记录</div>
            <div class="tabular" style={{ fontSize: 22, fontWeight: 700, color: earnings.negative ? 'var(--crimson)' : 'var(--emerald)', marginTop: 2 }}>
              {earnings.known ? earnings.hourly : earnings.net}
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
              {earnings.known && `本轮净额 ${earnings.net} · `}死亡 {logSnapshot?.total_deaths ?? 0} 次 · 交易密语 {logSnapshot?.trade_whisper_count ?? 0}
            </div>
          </div>

          <div class="panel" style={{ padding: 12, background: 'var(--bg-input)', borderColor: swRunning ? 'rgba(230, 184, 106, 0.48)' : undefined }}>
            <div style={{ fontSize: 12, color: 'var(--text-2)', display: 'flex', justifyContent: 'space-between' }}>
              <span>手动刷图秒表</span>
              <span style={{ fontSize: 11, color: swRunning ? 'var(--emerald)' : 'var(--text-3)' }}>
                {swRunning ? '计时中' : '就绪'}
              </span>
            </div>
            <div class="tabular mono" style={{ fontSize: 22, fontWeight: 700, color: swRunning ? 'var(--gold)' : 'var(--text-1)', marginTop: 2 }}>
              {formatHms(swElapsedSec)}
            </div>
            <div style={{ display: 'flex', gap: 5, marginTop: 4 }}>
              <button type="button" class={`btn btn-sm ${swRunning ? 'btn-danger' : 'btn-primary'}`} style={{ padding: '2px 8px', fontSize: 11 }} onClick={toggleStopwatch}>
                {swRunning ? '暂停' : '开始'}
              </button>
              <button type="button" class="btn btn-sm" style={{ padding: '2px 7px', fontSize: 11 }} onClick={recordStopwatchLap} disabled={swElapsedSec <= 0}>
                记一圈
              </button>
              <button type="button" class="btn btn-sm btn-ghost" style={{ padding: '2px 6px', fontSize: 11 }} onClick={resetStopwatch}>
                清零
              </button>
            </div>
          </div>
        </div>

        {swLaps.length > 0 && (
          <div class="chip-row" style={{ marginTop: 2 }}>
            <span style={{ fontSize: 11.5, color: 'var(--text-3)', alignSelf: 'center' }}>手动计圈：</span>
            {swLaps.map((lp) => (
              <span key={lp.idx} class="chip mono" style={{ fontSize: 11.5 }}>
                #{lp.idx} {formatHms(lp.sec)} ({lp.at})
              </span>
            ))}
          </div>
        )}

        {logSnapshot?.farm
          ? <FarmLedger key={`${logSnapshot.session_id}:${logSnapshot.farm.scope}`} snap={logSnapshot} activeSec={clock.active} />
          : <div class="notice">正在同步当前区服与赛季的刷图记录…</div>}
      </section>
    </div>
  );
}
