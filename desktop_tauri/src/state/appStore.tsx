import { createContext } from 'preact';
import { useCallback, useContext, useEffect, useRef, useState } from 'preact/hooks';
import type { ComponentChildren } from 'preact';
import { api, listenEvent } from '../api/tauri';
import { useRealmMarket } from './realmMarket';
import { mergeLogSnapshot } from '../pages/assistant/farmDisplay';
import type {
  AppConfig,
  AuthState,
  ExpeditionBoardPlan,
  HotkeyStats,
  LogSnapshot,
  MarketUpdatedPayload,
  PatchProgressEvent,
  PoesessidCapturedEvent,
  Realm,
} from '../types/ipc';

export type MainNavId = 'oneclick' | 'assistant' | 'workshop' | 'community' | 'settings';
export type WorkshopSubTabId = 'patch' | 'filter' | 'font' | 'vfx' | 'prices' | 'affix';

export interface ToastMsg {
  id: number;
  kind: 'info' | 'ok' | 'err';
  text: string;
}

export interface UpdateProgressEvent {
  stage: string;
  percent: number;
  downloaded_mb: number;
  total_mb: number;
  message: string;
}

export interface ManifestCheckState {
  ok: boolean;
  not_modified?: boolean;
  current_version: string;
  latest_version: string;
  has_update: boolean;
  manifest?: any;
  etag?: string | null;
  error?: string | null;
}

export interface AppStoreValue {
  appVersion: string;
  config: AppConfig | null;
  market: MarketUpdatedPayload | null;
  auth: AuthState | null;
  logSnapshot: LogSnapshot | null;
  patchProgress: PatchProgressEvent | null;
  expeditionPlan: ExpeditionBoardPlan | null;
  hotkeyStats: HotkeyStats | null;
  refreshHotkeys: () => Promise<void>;
  updateInfo: ManifestCheckState | null;
  checkingUpdate: boolean;
  updatingApp: boolean;
  updateProgress: UpdateProgressEvent | null;
  updateModalOpen: boolean;
  setUpdateModalOpen: (open: boolean) => void;
  checkForUpdates: (manual?: boolean) => Promise<ManifestCheckState | null>;
  startOneClickUpdate: () => Promise<void>;
  activeNav: MainNavId;
  setActiveNav: (nav: MainNavId) => void;
  workshopTab: WorkshopSubTabId;
  setWorkshopTab: (tab: WorkshopSubTabId) => void;
  onboardingOpen: boolean;
  setOnboardingOpen: (open: boolean) => void;
  loginModalOpen: boolean;
  setLoginModalOpen: (open: boolean) => void;
  poesessidWaitingRealm: Realm | null;
  startOneClickPoesessid: (realm: Realm) => Promise<void>;
  cancelOneClickPoesessid: () => Promise<void>;
  patchConfig: (patch: Record<string, any>) => Promise<AppConfig | null>;
  refreshingMarket: boolean;
  refreshMarket: (manual?: boolean) => Promise<void>;
  refreshAuth: () => Promise<void>;
  toasts: ToastMsg[];
  pushToast: (text: string, kind?: 'info' | 'ok' | 'err') => void;
  dismissToast: (id: number) => void;
  openAffixEncyclopedia: () => void;
}

const AppStoreCtx = createContext<AppStoreValue | null>(null);

let toastSeq = 1;

export function AppStoreProvider({ children }: { children: ComponentChildren }) {
  const [appVersion, setAppVersion] = useState('3.2.2');
  const [config, setConfig] = useState<AppConfig | null>(null);
  const { market, refresh, refreshing: refreshingMarket } = useRealmMarket(config?.realm);
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [logSnapshot, setLogSnapshot] = useState<LogSnapshot | null>(null);
  const [patchProgress, setPatchProgress] = useState<PatchProgressEvent | null>(null);
  const [expeditionPlan, setExpeditionPlan] = useState<ExpeditionBoardPlan | null>(null);
  const [hotkeyStats, setHotkeyStats] = useState<HotkeyStats | null>(null);
  const hotkeyRequest = useRef(0);
  const [updateInfo, setUpdateInfo] = useState<ManifestCheckState | null>(null);
  const [checkingUpdate, setCheckingUpdate] = useState(false);
  const [updatingApp, setUpdatingApp] = useState(false);
  const [updateProgress, setUpdateProgress] = useState<UpdateProgressEvent | null>(null);
  const [updateModalOpen, setUpdateModalOpen] = useState(false);
  const [activeNav, setActiveNav] = useState<MainNavId>('oneclick');
  const [workshopTab, setWorkshopTab] = useState<WorkshopSubTabId>('patch');
  const [onboardingOpen, setOnboardingOpen] = useState(false);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [poesessidWaitingRealm, setPoesessidWaitingRealm] = useState<Realm | null>(null);
  const [toasts, setToasts] = useState<ToastMsg[]>([]);

  const refreshHotkeys = useCallback(async () => {
    const request = ++hotkeyRequest.current;
    const stats = await api.getHotkeyStats().catch(() => null);
    if (hotkeyRequest.current === request) setHotkeyStats(stats);
  }, []);

  const bindings = JSON.stringify(config?.hotkeys);
  useEffect(() => {
    if (!config) return;
    let checking = false;
    const check = () => {
      if (checking || document.hidden) return;
      checking = true;
      void refreshHotkeys().finally(() => { checking = false; });
    };
    check();
    // Registration can change while the user switches to the game and back.
    // Only poll the visible diagnostics page, not overlays or background tabs.
    const timer = activeNav === 'settings' ? window.setInterval(check, 2500) : undefined;
    document.addEventListener('visibilitychange', check);
    window.addEventListener('focus', check);
    return () => {
      ++hotkeyRequest.current;
      if (timer != null) window.clearInterval(timer);
      document.removeEventListener('visibilitychange', check);
      window.removeEventListener('focus', check);
    };
  }, [activeNav, config?.realm, config?.hotkeys_enabled, config?.hotkeys_game_only,
    config?.cn_system_hotkeys, config?.cn_copy_action, bindings, refreshHotkeys]);

  const dismissToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const pushToast = useCallback((text: string, kind: 'info' | 'ok' | 'err' = 'info') => {
    const id = toastSeq++;
    setToasts((prev) => [...prev.slice(-3), { id, kind, text }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4200);
  }, []);

  const patchConfig = useCallback(
    async (patch: Record<string, any>) => {
      try {
        const next = await api.updateConfig(patch);
        setConfig(next);
        return next;
      } catch (err: any) {
        pushToast(`保存配置失败：${String(err)}`, 'err');
        return null;
      }
    },
    [pushToast],
  );

  const refreshMarket = useCallback(async (manual = true) => {
    const message = await refresh(manual);
    if (message && (manual || message.kind === 'err')) pushToast(message.text, message.kind);
  }, [refresh, pushToast]);

  const refreshAuth = useCallback(async () => {
    try {
      const st = await api.authRefreshMe();
      setAuth(st);
    } catch {
      // ignore offline
    }
  }, []);

  const startOneClickPoesessid = useCallback(
    async (realm: Realm) => {
      setPoesessidWaitingRealm(realm);
      try {
        await api.openPoesessidLoginWindow(realm);
        pushToast(
          realm === 'cn'
            ? '已弹出腾讯国服官方市集窗口，扫码登录后将自动提取 POESESSID！'
            : '已弹出国际服官方市集窗口，登录成功后将自动提取并关闭窗口！',
          'info',
        );
      } catch (err: any) {
        setPoesessidWaitingRealm(null);
        pushToast(`打开官方登录窗失败：${String(err)}`, 'err');
      }
    },
    [pushToast],
  );

  const cancelOneClickPoesessid = useCallback(async () => {
    await api.cancelPoesessidLogin();
    setPoesessidWaitingRealm(null);
  }, []);

  const openAffixEncyclopedia = useCallback(() => {
    setActiveNav('workshop');
    setWorkshopTab('affix');
  }, []);

  const checkForUpdates = useCallback(
    async (manual = true): Promise<ManifestCheckState | null> => {
      setCheckingUpdate(true);
      try {
        const res: ManifestCheckState = await api.checkDesktopManifest(manual);
        setUpdateInfo(res);
        if (res?.current_version) setAppVersion(res.current_version);
        if (!res?.ok) {
          if (manual) pushToast(res?.error || '检查更新失败，请检查网络连接', 'err');
        } else if (res.has_update) {
          pushToast(
            `发现新版本 v${res.latest_version}（当前 v${res.current_version}），点击顶部或左下角即可一键升级！`,
            'ok',
          );
        } else if (manual) {
          pushToast(`当前已是最新版本 v${res.current_version}`, 'ok');
        }
        return res;
      } catch (err: any) {
        const fallback: ManifestCheckState = {
          ok: false,
          current_version: appVersion,
          latest_version: appVersion,
          has_update: false,
          error: String(err),
        };
        setUpdateInfo(fallback);
        if (manual) pushToast(`检查更新失败：${String(err)}`, 'err');
        return fallback;
      } finally {
        setCheckingUpdate(false);
      }
    },
    [appVersion, pushToast],
  );

  const startOneClickUpdate = useCallback(async () => {
    setUpdatingApp(true);
    setUpdateProgress({
      stage: 'checking',
      percent: 3,
      downloaded_mb: 0,
      total_mb: 0,
      message: '正在准备下载官方升级包...',
    });
    try {
      const res = await api.downloadAndInstallUpdate();
      pushToast(res?.message || '安装包校验通过，正在自动升级重启...', 'ok');
    } catch (err: any) {
      pushToast(`自动升级失败：${String(err)}`, 'err');
      setUpdatingApp(false);
    }
  }, [pushToast]);

  useEffect(() => {
    let mounted = true;
    // Hydrate each startup IPC independently so no single slow I/O blocks initial UI paint!
    api
      .getConfig()
      .then((cfg) => {
        if (!mounted) return;
        setConfig((current) => current ?? cfg);
        if (cfg && !cfg.onboarding_completed) {
          setOnboardingOpen(true);
        }
      })
      .catch(() => {});
    api.authGetCached().then((cachedAuth) => mounted && setAuth(cachedAuth)).catch(() => {});
    let latestLog: LogSnapshot | null = null;
    let loadingLog = false;
    const updateLog = (snap: LogSnapshot) => {
      if (!mounted || (latestLog && snap.sampled_at < latestLog.sampled_at)) return;
      const merged = mergeLogSnapshot(latestLog, snap);
      if (!merged) {
        requestLog();
        return;
      }
      latestLog = merged;
      setLogSnapshot(merged);
    };
    const requestLog = () => {
      if (loadingLog) return;
      loadingLog = true;
      api.getLogSnapshot().then(updateLog).catch(() => {}).finally(() => { loadingLog = false; });
    };
    api.getAppInfo().then((info) => mounted && info?.version && setAppVersion(info.version)).catch(() => {});
    api.authRefreshMe().then((st) => mounted && setAuth(st)).catch(() => {});

    // Silent background update check 2.2s after launch so users immediately see an update pill!
    const updateTimer = window.setTimeout(() => {
      if (!mounted) return;
      api
        .checkDesktopManifest(false)
        .then((res: ManifestCheckState) => {
          if (!mounted) return;
          setUpdateInfo(res);
          if (res?.ok && res?.has_update) {
            pushToast(`发现新版本 v${res.latest_version}，点击顶部或左下角即可一键升级！`, 'ok');
          }
        })
        .catch(() => {});
    }, 2200);

    const unlisteners: Array<() => void> = [];
    const bind = async <T,>(evt: string, fn: (p: T) => void) => {
      const un = await listenEvent<T>(evt, fn);
      unlisteners.push(un);
    };

    bind<AppConfig>('config-updated', (next) => setConfig(next));
    bind<PoesessidCapturedEvent>('poesessid-captured', async (ev) => {
      setPoesessidWaitingRealm(null);
      pushToast(
        `${ev.realm === 'cn' ? '国服' : '国际服'} POESESSID 已自动捕获 (${ev.masked})：${ev.message}`,
        ev.valid ? 'ok' : 'info',
      );
      const latestCfg = await api.getConfig();
      setConfig(latestCfg);
    });
    bind('poesessid-login-cancelled', () => {
      setPoesessidWaitingRealm(null);
      pushToast('已取消官方市集登录提取。', 'info');
    });
    void bind<LogSnapshot>('log-snapshot', updateLog).finally(requestLog);
    bind<any>('trade-whisper', (w) => {
      if (w?.sender) {
        pushToast(`收到交易密语 @${w.sender}: ${w.item || w.message}`, 'info');
      }
    });
    bind<PatchProgressEvent>('patch-progress', (p) => setPatchProgress(p));
    bind<UpdateProgressEvent>('update-progress', (p) => setUpdateProgress(p));
    bind<any>('expedition-result', (ev) => {
      const plan = ev?.plan ?? ev;
      if (plan && Array.isArray(plan.decisions)) setExpeditionPlan(plan);
    });
    bind<any>('hud-lock-changed', (ev) => {
      pushToast(ev?.locked ? '刷图 HUD 已锁定为鼠标穿透' : '刷图 HUD 已解锁，可拖动位置', 'info');
    });
    bind<string>('hotkey-error', message => {
      if (message) pushToast(message, 'err');
    });
    bind<any>('hotkey-triggered', (ev) => {
      if (ev?.action === 'expedition_overlay') {
        setActiveNav('assistant');
      }
    });

    const onKeyDown = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        openAffixEncyclopedia();
      }
    };
    window.addEventListener('keydown', onKeyDown);

    return () => {
      mounted = false;
      window.clearTimeout(updateTimer);
      window.removeEventListener('keydown', onKeyDown);
      unlisteners.forEach((u) => u());
    };
  }, [openAffixEncyclopedia, pushToast]);

  return (
    <AppStoreCtx.Provider
      value={{
        appVersion,
        config,
        market,
        auth,
        logSnapshot,
        patchProgress,
        expeditionPlan,
        hotkeyStats,
        refreshHotkeys,
        updateInfo,
        checkingUpdate,
        updatingApp,
        updateProgress,
        updateModalOpen,
        setUpdateModalOpen,
        checkForUpdates,
        startOneClickUpdate,
        activeNav,
        setActiveNav,
        workshopTab,
        setWorkshopTab,
        onboardingOpen,
        setOnboardingOpen,
        loginModalOpen,
        setLoginModalOpen,
        poesessidWaitingRealm,
        startOneClickPoesessid,
        cancelOneClickPoesessid,
        patchConfig,
        refreshMarket,
        refreshingMarket,
        refreshAuth,
        toasts,
        pushToast,
        dismissToast,
        openAffixEncyclopedia,
      }}
    >
      {children}
    </AppStoreCtx.Provider>
  );
}

export function useAppStore(): AppStoreValue {
  const ctx = useContext(AppStoreCtx);
  if (!ctx) throw new Error('useAppStore must be used inside AppStoreProvider');
  return ctx;
}
