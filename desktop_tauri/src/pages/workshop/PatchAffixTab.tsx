import { useState } from 'preact/hooks';
import { api } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { SegmentedControl, ToggleSwitch } from '../../components/UiKit';

const FIVE_PRICE_TIERS = [
  { key: 'low', label: '低阶 (<3C / 崇高)', fallback: '#94A3B8' },
  { key: 'chaos', label: '混沌阶 (3C–10C)', fallback: '#38BDF8' },
  { key: 'high_chaos', label: '高混沌阶 (>10C)', fallback: '#C084FC' },
  { key: 'divine', label: '神圣阶 (1D–10D)', fallback: '#E6B86A' },
  { key: 'top_divine', label: '顶级大货 (≥10D / 魔镜)', fallback: '#F87171' },
];

const QOL_NINE_ITEMS = [
  { key: 'enable_mappins_campaign_rewards', label: '剧情地图永久属性与天赋点奖励标记' },
  { key: 'enable_vaal_temple_rooms_medallions', label: '瓦尔神庙房间与奖章高价值提示' },
  { key: 'enable_chaos_trial_ultimatum', label: '混沌试炼 / 最后通牒高危词缀预警' },
  { key: 'enable_high_value_chests', label: '终局高价值保险箱与异界特殊宝箱标注' },
  { key: 'enable_sekhema_seven_blessings', label: '丝克玛圣所七大祝福与负增益红警' },
  { key: 'enable_endgame_good_maps', label: '异界高密度优质图布局评级标识' },
  { key: 'enable_sailing_20_islands', label: '航海 20 海岛 S/A/B 收益与 BOSS 岛标注' },
  { key: 'enable_npc_tags_and_talk', label: 'NPC 功能标签与快捷交互精简' },
  { key: 'enable_short_commands_and_extras', label: '12 组快捷斜杠短指令与阿拉伯数字优化' },
];

const ICON_MATRIX_CATEGORIES = [
  { key: 'include_waystones', label: '引路石 T1–T16 阶数与高价角标' },
  { key: 'include_tablets', label: '8 类常规与传奇先驱碑牌标价角标' },
  { key: 'include_uncut_gems', label: '未切割技能/精魂/辅助宝石等级标识' },
  { key: 'include_expedition_runes', label: '33 枚先祖炸坟符文图标与陷阱红标' },
  { key: 'include_currency', label: '通货 / 预兆 / 液化情感 L1–L10 / 锻印角标' },
  { key: 'include_uniques', label: '传奇暗金 / 血脉辅助 / 深渊骨眼标价角标' },
];

export function PatchAffixTab() {
  const { config, patchConfig, pushToast } = useAppStore();
  const [applying, setApplying] = useState(false);
  const [patchAlert, setPatchAlert] = useState<{
    kind: 'ok' | 'warn' | 'err';
    detail: string;
    suggestion?: string;
    conflictRequired?: boolean;
  } | null>(null);

  const ppo = config?.price_patch_options || {};
  const palette = ppo.price_palette || {};
  const qolPack = ppo.qol_pack || {};
  const realm = config?.realm === 'cn' ? 'cn' : 'global';
  const activeGameDir =
    realm === 'cn'
      ? config?.poe2_game_dir_cn || config?.poe2_game_dir || ''
      : config?.poe2_game_dir_global || config?.poe2_game_dir || '';

  const updatePpo = (patch: Record<string, any>) =>
    patchConfig({ price_patch_options: { ...ppo, ...patch } });

  const updatePalette = (tierKey: string, hex: string) =>
    updatePpo({ price_palette: { ...palette, [tierKey]: hex } });

  const toggleQol = (qolKey: string, val: boolean) =>
    updatePpo({ qol_pack: { ...qolPack, [qolKey]: val } });

  async function applyCustomBundle(conflictMode?: 'update' | 'overwrite') {
    if (!activeGameDir.trim()) {
      pushToast('请先在设置中配置游戏目录。', 'err');
      return;
    }
    setApplying(true);
    setPatchAlert(null);
    try {
      const res: any = await api.patchApplyBundle(activeGameDir, 'custom', {
        ...ppo,
        ...(conflictMode ? { conflict_mode: conflictMode } : {}),
      });
      if (res?.ok === false) {
        const isConflict = Boolean(res?.conflict_required || res?.error_code === 'third_party_conflict');
        setPatchAlert({
          kind: isConflict ? 'warn' : 'err',
          detail: res?.error || res?.message || '自定义补丁应用失败',
          suggestion: res?.suggestion,
          conflictRequired: isConflict,
        });
        pushToast(res?.error || res?.message || '自定义补丁应用失败', 'err');
      } else {
        setPatchAlert({ kind: 'ok', detail: res?.message || '自定义补丁方案已编译写入！' });
        pushToast(res?.message || '自定义补丁方案已编译写入！', 'ok');
      }
    } catch (err: any) {
      setPatchAlert({ kind: 'err', detail: String(err) });
      pushToast(`自定义补丁应用失败：${String(err)}`, 'err');
    } finally {
      setApplying(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {/* 5-Tier HEX Truecolor Palette */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">动态 5 档真彩色物价调色盘</h3>
            <p class="panel-sub">自定义客户端内各价位标签的 RGB 真彩色，支持还原智能自动渐变配色。</p>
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
                    {palette[t.key] === 'auto' ? 'auto (自动渐变)' : val}
                  </div>
                </div>
                <input
                  type="color"
                  value={val}
                  style={{ width: 34, height: 28, border: 0, background: 'transparent', cursor: 'pointer' }}
                  onInput={(e) => updatePalette(t.key, (e.target as HTMLInputElement).value.toUpperCase())}
                />
              </div>
            );
          })}
        </div>
      </section>

      {/* Core Patch & CSD Rules */}
      <div class="grid-2">
        <section class="panel">
          <h3 class="panel-title">词缀染色与零冲突规则</h3>
          <div class="field">
            <label class="field-label">词缀增强模式（CSD 引擎）</label>
            <SegmentedControl<'value_only' | 'color_and_tag'>
              value={ppo.csd_mode === 'color_and_tag' ? 'color_and_tag' : 'value_only'}
              onChange={(m) => updatePpo({ csd_mode: m })}
              options={[
                { value: 'value_only', label: '仅染数值 {0}（查价零冲突）' },
                { value: 'color_and_tag', label: '染色 + 危险/高价图标徽章' },
              ]}
            />
          </div>
          <ToggleSwitch
            checked={Boolean(ppo.tablet_isolated_mode ?? true)}
            onChange={(v) => updatePpo({ tablet_isolated_mode: v })}
            label="8 大先驱碑牌独立底材隔离"
            hint="为裂隙/祭祀/迷雾/探险/霸主等 8 类碑牌生成私有词缀表，互不串价"
          />
          <ToggleSwitch
            checked={Boolean(ppo.preserve_base_names)}
            onChange={(v) => updatePpo({ preserve_base_names: v })}
            label="国际服「中文界面 + 纯英物品名」"
            hint="界面、任务与天赋全简体中文，装备与通货保留原版英文名方便对接国际市集"
          />
          <ToggleSwitch
            checked={Boolean(ppo.include_map_hazards ?? true)}
            onChange={(v) => updatePpo({ include_map_hazards: v })}
            label="地图危险词缀与 15 项 ≥1D 预言悬赏红警"
            hint="自动高亮反伤、减最大抗、禁回血及高价值 ForetoldBounty 词缀"
          />
        </section>

        <section class="panel">
          <h3 class="panel-title">程序化 DDS 图标矩阵分类勾选</h3>
          <ToggleSwitch
            checked={Boolean(ppo.include_icon_overhaul ?? true)}
            onChange={(v) => updatePpo({ include_icon_overhaul: v })}
            label="启用程序化图标角标总开关"
            hint="精确对齐原版字节数与 DXT5/RGBA8 Mipmap，绝不花图"
          />
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {ICON_MATRIX_CATEGORIES.map((cat) => (
              <label
                key={cat.key}
                style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, color: 'var(--text-2)', cursor: 'pointer' }}
              >
                <input
                  type="checkbox"
                  checked={Boolean(ppo[cat.key] ?? true)}
                  onChange={(e) => updatePpo({ [cat.key]: (e.target as HTMLInputElement).checked })}
                />
                <span>{cat.label}</span>
              </label>
            ))}
          </div>
        </section>
      </div>

      {/* 9 Endgame QOL Independent Checkboxes */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">9 大终局玩法 QOL 独立开关</h3>
            <p class="panel-sub">所有玩法增强均可独立勾选，按你的刷图习惯精准注入。</p>
          </div>
          <button type="button" class="btn btn-primary" onClick={() => applyCustomBundle()} disabled={applying}>
            {applying ? '正在编译写入...' : '保存并应用自定义补丁'}
          </button>
        </div>

        {patchAlert && (
          <div
            class={`notice ${patchAlert.kind === 'ok' ? 'notice-ok' : patchAlert.kind === 'warn' ? 'notice-warn' : 'notice-danger'}`}
            style={{ display: 'flex', flexDirection: 'column', gap: 6 }}
          >
            <div>{patchAlert.detail}</div>
            {patchAlert.suggestion && <div style={{ fontSize: 12, opacity: 0.9 }}>建议：{patchAlert.suggestion}</div>}
            {patchAlert.conflictRequired && (
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <button type="button" class="btn btn-sm btn-primary" disabled={applying} onClick={() => applyCustomBundle('update')}>
                  兼容叠加写入（保留其他补丁）
                </button>
                <button type="button" class="btn btn-sm btn-danger" disabled={applying} onClick={() => applyCustomBundle('overwrite')}>
                  纯净覆盖重建
                </button>
              </div>
            )}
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
    </div>
  );
}
