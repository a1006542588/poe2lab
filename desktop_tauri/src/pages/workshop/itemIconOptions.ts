export type Group = 'waystone' | 'tablet' | 'unique' | 'gem';
export type Position = 'top' | 'corner';
export const PAINTED_LABELS = {
  waystone_white: '引路石 · 白', waystone_yellow: '引路石 · 黄',
  waystone_red: '引路石 · 红', waystone_t16: '引路石 · T16',
  tablet_breach: '碑牌 · 裂隙', tablet_delirium: '碑牌 · 迷雾',
  tablet_expedition: '碑牌 · 探险', tablet_ritual: '碑牌 · 祭祀',
  tablet_irradiated: '碑牌 · 通用', tablet_overseer: '碑牌 · 首领',
  tablet_abyss: '碑牌 · 深渊', tablet_temple: '碑牌 · 神庙',
  uncut_skill_gem: '宝石 · 技能', uncut_support_gem: '宝石 · 辅助', uncut_spirit_gem: '宝石 · 精魂',
};
export type PaintedKey = keyof typeof PAINTED_LABELS;
export type Art = 'original' | 'painted' | PaintedKey;
export type Item = { id: string; group: Group; label: string; color: string; paintedKey: PaintedKey; name_cn?: string };
export type Override = { label?: string | null; color?: string | null; position?: Position | null; art?: Art | null };
export type Overrides = Record<string, Override | null>;
export type Props = {
  options: Record<string, unknown>;
  enabled: boolean;
  save: (patch: Record<string, unknown>) => Promise<unknown>;
};

// Stable keys from the bridge's icon_targets allowlist. Never persist paths.
export const GROUPS: Record<Group, string> = { waystone: '引路石', tablet: '先驱碑牌', unique: '传奇碑牌', gem: '未切割宝石' };
function uniqueTablet(id: string, name_en: string, name_cn: string, label: string, paintedKey: PaintedKey) {
  return { id: `unique_${id}`, name_en, name_cn, label, paintedKey, group: 'unique' as const, color: '#FFC178' };
}
export const UNIQUE_TABLETS = [
  uniqueTablet('breachunique1', 'Wraeclast Besieged', '围困瓦尔克拉斯', '围困', 'tablet_breach'),
  uniqueTablet('deliriumunique1', 'Clear Skies', '万里晴空', '晴空', 'tablet_delirium'),
  uniqueTablet('ritualunique1', 'Freedom of Faith', '信念的自由', '信念', 'tablet_ritual'),
  uniqueTablet('genericunique1', 'The Grand Project', '宏伟计划', '宏伟', 'tablet_irradiated'),
  uniqueTablet('genericunique3', 'Visions of Paradise', '乐园幻象', '乐园', 'tablet_irradiated'),
  uniqueTablet('overseerunique1', 'Season of the Hunt', '狩猎时节', '狩猎', 'tablet_overseer'),
  uniqueTablet('overseerunique2', 'Cruel Hegemony', '残酷霸权', '霸权', 'tablet_overseer'),
  uniqueTablet('abyssunique1', 'Unforeseen Consequences', '无常因果', '因果', 'tablet_abyss'),
  uniqueTablet('mastereddomain', 'Mastered Domain', '疆域主宰', '疆域', 'tablet_irradiated'),
];
export const ITEMS: Item[] = [
  ...Array.from({ length: 16 }, (_, i): Item => {
    const tier = i + 1;
    const color = tier === 16 ? '#FFD700' : tier === 15 ? '#FF5A5A' :
      tier >= 11 ? '#D4A0FF' : tier >= 6 ? '#72D8FF' : '#C5E9DB';
    const paintedKey = tier === 16 ? 'waystone_t16' : tier >= 11 ? 'waystone_red' :
      tier >= 6 ? 'waystone_yellow' : 'waystone_white';
    return { id: `waystone_${tier}`, group: 'waystone', label: `T${tier}`, color, paintedKey };
  }),
  { id: 'tablet_breach', group: 'tablet', label: '裂隙', color: '#E59BFF', paintedKey: 'tablet_breach' },
  { id: 'tablet_delirium', group: 'tablet', label: '迷雾', color: '#C5D2FF', paintedKey: 'tablet_delirium' },
  { id: 'tablet_expedition', group: 'tablet', label: '探险', color: '#FFC766', paintedKey: 'tablet_expedition' },
  { id: 'tablet_ritual', group: 'tablet', label: '祭祀', color: '#FF8282', paintedKey: 'tablet_ritual' },
  { id: 'tablet_generic', group: 'tablet', label: '通用', color: '#F4E8DA', paintedKey: 'tablet_irradiated' },
  { id: 'tablet_mapboss', group: 'tablet', label: '首领', color: '#FFBE5A', paintedKey: 'tablet_overseer' },
  { id: 'tablet_abyss', group: 'tablet', label: '深渊', color: '#87FF87', paintedKey: 'tablet_abyss' },
  { id: 'tablet_incursion', group: 'tablet', label: '神庙', color: '#FFE15A', paintedKey: 'tablet_temple' },
  ...UNIQUE_TABLETS,
  { id: 'gem_skill', group: 'gem', label: '技能', color: '#7DFFD6', paintedKey: 'uncut_skill_gem' },
  { id: 'gem_support', group: 'gem', label: '辅助', color: '#82C8FF', paintedKey: 'uncut_support_gem' },
  { id: 'gem_spirit', group: 'gem', label: '精魂', color: '#FFDB78', paintedKey: 'uncut_spirit_gem' },
];

export const HIGH = ['waystone_15', 'waystone_16'];
export const groupItems = (group: Group) => ITEMS.filter(item => item.group === group);
export const countGroup = (selected: Set<string>, group: Group) =>
  groupItems(group).filter(item => selected.has(item.id)).length;

export function selection(options: Props['options']) {
  const ids = options.icon_selected;
  return new Set(ITEMS.filter(item => {
    // An empty explicit list is a valid selection, not a request for the default.
    if (Array.isArray(ids)) return ids.includes(item.id);
    if (item.group === 'gem') return options.icon_uncut_gems === true;
    if (item.group === 'unique') return options.icon_unique_tablets === true;
    if (item.group === 'tablet') return Boolean(options.icon_tablets ?? (options.include_tablets !== false));
    return options.include_waystones !== false && (options.icon_all_waystones !== false || HIGH.includes(item.id));
  }).map(item => item.id));
}

export function replaceGroup(selected: Set<string>, group: Group, mode: 'all' | 'high' | 'off') {
  const next = new Set(selected);
  for (const { id } of groupItems(group)) {
    if (mode === 'all' || (mode === 'high' && HIGH.includes(id))) next.add(id);
    else next.delete(id);
  }
  return next;
}

export function selectionPatch(selected: Set<string>) {
  return {
    icon_selected: ITEMS.filter(item => selected.has(item.id)).map(item => item.id),
    include_waystones: countGroup(selected, 'waystone') > 0,
    icon_all_waystones: countGroup(selected, 'waystone') === 16,
    icon_tablets: countGroup(selected, 'tablet') > 0,
    icon_unique_tablets: countGroup(selected, 'unique') > 0,
    icon_uncut_gems: countGroup(selected, 'gem') > 0,
  };
}

export const validLabel = (text?: string | null) =>
  !text || (typeof text === 'string' && /^[\p{Script=Han}A-Za-z0-9]{1,3}$/u.test(text));

// A null edit resets an item. Keep it distinct from a missing edit, even
// after later changes, since ConfigStore deep-merges individual fields.
export function styleOf(id: string, stored: Overrides | undefined, edits: Overrides) {
  return Object.hasOwn(edits, id) ? edits[id] : stored?.[id];
}

export function editStyles(ids: Iterable<string>, stored: Overrides | undefined, edits: Overrides, patch: Override) {
  const next = { ...edits };
  for (const id of ids) {
    next[id] = { label: null, color: null, position: null, art: null, ...styleOf(id, stored, edits), ...patch };
  }
  return next;
}

export function previewStyle(item: Item, position: Position, style?: Override | null) {
  const corner = (style?.position || position) === 'corner';
  const defaultText = item.group === 'waystone' && corner ? item.label.slice(1) : item.label;
  const color = style?.color && /^#[0-9a-f]{6}$/i.test(style.color) ? style.color : item.color;
  const label = style?.label && validLabel(style.label) ? style.label : defaultText;
  const art: Art = style?.art && (style.art === 'painted' || Object.hasOwn(PAINTED_LABELS, style.art))
    ? style.art : 'original';
  const base = art === 'original' ? null : art === 'painted' ? item.paintedKey : art;
  return { corner, defaultText, color, label, art, base };
}
