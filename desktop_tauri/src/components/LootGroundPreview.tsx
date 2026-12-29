import { MinimapShapeGlyph, POE_EFFECT_HEX } from './Icons';
import { rgbaToCss } from './UiKit';
import type { BoxSizePreset, IconStrategy, TierAppearance } from '../types/ipc';

const SAMPLE_DROPS: Array<{ tierKey: string; label: string; isJackpot: boolean; isLow: boolean }> = [
  { tierKey: 't0_mirror_divine', label: '神圣石 · Divine Orb', isJackpot: true, isLow: false },
  { tierKey: 't1_high_div', label: '消减预兆 · Omen of Whittling', isJackpot: true, isLow: false },
  { tierKey: 't2_chaos', label: '混沌石 ×3 · Chaos Orb', isJackpot: false, isLow: false },
  { tierKey: 't3_exalt', label: '崇高石 · Exalted Orb', isJackpot: false, isLow: false },
  { tierKey: 'unique', label: '猎首 · 重革腰带', isJackpot: false, isLow: false },
  { tierKey: 'exceptional_craft', label: '双弦弓 (iLvl 82 · 卓越底材)', isJackpot: false, isLow: false },
  { tierKey: 'maps_tablets', label: '引路石 (16 阶) · 裂隙先驱碑牌', isJackpot: false, isLow: false },
  { tierKey: 'low_misc', label: '点金石 · 常规通货', isJackpot: false, isLow: true },
];

function calcEffectivePoEFontSize(
  baseSize: number,
  boxPreset: BoxSizePreset,
  offset: number,
  isJackpot: boolean,
  jackpotBoost: number,
  floor: number,
): number {
  const delta =
    boxPreset === 'compact' ? -4 : boxPreset === 'comfort_large' ? 4 : boxPreset === 'elder_xl' ? 10 : 0;
  return Math.min(
    45,
    Math.max(boxPreset === 'elder_xl' ? 42 : 18, floor, baseSize + delta + offset + (isJackpot ? jackpotBoost : 0)),
  );
}

function calcDisplayFontPx(effectiveSize: number): number {
  // Map PoE2 18..45 scale cleanly to desktop preview 11..22px
  return Math.round(9 + ((effectiveSize - 18) / 27) * 13);
}

export function LootGroundPreview({
  tiers,
  boxSize,
  iconStrategy,
  fontOffset = 0,
  jackpotBoost = 0,
  fontFloor = 24,
  selectedTierKey,
  onSelectTier,
  compact = false,
}: {
  tiers: Record<string, TierAppearance>;
  boxSize: BoxSizePreset;
  iconStrategy: IconStrategy;
  fontOffset?: number;
  jackpotBoost?: number;
  fontFloor?: number;
  selectedTierKey?: string;
  onSelectTier?: (tierKey: string) => void;
  compact?: boolean;
}) {
  const items = compact ? SAMPLE_DROPS.slice(0, 6) : SAMPLE_DROPS;

  return (
    <div class="loot-ground-canvas">
      {items.map((drop) => {
        const spec = tiers[drop.tierKey];
        if (!spec) return null;
        const showIcon =
          spec.icon_enabled &&
          (iconStrategy === 'all' ||
            (iconStrategy === 'mid_high' && !drop.isLow) ||
            (iconStrategy === 'jackpot_only' && drop.isJackpot));
        const showBeam = spec.beam_mode === 'permanent' || spec.beam_mode === 'temp';
        const beamHex = POE_EFFECT_HEX[spec.beam_color] || '#e6b86a';
        const effectiveSize = calcEffectivePoEFontSize(spec.font_size, boxSize, fontOffset, drop.isJackpot, jackpotBoost, fontFloor);
        const fontPx = calcDisplayFontPx(effectiveSize);
        const padV = Math.max(2, Math.round((effectiveSize - 18) / 6) + 2);
        const padH = Math.max(8, Math.round((effectiveSize - 18) / 2.2) + 8);
        const isSelected = selectedTierKey === drop.tierKey;

        return (
          <div
            key={drop.tierKey}
            class="loot-plate"
            onClick={() => onSelectTier?.(drop.tierKey)}
            style={{
              color: rgbaToCss(spec.text_color),
              borderColor: rgbaToCss(spec.border_color),
              backgroundColor: rgbaToCss(spec.bg_color),
              fontSize: `${fontPx}px`,
              padding: `${padV}px ${padH}px`,
              cursor: onSelectTier ? 'pointer' : 'default',
              outline: isSelected ? '2px solid #f4d392' : 'none',
              outlineOffset: '3px',
            }}
            title={`点击选中编辑档位：${drop.tierKey}（掉落框 SetFontSize ${effectiveSize}）`}
          >
            {showBeam && (
              <span
                class="loot-beam"
                style={{
                  background: `linear-gradient(180deg, transparent, ${beamHex})`,
                  opacity: spec.beam_mode === 'permanent' ? 0.85 : 0.42,
                }}
              />
            )}
            {showIcon && (
              <MinimapShapeGlyph
                shape={spec.icon_shape}
                color={spec.icon_color}
                size={spec.icon_size === 0 ? 16 : spec.icon_size === 1 ? 13 : 11}
              />
            )}
            <span>{drop.label}</span>
            <span
              class="tabular"
              style={{
                fontSize: '10px',
                opacity: 0.72,
                marginLeft: 4,
                padding: '0 4px',
                borderRadius: 4,
                background: 'rgba(0,0,0,0.32)',
              }}
            >
              {effectiveSize}号
            </span>
          </div>
        );
      })}
    </div>
  );
}
