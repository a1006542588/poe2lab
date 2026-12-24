import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
  HIGH, ITEMS, PAINTED_LABELS, UNIQUE_TABLETS, countGroup, editStyles, previewStyle, replaceGroup, selection,
  selectionPatch, styleOf, validLabel,
} from '../src/pages/workshop/itemIconOptions.ts';

test('default waystones and tablets respect explicit legacy flags and empty selections', () => {
  const defaults = selection({ include_uncut_gems: true, include_tablets: true });
  assert.equal(countGroup(defaults, 'waystone'), 16);
  assert.equal(countGroup(defaults, 'tablet'), 8);
  assert.equal(countGroup(defaults, 'gem'), 0);
  assert.equal(countGroup(defaults, 'unique'), 0);
  assert.deepEqual(selection({}), defaults);
  assert.deepEqual([...selection({ icon_all_waystones: false, icon_tablets: false })], HIGH);
  assert.equal(selection({ include_waystones: false, include_tablets: false }).size, 0);
  assert.equal(selection({ include_waystones: false, include_tablets: false, icon_tablets: true }).size, 8);
  assert.equal(selection({ icon_tablets: false, include_tablets: true }).size, 16);
  const all = { icon_all_waystones: true, icon_tablets: true, icon_uncut_gems: true };
  assert.equal(selection(all).size, 27);
  assert.equal(selection({ ...all, icon_selected: [] }).size, 0);
  assert.equal(selection({ ...all, include_waystones: false }).size, 11);
});

test('nine unique tablet icons are opt-in and persist independently from regular tablets', () => {
  const all = selection({ icon_unique_tablets: true, icon_uncut_gems: true });
  assert.equal(countGroup(all, 'unique'), 9);
  assert.equal(all.size, 36);
  assert.equal(selection({ icon_selected: [], icon_unique_tablets: true }).size, 0);
  const choice = selection({ icon_selected: ['unique_genericunique3'], icon_unique_tablets: false });
  assert.equal(selectionPatch(choice).icon_unique_tablets, true);
  assert.equal(selectionPatch(choice).icon_tablets, false);
  assert.deepEqual(selection(selectionPatch(choice)), choice);
  assert.equal(selectionPatch(replaceGroup(all, 'unique', 'off')).icon_unique_tablets, false);
  for (const item of UNIQUE_TABLETS) {
    assert.ok(validLabel(item.label));
    assert.equal(item.label.length, 2);
    assert.equal(item.color, '#FFC178');
    assert.equal(previewStyle(item, 'top', { art: 'painted' }).base, item.paintedKey);
  }
});

test('explicit choices round-trip without changing unrelated groups', () => {
  const original = selection({ icon_selected: ['gem_skill', 'tablet_ritual', 'gem_skill', 'waystone_6', 'unknown'] });
  const next = replaceGroup(original, 'waystone', 'high');
  assert.deepEqual([...original], ['waystone_6', 'tablet_ritual', 'gem_skill']);
  assert.deepEqual(selectionPatch(next).icon_selected, [...HIGH, 'tablet_ritual', 'gem_skill']);
  const restored = selection(selectionPatch(next));
  assert.deepEqual(restored, next);
  const withoutGems = replaceGroup(restored, 'gem', 'off');
  assert.equal(selectionPatch(withoutGems).icon_uncut_gems, false);
  assert.equal(countGroup(withoutGems, 'tablet'), 1);
  assert.equal(countGroup(replaceGroup(withoutGems, 'waystone', 'all'), 'waystone'), 16);
});

test('preview resolves item-specific text, color and position, then reverts to global defaults', () => {
  const item = ITEMS.find(i => i.id === 'waystone_16');
  assert.deepEqual(previewStyle(item, 'top', { position: 'corner', color: '#AABBCC', label: '金16' }),
    { corner: true, color: '#AABBCC', defaultText: '16', label: '金16', art: 'original', base: null });
  assert.equal(previewStyle(item, 'corner', { position: 'top' }).label, 'T16');
  assert.equal(previewStyle(item, 'corner', { position: null, color: null, label: null }).label, '16');
  assert.equal(previewStyle(item, 'top', null).color, '#FFD700');
  assert.equal(previewStyle(ITEMS.find(i => i.id === 'tablet_delirium'), 'corner').label, '迷雾');
  for (const label of ['裂隙', 'T15', '技能3', '', null]) assert.ok(validLabel(label));
  for (const label of ['abcd', 'A/B', '✧', 'A B', 'a\nb', '【神】']) assert.ok(!validLabel(label));
});

test('36 automatic previews resolve to 15 built-in 108 × 108 PNGs, each available for any item', () => {
  const keys = Object.keys(PAINTED_LABELS);
  assert.equal(keys.length, 15);
  assert.equal(ITEMS.length, 36);
  assert.deepEqual(new Set(ITEMS.map(i => i.paintedKey)), new Set(keys));
  for (const key of keys) {
    const png = readFileSync(new URL(`../src-tauri/resources/icons/${key}.png`, import.meta.url));
    assert.equal(png.subarray(0, 8).toString('hex'), '89504e470d0a1a0a');
    assert.deepEqual([png.readUInt32BE(16), png.readUInt32BE(20)], [108, 108]);
    for (const item of ITEMS) assert.equal(previewStyle(item, 'top', { art: key }).base, key);
  }
  const auto = id => previewStyle(ITEMS.find(i => i.id === id), 'top', { art: 'painted' }).base;
  for (const tier of [1, 5, 6, 10, 11, 15, 16]) {
    assert.equal(auto(`waystone_${tier}`), tier <= 5 ? 'waystone_white' : tier <= 10
      ? 'waystone_yellow' : tier <= 15 ? 'waystone_red' : 'waystone_t16');
  }
  assert.equal(auto('tablet_generic'), 'tablet_irradiated');
  assert.equal(auto('tablet_mapboss'), 'tablet_overseer');
  assert.equal(auto('tablet_incursion'), 'tablet_temple');
  assert.equal(auto('gem_support'), 'uncut_support_gem');
  for (const art of [null, 'original', undefined, 'unknown', 'toString', '../icon.png']) {
    assert.equal(previewStyle(ITEMS[0], 'top', { art }).base, null);
  }
});

test('applying art only affects selected items, retains edits, and round-trips automatic and fixed artwork', () => {
  const stored = {
    waystone_15: { color: '#ABCDEF', position: 'corner' },
    gem_skill: { art: 'tablet_breach', label: '技' },
    tablet_generic: { art: 'waystone_red' },
  };
  const selected = new Set(['waystone_15', 'gem_skill']);
  const edits = editStyles(['gem_skill'], stored, {}, { label: '技能3' });
  const next = editStyles(selected, stored, edits, { art: 'painted' });
  assert.deepEqual(Object.keys(next).sort(), [...selected].sort());
  assert.equal(next.waystone_15.color, '#ABCDEF');
  assert.equal(next.waystone_15.position, 'corner');
  assert.equal(next.gem_skill.label, '技能3');
  assert.equal(edits.gem_skill.art, 'tablet_breach');
  const saved = JSON.parse(JSON.stringify({ ...stored, ...next }));
  const base = (id, overrides) => previewStyle(ITEMS.find(i => i.id === id), 'top', styleOf(id, saved, overrides)).base;
  assert.equal(base('waystone_15', {}), 'waystone_red');
  assert.equal(base('gem_skill', {}), 'uncut_skill_gem');
  assert.equal(base('tablet_generic', {}), 'waystone_red');
  const fixed = editStyles(selected, saved, {}, { art: 'tablet_temple' });
  for (const id of selected) assert.equal(base(id, fixed), 'tablet_temple');
  const original = editStyles(selected, saved, fixed, { art: 'original' });
  for (const id of selected) assert.equal(base(id, original), null);
  assert.equal(original.gem_skill.label, '技能3');
});

test('a reset followed by another change clears old fields even when the store deep-merges', () => {
  const stored = { gem_skill: { art: 'tablet_breach', color: '#ABCDEF', position: 'corner', label: '技' } };
  const reset = { gem_skill: null };
  assert.equal(styleOf('gem_skill', stored, reset), null);
  const relabel = editStyles(['gem_skill'], stored, reset, { label: '技2' });
  assert.deepEqual({ ...stored.gem_skill, ...relabel.gem_skill },
    { art: null, color: null, position: null, label: '技2' });
  const repaint = editStyles(['gem_skill'], stored, reset, { art: 'painted' });
  assert.deepEqual({ ...stored.gem_skill, ...repaint.gem_skill },
    { art: 'painted', color: null, position: null, label: null });
});
