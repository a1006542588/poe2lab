import { useEffect, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { formatShortPrice } from '../components/UiKit';
import { IconClose, IconRefresh } from '../components/Icons';
import type { AppConfig, MarketUpdatedPayload, Realm } from '../types/ipc';

export function WatchlistOverlay() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [market, setMarket] = useState<MarketUpdatedPayload | null>(null);
  const [groupId, setGroupId] = useState('currency');
  const [search, setSearch] = useState('');
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editVal, setEditVal] = useState('');
  const [editUnit, setEditUnit] = useState<'D' | 'C' | 'E'>('D');

  useEffect(() => {
    api.getConfig().then((c) => {
      setConfig(c);
      if (c?.live_price_watchlist?.groups?.[0]?.id) setGroupId(c.live_price_watchlist.groups[0].id);
    });
    api.getMarketSnapshot().then(setMarket);

    const unsubs: Array<() => void> = [];
    listenEvent<AppConfig>('config-updated', setConfig).then((u) => unsubs.push(u));
    listenEvent<MarketUpdatedPayload>('market-updated', setMarket).then((u) => unsubs.push(u));

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') api.hideOverlayWindow('watchlist_overlay');
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      unsubs.forEach((u) => u());
    };
  }, []);

  const groups = config?.live_price_watchlist?.groups || [];
  const activeGroup = groups.find((g) => g.id === groupId) || groups[0];
  const allItems = market?.items || [];
  const realm: Realm = market?.realm === 'cn' ? 'cn' : 'global';

  const searchHits = search.trim()
    ? allItems
        .filter(
          (i) =>
            i.name_cn.includes(search.trim()) ||
            i.name_en.toLowerCase().includes(search.trim().toLowerCase()),
        )
        .slice(0, 6)
    : [];

  async function addItem(nameEn: string) {
    if (!config || !activeGroup) return;
    const nextGroups = groups.map((g) =>
      g.id === activeGroup.id && !g.items.includes(nameEn) ? { ...g, items: [...g.items, nameEn] } : g,
    );
    await api.updateConfig({
      live_price_watchlist: { ...config.live_price_watchlist, groups: nextGroups },
    });
    setSearch('');
  }

  async function saveInlinePrice(nameEn: string, nameCn: string, category: string) {
    const num = Number(editVal);
    if (!Number.isFinite(num) || num < 0) return;
    await api.updateCustomPrice(realm, nameEn, {
      value: num,
      unit: editUnit,
      name_cn: nameCn,
      name_en: nameEn,
      category,
      custom: true,
      updated_at: Math.floor(Date.now() / 1000),
    });
    setEditingKey(null);
  }

  return (
    <div class="overlay-surface">
      <div class="overlay-header" data-tauri-drag-region>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <strong style={{ color: 'var(--gold)', fontSize: 13.5 }}>多物品实时行情看板 (Alt+M)</strong>
          <span class="tabular" style={{ fontSize: 12, color: 'var(--text-2)' }}>
            {realm === 'cn' ? '腾讯国服' : '国际服'} · 1D = {Math.round(market?.d2e || 186)}E · 更新 {market?.updated_at || '--'}
          </span>
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          <button type="button" class="btn btn-sm" onClick={() => api.syncMarketNow(true)}>
            <IconRefresh size={12} /> 刷新
          </button>
          <button type="button" class="win-ctrl-btn" onClick={() => api.hideOverlayWindow('watchlist_overlay')}>
            <IconClose size={14} />
          </button>
        </div>
      </div>

      <div class="overlay-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
          <div class="chip-row" style={{ flex: 1 }}>
            {groups.map((g) => (
              <button
                key={g.id}
                type="button"
                class={`chip ${activeGroup?.id === g.id ? 'active' : ''}`}
                onClick={() => setGroupId(g.id)}
              >
                {g.name} ({g.items.length})
              </button>
            ))}
          </div>
          <input
            class="input"
            style={{ width: 210, padding: '5px 9px' }}
            placeholder="搜索添加物品至当前分组..."
            value={search}
            onInput={(e) => setSearch((e.target as HTMLInputElement).value)}
          />
        </div>

        {searchHits.length > 0 && (
          <div class="chip-row">
            {searchHits.map((it) => (
              <button key={it.name_en} type="button" class="chip" onClick={() => addItem(it.name_en)}>
                + {it.name_cn} ({formatShortPrice(it)})
              </button>
            ))}
          </div>
        )}

        <table class="data-table">
          <thead>
            <tr>
              <th>物品</th>
              <th>实时价</th>
              <th>24h 涨跌</th>
              <th style={{ textAlign: 'right' }}>行内秒改自定价</th>
            </tr>
          </thead>
          <tbody>
            {(activeGroup?.items || []).map((nameEn) => {
              const row = allItems.find((i) => i.name_en === nameEn || i.name_cn === nameEn);
              const chg = row?.change_24h ?? 0;
              const isEd = editingKey === nameEn;
              return (
                <tr key={nameEn}>
                  <td>
                    <div style={{ fontWeight: 600 }}>{row?.name_cn || nameEn}</div>
                    <div style={{ fontSize: 11, color: 'var(--text-3)' }}>{row?.name_en || nameEn}</div>
                  </td>
                  <td class="tabular" style={{ fontWeight: 700, color: 'var(--gold-bright)' }}>
                    {row ? formatShortPrice(row) : '--'}
                  </td>
                  <td class="tabular" style={{ color: chg >= 0 ? 'var(--emerald)' : 'var(--crimson)' }}>
                    {chg >= 0 ? '+' : ''}
                    {chg.toFixed(1)}%
                  </td>
                  <td style={{ textAlign: 'right' }}>
                    {isEd ? (
                      <div style={{ display: 'inline-flex', gap: 4 }}>
                        <input
                          class="input mono"
                          style={{ width: 66, padding: '3px 6px' }}
                          value={editVal}
                          onInput={(e) => setEditVal((e.target as HTMLInputElement).value)}
                        />
                        <select
                          class="select"
                          style={{ width: 52, padding: '3px 4px' }}
                          value={editUnit}
                          onChange={(e) => setEditUnit((e.target as HTMLSelectElement).value as 'D' | 'C' | 'E')}
                        >
                          <option value="D">D</option>
                          <option value="C">C</option>
                          <option value="E">E</option>
                        </select>
                        <button
                          type="button"
                          class="btn btn-sm btn-primary"
                          onClick={() => saveInlinePrice(nameEn, row?.name_cn || nameEn, row?.category || 'Currency')}
                        >
                          存
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        class="btn btn-sm"
                        onClick={() => {
                          setEditingKey(nameEn);
                          setEditVal(row ? String(row.divine >= 1 ? row.divine : row.exalted) : '');
                          setEditUnit(row && row.divine >= 1 ? 'D' : 'E');
                        }}
                      >
                        改价
                      </button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
