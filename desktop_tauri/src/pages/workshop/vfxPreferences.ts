import type { Realm, VfxBdSkillPreset } from '../../types/ipc';

export const VFX_PROFILES = [
  { value: 'conservative', label: '保守' },
  { value: 'balanced', label: '均衡' },
  { value: 'lean', label: '精简' },
  { value: 'environment', label: '仅环境' },
] as const;

export const AO_OPTIONS = {
  clear_trails: '移除技能拖尾',
  clear_lights: '移除技能灯光',
  clear_wind_events: '移除技能风效',
  clear_screen_shake: '移除技能震屏',
};

export const ENV_OPTIONS = {
  disable_screenspace_fog: '关闭屏幕空间雾',
  disable_clouds: '关闭云层',
  disable_rain: '关闭降雨',
  disable_player_environment_ao: '精简角色周围天气特效',
  disable_directional_shadows: '关闭定向阴影',
  disable_global_illumination: '关闭全局光照 (GI)',
};

type Profile = typeof VFX_PROFILES[number]['value'];
export type PetMode = 'smart_culling' | 'recommended' | 'density_scale';
export interface VfxPreferences {
  mode: PetMode;
  density: number;
  skills: string[];
  ao: Record<keyof typeof AO_OPTIONS, boolean>;
  env: Record<keyof typeof ENV_OPTIONS, boolean>;
}

// A shortcut changes strength, never silently opting in to a new skill group.
export function vfxProfile(profile: Profile, skills: string[] = []): VfxPreferences {
  const lean = profile === 'lean';
  return {
    mode: lean ? 'density_scale' : profile === 'conservative' ? 'smart_culling' : 'recommended',
    density: lean ? 15 : 40,
    skills: profile === 'environment' ? [] : [...skills],
    ao: {
      clear_trails: lean,
      clear_lights: lean,
      clear_wind_events: profile !== 'environment',
      clear_screen_shake: profile !== 'environment',
    },
    env: {
      disable_screenspace_fog: lean || profile === 'environment',
      disable_clouds: profile !== 'conservative',
      disable_rain: profile !== 'conservative',
      disable_player_environment_ao: lean,
      disable_directional_shadows: lean,
      disable_global_illumination: false,
    },
  };
}

export function activeVfxProfile(prefs: VfxPreferences) {
  const match = VFX_PROFILES.find(({ value }) => {
    const base = vfxProfile(value, prefs.skills);
    return base.skills.length === prefs.skills.length && base.mode === prefs.mode &&
      (base.mode !== 'density_scale' || base.density === prefs.density) &&
      Object.entries(base.ao).every(([k, v]) => prefs.ao[k as keyof typeof AO_OPTIONS] === v) &&
      Object.entries(base.env).every(([k, v]) => prefs.env[k as keyof typeof ENV_OPTIONS] === v);
  });
  return match?.value ?? 'custom';
}

const storageKey = (realm: Realm) => `poe2lab_vfx_v1_${realm}`;

function checkedFlags<K extends string>(keys: Record<K, string>, saved?: Record<K, boolean>) {
  return Object.fromEntries(Object.keys(keys).map(k => [k, saved?.[k as K] === true])) as Record<K, boolean>;
}

export function readVfxPreferences(realm: Realm, presets: VfxBdSkillPreset[], storage?: Pick<Storage, 'getItem'>) {
  const prefs = vfxProfile('conservative');
  let saved: Partial<VfxPreferences> | null;
  try {
    const raw = (storage ?? localStorage).getItem(storageKey(realm));
    saved = raw ? JSON.parse(raw) : null;
  } catch {
    return { prefs, warning: '读取本区服偏好失败，已使用保守设置。' };
  }
  if (!saved) return { prefs, warning: '' };
  if (saved.mode === 'recommended' || saved.mode === 'density_scale') prefs.mode = saved.mode;
  if (typeof saved.density === 'number' && Number.isFinite(saved.density)) {
    prefs.density = Math.min(100, Math.max(10, Math.round(saved.density)));
  }
  const ids = new Set(Array.isArray(saved.skills) ? saved.skills : []);
  prefs.skills = presets.filter(p => ids.has(p.id)).map(p => p.id);
  prefs.ao = checkedFlags(AO_OPTIONS, saved.ao);
  prefs.env = checkedFlags(ENV_OPTIONS, saved.env);
  return { prefs, warning: ids.size > prefs.skills.length ? '已忽略失效的技能组，请核对本次选择。' : '' };
}

export function saveVfxPreferences(realm: Realm, prefs: VfxPreferences, storage?: Pick<Storage, 'setItem'>) {
  try {
    (storage ?? localStorage).setItem(storageKey(realm), JSON.stringify(prefs));
    return true;
  } catch {
    return false;
  }
}

export function vfxPatchOptions(prefs: VfxPreferences, presets: VfxBdSkillPreset[]) {
  const skills = [...new Set(prefs.skills)];
  if (skills.some(id => !presets.some(p => p.id === id))) return null;
  const hasSkills = skills.length > 0;
  const env = checkedFlags(ENV_OPTIONS, prefs.env);
  if (!hasSkills && !Object.values(env).some(Boolean)) return null;
  const ao = checkedFlags(AO_OPTIONS, hasSkills ? prefs.ao : undefined);
  // Never forward a stale particle setting for an environment-only plan.
  const mode = hasSkills ? prefs.mode : 'recommended';
  if (mode !== 'recommended' && mode !== 'smart_culling' && mode !== 'density_scale') return null;
  if (mode === 'density_scale' && (!Number.isInteger(prefs.density) || prefs.density < 10 || prefs.density > 100)) return null;
  return {
    pet_mode: mode === 'density_scale' ? { density_scale: prefs.density / 100 } : mode,
    enabled_bd_presets: skills,
    outline_preserving_ground_smoke: true,
    ao_config: { ...ao, clear_particles: false, clear_effect_skin_mesh: false },
    env_config: env,
  };
}
