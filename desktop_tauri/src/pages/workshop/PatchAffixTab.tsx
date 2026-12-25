import { useState } from 'preact/hooks';
import { api, patchGameDir } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { hasRates, marketInfo } from '../../state/realmMarket';
import { SegmentedControl, ToggleSwitch } from '../../components/UiKit';
import { usePatchConfirmation } from '../../components/PatchConfirmation';
import { LocalPatchPanel } from './LocalPatchPanel';
import { ItemIconControls } from './ItemIconControls';
import { amountText, itemAmount } from './iconPricing';
import { affixLegend, gearTintEnabled, rollColors, tierLegend } from './affixColors';

const FIVE_PRICE_TIERS = [
  { key: 'low', label: '低阶', fallback: '#94A3B8' },
  { key: 'chaos', label: '混沌阶', fallback: '#38BDF8' },
  { key: 'high_chaos', label: '高混沌阶', fallback: '#C084FC' },
  { key: 'divine', label: '神圣阶', fallback: '#E6B86A' },
  { key: 'top_divine', label: '顶级大货', fallback: '#F87171' },
];

const PRICE_TEMPLATES = [
  { label: '全量 · 有价即标 D/C/E', style: 'equals_suffix', marker: 'tier', min: 0, chaos: 3, zh: false, colors: [] },
  { label: '均衡 · D/C/E', style: 'equals_suffix', marker: 'tier', min: 1, chaos: 3, zh: false, colors: [] },
  { label: '开荒 · 中文全显', style: 'suffix', marker: '', min: 0, chaos: 1, zh: true,
    colors: ['#CCD6E0', '#97F5DA', '#62CCFF', '#FFDD89', '#FF9985'] },
  { label: '终局 · 10 崇起', style: 'prefix', marker: 'tier', min: 10, chaos: 2, zh: true,
    colors: ['#929CB0', '#7ACBE8', '#EFA6FF', '#FFE765', '#FF647A'] },
  { label: '精简 · 仅 D/E', style: 'markup', marker: '', min: 1, chaos: 0, zh: false,
    colors: ['#B4BCC7', '#91A6BE', '#9DBCE6', '#96D4FF', '#FFED98'] },
];

const ALERTS = [
  { key: 'enable_map_hazards', label: '☠ 地图危险', hint: '反伤、禁回复、禁偷取与降低最大抗性' },
  { key: 'enable_negative_red_alerts', label: '☠ 负值预警', hint: '标注描述中明确的负值区间' },
  { key: 'enable_sanctum_expedition_chest_monster', label: '⚠ 终局危险', hint: '试炼、探险、宝箱和怪物' },
  { key: 'enable_reward_alerts', label: '★ 终局收益', hint: '祭祀、日志、试炼、精髓等收益词缀' },
  { key: 'enable_foretold_bounty_alerts', label: '★ 预言悬赏', hint: '关注清单，非实时估价' },
];

const QOL_NINE_ITEMS = [
  { key: 'enable_mappins_campaign_rewards', label: '剧情地图永久属性与天赋点奖励标记' },
  { key: 'enable_vaal_temple_rooms_medallions', label: '瓦尔神庙房间与奖章高价值提示' },
  { key: 'enable_chaos_trial_ultimatum', label: '混沌试炼 / 最后通牒高危词缀预警' },
  { key: 'enable_high_value_chests', label: '终局高价值保险箱与异界特殊宝箱标注' },
  { key: 'enable_sekhema_seven_blessings', label: '丝克玛圣所七大祝福与负增益红警' },
  { key: 'enable_endgame_good_maps', label: '异界高密度优质图布局评级标识' },
  { key: 'enable_sailing_20_islands', label: '航海 20 处传言 · 按地图识别目的地' },
  { key: 'enable_npc_tags_and_talk', label: 'NPC 功能标签与快捷交互精简' },
  { key: 'enable_short_commands_and_extras', label: '12 组快捷斜杠短指令与阿拉伯数字优化' },
];

const DEFAULT_QOL = Object.fromEntries(QOL_NINE_ITEMS.map(({ key }) => [key, true]));

function previewFormattedTag(
  name: string,
  exVal: number,
  isDivine: boolean,
  d2e: number,
  d2c: number,
  pc: Record<string, any>,
): string {
  const enableC = pc.enable_c ?? true;
  const enableE = pc.enable_e ?? true;
  const lblD = String(pc.label_d || 'D');
  const lblC = String(pc.label_c || 'C');
  const lblE = String(pc.label_e || 'E');
  const style = String(pc.style || 'equals_suffix');
  const divShow = String(pc.divine_show_in || 'auto');

  let priceStr = '';
  if (isDivine) {
    const unit = divShow === 'auto' ? (enableE ? 'e' : enableC ? 'c' : 'd') : divShow;
    if (unit === 'd') priceStr = `1${lblD}`;
    else if (unit === 'c') priceStr = `${amountText(d2c)}${lblC}`;
    else priceStr = `${amountText(d2e)}${lblE}`;
  } else {
    priceStr = itemAmount(exVal, d2e, d2c, pc);
    if (!priceStr) return name;
  }

  if (pc.marker === 'star' || (pc.marker === 'tier' && exVal / d2e >= 10)) priceStr = `★${priceStr}`;
  else if (pc.marker === 'diamond' || (pc.marker === 'tier' && exVal / d2e >= 1)) priceStr = `◆${priceStr}`;
  if (style === 'prefix') return `[${priceStr}] ${name}`;
  if (style === 'suffix') return `${name} [${priceStr}]`;
  if (style === 'markup' && !/[\[\]|]/.test(name)) return `[${priceStr}|${name}]`;
  return `${name}=${priceStr}`;
}

export function PatchAffixTab() {
  const { config, market, patchConfig, setWorkshopTab, pushToast } = useAppStore();
  const [patchAlert, setPatchAlert] = useState<{
    kind: 'ok' | 'err';
    detail: string;
    suggestion?: string;
  } | null>(null);
  const [keyword, setKeyword] = useState('');
  const [saving, setSaving] = useState(false);

  const ppo: Record<string, any> = config?.price_patch_options || {};
  const palette = ppo.price_palette || {};
  const qolPack = { ...DEFAULT_QOL, ...ppo.qol_config, ...ppo.qol_pack };
  const pcc: Record<string, any> = {
    enable_d: true,
    enable_c: true,
    enable_e: true,
    d_min_d: 1.0,
    c_min_c: 3.0,
    label_d: 'D',
    label_c: 'C',
    label_e: 'E',
    divine_show_in: 'auto',
    style: ppo.price_tag_style || ppo.style || 'equals_suffix',
    min_exalted: ppo.min_exalted ?? 0,
    ...ppo.price_currency_cfg,
    ...ppo.price_currency_config,
    hide_1c: !!ppo.hide_1c,
  };
  const csd = ppo.csd_config || {};
  const gearTint = gearTintEnabled(ppo);
  const csdPalette = ppo.csd_palette ?? csd.palette ?? 'native';
  const rules = ppo.custom_affix_rules ?? csd.custom_affix_rules;
  const customRules: any[] = Array.isArray(rules) ? rules : [];
  const alertFlags = Object.fromEntries(ALERTS.map(({ key }) =>
    [key, Boolean(ppo[key] ?? csd[key] ?? ppo.include_map_hazards ?? true)]));

  const realm = config?.realm === 'cn' ? 'cn' : 'global';
  const showRates = market?.realm === realm && hasRates(market);
  const { d2e = 0, d2c = 0 } = market || {};
  const activeGameDir = patchGameDir(config, realm);
  const target = `${realm}:${activeGameDir}`;
  const { runPatch, stage, confirmation } = usePatchConfirmation(target);
  const enableZh = realm === 'global' && Boolean(ppo.include_global_zh ?? ppo.apply_zh_translation);
  const enableIcons = Boolean(ppo.include_icon_overhaul ?? ppo.apply_icon_overhaul ?? true);
  const enablePrices = Boolean(ppo.custom_apply_price_labels ?? (!ppo.cn_zero_rename_v3 && (ppo.apply_price_labels ?? true)));

  const updatePpo = async (patch: Record<string, any>) => {
    if (saving) return null;
    setSaving(true);
    try {
      // ConfigStore deep-merges the patch. Never send a stale copy of another
      // tab's custom prices or overwrite an encyclopedia export while saving.
      return await patchConfig({ price_patch_options: patch });
    } finally {
      setSaving(false);
    }
  };

  const updatePcc = (patch: Record<string, any>) => {
    const next = { ...pcc, ...patch };
    if (!next.enable_d && !next.enable_c && !next.enable_e) {
      pushToast('请至少保留一种标价通货。', 'info');
      return;
    }
    updatePpo({ price_currency_config: next, style: next.style, price_tag_style: next.style, min_exalted: next.min_exalted });
  };

  const selectPriceTemplate = (index: number) => {
    const preset = PRICE_TEMPLATES[index];
    if (!preset) return;
    const next = {
      ...pcc, enable_d: true, enable_c: !!preset.chaos, enable_e: true, d_min_d: 1,
      c_min_c: preset.chaos || 3, min_exalted: preset.min, style: preset.style,
      marker: preset.marker, divine_show_in: 'auto', hide_1c: false,
      label_d: preset.zh ? '神' : 'D', label_c: preset.zh ? '混' : 'C', label_e: preset.zh ? '崇' : 'E',
    };
    updatePpo({
      price_currency_config: next, style: next.style, price_tag_style: next.style,
      min_exalted: next.min_exalted, hide_1c: false, custom_apply_price_labels: true,
      price_palette: Object.fromEntries(FIVE_PRICE_TIERS.map(({ key }, i) => [key, preset.colors[i] || 'auto'])),
    });
  };

  const updatePalette = (tierKey: string, hex: string) =>
    updatePpo({ price_palette: { ...palette, [tierKey]: hex } });

  const toggleQol = (qolKey: string, val: boolean) => {
    const pack = { ...qolPack, [qolKey]: val };
    return updatePpo({ qol_pack: pack, qol_config: pack });
  };

  const selectQol = (mode: string) => {
    const campaign = ['enable_mappins_campaign_rewards', 'enable_npc_tags_and_talk', 'enable_short_commands_and_extras'];
    const trials = ['enable_chaos_trial_ultimatum', 'enable_sekhema_seven_blessings', 'enable_vaal_temple_rooms_medallions'];
    const pack = Object.fromEntries(QOL_NINE_ITEMS.map(({ key }) => [key, mode === 'all'
      || (mode === 'campaign' && campaign.includes(key)) || (mode === 'trials' && trials.includes(key))
      || (mode === 'endgame' && !campaign.includes(key))]));
    updatePpo({ qol_config: pack, qol_pack: pack });
  };

  const removeCustomRule = async (idx: number) => {
    const next = customRules.filter((_, i) => i !== idx);
    if (await updatePpo({ custom_affix_rules: next })) pushToast('已移除该条自定义词缀染色规则', 'info');
  };

  const editRule = (idx: number, patch: Record<string, unknown>) =>
    updatePpo({ custom_affix_rules: customRules.map((rule, i) => i === idx ? { ...rule, ...patch } : rule) });

  async function addKeyword() {
    const text = keyword.trim();
    const normalized = text.replace(/[^\p{L}]/gu, '').toLowerCase();
    if (normalized.length < 2 || /[{}<>[\]|]/.test(text)) {
      pushToast('请填写至少两个文字组成的词缀关键词，例如「最大生命」。', 'info');
      return;
    }
    if (customRules.some(r => !r.stat_id && String(r.keyword || '').replace(/[^\p{L}]/gu, '').toLowerCase() === normalized)) {
      pushToast('已有相同关键词，可直接编辑现有规则。', 'info');
      return;
    }
    const rule = { keyword: text, label: text, color_hex: '#E6B86A', badge: '★高价值·', min_val: null };
    if (await updatePpo({ custom_affix_rules: [rule, ...customRules] })) setKeyword('');
  }

  async function applyCustomBundle() {
    if (!activeGameDir.trim()) {
      pushToast('请先在设置中配置游戏目录。', 'err');
      return;
    }
    setPatchAlert(null);
    try {
      const options = {
        ...ppo,
        ...alertFlags,
        apply_zh_translation: enableZh,
        apply_icon_overhaul: enableIcons,
        apply_price_labels: enablePrices,
        cn_zero_rename_v3: !enablePrices,
        apply_tablet_isolation: ppo.tablet_isolated_mode ?? true,
        qol_config: qolPack,
        price_currency_config: pcc,
        style: pcc.style,
        price_tag_style: pcc.style,
        min_exalted: pcc.min_exalted,
      };
      const res = await runPatch('安装工坊自定义补丁', (token, mode) =>
        api.patchApplyBundle(activeGameDir, 'custom', options, token, mode),
      );
      if (!res) return;
      if (!res.ok) {
        setPatchAlert({
          kind: 'err',
          detail: res?.error || res?.message || '自定义补丁应用失败',
          suggestion: res?.suggestion,
        });
        pushToast(res?.error || res?.message || '自定义补丁应用失败', 'err');
      } else {
        setPatchAlert({ kind: 'ok', detail: res?.message || '自定义补丁方案已编译写入！' });
        pushToast(res?.message || '自定义补丁方案已编译写入！', 'ok');
      }
    } catch (err: any) {
      setPatchAlert({ kind: 'err', detail: String(err) });
      pushToast(`自定义补丁应用失败：${String(err)}`, 'err');
    }
  }

  const tierColor = (key: string, fb: string) =>
    palette[key] && palette[key] !== 'auto' ? palette[key] : fb;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {confirmation}
      <LocalPatchPanel key={target} gameDir={activeGameDir} stage={stage} runPatch={runPatch} />
      <fieldset style={{ display: 'flex', flexDirection: 'column', gap: 16, border: 0, padding: 0, margin: 0, minWidth: 0 }} disabled={!!stage || saving}>
      {/* 1. Custom Price Currency Unit & Ladder Settings (Full v2 Restoration!) */}
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">地面标价单位与分级档位</h3>
            <p class="panel-sub">
              {realm === 'cn' ? '腾讯国服' : '国际服'} · {marketInfo(market?.realm === realm ? market : null)}
              {showRates && <><br />
              <strong class="mono" style={{ color: 'var(--gold)', marginLeft: 4 }}>
                1 神圣石 = {amountText(d2e)} 崇高石
              </strong>
              <span style={{ margin: '0 6px', opacity: 0.45 }}>·</span>
              <strong class="mono" style={{ color: 'var(--cyan)' }}>
                1 混沌石 = {amountText(d2e / d2c)} 崇高石
              </strong>
              <span style={{ margin: '0 6px', opacity: 0.45 }}>·</span>
              <span>1 神圣 = {amountText(d2c)} 混沌</span>
              </>}
            </p>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <select class="select" aria-label="套用标价模板" value="" onChange={(e) => {
              const key = e.currentTarget.value;
              e.currentTarget.value = '';
              if (key) selectPriceTemplate(Number(key));
            }}>
              <option value="">套用标价模板…</option>
              {PRICE_TEMPLATES.map(({ label }, i) => <option key={label} value={i}>{label}</option>)}
            </select>
            <button class="btn btn-sm" type="button" onClick={() => setWorkshopTab('prices')}>
              本服单品改价
            </button>
            <button type="button" class="btn btn-sm btn-primary" onClick={applyCustomBundle} disabled={!!stage}>
              {stage || '检查并安装当前方案'}
            </button>
          </div>
        </div>

        <div class="grid-3" style={{ gap: 12 }}>
          <div class="field">
            <label class="field-label">标价文字</label>
            <div style={{ display: 'flex', gap: 6 }}>
            <button
              type="button"
              class="btn btn-sm"
              onClick={() => updatePcc({ label_d: 'D', label_c: 'C', label_e: 'E' })}
            >
              简写 D/C/E
            </button>
            <button
              type="button"
              class="btn btn-sm"
              onClick={() => updatePcc({ label_d: '神', label_c: '混', label_e: '崇' })}
            >
              中文 神/混/崇
            </button>
            </div>
          </div>
          <div class="field">
            <label class="field-label">价格标识</label>
            <select class="select" value={pcc.marker || ''} onChange={e => updatePcc({ marker: e.currentTarget.value })}>
              <option value="">不加标识</option>
              <option value="tier">◆ ≥ 1 神圣 · ★ ≥ 10 神圣</option>
              <option value="star">★ 全部星标</option>
              <option value="diamond">◆ 全部菱形</option>
            </select>
          </div>
          <ToggleSwitch checked={!!pcc.hide_1c} onChange={v => updatePpo({ hide_1c: v })}
            label="隐藏 1 混沌标价" hint="仅隐藏折算后显示为 1 混沌的价格。" />
        </div>

        <div class="grid-3" style={{ gap: 12 }}>
          <div class="field">
            <label class="field-label">启用的标价通货单位</label>
            <div style={{ display: 'flex', gap: 12, paddingTop: 4, flexWrap: 'wrap' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 13, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={Boolean(pcc.enable_d ?? true)}
                  disabled={!pcc.enable_c && !pcc.enable_e && !!pcc.enable_d}
                  onChange={(e) => updatePcc({ enable_d: (e.target as HTMLInputElement).checked })}
                />
                <span>神圣石 ({pcc.label_d || 'D'})</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 13, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={Boolean(pcc.enable_c ?? true)}
                  disabled={!pcc.enable_d && !pcc.enable_e && !!pcc.enable_c}
                  onChange={(e) => updatePcc({ enable_c: (e.target as HTMLInputElement).checked })}
                />
                <span>混沌石 ({pcc.label_c || 'C'})</span>
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 13, cursor: 'pointer' }}>
                <input
                  type="checkbox"
                  checked={Boolean(pcc.enable_e ?? true)}
                  disabled={!pcc.enable_d && !pcc.enable_c && !!pcc.enable_e}
                  onChange={(e) => updatePcc({ enable_e: (e.target as HTMLInputElement).checked })}
                />
                <span>崇高石 ({pcc.label_e || 'E'})</span>
              </label>
            </div>
          </div>

          <div class="field">
            <label class="field-label">标价格式（推荐默认「物品=价格」）</label>
            <select class="select" value={pcc.style} onChange={(e) => updatePcc({ style: e.currentTarget.value })}>
              <option value="equals_suffix">物品=价格</option>
              <option value="prefix">[价格] 物品</option>
              <option value="suffix">物品 [价格]</option>
              <option value="markup">[价格|物品]</option>
            </select>
          </div>

          <div class="field">
            <label class="field-label">神圣石自身标价显示</label>
            <select
              class="select"
              value={pcc.divine_show_in || 'auto'}
              onChange={(e) => updatePcc({ divine_show_in: (e.target as HTMLSelectElement).value })}
            >
              <option value="auto">按已启用单位自动换算</option>
              <option value="e">始终折算崇高石（{showRates && amountText(d2e)}{pcc.label_e || 'E'}）</option>
              <option value="c">始终折算混沌石（{showRates && amountText(d2c)}{pcc.label_c || 'C'}）</option>
              <option value="d">仅显示 1{pcc.label_d || 'D'}</option>
            </select>
          </div>
        </div>

        <div class="grid-3" style={{ gap: 12 }}>
          <div class="field">
            <label class="field-label">神圣档门槛：价值 ≥ ? 神圣石显示为 {pcc.label_d || 'D'}</label>
            <input
              class="input mono"
              type="number"
              step="0.1"
              min="0.1"
              value={pcc.d_min_d ?? 1}
              onChange={(e) => updatePcc({ d_min_d: Math.max(0.1, Number((e.target as HTMLInputElement).value) || 1) })}
            />
          </div>
          <div class="field">
            <label class="field-label">混沌档门槛：价值 ≥ ? 混沌石显示为 {pcc.label_c || 'C'}</label>
            <input
              class="input mono"
              type="number"
              step="0.5"
              min="0.5"
              value={pcc.c_min_c ?? 3}
              onChange={(e) => updatePcc({ c_min_c: Math.max(0.5, Number((e.target as HTMLInputElement).value) || 3) })}
            />
          </div>
          <div class="field">
            <label class="field-label">最低标价门槛（低于此崇高数不标价）</label>
            <input
              class="input mono"
              type="number"
              step="1"
              min="0"
              value={pcc.min_exalted ?? 0}
              onChange={(e) => updatePcc({ min_exalted: Math.max(0, Number((e.target as HTMLInputElement).value) || 0) })}
            />
          </div>
        </div>

        {/* Live In-Game Ground Name Preview */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 10,
            flexWrap: 'wrap',
            padding: '10px 12px',
            borderRadius: 8,
            background: '#080a0f',
            border: '1px solid var(--border-subtle)',
          }}
        >
          {!showRates ? '暂无本区服汇率，暂不展示折算预览。' : <>
          <span style={{ fontSize: 12, color: 'var(--text-3)' }}>格式示例（非实际报价）：</span>
          <span class="mono" style={{ fontSize: 13, fontWeight: 700, color: tierColor('top_divine', '#F87171') }}>
            {previewFormattedTag('猎首', d2e * 269, false, d2e, d2c, pcc)}
          </span>
          <span style={{ opacity: 0.3 }}>|</span>
          <span class="mono" style={{ fontSize: 13, fontWeight: 700, color: tierColor('divine', '#E6B86A') }}>
            {previewFormattedTag('神圣石', d2e, true, d2e, d2c, pcc)}
          </span>
          <span style={{ opacity: 0.3 }}>|</span>
          <span class="mono" style={{ fontSize: 13, fontWeight: 700, color: tierColor('divine', '#E6B86A') }}>
            {previewFormattedTag('消减预兆', d2e * 5.2, false, d2e, d2c, pcc)}
          </span>
          <span style={{ opacity: 0.3 }}>|</span>
          <span class="mono" style={{ fontSize: 13, fontWeight: 700, color: tierColor('chaos', '#38BDF8') }}>
            {previewFormattedTag('剥离石', (d2e / d2c) * 5, false, d2e, d2c, pcc)}
          </span>
          <span style={{ opacity: 0.3 }}>|</span>
          <span class="mono" style={{ fontSize: 13, fontWeight: 600, color: tierColor('low', '#94A3B8') }}>
            {previewFormattedTag('混沌石', d2e / d2c, false, d2e, d2c, pcc)}
          </span>
          </>}
        </div>
      </section>

      {/* 2. 5-Tier HEX Truecolor Palette */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">动态 5 档真彩色物价调色盘</h3>
            <p class="panel-sub">模板保留本服单品报价。选「全量」可清除最低门槛和 1 混沌隐藏，单品设为 0 仍隐藏。</p>
          </div>
          <button
            type="button"
            class="btn btn-sm"
            onClick={() =>
              updatePpo({
                price_palette: { low: 'auto', chaos: 'auto', high_chaos: 'auto', divine: 'auto', top_divine: 'auto' },
              })
            }
          >
            重置为智能自动色
          </button>
        </div>

        <div class="grid-3" style={{ gap: 10 }}>
          {FIVE_PRICE_TIERS.map((t) => {
            const val = palette[t.key] && palette[t.key] !== 'auto' ? palette[t.key] : t.fallback;
            return (
              <div
                key={t.key}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '9px 12px',
                  borderRadius: 8,
                  background: 'var(--bg-input)',
                  border: '1px solid var(--border-subtle)',
                }}
              >
                <div>
                  <div style={{ fontSize: 13, fontWeight: 600 }}>{t.label}</div>
                  <div class="mono" style={{ fontSize: 11.5, color: val }}>
                    {palette[t.key] === 'auto' ? '自动渐变色' : val}
                  </div>
                </div>
                <input
                  type="color"
                  value={val}
                  style={{ width: 34, height: 28, border: 0, background: 'transparent', cursor: 'pointer' }}
                  onChange={(e) => updatePalette(t.key, (e.target as HTMLInputElement).value.toUpperCase())}
                />
              </div>
            );
          })}
        </div>
      </section>

      {/* 3. Gear roll highlighting and known affix tiers */}
      <div class="grid-2">
        <section class="panel">
          <h3 class="panel-title">装备词缀与物品标价</h3>
          <p class="panel-sub">
            查价、市集和百科按阶级染色：{tierLegend.map(({ label, color }) =>
              <span key={label} style={{ color, fontWeight: 700, marginRight: 8 }}>{label}</span>
            )}阶级未知时保留来源色。
          </p>
          <ToggleSwitch
            checked={gearTint}
            onChange={(v) => updatePpo({ include_gear_t1_t3: v })}
            label="装备词缀数值染色"
            hint={gearTint ? <>移速示例：{rollColors(csdPalette).map((color, i) =>
              <span key={color} style={{ color, fontWeight: 600, marginRight: 6 }}>{35 - i * 5}%</span>
            )}数值分档不代表实际阶级，按 Alt 核对。</> : '关闭常用装备词缀的数值分档，保留自定义染色和危险提示。'}
          />
          <div class="field">
            <label class="field-label">词缀增强模式（CSD 引擎）</label>
            <SegmentedControl<'value_only' | 'color_and_tag'>
              value={(ppo.csd_mode ?? csd.mode) === 'value_only' ? 'value_only' : 'color_and_tag'}
              onChange={(m) => updatePpo({ csd_mode: m })}
              options={[
                { value: 'value_only', label: '仅染数值' },
                { value: 'color_and_tag', label: '染色 + 提示徽章' },
              ]}
            />
          </div>
          <div class="field">
            <label class="field-label">词缀配色 · 数值分档与预警</label>
            <select class="select" value={csdPalette}
              onChange={e => updatePpo({ csd_palette: e.currentTarget.value })}>
              <option value="native">经典 · 耀金 / 紫 / 青</option>
              <option value="aurora">极光 · 薄荷 / 冰蓝 / 淡紫</option>
              <option value="sunset">落日 · 金黄 / 珊瑚 / 粉紫</option>
              <option value="contrast">高对比 · 黄 / 天蓝 / 白</option>
            </select>
          </div>
          <ToggleSwitch
            checked={enablePrices}
            onChange={(v) => updatePpo({ custom_apply_price_labels: v })}
            label="自定义方案写入地面标价"
            hint="只控制物品名称上的标价，图标价格和碑牌词缀独立设置。"
          />
          <ToggleSwitch
            checked={ppo.price_colors !== false}
            onChange={v => updatePpo({ price_colors: v })}
            label="价格文字分档配色"
            hint="关闭后保留标价文字，不改变图标角标样式。"
          />
          <ToggleSwitch
            checked={enablePrices && Boolean(ppo.include_uniques ?? true)}
            disabled={!enablePrices}
            onChange={(v) => updatePpo({ include_uniques: v })}
            label="暗金传奇装备地面标价"
            hint="为高价值暗金装备同步写入实时价格标签，掉落一眼识别大货"
          />
          <ToggleSwitch
            checked={Boolean(ppo.include_alt_colors ?? true)}
            onChange={(v) => updatePpo({ include_alt_colors: v })}
            label="Alt 详情 · 词缀来源染色"
            hint={<>{affixLegend.map(({ label, color }) =>
              <span key={label} style={{ color, fontWeight: 600, marginRight: 8, whiteSpace: 'nowrap' }}>{label}</span>
            )}仅影响游戏内详情，重新安装补丁后生效。</>}
          />
          <ToggleSwitch
            checked={Boolean(ppo.include_minimap_boost ?? true)}
            onChange={(v) => updatePpo({ include_minimap_boost: v })}
            label="小地图高价值目标图标放大"
            hint="放大首领、保险箱、裂隙、祭祀与炸坟图标及指示距离。"
          />
          <ToggleSwitch
            checked={Boolean(ppo.tablet_isolated_mode ?? true)}
            onChange={(v) => updatePpo({ tablet_isolated_mode: v })}
            label="8 类碑牌独立词缀标价"
            hint="魔法~稀有分别取中位数，单侧仅标该侧。* 表示样本少于 5，缺价仅标收益档。"
          />
          {ALERTS.map(({ key, label, hint }) => <ToggleSwitch key={key}
            checked={alertFlags[key]} label={label} hint={hint}
            onChange={v => updatePpo({ [key]: v })} />)}
        </section>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <section class="panel">
            <h3 class="panel-title">图标与界面</h3>
            <ItemIconControls key={target} enabled={enableIcons} options={ppo} save={updatePpo}
              market={showRates ? market : null} currency={pcc} />
            {realm === 'global' && (
              <>
                <ToggleSwitch
                  checked={enableZh}
                  onChange={(v) => updatePpo({ include_global_zh: v })}
                  label="同时应用国际服简体汉化"
                />
                <ToggleSwitch
                  checked={enableZh && Boolean(ppo.preserve_base_names)}
                  disabled={!enableZh}
                  onChange={(v) => updatePpo({ preserve_base_names: v })}
                  label="汉化时保留英文物品名"
                  hint="只影响汉化，不会关闭地面标价。"
                />
              </>
            )}
          </section>

          {/* Saved Custom Affix Dye Rules from Affix Encyclopedia */}
          <section class="panel">
            <div class="panel-head">
              <div>
                <h3 class="panel-title">自定义词缀染色清单（{customRules.length} 条）</h3>
                <p class="panel-sub">按描述匹配，不限装备类别。门槛为首项数值，留空表示不限；徽章需开启「染色 + 提示徽章」。</p>
              </div>
              <button
                type="button"
                class="btn btn-sm btn-cyan"
                onClick={() => setWorkshopTab('affix')}
              >
                去词缀百科添加 →
              </button>
            </div>
            <form style={{ display: 'flex', gap: 6 }} onSubmit={e => { e.preventDefault(); void addKeyword(); }}>
              <input class="input" aria-label="词缀关键词" placeholder="关键词，例如：最大生命" maxLength={80}
                value={keyword} onInput={e => setKeyword(e.currentTarget.value)} />
              <button class="btn btn-sm" type="submit" disabled={!keyword.trim()}>添加高价值</button>
            </form>
            {customRules.length === 0 ? (
              <div class="notice" style={{ fontSize: 12.5 }}>
                暂未添加自定义词缀染色。
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 190, overflowY: 'auto' }}>
                {customRules.map((r, idx) => (
                  <div
                    key={`${r.family_id || r.keyword}_${idx}`}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      flexWrap: 'wrap',
                      gap: 8,
                      padding: '7px 10px',
                      borderRadius: 7,
                      background: 'var(--bg-input)',
                      border: '1px solid var(--border-subtle)',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
                      <input type="color" aria-label="词缀颜色" value={r.color_hex || '#E6B86A'}
                        style={{ width: 28, height: 24, flexShrink: 0 }}
                        onChange={e => editRule(idx, { color_hex: e.currentTarget.value.toUpperCase() })} />
                      <span title={r.stat_id || r.keyword} style={{ fontSize: 12.5, fontWeight: 600, color: r.color_hex || 'var(--gold)' }}>
                        {r.label || r.keyword || r.stat_id}
                      </span>
                    </div>
                    <select class="select" aria-label="词缀徽章" style={{ width: 114 }}
                      value={r.badge ?? '★高价值·'} onChange={e => {
                        const badge = e.currentTarget.value;
                        editRule(idx, { badge, ...(badge === '☠危险·' ? { color_hex: '#FF6161' }
                          : badge === '★高价值·' ? { color_hex: '#E6B86A' } : {}) });
                      }}>
                      <option value="★高价值·">★ 高价值</option>
                      <option value="☠危险·">☠ 危险</option>
                      <option value="◆">◆ 关注</option>
                      <option value="">仅染色</option>
                      {r.badge && !['★高价值·', '☠危险·', '◆'].includes(r.badge) &&
                        <option value={r.badge}>{r.badge}</option>}
                    </select>
                    <input class="input mono" aria-label="首项数值下限" style={{ width: 86 }} type="number"
                      placeholder="≥ 不限" min="0" step="any" value={r.min_val ?? ''}
                      onChange={e => editRule(idx, { min_val: e.currentTarget.valueAsNumber > 0
                        ? e.currentTarget.valueAsNumber : null })} />
                    <button
                      type="button"
                      class="btn btn-sm btn-ghost"
                      onClick={() => removeCustomRule(idx)}
                    >
                      移除
                    </button>
                  </div>
                ))}
              </div>
            )}
          </section>
        </div>
      </div>

      {/* 4. 9 Endgame QOL Independent Checkboxes */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">9 大终局玩法增强独立开关</h3>
            <p class="panel-sub">所有玩法增强均可独立勾选，按你的刷图习惯精准注入。</p>
          </div>
          <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
            <select class="select" style={{ width: 'auto' }} aria-label="航海传言样式"
              value={ppo.sailing_style ?? 'rating'} disabled={!qolPack.enable_sailing_20_islands}
              onChange={e => updatePpo({ sailing_style: e.currentTarget.value })}>
              <option value="compact">航海 · 简洁</option>
              <option value="rating">航海 · 评级</option>
              <option value="detail">航海 · 详细收益</option>
            </select>
            <select class="select" style={{ width: 'auto' }} aria-label="一键选择玩法" value="" onChange={e => {
              const mode = e.currentTarget.value;
              e.currentTarget.value = '';
              if (mode) selectQol(mode);
            }}>
              <option value="">一键选择玩法…</option>
              <option value="all">全部增强</option>
              <option value="campaign">剧情开荒</option>
              <option value="trials">试炼与神庙</option>
              <option value="endgame">终局刷图</option>
              <option value="off">全部关闭</option>
            </select>
            <button type="button" class="btn btn-primary" onClick={applyCustomBundle} disabled={!!stage}>
              {stage || '检查并应用工坊设置'}
            </button>
          </div>
        </div>

        {patchAlert && (
          <div
            class={`notice ${patchAlert.kind === 'ok' ? 'notice-ok' : 'notice-danger'}`}
            style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
          >
            <div>{patchAlert.detail}</div>
            {patchAlert.suggestion && <div style={{ fontSize: 12, opacity: 0.9 }}>建议：{patchAlert.suggestion}</div>}
          </div>
        )}

        <div class="grid-3" style={{ gap: 10 }}>
          {QOL_NINE_ITEMS.map((q) => (
            <label
              key={q.key}
              class={`choice-tile ${(qolPack[q.key] ?? true) ? 'selected' : ''}`}
              style={{ display: 'flex', alignItems: 'flex-start', gap: 8, padding: '10px 12px' }}
            >
              <input
                type="checkbox"
                style={{ marginTop: 3 }}
                checked={Boolean(qolPack[q.key] ?? true)}
                onChange={(e) => toggleQol(q.key, (e.target as HTMLInputElement).checked)}
              />
              <span style={{ fontSize: 13 }}>{q.label}</span>
            </label>
          ))}
        </div>
      </section>
      </fieldset>
    </div>
  );
}
