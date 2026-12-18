/* ==========================================================================
   流放实验室 · 专业掉落过滤工坊 (window.PoE2FilterPro)
   全中文零门槛 + 双端统一引擎（网页版 / 桌面悬浮助手离线引擎共享同一套界面与适配器）：
   1. 顶部「一键场景预设条」（剧情开荒 / 异界日常 / 高配速刷 / 打宝极严）+ 显价补丁防冲突开关
   2. 六档实时市价可视化分档看板（全部纯简体中文显示 + 拖拽/按钮升降档 + 动态神圣/崇高门槛滑块）
   3. 积木式全条件规则编辑器 + 6 套一键中文快捷规则模板 + 一句话智能写规则 + 穿透叠加
   4. 在线中文掉落语音与官方 16 种内置提示音试听工坊 + 本地音频上传打包
   5. 专业源码编辑器与官方 48 类/白名单实时纠错及一键修复
   6. 右侧吸顶互动掉落沙盒与逐行命中溯源器（支持粘贴或一键读取剪贴板装备实测）
   7. 宿主适配器 window.POE2_FILTER_ADAPTER（网页端走接口，桌面端直连本地离线引擎一键装入并热重载）
   ========================================================================== */

(function () {
  const LANES = [
    { id: "t00", label: "巅峰级", fullLabel: "巅峰级 · 魔镜大货", hint: "最高声效与红色光柱", dot: "#ff4d6d" },
    { id: "t0", label: "神圣级", fullLabel: "神圣级 · 核心通货", hint: "神圣石与顶级预兆", dot: "#f2ce84" },
    { id: "t1", label: "高价级", fullLabel: "高价级 · 必捡收益", hint: "混沌/剥离/优质预兆", dot: "#ff9a3c" },
    { id: "t2", label: "常用级", fullLabel: "常用级 · 做装通货", hint: "崇高/点金/富豪/瓦尔", dot: "#5ce6db" },
    { id: "t3", label: "低阶级", fullLabel: "低阶级 · 常规通货", hint: "后期可按严格度隐藏", dot: "#9aa0aa" },
    { id: "hide", label: "屏蔽隐藏", fullLabel: "屏蔽隐藏 · 不显示", hint: "刷图彻底屏蔽", dot: "#d64550" },
  ];

  const LANE_BY_ID = Object.fromEntries(LANES.map(l => [l.id, l]));

  const ACTION_CN = { Show: "显示", Hide: "隐藏", Minimal: "极简" };
  const RARITY_CN = { Normal: "普通", Magic: "魔法", Rare: "稀有", Unique: "传奇" };

  const SCENE_PRESETS = [
    {
      id: "campaign",
      icon: "🌱",
      title: "剧情开荒",
      desc: "宽松显示，保留全部通货、过渡底材与 1 级起未切割宝石",
      patch: {
        strictness: 0,
        min_waystone_tier: 1,
        min_skill_gem_level: 1,
        min_base_ilvl: 65,
        min_gold: 0,
        show_salvage: true,
        show_scrolls: true,
        show_rare_jewelry: true,
        tier_thresholds: { t00_div: 5.0, t0_div: 0.95, t1_div: 0.2, t2_ex: 5.0, hide_below_ex: 0.0 },
        unid_tier_rules: { enabled: true, min_tier: 2, classes: [] },
        sandbox_area_level: 8,
      },
    },
    {
      id: "daily_map",
      icon: "⚔️",
      title: "异界日常",
      desc: "标准刷图，自动隐藏垃圾白蓝装、高亮高阶未鉴定与引路石",
      patch: {
        strictness: 2,
        min_waystone_tier: 5,
        min_skill_gem_level: 14,
        min_base_ilvl: 78,
        min_gold: 250,
        show_salvage: true,
        show_scrolls: false,
        show_rare_jewelry: true,
        tier_thresholds: { t00_div: 5.0, t0_div: 0.95, t1_div: 0.2, t2_ex: 10.0, hide_below_ex: 0.0 },
        unid_tier_rules: { enabled: true, min_tier: 4, classes: [] },
        sandbox_area_level: 79,
      },
    },
    {
      id: "speed_farm",
      icon: "🚀",
      title: "高配速刷",
      desc: "隐藏低价小通货，仅留高价通货、14 阶以上引路石与毕业底材",
      patch: {
        strictness: 3,
        min_waystone_tier: 14,
        min_skill_gem_level: 18,
        min_base_ilvl: 81,
        min_gold: 800,
        show_salvage: false,
        show_scrolls: false,
        show_rare_jewelry: false,
        tier_thresholds: { t00_div: 5.0, t0_div: 0.95, t1_div: 0.25, t2_ex: 15.0, hide_below_ex: 1.5 },
        unid_tier_rules: { enabled: true, min_tier: 4, classes: [] },
        sandbox_area_level: 79,
      },
    },
    {
      id: "uber_mf",
      icon: "💎",
      title: "打宝极严",
      desc: "只看神圣级、高价预兆、顶级毕业底材与 15–16 阶高阶引路石",
      patch: {
        strictness: 5,
        min_waystone_tier: 15,
        min_skill_gem_level: 19,
        min_base_ilvl: 82,
        min_gold: 1500,
        show_salvage: false,
        show_scrolls: false,
        show_rare_jewelry: false,
        tier_thresholds: { t00_div: 5.0, t0_div: 1.0, t1_div: 0.3, t2_ex: 25.0, hide_below_ex: 4.0 },
        unid_tier_rules: { enabled: true, min_tier: 5, classes: [] },
        sandbox_area_level: 82,
      },
    },
  ];

  const QUICK_RULE_TEMPLATES = [
    {
      id: "tpl_2sock_wpn",
      label: "+ 高物等双孔武器",
      rule: {
        action: "Show",
        continue_flow: false,
        comment: "高物等双孔毕业武器胚子",
        builder: {
          classes: ["Bows", "Crossbows", "Quarterstaves", "Wands", "Staves", "Two Hand Maces", "Two Hand Swords", "Spears"],
          rarity_op: "<=",
          rarity: "Rare",
          ilvl_op: ">=",
          ilvl: 81,
          sockets_op: ">=",
          sockets: 2,
          basetype_exact: true,
        },
        style: { text: "255 245 180 255", bg: "42 18 58 248", border: "216 140 255 255", size: 42, beam: "Purple", icon: "0 Purple Square", sound: "11 280" },
      },
    },
    {
      id: "tpl_unid_45",
      label: "+ 未鉴定4-5阶装备",
      rule: {
        action: "Show",
        continue_flow: false,
        comment: "未鉴定 4–5 阶高词缀保底稀有装",
        builder: { rarity_op: "==", rarity: "Rare", unid_tier_op: ">=", unid_tier: 4, basetype_exact: true },
        style: { text: "135 250 255 255", bg: "12 42 58 250", border: "110 235 255 255", size: 42, beam: "Cyan", icon: "0 Cyan Diamond", sound: "5 280" },
      },
    },
    {
      id: "tpl_gem20",
      label: "+ 20级满级未切割宝石",
      rule: {
        action: "Show",
        continue_flow: false,
        comment: "满级 20 级未切割技能与精魂宝石",
        builder: { basetypes: ["Uncut Skill Gem (Level 20)", "Uncut Spirit Gem (Level 20)"], basetype_exact: true },
        style: { text: "255 245 220 255", bg: "175 24 38 255", border: "255 215 110 255", size: 45, beam: "Red", icon: "0 Red Star", sound: "6 300" },
      },
    },
    {
      id: "tpl_hide_low_magic",
      label: "+ 隐藏低阶白蓝装",
      rule: {
        action: "Hide",
        continue_flow: false,
        comment: "进异界后自动隐藏普通与魔法垃圾装",
        builder: { rarity_op: "<=", rarity: "Magic", area_op: ">=", area: 65, basetype_exact: true },
        style: { size: 22 },
      },
    },
    {
      id: "tpl_chase_unique",
      label: "+ 高亮自用传奇底材",
      rule: {
        action: "Show",
        continue_flow: false,
        comment: "猎首/星芒/热门传奇底材醒目高亮",
        builder: { rarity_op: "==", rarity: "Unique", basetypes: ["Heavy Belt", "Stellar Amulet", "Sapphire Ring", "Gold Ring"], basetype_exact: true },
        style: { text: "255 245 230 255", bg: "175 90 32 255", border: "255 220 140 255", size: 44, beam: "Brown", icon: "0 Brown Star", sound: "3 300" },
      },
    },
    {
      id: "tpl_ws15",
      label: "+ 高阶15阶引路石",
      rule: {
        action: "Show",
        continue_flow: false,
        comment: "15 阶及以上顶级终局引路石",
        builder: { classes: ["Waystones"], waystone_op: ">=", waystone: 15, basetype_exact: true },
        style: { text: "255 255 255 255", bg: "118 32 128 252", border: "245 190 255 255", size: 42, beam: "Purple", icon: "0 Purple Square", sound: "4 280" },
      },
    },
  ];

  const VOICE_TIERS = [
    { key: "t00", label: "巅峰级 · 魔镜大货", defText: "大货降临，快捡魔镜" },
    { key: "t0", label: "神圣级 · 核心通货", defText: "神圣石掉落" },
    { key: "t1", label: "高价级 · 必捡收益", defText: "高价通货掉落" },
    { key: "t2", label: "常用级 · 做装通货", defText: "常用通货" },
    { key: "unique", label: "热门传奇装备", defText: "传奇暗金掉落" },
    { key: "waystone", label: "高阶引路石（15–16 阶）", defText: "高阶引路石" },
    { key: "unid_hi", label: "高阶未鉴定装备（4–5 阶）", defText: "高阶未鉴定极品" },
    { key: "build_base", label: "流派专属做装底材", defText: "极品做装底材" },
  ];

  const BEAM_HEX = {
    Red: "#ff4858", Yellow: "#ffd25a", White: "#f2f4fa", Orange: "#ff9a3c",
    Brown: "#d8843c", Purple: "#c678ff", Cyan: "#5ce6db", Green: "#5cd692",
    Blue: "#6ca8ff", Pink: "#ff72c6", Grey: "#9aa0aa",
  };

  const BEAM_OPTS = [
    ["", "无光柱"], ["Red", "红光柱（永久）"], ["Yellow", "黄光柱（永久）"],
    ["Purple", "紫光柱（永久）"], ["Cyan", "青光柱（永久）"], ["Green", "绿光柱（永久）"],
    ["Pink", "粉光柱（永久）"], ["Blue", "蓝光柱（永久）"],
    ["White Temp", "白光柱（短暂）"], ["Orange Temp", "橙光柱（短暂）"], ["Brown Temp", "棕光柱（短暂）"],
  ];

  const ICON_OPTS = [
    ["", "无小地图图标"],
    ["0 Red Star", "大 · 红星"], ["0 Yellow Diamond", "大 · 黄菱"], ["0 Purple Square", "大 · 紫方"],
    ["0 Cyan Diamond", "大 · 青菱"], ["0 Brown Star", "大 · 棕星"], ["0 Green Hexagon", "大 · 绿六边"],
    ["1 Yellow Circle", "中 · 黄圆"], ["1 Cyan Triangle", "中 · 青三角"], ["1 Purple Square", "中 · 紫方"],
    ["1 Green Hexagon", "中 · 绿六边"], ["2 Blue Cross", "小 · 蓝十字"], ["2 White Kite", "小 · 白风筝"],
  ];

  const ICON_GLYPH = {
    Star: "★", Diamond: "◆", Square: "■", Circle: "●", Triangle: "▲", Hexagon: "⬢", Cross: "✚", Kite: "❖",
  };

  const AREA_PRESETS = [
    { lv: 8, label: "第一章 (8级)" },
    { lv: 55, label: "第四章 (55级)" },
    { lv: 65, label: "异界1阶 (65级)" },
    { lv: 79, label: "异界15阶 (79级)" },
    { lv: 82, label: "终局16+ (82级)" },
  ];

  const AI_PROMPTS = [
    "高物等 81 级以上且带 2 个插槽的双弦弓用紫光柱超高亮显示",
    "未鉴定 4 阶和 5 阶稀有项链和戒指用青光柱加最大字号高亮",
    "异界 15 阶以上自动隐藏所有低阶魔法武器和护甲",
    "给 20 级未切割技能宝石加红光柱和 6 号爆发提示音",
  ];

  /* ==================== 宿主适配器抽象（网页端 / 桌面端无缝切换） ==================== */
  const WEB_DEFAULT_ADAPTER = {
    isDesktop: false,
    async getCatalog() {
      return fetch("/api/workshop/catalog").then(r => r.json());
    },
    async preview(filterCfg) {
      return fetch("/api/workshop/filter/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(filterCfg),
      }).then(r => r.json());
    },
    async simulate(filterText, drops, areaLevel, serverLang) {
      return fetch("/api/workshop/filter/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filter_text: filterText, drops, area_level: areaLevel, server_lang: serverLang }),
      }).then(r => r.json());
    },
    async lint(rawText, serverLang) {
      return fetch("/api/workshop/filter/lint", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: rawText, server_lang: serverLang }),
      }).then(r => r.json());
    },
    async parseFilter(rawText) {
      return fetch("/api/workshop/filter/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: rawText }),
      }).then(r => r.json());
    },
    async parseDrop(rawText, serverLang) {
      return fetch("/api/workshop/filter/parse_item_drop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: rawText, server_lang: serverLang }),
      }).then(r => r.json());
    },
    async aiGenerateRule(instruction, serverLang, modelSlug) {
      const resp = await fetch("/api/workshop/filter/ai_rule", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ instruction, server_lang: serverLang, model_slug: modelSlug || "" }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) {
        throw new Error(data.detail || data.error || `请求失败（${resp.status}）`);
      }
      return data;
    },
    async loadCloudList() {
      const resp = await fetch("/api/desktop/vault");
      if (!resp.ok) return { ok: false, presets: [] };
      const data = await resp.json();
      const fp = data?.vault?.filter_preset;
      if (fp && typeof fp === "object") {
        if (Array.isArray(fp.presets) && fp.presets.length) {
          return { ok: true, presets: fp.presets.slice(0, 6), active_preset_id: fp.active_preset_id || fp.presets[0].id };
        }
        if (fp.filter_name || fp.strictness !== undefined) {
          return {
            ok: true,
            presets: [{
              id: "cloud_default",
              name: fp.filter_name || "云端默认方案",
              server_lang: fp.server_lang || "global_en",
              strictness: fp.strictness ?? 2,
              config: fp,
            }],
            active_preset_id: "cloud_default",
          };
        }
      }
      return { ok: true, presets: [], active_preset_id: "" };
    },
    async saveCloud(vaultPayload) {
      const resp = await fetch("/api/desktop/vault", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filter_preset: vaultPayload }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) throw new Error(data.detail || data.error || "保存失败");
      return data;
    },
    async deleteCloud(presetId, remainingPayload) {
      return this.saveCloud(remainingPayload);
    },
    async sharePreset(payload) {
      const resp = await fetch("/api/workshop/filter/share", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) throw new Error(data.detail || data.error || "分享失败");
      return data;
    },
    async getClipboardText() {
      if (navigator.clipboard?.readText) return navigator.clipboard.readText();
      return "";
    },
    applyInstall: null,
    loadInstalled: null,
    readInstalled: null,
    convertInstalled: null,
    deleteInstalled: null,
    openFilterFolder: null,
    detectEnv: null,
  };

  function getAdapter() {
    const ext = window.POE2_FILTER_ADAPTER;
    if (!ext || typeof ext !== "object") return WEB_DEFAULT_ADAPTER;
    return Object.assign({}, WEB_DEFAULT_ADAPTER, ext);
  }

  function isDesktopMode() {
    return Boolean(getAdapter().isDesktop);
  }

  const UI = {
    mode: "pro", // "quick" | "pro"
    proTab: "tiers", // "tiers" | "rules" | "sounds" | "code"
    activeScene: "",
    tierSearch: "",
    tierCategory: "全部",
    openRules: new Set(),
    rulePickerSearch: {},
    aiInput: "",
    aiBusy: false,
    aiBanner: "",
    showHiddenDrops: true,
    pasteOpen: false,
    pasteText: "",
    pasteBusy: false,
    customSandboxDrops: [],
    selectedDropId: "",
    sandboxRes: null,
    lintRes: null,
    lintBusy: false,
    codeDraft: "",
    codeDirty: false,
    cloudPresets: [],
    activePresetId: "",
    cloudLoaded: false,
    dragItemEn: "",
    dragRuleIdx: -1,
    audioCtx: null,
    // 桌面端专属状态
    desktopMountEl: null,
    desktopEnv: null,
    installedFilters: [],
    installBusy: false,
  };

  let CTX = null; // { getState, getCatalog, getLastRes, saveState, scheduleRefresh, refreshNow, exportFilter, toast, renderQuick }

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function rgbaToCss(str, fallback = "rgba(255,255,255,1)") {
    const p = String(str || "").trim().split(/\s+/).map(Number);
    if (p.length < 3 || p.some(Number.isNaN)) return fallback;
    const a = p.length >= 4 ? Math.max(0, Math.min(255, p[3])) / 255 : 1;
    return `rgba(${p[0]},${p[1]},${p[2]},${a.toFixed(2)})`;
  }

  function rgbaToParts(str, defHex = "#ffffff", defAlpha = 255) {
    const p = String(str || "").trim().split(/\s+/).map(Number);
    if (p.length < 3 || p.some(Number.isNaN)) return { hex: defHex, alpha: defAlpha };
    const h = n => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0");
    return {
      hex: `#${h(p[0])}${h(p[1])}${h(p[2])}`,
      alpha: p.length >= 4 ? Math.max(0, Math.min(255, Math.round(p[3]))) : defAlpha,
    };
  }

  function hexAlphaToRgba(hex, alpha) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || "").trim());
    const a = Math.max(0, Math.min(255, Math.round(Number(alpha ?? 255))));
    if (!m) return `255 255 255 ${a}`;
    const v = parseInt(m[1], 16);
    return `${(v >> 16) & 255} ${(v >> 8) & 255} ${v & 255} ${a}`;
  }

  /* ==================== 中英文名称映射工具（界面永远展示纯简体中文） ==================== */
  function classLabelCn(code) {
    const cat = CTX?.getCatalog() || {};
    const hit = (cat.valid_classes || []).find(c => c.en === code || c.cn === code);
    return hit ? hit.cn : String(code || "");
  }

  function baseLabelCn(code) {
    const cat = CTX?.getCatalog() || {};
    const s = String(code || "").trim();
    if (!s) return "";
    const hitB = (cat.bases || []).find(b => b.name_en === s || b.name_cn === s);
    if (hitB && hitB.name_cn) return hitB.name_cn;
    const hitM = (cat.market_all || []).find(m => m.name_en === s || m.name_cn === s);
    if (hitM && hitM.name_cn) return hitM.name_cn;
    // 兜底映射常见 1.0 未切割宝石英文名 -> 中文名
    const mSkill = /^Uncut Skill Gem \(Level (\d+)\)$/i.exec(s);
    if (mSkill) return `未切割的技能宝石（${mSkill[1]} 级）`;
    const mSpirit = /^Uncut Spirit Gem \(Level (\d+)\)$/i.exec(s);
    if (mSpirit) return `未切割的精魂宝石（${mSpirit[1]} 级）`;
    const mSup = /^Uncut Support Gem \(Level (\d+)\)$/i.exec(s);
    if (mSup) return `未切割的辅助宝石（${mSup[1]} 级）`;
    return s;
  }

  function itemLabelCn(enCode) {
    const cat = CTX?.getCatalog() || {};
    const hit = (cat.market_all || []).find(it => it.name_en === enCode || it.name_cn === enCode);
    return hit ? (hit.name_cn || enCode) : baseLabelCn(enCode);
  }

  function formatPriceCn(item) {
    const dv = Number(item.divine || 0);
    const ev = Number(item.exalted || 0);
    if (dv >= 0.5) return `${dv.toFixed(2)} 神圣`;
    return `${ev.toFixed(1)} 崇高`;
  }

  function ensureProDefaults(f) {
    if (!f.tier_thresholds || typeof f.tier_thresholds !== "object") {
      f.tier_thresholds = { t00_div: 5.0, t0_div: 0.95, t1_div: 0.2, t2_ex: 10.0, hide_below_ex: 0.0 };
    }
    if (!f.item_tier_overrides || typeof f.item_tier_overrides !== "object") f.item_tier_overrides = {};
    if (!f.unid_tier_rules || typeof f.unid_tier_rules !== "object") {
      f.unid_tier_rules = { enabled: true, min_tier: 4, classes: [] };
    }
    if (typeof f.compat_price_patch !== "boolean") {
      f.compat_price_patch = (f.server_lang === "cn_zh");
    }
    // 同步镜像至 unid_tier_rules._compat_price_patch，确保网页端与桌面端完整透传
    f.unid_tier_rules._compat_price_patch = Boolean(f.compat_price_patch);
    if (!f.voice_lines || typeof f.voice_lines !== "object") f.voice_lines = {};
    if (!Array.isArray(f.uploaded_sounds)) f.uploaded_sounds = [];
    if (!f.sandbox_area_level) f.sandbox_area_level = 79;
    if (typeof f.raw_override_text !== "string") f.raw_override_text = "";
    if (!Array.isArray(f.custom_rules)) f.custom_rules = [];
    return f;
  }

  function getFilter() {
    return ensureProDefaults(CTX.getState().filter);
  }

  function buildPayload(f) {
    const copy = structuredClone(ensureProDefaults(f));
    copy.unid_tier_rules = Object.assign({}, copy.unid_tier_rules || {}, {
      _compat_price_patch: Boolean(copy.compat_price_patch),
    });
    return copy;
  }

  function init(ctx) {
    CTX = ctx;
    const savedMode = localStorage.getItem("poe2lab_filter_editor_mode");
    if (savedMode === "quick" || savedMode === "pro") UI.mode = savedMode;
  }

  function setMode(m) {
    UI.mode = m === "quick" ? "quick" : "pro";
    try { localStorage.setItem("poe2lab_filter_editor_mode", UI.mode); } catch {}
    renderRoot();
  }

  function setProTab(t) {
    if (!["tiers", "rules", "sounds", "code"].includes(t)) return;
    UI.proTab = t;
    renderProWorkspace();
    if (t === "code" && !UI.lintRes && (UI.codeDraft || CTX.getLastRes()?.filter_text)) {
      runLint(false);
    }
  }

  /* ==================== 快捷字段更新（同时兼容 Web 与 Desktop 独立挂载） ==================== */
  function updateFilterField(key, val, rerender = true) {
    if (!isDesktopMode() && window.PoE2Workshop?.setFilterField) {
      const f = getFilter();
      if (key === "server_lang") {
        f.compat_price_patch = (val === "cn_zh") ? true : Boolean(f.compat_price_patch);
        f.unid_tier_rules._compat_price_patch = Boolean(f.compat_price_patch);
      }
      if (key === "compat_price_patch") {
        f.unid_tier_rules._compat_price_patch = Boolean(val);
      }
      window.PoE2Workshop.setFilterField(key, val, rerender);
      return;
    }
    const f = getFilter();
    f[key] = val;
    if (key === "server_lang" && val === "cn_zh") {
      f.compat_price_patch = true;
    }
    if (key === "compat_price_patch" || key === "server_lang") {
      f.unid_tier_rules._compat_price_patch = Boolean(f.compat_price_patch);
    }
    CTX.saveState();
    if (rerender) renderRoot();
    CTX.scheduleRefresh();
  }

  function updateStrictness(lv) {
    if (!isDesktopMode() && window.PoE2Workshop?.setStrictness) {
      window.PoE2Workshop.setStrictness(lv);
      return;
    }
    const f = getFilter();
    f.strictness = lv;
    f.min_waystone_tier = lv <= 1 ? 1 : (lv === 2 ? 5 : (lv === 3 ? 11 : (lv === 4 ? 14 : 15)));
    f.min_skill_gem_level = lv <= 1 ? 1 : (lv === 2 ? 14 : (lv === 3 ? 18 : 19));
    f.min_gold = lv === 0 ? 0 : (lv === 1 ? 100 : (lv === 2 ? 250 : (lv === 3 ? 600 : 1200)));
    f.show_salvage = lv <= 3;
    f.show_scrolls = lv <= 1;
    f.show_rare_jewelry = lv <= 3;
    UI.activeScene = "";
    CTX.saveState();
    renderRoot();
    CTX.refreshNow();
  }

  function applyScenePreset(sceneId) {
    const sc = SCENE_PRESETS.find(x => x.id === sceneId);
    if (!sc) return;
    const f = getFilter();
    const keepCompat = Boolean(f.compat_price_patch);
    Object.assign(f, structuredClone(sc.patch));
    f.compat_price_patch = keepCompat;
    f.unid_tier_rules._compat_price_patch = keepCompat;
    UI.activeScene = sceneId;
    CTX.saveState();
    renderRoot();
    CTX.refreshNow();
    CTX.toast(`已一键切换至「${sc.title}」场景方案！`);
  }

  function toggleCompatPricePatch(checked) {
    const f = getFilter();
    f.compat_price_patch = Boolean(checked);
    f.unid_tier_rules._compat_price_patch = Boolean(checked);
    CTX.saveState();
    renderRoot();
    CTX.refreshNow();
    CTX.toast(checked ? "🛡️ 已开启显价补丁防冲突模式（最长优先包含匹配，兼容地面与炸坟显价）" : "已关闭显价补丁防冲突模式（切回精确底材名匹配）");
  }

  function applyEnvRecommendation() {
    const env = UI.desktopEnv;
    if (!env) return;
    const f = getFilter();
    f.server_lang = env.recommended_server_lang || "global_en";
    f.compat_price_patch = Boolean(env.recommended_compat_price_patch);
    f.unid_tier_rules._compat_price_patch = Boolean(f.compat_price_patch);
    CTX.saveState();
    renderRoot();
    CTX.refreshNow();
    CTX.toast("已按你的本机游戏客户端环境一键完成适配！");
  }

  /* ==================== 顶部双模式栏 + 场景预设条 + 显价兼容条 ==================== */
  function renderModeBar() {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const desktop = isDesktopMode();
    const logged = desktop ? true : (typeof CURRENT_USER !== "undefined" && CURRENT_USER);
    const presetOpts = [
      `<option value="">${UI.cloudPresets.length ? "选择已存云端方案…" : (logged ? "暂无云端方案（点右侧保存）" : "登录后解锁 6 套云端方案")}</option>`,
      ...UI.cloudPresets.map(p => `<option value="${esc(p.id)}" ${p.id === UI.activePresetId ? "selected" : ""}>☁️ ${esc(p.name)}（${p.server_lang === "cn_zh" ? "国服" : "国际服"} · ${p.strictness}档）</option>`),
    ].join("");

    const envBanner = (desktop && UI.desktopEnv) ? `
      <div class="fp-env-banner">
        <div>
          <strong>🖥️ 环境检测：</strong>${esc(UI.desktopEnv.badge_text || "")}
          <span style="color:var(--muted);margin-left:6px;font-size:11.5px">${esc(UI.desktopEnv.advice_text || "")}</span>
        </div>
        <button type="button" class="btn btn-gold-outline" style="padding:3px 10px;font-size:11.5px;flex-shrink:0" onclick="PoE2FilterPro.applyEnvRecommendation()">⚡ 按推荐一键适配</button>
      </div>
    ` : "";

    const sceneStrip = `
      <div class="fp-scene-strip" role="group" aria-label="一键场景预设">
        ${SCENE_PRESETS.map(sc => `
          <button type="button" class="fp-scene-card ${UI.activeScene === sc.id ? "active" : ""}" onclick="PoE2FilterPro.applyScenePreset('${sc.id}')">
            <div class="fp-scene-title"><span>${sc.icon}</span><span>${esc(sc.title)}</span></div>
            <div class="fp-scene-desc">${esc(sc.desc)}</div>
          </button>
        `).join("")}
      </div>
    `;

    const compatBar = `
      <div class="fp-compat-bar ${f.compat_price_patch ? "" : "is-off"}">
        <label class="wk-check">
          <input type="checkbox" ${f.compat_price_patch ? "checked" : ""} onchange="PoE2FilterPro.toggleCompatPricePatch(this.checked)">
          <strong style="color:${f.compat_price_patch ? "#8be8af" : "var(--text)"}">🛡️ 显价补丁防冲突开关</strong>
          <span style="color:var(--muted)">开启后兼容游戏内物价补丁（地面/炸坟显价不报错、长名称碎片自动前置防误判）</span>
        </label>
        <span class="wk-tag ${f.compat_price_patch ? "wk-tag-safe" : ""}">${f.compat_price_patch ? "已开启 · 最长优先包含匹配" : "未开启 · 严格同名匹配"}</span>
      </div>
    `;

    return `
      ${envBanner}
      <div class="fp-mode-bar">
        <div class="fp-mode-left">
          ${!desktop ? `
          <div class="fp-mode-switch" role="tablist" aria-label="过滤编辑器模式">
            <button type="button" class="fp-mode-btn ${UI.mode === "quick" ? "active" : ""}" role="tab" aria-selected="${UI.mode === "quick"}" onclick="PoE2FilterPro.setMode('quick')">
              🎯 快速向导
            </button>
            <button type="button" class="fp-mode-btn ${UI.mode === "pro" ? "active" : ""}" role="tab" aria-selected="${UI.mode === "pro"}" onclick="PoE2FilterPro.setMode('pro')">
              🎛 专业过滤工坊
            </button>
          </div>
          ` : `<strong style="font-size:13.5px;color:var(--gold-strong);margin-right:4px">🎛 专业过滤工坊</strong>`}

          <div class="wk-seg" aria-label="客户端匹配语系">
            <button type="button" class="${f.server_lang === "global_en" ? "active" : ""}" onclick="PoE2FilterPro.updateFilterField('server_lang','global_en')">国际服（英文匹配）</button>
            <button type="button" class="${f.server_lang === "cn_zh" ? "active" : ""}" onclick="PoE2FilterPro.updateFilterField('server_lang','cn_zh')">国服（简体匹配）</button>
          </div>

          <select class="wk-select" style="width:155px;padding:5px 8px;font-size:12px" aria-label="快速切换严格度" onchange="PoE2FilterPro.updateStrictness(Number(this.value))">
            ${(cat.strictness_presets || []).map(p => `<option value="${p.level}" ${f.strictness === p.level ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
          </select>

          <select class="wk-select" style="width:170px;padding:5px 8px;font-size:12px;white-space:nowrap" aria-label="快速切换配色主题" onchange="PoE2FilterPro.updateFilterField('theme',this.value)">
            ${Object.entries(cat.themes || {}).map(([tid, th]) => `<option value="${esc(tid)}" ${f.theme === tid ? "selected" : ""}>🎨 ${esc(th.name)}</option>`).join("")}
          </select>
        </div>

        <div class="fp-mode-right">
          <select class="wk-select" id="fp-preset-sel" style="width:185px;padding:5px 8px;font-size:12px" aria-label="云端多方案切换" onchange="PoE2FilterPro.loadCloudPreset(this.value)">
            ${presetOpts}
          </select>
          ${desktop ? `<button type="button" class="btn btn-primary" style="padding:5px 11px;font-size:12px" ${UI.installBusy ? "disabled" : ""} onclick="PoE2FilterPro.applyDesktopInstall(true)" title="直接写入游戏过滤目录、合成语音并发送 /reloaditemfilter 热重载">${UI.installBusy ? "⏳ 装入中…" : "⚡ 装入游戏并重载"}</button>` : ""}
          <button type="button" class="btn btn-gold-outline" style="padding:5px 10px;font-size:12px" onclick="PoE2FilterPro.saveCurrentCloudPreset()" title="保存为云端方案（最多 6 套），桌面端可一键同步">☁️ 存云端方案</button>
          <button type="button" class="btn" style="padding:5px 10px;font-size:12px" onclick="PoE2FilterPro.openShareDialog()" title="生成分享短链，好友点开即可直接导入">🔗 分享短链</button>
        </div>
      </div>
      ${sceneStrip}
      ${compatBar}
    `;
  }

  function getRootHost() {
    if (UI.desktopMountEl) return UI.desktopMountEl;
    return document.getElementById("wkpane-filter");
  }

  function renderRoot() {
    const host = getRootHost();
    if (!host || !CTX?.getCatalog()) return;
    if (!UI.cloudLoaded && (isDesktopMode() || (typeof CURRENT_USER !== "undefined" && CURRENT_USER))) {
      UI.cloudLoaded = true;
      fetchCloudPresets();
    }
    if (UI.mode === "quick" && !isDesktopMode() && typeof CTX.renderQuick === "function") {
      host.innerHTML = renderModeBar() + `<div id="fp-quick-host"></div>`;
      CTX.renderQuick(document.getElementById("fp-quick-host"));
      return;
    }
    host.innerHTML = renderModeBar() + `<div id="fp-pro-host"></div>`;
    renderProWorkspace();
  }

  function renderProWorkspace() {
    const host = document.getElementById("fp-pro-host");
    if (!host) return;
    const f = getFilter();
    const res = CTX.getLastRes();
    const lintCnt = (UI.lintRes?.error_count ?? res?.lint?.error_count ?? 0);
    const ruleCnt = (f.custom_rules || []).length;
    const ovCnt = Object.keys(f.item_tier_overrides || {}).length;
    const voiceCnt = Object.values(f.voice_lines || {}).filter(v => String(v || "").trim()).length + (f.uploaded_sounds || []).length;

    host.innerHTML = `
      <div class="fp-studio-grid">
        <div>
          <div class="fp-subtabs" role="tablist" aria-label="专业过滤功能模块">
            <button type="button" class="fp-tab-btn ${UI.proTab === "tiers" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "tiers"}" onclick="PoE2FilterPro.setProTab('tiers')">
              📊 市价分档看板 ${ovCnt ? `<span class="fp-tab-badge ok">手调 ${ovCnt}</span>` : ""}
            </button>
            <button type="button" class="fp-tab-btn ${UI.proTab === "rules" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "rules"}" onclick="PoE2FilterPro.setProTab('rules')">
              🧩 积木与智能规则 <span class="fp-tab-badge">${ruleCnt}</span>
            </button>
            <button type="button" class="fp-tab-btn ${UI.proTab === "sounds" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "sounds"}" onclick="PoE2FilterPro.setProTab('sounds')">
              🔊 提示音与中文语音 ${voiceCnt ? `<span class="fp-tab-badge ok">${voiceCnt}</span>` : ""}
            </button>
            <button type="button" class="fp-tab-btn ${UI.proTab === "code" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "code"}" onclick="PoE2FilterPro.setProTab('code')">
              💻 源码与官方校验 <span class="fp-tab-badge ${lintCnt > 0 ? "err" : "ok"}">${lintCnt > 0 ? `${lintCnt} 报错` : "0 报错"}</span>
            </button>
          </div>
          <div id="fp-tab-body" role="tabpanel"></div>
        </div>

        <div class="wk-sticky-col" id="fp-sandbox-col"></div>
      </div>
    `;
    renderActiveProTab();
    renderSandboxColumn();
  }

  function renderActiveProTab() {
    const body = document.getElementById("fp-tab-body");
    if (!body) return;
    if (UI.proTab === "tiers") renderTierBoardTab(body);
    else if (UI.proTab === "rules") renderRulesTab(body);
    else if (UI.proTab === "sounds") renderSoundsTab(body);
    else renderCodeTab(body);
  }

  /* ==================== TAB 1: 六档实时市价可视化分档看板（100% 纯简体中文） ==================== */
  function computeEffectiveTier(item, f) {
    const ov = (f.item_tier_overrides || {})[item.name_en];
    if (ov && LANES.some(l => l.id === ov)) return ov;
    const th = f.tier_thresholds || {};
    const t00 = Number(th.t00_div ?? 5.0);
    const t0 = Number(th.t0_div ?? 0.95);
    const t1 = Number(th.t1_div ?? 0.2);
    const t2 = Number(th.t2_ex ?? 10.0);
    const hideEx = Number(th.hide_below_ex ?? 0.0);
    const dv = Number(item.divine || 0);
    const ev = Number(item.exalted || 0);
    if (dv >= t00 || item.name_en === "Mirror of Kalandra" || item.name_en === "Hinekora's Lock") return "t00";
    if (dv >= t0 || item.name_en === "Divine Orb" || item.name_en === "Perfect Jeweller's Orb") return "t0";
    if (dv >= t1 || ["Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"].includes(item.name_en)) return "t1";
    if (ev >= t2 || ["Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"].includes(item.name_en)) return "t2";
    if (hideEx > 0 && ev < hideEx && dv < 0.05) return "hide";
    return "t3";
  }

  function renderTierBoardTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const allItems = cat.market_all || [];
    const th = f.tier_thresholds;
    const isCn = f.server_lang === "cn_zh";
    const cats = ["全部", ...Array.from(new Set(allItems.map(x => x.category || "通货")))].slice(0, 10);

    const q = UI.tierSearch.trim().toLowerCase();
    const filtered = allItems.filter(it => {
      if (isCn && !it.cn_valid) return false;
      if (UI.tierCategory !== "全部" && (it.category || "通货") !== UI.tierCategory) return false;
      if (q && !(it.name_cn || "").toLowerCase().includes(q) && !(it.name_en || "").toLowerCase().includes(q)) return false;
      return true;
    });

    const buckets = { t00: [], t0: [], t1: [], t2: [], t3: [], hide: [] };
    filtered.forEach(it => {
      const t = computeEffectiveTier(it, f);
      buckets[t].push(it);
    });

    const ovCnt = Object.keys(f.item_tier_overrides || {}).length;

    host.innerHTML = `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">动态价值门槛滑块（实时重算全部 ${allItems.length} 件经济物品分档）</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.resetThresholds()">↺ 恢复默认门槛</button>
            ${ovCnt ? `<button type="button" class="btn" style="padding:3px 9px;font-size:11.5px;color:#F5A3AA" onclick="PoE2FilterPro.clearTierOverrides()">清除 ${ovCnt} 项手调</button>` : ""}
          </div>
        </div>
        <div class="fp-threshold-grid">
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>巅峰级门槛</span><span class="fp-thresh-val" id="fp-th-t00">≥ ${Number(th.t00_div ?? 5).toFixed(1)} 神圣</span></div>
            <input type="range" min="1.5" max="25" step="0.5" value="${th.t00_div ?? 5}" oninput="document.getElementById('fp-th-t00').textContent='≥ '+Number(this.value).toFixed(1)+' 神圣';PoE2FilterPro.setThreshold('t00_div',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>神圣级门槛</span><span class="fp-thresh-val" id="fp-th-t0">≥ ${Number(th.t0_div ?? 0.95).toFixed(2)} 神圣</span></div>
            <input type="range" min="0.4" max="5" step="0.05" value="${th.t0_div ?? 0.95}" oninput="document.getElementById('fp-th-t0').textContent='≥ '+Number(this.value).toFixed(2)+' 神圣';PoE2FilterPro.setThreshold('t0_div',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>高价级门槛</span><span class="fp-thresh-val" id="fp-th-t1">≥ ${Number(th.t1_div ?? 0.2).toFixed(2)} 神圣</span></div>
            <input type="range" min="0.05" max="1" step="0.05" value="${th.t1_div ?? 0.2}" oninput="document.getElementById('fp-th-t1').textContent='≥ '+Number(this.value).toFixed(2)+' 神圣';PoE2FilterPro.setThreshold('t1_div',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>常用级门槛</span><span class="fp-thresh-val" id="fp-th-t2">≥ ${Number(th.t2_ex ?? 10).toFixed(0)} 崇高</span></div>
            <input type="range" min="1" max="80" step="1" value="${th.t2_ex ?? 10}" oninput="document.getElementById('fp-th-t2').textContent='≥ '+Number(this.value).toFixed(0)+' 崇高';PoE2FilterPro.setThreshold('t2_ex',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>低于自动屏蔽</span><span class="fp-thresh-val" id="fp-th-hide">${Number(th.hide_below_ex ?? 0) > 0 ? "< " + Number(th.hide_below_ex).toFixed(1) + " 崇高" : "不隐藏"}</span></div>
            <input type="range" min="0" max="15" step="0.5" value="${th.hide_below_ex ?? 0}" oninput="document.getElementById('fp-th-hide').textContent=Number(this.value)>0?'< '+Number(this.value).toFixed(1)+' 崇高':'不隐藏';PoE2FilterPro.setThreshold('hide_below_ex',Number(this.value))">
          </div>
        </div>
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">六档市价物品看板（拖拽任意物品跨档，或点 ↑ / ↓ / 屏蔽 自由微调）</div>
          <span style="font-size:11.5px;color:var(--muted)">官方白名单校验 · 当前显示 ${filtered.length} 项</span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <input class="wk-input" style="max-width:260px" placeholder="搜索通货、预兆、精华或碎片名称…" value="${esc(UI.tierSearch)}" oninput="PoE2FilterPro.setTierSearch(this.value)">
          <div style="display:flex;flex-wrap:wrap;gap:5px">
            ${cats.map(c => `<button type="button" class="fp-chip-btn ${UI.tierCategory === c ? "active" : ""}" onclick="PoE2FilterPro.setTierCategory('${esc(c)}')">${esc(c)}</button>`).join("")}
          </div>
        </div>

        <div class="fp-tier-board">
          ${LANES.map((lane, lIdx) => {
            const list = buckets[lane.id] || [];
            const rowsHtml = list.slice(0, 60).map(it => {
              const isOv = Boolean(f.item_tier_overrides?.[it.name_en]);
              const priceStr = formatPriceCn(it);
              const cnTitle = it.name_cn || itemLabelCn(it.name_en);
              const catCn = it.category || "通货";
              return `
                <div class="fp-item-row ${isOv ? "overridden" : ""}" draggable="true"
                     ondragstart="PoE2FilterPro.onTierDragStart(event,'${esc(it.name_en)}')"
                     ondragend="PoE2FilterPro.onTierDragEnd(event)">
                  <div class="fp-item-info">
                    <div class="fp-item-name" title="${esc(cnTitle)}">${esc(cnTitle)}</div>
                    <div class="fp-item-sub">
                      <span class="fp-item-price">${esc(priceStr)}</span>
                      <span>${esc(catCn)}</span>
                      ${isOv ? `<span style="color:#7ee6dd">· 已手调</span>` : ""}
                    </div>
                  </div>
                  <div class="fp-item-acts">
                    ${lIdx > 0 ? `<button type="button" class="fp-mini-btn" title="升至「${esc(LANES[lIdx - 1].label)}」" aria-label="升一档" onclick="PoE2FilterPro.moveItemTier('${esc(it.name_en)}','${LANES[lIdx - 1].id}')">↑</button>` : ""}
                    ${lIdx < LANES.length - 1 ? `<button type="button" class="fp-mini-btn" title="降至「${esc(LANES[lIdx + 1].label)}」" aria-label="降一档" onclick="PoE2FilterPro.moveItemTier('${esc(it.name_en)}','${LANES[lIdx + 1].id}')">↓</button>` : ""}
                    ${lane.id !== "hide" ? `<button type="button" class="fp-mini-btn danger" title="移入屏蔽隐藏" aria-label="屏蔽隐藏" onclick="PoE2FilterPro.moveItemTier('${esc(it.name_en)}','hide')">✕</button>` : ""}
                    ${isOv ? `<button type="button" class="fp-mini-btn" title="恢复市价自动分档" aria-label="重置" onclick="PoE2FilterPro.resetItemTier('${esc(it.name_en)}')">↺</button>` : ""}
                  </div>
                </div>
              `;
            }).join("") || `<div style="font-size:11.5px;color:var(--dim);text-align:center;padding:24px 8px">可将任意物品拖入此档位</div>`;
            return `
              <div class="fp-lane" data-lane="${lane.id}"
                   ondragover="PoE2FilterPro.onTierDragOver(event)"
                   ondragleave="PoE2FilterPro.onTierDragLeave(event)"
                   ondrop="PoE2FilterPro.onTierDrop(event,'${lane.id}')">
                <div class="fp-lane-hdr">
                  <span class="fp-lane-title"><span class="fp-lane-dot" style="background:${lane.dot}"></span>${esc(lane.fullLabel)}</span>
                  <span class="fp-tab-badge">${list.length}</span>
                </div>
                <div class="fp-lane-list">${rowsHtml}${list.length > 60 ? `<div style="font-size:11px;color:var(--dim);text-align:center;padding:4px">还有 ${list.length - 60} 项，可用上方搜索精准定位</div>` : ""}</div>
              </div>
            `;
          }).join("")}
        </div>
      </div>
    `;
  }

  function setThreshold(k, v) {
    const f = getFilter();
    f.tier_thresholds[k] = v;
    UI.activeScene = "";
    CTX.saveState();
    clearTimeout(UI._thTimer);
    UI._thTimer = setTimeout(() => {
      if (UI.proTab === "tiers") renderActiveProTab();
      CTX.scheduleRefresh();
    }, 180);
  }

  function resetThresholds() {
    const f = getFilter();
    f.tier_thresholds = { t00_div: 5.0, t0_div: 0.95, t1_div: 0.2, t2_ex: 10.0, hide_below_ex: 0.0 };
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
    CTX.toast("已恢复默认价值分档门槛");
  }

  function clearTierOverrides() {
    const f = getFilter();
    f.item_tier_overrides = {};
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
    CTX.toast("已清除全部手动调档，恢复实时市价自动分档");
  }

  function setTierSearch(q) {
    UI.tierSearch = String(q || "");
    renderActiveProTab();
  }

  function setTierCategory(c) {
    UI.tierCategory = c;
    renderActiveProTab();
  }

  function moveItemTier(nameEn, targetTier) {
    const f = getFilter();
    f.item_tier_overrides[nameEn] = targetTier;
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
  }

  function resetItemTier(nameEn) {
    const f = getFilter();
    delete f.item_tier_overrides[nameEn];
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
  }

  function onTierDragStart(ev, nameEn) {
    UI.dragItemEn = nameEn;
    ev.dataTransfer.effectAllowed = "move";
    ev.dataTransfer.setData("text/plain", nameEn);
    ev.currentTarget.classList.add("dragging");
  }
  function onTierDragEnd(ev) {
    UI.dragItemEn = "";
    ev.currentTarget.classList.remove("dragging");
    document.querySelectorAll(".fp-lane.drag-over").forEach(el => el.classList.remove("drag-over"));
  }
  function onTierDragOver(ev) {
    ev.preventDefault();
    ev.dataTransfer.dropEffect = "move";
    ev.currentTarget.classList.add("drag-over");
  }
  function onTierDragLeave(ev) {
    ev.currentTarget.classList.remove("drag-over");
  }
  function onTierDrop(ev, laneId) {
    ev.preventDefault();
    ev.currentTarget.classList.remove("drag-over");
    const nameEn = ev.dataTransfer.getData("text/plain") || UI.dragItemEn;
    if (nameEn) {
      moveItemTier(nameEn, laneId);
      const laneLbl = LANE_BY_ID[laneId]?.label || "目标档位";
      CTX.toast(`已将「${itemLabelCn(nameEn)}」移至「${laneLbl}」`);
    }
  }

  /* ==================== TAB 2: 积木规则编辑器 + 6 快捷中文模板 + 智能写规则 ==================== */
  function renderRulesTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const rules = f.custom_rules || [];
    const unid = f.unid_tier_rules || { enabled: true, min_tier: 4, classes: [] };
    const desktop = isDesktopMode();

    const rulesHtml = rules.map((r, idx) => renderRuleCard(r, idx, cat)).join("") ||
      `<div style="padding:26px 14px;text-align:center;color:var(--dim);font-size:12.5px;border:1px dashed var(--border);border-radius:9px">
        还没有置顶自定义规则。直接点击上方<strong>中文快捷规则模板</strong>一键添加，或让智能助手帮写，也可以导入本机已有过滤文件！
      </div>`;

    host.innerHTML = `
      <!-- 一句话智能写过滤规则 -->
      <div class="fp-ai-bar">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <div style="font-size:13.5px;font-weight:700;color:var(--gold-strong)">🤖 一句话智能生成过滤规则（自动通过官方白名单校验，进游戏零报错）</div>
          <span class="wk-tag wk-tag-safe">生成后可自由微调</span>
        </div>
        <div class="fp-ai-input-row">
          <input id="fp-ai-input" class="wk-input" style="flex:1" placeholder="用大白话说出想法，例如：把 81 物等以上双孔双弦弓用紫光柱超高亮显示，配 11 号提示音…"
                 value="${esc(UI.aiInput)}" oninput="PoE2FilterPro.setAiInput(this.value)"
                 onkeydown="if(event.key==='Enter'){event.preventDefault();PoE2FilterPro.generateAiRule();}">
          <button type="button" class="btn btn-primary" ${UI.aiBusy ? "disabled" : ""} onclick="PoE2FilterPro.generateAiRule()">
            ${UI.aiBusy ? "✨ 智能编写中…" : "✨ 生成规则积木"}
          </button>
        </div>
        <div class="fp-ai-chips">
          ${AI_PROMPTS.map(p => `<button type="button" class="fp-chip-btn" onclick="PoE2FilterPro.pickAiPrompt('${esc(p)}')">💡 ${esc(p)}</button>`).join("")}
        </div>
        ${UI.aiBanner ? `<div style="margin-top:8px;padding:7px 10px;border-radius:6px;background:rgba(101,202,138,0.12);border:1px solid rgba(101,202,138,0.4);color:#9bf2bc;font-size:12px">${esc(UI.aiBanner)}</div>` : ""}
      </div>

      <!-- 高阶未鉴定装备保护快捷卡 -->
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">高阶未鉴定装备保护（2–5 阶高词缀保底）</div>
          <label class="wk-check">
            <input type="checkbox" ${unid.enabled !== false ? "checked" : ""} onchange="PoE2FilterPro.setUnidField('enabled',this.checked)">
            <span>开启自动高亮</span>
          </label>
        </div>
        <div class="wk-form-row" style="margin-bottom:0">
          <div class="wk-field">
            <label><span>最低高亮未鉴定等阶</span></label>
            <select class="wk-select" onchange="PoE2FilterPro.setUnidField('min_tier',Number(this.value))">
              ${[2, 3, 4, 5].map(t => `<option value="${t}" ${Number(unid.min_tier || 4) === t ? "selected" : ""}>未鉴定 ${t} 阶及以上${t === 4 ? "（终局推荐）" : t === 5 ? "（仅极致 5 阶）" : ""}</option>`).join("")}
            </select>
          </div>
          <div class="wk-field">
            <label><span>覆盖装备部位范围</span></label>
            <select class="wk-select" onchange="PoE2FilterPro.setUnidScope(this.value)">
              <option value="all" ${!(unid.classes && unid.classes.length) ? "selected" : ""}>全部装备部位（武器 / 防具 / 首饰）</option>
              <option value="jewelry" ${(unid.classes || []).includes("Amulets") && !(unid.classes || []).includes("Bows") ? "selected" : ""}>仅高价值首饰（项链 / 戒指 / 腰带）</option>
              <option value="weapons" ${(unid.classes || []).includes("Bows") ? "selected" : ""}>主流武器（弓 / 战弩 / 节杖 / 长杖 / 法杖 / 匕首 / 战矛）</option>
            </select>
          </div>
        </div>
      </div>

      <!-- 积木式置顶规则列表 + 6 大一键中文快捷模板 -->
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">积木式置顶规则引擎（自上而下优先执行 · 支持拖拽排序与穿透叠加）</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <label class="btn" style="padding:4px 10px;font-size:12px;cursor:pointer">
              📂 导入已有过滤文件
              <input type="file" accept=".filter,.txt" style="display:none" onchange="PoE2FilterPro.importLocalFilterFile(this)">
            </label>
            ${!desktop ? `<button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.syncFromWorkbench()">⚡ 同步天赋台职业底材</button>` : ""}
            <button type="button" class="btn btn-primary" style="padding:4px 11px;font-size:12px" onclick="PoE2FilterPro.addProRule()">+ 新建空白规则</button>
          </div>
        </div>

        <div class="fp-quick-tpl-row" aria-label="一键中文快捷规则模板">
          <span style="font-size:11.5px;color:var(--muted);align-self:center;margin-right:2px">⚡ 一键添加常用规则：</span>
          ${QUICK_RULE_TEMPLATES.map(tpl => `<button type="button" class="fp-quick-tpl-btn" onclick="PoE2FilterPro.addQuickTemplateRule('${tpl.id}')">${esc(tpl.label)}</button>`).join("")}
        </div>

        <div id="fp-rules-list">${rulesHtml}</div>
      </div>
    `;
  }

  function renderRuleCard(r, idx, cat) {
    const isOpen = UI.openRules.has(r.id || idx);
    const b = r.builder || {};
    const st = r.style || {};
    const act = r.action || "Show";
    const actCn = ACTION_CN[act] || "显示";
    const textCss = rgbaToCss(st.text, "#fff5c0");
    const bgCss = rgbaToCss(st.bg, "rgba(22,19,28,0.92)");
    const borderCss = rgbaToCss(st.border, "#d8a85a");
    const pTxt = rgbaToParts(st.text, "#fff5b4", 255);
    const pBg = rgbaToParts(st.bg, "#2a1628", 245);
    const pBd = rgbaToParts(st.border, "#ffd26e", 255);

    const pickSearch = UI.rulePickerSearch[idx] || { cls: "", base: "" };
    const clsQ = (pickSearch.cls || "").toLowerCase();
    const baseQ = (pickSearch.base || "").toLowerCase();

    const matchedClasses = (cat.valid_classes || []).filter(c =>
      !clsQ || c.cn.toLowerCase().includes(clsQ) || c.en.toLowerCase().includes(clsQ)
    ).slice(0, 24);

    const matchedBases = baseQ
      ? (cat.bases || []).filter(x => (x.name_cn || "").toLowerCase().includes(baseQ) || (x.name_en || "").toLowerCase().includes(baseQ)).slice(0, 18)
      : (cat.bases || []).filter(x => Number(x.req_level || 0) >= 75).slice(0, 14);

    const opSel = (field, cur) => `
      <select class="wk-select" onchange="PoE2FilterPro.setRuleBuilder(${idx},'${field}',this.value)">
        ${[[">=", "≥"], ["<=", "≤"], ["==", "＝"], [">", ">"], ["<", "<"]].map(([op, sym]) => `<option value="${op}" ${(cur || ">=") === op ? "selected" : ""}>${sym}</option>`).join("")}
      </select>
    `;

    const f = getFilter();
    const uploadedOpts = (f.uploaded_sounds || []).map(s => `<option value="poe2lab_sounds/${esc(s.filename)}" ${r.custom_sound === `poe2lab_sounds/${s.filename}` ? "selected" : ""}>🎵 已传：${esc(s.filename)}</option>`).join("");

    return `
      <div class="fp-rule-card ${isOpen ? "open" : ""} ${r.enabled === false ? "disabled" : ""}"
           draggable="true"
           ondragstart="PoE2FilterPro.onRuleDragStart(event,${idx})"
           ondragover="PoE2FilterPro.onRuleDragOver(event)"
           ondragleave="PoE2FilterPro.onRuleDragLeave(event)"
           ondrop="PoE2FilterPro.onRuleDrop(event,${idx})"
           ondragend="PoE2FilterPro.onRuleDragEnd(event)">
        <div class="fp-rule-hdr">
          <span class="fp-drag-handle" style="flex-shrink:0" title="拖动调整规则执行优先级">⋮⋮</span>
          <input type="checkbox" ${r.enabled !== false ? "checked" : ""} aria-label="启用该规则" style="accent-color:var(--gold);flex-shrink:0" onchange="PoE2FilterPro.setRuleField(${idx},'enabled',this.checked)">
          <span class="fp-action-pill ${esc(act)}" style="flex-shrink:0">${esc(actCn)}</span>
          ${r.continue_flow ? `<span class="fp-continue-badge" style="flex-shrink:0" title="命中后继续向下匹配并叠加样式">穿透叠加</span>` : ""}
          <input class="wk-input" style="flex:1;min-width:110px;padding:4px 8px;font-size:12px" value="${esc(r.comment || "")}" placeholder="规则名称 / 备注" onchange="PoE2FilterPro.setRuleField(${idx},'comment',this.value,false)">
          <span class="fp-rule-preview-chip" style="flex-shrink:0;color:${textCss};background:${bgCss};border:1.5px solid ${borderCss}" title="地面标签预览">${esc((r.comment || "标签预览").slice(0, 10))}</span>
          <div class="fp-item-acts">
            <button type="button" class="fp-mini-btn" title="上移优先级" aria-label="上移" onclick="PoE2FilterPro.moveRule(${idx},-1)">↑</button>
            <button type="button" class="fp-mini-btn" title="下移优先级" aria-label="下移" onclick="PoE2FilterPro.moveRule(${idx},1)">↓</button>
            <button type="button" class="fp-mini-btn" title="复制该规则" aria-label="复制" onclick="PoE2FilterPro.dupRule(${idx})">⧉</button>
            <button type="button" class="fp-mini-btn" title="${isOpen ? "收起" : "展开详细条件与样式"}" onclick="PoE2FilterPro.toggleRuleOpen('${esc(r.id || idx)}')">${isOpen ? "▾ 收起" : "▸ 编辑"}</button>
            <button type="button" class="fp-mini-btn danger" title="删除规则" aria-label="删除" onclick="PoE2FilterPro.delRule(${idx})">✕</button>
          </div>
        </div>

        ${isOpen ? `
        <div class="fp-rule-body">
          <!-- 规则动作与穿透叠加 -->
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
            <div style="display:inline-flex;align-items:center;gap:6px">
              <span style="font-size:11.5px;color:var(--muted)">规则动作：</span>
              <select class="wk-select" style="width:112px;padding:4px 7px;font-size:12px" onchange="PoE2FilterPro.setRuleField(${idx},'action',this.value)">
                <option value="Show" ${act === "Show" ? "selected" : ""}>显示</option>
                <option value="Hide" ${act === "Hide" ? "selected" : ""}>隐藏</option>
                <option value="Minimal" ${act === "Minimal" ? "selected" : ""}>极简</option>
              </select>
            </div>
            <label class="wk-check" style="padding:4px 9px;border-radius:6px;border:1px solid rgba(198,120,255,0.35);background:rgba(198,120,255,0.08)">
              <input type="checkbox" ${r.continue_flow ? "checked" : ""} onchange="PoE2FilterPro.setRuleField(${idx},'continue_flow',this.checked)">
              <span style="color:#ddb0ff;font-size:12px">开启穿透叠加（命中后不终止，继续向下匹配并叠加样式）</span>
            </label>
          </div>

          <!-- 物品类别多选（纯简体中文） -->
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
              <span style="font-size:11.5px;color:var(--muted);font-weight:600">物品类别（官方 48 类白名单，自动适配国服与国际服）</span>
              <input class="wk-input" style="width:170px;padding:3px 7px;font-size:11.5px" placeholder="筛选类别（如 弓类 / 项链）…" value="${esc(pickSearch.cls || "")}" oninput="PoE2FilterPro.setRulePickerSearch(${idx},'cls',this.value)">
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:4px">
              ${(b.classes || []).map(c => `<button type="button" class="fp-chip-btn active" onclick="PoE2FilterPro.toggleRuleArray(${idx},'classes','${esc(c)}')">${esc(classLabelCn(c))} ×</button>`).join("") || `<span style="font-size:11px;color:var(--dim)">不限类别（点击下方标签快速添加）</span>`}
            </div>
            <div class="fp-picker-pop">
              ${matchedClasses.map(c => {
                const picked = (b.classes || []).includes(c.en);
                return `<button type="button" class="fp-chip-btn ${picked ? "active" : ""}" onclick="PoE2FilterPro.toggleRuleArray(${idx},'classes','${esc(c.en)}')">${esc(c.cn)}</button>`;
              }).join("")}
            </div>
          </div>

          <!-- 物品底材联想（纯简体中文） -->
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px">
              <span style="font-size:11.5px;color:var(--muted);font-weight:600">物品底材（全量官方底材自动联想）</span>
              <div style="display:flex;gap:8px;align-items:center">
                <label class="wk-check" style="font-size:11.5px"><input type="checkbox" ${b.basetype_exact !== false ? "checked" : ""} onchange="PoE2FilterPro.setRuleBuilder(${idx},'basetype_exact',this.checked)"><span>精确同名匹配</span></label>
                <input class="wk-input" style="width:190px;padding:3px 7px;font-size:11.5px" placeholder="搜索底材名（如 双弦弓 / 星辉）…" value="${esc(pickSearch.base || "")}" oninput="PoE2FilterPro.setRulePickerSearch(${idx},'base',this.value)">
              </div>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:4px">
              ${(b.basetypes || []).map(bt => `<button type="button" class="fp-chip-btn active" onclick="PoE2FilterPro.toggleRuleArray(${idx},'basetypes','${esc(bt)}')">${esc(baseLabelCn(bt))} ×</button>`).join("") || `<span style="font-size:11px;color:var(--dim)">不限底材</span>`}
            </div>
            <div class="fp-picker-pop">
              ${matchedBases.map(x => {
                const picked = (b.basetypes || []).includes(x.name_en) || (b.basetypes || []).includes(x.name_cn);
                return `<button type="button" class="fp-chip-btn ${picked ? "active" : ""}" onclick="PoE2FilterPro.toggleRuleArray(${idx},'basetypes','${esc(x.name_en)}')">${esc(x.name_cn || x.name_en)} <span style="opacity:.65">需求 ${x.req_level} 级</span></button>`;
              }).join("")}
            </div>
          </div>

          <!-- 全维度数值与状态条件网格（100% 纯简体中文） -->
          <div class="fp-cond-grid">
            <div class="wk-field">
              <label><span>装备稀有度</span></label>
              <div class="fp-cond-pair">
                ${opSel("rarity_op", b.rarity_op || "==")}
                <select class="wk-select" onchange="PoE2FilterPro.setRuleBuilder(${idx},'rarity',this.value)">
                  <option value="">不限</option>
                  ${[["Normal", "普通"], ["Magic", "魔法"], ["Rare", "稀有"], ["Unique", "传奇"]].map(([v, lb]) => `<option value="${v}" ${b.rarity === v ? "selected" : ""}>${lb}</option>`).join("")}
                </select>
              </div>
            </div>
            <div class="wk-field">
              <label><span>物品等级</span></label>
              <div class="fp-cond-pair">
                ${opSel("ilvl_op", b.ilvl_op)}
                <input class="wk-input" type="number" min="1" max="100" placeholder="如 80" value="${esc(b.ilvl ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'ilvl',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>地图区域等级</span></label>
              <div class="fp-cond-pair">
                ${opSel("area_op", b.area_op)}
                <input class="wk-input" type="number" min="1" max="100" placeholder="如 79" value="${esc(b.area ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'area',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>引路石阶位</span></label>
              <div class="fp-cond-pair">
                ${opSel("waystone_op", b.waystone_op)}
                <input class="wk-input" type="number" min="1" max="16" placeholder="1 至 16 阶" value="${esc(b.waystone ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'waystone',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>未鉴定等阶</span></label>
              <div class="fp-cond-pair">
                ${opSel("unid_tier_op", b.unid_tier_op)}
                <input class="wk-input" type="number" min="1" max="5" placeholder="2 至 5 阶" value="${esc(b.unid_tier ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'unid_tier',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>插槽数量</span></label>
              <div class="fp-cond-pair">
                ${opSel("sockets_op", b.sockets_op)}
                <input class="wk-input" type="number" min="0" max="6" placeholder="如 2" value="${esc(b.sockets ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'sockets',this.value!==''?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>装备品质 (%)</span></label>
              <div class="fp-cond-pair">
                ${opSel("quality_op", b.quality_op)}
                <input class="wk-input" type="number" min="0" max="30" placeholder="如 15" value="${esc(b.quality ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'quality',this.value!==''?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>堆叠数量</span></label>
              <div class="fp-cond-pair">
                ${opSel("stack_op", b.stack_op)}
                <input class="wk-input" type="number" min="1" max="50000" placeholder="如 500" value="${esc(b.stack ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'stack',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>腐化状态</span></label>
              <select class="wk-select" onchange="PoE2FilterPro.setRuleBuilder(${idx},'corrupted',this.value||null)">
                <option value="" ${!b.corrupted ? "selected" : ""}>不限</option>
                <option value="True" ${String(b.corrupted) === "True" || b.corrupted === true ? "selected" : ""}>仅已腐化</option>
                <option value="False" ${String(b.corrupted) === "False" || b.corrupted === false ? "selected" : ""}>仅未腐化</option>
              </select>
            </div>
            <div class="wk-field" style="grid-column: span 2">
              <label><span>包含指定词缀（逗号分隔多个）</span></label>
              <input class="wk-input" placeholder="输入词缀名称（多个用逗号分隔，留空不限）" value="${esc((b.explicit_mods || []).join(", "))}" onchange="PoE2FilterPro.setRuleExplicitMods(${idx},this.value)">
            </div>
          </div>

          <!-- 样式、光柱、小地图图标与提示音 -->
          <div class="fp-style-grid">
            <div class="wk-field">
              <label><span>文字色与透明度 (${pTxt.alpha})</span></label>
              <div class="fp-rgba-box">
                <input type="color" class="wk-color-pick" value="${pTxt.hex}" onchange="PoE2FilterPro.setRuleRgba(${idx},'text',this.value,${pTxt.alpha})">
                <input type="range" min="0" max="255" value="${pTxt.alpha}" onchange="PoE2FilterPro.setRuleRgba(${idx},'text','${pTxt.hex}',this.value)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>背景色与透明度 (${pBg.alpha})</span></label>
              <div class="fp-rgba-box">
                <input type="color" class="wk-color-pick" value="${pBg.hex}" onchange="PoE2FilterPro.setRuleRgba(${idx},'bg',this.value,${pBg.alpha})">
                <input type="range" min="0" max="255" value="${pBg.alpha}" onchange="PoE2FilterPro.setRuleRgba(${idx},'bg','${pBg.hex}',this.value)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>边框色与透明度 (${pBd.alpha})</span></label>
              <div class="fp-rgba-box">
                <input type="color" class="wk-color-pick" value="${pBd.hex}" onchange="PoE2FilterPro.setRuleRgba(${idx},'border',this.value,${pBd.alpha})">
                <input type="range" min="0" max="255" value="${pBd.alpha}" onchange="PoE2FilterPro.setRuleRgba(${idx},'border','${pBd.hex}',this.value)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>标签字号</span><strong class="mono-num" style="color:var(--gold-strong)">${st.size || 38}</strong></label>
              <input type="range" min="18" max="45" value="${st.size || 38}" onchange="PoE2FilterPro.setRuleStyle(${idx},'size',Number(this.value))">
            </div>
            <div class="wk-field">
              <label><span>掉落光柱</span></label>
              <select class="wk-select" onchange="PoE2FilterPro.setRuleStyle(${idx},'beam',this.value)">
                ${BEAM_OPTS.map(([v, lb]) => `<option value="${esc(v)}" ${(st.beam || "") === v ? "selected" : ""}>${esc(lb)}</option>`).join("")}
              </select>
            </div>
            <div class="wk-field">
              <label><span>小地图图标</span></label>
              <select class="wk-select" onchange="PoE2FilterPro.setRuleStyle(${idx},'icon',this.value)">
                ${ICON_OPTS.map(([v, lb]) => `<option value="${esc(v)}" ${(st.icon || "") === v ? "selected" : ""}>${esc(lb)}</option>`).join("")}
              </select>
            </div>
            <div class="wk-field">
              <label><span>内置提示音（1–16 号）</span></label>
              <div style="display:flex;gap:4px">
                <select class="wk-select" onchange="PoE2FilterPro.setRuleStyle(${idx},'sound',this.value ? this.value + ' 280' : '')">
                  <option value="">无内置提示音</option>
                  ${(cat.builtin_sounds || []).map(s => `<option value="${s.id}" ${String(st.sound || "").split(/\s+/)[0] === String(s.id) ? "selected" : ""}>${esc(s.label)}</option>`).join("")}
                </select>
                <button type="button" class="fp-mini-btn" style="height:31px;padding:0 8px" title="试听该规则提示音" onclick="PoE2FilterPro.playBuiltinSound('${esc(String(st.sound || "6").split(/\s+/)[0])}')">▶</button>
              </div>
            </div>
            <div class="wk-field">
              <label><span>自定义语音播报台词 / 音频路径</span></label>
              <div style="display:flex;gap:4px">
                <input class="wk-input" placeholder="如：掉落极品双孔弓（或音频文件名）" value="${esc(r.custom_voice_text || r.custom_sound || "")}" onchange="PoE2FilterPro.setRuleVoiceOrSound(${idx},this.value)">
                ${uploadedOpts ? `<select class="wk-select" style="width:92px" onchange="if(this.value)PoE2FilterPro.setRuleField(${idx},'custom_sound',this.value)"><option value="">选用已传</option>${uploadedOpts}</select>` : ""}
              </div>
            </div>
          </div>

          <details ${(r.conditions || []).length ? "open" : ""}>
            <summary style="font-size:11.5px;color:var(--muted);cursor:pointer">附加原始条件行（共 ${(r.conditions || []).length} 行，兼容导入的第三方规则）</summary>
            <textarea class="wk-textarea" rows="2" style="margin-top:6px;font-family:var(--font-mono);font-size:11.5px" placeholder="每行一条额外过滤条件（可留空，全部由上方积木自动生成）" onchange="PoE2FilterPro.setRuleRawConds(${idx},this.value)">${esc((r.conditions || []).join("\n"))}</textarea>
          </details>
        </div>
        ` : ""}
      </div>
    `;
  }

  function addProRule() {
    const f = getFilter();
    const id = "pro_" + Date.now();
    f.custom_rules.unshift({
      id,
      enabled: true,
      action: "Show",
      continue_flow: false,
      comment: "新建置顶高亮规则",
      builder: { classes: ["Bows"], ilvl_op: ">=", ilvl: 81, sockets_op: ">=", sockets: 2, basetype_exact: true },
      conditions: [],
      style: { text: "255 245 180 255", bg: "42 18 58 245", border: "216 140 255 255", size: 42, beam: "Purple", icon: "0 Purple Square", sound: "11 280" },
      custom_sound: "",
      custom_voice_text: "",
    });
    UI.openRules.add(id);
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
  }

  function addQuickTemplateRule(tplId) {
    const tpl = QUICK_RULE_TEMPLATES.find(t => t.id === tplId);
    if (!tpl) return;
    const f = getFilter();
    const id = "tpl_" + Date.now() + "_" + Math.floor(Math.random() * 999);
    const nr = Object.assign({ id, enabled: true, conditions: [], custom_sound: "", custom_voice_text: "" }, structuredClone(tpl.rule));
    f.custom_rules.unshift(nr);
    UI.openRules.add(id);
    CTX.saveState();
    renderProWorkspace();
    CTX.refreshNow();
    CTX.toast(`已一键添加规则「${nr.comment}」，右侧沙盒已即时更新！`);
  }

  async function importLocalFilterFile(input) {
    const file = input.files && input.files[0];
    if (!file) return;
    const text = await file.text();
    input.value = "";
    try {
      const res = await getAdapter().parseFilter(text);
      if (!res?.ok || !res.rules?.length) {
        CTX.toast("未解析到有效的显示或隐藏过滤规则");
        return;
      }
      const f = getFilter();
      f.custom_rules = res.rules.slice(0, 60);
      CTX.saveState();
      renderProWorkspace();
      CTX.refreshNow();
      CTX.toast(`已导入 ${res.rules.length} 条规则（前 ${f.custom_rules.length} 条已载入积木编辑器）`);
    } catch (e) {
      CTX.toast("解析过滤文件失败：" + (e.message || e));
    }
  }

  function toggleRuleOpen(key) {
    if (UI.openRules.has(key)) UI.openRules.delete(key);
    else UI.openRules.add(key);
    renderActiveProTab();
  }

  function setRuleField(idx, k, v, rerender = true) {
    const f = getFilter();
    if (!f.custom_rules[idx]) return;
    f.custom_rules[idx][k] = v;
    CTX.saveState();
    if (rerender) renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function setRuleVoiceOrSound(idx, rawVal) {
    const f = getFilter();
    const r = f.custom_rules[idx];
    if (!r) return;
    const v = String(rawVal || "").trim();
    if (!v) {
      r.custom_sound = "";
      r.custom_voice_text = "";
    } else if (/\.(wav|mp3|ogg)$/i.test(v)) {
      r.custom_sound = v;
      r.custom_voice_text = "";
    } else {
      r.custom_voice_text = v;
      r.custom_sound = "";
    }
    CTX.saveState();
    CTX.scheduleRefresh();
  }

  function setRuleRawConds(idx, rawVal) {
    const f = getFilter();
    if (!f.custom_rules[idx]) return;
    f.custom_rules[idx].conditions = String(rawVal || "").split("\n").map(s => s.trim()).filter(Boolean);
    CTX.saveState();
    CTX.scheduleRefresh();
  }

  function setRuleBuilder(idx, k, v) {
    const f = getFilter();
    if (!f.custom_rules[idx]) return;
    if (!f.custom_rules[idx].builder) f.custom_rules[idx].builder = {};
    if (v === null || v === "") delete f.custom_rules[idx].builder[k];
    else f.custom_rules[idx].builder[k] = v;
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function toggleRuleArray(idx, k, val) {
    const f = getFilter();
    const r = f.custom_rules[idx];
    if (!r) return;
    if (!r.builder) r.builder = {};
    const arr = Array.isArray(r.builder[k]) ? [...r.builder[k]] : [];
    const pos = arr.indexOf(val);
    if (pos >= 0) arr.splice(pos, 1);
    else arr.push(val);
    r.builder[k] = arr;
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function setRuleExplicitMods(idx, raw) {
    const arr = String(raw || "").split(/[,，]/).map(s => s.trim()).filter(Boolean);
    setRuleBuilder(idx, "explicit_mods", arr.length ? arr : null);
  }

  function setRuleStyle(idx, k, v) {
    const f = getFilter();
    const r = f.custom_rules[idx];
    if (!r) return;
    if (!r.style) r.style = {};
    r.style[k] = v;
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function setRuleRgba(idx, k, hex, alpha) {
    setRuleStyle(idx, k, hexAlphaToRgba(hex, alpha));
  }

  function setRulePickerSearch(idx, kind, q) {
    if (!UI.rulePickerSearch[idx]) UI.rulePickerSearch[idx] = { cls: "", base: "" };
    UI.rulePickerSearch[idx][kind] = q;
    renderActiveProTab();
  }

  function moveRule(idx, delta) {
    const f = getFilter();
    const nxt = idx + delta;
    if (nxt < 0 || nxt >= f.custom_rules.length) return;
    const [item] = f.custom_rules.splice(idx, 1);
    f.custom_rules.splice(nxt, 0, item);
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function dupRule(idx) {
    const f = getFilter();
    const src = f.custom_rules[idx];
    if (!src) return;
    const copy = structuredClone(src);
    copy.id = "pro_" + Date.now();
    copy.comment = (copy.comment || "规则") + "（副本）";
    f.custom_rules.splice(idx + 1, 0, copy);
    UI.openRules.add(copy.id);
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
  }

  function delRule(idx) {
    const f = getFilter();
    f.custom_rules.splice(idx, 1);
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
  }

  function onRuleDragStart(ev, idx) {
    UI.dragRuleIdx = idx;
    ev.dataTransfer.effectAllowed = "move";
    ev.dataTransfer.setData("text/plain", String(idx));
  }
  function onRuleDragOver(ev) {
    ev.preventDefault();
    ev.currentTarget.classList.add("drag-over");
  }
  function onRuleDragLeave(ev) {
    ev.currentTarget.classList.remove("drag-over");
  }
  function onRuleDrop(ev, targetIdx) {
    ev.preventDefault();
    ev.currentTarget.classList.remove("drag-over");
    const fromIdx = UI.dragRuleIdx;
    UI.dragRuleIdx = -1;
    if (fromIdx < 0 || fromIdx === targetIdx) return;
    const f = getFilter();
    const [moved] = f.custom_rules.splice(fromIdx, 1);
    f.custom_rules.splice(targetIdx, 0, moved);
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }
  function onRuleDragEnd() {
    UI.dragRuleIdx = -1;
    document.querySelectorAll(".fp-rule-card.drag-over").forEach(el => el.classList.remove("drag-over"));
  }

  function setUnidField(k, v) {
    const f = getFilter();
    f.unid_tier_rules[k] = v;
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function setUnidScope(scope) {
    const f = getFilter();
    if (scope === "jewelry") f.unid_tier_rules.classes = ["Amulets", "Rings", "Belts"];
    else if (scope === "weapons") f.unid_tier_rules.classes = ["Bows", "Crossbows", "Quarterstaves", "Staves", "Wands", "Daggers", "Spears"];
    else f.unid_tier_rules.classes = [];
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function setAiInput(v) { UI.aiInput = v; }
  function pickAiPrompt(p) {
    UI.aiInput = p;
    const el = document.getElementById("fp-ai-input");
    if (el) { el.value = p; el.focus(); }
  }

  async function generateAiRule() {
    const instr = String(UI.aiInput || "").trim();
    if (instr.length < 2) { CTX.toast("请先输入想写的过滤规则需求"); return; }
    UI.aiBusy = true;
    UI.aiBanner = "";
    renderActiveProTab();
    try {
      const f = getFilter();
      const slug = typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "";
      const data = await getAdapter().aiGenerateRule(instr, f.server_lang, slug);
      if (!data?.ok) throw new Error(data?.detail || data?.error || "生成失败");
      const added = data.rules || [];
      added.reverse().forEach(nr => {
        if (!nr.id) nr.id = "ai_" + Date.now() + "_" + Math.floor(Math.random() * 999);
        f.custom_rules.unshift(nr);
        UI.openRules.add(nr.id);
      });
      UI.aiBanner = `✅ 已生成 ${added.length} 条官方白名单规则：${data.summary || "已置顶写入下方规则积木，可在右侧沙盒即时验证！"}`;
      UI.aiInput = "";
      if (data.billing?.quota && typeof updateQuotaDisplay === "function") {
        try { updateQuotaDisplay(data.billing.quota); } catch {}
      }
      CTX.saveState();
      renderProWorkspace();
      CTX.refreshNow();
    } catch (e) {
      CTX.toast("智能生成失败：" + (e.message || e));
    } finally {
      UI.aiBusy = false;
      renderActiveProTab();
    }
  }

  /* ==================== TAB 3: 提示音与中文语音工坊 ==================== */
  function renderSoundsTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const vl = f.voice_lines || {};
    const ups = f.uploaded_sounds || [];
    const desktop = isDesktopMode();

    host.innerHTML = `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">1. 在线中文掉落语音播报工坊（即时试听 · ${desktop ? "一键装入自动离线合成语音" : "一键安装包自动生成语音"}）</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.fillDefaultVoices()">🎙 一键填入全套中文播报</button>
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.clearAllVoices()">清空语音</button>
          </div>
        </div>
        <div class="wk-subdesc">填写任意中文播报台词后，${desktop ? "点击「一键装入游戏并热重载」即可自动通过系统语音引擎生成全部语音文件并写入游戏过滤目录" : "下载「一键安装包」并运行安装脚本，即会自动合成清晰中文语音文件写入游戏过滤目录"}（全程采用安全容错语音语法，绝不导致游戏报错）。</div>
        <div style="display:flex;flex-direction:column;gap:7px">
          ${VOICE_TIERS.map(vt => `
            <div class="fp-voice-row">
              <strong style="font-size:12px;color:var(--gold-strong)">${esc(vt.label)}</strong>
              <input class="wk-input" placeholder="留空使用默认提示音，例如：${esc(vt.defText)}" value="${esc(vl[vt.key] || "")}"
                     onchange="PoE2FilterPro.setVoiceLine('${vt.key}',this.value)">
              <div style="display:flex;gap:5px">
                <button type="button" class="btn" style="padding:4px 10px;font-size:11.5px" onclick="PoE2FilterPro.speakChinese('${esc(vl[vt.key] || vt.defText)}')">▶ 试听中文</button>
              </div>
            </div>
          `).join("")}
        </div>
        <div style="margin-top:10px;display:flex;align-items:center;gap:12px;flex-wrap:wrap">
          <label class="wk-check">
            <input type="checkbox" ${f.enable_price_voice ? "checked" : ""} onchange="PoE2FilterPro.updateFilterField('enable_price_voice',this.checked)">
            <span style="color:var(--gold-strong)">同时启用「实时报价值」单品语音规则（1 神圣以上大货直报实时市价）</span>
          </label>
          <div style="display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted)">
            <span>全局音量：</span>
            <input type="range" min="50" max="300" step="10" style="width:110px" value="${f.sound_volume || 260}" oninput="document.getElementById('fp-vol-val').textContent=this.value;PoE2FilterPro.updateFilterField('sound_volume',Number(this.value),false)">
            <strong class="mono-num" id="fp-vol-val" style="color:var(--gold-strong)">${f.sound_volume || 260}</strong>
          </div>
        </div>
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">2. 上传本机自定义音效文件（安装时自动写入游戏过滤目录）</div>
          <label class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px;cursor:pointer">
            📤 选择本机音频（单文件不超过 2 兆）
            <input type="file" accept=".wav,.mp3,.ogg" multiple style="display:none" onchange="PoE2FilterPro.handleUploadSounds(this)">
          </label>
        </div>
        ${ups.length ? `
          <div style="display:flex;flex-direction:column;gap:6px">
            ${ups.map((u, i) => `
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 10px;border-radius:7px;background:rgba(12,10,16,0.85);border:1px solid var(--border-subtle);flex-wrap:wrap">
                <span style="font-size:12px;color:var(--gold-strong)">🎵 ${esc(u.filename)}</span>
                <div style="display:flex;gap:5px;align-items:center">
                  <button type="button" class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.playUploadedSound(${i})">▶ 试听</button>
                  <select class="wk-select" style="width:138px;padding:3px 6px;font-size:11.5px" onchange="if(this.value){PoE2FilterPro.bindUploadedToTier(${i},this.value);this.value='';}">
                    <option value="">绑定到指定档位…</option>
                    ${VOICE_TIERS.map(vt => `<option value="${vt.key}">${esc(vt.label)}</option>`).join("")}
                  </select>
                  <button type="button" class="fp-mini-btn danger" onclick="PoE2FilterPro.removeUploadedSound(${i})">✕</button>
                </div>
              </div>
            `).join("")}
          </div>
        ` : `<div style="font-size:12px;color:var(--dim)">暂未上传本机音效。支持直接上传你喜欢的动漫台词、主播音效或自定义提示音，绑定后可在积木规则或各档位下拉选用。</div>`}
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">3. 官方 16 种内置掉落提示音速听板（1–16 号内置音效）</div>
          <span style="font-size:11.5px;color:var(--muted)">点击任意卡片即时试听</span>
        </div>
        <div class="fp-sound-grid">
          ${(cat.builtin_sounds || []).map(s => `
            <button type="button" class="fp-sound-btn" onclick="PoE2FilterPro.playBuiltinSound('${s.id}')">
              <span>${esc(s.label)}</span>
              <span style="color:var(--gold)">▶</span>
            </button>
          `).join("")}
        </div>
      </div>
    `;
  }

  function setVoiceLine(tierKey, txt) {
    const f = getFilter();
    const v = String(txt || "").trim();
    if (v) f.voice_lines[tierKey] = v;
    else delete f.voice_lines[tierKey];
    CTX.saveState();
    CTX.scheduleRefresh();
  }

  function fillDefaultVoices() {
    const f = getFilter();
    VOICE_TIERS.forEach(vt => { f.voice_lines[vt.key] = vt.defText; });
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
    speakChinese("流放实验室，全套中文掉落语音播报已就绪");
    CTX.toast("已填入全套 8 档中文语音播报！");
  }

  function clearAllVoices() {
    const f = getFilter();
    f.voice_lines = {};
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
    CTX.toast("已清空自定义中文语音播报");
  }

  function speakChinese(text) {
    if (!text) return;
    try {
      if ("speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const u = new SpeechSynthesisUtterance(text);
        u.lang = "zh-CN";
        u.rate = 1.08;
        u.pitch = 1.05;
        window.speechSynthesis.speak(u);
      } else {
        playBuiltinSound("1");
      }
    } catch {
      playBuiltinSound("1");
    }
  }

  function playBuiltinSound(idStr) {
    const id = Math.max(1, Math.min(16, Number(idStr) || 1));
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!UI.audioCtx) UI.audioCtx = new Ctx();
      if (UI.audioCtx.state === "suspended") UI.audioCtx.resume();
      const now = UI.audioCtx.currentTime;
      const baseFreqs = [523, 440, 329, 293, 659, 587, 740, 392, 494, 830, 698, 261, 622, 784, 246, 554];
      const f0 = baseFreqs[(id - 1) % 16];
      const pattern = id === 6
        ? [[f0, 0, 0.55, "sawtooth"], [f0 * 1.5, 0.06, 0.65, "triangle"], [f0 * 2, 0.13, 0.8, "sine"]]
        : id === 1 || id === 11
          ? [[f0, 0, 0.4, "triangle"], [f0 * 1.5, 0.07, 0.55, "sine"]]
          : [[f0, 0, 0.25, "triangle"], [f0 * 1.25, 0.06, 0.3, "sine"]];
      const vol = Math.max(0.04, Math.min(0.24, (getFilter().sound_volume || 260) / 1150));
      pattern.forEach(([freq, dly, dur, type]) => {
        const osc = UI.audioCtx.createOscillator();
        const g = UI.audioCtx.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, now + dly);
        g.gain.setValueAtTime(0.0001, now + dly);
        g.gain.exponentialRampToValueAtTime(vol, now + dly + 0.015);
        g.gain.exponentialRampToValueAtTime(0.0001, now + dly + dur);
        osc.connect(g);
        g.connect(UI.audioCtx.destination);
        osc.start(now + dly);
        osc.stop(now + dly + dur + 0.02);
      });
    } catch {}
  }

  async function handleUploadSounds(input) {
    const files = Array.from(input.files || []);
    input.value = "";
    if (!files.length) return;
    const f = getFilter();
    for (const file of files) {
      if (f.uploaded_sounds.length >= 8) { CTX.toast("最多支持同时携带 8 个自定义音频文件"); break; }
      if (file.size > 2 * 1024 * 1024) { CTX.toast(`跳过 ${file.name}（超过 2 兆上限）`); continue; }
      const b64 = await new Promise(resolve => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || "").split(",")[1] || "");
        reader.onerror = () => resolve("");
        reader.readAsDataURL(file);
      });
      if (b64) {
        const safeName = file.name.replace(/[^\w.\-\u4e00-\u9fa5]+/g, "_");
        f.uploaded_sounds = f.uploaded_sounds.filter(x => x.filename !== safeName);
        f.uploaded_sounds.push({ filename: safeName, data_b64: b64, data_base64: b64, mime: file.type || "audio/wav" });
      }
    }
    renderProWorkspace();
    CTX.toast(`已加载 ${f.uploaded_sounds.length} 个本机音效！`);
  }

  function playUploadedSound(idx) {
    const u = (getFilter().uploaded_sounds || [])[idx];
    const b64 = u && (u.data_b64 || u.data_base64);
    if (!b64) return;
    try {
      const audio = new Audio(`data:${u.mime || "audio/wav"};base64,${b64}`);
      audio.play().catch(() => {});
    } catch {}
  }

  function bindUploadedToTier(idx, tierKey) {
    const f = getFilter();
    const u = (f.uploaded_sounds || [])[idx];
    if (!u) return;
    if (!f.custom_sounds) f.custom_sounds = {};
    f.custom_sounds[tierKey] = `poe2lab_sounds/${u.filename}`;
    delete f.voice_lines[tierKey];
    CTX.saveState();
    CTX.scheduleRefresh();
    const vt = VOICE_TIERS.find(x => x.key === tierKey);
    CTX.toast(`已将「${u.filename}」绑定至「${vt ? vt.label : tierKey}」！`);
  }

  function removeUploadedSound(idx) {
    const f = getFilter();
    f.uploaded_sounds.splice(idx, 1);
    renderProWorkspace();
  }

  /* ==================== TAB 4: 双向过滤器源码编辑器与官方白名单校验 ==================== */
  function renderCodeTab(host) {
    const f = getFilter();
    const res = CTX.getLastRes();
    const text = UI.codeDirty ? UI.codeDraft : (f.raw_override_text || res?.filter_text || "");
    const lint = UI.lintRes || res?.lint;
    const issues = lint?.issues || [];
    const usingOverride = Boolean((f.raw_override_text || "").trim());

    host.innerHTML = `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">过滤器源码编辑器与官方白名单校验</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" ${UI.lintBusy ? "disabled" : ""} onclick="PoE2FilterPro.runLint(true)">
              ${UI.lintBusy ? "🔍 校验中…" : "🔍 运行官方白名单校验"}
            </button>
            ${issues.length ? `<button type="button" class="btn btn-primary" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.applyLintAutofix()">✨ 一键自动修复全部 (${issues.length})</button>` : ""}
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.syncCodeFromVisual()">↺ 从可视化重新生成</button>
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.copyEditorCode()">📋 复制源码</button>
          </div>
        </div>

        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px;padding:7px 10px;border-radius:7px;background:rgba(11,9,15,0.82);border:1px solid ${usingOverride ? "rgba(216,168,90,0.5)" : "var(--border-subtle)"}">
          <span style="font-size:12px;color:${usingOverride ? "var(--gold-strong)" : "var(--muted)"}">
            ${usingOverride ? "⚠️ 当前为「手工源码直出模式」：下方手改源码将直接用于沙盒模拟与最终导出装入" : "✅ 当前为「可视化自动编译模式」：直接改下方源码后点右侧按钮即可锁定为手工导出并在沙盒实测"}
          </span>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn btn-gold-outline" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.applyCodeOverride()">▶ 用下方源码跑沙盒并锁定</button>
            ${usingOverride ? `<button type="button" class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.clearCodeOverride()">恢复可视化编译</button>` : ""}
          </div>
        </div>

        <div class="fp-code-wrap">
          <textarea id="fp-code-editor" class="fp-code-editor" spellcheck="false"
                    oninput="PoE2FilterPro.onCodeInput(this.value)"
                    onkeydown="PoE2FilterPro.onCodeKeydown(event)">${esc(text)}</textarea>
        </div>

        <div style="margin-top:10px">
          ${lint ? (issues.length ? `
            <div style="font-size:12px;color:#ffb0b8;font-weight:700;margin-bottom:4px">
              ⚠️ 检出 ${lint.error_count || 0} 处进游戏会报错的致命问题、${lint.warning_count || 0} 处风险警告（点击任意一条自动定位源码行）：
            </div>
            <div class="fp-lint-list">
              ${issues.map(iss => `
                <button type="button" class="fp-lint-item ${iss.severity === "warn" ? "warn" : ""}" onclick="PoE2FilterPro.jumpToCodeLine(${iss.line})">
                  <div>
                    <strong class="mono-num" style="color:${iss.severity === "warn" ? "var(--gold-strong)" : "#ff8896"}">第 ${iss.line} 行</strong>
                    <code style="margin:0 6px">${esc(iss.token)}</code>
                    <span>${esc(iss.message)}</span>
                  </div>
                  <span class="wk-tag wk-tag-safe" style="flex-shrink:0">建议：${esc(iss.suggestion)}</span>
                </button>
              `).join("")}
            </div>
          ` : `<div style="padding:8px 10px;border-radius:7px;background:rgba(101,202,138,0.12);border:1px solid rgba(101,202,138,0.4);color:#8be8af;font-size:12px">✅ 100% 通过流放之路 2 ${f.server_lang === "cn_zh" ? "国服简体" : "国际服"} 官方白名单校验（0 报错 · 无旧版废弃语法）！</div>`) : ""}
        </div>
      </div>
    `;
  }

  function onCodeInput(v) {
    UI.codeDraft = v;
    UI.codeDirty = true;
  }

  function onCodeKeydown(ev) {
    if (ev.key === "Tab") {
      ev.preventDefault();
      const ta = ev.target;
      const start = ta.selectionStart;
      const end = ta.selectionEnd;
      ta.value = ta.value.substring(0, start) + "    " + ta.value.substring(end);
      ta.selectionStart = ta.selectionEnd = start + 4;
      onCodeInput(ta.value);
    }
  }

  function applyCodeOverride() {
    const ta = document.getElementById("fp-code-editor");
    const txt = ta ? ta.value : UI.codeDraft;
    const f = getFilter();
    f.raw_override_text = txt;
    UI.codeDraft = txt;
    UI.codeDirty = false;
    CTX.saveState();
    runSandboxSimulation(txt);
    runLint(false);
    renderActiveProTab();
    CTX.toast("已将手工源码同步到右侧沙盒模拟并设为导出源");
  }

  function clearCodeOverride() {
    const f = getFilter();
    f.raw_override_text = "";
    UI.codeDirty = false;
    UI.codeDraft = CTX.getLastRes()?.filter_text || "";
    CTX.saveState();
    CTX.refreshNow();
    renderActiveProTab();
    CTX.toast("已恢复可视化自动编译模式");
  }

  function syncCodeFromVisual() {
    clearCodeOverride();
  }

  async function copyRawFallback(txt, label = "内容") {
    if (window.PoE2Workshop?.copyRaw) { window.PoE2Workshop.copyRaw(txt, label); return; }
    if (!txt) { CTX.toast(`暂无可复制的${label}`); return; }
    try {
      await navigator.clipboard.writeText(txt);
      CTX.toast(`已复制${label}`);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = txt;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      CTX.toast(`已复制${label}`);
    }
  }

  function copyEditorCode() {
    const ta = document.getElementById("fp-code-editor");
    const txt = ta ? ta.value : (CTX.getLastRes()?.filter_text || "");
    copyRawFallback(txt, "过滤器源码");
  }

  async function runLint(showToast = true) {
    const ta = document.getElementById("fp-code-editor");
    const raw = ta ? ta.value : (UI.codeDirty ? UI.codeDraft : (getFilter().raw_override_text || CTX.getLastRes()?.filter_text || ""));
    if (!raw.trim()) return;
    UI.lintBusy = true;
    try {
      const res = await getAdapter().lint(raw, getFilter().server_lang);
      UI.lintRes = res;
      if (showToast) {
        CTX.toast(res.error_count > 0 ? `检出 ${res.error_count} 处报错，可点击「一键自动修复」` : "✅ 官方白名单校验 0 报错！");
      }
    } catch (e) {
      if (showToast) CTX.toast("校验失败：" + (e.message || e));
    } finally {
      UI.lintBusy = false;
      renderProWorkspace();
    }
  }

  function applyLintAutofix() {
    if (!UI.lintRes?.fixed_text) return;
    const f = getFilter();
    f.raw_override_text = UI.lintRes.fixed_text;
    UI.codeDraft = UI.lintRes.fixed_text;
    UI.codeDirty = false;
    CTX.saveState();
    runLint(false);
    runSandboxSimulation(UI.lintRes.fixed_text);
    CTX.toast("✨ 已一键修复全部白名单与语法问题！");
  }

  function jumpToCodeLine(lineNo) {
    if (UI.proTab !== "code") {
      UI.proTab = "code";
      renderProWorkspace();
    }
    setTimeout(() => {
      const ta = document.getElementById("fp-code-editor");
      if (!ta) return;
      const lines = ta.value.split("\n");
      const targetIdx = Math.max(0, Math.min(lines.length - 1, Number(lineNo) - 1));
      let pos = 0;
      for (let i = 0; i < targetIdx; i++) pos += lines[i].length + 1;
      ta.focus();
      ta.setSelectionRange(pos, pos + lines[targetIdx].length);
      ta.scrollTop = Math.max(0, (targetIdx - 4) * 18.6);
    }, 30);
  }

  /* ==================== 右侧吸顶：互动掉落沙盒、命中溯源器与导出/直装 ==================== */
  function renderSandboxColumn() {
    const col = document.getElementById("fp-sandbox-col");
    if (!col) return;
    const f = getFilter();
    const res = CTX.getLastRes();
    const sim = UI.sandboxRes || res?.sandbox;
    const drops = sim?.results || [];
    const shownList = UI.showHiddenDrops ? drops : drops.filter(d => d.visible);
    if (!UI.selectedDropId && drops.length) UI.selectedDropId = drops[0].id;
    const selDrop = drops.find(d => d.id === UI.selectedDropId) || drops[0] || null;
    const desktop = isDesktopMode();

    const pillsHtml = shownList.map(d => {
      const st = d.style || {};
      const beamCol = String(st.beam || "").split(/\s+/)[0];
      const beamHex = BEAM_HEX[beamCol] || "";
      const iconParts = String(st.icon || "").trim().split(/\s+/);
      const iconGlyph = iconParts.length >= 3 ? (ICON_GLYPH[iconParts[2]] || "◆") : "";
      const iconColor = iconParts.length >= 2 ? (BEAM_HEX[iconParts[1]] || "#f2ce84") : "#f2ce84";
      const fontPx = Math.max(11, Math.min(19, Math.round((Number(st.size) || 34) * 0.42)));
      const glow = d.visible && beamHex ? `0 0 16px ${beamHex}44, 0 -8px 20px ${beamHex}2e` : "0 3px 10px rgba(0,0,0,0.55)";
      const dropTitle = d.label_cn || d.label || d.name_cn || "未知物品";
      return `
        <button type="button" class="fp-drop-pill ${d.visible ? "" : "is-hidden"} ${selDrop && selDrop.id === d.id ? "selected" : ""}"
                style="color:${rgbaToCss(st.text)};background:${rgbaToCss(st.bg)};border:2px solid ${rgbaToCss(st.border, "rgba(216,168,90,0.45)")};font-size:${fontPx}px;box-shadow:${glow}"
                onclick="PoE2FilterPro.selectSandboxDrop('${esc(d.id)}')"
                title="点击查看命中规则溯源与穿透叠加链">
          ${d.visible && beamHex ? `<span class="fp-beam-bar" style="background:${beamHex};color:${beamHex}"></span>` : ""}
          ${d.visible && iconGlyph ? `<span class="fp-icon-glyph" style="color:${iconColor}">${iconGlyph}</span>` : ""}
          <span>${esc(dropTitle)}</span>
        </button>
      `;
    }).join("") || `<div style="color:var(--muted);font-size:12px;padding:30px">正在执行掉落规则沙盒模拟…</div>`;

    let tracerHtml = "";
    if (selDrop) {
      const chain = selDrop.trace_chain || [];
      const verdict = selDrop.action === "Hide"
        ? `<span class="wk-tag wk-tag-danger">🚫 已被隐藏屏蔽</span>`
        : selDrop.action === "Minimal"
          ? `<span class="wk-tag wk-tag-cyan">👁 极简模式显示</span>`
          : `<span class="wk-tag wk-tag-safe">✅ 命中高亮显示</span>`;
      const selTitle = selDrop.label_cn || selDrop.label || selDrop.name_cn || "未知物品";
      const rarCn = selDrop.rarity_cn || RARITY_CN[selDrop.rarity] || "普通";
      tracerHtml = `
        <div class="fp-tracer-box">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
            <div style="font-size:12.5px;font-weight:700;color:var(--gold-strong)">🔍 规则命中溯源：${esc(selTitle)}</div>
            <div style="display:flex;gap:5px;align-items:center">
              ${verdict}
              ${selDrop.matched_rule ? `<button type="button" class="fp-mini-btn" onclick="PoE2FilterPro.jumpToCodeLine(${selDrop.matched_rule.line_no})">跳到第 ${selDrop.matched_rule.line_no} 行</button>` : ""}
            </div>
          </div>
          <div style="font-size:11px;color:var(--dim);margin-top:3px">
            稀有度：${esc(rarCn)} · 物等 ${selDrop.ilvl}${selDrop.unid_tier ? ` · 未鉴定 ${selDrop.unid_tier} 阶` : ""}${selDrop.waystone_tier ? ` · 引路石 ${selDrop.waystone_tier} 阶` : ""}${selDrop.custom_sound ? ` · 🔊 自定义语音` : ""}
          </div>
          ${chain.length ? chain.map((step, sIdx) => `
            <div class="fp-trace-step ${step.continue_flow ? "is-continue" : ""} ${step.action === "Hide" ? "is-hide" : ""}">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span><strong>#${sIdx + 1} ${esc(step.action_cn || ACTION_CN[step.action] || "显示")}</strong> · ${esc(step.comment)} ${step.continue_flow ? `<span class="fp-continue-badge">穿透叠加</span>` : ""}</span>
                <span class="mono-num" style="color:var(--dim)">第 ${step.line_no} 行</span>
              </div>
              <pre class="fp-trace-raw">${esc(step.raw_preview)}</pre>
            </div>
          `).join("") : `<div style="font-size:11.5px;color:var(--dim);margin-top:6px">未命中任何显式规则，按游戏默认白色样式显示。</div>`}
        </div>
      `;
    }

    const exportActionCard = desktop ? `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">一键直装游戏目录与热重载</div>
          <span class="mono-num" style="font-size:11.5px;color:var(--muted)">${res?.line_count || 0} 行</span>
        </div>
        <div class="wk-field" style="margin-bottom:8px">
          <label><span>保存文件名</span></label>
          <input class="wk-input" value="${esc(f.filter_name)}" oninput="PoE2FilterPro.updateFilterField('filter_name',this.value,false)">
        </div>
        <button type="button" class="btn btn-primary" style="width:100%;padding:10px 12px;font-size:13.5px" ${UI.installBusy ? "disabled" : ""} onclick="PoE2FilterPro.applyDesktopInstall(true)">
          ${UI.installBusy ? "⏳ 正在编译装入与合成语音…" : "⚡ 一键装入游戏并热重载 (F6)"}
        </button>
        <div style="display:flex;gap:7px;margin-top:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-gold-outline" style="flex:1;padding:6px 10px" onclick="PoE2FilterPro.saveCurrentCloudPreset()">☁️ 存云端同步</button>
          <button type="button" class="btn" style="padding:6px 10px" onclick="PoE2FilterPro.openDesktopFilterFolder()">📂 打开过滤目录</button>
        </div>
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">本机已安装过滤器管理（${UI.installedFilters.length} 份）</div>
          <button type="button" class="fp-mini-btn" onclick="PoE2FilterPro.refreshInstalledFilters()">↻ 刷新</button>
        </div>
        ${UI.installedFilters.length ? `
          <div class="fp-installed-list">
            ${UI.installedFilters.map(item => `
              <div class="fp-installed-row">
                <div style="min-width:0;flex:1">
                  <div style="font-weight:600;color:var(--text);white-space:nowrap;overflow:hidden;text-overflow:ellipsis" title="${esc(item.name)}">${esc(item.name)}</div>
                  <div style="font-size:10.5px;color:var(--dim)">${esc(item.size_kb)} KB · ${esc(item.updated_at || "")}</div>
                </div>
                <div style="display:flex;gap:4px;flex-shrink:0">
                  <button type="button" class="fp-mini-btn" title="载入到编辑器修改" onclick="PoE2FilterPro.loadInstalledForEdit('${esc(item.name)}')">编辑</button>
                  <button type="button" class="fp-mini-btn" title="一键备份并转换为显价补丁防冲突格式" onclick="PoE2FilterPro.convertInstalledForPricePatch('${esc(item.name)}')">显价兼容</button>
                  <button type="button" class="fp-mini-btn danger" title="移除此过滤文件" onclick="PoE2FilterPro.removeInstalledFilter('${esc(item.name)}')">✕</button>
                </div>
              </div>
            `).join("")}
          </div>
        ` : `<div style="font-size:12px;color:var(--dim)">游戏过滤目录暂未发现已安装的过滤器，点击上方金色按钮即可一键装入！</div>`}
      </div>
    ` : `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">导出与桌面悬浮助手直装</div>
          <span class="mono-num" style="font-size:11.5px;color:var(--muted)">${res?.line_count || 0} 行</span>
        </div>
        <div class="wk-field" style="margin-bottom:8px">
          <label><span>导出文件名</span></label>
          <input class="wk-input" value="${esc(f.filter_name)}" oninput="PoE2FilterPro.updateFilterField('filter_name',this.value,false)">
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
          <button type="button" class="btn btn-primary" style="padding:9px 10px" onclick="PoE2Workshop.exportFilter('zip')">📦 一键安装包（含语音）</button>
          <button type="button" class="btn btn-gold-outline" style="padding:9px 10px" onclick="PoE2Workshop.exportFilter('filter')">⬇ 仅下载过滤文件</button>
        </div>
        <div style="display:flex;gap:7px;margin-top:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-gold-outline" style="flex:1;padding:6px 10px" onclick="PoE2FilterPro.saveCurrentCloudPreset()">☁️ 保存到云端（桌面同步）</button>
          <button type="button" class="btn" style="padding:6px 10px" onclick="PoE2FilterPro.openShareDialog()">🔗 分享短链</button>
        </div>
      </div>
    `;

    col.innerHTML = `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">互动掉落沙盒与命中溯源器</div>
          <span class="mono-num" style="font-size:11.5px;color:var(--muted)">
            显 ${sim?.shown_count ?? 0} / 隐 ${sim?.hidden_count ?? 0} · ${sim?.total_rules ?? 0} 条规则
          </span>
        </div>

        <div class="fp-area-bar" role="group" aria-label="测试地图区域等级">
          ${AREA_PRESETS.map(ap => `
            <button type="button" class="fp-area-pill ${Number(f.sandbox_area_level || 79) === ap.lv ? "active" : ""}"
                    onclick="PoE2FilterPro.setSandboxArea(${ap.lv})">${esc(ap.label)}</button>
          `).join("")}
        </div>

        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
          <label class="wk-check" style="font-size:11.5px">
            <input type="checkbox" ${UI.showHiddenDrops ? "checked" : ""} onchange="PoE2FilterPro.toggleShowHidden(this.checked)">
            <span>透视已隐藏的物品（点击查看被哪条规则屏蔽）</span>
          </label>
          <div style="display:flex;gap:5px;flex-wrap:wrap">
            ${desktop ? `<button type="button" class="btn btn-gold-outline" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.testFromGameClipboard()">📋 从游戏剪贴板实测装备</button>` : ""}
            <button type="button" class="btn ${desktop ? "" : "btn-gold-outline"}" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.togglePasteBox()">
              ${desktop ? "📝 手动粘贴" : "📋 粘贴游戏装备实测"}
            </button>
          </div>
        </div>

        ${UI.pasteOpen ? `
          <div class="fp-paste-box">
            <textarea id="fp-paste-ta" class="wk-textarea" rows="3" style="font-family:var(--font-mono);font-size:11.5px" placeholder="在游戏中把鼠标停在任意装备上复制，粘贴到这里点「解析并扔进沙盒」…">${esc(UI.pasteText)}</textarea>
            <div style="display:flex;justify-content:flex-end;gap:6px;margin-top:6px">
              <button type="button" class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.togglePasteBox()">取消</button>
              <button type="button" class="btn btn-primary" style="padding:3px 10px;font-size:11.5px" ${UI.pasteBusy ? "disabled" : ""} onclick="PoE2FilterPro.submitPastedDrop()">
                ${UI.pasteBusy ? "解析中…" : "🎯 解析并扔进沙盒"}
              </button>
            </div>
          </div>
        ` : ""}

        <div class="fp-sandbox-arena" id="fp-sandbox-arena">${pillsHtml}</div>
        ${tracerHtml}
      </div>

      ${exportActionCard}
    `;
  }

  function selectSandboxDrop(dropId) {
    UI.selectedDropId = dropId;
    const sim = UI.sandboxRes || CTX.getLastRes()?.sandbox;
    const d = (sim?.results || []).find(x => x.id === dropId);
    if (d && d.visible) {
      const snd = String(d.style?.sound || "").split(/\s+/)[0];
      if (snd) playBuiltinSound(snd);
    }
    renderSandboxColumn();
  }

  function toggleShowHidden(checked) {
    UI.showHiddenDrops = checked;
    renderSandboxColumn();
  }

  function setSandboxArea(lv) {
    const f = getFilter();
    f.sandbox_area_level = lv;
    CTX.saveState();
    const txt = (f.raw_override_text || "").trim() || CTX.getLastRes()?.filter_text || "";
    runSandboxSimulation(txt);
    renderSandboxColumn();
  }

  function togglePasteBox() {
    UI.pasteOpen = !UI.pasteOpen;
    renderSandboxColumn();
  }

  async function testFromGameClipboard() {
    try {
      const raw = String((await getAdapter().getClipboardText()) || "").trim();
      if (raw.length < 4) {
        CTX.toast("剪贴板里还没有游戏装备文本，请先在游戏中悬停物品按复制键后再点！");
        return;
      }
      UI.pasteText = raw;
      await _parseAndSimulateDrop(raw);
    } catch (e) {
      CTX.toast("读取剪贴板失败：" + (e.message || e));
    }
  }

  async function submitPastedDrop() {
    const ta = document.getElementById("fp-paste-ta");
    const raw = (ta ? ta.value : UI.pasteText).trim();
    if (raw.length < 4) { CTX.toast("请先粘贴游戏内复制的装备文本"); return; }
    UI.pasteText = raw;
    await _parseAndSimulateDrop(raw);
  }

  async function _parseAndSimulateDrop(raw) {
    UI.pasteBusy = true;
    renderSandboxColumn();
    try {
      const f = getFilter();
      const res = await getAdapter().parseDrop(raw, f.server_lang);
      if (!res?.ok || !res.drop) throw new Error(res?.error || "未能解析装备文本");
      UI.customSandboxDrops = [res.drop, ...UI.customSandboxDrops.filter(x => x.id !== res.drop.id)].slice(0, 6);
      UI.selectedDropId = res.drop.id;
      UI.pasteOpen = false;
      UI.pasteText = "";
      const txt = (f.raw_override_text || "").trim() || CTX.getLastRes()?.filter_text || "";
      await runSandboxSimulation(txt);
      CTX.toast(`🎯 已将「${res.drop.name_cn || res.drop.name_en}」投入沙盒并定位命中规则！`);
    } catch (e) {
      CTX.toast("解析失败：" + (e.message || e));
    } finally {
      UI.pasteBusy = false;
      renderSandboxColumn();
    }
  }

  async function runSandboxSimulation(filterText) {
    if (!filterText) return;
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const drops = [...UI.customSandboxDrops, ...(cat.sandbox_defaults || [])];
    try {
      const res = await getAdapter().simulate(filterText, drops, Number(f.sandbox_area_level || 79), f.server_lang);
      if (res && res.ok) {
        UI.sandboxRes = res;
        renderSandboxColumn();
      }
    } catch {}
  }

  /* ==================== 桌面端专属动作（一键直装 / 过滤列表 / 显价转换） ==================== */
  async function applyDesktopInstall(autoReload = true) {
    const ad = getAdapter();
    if (typeof ad.applyInstall !== "function") return;
    UI.installBusy = true;
    renderSandboxColumn();
    try {
      const res = await ad.applyInstall(buildPayload(getFilter()), Boolean(autoReload));
      if (res?.ok) {
        if (Array.isArray(res.filters)) UI.installedFilters = res.filters;
        CTX.toast(res.message || "⚡ 已装入游戏过滤目录！");
      } else {
        CTX.toast(res?.error || "装入过滤器失败");
      }
    } catch (e) {
      CTX.toast("装入失败：" + (e.message || e));
    } finally {
      UI.installBusy = false;
      renderSandboxColumn();
    }
  }

  async function refreshInstalledFilters() {
    const ad = getAdapter();
    if (typeof ad.loadInstalled !== "function") return;
    try {
      const res = await ad.loadInstalled();
      UI.installedFilters = Array.isArray(res) ? res : (Array.isArray(res?.filters) ? res.filters : []);
      renderSandboxColumn();
    } catch {}
  }

  async function loadInstalledForEdit(filename) {
    const ad = getAdapter();
    if (typeof ad.readInstalled !== "function") return;
    try {
      const res = await ad.readInstalled(filename);
      if (!res?.ok) { CTX.toast(res?.error || "读取过滤文件失败"); return; }
      const f = getFilter();
      f.filter_name = res.filter_name || filename.replace(/\.filter$/i, "");
      if (Array.isArray(res.rules) && res.rules.length) {
        f.custom_rules = res.rules.slice(0, 80);
      }
      f.raw_override_text = res.raw_text || "";
      UI.codeDraft = res.raw_text || "";
      UI.codeDirty = false;
      UI.proTab = "code";
      CTX.saveState();
      renderProWorkspace();
      runSandboxSimulation(f.raw_override_text);
      runLint(false);
      CTX.toast(`已载入「${filename}」（共解析 ${res.rule_count || 0} 条规则），可直接修改后一键装入！`);
    } catch (e) {
      CTX.toast("载入失败：" + (e.message || e));
    }
  }

  async function convertInstalledForPricePatch(filename) {
    const ad = getAdapter();
    if (typeof ad.convertInstalled !== "function") return;
    try {
      const res = await ad.convertInstalled(filename);
      if (res?.ok) {
        if (Array.isArray(res.filters)) UI.installedFilters = res.filters;
        renderSandboxColumn();
        CTX.toast(res.message || `已转换「${filename}」为显价补丁防冲突格式！`);
      } else {
        CTX.toast(res?.error || "转换失败");
      }
    } catch (e) {
      CTX.toast("转换失败：" + (e.message || e));
    }
  }

  async function removeInstalledFilter(filename) {
    const ad = getAdapter();
    if (typeof ad.deleteInstalled !== "function") return;
    try {
      const res = await ad.deleteInstalled(filename);
      if (res?.ok) {
        if (Array.isArray(res.filters)) UI.installedFilters = res.filters;
        else UI.installedFilters = UI.installedFilters.filter(x => x.name !== filename);
        renderSandboxColumn();
        CTX.toast(res.message || `已移除「${filename}」`);
      } else {
        CTX.toast(res?.error || "移除失败");
      }
    } catch (e) {
      CTX.toast("移除失败：" + (e.message || e));
    }
  }

  async function openDesktopFilterFolder() {
    const ad = getAdapter();
    if (typeof ad.openFilterFolder === "function") {
      try { await ad.openFilterFolder(); } catch {}
    }
  }

  /* ==================== 云端多方案与分享短链弹窗 ==================== */
  async function fetchCloudPresets() {
    try {
      const res = await getAdapter().loadCloudList();
      if (res?.ok && Array.isArray(res.presets)) {
        UI.cloudPresets = res.presets.slice(0, 6);
        UI.activePresetId = res.active_preset_id || (res.presets[0]?.id || "");
        if (document.getElementById("fp-preset-sel")) renderRoot();
      }
    } catch {}
  }

  async function saveCurrentCloudPreset() {
    if (!isDesktopMode() && (typeof CURRENT_USER === "undefined" || !CURRENT_USER)) {
      CTX.toast("免费注册或登录流放实验室账号，即可保存多套云端过滤方案并在桌面助手一键同步！");
      if (typeof openAuthModal === "function") openAuthModal("register");
      return;
    }
    const f = buildPayload(getFilter());
    delete f.uploaded_sounds;
    const pName = (f.filter_name || "我的过滤方案").trim().slice(0, 36);
    const existing = UI.cloudPresets.find(p => p.name === pName);
    const pid = existing ? existing.id : ("fp_" + Date.now());
    const entry = { id: pid, name: pName, server_lang: f.server_lang, strictness: f.strictness, config: f };
    UI.cloudPresets = [entry, ...UI.cloudPresets.filter(p => p.id !== pid)].slice(0, 6);
    UI.activePresetId = pid;

    const vaultPayload = Object.assign({}, f, {
      presets: UI.cloudPresets,
      active_preset_id: pid,
    });
    try {
      const res = await getAdapter().saveCloud(vaultPayload);
      if (res && res.ok === false) throw new Error(res.error || "保存失败");
      renderRoot();
      CTX.toast(`☁️ 已保存云端方案「${pName}」（共 ${UI.cloudPresets.length}/6 套，双端可一键同步）`);
    } catch (e) {
      CTX.toast("云端保存失败：" + (e.message || e));
    }
  }

  function loadCloudPreset(pid) {
    if (!pid) return;
    const found = UI.cloudPresets.find(p => p.id === pid);
    if (!found || !found.config) return;
    UI.activePresetId = pid;
    const st = CTX.getState();
    st.filter = ensureProDefaults(Object.assign(structuredClone(st.filter), structuredClone(found.config)));
    UI.codeDirty = false;
    UI.lintRes = null;
    CTX.saveState();
    renderRoot();
    CTX.refreshNow();
    CTX.toast(`已切换至云端方案「${found.name}」`);
  }

  function ensureShareDialog() {
    let dlg = document.getElementById("fp-share-dialog");
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.id = "fp-share-dialog";
    dlg.className = "fp-share-dialog";
    dlg.innerHTML = `
      <div class="p2l-dialog-hdr" style="display:flex;justify-content:space-between;align-items:center;padding:14px 18px;border-bottom:1px solid var(--border)">
        <strong style="color:var(--gold-strong);font-size:14.5px">🔗 生成过滤方案分享短链</strong>
        <button type="button" class="btn" style="padding:3px 9px" onclick="document.getElementById('fp-share-dialog').close()">✕</button>
      </div>
      <div id="fp-share-body" style="padding:16px 18px;display:flex;flex-direction:column;gap:10px"></div>
    `;
    dlg.addEventListener("click", ev => { if (ev.target === dlg) dlg.close(); });
    document.body.appendChild(dlg);
    return dlg;
  }

  function openShareDialog() {
    if (!isDesktopMode() && (typeof CURRENT_USER === "undefined" || !CURRENT_USER)) {
      CTX.toast("免费登录后即可一键生成过滤方案分享短链发给好友抄作业！");
      if (typeof openAuthModal === "function") openAuthModal("register");
      return;
    }
    const f = getFilter();
    const dlg = ensureShareDialog();
    const body = dlg.querySelector("#fp-share-body");
    body.innerHTML = `
      <div class="wk-field">
        <label><span>分享标题</span></label>
        <input id="fp-sh-title" class="wk-input" value="${esc(f.filter_name || "流放之路 2 自用过滤方案")}" maxlength="120">
      </div>
      <div class="wk-field">
        <label><span>简短说明（可选）</span></label>
        <input id="fp-sh-desc" class="wk-input" placeholder="例如：适合 15 阶弓箭速刷，含未鉴定 4–5 阶高亮与中文语音" maxlength="300">
      </div>
      <div id="fp-sh-res"></div>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:4px">
        <button type="button" class="btn" onclick="document.getElementById('fp-share-dialog').close()">关闭</button>
        <button type="button" class="btn btn-primary" id="fp-sh-submit" onclick="PoE2FilterPro.submitShareFilter()">生成分享短链</button>
      </div>
    `;
    if (typeof dlg.showModal === "function") dlg.showModal();
  }

  async function submitShareFilter() {
    const title = (document.getElementById("fp-sh-title")?.value || "").trim();
    const desc = (document.getElementById("fp-sh-desc")?.value || "").trim();
    if (title.length < 2) { CTX.toast("请填写分享标题"); return; }
    const btn = document.getElementById("fp-sh-submit");
    if (btn) { btn.disabled = true; btn.textContent = "生成中…"; }
    try {
      const snap = buildPayload(getFilter());
      delete snap.uploaded_sounds;
      const data = await getAdapter().sharePreset({ title, description: desc, filter_config: snap });
      if (!data?.ok) throw new Error(data?.detail || data?.error || "分享失败");
      const resBox = document.getElementById("fp-sh-res");
      if (resBox) {
        resBox.innerHTML = `
          <div style="padding:10px 12px;border-radius:8px;background:rgba(101,202,138,0.12);border:1px solid rgba(101,202,138,0.42)">
            <div style="font-size:12.5px;color:#8be8af;font-weight:700;margin-bottom:6px">✅ 短链已生成！好友点开即可一键导入过滤工坊：</div>
            <div style="display:flex;gap:6px">
              <input class="wk-input" readonly value="${esc(data.import_url)}" onclick="this.select()">
              <button type="button" class="btn btn-primary" onclick="PoE2FilterPro.copyRawText('${esc(data.import_url)}','分享链接')">复制</button>
            </div>
          </div>
        `;
      }
      copyRawFallback(data.import_url, "分享链接");
    } catch (e) {
      CTX.toast("分享失败：" + (e.message || e));
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "重新生成"; }
    }
  }

  async function importSharedFilterById(shareId) {
    if (!shareId) return;
    try {
      const resp = await fetch(`/api/workshop/filter/share/${encodeURIComponent(shareId)}`);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok || !data.filter_config) {
        CTX.toast(data.detail || "未找到该分享过滤方案");
        return;
      }
      const st = CTX.getState();
      st.filter = ensureProDefaults(Object.assign(structuredClone(st.filter), data.filter_config));
      UI.mode = "pro";
      UI.proTab = "rules";
      UI.codeDirty = false;
      UI.lintRes = null;
      CTX.saveState();
      renderRoot();
      await CTX.refreshNow();
      CTX.toast(`✅ 已成功导入「${data.title || shareId}」（作者：${data.author || "流放者"}）！`);
    } catch (e) {
      CTX.toast("导入分享方案失败：" + (e.message || e));
    }
  }

  function onPreviewUpdated(res) {
    if (!res) return;
    if (!UI.codeDirty && !(getFilter().raw_override_text || "").trim()) {
      UI.codeDraft = res.filter_text || "";
    }
    if (res.lint && !(getFilter().raw_override_text || "").trim()) {
      UI.lintRes = res.lint;
    }
    if (UI.customSandboxDrops.length || (getFilter().raw_override_text || "").trim()) {
      const txt = (getFilter().raw_override_text || "").trim() || res.filter_text || "";
      runSandboxSimulation(txt);
    } else if (res.sandbox) {
      UI.sandboxRes = res.sandbox;
    }
    if (UI.mode === "pro" && document.getElementById("fp-pro-host")) {
      renderSandboxColumn();
      if (UI.proTab === "code" && !UI.codeDirty) {
        renderActiveProTab();
      }
    }
  }

  /* ==================== 桌面端独立挂载入口（供 overlay_desktop/ui/app.js 一行接入） ==================== */
  async function mountDesktop(containerEl, opts = {}) {
    if (!containerEl) return;
    UI.desktopMountEl = containerEl;
    containerEl.classList.add("fp-desktop-shell");
    UI.mode = "pro";
    const LS_DESK_KEY = "poe2lab_desktop_filter_pro_v1";

    let deskCatalog = null;
    let deskLastRes = null;
    let deskTimer = null;

    const defaultDeskFilter = {
      filter_name: "PoE2Lab_1.0_Custom",
      strictness: 2,
      server_lang: "global_en",
      theme: "sanctum_gold",
      use_live_market: true,
      enable_price_voice: false,
      compat_price_patch: false,
      min_waystone_tier: 5,
      min_skill_gem_level: 14,
      min_base_ilvl: 78,
      min_gold: 250,
      show_salvage: true,
      show_scrolls: false,
      show_rare_jewelry: true,
      build_archetype: "ranger_bow",
      workbench_class: "",
      highlight_bases: [],
      custom_sounds: {},
      voice_lines: {},
      uploaded_sounds: [],
      sound_volume: 260,
      style_overrides: {},
      item_tier_overrides: {},
      tier_thresholds: { t00_div: 5.0, t0_div: 0.95, t1_div: 0.2, t2_ex: 10.0, hide_below_ex: 0.0 },
      unid_tier_rules: { enabled: true, min_tier: 4, classes: [] },
      sandbox_area_level: 79,
      raw_override_text: "",
      custom_rules: [],
    };

    let deskState = { filter: structuredClone(defaultDeskFilter) };
    try {
      const saved = JSON.parse(localStorage.getItem(LS_DESK_KEY) || "null");
      if (saved && typeof saved === "object") {
        deskState.filter = ensureProDefaults(Object.assign(structuredClone(defaultDeskFilter), saved));
      }
    } catch {}

    const saveDesk = () => {
      try {
        const cp = structuredClone(deskState.filter);
        cp.uploaded_sounds = [];
        localStorage.setItem(LS_DESK_KEY, JSON.stringify(cp));
      } catch {}
    };

    const toastFn = typeof opts.toast === "function" ? opts.toast : (msg => {
      if (typeof window.showToast === "function") window.showToast(msg);
    });

    const refreshDesk = async () => {
      try {
        const res = await getAdapter().preview(buildPayload(deskState.filter));
        if (res && res.ok) {
          deskLastRes = res;
          onPreviewUpdated(res);
        }
      } catch {}
    };

    init({
      getState: () => deskState,
      getCatalog: () => deskCatalog,
      getLastRes: () => deskLastRes,
      saveState: saveDesk,
      scheduleRefresh: () => { clearTimeout(deskTimer); deskTimer = setTimeout(refreshDesk, 160); },
      refreshNow: refreshDesk,
      exportFilter: () => applyDesktopInstall(true),
      toast: toastFn,
      renderQuick: null,
    });

    containerEl.innerHTML = `<div style="padding:30px;text-align:center;color:var(--muted)">正在加载离线专业过滤词库与本机环境检测…</div>`;
    try {
      const ad = getAdapter();
      deskCatalog = await ad.getCatalog();
      if (deskCatalog?.env) UI.desktopEnv = deskCatalog.env;
      else if (typeof ad.detectEnv === "function") UI.desktopEnv = await ad.detectEnv();

      if (Array.isArray(deskCatalog?.installed_filters)) UI.installedFilters = deskCatalog.installed_filters;
      else if (typeof ad.loadInstalled === "function") {
        const inst = await ad.loadInstalled();
        UI.installedFilters = Array.isArray(inst) ? inst : (inst?.filters || []);
      }

      // 首次无本地存档时，按客户端自动探测结果初始化语系与显价补丁防冲突开关
      if (!localStorage.getItem(LS_DESK_KEY) && UI.desktopEnv) {
        deskState.filter.server_lang = UI.desktopEnv.recommended_server_lang || "global_en";
        deskState.filter.compat_price_patch = Boolean(UI.desktopEnv.recommended_compat_price_patch);
        deskState.filter.unid_tier_rules._compat_price_patch = deskState.filter.compat_price_patch;
      }

      renderRoot();
      await refreshDesk();
    } catch (e) {
      containerEl.innerHTML = `<div style="padding:28px;text-align:center;color:#ffa3ab">离线过滤工坊初始化失败：${esc(e.message || e)}</div>`;
    }
  }

  window.PoE2FilterPro = {
    init,
    mountDesktop,
    renderRoot,
    onPreviewUpdated,
    setMode,
    setProTab,
    updateFilterField,
    updateStrictness,
    applyScenePreset,
    toggleCompatPricePatch,
    applyEnvRecommendation,
    setThreshold,
    resetThresholds,
    clearTierOverrides,
    setTierSearch,
    setTierCategory,
    moveItemTier,
    resetItemTier,
    onTierDragStart,
    onTierDragEnd,
    onTierDragOver,
    onTierDragLeave,
    onTierDrop,
    addProRule,
    addQuickTemplateRule,
    importLocalFilterFile,
    toggleRuleOpen,
    setRuleField,
    setRuleVoiceOrSound,
    setRuleRawConds,
    setRuleBuilder,
    toggleRuleArray,
    setRuleExplicitMods,
    setRuleStyle,
    setRuleRgba,
    setRulePickerSearch,
    moveRule,
    dupRule,
    delRule,
    onRuleDragStart,
    onRuleDragOver,
    onRuleDragLeave,
    onRuleDrop,
    onRuleDragEnd,
    setUnidField,
    setUnidScope,
    setAiInput,
    pickAiPrompt,
    generateAiRule,
    setVoiceLine,
    fillDefaultVoices,
    clearAllVoices,
    speakChinese,
    playBuiltinSound,
    handleUploadSounds,
    playUploadedSound,
    bindUploadedToTier,
    removeUploadedSound,
    onCodeInput,
    onCodeKeydown,
    applyCodeOverride,
    clearCodeOverride,
    syncCodeFromVisual,
    copyEditorCode,
    copyRawText: copyRawFallback,
    runLint,
    applyLintAutofix,
    jumpToCodeLine,
    selectSandboxDrop,
    toggleShowHidden,
    setSandboxArea,
    togglePasteBox,
    testFromGameClipboard,
    submitPastedDrop,
    applyDesktopInstall,
    refreshInstalledFilters,
    loadInstalledForEdit,
    convertInstalledForPricePatch,
    removeInstalledFilter,
    openDesktopFilterFolder,
    fetchCloudPresets,
    saveCurrentCloudPreset,
    loadCloudPreset,
    openShareDialog,
    submitShareFilter,
    importSharedFilterById,
  };
})();
