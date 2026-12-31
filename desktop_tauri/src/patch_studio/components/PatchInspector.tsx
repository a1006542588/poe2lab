import { useState } from 'preact/hooks';
import { affixLegend, rollColors, tierLegend } from '../../pages/workshop/affixColors';
import { amountText, ICON_BASES } from '../../pages/workshop/iconPricing';
import {
  countGroup,
  editStyles,
  GROUPS,
  groupItems,
  HIGH,
  ITEMS,
  PAINTED_LABELS,
  previewStyle,
  replaceGroup,
  selection,
  selectionPatch,
  styleOf,
  validLabel,
  type Art,
  type Group,
  type Override,
  type Overrides,
  type PaintedKey,
  type Position,
} from '../../pages/workshop/itemIconOptions';
import {
  ALERTS,
  QOL_NINE_ITEMS,
  rawCustomAffixRules,
  type CsdMode,
} from '../../pages/workshop/patchBundleOptions';
import {
  activeVfxProfile,
  AO_OPTIONS,
  ENV_OPTIONS,
  VFX_PROFILES,
  vfxProfile,
  type PetMode,
} from '../../pages/workshop/vfxPreferences';
import { FIVE_PRICE_TIERS, PRICE_TEMPLATES } from '../catalog';
import type { CustomAffixRule, PatchModuleSpec, PatchStudioAdapter } from '../types';

const ART_KEYS = Object.keys(PAINTED_LABELS) as PaintedKey[];

interface PatchInspectorProps {
  module: PatchModuleSpec;
  adapter: PatchStudioAdapter;
  bundle: Record<string, any>;
  pcc: Record<string, any>;
  enablePrices: boolean;
  uniquePricesOn: boolean;
  uniquePriceCustom: boolean;
  upcc: Record<string, any>;
  fontScaleOn: boolean;
  activeIconGroup: Group;
  activeIconId: string;
  onPatchPpo: (patch: Record<string, any>, toastMsg?: string) => void;
  onToggleFontScale: (nextOn: boolean) => void;
  onUpdatePcc: (patch: Record<string, any>) => void;
  onUpdateUniquePcc: (patch: Record<string, any>) => void;
  onSelectPriceTemplate: (idx: number) => void;
  onSelectIconGroup: (g: Group) => void;
  onSelectIconId: (id: string) => void;
  onOpenAffixPicker: () => void;
}

export function PatchInspector({
  module,
  adapter,
  bundle,
  pcc,
  enablePrices,
  uniquePricesOn,
  uniquePriceCustom,
  upcc,
  fontScaleOn,
  activeIconId,
  onPatchPpo,
  onToggleFontScale,
  onUpdatePcc,
  onUpdateUniquePcc,
  onSelectPriceTemplate,
  onSelectIconId,
  onOpenAffixPicker,
}: PatchInspectorProps) {
  const [kwInput, setKwInput] = useState('');
  const [regexCopied, setRegexCopied] = useState(false);

  const ppo = adapter.state.ppo || {};
  const palette = ppo.price_palette || {};
  const customRules: CustomAffixRule[] = rawCustomAffixRules(ppo);
  const customRulesEnabled = Boolean(bundle.enable_custom_affix_rules);
  const qolPack = bundle.qol_config || {};
  const vfx = adapter.state.vfx;
  const font = adapter.state.font;

  /* ==================== 1. PRICE UNITS ==================== */
  if (module.id === 'price_units') {
    return (
      <>
        <div class="ps-card">
          <div class="ps-card-head">
            <span class="ps-card-title">💰 地面标价通货单位、格式与门槛</span>
            <div class="ps-toolbar-group">
              <select
                class="ps-select"
                style={{ width: 175 }}
                value=""
                onChange={(e) => {
                  const v = e.currentTarget.value;
                  e.currentTarget.value = '';
                  if (v !== '') onSelectPriceTemplate(Number(v));
                }}
              >
                <option value="">一键套用标价模板…</option>
                {PRICE_TEMPLATES.map((t, i) => (
                  <option key={t.id} value={i}>{t.label}</option>
                ))}
              </select>
              {adapter.onOpenCustomPricesTab && (
                <button type="button" class="ps-btn ps-btn-sm ps-btn-cyan" onClick={adapter.onOpenCustomPricesTab}>
                  本服单品改价 →
                </button>
              )}
            </div>
          </div>

          <label class={`ps-check-tile ${enablePrices ? 'on' : ''}`}>
            <input
              type="checkbox"
              checked={enablePrices}
              onChange={(e) =>
                onPatchPpo({
                  custom_apply_price_labels: e.currentTarget.checked,
                  apply_price_labels: e.currentTarget.checked,
                  cn_zero_rename_v3: !e.currentTarget.checked,
                })
              }
            />
            <div>
              <div style={{ fontWeight: 700, fontSize: 12.5 }}>启用地面实时物品标价</div>
              <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
                开启后将实时行情写入地面通货/碎片/通货类物品名称；关闭即为「国服零改名纯净查价」模式（保留角标与碑牌词缀）。
              </div>
            </div>
          </label>

          <div class="ps-grid-3">
            <div class="ps-field">
              <span class="ps-field-lbl">标价单位文字</span>
              <div class="ps-seg">
                <button
                  type="button"
                  class={`ps-seg-btn ${(pcc.label_d || 'D') === 'D' ? 'active' : ''}`}
                  onClick={() => onUpdatePcc({ label_d: 'D', label_c: 'C', label_e: 'E' })}
                >
                  D / C / E
                </button>
                <button
                  type="button"
                  class={`ps-seg-btn ${pcc.label_d === '神' ? 'active' : ''}`}
                  onClick={() => onUpdatePcc({ label_d: '神', label_c: '混', label_e: '崇' })}
                >
                  神 / 混 / 崇
                </button>
              </div>
            </div>

            <div class="ps-field">
              <span class="ps-field-lbl">标价排版格式</span>
              <select class="ps-select" value={pcc.style || 'equals_suffix'} onChange={(e) => onUpdatePcc({ style: e.currentTarget.value })}>
                <option value="equals_suffix">物品=价格（推荐默认）</option>
                <option value="prefix">[价格] 物品</option>
                <option value="suffix">物品 [价格]</option>
                <option value="markup">[价格|物品]</option>
              </select>
            </div>

            <div class="ps-field">
              <span class="ps-field-lbl">高价星标 / 菱形标识</span>
              <select class="ps-select" value={pcc.marker || ''} onChange={(e) => onUpdatePcc({ marker: e.currentTarget.value })}>
                <option value="">不加标识</option>
                <option value="tier">◆ ≥1神圣 · ★ ≥10神圣</option>
                <option value="star">★ 全部星标</option>
                <option value="diamond">◆ 全部菱形</option>
              </select>
            </div>
          </div>

          <div class="ps-grid-3">
            <div class="ps-field">
              <span class="ps-field-lbl">启用标价通货</span>
              <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', paddingTop: 4 }}>
                {([
                  ['enable_d', `神圣 (${pcc.label_d || 'D'})`],
                  ['enable_c', `混沌 (${pcc.label_c || 'C'})`],
                  ['enable_e', `崇高 (${pcc.label_e || 'E'})`],
                ] as const).map(([k, lbl]) => (
                  <label key={k} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(pcc[k] ?? true)}
                      onChange={(e) => onUpdatePcc({ [k]: e.currentTarget.checked })}
                    />
                    <span>{lbl}</span>
                  </label>
                ))}
              </div>
            </div>

            <div class="ps-field">
              <span class="ps-field-lbl">神圣石自身折算显示</span>
              <select class="ps-select" value={pcc.divine_show_in || 'auto'} onChange={(e) => onUpdatePcc({ divine_show_in: e.currentTarget.value })}>
                <option value="auto">按启用单位自动换算</option>
                <option value="e">始终折算崇高（{adapter.hasRates ? `${amountText(adapter.d2e)}${pcc.label_e || 'E'}` : 'E'}）</option>
                <option value="c">始终折算混沌（{adapter.hasRates ? `${amountText(adapter.d2c)}${pcc.label_c || 'C'}` : 'C'}）</option>
                <option value="d">仅显示 1{pcc.label_d || 'D'}</option>
              </select>
            </div>

            <label class={`ps-check-tile ${pcc.hide_1c ? 'on' : ''}`} style={{ alignItems: 'center' }}>
              <input
                type="checkbox"
                checked={Boolean(pcc.hide_1c)}
                onChange={(e) => onPatchPpo({ hide_1c: e.currentTarget.checked })}
              />
              <span style={{ fontSize: 12 }}>隐藏折算为 1 混沌的标价</span>
            </label>
          </div>

          <div class="ps-grid-3">
            <div class="ps-field">
              <span class="ps-field-lbl">神圣档门槛 (≥ ? 神圣显示为 {pcc.label_d || 'D'})</span>
              <input
                class="ps-input"
                type="number"
                step="0.1"
                min="0.1"
                value={pcc.d_min_d ?? 1}
                onChange={(e) => onUpdatePcc({ d_min_d: Math.max(0.1, Number(e.currentTarget.value) || 1) })}
              />
            </div>
            <div class="ps-field">
              <span class="ps-field-lbl">混沌档门槛 (≥ ? 混沌显示为 {pcc.label_c || 'C'})</span>
              <input
                class="ps-input"
                type="number"
                step="0.5"
                min="0.5"
                value={pcc.c_min_c ?? 3}
                onChange={(e) => onUpdatePcc({ c_min_c: Math.max(0.5, Number(e.currentTarget.value) || 3) })}
              />
            </div>
            <div class="ps-field">
              <span class="ps-field-lbl">最低标价门槛（低于此崇高数不标价）</span>
              <input
                class="ps-input"
                type="number"
                step="1"
                min="0"
                value={pcc.min_exalted ?? 0}
                onChange={(e) => onUpdatePcc({ min_exalted: Math.max(0, Number(e.currentTarget.value) || 0) })}
              />
            </div>
          </div>
        </div>
      </>
    );
  }

  /* ==================== 2. 5-TIER TRUECOLOR PALETTE ==================== */
  if (module.id === 'price_palette') {
    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">🎨 动态 5 档真彩色物价调色盘</span>
          <div class="ps-toolbar-group">
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={ppo.price_colors !== false}
                onChange={(e) => onPatchPpo({ price_colors: e.currentTarget.checked })}
              />
              <span>启用分档配色</span>
            </label>
            <button
              type="button"
              class="ps-btn ps-btn-sm"
              onClick={() =>
                onPatchPpo(
                  { price_palette: { low: 'auto', chaos: 'auto', high_chaos: 'auto', divine: 'auto', top_divine: 'auto' } },
                  '已重置为智能自动渐变色',
                )
              }
            >
              重置为智能自动色
            </button>
          </div>
        </div>

        <div class="ps-grid-3">
          {FIVE_PRICE_TIERS.map((t) => {
            const val = palette[t.key] && palette[t.key] !== 'auto' ? palette[t.key] : t.fallback;
            return (
              <div
                key={t.key}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '9px 10px',
                  borderRadius: 8,
                  background: 'var(--ps-input)',
                  border: `1px solid ${val}55`,
                }}
              >
                <div>
                  <div style={{ fontSize: 12.5, fontWeight: 700 }}>{t.label}</div>
                  <div style={{ fontSize: 11, color: val, fontFamily: 'monospace' }}>
                    {palette[t.key] === 'auto' || !palette[t.key] ? `自动 (${val})` : val}
                  </div>
                </div>
                <input
                  type="color"
                  value={val}
                  onInput={(e) =>
                    onPatchPpo({ price_palette: { ...palette, [t.key]: e.currentTarget.value.toUpperCase() } })
                  }
                />
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  /* ==================== 3. UNIQUE GROUND PRICES ==================== */
  if (module.id === 'price_uniques') {
    const on = uniquePricesOn;
    const d2eNow = Math.max(1, Math.round(adapter.d2e || (adapter.realm === 'cn' ? 500 : 300)));
    const uColor = String(upcc.price_color || 'auto');
    const uColorIsHex = /^#[0-9A-Fa-f]{6}$/.test(uColor);
    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">🟠 暗金传奇装备地面实时标价</span>
          {adapter.onOpenCustomPricesTab && (
            <button type="button" class="ps-btn ps-btn-sm ps-btn-cyan" onClick={adapter.onOpenCustomPricesTab}>
              逐件自定义传奇单价 →
            </button>
          )}
        </div>

        <label class={`ps-check-tile ${on ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={on}
            onChange={(e) => {
              const checked = e.currentTarget.checked;
              onPatchPpo({
                include_uniques: checked,
                unique_price_standalone: checked && !enablePrices,
              });
            }}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>为传奇暗金装备写入地面实时价格标签（可独立开启）</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
              传奇名独立写入 <code>Words.datc64</code>，不改动普通通货与底材名称，即使关闭普通标价（国服零改名查价模式）也可单独给传奇装备标价。
            </div>
          </div>
        </label>

        {on && (
          <>
            <div class="ps-field" style={{ marginTop: 10 }}>
              <span class="ps-field-lbl">传奇物品标价规则模式</span>
              <div class="ps-seg">
                <button
                  type="button"
                  class={`ps-seg-btn ${!uniquePriceCustom ? 'active' : ''}`}
                  onClick={() => onPatchPpo({ unique_price_custom: false }, '传奇标价已切回跟随全局设置')}
                >
                  跟随全局标价设置
                </button>
                <button
                  type="button"
                  class={`ps-seg-btn ${uniquePriceCustom ? 'active' : ''}`}
                  onClick={() =>
                    onPatchPpo(
                      {
                        unique_price_custom: true,
                        unique_price_currency_config: upcc,
                        unique_hide_1c: Boolean(upcc.hide_1c),
                        unique_price_color: uColor,
                      },
                      '已开启传奇物品独立标价设置',
                    )
                  }
                >
                  ✨ 单独设置传奇物品标价
                </button>
              </div>
            </div>

            {uniquePriceCustom && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginTop: 10, padding: '12px', borderRadius: 10, background: 'rgba(255, 159, 67, 0.06)', border: '1px solid rgba(255, 159, 67, 0.25)' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: '#FFB76B' }}>快捷传奇起标门槛（过滤低价垃圾暗金）</span>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    {[
                      { label: '全部传奇 (0E)', min: 0 },
                      { label: '过滤低价 (≥10E)', min: 10 },
                      { label: '中价起步 (≥50E)', min: 50 },
                      { label: `仅高价大货 (≥1D≈${d2eNow}E)`, min: d2eNow },
                    ].map((q) => (
                      <button
                        key={q.label}
                        type="button"
                        class={`ps-btn ps-btn-sm ${Number(upcc.min_exalted ?? 0) === q.min ? 'ps-btn-gold' : ''}`}
                        onClick={() => onUpdateUniquePcc({ min_exalted: q.min })}
                      >
                        {q.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div class="ps-grid-3">
                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇单位文字</span>
                    <div class="ps-seg">
                      <button
                        type="button"
                        class={`ps-seg-btn ${(upcc.label_d || 'D') === 'D' ? 'active' : ''}`}
                        onClick={() => onUpdateUniquePcc({ label_d: 'D', label_c: 'C', label_e: 'E' })}
                      >
                        D / C / E
                      </button>
                      <button
                        type="button"
                        class={`ps-seg-btn ${upcc.label_d === '神' ? 'active' : ''}`}
                        onClick={() => onUpdateUniquePcc({ label_d: '神', label_c: '混', label_e: '崇' })}
                      >
                        神 / 混 / 崇
                      </button>
                    </div>
                  </div>

                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇标价格式</span>
                    <select class="ps-select" value={upcc.style || 'equals_suffix'} onChange={(e) => onUpdateUniquePcc({ style: e.currentTarget.value })}>
                      <option value="equals_suffix">物品=价格（推荐默认）</option>
                      <option value="prefix">[价格] 物品</option>
                      <option value="suffix">物品 [价格]</option>
                      <option value="markup">[价格|物品]</option>
                    </select>
                  </div>

                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇高价标识</span>
                    <select class="ps-select" value={upcc.marker || ''} onChange={(e) => onUpdateUniquePcc({ marker: e.currentTarget.value })}>
                      <option value="">不加标识</option>
                      <option value="tier">◆ ≥1神圣 · ★ ≥10神圣</option>
                      <option value="star">★ 全部星标</option>
                      <option value="diamond">◆ 全部菱形</option>
                    </select>
                  </div>
                </div>

                <div class="ps-grid-3">
                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇启用通货</span>
                    <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap', paddingTop: 4 }}>
                      {([
                        ['enable_d', `神圣 (${upcc.label_d || 'D'})`],
                        ['enable_c', `混沌 (${upcc.label_c || 'C'})`],
                        ['enable_e', `崇高 (${upcc.label_e || 'E'})`],
                      ] as const).map(([k, lbl]) => (
                        <label key={k} style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 12, cursor: 'pointer' }}>
                          <input
                            type="checkbox"
                            checked={Boolean(upcc[k] ?? true)}
                            onChange={(e) => onUpdateUniquePcc({ [k]: e.currentTarget.checked })}
                          />
                          <span>{lbl}</span>
                        </label>
                      ))}
                    </div>
                  </div>

                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇标价配色</span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <select
                        class="ps-select"
                        style={{ flex: 1 }}
                        value={uColorIsHex ? 'custom' : uColor}
                        onChange={(e) => {
                          const v = e.currentTarget.value;
                          onUpdateUniquePcc({ price_color: v === 'custom' ? '#FF9F43' : v });
                        }}
                      >
                        <option value="auto">跟随 5 档动态调色盘</option>
                        <option value="custom">传奇专属固定真彩色</option>
                        <option value="plain">纯文本（随传奇原色）</option>
                      </select>
                      {uColorIsHex && (
                        <input
                          type="color"
                          value={uColor}
                          onInput={(e) => onUpdateUniquePcc({ price_color: e.currentTarget.value.toUpperCase() })}
                        />
                      )}
                    </div>
                  </div>

                  <label class={`ps-check-tile ${upcc.hide_1c ? 'on' : ''}`} style={{ alignItems: 'center' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(upcc.hide_1c)}
                      onChange={(e) => onUpdateUniquePcc({ hide_1c: e.currentTarget.checked })}
                    />
                    <span style={{ fontSize: 12 }}>隐藏折算为 1 混沌的传奇</span>
                  </label>
                </div>

                <div class="ps-grid-3">
                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇神圣档门槛 (≥ ? 神圣显示为 {upcc.label_d || 'D'})</span>
                    <input
                      class="ps-input"
                      type="number"
                      step="0.1"
                      min="0.1"
                      value={upcc.d_min_d ?? 1}
                      onChange={(e) => onUpdateUniquePcc({ d_min_d: Math.max(0.1, Number(e.currentTarget.value) || 1) })}
                    />
                  </div>
                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇混沌档门槛 (≥ ? 混沌显示为 {upcc.label_c || 'C'})</span>
                    <input
                      class="ps-input"
                      type="number"
                      step="0.5"
                      min="0.5"
                      value={upcc.c_min_c ?? 3}
                      onChange={(e) => onUpdateUniquePcc({ c_min_c: Math.max(0.5, Number(e.currentTarget.value) || 3) })}
                    />
                  </div>
                  <div class="ps-field">
                    <span class="ps-field-lbl">传奇最低标价门槛（低于此崇高数不标价）</span>
                    <input
                      class="ps-input"
                      type="number"
                      step="1"
                      min="0"
                      value={upcc.min_exalted ?? 0}
                      onChange={(e) => onUpdateUniquePcc({ min_exalted: Math.max(0, Number(e.currentTarget.value) || 0) })}
                    />
                  </div>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    );
  }

  /* ==================== 4. GEAR AFFIX CSD STYLE ==================== */
  if (module.id === 'affix_csd_style') {
    const gearTint = Boolean(bundle.include_gear_t1_t3);
    const gearScheme = bundle.gear_color_scheme === 'category' ? 'category' : 'tier';
    const csdMode = (bundle.csd_mode || 'color_and_tag') as CsdMode;
    const csdPalette = bundle.csd_palette || 'native';
    const CATEGORY_LEGEND = [
      { label: '物理', color: '#FF9F55' },
      { label: '火焰', color: '#FF8A62' },
      { label: '冰霜', color: '#75DFFF' },
      { label: '闪电', color: '#FFED72' },
      { label: '混沌', color: '#CE9DFF' },
      { label: '生命', color: '#FF8F9B' },
      { label: '魔力', color: '#7AA9FF' },
      { label: '速度', color: '#9BEDC0' },
      { label: '暴击', color: '#FF98CB' },
      { label: '技能', color: '#DB9DFF' },
      { label: '防御', color: '#96D3FF' },
      { label: '属性', color: '#5AEEA8' },
    ];
    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">✨ 装备词缀染色方案（T 级染色 / 分类染色）</span>
          <div style={{ display: 'flex', gap: 6, fontSize: 11.5 }}>
            {gearScheme === 'tier'
              ? tierLegend.map((t) => (
                  <span key={t.label} style={{ color: t.color, fontWeight: 700 }}>{t.label}</span>
                ))
              : CATEGORY_LEGEND.slice(0, 6).map((c) => (
                  <span key={c.label} style={{ color: c.color, fontWeight: 700 }}>{c.label}</span>
                ))}
          </div>
        </div>

        <label class={`ps-check-tile ${gearTint ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={gearTint}
            onChange={(e) => onPatchPpo({ include_gear_t1_t3: e.currentTarget.checked })}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>开启装备词缀染色（独立开关）</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
              开启后可在下方自由切换「T 级染色」或「分类染色」；关闭后装备普通词缀保持原版外观（自定义词缀规则与地图预警仍可独立开关）。
            </div>
          </div>
        </label>

        {/* Two selectable gear affix dyeing strategies: T-Tier vs Category */}
        <div class="ps-field" style={{ opacity: gearTint ? 1 : 0.5 }}>
          <span class="ps-field-lbl">选择词缀染色类型（二选一）</span>
          <div class="ps-grid-2">
            <button
              type="button"
              class={`ps-check-tile ${gearScheme === 'tier' ? 'on' : ''}`}
              style={{
                textAlign: 'left',
                flexDirection: 'column',
                alignItems: 'flex-start',
                gap: 4,
                cursor: 'pointer',
                borderColor: gearScheme === 'tier' ? 'var(--ps-gold)' : undefined,
              }}
              onClick={() => onPatchPpo({ gear_color_scheme: 'tier' }, '已切换为「T 级染色」：按数值高低分档高亮')}
            >
              <div style={{ fontWeight: 700, fontSize: 12.5, color: gearScheme === 'tier' ? 'var(--ps-gold-bright)' : 'var(--ps-text)' }}>
                🏆 T 级染色（按数值档位分色）
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)', lineHeight: 1.45 }}>
                仅对高档数值分 3 档染色（
                {rollColors(csdPalette).map((c, i) => (
                  <strong key={c} style={{ color: c, marginLeft: i === 0 ? 0 : 4 }}>
                    {['T1顶', 'T2高', 'T3优'][i]}
                  </strong>
                ))}
                ），普通低档保持原色不干扰视线，一眼锁定极品高 Roll。
              </div>
            </button>

            <button
              type="button"
              class={`ps-check-tile ${gearScheme === 'category' ? 'on' : ''}`}
              style={{
                textAlign: 'left',
                flexDirection: 'column',
                alignItems: 'flex-start',
                gap: 4,
                cursor: 'pointer',
                borderColor: gearScheme === 'category' ? 'var(--ps-gold)' : undefined,
              }}
              onClick={() => onPatchPpo({ gear_color_scheme: 'category' }, '已切换为「分类染色」：按属性与元素类别着色')}
            >
              <div style={{ fontWeight: 700, fontSize: 12.5, color: gearScheme === 'category' ? 'var(--ps-gold-bright)' : 'var(--ps-text)' }}>
                🎨 分类染色（按词缀属性类型分色）
              </div>
              <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)', lineHeight: 1.45 }}>
                按物理 / 火 / 冰 / 电 / 混沌 / 生命 / 魔力 / 速度 / 技能 / 暴击 / 防御分类着色，不拆数值档位、不加徽章，一眼读懂装备属性构成。
              </div>
            </button>
          </div>
        </div>

        <div class="ps-grid-2" style={{ opacity: gearTint ? 1 : 0.5 }}>
          <div class="ps-field">
            <span class="ps-field-lbl">词缀着色范围（破溃原生色保护）</span>
            <div class="ps-seg">
              {(gearScheme === 'category'
                ? ([
                    ['value_only', '仅染数值（留破溃色）'],
                    ['line_only', '整行按分类染色'],
                  ] as const)
                : ([
                    ['value_only', '仅染数值（留破溃色）'],
                    ['color_and_tag', '数值+徽章（留破溃色）'],
                    ['line_only', '整行强制染色'],
                  ] as const)
              ).map(([val, lbl]) => {
                const active =
                  gearScheme === 'category' && val === 'value_only'
                    ? csdMode !== 'line_only'
                    : csdMode === val;
                return (
                  <button
                    key={val}
                    type="button"
                    class={`ps-seg-btn ${active ? 'active' : ''}`}
                    onClick={() => onPatchPpo({ csd_mode: val })}
                  >
                    {lbl}
                  </button>
                );
              })}
            </div>
            <div style={{ fontSize: 11, color: csdMode === 'line_only' ? '#FBBF24' : 'var(--ps-text-2)', marginTop: 4 }}>
              {csdMode === 'line_only'
                ? '⚠ 整行染色会覆盖游戏原生的破溃（金色）/ 亵渎（绿色）词缀文字；若需一眼分辨破溃锁词，请选「仅染数值」。'
                : '✓ 仅对数值着色，文字本体保留游戏原生颜色：破溃锁词呈金色、普通显词呈蓝色、亵渎呈绿色，悬停即可区分。'}
            </div>
          </div>

          {gearScheme === 'tier' ? (
            <div class="ps-field">
              <span class="ps-field-lbl">T 级数值分档色板</span>
              <select
                class="ps-select"
                value={csdPalette}
                onChange={(e) => onPatchPpo({ csd_palette: e.currentTarget.value })}
              >
                <option value="native">经典 · 耀金 / 紫 / 青</option>
                <option value="aurora">极光 · 薄荷 / 冰蓝 / 淡紫</option>
                <option value="sunset">落日 · 金黄 / 珊瑚 / 粉紫</option>
                <option value="contrast">高对比 · 黄 / 天蓝 / 白</option>
              </select>
            </div>
          ) : (
            <div class="ps-field">
              <span class="ps-field-lbl">分类染色属性色卡图例</span>
              <div style={{ display: 'flex', gap: '6px 10px', flexWrap: 'wrap', padding: '6px 8px', borderRadius: 7, background: 'var(--ps-input)', border: '1px solid var(--ps-border)' }}>
                {CATEGORY_LEGEND.map((c) => (
                  <span key={c.label} style={{ fontSize: 11.5, fontWeight: 700, color: c.color }}>
                    ■ {c.label}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    );
  }

  /* ==================== 5. ALT SOURCE COLORS ==================== */
  if (module.id === 'affix_alt_source') {
    const on = Boolean(bundle.include_alt_colors);
    return (
      <div class="ps-card">
        <div class="ps-card-title">🔍 按住 Alt 详情 · 7 大词缀来源染色</div>
        <label class={`ps-check-tile ${on ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={on}
            onChange={(e) => onPatchPpo({ include_alt_colors: e.currentTarget.checked })}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>启用游戏内 Alt 词缀来源区分着色</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)', marginTop: 4, display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              {affixLegend.map((a) => (
                <span key={a.label} style={{ color: a.color, fontWeight: 700 }}>■ {a.label}</span>
              ))}
            </div>
          </div>
        </label>
      </div>
    );
  }

  /* ==================== 6. CUSTOM AFFIX RULES ==================== */
  if (module.id === 'affix_custom_rules') {
    const activeRuleCount = customRules.filter((r) => r.enabled !== false).length;
    const addKeyword = () => {
      const text = kwInput.trim();
      const norm = text.replace(/[^\p{L}]/gu, '').toLowerCase();
      if (norm.length < 2 || /[{}<>[\]|]/.test(text)) {
        adapter.onToast('请输入至少两个文字的词缀关键词，例如「最大生命」或「移动速度」。', 'info');
        return;
      }
      if (customRules.some((r) => !r.stat_id && String(r.keyword || '').replace(/[^\p{L}]/gu, '').toLowerCase() === norm)) {
        adapter.onToast('已有相同关键词，直接修改下方规则即可。', 'info');
        return;
      }
      const next = [{ keyword: text, label: text, color_hex: '#E6B86A', badge: '★高价值·', min_val: null, enabled: true }, ...customRules];
      onPatchPpo({ enable_custom_affix_rules: true, custom_affix_rules: next }, `已添加自定义染色「${text}」`);
      setKwInput('');
    };

    const editRule = (idx: number, patch: Partial<CustomAffixRule>) => {
      onPatchPpo({
        custom_affix_rules: customRules.map((r, i) => (i === idx ? { ...r, ...patch } : r)),
      });
    };

    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">⭐ 自定义词缀染色清单 (已启用 {customRulesEnabled ? activeRuleCount : 0} / {customRules.length} 条)</span>
          <div class="ps-toolbar-group">
            <button type="button" class="ps-btn ps-btn-sm ps-btn-emerald" onClick={onOpenAffixPicker}>
              🏷 从 19,940 词缀百科勾选
            </button>
            {adapter.onOpenAffixEncyclopediaTab && (
              <button type="button" class="ps-btn ps-btn-sm ps-btn-cyan" onClick={adapter.onOpenAffixEncyclopediaTab}>
                打开词缀百科 →
              </button>
            )}
          </div>
        </div>

        <label class={`ps-check-tile ${customRulesEnabled ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={customRulesEnabled}
            onChange={(e) =>
              onPatchPpo(
                { enable_custom_affix_rules: e.currentTarget.checked },
                e.currentTarget.checked ? '已开启自定义词缀染色规则' : '已暂停自定义词缀染色（规则清单已保留，随时可重开）',
              )
            }
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>启用自定义词缀染色规则（独立总开关）</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
              关闭后本次安装跳过所有自定义规则，但完整保留下方清单；也可逐条勾选控制单条词缀规则的启停。
            </div>
          </div>
        </label>

        <div style={{ display: 'flex', gap: 6 }}>
          <input
            class="ps-input"
            style={{ flex: 1 }}
            placeholder="输入词缀关键词快速添加（如 最大生命、近战技能、移动速度）..."
            value={kwInput}
            onInput={(e) => setKwInput(e.currentTarget.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault();
                addKeyword();
              }
            }}
          />
          <button type="button" class="ps-btn ps-btn-gold" disabled={!kwInput.trim()} onClick={addKeyword}>
            + 添加规则
          </button>
        </div>

        {customRules.length === 0 ? (
          <div class="ps-notice">暂未添加自定义染色规则。点击上方「从 19,940 词缀百科勾选」或输入关键词即可实时在上方装备卡预览！</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 240, overflowY: 'auto' }}>
            {customRules.map((r, idx) => {
              const ruleOn = r.enabled !== false;
              return (
                <div
                  key={`${r.family_id || r.keyword}_${idx}`}
                  class="ps-inline-row"
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                    flexWrap: 'wrap',
                    padding: '6px 9px',
                    borderRadius: 7,
                    background: 'var(--ps-input)',
                    border: '1px solid var(--ps-border)',
                    opacity: customRulesEnabled && ruleOn ? 1 : 0.48,
                  }}
                >
                  <input
                    type="checkbox"
                    title={ruleOn ? '停用此条规则' : '启用此条规则'}
                    checked={ruleOn}
                    onChange={(e) => editRule(idx, { enabled: e.currentTarget.checked })}
                  />
                  <input
                    type="color"
                    value={r.color_hex || '#E6B86A'}
                    onInput={(e) => editRule(idx, { color_hex: e.currentTarget.value.toUpperCase() })}
                  />
                  <span style={{ flex: 1, minWidth: 110, fontSize: 12, fontWeight: 700, color: r.color_hex || '#E6B86A' }}>
                    {r.label || r.keyword || r.stat_id}
                  </span>
                  <select
                    class="ps-select"
                    style={{ width: 108, height: 26 }}
                    value={r.badge ?? '★高价值·'}
                    onChange={(e) => {
                      const b = e.currentTarget.value;
                      editRule(idx, {
                        badge: b,
                        ...(b === '☠危险·' ? { color_hex: '#FF6161' } : b === '★高价值·' ? { color_hex: '#E6B86A' } : {}),
                      });
                    }}
                  >
                    <option value="★高价值·">★ 高价值</option>
                    <option value="☠危险·">☠ 危险</option>
                    <option value="◆">◆ 关注</option>
                    <option value="">仅染色</option>
                  </select>
                  <input
                    class="ps-input"
                    type="number"
                    placeholder="下限不限"
                    style={{ width: 78, height: 26 }}
                    value={r.min_val ?? ''}
                    onChange={(e) => editRule(idx, { min_val: Number(e.currentTarget.value) > 0 ? Number(e.currentTarget.value) : null })}
                  />
                  <button
                    type="button"
                    class="ps-btn ps-btn-sm ps-btn-danger"
                    onClick={() => onPatchPpo({ custom_affix_rules: customRules.filter((_, i) => i !== idx) }, '已移除该条词缀规则')}
                  >
                    移除
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    );
  }

  /* ==================== 7. 5 ALERTS ==================== */
  if (module.category === 'alerts') {
    const focusAlertKey: Record<string, string> = {
      alert_map_hazards: 'enable_map_hazards',
      alert_negative_red: 'enable_negative_red_alerts',
      alert_endgame_danger: 'enable_sanctum_expedition_chest_monster',
      alert_rewards: 'enable_reward_alerts',
      alert_foretold_bounty: 'enable_foretold_bounty_alerts',
    };
    const activeKey = focusAlertKey[module.id];
    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">⚠️ 地图与终局 5 大独立预警与收益高亮</span>
          <div class="ps-toolbar-group">
            <button
              type="button"
              class="ps-btn ps-btn-sm ps-btn-emerald"
              onClick={() =>
                onPatchPpo(
                  Object.fromEntries(ALERTS.map((a) => [a.key, true])),
                  '已开启全部 5 项高危预警与收益高亮',
                )
              }
            >
              全部开启
            </button>
            <button
              type="button"
              class="ps-btn ps-btn-sm"
              onClick={() =>
                onPatchPpo(
                  Object.fromEntries(ALERTS.map((a) => [a.key, false])),
                  '已关闭全部预警高亮',
                )
              }
            >
              全部关闭
            </button>
          </div>
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 7 }}>
          {ALERTS.map((a) => {
            const on = Boolean(bundle[a.key]);
            const isFocus = a.key === activeKey;
            return (
              <label
                key={a.key}
                class={`ps-check-tile ${on ? 'on' : ''}`}
                style={isFocus ? { borderColor: 'var(--ps-gold)', boxShadow: '0 0 0 1px rgba(230, 184, 106, 0.35)' } : undefined}
              >
                <input
                  type="checkbox"
                  checked={on}
                  onChange={(e) => onPatchPpo({ [a.key]: e.currentTarget.checked })}
                />
                <div>
                  <div style={{ fontWeight: 700, fontSize: 12.5, display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span>{a.label}</span>
                    {isFocus && <span class="ps-asset-tag" style={{ color: 'var(--ps-gold-bright)' }}>当前项</span>}
                  </div>
                  <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>{a.hint}</div>
                </div>
              </label>
            );
          })}
        </div>
      </div>
    );
  }

  /* ==================== 8. ITEM ICON STASH EDITOR ==================== */
  if (module.id === 'icons_stash_editor') {
    const enabled = Boolean(bundle.apply_icon_overhaul);
    const selected = selection(ppo);
    const position: Position = ppo.icon_label_position === 'corner' ? 'corner' : 'top';
    const overrides = (ppo.icon_overrides || {}) as Overrides;
    const item = ITEMS.find((x) => x.id === activeIconId) || ITEMS[0];
    const st = styleOf(item.id, overrides, {});
    const pStyle = previewStyle(item, position, st);
    const stones = countGroup(selected, 'waystone');
    const stoneMode = stones === 0 ? 'off' : stones === 16 ? 'all' : stones === 2 && HIGH.every((id) => selected.has(id)) ? 'high' : 'custom';
    const priceBase = ICON_BASES.find((b) => b.id === item.id);

    const toggleItem = (id: string, on: boolean) => {
      const next = new Set(selected);
      if (on) next.add(id);
      else next.delete(id);
      onPatchPpo(selectionPatch(next));
    };

    const patchItemStyle = (ids: string[], patch: Override) => {
      const nextEdits = editStyles(ids, overrides, {}, patch);
      onPatchPpo({ icon_overrides: { ...overrides, ...nextEdits } });
    };

    return (
      <>
        <div class="ps-card">
          <div class="ps-card-head">
            <span class="ps-card-title">🎨 全局角标开关与分组速选（已选 {selected.size}/{ITEMS.length}）</span>
            <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={enabled}
                onChange={(e) =>
                  onPatchPpo({ include_icon_overhaul: e.currentTarget.checked, apply_icon_overhaul: e.currentTarget.checked })
                }
              />
              <span>启用物品角标</span>
            </label>
          </div>

          <div class="ps-grid-3">
            <div class="ps-field">
              <span class="ps-field-lbl">引路石覆盖范围</span>
              <select
                class="ps-select"
                value={stoneMode}
                onChange={(e) => {
                  const m = e.currentTarget.value as 'high' | 'all' | 'off';
                  onPatchPpo(selectionPatch(replaceGroup(selected, 'waystone', m)));
                }}
              >
                {stoneMode === 'custom' && <option value="custom" disabled>已自选 {stones}/16</option>}
                <option value="high">仅高阶 T15–T16</option>
                <option value="all">全量 T1–T16</option>
                <option value="off">不标引路石</option>
              </select>
            </div>
            <div class="ps-field">
              <span class="ps-field-lbl">全局默认角标位置</span>
              <select
                class="ps-select"
                value={position}
                onChange={(e) => onPatchPpo({ icon_label_position: e.currentTarget.value })}
              >
                <option value="top">顶部居中标签</option>
                <option value="corner">左下角标</option>
              </select>
            </div>
            <label class={`ps-check-tile ${ppo.icon_show_price !== false ? 'on' : ''}`} style={{ alignItems: 'center' }}>
              <input
                type="checkbox"
                checked={ppo.icon_show_price !== false}
                onChange={(e) => onPatchPpo({ icon_show_price: e.currentTarget.checked })}
              />
              <span style={{ fontSize: 12 }}>图标右下角显示参考底价</span>
            </label>
          </div>

          <div class="ps-chip-list">
            {(['tablet', 'unique', 'gem'] as Group[]).map((g) => {
              const cnt = countGroup(selected, g);
              const total = groupItems(g).length;
              return (
                <button
                  key={g}
                  type="button"
                  class={`ps-chip ${cnt > 0 ? 'active' : ''}`}
                  onClick={() => onPatchPpo(selectionPatch(replaceGroup(selected, g, cnt > 0 ? 'off' : 'all')))}
                >
                  {cnt > 0 ? '✓ ' : '+ '}
                  {GROUPS[g]} ({cnt}/{total})
                </button>
              );
            })}
          </div>
        </div>

        {/* Single-Item Fine Editor (Synced with Stash Grid Click!) */}
        <div class="ps-card">
          <div class="ps-card-head">
            <span class="ps-card-title">
              当前选中物品：{item.name_cn || `${GROUPS[item.group]} ${item.label}`}
            </span>
            <div class="ps-toolbar-group">
              <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 12, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={selected.has(item.id)}
                  onChange={(e) => toggleItem(item.id, e.currentTarget.checked)}
                />
                <span>启用此物品角标</span>
              </label>
              <button
                type="button"
                class="ps-btn ps-btn-sm"
                onClick={() => onPatchPpo({ icon_overrides: { ...overrides, [item.id]: null } }, '已重置该物品样式')}
              >
                重置此项
              </button>
            </div>
          </div>

          <div class="ps-grid-3">
            <div class="ps-field">
              <span class="ps-field-lbl">角标短字（1–3 字符）</span>
              <input
                key={item.id}
                class="ps-input"
                maxLength={3}
                value={st?.label ?? pStyle.defaultText}
                onInput={(e) => {
                  const v = e.currentTarget.value.trim();
                  if (!v || validLabel(v)) patchItemStyle([item.id], { label: v || null });
                }}
              />
            </div>
            <div class="ps-field">
              <span class="ps-field-lbl">角标文字颜色</span>
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <input
                  type="color"
                  value={pStyle.color}
                  onInput={(e) => patchItemStyle([item.id], { color: e.currentTarget.value.toUpperCase() })}
                />
                <span style={{ fontSize: 11.5, fontFamily: 'monospace', color: pStyle.color }}>{pStyle.color}</span>
              </div>
            </div>
            <div class="ps-field">
              <span class="ps-field-lbl">单独位置</span>
              <select
                class="ps-select"
                value={st?.position || ''}
                onChange={(e) => patchItemStyle([item.id], { position: (e.currentTarget.value || null) as Position | null })}
              >
                <option value="">跟随全局默认</option>
                <option value="top">顶部居中</option>
                <option value="corner">左下角标</option>
              </select>
            </div>
          </div>

          <div class="ps-grid-2">
            <div class="ps-field">
              <span class="ps-field-lbl">图标底图风格（原版 / 精绘原画）</span>
              <select
                class="ps-select"
                value={pStyle.art}
                onChange={(e) => patchItemStyle([item.id], { art: e.currentTarget.value as Art })}
              >
                <option value="original">游戏原版图标 + 叠字</option>
                <option value="painted">自动配套精绘图标 + 叠字</option>
                {ART_KEYS.map((k) => (
                  <option key={k} value={k}>指定精绘：{PAINTED_LABELS[k]}</option>
                ))}
              </select>
            </div>
            <div class="ps-field">
              <span class="ps-field-lbl">批量应用当前图标风格</span>
              <div class="ps-toolbar-group">
                <button
                  type="button"
                  class="ps-btn ps-btn-sm ps-btn-cyan"
                  onClick={() => {
                    const ids = groupItems(item.group).filter((x) => selected.has(x.id)).map((x) => x.id);
                    patchItemStyle(ids, { art: pStyle.art === 'original' ? 'original' : 'painted' });
                    adapter.onToast(`已将「${GROUPS[item.group]}」同类图标统一为${pStyle.art === 'original' ? '原版' : '精绘'}风格`, 'ok');
                  }}
                >
                  应用到本组 ({GROUPS[item.group]})
                </button>
                {adapter.onFillMissingIconPrice && priceBase && (
                  <button
                    type="button"
                    class="ps-btn ps-btn-sm"
                    onClick={() => adapter.onFillMissingIconPrice!(priceBase.name_en)}
                  >
                    查实时底价
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      </>
    );
  }

  /* ==================== 9. SAILING 33 RUNES ==================== */
  if (module.id === 'icons_sailing_runes') {
    const on = Boolean(bundle.include_expedition_runes);
    return (
      <div class="ps-card">
        <div class="ps-card-title">⚓ 航海符文图标中文直显（33 枚全覆盖）</div>
        <label class={`ps-check-tile ${on ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={on}
            onChange={(e) => onPatchPpo({ include_expedition_runes: e.currentTarget.checked })}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>启用 33 枚航海符文中文简称叠字</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
              直接在符文条和航海配方书上显示中文功能简称（通货/稀有/日志/首领/双倍等），无需逐个悬停查表。
            </div>
          </div>
        </label>
        <div class="ps-field">
          <span class="ps-field-lbl">航海符文图标风格</span>
          <div class="ps-seg">
            <button
              type="button"
              class={`ps-seg-btn ${bundle.expedition_rune_style !== 'classic_overlay' ? 'active' : ''}`}
              onClick={() => onPatchPpo({ expedition_rune_style: 'banana_art' })}
            >
              精绘徽记 + 中文简称
            </button>
            <button
              type="button"
              class={`ps-seg-btn ${bundle.expedition_rune_style === 'classic_overlay' ? 'active' : ''}`}
              onClick={() => onPatchPpo({ expedition_rune_style: 'classic_overlay' })}
            >
              原版符文 + 中文简称
            </button>
          </div>
        </div>
      </div>
    );
  }

  /* ==================== 10. TABLET ISOLATION & MINIMAP ==================== */
  if (module.id === 'atlas_tablet_pricing') {
    const on = Boolean(bundle.apply_tablet_isolation);
    return (
      <div class="ps-card">
        <div class="ps-card-title">🗺 8 类先驱碑牌独立词缀标价</div>
        <label class={`ps-check-tile ${on ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={on}
            onChange={(e) => onPatchPpo({ tablet_isolated_mode: e.currentTarget.checked, apply_tablet_isolation: e.currentTarget.checked })}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>启用 8 类碑牌独立词缀收益与估价标注</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
              裂隙 / 迷雾 / 探险 / 祭祀 / 首领 / 通用 / 深渊 / 神庙 8 类碑牌各自独立核算魔法~稀有中位价，绝不互相串价；样本少于 5 标 `*`，缺价仅标收益档。
            </div>
          </div>
        </label>
      </div>
    );
  }

  if (module.id === 'atlas_minimap_boost') {
    const on = Boolean(ppo.include_minimap_boost ?? true);
    return (
      <div class="ps-card">
        <div class="ps-card-title">🧭 小地图高价值目标图标放大</div>
        <label class={`ps-check-tile ${on ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={on}
            onChange={(e) => onPatchPpo({ include_minimap_boost: e.currentTarget.checked })}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>放大首领、保险箱、裂隙、祭祀与先祖炸坟小地图图标</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
              同时拓宽小地图视野边缘指示距离，高速刷图不错过任何机制事件与高价值宝箱。
            </div>
          </div>
        </label>
      </div>
    );
  }

  /* ==================== 11. WEB REGEX GENERATOR ==================== */
  if (module.id === 'atlas_regex_tool') {
    const wt = adapter.state.webTools || { regexLang: 'cn_zh', avoidIds: [], wantIds: [], gearIds: [], iniPreset: 'fps_turbo' };
    const rg = adapter.webRegexCatalog || {};
    const avoidList = rg.waystone_avoid || [];
    const wantList = [...(rg.waystone_want || []), ...(rg.vendor_gear || [])];
    const keyField = wt.regexLang === 'global_en' ? 'en' : 'cn';
    const avoidTokens = avoidList
      .filter((x) => wt.avoidIds.includes(x.id))
      .map((x: any) => x[keyField] || x.label)
      .filter(Boolean);
    const wantTokens = wantList
      .filter((x) => wt.wantIds.includes(x.id) || wt.gearIds.includes(x.id))
      .map((x: any) => x[keyField] || x.label)
      .filter(Boolean);
    const regexStr = [
      avoidTokens.length ? `"!${avoidTokens.join('|')}"` : '',
      wantTokens.length ? `"${wantTokens.join('|')}"` : '',
    ]
      .filter(Boolean)
      .join(' ');

    const toggleId = (field: 'avoidIds' | 'wantIds' | 'gearIds', id: string) => {
      const cur = wt[field] || [];
      const next = cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id];
      adapter.onUpdateWebTools?.({ [field]: next });
    };

    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">🔍 250 字符异界石避坑 & 淘金搜索正则</span>
          <div class="ps-seg">
            <button
              type="button"
              class={`ps-seg-btn ${wt.regexLang === 'cn_zh' ? 'active' : ''}`}
              onClick={() => adapter.onUpdateWebTools?.({ regexLang: 'cn_zh' })}
            >
              国服简体
            </button>
            <button
              type="button"
              class={`ps-seg-btn ${wt.regexLang === 'global_en' ? 'active' : ''}`}
              onClick={() => adapter.onUpdateWebTools?.({ regexLang: 'global_en' })}
            >
              国际服英文
            </button>
          </div>
        </div>

        <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
          <input class="ps-input" readOnly value={regexStr || '请勾选下方避坑或淘金词缀…'} style={{ flex: 1, fontFamily: 'monospace' }} />
          <button
            type="button"
            class="ps-btn ps-btn-gold"
            disabled={!regexStr}
            onClick={() => {
              navigator.clipboard?.writeText(regexStr).then(() => {
                setRegexCopied(true);
                adapter.onToast('已复制搜索正则！直接粘贴到 PoE2 仓库/商人搜索框即可', 'ok');
                window.setTimeout(() => setRegexCopied(false), 1800);
              });
            }}
          >
            {regexCopied ? '✓ 已复制' : '📋 复制正则'}
          </button>
        </div>
        <div style={{ fontSize: 11, color: regexStr.length > 250 ? '#f87171' : 'var(--ps-text-3)' }}>
          字符长度：{regexStr.length} / 250（PoE2 搜索框上限 250 字符）
        </div>

        <div class="ps-field-lbl" style={{ color: '#fca5a5' }}>☠ 避坑致命词缀（自动取反 "!..."）</div>
        <div class="ps-chip-list">
          {avoidList.map((it) => {
            const on = wt.avoidIds.includes(it.id);
            return (
              <button key={it.id} type="button" class={`ps-chip ${on ? 'active' : ''}`} title={it.desc} onClick={() => toggleId('avoidIds', it.id)}>
                {on ? '✓ ' : ''}{it.label}
              </button>
            );
          })}
        </div>

        <div class="ps-field-lbl" style={{ color: '#86efac' }}>💰 想要的高收益引路石 / 商人淘金词缀</div>
        <div class="ps-chip-list">
          {wantList.map((it) => {
            const isGear = (rg.vendor_gear || []).some((g) => g.id === it.id);
            const field = isGear ? 'gearIds' : 'wantIds';
            const on = (wt[field] || []).includes(it.id);
            return (
              <button key={it.id} type="button" class={`ps-chip ${on ? 'active' : ''}`} title={it.desc} onClick={() => toggleId(field, it.id)}>
                {on ? '✓ ' : ''}{it.label}
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  /* ==================== 12. 9 ENDGAME QOL ==================== */
  if (module.category === 'qol') {
    const focusQolKey: Record<string, string> = {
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
    const activeQolKey = focusQolKey[module.id];
    const selectQol = (mode: string) => {
      const campaign = ['enable_mappins_campaign_rewards', 'enable_npc_tags_and_talk', 'enable_short_commands_and_extras'];
      const trials = ['enable_chaos_trial_ultimatum', 'enable_sekhema_seven_blessings', 'enable_vaal_temple_rooms_medallions'];
      const pack = Object.fromEntries(
        QOL_NINE_ITEMS.map(({ key }) => [
          key,
          mode === 'all' ||
            (mode === 'campaign' && campaign.includes(key)) ||
            (mode === 'trials' && trials.includes(key)) ||
            (mode === 'endgame' && !campaign.includes(key)),
        ]),
      );
      onPatchPpo({ qol_config: pack, qol_pack: pack }, '已批量更新 9 大玩法增强开关');
    };

    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">🧭 9 大终局与剧情玩法增强独立开关</span>
          <div class="ps-toolbar-group">
            <select
              class="ps-select"
              style={{ width: 132 }}
              value={ppo.sailing_style || 'rating'}
              disabled={qolPack.enable_sailing_20_islands === false}
              onChange={(e) => onPatchPpo({ sailing_style: e.currentTarget.value })}
            >
              <option value="compact">航海 · 简洁</option>
              <option value="rating">航海 · 评级</option>
              <option value="detail">航海 · 详细收益</option>
            </select>
            <select
              class="ps-select"
              style={{ width: 132 }}
              value=""
              onChange={(e) => {
                const m = e.currentTarget.value;
                e.currentTarget.value = '';
                if (m) selectQol(m);
              }}
            >
              <option value="">一键场景预设…</option>
              <option value="all">全部开启</option>
              <option value="endgame">终局刷图</option>
              <option value="trials">试炼与神庙</option>
              <option value="campaign">剧情开荒</option>
              <option value="off">全部关闭</option>
            </select>
          </div>
        </div>

        <div class="ps-grid-2">
          {QOL_NINE_ITEMS.map((q) => {
            const on = Boolean(qolPack[q.key] ?? true);
            const isFocus = q.key === activeQolKey;
            return (
              <label
                key={q.key}
                class={`ps-check-tile ${on ? 'on' : ''}`}
                style={isFocus ? { borderColor: 'var(--ps-gold)', boxShadow: '0 0 0 1px rgba(230, 184, 106, 0.35)' } : undefined}
              >
                <input
                  type="checkbox"
                  checked={on}
                  onChange={(e) => {
                    const next = { ...qolPack, [q.key]: e.currentTarget.checked };
                    onPatchPpo({ qol_config: next, qol_pack: next });
                  }}
                />
                <span style={{ fontSize: 12, display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
                  <span>{q.label}</span>
                  {isFocus && <span class="ps-asset-tag" style={{ color: 'var(--ps-gold-bright)' }}>当前项</span>}
                </span>
              </label>
            );
          })}
        </div>
      </div>
    );
  }

  /* ==================== 13. VFX PERFORMANCE ==================== */
  if (module.id === 'sys_vfx_perf') {
    const profile = activeVfxProfile(vfx);
    const toggleSkill = (id: string) => {
      const next = vfx.skills.includes(id) ? vfx.skills.filter((x) => x !== id) : [...vfx.skills, id];
      adapter.onUpdateVfx({ ...vfx, skills: next });
    };

    return (
      <>
        <div class="ps-card">
          <div class="ps-card-head">
            <span class="ps-card-title">⚡ 技能特效简化与粒子稳帧方案</span>
            <div class="ps-toolbar-group">
              <div class="ps-seg">
                {VFX_PROFILES.map((p) => (
                  <button
                    key={p.value}
                    type="button"
                    class={`ps-seg-btn ${profile === p.value ? 'active' : ''}`}
                    onClick={() => adapter.onUpdateVfx(vfxProfile(p.value, vfx.skills))}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
              {adapter.onApplyVfxPatch && (
                <button
                  type="button"
                  class="ps-btn ps-btn-sm ps-btn-gold"
                  onClick={() => void adapter.onApplyVfxPatch!(vfx)}
                >
                  独立应用特效层
                </button>
              )}
              {adapter.onRestoreVfxOnly && (
                <button
                  type="button"
                  class="ps-btn ps-btn-sm ps-btn-danger"
                  onClick={() => void adapter.onRestoreVfxOnly!()}
                >
                  仅卸载特效层
                </button>
              )}
            </div>
          </div>

          <div class="ps-notice" style={{ fontSize: 11.5 }}>
            ⚡ 独立特效槽位：技能特效简化写入独立的 <code class="mono">poe2lab/vfx_patch</code> 槽位，不随顶部「预检并安装补丁」主按钮写入；勾选下方项目后请直接点击右上角「独立应用特效层」。
          </div>

          <div class="ps-field-lbl">1. 勾选需要精简特效的 BD 技能组（已选 {vfx.skills.length} 组）</div>
          <div class="ps-chip-list">
            {adapter.vfxPresets.map((sp) => {
              const on = vfx.skills.includes(sp.id);
              return (
                <button
                  key={sp.id}
                  type="button"
                  class={`ps-chip ${on ? 'active' : ''}`}
                  title={sp.summary}
                  onClick={() => toggleSkill(sp.id)}
                >
                  {on ? '✓ ' : '+ '}{sp.name}
                </button>
              );
            })}
          </div>

          {vfx.skills.length > 0 && (
            <div class="ps-grid-2">
              <div class="ps-field">
                <span class="ps-field-lbl">粒子裁切模式 (PET)</span>
                <div class="ps-seg">
                  {([
                    ['smart_culling', '智能剔除'],
                    ['recommended', '官方推荐'],
                    ['density_scale', '手动密度'],
                  ] as Array<[PetMode, string]>).map(([m, lbl]) => (
                    <button
                      key={m}
                      type="button"
                      class={`ps-seg-btn ${vfx.mode === m ? 'active' : ''}`}
                      onClick={() => adapter.onUpdateVfx({ ...vfx, mode: m })}
                    >
                      {lbl}
                    </button>
                  ))}
                </div>
              </div>
              {vfx.mode === 'density_scale' && (
                <div class="ps-field">
                  <span class="ps-field-lbl">手动粒子密度：{vfx.density}%</span>
                  <input
                    type="range"
                    min={10}
                    max={100}
                    step={5}
                    value={vfx.density}
                    onInput={(e) => adapter.onUpdateVfx({ ...vfx, density: Number(e.currentTarget.value) })}
                  />
                </div>
              )}
            </div>
          )}

          <div class="ps-field-lbl">2. 技能附加表现削减 (AO)</div>
          <div class="ps-grid-2">
            {(Object.keys(AO_OPTIONS) as Array<keyof typeof AO_OPTIONS>).map((k) => (
              <label key={k} class={`ps-check-tile ${vfx.ao[k] ? 'on' : ''}`}>
                <input
                  type="checkbox"
                  checked={vfx.ao[k]}
                  onChange={(e) => adapter.onUpdateVfx({ ...vfx, ao: { ...vfx.ao, [k]: e.currentTarget.checked } })}
                />
                <span style={{ fontSize: 12 }}>{AO_OPTIONS[k]}</span>
              </label>
            ))}
          </div>

          <div class="ps-field-lbl">3. 地图环境稳帧开关 (ENV)</div>
          <div class="ps-grid-2">
            {(Object.keys(ENV_OPTIONS) as Array<keyof typeof ENV_OPTIONS>).map((k) => (
              <label key={k} class={`ps-check-tile ${vfx.env[k] ? 'on' : ''}`}>
                <input
                  type="checkbox"
                  checked={vfx.env[k]}
                  onChange={(e) => adapter.onUpdateVfx({ ...vfx, env: { ...vfx.env, [k]: e.currentTarget.checked } })}
                />
                <span style={{ fontSize: 12 }}>{ENV_OPTIONS[k]}</span>
              </label>
            ))}
          </div>
        </div>
      </>
    );
  }

  /* ==================== 14. FONT & UI SCALE ==================== */
  if (module.id === 'sys_font_scale') {
    const updateScale = (patch: Partial<typeof font>) => {
      void adapter.onUpdateFont({ ...patch, scale_enabled: true });
      if (!fontScaleOn) onPatchPpo({ enable_font_scale: true });
    };
    return (
      <div class="ps-card">
        <div class="ps-card-head">
          <span class="ps-card-title">🔤 界面字号、装备悬浮卡与四倍仓缩放</span>
          {adapter.onBrowseLocalFont && (
            <button type="button" class="ps-btn ps-btn-sm ps-btn-cyan" onClick={adapter.onBrowseLocalFont}>
              体检本地 .ttf / .otf
            </button>
          )}
        </div>

        <label class={`ps-check-tile ${fontScaleOn ? 'on' : ''}`}>
          <input
            type="checkbox"
            checked={fontScaleOn}
            onChange={(e) => onToggleFontScale(e.currentTarget.checked)}
          />
          <div>
            <div style={{ fontWeight: 700, fontSize: 12.5 }}>启用游戏内界面字号与行距缩放（独立开关）</div>
            <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
              开启后安装功能补丁时纯数值缩放 <code style={{ fontFamily: 'monospace' }}>UISettings</code>（零闪退风险）；关闭后保留下方滑块设置但本次不修改界面字号。
            </div>
          </div>
        </label>

        <div class="ps-grid-2" style={{ opacity: fontScaleOn ? 1 : 0.55 }}>
          <div class="ps-field">
            <span class="ps-field-lbl">全局 UI 字号缩放：{Math.round(font.ui_scale * 100)}%</span>
            <input
              type="range"
              min={80}
              max={145}
              step={5}
              value={Math.round(font.ui_scale * 100)}
              onInput={(e) => updateScale({ ui_scale: Number(e.currentTarget.value) / 100 })}
            />
          </div>
          <div class="ps-field">
            <span class="ps-field-lbl">装备悬浮卡字号：{Math.round(font.tooltip_scale * 100)}%</span>
            <input
              type="range"
              min={80}
              max={150}
              step={5}
              value={Math.round(font.tooltip_scale * 100)}
              onInput={(e) => updateScale({ tooltip_scale: Number(e.currentTarget.value) / 100 })}
            />
          </div>
          <div class="ps-field">
            <span class="ps-field-lbl">四倍仓标签缩放：{Math.round((font.quad_stash_scale ?? 1) * 100)}%</span>
            <input
              type="range"
              min={80}
              max={145}
              step={5}
              value={Math.round((font.quad_stash_scale ?? 1) * 100)}
              onInput={(e) => updateScale({ quad_stash_scale: Number(e.currentTarget.value) / 100 })}
            />
          </div>
          <div class="ps-field">
            <span class="ps-field-lbl">词缀行距系数：{(font.line_spacing ?? 1.2).toFixed(2)}</span>
            <input
              type="range"
              min={90}
              max={160}
              step={5}
              value={Math.round((font.line_spacing ?? 1.2) * 100)}
              onInput={(e) => updateScale({ line_spacing: Number(e.currentTarget.value) / 100 })}
            />
          </div>
        </div>

        <div class="ps-toolbar-group">
          <button
            type="button"
            class="ps-btn ps-btn-sm"
            onClick={() => updateScale({ ui_scale: 0.9, tooltip_scale: 0.92, quad_stash_scale: 0.9, line_spacing: 1.1 })}
          >
            紧凑 90%
          </button>
          <button
            type="button"
            class="ps-btn ps-btn-sm"
            onClick={() => {
              void adapter.onUpdateFont({ scale_enabled: false, ui_scale: 1, tooltip_scale: 1, quad_stash_scale: 1, line_spacing: 1.2 });
              onPatchPpo({ enable_font_scale: false }, '已恢复默认 100% 字号并关闭缩放');
            }}
          >
            恢复默认 100%
          </button>
          <button
            type="button"
            class="ps-btn ps-btn-sm ps-btn-gold"
            onClick={() => updateScale({ ui_scale: 1.15, tooltip_scale: 1.2, quad_stash_scale: 1.15, line_spacing: 1.3 })}
          >
            护眼大字 115%
          </button>
          <button
            type="button"
            class="ps-btn ps-btn-sm ps-btn-cyan"
            onClick={() => updateScale({ ui_scale: 1.3, tooltip_scale: 1.35, quad_stash_scale: 1.25, line_spacing: 1.4 })}
          >
            超大高清 130%
          </button>
        </div>
      </div>
    );
  }

  /* ==================== 15. GLOBAL ZH TRANSLATION ==================== */
  if (module.id === 'sys_global_zh') {
    const isGlobal = adapter.realm === 'global';
    const enableZh = isGlobal && Boolean(ppo.include_global_zh ?? ppo.apply_zh_translation);
    const zhMode = ppo.global_zh_mode === 'zh_tw_official' ? 'zh_tw_official' : 'zh_cn_full';
    const zhFont = ppo.global_zh_font === 'noto_sc' || ppo.global_zh_font === 'vanilla_tc' ? ppo.global_zh_font : 'cn_serif';
    return (
      <div class="ps-card">
        <div class="ps-card-title">🌏 国际服简体汉化与英文底材保留（独立槽位）</div>
        {!isGlobal ? (
          <div class="ps-notice ps-notice-warn">
            当前为「腾讯国服」，游戏客户端自带官方中文，无需叠加国际服汉化层。切换到「国际服」后即可配置此项。
          </div>
        ) : (
          <>
            <label class={`ps-check-tile ${enableZh ? 'on' : ''}`}>
              <input
                type="checkbox"
                checked={enableZh}
                onChange={(e) => onPatchPpo({ include_global_zh: e.currentTarget.checked, apply_zh_translation: e.currentTarget.checked })}
              />
              <div>
                <div style={{ fontWeight: 700, fontSize: 12.5 }}>开启国际服汉化补丁（独立开关）</div>
                <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>
                  已补全 PoE2 1.0 全部 136 条遗漏词缀（血兽/猎场首领/雄伟英姿/血契流放者等）；可与「功能补丁」分别独立开启或卸载。
                </div>
              </div>
            </label>
            <div class="ps-grid-2">
              <div class="ps-field">
                <span class="ps-field-lbl">汉化语言方案</span>
                <select
                  class="ps-select"
                  value={zhMode}
                  disabled={!enableZh}
                  onChange={(e) => onPatchPpo({ global_zh_mode: e.currentTarget.value })}
                >
                  <option value="zh_cn_full">完整国服术语简体中文（推荐）</option>
                  <option value="zh_tw_official">国际服官方繁体中文</option>
                </select>
              </div>
              <div class="ps-field">
                <span class="ps-field-lbl">游戏内中文字体</span>
                <select
                  class="ps-select"
                  value={zhFont}
                  disabled={!enableZh || zhMode !== 'zh_cn_full'}
                  onChange={(e) => onPatchPpo({ global_zh_font: e.currentTarget.value })}
                >
                  <option value="cn_serif">筑紫明朝（国服质感推荐）</option>
                  <option value="noto_sc">思源黑体（清晰无衬线）</option>
                  <option value="vanilla_tc">沿用原版繁体字体</option>
                </select>
              </div>
            </div>
            <label class={`ps-check-tile ${enableZh && ppo.preserve_base_names ? 'on' : ''}`}>
              <input
                type="checkbox"
                checked={enableZh && Boolean(ppo.preserve_base_names)}
                disabled={!enableZh}
                onChange={(e) => onPatchPpo({ preserve_base_names: e.currentTarget.checked })}
              />
              <div>
                <div style={{ fontWeight: 700, fontSize: 12.5 }}>汉化时保留英文物品底材名</div>
                <div style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>不影响地面标价，方便在国际服市集与英文过滤中对照查找底材。</div>
              </div>
            </label>
          </>
        )}
      </div>
    );
  }

  /* ==================== 16. WEB INI TUNER ==================== */
  const iniPresets = adapter.webRegexCatalog?.ini_presets || {};
  const curIni = adapter.state.webTools?.iniPreset || 'fps_turbo';
  return (
    <div class="ps-card">
      <div class="ps-card-head">
        <span class="ps-card-title">🛠 poe2_production_Config.ini 稳帧配置包</span>
        {adapter.onDownloadIniZip && (
          <button type="button" class="ps-btn ps-btn-gold" onClick={() => void adapter.onDownloadIniZip!(curIni)}>
            ⬇ 下载一键稳帧 INI 压缩包
          </button>
        )}
      </div>
      <div class="ps-grid-2">
        {Object.entries(iniPresets).map(([pid, pr]) => (
          <button
            key={pid}
            type="button"
            class={`ps-check-tile ${curIni === pid ? 'on' : ''}`}
            style={{ textAlign: 'left', flexDirection: 'column', gap: 3 }}
            onClick={() => adapter.onUpdateWebTools?.({ iniPreset: pid })}
          >
            <strong style={{ fontSize: 12.5, color: curIni === pid ? 'var(--ps-gold-bright)' : 'var(--ps-text)' }}>
              {pr.name}
            </strong>
            <span style={{ fontSize: 11.5, color: 'var(--ps-text-2)' }}>{pr.desc}</span>
          </button>
        ))}
      </div>
    </div>
  );
}
