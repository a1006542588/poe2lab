/* ==========================================================================
   流放实验室 · 游戏内中文市集浮窗交互控制器 v2.9 (PoE2 1.0 Full Upgrade)
   Zero-Dependency ES6: 6大官盘运算符 · 多标签比价 · 剪贴板秒填 · 实时盯盘 · 反压价去噪 · 黑名单 · AI评值
   ========================================================================== */
(function () {
  "use strict";

  const OPACITY_STEPS = [0.96, 0.86, 0.76];
  const MAX_TABS = 6;
  const ACTION_COOLDOWN_SEC = 5;
  const LIVE_STALE_THRESHOLD_MS = 10 * 60 * 1000;
  const STALE_ERR_RE = /(404|gone|expired|item not found|not found|已过期|已售出|刚售出|已下架|不存在)/i;

  const STAT_GROUP_OPERATORS = [
    { id: "and", label: "与（全部满足）", hint: "组内已勾选词缀必须全部满足" },
    { id: "not", label: "非（排除以下）", hint: "排除包含组内任意词缀的物品" },
    { id: "if", label: "如果（有则须达标）", hint: "物品若含该词缀则须满足数值区间，没有则忽略" },
    { id: "count", label: "数量（至少/至多满足）", hint: "满足指定条数区间（例：3 选 2 抗性）" },
    { id: "weight", label: "加权求和（单条越界淘汰）", hint: "总分 = Σ(数值×权重)，任意单条越界直接淘汰" },
    { id: "weight2", label: "加权求和 v2（越界记0分）", hint: "总分 = Σ(数值×权重)，单条越界仅记 0 分不淘汰" },
  ];

  const QUICK_PSEUDOS = {
    empty_prefix: {
      id: "pseudo.pseudo_number_of_empty_prefix_mods",
      t: "pseudo",
      type_cn: "综合",
      cn: "# 个空前缀位",
      en: "# Empty Prefix Modifiers",
      min: "1",
    },
    empty_suffix: {
      id: "pseudo.pseudo_number_of_empty_suffix_mods",
      t: "pseudo",
      type_cn: "综合",
      cn: "# 个空后缀位",
      en: "# Empty Suffix Modifiers",
      min: "1",
    },
    total_ele_res: {
      id: "pseudo.pseudo_total_elemental_resistance",
      t: "pseudo",
      type_cn: "综合",
      cn: "+#% 总元素抗性",
      en: "+#% total Elemental Resistance",
      min: "60",
    },
    total_life: {
      id: "pseudo.pseudo_total_life",
      t: "pseudo",
      type_cn: "综合",
      cn: "+# 最大生命值",
      en: "+# total maximum Life",
      min: "80",
    },
    tablet_uses: {
      id: "pseudo.pseudo_number_of_uses_remaining",
      t: "pseudo",
      type_cn: "综合",
      cn: "碑牌剩余使用次数 #",
      en: "# uses remaining (Tablets)",
      min: "10",
    },
    waystone_6mod: {
      id: "pseudo.pseudo_number_of_affix_mods",
      t: "pseudo",
      type_cn: "综合",
      cn: "# 条总词缀",
      en: "# Modifiers",
      min: "6",
    },
  };

  const TYPE_CN_MAP = {
    pseudo: "综合",
    explicit: "显性",
    implicit: "基底",
    enchant: "附魔",
    augment: "符文",
    rune: "符文",
    fractured: "分裂",
    crafted: "工艺",
    desecrated: "亵渎",
    skill: "技能",
    sanctum: "圣所",
  };

  const FIELD_MAP = [
    ["f-category", "category"],
    ["f-rarity", "rarity"],
    ["f-status", "status"],
    ["f-sort", "sort"],
    ["f-price-currency", "price_currency"],
    ["f-price-min", "price_min"],
    ["f-price-max", "price_max"],
    ["f-indexed", "indexed"],
    ["f-account", "account"],
    ["f-sale-type", "sale_type"],
    ["f-fee-max", "fee_max"],
    // Equipment
    ["f-ilvl-min", "ilvl_min"],
    ["f-ilvl-max", "ilvl_max"],
    ["f-quality-min", "quality_min"],
    ["f-quality-max", "quality_max"],
    ["f-dps-min", "dps_min"],
    ["f-dps-max", "dps_max"],
    ["f-pdps-min", "pdps_min"],
    ["f-pdps-max", "pdps_max"],
    ["f-edps-min", "edps_min"],
    ["f-edps-max", "edps_max"],
    ["f-damage-min", "damage_min"],
    ["f-damage-max", "damage_max"],
    ["f-aps-min", "aps_min"],
    ["f-aps-max", "aps_max"],
    ["f-crit-min", "crit_min"],
    ["f-crit-max", "crit_max"],
    ["f-reload-min", "reload_time_min"],
    ["f-reload-max", "reload_time_max"],
    ["f-ar-min", "ar_min"],
    ["f-ar-max", "ar_max"],
    ["f-ev-min", "ev_min"],
    ["f-ev-max", "ev_max"],
    ["f-es-min", "es_min"],
    ["f-es-max", "es_max"],
    ["f-ward-min", "ward_min"],
    ["f-ward-max", "ward_max"],
    ["f-block-min", "block_min"],
    ["f-block-max", "block_max"],
    ["f-spirit-min", "spirit_min"],
    ["f-spirit-max", "spirit_max"],
    ["f-sockets-min", "rune_sockets_min"],
    ["f-sockets-max", "rune_sockets_max"],
    ["f-total-aug-sock-min", "total_augment_sockets_min"],
    ["f-total-aug-sock-max", "total_augment_sockets_max"],
    // Requirements
    ["f-req-lvl-min", "req_lvl_min"],
    ["f-req-lvl-max", "req_lvl_max"],
    ["f-req-str-min", "req_str_min"],
    ["f-req-str-max", "req_str_max"],
    ["f-req-dex-min", "req_dex_min"],
    ["f-req-dex-max", "req_dex_max"],
    ["f-req-int-min", "req_int_min"],
    ["f-req-int-max", "req_int_max"],
    // Endgame / Map / Trial
    ["f-map-tier-min", "map_tier_min"],
    ["f-map-tier-max", "map_tier_max"],
    ["f-map-packsize-min", "map_packsize_min"],
    ["f-map-packsize-max", "map_packsize_max"],
    ["f-map-magic-min", "map_magic_monsters_min"],
    ["f-map-magic-max", "map_magic_monsters_max"],
    ["f-map-iir-min", "map_iir_min"],
    ["f-map-iir-max", "map_iir_max"],
    ["f-map-rare-min", "map_rare_monsters_min"],
    ["f-map-rare-max", "map_rare_monsters_max"],
    ["f-map-revives-min", "map_revives_min"],
    ["f-map-revives-max", "map_revives_max"],
    ["f-map-bonus-min", "map_bonus_min"],
    ["f-map-bonus-max", "map_bonus_max"],
    ["f-area-lvl-min", "area_level_min"],
    ["f-area-lvl-max", "area_level_max"],
    ["f-sanctum-gold-min", "sanctum_gold_min"],
    ["f-sanctum-gold-max", "sanctum_gold_max"],
    ["f-ultimatum-hint", "ultimatum_hint"],
    // Misc & Crafting Flags
    ["f-gem-lvl-min", "gem_level_min"],
    ["f-gem-lvl-max", "gem_level_max"],
    ["f-gem-sock-min", "gem_sockets_min"],
    ["f-gem-sock-max", "gem_sockets_max"],
    ["f-unid-tier-min", "unidentified_tier_min"],
    ["f-unid-tier-max", "unidentified_tier_max"],
    ["f-stack-min", "stack_size_min"],
    ["f-stack-max", "stack_size_max"],
    ["f-corrupted", "corrupted"],
    ["f-fractured", "fractured_item"],
    ["f-desecrated", "desecrated"],
    ["f-sanctified", "sanctified"],
    ["f-twice-corrupted", "twice_corrupted"],
    ["f-mutated", "mutated"],
    ["f-veiled", "veiled"],
    ["f-crafted", "crafted"],
    ["f-identified", "identified"],
    ["f-mirrored", "mirrored"],
    ["f-foreseeing", "foreseeing"],
  ];

  const FOLD_KEY_GROUPS = {
    "fold-equip": [
      "ilvl_min", "ilvl_max", "quality_min", "quality_max", "dps_min", "dps_max",
      "pdps_min", "pdps_max", "edps_min", "edps_max", "damage_min", "damage_max",
      "aps_min", "aps_max", "crit_min", "crit_max", "reload_time_min", "reload_time_max",
      "ar_min", "ar_max", "ev_min", "ev_max", "es_min", "es_max", "ward_min", "ward_max",
      "block_min", "block_max", "spirit_min", "spirit_max",
      "rune_sockets_min", "rune_sockets_max", "total_augment_sockets_min", "total_augment_sockets_max",
    ],
    "fold-req": [
      "req_lvl_min", "req_lvl_max", "req_str_min", "req_str_max",
      "req_dex_min", "req_dex_max", "req_int_min", "req_int_max",
    ],
    "fold-endgame": [
      "map_tier_min", "map_tier_max", "map_packsize_min", "map_packsize_max",
      "map_magic_monsters_min", "map_magic_monsters_max", "map_iir_min", "map_iir_max",
      "map_rare_monsters_min", "map_rare_monsters_max", "map_revives_min", "map_revives_max",
      "map_bonus_min", "map_bonus_max", "area_level_min", "area_level_max",
      "sanctum_gold_min", "sanctum_gold_max", "ultimatum_hint",
    ],
    "fold-misc": [
      "gem_level_min", "gem_level_max", "gem_sockets_min", "gem_sockets_max",
      "unidentified_tier_min", "unidentified_tier_max", "stack_size_min", "stack_size_max",
      "corrupted", "fractured", "fractured_item", "desecrated", "sanctified",
      "twice_corrupted", "mutated", "veiled", "crafted", "identified", "mirrored", "foreseeing",
    ],
  };

  let nextTabSeq = 1;
  let nextGroupSeq = 1;

  function makeEmptyGroup(type = "and") {
    return {
      id: `sg_${nextGroupSeq++}`,
      type,
      min: type === "count" ? "1" : "",
      max: "",
      disabled: false,
      filters: [],
    };
  }

  function createTab(title) {
    const seq = nextTabSeq++;
    return {
      id: `tab_${seq}`,
      title: title || `搜索 ${seq}`,
      selectedItem: null,
      formParams: {},
      statGroups: [makeEmptyGroup("and")],
      activeQueryId: "",
      activePortalUrl: "",
      fetchedItems: [],
      fetchedCursor: 0,
      totalResults: 0,
      hasMore: false,
      hasSearched: false,
      priceStats: null,
      resolvedNote: "",
      errorText: "",
      hideSuspects: false,
      isSearching: false,
      scrollTop: 0,
      // Live search per-tab state
      liveEnabled: false,
      liveIntervalSec: 30,
      liveTimer: null,
      liveSeenIds: [],
      liveNewIds: new Set(),
      unreadNewCount: 0,
      lastSearchParams: null,
      lastSearchAt: 0,
      livePollCount: 0,
      // Trade Companion: expired/stale listing auto-collapse
      staleListingMap: {},
      staleExpanded: false,
      staleThresholdMs: LIVE_STALE_THRESHOLD_MS,
      // Inline AI verdicts keyed by listing id
      aiVerdicts: {},
    };
  }

  const state = {
    meta: null,
    realm: "global",
    league: "",
    hasCookie: false,
    bilingual: false,
    pinned: false,
    opacityIdx: 0,
    liveSound: true,
    blacklist: [],
    tabs: [],
    activeTabId: "",
    featureModules: { mod_trade_companion: true },
    bootConfigSynced: false,
    // Per-listing whisper/teleport cooldown timestamps: { [id]: { ts, kind } }
    actionCooldowns: {},
    cooldownTicker: null,
    // Autocomplete transient state
    itemSuggestTimer: null,
    itemSuggestHits: [],
    itemSuggestIdx: -1,
    statSuggestTimers: {},
    statSuggestHits: {},
    statSuggestIdx: {},
  };

  const firstTab = createTab("搜索 1");
  state.tabs.push(firstTab);
  state.activeTabId = firstTab.id;

  function activeTab() {
    return state.tabs.find((t) => t.id === state.activeTabId) || state.tabs[0];
  }

  function api() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function extractFeatureModulesFromConfig(cfg) {
    if (!cfg || typeof cfg !== "object") return null;
    const fm = cfg.feature_modules || (cfg.price_patch_options && cfg.price_patch_options.feature_modules);
    return (fm && typeof fm === "object") ? fm : null;
  }

  function isTradeCompanionEnabled() {
    const extCfg = (window.STATE && window.STATE.boot && window.STATE.boot.config) || null;
    const extFm = extractFeatureModulesFromConfig(extCfg);
    if (extFm && Object.prototype.hasOwnProperty.call(extFm, "mod_trade_companion")) {
      return extFm.mod_trade_companion !== false;
    }
    const localFm = state.featureModules || {};
    return localFm.mod_trade_companion !== false;
  }

  function ensureTradeCompanionStyles() {
    if (document.getElementById("mkt-trade-companion-css")) return;
    const st = document.createElement("style");
    st.id = "mkt-trade-companion-css";
    st.textContent = [
      ".mkt-stale-collapse-wrap{margin-top:10px;border:1px dashed rgba(245,158,11,.36);border-radius:10px;background:rgba(20,16,30,.72);padding:6px 8px}",
      ".mkt-stale-pill{width:100%;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:5px 10px;border-radius:8px;border:1px solid rgba(245,158,11,.34);background:rgba(245,158,11,.10);color:#fcd34d;font-size:12px;font-weight:600;cursor:pointer;transition:background .15s ease}",
      ".mkt-stale-pill:hover{background:rgba(245,158,11,.20)}",
      ".mkt-stale-toggle-txt{font-size:11px;color:#d6d0e0;font-weight:500}",
      ".mkt-stale-list{display:flex;flex-direction:column;gap:8px;margin-top:8px}",
      ".mkt-card.is-stale{opacity:.58;filter:saturate(.65);border-style:dashed}",
      ".mkt-stale-badge{display:inline-flex;align-items:center;gap:4px;font-size:10.5px;padding:1px 6px;border-radius:999px;background:rgba(248,113,113,.16);border:1px solid rgba(248,113,113,.42);color:#fca5a5;font-weight:600}",
      ".mkt-stale-restore{margin-left:4px;font-size:10.5px;padding:1px 6px;border-radius:6px;border:1px solid rgba(126,230,221,.35);background:rgba(126,230,221,.10);color:#7ee6dd;cursor:pointer}",
      ".mkt-stale-restore:hover{background:rgba(126,230,221,.22)}",
      ".mkt-cd-badge{margin-top:5px;padding:2px 6px;border-radius:6px;font-size:11px;font-weight:600;text-align:center;line-height:1.35;white-space:nowrap}",
      ".mkt-cd-badge.is-cooling{background:rgba(245,158,11,.18);border:1px solid rgba(245,158,11,.52);color:#fde68a}",
      ".mkt-cd-badge.is-sent{background:rgba(74,222,128,.12);border:1px solid rgba(74,222,128,.36);color:#86efac}",
      ".mkt-act-primary.is-cooling,.mkt-act-sub.is-cooling{opacity:.58;cursor:not-allowed}",
    ].join("");
    document.head.appendChild(st);
  }

  function getListingStaleReason(it, tab) {
    if (!it || !isTradeCompanionEnabled()) return "";
    if (it.id && tab && tab.staleListingMap && tab.staleListingMap[it.id]) {
      return tab.staleListingMap[it.id].reason || "已售/过期";
    }
    if (it.gone === true || it.sold === true || it.expired === true || it.stale === true || Number(it.http_status) === 404) {
      return it.stale_reason || "已售/404";
    }
    const st = String(it.status || "").trim().toLowerCase();
    if (st === "gone" || st === "expired" || st === "sold") {
      return "已售/过期";
    }
    return "";
  }

  function markListingStale(tab, itemId, reason) {
    if (!tab || !itemId || !isTradeCompanionEnabled()) return false;
    if (!tab.staleListingMap) tab.staleListingMap = {};
    const existed = Boolean(tab.staleListingMap[itemId]);
    tab.staleListingMap[itemId] = { reason: reason || "已售/过期", at: Date.now() };
    return !existed;
  }

  function formatCooldownBadge(itemId) {
    if (!itemId || !isTradeCompanionEnabled()) return null;
    const rec = state.actionCooldowns[itemId];
    if (!rec || !rec.ts) return null;
    const elapsed = Math.max(0, Math.floor((Date.now() - rec.ts) / 1000));
    if (elapsed < ACTION_COOLDOWN_SEC) {
      const rem = ACTION_COOLDOWN_SEC - elapsed;
      return {
        cooling: true,
        remaining: rem,
        cls: "is-cooling",
        text: `⏳ 冷却 ${rem}s`,
      };
    }
    const age = elapsed < 60 ? `${elapsed}s前` : `${Math.floor(elapsed / 60)}m前`;
    return {
      cooling: false,
      remaining: 0,
      cls: "is-sent",
      text: rec.kind === "teleport" ? `⚡ 已传送 ${age}` : `💬 已私聊 ${age}`,
    };
  }

  function getActiveCooldownRemaining(itemId) {
    const cd = formatCooldownBadge(itemId);
    return cd && cd.cooling ? cd.remaining : 0;
  }

  function refreshCooldownBadgesInDom() {
    const enabled = isTradeCompanionEnabled();
    const els = document.querySelectorAll("[data-cd-item-id]");
    let hasAnyTracked = false;
    els.forEach((el) => {
      const iid = el.getAttribute("data-cd-item-id") || "";
      const cd = enabled ? formatCooldownBadge(iid) : null;
      const card = el.closest(".mkt-card");
      if (!cd) {
        el.hidden = true;
        el.textContent = "";
        el.classList.remove("is-cooling", "is-sent");
        if (card) {
          card.querySelectorAll("[data-act-buy],[data-act-whisper]").forEach((b) => b.classList.remove("is-cooling"));
        }
        return;
      }
      hasAnyTracked = true;
      el.hidden = false;
      el.textContent = cd.text;
      el.classList.toggle("is-cooling", cd.cooling);
      el.classList.toggle("is-sent", !cd.cooling);
      if (card) {
        card.querySelectorAll("[data-act-buy],[data-act-whisper]").forEach((b) => b.classList.toggle("is-cooling", cd.cooling));
      }
    });
    if (!hasAnyTracked && !Object.keys(state.actionCooldowns).length && state.cooldownTicker) {
      clearInterval(state.cooldownTicker);
      state.cooldownTicker = null;
    }
  }

  function ensureCooldownTicker() {
    if (state.cooldownTicker) return;
    state.cooldownTicker = setInterval(() => {
      refreshCooldownBadgesInDom();
    }, 1000);
  }

  function recordListingActionCooldown(itemId, kind) {
    if (!itemId || !isTradeCompanionEnabled()) return;
    state.actionCooldowns[itemId] = { ts: Date.now(), kind: kind === "teleport" ? "teleport" : "whisper" };
    // 控制内存体积，仅保留最近 200 条记录
    const keys = Object.keys(state.actionCooldowns);
    if (keys.length > 200) {
      keys
        .sort((a, b) => (state.actionCooldowns[a].ts || 0) - (state.actionCooldowns[b].ts || 0))
        .slice(0, keys.length - 160)
        .forEach((k) => delete state.actionCooldowns[k]);
    }
    refreshCooldownBadgesInDom();
    ensureCooldownTicker();
  }

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtMiniMd(s) {
    return escHtml(s || "")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br/>");
  }

  let toastTimer = null;
  function showToast(msg, ms = 2400) {
    const el = document.getElementById("mkt-toast");
    if (!el) return;
    el.textContent = String(msg || "");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, ms);
  }

  // Web Audio API clean two-tone chime (zero external audio files)
  let _audioCtx = null;
  function playLiveChime() {
    if (!state.liveSound) return;
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!_audioCtx) _audioCtx = new Ctx();
      if (_audioCtx.state === "suspended") _audioCtx.resume();
      const now = _audioCtx.currentTime;
      const notes = [
        { freq: 880.0, t0: now, dur: 0.16, gain: 0.14 },
        { freq: 1318.5, t0: now + 0.11, dur: 0.28, gain: 0.16 },
      ];
      for (const n of notes) {
        const osc = _audioCtx.createOscillator();
        const g = _audioCtx.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(n.freq, n.t0);
        g.gain.setValueAtTime(0.0001, n.t0);
        g.gain.exponentialRampToValueAtTime(n.gain, n.t0 + 0.018);
        g.gain.exponentialRampToValueAtTime(0.0001, n.t0 + n.dur);
        osc.connect(g);
        g.connect(_audioCtx.destination);
        osc.start(n.t0);
        osc.stop(n.t0 + n.dur + 0.02);
      }
    } catch (_) {}
  }

  function fillSelect(selId, options, grouped = false) {
    const sel = document.getElementById(selId);
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = "";
    if (grouped) {
      for (const g of options || []) {
        if (g.group === "不限") {
          for (const o of g.options || []) {
            const opt = document.createElement("option");
            opt.value = o.id || "";
            opt.textContent = state.bilingual && o.en ? `${o.cn} (${o.en})` : o.cn;
            sel.appendChild(opt);
          }
          continue;
        }
        const og = document.createElement("optgroup");
        og.label = g.group;
        for (const o of g.options || []) {
          const opt = document.createElement("option");
          opt.value = o.id || "";
          opt.textContent = state.bilingual && o.en ? `${o.cn} (${o.en})` : o.cn;
          og.appendChild(opt);
        }
        sel.appendChild(og);
      }
    } else {
      for (const o of options || []) {
        const opt = document.createElement("option");
        opt.value = o.id || "";
        opt.textContent = state.bilingual && o.en ? `${o.cn} (${o.en})` : o.cn;
        sel.appendChild(opt);
      }
    }
    if (prev && Array.from(sel.options).some((x) => x.value === prev)) {
      sel.value = prev;
    }
  }

  function renderTopMeta() {
    const realmBtn = document.getElementById("mkt-realm-btn");
    const ratePill = document.getElementById("mkt-rate-pill");
    const cookieBadge = document.getElementById("mkt-cookie-badge");
    const isCn = state.realm === "cn";
    if (document.body) document.body.dataset.realm = isCn ? "cn" : "global";
    if (realmBtn) {
      realmBtn.textContent = `${isCn ? "腾讯国服" : "国际服"} · ${state.league || (isCn ? "国服" : "Global")}`;
      realmBtn.classList.toggle("is-cn", isCn);
    }
    if (ratePill && state.meta && state.meta.rates) {
      ratePill.textContent = `1D ≈ ${state.meta.rates.d2e}E`;
    }
    if (cookieBadge) {
      if (state.hasCookie) {
        cookieBadge.textContent = "⚡ 已绑 POESESSID · 全库加权+秒传";
        cookieBadge.classList.add("is-bound");
      } else {
        cookieBadge.textContent = "游客直连 · 本地加权+密语/跳官盘";
        cookieBadge.classList.remove("is-bound");
      }
    }
    const btnSc = document.getElementById("btn-lang-sc");
    const btnBi = document.getElementById("btn-lang-bi");
    if (btnSc) btnSc.classList.toggle("is-active", !state.bilingual);
    if (btnBi) btnBi.classList.toggle("is-active", state.bilingual);
  }

  // ------------------------------------------------------------------
  // Multi-Tab Comparison Bar (Up to 6 Independent Search Tabs)
  // ------------------------------------------------------------------
  function saveActiveTabSnapshot() {
    const tab = activeTab();
    if (!tab) return;
    tab.formParams = collectParams();
    const scr = document.getElementById("mkt-results-scroll");
    if (scr) tab.scrollTop = scr.scrollTop;
  }

  function renderTabBar() {
    const listEl = document.getElementById("mkt-tablist");
    const addBtn = document.getElementById("btn-tab-add");
    const dupBtn = document.getElementById("btn-tab-dup");
    if (!listEl) return;
    listEl.innerHTML = state.tabs.map((t) => {
      const sel = t.id === state.activeTabId;
      const liveDot = t.liveEnabled ? `<span class="mkt-tab-live-dot" title="实时盯盘运行中"></span>` : "";
      const newBadge = t.unreadNewCount > 0 ? `<span class="mkt-tab-new-badge mono">+${t.unreadNewCount}</span>` : "";
      return (
        `<div class="mkt-tab-wrap${sel ? " is-selected" : ""}">` +
          `<button type="button" class="mkt-tab-btn" role="tab" aria-selected="${sel ? "true" : "false"}" data-tab-id="${escHtml(t.id)}" title="${escHtml(t.title)}">` +
            `${liveDot}<span class="mkt-tab-title">${escHtml(t.title)}</span>${newBadge}` +
          `</button>` +
          `<button type="button" class="mkt-tab-close" data-tab-close="${escHtml(t.id)}" title="关闭标签页">✕</button>` +
        `</div>`
      );
    }).join("");

    listEl.querySelectorAll("[data-tab-id]").forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.getAttribute("data-tab-id")));
    });
    listEl.querySelectorAll("[data-tab-close]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        closeTab(btn.getAttribute("data-tab-close"));
      });
    });

    const atMax = state.tabs.length >= MAX_TABS;
    if (addBtn) addBtn.disabled = atMax;
    if (dupBtn) dupBtn.disabled = atMax;
  }

  function syncLiveControlsUi() {
    const tab = activeTab();
    const btn = document.getElementById("btn-live-toggle");
    const sel = document.getElementById("f-live-interval");
    const snd = document.getElementById("btn-live-sound");
    if (btn && tab) {
      btn.classList.toggle("is-live", Boolean(tab.liveEnabled));
      btn.textContent = tab.liveEnabled ? "🚨 盯盘中…" : "🚨 实时盯盘";
    }
    if (sel && tab) {
      sel.value = String(tab.liveIntervalSec || 30);
    }
    if (snd) {
      snd.classList.toggle("is-on", state.liveSound);
      snd.textContent = state.liveSound ? "🔊" : "🔇";
    }
  }

  function restoreActiveTabToUi() {
    const tab = activeTab();
    if (!tab) return;
    tab.unreadNewCount = 0;

    // 1. Restore Form Inputs from tab.formParams + tab.selectedItem + tab.statGroups
    applyParamsToForm(tab.formParams || {}, { keepTabGroups: tab.statGroups, keepSelectedItem: tab.selectedItem });

    // 2. Restore Live Controls & Hide Suspects Checkbox
    syncLiveControlsUi();
    const chkSus = document.getElementById("chk-hide-suspects");
    if (chkSus) chkSus.checked = Boolean(tab.hideSuspects);

    // 3. Restore Results Area without re-fetching
    renderTabResultsArea();
    const scr = document.getElementById("mkt-results-scroll");
    if (scr) scr.scrollTop = tab.scrollTop || 0;
    renderTabBar();
  }

  function switchTab(tabId) {
    if (!tabId || tabId === state.activeTabId) return;
    if (!state.tabs.some((t) => t.id === tabId)) return;
    saveActiveTabSnapshot();
    state.activeTabId = tabId;
    restoreActiveTabToUi();
    const activeBtn = document.querySelector(`.mkt-tab-btn[data-tab-id="${CSS.escape(tabId)}"]`);
    if (activeBtn && activeBtn.scrollIntoView) {
      try { activeBtn.scrollIntoView({ block: "nearest", inline: "nearest" }); } catch (_) {}
    }
  }

  function addTab() {
    if (state.tabs.length >= MAX_TABS) {
      showToast(`最多同时开启 ${MAX_TABS} 个比价标签页`);
      return;
    }
    saveActiveTabSnapshot();
    const t = createTab();
    state.tabs.push(t);
    state.activeTabId = t.id;
    restoreActiveTabToUi();
    const inp = document.getElementById("f-item-search");
    if (inp) setTimeout(() => inp.focus(), 30);
  }

  function duplicateTab() {
    if (state.tabs.length >= MAX_TABS) {
      showToast(`最多同时开启 ${MAX_TABS} 个比价标签页`);
      return;
    }
    saveActiveTabSnapshot();
    const cur = activeTab();
    const clonedParams = JSON.parse(JSON.stringify(cur.formParams || {}));
    const t = createTab(`${cur.title.replace(/\s*副本$/, "")} 副本`);
    t.formParams = clonedParams;
    t.selectedItem = cur.selectedItem ? JSON.parse(JSON.stringify(cur.selectedItem)) : null;
    t.statGroups = (cur.statGroups || []).map((g) => ({
      ...JSON.parse(JSON.stringify(g)),
      id: `sg_${nextGroupSeq++}`,
    }));
    if (!t.statGroups.length) t.statGroups = [makeEmptyGroup("and")];
    state.tabs.push(t);
    state.activeTabId = t.id;
    restoreActiveTabToUi();
    showToast("已复制当前筛选条件到新标签页，微调后即可横向比价");
  }

  function closeTab(tabId) {
    const idx = state.tabs.findIndex((t) => t.id === tabId);
    if (idx < 0) return;
    const victim = state.tabs[idx];
    stopTabLive(victim);
    if (state.tabs.length === 1) {
      resetAll();
      victim.title = "搜索 1";
      victim.hasSearched = false;
      victim.fetchedItems = [];
      victim.priceStats = null;
      victim.activeQueryId = "";
      victim.activePortalUrl = "";
      victim.aiVerdicts = {};
      renderTabResultsArea();
      renderTabBar();
      return;
    }
    state.tabs.splice(idx, 1);
    if (state.activeTabId === tabId) {
      const next = state.tabs[Math.max(0, idx - 1)] || state.tabs[0];
      state.activeTabId = next.id;
      restoreActiveTabToUi();
    } else {
      renderTabBar();
    }
  }

  function deriveTabTitle(params) {
    if (!params) return "";
    const lbl = String(params.item_label || params.item_name || params.item_type || params.term || "").trim();
    if (lbl) return lbl.slice(0, 14);
    if (params.category && state.meta && state.meta.categories) {
      for (const g of state.meta.categories) {
        for (const o of g.options || []) {
          if (o.id === params.category) return o.cn.split(" ")[0].slice(0, 12);
        }
      }
    }
    if (params.map_tier_min) return `T${params.map_tier_min}+ 终局`;
    return "条件检索";
  }

  // ------------------------------------------------------------------
  // Presets, Bookmarks, History & Seller Blacklist Drawers
  // ------------------------------------------------------------------
  function renderPresets() {
    const row = document.getElementById("mkt-presets-row");
    if (!row || !state.meta) return;
    row.innerHTML = (state.meta.presets || []).map((p) => (
      `<button type="button" class="mkt-preset-chip" data-preset="${escHtml(p.id)}" title="点击立即搜索 ${escHtml(p.label)}">` +
        `<span class="mkt-preset-tag">${escHtml(p.tag)}</span>` +
        `<span>${escHtml(p.label)}</span>` +
      `</button>`
    )).join("");
    row.querySelectorAll(".mkt-preset-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pid = btn.getAttribute("data-preset");
        const p = (state.meta.presets || []).find((x) => x.id === pid);
        if (p) {
          applyParamsToForm(p.params || {});
          const tab = activeTab();
          if (tab) tab.title = p.label.slice(0, 14);
          renderTabBar();
          runSearch();
        }
      });
    });
  }

  function renderBookmarks(list) {
    const cnt = document.getElementById("bm-count");
    const el = document.getElementById("bm-list");
    const arr = Array.isArray(list) ? list : [];
    if (cnt) cnt.textContent = String(arr.length);
    if (!el) return;
    if (!arr.length) {
      el.innerHTML = `<div class="mkt-dd-empty">暂无收藏，配置好筛选后点「⭐ 收藏」即可保存</div>`;
      return;
    }
    el.innerHTML = arr.map((b) => (
      `<div class="mkt-dd-item" data-bm="${escHtml(b.id)}">` +
        `<span class="mkt-dd-item-title">${escHtml(b.title)}</span>` +
        `<button type="button" class="mkt-dd-del" data-del="${escHtml(b.id)}" title="删除收藏">✕</button>` +
      `</div>`
    )).join("");
    el.querySelectorAll(".mkt-dd-item").forEach((row) => {
      row.addEventListener("click", (ev) => {
        if (ev.target && ev.target.closest(".mkt-dd-del")) return;
        const bid = row.getAttribute("data-bm");
        const bm = arr.find((x) => String(x.id) === String(bid));
        if (bm && bm.params) {
          closeDrawers();
          applyParamsToForm(bm.params);
          runSearch();
        }
      });
    });
    el.querySelectorAll(".mkt-dd-del").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const bid = btn.getAttribute("data-del");
        const a = api();
        if (!a) return;
        const r = await a.market_delete_bookmark(bid);
        if (r && r.ok) {
          state.meta.bookmarks = r.bookmarks || [];
          renderBookmarks(state.meta.bookmarks);
          showToast("已删除收藏");
        }
      });
    });
  }

  function renderHistory(list) {
    const el = document.getElementById("hist-list");
    const arr = Array.isArray(list) ? list : [];
    if (!el) return;
    if (!arr.length) {
      el.innerHTML = `<div class="mkt-dd-empty">暂无搜索记录</div>`;
      return;
    }
    el.innerHTML = arr.map((h) => (
      `<div class="mkt-dd-item" data-hid="${escHtml(h.id)}">` +
        `<span class="mkt-dd-item-title">${escHtml(h.title)}</span>` +
        `<span class="mkt-dd-item-sub mono">${escHtml(h.total)}条</span>` +
      `</div>`
    )).join("");
    el.querySelectorAll(".mkt-dd-item").forEach((row) => {
      row.addEventListener("click", () => {
        const hid = row.getAttribute("data-hid");
        const item = arr.find((x) => String(x.id) === String(hid));
        if (item && item.params) {
          closeDrawers();
          applyParamsToForm(item.params);
          runSearch();
        }
      });
    });
  }

  function isSellerBlacklisted(account) {
    const s = String(account || "").trim().toLowerCase();
    if (!s) return false;
    return state.blacklist.some((x) => String(x || "").trim().toLowerCase() === s);
  }

  function renderBlacklist() {
    const cnt = document.getElementById("bl-count");
    const el = document.getElementById("bl-list");
    const arr = Array.isArray(state.blacklist) ? state.blacklist : [];
    if (cnt) cnt.textContent = String(arr.length);
    if (!el) return;
    if (!arr.length) {
      el.innerHTML = `<div class="mkt-dd-empty">暂无屏蔽卖家，点挂单右侧 🚫 可屏蔽钓鱼压价卖家</div>`;
      return;
    }
    el.innerHTML = arr.map((acct) => (
      `<div class="mkt-dd-item">` +
        `<span class="mkt-dd-item-title mono">${escHtml(acct)}</span>` +
        `<button type="button" class="mkt-link-btn" data-unblock="${escHtml(acct)}" title="解除屏蔽">解除</button>` +
      `</div>`
    )).join("");
    el.querySelectorAll("[data-unblock]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        unblockSeller(btn.getAttribute("data-unblock"));
      });
    });
  }

  async function blockSeller(account) {
    const acct = String(account || "").trim();
    if (!acct) return;
    const a = api();
    if (a && typeof a.market_blacklist_add === "function") {
      try {
        const r = await a.market_blacklist_add(acct);
        if (r && Array.isArray(r.blacklist)) state.blacklist = r.blacklist;
      } catch (_) {}
    }
    if (!isSellerBlacklisted(acct)) {
      state.blacklist.unshift(acct);
    }
    renderBlacklist();
    renderResults();
    showToast(`已屏蔽卖家「${acct}」，其所有挂单已隐藏`);
  }

  async function unblockSeller(account) {
    const acct = String(account || "").trim();
    if (!acct) return;
    const a = api();
    if (a && typeof a.market_blacklist_remove === "function") {
      try {
        const r = await a.market_blacklist_remove(acct);
        if (r && Array.isArray(r.blacklist)) state.blacklist = r.blacklist;
      } catch (_) {}
    }
    state.blacklist = state.blacklist.filter((x) => String(x || "").toLowerCase() !== acct.toLowerCase());
    renderBlacklist();
    renderResults();
    showToast(`已解除屏蔽「${acct}」`);
  }

  function closeDrawers() {
    for (const id of ["drawer-bookmarks", "drawer-history", "drawer-blacklist"]) {
      const el = document.getElementById(id);
      if (el) el.hidden = true;
    }
  }

  function toggleDrawer(which) {
    const idMap = {
      bookmarks: "drawer-bookmarks",
      history: "drawer-history",
      blacklist: "drawer-blacklist",
    };
    const targetId = idMap[which];
    for (const [k, id] of Object.entries(idMap)) {
      const el = document.getElementById(id);
      if (!el) continue;
      if (k === which) el.hidden = !el.hidden;
      else el.hidden = true;
    }
    if (targetId === "drawer-blacklist") renderBlacklist();
  }

  // ------------------------------------------------------------------
  // Item Autocomplete Combobox + Clipboard Equipment Import
  // ------------------------------------------------------------------
  function renderSelectedItemChip() {
    const tab = activeTab();
    const chip = document.getElementById("selected-item-chip");
    const clr = document.getElementById("btn-clear-item");
    const inp = document.getElementById("f-item-search");
    if (tab && tab.selectedItem) {
      const it = tab.selectedItem;
      const lbl = it.cn || it.name || it.type;
      const enSub = it.en && it.en !== lbl ? ` (${it.en})` : "";
      if (chip) {
        chip.hidden = false;
        chip.innerHTML =
          `<span>已锁定：<strong>${escHtml(lbl)}</strong><span style="opacity:.72">${escHtml(enSub)}</span></span>` +
          `<button type="button" class="mkt-dd-del" onclick="PoE2MarketUI.clearItemSelection()" title="清除">✕</button>`;
      }
      if (clr) clr.hidden = false;
    } else {
      if (chip) chip.hidden = true;
      if (clr) clr.hidden = !(inp && inp.value.trim());
    }
  }

  function selectItem(it) {
    const tab = activeTab();
    if (tab) tab.selectedItem = it;
    const inp = document.getElementById("f-item-search");
    const dd = document.getElementById("item-suggest-list");
    if (inp) {
      inp.value = it.cn || it.name || it.type;
      inp.setAttribute("aria-expanded", "false");
    }
    if (dd) dd.hidden = true;
    state.itemSuggestHits = [];
    state.itemSuggestIdx = -1;
    renderSelectedItemChip();
  }

  function clearItemSelection() {
    const tab = activeTab();
    if (tab) tab.selectedItem = null;
    const inp = document.getElementById("f-item-search");
    const dd = document.getElementById("item-suggest-list");
    if (inp) {
      inp.value = "";
      inp.setAttribute("aria-expanded", "false");
    }
    if (dd) dd.hidden = true;
    renderSelectedItemChip();
  }

  async function importFromClipboard() {
    const a = api();
    if (!a || typeof a.market_import_clipboard !== "function") {
      showToast("当前桌面桥接暂未挂载剪贴板导入接口");
      return;
    }
    const btn = document.getElementById("btn-import-clipboard");
    if (btn) { btn.disabled = true; btn.textContent = "📋 解析中…"; }
    try {
      const res = await a.market_import_clipboard();
      if (!res || !res.ok || !res.params) {
        showToast((res && res.error) || "剪贴板中没有可识别的 PoE2 装备文本", 3200);
        return;
      }
      applyParamsToForm(res.params);
      const tab = activeTab();
      if (tab) {
        tab.title = String(res.parsed_title || res.summary || "剪贴板装备").slice(0, 14);
        renderTabBar();
      }
      const modHint = res.total_mods
        ? `（已默认勾选 ${res.enabled_mods}/${res.total_mods} 条核心词缀，其余可一键勾选）`
        : "";
      showToast(`已导入「${res.parsed_title || res.summary}」${modHint}`, 3400);
    } catch (e) {
      showToast(`导入剪贴板失败：${String(e).slice(0, 80)}`, 3000);
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "📋 粘贴装备填表"; }
    }
  }

  function renderItemSuggestions() {
    const dd = document.getElementById("item-suggest-list");
    const inp = document.getElementById("f-item-search");
    if (!dd) return;
    if (!state.itemSuggestHits.length) {
      dd.hidden = true;
      if (inp) inp.setAttribute("aria-expanded", "false");
      return;
    }
    dd.innerHTML = state.itemSuggestHits.map((it, idx) => (
      `<div class="mkt-sug-row${idx === state.itemSuggestIdx ? " is-active" : ""}" role="option" data-idx="${idx}">` +
        `<div class="mkt-sug-main">` +
          `<span class="mkt-sug-cn${it.unique ? " is-unique" : ""}">${escHtml(it.cn)}</span>` +
          `<span class="mkt-sug-en">${escHtml(it.en)}</span>` +
        `</div>` +
        `<span class="mkt-sug-badge ${it.unique ? "badge-unique" : "badge-base"}">${it.unique ? "传奇" : "底材"}</span>` +
      `</div>`
    )).join("");
    dd.hidden = false;
    if (inp) inp.setAttribute("aria-expanded", "true");
    dd.querySelectorAll(".mkt-sug-row").forEach((row) => {
      row.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        const i = Number(row.getAttribute("data-idx"));
        if (state.itemSuggestHits[i]) selectItem(state.itemSuggestHits[i]);
      });
    });
  }

  function bindItemAutocomplete() {
    const inp = document.getElementById("f-item-search");
    if (!inp) return;
    inp.addEventListener("input", () => {
      const tab = activeTab();
      if (tab) tab.selectedItem = null;
      renderSelectedItemChip();
      const q = inp.value.trim();
      clearTimeout(state.itemSuggestTimer);
      if (!q) {
        state.itemSuggestHits = [];
        renderItemSuggestions();
        return;
      }
      state.itemSuggestTimer = setTimeout(async () => {
        const a = api();
        if (!a) return;
        const cat = (document.getElementById("f-category") || {}).value || "";
        const hits = await a.market_suggest_items(q, 18, cat);
        state.itemSuggestHits = Array.isArray(hits) ? hits : [];
        state.itemSuggestIdx = state.itemSuggestHits.length ? 0 : -1;
        renderItemSuggestions();
      }, 90);
    });
    inp.addEventListener("keydown", (ev) => {
      const dd = document.getElementById("item-suggest-list");
      const open = dd && !dd.hidden && state.itemSuggestHits.length > 0;
      if (ev.key === "ArrowDown" && open) {
        ev.preventDefault();
        state.itemSuggestIdx = (state.itemSuggestIdx + 1) % state.itemSuggestHits.length;
        renderItemSuggestions();
      } else if (ev.key === "ArrowUp" && open) {
        ev.preventDefault();
        state.itemSuggestIdx = (state.itemSuggestIdx - 1 + state.itemSuggestHits.length) % state.itemSuggestHits.length;
        renderItemSuggestions();
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        if (open && state.itemSuggestIdx >= 0 && state.itemSuggestHits[state.itemSuggestIdx]) {
          selectItem(state.itemSuggestHits[state.itemSuggestIdx]);
        }
        runSearch();
      } else if (ev.key === "Escape" && open) {
        ev.stopPropagation();
        dd.hidden = true;
      }
    });
    inp.addEventListener("blur", () => {
      setTimeout(() => {
        const dd = document.getElementById("item-suggest-list");
        if (dd) dd.hidden = true;
      }, 160);
    });
  }

  // ------------------------------------------------------------------
  // Stat Filter Groups (All 6 Operators, Weight, Relax, Quick Pseudo)
  // ------------------------------------------------------------------
  function getGroups() {
    const tab = activeTab();
    if (!tab.statGroups || !tab.statGroups.length) {
      tab.statGroups = [makeEmptyGroup("and")];
    }
    return tab.statGroups;
  }

  function addStatGroup() {
    const groups = getGroups();
    groups.push(makeEmptyGroup("count"));
    renderStatGroups();
  }

  function removeStatGroup(gid) {
    const tab = activeTab();
    const groups = getGroups();
    if (groups.length <= 1) {
      groups[0].filters = [];
      groups[0].type = "and";
      groups[0].min = "";
      groups[0].max = "";
      groups[0].disabled = false;
    } else {
      tab.statGroups = groups.filter((g) => g.id !== gid);
    }
    renderStatGroups();
  }

  function normalizeStatBadgeType(sid, rawT) {
    const pref = String(sid || "").split(".")[0] || "explicit";
    if (pref === "rune") return "augment";
    if (rawT === "rune") return "augment";
    return rawT || pref;
  }

  function addStatToGroup(gid, stObj) {
    const groups = getGroups();
    let grp = groups.find((g) => g.id === gid) || groups.find((g) => !g.disabled) || groups[0];
    if (!grp) {
      grp = makeEmptyGroup("and");
      groups.push(grp);
    }
    const sid = String(stObj.id || "").trim();
    if (!sid) return;
    if (grp.filters.some((f) => f.id === sid)) {
      showToast(`该词缀已在当前条件组中：${stObj.cn}`);
      return;
    }
    const badgeT = normalizeStatBadgeType(sid, stObj.t);
    const minStr = stObj.min != null ? String(stObj.min) : "";
    const maxStr = stObj.max != null ? String(stObj.max) : "";
    grp.filters.push({
      id: sid,
      t: badgeT,
      type_cn: stObj.type_cn || TYPE_CN_MAP[badgeT] || "显性",
      cn: stObj.cn || stObj.en || sid,
      en: stObj.en || "",
      min: minStr,
      max: maxStr,
      origMin: minStr,
      origMax: maxStr,
      weight: stObj.weight != null ? String(stObj.weight) : "",
      disabled: Boolean(stObj.disabled),
    });
    renderStatGroups();
  }

  function quickAddPseudo(key) {
    const spec = QUICK_PSEUDOS[key];
    if (!spec) return;
    const groups = getGroups();
    const target = groups.find((g) => !g.disabled) || groups[0];
    addStatToGroup(target.id, spec);
    showToast(`已速填综合词缀：${spec.cn} ≥ ${spec.min}`);
  }

  function relaxGroupNumbers(gid, factor) {
    const grp = getGroups().find((g) => g.id === gid);
    if (!grp || !grp.filters.length) return;
    let changed = 0;
    for (const f of grp.filters) {
      if (f.disabled) continue;
      if (f.origMin === undefined) f.origMin = f.min;
      if (f.origMax === undefined) f.origMax = f.max;

      const baseMin = f.origMin !== "" ? Number(f.origMin) : NaN;
      const baseMax = f.origMax !== "" ? Number(f.origMax) : NaN;
      if (Number.isFinite(baseMin)) {
        if (factor === 1) {
          f.min = String(f.origMin);
        } else {
          const v = baseMin * factor;
          f.min = String(Math.abs(baseMin) >= 10 ? Math.floor(v) : Number(v.toFixed(1)));
        }
        changed++;
      } else if (Number.isFinite(baseMax) && baseMax < 0) {
        if (factor === 1) {
          f.max = String(f.origMax);
        } else {
          const v = baseMax * factor;
          f.max = String(Math.abs(baseMax) >= 10 ? Math.ceil(v) : Number(v.toFixed(1)));
        }
        changed++;
      }
    }
    renderStatGroups();
    if (changed > 0) {
      showToast(factor === 1 ? "已恢复组内精确原值" : `已将组内 ${changed} 条数值放宽 ${Math.round((1 - factor) * 100)}%`);
    } else {
      showToast("当前组内没有已填下限数值的词缀");
    }
  }

  function renderStatSuggestions(gid) {
    const dd = document.getElementById(`sg-sug-${gid}`);
    if (!dd) return;
    const hits = state.statSuggestHits[gid] || [];
    const activeIdx = state.statSuggestIdx[gid] ?? -1;
    if (!hits.length) {
      dd.hidden = true;
      return;
    }
    dd.innerHTML = hits.map((st, idx) => {
      const bt = normalizeStatBadgeType(st.id, st.t);
      const aff = window.PoE2Affinity && (window.PoE2Affinity.findByStatId(st.id) || window.PoE2Affinity.findInText(st.cn || st.en));
      const affAttr = aff ? ` data-affinity-en="${escHtml(aff.en)}"` : "";
      const affChip = aff ? `<span class="aff-hint-chip">✦ ${escHtml(aff.tag)}</span>` : "";
      return (
        `<div class="mkt-sug-row${idx === activeIdx ? " is-active" : ""}${aff ? " has-affinity" : ""}" data-idx="${idx}"${affAttr}>` +
          `<div class="mkt-sug-main">` +
            `<span class="mkt-sug-cn">${escHtml(st.cn)}${affChip}</span>` +
            `<span class="mkt-sug-en">${escHtml(st.en)}</span>` +
          `</div>` +
          `<span class="mkt-sug-badge badge-${escHtml(bt)}">${escHtml(st.type_cn || TYPE_CN_MAP[bt] || bt)}</span>` +
        `</div>`
      );
    }).join("");
    dd.hidden = false;
    dd.querySelectorAll(".mkt-sug-row").forEach((row) => {
      row.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        const i = Number(row.getAttribute("data-idx"));
        if (hits[i]) {
          addStatToGroup(gid, hits[i]);
          const inp = document.getElementById(`sg-inp-${gid}`);
          if (inp) inp.value = "";
          state.statSuggestHits[gid] = [];
          dd.hidden = true;
        }
      });
    });
  }

  function renderStatGroups() {
    const box = document.getElementById("stat-groups-container");
    if (!box) return;
    const groups = getGroups();
    box.innerHTML = groups.map((grp, gIdx) => {
      const isWeight = grp.type === "weight" || grp.type === "weight2";
      const showGroupRange = grp.type === "count" || isWeight;
      const opMeta = STAT_GROUP_OPERATORS.find((o) => o.id === grp.type) || STAT_GROUP_OPERATORS[0];
      const guestWeightHint = isWeight && !state.hasCookie
        ? `${opMeta.hint} · 游客自动本地算分（绑 POESESSID 享全库加权）`
        : opMeta.hint;

      const rowsHtml = (grp.filters || []).map((f, fIdx) => {
        const badgeT = normalizeStatBadgeType(f.id, f.t);
        const badgeCls = `badge-${escHtml(badgeT)}`;
        const labelTxt = state.bilingual && f.en && f.en !== f.cn ? `${f.cn} (${f.en})` : f.cn;
        const aff = window.PoE2Affinity && (window.PoE2Affinity.findByStatId(f.id) || window.PoE2Affinity.findInText(f.cn || f.en));
        const affAttr = aff ? ` data-affinity-en="${escHtml(aff.en)}"` : "";
        return (
          `<div class="mkt-stat-row${isWeight ? " has-weight" : ""}${f.disabled ? " is-disabled" : ""}${aff ? " has-affinity" : ""}"${affAttr}>` +
            `<input type="checkbox" ${f.disabled ? "" : "checked"} data-sg-chk="${escHtml(grp.id)}" data-fidx="${fIdx}" title="启用/暂禁该词缀" />` +
            `<div class="mkt-stat-label" title="${escHtml(f.cn + (f.en ? "\n" + f.en : "") + "\n[" + f.id + "]")}">` +
              `<span class="mkt-sug-badge ${badgeCls}">${escHtml(f.type_cn || TYPE_CN_MAP[badgeT] || "显性")}</span>` +
              `<span class="mkt-stat-txt">${escHtml(labelTxt)}${aff ? `<span class="aff-hint-chip">✦ ${escHtml(aff.tag)}</span>` : ""}</span>` +
            `</div>` +
            `<input type="number" class="mkt-num" placeholder="最低" step="any" value="${escHtml(f.min)}" data-sg-min="${escHtml(grp.id)}" data-fidx="${fIdx}" />` +
            `<input type="number" class="mkt-num" placeholder="最高" step="any" value="${escHtml(f.max)}" data-sg-max="${escHtml(grp.id)}" data-fidx="${fIdx}" />` +
            (isWeight
              ? `<input type="number" class="mkt-num mkt-stat-weight" placeholder="权重1" step="any" value="${escHtml(f.weight != null ? f.weight : "")}" data-sg-wt="${escHtml(grp.id)}" data-fidx="${fIdx}" title="词缀权重（留空默认为 1，可填负数惩罚）" />`
              : "") +
            `<button type="button" class="mkt-dd-del" data-sg-del="${escHtml(grp.id)}" data-fidx="${fIdx}" title="移除词缀">✕</button>` +
          `</div>`
        );
      }).join("");

      const opOptionsHtml = STAT_GROUP_OPERATORS.map((op) =>
        `<option value="${op.id}"${grp.type === op.id ? " selected" : ""}>${escHtml(op.label)}</option>`
      ).join("");

      return (
        `<div class="mkt-stat-group${grp.disabled ? " is-disabled" : ""}" data-gid="${escHtml(grp.id)}">` +
          `<div class="mkt-sg-head">` +
            `<input type="checkbox" ${grp.disabled ? "" : "checked"} data-sg-gen="${escHtml(grp.id)}" title="启用/暂禁整个词缀组" />` +
            `<select class="mkt-select mkt-sg-type" data-sg-type="${escHtml(grp.id)}" aria-label="词缀组逻辑运算符">${opOptionsHtml}</select>` +
            (showGroupRange
              ? `<input type="number" class="mkt-num mkt-sg-min" placeholder="${isWeight ? "总分≥" : "≥条"}" step="any" value="${escHtml(grp.min != null ? grp.min : "")}" data-sg-gmin="${escHtml(grp.id)}" title="${isWeight ? "最低加权总分" : "最少满足条数"}" />` +
                `<input type="number" class="mkt-num mkt-sg-max" placeholder="${isWeight ? "总分≤" : "≤条"}" step="any" value="${escHtml(grp.max != null ? grp.max : "")}" data-sg-gmax="${escHtml(grp.id)}" title="${isWeight ? "最高加权总分" : "最多满足条数"}" />`
              : "") +
            (gIdx > 0 || (grp.filters && grp.filters.length > 0)
              ? `<button type="button" class="mkt-dd-del" data-sg-rm="${escHtml(grp.id)}" title="清空/移除此组">✕</button>`
              : "") +
          `</div>` +
          `<div class="mkt-sg-subbar">` +
            `<span class="mkt-sg-hint${isWeight && !state.hasCookie ? " is-guest-warn" : ""}">${escHtml(guestWeightHint)}</span>` +
            ((grp.filters && grp.filters.length > 0)
              ? `<div class="mkt-sg-relax">` +
                  `<button type="button" class="mkt-sg-relax-btn" data-sg-relax="${escHtml(grp.id)}" data-factor="0.9" title="组内词缀下限整体放宽 10%">-10%</button>` +
                  `<button type="button" class="mkt-sg-relax-btn" data-sg-relax="${escHtml(grp.id)}" data-factor="0.8" title="组内词缀下限整体放宽 20%">-20%</button>` +
                  `<button type="button" class="mkt-sg-relax-btn" data-sg-relax="${escHtml(grp.id)}" data-factor="1" title="恢复组内精确原值">精确</button>` +
                `</div>`
              : "") +
          `</div>` +
          (rowsHtml ? `<div class="mkt-sg-rows">${rowsHtml}</div>` : "") +
          `<div class="mkt-combo-wrap">` +
            `<input type="text" id="sg-inp-${escHtml(grp.id)}" class="mkt-input" placeholder="+ 添加词缀（移速 / 生命 / 火抗 / 精魂 / 渎灵 / 结界 / 涂油…）" autocomplete="off" spellcheck="false" />` +
            `<div class="mkt-suggest-list" id="sg-sug-${escHtml(grp.id)}" hidden></div>` +
          `</div>` +
        `</div>`
      );
    }).join("");

    // Bind group controls
    box.querySelectorAll("[data-sg-gen]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const g = groups.find((x) => x.id === chk.getAttribute("data-sg-gen"));
        if (g) {
          g.disabled = !chk.checked;
          chk.closest(".mkt-stat-group").classList.toggle("is-disabled", g.disabled);
        }
      });
    });
    box.querySelectorAll("[data-sg-type]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const g = groups.find((x) => x.id === sel.getAttribute("data-sg-type"));
        if (g) {
          g.type = sel.value;
          if (g.type === "count" && !g.min) g.min = "1";
          if (g.type === "weight" || g.type === "weight2") {
            const sortEl = document.getElementById("f-sort");
            if (sortEl && sortEl.value === "price_asc" && Array.from(sortEl.options).some((o) => o.value === "statgroup_0_desc")) {
              showToast("提示：排序方式可切换为「按加权总分 ↓」查看最高分装备", 2800);
            }
          }
          renderStatGroups();
        }
      });
    });
    box.querySelectorAll("[data-sg-gmin]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = groups.find((x) => x.id === inp.getAttribute("data-sg-gmin"));
        if (g) g.min = inp.value;
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") runSearch(); });
    });
    box.querySelectorAll("[data-sg-gmax]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = groups.find((x) => x.id === inp.getAttribute("data-sg-gmax"));
        if (g) g.max = inp.value;
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") runSearch(); });
    });
    box.querySelectorAll("[data-sg-rm]").forEach((btn) => {
      btn.addEventListener("click", () => removeStatGroup(btn.getAttribute("data-sg-rm")));
    });
    box.querySelectorAll("[data-sg-relax]").forEach((btn) => {
      btn.addEventListener("click", () => {
        relaxGroupNumbers(btn.getAttribute("data-sg-relax"), Number(btn.getAttribute("data-factor")));
      });
    });
    box.querySelectorAll("[data-sg-chk]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const g = groups.find((x) => x.id === chk.getAttribute("data-sg-chk"));
        const i = Number(chk.getAttribute("data-fidx"));
        if (g && g.filters[i]) {
          g.filters[i].disabled = !chk.checked;
          chk.closest(".mkt-stat-row").classList.toggle("is-disabled", !chk.checked);
        }
      });
    });
    box.querySelectorAll("[data-sg-min]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = groups.find((x) => x.id === inp.getAttribute("data-sg-min"));
        const i = Number(inp.getAttribute("data-fidx"));
        if (g && g.filters[i]) {
          g.filters[i].min = inp.value;
          g.filters[i].origMin = inp.value;
        }
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") runSearch(); });
    });
    box.querySelectorAll("[data-sg-max]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = groups.find((x) => x.id === inp.getAttribute("data-sg-max"));
        const i = Number(inp.getAttribute("data-fidx"));
        if (g && g.filters[i]) {
          g.filters[i].max = inp.value;
          g.filters[i].origMax = inp.value;
        }
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") runSearch(); });
    });
    box.querySelectorAll("[data-sg-wt]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = groups.find((x) => x.id === inp.getAttribute("data-sg-wt"));
        const i = Number(inp.getAttribute("data-fidx"));
        if (g && g.filters[i]) g.filters[i].weight = inp.value;
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") runSearch(); });
    });
    box.querySelectorAll("[data-sg-del]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const g = groups.find((x) => x.id === btn.getAttribute("data-sg-del"));
        const i = Number(btn.getAttribute("data-fidx"));
        if (g && g.filters[i]) {
          g.filters.splice(i, 1);
          renderStatGroups();
        }
      });
    });

    // Bind stat autocomplete for each group
    for (const grp of groups) {
      const gid = grp.id;
      const inp = document.getElementById(`sg-inp-${gid}`);
      if (!inp) continue;
      inp.addEventListener("input", () => {
        const q = inp.value.trim();
        clearTimeout(state.statSuggestTimers[gid]);
        if (!q) {
          state.statSuggestHits[gid] = [];
          renderStatSuggestions(gid);
          return;
        }
        state.statSuggestTimers[gid] = setTimeout(async () => {
          const a = api();
          if (!a) return;
          const hits = await a.market_suggest_stats(q, 24, "");
          state.statSuggestHits[gid] = Array.isArray(hits) ? hits : [];
          state.statSuggestIdx[gid] = state.statSuggestHits[gid].length ? 0 : -1;
          renderStatSuggestions(gid);
        }, 90);
      });
      inp.addEventListener("keydown", (ev) => {
        const dd = document.getElementById(`sg-sug-${gid}`);
        const hits = state.statSuggestHits[gid] || [];
        const open = dd && !dd.hidden && hits.length > 0;
        if (ev.key === "ArrowDown" && open) {
          ev.preventDefault();
          state.statSuggestIdx[gid] = ((state.statSuggestIdx[gid] ?? -1) + 1) % hits.length;
          renderStatSuggestions(gid);
        } else if (ev.key === "ArrowUp" && open) {
          ev.preventDefault();
          state.statSuggestIdx[gid] = ((state.statSuggestIdx[gid] ?? 0) - 1 + hits.length) % hits.length;
          renderStatSuggestions(gid);
        } else if (ev.key === "Enter") {
          ev.preventDefault();
          const idx = state.statSuggestIdx[gid] ?? 0;
          if (open && hits[idx]) {
            addStatToGroup(gid, hits[idx]);
            inp.value = "";
            state.statSuggestHits[gid] = [];
            dd.hidden = true;
          } else if (!inp.value.trim()) {
            runSearch();
          }
        } else if (ev.key === "Escape" && open) {
          ev.stopPropagation();
          dd.hidden = true;
        }
      });
      inp.addEventListener("blur", () => {
        setTimeout(() => {
          const dd = document.getElementById(`sg-sug-${gid}`);
          if (dd) dd.hidden = true;
        }, 160);
      });
    }
  }

  // ------------------------------------------------------------------
  // Collect & Apply Form Params
  // ------------------------------------------------------------------
  function collectParams() {
    const tab = activeTab();
    const params = {};
    const inp = document.getElementById("f-item-search");
    if (tab && tab.selectedItem) {
      if (tab.selectedItem.name) params.item_name = tab.selectedItem.name;
      if (tab.selectedItem.type) params.item_type = tab.selectedItem.type;
      if (tab.selectedItem.disc) params.item_disc = tab.selectedItem.disc;
      params.item_label = tab.selectedItem.cn || tab.selectedItem.name || tab.selectedItem.type;
    } else if (inp && inp.value.trim()) {
      params.term = inp.value.trim();
    }
    for (const [elId, key] of FIELD_MAP) {
      const el = document.getElementById(elId);
      if (!el) continue;
      const v = String(el.value || "").trim();
      if (v !== "") params[key] = v;
    }
    const colEl = document.getElementById("f-collapse");
    if (colEl && colEl.checked) params.collapse = "true";
    params.stat_groups = getGroups().map((g) => ({
      type: g.type,
      min: g.min,
      max: g.max,
      disabled: Boolean(g.disabled),
      filters: (g.filters || []).map((f) => ({
        id: f.id,
        t: f.t,
        type_cn: f.type_cn,
        cn: f.cn,
        en: f.en,
        min: f.min,
        max: f.max,
        weight: f.weight,
        disabled: Boolean(f.disabled),
      })),
    }));
    return params;
  }

  function resetAll() {
    clearItemSelection();
    for (const [elId] of FIELD_MAP) {
      const el = document.getElementById(elId);
      if (el) el.value = "";
    }
    const stEl = document.getElementById("f-status");
    if (stEl) stEl.value = state.realm === "cn" ? "securable" : "available";
    const sortEl = document.getElementById("f-sort");
    if (sortEl) sortEl.value = "price_asc";
    const colEl = document.getElementById("f-collapse");
    if (colEl) colEl.checked = false;
    const tab = activeTab();
    if (tab) {
      tab.statGroups = [makeEmptyGroup("and")];
      tab.formParams = {};
    }
    renderStatGroups();
  }

  function applyParamsToForm(params, opts = {}) {
    const tab = activeTab();
    clearItemSelection();
    for (const [elId] of FIELD_MAP) {
      const el = document.getElementById(elId);
      if (el) el.value = "";
    }
    const stEl = document.getElementById("f-status");
    if (stEl) stEl.value = state.realm === "cn" ? "securable" : "available";
    const sortEl = document.getElementById("f-sort");
    if (sortEl) sortEl.value = "price_asc";
    const colEl = document.getElementById("f-collapse");
    if (colEl) colEl.checked = false;

    const p = params && typeof params === "object" ? params : {};

    if (opts.keepSelectedItem) {
      selectItem(opts.keepSelectedItem);
    } else if (p.item_name || p.item_type) {
      selectItem({
        name: p.item_name || "",
        type: p.item_type || "",
        disc: p.item_disc || "",
        cn: p.item_label || p.item_name || p.item_type,
        en: [p.item_name, p.item_type].filter(Boolean).join(" "),
        unique: Boolean(p.item_name),
      });
    } else if (p.term) {
      const inp = document.getElementById("f-item-search");
      if (inp) inp.value = p.term;
      renderSelectedItemChip();
    }

    for (const [elId, key] of FIELD_MAP) {
      let val = p[key];
      if ((val === undefined || val === null || val === "") && key === "fractured_item" && p.fractured !== undefined) {
        val = p.fractured;
      }
      if (val !== undefined && val !== null && val !== "") {
        const el = document.getElementById(elId);
        if (el) el.value = String(val);
      }
    }
    if (colEl) colEl.checked = String(p.collapse || "") === "true";

    if (opts.keepTabGroups && Array.isArray(opts.keepTabGroups) && opts.keepTabGroups.length) {
      tab.statGroups = opts.keepTabGroups;
    } else if (Array.isArray(p.stat_groups) && p.stat_groups.length > 0) {
      tab.statGroups = p.stat_groups.map((g) => ({
        id: `sg_${nextGroupSeq++}`,
        type: g.type || "and",
        min: g.min != null ? String(g.min) : "",
        max: g.max != null ? String(g.max) : "",
        disabled: Boolean(g.disabled),
        filters: (g.filters || []).map((f) => {
          const sid = String(f.id || "");
          const bt = normalizeStatBadgeType(sid, f.t);
          const minS = f.min != null ? String(f.min) : "";
          const maxS = f.max != null ? String(f.max) : "";
          return {
            id: sid,
            t: bt,
            type_cn: f.type_cn || TYPE_CN_MAP[bt] || "显性",
            cn: f.cn || f.en || sid,
            en: f.en || "",
            min: minS,
            max: maxS,
            origMin: minS,
            origMax: maxS,
            weight: f.weight != null ? String(f.weight) : "",
            disabled: Boolean(f.disabled),
          };
        }),
      }));
    } else {
      tab.statGroups = [makeEmptyGroup("and")];
    }
    renderStatGroups();

    for (const [foldId, keys] of Object.entries(FOLD_KEY_GROUPS)) {
      const foldEl = document.getElementById(foldId);
      if (foldEl) {
        foldEl.open = keys.some((k) => p[k] !== undefined && p[k] !== null && p[k] !== "");
      }
    }
  }

  // ------------------------------------------------------------------
  // Price Distribution Stats Bar
  // ------------------------------------------------------------------
  function fmtExOrDiv(exVal, d2e) {
    const e = Number(exVal || 0);
    if (e <= 0) return "—";
    if (d2e > 0 && e >= d2e * 0.85) {
      return `${(e / d2e).toFixed(2)}D (${Math.round(e)}E)`;
    }
    return `${e >= 10 ? Math.round(e) : e.toFixed(1)}E`;
  }

  function renderPriceStatsBar(blHiddenCount = 0) {
    const tab = activeTab();
    const bar = document.getElementById("mkt-price-stats-bar");
    const metricsEl = document.getElementById("mkt-ps-metrics");
    const histEl = document.getElementById("mkt-ps-hist");
    const susBadge = document.getElementById("suspect-cnt-badge");
    const blPill = document.getElementById("mkt-bl-hidden-pill");
    if (!bar || !tab) return;

    const ps = tab.priceStats;
    if (tab.isSearching || tab.errorText || !ps || !ps.count || ps.median_ex === undefined) {
      bar.hidden = true;
      return;
    }
    const d2e = Number((state.meta && state.meta.rates && state.meta.rates.d2e) || 150);
    bar.hidden = false;

    if (metricsEl) {
      const medD = ps.median_div >= 0.2 ? `${ps.median_div}D / ` : "";
      metricsEl.innerHTML =
        `<span class="mkt-ps-kv"><span>最低</span><strong class="mono">${escHtml(fmtExOrDiv(ps.min_ex, d2e))}</strong></span>` +
        `<span class="mkt-ps-kv is-med" title="${escHtml(ps.denoise_warning || "剔除离群压价后的真实成交参考中位价")}"><span>去噪中位</span><strong class="mono">${escHtml(medD)}${escHtml(ps.median_ex)}E</strong></span>` +
        `<span class="mkt-ps-kv"><span>P75</span><strong class="mono">${escHtml(fmtExOrDiv(ps.p75_ex, d2e))}</strong></span>` +
        `<span class="mkt-ps-kv"><span>均价</span><strong class="mono">${escHtml(fmtExOrDiv(ps.avg_ex, d2e))}</strong></span>`;
    }

    if (histEl) {
      const hist = Array.isArray(ps.histogram) ? ps.histogram : [];
      histEl.hidden = !hist.length;
      histEl.innerHTML = hist.map((b) =>
        `<div class="mkt-ps-bar-wrap" title="区间 ${escHtml(b.label)}：${b.count} 件挂单">` +
          `<div class="mkt-ps-bar" style="height:${Math.max(12, Number(b.pct || 0))}%"></div>` +
        `</div>`
      ).join("");
    }

    if (susBadge) {
      susBadge.textContent = ps.suspect_count > 0 ? `(${ps.suspect_count})` : "";
    }
    if (blPill) {
      if (blHiddenCount > 0) {
        blPill.hidden = false;
        blPill.textContent = `🚫 已隐 ${blHiddenCount} 条`;
      } else {
        blPill.hidden = true;
      }
    }
  }

  function toggleHideSuspects(flag) {
    const tab = activeTab();
    if (!tab) return;
    tab.hideSuspects = Boolean(flag);
    renderResults();
  }

  // ------------------------------------------------------------------
  // Search Execution, Card Rendering & Inline AI Verdict
  // ------------------------------------------------------------------
  function flagClass(fl) {
    if (fl === "双瓦") return "flag-double";
    if (fl === "已圣化") return "flag-sanctified";
    if (fl === "已亵渎") return "flag-desecrated";
    if (fl === "瓦尔培育") return "flag-mutated";
    if (fl === "闪光") return "flag-foil";
    return "";
  }

  function renderCardHtml(it, idx, tab) {
    const titleCn = it.name_cn && it.name_cn !== it.type_cn ? it.name_cn : (it.type_cn || it.name_en || it.type_en);
    const baseCn = it.name_cn && it.name_cn !== it.type_cn ? it.type_cn : "";
    const enFull = [it.name_en, it.type_en].filter(Boolean).join(" · ");

    const isNew = tab && tab.liveNewIds && tab.liveNewIds.has(it.id);
    const isSuspect = Boolean(it.suspect);
    const staleReason = getListingStaleReason(it, tab);
    const isStale = Boolean(staleReason);
    const cdInfo = formatCooldownBadge(it.id);
    const isCooling = Boolean(cdInfo && cdInfo.cooling);

    const statsHtml = (it.stats_summary || []).map((s) =>
      `<span class="mkt-stat-pill mono">${escHtml(s.k)} ${escHtml(s.v)}</span>`
    ).join("");
    const propsHtml = (it.prop_badges || []).map((p) =>
      `<span class="mkt-prop-pill">${escHtml(p)}</span>`
    ).join("");
    const flagsHtml = (it.flags || []).map((fl) =>
      `<span class="mkt-flag-pill ${flagClass(fl)}">${escHtml(fl)}</span>`
    ).join("");

    // Open Prefix / Open Suffix pills for Rare items
    let openSlotsHtml = "";
    if (it.rarity === "rare") {
      if (typeof it.open_prefixes === "number" && it.open_prefixes > 0) {
        openSlotsHtml += `<span class="mkt-open-slot-pill mono" title="剩余可添加前缀空位">空${it.open_prefixes}前</span>`;
      }
      if (typeof it.open_suffixes === "number" && it.open_suffixes > 0) {
        openSlotsHtml += `<span class="mkt-open-slot-pill mono" title="剩余可添加后缀空位">空${it.open_suffixes}后</span>`;
      }
    }

    const weightPillHtml = (it.weighted_score !== undefined && it.weighted_score !== null)
      ? `<span class="mkt-weight-pill mono" title="按当前加权词缀组计算的综合评分">⚖ 加权分 ${escHtml(it.weighted_score)}</span>`
      : "";

    const modsHtml = (it.mods || []).map((m, mIdx) => {
      let tierHtml = "";
      if (m.tier) {
        const rk = Number(m.tier_rank || 99);
        const tcls = rk === 1 ? "tier-t1" : (rk === 2 ? "tier-t2" : (rk === 3 ? "tier-t3" : "tier-tx"));
        tierHtml = `<span class="mkt-tier-tag mono ${tcls}">${escHtml(m.tier)}</span>`;
      }
      const bondedHtml = m.bonded
        ? `<span class="mkt-bonded-pill" title="${escHtml(m.bonded_tip || "仅萨满升华/特定暗金生效")}">✦ 命定 · 仅萨满/特定暗金</span>`
        : "";
      const rngHtml = m.range ? `<span class="mkt-roll-rng mono">(${escHtml(m.range)})</span>` : "";
      const enHtml = state.bilingual && m.en && m.en !== m.cn
        ? `<span class="mkt-mod-en">${escHtml(m.en)}</span>` : "";
      const addBtn = m.stat_id
        ? `<button type="button" class="mkt-mod-add" data-add-idx="${idx}" data-add-midx="${mIdx}" title="将此词缀加入左侧筛选">+</button>`
        : "";
      const aff = window.PoE2Affinity && (
        window.PoE2Affinity.findByStatId(m.stat_id)
        || window.PoE2Affinity.findInText(m.cn)
        || window.PoE2Affinity.findInText(m.en)
      );
      const affAttr = aff ? ` data-affinity-en="${escHtml(aff.en)}"` : "";
      const affChip = aff ? `<span class="aff-hint-chip">✦ ${escHtml(aff.tag)}</span>` : "";
      return (
        `<div class="mkt-mod-line kind-${escHtml(m.kind || "explicit")}${m.bonded ? " is-bonded" : ""}${aff ? " has-affinity" : ""}"${affAttr}${m.bonded ? ` title="${escHtml(m.bonded_tip || "仅萨满升华/特定暗金生效")}"` : ""}>` +
          `<div class="mkt-mod-content">${tierHtml}${bondedHtml}<span class="mkt-mod-cn">${escHtml(m.cn)}</span>${affChip}${rngHtml}${enHtml}</div>` +
          `${addBtn}` +
        `</div>`
      );
    }).join("");

    const priceMain = it.amount > 0 ? `${it.amount} ${it.currency_short}` : "未标价";
    let priceEq = "";
    if (it.amount > 0) {
      if (it.currency !== "divine" && it.divine_eq >= 0.5) {
        priceEq = `≈ ${it.divine_eq} D · ${it.exalted_eq} E`;
      } else if (it.currency !== "exalted" && it.exalted_eq > 0) {
        priceEq = `≈ ${it.exalted_eq} E`;
      }
    }

    const sellerStatusHtml = it.is_instant_buyout
      ? `<span class="mkt-instant-pill">⚡ 异步直购${it.fee > 0 ? ` · ${it.fee.toLocaleString()}金` : ""}</span>`
      : (it.is_online
        ? `<span class="mkt-online-pill">● 在线${it.online_status ? ` (${escHtml(it.online_status)})` : ""}</span>`
        : `<span class="mkt-offline-pill">○ 离线</span>`);

    const primaryLabel = it.is_instant_buyout
      ? (state.hasCookie && it.hideout_token ? "⚡ 秒传藏身处购买" : "⚡ 去官盘秒传购买")
      : "💬 复制交易密语";

    const sellerAcct = it.account || it.ign || "";
    const aiHtml = (tab && tab.aiVerdicts && tab.aiVerdicts[it.id]) ? tab.aiVerdicts[it.id] : "";

    return (
      `<article class="mkt-card rarity-${escHtml(it.rarity || "normal")}${isSuspect ? " is-suspect" : ""}${isNew ? " is-live-new" : ""}${isStale ? " is-stale" : ""}" data-item-id="${escHtml(it.id)}">` +
        `<div class="mkt-card-visual">` +
          `<div class="mkt-icon-box">${it.icon ? `<img src="${escHtml(it.icon)}" alt="" loading="lazy" />` : "◆"}</div>` +
          (it.ilvl > 0 ? `<span class="mkt-ilvl-pill mono">iLvl ${it.ilvl}</span>` : "") +
          (it.sockets > 0 ? `<span class="mkt-ilvl-pill mono">${it.sockets} 孔</span>` : "") +
        `</div>` +
        `<div class="mkt-card-info">` +
          `<div class="mkt-card-title-row">` +
            (isNew && !isStale ? `<span class="mkt-new-pill">NEW</span>` : "") +
            (isStale ? `<span class="mkt-stale-badge">已售/过期 · ${escHtml(staleReason)}</span><button type="button" class="mkt-stale-restore" data-act-restore-stale="${escHtml(it.id)}" title="取消折叠并放回主列表">恢复</button>` : "") +
            `<span class="mkt-item-name">${escHtml(titleCn)}</span>` +
            (baseCn ? `<span class="mkt-item-base">${escHtml(baseCn)}</span>` : "") +
            (it.stack_size > 1 ? `<span class="mkt-prop-pill mono">×${it.stack_size}</span>` : "") +
            (isSuspect ? `<span class="mkt-suspect-pill" title="${escHtml(it.suspect_reason || "低价离群/同卖家压价")}">⚠️ 疑似压价</span>` : "") +
            `${weightPillHtml}` +
          `</div>` +
          (state.bilingual && enFull ? `<div class="mkt-item-en-sub">${escHtml(enFull)}</div>` : "") +
          (() => {
            const dropBadgeHtml = window.PoE2DropAtlas
              ? window.PoE2DropAtlas.renderBadgeHtml(it.name_en || it.type_en, titleCn)
              : "";
            return (statsHtml || propsHtml || openSlotsHtml || flagsHtml || dropBadgeHtml)
              ? `<div class="mkt-badges-row">${statsHtml}${openSlotsHtml}${propsHtml}${flagsHtml}${dropBadgeHtml}</div>`
              : "";
          })() +
          (modsHtml ? `<div class="mkt-mods-list">${modsHtml}</div>` : "") +
        `</div>` +
        `<div class="mkt-card-trade">` +
          `<div class="mkt-price-box">` +
            `<div class="mkt-price-main mono">${escHtml(priceMain)}</div>` +
            (priceEq ? `<div class="mkt-price-eq mono">${escHtml(priceEq)}</div>` : "") +
          `</div>` +
          `<div class="mkt-seller-box">` +
            `${sellerStatusHtml}` +
            `<div class="mkt-seller-row">` +
              `<span class="mkt-seller-ign" title="${escHtml(it.ign || it.account)}">${escHtml(it.ign || it.account || "匿名卖家")}</span>` +
              (sellerAcct ? `<button type="button" class="mkt-block-btn" data-act-block="${escHtml(sellerAcct)}" title="屏蔽该卖家账号（加入黑名单）">🚫</button>` : "") +
            `</div>` +
            (it.indexed_rel ? `<span class="mkt-listed-time">${escHtml(it.indexed_rel)}</span>` : "") +
          `</div>` +
          `<div class="mkt-trade-btns">` +
            `<button type="button" class="mkt-act-primary${it.is_instant_buyout ? " is-instant" : ""}${isCooling ? " is-cooling" : ""}" data-act-buy="${idx}">${primaryLabel}</button>` +
            `<div class="mkt-act-subrow-3">` +
              `<button type="button" class="mkt-act-sub${isCooling ? " is-cooling" : ""}" data-act-whisper="${idx}" title="复制官方交易密语到剪贴板">💬 密语</button>` +
              `<button type="button" class="mkt-act-sub is-ai" data-act-ai="${idx}" title="让 AI 评估是否捡漏与做装潜力">🤖 AI评值</button>` +
              `<button type="button" class="mkt-act-sub" data-act-portal="${idx}" title="在浏览器打开官盘市集">↗ 官盘</button>` +
            `</div>` +
            `<div class="mkt-cd-badge mono${cdInfo ? ` ${cdInfo.cls}` : ""}" data-cd-item-id="${escHtml(it.id || "")}"${cdInfo ? "" : " hidden"}>${cdInfo ? escHtml(cdInfo.text) : ""}</div>` +
          `</div>` +
        `</div>` +
        `${aiHtml}` +
      `</article>`
    );
  }

  function renderTabResultsArea() {
    const tab = activeTab();
    const welcome = document.getElementById("mkt-welcome-state");
    const listEl = document.getElementById("mkt-cards-list");
    const loadMoreWrap = document.getElementById("mkt-loadmore-wrap");
    const metaEl = document.getElementById("mkt-results-meta");
    if (!tab || !listEl) return;

    if (tab.isSearching) {
      if (welcome) welcome.hidden = true;
      if (loadMoreWrap) loadMoreWrap.hidden = true;
      renderPriceStatsBar(0);
      listEl.innerHTML = `<div class="mkt-loading-box"><div class="mkt-spinner"></div><div>正在直连官方 Trade2 实盘并转译简体中文…</div></div>`;
      return;
    }

    if (tab.errorText) {
      if (welcome) welcome.hidden = true;
      if (loadMoreWrap) loadMoreWrap.hidden = true;
      renderPriceStatsBar(0);
      if (metaEl) metaEl.innerHTML = `<span class="mkt-meta-main" style="color:var(--crimson)">检索未完成</span>`;
      const isNetTo = Boolean(tab.isNetworkTimeout || String(tab.errorText || "").includes("超时"));
      listEl.innerHTML =
        `<div class="mkt-error-box">` +
          `<div class="mkt-error-title">无法获取官方市集挂单</div>` +
          `<div style="font-size:12.5px;line-height:1.65">${escHtml(tab.errorText)}</div>` +
          `<div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap">` +
            (isNetTo && state.realm !== "cn"
              ? `<button type="button" class="mkt-btn mkt-btn-primary" onclick="PoE2MarketUI.switchCloudRelayAndRetry()">☁ 切云端中转重试</button>`
              : `<button type="button" class="mkt-btn mkt-btn-primary" onclick="PoE2MarketUI.runSearch()">🔄 立即重试</button>`) +
            (isNetTo ? `<button type="button" class="mkt-btn" onclick="PoE2MarketUI.openNetworkSettings()">🌐 网络诊断</button>` : "") +
            (tab.activePortalUrl ? `<button type="button" class="mkt-btn" onclick="PoE2MarketUI.openPortal()">在浏览器打开官方市集 ↗</button>` : "") +
          `</div>` +
        `</div>`;
      return;
    }

    if (!tab.hasSearched) {
      if (welcome) welcome.hidden = false;
      listEl.innerHTML = "";
      if (loadMoreWrap) loadMoreWrap.hidden = true;
      renderPriceStatsBar(0);
      if (metaEl) {
        const ic = (state.meta && state.meta.items_count) || 4381;
        const sc = (state.meta && state.meta.stats_count) || 9456;
        metaEl.innerHTML = `<span class="mkt-meta-main">就绪 · ${ic.toLocaleString()} 件 1.0 物品与 ${sc.toLocaleString()} 条官方词缀已加载</span>`;
      }
      return;
    }

    renderResults();
  }

  function renderResults() {
    const tab = activeTab();
    const welcome = document.getElementById("mkt-welcome-state");
    const listEl = document.getElementById("mkt-cards-list");
    const loadMoreWrap = document.getElementById("mkt-loadmore-wrap");
    const metaEl = document.getElementById("mkt-results-meta");
    if (!tab || !listEl) return;
    if (welcome) welcome.hidden = true;

    let blHidden = 0;
    const activePairs = [];
    const stalePairs = [];
    for (let idx = 0; idx < tab.fetchedItems.length; idx++) {
      const it = tab.fetchedItems[idx];
      if (isSellerBlacklisted(it.account || it.ign)) {
        blHidden++;
        continue;
      }
      if (tab.hideSuspects && it.suspect) {
        continue;
      }
      if (getListingStaleReason(it, tab)) {
        stalePairs.push([it, idx]);
      } else {
        activePairs.push([it, idx]);
      }
    }

    const totalVisible = activePairs.length + stalePairs.length;
    if (metaEl) {
      const staleMeta = stalePairs.length ? ` · <span style="color:#fcd34d">已折叠 ${stalePairs.length} 条过期/已售</span>` : "";
      metaEl.innerHTML =
        `<span class="mkt-meta-main">共找到 <strong class="mono" style="color:var(--gold-bright)">${tab.totalResults.toLocaleString()}</strong> 条 · 已展示 <strong class="mono">${activePairs.length}</strong>/${tab.fetchedItems.length} 条${staleMeta}</span>` +
        (tab.resolvedNote ? `<span class="mkt-meta-note">${escHtml(tab.resolvedNote)}</span>` : "");
    }
    renderPriceStatsBar(blHidden);

    if (!totalVisible) {
      listEl.innerHTML =
        `<div class="mkt-empty-state">` +
          `<div class="mkt-empty-icon">🔍</div>` +
          `<div class="mkt-empty-title">${tab.fetchedItems.length ? "当前页挂单已被黑名单或防压价过滤隐藏" : "当前筛选条件下暂无在售挂单"}</div>` +
          `<div class="mkt-empty-desc">${tab.fetchedItems.length ? "可取消勾选「隐藏疑似压价单」、加载更多，或打开顶部黑名单管理。" : "建议适当放宽最低数值（可用词缀组「-10%/-20%」按钮）、切换交易模式为「直购 + 在线面交」，或点左侧「↺ 重置」重试。"}</div>` +
        `</div>`;
      if (loadMoreWrap) loadMoreWrap.hidden = !tab.hasMore;
      return;
    }

    const staleCollapseHtml = stalePairs.length
      ? (
        `<div class="mkt-stale-collapse-wrap">` +
          `<button type="button" class="mkt-stale-pill" data-act-toggle-stale="1">` +
            `<span>🧹 已自动折叠 <strong class="mono">${stalePairs.length}</strong> 条过期/已售挂单</span>` +
            `<span class="mkt-stale-toggle-txt">${tab.staleExpanded ? "收起 ▲" : "展开查看 ▼"}</span>` +
          `</button>` +
          (tab.staleExpanded
            ? `<div class="mkt-stale-list">${stalePairs.map(([it, origIdx]) => renderCardHtml(it, origIdx, tab)).join("")}</div>`
            : "") +
        `</div>`
      )
      : "";

    listEl.innerHTML =
      activePairs.map(([it, origIdx]) => renderCardHtml(it, origIdx, tab)).join("") +
      staleCollapseHtml;
    bindResultCardButtons(listEl);
    if (loadMoreWrap) loadMoreWrap.hidden = !tab.hasMore;
  }

  function bindResultCardButtons(container) {
    const tab = activeTab();
    container.querySelectorAll("[data-act-buy]").forEach((btn) => {
      btn.addEventListener("click", () => handleBuyClick(Number(btn.getAttribute("data-act-buy"))));
    });
    container.querySelectorAll("[data-act-whisper]").forEach((btn) => {
      btn.addEventListener("click", () => handleWhisperCopy(Number(btn.getAttribute("data-act-whisper"))));
    });
    container.querySelectorAll("[data-act-portal]").forEach((btn) => {
      btn.addEventListener("click", () => openPortal());
    });
    container.querySelectorAll("[data-act-block]").forEach((btn) => {
      btn.addEventListener("click", () => blockSeller(btn.getAttribute("data-act-block")));
    });
    container.querySelectorAll("[data-act-ai]").forEach((btn) => {
      btn.addEventListener("click", () => handleCardAiEvaluate(Number(btn.getAttribute("data-act-ai")), btn));
    });
    container.querySelectorAll("[data-act-toggle-stale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (!tab) return;
        tab.staleExpanded = !tab.staleExpanded;
        renderResults();
      });
    });
    container.querySelectorAll("[data-act-restore-stale]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const iid = btn.getAttribute("data-act-restore-stale");
        if (tab && tab.staleListingMap && iid) {
          delete tab.staleListingMap[iid];
          const hit = (tab.fetchedItems || []).find((x) => x && x.id === iid);
          if (hit) {
            hit.gone = false;
            hit.sold = false;
            hit.expired = false;
            hit.stale = false;
            hit._fetchedAt = Date.now();
          }
          renderResults();
        }
      });
    });
    container.querySelectorAll("[data-ai-close]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const iid = btn.getAttribute("data-ai-close");
        if (tab && tab.aiVerdicts) delete tab.aiVerdicts[iid];
        renderResults();
      });
    });
    container.querySelectorAll("[data-add-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.getAttribute("data-add-idx"));
        const mi = Number(btn.getAttribute("data-add-midx"));
        const it = tab && tab.fetchedItems ? tab.fetchedItems[i] : null;
        const m = it && it.mods ? it.mods[mi] : null;
        if (!m || !m.stat_id) return;
        // P0 Bug Fix: 官方 Trade2 API 严格要求保留 rune.stat_*，仅将 UI 徽章 t 映射为 augment / 符文！
        const sid = String(m.stat_id);
        const rawPrefix = sid.split(".")[0] || "explicit";
        const t = rawPrefix === "rune" ? "augment" : rawPrefix;
        const numMatch = String(m.cn || "").match(/[+-]?(\d+(?:\.\d+)?)/);
        const tplCn = String(m.cn || "").replace(/[+-]?\d+(?:\.\d+)?/g, "#");
        const tplEn = String(m.en || "").replace(/[+-]?\d+(?:\.\d+)?/g, "#");
        const groups = getGroups();
        const targetGrp = groups.find((g) => !g.disabled) || groups[0];
        addStatToGroup(targetGrp.id, {
          id: sid,
          t,
          type_cn: TYPE_CN_MAP[t] || "显性",
          cn: tplCn || m.cn,
          en: tplEn || m.en,
          min: numMatch ? numMatch[1] : "",
        });
        showToast(`已添加词缀筛选：${tplCn || m.cn}`);
      });
    });
  }

  function buildItemTextForAi(it) {
    const lines = [];
    const title = [it.name_cn, it.type_cn].filter(Boolean).join(" ") || [it.name_en, it.type_en].filter(Boolean).join(" ");
    lines.push(`物品: ${title} (${[it.name_en, it.type_en].filter(Boolean).join(" ")})`);
    lines.push(`稀有度: ${it.rarity || "rare"} | 物等 iLvl: ${it.ilvl || "?"}${it.sockets ? ` | ${it.sockets} 孔` : ""}`);
    if (it.amount > 0) {
      lines.push(`当前标价: ${it.amount} ${it.currency_short} (约 ${it.divine_eq}D / ${it.exalted_eq}E)`);
    }
    const statLine = (it.stats_summary || []).map((s) => `${s.k} ${s.v}`).join(" / ");
    if (statLine) lines.push(`基础数值: ${statLine}`);
    if (typeof it.open_prefixes === "number" || typeof it.open_suffixes === "number") {
      lines.push(`空位: 空 ${it.open_prefixes ?? "?"} 前缀 / 空 ${it.open_suffixes ?? "?"} 后缀`);
    }
    if ((it.flags || []).length) lines.push(`状态标记: ${it.flags.join("、")}`);
    lines.push("--------");
    for (const m of it.mods || []) {
      const t = m.tier ? `[${m.tier}] ` : "";
      const r = m.range ? ` (${m.range})` : "";
      lines.push(`${t}${m.cn}${r}`);
    }
    return lines.join("\n");
  }

  async function handleCardAiEvaluate(idx, btn) {
    const tab = activeTab();
    const it = tab && tab.fetchedItems ? tab.fetchedItems[idx] : null;
    const a = api();
    if (!it || !a || typeof a.ask_quick_craft !== "function") {
      showToast("当前环境暂不支持 AI 评值");
      return;
    }
    const iid = it.id || `idx_${idx}`;
    tab.aiVerdicts[iid] =
      `<div class="mkt-card-ai-box">` +
        `<div class="mkt-card-ai-head"><span>🤖 1.0 AI 评值与做装顾问</span><span style="color:var(--dim)">分析中…</span></div>` +
        `<div class="mkt-card-ai-body" style="color:var(--muted)">正在结合当前同款价格分布与词缀等阶评估性价比、是否捡漏及后续做装空间…</div>` +
      `</div>`;
    renderResults();

    try {
      const itemText = buildItemTextForAi(it);
      const ps = tab.priceStats || {};
      const mktSummary = ps.median_ex
        ? `当前搜索共 ${tab.totalResults} 件在售；去噪最低 ${ps.min_ex}E，去噪中位价 ${ps.median_div}D (${ps.median_ex}E)，P75 ${ps.p75_ex}E，均价 ${ps.avg_ex}E`
        : `当前搜索共 ${tab.totalResults} 件在售`;
      const goal = "评估这件在售装备值不值得买、是否捡漏、以及后续做装空间与风险";
      const resp = await a.ask_quick_craft(itemText, mktSummary, goal);
      if (resp && resp.ok) {
        const modelLbl = (resp.billing && resp.billing.model_name) || "AI 顾问";
        tab.aiVerdicts[iid] =
          `<div class="mkt-card-ai-box">` +
            `<div class="mkt-card-ai-head">` +
              `<span>🤖 AI 评值与做装建议 <span style="font-weight:400;color:var(--dim);font-size:11px">· ${escHtml(modelLbl)}</span></span>` +
              `<button type="button" class="mkt-dd-del" data-ai-close="${escHtml(iid)}" title="收起评值">✕</button>` +
            `</div>` +
            `<div class="mkt-card-ai-body">${fmtMiniMd(resp.advice)}</div>` +
          `</div>`;
      } else {
        const needLogin = Boolean(resp && resp.needs_login);
        tab.aiVerdicts[iid] =
          `<div class="mkt-card-ai-box" style="border-color:rgba(245,158,11,0.5)">` +
            `<div class="mkt-card-ai-head" style="color:#fde68a">` +
              `<span>${needLogin ? "🔓 登录免费解锁每日 AI 评值" : "AI 评值未完成"}</span>` +
              `<button type="button" class="mkt-dd-del" data-ai-close="${escHtml(iid)}" title="关闭">✕</button>` +
            `</div>` +
            `<div class="mkt-card-ai-body" style="color:var(--muted)">${escHtml((resp && resp.error) || "请求失败")}</div>` +
            (needLogin ? `<div style="margin-top:6px"><button type="button" class="mkt-btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2MarketUI.expandToMain()">去主界面登录 →</button></div>` : "") +
          `</div>`;
      }
      renderResults();
    } catch (e) {
      tab.aiVerdicts[iid] =
        `<div class="mkt-card-ai-box" style="border-color:rgba(248,113,113,0.45)">` +
          `<div class="mkt-card-ai-head" style="color:#fecaca"><span>AI 评值异常</span><button type="button" class="mkt-dd-del" data-ai-close="${escHtml(iid)}">✕</button></div>` +
          `<div class="mkt-card-ai-body">${escHtml(String(e))}</div>` +
        `</div>`;
      renderResults();
    }
  }

  async function handleBuyClick(idx) {
    const tab = activeTab();
    const it = tab && tab.fetchedItems ? tab.fetchedItems[idx] : null;
    const a = api();
    if (!it || !a) return;
    if (it.is_instant_buyout) {
      const rem = getActiveCooldownRemaining(it.id);
      if (rem > 0) {
        showToast(`⏳ 冷却中（剩余 ${rem}s），防止重复触发藏身处传送`, 2000);
        return;
      }
      if (state.hasCookie && it.hideout_token) {
        recordListingActionCooldown(it.id, "teleport");
        showToast("正在请求传送至卖家藏身处…");
        const r = await a.travel_to_hideout(
          state.realm,
          it.hideout_token || "",
          it.whisper_token || "",
          it.whisper || "",
          tab.activePortalUrl || ""
        );
        if (r && r.ok) {
          showToast(r.message || "已发送传送指令，请切回游戏查看！");
          if (r.mode === "hideout_travel" || r.mode === "teleported") close(true);
        } else {
          const errTxt = String((r && r.error) || "");
          if (isTradeCompanionEnabled() && !(r && r.needs_cookie) && STALE_ERR_RE.test(errTxt)) {
            markListingStale(tab, it.id, "已售/404");
            renderResults();
            showToast("该挂单已售出或失效，已自动折叠至底部过期栏", 3200);
          } else {
            showToast(errTxt || "传送失败，可点「↗ 官盘」前往购买", 3500);
          }
        }
      } else {
        recordListingActionCooldown(it.id, "teleport");
        openPortal();
        showToast("已打开官方市集页面，点「Travel to Hideout」秒传（绑定 POESESSID 后支持浮窗内直传）", 3800);
      }
    } else {
      await handleWhisperCopy(idx);
    }
  }

  async function handleWhisperCopy(idx) {
    const tab = activeTab();
    const it = tab && tab.fetchedItems ? tab.fetchedItems[idx] : null;
    const a = api();
    if (!it || !a) return;
    const rem = getActiveCooldownRemaining(it.id);
    if (rem > 0) {
      showToast(`⏳ 冷却中（剩余 ${rem}s），防止重复私聊或触发官方频控`, 2000);
      return;
    }
    if (it.whisper) {
      recordListingActionCooldown(it.id, "whisper");
      await a.copy_text(it.whisper);
      showToast(`已复制交易密语（${it.ign || it.account}），切回游戏按 Enter + Ctrl+V 发送`);
      return;
    }
    if (state.hasCookie && it.whisper_token) {
      recordListingActionCooldown(it.id, "whisper");
      const r = await a.travel_to_hideout(state.realm, "", it.whisper_token, "", tab.activePortalUrl || "");
      if (r && r.ok) {
        showToast(r.message || "已发送官方交易密语！");
        return;
      }
      const errTxt = String((r && r.error) || "");
      if (isTradeCompanionEnabled() && !(r && r.needs_cookie) && STALE_ERR_RE.test(errTxt)) {
        markListingStale(tab, it.id, "已售/404");
        renderResults();
        showToast("该挂单已售出或失效，已自动折叠至底部过期栏", 3200);
        return;
      }
    }
    recordListingActionCooldown(it.id, "whisper");
    openPortal();
    showToast("该挂单为异步直购，已打开官方市集页面");
  }

  async function runSearch() {
    const tab = activeTab();
    if (!tab || tab.isSearching) return;
    const a = api();
    if (!a) return;
    closeDrawers();

    const params = collectParams();
    tab.formParams = params;
    tab.lastSearchParams = JSON.parse(JSON.stringify(params));
    tab.isSearching = true;
    tab.errorText = "";
    tab.isNetworkTimeout = false;
    tab.viaCloudRelay = false;
    tab.liveNewIds = new Set();

    const goBtn = document.getElementById("btn-search-go");
    if (goBtn) { goBtn.disabled = true; goBtn.textContent = "检索中…"; }
    renderTabResultsArea();

    try {
      const res = await a.market_execute_search(params, state.realm);
      tab.activePortalUrl = (res && res.portal_url) || "";
      if (!res || !res.ok) {
        tab.errorText = (res && res.error) || "查询失败，请稍后重试";
        tab.isNetworkTimeout = Boolean(res && res.is_network_timeout);
        tab.hasSearched = true;
        return;
      }
      tab.hasSearched = true;
      tab.viaCloudRelay = Boolean(res.via_cloud_relay);
      tab.activeQueryId = res.query_id || "";
      const nowMs = Date.now();
      tab.lastSearchAt = nowMs;
      tab.livePollCount = 0;
      tab.staleListingMap = {};
      tab.staleExpanded = false;
      tab.fetchedItems = (Array.isArray(res.items) ? res.items : []).map((it) => Object.assign({}, it, { _fetchedAt: nowMs }));
      tab.fetchedCursor = Number(res.fetched_count ?? tab.fetchedItems.length);
      tab.totalResults = Number(res.total || 0);
      tab.hasMore = Boolean(res.has_more);
      tab.resolvedNote = res.resolved_note || "";
      tab.priceStats = res.price_stats || null;
      tab.aiVerdicts = {};
      tab.liveSeenIds = tab.fetchedItems.map((x) => x.id).filter(Boolean);
      const autoTitle = deriveTabTitle(params);
      if (autoTitle) tab.title = autoTitle;

      if (res.history && state.meta) {
        state.meta.history = res.history;
        renderHistory(res.history);
      }
      if (tab.id === state.activeTabId) {
        const scr = document.getElementById("mkt-results-scroll");
        if (scr) scr.scrollTop = 0;
      }
    } catch (e) {
      tab.errorText = `查询异常：${String(e)}`;
    } finally {
      tab.isSearching = false;
      if (goBtn && tab.id === state.activeTabId) {
        goBtn.disabled = false;
        goBtn.textContent = "🔍 搜索市集";
      }
      renderTabBar();
      if (tab.id === state.activeTabId) renderTabResultsArea();
    }
  }

  async function loadMore() {
    const tab = activeTab();
    if (!tab || tab.isSearching || !tab.activeQueryId || !tab.hasMore) return;
    const a = api();
    if (!a) return;
    const btn = document.getElementById("btn-load-more");
    if (btn) { btn.disabled = true; btn.textContent = "加载中…"; }
    try {
      const offset = Number(tab.fetchedCursor || tab.fetchedItems.length);
      const res = await a.market_fetch_more(tab.activeQueryId, offset, 10);
      if (!res || !res.ok) {
        showToast((res && res.error) || "加载更多失败", 3000);
        return;
      }
      const more = Array.isArray(res.items) ? res.items : [];
      const seen = new Set(tab.fetchedItems.map((x) => x.id).filter(Boolean));
      const nowMore = Date.now();
      for (const it of more) {
        if (!it.id || !seen.has(it.id)) {
          tab.fetchedItems.push(Object.assign({}, it, { _fetchedAt: nowMore }));
          if (it.id) {
            seen.add(it.id);
            tab.liveSeenIds.push(it.id);
          }
        }
      }
      tab.fetchedCursor = Number(res.fetched_count ?? (offset + more.length));
      tab.hasMore = Boolean(res.has_more);
      if (res.price_stats) tab.priceStats = res.price_stats;
      if (tab.id === state.activeTabId) renderResults();
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "加载更多 (+10 条)"; }
    }
  }

  // ------------------------------------------------------------------
  // Live Search Safe Polling (Per-Tab + Auto Backoff + Web Audio Chime)
  // ------------------------------------------------------------------
  function stopTabLive(tab) {
    if (!tab) return;
    tab.liveEnabled = false;
    if (tab.liveTimer) {
      clearTimeout(tab.liveTimer);
      tab.liveTimer = null;
    }
  }

  function scheduleTabLivePoll(tab, delayMs) {
    if (!tab || !tab.liveEnabled) return;
    if (tab.liveTimer) clearTimeout(tab.liveTimer);
    tab.liveTimer = setTimeout(() => pollTabLive(tab), Math.max(5000, delayMs));
  }

  async function pollTabLive(tab) {
    if (!tab || !tab.liveEnabled) return;
    const a = api();
    if (!a || typeof a.market_poll_live !== "function") {
      stopTabLive(tab);
      syncLiveControlsUi();
      renderTabBar();
      showToast("当前桌面桥接暂未挂载实时盯盘接口");
      return;
    }
    const params = tab.id === state.activeTabId ? collectParams() : (tab.lastSearchParams || tab.formParams || {});
    try {
      const res = await a.market_poll_live(params, tab.liveSeenIds.slice(-300), state.realm);
      if (!tab.liveEnabled) return;
      if (res && res.rate_limited) {
        const waitSec = Math.max(30, Number(res.retry_after || 30));
        showToast(res.error || `盯盘触发限流，自动延后 ${waitSec} 秒`, 3500);
        scheduleTabLivePoll(tab, waitSec * 1000);
        return;
      }
      if (res && res.ok) {
        const nowPoll = Date.now();
        tab.livePollCount = (tab.livePollCount || 0) + 1;
        if (res.portal_url) tab.activePortalUrl = res.portal_url;
        if (typeof res.total === "number") tab.totalResults = res.total;

        // Trade Companion: 实时盯盘刷新时自动检测并折叠已售/404/过期挂单
        let newlyStaled = 0;
        if (isTradeCompanionEnabled()) {
          const explicitGone = []
            .concat(Array.isArray(res.gone_ids) ? res.gone_ids : [])
            .concat(Array.isArray(res.expired_ids) ? res.expired_ids : []);
          for (const gid of explicitGone) {
            if (gid && markListingStale(tab, String(gid), "已下架")) newlyStaled++;
          }
          if (Array.isArray(res.active_ids) && res.active_ids.length) {
            const activeSet = new Set(res.active_ids.map(String));
            for (const oldIt of tab.fetchedItems || []) {
              if (oldIt && oldIt.id && !activeSet.has(String(oldIt.id))) {
                if (markListingStale(tab, oldIt.id, "已售出")) newlyStaled++;
              }
            }
          }
          const staleMs = Number(tab.staleThresholdMs || LIVE_STALE_THRESHOLD_MS);
          for (const oldIt of tab.fetchedItems || []) {
            if (!oldIt || !oldIt.id) continue;
            const ageMs = nowPoll - Number(oldIt._fetchedAt || tab.lastSearchAt || nowPoll);
            if (ageMs >= staleMs) {
              if (markListingStale(tab, oldIt.id, "盯盘已过期")) newlyStaled++;
            }
          }
        }

        const fresh = (Array.isArray(res.new_items) ? res.new_items : [])
          .filter((it) => it && it.id && !tab.liveSeenIds.includes(it.id))
          .map((it) => Object.assign({}, it, { _fetchedAt: nowPoll }));
        if (fresh.length) {
          for (const it of fresh) {
            tab.liveSeenIds.unshift(it.id);
            tab.liveNewIds.add(it.id);
          }
          // 过滤黑名单后决定是否提示
          const visibleFresh = fresh.filter((it) => !isSellerBlacklisted(it.account || it.ign));
          tab.fetchedItems = fresh.concat(tab.fetchedItems);
          tab.hasSearched = true;
          if (visibleFresh.length) {
            playLiveChime();
            if (tab.id === state.activeTabId) {
              renderResults();
              showToast(`🚨 实时盯盘发现 ${visibleFresh.length} 条新挂单！`, 3200);
            } else {
              tab.unreadNewCount += visibleFresh.length;
              renderTabBar();
              showToast(`🚨 标签页「${tab.title}」发现 ${visibleFresh.length} 条新挂单！`, 3200);
            }
          } else if (newlyStaled > 0 && tab.id === state.activeTabId) {
            renderResults();
          }
        } else if (newlyStaled > 0 && tab.id === state.activeTabId) {
          renderResults();
        }
      }
    } catch (_) {}
    scheduleTabLivePoll(tab, (tab.liveIntervalSec || 30) * 1000);
  }

  async function toggleLiveSearch() {
    const tab = activeTab();
    if (!tab) return;
    if (tab.liveEnabled) {
      stopTabLive(tab);
      syncLiveControlsUi();
      renderTabBar();
      showToast("已关闭当前标签页的实时盯盘");
      return;
    }
    const a = api();
    if (!a || typeof a.market_poll_live !== "function") {
      showToast("当前桌面桥接暂未挂载实时盯盘接口");
      return;
    }
    // 首次开启盯盘前若尚未检索过，先执行一次基准搜索建立 seen_ids
    if (!tab.hasSearched) {
      await runSearch();
    }
    tab.lastSearchParams = collectParams();
    tab.liveEnabled = true;
    syncLiveControlsUi();
    renderTabBar();
    scheduleTabLivePoll(tab, (tab.liveIntervalSec || 30) * 1000);
    showToast(`🚨 已开启实时盯盘（每 ${tab.liveIntervalSec} 秒安全轮询新单）`, 2800);
  }

  function setLiveInterval(sec) {
    const tab = activeTab();
    if (!tab) return;
    const n = Math.max(20, Math.min(120, Number(sec) || 30));
    tab.liveIntervalSec = n;
    if (tab.liveEnabled) {
      scheduleTabLivePoll(tab, n * 1000);
      showToast(`盯盘间隔已调整为 ${n} 秒`);
    }
  }

  function toggleLiveSound() {
    state.liveSound = !state.liveSound;
    syncLiveControlsUi();
    if (state.liveSound) {
      playLiveChime();
      showToast("已开启盯盘响铃提醒");
    } else {
      showToast("已静音盯盘提醒");
    }
  }

  // ------------------------------------------------------------------
  // Top Controls, Opacity, Pin, Resize, Hotkeys
  // ------------------------------------------------------------------
  async function setBilingual(flag) {
    state.bilingual = Boolean(flag);
    renderTopMeta();
    if (state.meta) {
      fillSelect("f-category", state.meta.categories, true);
      fillSelect("f-rarity", state.meta.rarities, false);
      fillSelect("f-status", state.meta.statuses, false);
      fillSelect("f-sort", state.meta.sort_options, false);
      fillSelect("f-price-currency", state.meta.currencies, false);
      fillSelect("f-indexed", state.meta.indexed_options, false);
      if (state.meta.sale_types) fillSelect("f-sale-type", state.meta.sale_types, false);
      if (state.meta.ultimatum_hints) fillSelect("f-ultimatum-hint", state.meta.ultimatum_hints, false);
    }
    renderStatGroups();
    const tab = activeTab();
    if (tab && tab.fetchedItems.length) renderResults();
    const a = api();
    if (a && a.market_set_prefs) {
      try { await a.market_set_prefs({ bilingual: state.bilingual }); } catch (_) {}
    }
  }

  async function toggleRealm() {
    state.realm = state.realm === "cn" ? "global" : "cn";
    const a = api();
    if (a && a.set_realm) {
      try { await a.set_realm(state.realm); } catch (_) {}
    }
    await loadMeta(true);
    const stEl = document.getElementById("f-status");
    if (stEl) stEl.value = state.realm === "cn" ? "securable" : "available";
    showToast(`已切换至 ${state.realm === "cn" ? "腾讯国服" : "国际服"}（${state.league}）`);
  }

  async function cycleOpacity() {
    state.opacityIdx = (state.opacityIdx + 1) % OPACITY_STEPS.length;
    const val = OPACITY_STEPS[state.opacityIdx];
    const a = api();
    if (a && a.market_set_prefs) {
      try { await a.market_set_prefs({ opacity: val }); } catch (_) {}
    }
    showToast(`浮窗不透明度：${Math.round(val * 100)}%`);
  }

  function togglePin() {
    state.pinned = !state.pinned;
    const btn = document.getElementById("btn-mkt-pin");
    if (btn) btn.classList.toggle("is-on", state.pinned);
    showToast(state.pinned ? "已固定市集浮窗" : "已取消固定");
  }

  async function saveCurrentBookmark() {
    const a = api();
    if (!a) return;
    const params = collectParams();
    const r = await a.market_save_bookmark("", params);
    if (r && r.ok) {
      state.meta.bookmarks = r.bookmarks || [];
      renderBookmarks(state.meta.bookmarks);
      showToast("已保存当前搜索条件到收藏夹");
    }
  }

  async function openPortal() {
    const a = api();
    if (!a) return;
    const tab = activeTab();
    if (tab && tab.activePortalUrl) {
      await a.open_external_url(tab.activePortalUrl);
      return;
    }
    const base = state.realm === "cn"
      ? `https://poe.game.qq.com/trade2/search/poe2/${encodeURIComponent(state.league || "瓦尔克拉斯征服者")}`
      : `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(state.league || "Conquerors of Wraeclast")}`;
    await a.open_external_url(base);
  }

  async function expandToMain() {
    const a = api();
    if (a && a.market_expand_to_main) {
      await a.market_expand_to_main();
    }
  }

  async function close(refocusGame = true) {
    closeDrawers();
    const a = api();
    if (a && a.market_close) {
      await a.market_close(Boolean(refocusGame));
    }
  }

  function initResizeHandles() {
    let dragging = null;
    document.querySelectorAll(".resize-handle").forEach((h) => {
      h.addEventListener("pointerdown", (ev) => {
        ev.preventDefault();
        const dir = h.getAttribute("data-dir");
        dragging = { dir, startX: ev.screenX, startY: ev.screenY, startW: window.outerWidth, startH: window.outerHeight };
        h.setPointerCapture(ev.pointerId);
      });
      h.addEventListener("pointermove", (ev) => {
        if (!dragging) return;
        const dx = ev.screenX - dragging.startX;
        const dy = ev.screenY - dragging.startY;
        const a = api();
        if (a && a.market_resize_drag) {
          a.market_resize_drag(dragging.dir, dx, dy);
          dragging.startX = ev.screenX;
          dragging.startY = ev.screenY;
        }
      });
      h.addEventListener("pointerup", () => { dragging = null; });
    });
  }

  async function loadMeta(preserveForm = false) {
    const a = api();
    if (!a || !a.market_get_meta) return;
    const m = await a.market_get_meta();
    if (!m || !m.ok) return;
    const prevRealm = state.realm;
    state.meta = m;
    state.realm = m.realm || "global";
    state.league = m.league || "";
    state.hasCookie = Boolean(m.has_cookie);
    state.bilingual = Boolean(m.bilingual);
    state.blacklist = Array.isArray(m.blacklist) ? m.blacklist : [];
    if (m.feature_modules && typeof m.feature_modules === "object") {
      state.featureModules = Object.assign({}, state.featureModules, m.feature_modules);
    }
    if (!state.bootConfigSynced && typeof a.get_boot_state === "function") {
      state.bootConfigSynced = true;
      a.get_boot_state().then((b) => {
        const fm = extractFeatureModulesFromConfig(b && b.config);
        if (fm) {
          state.featureModules = Object.assign({}, state.featureModules, fm);
          const t0 = activeTab();
          if (t0 && t0.hasSearched) renderResults();
        }
      }).catch(() => {});
    }
    renderTopMeta();
    fillSelect("f-category", m.categories, true);
    fillSelect("f-rarity", m.rarities, false);
    fillSelect("f-status", m.statuses, false);
    fillSelect("f-sort", m.sort_options, false);
    fillSelect("f-price-currency", m.currencies, false);
    fillSelect("f-indexed", m.indexed_options, false);
    if (m.sale_types) fillSelect("f-sale-type", m.sale_types, false);
    if (m.ultimatum_hints) fillSelect("f-ultimatum-hint", m.ultimatum_hints, false);
    if (!preserveForm || prevRealm !== state.realm) {
      const stEl = document.getElementById("f-status");
      if (stEl) stEl.value = state.realm === "cn" ? "securable" : "available";
    }
    if (!preserveForm) {
      const sortEl = document.getElementById("f-sort");
      if (sortEl) sortEl.value = "price_asc";
    }
    renderPresets();
    renderBookmarks(m.bookmarks || []);
    renderHistory(m.history || []);
    renderBlacklist();
    renderStatGroups();
  }

  // Real-time realm sync pushed from main overlay window
  function onRealmChanged(payload) {
    if (!payload) return;
    const rawRealm = String(payload.realm || (payload.config && payload.config.realm) || "").trim().toLowerCase();
    if (rawRealm !== "cn" && rawRealm !== "global") return;
    if (rawRealm === state.realm) return;

    state.realm = rawRealm;
    const isCn = state.realm === "cn";
    const cfg = payload.config && typeof payload.config === "object" ? payload.config : null;
    const cfgFm = extractFeatureModulesFromConfig(cfg);
    if (cfgFm) {
      state.featureModules = Object.assign({}, state.featureModules, cfgFm);
    }

    if (payload.league) {
      state.league = String(payload.league);
    } else if (cfg) {
      state.league = isCn
        ? String(cfg.cn_league || state.league || "瓦尔克拉斯征服者")
        : String(cfg.global_league || state.league || "Standard");
    }

    if (typeof payload.has_cookie === "boolean") {
      state.hasCookie = payload.has_cookie;
    } else if (cfg) {
      state.hasCookie = Boolean(String(isCn ? (cfg.cn_poesessid || "") : (cfg.global_poesessid || "")).trim());
    }

    const cnLiveRates = isCn && payload.market && payload.market.cn_live && payload.market.cn_live.rates;
    const payRates = cnLiveRates || payload.rates || (payload.market && payload.market.rates);
    const directD2e = Number(payload.d2e || 0);
    if (directD2e > 0) {
      if (!state.meta) state.meta = {};
      state.meta.rates = Object.assign({}, state.meta.rates || {}, { d2e: Math.round(directD2e) });
    } else if (payRates) {
      const d2e = Number(payRates.d2e || payRates.divine_to_exalted || 0);
      if (d2e > 0) {
        if (!state.meta) state.meta = {};
        state.meta.rates = Object.assign({}, state.meta.rates || {}, { d2e: Math.round(d2e) });
      }
    } else if (isCn && cfg && Number(cfg.cn_de_rate) > 0) {
      if (!state.meta) state.meta = {};
      state.meta.rates = Object.assign({}, state.meta.rates || {}, { d2e: Math.round(Number(cfg.cn_de_rate)) });
    }

    renderTopMeta();

    const targetStatus = isCn ? "securable" : "available";
    const stEl = document.getElementById("f-status");
    if (stEl && Array.from(stEl.options).some((o) => o.value === targetStatus)) {
      stEl.value = targetStatus;
    }
    const tab = activeTab();
    if (tab && tab.formParams) {
      tab.formParams.status = targetStatus;
    }

    showToast(isCn ? "已随主窗口切换至腾讯国服" : "已随主窗口切换至国际服");

    if (api() && typeof api().market_get_meta === "function") {
      loadMeta(true).then(() => {
        const stAfter = document.getElementById("f-status");
        if (stAfter) stAfter.value = state.realm === "cn" ? "securable" : "available";
        renderTopMeta();
      }).catch(() => {});
    }
  }

  // Called by Python when opening via Alt+S or from Ctrl+D popup with prefilled query!
  window.onMarketOverlayShown = function (payload) {
    loadMeta(true).then(() => {
      if (payload && payload.hotkey) {
        const hp = document.getElementById("mkt-hk-pill");
        if (hp) hp.textContent = String(payload.hotkey);
      }
      if (payload && payload.prefill_params) {
        applyParamsToForm(payload.prefill_params);
        const tab = activeTab();
        if (tab) {
          const title = deriveTabTitle(payload.prefill_params);
          if (title) tab.title = title;
          renderTabBar();
        }
        if (payload.auto_search) runSearch();
      } else {
        const inp = document.getElementById("f-item-search");
        if (inp) setTimeout(() => inp.focus(), 40);
      }
    });
  };

  function openAffinityDict() {
    if (!window.PoE2Affinity) return;
    closeDrawers();
    window.PoE2Affinity.openDictionaryModal({
      onSearchMarket(aff) {
        // 自动锁定「苍白王谕 · 宝钻」并追加此亲和词缀，直接执行检索！
        const tab0 = activeTab();
        const curSel = tab0 && tab0.selectedItem;
        if (!curSel || curSel.name !== "Pale Sovereign's Demand") {
          selectItem({
            g: "jewel",
            name: "Pale Sovereign's Demand",
            type: "Diamond",
            cn: "苍白王谕 · 宝钻",
            unique: true,
            en: "Pale Sovereign's Demand Diamond",
          });
        }
        const groups = getGroups();
        const target = groups.find((g) => !g.disabled) || groups[0];
        if (target && aff.stat_id) {
          addStatToGroup(target.id, {
            id: aff.stat_id,
            t: "explicit",
            type_cn: "显性",
            cn: `获得 ${aff.cn}`,
            en: `Grants ${aff.en}`,
          });
        }
        const tab = activeTab();
        if (tab) {
          tab.title = `苍白王谕·${aff.cn.replace(/亲和$/, "")}`.slice(0, 14);
          renderTabBar();
        }
        showToast(`已填入「苍白王谕」+「获得 ${aff.cn}」，正在检索…`);
        runSearch();
      },
    });
  }

  function openDropAtlas(opts) {
    if (!window.PoE2DropAtlas) return;
    closeDrawers();
    window.PoE2DropAtlas.openModal(Object.assign({
      onSearchMarket(it) {
        const isUnique = it.cat === "unique";
        selectItem({
          g: isUnique ? "unique" : (it.cat || ""),
          name: isUnique ? it.en : "",
          type: isUnique ? (it.base || "") : it.en,
          cn: isUnique && it.base ? `${it.cn} · ${it.base}` : (it.cn || it.en),
          unique: isUnique,
          en: isUnique && it.base ? `${it.en} ${it.base}` : it.en,
        });
        const tab = activeTab();
        if (tab) {
          tab.title = String(it.cn || it.en).slice(0, 14);
          renderTabBar();
        }
        showToast(`已填入「${it.cn || it.en}」，正在检索…`);
        runSearch();
      },
    }, opts || {}));
  }

  async function switchCloudRelayAndRetry() {
    const a = api();
    if (a && typeof a.update_config === "function") {
      await a.update_config({ trade_net_mode: "cloud", trade_cloud_fallback: true });
    }
    showToast("已切换至云端加速中转，正在重新搜索…");
    await runSearch();
  }

  async function openNetworkSettings() {
    const a = api();
    if (a && typeof a.open_main_tab === "function") {
      await a.open_main_tab("settings");
    } else {
      await expandToMain();
    }
  }

  window.PoE2MarketUI = {
    openDropAtlas,
    openAffinityDict,
    switchCloudRelayAndRetry,
    openNetworkSettings,
    toggleRealm,
    onRealmChanged,
    setBilingual,
    cycleOpacity,
    togglePin,
    toggleDrawer,
    clearItemSelection,
    importFromClipboard,
    addStatGroup,
    quickAddPseudo,
    addTab,
    duplicateTab,
    switchTab,
    closeTab,
    toggleLiveSearch,
    setLiveInterval,
    toggleLiveSound,
    toggleHideSuspects,
    saveCurrentBookmark,
    resetAll,
    runSearch,
    loadMore,
    openPortal,
    expandToMain,
    close,
  };

  window.PoE2MarketOverlay = Object.assign(window.PoE2MarketOverlay || {}, {
    onRealmChanged,
  });

  function isEditableEl(el) {
    if (!el) return false;
    const tag = (el.tagName || "").toUpperCase();
    return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || Boolean(el.isContentEditable);
  }

  function boot() {
    ensureTradeCompanionStyles();
    bindItemAutocomplete();
    renderTabBar();
    renderStatGroups();
    syncLiveControlsUi();
    initResizeHandles();
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        const dropModal = document.getElementById("poe2-drop-atlas-modal");
        if (dropModal && !dropModal.hidden) {
          window.PoE2DropAtlas && window.PoE2DropAtlas.closeModal();
          return;
        }
        const affDict = document.getElementById("poe2-affinity-dict-modal");
        if (affDict && !affDict.hidden) {
          window.PoE2Affinity && window.PoE2Affinity.closeDictionaryModal();
          return;
        }
        const anyOpen = ["drawer-bookmarks", "drawer-history", "drawer-blacklist"].some((id) => {
          const el = document.getElementById(id);
          return el && !el.hidden;
        });
        if (anyOpen) {
          closeDrawers();
          return;
        }
        close(true);
      } else if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
        ev.preventDefault();
        runSearch();
      } else if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "v" && !isEditableEl(document.activeElement)) {
        ev.preventDefault();
        importFromClipboard();
      }
    });
    document.addEventListener("click", (ev) => {
      if (!ev.target.closest(".mkt-pop-wrap")) closeDrawers();
    });
    if (api()) {
      loadMeta(false);
    } else {
      window.addEventListener("pywebviewready", () => loadMeta(false), { once: true });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
