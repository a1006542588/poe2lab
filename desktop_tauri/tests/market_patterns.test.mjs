import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { marketItemText, MARKET_PATTERNS, readPatterns } from '../src/overlays/marketPatterns.ts';

test('market filters search item text without seller or account details', () => {
  const text = marketItemText({ item_type_cn: '引路石', item_type_en: 'Waystone',
    account: 'private', character: 'private', whisper: 'private', hideout_token: 'private',
    item_card: { props: ['品质 +20%'], mod_details: [{ cn: '反射伤害', en: 'Reflect damage' }] } });
  assert.doesNotMatch(text, /private/);
  assert.match(text, /品质 \+20%/);
  assert.match(text, /Reflect damage/);
  assert.deepEqual(MARKET_PATTERNS.filter(([, s]) => new RegExp(s, 'i').test(text)).map(([name]) => name),
    ['终局地图与碑牌', '危险词缀']);
});

test('regex bookmarks tolerate malformed caches and cap lists', () => {
  assert.deepEqual(readPatterns('{'), []);
  assert.deepEqual(readPatterns('[false,"x","x",{}," "]'), ['x']);
  assert.equal(readPatterns(JSON.stringify(Array.from({length: 40}, (_, i) => `${i}`))).length, 30);
});
