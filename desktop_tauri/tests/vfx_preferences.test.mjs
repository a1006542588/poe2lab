import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
  AO_OPTIONS, ENV_OPTIONS, VFX_PROFILES, activeVfxProfile, readVfxPreferences,
  saveVfxPreferences, vfxPatchOptions, vfxProfile,
} from '../src/pages/workshop/vfxPreferences.ts';

const catalog = JSON.parse(readFileSync(new URL('../src/data/vfxPresets.json', import.meta.url), 'utf8'));
const ids = catalog.map(p => p.id);
function storage() {
  const data = new Map();
  return { getItem: key => data.get(key) ?? null, setItem: (key, value) => data.set(key, value) };
}

test('each live catalog entry is individually selectable, without an assumed group count', () => {
  assert.ok(ids.length);
  assert.equal(new Set(ids).size, ids.length);
  for (const preset of catalog) {
    assert.ok(preset.name && preset.id.trim() && preset.summary);
    assert.ok(preset.recommended_density > 0 && preset.recommended_density <= 1);
    const prefs = vfxProfile('balanced', [preset.id]);
    const plan = vfxPatchOptions(prefs, catalog);
    assert.deepEqual(plan.enabled_bd_presets, [preset.id]);
    assert.equal(plan.pet_mode, 'recommended');
  }
});

test('shortcuts retain exactly the explicit selection except environment-only; tweaks mark custom', () => {
  const selected = [ids.at(-1)];
  for (const { value } of VFX_PROFILES) {
    const prefs = vfxProfile(value, selected);
    assert.equal(activeVfxProfile(prefs), value);
    assert.deepEqual(prefs.skills, value === 'environment' ? [] : selected);
    assert.deepEqual(vfxProfile(value).skills, []);
    assert.equal(prefs.ao.clear_screen_shake, value !== 'environment');
    assert.equal(prefs.ao.clear_wind_events, value !== 'environment');
    prefs.env.disable_global_illumination = true;
    assert.equal(activeVfxProfile(prefs), 'custom');
  }
});

test('no skill means no skill trims; a completely empty selection blocks the preview', () => {
  const prefs = vfxProfile('conservative');
  assert.equal(vfxPatchOptions(prefs, catalog), null);
  prefs.ao.clear_lights = true;
  assert.equal(vfxPatchOptions(prefs, catalog), null);
  prefs.env.disable_clouds = true;
  const plan = vfxPatchOptions(prefs, []);
  assert.deepEqual(plan.enabled_bd_presets, []);
  assert.equal(Object.values(plan.ao_config).some(Boolean), false);
  assert.deepEqual(Object.keys(plan.env_config), Object.keys(ENV_OPTIONS));
  assert.equal(plan.env_config.disable_clouds, true);
  assert.equal(vfxPatchOptions(vfxProfile('lean', ['removed']), catalog), null);
});

test('density is serialized as a ratio only for manual mode and the preview is a snapshot', () => {
  const prefs = vfxProfile('lean', [ids[0]]);
  for (const density of [10, 31, 100]) {
    assert.deepEqual(vfxPatchOptions({ ...prefs, density }, catalog).pet_mode, { density_scale: density / 100 });
  }
  for (const density of [9, 101, 23.5, NaN]) {
    assert.equal(vfxPatchOptions({ ...prefs, density }, catalog), null);
  }
  for (const mode of ['recommended', 'smart_culling']) {
    assert.equal(vfxPatchOptions({ ...prefs, mode, density: 10 }, catalog).pet_mode, mode);
  }
  assert.equal(vfxPatchOptions({ ...prefs, mode: 'official_null' }, catalog), null);
  const preview = vfxPatchOptions(prefs, catalog);
  prefs.skills.length = 0;
  prefs.ao.clear_trails = false;
  prefs.env.disable_clouds = false;
  assert.deepEqual(preview.enabled_bd_presets, [ids[0]]);
  assert.equal(preview.ao_config.clear_trails, true);
  assert.equal(preview.env_config.disable_clouds, true);
});

test('AO options are independent; stored values cannot remove particle or skin blocks or turn off the guard', () => {
  for (const key of Object.keys(AO_OPTIONS)) {
    const prefs = { ...vfxProfile('environment'), skills: [ids[0]] };
    Object.assign(prefs.ao, { [key]: true, clear_particles: true, clear_effect_skin_mesh: true, extra: true });
    prefs.outline_preserving_ground_smoke = false;
    const plan = vfxPatchOptions(prefs, catalog);
    assert.deepEqual(Object.keys(plan.ao_config).filter(k => plan.ao_config[k]), [key]);
    assert.equal(plan.ao_config.clear_particles, false);
    assert.equal(plan.ao_config.clear_effect_skin_mesh, false);
    assert.equal(plan.outline_preserving_ground_smoke, true);
  }
});

test('realm drafts are isolated; removed groups are reported and new groups stay unselected', () => {
  const store = storage();
  const global = vfxProfile('lean', [ids[0]]);
  global.density = 23;
  const cn = vfxProfile('environment');
  assert.ok(saveVfxPreferences('global', global, store));
  assert.deepEqual(readVfxPreferences('cn', catalog, store).prefs, vfxProfile('conservative'));
  assert.ok(saveVfxPreferences('cn', cn, store));
  assert.deepEqual(readVfxPreferences('global', catalog, store).prefs, global);
  assert.deepEqual(readVfxPreferences('cn', catalog, store).prefs, cn);
  const changed = readVfxPreferences('global', [{ id: 'new-skill' }], store);
  assert.ok(changed.warning);
  assert.deepEqual(changed.prefs.skills, []);
  assert.deepEqual(readVfxPreferences('global', catalog, store).prefs, global);
});

test('invalid and unavailable storage never imply a full skill scan or grant extra settings', () => {
  const malformed = { getItem: () => '{' };
  assert.deepEqual(readVfxPreferences('global', catalog, malformed).prefs, vfxProfile('conservative'));
  const store = storage();
  saveVfxPreferences('cn', {
    skills: [ids[0], ids[0]], density: 150, mode: 'official_null',
    env: { disable_rain: 'true' }, ao: { clear_wind_events: true, clear_particles: true },
  }, store);
  const { prefs } = readVfxPreferences('cn', catalog, store);
  assert.deepEqual(prefs.skills, [ids[0]]);
  assert.equal(prefs.density, 100);
  assert.equal(prefs.mode, 'smart_culling');
  assert.equal(prefs.env.disable_rain, false);
  assert.equal(prefs.ao.clear_wind_events, true);
  assert.equal(prefs.ao.clear_particles, undefined);
  assert.equal(saveVfxPreferences('cn', prefs, { setItem: () => { throw new Error('quota'); } }), false);
});
