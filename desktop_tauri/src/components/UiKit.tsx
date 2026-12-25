import type { ComponentChildren } from 'preact';
import { IconClose } from './Icons';
import type { ToastMsg } from '../state/appStore';

export function SectionHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: ComponentChildren;
}) {
  return (
    <div class="section-header">
      <div>
        <h2>{title}</h2>
        <p class="section-desc">{description}</p>
      </div>
      {actions && <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>{actions}</div>}
    </div>
  );
}

export function ToggleSwitch({
  checked,
  onChange,
  label,
  hint,
  disabled,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label: string;
  hint?: ComponentChildren;
  disabled?: boolean;
}) {
  return (
    <div class="switch-row">
      <div style={{ minWidth: 0 }}>
        <div style={{ fontSize: 13.5, fontWeight: 600, color: 'var(--text-1)' }}>{label}</div>
        {hint && <div style={{ fontSize: 12, color: 'var(--text-2)', marginTop: 2 }}>{hint}</div>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        class={`switch-btn ${checked ? 'on' : ''}`}
        onClick={() => onChange(!checked)}
      >
        <span class="switch-knob" />
      </button>
    </div>
  );
}

export function SegmentedControl<T extends string>({
  value,
  options,
  onChange,
}: {
  value: T;
  options: Array<{ value: T; label: string }>;
  onChange: (next: T) => void;
}) {
  return (
    <div class="segmented" role="tablist">
      {options.map((opt) => (
        <button
          key={opt.value}
          type="button"
          role="tab"
          aria-selected={value === opt.value}
          class={`segmented-item ${value === opt.value ? 'active' : ''}`}
          onClick={() => onChange(opt.value)}
        >
          {opt.label}
        </button>
      ))}
    </div>
  );
}

export function ModalDialog({
  title,
  subtitle,
  onClose,
  children,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ComponentChildren;
}) {
  return (
    <div class="modal-backdrop" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div class="modal-card">
        <div class="panel-head">
          <div>
            <h2 style={{ margin: 0, fontSize: 17 }}>{title}</h2>
            {subtitle && <p class="panel-sub">{subtitle}</p>}
          </div>
          <button type="button" class="win-ctrl-btn" onClick={onClose} title="关闭">
            <IconClose size={16} />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ToastHost({
  toasts,
  onDismiss,
}: {
  toasts: ToastMsg[];
  onDismiss: (id: number) => void;
}) {
  if (!toasts.length) return null;
  return (
    <div class="toast-host">
      {toasts.map((t) => (
        <div key={t.id} class={`toast-item ${t.kind}`}>
          <span>{t.text}</span>
          <button type="button" class="win-ctrl-btn" onClick={() => onDismiss(t.id)}>
            <IconClose size={13} />
          </button>
        </div>
      ))}
    </div>
  );
}

export function rgbaToCss(rgba: [number, number, number, number]): string {
  return `rgba(${rgba[0]}, ${rgba[1]}, ${rgba[2]}, ${(rgba[3] / 255).toFixed(2)})`;
}

export function rgbaToHex(rgba: [number, number, number, number]): string {
  const h = (n: number) => Math.max(0, Math.min(255, n)).toString(16).padStart(2, '0');
  return `#${h(rgba[0])}${h(rgba[1])}${h(rgba[2])}`;
}

export function hexToRgba(hex: string, alpha = 255): [number, number, number, number] {
  const clean = hex.replace('#', '');
  if (clean.length !== 6) return [230, 184, 106, alpha];
  return [
    parseInt(clean.slice(0, 2), 16),
    parseInt(clean.slice(2, 4), 16),
    parseInt(clean.slice(4, 6), 16),
    alpha,
  ];
}

export function formatShortPrice(item: { divine: number; chaos: number; exalted: number; suppressed?: boolean }): string {
  if (item.suppressed) return '已隐藏';
  if (item.divine >= 1) return `${item.divine >= 10 ? item.divine.toFixed(1) : item.divine.toFixed(2)} D`;
  if (item.chaos >= 3) return `${Math.round(item.chaos)} C`;
  return `${item.exalted >= 10 ? Math.round(item.exalted) : item.exalted.toFixed(1)} E`;
}

export function formatDuration(sec: number): string {
  const s = Math.max(0, Math.floor(sec));
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${String(m).padStart(2, '0')}:${String(rem).padStart(2, '0')}`;
}
