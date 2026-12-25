import { useEffect, useState } from 'preact/hooks';
import { api } from '../../api/tauri';
import { tierColor } from '../../overlays/modTints';
import { useAppStore } from '../../state/appStore';
import type { AffixFamilySummary, AffixQuery, AffixQueryResponse } from '../../types/ipc';
import { familyKey, familyTint, tierSummary } from './affixColors';

const ATTR_VARIANTS: Array<{ id: AffixQuery['attribute_variant']; label: string }> = [
  { id: 'all', label: '全部基底' },
  { id: 'str', label: '力量' },
  { id: 'dex', label: '敏捷' },
  { id: 'int', label: '智慧' },
  { id: 'str_dex', label: '力敏' },
  { id: 'str_int', label: '力智' },
  { id: 'dex_int', label: '敏智' },
];

const SOURCES: Array<{ id: AffixQuery['source']; label: string }> = [
  { id: 'all', label: '全部来源' },
  { id: 'base', label: '基础常规' },
  { id: 'essence', label: '精髓词缀' },
  { id: 'desecrated', label: '深渊亵渎' },
  { id: 'rune', label: '符文/灵核' },
];

const ILVL_BRACKETS: Array<{ id: AffixQuery['ilvl_bracket']; label: string }> = [
  { id: 'all', label: '全物等' },
  { id: 'lv1_to45', label: '1–45' },
  { id: 'lv46_to65', label: '46–65' },
  { id: 'lv66_to75', label: '66–75' },
  { id: 'lv76_to81', label: '76–81' },
  { id: 'lv82_plus', label: '82+' },
];

const CATEGORY_CN: Record<string, string> = {
  Amulets: '项链',
  Belts: '腰带',
  Rings: '戒指',
  Body_Armours_str: '胸甲(力)',
  Body_Armours_dex: '胸甲(敏)',
  Body_Armours_int: '胸甲(智)',
  Body_Armours_str_dex: '胸甲(力敏)',
  Body_Armours_str_int: '胸甲(力智)',
  Body_Armours_dex_int: '胸甲(敏智)',
  Boots_str: '鞋子(力)',
  Boots_dex: '鞋子(敏)',
  Boots_int: '鞋子(智)',
  Boots_str_dex: '鞋子(力敏)',
  Boots_str_int: '鞋子(力智)',
  Boots_dex_int: '鞋子(敏智)',
  Gloves_str: '手套(力)',
  Gloves_dex: '手套(敏)',
  Gloves_int: '手套(智)',
  Gloves_str_dex: '手套(力敏)',
  Gloves_str_int: '手套(力智)',
  Gloves_dex_int: '手套(敏智)',
  Helmets_str: '头盔(力)',
  Helmets_dex: '头盔(敏)',
  Helmets_int: '头盔(智)',
  Helmets_str_dex: '头盔(力敏)',
  Helmets_str_int: '头盔(力智)',
  Helmets_dex_int: '头盔(敏智)',
  Shields_str: '盾牌(力)',
  Shields_str_dex: '盾牌(力敏)',
  Shields_str_int: '盾牌(力智)',
  Bucklers: '轻盾',
  Foci: '法器',
  Quivers: '箭袋',
  Bows: '弓类',
  Crossbows: '战弩',
  Daggers: '匕首',
  One_Hand_Maces: '单手锤',
  One_Hand_Swords: '单手剑',
  Two_Hand_Maces: '双手锤',
  Two_Hand_Swords: '双手剑',
  Quarterstaves: '节杖',
  Sceptres: '权杖',
  Spears: '战矛',
  Staves: '长杖',
  Talismans: '魔符',
  Traps: '陷阱',
  Wands: '法杖',
  Charms: '咒符',
  Life_Flasks: '生命药剂',
  Mana_Flasks: '魔力药剂',
  Waystones: '引路石',
  Jewels: '珠宝',
};

function formatCategoryCn(raw: string): string {
  if (!raw) return '装备';
  if (CATEGORY_CN[raw]) return CATEGORY_CN[raw];
  return raw
    .replace(/\(str_dex\)/gi, '(力敏)')
    .replace(/\(str_int\)/gi, '(力智)')
    .replace(/\(dex_int\)/gi, '(敏智)')
    .replace(/\(str\)/gi, '(力)')
    .replace(/\(dex\)/gi, '(敏)')
    .replace(/\(int\)/gi, '(智)');
}

const TAG_CN: Record<string, string> = {
  amanamu: '阿玛纳姆(深渊)',
  kurgal: '库尔加(深渊)',
  ulaman: '乌拉曼(深渊)',
  fire: '火焰',
  cold: '冰霜',
  lightning: '闪电',
  chaos: '混沌',
  physical: '物理',
  life: '生命',
  mana: '魔力/精魂',
  speed: '速度',
  critical: '暴击',
  attack: '攻击',
  caster: '法术',
  gem: '技能等级',
  resistance: '抗性',
  damage: '伤害',
  projectile: '投射物',
  defence: '防御',
  armour: '护甲',
  evasion: '闪避',
  energy_shield: '能量护盾',
  elemental: '元素',
  ailment: '异常状态',
  attribute: '属性',
  minion: '召唤生物',
  curse: '诅咒',
  aura: '光环',
};

function poeTagClass(tag: string): string {
  const t = tag.toLowerCase();
  if (t.includes('fire') || tag.includes('火')) return 'poe-tag-fire';
  if (t.includes('cold') || tag.includes('冰')) return 'poe-tag-cold';
  if (t.includes('lightning') || tag.includes('电') || tag.includes('雷')) return 'poe-tag-lightning';
  if (t.includes('chaos') || tag.includes('混沌')) return 'poe-tag-chaos';
  if (t.includes('phys') || tag.includes('物理')) return 'poe-tag-physical';
  if (t.includes('life') || tag.includes('生命')) return 'poe-tag-life';
  if (t.includes('mana') || tag.includes('魔力') || tag.includes('精魂')) return 'poe-tag-mana';
  if (t.includes('speed') || tag.includes('速度')) return 'poe-tag-speed';
  if (t.includes('crit') || tag.includes('暴击')) return 'poe-tag-critical';
  return '';
}

export function AffixEncyclopediaTab() {
  const { pushToast } = useAppStore();

  const [query, setQuery] = useState<AffixQuery>({
    category: null,
    attribute_variant: 'all',
    tags: [],
    source: 'all',
    ilvl_bracket: 'all',
    max_ilvl: null,
    affix_type: null,
    search_text: '',
    sort_by: 'weight_share_desc',
  });
  const [resp, setResp] = useState<AffixQueryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [visibleLimit, setVisibleLimit] = useState(120);
  const [searchDraft, setSearchDraft] = useState('');
  const [selectedFamily, setSelectedFamily] = useState<AffixFamilySummary | null>(null);
  const selectedTint = selectedFamily && familyTint(selectedFamily);
  const [exportColor, setExportColor] = useState('#E6B86A');

  useEffect(() => {
    const t = window.setTimeout(() => {
      setQuery((q) => (q.search_text === searchDraft ? q : { ...q, search_text: searchDraft }));
    }, 120);
    return () => window.clearTimeout(t);
  }, [searchDraft]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setVisibleLimit(120);
    api
      .affixQuery(query)
      .then((res) => {
        if (!active) return;
        setResp(res);
        setSelectedFamily((prev) => {
          const key = prev && familyKey(prev);
          return res.families.find(f => familyKey(f) === key) ?? res.families[0] ?? null;
        });
      })
      .catch(() => {})
      .finally(() => active && setLoading(false));
    return () => {
      active = false;
    };
  }, [query]);

  function toggleTag(tag: string) {
    setQuery((q) => ({
      ...q,
      tags: q.tags.includes(tag) ? q.tags.filter((t) => t !== tag) : [...q.tags, tag],
    }));
  }

  async function handleExportMarket(fam: AffixFamilySummary) {
    await api.affixExportMarket(fam.family_id);
    await api.showOverlayWindow('market_overlay', true);
    pushToast(`已将「${fam.top_tier_text}」导入中文市集搜索条件！`, 'ok');
  }

  async function handleExportColor(fam: AffixFamilySummary) {
    try {
      const res = await api.affixExportColor(fam.family_id, exportColor);
      if (res?.ok === false) throw new Error(res.error || '添加词缀失败。');
      pushToast(res?.message || `已加入高价值词缀：${fam.top_tier_text}。可在补丁页设置数值门槛。`, 'ok');
    } catch (err) {
      pushToast(String(err), 'err');
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      {/* 5-Axis Horizontal Chip Filters */}
      <section class="panel" style={{ gap: 10 }}>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <input
            class="input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="搜索 1.0 词缀文本或关键词（如 移动速度 / 投射物 / 最大生命 / 精魂）..."
            value={searchDraft}
            onInput={(e) => setSearchDraft((e.target as HTMLInputElement).value)}
          />
          <select
            class="select"
            style={{ width: 136 }}
            value={query.affix_type || ''}
            onChange={(e) =>
              setQuery((q) => ({ ...q, affix_type: (e.target as HTMLSelectElement).value || null }))
            }
          >
            <option value="">全部词缀类型</option>
            <option value="prefix">仅前缀</option>
            <option value="suffix">仅后缀</option>
            <option value="corrupted">腐化</option>
            <option value="desecrated">亵渎</option>
            <option value="augment">增幅器</option>
            <option value="bonded">绑定词缀</option>
          </select>
          <select
            class="select"
            style={{ width: 168 }}
            value={query.sort_by}
            onChange={(e) =>
              setQuery((q) => ({ ...q, sort_by: (e.target as HTMLSelectElement).value as AffixQuery['sort_by'] }))
            }
          >
            <option value="weight_share_desc">按权重占比降序</option>
            <option value="ilvl_desc">按最高物等降序</option>
            <option value="ilvl_asc">按物等升序</option>
            <option value="tier_count_desc">按词缀条数降序</option>
            <option value="name_asc">按名称排序</option>
          </select>
        </div>

        {/* Axis 1: Equipment Category */}
        <div class="chip-row">
          <button
            type="button"
            class={`chip ${!query.category ? 'active' : ''}`}
            onClick={() => setQuery((q) => ({ ...q, category: null }))}
          >
            全装备类别
          </button>
          {(resp?.categories || []).map((cat) => (
            <button
              key={cat}
              type="button"
              class={`chip ${query.category === cat ? 'active' : ''}`}
              onClick={() => setQuery((q) => ({ ...q, category: q.category === cat ? null : cat }))}
            >
              {formatCategoryCn(cat)}
            </button>
          ))}
        </div>

        {/* Axis 2 + Axis 4 + Axis 5 */}
        <div style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
          <div class="chip-row">
            {ATTR_VARIANTS.map((a) => (
              <button
                key={a.id}
                type="button"
                class={`chip ${query.attribute_variant === a.id ? 'active' : ''}`}
                onClick={() => setQuery((q) => ({ ...q, attribute_variant: a.id }))}
              >
                {a.label}
              </button>
            ))}
          </div>
          <span style={{ color: 'var(--border-gold)' }}>|</span>
          <div class="chip-row">
            {SOURCES.map((s) => (
              <button
                key={s.id}
                type="button"
                class={`chip ${query.source === s.id ? 'active' : ''}`}
                onClick={() => setQuery((q) => ({ ...q, source: s.id }))}
              >
                {s.label}
              </button>
            ))}
          </div>
          <span style={{ color: 'var(--border-gold)' }}>|</span>
          <div class="chip-row">
            {ILVL_BRACKETS.map((b) => (
              <button
                key={b.id}
                type="button"
                class={`chip ${query.ilvl_bracket === b.id ? 'active' : ''}`}
                onClick={() => setQuery((q) => ({ ...q, ilvl_bracket: b.id }))}
              >
                {b.label}
              </button>
            ))}
          </div>
        </div>

        {/* Axis 3: POE Elemental & Mechanic Tags with live dynamic counts */}
        <div class="chip-row">
          {(resp?.tag_facets || []).map((tf) => {
            const on = query.tags.includes(tf.tag);
            return (
              <button
                key={tf.tag}
                type="button"
                class={`chip ${poeTagClass(tf.tag)} ${on ? 'active' : ''}`}
                onClick={() => toggleTag(tf.tag)}
              >
                <span>{TAG_CN[tf.tag] || tf.tag}</span>
                <span class="tabular" style={{ opacity: 0.7 }}>{tf.family_count}</span>
              </button>
            );
          })}
        </div>
      </section>

      {/* Split Results: Left Family List + Right Full T-Tier Ladder */}
      <div style={{ display: 'grid', gridTemplateColumns: '1.15fr 1fr', gap: 16, alignItems: 'start' }}>
        <section class="panel" style={{ padding: 14 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5, color: 'var(--text-2)' }}>
            <span>
              {loading
                ? '正在检索 PoE2 1.0 离线词缀库...'
                : `命中 ${resp?.total_matching_families ?? 0} 个词缀家族 · ${resp?.total_matching_tiers ?? 0} 条词缀`}
            </span>
            <span class="tabular">词缀池总权重 {(resp?.pool_total_weight ?? 0).toLocaleString()}</span>
          </div>
          <div style={{ maxHeight: 420, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {(resp?.families || []).slice(0, visibleLimit).map((fam) => {
              const active = selectedFamily === fam;
              const tint = familyTint(fam);
              const topColor = tierColor(fam.tiers[0]?.tier_rank) ?? tint.color;
              return (
                <button
                  key={familyKey(fam)}
                  type="button"
                  class={`choice-tile ${active ? 'selected' : ''}`}
                  style={{ padding: '10px 12px' }}
                  onClick={() => setSelectedFamily(fam)}
                >
                  <div class="choice-title">
                    <span style={{ color: topColor }}>{fam.top_tier_text}</span>
                    <span class="tabular" style={{ fontSize: 12, color: 'var(--gold)' }}>
                      {fam.weight_share_pct.toFixed(2)}%
                    </span>
                  </div>
                  <div class="choice-desc" style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <span>
                      {formatCategoryCn(fam.category)} · <span style={{ color: tint.color }}>{tint.label}</span> · {tierSummary(fam.tiers)}
                    </span>
                    <span class="tabular">物等 {fam.min_ilvl}–{fam.max_ilvl}</span>
                  </div>
                </button>
              );
            })}
            {(resp?.families?.length || 0) > visibleLimit && (
              <button
                type="button"
                class="btn btn-sm"
                style={{ alignSelf: 'center', marginTop: 4 }}
                onClick={() => setVisibleLimit((n) => n + 150)}
              >
                加载更多（剩余 {(resp?.families?.length || 0) - visibleLimit} 个词缀家族）
              </button>
            )}
          </div>
        </section>

        <section class="panel panel-gold">
          {selectedFamily ? (
            <>
              <div class="panel-head">
                <div>
                  <h3 class="panel-title" style={{ color: tierColor(selectedFamily.tiers[0]?.tier_rank) ?? selectedTint?.color }}>{selectedFamily.top_tier_text}</h3>
                  <p class="panel-sub" title={`词缀族编号：${selectedFamily.mod_family}`}>
                    {formatCategoryCn(selectedFamily.category)} · <span style={{ color: selectedTint?.color }}>{selectedTint?.label}</span> · {tierSummary(selectedFamily.tiers)} · 总权重 {selectedFamily.total_weight.toLocaleString()}
                  </p>
                </div>
              </div>

              <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
                <button
                  type="button"
                  class="btn btn-primary btn-sm"
                  onClick={() => handleExportMarket(selectedFamily)}
                >
                  去市集搜此词缀
                </button>
                <input
                  type="color"
                  value={exportColor}
                  style={{ width: 28, height: 26, border: 0, background: 'transparent', cursor: 'pointer' }}
                  onInput={(e) => setExportColor((e.target as HTMLInputElement).value)}
                />
                <button
                  type="button"
                  class="btn btn-cyan btn-sm"
                  onClick={() => handleExportColor(selectedFamily)}
                >
                  加入高价值词缀
                </button>
              </div>

              <table class="data-table">
                <thead>
                  <tr>
                    <th>阶级</th>
                    <th>词缀名</th>
                    <th>物等</th>
                    <th>数值区间</th>
                    <th>权重 / 占比</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedFamily.tiers.map((row, index) => {
                    const rankColor = tierColor(row.tier_rank);
                    const color = rankColor ?? selectedTint?.color;
                    return (
                      <tr key={`${row.tier_rank}_${row.level}_${index}`}>
                        <td class="tabular" style={{ fontWeight: 700, color }}>
                          {rankColor ? `T${row.tier_rank}` : '—'}
                        </td>
                        <td style={{ color }}>{row.name}</td>
                        <td class="tabular">{row.level}</td>
                        <td style={{ color }}>{row.text}</td>
                        <td class="tabular" style={{ color: 'var(--cyan)' }}>
                          {row.weight} ({row.weight_share_pct.toFixed(2)}%)
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </>
          ) : (
            <div class="notice">在左侧选择词缀家族，查看对应的阶级、数值区间和权重。</div>
          )}
        </section>
      </div>
    </div>
  );
}
