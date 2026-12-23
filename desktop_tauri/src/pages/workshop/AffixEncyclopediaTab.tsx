import { useEffect, useState } from 'preact/hooks';
import { api } from '../../api/tauri';
import { useAppStore } from '../../state/appStore';
import type { AffixFamilySummary, AffixQuery, AffixQueryResponse } from '../../types/ipc';

const ATTR_VARIANTS: Array<{ id: AffixQuery['attribute_variant']; label: string }> = [
  { id: 'all', label: '全部基底' },
  { id: 'str', label: '力量 STR' },
  { id: 'dex', label: '敏捷 DEX' },
  { id: 'int', label: '智慧 INT' },
  { id: 'str_dex', label: '力敏 STR/DEX' },
  { id: 'str_int', label: '力智 STR/INT' },
  { id: 'dex_int', label: '敏智 DEX/INT' },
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

const TAG_CN: Record<string, string> = {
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
        if (res.families.length > 0) {
          setSelectedFamily((prev) =>
            prev && res.families.some((f) => f.family_id === prev.family_id) ? prev : res.families[0],
          );
        } else {
          setSelectedFamily(null);
        }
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
    const res = await api.affixExportColor(fam.family_id, exportColor);
    pushToast(res?.message || `已将词缀「${fam.mod_family}」加入自定义词缀染色清单 (${exportColor})！`, 'ok');
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      {/* 5-Axis Horizontal Chip Filters */}
      <section class="panel" style={{ gap: 10 }}>
        <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
          <input
            class="input"
            style={{ flex: 1, minWidth: 220 }}
            placeholder="搜索 PoE2 1.0 词缀文本或家族名（如 移动速度 / 投射物 / 最大生命 / 精魂）..."
            value={searchDraft}
            onInput={(e) => setSearchDraft((e.target as HTMLInputElement).value)}
          />
          <select
            class="select"
            style={{ width: 148 }}
            value={query.affix_type || ''}
            onChange={(e) =>
              setQuery((q) => ({ ...q, affix_type: (e.target as HTMLSelectElement).value || null }))
            }
          >
            <option value="">前缀 + 后缀</option>
            <option value="prefix">仅前缀 (Prefix)</option>
            <option value="suffix">仅后缀 (Suffix)</option>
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
            <option value="tier_count_desc">按 T 阶数量降序</option>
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
              {cat}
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
                : `命中 ${resp?.total_matching_families ?? 0} 个词缀家族 · ${resp?.total_matching_tiers ?? 0} 个阶级`}
            </span>
            <span class="tabular">词缀池总权重 {(resp?.pool_total_weight ?? 0).toLocaleString()}</span>
          </div>
          <div style={{ maxHeight: 420, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 6 }}>
            {(resp?.families || []).slice(0, visibleLimit).map((fam) => {
              const active = selectedFamily?.family_id === fam.family_id;
              return (
                <button
                  key={fam.family_id}
                  type="button"
                  class={`choice-tile ${active ? 'selected' : ''}`}
                  style={{ padding: '10px 12px' }}
                  onClick={() => setSelectedFamily(fam)}
                >
                  <div class="choice-title">
                    <span>{fam.top_tier_text}</span>
                    <span class="tabular" style={{ fontSize: 12, color: 'var(--gold)' }}>
                      {fam.weight_share_pct.toFixed(2)}%
                    </span>
                  </div>
                  <div class="choice-desc" style={{ display: 'flex', justifyContent: 'space-between', gap: 8 }}>
                    <span>
                      {fam.category} · {fam.affix_type === 'prefix' ? '前缀' : '后缀'} · T1–T{fam.tier_count}
                    </span>
                    <span class="tabular">iLvl {fam.min_ilvl}–{fam.max_ilvl}</span>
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
                  <h3 class="panel-title">{selectedFamily.top_tier_text}</h3>
                  <p class="panel-sub">
                    {selectedFamily.category} · {selectedFamily.affix_type === 'prefix' ? '前缀' : '后缀'} · 家族{' '}
                    <code class="mono">{selectedFamily.mod_family}</code>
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
                  加入词缀染色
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
                  {selectedFamily.tiers.map((row) => (
                    <tr key={`${row.tier_rank}_${row.level}`}>
                      <td class="tabular" style={{ fontWeight: 700, color: row.tier_rank === 1 ? 'var(--gold)' : 'var(--text-1)' }}>
                        T{row.tier_rank}
                      </td>
                      <td>{row.name}</td>
                      <td class="tabular">{row.level}</td>
                      <td>{row.text}</td>
                      <td class="tabular" style={{ color: 'var(--cyan)' }}>
                        {row.weight} ({row.weight_share_pct.toFixed(2)}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <div class="notice">在左侧选择任一词缀家族查看完整 T1–Tn 阶级阶梯表与出货权重。</div>
          )}
        </section>
      </div>
    </div>
  );
}
