import { useEffect, useState } from 'preact/hooks';
import {
  api,
  isTauriRuntime,
  FILTER_PRESETS_DEFAULT,
  FILTER_THEMES_DEFAULT,
  OFFICIAL_EFFECT_COLORS,
  OFFICIAL_ICON_SHAPES,
} from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { LootGroundPreview } from '../../components/LootGroundPreview';
import { FilterSoundPicker, SimulatedSound } from '../../components/FilterSoundPicker';
import { MinimapShapeGlyph } from '../../components/Icons';
import { hexToRgba, rgbaToHex, SegmentedControl, ToggleSwitch } from '../../components/UiKit';
import type { BoxSizePreset, FilterPresetId, FilterStrategy, FilterThemeId, IconStrategy, TierAppearance } from '../../types/ipc';
import { isVoicePack, useFilterAppearance } from './filterAppearance';
import { readStrategy } from './filterPreferences';
import { activeFilterText, commitFilterRule, editFilterRule, readFilterGroups, type ImportedGroup } from './filterEditor';

const ICON_PRESETS: Array<[string, string, string, number]> = [
  ['金星', 'Star', 'Yellow', 0], ['霓虹菱形', 'Diamond', 'Cyan', 0],
  ['樱月', 'Moon', 'Pink', 1], ['翡翠六角', 'Hexagon', 'Green', 1],
  ['紫色信标', 'UpsideDownHouse', 'Purple', 0], ['冰蓝水滴', 'Raindrop', 'Blue', 2],
  ['橙色风筝', 'Kite', 'Orange', 1], ['白色十字', 'Cross', 'White', 2],
];

const TIER_LABELS: Array<{ key: string; name: string }> = [
  { key: 't0_mirror_divine', name: 'T0 · 魔镜 / 神圣石' },
  { key: 't1_high_div', name: 'T1 · 高价预兆 / 顶级通货' },
  { key: 't2_chaos', name: 'T2 · 混沌石 / 常规高值' },
  { key: 't3_exalt', name: 'T3 · 崇高石 / 中阶通货' },
  { key: 'unique', name: '暗金传奇装备' },
  { key: 'exceptional_craft', name: '卓越做装底材 (iLvl 81+)' },
  { key: 'maps_tablets', name: '引路石 & 先驱碑牌' },
  { key: 'low_misc', name: '常规低阶 / 药剂底材' },
];

const DROP_FIELDS = [
  ['stack_size', '堆叠数量', 1], ['waystone_tier', '引路石阶级', 0],
  ['gem_level', '宝石等级', 0], ['sockets', '孔数', 0], ['quality', '品质', 0],
  ['unidentified_item_tier', '未鉴定阶级', 0], ['area_level', '区域等级', 1],
  ['base_energy_shield', '基础能量护盾', 0],
] as const;

export function FilterProTab() {
  const { config, patchConfig, pushToast } = useAppStore();

  const { preset, setPreset, appearance, updateAppearance, applyThemeReset, resetAppearance, savedConfig } = useFilterAppearance(config);
  const { theme, box_size_preset: boxSize, icon_strategy: iconStrategy, voice_pack_id: voicePack,
    font_size_offset: fontOffset, sound_volume: volume, tiers } = appearance;
  const strategy = appearance.strategy || readStrategy();
  const request = { preset, appearance: { ...appearance, strategy: readStrategy(strategy) } };
  const setStrategy = (patch: Partial<FilterStrategy>) => updateAppearance({ strategy: { ...strategy, ...patch } });
  const [preview, setPreview] = useState<{ token: string; status: string }>();
  const [activeTierKey, setActiveTierKey] = useState('t0_mirror_divine');
  const [busy, setBusy] = useState(false);

  // Third-party .filter / .zip importer + Tree outline
  const [importedGroups, setImportedGroups] = useState<ImportedGroup[]>([]);
  const [restyleImport, setRestyleImport] = useState(false);
  const [importedPack, setImportedPack] = useState<string>();
  const [archive, setArchive] = useState<{ file: string; choices: string[] }>();
  const [importId, setImportId] = useState<number>();
  const [edit, setEdit] = useState<ReturnType<typeof editFilterRule> | null>(null);
  const [importFilename, setImportFilename] = useState('PoE2Lab_Custom.filter');
  const [expandedGroup, setExpandedGroup] = useState<string | null>(null);
  const [lintSummary, setLintSummary] = useState<any>(null);

  // Drop simulator
  const [simBase, setSimBase] = useState('Divine Orb');
  const [simClass, setSimClass] = useState('Stackable Currency');
  const [simIlvl, setSimIlvl] = useState(82);
  const [simRarity, setSimRarity] = useState('Normal');
  const [simImported, setSimImported] = useState(false);
  const [simResult, setSimResult] = useState<any>(null);
  const [extra, setExtra] = useState({
    stack_size: 1, waystone_tier: 0, gem_level: 0, sockets: 0, quality: 0,
    unidentified_item_tier: 0, area_level: 82, base_energy_shield: 0, identified: false,
  });

  // CN WeGameFilters trap detector
  const [cnEnv, setCnEnv] = useState<any>(null);

  useEffect(() => {
    setCnEnv(null);
    if (config?.realm !== 'cn' || !isTauriRuntime()) return;
    let active = true;
    api.filterDetectCnEnv().then(env => { if (active) setCnEnv(env); }).catch(() => {});
    return () => { active = false; };
  }, [config?.realm]);

  const canMigrate = config?.realm === 'cn' && cnEnv?.wegame_trap_detected;
  async function migrateFilters() {
    if (!canMigrate || busy || !isTauriRuntime()) return;
    setBusy(true);
    try {
      const result = await api.filterMigrateWeGameTrap();
      if (!result?.ok) throw new Error(result?.message || '迁移未完成。');
      const count = result.moved_files?.length || 0;
      pushToast(count ? `已复制 ${count} 个过滤或音效文件，原文件已保留。` : '文件已一致，无需重复复制。', 'ok');
      setCnEnv(null);
      api.filterDetectCnEnv().then(setCnEnv).catch(() => {});
    } catch (error) {
      pushToast(String(error), 'err');
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    setSimResult(null);
  }, [importedGroups, appearance, preset, simBase, simClass, simIlvl, simRarity, extra, edit, config?.realm, config?.cn_league, config?.global_league]);

  useEffect(() => {
    setPreview(undefined);
  }, [appearance, preset, config?.realm, config?.cn_league, config?.global_league]);

  useEffect(() => {
    setLintSummary(null);
    if (!importedGroups.length) return;
    let cancelled = false;
    const timer = window.setTimeout(async () => {
      try {
        const lint = await api.filterLintText(activeFilterText(importedGroups));
        if (!cancelled) setLintSummary(lint);
      } catch (err) {
        if (!cancelled) setLintSummary({ valid: false, reason: String(err) });
      }
    }, 250);
    return () => { cancelled = true; window.clearTimeout(timer); };
  }, [importedGroups]);

  const curTier = tiers[activeTierKey] || tiers.t0_mirror_divine;
  const hiddenByStrategy = iconStrategy === 'none' || (iconStrategy === 'mid_high' && activeTierKey === 'low_misc')
    || (iconStrategy === 'jackpot_only' && !['t0_mirror_divine', 't1_high_div'].includes(activeTierKey));

  function updateTier(patch: Partial<TierAppearance>) {
    updateAppearance({
      tiers: { ...tiers, [activeTierKey]: { ...curTier, ...patch } },
      ...(patch.font_size ? { font_size_min_floor: Math.min(patch.font_size, appearance.font_size_min_floor) } : {}),
    });
  }

  async function installProFilter(saveOnly = false) {
    if (!isTauriRuntime()) return pushToast('请使用桌面客户端安装过滤器。', 'err');
    setBusy(true);
    try {
      if (saveOnly) {
        const checked = await api.filterCompilePreview(request);
        if (!checked.lint?.valid) throw new Error('过滤语法自检未通过。');
        if (await patchConfig({ ...savedConfig, filter_appearance: request.appearance })) pushToast('策略、图标和音效已保存，尚未安装到游戏。', 'ok');
        return;
      }
      const res = await api.filterInstallToGame({
        request, filename: `PoE2Lab_${preset}_${theme}_Pro.filter`, installVoicePack: isVoicePack(voicePack) && volume > 0,
        previewToken: preview?.token,
      });
      if (!res?.ok) return pushToast(res?.message || res?.error || '安装失败。', res?.cancelled ? 'info' : 'err');
      if (!await patchConfig({ ...savedConfig, filter_appearance: request.appearance })) return;
      pushToast(res.message || 'Pro 定制过滤器已安装。', 'ok');
    } catch (err: any) {
      pushToast(`安装过滤失败：${String(err)}`, 'err');
    } finally {
      setBusy(false);
    }
  }

  async function importThirdPartyFilter(entry?: number) {
    if (!isTauriRuntime()) return pushToast('请使用桌面客户端导入过滤器。', 'err');
    setBusy(true);
    try {
      const filePath = entry === undefined
        ? await api.pickFile('选择 .filter 或 .zip 过滤文件', ['filter', 'zip']) : archive?.file;
      if (!filePath) return;
      const res = await api.filterImportExternal(filePath, {
        strip_third_party_banners: true,
        upgrade_1_0_basetypes: true,
        upgrade_optional_sound: true,
        compat_price_patch: false,
        restyle_appearance: restyleImport ? appearance : null,
      }, entry);
      if (entry === undefined && res.choices?.length > 1) {
        setArchive({ file: filePath, choices: res.choices });
        return;
      }
      const groups = readFilterGroups(res.tree_groups);
      if (!groups.length) throw new Error('未识别到规则。');
      setArchive(undefined);
      setImportId(res.import_id);
      setImportedGroups(groups);
      setImportedPack(restyleImport && isVoicePack(voicePack) && volume > 0 ? voicePack : undefined);
      setEdit(null);
      setExpandedGroup(groups[0].name);
      setImportFilename(`PoE2Lab_Custom${entry === undefined ? '' : `_${entry + 1}`}.filter`);
      const count = res.upgraded_basetype_count + res.upgraded_sound_directives + res.normalized_font_sizes;
      const missing = res.missing_audio_files?.length || 0;
      pushToast(`已解析 ${res.total_rules} 条规则，调整 ${count} 处。识别 ${res.bundled_count} 个音效。` +
        (missing && !restyleImport ? `缺少 ${missing} 个外部音效。` : '') +
        (res.missing_optional ? `已跳过 ${res.missing_optional} 个缺失的可选引用。` : ''), 'ok');
    } catch (err: any) {
      pushToast(`导入过滤失败：${String(err)}`, 'err');
    } finally {
      setBusy(false);
    }
  }

  async function outputFilter(imported: boolean, action: 'simulate' | 'export' | 'save') {
    if (!isTauriRuntime()) return pushToast('请使用桌面客户端操作过滤器。', 'err');
    setBusy(true);
    try {
      if (imported && edit) throw new Error('请先应用或取消本条规则的修改。');
      const check = await api.filterCompilePreview(request);
      const text = imported ? check.protection + activeFilterText(importedGroups) : check.compiled.filter_text;
      if (!imported) setPreview({ token: check.preview_token, status: check.market_status });
      if (action === 'simulate') {
        setSimImported(imported);
        setSimResult(await api.filterSimulateDrop(text, {
          class: simClass, base_type: simBase, item_level: simIlvl, rarity: simRarity, ...extra,
        }, !imported));
        return;
      }
      const filename = imported ? importFilename : `PoE2Lab_${preset}_${theme}_Pro.filter`;
      const pack = imported ? importedPack : isVoicePack(voicePack) && volume > 0 ? voicePack : undefined;
      const res = await api.filterSaveImported(text, filename, pack, action === 'export', imported ? importId : undefined);
      if (res?.cancelled) return;
      if (res?.lint && imported) setLintSummary(res.lint);
      if (!res?.ok) throw new Error(res?.error || '保存失败');
      const missing = res.lint?.diagnostics?.filter((d: any) => d.code === 'MISSING_SOUND_FILE').length;
      pushToast((action === 'export' ? '已导出过滤器。' : '已保存到游戏过滤目录。') +
        (res.imported_audio_count ? `一并保存 ${res.imported_audio_count} 个外部音效。` : '') +
        (missing ? '部分外部音效缺失，请核对原音效目录。' : ''), missing ? 'info' : 'ok');
    } catch (err) {
      pushToast(String(err), 'err');
    } finally {
      setBusy(false);
    }
  }

  function applyRuleEdit() {
    if (!edit) return;
    try {
      setImportedGroups(commitFilterRule(importedGroups, edit));
      setEdit(null);
    } catch (err) {
      pushToast(String(err), 'err');
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* CN WeGameFilters Trap Banner */}
      {canMigrate && (
        <div class="notice notice-warn" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
          <span>{cnEnv.recommendation}</span>
          <button
            type="button"
            class="btn btn-sm btn-primary"
            disabled={busy}
            onClick={migrateFilters}
          >
            一键迁移修复
          </button>
        </div>
      )}

      {/* Live 8-Tier Dark Ground Simulation Canvas */}
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">8 大价值档位实时地面预览（点击任意掉落框直接编辑外观）</h3>
            <p class="panel-sub">切换主题保留已自选的图标和音效。可先试听，再保存或安装。</p>
          </div>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', justifyContent: 'flex-end' }}>
            <select
              class="select"
              style={{ width: 170 }}
              value={preset}
              onChange={(e) => setPreset((e.target as HTMLSelectElement).value as FilterPresetId)}
            >
              {FILTER_PRESETS_DEFAULT.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
            <select
              class="select"
              style={{ width: 150 }}
              value={theme}
              onChange={(e) => applyThemeReset((e.target as HTMLSelectElement).value as FilterThemeId)}
            >
              {FILTER_THEMES_DEFAULT.map((t) => (
                <option key={t.id} value={t.id}>{t.name}</option>
              ))}
            </select>
            <button type="button" class="btn btn-sm" onClick={resetAppearance} disabled={busy}>恢复本主题默认</button>
            <button type="button" class="btn btn-sm" onClick={() => outputFilter(false, 'export')} disabled={busy}>导出预设</button>
            <button type="button" class="btn btn-sm" onClick={() => installProFilter(true)} disabled={busy}>仅保存设置</button>
            <button type="button" class="btn btn-primary" onClick={() => installProFilter()} disabled={busy}>
              保存并安装 Pro 过滤
            </button>
          </div>
        </div>

        <details>
          <summary class="field-label" style={{ cursor: 'pointer' }}>
            掉落策略 · {strategy.focus === 'sailing' ? '航海' : strategy.focus === 'expedition' ? '挖坟' : '通用'}
            {strategy.locked_bases.length > 0 && ` · 已锁定 ${request.appearance.strategy.locked_bases.length} 项`}
          </summary>
          <div class="grid-3" style={{ gap: 10 }}>
            <div class="field">
              <label class="field-label">额外高亮（不改变严格度）</label>
              <select class="select" value={strategy.focus}
                onChange={e => setStrategy({ focus: e.currentTarget.value as FilterStrategy['focus'] })}>
                <option value="">通用</option><option value="sailing">航海 · 传说与日志</option>
                <option value="expedition">挖坟 · 日志、碑牌与神器</option>
              </select>
              <label class="panel-sub">
                <input type="checkbox" checked={appearance.compat_price_patch}
                  onChange={e => updateAppearance({ compat_price_patch: e.currentTarget.checked })} />
                允许带价签名称匹配显示规则
              </label>
              <label class="panel-sub">
                <input type="checkbox" checked={strategy.strict_hide_unknown}
                  onChange={e => setStrategy({ strict_hide_unknown: e.currentTarget.checked })} />
                仅 5E / 10E 档隐藏缺价或低样本的普通通货
              </label>
            </div>
            {(['locked_bases', 'hidden_bases'] as const).map(key => (
              <label key={key} class="field">
                <span class="field-label">{key === 'locked_bases' ? '始终显示' : '优先隐藏（保护项除外）'}</span>
                <textarea class="input" rows={3} value={strategy[key].join('\n')} style={{ resize: 'vertical' }}
                  placeholder={'每行一个完整底材名，中英文均可'}
                  onInput={e => setStrategy({ [key]: e.currentTarget.value.split(/\r?\n/) })} />
              </label>
            ))}
          </div>
          <p class="panel-sub">任务与锁定项优先。内置策略保护高价掉落、优质工艺底材和玩法物品，再按单价 × 数量过滤普通通货。行情不足时默认保留。</p>
        </details>
        <LootGroundPreview
          tiers={tiers}
          boxSize={boxSize}
          iconStrategy={iconStrategy}
          fontOffset={fontOffset}
          fontFloor={appearance.font_size_min_floor}
          jackpotBoost={appearance.jackpot_boost}
          selectedTierKey={activeTierKey}
          onSelectTier={setActiveTierKey}
        />

        {/* Per-Tier Visual Editor */}
        <div class="grid-2" style={{ gap: 16 }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            <div class="field-label">选择要精调的价值档位</div>
            <div class="chip-row">
              {TIER_LABELS.map((tl) => (
                <button
                  key={tl.key}
                  type="button"
                  class={`chip ${activeTierKey === tl.key ? 'active' : ''}`}
                  onClick={() => setActiveTierKey(tl.key)}
                >
                  {tl.name}
                </button>
              ))}
            </div>

            {curTier && (
              <div class="grid-3" style={{ gap: 8, marginTop: 4 }}>
                {[
                  { label: '文字色', field: 'text_color' as const },
                  { label: '边框色', field: 'border_color' as const },
                  { label: '背景色', field: 'bg_color' as const },
                ].map((col) => (
                  <div
                    key={col.field}
                    style={{
                      padding: 10,
                      borderRadius: 8,
                      background: 'var(--bg-input)',
                      border: '1px solid var(--border-subtle)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: 6,
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', fontSize: 12 }}>
                      <span>{col.label}</span>
                      <input
                        type="color"
                        value={rgbaToHex(curTier[col.field])}
                        style={{ width: 28, height: 22, border: 0, background: 'transparent', cursor: 'pointer' }}
                        onInput={(e) =>
                          updateTier({ [col.field]: hexToRgba((e.target as HTMLInputElement).value, curTier[col.field][3]) })
                        }
                      />
                    </div>
                    <label style={{ fontSize: 11, color: 'var(--text-3)' }}>
                      不透明度 {Math.round((curTier[col.field][3] / 255) * 100)}%
                      <input
                        class="range"
                        type="range"
                        min={20}
                        max={255}
                        value={curTier[col.field][3]}
                        onInput={(e) => {
                          const next: [number, number, number, number] = [...curTier[col.field]];
                          next[3] = Number((e.target as HTMLInputElement).value);
                          updateTier({ [col.field]: next });
                        }}
                      />
                    </label>
                  </div>
                ))}
              </div>
            )}

            {curTier && (
              <div class="grid-2" style={{ gap: 10 }}>
                <div class="field">
                  <label class="field-label">
                    <span>本档位基础字号 (18–45)</span>
                    <span class="tabular">{curTier.font_size}</span>
                  </label>
                  <input
                    class="range"
                    type="range"
                    min={18}
                    max={45}
                    value={curTier.font_size}
                    onInput={(e) => updateTier({ font_size: Number((e.target as HTMLInputElement).value) })}
                  />
                </div>
                <div class="field">
                  <label class="field-label">
                    <span>全局字号微调</span>
                    <span class="tabular">{fontOffset >= 0 ? `+${fontOffset}` : fontOffset}</span>
                  </label>
                  <input
                    class="range"
                    type="range"
                    min={-6}
                    max={8}
                    value={fontOffset}
                    onInput={(e) => updateAppearance({ font_size_offset: Number((e.target as HTMLInputElement).value) })}
                  />
                </div>
              </div>
            )}
          </div>

          {/* 12 Official Minimap Icon Shapes + Beam Mode */}
          {curTier && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <ToggleSwitch
                checked={curTier.icon_enabled}
                onChange={(v) => updateTier({ icon_enabled: v })}
                label="显示小地图图标（全 12 种官方图形）"
                hint={curTier.icon_enabled && hiddenByStrategy ? '当前全局图标策略隐藏本档，切换策略即可显示。' : undefined}
              />
              {curTier.icon_enabled && (
                <>
                  <div class="chip-row">
                    {OFFICIAL_ICON_SHAPES.map((shape) => (
                      <button
                        key={shape}
                        type="button"
                        class={`chip ${curTier.icon_shape === shape ? 'active' : ''}`}
                        onClick={() => updateTier({ icon_shape: shape })}
                      >
                        <MinimapShapeGlyph shape={shape} color={curTier.icon_color} size={13} />
                        <span>{shape}</span>
                      </button>
                    ))}
                  </div>
                  <div class="grid-2" style={{ gap: 10 }}>
                    <div class="field">
                      <label class="field-label">图标尺寸</label>
                      <SegmentedControl<'0' | '1' | '2'>
                        value={String(curTier.icon_size) as '0' | '1' | '2'}
                        onChange={(s) => updateTier({ icon_size: Number(s) })}
                        options={[
                          { value: '0', label: '大 (0)' },
                          { value: '1', label: '中 (1)' },
                          { value: '2', label: '小 (2)' },
                        ]}
                      />
                    </div>
                    <div class="field">
                      <label class="field-label">图标颜色 / 组合预设</label>
                      <select
                        class="select"
                        value={curTier.icon_color}
                        onChange={e => {
                          const value = e.currentTarget.value;
                          const combo = ICON_PRESETS.find(([name]) => name === value);
                          if (combo) updateTier({ icon_shape: combo[1], icon_color: combo[2], icon_size: combo[3] });
                          else updateTier({ icon_color: value });
                        }}
                      >
                        {OFFICIAL_EFFECT_COLORS.map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                        <optgroup label="图形、配色与大小">
                          {ICON_PRESETS.map(([name, , , size]) => (
                            <option key={name} value={name}>{name} · {['大', '中', '小'][size]}</option>
                          ))}
                        </optgroup>
                      </select>
                    </div>
                  </div>
                </>
              )}

              <div class="grid-2" style={{ gap: 10 }}>
                <div class="field">
                  <label class="field-label">光柱模式</label>
                  <SegmentedControl<'permanent' | 'temp' | 'none'>
                    value={(curTier.beam_mode as any) || 'none'}
                    onChange={(b) => updateTier({ beam_mode: b })}
                    options={[
                      { value: 'permanent', label: '常驻光柱' },
                      { value: 'temp', label: '短暂闪光' },
                      { value: 'none', label: '关闭' },
                    ]}
                  />
                </div>
                <div class="field">
                  <label class="field-label">光柱颜色</label>
                  <select
                    class="select"
                    value={curTier.beam_color}
                    onChange={(e) => updateTier({ beam_color: (e.target as HTMLSelectElement).value })}
                  >
                    {OFFICIAL_EFFECT_COLORS.map((c) => (
                      <option key={c} value={c}>{c}</option>
                    ))}
                  </select>
                </div>
              </div>

              <div class="grid-2" style={{ gap: 10 }}>
                <div class="field">
                  <label class="field-label">框体尺寸预设</label>
                  <SegmentedControl<BoxSizePreset>
                    value={boxSize}
                    onChange={v => updateAppearance({ box_size_preset: v })}
                    options={[
                      { value: 'compact', label: '紧凑' },
                      { value: 'standard', label: '标准' },
                      { value: 'comfort_large', label: '加大' },
                      { value: 'elder_xl', label: '护眼' },
                    ]}
                  />
                </div>
                <div class="field">
                  <label class="field-label">全局图标策略</label>
                  <select
                    class="select"
                    value={iconStrategy}
                    onChange={(e) => updateAppearance({ icon_strategy: e.currentTarget.value as IconStrategy })}
                  >
                    <option value="all">全部开启</option>
                    <option value="mid_high">中高价值开启</option>
                    <option value="jackpot_only">仅大货开启</option>
                    <option value="none">全部关闭</option>
                  </select>
                </div>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Third-Party .filter/.zip Importer + Collapsible Tree + Drop Simulator */}
      <div class="grid-2">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">.filter / .zip 导入与规则编辑</h3>
              <p class="panel-sub">可选择 ZIP 档位，展开本地 Import，另存时携带引用音效。任务及锁定项优先，其他规则按原顺序生效。</p>
              <label class="panel-sub">
                <input type="checkbox" checked={restyleImport} disabled={busy}
                  onChange={e => setRestyleImport(e.currentTarget.checked)} />
                下次导入时给显示规则套用当前配色和音效
              </label>
            </div>
            <button type="button" class="btn btn-cyan btn-sm" disabled={busy || !!edit} onClick={() => importThirdPartyFilter()}>
              选择文件导入
            </button>
          </div>

          {archive && (
            <div class="chip-row">
              <select class="select" aria-label="选择 ZIP 内的过滤器" value="" disabled={busy || !!edit}
                onChange={e => {
                  const index = e.currentTarget.value;
                  e.currentTarget.value = '';
                  if (index) void importThirdPartyFilter(Number(index));
                }}>
                <option value="">请选择 ZIP 中的过滤器（{archive.choices.length} 个）</option>
                {archive.choices.map((label, i) => <option key={i} value={i}>{label}</option>)}
              </select>
              <button type="button" class="btn btn-sm" disabled={busy} onClick={() => setArchive(undefined)}>取消选择</button>
            </div>
          )}

          {importedGroups.length === 0 ? (
            <div class="notice">
              点击右上角「选择文件导入」即可导入任意 <code class="mono">.filter</code> 或 <code class="mono">.zip</code> 文件，自动生成下方可视化树形大纲并支持勾选开关。
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
              <div style={{ maxHeight: 400, overflowY: 'auto' }}>
              {importedGroups.map((g) => (
                <div
                  key={g.name}
                  style={{
                    border: '1px solid var(--border-subtle)',
                    borderRadius: 8,
                    background: 'var(--bg-input)',
                    padding: '8px 11px',
                  }}
                >
                  <div
                    style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', cursor: 'pointer' }}
                    onClick={() => !edit && setExpandedGroup(expandedGroup === g.name ? null : g.name)}
                  >
                    <span style={{ fontWeight: 600, fontSize: 13 }}>
                      {expandedGroup === g.name ? '▾ ' : '▸ '}
                      {g.name} ({g.rules.filter(r => r.enabled).length}/{g.rules.length} 条)
                    </span>
                    <input
                      type="checkbox"
                      checked={g.enabled}
                      onClick={(e) => e.stopPropagation()}
                      onChange={(e) =>
                        setImportedGroups((prev) =>
                          prev.map((x) => (x.name === g.name ? { ...x, enabled: (e.target as HTMLInputElement).checked } : x)),
                        )
                      }
                    />
                  </div>
                  {expandedGroup === g.name && g.rules && (
                    <div style={{ marginTop: 8, paddingLeft: 14, display: 'flex', flexDirection: 'column', gap: 4 }}>
                      {g.rules.map((r) => (
                        <div key={r.index} style={{ fontSize: 12, color: 'var(--text-2)' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                            <label>
                              <input type="checkbox" disabled={!g.enabled} checked={r.enabled}
                                onChange={e => {
                                  const enabled = e.currentTarget.checked;
                                  setImportedGroups(prev => prev.map(x => x.name !== g.name ? x : {
                                    ...x, rules: x.rules.map(y => y.index === r.index ? { ...y, enabled } : y),
                                  }));
                                }} />
                              #{r.index + 1} · {r.raw_block.trim().split(/\s+/, 1)[0]}
                            </label>
                            <button type="button" class="btn btn-sm" disabled={!!edit}
                              onClick={() => setEdit(editFilterRule(r))}>修改规则</button>
                          </div>
                          {edit?.index === r.index && (
                            <>
                              <textarea class="input mono" aria-label="过滤规则" spellcheck={false}
                                style={{ width: '100%', height: 190, resize: 'vertical' }}
                                value={edit.text} onInput={e => setEdit({ ...edit, text: e.currentTarget.value })} />
                              <button type="button" class="btn btn-sm btn-primary" onClick={applyRuleEdit}>应用</button>
                              <button type="button" class="btn btn-sm" onClick={() => setEdit(null)}>取消</button>
                              {edit.sounds.size > 0 && <span> @音效编号会还原为原路径。</span>}
                            </>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              </div>
              {lintSummary && (
                <div class={`notice ${lintSummary.valid ? 'notice-ok' : 'notice-warn'}`}>
                  {lintSummary.reason || `本地语法检查：${lintSummary.rule_count} 条规则 · ${lintSummary.error_count} 错误 · ${lintSummary.warning_count} 警告`}
                  {lintSummary.diagnostics?.filter((d: any) => d.severity === 'error').slice(0, 3)
                    .map((d: any) => <div>第 {d.line_no} 行 · {d.code}</div>)}
                </div>
              )}
              <div style={{ display: 'flex', gap: 8 }}>
                <input
                  class="input mono"
                  value={importFilename}
                  onInput={(e) => setImportFilename((e.target as HTMLInputElement).value)}
                />
                <button type="button" class="btn btn-sm" disabled={busy || !!edit}
                  onClick={() => { setImportedGroups([]); setImportId(undefined); }}>关闭导入</button>
                <button type="button" class="btn btn-sm" disabled={busy || !!edit || !lintSummary?.valid}
                  onClick={() => outputFilter(true, 'export')}>导出 .filter</button>
                <button type="button" class="btn btn-primary" disabled={busy || !!edit || !lintSummary?.valid}
                  onClick={() => outputFilter(true, 'save')}>保存进游戏</button>
              </div>
            </div>
          )}
        </section>

        {/* Per-tier audio + drop simulator */}
        <section class="panel">
          <h3 class="panel-title">掉落音效 · {TIER_LABELS.find(t => t.key === activeTierKey)?.name}</h3>
          <FilterSoundPicker pack={voicePack} volume={volume} tier={curTier} tierKey={activeTierKey}
            onPack={voice_pack_id => updateAppearance({ voice_pack_id })}
            onVolume={sound_volume => updateAppearance({ sound_volume })} onTier={updateTier} />
          <div class="divider" />
          <div class="panel-head">
            <div>
              <h3 class="panel-title">离线掉落命中模拟器{config?.realm === 'cn' && ' & 国服目录体检'}</h3>
              <p class="panel-sub">输入任意物品底材与物等，即时验证当前过滤是否会误隐藏或正确播报。</p>
            </div>
            {canMigrate && <button
              type="button"
              class="btn btn-sm"
              disabled={busy}
              onClick={migrateFilters}
            >
              国服目录迁移修复
            </button>}
          </div>

          <div class="grid-3" style={{ gap: 8 }}>
            <div class="field">
              <label class="field-label">底材名称</label>
              <input class="input" value={simBase} onInput={(e) => setSimBase((e.target as HTMLInputElement).value)} />
            </div>
            <div class="field">
              <label class="field-label">物品分类</label>
              <input class="input" value={simClass} onInput={(e) => setSimClass((e.target as HTMLInputElement).value)} />
            </div>
            <div class="field">
              <label class="field-label">物品等级</label>
              <input class="input mono" type="number" value={simIlvl} onInput={(e) => setSimIlvl(Number((e.target as HTMLInputElement).value))} />
            </div>
          </div>

          <details>
            <summary class="field-label" style={{ cursor: 'pointer' }}>堆叠、引路石、宝石及装备条件</summary>
            <div class="grid-3" style={{ gap: 8 }}>
              {DROP_FIELDS.map(([key, label, min]) => (
                <label key={key} class="field">
                  <span class="field-label">{label}</span>
                  <input class="input mono" type="number" min={min} step={1} value={extra[key]}
                    onInput={e => setExtra({ ...extra, [key]: Math.max(min, Math.trunc(Number(e.currentTarget.value))) })} />
                </label>
              ))}
              <label class="field-label"><input type="checkbox" checked={extra.identified}
                onChange={e => setExtra({ ...extra, identified: e.currentTarget.checked })} />已鉴定</label>
            </div>
          </details>
          <div class="chip-row">
            <select class="select" style={{ flex: 1, minWidth: 95 }} aria-label="物品稀有度"
              value={simRarity} onChange={e => setSimRarity(e.currentTarget.value)}>
              <option value="Normal">普通</option>
              <option value="Magic">魔法</option>
              <option value="Rare">稀有</option>
              <option value="Unique">传奇</option>
            </select>
            <button type="button" class="btn btn-primary" disabled={busy}
              onClick={() => outputFilter(false, 'simulate')}>模拟当前预设
            </button>
            {!!importedGroups.length && <button type="button" class="btn" disabled={busy || !!edit}
              onClick={() => outputFilter(true, 'simulate')}>模拟导入规则</button>}
          </div>

          {preview && <p class="panel-sub">预设行情：{preview.status}</p>}
          {simResult && (
            <div
              class={`notice ${simResult.uncertain ? 'notice-warn' : String(simResult.action || '').toLowerCase() === 'hide' ? 'notice-danger' : 'notice-ok'}`}
            >
              {simResult.uncertain ? <strong>条件尚未完整模拟，显示或隐藏待验证</strong> : <>
              <div>
                {simImported ? '导入规则' : '当前预设'}：<strong>{String(simResult.action || 'show').toUpperCase()}</strong> · 命中规则：
                <strong>
                  {simResult.matched ? `#${(simResult.matched_rule_indices?.at(-1) ?? 0) + 1}` : '未命中，默认显示'}
                </strong>
              </div>
              <div style={{ marginTop: 4 }}>
                字号 {simResult.font_size || '--'} · 图标 {simResult.minimap_icon || '无'} · 光柱{' '}
                {simResult.play_effect || simResult.beam || '无'} · <SimulatedSound sound={simResult.alert_sound} />
              </div>
              </>}
              {simResult.trace?.map((line: string) => <div class="panel-sub" key={line} style={{ overflowWrap: 'anywhere' }}>{line}</div>)}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
