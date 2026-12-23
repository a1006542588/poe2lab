import { api } from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { SegmentedControl } from './UiKit';
import {
  IconBook,
  IconClose,
  IconCompass,
  IconEyeOff,
  IconKey,
  IconMaximize,
  IconMinimize,
  IconSearch,
  IconUser,
} from './Icons';
import type { Realm } from '../types/ipc';

export function TopBar() {
  const {
    appVersion,
    config,
    market,
    auth,
    updateInfo,
    checkingUpdate,
    poesessidWaitingRealm,
    startOneClickPoesessid,
    patchConfig,
    setOnboardingOpen,
    setLoginModalOpen,
    setUpdateModalOpen,
    checkForUpdates,
    openAffixEncyclopedia,
    pushToast,
  } = useAppStore();

  const realm: Realm = (config?.realm === 'cn' ? 'cn' : 'global');
  const activeCookie = realm === 'cn' ? config?.cn_poesessid : config?.global_poesessid;
  const hasCookie = Boolean(activeCookie && activeCookie.trim().length >= 16);

  const d2e = market?.d2e ?? (realm === 'cn' ? 210 : 186);
  const d2c = market?.d2c ?? (realm === 'cn' ? 70 : 62);
  const c2e = d2c > 0 ? (d2e / d2c).toFixed(1) : '3.0';

  const username = auth?.authenticated ? auth.user?.username || config?.auth_username : '';
  const textQuota = auth?.quota?.text_remaining ?? 0;
  const visionQuota = auth?.quota?.vision_remaining ?? 0;

  const handleRealmChange = async (nextRealm: Realm) => {
    if (nextRealm === realm) return;
    await patchConfig({ realm: nextRealm });
    pushToast(`已切换至${nextRealm === 'cn' ? '腾讯国服 (CN)' : '国际服 (Global)'}`, 'ok');
  };

  return (
    <header class="topbar" data-tauri-drag-region>
      <div class="topbar-left" data-tauri-drag-region>
        <div class="brand-mark" data-tauri-drag-region>
          <div class="brand-emblem">P2</div>
          <div class="brand-title">
            PoE2 Lab<span class="brand-ver">3.0</span>
          </div>
        </div>

        <SegmentedControl<Realm>
          value={realm}
          onChange={handleRealmChange}
          options={[
            { value: 'global', label: '国际服 Global' },
            { value: 'cn', label: '腾讯国服 CN' },
          ]}
        />
      </div>

      <div class="topbar-center" data-tauri-drag-region>
        <button
          type="button"
          class={`top-pill ${username ? 'gold' : ''}`}
          onClick={() => setLoginModalOpen(true)}
          title="登录流放实验室账号同步云端配置与 AI 额度"
        >
          <IconUser size={13} />
          {username ? (
            <span class="tabular">
              {username} · AI {textQuota}/{visionQuota}
            </span>
          ) : (
            <span>登录账号</span>
          )}
        </button>

        <button
          type="button"
          class={`top-pill ${hasCookie ? 'ok' : 'warn'}`}
          onClick={() => startOneClickPoesessid(realm)}
          title={hasCookie ? 'POESESSID 已就绪，点击可重新一键登录刷新' : '点击打开官方市集窗口自动提取 POESESSID'}
        >
          <span class={`dot ${hasCookie ? 'dot-ok' : 'dot-warn'}`} />
          <IconKey size={13} />
          <span>
            {poesessidWaitingRealm === realm
              ? '等待登录捕获中...'
              : hasCookie
              ? 'POESESSID 已绑定'
              : '一键绑定 POESESSID'}
          </span>
        </button>

        <button
          type="button"
          class="top-pill tabular"
          onClick={() => api.toggleOverlayWindow('watchlist_overlay')}
          title="点击打开/隐藏多物品实时行情看板 (Alt+M)"
        >
          <span style={{ color: 'var(--gold)' }}>1D = {Math.round(d2e)}E</span>
          <span style={{ opacity: 0.45 }}>·</span>
          <span style={{ color: 'var(--cyan)' }}>1C = {c2e}E</span>
        </button>
      </div>

      <div class="topbar-right">
        <button
          type="button"
          class="top-pill"
          onClick={() => api.toggleOverlayWindow('market_overlay')}
          title="呼出游戏内中文市集浮窗 (Alt+S)"
        >
          <IconSearch size={13} />
          <span>Alt+S 市集</span>
        </button>

        <button
          type="button"
          class="top-pill"
          onClick={openAffixEncyclopedia}
          title="打开 PoE2 1.0 离线词缀与权重百科 (Ctrl+K)"
        >
          <IconBook size={13} />
          <span>Ctrl+K 词缀</span>
        </button>

        <button
          type="button"
          class="top-pill"
          onClick={() => setOnboardingOpen(true)}
          title="重新打开 3 步新手配置向导"
        >
          <IconCompass size={13} />
          <span>新手引导</span>
        </button>

        <button
          type="button"
          class={`top-pill ${updateInfo?.has_update ? 'gold' : ''}`}
          style={
            updateInfo?.has_update
              ? { borderColor: 'var(--gold)', color: 'var(--gold)', fontWeight: 700 }
              : undefined
          }
          onClick={() => {
            setUpdateModalOpen(true);
            checkForUpdates(true);
          }}
          title={
            updateInfo?.has_update
              ? `发现新版本 v${updateInfo.latest_version}，点击一键自动升级`
              : `当前版本 v${appVersion}，点击检查更新`
          }
        >
          {updateInfo?.has_update && <span class="dot dot-ok" />}
          <span>
            {checkingUpdate
              ? '检测更新...'
              : updateInfo?.has_update
              ? `⬆ 升级 v${updateInfo.latest_version}`
              : `v${appVersion} 更新`}
          </span>
        </button>

        <div class="win-ctrl-group">
          <button
            type="button"
            class="win-ctrl-btn"
            title="最小化"
            onClick={() => api.windowControl('minimize')}
          >
            <IconMinimize size={13} />
          </button>
          <button
            type="button"
            class="win-ctrl-btn"
            title="最大化 / 还原"
            onClick={() => api.windowControl('maximize')}
          >
            <IconMaximize size={12} />
          </button>
          <button
            type="button"
            class="win-ctrl-btn"
            title="隐藏到系统托盘回游戏 (F9 随时呼出)"
            onClick={() => api.windowControl('hide')}
          >
            <IconEyeOff size={13} />
          </button>
          <button
            type="button"
            class="win-ctrl-btn close"
            title="退出程序"
            onClick={() => api.windowControl('close')}
          >
            <IconClose size={13} />
          </button>
        </div>
      </div>
    </header>
  );
}
