import catalog from '../../src-tauri/src/market_client/categories.json';
import type { ParsedClipboardItem } from '../types/ipc';

export const CATEGORIES = [
  { val: '', label: '全部物品分类' },
  ...catalog.categories.map(([val, label]) => ({ val, label })),
];

const profiles = new Map(catalog.categories.map(([code, , profile]) => [
  code, catalog.profiles[profile as keyof typeof catalog.profiles],
]));

export function tradeFeatures(category: string) {
  const fields = profiles.get(category);
  return (name: string) => !fields || fields.includes(name);
}

export const TABLET_USES = 'pseudo.pseudo_number_of_uses_remaining';

export function itemCriteria(item: ParsedClipboardItem) {
  const category = item.trade2_category;
  const allows = tradeFeatures(category);
  const gem = category.startsWith('gem');
  const currency = category.startsWith('currency');
  const tablet = category === 'map.tablet';
  const waystone = category === 'map.waystone';
  const unique = item.rarity === '传奇';
  const craft = allows('craft') && ['普通', '魔法'].includes(item.rarity) && item.ilvl >= 80;
  const values = item.local_stats;
  const extra: Record<string, string> = {};
  const add = (key: string, n: number) => { if (n > 0) extra[key] = String(n); };
  if (gem) {
    add('gem_level_min', item.gem_level);
    if (allows('gem_sockets')) add('gem_sockets_min', item.sockets);
  }
  if (tablet) add('tablet_uses', item.tablet_uses);
  if (waystone) {
    const ws = item.waystone_stats;
    add('map_tier_min', item.waystone_tier);
    if (ws?.iir >= 20) add('map_iir_min', Math.floor(ws.iir * 0.85));
    if (ws?.packsize >= 15) add('map_packsize_min', Math.floor(ws.packsize * 0.85));
    if (ws?.rare_monsters >= 15) add('map_rare_monsters_min', Math.floor(ws.rare_monsters * 0.85));
    if (ws?.drop_chance >= 60) add('map_bonus_min', Math.floor(ws.drop_chance * 0.85));
  }
  if (category && allows('area_level')) add('area_level_min', item.area_level);
  if (allows('defence')) {
    add('ar_min', Math.floor(values.armour * 0.85));
    add('ev_min', Math.floor(values.evasion * 0.85));
    if (allows('block')) add('block_min', Math.floor(values.block * 0.85));
  }
  if (allows('rune_sockets')) add('rune_sockets_min', item.sockets);
  return {
    gem, currency, tablet, waystone, unique, craft, extra, allows,
    useBase: gem || currency || tablet || unique || craft || !category,
    baseEn: item.tablet_canonical_en || item.base_type_en || item.base_type,
    baseCn: item.tablet_canonical_cn || item.base_type_cn || item.base_type,
  };
}

export const EXTRA_LABELS: Record<string, string> = {
  gem_level_min: '宝石等级', gem_sockets_min: '辅助孔', tablet_uses: '剩余次数',
  area_level_min: '区域等级', ar_min: '护甲', ev_min: '闪避', block_min: '格挡%',
  rune_sockets_min: '符文孔', map_tier_min: '引路阶', map_iir_min: '稀有度%',
  map_packsize_min: '怪群%', map_rare_monsters_min: '稀有怪%', map_bonus_min: '掉图%',
};
