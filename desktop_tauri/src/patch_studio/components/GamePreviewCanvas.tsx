import { useState } from 'preact/hooks';
import { affixLegend, rollColors } from '../../pages/workshop/affixColors';
import { amountText, ICON_BASES, iconQuotes, itemAmount } from '../../pages/workshop/iconPricing';
import {
  GROUPS,
  ITEMS,
  previewStyle,
  selection,
  styleOf,
  type Group,
  type Overrides,
  type Position,
} from '../../pages/workshop/itemIconOptions';
import { AO_OPTIONS, ENV_OPTIONS } from '../../pages/workshop/vfxPreferences';
import { fontScaleEnabled } from '../../pages/workshop/patchBundleOptions';
import { FIVE_PRICE_TIERS, SAILING_RUNE_SAMPLES, SAILING_SAMPLES } from '../catalog';
import type { CustomAffixRule, PatchModuleSpec, PatchStudioAdapter } from '../types';

export function formatPreviewPriceTag(
  name: string,
  exVal: number,
  isDivine: boolean,
  d2e: number,
  d2c: number,
  pcc: Record<string, any>,
): string {
  const enableC = pcc.enable_c ?? true;
  const enableE = pcc.enable_e ?? true;
  const lblD = String(pcc.label_d || 'D');
  const lblC = String(pcc.label_c || 'C');
  const lblE = String(pcc.label_e || 'E');
  const style = String(pcc.style || 'equals_suffix');
  const divShow = String(pcc.divine_show_in || 'auto');

  let priceStr = '';
  if (isDivine) {
    const unit = divShow === 'auto' ? (enableE ? 'e' : enableC ? 'c' : 'd') : divShow;
    if (unit === 'd') priceStr = `1${lblD}`;
    else if (unit === 'c') priceStr = `${amountText(d2c)}${lblC}`;
    else priceStr = `${amountText(d2e)}${lblE}`;
  } else {
    priceStr = itemAmount(exVal, d2e, d2c, pcc);
    if (!priceStr) return name;
  }

  if (pcc.marker === 'star' || (pcc.marker === 'tier' && d2e > 0 && exVal / d2e >= 10)) {
    priceStr = `★${priceStr}`;
  } else if (pcc.marker === 'diamond' || (pcc.marker === 'tier' && d2e > 0 && exVal / d2e >= 1)) {
    priceStr = `◆${priceStr}`;
  }

  if (style === 'prefix') return `[${priceStr}] ${name}`;
  if (style === 'suffix') return `${name} [${priceStr}]`;
  if (style === 'markup' && !/[\[\]|]/.test(name)) return `[${priceStr}|${name}]`;
  return `${name}=${priceStr}`;
}

interface GamePreviewCanvasProps {
  module: PatchModuleSpec;
  adapter: PatchStudioAdapter;
  bundle: Record<string, any>;
  pcc: Record<string, any>;
  enablePrices: boolean;
  uniquePricesOn: boolean;
  uniquePriceCustom: boolean;
  upcc: Record<string, any>;
  activeIconGroup: Group;
  activeIconId: string;
  onSelectIconGroup: (g: Group) => void;
  onSelectIconId: (id: string) => void;
}

export function GamePreviewCanvas({
  module,
  adapter,
  bundle,
  pcc,
  enablePrices,
  uniquePricesOn,
  uniquePriceCustom,
  upcc,
  activeIconGroup,
  activeIconId,
  onSelectIconGroup,
  onSelectIconId,
}: GamePreviewCanvasProps) {
  const [tooltipMode, setTooltipMode] = useState<'gear' | 'waystone' | 'tablet'>(() =>
    module.id === 'atlas_tablet_pricing'
      ? 'tablet'
      : module.category === 'alerts'
      ? 'waystone'
      : 'gear',
  );
  const [showAlt, setShowAlt] = useState(module.id === 'affix_alt_source');

  const ppo = adapter.state.ppo || {};
  const palette = ppo.price_palette || {};
  const d2e = adapter.d2e || (adapter.realm === 'cn' ? 500 : 300);
  const d2c = adapter.d2c || (adapter.realm === 'cn' ? 20 : 18);
  const tierColor = (key: string, fb: string) => {
    if (ppo.price_colors === false) return '#F3F4F8';
    return palette[key] && palette[key] !== 'auto' ? palette[key] : fb;
  };

  /* ========== 1. GROUND DROP PRICE PREVIEW ========== */
  if (module.previewKind === 'ground_price') {
    const enableZh = adapter.realm === 'global' && Boolean(ppo.include_global_zh ?? ppo.apply_zh_translation);
    const keepEn = enableZh && Boolean(ppo.preserve_base_names);
    const sampleRows = [
      { key: 'top_divine', cn: '猎首', en: 'Headhunter', ex: d2e * 128, isDiv: false, isUnique: true },
      { key: 'low', cn: '漫游之履（低价传奇示例）', en: 'Wanderlust', ex: 8, isDiv: false, isUnique: true },
      { key: 'divine', cn: '神圣石', en: 'Divine Orb', ex: d2e, isDiv: true, isUnique: false },
      { key: 'divine', cn: '光明预兆', en: 'Omen of Light', ex: d2e * 5.2, isDiv: false, isUnique: false },
      { key: 'high_chaos', cn: '完美工匠石', en: "Perfect Jeweller's Orb", ex: d2e * 0.45, isDiv: false, isUnique: false },
      { key: 'chaos', cn: '剥离石', en: 'Orb of Annulment', ex: (d2e / d2c) * 6, isDiv: false, isUnique: false },
    ];

    return (
      <div class="ps-preview-stage">
        <div class="ps-preview-bar">
          <strong style={{ color: 'var(--ps-gold-bright)' }}>
            🎮 游戏内地面掉落名牌实时仿真（{adapter.realm === 'cn' ? '腾讯国服行情' : '国际服行情'}）
          </strong>
          <span>
            {enablePrices || uniquePricesOn
              ? `1神=${amountText(d2e)}崇 · 1混=${amountText(d2e / d2c)}崇${uniquePricesOn && uniquePriceCustom ? ` · 传奇独立门槛≥${upcc.min_exalted ?? 0}E` : ''}`
              : '地面改名标价已关闭（国服零改名纯净查价模式）'}
          </span>
        </div>

        <div class="ps-ground-grid">
          {sampleRows.map((row) => {
            const baseName =
              adapter.realm === 'global' && !enableZh
                ? row.en
                : keepEn
                ? `${row.cn} (${row.en})`
                : row.cn;
            const showRowPrice = row.isUnique ? uniquePricesOn : enablePrices;
            const rowPcc = row.isUnique && uniquePriceCustom ? upcc : pcc;
            const text = showRowPrice
              ? formatPreviewPriceTag(baseName, row.ex, row.isDiv, d2e, d2c, rowPcc)
              : baseName;
            const tagged = text !== baseName;
            const fb = FIVE_PRICE_TIERS.find((t) => t.key === row.key)?.fallback || '#E6B86A';
            const uColor = String(upcc.price_color || 'auto');
            const col = !tagged
              ? row.isUnique ? '#FF9F43' : '#E6D6B8'
              : row.isUnique && uniquePriceCustom && /^#[0-9A-Fa-f]{6}$/.test(uColor)
              ? uColor
              : row.isUnique && uniquePriceCustom && uColor === 'plain'
              ? '#FF9F43'
              : tierColor(row.key, fb);
            return (
              <div
                key={row.en}
                class="ps-ground-plate"
                style={{
                  color: col,
                  borderColor: `${col}88`,
                  background:
                    row.key === 'top_divine' && showRowPrice
                      ? 'rgba(42, 12, 14, 0.94)'
                      : 'rgba(11, 10, 14, 0.92)',
                }}
              >
                {text}
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  /* ========== 2. AUTHENTIC POE2 ITEM TOOLTIP PREVIEW ========== */
  if (module.previewKind === 'item_tooltip') {
    const csdMode = bundle.csd_mode || 'color_and_tag';
    const csdPalette = bundle.csd_palette || 'native';
    const gearScheme = bundle.gear_color_scheme === 'category' ? 'category' : 'tier';
    const [colTop, colMid, colLow] = rollColors(csdPalette);
    const gearTint = Boolean(bundle.include_gear_t1_t3);
    const altOn = Boolean(bundle.include_alt_colors) && (showAlt || module.id === 'affix_alt_source');
    const customRules: CustomAffixRule[] = Array.isArray(bundle.custom_affix_rules) ? bundle.custom_affix_rules : [];
    const customPreview = customRules.slice(0, 2);

    const renderModLine = (
      before: string,
      num: string,
      after: string,
      tierCol: string | null,
      catCol: string,
      badge: string,
      altTag?: { label: string; color: string },
      nativeBaseColor = '#95B5FF',
    ) => {
      const activeCol = gearScheme === 'category' ? catCol : tierCol;
      const showBadge = gearTint && gearScheme === 'tier' && csdMode === 'color_and_tag' && Boolean(badge) && Boolean(activeCol);
      // Only explicit `line_only` overwrites PoE2's native mod line colour (blue explicit /
      // gold Fractured 破溃). `value_only` and `color_and_tag` keep native text colour intact!
      const lineCol = !gearTint || !activeCol ? nativeBaseColor : csdMode === 'line_only' ? activeCol : nativeBaseColor;
      const numCol = !gearTint || !activeCol ? nativeBaseColor : activeCol;
      return (
        <div class="ps-tooltip-mod" style={{ color: lineCol }}>
          {altOn && altTag && (
            <span class="ps-alt-tag" style={{ color: altTag.color }}>
              {altTag.label}
            </span>
          )}
          {showBadge && (
            <span style={{ color: activeCol!, fontWeight: 700 }}>{badge}</span>
          )}
          <span>
            {before}
            <strong style={{ color: numCol }}>{num}</strong>
            {after}
          </span>
        </div>
      );
    };

    const effectiveMode =
      module.id === 'atlas_tablet_pricing' ? 'tablet' : tooltipMode;

    return (
      <div class="ps-preview-stage">
        <div class="ps-preview-bar">
          <strong style={{ color: 'var(--ps-gold-bright)' }}>
            🎮 游戏内悬浮装备卡 / 词缀染色仿真
            {effectiveMode === 'gear' && (
              <span style={{ marginLeft: 8, fontSize: 11, color: gearTint ? '#7dd3fc' : 'var(--ps-text-3)', fontWeight: 600 }}>
                {!gearTint ? '（词缀染色已关闭）' : gearScheme === 'category' ? '（当前：分类染色）' : '（当前：T级染色）'}
              </span>
            )}
          </strong>
          <div class="ps-toolbar-group">
            <div class="ps-seg">
              <button
                type="button"
                class={`ps-seg-btn ${effectiveMode === 'gear' ? 'active' : ''}`}
                onClick={() => setTooltipMode('gear')}
              >
                稀有装备
              </button>
              <button
                type="button"
                class={`ps-seg-btn ${effectiveMode === 'waystone' ? 'active' : ''}`}
                onClick={() => setTooltipMode('waystone')}
              >
                异界引路石
              </button>
              <button
                type="button"
                class={`ps-seg-btn ${effectiveMode === 'tablet' ? 'active' : ''}`}
                onClick={() => setTooltipMode('tablet')}
              >
                先驱碑牌
              </button>
            </div>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, cursor: 'pointer', fontSize: 11.5 }}>
              <input
                type="checkbox"
                checked={showAlt || module.id === 'affix_alt_source'}
                onChange={(e) => setShowAlt(e.currentTarget.checked)}
              />
              <span>模拟按住 Alt</span>
            </label>
          </div>
        </div>

        {effectiveMode === 'gear' && (
          <div class="ps-tooltip-card">
            <div class="ps-tooltip-hdr">
              风暴之翼 · 双子之弓
              <div style={{ fontSize: 11, fontWeight: 500, opacity: 0.8 }}>物品等级：82 · 品质 +20%</div>
            </div>
            <div class="ps-tooltip-body">
              {renderModLine('破溃锁词 · ', '+185', ' 生命上限', colMid, '#FF8F9B', '[高生命] ', affixLegend[3], '#D2B37A')}
              {renderModLine('移动速度提高 ', '35%', '', colTop, '#9BEDC0', '[顶移速] ', affixLegend[0])}
              {renderModLine('物理伤害提高 ', '176%', '', colTop, '#FF9F55', '[顶物伤] ', affixLegend[0])}
              {renderModLine('所有投射物技能等级 ', '+4', '', colTop, '#DB9DFF', '[高投射级] ', affixLegend[1])}
              {renderModLine('攻击速度提高 ', '15%', '', colLow, '#9BEDC0', '[优攻速] ', affixLegend[1])}
              {renderModLine('火焰抗性 ', '+14%', '（低档示例）', null, '#FF8A62', '', affixLegend[1])}
              {renderModLine('冰霜抗性 ', '+18%', '（低档示例）', null, '#75DFFF', '', affixLegend[1])}
              {customPreview.map((r, i) => {
                const c = r.color_hex || '#E6B86A';
                const badge = csdMode === 'color_and_tag' ? r.badge || '' : '';
                return (
                  <div key={i} class="ps-tooltip-mod" style={{ color: c, fontWeight: 700 }}>
                    {altOn && (
                      <span class="ps-alt-tag" style={{ color: '#FBBF24' }}>
                        自定规则
                      </span>
                    )}
                    <span>
                      {badge}
                      {r.label || r.keyword}
                      {r.min_val ? ` (≥${r.min_val})` : ''}
                    </span>
                  </div>
                );
              })}
              {altOn && (
                <>
                  <div class="ps-tooltip-sep" />
                  <div style={{ display: 'flex', gap: 6, justifyContent: 'center', flexWrap: 'wrap', fontSize: 10.5 }}>
                    {affixLegend.map((a) => (
                      <span key={a.label} style={{ color: a.color, fontWeight: 700 }}>
                        ■ {a.label}
                      </span>
                    ))}
                  </div>
                </>
              )}
            </div>
          </div>
        )}

        {effectiveMode === 'waystone' && (
          <div class="ps-tooltip-card">
            <div class="ps-tooltip-hdr">
              残酷深渊 · 引路石 (15 阶)
              <div style={{ fontSize: 11, fontWeight: 500, opacity: 0.8 }}>怪物群规模 +26% · 物品稀有度 +88%</div>
            </div>
            <div class="ps-tooltip-body">
              <div
                class="ps-tooltip-mod"
                style={{
                  color: bundle.enable_map_hazards ? '#FF5E6C' : '#95B5FF',
                  fontWeight: bundle.enable_map_hazards ? 700 : 500,
                }}
              >
                {bundle.enable_map_hazards ? '☠ 致命 · ' : ''}
                玩家无法回复生命、魔力和能量护盾
              </div>
              <div
                class="ps-tooltip-mod"
                style={{
                  color: bundle.enable_negative_red_alerts ? '#FF7A85' : '#95B5FF',
                  fontWeight: bundle.enable_negative_red_alerts ? 700 : 500,
                }}
              >
                {bundle.enable_negative_red_alerts ? '☠ 负面 · ' : ''}
                玩家最大元素抗性 -12%
              </div>
              <div
                class="ps-tooltip-mod"
                style={{
                  color: bundle.enable_sanctum_expedition_chest_monster ? '#FBBF24' : '#95B5FF',
                  fontWeight: bundle.enable_sanctum_expedition_chest_monster ? 700 : 500,
                }}
              >
                {bundle.enable_sanctum_expedition_chest_monster ? '⚠ 终局危险 · ' : ''}
                怪物对闪电伤害免疫（先祖遗迹）
              </div>
              <div
                class="ps-tooltip-mod"
                style={{
                  color: bundle.enable_reward_alerts ? '#4ADE80' : '#95B5FF',
                  fontWeight: bundle.enable_reward_alerts ? 700 : 500,
                }}
              >
                {bundle.enable_reward_alerts ? '★ 收益 · ' : ''}
                地图内稀有怪物数量提高 38%
              </div>
              <div
                class="ps-tooltip-mod"
                style={{
                  color: bundle.enable_foretold_bounty_alerts ? '#F4D392' : '#95B5FF',
                  fontWeight: bundle.enable_foretold_bounty_alerts ? 700 : 500,
                }}
              >
                {bundle.enable_foretold_bounty_alerts ? '★ 预言悬赏 · ' : ''}
                区域包含 1 个额外传奇保险箱
              </div>
            </div>
          </div>
        )}

        {effectiveMode === 'tablet' && (
          <div class="ps-tooltip-card">
            <div class="ps-tooltip-hdr">
              传奇敕令 · 先祖秘藏石板
              <div style={{ fontSize: 11, fontWeight: 500, opacity: 0.8 }}>剩余次数：10 · 8 类碑牌独立隔离定价</div>
            </div>
            <div class="ps-tooltip-body">
              <div class="ps-tooltip-mod" style={{ color: bundle.apply_tablet_isolation ? '#FBBF24' : '#95B5FF', fontWeight: 700 }}>
                地图内符文怪物掉落先祖秘藏日志数量提高 22%
                {bundle.apply_tablet_isolation && <span style={{ color: '#FFE15A' }}> [T0日志 · 1.4D]</span>}
              </div>
              <div class="ps-tooltip-mod" style={{ color: bundle.apply_tablet_isolation ? '#C084FC' : '#95B5FF', fontWeight: 600 }}>
                地图内稀有怪物数量提高 31%
                {bundle.apply_tablet_isolation && <span style={{ color: '#E9D5FF' }}> [T1稀有怪 · 45E]</span>}
              </div>
              <div class="ps-tooltip-mod" style={{ color: bundle.apply_tablet_isolation ? '#38BDF8' : '#95B5FF' }}>
                地图内经验值获取提高 18%
                {bundle.apply_tablet_isolation && <span style={{ color: '#7DD3FC' }}> [T2溢价 · 18E]</span>}
              </div>
            </div>
          </div>
        )}
      </div>
    );
  }

  /* ========== 3. PO2 STASH INVENTORY ICON GRID PREVIEW ========== */
  if (module.previewKind === 'stash_icons') {
    const selected = selection(ppo);
    const position: Position = ppo.icon_label_position === 'corner' ? 'corner' : 'top';
    const overrides = (ppo.icon_overrides || {}) as Overrides;
    const showPrice = ppo.icon_show_price !== false;
    const quotes = adapter.market
      ? iconQuotes(
          (adapter.market.items || []).filter(
            (q) => q.suppressed || q.price_source === 'custom_item' || (!adapter.market?.stale && !q.stale),
          ),
        )
      : new Map();
    const groupList = ITEMS.filter((it) => it.group === activeIconGroup);

    return (
      <div class="ps-preview-stage">
        <div class="ps-preview-bar">
          <strong style={{ color: 'var(--ps-gold-bright)' }}>
            🎮 游戏内仓库格角标实时画布（点击任意图标直接编辑）
          </strong>
          <div class="ps-seg">
            {(['waystone', 'tablet', 'unique', 'gem'] as Group[]).map((g) => (
              <button
                key={g}
                type="button"
                class={`ps-seg-btn ${activeIconGroup === g ? 'active' : ''}`}
                onClick={() => {
                  onSelectIconGroup(g);
                  const first = ITEMS.find((x) => x.group === g);
                  if (first) onSelectIconId(first.id);
                }}
              >
                {GROUPS[g]}
              </button>
            ))}
          </div>
        </div>

        <div class="ps-stash-grid">
          {groupList.map((it) => {
            const isSel = selected.has(it.id);
            const isActive = activeIconId === it.id;
            const st = previewStyle(it, position, styleOf(it.id, overrides, {}));
            const imgSrc = adapter.paintedIcons[st.base || it.paintedKey];
            const q = quotes.get(it.id);
            const fallbackEx = it.id === 'waystone_16' ? 28 : it.id === 'waystone_15' ? 6 : it.group === 'tablet' ? 18 : it.group === 'unique' ? 85 : 0;
            const priceVal =
              showPrice && isSel && it.group !== 'gem'
                ? q && !q.suppressed
                  ? itemAmount(q.exalted, d2e, d2c, pcc)
                  : !adapter.market && fallbackEx > 0
                  ? itemAmount(fallbackEx, d2e, d2c, pcc)
                  : ''
                : '';

            return (
              <button
                key={it.id}
                type="button"
                class={`ps-stash-cell ${isActive ? 'selected' : ''} ${!isSel ? 'is-unselected' : ''}`}
                title={`${it.name_cn || it.label}${isSel ? '（已启用）' : '（未启用）'}`}
                onClick={() => onSelectIconId(it.id)}
              >
                {imgSrc && (
                  <img
                    src={imgSrc}
                    alt={it.name_cn || it.label}
                    style={!st.base ? { filter: 'saturate(0.55) brightness(0.85)' } : undefined}
                  />
                )}
                {isSel && (
                  <span
                    class={`ps-stash-badge ${st.corner ? 'pos-corner' : 'pos-top'}`}
                    style={{ color: st.color }}
                  >
                    {st.label}
                  </span>
                )}
                {priceVal && <span class="ps-stash-price">{priceVal}</span>}
              </button>
            );
          })}
        </div>

        {module.id === 'icons_sailing_runes' && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ fontSize: 11, color: 'var(--ps-text-2)' }}>
              航海 33 枚符文中文叠字预览（当前风格：
              <strong style={{ color: 'var(--ps-gold-bright)' }}>
                {bundle.expedition_rune_style === 'classic_overlay' ? '原版符文 + 中文' : '精绘徽记 + 中文'}
              </strong>
              ）：
            </div>
            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              {SAILING_RUNE_SAMPLES.map((r) => (
                <div
                  key={r.id}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 6,
                    padding: '5px 9px',
                    borderRadius: 7,
                    border: `1px solid ${r.color}66`,
                    background:
                      bundle.expedition_rune_style === 'classic_overlay'
                        ? 'rgba(18, 22, 32, 0.92)'
                        : `linear-gradient(135deg, ${r.color}22 0%, rgba(14,16,24,0.95) 100%)`,
                    opacity: bundle.include_expedition_runes ? 1 : 0.4,
                  }}
                >
                  <span
                    style={{
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      width: 28,
                      height: 28,
                      borderRadius: 5,
                      border: `1px solid ${r.color}`,
                      background: 'rgba(6,8,12,0.85)',
                      color: r.color,
                      fontWeight: 800,
                      fontSize: 11,
                    }}
                  >
                    {r.short}
                  </span>
                  <div style={{ fontSize: 11 }}>
                    <div style={{ color: '#f3f4f8', fontWeight: 700 }}>{r.full}</div>
                    <div style={{ color: r.color, fontSize: 10 }}>推荐评级 {r.tier}</div>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    );
  }

  /* ========== 4. MINIMAP & GAMEPLAY HUD PREVIEW ========== */
  if (module.previewKind === 'gameplay_hud') {
    const qol = bundle.qol_config || {};
    const sailingStyle = (ppo.sailing_style || 'rating') as keyof typeof SAILING_SAMPLES;
    const islands = SAILING_SAMPLES[sailingStyle] || SAILING_SAMPLES.rating;
    const minimapBoost = Boolean(ppo.include_minimap_boost ?? true);

    return (
      <div class="ps-preview-stage">
        <div class="ps-preview-bar">
          <strong style={{ color: 'var(--ps-gold-bright)' }}>🎮 小地图放大 & 终局玩法提示仿真</strong>
          <span>航海传言风格：{sailingStyle === 'compact' ? '简洁' : sailingStyle === 'detail' ? '详细收益' : '评级'}</span>
        </div>

        <div class="ps-grid-2">
          {/* Minimap Radar Box */}
          <div
            style={{
              padding: 10,
              borderRadius: 8,
              background: 'radial-gradient(circle at 50% 50%, rgba(36, 52, 64, 0.45), rgba(8, 10, 15, 0.95))',
              border: '1px solid rgba(56, 189, 248, 0.25)',
              display: 'flex',
              flexDirection: 'column',
              gap: 6,
            }}
          >
            <div style={{ fontSize: 11, color: 'var(--ps-text-2)', display: 'flex', justifyContent: 'space-between' }}>
              <span>小地图高价值目标放大</span>
              <strong style={{ color: minimapBoost ? '#4ade80' : '#94a3b8' }}>
                {minimapBoost ? '已放大 ×1.6' : '原版尺寸'}
              </strong>
            </div>
            <div style={{ display: 'flex', gap: 10, justifyContent: 'space-around', alignItems: 'center', padding: '8px 4px' }}>
              {[
                { ic: '💀', name: '地图首领', col: '#F87171' },
                { ic: '📦', name: '保险箱', col: '#FBBF24' },
                { ic: '🌀', name: '裂隙', col: '#C084FC' },
                { ic: '🕯', name: '祭祀', col: '#FB7185' },
                { ic: '💣', name: '先祖炸坟', col: '#38BDF8' },
              ].map((m) => (
                <div key={m.name} style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 3 }}>
                  <span
                    style={{
                      fontSize: minimapBoost ? 22 : 13,
                      lineHeight: 1,
                      filter: minimapBoost ? `drop-shadow(0 0 8px ${m.col})` : 'none',
                      transition: 'font-size 160ms ease',
                    }}
                  >
                    {m.ic}
                  </span>
                  <span style={{ fontSize: 10, color: m.col }}>{m.name}</span>
                </div>
              ))}
            </div>
          </div>

          {/* Sailing 20 Islands & Trials Preview */}
          <div
            style={{
              padding: 10,
              borderRadius: 8,
              background: 'rgba(10, 12, 18, 0.9)',
              border: '1px solid rgba(230, 184, 106, 0.25)',
              display: 'flex',
              flexDirection: 'column',
              gap: 5,
            }}
          >
            <div style={{ fontSize: 11, color: 'var(--ps-text-2)' }}>航海 20 岛传言直显预览</div>
            {islands.map((it) => (
              <div
                key={it.island}
                style={{
                  fontSize: 11.5,
                  display: 'flex',
                  gap: 6,
                  alignItems: 'center',
                  opacity: qol.enable_sailing_20_islands === false ? 0.35 : 1,
                }}
              >
                <strong style={{ color: '#f3f4f8', flexShrink: 0 }}>{it.island}</strong>
                <span style={{ color: it.color, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {it.tag}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>
    );
  }

  /* ========== 5. VFX PERFORMANCE & FONT SCALE PREVIEW ========== */
  const font = adapter.state.font;
  const fontScaleOn = fontScaleEnabled(ppo, font);
  const effUi = fontScaleOn ? font.ui_scale : 1;
  const effTip = fontScaleOn ? font.tooltip_scale : 1;
  const effQuad = fontScaleOn ? font.quad_stash_scale ?? 1 : 1;
  const effLine = fontScaleOn ? font.line_spacing || 1.2 : 1.2;
  const vfx = adapter.state.vfx;
  const activeAo = Object.entries(vfx.ao)
    .filter(([, on]) => on)
    .map(([k]) => AO_OPTIONS[k as keyof typeof AO_OPTIONS]);
  const activeEnv = Object.entries(vfx.env)
    .filter(([, on]) => on)
    .map(([k]) => ENV_OPTIONS[k as keyof typeof ENV_OPTIONS]);

  return (
    <div class="ps-preview-stage">
      <div class="ps-preview-bar">
        <strong style={{ color: 'var(--ps-gold-bright)' }}>
          {module.id === 'sys_font_scale'
            ? '🎮 游戏界面字号、悬浮卡与四倍仓实时缩放预览'
            : '⚡ 技能特效精简 & 帧率稳帧影响范围预览'}
        </strong>
        <span>
          {module.id === 'sys_font_scale'
            ? fontScaleOn
              ? `UI ${Math.round(effUi * 100)}% · 悬浮 ${Math.round(effTip * 100)}% · 四倍仓 ${Math.round(effQuad * 100)}%`
              : '字号缩放已关闭（显示原版 100%）'
            : `已选 ${vfx.skills.length} 组 BD 技能 · ${activeEnv.length} 项环境减负`}
        </span>
      </div>

      {module.id === 'sys_font_scale' ? (
        <div
          style={{
            padding: '10px 14px',
            borderRadius: 8,
            background: 'rgba(8, 10, 15, 0.92)',
            border: '1px solid rgba(230, 184, 106, 0.35)',
            display: 'flex',
            flexDirection: 'column',
            gap: 6,
          }}
        >
          <div style={{ fontSize: `${Math.round(13 * effUi)}px`, fontWeight: 700, color: '#f4d392' }}>
            界面主标题示例：瓦尔克拉斯异界图鉴 · {font.family_name || '默认字体'}
          </div>
          <div
            style={{
              fontSize: `${Math.round(12.5 * effTip)}px`,
              lineHeight: effLine,
              color: '#95B5FF',
            }}
          >
            装备悬浮词缀示例：所有投射物技能等级 +4 · 物理伤害提高 176% · 攻击速度提高 24%
          </div>
          <div style={{ fontSize: `${Math.round(11 * effQuad)}px`, color: '#a5aec0' }}>
            四倍仓库标签预览：神圣石 ×18 · 混沌石 ×240 · 崇高石 ×1,520
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <span style={{ fontSize: 11.5, color: 'var(--ps-text-2)', width: 88, flexShrink: 0 }}>粒子密度负载</span>
            <div style={{ flex: 1, height: 10, borderRadius: 999, background: '#161b26', overflow: 'hidden', border: '1px solid var(--ps-border)' }}>
              <div
                style={{
                  width: `${vfx.skills.length ? (vfx.mode === 'density_scale' ? vfx.density : vfx.mode === 'smart_culling' ? 55 : 35) : 100}%`,
                  height: '100%',
                  background: 'linear-gradient(90deg, #4ade80, #38bdf8)',
                  transition: 'width 180ms ease',
                }}
              />
            </div>
            <strong style={{ fontSize: 12, color: '#86efac', width: 52, textAlign: 'right' }}>
              {vfx.skills.length ? (vfx.mode === 'density_scale' ? `${vfx.density}%` : vfx.mode === 'smart_culling' ? '智能剔除' : '推荐比例') : '原版100%'}
            </strong>
          </div>
          <div class="ps-chip-list">
            {activeAo.map((x) => (
              <span key={x} class="ps-chip active" style={{ fontSize: 11 }}>{x}</span>
            ))}
            {activeEnv.map((x) => (
              <span key={x} class="ps-chip" style={{ fontSize: 11, borderColor: 'rgba(56,189,248,0.4)', color: '#7dd3fc' }}>{x}</span>
            ))}
            {activeAo.length === 0 && activeEnv.length === 0 && (
              <span style={{ fontSize: 11.5, color: 'var(--ps-text-3)' }}>暂未勾选 AO 或环境稳帧项，可在下方勾选任意精简策略。</span>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
