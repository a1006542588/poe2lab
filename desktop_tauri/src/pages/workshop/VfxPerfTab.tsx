import { useEffect, useState } from 'preact/hooks';
import { api, VFX_BD_PRESETS_DEFAULT } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import { SegmentedControl, ToggleSwitch } from '../../components/UiKit';
import type { VfxBdSkillPreset } from '../../types/ipc';

export function VfxPerfTab() {
  const { config, pushToast } = useAppStore();
  const [presets, setPresets] = useState<VfxBdSkillPreset[]>(VFX_BD_PRESETS_DEFAULT);
  const [petMode, setPetMode] = useState<'smart_culling' | 'density_scale' | 'official_null'>('smart_culling');
  const [density, setDensity] = useState(25);
  const [selectedSkills, setSelectedSkills] = useState<string[]>(['lightning_arrow_rod', 'spark_comet']);
  const [outlineSafe, setOutlineSafe] = useState(true);
  const [envCfg, setEnvCfg] = useState({
    disable_screenspace_fog: true,
    disable_clouds: true,
    disable_player_environment_ao: true,
    disable_rain: true,
    disable_directional_shadows: true,
    disable_global_illumination: false,
  });
  const [busy, setBusy] = useState(false);

  const realm = config?.realm === 'cn' ? 'cn' : 'global';
  const activeGameDir =
    realm === 'cn'
      ? config?.poe2_game_dir_cn || config?.poe2_game_dir || ''
      : config?.poe2_game_dir_global || config?.poe2_game_dir || '';

  useEffect(() => {
    api.vfxGetPresets().then((list) => list?.length && setPresets(list)).catch(() => {});
  }, []);

  function toggleSkill(id: string) {
    setSelectedSkills((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  }

  async function applyVfx() {
    if (!activeGameDir.trim()) {
      pushToast('请先配置游戏目录。', 'err');
      return;
    }
    setBusy(true);
    try {
      const res = await api.vfxApplyPatch(activeGameDir, {
        pet_mode: petMode === 'density_scale' ? { density_scale: density / 100 } : petMode,
        outline_preserving_ground_smoke: outlineSafe,
        enabled_bd_presets: selectedSkills,
        env_config: envCfg,
        ao_config: {
          clear_particles: true,
          clear_trails: true,
          clear_lights: true,
          clear_wind_events: true,
          clear_screen_shake: true,
          clear_effect_skin_mesh: false,
        },
      });
      pushToast(res?.message || '技能特效安全精简已完成！', res?.ok === false ? 'err' : 'ok');
    } catch (err: any) {
      pushToast(`特效优化失败：${String(err)}`, 'err');
    } finally {
      setBusy(false);
    }
  }

  async function restoreVfxOnly() {
    if (!activeGameDir.trim()) return;
    setBusy(true);
    try {
      const res = await api.vfxRestoreOnly(activeGameDir);
      pushToast(res?.message || '已独立卸载技能特效层！', 'ok');
    } catch (err: any) {
      pushToast(`卸载特效层失败：${String(err)}`, 'err');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <div class="notice notice-warn">
        <strong>安全架构告知：</strong>特效精简层完全独立于汉化/物价补丁，引擎内置安全护栏<strong>绝不触碰任何 Shaders 着色器或迷雾核心文件</strong>，且随时可点击「独立一键卸载特效层」无损还原。修改客户端特效文件存在理论条款风险，请按需自行决定启用。
      </div>

      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">粒子剔除策略 & 地面安全轮廓护栏</h3>
            <p class="panel-sub">推荐首选「Smart Culling 智能动态剔除」，高负载时由引擎自动丢弃装饰粒子，日常视觉无损。</p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button type="button" class="btn btn-danger" onClick={restoreVfxOnly} disabled={busy}>
              独立一键卸载特效层
            </button>
            <button type="button" class="btn btn-primary" onClick={applyVfx} disabled={busy}>
              {busy ? '正在应用特效精简...' : '应用技能特效优化'}
            </button>
          </div>
        </div>

        <div class="grid-2" style={{ gap: 14 }}>
          <div class="field">
            <label class="field-label">粒子处理模式</label>
            <SegmentedControl<'smart_culling' | 'density_scale' | 'official_null'>
              value={petMode}
              onChange={setPetMode}
              options={[
                { value: 'smart_culling', label: 'Smart Culling 智能剔除' },
                { value: 'density_scale', label: '按比例降粒子密度' },
                { value: 'official_null', label: '极速清空冗余粒子' },
              ]}
            />
          </div>

          <div class="field">
            <label class="field-label">
              <span>粒子发射密度上限</span>
              <span class="tabular">{density}%</span>
            </label>
            <input
              class="range"
              type="range"
              min={10}
              max={100}
              value={density}
              onInput={(e) => setDensity(Number((e.target as HTMLInputElement).value))}
            />
          </div>
        </div>

        <ToggleSwitch
          checked={outlineSafe}
          onChange={setOutlineSafe}
          label="地面危险技能「保轮廓砍烟雾」保护（强制保留 ≥20% 边缘可见度）"
          hint="防止燃烧地面、感电地面、毒云被完全隐形导致踩地板暴毙"
        />
      </section>

      {/* 8 Laggy BD Skill Cards */}
      <section class="panel">
        <h3 class="panel-title">8 大热门卡顿 BD 技能专项减负（勾选你需要优化的流派）</h3>
        <div class="grid-2" style={{ gap: 10 }}>
          {presets.map((p) => {
            const on = selectedSkills.includes(p.id);
            return (
              <button
                key={p.id}
                type="button"
                class={`choice-tile ${on ? 'selected' : ''}`}
                onClick={() => toggleSkill(p.id)}
              >
                <div class="choice-title">
                  <span>{p.name}</span>
                  <span class="tabular" style={{ fontSize: 12, color: on ? 'var(--gold)' : 'var(--text-3)' }}>
                    推荐密度 {Math.round(p.recommended_density * 100)}%
                  </span>
                </div>
                <div class="choice-desc">{p.summary}</div>
              </button>
            );
          })}
        </div>
      </section>

      {/* .env Weather/Fog/Shadows Optimizer */}
      <section class="panel">
        <h3 class="panel-title">环境光影与天气 `.env` JSON 安全减负</h3>
        <div class="grid-3" style={{ gap: 8 }}>
          {[
            { k: 'disable_screenspace_fog' as const, label: '关闭屏幕空间体积雾' },
            { k: 'disable_clouds' as const, label: '关闭多余云层阴影投影' },
            { k: 'disable_rain' as const, label: '关闭暴雨/雪花天气粒子' },
            { k: 'disable_player_environment_ao' as const, label: '关闭高耗环境光遮蔽 (AO)' },
            { k: 'disable_directional_shadows' as const, label: '关闭定向动态阴影' },
            { k: 'disable_global_illumination' as const, label: '关闭高耗全局光照 (GI)' },
          ].map((item) => (
            <label
              key={item.k}
              class={`choice-tile ${envCfg[item.k] ? 'selected' : ''}`}
              style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '9px 12px' }}
            >
              <input
                type="checkbox"
                checked={envCfg[item.k]}
                onChange={(e) => setEnvCfg((prev) => ({ ...prev, [item.k]: (e.target as HTMLInputElement).checked }))}
              />
              <span style={{ fontSize: 13 }}>{item.label}</span>
            </label>
          ))}
        </div>
      </section>
    </div>
  );
}
