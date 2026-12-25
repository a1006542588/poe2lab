import { useEffect, useState } from 'preact/hooks';
import {
  api,
  FILTER_PRESETS_DEFAULT,
  FILTER_THEMES_DEFAULT,
  isTauriRuntime,
  patchGameDir,
} from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { isVoicePack, useFilterAppearance } from '../pages/workshop/filterAppearance';
import { patchBundleOptions } from '../pages/workshop/patchBundleOptions';
import { FilterTierPicker } from './FilterTierPicker';
import { LootGroundPreview } from './LootGroundPreview';
import { usePatchConfirmation } from './PatchConfirmation';
import { SegmentedControl, ToggleSwitch } from './UiKit';
import { IconCheck, IconClose, IconGlobe, IconKey, IconRocket } from './Icons';
import type { FilterPresetId, GameInstallation, IconStrategy, Realm } from '../types/ipc';

export function OnboardingWizard() {
  // App keeps the wizard mounted. Start a fresh draft on every open, so a
  // cancelled setup cannot shadow settings saved later in the Pro editor.
  const { onboardingOpen, config } = useAppStore();
  return onboardingOpen && config ? <WizardForm /> : null;
}

function WizardForm() {
  const {
    config,
    auth,
    patchProgress,
    onboardingOpen,
    setOnboardingOpen,
    poesessidWaitingRealm,
    startOneClickPoesessid,
    cancelOneClickPoesessid,
    patchConfig,
    refreshAuth,
    pushToast,
  } = useAppStore();

  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [realm, setRealm] = useState<Realm>((config?.realm === 'cn' ? 'cn' : 'global'));
  const [installs, setInstalls] = useState<GameInstallation[]>([]);
  const [gameDir, setGameDir] = useState('');
  const [dirRealmHint, setDirRealmHint] = useState('');
  const [dirLauncherLabel, setDirLauncherLabel] = useState('');
  const [dirStorageMode, setDirStorageMode] = useState('');
  const [globalPlatformFilter, setGlobalPlatformFilter] = useState<'all' | 'official' | 'steam' | 'epic'>('all');
  const [scanning, setScanning] = useState(false);

  // Step 2: Account & POESESSID
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [loggingIn, setLoggingIn] = useState(false);
  const [showManualCookie, setShowManualCookie] = useState(false);
  const [manualCookie, setManualCookie] = useState('');

  // Step 3: One-click setup
  const [patchPreset, setPatchPreset] = useState<'standard_full' | 'zh_only' | 'cn_zero_rename_v3'>('standard_full');
  const [installPatch, setInstallPatch] = useState(true);
  const { preset: filterPreset, setPreset: setFilterPreset, appearance, updateAppearance, savedConfig } =
    useFilterAppearance(config);
  const [activeTierKey, setActiveTierKey] = useState('t0_mirror_divine');
  const [enableTicker, setEnableTicker] = useState(config?.live_price_ticker?.enabled ?? true);
  const [savingFilter, setSavingFilter] = useState(false);
  const [applying, setApplying] = useState(false);
  const busy = savingFilter || applying;
  const [deployStage, setDeployStage] = useState('');
  const { runPatch, stage, confirmation } = usePatchConfirmation(`${onboardingOpen}:${realm}:${gameDir}`);

  useEffect(() => {
    if (!onboardingOpen || !config) return;
    const r: Realm = config.realm === 'cn' ? 'cn' : 'global';
    setRealm(r);
    setGameDir(patchGameDir(config, r));
    setDirRealmHint('');
    setPatchPreset(r === 'cn' ? 'cn_zero_rename_v3' : 'standard_full');
    scanDirs();
  }, [onboardingOpen]);

  useEffect(() => {
    if (!onboardingOpen || gameDir || step !== 1) return;
    const preferred = installs.find((i) => i.realm === realm);
    if (preferred) {
      setGameDir(preferred.path);
      setDirRealmHint(preferred.realm);
      setDirLauncherLabel(preferred.launcher_label || preferred.launcher || '');
      setDirStorageMode(preferred.storage_mode || '');
    }
  }, [installs, realm]);

  useEffect(() => {
    setPatchPreset(realm === 'cn' ? 'cn_zero_rename_v3' : 'standard_full');
  }, [realm]);

  const activeCookie = realm === 'cn' ? config?.cn_poesessid : config?.global_poesessid;
  const hasCookie = Boolean(activeCookie && activeCookie.trim().length >= 16);

  async function scanDirs() {
    setScanning(true);
    try {
      setInstalls(await api.detectGameInstallations());
    } finally {
      setScanning(false);
    }
  }

  async function pickGameFolder() {
    const dir = await api.pickDirectory('选择《流放之路 2》游戏根目录');
    if (!dir) return;
    setGameDir(dir);
    const cls: any = await api.classifyGameDir(dir);
    setDirRealmHint(cls.realm || 'unknown');
    setDirLauncherLabel(cls.launcher_label || cls.launcher || '');
    setDirStorageMode(cls.storage_mode || '');
    if (cls.realm === 'global' || cls.realm === 'cn') {
      setRealm(cls.realm);
    }
  }

  async function saveStep1AndNext() {
    const patch: Record<string, any> = { realm, poe2_game_dir: gameDir };
    if (realm === 'cn') patch.poe2_game_dir_cn = gameDir;
    else patch.poe2_game_dir_global = gameDir;
    await patchConfig(patch);
    setPatchPreset(realm === 'cn' ? 'cn_zero_rename_v3' : 'standard_full');
    setStep(2);
  }

  async function handleAccountLogin() {
    if (!username.trim() || !password) return;
    setLoggingIn(true);
    try {
      const res = await api.authLogin(username.trim(), password);
      if (res?.ok) {
        await refreshAuth();
        pushToast(res.message || '账号登录成功！', 'ok');
        setPassword('');
      } else {
        pushToast(res?.error || '登录失败', 'err');
      }
    } finally {
      setLoggingIn(false);
    }
  }

  async function handleManualVerifyCookie() {
    if (!manualCookie.trim()) return;
    const res = await api.verifyAndSavePoesessid(realm, manualCookie.trim());
    if (res?.ok) {
      pushToast(`验证通过并已本地保存 (${res.masked})！`, 'ok');
      const latest = await api.getConfig();
      await patchConfig({ realm: latest.realm });
      setManualCookie('');
    } else {
      pushToast(res?.message || 'Cookie 验证未通过', 'err');
    }
  }

  async function saveFilterSettings() {
    if (busy) return;
    if (!isTauriRuntime()) return pushToast('请使用桌面客户端保存过滤设置。', 'err');
    setSavingFilter(true);
    try {
      if (await patchConfig(savedConfig)) pushToast('已保存过滤档位、图标和音效。尚未安装到游戏。', 'ok');
    } finally {
      setSavingFilter(false);
    }
  }

  async function finishWizard() {
    if (busy) return;
    if (!isTauriRuntime()) return pushToast('请使用桌面客户端进行安装。', 'err');
    setApplying(true);
    try {
      // The patch workflow needs the realm and game directory, not the filter draft.
      setDeployStage('1/3 正在保存基础配置与区服目录...');
      const basePatch: Record<string, any> = { realm };
      if (gameDir.trim()) {
        basePatch.poe2_game_dir = gameDir.trim();
        if (realm === 'cn') basePatch.poe2_game_dir_cn = gameDir.trim();
        else basePatch.poe2_game_dir_global = gameDir.trim();
      }
      const saved = await patchConfig(basePatch);
      if (!saved) return;

      // Step B: Optionally install client patch bundle with game-running safety guard
      if (installPatch) {
        if (gameDir.trim()) {
          setDeployStage('2/3 正在检查客户端补丁…');
          const options = patchBundleOptions(saved.price_patch_options ?? {}, patchPreset);
          const patchRes = await runPatch(`${realm === 'cn' ? '国服' : '国际服'} · 安装客户端补丁`, (token, mode) =>
            api.patchApplyBundle(gameDir.trim(), patchPreset, options, token, mode),
          );
          if (!patchRes) return;
          if (!patchRes.ok) {
            pushToast(patchRes.error || patchRes.message || '客户端补丁安装未完成，请检查游戏目录。', 'err');
            return;
          }
          if (patchRes.message) pushToast(patchRes.message, 'info');
        } else {
          pushToast('未填写游戏目录，已跳过客户端补丁并继续安装掉落过滤器。', 'info');
        }
      }

      setDeployStage('3/3 正在安装掉落过滤器与所选音效…');
      const filterRes = await api.filterInstallToGame({
        request: { preset: filterPreset, appearance },
        filename: `PoE2Lab_${filterPreset}.filter`,
        installVoicePack: isVoicePack(appearance.voice_pack_id) && appearance.sound_volume > 0,
      });
      if (!filterRes?.ok) {
        pushToast(filterRes?.message || filterRes?.error || '过滤安装未完成。', filterRes?.cancelled ? 'info' : 'err');
        return;
      }

      // Step D: Mark onboarding completed & enable live price ticker cleanly at the very end
      setDeployStage('即将完成，正在同步物价浮窗...');
      const completed = await patchConfig({
        ...savedConfig,
        onboarding_completed: true,
        live_price_ticker: {
          ...saved.live_price_ticker,
          enabled: enableTicker,
        },
      });
      if (!completed) return;
      pushToast('全部配置已就绪，祝刷图爆神圣与魔镜！', 'ok');
      setOnboardingOpen(false);
    } catch (err: any) {
      pushToast(`应用过程中出现提示：${String(err)}`, 'err');
    } finally {
      setApplying(false);
      setDeployStage('');
    }
  }

  return (
    <div class="modal-backdrop">
      {confirmation}
      <div class="modal-card" style={{ width: 'min(780px, 100%)' }}>
        <div class="panel-head">
          <div>
            <h2 style={{ margin: 0, fontSize: 19 }}>欢迎使用流放实验室 3.2.3 · 3 步极速上手</h2>
            <p class="panel-sub">完成目录识别、官方查价凭证与过滤语音配置后，直接进入游戏即享全部功能。</p>
          </div>
          <button
            type="button"
            class="win-ctrl-btn"
            disabled={busy}
            title="暂跳过引导"
            onClick={() => {
              patchConfig({ onboarding_completed: true });
              setOnboardingOpen(false);
            }}
          >
            <IconClose size={16} />
          </button>
        </div>

        {/* Step Indicator */}
        <div class="segmented" style={{ width: '100%' }}>
          {[
            { n: 1 as const, label: '1. 选择区服与游戏目录' },
            { n: 2 as const, label: '2. 账号与一键 POESESSID' },
            { n: 3 as const, label: '3. 补丁 · 过滤语音 · 开玩' },
          ].map((s) => (
            <button
              key={s.n}
              type="button"
              style={{ flex: 1, padding: '8px 10px', fontSize: 13 }}
              class={`segmented-item ${step === s.n ? 'active' : ''}`}
              disabled={busy}
              onClick={() => setStep(s.n)}
            >
              {s.label}
            </button>
          ))}
        </div>

        {/* STEP 1 */}
        {step === 1 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div class="field">
              <div class="field-label">当前游玩区服</div>
              <SegmentedControl<Realm>
                value={realm}
                onChange={(r) => {
                  setRealm(r);
                  const hit = installs.find((i) => i.realm === r);
                  if (hit) {
                    setGameDir(hit.path);
                    setDirRealmHint(hit.realm);
                    setDirLauncherLabel(hit.launcher_label || hit.launcher || '');
                    setDirStorageMode(hit.storage_mode || '');
                  } else {
                    setGameDir(patchGameDir(config, r));
                    setDirRealmHint('');
                  }
                }}
                options={[
                  { value: 'global', label: '国际服 Global（官方 / Steam / Epic）' },
                  { value: 'cn', label: '腾讯国服 CN（WeGame 降临）' },
                ]}
              />
            </div>

            {realm === 'global' && (
              <div class="field">
                <div class="field-label">
                  <span>国际服三大客户端区分（自动按磁盘特征识别，不再误判国服）</span>
                </div>
                <SegmentedControl<'all' | 'official' | 'steam' | 'epic'>
                  value={globalPlatformFilter}
                  onChange={(pf) => {
                    setGlobalPlatformFilter(pf);
                    const hit = installs.find(
                      (i) => i.realm === 'global' && (pf === 'all' || i.client_type === pf),
                    );
                    if (hit) {
                      setGameDir(hit.path);
                      setDirRealmHint(hit.realm);
                      setDirLauncherLabel(hit.launcher_label || hit.launcher || '');
                      setDirStorageMode(hit.storage_mode || '');
                    }
                  }}
                  options={[
                    { value: 'all', label: '全部国际服端' },
                    { value: 'official', label: '官方独立端 (GGG · GGPK)' },
                    { value: 'steam', label: 'Steam 端 (Bundles2)' },
                    { value: 'epic', label: 'Epic 端 (Bundles2)' },
                  ]}
                />
              </div>
            )}

            {realm === 'cn' && (
              <div class="notice notice-warn">
                <strong>腾讯国服提示：</strong>游戏前台默认使用 Windows 系统热键。如有键位冲突，可到「设置 → 快捷键设置与诊断」查看并改键。
              </div>
            )}

            <div class="field">
              <div class="field-label">
                <span>游戏安装根目录</span>
                <button type="button" class="btn btn-sm" onClick={scanDirs} disabled={scanning}>
                  {scanning ? '扫描中...' : '重新自动扫描'}
                </button>
              </div>
              <div style={{ display: 'flex', gap: 8 }}>
                <input
                  class="input mono"
                  value={gameDir}
                  placeholder={
                    realm === 'cn'
                      ? '例如 D:\\WeGameApps\\rail_apps\\流放之路：降临(2002052)'
                      : '例如 D:\\SteamLibrary\\steamapps\\common\\Path of Exile 2 或 GGG / Epic 安装目录'
                  }
                  onInput={(e) => { setGameDir((e.target as HTMLInputElement).value); setDirRealmHint(''); }}
                />
                <button type="button" class="btn" onClick={pickGameFolder}>
                  浏览...
                </button>
              </div>
              {dirRealmHint && (
                <div
                  style={{
                    fontSize: 12,
                    color: dirRealmHint === 'unknown' ? 'var(--amber)' : 'var(--emerald)',
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                    flexWrap: 'wrap',
                  }}
                >
                  <span>
                    已校验客户端：
                    <strong>
                      {dirLauncherLabel ||
                        (dirRealmHint === 'cn' ? '腾讯国服 · WeGame' : dirRealmHint === 'global' ? '国际服客户端' : '未识别（请检查是否选对了游戏根目录）')}
                    </strong>
                  </span>
                  {dirStorageMode && dirStorageMode !== 'unknown' && (
                    <span class="mono" style={{ fontSize: 11, opacity: 0.85 }}>
                      [{dirStorageMode === 'ggpk' ? 'Content.ggpk 独立包' : 'Bundles2 松散包'}]
                    </span>
                  )}
                </div>
              )}
            </div>

            {installs.length > 0 && (
              <div class="choice-grid">
                {installs
                  .filter(
                    (ins) =>
                      realm === 'cn'
                        ? ins.realm === 'cn'
                        : ins.realm !== 'cn' &&
                          (globalPlatformFilter === 'all' || ins.client_type === globalPlatformFilter),
                  )
                  .concat(
                    installs.filter((ins) => (realm === 'cn' ? ins.realm !== 'cn' : ins.realm === 'cn')),
                  )
                  .map((ins) => {
                    const isCnIns = ins.realm === 'cn';
                    const badgeColor =
                      ins.client_type === 'steam'
                        ? 'var(--cyan)'
                        : ins.client_type === 'epic'
                        ? '#C084FC'
                        : ins.client_type === 'official'
                        ? 'var(--gold)'
                        : 'var(--emerald)';
                    return (
                      <button
                        key={ins.path}
                        type="button"
                        class={`choice-tile ${gameDir === ins.path ? 'selected' : ''}`}
                        onClick={() => {
                          setGameDir(ins.path);
                          setDirRealmHint(ins.realm);
                          setDirLauncherLabel(ins.launcher_label || ins.launcher || '');
                          setDirStorageMode(ins.storage_mode || '');
                          if (ins.realm === 'cn' || ins.realm === 'global') setRealm(ins.realm);
                        }}
                      >
                        <div class="choice-title">
                          <span style={{ color: badgeColor }}>
                            {ins.launcher_label || `${ins.launcher} · ${isCnIns ? '腾讯国服' : '国际服'}`}
                          </span>
                          <span class="mono" style={{ fontSize: 11, color: 'var(--text-3)' }}>
                            {ins.cn_version
                              ? `v${ins.cn_version}`
                              : ins.storage_mode === 'ggpk'
                              ? 'Content.ggpk'
                              : 'Bundles2'}
                          </span>
                        </div>
                        <div class="choice-desc mono">{ins.path}</div>
                      </button>
                    );
                  })}
              </div>
            )}

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 6 }}>
              <button type="button" class="btn btn-primary btn-lg" onClick={saveStep1AndNext}>
                下一步：绑定官方市集凭证
              </button>
            </div>
          </div>
        )}

        {/* STEP 2 */}
        {step === 2 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {/* Super Prominent 1-Click POESESSID Card */}
            <div class="panel panel-gold" style={{ padding: 16 }}>
              <div class="panel-head">
                <div>
                  <div class="panel-title">
                    <IconGlobe size={16} color="var(--gold)" />
                    <span>官方市集 POESESSID 自动获取（极速查价 & 中文市集必备）</span>
                  </div>
                  <p class="panel-sub">
                    凭证严格仅保存在您本机配置中，绝不上传至任何服务器。国服支持微信 / QQ 扫码，国际服支持 Steam / GGG 登录。
                  </p>
                </div>
                <span style={{ fontSize: 12.5, fontWeight: 700, color: hasCookie ? 'var(--emerald)' : 'var(--amber)' }}>
                  {hasCookie ? '已自动绑定' : '尚未绑定'}
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  class="btn btn-primary btn-lg"
                  style={{ flex: 1 }}
                  onClick={() => startOneClickPoesessid(realm)}
                >
                  <IconKey size={16} />
                  {poesessidWaitingRealm === realm
                    ? '正在等待您在弹出的官方窗口中完成登录...'
                    : hasCookie
                    ? `重新一键登录${realm === 'cn' ? '国服' : '国际服'}官方市集刷新 POESESSID`
                    : `一键登录${realm === 'cn' ? '腾讯国服' : '国际服'}官方市集自动获取 POESESSID`}
                </button>
                {poesessidWaitingRealm && (
                  <button type="button" class="btn btn-danger" onClick={cancelOneClickPoesessid}>
                    取消等待
                  </button>
                )}
              </div>

              {hasCookie && (
                <div class="notice notice-ok" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <IconCheck size={15} />
                  <span>当前区服 POESESSID 已验证有效并本地加密保存。可在顶部「快捷键」查看查价和中文市集的当前键位。</span>
                </div>
              )}

              <div>
                <button
                  type="button"
                  class="btn btn-ghost btn-sm"
                  onClick={() => setShowManualCookie((v) => !v)}
                >
                  {showManualCookie ? '收起手动粘贴框' : '无法弹窗？展开手动粘贴 POESESSID'}
                </button>
                {showManualCookie && (
                  <div style={{ display: 'flex', gap: 8, marginTop: 8 }}>
                    <input
                      class="input mono"
                      type="password"
                      placeholder="粘贴 32 位 POESESSID 值"
                      value={manualCookie}
                      onInput={(e) => setManualCookie((e.target as HTMLInputElement).value)}
                    />
                    <button type="button" class="btn btn-emerald" onClick={handleManualVerifyCookie}>
                      校验并保存
                    </button>
                  </div>
                )}
              </div>
            </div>

            {/* Optional PoE2 Lab Account Login */}
            <div class="panel" style={{ padding: 15 }}>
              <div class="panel-title">流放实验室云端账号（可选 · 用于云备份与 AI 识图额度）</div>
              {auth?.authenticated ? (
                <div class="notice notice-ok">
                  已登录账号：<strong>{auth.user?.username}</strong>（免费享受跨设备云端漫游同步与社区一键导入）
                </div>
              ) : (
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr auto', gap: 8 }}>
                  <input
                    class="input"
                    placeholder="用户名 / 邮箱"
                    value={username}
                    onInput={(e) => setUsername((e.target as HTMLInputElement).value)}
                  />
                  <input
                    class="input"
                    type="password"
                    placeholder="密码"
                    value={password}
                    onInput={(e) => setPassword((e.target as HTMLInputElement).value)}
                  />
                  <button type="button" class="btn" onClick={handleAccountLogin} disabled={loggingIn}>
                    {loggingIn ? '登录中...' : '登录'}
                  </button>
                </div>
              )}
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10 }}>
              <button type="button" class="btn" onClick={() => setStep(1)}>
                返回上一步
              </button>
              <button type="button" class="btn btn-primary btn-lg" onClick={() => setStep(3)}>
                下一步：选过滤、图标与音效
              </button>
            </div>
          </div>
        )}

        {/* STEP 3 */}
        {step === 3 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <div class="panel" style={{ padding: 14 }}>
              <ToggleSwitch
                checked={installPatch}
                onChange={setInstallPatch}
                disabled={busy}
                label="同时安装客户端补丁套餐"
                hint={installPatch && patchPreset === 'cn_zero_rename_v3'
                  ? '零改名版不加词缀徽章；需要徽章请在工坊开启后选「标准全能」。'
                  : '不勾选可稍后在一键安装中心单独安装'}
              />
              {installPatch && (
                <SegmentedControl<'standard_full' | 'zh_only' | 'cn_zero_rename_v3'>
                  value={patchPreset}
                  onChange={(preset) => { if (!busy) setPatchPreset(preset); }}
                  options={[
                    { value: 'standard_full', label: realm === 'cn' ? '标准全能（物价+玩法）' : '标准全能（汉化+物价+玩法）' },
                    realm === 'cn'
                      ? { value: 'cn_zero_rename_v3', label: '国服零改名查价版' }
                      : { value: 'zh_only', label: '纯净汉化' },
                  ]}
                />
              )}
            </div>

            <fieldset class="grid-2" disabled={busy} style={{ border: 0, margin: 0, padding: 0, minWidth: 0 }}>
              <div class="field" style={{ gap: 10 }}>
                <label class="field">
                  <span class="field-label">掉落过滤严格度</span>
                  <select class="select" value={filterPreset}
                    onChange={e => setFilterPreset(e.currentTarget.value as FilterPresetId)}>
                    {FILTER_PRESETS_DEFAULT.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </label>
                <div class="field">
                  <div class="field-label">小地图图标策略</div>
                  <SegmentedControl<IconStrategy> value={appearance.icon_strategy}
                    onChange={icon_strategy => updateAppearance({ icon_strategy })}
                    options={[
                      { value: 'all', label: '全开' }, { value: 'mid_high', label: '中高价' },
                      { value: 'jackpot_only', label: '仅大货' }, { value: 'none', label: '关闭' },
                    ]} />
                </div>
                <p class="panel-sub">沿用「{FILTER_THEMES_DEFAULT.find(t => t.id === appearance.theme)?.name}」和已保存的分档设置。点击下方预览可切换档位。</p>
              </div>
              <FilterTierPicker appearance={appearance} updateAppearance={updateAppearance}
                tierKey={activeTierKey} onSelectTier={setActiveTierKey} />
            </fieldset>
            <LootGroundPreview tiers={appearance.tiers} boxSize={appearance.box_size_preset}
              iconStrategy={appearance.icon_strategy} fontOffset={appearance.font_size_offset}
              fontFloor={appearance.font_size_min_floor} jackpotBoost={appearance.jackpot_boost}
              selectedTierKey={activeTierKey} onSelectTier={busy ? undefined : setActiveTierKey} />

            <ToggleSwitch
              checked={enableTicker}
              onChange={setEnableTicker}
              disabled={busy}
              label="开启常驻透明物价条（仅在游戏前台显示，默认鼠标穿透）"
              hint="刷图时屏幕边缘实时展示神圣石、混沌石、预兆与大货行情"
            />

            {applying && (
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
                  <span style={{ color: 'var(--gold)', fontWeight: 600 }}>
                    {stage || deployStage || '正在后台部署配置...'}
                  </span>
                  {patchProgress && installPatch && (
                    <span class="tabular" style={{ color: 'var(--text-2)' }}>
                      {patchProgress.percent}%
                    </span>
                  )}
                </div>
                {patchProgress && installPatch && patchProgress.message && (
                  <div style={{ fontSize: 11.5, color: 'var(--text-2)' }}>{patchProgress.message}</div>
                )}
                <div class="progress-track">
                  <div
                    class="progress-fill"
                    style={{
                      width: `${installPatch && patchProgress ? Math.max(8, patchProgress.percent) : 65}%`,
                    }}
                  />
                </div>
              </div>
            )}

            <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', gap: 10, marginTop: 6 }}>
              <button type="button" class="btn" onClick={() => setStep(2)} disabled={busy}>
                返回上一步
              </button>
              <button type="button" class="btn" onClick={saveFilterSettings} disabled={busy}>
                {savingFilter ? '保存中…' : '仅保存过滤设置'}
              </button>
              <button type="button" class="btn btn-primary btn-lg" onClick={finishWizard} disabled={busy}>
                <IconRocket size={16} />
                {applying ? '正在一键部署配置...' : '一键应用并进入流放实验室'}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
