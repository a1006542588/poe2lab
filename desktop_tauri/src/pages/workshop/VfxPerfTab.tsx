import { useEffect, useState } from 'preact/hooks';
import { api, patchGameDir } from '../../api/tauri';
import { RestoreButton, usePatchConfirmation } from '../../components/PatchConfirmation';
import { useAppStore } from '../../state/appStore';
import { SegmentedControl } from '../../components/UiKit';
import type { Realm, VfxBdSkillPreset } from '../../types/ipc';
import {
  AO_OPTIONS, ENV_OPTIONS, VFX_PROFILES, activeVfxProfile, readVfxPreferences,
  saveVfxPreferences, vfxPatchOptions, vfxProfile, type PetMode, type VfxPreferences,
} from './vfxPreferences';

const controlGroup = { margin: 0, padding: 0, border: 0, minWidth: 0 };

function VfxChecks<K extends string>({ labels, flags, onChange }: {
  labels: Record<K, string>;
  flags: Record<K, boolean>;
  onChange: (next: Record<K, boolean>) => void;
}) {
  return (
    <div class="grid-3" style={{ gap: 8 }}>
      {(Object.keys(labels) as K[]).map(key => (
        <label
          key={key}
          class={`choice-tile ${flags[key] ? 'selected' : ''}`}
          style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '9px 12px' }}
        >
          <input type="checkbox" checked={flags[key]}
            onChange={e => onChange({ ...flags, [key]: e.currentTarget.checked })} />
          <span style={{ fontSize: 13 }}>{labels[key]}</span>
        </label>
      ))}
    </div>
  );
}

export function VfxPerfTab() {
  const { config } = useAppStore();
  const [presets, setPresets] = useState<VfxBdSkillPreset[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let active = true;
    api.vfxGetPresets().then(list => {
      if (!active) return;
      const ids = new Set(list.map(p => p.id));
      if (ids.size !== list.length || list.some(p => !p.id?.trim() || !p.name ||
        !Number.isFinite(p.recommended_density) || p.recommended_density <= 0 || p.recommended_density > 1)) {
        setFailed(true);
      } else {
        setPresets(list);
      }
    }).catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, [attempt]);

  if (failed) return (
    <div class="notice notice-warn">
      技能列表读取失败，请检查客户端版本。
      <button type="button" class="btn btn-sm" onClick={() => { setFailed(false); setAttempt(attempt + 1); }}>重试</button>
    </div>
  );
  if (!config || !presets) return <div class="notice">正在读取特效方案…</div>;
  const realm = config.realm === 'cn' ? 'cn' : 'global';
  // Remount before reading or saving a different realm's draft.
  return <VfxPanel key={realm} realm={realm} activeGameDir={patchGameDir(config, realm)} presets={presets} />;
}

function VfxPanel({ realm, activeGameDir, presets }: {
  realm: Realm; activeGameDir: string; presets: VfxBdSkillPreset[];
}) {
  const { pushToast } = useAppStore();
  const [{ prefs, warning }, setDraft] = useState(() => readVfxPreferences(realm, presets));
  const [busy, setBusy] = useState(false);
  const { runPatch, stage, confirmation } = usePatchConfirmation(`${realm}:${activeGameDir}`);
  const realmName = realm === 'cn' ? '国服' : '国际服';
  const profile = activeVfxProfile(prefs);
  const options = vfxPatchOptions(prefs, presets);
  const selected = prefs.skills.length;
  const envCount = Object.values(prefs.env).filter(Boolean).length;
  const scope = selected ? `${selected} 组技能 · ${envCount} 项环境` : `仅环境 · ${envCount} 项`;
  const manualDensity = selected > 0 && prefs.mode === 'density_scale';

  function update(changes: Partial<VfxPreferences>) {
    if (busy) return;
    const next = { ...prefs, ...changes };
    const saved = saveVfxPreferences(realm, next);
    setDraft({ prefs: next, warning: saved ? '' : '本地保存失败，本次选择仅在当前页面有效。' });
  }

  function toggleSkill(id: string) {
    update({ skills: prefs.skills.includes(id) ? prefs.skills.filter(x => x !== id) : [...prefs.skills, id] });
  }

  async function applyVfx() {
    if (busy || !options) return;
    if (!activeGameDir.trim()) {
      pushToast('请先配置游戏目录。', 'err');
      return;
    }
    setBusy(true);
    try {
      const res = await runPatch(
        `${realmName}特效精简 · ${scope}`,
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
    if (busy || !activeGameDir.trim()) return;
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
    <>
      {confirmation}
      <fieldset disabled={busy} style={{ ...controlGroup, display: 'flex', flexDirection: 'column', gap: 16 }}>
        <div class="notice notice-warn">
          GGG 禁止第三方工具读写游戏资源，存在封号风险。建议仅用离线副本验证。
          新方案会替换整个特效层，可单独卸载。选择「仅环境」安装后，旧方案的技能精简将移除。
        </div>
        {warning && <div class="notice notice-warn" role="status">{warning}</div>}

        <section class="panel panel-gold">
          <div class="panel-head" style={{ flexWrap: 'wrap' }}>
            <div>
              <h3 class="panel-title">{realmName} · 特效精简{profile === 'custom' ? ' · 自定义' : ''}</h3>
              <p class="panel-sub" role="status">
                {options ? `待检查：${scope}` : '请选择技能组或环境项'} · 偏好按区服保存在本机
              </p>
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
              <RestoreButton key={activeGameDir} vfx onRestore={restoreVfxOnly} disabled={busy || !activeGameDir} />
              <button type="button" class="btn btn-primary" onClick={applyVfx} disabled={busy || !options}>
                {stage || '检查并预览方案'}
              </button>
            </div>
          </div>
          <div>
            <SegmentedControl
              value={profile}
              options={[...VFX_PROFILES]}
              onChange={value => { if (value !== 'custom') update(vfxProfile(value, prefs.skills)); }}
            />
            <p class="panel-sub">切换强度保留已选技能，「仅环境」清空技能。预设可继续微调，确认后才会安装。</p>
          </div>
          <fieldset disabled={!selected} style={{ ...controlGroup, opacity: selected ? 1 : 0.6 }}>
            <div class="grid-2" style={{ gap: 14 }}>
              <div class="field">
                <span class="field-label">技能粒子模式</span>
                <SegmentedControl<PetMode>
                  value={prefs.mode}
                  onChange={mode => update({ mode })}
                  options={[
                    { value: 'smart_culling', label: '智能减量' },
                    { value: 'recommended', label: '按组推荐' },
                    { value: 'density_scale', label: '统一比例' },
                  ]}
                />
              </div>
              <div class="field">
                {manualDensity ? (
                  <label>
                    <span class="field-label">
                      <span>粒子密度比例</span>
                      <span class="tabular">{prefs.density}%</span>
                    </span>
                    <input class="range" type="range" aria-label="粒子密度比例" min={10} max={100}
                      value={prefs.density} onInput={e => update({ density: e.currentTarget.valueAsNumber })} />
                    <span class="panel-sub">100% 保留原粒子数量，附加效果单独设置。</span>
                  </label>
                ) : (
                  <p class="panel-sub">
                    {!selected ? '下方勾选技能后可调整粒子和附加效果。'
                      : prefs.mode === 'recommended' ? '分别采用各技能卡片上的推荐密度。'
                        : '仅减少数量较大的装饰粒子。'}
                  </p>
                )}
              </div>
            </div>
            {selected > 0 && (
              <details style={{ marginTop: 12 }}>
                <summary style={{ cursor: 'pointer' }}>技能附加效果 · 已选 {Object.values(prefs.ao).filter(Boolean).length} 项</summary>
                <p class="panel-sub" style={{ marginBottom: 8 }}>仅处理所选技能，不移除粒子组件或骨架。</p>
                <VfxChecks labels={AO_OPTIONS} flags={prefs.ao} onChange={ao => update({ ao })} />
              </details>
            )}
          </fieldset>
          <p class="panel-sub">危险区域保护始终开启。只调整标记为装饰的粒子，部分技能仅有附加效果可调，请以预览为准。</p>
        </section>

        <section class="panel">
          <div class="panel-head" style={{ flexWrap: 'wrap' }}>
            <h3 class="panel-title">技能组 · 已选 {selected} / {presets.length}</h3>
            <div style={{ display: 'flex', gap: 8 }}>
              <button type="button" class="btn btn-sm" disabled={selected === presets.length}
                onClick={() => update({ skills: presets.map(p => p.id) })}>全选当前分组</button>
              <button type="button" class="btn btn-sm" disabled={!selected}
                onClick={() => update({ skills: [] })}>清空技能</button>
            </div>
          </div>
          {!selected && <div class="notice">未勾选技能，只处理下方选中的环境项。</div>}
          <div class="grid-2" style={{ gap: 10 }}>
            {presets.map(p => {
              const on = prefs.skills.includes(p.id);
              return (
                <button key={p.id} type="button" aria-pressed={on}
                  class={`choice-tile ${on ? 'selected' : ''}`} onClick={() => toggleSkill(p.id)}>
                  <div class="choice-title">
                    <span>{p.name}</span>
                    <span class="tabular" style={{ fontSize: 12, whiteSpace: 'nowrap', color: on ? 'var(--gold)' : 'var(--text-3)' }}>
                      推荐密度 {Math.round(p.recommended_density * 100)}%
                    </span>
                  </div>
                  <div class="choice-desc">{p.summary}</div>
                </button>
              );
            })}
          </div>
        </section>
        <section class="panel">
          <h3 class="panel-title">环境光影与天气 · 已选 {envCount} 项</h3>
          <VfxChecks labels={ENV_OPTIONS} flags={prefs.env} onChange={env => update({ env })} />
        </section>
      </fieldset>
    </>
  );
}
