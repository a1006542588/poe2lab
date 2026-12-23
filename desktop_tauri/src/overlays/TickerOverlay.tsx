import { useEffect, useState } from 'preact/hooks';
import { api, listenEvent } from '../api/tauri';
import { formatShortPrice } from '../components/UiKit';
import { IconLock, IconUnlock } from '../components/Icons';
import type { AppConfig, MarketUpdatedPayload } from '../types/ipc';

export function TickerOverlay() {
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [market, setMarket] = useState<MarketUpdatedPayload | null>(null);

  useEffect(() => {
    api.getConfig().then(setConfig).catch(() => {});
    api.getMarketSnapshot().then(setMarket).catch(() => {});

    const unsubs: Array<() => void> = [];
    listenEvent<AppConfig>('config-updated', setConfig).then((u) => unsubs.push(u));
    listenEvent<MarketUpdatedPayload>('market-updated', setMarket).then((u) => unsubs.push(u));
    return () => unsubs.forEach((u) => u());
  }, []);

  const ticker = config?.live_price_ticker;
  const isVertical = ticker?.orientation === 'vertical';
  const locked = ticker?.click_through ?? true;
  const items = market?.ticker_items?.length ? market.ticker_items : (market?.items || []).slice(0, 6);

  return (
    <div
      class={`ticker-bar ${isVertical ? 'vertical' : ''}`}
      data-tauri-drag-region={!locked ? '' : undefined}
      style={{
        fontSize: `${Math.round(12.5 * (ticker?.scale || 1))}px`,
      }}
    >
      <div
        data-tauri-drag-region
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: 6,
          color: 'var(--gold)',
          fontWeight: 700,
          fontSize: 11.5,
          flexShrink: 0,
        }}
      >
        <span>{market?.realm === 'cn' ? '国服' : '国际'}</span>
        {locked ? <IconLock size={11} color="var(--text-3)" /> : <IconUnlock size={11} color="var(--emerald)" />}
      </div>

      {items.map((it) => {
        const up = (it.change_24h ?? 0) >= 0;
        return (
          <div key={it.name_en} class="ticker-chip">
            <span style={{ color: 'var(--text-1)', fontWeight: 600 }}>{it.name_cn || it.name_en}</span>
            <span class="tabular" style={{ color: 'var(--gold-bright)', fontWeight: 700 }}>
              {formatShortPrice(it)}
            </span>
            {ticker?.mode !== 'minimal' && typeof it.change_24h === 'number' && it.change_24h !== 0 && (
              <span
                class="tabular"
                style={{ fontSize: 11, color: up ? 'var(--emerald)' : 'var(--crimson)' }}
              >
                {up ? '+' : ''}
                {it.change_24h.toFixed(1)}%
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}
