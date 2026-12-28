import { useEffect, useRef } from 'preact/hooks';
import type { ComponentChildren } from 'preact';

interface StudioDialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  width?: number;
  footer?: ComponentChildren;
  children: ComponentChildren;
}

/**
 * Native <dialog> modal following Modern Web Guidance:
 * - Uses showModal() + closedby="any" for declarative top-layer & light-dismiss
 * - Includes pointer-bounds backdrop fallback for browsers lacking HTMLDialogElement.closedBy
 * - Avoids redundant role="dialog" / aria-modal / manual focus trap
 */
export function StudioDialog({
  open,
  onClose,
  title,
  subtitle,
  width = 820,
  footer,
  children,
}: StudioDialogProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dlg = ref.current;
    if (!dlg) return;
    if (open) {
      if (!dlg.open) {
        try {
          dlg.showModal();
        } catch {
          dlg.setAttribute('open', '');
        }
      }
    } else if (dlg.open) {
      dlg.close();
    }
  }, [open]);

  // Light-dismiss fallback when closedby="any" is unsupported
  useEffect(() => {
    const dlg = ref.current;
    if (!dlg || !open) return;
    const onNativeClose = () => {
      dlg.returnValue = '';
      onClose();
    };
    dlg.addEventListener('close', onNativeClose);

    let cleanupPointer = () => {};
    if (!('closedBy' in HTMLDialogElement.prototype)) {
      let pressedOutside = false;
      const isOutside = (e: PointerEvent) => {
        const r = dlg.getBoundingClientRect();
        return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
      };
      const onDown = (e: PointerEvent) => {
        pressedOutside = isOutside(e);
      };
      const onUp = (e: PointerEvent) => {
        if (pressedOutside && isOutside(e)) dlg.close();
      };
      dlg.addEventListener('pointerdown', onDown);
      dlg.addEventListener('pointerup', onUp);
      cleanupPointer = () => {
        dlg.removeEventListener('pointerdown', onDown);
        dlg.removeEventListener('pointerup', onUp);
      };
    }

    return () => {
      dlg.removeEventListener('close', onNativeClose);
      cleanupPointer();
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <dialog
      ref={ref}
      class="fs-dialog"
      style={{ '--fs-dlg-w': `${width}px` } as any}
      aria-labelledby="fs-dlg-heading"
      {...({ closedby: 'any' } as any)}
    >
      <div class="fs-dlg-head">
        <div>
          <h1 id="fs-dlg-heading" class="fs-dlg-title">
            {title}
          </h1>
          {subtitle && <p class="fs-dlg-sub">{subtitle}</p>}
        </div>
        <button
          type="button"
          class="fs-btn fs-btn-sm"
          aria-label="关闭弹窗"
          onClick={() => ref.current?.close()}
        >
          ✕ 关闭
        </button>
      </div>
      <div class="fs-dlg-body">{children}</div>
      {footer && <div class="fs-dlg-foot">{footer}</div>}
    </dialog>
  );
}
