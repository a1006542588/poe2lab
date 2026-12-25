import colors from '../../../crates/poe2lab_engines/src/affix_colors.json' with { type: 'json' };
import { tierColor } from '../../overlays/modTints.ts';
import type { AffixFamilySummary, AffixTierRow } from '../../types/ipc';

const sourceNames = {
  prefix: '前缀', suffix: '后缀', crafted: '工艺', fractured: '破裂',
  desecrated: '亵渎', corrupted: '腐化', rune: '符文/增幅',
};

export const affixLegend = (Object.keys(sourceNames) as Array<keyof typeof sourceNames>)
  .map(key => ({ label: sourceNames[key], color: colors[key] }));

export const tierLegend = [1, 2, 3, 4, 5].map(tier => ({
  label: tier === 5 ? 'T5+' : `T${tier}`, color: tierColor(tier),
}));

// Filtering changes the visible rows, not their ranks. Preserve gaps and ties.
export function tierSummary(rows: ReadonlyArray<Pick<AffixTierRow, 'tier_rank'>>) {
  const ranks = new Set(rows.map(row => row.tier_rank));
  const known = [...ranks].filter(rank => tierColor(rank)).sort((a, b) => a - b);
  if (!known.length) return '未标阶级';
  const ranges: string[] = [];
  for (let i = 0; i < known.length; i++) {
    const first = known[i];
    while (known[i + 1] === known[i] + 1) i++;
    ranges.push(first === known[i] ? `T${first}` : `T${first}–T${known[i]}`);
  }
  if (ranks.size > known.length) ranges.push('未标阶级');
  return ranges.join('、');
}

export function familyKey(family: Pick<AffixFamilySummary, 'family_id' | 'source'>) {
  return `${family.source}:${family.family_id}`;
}

// Keep the same order as configure_csd; a legacy default must not undo a user's opt-out.
export function gearTintEnabled(options: Record<string, any>) {
  return options.include_gear_t1_t3 ?? options.enable_gear_t1_t3
    ?? options.csd_config?.enable_gear_t1_t3 ?? options.include_affix_tiers ?? true;
}

// Preview the three movement speed bands, not a guessed modifier tier.
export function rollColors(palette: string) {
  switch (palette) {
    case 'aurora': return ['#76FFC8', '#58BFFF', '#BCA4FF'];
    case 'sunset': return ['#FFD254', '#FF9070', '#E7AAFF'];
    case 'contrast': return ['#FFFF50', '#50DCFF', '#F5F5F5'];
    default: return ['#FFD068', '#DBA1FF', '#55DECF'];
  }
}

export function familyTint({ source, affix_type: type }: Pick<AffixFamilySummary, 'source' | 'affix_type'>) {
  const side = type === 'prefix' || type === 'suffix' ? sourceNames[type] : '';
  if (type === 'corrupted') return { label: '腐化', color: colors.corrupted };
  if (source === 'desecrated' || type === 'desecrated') return { label: `亵渎${side}`, color: colors.desecrated };
  if (type === 'augment') return { label: '增幅器', color: colors.rune };
  if (type === 'bonded') return { label: '绑定词缀', color: colors.rune };
  if (source === 'rune') return { label: '符文', color: colors.rune };
  if (source === 'essence') return { label: `精华${side}`, color: '#FFB58C' };
  if (type === 'prefix' || type === 'suffix') return { label: side, color: colors[type] };
  return { label: '其他词缀', color: undefined };
}
