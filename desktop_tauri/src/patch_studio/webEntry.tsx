import { render } from 'preact';
import { useEffect, useMemo, useState } from 'preact/hooks';
import type { PaintedKey } from '../pages/workshop/itemIconOptions';
import { vfxProfile, type VfxPreferences } from '../pages/workshop/vfxPreferences';
import { WEB_FALLBACK_VFX_PRESETS } from './catalog';
import { PatchStudio } from './PatchStudio';
import type { PatchFontConfig, PatchModEntry, PatchStudioAdapter } from './types';

interface WebPatchMountContext {
  getState?: () => any;
  getCatalog?: () => any;
  toast?: (msg: string) => void;
  realm?: 'global' | 'cn';
}

const WEB_PAINTED_ICONS: Record<PaintedKey, string> = {
  waystone_white: '/static/patch_icons/waystone_white.png',
  waystone_yellow: '/static/patch_icons/waystone_yellow.png',
  waystone_red: '/static/patch_icons/waystone_red.png',
  waystone_t16: '/static/patch_icons/waystone_t16.png',
  tablet_breach: '/static/patch_icons/tablet_breach.png',
  tablet_delirium: '/static/patch_icons/tablet_delirium.png',
  tablet_expedition: '/static/patch_icons/tablet_expedition.png',
  tablet_ritual: '/static/patch_icons/tablet_ritual.png',
  tablet_irradiated: '/static/patch_icons/tablet_irradiated.png',
  tablet_overseer: '/static/patch_icons/tablet_overseer.png',
  tablet_abyss: '/static/patch_icons/tablet_abyss.png',
  tablet_temple: '/static/patch_icons/tablet_temple.png',
  uncut_skill_gem: '/static/patch_icons/uncut_skill_gem.png',
  uncut_support_gem: '/static/patch_icons/uncut_support_gem.png',
  uncut_spirit_gem: '/static/patch_icons/uncut_spirit_gem.png',
};

const DEFAULT_WEB_PPO: Record<string, any> = {
  custom_apply_price_labels: true,
  apply_price_labels: true,
  cn_zero_rename_v3: false,
  include_uniques: true,
  price_colors: true,
  include_gear_t1_t3: true,
  gear_color_scheme: 'tier',
  include_alt_colors: true,
  enable_custom_affix_rules: true,
  csd_mode: 'color_and_tag',
  csd_palette: 'native',
  enable_map_hazards: true,
  enable_negative_red_alerts: true,
  enable_sanctum_expedition_chest_monster: true,
  enable_reward_alerts: true,
  enable_foretold_bounty_alerts: true,
  apply_tablet_isolation: true,
  tablet_isolated_mode: true,
  apply_icon_overhaul: true,
  include_icon_overhaul: true,
  icon_show_price: true,
  icon_label_position: 'top',
  include_expedition_runes: true,
  expedition_rune_style: 'banana_art',
  include_minimap_boost: true,
  sailing_style: 'rating',
  include_global_zh: true,
  preserve_base_names: false,
  price_currency_config: {
    enable_d: true,
    enable_c: true,
    enable_e: true,
    d_min_d: 1,
    c_min_c: 3,
    label_d: 'D',
    label_c: 'C',
    label_e: 'E',
    divine_show_in: 'auto',
    style: 'equals_suffix',
    marker: 'tier',
    min_exalted: 0,
  },
  custom_affix_rules: [
    { keyword: '移动速度', label: '移动速度提高 35%', color_hex: '#E6B86A', badge: '★高价值·', min_val: 30 },
  ],
};

const DEFAULT_WEB_FONT: PatchFontConfig = {
  mode: 'preset',
  preset_id: 'chill_round_m',
  family_name: '寒蝉半圆体',
  local_path: '',
  ui_scale: 1.0,
  tooltip_scale: 1.0,
  quad_stash_scale: 1.0,
  line_spacing: 1.2,
  pseudo_sc: false,
};

function loadWebDraft<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key);
    return raw ? { ...fallback, ...JSON.parse(raw) } : fallback;
  } catch {
    return fallback;
  }
}

function WebPatchStudioApp({ ctx }: { ctx: WebPatchMountContext }) {
  const [realm, setRealm] = useState<'global' | 'cn'>(() => {
    const siteR = (window as any).PoE2Realm?.get?.();
    if (siteR === 'cn' || siteR === 'global') return siteR;
    return ctx.realm === 'cn' ? 'cn' : 'global';
  });

  const [d2e, setD2e] = useState(realm === 'cn' ? 495 : 320);
  const [d2c, setD2c] = useState(realm === 'cn' ? 20 : 18);
  const [hasRates, setHasRates] = useState(true);
  const [marketInfoText, setMarketInfoText] = useState('同步实时行情中…');
  const [catalog, setCatalog] = useState<any>(() => ctx.getCatalog?.() || null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  const [ppo, setPpo] = useState<Record<string, any>>(() => loadWebDraft('poe2lab_web_patch_ppo_v1', DEFAULT_WEB_PPO));
  const [vfx, setVfx] = useState<VfxPreferences>(() => loadWebDraft('poe2lab_web_patch_vfx_v1', vfxProfile('balanced')));
  const [font, setFont] = useState<PatchFontConfig>(() => loadWebDraft('poe2lab_web_patch_font_v1', DEFAULT_WEB_FONT));
  const [webTools, setWebTools] = useState(() =>
    loadWebDraft('poe2lab_web_patch_tools_v1', {
      regexLang: (realm === 'cn' ? 'cn_zh' : 'global_en') as 'cn_zh' | 'global_en',
      avoidIds: ['no_regen', 'minus_max_res', 'ele_pen'],
      wantIds: ['high_rarity'],
      gearIds: [] as string[],
      iniPreset: 'fps_turbo',
    }),
  );

  const showToast = (msg: string) => {
    if (ctx.toast) {
      ctx.toast(msg);
    } else {
      setToastMsg(msg);
      window.setTimeout(() => setToastMsg((cur) => (cur === msg ? null : cur)), 2600);
    }
  };

  // Sync with top navbar realm switch
  useEffect(() => {
    const onRealmEv = (e: Event) => {
      const next = (e as CustomEvent)?.detail?.realm || (window as any).PoE2Realm?.get?.();
      if (next === 'cn' || next === 'global') {
        setRealm(next);
        setWebTools((prev) => ({ ...prev, regexLang: next === 'cn' ? 'cn_zh' : 'global_en' }));
      }
    };
    window.addEventListener('poe2lab:realm-changed', onRealmEv);
    return () => window.removeEventListener('poe2lab:realm-changed', onRealmEv);
  }, []);

  // Load workshop catalog if not provided
  useEffect(() => {
    if (catalog) return;
    fetch('/api/workshop/catalog')
      .then((r) => r.json())
      .then((c) => c && setCatalog(c))
      .catch(() => {});
  }, []);

  // Load live market rates
  useEffect(() => {
    let alive = true;
    fetch('/api/market/prices')
      .then((r) => r.json())
      .then((snap) => {
        if (!alive || !snap) return;
        const cnLive = snap.cn_live;
        const useCn = realm === 'cn' && cnLive?.available;
        const rates = useCn ? cnLive.rates || {} : snap.rates || {};
        const nextD2e = Number(rates.divine_to_exalted) || (realm === 'cn' ? 495 : 320);
        const nextD2c = Number(rates.divine_to_chaos) || (realm === 'cn' ? 20 : 18);
        setD2e(nextD2e);
        setD2c(nextD2c);
        setHasRates(nextD2e > 0 && nextD2c > 0);
        setMarketInfoText(useCn ? '已同步腾讯国服实盘均价' : '已同步国际服实时行情');
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [realm]);

  const adapter: PatchStudioAdapter = useMemo(
    () => ({
      platform: 'web',
      realm,
      d2e,
      d2c,
      hasRates,
      marketInfoText,
      paintedIcons: WEB_PAINTED_ICONS,
      state: { ppo, vfx, font, webTools },
      vfxPresets: WEB_FALLBACK_VFX_PRESETS,
      webRegexCatalog: {
        waystone_avoid: catalog?.regex_presets?.waystone_avoid || [],
        waystone_want: catalog?.regex_presets?.waystone_want || [],
        vendor_gear: catalog?.regex_presets?.vendor_gear || [],
        ini_presets: catalog?.ini_presets || {},
      },

      onPatchPpo(patch) {
        setPpo((prev) => {
          const next = { ...prev, ...patch };
          try {
            localStorage.setItem('poe2lab_web_patch_ppo_v1', JSON.stringify(next));
          } catch {}
          return next;
        });
      },

      onUpdateVfx(next) {
        setVfx(next);
        try {
          localStorage.setItem('poe2lab_web_patch_vfx_v1', JSON.stringify(next));
        } catch {}
      },

      onUpdateFont(patch) {
        setFont((prev) => {
          const next = { ...prev, ...patch };
          try {
            localStorage.setItem('poe2lab_web_patch_font_v1', JSON.stringify(next));
          } catch {}
          return next;
        });
      },

      onUpdateWebTools(patch) {
        setWebTools((prev) => {
          const next = { ...prev, ...patch };
          try {
            localStorage.setItem('poe2lab_web_patch_tools_v1', JSON.stringify(next));
          } catch {}
          return next;
        });
      },

      onRealmSwitch(next) {
        setRealm(next);
        setWebTools((prev) => ({ ...prev, regexLang: next === 'cn' ? 'cn_zh' : 'global_en' }));
        try {
          (window as any).PoE2Realm?.set?.(next);
        } catch {}
      },

      async queryAffixMods(slotSlug, searchText): Promise<PatchModEntry[]> {
        try {
          const qs = new URLSearchParams();
          if (slotSlug) qs.set('slot', slotSlug);
          if (searchText.trim()) qs.set('q', searchText.trim());
          qs.set('limit', '140');
          const res = await fetch(`/api/workshop/filter/mods?${qs.toString()}`).then((r) => r.json());
          if (res?.ok && Array.isArray(res.items)) return res.items;
        } catch {}
        return [];
      },

      async onCloudPush(bundleState) {
        try {
          const curRes = await fetch('/api/desktop/vault');
          if (curRes.status === 401) {
            return { ok: false, message: '请先在网页右上角登录流放实验室账号，即可一键云端同步到桌面端！' };
          }
          const curJson = await curRes.json().catch(() => ({}));
          const prevOverlay = curJson?.vault?.overlay_prefs || {};
          const mergedOverlay = {
            ...prevOverlay,
            price_patch_options: bundleState.ppo,
            custom_font: bundleState.font,
          };
          const putRes = await fetch('/api/desktop/vault', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ overlay_prefs: mergedOverlay }),
          });
          const putJson = await putRes.json().catch(() => ({}));
          if (!putRes.ok) {
            return { ok: false, message: putJson?.detail || '云端保存失败，请确认已登录。' };
          }
          return {
            ok: true,
            message: '已保存到云端保险库！打开桌面悬浮助手点「从云端拉取补丁方案」即可一键直装进游戏。',
          };
        } catch (err: any) {
          return { ok: false, message: `同步异常：${String(err)}` };
        }
      },

      async onCloudPull() {
        try {
          const res = await fetch('/api/desktop/vault');
          if (res.status === 401) {
            return { ok: false, message: '请先登录流放实验室账号后再拉取云端补丁方案。' };
          }
          const j = await res.json();
          const remotePpo = j?.vault?.overlay_prefs?.price_patch_options;
          if (!remotePpo) {
            return { ok: false, message: '云端暂未保存补丁方案，你可以先点击「上传当前补丁方案到云端」。' };
          }
          return { ok: true, ppo: remotePpo, message: '已成功拉取你在桌面端或云端保存的补丁方案！' };
        } catch (err: any) {
          return { ok: false, message: `拉取失败：${String(err)}` };
        }
      },

      async onDownloadIniZip(iniPreset) {
        try {
          const resp = await fetch('/api/workshop/patch/ini/export', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ preset: iniPreset, realm, values: {} }),
          });
          if (!resp.ok) {
            showToast('导出 INI 稳帧包失败');
            return;
          }
          const blob = await resp.blob();
          const url = URL.createObjectURL(blob);
          const a = document.createElement('a');
          a.href = url;
          a.download = `PoE2Lab_INI_${iniPreset}.zip`;
          document.body.appendChild(a);
          a.click();
          a.remove();
          window.setTimeout(() => URL.revokeObjectURL(url), 1500);
          showToast('已开始下载 Config.ini 稳帧压缩包！');
        } catch (err: any) {
          showToast(`导出异常：${String(err)}`);
        }
      },

      onToast: (msg) => showToast(msg),
    }),
    [realm, d2e, d2c, hasRates, marketInfoText, ppo, vfx, font, webTools, catalog],
  );

  return (
    <div style={{ position: 'relative' }}>
      <PatchStudio adapter={adapter} />
      {toastMsg && (
        <div
          style={{
            position: 'fixed',
            right: 20,
            bottom: 20,
            zIndex: 9999,
            padding: '10px 14px',
            borderRadius: 10,
            background: '#141925',
            border: '1px solid rgba(230, 184, 106, 0.55)',
            color: '#f4d392',
            fontSize: 12.5,
            fontWeight: 600,
            boxShadow: '0 10px 30px rgba(0,0,0,0.6)',
          }}
        >
          {toastMsg}
        </div>
      )}
    </div>
  );
}

(window as any).PoE2PatchStudioWeb = {
  mount(hostEl: HTMLElement, ctx: WebPatchMountContext = {}) {
    if (!hostEl) return;
    render(<WebPatchStudioApp ctx={ctx} />, hostEl);
  },
  unmount(hostEl: HTMLElement) {
    if (!hostEl) return;
    render(null, hostEl);
  },
};
