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
import {
  ALERTS,
  fontScaleEnabled,
  fontScaleHasChanges,
  patchBundleOptions,
  priceLabelsEnabled,
  QOL_NINE_ITEMS,
} from './workshop/patchBundleOptions';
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

  // Card 1: Independent ZH & Functional Patch toggles + preset selector
  const savedPpo = config?.price_patch_options ?? {};
  const [enableZhPatch, setEnableZhPatch] = useState<boolean>(
    realm === 'global' && Boolean(savedPpo.include_global_zh ?? savedPpo.apply_zh_translation ?? true),
  );
  const [enableFuncPatch, setEnableFuncPatch] = useState<boolean>(
    savedPpo.apply_functional_patch !== false,
  );
  const [patchPreset, setPatchPreset] = useState<'custom' | 'standard_full' | 'cn_zero_rename_v3'>(
    realm === 'cn' && savedPpo.cn_zero_rename_v3 === true ? 'cn_zero_rename_v3' : 'custom',
  );
  const [installedSlots, setInstalledSlots] = useState<{ zh: boolean; price: boolean; vfx: boolean }>({
    zh: false,
    price: false,
    vfx: false,
  });

  const fullOptions = patchBundleOptions(savedPpo, patchPreset === 'cn_zero_rename_v3' ? 'cn_zero_rename_v3' : patchPreset === 'custom' ? 'custom' : 'standard_full');
  const priceLabelsOn = patchPreset === 'standard_full'
    ? true
    : patchPreset === 'cn_zero_rename_v3'
    ? false
    : priceLabelsEnabled(savedPpo);
  const priceColorsOn = savedPpo.price_colors !== false;
  const uniquePricesOn = Boolean(savedPpo.include_uniques ?? priceLabelsOn);
  const fontScaleOn = fontScaleEnabled(savedPpo, config?.custom_font);
  const qolPack = fullOptions.qol_config || {};

  const updateOneClickSwitch = (patch: Record<string, any>, fontPatch?: Record<string, any>) => {
    if (patchPreset !== 'custom') setPatchPreset('custom');
    setInspectMsg('');
    const nextCfg: Record<string, any> = { price_patch_options: patch };
    if (fontPatch) {
      nextCfg.custom_font = { ...(config?.custom_font || {}), ...fontPatch };
    }
    void patchConfig(nextCfg);
  };

  const toggleOneClickFontScale = (nextOn: boolean) => {
    const f = config?.custom_font;
    if (nextOn && !fontScaleHasChanges(f)) {
      updateOneClickSwitch(
        { enable_font_scale: true },
        { scale_enabled: true, ui_scale: 1.15, tooltip_scale: 1.15, quad_stash_scale: 1.15, line_spacing: 1.25 },
      );
      pushToast('已开启游戏字号缩放（默认设为 115% 护眼大字，可在工坊自由调整倍率）', 'ok');
    } else {
      updateOneClickSwitch({ enable_font_scale: nextOn }, { scale_enabled: nextOn });
    }
  };

  const setAllOneClickSwitches = (nextOn: boolean) => {
    const allAlerts = Object.fromEntries(ALERTS.map((a) => [a.key, nextOn]));
    const allQol = Object.fromEntries(QOL_NINE_ITEMS.map((q) => [q.key, nextOn]));
    updateOneClickSwitch(
      {
        ...allAlerts,
        custom_apply_price_labels: nextOn,
        apply_price_labels: nextOn,
        cn_zero_rename_v3: !nextOn,
        price_colors: nextOn,
        include_uniques: nextOn,
        unique_price_standalone: false,
        include_gear_t1_t3: nextOn,
        include_alt_colors: nextOn,
        enable_custom_affix_rules: nextOn,
        include_icon_overhaul: nextOn,
        apply_icon_overhaul: nextOn,
        include_expedition_runes: nextOn,
        tablet_isolated_mode: nextOn,
        apply_tablet_isolation: nextOn,
        include_minimap_boost: nextOn,
        ...(nextOn ? {} : { enable_font_scale: false }),
        qol_config: allQol,
        qol_pack: allQol,
      },
      nextOn ? undefined : { scale_enabled: false },
    );
  };

  const featureGroups: Array<{
    title: string;
    items: Array<{ id: string; label: string; hint: string; on: boolean; toggle: (next: boolean) => void }>;
  }> = [
    {
      title: '✨ 词缀染色（3 项独立开关）',
      items: [
        {
          id: 'gear_tint',
          label: '装备词缀染色',
          hint: '开启后可在右侧任选「T级染色」或「分类染色」（均默认保留破溃原生金字），关闭后装备词缀保持原版外观',
          on: Boolean(fullOptions.include_gear_t1_t3),
          toggle: (v) => updateOneClickSwitch({ include_gear_t1_t3: v }),
        },
        {
          id: 'alt_colors',
          label: 'Alt 词缀来源染色',
          hint: '按住 Alt 时用 7 种颜色区分前缀 / 后缀 / 工艺 / 破裂 / 亵渎 / 腐化 / 符文',
          on: Boolean(fullOptions.include_alt_colors),
          toggle: (v) => updateOneClickSwitch({ include_alt_colors: v }),
        },
        {
          id: 'custom_affix',
          label: '自定义词缀染色',
          hint: '控制你在词缀工坊自选的高价值 / 危险词缀染色规则（关闭后保留清单但不写入）',
          on: Boolean(fullOptions.enable_custom_affix_rules),
          toggle: (v) => updateOneClickSwitch({ enable_custom_affix_rules: v }),
        },
      ],
    },
    {
      title: '💰 地面标价（3 项独立开关）',
      items: [
        {
          id: 'price_labels',
          label: '地面物品实时标价',
          hint: '将本服通货 / 碎片 / 底材行情写入地面名牌；关闭即保留原物品名（零改名）',
          on: priceLabelsOn,
          toggle: (v) =>
            updateOneClickSwitch({ custom_apply_price_labels: v, apply_price_labels: v, cn_zero_rename_v3: !v }),
        },
        {
          id: 'price_colors',
          label: '物价 5 档真彩配色',
          hint: '按价值档位为价格文字着色；关闭则使用纯白文字',
          on: priceColorsOn,
          toggle: (v) => updateOneClickSwitch({ price_colors: v }),
        },
        {
          id: 'unique_prices',
          label: '暗金传奇独立标价',
          hint: '单独控制暗金传奇装备地面标价（即使关闭普通标价也可独立开启）',
          on: uniquePricesOn,
          toggle: (v) =>
            updateOneClickSwitch({ include_uniques: v, unique_price_standalone: v && !priceLabelsOn }),
        },
      ],
    },
    {
      title: '⚠️ 高危预警与收益高亮（5 项独立开关）',
      items: ALERTS.map((a) => ({
        id: a.key,
        label: a.label,
        hint: a.hint,
        on: Boolean(fullOptions[a.key]),
        toggle: (v: boolean) => updateOneClickSwitch({ [a.key]: v }),
      })),
    },
    {
      title: '🎨 图标、碑牌与界面（5 项独立开关）',
      items: [
        {
          id: 'icon_overhaul',
          label: '物品角标（引路石/碑牌/宝石）',
          hint: '为引路石、先驱碑牌、传奇碑牌和未切割宝石绘制角标与底价',
          on: Boolean(fullOptions.apply_icon_overhaul),
          toggle: (v) => updateOneClickSwitch({ include_icon_overhaul: v, apply_icon_overhaul: v }),
        },
        {
          id: 'sailing_runes',
          label: '航海 33 枚符文中文叠字',
          hint: '直接在符文条和航海配方书图标上显示中文简称',
          on: Boolean(fullOptions.include_expedition_runes),
          toggle: (v) => updateOneClickSwitch({ include_expedition_runes: v }),
        },
        {
          id: 'tablet_isolation',
          label: '8 类先驱碑牌独立词缀标价',
          hint: '8 类碑牌独立核算词缀价与收益档，绝不互相串价',
          on: Boolean(fullOptions.apply_tablet_isolation),
          toggle: (v) => updateOneClickSwitch({ tablet_isolated_mode: v, apply_tablet_isolation: v }),
        },
        {
          id: 'minimap_boost',
          label: '小地图高价值目标放大',
          hint: '放大首领、保险箱、裂隙、祭祀与炸坟小地图图标及边缘指引距离',
          on: Boolean(fullOptions.include_minimap_boost),
          toggle: (v) => updateOneClickSwitch({ include_minimap_boost: v }),
        },
        {
          id: 'font_scale',
          label: '游戏界面字号与行距缩放',
          hint: '纯数值安全缩放界面、装备悬浮卡与四倍仓字号（零闪退）',
          on: fontScaleOn,
          toggle: toggleOneClickFontScale,
        },
      ],
    },
    {
      title: '🧭 9 大终局与剧情玩法增强（9 项独立开关）',
      items: [
        { key: 'enable_sailing_20_islands', short: '航海 20 岛传言直显' },
        { key: 'enable_vaal_temple_rooms_medallions', short: '瓦尔神庙房间与奖章' },
        { key: 'enable_chaos_trial_ultimatum', short: '混沌试炼 / 最后通牒红警' },
        { key: 'enable_sekhema_seven_blessings', short: '丝克玛圣所七祝福' },
        { key: 'enable_endgame_good_maps', short: '异界优质图布局评级' },
        { key: 'enable_high_value_chests', short: '终局高价值保险箱标注' },
        { key: 'enable_mappins_campaign_rewards', short: '剧情永久属性/天赋标记' },
        { key: 'enable_npc_tags_and_talk', short: 'NPC 功能标签与交互精简' },
        { key: 'enable_short_commands_and_extras', short: '12 组快捷斜杠短指令' },
      ].map((q) => ({
        id: q.key,
        label: q.short,
        hint: QOL_NINE_ITEMS.find((x) => x.key === q.key)?.label || q.short,
        on: Boolean(qolPack[q.key] ?? true),
        toggle: (v: boolean) => {
          const nextQol = { ...qolPack, [q.key]: v };
          updateOneClickSwitch({ qol_config: nextQol, qol_pack: nextQol });
        },
      })),
    },
  ];
  const allMatrixItems = featureGroups.flatMap((g) => g.items);
  const enabledMatrixCount = allMatrixItems.filter((it) => it.on).length;
  const gearScheme = fullOptions.gear_color_scheme === 'category' ? 'category' : 'tier';
  const gearSummary = !fullOptions.include_gear_t1_t3
    ? '装备词缀染色已关闭'
    : gearScheme === 'category'
    ? fullOptions.csd_mode === 'line_only'
      ? '装备词缀：分类染色（整行）'
      : '装备词缀：分类染色（仅染数值·留破溃色）'
    : fullOptions.csd_mode === 'value_only'
    ? '装备词缀：T级染色（仅染数值·留破溃色）'
    : fullOptions.csd_mode === 'color_and_tag'
    ? '装备词缀：T级染色（数值+徽章·留破溃色）'
    : '装备词缀：T级染色（整行）';
  const runeSummary = !fullOptions.include_expedition_runes ? '航海符文本次跳过'
    : `航海符文：${fullOptions.expedition_rune_style === 'classic_overlay' ? '原版符文' : '精绘徽记'} + 中文`;
  const effectiveZh = realm === 'global' && enableZhPatch;
  const effectivePreset: 'custom' | 'standard_full' | 'zh_only' | 'cn_zero_rename_v3' =
    !enableFuncPatch && effectiveZh ? 'zh_only' : patchPreset === 'standard_full' && !effectiveZh && realm === 'global' ? 'custom' : patchPreset;
  const patchOptions = {
    ...fullOptions,
    apply_zh_translation: effectiveZh,
    include_global_zh: effectiveZh,
    apply_functional_patch: enableFuncPatch,
  };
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
    setEnableZhPatch(realm === 'global' && Boolean(config?.price_patch_options?.include_global_zh ?? config?.price_patch_options?.apply_zh_translation ?? true));
    setEnableFuncPatch(config?.price_patch_options?.apply_functional_patch !== false);
    if (realm === 'global' && patchPreset === 'cn_zero_rename_v3') setPatchPreset('custom');
  }, [realm]);

  const refreshClientSlots = async (dir: string) => {
    if (!dir.trim()) {
      setInstalledSlots({ zh: false, price: false, vfx: false });
      return;
    }
    try {
      const ins: any = await api.patchInspectGame(dir);
      setInstalledSlots({
        zh: Boolean(ins?.is_zh_patched),
        price: Boolean(ins?.is_price_patched),
        vfx: Boolean(ins?.is_vfx_patched),
      });
    } catch {}
  };

  useEffect(() => {
    inspection.current++;
    setInspectMsg('');
    setPatchAlert(null);
    setUndoTarget('');
    setDetectedClientLabel('');
    if (!activeGameDir.trim()) {
      setInstalledSlots({ zh: false, price: false, vfx: false });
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
    void refreshClientSlots(activeGameDir);
    return () => { cancelled = true; };
  }, [realm, activeGameDir]);

  async function handleInstallPatch(pricesOnly = false) {
    if (!activeGameDir.trim()) {
      pushToast('请先在顶部「新手引导」或「设置」中选择游戏安装根目录。', 'err');
      return;
    }
    if (!pricesOnly && !effectiveZh && !enableFuncPatch) {
      pushToast('请至少开启「汉化补丁」或「功能补丁」中的一项。', 'info');
      return;
    }
    setPatchBusy(true);
    setPatchAlert(null);
    setInspectMsg('');
    try {
      const title = pricesOnly
        ? '刷新物价'
        : effectiveZh && enableFuncPatch
        ? '安装汉化 + 功能补丁'
        : effectiveZh
        ? '仅安装国际服汉化补丁'
        : '仅安装功能补丁';
      const res = await runPatch(`${realm === 'cn' ? '国服' : '国际服'} · ${title}`, (token, mode) =>
        pricesOnly
          ? api.patchSyncPricesOnly(activeGameDir, token)
          : api.patchApplyBundle(activeGameDir, effectivePreset, patchOptions, token, mode),
      );
      if (!res) return;
      if (res.ok) {
        setUndoTarget(res.can_undo ? activeGameDir : '');
        void refreshClientSlots(activeGameDir);
      }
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

  async function handleUninstallSlot(slot: 'zh' | 'price', withPrice = false) {
    if (!activeGameDir.trim()) return;
    setPatchBusy(true);
    setPatchAlert(null);
    try {
      const res = await api.patchUninstallSlot(activeGameDir, slot, withPrice);
      const ok = res?.ok === true;
      const detail = res?.error || res?.message || (ok ? '独立补丁层已卸载。' : '卸载失败。');
      setPatchAlert({ kind: ok ? 'ok' : 'err', title: ok ? '单独卸载完成' : '单独卸载失败', detail });
      pushToast(detail, ok ? 'ok' : 'err');
      if (ok) void refreshClientSlots(activeGameDir);
    } catch (err: any) {
      pushToast(`卸载失败：${String(err)}`, 'err');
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
        const plan = await api.patchApplyBundle(activeGameDir, effectivePreset, patchOptions, undefined, 'compatible');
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
      if (ok) {
        setUndoTarget('');
        void refreshClientSlots(activeGameDir);
      }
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

        {/* Independent Dual-Patch Switches: 汉化补丁 & 功能补丁 */}
        <div class="grid-2" style={{ marginBottom: 10 }}>
          <div
            class="panel"
            style={{
              padding: '10px 12px',
              margin: 0,
              borderColor: effectiveZh ? 'rgba(56, 189, 248, 0.45)' : 'var(--border)',
              background: effectiveZh ? 'rgba(56, 189, 248, 0.06)' : 'rgba(13, 16, 23, 0.5)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <strong style={{ fontSize: 13, color: effectiveZh ? '#7dd3fc' : 'var(--text-1)' }}>
                  🌏 汉化补丁
                </strong>
                {realm === 'cn' ? (
                  <span class="chip" style={{ fontSize: 10.5, padding: '1px 6px', color: '#86efac' }}>国服官方自带简体</span>
                ) : (
                  <span class="chip" style={{ fontSize: 10.5, padding: '1px 6px', color: installedSlots.zh ? '#86efac' : 'var(--text-3)' }}>
                    {installedSlots.zh ? '● 已安装' : '○ 未安装'}
                  </span>
                )}
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                {realm === 'global' && installedSlots.zh && (
                  <button
                    type="button"
                    class="btn btn-sm btn-ghost"
                    style={{ color: '#fca5a5', padding: '2px 7px', fontSize: 11 }}
                    disabled={patchBusy}
                    onClick={() => handleUninstallSlot('zh', installedSlots.price)}
                  >
                    仅卸载汉化
                  </button>
                )}
                {realm === 'global' && (
                  <ToggleSwitch
                    label={enableZhPatch ? '开启' : '关闭'}
                    checked={enableZhPatch}
                    disabled={patchBusy}
                    onChange={(v) => {
                      setEnableZhPatch(v);
                      setInspectMsg('');
                      void patchConfig({ price_patch_options: { include_global_zh: v, apply_zh_translation: v } });
                    }}
                  />
                )}
              </div>
            </div>
            <div style={{ fontSize: 11.5, color: 'var(--text-3)', marginTop: 4 }}>
              {realm === 'cn'
                ? '腾讯国服内置官方简体，无需额外开启国际服汉化层。'
                : '独立控制国际服全量简体汉化（已补全 136 条 1.0 遗漏词缀），可与功能补丁分开开关。'}
            </div>
          </div>

          <div
            class="panel"
            style={{
              padding: '10px 12px',
              margin: 0,
              borderColor: enableFuncPatch ? 'rgba(230, 184, 106, 0.48)' : 'var(--border)',
              background: enableFuncPatch ? 'rgba(230, 184, 106, 0.06)' : 'rgba(13, 16, 23, 0.5)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                <strong style={{ fontSize: 13, color: enableFuncPatch ? 'var(--gold)' : 'var(--text-1)' }}>
                  🛠️ 功能补丁
                </strong>
                <span class="chip" style={{ fontSize: 10.5, padding: '1px 6px', color: installedSlots.price ? '#86efac' : 'var(--text-3)' }}>
                  {installedSlots.price ? '● 已安装' : '○ 未安装'}
                </span>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                {installedSlots.price && (
                  <button
                    type="button"
                    class="btn btn-sm btn-ghost"
                    style={{ color: '#fca5a5', padding: '2px 7px', fontSize: 11 }}
                    disabled={patchBusy}
                    onClick={() => handleUninstallSlot('price', false)}
                  >
                    仅卸载功能
                  </button>
                )}
                <ToggleSwitch
                  label={enableFuncPatch ? '开启' : '关闭'}
                  checked={enableFuncPatch}
                  disabled={patchBusy}
                  onChange={(v) => {
                    setEnableFuncPatch(v);
                    setInspectMsg('');
                    void patchConfig({ price_patch_options: { apply_functional_patch: v } });
                  }}
                />
              </div>
            </div>
            <div style={{ fontSize: 11.5, color: 'var(--text-3)', marginTop: 4 }}>
              独立控制地面标价、词缀染色、角标、碑牌、航海与 9 大玩法增强；关闭后可仅安装纯净汉化。
            </div>
          </div>
        </div>

        {enableFuncPatch && (
          <>
            <div class="grid-2">
              {[
                {
                  id: 'custom' as const,
                  title: '工坊自定义方案（推荐 · 按下方独立开关写入）',
                  desc: `100% 按下方每一项独立开关与工坊配色写入。${gearSummary}，${runeSummary}。`,
                },
                {
                  id: 'standard_full' as const,
                  title: '标准全能（强制开启地面标价 + 全部功能）',
                  desc: `强制开启地面物品名标价，其余沿用下方开关。${gearSummary}，徽章${fullOptions.csd_mode === 'color_and_tag' ? '开' : '关'}，Alt 来源色${fullOptions.include_alt_colors ? '开' : '关'}。`,
                },
                {
                  id: 'cn_zero_rename_v3' as const,
                  title: '国服零改名查价版',
                  desc: `保留原名，不在物品名上标价。${gearSummary}，不加徽章。${runeSummary}。需要自定义标价或徽章请选「工坊自定义方案」。`,
                },
              ].filter((opt) => realm === 'cn' ? true : opt.id !== 'cn_zero_rename_v3').map((opt) => (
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

            {/* Full 25-Feature Independent Switch Matrix (Synced 1:1 with Visual Patch Studio) */}
            <div class="feature-matrix" aria-label="功能补丁全量独立开关">
              <div class="feature-matrix-head">
                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                  <strong style={{ fontSize: 12.5, color: 'var(--gold)' }}>
                    🎛 全功能独立开关（已开 {enabledMatrixCount} / {allMatrixItems.length} 项）
                  </strong>
                  <span style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
                    每一项均可单独开关，拨动即保存并与「进阶自定义工坊」实时同步
                  </span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' }}>
                  <button
                    type="button"
                    class="btn btn-sm"
                    disabled={patchBusy}
                    onClick={() => setAllOneClickSwitches(true)}
                  >
                    全部开启
                  </button>
                  <button
                    type="button"
                    class="btn btn-sm"
                    disabled={patchBusy}
                    onClick={() => setAllOneClickSwitches(false)}
                  >
                    全部关闭
                  </button>
                  <button
                    type="button"
                    class="btn btn-sm btn-ghost"
                    onClick={() => {
                      setActiveNav('workshop');
                      setWorkshopTab('patch');
                    }}
                  >
                    进阶配色与规则工坊 →
                  </button>
                </div>
              </div>

              {featureGroups.map((grp) => {
                const grpOn = grp.items.filter((i) => i.on).length;
                const isAffixGroup = grp.items.some((i) => i.id === 'gear_tint');
                return (
                  <div key={grp.title} class="feature-group">
                    <div class="feature-group-title">
                      <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                        <span>{grp.title}</span>
                        {isAffixGroup && fullOptions.include_gear_t1_t3 && (
                          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                            <span style={{ fontSize: 11, color: 'var(--text-3)', fontWeight: 500 }}>染色方式：</span>
                            <div class="segmented" role="tablist" aria-label="装备词缀染色方式" style={{ padding: 2 }}>
                              <button
                                type="button"
                                role="tab"
                                aria-selected={gearScheme === 'tier'}
                                disabled={patchBusy}
                                class={`segmented-item ${gearScheme === 'tier' ? 'active' : ''}`}
                                style={{ padding: '2px 8px', fontSize: 11 }}
                                onClick={() => updateOneClickSwitch({ gear_color_scheme: 'tier' })}
                              >
                                🏆 T级染色
                              </button>
                              <button
                                type="button"
                                role="tab"
                                aria-selected={gearScheme === 'category'}
                                disabled={patchBusy}
                                class={`segmented-item ${gearScheme === 'category' ? 'active' : ''}`}
                                style={{ padding: '2px 8px', fontSize: 11 }}
                                onClick={() => updateOneClickSwitch({ gear_color_scheme: 'category' })}
                              >
                                🎨 分类染色
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                      <span class="tabular" style={{ fontSize: 11, color: grpOn > 0 ? 'var(--emerald)' : 'var(--text-3)' }}>
                        {grpOn} / {grp.items.length}
                      </span>
                    </div>
                    <div class="feature-pill-grid">
                      {grp.items.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          role="switch"
                          aria-checked={item.on}
                          title={item.hint}
                          disabled={patchBusy}
                          class={`feature-pill ${item.on ? 'on' : ''}`}
                          onClick={() => item.toggle(!item.on)}
                        >
                          <span class="feature-pill-label">{item.label}</span>
                          <span class="feature-pill-track" aria-hidden="true" />
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          </>
        )}

        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <button
            type="button"
            class="btn btn-primary btn-lg"
            onClick={() => handleInstallPatch()}
            disabled={patchBusy || (!effectiveZh && !enableFuncPatch)}
          >
            <IconRocket size={16} />
            {stage || (effectiveZh && enableFuncPatch ? '检查并安装：汉化 + 功能补丁' : effectiveZh ? '检查并安装：仅汉化补丁' : enableFuncPatch ? '检查并安装：仅功能补丁' : '请先开启至少一项补丁')}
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

            {/* Fine-grained Drop Item Box Size Sliders (Global Offset / Small-Item Floor / Jackpot Boost) */}
            <div
              class="panel"
              style={{
                padding: '10px 12px',
                margin: 0,
                background: 'rgba(13, 16, 23, 0.55)',
                borderColor: 'rgba(230, 184, 106, 0.24)',
                display: 'flex',
                flexDirection: 'column',
                gap: 8,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--gold)' }}>📐 掉落物品框尺寸精调 (18–45)</span>
                <button
                  type="button"
                  class="btn btn-sm btn-ghost"
                  style={{ fontSize: 11, padding: '2px 7px' }}
                  onClick={() => updateAppearance({ font_size_offset: 0, font_size_min_floor: 24, jackpot_boost: 0 })}
                >
                  重置微调
                </button>
              </div>
              <div class="grid-3" style={{ gap: 10 }}>
                <label class="field" style={{ gap: 3 }}>
                  <span style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, color: 'var(--text-2)' }}>
                    <span>全局框体偏移</span>
                    <strong class="tabular" style={{ color: 'var(--gold)' }}>
                      {appearance.font_size_offset > 0 ? `+${appearance.font_size_offset}` : appearance.font_size_offset}
                    </strong>
                  </span>
                  <input
                    class="range"
                    type="range"
                    min={-8}
                    max={10}
                    value={appearance.font_size_offset}
                    onInput={(e) => updateAppearance({ font_size_offset: Number((e.target as HTMLInputElement).value) })}
                  />
                </label>
                <label class="field" style={{ gap: 3 }}>
                  <span style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, color: 'var(--text-2)' }}>
                    <span>小件框最小保底</span>
                    <strong class="tabular" style={{ color: 'var(--gold)' }}>{appearance.font_size_min_floor}号</strong>
                  </span>
                  <input
                    class="range"
                    type="range"
                    min={18}
                    max={42}
                    value={appearance.font_size_min_floor}
                    onInput={(e) => updateAppearance({ font_size_min_floor: Number((e.target as HTMLInputElement).value) })}
                  />
                </label>
                <label class="field" style={{ gap: 3 }}>
                  <span style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11.5, color: 'var(--text-2)' }}>
                    <span>大货框额外放大</span>
                    <strong class="tabular" style={{ color: 'var(--gold)' }}>+{appearance.jackpot_boost}</strong>
                  </span>
                  <input
                    class="range"
                    type="range"
                    min={0}
                    max={8}
                    value={appearance.jackpot_boost}
                    onInput={(e) => updateAppearance({ jackpot_boost: Number((e.target as HTMLInputElement).value) })}
                  />
                </label>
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
