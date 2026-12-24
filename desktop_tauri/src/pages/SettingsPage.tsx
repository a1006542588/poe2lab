import { useEffect, useState } from 'preact/hooks';
import { api, patchGameDir } from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { SectionHeader, ToggleSwitch } from '../components/UiKit';
import { IconCheck, IconGlobe, IconKey, IconRefresh, IconUser } from '../components/Icons';
import type { GameInstallation, PatchBackupEntry, Realm } from '../types/ipc';

const HOTKEY_LABELS: Array<{ key: string; name: string }> = [
  { key: 'price_check', name: '悬停快速查价' },
  { key: 'market_search', name: '游戏内中文市集' },
  { key: 'watchlist_toggle', name: '多物品实时行情看板' },
  { key: 'expedition_overlay', name: '炸坟最优选择浮层' },
  { key: 'map_hud', name: '透明刷图效率浮层' },
  { key: 'hud_lock', name: '切换透明浮窗鼠标穿透锁定' },
  { key: 'hideout', name: '一键回藏身处 (/hideout)' },
  { key: 'reload_filter', name: '一键重载掉落过滤 (/reloaditemfilter)' },
  { key: 'toggle_show', name: '显示 / 隐藏主控台窗口' },
];

export function SettingsPage() {
  const {
    appVersion,
    config,
    auth,
    hotkeyStats,
    updateInfo,
    checkingUpdate,
    updatingApp,
    updateProgress,
    checkForUpdates,
    startOneClickUpdate,
    poesessidWaitingRealm,
    startOneClickPoesessid,
    cancelOneClickPoesessid,
    patchConfig,
    setLoginModalOpen,
    pushToast,
  } = useAppStore();

  const [manualGlobalCookie, setManualGlobalCookie] = useState('');
  const [manualCnCookie, setManualCnCookie] = useState('');
  const [showManual, setShowManual] = useState(false);
  const [installs, setInstalls] = useState<GameInstallation[]>([]);
  const [backups, setBackups] = useState<PatchBackupEntry[]>([]);
  const [resettingLanguage, setResettingLanguage] = useState(false);
  const backupGameDir = patchGameDir(config, config?.realm === 'cn' ? 'cn' : 'global');

  useEffect(() => {
    api.detectGameInstallations().then(setInstalls).catch(() => {});
  }, []);

  useEffect(() => {
    let current = true;
    setBackups([]);
    if (backupGameDir) {
      api.patchListBackups(backupGameDir).then((entries) => {
        if (current) setBackups(entries);
      }).catch(() => {});
    }
    return () => { current = false; };
  }, [backupGameDir]);

  const hasGlobalCookie = Boolean(config?.global_poesessid && config.global_poesessid.trim().length >= 16);
  const hasCnCookie = Boolean(config?.cn_poesessid && config.cn_poesessid.trim().length >= 16);

  async function saveManualCookie(realm: Realm, val: string) {
    const res = await api.verifyAndSavePoesessid(realm, val.trim());
    if (res?.ok) {
      pushToast(`${realm === 'cn' ? '国服' : '国际服'} POESESSID 验证成功 (${res.masked})！`, 'ok');
      const latest = await api.getConfig();
      await patchConfig({ realm: latest.realm });
      if (realm === 'cn') setManualCnCookie('');
      else setManualGlobalCookie('');
    } else {
      pushToast(res?.message || '验证失败，请确认 Cookie 完整', 'err');
    }
  }

  async function browseDir(realm: Realm) {
    const p = await api.pickDirectory(
      `选择${realm === 'cn' ? '腾讯国服 (WeGame)' : '国际服 (官方独立端 / Steam / Epic)'}游戏目录`,
    );
    if (!p) return;
    const cls: any = await api.classifyGameDir(p);
    if (realm === 'cn') await patchConfig({ poe2_game_dir_cn: p, poe2_game_dir: p });
    else await patchConfig({ poe2_game_dir_global: p, poe2_game_dir: p });
    const label = cls?.launcher_label || cls?.launcher || '';
    if (cls?.realm && cls.realm !== 'unknown' && cls.realm !== realm) {
      pushToast(
        `注意：所选目录实际识别为「${label}」，与当前槽位（${realm === 'cn' ? '国服' : '国际服'}）不一致，请确认目录是否正确！`,
        'err',
      );
    } else {
      pushToast(`游戏目录已保存（识别为 ${label || 'PoE2 客户端'}）！`, 'ok');
    }
  }

  async function updateHotkey(k: string, val: string) {
    const next = { ...(config?.hotkeys || {}), [k]: val };
    await patchConfig({ hotkeys: next });
    await api.reloadHotkeys();
  }

  return (
    <div class="stage-inner">
      <SectionHeader
        title="账号 · 凭证 · 设置 · 排障"
        description="把高频必备项置顶管理：流放实验室账号、双服官方市集凭证一键绑定、双服目录、热键与应急工具。"
      />

      {/* TOP 1: Dual-Realm 1-Click POESESSID Binding Card */}
      <section class="panel panel-gold">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">
              <IconKey size={16} color="var(--gold)" />
              <span>双服官方市集凭证一键登录绑定（严格仅存本地）</span>
            </h3>
            <p class="panel-sub">
              直接弹出官方市集登录窗，登录后自动读取查价凭证并关闭窗口，永不上传服务器。
            </p>
          </div>
          {poesessidWaitingRealm && (
            <button type="button" class="btn btn-danger btn-sm" onClick={cancelOneClickPoesessid}>
              取消等待登录
            </button>
          )}
        </div>

        <div class="grid-2" style={{ gap: 14 }}>
          <div class="panel" style={{ padding: 14, background: 'var(--bg-input)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>国际服（官方独立端 / Steam / Epic）</strong>
              <span style={{ fontSize: 12, fontWeight: 700, color: hasGlobalCookie ? 'var(--emerald)' : 'var(--amber)' }}>
                {hasGlobalCookie ? '✅ 已绑定' : '未绑定'}
              </span>
            </div>
            <button
              type="button"
              class="btn btn-primary"
              onClick={() => startOneClickPoesessid('global')}
            >
              <IconGlobe size={15} />
              {poesessidWaitingRealm === 'global' ? '等待登录自动捕获中...' : '一键登录国际服官方市集'}
            </button>
          </div>

          <div class="panel" style={{ padding: 14, background: 'var(--bg-input)' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <strong>腾讯国服（支持微信 / QQ 扫码）</strong>
              <span style={{ fontSize: 12, fontWeight: 700, color: hasCnCookie ? 'var(--emerald)' : 'var(--amber)' }}>
                {hasCnCookie ? '✅ 已绑定' : '未绑定'}
              </span>
            </div>
            <button
              type="button"
              class="btn btn-primary"
              onClick={() => startOneClickPoesessid('cn')}
            >
              <IconGlobe size={15} />
              {poesessidWaitingRealm === 'cn' ? '等待微信/QQ扫码自动捕获中...' : '一键扫码登录腾讯国服市集'}
            </button>
          </div>
        </div>

        <div>
          <button type="button" class="btn btn-ghost btn-sm" onClick={() => setShowManual((v) => !v)}>
            {showManual ? '收起手动粘贴兜底框' : '需要手动粘贴？展开手动输入 POESESSID'}
          </button>
          {showManual && (
            <div class="grid-2" style={{ gap: 10, marginTop: 8 }}>
              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  class="input mono"
                  type="password"
                  placeholder="粘贴国际服 POESESSID"
                  value={manualGlobalCookie}
                  onInput={(e) => setManualGlobalCookie((e.target as HTMLInputElement).value)}
                />
                <button type="button" class="btn btn-sm btn-emerald" onClick={() => saveManualCookie('global', manualGlobalCookie)}>
                  校验保存
                </button>
              </div>
              <div style={{ display: 'flex', gap: 6 }}>
                <input
                  class="input mono"
                  type="password"
                  placeholder="粘贴腾讯国服 POESESSID"
                  value={manualCnCookie}
                  onInput={(e) => setManualCnCookie((e.target as HTMLInputElement).value)}
                />
                <button type="button" class="btn btn-sm btn-emerald" onClick={() => saveManualCookie('cn', manualCnCookie)}>
                  校验保存
                </button>
              </div>
            </div>
          )}
        </div>
      </section>

      {/* TOP 2: Account & Cloud Sync + Dual-Realm Directories */}
      <div class="grid-2">
        <section class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">
                <IconUser size={15} color="var(--gold)" />
                <span>流放实验室账号 & 云端漫游</span>
              </h3>
              <p class="panel-sub">上次同步：{config?.cloud_last_sync || '尚未同步'}</p>
            </div>
            <button type="button" class="btn btn-sm btn-primary" onClick={() => setLoginModalOpen(true)}>
              {auth?.authenticated ? '账号与额度' : '登录账号'}
            </button>
          </div>

          <div class={`notice ${auth?.authenticated ? 'notice-ok' : ''}`}>
            {auth?.authenticated
              ? `已登录：${auth.user?.username} · 文本 AI ${auth.quota?.text_remaining ?? 0} / 视觉 AI ${auth.quota?.vision_remaining ?? 0}`
              : '未登录流放实验室账号（不影响本地补丁、过滤、查价与离线词缀百科使用）。'}
          </div>

          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            <button
              type="button"
              class="btn"
              onClick={async () => {
                const r = await api.cloudVaultPush();
                pushToast(r?.message || r?.error || '上传完成', r?.ok ? 'ok' : 'err');
              }}
            >
              上传本地配置至云端
            </button>
            <button
              type="button"
              class="btn"
              onClick={async () => {
                const r = await api.cloudVaultPull();
                pushToast(r?.message || r?.error || '拉取完成', r?.ok ? 'ok' : 'err');
              }}
            >
              从云端拉取漫游配置
            </button>
          </div>
        </section>

        <section class="panel">
          <div class="panel-head">
            <div>
              <h3 class="panel-title">双服游戏根目录管理</h3>
              <p class="panel-sub">自动精准区分国际服与腾讯国服，支持多盘符一键扫描。</p>
            </div>
            <button
              type="button"
              class="btn btn-sm"
              onClick={async () => {
                const list = await api.detectGameInstallations();
                setInstalls(list);
                pushToast(`共检测到 ${list.length} 个 PoE2 客户端安装目录`, 'ok');
              }}
            >
              <IconRefresh size={13} /> 重新扫描
            </button>
          </div>

          <div class="field">
            <label class="field-label">国际服目录 (Global · 官方独立端 GGG / Steam / Epic)</label>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                class="input mono"
                value={config?.poe2_game_dir_global || ''}
                onChange={(e) => patchConfig({ poe2_game_dir_global: (e.target as HTMLInputElement).value })}
              />
              <button type="button" class="btn btn-sm" onClick={() => browseDir('global')}>浏览</button>
            </div>
          </div>

          <div class="field">
            <label class="field-label">腾讯国服目录 (CN · WeGame)</label>
            <div style={{ display: 'flex', gap: 6 }}>
              <input
                class="input mono"
                value={config?.poe2_game_dir_cn || ''}
                onChange={(e) => patchConfig({ poe2_game_dir_cn: (e.target as HTMLInputElement).value })}
              />
              <button type="button" class="btn btn-sm" onClick={() => browseDir('cn')}>浏览</button>
            </div>
          </div>

          {installs.length > 0 && (
            <div class="chip-row">
              {installs.map((ins) => (
                <button
                  key={ins.path}
                  type="button"
                  class="chip"
                  title={ins.path}
                  onClick={() => {
                    patchConfig(
                      ins.realm === 'cn'
                        ? { poe2_game_dir_cn: ins.path, poe2_game_dir: ins.path, realm: 'cn' }
                        : { poe2_game_dir_global: ins.path, poe2_game_dir: ins.path, realm: 'global' },
                    );
                    pushToast(`已切换并填入：${ins.launcher_label || ins.launcher}`, 'ok');
                  }}
                >
                  <IconCheck size={12} /> 填入 {ins.launcher_label || `${ins.launcher} (${ins.realm.toUpperCase()})`}
                  {ins.storage_mode === 'ggpk' ? ' [GGPK]' : ins.storage_mode === 'bundles2' ? ' [Bundles2]' : ''}
                </button>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Hotkeys & Native Hook Diagnostics */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">全局热键自定义与零延迟钩子诊断</h3>
            <p class="panel-sub">
              原生引擎状态：{hotkeyStats?.dll_loaded ? '✅ 原生零延迟热键钩子运行中' : '⚠ 未检测到钩子 DLL'}
              {hotkeyStats?.stats ? ` · 已拦截触发 ${hotkeyStats.stats.intercepted_count ?? 0} 次` : ''}
            </p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              class="btn btn-sm btn-cyan"
              onClick={async () => {
                const ok = await api.reanchorHotkeyHook();
                pushToast(ok ? '已重新置顶热键钩子优先级！' : '重锚未就绪，请检查管理员权限', ok ? 'ok' : 'err');
              }}
            >
              热键失灵？一键重锚钩子
            </button>
            <button
              type="button"
              class="btn btn-sm"
              onClick={async () => {
                await api.reloadHotkeys();
                pushToast('热键绑定已重载生效！', 'ok');
              }}
            >
              重载热键
            </button>
          </div>
        </div>

        <div class="grid-2" style={{ gap: 10 }}>
          <ToggleSwitch
            checked={Boolean(config?.hotkeys_enabled ?? true)}
            onChange={(v) => patchConfig({ hotkeys_enabled: v })}
            label="启用全局快捷键"
          />
          <ToggleSwitch
            checked={Boolean(config?.hotkeys_game_only ?? true)}
            onChange={(v) => patchConfig({ hotkeys_game_only: v })}
            label="仅在《流放之路 2》前台窗口生效"
          />
        </div>

        <div class="grid-3" style={{ gap: 8 }}>
          {HOTKEY_LABELS.map((hk) => (
            <div
              key={hk.key}
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 8,
                padding: '7px 10px',
                borderRadius: 6,
                background: 'var(--bg-input)',
                border: '1px solid var(--border-subtle)',
              }}
            >
              <span style={{ fontSize: 12.5, color: 'var(--text-2)' }}>{hk.name}</span>
              <input
                class="input mono"
                style={{ width: 88, padding: '4px 6px', textAlign: 'center' }}
                value={config?.hotkeys?.[hk.key] || ''}
                onChange={(e) => updateHotkey(hk.key, (e.target as HTMLInputElement).value)}
              />
            </div>
          ))}
        </div>
      </section>

      {/* Emergency Tools, Backups & Updates */}
      <section class="panel">
        <div class="panel-head">
          <div>
            <h3 class="panel-title">应急修复工具 · 历史备份管理 · 检查更新</h3>
            <p class="panel-sub">遇到语言报错崩溃或需释放旧备份空间时在此一键处理。</p>
          </div>
          <div style={{ display: 'flex', gap: 8 }}>
            <button
              type="button"
              class="btn btn-sm"
              disabled={config?.realm !== 'global' || resettingLanguage}
              title="仅国际服；先备份当前配置，再将游戏显示语言重置为 en"
              onClick={async () => {
                if (!window.confirm('确认将国际服游戏语言重置为英文（en）？会先在原配置旁备份，仅修复显示语言和错误的简中聊天语言，不改国服。')) return;
                setResettingLanguage(true);
                try {
                  const r = await api.patchResetGameLanguage();
                  pushToast(r?.message || r?.error || '未收到有效的应急修复结果。', r?.ok ? 'ok' : 'err');
                } catch (err) {
                  pushToast(String(err), 'err');
                } finally {
                  setResettingLanguage(false);
                }
              }}
            >
              {resettingLanguage ? '正在重置…' : '重置国际服语言为英文'}
            </button>
            <button
              type="button"
              class="btn btn-sm"
              disabled={checkingUpdate || updatingApp}
              onClick={() => checkForUpdates(true)}
            >
              {checkingUpdate ? '检测中...' : '检查版本更新'}
            </button>
            {updateInfo?.ok && updateInfo?.has_update && (
              <button
                type="button"
                class="btn btn-sm btn-primary"
                disabled={updatingApp}
                onClick={startOneClickUpdate}
              >
                {updatingApp ? '正在升级...' : `一键升级至 v${updateInfo.latest_version}`}
              </button>
            )}
          </div>
        </div>

        {updateInfo && (
          <div class={`notice ${!updateInfo.ok ? 'notice-danger' : 'notice-ok'}`}>
            {!updateInfo.ok
              ? `检查更新失败：${updateInfo.error || '无法连接服务器'}`
              : updateInfo.has_update
              ? `发现新版本 v${updateInfo.latest_version}（当前 v${updateInfo.current_version}），点击右侧「一键升级」即可自动下载并无缝覆盖更新！`
              : `当前已是最新版本 v${updateInfo.current_version || appVersion}`}
          </div>
        )}
        {updatingApp && updateProgress && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: 'var(--text-2)' }}>
              <span>{updateProgress.message}</span>
              <span class="tabular" style={{ color: 'var(--gold)' }}>{updateProgress.percent}%</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill" style={{ width: `${Math.max(5, updateProgress.percent)}%` }} />
            </div>
          </div>
        )}

        {backups.length > 0 ? (
          <table class="data-table">
            <thead>
              <tr>
                <th>备份目录名</th>
                <th>文件数</th>
                <th>占用空间</th>
                <th style={{ textAlign: 'right' }}>操作</th>
              </tr>
            </thead>
            <tbody>
              {backups.map((b) => (
                <tr key={b.name}>
                  <td class="mono">{b.name}</td>
                  <td class="tabular">{b.file_count}</td>
                  <td class="tabular">{(b.size_bytes / 1048576).toFixed(1)} MB</td>
                  <td style={{ textAlign: 'right' }}>
                    <button
                      type="button"
                      class="btn btn-sm btn-danger"
                      onClick={async () => {
                        if (!window.confirm(`确定清理历史备份 ${b.name}？此操作不可撤销。`)) return;
                        try {
                          const result = await api.patchDeleteBackup(b.name, backupGameDir);
                          if (!result.ok) throw new Error(result.message || result.error);
                          setBackups((prev) => prev.filter((x) => x.path !== b.path));
                          pushToast('已清理所选历史备份。', 'info');
                        } catch {
                          pushToast('清理失败，请刷新列表并确认没有其他补丁任务。', 'err');
                        }
                      }}
                    >
                      删除备份
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div class="notice">暂无可清理的历史补丁备份目录。</div>
        )}
      </section>
    </div>
  );
}
