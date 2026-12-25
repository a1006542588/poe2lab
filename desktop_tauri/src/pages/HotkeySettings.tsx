import { useEffect, useRef, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import { ToggleSwitch } from '../components/UiKit';
import { useAppStore } from '../state/appStore';
import { bindingPlan, HOTKEYS, hotkeyStatus, recordedCombo, type Hotkey } from '../state/hotkeys';
import type { AppConfig } from '../types/ipc';

export function HotkeySettings() {
  const { config, hotkeyStats: stats, refreshHotkeys, patchConfig, pushToast } = useAppStore();
  const [draft, setDraft] = useState<Partial<Record<Hotkey, string>>>({});
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  const status = hotkeyStatus(config, stats);
  const cn = config?.realm === 'cn';
  const enabled = Boolean(config?.hotkeys_enabled);
  const gameOnly = Boolean(config?.hotkeys_game_only);
  const plan = bindingPlan(config?.hotkeys || {}, draft);
  const system = status.system && enabled && stats?.system_mode;
  const conflicts = system ? stats.system_conflicts || [] : [];
  const recording = useRef(false);
  const record = (active: boolean) => {
    if (active === recording.current) return;
    recording.current = active;
    void api.setHotkeyRecording(active).catch(() => pushToast('快捷键录入状态同步失败，请重试。', 'err'));
  };
  useEffect(() => () => record(false), []);

  async function run(task: () => Promise<void>) {
    if (!config || pending.current) return;
    pending.current = true;
    setBusy(true);
    try {
      await task();
    } catch (e) {
      pushToast(`快捷键操作失败：${String(e)}`, 'err');
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  function save(patch: Partial<AppConfig>) {
    // update_config merges individual hotkeys and already refreshes the engine.
    void run(async () => {
      const result = await patchConfig(patch);
      if (result && patch.hotkeys) {
        setDraft({});
        pushToast('键位已保存。切回游戏后可在这里查看触发情况。', 'ok');
      }
    });
  }

  function edit(key: Hotkey, value: string) {
    setDraft(prev => ({ ...prev, [key]: value }));
  }

  return (
    <section class="panel">
      <div class="panel-head">
        <div>
          <h3 class="panel-title">快捷键设置与诊断</h3>
          <p class="panel-sub">
            {status.detail}
            {enabled && stats?.ok && (status.system === stats.system_mode) &&
              ` · 已触发 ${status.system ? stats.system_triggered : stats.stats?.intercepted_count ?? 0} 次`}
            {system && !stats.system_active && stats.last_game_count != null &&
              ` · 上次游戏内注册 ${stats.last_game_count} 项`}
            {stats?.last_action && ` · 上次：${stats.last_action}`}
          </p>
        </div>
        <div style={{ display: 'flex', gap: 8 }}>
          {!status.system && <button type="button" class="btn btn-sm btn-cyan" disabled={!enabled || busy}
            onClick={() => run(async () => {
              const ok = await api.reanchorHotkeyHook();
              pushToast(ok ? '已请求重新挂接原生热键。' : '原生热键尚未就绪，请检查诊断。', ok ? 'ok' : 'err');
              await refreshHotkeys();
            })}>重新挂接</button>}
          <button type="button" class="btn btn-sm" disabled={!enabled || busy}
            onClick={() => run(async () => {
              const result = await api.reloadHotkeys();
              pushToast(result.ok ? '已请求重载快捷键，请核对诊断。' : result.last_error || result.error || '快捷键重载失败。', result.ok ? 'ok' : 'err');
              await refreshHotkeys();
            })}>重载热键</button>
        </div>
      </div>

      {enabled && stats?.ok && stats.last_error && <div role="alert" class="notice notice-warn">{stats.last_error}</div>}
      {system && stats.game_higher === true &&
        <div class="notice notice-warn">游戏权限高于工具，可选下方 Ctrl+C 联动。</div>}
      {!!conflicts.length && <div class="notice notice-warn" role="alert">
        {stats?.system_active ? '游戏内注册冲突' : '上次游戏内注册冲突'}：{conflicts.join('；')}。
        请在下方换键并保存，切回游戏重试。
      </div>}

      <div class="grid-2" style={{ gap: 10 }}>
        <ToggleSwitch checked={enabled} disabled={!config || busy} onChange={v => save({ hotkeys_enabled: v })} label="启用全局快捷键" />
        <ToggleSwitch checked={gameOnly} disabled={!config || busy} onChange={v => save({ hotkeys_game_only: v })}
          label="仅在《流放之路 2》前台窗口生效" />
        {cn && <>
          <ToggleSwitch checked={config.cn_system_hotkeys !== false} disabled={busy || !enabled || !gameOnly}
            onChange={v => save({ cn_system_hotkeys: v })} label="国服 · Windows 系统热键"
            hint={enabled && gameOnly ? '国服游戏在前台时注册。关闭后使用原生热键，不影响国际服。'
              : '需同时开启全局快捷键和仅游戏前台生效。'} />
          <label class="field">
            <span class="field-label">国服 · 在游戏中按 Ctrl+C</span>
            <select class="select" value={config.cn_copy_action || 'off'} disabled={busy} onChange={e => {
              const action = e.currentTarget.value;
              if (action === 'off' || action === 'price' || action === 'farm') save({ cn_copy_action: action });
            }}>
              <option value="off">关闭 · 仅复制</option>
              <option value="price" disabled={!enabled || !gameOnly}>查价 · 查询市集</option>
              <option value="farm" disabled={!enabled || !gameOnly}>刷图 · 预览记账</option>
            </select>
          </label>
        </>}
      </div>
      {cn && <p class="panel-sub">
        Ctrl+C 联动默认关闭，仅处理你在国服游戏前台新复制的物品文本。查价会查询市集；刷图仅预览，不查市集，确认后才入账。
        {(!enabled || !gameOnly) && '当前联动未生效。'}
      </p>}
      <p class="panel-sub">键位由双服共用。点击输入框后按组合键或直接输入；清空或填 off 可禁用。点击保存后生效。</p>
      <div class="grid-3" style={{ gap: 8 }}>
        {HOTKEYS.map(({ key, name, fallback }) => (
          <label key={key} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between',
            gap: 8, padding: '7px 10px', borderRadius: 6, background: 'var(--bg-input)', border: '1px solid var(--border-subtle)' }}>
            <span style={{ fontSize: 12.5, color: 'var(--text-2)' }}>{name}</span>
            <input class="input mono" aria-label={name} style={{ width: 120, padding: '4px 6px', textAlign: 'center' }}
              value={draft[key] ?? config?.hotkeys?.[key] ?? fallback} disabled={!config || busy}
              placeholder="禁用" maxLength={36} spellcheck={false}
              onFocus={e => { record(true); e.currentTarget.select(); }}
              onBlur={() => record(false)}
              onInput={e => edit(key, e.currentTarget.value)}
              onKeyDown={e => {
                e.stopPropagation();
                if (e.key === 'Escape') {
                  e.preventDefault();
                  setDraft(prev => { const next = { ...prev }; delete next[key]; return next; });
                  e.currentTarget.blur();
                  return;
                }
                const combo = recordedCombo(e);
                if (combo) {
                  e.preventDefault();
                  edit(key, combo);
                }
              }} />
          </label>
        ))}
      </div>
      {(!!plan.errors.length || !!plan.existing.length) && <div class="notice notice-warn" role="alert">
        {[...plan.errors, ...plan.existing].join(' ')}
      </div>}
      {Object.keys(draft).length > 0 && <div style={{ display: 'flex', gap: 8 }}>
        <button type="button" class="btn btn-sm btn-primary" disabled={busy || !!plan.errors.length || !Object.keys(plan.patch).length}
          onClick={() => { if (!plan.errors.length && Object.keys(plan.patch).length) save({ hotkeys: plan.patch }); }}>保存改键</button>
        <button type="button" class="btn btn-sm" disabled={busy} onClick={() => setDraft({})}>取消改键</button>
      </div>}
    </section>
  );
}
