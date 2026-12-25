import { useEffect, useRef, useState } from 'preact/hooks';
import { api } from '../api/tauri';
import { useAppStore } from '../state/appStore';
import { copyAction, hotkeyStatus, shortcut, type Hotkey } from '../state/hotkeys';
import { hasRates, marketInfo } from '../state/realmMarket';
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
import type { OverlayLabel, Realm } from '../types/ipc';

const QUICK_HOTKEYS: Array<{
  key: Hotkey;
  label: string;
  desc: string;
  overlay?: OverlayLabel;
  cmd?: string;
}> = [
  { key: 'price_check', label: '悬停极速查价', desc: '鼠标指装备按快捷键，秒查实时行情与均价', overlay: 'price_popup' },
  { key: 'stash_scan', label: '刷图记账', desc: '悬停预览单件物品，确认后才入账' },
  { key: 'market_search', label: '游戏内中文市集', desc: '零注入直连官方市集，纯中文筛选词缀', overlay: 'market_overlay' },
  { key: 'watchlist_toggle', label: '多物品行情看板', desc: '实时追踪通货、预兆、碑牌涨跌与改价', overlay: 'watchlist_overlay' },
  { key: 'map_hud', label: '透明刷图计时 HUD', desc: '实时显示单图计时、场均速度与收益', overlay: 'hud_overlay' },
  { key: 'expedition_overlay', label: '炸坟最优引爆助手', desc: '自动识别并标出 ①②③ 最优顺序与红牌避雷', overlay: 'expedition_overlay' },
  { key: 'hud_lock', label: '锁定/解锁穿透', desc: '切换透明浮窗鼠标穿透，防止刷图误触' },
  { key: 'hideout', label: '一键回藏身处', desc: '游戏内自动发送 /hideout', cmd: '/hideout' },
  { key: 'reload_filter', label: '一键重载过滤', desc: '游戏内自动发送 /reloaditemfilter', cmd: '/reloaditemfilter' },
  { key: 'toggle_show', label: '隐藏/呼出主窗口', desc: '主窗口在前台时收起，否则呼出；桌面可点托盘图标' },
];

export function TopBar() {
  const {
    appVersion,
    config,
    market,
    auth,
    hotkeyStats,
    updateInfo,
    checkingUpdate,
    poesessidWaitingRealm,
    startOneClickPoesessid,
    patchConfig,
    setActiveNav,
    setOnboardingOpen,
    setLoginModalOpen,
    setUpdateModalOpen,
    checkForUpdates,
    openAffixEncyclopedia,
    pushToast,
  } = useAppStore();

  const [hkOpen, setHkOpen] = useState(false);
  const hkWrapRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!hkOpen) return;
    const onDown = (e: MouseEvent) => {
      if (hkWrapRef.current && !hkWrapRef.current.contains(e.target as Node)) {
        setHkOpen(false);
      }
    };
    window.addEventListener('mousedown', onDown);
    return () => window.removeEventListener('mousedown', onDown);
  }, [hkOpen]);

  const realm: Realm = (config?.realm === 'cn' ? 'cn' : 'global');
  const activeCookie = realm === 'cn' ? config?.cn_poesessid : config?.global_poesessid;
  const hasCookie = Boolean(activeCookie && activeCookie.trim().length >= 16);
  const hotkeys = hotkeyStatus(config, hotkeyStats);
  const copy = copyAction(config);

  const username = auth?.authenticated ? auth.user?.username || config?.auth_username : '';
  const textQuota = auth?.quota?.text_remaining ?? 0;
  const visionQuota = auth?.quota?.vision_remaining ?? 0;

  const handleRealmChange = async (nextRealm: Realm) => {
    if (nextRealm === realm) return;
    const saved = await patchConfig({ realm: nextRealm });
    if (saved?.realm === nextRealm) pushToast(`已切换至${nextRealm === 'cn' ? '腾讯国服' : '国际服'}`, 'ok');
  };

  return (
    <header class="topbar" data-tauri-drag-region>
      <div class="topbar-left" data-tauri-drag-region>
        <div class="brand-mark" data-tauri-drag-region>
          <div class="brand-emblem">流</div>
          <div class="brand-title">
            流放实验室<span class="brand-ver">3.2.3</span>
          </div>
        </div>

        <SegmentedControl<Realm>
          value={realm}
          onChange={handleRealmChange}
          options={[
            { value: 'global', label: '国际服' },
            { value: 'cn', label: '腾讯国服' },
          ]}
        />
      </div>

      <div class="topbar-center" data-tauri-drag-region>
        <button
          type="button"
          class={`top-pill ${username ? 'gold' : ''}`}
          onClick={() => setLoginModalOpen(true)}
          title={
            username
              ? `已登录 ${username} · AI 额度 ${textQuota} 文字 / ${visionQuota} 识图`
              : '登录流放实验室账号同步云端配置与 AI 额度'
          }
        >
          <IconUser size={12} />
          <span class="tabular" style={{ maxWidth: 96, overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {username ? username : '登录'}
          </span>
        </button>

        <button
          type="button"
          class={`top-pill ${hasCookie ? 'ok' : 'warn'}`}
          onClick={() => startOneClickPoesessid(realm)}
          title={
            hasCookie
              ? '官方市集查价凭证 (POESESSID) 已就绪，点击可重新一键登录刷新'
              : '点击打开官方市集窗口自动提取查价凭证 (POESESSID)'
          }
        >
          <span class={`dot ${hasCookie ? 'dot-ok' : 'dot-warn'}`} />
          <IconKey size={12} />
          <span>
            {poesessidWaitingRealm === realm
              ? '捕获中...'
              : hasCookie
              ? '凭证已绑'
              : '绑定凭证'}
          </span>
        </button>

        <button
          type="button"
          class="top-pill tabular"
          onClick={() => api.toggleOverlayWindow('watchlist_overlay')}
          title={`${marketInfo(market)} · 点击打开/隐藏多物品行情看板 (${shortcut(config, 'watchlist_toggle') || '快捷键已禁用'})`}
        >
          {hasRates(market) ? <>
            {market.stale && <span>旧缓存</span>}
            <span style={{ color: 'var(--gold)' }}>1神={Math.round(market.d2e)}崇</span>
            <span style={{ opacity: 0.4 }}>·</span>
            <span style={{ color: 'var(--cyan)' }}>1混={(market.d2e / market.d2c).toFixed(1)}崇</span>
          </> : <span>{market ? '暂无汇率' : '读取行情…'}</span>}
        </button>
      </div>

      <div class="topbar-right">
        {/* Prominent Interactive Global Hotkeys Cheat-Sheet Pill */}
        <div ref={hkWrapRef} style={{ position: 'relative', flexShrink: 0 }}>
          <button
            type="button"
            class={`top-pill ${hkOpen ? 'gold' : ''}`}
            style={{
              borderColor: hkOpen ? 'var(--gold)' : 'rgba(230, 184, 106, 0.35)',
              color: 'var(--gold)',
              fontWeight: 600,
            }}
            onClick={() => setHkOpen((v) => !v)}
            title={`查看全部游戏内快捷键 · ${hotkeys.detail}`}
          >
            <span class={`dot ${hotkeys.ready ? 'dot-ok' : 'dot-warn'}`} />
            <span>⌨ 快捷键</span>
          </button>

          {hkOpen && (
            <div
              style={{
                position: 'absolute',
                right: 0,
                top: 'calc(100% + 8px)',
                width: 410,
                maxHeight: 'calc(100vh - 85px)',
                overflowY: 'auto',
                background: 'rgba(13, 16, 23, 0.98)',
                border: '1px solid rgba(230, 184, 106, 0.45)',
                borderRadius: 12,
                boxShadow: '0 18px 46px rgba(0, 0, 0, 0.65)',
                padding: 14,
                zIndex: 9999,
                display: 'flex',
                flexDirection: 'column',
                gap: 10,
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
                <div>
                  <div style={{ fontSize: 13.5, fontWeight: 700, color: 'var(--gold)' }}>
                    游戏内全局快捷键速查
                  </div>
                  <div style={{ fontSize: 11.5, color: 'var(--text-3)' }}>
                    {hotkeys.detail}
                  </div>
                </div>
                <button
                  type="button"
                  class="btn btn-sm"
                  onClick={() => {
                    setHkOpen(false);
                    setActiveNav('settings');
                  }}
                >
                  自定义键位 →
                </button>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 5 }}>
                {QUICK_HOTKEYS.map((item) => {
                  const combo = shortcut(config, item.key) || '已禁用';
                  return (
                    <div
                      key={item.key}
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 8,
                        padding: '6px 9px',
                        borderRadius: 7,
                        background: 'rgba(255,255,255,0.03)',
                        border: '1px solid var(--border-subtle)',
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ fontSize: 12.5, fontWeight: 600, color: 'var(--text-1)' }}>{item.label}</div>
                        <div style={{ fontSize: 11, color: 'var(--text-3)' }}>{item.desc}</div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
                        <kbd
                          class="mono"
                          style={{
                            padding: '2px 7px',
                            borderRadius: 5,
                            fontSize: 11.5,
                            fontWeight: 700,
                            background: 'rgba(230, 184, 106, 0.14)',
                            color: 'var(--gold)',
                            border: '1px solid rgba(230, 184, 106, 0.35)',
                          }}
                        >
                          {combo}
                        </kbd>
                        {item.overlay && (
                          <button
                            type="button"
                            class="btn btn-sm btn-ghost"
                            style={{ padding: '2px 6px', fontSize: 11 }}
                            onClick={() => {
                              api.toggleOverlayWindow(item.overlay!);
                              setHkOpen(false);
                            }}
                          >
                            呼出
                          </button>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>

              {realm === 'cn' && (
                <div class="notice notice-warn" style={{ fontSize: 11.5, padding: '7px 10px' }}>
                  {copy === 'off' ? '可在设置中查看国服热键冲突和 Ctrl+C 联动。'
                    : `国服 Ctrl+C 联动：${copy === 'price' ? '查询市集' : '预览刷图记账'}。`}
                </div>
              )}
            </div>
          )}
        </div>

        <button
          type="button"
          class="top-pill"
          onClick={() => api.toggleOverlayWindow('market_overlay')}
          title={`呼出游戏内中文市集浮窗 (${shortcut(config, 'market_search') || '快捷键已禁用'})`}
        >
          <IconSearch size={12} />
          <span>中文市集</span>
        </button>

        <button
          type="button"
          class="top-pill top-pill-icon"
          onClick={openAffixEncyclopedia}
          title="打开 1.0 离线词缀与权重百科 (Ctrl+K)"
        >
          <IconBook size={13} />
        </button>

        <button
          type="button"
          class="top-pill top-pill-icon"
          onClick={() => setOnboardingOpen(true)}
          title="重新打开 3 步新手配置引导"
        >
          <IconCompass size={13} />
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
              ? '检测中'
              : updateInfo?.has_update
              ? `⬆ v${updateInfo.latest_version}`
              : `v${appVersion}`}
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
            title="隐藏到系统托盘（左键点击托盘图标恢复）"
            onClick={() => api.windowControl('hide').catch((err) => pushToast(`收起主窗口失败：${String(err)}`, 'err'))}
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
