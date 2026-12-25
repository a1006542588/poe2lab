import { lazy, Suspense } from 'preact/compat';
import { AppStoreProvider, useAppStore, type MainNavId } from './state/appStore';
import { hotkeyStatus } from './state/hotkeys';
import { TopBar } from './components/TopBar';
import { OnboardingWizard } from './components/OnboardingWizard';
import { LoginModal } from './components/LoginModal';
import { UpdateModal } from './components/UpdateModal';
import { ToastHost } from './components/UiKit';
import { IconGlobe, IconRocket, IconSettings, IconSwords, IconWrench } from './components/Icons';
import { OneClickCenterPage } from './pages/OneClickCenterPage';

// Lazy-loaded pages & standalone overlays so every window boots in <30ms with minimal JS!
const AssistantHubPage = lazy(() =>
  import('./pages/AssistantHubPage').then((m) => ({ default: m.AssistantHubPage })),
);
const WorkshopPage = lazy(() =>
  import('./pages/WorkshopPage').then((m) => ({ default: m.WorkshopPage })),
);
const CommunityPage = lazy(() =>
  import('./pages/CommunityPage').then((m) => ({ default: m.CommunityPage })),
);
const SettingsPage = lazy(() =>
  import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })),
);

const TickerOverlay = lazy(() =>
  import('./overlays/TickerOverlay').then((m) => ({ default: m.TickerOverlay })),
);
const WatchlistOverlay = lazy(() =>
  import('./overlays/WatchlistOverlay').then((m) => ({ default: m.WatchlistOverlay })),
);
const ExpeditionOverlay = lazy(() =>
  import('./overlays/ExpeditionOverlay').then((m) => ({ default: m.ExpeditionOverlay })),
);
const PricePopupOverlay = lazy(() =>
  import('./overlays/PricePopupOverlay').then((m) => ({ default: m.PricePopupOverlay })),
);
const MarketOverlay = lazy(() =>
  import('./overlays/MarketOverlay').then((m) => ({ default: m.MarketOverlay })),
);
const HudOverlay = lazy(() =>
  import('./overlays/HudOverlay').then((m) => ({ default: m.HudOverlay })),
);

const NAV_ITEMS: Array<{
  id: MainNavId;
  label: string;
  sub: string;
  icon: (active: boolean) => any;
}> = [
  {
    id: 'oneclick',
    label: '一键安装中心',
    sub: '补丁 · 过滤女声 · 稳帧',
    icon: (a) => <IconRocket size={16} color={a ? 'var(--gold)' : 'currentColor'} />,
  },
  {
    id: 'assistant',
    label: '游戏内助手',
    sub: '物价浮窗 · 炸坟 · 刷图',
    icon: (a) => <IconSwords size={16} color={a ? 'var(--gold)' : 'currentColor'} />,
  },
  {
    id: 'workshop',
    label: '进阶自定义工坊',
    sub: '6 大极客精细工坊',
    icon: (a) => <IconWrench size={16} color={a ? 'var(--gold)' : 'currentColor'} />,
  },
  {
    id: 'community',
    label: '社区广场',
    sub: '一键导入 · 共建分享',
    icon: (a) => <IconGlobe size={16} color={a ? 'var(--gold)' : 'currentColor'} />,
  },
  {
    id: 'settings',
    label: '账号 · 凭证 · 设置',
    sub: '一键登录 · 热键 · 排障',
    icon: (a) => <IconSettings size={16} color={a ? 'var(--gold)' : 'currentColor'} />,
  },
];

function MainWorkstation() {
  const {
    appVersion,
    activeNav,
    setActiveNav,
    config,
    hotkeyStats,
    logSnapshot,
    updateInfo,
    checkingUpdate,
    setUpdateModalOpen,
    checkForUpdates,
    toasts,
    dismissToast,
  } = useAppStore();
  const hotkeys = hotkeyStatus(config, hotkeyStats);

  return (
    <div class="app-shell">
      <TopBar />
      <div class="app-body">
        <aside class="sidebar">
          <nav class="nav-list" aria-label="主导航">
            {NAV_ITEMS.map((item) => {
              const active = activeNav === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  class={`nav-item ${active ? 'active' : ''}`}
                  onClick={() => setActiveNav(item.id)}
                >
                  {item.icon(active)}
                  <span style={{ minWidth: 0 }}>
                    <span>{item.label}</span>
                    <span class="nav-item-sub">{item.sub}</span>
                  </span>
                </button>
              );
            })}
          </nav>

          <div class="sidebar-footer">
            <div class="sidebar-status-row">
              <span>{hotkeys.system ? '系统热键' : '原生热键'}</span>
              <span title={hotkeys.detail} style={{ color: hotkeys.ready ? 'var(--emerald)' : 'var(--amber)', fontWeight: 600 }}>
                {hotkeys.label}
              </span>
            </div>
            <div class="sidebar-status-row">
              <span>游戏日志监控</span>
              <span style={{ color: logSnapshot?.watching ? 'var(--emerald)' : 'var(--text-3)', fontWeight: 600 }}>
                {logSnapshot?.watching ? '监听中' : '未连接'}
              </span>
            </div>
            <button
              type="button"
              class={`btn btn-sm ${updateInfo?.has_update ? 'btn-primary' : ''}`}
              style={{ width: '100%', marginTop: 4, justifyContent: 'space-between', padding: '6px 10px' }}
              onClick={() => {
                setUpdateModalOpen(true);
                checkForUpdates(true);
              }}
            >
              <span class="mono" style={{ fontSize: 11.5 }}>v{appVersion}</span>
              <span style={{ fontSize: 11.5, fontWeight: 600 }}>
                {checkingUpdate
                  ? '检测中...'
                  : updateInfo?.has_update
                  ? `⬆ 升级 v${updateInfo.latest_version}`
                  : '检查一键更新'}
              </span>
            </button>
            <div style={{ padding: '2px 6px', fontSize: 11, color: 'var(--text-3)' }}>
              左键点击托盘图标呼出主窗口
            </div>
          </div>
        </aside>

        <main class="main-stage">
          <Suspense fallback={<div class="stage-inner"><div class="notice">正在加载模块...</div></div>}>
            {activeNav === 'oneclick' && <OneClickCenterPage />}
            {activeNav === 'assistant' && <AssistantHubPage />}
            {activeNav === 'workshop' && <WorkshopPage />}
            {activeNav === 'community' && <CommunityPage />}
            {activeNav === 'settings' && <SettingsPage />}
          </Suspense>
        </main>
      </div>

      <OnboardingWizard />
      <LoginModal />
      <UpdateModal />
      <ToastHost toasts={toasts} onDismiss={dismissToast} />
    </div>
  );
}

export function App() {
  const winType = new URLSearchParams(window.location.search).get('window');

  switch (winType) {
    case 'ticker_overlay':
      return <Suspense fallback={null}><TickerOverlay /></Suspense>;
    case 'watchlist_overlay':
      return <Suspense fallback={null}><WatchlistOverlay /></Suspense>;
    case 'expedition_overlay':
      return <Suspense fallback={null}><ExpeditionOverlay /></Suspense>;
    case 'price_popup':
      return <Suspense fallback={null}><PricePopupOverlay /></Suspense>;
    case 'market_overlay':
      return <Suspense fallback={null}><MarketOverlay /></Suspense>;
    case 'hud_overlay':
      return <Suspense fallback={null}><HudOverlay /></Suspense>;
    case 'main':
    case null:
    case '':
    default:
      return (
        <AppStoreProvider>
          <MainWorkstation />
        </AppStoreProvider>
      );
  }
}
