import colors from '../../crates/poe2lab_engines/src/affix_colors.json' with { type: 'json' };
import tiers from '../../crates/poe2lab_engines/src/affix_tiers.json' with { type: 'json' };

export function tierColor(tier?: number | null): string | undefined {
  if (tier == null || !Number.isSafeInteger(tier) || tier < 1) return undefined;
  switch (tier) {
    case 1: return tiers.t1;
    case 2: return tiers.t2;
    case 3: return tiers.t3;
    case 4: return tiers.t4;
    default: return tiers.lower;
  }
}

// Only use evidence on this line: a corrupted item can still have ordinary prefixes.
// The display override must never replace the original Trade2 kind or stat ID.
export function modSource(kind: string, displaySource?: string | null) {
  return displaySource === 'corrupted' ? 'corrupted' : kind;
}

export function modSection(kind: string, affix?: string | null, displaySource?: string | null): ModSection {
  const source = modSource(kind, displaySource);
  switch (source) {
    case 'explicit': return affix === 'prefix' || affix === 'suffix' ? affix : 'other';
    case 'augment': return 'rune';
    case 'implicit': case 'enchant': case 'rune': case 'crafted': case 'fractured':
    case 'desecrated': case 'corrupted': case 'pseudo': return source;
    default: return 'other';
  }
}

export const MOD_TINTS = {
  prefix: { '--mod-tint': colors.prefix },
  suffix: { '--mod-tint': colors.suffix },
  crafted: { '--mod-tint': colors.crafted },
  fractured: { '--mod-tint': colors.fractured },
  desecrated: { '--mod-tint': colors.desecrated },
  corrupted: { '--mod-tint': colors.corrupted },
  rune: { '--mod-tint': colors.rune },
  implicit: { '--mod-tint': 'var(--mod-implicit)' },
  enchant: { '--mod-tint': 'var(--mod-enchant)' },
  pseudo: undefined,
  other: undefined,
};
export type ModSection = keyof typeof MOD_TINTS;
