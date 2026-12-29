import { strict as assert } from 'node:assert';
import { test } from 'node:test';
import { ICON_BASES, filterPrices, iconQuotes, itemAmount, priceRows } from '../src/pages/workshop/iconPricing.ts';
import { ITEMS } from '../src/pages/workshop/itemIconOptions.ts';

test('33 editable items have no fabricated quotes and can be found by group, name or tier', () => {
  const rows = priceRows([], {});
  assert.equal(rows.length, 33);
  assert.deepEqual(rows.map(r => r.base.id), ITEMS.filter(i => i.group !== 'gem').map(i => i.id));
  assert.ok(rows.every(r => !r.quote && r.key === r.name_en));
  assert.equal(filterPrices(rows, '', 'Waystone').length, 16);
  assert.equal(filterPrices(rows, '', 'Tablet').length, 8);
  assert.equal(filterPrices(rows, '', 'Unique').length, 9);
  assert.equal(filterPrices(rows, '碑牌', '').length, 17);
  assert.equal(filterPrices(rows, '引路石', '').length, 16);
  for (const name of ['t15', '引路石（ 15 阶）', '換界石（階級 15）', 'Waystone (Tier 15)']) {
    assert.deepEqual(filterPrices(rows, name, '').map(r => r.key), ['Waystone (Tier 15)']);
  }
  assert.equal(filterPrices(rows, '仪式碑牌', '')[0].key, 'Ritual Tablet');
  assert.equal(filterPrices(rows, '首领碑牌', '')[0].key, 'Overseer Tablet');
  assert.equal(filterPrices(rows, '通用碑牌', '')[0].key, 'Irradiated Tablet');
});

test('base aliases and legacy override keys round trip, including zero, even without a feed', () => {
  const old = { name_en: '', name_cn: '仪式碑牌', value: 0, unit: 'C' };
  const saved = { '仪式碑牌': old, T15: { value: 2.5, unit: 'D' } };
  const quote = { name_en: 'Ritual Tablet', name_cn: '祭祀碑牌', exalted: 30 };
  const hidden = { ...quote, exalted: 0, suppressed: true, price_source: 'custom_item' };
  for (const items of [[], [quote, hidden], [hidden, quote]]) {
    const rows = priceRows(items, saved);
    assert.equal(rows.length, 33);
    const ritual = rows.find(r => r.name_en === 'Ritual Tablet');
    assert.equal(saved[ritual.key].value, 0);
    assert.equal(ritual.quote, items.length ? hidden : undefined);
    assert.equal(rows.find(r => r.name_en === 'Waystone (Tier 15)').key, 'T15');
    assert.equal(rows.find(r => r.name_en === 'Waystone (Tier 1)').key, 'Waystone (Tier 1)');
  }
  const afterReset = priceRows([quote], {});
  assert.equal(afterReset.find(r => r.name_en === 'Ritual Tablet').key, 'Ritual Tablet');
});

test('real quotes are resolved by base or alias, never by a substring or a unique name', () => {
  const unique = { name_en: 'Clear Skies', name_cn: '万里晴空 · 迷雾碑牌', category: 'Unique', aliases: ['Delirium Tablet'], exalted: 200 };
  const other = { name_en: 'Orb', name_cn: '宝珠', category: 'Currency', exalted: 12 };
  const waystone = { name_en: 'Waystone (Tier 16)', name_cn: '引路石（ 16 阶）', exalted: 0.2 };
  const temple = { name_en: '', name_cn: '瓦尔神庙碑牌', aliases: ['Temple Tablet'], exalted: 5 };
  const edited = { ...waystone, price_source: 'custom_item', exalted: 0.5 };
  const items = [unique, other, edited, waystone, temple];
  const quotes = iconQuotes(items);
  assert.equal(quotes.size, 3);
  assert.equal(quotes.get('unique_deliriumunique1'), unique);
  assert.equal(quotes.has('tablet_delirium'), false);
  assert.equal(quotes.get('tablet_incursion'), temple);
  assert.equal(quotes.get('waystone_16'), edited);
  assert.equal(priceRows(items, {}).length, 34);
  assert.equal(iconQuotes(ICON_BASES.map(row => ({ ...row, exalted: 1 }))).size, 33);
});

test('old aliases resolve to the newest saved edit, or the hidden one on a tie', () => {
  const rows = priceRows([], {
    'Waystone (Tier 15)': { value: 9, updated_at: 7 },
    'T15引路石': { value: 0, updated_at: 7 },
    '換界石（階級 16）': { value: 2, updated_at: 2 },
    T16: { value: 0, updated_at: 1 },
    深淵先驅石板: { value: 0 },
    瓦爾神廟先驅碑牌: { value: 15 },
    宏伟计划: { value: 10, category: '传奇碑牌' },
  });
  assert.equal(rows.length, 33);
  const key = name => rows.find(r => r.name_en === name).key;
  assert.equal(key('Waystone (Tier 15)'), 'T15引路石');
  assert.equal(key('Waystone (Tier 16)'), '換界石（階級 16）');
  assert.equal(key('Abyss Tablet'), '深淵先驅石板');
  assert.equal(key('Temple Tablet'), '瓦爾神廟先驅碑牌');
  assert.equal(key('The Grand Project'), '宏伟计划');
});

test('nine exact unique prices do not leak into regular tablets or other unique tablets', () => {
  const names = ['Wraeclast Besieged', 'Clear Skies', 'Freedom of Faith', 'The Grand Project',
    'Visions of Paradise', 'Season of the Hunt', 'Cruel Hegemony', 'Unforeseen Consequences', 'Mastered Domain'];
  const items = names.map((name_en, i) => ({ name_en, category: '传奇碑牌', exalted: i + 1, aliases: ['Breach Tablet'] }));
  const quotes = iconQuotes(items);
  assert.equal(quotes.size, 9);
  assert.equal(quotes.get('unique_genericunique1').exalted, 4);
  assert.equal(quotes.get('unique_genericunique3').exalted, 5);
  assert.equal(quotes.get('unique_mastereddomain').exalted, 9);
  assert.equal(quotes.has('tablet_breach'), false);
  assert.equal(iconQuotes([{ name_en: 'Unrelated', api_type: 'UniqueTablets', aliases: ['Breach Tablet'], exalted: 1 }]).size, 0);
  assert.equal(iconQuotes(['T150', 'T1.5', '裂隙碑牌剩余次数', 'Breach Tablet of Plenty'].map(name_en => ({ name_en, exalted: 1 }))).size, 0);
});

test('icon and ground preview use the same thresholds, two decimal places, switches and units', () => {
  const price = (ex, cfg = {}) => itemAmount(ex, 200, 40, cfg);
  assert.equal(price(0.2), '0.2E');
  assert.equal(price(0.001), '<0.01E');
  assert.equal(price(0.2, { min_exalted: 1 }), '');
  assert.equal(price(0.2, { min_exalted: 0, label_e: '崇' }), '0.2崇');
  assert.equal(price(5, { c_min_c: 1, hide_1c: true }), '');
  assert.equal(price(5, { c_min_c: 1, hide_1c: false }), '1C');
  assert.equal(price(25.75, { label_c: '混' }), '5.15混');
  assert.equal(price(25.75, { enable_c: false }), '25.75E');
  assert.equal(price(215, { label_d: '神' }), '1.08神');
  assert.equal(price(25, { enable_c: false, enable_e: false }), '0.13D');
  assert.equal(price(0), '');
  assert.equal(price(Number.NaN), '');
  assert.equal(itemAmount(5, 0, 20, {}), '');
});

test('filterPrices separates UniqueGear equipment from Unique tablets and Currency', () => {
  const feed = [
    { name_en: 'Headhunter', name_cn: '猎首', category: '传奇护甲', exalted: 30000 },
    { name_en: 'Astramentis', name_cn: '星芒', category: '传奇饰品', exalted: 18000 },
    { name_en: 'Clear Skies', name_cn: '万里晴空', category: '传奇碑牌', exalted: 200 },
    { name_en: 'Divine Orb', name_cn: '神圣石', category: '通货', exalted: 300 },
  ];
  const rows = priceRows(feed, { '自定义传奇': { name_cn: '自定义传奇', category: '传奇暗金', value: 5, unit: 'D' } });
  const uniqueGear = filterPrices(rows, '', 'UniqueGear');
  assert.deepEqual(uniqueGear.map(r => r.name_cn), ['猎首', '星芒', '自定义传奇']);
  assert.equal(filterPrices(rows, '', 'Unique').length, 9);
  assert.deepEqual(filterPrices(rows, '', 'Currency').map(r => r.name_en), ['Divine Orb']);
});
