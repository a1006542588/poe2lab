import { useEffect, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { IconClose, IconCopy, IconSearch } from '../components/Icons';
import type { TradeSearchResult } from '../types/ipc';

type StatOp = 'and' | 'not' | 'if' | 'count' | 'weight' | 'weight2';

interface StatFilterRow {
  id: string;
  text: string;
  min?: string;
  max?: string;
  weight?: string;
}

interface StatGroupDraft {
  id: number;
  type: StatOp;
  min?: string;
  filters: StatFilterRow[];
}

const STAT_OPS: Array<{ value: StatOp; label: string }> = [
  { value: 'and', label: 'AND 全部满足' },
  { value: 'not', label: 'NOT 排除词缀' },
  { value: 'if', label: 'IF 条件触发' },
  { value: 'count', label: 'COUNT 至少满足 N 条' },
  { value: 'weight', label: 'WEIGHT 加权总和' },
  { value: 'weight2', label: 'WEIGHT2 双重加权' },
];

let grpSeq = 1;

export function MarketOverlay() {
  const [itemQuery, setItemQuery] = useState('');
  const [itemSuggestions, setItemSuggestions] = useState<any[]>([]);
  const [selectedItem, setSelectedItem] = useState<{ name: string; type: string } | null>(null);
  const [category, setCategory] = useState('');
  const [rarity, setRarity] = useState('');
  const [minIlvl, setMinIlvl] = useState('');
  const [statQuery, setStatQuery] = useState('');
  const [statSuggestions, setStatSuggestions] = useState<any[]>([]);
  const [groups, setGroups] = useState<StatGroupDraft[]>([{ id: grpSeq++, type: 'and', filters: [] }]);
  const [activeGroupId, setActiveGroupId] = useState(1);
  const [result, setResult] = useState<TradeSearchResult | null>(null);
  const [searching, setSearching] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') api.hideOverlayWindow('market_overlay');
    };
    window.addEventListener('keydown', onKey);
    const unsubPromise = listenEvent<any>('market-prefill', (ev) => {
      if (ev?.stat_text) {
        setStatQuery(String(ev.stat_text));
      }
      if (ev?.min_ilvl && Number(ev.min_ilvl) > 1) {
        setMinIlvl(String(ev.min_ilvl));
      }
    });
    return () => {
      window.removeEventListener('keydown', onKey);
      unsubPromise.then((u) => u());
    };
  }, []);

  useEffect(() => {
    const q = itemQuery.trim();
    if (!q) {
      setItemSuggestions([]);
      return;
    }
    let cancelled = false;
    const t = window.setTimeout(() => {
      api
        .marketSuggestItems(q, 10)
        .then((res) => !cancelled && setItemSuggestions(res))
        .catch(() => {});
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(t);
    };
  }, [itemQuery]);

  useEffect(() => {
    const q = statQuery.trim();
    if (!q) {
      setStatSuggestions([]);
      return;
    }
    let cancelled = false;
    const t = window.setTimeout(() => {
      api
        .marketSuggestStats(q, 12)
        .then((res) => !cancelled && setStatSuggestions(res))
        .catch(() => {});
    }, 120);
    return () => {
      cancelled = true;
      window.clearTimeout(t);
    };
  }, [statQuery]);

  function addStatToActiveGroup(st: any) {
    setGroups((prev) =>
      prev.map((g) =>
        g.id === activeGroupId
          ? {
              ...g,
              filters: [
                ...g.filters,
                { id: st.id, text: st.cn || st.text || st.en, min: '', max: '', weight: '1' },
              ],
            }
          : g,
      ),
    );
    setStatQuery('');
    setStatSuggestions([]);
  }

  async function runSearch() {
    setSearching(true);
    try {
      const payload = {
        name: selectedItem?.name || undefined,
        type: selectedItem?.type || (!selectedItem && itemQuery.trim() ? itemQuery.trim() : undefined),
        category: category || undefined,
        rarity: rarity || undefined,
        ilvl_min: minIlvl ? Number(minIlvl) : undefined,
        stat_groups: groups
          .filter((g) => g.filters.length > 0)
          .map((g) => ({
            type: g.type,
            min: g.min ? Number(g.min) : undefined,
            filters: g.filters.map((f) => ({
              id: f.id,
              min: f.min ? Number(f.min) : undefined,
              max: f.max ? Number(f.max) : undefined,
              weight: g.type === 'weight' || g.type === 'weight2' ? Number(f.weight || 1) : undefined,
            })),
          })),
      };
      const res = await api.executeMarketSearch(payload);
      setResult(res);
    } finally {
      setSearching(false);
    }
  }

  return (
    <div class="overlay-surface" style={{ borderRadius: 0, border: 0 }}>
      <div class="overlay-header" data-tauri-drag-region>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <strong style={{ color: 'var(--gold)', fontSize: 14 }}>PoE2 Lab · 游戏内中文市集 (Alt+S)</strong>
          <span style={{ fontSize: 12, color: 'var(--text-2)' }}>离线 4,381 物品 + 9,538 词缀联想 · 全 6 运算符直连官方市集</span>
        </div>
        <button type="button" class="win-ctrl-btn" onClick={() => api.hideOverlayWindow('market_overlay')}>
          <IconClose size={15} />
        </button>
      </div>

      <div class="overlay-body" style={{ display: 'grid', gridTemplateColumns: '380px 1fr', gap: 14 }}>
        {/* Left Query Builder */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, overflowY: 'auto', paddingRight: 4 }}>
          <div class="field" style={{ position: 'relative' }}>
            <label class="field-label">物品名 / 底材联想（支持中文直搜）</label>
            <input
              class="input"
              placeholder="输入 猎首 / 双弦弓 / 消减预兆..."
              value={itemQuery}
              onInput={(e) => {
                setSelectedItem(null);
                setItemQuery((e.target as HTMLInputElement).value);
              }}
            />
            {itemSuggestions.length > 0 && (
              <div
                style={{
                  background: 'var(--bg-panel-2)',
                  border: '1px solid var(--border-gold)',
                  borderRadius: 8,
                  padding: 4,
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 2,
                }}
              >
                {itemSuggestions.map((it, idx) => {
                  const displayCn = it.cn || it.name_cn || it.type || it.name || '';
                  const displayEn = it.en || it.type || it.name || '';
                  return (
                    <button
                      key={idx}
                      type="button"
                      class="btn btn-ghost btn-sm"
                      style={{ justifyContent: 'space-between' }}
                      onClick={() => {
                        setSelectedItem({ name: it.name || '', type: it.type || it.name || '' });
                        setItemQuery(displayCn);
                        setItemSuggestions([]);
                      }}
                    >
                      <span>{displayCn}</span>
                      <span style={{ color: 'var(--text-3)' }}>{displayEn}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div class="grid-3" style={{ gap: 6 }}>
            <select class="select" value={category} onChange={(e) => setCategory((e.target as HTMLSelectElement).value)}>
              <option value="">全分类</option>
              <option value="weapon.bow">弓类</option>
              <option value="weapon.wand">法杖</option>
              <option value="armour.boots">鞋子</option>
              <option value="armour.chest">胸甲</option>
              <option value="accessory.ring">戒指</option>
              <option value="accessory.amulet">项链</option>
              <option value="map.waystone">引路石</option>
              <option value="map.tablet">碑牌</option>
            </select>
            <select class="select" value={rarity} onChange={(e) => setRarity((e.target as HTMLSelectElement).value)}>
              <option value="">全稀有度</option>
              <option value="unique">传奇</option>
              <option value="rare">稀有</option>
              <option value="magic">魔法</option>
            </select>
            <input
              class="input mono"
              placeholder="最低物等"
              value={minIlvl}
              onInput={(e) => setMinIlvl((e.target as HTMLInputElement).value)}
            />
          </div>

          {/* Stat Autocomplete */}
          <div class="field">
            <label class="field-label">添加中文词缀筛选（6 运算符支持）</label>
            <input
              class="input"
              placeholder="搜词缀，如 移速 / 最大生命 / 投射物 / 精魂..."
              value={statQuery}
              onInput={(e) => setStatQuery((e.target as HTMLInputElement).value)}
            />
            {statSuggestions.length > 0 && (
              <div
                style={{
                  background: 'var(--bg-panel-2)',
                  border: '1px solid var(--border-gold)',
                  borderRadius: 8,
                  padding: 4,
                  maxHeight: 160,
                  overflowY: 'auto',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 2,
                }}
              >
                {statSuggestions.map((st) => (
                  <button
                    key={st.id}
                    type="button"
                    class="btn btn-ghost btn-sm"
                    style={{ justifyContent: 'flex-start', textAlign: 'left' }}
                    onClick={() => addStatToActiveGroup(st)}
                  >
                    {st.cn || st.text || st.en}
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* 6-Operator Stat Groups */}
          {groups.map((g) => (
            <div
              key={g.id}
              class="panel"
              style={{
                padding: 10,
                gap: 8,
                borderColor: activeGroupId === g.id ? 'var(--gold)' : 'var(--border-subtle)',
              }}
              onClick={() => setActiveGroupId(g.id)}
            >
              <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
                <select
                  class="select"
                  style={{ flex: 1, padding: '4px 6px', fontSize: 12 }}
                  value={g.type}
                  onChange={(e) =>
                    setGroups((prev) =>
                      prev.map((x) => (x.id === g.id ? { ...x, type: (e.target as HTMLSelectElement).value as StatOp } : x)),
                    )
                  }
                >
                  {STAT_OPS.map((op) => (
                    <option key={op.value} value={op.value}>{op.label}</option>
                  ))}
                </select>
                {(g.type === 'count' || g.type === 'weight' || g.type === 'weight2') && (
                  <input
                    class="input mono"
                    style={{ width: 64, padding: '4px 6px', fontSize: 12 }}
                    placeholder="下限"
                    value={g.min || ''}
                    onInput={(e) =>
                      setGroups((prev) =>
                        prev.map((x) => (x.id === g.id ? { ...x, min: (e.target as HTMLInputElement).value } : x)),
                      )
                    }
                  />
                )}
              </div>

              {g.filters.length === 0 ? (
                <div style={{ fontSize: 11.5, color: 'var(--text-3)' }}>在上方搜索并点选词缀加入此条件组</div>
              ) : (
                g.filters.map((f, idx) => (
                  <div key={`${f.id}_${idx}`} style={{ display: 'flex', gap: 4, alignItems: 'center', fontSize: 12 }}>
                    <span style={{ flex: 1 }}>{f.text}</span>
                    <input
                      class="input mono"
                      style={{ width: 48, padding: '3px 5px', fontSize: 11.5 }}
                      placeholder="min"
                      value={f.min || ''}
                      onInput={(e) =>
                        setGroups((prev) =>
                          prev.map((x) =>
                            x.id === g.id
                              ? { ...x, filters: x.filters.map((ff, i2) => (i2 === idx ? { ...ff, min: (e.target as HTMLInputElement).value } : ff)) }
                              : x,
                          ),
                        )
                      }
                    />
                    {(g.type === 'weight' || g.type === 'weight2') && (
                      <input
                        class="input mono"
                        style={{ width: 44, padding: '3px 5px', fontSize: 11.5 }}
                        placeholder="权重"
                        value={f.weight || '1'}
                        onInput={(e) =>
                          setGroups((prev) =>
                            prev.map((x) =>
                              x.id === g.id
                                ? { ...x, filters: x.filters.map((ff, i2) => (i2 === idx ? { ...ff, weight: (e.target as HTMLInputElement).value } : ff)) }
                                : x,
                            ),
                          )
                        }
                      />
                    )}
                    <button
                      type="button"
                      class="win-ctrl-btn"
                      onClick={() =>
                        setGroups((prev) =>
                          prev.map((x) =>
                            x.id === g.id ? { ...x, filters: x.filters.filter((_, i2) => i2 !== idx) } : x,
                          ),
                        )
                      }
                    >
                      <IconClose size={11} />
                    </button>
                  </div>
                ))
              )}
            </div>
          ))}

          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              class="btn btn-sm"
              onClick={() => {
                const nextId = grpSeq++;
                setGroups((prev) => [...prev, { id: nextId, type: 'count', filters: [] }]);
                setActiveGroupId(nextId);
              }}
            >
              + 新增运算符条件组
            </button>
            <button type="button" class="btn btn-primary" style={{ flex: 1 }} onClick={runSearch} disabled={searching}>
              <IconSearch size={14} /> {searching ? '检索官方市集中...' : '立即搜索市集'}
            </button>
          </div>
        </div>

        {/* Right Result Cards */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, overflowY: 'auto' }}>
          {result?.error && <div class="notice notice-danger">{result.error}</div>}
          {!result ? (
            <div class="notice">
              在左侧选择物品或添加中文词缀条件，点击「立即搜索市集」即可实时展示官方在售装备卡，支持一键复制密语或直购。
            </div>
          ) : (
            <>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12.5, color: 'var(--text-2)' }}>
                <span>
                  共匹配 <strong class="tabular" style={{ color: 'var(--gold)' }}>{result.total ?? 0}</strong> 件在售物品
                  {result.via_relay ? '（通过云端应急中转）' : ''}
                </span>
                {result.portal_url && (
                  <button
                    type="button"
                    class="btn btn-sm"
                    onClick={() => api.openExternalUrl(result.portal_url!)}
                  >
                    在浏览器打开官方页
                  </button>
                )}
              </div>

              <div class="grid-2" style={{ gap: 10 }}>
                {(result.listings || []).map((row) => (
                  <div
                    key={row.id}
                    class="panel"
                    style={{
                      padding: 12,
                      gap: 8,
                      borderColor: row.suspect ? 'rgba(248,113,113,0.4)' : 'var(--border-subtle)',
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', gap: 8 }}>
                      <strong style={{ fontSize: 13.5, color: 'var(--gold-bright)' }}>
                        {row.item_name_cn || row.item_name_en || row.item_type_cn}
                      </strong>
                      <strong class="tabular" style={{ fontSize: 14, color: row.suspect ? 'var(--crimson)' : 'var(--emerald)' }}>
                        {row.price_amount} {row.price_currency}
                      </strong>
                    </div>
                    <div style={{ fontSize: 12, color: 'var(--text-2)' }}>
                      {row.item_type_cn || row.item_type_en} · 卖家 {row.account} · {row.indexed}
                      {row.is_instant && <span style={{ color: 'var(--emerald)', marginLeft: 6 }}>瞬买</span>}
                    </div>
                    <div style={{ display: 'flex', gap: 6, marginTop: 'auto' }}>
                      <button
                        type="button"
                        class="btn btn-sm btn-primary"
                        style={{ flex: 1 }}
                        onClick={() => {
                          navigator.clipboard?.writeText(row.whisper);
                          setCopiedId(row.id);
                          setTimeout(() => setCopiedId(null), 1600);
                        }}
                      >
                        <IconCopy size={12} /> {copiedId === row.id ? '已复制密语！' : '一键复制密语'}
                      </button>
                      <button
                        type="button"
                        class="btn btn-sm"
                        onClick={() => api.sendGameCommand(row.whisper)}
                      >
                        发进游戏
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
