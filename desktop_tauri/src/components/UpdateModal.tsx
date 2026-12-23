import { useAppStore } from '../state/appStore';
import { api } from '../api/tauri';
import { ModalDialog } from './UiKit';
import { IconCheck, IconGlobe, IconRefresh, IconRocket } from './Icons';

export function UpdateModal() {
  const {
    appVersion,
    updateInfo,
    checkingUpdate,
    updatingApp,
    updateProgress,
    updateModalOpen,
    setUpdateModalOpen,
    checkForUpdates,
    startOneClickUpdate,
  } = useAppStore();

  if (!updateModalOpen) return null;

  const curVer = updateInfo?.current_version || appVersion || '3.0.4';
  const latestVer = updateInfo?.latest_version || curVer;
  const hasUpdate = Boolean(updateInfo?.ok && updateInfo?.has_update);
  const manifest = updateInfo?.manifest || null;
  const sizeMb = manifest?.setup_size_mb || manifest?.core_exe_size_mb || '';
  const updatedAt = manifest?.updated_at || '';
  const changelog: string[] = Array.isArray(manifest?.changelog) ? manifest.changelog.slice(0, 4) : [];

  return (
    <ModalDialog
      title="软件版本检测与一键自动升级"
      subtitle={`当前运行版本：v${curVer} · 纯 Rust 原生极速桌面端`}
      onClose={() => {
        if (!updatingApp) setUpdateModalOpen(false);
      }}
    >
      {checkingUpdate ? (
        <div class="notice">正在连接 poe2lab.cc 检测最新版本...</div>
      ) : updateInfo && !updateInfo.ok ? (
        <div class="notice notice-danger">
          <strong>版本检测失败：</strong>
          {updateInfo.error || '无法连接更新服务器，请检查网络或代理设置。'}
        </div>
      ) : hasUpdate ? (
        <div class="notice notice-ok" style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
            <strong style={{ color: 'var(--gold)', fontSize: 14 }}>
              发现新版本 v{latestVer}（当前 v{curVer}）
            </strong>
            <span class="mono" style={{ fontSize: 12, color: 'var(--text-2)' }}>
              {sizeMb ? `${sizeMb}` : ''}
              {updatedAt ? ` · ${updatedAt}` : ''}
            </span>
          </div>
          <div style={{ fontSize: 12.5, color: 'var(--text-2)' }}>
            点击下方按钮即可自动下载官方安装包、校验 SHA-256 签名并静默原地覆盖升级（完整保留你的配置、POESESSID 与补丁备份），完成后自动重启！
          </div>
        </div>
      ) : (
        <div class="notice notice-ok" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
          <IconCheck size={16} color="var(--emerald)" />
          <span>
            当前已是最新版本 <strong>v{curVer}</strong>
            {updatedAt ? `（线上发布时间：${updatedAt}）` : ''}
          </span>
        </div>
      )}

      {updatingApp && updateProgress && (
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: 6,
            padding: '10px 12px',
            borderRadius: 8,
            background: 'var(--bg-input)',
            border: '1px solid var(--border-gold)',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12.5 }}>
            <span style={{ color: 'var(--gold)', fontWeight: 600 }}>{updateProgress.message}</span>
            <span class="tabular" style={{ color: 'var(--text-2)' }}>{updateProgress.percent}%</span>
          </div>
          <div class="progress-track">
            <div class="progress-fill" style={{ width: `${Math.max(4, updateProgress.percent)}%` }} />
          </div>
        </div>
      )}

      {changelog.length > 0 && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
          <div class="field-label">近期版本更新日志</div>
          <div
            style={{
              maxHeight: 200,
              overflowY: 'auto',
              display: 'flex',
              flexDirection: 'column',
              gap: 8,
              padding: 10,
              borderRadius: 8,
              background: 'var(--bg-input)',
              border: '1px solid var(--border-subtle)',
              fontSize: 12.5,
              lineHeight: 1.6,
              color: 'var(--text-2)',
            }}
          >
            {changelog.map((line, i) => (
              <div
                key={i}
                style={{
                  paddingBottom: i < changelog.length - 1 ? 8 : 0,
                  borderBottom: i < changelog.length - 1 ? '1px solid var(--border-subtle)' : 'none',
                  color: i === 0 ? 'var(--text-1)' : 'var(--text-2)',
                }}
              >
                {line}
              </div>
            ))}
          </div>
        </div>
      )}

      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <div style={{ display: 'flex', gap: 8 }}>
          <button
            type="button"
            class="btn btn-sm"
            disabled={checkingUpdate || updatingApp}
            onClick={() => checkForUpdates(true)}
          >
            <IconRefresh size={13} />
            {checkingUpdate ? '检测中...' : '立即重新检测'}
          </button>
          <button
            type="button"
            class="btn btn-sm btn-ghost"
            disabled={updatingApp}
            onClick={() => api.openExternalUrl('https://poe2lab.cc/?desktop=1')}
          >
            <IconGlobe size={13} /> 官网下载页
          </button>
        </div>

        <div style={{ display: 'flex', gap: 8 }}>
          {!updatingApp && (
            <button type="button" class="btn" onClick={() => setUpdateModalOpen(false)}>
              稍后再说
            </button>
          )}
          {hasUpdate && (
            <button
              type="button"
              class="btn btn-primary"
              disabled={updatingApp}
              onClick={startOneClickUpdate}
            >
              <IconRocket size={15} />
              {updatingApp ? '正在下载并安装升级...' : `一键下载并升级至 v${latestVer}`}
            </button>
          )}
        </div>
      </div>
    </ModalDialog>
  );
}
