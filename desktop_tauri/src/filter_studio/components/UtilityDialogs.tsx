import { useEffect, useMemo, useState } from 'preact/hooks';
import { CONDITION_FIELD_SPECS, DEFAULT_SANDBOX_SAMPLES, pickDefaultVoiceCueForRule, RARITY_CN_MAP } from '../catalogData';
import { applyGlobalOperation, serializeAstToFilter, serializeSingleRule, simulateDropLocal } from '../filterAst';
import { MinimapGlyph, rgbaCss } from './GroundBannerPreview';
import { StudioDialog } from './StudioDialog';
import type { FilterStudioAdapter, SandboxDropSample, StudioCatalog, VisualFilterRule } from '../types';

/* ============================================================================
   1. Modular "Add / Remove Rule Conditions & Style Fields" Matrix Modal
   ============================================================================ */

export function AddConditionsDialog({
  open,
  onClose,
  rule,
  onChangeRule,
}: {
  open: boolean;
  onClose: () => void;
  rule: VisualFilterRule;
  onChangeRule: (next: VisualFilterRule) => void;
}) {
  const isOn = (key: string, kind: string): boolean => {
    if (kind === 'style') {
      const val = (rule.style as any)[key];
      if (val === undefined) return false;
      if (typeof val === 'boolean') return val;
      if (typeof val === 'object' && 'enabled' in val) return Boolean(val.enabled);
      return true;
    }
    return (rule.conditions as any)[key] !== undefined;
  };

  const toggleField = (spec: (typeof CONDITION_FIELD_SPECS)[number]) => {
    const active = isOn(spec.key, spec.kind);
    if (spec.kind === 'style') {
      const st = { ...rule.style } as any;
      if (active) {
        if (spec.key === 'minimapIcon' || spec.key === 'playEffect' || spec.key === 'alertSound' || spec.key === 'customSound') {
          st[spec.key] = { ...st[spec.key], enabled: false };
        } else {
          delete st[spec.key];
        }
      } else {
        if (spec.key === 'textColor') st.textColor = [255, 232, 168, 255];
        else if (spec.key === 'bgColor') st.bgColor = [24, 18, 28, 242];
        else if (spec.key === 'borderColor') st.borderColor = [230, 184, 106, 255];
        else if (spec.key === 'fontSize') st.fontSize = 38;
        else if (spec.key === 'minimapIcon') st.minimapIcon = { enabled: true, size: 1, color: 'Yellow', shape: 'Star' };
        else if (spec.key === 'playEffect') st.playEffect = { enabled: true, color: 'Yellow', temp: false };
        else if (spec.key === 'alertSound') st.alertSound = { enabled: true, id: '1', volume: 240 };
        else if (spec.key === 'customSound') st.customSound = { enabled: true, path: `PoE2Lab_xinglan_sweet/${pickDefaultVoiceCueForRule(rule)}`, volume: 260, optional: true };
        else if (spec.key === 'disableDropSound') st.disableDropSound = true;
      }
      onChangeRule({ ...rule, style: st });
      return;
    }

    const conds = { ...rule.conditions } as any;
    if (active) {
      delete conds[spec.key];
    } else {
      if (spec.key === 'classes') conds.classes = [];
      else if (spec.key === 'baseTypes') conds.baseTypes = [];
      else if (spec.key === 'rarity') conds.rarity = { op: '==', value: 'Rare' };
      else if (spec.key === 'explicitMods') conds.explicitMods = { op: '>=', count: 1, mods: [] };
      else if (spec.kind === 'numeric') conds[spec.key] = { ...(spec.defaultVal || { op: '>=', value: 1 }) };
      else if (spec.kind === 'bool') conds[spec.key] = true;
    }
    onChangeRule({ ...rule, conditions: conds });
  };

  const groups: Array<[string, string]> = [
    ['core', '核心匹配条件'],
    ['numeric', '数值与阶位条件 (PoE2 1.0)'],
    ['defense', '防御属性 / 插槽 / 格数'],
    ['flag', '特殊状态标记'],
    ['style', '外观与音效指令'],
  ];

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="⚙ 添加 / 删除规则条件与外观字段"
      subtitle="按需勾选当前规则需要的 PoE2 1.0 条件与外观指令，未勾选的字段自动隐藏，界面永远清爽"
      width={940}
      footer={
        <div style={{ marginLeft: 'auto' }}>
          <button type="button" class="fs-btn fs-btn-gold" onClick={onClose}>完成配置</button>
        </div>
      }
    >
      {groups.map(([gid, glabel]) => {
        const list = CONDITION_FIELD_SPECS.filter((s) => s.group === gid);
        return (
          <div key={gid} style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div class="fs-card-title">{glabel}</div>
            <div class="fs-cond-grid">
              {list.map((spec) => {
                const on = isOn(spec.key, spec.kind);
                return (
                  <label key={spec.key} class={`fs-cond-check ${on ? 'on' : ''}`} title={spec.hint}>
                    <input type="checkbox" checked={on} onChange={() => toggleField(spec)} />
                    <span>{spec.label}</span>
                  </label>
                );
              })}
            </div>
          </div>
        );
      })}
    </StudioDialog>
  );
}

/* ============================================================================
   2. Raw Code Viewer Modal (单条规则 + 完整 .filter 代码查看)
   ============================================================================ */

export function CodeViewerDialog({
  open,
  onClose,
  rule,
  allRules,
  compatPricePatch,
  initialTab = 'single',
  onToast,
}: {
  open: boolean;
  onClose: () => void;
  rule: VisualFilterRule | null;
  allRules: VisualFilterRule[];
  compatPricePatch: boolean;
  initialTab?: 'single' | 'full';
  onToast: (msg: string, kind?: 'ok' | 'err' | 'info') => void;
}) {
  const [tab, setTab] = useState<'single' | 'full'>(initialTab);
  useEffect(() => {
    if (open) setTab(initialTab);
  }, [open, initialTab]);
  const code = useMemo(() => {
    if (tab === 'single' && rule) {
      return serializeSingleRule(rule, { compatPricePatch });
    }
    return serializeAstToFilter(allRules, { compatPricePatch });
  }, [tab, rule, allRules, compatPricePatch]);

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="</> 过滤规则源码实时查看（自动中→英官盘规范）"
      subtitle="可视化编辑实时同步输出标准 PoE2 1.0 .filter 语法，零语法错误"
      width={780}
      footer={
        <>
          <div class="fs-seg">
            <button type="button" class={`fs-seg-btn ${tab === 'single' ? 'active' : ''}`} onClick={() => setTab('single')}>
              当前选中规则
            </button>
            <button type="button" class={`fs-seg-btn ${tab === 'full' ? 'active' : ''}`} onClick={() => setTab('full')}>
              完整过滤文件 ({allRules.filter((r) => r.enabled).length} 条)
            </button>
          </div>
          <button
            type="button"
            class="fs-btn fs-btn-gold"
            onClick={() => {
              navigator.clipboard?.writeText(code).then(() => onToast('已复制过滤代码到剪贴板！', 'ok'));
            }}
          >
            📋 一键复制代码
          </button>
        </>
      }
    >
      <pre class="fs-code-pre">{code}</pre>
    </StudioDialog>
  );
}

/* ============================================================================
   3. Global Operations Modal (全局批量操作)
   ============================================================================ */

export function GlobalOpsDialog({
  open,
  onClose,
  rules,
  voicePackId,
  compatPricePatch,
  onToggleCompatPricePatch,
  onApplyRules,
}: {
  open: boolean;
  onClose: () => void;
  rules: VisualFilterRule[];
  voicePackId: string;
  compatPricePatch: boolean;
  onToggleCompatPricePatch: (v: boolean) => void;
  onApplyRules: (next: VisualFilterRule[], msg: string) => void;
}) {
  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="⚙ 全局批量操作（作用于当前过滤器全部显示规则）"
      subtitle="一键调整全部字号、框体护眼尺寸、光柱、小地图图标或切换音效体系"
      width={680}
    >
      <div class="fs-card">
        <div class="fs-card-title">全局字号与掉落框尺寸（老人护眼大框）</div>
        <div class="fs-toolbar-group">
          <button type="button" class="fs-btn" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'font_delta', delta: 2 }), '全部显示规则字号 +2')}>
            全部字号 +2
          </button>
          <button type="button" class="fs-btn" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'font_delta', delta: -2 }), '全部显示规则字号 -2')}>
            全部字号 -2
          </button>
          <button type="button" class="fs-btn fs-btn-cyan" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'box_preset', preset: 'compact' }), '已套用「紧凑小框」尺寸')}>
            紧凑小框
          </button>
          <button type="button" class="fs-btn fs-btn-cyan" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'box_preset', preset: 'comfort_large' }), '已套用「舒适大框」尺寸')}>
            舒适加大框
          </button>
          <button type="button" class="fs-btn fs-btn-gold" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'box_preset', preset: 'elder_xl' }), '已套用「护眼超大框 (≥42号)」')}>
            护眼超大框 (≥42)
          </button>
        </div>
      </div>

      <div class="fs-card">
        <div class="fs-card-title">全局音效模式切换</div>
        <div class="fs-toolbar-group">
          <button type="button" class="fs-btn fs-btn-emerald" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'sound_mode', mode: 'voice', voicePackId }), '已全部切换为当前原创女声音效')}>
            🎵 全部使用原创女声音效
          </button>
          <button type="button" class="fs-btn fs-btn-cyan" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'sound_mode', mode: 'builtin' }), '已全部转换为内置系统音效 (1–16)，零外部文件依赖')}>
            🔊 全部改用内置系统音效 (1–16)
          </button>
          <button type="button" class="fs-btn fs-btn-danger" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'sound_mode', mode: 'mute' }), '已静音全部规则')}>
            🔇 全部静音
          </button>
        </div>
      </div>

      <div class="fs-card">
        <div class="fs-card-title">全局光柱、图标与物价补丁兼容</div>
        <div class="fs-toolbar-group">
          <button type="button" class="fs-btn" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'beams', enabled: true }), '已开启全部高价掉落光柱')}>
            开启全部光柱
          </button>
          <button type="button" class="fs-btn" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'beams', enabled: false }), '已关闭全部掉落光柱')}>
            关闭全部光柱
          </button>
          <button type="button" class="fs-btn" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'icons', enabled: true }), '已开启全部小地图图标')}>
            开启小地图图标
          </button>
          <button type="button" class="fs-btn" onClick={() => onApplyRules(applyGlobalOperation(rules, { type: 'icons', enabled: false }), '已关闭全部小地图图标')}>
            关闭小地图图标
          </button>
        </div>
        <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, marginTop: 4, cursor: 'pointer' }}>
          <input type="checkbox" checked={compatPricePatch} onChange={(e) => onToggleCompatPricePatch(e.currentTarget.checked)} />
          <span>兼容地面物价补丁（导出时自动放宽 BaseType 精确匹配 `==`，防止带价签底材漏显）</span>
        </label>
      </div>
    </StudioDialog>
  );
}

/* ============================================================================
   4. Offline Drop Simulator Modal (掉落命中模拟器 + 一键定位规则)
   ============================================================================ */

export function DropSimulatorDialog({
  open,
  onClose,
  rules,
  catalog,
  onJumpToRule,
}: {
  open: boolean;
  onClose: () => void;
  rules: VisualFilterRule[];
  catalog: StudioCatalog;
  onJumpToRule: (ruleId: string) => void;
}) {
  const samples = catalog.sandboxDrops.length ? catalog.sandboxDrops : DEFAULT_SANDBOX_SAMPLES;
  const [drop, setDrop] = useState<SandboxDropSample>(samples[1] || DEFAULT_SANDBOX_SAMPLES[1]);

  const sim = useMemo(() => simulateDropLocal(rules, drop), [rules, drop]);

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title="🎯 离线掉落命中模拟器 & 逐行溯源"
      subtitle="点选常见 1.0 掉落样本或自定义任意物品属性，0ms 验证是否命中正确规则、是否误隐藏"
      width={860}
    >
      <div class="fs-chip-list">
        {samples.map((s) => (
          <button key={s.id} type="button" class={`fs-chip ${drop.id === s.id ? 'active' : ''}`} onClick={() => setDrop({ ...s })}>
            {s.name_cn}{s.stack > 1 ? ` ×${s.stack}` : ''}
          </button>
        ))}
      </div>

      <div class="fs-card" style={{ display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 8 }}>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>英文底材名</span>
          <input class="fs-input" value={drop.name_en} onInput={(e) => setDrop({ ...drop, id: 'custom', name_en: e.currentTarget.value, name_cn: e.currentTarget.value })} />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>物品分类</span>
          <input class="fs-input" value={drop.class_en} onInput={(e) => setDrop({ ...drop, id: 'custom', class_en: e.currentTarget.value })} />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>稀有度</span>
          <select class="fs-select" value={drop.rarity} onChange={(e) => setDrop({ ...drop, id: 'custom', rarity: e.currentTarget.value as any })}>
            {(['Normal', 'Magic', 'Rare', 'Unique'] as const).map((r) => <option key={r} value={r}>{RARITY_CN_MAP[r]}</option>)}
          </select>
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>物品等级 / 区域等级</span>
          <input class="fs-input" type="number" value={drop.ilvl} onInput={(e) => setDrop({ ...drop, id: 'custom', ilvl: Number(e.currentTarget.value) || 80 })} />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>堆叠数量</span>
          <input class="fs-input" type="number" min={1} value={drop.stack} onInput={(e) => setDrop({ ...drop, id: 'custom', stack: Math.max(1, Number(e.currentTarget.value) || 1) })} />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>引路石阶位</span>
          <input class="fs-input" type="number" min={0} max={16} value={drop.waystone_tier} onInput={(e) => setDrop({ ...drop, id: 'custom', waystone_tier: Number(e.currentTarget.value) || 0 })} />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>未鉴定阶级</span>
          <input class="fs-input" type="number" min={0} max={5} value={drop.unid_tier} onInput={(e) => setDrop({ ...drop, id: 'custom', unid_tier: Number(e.currentTarget.value) || 0 })} />
        </label>
        <label style={{ display: 'flex', flexDirection: 'column', gap: 3, fontSize: 11.5 }}>
          <span>品质 / 孔数</span>
          <div style={{ display: 'flex', gap: 4 }}>
            <input class="fs-input" style={{ width: '50%' }} type="number" value={drop.quality} title="品质" onInput={(e) => setDrop({ ...drop, id: 'custom', quality: Number(e.currentTarget.value) || 0 })} />
            <input class="fs-input" style={{ width: '50%' }} type="number" value={drop.sockets} title="孔数" onInput={(e) => setDrop({ ...drop, id: 'custom', sockets: Number(e.currentTarget.value) || 0 })} />
          </div>
        </label>
      </div>

      {/* Live Drop Simulation Outcome */}
      <div class="fs-terrain-banner" style={{ minHeight: 96 }}>
        {sim.action === 'Hide' ? (
          <div style={{ color: 'var(--fs-crimson)', fontWeight: 700, fontSize: 14 }}>
            🚫 模拟结果：被规则隐藏（{sim.finalRuleTitle}）
          </div>
        ) : (
          <div class="fs-terrain-stage">
            {sim.minimapIcon?.enabled && <MinimapGlyph shape={sim.minimapIcon.shape} color={sim.minimapIcon.color} size={24} />}
            <div
              class="fs-drop-plate"
              style={{
                color: rgbaCss(sim.textColor, '#f3f4f8'),
                backgroundColor: rgbaCss(sim.bgColor, 'rgba(18,18,24,0.9)'),
                borderColor: rgbaCss(sim.borderColor, 'rgba(230,184,106,0.8)'),
                fontSize: `${Math.round(11 + ((sim.fontSize - 18) / 27) * 13)}px`,
              }}
            >
              {drop.name_cn} {drop.stack > 1 ? `×${drop.stack}` : ''}
            </div>
          </div>
        )}
        <div class="fs-terrain-meta">
          <span>最终命中：{sim.finalRuleTitle}</span>
          <span>·</span>
          <span>{sim.soundLabel}</span>
          {sim.matchedRuleIds.length > 0 && (
            <button
              type="button"
              class="fs-btn fs-btn-sm fs-btn-gold"
              style={{ height: 22 }}
              onClick={() => {
                onJumpToRule(sim.matchedRuleIds[sim.matchedRuleIds.length - 1]);
                onClose();
              }}
            >
              定位并编辑此规则 →
            </button>
          )}
        </div>
      </div>

      {sim.trace.length > 0 && (
        <div class="fs-card" style={{ gap: 4 }}>
          <div class="fs-card-title">命中溯源链</div>
          {sim.trace.map((line, i) => (
            <div key={i} style={{ fontSize: 11.5, color: 'var(--fs-text-2)' }}>• {line}</div>
          ))}
        </div>
      )}
    </StudioDialog>
  );
}

/* ============================================================================
   5. Export / Install to Game / Share Modal (过滤下载与安装弹窗)
   ============================================================================ */

export function ExportInstallDialog({
  open,
  onClose,
  adapter,
  rules,
  voicePackId,
  compatPricePatch,
  importId,
  defaultFilename,
}: {
  open: boolean;
  onClose: () => void;
  adapter: FilterStudioAdapter;
  rules: VisualFilterRule[];
  voicePackId: string;
  compatPricePatch: boolean;
  importId?: number;
  defaultFilename: string;
}) {
  const [soundMode, setSoundMode] = useState<'voice' | 'builtin'>('voice');
  const [filename, setFilename] = useState(defaultFilename || 'PoE2Lab_Visual.filter');
  const [busy, setBusy] = useState(false);
  const [shareTitle, setShareTitle] = useState('');
  const [shareSummary, setShareSummary] = useState('');

  const enabledCount = rules.filter((r) => r.enabled).length;

  async function doOutput(exportOnly: boolean) {
    setBusy(true);
    try {
      const text = serializeAstToFilter(rules, {
        title: filename.replace(/\.filter$/i, ''),
        soundMode,
        compatPricePatch,
      });
      const res = await adapter.saveOrInstallFilter({
        filterText: text,
        filename: filename.endsWith('.filter') ? filename : `${filename}.filter`,
        voicePackId,
        soundMode,
        exportOnly,
        importId,
      });
      if (res.cancelled) return;
      adapter.onToast(res.message, res.ok ? 'ok' : 'err');
      if (res.ok) onClose();
    } catch (err: any) {
      adapter.onToast(`保存失败：${String(err)}`, 'err');
    } finally {
      setBusy(false);
    }
  }

  async function doShare() {
    if (!adapter.shareToCommunity) return;
    if (!shareTitle.trim()) {
      adapter.onToast('请先填写分享标题', 'err');
      return;
    }
    setBusy(true);
    try {
      const text = serializeAstToFilter(rules, { title: shareTitle.trim(), soundMode, compatPricePatch });
      const res = await adapter.shareToCommunity(text, shareTitle.trim(), shareSummary.trim());
      adapter.onToast(res.message, res.ok ? 'ok' : 'err');
    } finally {
      setBusy(false);
    }
  }

  return (
    <StudioDialog
      open={open}
      onClose={onClose}
      title={adapter.platform === 'desktop' ? '💾 安装到游戏目录 / 导出 .filter' : '💾 下载 .filter 文件 / 分享方案'}
      subtitle={`当前共 ${enabledCount} 条已启用规则 · 自动 UTF-8 无 BOM 编码（国服 / 国际服双端零报错）`}
      width={660}
      footer={
        <>
          <button type="button" class="fs-btn" disabled={busy} onClick={() => void doOutput(true)}>
            {adapter.platform === 'desktop' ? '另存为 .filter 文件' : '⬇ 下载 .filter 文件'}
          </button>
          {adapter.platform === 'desktop' && (
            <button type="button" class="fs-btn fs-btn-gold" disabled={busy} onClick={() => void doOutput(false)}>
              {busy ? '正在部署...' : '🚀 一键安装进游戏并同步女声音效'}
            </button>
          )}
        </>
      }
    >
      <div class="fs-card">
        <div class="fs-card-title">1. 选择音效输出模式</div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
          <label class={`fs-cond-check ${soundMode === 'voice' ? 'on' : ''}`} style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700 }}>
              <input type="radio" name="fs_smode" checked={soundMode === 'voice'} onChange={() => setSoundMode('voice')} />
              🎵 原创女声语音包模式（推荐）
            </span>
            <span style={{ fontSize: 11, opacity: 0.78 }}>
              {adapter.platform === 'desktop'
                ? '安装时自动同步 112 条原创女声 MP3 到游戏过滤目录，开箱即用'
                : '保留自定义女声路径，配合桌面助手或配套语音包使用'}
            </span>
          </label>
          <label class={`fs-cond-check ${soundMode === 'builtin' ? 'on' : ''}`} style={{ flexDirection: 'column', alignItems: 'flex-start', gap: 4 }}>
            <span style={{ display: 'flex', alignItems: 'center', gap: 6, fontWeight: 700 }}>
              <input type="radio" name="fs_smode" checked={soundMode === 'builtin'} onChange={() => setSoundMode('builtin')} />
              🔊 纯内置系统音效（零外部音频）
            </span>
            <span style={{ fontSize: 11, opacity: 0.78 }}>
              全部自动降级为 PoE2 官方 1–16 号系统提示音，单文件即放即用，无需语音包
            </span>
          </label>
        </div>
      </div>

      <div class="fs-card">
        <div class="fs-card-title">2. 过滤器文件名</div>
        <input
          class="fs-input"
          value={filename}
          onInput={(e) => setFilename(e.currentTarget.value)}
          placeholder="PoE2Lab_Visual.filter"
        />
      </div>

      {adapter.shareToCommunity && (
        <div class="fs-card">
          <div class="fs-card-title">3. 生成分享码（可选，分享到社区广场）</div>
          <div style={{ display: 'flex', gap: 6 }}>
            <input class="fs-input" style={{ flex: 1 }} placeholder="方案标题（如：1.0 电箭极速清屏过滤）" value={shareTitle} onInput={(e) => setShareTitle(e.currentTarget.value)} />
            <button type="button" class="fs-btn fs-btn-cyan" disabled={busy} onClick={() => void doShare()}>
              生成社区分享码
            </button>
          </div>
          <input class="fs-input" placeholder="简短说明（可选）" value={shareSummary} onInput={(e) => setShareSummary(e.currentTarget.value)} />
        </div>
      )}
    </StudioDialog>
  );
}
