import { useEffect, useState } from 'preact/hooks';
import {
  api,
  buildDefaultTiersForTheme,
  FILTER_PRESETS_DEFAULT,
  VOICE_PACKS_DEFAULT,
} from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { SegmentedControl, ToggleSwitch } from './UiKit';
import { IconCheck, IconClose, IconGlobe, IconKey, IconRocket, IconVolume } from './Icons';
import type { FilterPresetId, GameInstallation, Realm } from '../types/ipc';

export function OnboardingWizard() {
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
  const [filterPreset, setFilterPreset] = useState<FilterPresetId>('speed_farm');
  const [voicePack, setVoicePack] = useState('xinglan_sweet');
  const [enableTicker, setEnableTicker] = useState(true);
  const [applying, setApplying] = useState(false);
  const [deployStage, setDeployStage] = useState('');

  useEffect(() => {
    if (!onboardingOpen || !config) return;
    const r: Realm = config.realm === 'cn' ? 'cn' : 'global';
    setRealm(r);
    setGameDir(r === 'cn' ? config.poe2_game_dir_cn || config.poe2_game_dir : config.poe2_game_dir_global || config.poe2_game_dir);
    setPatchPreset(r === 'cn' ? 'cn_zero_rename_v3' : 'standard_full');
    scanDirs();
  }, [onboardingOpen]);

  if (!onboardingOpen) return null;

  const activeCookie = realm === 'cn' ? config?.cn_poesessid : config?.global_poesessid;
  const hasCookie = Boolean(activeCookie && activeCookie.trim().length >= 16);

  async function scanDirs() {
    setScanning(true);
    try {
      const list = await api.detectGameInstallations();
      setInstalls(list);
      const preferred = list.find((i) => i.realm === realm) || list[0];
      if (preferred && !gameDir) {
        setGameDir(preferred.path);
        setDirRealmHint(preferred.realm);
        setDirLauncherLabel(preferred.launcher_label || preferred.launcher || '');
        setDirStorageMode(preferred.storage_mode || '');
      }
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

  async function finishWizard() {
    setApplying(true);
    try {
      // Step A: Save base realm & filter preferences first (without spawning overlay mid-deploy)
      setDeployStage('1/3 正在保存基础配置与区服目录...');
      const basePatch: Record<string, any> = {
        realm,
        filter_preset_id: filterPreset,
        filter_voice_pack: voicePack,
      };
      if (gameDir.trim()) {
        basePatch.poe2_game_dir = gameDir.trim();
        if (realm === 'cn') basePatch.poe2_game_dir_cn = gameDir.trim();
        else basePatch.poe2_game_dir_global = gameDir.trim();
      }
      await patchConfig(basePatch);

      // Step B: Optionally install client patch bundle with game-running safety guard
      if (installPatch) {
        if (gameDir.trim()) {
          setDeployStage('2/3 正在检查游戏进程并编译客户端补丁...');
          const running = await api.checkPoe2Running(gameDir.trim());
          if (running?.running) {
            pushToast(
              `检测到游戏正在运行 (${running.matched_processes.join(', ')})，请先关闭游戏，或取消勾选「同时安装客户端补丁套餐」后再继续。`,
              'err',
            );
            return;
          }
          const patchRes = await api.patchApplyBundle(
            gameDir.trim(),
            patchPreset,
            config?.price_patch_options || {},
          );
          if (patchRes?.ok === false) {
            pushToast(patchRes.error || patchRes.message || '客户端补丁安装未完成，请检查游戏目录。', 'err');
            return;
          }
        } else {
          pushToast('未填写游戏目录，已跳过客户端补丁并继续安装掉落过滤与女声音效。', 'info');
        }
      }

      // Step C: Compile & install official filter + 112 female voice MP3s (runs off UI thread)
      setDeployStage(
        installPatch
          ? '3/3 正在安装掉落过滤规则与女声音效包...'
          : '2/3 正在安装掉落过滤规则与女声音效包...',
      );
      await api.filterInstallToGame({
        request: {
          preset: filterPreset,
          appearance: {
            theme: 'obsidian_gold',
            box_size_preset: 'standard',
            font_size_offset: 0,
            font_size_min_floor: 24,
            jackpot_boost: 0,
            icon_strategy: 'all',
            voice_pack_id: voicePack,
            sound_volume: 260,
            compat_price_patch: true,
            tiers: buildDefaultTiersForTheme('obsidian_gold'),
          },
        },
        filename: `PoE2Lab_${filterPreset}.filter`,
        installVoicePack: true,
      });

      // Step D: Mark onboarding completed & enable live price ticker cleanly at the very end
      setDeployStage('即将完成，正在同步物价浮窗...');
      await patchConfig({
        onboarding_completed: true,
        live_price_ticker: {
          ...(config?.live_price_ticker || {}),
          enabled: enableTicker,
        },
      });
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
      <div class="modal-card" style={{ width: 'min(780px, 100%)' }}>
        <div class="panel-head">
          <div>
            <h2 style={{ margin: 0, fontSize: 19 }}>欢迎使用 PoE2 Lab 3.0 · 3 步极速上手</h2>
            <p class="panel-sub">完成目录识别、官方查价凭证与过滤语音配置后，直接进入游戏即享全部功能。</p>
          </div>
          <button
            type="button"
            class="win-ctrl-btn"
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
                <strong>腾讯国服重要提示：</strong>国服客户端启用了 ACE 保护，建议<strong>右键以管理员身份运行本助手</strong>，并在 WeGame 设置中<strong>关闭官方 AI 助手快捷键冲突</strong>，确保 Ctrl+D 查价与 Alt+S 市集 100% 灵敏触发。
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
                  onInput={(e) => setGameDir((e.target as HTMLInputElement).value)}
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
                  <span>当前区服 POESESSID 已验证有效并本地加密保存，现在即可直接体验 Ctrl+D 查价与 Alt+S 中文市集！</span>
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
                下一步：选过滤与女声音效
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
                label="同时安装客户端补丁套餐"
                hint="不勾选可稍后在一键安装中心单独安装"
              />
              {installPatch && (
                <SegmentedControl<'standard_full' | 'zh_only' | 'cn_zero_rename_v3'>
                  value={patchPreset}
                  onChange={setPatchPreset}
                  options={[
                    { value: 'standard_full', label: '标准全能（汉化+物价+玩法）' },
                    { value: 'zh_only', label: '纯净汉化' },
                    { value: 'cn_zero_rename_v3', label: '国服零改名查价版' },
                  ]}
                />
              )}
            </div>

            <div class="grid-2">
              <div class="field">
                <div class="field-label">直用掉落过滤档位</div>
                <select
                  class="select"
                  value={filterPreset}
                  onChange={(e) => setFilterPreset((e.target as HTMLSelectElement).value as FilterPresetId)}
                >
                  {FILTER_PRESETS_DEFAULT.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>

              <div class="field">
                <div class="field-label">5 套原创女声音效</div>
                <div style={{ display: 'flex', gap: 6 }}>
                  <select
                    class="select"
                    value={voicePack}
                    onChange={(e) => setVoicePack((e.target as HTMLSelectElement).value)}
                  >
                    {VOICE_PACKS_DEFAULT.map((v) => (
                      <option key={v.id} value={v.id}>
                        {v.name}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    class="btn"
                    title="试听神圣石掉落语音"
                    onClick={() => api.filterAuditionVoiceCue(voicePack, 'poe2lab_divine')}
                  >
                    <IconVolume size={15} /> 试听
                  </button>
                </div>
              </div>
            </div>

            <ToggleSwitch
              checked={enableTicker}
              onChange={setEnableTicker}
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
                    {deployStage || '正在后台部署配置...'}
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

            <div style={{ display: 'flex', justifyContent: 'space-between', gap: 10, marginTop: 6 }}>
              <button type="button" class="btn" onClick={() => setStep(2)} disabled={applying}>
                返回上一步
              </button>
              <button type="button" class="btn btn-primary btn-lg" onClick={finishWizard} disabled={applying}>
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
