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

  const FONT_SIZE_PRESETS = {
    standard: { preset: "standard", label: "标准原尺寸", offset: 0, min_show_size: 26, high_min_size: 40 },
    comfort: { preset: "comfort", label: "舒适加大", offset: 4, min_show_size: 36, high_min_size: 43 },
    elder: { preset: "elder", label: "老人护眼超大框", offset: 8, min_show_size: 42, high_min_size: 45 },
  };

  function normalizeFontSizeCfg(raw) {
    const std = FONT_SIZE_PRESETS.standard;
    if (!raw || typeof raw !== "object") {
      return Object.assign({}, std, { active: false });
    }
    const presetRaw = String(raw.preset || "standard").trim().toLowerCase();
    const basePreset = FONT_SIZE_PRESETS[presetRaw] || std;
    const clampInt = (v, defV, lo, hi) => {
      if (v === undefined || v === null || v === "") return defV;
      const n = Number(v);
      if (!Number.isFinite(n)) return defV;
      return Math.max(lo, Math.min(hi, Math.round(n)));
    };
    const offset = clampInt(raw.offset, basePreset.offset, -6, 12);
    const minShow = clampInt(raw.min_show_size, basePreset.min_show_size, 18, 45);
    const highMin = clampInt(raw.high_min_size, basePreset.high_min_size, 34, 45);
    const isStd = offset === std.offset && minShow === std.min_show_size && highMin === std.high_min_size;
    let preset = "custom";
    let label = "自定义尺寸";
    let active = true;
    if (isStd) {
      preset = "standard";
      label = std.label;
      active = false;
    } else if (
      offset === FONT_SIZE_PRESETS.comfort.offset &&
      minShow === FONT_SIZE_PRESETS.comfort.min_show_size &&
      highMin === FONT_SIZE_PRESETS.comfort.high_min_size
    ) {
      preset = "comfort";
      label = FONT_SIZE_PRESETS.comfort.label;
    } else if (
      offset === FONT_SIZE_PRESETS.elder.offset &&
      minShow === FONT_SIZE_PRESETS.elder.min_show_size &&
      highMin === FONT_SIZE_PRESETS.elder.high_min_size
    ) {
      preset = "elder";
      label = FONT_SIZE_PRESETS.elder.label;
    }
    return {
      preset,
      label,
      offset,
      min_show_size: minShow,
      high_min_size: highMin,
      active,
    };
  }

  function computeScaledFontSize(baseSize, highTier, fsCfg) {
    const cfg = normalizeFontSizeCfg(fsCfg);
    const base = Math.max(18, Math.min(45, Math.round(Number(baseSize) || 32)));
    if (!cfg.active) return base;
    const scaled = base + cfg.offset;
    const floorSz = highTier ? Math.max(cfg.min_show_size, cfg.high_min_size) : cfg.min_show_size;
    return Math.max(18, Math.min(45, Math.max(scaled, floorSz)));
  }

  function formatFontSizeStatusText(fsCfg) {
    const cfg = normalizeFontSizeCfg(fsCfg);
    if (!cfg.active) return "标准原尺寸 · 保持主题原字号";
    const offStr = cfg.offset > 0 ? `+${cfg.offset}` : `${cfg.offset}`;
    return `${cfg.label} · 偏移 ${offStr} · 小件≥${cfg.min_show_size} · 大货≥${cfg.high_min_size}`;
  }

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
    { key: "gem", label: "高阶技能 / 精魂宝石", defText: "高阶技能宝石" },
    { key: "unid_hi", label: "高阶未鉴定装备（4–5 阶）", defText: "高阶未鉴定极品" },
    { key: "build_base", label: "流派专属做装底材", defText: "极品做装底材" },
  ];

  const WEAPON_CATS = new Set([
    "弓类", "战弩", "法杖", "长杖", "节杖", "细杖", "权杖", "匕首",
    "单手剑", "双手剑", "单手锤", "双手锤", "单手斧", "双手斧",
    "爪类", "连枷", "战矛", "陷阱", "魔符",
  ]);
  const ARMOUR_CATS = new Set([
    "护甲", "头盔", "手套", "鞋子", "盾牌", "塔盾", "纹章盾", "圆盾", "轻盾", "法器",
  ]);
  const ACCESSORY_CATS = new Set([
    "项链", "戒指", "腰带", "箭袋", "咒符", "生命药剂", "魔力药剂", "珠宝",
  ]);
  const CLASS_EN_TO_BASE_CATS = {
    "Body Armours": ["护甲"],
    "Helmets": ["头盔"],
    "Gloves": ["手套"],
    "Boots": ["鞋子"],
    "Tower Shields": ["盾牌"],
    "Crest Shields": ["盾牌"],
    "Targes": ["盾牌"],
    "Bucklers": ["轻盾", "盾牌"],
    "Foci": ["法器"],
    "Bows": ["弓类"],
    "Quivers": ["箭袋"],
    "Crossbows": ["战弩"],
    "Wands": ["法杖"],
    "Staves": ["长杖"],
    "Quarterstaves": ["节杖", "细杖"],
    "Sceptres": ["权杖"],
    "Daggers": ["匕首"],
    "One Hand Swords": ["单手剑"],
    "Two Hand Swords": ["双手剑"],
    "One Hand Maces": ["单手锤"],
    "Two Hand Maces": ["双手锤"],
    "Spears": ["战矛"],
    "Traps": ["陷阱"],
    "Talismans": ["魔符"],
    "Amulets": ["项链"],
    "Rings": ["戒指"],
    "Belts": ["腰带"],
    "Charms": ["咒符"],
    "Life Flasks": ["生命药剂"],
    "Mana Flasks": ["魔力药剂"],
    "Jewels": ["珠宝"],
  };
  const ECON_CLASSES_EN = new Set([
    "Stackable Currency", "Omen", "Augment", "Skill Gems", "Support Gems",
    "Waystones", "Tablet", "Map Fragments", "Pinnacle Keys", "Vault Keys",
    "Coin", "Expedition Logbook",
  ]);
  const ARMOUR_CLASSES_EN = new Set([
    "Body Armours", "Helmets", "Gloves", "Boots",
    "Tower Shields", "Crest Shields", "Targes", "Bucklers", "Foci",
  ]);
  const BASE_PART_TABS = [
    { id: "linked", label: "联动已选类别" },
    { id: "all_gear", label: "全部装备" },
    { id: "weapons", label: "武器" },
    { id: "armour", label: "防具" },
    { id: "accessories", label: "首饰药剂珠宝" },
    { id: "econ", label: "通货/预兆/宝石/门票" },
  ];
  const ARMOR_ATTR_FILTERS = [
    { id: "all", label: "全部防御" },
    { id: "str", label: "护甲" },
    { id: "dex", label: "闪避" },
    { id: "int", label: "护盾" },
  ];
  const MIN_LV_FILTERS = [
    { lv: 0, label: "全部等级" },
    { lv: 50, label: "≥50级" },
    { lv: 65, label: "≥65级" },
    { lv: 75, label: "≥75级" },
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
    previewVoice: null,
    saveUploadedSound: null,
    listUploadedSounds: null,
    deleteUploadedSound: null,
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
    pickerState: {},
    highlightCardOpen: false,
    bulkPasteScope: "",
    bulkPasteLastValid: [],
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
    soundsRestored: false,
    dragItemEn: "",
    dragRuleIdx: -1,
    audioCtx: null,
    activeAudio: null,
    // 桌面端专属状态
    desktopMountEl: null,
    desktopEnv: null,
    installedFilters: [],
    installBusy: false,
    pendingRealm: "",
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

  /* ==================== 纯 ASCII 扁平音频安全命名 + 路径迁移 + IndexedDB 持久化 ==================== */
  function fnv1a4Hex(str) {
    let h = 0x811c9dc5;
    const bytes = new TextEncoder().encode(String(str || ""));
    for (let i = 0; i < bytes.length; i++) {
      h ^= bytes[i];
      h = Math.imul(h, 0x01000193) >>> 0;
    }
    return (h & 0xffff).toString(16).padStart(4, "0");
  }

  function inferAudioMime(filename, fallback = "audio/wav") {
    const low = String(filename || "").toLowerCase();
    if (low.endsWith(".mp3")) return "audio/mpeg";
    if (low.endsWith(".ogg")) return "audio/ogg";
    if (low.endsWith(".wav")) return "audio/wav";
    return fallback || "audio/wav";
  }

  function makeSafeUploadedSoundFilename(rawName) {
    const base = String(rawName || "").trim().replace(/"/g, "").replace(/\\/g, "/").split("/").pop() || "";
    const mExt = /\.(wav|mp3|ogg)$/i.exec(base);
    if (!mExt) return "";
    const ext = "." + mExt[1].toLowerCase();
    const lowBase = base.slice(0, -ext.length) + ext;
    if (lowBase.length <= 48 && /^poe2lab_s_[a-z0-9_]{1,28}_[0-9a-f]{4}\.(wav|mp3|ogg)$/.test(lowBase)) {
      return lowBase;
    }
    const stem = base.slice(0, -ext.length);
    const rawSlug = stem.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_+|_+$/g, "") || "clip";
    const h4 = fnv1a4Hex(base);
    const maxSlug = Math.max(4, 48 - "poe2lab_s_".length - 1 - 4 - ext.length);
    const slug = rawSlug.slice(0, maxSlug).replace(/_+$/g, "") || "clip";
    return `poe2lab_s_${slug}_${h4}${ext}`;
  }

  function migrateAudioPath(rawPath) {
    const s = String(rawPath || "").trim().replace(/"/g, "").replace(/\\/g, "/");
    if (!s) return "";
    const low = s.toLowerCase();
    if (low.startsWith("poe2lab_voice/")) {
      const tail = s.slice("poe2lab_voice/".length);
      if (tail.toLowerCase().endsWith(".wav")) {
        const stem = tail.slice(0, -4);
        const lowStem = stem.toLowerCase();
        const clean = x => String(x || "").toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^_+|_+$/g, "");
        if (lowStem.startsWith("custom_")) return `poe2lab_v_${(clean(stem.slice(7)) || "custom").slice(0, 26)}.wav`;
        if (lowStem.startsWith("tier_")) return `poe2lab_v_tier_${(clean(stem.slice(5)) || "t0").slice(0, 24)}.wav`;
        if (lowStem.startsWith("item_")) return `poe2lab_v_item_${(clean(stem.slice(5)) || "drop").slice(0, 22)}.wav`;
        if (lowStem.startsWith("rule_")) return `poe2lab_v_rule_${(clean(stem.slice(5)) || "r1").slice(0, 24)}.wav`;
        return `poe2lab_v_${(clean(stem) || "custom").slice(0, 26)}.wav`;
      }
    }
    if (low.startsWith("poe2lab_sounds/")) {
      const tail = s.slice("poe2lab_sounds/".length);
      return makeSafeUploadedSoundFilename(tail) || tail;
    }
    const base = s.split("/").pop() || "";
    if (/^poe2lab_v_[a-z0-9_]{1,34}\.wav$/.test(base) || /^poe2lab_s_[a-z0-9_]{1,28}_[0-9a-f]{4}\.(wav|mp3|ogg)$/.test(base)) {
      return base;
    }
    if (s.includes("/") || /[^\x20-\x7e]/.test(base)) {
      return makeSafeUploadedSoundFilename(base) || base;
    }
    return base.replace(/[^A-Za-z0-9._\-]+/g, "_").slice(0, 48);
  }

  const IDB_NAME = "poe2lab_audio_store_v1";
  const IDB_STORE = "sounds";

  function openAudioIdb() {
    return new Promise((resolve) => {
      if (typeof indexedDB === "undefined") { resolve(null); return; }
      try {
        const req = indexedDB.open(IDB_NAME, 1);
        req.onupgradeneeded = () => {
          const db = req.result;
          if (!db.objectStoreNames.contains(IDB_STORE)) {
            db.createObjectStore(IDB_STORE, { keyPath: "filename" });
          }
        };
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      } catch {
        resolve(null);
      }
    });
  }

  async function idbLoadAllSounds() {
    const db = await openAudioIdb();
    if (!db) return [];
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(IDB_STORE, "readonly");
        const req = tx.objectStore(IDB_STORE).getAll();
        req.onsuccess = () => resolve(Array.isArray(req.result) ? req.result : []);
        req.onerror = () => resolve([]);
      } catch {
        resolve([]);
      }
    });
  }

  async function idbPutSound(item) {
    const db = await openAudioIdb();
    if (!db || !item?.filename) return;
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(IDB_STORE, "readwrite");
        tx.objectStore(IDB_STORE).put({
          filename: item.filename,
          display_name: item.display_name || item.filename,
          mime: item.mime || inferAudioMime(item.filename),
          size: Number(item.size || 0),
          data_b64: item.data_b64 || "",
        });
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
      } catch {
        resolve();
      }
    });
  }

  async function idbDeleteSound(filename) {
    const db = await openAudioIdb();
    if (!db || !filename) return;
    return new Promise((resolve) => {
      try {
        const tx = db.transaction(IDB_STORE, "readwrite");
        tx.objectStore(IDB_STORE).delete(filename);
        tx.oncomplete = () => resolve();
        tx.onerror = () => resolve();
      } catch {
        resolve();
      }
    });
  }

  async function restorePersistedSounds() {
    if (UI.soundsRestored || !CTX) return;
    UI.soundsRestored = true;
    const f = getFilter();
    let loaded = [];
    const ad = getAdapter();
    if (typeof ad.listUploadedSounds === "function") {
      try {
        const res = await ad.listUploadedSounds();
        loaded = Array.isArray(res) ? res : (Array.isArray(res?.items) ? res.items : []);
      } catch {}
    }
    if (!loaded.length) {
      loaded = await idbLoadAllSounds();
    }
    if (!loaded.length) return;
    const existing = new Map((f.uploaded_sounds || []).map(u => [u.filename, u]));
    loaded.forEach(item => {
      const fn = makeSafeUploadedSoundFilename(item.filename || item.display_name || "");
      const b64 = item.data_b64 || item.data_base64 || "";
      if (!fn || !b64) return;
      if (!existing.has(fn)) {
        existing.set(fn, {
          filename: fn,
          display_name: item.display_name || item.filename || fn,
          mime: item.mime || inferAudioMime(fn),
          size: Number(item.size || 0),
          data_b64: b64,
        });
      }
    });
    f.uploaded_sounds = Array.from(existing.values()).slice(0, 8);
    if (UI.proTab === "sounds" || UI.proTab === "rules") {
      renderProWorkspace();
    }
  }

  /* ==================== 中英文名称映射与 1.0 底材池工具（界面永远展示纯简体中文） ==================== */
  function safeDomId(s) {
    return String(s || "x").replace(/[^a-zA-Z0-9_-]/g, "_");
  }

  function normApostropheKey(s) {
    return String(s || "").trim().toLowerCase().replace(/['’`]+/g, "");
  }

  function getUncutGemCatalogItems() {
    const out = [];
    for (let lv = 20; lv >= 1; lv--) {
      out.push({
        name_en: `Uncut Skill Gem (Level ${lv})`,
        name_cn: `未切割的技能宝石（等级 ${lv}）`,
        category: "未切割技能宝石",
        req_level: lv,
        attr: "any",
        en_valid: true,
        cn_valid: true,
        is_econ: true,
      });
    }
    for (let lv = 20; lv >= 4; lv--) {
      out.push({
        name_en: `Uncut Spirit Gem (Level ${lv})`,
        name_cn: `未切割的精魂宝石（等级 ${lv}）`,
        category: "未切割精魂宝石",
        req_level: lv,
        attr: "any",
        en_valid: true,
        cn_valid: true,
        is_econ: true,
      });
    }
    for (let lv = 5; lv >= 1; lv--) {
      out.push({
        name_en: `Uncut Support Gem (Level ${lv})`,
        name_cn: `未切割的辅助宝石（等级 ${lv}）`,
        category: "未切割辅助宝石",
        req_level: lv,
        attr: "any",
        en_valid: true,
        cn_valid: true,
        is_econ: true,
      });
    }
    return out;
  }

  const UNCUT_GEMS_POOL = getUncutGemCatalogItems();

  function getCatalogBaseIndex() {
    const cat = CTX?.getCatalog() || {};
    const byEn = new Map();
    const byCn = new Map();
    const byNorm = new Map();
    const add = (it) => {
      if (!it || !it.name_en) return;
      if (String(it.name_en).toUpperCase().startsWith("DNT")) return;
      const entry = {
        name_en: String(it.name_en).trim(),
        name_cn: String(it.name_cn || it.name_en).trim(),
        category: String(it.category || "").trim(),
        req_level: Number(it.req_level || 0),
        attr: String(it.attr || "any"),
        en_valid: it.en_valid !== false,
        cn_valid: it.cn_valid !== false,
        divine: Number(it.divine || 0),
        exalted: Number(it.exalted || 0),
        divine_cn: it.divine_cn != null ? Number(it.divine_cn) : null,
        exalted_cn: it.exalted_cn != null ? Number(it.exalted_cn) : null,
        cn_price_source: String(it.cn_price_source || ""),
        is_econ: Boolean(it.is_econ),
      };
      if (!byEn.has(entry.name_en.toLowerCase())) {
        byEn.set(entry.name_en.toLowerCase(), entry);
      }
      if (entry.name_cn && !byCn.has(entry.name_cn.toLowerCase())) {
        byCn.set(entry.name_cn.toLowerCase(), entry);
      }
      const nk = normApostropheKey(entry.name_en);
      if (nk && !byNorm.has(nk)) byNorm.set(nk, entry);
    };
    (cat.bases || []).forEach(add);
    (cat.market_all || []).forEach(m => add(Object.assign({}, m, { is_econ: true })));
    UNCUT_GEMS_POOL.forEach(add);
    return { byEn, byCn, byNorm };
  }

  function resolveBaseEntry(raw) {
    const s = String(raw || "").trim();
    if (!s) return null;
    const idx = getCatalogBaseIndex();
    return idx.byEn.get(s.toLowerCase()) || idx.byCn.get(s.toLowerCase()) || idx.byNorm.get(normApostropheKey(s)) || null;
  }

  function classLabelCn(code) {
    const cat = CTX?.getCatalog() || {};
    const hit = (cat.valid_classes || []).find(c => c.en === code || c.cn === code);
    return hit ? hit.cn : String(code || "");
  }

  function baseLabelCn(code) {
    const s = String(code || "").trim();
    if (!s) return "";
    const hit = resolveBaseEntry(s);
    if (hit && hit.name_cn) return hit.name_cn;
    const mSkill = /^Uncut Skill Gem \(Level (\d+)\)$/i.exec(s);
    if (mSkill) return `未切割的技能宝石（等级 ${mSkill[1]}）`;
    const mSpirit = /^Uncut Spirit Gem \(Level (\d+)\)$/i.exec(s);
    if (mSpirit) return `未切割的精魂宝石（等级 ${mSpirit[1]}）`;
    const mSup = /^Uncut Support Gem \(Level (\d+)\)$/i.exec(s);
    if (mSup) return `未切割的辅助宝石（等级 ${mSup[1]}）`;
    return s;
  }

  function itemLabelCn(enCode) {
    const cat = CTX?.getCatalog() || {};
    const hit = (cat.market_all || []).find(it => it.name_en === enCode || it.name_cn === enCode);
    return hit ? (hit.name_cn || enCode) : baseLabelCn(enCode);
  }

  function isCnRealmMode(f) {
    const flt = f || (CTX ? getFilter() : null);
    return Boolean(flt && flt.server_lang === "cn_zh");
  }

  function getItemEffectivePrice(item, f) {
    if (!item || typeof item !== "object") {
      return { divine: 0, exalted: 0, isCnLive: false, source: "global" };
    }
    const isCn = isCnRealmMode(f);
    if (isCn) {
      const dv = item.divine_cn != null ? Number(item.divine_cn) : Number(item.divine || 0);
      const ev = item.exalted_cn != null ? Number(item.exalted_cn) : Number(item.exalted || 0);
      return {
        divine: Number.isFinite(dv) ? dv : 0,
        exalted: Number.isFinite(ev) ? ev : 0,
        isCnLive: item.cn_price_source === "cn_live",
        source: item.cn_price_source || "cn_scaled",
      };
    }
    const dv = Number(item.divine || 0);
    const ev = Number(item.exalted || 0);
    return {
      divine: Number.isFinite(dv) ? dv : 0,
      exalted: Number.isFinite(ev) ? ev : 0,
      isCnLive: false,
      source: "global",
    };
  }

  function formatPriceCn(item, f) {
    const p = getItemEffectivePrice(item, f);
    if (p.divine >= 0.5) return `${p.divine.toFixed(2)} 神圣`;
    return `${p.exalted.toFixed(1)} 崇高`;
  }

  function getPriceBasisBannerHtml(cat, f) {
    const isCn = isCnRealmMode(f);
    const cnRates = (cat && cat.cn_rates) || {};
    const intlRates = (cat && cat.rates) || {};
    if (isCn) {
      const liveCnt = Number(cnRates.live_count || 0);
      const hasRealCnLive = Boolean(cnRates.available && (liveCnt >= 50 || cnRates.provider === "cn_live_api"));
      const hasFullLive = Boolean(cnRates.available);
      const d2e = Math.round(Number((hasFullLive ? cnRates.divine_to_exalted : 0) || intlRates.divine_to_exalted || 180));
      const d2c = Number((hasFullLive ? cnRates.divine_to_chaos : 0) || intlRates.divine_to_chaos || 0);
      if (hasRealCnLive) {
        return `
          <div id="fp-price-basis-bar" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:7px 11px;margin-bottom:10px;border-radius:8px;background:rgba(101,202,138,0.10);border:1px solid rgba(101,202,138,0.38);font-size:12px">
            <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
              <strong style="color:#7CE3A1">国服过滤 · 国服实盘已接入（${liveCnt || 577} 项） 1D ≈ ${d2e}E${d2c > 0 ? ` / ${d2c.toFixed(1)}C` : ""}</strong>
              <span class="wk-tag" style="border-color:rgba(101,202,138,0.55);color:#7CE3A1;background:rgba(101,202,138,0.14)">国服实盘 · 每30分钟同步</span>
            </div>
            <span style="font-size:11px;color:var(--muted)">通货/预兆/印记/符文采用国服实盘价（玩家自定义物价优先），未覆盖暗金/碑牌自动参考国际服</span>
          </div>`;
      }
      const livePill = cnRates.is_custom
        ? `<span class="wk-tag" style="border-color:rgba(216,168,90,0.55);color:var(--gold-strong);background:rgba(216,168,90,0.14)">国服自定义物价已生效</span>`
        : `<span class="wk-tag" style="border-color:rgba(216,168,90,0.55);color:var(--gold-strong);background:rgba(216,168,90,0.14)">国际服实时物价参考</span>`;
      return `
        <div id="fp-price-basis-bar" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:7px 11px;margin-bottom:10px;border-radius:8px;background:rgba(214,69,80,0.10);border:1px solid rgba(214,69,80,0.36);font-size:12px">
          <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
            <strong style="color:#FFB4BA">国服过滤 · ${cnRates.is_custom ? "国服自定义物价" : "国际服实时物价参考"} 1D ≈ ${d2e}E${d2c > 0 ? ` / ${d2c.toFixed(0)}C` : ""}</strong>
            ${livePill}
          </div>
          <span style="font-size:11px;color:var(--muted)">未命中实盘的条目采用国际服 30 分钟实时行情作为参考</span>
        </div>`;
    }
    const d2e = Math.round(Number(intlRates.divine_to_exalted || 180));
    return `
      <div id="fp-price-basis-bar" style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding:7px 11px;margin-bottom:10px;border-radius:8px;background:rgba(92,199,191,0.08);border:1px solid rgba(92,199,191,0.30);font-size:12px">
        <div style="display:flex;align-items:center;gap:7px;flex-wrap:wrap">
          <strong style="color:#8BE8E1">当前物价口径：国际服 poe.ninja 实时 1D ≈ ${d2e}E</strong>
          <span class="wk-tag wk-tag-cyan">国际服实时行情</span>
        </div>
        <span style="font-size:11px;color:var(--muted)">切换上方「国服（简体匹配）」可自动生成简体中文国服规则并自动切换国服实盘</span>
      </div>`;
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
    f.unid_tier_rules._compat_price_patch = Boolean(f.compat_price_patch);
    const rawFs = (f.font_size_cfg && typeof f.font_size_cfg === "object")
      ? f.font_size_cfg
      : (f.unid_tier_rules && typeof f.unid_tier_rules._font_size_cfg === "object" ? f.unid_tier_rules._font_size_cfg : null);
    const normFs = normalizeFontSizeCfg(rawFs);
    f.font_size_cfg = {
      preset: normFs.preset,
      offset: normFs.offset,
      min_show_size: normFs.min_show_size,
      high_min_size: normFs.high_min_size,
    };
    f.unid_tier_rules._font_size_cfg = structuredClone(f.font_size_cfg);
    if (!f.voice_lines || typeof f.voice_lines !== "object") f.voice_lines = {};
    if (!f.custom_sounds || typeof f.custom_sounds !== "object") f.custom_sounds = {};
    // 自动迁移旧版子目录 / 非 ASCII 音频路径
    Object.keys(f.custom_sounds).forEach(k => {
      const v = String(f.custom_sounds[k] || "").trim();
      if (!v) delete f.custom_sounds[k];
      else f.custom_sounds[k] = migrateAudioPath(v);
    });
    if (!Array.isArray(f.uploaded_sounds)) f.uploaded_sounds = [];
    // 瘦身与规整 uploaded_sounds：仅保留单份 data_b64 与纯 ASCII filename + display_name
    const normUps = [];
    const seenUp = new Set();
    f.uploaded_sounds.forEach(u => {
      if (!u || typeof u !== "object") return;
      const origName = String(u.display_name || u.filename || "").trim();
      const safeFn = makeSafeUploadedSoundFilename(u.filename || origName);
      const b64 = String(u.data_b64 || u.data_base64 || "");
      if (!safeFn || seenUp.has(safeFn)) return;
      seenUp.add(safeFn);
      normUps.push({
        filename: safeFn,
        display_name: origName || safeFn,
        mime: u.mime || inferAudioMime(safeFn),
        size: Number(u.size || 0),
        data_b64: b64,
      });
    });
    f.uploaded_sounds = normUps;
    if (!Array.isArray(f.highlight_bases)) f.highlight_bases = [];
    if (typeof f.build_archetype !== "string") f.build_archetype = "";
    if (!f.min_base_ilvl) f.min_base_ilvl = 78;
    if (!f.sandbox_area_level) f.sandbox_area_level = 79;
    if (typeof f.raw_override_text !== "string") f.raw_override_text = "";
    if (!Array.isArray(f.custom_rules)) f.custom_rules = [];
    // 确保每条规则拥有稳定唯一 r.id 并迁移旧版自定义音频路径
    const usedIds = new Set();
    f.custom_rules.forEach((r, i) => {
      if (!r || typeof r !== "object") return;
      let rid = String(r.id || "").trim();
      if (!rid || usedIds.has(rid)) {
        rid = `rule_${i}_${Date.now().toString(36)}`;
      }
      usedIds.add(rid);
      r.id = rid;
      if (r.custom_sound) r.custom_sound = migrateAudioPath(r.custom_sound);
    });
    return f;
  }

  function getFilter() {
    return ensureProDefaults(CTX.getState().filter);
  }

  function buildPayload(f, opts = {}) {
    const includeAudioBytes = Boolean(opts.includeAudioBytes);
    const copy = structuredClone(ensureProDefaults(f));
    copy.unid_tier_rules = Object.assign({}, copy.unid_tier_rules || {}, {
      _compat_price_patch: Boolean(copy.compat_price_patch),
      _font_size_cfg: structuredClone(copy.font_size_cfg),
    });
    if (!includeAudioBytes) {
      copy.uploaded_sounds = [];
    } else {
      copy.uploaded_sounds = (copy.uploaded_sounds || [])
        .filter(u => u && u.filename && u.data_b64)
        .map(u => ({
          filename: u.filename,
          display_name: u.display_name || u.filename,
          mime: u.mime || inferAudioMime(u.filename),
          data_b64: u.data_b64,
        }));
    }
    return copy;
  }

  function init(ctx) {
    CTX = ctx;
    const savedMode = localStorage.getItem("poe2lab_filter_editor_mode");
    if (savedMode === "quick" || savedMode === "pro") UI.mode = savedMode;
    if (UI.pendingRealm) {
      const pend = UI.pendingRealm;
      UI.pendingRealm = "";
      syncRealm(pend, { silentRender: true, skipRefresh: true });
    } else if (!isDesktopMode()) {
      let hasDraft = false;
      try { hasDraft = Boolean(localStorage.getItem("poe2lab_workshop_state_v1")); } catch {}
      if (!hasDraft && window.PoE2Realm && typeof window.PoE2Realm.get === "function") {
        syncRealm(window.PoE2Realm.get(), { silentRender: true, skipRefresh: true });
      }
    }
    restorePersistedSounds();
  }

  function syncRealm(realm, opts = {}) {
    const norm = (realm === "cn" || realm === "cn_zh") ? "cn" : "global";
    const targetLang = norm === "cn" ? "cn_zh" : "global_en";
    if (!CTX) {
      UI.pendingRealm = norm;
      return false;
    }
    const f = getFilter();
    const changed = (f.server_lang !== targetLang) || (norm === "cn" && !f.compat_price_patch);
    f.server_lang = targetLang;
    if (norm === "cn") {
      f.compat_price_patch = true;
    }
    f.unid_tier_rules._compat_price_patch = Boolean(f.compat_price_patch);
    CTX.saveState();
    if (!opts.silentRender) {
      renderRoot();
    }
    if (!opts.skipRefresh && (changed || opts.forceRefresh)) {
      CTX.scheduleRefresh();
    }
    return true;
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
    const keepFontSize = structuredClone(f.font_size_cfg || {
      preset: FONT_SIZE_PRESETS.standard.preset,
      offset: FONT_SIZE_PRESETS.standard.offset,
      min_show_size: FONT_SIZE_PRESETS.standard.min_show_size,
      high_min_size: FONT_SIZE_PRESETS.standard.high_min_size,
    });
    Object.assign(f, structuredClone(sc.patch));
    f.compat_price_patch = keepCompat;
    f.font_size_cfg = keepFontSize;
    f.unid_tier_rules._compat_price_patch = keepCompat;
    f.unid_tier_rules._font_size_cfg = structuredClone(keepFontSize);
    UI.activeScene = sceneId;
    CTX.saveState();
    renderRoot();
    CTX.refreshNow();
    CTX.toast(`已一键切换至「${sc.title}」场景方案！`);
  }

  function applyFontSizePreset(presetId) {
    const p = FONT_SIZE_PRESETS[presetId];
    if (!p) return;
    const f = getFilter();
    f.font_size_cfg = {
      preset: p.preset,
      offset: p.offset,
      min_show_size: p.min_show_size,
      high_min_size: p.high_min_size,
    };
    f.unid_tier_rules._font_size_cfg = structuredClone(f.font_size_cfg);
    const rOff = document.getElementById("fp-fs-rng-offset");
    const rMin = document.getElementById("fp-fs-rng-min");
    const rHigh = document.getElementById("fp-fs-rng-high");
    if (rOff) rOff.value = String(p.offset);
    if (rMin) rMin.value = String(p.min_show_size);
    if (rHigh) rHigh.value = String(p.high_min_size);
    refreshFontSizeCardLive();
    CTX.saveState();
    CTX.refreshNow();
    CTX.toast(`🔍 掉落框体大小已切至「${p.label}」`);
  }

  function setFontSizeField(field, val) {
    if (!["offset", "min_show_size", "high_min_size"].includes(field)) return;
    const f = getFilter();
    const nextRaw = Object.assign({}, f.font_size_cfg, { preset: "custom", [field]: Number(val) });
    const norm = normalizeFontSizeCfg(nextRaw);
    f.font_size_cfg = {
      preset: norm.preset,
      offset: norm.offset,
      min_show_size: norm.min_show_size,
      high_min_size: norm.high_min_size,
    };
    f.unid_tier_rules._font_size_cfg = structuredClone(f.font_size_cfg);
    refreshFontSizeCardLive();
    CTX.saveState();
    CTX.scheduleRefresh();
  }

  function resetFontSizeCfg() {
    applyFontSizePreset("standard");
  }

  function buildFontSizePreviewHtml(f) {
    const cat = CTX?.getCatalog() || {};
    const themeObj = (cat.themes && (cat.themes[f.theme] || cat.themes.sanctum_gold)) || {};
    const pal = themeObj.palette || {};
    const t0St = pal.t0 || { text: "255 245 220 255", bg: "175 24 38 255", border: "255 215 110 255", size: 45, beam: "Red", icon: "0 Red Star" };
    const t2St = pal.t2 || { text: "242 206 132 255", bg: "26 20 14 240", border: "216 168 90 255", size: 38, beam: "White Temp", icon: "1 Yellow Circle" };
    const t3St = pal.t3 || { text: "210 185 140 255", bg: "18 15 20 218", border: "125 98 58 220", size: 32, beam: "", icon: "" };
    const lowBaseSize = Math.max(26, Math.min(30, (Number(t3St.size) || 32) - 2));

    const samples = [
      { key: "t0", name: "神圣石", tierHint: "T0 大货", highTier: true, st: t0St, baseSize: Number(t0St.size) || 45 },
      { key: "t2", name: "崇高石", tierHint: "T2 常用", highTier: false, st: t2St, baseSize: Number(t2St.size) || 38 },
      { key: "low", name: "普通底材 / 时尚小垃圾", tierHint: "低阶显示物", highTier: false, st: t3St, baseSize: lowBaseSize },
    ];

    return samples.map(sp => {
      const effSz = computeScaledFontSize(sp.baseSize, sp.highTier, f.font_size_cfg);
      const ratio = (effSz - 18) / (45 - 18);
      const fontPx = Math.round(10.5 + ratio * 12.5);
      const padY = Math.round(2 + ratio * 7);
      const padX = Math.round(7 + ratio * 11);
      const beamCol = String(sp.st.beam || "").split(/\s+/)[0];
      const beamHex = BEAM_HEX[beamCol] || "";
      const iconParts = String(sp.st.icon || "").trim().split(/\s+/);
      const iconGlyph = iconParts.length >= 3 ? (ICON_GLYPH[iconParts[2]] || "◆") : "";
      const iconColor = iconParts.length >= 2 ? (BEAM_HEX[iconParts[1]] || "#f2ce84") : "#f2ce84";
      const delta = effSz - sp.baseSize;
      const deltaTag = delta > 0
        ? `<span class="fp-fs-delta up">+${delta}</span>`
        : (delta < 0 ? `<span class="fp-fs-delta down">${delta}</span>` : "");
      const glow = beamHex ? `0 0 14px ${beamHex}40, 0 -6px 16px ${beamHex}26` : "0 3px 10px rgba(0,0,0,0.55)";
      return `
        <div class="fp-fs-preview-item">
          <div class="fp-fs-plate" style="color:${rgbaToCss(sp.st.text)};background:${rgbaToCss(sp.st.bg)};border:2px solid ${rgbaToCss(sp.st.border, "rgba(216,168,90,0.45)")};font-size:${fontPx}px;padding:${padY}px ${padX}px;box-shadow:${glow}">
            ${beamHex ? `<span class="fp-beam-bar" style="background:${beamHex};color:${beamHex};height:${Math.max(12, Math.round(fontPx * 0.85))}px"></span>` : ""}
            ${iconGlyph ? `<span class="fp-icon-glyph" style="color:${iconColor};font-size:${Math.max(10, Math.round(fontPx * 0.65))}px">${iconGlyph}</span>` : ""}
            <span>${esc(sp.name)}</span>
          </div>
          <div class="fp-fs-plate-meta">
            <span>${esc(sp.tierHint)}</span>
            <span class="mono-num">SetFontSize <strong>${effSz}</strong></span>
            ${deltaTag}
          </div>
        </div>
      `;
    }).join("");
  }

  function refreshFontSizeCardLive() {
    const f = getFilter();
    const norm = normalizeFontSizeCfg(f.font_size_cfg);
    const offStr = norm.offset > 0 ? `+${norm.offset}` : `${norm.offset}`;
    const lblOff = document.getElementById("fp-fs-lbl-offset");
    const lblMin = document.getElementById("fp-fs-lbl-min");
    const lblHigh = document.getElementById("fp-fs-lbl-high");
    const statusEl = document.getElementById("fp-fs-status-tag");
    const cardEl = document.getElementById("fp-fontsize-card");
    const prevEl = document.getElementById("fp-fs-preview-list");
    if (lblOff) lblOff.textContent = offStr;
    if (lblMin) lblMin.textContent = `${norm.min_show_size}`;
    if (lblHigh) lblHigh.textContent = `${norm.high_min_size}`;
    if (statusEl) {
      statusEl.textContent = formatFontSizeStatusText(norm);
      statusEl.className = `wk-tag ${norm.active ? "wk-tag-safe" : ""}`;
    }
    if (cardEl) cardEl.classList.toggle("is-scaled", norm.active);
    document.querySelectorAll(".fp-fs-preset-btn[data-fs-preset]").forEach(btn => {
      const active = btn.dataset.fsPreset === norm.preset;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (prevEl) prevEl.innerHTML = buildFontSizePreviewHtml(f);
  }

  function renderFontSizeCard() {
    const f = getFilter();
    const norm = normalizeFontSizeCfg(f.font_size_cfg);
    const offStr = norm.offset > 0 ? `+${norm.offset}` : `${norm.offset}`;
    return `
      <div id="fp-fontsize-card" class="wk-card fp-fontsize-card ${norm.active ? "is-scaled" : ""}">
        <div class="fp-fs-hdr">
          <div class="fp-fs-title-wrap">
            <span class="wk-card-title">🔍 自定义掉落物框框大小（护眼 / 防点不到小垃圾）</span>
            <span id="fp-fs-status-tag" class="wk-tag ${norm.active ? "wk-tag-safe" : ""}">${esc(formatFontSizeStatusText(norm))}</span>
          </div>
          <div class="fp-fs-presets" role="group" aria-label="掉落框体大小一键预设">
            <button type="button" class="fp-fs-preset-btn ${norm.preset === "standard" ? "active" : ""}" data-fs-preset="standard" aria-pressed="${norm.preset === "standard"}" onclick="PoE2FilterPro.applyFontSizePreset('standard')">
              标准原尺寸
            </button>
            <button type="button" class="fp-fs-preset-btn ${norm.preset === "comfort" ? "active" : ""}" data-fs-preset="comfort" aria-pressed="${norm.preset === "comfort"}" onclick="PoE2FilterPro.applyFontSizePreset('comfort')">
              舒适加大 (+4 · 小件≥36)
            </button>
            <button type="button" class="fp-fs-preset-btn fp-fs-elder ${norm.preset === "elder" ? "active" : ""}" data-fs-preset="elder" aria-pressed="${norm.preset === "elder"}" onclick="PoE2FilterPro.applyFontSizePreset('elder')">
              👴 老人护眼超大框 (小件≥42 · 大货45)
            </button>
          </div>
        </div>

        <div class="fp-fs-body">
          <div class="fp-fs-sliders">
            <div class="fp-fs-slider-row">
              <div class="fp-fs-slider-hdr">
                <span>全局字号增减 <small class="fp-fs-range-note">(-6 ~ +12)</small></span>
                <span class="fp-fs-val mono-num" id="fp-fs-lbl-offset">${esc(offStr)}</span>
              </div>
              <input id="fp-fs-rng-offset" class="fp-fs-range" type="range" min="-6" max="12" step="1" value="${norm.offset}"
                     aria-label="全局字号增减"
                     oninput="PoE2FilterPro.setFontSizeField('offset', Number(this.value))">
              <div class="fp-fs-hint">对全部显示的掉落框整体放大或缩小（绝不放大已隐藏的垃圾块，严格限制在 PoE2 合法值 18–45）。</div>
            </div>

            <div class="fp-fs-slider-row">
              <div class="fp-fs-slider-hdr">
                <span>小垃圾/低阶掉落最小保底 <small class="fp-fs-range-note">(18 ~ 45)</small></span>
                <span class="fp-fs-val mono-num" id="fp-fs-lbl-min">${norm.min_show_size}</span>
              </div>
              <input id="fp-fs-rng-min" class="fp-fs-range" type="range" min="18" max="45" step="1" value="${norm.min_show_size}"
                     aria-label="小垃圾与低阶掉落最小字号保底"
                     oninput="PoE2FilterPro.setFontSizeField('min_show_size', Number(this.value))">
              <div class="fp-fs-hint">把小底材/普通通货/拆解装的地面框强制拉大，再也不用眯眼猛点！</div>
            </div>

            <div class="fp-fs-slider-row">
              <div class="fp-fs-slider-hdr">
                <span>高价大货最小保底 <small class="fp-fs-range-note">(34 ~ 45)</small></span>
                <span class="fp-fs-val mono-num" id="fp-fs-lbl-high">${norm.high_min_size}</span>
              </div>
              <input id="fp-fs-rng-high" class="fp-fs-range" type="range" min="34" max="45" step="1" value="${norm.high_min_size}"
                     aria-label="高价大货最小字号保底"
                     oninput="PoE2FilterPro.setFontSizeField('high_min_size', Number(this.value))">
              <div class="fp-fs-hint">神圣/魔镜/高价通货、热门传奇、高阶引路石与宝石保底字号（引擎最大 45）。</div>
            </div>
          </div>

          <div class="fp-fs-preview-box">
            <div class="fp-fs-preview-hdr">
              <span>🎯 实时地面框体大小预览</span>
              <span class="fp-fs-preview-sub">拖动左侧滑块即刻看放大效果</span>
            </div>
            <div class="fp-fs-preview-arena" id="fp-fs-preview-list">
              ${buildFontSizePreviewHtml(f)}
            </div>
          </div>
        </div>
      </div>
    `;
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
      ${renderFontSizeCard()}
    `;
  }

  function getRootHost() {
    if (UI.desktopMountEl) return UI.desktopMountEl;
    return document.getElementById("wkpane-filter");
  }

  function renderRoot() {
    if (
      !isDesktopMode() &&
      typeof window !== "undefined" &&
      typeof window.__poe2GetFilterUiMode === "function" &&
      window.__poe2GetFilterUiMode() === "visual"
    ) {
      return;
    }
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
    const eff = getItemEffectivePrice(item, f);
    const dv = eff.divine;
    const ev = eff.exalted;
    if (dv >= t00 || item.name_en === "Mirror of Kalandra" || item.name_en === "Hinekora's Lock") return "t00";
    if (dv >= t0 || item.name_en === "Divine Orb" || item.name_en === "Perfect Jeweller's Orb") return "t0";
    if (dv >= t1 || ["Greater Jeweller's Orb", "Orb of Annulment", "Chaos Orb", "Fracturing Orb"].includes(item.name_en)) return "t1";
    if (ev >= t2 || ["Exalted Orb", "Orb of Alchemy", "Regal Orb", "Vaal Orb", "Gemcutter's Prism", "Artificer's Orb", "Lesser Jeweller's Orb"].includes(item.name_en)) return "t2";
    if (hideEx > 0 && ev < hideEx && dv < 0.05) return "hide";
    return "t3";
  }

  function buildTierBoardGridHtml() {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const allItems = cat.market_all || [];
    const isCn = f.server_lang === "cn_zh";
    const q = UI.tierSearch.trim().toLowerCase();
    const filtered = allItems.filter(it => {
      if (isCn && !it.cn_valid) return false;
      if (UI.tierCategory !== "全部" && (it.category || "通货") !== UI.tierCategory) return false;
      if (q && !(it.name_cn || "").toLowerCase().includes(q) && !(it.name_en || "").toLowerCase().includes(q)) return false;
      return true;
    });

    filtered.sort((a, b) => {
      const pa = getItemEffectivePrice(a, f);
      const pb = getItemEffectivePrice(b, f);
      if (pb.divine !== pa.divine) return pb.divine - pa.divine;
      if (pb.exalted !== pa.exalted) return pb.exalted - pa.exalted;
      return String(a.name_en || "").localeCompare(String(b.name_en || ""));
    });

    const buckets = { t00: [], t0: [], t1: [], t2: [], t3: [], hide: [] };
    filtered.forEach(it => {
      const t = computeEffectiveTier(it, f);
      buckets[t].push(it);
    });

    const gridHtml = LANES.map((lane, lIdx) => {
      const list = buckets[lane.id] || [];
      const rowsHtml = list.slice(0, 60).map(it => {
        const isOv = Boolean(f.item_tier_overrides?.[it.name_en]);
        const effP = getItemEffectivePrice(it, f);
        const priceStr = formatPriceCn(it, f);
        const cnLiveTag = (isCn && effP.isCnLive)
          ? `<span class="fp-cn-live-tag" style="display:inline-flex;align-items:center;padding:0 5px;border-radius:4px;font-size:10px;font-weight:700;background:rgba(216,168,90,0.18);color:var(--gold-strong);border:1px solid rgba(216,168,90,0.48);line-height:1.45">国服实盘</span>`
          : "";
        const cnTitle = it.name_cn || itemLabelCn(it.name_en);
        const catCn = it.category || "通货";
        const upLane = lIdx > 0 ? LANES[lIdx - 1] : null;
        const downLane = lIdx < LANES.length - 1 ? LANES[lIdx + 1] : null;
        return `
          <div class="fp-item-row ${isOv ? "overridden" : ""}" draggable="true"
               data-val="${esc(it.name_en)}"
               ondragstart="PoE2FilterPro.onTierDragStart(event,this.dataset.val)"
               ondragend="PoE2FilterPro.onTierDragEnd(event)">
            <div class="fp-item-info">
              <div class="fp-item-name" title="${esc(cnTitle)}">${esc(cnTitle)}</div>
              <div class="fp-item-sub">
                <span class="fp-item-price">${esc(priceStr)}</span>
                ${cnLiveTag}
                <span>${esc(catCn)}</span>
                ${isOv ? `<span style="color:#7ee6dd">· 已手调</span>` : ""}
              </div>
            </div>
            <div class="fp-item-acts">
              ${upLane ? `<button type="button" class="fp-mini-btn" title="升至「${esc(upLane.label)}」" aria-label="升一档" data-val="${esc(it.name_en)}" data-tier="${esc(upLane.id)}" onclick="PoE2FilterPro.moveItemTier(this.dataset.val,this.dataset.tier)">↑</button>` : ""}
              ${downLane ? `<button type="button" class="fp-mini-btn" title="降至「${esc(downLane.label)}」" aria-label="降一档" data-val="${esc(it.name_en)}" data-tier="${esc(downLane.id)}" onclick="PoE2FilterPro.moveItemTier(this.dataset.val,this.dataset.tier)">↓</button>` : ""}
              ${lane.id !== "hide" ? `<button type="button" class="fp-mini-btn danger" title="移入屏蔽隐藏" aria-label="屏蔽隐藏" data-val="${esc(it.name_en)}" onclick="PoE2FilterPro.moveItemTier(this.dataset.val,'hide')">✕</button>` : ""}
              ${isOv ? `<button type="button" class="fp-mini-btn" title="恢复市价自动分档" aria-label="重置" data-val="${esc(it.name_en)}" onclick="PoE2FilterPro.resetItemTier(this.dataset.val)">↺</button>` : ""}
            </div>
          </div>
        `;
      }).join("") || `<div style="font-size:11.5px;color:var(--dim);text-align:center;padding:24px 8px">可将任意物品拖入此档位</div>`;
      return `
        <div class="fp-lane" data-lane="${lane.id}"
             ondragover="PoE2FilterPro.onTierDragOver(event)"
             ondragleave="PoE2FilterPro.onTierDragLeave(event)"
             ondrop="PoE2FilterPro.onTierDrop(event,this.dataset.lane)">
          <div class="fp-lane-hdr">
            <span class="fp-lane-title"><span class="fp-lane-dot" style="background:${lane.dot}"></span>${esc(lane.fullLabel)}</span>
            <span class="fp-tab-badge">${list.length}</span>
          </div>
          <div class="fp-lane-list">${rowsHtml}${list.length > 60 ? `<div style="font-size:11px;color:var(--dim);text-align:center;padding:4px">还有 ${list.length - 60} 项，可用上方搜索精准定位</div>` : ""}</div>
        </div>
      `;
    }).join("");

    return { gridHtml, filteredCount: filtered.length };
  }

  function refreshTierBoardGridOnly() {
    const grid = document.getElementById("fp-tier-board-grid");
    if (!grid) { renderActiveProTab(); return; }
    const { gridHtml, filteredCount } = buildTierBoardGridHtml();
    grid.innerHTML = gridHtml;
    const cntEl = document.getElementById("fp-tier-filtered-count");
    if (cntEl) cntEl.textContent = `官方白名单校验 · 当前显示 ${filteredCount} 项`;
    document.querySelectorAll("#fp-tier-cat-pills [data-cat]").forEach(btn => {
      btn.classList.toggle("active", btn.dataset.cat === UI.tierCategory);
    });
  }

  function renderTierBoardTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const allItems = cat.market_all || [];
    const th = f.tier_thresholds;
    const cats = ["全部", ...Array.from(new Set(allItems.map(x => x.category || "通货")))].slice(0, 10);
    const { gridHtml, filteredCount } = buildTierBoardGridHtml();
    const ovCnt = Object.keys(f.item_tier_overrides || {}).length;

    host.innerHTML = `
      ${getPriceBasisBannerHtml(cat, f)}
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
          <span id="fp-tier-filtered-count" style="font-size:11.5px;color:var(--muted)">官方白名单校验 · 当前显示 ${filteredCount} 项</span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <input id="fp-tier-search-inp" class="wk-input" style="max-width:260px" placeholder="搜索通货、预兆、精华或碎片名称…" value="${esc(UI.tierSearch)}" oninput="PoE2FilterPro.setTierSearch(this.value)">
          <div id="fp-tier-cat-pills" style="display:flex;flex-wrap:wrap;gap:5px">
            ${cats.map(c => `<button type="button" class="fp-chip-btn ${UI.tierCategory === c ? "active" : ""}" data-cat="${esc(c)}" onclick="PoE2FilterPro.setTierCategory(this.dataset.cat)">${esc(c)}</button>`).join("")}
          </div>
        </div>

        <div id="fp-tier-board-grid" class="fp-tier-board">${gridHtml}</div>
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
      if (UI.proTab === "tiers") refreshTierBoardGridOnly();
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
    refreshTierBoardGridOnly();
  }

  function setTierCategory(c) {
    UI.tierCategory = c;
    refreshTierBoardGridOnly();
  }

  function moveItemTier(nameEn, targetTier) {
    if (!nameEn || !targetTier) return;
    const f = getFilter();
    f.item_tier_overrides[nameEn] = targetTier;
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
  }

  function resetItemTier(nameEn) {
    if (!nameEn) return;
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

  /* ==================== 真·复选框多选底材选择器核心（100% 纯中文 + 局部 DOM 更新零失焦） ==================== */
  function findRuleById(rid) {
    const f = getFilter();
    return (f.custom_rules || []).find(x => x.id === rid) || null;
  }

  function getPickerState(scopeKey) {
    if (!UI.pickerState[scopeKey]) {
      UI.pickerState[scopeKey] = {
        clsQ: "",
        baseQ: "",
        partTab: scopeKey === "highlight" ? "all_gear" : "linked",
        armorAttr: "all",
        minLv: 0,
        showAll: false,
      };
    }
    return UI.pickerState[scopeKey];
  }

  function getScopeSelectedArray(scopeKey) {
    const f = getFilter();
    if (scopeKey === "highlight") {
      if (!Array.isArray(f.highlight_bases)) f.highlight_bases = [];
      return f.highlight_bases;
    }
    const r = findRuleById(scopeKey);
    if (!r) return [];
    if (!r.builder) r.builder = {};
    if (!Array.isArray(r.builder.basetypes)) r.builder.basetypes = [];
    return r.builder.basetypes;
  }

  function setScopeSelectedArray(scopeKey, nextArr) {
    const f = getFilter();
    if (scopeKey === "highlight") {
      f.highlight_bases = nextArr;
      return;
    }
    const r = findRuleById(scopeKey);
    if (!r) return;
    if (!r.builder) r.builder = {};
    r.builder.basetypes = nextArr;
  }

  function isBaseValueMatch(storedVal, item) {
    const sv = String(storedVal || "").trim();
    if (!sv) return false;
    const svLow = sv.toLowerCase();
    const enLow = String(item.name_en || "").toLowerCase();
    const cnLow = String(item.name_cn || "").toLowerCase();
    if (svLow === enLow || (cnLow && svLow === cnLow)) return true;
    if (normApostropheKey(sv) === normApostropheKey(item.name_en)) return true;
    return false;
  }

  function isBasePicked(arr, item) {
    return (arr || []).some(v => isBaseValueMatch(v, item));
  }

  function getBaseCandidates(scopeKey) {
    const f = getFilter();
    const cat = CTX?.getCatalog() || {};
    const isCn = f.server_lang === "cn_zh";
    const ps = getPickerState(scopeKey);
    const rule = scopeKey === "highlight" ? null : findRuleById(scopeKey);
    const ruleClasses = Array.isArray(rule?.builder?.classes) ? rule.builder.classes : [];

    const gearPool = (cat.bases || []).filter(b => {
      const en = String(b.name_en || "").trim();
      if (!en || en.toUpperCase().startsWith("DNT")) return false;
      if (isCn && b.cn_valid === false) return false;
      return true;
    }).map(b => ({
      name_en: b.name_en,
      name_cn: b.name_cn || b.name_en,
      category: b.category || "装备",
      req_level: Number(b.req_level || 0),
      attr: String(b.attr || "any"),
      en_valid: b.en_valid !== false,
      cn_valid: b.cn_valid !== false,
      is_econ: false,
    }));

    const econPool = [
      ...(cat.market_all || []).filter(m => !(isCn && m.cn_valid === false)).map(m => ({
        name_en: m.name_en,
        name_cn: m.name_cn || m.name_en,
        category: m.category || "通货",
        req_level: 0,
        attr: "any",
        divine: Number(m.divine || 0),
        exalted: Number(m.exalted || 0),
        divine_cn: m.divine_cn != null ? Number(m.divine_cn) : null,
        exalted_cn: m.exalted_cn != null ? Number(m.exalted_cn) : null,
        cn_price_source: String(m.cn_price_source || ""),
        en_valid: true,
        cn_valid: m.cn_valid !== false,
        is_econ: true,
      })),
      ...UNCUT_GEMS_POOL,
    ];

    let pool = [];
    const tab = ps.partTab || (scopeKey === "highlight" ? "all_gear" : "linked");
    if (tab === "econ") {
      pool = econPool;
    } else if (tab === "weapons") {
      pool = gearPool.filter(b => WEAPON_CATS.has(b.category));
    } else if (tab === "armour") {
      pool = gearPool.filter(b => ARMOUR_CATS.has(b.category));
    } else if (tab === "accessories") {
      pool = gearPool.filter(b => ACCESSORY_CATS.has(b.category));
    } else if (tab === "linked" && ruleClasses.length) {
      const linkedCats = new Set();
      let wantsEcon = false;
      let wantsSkillGems = false;
      let wantsSupportGems = false;
      ruleClasses.forEach(c => {
        (CLASS_EN_TO_BASE_CATS[c] || []).forEach(ct => linkedCats.add(ct));
        if (ECON_CLASSES_EN.has(c)) wantsEcon = true;
        if (c === "Skill Gems") wantsSkillGems = true;
        if (c === "Support Gems") wantsSupportGems = true;
      });
      if (linkedCats.size) {
        pool.push(...gearPool.filter(b => linkedCats.has(b.category)));
      }
      if (wantsEcon) {
        if (wantsSkillGems || wantsSupportGems) {
          pool.push(...UNCUT_GEMS_POOL.filter(g =>
            (wantsSkillGems && (g.category === "未切割技能宝石" || g.category === "未切割精魂宝石")) ||
            (wantsSupportGems && g.category === "未切割辅助宝石")
          ));
        }
        if (ruleClasses.some(c => c !== "Skill Gems" && c !== "Support Gems" && ECON_CLASSES_EN.has(c))) {
          pool.push(...econPool.filter(x => !x.category.startsWith("未切割")));
        }
      }
      if (!pool.length) pool = gearPool;
    } else {
      pool = gearPool;
    }

    const showArmorSub = tab === "armour" || (tab === "linked" && ruleClasses.some(c => ARMOUR_CLASSES_EN.has(c)));
    if (showArmorSub && ps.armorAttr && ps.armorAttr !== "all") {
      pool = pool.filter(b => !ARMOUR_CATS.has(b.category) || String(b.attr || "").includes(ps.armorAttr));
    }

    if (tab !== "econ" && Number(ps.minLv || 0) > 0) {
      const minLv = Number(ps.minLv);
      pool = pool.filter(b => b.is_econ || Number(b.req_level || 0) >= minLv);
    }

    const rawQ = String(ps.baseQ || "").trim().toLowerCase();
    if (rawQ) {
      const toks = rawQ.split(/\s+/).filter(Boolean);
      pool = pool.filter(b => {
        const hay = `${b.name_cn} ${b.name_en} ${b.category}`.toLowerCase();
        return toks.every(t => hay.includes(t));
      });
    }

    // 去重并排序：装备按需求等级降序，经济品按神圣/崇高降序
    const seen = new Set();
    const dedup = [];
    for (const item of pool) {
      const k = item.name_en.toLowerCase();
      if (seen.has(k)) continue;
      seen.add(k);
      dedup.push(item);
    }
    dedup.sort((a, b) => {
      if (a.is_econ && b.is_econ) {
        const pa = getItemEffectivePrice(a, f);
        const pb = getItemEffectivePrice(b, f);
        if (pb.divine !== pa.divine) return pb.divine - pa.divine;
        if (pb.exalted !== pa.exalted) return pb.exalted - pa.exalted;
      }
      if ((b.req_level || 0) !== (a.req_level || 0)) return (b.req_level || 0) - (a.req_level || 0);
      return String(a.name_cn || a.name_en).localeCompare(String(b.name_cn || b.name_en), "zh-CN");
    });
    return { items: dedup, showArmorSub, isEconTab: tab === "econ", ruleClasses };
  }

  function renderBaseSelectedHtml(scopeKey) {
    const arr = getScopeSelectedArray(scopeKey);
    if (!arr.length) {
      return `<span style="font-size:11px;color:var(--dim)">${scopeKey === "highlight" ? "尚未手工勾选底材（可在下方连续点选，或点「批量粘贴底材」）" : "不限底材（勾选下方条目可精准限定一件或多件底材）"}</span>`;
    }
    return `<span style="font-size:11px;color:var(--gold-strong);font-weight:700;margin-right:2px">已选 ${arr.length} 项：</span>` +
      arr.map(bt => `
        <button type="button" class="fp-chip-btn active"
                data-scope="${esc(scopeKey)}" data-val="${esc(bt)}"
                onclick="PoE2FilterPro.toggleScopeBase(this.dataset.scope,this.dataset.val)">
          ${esc(baseLabelCn(bt))} ×
        </button>
      `).join("");
  }

  function renderBaseSubfiltersHtml(scopeKey, showArmorSub, isEconTab) {
    const ps = getPickerState(scopeKey);
    if (isEconTab) {
      return `<span style="font-size:11px;color:var(--dim)">已合并全部实时市价通货、预兆、门票及 1–20 级未切割宝石</span>`;
    }
    const armorHtml = showArmorSub ? `
      <div class="fp-bp-subgrp">
        <span>防御类型：</span>
        ${ARMOR_ATTR_FILTERS.map(af => `
          <button type="button" class="fp-chip-btn ${ps.armorAttr === af.id ? "active" : ""}" style="padding:2px 7px;font-size:11px"
                  data-scope="${esc(scopeKey)}" data-val="${af.id}"
                  onclick="PoE2FilterPro.setBasePickerArmorAttr(this.dataset.scope,this.dataset.val)">${esc(af.label)}</button>
        `).join("")}
      </div>
    ` : "";
    const lvHtml = `
      <div class="fp-bp-subgrp">
        <span>需求等级：</span>
        ${MIN_LV_FILTERS.map(lf => `
          <button type="button" class="fp-chip-btn ${Number(ps.minLv || 0) === lf.lv ? "active" : ""}" style="padding:2px 7px;font-size:11px"
                  data-scope="${esc(scopeKey)}" data-lv="${lf.lv}"
                  onclick="PoE2FilterPro.setBasePickerMinLv(this.dataset.scope,Number(this.dataset.lv))">${esc(lf.label)}</button>
        `).join("")}
      </div>
    `;
    return armorHtml + lvHtml;
  }

  function renderBaseListHtml(scopeKey, items) {
    const arr = getScopeSelectedArray(scopeKey);
    const ps = getPickerState(scopeKey);
    if (!items.length) {
      return `<div style="grid-column:1/-1;text-align:center;color:var(--dim);font-size:12px;padding:34px 8px">当前筛选条件下没有匹配的底材，请切换部位胶囊或放宽关键词 / 等级限制</div>`;
    }
    const limit = ps.showAll ? items.length : 80;
    const shown = items.slice(0, limit);
    const rows = shown.map(item => {
      const checked = isBasePicked(arr, item);
      const effP = item.is_econ ? getItemEffectivePrice(item) : null;
      const rightTag = item.is_econ
        ? (effP && (effP.divine > 0 || effP.exalted > 0) ? formatPriceCn(item) : (item.req_level ? `Lv.${item.req_level}` : ""))
        : `Lv.${item.req_level || 0}`;
      return `
        <button type="button" class="fp-bp-item ${checked ? "checked" : ""}" role="checkbox" aria-checked="${checked}"
                data-scope="${esc(scopeKey)}" data-val="${esc(item.name_en)}"
                title="${esc(item.name_cn)}（${esc(item.category)}${rightTag ? " · " + rightTag : ""}）"
                onclick="PoE2FilterPro.toggleScopeBase(this.dataset.scope,this.dataset.val)">
          <span class="fp-bp-chk">${checked ? "✓" : ""}</span>
          <span class="fp-bp-name">${esc(item.name_cn || item.name_en)}</span>
          <span class="fp-bp-cat">${esc(item.category)}</span>
          ${rightTag ? `<span class="fp-bp-lv">${esc(rightTag)}</span>` : ""}
        </button>
      `;
    }).join("");
    const moreBtn = items.length > limit
      ? `<button type="button" class="fp-bp-more-btn" data-scope="${esc(scopeKey)}" onclick="PoE2FilterPro.expandBasePickerAll(this.dataset.scope)">展开显示全部 ${items.length} 条匹配项（当前显示前 ${limit} 条）</button>`
      : "";
    return rows + moreBtn;
  }

  function renderBasePickerWidget(scopeKey, opts = {}) {
    const domId = safeDomId(scopeKey);
    const ps = getPickerState(scopeKey);
    const { items, showArmorSub, isEconTab, ruleClasses } = getBaseCandidates(scopeKey);
    const isHighlight = scopeKey === "highlight";
    const tabsToShow = isHighlight ? BASE_PART_TABS.filter(t => t.id !== "linked") : BASE_PART_TABS;
    const f = getFilter();
    const isCn = f.server_lang === "cn_zh";

    return `
      <div class="fp-bp-wrap" data-bp-scope="${esc(scopeKey)}">
        <div class="fp-bp-top-row">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span style="font-size:11.5px;color:var(--muted);font-weight:600">${esc(opts.title || "物品底材多选（支持连续勾选，自动对齐 1.0 白名单）")}</span>
            ${opts.exactToggleHtml || ""}
          </div>
          <input id="fp-base-search-${domId}" class="wk-input" style="width:230px;padding:4px 8px;font-size:11.5px"
                 placeholder="搜索中文名 / 英文名 / 部位（如 猎鹰师 / 项链）…"
                 value="${esc(ps.baseQ || "")}"
                 data-scope="${esc(scopeKey)}"
                 oninput="PoE2FilterPro.setBasePickerSearch(this.dataset.scope,this.value)">
        </div>

        <div id="fp-base-tabs-${domId}" class="fp-bp-tabs">
          ${tabsToShow.map(tb => {
            let lbl = tb.label;
            if (tb.id === "linked") {
              lbl = ruleClasses.length ? `联动已选类别（${ruleClasses.length}类）` : "联动已选类别";
            }
            return `<button type="button" class="fp-chip-btn ${ps.partTab === tb.id ? "active" : ""}"
                            data-scope="${esc(scopeKey)}" data-tab="${tb.id}"
                            onclick="PoE2FilterPro.setBasePickerTab(this.dataset.scope,this.dataset.tab)">${esc(lbl)}</button>`;
          }).join("")}
        </div>

        <div id="fp-base-subfilters-${domId}" class="fp-bp-subfilters">
          ${renderBaseSubfiltersHtml(scopeKey, showArmorSub, isEconTab)}
        </div>

        <div class="fp-bp-toolbar">
          <div class="fp-bp-actions">
            <button type="button" class="fp-bp-act-btn" data-scope="${esc(scopeKey)}" onclick="PoE2FilterPro.bulkSelectMatchedBases(this.dataset.scope)">☑ 全选当前结果</button>
            <button type="button" class="fp-bp-act-btn" data-scope="${esc(scopeKey)}" onclick="PoE2FilterPro.bulkDeselectMatchedBases(this.dataset.scope)">☐ 取消当前结果</button>
            <button type="button" class="fp-bp-act-btn" data-scope="${esc(scopeKey)}" onclick="PoE2FilterPro.bulkSelectHighTierBases(this.dataset.scope)">⚡ 勾选高阶底材</button>
            <button type="button" class="fp-bp-act-btn" data-scope="${esc(scopeKey)}" onclick="PoE2FilterPro.openBulkPasteBasesModal(this.dataset.scope)">📋 批量粘贴底材</button>
            <button type="button" class="fp-bp-act-btn danger" data-scope="${esc(scopeKey)}" onclick="PoE2FilterPro.clearSelectedBases(this.dataset.scope)">🗑 清空已选</button>
          </div>
          <span id="fp-base-meta-${domId}" style="font-size:11px;color:var(--dim)">
            匹配 ${items.length} 条${isCn ? "（国服简中已自动隐藏不可用底材）" : ""}
          </span>
        </div>

        <div id="fp-base-selected-${domId}" class="fp-bp-selected">
          ${renderBaseSelectedHtml(scopeKey)}
        </div>

        <div id="fp-base-list-${domId}" class="fp-bp-list">
          ${renderBaseListHtml(scopeKey, items)}
        </div>
      </div>
    `;
  }

  function updateBasePickerDom(scopeKey) {
    const domId = safeDomId(scopeKey);
    const listEl = document.getElementById(`fp-base-list-${domId}`);
    const selEl = document.getElementById(`fp-base-selected-${domId}`);
    const subEl = document.getElementById(`fp-base-subfilters-${domId}`);
    const metaEl = document.getElementById(`fp-base-meta-${domId}`);
    const tabsEl = document.getElementById(`fp-base-tabs-${domId}`);
    if (!listEl || !selEl) return;

    const prevScroll = listEl.scrollTop;
    const ps = getPickerState(scopeKey);
    const { items, showArmorSub, isEconTab, ruleClasses } = getBaseCandidates(scopeKey);
    const isCn = getFilter().server_lang === "cn_zh";

    selEl.innerHTML = renderBaseSelectedHtml(scopeKey);
    if (subEl) subEl.innerHTML = renderBaseSubfiltersHtml(scopeKey, showArmorSub, isEconTab);
    if (metaEl) metaEl.textContent = `匹配 ${items.length} 条${isCn ? "（国服简中已自动隐藏不可用底材）" : ""}`;
    if (tabsEl) {
      tabsEl.querySelectorAll("[data-tab]").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.tab === ps.partTab);
        if (btn.dataset.tab === "linked") {
          btn.textContent = ruleClasses.length ? `联动已选类别（${ruleClasses.length}类）` : "联动已选类别";
        }
      });
    }
    listEl.innerHTML = renderBaseListHtml(scopeKey, items);
    listEl.scrollTop = prevScroll;

    if (scopeKey === "highlight") {
      const cntBadge = document.getElementById("fp-hl-count-badge");
      if (cntBadge) cntBadge.textContent = `手工勾选 ${(getFilter().highlight_bases || []).length} 件`;
    }
  }

  function updateClassPickerDom(rid) {
    const r = findRuleById(rid);
    if (!r) return;
    const domId = safeDomId(rid);
    const listEl = document.getElementById(`fp-cls-list-${domId}`);
    const selEl = document.getElementById(`fp-cls-selected-${domId}`);
    if (!listEl || !selEl) return;

    const prevScroll = listEl.scrollTop;
    const cat = CTX?.getCatalog() || {};
    const ps = getPickerState(rid);
    const clsQ = String(ps.clsQ || "").trim().toLowerCase();
    const classes = (r.builder && Array.isArray(r.builder.classes)) ? r.builder.classes : [];
    const matchedClasses = (cat.valid_classes || []).filter(c =>
      !clsQ || c.cn.toLowerCase().includes(clsQ) || c.en.toLowerCase().includes(clsQ)
    );

    selEl.innerHTML = classes.length
      ? classes.map(c => `<button type="button" class="fp-chip-btn active" data-rid="${esc(rid)}" data-val="${esc(c)}" onclick="PoE2FilterPro.toggleRuleArray(this.dataset.rid,'classes',this.dataset.val)">${esc(classLabelCn(c))} ×</button>`).join("")
      : `<span style="font-size:11px;color:var(--dim)">不限类别（点击下方标签快速多选）</span>`;

    listEl.innerHTML = matchedClasses.map(c => {
      const picked = classes.includes(c.en) || classes.includes(c.cn);
      return `<button type="button" class="fp-chip-btn ${picked ? "active" : ""}" data-rid="${esc(rid)}" data-val="${esc(c.en)}" onclick="PoE2FilterPro.toggleRuleArray(this.dataset.rid,'classes',this.dataset.val)">${picked ? "☑ " : "☐ "}${esc(c.cn)}</button>`;
    }).join("") || `<span style="font-size:11px;color:var(--dim)">没有匹配的物品类别</span>`;
    listEl.scrollTop = prevScroll;

    // 若底材选择器处于「联动已选类别」，立即局部刷新底材候选区
    if (getPickerState(rid).partTab === "linked") {
      updateBasePickerDom(rid);
    }
  }

  function setBasePickerSearch(scopeKey, q) {
    const ps = getPickerState(scopeKey);
    ps.baseQ = String(q || "");
    ps.showAll = false;
    updateBasePickerDom(scopeKey);
  }

  function setBasePickerTab(scopeKey, tabId) {
    const ps = getPickerState(scopeKey);
    ps.partTab = tabId;
    ps.showAll = false;
    updateBasePickerDom(scopeKey);
  }

  function setBasePickerArmorAttr(scopeKey, attr) {
    const ps = getPickerState(scopeKey);
    ps.armorAttr = attr || "all";
    ps.showAll = false;
    updateBasePickerDom(scopeKey);
  }

  function setBasePickerMinLv(scopeKey, lv) {
    const ps = getPickerState(scopeKey);
    ps.minLv = Number(lv || 0);
    ps.showAll = false;
    updateBasePickerDom(scopeKey);
  }

  function expandBasePickerAll(scopeKey) {
    const ps = getPickerState(scopeKey);
    ps.showAll = true;
    updateBasePickerDom(scopeKey);
  }

  function toggleScopeBase(scopeKey, rawVal) {
    const val = String(rawVal || "").trim();
    if (!val) return;
    const entry = resolveBaseEntry(val) || { name_en: val, name_cn: val };
    const arr = [...getScopeSelectedArray(scopeKey)];
    const hitIdx = arr.findIndex(v => isBaseValueMatch(v, entry));
    if (hitIdx >= 0) {
      // 双语去重删除：同步清理该底材对应的中文/英文/撇号变体
      const filtered = arr.filter(v => !isBaseValueMatch(v, entry));
      setScopeSelectedArray(scopeKey, filtered);
    } else {
      arr.push(entry.name_en);
      setScopeSelectedArray(scopeKey, arr);
    }
    CTX.saveState();
    updateBasePickerDom(scopeKey);
    CTX.scheduleRefresh();
  }

  function bulkSelectMatchedBases(scopeKey) {
    const { items } = getBaseCandidates(scopeKey);
    if (!items.length) { CTX.toast("当前没有可勾选的底材"); return; }
    const arr = [...getScopeSelectedArray(scopeKey)];
    let added = 0;
    items.forEach(item => {
      if (!isBasePicked(arr, item)) {
        arr.push(item.name_en);
        added++;
      }
    });
    setScopeSelectedArray(scopeKey, arr);
    CTX.saveState();
    updateBasePickerDom(scopeKey);
    CTX.scheduleRefresh();
    CTX.toast(added ? `已全选当前结果（新增 ${added} 项，共 ${arr.length} 项）` : "当前匹配项已全部在选中列表中");
  }

  function bulkDeselectMatchedBases(scopeKey) {
    const { items } = getBaseCandidates(scopeKey);
    if (!items.length) return;
    const prev = getScopeSelectedArray(scopeKey);
    const next = prev.filter(v => !items.some(item => isBaseValueMatch(v, item)));
    const removed = prev.length - next.length;
    setScopeSelectedArray(scopeKey, next);
    CTX.saveState();
    updateBasePickerDom(scopeKey);
    CTX.scheduleRefresh();
    CTX.toast(removed ? `已取消当前结果中的 ${removed} 项底材` : "当前结果中没有已勾选项");
  }

  function bulkSelectHighTierBases(scopeKey) {
    const { items, isEconTab } = getBaseCandidates(scopeKey);
    if (!items.length) { CTX.toast("当前筛选条件下没有底材"); return; }
    let picks = [];
    if (isEconTab) {
      picks = items.filter(x => getItemEffectivePrice(x).divine >= 0.2 || (x.req_level || 0) >= 19).slice(0, 24);
      if (!picks.length) picks = items.slice(0, 12);
    } else {
      const byCat = new Map();
      items.forEach(b => {
        const c = b.category || "其他";
        if (!byCat.has(c)) byCat.set(c, []);
        byCat.get(c).push(b);
      });
      byCat.forEach(list => {
        const hi = list.filter(x => Number(x.req_level || 0) >= 72);
        const top = hi.length ? hi.slice(0, 4) : list.slice(0, 3);
        picks.push(...top);
      });
    }
    const arr = [...getScopeSelectedArray(scopeKey)];
    let added = 0;
    picks.forEach(item => {
      if (!isBasePicked(arr, item)) {
        arr.push(item.name_en);
        added++;
      }
    });
    setScopeSelectedArray(scopeKey, arr);
    CTX.saveState();
    updateBasePickerDom(scopeKey);
    CTX.scheduleRefresh();
    CTX.toast(added ? `⚡ 已一键勾选 ${added} 件高阶底材（共 ${arr.length} 项）` : "当前部位的高阶底材均已勾选");
  }

  function clearSelectedBases(scopeKey) {
    const prev = getScopeSelectedArray(scopeKey);
    if (!prev.length) return;
    setScopeSelectedArray(scopeKey, []);
    CTX.saveState();
    updateBasePickerDom(scopeKey);
    CTX.scheduleRefresh();
    CTX.toast(`已清空全部 ${prev.length} 项已选底材`);
  }

  function ensureBulkPasteDialog() {
    let dlg = document.getElementById("fp-bulk-base-dialog");
    if (dlg) return dlg;
    dlg = document.createElement("dialog");
    dlg.id = "fp-bulk-base-dialog";
    dlg.className = "fp-share-dialog";
    dlg.innerHTML = `
      <div class="p2l-dialog-hdr" style="display:flex;justify-content:space-between;align-items:center;padding:14px 18px;border-bottom:1px solid var(--border)">
        <strong style="color:var(--gold-strong);font-size:14px">📋 批量粘贴底材（自动对照 PoE2 1.0 官方白名单）</strong>
        <button type="button" class="btn" style="padding:3px 9px" onclick="document.getElementById('fp-bulk-base-dialog').close()">✕</button>
      </div>
      <div id="fp-bulk-base-body" style="padding:14px 18px;display:flex;flex-direction:column;gap:10px"></div>
    `;
    dlg.addEventListener("click", ev => { if (ev.target === dlg) dlg.close(); });
    document.body.appendChild(dlg);
    return dlg;
  }

  function openBulkPasteBasesModal(scopeKey) {
    UI.bulkPasteScope = scopeKey;
    UI.bulkPasteLastValid = [];
    const dlg = ensureBulkPasteDialog();
    const body = dlg.querySelector("#fp-bulk-base-body");
    body.innerHTML = `
      <div style="font-size:12px;color:var(--muted);line-height:1.5">
        支持按<strong>换行、逗号、中文逗号、顿号或双引号</strong>一次粘贴多条中文/英文底材名（例如：<code>双弦弓, 猎鹰师外衣, "Stellar Amulet", Falconer's Jacket</code>），系统会自动对照 1.0 白名单校验并反馈命中与无效项。
      </div>
      <textarea id="fp-bulk-base-ta" class="wk-textarea" rows="5" style="font-family:var(--font-mono);font-size:12px"
                placeholder="每行或逗号分隔粘贴多条底材名…"
                oninput="PoE2FilterPro.previewBulkPasteBases()"></textarea>
      <div id="fp-bulk-base-report" style="font-size:12px;color:var(--dim)">粘贴底材文本后将在此实时显示白名单校验结果…</div>
      <div style="display:flex;justify-content:flex-end;gap:8px;margin-top:2px">
        <button type="button" class="btn" onclick="document.getElementById('fp-bulk-base-dialog').close()">取消</button>
        <button type="button" id="fp-bulk-base-apply" class="btn btn-primary" disabled onclick="PoE2FilterPro.applyBulkPasteBases()">确认添加命中项</button>
      </div>
    `;
    if (typeof dlg.showModal === "function") dlg.showModal();
    setTimeout(() => document.getElementById("fp-bulk-base-ta")?.focus(), 20);
  }

  function parseBulkBaseTokens(raw) {
    const tokens = [];
    const s = String(raw || "");
    const quotedRe = /"([^"]+)"/g;
    let rest = s;
    let m;
    while ((m = quotedRe.exec(s)) !== null) {
      const t = m[1].trim();
      if (t) tokens.push(t);
    }
    rest = s.replace(quotedRe, "\n");
    rest.split(/[\r\n,，、;；]+/).forEach(part => {
      const t = part.trim();
      if (t) tokens.push(t);
    });
    return Array.from(new Set(tokens));
  }

  function previewBulkPasteBases() {
    const ta = document.getElementById("fp-bulk-base-ta");
    const rep = document.getElementById("fp-bulk-base-report");
    const btn = document.getElementById("fp-bulk-base-apply");
    if (!ta || !rep || !btn) return;
    const tokens = parseBulkBaseTokens(ta.value);
    const isCn = getFilter().server_lang === "cn_zh";
    const valid = [];
    const invalid = [];
    const seenEn = new Set();
    tokens.forEach(tok => {
      const hit = resolveBaseEntry(tok);
      if (hit && (!isCn || hit.cn_valid !== false)) {
        if (!seenEn.has(hit.name_en)) {
          seenEn.add(hit.name_en);
          valid.push(hit);
        }
      } else {
        invalid.push({ raw: tok, reason: hit && isCn && hit.cn_valid === false ? "国服 1.0 客户端暂不可用" : "未在 1.0 白名单中找到" });
      }
    });
    UI.bulkPasteLastValid = valid;
    btn.disabled = valid.length === 0;
    btn.textContent = valid.length ? `确认添加 ${valid.length} 项命中底材` : "确认添加命中项";
    if (!tokens.length) {
      rep.innerHTML = `<span style="color:var(--dim)">粘贴底材文本后将在此实时显示白名单校验结果…</span>`;
      return;
    }
    rep.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:6px">
        <div style="color:#8be8af;font-weight:600">✅ 白名单命中 ${valid.length} 项：${valid.length ? valid.slice(0, 24).map(x => `<span class="wk-tag wk-tag-safe" style="margin:2px">${esc(x.name_cn)}</span>`).join("") + (valid.length > 24 ? ` 等共 ${valid.length} 项` : "") : "无"}</div>
        ${invalid.length ? `<div style="color:#ffa3ab">⚠️ 无效 / 未匹配 ${invalid.length} 项：${invalid.slice(0, 16).map(x => `<span class="wk-tag wk-tag-danger" style="margin:2px" title="${esc(x.reason)}">${esc(x.raw)}</span>`).join("")}</div>` : ""}
      </div>
    `;
  }

  function applyBulkPasteBases() {
    const scopeKey = UI.bulkPasteScope;
    const valid = UI.bulkPasteLastValid || [];
    if (!scopeKey || !valid.length) return;
    const arr = [...getScopeSelectedArray(scopeKey)];
    let added = 0;
    valid.forEach(item => {
      if (!isBasePicked(arr, item)) {
        arr.push(item.name_en);
        added++;
      }
    });
    setScopeSelectedArray(scopeKey, arr);
    CTX.saveState();
    updateBasePickerDom(scopeKey);
    CTX.scheduleRefresh();
    document.getElementById("fp-bulk-base-dialog")?.close();
    CTX.toast(`✅ 已批量追加 ${added} 项白名单底材（当前共选 ${arr.length} 项）！`);
  }

  function toggleHighlightCard(open) {
    UI.highlightCardOpen = Boolean(open);
  }

  function setBuildArchetype(val) {
    const f = getFilter();
    f.build_archetype = String(val || "");
    CTX.saveState();
    const archBadge = document.getElementById("fp-hl-arch-badge");
    const cat = CTX.getCatalog() || {};
    if (archBadge) {
      const a = (cat.build_archetypes || {})[f.build_archetype];
      archBadge.textContent = a ? `流派：${a.label.split("·")[0].trim()}` : "仅手工勾选";
    }
    CTX.scheduleRefresh();
  }

  function setMinBaseIlvl(val) {
    const f = getFilter();
    f.min_base_ilvl = Math.max(1, Math.min(86, Number(val || 78)));
    CTX.saveState();
    const lbl = document.getElementById("fp-hl-ilvl-lbl");
    const badge = document.getElementById("fp-hl-ilvl-badge");
    if (lbl) lbl.textContent = `物等 ≥ ${f.min_base_ilvl}`;
    if (badge) badge.textContent = `物等 ≥ ${f.min_base_ilvl}`;
    CTX.scheduleRefresh();
  }

  /* ==================== TAB 2: 专属做装底材高亮 + 积木规则编辑器 + 智能写规则 ==================== */
  function renderRulesTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const rules = f.custom_rules || [];
    const unid = f.unid_tier_rules || { enabled: true, min_tier: 4, classes: [] };
    const desktop = isDesktopMode();
    const archMap = cat.build_archetypes || {};
    const curArch = archMap[f.build_archetype];
    const archBadgeText = curArch ? `流派：${curArch.label.split("·")[0].trim()}` : "仅手工勾选";

    const rulesHtml = rules.map((r, idx) => renderRuleCard(r, idx, cat)).join("") ||
      `<div style="padding:26px 14px;text-align:center;color:var(--dim);font-size:12.5px;border:1px dashed var(--border);border-radius:9px">
        还没有置顶自定义规则。直接点击上方<strong>中文快捷规则模板</strong>一键添加，或让智能助手帮写，也可以导入本机已有过滤文件！
      </div>`;

    host.innerHTML = `
      <!-- 职业流派 & 专属做装底材高亮（多选，Pro 与桌面端统一可用） -->
      <details id="fp-build-bases-card" class="wk-card fp-highlight-card" ${UI.highlightCardOpen ? "open" : ""} ontoggle="PoE2FilterPro.toggleHighlightCard(this.open)">
        <summary class="fp-highlight-summary">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
            <span class="wk-card-title" style="color:#8be8af">🎯 专属做装底材高亮（多选）</span>
            <span id="fp-hl-arch-badge" class="wk-tag wk-tag-safe">${esc(archBadgeText)}</span>
            <span id="fp-hl-count-badge" class="wk-tag wk-tag-cyan">手工勾选 ${(f.highlight_bases || []).length} 件</span>
            <span id="fp-hl-ilvl-badge" class="wk-tag">物等 ≥ ${Number(f.min_base_ilvl || 78)}</span>
          </div>
          <span style="font-size:11.5px;color:var(--muted)">点击展开 / 收起 ▾</span>
        </summary>
        <div class="fp-highlight-body">
          <div class="wk-form-row" style="margin-bottom:0">
            <div class="wk-field">
              <label><span>职业流派自动高亮</span></label>
              <select class="wk-select" onchange="PoE2FilterPro.setBuildArchetype(this.value)">
                <option value="" ${!f.build_archetype ? "selected" : ""}>不自动高亮流派底材（仅高亮下方手工勾选）</option>
                ${Object.entries(archMap).map(([aid, a]) => `<option value="${esc(aid)}" ${f.build_archetype === aid ? "selected" : ""}>${esc(a.label)}</option>`).join("")}
              </select>
            </div>
            <div class="wk-field">
              <label><span>做装底材最低物品等级</span><strong id="fp-hl-ilvl-lbl" class="mono-num" style="color:var(--gold-strong)">物等 ≥ ${Number(f.min_base_ilvl || 78)}</strong></label>
              <input type="range" min="60" max="86" value="${Number(f.min_base_ilvl || 78)}" oninput="PoE2FilterPro.setMinBaseIlvl(Number(this.value))">
            </div>
          </div>
          ${!desktop ? `<div style="display:flex;justify-content:flex-end"><button type="button" class="btn btn-gold-outline" style="padding:3px 10px;font-size:11.5px" onclick="PoE2Workshop.syncFromWorkbench()">⚡ 自动同步天赋构筑台当前职业</button></div>` : ""}
          ${renderBasePickerWidget("highlight", { title: "手工追加必捡做装底材（支持多选、按部位/防御/等级筛选与批量粘贴）" })}
        </div>
      </details>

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
          ${AI_PROMPTS.map(p => `<button type="button" class="fp-chip-btn" data-prompt="${esc(p)}" onclick="PoE2FilterPro.pickAiPrompt(this.dataset.prompt)">💡 ${esc(p)}</button>`).join("")}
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
            <button type="button" class="btn btn-primary" style="padding:4px 11px;font-size:12px" onclick="PoE2FilterPro.addProRule()">+ 新建空白规则</button>
          </div>
        </div>

        <div class="fp-quick-tpl-row" aria-label="一键中文快捷规则模板">
          <span style="font-size:11.5px;color:var(--muted);align-self:center;margin-right:2px">⚡ 一键添加常用规则：</span>
          ${QUICK_RULE_TEMPLATES.map(tpl => `<button type="button" class="fp-quick-tpl-btn" data-tpl="${esc(tpl.id)}" onclick="PoE2FilterPro.addQuickTemplateRule(this.dataset.tpl)">${esc(tpl.label)}</button>`).join("")}
        </div>

        <div id="fp-rules-list">${rulesHtml}</div>
      </div>
    `;
  }

  function renderRuleCard(r, idx, cat) {
    const rid = r.id;
    const domId = safeDomId(rid);
    const isOpen = UI.openRules.has(rid);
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

    const ps = getPickerState(rid);
    const clsQ = String(ps.clsQ || "").trim().toLowerCase();
    const matchedClasses = (cat.valid_classes || []).filter(c =>
      !clsQ || c.cn.toLowerCase().includes(clsQ) || c.en.toLowerCase().includes(clsQ)
    );

    const opSel = (field, cur) => `
      <select class="wk-select" onchange="PoE2FilterPro.setRuleBuilder(${idx},'${field}',this.value)">
        ${[[">=", "≥"], ["<=", "≤"], ["==", "＝"], [">", ">"], ["<", "<"]].map(([op, sym]) => `<option value="${op}" ${(cur || ">=") === op ? "selected" : ""}>${sym}</option>`).join("")}
      </select>
    `;

    const soundParts = String(st.sound || "").trim().split(/\s+/).filter(Boolean);
    const curSoundId = soundParts[0] || "";
    const curSoundVol = soundParts[1] && !Number.isNaN(Number(soundParts[1])) ? Math.max(0, Math.min(300, Number(soundParts[1]))) : 280;

    const f = getFilter();
    const uploadedOpts = (f.uploaded_sounds || []).map(s =>
      `<option value="${esc(s.filename)}" ${r.custom_sound === s.filename ? "selected" : ""}>🎵 ${esc(s.display_name || s.filename)}</option>`
    ).join("");

    const exactToggleHtml = `
      <label class="wk-check" style="font-size:11.5px">
        <input type="checkbox" ${b.basetype_exact !== false ? "checked" : ""} onchange="PoE2FilterPro.setRuleBuilder(${idx},'basetype_exact',this.checked,false)">
        <span>精确同名匹配</span>
      </label>
    `;

    return `
      <div class="fp-rule-card ${isOpen ? "open" : ""} ${r.enabled === false ? "disabled" : ""}"
           data-rid="${esc(rid)}"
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
            <button type="button" class="fp-mini-btn" title="${isOpen ? "收起" : "展开详细条件与样式"}" data-rid="${esc(rid)}" onclick="PoE2FilterPro.toggleRuleOpen(this.dataset.rid)">${isOpen ? "▾ 收起" : "▸ 编辑"}</button>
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

          <!-- 物品类别多选（纯简体中文，局部 DOM 更新零失焦） -->
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px">
              <span style="font-size:11.5px;color:var(--muted);font-weight:600">物品类别（官方 48 类白名单，选中后下方底材默认自动联动）</span>
              <input id="fp-cls-search-${domId}" class="wk-input" style="width:190px;padding:3px 7px;font-size:11.5px"
                     placeholder="筛选类别（如 弓类 / 项链 / 通货）…"
                     value="${esc(ps.clsQ || "")}"
                     data-rid="${esc(rid)}"
                     oninput="PoE2FilterPro.setRulePickerSearch(this.dataset.rid,'cls',this.value)">
            </div>
            <div id="fp-cls-selected-${domId}" style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:4px">
              ${(b.classes || []).map(c => `<button type="button" class="fp-chip-btn active" data-rid="${esc(rid)}" data-val="${esc(c)}" onclick="PoE2FilterPro.toggleRuleArray(this.dataset.rid,'classes',this.dataset.val)">${esc(classLabelCn(c))} ×</button>`).join("") || `<span style="font-size:11px;color:var(--dim)">不限类别（点击下方标签快速多选）</span>`}
            </div>
            <div id="fp-cls-list-${domId}" class="fp-picker-pop">
              ${matchedClasses.map(c => {
                const picked = (b.classes || []).includes(c.en) || (b.classes || []).includes(c.cn);
                return `<button type="button" class="fp-chip-btn ${picked ? "active" : ""}" data-rid="${esc(rid)}" data-val="${esc(c.en)}" onclick="PoE2FilterPro.toggleRuleArray(this.dataset.rid,'classes',this.dataset.val)">${picked ? "☑ " : "☐ "}${esc(c.cn)}</button>`;
              }).join("")}
            </div>
          </div>

          <!-- 升级版真·复选框多选底材选择器 -->
          ${renderBasePickerWidget(rid, { title: "物品底材多选（复选框连续勾选 · 含部位/防御/等级/批量粘贴）", exactToggleHtml })}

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
            <div class="wk-field" style="grid-column: span 2">
              <label><span>内置提示音（1–16 号）与音量（0–300）</span></label>
              <div style="display:flex;gap:4px;align-items:center">
                <select class="wk-select" style="flex:1" onchange="PoE2FilterPro.setRuleBuiltinSound(${idx},this.value,${curSoundVol})">
                  <option value="">无内置提示音</option>
                  ${(cat.builtin_sounds || []).map(s => `<option value="${s.id}" ${curSoundId === String(s.id) ? "selected" : ""}>${esc(s.label)}</option>`).join("")}
                </select>
                <input class="wk-input mono-num" type="number" min="0" max="300" step="10" style="width:66px;padding:4px 6px;font-size:11.5px"
                       title="该规则内置提示音量 (0–300)" value="${curSoundVol}" ${!curSoundId ? "disabled" : ""}
                       data-sid="${esc(curSoundId)}"
                       onchange="PoE2FilterPro.setRuleBuiltinSound(${idx},this.dataset.sid,Number(this.value))">
                <button type="button" class="fp-mini-btn" style="height:31px;padding:0 8px"
                        ${!curSoundId ? 'disabled title="当前规则未选择内置提示音"' : 'title="试听该规则内置提示音"'}
                        data-sid="${esc(curSoundId)}" data-vol="${curSoundVol}"
                        onclick="PoE2FilterPro.playBuiltinSound(this.dataset.sid,Number(this.dataset.vol))">▶</button>
              </div>
            </div>
            <div class="wk-field" style="grid-column: span 2">
              <label><span>自定义中文语音台词 / 已传音频（双保险：缺音频自动回退内置音）</span></label>
              <div style="display:flex;gap:4px;align-items:center">
                <input class="wk-input" style="flex:1" placeholder="输入中文播报台词（如：掉落极品双孔弓）或纯英文音频名"
                       value="${esc(r.custom_voice_text || r.custom_sound || "")}"
                       onchange="PoE2FilterPro.setRuleVoiceOrSound(${idx},this.value)">
                ${uploadedOpts ? `<select class="wk-select" style="width:125px" onchange="if(this.value)PoE2FilterPro.pickRuleUploadedSound(${idx},this.value)"><option value="">选用已传音频</option>${uploadedOpts}</select>` : ""}
                <button type="button" class="fp-mini-btn" style="height:31px;padding:0 8px" title="试听该规则自定义语音或音频"
                        onclick="PoE2FilterPro.previewRuleCustomAudio(${idx})">▶</button>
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
      ensureProDefaults(f);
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

  function setRuleBuiltinSound(idx, soundId, vol) {
    const f = getFilter();
    const r = f.custom_rules[idx];
    if (!r) return;
    if (!r.style) r.style = {};
    const sid = String(soundId || "").trim();
    const v = Math.max(0, Math.min(300, Number.isFinite(vol) ? Math.round(vol) : 280));
    r.style.sound = sid ? `${sid} ${v}` : "";
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function pickRuleUploadedSound(idx, filename) {
    const f = getFilter();
    const r = f.custom_rules[idx];
    if (!r || !filename) return;
    r.custom_sound = migrateAudioPath(filename);
    r.custom_voice_text = "";
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
    const up = (f.uploaded_sounds || []).find(u => u.filename === r.custom_sound);
    CTX.toast(`已为该规则绑定音频「${up ? (up.display_name || up.filename) : r.custom_sound}」并自动清空旧语音台词`);
  }

  function previewRuleCustomAudio(idx) {
    const f = getFilter();
    const r = f.custom_rules[idx];
    if (!r) return;
    if (r.custom_voice_text && String(r.custom_voice_text).trim()) {
      speakChinese(r.custom_voice_text);
      return;
    }
    if (r.custom_sound) {
      const uIdx = (f.uploaded_sounds || []).findIndex(u => u.filename === r.custom_sound);
      if (uIdx >= 0) {
        playUploadedSound(uIdx);
        return;
      }
      CTX.toast(`该规则绑定了外部音频「${r.custom_sound}」（游戏目录同级播放）`);
      return;
    }
    CTX.toast("该规则尚未填写自定义语音台词或选择已传音频");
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
      r.custom_sound = migrateAudioPath(v);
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

  function setRuleBuilder(idx, k, v, rerender = true) {
    const f = getFilter();
    if (!f.custom_rules[idx]) return;
    if (!f.custom_rules[idx].builder) f.custom_rules[idx].builder = {};
    if (v === null || v === "") delete f.custom_rules[idx].builder[k];
    else f.custom_rules[idx].builder[k] = v;
    CTX.saveState();
    if (rerender) renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function toggleRuleArray(ridOrIdx, k, val) {
    const f = getFilter();
    const r = typeof ridOrIdx === "number" ? f.custom_rules[ridOrIdx] : findRuleById(ridOrIdx);
    if (!r) return;
    if (k === "basetypes") {
      toggleScopeBase(r.id, val);
      return;
    }
    if (!r.builder) r.builder = {};
    const arr = Array.isArray(r.builder[k]) ? [...r.builder[k]] : [];
    const pos = arr.indexOf(val);
    if (pos >= 0) arr.splice(pos, 1);
    else arr.push(val);
    r.builder[k] = arr;
    CTX.saveState();
    if (k === "classes") updateClassPickerDom(r.id);
    else renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function setRuleExplicitMods(idx, raw) {
    const arr = String(raw || "").split(/[,，]/).map(s => s.trim()).filter(Boolean);
    setRuleBuilder(idx, "explicit_mods", arr.length ? arr : null, false);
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

  function setRulePickerSearch(ridOrIdx, kind, q) {
    const f = getFilter();
    const r = typeof ridOrIdx === "number" ? f.custom_rules[ridOrIdx] : findRuleById(ridOrIdx);
    const key = r ? r.id : String(ridOrIdx);
    const ps = getPickerState(key);
    if (kind === "cls") {
      ps.clsQ = String(q || "");
      updateClassPickerDom(key);
    } else {
      ps.baseQ = String(q || "");
      ps.showAll = false;
      updateBasePickerDom(key);
    }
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
  function getEffectiveGlobalVolume(f) {
    const raw = (f || getFilter()).sound_volume;
    const n = Number(raw);
    return Number.isFinite(n) ? Math.max(0, Math.min(300, Math.round(n))) : 260;
  }

  function renderSoundsTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const vl = f.voice_lines || {};
    const cs = f.custom_sounds || {};
    const ups = f.uploaded_sounds || [];
    const desktop = isDesktopMode();
    const curVol = getEffectiveGlobalVolume(f);
    const upByFile = new Map(ups.map(u => [u.filename, u]));

    const boundSummaryFor = (fn) => {
      const refs = [];
      VOICE_TIERS.forEach(vt => {
        if (cs[vt.key] === fn) refs.push(vt.label.split("·")[0].trim());
      });
      (f.custom_rules || []).forEach((r, idx) => {
        if (r && r.custom_sound === fn) refs.push(`规则#${idx + 1}`);
      });
      return refs;
    };

    host.innerHTML = `
      ${getPriceBasisBannerHtml(cat, f)}
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">1. 在线中文掉落语音播报工坊（即时试听 · ${desktop ? "一键装入自动离线合成语音" : "一键安装包自动生成语音"}）</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.fillDefaultVoices()">🎙 一键填入全套中文播报</button>
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.clearAllVoices()">清空语音</button>
          </div>
        </div>
        <div class="wk-subdesc">填写中文播报台词或绑定本机音频后，${desktop ? "点击「一键装入游戏并热重载」即会自动离线合成 44.1kHz 中文语音并直接平铺写入游戏过滤根目录（纯英文安全文件名 + 内置音双保险，绝不静音或报错）" : "下载「一键安装包」并运行安装脚本，会自动合成 44.1kHz 中文语音并写入游戏过滤根目录（纯英文安全文件名 + 内置音双保险，绝不静音或报错）"}。</div>
        <div style="display:flex;flex-direction:column;gap:8px">
          ${VOICE_TIERS.map(vt => {
            const boundFn = String(cs[vt.key] || "").trim();
            const matchedUp = boundFn ? upByFile.get(boundFn) : null;
            const voiceTxt = String(vl[vt.key] || "").trim();
            let statusHtml = `<span class="fp-sound-bind-tag">🔔 默认内置音</span>`;
            if (boundFn) {
              const showLabel = matchedUp ? (matchedUp.display_name || matchedUp.filename) : boundFn;
              statusHtml = `
                <span class="fp-sound-bind-tag is-file" title="游戏目录文件：${esc(boundFn)}">🎵 已绑定：${esc(showLabel)}</span>
                <button type="button" class="fp-mini-btn danger" title="解绑自定义音频，恢复默认内置音" onclick="PoE2FilterPro.unbindTierAudio('${vt.key}')">✕</button>
              `;
            } else if (voiceTxt) {
              statusHtml = `
                <span class="fp-sound-bind-tag is-voice">🎙 中文语音</span>
                <button type="button" class="fp-mini-btn" title="清除此档中文语音" onclick="PoE2FilterPro.unbindTierAudio('${vt.key}')">✕</button>
              `;
            }
            return `
              <div class="fp-voice-row">
                <div style="display:flex;flex-direction:column;gap:3px;min-width:0">
                  <strong style="font-size:12px;color:var(--gold-strong)">${esc(vt.label)}</strong>
                  <div style="display:flex;align-items:center;gap:4px;flex-wrap:wrap">${statusHtml}</div>
                </div>
                <input id="fp-vl-inp-${vt.key}" class="wk-input"
                       placeholder="${boundFn ? "当前已绑定音频（输入台词将改用中文语音）" : `留空使用默认提示音，例如：${esc(vt.defText)}`}"
                       value="${esc(voiceTxt)}"
                       onchange="PoE2FilterPro.setVoiceLine('${vt.key}',this.value)">
                <div style="display:flex;gap:5px">
                  <button type="button" class="btn" style="padding:4px 10px;font-size:11.5px" onclick="PoE2FilterPro.previewTierAudio('${vt.key}')">
                    ${boundFn ? "▶ 试听音频" : "▶ 试听中文"}
                  </button>
                </div>
              </div>
            `;
          }).join("")}
        </div>
        <div style="margin-top:10px;display:flex;align-items:center;gap:12px;flex-wrap:wrap">
          <label class="wk-check">
            <input type="checkbox" ${f.enable_price_voice ? "checked" : ""} onchange="PoE2FilterPro.updateFilterField('enable_price_voice',this.checked)">
            <span style="color:var(--gold-strong)">同时启用「实时报价值」单品语音规则（1 神圣以上大货直报实时市价）</span>
          </label>
          <div style="display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted)">
            <span>全局音量（同步缩放内置音与语音）：</span>
            <input type="range" min="0" max="300" step="10" style="width:120px" value="${curVol}"
                   oninput="document.getElementById('fp-vol-val').textContent=this.value;PoE2FilterPro.updateFilterField('sound_volume',Number(this.value),false)">
            <strong class="mono-num" id="fp-vol-val" style="color:var(--gold-strong)">${curVol}</strong>
          </div>
        </div>
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">2. 上传本机自定义音效文件（自动转为纯英文安全文件名平铺写入游戏目录）</div>
          <label class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px;cursor:pointer">
            📤 选择本机音频（支持 WAV / MP3 / OGG，≤2MB）
            <input type="file" accept=".wav,.mp3,.ogg" multiple style="display:none" onchange="PoE2FilterPro.handleUploadSounds(this)">
          </label>
        </div>
        ${ups.length ? `
          <div style="display:flex;flex-direction:column;gap:6px">
            ${ups.map((u, i) => {
              const refs = boundSummaryFor(u.filename);
              return `
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 10px;border-radius:7px;background:rgba(12,10,16,0.85);border:1px solid var(--border-subtle);flex-wrap:wrap">
                  <div style="display:flex;flex-direction:column;gap:2px;min-width:0">
                    <span style="font-size:12.5px;color:var(--gold-strong);font-weight:600">🎵 ${esc(u.display_name || u.filename)}</span>
                    <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;font-size:10.5px;color:var(--dim)">
                      <span>游戏安全文件名：<code>${esc(u.filename)}</code></span>
                      ${refs.length ? `<span class="fp-sound-bind-tag is-file">已绑：${esc(refs.join(" / "))}</span>` : `<span>未绑定档位</span>`}
                    </div>
                  </div>
                  <div style="display:flex;gap:5px;align-items:center">
                    <button type="button" class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.playUploadedSound(${i})">▶ 试听</button>
                    <select class="wk-select" style="width:148px;padding:3px 6px;font-size:11.5px" onchange="if(this.value){PoE2FilterPro.bindUploadedToTier(${i},this.value);this.value='';}">
                      <option value="">绑定到指定档位…</option>
                      ${VOICE_TIERS.map(vt => `<option value="${vt.key}">${esc(vt.label)}</option>`).join("")}
                    </select>
                    <button type="button" class="fp-mini-btn danger" title="删除此音频并清理所有引用" onclick="PoE2FilterPro.removeUploadedSound(${i})">✕</button>
                  </div>
                </div>
              `;
            }).join("")}
          </div>
        ` : `<div style="font-size:12px;color:var(--dim)">暂未上传本机音效。支持直接上传你喜欢的动漫台词、主播音效或自定义提示音；${desktop ? "桌面端自动本地持久保存" : "网页端自动持久缓存在浏览器中"}，刷新不丢失且预览时不传输体积，仅打包/装入游戏时写入。</div>`}
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">3. 官方 16 种内置掉落提示音速听板（1–16 号内置音效）</div>
          <span style="font-size:11.5px;color:var(--muted)">点击任意卡片即时试听 · 跟随上方全局音量</span>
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
    if (v) {
      f.voice_lines[tierKey] = v;
      if (f.custom_sounds && f.custom_sounds[tierKey]) delete f.custom_sounds[tierKey];
    } else {
      delete f.voice_lines[tierKey];
    }
    CTX.saveState();
    if (UI.proTab === "sounds") renderActiveProTab();
    CTX.scheduleRefresh();
  }

  function unbindTierAudio(tierKey) {
    const f = getFilter();
    if (f.custom_sounds) delete f.custom_sounds[tierKey];
    if (f.voice_lines) delete f.voice_lines[tierKey];
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
    const vt = VOICE_TIERS.find(x => x.key === tierKey);
    CTX.toast(`已解绑「${vt ? vt.label : tierKey}」的自定义音频，恢复默认内置提示音`);
  }

  function lookupVoiceManifestText(customSoundFile) {
    const raw = String(customSoundFile || "").trim();
    const cs = migrateAudioPath(raw);
    if (!raw && !cs) return "";
    const manifest = CTX?.getLastRes?.()?.voice_manifest;
    if (Array.isArray(manifest)) {
      const hit = manifest.find(it => {
        if (!it || typeof it !== "object") return false;
        const rp = String(it.rel_path || it.file || "").trim();
        return rp && (rp === raw || rp === cs || migrateAudioPath(rp) === cs);
      });
      if (hit && hit.text) return String(hit.text);
    } else if (manifest && typeof manifest === "object") {
      if (manifest[raw]) return String(manifest[raw]);
      if (manifest[cs]) return String(manifest[cs]);
    }
    return "";
  }

  function previewTierAudio(tierKey) {
    const f = getFilter();
    const boundFn = String((f.custom_sounds || {})[tierKey] || "").trim();
    if (boundFn) {
      const idx = (f.uploaded_sounds || []).findIndex(u => u.filename === boundFn || u.filename === migrateAudioPath(boundFn));
      if (idx >= 0) {
        playUploadedSound(idx);
        return;
      }
      const mTxt = lookupVoiceManifestText(boundFn);
      if (mTxt) {
        speakChinese(mTxt);
        return;
      }
    }
    const inp = document.getElementById(`fp-vl-inp-${tierKey}`);
    const vt = VOICE_TIERS.find(x => x.key === tierKey);
    const liveVal = inp ? String(inp.value || "").trim() : "";
    const txt = liveVal || String((f.voice_lines || {})[tierKey] || "").trim() || (vt ? vt.defText : "");
    if (txt) speakChinese(txt);
    else playBuiltinSound("1");
  }

  function fillDefaultVoices() {
    const f = getFilter();
    VOICE_TIERS.forEach(vt => {
      f.voice_lines[vt.key] = vt.defText;
      if (f.custom_sounds && f.custom_sounds[vt.key]) delete f.custom_sounds[vt.key];
    });
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
    speakChinese("流放实验室，全套中文掉落语音播报已就绪");
    CTX.toast(`已填入全套 ${VOICE_TIERS.length} 档中文语音播报！`);
  }

  function clearAllVoices() {
    const f = getFilter();
    f.voice_lines = {};
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
    CTX.toast("已清空自定义中文语音播报");
  }

  function stopActiveAudio() {
    if (UI.activeAudio) {
      try {
        UI.activeAudio.pause();
        UI.activeAudio.currentTime = 0;
      } catch {}
      UI.activeAudio = null;
    }
  }

  async function playAudioBase64(b64, mime = "audio/wav", volOverride = null) {
    if (!b64) return false;
    stopActiveAudio();
    const gVol = getEffectiveGlobalVolume();
    const effVol = volOverride != null && Number.isFinite(Number(volOverride))
      ? Math.max(0, Math.min(300, Math.round(Number(volOverride) * (gVol / 300))))
      : gVol;
    if (effVol <= 0) {
      CTX.toast("当前全局音量为 0（静音状态），请调高音量再试听");
      return true;
    }
    try {
      const audio = new Audio(`data:${mime || "audio/wav"};base64,${b64}`);
      audio.volume = Math.max(0.02, Math.min(1.0, effVol / 300));
      UI.activeAudio = audio;
      audio.onended = () => { if (UI.activeAudio === audio) UI.activeAudio = null; };
      audio.onerror = () => { if (UI.activeAudio === audio) UI.activeAudio = null; };
      await audio.play();
      return true;
    } catch {
      if (UI.activeAudio) UI.activeAudio = null;
      return false;
    }
  }

  function pickChineseSpeechVoice() {
    try {
      const voices = window.speechSynthesis?.getVoices?.() || [];
      if (!voices.length) return null;
      const zhCn = voices.filter(v => /^zh[-_]?(cn|hans)/i.test(v.lang || ""));
      const preferred = zhCn.find(v => /(xiaoxiao|yaoyao|kangkang|huihui|yunxi|google|natural)/i.test(v.name || ""));
      if (preferred) return preferred;
      if (zhCn.length) return zhCn[0];
      return voices.find(v => /^zh/i.test(v.lang || "")) || null;
    } catch {
      return null;
    }
  }

  async function speakChinese(text) {
    const t = String(text || "").trim();
    if (!t) return;
    const gVol = getEffectiveGlobalVolume();
    if (gVol <= 0) {
      CTX.toast("当前全局音量为 0（静音状态），请先调高音量再试听");
      return;
    }
    // 1. 优先走桌面端真 TTS 合成 WAV（彻底解决 WebView2 speechSynthesis 无声）
    const ad = getAdapter();
    if (typeof ad.previewVoice === "function") {
      try {
        const res = await ad.previewVoice(t);
        const b64 = res && (res.data_b64 || res.wav_b64 || res.b64);
        if (res?.ok && b64) {
          const played = await playAudioBase64(b64, res.mime || "audio/wav");
          if (played) return;
        }
      } catch {}
    }
    // 2. 网页端 Web Speech API：显式选中文语音 + cancel() 延迟 50ms + 监听 onerror
    try {
      if ("speechSynthesis" in window && typeof SpeechSynthesisUtterance === "function") {
        stopActiveAudio();
        window.speechSynthesis.cancel();
        setTimeout(() => {
          try {
            const u = new SpeechSynthesisUtterance(t);
            const zhV = pickChineseSpeechVoice();
            if (zhV) {
              u.voice = zhV;
              u.lang = zhV.lang || "zh-CN";
            } else {
              u.lang = "zh-CN";
            }
            u.rate = 1.06;
            u.pitch = 1.02;
            u.volume = Math.max(0.05, Math.min(1.0, gVol / 300));
            u.onerror = (ev) => {
              const err = ev?.error || "";
              if (err && err !== "canceled" && err !== "interrupted") {
                CTX.toast("浏览器中文语音试听不可用，已播放内置提示音代替（导出/直装会自动用系统离线语音合成）");
                playBuiltinSound("1");
              }
            };
            window.speechSynthesis.speak(u);
          } catch {
            CTX.toast("浏览器语音试听启动失败，已回退内置提示音");
            playBuiltinSound("1");
          }
        }, 50);
        return;
      }
    } catch {}
    CTX.toast("当前浏览器不支持中文语音合成，已播放内置提示音代替");
    playBuiltinSound("1");
  }

  // 16 种高辨识度内置提示音合成配方：[freq, delay, dur, oscType, gainMul, endFreq?, lowpassHz?]
  const BUILTIN_SOUND_RECIPES = {
    1:  [[587.3, 0, 0.36, "triangle", 1.0], [880.0, 0.055, 0.48, "sine", 0.9], [1174.7, 0.11, 0.55, "sine", 0.55]],
    2:  [[293.7, 0, 0.62, "triangle", 1.05], [440.0, 0.04, 0.68, "sine", 0.78], [587.3, 0.10, 0.72, "sine", 0.5]],
    3:  [[246.9, 0, 0.32, "sawtooth", 0.65, null, 950], [370.0, 0.03, 0.36, "triangle", 0.85], [246.9, 0.19, 0.58, "sawtooth", 0.7, null, 1100], [493.9, 0.22, 0.65, "sine", 0.75]],
    4:  [[392.0, 0, 0.42, "sine", 0.95], [587.3, 0.06, 0.52, "triangle", 0.85], [784.0, 0.13, 0.62, "sine", 0.6]],
    5:  [[659.3, 0, 0.28, "triangle", 0.95], [987.8, 0.045, 0.38, "square", 0.35, null, 2400], [1318.5, 0.09, 0.48, "sine", 0.75]],
    // 6 号：魔镜/顶级大货深沉钟鸣 + 华丽长尾泛音！
    6:  [
      [146.8, 0.00, 1.35, "sawtooth", 0.82, null, 620],
      [220.0, 0.01, 1.25, "triangle", 0.92],
      [293.7, 0.03, 1.15, "sawtooth", 0.52, null, 1400],
      [587.3, 0.06, 1.20, "triangle", 0.85],
      [880.0, 0.11, 1.30, "sine", 0.72],
      [1174.7, 0.17, 1.38, "sine", 0.52],
    ],
    7:  [[880.0, 0, 0.22, "sine", 0.9], [1318.5, 0.05, 0.30, "sine", 0.7]],
    8:  [[440.0, 0, 0.16, "triangle", 0.95], [554.4, 0.09, 0.22, "triangle", 0.85]],
    9:  [[174.6, 0, 0.30, "sine", 1.1, 108.0], [349.2, 0.04, 0.28, "triangle", 0.65]],
    10: [[659.3, 0, 0.24, "sine", 0.85], [830.6, 0.065, 0.28, "sine", 0.85], [1046.5, 0.13, 0.42, "sine", 0.9]],
    11: [[523.3, 0, 0.52, "triangle", 0.95], [659.3, 0.035, 0.58, "triangle", 0.8], [784.0, 0.07, 0.66, "sine", 0.85], [1046.5, 0.11, 0.78, "sine", 0.65]],
    12: [[329.6, 0, 0.16, "sine", 0.82], [493.9, 0.03, 0.14, "sine", 0.42]],
    13: [[622.3, 0, 0.28, "triangle", 0.85], [466.2, 0.09, 0.34, "triangle", 0.85], [311.1, 0.18, 0.48, "sine", 0.8]],
    14: [[523.3, 0, 0.22, "sine", 0.78], [659.3, 0.045, 0.25, "sine", 0.82], [784.0, 0.09, 0.30, "sine", 0.85], [1318.5, 0.14, 0.45, "sine", 0.72]],
    15: [[196.0, 0, 0.82, "sawtooth", 0.75, null, 720], [233.1, 0.04, 0.78, "triangle", 0.7], [392.0, 0.09, 0.85, "sine", 0.62]],
    16: [[554.4, 0, 0.30, "triangle", 0.9], [830.6, 0.06, 0.40, "sine", 0.82], [1108.7, 0.12, 0.50, "sine", 0.58]],
  };

  async function playBuiltinSound(idStr, volOverride = null) {
    const raw = String(idStr ?? "").trim();
    const parsed = Number(raw);
    if (!raw || raw.toLowerCase() === "none" || !Number.isFinite(parsed) || parsed <= 0) {
      CTX.toast("当前规则未启用内置提示音（请先选择 1–16 号提示音）");
      return;
    }
    const id = Math.max(1, Math.min(16, Math.round(parsed)));
    const gVol = getEffectiveGlobalVolume();
    const effVol = volOverride != null && Number.isFinite(Number(volOverride))
      ? Math.max(0, Math.min(300, Math.round(Number(volOverride) * (gVol / 300))))
      : gVol;
    if (effVol <= 0) {
      CTX.toast("当前音量为 0（静音状态），请调高音量再试听");
      return;
    }
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!UI.audioCtx) UI.audioCtx = new Ctx();
      if (UI.audioCtx.state === "suspended") {
        await UI.audioCtx.resume();
      }
      const now = UI.audioCtx.currentTime;
      const recipe = BUILTIN_SOUND_RECIPES[id] || BUILTIN_SOUND_RECIPES[1];
      const baseGain = Math.max(0.025, Math.min(0.28, (effVol / 300) * 0.24));
      recipe.forEach(([freq, dly, dur, type, mul, endFreq, lpHz]) => {
        const osc = UI.audioCtx.createOscillator();
        const g = UI.audioCtx.createGain();
        osc.type = type || "sine";
        osc.frequency.setValueAtTime(freq, now + dly);
        if (endFreq) {
          osc.frequency.exponentialRampToValueAtTime(endFreq, now + dly + dur);
        }
        const peak = Math.max(0.001, baseGain * (mul || 1));
        g.gain.setValueAtTime(0.0001, now + dly);
        g.gain.exponentialRampToValueAtTime(peak, now + dly + 0.014);
        g.gain.exponentialRampToValueAtTime(0.0001, now + dly + dur);
        if (lpHz) {
          const flt = UI.audioCtx.createBiquadFilter();
          flt.type = "lowpass";
          flt.frequency.setValueAtTime(lpHz, now + dly);
          osc.connect(flt);
          flt.connect(g);
        } else {
          osc.connect(g);
        }
        g.connect(UI.audioCtx.destination);
        osc.start(now + dly);
        osc.stop(now + dly + dur + 0.03);
      });
    } catch {
      CTX.toast("浏览器音频播放受限，请先点击页面任意位置再试听");
    }
  }

  async function handleUploadSounds(input) {
    const files = Array.from(input.files || []);
    input.value = "";
    if (!files.length) return;
    const f = getFilter();
    const ad = getAdapter();
    let addedCount = 0;
    for (const file of files) {
      if (f.uploaded_sounds.length >= 8) { CTX.toast("最多支持同时携带 8 个自定义音频文件"); break; }
      if (file.size > 2 * 1024 * 1024) { CTX.toast(`跳过「${file.name}」（超过 2 兆上限）`); continue; }
      const safeName = makeSafeUploadedSoundFilename(file.name);
      if (!safeName) { CTX.toast(`跳过「${file.name}」（仅支持 .wav / .mp3 / .ogg 格式）`); continue; }
      const b64 = await new Promise(resolve => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || "").split(",")[1] || "");
        reader.onerror = () => resolve("");
        reader.readAsDataURL(file);
      });
      if (b64) {
        const item = {
          filename: safeName,
          display_name: file.name,
          mime: inferAudioMime(safeName, file.type),
          size: Number(file.size || 0),
          data_b64: b64,
        };
        f.uploaded_sounds = f.uploaded_sounds.filter(x => x.filename !== safeName);
        f.uploaded_sounds.push(item);
        addedCount += 1;
        if (typeof ad.saveUploadedSound === "function") {
          try { await ad.saveUploadedSound(item); } catch {}
        }
        await idbPutSound(item);
      }
    }
    if (addedCount > 0) {
      CTX.saveState();
      renderProWorkspace();
      CTX.toast(`已加载 ${addedCount} 个本机音效（共 ${f.uploaded_sounds.length} 个，已转为游戏安全纯英文文件名并持久保存）！`);
    }
  }

  async function playUploadedSound(idxOrFilename, volOverride = null) {
    const ups = getFilter().uploaded_sounds || [];
    const u = typeof idxOrFilename === "number"
      ? ups[idxOrFilename]
      : ups.find(x => x.filename === idxOrFilename || x.filename === migrateAudioPath(idxOrFilename));
    const b64 = u && (u.data_b64 || u.data_base64);
    if (!u || !b64) {
      CTX.toast("未找到该自定义音频内容，请重新上传本机音频文件");
      return;
    }
    const mime = inferAudioMime(u.filename, u.mime);
    const ok = await playAudioBase64(b64, mime, volOverride);
    if (!ok) {
      CTX.toast(`无法解码或播放「${u.display_name || u.filename}」，请确认为标准 WAV/MP3/OGG 音频`);
    }
  }

  function bindUploadedToTier(idx, tierKey) {
    const f = getFilter();
    const u = (f.uploaded_sounds || [])[idx];
    if (!u) return;
    if (!f.custom_sounds) f.custom_sounds = {};
    // 扁平纯 ASCII 根目录文件名（彻底弃用 poe2lab_sounds/ 子目录）
    f.custom_sounds[tierKey] = u.filename;
    delete f.voice_lines[tierKey];
    CTX.saveState();
    renderActiveProTab();
    CTX.scheduleRefresh();
    const vt = VOICE_TIERS.find(x => x.key === tierKey);
    CTX.toast(`已将「${u.display_name || u.filename}」绑定至「${vt ? vt.label : tierKey}」！`);
  }

  async function removeUploadedSound(idx) {
    const f = getFilter();
    const removed = (f.uploaded_sounds || [])[idx];
    if (!removed) return;
    f.uploaded_sounds.splice(idx, 1);
    const targetFn = removed.filename;
    let cleaned = 0;
    // 同步清理 custom_sounds 与规则中的死链引用
    Object.keys(f.custom_sounds || {}).forEach(k => {
      const v = String(f.custom_sounds[k] || "").trim();
      if (v === targetFn || migrateAudioPath(v) === targetFn) {
        delete f.custom_sounds[k];
        cleaned += 1;
      }
    });
    (f.custom_rules || []).forEach(r => {
      if (r && r.custom_sound && (r.custom_sound === targetFn || migrateAudioPath(r.custom_sound) === targetFn)) {
        r.custom_sound = "";
        cleaned += 1;
      }
    });
    const ad = getAdapter();
    if (typeof ad.deleteUploadedSound === "function") {
      try { await ad.deleteUploadedSound(targetFn); } catch {}
    }
    await idbDeleteSound(targetFn);
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
    CTX.toast(cleaned > 0
      ? `已删除「${removed.display_name || targetFn}」，并自动清理 ${cleaned} 处已绑定引用`
      : `已删除本机音频「${removed.display_name || targetFn}」`);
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
      ${getPriceBasisBannerHtml(cat, f)}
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
                data-drop-id="${esc(d.id)}"
                onclick="PoE2FilterPro.selectSandboxDrop(this.dataset.dropId)"
                title="点击查看命中规则溯源并试听掉落音效">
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
            稀有度：${esc(rarCn)} · 物等 ${selDrop.ilvl} · 框体字号 ${Number(selDrop.style?.size || 32)}${selDrop.unid_tier ? ` · 未鉴定 ${selDrop.unid_tier} 阶` : ""}${selDrop.waystone_tier ? ` · 引路石 ${selDrop.waystone_tier} 阶` : ""}${selDrop.custom_sound ? ` · 🔊 自定义音频：${esc(selDrop.custom_sound)}` : ""}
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
                  <button type="button" class="fp-mini-btn" title="载入到编辑器修改" data-fn="${esc(item.name)}" onclick="PoE2FilterPro.loadInstalledForEdit(this.dataset.fn)">编辑</button>
                  <button type="button" class="fp-mini-btn" title="一键备份并转换为显价补丁防冲突格式" data-fn="${esc(item.name)}" onclick="PoE2FilterPro.convertInstalledForPricePatch(this.dataset.fn)">显价兼容</button>
                  <button type="button" class="fp-mini-btn danger" title="移除此过滤文件" data-fn="${esc(item.name)}" onclick="PoE2FilterPro.removeInstalledFilter(this.dataset.fn)">✕</button>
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

  function resolveSandboxVoiceText(customSoundFile) {
    const cs = migrateAudioPath(customSoundFile);
    if (!cs) return "";
    const fromManifest = lookupVoiceManifestText(customSoundFile);
    if (fromManifest) return fromManifest;
    const f = getFilter();
    const vl = f.voice_lines || {};
    for (const [k, v] of Object.entries(vl)) {
      const ck = String(k || "").toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^_+|_+$/g, "");
      if (v && (cs === `poe2lab_v_${ck}.wav` || cs === `poe2lab_v_tier_${ck}.wav`)) {
        return String(v);
      }
    }
    for (const r of (f.custom_rules || [])) {
      if (!r || !r.custom_voice_text) continue;
      const cr = String(r.id || "").toLowerCase().replace(/[^a-z0-9_]+/g, "_").replace(/^_+|_+$/g, "");
      if (cs === `poe2lab_v_rule_${cr}.wav`) return String(r.custom_voice_text);
    }
    return "";
  }

  function selectSandboxDrop(dropId) {
    UI.selectedDropId = dropId;
    const sim = UI.sandboxRes || CTX.getLastRes()?.sandbox;
    const d = (sim?.results || []).find(x => x.id === dropId);
    if (d && d.visible) {
      let playedCustom = false;
      const cs = String(d.custom_sound || "").trim();
      if (cs) {
        const mig = migrateAudioPath(cs);
        const ups = getFilter().uploaded_sounds || [];
        const matchedUp = ups.find(u => u && (u.filename === cs || u.filename === mig) && (u.data_b64 || u.data_base64));
        if (matchedUp) {
          playUploadedSound(matchedUp.filename);
          playedCustom = true;
        } else {
          const voiceTxt = resolveSandboxVoiceText(cs);
          if (voiceTxt) {
            speakChinese(voiceTxt);
            playedCustom = true;
          }
        }
      }
      if (!playedCustom) {
        const sndParts = String(d.style?.sound || "").trim().split(/\s+/);
        const sndId = sndParts[0];
        const sndVol = sndParts[1] ? Number(sndParts[1]) : null;
        if (sndId && sndId.toLowerCase() !== "none" && Number(sndId) > 0) {
          playBuiltinSound(sndId, sndVol);
        }
      }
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
      const res = await ad.applyInstall(buildPayload(getFilter(), { includeAudioBytes: true }), Boolean(autoReload));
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
    const f = buildPayload(getFilter(), { includeAudioBytes: false });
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
    const nextCfg = Object.assign(structuredClone(st.filter), structuredClone(found.config));
    if (!found.config.font_size_cfg && found.config.unid_tier_rules?._font_size_cfg) {
      nextCfg.font_size_cfg = structuredClone(found.config.unid_tier_rules._font_size_cfg);
    }
    st.filter = ensureProDefaults(nextCfg);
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
      const snap = buildPayload(getFilter(), { includeAudioBytes: false });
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
              <button type="button" class="btn btn-primary" data-copy="${esc(data.import_url)}" onclick="PoE2FilterPro.copyRawText(this.dataset.copy,'分享链接')">复制</button>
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
      const nextCfg = Object.assign(structuredClone(st.filter), data.filter_config);
      if (!data.filter_config.font_size_cfg && data.filter_config.unid_tier_rules?._font_size_cfg) {
        nextCfg.font_size_cfg = structuredClone(data.filter_config.unid_tier_rules._font_size_cfg);
      }
      st.filter = ensureProDefaults(nextCfg);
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
      font_size_cfg: { preset: "standard", offset: 0, min_show_size: 26, high_min_size: 40 },
      unid_tier_rules: {
        enabled: true,
        min_tier: 4,
        classes: [],
        _compat_price_patch: false,
        _font_size_cfg: { preset: "standard", offset: 0, min_show_size: 26, high_min_size: 40 },
      },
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
        const res = await getAdapter().preview(buildPayload(deskState.filter, { includeAudioBytes: false }));
        if (res && res.ok) {
          deskLastRes = res;
          onPreviewUpdated(res);
        }
      } catch {}
    };

    const hadDeskSaved = Boolean(localStorage.getItem(LS_DESK_KEY));
    const hadPendingRealm = Boolean(UI.pendingRealm);
    UI.soundsRestored = false;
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

      // 首次无本地存档时，按宿主传入区服或客户端自动探测结果初始化语系与显价补丁防冲突开关
      if (opts.realm === "cn" || opts.realm === "global") {
        deskState.filter.server_lang = opts.realm === "cn" ? "cn_zh" : "global_en";
        if (opts.realm === "cn") deskState.filter.compat_price_patch = true;
        deskState.filter.unid_tier_rules._compat_price_patch = Boolean(deskState.filter.compat_price_patch);
      } else if (!hadDeskSaved && !hadPendingRealm && UI.desktopEnv) {
        deskState.filter.server_lang = UI.desktopEnv.recommended_server_lang || "global_en";
        deskState.filter.compat_price_patch = Boolean(UI.desktopEnv.recommended_compat_price_patch);
        deskState.filter.unid_tier_rules._compat_price_patch = deskState.filter.compat_price_patch;
      }

      await restorePersistedSounds();
      renderRoot();
      await refreshDesk();
    } catch (e) {
      containerEl.innerHTML = `<div style="padding:28px;text-align:center;color:#ffa3ab">离线过滤工坊初始化失败：${esc(e.message || e)}</div>`;
    }
  }

  if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
    window.addEventListener("poe2lab:realm-changed", (ev) => {
      const r = ev?.detail?.realm;
      if (r === "cn" || r === "global") {
        syncRealm(r);
      }
    });
  }

  window.PoE2FilterPro = {
    init,
    mountDesktop,
    syncRealm,
    renderRoot,
    onPreviewUpdated,
    buildPayload,
    fnv1a4Hex,
    makeSafeUploadedSoundFilename,
    migrateAudioPath,
    setMode,
    setProTab,
    updateFilterField,
    updateStrictness,
    applyScenePreset,
    applyFontSizePreset,
    setFontSizeField,
    resetFontSizeCfg,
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
    toggleHighlightCard,
    setBuildArchetype,
    setMinBaseIlvl,
    setBasePickerSearch,
    setBasePickerTab,
    setBasePickerArmorAttr,
    setBasePickerMinLv,
    expandBasePickerAll,
    toggleScopeBase,
    bulkSelectMatchedBases,
    bulkDeselectMatchedBases,
    bulkSelectHighTierBases,
    clearSelectedBases,
    openBulkPasteBasesModal,
    previewBulkPasteBases,
    applyBulkPasteBases,
    addProRule,
    addQuickTemplateRule,
    importLocalFilterFile,
    toggleRuleOpen,
    setRuleField,
    setRuleBuiltinSound,
    pickRuleUploadedSound,
    previewRuleCustomAudio,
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
    unbindTierAudio,
    previewTierAudio,
    fillDefaultVoices,
    clearAllVoices,
    speakChinese,
    playBuiltinSound,
    playAudioBase64,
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
