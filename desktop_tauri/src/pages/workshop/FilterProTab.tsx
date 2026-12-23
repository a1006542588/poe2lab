import { useEffect, useState } from 'preact/hooks';
import {
  api,
  buildDefaultTiersForTheme,
  FILTER_PRESETS_DEFAULT,
  FILTER_THEMES_DEFAULT,
  OFFICIAL_EFFECT_COLORS,
  OFFICIAL_ICON_SHAPES,
  VOICE_PACKS_DEFAULT,
} from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { LootGroundPreview } from '../../components/LootGroundPreview';
import { MinimapShapeGlyph } from '../../components/Icons';
import { hexToRgba, rgbaToHex, SegmentedControl, ToggleSwitch } from '../../components/UiKit';
import type { BoxSizePreset, FilterPresetId, FilterThemeId, IconStrategy, TierAppearance } from '../../types/ipc';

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

export function FilterProTab() {
  const { config, market, patchConfig, pushToast } = useAppStore();

  const [preset, setPreset] = useState<FilterPresetId>((config?.filter_preset_id as FilterPresetId) || 'speed_farm');
  const [theme, setTheme] = useState<FilterThemeId>((config?.filter_theme_id as FilterThemeId) || 'obsidian_gold');
  const [boxSize, setBoxSize] = useState<BoxSizePreset>('standard');
  const [iconStrategy, setIconStrategy] = useState<IconStrategy>('all');
  const [voicePack, setVoicePack] = useState(config?.filter_voice_pack || 'xinglan_sweet');
  const [fontOffset, setFontOffset] = useState(0);
  const [tiers, setTiers] = useState<Record<string, TierAppearance>>(() =>
    config?.filter_appearance?.tiers || buildDefaultTiersForTheme('obsidian_gold'),
  );
  const [activeTierKey, setActiveTierKey] = useState('t0_mirror_divine');
  const [busy, setBusy] = useState(false);

  // Third-party .filter / .zip importer + Tree outline
  const [importedGroups, setImportedGroups] = useState<any[]>([]);
  const [importedText, setImportedText] = useState('');
  const [importFilename, setImportFilename] = useState('PoE2Lab_Custom.filter');
  const [expandedGroup, setExpandedGroup] = useState<string | null>(null);
  const [lintSummary, setLintSummary] = useState<any>(null);

  // Drop simulator
  const [simBase, setSimBase] = useState('Divine Orb');
  const [simClass, setSimClass] = useState('Currency');
  const [simIlvl, setSimIlvl] = useState(82);
  const [simResult, setSimResult] = useState<any>(null);

  // CN WeGameFilters trap detector
  const [cnEnv, setCnEnv] = useState<any>(null);

  useEffect(() => {
    api.filterDetectCnEnv().then(setCnEnv).catch(() => {});
  }, []);

  const curTier = tiers[activeTierKey] || tiers.t0_mirror_divine;

  function updateTier(patch: Partial<TierAppearance>) {
    setTiers((prev) => ({
      ...prev,
      [activeTierKey]: { ...prev[activeTierKey], ...patch },
    }));
  }

  function applyThemeReset(nextTheme: FilterThemeId) {
    setTheme(nextTheme);
    setTiers(buildDefaultTiersForTheme(nextTheme));
  }

  async function installProFilter() {
    setBusy(true);
    try {
      const appearance = {
        theme,
        box_size_preset: boxSize,
        font_size_offset: fontOffset,
        font_size_min_floor: 24,
        jackpot_boost: 0,
        icon_strategy: iconStrategy,
        voice_pack_id: voicePack,
        sound_volume: 260,
        compat_price_patch: true,
        tiers,
      };
      await patchConfig({
        filter_preset_id: preset,
        filter_theme_id: theme,
        filter_voice_pack: voicePack,
        filter_appearance: appearance,
      });
      const res = await api.filterInstallToGame({
        request: {
          preset,
          appearance,
          rates: { divine_to_exalted: market?.d2e ?? 186, divine_to_chaos: market?.d2c ?? 62 },
        },
        filename: `PoE2Lab_${preset}_Pro.filter`,
        installVoicePack: true,
      });
      pushToast(res?.message || 'Pro 定制过滤与音效已成功安装！', res?.ok === false ? 'err' : 'ok');
    } catch (err: any) {
      pushToast(`安装过滤失败：${String(err)}`, 'err');
    } finally {
      setBusy(false);
    }
  }

  async function importThirdPartyFilter() {
    const filePath = await api.pickFile('选择任意第三方 .filter 或 .zip 过滤文件', ['filter', 'zip']);
    if (!filePath) return;
    try {
      const res = await api.filterImportExternal(filePath, {
        strip_third_party_banners: true,
        upgrade_1_0_basetypes: true,
        upgrade_optional_sound: true,
        compat_price_patch: true,
        restyle_appearance: null,
      });
      const text = res?.upgraded_filter_text ?? res?.filter_text ?? '';
      const rawGroups = res?.tree_groups ?? res?.groups ?? [];
      const normalizedGroups = rawGroups.map((g: any) => ({
        name: g.group_name ?? g.name ?? '未分组',
        rule_count: g.rule_count ?? (g.rules?.length || 0),
        enabled: g.enabled ?? true,
        rules: g.rules || [],
      }));
      if (text) {
        setImportedGroups(normalizedGroups);
        setImportedText(text);
        if (res?.filter_name) {
          const base = String(res.filter_name).replace(/\.filter$/i, '');
          setImportFilename(`PoE2Lab_${base}.filter`);
        }
        setExpandedGroup(normalizedGroups[0]?.name || null);
        const totalRules = res?.total_rules ?? res?.rule_count ?? 0;
        const upgraded =
          (res?.upgraded_basetype_count ?? 0) +
          (res?.upgraded_sound_directives ?? 0) +
          (res?.price_patch_converted_lines ?? 0) +
          (res?.upgraded_count ?? 0);
        pushToast(
          `已无损解析 ${totalRules} 条规则，自动完成 1.0 升级与去署名清洗（优化 ${upgraded} 处）！`,
          'ok',
        );
        const lint = await api.filterLintText(text);
        setLintSummary(lint);
      } else {
        pushToast(res?.error || '导入过滤文件失败', 'err');
      }
    } catch (err: any) {
      pushToast(`导入过滤失败：${String(err)}`, 'err');
    }
  }

  async function runSimulator() {
    let text = importedText;
    if (!text) {
      const compiled = await api.filterCompilePreview({
        preset,
        appearance: {
          theme,
          box_size_preset: boxSize,
          font_size_offset: fontOffset,
          font_size_min_floor: 24,
          jackpot_boost: 0,
          icon_strategy: iconStrategy,
          voice_pack_id: voicePack,
          sound_volume: 260,
          compat_price_patch: true,
          tiers,
        },
      });
      text = compiled?.compiled?.filter_text || compiled?.filter_text || '';
    }
    const res = await api.filterSimulateDrop(text, {
      class: simClass,
      base_type: simBase,
      item_level: simIlvl,
      rarity: 'Normal',
    });
    setSimResult(res);
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* CN WeGameFilters Trap Banner */}
      {cnEnv?.wegame_trap_detected && (
        <div class="notice notice-warn" style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
          <span>
            检测到国服 <code class="mono">WeGameFilters\</code> 目录陷阱（可能导致自定义音效无法播放），建议一键迁移修复！
          </span>
          <button
            type="button"
            class="btn btn-sm btn-primary"
            onClick={async () => {
              const r = await api.filterMigrateWeGameTrap();
              pushToast(r?.message || '已完成迁移修复！', 'ok');
              api.filterDetectCnEnv().then(setCnEnv);
            }}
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
            <p class="panel-sub">实时所见即所得：改颜色、字号、12 种小地图图形或光柱模式立即反映在下方面板。</p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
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
            <button type="button" class="btn btn-primary" onClick={installProFilter} disabled={busy}>
              {busy ? '安装中...' : '保存并安装 Pro 过滤'}
            </button>
          </div>
        </div>

        <LootGroundPreview
          tiers={tiers}
          boxSize={boxSize}
          iconStrategy={iconStrategy}
          fontOffset={fontOffset}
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
                    onInput={(e) => setFontOffset(Number((e.target as HTMLInputElement).value))}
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
                      <label class="field-label">图标颜色</label>
                      <select
                        class="select"
                        value={curTier.icon_color}
                        onChange={(e) => updateTier({ icon_color: (e.target as HTMLSelectElement).value })}
                      >
                        {OFFICIAL_EFFECT_COLORS.map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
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
                    onChange={setBoxSize}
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
                    onChange={(e) => setIconStrategy((e.target as HTMLSelectElement).value as IconStrategy)}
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
              <h3 class="panel-title">第三方 .filter / .zip 导入与四连升级</h3>
              <p class="panel-sub">无损导入任意外部过滤，自动去署名、升级 1.0 新底材、兼容地面标价并替换女声音效。</p>
            </div>
            <button type="button" class="btn btn-cyan btn-sm" onClick={importThirdPartyFilter}>
              选择文件导入
            </button>
          </div>

          {importedGroups.length === 0 ? (
            <div class="notice">
              点击右上角「选择文件导入」即可导入任意 <code class="mono">.filter</code> 或 <code class="mono">.zip</code> 文件，自动生成下方可视化树形大纲并支持勾选开关。
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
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
                    onClick={() => setExpandedGroup(expandedGroup === g.name ? null : g.name)}
                  >
                    <span style={{ fontWeight: 600, fontSize: 13 }}>
                      {expandedGroup === g.name ? '▾ ' : '▸ '}
                      {g.name} ({g.rule_count} 条)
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
                      {g.rules.map((r: any) => (
                        <div key={r.index} style={{ fontSize: 12, color: 'var(--text-2)', display: 'flex', justifyContent: 'space-between' }}>
                          <span>[{r.action}] {r.comment}</span>
                          <span style={{ color: 'var(--emerald)' }}>已兼容 1.0</span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))}
              {lintSummary && (
                <div class={`notice ${lintSummary.valid ? 'notice-ok' : 'notice-warn'}`}>
                  语法体检：{lintSummary.valid ? '零报错通过 PoE2 1.0.0c 校验' : `发现 ${lintSummary.error_count} 处错误`}（共 {lintSummary.rule_count} 条规则）
                </div>
              )}
              <div style={{ display: 'flex', gap: 8 }}>
                <input
                  class="input mono"
                  value={importFilename}
                  onInput={(e) => setImportFilename((e.target as HTMLInputElement).value)}
                />
                <button
                  type="button"
                  class="btn btn-primary"
                  onClick={async () => {
                    const disabledGroups = importedGroups.filter((g) => !g.enabled);
                    const finalText =
                      disabledGroups.length > 0 && importedGroups.some((g) => g.rules?.[0]?.raw_block)
                        ? importedGroups
                            .filter((g) => g.enabled)
                            .flatMap((g) => (g.rules || []).map((r: any) => r.raw_block || ''))
                            .filter(Boolean)
                            .join('\n\n')
                        : importedText;
                    const r = await api.filterSaveImported(finalText, importFilename, voicePack);
                    pushToast(r?.message || `已保存过滤「${importFilename}」至游戏目录！`, 'ok');
                  }}
                >
                  保存进游戏
                </button>
              </div>
            </div>
          )}
        </section>

        {/* Drop Simulator + CN Trap Tool */}
        <section class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">离线掉落命中模拟器 & 国服目录体检</h3>
              <p class="panel-sub">输入任意物品底材与物等，即时验证当前过滤是否会误隐藏或正确播报。</p>
            </div>
            <button
              type="button"
              class="btn btn-sm"
              onClick={async () => {
                const r = await api.filterMigrateWeGameTrap();
                pushToast(r?.message || '已执行 WeGameFilters 迁移检查', 'ok');
              }}
            >
              国服目录迁移修复
            </button>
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

          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <select class="select" value={voicePack} onChange={(e) => setVoicePack((e.target as HTMLSelectElement).value)}>
              {VOICE_PACKS_DEFAULT.map((vp) => (
                <option key={vp.id} value={vp.id}>{vp.name}</option>
              ))}
            </select>
            <button type="button" class="btn btn-primary" onClick={runSimulator}>
              模拟掉落判定
            </button>
          </div>

          {simResult && (
            <div
              class={`notice ${String(simResult.action || '').toLowerCase() === 'hide' ? 'notice-danger' : 'notice-ok'}`}
            >
              <div>
                判定动作：<strong>{String(simResult.action || 'show').toUpperCase()}</strong> · 命中规则：
                <strong>
                  {simResult.final_rule_comment ||
                    simResult.rule_comment ||
                    `#${simResult.matched_rule_indices?.[0] ?? simResult.rule_index ?? 0}`}
                </strong>
              </div>
              <div style={{ marginTop: 4 }}>
                字号 {simResult.font_size || '--'} · 图标 {simResult.minimap_icon || '无'} · 光柱{' '}
                {simResult.play_effect || simResult.beam || '无'} · 语音{' '}
                {simResult.alert_sound || simResult.sound || '默认'}
              </div>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
