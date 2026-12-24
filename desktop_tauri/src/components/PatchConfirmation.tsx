import { useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { PatchResult } from '../api/tauri';

const STATUS = {
  compatible: { label: '兼容', action: '确认安装', color: 'ok' },
  overwrite: { label: '将覆盖', action: '确认覆盖', color: 'danger' },
  unknown: { label: '兼容性未知', action: '接受覆盖风险并安装', color: 'warn' },
};

type Preview = PatchResult & { status: keyof typeof STATUS; plan_token: string };
type Request = { title: string; plan: Preview; respond: (yes: boolean) => void };
export type RunPatch = (title: string, apply: (token?: string) => Promise<PatchResult>) => Promise<PatchResult | null>;

type DialogProps = Request | { title: string; plan?: never; vfx: boolean; respond: Request['respond'] };

function PatchDialog(props: DialogProps) {
  const { title, plan, respond } = props;
  const dialog = useRef<HTMLDialogElement>(null);
  const status = plan ? STATUS[plan.status] : { label: '可能覆盖已有改动', action: '确认还原', color: 'danger' };
  useLayoutEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);

  return (
    <dialog
      class="modal-card"
      style={{ width: 'min(480px, 94vw)', margin: 'auto', color: 'var(--text-1)' }}
      ref={dialog}
      aria-label={`${title} · ${status.label}`}
      onCancel={() => respond(false)}
    >
      <div>
        <h3 class="panel-title">{title}</h3>
        <p class="panel-sub">{plan ? '安装前检查' : '还原前确认'} · 尚未写入游戏</p>
      </div>
      <div class={`notice notice-${status.color}`} style={{ fontSize: 13 }}>
        <strong style={{ fontSize: 15 }}>{status.label}</strong>
        {plan ? (
          <>
            {plan.message && <div style={{ marginTop: 5, whiteSpace: 'pre-line' }}>{plan.message}</div>}
            {plan.status === 'unknown' && <div>已有改动可能被覆盖。若需保留，请取消并先备份。</div>}
            {!!plan.overwrites && <div style={{ marginTop: 6 }}>涉及 {plan.overwrites} 个冲突路径</div>}
          </>
        ) : (
          <div style={{ marginTop: 5 }}>
            {props.vfx
              ? '将卸载本工具的特效精简层，之后对相同资源的修改可能丢失。'
              : '将还原到本工具首次安装补丁前的备份。备份可能已含其他补丁，不一定是官方原版；之后的修改可能被覆盖。'}
            请先关闭游戏并备份需要保留的改动。
          </div>
        )}
      </div>
      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
        <button type="button" class="btn" autoFocus onClick={() => respond(false)}>取消</button>
        <button
          type="button" class={`btn ${plan?.status === 'compatible' ? 'btn-primary' : 'btn-danger'}`}
          onClick={() => respond(true)}
        >{status.action}</button>
      </div>
    </dialog>
  );
}

export function RestoreButton({ vfx = false, disabled, onRestore }: {
  vfx?: boolean; disabled: boolean; onRestore: () => void;
}) {
  const [open, setOpen] = useState(false);
  const title = vfx ? '卸载特效精简层' : '还原到初始备份';
  return (
    <>
      <button type="button" class={`btn ${vfx ? 'btn-danger' : 'btn-sm'}`} disabled={disabled} onClick={() => setOpen(true)}>
        {title}
      </button>
      {open && !disabled && (
        <PatchDialog title={title} vfx={vfx} respond={(yes) => {
          setOpen(false);
          if (yes) onRestore();
        }} />
      )}
    </>
  );
}

/** Bind approval to this preview, this target and this mounted page only. */
export function usePatchConfirmation(target: string) {
  const [request, setRequest] = useState<Request | null>(null);
  const [stage, setStage] = useState('');
  const active = useRef<{ respond?: Request['respond'] } | null>(null);
  useLayoutEffect(() => {
    setStage('');
    setRequest(null);
    return () => {
      active.current?.respond?.(false);
      active.current = null;
    };
  }, [target]);

  const runPatch: RunPatch = async (title, apply) => {
    if (active.current) return null;
    const run: { respond?: Request['respond'] } = {};
    active.current = run;
    setStage('正在检查兼容性…');
    try {
      const plan = await apply();
      if (active.current !== run) return null;
      if (plan?.ok === false && !plan.confirmation_required) return plan;
      if (plan?.ok !== false || plan.confirmation_required !== true || typeof plan.plan_token !== 'string' || !plan.plan_token.trim() ||
          !['compatible', 'overwrite', 'unknown'].includes(plan.status ?? '')) {
        return { ok: false, error: '没有收到有效的兼容性检查结果，请检查客户端版本并重试。' };
      }
      setStage('等待确认…');
      const approved = await new Promise<boolean>((respond) => {
        run.respond = respond;
        setRequest({ title, plan: plan as Preview, respond });
      });
      if (!approved || active.current !== run) return null;
      setRequest(null);
      setStage('正在安装…');
      const result = await apply(plan.plan_token);
      if (result?.confirmation_required) return { ok: false, error: '补丁或客户端状态已变化，请重新检查兼容性。' };
      return typeof result?.ok === 'boolean' ? result : { ok: false, error: '未收到安装结果，请先体检游戏目录。' };
    } finally {
      if (active.current === run) {
        active.current = null;
        setRequest(null);
        setStage('');
      }
    }
  };
  return { runPatch, stage, confirmation: request && <PatchDialog {...request} /> };
}
