import type { JSX } from 'preact';

interface IconProps {
  size?: number;
  color?: string;
  class?: string;
}

const base = (size: number, color: string, className?: string): JSX.SVGAttributes<SVGSVGElement> => ({
  width: size,
  height: size,
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: color,
  'stroke-width': '1.9',
  'stroke-linecap': 'round',
  'stroke-linejoin': 'round',
  class: className,
  style: { flexShrink: 0 },
});

export const IconRocket = ({ size = 16, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09Z" />
    <path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2Z" />
    <path d="M9 12H4s.55-3.03 2-4c1.62-1.08 5 0 5 0" />
    <path d="M12 15v5s3.03-.55 4-2c1.08-1.62 0-5 0-5" />
  </svg>
);

export const IconSwords = ({ size = 16, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <polyline points="14.5 17.5 3 6 3 3 6 3 17.5 14.5" />
    <line x1="13" y1="19" x2="19" y2="13" />
    <line x1="16" y1="16" x2="20" y2="20" />
    <line x1="19" y1="21" x2="21" y2="19" />
    <polyline points="14.5 6.5 18 3 21 3 21 6 17.5 9.5" />
    <line x1="5" y1="14" x2="9" y2="18" />
    <line x1="7" y1="17" x2="4" y2="20" />
    <line x1="3" y1="19" x2="5" y2="21" />
  </svg>
);

export const IconWrench = ({ size = 16, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76Z" />
  </svg>
);

export const IconGlobe = ({ size = 16, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <circle cx="12" cy="12" r="10" />
    <path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20" />
    <path d="M2 12h20" />
  </svg>
);

export const IconSettings = ({ size = 16, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <circle cx="12" cy="12" r="3" />
    <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9c.26.6.85 1 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1Z" />
  </svg>
);

export const IconCompass = ({ size = 15, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <circle cx="12" cy="12" r="10" />
    <polygon points="16.24 7.76 14.12 14.12 7.76 16.24 9.88 9.88 16.24 7.76" />
  </svg>
);

export const IconKey = ({ size = 15, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <circle cx="7.5" cy="15.5" r="5.5" />
    <path d="m21 2-9.6 9.6" />
    <path d="m15.5 7.5 3 3L22 7l-3-3" />
  </svg>
);

export const IconSearch = ({ size = 15, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <circle cx="11" cy="11" r="8" />
    <path d="m21 21-4.3-4.3" />
  </svg>
);

export const IconVolume = ({ size = 15, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
    <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
    <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
  </svg>
);

export const IconRefresh = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
    <path d="M3 3v5h5" />
    <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
    <path d="M16 16h5v5" />
  </svg>
);

export const IconTarget = ({ size = 15, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <circle cx="12" cy="12" r="10" />
    <circle cx="12" cy="12" r="6" />
    <circle cx="12" cy="12" r="2" />
  </svg>
);

export const IconZap = ({ size = 15, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
  </svg>
);

export const IconCheck = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <polyline points="20 6 9 17 4 12" />
  </svg>
);

export const IconClose = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <line x1="18" y1="6" x2="6" y2="18" />
    <line x1="6" y1="6" x2="18" y2="18" />
  </svg>
);

export const IconMinimize = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <line x1="5" y1="12" x2="19" y2="12" />
  </svg>
);

export const IconMaximize = ({ size = 13, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <rect x="4" y="4" width="16" height="16" rx="2" />
  </svg>
);

export const IconEyeOff = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <path d="M9.88 9.88a3 3 0 1 0 4.24 4.24" />
    <path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68" />
    <path d="M6.61 6.61A13.526 13.526 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61" />
    <line x1="2" y1="2" x2="22" y2="22" />
  </svg>
);

export const IconCopy = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <rect x="9" y="9" width="13" height="13" rx="2" />
    <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
  </svg>
);

export const IconLock = ({ size = 13, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <rect x="3" y="11" width="18" height="11" rx="2" />
    <path d="M7 11V7a5 5 0 0 1 10 0v4" />
  </svg>
);

export const IconUnlock = ({ size = 13, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <rect x="3" y="11" width="18" height="11" rx="2" />
    <path d="M7 11V7a5 5 0 0 1 9.9-1" />
  </svg>
);

export const IconUser = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
    <circle cx="12" cy="7" r="4" />
  </svg>
);

export const IconBook = ({ size = 14, color = 'currentColor', class: c }: IconProps) => (
  <svg {...base(size, color, c)}>
    <path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20" />
  </svg>
);

/** Renders all 12 official PoE2 minimap icon shapes cleanly as inline SVGs. */
export function MinimapShapeGlyph({
  shape,
  color = '#E6B86A',
  size = 15,
}: {
  shape: string;
  color?: string;
  size?: number;
}) {
  const fill = POE_EFFECT_HEX[color] || color;
  const s = shape.toLowerCase();
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" style={{ flexShrink: 0 }}>
      {s === 'circle' && <circle cx="12" cy="12" r="8.5" fill={fill} />}
      {s === 'diamond' && <polygon points="12,2 22,12 12,22 2,12" fill={fill} />}
      {s === 'hexagon' && <polygon points="12,2 21,7 21,17 12,22 3,17 3,7" fill={fill} />}
      {s === 'square' && <rect x="4" y="4" width="16" height="16" rx="1.5" fill={fill} />}
      {s === 'star' && (
        <polygon points="12,2 15,9 22,9.5 16.5,14.2 18.2,21.5 12,17.6 5.8,21.5 7.5,14.2 2,9.5 9,9" fill={fill} />
      )}
      {s === 'triangle' && <polygon points="12,3 22,20 2,20" fill={fill} />}
      {s === 'cross' && <path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6V3Z" fill={fill} />}
      {s === 'moon' && <path d="M18 15.5A7.5 7.5 0 0 1 9.5 5a7.5 7.5 0 1 0 8.5 10.5Z" fill={fill} />}
      {s === 'raindrop' && <path d="M12 2.5C12 2.5 5.5 10.5 5.5 15a6.5 6.5 0 1 0 13 0c0-4.5-6.5-12.5-6.5-12.5Z" fill={fill} />}
      {s === 'kite' && <polygon points="12,2 20,9 12,22 4,9" fill={fill} />}
      {s === 'pentagon' && <polygon points="12,2 21.5,9 18,20.5 6,20.5 2.5,9" fill={fill} />}
      {s === 'upsidedownhouse' && <polygon points="4,4 20,4 20,14 12,21 4,14" fill={fill} />}
    </svg>
  );
}

export const POE_EFFECT_HEX: Record<string, string> = {
  Red: '#ef4444',
  Green: '#4ade80',
  Blue: '#3b82f6',
  Brown: '#c28551',
  White: '#f8fafc',
  Yellow: '#facc15',
  Cyan: '#38bdf8',
  Grey: '#94a3b8',
  Orange: '#fb923c',
  Pink: '#f472b6',
  Purple: '#c084fc',
};
