import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { readFileSync } from 'node:fs';
import { affixLegend, familyKey, familyTint, gearTintEnabled, rollColors, tierLegend, tierSummary } from '../src/pages/workshop/affixColors.ts';
import { tierColor } from '../src/overlays/modTints.ts';

test('workshop and market show the same five tier bands independently of the roll palette', () => {
  assert.deepEqual(tierLegend.map(entry => entry.label), ['T1', 'T2', 'T3', 'T4', 'T5+']);
  assert.deepEqual(tierLegend.map(entry => entry.color), [1, 2, 3, 4, 13].map(tierColor));
  assert.equal(new Set(tierLegend.map(entry => entry.color)).size, 5);
});

test('filtered families preserve original ranks, gaps, unknowns and separate sources', () => {
  const summary = (...ranks) => tierSummary(ranks.map(tier_rank => ({ tier_rank })));
  assert.equal(summary(4, 5, 6, 7, 8), 'T4–T8');
  assert.equal(summary(4, 2, 2, 5, 8), 'T2、T4–T5、T8');
  assert.equal(summary(2, 2), 'T2');
  assert.equal(summary(3, 0), 'T3、未标阶级');
  assert.equal(summary(0, null, -1, 2.5, '1'), '未标阶级');
  assert.equal(summary(), '未标阶级');
  const id = 'Rings::suffix::Rarity';
  assert.notEqual(familyKey({ family_id: id, source: 'base' }), familyKey({ family_id: id, source: 'essence' }));
});

test('the workshop reads legacy switches without overriding an explicit opt-out', () => {
  assert.equal(gearTintEnabled({}), true);
  assert.equal(gearTintEnabled({ include_affix_tiers: false }), false);
  assert.equal(gearTintEnabled({ include_affix_tiers: true, csd_config: { enable_gear_t1_t3: false } }), false);
  assert.equal(gearTintEnabled({ include_affix_tiers: true, enable_gear_t1_t3: false }), false);
  assert.equal(gearTintEnabled({ include_gear_t1_t3: false, enable_gear_t1_t3: true }), false);
  assert.equal(gearTintEnabled({ include_gear_t1_t3: true, include_affix_tiers: false }), true);
  const schemes = ['native', 'contrast', 'sunset', 'aurora'].map(rollColors);
  assert.equal(new Set(schemes.map(colors => colors.join())).size, 4);
  for (const colors of schemes) assert.equal(new Set(colors).size, 3);
});

test('catalog types have distinct labels and never fall back to suffix for an unknown source', () => {
  const catalog = JSON.parse(readFileSync(new URL('../src-tauri/resources/poe2_affix_catalog.json', import.meta.url)));
  const legend = Object.fromEntries(affixLegend.map(({ label, color }) => [label, color]));
  assert.equal(new Set(Object.values(legend)).size, 7);
  const tint = (affix_type, source = 'base') => familyTint({ affix_type, source });
  for (const type of catalog.affix_types) {
    assert.ok(tint(type).color, type);
    assert.equal(tint(type).label === '后缀', type === 'suffix');
  }
  assert.equal(tint('augment', 'rune').color, legend['符文/增幅']);
  assert.equal(tint('bonded').color, legend['符文/增幅']);
  assert.equal(tint('corrupted').color, legend['腐化']);
  assert.deepEqual(tint('prefix', 'desecrated'), { color: legend['亵渎'], label: '亵渎前缀' });
  assert.equal(tint('suffix', 'essence').label, '精华后缀');
  assert.equal(tint('unknown').color, undefined);
});
