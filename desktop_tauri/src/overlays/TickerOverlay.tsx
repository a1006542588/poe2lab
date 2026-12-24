import { marketInfo, quoteInfo, useOverlayConfig, useRealmMarket } from '../state/realmMarket';
import { formatShortPrice } from '../components/UiKit';
import { IconLock, IconUnlock } from '../components/Icons';

export function TickerOverlay() {
  const config = useOverlayConfig();
  const { market } = useRealmMarket(config?.realm);

  const ticker = config?.live_price_ticker;
  const isVertical = ticker?.orientation === 'vertical';
  const locked = ticker?.click_through ?? true;
  const items = market?.ticker_items?.length ? market.ticker_items : (market?.items || []).slice(0, 6);

  return (
    <div
      class={`ticker-bar ${isVertical ? 'vertical' : ''}`}
      title={marketInfo(market)}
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
        <span>{!config ? '…' : config.realm === 'cn' ? '国服' : '国际'}{market?.stale && ' · 旧缓存'}</span>
        {locked ? <IconLock size={11} color="var(--text-3)" /> : <IconUnlock size={11} color="var(--emerald)" />}
      </div>

      {!market?.available && <span>{marketInfo(market)}</span>}
      {items.map((it) => {
        const up = (it.change_24h ?? 0) >= 0;
        return (
          <div key={it.name_en} class="ticker-chip" title={[marketInfo(market), quoteInfo(it)].filter(Boolean).join('\n')}>
            <span style={{ color: 'var(--text-1)', fontWeight: 600 }}>{it.name_cn || it.name_en}</span>
            <span class="tabular" style={{ color: 'var(--gold-bright)', fontWeight: 700 }}>
              {formatShortPrice(it)}{it.stale && !market?.stale && '（旧）'}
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
