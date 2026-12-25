import { useEffect, useRef, useState } from 'preact/hooks';
import {
  api,
  isTauriRuntime,
  FILTER_PRESETS_DEFAULT,
  FILTER_THEMES_DEFAULT,
  patchGameDir,
} from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { hotkeyStatus, shortcut } from '../state/hotkeys';
import { hasRates } from '../state/realmMarket';
import { RestoreButton, usePatchConfirmation } from '../components/PatchConfirmation';
import { LootGroundPreview } from '../components/LootGroundPreview';
import { FilterTierPicker } from '../components/FilterTierPicker';
import { isVoicePack, useFilterAppearance } from './workshop/filterAppearance';
import { patchBundleOptions } from './workshop/patchBundleOptions';
import { SectionHeader, SegmentedControl, ToggleSwitch } from '../components/UiKit';
import { IconCheck, IconRocket, IconZap } from '../components/Icons';
import type {
  BoxSizePreset,
  FilterPresetId,
  FilterThemeId,
  IconStrategy,
  OverlayLabel,
  Poe2IniPerfConfig,
} from '../types/ipc';

const THEME_SWATCHES: Record<FilterThemeId, [string, string, string]> = {
  obsidian_gold: ['#0a0c10', '#e6b86a', '#ef4444'],
  neon_loot: ['#0e0822', '#00ffff', '#ff0080'],
  morandi_eye: ['#283234', '#ccae7e', '#d67668'],
  emerald_minimal: ['#0a241a', '#20da92', '#ffd080'],
  sakura_pastel: ['#3a142c', '#ff8ac6', '#c4eeff'],
  colorblind_high_contrast: ['#003e9c', '#fff000', '#cc79ff'],
};

function makeIniPreset(preset: 'balanced' | 'high_fps' | 'ultra_potato_juiced'): Poe2IniPerfConfig {
  if (preset === 'balanced') {
    return {
      preset,
      use_dynamic_particle_culling2: true,
      framerate_limit_enabled: true,
      framerate_limit: 144,
      background_framerate_limit_enabled: true,
      background_framerate_limit: 30,
      engine_multithreading_mode: 'enabled',
      hide_all_filtered_ground_items: true,
      light_quality: 1,
      screenspace_effects: 1,
      time_manipulation_effects: false,
      reduce_user_interface_animations: false,
      show_enemy_mini_life_bars: true,
      show_ally_mini_life_bars: false,
    };
  }
  if (preset === 'ultra_potato_juiced') {
    return {
      preset,
      use_dynamic_particle_culling2: true,
      framerate_limit_enabled: true,
      framerate_limit: 60,
      background_framerate_limit_enabled: true,
      background_framerate_limit: 15,
      engine_multithreading_mode: 'enabled',
      hide_all_filtered_ground_items: true,
      light_quality: 0,
      screenspace_effects: 0,
      time_manipulation_effects: false,
      reduce_user_interface_animations: true,
      show_enemy_mini_life_bars: false,
      show_ally_mini_life_bars: false,
    };
  }
  return {
    preset: 'high_fps',
    use_dynamic_particle_culling2: true,
    framerate_limit_enabled: true,
    framerate_limit: 120,
    background_framerate_limit_enabled: true,
    background_framerate_limit: 20,
    engine_multithreading_mode: 'enabled',
    hide_all_filtered_ground_items: true,
    light_quality: 0,
    screenspace_effects: 0,
    time_manipulation_effects: false,
    reduce_user_interface_animations: true,
    show_enemy_mini_life_bars: false,
    show_ally_mini_life_bars: false,
  };
}

export function OneClickCenterPage() {
  const { config, market, hotkeyStats, patchProgress, patchConfig, pushToast, setActiveNav, setWorkshopTab } = useAppStore();
  const hotkeys = hotkeyStatus(config, hotkeyStats);

  const realm = config?.realm === 'cn' ? 'cn' : 'global';
  const activeGameDir = patchGameDir(config, realm);
  const { runPatch, stage, confirmation } = usePatchConfirmation(`${realm}:${activeGameDir}`);

  // Card 1: Patch state
  const [patchPreset, setPatchPreset] = useState<'standard_full' | 'zh_only' | 'cn_zero_rename_v3'>(
    realm === 'cn' ? 'cn_zero_rename_v3' : 'standard_full',
  );
  const fullOptions = patchBundleOptions(config?.price_patch_options ?? {}, 'standard_full');
  const gearSummary = !fullOptions.include_gear_t1_t3 ? '装备词缀染色已关闭'
    : fullOptions.csd_mode === 'value_only' ? '装备词缀仅染数值' : '装备词缀按类别整行染色';
  const runeSummary = !fullOptions.include_expedition_runes ? '航海符文本次跳过'
    : `航海符文：${fullOptions.expedition_rune_style === 'classic_overlay' ? '原版符文' : '精绘徽记'} + 中文`;
  const patchOptions = patchPreset === 'standard_full' ? fullOptions
    : patchBundleOptions(config?.price_patch_options ?? {}, patchPreset);
  const [patchBusy, setPatchBusy] = useState(false);
  const [inspectMsg, setInspectMsg] = useState('');
  const inspection = useRef(0);
  const [undoTarget, setUndoTarget] = useState('');
  const [patchAlert, setPatchAlert] = useState<{
    kind: 'ok' | 'err';
    title: string;
    detail: string;
    suggestion?: string;
  } | null>(null);
  const [detectedClientLabel, setDetectedClientLabel] = useState('');

  // Card 2: Shared filter settings, including per-tier icons and audio.
  const { preset: filterPreset, setPreset: setFilterPreset, appearance, updateAppearance,
    applyThemeReset, savedConfig } = useFilterAppearance(config);
  const { theme: filterTheme, box_size_preset: boxSize, icon_strategy: iconStrategy,
    voice_pack_id: voicePack, tiers: previewTiers } = appearance;
  const [activeTierKey, setActiveTierKey] = useState('t0_mirror_divine');
  const [filterAction, setFilterAction] = useState<'install' | 'save' | null>(null);
  const filterBusy = !!filterAction || !config;

  // Card 3: INI Perf state
  const [iniPreset, setIniPreset] = useState<'balanced' | 'high_fps' | 'ultra_potato_juiced'>('high_fps');
  const [iniBusy, setIniBusy] = useState(false);

  // Card 4: Overlays toggles
  const [overlayPreviewState, setOverlayPreviewState] = useState<Record<string, boolean>>({
    watchlist_overlay: false,
    price_popup: false,
    expedition_overlay: false,
  });

  useEffect(() => {
    setPatchPreset(realm === 'cn' ? 'cn_zero_rename_v3' : 'standard_full');
  }, [realm]);

  useEffect(() => {
    inspection.current++;
    setInspectMsg('');
    setPatchAlert(null);
    setUndoTarget('');
    setDetectedClientLabel('');
    if (!activeGameDir.trim()) {
      return;
    }
    let cancelled = false;
    api
      .classifyGameDir(activeGameDir)
      .then((cls: any) => {
        if (!cancelled && cls?.launcher_label) {
          const st = cls.storage_mode === 'ggpk' ? 'Content.ggpk' : cls.storage_mode === 'bundles2' ? 'Bundles2' : '';
          setDetectedClientLabel(st ? `${cls.launcher_label} (${st})` : cls.launcher_label);
        }
      })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [realm, activeGameDir]);

  async function handleInstallPatch(pricesOnly = false) {
    if (!activeGameDir.trim()) {
      pushToast('请先在顶部「新手引导」或「设置」中选择游戏安装根目录。', 'err');
      return;
    }
    setPatchBusy(true);
    setPatchAlert(null);
    setInspectMsg('');
    try {
      const title = pricesOnly ? '刷新物价' : '安装客户端补丁';
      const res = await runPatch(`${realm === 'cn' ? '国服' : '国际服'} · ${title}`, (token, mode) =>
        pricesOnly
          ? api.patchSyncPricesOnly(activeGameDir, token)
          : api.patchApplyBundle(activeGameDir, patchPreset, patchOptions, token, mode),
      );
      if (!res) return;
      if (res.ok) setUndoTarget(res.can_undo ? activeGameDir : '');
      const detail = res.error || res.message || (res.ok ? `${title}完成。` : `${title}失败。`);
      setPatchAlert({
        kind: res.ok ? 'ok' : 'err',
        title: res.ok ? `${title}完成` : `${title}已停止`,
        detail,
        suggestion: res.suggestion,
      });
      pushToast(detail, res.ok ? 'ok' : 'err');
    } catch (err: any) {
      const msg = String(err);
      setPatchAlert({ kind: 'err', title: '补丁安装异常', detail: msg });
      pushToast(`安装失败：${msg}`, 'err');
    } finally {
      setPatchBusy(false);
    }
  }

  async function handleInspectGame() {
    if (!activeGameDir.trim()) {
      pushToast('请先配置游戏目录后再体检。', 'err');
      return;
    }
    const id = ++inspection.current;
    setPatchBusy(true);
    setPatchAlert(null);
    setInspectMsg('正在分析已有补丁与所选方案…');
    try {
      const res: any = await api.patchInspectGame(activeGameDir);
      if (id !== inspection.current) return;
      setUndoTarget(res?.can_undo === true ? activeGameDir : '');
      if (res?.ok && !res.poe2_running && res.realm === realm) {
        // The IPC strips saved tokens. Never submit the preview token here:
        // this action is read-only, even for a previously approved preset.
        const plan = await api.patchApplyBundle(activeGameDir, patchPreset, patchOptions, undefined, 'compatible');
        if (id !== inspection.current) return;
        if (!plan.confirmation_required) {
          setInspectMsg(plan.error || plan.message || '未收到预检结果，请重试。');
          return;
        }
        const scope = plan.can_install ? `候选资源 ${plan.files ?? 0} 个` : '当前选择没有可独立安装的内容';
        const baseline = plan.can_overwrite ? '已校验原版，可选清空覆盖' : '缺少可信原版，清空覆盖已禁用';
        const mark = plan.can_install && !plan.skipped?.length ? '✅' : '⚠';
        setInspectMsg([`${mark} 只读分析 · ${scope} · ${baseline} · 未写入游戏`, plan.message,
          ...(plan.skipped ?? []).map(s => `跳过：${s}`)].filter(Boolean).join('\n'));
      } else if (res?.ok && res.realm !== realm) {
        setInspectMsg('⚠ 客户端目录与当前区服不匹配，请重新选择。');
        setUndoTarget('');
      } else if (res?.message) {
        setInspectMsg(res.message);
      } else if (res?.ok) {
        const label = res.launcher_label || (res.realm === 'cn' ? '腾讯国服 · WeGame' : '国际服');
        const runText = res.poe2_running ? '（⚠ 游戏正在运行，请先关闭后再安装补丁）' : '（进程未运行，可安全写入）';
        const bakCount = Array.isArray(res.backups) ? res.backups.length : 0;
        setInspectMsg(`✅ ${label} 体检通过${runText} · 历史备份 ${bakCount} 份`);
      } else {
        setInspectMsg(res?.error || '未检测到有效 Bundles2 / Content.ggpk 客户端结构，请检查目录。');
      }
    } catch (err: any) {
      if (id === inspection.current) setInspectMsg(`分析失败：${String(err)}`);
    } finally {
      setPatchBusy(false);
    }
  }

  async function handleRestorePatch(undoLast = false) {
    if (!activeGameDir.trim()) return;
    setPatchBusy(true);
    setPatchAlert(null);
    setInspectMsg('');
    try {
      const res = await api.patchRestoreGame(activeGameDir, false, undoLast);
      const ok = res?.ok === true;
      if (ok) setUndoTarget('');
      const detail = res?.error || res?.message || (ok ? (undoLast ? '已撤销上次安装。' : '已还原到初始备份。') : '请检查备份与游戏文件是否完整。');
      setPatchAlert({ kind: ok ? 'ok' : 'err', title: ok ? '还原完成' : '还原失败', detail });
      pushToast(detail, ok ? 'ok' : 'err');
    } catch (err: any) {
      pushToast(`还原失败：${String(err)}`, 'err');
    } finally {
      setPatchBusy(false);
    }
  }

  async function handleFilter(action: 'install' | 'save') {
    if (filterBusy) return;
    if (!isTauriRuntime()) return pushToast('请使用桌面客户端保存或安装过滤器。', 'err');
    setFilterAction(action);
    try {
      if (action === 'save') {
        if (await patchConfig(savedConfig)) pushToast('已保存过滤档位、图标和音效。尚未安装到游戏。', 'ok');
        return;
      }
      const res = await api.filterInstallToGame({
        request: {
          preset: filterPreset,
          appearance,
          rates: hasRates(market) ? { divine_to_exalted: market.d2e, divine_to_chaos: market.d2c } : undefined,
        },
        filename: `PoE2Lab_${filterPreset}_${filterTheme}.filter`,
        installVoicePack: isVoicePack(voicePack) && appearance.sound_volume > 0,
      });
      if (!res?.ok) return pushToast(res?.message || res?.error || '过滤安装失败。', res?.cancelled ? 'info' : 'err');
      if (!await patchConfig(savedConfig)) return;
      pushToast(res.message || '过滤器已安装。', 'ok');
    } catch (err: any) {
      pushToast(`过滤安装失败：${String(err)}`, 'err');
    } finally {
      setFilterAction(null);
    }
  }

  async function handleApplyIni() {
    setIniBusy(true);
    try {
      const res = await api.iniApplyPerf(makeIniPreset(iniPreset));
      pushToast(res?.message || '已应用 PoE2 1.0 真键名团战稳帧配置！', res?.ok === false ? 'err' : 'ok');
    } catch (err: any) {
      pushToast(`应用稳帧配置失败：${String(err)}`, 'err');
    } finally {
      setIniBusy(false);
    }
  }

  async function handleRestoreIni() {
    setIniBusy(true);
    try {
      const res = await api.iniRestoreBackup();
      pushToast(res?.message || '已还原原始 INI 配置。', 'ok');
    } catch (err: any) {
      pushToast(`还原 INI 失败：${String(err)}`, 'err');
    } finally {
      setIniBusy(false);
    }
  }

  async function toggleOverlay(label: OverlayLabel, next: boolean) {
    if (label === 'ticker_overlay') {
      await patchConfig({
        live_price_ticker: { ...(config?.live_price_ticker || {}), enabled: next },
      });
      await api.syncTickerOverlay();
      return;
    }
    if (label === 'hud_overlay') {
      await patchConfig({ hud_visible: next });
    } else {
      setOverlayPreviewState((s) => ({ ...s, [label]: next }));
    }
    if (next) await api.showOverlayWindow(label, label !== 'hud_overlay');
    else await api.hideOverlayWindow(label);
  }

  return (
    <div class="stage-inner">
      <SectionHeader
        title="一键安装中心"
        description="面向日常玩家的一站式开玩台：选好补丁、过滤女声、团战稳帧和游戏内浮窗，全部一键部署即可进图。"
      />

      {/* PROMINENT IN-GAME HOTKEYS QUICK CHEAT-SHEET STRIP */}
      <section
        class="panel"
        style={{
          padding: '10px 14px',
          background: 'linear-gradient(90deg, rgba(230, 184, 106, 0.08), rgba(56, 189, 248, 0.06))',
          borderColor: 'rgba(230, 184, 106, 0.35)',
        }}
      >
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span
              class={`dot ${hotkeys.ready ? 'dot-ok' : 'dot-warn'}`}
              title={hotkeys.detail}
            />
            <strong style={{ fontSize: 13, color: 'var(--gold)' }}>游戏内快捷键速查</strong>
            <span style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
              {hotkeys.detail}
            </span>
          </div>
          <button type="button" class="btn btn-sm btn-ghost" onClick={() => setActiveNav('settings')}>
            修改热键 →
          </button>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
          {[
            { k: shortcut(config, 'price_check'), label: '悬停查价', overlay: 'price_popup' as OverlayLabel },
            { k: shortcut(config, 'stash_scan'), label: '刷图记账' },
            { k: shortcut(config, 'market_search'), label: '中文市集', overlay: 'market_overlay' as OverlayLabel },
            { k: shortcut(config, 'watchlist_toggle'), label: '行情看板', overlay: 'watchlist_overlay' as OverlayLabel },
            { k: shortcut(config, 'map_hud'), label: '刷图计时HUD', overlay: 'hud_overlay' as OverlayLabel },
            { k: shortcut(config, 'expedition_overlay'), label: '炸坟助手', overlay: 'expedition_overlay' as OverlayLabel },
            { k: shortcut(config, 'hideout'), label: '回藏身处' },
            { k: shortcut(config, 'reload_filter'), label: '重载过滤' },
            { k: shortcut(config, 'toggle_show'), label: '隐藏/呼出' },
          ].map((item) => (
            <button
              key={item.label}
              type="button"
              class="chip"
              style={{
                padding: '4px 9px',
                fontSize: 12,
                borderColor: 'rgba(230, 184, 106, 0.28)',
                background: 'rgba(13, 16, 23, 0.65)',
              }}
              onClick={() => {
                if (item.overlay) api.toggleOverlayWindow(item.overlay);
                else if (!item.k) setActiveNav('settings');
                else pushToast(`游戏内按 ${item.k} 即可触发「${item.label}」`, 'info');
              }}
            >
              <kbd class="mono" style={{ color: 'var(--gold)', fontWeight: 700, marginRight: 5 }}>
                {item.k || '已禁用'}
              </kbd>
              <span>{item.label}</span>
            </button>
          ))}
        </div>
      </section>

      {/* CARD 1: Client Patch One-Click Install */}
      <section class="panel panel-gold">
        {confirmation}
        <div class="panel-head">
          <div>
            <h3 class="panel-title">
              <IconRocket size={16} color="var(--gold)" />
              <span>客户端补丁一键安装</span>
            </h3>
            <p class="panel-sub">
              当前区服：{realm === 'cn' ? '腾讯国服' : '国际服'}。刷价沿用已安装方案；切换方案需重新安装。检查兼容性并确认后才写入。
            </p>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" class="btn btn-sm" onClick={handleInspectGame} disabled={patchBusy}>
              分析已有补丁
            </button>
            {undoTarget && undoTarget === activeGameDir &&
              <RestoreButton undoLast disabled={patchBusy} onRestore={() => handleRestorePatch(true)} />}
            <RestoreButton key={activeGameDir} onRestore={handleRestorePatch} disabled={patchBusy || !activeGameDir} />
            <button
              type="button"
              class="btn btn-ghost btn-sm"
              onClick={() => {
                setActiveNav('workshop');
                setWorkshopTab('patch');
              }}
            >
              导入本地补丁 →
            </button>
          </div>
        </div>

        <div class="grid-2">
          {[
            {
              id: 'standard_full' as const,
              title: '标准全能（物价 + 玩法增强）',
              desc: `${realm === 'global' ? '简体汉化、' : ''}物品名标价。${gearSummary}，徽章${fullOptions.csd_mode === 'color_and_tag' ? '开' : '关'}，Alt 来源色${fullOptions.include_alt_colors ? '开' : '关'}。${runeSummary}。碑牌、图标和玩法沿用工坊设置。`,
            },
            {
              id: 'zh_only' as const,
              title: '纯净汉化版',
              desc: '仅应用干净的简体中文界面，不修改装备原名，不添加额外词缀标签。',
            },
            {
              id: 'cn_zero_rename_v3' as const,
              title: '国服零改名查价版',
              desc: `保留原名，不在物品名上标价。${gearSummary}，不加徽章。${runeSummary}。需要徽章请在工坊开启后选「标准全能」。`,
            },
          ].filter((opt) => realm === 'cn' ? opt.id !== 'zh_only' : opt.id !== 'cn_zero_rename_v3').map((opt) => (
            <button
              key={opt.id}
              type="button"
              class={`choice-tile ${patchPreset === opt.id ? 'selected' : ''}`}
              disabled={patchBusy}
              onClick={() => { setPatchPreset(opt.id); setInspectMsg(''); }}
            >
              <div class="choice-title">
                <span>{opt.title}</span>
                {patchPreset === opt.id && <IconCheck size={14} color="var(--gold)" />}
              </div>
              <div class="choice-desc">{opt.desc}</div>
            </button>
          ))}
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <button
            type="button"
            class="btn btn-primary btn-lg"
            onClick={() => handleInstallPatch()}
            disabled={patchBusy}
          >
            <IconRocket size={16} />
            {stage || '检查并安装补丁'}
          </button>
          <button
            type="button"
            class="btn btn-cyan btn-lg"
            onClick={() => handleInstallPatch(true)}
            disabled={patchBusy}
          >
            <IconZap size={15} />
            仅刷新物价
          </button>
          <div style={{ marginLeft: 'auto', display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 2 }}>
            {detectedClientLabel && (
              <span style={{ fontSize: 11.5, fontWeight: 700, color: 'var(--emerald)' }}>
                已识别：{detectedClientLabel}
              </span>
            )}
            <span class="mono" style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
              目标目录：{activeGameDir || '未设置游戏目录'}
            </span>
          </div>
        </div>

        {patchBusy && patchProgress && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: 'var(--text-2)' }}>
              <span>{patchProgress.message}</span>
              <span class="tabular" style={{ color: 'var(--gold)' }}>{patchProgress.percent}%</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill" style={{ width: `${patchProgress.percent}%` }} />
            </div>
          </div>
        )}

        {patchAlert && (
          <div
            class={`notice ${patchAlert.kind === 'ok' ? 'notice-ok' : 'notice-danger'}`}
            style={{ display: 'flex', flexDirection: 'column', gap: 8 }}
          >
            <div>
              <strong>{patchAlert.title}：</strong>
              <span style={{ whiteSpace: 'pre-line' }}>{patchAlert.detail}</span>
            </div>
            {patchAlert.suggestion && (
              <div style={{ fontSize: 12, opacity: 0.92 }}>处理建议：{patchAlert.suggestion}</div>
            )}
          </div>
        )}

        {inspectMsg && (
          <div class={`notice ${inspectMsg.startsWith('⚠') || patchBusy ? 'notice-warn' : inspectMsg.startsWith('✅') ? 'notice-ok' : 'notice-danger'}`}
            style={{ whiteSpace: 'pre-line', overflowWrap: 'anywhere' }}>
            {inspectMsg}
          </div>
        )}
      </section>

      {/* CARD 2: Official Loot Filter & 5 Original Female Voice Packs */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">掉落过滤 · 小地图图标与提示音</h3>
            <p class="panel-sub">
              选择过滤严格度和主题，再按掉落档位调整图标和提示音。保存设置后，安装到游戏才会生效。
            </p>
          </div>
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            disabled={filterBusy}
            onClick={() => {
              setActiveNav('workshop');
              setWorkshopTab('filter');
            }}
          >
            过滤 Pro 精细定制 / 导入第三方 →
          </button>
        </div>

        <fieldset class="grid-2" disabled={filterBusy} style={{ minWidth: 0, padding: 0, margin: 0, border: 0 }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div class="field">
              <label class="field-label">1. 选择过滤严格度（8 套直用）</label>
              <select
                class="select"
                value={filterPreset}
                onChange={(e) => setFilterPreset((e.target as HTMLSelectElement).value as FilterPresetId)}
              >
                {FILTER_PRESETS_DEFAULT.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>

            <div class="field">
              <label class="field-label">2. 视觉主题色块（6 套配色）</label>
              <div class="grid-3" style={{ gap: 8 }}>
                {FILTER_THEMES_DEFAULT.map((t) => {
                  const sw = THEME_SWATCHES[t.id];
                  return (
                    <button
                      key={t.id}
                      type="button"
                      class={`choice-tile ${filterTheme === t.id ? 'selected' : ''}`}
                      style={{ padding: '8px 10px' }}
                      onClick={() => { if (filterTheme !== t.id) applyThemeReset(t.id); }}
                    >
                      <div style={{ display: 'flex', gap: 4, marginBottom: 5 }}>
                        {sw.map((hex) => (
                          <span
                            key={hex}
                            style={{
                              width: 14,
                              height: 14,
                              borderRadius: 4,
                              background: hex,
                              border: '1px solid rgba(255,255,255,0.2)',
                            }}
                          />
                        ))}
                      </div>
                      <div style={{ fontSize: 12.5, fontWeight: 600 }}>{t.name}</div>
                    </button>
                  );
                })}
              </div>
            </div>

            <div class="grid-2" style={{ gap: 10 }}>
              <div class="field">
                <label class="field-label">3. 掉落框体大小</label>
                <SegmentedControl<BoxSizePreset>
                  value={boxSize}
                  onChange={v => updateAppearance({ box_size_preset: v })}
                  options={[
                    { value: 'compact', label: '紧凑' },
                    { value: 'standard', label: '标准' },
                    { value: 'comfort_large', label: '加大' },
                    { value: 'elder_xl', label: '护眼' },
                  ]}
                />
              </div>

              <div class="field">
                <label class="field-label">4. 小地图图标策略</label>
                <SegmentedControl<IconStrategy>
                  value={iconStrategy}
                  onChange={v => updateAppearance({ icon_strategy: v })}
                  options={[
                    { value: 'all', label: '全开' },
                    { value: 'mid_high', label: '中高价' },
                    { value: 'jackpot_only', label: '仅大货' },
                    { value: 'none', label: '关闭' },
                  ]}
                />
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            <div class="field-label">5. 分档图标与音效</div>
            <FilterTierPicker appearance={appearance} updateAppearance={updateAppearance}
              tierKey={activeTierKey} onSelectTier={setActiveTierKey} />
          </div>
        </fieldset>

        {/* Live PoE2 Ground Drop Preview */}
        <div class="field">
          <div class="field-label">
            <span>暗黑游戏地面实时掉落框预览</span>
            <span style={{ color: 'var(--text-3)' }}>点击任意掉落框，编辑该档图标与音效</span>
          </div>
          <LootGroundPreview tiers={previewTiers} boxSize={boxSize} iconStrategy={iconStrategy}
            fontOffset={appearance.font_size_offset} jackpotBoost={appearance.jackpot_boost}
            fontFloor={appearance.font_size_min_floor} selectedTierKey={activeTierKey}
            onSelectTier={filterBusy ? undefined : setActiveTierKey} />
        </div>

        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, justifyContent: 'flex-end' }}>
          <button type="button" class="btn" disabled={filterBusy} onClick={() => handleFilter('save')}>
            {filterAction === 'save' ? '保存中…' : '仅保存过滤设置'}
          </button>
          <button
            type="button"
            class="btn btn-primary btn-lg"
            onClick={() => handleFilter('install')}
            disabled={filterBusy}
          >
            {filterAction === 'install' ? '正在安装过滤器…' : '安装过滤器并保存设置'}
          </button>
        </div>
      </section>

      {/* Bottom Row: Card 3 (INI Steady FPS) + Card 4 (In-Game Overlay Switches) */}
      <div class="grid-2">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">一键团战稳帧优化（INI）</h3>
              <p class="panel-sub">
                仅调整游戏 INI 设置（动态粒子剔除、多线程、过滤物隐藏），不修改客户端包体。
              </p>
            </div>
          </div>

          <SegmentedControl<'balanced' | 'high_fps' | 'ultra_potato_juiced'>
            value={iniPreset}
            onChange={setIniPreset}
            options={[
              { value: 'balanced', label: '均衡流畅 144Hz' },
              { value: 'high_fps', label: '团战高帧 120Hz' },
              { value: 'ultra_potato_juiced', label: '满油极速稳帧' },
            ]}
          />

          <div class="notice">
            包含真键优化：<code class="mono">use_dynamic_particle_culling2=true</code>、
            <code class="mono">hide_all_filtered_ground_items=true</code>、
            <code class="mono">engine_multithreading_mode=enabled</code>、关闭多余屏幕后处理并自动创建 <code class="mono">.poe2lab.bak</code> 备份。
          </div>

          <div style={{ display: 'flex', gap: 10, marginTop: 'auto' }}>
            <button type="button" class="btn btn-primary" style={{ flex: 1 }} onClick={handleApplyIni} disabled={iniBusy}>
              {iniBusy ? '应用中...' : '一键应用稳帧方案'}
            </button>
            <button type="button" class="btn" onClick={handleRestoreIni} disabled={iniBusy}>
              还原备份
            </button>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">一键开启游戏内悬浮工具</h3>
              <p class="panel-sub">
                所有浮窗均为硬件级置顶无边框窗口，支持快捷键秒切与鼠标穿透，不抢夺刷图焦点。
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column' }}>
            <ToggleSwitch
              checked={Boolean(config?.live_price_ticker?.enabled)}
              onChange={(v) => toggleOverlay('ticker_overlay', v)}
              label="常驻透明框物价条"
              hint="仅游戏前台显示，默认穿透防误触"
            />
            <hr class="divider" />
            <ToggleSwitch
              checked={overlayPreviewState.watchlist_overlay}
              onChange={(v) => toggleOverlay('watchlist_overlay', v)}
              label={`多物品实时行情看板 (${shortcut(config, 'watchlist_toggle') || '快捷键已禁用'})`}
              hint="多分组行情、涨跌与国服单品秒改价"
            />
            <hr class="divider" />
            <ToggleSwitch
              checked={Boolean(config?.popup_mode)}
              onChange={(v) => {
                patchConfig({ popup_mode: v });
                toggleOverlay('price_popup', v);
              }}
              label={`悬停极速查价浮窗 (${shortcut(config, 'price_check') || '快捷键已禁用'})`}
              hint="黄金眼位智能定位，绝不裁切底边"
            />
            <hr class="divider" />
            <ToggleSwitch
              checked={overlayPreviewState.expedition_overlay}
              onChange={(v) => toggleOverlay('expedition_overlay', v)}
              label={`炸坟最优序号与避雷浮层 (${shortcut(config, 'expedition_overlay') || '快捷键已禁用'})`}
              hint="自动标注 ①②③ 引爆顺序与免疫红牌"
            />
            <hr class="divider" />
            <ToggleSwitch
              checked={Boolean(config?.hud_visible)}
              onChange={(v) => toggleOverlay('hud_overlay', v)}
              label={`透明刷图收益 HUD (${shortcut(config, 'map_hud') || '快捷键已禁用'} · 锁定 ${shortcut(config, 'hud_lock') || '已禁用'})`}
              hint="实时监控地图耗时、场均速度与 D/小时"
            />
          </div>
        </section>
      </div>
    </div>
  );
}
