/* 流放实验室 · Exiled Exchange 2 级专业悬浮查价 HUD (v2.10.3) */
(() => {
  "use strict";

  const STATE = {
    pinned: false,
    autoHide: true,
    autoQuery: true,
    shownAt: 0,
    lastRes: null,
    portalUrl: "",
    querySeq: 0,
    debounceTimer: null,
    rollScale: 0.85,
    qopts: {
      same_base: false,
      rarity_filter: "", // "" (不限) | normal | magic | rare | nonunique | unique
      ilvl_on: false,
      ilvl_min: 0,
      tablet_uses_on: false,
      tablet_uses_min: 0,
      quality_on: false,
      quality_min: 0,
      sockets_on: false,
      sockets_min: 0,
      corrupted: "any", // any | false | true
      buyout_mode: "available", // securable | available
      currency_filter: "", // "" | exalted | chaos | divine
      equip_on: {}, // { dps: bool, es: bool, ev: bool, ar: bool, spirit: bool }
      equip_val: {}, // { dps: num, ... }
      ws_on: {}, // { map_iir: bool, map_packsize: bool, map_rare_monsters: bool, map_bonus: bool, map_magic_monsters: bool, map_revives: bool }
      ws_val: {}, // { map_iir: num, ... }
    },
    modsModel: [], // unified [{ uid, isPseudo, sec, stat_id, zh, raw, tier_badge, kind, roll_val, min_val, max_val, inverted, checked }]
    quickEditOpen: false,
    affixValOpen: false,
    cachedRates: { d2e: 270, d2c: 20 },
  };

  const CP_LS_KEY = "poe2lab_custom_prices_v1";

  function _qeParsePrice(rawStr, fallbackUnit) {
    const raw = String(rawStr ?? "").trim();
    if (!raw) return { clear: true };
    if (raw === "0" || /^0+(\.0+)?\s*[dce神混崇]?$/i.test(raw) || raw === "隐藏") {
      return { value: 0, unit: "E", isHide: true };
    }
    const m = raw.match(/^([0-9]+(?:\.[0-9]+)?)\s*(d|div|divine|神圣石|神圣|神|c|chaos|混沌石|混沌|混|e|ex|exa|exalted|崇高石|崇高|崇)?$/i);
    if (!m) return null;
    const val = Number(m[1]);
    if (!Number.isFinite(val) || val < 0) return null;
    const uTok = (m[2] || "").trim().toLowerCase();
    let unit = (fallbackUnit || "E").toUpperCase();
    if (uTok) {
      if (uTok.startsWith("d") || uTok.startsWith("神")) unit = "D";
      else if (uTok.startsWith("c") || uTok.startsWith("混")) unit = "C";
      else if (uTok.startsWith("e") || uTok.startsWith("崇")) unit = "E";
    }
    return { value: Math.round(val * 1000) / 1000, unit, isHide: val === 0 };
  }

  function _qeEnsureRoot(raw) {
    const defSlot = (en) => ({
      enabled: Boolean(en),
      de_rate: 0,
      dc_rate: 0,
      global_mult: 1.0,
      category_mults: {},
      items: {},
      updated_at: 0,
    });
    if (!raw || typeof raw !== "object") return { cn: defSlot(true), global: defSlot(false) };
    return {
      cn: Object.assign(defSlot(true), raw.cn || {}, { items: Object.assign({}, raw.cn?.items || {}) }),
      global: Object.assign(defSlot(false), raw.global || {}, { items: Object.assign({}, raw.global?.items || {}) }),
    };
  }

  function _qeItemMetaFromState() {
    const res = STATE.lastRes || {};
    const mq = res.market_quote || null;
    const p = res.parsed || {};
    const realm = res.realm === "cn" ? "cn" : "global";
    const nameEn = String(mq?.name_en || p.name_en || (p.name && /^[\x20-\x7e]+$/.test(p.name) ? p.name : "") || p.base_type || p.name || "").trim();
    const nameCn = String(mq?.name_cn || p.name || p.base_type || nameEn).trim();
    const itemKey = nameEn || nameCn;
    return { realm, itemKey, nameEn, nameCn, mq, p };
  }

  function _qePrefillValue(mq) {
    if (!mq) return "";
    if (mq.is_custom && Number(mq.unit_exalted || 0) <= 0 && Number(mq.unit_divine || 0) <= 0) return "0";
    if (mq.custom_unit && mq.custom_value !== undefined) {
      return `${mq.custom_value}${mq.custom_unit}`;
    }
    const isDivOrb = String(mq.name_en || "").toLowerCase() === "divine orb" || mq.name_cn === "神圣石";
    if (isDivOrb) return `${Math.round(Number(mq.unit_exalted || 0))}E`;
    const d = Number(mq.unit_divine || 0);
    if (d >= 0.9) return `${Number(d.toFixed(2))}D`;
    return `${Number(Number(mq.unit_exalted || 0).toFixed(1))}E`;
  }

  function _qeApplyCachedCustomOverlay(res) {
    if (!res || !res.parsed) return;
    if (res.market_quote && res.market_quote.is_custom) return;
    let lsRaw = null;
    try {
      const s = localStorage.getItem(CP_LS_KEY);
      if (s) lsRaw = JSON.parse(s);
    } catch {}
    if (!lsRaw) return;
    const cp = _qeEnsureRoot(lsRaw);
    const slotKey = res.realm === "cn" ? "cn" : "global";
    const slot = cp[slotKey];
    if (!slot || !slot.enabled || !slot.items) return;

    const p = res.parsed;
    const mq = res.market_quote;
    const cands = [
      mq?.name_en, mq?.name_cn, p.name_en, p.name, p.base_type,
    ].map((x) => String(x || "").trim()).filter(Boolean);
    if (!cands.length) return;

    let hitEntry = null;
    for (const c of cands) {
      if (slot.items[c]) { hitEntry = slot.items[c]; break; }
      const cl = c.toLowerCase();
      for (const [k, v] of Object.entries(slot.items)) {
        if (k.toLowerCase() === cl || String(v.name_en || "").toLowerCase() === cl || String(v.name_cn || "").toLowerCase() === cl) {
          hitEntry = v;
          break;
        }
      }
      if (hitEntry) break;
    }
    if (!hitEntry) return;

    const isDivOrb = cands.some((c) => c.toLowerCase() === "divine orb" || c === "神圣石");
    const effDe = (slot.de_rate > 0 ? slot.de_rate : (isDivOrb && hitEntry.unit === "E" && hitEntry.value >= 10 ? hitEntry.value : STATE.cachedRates.d2e)) || 270;
    const effDc = (slot.dc_rate > 0 ? slot.dc_rate : (isDivOrb && hitEntry.unit === "C" && hitEntry.value >= 1 ? hitEntry.value : STATE.cachedRates.d2c)) || 20;
    let uD = 0, uE = 0, uC = 0;
    if (hitEntry.value > 0) {
      if (isDivOrb) {
        uD = hitEntry.unit === "D" ? hitEntry.value : 1;
        uE = hitEntry.unit === "E" ? hitEntry.value : uD * effDe;
        uC = hitEntry.unit === "C" ? hitEntry.value : uD * effDc;
      } else if (hitEntry.unit === "D") {
        uD = hitEntry.value; uE = uD * effDe; uC = uD * effDc;
      } else if (hitEntry.unit === "C") {
        uC = hitEntry.value; uD = uC / effDc; uE = uD * effDe;
      } else {
        uE = hitEntry.value; uD = uE / effDe; uC = uD * effDc;
      }
    }
    const stack = Math.max(1, Number(mq?.stack_size || p.stack_size || 1));
    res.market_quote = Object.assign({}, mq || {}, {
      name_cn: hitEntry.name_cn || mq?.name_cn || p.name || p.base_type,
      name_en: hitEntry.name_en || mq?.name_en || p.name_en || "",
      source_tag: slotKey === "cn" ? "国服自定义价" : "自定义参考价",
      is_custom: true,
      custom_value: hitEntry.value,
      custom_unit: hitEntry.unit,
      unit_divine: Number(uD.toFixed(4)),
      unit_exalted: Number(uE.toFixed(2)),
      unit_chaos: Number(uC.toFixed(2)),
      stack_size: stack,
      total_divine: Number((uD * stack).toFixed(3)),
      total_exalted: Number((uE * stack).toFixed(1)),
      change_7d_pct: Number(mq?.change_7d_pct || 0),
    });
  }

  function buildRefQuoteLineHtml(mq, p, showRightPrice = false) {
    const realm = STATE.lastRes?.realm === "cn" ? "cn" : "global";
    const isCn = realm === "cn";
    const hasName = Boolean(p && (p.name || p.base_type));
    const canQuickEdit = Boolean(mq || (isCn && hasName));
    if (!mq && !canQuickEdit) return "";

    if (STATE.quickEditOpen) {
      const prefill = _qePrefillValue(mq);
      return `
        <div class="ref-quote-line is-editing">
          <div class="qe-inline-form">
            <span class="qe-lbl">${isCn ? "改国服价" : "改自定价"}</span>
            <input type="text" id="hud-qe-input" class="qe-inp mono" value="${esc(prefill)}" placeholder="如 1.5D / 25E / 0隐藏" onkeydown="PoE2PopupHUD.onQuickEditKeydown(event)" />
            <button type="button" class="qe-save-btn" onclick="PoE2PopupHUD.saveQuickCustomPrice()">保存</button>
            <button type="button" class="qe-cancel-btn" onclick="PoE2PopupHUD.cancelQuickCustomPrice()">取消</button>
          </div>
        </div>`;
    }

    if (!mq) {
      return `
        <div class="ref-quote-line is-cn-add">
          <span class="qe-left-wrap">
            <span>腾讯国服 · 暂无单品参考价</span>
            <button type="button" class="qe-trigger-btn" onclick="PoE2PopupHUD.openQuickCustomPrice()" title="为该物品设置国服自定义价，联动补丁、过滤与查价">✏️ 改国服价</button>
          </span>
        </div>`;
    }

    const isCustom = Boolean(mq.is_custom);
    const isHidden = isCustom && Number(mq.unit_exalted || 0) <= 0 && Number(mq.unit_divine || 0) <= 0;
    const customBadge = isCustom
      ? `<span class="qe-custom-tag">${isCn ? "国服自定" : "已自定"}</span>`
      : "";
    const rightPriceHtml = showRightPrice
      ? `<strong class="mono">${isHidden ? "0 (隐藏)" : (Number(mq.unit_divine) >= 0.5 ? `${Number(mq.unit_divine).toFixed(2)} D (${Math.round(mq.unit_exalted)}E)` : `${Number(mq.unit_exalted).toFixed(1)} E`)}</strong>`
      : "";

    return `
      <div class="ref-quote-line ${isCustom ? "is-custom" : ""}">
        <span class="qe-left-wrap">
          ${customBadge}
          <span class="qe-src-text">${esc(mq.source_tag)} · ${esc(mq.name_cn)}</span>
          <button type="button" class="qe-trigger-btn" onclick="PoE2PopupHUD.openQuickCustomPrice()" title="点击直接内联修改该物品价格（回车保存，联动补丁/过滤/查价）">✏️ ${isCn ? "改国服价" : "改自定价"}</button>
        </span>
        ${rightPriceHtml}
      </div>`;
  }

  function _rerenderTradeSlot() {
    const slot = document.getElementById("hud-trade-slot");
    const res = STATE.lastRes;
    if (slot && res) {
      slot.innerHTML = buildTradePanelHtml(res.market_quote, res.trade, res.parsed, Boolean(res.is_preview || res.trade?.loading));
    }
  }

  function openQuickCustomPrice() {
    STATE.quickEditOpen = true;
    _rerenderTradeSlot();
    setTimeout(() => {
      const inp = document.getElementById("hud-qe-input");
      if (inp) {
        inp.focus();
        try { inp.select(); } catch {}
      }
    }, 15);
  }

  function cancelQuickCustomPrice() {
    STATE.quickEditOpen = false;
    _rerenderTradeSlot();
  }

  function onQuickEditKeydown(ev) {
    if (ev.key === "Enter") {
      ev.preventDefault();
      ev.stopPropagation();
      saveQuickCustomPrice();
    } else if (ev.key === "Escape") {
      ev.preventDefault();
      ev.stopPropagation();
      cancelQuickCustomPrice();
    }
  }

  async function saveQuickCustomPrice() {
    const inp = document.getElementById("hud-qe-input");
    if (!inp) return;
    const raw = String(inp.value || "").trim();
    const meta = _qeItemMetaFromState();
    if (!meta.itemKey) {
      showToast("无法识别当前物品名称");
      return;
    }

    const fallbackUnit = String(meta.nameEn || "").toLowerCase() === "divine orb"
      ? "E"
      : (Number(meta.mq?.unit_divine || 0) >= 0.9 ? "D" : "E");
    const parsed = _qeParsePrice(raw, fallbackUnit);
    if (!parsed) {
      showToast("格式无效，请输入如 1.5D / 25E / 10C / 0");
      inp.focus();
      return;
    }

    let bootState = null;
    try {
      bootState = await apiCall("get_boot_state");
    } catch {}

    let lsRaw = null;
    try {
      const s = localStorage.getItem(CP_LS_KEY);
      if (s) lsRaw = JSON.parse(s);
    } catch {}

    const cpRoot = _qeEnsureRoot(bootState?.config?.price_patch_options?.custom_prices || lsRaw);
    const slotKey = meta.realm === "cn" ? "cn" : "global";
    const slot = cpRoot[slotKey];
    const nowSec = Math.floor(Date.now() / 1000);

    const cnLive = bootState?.market?.cn_live || {};
    const cnLiveDe = Number(cnLive?.rates?.divine_to_exalted || 0);
    const cnLiveDc = Number(cnLive?.rates?.divine_to_chaos || 0);
    const hasCnLive = Boolean(slotKey === "cn" && (cnLive.full || (cnLive.available && Number(cnLive.item_count || 0) >= 50)) && cnLiveDe > 10);
    const intlDe = Number((hasCnLive ? cnLiveDe : 0) || bootState?.market?.rates?.divine_to_exalted || STATE.cachedRates.d2e || 270);
    const intlDc = Number((hasCnLive && cnLiveDc > 0.5 ? cnLiveDc : 0) || bootState?.market?.rates?.divine_to_chaos || STATE.cachedRates.d2c || 20);
    STATE.cachedRates = { d2e: intlDe, d2c: intlDc };

    if (parsed.clear) {
      delete slot.items[meta.itemKey];
      slot.updated_at = nowSec;
      try { localStorage.setItem(CP_LS_KEY, JSON.stringify(cpRoot)); } catch {}
      await apiCall("save_price_patch_options", { custom_prices: cpRoot });
      if (STATE.lastRes?.market_quote) {
        STATE.lastRes.market_quote.is_custom = false;
        STATE.lastRes.market_quote.source_tag = slotKey === "cn"
          ? (hasCnLive ? `国服实盘 (1D≈${Math.round(intlDe)}E)` : "国际服实时物价参考")
          : "国际服 · 30分钟实时同步";
      }
      STATE.quickEditOpen = false;
      _rerenderTradeSlot();
      showToast(hasCnLive ? "已恢复为国服实盘价（重查生效）" : "已恢复为自动实时参考价");
      return;
    }

    slot.enabled = true;
    slot.items[meta.itemKey] = {
      value: parsed.value,
      unit: parsed.unit,
      name_cn: meta.nameCn || meta.itemKey,
      name_en: meta.nameEn || meta.itemKey,
      custom: !meta.mq,
      updated_at: nowSec,
    };
    slot.updated_at = nowSec;

    try { localStorage.setItem(CP_LS_KEY, JSON.stringify(cpRoot)); } catch {}
    await apiCall("save_price_patch_options", { custom_prices: cpRoot });

    // 立即按当前有效汇率更新浮窗展示的单价与整组总价
    const isDivOrb = meta.nameEn.toLowerCase() === "divine orb" || meta.nameCn === "神圣石";
    const effDe = (slot.de_rate > 0 ? slot.de_rate : (isDivOrb && parsed.unit === "E" && parsed.value >= 10 ? parsed.value : intlDe)) || 270;
    const effDc = (slot.dc_rate > 0 ? slot.dc_rate : (isDivOrb && parsed.unit === "C" && parsed.value >= 1 ? parsed.value : intlDc)) || 20;

    let unitD = 0;
    let unitE = 0;
    let unitC = 0;
    if (parsed.value > 0) {
      if (isDivOrb) {
        unitD = parsed.unit === "D" ? parsed.value : 1;
        unitE = parsed.unit === "E" ? parsed.value : unitD * effDe;
        unitC = parsed.unit === "C" ? parsed.value : unitD * effDc;
      } else if (parsed.unit === "D") {
        unitD = parsed.value;
        unitE = unitD * effDe;
        unitC = unitD * effDc;
      } else if (parsed.unit === "C") {
        unitC = parsed.value;
        unitD = unitC / effDc;
        unitE = unitD * effDe;
      } else {
        unitE = parsed.value;
        unitD = unitE / effDe;
        unitC = unitD * effDc;
      }
    }

    const stack = Math.max(1, Number(meta.mq?.stack_size || meta.p?.stack_size || 1));
    STATE.lastRes.market_quote = Object.assign({}, meta.mq || {}, {
      name_cn: meta.nameCn || meta.itemKey,
      name_en: meta.nameEn || meta.itemKey,
      source_tag: slotKey === "cn" ? "国服自定义价" : "自定义参考价",
      is_custom: true,
      custom_value: parsed.value,
      custom_unit: parsed.unit,
      unit_divine: Number(unitD.toFixed(4)),
      unit_exalted: Number(unitE.toFixed(2)),
      unit_chaos: Number(unitC.toFixed(2)),
      stack_size: stack,
      total_divine: Number((unitD * stack).toFixed(3)),
      total_exalted: Number((unitE * stack).toFixed(1)),
      change_7d_pct: Number(meta.mq?.change_7d_pct || 0),
    });

    STATE.quickEditOpen = false;
    _rerenderTradeSlot();
    showToast(slotKey === "cn"
      ? "已更新国服自定义价（补丁/过滤/查价已联动）"
      : "已更新自定义价（补丁/过滤/查价已联动）");
  }

  const NON_QUALITY_CATS = new Set([
    "map.waystone", "map.tablet", "map.logbook", "map.barya", "map.ultimatum", "sanctum.relic",
  ]);

  function isQualityEligible(p) {
    if (!p) return false;
    if (p.rarity === "通货") return false;
    const cat = String(p.trade2_category || "").toLowerCase();
    if (cat.startsWith("currency.")) return false;
    if (NON_QUALITY_CATS.has(cat)) return false;
    if (p.is_uncut_gem || p.is_flux) return false;
    return true;
  }

  function hasBridge() {
    return Boolean(window.pywebview && window.pywebview.api);
  }

  async function apiCall(method, ...args) {
    if (!hasBridge() || typeof window.pywebview.api[method] !== "function") return null;
    try {
      return await window.pywebview.api[method](...args);
    } catch (err) {
      console.error("[PopupHUD]", method, err);
      return null;
    }
  }

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById("hud-toast");
    if (!el) return;
    el.textContent = String(msg || "");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2000);
  }

  function rarityCls(r) {
    if (r === "传奇") return "rarity-unique";
    if (r === "通货") return "rarity-currency";
    if (r === "魔法") return "rarity-magic";
    if (r === "宝石") return "rarity-gem";
    return "rarity-rare";
  }

  function fmtPrimaryPrice(divVal, exVal, firstListing) {
    const d = Number(divVal || 0);
    const e = Number(exVal || 0);
    if (d >= 0.1) return { main: `${d.toFixed(d >= 10 ? 1 : 2)} D`, sub: `${e.toFixed(e >= 10 ? 0 : 1)} E` };
    if (e >= 1) return { main: `${e.toFixed(e >= 10 ? 0 : 1)} E`, sub: d >= 0.01 ? `${d.toFixed(2)} D` : "" };
    if (firstListing && firstListing.amount) {
      return { main: `${firstListing.amount} ${firstListing.currency_short || firstListing.currency}`, sub: `${e.toFixed(1)} E` };
    }
    return { main: `${e.toFixed(1)} E`, sub: "" };
  }

  function badgeCls(m) {
    if (m.isPseudo || m.kind === "pseudo") return "tbadge pseudo";
    if (m.sec === "implicit" || m.kind === "implicit") return "tbadge imp";
    if (m.kind === "fractured") return "tbadge frac";
    if (m.kind === "desecrated") return "tbadge desec";
    const t = Number(m.tier || 0);
    if (t >= 1 && t <= 2) return "tbadge hi";
    if (t >= 3 && t <= 4) return "tbadge mid";
    return "tbadge";
  }

  function ageCls(ageHours) {
    const h = Number(ageHours ?? 99);
    if (h <= 0.5) return "fresh";
    if (h >= 48) return "ancient";
    if (h >= 12) return "stale";
    return "";
  }

  function initQueryStateFromParsed(res) {
    const p = res.parsed || {};
    const ls = p.local_stats || {};
    const realm = res.realm || "global";
    const cat = String(p.trade2_category || "").toLowerCase();
    const isRare = p.rarity === "稀有";
    const autoEq = p.auto_equip_filters || {};

    const equipOn = {};
    const equipVal = {};
    if (ls.total_dps >= 40) {
      equipVal.dps = p.auto_dps_min || Math.floor(ls.total_dps * 0.85);
      equipOn.dps = Boolean(p.auto_dps_min);
    }
    if (ls.pdps >= 50 && ls.pdps >= (ls.total_dps || 0) * 0.65) {
      equipVal.pdps = Math.floor(ls.pdps * 0.85);
      equipOn.pdps = false;
    }
    if (ls.energy_shield >= 40) {
      equipVal.es = autoEq.es || Math.floor(ls.energy_shield * 0.85);
      equipOn.es = Boolean(autoEq.es);
    }
    if (ls.evasion >= 120) {
      equipVal.ev = autoEq.ev || Math.floor(ls.evasion * 0.85);
      equipOn.ev = Boolean(autoEq.ev);
    }
    if (ls.armour >= 120) {
      equipVal.ar = autoEq.ar || Math.floor(ls.armour * 0.85);
      equipOn.ar = Boolean(autoEq.ar);
    }
    if (ls.spirit >= 40) {
      equipVal.spirit = autoEq.spirit || Math.floor(ls.spirit * 0.85);
      equipOn.spirit = Boolean(autoEq.spirit);
    }

    const defaultSameBase = Boolean(
      p.rarity === "普通"
      || cat === "map.tablet"
      || (!isRare && p.rarity !== "传奇" && cat !== "map.waystone" && p.base_type_verified)
    );

    const isWaystone = cat === "map.waystone";
    const wsStats = p.waystone_stats || {};
    const autoWs = p.auto_waystone_filters || {};
    const wsOn = {};
    const wsVal = {};
    if (isWaystone) {
      const wsInitDefs = [
        ["map_iir", Number(wsStats.iir || 0)],
        ["map_packsize", Number(wsStats.packsize || 0)],
        ["map_rare_monsters", Number(wsStats.rare_monsters || 0)],
        ["map_bonus", Number(wsStats.drop_chance || 0)],
      ];
      for (const [wk, rawV] of wsInitDefs) {
        wsVal[wk] = autoWs[wk] !== undefined ? Number(autoWs[wk]) : (rawV > 0 ? Math.floor(rawV * 0.85) : 0);
        wsOn[wk] = Boolean(Number(autoWs[wk] || 0) > 0);
      }
      if (Number(wsStats.magic_monsters || 0) > 0) {
        wsVal.map_magic_monsters = Math.floor(Number(wsStats.magic_monsters) * 0.85);
        wsOn.map_magic_monsters = false;
      }
      if (wsStats.revives !== null && wsStats.revives !== undefined && Number(wsStats.revives) > 0) {
        wsVal.map_revives = Number(wsStats.revives);
        wsOn.map_revives = false;
      }
    }

    const tabUses = Number(p.tablet_uses || 0);
    const isTablet = cat === "map.tablet";
    const defaultTabletUsesOn = Boolean(isTablet && tabUses >= 4);
    const defaultTabletUsesMin = isTablet && tabUses >= 4
      ? (tabUses >= 8 ? Math.max(4, tabUses - 2) : Math.max(3, tabUses - 1))
      : (isTablet && tabUses > 0 ? tabUses : 0);

    const isNonBaseCat = ["map.waystone", "map.tablet", "map.logbook", "map.barya", "map.ultimatum", "sanctum.relic"].includes(cat);
    const hasAutoCheckedStat = Boolean(
      (p.explicits || []).some((m) => m.auto_checked && m.stat_id)
      || (p.implicits || []).some((m) => m.auto_checked && m.stat_id)
    );
    const isCraftingBaseAutoIlvl = Boolean(
      Number(p.ilvl || 0) > 0
      && !isNonBaseCat
      && p.rarity !== "通货"
      && p.rarity !== "宝石"
      && p.rarity !== "传奇"
      && (
        p.rarity === "普通"
        || (p.rarity === "魔法" && (!hasAutoCheckedStat || Number(p.ilvl || 0) >= 75))
      )
    );

    let defaultRarityFilter = "";
    if (res.trade && typeof res.trade.applied_rarity === "string" && res.trade.applied_rarity) {
      defaultRarityFilter = res.trade.applied_rarity;
    } else if (p.rarity === "传奇") {
      defaultRarityFilter = "unique";
    } else if (p.rarity === "通货" || p.rarity === "宝石" || isWaystone) {
      defaultRarityFilter = "";
    } else if (p.rarity === "普通" && !isNonBaseCat) {
      defaultRarityFilter = "normal";
    } else if (p.rarity === "魔法" && !["map.waystone", "map.logbook", "map.barya", "map.ultimatum", "sanctum.relic"].includes(cat)) {
      defaultRarityFilter = hasAutoCheckedStat ? "nonunique" : "magic";
    } else if (p.rarity === "稀有") {
      defaultRarityFilter = "nonunique";
    }

    STATE.rollScale = 0.85;
    STATE.qopts = {
      same_base: defaultSameBase,
      rarity_filter: defaultRarityFilter,
      ilvl_on: isCraftingBaseAutoIlvl,
      ilvl_min: p.ilvl || 0,
      tablet_uses_on: defaultTabletUsesOn,
      tablet_uses_min: defaultTabletUsesMin,
      quality_on: Boolean(p.rarity === "宝石" && p.quality >= 15),
      quality_min: Number(p.quality || 0),
      sockets_on: Boolean(p.rarity === "宝石" && p.sockets >= 3),
      sockets_min: p.sockets || 0,
      corrupted: p.corrupted ? "true" : "any",
      buyout_mode: (res.trade && res.trade.applied_status) || (realm === "cn" ? "securable" : "available"),
      currency_filter: "",
      equip_on: equipOn,
      equip_val: equipVal,
      ws_on: wsOn,
      ws_val: wsVal,
    };

    const models = [];
    let uid = 0;
    for (const ps of (p.pseudos || [])) {
      models.push({
        uid: uid++,
        isPseudo: true,
        sec: "pseudo",
        stat_id: ps.stat_id || "",
        zh: ps.zh || ps.raw || "",
        raw: ps.raw || "",
        tier: null,
        tier_badge: ps.tier_badge || "汇总",
        kind: "pseudo",
        roll_val: ps.roll_val ?? null,
        min_val: ps.min_val ?? null,
        max_val: ps.max_val ?? null,
        inverted: Boolean(ps.inverted),
        checked: Boolean(ps.auto_checked),
      });
    }
    for (const m of (p.implicits || [])) {
      models.push({
        uid: uid++,
        isPseudo: false,
        sec: "implicit",
        stat_id: m.stat_id || "",
        zh: m.zh || m.raw || "",
        raw: m.raw || "",
        tier: m.tier ?? null,
        tier_badge: m.tier_badge || "基底",
        kind: m.kind || "implicit",
        roll_val: m.roll_val ?? null,
        min_val: m.min_val ?? null,
        max_val: m.max_val ?? null,
        inverted: Boolean(m.inverted),
        checked: Boolean(m.auto_checked),
      });
    }
    for (const m of (p.explicits || [])) {
      models.push({
        uid: uid++,
        isPseudo: false,
        sec: "explicit",
        stat_id: m.stat_id || "",
        zh: m.zh || m.raw || "",
        raw: m.raw || "",
        affix: m.affix || "",
        tier: m.tier ?? null,
        tier_badge: m.tier_badge || (m.tier ? `${m.affix || ""}T${m.tier}` : (m.affix || "")),
        kind: m.kind || "explicit",
        roll_val: m.roll_val ?? null,
        min_val: m.min_val ?? null,
        max_val: m.max_val ?? null,
        inverted: Boolean(m.inverted),
        checked: Boolean(m.auto_checked),
      });
    }

    // 若首个激活的自动档位命中了特定 filters，则把勾选项与首档保持 1:1 同步，所见即所查！
    const matrix = Array.isArray(res.tier_matrix) ? res.tier_matrix : [];
    const activeKey = res.trade?.active_tier_key || "";
    const activeRow = matrix.find((r) => r.key === activeKey);
    if (activeRow && Array.isArray(activeRow.filters)) {
      syncModelWithBracket(models, activeRow);
    }
    STATE.modsModel = models;
  }

  function syncModelWithBracket(models, row) {
    const fMap = new Map();
    for (const f of (row.filters || [])) {
      if (f && f.stat_id) fMap.set(f.stat_id, f);
    }
    for (const m of models) {
      if (!m.stat_id) { m.checked = false; continue; }
      const hit = fMap.get(m.stat_id);
      m.checked = Boolean(hit);
      if (hit) {
        if (hit.min !== undefined) m.min_val = hit.min;
        if (hit.max !== undefined) m.max_val = hit.max;
      }
    }
    if (row.dps_min !== undefined) {
      STATE.qopts.equip_on.dps = Boolean(row.dps_min);
      if (row.dps_min) STATE.qopts.equip_val.dps = row.dps_min;
    }
    if (row.equip_filters && typeof row.equip_filters === "object") {
      for (const ek of ["es", "ev", "ar", "spirit"]) {
        if (ek in STATE.qopts.equip_on) {
          STATE.qopts.equip_on[ek] = Boolean(row.equip_filters[ek]);
          if (row.equip_filters[ek]) STATE.qopts.equip_val[ek] = row.equip_filters[ek];
        }
      }
    }
    if (row.waystone_filters && typeof row.waystone_filters === "object") {
      for (const wk of ["map_iir", "map_packsize", "map_rare_monsters", "map_bonus", "map_magic_monsters", "map_revives"]) {
        const wv = row.waystone_filters[wk];
        if (wv !== undefined && Number(wv) > 0) {
          STATE.qopts.ws_on[wk] = true;
          STATE.qopts.ws_val[wk] = Number(wv);
        } else if (wk in STATE.qopts.ws_on) {
          STATE.qopts.ws_on[wk] = false;
        }
      }
    }
    if (typeof row.same_base === "boolean") {
      STATE.qopts.same_base = row.same_base;
    }
  }

  function onPopupLoading(info) {
    hideHovercard();
    STATE.shownAt = Date.now();
    if (typeof info?.auto_hide === "boolean") STATE.autoHide = info.auto_hide;
    const modeEl = document.getElementById("hud-mode-tag");
    const isSnip = info?.mode === "snip";
    if (modeEl) modeEl.textContent = isSnip ? "Alt+X 识图" : (info?.mode === "compare" ? "Alt+E 对比" : "Ctrl+D");
    const foot = document.getElementById("hud-foot");
    if (foot) foot.hidden = true;
    const body = document.getElementById("hud-body");
    if (body) {
      body.innerHTML = `
        <div class="trade-panel" style="margin-top:8px">
          <div class="trade-loading-bar"></div>
          <div class="skel-wrap">
            <div class="skel-line" style="width:62%;height:20px"></div>
            <div class="skel-line" style="width:94%"></div>
            <div class="skel-line" style="width:88%"></div>
            <div class="skel-line" style="width:76%"></div>
            <div style="font-size:11px;color:var(--dim);margin-top:4px">${isSnip ? "AI 视觉识别并核对 1.0 词缀数据库…" : "正在极速解析装备并拉取实时挂单…"}</div>
          </div>
        </div>`;
    }
  }

  function onPopupResult(res) {
    hideHovercard();
    STATE.quickEditOpen = false;
    STATE.shownAt = Date.now();
    if (typeof res?._auto_hide === "boolean") STATE.autoHide = res._auto_hide;

    const prevRaw = STATE.lastRes?.parsed?.raw_text || "";
    const nextRaw = res?.parsed?.raw_text || "";
    const isSameItemUpdate = Boolean(
      STATE.lastRes?.is_preview
      && !res?.is_preview
      && prevRaw
      && prevRaw === nextRaw
    );
    STATE.lastRes = res;
    _qeApplyCachedCustomOverlay(res);

    const shell = document.getElementById("hud-shell");
    const body = document.getElementById("hud-body");
    const foot = document.getElementById("hud-foot");
    const realmTag = document.getElementById("hud-realm-tag");
    const modeTag = document.getElementById("hud-mode-tag");
    const reqBtn = document.getElementById("btn-hud-requery");
    if (!body) return;

    if (!res || !res.ok) {
      if (shell) shell.className = "hud-shell";
      if (foot) foot.hidden = true;
      renderErrorCard(body, res);
      return;
    }

    const p = res.parsed || {};
    const realm = res.realm || "global";

    if (shell) shell.className = `hud-shell ${rarityCls(p.rarity)}`;
    if (realmTag) {
      realmTag.textContent = realm === "cn" ? "国服 CN" : "国际服 EN";
      realmTag.className = realm === "cn" ? "hud-tag cn" : "hud-tag";
    }
    if (modeTag) modeTag.textContent = res.trigger_mode === "snip" ? "Alt+X" : (res.trigger_mode === "compare" ? "Alt+E" : "Ctrl+D");

    const tr = res.trade || {};
    STATE.portalUrl = tr.portal_url || (realm === "cn"
      ? "https://poe.game.qq.com/trade2/search/poe2/"
      : "https://www.pathofexile.com/trade2/search/poe2/");

    // 如果是同一件装备从 <10ms 预览升级为实盘结果：如果用户还没动手改条件则刷新全量，否则只无闪烁替换价格区！
    if (isSameItemUpdate && STATE.querySeq > 0) {
      const avSlot = document.getElementById("hud-affix-val-slot");
      if (avSlot) {
        const avHtml = buildAffixValuationHtml(res);
        avSlot.innerHTML = avHtml;
        avSlot.hidden = !avHtml;
      }
      const slot = document.getElementById("hud-trade-slot");
      if (slot) slot.innerHTML = buildTradePanelHtml(res.market_quote, tr, p, false);
      return;
    }

    initQueryStateFromParsed(res);
    renderFullHud(res);

    const hasModsOrFilters = p.rarity !== "通货";
    if (foot) foot.hidden = false;
    if (reqBtn) reqBtn.hidden = !hasModsOrFilters;
    const aiBtn = document.getElementById("btn-hud-ai-craft");
    if (aiBtn) aiBtn.hidden = (p.rarity === "通货");
  }

  function renderErrorCard(body, res) {
    if (res?.trigger_mode === "snip") {
      body.innerHTML = `
        <div class="trade-panel" style="margin-top:6px">
          <div class="trade-msg warn">
            <div style="font-weight:700;margin-bottom:5px">AI 截图识图未完成</div>
            <div>${esc(res?.error || "请框选完整清晰的装备悬浮窗后重试。")}</div>
          </div>
        </div>`;
      return;
    }
    const errTitle = res?.uipi_blocked
      ? "游戏正以管理员权限运行（UIPI 拦截）"
      : "未捕获到鼠标悬停物品";
    body.innerHTML = `
      <div class="trade-panel" style="margin-top:6px">
        <div class="trade-msg warn">
          <div style="font-weight:700;margin-bottom:5px">${errTitle}</div>
          <div style="color:var(--text);margin-bottom:8px">${esc(res?.error || "请将光标悬停在装备上再按 Ctrl+D。")}</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.switchAltD()">改用 Alt+D 避冲突</button>
            <button type="button" class="hud-btn" onclick="PoE2PopupHUD.checkClipboardNow()">读剪贴板查价</button>
            ${res?.uipi_blocked ? `<button type="button" class="hud-btn" onclick="PoE2PopupHUD.relaunchAdmin()">管理员重启</button>` : ""}
          </div>
        </div>
      </div>`;
  }

  function buildQualityHeaderBadgeHtml(p) {
    if (!isQualityEligible(p)) return "";
    const qCur = Math.max(0, Math.round(Number(p.quality || 0)));
    const qOn = Boolean(STATE.qopts.quality_on);
    const qMin = Math.max(0, Math.round(Number(STATE.qopts.quality_min || 0)));
    const isModified = qOn && qMin > 0 && qMin !== qCur;
    const isUnrestrictedHigh = !qOn && qCur >= 15;

    let cls = "meta-pill quality-pill ";
    if (isModified) cls += "q-edited";
    else if (qCur >= 20) cls += "q-max";
    else if (qCur > 0) cls += "q-pos";
    else cls += "q-zero";

    let label = qCur > 0 ? `品质 +${qCur}%` : "品质 0%";
    if (isModified) {
      label = `品质 ${qCur > 0 ? `+${qCur}%` : "0%"} → 查≥${qMin}%`;
    } else if (qOn && qMin > 0) {
      label = `品质 +${qCur}% · 查≥${qMin}%`;
    } else if (isUnrestrictedHigh) {
      label = `品质 +${qCur}% (不限)`;
    }
    return `<button type="button" id="hud-quality-badge" class="${cls}" onclick="PoE2PopupHUD.focusQualityInput()" title="点击直接修改查价品质下限（支持直接输入、滚轮或一键查 20% 品质）">${esc(label)}</button>`;
  }

  function refreshQualityBadgeDom() {
    const el = document.getElementById("hud-quality-badge");
    const p = STATE.lastRes?.parsed;
    if (el && p) el.outerHTML = buildQualityHeaderBadgeHtml(p);
  }

  function buildWaystoneHeaderBarHtml(p) {
    const cat = String(p.trade2_category || "").toLowerCase();
    if (cat !== "map.waystone") return "";
    const ws = p.waystone_stats || {};
    const cells = [
      { lbl: "物品稀有度", val: ws.iir > 0 ? `+${ws.iir}%` : "0%", hi: Number(ws.iir || 0) >= 20, core: true },
      { lbl: "怪物群规模", val: ws.packsize > 0 ? `+${ws.packsize}%` : "0%", hi: Number(ws.packsize || 0) >= 15, core: true },
      { lbl: "怪物稀有度", val: ws.rare_monsters > 0 ? `+${ws.rare_monsters}%` : "0%", hi: Number(ws.rare_monsters || 0) >= 15, core: true },
      { lbl: "引路石掉率", val: ws.drop_chance > 0 ? `+${ws.drop_chance}%` : "0%", hi: Number(ws.drop_chance || 0) >= 150, core: false },
    ];
    if (Number(ws.magic_monsters || 0) > 0) {
      cells.push({ lbl: "怪物效能", val: `+${ws.magic_monsters}%`, hi: false, core: false });
    }
    if (ws.revives !== null && ws.revives !== undefined) {
      cells.push({ lbl: "复活", val: `${ws.revives}次`, hi: Number(ws.revives) >= 1, core: false });
    }
    const itemsHtml = cells.map((c) => `
      <span class="ws-metric-pill ${c.hi ? (c.core ? "hi-core" : "hi-sub") : ""}">
        <span class="ws-mk">${esc(c.lbl)}</span>
        <strong class="mono">${esc(c.val)}</strong>
      </span>`).join("");
    const sumHtml = ws.juice_summary
      ? `<div class="ws-juice-note">${esc(ws.juice_summary)}</div>`
      : "";
    return `<div class="ws-metrics-bar">${itemsHtml}</div>${sumHtml}`;
  }

  function renderFullHud(res) {
    const body = document.getElementById("hud-body");
    if (!body) return;
    const p = res.parsed || {};
    const mq = res.market_quote;
    const tr = res.trade || {};
    const ls = p.local_stats || {};
    const isCurrency = p.rarity === "通货";
    const cat = String(p.trade2_category || "").toLowerCase();
    const isWaystone = cat === "map.waystone";
    const ws = p.waystone_stats || {};

    // 1) Item identity header
    const metaPills = [];
    metaPills.push(`<span class="meta-pill">${esc(p.rarity || "稀有")}</span>`);
    if (isWaystone && p.waystone_tier > 0) {
      metaPills.push(`<span class="meta-pill gold">T${p.waystone_tier} 引路石</span>`);
    }
    if (isWaystone && ws.juice_grade) {
      const gCls = ws.juice_grade === "顶配打宝图"
        ? "ws-grade-top"
        : (ws.juice_grade === "高收益打宝图"
          ? "ws-grade-hi"
          : (ws.juice_grade === "高续航掉图" ? "ws-grade-sustain" : "ws-grade-std"));
      metaPills.push(`<span class="meta-pill ws-grade ${gCls}" title="${esc(ws.juice_summary || "")}">${esc(ws.juice_grade)}</span>`);
    }
    if (isWaystone && p.delirious_pct > 0) {
      metaPills.push(`<span class="meta-pill violet">惊悸 ${p.delirious_pct}%</span>`);
    }
    if (p.ilvl) metaPills.push(`<span class="meta-pill gold">iLvl ${p.ilvl}</span>`);
    if (p.tablet_uses > 0) metaPills.push(`<span class="meta-pill cyan">剩余 ${p.tablet_uses} 次</span>`);
    if (p.stack_size > 1) metaPills.push(`<span class="meta-pill cyan">×${p.stack_size}</span>`);
    if (ls.total_dps > 0) {
      const subDps = ls.pdps > 0 && ls.edps > 0 ? ` (${Math.round(ls.pdps)}物/${Math.round(ls.edps)}元)` : "";
      metaPills.push(`<span class="meta-pill gold">${Math.round(ls.total_dps)} DPS${subDps}</span>`);
    }
    if (ls.energy_shield > 0) metaPills.push(`<span class="meta-pill cyan">盾 ${ls.energy_shield}</span>`);
    if (ls.evasion > 0) metaPills.push(`<span class="meta-pill cyan">闪 ${ls.evasion}</span>`);
    if (ls.armour > 0) metaPills.push(`<span class="meta-pill cyan">甲 ${ls.armour}</span>`);
    if (ls.spirit >= 40) metaPills.push(`<span class="meta-pill gold">精魂 ${ls.spirit}</span>`);
    if (p.sockets > 0) metaPills.push(`<span class="meta-pill">${p.sockets}孔</span>`);
    const qualityBadge = buildQualityHeaderBadgeHtml(p);
    if (qualityBadge) metaPills.push(qualityBadge);
    if (p.unidentified) metaPills.push(`<span class="meta-pill red">未鉴定</span>`);
    if (p.corrupted) metaPills.push(`<span class="meta-pill red">已腐化</span>`);
    if (window.PoE2DropAtlas) {
      const dropBadge = window.PoE2DropAtlas.renderBadgeHtml(
        (mq && mq.name_en) || p.name_en || p.name || p.base_type,
        p.name || p.base_type
      );
      if (dropBadge) metaPills.push(dropBadge);
    }

    const headerHtml = `
      <section class="item-head">
        <div class="item-head-row">
          <div class="item-title-wrap">
            <div class="item-title" title="${esc(p.name || p.base_type || "")}">${esc(p.name || p.base_type || "未知物品")}</div>
            ${p.base_type && p.base_type !== p.name ? `<div class="item-base-sub" title="${esc(p.base_type)}">${esc(p.base_type)}</div>` : ""}
          </div>
        </div>
        <div class="item-meta-pills">${metaPills.join("")}</div>
        ${buildWaystoneHeaderBarHtml(p)}
      </section>`;

    // Compact inline alerts (only if present)
    let alertsHtml = "";
    const mh = res.map_hazards || {};
    if (mh.is_map_item && ((mh.hazards || []).length || (mh.juices || []).length)) {
      const hzPills = (mh.hazards || []).map((h) => `<span class="hz-pill ${esc(h.severity)}">${esc(h.label)}</span>`).join("");
      const juPills = (mh.juices || []).map((j) => `<span class="hz-pill juice">${esc(j)}</span>`).join("");
      alertsHtml += `<div class="alert-strip ${mh.severity === "danger" ? "warn" : ""}">${hzPills}${juPills}</div>`;
    }
    if (res.ocr_meta?.source_label) {
      alertsHtml += `<div class="alert-strip">${esc(res.ocr_meta.source_label)}</div>`;
    }

    // 2) EE2 Quick Filter Chips (hidden for plain stackable currency)
    const chipsHtml = isCurrency ? "" : `<section class="ee2-chips" id="hud-ee2-chips">${buildQuickChipsHtml(p)}</section>`;

    // 3) Interactive Mod Checklist + Toolbar
    const modsHtml = isCurrency ? "" : buildModsPanelHtml(res);

    // 3.5) Instant Local Affix Valuation Breakdown (zero rate-limit, auto-hidden when disabled/unsupported)
    const affixValInner = buildAffixValuationHtml(res);
    const affixValHtml = `<section id="hud-affix-val-slot"${affixValInner ? "" : " hidden"}>${affixValInner}</section>`;

    // 4) Live Price Results + Rich Listings Table
    const tradeHtml = `<section id="hud-trade-slot">${buildTradePanelHtml(mq, tr, p, Boolean(res.is_preview || tr.loading))}</section>`;

    // 5) Collapsible Secondary Info (PoB2 Compare / Craft Embryo / Premium) — zero noise by default
    const extrasHtml = buildSecondaryFoldHtml(res);

    body.innerHTML = `
      ${headerHtml}
      ${alertsHtml}
      ${chipsHtml}
      ${modsHtml}
      ${tradeHtml}
      ${affixValHtml}
      <div id="hud-ai-craft-slot"></div>
      ${extrasHtml}`;
  }

  function buildQuickChipsHtml(p) {
    const q = STATE.qopts;
    const chips = [];

    // 底材 vs 同部位
    if (p.rarity !== "传奇" && p.base_type) {
      chips.push(`
        <button type="button" class="qchip ${q.same_base ? "active" : ""}" onclick="PoE2PopupHUD.toggleChip('same_base')" title="开启 = 严格同底材「${esc(p.base_type)}」；关闭 = 同部位类别">
          <span>${q.same_base ? `底材: ${esc(p.base_type.slice(0, 8))}` : "同部位"}</span>
        </button>`);
    }

    // 稀有度筛选（支持普通白底材 / 魔法 / 稀有 / 非传奇 / 传奇 / 不限 一键直选）
    if (p.rarity !== "通货" && p.rarity !== "宝石") {
      const rarOpt = String(q.rarity_filter || "");
      const rarClsMap = {
        normal: "qchip-rar-normal",
        magic: "qchip-rar-magic",
        rare: "qchip-rar-rare",
        nonunique: "qchip-rar-nonunique",
        unique: "qchip-rar-unique",
      };
      const rarCls = rarClsMap[rarOpt] || "";
      chips.push(`
        <label class="qchip qchip-rarity ${rarCls}" title="按物品稀有度搜索同款（支持查白底材 / 魔法 / 稀有 / 非传奇 / 传奇 / 不限）">
          <span class="qchip-lbl">稀有度</span>
          <select id="hud-rarity-select" class="qchip-select" onchange="PoE2PopupHUD.setRarityFilter(this.value)">
            <option value=""${rarOpt === "" ? " selected" : ""}>不限</option>
            <option value="normal"${rarOpt === "normal" ? " selected" : ""}>普通</option>
            <option value="magic"${rarOpt === "magic" ? " selected" : ""}>魔法</option>
            <option value="rare"${rarOpt === "rare" ? " selected" : ""}>稀有</option>
            <option value="nonunique"${rarOpt === "nonunique" ? " selected" : ""}>非传奇</option>
            <option value="unique"${rarOpt === "unique" ? " selected" : ""}>传奇</option>
          </select>
        </label>`);
    }

    // 引路石（Waystone）4 维收益 + 怪物效能 + 复活次数交互筛选芯片
    const chipCat = String(p.trade2_category || "").toLowerCase();
    if (chipCat === "map.waystone") {
      const wsChipDefs = [
        ["map_iir", "稀有度≥", "%", "物品稀有度下限（核心打宝乘区，滚轮 ±1% / Shift ±5%）", true],
        ["map_packsize", "群规模≥", "%", "怪物群规模下限（核心打宝乘区，滚轮 ±1% / Shift ±5%）", true],
        ["map_rare_monsters", "怪稀有≥", "%", "怪物稀有度下限（核心打宝乘区，滚轮 ±1% / Shift ±5%）", true],
        ["map_bonus", "掉率≥", "%", "引路石掉落几率下限（高掉率保图/堡垒续航）", true],
        ["map_magic_monsters", "效能≥", "%", "怪物效能/魔法怪物下限", false],
        ["map_revives", "复活≥", "", "可用复活次数下限", false],
      ];
      for (const [wk, lbl, unit, tip, alwaysShow] of wsChipDefs) {
        if (!alwaysShow && !(wk in (q.ws_val || {}))) continue;
        const wv = Math.max(0, Math.round(Number((q.ws_val || {})[wk] ?? 0)));
        const isOn = Boolean((q.ws_on || {})[wk]);
        const inpW = wk === "map_revives" ? "30px" : "38px";
        chips.push(`
          <span class="qchip qchip-ws ${isOn ? "active" : ""}">
            <span class="qchip-lbl" onclick="PoE2PopupHUD.toggleWsChip('${wk}')" title="${esc(tip)}">${lbl}</span>
            <input type="number" class="qchip-num" style="width:${inpW}" min="0" max="999" value="${wv}" oninput="PoE2PopupHUD.setWsNum('${wk}', this.value, this)" onwheel="PoE2PopupHUD.wheelNum(event, this, 'ws:${wk}')" />
            ${unit ? `<span class="qchip-unit">${unit}</span>` : ""}
          </span>`);
      }
    }

    // 先驱碑牌剩余次数芯片（点击切换开关 + 滚轮微调 + 自动重查）
    if (chipCat === "map.tablet" && Number(p.tablet_uses || 0) > 0) {
      chips.push(`
        <span class="qchip ${q.tablet_uses_on ? "active" : ""}">
          <span class="qchip-lbl" onclick="PoE2PopupHUD.toggleChip('tablet_uses_on')" title="按先驱碑牌剩余使用次数下限筛选（关闭可查全次数；滚轮调节数值）">次数 ≥</span>
          <input type="number" class="qchip-num" style="width:34px" min="1" max="30" value="${q.tablet_uses_min || p.tablet_uses}" oninput="PoE2PopupHUD.setChipNum('tablet_uses', this.value)" onwheel="PoE2PopupHUD.wheelNum(event, this, 'tablet_uses')" />
        </span>`);
    }

    // 物品等级
    if (p.ilvl > 0 && chipCat !== "map.waystone") {
      chips.push(`
        <span class="qchip ${q.ilvl_on ? "active" : ""}">
          <span class="qchip-lbl" onclick="PoE2PopupHUD.toggleChip('ilvl_on')" title="按物品等级下限筛选">物等≥</span>
          <input type="number" class="qchip-num" value="${q.ilvl_min || p.ilvl}" oninput="PoE2PopupHUD.setChipNum('ilvl', this.value)" onwheel="PoE2PopupHUD.wheelNum(event, this, 'ilvl')" />
        </span>`);
    }

    // 武器秒伤 / 防御面板芯片
    const eqDefs = [
      ["dps", "秒伤≥"],
      ["pdps", "物DPS≥"],
      ["es", "护盾≥"],
      ["ev", "闪避≥"],
      ["ar", "护甲≥"],
      ["spirit", "精魂≥"],
    ];
    for (const [ek, lbl] of eqDefs) {
      if (ek in q.equip_val) {
        chips.push(`
          <span class="qchip ${q.equip_on[ek] ? "active" : ""}">
            <span class="qchip-lbl" onclick="PoE2PopupHUD.toggleEquipChip('${ek}')">${lbl}</span>
            <input type="number" class="qchip-num" value="${q.equip_val[ek]}" oninput="PoE2PopupHUD.setEquipNum('${ek}', this.value)" onwheel="PoE2PopupHUD.wheelNum(event, this, 'eq:${ek}')" />
          </span>`);
      }
    }

    // 插槽与品质（所有支持品质的装备/武器/防具/饰品/药剂/宝石/珠宝常驻显示可编辑品质芯片，哪怕当前品质 0% 也能随时改 20% 查价！）
    if (p.sockets > 0) {
      chips.push(`
        <span class="qchip ${q.sockets_on ? "active" : ""}">
          <span class="qchip-lbl" onclick="PoE2PopupHUD.toggleChip('sockets_on')">插槽≥</span>
          <input type="number" class="qchip-num" style="width:32px" value="${q.sockets_min || p.sockets}" oninput="PoE2PopupHUD.setChipNum('sockets', this.value)" onwheel="PoE2PopupHUD.wheelNum(event, this, 'sockets')" />
        </span>`);
    }
    if (isQualityEligible(p)) {
      const qVal = Math.max(0, Math.min(30, Math.round(Number(q.quality_min || 0))));
      const isAt20 = Boolean(q.quality_on && qVal >= 20);
      chips.push(`
        <span class="qchip qchip-quality ${q.quality_on ? "active" : ""}">
          <span class="qchip-lbl" onclick="PoE2PopupHUD.toggleChip('quality_on')" title="点击开关品质筛选；支持直接输入数值或滚轮微调（±1% / Shift ±5%）">品质≥</span>
          <input type="number" id="hud-quality-inp" class="qchip-num" style="width:36px" min="0" max="30" value="${qVal}" oninput="PoE2PopupHUD.setChipNum('quality', this.value, this)" onwheel="PoE2PopupHUD.wheelNum(event, this, 'quality')" />
          <span class="qchip-unit">%</span>
          <button type="button" id="hud-quality-20-btn" class="qchip-preset ${isAt20 ? "on" : ""}" onclick="PoE2PopupHUD.quickToggleQuality20()" title="${isAt20 ? "当前已查 ≥20%，点击重置为 0%（不限品质）" : "一键查 ≥20% 满品质同款行情"}">20%</button>
        </span>`);
    }

    // 腐化 3 态芯片
    const corrLabel = q.corrupted === "false" ? "未腐化" : (q.corrupted === "true" ? "已腐化" : "腐化:不限");
    const corrCls = q.corrupted === "true" ? "active-red" : (q.corrupted === "false" ? "active-cyan" : "");
    chips.push(`
      <button type="button" class="qchip ${corrCls}" onclick="PoE2PopupHUD.cycleCorrupted()" title="点击循环切换：不限 → 未腐化 → 已腐化">
        <span>${corrLabel}</span>
      </button>`);

    // 挂单方式（仅秒传一口价 vs 全部在线）
    const isSec = q.buyout_mode === "securable";
    chips.push(`
      <button type="button" class="qchip ${isSec ? "active-cyan" : ""}" onclick="PoE2PopupHUD.toggleBuyoutMode()" title="切换：仅异步秒传一口价 / 全部在线挂单">
        <span>${isSec ? "仅秒传一口价" : "全部在线"}</span>
      </button>`);

    // 标价币种过滤
    const curLabels = { "": "币种:全", exalted: "仅崇高 E", chaos: "仅混沌 C", divine: "仅神圣 D" };
    chips.push(`
      <button type="button" class="qchip ${q.currency_filter ? "active" : ""}" onclick="PoE2PopupHUD.cycleCurrency()" title="点击按挂单标价币种筛选">
        <span>${curLabels[q.currency_filter] || "币种:全"}</span>
      </button>`);

    return chips.join("");
  }

  function buildModsPanelHtml(res) {
    const models = STATE.modsModel;
    const matrix = Array.isArray(res.tier_matrix) ? res.tier_matrix : [];
    const activeTierKey = res.trade?.active_tier_key || "";
    if (!models.length && !matrix.length) return "";

    const tierSegs = matrix.map((row, idx) => {
      const priceBit = row.queried && row.status_text && !row.status_text.includes("点击")
        ? `<span class="seg-price">${esc(row.status_text.replace(/（.*?）/g, ""))}</span>`
        : "";
      return `
        <button type="button" class="mini-seg ${row.key === activeTierKey ? "active" : ""}" onclick="PoE2PopupHUD.selectTier(${idx})" title="${esc((row.mod_labels || []).join(" + "))}">
          <span>${esc(row.title.replace(/\s*\(.*?\)/g, ""))}</span>${priceBit}
        </button>`;
    }).join("");

    const rollBtns = [
      [0.80, "80%"],
      [0.90, "90%"],
      [1.0, "原值"],
      [0, "清空值"],
    ].map(([ratio, lbl]) => `
      <button type="button" class="mini-seg ${STATE.rollScale === ratio ? "active" : ""}" onclick="PoE2PopupHUD.applyRollRatio(${ratio})" title="按当前词缀实值批量缩放所有下限">${lbl}</button>
    `).join("");

    const hasPreSufSplit = models.some((m) => m.sec === "explicit" && m.affix === "前")
      && models.some((m) => m.sec === "explicit" && m.affix === "后");
    let lastGroupLbl = "";
    const rowsHtml = models.map((m) => {
      const canF = Boolean(m.stat_id);
      const aff = window.PoE2Affinity && (
        window.PoE2Affinity.findByStatId(m.stat_id)
        || window.PoE2Affinity.findInText(m.zh)
        || window.PoE2Affinity.findInText(m.raw)
      );
      const rowCls = [
        "mod-row",
        m.checked ? "checked" : "",
        m.isPseudo ? "pseudo-row" : "",
        m.kind === "fractured" ? "frac-row" : "",
        aff ? "has-affinity" : "",
        !canF ? "disabled" : "",
      ].filter(Boolean).join(" ");
      const hasVal = m.roll_val !== null && m.roll_val !== undefined || m.min_val !== null && m.min_val !== undefined || m.max_val !== null && m.max_val !== undefined;
      let groupDivider = "";
      if (hasPreSufSplit && m.sec === "explicit") {
        const gLbl = m.kind === "fractured" ? "破裂锁定"
          : (m.affix === "前" ? "前缀词缀（按 T 级排序）"
            : (m.affix === "后" ? "后缀词缀（按 T 级排序）" : "其他词缀"));
        if (gLbl !== lastGroupLbl) {
          lastGroupLbl = gLbl;
          groupDivider = `<div class="mod-group-sep">${gLbl}</div>`;
        }
      }
      const dispZh = aff && /^Grants\s+/i.test(String(m.zh || "").trim()) ? `获得 ${aff.cn}` : m.zh;
      const affAttr = aff ? ` data-affinity-en="${esc(aff.en)}"` : ` title="${esc(m.zh)}${m.zh !== m.raw ? ` | ${m.raw}` : ""}"`;
      const affChip = aff ? `<span class="aff-hint-chip">✦ ${esc(aff.tag)}</span>` : "";
      return `${groupDivider}
        <div class="${rowCls}" onclick="PoE2PopupHUD.onModRowClick(event, ${m.uid})"${affAttr}>
          ${canF
            ? `<input type="checkbox" class="mod-chk" id="mchk-${m.uid}" ${m.checked ? "checked" : ""} onchange="PoE2PopupHUD.toggleMod(${m.uid}, this.checked)" onclick="event.stopPropagation()" />`
            : `<span class="mod-chk-spacer"></span>`}
          ${m.tier_badge ? `<span class="${badgeCls(m)}">${esc(m.tier_badge)}</span>` : ""}
          <div class="mod-txt">${esc(dispZh)}${affChip}</div>
          ${canF && hasVal ? `
            <div class="mod-bounds" onclick="event.stopPropagation()">
              <input type="number" step="any" class="bound-inp" id="mmin-${m.uid}" placeholder="下限" value="${m.min_val ?? ""}" oninput="PoE2PopupHUD.setModBound(${m.uid}, 'min', this.value)" onwheel="PoE2PopupHUD.wheelModBound(event, ${m.uid}, 'min', this)" />
              <span class="bound-sep">~</span>
              <input type="number" step="any" class="bound-inp" id="mmax-${m.uid}" placeholder="上限" value="${m.max_val ?? ""}" oninput="PoE2PopupHUD.setModBound(${m.uid}, 'max', this.value)" onwheel="PoE2PopupHUD.wheelModBound(event, ${m.uid}, 'max', this)" />
            </div>` : ""}
        </div>`;
    }).join("");

    return `
      <section class="mods-panel" id="hud-mods-panel">
        <div class="mods-toolbar">
          <div class="toolbar-group">${tierSegs || `<span style="font-size:10.5px;color:var(--dim)">词缀筛选（点击整行勾选）</span>`}</div>
          <div class="toolbar-group">
            ${rollBtns}
            <button type="button" class="mini-seg ${STATE.autoQuery ? "auto-on" : ""}" id="btn-auto-query" onclick="PoE2PopupHUD.toggleAutoQuery()" title="勾选或改数值后自动防抖重查（420ms）">${STATE.autoQuery ? "自动查:开" : "自动查:关"}</button>
          </div>
        </div>
        <div class="mods-list" id="hud-mods-list">${rowsHtml}</div>
      </section>`;
  }

  function buildAffixValuationHtml(res) {
    const av = res && res.affix_valuation;
    if (!av || !av.ok) return "";
    const rng = av.estimated_range || {};
    const rangeLabel = String(rng.label || "").trim();
    const conf = String(av.confidence || "中");
    const confCls = conf === "高" ? "conf-hi" : (conf === "中" ? "conf-mid" : "conf-lo");
    const confReason = String(av.confidence_reason || "");
    const rawAttrs = Array.isArray(av.mod_attributions) ? av.mod_attributions : [];

    // 取前 5 条最有影响力的词缀芯片；若存在被挤出前 5 的负向拖累词，替换第 5 槽位以保持正负归因透明
    let topAttrs = rawAttrs.slice(0, 5);
    if (rawAttrs.length > 5 && !topAttrs.some((a) => a.grade === "drag")) {
      const firstDrag = rawAttrs.find((a) => a.grade === "drag");
      if (firstDrag) topAttrs = [...topAttrs.slice(0, 4), firstDrag];
    }

    const chipsHtml = topAttrs.map((a) => {
      const g = a.grade === "boost" ? "boost" : (a.grade === "drag" ? "drag" : "neutral");
      const isTopBoost = g === "boost" && Number(a.score || 0) >= 65;
      const glyph = g === "boost" ? "▲" : (g === "drag" ? "▼" : "•");
      const wPct = Number(a.weight_pct || 0);
      const pctTxt = wPct > 0 ? `+${wPct}%` : (wPct < 0 ? `${wPct}%` : "");
      const tLbl = a.tier_label ? `<span class="av-ctier">${esc(a.tier_label)}</span>` : "";
      const tip = [a.text, a.reason].filter(Boolean).join(" — ");
      return `
        <span class="av-chip av-${g}${isTopBoost ? " av-top" : ""}" title="${esc(tip)}">
          <span class="av-glyph" aria-hidden="true">${glyph}</span>
          ${tLbl}
          <span class="av-ctxt">${esc(a.short_text || a.text || "")}</span>
          ${pctTxt ? `<span class="av-cpct mono">${esc(pctTxt)}</span>` : ""}
        </span>`;
    }).join("");

    const craftHtml = av.crafting_note
      ? `<div class="av-craft-line">⚒ ${esc(av.crafting_note)}</div>`
      : "";

    return `
      <details class="av-panel" id="hud-av-details"${STATE.affixValOpen ? " open" : ""}>
        <summary class="av-summary" title="${esc(confReason || "纯本地毫秒级词缀归因与参考估价，零网络请求不触发限流")}">
          <span class="av-title">本地词缀价值拆解 · 零限流</span>
          <span class="av-badges">
            ${rangeLabel ? `<span class="av-range mono">本地参考 ${esc(rangeLabel)}</span>` : ""}
            <span class="av-conf ${confCls}">可信度·${esc(conf)}</span>
          </span>
        </summary>
        <div class="av-body">
          ${chipsHtml ? `<div class="av-chips">${chipsHtml}</div>` : ""}
          ${craftHtml}
        </div>
      </details>`;
  }

  function buildTradePanelHtml(mq, tr, p, isLoading) {
    const list = (tr && tr.listings) || [];
    const sum = (tr && tr.summary) || {};
    const hasLiveListings = list.length > 0;
    const loadBar = isLoading ? `<div class="trade-loading-bar"></div>` : "";

    // A) 纯通货/印记即时市价（无 Trade2 挂单）
    if (mq && !hasLiveListings && !isLoading) {
      const ch = Number(mq.change_7d_pct || 0);
      const chCol = ch >= 0 ? "var(--emerald)" : "var(--crimson)";
      return `
        <div class="trade-panel">
          <div class="summary-row three-col">
            <div class="stat-cell">
              <div class="stat-lbl">单价 (神圣)</div>
              <div class="stat-val">${Number(mq.unit_divine).toFixed(mq.unit_divine >= 1 ? 2 : 3)} D</div>
            </div>
            <div class="stat-cell">
              <div class="stat-lbl">单价 (崇高)</div>
              <div class="stat-val cyan">${Number(mq.unit_exalted).toFixed(1)} E</div>
            </div>
            <div class="stat-cell">
              <div class="stat-lbl">${mq.stack_size > 1 ? `整组 ×${mq.stack_size}` : "7日涨跌"}</div>
              <div class="stat-val" style="color:${mq.stack_size > 1 ? "var(--gold-bright)" : chCol}">
                ${mq.stack_size > 1 ? `${Number(mq.total_divine).toFixed(2)} D` : `${ch >= 0 ? "+" : ""}${ch.toFixed(1)}%`}
              </div>
              ${mq.stack_size > 1 ? `<div class="stat-sub">${Number(mq.total_exalted).toFixed(0)} E</div>` : ""}
            </div>
          </div>
          ${buildRefQuoteLineHtml(mq, p, false)}
          ${tr?.message ? `<div class="trade-msg">${esc(tr.message)}</div>` : ""}
        </div>`;
    }

    // B) 正在加载骨架（保留上方参考价条）
    if (isLoading && !hasLiveListings) {
      const refLine = buildRefQuoteLineHtml(mq, p, true);
      return `
        <div class="trade-panel">
          ${loadBar}
          ${refLine}
          <div class="skel-wrap">
            <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-bottom:4px">
              <div class="skel-line" style="height:28px"></div>
              <div class="skel-line" style="height:28px"></div>
              <div class="skel-line" style="height:28px"></div>
            </div>
            <div class="skel-line"></div>
            <div class="skel-line"></div>
            <div class="skel-line" style="width:82%"></div>
          </div>
        </div>`;
    }

    // C) 真实 Trade2 实盘挂单列表
    if (hasLiveListings) {
      const pMin = fmtPrimaryPrice(sum.fair_min_div ?? sum.min_div, sum.fair_min_ex ?? sum.min_ex, list[0]);
      const pMed = fmtPrimaryPrice(sum.fair_median_div ?? sum.median_div, sum.fair_median_ex ?? sum.median_ex, list[Math.floor(list.length / 2)]);
      const adv = sum.sell_advice || null;
      const hist = Array.isArray(sum.histogram) ? sum.histogram : [];
      const stackN = Number(sum.stack_size || p?.stack_size || 1);
      const hasStackTotal = stackN > 1 && Number(sum.stack_total_ex || 0) > 0;

      const histHtml = hist.length >= 2 ? `
        <div class="hist-wrap" title="去噪价格分布直方图">
          ${hist.map((b) => `
            <div class="hist-col" title="约 ${esc(b.label)} · ${b.count} 条">
              <div class="hist-bar-track"><div class="hist-bar" style="height:${Math.max(12, b.pct)}%"></div></div>
              <div class="hist-lbl">${esc(b.label.replace(/\s+/g, ""))}</div>
            </div>`).join("")}
        </div>` : "";

      const refLine = buildRefQuoteLineHtml(mq, p, true);

      const sellHtml = adv ? `
        <div class="sell-strip">
          <div class="sell-strip-btns">
            <button type="button" class="sell-pill" onclick="PoE2PopupHUD.copySellNote('${esc(adv.fast.note)}')" title="点击复制定价标签 ${esc(adv.fast.note)}"><span>${esc(adv.fast.label)}</span><strong>${esc(adv.fast.price)}</strong></button>
            <button type="button" class="sell-pill" onclick="PoE2PopupHUD.copySellNote('${esc(adv.normal.note)}')" title="点击复制定价标签 ${esc(adv.normal.note)}"><span>${esc(adv.normal.label)}</span><strong>${esc(adv.normal.price)}</strong></button>
            <button type="button" class="sell-pill" onclick="PoE2PopupHUD.copySellNote('${esc(adv.patient.note)}')" title="点击复制定价标签 ${esc(adv.patient.note)}"><span>${esc(adv.patient.label)}</span><strong>${esc(adv.patient.price)}</strong></button>
          </div>
        </div>` : "";

      const isWaystoneItem = String(p?.trade2_category || "").toLowerCase() === "map.waystone";
      const rowsHtml = list.slice(0, 10).map((l, idx) => {
        const specBits = [];
        if (isWaystoneItem && Array.isArray(l.stats_brief) && l.stats_brief.length) {
          specBits.push(...l.stats_brief.slice(0, 4).map((s) => `<span class="l-ws-stat">${esc(s)}</span>`));
          if (l.corrupted) specBits.push(`<span class="corr-dot">腐</span>`);
        } else {
          if (l.ilvl) specBits.push(`i${l.ilvl}`);
          if (l.sockets > 0) specBits.push(`${l.sockets}孔`);
          if (l.quality > 0) specBits.push(`<span class="l-qual ${l.quality >= 20 ? "q-max" : ""}">品+${l.quality}%</span>`);
          if (Array.isArray(l.stats_brief) && l.stats_brief.length) specBits.push(...l.stats_brief.slice(0, 2).map((s) => esc(s)));
          if (l.corrupted) specBits.push(`<span class="corr-dot">腐</span>`);
        }
        const specsStr = specBits.length ? specBits.join("·") : esc(l.item_base || "—");
        const ageStr = l.age_text || "—";
        const aCls = ageCls(l.age_hours);
        return `
          <div class="listing-row ${l.suspect ? "suspect" : ""}" data-lidx="${idx}"
               onmouseenter="PoE2PopupHUD.showListingHover(event, ${idx})"
               onmouseleave="PoE2PopupHUD.hideHovercard()"
               onclick="PoE2PopupHUD.showListingHover(event, ${idx}, true)">
            <span class="l-price">${esc(l.amount)} ${esc(l.currency_short || l.currency)}</span>
            <span class="l-eq">${l.exalted_eq}E</span>
            <span class="l-specs">${specsStr}</span>
            <span class="l-age ${aCls}" title="上架于 ${esc(l.indexed || "")}">${esc(ageStr)}</span>
            <span class="l-acct" title="${l.suspect ? esc(l.suspect_reason) : esc(l.account || "")}">${l.suspect ? "!" : ""}${esc(l.account || "—")}</span>
            <button type="button" class="buy-btn ${l.is_instant_buyout ? "" : "whisper"}" onclick="event.stopPropagation();PoE2PopupHUD.travelBuy(${idx})" title="${l.is_instant_buyout ? "一键传送卖家藏身处直接购买" : "复制/发送官方交易密语"}">${l.is_instant_buyout ? "传送买" : "密语"}</button>
          </div>`;
      }).join("");

      return `
        <div class="trade-panel">
          ${loadBar}
          ${refLine}
          ${tr?.warning ? `<div class="denoise-line">${esc(tr.warning)}</div>` : ""}
          <div class="summary-row ${histHtml ? "" : "three-col"}">
            <div class="stat-cell">
              <div class="stat-lbl">${sum.suspect_count ? "去噪最低" : "在售最低"}</div>
              <div class="stat-val">${esc(pMin.main)}</div>
              ${pMin.sub ? `<div class="stat-sub">${esc(pMin.sub)}</div>` : ""}
            </div>
            <div class="stat-cell">
              <div class="stat-lbl">中位均价</div>
              <div class="stat-val cyan">${esc(pMed.main)}</div>
              ${pMed.sub ? `<div class="stat-sub">${esc(pMed.sub)}</div>` : ""}
            </div>
            <div class="stat-cell">
              <div class="stat-lbl">${hasStackTotal ? `整组 ×${stackN}` : "在线同款"}</div>
              <div class="stat-val">${hasStackTotal ? `${Number(sum.stack_total_div) >= 0.5 ? `${Number(sum.stack_total_div).toFixed(2)} D` : `${Number(sum.stack_total_ex).toFixed(0)} E`}` : (tr.total || list.length)}</div>
              <div class="stat-sub">${esc(tr.applied_status === "securable" ? "仅秒传一口价" : "全部在线")}${tr.via_cloud_relay ? " · ☁云端加速" : ""}</div>
            </div>
            ${histHtml}
          </div>
          ${sum.denoise_warning ? `<div class="denoise-line">${esc(sum.denoise_warning)}</div>` : ""}
          ${sellHtml}
          <div class="listings-table-head">
            <span>标价</span><span>折算</span><span>属性（悬停看词缀）</span><span style="text-align:right">上架</span><span>卖家</span><span>购买</span>
          </div>
          <div class="listings-rows">${rowsHtml}</div>
        </div>`;
    }

    // D) 0 挂单或错误提示
    const isNetTimeout = Boolean(tr && (tr.is_network_timeout || String(tr.error || "").includes("超时")));
    const isGlobalNow = (STATE.lastRes && STATE.lastRes.realm) !== "cn";
    return `
      <div class="trade-panel">
        ${loadBar}
        ${buildRefQuoteLineHtml(mq, p, true)}
        <div class="trade-msg ${tr?.error ? "warn" : ""}">
          <div>${esc(tr?.error || tr?.message || "当前条件 0 件挂单，请取消次要词缀或点上方「80% / 清空值」放宽条件。")}</div>
          <div style="margin-top:7px;display:flex;gap:6px;flex-wrap:wrap">
            ${tr?.needs_cookie
              ? `<button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.openSettings()">去设置填本机 POESESSID</button>`
              : (isNetTimeout
                ? `${isGlobalNow ? `<button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.switchCloudRelayAndRetry()">☁ 切云端中转重试</button>` : ""}
                   <button type="button" class="hud-btn" onclick="PoE2PopupHUD.requeryMods()">重试查询</button>
                   <button type="button" class="hud-btn" onclick="PoE2PopupHUD.openSettings()">🌐 网络诊断</button>`
                : `<button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.applyRollRatio(0)">清空数值放宽重查</button>
                   <button type="button" class="hud-btn" onclick="PoE2PopupHUD.requeryMods()">重试查询</button>`)}
          </div>
        </div>
      </div>`;
  }

  function buildSecondaryFoldHtml(res) {
    const parts = [];
    if (res.premium_note) {
      parts.push(`<div style="color:var(--gold-bright);margin-bottom:4px">${esc(res.premium_note)}</div>`);
    }
    const cp = res.craft_potential || {};
    if (Array.isArray(cp.hints) && cp.hints.length) {
      parts.push(cp.hints.map((h) => `<div>${esc(h)}</div>`).join(""));
    }
    const cmp = res.compare || {};
    if (cmp && cmp.ok && !cmp.non_equippable && cmp.slot_label) {
      if (cmp.has_pob_baseline) {
        const d = cmp.deltas || {};
        const dpsPct = Number(d.dps_pct || 0);
        const ehpPct = Number(d.ehp_pct || 0);
        parts.push(`<div style="margin-top:4px">换装对比 (${esc(cmp.slot_label)})：DPS <strong class="mono" style="color:${dpsPct >= 0 ? "var(--emerald)" : "var(--crimson)"}">${dpsPct >= 0 ? "+" : ""}${dpsPct.toFixed(1)}%</strong> · EHP <strong class="mono" style="color:${ehpPct >= 0 ? "var(--emerald)" : "var(--crimson)"}">${ehpPct >= 0 ? "+" : ""}${ehpPct.toFixed(1)}%</strong> · ${esc(cmp.verdict || "")}</div>`);
      } else if (cmp.verdict) {
        parts.push(`<div style="margin-top:4px">${esc(cmp.verdict)}</div>`);
      }
    }
    if (!parts.length) return "";
    return `
      <details class="sec-fold">
        <summary>
          <span>做装潜力 / 换装评估</span>
          <span style="font-size:10.5px;color:var(--dim)">展开</span>
        </summary>
        <div class="sec-fold-body">${parts.join("")}</div>
      </details>`;
  }

  /* ==================== Interactive Filter Controls + Auto-Debounced Query ==================== */
  function refreshChipsDom() {
    const el = document.getElementById("hud-ee2-chips");
    if (el && STATE.lastRes?.parsed) el.innerHTML = buildQuickChipsHtml(STATE.lastRes.parsed);
  }

  function scheduleAutoQuery(immediate = false) {
    clearTimeout(STATE.debounceTimer);
    if (!STATE.autoQuery && !immediate) return;
    const delay = immediate ? 0 : 420;
    STATE.debounceTimer = setTimeout(() => { requeryMods(); }, delay);
  }

  function toggleChip(key) {
    STATE.qopts[key] = !STATE.qopts[key];
    if (key === "ilvl_on" && STATE.qopts.ilvl_on && !(Number(STATE.qopts.ilvl_min || 0) > 0)) {
      STATE.qopts.ilvl_min = Number(STATE.lastRes?.parsed?.ilvl || 0);
    }
    if (key === "tablet_uses_on" && STATE.qopts.tablet_uses_on && !(Number(STATE.qopts.tablet_uses_min || 0) > 0)) {
      const tu = Number(STATE.lastRes?.parsed?.tablet_uses || 0);
      STATE.qopts.tablet_uses_min = tu >= 8 ? Math.max(4, tu - 2) : (tu >= 4 ? Math.max(3, tu - 1) : Math.max(1, tu));
    }
    if (key === "quality_on") {
      if (STATE.qopts.quality_on && !(Number(STATE.qopts.quality_min || 0) > 0)) {
        const rawQ = Number(STATE.lastRes?.parsed?.quality || 0);
        STATE.qopts.quality_min = rawQ > 0 ? rawQ : 20;
      }
      refreshQualityBadgeDom();
    }
    refreshChipsDom();
    scheduleAutoQuery();
  }

  function setChipNum(kind, rawVal, inpEl = null) {
    const v = Number(rawVal || 0);
    if (kind === "ilvl") { STATE.qopts.ilvl_min = v; STATE.qopts.ilvl_on = v > 0; }
    else if (kind === "tablet_uses") {
      const clamped = Math.max(0, Math.min(30, Math.round(v)));
      STATE.qopts.tablet_uses_min = clamped;
      STATE.qopts.tablet_uses_on = clamped > 0;
    }
    else if (kind === "sockets") { STATE.qopts.sockets_min = v; STATE.qopts.sockets_on = v > 0; }
    else if (kind === "quality") {
      const clamped = Math.max(0, Math.min(30, Math.round(Number.isFinite(v) ? v : 0)));
      STATE.qopts.quality_min = clamped;
      STATE.qopts.quality_on = clamped > 0;
      const qInp = inpEl || document.getElementById("hud-quality-inp");
      const chipEl = qInp && qInp.closest ? qInp.closest(".qchip") : null;
      if (chipEl) chipEl.classList.toggle("active", STATE.qopts.quality_on);
      const q20Btn = document.getElementById("hud-quality-20-btn");
      if (q20Btn) q20Btn.classList.toggle("on", STATE.qopts.quality_on && clamped >= 20);
      refreshQualityBadgeDom();
    }
    scheduleAutoQuery();
  }

  function quickToggleQuality20() {
    const isAt20 = Boolean(STATE.qopts.quality_on && Number(STATE.qopts.quality_min || 0) >= 20);
    if (isAt20) {
      STATE.qopts.quality_min = 0;
      STATE.qopts.quality_on = false;
    } else {
      STATE.qopts.quality_min = 20;
      STATE.qopts.quality_on = true;
    }
    refreshChipsDom();
    refreshQualityBadgeDom();
    scheduleAutoQuery();
  }

  function focusQualityInput() {
    const inp = document.getElementById("hud-quality-inp");
    if (!inp) return;
    inp.focus();
    try { inp.select(); } catch {}
  }

  function toggleWsChip(wk) {
    const nextOn = !Boolean(STATE.qopts.ws_on[wk]);
    STATE.qopts.ws_on[wk] = nextOn;
    if (nextOn && !(Number(STATE.qopts.ws_val[wk] || 0) > 0)) {
      const ws = STATE.lastRes?.parsed?.waystone_stats || {};
      const rawMap = {
        map_iir: ws.iir,
        map_packsize: ws.packsize,
        map_rare_monsters: ws.rare_monsters,
        map_bonus: ws.drop_chance,
        map_magic_monsters: ws.magic_monsters,
        map_revives: ws.revives,
      };
      const rawV = Number(rawMap[wk] || 0);
      STATE.qopts.ws_val[wk] = wk === "map_revives"
        ? Math.max(1, rawV)
        : (rawV > 0 ? Math.max(5, Math.floor(rawV * 0.85)) : 15);
    }
    refreshChipsDom();
    scheduleAutoQuery();
  }

  function setWsNum(wk, rawVal, inpEl = null) {
    const v = Math.max(0, Math.min(999, Math.round(Number(rawVal || 0))));
    STATE.qopts.ws_val[wk] = v;
    STATE.qopts.ws_on[wk] = v > 0;
    const chipEl = inpEl && inpEl.closest ? inpEl.closest(".qchip") : null;
    if (chipEl) chipEl.classList.toggle("active", v > 0);
    scheduleAutoQuery();
  }

  function toggleEquipChip(ek) {
    STATE.qopts.equip_on[ek] = !STATE.qopts.equip_on[ek];
    refreshChipsDom();
    scheduleAutoQuery();
  }

  function setEquipNum(ek, rawVal) {
    const v = Number(rawVal || 0);
    STATE.qopts.equip_val[ek] = v;
    STATE.qopts.equip_on[ek] = v > 0;
    scheduleAutoQuery();
  }

  function setRarityFilter(val) {
    const clean = ["", "normal", "magic", "rare", "nonunique", "unique"].includes(String(val || ""))
      ? String(val || "")
      : "";
    STATE.qopts.rarity_filter = clean;
    refreshChipsDom();
    scheduleAutoQuery(true);
  }

  function cycleCorrupted() {
    const order = ["any", "false", "true"];
    const next = order[(order.indexOf(STATE.qopts.corrupted) + 1) % order.length];
    STATE.qopts.corrupted = next;
    refreshChipsDom();
    scheduleAutoQuery();
  }

  function toggleBuyoutMode() {
    STATE.qopts.buyout_mode = STATE.qopts.buyout_mode === "securable" ? "available" : "securable";
    refreshChipsDom();
    scheduleAutoQuery();
  }

  function cycleCurrency() {
    const order = ["", "exalted", "chaos", "divine"];
    const next = order[(order.indexOf(STATE.qopts.currency_filter) + 1) % order.length];
    STATE.qopts.currency_filter = next;
    refreshChipsDom();
    scheduleAutoQuery();
  }

  function wheelNum(ev, inp, key) {
    ev.preventDefault();
    const step = ev.shiftKey ? 5 : 1;
    const delta = ev.deltaY < 0 ? step : -step;
    let next = Math.max(0, Math.round((Number(inp.value || 0) + delta) * 10) / 10);
    if (key === "tablet_uses" || key === "quality") next = Math.min(30, Math.round(next));
    else if (key.startsWith("ws:")) next = Math.min(999, Math.round(next));
    inp.value = String(next);
    const chipEl = inp.closest ? inp.closest(".qchip") : null;
    if (chipEl) chipEl.classList.toggle("active", next > 0);
    if (key.startsWith("eq:")) setEquipNum(key.slice(3), next);
    else if (key.startsWith("ws:")) setWsNum(key.slice(3), next, inp);
    else setChipNum(key, next, inp);
  }

  function onModRowClick(ev, uid) {
    const m = STATE.modsModel.find((x) => x.uid === uid);
    if (!m || !m.stat_id) return;
    toggleMod(uid, !m.checked);
  }

  function toggleMod(uid, nextChecked) {
    const m = STATE.modsModel.find((x) => x.uid === uid);
    if (!m || !m.stat_id) return;
    m.checked = Boolean(nextChecked);
    const chk = document.getElementById(`mchk-${uid}`);
    if (chk) chk.checked = m.checked;
    const row = chk ? chk.closest(".mod-row") : null;
    if (row) row.classList.toggle("checked", m.checked);
    scheduleAutoQuery();
  }

  function setModBound(uid, bound, rawVal) {
    const m = STATE.modsModel.find((x) => x.uid === uid);
    if (!m) return;
    const val = rawVal === "" ? null : Number(rawVal);
    if (bound === "max") m.max_val = Number.isFinite(val) ? val : null;
    else m.min_val = Number.isFinite(val) ? val : null;
    if (!m.checked && m.stat_id && val !== null) {
      m.checked = true;
      const chk = document.getElementById(`mchk-${uid}`);
      if (chk) { chk.checked = true; chk.closest(".mod-row")?.classList.add("checked"); }
    }
    scheduleAutoQuery();
  }

  function wheelModBound(ev, uid, bound, inp) {
    ev.preventDefault();
    const step = ev.shiftKey ? 5 : 1;
    const delta = ev.deltaY < 0 ? step : -step;
    const cur = inp.value === "" ? 0 : Number(inp.value);
    const next = Math.round((cur + delta) * 10) / 10;
    inp.value = String(next);
    setModBound(uid, bound, String(next));
  }

  function applyRollRatio(ratio) {
    STATE.rollScale = ratio;
    for (const m of STATE.modsModel) {
      if (m.roll_val === null || m.roll_val === undefined) continue;
      const rv = Number(m.roll_val);
      if (ratio === 0) {
        m.min_val = null;
        m.max_val = null;
      } else if (m.inverted) {
        const adj = Math.abs(rv) * ratio;
        m.max_val = -(Math.abs(rv) >= 10 ? Math.floor(adj) : Number(adj.toFixed(1)));
        m.min_val = null;
      } else {
        const isSmallInt = rv > 0 && rv <= 4 && Number.isInteger(rv);
        const adj = isSmallInt ? rv : rv * ratio;
        m.min_val = Math.abs(rv) >= 10 ? Math.floor(adj) : Number(adj.toFixed(1));
      }
      const minEl = document.getElementById(`mmin-${m.uid}`);
      const maxEl = document.getElementById(`mmax-${m.uid}`);
      if (minEl) minEl.value = m.min_val ?? "";
      if (maxEl) maxEl.value = m.max_val ?? "";
    }
    // 同步缩放面板防御/DPS 与引路石 4 维收益芯片数值
    const ls = STATE.lastRes?.parsed?.local_stats || {};
    const scaleMap = { dps: ls.total_dps, pdps: ls.pdps, es: ls.energy_shield, ev: ls.evasion, ar: ls.armour, spirit: ls.spirit };
    const ws = STATE.lastRes?.parsed?.waystone_stats || {};
    const wsScaleMap = {
      map_iir: ws.iir,
      map_packsize: ws.packsize,
      map_rare_monsters: ws.rare_monsters,
      map_bonus: ws.drop_chance,
      map_magic_monsters: ws.magic_monsters,
    };
    let chipsChanged = false;
    if (ratio > 0) {
      for (const [k, rawV] of Object.entries(scaleMap)) {
        if (k in STATE.qopts.equip_val && rawV > 0) {
          STATE.qopts.equip_val[k] = Math.floor(rawV * ratio);
          chipsChanged = true;
        }
      }
      for (const [wk, rawV] of Object.entries(wsScaleMap)) {
        if (wk in (STATE.qopts.ws_val || {}) && Number(rawV || 0) > 0) {
          STATE.qopts.ws_val[wk] = Math.floor(Number(rawV) * ratio);
          chipsChanged = true;
        }
      }
    } else if (String(STATE.lastRes?.parsed?.trade2_category || "").toLowerCase() === "map.waystone") {
      for (const wk of Object.keys(STATE.qopts.ws_on || {})) {
        STATE.qopts.ws_on[wk] = false;
        STATE.qopts.ws_val[wk] = 0;
        chipsChanged = true;
      }
    }
    if (chipsChanged) refreshChipsDom();
    const panel = document.getElementById("hud-mods-panel");
    if (panel && STATE.lastRes) {
      panel.outerHTML = buildModsPanelHtml(STATE.lastRes);
    }
    scheduleAutoQuery(true);
  }

  function toggleAutoQuery() {
    STATE.autoQuery = !STATE.autoQuery;
    const btn = document.getElementById("btn-auto-query");
    if (btn) {
      btn.classList.toggle("auto-on", STATE.autoQuery);
      btn.textContent = STATE.autoQuery ? "自动查:开" : "自动查:关";
    }
    showToast(STATE.autoQuery ? "已开启勾选自动重查" : "已切换为手动点「重查同款」");
  }

  function buildOutboundQueryPayload() {
    const q = STATE.qopts;
    const filters = [];
    for (const m of STATE.modsModel) {
      if (!m.checked || !m.stat_id) continue;
      const item = { stat_id: m.stat_id };
      if (m.min_val !== null && m.min_val !== undefined && m.min_val !== "") item.min = Number(m.min_val);
      if (m.max_val !== null && m.max_val !== undefined && m.max_val !== "") item.max = Number(m.max_val);
      filters.push(item);
    }
    const equipFilters = {};
    for (const [ek, on] of Object.entries(q.equip_on || {})) {
      if (on && Number(q.equip_val[ek] || 0) > 0) equipFilters[ek] = Number(q.equip_val[ek]);
    }
    const parsedCat = String(STATE.lastRes?.parsed?.trade2_category || "").toLowerCase();
    const qoptsOut = {
      same_base: Boolean(q.same_base),
      rarity_filter: q.rarity_filter ? String(q.rarity_filter) : "any",
      ilvl_min: q.ilvl_on ? Number(q.ilvl_min || 0) : 0,
      quality_min: q.quality_on ? Number(q.quality_min || 0) : 0,
      sockets_min: q.sockets_on ? Number(q.sockets_min || 0) : 0,
      corrupted: q.corrupted || "any",
      buyout_mode: q.buyout_mode || "available",
      currency_filter: q.currency_filter || "",
      equip_filters: equipFilters,
      collapse: true,
    };
    if (parsedCat === "map.tablet") {
      qoptsOut.tablet_uses_min = q.tablet_uses_on ? Math.max(1, Number(q.tablet_uses_min || 0)) : 0;
    }
    if (parsedCat === "map.waystone") {
      const wsFilters = {};
      for (const [wk, on] of Object.entries(q.ws_on || {})) {
        const wv = Math.round(Number((q.ws_val || {})[wk] || 0));
        if (on && wv > 0) wsFilters[wk] = wv;
      }
      qoptsOut.waystone_filters = wsFilters;
      qoptsOut.waystone_filters_explicit = true;
    }
    const dpsMin = equipFilters.dps || null;
    return { filters, dpsMin, qoptsOut };
  }

  async function requeryMods() {
    const res = STATE.lastRes;
    if (!res || !res.parsed) return;
    clearTimeout(STATE.debounceTimer);
    hideHovercard();

    const seq = ++STATE.querySeq;
    const { filters, dpsMin, qoptsOut } = buildOutboundQueryPayload();
    const parsedWithOpts = Object.assign({}, res.parsed, { _query_opts: qoptsOut });

    const slot = document.getElementById("hud-trade-slot");
    if (slot) slot.innerHTML = buildTradePanelHtml(res.market_quote, res.trade, res.parsed, true);
    const btn = document.getElementById("btn-hud-requery");
    const lbl = document.getElementById("btn-hud-requery-lbl");
    if (btn) btn.disabled = true;
    if (lbl) lbl.textContent = "查询中…";

    try {
      const resp = await apiCall("popup_query_mods", parsedWithOpts, filters, dpsMin);
      if (seq !== STATE.querySeq) return;
      if (resp && resp.trade) {
        STATE.lastRes.trade = resp.trade;
        if (resp.trade.portal_url) STATE.portalUrl = resp.trade.portal_url;
        if (slot) slot.innerHTML = buildTradePanelHtml(STATE.lastRes.market_quote, resp.trade, STATE.lastRes.parsed, false);
      }
    } finally {
      if (seq === STATE.querySeq) {
        if (btn) btn.disabled = false;
        if (lbl) lbl.textContent = "重查同款";
      }
    }
  }

  async function selectTier(idx) {
    const res = STATE.lastRes;
    const matrix = res && Array.isArray(res.tier_matrix) ? res.tier_matrix : [];
    const row = matrix[idx];
    if (!row) return;
    hideHovercard();
    syncModelWithBracket(STATE.modsModel, row);
    refreshChipsDom();
    if (res.trade) res.trade.active_tier_key = row.key;

    if (row.queried && row.trade) {
      STATE.lastRes.trade = Object.assign({}, row.trade, { active_tier_key: row.key });
      if (row.trade.portal_url) STATE.portalUrl = row.trade.portal_url;
      const panel = document.getElementById("hud-mods-panel");
      if (panel) panel.outerHTML = buildModsPanelHtml(STATE.lastRes);
      const slot = document.getElementById("hud-trade-slot");
      if (slot) slot.innerHTML = buildTradePanelHtml(STATE.lastRes.market_quote, STATE.lastRes.trade, STATE.lastRes.parsed, false);
      return;
    }

    const panel = document.getElementById("hud-mods-panel");
    if (panel) panel.outerHTML = buildModsPanelHtml(STATE.lastRes);
    const seq = ++STATE.querySeq;
    const slot = document.getElementById("hud-trade-slot");
    if (slot) slot.innerHTML = buildTradePanelHtml(res.market_quote, res.trade, res.parsed, true);

    const tierQopts = Object.assign({}, buildOutboundQueryPayload().qoptsOut, {
      equip_filters: row.equip_filters || {},
    });
    if (row.waystone_filters && typeof row.waystone_filters === "object") {
      tierQopts.waystone_filters = Object.assign({}, row.waystone_filters);
      tierQopts.waystone_filters_explicit = true;
    }
    if (typeof row.same_base === "boolean") {
      tierQopts.same_base = row.same_base;
    }
    const parsedWithOpts = Object.assign({}, res.parsed, {
      _query_opts: tierQopts,
    });
    const resp = await apiCall("popup_query_mods", parsedWithOpts, row.filters || [], row.dps_min ?? null);
    if (seq !== STATE.querySeq) return;
    if (resp && resp.trade) {
      row.queried = true;
      row.trade = resp.trade;
      row.listings = resp.trade.listings || [];
      row.total = resp.trade.total || 0;
      row.summary = resp.trade.summary || {};
      const sm = row.summary;
      const medD = Number(sm.fair_median_div || sm.median_div || 0);
      const medE = Number(sm.fair_median_ex || sm.median_ex || 0);
      row.status_text = row.listings.length ? (medD >= 0.2 ? `${medD.toFixed(2)}D` : `${Math.round(medE)}E`) : "0件";
      STATE.lastRes.trade = Object.assign({}, resp.trade, { active_tier_key: row.key });
      if (resp.trade.portal_url) STATE.portalUrl = resp.trade.portal_url;
      const panel2 = document.getElementById("hud-mods-panel");
      if (panel2) panel2.outerHTML = buildModsPanelHtml(STATE.lastRes);
      if (slot) slot.innerHTML = buildTradePanelHtml(STATE.lastRes.market_quote, STATE.lastRes.trade, STATE.lastRes.parsed, false);
    }
  }

  /* ==================== Top-Layer Listing Inspection Hovercard ==================== */
  function _hcTierCls(m) {
    const k = String(m.kind || "explicit");
    if (k === "implicit") return "hc-tb imp";
    if (k === "enchant" || k === "rune") return "hc-tb ench";
    if (k === "fractured") return "hc-tb frac";
    if (k === "desecrated") return "hc-tb desec";
    const r = Number(m.tier_rank || 99);
    if (r >= 1 && r <= 2) return "hc-tb hi";
    if (r >= 3 && r <= 4) return "hc-tb mid";
    return "hc-tb";
  }

  function _renderHcModRow(m, extraCls = "") {
    if (typeof m === "string") {
      const aff = window.PoE2Affinity && window.PoE2Affinity.findInText(m);
      const disp = aff && /^Grants\s+/i.test(m.trim()) ? `获得 ${aff.cn}` : m;
      const inline = aff ? window.PoE2Affinity.renderInlineBreakdownHtml(aff) : "";
      return `<div class="hc-mod-row ${extraCls}"><span class="hc-mod-text">${esc(disp)}</span></div>${inline}`;
    }
    const rawTxt = String(m.text || "");
    const aff = window.PoE2Affinity && window.PoE2Affinity.findInText(rawTxt);
    const dispTxt = aff && /^Grants\s+/i.test(rawTxt.trim()) ? `获得 ${aff.cn}` : rawTxt;
    const tb = m.tier_badge ? `<span class="${_hcTierCls(m)}">${esc(m.tier_badge)}</span>` : "";
    const rng = m.roll_range ? `<span class="hc-mod-rng">(${esc(m.roll_range)})</span>` : "";
    const inline = aff ? window.PoE2Affinity.renderInlineBreakdownHtml(aff) : "";
    return `<div class="hc-mod-row ${extraCls}">${tb}<span class="hc-mod-text">${esc(dispTxt)}</span>${rng}</div>${inline}`;
  }

  function showListingHover(ev, idx, toggleSticky = false) {
    const tr = STATE.lastRes?.trade;
    const l = tr && Array.isArray(tr.listings) ? tr.listings[idx] : null;
    const card = document.getElementById("listing-hovercard");
    if (!card || !l) return;

    const ic = l.item_card || null;
    const rarity = String((ic && ic.rarity) || l.rarity || "rare");
    const sections = [];

    if (ic && ic.groups) {
      const g = ic.groups;
      const topMods = [...(g.enchant || []), ...(g.rune || [])];
      if (topMods.length) {
        sections.push(`<div class="hc-sec">${topMods.map((m) => _renderHcModRow(m, m.kind === "rune" ? "rune" : "ench")).join("")}</div>`);
      }
      if ((g.implicit || []).length) {
        sections.push(`<div class="hc-sec">${g.implicit.map((m) => _renderHcModRow(m, "imp")).join("")}</div>`);
      }
      if ((g.fractured || []).length) {
        sections.push(`<div class="hc-sec"><div class="hc-sec-lbl">破裂锁定</div>${g.fractured.map((m) => _renderHcModRow(m, "frac")).join("")}</div>`);
      }
      if ((g.prefix || []).length) {
        sections.push(`<div class="hc-sec"><div class="hc-sec-lbl">前缀 (${g.prefix.length})</div>${g.prefix.map((m) => _renderHcModRow(m, "pre")).join("")}</div>`);
      }
      if ((g.suffix || []).length) {
        sections.push(`<div class="hc-sec"><div class="hc-sec-lbl">后缀 (${g.suffix.length})</div>${g.suffix.map((m) => _renderHcModRow(m, "suf")).join("")}</div>`);
      }
      if ((g.other || []).length) {
        sections.push(`<div class="hc-sec">${g.other.map((m) => _renderHcModRow(m, "")).join("")}</div>`);
      }
      const tailMods = [...(g.desecrated || []), ...(g.crafted || [])];
      if (tailMods.length) {
        sections.push(`<div class="hc-sec">${tailMods.map((m) => _renderHcModRow(m, m.kind === "desecrated" ? "desec" : "imp")).join("")}</div>`);
      }
    } else {
      const im = l.item_mods || {};
      const legacy = [];
      for (const s of (im.enchant || [])) legacy.push(_renderHcModRow(s, "ench"));
      for (const s of (im.rune || [])) legacy.push(_renderHcModRow(s, "rune"));
      for (const s of (im.implicit || [])) legacy.push(_renderHcModRow(s, "imp"));
      for (const s of (im.fractured || [])) legacy.push(_renderHcModRow(s, "frac"));
      for (const s of (im.explicit || [])) legacy.push(_renderHcModRow(s, ""));
      for (const s of (im.desecrated || [])) legacy.push(_renderHcModRow(s, "desec"));
      if (legacy.length) sections.push(`<div class="hc-sec">${legacy.join("")}</div>`);
    }

    const propPills = [];
    if (ic && Array.isArray(ic.props_summary)) {
      for (const ps of ic.props_summary) {
        propPills.push(`<span class="hc-prop-pill"><span class="hc-pk">${esc(ps.k)}</span><strong>${esc(ps.v)}</strong></span>`);
      }
    }
    if (ic && Array.isArray(ic.prop_extras)) {
      for (const pe of ic.prop_extras) {
        propPills.push(`<span class="hc-prop-pill">${esc(pe)}</span>`);
      }
    }

    const metaBits = [];
    if (l.ilvl) metaBits.push(`物等 ${l.ilvl}`);
    if (l.sockets > 0) metaBits.push(`${l.sockets} 孔`);
    if (l.quality > 0) metaBits.push(`<span class="hc-qual">品质 +${l.quality}%</span>`);
    if (ic && ic.affix_summary) metaBits.push(`<span class="hc-affix-tag">${esc(ic.affix_summary)}</span>`);
    if (l.corrupted) metaBits.push(`<span style="color:var(--crimson);font-weight:700">已腐化</span>`);
    if (l.age_text) metaBits.push(`上架 ${esc(l.age_text)}`);

    card.className = `listing-hovercard hc-r-${rarity}`;
    card.innerHTML = `
      <div class="hc-head">
        <div class="hc-title-wrap">
          <div class="hc-name hc-n-${rarity}">${esc(l.item_name || l.item_base || "在售商品")}</div>
          ${l.item_base && l.item_base !== l.item_name ? `<div class="hc-base">${esc(l.item_base)}</div>` : ""}
        </div>
        <div class="hc-price">${esc(l.amount)} ${esc(l.currency_short || l.currency)}<span class="hc-price-sub">${l.exalted_eq}E</span></div>
      </div>
      ${propPills.length ? `<div class="hc-props">${propPills.join("")}</div>` : ""}
      <div class="hc-meta">${metaBits.map((b) => `<span>${b}</span>`).join('<span class="hc-dot">·</span>')}</div>
      <div class="hc-mods">${sections.length ? sections.join("") : `<div style="color:var(--dim);padding:4px 0">无额外词缀信息</div>`}</div>`;

    card.hidden = false;
    try {
      if (typeof card.showPopover === "function" && !card.matches(":popover-open")) card.showPopover();
    } catch {}

    // 智能定位在鼠标/行上方或下方，严防溢出窗口边界
    const rect = ev.currentTarget?.getBoundingClientRect?.() || { top: 200, bottom: 230, left: 20 };
    const cw = card.offsetWidth || 368;
    const ch = card.offsetHeight || 220;
    const left = Math.max(10, Math.min(window.innerWidth - cw - 10, Math.round((window.innerWidth - cw) / 2)));
    let top = rect.top - ch - 8;
    if (top < 36) top = Math.min(window.innerHeight - ch - 42, rect.bottom + 6);
    card.style.left = `${left}px`;
    card.style.top = `${Math.max(36, top)}px`;
  }

  function hideHovercard() {
    const card = document.getElementById("listing-hovercard");
    if (!card) return;
    try {
      if (typeof card.hidePopover === "function" && card.matches(":popover-open")) card.hidePopover();
    } catch {}
    card.hidden = true;
  }

  /* ==================== Window, Actions, AI & Market Handoff ==================== */
  function togglePin() {
    STATE.pinned = !STATE.pinned;
    const btn = document.getElementById("btn-hud-pin");
    if (btn) {
      btn.classList.toggle("pinned", STATE.pinned);
      btn.setAttribute("aria-pressed", STATE.pinned ? "true" : "false");
    }
    showToast(STATE.pinned ? "已钉住浮窗（点游戏不关闭）" : "已取消钉住（点游戏自动隐藏）");
  }

  function close(refocusGame = true) {
    hideHovercard();
    apiCall("hide_popup", Boolean(refocusGame));
  }

  function expandToMain() { apiCall("expand_popup_to_main", "price"); }
  function openSettings() { apiCall("expand_popup_to_main", "settings"); }
  function openPortal() { if (STATE.portalUrl) apiCall("open_url", STATE.portalUrl); }

  async function switchAltD() {
    const boot = await apiCall("get_boot_state");
    const cur = Object.assign({}, (boot && boot.config && boot.config.hotkeys) || {});
    cur.price_check = "Alt+D";
    cur.compare_gear = "Alt+W";
    const res = await apiCall("update_hotkeys", cur);
    if (res && res.ok) showToast("已切换为 Alt+D 查价，立刻生效");
  }

  async function toggleRealm() {
    const cur = STATE.lastRes?.realm || "global";
    const next = cur === "cn" ? "global" : "cn";
    await apiCall("update_config", { realm: next });
    const tag = document.getElementById("hud-realm-tag");
    if (tag) {
      tag.textContent = next === "cn" ? "国服 CN" : "国际服 EN";
      tag.className = next === "cn" ? "hud-tag cn" : "hud-tag";
    }
    showToast(next === "cn" ? "切换至腾讯国服，重查中…" : "切换至国际服，重查中…");
    const raw = STATE.lastRes?.parsed?.raw_text;
    if (raw) {
      const mode = STATE.lastRes?.trigger_mode || "price";
      onPopupLoading({ mode, auto_hide: STATE.autoHide });
      const res = await apiCall("price_check_text", raw, true);
      if (res) {
        res.trigger_mode = mode;
        res._auto_hide = STATE.autoHide;
        onPopupResult(res);
      }
    }
  }

  async function checkClipboardNow() {
    onPopupLoading({ mode: "price", auto_hide: STATE.autoHide });
    const res = await apiCall("price_check_clipboard");
    if (res) onPopupResult(res);
  }

  function relaunchAdmin() { apiCall("relaunch_as_admin"); }

  async function travelBuy(idx) {
    const tr = STATE.lastRes && STATE.lastRes.trade;
    const item = tr && Array.isArray(tr.listings) ? tr.listings[idx] : null;
    if (!item) return;
    const realm = STATE.lastRes?.realm || "global";
    const resp = await apiCall(
      "travel_to_hideout",
      realm,
      item.hideout_token || "",
      item.whisper_token || "",
      item.whisper || "",
      STATE.portalUrl || tr.portal_url || "",
    );
    if (resp && resp.ok) showToast(resp.message || "已触发传送购买");
    else if (resp) {
      showToast(resp.error || "传送失败");
      if (resp.needs_portal && resp.portal_url) apiCall("open_url", resp.portal_url);
    }
  }

  async function copySellNote(note) {
    if (!note) return;
    await apiCall("copy_text", note);
    showToast(`已复制定价：${note}`);
  }

  function fmtMiniMd(s) {
    return esc(s || "")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br/>");
  }

  async function askQuickCraft() {
    const res = STATE.lastRes;
    const raw = res?.parsed?.raw_text || res?.raw_text || res?.ocr_meta?.reconstructed_text || "";
    const slot = document.getElementById("hud-ai-craft-slot");
    const btn = document.getElementById("btn-hud-ai-craft");
    if (!slot || !raw) {
      showToast("当前物品不支持做装分析");
      return;
    }
    if (!STATE.pinned) togglePin();
    if (btn) btn.disabled = true;
    slot.innerHTML = `<div class="ai-craft-box"><div class="ai-craft-hdr"><span>AI 做装与止损建议</span><span>分析中…</span></div><div style="color:var(--dim)">正在结合 1.0 词缀池与实时行情测算最优工艺步骤…</div></div>`;
    try {
      const tr = res?.trade || {};
      const sm = tr.summary || {};
      const mktSummary = sm.fair_median_div ? `同款中位价约 ${sm.fair_median_div}D (${sm.fair_median_ex}E)，共 ${tr.total || 0} 件在售` : "";
      const resp = await apiCall("ask_quick_craft", raw, mktSummary, "");
      if (resp && resp.ok) {
        const tipHtml = resp.upgrade_tip
          ? `<div class="ai-craft-tip"><span>${esc(resp.upgrade_tip)}</span><button type="button" class="hud-btn hud-btn-gold" style="height:22px;padding:0 7px;font-size:10.5px" onclick="PoE2PopupHUD.openRegister()">15秒注册</button></div>`
          : (resp.conversation_id ? `<div class="ai-craft-tip" style="color:#86efac;border-color:rgba(74,222,128,.35);background:rgba(74,222,128,.08)"><span>已自动存入网页端历史对话</span></div>` : "");
        slot.innerHTML = `
          <div class="ai-craft-box">
            <div class="ai-craft-hdr">
              <span>AI 做装与止损建议</span>
              <span class="mono" style="font-size:10px;color:var(--dim)">${esc(resp.model || "1.0")}</span>
            </div>
            <div>${fmtMiniMd(resp.answer || "")}</div>
            ${tipHtml}
          </div>`;
      } else {
        slot.innerHTML = `
          <div class="ai-craft-box" style="border-color:rgba(248,113,113,.45)">
            <div class="ai-craft-hdr"><span>AI 做装诊断提示</span></div>
            <div>${esc(resp?.error || "暂时无法连接流放实验室 AI 服务")}</div>
          </div>`;
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function openRegister() { apiCall("open_account_register"); }

  async function openInChineseMarket() {
    const res = STATE.lastRes;
    if (!res || !res.parsed) {
      apiCall("open_market_overlay", {});
      return;
    }
    const { filters, dpsMin } = buildOutboundQueryPayload();
    const p = res.parsed;
    const rarFallbackMap = { "普通": "normal", "魔法": "magic", "稀有": "rare", "传奇": "unique" };
    const prefill = {
      name: (p.rarity === "传奇" && (!STATE.qopts.rarity_filter || STATE.qopts.rarity_filter === "unique")) ? (p.name || "") : "",
      type: p.base_type || p.name || "",
      category: p.trade2_category || "",
      rarity: STATE.qopts.rarity_filter || rarFallbackMap[p.rarity] || "",
      dps_min: dpsMin || "",
      stats: filters,
      auto_search: true,
    };
    await apiCall("open_market_overlay", prefill);
    close(false);
  }

  // Esc 关闭回游戏；Ctrl+Enter 立即重查
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (STATE.quickEditOpen) {
        e.preventDefault();
        cancelQuickCustomPrice();
        return;
      }
      const dropModal = document.getElementById("poe2-drop-atlas-modal");
      if (dropModal && !dropModal.hidden) {
        e.preventDefault();
        window.PoE2DropAtlas && window.PoE2DropAtlas.closeModal();
        return;
      }
      e.preventDefault();
      close(true);
    } else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      requeryMods();
    }
  });

  window.addEventListener("blur", () => {
    hideHovercard();
    if (STATE.pinned || !STATE.autoHide || STATE.quickEditOpen) return;
    if (Date.now() - STATE.shownAt < 650) return;
    close(false);
  });

  document.getElementById("hud-body")?.addEventListener("scroll", hideHovercard, { passive: true });

  document.addEventListener("toggle", (ev) => {
    const el = ev.target;
    if (el && el.id === "hud-av-details") {
      STATE.affixValOpen = Boolean(el.open);
    }
  }, { capture: true });

  async function bootPopup() {
    const init = await apiCall("get_popup_state");
    if (init) {
      if (typeof init.auto_hide === "boolean") STATE.autoHide = init.auto_hide;
      if (init.result) onPopupResult(init.result);
      else if (init.loading) onPopupLoading(init.loading);
    }
  }

  async function switchCloudRelayAndRetry() {
    showToast("正在切换为云端加速中转并重查…");
    await apiCall("update_config", { trade_net_mode: "cloud", trade_cloud_fallback: true });
    await requeryMods();
  }

  window.PoE2PopupHUD = {
    onPopupLoading,
    onPopupResult,
    requeryMods,
    switchCloudRelayAndRetry,
    togglePin,
    close,
    expandToMain,
    openSettings,
    openPortal,
    switchAltD,
    toggleRealm,
    checkClipboardNow,
    relaunchAdmin,
    selectTier,
    travelBuy,
    copySellNote,
    askQuickCraft,
    openRegister,
    openInChineseMarket,
    // EE2 interactive filter controls
    toggleChip,
    setChipNum,
    setRarityFilter,
    quickToggleQuality20,
    focusQualityInput,
    toggleWsChip,
    setWsNum,
    toggleEquipChip,
    setEquipNum,
    cycleCorrupted,
    toggleBuyoutMode,
    cycleCurrency,
    wheelNum,
    onModRowClick,
    toggleMod,
    setModBound,
    wheelModBound,
    applyRollRatio,
    toggleAutoQuery,
    showListingHover,
    hideHovercard,
    openQuickCustomPrice,
    cancelQuickCustomPrice,
    onQuickEditKeydown,
    saveQuickCustomPrice,
  };

  bootPopup();
})();
