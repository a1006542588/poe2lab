import { useEffect, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import { shortcut } from '../state/hotkeys';
import { hasRates, marketInfo, matchesName, quoteInfo, useOverlayConfig, useRealmMarket } from '../state/realmMarket';
import { formatShortPrice } from '../components/UiKit';
import { IconClose, IconRefresh } from '../components/Icons';
import type { AppConfig } from '../types/ipc';

export function WatchlistOverlay() {
  const config = useOverlayConfig();
  return config && <Watchlist key={config.realm} config={config} />;
}

function Watchlist({ config }: { config: AppConfig }) {
  const realm = config.realm;
  const { market, refreshing, refresh, accept } = useRealmMarket(realm);
  const [message, setMessage] = useState('');
  const [groupId, setGroupId] = useState(config.live_price_watchlist?.groups?.[0]?.id || 'currency');
  const [search, setSearch] = useState('');
  const [editingKey, setEditingKey] = useState<string | null>(null);
  const [editVal, setEditVal] = useState('');
  const [editUnit, setEditUnit] = useState<'D' | 'C' | 'E'>('D');

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') api.hideOverlayWindow('watchlist_overlay');
    };
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  const groups = config?.live_price_watchlist?.groups || [];
  const activeGroup = groups.find((g) => g.id === groupId) || groups[0];
  const allItems = market?.items || [];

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
    if (!editVal.trim() || !Number.isFinite(num) || num < 0) return setMessage('请输入有效数字，0 表示隐藏。');
    try {
      accept(await api.updateCustomPrice(realm, nameEn, {
        value: num, unit: editUnit, name_cn: nameCn, name_en: nameEn, category,
        custom: true, updated_at: Math.floor(Date.now() / 1000),
      }));
      setMessage('已保存本区服定价。');
      setEditingKey(null);
    } catch (err) {
      setMessage(`保存失败：${String(err)}`);
    }
  }

  return (
    <div class="overlay-surface">
      <div class="overlay-header" data-tauri-drag-region>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
          <strong style={{ color: 'var(--gold)', fontSize: 13.5 }}>多物品实时行情看板 ({shortcut(config, 'watchlist_toggle') || '快捷键已禁用'})</strong>
          <span class="tabular" style={{ fontSize: 12, color: 'var(--text-2)' }}>
            {realm === 'cn' ? '腾讯国服' : '国际服'} · {hasRates(market) && `1D = ${Math.round(market.d2e)}E · `}{marketInfo(market)}
          </span>
        </div>
        <div style={{ display: 'flex', gap: 6 }}>
          <button type="button" class="btn btn-sm" disabled={refreshing} onClick={async () => {
            setMessage('');
            const result = await refresh();
            if (result) setMessage(result.text);
          }}>
            <IconRefresh size={12} /> {refreshing ? '刷新中…' : '刷新'}
          </button>
          <button type="button" class="win-ctrl-btn" onClick={() => api.hideOverlayWindow('watchlist_overlay')}>
            <IconClose size={14} />
          </button>
        </div>
      </div>

      <div class="overlay-body" style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
        {message && <div role="status">{message}</div>}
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
              <th>参考价</th>
              <th>24h 涨跌</th>
              <th style={{ textAlign: 'right' }}>行内秒改自定价</th>
            </tr>
          </thead>
          <tbody>
            {(activeGroup?.items || []).map((nameEn) => {
              const row = allItems.find((i) => matchesName(i, nameEn));
              const quote = quoteInfo(row);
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
                    {quote && <div style={{ fontSize: 11, color: 'var(--text-3)', fontWeight: 400 }}>{quote}</div>}
                  </td>
                  <td class="tabular" style={{ color: chg >= 0 ? 'var(--emerald)' : 'var(--crimson)' }}>
                    {typeof row?.change_24h === 'number' ? `${chg >= 0 ? '+' : ''}${chg.toFixed(1)}%` : '--'}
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
                          disabled={!row}
                          onClick={() => saveInlinePrice(row?.name_en || nameEn, row?.name_cn || nameEn, row?.category || 'Currency')}
                        >
                          存
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        class="btn btn-sm"
                        disabled={!row}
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
