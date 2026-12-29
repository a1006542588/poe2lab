import { useEffect, useMemo, useState } from 'preact/hooks';
import { CURATED_PALETTE_SWATCHES, EFFECT_COLOR_CN, fuzzyMatchText, SHAPE_CN } from '../catalogData';
import { clusterRuleStyles, nextRuleId } from '../filterAst';
import { MinimapGlyph, rgbaCss } from './GroundBannerPreview';
import { StudioDialog } from './StudioDialog';
import type {
  CompareOp,
  FilterStudioAdapter,
  FilterStyle,
  MarketPriceEntry,
  ModOptionItem,
  RgbaTuple,
  StudioCatalog,
  VisualFilterRule,
} from '../types';

function tupleToHex(c?: RgbaTuple): string {
  const [r, g, b] = c || [230, 184, 106, 255];
  return '#' + [r, g, b].map((x) => Math.max(0, Math.min(255, x)).toString(16).padStart(2, '0')).join('');
}

function hexToTuple(hex: string, alpha: number): RgbaTuple {
  const h = hex.replace('#', '');
  return [parseInt(h.slice(0, 2), 16) || 0, parseInt(h.slice(2, 4), 16) || 0, parseInt(h.slice(4, 6), 16) || 0, alpha];
}

/* ============================================================================
   1. Theme Cluster Batch Recolor Planner (主题编辑器 · 按外观聚类批量改色)
   ============================================================================ */

export function ThemeClusterPlanner({
  open,
  onClose,
  rules,
  onApplyRules,
  onApplyPresetTheme,
}: {
  open: boolean;
  onClose: () => void;
  rules: VisualFilterRule[];
  onApplyRules: (next: VisualFilterRule[], msg: string) => void;
  onApplyPresetTheme: (themeId: string) => void;
}) {
  const clusters = useMemo(() => clusterRuleStyles(rules), [rules]);
  const [selectedKey, setSelectedKey] = useState<string>('');
  const [checkedIds, setCheckedIds] = useState<Record<string, boolean>>({});
  const [search, setSearch] = useState('');

  // Editable cluster appearance draft
  const [applyText, setApplyText] = useState(true);
  const [applyBg, setApplyBg] = useState(true);
  const [applyBorder, setApplyBorder] = useState(true);
  const [applyFont, setApplyFont] = useState(false);
  const [applyIcon, setApplyIcon] = useState(false);
  const [applyBeam, setApplyBeam] = useState(false);

  const [textColor, setTextColor] = useState<RgbaTuple>([255, 224, 130, 255]);
  const [bgColor, setBgColor] = useState<RgbaTuple>([28, 14, 18, 245]);
  const [borderColor, setBorderColor] = useState<RgbaTuple>([230, 184, 106, 255]);
  const [fontSize, setFontSize] = useState(38);
  const [iconShape, setIconShape] = useState('Star');
  const [iconColor, setIconColor] = useState('Yellow');
  const [beamColor, setBeamColor] = useState('Yellow');

  const activeCluster = useMemo(
    () => clusters.find((c) => c.key === selectedKey) || clusters[0] || null,
    [clusters, selectedKey],
  );

  useEffect(() => {
    if (!open || !activeCluster) return;
    const init: Record<string, boolean> = {};
    for (const id of activeCluster.ruleIds) init[id] = true;
    setCheckedIds(init);
    if (activeCluster.style.textColor) setTextColor([...activeCluster.style.textColor]);
    if (activeCluster.style.bgColor) setBgColor([...activeCluster.style.bgColor]);
    if (activeCluster.style.borderColor) setBorderColor([...activeCluster.style.borderColor]);
    if (activeCluster.style.fontSize) setFontSize(activeCluster.style.fontSize);
    if (activeCluster.style.minimapIcon?.shape) setIconShape(activeCluster.style.minimapIcon.shape);
    if (activeCluster.style.minimapIcon?.color) setIconColor(activeCluster.style.minimapIcon.color);
    if (activeCluster.style.playEffect?.color) setBeamColor(activeCluster.style.playEffect.color);
  }, [open, activeCluster?.key]);

  const clusterRules = useMemo(() => {
    if (!activeCluster) return [];
    const set = new Set(activeCluster.ruleIds);
    const q = search.trim().toLowerCase();
    return rules.filter(
      (r) => set.has(r.id) && (!q || r.title.toLowerCase().includes(q) || r.group.toLowerCase().includes(q)),
    );
  }, [activeCluster, rules, search]);

  const selectedCount = clusterRules.filter((r) => checkedIds[r.id]).length;

  function applyBatch() {
    const targetIds = new Set(clusterRules.filter((r) => checkedIds[r.id]).map((r) => r.id));
    if (targetIds.size === 0) return;
    const next = rules.map((r) => {
      if (!targetIds.has(r.id)) return r;
      const st: FilterStyle = { ...r.style };
      if (applyText) st.textColor = [...textColor];
      if (applyBg) st.bgColor = [...bgColor];
      if (applyBorder) st.borderColor = [...borderColor];
      if (applyFont) st.fontSize = fontSize;
      if (applyIcon) st.minimapIcon = { enabled: true, size: st.minimapIcon?.size ?? 1, color: iconColor, shape: iconShape };
      if (applyBeam) st.playEffect = { enabled: true, color: beamColor, temp: st.playEffect?.temp ?? false };
      return { ...r, style: st };
    });
    onApplyRules(next, `已将新配色批量应用至 ${targetIds.size} 条同外观规则！`);
  }

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="🎨 主题编辑器 · 按外观自动聚类批量改色"
      subtitle="自动把颜色一致的规则归为一类，选中一类即可一键改色、改字号或套用官方 6 大配色主题"
      width={980}
      footer={
        <>
          <div class="fs-toolbar-group">
            <span style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>一键整套切换主题：</span>
            {[
              ['obsidian_gold', '暗黑鎏金'],
              ['neon_loot', '霓虹打宝'],
              ['morandi_eye', '莫兰迪护眼'],
              ['emerald_minimal', '翡翠极简'],
              ['sakura_pastel', '樱粉清新'],
              ['colorblind_high_contrast', '色弱高反差'],
            ].map(([tid, tname]) => (
              <button
                key={tid}
                type="button"
                class="fs-btn fs-btn-sm"
                onClick={() => {
                  onApplyPresetTheme(tid);
                  onClose();
                }}
              >
                {tname}
              </button>
            ))}
          </div>
          <button type="button" class="fs-btn fs-btn-gold" disabled={selectedCount === 0} onClick={applyBatch}>
            应用批量改色 ({selectedCount} 条规则)
          </button>
        </>
      }
    >
      <div class="fs-planner-3col">
        {/* Col 1: Style Clusters */}
        <div class="fs-card" style={{ padding: 8, overflowY: 'auto', maxHeight: 460 }}>
          <div class="fs-card-title" style={{ marginBottom: 4 }}>自动聚类外观组 ({clusters.length} 组)</div>
          {clusters.map((cl, idx) => {
            const on = activeCluster?.key === cl.key;
            return (
              <button
                key={cl.key}
                type="button"
                class={`fs-rule-row ${on ? 'selected' : ''}`}
                style={{ width: '100%', textAlign: 'left', background: on ? undefined : 'transparent' }}
                onClick={() => setSelectedKey(cl.key)}
              >
                <div
                  class="fs-drop-plate"
                  style={{
                    color: rgbaCss(cl.style.textColor),
                    backgroundColor: rgbaCss(cl.style.bgColor),
                    borderColor: rgbaCss(cl.style.borderColor),
                    fontSize: 11,
                    padding: '2px 7px',
                    flex: 1,
                    justifyContent: 'center',
                    overflow: 'hidden',
                    textOverflow: 'ellipsis',
                  }}
                >
                  样式 #{idx + 1} · {cl.sampleTitle.slice(0, 10)}
                </div>
                <span style={{ fontSize: 11, color: 'var(--fs-gold)', fontWeight: 700, flexShrink: 0 }}>
                  {cl.ruleIds.length} 块
                </span>
              </button>
            );
          })}
        </div>

        {/* Col 2: Rules in Cluster */}
        <div class="fs-card" style={{ padding: 8, overflowY: 'auto', maxHeight: 460 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 4 }}>
            <span class="fs-card-title">命中规则 ({selectedCount}/{clusterRules.length})</span>
            <button
              type="button"
              class="fs-btn fs-btn-sm"
              onClick={() => {
                const allOn = selectedCount === clusterRules.length;
                const next: Record<string, boolean> = {};
                clusterRules.forEach((r) => (next[r.id] = !allOn));
                setCheckedIds(next);
              }}
            >
              {selectedCount === clusterRules.length ? '全不选' : '全选'}
            </button>
          </div>
          <input
            class="fs-input"
            placeholder="筛选本组规则..."
            value={search}
            onInput={(e) => setSearch(e.currentTarget.value)}
          />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 3, overflowY: 'auto' }}>
            {clusterRules.map((r) => (
              <label
                key={r.id}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 6,
                  padding: '4px 6px',
                  borderRadius: 6,
                  background: 'rgba(255,255,255,0.025)',
                  fontSize: 11.5,
                  cursor: 'pointer',
                }}
              >
                <input
                  type="checkbox"
                  checked={Boolean(checkedIds[r.id])}
                  onChange={(e) => setCheckedIds((p) => ({ ...p, [r.id]: e.currentTarget.checked }))}
                />
                <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                  {r.title}
                  {r.conditions.baseTypes?.length === 1 ? ` · ${r.conditions.baseTypes[0]}` : ''}
                </span>
              </label>
            ))}
          </div>
        </div>

        {/* Col 3: Batch Style Controls + Live Preview */}
        <div class="fs-card" style={{ gap: 10 }}>
          <div class="fs-terrain-banner" style={{ minHeight: 74 }}>
            <div class="fs-terrain-stage">
              {applyIcon && <MinimapGlyph shape={iconShape} color={iconColor} size={22} />}
              <div
                class="fs-drop-plate"
                style={{
                  color: rgbaCss(textColor),
                  backgroundColor: rgbaCss(bgColor),
                  borderColor: rgbaCss(borderColor),
                  fontSize: `${Math.round(12 + ((fontSize - 18) / 27) * 10)}px`,
                }}
              >
                {activeCluster?.sampleTitle || '批量改色实时效果预览'}
              </div>
            </div>
          </div>

          <div class="fs-color-grid">
            {([
              ['字体色', applyText, setApplyText, textColor, setTextColor],
              ['背景色', applyBg, setApplyBg, bgColor, setBgColor],
              ['边框色', applyBorder, setApplyBorder, borderColor, setBorderColor],
            ] as const).map(([lbl, on, setOn, val, setVal]) => (
              <div key={lbl} class="fs-color-box">
                <label style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11.5, cursor: 'pointer' }}>
                  <span>
                    <input type="checkbox" checked={on} onChange={(e) => setOn(e.currentTarget.checked)} /> {lbl}
                  </span>
                  <input
                    type="color"
                    value={tupleToHex(val)}
                    onInput={(e) => setVal(hexToTuple(e.currentTarget.value, val[3]))}
                  />
                </label>
                <input
                  type="range"
                  min={30}
                  max={255}
                  value={val[3]}
                  onInput={(e) => setVal([val[0], val[1], val[2], Number(e.currentTarget.value)])}
                />
              </div>
            ))}
          </div>

          <div class="fs-palette-strip">
            {CURATED_PALETTE_SWATCHES.map((sw) => (
              <button
                key={sw.name}
                type="button"
                class="fs-swatch-dot"
                title={`点击将背景色设为 ${sw.name}`}
                style={{ backgroundColor: rgbaCss(sw.rgba) }}
                onClick={() => {
                  setBgColor([...sw.rgba]);
                  setApplyBg(true);
                }}
              />
            ))}
          </div>

          <div class="fs-num-row">
            <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 12, cursor: 'pointer' }}>
              <input type="checkbox" checked={applyFont} onChange={(e) => setApplyFont(e.currentTarget.checked)} />
              <span>统一字号</span>
            </label>
            <input type="range" min={18} max={45} value={fontSize} onInput={(e) => setFontSize(Number(e.currentTarget.value))} />
            <strong style={{ width: 26, textAlign: 'right' }}>{fontSize}</strong>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: '1.35fr 0.85fr', gap: 8 }}>
            <div style={{ display: 'flex', gap: 5, alignItems: 'center', minWidth: 0 }}>
              <label style={{ fontSize: 12, whiteSpace: 'nowrap', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <input type="checkbox" checked={applyIcon} onChange={(e) => setApplyIcon(e.currentTarget.checked)} /> 小图标
              </label>
              <select class="fs-select" style={{ flex: 1, minWidth: 84 }} value={iconShape} onChange={(e) => setIconShape(e.currentTarget.value)}>
                {Object.entries(SHAPE_CN).map(([k, cn]) => <option key={k} value={k}>{cn}</option>)}
              </select>
              <select class="fs-select" style={{ width: 68, flexShrink: 0 }} value={iconColor} onChange={(e) => setIconColor(e.currentTarget.value)}>
                {Object.entries(EFFECT_COLOR_CN).map(([k, cn]) => <option key={k} value={k}>{cn}</option>)}
              </select>
            </div>
            <div style={{ display: 'flex', gap: 5, alignItems: 'center', minWidth: 0 }}>
              <label style={{ fontSize: 12, whiteSpace: 'nowrap', display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                <input type="checkbox" checked={applyBeam} onChange={(e) => setApplyBeam(e.currentTarget.checked)} /> 光柱
              </label>
              <select class="fs-select" style={{ flex: 1, minWidth: 68 }} value={beamColor} onChange={(e) => setBeamColor(e.currentTarget.value)}>
                {Object.entries(EFFECT_COLOR_CN).map(([k, cn]) => <option key={k} value={k}>{cn}</option>)}
              </select>
            </div>
          </div>
        </div>
      </div>
    </StudioDialog>
  );
}

/* ============================================================================
   2. Live Market Price & Stack Tier Planner (物价分档 & 通货堆叠规划器)
   ============================================================================ */

type PriceBucket = 't0' | 't1' | 't2' | 't3' | 'hide';

const BUCKET_META: Array<{
  id: PriceBucket;
  label: string;
  textColor: RgbaTuple;
  bgColor: RgbaTuple;
  borderColor: RgbaTuple;
  fontSize: number;
  iconColor: string;
  iconShape: string;
  beamColor: string;
  cue: string;
}> = [
  { id: 't0', label: 'T0 巅峰 / 神圣大货', textColor: [255, 0, 0, 255], bgColor: [255, 255, 255, 255], borderColor: [255, 0, 0, 255], fontSize: 45, iconColor: 'Red', iconShape: 'Star', beamColor: 'Red', cue: 'poe2lab_divine.mp3' },
  { id: 't1', label: 'T1 高价 / 预兆核心', textColor: [255, 215, 0, 255], bgColor: [44, 12, 14, 245], borderColor: [255, 215, 0, 255], fontSize: 42, iconColor: 'Yellow', iconShape: 'Diamond', beamColor: 'Yellow', cue: 'poe2lab_perfect_exalt.mp3' },
  { id: 't2', label: 'T2 混沌 / 常用收益', textColor: [255, 232, 168, 255], bgColor: [28, 22, 14, 240], borderColor: [218, 165, 32, 255], fontSize: 38, iconColor: 'Orange', iconShape: 'Circle', beamColor: 'Orange', cue: 'poe2lab_chaos.mp3' },
  { id: 't3', label: 'T3 崇高 / 做装通货', textColor: [230, 245, 255, 255], bgColor: [16, 22, 32, 235], borderColor: [56, 189, 248, 240], fontSize: 34, iconColor: 'Cyan', iconShape: 'Hexagon', beamColor: 'Cyan', cue: 'poe2lab_exalt.mp3' },
  { id: 'hide', label: '屏蔽隐藏', textColor: [160, 160, 160, 200], bgColor: [12, 12, 16, 200], borderColor: [80, 80, 90, 160], fontSize: 22, iconColor: 'Grey', iconShape: 'Circle', beamColor: 'White', cue: '' },
];

export function PriceTierPlanner({
  open,
  onClose,
  adapter,
  rules,
  voicePackId,
  onApplyRules,
}: {
  open: boolean;
  onClose: () => void;
  adapter: FilterStudioAdapter;
  rules: VisualFilterRule[];
  voicePackId: string;
  onApplyRules: (next: VisualFilterRule[], msg: string) => void;
}) {
  const [scope, setScope] = useState<'currency' | 'unique' | 'tablet'>('currency');
  const [search, setSearch] = useState('');
  const [t0Div, setT0Div] = useState(1.0);
  const [t1Div, setT1Div] = useState(0.15);
  const [t2Ex, setT2Ex] = useState(8);
  const [hideBelowEx, setHideBelowEx] = useState(1);
  const [enableStackRule, setEnableStackRule] = useState(true);
  const [stackShowMin, setStackShowMin] = useState(5);
  const [manualMap, setManualMap] = useState<Record<string, PriceBucket>>({});

  const c2e = adapter.d2c > 0 ? (adapter.d2e / adapter.d2c).toFixed(1) : '12.0';

  const scopedItems = useMemo(() => {
    const src: MarketPriceEntry[] = adapter.marketItems || [];
    return src
      .filter((it) => {
        const cat = (it.category || '').toLowerCase();
        if (scope === 'currency') return /currency|通货|omen|预兆|essence|精髓|催化剂|emotion|情感|rune|符文|soul/.test(cat);
        if (scope === 'unique') return /unique|暗金|传奇/.test(cat);
        return /tablet|碑牌|expedition|炸坟|waystone|引路石|fragment|碎片|key|钥匙/.test(cat);
      })
      .sort((a, b) => (b.exalted || 0) - (a.exalted || 0));
  }, [adapter.marketItems, scope]);

  const classify = (it: MarketPriceEntry): PriceBucket => {
    if (manualMap[it.name_en]) return manualMap[it.name_en];
    if (it.name_en === 'Mirror of Kalandra' || it.name_en === 'Divine Orb' || it.divine >= t0Div) return 't0';
    if (it.divine >= t1Div) return 't1';
    if (it.exalted >= t2Ex) return 't2';
    if (it.exalted < hideBelowEx && hideBelowEx > 0) return 'hide';
    return 't3';
  };

  const buckets = useMemo(() => {
    const out: Record<PriceBucket, MarketPriceEntry[]> = { t0: [], t1: [], t2: [], t3: [], hide: [] };
    for (const it of scopedItems) out[classify(it)].push(it);
    return out;
  }, [scopedItems, manualMap, t0Div, t1Div, t2Ex, hideBelowEx]);

  const filteredList = useMemo(() => {
    const q = search.trim().toLowerCase();
    return scopedItems
      .filter((it) => !q || it.name_cn.toLowerCase().includes(q) || it.name_en.toLowerCase().includes(q))
      .slice(0, 80);
  }, [scopedItems, search]);

  function applyToFilter() {
    const tagPrefix = `[物价规划:${scope}]`;
    const kept = rules.filter((r) => !r.comment.startsWith(tagPrefix));
    const generated: VisualFilterRule[] = [];
    const catId = scope === 'unique' ? 'uniques' : scope === 'tablet' ? 'waystones' : 'currency';

    for (const meta of BUCKET_META) {
      const list = buckets[meta.id];
      if (!list.length) continue;
      const bases = Array.from(new Set(list.map((x) => x.name_en)));
      if (meta.id === 'hide') {
        if (enableStackRule && scope === 'currency' && stackShowMin >= 2) {
          generated.push({
            id: nextRuleId('prc'),
            action: 'Show',
            enabled: true,
            continueFlow: false,
            category: catId,
            group: '物价规划 · 堆叠放行',
            title: `低价通货堆叠 ≥${stackShowMin} 显示`,
            comment: `${tagPrefix} 低价通货堆叠放行`,
            leadingComments: [],
            conditions: { baseTypes: bases, baseTypeExact: true, stackSize: { op: '>=', value: stackShowMin }, rawExtraConditions: [] },
            style: { textColor: [215, 224, 240, 255], bgColor: [18, 20, 28, 230], borderColor: [120, 140, 165, 220], fontSize: 32 },
          });
        }
        generated.push({
          id: nextRuleId('prc'),
          action: 'Hide',
          enabled: true,
          continueFlow: false,
          category: catId,
          group: '物价规划 · 屏蔽低价',
          title: `屏蔽低价${scope === 'unique' ? '暗金' : scope === 'tablet' ? '碑牌' : '通货'} (${bases.length} 项)`,
          comment: `${tagPrefix} ${meta.label}`,
          leadingComments: [],
          conditions: { baseTypes: bases, baseTypeExact: true, ...(scope === 'unique' ? { rarity: { op: '==', value: 'Unique' } } : {}), rawExtraConditions: [] },
          style: { fontSize: 22 },
        });
      } else {
            const scopeCue =
              scope === 'unique'
                ? meta.id === 't0'
                  ? 'poe2lab_unique_t0.mp3'
                  : meta.id === 't1'
                  ? 'poe2lab_unique_high.mp3'
                  : meta.id === 't2'
                  ? 'poe2lab_unique_mid.mp3'
                  : 'poe2lab_unique_low.mp3'
                : scope === 'tablet'
                ? meta.id === 't0'
                  ? 'poe2lab_tablet_unique.mp3'
                  : meta.id === 't1'
                  ? 'poe2lab_tablet_high.mp3'
                  : meta.id === 't2'
                  ? 'poe2lab_tablet.mp3'
                  : 'poe2lab_fragment.mp3'
                : meta.cue;
            generated.push({
          id: nextRuleId('prc'),
          action: 'Show',
          enabled: true,
          continueFlow: false,
          category: catId,
          group: `物价规划 · ${meta.label}`,
          title: `${meta.label} (${bases.length} 项)`,
          comment: `${tagPrefix} ${meta.label}`,
          leadingComments: [],
          conditions: { baseTypes: bases, baseTypeExact: true, ...(scope === 'unique' ? { rarity: { op: '==', value: 'Unique' } } : {}), rawExtraConditions: [] },
          style: {
            textColor: [...meta.textColor],
            bgColor: [...meta.bgColor],
            borderColor: [...meta.borderColor],
            fontSize: meta.fontSize,
            minimapIcon: { enabled: true, size: meta.id === 't0' ? 0 : 1, color: meta.iconColor, shape: meta.iconShape },
            playEffect: { enabled: true, color: meta.beamColor, temp: meta.id === 't2' || meta.id === 't3' },
            customSound: scopeCue ? { enabled: true, path: `PoE2Lab_${voicePackId}/${scopeCue}`, volume: 260, optional: true } : undefined,
          },
        });
      }
    }

    onApplyRules([...generated, ...kept], `已按${adapter.realm === 'cn' ? '腾讯国服实盘' : '国际服实时'}物价生成 ${generated.length} 条分档规则！`);
    onClose();
  }

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="💰 实时物价分档 & 通货堆叠规划器"
      subtitle={`已接入${adapter.realm === 'cn' ? '腾讯国服实盘均价' : '国际服实时行情'}：1神圣 = ${Math.round(adapter.d2e)}崇高 · 1混沌 = ${c2e}崇高（共 ${scopedItems.length} 项可分档）`}
      width={1000}
      footer={
        <>
          <button type="button" class="fs-btn" onClick={() => setManualMap({})}>重置手动微调</button>
          <button type="button" class="fs-btn fs-btn-gold" disabled={scopedItems.length === 0} onClick={applyToFilter}>
            ⚡ 应用实时物价分档到过滤器
          </button>
        </>
      }
    >
      {/* Scope tabs + Threshold inputs */}
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', alignItems: 'center' }}>
        <div class="fs-seg">
          <button type="button" class={`fs-seg-btn ${scope === 'currency' ? 'active' : ''}`} onClick={() => setScope('currency')}>通货与预兆</button>
          <button type="button" class={`fs-seg-btn ${scope === 'unique' ? 'active' : ''}`} onClick={() => setScope('unique')}>暗金传奇</button>
          <button type="button" class={`fs-seg-btn ${scope === 'tablet' ? 'active' : ''}`} onClick={() => setScope('tablet')}>碑牌与门票</button>
        </div>

        <div class="fs-toolbar-group" style={{ fontSize: 11.5 }}>
          <span>T0 ≥</span>
          <input class="fs-input" type="number" step="0.1" style={{ width: 68 }} value={t0Div} onInput={(e) => setT0Div(Number(e.currentTarget.value) || 1)} />
          <span>神圣 · T1 ≥</span>
          <input class="fs-input" type="number" step="0.05" style={{ width: 72 }} value={t1Div} onInput={(e) => setT1Div(Number(e.currentTarget.value) || 0.1)} />
          <span>神圣 · T2 ≥</span>
          <input class="fs-input" type="number" style={{ width: 66 }} value={t2Ex} onInput={(e) => setT2Ex(Number(e.currentTarget.value) || 5)} />
          <span>崇高 · 隐藏 &lt;</span>
          <input class="fs-input" type="number" style={{ width: 62 }} value={hideBelowEx} onInput={(e) => setHideBelowEx(Number(e.currentTarget.value) || 0)} />
          <span>崇高</span>
        </div>
      </div>

      {scope === 'currency' && (
        <div class="fs-notice" style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 5, cursor: 'pointer', color: 'var(--fs-text)' }}>
            <input type="checkbox" checked={enableStackRule} onChange={(e) => setEnableStackRule(e.currentTarget.checked)} />
            <strong>启用堆叠放行保护：</strong>
          </label>
          <span>低于屏蔽线的低价通货，当单堆掉落数量 ≥</span>
          <input class="fs-input" type="number" min={2} max={50} style={{ width: 56, height: 24 }} value={stackShowMin} onInput={(e) => setStackShowMin(Math.max(2, Number(e.currentTarget.value) || 5))} />
          <span>时自动放行显示，不错过成堆小通货！</span>
        </div>
      )}

      <div class="fs-planner-2col">
        {/* Left: Searchable item list with quick tier select */}
        <div class="fs-card" style={{ padding: 8, maxHeight: 380, overflowY: 'auto' }}>
          <input class="fs-input" placeholder="搜索物品中文或英文名调整档位..." value={search} onInput={(e) => setSearch(e.currentTarget.value)} />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4, overflowY: 'auto' }}>
            {filteredList.map((it) => {
              const curB = classify(it);
              const priceLbl = it.divine >= 0.9 ? `${it.divine.toFixed(1)} 神圣` : `${Math.round(it.exalted)} 崇高`;
              return (
                <div
                  key={it.name_en}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                    padding: '5px 8px',
                    borderRadius: 6,
                    background: 'rgba(255,255,255,0.025)',
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div style={{ fontSize: 12, fontWeight: 600 }}>{it.name_cn}</div>
                    <div style={{ fontSize: 10.5, color: 'var(--fs-text-3)' }}>{it.name_en}</div>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                    <span style={{ fontSize: 11.5, color: 'var(--fs-gold)', fontWeight: 700, fontVariantNumeric: 'tabular-nums' }}>{priceLbl}</span>
                    <select
                      class="fs-select"
                      style={{ height: 24, width: 88, fontSize: 11 }}
                      value={curB}
                      onChange={(e) => setManualMap((p) => ({ ...p, [it.name_en]: e.currentTarget.value as PriceBucket }))}
                    >
                      <option value="t0">T0 巅峰</option>
                      <option value="t1">T1 高价</option>
                      <option value="t2">T2 混沌</option>
                      <option value="t3">T3 常规</option>
                      <option value="hide">隐藏</option>
                    </select>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Right: Bucket Summary Cards */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 380, overflowY: 'auto' }}>
          {BUCKET_META.map((meta) => {
            const list = buckets[meta.id];
            return (
              <div key={meta.id} class="fs-card" style={{ padding: 9 }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                  <span
                    class="fs-drop-plate"
                    style={{
                      color: rgbaCss(meta.textColor),
                      backgroundColor: rgbaCss(meta.bgColor),
                      borderColor: rgbaCss(meta.borderColor),
                      fontSize: 12,
                      padding: '2px 9px',
                    }}
                  >
                    {meta.label}
                  </span>
                  <strong style={{ fontSize: 12, color: 'var(--fs-gold)' }}>{list.length} 项</strong>
                </div>
                <div class="fs-chip-list" style={{ marginTop: 4 }}>
                  {list.slice(0, 12).map((it) => (
                    <span key={it.name_en} class="fs-chip" style={{ fontSize: 11, padding: '2px 6px' }}>
                      {it.name_cn}
                      <span style={{ opacity: 0.65 }}>
                        {it.divine >= 0.9 ? `${it.divine.toFixed(1)}D` : `${Math.round(it.exalted)}E`}
                      </span>
                    </span>
                  ))}
                  {list.length > 12 && <span style={{ fontSize: 11, color: 'var(--fs-text-3)' }}>...等共 {list.length} 项</span>}
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </StudioDialog>
  );
}

/* ============================================================================
   3. Visual Equipment Base Planner (装备底材可视化规划器)
   ============================================================================ */

const EQUIP_TABS = [
  { id: 'bow', label: '弓与战弩', match: /弓|弩|箭袋/ },
  { id: '1h', label: '单手武器', match: /单手|匕首|战矛|爪|连枷|陷阱/ },
  { id: '2h', label: '双手武器', match: /双手|节杖|魔符/ },
  { id: 'caster', label: '法杖权杖', match: /法杖|长杖|权杖|法器/ },
  { id: 'chest', label: '胸甲', match: /护甲|胸甲/ },
  { id: 'helm', label: '头盔', match: /头盔/ },
  { id: 'gloves', label: '手套', match: /手套/ },
  { id: 'boots', label: '鞋子', match: /鞋子/ },
  { id: 'acc', label: '盾牌与饰品', match: /盾|戒指|项链|腰带|咒符/ },
  { id: 'flask_jewel', label: '药剂与珠宝', match: /药剂|珠宝/ },
];

export function EquipmentBasePlanner({
  open,
  onClose,
  catalog,
  rules,
  voicePackId,
  onApplyRules,
}: {
  open: boolean;
  onClose: () => void;
  catalog: StudioCatalog;
  rules: VisualFilterRule[];
  voicePackId: string;
  onApplyRules: (next: VisualFilterRule[], msg: string) => void;
}) {
  const [tab, setTab] = useState('bow');
  const [search, setSearch] = useState('');
  const [minReqLv, setMinReqLv] = useState(65);
  const [selectedBases, setSelectedBases] = useState<string[]>(['Gemini Bow', 'Dualstring Bow', 'Stellar Amulet', 'Heavy Belt']);

  // Target rule scopes to generate/sync
  const [genHighIlvl, setGenHighIlvl] = useState(true);
  const [highIlvlMin, setHighIlvlMin] = useState(81);
  const [genExceptional, setGenExceptional] = useState(true);
  const [genUnidT4, setGenUnidT4] = useState(true);
  const [genHideOtherNonUnique, setGenHideOtherNonUnique] = useState(false);

  const curTabMeta = EQUIP_TABS.find((t) => t.id === tab) || EQUIP_TABS[0];

  const visibleBases = useMemo(() => {
    const q = search.trim();
    return catalog.bases
      .filter((b) => curTabMeta.match.test(b.category || ''))
      .filter((b) => (b.req_level || 0) >= minReqLv)
      .filter((b) => !q || fuzzyMatchText(b.name_cn, q) || fuzzyMatchText(b.name_en, q))
      .sort((a, b) => (b.req_level || 0) - (a.req_level || 0));
  }, [catalog.bases, curTabMeta, minReqLv, search]);

  const toggleBase = (en: string) =>
    setSelectedBases((p) => (p.includes(en) ? p.filter((x) => x !== en) : [...p, en]));

  function applyEquipmentPlan() {
    if (!selectedBases.length) return;
    const tagPrefix = '[装备底材规划]';
    const kept = rules.filter((r) => !r.comment.startsWith(tagPrefix));
    const added: VisualFilterRule[] = [];

    if (genExceptional) {
      added.push({
        id: nextRuleId('eq'),
        action: 'Show',
        enabled: true,
        continueFlow: false,
        category: 'equipment',
        group: '装备底材规划 · 卓越品质',
        title: `自选卓越多孔/高品质底材 (${selectedBases.length} 项)`,
        comment: `${tagPrefix} 卓越多孔与高品质底材`,
        leadingComments: [],
        conditions: {
          baseTypes: [...selectedBases],
          baseTypeExact: true,
          rarity: { op: '<=', value: 'Rare' },
          quality: { op: '>=', value: 15 },
          rawExtraConditions: [],
        },
        style: {
          textColor: [160, 245, 255, 255],
          bgColor: [10, 32, 54, 248],
          borderColor: [56, 208, 255, 255],
          fontSize: 41,
          minimapIcon: { enabled: true, size: 0, color: 'Cyan', shape: 'Pentagon' },
          playEffect: { enabled: true, color: 'Cyan', temp: false },
          customSound: { enabled: true, path: `PoE2Lab_${voicePackId}/poe2lab_base_82.mp3`, volume: 260, optional: true },
        },
      });
    }

    if (genHighIlvl) {
      added.push({
        id: nextRuleId('eq'),
        action: 'Show',
        enabled: true,
        continueFlow: false,
        category: 'equipment',
        group: '装备底材规划 · 高物等白胚',
        title: `自选 iLvl≥${highIlvlMin} 毕业做装底材 (${selectedBases.length} 项)`,
        comment: `${tagPrefix} 高物等做装底材`,
        leadingComments: [],
        conditions: {
          baseTypes: [...selectedBases],
          baseTypeExact: true,
          rarity: { op: '<=', value: 'Rare' },
          itemLevel: { op: '>=', value: highIlvlMin },
          rawExtraConditions: [],
        },
        style: {
          textColor: [255, 245, 200, 255],
          bgColor: [24, 30, 48, 242],
          borderColor: [230, 184, 106, 255],
          fontSize: 38,
          minimapIcon: { enabled: true, size: 1, color: 'Blue', shape: 'Hexagon' },
          playEffect: { enabled: true, color: 'Blue', temp: true },
        },
      });
    }

    if (genUnidT4) {
      added.push({
        id: nextRuleId('eq'),
        action: 'Show',
        enabled: true,
        continueFlow: false,
        category: 'equipment',
        group: '装备底材规划 · 高阶未鉴定',
        title: `自选未鉴定 T4–T5 稀有装备 (${selectedBases.length} 项)`,
        comment: `${tagPrefix} 未鉴定高阶稀有装备`,
        leadingComments: [],
        conditions: {
          baseTypes: [...selectedBases],
          baseTypeExact: true,
          rarity: { op: '==', value: 'Rare' },
          unidentifiedItemTier: { op: '>=', value: 4 },
          rawExtraConditions: [],
        },
        style: {
          textColor: [255, 232, 128, 255],
          bgColor: [42, 22, 54, 245],
          borderColor: [192, 132, 252, 255],
          fontSize: 40,
          minimapIcon: { enabled: true, size: 1, color: 'Purple', shape: 'Diamond' },
          playEffect: { enabled: true, color: 'Purple', temp: true },
        },
      });
    }

    const tailHide: VisualFilterRule[] = genHideOtherNonUnique
      ? [
          {
            id: nextRuleId('eq'),
            action: 'Hide',
            enabled: true,
            continueFlow: false,
            category: 'equipment',
            group: '装备底材规划 · 屏蔽杂装',
            title: '屏蔽其余非传奇普通/魔法装备 (区域≥65)',
            comment: `${tagPrefix} 屏蔽非自选白蓝装`,
            leadingComments: [],
            conditions: { rarity: { op: '<=', value: 'Magic' }, areaLevel: { op: '>=', value: 65 }, rawExtraConditions: [] },
            style: { fontSize: 20 },
          },
        ]
      : [];

    onApplyRules([...added, ...kept, ...tailHide], `已将 ${selectedBases.length} 项自选毕业底材同步生成 ${added.length + tailHide.length} 条联动规则！`);
    onClose();
  }

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="⚔ 装备底材可视化规划器（一次选底材，多条规则联动生效）"
      subtitle={`已内置 ${catalog.bases.length} 项 PoE2 1.0 全量装备底材，按品类与需求等级可视化多选`}
      width={980}
      footer={
        <>
          <span style={{ fontSize: 12, color: 'var(--fs-gold)' }}>已勾选毕业底材：{selectedBases.length} 项</span>
          <div class="fs-toolbar-group">
            <button type="button" class="fs-btn" onClick={() => setSelectedBases([])}>清空已选</button>
            <button type="button" class="fs-btn fs-btn-gold" disabled={!selectedBases.length} onClick={applyEquipmentPlan}>
              同步所选底材到过滤规则
            </button>
          </div>
        </>
      }
    >
      <div class="fs-chip-list">
        {EQUIP_TABS.map((t) => (
          <button key={t.id} type="button" class={`fs-chip ${tab === t.id ? 'active' : ''}`} onClick={() => setTab(t.id)}>
            {t.label}
          </button>
        ))}
      </div>

      <div class="fs-planner-2col">
        <div class="fs-card" style={{ padding: 10, maxHeight: 390, overflowY: 'auto' }}>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
            <input class="fs-input" style={{ flex: 1 }} placeholder="搜索本类底材中文或英文名..." value={search} onInput={(e) => setSearch(e.currentTarget.value)} />
            <span style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>需求等级 ≥</span>
            <input class="fs-input" type="number" min={0} max={85} style={{ width: 56 }} value={minReqLv} onInput={(e) => setMinReqLv(Number(e.currentTarget.value) || 0)} />
            <button
              type="button"
              class="fs-btn fs-btn-sm fs-btn-cyan"
              onClick={() => setSelectedBases((p) => Array.from(new Set([...p, ...visibleBases.map((b) => b.name_en)])))}
            >
              全选本页 ({visibleBases.length})
            </button>
          </div>

          <div class="fs-chip-list" style={{ overflowY: 'auto', marginTop: 4 }}>
            {visibleBases.map((b) => {
              const on = selectedBases.includes(b.name_en);
              return (
                <button
                  key={b.name_en}
                  type="button"
                  class={`fs-chip ${on ? 'active' : ''}`}
                  title={`${b.name_en} (需求 Lv.${b.req_level})`}
                  onClick={() => toggleBase(b.name_en)}
                >
                  <span>{on ? '✓ ' : ''}{b.name_cn}</span>
                  <span style={{ fontSize: 10, opacity: 0.65 }}>Lv{b.req_level}</span>
                </button>
              );
            })}
            {visibleBases.length === 0 && (
              <div class="fs-notice" style={{ width: '100%' }}>调低「需求等级」即可查看更多过渡底材。</div>
            )}
          </div>
        </div>

        <div class="fs-card" style={{ gap: 10 }}>
          <div class="fs-card-title">勾选需要联动生成的装备规则</div>
          <label class="fs-cond-check on">
            <input type="checkbox" checked={genExceptional} onChange={(e) => setGenExceptional(e.currentTarget.checked)} />
            <span>卓越高品质（品质 ≥15%）高亮 + 青色五边形图标与女声</span>
          </label>
          <div class="fs-cond-check on" style={{ justifyContent: 'space-between' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: 6, cursor: 'pointer' }}>
              <input type="checkbox" checked={genHighIlvl} onChange={(e) => setGenHighIlvl(e.currentTarget.checked)} />
              <span>高物等毕业白胚高亮（物等 ≥）</span>
            </label>
            <input class="fs-input" type="number" min={60} max={85} style={{ width: 58, height: 24 }} value={highIlvlMin} onInput={(e) => setHighIlvlMin(Number(e.currentTarget.value) || 81)} />
          </div>
          <label class="fs-cond-check on">
            <input type="checkbox" checked={genUnidT4} onChange={(e) => setGenUnidT4(e.currentTarget.checked)} />
            <span>未鉴定 4–5 阶高词缀保底稀有装紫色高亮</span>
          </label>
          <label class={`fs-cond-check ${genHideOtherNonUnique ? 'on' : ''}`}>
            <input type="checkbox" checked={genHideOtherNonUnique} onChange={(e) => setGenHideOtherNonUnique(e.currentTarget.checked)} />
            <span>一键屏蔽其余非传奇白蓝杂装（进异界区域 ≥65）</span>
          </label>

          <div class="fs-card-title" style={{ marginTop: 4 }}>已选清单预览 ({selectedBases.length})</div>
          <div class="fs-chip-list" style={{ maxHeight: 120, overflowY: 'auto' }}>
            {selectedBases.map((en) => (
              <span key={en} class="fs-chip active" style={{ fontSize: 11 }}>
                {catalog.enToCn[en] || en}
                <button type="button" class="fs-chip-rm" onClick={() => toggleBase(en)}>×</button>
              </span>
            ))}
          </div>
        </div>
      </div>
    </StudioDialog>
  );
}

/* ============================================================================
   4. PoE2 1.0 Mod Group Selector (词缀组选择器 · 联动 19,940 词缀百科)
   ============================================================================ */

const MOD_SLOTS = [
  ['Boots_dex', '鞋子'],
  ['Gloves_str_dex', '手套'],
  ['Body_Armours_str_dex', '胸甲'],
  ['Helmets_int', '头盔'],
  ['Bows', '弓类'],
  ['Crossbows', '战弩'],
  ['Wands', '法杖'],
  ['Quarterstaves', '节杖'],
  ['Spears', '战矛'],
  ['Amulets', '项链'],
  ['Rings', '戒指'],
  ['Belts', '腰带'],
  ['Foci', '法器'],
  ['Quivers', '箭袋'],
];

export function ModGroupSelector({
  open,
  onClose,
  adapter,
  initialMods,
  initialOp,
  initialCount,
  onApply,
}: {
  open: boolean;
  onClose: () => void;
  adapter: FilterStudioAdapter;
  initialMods: string[];
  initialOp: CompareOp;
  initialCount: number;
  onApply: (mods: string[], op: CompareOp, count: number) => void;
}) {
  const [slot, setSlot] = useState('Boots_dex');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(false);
  const [items, setItems] = useState<ModOptionItem[]>([]);
  const [picked, setPicked] = useState<string[]>(initialMods);
  const [op, setOp] = useState<CompareOp>(initialOp);
  const [count, setCount] = useState(initialCount);

  useEffect(() => {
    if (!open) return;
    setPicked(initialMods);
    setOp(initialOp);
    setCount(initialCount);
  }, [open]);

  useEffect(() => {
    if (!open) return;
    let alive = true;
    setLoading(true);
    adapter
      .queryAffixMods(slot, search)
      .then((res) => {
        if (alive) setItems(res);
      })
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [open, slot, search]);

  const prefixes = items.filter((m) => m.affixType === 'prefix');
  const suffixes = items.filter((m) => m.affixType === 'suffix');

  const toggleMod = (name: string) =>
    setPicked((p) => (p.includes(name) ? p.filter((x) => x !== name) : [...p, name]));

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="🏷 PoE2 1.0 词缀组选择器 (HasExplicitMod)"
      subtitle="按装备部位浏览前/后缀词缀池，勾选后直接写入当前规则的词缀匹配条件"
      width={940}
      footer={
        <>
          <div class="fs-toolbar-group" style={{ fontSize: 12 }}>
            <span>命中数量</span>
            <select class="fs-select" style={{ width: 66 }} value={op} onChange={(e) => setOp(e.currentTarget.value as CompareOp)}>
              <option value=">=">&gt;=</option>
              <option value="==">==</option>
              <option value="<=">&lt;=</option>
            </select>
            <input class="fs-input" type="number" min={1} max={6} style={{ width: 56 }} value={count} onInput={(e) => setCount(Math.max(1, Number(e.currentTarget.value) || 1))} />
            <span style={{ color: 'var(--fs-gold)' }}>· 已选 {picked.length} 条词缀</span>
          </div>
          <button
            type="button"
            class="fs-btn fs-btn-gold"
            onClick={() => {
              onApply(picked, op, count);
              onClose();
            }}
          >
            写入当前规则
          </button>
        </>
      }
    >
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
        {MOD_SLOTS.map(([slug, label]) => (
          <button key={slug} type="button" class={`fs-chip ${slot === slug ? 'active' : ''}`} onClick={() => setSlot(slug)}>
            {label}
          </button>
        ))}
      </div>

      <input
        class="fs-input"
        placeholder="搜索中文词缀文本（如 移动速度、最大生命、近战技能、攻击速度、混沌抗性）..."
        value={search}
        onInput={(e) => setSearch(e.currentTarget.value)}
      />

      {loading ? (
        <div class="fs-notice">正在检索 PoE2 1.0 离线词缀池...</div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10, maxHeight: 360, overflowY: 'auto' }}>
          {[
            ['前缀词缀 (Prefix)', prefixes],
            ['后缀词缀 (Suffix)', suffixes],
          ].map(([title, list]) => (
            <div key={title as string} class="fs-card" style={{ padding: 8 }}>
              <div class="fs-card-title">{title as string} ({(list as ModOptionItem[]).length})</div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                {(list as ModOptionItem[]).slice(0, 60).map((m) => {
                  const on = picked.includes(m.name);
                  return (
                    <div
                      key={m.id}
                      role="checkbox"
                      aria-checked={on}
                      tabIndex={0}
                      class={`fs-cond-check ${on ? 'on' : ''}`}
                      style={{ justifyContent: 'space-between', padding: '5px 8px' }}
                      onClick={() => toggleMod(m.name)}
                      onKeyDown={(e) => {
                        if (e.key === ' ' || e.key === 'Enter') {
                          e.preventDefault();
                          toggleMod(m.name);
                        }
                      }}
                    >
                      <span style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                        <input
                          type="checkbox"
                          checked={on}
                          tabIndex={-1}
                          onClick={(e) => e.stopPropagation()}
                          onChange={() => toggleMod(m.name)}
                        />
                        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{m.text}</span>
                      </span>
                      <span style={{ fontSize: 10.5, opacity: 0.65, flexShrink: 0 }}>{m.name}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </StudioDialog>
  );
}
