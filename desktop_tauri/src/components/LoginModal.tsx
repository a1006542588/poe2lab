import { useState } from 'preact/hooks';
import { api } from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { ModalDialog } from './UiKit';

export function LoginModal() {
  const { auth, loginModalOpen, setLoginModalOpen, refreshAuth, pushToast } = useAppStore();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);

  if (!loginModalOpen) return null;

  async function onLogin() {
    if (!username.trim() || !password) return;
    setBusy(true);
    try {
      const res = await api.authLogin(username.trim(), password);
      if (res?.ok) {
        await refreshAuth();
        pushToast(res.message || '登录成功！', 'ok');
        setPassword('');
        setLoginModalOpen(false);
      } else {
        pushToast(res?.error || '用户名或密码错误', 'err');
      }
    } finally {
      setBusy(false);
    }
  }

  async function onLogout() {
    setBusy(true);
    try {
      await api.authLogout();
      await refreshAuth();
      pushToast('已安全退出流放实验室账号', 'info');
      setLoginModalOpen(false);
    } finally {
      setBusy(false);
    }
  }

  return (
    <ModalDialog
      title={auth?.authenticated ? '流放实验室账号与额度' : '登录流放实验室账号'}
      subtitle="账号与网页版互通，用于云端漫游配置、社区广场共建与 AI 识图额度；本地 POESESSID 永不上传。"
      onClose={() => setLoginModalOpen(false)}
    >
      {auth?.authenticated ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div class="notice notice-ok">
            当前账号：<strong>{auth.user?.username}</strong>
            {auth.user?.tier ? ` · ${auth.user.tier}` : ''}
          </div>
          <div class="grid-2">
            <div class="panel" style={{ padding: 12 }}>
              <div style={{ fontSize: 12, color: 'var(--text-2)' }}>每日文本 AI 剩余额度</div>
              <div class="tabular" style={{ fontSize: 22, fontWeight: 700, color: 'var(--gold)' }}>
                {auth.quota?.text_remaining ?? 0} / {auth.quota?.text_limit ?? 0}
              </div>
            </div>
            <div class="panel" style={{ padding: 12 }}>
              <div style={{ fontSize: 12, color: 'var(--text-2)' }}>每日视觉 AI 识图额度</div>
              <div class="tabular" style={{ fontSize: 22, fontWeight: 700, color: 'var(--cyan)' }}>
                {auth.quota?.vision_remaining ?? 0} / {auth.quota?.vision_limit ?? 0}
              </div>
            </div>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}>
            <button
              type="button"
              class="btn"
              onClick={async () => {
                const res = await api.cloudVaultPull();
                pushToast(res?.message || res?.error || '同步完成', res?.ok ? 'ok' : 'err');
              }}
            >
              从云端拉取配置
            </button>
            <button type="button" class="btn btn-danger" onClick={onLogout} disabled={busy}>
              退出账号
            </button>
          </div>
        </div>
      ) : (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div class="field">
            <label class="field-label">用户名或邮箱</label>
            <input
              class="input"
              placeholder="输入 poe2lab.cc 账号"
              value={username}
              onInput={(e) => setUsername((e.target as HTMLInputElement).value)}
            />
          </div>
          <div class="field">
            <label class="field-label">密码</label>
            <input
              class="input"
              type="password"
              placeholder="输入密码"
              value={password}
              onInput={(e) => setPassword((e.target as HTMLInputElement).value)}
              onKeyDown={(e) => e.key === 'Enter' && onLogin()}
            />
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginTop: 4 }}>
            <button
              type="button"
              class="btn btn-ghost btn-sm"
              onClick={() => api.openExternalUrl('https://poe2lab.cc')}
            >
              没有账号？前往网页版免费注册
            </button>
            <button type="button" class="btn btn-primary" onClick={onLogin} disabled={busy}>
              {busy ? '登录中...' : '立即登录'}
            </button>
          </div>
        </div>
      )}
    </ModalDialog>
  );
}
