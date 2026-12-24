import { useEffect, useState } from 'preact/hooks';
import { api, EXPEDITION_33_RUNES } from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { marketInfo, matchesName, quoteInfo } from '../state/realmMarket';
import { formatDuration, formatShortPrice, SectionHeader, SegmentedControl, ToggleSwitch } from '../components/UiKit';
import { IconRefresh, IconTarget, IconZap } from '../components/Icons';
import type { RuneAdvisorReport } from '../types/ipc';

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
  { tag: 'armour', label: '无视物理减伤' },
  { tag: 'flask', label: '禁药剂充能' },
];

export function AssistantHubPage() {
  const { config, market, logSnapshot, expeditionPlan, patchConfig, refreshMarket, refreshingMarket, pushToast } = useAppStore();

  // Watchlist group & search state
  const [activeGroupId, setActiveGroupId] = useState(config?.live_price_watchlist?.groups?.[0]?.id || 'currency');
  const [searchItem, setSearchItem] = useState('');
  const [newGroupName, setNewGroupName] = useState('');

  // Expedition Advisor state
  const [priorityMode, setPriorityMode] = useState<'max_loot' | 'logbook_hunt' | 'safe_clear'>('max_loot');
  const [selectedRunes, setSelectedRunes] = useState<string[]>(['power', 'opulent', 'time']);
  const [digSites, setDigSites] = useState<number>(4);
  const [islandId, setIslandId] = useState<string>('');
  const [runeReport, setRuneReport] = useState<RuneAdvisorReport | null>(null);
  const [scanningExp, setScanningExp] = useState(false);

  // Live 1-second clock + Manual Mapping Stopwatch (ticks live even between Client.txt events!)
  const [nowSec, setNowSec] = useState(() => Math.floor(Date.now() / 1000));
  const [swRunning, setSwRunning] = useState(false);
  const [swStartMs, setSwStartMs] = useState<number | null>(null);
  const [swBaseSec, setSwBaseSec] = useState(0);
  const [swLaps, setSwLaps] = useState<Array<{ idx: number; sec: number; at: string }>>([]);

  useEffect(() => {
    const t = setInterval(() => setNowSec(Math.floor(Date.now() / 1000)), 1000);
    return () => clearInterval(t);
  }, []);

  const swElapsedSec = swRunning && swStartMs ? swBaseSec + Math.max(0, Math.floor((Date.now() - swStartMs) / 1000)) : swBaseSec;
  const liveActiveMapSec =
    logSnapshot?.in_map && logSnapshot?.active_run?.start_ts
      ? Math.max(0, nowSec - Math.floor(logSnapshot.active_run.start_ts))
      : 0;
  const liveZoneStaySec =
    logSnapshot?.zone_start_ts && logSnapshot.zone_start_ts > 0
      ? Math.max(0, nowSec - Math.floor(logSnapshot.zone_start_ts))
      : 0;
  const liveTotalMapSec = (logSnapshot?.total_map_sec || 0) + liveActiveMapSec;

  function formatHms(sec: number): string {
    const s = Math.max(0, Math.floor(sec));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    const pad = (n: number) => String(n).padStart(2, '0');
    return h > 0 ? `${pad(h)}:${pad(m)}:${pad(r)}` : `${pad(m)}:${pad(r)}`;
  }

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
    const p = await api.pickFile('手动选择《流放之路 2》logs\\Client.txt', ['txt']);
    if (!p) return;
    await api.setClientTxtPath(p);
    pushToast(`已绑定日志文件：${p}`, 'ok');
  }

  const ticker = config?.live_price_ticker;
  const watchlist = config?.live_price_watchlist;
  const bdAvoid = config?.expedition_bd_avoid || [];

  useEffect(() => {
    api
      .expeditionOptimizeRunes({
        runes: selectedRunes,
        logbook_dig_sites: digSites,
        island_id: islandId || null,
      })
      .then(setRuneReport)
      .catch(() => {});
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
    setScanningExp(true);
    try {
      const plan = await api.expeditionScanScreen({
        bdAvoidTags: bdAvoid,
        priorityMode,
        preferAi: false,
      });
      await api.showOverlayWindow('expedition_overlay', false);
      pushToast(plan.placement_summary || '炸坟分析完成，已弹出透明序号浮层！', 'ok');
    } catch (err: any) {
      pushToast(`炸坟截屏分析失败：${String(err)}`, 'err');
    } finally {
      setScanningExp(false);
    }
  }

  async function sendCmd(cmd: string) {
    const res = await api.sendGameCommand(cmd);
    pushToast(res?.message || res?.error || `已触发 ${cmd}`, res?.ok ? 'ok' : 'err');
  }

  const rareRunes = EXPEDITION_33_RUNES.filter((r) => r.is_rare);
  const normalRunes = EXPEDITION_33_RUNES.filter((r) => !r.is_rare);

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
              自由组合「Alt+M 多物品行情看板」与「屏幕边缘常驻透明物价条」，并支持国际服 / 国服独立智能刷新频率。
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" class="btn btn-sm" onClick={() => api.toggleOverlayWindow('watchlist_overlay')}>
              唤出 Alt+M 行情看板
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
              块 1 · 多物品行情看板 (Alt+M)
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
              <span>炸坟最优选择 & 33 枚符文优化顾问 (Alt+F)</span>
            </h3>
            <p class="panel-sub">
              勾选你当前 BD 绝对不能碰的免疫词缀，一键截屏自动算出 ①→②→③ 最高乘区引爆顺序并红牌避雷；下方支持 33 枚航海符文组合推演。
            </p>
          </div>
          <button
            type="button"
            class="btn btn-primary btn-lg"
            onClick={runExpeditionScan}
            disabled={scanningExp}
          >
            <IconTarget size={15} />
            {scanningExp ? '正在分析当前石碑...' : '截屏分析当前炸坟石碑（弹透明序号浮层）'}
          </button>
        </div>

        <div class="grid-2">
          <div class="field">
            <label class="field-label">当前 BD 绝对禁忌免疫标签（命中即标红牌避雷）</label>
            <div class="chip-row">
              {BD_AVOID_OPTIONS.map((opt) => (
                <button
                  key={opt.tag}
                  type="button"
                  class={`chip ${bdAvoid.includes(opt.tag) ? 'danger' : ''}`}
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
                { value: 'max_loot', label: '综合最高收益' },
                { value: 'logbook_hunt', label: '狂刷秘藏日志' },
                { value: 'safe_clear', label: '纯箱子/稳健清场' },
              ]}
            />
            {expeditionPlan && (
              <div class="notice notice-ok" style={{ marginTop: 6 }}>
                {expeditionPlan.placement_summary}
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
                  value={digSites}
                  onInput={(e) => setDigSites(Number((e.target as HTMLInputElement).value))}
                />
              </label>
              <select
                class="select"
                style={{ width: 170, padding: '5px 8px' }}
                value={islandId}
                onChange={(e) => setIslandId((e.target as HTMLSelectElement).value)}
              >
                <option value="">普通海岛</option>
                <option value="ExpeditionLogBook_Heath">S级 · 天陨荒原 (Heath)</option>
                <option value="ExpeditionSubArea_OlrothBoss">BOSS 岛 (无大坑)</option>
              </select>
              <button type="button" class="btn btn-sm btn-ghost" onClick={() => setSelectedRunes([])}>
                清空已选
              </button>
            </div>
          </div>

          <div class="field">
            <div class="field-label">10 枚稀有大符文（金色高亮 · 优先放置首爆位）</div>
            <div class="chip-row">
              {rareRunes.map((r) => (
                <button
                  key={r.key}
                  type="button"
                  class={`chip ${selectedRunes.includes(r.key) ? 'active' : ''}`}
                  title={r.desc}
                  onClick={() => toggleRune(r.key)}
                >
                  <span style={{ color: 'var(--gold)' }}>★</span> {r.zh}
                  <span style={{ opacity: 0.6 }}>{r.tier}</span>
                </button>
              ))}
            </div>
          </div>

          <div class="field">
            <div class="field-label">23 枚普通符文（红色标记为高危陷阱）</div>
            <div class="chip-row">
              {normalRunes.map((r) => {
                const picked = selectedRunes.includes(r.key);
                const isTrap = r.tier === 'TRAP';
                return (
                  <button
                    key={r.key}
                    type="button"
                    class={`chip ${picked ? (isTrap ? 'danger' : 'active') : ''}`}
                    title={r.desc}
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
              <div class="notice notice-ok">
                <div style={{ fontWeight: 700, marginBottom: 4 }}>
                  综合评级：{runeReport.overall_grade} 级 · 推荐点亮顺序：
                  {runeReport.priority_order.length ? runeReport.priority_order.join(' → ') : '请在上方点选符文'}
                </div>
                {runeReport.synergy_combos.map((c) => (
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
                  <div>当前所选符文未触发致命连环陷阱，可放心引爆。</div>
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
        <div class="panel-head">
          <div>
            <h3 class="panel-title">刷图实时计时与收益统计（Client.txt 零侵入监控 + 实时秒表）</h3>
            <p class="panel-sub">
              当前区域：<strong>{logSnapshot?.current_zone || '等待进入游戏'}</strong>
              {liveZoneStaySec > 0 && liveZoneStaySec < 86400 ? ` · 停留 ${formatHms(liveZoneStaySec)}` : ''}
              {logSnapshot?.detected_character ? ` · 角色 ${logSnapshot.detected_character}` : ''}
              {logSnapshot?.path ? '' : ' · 尚未检测到 Client.txt，可点击右侧手动选择'}
            </p>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <button type="button" class="btn btn-sm btn-cyan" onClick={() => api.toggleOverlayWindow('hud_overlay')}>
              唤出 HUD (Alt+H)
            </button>
            <button type="button" class="btn btn-sm" onClick={pickClientTxt}>
              选择 Client.txt
            </button>
            <button type="button" class="btn btn-sm" onClick={() => sendCmd('/hideout')}>
              <IconZap size={13} /> 回藏身处 (F5)
            </button>
            <button type="button" class="btn btn-sm" onClick={() => sendCmd('/reloaditemfilter')}>
              重载过滤 (F6)
            </button>
            <button type="button" class="btn btn-sm" onClick={() => sendCmd('/remaining')}>
              查剩余怪
            </button>
          </div>
        </div>

        {/* Live Stopwatch + Real-Time Map Duration Row */}
        <div class="grid-4">
          <div class="panel" style={{ padding: 12, background: 'var(--bg-input)', borderColor: logSnapshot?.in_map ? 'rgba(56, 189, 248, 0.45)' : undefined }}>
            <div style={{ fontSize: 12, color: 'var(--text-2)', display: 'flex', justifyContent: 'space-between' }}>
              <span>{logSnapshot?.in_map ? '🟢 本图实时计时' : '当前区域停留'}</span>
              <span style={{ fontSize: 11, color: 'var(--text-3)' }}>均 {formatDuration(logSnapshot?.avg_sec || 0)}</span>
            </div>
            <div class="tabular mono" style={{ fontSize: 22, fontWeight: 700, color: logSnapshot?.in_map ? 'var(--cyan)' : 'var(--text-1)', marginTop: 2 }}>
              {logSnapshot?.in_map
                ? formatHms(liveActiveMapSec)
                : liveZoneStaySec > 0 && liveZoneStaySec < 86400
                ? formatHms(liveZoneStaySec)
                : '00:00'}
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
              最快 {formatDuration(logSnapshot?.fast_sec || 0)} · 藏身处占比 {logSnapshot?.hideout_pct ?? 0}%
            </div>
          </div>

          <div class="panel" style={{ padding: 12, background: 'var(--bg-input)' }}>
            <div style={{ fontSize: 12, color: 'var(--text-2)', display: 'flex', justifyContent: 'space-between' }}>
              <span>累计刷图时长 / 图数</span>
              <span style={{ fontSize: 11, color: 'var(--cyan)' }}>{logSnapshot?.maps_per_hour ?? 0} 图/h</span>
            </div>
            <div class="tabular mono" style={{ fontSize: 22, fontWeight: 700, color: 'var(--gold)', marginTop: 2 }}>
              {formatHms(liveTotalMapSec)}
              <span style={{ fontSize: 12.5, color: 'var(--text-2)', marginLeft: 8 }}>{logSnapshot?.run_count ?? 0} 图</span>
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
              藏身处累计 {formatHms(logSnapshot?.hideout_sec || 0)}
            </div>
          </div>

          <div class="panel" style={{ padding: 12, background: 'var(--bg-input)' }}>
            <div style={{ fontSize: 12, color: 'var(--text-2)' }}>预估每小时收益 / 净赚</div>
            <div class="tabular" style={{ fontSize: 22, fontWeight: 700, color: 'var(--emerald)', marginTop: 2 }}>
              {(logSnapshot?.div_per_hour ?? 0).toFixed(2)} D/h
            </div>
            <div style={{ fontSize: 11, color: 'var(--text-3)', marginTop: 2 }}>
              本轮净赚 {(logSnapshot?.net_div ?? 0).toFixed(2)} D · 死亡 {logSnapshot?.total_deaths ?? 0} 次 · 密语 {logSnapshot?.trade_whisper_count ?? 0}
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

        {logSnapshot && logSnapshot.recent_runs.length > 0 && (
          <table class="data-table">
            <thead>
              <tr>
                <th>地图区域</th>
                <th>开始时间</th>
                <th>耗时</th>
                <th>传送门</th>
                <th>死亡</th>
                <th>密语</th>
              </tr>
            </thead>
            <tbody>
              {logSnapshot.recent_runs.slice(0, 6).map((r, i) => (
                <tr key={`${r.start_time}_${i}`}>
                  <td>{r.zone}</td>
                  <td class="tabular">{r.start_time}</td>
                  <td class="tabular">{formatDuration(r.duration_sec)}</td>
                  <td class="tabular">{r.portals}</td>
                  <td class="tabular" style={{ color: r.deaths > 0 ? 'var(--crimson)' : 'var(--text-2)' }}>{r.deaths}</td>
                  <td class="tabular">{r.whispers}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
