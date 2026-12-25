import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { readStrategy, switchTheme } from '../src/pages/workshop/filterPreferences.ts';
import {
  activeFilterText, commitFilterRule, editFilterRule, readFilterGroups,
} from '../src/pages/workshop/filterEditor.ts';

test('strategy defaults preserve drops; explicit locks and activity survive theme changes', () => {
  assert.deepEqual(readStrategy(), { focus: '', locked_bases: [], hidden_bases: [], strict_hide_unknown: false });
  const strategy = readStrategy({ locked_bases: [' Heavy Belt ', 'Heavy Belt', '', '神圣石'],
    hidden_bases: ['Scroll of Wisdom'], strict_hide_unknown: true, focus: 'expedition' });
  assert.deepEqual(strategy.locked_bases, ['Heavy Belt', '神圣石']);
  const next = switchTheme({ strategy, tiers: {}, compat_price_patch: false }, { tiers: {}, compat_price_patch: true });
  assert.deepEqual(next.strategy, strategy);
  assert.equal(next.compat_price_patch, false);
});

test('editor preserves interleaved rule order, exact matches and external sound references', () => {
  const groups = readFilterGroups([
    { rules: [
      { index: 0, raw_block: 'Show\n    BaseType == "A#B"\n    Continue' },
      { index: 2, raw_block: 'Show\n    CustomAlertSoundOptional "folder X/a#b.mp3" 120\n    SetFontSize 36' },
    ] },
    { rules: [{ index: 1, raw_block: 'Hide\n    Class "Rings"' }] },
  ]);
  const edit = editFilterRule(groups[0].rules[1]);
  assert.ok(!edit.text.includes('folder X'));
  edit.text = edit.text.replace('36', '42');
  const edited = commitFilterRule(groups, edit);
  const text = activeFilterText(edited);
  assert.match(text, /BaseType == "A#B"\n    Continue\n\nHide\n    Class "Rings"\n\nShow/);
  assert.match(text, /"folder X\/a#b.mp3" 120\n    SetFontSize 42/);
  edited[1].enabled = false;
  assert.ok(!activeFilterText(edited).includes('Hide'));
  edited[0].rules[1].enabled = false;
  assert.ok(!activeFilterText(edited).includes('AlertSound'));
  edited[0].enabled = false;
  assert.throws(() => activeFilterText(edited));
  assert.throws(() => commitFilterRule(groups, { ...edit, text: 'Show\nHide' }));
});
