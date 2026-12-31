import { useMemo, useRef, useState } from 'preact/hooks';
import { fuzzyMatchText } from '../filter_studio/catalogData';
import { amountText } from '../pages/workshop/iconPricing';
import { type Group } from '../pages/workshop/itemIconOptions';
import {
  ALERTS,
  fontScaleEnabled,
  fontScaleHasChanges,
  patchBundleOptions,
  priceLabelsEnabled,
  QOL_NINE_ITEMS,
  rawCustomAffixRules,
} from '../pages/workshop/patchBundleOptions';
import { FIVE_PRICE_TIERS, PATCH_CATEGORIES, PATCH_MODULES, PRICE_TEMPLATES, SCENE_PRESETS } from './catalog';
import { GamePreviewCanvas } from './components/GamePreviewCanvas';
import { PatchAffixPickerDialog, PatchManifestDialog, PatchSyncShareDialog } from './components/PatchDialogs';
import { PatchInspector } from './components/PatchInspector';
import type { CustomAffixRule, PatchCategoryId, PatchModuleSpec, PatchStudioAdapter } from './types';
import './patch_studio.css';

export function PatchStudio({ adapter }: { adapter: PatchStudioAdapter }) {
  const [activeCategory, setActiveCategory] = useState<PatchCategoryId>('all');
  const [searchText, setSearchText] = useState('');
  const [selectedModuleId, setSelectedModuleId] = useState<string>('price_units');
  const [activeIconGroup, setActiveIconGroup] = useState<Group>('waystone');
  const [activeIconId, setActiveIconId] = useState<string>('waystone_16');
  const [undoStack, setUndoStack] = useState<Record<string, any>[]>([]);
  const [applyAlert, setApplyAlert] = useState<{ kind: 'ok' | 'err'; detail: string; suggestion?: string } | null>(null);
  const [openModal, setOpenModal] = useState<null | 'affix' | 'sync' | 'manifest'>(null);
  const [uninstallingSlot, setUninstallingSlot] = useState<null | 'zh' | 'price'>(null);
  const pendingSaveRef = useRef<Promise<unknown>>(Promise.resolve());
  const latestPpoPatchRef = useRef<Record<string, any>>({});

  const ppo = adapter.state.ppo || {};
  const enableZh = adapter.realm === 'global' && Boolean(ppo.include_global_zh ?? ppo.apply_zh_translation);
  const enableFunctional = ppo.apply_functional_patch !== false;
  const bundle = useMemo(() => patchBundleOptions(ppo, 'custom'), [ppo]);
  const enablePrices = priceLabelsEnabled(ppo);
  const uniquePricesOn = Boolean(ppo.include_uniques ?? enablePrices);
  const uniquePriceCustom = Boolean(ppo.unique_price_custom);
  const fontScaleOn = fontScaleEnabled(ppo, adapter.state.font);
  const pcc: Record<string, any> = useMemo(
    () => ({
      enable_d: true,
      enable_c: true,
      enable_e: true,
      d_min_d: 1.0,
      c_min_c: 3.0,
      label_d: 'D',
      label_c: 'C',
      label_e: 'E',
      divine_show_in: 'auto',
      style: ppo.price_tag_style || ppo.style || 'equals_suffix',
      min_exalted: ppo.min_exalted ?? 0,
      ...ppo.price_currency_cfg,
      ...ppo.price_currency_config,
      hide_1c: Boolean(ppo.hide_1c),
    }),
    [ppo],
  );
  const upcc: Record<string, any> = useMemo(
    () => ({
      ...pcc,
      ...(ppo.unique_price_currency_config || {}),
      hide_1c: Boolean(ppo.unique_hide_1c ?? ppo.unique_price_currency_config?.hide_1c ?? pcc.hide_1c),
      price_color: String(ppo.unique_price_color ?? ppo.unique_price_currency_config?.price_color ?? 'auto'),
    }),
    [pcc, ppo],
  );

  // Filter modules visible for this platform
  const platformModules = useMemo(
    () => PATCH_MODULES.filter((m) => !m.platformOnly || m.platformOnly === adapter.platform),
    [adapter.platform],
  );

  const QOL_MODULE_TO_KEY: Record<string, string> = {
    qol_sailing_islands: 'enable_sailing_20_islands',
    qol_vaal_temple: 'enable_vaal_temple_rooms_medallions',
    qol_chaos_trial: 'enable_chaos_trial_ultimatum',
    qol_sekhema_blessings: 'enable_sekhema_seven_blessings',
    qol_endgame_maps: 'enable_endgame_good_maps',
    qol_high_value_chests: 'enable_high_value_chests',
    qol_campaign_rewards: 'enable_mappins_campaign_rewards',
    qol_npc_tags: 'enable_npc_tags_and_talk',
    qol_short_commands: 'enable_short_commands_and_extras',
  };

  // Determine whether a module is currently enabled (100% 1-to-1 independent switches!)
  const isModuleEnabled = (id: string): boolean => {
    const qol = bundle.qol_config || {};
    if (QOL_MODULE_TO_KEY[id]) {
      return Boolean(qol[QOL_MODULE_TO_KEY[id]] ?? true);
    }
    switch (id) {
      case 'price_units':
        return enablePrices;
      case 'price_palette':
        return ppo.price_colors !== false;
      case 'price_uniques':
        return uniquePricesOn;
      case 'affix_csd_style':
        return Boolean(bundle.include_gear_t1_t3);
      case 'affix_alt_source':
        return Boolean(bundle.include_alt_colors);
      case 'affix_custom_rules':
        return Boolean(bundle.enable_custom_affix_rules);
      case 'alert_map_hazards':
        return Boolean(bundle.enable_map_hazards);
      case 'alert_negative_red':
        return Boolean(bundle.enable_negative_red_alerts);
      case 'alert_endgame_danger':
        return Boolean(bundle.enable_sanctum_expedition_chest_monster);
      case 'alert_rewards':
        return Boolean(bundle.enable_reward_alerts);
      case 'alert_foretold_bounty':
        return Boolean(bundle.enable_foretold_bounty_alerts);
      case 'icons_stash_editor':
        return Boolean(bundle.apply_icon_overhaul);
      case 'icons_sailing_runes':
        return Boolean(bundle.include_expedition_runes);
      case 'atlas_tablet_pricing':
        return Boolean(bundle.apply_tablet_isolation);
      case 'atlas_minimap_boost':
        return Boolean(bundle.include_minimap_boost);
      case 'sys_vfx_perf':
        return adapter.state.vfx.skills.length > 0 || Object.values(adapter.state.vfx.env).some(Boolean);
      case 'sys_font_scale':
        return fontScaleOn;
      case 'sys_global_zh':
        return adapter.realm === 'global' && Boolean(ppo.include_global_zh ?? ppo.apply_zh_translation);
      default:
        return true;
    }
  };

  // Undo-aware PPO patcher (serialized promise queue eliminates async race on immediate Install click!)
  const patchPpoWithUndo = (patch: Record<string, any>, toastMsg?: string) => {
    setUndoStack((s) => [...s.slice(-19), structuredClone(ppo)]);
    latestPpoPatchRef.current = { ...latestPpoPatchRef.current, ...patch };
    pendingSaveRef.current = pendingSaveRef.current
      .catch(() => {})
      .then(() => adapter.onPatchPpo(patch));
    if (toastMsg) adapter.onToast(toastMsg, 'ok');
  };

  const handleUndo = () => {
    if (!undoStack.length) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    latestPpoPatchRef.current = { ...prev };
    pendingSaveRef.current = pendingSaveRef.current
      .catch(() => {})
      .then(() => adapter.onPatchPpo(prev));
    adapter.onToast('已撤销上一步补丁修改', 'info');
  };

  const updatePcc = (patch: Record<string, any>) => {
    const next = { ...pcc, ...patch };
    if (!next.enable_d && !next.enable_c && !next.enable_e) {
      adapter.onToast('请至少保留一种标价通货单位。', 'info');
      return;
    }
    patchPpoWithUndo({
      price_currency_config: next,
      style: next.style,
      price_tag_style: next.style,
      min_exalted: next.min_exalted,
    });
  };

  const updateUniquePcc = (patch: Record<string, any>) => {
    const next = { ...upcc, ...patch };
    if (!next.enable_d && !next.enable_c && !next.enable_e) {
      adapter.onToast('传奇标价请至少保留一种通货单位。', 'info');
      return;
    }
    patchPpoWithUndo({
      unique_price_custom: true,
      unique_price_currency_config: next,
      unique_hide_1c: Boolean(next.hide_1c),
      unique_price_color: String(next.price_color || 'auto'),
    });
  };

  const selectPriceTemplate = (index: number) => {
    const preset = PRICE_TEMPLATES[index];
    if (!preset) return;
    const next = {
      ...pcc,
      enable_d: true,
      enable_c: Boolean(preset.chaos),
      enable_e: true,
      d_min_d: 1,
      c_min_c: preset.chaos || 3,
      min_exalted: preset.min,
      style: preset.style,
      marker: preset.marker,
      divine_show_in: 'auto',
      hide_1c: false,
      label_d: preset.zh ? '神' : 'D',
      label_c: preset.zh ? '混' : 'C',
      label_e: preset.zh ? '崇' : 'E',
    };
    patchPpoWithUndo(
      {
        price_currency_config: next,
        style: next.style,
        price_tag_style: next.style,
        min_exalted: next.min_exalted,
        hide_1c: false,
        custom_apply_price_labels: true,
        apply_price_labels: true,
        cn_zero_rename_v3: false,
        price_palette: Object.fromEntries(FIVE_PRICE_TIERS.map(({ key }, i) => [key, preset.colors[i] || 'auto'])),
      },
      `已套用标价模板「${preset.label}」`,
    );
  };

  const applyScenePreset = (presetId: string) => {
    const allQolOn = Object.fromEntries(QOL_NINE_ITEMS.map((q) => [q.key, true]));
    const allAlertsOn = Object.fromEntries(ALERTS.map((a) => [a.key, true]));
    if (presetId === 'standard_full') {
      patchPpoWithUndo(
        {
          ...allAlertsOn,
          custom_apply_price_labels: true,
          apply_price_labels: true,
          cn_zero_rename_v3: false,
          include_uniques: true,
          include_gear_t1_t3: true,
          include_alt_colors: true,
          csd_mode: 'color_and_tag',
          apply_tablet_isolation: true,
          tablet_isolated_mode: true,
          apply_icon_overhaul: true,
          include_icon_overhaul: true,
          include_expedition_runes: true,
          include_minimap_boost: true,
          qol_config: allQolOn,
          qol_pack: allQolOn,
        },
        '已切换至「标准全能」补丁方案',
      );
    } else if (presetId === 'cn_zero_rename') {
      patchPpoWithUndo(
        {
          ...allAlertsOn,
          custom_apply_price_labels: false,
          apply_price_labels: false,
          cn_zero_rename_v3: true,
          include_gear_t1_t3: true,
          include_alt_colors: true,
          csd_mode: 'value_only',
          apply_tablet_isolation: true,
          tablet_isolated_mode: true,
          apply_icon_overhaul: true,
          include_icon_overhaul: true,
          include_expedition_runes: true,
          include_minimap_boost: true,
          qol_config: allQolOn,
          qol_pack: allQolOn,
        },
        '已切换至「国服零改名纯净查价」方案',
      );
    } else if (presetId === 'endgame_speed') {
      const endgameQol = Object.fromEntries(
        QOL_NINE_ITEMS.map((q) => [
          q.key,
          !['enable_mappins_campaign_rewards', 'enable_npc_tags_and_talk'].includes(q.key),
        ]),
      );
      patchPpoWithUndo(
        {
          ...allAlertsOn,
          custom_apply_price_labels: true,
          apply_price_labels: true,
          cn_zero_rename_v3: false,
          min_exalted: 10,
          price_currency_config: { ...pcc, min_exalted: 10 },
          include_gear_t1_t3: true,
          csd_mode: 'color_and_tag',
          apply_tablet_isolation: true,
          tablet_isolated_mode: true,
          include_minimap_boost: true,
          qol_config: endgameQol,
          qol_pack: endgameQol,
        },
        '已切换至「终局高效速刷 (≥10崇起标)」方案',
      );
    } else if (presetId === 'campaign_starter') {
      const campQol = Object.fromEntries(
        QOL_NINE_ITEMS.map((q) => [
          q.key,
          ['enable_mappins_campaign_rewards', 'enable_npc_tags_and_talk', 'enable_short_commands_and_extras', 'enable_high_value_chests'].includes(q.key),
        ]),
      );
      patchPpoWithUndo(
        {
          ...allAlertsOn,
          custom_apply_price_labels: true,
          apply_price_labels: true,
          cn_zero_rename_v3: false,
          min_exalted: 0,
          price_currency_config: { ...pcc, min_exalted: 0, label_d: '神', label_c: '混', label_e: '崇' },
          qol_config: campQol,
          qol_pack: campQol,
        },
        '已切换至「剧情开荒助推」方案',
      );
    } else if (presetId === 'minimal_clean') {
      const qolOff = Object.fromEntries(QOL_NINE_ITEMS.map((q) => [q.key, false]));
      patchPpoWithUndo(
        {
          custom_apply_price_labels: false,
          apply_price_labels: false,
          cn_zero_rename_v3: true,
          include_gear_t1_t3: false,
          include_alt_colors: false,
          enable_map_hazards: true,
          enable_negative_red_alerts: true,
          enable_sanctum_expedition_chest_monster: false,
          enable_reward_alerts: false,
          enable_foretold_bounty_alerts: false,
          include_minimap_boost: true,
          apply_icon_overhaul: true,
          include_icon_overhaul: true,
          qol_config: qolOff,
          qol_pack: qolOff,
        },
        '已切换至「极简清爽版」方案',
      );
    }
  };

  const toggleFontScale = (nextOn: boolean) => {
    const f = adapter.state.font;
    if (nextOn && !fontScaleHasChanges(f)) {
      void adapter.onUpdateFont({
        scale_enabled: true,
        ui_scale: 1.15,
        tooltip_scale: 1.15,
        quad_stash_scale: 1.15,
        line_spacing: 1.25,
      });
      patchPpoWithUndo(
        { enable_font_scale: true },
        '已开启游戏字号缩放（默认设为 115% 护眼大字，可在右侧自由微调倍率）',
      );
    } else {
      void adapter.onUpdateFont({ scale_enabled: nextOn });
      patchPpoWithUndo(
        { enable_font_scale: nextOn },
        nextOn ? '已开启游戏字号与行距缩放' : '已关闭游戏字号与行距缩放（滑块数值已保留）',
      );
    }
  };

  const setAllFunctionalModules = (nextOn: boolean) => {
    const allAlerts = Object.fromEntries(ALERTS.map((a) => [a.key, nextOn]));
    const allQol = Object.fromEntries(QOL_NINE_ITEMS.map((q) => [q.key, nextOn]));
    if (!nextOn) {
      void adapter.onUpdateFont({ scale_enabled: false });
    }
    patchPpoWithUndo(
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
      nextOn ? '已一键开启全部功能细分模块' : '已一键关闭全部功能细分模块，可按需单独勾选想启用的项目',
    );
  };

  // Inline quick toggle inside Column 2 (every single functional module is 100% independent!)
  const toggleModuleInline = (mod: PatchModuleSpec) => {
    const nextOn = !isModuleEnabled(mod.id);
    const qol = bundle.qol_config || {};
    const qolKey = QOL_MODULE_TO_KEY[mod.id];
    if (qolKey) {
      const np = { ...qol, [qolKey]: nextOn };
      patchPpoWithUndo({ qol_config: np, qol_pack: np });
      return;
    }
    switch (mod.id) {
      case 'price_units':
        patchPpoWithUndo({ custom_apply_price_labels: nextOn, apply_price_labels: nextOn, cn_zero_rename_v3: !nextOn });
        break;
      case 'price_palette':
        patchPpoWithUndo({ price_colors: nextOn });
        break;
      case 'price_uniques':
        patchPpoWithUndo({
          include_uniques: nextOn,
          unique_price_standalone: nextOn && !enablePrices,
        });
        break;
      case 'affix_csd_style':
        patchPpoWithUndo({ include_gear_t1_t3: nextOn });
        break;
      case 'affix_alt_source':
        patchPpoWithUndo({ include_alt_colors: nextOn });
        break;
      case 'affix_custom_rules':
        patchPpoWithUndo({ enable_custom_affix_rules: nextOn });
        break;
      case 'alert_map_hazards':
        patchPpoWithUndo({ enable_map_hazards: nextOn });
        break;
      case 'alert_negative_red':
        patchPpoWithUndo({ enable_negative_red_alerts: nextOn });
        break;
      case 'alert_endgame_danger':
        patchPpoWithUndo({ enable_sanctum_expedition_chest_monster: nextOn });
        break;
      case 'alert_rewards':
        patchPpoWithUndo({ enable_reward_alerts: nextOn });
        break;
      case 'alert_foretold_bounty':
        patchPpoWithUndo({ enable_foretold_bounty_alerts: nextOn });
        break;
      case 'icons_stash_editor':
        patchPpoWithUndo({ include_icon_overhaul: nextOn, apply_icon_overhaul: nextOn });
        break;
      case 'icons_sailing_runes':
        patchPpoWithUndo({ include_expedition_runes: nextOn });
        break;
      case 'atlas_tablet_pricing':
        patchPpoWithUndo({ tablet_isolated_mode: nextOn, apply_tablet_isolation: nextOn });
        break;
      case 'atlas_minimap_boost':
        patchPpoWithUndo({ include_minimap_boost: nextOn });
        break;
      case 'sys_font_scale':
        toggleFontScale(nextOn);
        break;
      case 'sys_global_zh':
        if (adapter.realm === 'global') {
          patchPpoWithUndo({ include_global_zh: nextOn, apply_zh_translation: nextOn });
        } else {
          adapter.onToast('腾讯国服已自带中文，此开关仅对国际服生效', 'info');
        }
        break;
      default:
        setSelectedModuleId(mod.id);
    }
  };

  // Counts & Filtered Accordion Tree
  const catCounts = useMemo(() => {
    const map: Record<string, number> = { all: platformModules.length };
    for (const m of platformModules) map[m.category] = (map[m.category] || 0) + 1;
    return map;
  }, [platformModules]);

  const filteredModules = useMemo(() => {
    const q = searchText.trim();
    return platformModules.filter((m) => {
      if (activeCategory !== 'all' && m.category !== activeCategory) return false;
      if (!q) return true;
      return (
        fuzzyMatchText(m.title, q) ||
        fuzzyMatchText(m.subtitle, q) ||
        fuzzyMatchText(m.group, q) ||
        fuzzyMatchText(m.keywords, q)
      );
    });
  }, [platformModules, activeCategory, searchText]);

  const groupedModules = useMemo(() => {
    const map = new Map<string, PatchModuleSpec[]>();
    for (const m of filteredModules) {
      if (!map.has(m.group)) map.set(m.group, []);
      map.get(m.group)!.push(m);
    }
    return Array.from(map.entries()).map(([name, items]) => ({ name, items }));
  }, [filteredModules]);

  const selectedModule =
    platformModules.find((m) => m.id === selectedModuleId) || filteredModules[0] || platformModules[0];

  const enabledCount = platformModules.filter((m) => isModuleEnabled(m.id)).length;
  const c2e = adapter.d2c > 0 ? amountText(adapter.d2e / adapter.d2c) : '18';

  const primaryInstallLabel = adapter.busyStage
    ? adapter.busyStage
    : enableZh && enableFunctional
    ? '🚀 预检并安装：汉化 + 功能补丁'
    : enableZh
    ? '🚀 预检并安装：仅汉化补丁'
    : enableFunctional
    ? '🚀 预检并安装：仅功能补丁'
    : '请至少开启一项补丁';

  async function handleUninstallSlot(slot: 'zh' | 'price', withPrice = false) {
    if (!adapter.onUninstallSlot || uninstallingSlot) return;
    setUninstallingSlot(slot);
    setApplyAlert(null);
    try {
      const res = await adapter.onUninstallSlot(slot, withPrice);
      if (res) setApplyAlert({ kind: res.ok ? 'ok' : 'err', detail: res.message });
    } finally {
      setUninstallingSlot(null);
    }
  }

  async function handlePrimaryInstall() {
    if (!adapter.onApplyMainPatch) {
      setOpenModal('sync');
      return;
    }
    if (!enableZh && !enableFunctional) {
      adapter.onToast('请至少开启「汉化补丁」或「功能补丁」中的一项。', 'info');
      return;
    }
    setApplyAlert(null);
    // Ensure any recent UI toggle/color edit has finished flushing to ConfigStore before Rust reads it!
    await pendingSaveRef.current.catch(() => {});
    const mergedPpo = { ...ppo, ...latestPpoPatchRef.current };
    latestPpoPatchRef.current = {};
    const mergedBundle = patchBundleOptions(mergedPpo, 'custom');
    const mergedEnablePrices = Boolean(
      mergedPpo.custom_apply_price_labels ?? (!mergedPpo.cn_zero_rename_v3 && (mergedPpo.apply_price_labels ?? true)),
    );
    const mergedPcc = {
      ...pcc,
      ...(mergedPpo.price_currency_cfg || {}),
      ...(mergedPpo.price_currency_config || {}),
      style: mergedPpo.price_currency_config?.style || mergedPpo.price_tag_style || mergedPpo.style || pcc.style,
      min_exalted: mergedPpo.price_currency_config?.min_exalted ?? mergedPpo.min_exalted ?? pcc.min_exalted,
      hide_1c: Boolean(mergedPpo.hide_1c),
    };
    const finalZh = adapter.realm === 'global' && Boolean(mergedPpo.include_global_zh ?? mergedPpo.apply_zh_translation);
    const finalFunc = mergedPpo.apply_functional_patch !== false;
    const finalFontScale = finalFunc && fontScaleEnabled(mergedPpo, adapter.state.font);
    const options = {
      ...mergedBundle,
      apply_zh_translation: finalZh,
      include_global_zh: finalZh,
      apply_functional_patch: finalFunc,
      apply_price_labels: finalFunc && mergedEnablePrices,
      cn_zero_rename_v3: !finalFunc || !mergedEnablePrices,
      enable_custom_affix_rules: finalFunc && Boolean(mergedBundle.enable_custom_affix_rules),
      enable_font_scale: finalFontScale,
      custom_font: { ...adapter.state.font, scale_enabled: finalFontScale },
      price_currency_config: mergedPcc,
      style: mergedPcc.style,
      price_tag_style: mergedPcc.style,
      min_exalted: mergedPcc.min_exalted,
    };
    const res = await adapter.onApplyMainPatch(options);
    if (!res) return;
    setApplyAlert({ kind: res.ok ? 'ok' : 'err', detail: res.message, suggestion: res.suggestion });
  }

  return (
    <div class="ps-root">
      {/* ========== TOP ACTION BAR ========== */}
      <header class="ps-toolbar">
        <div class="ps-toolbar-row">
          <div class="ps-toolbar-group">
            <select
              class="ps-select"
              style={{ width: 220 }}
              aria-label="一键切换补丁场景方案"
              value=""
              onChange={(e) => {
                const v = e.currentTarget.value;
                e.currentTarget.value = '';
                if (v) applyScenePreset(v);
              }}
            >
              <option value="">✨ 一键套用场景方案…</option>
              {SCENE_PRESETS.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>

            <input
              class="ps-input"
              style={{ width: 176 }}
              placeholder="🔍 搜索补丁（反伤/航海/角标）"
              value={searchText}
              onInput={(e) => setSearchText(e.currentTarget.value)}
            />

            {adapter.onRealmSwitch && (
              <div class="ps-seg" role="group" aria-label="补丁区服切换">
                <button
                  type="button"
                  class={`ps-seg-btn ${adapter.realm === 'global' ? 'active' : ''}`}
                  onClick={() => adapter.onRealmSwitch?.('global')}
                >
                  国际服
                </button>
                <button
                  type="button"
                  class={`ps-seg-btn ${adapter.realm === 'cn' ? 'active' : ''}`}
                  onClick={() => adapter.onRealmSwitch?.('cn')}
                >
                  腾讯国服
                </button>
              </div>
            )}

            <span class="ps-pill" title={adapter.marketInfoText}>
              {adapter.hasRates ? `1神=${amountText(adapter.d2e)}崇 · 1混=${c2e}崇` : '实时行情同步中'}
            </span>
          </div>

          <div class="ps-toolbar-group">
            <button type="button" class="ps-btn" disabled={!undoStack.length} onClick={handleUndo}>
              ↶ 撤销
            </button>
            <button type="button" class="ps-btn" onClick={() => setOpenModal('manifest')}>
              {'</>'} 方案清单
            </button>
            <button type="button" class="ps-btn ps-btn-cyan" onClick={() => setOpenModal('sync')}>
              ☁️ 云端同步 / 分享
            </button>
            {adapter.platform === 'desktop' ? (
              <>
                {adapter.onOpenLocalThirdPartyPanel && (
                  <button type="button" class="ps-btn ps-btn-purple" onClick={adapter.onOpenLocalThirdPartyPanel}>
                    📦 本地第三方包
                  </button>
                )}
                {adapter.onRefreshPricesOnly && (
                  <button
                    type="button"
                    class="ps-btn ps-btn-emerald"
                    disabled={Boolean(adapter.busyStage)}
                    onClick={() => void adapter.onRefreshPricesOnly!()}
                  >
                    💰 仅刷新物价
                  </button>
                )}
                <button
                  type="button"
                  class="ps-btn ps-btn-gold"
                  disabled={Boolean(adapter.busyStage) || Boolean(uninstallingSlot) || (!enableZh && !enableFunctional)}
                  onClick={() => void handlePrimaryInstall()}
                >
                  {primaryInstallLabel}
                </button>
              </>
            ) : (
              <button type="button" class="ps-btn ps-btn-gold" onClick={() => setOpenModal('sync')}>
                ☁️ 同步到桌面端直装
              </button>
            )}
          </div>
        </div>

        {/* Independent Dual-Patch Switch Strip: 汉化补丁 & 功能补丁 */}
        <div class="ps-slot-bar" aria-label="汉化补丁与功能补丁独立开关">
          {/* Slot 1: Global ZH Translation Patch */}
          <div class={`ps-slot-card is-zh ${enableZh ? 'is-on' : ''} ${adapter.realm === 'cn' ? 'is-disabled' : ''}`}>
            <div class="ps-slot-meta">
              <div class="ps-slot-title-row">
                <strong style={{ fontSize: 12.5, color: enableZh ? '#7dd3fc' : 'var(--ps-text)' }}>
                  🌏 汉化补丁
                </strong>
                {adapter.realm === 'cn' ? (
                  <span class="ps-slot-badge installed">国服官方自带简体</span>
                ) : adapter.platform === 'desktop' && adapter.installedSlots ? (
                  <span class={`ps-slot-badge ${adapter.installedSlots.zh ? 'installed' : ''}`}>
                    {adapter.installedSlots.loading ? '检测中…' : adapter.installedSlots.zh ? '● 已安装' : '○ 未安装'}
                  </span>
                ) : null}
              </div>
              <span style={{ fontSize: 11, color: 'var(--ps-text-2)' }}>
                {adapter.realm === 'cn'
                  ? '腾讯国服内置官方简中，无需叠加国际服汉化槽位。'
                  : '国际服完整简体汉化（已补全 1.0 全部 136 条遗漏词缀），独立于功能补丁开关。'}
              </span>
            </div>
            <div class="ps-slot-controls">
              {adapter.platform === 'desktop' && adapter.realm === 'global' && adapter.installedSlots?.zh && adapter.onUninstallSlot && (
                <button
                  type="button"
                  class="ps-btn ps-btn-sm ps-btn-danger"
                  disabled={Boolean(adapter.busyStage) || Boolean(uninstallingSlot)}
                  title={adapter.installedSlots.price ? '卸载汉化补丁（将同步卸载依赖汉化槽的功能补丁）' : '仅卸载国际服汉化补丁'}
                  onClick={() => void handleUninstallSlot('zh', Boolean(adapter.installedSlots?.price))}
                >
                  {uninstallingSlot === 'zh' ? '卸载中…' : '仅卸载汉化'}
                </button>
              )}
              {adapter.realm === 'global' && (
                <button
                  type="button"
                  role="switch"
                  aria-checked={enableZh}
                  aria-label="独立开启或关闭国际服汉化补丁"
                  class="ps-mini-switch"
                  onClick={() =>
                    patchPpoWithUndo(
                      { include_global_zh: !enableZh, apply_zh_translation: !enableZh },
                      !enableZh ? '已开启「汉化补丁」（点击安装即写入）' : '已关闭「汉化补丁」（保留已装汉化，仅写入功能补丁）',
                    )
                  }
                />
              )}
            </div>
          </div>

          {/* Slot 2: Functional Visual Patch */}
          <div class={`ps-slot-card ${enableFunctional ? 'is-on' : ''}`}>
            <div class="ps-slot-meta">
              <div class="ps-slot-title-row">
                <strong style={{ fontSize: 12.5, color: enableFunctional ? 'var(--ps-gold-bright)' : 'var(--ps-text)' }}>
                  🛠️ 功能补丁
                </strong>
                {adapter.platform === 'desktop' && adapter.installedSlots && (
                  <span class={`ps-slot-badge ${adapter.installedSlots.price ? 'installed' : ''}`}>
                    {adapter.installedSlots.loading ? '检测中…' : adapter.installedSlots.price ? '● 已安装' : '○ 未安装'}
                  </span>
                )}
              </div>
              <span style={{ fontSize: 11, color: 'var(--ps-text-2)' }}>
                {enableFunctional
                  ? `地面标价 / 词缀染色 / 角标 / 碑牌 / 航海 20 岛与 9 大玩法（已开 ${enabledCount} 项，重装即时生效）`
                  : '已关闭功能补丁：仅单独安装汉化补丁，不改动装备/标价/图标/玩法文件。'}
              </span>
            </div>
            <div class="ps-slot-controls">
              {adapter.platform === 'desktop' && adapter.installedSlots?.price && adapter.onUninstallSlot && (
                <button
                  type="button"
                  class="ps-btn ps-btn-sm ps-btn-danger"
                  disabled={Boolean(adapter.busyStage) || Boolean(uninstallingSlot)}
                  title="仅卸载功能补丁，国际服汉化层保持完好"
                  onClick={() => void handleUninstallSlot('price', false)}
                >
                  {uninstallingSlot === 'price' ? '卸载中…' : '仅卸载功能'}
                </button>
              )}
              <button
                type="button"
                role="switch"
                aria-checked={enableFunctional}
                aria-label="独立开启或关闭功能补丁"
                class="ps-mini-switch"
                onClick={() =>
                  patchPpoWithUndo(
                    { apply_functional_patch: !enableFunctional },
                    !enableFunctional ? '已开启「功能补丁」' : '已关闭「功能补丁」（可单独安装汉化补丁）',
                  )
                }
              />
            </div>
          </div>
        </div>

        <div class="ps-toolbar-row" style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
          <span>
            已启用 <strong style={{ color: 'var(--ps-gold-bright)' }}>{enabledCount}</strong> / {platformModules.length} 项独立功能模块
            · {adapter.realm === 'cn' ? '腾讯国服口径' : '国际服口径'} · 所有细分项均可单独开关，重装 100% 即时生效
          </span>
          <div class="ps-toolbar-group">
            <button type="button" class="ps-btn ps-btn-sm" onClick={() => setAllFunctionalModules(true)}>
              全部开启
            </button>
            <button type="button" class="ps-btn ps-btn-sm" onClick={() => setAllFunctionalModules(false)}>
              全部关闭
            </button>
            <button type="button" class="ps-btn ps-btn-sm ps-btn-emerald" onClick={() => setOpenModal('affix')}>
              🏷 19,940 词缀染色选择器
            </button>
          </div>
        </div>
      </header>

      {applyAlert && (
        <div class={`ps-notice ${applyAlert.kind === 'ok' ? 'ps-notice-ok' : 'ps-notice-err'}`}>
          <div style={{ whiteSpace: 'pre-line' }}>{applyAlert.detail}</div>
          {applyAlert.suggestion && <div style={{ marginTop: 4, opacity: 0.9 }}>建议：{applyAlert.suggestion}</div>}
        </div>
      )}

      {/* ========== 3-COLUMN VISUAL PATCH WORKBENCH ========== */}
      <div class="ps-workbench">
        {/* Col 1: 8-Category Icon Rail */}
        <nav class="ps-cat-rail" aria-label="功能补丁分类">
          {PATCH_CATEGORIES.map((cat) => {
            const cnt = catCounts[cat.id] || 0;
            const active = activeCategory === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                class={`ps-cat-btn ${active ? 'active' : ''}`}
                title={`${cat.label} (${cnt} 项)`}
                onClick={() => setActiveCategory(cat.id)}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke={active ? cat.accent : 'currentColor'} stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d={cat.svgPath} />
                </svg>
                <span>{cat.short}</span>
                <span class="ps-cat-cnt">{cnt}</span>
              </button>
            );
          })}
        </nav>

        {/* Col 2: Native <details> Accordion Module Tree */}
        <aside class="ps-tree-pane" aria-label="补丁模块列表">
          <div class="ps-tree-head">
            <strong style={{ fontSize: 12.5 }}>
              {PATCH_CATEGORIES.find((c) => c.id === activeCategory)?.label || '全部功能补丁'} ({filteredModules.length})
            </strong>
            <span style={{ fontSize: 11, color: 'var(--ps-text-3)' }}>点行预览 · 拨动开关</span>
          </div>

          <div class="ps-tree-scroll">
            {groupedModules.length === 0 ? (
              <div class="ps-notice">未找到匹配的补丁模块，请清空搜索词重试。</div>
            ) : (
              groupedModules.map((grp) => (
                <details key={grp.name} class="ps-group" open>
                  <summary>
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{grp.name}</span>
                    <span class="ps-group-cnt">{grp.items.length}</span>
                  </summary>
                  <div class="ps-mod-list">
                    {grp.items.map((mod) => {
                      const isSel = selectedModule?.id === mod.id;
                      const isOn = isModuleEnabled(mod.id);
                      const isVfxSlot = mod.id === 'sys_vfx_perf';
                      const hasToggle = !['atlas_regex_tool', 'sys_vfx_perf', 'sys_ini_tuner'].includes(mod.id)
                        && !(mod.id === 'sys_global_zh' && adapter.realm === 'cn');
                      return (
                        <div
                          key={mod.id}
                          class={`ps-mod-row ${isSel ? 'selected' : ''} ${!isOn ? 'is-off' : ''}`}
                          onClick={() => setSelectedModuleId(mod.id)}
                        >
                          <span class="ps-mod-bar" style={{ backgroundColor: isOn ? mod.accentHex : '#475569' }} />
                          <div class="ps-mod-meta">
                            <span class="ps-mod-title" title={mod.title}>{mod.title}</span>
                            <span class="ps-mod-sub">
                              <span class="ps-asset-tag">{mod.assetTag}</span>
                              <span style={{ overflow: 'hidden', textOverflow: 'ellipsis' }}>{mod.subtitle}</span>
                            </span>
                          </div>
                          {hasToggle ? (
                            <button
                              type="button"
                              role="switch"
                              aria-checked={isOn}
                              aria-label={`${isOn ? '关闭' : '开启'} ${mod.title}`}
                              class="ps-mini-switch"
                              onClick={(e) => {
                                e.stopPropagation();
                                toggleModuleInline(mod);
                              }}
                            />
                          ) : isVfxSlot ? (
                            <span class="ps-asset-tag" title="独立特效槽位，点入按技能与环境分别开关">
                              独立槽
                            </span>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                </details>
              ))
            )}
          </div>
        </aside>

        {/* Col 3: Live Game Preview Canvas + Focused Inspector */}
        <section class="ps-inspector" aria-label="补丁详情与实时游戏预览">
          <div class="ps-insp-head">
            <div style={{ minWidth: 0 }}>
              <strong style={{ fontSize: 13.5, color: 'var(--ps-gold-bright)' }}>{selectedModule.title}</strong>
              <span style={{ marginLeft: 8, fontSize: 11.5, color: 'var(--ps-text-2)' }}>{selectedModule.subtitle}</span>
            </div>
            <span class="ps-asset-tag" style={{ fontSize: 11, padding: '2px 7px' }}>
              目标层：{selectedModule.assetTag}
            </span>
          </div>

          <div class="ps-insp-scroll">
            <GamePreviewCanvas
              module={selectedModule}
              adapter={adapter}
              bundle={bundle}
              pcc={pcc}
              enablePrices={enablePrices}
              uniquePricesOn={uniquePricesOn}
              uniquePriceCustom={uniquePriceCustom}
              upcc={upcc}
              activeIconGroup={activeIconGroup}
              activeIconId={activeIconId}
              onSelectIconGroup={setActiveIconGroup}
              onSelectIconId={setActiveIconId}
            />

            <PatchInspector
              module={selectedModule}
              adapter={adapter}
              bundle={bundle}
              pcc={pcc}
              enablePrices={enablePrices}
              uniquePricesOn={uniquePricesOn}
              uniquePriceCustom={uniquePriceCustom}
              upcc={upcc}
              fontScaleOn={fontScaleOn}
              activeIconGroup={activeIconGroup}
              activeIconId={activeIconId}
              onPatchPpo={patchPpoWithUndo}
              onToggleFontScale={toggleFontScale}
              onUpdatePcc={updatePcc}
              onUpdateUniquePcc={updateUniquePcc}
              onSelectPriceTemplate={selectPriceTemplate}
              onSelectIconGroup={setActiveIconGroup}
              onSelectIconId={setActiveIconId}
              onOpenAffixPicker={() => setOpenModal('affix')}
            />
          </div>
        </section>
      </div>

      {/* ========== MODALS ========== */}
      <PatchAffixPickerDialog
        open={openModal === 'affix'}
        onClose={() => setOpenModal(null)}
        adapter={adapter}
        existingRules={rawCustomAffixRules(ppo)}
        onAddRules={(added: CustomAffixRule[]) => {
          if (!added.length) {
            adapter.onToast('所选词缀均已在自定义清单中', 'info');
            return;
          }
          const cur = rawCustomAffixRules(ppo);
          patchPpoWithUndo(
            { enable_custom_affix_rules: true, custom_affix_rules: [...added, ...cur] },
            `已加入 ${added.length} 条自定义词缀染色规则！`,
          );
          setSelectedModuleId('affix_custom_rules');
        }}
      />

      <PatchSyncShareDialog
        open={openModal === 'sync'}
        onClose={() => setOpenModal(null)}
        adapter={adapter}
        onImportPpoJson={(importedPpo) => {
          patchPpoWithUndo(importedPpo, '已成功导入补丁方案！');
        }}
      />

      <PatchManifestDialog
        open={openModal === 'manifest'}
        onClose={() => setOpenModal(null)}
        bundle={bundle}
        state={adapter.state}
        onToast={adapter.onToast}
      />
    </div>
  );
}
