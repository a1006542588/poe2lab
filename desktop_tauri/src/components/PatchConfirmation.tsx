import { useLayoutEffect, useRef, useState } from 'preact/hooks';
import type { InstallMode, PatchResult } from '../api/tauri';

const STATUS = {
  compatible: { label: '兼容', action: '确认安装', color: 'ok' },
  overwrite: { label: '将覆盖', action: '确认覆盖', color: 'danger' },
  unknown: { label: '兼容性未知', action: '接受覆盖风险并安装', color: 'warn' },
};

type Preview = PatchResult & { status: keyof typeof STATUS; plan_token: string };
type Decision = boolean | InstallMode;
type Request = { title: string; plan: Preview; respond: (choice: Decision) => void };
export type RunPatch = (title: string, apply: (token?: string, mode?: InstallMode) => Promise<PatchResult>) => Promise<PatchResult | null>;

type DialogProps = Request | { title: string; plan?: never; vfx: boolean; undoLast: boolean; respond: Request['respond'] };

function PatchDialog(props: DialogProps) {
  const { title, plan, respond } = props;
  const dialog = useRef<HTMLDialogElement>(null);
  const status = plan?.conflict_mode === 'overwrite'
    ? { label: '清空覆盖', action: '确认清空覆盖', color: 'danger' }
    : plan ? STATUS[plan.status] : { label: '可能覆盖已有改动', action: '确认还原', color: 'danger' };
  useLayoutEffect(() => {
    const el = dialog.current!;
    el.showModal();
    return () => el.close();
  }, []);

  return (
    <dialog
      class="modal-card"
      style={{ width: 'min(480px, 94vw)', margin: 'auto', color: 'var(--text-1)', maxHeight: '90vh', overflowY: 'auto' }}
      ref={dialog}
      aria-label={`${title} · ${status.label}`}
      onCancel={() => respond(false)}
    >
      <div>
        <h3 class="panel-title">{title}</h3>
        <p class="panel-sub">{plan ? '安装前检查' : '还原前确认'} · 尚未写入游戏</p>
        {plan?.conflict_mode && <>
          <div class="chip-row">
            <button type="button" class="btn btn-sm" onClick={() => respond(plan.conflict_mode!)}>重新分析</button>
            <button type="button" class={`btn btn-sm ${plan.conflict_mode === 'compatible' ? 'btn-primary' : ''}`}
              aria-pressed={plan.conflict_mode === 'compatible'} disabled={plan.conflict_mode === 'compatible'}
              onClick={() => respond('compatible')}>兼容安装</button>
            <button type="button" class={`btn btn-sm ${plan.conflict_mode === 'overwrite' ? 'btn-danger' : ''}`}
              aria-pressed={plan.conflict_mode === 'overwrite'} disabled={!plan.can_overwrite || plan.conflict_mode === 'overwrite'}
              onClick={() => respond('overwrite')}>清空覆盖</button>
          </div>
          <p class="panel-sub">{plan.baseline === 'verified' ? '已验证同版基线。' :
            plan.baseline === 'snapshot' ? '仅有现状快照，可撤回到安装前，不等同于原版。' : '尚未确认原版基线。'}
            {!plan.can_overwrite && ' 清空覆盖需先验证同版原版资源。'}</p>
        </>}
        <p class="panel-sub">修改游戏资源可能违反游戏使用条款，存在账号处罚风险。请在游戏关闭后操作。</p>
      </div>
      <div class={`notice notice-${status.color}`} style={{ fontSize: 13 }}>
        <strong style={{ fontSize: 15 }}>{status.label}</strong>
        {plan ? (
          <>
            {plan.message && <div style={{ marginTop: 5, whiteSpace: 'pre-line' }}>{plan.message}</div>}
            {plan.status === 'unknown' && !plan.conflict_mode && <div>已有改动可能被覆盖。若需保留，请取消并先备份。</div>}
            {!!plan.overwrites && <div style={{ marginTop: 6 }}>涉及 {plan.overwrites} 个冲突路径</div>}
            {!!plan.skipped?.length && <details>
              <summary>跳过的冲突项及原因（{plan.skipped.length}）</summary>
              <ul style={{ overflowWrap: 'anywhere' }}>{plan.skipped.map((reason, i) => <li key={i}>{reason}</li>)}</ul>
            </details>}
          </>
        ) : (
          <div style={{ marginTop: 5 }}>
            {props.vfx
              ? '将卸载本工具的特效精简层，之后对相同资源的修改可能丢失。'
              : props.undoLast ? '将回退到最近一次安装之前，保留此前已有的补丁。'
              : '将还原到本工具保存的初始备份。备份可能已含其他补丁，不一定是官方原版；之后的修改可能被覆盖。'}
            请先关闭游戏并备份需要保留的改动。
          </div>
        )}
      </div>
      <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
        <button type="button" class="btn" autoFocus onClick={() => respond(false)}>取消</button>
        <button
          type="button" class={`btn ${plan?.status === 'compatible' ? 'btn-primary' : 'btn-danger'}`}
          disabled={plan?.can_install === false} onClick={() => respond(true)}
        >{plan?.can_install === false ? '暂无可安装项' : plan?.conflict_mode === 'compatible' ? '确认兼容安装' : status.action}</button>
      </div>
    </dialog>
  );
}

export function RestoreButton({ vfx = false, undoLast = false, disabled, onRestore }: {
  vfx?: boolean; undoLast?: boolean; disabled: boolean; onRestore: () => void;
}) {
  const [open, setOpen] = useState(false);
  const title = vfx ? '卸载特效精简层' : undoLast ? '撤销上次安装' : '还原到初始备份';
  return (
    <>
      <button type="button" class={`btn ${vfx ? 'btn-danger' : 'btn-sm'}`} disabled={disabled} onClick={() => setOpen(true)}>
        {title}
      </button>
      {open && !disabled && (
        <PatchDialog title={title} vfx={vfx} undoLast={undoLast} respond={(yes) => {
          setOpen(false);
          if (yes === true) onRestore();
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
      let mode: InstallMode = 'compatible';
      while (active.current === run) {
        const plan = await apply(undefined, mode);
        if (active.current !== run) return null;
        if (plan?.ok === false && !plan.confirmation_required) return plan;
        if (plan?.ok !== false || plan.confirmation_required !== true || typeof plan.plan_token !== 'string' || !plan.plan_token.trim() ||
            !['compatible', 'overwrite', 'unknown'].includes(plan.status ?? '') ||
            ((plan.conflict_mode || mode === 'overwrite') && plan.conflict_mode !== mode)) {
          return { ok: false, error: '没有收到有效的兼容性检查结果，请检查客户端版本并重试。' };
        }
        setStage('等待确认…');
        const choice = await new Promise<Decision>((respond) => {
          run.respond = respond;
          setRequest({ title, plan: plan as Preview, respond });
        });
        if (!choice || active.current !== run) return null;
        setRequest(null);
        if (choice !== true) {
          if (choice === 'overwrite' && !plan.can_overwrite) return null;
          mode = choice;
          setStage('正在重新分析…');
          continue;
        }
        if (plan.can_install === false || (mode === 'overwrite' && !plan.can_overwrite)) return null;
        setStage('正在安装…');
        const result = await apply(plan.plan_token, mode);
        if (result?.confirmation_required) return { ok: false, error: '补丁或客户端状态已变化，请重新检查兼容性。' };
        return typeof result?.ok === 'boolean' ? result : { ok: false, error: '未收到安装结果，请先体检游戏目录。' };
      }
      return null;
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
