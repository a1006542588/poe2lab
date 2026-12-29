import { strict as assert } from 'node:assert';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import {
  applyGlobalOperation,
  parseFilterToAst,
  parseVoiceManifestCues,
  serializeAstToFilter,
} from '../src/filter_studio/filterAst.ts';
import {
  DEFAULT_BUILTIN_SOUNDS,
  DEFAULT_CLASSES,
  DEFAULT_CORE_EN_TO_CN,
  DEFAULT_SANDBOX_SAMPLES,
  DEFAULT_VOICE_CUES,
} from '../src/filter_studio/catalogData.ts';

const manifestPath = new URL('../src-tauri/resources/voice_packs/voice_packs_manifest.json', import.meta.url);
const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'));

const TEST_CATALOG = {
  classes: DEFAULT_CLASSES,
  enToCn: DEFAULT_CORE_EN_TO_CN,
  cnToEn: Object.fromEntries(Object.entries(DEFAULT_CORE_EN_TO_CN).map(([en, cn]) => [cn, en])),
  bases: [],
  builtinSounds: DEFAULT_BUILTIN_SOUNDS,
  voiceCues: DEFAULT_VOICE_CUES,
  sandboxDrops: DEFAULT_SANDBOX_SAMPLES,
};

const SAMPLE_FILTER = `
# 通货 · T0 大货
Show
    Class "Stackable Currency"
    BaseType == "Divine Orb"
    SetFontSize 44
    PlayEffect Red
    CustomAlertSoundOptional "PoE2Lab_xinglan_sweet/poe2lab_divine.mp3" 260

# 通货 · 常规小件
Show
    Class "Stackable Currency"
    BaseType == "Orb of Transmutation"
    SetFontSize 24
    PlayAlertSound 2 180

# 暗金 · 传奇装备
Show
    Rarity Unique
    SetFontSize 36
    PlayAlertSound 3 220

# 隐藏垃圾
Hide
    Class "Body Armours"
    Rarity Normal
    SetFontSize 18
`;

test('parseVoiceManifestCues loads all 112 bundled cues from object map and array formats', () => {
  const fromObj = parseVoiceManifestCues(manifest.cues);
  assert.equal(fromObj.length, 112);
  const divine = fromObj.find((c) => c.id === 'poe2lab_divine');
  assert.ok(divine);
  assert.equal(divine.file, 'poe2lab_divine.mp3');
  assert.equal(divine.category, 'currency');
  assert.equal(divine.tier, 'T0');

  const fromArr = parseVoiceManifestCues([
    { id: 'poe2lab_chaos', file: 'poe2lab_chaos.mp3', label_cn: '混沌石', category: 'currency', tier: 'T2' },
  ]);
  assert.equal(fromArr.length, 1);
  assert.equal(fromArr[0].id, 'poe2lab_chaos');
});

test('box_tune scales drop boxes with floor/jackpot boost, respects scope, and never touches Hide rules', () => {
  const rules = parseFilterToAst(SAMPLE_FILTER, TEST_CATALOG);
  assert.equal(rules.length, 4);

  const tuned = applyGlobalOperation(rules, {
    type: 'box_tune',
    offset: 4,
    minFloor: 36,
    jackpotFloor: 45,
  });
  assert.equal(tuned[0].style.fontSize, 45); // Jackpot clamped to 45
  assert.equal(tuned[1].style.fontSize, 36); // Small currency lifted to 36 floor
  assert.equal(tuned[2].style.fontSize, 40); // Unique 36 + 4 = 40
  assert.equal(tuned[3].style.fontSize, 18); // Hide rule strictly untouched!

  // Scoped to uniques only
  const uniqueOnly = applyGlobalOperation(rules, {
    type: 'box_tune',
    offset: 6,
    minFloor: 24,
    jackpotFloor: 42,
    category: 'uniques',
  });
  assert.equal(uniqueOnly[1].style.fontSize, 24); // Currency untouched
  assert.equal(uniqueOnly[2].style.fontSize, 42); // Unique 36 + 6 = 42
  assert.equal(uniqueOnly[3].style.fontSize, 18); // Hide untouched
});

test('batch_sound assigns local PoE2Lab_Custom audio by category and serializes losslessly', () => {
  const rules = parseFilterToAst(SAMPLE_FILTER, TEST_CATALOG);
  const withCustom = applyGlobalOperation(rules, {
    type: 'batch_sound',
    category: 'uniques',
    target: { kind: 'custom', voiceFile: 'PoE2Lab_Custom/my_gold_ding_a1b2c3d4.wav', volume: 280 },
  });
  assert.equal(withCustom[0].style.customSound?.path, 'PoE2Lab_xinglan_sweet/poe2lab_divine.mp3');
  assert.equal(withCustom[2].style.customSound?.enabled, true);
  assert.equal(withCustom[2].style.customSound?.path, 'PoE2Lab_Custom/my_gold_ding_a1b2c3d4.wav');
  assert.equal(withCustom[2].style.alertSound?.enabled, false);
  assert.equal(withCustom[3].style.customSound, undefined); // Hide untouched

  const text = serializeAstToFilter(withCustom, { title: 'CustomAudioTest', soundMode: 'voice' });
  assert.match(text, /CustomAlertSoundOptional "PoE2Lab_Custom\/my_gold_ding_a1b2c3d4\.wav" 280/);
  assert.match(text, /CustomAlertSoundOptional "PoE2Lab_xinglan_sweet\/poe2lab_divine\.mp3" 260/);
});
