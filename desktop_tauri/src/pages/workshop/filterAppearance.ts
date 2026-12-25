import { useEffect, useRef, useState } from 'preact/hooks';
import {
  buildDefaultTiersForTheme, FILTER_PRESETS_DEFAULT, FILTER_THEMES_DEFAULT, VOICE_PACKS_DEFAULT,
} from '../../api/tauri';
import type { AppConfig, FilterAppearanceConfig, FilterPresetId, FilterThemeId } from '../../types/ipc';
import { pinEdits, readStrategy, switchTheme } from './filterPreferences';

// Match FilterAppearanceConfig::from_theme. Both desktop editors must apply
// the same audio, box size and palette when switching themes.
const THEME_AUDIO: Record<FilterThemeId, [string, number]> = {
  obsidian_gold: ['xinglan_sweet', 260],
  neon_loot: ['beibei_dongbei', 285],
  morandi_eye: ['feiyue_mature', 195],
  emerald_minimal: ['shuangyu_anchor', 215],
  sakura_pastel: ['nuomi_cute', 240],
  colorblind_high_contrast: ['builtin', 300],
};

export const isVoicePack = (id: string) => VOICE_PACKS_DEFAULT.some(v => v.id === id);

function defaults(theme: FilterThemeId): FilterAppearanceConfig {
  const [voice_pack_id, sound_volume] = THEME_AUDIO[theme];
  return {
    theme, voice_pack_id, sound_volume,
    box_size_preset: theme === 'colorblind_high_contrast' ? 'comfort_large' : 'standard',
    font_size_offset: 0, font_size_min_floor: theme === 'colorblind_high_contrast' ? 32 : 24,
    jackpot_boost: 0, icon_strategy: 'all', compat_price_patch: true,
    tiers: buildDefaultTiersForTheme(theme), pinned: [], strategy: readStrategy(),
  };
}

function readSaved(config: AppConfig | null) {
  const saved = config?.filter_appearance || {};
  const theme = FILTER_THEMES_DEFAULT.find(t => t.id === config?.filter_theme_id)?.id
    ?? FILTER_THEMES_DEFAULT.find(t => t.id === saved.theme)?.id ?? 'obsidian_gold';
  const rawPreset = config?.filter_preset_id;
  const preset = rawPreset === 'endgame_mf5e' ? 'endgame_mf_5e'
    : rawPreset === 'uber_divine10e' ? 'uber_divine_10e'
    : FILTER_PRESETS_DEFAULT.find(p => p.id === rawPreset)?.id ?? 'speed_farm';
  const appearance = defaults(theme);
  appearance.strategy = readStrategy(saved.strategy);
  const voice = [config?.filter_voice_pack, saved.voice_pack_id]
    .find(id => isVoicePack(id) || id === 'none' || id === 'builtin');
  if (voice) appearance.voice_pack_id = voice;
  if (!saved.theme || saved.theme === theme) {
    if (['compact', 'standard', 'comfort_large', 'elder_xl'].includes(saved.box_size_preset)) {
      appearance.box_size_preset = saved.box_size_preset;
    }
    if (['all', 'mid_high', 'jackpot_only', 'none'].includes(saved.icon_strategy)) {
      appearance.icon_strategy = saved.icon_strategy;
    }
    for (const field of ['font_size_offset', 'font_size_min_floor', 'jackpot_boost', 'sound_volume'] as const) {
      if (Number.isInteger(saved[field])) appearance[field] = saved[field];
    }
    if (typeof saved.compat_price_patch === 'boolean') appearance.compat_price_patch = saved.compat_price_patch;
    for (const key in appearance.tiers) {
      appearance.tiers[key] = { ...appearance.tiers[key], ...saved.tiers?.[key] };
      const tier = appearance.tiers[key];
      if (typeof tier.sound_choice !== 'string' || !tier.sound_choice) tier.sound_choice = 'auto';
      if (!tier.sound_pack || !isVoicePack(tier.sound_pack)) tier.sound_pack = '';
    }
    appearance.sound_volume = Math.max(0, Math.min(300, appearance.sound_volume));
    appearance.pinned = Array.isArray(saved.pinned) ? saved.pinned : pinEdits(defaults(theme), appearance).pinned;
  }
  return { preset, appearance };
}

export function useFilterAppearance(config: AppConfig | null) {
  const [{ preset, appearance }, setState] = useState(() => readSaved(config));
  // Another editor (e.g. onboarding) can save while this one is mounted.
  // Unrelated config updates should not wipe edits that are still in progress.
  const revision = config && JSON.stringify([config.filter_preset_id, config.filter_theme_id,
    config.filter_voice_pack, config.filter_appearance]);
  const loaded = useRef(revision);
  useEffect(() => {
    if (config && revision !== loaded.current) {
      loaded.current = revision;
      setState(readSaved(config));
    }
  }, [config, revision]);
  const updateAppearance = (patch: Partial<FilterAppearanceConfig>) =>
    setState(prev => ({ ...prev, appearance: pinEdits(prev.appearance, { ...prev.appearance, ...patch }) }));
  return {
    preset, appearance, updateAppearance,
    setPreset: (next: FilterPresetId) => setState(prev => ({ ...prev, preset: next })),
    applyThemeReset: (theme: FilterThemeId) => setState(prev => ({
      ...prev, appearance: switchTheme(prev.appearance, defaults(theme)),
    })),
    resetAppearance: () => setState(prev => ({ ...prev, appearance: {
      ...defaults(prev.appearance.theme), strategy: prev.appearance.strategy,
    } })),
    savedConfig: {
      filter_preset_id: preset, filter_theme_id: appearance.theme,
      filter_voice_pack: appearance.voice_pack_id, filter_appearance: appearance,
    },
  };
}
