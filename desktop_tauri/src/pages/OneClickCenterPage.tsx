import { useEffect, useRef, useState } from 'preact/hooks';
import {
  api,
  buildDefaultTiersForTheme,
  FILTER_PRESETS_DEFAULT,
  FILTER_THEMES_DEFAULT,
  VOICE_PACKS_DEFAULT,
} from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { LootGroundPreview } from '../components/LootGroundPreview';
import { SectionHeader, SegmentedControl, ToggleSwitch } from '../components/UiKit';
import { IconCheck, IconRocket, IconVolume, IconZap } from '../components/Icons';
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

  const realm = config?.realm === 'cn' ? 'cn' : 'global';
  const activeGameDir =
    realm === 'cn'
      ? config?.poe2_game_dir_cn || config?.poe2_game_dir || ''
      : config?.poe2_game_dir_global || config?.poe2_game_dir || '';

  // Card 1: Patch state
  const [patchPreset, setPatchPreset] = useState<'standard_full' | 'zh_only' | 'cn_zero_rename_v3'>(
    realm === 'cn' ? 'cn_zero_rename_v3' : 'standard_full',
  );
  const [patchBusy, setPatchBusy] = useState(false);
  const [inspectMsg, setInspectMsg] = useState('');
  const [patchAlert, setPatchAlert] = useState<{
    kind: 'ok' | 'warn' | 'err';
    title: string;
    detail: string;
    suggestion?: string;
    conflictRequired?: boolean;
    thirdPartyBundles?: string[];
  } | null>(null);
  const [detectedClientLabel, setDetectedClientLabel] = useState('');

  // Card 2: Filter & 5 Female Voices state
  const [filterPreset, setFilterPreset] = useState<FilterPresetId>(
    (config?.filter_preset_id as FilterPresetId) || 'speed_farm',
  );
  const [filterTheme, setFilterTheme] = useState<FilterThemeId>(
    (config?.filter_theme_id as FilterThemeId) || 'obsidian_gold',
  );
  const [boxSize, setBoxSize] = useState<BoxSizePreset>('standard');
  const [iconStrategy, setIconStrategy] = useState<IconStrategy>('all');
  const [voicePack, setVoicePack] = useState(config?.filter_voice_pack || 'xinglan_sweet');
  const [filterBusy, setFilterBusy] = useState(false);

  // Card 3: INI Perf state
  const [iniPreset, setIniPreset] = useState<'balanced' | 'high_fps' | 'ultra_potato_juiced'>('high_fps');
  const [iniBusy, setIniBusy] = useState(false);

  // Card 4: Overlays toggles
  const [overlayPreviewState, setOverlayPreviewState] = useState<Record<string, boolean>>({
    watchlist_overlay: false,
    price_popup: false,
    expedition_overlay: false,
  });

  const hydratedRef = useRef(false);

  useEffect(() => {
    setPatchPreset(realm === 'cn' ? 'cn_zero_rename_v3' : 'standard_full');
  }, [realm]);

  useEffect(() => {
    if (!activeGameDir.trim()) {
      setDetectedClientLabel('');
      return;
    }
    api
      .classifyGameDir(activeGameDir)
      .then((cls: any) => {
        if (cls?.launcher_label) {
          const st = cls.storage_mode === 'ggpk' ? 'Content.ggpk' : cls.storage_mode === 'bundles2' ? 'Bundles2' : '';
          setDetectedClientLabel(st ? `${cls.launcher_label} (${st})` : cls.launcher_label);
        }
      })
      .catch(() => {});
  }, [activeGameDir]);

  useEffect(() => {
    if (!config || hydratedRef.current) return;
    hydratedRef.current = true;
    if (config.filter_preset_id) setFilterPreset(config.filter_preset_id as FilterPresetId);
    if (config.filter_theme_id) setFilterTheme(config.filter_theme_id as FilterThemeId);
    if (config.filter_voice_pack) setVoicePack(config.filter_voice_pack);
  }, [config]);

  const previewTiers = buildDefaultTiersForTheme(filterTheme);

  async function handleInstallPatch(conflictMode?: 'update' | 'overwrite') {
    if (!activeGameDir.trim()) {
      pushToast('请先在顶部「新手引导」或「设置」中选择游戏安装根目录。', 'err');
      return;
    }
    setPatchBusy(true);
    setPatchAlert(null);
    try {
      const running = await api.checkPoe2Running(activeGameDir);
      if (running?.running) {
        const msg = `检测到游戏进程正在运行 (${running.matched_processes.join(', ')})，请先完全关闭游戏再安装补丁。`;
        setPatchAlert({ kind: 'err', title: '请先退出游戏进程', detail: msg });
        pushToast(msg, 'err');
        return;
      }
      const opts = {
        ...(config?.price_patch_options || {}),
        ...(conflictMode ? { conflict_mode: conflictMode } : {}),
      };
      const res: any = await api.patchApplyBundle(activeGameDir, patchPreset, opts);
      if (res?.ok === false) {
        const isConflict = Boolean(res?.conflict_required || res?.error_code === 'third_party_conflict');
        setPatchAlert({
          kind: isConflict ? 'warn' : 'err',
          title: isConflict ? '检测到其他第三方补丁冲突' : '补丁安装未成功（详细原因如下）',
          detail: res?.error || res?.message || '补丁写入失败',
          suggestion: res?.suggestion,
          conflictRequired: isConflict,
          thirdPartyBundles: res?.third_party_bundles || [],
        });
        pushToast(res?.error || res?.message || '补丁写入失败', 'err');
      } else {
        setPatchAlert({
          kind: 'ok',
          title: '补丁安装完成',
          detail: res?.message || '客户端补丁一键安装完成！',
        });
        pushToast(res?.message || '客户端补丁一键安装完成！', 'ok');
      }
    } catch (err: any) {
      const msg = String(err);
      setPatchAlert({ kind: 'err', title: '补丁安装异常', detail: msg });
      pushToast(`安装失败：${msg}`, 'err');
    } finally {
      setPatchBusy(false);
    }
  }

  async function handleSyncPricesOnly() {
    if (!activeGameDir.trim()) {
      pushToast('请先设置游戏目录。', 'err');
      return;
    }
    setPatchBusy(true);
    setPatchAlert(null);
    try {
      const res: any = await api.patchSyncPricesOnly(activeGameDir);
      if (res?.ok === false) {
        setPatchAlert({
          kind: 'err',
          title: '2 秒极速刷价失败',
          detail: res?.error || res?.message || '刷价失败',
          suggestion: res?.suggestion,
        });
      }
      pushToast(res?.message || '2 秒极速刷新客户端市价完成！', res?.ok === false ? 'err' : 'ok');
    } catch (err: any) {
      setPatchAlert({ kind: 'err', title: '刷价失败', detail: String(err) });
      pushToast(`刷价失败：${String(err)}`, 'err');
    } finally {
      setPatchBusy(false);
    }
  }

  async function handleInspectGame() {
    if (!activeGameDir.trim()) {
      pushToast('请先配置游戏目录后再体检。', 'err');
      return;
    }
    try {
      const res: any = await api.patchInspectGame(activeGameDir);
      if (res?.message) {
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
      setInspectMsg(`体检失败：${String(err)}`);
    }
  }

  async function handleRestorePatch() {
    if (!activeGameDir.trim()) return;
    setPatchBusy(true);
    try {
      const res = await api.patchRestoreGame(activeGameDir, false);
      pushToast(res?.message || '已无损还原官方原版客户端！', res?.ok === false ? 'err' : 'ok');
    } catch (err: any) {
      pushToast(`还原失败：${String(err)}`, 'err');
    } finally {
      setPatchBusy(false);
    }
  }

  async function handleInstallFilter() {
    setFilterBusy(true);
    try {
      const appearance = {
        theme: filterTheme,
        box_size_preset: boxSize,
        font_size_offset: 0,
        font_size_min_floor: filterTheme === 'colorblind_high_contrast' ? 32 : 24,
        jackpot_boost: 0,
        icon_strategy: iconStrategy,
        voice_pack_id: voicePack,
        sound_volume: 260,
        compat_price_patch: true,
        tiers: previewTiers,
      };
      await patchConfig({
        filter_preset_id: filterPreset,
        filter_theme_id: filterTheme,
        filter_voice_pack: voicePack,
        filter_appearance: appearance,
      });
      const res = await api.filterInstallToGame({
        request: {
          preset: filterPreset,
          appearance,
          rates: {
            divine_to_exalted: market?.d2e ?? 186,
            divine_to_chaos: market?.d2c ?? 62,
          },
        },
        filename: `PoE2Lab_${filterPreset}.filter`,
        installVoicePack: true,
      });
      pushToast(res?.message || '过滤规则与女声音效已成功装入游戏！', res?.ok === false ? 'err' : 'ok');
    } catch (err: any) {
      pushToast(`过滤安装失败：${String(err)}`, 'err');
    } finally {
      setFilterBusy(false);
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
              class={`dot ${hotkeyStats?.dll_loaded ? 'dot-ok' : 'dot-warn'}`}
              title={hotkeyStats?.dll_loaded ? '原生 Rust 热键钩子运行中' : '热键钩子未就绪'}
            />
            <strong style={{ fontSize: 13, color: 'var(--gold)' }}>游戏内快捷键速查</strong>
            <span style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
              {realm === 'cn' ? '（国服建议右键管理员运行 + 关 WeGame AI 助手热键）' : '（仅在 PoE2 游戏前台生效，可点击直接呼出）'}
            </span>
          </div>
          <button type="button" class="btn btn-sm btn-ghost" onClick={() => setActiveNav('settings')}>
            修改热键 →
          </button>
        </div>
        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
          {[
            { k: config?.hotkeys?.price_check || 'Ctrl+D', label: '悬停查价', overlay: 'price_popup' as OverlayLabel },
            { k: config?.hotkeys?.market_search || 'Alt+S', label: '中文市集', overlay: 'market_overlay' as OverlayLabel },
            { k: config?.hotkeys?.watchlist_toggle || 'Alt+M', label: '行情看板', overlay: 'watchlist_overlay' as OverlayLabel },
            { k: config?.hotkeys?.map_hud || 'Alt+H', label: '刷图计时HUD', overlay: 'hud_overlay' as OverlayLabel },
            { k: config?.hotkeys?.expedition_overlay || 'Alt+F', label: '炸坟助手', overlay: 'expedition_overlay' as OverlayLabel },
            { k: config?.hotkeys?.hideout || 'F5', label: '回藏身处' },
            { k: config?.hotkeys?.reload_filter || 'F6', label: '重载过滤' },
            { k: config?.hotkeys?.toggle_show || 'F9', label: '隐藏/呼出' },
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
                else pushToast(`游戏内按 ${item.k} 即可触发「${item.label}」`, 'info');
              }}
            >
              <kbd class="mono" style={{ color: 'var(--gold)', fontWeight: 700, marginRight: 5 }}>
                {item.k}
              </kbd>
              <span>{item.label}</span>
            </button>
          ))}
        </div>
      </section>

      {/* CARD 1: Client Patch One-Click Install */}
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">
              <IconRocket size={16} color="var(--gold)" />
              <span>客户端补丁一键安装</span>
            </h3>
            <p class="panel-sub">
              自动按当前区服（{realm === 'cn' ? '腾讯国服' : '国际服'}）匹配安全写入模式，附带 2 秒纯刷市价与无损原版还原。
            </p>
          </div>
          <div style={{ display: 'flex', gap: 6 }}>
            <button type="button" class="btn btn-sm" onClick={handleInspectGame}>
              体检目录
            </button>
            <button type="button" class="btn btn-sm" onClick={handleRestorePatch} disabled={patchBusy}>
              无损还原原版
            </button>
            <button
              type="button"
              class="btn btn-ghost btn-sm"
              onClick={() => {
                setActiveNav('workshop');
                setWorkshopTab('patch');
              }}
            >
              进阶微调 →
            </button>
          </div>
        </div>

        <div class="grid-3">
          {[
            {
              id: 'standard_full' as const,
              title: '标准全能（物价 + 玩法增强）',
              desc: '国际服首选：简体汉化 + 5档真彩色物价 + 8碑牌隔离 + 9大终局QOL + 程序化图标。',
            },
            {
              id: 'zh_only' as const,
              title: '纯净汉化版',
              desc: '仅应用干净的简体中文界面，不修改装备原名，不添加额外词缀标签。',
            },
            {
              id: 'cn_zero_rename_v3' as const,
              title: '国服零改名查价版',
              desc: '国服推荐：不改装备原名，Ctrl+D 查价 100% 精准，完整保留图标标价与仅染数值词缀。',
            },
          ].map((opt) => (
            <button
              key={opt.id}
              type="button"
              class={`choice-tile ${patchPreset === opt.id ? 'selected' : ''}`}
              onClick={() => setPatchPreset(opt.id)}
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
            {patchBusy ? '正在写入客户端补丁...' : '一键安装补丁'}
          </button>
          <button
            type="button"
            class="btn btn-cyan btn-lg"
            onClick={handleSyncPricesOnly}
            disabled={patchBusy}
          >
            <IconZap size={15} />
            2 秒仅刷市价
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

        {patchProgress && (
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
            class={`notice ${
              patchAlert.kind === 'ok'
                ? 'notice-ok'
                : patchAlert.kind === 'warn'
                ? 'notice-warn'
                : 'notice-danger'
            }`}
            style={{ display: 'flex', flexDirection: 'column', gap: 8 }}
          >
            <div>
              <strong>{patchAlert.title}：</strong>
              <span>{patchAlert.detail}</span>
            </div>
            {patchAlert.suggestion && (
              <div style={{ fontSize: 12, opacity: 0.92 }}>处理建议：{patchAlert.suggestion}</div>
            )}
            {patchAlert.thirdPartyBundles && patchAlert.thirdPartyBundles.length > 0 && (
              <div class="mono" style={{ fontSize: 11.5, opacity: 0.85 }}>
                检测到的第三方资源包：{patchAlert.thirdPartyBundles.slice(0, 6).join(', ')}
              </div>
            )}
            {patchAlert.conflictRequired && (
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 2 }}>
                <button
                  type="button"
                  class="btn btn-sm btn-primary"
                  disabled={patchBusy}
                  onClick={() => handleInstallPatch('update')}
                >
                  兼容叠加安装（保留原第三方补丁）
                </button>
                <button
                  type="button"
                  class="btn btn-sm btn-danger"
                  disabled={patchBusy}
                  onClick={() => handleInstallPatch('overwrite')}
                >
                  纯净覆盖重建（剥离第三方冲突）
                </button>
              </div>
            )}
          </div>
        )}

        {inspectMsg && (
          <div class={`notice ${inspectMsg.startsWith('⚠') ? 'notice-warn' : inspectMsg.startsWith('✅') ? 'notice-ok' : 'notice-danger'}`}>
            {inspectMsg}
          </div>
        )}
      </section>

      {/* CARD 2: Official Loot Filter & 5 Original Female Voice Packs */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">官方掉落过滤 & 5 套原创女声音效一键装</h3>
            <p class="panel-sub">
              8 套 PoE2 1.0 直用过滤档位 × 6 套视觉配色 × 5 套原创女声（共 560 条音频），下方所见即游戏地面实景。
            </p>
          </div>
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            onClick={() => {
              setActiveNav('workshop');
              setWorkshopTab('filter');
            }}
          >
            过滤 Pro 精细定制 / 导入第三方 →
          </button>
        </div>

        <div class="grid-2">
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
                      onClick={() => {
                        setFilterTheme(t.id);
                        if (t.id === 'colorblind_high_contrast') setBoxSize('comfort_large');
                      }}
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
                  onChange={setBoxSize}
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
                  onChange={setIconStrategy}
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
            <div class="field-label">5. 原创女声音效包（点击右侧试听神圣石播报）</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
              {VOICE_PACKS_DEFAULT.map((vp) => (
                <div
                  key={vp.id}
                  class={`choice-tile ${voicePack === vp.id ? 'selected' : ''}`}
                  style={{
                    padding: '8px 11px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 10,
                  }}
                  onClick={() => setVoicePack(vp.id)}
                >
                  <div>
                    <div style={{ fontSize: 13, fontWeight: 600 }}>{vp.name}</div>
                    <div style={{ fontSize: 11.5, color: 'var(--text-2)' }}>{vp.style_desc}</div>
                  </div>
                  <button
                    type="button"
                    class="btn btn-sm"
                    onClick={(e) => {
                      e.stopPropagation();
                      api.filterAuditionVoiceCue(vp.id, 'poe2lab_divine');
                      pushToast(`正在试听「${vp.short_name || vp.name}」神圣石掉落播报`, 'info');
                    }}
                  >
                    <IconVolume size={13} /> 试听
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Live PoE2 Ground Drop Preview */}
        <div class="field">
          <div class="field-label">
            <span>暗黑游戏地面实时掉落框预览</span>
            <span style={{ color: 'var(--text-3)' }}>实时反映主题色、框体大小、图标与光柱效果</span>
          </div>
          <LootGroundPreview tiers={previewTiers} boxSize={boxSize} iconStrategy={iconStrategy} compact />
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <button
            type="button"
            class="btn btn-primary btn-lg"
            onClick={handleInstallFilter}
            disabled={filterBusy}
          >
            {filterBusy ? '正在编译并部署过滤与语音...' : '一键装入游戏（含所选女声音效）'}
          </button>
        </div>
      </section>

      {/* Bottom Row: Card 3 (INI Steady FPS) + Card 4 (In-Game Overlay Switches) */}
      <div class="grid-2">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">一键团战稳帧优化（零风险 INI）</h3>
              <p class="panel-sub">
                仅修改 PoE2 1.0 官方真实配置键（动态粒子剔除、多线程、过滤物隐藏），不触碰客户端包体，零封号风险。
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
              label="多物品实时行情看板 (Alt+M)"
              hint="多分组行情、涨跌与国服单品秒改价"
            />
            <hr class="divider" />
            <ToggleSwitch
              checked={Boolean(config?.popup_mode)}
              onChange={(v) => {
                patchConfig({ popup_mode: v });
                toggleOverlay('price_popup', v);
              }}
              label="悬停极速查价浮窗 (Ctrl+D)"
              hint="黄金眼位智能定位，绝不裁切底边"
            />
            <hr class="divider" />
            <ToggleSwitch
              checked={overlayPreviewState.expedition_overlay}
              onChange={(v) => toggleOverlay('expedition_overlay', v)}
              label="炸坟最优序号与避雷浮层 (Alt+F)"
              hint="自动标注 ①②③ 引爆顺序与免疫红牌"
            />
            <hr class="divider" />
            <ToggleSwitch
              checked={Boolean(config?.hud_visible)}
              onChange={(v) => toggleOverlay('hud_overlay', v)}
              label="透明刷图收益 HUD (Alt+H · Alt+L 锁定)"
              hint="实时监控地图耗时、场均速度与 D/小时"
            />
          </div>
        </section>
      </div>
    </div>
  );
}
