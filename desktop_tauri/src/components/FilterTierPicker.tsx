import { OFFICIAL_EFFECT_COLORS, OFFICIAL_ICON_SHAPES } from '../api/tauri';
import type { FilterAppearanceConfig, TierAppearance } from '../types/ipc';
import { FilterSoundPicker } from './FilterSoundPicker';
import { MinimapShapeGlyph } from './Icons';
import { ToggleSwitch } from './UiKit';

const TIER_NAMES: Record<string, string> = {
  t0_mirror_divine: 'T0 · 魔镜 / 神圣石', t1_high_div: 'T1 · 高价预兆 / 顶级通货',
  t2_chaos: 'T2 · 混沌石 / 常规高值', t3_exalt: 'T3 · 崇高石 / 中阶通货',
  unique: '暗金传奇装备', exceptional_craft: '卓越做装底材',
  maps_tablets: '引路石 / 先驱碑牌', low_misc: '常规低阶 / 杂项',
};

const ICON_LABELS: Record<string, string> = {
  Circle: '圆形', Diamond: '菱形', Hexagon: '六边形', Square: '方形', Star: '星形',
  Triangle: '三角形', Cross: '十字', Moon: '月亮', Raindrop: '水滴', Kite: '风筝',
  Pentagon: '五边形', UpsideDownHouse: '倒屋形',
  Red: '红色', Green: '绿色', Blue: '蓝色', Brown: '棕色', White: '白色', Yellow: '黄色',
  Cyan: '青色', Grey: '灰色', Orange: '橙色', Pink: '粉色', Purple: '紫色',
};

export function FilterTierPicker({ appearance, updateAppearance, tierKey, onSelectTier }: {
  appearance: FilterAppearanceConfig;
  updateAppearance: (patch: Partial<FilterAppearanceConfig>) => void;
  tierKey: string;
  onSelectTier: (key: string) => void;
}) {
  const { tiers, icon_strategy, voice_pack_id, sound_volume } = appearance;
  const tier = tiers[tierKey];
  const updateTier = (patch: Partial<TierAppearance>) =>
    updateAppearance({ tiers: { ...tiers, [tierKey]: { ...tier, ...patch } } });
  const showIcon = icon_strategy === 'all' || (icon_strategy === 'mid_high' && tierKey !== 'low_misc')
    || (icon_strategy === 'jackpot_only' && ['t0_mirror_divine', 't1_high_div'].includes(tierKey));

  return (
    <div class="field" style={{ gap: 10, minWidth: 0 }}>
      <label class="field-label">编辑掉落档位
        <select class="select" style={{ width: '65%' }} value={tierKey}
          onChange={e => onSelectTier(e.currentTarget.value)}>
          {Object.entries(TIER_NAMES).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
        </select>
      </label>
      <ToggleSwitch checked={tier.icon_enabled} onChange={icon_enabled => updateTier({ icon_enabled })}
        label="当前档位的小地图图标"
        hint={tier.icon_enabled && !showIcon ? '全局图标策略已隐藏此档。设置会保留，切换策略即可显示。' : undefined} />
      {tier.icon_enabled && (
        <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
          <MinimapShapeGlyph shape={tier.icon_shape} color={tier.icon_color} size={[20, 16, 12][tier.icon_size]} />
          <select class="select" aria-label="图标形状" style={{ minWidth: 0, flex: 1.5 }} value={tier.icon_shape}
            onChange={e => updateTier({ icon_shape: e.currentTarget.value })}>
            {OFFICIAL_ICON_SHAPES.map(shape => <option key={shape} value={shape}>{ICON_LABELS[shape] || shape}</option>)}
          </select>
          <select class="select" aria-label="图标颜色" style={{ minWidth: 0, flex: 1 }} value={tier.icon_color}
            onChange={e => updateTier({ icon_color: e.currentTarget.value })}>
            {OFFICIAL_EFFECT_COLORS.map(color => <option key={color} value={color}>{ICON_LABELS[color] || color}</option>)}
          </select>
          <select class="select" aria-label="图标尺寸" style={{ width: 66 }} value={String(tier.icon_size)}
            onChange={e => updateTier({ icon_size: Number(e.currentTarget.value) })}>
            {['大', '中', '小'].map((size, i) => <option key={i} value={i}>{size}</option>)}
          </select>
        </div>
      )}
      <FilterSoundPicker pack={voice_pack_id} volume={sound_volume}
        onPack={id => updateAppearance({ voice_pack_id: id })} onVolume={sound_volume => updateAppearance({ sound_volume })}
        tierKey={tierKey} tier={tier} onTier={updateTier} />
    </div>
  );
}
