import { EFFECT_COLOR_HEX } from '../catalogData';
import { describeBeamCn, describeIconCn, translateNameToCn } from '../filterAst';
import type { RgbaTuple, StudioCatalog, VisualFilterRule } from '../types';

export function rgbaCss(c?: RgbaTuple, fallback = 'rgba(240,232,210,1)'): string {
  if (!c) return fallback;
  return `rgba(${c[0]}, ${c[1]}, ${c[2]}, ${(c[3] / 255).toFixed(3)})`;
}

export function MinimapGlyph({ shape, color, size = 16 }: { shape: string; color: string; size?: number }) {
  const fill = EFFECT_COLOR_HEX[color] || '#facc15';
  const common = { fill, stroke: '#090b10', 'stroke-width': 1.4 };
  let node: any;
  switch (shape) {
    case 'Star':
      node = <polygon points="12,2 15,9 22,9.5 16.5,14.2 18.2,21 12,17.2 5.8,21 7.5,14.2 2,9.5 9,9" {...common} />;
      break;
    case 'Diamond':
      node = <polygon points="12,2 21,12 12,22 3,12" {...common} />;
      break;
    case 'Square':
      node = <rect x="4" y="4" width="16" height="16" rx="1.5" {...common} />;
      break;
    case 'Triangle':
      node = <polygon points="12,3 21,20 3,20" {...common} />;
      break;
    case 'Hexagon':
      node = <polygon points="12,2 20,7 20,17 12,22 4,17 4,7" {...common} />;
      break;
    case 'Cross':
      node = <path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6z" {...common} />;
      break;
    case 'Moon':
      node = <path d="M16.5 3.5A9 9 0 1 0 20.5 16.5 7 7 0 1 1 16.5 3.5z" {...common} />;
      break;
    case 'Raindrop':
      node = <path d="M12 2.5C8 8.5 5 12 5 15.2a7 7 0 0 0 14 0C19 12 16 8.5 12 2.5z" {...common} />;
      break;
    case 'Kite':
      node = <polygon points="12,2 20,10 12,22 4,10" {...common} />;
      break;
    case 'Pentagon':
      node = <polygon points="12,2.5 21,9.5 17.5,20.5 6.5,20.5 3,9.5" {...common} />;
      break;
    case 'UpsideDownHouse':
      node = <polygon points="4,4 20,4 20,13 12,21 4,13" {...common} />;
      break;
    default:
      node = <circle cx="12" cy="12" r="8.5" {...common} />;
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" style={{ flexShrink: 0 }}>
      {node}
    </svg>
  );
}

export function GroundBannerPreview({
  rule,
  catalog,
  onCopyStyle,
  onPasteStyle,
  hasCopiedStyle,
}: {
  rule: VisualFilterRule;
  catalog?: StudioCatalog;
  onCopyStyle: () => void;
  onPasteStyle: () => void;
  hasCopiedStyle: boolean;
}) {
  const st = rule.style;
  const fontSize = st.fontSize ?? 34;
  const displayPx = Math.round(11 + ((Math.max(18, Math.min(45, fontSize)) - 18) / 27) * 14);
  const sampleLabel = rule.conditions.baseTypes?.[0]
    ? translateNameToCn(rule.conditions.baseTypes[0], catalog)
    : rule.title || '示例物品名称';
  const beamColorHex = st.playEffect?.enabled ? EFFECT_COLOR_HEX[st.playEffect.color] || '#facc15' : '';
  const iconSz = st.minimapIcon?.size === 0 ? 28 : st.minimapIcon?.size === 1 ? 22 : 17;

  return (
    <div class="fs-banner-wrap">
      <div class="fs-banner-actions">
        <button type="button" class="fs-btn fs-btn-sm" onClick={onCopyStyle} title="复制当前规则的颜色、字号、图标与光柱">
          复制外观
        </button>
        <button
          type="button"
          class="fs-btn fs-btn-sm fs-btn-cyan"
          disabled={!hasCopiedStyle}
          onClick={onPasteStyle}
          title="将已复制的外观粘贴到当前规则"
        >
          粘贴外观
        </button>
      </div>

      <div class="fs-terrain-banner">
        {rule.action === 'Hide' ? (
          <div style={{ fontSize: 13, color: 'var(--fs-crimson)', fontWeight: 700 }}>
            🚫 当前规则为「隐藏」— 匹配物品将在地面屏蔽（按 Alt 临时可见）
          </div>
        ) : (
          <div class="fs-terrain-stage">
            {st.minimapIcon?.enabled && (
              <MinimapGlyph shape={st.minimapIcon.shape} color={st.minimapIcon.color} size={iconSz} />
            )}

            <div
              class="fs-drop-plate"
              style={{
                color: rgbaCss(st.textColor, '#f4e6c2'),
                backgroundColor: rgbaCss(st.bgColor, 'rgba(18, 16, 22, 0.92)'),
                borderColor: rgbaCss(st.borderColor, 'rgba(230, 184, 106, 0.85)'),
                fontSize: `${displayPx}px`,
              }}
            >
              <span>{sampleLabel}</span>
            </div>

            {st.playEffect?.enabled && (
              <div
                class="fs-beam-pillar"
                style={{
                  color: beamColorHex,
                  background: `linear-gradient(180deg, transparent 0%, ${beamColorHex} 88%)`,
                  opacity: st.playEffect.temp ? 0.55 : 0.92,
                }}
                title={describeBeamCn(st.playEffect)}
              />
            )}
          </div>
        )}

        <div class="fs-terrain-meta">
          <span>字号 {fontSize}</span>
          <span>·</span>
          <span>{describeIconCn(st.minimapIcon)}</span>
          <span>·</span>
          <span>{describeBeamCn(st.playEffect)}</span>
          <span>·</span>
          <span>
            {st.customSound?.enabled
              ? `🎵 女声: ${st.customSound.path.split(/[\\/]/).pop()}`
              : st.alertSound?.enabled
              ? `🔊 系统音效 #${st.alertSound.id} (${st.alertSound.volume})`
              : '静音'}
          </span>
        </div>
      </div>
    </div>
  );
}
