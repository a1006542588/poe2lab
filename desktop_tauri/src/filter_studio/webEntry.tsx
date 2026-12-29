import { render } from 'preact';
import { useEffect, useMemo, useState } from 'preact/hooks';
import { FilterStudio } from './FilterStudio';
import { parseVoiceManifestCues } from './filterAst';
import {
  DEFAULT_BUILTIN_SOUNDS,
  DEFAULT_CLASSES,
  DEFAULT_CORE_EN_TO_CN,
  DEFAULT_SANDBOX_SAMPLES,
  DEFAULT_VOICE_CUES,
  playBuiltinSoundSynth,
} from './catalogData';
import type {
  FilterStudioAdapter,
  MarketPriceEntry,
  ModOptionItem,
  StudioCatalog,
} from './types';

interface WebMountContext {
  getState?: () => any;
  getCatalog?: () => any;
  toast?: (msg: string) => void;
  realm?: 'global' | 'cn';
}

const PRESET_TO_SERVER_STRICTNESS: Record<string, number> = {
  campaign: 0,
  early_maps: 1,
  mid_maps: 2,
  speed_farm: 3,
  endgame_mf_5e: 4,
  uber_divine_10e: 5,
  craft_bases: 3,
  league_mechanic: 3,
};

const CORE_WEB_MODS: ModOptionItem[] = [
  { id: 'ms_t1', name: 'Cheetah', text: '移动速度提高 35%', affixType: 'prefix', category: '鞋子', maxIlvl: 82, tierCount: 6 },
  { id: 'life_t1', name: 'Titan', text: '+(160–179) 最大生命', affixType: 'prefix', category: '护甲', maxIlvl: 82, tierCount: 10 },
  { id: 'spirit_t1', name: 'Spirit', text: '+(46–50) 精魂', affixType: 'prefix', category: '项链', maxIlvl: 78, tierCount: 6 },
  { id: 'phys_t1', name: 'Merciless', text: '物理伤害提高 (170–179)%', affixType: 'prefix', category: '武器', maxIlvl: 82, tierCount: 8 },
  { id: 'es_t1', name: 'Unassailable', text: '能量护盾提高 (101–110)%', affixType: 'prefix', category: '护甲', maxIlvl: 82, tierCount: 8 },
  { id: 'melee_t1', name: 'MeleeSkills', text: '所有近战技能等级 +2', affixType: 'suffix', category: '手套', maxIlvl: 81, tierCount: 2 },
  { id: 'proj_t1', name: 'ProjectileSkills', text: '所有投射物技能等级 +4', affixType: 'suffix', category: '弓类', maxIlvl: 82, tierCount: 4 },
  { id: 'as_t1', name: 'Celebration', text: '攻击速度提高 (23–25)%', affixType: 'suffix', category: '武器', maxIlvl: 82, tierCount: 6 },
  { id: 'crit_t1', name: 'Incision', text: '暴击率提高 (35–38)%', affixType: 'suffix', category: '武器', maxIlvl: 82, tierCount: 6 },
  { id: 'chaos_res_t1', name: 'Exile', text: '+(24–27)% 混沌抗性', affixType: 'suffix', category: '饰品', maxIlvl: 81, tierCount: 5 },
  { id: 'fire_res_t1', name: 'Magma', text: '+(41–45)% 火焰抗性', affixType: 'suffix', category: '护甲', maxIlvl: 82, tierCount: 8 },
  { id: 'cold_res_t1', name: 'Glacier', text: '+(41–45)% 冰霜抗性', affixType: 'suffix', category: '护甲', maxIlvl: 82, tierCount: 8 },
  { id: 'light_res_t1', name: 'Tempest', text: '+(41–45)% 闪电抗性', affixType: 'suffix', category: '护甲', maxIlvl: 82, tierCount: 8 },
  { id: 'rarity_t1', name: 'Excavation', text: '物品稀有度提高 (28–32)%', affixType: 'suffix', category: '饰品', maxIlvl: 82, tierCount: 6 },
];

function WebFilterStudioApp({ ctx }: { ctx: WebMountContext }) {
  const [realm, setRealm] = useState<'global' | 'cn'>(() => {
    const siteR = (window as any).PoE2Realm?.get?.();
    if (siteR === 'cn' || siteR === 'global') return siteR;
    return ctx.realm === 'cn' ? 'cn' : 'global';
  });
  const [d2e, setD2e] = useState(realm === 'cn' ? 495 : 298);
  const [d2c, setD2c] = useState(realm === 'cn' ? 18.8 : 25.5);
  const [marketItems, setMarketItems] = useState<MarketPriceEntry[]>([]);
  const [toastMsg, setToastMsg] = useState<{ text: string; kind: string } | null>(null);

  useEffect(() => {
    const onRealmEv = (e: Event) => {
      const next = (e as CustomEvent)?.detail?.realm || (window as any).PoE2Realm?.get?.();
      if (next === 'cn' || next === 'global') setRealm(next);
    };
    window.addEventListener('poe2lab:realm-changed', onRealmEv);
    window.addEventListener('poe2-realm-change', onRealmEv);
    window.addEventListener('poe2:realm-change', onRealmEv);
    return () => {
      window.removeEventListener('poe2lab:realm-changed', onRealmEv);
      window.removeEventListener('poe2-realm-change', onRealmEv);
      window.removeEventListener('poe2:realm-change', onRealmEv);
    };
  }, []);

  const showToast = (msg: string, kind: 'ok' | 'err' | 'info' = 'info') => {
    if (ctx.toast) {
      ctx.toast(msg);
    } else {
      setToastMsg({ text: msg, kind });
      window.setTimeout(() => setToastMsg((cur) => (cur?.text === msg ? null : cur)), 2600);
    }
  };

  useEffect(() => {
    let alive = true;
    fetch('/api/market/prices')
      .then((r) => r.json())
      .then((snap) => {
        if (!alive || !snap) return;
        const cnLive = snap.cn_live;
        const useCn = realm === 'cn' && cnLive?.available && Array.isArray(cnLive.items) && cnLive.items.length > 0;
        const rates = useCn ? cnLive.rates || {} : snap.rates || {};
        const nextD2e = Number(rates.divine_to_exalted) || (realm === 'cn' ? 495 : 298);
        const nextD2c = Number(rates.divine_to_chaos) || (realm === 'cn' ? 18.8 : 25.5);
        setD2e(nextD2e);
        setD2c(nextD2c);

        const srcList = useCn ? cnLive.items : snap.items || [];
        const rows: MarketPriceEntry[] = srcList
          .filter((it: any) => it && (it.name_en || it.name_cn))
          .map((it: any) => ({
            name_en: String(it.name_en || it.name_cn || ''),
            name_cn: String(it.name_cn || it.name_en || ''),
            category: String(it.category || it.api_type || 'Currency'),
            divine: Number(it.divine) || 0,
            chaos: Number(it.chaos) || 0,
            exalted: Number(it.exalted) || 0,
            price_source: useCn ? 'cn_live' : 'global_live',
          }));
        setMarketItems(rows);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [realm]);

  const adapter: FilterStudioAdapter = useMemo(
    () => ({
      platform: 'web',
      realm,
      d2e,
      d2c,
      marketItems,
      voicePackId: 'xinglan_sweet',
      presetId: 'speed_farm',
      themeId: 'obsidian_gold',

      async loadCatalog(): Promise<StudioCatalog> {
        let cat = ctx.getCatalog?.();
        if (!cat || !cat.en_to_cn_qq) {
          try {
            cat = await fetch(`/api/workshop/catalog?realm=${realm}`).then((r) => r.json());
          } catch {
            cat = cat || {};
          }
        }
        const enToCn: Record<string, string> = {
          ...DEFAULT_CORE_EN_TO_CN,
          ...(cat?.en_to_cn_qq || {}),
        };
        for (const b of cat?.bases || cat?.filter_bases || []) {
          if (b?.name_en && b?.name_cn) enToCn[b.name_en] = b.name_cn;
        }
        for (const it of cat?.market_all || cat?.pro_market_catalog?.items || cat?.market_items || []) {
          if (it?.name_en && it?.name_cn) enToCn[it.name_en] = it.name_cn;
        }
        const cnToEn: Record<string, string> = {};
        for (const [en, cn] of Object.entries(enToCn)) {
          if (cn && !cnToEn[cn]) cnToEn[cn] = en;
        }
        const rawClasses = cat?.valid_classes || cat?.pro_market_catalog?.classes || cat?.classes || DEFAULT_CLASSES;
        const classes = Array.isArray(rawClasses) && rawClasses.length ? rawClasses : DEFAULT_CLASSES;
        const rawSandbox = cat?.sandbox_defaults || cat?.pro_market_catalog?.default_sandbox_drops;
        const parsedCues = parseVoiceManifestCues(cat?.voice_manifest?.cues);
        return {
          classes,
          enToCn,
          cnToEn,
          bases: Array.isArray(cat?.bases) ? cat.bases : [],
          builtinSounds:
            Array.isArray(cat?.builtin_sounds) && cat.builtin_sounds.length
              ? cat.builtin_sounds
              : DEFAULT_BUILTIN_SOUNDS,
          voiceCues: parsedCues.length ? parsedCues : DEFAULT_VOICE_CUES,
          sandboxDrops:
            Array.isArray(rawSandbox) && rawSandbox.length
              ? rawSandbox
              : DEFAULT_SANDBOX_SAMPLES,
        };
      },

      async loadPresetFilterText(presetId, themeId, _voicePackId, compatPricePatch) {
        const strictness = PRESET_TO_SERVER_STRICTNESS[presetId] ?? 3;
        const payload = {
          language: realm === 'cn' ? 'cn_zh' : 'global_en',
          strictness,
          theme: themeId === 'neon_loot' ? 'neon' : themeId === 'emerald_minimal' ? 'minimal' : 'gold',
          compat_price_patch: compatPricePatch,
          build_archetype: presetId === 'craft_bases' ? 'all' : 'all',
        };
        try {
          const res = await fetch('/api/workshop/filter/preview', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
          }).then((r) => r.json());
          if (res?.filter_text) {
            return {
              filterText: res.filter_text,
              marketStatus: realm === 'cn' ? '已同步腾讯国服实盘均价' : '已同步国际服实时行情',
            };
          }
        } catch {
          // Fallback to clean built-in PoE2 1.0 starter template if offline
        }
        return {
          filterText: [
            'Show # T0 巅峰通货 · 魔镜与神圣石',
            '    Class "Stackable Currency"',
            '    BaseType == "Mirror of Kalandra" "Divine Orb" "Hinekora\'s Lock"',
            '    SetTextColor 255 0 0 255',
            '    SetBackgroundColor 255 255 255 255',
            '    SetBorderColor 255 0 0 255',
            '    SetFontSize 45',
            '    MinimapIcon 0 Red Star',
            '    PlayEffect Red',
            '    PlayAlertSound 6 300',
            '',
            'Show # T1 高价预兆与剥离',
            '    BaseType == "Omen of Whittling" "Omen of Light" "Orb of Annulment" "Fracturing Orb" "Perfect Jeweller\'s Orb"',
            '    SetTextColor 255 215 0 255',
            '    SetBackgroundColor 42 12 14 245',
            '    SetBorderColor 255 215 0 255',
            '    SetFontSize 42',
            '    MinimapIcon 0 Yellow Diamond',
            '    PlayEffect Yellow',
            '    PlayAlertSound 1 280',
            '',
            'Show # T2 混沌石与高阶引路石',
            '    BaseType == "Chaos Orb" "Exalted Orb"',
            '    SetTextColor 255 232 168 255',
            '    SetBackgroundColor 26 20 14 240',
            '    SetBorderColor 218 165 32 255',
            '    SetFontSize 38',
            '    MinimapIcon 1 Orange Circle',
            '    PlayEffect Orange Temp',
            '    PlayAlertSound 2 240',
            '',
            'Show # 终局引路石 T15-T16',
            '    Class "Waystones"',
            '    WaystoneTier >= 15',
            '    SetTextColor 255 255 255 255',
            '    SetBackgroundColor 32 14 48 245',
            '    SetBorderColor 192 112 255 255',
            '    SetFontSize 40',
            '    MinimapIcon 1 Purple Square',
            '    PlayEffect Purple',
            '    PlayAlertSound 4 260',
            '',
            'Show # 传奇暗金装备',
            '    Rarity == Unique',
            '    SetTextColor 255 140 40 255',
            '    SetBackgroundColor 38 16 8 245',
            '    SetBorderColor 255 140 40 255',
            '    SetFontSize 40',
            '    MinimapIcon 1 Orange Kite',
            '    PlayEffect Orange',
            '    PlayAlertSound 3 260',
            '',
            'Hide # 屏蔽低阶普通与魔法杂装',
            '    Rarity <= Magic',
            '    AreaLevel >= 65',
            '    SetFontSize 22',
          ].join('\n'),
          marketStatus: '离线基础模板',
        };
      },

      async saveOrInstallFilter({ filterText, filename }) {
        const blob = new Blob([filterText], { type: 'text/plain;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = filename;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.setTimeout(() => URL.revokeObjectURL(url), 1500);
        return {
          ok: true,
          message: `已开始下载「${filename}」，放入 我的文档\\My Games\\Path of Exile 2 即可在游戏中加载！`,
        };
      },

      async auditionVoiceCue(_packId, cueId) {
        if ('speechSynthesis' in window) {
          const hit = DEFAULT_VOICE_CUES.find((c) => c.id === cueId);
          const u = new SpeechSynthesisUtterance(hit?.label_cn || '掉落高价值物品');
          u.lang = 'zh-CN';
          u.rate = 1.1;
          window.speechSynthesis.cancel();
          window.speechSynthesis.speak(u);
        } else {
          playBuiltinSoundSynth('1', 240);
        }
      },

      async queryAffixMods(categorySlug, searchText): Promise<ModOptionItem[]> {
        try {
          const qs = new URLSearchParams();
          if (categorySlug) qs.set('slot', categorySlug);
          if (searchText.trim()) qs.set('q', searchText.trim());
          qs.set('limit', '160');
          const res = await fetch(`/api/workshop/filter/mods?${qs.toString()}`).then((r) => r.json());
          if (res?.ok && Array.isArray(res.items)) {
            return res.items as ModOptionItem[];
          }
        } catch {
          // Fallback below
        }
        const q = searchText.trim().toLowerCase();
        return CORE_WEB_MODS.filter(
          (m) => !q || m.text.toLowerCase().includes(q) || m.name.toLowerCase().includes(q) || m.category.includes(q),
        );
      },

      async shareToCommunity(filterText, title, summary) {
        try {
          const res = await fetch('/api/workshop/filter/share', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              title,
              description: summary,
              filter_config: {
                filter_name: title,
                server_lang: realm === 'cn' ? 'cn_zh' : 'global_en',
                strictness: 3,
                raw_override_text: filterText,
              },
            }),
          }).then((r) => r.json());
          if (res?.share_id || res?.ok) {
            return {
              ok: true,
              shareId: res.share_id,
              message: res.message || `分享成功！分享码：${res.share_id || '已生成'}`,
            };
          }
          return { ok: false, message: res?.detail || res?.error || '分享失败，请确认已登录' };
        } catch (err: any) {
          return { ok: false, message: `分享请求异常：${String(err)}` };
        }
      },

      onRealmSwitch(next) {
        setRealm(next);
        try {
          (window as any).PoE2Realm?.set?.(next);
        } catch {}
      },

      onToast: showToast,
    }),
    [realm, d2e, d2c, marketItems, ctx],
  );

  return (
    <div style={{ position: 'relative' }}>
      <FilterStudio adapter={adapter} />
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
          {toastMsg.text}
        </div>
      )}
    </div>
  );
}

(window as any).PoE2FilterStudioWeb = {
  mount(hostEl: HTMLElement, ctx: WebMountContext = {}) {
    if (!hostEl) return;
    render(<WebFilterStudioApp ctx={ctx} />, hostEl);
  },
  unmount(hostEl: HTMLElement) {
    if (!hostEl) return;
    render(null, hostEl);
  },
};
