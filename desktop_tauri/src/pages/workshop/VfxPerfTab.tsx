import { useEffect, useState } from 'preact/hooks';
import { api, patchGameDir, VFX_BD_PRESETS_DEFAULT } from '../../api/tauri';
import { RestoreButton, usePatchConfirmation } from '../../components/PatchConfirmation';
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
  const activeGameDir = patchGameDir(config, realm);
  const { runPatch, stage, confirmation } = usePatchConfirmation(`${realm}:${activeGameDir}`);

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
      const options = {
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
      };
      const res = await runPatch(
        selectedSkills.length ? `特效精简 · 已选 ${selectedSkills.length} 组` : '特效精简 · 所有技能',
        (token) => api.vfxApplyPatch(activeGameDir, options, token),
      );
      if (!res) return;
      pushToast(res.error || res.message || (res.ok ? '特效精简已完成。' : '特效补丁安装已停止。'), res.ok ? 'ok' : 'err');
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
      pushToast(res?.error || res?.message || (res?.ok ? '已卸载技能特效层。' : '卸载失败。'), res?.ok ? 'ok' : 'err');
    } catch (err: any) {
      pushToast(`卸载特效层失败：${String(err)}`, 'err');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      {confirmation}
      <div class="notice notice-warn">
        特效精简使用独立补丁层，可单独卸载。安装前请检查兼容性并备份需要保留的修改。
      </div>

      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">粒子剔除策略 & 地面安全轮廓护栏</h3>
            <p class="panel-sub">推荐首选「Smart Culling 智能动态剔除」，高负载时由引擎自动丢弃装饰粒子，日常视觉无损。</p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <RestoreButton key={activeGameDir} vfx onRestore={restoreVfxOnly} disabled={busy || !activeGameDir} />
            <button type="button" class="btn btn-primary" onClick={applyVfx} disabled={busy}>
              {stage || '检查并应用特效优化'}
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
        {!selectedSkills.length && <div class="notice notice-warn">未勾选技能时会扫描所有技能特效。若只需部分技能，请先勾选。</div>}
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
