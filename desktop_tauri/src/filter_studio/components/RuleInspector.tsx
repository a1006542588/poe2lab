import { useMemo, useState } from 'preact/hooks';
import {
  CONDITION_FIELD_SPECS,
  CURATED_PALETTE_SWATCHES,
  DEFAULT_BUILTIN_SOUNDS,
  DEFAULT_CLASSES,
  DEFAULT_VOICE_CUES,
  EFFECT_COLOR_CN,
  fuzzyMatchText,
  pickDefaultVoiceCueForRule,
  playBuiltinSoundSynth,
  RARITY_CN_MAP,
  SHAPE_CN,
} from '../catalogData';
import { translateNameToCn, translateNameToEn } from '../filterAst';
import { GroundBannerPreview, MinimapGlyph } from './GroundBannerPreview';
import type {
  CompareOp,
  CustomSoundEntry,
  FilterConditions,
  FilterStyle,
  NumericCondition,
  RgbaTuple,
  StudioCatalog,
  VisualFilterRule,
} from '../types';

const VOICE_PACKS = [
  { id: 'xinglan_sweet', name: '星岚 · 元气甜妹' },
  { id: 'feiyue_mature', name: '绯月 · 温柔御姐' },
  { id: 'shuangyu_anchor', name: '霜语 · 清冷女播' },
  { id: 'nuomi_cute', name: '糯米 · 软萌甜声' },
  { id: 'beibei_dongbei', name: '北北 · 俏皮东北妹' },
];

const VOICE_CATEGORIES: Record<string, string> = {
  currency: '通货',
  unique: '暗金',
  omen: '预兆',
  jewel: '珠宝',
  gem: '宝石',
  atlas: '异界',
  crafting: '做装',
  exceptional: '卓越',
  gear: '装备',
  league: '赛季机制',
  trial: '试炼',
  misc: '其他',
};

const QUICK_BOX_SIZES = [
  { label: '小框 26', size: 26 },
  { label: '中框 34', size: 34 },
  { label: '大框 40', size: 40 },
  { label: '超大 45', size: 45 },
] as const;

const OPS: CompareOp[] = ['>=', '<=', '==', '>', '<'];
const SHAPES = Object.keys(SHAPE_CN);
const COLORS = Object.keys(EFFECT_COLOR_CN);

function tupleToHex(c?: RgbaTuple): string {
  const [r, g, b] = c || [230, 184, 106, 255];
  return '#' + [r, g, b].map((x) => Math.max(0, Math.min(255, x)).toString(16).padStart(2, '0')).join('');
}

function hexToTuple(hex: string, alpha: number): RgbaTuple {
  const h = hex.replace('#', '');
  const r = parseInt(h.slice(0, 2), 16) || 0;
  const g = parseInt(h.slice(2, 4), 16) || 0;
  const b = parseInt(h.slice(4, 6), 16) || 0;
  return [r, g, b, Math.max(0, Math.min(255, alpha))];
}

interface RuleInspectorProps {
  rule: VisualFilterRule;
  ruleIndex: number;
  totalRules: number;
  catalog: StudioCatalog;
  voicePackId: string;
  customSounds: CustomSoundEntry[];
  hasCopiedStyle: boolean;
  onChangeRule: (next: VisualFilterRule) => void;
  onMoveRule: (delta: -1 | 1) => void;
  onDuplicateRule: () => void;
  onDeleteRule: () => void;
  onCopyStyle: () => void;
  onPasteStyle: () => void;
  onApplyGroupFontSize?: (group: string, fontSize: number) => void;
  onApplyGroupSound?: (group: string, style: FilterStyle) => void;
  onOpenConditions: () => void;
  onOpenCodeView: () => void;
  onOpenModSelector: () => void;
  onVoicePackChange: (packId: string) => void;
  onAuditionVoice: (packId: string, cueId: string) => void;
  onImportCustomSound?: () => Promise<CustomSoundEntry | null>;
  onDeleteCustomSound?: (filename: string) => Promise<void>;
  onAuditionCustomSound?: (filename: string) => void;
}

export function RuleInspector({
  rule,
  ruleIndex,
  totalRules,
  catalog,
  voicePackId,
  customSounds,
  hasCopiedStyle,
  onChangeRule,
  onMoveRule,
  onDuplicateRule,
  onDeleteRule,
  onCopyStyle,
  onPasteStyle,
  onApplyGroupFontSize,
  onApplyGroupSound,
  onOpenConditions,
  onOpenCodeView,
  onOpenModSelector,
  onVoicePackChange,
  onAuditionVoice,
  onImportCustomSound,
  onDeleteCustomSound,
  onAuditionCustomSound,
}: RuleInspectorProps) {
  const [baseSearch, setBaseSearch] = useState('');
  const [classSearch, setClassSearch] = useState('');
  const [bulkBaseOpen, setBulkBaseOpen] = useState(false);
  const [bulkBaseDraft, setBulkBaseDraft] = useState('');
  const [activeColorField, setActiveColorField] = useState<'textColor' | 'bgColor' | 'borderColor'>('bgColor');
  const [voiceCatFilter, setVoiceCatFilter] = useState('');
  const [voiceQuery, setVoiceQuery] = useState('');
  const [importingAudio, setImportingAudio] = useState(false);

  const patchCond = (patch: Partial<FilterConditions>) =>
    onChangeRule({ ...rule, conditions: { ...rule.conditions, ...patch } });

  const patchStyle = (patch: Partial<FilterStyle>) =>
    onChangeRule({ ...rule, style: { ...rule.style, ...patch } });

  const allClasses = useMemo(() => {
    const raw = catalog.classes.length ? catalog.classes : DEFAULT_CLASSES;
    const seenEn = new Set<string>();
    const seenCn = new Set<string>();
    return raw.filter((c) => {
      const enKey = c.en.trim().toLowerCase();
      const cnKey = c.cn.trim();
      if (!enKey || seenEn.has(enKey) || (cnKey && seenCn.has(cnKey))) return false;
      seenEn.add(enKey);
      if (cnKey) seenCn.add(cnKey);
      return true;
    });
  }, [catalog.classes]);
  const voiceCues = catalog.voiceCues.length ? catalog.voiceCues : DEFAULT_VOICE_CUES;
  const builtinSounds = catalog.builtinSounds.length ? catalog.builtinSounds : DEFAULT_BUILTIN_SOUNDS;

  const baseMatches = useMemo(() => {
    const q = baseSearch.trim();
    if (!q) return [];
    const seen = new Set<string>();
    const out: Array<{ en: string; cn: string; cat?: string }> = [];
    for (const b of catalog.bases) {
      if (fuzzyMatchText(b.name_en, q) || fuzzyMatchText(b.name_cn, q)) {
        if (!seen.has(b.name_en)) {
          seen.add(b.name_en);
          out.push({ en: b.name_en, cn: b.name_cn, cat: b.category });
          if (out.length >= 24) return out;
        }
      }
    }
    for (const [en, cn] of Object.entries(catalog.enToCn)) {
      if (fuzzyMatchText(en, q) || fuzzyMatchText(cn, q)) {
        if (!seen.has(en)) {
          seen.add(en);
          out.push({ en, cn });
          if (out.length >= 24) return out;
        }
      }
    }
    return out;
  }, [baseSearch, catalog]);

  const classMatches = useMemo(() => {
    const q = classSearch.trim();
    if (!q) return [];
    return allClasses
      .filter((c) => fuzzyMatchText(c.en, q) || fuzzyMatchText(c.cn, q))
      .slice(0, 16);
  }, [classSearch, allClasses]);

  const addBaseType = (raw: string) => {
    const en = translateNameToEn(raw, catalog);
    if (!en) return;
    const cur = rule.conditions.baseTypes || [];
    if (!cur.includes(en)) patchCond({ baseTypes: [...cur, en] });
    setBaseSearch('');
  };

  const addClass = (raw: string) => {
    const en = translateNameToEn(raw, catalog);
    if (!en) return;
    const cur = rule.conditions.classes || [];
    if (!cur.includes(en)) patchCond({ classes: [...cur, en] });
    setClassSearch('');
  };

  const numericSpecs = CONDITION_FIELD_SPECS.filter((s) => s.kind === 'numeric');
  const boolSpecs = CONDITION_FIELD_SPECS.filter((s) => s.kind === 'bool');
  const activeNumerics = numericSpecs.filter((s) => (rule.conditions as any)[s.key] !== undefined);
  const activeBools = boolSpecs.filter((s) => (rule.conditions as any)[s.key] !== undefined);

  const curCustomPath = rule.style.customSound?.path || '';
  const isCustomLocalAudio = Boolean(rule.style.customSound?.enabled && curCustomPath.startsWith('PoE2Lab_Custom/'));
  const isBundledVoiceAudio = Boolean(rule.style.customSound?.enabled && !isCustomLocalAudio);
  const isBuiltinAudio = Boolean(rule.style.alertSound?.enabled && !rule.style.customSound?.enabled);
  const curAudioMode: 'none' | 'builtin' | 'voice' | 'custom' = isCustomLocalAudio
    ? 'custom'
    : isBundledVoiceAudio
    ? 'voice'
    : isBuiltinAudio
    ? 'builtin'
    : 'none';

  const rulePackMatch = /^PoE2Lab_([a-z0-9_]+)[/\\]/.exec(curCustomPath);
  const ruleVoicePack =
    rulePackMatch && VOICE_PACKS.some((vp) => vp.id === rulePackMatch[1]) ? rulePackMatch[1] : voicePackId;
  const curCustomFile = curCustomPath.split(/[\\/]/).pop() || pickDefaultVoiceCueForRule(rule);
  const curCustomCueId = curCustomFile.replace(/\.mp3$/i, '');

  const filteredVoiceCues = useMemo(() => {
    const q = voiceQuery.trim().toLowerCase();
    return voiceCues.filter((vc) => {
      if (voiceCatFilter && vc.category !== voiceCatFilter) return false;
      if (!q) return true;
      return `${vc.label_cn} ${vc.id} ${vc.file} ${vc.tier || ''}`.toLowerCase().includes(q);
    });
  }, [voiceCues, voiceCatFilter, voiceQuery]);

  return (
    <section class="fs-inspector">
      {/* Top Rule Header Toolbar */}
      <div class="fs-insp-head">
        <div class="fs-toolbar-group">
          <button type="button" class="fs-btn fs-btn-sm fs-btn-gold" onClick={onOpenConditions}>
            ⚙ 添加/删除规则条件
          </button>
          <button type="button" class="fs-btn fs-btn-sm" onClick={onOpenCodeView}>
            {'</>'} 代码查看
          </button>
          <div class="fs-seg" role="group" aria-label="规则动作">
            <button
              type="button"
              class={`fs-seg-btn ${rule.action === 'Show' ? 'active-show' : ''}`}
              onClick={() => onChangeRule({ ...rule, action: 'Show' })}
            >
              显示
            </button>
            <button
              type="button"
              class={`fs-seg-btn ${rule.action === 'Hide' ? 'active-hide' : ''}`}
              onClick={() => onChangeRule({ ...rule, action: 'Hide' })}
            >
              隐藏
            </button>
            <button
              type="button"
              class={`fs-seg-btn ${rule.action === 'Minimal' ? 'active' : ''}`}
              onClick={() => onChangeRule({ ...rule, action: 'Minimal' })}
            >
              极简
            </button>
          </div>
          <div class="fs-seg" role="group" aria-label="启用状态">
            <button
              type="button"
              class={`fs-seg-btn ${rule.enabled ? 'active-show' : ''}`}
              onClick={() => onChangeRule({ ...rule, enabled: true })}
            >
              启用
            </button>
            <button
              type="button"
              class={`fs-seg-btn ${!rule.enabled ? 'active-hide' : ''}`}
              onClick={() => onChangeRule({ ...rule, enabled: false })}
            >
              禁用
            </button>
          </div>
        </div>

        <div class="fs-toolbar-group">
          <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, color: 'var(--fs-text-2)', cursor: 'pointer' }} title="匹配本规则后继续向下叠加后续样式规则 (Continue)">
            <input
              type="checkbox"
              checked={rule.continueFlow}
              onChange={(e) => onChangeRule({ ...rule, continueFlow: e.currentTarget.checked })}
            />
            <span>穿透叠加</span>
          </label>
          <button type="button" class="fs-btn fs-btn-sm" disabled={ruleIndex <= 0} onClick={() => onMoveRule(-1)} title="上移优先级">
            ↑
          </button>
          <button type="button" class="fs-btn fs-btn-sm" disabled={ruleIndex >= totalRules - 1} onClick={() => onMoveRule(1)} title="下移优先级">
            ↓
          </button>
          <button type="button" class="fs-btn fs-btn-sm" onClick={onDuplicateRule} title="复制此条规则">
            复制
          </button>
          <button type="button" class="fs-btn fs-btn-sm fs-btn-danger" onClick={onDeleteRule} title="删除此条规则">
            删除
          </button>
        </div>
      </div>

      {/* Scrollable Inspector Content */}
      <div class="fs-insp-scroll">
        {/* Rule Name + Group quick inputs */}
        <div style={{ display: 'grid', gridTemplateColumns: '1.3fr 0.9fr', gap: 8 }}>
          <input
            class="fs-input"
            value={rule.title}
            placeholder="规则中文名称（自动同步为注释）"
            onInput={(e) => onChangeRule({ ...rule, title: e.currentTarget.value, comment: `${rule.group} · ${e.currentTarget.value}` })}
          />
          <input
            class="fs-input"
            value={rule.group}
            placeholder="所属分层分组（如 T0 巅峰）"
            onInput={(e) => onChangeRule({ ...rule, group: e.currentTarget.value, comment: `${e.currentTarget.value} · ${rule.title}` })}
          />
        </div>

        {/* Live Wraeclast Terrain Banner Preview */}
        <GroundBannerPreview
          rule={rule}
          catalog={catalog}
          onCopyStyle={onCopyStyle}
          onPasteStyle={onPasteStyle}
          hasCopiedStyle={hasCopiedStyle}
        />

        {/* ===== ACTIVE CONDITIONS ===== */}
        {/* 1. BaseType Chip Editor */}
        {rule.conditions.baseTypes !== undefined && (
          <div class="fs-card">
            <div class="fs-card-head">
              <span class="fs-card-title">
                基底类型 (BaseType · {rule.conditions.baseTypes.length} 项)
              </span>
              <div class="fs-toolbar-group">
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, color: 'var(--fs-text-2)', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={Boolean(rule.conditions.baseTypeExact)}
                    onChange={(e) => patchCond({ baseTypeExact: e.currentTarget.checked })}
                  />
                  <span>精确匹配 (==)</span>
                </label>
                <button
                  type="button"
                  class="fs-btn fs-btn-sm"
                  onClick={() => {
                    setBulkBaseDraft((rule.conditions.baseTypes || []).join('\n'));
                    setBulkBaseOpen((v) => !v);
                  }}
                >
                  快速编辑
                </button>
                <button
                  type="button"
                  class="fs-btn fs-btn-sm"
                  onClick={() => navigator.clipboard?.writeText((rule.conditions.baseTypes || []).join('\n')).catch(() => {})}
                >
                  复制
                </button>
                <button type="button" class="fs-btn fs-btn-sm fs-btn-danger" onClick={() => patchCond({ baseTypes: undefined })}>
                  移除条件
                </button>
              </div>
            </div>

            <div class="fs-chip-list">
              {rule.conditions.baseTypes.map((bt) => {
                const cn = translateNameToCn(bt, catalog);
                return (
                  <span key={bt} class="fs-chip" title={bt}>
                    <span>{cn}</span>
                    {cn !== bt && <span style={{ fontSize: 10, opacity: 0.55 }}>{bt}</span>}
                    <button
                      type="button"
                      class="fs-chip-rm"
                      aria-label={`移除 ${cn}`}
                      onClick={() => patchCond({ baseTypes: (rule.conditions.baseTypes || []).filter((x) => x !== bt) })}
                    >
                      ×
                    </button>
                  </span>
                );
              })}
              {rule.conditions.baseTypes.length === 0 && (
                <span style={{ fontSize: 11.5, color: 'var(--fs-text-3)' }}>尚未添加底材，请在下方搜索中文或英文名添加</span>
              )}
            </div>

            <div style={{ display: 'flex', gap: 6 }}>
              <div class="fs-ac-wrap">
                <input
                  class="fs-input"
                  style={{ width: '100%' }}
                  value={baseSearch}
                  placeholder="+ 输入中文或英文物品名添加（如 神圣石、双子弓、重革腰带）..."
                  onInput={(e) => setBaseSearch(e.currentTarget.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && baseSearch.trim()) {
                      e.preventDefault();
                      addBaseType(baseMatches[0]?.en || baseSearch.trim());
                    }
                  }}
                />
                {baseMatches.length > 0 && (
                  <div class="fs-ac-list">
                    {baseMatches.map((m) => (
                      <button key={m.en} type="button" class="fs-ac-item" onClick={() => addBaseType(m.en)}>
                        <span>
                          <strong>{m.cn}</strong>
                          <span style={{ marginLeft: 6, fontSize: 11, color: 'var(--fs-text-3)' }}>{m.en}</span>
                        </span>
                        {m.cat && <span style={{ fontSize: 10.5, color: 'var(--fs-gold)' }}>{m.cat}</span>}
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <button type="button" class="fs-btn fs-btn-sm fs-btn-cyan" disabled={!baseSearch.trim()} onClick={() => addBaseType(baseSearch.trim())}>
                添加
              </button>
            </div>

            {bulkBaseOpen && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                <textarea
                  class="fs-textarea"
                  rows={4}
                  value={bulkBaseDraft}
                  placeholder="每行一个底材名（支持中文或英文，保存时自动规范为官盘英文）"
                  onInput={(e) => setBulkBaseDraft(e.currentTarget.value)}
                />
                <div style={{ display: 'flex', gap: 6, justifyContent: 'flex-end' }}>
                  <button type="button" class="fs-btn fs-btn-sm" onClick={() => setBulkBaseOpen(false)}>
                    取消
                  </button>
                  <button
                    type="button"
                    class="fs-btn fs-btn-sm fs-btn-gold"
                    onClick={() => {
                      const items = Array.from(
                        new Set(
                          bulkBaseDraft
                            .split(/[\r\n,，]+/)
                            .map((s) => translateNameToEn(s, catalog))
                            .filter(Boolean),
                        ),
                      );
                      patchCond({ baseTypes: items });
                      setBulkBaseOpen(false);
                    }}
                  >
                    覆盖应用 ({bulkBaseDraft.split(/[\r\n,，]+/).filter((s) => s.trim()).length} 项)
                  </button>
                </div>
              </div>
            )}
          </div>
        )}

        {/* 2. Class Chip Editor */}
        {rule.conditions.classes !== undefined && (
          <div class="fs-card">
            <div class="fs-card-head">
              <span class="fs-card-title">物品分类 (Class · {rule.conditions.classes.length} 项)</span>
              <div class="fs-toolbar-group">
                <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, color: 'var(--fs-text-2)', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={Boolean(rule.conditions.classExact)}
                    onChange={(e) => patchCond({ classExact: e.currentTarget.checked })}
                  />
                  <span>精确匹配</span>
                </label>
                <button type="button" class="fs-btn fs-btn-sm fs-btn-danger" onClick={() => patchCond({ classes: undefined })}>
                  移除条件
                </button>
              </div>
            </div>
            <div class="fs-chip-list">
              {rule.conditions.classes.map((cls) => (
                <span key={cls} class="fs-chip active" title={cls}>
                  <span>{translateNameToCn(cls, catalog)}</span>
                  <button
                    type="button"
                    class="fs-chip-rm"
                    onClick={() => patchCond({ classes: (rule.conditions.classes || []).filter((x) => x !== cls) })}
                  >
                    ×
                  </button>
                </span>
              ))}
            </div>
            <div style={{ display: 'flex', gap: 6 }}>
              <div class="fs-ac-wrap">
                <input
                  class="fs-input"
                  style={{ width: '100%' }}
                  value={classSearch}
                  placeholder="+ 搜索中文或英文分类（如 弓类、引路石、可堆叠通货、法器）..."
                  onInput={(e) => setClassSearch(e.currentTarget.value)}
                />
                {classMatches.length > 0 && (
                  <div class="fs-ac-list">
                    {classMatches.map((c) => (
                      <button key={c.en} type="button" class="fs-ac-item" onClick={() => addClass(c.en)}>
                        <span><strong>{c.cn}</strong></span>
                        <span style={{ fontSize: 11, color: 'var(--fs-text-3)' }}>{c.en}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <select
                class="fs-select"
                style={{ width: 160 }}
                value=""
                onChange={(e) => {
                  if (e.currentTarget.value) {
                    addClass(e.currentTarget.value);
                    e.currentTarget.value = '';
                  }
                }}
              >
                <option value="">快捷选择大类...</option>
                {allClasses.map((c) => (
                  <option key={c.en} value={c.en}>{c.cn}</option>
                ))}
              </select>
            </div>
          </div>
        )}

        {/* 3. Rarity */}
        {rule.conditions.rarity && (
          <div class="fs-card">
            <div class="fs-card-head">
              <span class="fs-card-title">稀有度 (Rarity)</span>
              <button type="button" class="fs-btn fs-btn-sm fs-btn-danger" onClick={() => patchCond({ rarity: undefined })}>
                移除条件
              </button>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
              <select
                class="fs-select"
                style={{ width: 78 }}
                value={rule.conditions.rarity.op}
                onChange={(e) => patchCond({ rarity: { ...rule.conditions.rarity!, op: e.currentTarget.value as CompareOp } })}
              >
                {OPS.map((o) => <option key={o} value={o}>{o}</option>)}
              </select>
              {(['Normal', 'Magic', 'Rare', 'Unique'] as const).map((rv) => (
                <button
                  key={rv}
                  type="button"
                  class={`fs-chip ${rule.conditions.rarity?.value === rv ? 'active' : ''}`}
                  onClick={() => patchCond({ rarity: { ...rule.conditions.rarity!, value: rv } })}
                >
                  {RARITY_CN_MAP[rv]}
                </button>
              ))}
            </div>
          </div>
        )}

        {/* 4. HasExplicitMod */}
        {rule.conditions.explicitMods !== undefined && (
          <div class="fs-card">
            <div class="fs-card-head">
              <span class="fs-card-title">显性词缀组 (HasExplicitMod)</span>
              <div class="fs-toolbar-group">
                <button type="button" class="fs-btn fs-btn-sm fs-btn-purple" onClick={onOpenModSelector}>
                  🏷 打开词缀组选择器
                </button>
                <button type="button" class="fs-btn fs-btn-sm fs-btn-danger" onClick={() => patchCond({ explicitMods: undefined })}>
                  移除条件
                </button>
              </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <span style={{ fontSize: 12, color: 'var(--fs-text-2)' }}>命中条数</span>
              <select
                class="fs-select"
                style={{ width: 68 }}
                value={rule.conditions.explicitMods.op}
                onChange={(e) => patchCond({ explicitMods: { ...rule.conditions.explicitMods!, op: e.currentTarget.value as CompareOp } })}
              >
                {OPS.map((o) => <option key={o} value={o}>{o}</option>)}
              </select>
              <input
                class="fs-input"
                type="number"
                min={1}
                max={6}
                style={{ width: 62 }}
                value={rule.conditions.explicitMods.count}
                onInput={(e) => patchCond({ explicitMods: { ...rule.conditions.explicitMods!, count: Math.max(1, Number(e.currentTarget.value) || 1) } })}
              />
            </div>
            <div class="fs-chip-list">
              {rule.conditions.explicitMods.mods.map((m) => (
                <span key={m} class="fs-chip active">
                  <span>{m}</span>
                  <button
                    type="button"
                    class="fs-chip-rm"
                    onClick={() => patchCond({
                      explicitMods: {
                        ...rule.conditions.explicitMods!,
                        mods: rule.conditions.explicitMods!.mods.filter((x) => x !== m),
                      },
                    })}
                  >
                    ×
                  </button>
                </span>
              ))}
              {rule.conditions.explicitMods.mods.length === 0 && (
                <span style={{ fontSize: 11.5, color: 'var(--fs-text-3)' }}>点击上方「打开词缀组选择器」从 19,940 条 PoE2 1.0 词缀中勾选</span>
              )}
            </div>
          </div>
        )}

        {/* 5. Active Numeric Conditions */}
        {activeNumerics.length > 0 && (
          <div class="fs-card">
            <div class="fs-card-head">
              <span class="fs-card-title">数值与阶位条件 ({activeNumerics.length} 项)</span>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              {activeNumerics.map((spec) => {
                const nc: NumericCondition = (rule.conditions as any)[spec.key];
                const min = spec.min ?? 0;
                const max = spec.max ?? 100;
                const setNc = (next: NumericCondition | undefined) => patchCond({ [spec.key]: next } as any);
                return (
                  <div key={spec.key} class="fs-num-row">
                    <span style={{ width: 162, fontSize: 12, fontWeight: 600, flexShrink: 0 }}>{spec.label}</span>
                    <select
                      class="fs-select"
                      style={{ width: 64 }}
                      value={nc.op}
                      onChange={(e) => setNc({ ...nc, op: e.currentTarget.value as CompareOp })}
                    >
                      {OPS.map((o) => <option key={o} value={o}>{o}</option>)}
                    </select>
                    <input
                      type="range"
                      min={min}
                      max={Math.min(max, nc.value > max ? nc.value : max)}
                      value={nc.value}
                      onInput={(e) => setNc({ ...nc, value: Number(e.currentTarget.value) })}
                    />
                    <button type="button" class="fs-btn fs-btn-sm" onClick={() => setNc({ ...nc, value: Math.max(min, nc.value - 1) })}>−</button>
                    <input
                      class="fs-input"
                      type="number"
                      style={{ width: 68, textAlign: 'center' }}
                      value={nc.value}
                      onInput={(e) => setNc({ ...nc, value: Number(e.currentTarget.value) || 0 })}
                    />
                    <button type="button" class="fs-btn fs-btn-sm" onClick={() => setNc({ ...nc, value: nc.value + 1 })}>+</button>
                    <button type="button" class="fs-btn fs-btn-sm fs-btn-danger" onClick={() => setNc(undefined)} title="移除该条件">×</button>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* 6. Active Boolean Flags */}
        {activeBools.length > 0 && (
          <div class="fs-card">
            <div class="fs-card-head">
              <span class="fs-card-title">特殊状态标记 ({activeBools.length} 项)</span>
            </div>
            <div class="fs-chip-list">
              {activeBools.map((spec) => {
                const bv: boolean = (rule.conditions as any)[spec.key];
                return (
                  <span key={spec.key} class="fs-chip active" style={{ gap: 6 }}>
                    <span>{spec.label}</span>
                    <button
                      type="button"
                      class="fs-btn fs-btn-sm"
                      style={{ height: 20, padding: '0 6px', fontSize: 10.5 }}
                      onClick={() => patchCond({ [spec.key]: !bv } as any)}
                    >
                      {bv ? '是 (True)' : '否 (False)'}
                    </button>
                    <button type="button" class="fs-chip-rm" onClick={() => patchCond({ [spec.key]: undefined } as any)}>
                      ×
                    </button>
                  </span>
                );
              })}
            </div>
          </div>
        )}

        {/* Lossless extra imported conditions */}
        {rule.conditions.rawExtraConditions.length > 0 && (
          <div class="fs-card">
            <div class="fs-card-head">
              <span class="fs-card-title">保留的附加过滤指令 ({rule.conditions.rawExtraConditions.length} 行)</span>
            </div>
            <pre class="fs-code-pre" style={{ maxHeight: 110, padding: 8 }}>
              {rule.conditions.rawExtraConditions.join('\n')}
            </pre>
          </div>
        )}

        {/* ===== APPEARANCE & AUDIO EDITOR ===== */}
        {rule.action !== 'Hide' && (
          <>
            {/* Colors & Palette */}
            <div class="fs-card">
              <div class="fs-card-head">
                <span class="fs-card-title">外观配色与字号</span>
                <span style={{ fontSize: 11, color: 'var(--fs-text-3)' }}>
                  点击下方颜色板色块，直接填充至当前选中的颜色槽
                </span>
              </div>

              <div class="fs-color-grid">
                {([
                  ['textColor', '字体颜色', [255, 232, 168, 255] as RgbaTuple],
                  ['bgColor', '背景颜色', [20, 18, 26, 240] as RgbaTuple],
                  ['borderColor', '边框颜色', [230, 184, 106, 255] as RgbaTuple],
                ] as const).map(([field, label, defRgba]) => {
                  const val = rule.style[field] || defRgba;
                  const active = activeColorField === field;
                  return (
                    <div
                      key={field}
                      class="fs-color-box"
                      style={active ? { borderColor: 'var(--fs-border-gold)' } : undefined}
                      onClick={() => setActiveColorField(field)}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 11.5 }}>
                        <strong style={{ color: active ? 'var(--fs-gold-bright)' : 'var(--fs-text)' }}>{label}</strong>
                        <input
                          type="color"
                          value={tupleToHex(val)}
                          style={{ width: 28, height: 20, border: 0, background: 'transparent', cursor: 'pointer' }}
                          onInput={(e) => patchStyle({ [field]: hexToTuple(e.currentTarget.value, val[3]) })}
                        />
                      </div>
                      <div
                        class="fs-color-preview-bar"
                        style={{
                          backgroundColor: `rgba(${val[0]},${val[1]},${val[2]},${(val[3] / 255).toFixed(2)})`,
                          color: 0.299 * val[0] + 0.587 * val[1] + 0.114 * val[2] > 155 && val[3] > 130 ? '#0b0e14' : '#ffffff',
                          textShadow: 0.299 * val[0] + 0.587 * val[1] + 0.114 * val[2] > 155 && val[3] > 130 ? 'none' : '0 1px 2px rgba(0,0,0,0.9)',
                        }}
                      >
                        rgba({val[0]}, {val[1]}, {val[2]}, {Math.round((val[3] / 255) * 100)}%)
                      </div>
                      <input
                        type="range"
                        min={20}
                        max={255}
                        value={val[3]}
                        title="调整透明度"
                        onInput={(e) => patchStyle({ [field]: [val[0], val[1], val[2], Number(e.currentTarget.value)] })}
                      />
                    </div>
                  );
                })}
              </div>

              {/* Quick Curated Color Palette Swatches */}
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <span style={{ fontSize: 11, color: 'var(--fs-text-3)' }}>
                  颜色板 ({activeColorField === 'textColor' ? '字体色' : activeColorField === 'bgColor' ? '背景色' : '边框色'})：
                </span>
                <div class="fs-palette-strip">
                  {CURATED_PALETTE_SWATCHES.map((sw) => (
                    <button
                      key={sw.name}
                      type="button"
                      class="fs-swatch-dot"
                      title={`${sw.name} (${sw.rgba.join(',')})`}
                      style={{ backgroundColor: `rgba(${sw.rgba[0]},${sw.rgba[1]},${sw.rgba[2]},${sw.rgba[3] / 255})` }}
                      onClick={() => patchStyle({ [activeColorField]: [...sw.rgba] })}
                    />
                  ))}
                </div>
              </div>

              {/* Drop Item Box / Font Size Slider + Quick Size Presets + Apply to Group */}
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
                <div class="fs-num-row">
                  <span style={{ width: 96, fontSize: 12, fontWeight: 600 }} title="PoE2 地面掉落框的宽度与高度由 SetFontSize (18–45) 决定">
                    掉落物品框大小
                  </span>
                  <input
                    type="range"
                    min={18}
                    max={45}
                    value={rule.style.fontSize ?? 34}
                    onInput={(e) => patchStyle({ fontSize: Number(e.currentTarget.value) })}
                  />
                  <button type="button" class="fs-btn fs-btn-sm" onClick={() => patchStyle({ fontSize: Math.max(18, (rule.style.fontSize ?? 34) - 1) })}>−</button>
                  <input
                    class="fs-input"
                    type="number"
                    min={18}
                    max={45}
                    style={{ width: 58, textAlign: 'center' }}
                    value={rule.style.fontSize ?? 34}
                    onInput={(e) => patchStyle({ fontSize: Math.max(18, Math.min(45, Number(e.currentTarget.value) || 32)) })}
                  />
                  <button type="button" class="fs-btn fs-btn-sm" onClick={() => patchStyle({ fontSize: Math.min(45, (rule.style.fontSize ?? 34) + 1) })}>+</button>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, flexWrap: 'wrap' }}>
                  <div class="fs-chip-list">
                    {QUICK_BOX_SIZES.map((q) => (
                      <button
                        key={q.size}
                        type="button"
                        class={`fs-chip ${(rule.style.fontSize ?? 34) === q.size ? 'active' : ''}`}
                        style={{ padding: '2px 8px', fontSize: 11 }}
                        onClick={() => patchStyle({ fontSize: q.size })}
                      >
                        {q.label}
                      </button>
                    ))}
                  </div>
                  {onApplyGroupFontSize && (
                    <button
                      type="button"
                      class="fs-btn fs-btn-sm"
                      title={`将当前 ${rule.style.fontSize ?? 34} 号框体大小同步应用到「${rule.group}」分组全部显示规则`}
                      onClick={() => onApplyGroupFontSize(rule.group, rule.style.fontSize ?? 34)}
                    >
                      📐 同组套用此框大小
                    </button>
                  )}
                </div>
              </div>
            </div>

            {/* Minimap Icon & Light Beam */}
            <div class="fs-card">
              <div class="fs-card-head">
                <span class="fs-card-title">小地图图标 & 掉落光柱</span>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(rule.style.minimapIcon?.enabled)}
                      onChange={(e) =>
                        patchStyle({
                          minimapIcon: {
                            enabled: e.currentTarget.checked,
                            size: rule.style.minimapIcon?.size ?? 0,
                            color: rule.style.minimapIcon?.color ?? 'Yellow',
                            shape: rule.style.minimapIcon?.shape ?? 'Star',
                          },
                        })
                      }
                    />
                    <span>显示小地图图标</span>
                  </label>

                  {rule.style.minimapIcon?.enabled && (
                    <>
                      <div style={{ display: 'flex', gap: 6 }}>
                        <select
                          class="fs-select"
                          style={{ width: 82 }}
                          value={String(rule.style.minimapIcon.size)}
                          onChange={(e) => patchStyle({ minimapIcon: { ...rule.style.minimapIcon!, size: Number(e.currentTarget.value) as 0 | 1 | 2 } })}
                        >
                          <option value="0">大图标</option>
                          <option value="1">中图标</option>
                          <option value="2">小图标</option>
                        </select>
                        <select
                          class="fs-select"
                          style={{ flex: 1 }}
                          value={rule.style.minimapIcon.color}
                          onChange={(e) => patchStyle({ minimapIcon: { ...rule.style.minimapIcon!, color: e.currentTarget.value } })}
                        >
                          {COLORS.map((c) => <option key={c} value={c}>{EFFECT_COLOR_CN[c]}</option>)}
                        </select>
                      </div>
                      <div class="fs-chip-list">
                        {SHAPES.map((sh) => (
                          <button
                            key={sh}
                            type="button"
                            class={`fs-chip ${rule.style.minimapIcon?.shape === sh ? 'active' : ''}`}
                            style={{ padding: '2px 6px', fontSize: 11 }}
                            onClick={() => patchStyle({ minimapIcon: { ...rule.style.minimapIcon!, shape: sh } })}
                          >
                            <MinimapGlyph shape={sh} color={rule.style.minimapIcon!.color} size={12} />
                            <span>{SHAPE_CN[sh]}</span>
                          </button>
                        ))}
                      </div>
                    </>
                  )}
                </div>

                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, fontWeight: 600, cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(rule.style.playEffect?.enabled)}
                      onChange={(e) =>
                        patchStyle({
                          playEffect: {
                            enabled: e.currentTarget.checked,
                            color: rule.style.playEffect?.color ?? 'Yellow',
                            temp: rule.style.playEffect?.temp ?? false,
                          },
                        })
                      }
                    />
                    <span>显示掉落光柱</span>
                  </label>
                  {rule.style.playEffect?.enabled && (
                    <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                      <select
                        class="fs-select"
                        style={{ flex: 1, minWidth: 90 }}
                        value={rule.style.playEffect.color}
                        onChange={(e) => patchStyle({ playEffect: { ...rule.style.playEffect!, color: e.currentTarget.value } })}
                      >
                        {COLORS.map((c) => <option key={c} value={c}>{EFFECT_COLOR_CN[c]}</option>)}
                      </select>
                      <div class="fs-seg">
                        <button
                          type="button"
                          class={`fs-seg-btn ${!rule.style.playEffect.temp ? 'active' : ''}`}
                          onClick={() => patchStyle({ playEffect: { ...rule.style.playEffect!, temp: false } })}
                        >
                          常驻光柱
                        </button>
                        <button
                          type="button"
                          class={`fs-seg-btn ${rule.style.playEffect.temp ? 'active' : ''}`}
                          onClick={() => patchStyle({ playEffect: { ...rule.style.playEffect!, temp: true } })}
                        >
                          短暂闪光
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>

            {/* Audio Controls: 4-Way Mode (Mute / Builtin 1-16 / 5x112 Female Voice / Local Custom Audio) */}
            <div class="fs-card">
              <div class="fs-card-head">
                <span class="fs-card-title">掉落提示音效（内置 1–16 / {voiceCues.length} 条女声 / 本地自定义音频）</span>
                <div class="fs-toolbar-group">
                  {onApplyGroupSound && (
                    <button
                      type="button"
                      class="fs-btn fs-btn-sm"
                      title={`将当前音效设置同步套用到「${rule.group}」分组全部显示规则`}
                      onClick={() => onApplyGroupSound(rule.group, rule.style)}
                    >
                      📋 同组套用音效
                    </button>
                  )}
                  <label style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, color: 'var(--fs-text-2)', cursor: 'pointer' }}>
                    <input
                      type="checkbox"
                      checked={Boolean(rule.style.disableDropSound)}
                      onChange={(e) => patchStyle({ disableDropSound: e.currentTarget.checked })}
                    />
                    <span>屏蔽原生音</span>
                  </label>
                </div>
              </div>

              {/* 4-Way Sound Mode Switcher */}
              <div class="fs-seg" style={{ width: '100%', display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))' }}>
                <button
                  type="button"
                  class={`fs-seg-btn ${curAudioMode === 'none' ? 'active' : ''}`}
                  onClick={() =>
                    patchStyle({
                      alertSound: rule.style.alertSound ? { ...rule.style.alertSound, enabled: false } : undefined,
                      customSound: rule.style.customSound ? { ...rule.style.customSound, enabled: false } : undefined,
                    })
                  }
                >
                  🔇 无提示音
                </button>
                <button
                  type="button"
                  class={`fs-seg-btn ${curAudioMode === 'builtin' ? 'active' : ''}`}
                  onClick={() =>
                    patchStyle({
                      alertSound: {
                        enabled: true,
                        id: rule.style.alertSound?.id || '1',
                        volume: rule.style.alertSound?.volume ?? 240,
                      },
                      customSound: rule.style.customSound ? { ...rule.style.customSound, enabled: false } : undefined,
                    })
                  }
                >
                  🔊 内置系统音
                </button>
                <button
                  type="button"
                  class={`fs-seg-btn ${curAudioMode === 'voice' ? 'active' : ''}`}
                  onClick={() => {
                    const defaultCue =
                      !curCustomPath.startsWith('PoE2Lab_Custom/') && curCustomFile.startsWith('poe2lab_')
                        ? curCustomFile
                        : pickDefaultVoiceCueForRule(rule);
                    patchStyle({
                      customSound: {
                        enabled: true,
                        path: `PoE2Lab_${ruleVoicePack}/${defaultCue}`,
                        volume: rule.style.customSound?.volume ?? 260,
                        optional: true,
                      },
                      disableDropSound: true,
                      alertSound: rule.style.alertSound ? { ...rule.style.alertSound, enabled: false } : undefined,
                    });
                  }}
                >
                  🎵 原创女声
                </button>
                <button
                  type="button"
                  class={`fs-seg-btn ${curAudioMode === 'custom' ? 'active' : ''}`}
                  onClick={() => {
                    const first = customSounds[0];
                    patchStyle({
                      customSound: {
                        enabled: true,
                        path: isCustomLocalAudio
                          ? curCustomPath
                          : first
                          ? first.voice_file
                          : 'PoE2Lab_Custom/',
                        volume: rule.style.customSound?.volume ?? 260,
                        optional: true,
                      },
                      disableDropSound: true,
                      alertSound: rule.style.alertSound ? { ...rule.style.alertSound, enabled: false } : undefined,
                    });
                  }}
                >
                  🎧 本地自定义
                </button>
              </div>

              {/* Panel 1: Builtin Sound 1-16 */}
              {curAudioMode === 'builtin' && rule.style.alertSound && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                    <span style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>点选 PoE2 官方 1–16 号提示音（单文件零外部依赖）</span>
                    <button
                      type="button"
                      class="fs-btn fs-btn-sm fs-btn-cyan"
                      onClick={() => playBuiltinSoundSynth(rule.style.alertSound!.id, rule.style.alertSound!.volume)}
                    >
                      ▶ 试听 #{rule.style.alertSound.id}
                    </button>
                  </div>
                  <div class="fs-sound-grid">
                    {builtinSounds.map((bs) => (
                      <button
                        key={bs.id}
                        type="button"
                        title={bs.label}
                        class={`fs-sound-cell ${rule.style.alertSound?.id === bs.id ? 'active' : ''}`}
                        onClick={() => {
                          patchStyle({ alertSound: { ...rule.style.alertSound!, id: bs.id } });
                          playBuiltinSoundSynth(bs.id, rule.style.alertSound?.volume ?? 240);
                        }}
                      >
                        {bs.id}
                      </button>
                    ))}
                  </div>
                  <div class="fs-num-row">
                    <span style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>音量 (0–300)</span>
                    <input
                      type="range"
                      min={0}
                      max={300}
                      value={rule.style.alertSound.volume}
                      onInput={(e) => patchStyle({ alertSound: { ...rule.style.alertSound!, volume: Number(e.currentTarget.value) } })}
                    />
                    <span style={{ width: 34, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{rule.style.alertSound.volume}</span>
                  </div>
                </div>
              )}

              {/* Panel 2: Bundled 5 Female Packs × 112 Voice Cues (with Category + Search!) */}
              {curAudioMode === 'voice' && rule.style.customSound && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 110px 1fr', gap: 6 }}>
                    <select
                      class="fs-select"
                      aria-label="选择女声音色"
                      value={ruleVoicePack}
                      onChange={(e) => {
                        const nextPack = e.currentTarget.value;
                        onVoicePackChange(nextPack);
                        const cueFile = curCustomFile.startsWith('poe2lab_') ? curCustomFile : pickDefaultVoiceCueForRule(rule);
                        patchStyle({
                          customSound: {
                            ...rule.style.customSound!,
                            path: `PoE2Lab_${nextPack}/${cueFile}`,
                          },
                        });
                      }}
                    >
                      {VOICE_PACKS.map((vp) => (
                        <option key={vp.id} value={vp.id}>{vp.name}</option>
                      ))}
                    </select>

                    <select
                      class="fs-select"
                      aria-label="筛选语音分类"
                      value={voiceCatFilter}
                      onChange={(e) => setVoiceCatFilter(e.currentTarget.value)}
                    >
                      <option value="">全部分类 ({voiceCues.length})</option>
                      {Object.entries(VOICE_CATEGORIES).map(([cid, cname]) => (
                        <option key={cid} value={cid}>{cname}</option>
                      ))}
                    </select>

                    <input
                      class="fs-input"
                      type="search"
                      placeholder="搜索语句（如 神圣 / 暗金 / 裂隙）..."
                      value={voiceQuery}
                      onInput={(e) => setVoiceQuery(e.currentTarget.value)}
                    />
                  </div>

                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    <select
                      class="fs-select"
                      style={{ flex: 1 }}
                      value={curCustomFile}
                      onChange={(e) =>
                        patchStyle({
                          customSound: {
                            ...rule.style.customSound!,
                            path: `PoE2Lab_${ruleVoicePack}/${e.currentTarget.value}`,
                          },
                        })
                      }
                    >
                      {!filteredVoiceCues.some((vc) => vc.file === curCustomFile) && (
                        <option value={curCustomFile}>当前：{curCustomFile}</option>
                      )}
                      {filteredVoiceCues.map((vc) => (
                        <option key={vc.file} value={vc.file}>
                          {vc.label_cn}{vc.tier ? ` · ${vc.tier}` : ''} ({vc.file})
                        </option>
                      ))}
                    </select>

                    <button
                      type="button"
                      class="fs-btn fs-btn-sm fs-btn-emerald"
                      onClick={() => onAuditionVoice(ruleVoicePack, curCustomCueId)}
                    >
                      ▶ 试听女声
                    </button>
                  </div>

                  <div class="fs-num-row">
                    <span style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>音量 (0–300)</span>
                    <input
                      type="range"
                      min={0}
                      max={300}
                      value={rule.style.customSound.volume}
                      onInput={(e) =>
                        patchStyle({
                          customSound: { ...rule.style.customSound!, volume: Number(e.currentTarget.value) },
                        })
                      }
                    />
                    <span style={{ width: 34, textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>{rule.style.customSound.volume}</span>
                  </div>
                </div>
              )}

              {/* Panel 3: User-Imported Local Custom Audio (.mp3 / .wav / .ogg) */}
              {curAudioMode === 'custom' && rule.style.customSound && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }}>
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6, flexWrap: 'wrap' }}>
                    {onImportCustomSound ? (
                      <button
                        type="button"
                        class="fs-btn fs-btn-sm fs-btn-cyan"
                        disabled={importingAudio}
                        onClick={async () => {
                          setImportingAudio(true);
                          try {
                            const added = await onImportCustomSound();
                            if (added) {
                              patchStyle({
                                customSound: {
                                  ...rule.style.customSound!,
                                  enabled: true,
                                  path: added.voice_file,
                                  optional: true,
                                },
                              });
                            }
                          } finally {
                            setImportingAudio(false);
                          }
                        }}
                      >
                        {importingAudio ? '导入中...' : '📂 导入本地音频 (.mp3 / .wav / .ogg)'}
                      </button>
                    ) : (
                      <span style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>
                        支持填写自定义相对路径（桌面客户端可一键导入本地音频并自动部署）
                      </span>
                    )}

                    {curCustomPath.startsWith('PoE2Lab_Custom/') && curCustomPath.length > 'PoE2Lab_Custom/'.length && onAuditionCustomSound && (
                      <button
                        type="button"
                        class="fs-btn fs-btn-sm fs-btn-emerald"
                        onClick={() => onAuditionCustomSound(curCustomPath)}
                      >
                        ▶ 试听自定义音效
                      </button>
                    )}
                  </div>

                  {customSounds.length > 0 && (
                    <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                      <select
                        class="fs-select"
                        style={{ flex: 1 }}
                        value={curCustomPath}
                        onChange={(e) =>
                          patchStyle({
                            customSound: {
                              ...rule.style.customSound!,
                              enabled: true,
                              path: e.currentTarget.value,
                              optional: true,
                            },
                          })
                        }
                      >
                        <option value="PoE2Lab_Custom/">选择已导入的自定义音效（共 {customSounds.length} 个）...</option>
                        {customSounds.map((s) => (
                          <option key={s.filename} value={s.voice_file}>
                            🎧 {s.label} ({(s.size_bytes / 1024).toFixed(0)} KB · {s.ext.toUpperCase()})
                          </option>
                        ))}
                      </select>

                      {onDeleteCustomSound &&
                        customSounds.some((s) => s.voice_file === curCustomPath) && (
                          <button
                            type="button"
                            class="fs-btn fs-btn-sm fs-btn-danger"
                            title="从我的自定义音效库删除该音频"
                            onClick={() => void onDeleteCustomSound(curCustomPath)}
                          >
                            ✕ 删除
                          </button>
                        )}
                    </div>
                  )}

                  <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                    <input
                      class="fs-input"
                      style={{ flex: 1 }}
                      value={rule.style.customSound.path}
                      placeholder="相对音频路径（导入后自动填充 PoE2Lab_Custom/...）"
                      onInput={(e) => patchStyle({ customSound: { ...rule.style.customSound!, path: e.currentTarget.value } })}
                    />
                    <span style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>音量</span>
                    <input
                      class="fs-input"
                      type="number"
                      min={0}
                      max={300}
                      style={{ width: 64 }}
                      value={rule.style.customSound.volume}
                      onInput={(e) => patchStyle({ customSound: { ...rule.style.customSound!, volume: Math.max(0, Math.min(300, Number(e.currentTarget.value) || 0)) } })}
                    />
                  </div>
                  <div style={{ fontSize: 11, color: 'var(--fs-text-3)' }}>
                    安装过滤器时会自动将引用的本地自定义音效复制到游戏过滤目录 <code style={{ fontFamily: 'monospace' }}>PoE2Lab_Custom/</code> 下，游戏内按 F6 重载过滤即刻生效！
                  </div>
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </section>
  );
}
