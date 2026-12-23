import { useEffect, useState } from 'preact/hooks';
import { api, isTauriRuntime, listenEvent } from '../api/tauri';
import { IconClose, IconCopy, IconSearch } from '../components/Icons';
import type { ParsedClipboardItem, TradeListingRow, TradeSearchResult } from '../types/ipc';

const GRADE_ORDER: Record<string, number> = { S: 0, A: 1, B: 2, C: 3 };
const GRADE_COLOR: Record<string, string> = {
  S: '#f4d392',
  A: '#38bdf8',
  B: '#a5aec0',
  C: '#6e778b',
};

export function PricePopupOverlay() {
  const [parsed, setParsed] = useState<ParsedClipboardItem | null>(null);
  const [selectedModIdx, setSelectedModIdx] = useState<Record<number, boolean>>({});
  const [minValues, setMinValues] = useState<Record<number, string>>({});
  const [result, setResult] = useState<TradeSearchResult | null>(null);
  const [searching, setSearching] = useState(false);
  const [hoveredSeller, setHoveredSeller] = useState<TradeListingRow | null>(null);
  const [hoveredAffinityIdx, setHoveredAffinityIdx] = useState<number | null>(null);

  async function runParseAndCheck(rawText: string) {
    const item = await api.parseClipboardItem(rawText);
    setParsed(item);
    const defaultSel: Record<number, boolean> = {};
    const defaultMins: Record<number, string> = {};
    item.explicits.forEach((m, idx) => {
      const pick = m.value_grade === 'S' || m.value_grade === 'A';
      defaultSel[idx] = pick;
      if (m.roll_val !== null && m.roll_val !== undefined) {
        defaultMins[idx] = String(Math.floor(m.roll_val * 0.85));
      }
    });
    setSelectedModIdx(defaultSel);
    setMinValues(defaultMins);
    await executeSearch(item, defaultSel, defaultMins);
  }

  async function executeSearch(
    item: ParsedClipboardItem,
    sel: Record<number, boolean>,
    mins: Record<number, string>,
  ) {
    setSearching(true);
    try {
      const filters = item.explicits
        .map((m, i) => ({ m, i }))
        .filter(({ m, i }) => sel[i] && m.stat_id)
        .map(({ m, i }) => ({
          id: m.stat_id,
          min: mins[i] ? Number(mins[i]) : undefined,
        }));
      const res = await api.executeMarketSearch({
        category: item.trade2_category || undefined,
        type: item.base_type || undefined,
        name: item.rarity === '传奇' ? item.name : undefined,
        ilvl_min: item.ilvl >= 80 ? item.ilvl : undefined,
        stat_groups: filters.length ? [{ type: 'and', filters }] : [],
      });
      setResult(res);
    } finally {
      setSearching(false);
    }
  }

  useEffect(() => {
    if (isTauriRuntime()) {
      api
        .getLastPriceCheck()
        .then((last) => {
          if (last?.raw_text) runParseAndCheck(last.raw_text);
        })
        .catch(() => {});
    } else {
      runParseAndCheck('Item Class: Bows\nRarity: Rare\n暴风尖刺\n双弦弓');
    }

    const unsubPromise = listenEvent<{ raw_text: string }>('price-check-request', (ev) => {
      if (ev?.raw_text) runParseAndCheck(ev.raw_text);
    });
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') api.hideOverlayWindow('price_popup');
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      unsubPromise.then((u) => u());
    };
  }, []);

  const sortedMods = (parsed?.explicits || [])
    .map((m, idx) => ({ m, idx }))
    .sort((a, b) => (GRADE_ORDER[a.m.value_grade] ?? 9) - (GRADE_ORDER[b.m.value_grade] ?? 9));

  const maxHist = Math.max(1, ...(result?.summary?.histogram || []).map((h) => h.count));

  return (
    <div class="overlay-surface">
      <div class="overlay-header" data-tauri-drag-region>
        <div style={{ minWidth: 0 }}>
          <div style={{ fontWeight: 700, color: 'var(--gold-bright)', fontSize: 14, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {parsed?.name || parsed?.base_type || '悬停物品按 Ctrl+D 极速查价'}
          </div>
          {parsed && (
            <div style={{ fontSize: 11.5, color: 'var(--text-2)' }}>
              {parsed.base_type} · {parsed.rarity} · iLvl {parsed.ilvl}
              {parsed.local_stats.total_dps > 0 && ` · 总DPS ${Math.round(parsed.local_stats.total_dps)} (物 ${Math.round(parsed.local_stats.pdps)})`}
              {parsed.waystone_tier > 0 && ` · T${parsed.waystone_tier} 稀有度+${parsed.waystone_stats.iir}% 怪群+${parsed.waystone_stats.packsize}%`}
            </div>
          )}
        </div>
        <button type="button" class="win-ctrl-btn" onClick={() => api.hideOverlayWindow('price_popup')}>
          <IconClose size={14} />
        </button>
      </div>

      <div class="overlay-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {/* 97 Pale Sovereign Affinity Card */}
        {parsed && parsed.affinities.length > 0 && (
          <div class="notice notice-cyan">
            <div style={{ fontWeight: 700, marginBottom: 4 }}>苍白君王亲和识别（97 亲和离线库）</div>
            <div class="chip-row">
              {parsed.affinities.map((aff, i) => (
                <span
                  key={aff.stat_id}
                  class="chip active"
                  onMouseEnter={() => setHoveredAffinityIdx(i)}
                  onMouseLeave={() => setHoveredAffinityIdx(null)}
                >
                  [{aff.tier}] {aff.cn} · {aff.tag}
                </span>
              ))}
            </div>
            {hoveredAffinityIdx !== null && parsed.affinities[hoveredAffinityIdx] && (
              <div style={{ marginTop: 6, fontSize: 11.5 }}>
                阶梯效果：{parsed.affinities[hoveredAffinityIdx].steps.join(' → ')}
              </div>
            )}
          </div>
        )}

        {/* EE2 Filter Chips & T-Tier Grouped Mods */}
        {parsed && sortedMods.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12, color: 'var(--text-2)' }}>
              <span>词缀筛选（按 S/A/B/C 价值分层排序）</span>
              <button
                type="button"
                class="btn btn-sm btn-primary"
                disabled={searching}
                onClick={() => executeSearch(parsed, selectedModIdx, minValues)}
              >
                <IconSearch size={12} /> {searching ? '查询中...' : '按已选条件重查'}
              </button>
            </div>
            {sortedMods.map(({ m, idx }) => (
              <div
                key={idx}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 6,
                  padding: '5px 8px',
                  borderRadius: 6,
                  background: selectedModIdx[idx] ? 'rgba(230,184,106,0.1)' : 'var(--bg-input)',
                  border: `1px solid ${selectedModIdx[idx] ? 'var(--border-gold)' : 'var(--border-subtle)'}`,
                  fontSize: 12,
                }}
              >
                <input
                  type="checkbox"
                  checked={Boolean(selectedModIdx[idx])}
                  onChange={(e) =>
                    setSelectedModIdx((p) => ({ ...p, [idx]: (e.target as HTMLInputElement).checked }))
                  }
                />
                <span class="mono" style={{ fontWeight: 700, color: GRADE_COLOR[m.value_grade] || '#a5aec0', width: 18 }}>
                  {m.value_grade}
                </span>
                <span style={{ flex: 1 }}>{m.clean}</span>
                {m.tier && <span class="mono" style={{ fontSize: 11, color: 'var(--text-3)' }}>T{m.tier}</span>}
                <input
                  class="input mono"
                  style={{ width: 54, padding: '2px 5px', fontSize: 11.5 }}
                  placeholder="下限"
                  value={minValues[idx] || ''}
                  onInput={(e) => setMinValues((p) => ({ ...p, [idx]: (e.target as HTMLInputElement).value }))}
                />
              </div>
            ))}
          </div>
        )}

        {/* 5-Bar Denoised Price Histogram + Recommended Prices */}
        {result?.summary && (
          <div class="panel" style={{ padding: 11, gap: 8 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
              <span style={{ fontWeight: 700, color: 'var(--gold)' }}>
                去噪 5 档价格分布（样本 {result.summary.clean_count} · 剔除压价 {result.summary.suspect_count}）
              </span>
              <span class="tabular" style={{ color: 'var(--text-3)' }}>总挂单 {result.total ?? 0}</span>
            </div>

            <div class="histogram-bars">
              {result.summary.histogram.map((b) => (
                <div key={b.label} class="histogram-col">
                  <span class="tabular" style={{ fontSize: 10.5, color: 'var(--text-3)' }}>{b.count}</span>
                  <div class="histogram-bar" style={{ height: `${Math.max(8, (b.count / maxHist) * 44)}px` }} />
                  <span class="tabular" style={{ fontSize: 10.5, color: 'var(--text-2)' }}>{b.label}</span>
                </div>
              ))}
            </div>

            <div class="grid-3" style={{ gap: 6, textAlign: 'center', fontSize: 12 }}>
              <div style={{ padding: 6, borderRadius: 6, background: 'var(--bg-input)' }}>
                <div style={{ color: 'var(--text-3)', fontSize: 11 }}>极速秒出</div>
                <strong class="tabular" style={{ color: 'var(--emerald)' }}>{result.summary.sell_fast || '--'}</strong>
              </div>
              <div style={{ padding: 6, borderRadius: 6, background: 'var(--bg-input)', border: '1px solid var(--border-gold)' }}>
                <div style={{ color: 'var(--text-3)', fontSize: 11 }}>公允中位价</div>
                <strong class="tabular" style={{ color: 'var(--gold-bright)' }}>{result.summary.sell_normal || '--'}</strong>
              </div>
              <div style={{ padding: 6, borderRadius: 6, background: 'var(--bg-input)' }}>
                <div style={{ color: 'var(--text-3)', fontSize: 11 }}>耐心高挂</div>
                <strong class="tabular" style={{ color: 'var(--cyan)' }}>{result.summary.sell_patient || '--'}</strong>
              </div>
            </div>
          </div>
        )}

        {/* Seller Listings + Hover Comparison Card */}
        {result?.listings && result.listings.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <table class="data-table" style={{ fontSize: 12 }}>
              <thead>
                <tr>
                  <th>标价</th>
                  <th>卖家 / 方式</th>
                  <th>上架</th>
                  <th style={{ textAlign: 'right' }}>密语</th>
                </tr>
              </thead>
              <tbody>
                {result.listings.map((row) => (
                  <tr
                    key={row.id}
                    onMouseEnter={() => setHoveredSeller(row)}
                    onMouseLeave={() => setHoveredSeller(null)}
                    style={{ opacity: row.suspect ? 0.55 : 1 }}
                  >
                    <td class="tabular" style={{ fontWeight: 700, color: row.suspect ? 'var(--crimson)' : 'var(--gold)' }}>
                      {row.price_amount} {row.price_currency}
                    </td>
                    <td>
                      <div>{row.account}</div>
                      <div style={{ fontSize: 10.5, color: row.suspect ? 'var(--crimson)' : row.is_instant ? 'var(--emerald)' : 'var(--text-3)' }}>
                        {row.suspect ? row.suspect_reason : row.is_instant ? '瞬买直购' : '普通私聊'}
                      </div>
                    </td>
                    <td style={{ color: 'var(--text-3)' }}>{row.indexed}</td>
                    <td style={{ textAlign: 'right' }}>
                      <button
                        type="button"
                        class="btn btn-sm"
                        onClick={() => navigator.clipboard?.writeText(row.whisper)}
                        title="复制购买密语"
                      >
                        <IconCopy size={11} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>

            {hoveredSeller && (
              <div class="notice notice-cyan" style={{ fontSize: 11.5 }}>
                <strong>悬停对比：</strong>
                {hoveredSeller.item_name_cn || hoveredSeller.item_name_en} ({hoveredSeller.item_type_cn || hoveredSeller.item_type_en}) · 折合{' '}
                <strong class="tabular">{hoveredSeller.divine_eq} D / {hoveredSeller.exalted_eq} E</strong>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
