import { createContext } from 'preact';
import { useCallback, useContext, useEffect, useState } from 'preact/hooks';
import type { ComponentChildren } from 'preact';
import { api, listenEvent } from '../api/tauri';
import type {
  AppConfig,
  AuthState,
  ExpeditionBoardPlan,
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

export interface AppStoreValue {
  config: AppConfig | null;
  market: MarketUpdatedPayload | null;
  auth: AuthState | null;
  logSnapshot: LogSnapshot | null;
  patchProgress: PatchProgressEvent | null;
  expeditionPlan: ExpeditionBoardPlan | null;
  hotkeyStats: any;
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
  const [config, setConfig] = useState<AppConfig | null>(null);
  const [market, setMarket] = useState<MarketUpdatedPayload | null>(null);
  const [auth, setAuth] = useState<AuthState | null>(null);
  const [logSnapshot, setLogSnapshot] = useState<LogSnapshot | null>(null);
  const [patchProgress, setPatchProgress] = useState<PatchProgressEvent | null>(null);
  const [expeditionPlan, setExpeditionPlan] = useState<ExpeditionBoardPlan | null>(null);
  const [hotkeyStats, setHotkeyStats] = useState<any>(null);
  const [activeNav, setActiveNav] = useState<MainNavId>('oneclick');
  const [workshopTab, setWorkshopTab] = useState<WorkshopSubTabId>('patch');
  const [onboardingOpen, setOnboardingOpen] = useState(false);
  const [loginModalOpen, setLoginModalOpen] = useState(false);
  const [poesessidWaitingRealm, setPoesessidWaitingRealm] = useState<Realm | null>(null);
  const [toasts, setToasts] = useState<ToastMsg[]>([]);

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

  const refreshMarket = useCallback(
    async (manual = true) => {
      try {
        const res = await api.syncMarketNow(manual);
        if (res?.ok === false && res?.error) {
          pushToast(res.error, 'err');
        } else if (res?.snapshot) {
          setMarket(res.snapshot);
          if (manual) pushToast('行情数据已更新至最新！', 'ok');
        } else {
          const snap = await api.getMarketSnapshot();
          setMarket(snap);
        }
      } catch (err: any) {
        pushToast(`行情刷新失败：${String(err)}`, 'err');
      }
    },
    [pushToast],
  );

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

  useEffect(() => {
    let mounted = true;
    // Hydrate each startup IPC independently so no single slow I/O blocks initial UI paint!
    api
      .getConfig()
      .then((cfg) => {
        if (!mounted) return;
        setConfig(cfg);
        if (cfg && !cfg.onboarding_completed) {
          setOnboardingOpen(true);
        }
      })
      .catch(() => {});
    api.getMarketSnapshot().then((mkt) => mounted && setMarket(mkt)).catch(() => {});
    api.authGetCached().then((cachedAuth) => mounted && setAuth(cachedAuth)).catch(() => {});
    api.getLogSnapshot().then((logs) => mounted && setLogSnapshot(logs)).catch(() => {});
    api.getHotkeyStats().then((hk) => mounted && setHotkeyStats(hk)).catch(() => {});
    api.authRefreshMe().then((st) => mounted && setAuth(st)).catch(() => {});

    const unlisteners: Array<() => void> = [];
    const bind = async <T,>(evt: string, fn: (p: T) => void) => {
      const un = await listenEvent<T>(evt, fn);
      unlisteners.push(un);
    };

    bind<AppConfig>('config-updated', (next) => setConfig(next));
    bind<MarketUpdatedPayload>('market-updated', (next) => setMarket(next));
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
    bind<LogSnapshot>('log-snapshot', (snap) => setLogSnapshot(snap));
    bind<any>('trade-whisper', (w) => {
      if (w?.sender) {
        pushToast(`收到交易密语 @${w.sender}: ${w.item || w.message}`, 'info');
      }
    });
    bind<PatchProgressEvent>('patch-progress', (p) => setPatchProgress(p));
    bind<any>('expedition-result', (ev) => {
      const plan = ev?.plan ?? ev;
      if (plan && Array.isArray(plan.decisions)) setExpeditionPlan(plan);
    });
    bind<any>('hud-lock-changed', (ev) => {
      pushToast(ev?.locked ? '刷图 HUD 已锁定为鼠标穿透' : '刷图 HUD 已解锁，可拖动位置', 'info');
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
      window.removeEventListener('keydown', onKeyDown);
      unlisteners.forEach((u) => u());
    };
  }, [openAffixEncyclopedia, pushToast]);

  return (
    <AppStoreCtx.Provider
      value={{
        config,
        market,
        auth,
        logSnapshot,
        patchProgress,
        expeditionPlan,
        hotkeyStats,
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
