import { gearTintEnabled } from './affixColors.ts';

export const ALERTS = [
  { key: 'enable_map_hazards', label: '☠ 地图危险', hint: '反伤、禁回复、禁偷取与降低最大抗性' },
  { key: 'enable_negative_red_alerts', label: '☠ 负面效果预警', hint: '只标注明确的负面效果，降低属性需求等增益不报险' },
  { key: 'enable_sanctum_expedition_chest_monster', label: '⚠ 终局危险', hint: '试炼、探险、宝箱和怪物' },
  { key: 'enable_reward_alerts', label: '★ 终局收益', hint: '祭祀、日志、试炼、精髓等收益词缀' },
  { key: 'enable_foretold_bounty_alerts', label: '★ 预言悬赏', hint: '关注清单，非实时估价' },
] as const;

export const QOL_NINE_ITEMS = [
  { key: 'enable_mappins_campaign_rewards', label: '剧情地图永久属性与天赋点奖励标记' },
  { key: 'enable_vaal_temple_rooms_medallions', label: '瓦尔神庙房间与奖章高价值提示' },
  { key: 'enable_chaos_trial_ultimatum', label: '混沌试炼 / 最后通牒高危词缀预警' },
  { key: 'enable_high_value_chests', label: '终局高价值保险箱与异界特殊宝箱标注' },
  { key: 'enable_sekhema_seven_blessings', label: '丝克玛圣所七大祝福与负增益红警' },
  { key: 'enable_endgame_good_maps', label: '异界高密度优质图布局评级标识' },
  { key: 'enable_sailing_20_islands', label: '航海 20 处传言 · 按地图识别目的地' },
  { key: 'enable_npc_tags_and_talk', label: 'NPC 功能标签与快捷交互精简' },
  { key: 'enable_short_commands_and_extras', label: '12 组快捷斜杠短指令与阿拉伯数字优化' },
];

type PatchPreset = 'standard_full' | 'cn_zero_rename_v3' | 'zh_only' | 'custom';
export type CsdMode = 'value_only' | 'line_only' | 'color_and_tag';
export type GearColorScheme = 'tier' | 'category';

export function resolveGearColorScheme(ppo: Record<string, any> | null | undefined): GearColorScheme {
  const raw = ppo?.gear_color_scheme ?? ppo?.csd_config?.gear_color_scheme;
  return raw === 'category' ? 'category' : 'tier';
}

export function priceLabelsEnabled(ppo: Record<string, any> | null | undefined): boolean {
  const src = ppo ?? {};
  return Boolean(
    src.custom_apply_price_labels ?? (!src.cn_zero_rename_v3 && (src.apply_price_labels ?? true)),
  );
}

export function rawCustomAffixRules(ppo: Record<string, any> | null | undefined): any[] {
  const src = ppo ?? {};
  const rules = src.custom_affix_rules ?? src.csd_config?.custom_affix_rules;
  return Array.isArray(rules) ? rules : [];
}

export function fontScaleHasChanges(font?: {
  ui_scale?: number;
  tooltip_scale?: number;
  quad_stash_scale?: number;
  line_spacing?: number;
} | null): boolean {
  if (!font) return false;
  return (
    Math.abs((font.ui_scale ?? 1) - 1) > 0.005 ||
    Math.abs((font.tooltip_scale ?? 1) - 1) > 0.005 ||
    Math.abs((font.quad_stash_scale ?? 1) - 1) > 0.005 ||
    Math.abs((font.line_spacing ?? 1.2) - 1.2) > 0.005
  );
}

export function fontScaleEnabled(
  ppo: Record<string, any> | null | undefined,
  font?: {
    scale_enabled?: boolean | null;
    ui_scale?: number;
    tooltip_scale?: number;
    quad_stash_scale?: number;
    line_spacing?: number;
  } | null,
): boolean {
  const explicit = ppo?.enable_font_scale ?? font?.scale_enabled;
  if (typeof explicit === 'boolean') return explicit;
  return fontScaleHasChanges(font);
}

// CN suppresses badges and defaults to ValueOnly so PoE2's native Fractured (破溃)
// gold colour stays visibly distinct. Preserve explicit LineOnly / ValueOnly choices
// without mutating the draft.
function resolveCsdMode(mode: unknown, preset: PatchPreset): CsdMode {
  if (preset === 'zh_only') return 'value_only';
  if (mode === 'line_only') return 'line_only';
  if (mode === 'color_and_tag') return preset === 'cn_zero_rename_v3' ? 'value_only' : 'color_and_tag';
  return 'value_only';
}

// Resolve the same switches for the editor, preview and write.
export function patchBundleOptions(ppo: Record<string, any>, preset: PatchPreset) {
  const csd = ppo.csd_config ?? {};
  const mode = ppo.csd_mode ?? csd.mode ?? 'color_and_tag';
  const rules = rawCustomAffixRules(ppo);
  const disabled = preset === 'zh_only';
  const customRulesEnabled = !disabled && Boolean(ppo.enable_custom_affix_rules ?? csd.enable_custom_affix_rules ?? true);
  const activeRules = customRulesEnabled ? rules.filter((r: any) => r?.enabled !== false) : [];
  const runeStyle: 'banana_art' | 'classic_overlay' =
    ppo.expedition_rune_style === 'classic_overlay' ? 'classic_overlay' : 'banana_art';
  const alerts = Object.fromEntries(ALERTS.map(({ key }) => {
    const legacyOff = key === 'enable_sanctum_expedition_chest_monster' && ppo.include_expedition_trials === false;
    return [key, !disabled && Boolean(ppo[key] ?? csd[key] ?? (!legacyOff && (ppo.include_map_hazards ?? true)))];
  })) as Record<typeof ALERTS[number]['key'], boolean>;
  const qol = Object.fromEntries(QOL_NINE_ITEMS.map(({ key }) => {
    const legacy = key === 'enable_sailing_20_islands' ? ppo.include_ocean_rumours : undefined;
    return [key, !disabled && Boolean(ppo.qol_pack?.[key] ?? ppo.qol_config?.[key] ?? legacy ?? true)];
  }));
  return {
    ...ppo,
    ...alerts,
    csd_mode: resolveCsdMode(mode, preset),
    csd_palette: ppo.csd_palette ?? csd.palette ?? 'native',
    gear_color_scheme: resolveGearColorScheme(ppo),
    include_gear_t1_t3: !disabled && Boolean(gearTintEnabled(ppo)),
    include_alt_colors: !disabled && Boolean(ppo.include_alt_colors ?? true),
    enable_custom_affix_rules: customRulesEnabled,
    custom_affix_rules: activeRules,
    apply_tablet_isolation: !disabled && Boolean(ppo.tablet_isolated_mode ?? ppo.apply_tablet_isolation ?? true),
    apply_icon_overhaul: !disabled && Boolean(ppo.include_icon_overhaul ?? ppo.apply_icon_overhaul ?? true),
    include_minimap_boost: !disabled && Boolean(ppo.include_minimap_boost ?? true),
    // The remnant bar and tome are not price icons or island rumours.
    include_expedition_runes: !disabled && Boolean(ppo.include_expedition_runes ?? true),
    expedition_rune_style: runeStyle,
    ...(disabled
      ? { enable_font_scale: false }
      : typeof ppo.enable_font_scale === 'boolean'
      ? { enable_font_scale: ppo.enable_font_scale }
      : {}),
    qol_config: qol,
  };
}
