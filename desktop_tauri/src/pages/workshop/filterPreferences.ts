import type { FilterAppearanceConfig as Appearance, FilterStrategy } from '../../types/ipc';

const iconFields = ['icon_color', 'icon_shape', 'icon_size', 'icon_enabled'] as const;

export function readStrategy(saved?: Partial<FilterStrategy>): FilterStrategy {
  const names = (list?: string[]) => Array.isArray(list)
    ? [...new Set(list.filter(s => typeof s === 'string').map(s => s.trim()).filter(Boolean))] : [];
  return {
    focus: saved?.focus === 'sailing' || saved?.focus === 'expedition' ? saved.focus : '',
    locked_bases: names(saved?.locked_bases),
    hidden_bases: names(saved?.hidden_bases),
    strict_hide_unknown: saved?.strict_hide_unknown === true,
  };
}

// Keep an explicit edit pinned even when it happens to be the default of an
// intermediate theme. An array also replaces old pins on a deep-merge save.
export function pinEdits(before: Appearance, after: Appearance) {
  const pins = new Set(after.pinned || []);
  if (before.voice_pack_id !== after.voice_pack_id) pins.add('pack');
  if (before.sound_volume !== after.sound_volume) pins.add('volume');
  for (const [key, tier] of Object.entries(after.tiers)) {
    const old = before.tiers[key];
    if (iconFields.some(f => tier[f] !== old[f])) pins.add(`icon:${key}`);
    if (tier.builtin_sound_id !== old.builtin_sound_id) pins.add(`builtin:${key}`);
  }
  return { ...after, pinned: [...pins] };
}

/** `next` is a fresh set of theme defaults, never the saved configuration. */
export function switchTheme(current: Appearance, next: Appearance): Appearance {
  const pins = current.pinned || [];
  next.pinned = [...pins];
  next.strategy = readStrategy(current.strategy);
  next.compat_price_patch = current.compat_price_patch;
  next.icon_strategy = current.icon_strategy;
  if (pins.includes('volume')) next.sound_volume = current.sound_volume;
  const hasCue = Object.values(current.tiers).some(t => t.sound_choice?.startsWith('poe2lab_') || t.sound_pack);
  if (pins.includes('pack') || hasCue) next.voice_pack_id = current.voice_pack_id;
  for (const [key, tier] of Object.entries(next.tiers)) {
    const prev = current.tiers[key];
    if (pins.includes(`icon:${key}`)) {
      tier.icon_color = prev.icon_color;
      tier.icon_shape = prev.icon_shape;
      tier.icon_size = prev.icon_size;
      tier.icon_enabled = prev.icon_enabled;
    }
    tier.sound_choice = prev.sound_choice || 'auto';
    tier.sound_pack = prev.sound_pack || '';
    if (pins.includes(`builtin:${key}`) || tier.sound_choice === 'builtin') {
      tier.builtin_sound_id = prev.builtin_sound_id;
    }
  }
  return next;
}
