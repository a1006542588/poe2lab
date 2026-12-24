// Deliberately exclude accounts, whispers, URLs and tokens from the text
// passed to the local matcher. No user pattern is evaluated in the webview.
export function marketItemText(row: any): string {
  const c = row.item_card || {};
  const strings = (a: unknown) => Array.isArray(a) ? a.filter(x => typeof x === 'string') : [];
  const mods = Array.isArray(c.mod_details) ? c.mod_details.flatMap((m: any) => [m?.cn, m?.en]) : [];
  return [
    row.item_name_cn, row.item_type_cn, row.item_name_en, row.item_type_en,
    row.category, c.category, c.rarity,
    c.ilvl && `物等 ${c.ilvl}`, c.quality && `品质 +${c.quality}%`, c.sockets && `${c.sockets} 孔`,
    c.corrupted && '已腐化 Corrupted', c.fractured_item && '已分裂 Fractured',
    c.desecrated && '已亵渎 Desecrated',
    ...strings(c.props), ...strings(c.implicits), ...strings(c.explicits), ...mods,
  ].filter(v => typeof v === 'string' && v.length > 0).join('\n');
}

export const MARKET_PATTERNS = [
  ['生命或护盾', '最大生命|最大能量[护護]盾|maximum (life|energy shield)'],
  ['元素抗性', '(火焰?|冰冷?|闪电|閃電|元素|fire|cold|lightning|elemental) *(抗性|resistance)'],
  ['移动速度', '移[动動]速度|movement speed'],
  ['技能等级', '(技能|宝石|寶石).{0,12}等[级級]|level of .*skills?|gem level'],
  ['寻宝词缀', '物品稀有[度性]|物品[数數]量|rarity of items|quantity of items'],
  ['终局地图与碑牌', '引路石|[碑石]牌|[先驱驅]+者石板|waystone|tablet'],
  ['危险词缀', '反射|反[弹彈]|[无無]法再生|不能再生|reflect|cannot regenerate'],
] as const;

export function readPatterns(raw: string | null): string[] {
  try {
    const saved = JSON.parse(raw || '[]');
    if (Array.isArray(saved)) return [...new Set<string>(saved.filter(v =>
      typeof v === 'string' && v.trim().length > 0 && v.length <= 160,
    ))].slice(0, 30);
  } catch { /* damaged local data */ }
  return [];
}
