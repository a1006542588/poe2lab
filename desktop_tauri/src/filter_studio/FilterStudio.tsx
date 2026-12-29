import { useEffect, useMemo, useRef, useState } from 'preact/hooks';
import {
  DEFAULT_BUILTIN_SOUNDS,
  DEFAULT_CLASSES,
  DEFAULT_CORE_EN_TO_CN,
  DEFAULT_SANDBOX_SAMPLES,
  DEFAULT_VOICE_CUES,
  fuzzyMatchText,
  pickDefaultVoiceCueForRule,
  STUDIO_CATEGORIES,
} from './catalogData';
import { applyGlobalOperation, nextRuleId, parseFilterToAst, translateNameToCn } from './filterAst';
import { rgbaCss } from './components/GroundBannerPreview';
import {
  EquipmentBasePlanner,
  ModGroupSelector,
  PriceTierPlanner,
  ThemeClusterPlanner,
} from './components/Planners';
import { RuleInspector } from './components/RuleInspector';
import {
  AddConditionsDialog,
  BoxSizePlannerDialog,
  CodeViewerDialog,
  DropSimulatorDialog,
  ExportInstallDialog,
  GlobalOpsDialog,
} from './components/UtilityDialogs';
import type {
  CustomSoundEntry,
  FilterCategoryId,
  FilterStudioAdapter,
  FilterStyle,
  StudioCatalog,
  VisualFilterRule,
} from './types';
import './filter_studio.css';

const PRESET_OPTIONS = [
  { id: 'campaign', name: '1档 · 剧情开荒 Lv1-65' },
  { id: 'early_maps', name: '2档 · 异界起步 T1-T9' },
  { id: 'mid_maps', name: '3档 · 异界进阶 T10-T15' },
  { id: 'speed_farm', name: '4档 · 高效速刷 iLvl 80+' },
  { id: 'endgame_mf_5e', name: '5档 · 终极打宝 屏蔽<5E' },
  { id: 'uber_divine_10e', name: '6档 · 极速神圣 屏蔽<10E' },
  { id: 'craft_bases', name: '专精A · 做装白胚淘金版' },
  { id: 'league_mechanic', name: '专精B · 赛季机制专精版' },
];

const EMPTY_CATALOG: StudioCatalog = {
  classes: DEFAULT_CLASSES,
  enToCn: DEFAULT_CORE_EN_TO_CN,
  cnToEn: Object.fromEntries(Object.entries(DEFAULT_CORE_EN_TO_CN).map(([en, cn]) => [cn, en])),
  bases: [],
  builtinSounds: DEFAULT_BUILTIN_SOUNDS,
  voiceCues: DEFAULT_VOICE_CUES,
  sandboxDrops: DEFAULT_SANDBOX_SAMPLES,
};

export function FilterStudio({ adapter }: { adapter: FilterStudioAdapter }) {
  const [catalog, setCatalog] = useState<StudioCatalog>(EMPTY_CATALOG);
  const [presetId, setPresetId] = useState(adapter.presetId || 'speed_farm');
  const [themeId, setThemeId] = useState(adapter.themeId || 'obsidian_gold');
  const [voicePackId, setVoicePackId] = useState(adapter.voicePackId || 'xinglan_sweet');
  const [compatPricePatch, setCompatPricePatch] = useState(true);

  const [sourceMode, setSourceMode] = useState<'preset' | 'local'>('preset');
  const [sourceFilename, setSourceFilename] = useState('PoE2Lab_speed_farm.filter');
  const [importId, setImportId] = useState<number | undefined>(undefined);
  const [archiveChoice, setArchiveChoice] = useState<{ filePath: string; choices: string[] } | null>(null);
  const [marketStatus, setMarketStatus] = useState('');
  const [loading, setLoading] = useState(true);

  const [rules, setRules] = useState<VisualFilterRule[]>([]);
  const [activeCategory, setActiveCategory] = useState<FilterCategoryId>('all');
  const [searchText, setSearchText] = useState('');
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>({});
  const [selectedRuleId, setSelectedRuleId] = useState<string>('');
  const [copiedStyle, setCopiedStyle] = useState<FilterStyle | null>(null);
  const [undoStack, setUndoStack] = useState<VisualFilterRule[][]>([]);

  // Modals / Planners state
  const [openModal, setOpenModal] = useState<
    null | 'conditions' | 'code' | 'theme' | 'box' | 'price' | 'equip' | 'mods' | 'global' | 'sim' | 'export'
  >(null);
  const [codeViewTab, setCodeViewTab] = useState<'single' | 'full'>('single');
  const [customSounds, setCustomSounds] = useState<CustomSoundEntry[]>([]);
  const lastUndoPushRef = useRef<{ ruleId: string; ts: number }>({ ruleId: '', ts: 0 });

  const webFileInputRef = useRef<HTMLInputElement>(null);

  // 1) Load full PoE2 1.0 catalog & user custom sound library once
  useEffect(() => {
    let alive = true;
    adapter
      .loadCatalog()
      .then((cat) => {
        if (alive && cat) setCatalog(cat);
      })
      .catch(() => {});
    adapter
      .listCustomSounds?.()
      .then((list) => {
        if (alive && Array.isArray(list)) setCustomSounds(list);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, []);

  async function handleImportCustomSound(): Promise<CustomSoundEntry | null> {
    if (!adapter.importCustomSound) return null;
    try {
      const res = await adapter.importCustomSound();
      if (!res) return null;
      setCustomSounds(res.sounds);
      adapter.onToast(`已导入自定义音效「${res.sound.label}」！`, 'ok');
      return res.sound;
    } catch (err: any) {
      adapter.onToast(`导入自定义音效失败：${String(err)}`, 'err');
      return null;
    }
  }

  async function handleDeleteCustomSound(filename: string): Promise<void> {
    if (!adapter.deleteCustomSound) return;
    try {
      const next = await adapter.deleteCustomSound(filename);
      setCustomSounds(next);
      adapter.onToast('已从自定义音效库删除该音频', 'info');
    } catch (err: any) {
      adapter.onToast(`删除自定义音效失败：${String(err)}`, 'err');
    }
  }

  // 2) Load active preset into AST
  async function loadPresetIntoStudio(pId: string, tId: string, vId: string, compat: boolean) {
    setLoading(true);
    try {
      const res = await adapter.loadPresetFilterText(pId, tId, vId, compat);
      const parsed = parseFilterToAst(res.filterText, catalog);
      setRules(parsed);
      setSourceMode('preset');
      setImportId(undefined);
      setSourceFilename(`PoE2Lab_${pId}_${tId}.filter`);
      setMarketStatus(res.marketStatus || '');
      if (parsed[0]) setSelectedRuleId(parsed[0].id);
      setUndoStack([]);
    } catch (err: any) {
      adapter.onToast(`载入过滤预设失败：${String(err)}`, 'err');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void loadPresetIntoStudio(presetId, themeId, voicePackId, compatPricePatch);
  }, [presetId, themeId, adapter.realm]);

  // Undo-aware rules mutator
  function commitRules(next: VisualFilterRule[], toastMsg?: string) {
    setUndoStack((s) => [...s.slice(-14), rules]);
    setRules(next);
    if (toastMsg) adapter.onToast(toastMsg, 'ok');
  }

  function undoRules() {
    if (!undoStack.length) return;
    const prev = undoStack[undoStack.length - 1];
    setUndoStack((s) => s.slice(0, -1));
    setRules(prev);
    adapter.onToast('已撤销上一步修改', 'info');
  }

  // Handle local .filter / .zip import (Desktop native dialog OR Web <input type="file">)
  async function handleImportClick() {
    if (adapter.importLocalFile) {
      try {
        const res = await adapter.importLocalFile(false);
        if (!res) return;
        if (res.choices && res.choices.length > 1 && res.filePath) {
          setArchiveChoice({ filePath: res.filePath, choices: res.choices });
          return;
        }
        const parsed = parseFilterToAst(res.filterText, catalog);
        setRules(parsed);
        setSourceMode('local');
        setImportId(res.importId);
        setSourceFilename(res.filename || 'PoE2Lab_Imported.filter');
        if (parsed[0]) setSelectedRuleId(parsed[0].id);
        setActiveCategory('all');
        setUndoStack([]);
        adapter.onToast(res.summary || `已导入本地过滤器，共解析 ${parsed.length} 条可视化规则！`, 'ok');
      } catch (err: any) {
        adapter.onToast(`导入失败：${String(err)}`, 'err');
      }
    } else {
      webFileInputRef.current?.click();
    }
  }

  async function handleWebFilePicked(file?: File) {
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = parseFilterToAst(text, catalog);
      if (!parsed.length) {
        adapter.onToast('未在文件中识别到有效的 Show/Hide 过滤规则', 'err');
        return;
      }
      setRules(parsed);
      setSourceMode('local');
      setSourceFilename(file.name.endsWith('.filter') ? file.name : `${file.name}.filter`);
      setSelectedRuleId(parsed[0].id);
      setActiveCategory('all');
      setUndoStack([]);
      adapter.onToast(`已导入「${file.name}」，共解析 ${parsed.length} 条可视化规则！`, 'ok');
    } catch (err: any) {
      adapter.onToast(`读取文件失败：${String(err)}`, 'err');
    }
  }

  // Category counts
  const categoryCounts = useMemo(() => {
    const map: Record<string, number> = { all: rules.length };
    for (const r of rules) map[r.category] = (map[r.category] || 0) + 1;
    return map;
  }, [rules]);

  // Filtered rules for column 2 tree
  const filteredRules = useMemo(() => {
    const q = searchText.trim();
    return rules.filter((r) => {
      if (activeCategory !== 'all' && r.category !== activeCategory) return false;
      if (!q) return true;
      if (fuzzyMatchText(r.title, q) || fuzzyMatchText(r.group, q) || fuzzyMatchText(r.comment, q)) {
        return true;
      }
      const btHit = (r.conditions.baseTypes || []).some(
        (b) => fuzzyMatchText(b, q) || fuzzyMatchText(translateNameToCn(b, catalog), q),
      );
      const clsHit = (r.conditions.classes || []).some(
        (c) => fuzzyMatchText(c, q) || fuzzyMatchText(translateNameToCn(c, catalog), q),
      );
      return btHit || clsHit;
    });
  }, [rules, activeCategory, searchText, catalog]);

  // Group filtered rules into collapsible accordion sections preserving first-seen group order
  const groupedTree = useMemo(() => {
    const map = new Map<string, VisualFilterRule[]>();
    for (const r of filteredRules) {
      const g = r.group || '默认规则组';
      if (!map.has(g)) map.set(g, []);
      map.get(g)!.push(r);
    }
    return Array.from(map.entries()).map(([name, list]) => ({ name, rules: list }));
  }, [filteredRules]);

  const selectedIndex = useMemo(() => rules.findIndex((r) => r.id === selectedRuleId), [rules, selectedRuleId]);
  const selectedRule = selectedIndex >= 0 ? rules[selectedIndex] : filteredRules[0] || rules[0] || null;
  const resolvedSelectedIndex = selectedRule ? rules.findIndex((r) => r.id === selectedRule.id) : -1;

  function updateRuleById(id: string, next: VisualFilterRule) {
    const now = Date.now();
    const shouldPush =
      lastUndoPushRef.current.ruleId !== id || now - lastUndoPushRef.current.ts > 450;
    lastUndoPushRef.current = { ruleId: id, ts: now };
    setRules((prev) => {
      if (shouldPush) {
        setUndoStack((s) => [...s.slice(-19), prev]);
      }
      return prev.map((r) => (r.id === id ? next : r));
    });
  }

  function addNewRule(insertAfterId?: string) {
    const cat = activeCategory === 'all' ? 'currency' : activeCategory;
    const fresh: VisualFilterRule = {
      id: nextRuleId('new'),
      action: 'Show',
      enabled: true,
      continueFlow: false,
      category: cat,
      group: selectedRule?.group || '自定义规则',
      title: '新建自定义高亮规则',
      comment: '自定义规则 · 新建自定义高亮规则',
      leadingComments: [],
      conditions: { baseTypes: [], baseTypeExact: true, rawExtraConditions: [] },
      style: {
        textColor: [255, 232, 168, 255],
        bgColor: [28, 20, 34, 245],
        borderColor: [230, 184, 106, 255],
        fontSize: 40,
        minimapIcon: { enabled: true, size: 0, color: 'Yellow', shape: 'Star' },
        playEffect: { enabled: true, color: 'Yellow', temp: false },
      },
    };
    const idx = insertAfterId ? rules.findIndex((r) => r.id === insertAfterId) : -1;
    const next = [...rules];
    if (idx >= 0) next.splice(idx + 1, 0, fresh);
    else next.unshift(fresh);
    commitRules(next, '已新建一条可视化规则');
    setSelectedRuleId(fresh.id);
  }

  function duplicateRule(target: VisualFilterRule) {
    const idx = rules.findIndex((r) => r.id === target.id);
    const clone: VisualFilterRule = {
      ...structuredClone(target),
      id: nextRuleId('dup'),
      title: `${target.title} (副本)`,
    };
    const next = [...rules];
    next.splice(Math.max(0, idx + 1), 0, clone);
    commitRules(next, `已复制规则「${target.title}」`);
    setSelectedRuleId(clone.id);
  }

  function deleteRule(id: string) {
    const idx = rules.findIndex((r) => r.id === id);
    if (idx < 0) return;
    const next = rules.filter((r) => r.id !== id);
    commitRules(next, '已删除该条规则');
    const neighbor = next[Math.min(idx, next.length - 1)];
    setSelectedRuleId(neighbor?.id || '');
  }

  function moveRule(id: string, delta: -1 | 1) {
    const idx = rules.findIndex((r) => r.id === id);
    const dst = idx + delta;
    if (idx < 0 || dst < 0 || dst >= rules.length) return;
    const next = [...rules];
    const [item] = next.splice(idx, 1);
    next.splice(dst, 0, item);
    commitRules(next);
  }

  const c2e = adapter.d2c > 0 ? (adapter.d2e / adapter.d2c).toFixed(1) : '12.0';

  return (
    <div class="fs-root">
      {/* Hidden Web File Input for Browser .filter Import */}
      <input
        ref={webFileInputRef}
        type="file"
        accept=".filter,.txt"
        style={{ display: 'none' }}
        onChange={(e) => {
          const f = e.currentTarget.files?.[0];
          e.currentTarget.value = '';
          void handleWebFilePicked(f);
        }}
      />

      {/* CN WeGameFilters Trap Alert */}
      {adapter.wegameTrapDetected && adapter.migrateWeGameTrap && (
        <div class="fs-notice fs-notice-warn" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
          <span>{adapter.wegameTrapMessage || '检测到国服 WeGameFilters 目录残留旧过滤文件，建议一键迁移修复！'}</span>
          <button
            type="button"
            class="fs-btn fs-btn-sm fs-btn-gold"
            onClick={async () => {
              const r = await adapter.migrateWeGameTrap!();
              adapter.onToast(r.message, r.ok ? 'ok' : 'err');
            }}
          >
            一键迁移修复
          </button>
        </div>
      )}

      {/* Multi-file ZIP Choice Bar */}
      {archiveChoice && adapter.importArchiveEntry && (
        <div class="fs-notice fs-notice-warn" style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <span>压缩包内包含 {archiveChoice.choices.length} 个过滤器，请选择要载入编辑的一份：</span>
          <select
            class="fs-select"
            value=""
            onChange={async (e) => {
              const idx = Number(e.currentTarget.value);
              if (!Number.isFinite(idx)) return;
              const res = await adapter.importArchiveEntry!(archiveChoice.filePath, idx, false);
              setArchiveChoice(null);
              if (res) {
                const parsed = parseFilterToAst(res.filterText, catalog);
                setRules(parsed);
                setSourceMode('local');
                setImportId(res.importId);
                setSourceFilename(res.filename);
                if (parsed[0]) setSelectedRuleId(parsed[0].id);
                adapter.onToast(res.summary || `已载入 ${parsed.length} 条规则`, 'ok');
              }
            }}
          >
            <option value="">选择压缩包内过滤器...</option>
            {archiveChoice.choices.map((c, i) => <option key={i} value={i}>{c}</option>)}
          </select>
          <button type="button" class="fs-btn fs-btn-sm" onClick={() => setArchiveChoice(null)}>取消</button>
        </div>
      )}

      {/* ========== TOP ACTION TOOLBAR (2 Compact Rows) ========== */}
      <header class="fs-toolbar">
        <div class="fs-toolbar-row">
          <div class="fs-toolbar-group">
            <span class="fs-pill-badge">
              {sourceMode === 'preset' ? '在线预设模式' : `本地编辑: ${sourceFilename}`}
            </span>

            <select
              class="fs-select"
              style={{ width: 178 }}
              aria-label="选择 1.0 官方严格度预设"
              value={presetId}
              onChange={(e) => setPresetId(e.currentTarget.value)}
            >
              {PRESET_OPTIONS.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>

            <button type="button" class="fs-btn fs-btn-cyan" onClick={() => void handleImportClick()}>
              📂 导入本地 .filter{adapter.platform === 'desktop' ? '/.zip' : ''}
            </button>

            <input
              class="fs-input"
              style={{ width: 200 }}
              type="search"
              placeholder="🔍 搜索规则/中文底材名..."
              value={searchText}
              onInput={(e) => setSearchText(e.currentTarget.value)}
            />
          </div>

          <div class="fs-toolbar-group">
            {adapter.onRealmSwitch ? (
              <div class="fs-seg" title="切换国服实盘 / 国际服实时行情">
                <button
                  type="button"
                  class={`fs-seg-btn ${adapter.realm === 'global' ? 'active' : ''}`}
                  onClick={() => adapter.onRealmSwitch?.('global')}
                >
                  国际服
                </button>
                <button
                  type="button"
                  class={`fs-seg-btn ${adapter.realm === 'cn' ? 'active' : ''}`}
                  onClick={() => adapter.onRealmSwitch?.('cn')}
                >
                  腾讯国服
                </button>
              </div>
            ) : null}

            <span class="fs-pill-badge" title={marketStatus || '实时行情汇率'}>
              1神={Math.round(adapter.d2e)}崇 · 1混={c2e}崇
            </span>

            <button type="button" class="fs-btn" disabled={!undoStack.length} onClick={undoRules} title="撤销上一步修改">
              ↶ 撤销
            </button>

            <button type="button" class="fs-btn fs-btn-gold" onClick={() => setOpenModal('export')}>
              {adapter.platform === 'desktop' ? '🚀 安装到游戏 / 导出' : '⬇ 下载过滤 / 分享'}
            </button>
          </div>
        </div>

        {/* Row 2: Planners + Drop Box Size + Global Ops + Drop Simulator */}
        <div class="fs-toolbar-row">
          <div class="fs-toolbar-group">
            <button type="button" class="fs-btn fs-btn-purple" onClick={() => setOpenModal('theme')}>
              🎨 主题批量改色
            </button>
            <button type="button" class="fs-btn fs-btn-cyan" onClick={() => setOpenModal('box')}>
              📐 掉落框大小
            </button>
            <button type="button" class="fs-btn fs-btn-gold" onClick={() => setOpenModal('price')}>
              💰 物价分档规划器
            </button>
            <button type="button" class="fs-btn fs-btn-cyan" onClick={() => setOpenModal('equip')}>
              ⚔ 装备底材规划器
            </button>
            <button type="button" class="fs-btn fs-btn-emerald" onClick={() => setOpenModal('mods')}>
              🏷 词缀组选择器
            </button>
            <button type="button" class="fs-btn" onClick={() => setOpenModal('global')}>
              ⚙ 全局操作
            </button>
            <button type="button" class="fs-btn" onClick={() => setOpenModal('sim')}>
              🎯 掉落命中模拟器
            </button>
            <button
              type="button"
              class="fs-btn"
              onClick={() => {
                setCodeViewTab('full');
                setOpenModal('code');
              }}
            >
              {'</>'} 完整源码
            </button>
          </div>

          <span style={{ fontSize: 11.5, color: 'var(--fs-text-3)' }}>
            共 {rules.length} 条规则（已启用 {rules.filter((r) => r.enabled).length} 条）
          </span>
        </div>
      </header>

      {/* ========== MAIN 3-COLUMN VISUAL WORKBENCH ========== */}
      <div class="fs-workbench">
        {/* Column 1: 10-Category Icon Rail */}
        <nav class="fs-cat-rail" aria-label="过滤规则分类">
          {STUDIO_CATEGORIES.map((cat) => {
            const cnt = categoryCounts[cat.id] || 0;
            const active = activeCategory === cat.id;
            return (
              <button
                key={cat.id}
                type="button"
                class={`fs-cat-btn ${active ? 'active' : ''}`}
                title={`${cat.label} (${cnt} 条)`}
                onClick={() => setActiveCategory(cat.id)}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke={active ? cat.accent : 'currentColor'} stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d={cat.svgPath} />
                </svg>
                <span>{cat.short}</span>
                <span class="fs-cat-cnt">{cnt}</span>
              </button>
            );
          })}
        </nav>

        {/* Column 2: Collapsible Accordion Rule Tree with Inline Quick Toggles */}
        <aside class="fs-tree-pane">
          <div class="fs-tree-head">
            <strong style={{ fontSize: 12.5 }}>
              {STUDIO_CATEGORIES.find((c) => c.id === activeCategory)?.label} ({filteredRules.length})
            </strong>
            <button type="button" class="fs-btn fs-btn-sm fs-btn-cyan" onClick={() => addNewRule(selectedRule?.id)}>
              ＋ 新建规则
            </button>
          </div>

          <div class="fs-tree-scroll">
            {loading ? (
              <div class="fs-notice">正在编译并解析 PoE2 1.0 可视化规则树...</div>
            ) : groupedTree.length === 0 ? (
              <div class="fs-notice">当前分类下暂无匹配规则，可点击上方「新建规则」或清空搜索框。</div>
            ) : (
              groupedTree.map((grp) => {
                const collapsed = Boolean(collapsedGroups[grp.name]);
                return (
                  <div key={grp.name} class="fs-group-box">
                    <button
                      type="button"
                      class="fs-group-head"
                      onClick={() => setCollapsedGroups((p) => ({ ...p, [grp.name]: !p[grp.name] }))}
                    >
                      <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                        {collapsed ? '▸ ' : '▾ '}
                        {grp.name}
                      </span>
                      <span style={{ fontSize: 11, color: 'var(--fs-text-3)', flexShrink: 0 }}>{grp.rules.length}</span>
                    </button>

                    {!collapsed && (
                      <div class="fs-rule-list">
                        {grp.rules.map((r) => {
                          const isSel = selectedRule?.id === r.id;
                          const isShow = r.action !== 'Hide';
                          const hasVoice = Boolean(r.style.customSound?.enabled);
                          const hasSys = Boolean(r.style.alertSound?.enabled);
                          return (
                            <div
                              key={r.id}
                              class={`fs-rule-row ${isSel ? 'selected' : ''} ${!r.enabled ? 'is-disabled' : ''} ${!isShow ? 'is-hidden-action' : ''}`}
                              onClick={() => setSelectedRuleId(r.id)}
                            >
                              <span
                                class="fs-rule-swatch"
                                style={{
                                  backgroundColor: isShow ? rgbaCss(r.style.bgColor, '#181a24') : '#121318',
                                  borderColor: isShow ? rgbaCss(r.style.borderColor, '#e6b86a') : '#475569',
                                }}
                                title={isShow ? '显示规则配色预览' : '隐藏规则'}
                              />
                              <div class="fs-rule-meta">
                                <span class="fs-rule-title" title={r.title}>
                                  {r.conditions.baseTypes?.length === 1
                                    ? `${translateNameToCn(r.conditions.baseTypes[0], catalog)} · ${r.title}`
                                    : r.title}
                                </span>
                                <span class="fs-rule-sub">
                                  {r.conditions.baseTypes?.length === 1
                                    ? translateNameToCn(r.conditions.baseTypes[0], catalog)
                                    : r.conditions.baseTypes?.length
                                    ? `${translateNameToCn(r.conditions.baseTypes[0], catalog)} 等 ${r.conditions.baseTypes.length} 项`
                                    : r.conditions.classes?.length
                                    ? translateNameToCn(r.conditions.classes[0], catalog)
                                    : r.action === 'Hide'
                                    ? '隐藏'
                                    : '通用条件'}
                                  {r.style.fontSize ? ` · ${r.style.fontSize}号` : ''}
                                </span>
                              </div>

                              {/* Inline Quick Action Icons (Eye / Voice / SysSound / +Clone) */}
                              <div class="fs-quick-icons" onClick={(e) => e.stopPropagation()}>
                                <button
                                  type="button"
                                  class={`fs-qicon ${isShow ? 'on-show' : 'on-hide'}`}
                                  title={isShow ? '当前：显示（点击切换为隐藏）' : '当前：隐藏（点击切换为显示）'}
                                  onClick={() => updateRuleById(r.id, { ...r, action: isShow ? 'Hide' : 'Show' })}
                                >
                                  {isShow ? '👁' : '🚫'}
                                </button>
                                <button
                                  type="button"
                                  class={`fs-qicon ${hasVoice ? 'on-voice' : ''}`}
                                  title={hasVoice ? '关闭自定义女声' : '开启自定义女声'}
                                  onClick={() =>
                                    updateRuleById(r.id, {
                                      ...r,
                                      style: {
                                        ...r.style,
                                        customSound: {
                                          enabled: !hasVoice,
                                          path: r.style.customSound?.path || `PoE2Lab_${voicePackId}/${pickDefaultVoiceCueForRule(r)}`,
                                          volume: r.style.customSound?.volume ?? 260,
                                          optional: true,
                                        },
                                        ...(!hasVoice && r.style.alertSound ? { alertSound: { ...r.style.alertSound, enabled: false } } : {}),
                                      },
                                    })
                                  }
                                >
                                  🎵
                                </button>
                                <button
                                  type="button"
                                  class={`fs-qicon ${hasSys ? 'on-sys' : ''}`}
                                  title={
                                    hasSys
                                      ? `关闭内置系统音 #${r.style.alertSound?.id || '1'}`
                                      : `开启内置系统音 #${r.style.alertSound?.id || '1'}`
                                  }
                                  onClick={() =>
                                    updateRuleById(r.id, {
                                      ...r,
                                      style: {
                                        ...r.style,
                                        alertSound: {
                                          enabled: !hasSys,
                                          id: r.style.alertSound?.id || '1',
                                          volume: r.style.alertSound?.volume ?? 240,
                                        },
                                        ...(!hasSys && r.style.customSound ? { customSound: { ...r.style.customSound, enabled: false } } : {}),
                                      },
                                    })
                                  }
                                >
                                  🔊
                                </button>
                                <button
                                  type="button"
                                  class="fs-qicon"
                                  title="复制此条规则"
                                  onClick={() => duplicateRule(r)}
                                >
                                  ＋
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </aside>

        {/* Column 3: Rule Inspector & Live Wraeclast Terrain Preview */}
        {selectedRule ? (
          <RuleInspector
            rule={selectedRule}
            ruleIndex={resolvedSelectedIndex}
            totalRules={rules.length}
            catalog={catalog}
            voicePackId={voicePackId}
            customSounds={customSounds}
            hasCopiedStyle={Boolean(copiedStyle)}
            onChangeRule={(next) => updateRuleById(selectedRule.id, next)}
            onMoveRule={(d) => moveRule(selectedRule.id, d)}
            onDuplicateRule={() => duplicateRule(selectedRule)}
            onDeleteRule={() => deleteRule(selectedRule.id)}
            onCopyStyle={() => {
              setCopiedStyle(structuredClone(selectedRule.style));
              adapter.onToast('已复制当前规则外观（颜色/字号/图标/光柱/音效）', 'ok');
            }}
            onPasteStyle={() => {
              if (!copiedStyle) return;
              updateRuleById(selectedRule.id, { ...selectedRule, style: structuredClone(copiedStyle) });
              adapter.onToast('已粘贴外观样式到当前规则！', 'ok');
            }}
            onApplyGroupFontSize={(group, fontSize) =>
              commitRules(
                applyGlobalOperation(rules, { type: 'set_group_font_size', group, fontSize }),
                `已将分组「${group}」的掉落物品框统一设为 ${fontSize} 号`,
              )
            }
            onApplyGroupSound={(group, st) =>
              commitRules(
                applyGlobalOperation(rules, {
                  type: 'set_group_sound',
                  group,
                  alertSound: st.alertSound,
                  customSound: st.customSound,
                  disableDropSound: st.disableDropSound,
                }),
                `已将当前掉落音效套用到分组「${group}」全部显示规则`,
              )
            }
            onOpenConditions={() => setOpenModal('conditions')}
            onOpenCodeView={() => {
              setCodeViewTab('single');
              setOpenModal('code');
            }}
            onOpenModSelector={() => setOpenModal('mods')}
            onVoicePackChange={(p) => {
              setVoicePackId(p);
              adapter.onVoicePackChange?.(p);
            }}
            onAuditionVoice={(p, cue) => void adapter.auditionVoiceCue(p, cue)}
            onImportCustomSound={adapter.importCustomSound ? handleImportCustomSound : undefined}
            onDeleteCustomSound={adapter.deleteCustomSound ? handleDeleteCustomSound : undefined}
            onAuditionCustomSound={
              adapter.auditionCustomSound ? (fn) => void adapter.auditionCustomSound!(fn) : undefined
            }
          />
        ) : (
          <section class="fs-inspector" style={{ alignItems: 'center', justifyContent: 'center', padding: 24 }}>
            <div class="fs-notice">在左侧选择任一规则，或点击「新建规则」开始可视化编辑。</div>
          </section>
        )}
      </div>

      {/* ========== MODALS & 4 FLAGSHIP PLANNERS (Native <dialog>) ========== */}
      {selectedRule && (
        <AddConditionsDialog
          open={openModal === 'conditions'}
          onClose={() => setOpenModal(null)}
          rule={selectedRule}
          onChangeRule={(next) => updateRuleById(selectedRule.id, next)}
        />
      )}

      <CodeViewerDialog
        open={openModal === 'code'}
        onClose={() => setOpenModal(null)}
        rule={selectedRule}
        allRules={rules}
        compatPricePatch={compatPricePatch}
        initialTab={codeViewTab}
        onToast={adapter.onToast}
      />

      <ThemeClusterPlanner
        open={openModal === 'theme'}
        onClose={() => setOpenModal(null)}
        rules={rules}
        onApplyRules={commitRules}
        onApplyPresetTheme={(tid) => setThemeId(tid)}
      />

      <BoxSizePlannerDialog
        open={openModal === 'box'}
        onClose={() => setOpenModal(null)}
        rules={rules}
        activeCategory={activeCategory}
        activeGroup={selectedRule?.group}
        onApplyRules={commitRules}
      />

      <PriceTierPlanner
        open={openModal === 'price'}
        onClose={() => setOpenModal(null)}
        adapter={adapter}
        rules={rules}
        voicePackId={voicePackId}
        onApplyRules={commitRules}
      />

      <EquipmentBasePlanner
        open={openModal === 'equip'}
        onClose={() => setOpenModal(null)}
        catalog={catalog}
        rules={rules}
        voicePackId={voicePackId}
        onApplyRules={commitRules}
      />

      <ModGroupSelector
        open={openModal === 'mods'}
        onClose={() => setOpenModal(null)}
        adapter={adapter}
        initialMods={selectedRule?.conditions.explicitMods?.mods || []}
        initialOp={selectedRule?.conditions.explicitMods?.op || '>='}
        initialCount={selectedRule?.conditions.explicitMods?.count || 1}
        onApply={(mods, op, count) => {
          if (!selectedRule) return;
          updateRuleById(selectedRule.id, {
            ...selectedRule,
            conditions: {
              ...selectedRule.conditions,
              explicitMods: mods.length ? { op, count, mods } : undefined,
            },
          });
          adapter.onToast(`已将 ${mods.length} 条词缀写入当前规则`, 'ok');
        }}
      />

      <GlobalOpsDialog
        open={openModal === 'global'}
        onClose={() => setOpenModal(null)}
        rules={rules}
        voicePackId={voicePackId}
        customSounds={customSounds}
        compatPricePatch={compatPricePatch}
        onToggleCompatPricePatch={setCompatPricePatch}
        onImportCustomSound={adapter.importCustomSound ? handleImportCustomSound : undefined}
        onApplyRules={commitRules}
      />

      <DropSimulatorDialog
        open={openModal === 'sim'}
        onClose={() => setOpenModal(null)}
        rules={rules}
        catalog={catalog}
        onJumpToRule={(rid) => {
          setActiveCategory('all');
          setSearchText('');
          setSelectedRuleId(rid);
        }}
      />

      <ExportInstallDialog
        open={openModal === 'export'}
        onClose={() => setOpenModal(null)}
        adapter={adapter}
        rules={rules}
        voicePackId={voicePackId}
        compatPricePatch={compatPricePatch}
        importId={importId}
        defaultFilename={sourceFilename}
      />
    </div>
  );
}
