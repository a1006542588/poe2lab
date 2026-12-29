import type { MarketItemRow, RealmCustomPrices } from '../../types/ipc';
import { UNIQUE_TABLETS } from './itemIconOptions.ts';

type Name = Pick<MarketItemRow, 'name_en' | 'name_cn' | 'category' | 'aliases'> & { api_type?: string };
type Base = Name & { id: string; category: 'Tablet' | 'Waystone' | 'Unique' };

// Identity only: a missing feed row is editable, not a zero-valued quote.
const tablet = (id: string, en: string, cn: string, ...stems: string[]): Base => ({
  id: `tablet_${id}`, category: 'Tablet', name_en: `${en} Tablet`, name_cn: `${cn}碑牌`,
  aliases: [`${en} Precursor Tablet`, ...(id === 'generic' ? ['Precursor Tablet'] : []),
    ...[cn, ...stems].flatMap(s => [`${s}石板`, `${s}碑牌`, `${s}先驱石板`, `${s}先驱碑牌`])],
});
export const ICON_BASES: Base[] = [
  ...Array.from({ length: 16 }, (_, i): Base => {
    const n = i + 1;
    return { id: `waystone_${n}`, category: 'Waystone', name_en: `Waystone (Tier ${n})`,
      name_cn: `引路石（${n} 阶）`, aliases: [`T${n}`, `引路石T${n}`, `T${n}引路石`, `${n}阶引路石`,
        `换界石（阶级 ${n}）`, `換界石（階級 ${n}）`, `引路石（阶级 ${n}）`] };
  }),
  tablet('breach', 'Breach', '裂隙', '裂痕'),
  tablet('delirium', 'Delirium', '迷雾', '惊悸', '谵妄', '惊悸迷雾'),
  tablet('expedition', 'Expedition', '探险', '先祖', '先祖秘藏'),
  tablet('ritual', 'Ritual', '祭祀', '仪式', '驱灵', '驱灵仪式'),
  tablet('generic', 'Irradiated', '辐照', '通用', '先驱', '能量辐照'),
  tablet('mapboss', 'Overseer', '霸主', '首领', '总督'),
  tablet('abyss', 'Abyss', '深渊'),
  tablet('incursion', 'Temple', '神庙', '瓦尔神庙', '瓦尔'),
  ...UNIQUE_TABLETS.map(({ id, name_en, name_cn }): Base =>
    ({ id, name_en, name_cn, category: 'Unique', aliases: [`传奇碑牌 ${name_cn}`] })),
];

const simplified: Record<string, string> = {
  換: '换', 階: '阶', 級: '级', 驅: '驱', 儀: '仪', 靈: '灵', 霧: '雾', 譫: '谵', 驚: '惊', 險: '险',
  輻: '辐', 總: '总', 領: '领', 淵: '渊', 廟: '庙', 爾: '尔',
};
const normalize = (s: string) => s.toLowerCase().replace(/[\s()（）]/g, '')
  .replace(/[換階級驅儀靈霧譫驚險輻總領淵廟爾]/g, c => simplified[c]);
const names = (row: Name) => [row.name_en, row.name_cn, ...(row.aliases || [])].filter(n => typeof n === 'string' && n);
const byName = new Map(ICON_BASES.flatMap(base => names(base).map(n => [normalize(n), base] as const)));
const byUniqueName = new Map(ICON_BASES.filter(base => base.category === 'Unique')
  .flatMap(base => names(base).map(n => [normalize(n), base] as const)));
const waystone = /^(?:(?:waystone|引路石|换界石)(?:tier|t|第|阶[位级])?(\d{1,2})阶?|(?:tier|t|第)?(\d{1,2})阶?(?:waystone|引路石|换界石)|t(\d{1,2}))$/;

// Only exact base names qualify. A named unique tablet is not its base's price.
function iconBase(row: Name, savedKey?: string) {
  const candidates = names(row);
  if (savedKey) candidates.unshift(savedKey);
  for (const name of candidates) {
    const unique = byUniqueName.get(normalize(name));
    if (unique) return unique;
  }
  if (/unique|暗金|传奇|傳奇/i.test(`${row.category || ''} ${row.api_type || ''}`)) return;
  for (const n of candidates) {
    const name = normalize(n);
    const match = waystone.exec(name);
    const base = byName.get(match ? `t${Number(match[1] || match[2] || match[3])}` : name);
    if (base) return base;
  }
}

const rank = (q: MarketItemRow) => q.suppressed ? 3 : q.price_source === 'custom_item' ? 2 : q.exalted > 0 ? 1 : 0;
export function iconQuotes(items: MarketItemRow[]) {
  const result = new Map<string, MarketItemRow>();
  for (const item of items) {
    const base = iconBase(item);
    if (!base) continue;
    const previous = result.get(base.id);
    if (!previous || rank(item) > rank(previous)) result.set(base.id, item);
  }
  return result;
}

export type PriceRow = Name & { key: string; base?: Base; quote?: MarketItemRow };
export function priceRows(items: MarketItemRow[], saved: RealmCustomPrices['items']) {
  const rows = new Map<string, PriceRow>();
  const quotes = iconQuotes(items);
  for (const q of items) {
    const base = iconBase(q);
    const id = base?.id ?? q.name_en;
    if (rows.has(id)) continue;
    rows.set(id, base ? { ...base, base, key: base.name_en, quote: quotes.get(id) } : { ...q, key: id, quote: q });
  }
  for (const base of ICON_BASES) {
    if (!rows.has(base.id)) rows.set(base.id, { ...base, base, key: base.name_en });
  }
  // Mirror CustomItemsIndex: newest edit wins, then explicit hides, then a stable key.
  const edited = new Set<string>();
  const entries = Object.entries(saved).sort(([ka, a], [kb, b]) =>
    (b.updated_at || 0) - (a.updated_at || 0) || Number(b.value <= 0) - Number(a.value <= 0) || (ka < kb ? -1 : 1));
  for (const [key, entry] of entries) {
    const base = iconBase(entry, key);
    const id = base?.id ?? (entry.name_en || key);
    if (edited.has(id)) continue;
    edited.add(id);
    const row = rows.get(id);
    if (row) row.key = key;
    else rows.set(id, { ...entry, name_en: entry.name_en || key, name_cn: entry.name_cn || key, key });
  }
  return [...rows.values()];
}

export function filterPrices(rows: PriceRow[], search: string, group: string) {
  const term = normalize(search);
  return rows.filter(row => {
    let groupOk = true;
    if (group === 'UniqueGear') {
      const cat = `${row.category || ''} ${row.api_type || ''}`;
      groupOk = !row.base && /unique|传奇|傳奇|暗金/i.test(cat);
    } else if (group === 'Currency') {
      const cat = `${row.category || ''} ${row.api_type || ''}`;
      groupOk = !row.base && !/unique|传奇|傳奇|暗金/i.test(cat);
    } else if (group) {
      groupOk = row.base?.category === group;
    }
    if (!groupOk) return false;
    return !term || [...names(row), row.category || '', row.key, ...(row.quote ? names(row.quote) : [])]
      .some(name => normalize(name).includes(term));
  });
}

export const amountText = (amount: number) => amount < 0.005 ? '<0.01' : Math.round(amount * 100) / 100;

// Mirrors the non-divine branch of format_item_price_name_v2, without the name/marker.
export function itemAmount(ex: number, de: number, dc: number, pc: Record<string, any>) {
  if (![ex, de, dc].every(n => Number.isFinite(n) && n > 0) || ex < (pc.min_exalted ?? 0)) return '';
  const chaos = pc.enable_c ?? true;
  const exalt = pc.enable_e ?? true;
  const d = ex / de, c = ex / (de / dc);
  if ((!chaos && !exalt) || ((pc.enable_d ?? true) && d >= Math.max(0.01, pc.d_min_d ?? 1))) {
    return `${amountText(d)}${pc.label_d?.trim() || 'D'}`;
  }
  if (chaos && (!exalt || c >= Math.max(0.1, pc.c_min_c ?? 3))) {
    const value = amountText(c);
    return pc.hide_1c && value === 1 ? '' : `${value}${pc.label_c?.trim() || 'C'}`;
  }
  return `${amountText(ex)}${pc.label_e?.trim() || 'E'}`;
}
