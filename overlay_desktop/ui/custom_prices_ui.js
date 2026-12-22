/* ==========================================================================
   流放实验室 · 桌面端自定义物价工坊 (window.PoE2CustomPrices)
   支持国服 CN / 国际服 Global 双槽位 · 5 大极速录入模式 · 全量 1,194+ 物品零限制覆盖
   严格兼容 v2.10.3 底座 EXE：仅调用已有 pywebview.api 方法 + 直连 /api/market/prices
   ========================================================================== */

(function () {
  "use strict";

  const LS_KEY = "poe2lab_custom_prices_v1";
  const PAGE_SIZE = 60;

  const ALL_23_CATEGORIES = [
    "通货",
    "熔炉/血契印记",
    "预兆/仪式",
    "精华",
    "亵渎骨头",
    "灵魂核心",
    "符文",
    "液化情感",
    "裂隙催化剂",
    "门票/碎片",
    "未雕刻宝石",
    "血脉辅助",
    "先祖探险",
    "雕像",
    "维金/符文合金",
    "先驱碑牌",
    "传奇武器",
    "传奇护甲",
    "传奇饰品",
    "传奇珠宝",
    "传奇药剂",
    "传奇碑牌",
    "传奇护符",
  ];

  const CORE_12_CATEGORIES = [
    "通货",
    "预兆/仪式",
    "熔炉/血契印记",
    "先驱碑牌",
    "传奇护甲",
    "传奇武器",
    "传奇饰品",
    "未雕刻宝石",
    "精华",
    "符文",
    "血脉辅助",
    "门票/碎片",
  ];

  // 高频必改 Top 25 + T14–T16 引路石（严格对齐 poe.ninja & PoE2 1.0 官方名称）
  const TOP_FAST_ITEMS = [
    { key: "Divine Orb", name_en: "Divine Orb", name_cn: "神圣石", category: "通货", def_unit: "E", hint: "核心锚定汇率" },
    { key: "Chaos Orb", name_en: "Chaos Orb", name_cn: "混沌石", category: "通货", def_unit: "E" },
    { key: "Exalted Orb", name_en: "Exalted Orb", name_cn: "崇高石", category: "通货", def_unit: "E" },
    { key: "Orb of Annulment", name_en: "Orb of Annulment", name_cn: "剥离石", category: "通货", def_unit: "E" },
    { key: "Perfect Exalted Orb", name_en: "Perfect Exalted Orb", name_cn: "完美崇高石", category: "通货", def_unit: "D" },
    { key: "Perfect Chaos Orb", name_en: "Perfect Chaos Orb", name_cn: "完美混沌石", category: "通货", def_unit: "D" },
    { key: "Greater Chaos Orb", name_en: "Greater Chaos Orb", name_cn: "高级混沌石", category: "通货", def_unit: "E" },
    { key: "Greater Exalted Orb", name_en: "Greater Exalted Orb", name_cn: "高级崇高石", category: "通货", def_unit: "E" },
    { key: "Perfect Jeweller's Orb", name_en: "Perfect Jeweller's Orb", name_cn: "完美工匠石(技能孔)", category: "通货", def_unit: "D" },
    { key: "Fracturing Orb", name_en: "Fracturing Orb", name_cn: "破裂宝珠", category: "通货", def_unit: "D" },
    { key: "Vaal Orb", name_en: "Vaal Orb", name_cn: "瓦尔宝珠", category: "通货", def_unit: "E" },
    { key: "Orb of Alchemy", name_en: "Orb of Alchemy", name_cn: "点金石", category: "通货", def_unit: "E" },
    { key: "Orb of Chance", name_en: "Orb of Chance", name_cn: "机会石", category: "通货", def_unit: "E" },
    { key: "Mirror of Kalandra", name_en: "Mirror of Kalandra", name_cn: "卡兰德的魔镜", category: "通货", def_unit: "D" },
    { key: "Hinekora's Lock", name_en: "Hinekora's Lock", name_cn: "希内库拉的发丝", category: "通货", def_unit: "D" },
    { key: "Omen of Whittling", name_en: "Omen of Whittling", name_cn: "消减预兆", category: "预兆/仪式", def_unit: "D" },
    { key: "Omen of Light", name_en: "Omen of Light", name_cn: "光明预兆", category: "预兆/仪式", def_unit: "D" },
    { key: "Omen of Sinistral Erasure", name_en: "Omen of Sinistral Erasure", name_cn: "左旋消抹预兆", category: "预兆/仪式", def_unit: "D" },
    { key: "Omen of Dextral Erasure", name_en: "Omen of Dextral Erasure", name_cn: "右旋消抹预兆", category: "预兆/仪式", def_unit: "D" },
    { key: "Omen of Dextral Annulment", name_en: "Omen of Dextral Annulment", name_cn: "右旋剥离预兆", category: "预兆/仪式", def_unit: "D" },
    { key: "Omen of Abyssal Echoes", name_en: "Omen of Abyssal Echoes", name_cn: "深渊回响预兆", category: "预兆/仪式", def_unit: "D" },
    { key: "Ancient Jawbone", name_en: "Ancient Jawbone", name_cn: "远古颚骨", category: "亵渎骨头", def_unit: "D" },
    { key: "Uncut Skill Gem (Level 20)", name_en: "Uncut Skill Gem (Level 20)", name_cn: "未切割的技能宝石（等级 20）", category: "未雕刻宝石", def_unit: "D" },
    { key: "Uncut Spirit Gem (Level 20)", name_en: "Uncut Spirit Gem (Level 20)", name_cn: "未切割的精魂宝石（等级 20）", category: "未雕刻宝石", def_unit: "D" },
    { key: "Auric Gold", name_en: "Auric Gold", name_cn: "纯黄之金", category: "熔炉/血契印记", def_unit: "D" },
    // T14–T16 引路石快捷项
    { key: "Waystone (Tier 14)", name_en: "Waystone (Tier 14)", name_cn: "引路石 (14 阶)", category: "引路石", def_unit: "E", is_waystone: true, fallback_ex: 1.5 },
    { key: "Waystone (Tier 15)", name_en: "Waystone (Tier 15)", name_cn: "引路石 (15 阶)", category: "引路石", def_unit: "E", is_waystone: true, fallback_ex: 4.0 },
    { key: "Waystone (Tier 16)", name_en: "Waystone (Tier 16)", name_cn: "引路石 (16 阶)", category: "引路石", def_unit: "E", is_waystone: true, fallback_ex: 18.0 },
  ];

  // 社区常用黑话与简称检索词典
  const SEARCH_ALIASES = {
    "猎首": ["headhunter", "猎首"],
    "不朽": ["ingenuity", "rite of passage", "不朽", "独创"],
    "神圣": ["divine orb", "神圣石"],
    "神圣石": ["divine orb", "神圣石"],
    "崇高": ["exalted orb", "崇高石"],
    "混沌": ["chaos orb", "混沌石"],
    "魔镜": ["mirror of kalandra", "卡兰德的魔镜"],
    "镜子": ["mirror of kalandra", "卡兰德的魔镜"],
    "发丝": ["hinekora", "希内库拉的发丝"],
    "锁": ["hinekora", "希内库拉的发丝"],
    "消减": ["omen of whittling", "消减预兆"],
    "光明": ["omen of light", "光明预兆"],
    "工匠": ["jeweller", "工匠石"],
    "完美孔": ["perfect jeweller", "完美工匠石"],
    "剥离": ["orb of annulment", "剥离石"],
    "破裂": ["fracturing orb", "破裂宝珠"],
    "瓦尔": ["vaal orb", "瓦尔宝珠"],
    "点金": ["orb of alchemy", "点金石"],
    "机会": ["orb of chance", "机会石"],
    "20级": ["level 20", "等级 20", "20"],
    "19级": ["level 19", "等级 19"],
    "技能宝石": ["uncut skill gem", "未切割的技能宝石"],
    "精魂宝石": ["uncut spirit gem", "未切割的精魂宝石"],
    "裂隙": ["breach", "裂隙"],
    "仪式": ["ritual", "仪式", "omen", "预兆"],
    "迷雾": ["delirium", "惊悸", "液化"],
    "探险": ["expedition", "先祖探险", "日志", "溶剂"],
    "碑牌": ["tablet", "碑牌", "石板"],
    "石板": ["tablet", "碑牌", "石板"],
    "引路石": ["waystone", "引路石"],
    "t14": ["waystone (tier 14)", "14 阶"],
    "t15": ["waystone (tier 15)", "15 阶"],
    "t16": ["waystone (tier 16)", "16 阶"],
    "星芒": ["astramentis", "星芒"],
    "血契": ["forgemark", "血契", "熔炉", "印记"],
    "纯金": ["auric gold", "纯黄之金"],
    "血铁": ["sanguine iron", "血色之铁"],
    "颚骨": ["jawbone", "颚骨"],
    "血脉": ["血脉辅助"],
  };

  let HOST = null;
  let MOUNTED = false;
  let ACTIVE_SLOT = "cn"; // "cn" | "global"
  let FULL_CATALOG = [];
  let FULL_CATALOG_LOADED = false;
  let FULL_CATALOG_LOADING = false;
  let CATALOG_BY_KEY = new Map();
  let SEARCH_QUERY = "";
  let SEARCH_CAT = "";
  let ONLY_CUSTOM = false;
  let VISIBLE_LIMIT = PAGE_SIZE;
  let CAT_MULTS_OPEN = false;
  let SAVE_TIMER = null;
  let BULK_AUTO_CREATE = true;
  let BULK_RAW_TEXT = "";
  let DATA = makeDefaultRoot();

  function makeDefaultSlot(enabled) {
    return {
      enabled: Boolean(enabled),
      de_rate: 0,
      dc_rate: 0,
      global_mult: 1.0,
      category_mults: {},
      items: {},
      updated_at: 0,
    };
  }

  function makeDefaultRoot() {
    return {
      cn: makeDefaultSlot(true),
      global: makeDefaultSlot(false),
    };
  }

  function esc(s) {
    if (HOST && typeof HOST.esc === "function") return HOST.esc(s);
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function toast(msg) {
    if (HOST && typeof HOST.toast === "function") HOST.toast(msg);
  }

  function getHostState() {
    return (HOST && typeof HOST.getState === "function" ? HOST.getState() : null) || { config: {}, market: {} };
  }

  function normKey(s) {
    return String(s || "")
      .trim()
      .toLowerCase()
      .replace(/[’'`]/g, "'")
      .replace(/（/g, "(")
      .replace(/）/g, ")")
      .replace(/\s+/g, " ");
  }

  function compactKey(s) {
    return normKey(s).replace(/[\s\-_()（）[\]【】:：,，.·]/g, "");
  }

  function sanitizeUnit(u) {
    const s = String(u || "E").trim().toUpperCase();
    if (s === "D" || s === "DIV" || s === "DIVINE" || s === "神" || s === "神圣") return "D";
    if (s === "C" || s === "CHAOS" || s === "混" || s === "混沌") return "C";
    return "E";
  }

  function sanitizeSlot(raw, defaultEnabled) {
    const out = makeDefaultSlot(defaultEnabled);
    if (!raw || typeof raw !== "object") return out;
    if (typeof raw.enabled === "boolean") out.enabled = raw.enabled;
    const de = Number(raw.de_rate);
    out.de_rate = Number.isFinite(de) && de > 0 ? Math.round(de * 100) / 100 : 0;
    const dc = Number(raw.dc_rate);
    out.dc_rate = Number.isFinite(dc) && dc > 0 ? Math.round(dc * 100) / 100 : 0;
    const gm = Number(raw.global_mult);
    out.global_mult = Number.isFinite(gm) && gm >= 0.05 && gm <= 20 ? Math.round(gm * 100) / 100 : 1.0;

    if (raw.category_mults && typeof raw.category_mults === "object") {
      Object.entries(raw.category_mults).forEach(([cat, mv]) => {
        const n = Number(mv);
        if (cat && Number.isFinite(n) && n >= 0.05 && n <= 20 && Math.abs(n - 1.0) >= 0.005) {
          out.category_mults[String(cat)] = Math.round(n * 100) / 100;
        }
      });
    }

    if (raw.items && typeof raw.items === "object") {
      Object.entries(raw.items).forEach(([k, rec]) => {
        const cleanKey = String(k || "").trim();
        if (!cleanKey || !rec || typeof rec !== "object") return;
        const val = Number(rec.value);
        if (!Number.isFinite(val) || val < 0) return;
        out.items[cleanKey] = {
          value: Math.round(val * 1000) / 1000,
          unit: sanitizeUnit(rec.unit),
          name_cn: String(rec.name_cn || cleanKey).trim(),
          name_en: String(rec.name_en || cleanKey).trim(),
          category: String(rec.category || "").trim(),
          custom: Boolean(rec.custom),
          updated_at: Number(rec.updated_at || 0) || 0,
        };
      });
    }
    out.updated_at = Number(raw.updated_at || 0) || 0;
    return out;
  }

  function sanitizeRoot(raw) {
    if (!raw || typeof raw !== "object") return makeDefaultRoot();
    // 兼容直接传入单槽位结构（例如社区分享导入 payload）
    if (!raw.cn && !raw.global && (raw.items || raw.de_rate !== undefined)) {
      return {
        cn: sanitizeSlot(raw, true),
        global: makeDefaultSlot(false),
      };
    }
    return {
      cn: sanitizeSlot(raw.cn, true),
      global: sanitizeSlot(raw.global, false),
    };
  }

  function loadFromLocalStorage() {
    try {
      const txt = localStorage.getItem(LS_KEY);
      if (!txt) return null;
      return sanitizeRoot(JSON.parse(txt));
    } catch {
      return null;
    }
  }

  function saveToLocalStorage(root) {
    try {
      localStorage.setItem(LS_KEY, JSON.stringify(root));
    } catch {}
  }

  function slotMaxUpdatedAt(root) {
    if (!root) return 0;
    return Math.max(Number(root.cn?.updated_at || 0), Number(root.global?.updated_at || 0));
  }

  function slotItemTotal(root) {
    if (!root) return 0;
    return Object.keys(root.cn?.items || {}).length + Object.keys(root.global?.items || {}).length;
  }

  function hydrateFromHost() {
    const st = getHostState();
    const cfgRaw = st?.config?.price_patch_options?.custom_prices || null;
    const cfgNorm = cfgRaw ? sanitizeRoot(cfgRaw) : null;
    const lsNorm = loadFromLocalStorage();

    if (cfgNorm && lsNorm) {
      const cfgTs = slotMaxUpdatedAt(cfgNorm);
      const lsTs = slotMaxUpdatedAt(lsNorm);
      if (lsTs > cfgTs || (lsTs === cfgTs && slotItemTotal(lsNorm) > slotItemTotal(cfgNorm))) {
        DATA = lsNorm;
      } else {
        DATA = cfgNorm;
      }
    } else if (cfgNorm) {
      DATA = cfgNorm;
    } else if (lsNorm) {
      DATA = lsNorm;
    } else {
      DATA = makeDefaultRoot();
    }

    // 若旧设置存在 cn_de_rate / cn_mult 且 cn.de_rate 尚未手动配置，不强行覆盖，保持 0 = 自动跟随
    saveToLocalStorage(DATA);
    if (st?.config) {
      st.config.price_patch_options = Object.assign({}, st.config.price_patch_options || {}, {
        custom_prices: cloneData(),
      });
    }
    updateSubtabBadge();
  }

  function cloneData() {
    return JSON.parse(JSON.stringify(DATA));
  }

  function persistNow(immediate = false) {
    const nowSec = Math.floor(Date.now() / 1000);
    if (DATA[ACTIVE_SLOT]) DATA[ACTIVE_SLOT].updated_at = nowSec;
    const snap = cloneData();
    saveToLocalStorage(snap);

    const st = getHostState();
    if (st?.config) {
      st.config.price_patch_options = Object.assign({}, st.config.price_patch_options || {}, {
        custom_prices: snap,
      });
    }

    updateSubtabBadge();
    if (HOST && typeof HOST.onCustomPricesChanged === "function") {
      HOST.onCustomPricesChanged(snap);
    }

    const doSave = async () => {
      if (!HOST || typeof HOST.apiCall !== "function") return;
      try {
        await HOST.apiCall("save_price_patch_options", { custom_prices: snap });
      } catch (e) {
        console.warn("[PoE2CustomPrices] save_price_patch_options failed:", e);
      }
    };

    clearTimeout(SAVE_TIMER);
    if (immediate) {
      doSave();
    } else {
      SAVE_TIMER = setTimeout(doSave, 260);
    }
  }

  function getIntlRates() {
    const rt = getHostState()?.market?.rates || {};
    const d2e = Number(rt.divine_to_exalted || 270);
    const d2c = Number(rt.divine_to_chaos || 20);
    return {
      d2e: Number.isFinite(d2e) && d2e > 1 ? d2e : 270,
      d2c: Number.isFinite(d2c) && d2c > 0.5 ? d2c : 20,
    };
  }

  function getCnLiveRates() {
    const cnLive = getHostState()?.market?.cn_live || {};
    const cnt = Number(cnLive.item_count || 0);
    const rt = cnLive.rates || {};
    const d2e = Number(rt.divine_to_exalted || 0);
    const d2c = Number(rt.divine_to_chaos || 0);
    const active = Boolean((cnLive.full || (cnLive.available && cnt >= 50)) && d2e > 10);
    return { active, d2e, d2c, itemCount: cnt, updatedAt: cnLive.updated_at || "" };
  }

  function getEffectiveRates(slotKey) {
    const key = slotKey === "global" ? "global" : "cn";
    const slot = DATA[key] || makeDefaultSlot(false);
    const intl = getIntlRates();
    const cnLive = key === "cn" ? getCnLiveRates() : { active: false, d2e: 0, d2c: 0 };
    const baseDe = cnLive.active ? cnLive.d2e : intl.d2e;
    const baseDc = (cnLive.active && cnLive.d2c > 0.5) ? cnLive.d2c : intl.d2c;
    if (!slot.enabled) {
      return { d2e: baseDe, d2c: baseDc, isCustomDe: false, isCustomDc: false, isCnLive: cnLive.active };
    }
    let d2e = baseDe;
    let isCustomDe = false;
    if (slot.de_rate > 0) {
      d2e = slot.de_rate;
      isCustomDe = true;
    } else {
      const divEntry = findEntryInSlot(slot, "Divine Orb", "神圣石");
      if (divEntry && divEntry.unit === "E" && divEntry.value >= 10) {
        d2e = divEntry.value;
        isCustomDe = true;
      }
    }

    let d2c = baseDc;
    let isCustomDc = false;
    if (slot.dc_rate > 0) {
      d2c = slot.dc_rate;
      isCustomDc = true;
    } else {
      const divEntry = findEntryInSlot(slot, "Divine Orb", "神圣石");
      if (divEntry && divEntry.unit === "C" && divEntry.value >= 1) {
        d2c = divEntry.value;
        isCustomDc = true;
      }
    }
    return { d2e, d2c, isCustomDe, isCustomDc, isCnLive: cnLive.active && !isCustomDe };
  }

  function findEntryKeyInSlot(slot, nameEn, nameCn) {
    if (!slot || !slot.items) return "";
    if (nameEn && slot.items[nameEn]) return nameEn;
    if (nameCn && slot.items[nameCn]) return nameCn;
    const nEn = normKey(nameEn);
    const nCn = normKey(nameCn);
    for (const [k, v] of Object.entries(slot.items)) {
      if (nEn && (normKey(k) === nEn || normKey(v.name_en) === nEn)) return k;
      if (nCn && (normKey(k) === nCn || normKey(v.name_cn) === nCn)) return k;
    }
    return "";
  }

  function findEntryInSlot(slot, nameEn, nameCn) {
    const k = findEntryKeyInSlot(slot, nameEn, nameCn);
    return k ? slot.items[k] : null;
  }

  function convertToDCE(value, unit, rates, isDivineOrb = false) {
    const v = Number(value || 0);
    const u = sanitizeUnit(unit);
    const d2e = rates.d2e || 270;
    const d2c = rates.d2c || 20;
    if (v <= 0) return { divine: 0, chaos: 0, exalted: 0 };
    if (isDivineOrb) {
      if (u === "E") return { divine: 1, exalted: v, chaos: d2c };
      if (u === "C") return { divine: 1, chaos: v, exalted: d2e };
      return { divine: v, exalted: v * d2e, chaos: v * d2c };
    }
    if (u === "D") {
      return { divine: v, exalted: v * d2e, chaos: v * d2c };
    }
    if (u === "C") {
      const d = v / d2c;
      return { divine: d, chaos: v, exalted: d * d2e };
    }
    // E
    const d = v / d2e;
    return { divine: d, exalted: v, chaos: d * d2c };
  }

  function formatCompactPrice(dce, preferredUnit) {
    if (!dce || (dce.exalted <= 0 && dce.divine <= 0)) return "0（隐藏）";
    const u = preferredUnit ? sanitizeUnit(preferredUnit) : (dce.divine >= 0.95 ? "D" : "E");
    if (u === "D") return `${fmtNum(dce.divine)}D`;
    if (u === "C") return `${fmtNum(dce.chaos)}C`;
    return `${fmtNum(dce.exalted)}E`;
  }

  function fmtNum(n) {
    const v = Number(n || 0);
    if (!Number.isFinite(v)) return "0";
    if (v === 0) return "0";
    if (v >= 100) return String(Math.round(v));
    if (v >= 10) return String(Math.round(v * 10) / 10);
    return String(Math.round(v * 100) / 100);
  }

  function parseSmartPrice(rawStr, fallbackUnit = "E") {
    const raw = String(rawStr ?? "").trim();
    if (!raw) return { clear: true };
    if (raw === "0" || /^0+(\.0+)?\s*[dce神混崇]?$/i.test(raw) || raw === "隐藏" || raw === "屏蔽") {
      return { value: 0, unit: "E", isHide: true };
    }
    const m = raw.match(/^([0-9]+(?:\.[0-9]+)?)\s*(d|div|divine|神圣石|神圣|神|c|chaos|混沌石|混沌|混|e|ex|exa|exalted|崇高石|崇高|崇)?$/i);
    if (!m) return null;
    const val = Number(m[1]);
    if (!Number.isFinite(val) || val < 0) return null;
    const uTok = m[2] ? m[2].trim().toLowerCase() : "";
    let unit = sanitizeUnit(fallbackUnit);
    if (uTok) {
      if (uTok.startsWith("d") || uTok.startsWith("神")) unit = "D";
      else if (uTok.startsWith("c") || uTok.startsWith("混")) unit = "C";
      else if (uTok.startsWith("e") || uTok.startsWith("崇")) unit = "E";
    }
    return { value: Math.round(val * 1000) / 1000, unit, isHide: val === 0 };
  }

  function resolveItemPrice(item, realmOverride) {
    const realm = realmOverride || getHostState()?.config?.realm || "global";
    const slotKey = realm === "cn" ? "cn" : "global";
    const slot = DATA[slotKey] || makeDefaultSlot(false);
    const intl = getIntlRates();
    const rates = getEffectiveRates(slotKey);

    const nameEn = typeof item === "string" ? item : String(item?.name_en || item?.key || "");
    const nameCn = typeof item === "string" ? item : String(item?.name_cn || "");
    const cat = typeof item === "object" && item ? String(item.category || "") : "";
    const isDivOrb = normKey(nameEn) === "divine orb" || nameCn === "神圣石";

    if (slot.enabled) {
      const entry = findEntryInSlot(slot, nameEn, nameCn);
      if (entry) {
        const dce = convertToDCE(entry.value, entry.unit, rates, isDivOrb);
        return {
          ...dce,
          isCustom: true,
          isHidden: entry.value === 0,
          unit: entry.unit,
          rawValue: entry.value,
          entry,
          rates,
        };
      }
    }

    // 国服 577 项实盘优先于国际服折算（仍低于玩家自定义覆写）
    const hasItemCnLive = Boolean(
      slotKey === "cn" && item && typeof item === "object"
      && (item.cn_live || item.is_cn_live)
      && (Number(item.cn_divine ?? item.cn_d ?? 0) > 0 || Number(item.cn_exalted ?? item.cn_e ?? 0) > 0)
    );
    const mult = slot.enabled
      ? (Number(slot.global_mult || 1.0) * Number((slot.category_mults || {})[cat] || 1.0))
      : 1.0;

    if (isDivOrb) {
      return {
        divine: 1.0,
        exalted: rates.d2e,
        chaos: rates.d2c,
        isCustom: false,
        isCnLive: Boolean(rates.isCnLive),
        isHidden: false,
        isScaled: rates.isCustomDe || rates.isCustomDc,
        rates,
      };
    }

    if (hasItemCnLive) {
      const cnD = Number(item.cn_divine ?? item.cn_d ?? 0);
      const cnE = Number(item.cn_exalted ?? item.cn_e ?? 0);
      const baseD = cnD > 0 ? cnD : (cnE > 0 ? cnE / rates.d2e : 0);
      const effD = baseD * mult;
      const effE = (cnE > 0 && !rates.isCustomDe && Math.abs(mult - 1.0) < 0.005) ? cnE : (effD * rates.d2e);
      const effC = effD * rates.d2c;
      return {
        divine: effD,
        exalted: effE,
        chaos: effC,
        isCustom: false,
        isCnLive: true,
        isHidden: false,
        isScaled: slot.enabled && (Math.abs(mult - 1.0) >= 0.005 || rates.isCustomDe || rates.isCustomDc),
        rates,
      };
    }

    // 基础国际服折算 + 全局/品类倍率
    const baseD = Number(item?.divine || 0);
    const baseE = Number(item?.exalted || (item?.fallback_ex || 0));
    const rawD = baseD > 0 ? baseD : (baseE > 0 ? baseE / intl.d2e : 0);

    const effD = rawD * mult;
    const effE = effD * rates.d2e;
    const effC = effD * rates.d2c;
    return {
      divine: effD,
      exalted: effE,
      chaos: effC,
      isCustom: false,
      isCnLive: false,
      isHidden: false,
      isScaled: slot.enabled && (Math.abs(mult - 1.0) >= 0.005 || rates.isCustomDe || rates.isCustomDc),
      rates,
    };
  }

  /* ==================== Full 1,194+ Market Catalog Loader ==================== */
  function rebuildCatalogIndex(rawItems) {
    const map = new Map();
    const list = [];

    const pushItem = (it) => {
      if (!it) return;
      const en = String(it.name_en || it.key || it.name_cn || "").trim();
      const cn = String(it.name_cn || en).trim();
      if (!en && !cn) return;
      const k = en || cn;
      const nk = normKey(k);
      if (map.has(nk)) {
        const prev = map.get(nk);
        if (!prev.divine && it.divine) prev.divine = Number(it.divine);
        if (!prev.exalted && it.exalted) prev.exalted = Number(it.exalted);
        if (!prev.chaos && it.chaos) prev.chaos = Number(it.chaos);
        if (!prev.cn_live && (it.cn_live || it.is_cn_live)) {
          prev.cn_live = true;
          prev.cn_divine = Number(it.cn_divine ?? it.cn_d ?? 0);
          prev.cn_exalted = Number(it.cn_exalted ?? it.cn_e ?? 0);
        }
        if (!prev.volume_div && it.volume_div) prev.volume_div = Number(it.volume_div);
        if (!prev.category && it.category) prev.category = String(it.category);
        if (prev.name_cn === prev.name_en && cn !== en) prev.name_cn = cn;
        return;
      }
      const norm = {
        key: k,
        name_en: en,
        name_cn: cn,
        category: String(it.category || (it.custom ? "用户自定义" : "其他")).trim(),
        divine: Number(it.divine || 0),
        chaos: Number(it.chaos || 0),
        exalted: Number(it.exalted || it.fallback_ex || 0),
        cn_live: Boolean(it.cn_live || it.is_cn_live),
        cn_divine: Number(it.cn_divine ?? it.cn_d ?? 0),
        cn_exalted: Number(it.cn_exalted ?? it.cn_e ?? 0),
        volume_div: Number(it.volume_div || 0),
        change_7d_pct: Number(it.change_7d_pct || 0),
        custom: Boolean(it.custom),
      };
      map.set(nk, norm);
      list.push(norm);
    };

    // 1) 优先写入全量市价条目
    (Array.isArray(rawItems) ? rawItems : []).forEach(pushItem);
    // 1b) 合并本地离线 1,194+ 全量精简市价（trade_client.get_market_summary 返回的 all_items_compact，含 577 项国服实盘）
    const compactAll = getHostState()?.market?.all_items_compact || [];
    if (Array.isArray(compactAll) && compactAll.length) {
      compactAll.forEach((c) => {
        if (!c) return;
        pushItem({
          name_en: c.en || c.name_en || "",
          name_cn: c.cn || c.name_cn || "",
          category: c.cat || c.category || "",
          divine: Number(c.d ?? c.divine ?? 0),
          exalted: Number(c.e ?? c.exalted ?? 0),
          cn_live: Boolean(c.cn_live),
          cn_divine: Number(c.cn_d ?? 0),
          cn_exalted: Number(c.cn_e ?? 0),
        });
      });
      if (compactAll.length >= 200) FULL_CATALOG_LOADED = true;
    }
    // 2) 合并 host STATE.market.top_items
    const topItems = getHostState()?.market?.top_items || [];
    topItems.forEach(pushItem);
    // 3) 确保 Top 25 + T14–T16 引路石恒在目录中
    TOP_FAST_ITEMS.forEach(pushItem);
    // 4) 合并当前槽位中所有用户自定义未收录条目
    ["cn", "global"].forEach((sk) => {
      const items = DATA[sk]?.items || {};
      Object.entries(items).forEach(([k, rec]) => {
        pushItem({
          key: k,
          name_en: rec.name_en || k,
          name_cn: rec.name_cn || k,
          category: rec.category || (rec.custom ? "用户自定义" : "其他"),
          custom: Boolean(rec.custom),
        });
      });
    });

    FULL_CATALOG = list;
    CATALOG_BY_KEY = map;
  }

  async function ensureFullCatalogLoaded(force = false) {
    if (FULL_CATALOG_LOADED && !force) return;
    if (FULL_CATALOG_LOADING) return;
    FULL_CATALOG_LOADING = true;
    rebuildCatalogIndex(FULL_CATALOG);
    try {
      const base = String(getHostState()?.config?.server_url || "https://poe2lab.cc").replace(/\/+$/, "");
      const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
      const timer = ctrl ? setTimeout(() => ctrl.abort(), 9500) : null;
      const resp = await fetch(`${base}/api/market/prices?limit=2500`, {
        method: "GET",
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (timer) clearTimeout(timer);
      if (resp.ok) {
        const json = await resp.json();
        if (json && Array.isArray(json.items) && json.items.length > 0) {
          FULL_CATALOG_LOADED = true;
          rebuildCatalogIndex(json.items);
          if (MOUNTED) renderAllItemsList();
          updateCatalogCountLabel();
        }
      }
    } catch (err) {
      // 离线兜底：仍可用 top_items + Top 25 + 引路石 + 任意自定义新增
      console.warn("[PoE2CustomPrices] full catalog fetch fallback:", err?.message || err);
    } finally {
      FULL_CATALOG_LOADING = false;
      updateCatalogCountLabel();
    }
  }

  function updateCatalogCountLabel() {
    const el = document.getElementById("cp-catalog-count");
    if (!el) return;
    const total = FULL_CATALOG.length;
    el.textContent = FULL_CATALOG_LOADED
      ? `全库 ${total} 项 + 任意手动新增`
      : (FULL_CATALOG_LOADING ? `正在拉取全量 1,194+ 物品…（当前 ${total} 项）` : `已加载 ${total} 项（可搜全部或直接手动新增）`);
  }

  function getCustomizedCount(slotKey) {
    const s = DATA[slotKey || ACTIVE_SLOT];
    return s && s.items ? Object.keys(s.items).length : 0;
  }

  function updateSubtabBadge() {
    const badge = document.getElementById("pp-custom-prices-tab-badge");
    if (!badge) return;
    const cnCnt = getCustomizedCount("cn");
    const glCnt = getCustomizedCount("global");
    const realm = getHostState()?.config?.realm || "global";
    if (realm === "cn" || cnCnt > 0) {
      badge.textContent = `国服自定 ${cnCnt}`;
      badge.classList.toggle("is-gold", cnCnt > 0 && Boolean(DATA.cn?.enabled));
    } else if (glCnt > 0) {
      badge.textContent = `国际自定 ${glCnt}`;
      badge.classList.toggle("is-gold", Boolean(DATA.global?.enabled));
    } else {
      badge.textContent = "国服自定 0";
      badge.classList.remove("is-gold");
    }
  }

  /* ==================== Rendering ==================== */
  function mount() {
    const root = document.getElementById("custom-prices-mount");
    if (!root) return;
    if (!MOUNTED) {
      rebuildCatalogIndex(FULL_CATALOG);
      renderShell(root);
      MOUNTED = true;
      refreshView();
    } else {
      refreshView();
    }
    ensureFullCatalogLoaded(false);
  }

  function renderShell(root) {
    root.innerHTML = `
      <section class="stack cp-studio" id="cp-studio-root" aria-label="自定义物价工坊">
        <!-- Top Status & 1-Click Apply Bar -->
        <div class="card cp-topbar">
          <div class="cp-topbar-left">
            <div class="cp-slot-seg" role="group" aria-label="自定义物价服区槽位">
              <button type="button" class="cp-slot-btn" id="cp-slot-cn" onclick="PoE2CustomPrices.switchSlot('cn')">
                <span>腾讯国服 CN</span>
                <span class="cp-slot-tag" id="cp-slot-cn-cnt">0</span>
              </button>
              <button type="button" class="cp-slot-btn" id="cp-slot-global" onclick="PoE2CustomPrices.switchSlot('global')">
                <span>国际服 Global</span>
                <span class="cp-slot-tag" id="cp-slot-gl-cnt">0</span>
              </button>
            </div>
            <label class="pp-inline-switch cp-enable-toggle" title="开启后将在客户端物价补丁、掉落过滤分档与 Ctrl+D 查价中自动优先应用自定义物价">
              <input type="checkbox" role="switch" class="pp-switch pp-switch-sm" id="cp-slot-enabled" onchange="PoE2CustomPrices.toggleSlotEnabled(this.checked)" />
              <span id="cp-slot-enabled-lbl">已启用国服自定义覆盖</span>
            </label>
            <span class="pill pill-gold mono" id="cp-status-summary">1D ≈ --E · 已自定 0 项</span>
          </div>

          <div class="cp-topbar-actions">
            <button type="button" class="btn btn-primary btn-sm" onclick="PoE2CustomPrices.applyToGameNow()" title="2 秒极速仅刷新游戏客户端名称与图标底价，立即生效">
              ⚡ 2秒仅刷市价写入游戏
            </button>
            <button type="button" class="btn btn-cyan btn-sm" onclick="PoE2CustomPrices.publishToCommunity()" title="一键将当前自定义物价表发布到流放实验室社区分享">
              ☁ 发布到社区分享
            </button>
            <button type="button" class="btn btn-sm" onclick="PoE2CustomPrices.browseCommunityPrices()" title="前往社区分享中心浏览并一键导入玩家整理的国服物价表">
              📥 社区抄作业
            </button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2CustomPrices.openBulkModal()">批量粘贴导入</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2CustomPrices.exportJson()">导出 JSON</button>
            <button type="button" class="btn btn-danger btn-sm" onclick="PoE2CustomPrices.resetActiveSlot()">清空重置</button>
          </div>
        </div>

        <!-- Layer 1: 基准汇率 & 全局/品类倍率 -->
        <div class="card cp-layer1">
          <div class="cp-section-head">
            <div>
              <h3 class="cp-section-title">1. 基准汇率 & 全局 / 品类倍率</h3>
              <p class="cp-section-sub">留空或填 0 时自动跟随国际服 30 分钟实时行情；修改汇率后所有未单改物品自动联动重算</p>
            </div>
            <span class="dim mono" style="font-size:11.5px" id="cp-intl-ref-rates">国际服实时：1D ≈ --E ≈ --C</span>
          </div>

          <div class="cp-rates-grid">
            <div class="cp-rate-field">
              <label class="field-label" for="cp-rate-de">1 神圣 (D) = 多少 崇高 (E)</label>
              <div class="cp-rate-input-wrap">
                <input type="number" id="cp-rate-de" class="mono" min="0" step="1" placeholder="自动跟随" oninput="PoE2CustomPrices.onRateInput('de_rate', this.value)" />
                <span class="cp-unit-suffix mono">E</span>
              </div>
            </div>

            <div class="cp-rate-field">
              <label class="field-label" for="cp-rate-dc">1 神圣 (D) = 多少 混沌 (C)</label>
              <div class="cp-rate-input-wrap">
                <input type="number" id="cp-rate-dc" class="mono" min="0" step="0.5" placeholder="自动跟随" oninput="PoE2CustomPrices.onRateInput('dc_rate', this.value)" />
                <span class="cp-unit-suffix mono">C</span>
              </div>
            </div>

            <div class="cp-rate-field cp-mult-field">
              <label class="field-label" for="cp-global-mult">全局物价倍率 (0.1 ~ 5.0)</label>
              <div class="cp-mult-row">
                <input type="number" id="cp-global-mult" class="mono" min="0.1" max="5.0" step="0.05" value="1.0" oninput="PoE2CustomPrices.onGlobalMultInput(this.value)" />
                <div class="cp-quick-mults">
                  <button type="button" class="cp-qmult-btn" data-qmult="0.8" onclick="PoE2CustomPrices.setGlobalMult(0.8)">×0.8</button>
                  <button type="button" class="cp-qmult-btn" data-qmult="1" onclick="PoE2CustomPrices.setGlobalMult(1.0)">×1.0</button>
                  <button type="button" class="cp-qmult-btn" data-qmult="1.2" onclick="PoE2CustomPrices.setGlobalMult(1.2)">×1.2</button>
                </div>
              </div>
            </div>
          </div>

          <details class="cp-cat-mult-fold" id="cp-cat-mult-fold">
            <summary class="cp-cat-mult-sum">
              <span>按品类一键调倍率（12 大核心品类）</span>
              <span class="row" style="gap:8px">
                <span class="pill pill-gold mono" id="cp-cat-mult-badge" hidden>已调 0 类</span>
                <span class="dim" style="font-size:11.5px">展开调节 ▾</span>
              </span>
            </summary>
            <div class="cp-cat-mult-grid" id="cp-cat-mult-grid"></div>
          </details>
        </div>

        <!-- Layer 2: 高频必改 Top 25 + T14–T16 引路石快捷速填网格 -->
        <div class="card cp-layer2">
          <div class="cp-section-head">
            <div>
              <h3 class="cp-section-title">2. 高频必改 Top 25 + T14–T16 引路石快捷速填</h3>
              <p class="cp-section-sub">支持直接输入 <code class="mono">185E</code> / <code class="mono">3.2D</code> / <code class="mono">15C</code> / <code class="mono">0</code>（隐藏标签）或纯数字 · <strong>按 Enter 自动跳下一项</strong></p>
            </div>
            <span class="pill pill-cyan" id="cp-fast-customized-pill">已自定义 0 项</span>
          </div>
          <div class="cp-fast-grid" id="cp-fast-grid"></div>
        </div>

        <!-- Layer 3: 全物品 1,194+ 秒搜即改 + 手动新增任意未收录物品 -->
        <div class="card cp-layer3">
          <div class="cp-section-head">
            <div>
              <h3 class="cp-section-title">3. 全物品 1,194+ 秒搜即改 & 零限制自定义新增</h3>
              <p class="cp-section-sub" id="cp-catalog-count">正在准备全量市价词库…</p>
            </div>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2CustomPrices.reloadFullCatalog()">刷新全量词库</button>
          </div>

          <!-- Zero-limit Custom Item Adder -->
          <div class="cp-custom-adder">
            <span class="cp-adder-badge">零限制新增</span>
            <input type="text" id="cp-add-name" placeholder="输入任意游戏内物品中文名或英文名（如：裂隙石板 / 猎首 / 任意新通货）" onkeydown="if(event.key==='Enter'){event.preventDefault();document.getElementById('cp-add-price')?.focus();}" />
            <input type="text" id="cp-add-price" class="mono cp-adder-price" placeholder="价格如 25E / 1.2D / 0隐藏" onkeydown="if(event.key==='Enter'){event.preventDefault();PoE2CustomPrices.addAnyCustomItem();}" />
            <button type="button" class="btn btn-primary btn-sm" onclick="PoE2CustomPrices.addAnyCustomItem()">+ 添加任意物品</button>
          </div>

          <!-- Search + 23-Category Filter + Only-Customized Toggle -->
          <div class="cp-search-bar">
            <input type="search" id="cp-all-search" placeholder="秒搜 1,194+ 物品：支持中/英文名及黑话（猎首 / 不朽 / 神圣 / 20级 / 裂隙 / 消减 / 碑牌…）" oninput="PoE2CustomPrices.onSearchInput(this.value)" />
            <select id="cp-all-cat" onchange="PoE2CustomPrices.onCategoryChange(this.value)"></select>
            <button type="button" class="btn btn-sm cp-only-custom-btn" id="cp-only-custom-btn" onclick="PoE2CustomPrices.toggleOnlyCustom()">只看已自定义 (0)</button>
          </div>

          <div class="cp-all-table-wrap">
            <table class="data-table cp-all-table">
              <thead>
                <tr>
                  <th>物品名称（中 / 英）</th>
                  <th style="width:94px">分类</th>
                  <th style="width:98px">参考均价</th>
                  <th style="width:170px">自定义价格（输入即改）</th>
                  <th style="width:118px">当前生效折算</th>
                  <th style="width:52px;text-align:right">操作</th>
                </tr>
              </thead>
              <tbody id="cp-all-tbody"></tbody>
            </table>
          </div>
          <div class="cp-all-foot" id="cp-all-foot"></div>
        </div>
      </section>
    `;

    ensureBulkModalDom();
    populateCategorySelect();
    refreshView();
  }

  function ensureBulkModalDom() {
    if (document.getElementById("modal-cp-bulk")) return;
    const div = document.createElement("div");
    div.className = "ov-modal-backdrop";
    div.id = "modal-cp-bulk";
    div.hidden = true;
    div.onclick = (e) => {
      if (e.target === div) closeBulkModal();
    };
    div.innerHTML = `
      <div class="ov-modal cp-bulk-modal" role="dialog" aria-modal="true" aria-labelledby="cp-bulk-title">
        <div class="ov-modal-hdr">
          <div class="row" style="gap:8px">
            <strong id="cp-bulk-title">📋 批量文本 / Excel 表格粘贴导入自定义物价</strong>
            <span class="pill pill-gold" id="cp-bulk-slot-pill">腾讯国服 CN</span>
          </div>
          <button type="button" class="win-btn" onclick="PoE2CustomPrices.closeBulkModal()" aria-label="关闭">✕</button>
        </div>
        <div class="ov-modal-body stack" style="gap:11px">
          <div class="dim" style="font-size:12px;line-height:1.55">
            每行一条，支持 <code>神圣石 = 185E</code>、<code>混沌石: 6E</code>、<code>消减预兆 3.2D</code>、<code>引路石15阶 5E</code> 或直接从 Excel / WPS / 腾讯文档复制两列粘贴。输入 <code>0</code> 表示隐藏该物价标签。
          </div>
          <textarea id="cp-bulk-textarea" rows="7" class="mono selectable" placeholder="神圣石 = 185E&#10;混沌石: 6E&#10;消减预兆 3.2D&#10;引路石 (15 阶)&#9;5E&#10;完美工匠石&#9;1.6D" oninput="PoE2CustomPrices.onBulkTextChange(this.value)"></textarea>
          <div class="row-between" style="flex-wrap:wrap;gap:8px">
            <label class="row" style="gap:7px;cursor:pointer;font-size:12.5px">
              <input type="checkbox" id="cp-bulk-auto-create" checked style="width:auto;accent-color:#D8A85A" onchange="PoE2CustomPrices.onBulkAutoCreateChange(this.checked)" />
              <span>未收录的词条自动作为自定义物品新增（零限制）</span>
            </label>
            <span class="mono" style="font-size:12px;color:var(--gold-bright)" id="cp-bulk-summary">等待粘贴…</span>
          </div>
          <div class="cp-bulk-preview-box" id="cp-bulk-preview"></div>
        </div>
        <div class="ov-modal-ftr row-between">
          <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2CustomPrices.fillBulkExample()">填入示例</button>
          <div class="row" style="gap:8px">
            <button type="button" class="btn btn-ghost" onclick="PoE2CustomPrices.closeBulkModal()">取消</button>
            <button type="button" class="btn btn-primary" id="btn-cp-bulk-apply" onclick="PoE2CustomPrices.applyBulkImport()">确认批量写入</button>
          </div>
        </div>
      </div>
    `;
    document.body.appendChild(div);
  }

  function populateCategorySelect() {
    const sel = document.getElementById("cp-all-cat");
    if (!sel) return;
    const opts = [
      `<option value="">全部分类 (${ALL_23_CATEGORIES.length} 类 + 引路石/自定)</option>`,
      `<option value="__custom__">✨ 用户手动新增物品</option>`,
      `<option value="引路石">🗺️ 引路石 (T14–T16)</option>`,
      ...ALL_23_CATEGORIES.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`),
    ];
    sel.innerHTML = opts.join("");
    sel.value = SEARCH_CAT;
  }

  function refreshView() {
    if (!MOUNTED) return;
    const slot = DATA[ACTIVE_SLOT] || makeDefaultSlot(ACTIVE_SLOT === "cn");
    const intl = getIntlRates();
    const eff = getEffectiveRates(ACTIVE_SLOT);
    const cnCnt = getCustomizedCount("cn");
    const glCnt = getCustomizedCount("global");
    const curCnt = ACTIVE_SLOT === "cn" ? cnCnt : glCnt;

    const btnCn = document.getElementById("cp-slot-cn");
    const btnGl = document.getElementById("cp-slot-global");
    if (btnCn) btnCn.classList.toggle("active", ACTIVE_SLOT === "cn");
    if (btnGl) btnGl.classList.toggle("active", ACTIVE_SLOT === "global");
    const c1 = document.getElementById("cp-slot-cn-cnt");
    const c2 = document.getElementById("cp-slot-gl-cnt");
    if (c1) c1.textContent = String(cnCnt);
    if (c2) c2.textContent = String(glCnt);

    const enSw = document.getElementById("cp-slot-enabled");
    const enLbl = document.getElementById("cp-slot-enabled-lbl");
    if (enSw) enSw.checked = Boolean(slot.enabled);
    if (enLbl) {
      enLbl.textContent = ACTIVE_SLOT === "cn"
        ? (slot.enabled ? "已启用国服自定义覆盖" : "国服自定义已暂停（回退国际参考）")
        : (slot.enabled ? "已启用国际服自定义覆盖" : "国际服自定义未启用（默认跟随 30m 实时）");
    }

    const sumPill = document.getElementById("cp-status-summary");
    if (sumPill) {
      sumPill.textContent = `1D = ${fmtNum(eff.d2e)}E · ${fmtNum(eff.d2c)}C · 已自定 ${curCnt} 项`;
    }

    const intlEl = document.getElementById("cp-intl-ref-rates");
    if (intlEl) {
      intlEl.textContent = `国际服实时基准：1D ≈ ${fmtNum(intl.d2e)}E ≈ ${fmtNum(intl.d2c)}C`;
    }

    const deInp = document.getElementById("cp-rate-de");
    const dcInp = document.getElementById("cp-rate-dc");
    const gmInp = document.getElementById("cp-global-mult");
    if (deInp) {
      deInp.placeholder = `自动跟随 ${Math.round(intl.d2e)}E`;
      if (document.activeElement !== deInp) deInp.value = slot.de_rate > 0 ? String(slot.de_rate) : "";
    }
    if (dcInp) {
      dcInp.placeholder = `自动跟随 ${Math.round(intl.d2c)}C`;
      if (document.activeElement !== dcInp) dcInp.value = slot.dc_rate > 0 ? String(slot.dc_rate) : "";
    }
    if (gmInp && document.activeElement !== gmInp) {
      gmInp.value = String(slot.global_mult ?? 1.0);
    }

    document.querySelectorAll(".cp-qmult-btn[data-qmult]").forEach((b) => {
      const target = Number(b.dataset.qmult);
      b.classList.toggle("active", Math.abs(Number(slot.global_mult || 1.0) - target) < 0.005);
    });

    const fold = document.getElementById("cp-cat-mult-fold");
    if (fold && CAT_MULTS_OPEN) fold.open = true;
    renderCategoryMults();
    renderFastTopGrid();
    renderAllItemsList();
    updateCatalogCountLabel();
    updateSubtabBadge();
  }

  function renderCategoryMults() {
    const grid = document.getElementById("cp-cat-mult-grid");
    const badge = document.getElementById("cp-cat-mult-badge");
    if (!grid) return;
    const slot = DATA[ACTIVE_SLOT] || makeDefaultSlot(false);
    const cm = slot.category_mults || {};
    const activeCats = Object.keys(cm).filter((k) => Math.abs(Number(cm[k] || 1) - 1) >= 0.005);
    if (badge) {
      badge.hidden = activeCats.length === 0;
      badge.textContent = `已调 ${activeCats.length} 类`;
    }

    grid.innerHTML = CORE_12_CATEGORIES.map((cat) => {
      const val = Number(cm[cat] || 1.0);
      const isMod = Math.abs(val - 1.0) >= 0.005;
      return `
        <div class="cp-cat-mult-cell ${isMod ? "is-modified" : ""}" data-cp-cat="${esc(cat)}">
          <span class="cp-cat-mult-name" title="${esc(cat)}">${esc(cat)}</span>
          <div class="cp-cat-mult-ctrl">
            <span class="dim mono">×</span>
            <input type="number" class="mono cp-cat-mult-inp" min="0.1" max="5.0" step="0.05" value="${val.toFixed(2).replace(/\.00$/, ".0")}" onchange="PoE2CustomPrices.setCategoryMult(this.closest('[data-cp-cat]').dataset.cpCat, this.value)" />
            ${isMod ? `<button type="button" class="cp-mini-reset" title="恢复 ×1.0" onclick="PoE2CustomPrices.setCategoryMult(this.closest('[data-cp-cat]').dataset.cpCat, 1)">↺</button>` : ""}
          </div>
        </div>`;
    }).join("");
  }

  function renderFastTopGrid() {
    const grid = document.getElementById("cp-fast-grid");
    const pill = document.getElementById("cp-fast-customized-pill");
    if (!grid) return;
    const slot = DATA[ACTIVE_SLOT] || makeDefaultSlot(false);
    const rates = getEffectiveRates(ACTIVE_SLOT);
    let customFastCnt = 0;

    grid.innerHTML = TOP_FAST_ITEMS.map((def, idx) => {
      const catItem = CATALOG_BY_KEY.get(normKey(def.key)) || def;
      const entry = findEntryInSlot(slot, def.name_en, def.name_cn);
      const isCustom = Boolean(entry);
      const isHidden = Boolean(entry && entry.value === 0);
      if (isCustom) customFastCnt += 1;

      const resolved = resolveItemPrice(catItem, ACTIVE_SLOT);
      const useCnBase = ACTIVE_SLOT === "cn" && Boolean(catItem.cn_live);
      const refBaseD = useCnBase ? Number(catItem.cn_divine || 0) : Number(catItem.divine || 0);
      const refBaseE = useCnBase ? Number(catItem.cn_exalted || 0) : Number(catItem.exalted || def.fallback_ex || 0);
      const refDce = convertToDCE(
        refBaseD > 0 ? refBaseD : refBaseE,
        refBaseD > 0 ? "D" : "E",
        rates,
        def.key === "Divine Orb",
      );
      const refPrefix = useCnBase ? "实盘 " : "参考 ";
      const refPlaceholder = def.key === "Divine Orb"
        ? `${rates.isCnLive ? "实盘 " : "参考 "}${Math.round(rates.d2e)}E`
        : (refDce.divine >= 0.9 ? `${refPrefix}${fmtNum(refDce.divine)}D` : `${refPrefix}${fmtNum(refDce.exalted)}E`);
      const inputVal = isCustom
        ? (isHidden ? "0" : `${fmtNum(entry.value)}${entry.unit}`)
        : "";
      const effText = isHidden
        ? "已隐藏标签"
        : (def.key === "Divine Orb"
          ? `1D = ${fmtNum(resolved.exalted)}E`
          : (resolved.divine >= 0.9 ? `${fmtNum(resolved.divine)}D · ${fmtNum(resolved.exalted)}E` : `${fmtNum(resolved.exalted)}E`));

      return `
        <div class="cp-fast-card ${isCustom ? (isHidden ? "is-hidden-tag" : "is-custom") : ""}" data-cp-key="${esc(def.key)}">
          <div class="cp-fast-card-top">
            <div class="cp-fast-names">
              <strong class="cp-fast-cn" title="${esc(def.name_cn)} (${esc(def.name_en)})">${esc(def.name_cn)}</strong>
              <span class="cp-fast-en">${esc(def.name_en)}</span>
            </div>
            <div class="cp-fast-badges">
              ${isCustom
                ? `<span class="cp-tag ${isHidden ? "is-hide" : "is-gold"}">${isHidden ? "隐藏" : "已自定"}</span>
                   <button type="button" class="cp-mini-reset" title="恢复自动跟随（国服实盘/参考）" onclick="PoE2CustomPrices.clearItemOverride(this.closest('[data-cp-key]').dataset.cpKey)">↺</button>`
                : `<span class="cp-fast-ref mono">${esc(effText)}</span>`}
            </div>
          </div>
          <div class="cp-fast-input-row">
            <input type="text"
              class="mono cp-fast-inp"
              data-cp-fast-idx="${idx}"
              value="${esc(inputVal)}"
              placeholder="${esc(refPlaceholder)}"
              onkeydown="PoE2CustomPrices.onFastInputKeydown(event, ${idx}, this.closest('[data-cp-key]').dataset.cpKey)"
              onblur="PoE2CustomPrices.commitFastInput(this, this.closest('[data-cp-key]').dataset.cpKey)" />
            ${isCustom ? `<span class="cp-fast-conv mono">${esc(effText)}</span>` : ""}
          </div>
        </div>`;
    }).join("");

    if (pill) pill.textContent = `高频已自定 ${customFastCnt} / ${TOP_FAST_ITEMS.length}`;
  }

  function expandSearchTokens(rawQuery) {
    const q = normKey(rawQuery);
    if (!q) return [];
    const tokens = [q];
    Object.entries(SEARCH_ALIASES).forEach(([alias, targets]) => {
      if (q.includes(alias) || alias.includes(q)) {
        targets.forEach((t) => tokens.push(normKey(t)));
      }
    });
    return Array.from(new Set(tokens));
  }

  function getFilteredCatalog() {
    const slot = DATA[ACTIVE_SLOT] || makeDefaultSlot(false);
    const tokens = expandSearchTokens(SEARCH_QUERY);
    const filtered = FULL_CATALOG.filter((it) => {
      const entry = findEntryInSlot(slot, it.name_en, it.name_cn);
      if (ONLY_CUSTOM && !entry) return false;
      if (SEARCH_CAT) {
        if (SEARCH_CAT === "__custom__") {
          if (!it.custom && !(entry && entry.custom)) return false;
        } else if (it.category !== SEARCH_CAT) {
          return false;
        }
      }
      if (tokens.length > 0) {
        const hay = `${normKey(it.name_cn)} ${normKey(it.name_en)} ${normKey(it.category)} ${compactKey(it.name_cn)}`;
        return tokens.some((tok) => hay.includes(tok));
      }
      return true;
    });

    // 已自定义优先排前，其次按成交量/价值降序
    filtered.sort((a, b) => {
      const aCust = findEntryInSlot(slot, a.name_en, a.name_cn) ? 1 : 0;
      const bCust = findEntryInSlot(slot, b.name_en, b.name_cn) ? 1 : 0;
      if (aCust !== bCust) return bCust - aCust;
      const vDiff = Number(b.volume_div || 0) - Number(a.volume_div || 0);
      if (Math.abs(vDiff) > 0.01) return vDiff;
      return Number(b.exalted || 0) - Number(a.exalted || 0);
    });
    return filtered;
  }

  function renderAllItemsList() {
    const tbody = document.getElementById("cp-all-tbody");
    const foot = document.getElementById("cp-all-foot");
    const onlyBtn = document.getElementById("cp-only-custom-btn");
    const slot = DATA[ACTIVE_SLOT] || makeDefaultSlot(false);
    const customCnt = getCustomizedCount(ACTIVE_SLOT);

    if (onlyBtn) {
      onlyBtn.textContent = `只看已自定义 (${customCnt})`;
      onlyBtn.classList.toggle("active", ONLY_CUSTOM);
    }
    if (!tbody) return;

    const all = getFilteredCatalog();
    const slice = all.slice(0, VISIBLE_LIMIT);
    const intl = getIntlRates();

    if (!slice.length) {
      tbody.innerHTML = `
        <tr>
          <td colspan="6" style="text-align:center;padding:20px;color:var(--text-dim)">
            ${ONLY_CUSTOM ? "当前槽位暂无已自定义物品，可在上方高频网格、搜索框或「零限制新增」栏随时录入。" : "未找到匹配物品 — 可直接在上方「零限制新增」栏输入任意物品名称与价格立即添加！"}
          </td>
        </tr>`;
      if (foot) foot.innerHTML = "";
      return;
    }

    tbody.innerHTML = slice.map((it) => {
      const entry = findEntryInSlot(slot, it.name_en, it.name_cn);
      const isCustom = Boolean(entry);
      const isHidden = Boolean(entry && entry.value === 0);
      const eff = resolveItemPrice(it, ACTIVE_SLOT);
      const intlRefStr = it.divine >= 0.9
        ? `${fmtNum(it.divine)}D`
        : (it.exalted > 0 ? `${fmtNum(it.exalted)}E` : (it.divine > 0 ? `${fmtNum(it.divine * intl.d2e)}E` : "—"));
      const curUnit = entry ? entry.unit : (normKey(it.name_en) === "divine orb" ? "E" : (it.divine >= 0.9 ? "D" : "E"));
      const curValStr = entry ? String(entry.value) : "";
      const effDisp = isHidden
        ? `<span class="cp-tag is-hide">0 · 隐藏标签</span>`
        : `<span class="mono ${isCustom ? "cp-eff-gold" : ""}">${eff.divine >= 0.9 ? `${fmtNum(eff.divine)}D` : `${fmtNum(eff.exalted)}E`}</span> <span class="dim mono" style="font-size:11px">(${eff.divine >= 0.9 ? `${fmtNum(eff.exalted)}E` : `${fmtNum(eff.divine)}D`})</span>`;
      const safeKey = esc(it.key);

      return `
        <tr class="cp-all-row ${isCustom ? "is-custom" : ""}" data-cp-key="${safeKey}">
          <td>
            <div class="cp-item-name-cell">
              <strong>${esc(it.name_cn)}</strong>
              ${isCustom ? `<span class="cp-tag ${isHidden ? "is-hide" : "is-gold"}">${isHidden ? "隐藏" : (entry.custom ? "新增自定" : "已自定")}</span>` : ""}
            </div>
            ${it.name_en && it.name_en !== it.name_cn ? `<div class="dim" style="font-size:11px">${esc(it.name_en)}</div>` : ""}
          </td>
          <td><span class="pill" style="font-size:10.5px;padding:1px 6px">${esc(it.category || "其他")}</span></td>
          <td class="mono dim">${esc(intlRefStr)}</td>
          <td>
            <div class="cp-inline-edit-wrap">
              <input type="text"
                class="mono cp-row-val-inp"
                value="${esc(curValStr)}"
                placeholder="${esc(intlRefStr === "—" ? "输入价格" : intlRefStr)}"
                onkeydown="if(event.key==='Enter'){event.preventDefault();this.blur();}"
                onblur="PoE2CustomPrices.commitRowPrice(this.closest('[data-cp-key]').dataset.cpKey, this.value, this.nextElementSibling?.value)" />
              <select class="mono cp-row-unit-sel" onchange="PoE2CustomPrices.commitRowUnit(this.closest('[data-cp-key]').dataset.cpKey, this.previousElementSibling?.value, this.value)">
                <option value="D" ${curUnit === "D" ? "selected" : ""}>D</option>
                <option value="C" ${curUnit === "C" ? "selected" : ""}>C</option>
                <option value="E" ${curUnit === "E" ? "selected" : ""}>E</option>
              </select>
            </div>
          </td>
          <td>${effDisp}</td>
          <td style="text-align:right">
            ${isCustom
              ? `<button type="button" class="cp-mini-reset" title="${entry.custom ? "删除此自定义物品" : "恢复跟随国际服参考"}" onclick="PoE2CustomPrices.clearItemOverride(this.closest('[data-cp-key]').dataset.cpKey)">${entry.custom ? "×" : "↺"}</button>`
              : `<span class="dim">—</span>`}
          </td>
        </tr>`;
    }).join("");

    if (foot) {
      const rem = all.length - slice.length;
      foot.innerHTML = rem > 0
        ? `<span class="dim mono" style="font-size:12px">已显示 ${slice.length} / ${all.length} 项</span>
           <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2CustomPrices.loadMoreItems()">加载更多（剩余 ${rem} 项）</button>`
        : `<span class="dim mono" style="font-size:12px">共显示全部 ${all.length} 项匹配结果</span>`;
    }
  }

  /* ==================== Interactive Actions ==================== */
  function switchSlot(slotKey) {
    ACTIVE_SLOT = slotKey === "global" ? "global" : "cn";
    VISIBLE_LIMIT = PAGE_SIZE;
    refreshView();
  }

  function toggleSlotEnabled(checked) {
    DATA[ACTIVE_SLOT].enabled = Boolean(checked);
    persistNow(true);
    refreshView();
    toast(checked
      ? `已开启${ACTIVE_SLOT === "cn" ? "国服 CN" : "国际服"}自定义物价覆盖`
      : `已暂停${ACTIVE_SLOT === "cn" ? "国服 CN" : "国际服"}自定义覆盖（回退实时参考）`);
  }

  function onRateInput(field, rawVal) {
    const n = Number(rawVal);
    DATA[ACTIVE_SLOT][field] = Number.isFinite(n) && n > 0 ? Math.round(n * 100) / 100 : 0;
    persistNow(false);
    // 更新汇总与转换预览但不抢焦点
    const eff = getEffectiveRates(ACTIVE_SLOT);
    const sumPill = document.getElementById("cp-status-summary");
    if (sumPill) {
      sumPill.textContent = `1D = ${fmtNum(eff.d2e)}E · ${fmtNum(eff.d2c)}C · 已自定 ${getCustomizedCount(ACTIVE_SLOT)} 项`;
    }
    renderFastTopGrid();
    renderAllItemsList();
  }

  function onGlobalMultInput(rawVal) {
    const n = Number(rawVal);
    if (!Number.isFinite(n) || n < 0.05) return;
    const clamped = Math.max(0.1, Math.min(5.0, Math.round(n * 100) / 100));
    DATA[ACTIVE_SLOT].global_mult = clamped;
    persistNow(false);
    document.querySelectorAll(".cp-qmult-btn[data-qmult]").forEach((b) => {
      b.classList.toggle("active", Math.abs(clamped - Number(b.dataset.qmult)) < 0.005);
    });
    renderFastTopGrid();
    renderAllItemsList();
  }

  function setGlobalMult(val) {
    const clamped = Math.max(0.1, Math.min(5.0, Number(val || 1.0)));
    DATA[ACTIVE_SLOT].global_mult = clamped;
    persistNow(true);
    refreshView();
  }

  function setCategoryMult(cat, rawVal) {
    const n = Number(rawVal);
    const slot = DATA[ACTIVE_SLOT];
    if (!slot.category_mults) slot.category_mults = {};
    if (!Number.isFinite(n) || Math.abs(n - 1.0) < 0.005) {
      delete slot.category_mults[cat];
    } else {
      slot.category_mults[cat] = Math.max(0.1, Math.min(5.0, Math.round(n * 100) / 100));
    }
    CAT_MULTS_OPEN = true;
    persistNow(true);
    refreshView();
  }

  function setSingleItemOverride(itemMeta, rawPriceInput, slotKeyOverride = null, explicitUnit = null) {
    const sk = slotKeyOverride === "global" ? "global" : (slotKeyOverride === "cn" ? "cn" : ACTIVE_SLOT);
    const slot = DATA[sk] || (DATA[sk] = makeDefaultSlot(sk === "cn"));
    const key = String(itemMeta?.key || itemMeta?.name_en || itemMeta?.name_cn || "").trim();
    if (!key) return { ok: false, error: "物品名称为空" };

    const catItem = CATALOG_BY_KEY.get(normKey(key)) || CATALOG_BY_KEY.get(normKey(itemMeta?.name_cn));
    const finalKey = catItem ? catItem.key : key;
    const existing = findEntryInSlot(slot, finalKey, itemMeta?.name_cn || catItem?.name_cn);
    const defUnit = explicitUnit
      || existing?.unit
      || itemMeta?.def_unit
      || (normKey(finalKey) === "divine orb" ? "E" : ((catItem?.divine || 0) >= 0.9 ? "D" : "E"));

    const parsed = parseSmartPrice(rawPriceInput, defUnit);
    if (!parsed) {
      return { ok: false, error: "格式无效，请输入如 185E / 3.2D / 15C / 0" };
    }
    if (parsed.clear) {
      const oldKey = findEntryKeyInSlot(slot, finalKey, itemMeta?.name_cn);
      if (oldKey) delete slot.items[oldKey];
      persistNow(true);
      refreshView();
      return { ok: true, cleared: true };
    }

    const oldKey = findEntryKeyInSlot(slot, finalKey, itemMeta?.name_cn);
    if (oldKey && oldKey !== finalKey) delete slot.items[oldKey];

    slot.items[finalKey] = {
      value: parsed.value,
      unit: parsed.unit,
      name_cn: String(catItem?.name_cn || itemMeta?.name_cn || finalKey).trim(),
      name_en: String(catItem?.name_en || itemMeta?.name_en || finalKey).trim(),
      category: String(catItem?.category || itemMeta?.category || (catItem ? "" : "用户自定义")).trim(),
      custom: Boolean(!catItem || itemMeta?.custom),
      updated_at: Math.floor(Date.now() / 1000),
    };
    if (!slot.enabled && sk === "cn") slot.enabled = true;

    rebuildCatalogIndex(FULL_CATALOG);
    persistNow(true);
    refreshView();
    return { ok: true, entry: slot.items[finalKey], key: finalKey };
  }

  function onFastInputKeydown(ev, idx, itemKey) {
    if (ev.key === "Enter") {
      ev.preventDefault();
      commitFastInput(ev.target, itemKey);
      const next = document.querySelector(`.cp-fast-inp[data-cp-fast-idx="${idx + 1}"]`);
      if (next) {
        next.focus();
        try { next.select(); } catch {}
      }
    } else if (ev.key === "Escape") {
      ev.target.blur();
    }
  }

  function commitFastInput(inputEl, itemKey) {
    if (!inputEl) return;
    const def = TOP_FAST_ITEMS.find((x) => x.key === itemKey) || { key: itemKey, name_en: itemKey, name_cn: itemKey };
    const raw = String(inputEl.value || "").trim();
    const prevEntry = findEntryInSlot(DATA[ACTIVE_SLOT], def.name_en, def.name_cn);
    const prevStr = prevEntry ? (prevEntry.value === 0 ? "0" : `${fmtNum(prevEntry.value)}${prevEntry.unit}`) : "";
    if (raw === prevStr) return;

    const res = setSingleItemOverride(def, raw, ACTIVE_SLOT);
    if (!res.ok) {
      toast(res.error);
      inputEl.value = prevStr;
    }
  }

  function commitRowPrice(itemKey, rawVal, unitVal) {
    const it = CATALOG_BY_KEY.get(normKey(itemKey)) || { key: itemKey, name_en: itemKey, name_cn: itemKey };
    const raw = String(rawVal || "").trim();
    const prevEntry = findEntryInSlot(DATA[ACTIVE_SLOT], it.name_en, it.name_cn);
    if (!raw && !prevEntry) return;
    if (prevEntry && raw === String(prevEntry.value) && sanitizeUnit(unitVal) === prevEntry.unit) return;
    const res = setSingleItemOverride(it, raw, ACTIVE_SLOT, sanitizeUnit(unitVal));
    if (!res.ok) toast(res.error);
  }

  function commitRowUnit(itemKey, rawVal, unitVal) {
    const it = CATALOG_BY_KEY.get(normKey(itemKey)) || { key: itemKey, name_en: itemKey, name_cn: itemKey };
    const prevEntry = findEntryInSlot(DATA[ACTIVE_SLOT], it.name_en, it.name_cn);
    const raw = String(rawVal || "").trim() || (prevEntry ? String(prevEntry.value) : "");
    if (!raw) return;
    const res = setSingleItemOverride(it, raw, ACTIVE_SLOT, sanitizeUnit(unitVal));
    if (!res.ok) toast(res.error);
  }

  function clearItemOverride(itemKey) {
    const slot = DATA[ACTIVE_SLOT];
    if (!slot || !slot.items) return;
    const k = findEntryKeyInSlot(slot, itemKey, itemKey) || itemKey;
    if (slot.items[k]) {
      const nm = slot.items[k].name_cn || k;
      delete slot.items[k];
      rebuildCatalogIndex(FULL_CATALOG);
      persistNow(true);
      refreshView();
      toast(`已恢复「${nm}」为自动参考价`);
    }
  }

  function addAnyCustomItem() {
    const nameEl = document.getElementById("cp-add-name");
    const priceEl = document.getElementById("cp-add-price");
    const name = String(nameEl?.value || "").trim();
    const priceRaw = String(priceEl?.value || "").trim();
    if (!name) {
      toast("请先输入物品中文名或英文名");
      nameEl?.focus();
      return;
    }
    if (!priceRaw) {
      toast("请输入价格（如 25E / 1.2D / 0）");
      priceEl?.focus();
      return;
    }
    const matched = findCatalogMatchByAnyName(name);
    const meta = matched
      ? matched
      : { key: name, name_en: name, name_cn: name, category: "用户自定义", custom: true };
    const res = setSingleItemOverride(meta, priceRaw, ACTIVE_SLOT);
    if (!res.ok) {
      toast(res.error);
      return;
    }
    if (nameEl) nameEl.value = "";
    if (priceEl) priceEl.value = "";
    nameEl?.focus();
    toast(matched
      ? `已更新「${matched.name_cn}」= ${res.entry.value === 0 ? "隐藏" : `${res.entry.value}${res.entry.unit}`}`
      : `已新增自定义物品「${name}」= ${res.entry.value === 0 ? "隐藏" : `${res.entry.value}${res.entry.unit}`}`);
  }

  function onSearchInput(val) {
    SEARCH_QUERY = String(val || "");
    VISIBLE_LIMIT = PAGE_SIZE;
    renderAllItemsList();
  }

  function onCategoryChange(val) {
    SEARCH_CAT = String(val || "");
    VISIBLE_LIMIT = PAGE_SIZE;
    renderAllItemsList();
  }

  function toggleOnlyCustom() {
    ONLY_CUSTOM = !ONLY_CUSTOM;
    VISIBLE_LIMIT = PAGE_SIZE;
    renderAllItemsList();
  }

  function loadMoreItems() {
    VISIBLE_LIMIT += PAGE_SIZE;
    renderAllItemsList();
  }

  function reloadFullCatalog() {
    ensureFullCatalogLoaded(true).then(() => {
      toast(`已刷新全量市价词库（共 ${FULL_CATALOG.length} 项）`);
    });
  }

  /* ==================== Layer 4: Bulk Text / Table Paste Import ==================== */
  function findCatalogMatchByAnyName(rawName) {
    const q = String(rawName || "").trim();
    if (!q) return null;
    const nq = normKey(q);
    const cq = compactKey(q);

    // 特殊兼容：引路石15阶 / T15引路石 / Waystone T15
    const wsM = q.match(/(?:^t(1[4-6])\s*(?:引路石|地图)?$|(?:引路石|換界石|waystone)[^\d]*(1[4-6]))/i);
    if (wsM) {
      const tier = wsM[1] || wsM[2];
      const hitWs = CATALOG_BY_KEY.get(normKey(`Waystone (Tier ${tier})`));
      if (hitWs) return hitWs;
    }

    if (CATALOG_BY_KEY.has(nq)) return CATALOG_BY_KEY.get(nq);
    for (const it of FULL_CATALOG) {
      if (normKey(it.name_cn) === nq || normKey(it.name_en) === nq) return it;
      if (cq && (compactKey(it.name_cn) === cq || compactKey(it.name_en) === cq)) return it;
    }
    // 别名精确兜底
    if (SEARCH_ALIASES[nq]) {
      for (const aliasTarget of SEARCH_ALIASES[nq]) {
        const hit = CATALOG_BY_KEY.get(normKey(aliasTarget));
        if (hit) return hit;
        for (const it of FULL_CATALOG) {
          if (normKey(it.name_cn) === normKey(aliasTarget) || normKey(it.name_en) === normKey(aliasTarget)) return it;
        }
      }
    }
    // 部分包含唯一匹配（如 "完美工匠石" -> "完美工匠石(技能孔)"）
    const partial = FULL_CATALOG.filter((it) => compactKey(it.name_cn).includes(cq) && cq.length >= 2);
    if (partial.length === 1) return partial[0];
    return null;
  }

  function parseBulkLines(rawText) {
    const lines = String(rawText || "").split(/\r?\n/);
    const rows = [];
    for (const rawLine of lines) {
      const line = rawLine.trim();
      if (!line || line.startsWith("#") || line.startsWith("//")) continue;

      let namePart = "";
      let pricePart = "";
      if (line.includes("\t")) {
        const cols = line.split("\t").map((c) => c.trim()).filter(Boolean);
        if (cols.length < 2) continue;
        // 兼容 3 列格式: 名称 \t 数值 \t 单位
        if (cols.length >= 3 && /^[0-9.]+$/.test(cols[1]) && /^[dce神混崇]/i.test(cols[2])) {
          namePart = cols[0];
          pricePart = `${cols[1]}${cols[2]}`;
        } else {
          namePart = cols[0];
          pricePart = cols[1];
        }
      } else {
        const eqM = line.match(/^(.+?)\s*[=＝:：]\s*(.+)$/);
        if (eqM) {
          namePart = eqM[1].trim();
          pricePart = eqM[2].trim();
        } else {
          const spM = line.match(/^(.+?)\s+([0-9]+(?:\.[0-9]+)?\s*(?:d|div|divine|神圣石|神圣|神|c|chaos|混沌石|混沌|混|e|ex|exa|exalted|崇高石|崇高|崇)?)$/i);
          if (!spM) continue;
          namePart = spM[1].trim();
          pricePart = spM[2].trim();
        }
      }

      if (!namePart || /^(物品|名称|item|name)$/i.test(namePart)) continue;
      const matched = findCatalogMatchByAnyName(namePart);
      const defUnit = matched ? (normKey(matched.name_en) === "divine orb" ? "E" : (matched.divine >= 0.9 ? "D" : "E")) : "E";
      const parsed = parseSmartPrice(pricePart, defUnit);
      if (!parsed || parsed.clear) continue;

      rows.push({
        rawName: namePart,
        matched,
        key: matched ? matched.key : namePart,
        name_cn: matched ? matched.name_cn : namePart,
        name_en: matched ? matched.name_en : namePart,
        category: matched ? matched.category : "用户自定义",
        value: parsed.value,
        unit: parsed.unit,
        isCustomNew: !matched,
      });
    }
    return rows;
  }

  function openBulkModal() {
    ensureBulkModalDom();
    const modal = document.getElementById("modal-cp-bulk");
    const pill = document.getElementById("cp-bulk-slot-pill");
    const ta = document.getElementById("cp-bulk-textarea");
    const chk = document.getElementById("cp-bulk-auto-create");
    if (pill) pill.textContent = ACTIVE_SLOT === "cn" ? "腾讯国服 CN" : "国际服 Global";
    if (ta) ta.value = BULK_RAW_TEXT;
    if (chk) chk.checked = BULK_AUTO_CREATE;
    if (modal) modal.hidden = false;
    renderBulkPreview();
    setTimeout(() => ta?.focus(), 40);
  }

  function closeBulkModal() {
    const modal = document.getElementById("modal-cp-bulk");
    if (modal) modal.hidden = true;
  }

  function onBulkTextChange(val) {
    BULK_RAW_TEXT = String(val || "");
    renderBulkPreview();
  }

  function onBulkAutoCreateChange(checked) {
    BULK_AUTO_CREATE = Boolean(checked);
    renderBulkPreview();
  }

  function fillBulkExample() {
    const ta = document.getElementById("cp-bulk-textarea");
    const sample = [
      "神圣石 = 185E",
      "混沌石: 8E",
      "剥离石 = 55E",
      "消减预兆 3.2D",
      "光明预兆 9.5D",
      "引路石15阶 5E",
      "完美工匠石\t1.2D",
    ].join("\n");
    BULK_RAW_TEXT = sample;
    if (ta) ta.value = sample;
    renderBulkPreview();
  }

  function renderBulkPreview() {
    const box = document.getElementById("cp-bulk-preview");
    const sumEl = document.getElementById("cp-bulk-summary");
    const applyBtn = document.getElementById("btn-cp-bulk-apply");
    if (!box) return;
    const rows = parseBulkLines(BULK_RAW_TEXT);
    const matchedCnt = rows.filter((r) => !r.isCustomNew).length;
    const customCnt = rows.filter((r) => r.isCustomNew).length;
    const writableCnt = matchedCnt + (BULK_AUTO_CREATE ? customCnt : 0);

    if (sumEl) {
      sumEl.textContent = rows.length
        ? `识别 ${rows.length} 条：已匹配 ${matchedCnt} 条 · 未收录 ${customCnt} 条（将写入 ${writableCnt} 条）`
        : "等待粘贴内容…";
    }
    if (applyBtn) applyBtn.disabled = writableCnt === 0;

    if (!rows.length) {
      box.innerHTML = `<div class="dim" style="padding:12px;text-align:center;font-size:12px">粘贴后将实时预览识别结果与目标物品</div>`;
      return;
    }

    box.innerHTML = `
      <table class="data-table">
        <thead><tr><th>输入名称</th><th>匹配目标</th><th>写入价格</th><th>状态</th></tr></thead>
        <tbody>
          ${rows.slice(0, 80).map((r) => {
            const skip = r.isCustomNew && !BULK_AUTO_CREATE;
            return `
              <tr style="${skip ? "opacity:0.45" : ""}">
                <td>${esc(r.rawName)}</td>
                <td><strong>${esc(r.name_cn)}</strong>${r.name_en !== r.name_cn ? ` <span class="dim" style="font-size:11px">${esc(r.name_en)}</span>` : ""}</td>
                <td class="mono" style="color:var(--gold-bright)">${r.value === 0 ? "0（隐藏）" : `${fmtNum(r.value)}${r.unit}`}</td>
                <td>${!r.isCustomNew
                  ? `<span class="pill pill-emerald" style="font-size:10.5px">已匹配</span>`
                  : (BULK_AUTO_CREATE
                    ? `<span class="pill pill-gold" style="font-size:10.5px">新增自定义</span>`
                    : `<span class="pill" style="font-size:10.5px">已跳过</span>`)}</td>
              </tr>`;
          }).join("")}
        </tbody>
      </table>`;
  }

  function applyBulkImport() {
    const rows = parseBulkLines(BULK_RAW_TEXT);
    const slot = DATA[ACTIVE_SLOT] || (DATA[ACTIVE_SLOT] = makeDefaultSlot(ACTIVE_SLOT === "cn"));
    const nowSec = Math.floor(Date.now() / 1000);
    let written = 0;
    for (const r of rows) {
      if (r.isCustomNew && !BULK_AUTO_CREATE) continue;
      slot.items[r.key] = {
        value: r.value,
        unit: r.unit,
        name_cn: r.name_cn,
        name_en: r.name_en,
        category: r.category,
        custom: Boolean(r.isCustomNew),
        updated_at: nowSec,
      };
      written += 1;
    }
    if (written <= 0) {
      toast("没有可写入的有效条目");
      return;
    }
    slot.enabled = true;
    rebuildCatalogIndex(FULL_CATALOG);
    persistNow(true);
    closeBulkModal();
    BULK_RAW_TEXT = "";
    refreshView();
    toast(`已批量写入 ${written} 条自定义物价！点「⚡ 2秒仅刷市价写入游戏」即可生效`);
  }

  /* ==================== Top Bar Utilities & Community Bridge ==================== */
  async function applyToGameNow() {
    persistNow(true);
    if (HOST && typeof HOST.refreshPricePatchNow === "function") {
      await HOST.refreshPricePatchNow();
    } else if (window.PoE2OverlayUI && typeof window.PoE2OverlayUI.refreshPricePatchNow === "function") {
      await window.PoE2OverlayUI.refreshPricePatchNow();
    }
  }

  function publishToCommunity() {
    if (window.PoE2DesktopCommunity && typeof window.PoE2DesktopCommunity.openPublishModal === "function") {
      window.PoE2DesktopCommunity.openPublishModal("cn_prices", { slot: ACTIVE_SLOT });
    } else {
      toast("社区分享模块未加载");
    }
  }

  function browseCommunityPrices() {
    if (window.PoE2DesktopCommunity && typeof window.PoE2DesktopCommunity.openHubFiltered === "function") {
      window.PoE2DesktopCommunity.openHubFiltered("cn_prices");
    } else if (HOST && typeof HOST.switchTab === "function") {
      HOST.switchTab("community");
    }
  }

  async function exportJson() {
    const payload = exportSharePayload(ACTIVE_SLOT);
    const text = JSON.stringify(payload, null, 2);
    if (HOST && typeof HOST.copyRaw === "function") {
      await HOST.copyRaw(text, `${ACTIVE_SLOT === "cn" ? "国服" : "国际服"}自定义物价 JSON`);
    } else if (HOST && typeof HOST.apiCall === "function") {
      await HOST.apiCall("copy_text", text);
      toast("已复制自定义物价 JSON 到剪贴板");
    } else if (navigator.clipboard) {
      await navigator.clipboard.writeText(text);
      toast("已复制自定义物价 JSON 到剪贴板");
    }
  }

  function resetActiveSlot() {
    const lbl = ACTIVE_SLOT === "cn" ? "腾讯国服 CN" : "国际服 Global";
    if (!window.confirm(`确定清空「${lbl}」的全部自定义物价、汇率与品类倍率并恢复自动跟随吗？`)) return;
    DATA[ACTIVE_SLOT] = makeDefaultSlot(ACTIVE_SLOT === "cn");
    DATA[ACTIVE_SLOT].updated_at = Math.floor(Date.now() / 1000);
    rebuildCatalogIndex(FULL_CATALOG);
    persistNow(true);
    refreshView();
    toast(`已重置「${lbl}」自定义物价`);
  }

  function exportSharePayload(slotKey) {
    const sk = slotKey === "global" ? "global" : "cn";
    const slot = sanitizeSlot(DATA[sk], sk === "cn");
    const st = getHostState();
    return {
      schema_version: 1,
      realm: sk,
      league: sk === "cn" ? (st?.config?.cn_league || "瓦尔克拉斯征服者") : (st?.config?.global_league || st?.market?.league || "Standard"),
      de_rate: slot.de_rate,
      dc_rate: slot.dc_rate,
      global_mult: slot.global_mult,
      category_mults: slot.category_mults,
      items: slot.items,
      item_count: Object.keys(slot.items || {}).length,
      updated_at: Math.floor(Date.now() / 1000),
    };
  }

  function importSharePayload(payload, mode = "merge", targetSlotOverride = null) {
    if (!payload || typeof payload !== "object") {
      return { ok: false, error: "物价数据格式无效" };
    }
    const rawSlot = payload.cn && !payload.items ? payload.cn : (payload.global && !payload.items ? payload.global : payload);
    const incoming = sanitizeSlot(rawSlot, true);
    const sk = targetSlotOverride || (payload.realm === "global" ? "global" : "cn");
    const cur = DATA[sk] || makeDefaultSlot(sk === "cn");
    const nowSec = Math.floor(Date.now() / 1000);

    if (mode === "overwrite") {
      DATA[sk] = {
        ...incoming,
        enabled: true,
        updated_at: nowSec,
      };
    } else {
      const mergedItems = Object.assign({}, cur.items || {}, incoming.items || {});
      const mergedCatMults = Object.assign({}, cur.category_mults || {}, incoming.category_mults || {});
      DATA[sk] = {
        enabled: true,
        de_rate: incoming.de_rate > 0 ? incoming.de_rate : cur.de_rate,
        dc_rate: incoming.dc_rate > 0 ? incoming.dc_rate : cur.dc_rate,
        global_mult: Math.abs((incoming.global_mult ?? 1) - 1) >= 0.005 ? incoming.global_mult : cur.global_mult,
        category_mults: mergedCatMults,
        items: mergedItems,
        updated_at: nowSec,
      };
    }

    ACTIVE_SLOT = sk;
    rebuildCatalogIndex(FULL_CATALOG);
    persistNow(true);
    refreshView();
    const cnt = Object.keys(incoming.items || {}).length;
    return {
      ok: true,
      slot: sk,
      imported_count: cnt,
      total_count: Object.keys(DATA[sk].items || {}).length,
    };
  }

  function openQuickEditForItem(itemMeta) {
    if (!itemMeta) return;
    const realm = getHostState()?.config?.realm === "cn" ? "cn" : "global";
    const cur = resolveItemPrice(itemMeta, realm);
    const defUnit = normKey(itemMeta.name_en) === "divine orb" ? "E" : (cur.divine >= 0.9 ? "D" : "E");
    const curValStr = cur.isCustom
      ? (cur.isHidden ? "0" : `${fmtNum(cur.rawValue)}${cur.unit}`)
      : (defUnit === "D" ? `${fmtNum(cur.divine)}D` : `${fmtNum(cur.exalted)}E`);
    const label = itemMeta.name_cn || itemMeta.name_en;
    const input = window.prompt(
      `自定义「${label}」的${realm === "cn" ? "国服" : "国际服"}价格（支持如 185E / 3.2D / 15C / 0隐藏，留空恢复自动）：`,
      curValStr,
    );
    if (input === null) return;
    const res = setSingleItemOverride(itemMeta, input, realm);
    if (!res.ok) {
      toast(res.error);
      return;
    }
    if (res.cleared) {
      toast(`已恢复「${label}」为自动实时参考价`);
    } else {
      toast(`已更新「${label}」自定义价：${res.entry.value === 0 ? "0（隐藏）" : `${res.entry.value}${res.entry.unit}`}（补丁/过滤/查价已联动）`);
    }
  }

  /* ==================== Host Lifecycle Hooks ==================== */
  function init(hostCtx) {
    HOST = hostCtx;
    hydrateFromHost();
    rebuildCatalogIndex(FULL_CATALOG);
    if (getHostState()?.config?.realm === "cn") {
      ACTIVE_SLOT = "cn";
    }
  }

  function syncFromHost() {
    hydrateFromHost();
    rebuildCatalogIndex(FULL_CATALOG);
    if (MOUNTED) refreshView();
  }

  function onRealmChanged(realm) {
    ACTIVE_SLOT = realm === "cn" ? "cn" : ACTIVE_SLOT;
    updateSubtabBadge();
    if (MOUNTED) refreshView();
  }

  function onMarketUpdated() {
    rebuildCatalogIndex(FULL_CATALOG);
    if (MOUNTED) refreshView();
  }

  window.PoE2CustomPrices = {
    init,
    mount,
    refresh: refreshView,
    syncFromHost,
    onRealmChanged,
    onMarketUpdated,
    getCustomPricesConfig: cloneData,
    getSlotConfig: (sk) => sanitizeSlot(DATA[sk === "global" ? "global" : "cn"], sk !== "global"),
    getCustomizedCount,
    getEffectiveRates,
    resolveItemPrice,
    parseSmartPrice,
    setSingleItemOverride,
    openQuickEditForItem,
    switchSlot,
    toggleSlotEnabled,
    onRateInput,
    onGlobalMultInput,
    setGlobalMult,
    setCategoryMult,
    onFastInputKeydown,
    commitFastInput,
    commitRowPrice,
    commitRowUnit,
    clearItemOverride,
    addAnyCustomItem,
    onSearchInput,
    onCategoryChange,
    toggleOnlyCustom,
    loadMoreItems,
    reloadFullCatalog,
    openBulkModal,
    closeBulkModal,
    onBulkTextChange,
    onBulkAutoCreateChange,
    fillBulkExample,
    applyBulkImport,
    applyToGameNow,
    publishToCommunity,
    browseCommunityPrices,
    exportJson,
    resetActiveSlot,
    exportSharePayload,
    importSharePayload,
  };
})();
