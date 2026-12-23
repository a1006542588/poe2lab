/* ==========================================================================
   流放实验室桌面悬浮助手 · 前端交互控制器 (window.PoE2OverlayUI)
   ========================================================================== */

(function () {
  const TABS = ["price", "maps", "stash", "patches", "community", "modules", "macros", "campaign", "settings", "manual"];

  const VIEW_META = {
    price: ["查价与 AI 识装", "Ctrl+D 多档查价 · 词缀价值拆解 · Alt+X 截图识装 · Alt+G 祭祀/地面估价"],
    maps: ["刷图 HUD 与收益榜", "Client.txt 实时计时 · 透明穿透 HUD · 开荒跟图与交易账本"],
    stash: ["仓库估值与盯盘", "公开仓直拉 · Alt+V AI 扫私人仓 · 通货/暗金价格提醒"],
    patches: ["客户端补丁工坊", "国际服完整汉化 · 航海33符文Banana图标 · 图标重绘 · 1-20 阿拉伯数字 · 词缀真彩 · 自动刷价"],
    community: ["社区分享中心", "玩家共建 · 国服物价表 · 补丁配置 · 掉落过滤 · BD 构筑 · 引路石正则 · 伤害公式"],
    modules: ["自由功能模块中心", "开源社区按需启停 · 词缀拆解 · 祭祀/探险扫价 · 灵魂之井选词 · 开荒跟图 HUD · 密语交易管家"],
    macros: ["指令 · 正则 · 换汇", "单键单动作指令 · 引路石双语避坑正则 · 实时汇率换算"],
    campaign: ["1.0 开荒奖励清单", "Alt+C 随时呼出核对永久天赋点、精魂与元素抗性"],
    settings: ["双服 · 热键 · 构筑", "国际服/国服配置 · 全局热键诊断 · PoB2 换装算伤"],
    manual: ["使用说明与排障", "无边框设置 · 关闭官方 AI 助手防冲突 · 快捷键速查"],
  };

  function getViewMeta(tab) {
    if (tab === "patches") {
      const isCn = STATE.config.realm === "cn";
      return [
        "客户端补丁工坊",
        isCn
          ? "图标重绘 · 1-20 阿拉伯数字 · 词缀真彩 · 航海挖坟直显 · 自动刷价"
          : "国际服完整汉化 · 图标重绘 · 1-20 阿拉伯数字 · 词缀真彩 · 航海挖坟直显 · 自动刷价",
      ];
    }
    return VIEW_META[tab] || null;
  }

  const REGEX_PRESETS = [
    { id: "no_regen", kind: "avoid", label: "无法回复/再生生命魔力", cn: "无法(回复|再生)", en: "cannot reg" },
    { id: "minus_max", kind: "avoid", label: "玩家抗性上限降低", cn: "抗性上限", en: "maximum player res" },
    { id: "elem_pen", kind: "avoid", label: "怪物元素抗性穿透", cn: "穿透", en: "penetrates" },
    { id: "less_rec", kind: "avoid", label: "生命/护盾总回复速度总降", cn: "回复速度总降", en: "less recovery" },
    { id: "extra_crit", kind: "avoid", label: "怪物暴击与爆伤加成", cn: "怪物暴击", en: "critical" },
    { id: "less_def", kind: "avoid", label: "护甲/闪避/护盾总降", cn: "护甲，闪避", en: "less armour" },
    { id: "temporal", kind: "avoid", label: "时空锁链诅咒", cn: "时空锁链", en: "temporal chains" },
    { id: "ele_weak", kind: "avoid", label: "元素要害诅咒", cn: "元素要害", en: "elemental weakness" },
    { id: "burning_g", kind: "avoid", label: "点燃/冰缓/感电地面", cn: "地面", en: "patches of" },
    { id: "want_quant", kind: "want", label: "高物品数量 / 稀有度", cn: "稀有度|数量", en: "rarity|quantity" },
    { id: "want_pack", kind: "want", label: "高怪物群规模 / 稀有怪", cn: "怪物群|稀有怪物", en: "pack size|rare monsters" },
    { id: "want_breach", kind: "want", label: "含裂隙 / 仪式 / 惊悸", cn: "裂隙|仪式|惊悸|亢奋", en: "breach|ritual|delirious" },
    { id: "want_waystone", kind: "want", label: "高引路石掉落几率", cn: "引路石", en: "waystone" },
    { id: "want_corrupted", kind: "want", label: "已腐化 (瓦尔 8词/9词常见)", cn: "已腐化", en: "corrupted" },
    { id: "want_zero_revive", kind: "want", label: "0 复活 (高词缀满词图)", cn: "复活.*0", en: "revives.*0" },
  ];

  const WAYSTONE_REGEX_QUICK_PRESETS = {
    high_mod_safe: {
      label: "8词/9词高词缀引路石 (含避坑)",
      en: '"corrupted" "revives.*0|quantity|rarity.*([89]\\d|\\d{3})|drop.*[3-9]\\d\\d" "!cannot reg|maximum player res|penetrates"',
      cn: '"已腐化" "复活.*0|数量|稀有度.*([89]\\d|\\d{3})|引路石.*[3-9]\\d\\d" "!无法(回复|再生)|抗性上限|穿透"',
      selectedIds: ["want_corrupted", "want_zero_revive", "want_quant", "no_regen", "minus_max", "elem_pen"],
    },
    high_mod_raw: {
      label: "8词/9词纯高词缀引路石",
      en: '"corrupted" "revives.*0|quantity|rarity.*([89]\\d|\\d{3})|drop.*[3-9]\\d\\d"',
      cn: '"已腐化" "复活.*0|数量|稀有度.*([89]\\d|\\d{3})|引路石.*[3-9]\\d\\d"',
      selectedIds: ["want_corrupted", "want_zero_revive", "want_quant"],
    },
  };

  const CAMPAIGN_10 = [
    { id: "a1_beira", act: "第一章", zone: "清风原野", boss: "腐烂群落的贝拉", reward: "永久 +10% 冰霜抗性", pts: 0, spirit: 0 },
    { id: "a1_crowbell", act: "第一章", zone: "猎场", boss: "鸦铃", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "a1_mistking", act: "第一章", zone: "弗雷索恩", boss: "迷雾之王", reward: "永久 +30 精魂", pts: 0, spirit: 30 },
    { id: "a1_candlemass", act: "第一章", zone: "奥格姆庄园", boss: "活体仪祭烛台", reward: "永久 +20 最大生命", pts: 0, spirit: 0 },
    { id: "a1_una", act: "第一章", zone: "奥格姆农田", boss: "尤娜的鲁特琴", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "a2_kabala", act: "第二章", zone: "凯斯", boss: "纠缠之蛇卡巴拉", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "a2_relic", act: "第二章", zone: "泰坦石谷", boss: "双圣物祭坛", reward: "永久护符充能 / 魔力药剂二选一", pts: 0, spirit: 0 },
    { id: "a2_sisters", act: "第二章", zone: "戴斯哈尖塔", boss: "加鲁坎姐妹神殿", reward: "永久 +10% 闪电抗性", pts: 0, spirit: 0 },
    { id: "a2_letter", act: "第二章", zone: "戴斯哈", boss: "终末之书 (遗落的信)", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "a2_trial", act: "第二章", zone: "丝克玛试炼 1 层", boss: "巴尔巴拉试炼币", reward: "第 1 次升华 (+2 升华点)", pts: 0, spirit: 0 },
    { id: "a3_mighty", act: "第三章", zone: "丛林遗迹", boss: "巨拳银背猩猩", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "a3_ignagduk", act: "第三章", zone: "阿扎克泥沼", boss: "泥沼女巫伊格纳杜克", reward: "永久 +30 精魂", pts: 0, spirit: 30 },
    { id: "a3_venom", act: "第三章", zone: "毒液地穴", boss: "塞尔维的毒液药剂", reward: "永久三选一 (晕眩/异常/回魔)", pts: 0, spirit: 0 },
    { id: "a3_blackjaw", act: "第三章", zone: "吉卡尼机械所", boss: "残存者黑颚", reward: "永久 +10% 火焰抗性", pts: 0, spirit: 0 },
    { id: "a3_chaos", act: "第三章", zone: "混沌试炼 4 轮", boss: "奇美拉最后通牒", reward: "第 2 次升华 (+2 升华点)", pts: 0, spirit: 0 },
    { id: "a3_heart", act: "第三章", zone: "阿戈拉特", boss: "献祭之心祭坛", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "a4_isle1", act: "第四章", zone: "卡鲁群岛 · 鲸骨岛", boss: "群岛支线首领", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "a4_isle2", act: "第四章", zone: "卡鲁群岛 · 元素祭坛", boss: "群岛抗性纹身试炼", reward: "永久元素/混沌抗性纹身", pts: 0, spirit: 0 },
    { id: "a4_main", act: "第四章", zone: "卡鲁群岛 · 终章前要塞", boss: "主线高阶守卫", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "int_spirit40", act: "间章 / 终局前", zone: "间章三部曲", boss: "间章隐藏灵体首领", reward: "永久 +40 精魂 (满 100 基础)", pts: 0, spirit: 40 },
    { id: "int_sk1", act: "间章 / 终局前", zone: "间章一 · 支线首领", boss: "间章技能书 1", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "int_sk2", act: "间章 / 终局前", zone: "间章二 · 支线首领", boss: "间章技能书 2", reward: "永久 +2 天赋技能点", pts: 2, spirit: 0 },
    { id: "int_sk3", act: "间章 / 终局前", zone: "间章三 · 支线首领", boss: "间章技能书 3 & 4", reward: "永久 +4 天赋技能点", pts: 4, spirit: 0 },
    { id: "end_asc", act: "终局准备", zone: "丝克玛 3–4 层 / 混沌 10 轮", boss: "巅峰试炼首领", reward: "第 3 & 第 4 次升华 (满 8 点)", pts: 0, spirit: 0 },
  ];

  const STATE = {
    activeTab: "price",
    config: {
      realm: "global",
      global_league: "Standard",
      cn_league: "瓦尔克拉斯征服者",
      cn_de_rate: 0,
      cn_mult: 1.0,
      hotkeys_enabled: true,
      hotkeys_game_only: true,
      auto_elevate_admin: false,
      always_on_top: true,
      compact_mode: false,
      campaign_active_char: "1.0 主号",
      campaign_chars: { "1.0 主号": {} },
    },
    market: {
      league: "Standard",
      league_cn: "标准永恒",
      updated_at: "演示预览",
      rates: { divine_to_exalted: 158, divine_to_chaos: 62 },
      item_count: 415,
      auto_refresh: { interval_min: 30 },
      cn_live: { available: false, item_count: 0 },
      top_items: [
        { name_cn: "神圣石", name_en: "Divine Orb", category: "通货", divine: 1.0, chaos: 62.0, exalted: 158.0, change_7d_pct: 2.1 },
        { name_cn: "消减预兆", name_en: "Omen of Whittling", category: "预兆/仪式", divine: 3.45, chaos: 213.9, exalted: 545.1, change_7d_pct: 8.6 },
        { name_cn: "左旋消抹预兆", name_en: "Omen of Sinistral Erasure", category: "预兆/仪式", divine: 2.15, chaos: 133.3, exalted: 339.7, change_7d_pct: -3.2 },
        { name_cn: "完美工匠石(技能孔)", name_en: "Perfect Jeweller's Orb", category: "通货", divine: 1.85, chaos: 114.7, exalted: 292.3, change_7d_pct: 5.4 },
        { name_cn: "破裂宝珠", name_en: "Fracturing Orb", category: "通货", divine: 0.92, chaos: 57.0, exalted: 145.4, change_7d_pct: 1.8 },
        { name_cn: "光明预兆", name_en: "Omen of Light", category: "预兆/仪式", divine: 1.48, chaos: 91.8, exalted: 233.8, change_7d_pct: 4.5 },
        { name_cn: "远古颚骨", name_en: "Ancient Jawbone", category: "亵渎骨头", divine: 0.42, chaos: 26.0, exalted: 66.4, change_7d_pct: -1.4 },
      ],
    },
    maps: null,
    farming: null,
    stash: null,
    patches: null,
    windowMaximized: false,
    pricePatchAutoSync: {
      enabled: true,
      interval_hours: 6,
      last_active_interval_hours: 6,
      pending_after_exit: false,
      running: false,
      last_auto_sync_at: "",
      last_auto_sync_msg: "",
    },
    account: {
      authenticated: false,
      user: null,
      quota: null,
      notifications: { unread_count: 0, celebration: null },
      bonus_text_quota: 0,
      bonus_vision_quota: 0,
      badges: [],
      equipped_badge: "",
      equipped_badge_label: "",
    },
    update: { status: "unknown", update_available: false, current_core: "1.3.1", current_hotfix: "1.3.1.0", latest_core: "1.3.1", latest_hotfix: "1.3.1.0", changelog: [] },
    hotkeys: null,
    lastPriceRes: null,
    activeWhisper: null,
    regexLang: "cn",
    regexSelected: new Set(["no_regen", "minus_max"]),
    regexQuickPreset: null,
    regexCustomText: "",
    regexPresets: [],
    regexActivePresetId: "",
    regexUpdatedAt: 0,
    regexHydrated: false,
    campFilter: "all",
  };

  function hasBridge() {
    return Boolean(window.pywebview && window.pywebview.api);
  }

  async function apiCall(method, ...args) {
    if (hasBridge() && typeof window.pywebview.api[method] === "function") {
      return await window.pywebview.api[method](...args);
    }
    return null;
  }

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function fmtDur(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const r = s % 60;
    return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  }

  let toastTimer = null;
  function toast(msg) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove("show"), 2600);
  }

  /* ==================== Accessible Tabs (Modern Web Guidance) ==================== */
  function initTabs() {
    const tablist = document.getElementById("main-tablist");
    if (!tablist) return;
    const buttons = Array.from(tablist.querySelectorAll('[role="tab"]'));
    buttons.forEach((btn) => {
      btn.addEventListener("click", () => switchTab(btn.dataset.tab));
      btn.addEventListener("keydown", (e) => {
        const idx = buttons.indexOf(btn);
        let next = -1;
        if (e.key === "ArrowRight" || e.key === "ArrowDown") next = (idx + 1) % buttons.length;
        else if (e.key === "ArrowLeft" || e.key === "ArrowUp") next = (idx - 1 + buttons.length) % buttons.length;
        else if (e.key === "Home") next = 0;
        else if (e.key === "End") next = buttons.length - 1;
        if (next >= 0) {
          e.preventDefault();
          buttons[next].focus();
          switchTab(buttons[next].dataset.tab);
        }
      });
    });

    // Esc closes open modal first, otherwise hides overlay cleanly back to PoE2
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") {
        const mPc = document.getElementById("modal-patch-conflict");
        if (mPc && !mPc.hidden) {
          cancelPatchConflict();
          return;
        }
        const mPal = document.getElementById("modal-price-palette");
        if (mPal && !mPal.hidden) {
          closePricePaletteModal();
          return;
        }
        const mCpBulk = document.getElementById("modal-cp-bulk");
        if (mCpBulk && !mCpBulk.hidden) {
          window.PoE2CustomPrices && window.PoE2CustomPrices.closeBulkModal();
          return;
        }
        const mCommOpen = ["modal-comm-detail", "modal-comm-publish", "modal-comm-report"].some((id) => {
          const el = document.getElementById(id);
          return el && !el.hidden;
        });
        if (mCommOpen) {
          window.PoE2DesktopCommunity && window.PoE2DesktopCommunity.closeModals();
          return;
        }
        const mAcc = document.getElementById("modal-account");
        const mUpd = document.getElementById("modal-update");
        const mWish = document.getElementById("modal-wish-quick");
        if ((mAcc && !mAcc.hidden) || (mUpd && !mUpd.hidden) || (mWish && !mWish.hidden)) {
          closeModals();
          return;
        }
        const tag = (document.activeElement?.tagName || "").toLowerCase();
        if (tag === "input" || tag === "textarea" || tag === "select") {
          document.activeElement.blur();
          return;
        }
        hideToGame();
      }
    });
  }

  function switchTab(tab) {
    const t = TABS.includes(tab) ? tab : "price";
    STATE.activeTab = t;
    const meta = getViewMeta(t);
    if (meta) {
      const ttl = document.getElementById("active-view-title");
      const sub = document.getElementById("active-view-sub");
      if (ttl) ttl.textContent = meta[0];
      if (sub) sub.textContent = meta[1];
    }
    TABS.forEach((k) => {
      const btn = document.getElementById("tab-" + k);
      const panel = document.getElementById("panel-" + k);
      const isCur = k === t;
      if (btn) {
        btn.setAttribute("aria-selected", isCur ? "true" : "false");
        btn.setAttribute("tabindex", isCur ? "0" : "-1");
      }
      if (panel) panel.classList.toggle("active", isCur);
    });
    if (t === "maps") refreshMaps();
    if (t === "stash") refreshStash();
    if (t === "patches") {
      refreshPatches();
      checkPricePatchStatus();
    }
    if (t === "community") {
      window.PoE2DesktopCommunity && window.PoE2DesktopCommunity.onTabActivated();
    }
    if (t === "modules") {
      window.PoE2FeatureModules && window.PoE2FeatureModules.onTabActivated();
    }
    if (t === "settings") refreshHotkeys();
  }

  function switchSubTab(group, sub) {
    let targetSub = sub;
    if (group === "patches" && (targetSub === "i18n" || targetSub === "ini")) {
      targetSub = "utilities";
    }
    document.querySelectorAll(`.sub-seg-btn[data-sub-group="${group}"]`).forEach((btn) => {
      const isCur = btn.dataset.sub === targetSub;
      btn.setAttribute("aria-selected", isCur ? "true" : "false");
      if (btn.getAttribute("role") === "tab") {
        btn.setAttribute("tabindex", isCur ? "0" : "-1");
      }
    });
    document.querySelectorAll(`.sub-pane[data-sub-pane^="${group}:"]`).forEach((pane) => {
      pane.classList.toggle("active", pane.dataset.subPane === `${group}:${targetSub}`);
    });
    if (group === "maps" && targetSub === "board") refreshStrategyBoard();
    if (group === "settings" && targetSub === "hotkeys") refreshHotkeys();
    if (group === "stash" && targetSub === "alerts") renderPriceAlerts();
    if (group === "stash" && targetSub === "bag") ensureTabletGuideRendered();
    if (group === "patches" && targetSub === "filter") {
      ensureDesktopFilterProMounted();
    }
    if (group === "patches" && targetSub === "custom_prices") {
      window.PoE2CustomPrices && window.PoE2CustomPrices.mount();
    }
    if (group === "patches" && targetSub === "custom") {
      if (!PP_CUSTOM.catalog) {
        ensurePatchCustomCatalog().then(() => renderPatchCustomizer());
      } else {
        renderPatchCustomizer();
      }
    }
  }

  /* ==================== Realm & Telemetry ==================== */
  let _lastSettingsRealm = "";
  let _lastManualRealmAt = 0;
  let _lastManualRealmVal = "";

  function syncRealmScopedUi(isCn) {
    const realmKey = isCn ? "cn" : "global";

    // Sub-Tab 5 button label adapts cleanly to active realm
    const utilBtn = document.getElementById("pp-subtab-utilities")
      || document.querySelector('.sub-seg-btn[data-sub-group="patches"][data-sub="utilities"]');
    if (utilBtn) {
      utilBtn.textContent = isCn ? "稳帧优化 · 工具" : "汉化 · 油猴 · 稳帧";
    }

    // Patch Workshop titlebar subtitle adapts dynamically
    if (STATE.activeTab === "patches") {
      const subEl = document.getElementById("active-view-sub");
      const meta = getViewMeta("patches");
      if (subEl && meta) subEl.textContent = meta[1];
    }

    // Settings page primary/secondary dual-realm blocks (active pinned top & expanded)
    const gBlock = document.getElementById("set-block-global");
    const cBlock = document.getElementById("set-block-cn");
    const gBadge = document.getElementById("set-badge-global");
    const cBadge = document.getElementById("set-badge-cn");
    const realmChanged = _lastSettingsRealm !== realmKey;
    _lastSettingsRealm = realmKey;

    if (gBlock) {
      gBlock.classList.toggle("is-primary", !isCn);
      gBlock.classList.toggle("is-secondary", isCn);
      if (realmChanged) gBlock.open = !isCn;
    }
    if (cBlock) {
      cBlock.classList.toggle("is-primary", isCn);
      cBlock.classList.toggle("is-secondary", !isCn);
      if (realmChanged) cBlock.open = isCn;
    }
    if (gBadge) {
      gBadge.textContent = !isCn ? "当前激活服区" : "备用服区 · 点击展开";
      gBadge.className = "pill realm-block-badge" + (!isCn ? " pill-cyan" : "");
    }
    if (cBadge) {
      cBadge.textContent = isCn ? "当前激活服区" : "备用服区 · 点击展开";
      cBadge.className = "pill realm-block-badge" + (isCn ? " pill-crimson" : "");
    }

    // Waystone Mod-Count Overlay entry buttons: hidden until GGG official OAuth API is approved
    document.querySelectorAll('[data-ws-grid-btn="1"]').forEach((btn) => {
      btn.hidden = true;
    });
  }

  function renderRealmAndTelemetry() {
    const isCn = STATE.config.realm === "cn";
    document.body.dataset.realm = isCn ? "cn" : "global";
    const btnG = document.getElementById("btn-realm-global");
    const btnC = document.getElementById("btn-realm-cn");
    if (btnG) btnG.className = "realm-btn" + (!isCn ? " active-global" : "");
    if (btnC) btnC.className = "realm-btn" + (isCn ? " active-cn" : "");

    const btnPin = document.getElementById("btn-pin");
    if (btnPin) btnPin.classList.toggle("active", Boolean(STATE.config.always_on_top));
    const btnCmp = document.getElementById("btn-compact");
    if (btnCmp) btnCmp.classList.toggle("active", Boolean(STATE.config.compact_mode));
    document.body.classList.toggle("compact-mode", Boolean(STATE.config.compact_mode));
    syncRealmScopedUi(isCn);
    syncGlobalZhUiState();

    const m = STATE.market || {};
    const rt = m.rates || {};
    const cfgCnDe = Number(STATE.config.cn_de_rate || 0);
    const intlDe = Number(rt.divine_to_exalted || 180);
    const intlDc = Number(rt.divine_to_chaos || 60);
    const cpRates = window.PoE2CustomPrices && typeof window.PoE2CustomPrices.getEffectiveRates === "function"
      ? window.PoE2CustomPrices.getEffectiveRates(isCn ? "cn" : "global")
      : null;
    const cpCnCnt = window.PoE2CustomPrices && typeof window.PoE2CustomPrices.getCustomizedCount === "function"
      ? window.PoE2CustomPrices.getCustomizedCount("cn")
      : 0;
    const cnLive = m.cn_live || {};
    const cnLiveCnt = Number(cnLive.item_count || 0);
    const cnLiveDe = Number((cnLive.rates || {}).divine_to_exalted || 0);
    const cnLiveDc = Number((cnLive.rates || {}).divine_to_chaos || 0);
    const hasCnLive = Boolean(isCn && (cnLive.full || (cnLive.available && cnLiveCnt >= 50)) && cnLiveDe > 10);
    const baseCnDe = hasCnLive ? cnLiveDe : (cfgCnDe > 10 ? cfgCnDe : intlDe);
    const baseCnDc = (hasCnLive && cnLiveDc > 0.5) ? cnLiveDc : intlDc;
    const d2e = cpRates && cpRates.isCustomDe ? cpRates.d2e : (isCn ? baseCnDe : intlDe);
    const d2c = cpRates && cpRates.isCustomDc ? cpRates.d2c : (isCn ? baseCnDc : intlDc);
    const hasCnCustom = isCn && (Boolean(cpRates && (cpRates.isCustomDe || cpRates.isCustomDc)) || cpCnCnt > 0);

    const telRealm = document.getElementById("tel-realm-text");
    const telRate = document.getElementById("tel-rate");
    const telTime = document.getElementById("tel-sync-time");
    const telDot = document.getElementById("tel-dot");
    if (telRealm) {
      if (isCn) {
        const hasCookie = Boolean((STATE.config.cn_poesessid || "").trim());
        telRealm.textContent = hasCnCustom
          ? (hasCnLive ? `腾讯国服 · 实盘 + 自定 ${cpCnCnt} 项` : `腾讯国服 · 自定 ${cpCnCnt} 项`)
          : (hasCnLive ? `腾讯国服 · ${cnLiveCnt} 项实盘` : "腾讯国服 · 国际服物价参考");
        telRealm.title = hasCnLive
          ? `腾讯国服已接入 ${cnLiveCnt} 项实时校验行情（每 30 分钟自动刷新）；玩家在「自定义物价」设置的单品/汇率仍保持最高优先级`
          : (hasCookie
            ? `腾讯国服：装备/暗金直连国服官盘 (${STATE.config.cn_league || "瓦尔克拉斯征服者"})；可在「补丁工坊 → 自定义物价」自由改价或社区抄作业`
            : `可在「补丁工坊 → 自定义物价」一键自由覆盖国服通货/暗金/引路石价格，或从社区分享直接抄作业`);
        if (telDot) telDot.className = "status-dot";
      } else {
        const mins = Number((m.auto_refresh || {}).interval_min || 30);
        telRealm.textContent = `国际服 · ${mins}m 自动同步`;
        telRealm.title = `国际服 (${m.league_cn || m.league || "Standard"}) · 每 ${mins} 分钟自动同步`;
        if (telDot) telDot.className = "status-dot";
      }
    }
    if (telRate) telRate.textContent = isCn
      ? `1D ≈ ${d2e.toFixed(0)}E ≈ ${d2c.toFixed(1)}C（${hasCnCustom ? "国服自定" : (hasCnLive ? "国服实盘" : "国际服参考")}）`
      : `1D ≈ ${d2e.toFixed(0)}E ≈ ${d2c.toFixed(1)}C`;
    if (telTime) telTime.textContent = `同步：${(isCn && hasCnLive && cnLive.updated_at) ? cnLive.updated_at : (m.updated_at || "—")}`;

    const convTag = document.getElementById("conv-realm-tag");
    if (convTag) convTag.textContent = isCn
      ? (hasCnCustom ? `国服自定汇率 1D≈${d2e.toFixed(0)}E` : (hasCnLive ? `国服实盘 1D≈${d2e.toFixed(0)}E` : `国际服物价参考 1D≈${d2e.toFixed(0)}E`))
      : `国际服实时 1D≈${d2e.toFixed(0)}E`;
    const cnBannerPriceChip = document.getElementById("cn-banner-price-chip");
    if (cnBannerPriceChip) {
      cnBannerPriceChip.textContent = hasCnLive
        ? `③ 窗口化全屏 · 国服实盘已接入（${cnLiveCnt} 项 · 1D≈${d2e.toFixed(0)}E）`
        : "③ 窗口化全屏 · 通货/补丁采用国际服实时物价参考";
    }
    const ppPriceCnBadge = document.getElementById("pp-price-cn-badge");
    if (ppPriceCnBadge) {
      ppPriceCnBadge.textContent = hasCnLive ? `国服实盘 (${cnLiveCnt}项)` : "国际服实时物价参考";
    }
    const cnGuideTitle = document.getElementById("cn-guide-price-title");
    const cnGuideDesc = document.getElementById("cn-guide-price-desc");
    if (cnGuideTitle && cnGuideDesc) {
      if (hasCnLive) {
        cnGuideTitle.textContent = `国服物价口径说明（已接入 ${cnLiveCnt} 项国服实盘）`;
        cnGuideDesc.innerHTML = `已自动接入 <strong>${cnLiveCnt} 项</strong>国服每小时校验行情（覆盖全部通货、熔炉印记、预兆、精华、符文、灵核、血脉辅助与雕像，当前 <strong>1D ≈ ${d2e.toFixed(0)}E</strong>）；你在「自定义物价工坊」设定的单品/汇率仍保持最高优先级，未覆盖的传奇暗金与先驱碑牌自动参考国际服实时行情。`;
      } else {
        cnGuideTitle.textContent = "国服物价口径说明（国际服实时物价参考）";
        cnGuideDesc.innerHTML = "当国服实盘源暂未同步时，通货/印记/石板/补丁/过滤/仓库估值自动参考<strong>国际服 30 分钟实时行情</strong>；装备与暗金单件查价及 <kbd>Alt+S</kbd> 市集搜索直连国服官方集市。";
      }
    }
    syncCnGuideUi();
    renderTopMarket();
    updateConverter();
    if (typeof renderPriceCurrencyStudio === "function") {
      renderPriceCurrencyStudio();
    }
  }

  function _applyRealmSyncPayload(targetRealm, payload, opts = {}) {
    const next = targetRealm === "cn" ? "cn" : "global";
    const isCn = next === "cn";
    const data = payload && typeof payload === "object" ? payload : null;

    if (data && data.config && typeof data.config === "object") {
      STATE.config = Object.assign(STATE.config, data.config);
    }
    STATE.config.realm = next;
    STATE.regexLang = isCn ? "cn" : "en";

    if (data && data.market && data.market.item_count) {
      STATE.market = data.market;
    }

    const stashAcctInp = document.getElementById("stash-acct-inp");
    if (stashAcctInp && document.activeElement !== stashAcctInp) {
      stashAcctInp.value = isCn ? (STATE.config.account_name_cn || "") : (STATE.config.account_name_global || "");
    }

    if (data && data.config) {
      hydrateSettingsForm();
    }

    renderRealmAndTelemetry();
    renderRegexBuilder();

    if (data && data.patches) {
      renderPatchesOverview(data.patches);
    } else if (!opts.skipFallbackRefresh && hasBridge()) {
      refreshPatches();
    }

    if (data && data.stash) {
      renderStash(data.stash);
    } else if (!opts.skipFallbackRefresh && hasBridge() && (opts.forceRefreshAll || STATE.activeTab === "stash")) {
      refreshStash();
    }

    if (data && data.farming) {
      renderFarmingAndHud(data.farming, data.hud_state || null);
    }

    if (data && data.maps) {
      renderMaps(data.maps);
    } else if (!opts.skipFallbackRefresh && hasBridge() && (opts.forceRefreshAll || STATE.activeTab === "maps")) {
      refreshMaps();
    }

    if (!opts.skipStatusCheck) {
      checkPricePatchStatus();
    }
    renderPriceAlerts();

    if (!opts.skipFilterSync && window.PoE2FilterPro && typeof window.PoE2FilterPro.syncRealm === "function") {
      try {
        window.PoE2FilterPro.syncRealm(next);
      } catch (e) {
        console.warn("[PoE2OverlayUI] FilterPro.syncRealm failed:", e);
      }
    }
    if (window.PoE2CustomPrices && typeof window.PoE2CustomPrices.onRealmChanged === "function") {
      window.PoE2CustomPrices.onRealmChanged(next);
    }
  }

  async function setRealm(realm) {
    const next = realm === "cn" ? "cn" : "global";
    const isCn = next === "cn";
    _lastManualRealmVal = next;
    _lastManualRealmAt = Date.now();

    STATE.config.realm = next;
    STATE.regexLang = isCn ? "cn" : "en";
    renderRealmAndTelemetry();
    renderRegexBuilder();

    let res = null;
    if (hasBridge()) {
      res = await apiCall("set_realm", next);
      if (!res) {
        await apiCall("update_config", { realm: next });
      }
    }

    _lastManualRealmAt = Date.now();
    _applyRealmSyncPayload(next, res, { skipStatusCheck: false, skipFallbackRefresh: false });
    if (isCn) {
      const bannerEl = document.getElementById("official-ai-banner");
      if (bannerEl) bannerEl.hidden = false;
      syncCnGuideUi();
      const isAdminNow = Boolean(STATE.hotkeys?.uipi?.is_admin);
      if (!isAdminNow) {
        openCnGuideModal();
      } else {
        toast("已切换至：腾讯国服 CN（已管理员运行 · 通货参考国际服实时物价）");
      }
    } else {
      toast("已切换至：国际服 Global");
    }
  }

  async function toggleCompact() {
    const next = !STATE.config.compact_mode;
    STATE.config.compact_mode = next;
    await apiCall("set_window_mode", next);
    renderRealmAndTelemetry();
    toast(next ? "已切换：紧凑悬浮模式 (480px)" : "已切换：完整工作台模式 (1480px)");
  }

  function onWindowState(st) {
    const isMax = Boolean(st?.maximized);
    STATE.windowMaximized = isMax;
    const shell = document.querySelector(".app-shell");
    if (shell) shell.classList.toggle("is-maximized", isMax);
    const btn = document.getElementById("btn-maximize");
    if (btn) {
      btn.title = isMax ? "还原窗口大小（双击顶栏也可切换）" : "最大化窗口（双击顶栏也可切换）";
      btn.classList.toggle("active", isMax);
    }
  }

  async function toggleMaximize() {
    const res = await apiCall("toggle_maximize");
    if (res && typeof res.maximized === "boolean") {
      onWindowState(res);
    } else if (!hasBridge()) {
      onWindowState({ maximized: !STATE.windowMaximized });
    }
  }

  function initResizeHandles() {
    const handles = document.querySelectorAll("[data-resize-edge]");
    if (!handles.length) return;
    handles.forEach((el) => {
      if (el.dataset.resizeBound) return;
      el.dataset.resizeBound = "1";
      let activeEdge = "";
      let activePid = -1;
      let rafId = 0;
      let inFlight = false;
      let useFallback = false;
      let startScreenX = 0;
      let startScreenY = 0;
      let startRect = null;
      let lastClientScreenX = 0;
      let lastClientScreenY = 0;

      const stepResize = async () => {
        rafId = 0;
        if (!activeEdge || inFlight) return;
        inFlight = true;
        try {
          if (!useFallback) {
            await apiCall("step_interactive_resize");
          } else if (startRect) {
            const dpr = Math.max(1, Number(window.devicePixelRatio || 1));
            const dx = Math.round((lastClientScreenX - startScreenX) * dpr);
            const dy = Math.round((lastClientScreenY - startScreenY) * dpr);
            let nx = startRect.x;
            let ny = startRect.y;
            let nw = startRect.w;
            let nh = startRect.h;
            if (activeEdge.includes("e")) nw = Math.max(460, startRect.w + dx);
            if (activeEdge.includes("s")) nh = Math.max(580, startRect.h + dy);
            if (activeEdge.includes("w")) {
              nw = Math.max(460, startRect.w - dx);
              nx = startRect.x + (startRect.w - nw);
            }
            if (activeEdge.includes("n")) {
              nh = Math.max(580, startRect.h - dy);
              ny = startRect.y + (startRect.h - nh);
            }
            await apiCall("set_window_rect", nx, ny, nw, nh);
          }
        } finally {
          inFlight = false;
        }
      };

      el.addEventListener("pointerdown", async (ev) => {
        if (ev.button !== 0 || STATE.windowMaximized || !hasBridge()) return;
        const edge = el.dataset.resizeEdge || "";
        if (!edge) return;
        ev.preventDefault();
        activeEdge = edge;
        activePid = ev.pointerId;
        startScreenX = ev.screenX;
        startScreenY = ev.screenY;
        lastClientScreenX = ev.screenX;
        lastClientScreenY = ev.screenY;
        try { el.setPointerCapture(ev.pointerId); } catch {}
        const res = await apiCall("start_interactive_resize", edge);
        if (res && res.ok) {
          useFallback = false;
          startRect = res;
        } else {
          useFallback = true;
          startRect = await apiCall("get_window_rect");
        }
      });

      el.addEventListener("pointermove", (ev) => {
        if (!activeEdge || ev.pointerId !== activePid) return;
        lastClientScreenX = ev.screenX;
        lastClientScreenY = ev.screenY;
        if (!rafId) {
          rafId = requestAnimationFrame(stepResize);
        }
      });

      const finish = async (ev) => {
        if (!activeEdge || (ev && ev.pointerId !== activePid)) return;
        activeEdge = "";
        activePid = -1;
        startRect = null;
        if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
        try { if (ev) el.releasePointerCapture(ev.pointerId); } catch {}
        await apiCall("end_interactive_resize");
      };

      el.addEventListener("pointerup", finish);
      el.addEventListener("pointercancel", finish);
    });
  }

  function initWorkshopSubtabKeyboard() {
    const tl = document.getElementById("pp-workshop-tablist");
    if (!tl || tl.dataset.kbBound) return;
    tl.dataset.kbBound = "1";
    const tabs = Array.from(tl.querySelectorAll('[role="tab"]'));
    tl.addEventListener("keydown", (ev) => {
      const idx = tabs.findIndex((b) => b.getAttribute("aria-selected") === "true");
      if (idx < 0) return;
      let next = -1;
      if (ev.key === "ArrowRight") next = (idx + 1) % tabs.length;
      else if (ev.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length;
      else if (ev.key === "Home") next = 0;
      else if (ev.key === "End") next = tabs.length - 1;
      if (next >= 0) {
        ev.preventDefault();
        const btn = tabs[next];
        switchSubTab("patches", btn.dataset.sub);
        btn.focus();
      }
    });
  }

  async function togglePin() {
    const next = !STATE.config.always_on_top;
    STATE.config.always_on_top = next;
    await apiCall("update_config", { always_on_top: next });
    renderRealmAndTelemetry();
    toast(next ? "窗口置顶已开启（覆盖在无边框游戏上方）" : "窗口置顶已关闭");
  }

  async function hideToGame() {
    await apiCall("hide_overlay");
  }

  async function quitApp() {
    await apiCall("quit_app");
  }

  async function syncMarketNow() {
    const btn = document.getElementById("btn-sync-now");
    if (btn) { btn.disabled = true; btn.textContent = "同步中…"; }
    try {
      const res = await apiCall("sync_market", true);
      if (res && res.item_count) {
        STATE.market = res;
        renderRealmAndTelemetry();
        toast(`行情已更新：${res.item_count} 项 (${res.league_cn || res.league})`);
      } else {
        toast("预览模式：已显示最新缓存行情");
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "刷新行情"; }
    }
  }

  /* ==================== Price Check & Compare ==================== */
  function renderPriceEmpty() {
    const root = document.getElementById("price-result-root");
    const trRoot = document.getElementById("trade-listings-root");
    if (root) {
      root.innerHTML = `
        <div class="card" style="padding:20px;text-align:center">
          <div style="font-size:14.5px;font-weight:700;color:var(--gold-bright);margin-bottom:6px">准备就绪 · 等待游戏内 Ctrl+D 捕获</div>
          <p class="muted" style="margin:0 0 12px;font-size:12.5px;line-height:1.7">
            切回《流放之路 2》（无边框窗口化），把鼠标移到任意通货、预兆、暗金或稀有装备上按下 <kbd>Ctrl+D</kbd>，这里将瞬间呈现实时市价、词缀中文翻译与换装评估。<br/>
            现在也可以直接点击上方「快速体验样本」立即预览效果。
          </p>
        </div>`;
    }
    if (trRoot) {
      trRoot.innerHTML = `
        <div class="card">
          <div class="card-title"><span>官方 Trade2 在售挂单</span><span class="pill">等待查价</span></div>
          <div class="muted" style="font-size:12px">触发查价后，将自动展示国际服 / 腾讯国服官方集市最低价、中位价与实时在线挂单，并支持一键跳转浏览器细筛。</div>
        </div>`;
    }
  }

  function onPriceLoading(info) {
    const root = document.getElementById("price-result-root");
    const isSnip = info?.mode === "snip";
    if (root) {
      root.innerHTML = `
        <div class="card card-gold" style="padding:20px;text-align:center">
          <div style="font-weight:700;color:var(--gold-bright)">${isSnip ? "🤖 正在调用视觉 AI 识图并核对 1.0 底材/词缀与市价数据库…" : "正在解析装备并拉取实时行情与 1.0 算伤评估…"}</div>
          <div class="dim" style="font-size:12px;margin-top:4px">${isSnip ? "Alt+X / Ctrl+V AI 视觉识装查价模式（自动校准 T 阶并多档询价）" : (info?.mode === "compare" ? "Alt+E 换装对比模式" : "Ctrl+D 极速估价模式")}</div>
        </div>`;
    }
  }

  function rarityClass(r) {
    if (r === "传奇") return "rarity-unique";
    if (r === "通货") return "rarity-currency";
    if (r === "魔法") return "rarity-magic";
    if (r === "宝石") return "rarity-gem";
    return "rarity-rare";
  }

  function onPriceResult(res) {
    STATE.lastPriceRes = res;
    const root = document.getElementById("price-result-root");
    const trRoot = document.getElementById("trade-listings-root");
    if (!root) return;

    if (!res || !res.ok) {
      root.innerHTML = `
        <div class="card" style="border-color:rgba(214,69,80,.55)">
          <div style="font-weight:700;color:var(--crimson-bright);margin-bottom:4px">未完成查价</div>
          <div class="muted" style="font-size:12.5px;line-height:1.65">${esc(res?.error || "未知错误")}</div>
        </div>`;
      return;
    }

    const p = res.parsed || {};
    const mq = res.market_quote;
    const cmp = res.compare || {};
    const tr = res.trade || {};
    const ls = p.local_stats || cmp.local_stats || {};
    const rCls = rarityClass(p.rarity);

    const fmtTradePrice = (divV, exV, sampleListing) => {
      const d = Number(divV || 0);
      const e = Number(exV || 0);
      if (d >= 0.1) return `${d.toFixed(2)} D <span class="dim" style="font-size:12px">(${e.toFixed(e >= 10 ? 0 : 1)}E)</span>`;
      if (e >= 1) return `${e.toFixed(e >= 10 ? 0 : 1)} E${d >= 0.01 ? ` <span class="dim" style="font-size:12px">(${d.toFixed(2)}D)</span>` : ""}`;
      if (sampleListing && sampleListing.amount) {
        return `${esc(sampleListing.amount)} ${esc(sampleListing.currency_short || sampleListing.currency)} <span class="dim" style="font-size:12px">(${e.toFixed(1)}E)</span>`;
      }
      return `${e.toFixed(1)} E`;
    };

    let priceBlock = "";
    if (mq) {
      const ch = Number(mq.change_7d_pct || 0);
      const chColor = ch >= 0 ? "var(--emerald)" : "var(--crimson-bright)";
      priceBlock = `
        <div class="price-hero-grid">
          <div class="price-cell">
            <div class="price-cell-label">单价（神圣石）</div>
            <div class="price-cell-val mono">${Number(mq.unit_divine).toFixed(mq.unit_divine >= 1 ? 2 : 3)} D</div>
          </div>
          <div class="price-cell">
            <div class="price-cell-label">单价（崇高 / 混沌）</div>
            <div class="price-cell-val mono" style="font-size:15px;color:var(--cyan-bright)">${Number(mq.unit_exalted).toFixed(1)} E <span class="dim" style="font-size:11.5px">/ ${Number(mq.unit_chaos).toFixed(1)} C</span></div>
          </div>
          <div class="price-cell">
            <div class="price-cell-label">${mq.stack_size > 1 ? `整组 ×${mq.stack_size} 总价` : "7 日涨跌趋势"}</div>
            <div class="price-cell-val mono" style="font-size:15px;color:${mq.stack_size > 1 ? "var(--gold-bright)" : chColor}">
              ${mq.stack_size > 1 ? `${Number(mq.total_divine).toFixed(2)} D (${Number(mq.total_exalted).toFixed(0)}E)` : `${ch >= 0 ? "+" : ""}${ch.toFixed(1)}%`}
            </div>
          </div>
        </div>
        <div style="padding:7px 12px;border-bottom:1px solid var(--border-subtle);display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;font-size:11.5px">
          <span class="pill pill-gold">${esc(mq.source_tag)}</span>
          <span class="muted">${esc(mq.name_cn)} (${esc(mq.name_en)})</span>
        </div>`;
    } else if (tr.summary && tr.summary.median_ex !== undefined) {
      const tList = tr.listings || [];
      const minD = tr.summary.fair_min_div ?? tr.summary.min_div;
      const minE = tr.summary.fair_min_ex ?? tr.summary.min_ex;
      const medD = tr.summary.fair_median_div ?? tr.summary.median_div;
      const medE = tr.summary.fair_median_ex ?? tr.summary.median_ex;
      priceBlock = `
        <div class="price-hero-grid">
          <div class="price-cell">
            <div class="price-cell-label">${tr.summary.suspect_count ? "官方集市去噪最低" : "官方集市最低挂单"}</div>
            <div class="price-cell-val mono">${fmtTradePrice(minD, minE, tList[0])}</div>
          </div>
          <div class="price-cell">
            <div class="price-cell-label">${tr.summary.suspect_count ? "去噪在售中位价" : "在售中位均价"}</div>
            <div class="price-cell-val mono" style="color:var(--cyan-bright)">${fmtTradePrice(medD, medE, tList[Math.floor(tList.length / 2)])}</div>
          </div>
          <div class="price-cell">
            <div class="price-cell-label">当前在线挂单数</div>
            <div class="price-cell-val mono" style="font-size:16px">${tr.total || 0} 件</div>
          </div>
        </div>`;
    }

    // PoB2 换装对比结果块（仅可穿戴装备展示）
    let cmpBlock = "";
    if (cmp && cmp.ok && !cmp.non_equippable && (cmp.slot_label || cmp.slot)) {
      const d = cmp.deltas || cmp.delta || {};
      const slotLbl = cmp.slot_label || cmp.slot || "";
      if (cmp.has_pob_baseline) {
        const dpsPct = Number(d.dps_pct ?? 0);
        const ehpPct = Number(d.ehp_pct ?? 0);
        const lifeDiff = Number(d.life ?? 0);
        const esDiff = Number(d.energy_shield ?? 0);
        const resSum = Number(d.fire_res ?? 0) + Number(d.cold_res ?? 0) + Number(d.light_res ?? 0);
        cmpBlock = `
          <div style="padding:9px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(92,199,191,.06)">
            <div class="row-between" style="margin-bottom:5px">
              <strong style="font-size:12px;color:var(--cyan-bright)">1.0 换装提升评估${slotLbl ? ` · ${esc(slotLbl)}` : ""}</strong>
              <span class="mono" style="font-size:12px">
                DPS <strong style="color:${dpsPct >= 0 ? "var(--emerald)" : "var(--crimson-bright)"}">${dpsPct >= 0 ? "+" : ""}${dpsPct.toFixed(1)}%</strong>
                &nbsp;·&nbsp;
                EHP <strong style="color:${ehpPct >= 0 ? "var(--emerald)" : "var(--crimson-bright)"}">${ehpPct >= 0 ? "+" : ""}${ehpPct.toFixed(1)}%</strong>
                ${lifeDiff ? ` · 生命 ${lifeDiff > 0 ? "+" : ""}${Math.round(lifeDiff)}` : ""}
                ${esDiff ? ` · 护盾 ${esDiff > 0 ? "+" : ""}${Math.round(esDiff)}` : ""}
                ${resSum ? ` · 元素抗 ${resSum > 0 ? "+" : ""}${Math.round(resSum)}%` : ""}
              </span>
            </div>
            ${cmp.verdict ? `<div class="muted" style="font-size:12px">${esc(cmp.verdict)}</div>` : ""}
          </div>`;
      } else {
        cmpBlock = `
          <div style="padding:9px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(92,199,191,.06)">
            <div class="row-between" style="margin-bottom:4px">
              <strong style="font-size:12px;color:var(--cyan-bright)">1.0 单件装备强度评估${slotLbl ? ` · ${esc(slotLbl)}` : ""}</strong>
              <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.switchTab('settings')">绑定 PoB2 算精确 %DPS →</button>
            </div>
            <div class="muted" style="font-size:12px">${esc(cmp.verdict || "")}</div>
          </div>`;
      }
    }

    const allMods = [
      ...(p.implicits || []).map((m, i) => ({ ...m, _idx: i, _sec: "implicit" })),
      ...(p.explicits || []).map((m, i) => ({ ...m, _idx: i, _sec: "explicit" })),
    ];
    const hasFilterable = allMods.some((m) => Boolean(m.stat_id)) || Boolean(ls.total_dps >= 40 && p.rarity === "稀有");

    const tierBadgeClass = (m) => {
      if (m._sec === "implicit" || m.kind === "implicit") return "mod-tier-badge tier-imp";
      if (m.kind === "fractured") return "mod-tier-badge tier-frac";
      if (m.kind === "desecrated") return "mod-tier-badge tier-des";
      const t = Number(m.tier || 0);
      if (t >= 1 && t <= 2) return "mod-tier-badge tier-hi";
      if (t >= 3 && t <= 4) return "mod-tier-badge tier-mid";
      return "mod-tier-badge tier-lo";
    };

    const renderModRow = (m, globalIdx) => {
      const canFilter = Boolean(m.stat_id);
      const isImp = m._sec === "implicit";
      const cls = isImp ? "implicit" : (m.kind === "fractured" ? "fractured" : "");
      const checked = typeof m.auto_checked === "boolean" ? m.auto_checked : Boolean(m.default_checked);
      const badgeText = m.tier_badge || (isImp ? "基底" : (m.tier ? `T${m.tier}` : ""));
      const tooltip = m.zh !== m.raw ? `原文: ${m.raw}` : "";
      const hasMax = m.max_val !== null && m.max_val !== undefined;
      const hasMin = m.min_val !== null && m.min_val !== undefined;
      const boundKind = hasMax ? "max" : "min";
      const boundVal = hasMax ? m.max_val : m.min_val;
      const boundTitle = hasMax ? "查询上限值（反向/负值词缀）" : "查询最低下限值（默认当前值 85%）";
      return `
        <div class="mod-row ${cls}"${tooltip ? ` title="${esc(tooltip)}"` : ""}>
          <div class="mod-filter-row">
            ${canFilter
              ? `<input type="checkbox" class="mod-filter-check" data-mod-idx="${globalIdx}" data-stat-id="${esc(m.stat_id)}" data-bound="${boundKind}" ${checked ? "checked" : ""} aria-label="勾选此词缀查同款" />`
              : `<span style="width:14px;flex-shrink:0"></span>`}
            ${badgeText ? `<span class="${tierBadgeClass(m)} mono">${esc(badgeText)}</span>` : ""}
            <div class="mod-zh mod-compact-text">${esc(m.zh)}</div>
            ${canFilter && (hasMax || hasMin)
              ? `<input type="number" step="any" class="mod-filter-min mono" id="mod-min-${globalIdx}" value="${esc(boundVal)}" title="${boundTitle}" />`
              : ""}
          </div>
        </div>`;
    };

    let dpsFilterRow = "";
    if (p.rarity === "稀有" && ls.total_dps >= 40) {
      const dpsDef = p.auto_dps_min || Math.round(ls.total_dps * 0.85);
      dpsFilterRow = `
        <div class="mod-row" style="background:rgba(216,168,90,0.08);border-color:rgba(216,168,90,0.34)">
          <div class="mod-filter-row">
            <input type="checkbox" class="mod-filter-check-dps" id="main-dps-chk" ${p.auto_dps_min ? "checked" : ""} aria-label="勾选武器总秒伤筛同款" />
            <span class="mod-tier-badge tier-hi mono">秒伤</span>
            <div class="mod-zh mod-compact-text">武器总 DPS（物理 ${Math.round(ls.pdps || 0)} / 元素 ${Math.round(ls.edps || 0)}）</div>
            <input type="number" step="any" class="mod-filter-min mono" id="main-dps-min" value="${esc(dpsDef)}" title="最低武器总 DPS" />
          </div>
        </div>`;
    }

    const modsHtml = dpsFilterRow + allMods.map((m, idx) => renderModRow(m, idx)).join("");

    const portalUrl = tr.portal_url || ((res.realm || STATE.config.realm) === "cn"
      ? "https://poe.game.qq.com/trade2/search/poe2/"
      : "https://www.pathofexile.com/trade2/search/poe2/");

    // v1.5.0 多档组合报价矩阵 + 危险词缀 + 做装胚子潜力 + 三档卖货定价
    let v15TopHtml = "";
    if (res.ocr_meta?.source_label) {
      v15TopHtml += `<div style="padding:6px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(92,199,191,.08);font-size:11.5px;color:var(--cyan-bright)">📷 ${esc(res.ocr_meta.source_label)}</div>`;
    }
    const mh = res.map_hazards || {};
    if (mh.is_map_item && ((mh.hazards || []).length || (mh.juices || []).length)) {
      const hChips = (mh.hazards || []).map((h) => `<span class="pill ${h.severity === "danger" ? "pill-crimson" : "pill-gold"}" style="margin:2px">⚠ ${esc(h.label)}</span>`).join("");
      const jChips = (mh.juices || []).map((j) => `<span class="pill pill-emerald" style="margin:2px">✦ ${esc(j)}</span>`).join("");
      v15TopHtml += `<div style="padding:7px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(214,69,80,.08)">${hChips}${jChips}</div>`;
    }
    const cp = res.craft_potential || {};
    if (Array.isArray(cp.hints) && cp.hints.length) {
      v15TopHtml += `<div style="padding:6px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(168,85,247,.08);font-size:11.5px;color:#E9D5FF">${cp.hints.map((h) => `<div>${esc(h)}</div>`).join("")}</div>`;
    }
    const matrix = Array.isArray(res.tier_matrix) ? res.tier_matrix : [];
    const activeTierKey = tr.active_tier_key || (matrix.find((x) => (x.listings || []).length)?.key) || (matrix[0]?.key) || "";
    if (matrix.length >= 2) {
      v15TopHtml += `
        <div style="padding:8px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(216,168,90,.05)">
          <div style="font-size:11px;color:var(--gold-bright);font-weight:700;margin-bottom:6px">✨ 自动多档词缀组合报价矩阵（点任意档位即切挂单，无需手动勾词缀）：</div>
          <div style="display:grid;grid-template-columns:repeat(${Math.min(3, matrix.length)},1fr);gap:6px">
            ${matrix.map((row, idx) => `
              <button type="button" class="btn btn-sm ${row.key === activeTierKey ? "btn-primary" : ""}" style="flex-direction:column;align-items:flex-start;padding:7px 9px;height:auto;text-align:left" onclick="PoE2OverlayUI.selectMainTier(${idx})" title="${esc((row.mod_labels || []).join(" + "))}">
                <div style="font-size:11px;opacity:.9">${esc(row.title)}</div>
                <div class="mono" style="font-size:14px;font-weight:800;margin:2px 0">${esc(row.status_text || "—")}</div>
                <div style="font-size:10px;opacity:.78">${row.queried ? `${row.total || 0} 件在售` : esc(row.subtitle || "")}</div>
              </button>`).join("")}
          </div>
          ${res.premium_note ? `<div style="margin-top:6px;font-size:11.5px;color:#FCE2A4">${esc(res.premium_note)}</div>` : ""}
        </div>`;
    }

    root.innerHTML = `
      <div class="item-plate ${rCls}">
        <div class="item-plate-head">
          <div class="item-name">${esc(p.name || p.base_type || "未知物品")}</div>
          ${p.base_type && p.base_type !== p.name ? `<div class="item-base">${esc(p.base_type)}</div>` : ""}
          <div class="row" style="justify-content:center;gap:6px;margin-top:6px;flex-wrap:wrap">
            <span class="pill">${esc(p.rarity || "稀有")}</span>
            ${p.ilvl ? `<span class="pill pill-gold mono">物等 iLvl ${p.ilvl}</span>` : ""}
            ${ls.total_dps > 0 ? `<span class="pill pill-gold mono">总秒伤 ${ls.total_dps} DPS</span>` : ""}
            ${p.stack_size > 1 ? `<span class="pill pill-cyan mono">堆叠 ×${p.stack_size}</span>` : ""}
            ${p.corrupted ? `<span class="pill pill-crimson">已腐化</span>` : ""}
            ${res.realm_notice ? `<span class="pill pill-cyan">${esc(res.realm_notice)}</span>` : ""}
          </div>
        </div>
        ${v15TopHtml}
        ${priceBlock}
        <div id="main-ai-craft-slot"></div>
        ${cmpBlock}
        ${modsHtml ? `<div class="mod-list">${modsHtml}</div>` : ""}
        ${hasFilterable ? `
          <div class="mod-filter-bar">
            <span class="muted" style="font-size:11.5px">勾选词缀与下限（默认 85% 数值），直查官方 Trade2 精确同款</span>
            <button type="button" class="btn btn-primary btn-sm" id="btn-filtered-trade" onclick="PoE2OverlayUI.querySelectedMods()">按勾选词缀精准查同款</button>
          </div>` : ""}
        <div style="padding:9px 12px;border-top:1px solid var(--border-subtle);display:flex;gap:8px;flex-wrap:wrap;justify-content:space-between;align-items:center">
          <div class="row" style="gap:6px;flex-wrap:wrap">
            <button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.openUrl('${esc(portalUrl)}')">在官方集市查看 ↗</button>
            <button type="button" class="btn btn-cyan btn-sm" id="btn-main-ai-craft" onclick="PoE2OverlayUI.askMainQuickCraft()">🤖 浮窗 AI 问做装</button>
            <button type="button" class="btn btn-sm" onclick="PoE2OverlayUI.exportDesktopPoster(true)" title="直接把暗金鉴宝图写入剪贴板，切去 QQ 群按 Ctrl+V 即可发送">📋 复制鉴宝图发群</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.shareCurrentItemLink()" title="登录后生成可点击的 poe2lab.cc/s/xxx 在线鉴宝短链">🔗 在线短链</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.sendCurrentToWebAI()">网页深度做装 ↗</button>
          </div>
          <span class="dim mono" style="font-size:11px">查价时间 ${esc(res.checked_at || "")}</span>
        </div>
      </div>`;

    // Render right-hand Trade2 live listings card
    renderTradeListingsPanel(tr, portalUrl);
  }

  function renderTradeListingsPanel(tr, portalUrl) {
    const trRoot = document.getElementById("trade-listings-root");
    if (!trRoot) return;
    const list = (tr && tr.listings) || [];
    const applied = tr && tr.applied_mods_count ? ` · 已筛 ${tr.applied_mods_count} 词缀` : "";
    if (list.length) {
      const relayPill = tr && tr.via_cloud_relay
        ? `<span class="pill pill-cyan" style="font-size:10.5px;margin-left:5px" title="本机直连超时，已自动通过流放实验室云端加速中转获取匿名公开行情">☁ 云端加速</span>`
        : "";
      trRoot.innerHTML = `
        <div class="card card-cyan">
          <div class="card-title">
            <span>官方集市在售前 ${list.length} 条 (${esc(tr.league || "")}${applied})${relayPill}</span>
            <span class="pill pill-emerald mono">共 ${tr.total || list.length} 件</span>
          </div>
          ${tr.summary && tr.summary.median_ex ? `
            <div class="row-between" style="padding:6px 8px;margin-bottom:6px;border-radius:6px;background:var(--bg-obsidian);font-size:12px;flex-wrap:wrap;gap:6px">
              <span>${tr.summary.suspect_count ? "去噪最低" : "最低"} <strong class="mono" style="color:var(--gold-bright)">${tr.summary.fair_min_div ?? tr.summary.min_div} D (${tr.summary.fair_min_ex ?? tr.summary.min_ex}E)</strong></span>
              <span>${tr.summary.suspect_count ? "去噪均价" : "中位均价"} <strong class="mono" style="color:var(--cyan-bright)">${tr.summary.fair_median_div ?? tr.summary.median_div} D (${tr.summary.fair_median_ex ?? tr.summary.median_ex}E)</strong></span>
              <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.openUrl('${esc(tr.portal_url || portalUrl)}')">浏览器打开 ↗</button>
            </div>
            ${tr.summary.denoise_warning ? `<div style="padding:5px 8px;margin-bottom:6px;border-radius:6px;background:rgba(214,69,80,.12);border:1px solid rgba(214,69,80,.35);color:#FCA5A5;font-size:11.5px">🛡️ ${esc(tr.summary.denoise_warning)}</div>` : ""}
            ${tr.summary.sell_advice ? `
              <div class="row" style="gap:6px;margin-bottom:7px;flex-wrap:wrap">
                <span class="dim" style="font-size:11px">一键定价：</span>
                <button type="button" class="btn btn-ghost btn-sm mono" onclick="PoE2OverlayUI.copyRaw('${esc(tr.summary.sell_advice.fast.note)}','秒出定价')">${esc(tr.summary.sell_advice.fast.label)} ${esc(tr.summary.sell_advice.fast.price)}</button>
                <button type="button" class="btn btn-ghost btn-sm mono" onclick="PoE2OverlayUI.copyRaw('${esc(tr.summary.sell_advice.normal.note)}','均价定价')">${esc(tr.summary.sell_advice.normal.label)} ${esc(tr.summary.sell_advice.normal.price)}</button>
                <button type="button" class="btn btn-ghost btn-sm mono" onclick="PoE2OverlayUI.copyRaw('${esc(tr.summary.sell_advice.patient.note)}','高挂定价')">${esc(tr.summary.sell_advice.patient.label)} ${esc(tr.summary.sell_advice.patient.price)}</button>
              </div>` : ""}` : ""}
          <table class="data-table">
            <thead><tr><th>标价</th><th>崇高</th><th>卖家</th><th>操作</th></tr></thead>
            <tbody>
              ${list.map((l, idx) => `
                <tr style="${l.suspect ? "opacity:.62" : ""}" title="${l.suspect ? esc(l.suspect_reason) : esc(l.indexed || "")}">
                  <td class="mono" style="color:var(--gold-bright);font-weight:700">${esc(l.amount)} ${esc(l.currency_short || l.currency)}</td>
                  <td class="mono">${l.exalted_eq}E</td>
                  <td class="muted">${l.suspect ? "⚠ " : ""}${esc(l.account || "—")}</td>
                  <td><button type="button" class="btn ${l.is_instant_buyout ? "btn-cyan" : "btn-ghost"} btn-sm" style="padding:2px 7px;font-size:11px" onclick="PoE2OverlayUI.travelBuyMain(${idx})">${l.is_instant_buyout ? "🚪 传送买" : "💬 密语"}</button></td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>`;
    } else {
      const isNetTo = Boolean(tr && (tr.is_network_timeout || String(tr.error || "").includes("超时")));
      const isGlobal = STATE.config.realm !== "cn";
      trRoot.innerHTML = `
        <div class="card">
          <div class="card-title">
            <span>官方集市直连状态${applied}</span>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.openUrl('${esc((tr && tr.portal_url) || portalUrl)}')">打开网页集市 ↗</button>
          </div>
          <div class="muted" style="font-size:12px;line-height:1.65">${esc((tr && (tr.error || tr.message)) || "勾选左侧词缀并点击「按勾选词缀精准查同款」，即可直拉实时挂单均价。")}</div>
          ${tr && tr.needs_cookie ? `<div style="margin-top:8px"><button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.switchTab('settings')">去设置填入本机国服 POESESSID →</button></div>` : ""}
          ${isNetTo ? `<div class="row" style="gap:6px;margin-top:8px;flex-wrap:wrap">
            ${isGlobal ? `<button type="button" class="btn btn-cyan btn-sm" onclick="PoE2OverlayUI.switchToCloudRelayAndRetry()">☁ 切云端中转并重查</button>` : ""}
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.openTradeNetSettings()">🌐 一键网络诊断</button>
          </div>` : ""}
        </div>`;
    }
  }

  async function querySelectedMods() {
    const res = STATE.lastPriceRes;
    if (!res || !res.parsed) return;
    const checks = Array.from(document.querySelectorAll(".mod-filter-check:checked"));
    const dpsChk = document.getElementById("main-dps-chk");
    const dpsInp = document.getElementById("main-dps-min");
    const dpsMin = (dpsChk && dpsChk.checked && dpsInp && dpsInp.value !== "") ? Number(dpsInp.value) : null;
    if (!checks.length && !dpsMin) {
      toast("请至少勾选 1 条词缀或武器秒伤再执行精准查同款");
      return;
    }
    const filters = checks.map((chk) => {
      const idx = chk.dataset.modIdx;
      const bound = chk.dataset.bound === "max" ? "max" : "min";
      const minInp = document.getElementById("mod-min-" + idx);
      const item = { stat_id: chk.dataset.statId };
      if (minInp && minInp.value !== "") item[bound] = Number(minInp.value);
      return item;
    });
    const btn = document.getElementById("btn-filtered-trade");
    if (btn) { btn.disabled = true; btn.textContent = "精准查价中…"; }
    try {
      const resp = await apiCall("price_check_filtered_mods", res.parsed, filters, dpsMin);
      if (resp && resp.trade) {
        STATE.lastPriceRes.trade = resp.trade;
        renderTradeListingsPanel(resp.trade, resp.trade.portal_url || "");
        toast(resp.trade.listings && resp.trade.listings.length
          ? `已查到 ${resp.trade.total} 件同款！中位价 ${resp.trade.summary?.median_ex ?? "—"} E`
          : (resp.trade.message || resp.trade.error || "查询完成"));
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "按勾选词缀精准查同款"; }
    }
  }

  async function previewCursorPopup() {
    await apiCall("preview_cursor_popup", STATE.config.realm === "cn" ? "cn_amulet" : "en_bow");
  }

  async function exportDesktopPoster(copyToClip = false) {
    const res = STATE.lastPriceRes;
    if (!res || !res.parsed) { toast("请先查价一件装备再生成海报"); return; }
    const p = res.parsed;
    const mq = res.market_quote;
    const tr = res.trade || {};
    const mods = [...(p.implicits || []), ...(p.explicits || [])];
    const W = 840;
    const H = Math.max(480, 320 + mods.length * 36);
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");

    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#0D0B12");
    bg.addColorStop(1, "#171320");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    ctx.strokeStyle = "rgba(216,168,90,0.52)";
    ctx.lineWidth = 2;
    ctx.strokeRect(18, 18, W - 36, H - 36);

    const author = STATE.account?.authenticated && STATE.account?.user?.username
      ? `流放者 ${STATE.account.user.username} · 流放实验室 v1.5`
      : "流放实验室桌面悬浮助手 v1.5 · POE2 1.0 装备鉴宝卡";
    ctx.fillStyle = "#D8A85A";
    ctx.font = '600 13px "Microsoft YaHei", sans-serif';
    ctx.fillText(author, 40, 52);

    ctx.fillStyle = p.rarity === "传奇" ? "#F59E0B" : "#F3D18E";
    ctx.font = '700 28px "Microsoft YaHei", sans-serif';
    ctx.fillText(String(p.name || p.base_type || "装备"), 40, 96);

    ctx.fillStyle = "#D0C8BA";
    ctx.font = '500 15px "Microsoft YaHei", sans-serif';
    ctx.fillText(`${p.base_type || ""}  ·  ${p.rarity || "稀有"}${p.ilvl ? `  ·  物等 ${p.ilvl}` : ""}`, 40, 126);

    let priceLine = "官方集市实时参考 · poe2lab.cc";
    if (mq) priceLine = `实时市价：${Number(mq.unit_divine).toFixed(2)} D / ${Number(mq.unit_exalted).toFixed(1)} E (${mq.source_tag})`;
    else if (tr.summary && tr.summary.median_ex) priceLine = `官方集市在售：最低 ${tr.summary.fair_min_div ?? tr.summary.min_div} D · 中位均价 ${tr.summary.fair_median_div ?? tr.summary.median_div} D（共 ${tr.total || 0} 件）`;
    ctx.fillStyle = "rgba(216,168,90,0.12)";
    ctx.fillRect(40, 144, W - 80, 40);
    ctx.fillStyle = "#7EE6DD";
    ctx.font = '600 14px "Microsoft YaHei", sans-serif';
    ctx.fillText(priceLine, 54, 169);

    let y = 212;
    mods.forEach((m) => {
      ctx.fillStyle = m.kind === "implicit" ? "#7EE6DD" : (m.kind === "fractured" ? "#F5A3AA" : "#EFEAE0");
      ctx.font = '600 14px "Microsoft YaHei", sans-serif';
      const badge = m.tier_badge ? `[${m.tier_badge}] ` : "";
      const txt = badge + String(m.zh || m.raw || "");
      ctx.fillText(`•  ${txt.length > 56 ? txt.slice(0, 55) + "…" : txt}`, 44, y);
      y += 34;
    });

    ctx.fillStyle = "#8D859B";
    ctx.font = '500 12px "Microsoft YaHei", sans-serif';
    ctx.fillText("由「流放实验室 · https://poe2lab.cc/?desktop=1」桌面悬浮助手一键生成", 40, H - 34);

    const dataUrl = canvas.toDataURL("image/png");
    if (copyToClip) {
      const cp = await apiCall("copy_image_to_clipboard", dataUrl);
      if (cp && cp.ok) { toast(cp.message || "高清鉴宝图已复制到剪贴板！去 QQ 群按 Ctrl+V 直接发图！"); return; }
    }
    const saved = await apiCall("save_poster_png", dataUrl, p.name || p.base_type || "item");
    if (saved && saved.ok) {
      toast("高清鉴宝海报已保存至桌面：PoE2Lab_Posters");
    } else {
      const a = document.createElement("a");
      a.href = dataUrl;
      a.download = `poe2lab_${Date.now()}.png`;
      a.click();
      toast("已导出高清鉴宝海报 PNG");
    }
  }

  /* ==================== Trade Whisper Helper Bar (v1.1.0) ==================== */
  function showTradeWhisperBar(w) {
    if (!w || !w.sender) return;
    STATE.activeWhisper = w;
    const bar = document.getElementById("trade-helper-bar");
    const sEl = document.getElementById("th-sender");
    const mEl = document.getElementById("th-msg");
    if (sEl) sEl.textContent = `@${w.sender}`;
    if (mEl) mEl.textContent = w.message || "";
    if (bar) bar.hidden = false;
  }

  function dismissTradeBar() {
    const bar = document.getElementById("trade-helper-bar");
    if (bar) bar.hidden = true;
    STATE.activeWhisper = null;
  }

  async function doTradeAction(action, explicitSender) {
    const sender = explicitSender || STATE.activeWhisper?.sender || "";
    if (!sender) { toast("暂无待处理的交易密语买家"); return; }
    const realm = STATE.config.realm || "global";
    const res = await apiCall("send_trade_action", action, sender, realm);
    if (res && res.message) {
      toast(res.message);
    } else {
      toast(`预览模式：已准备 ${action} -> @${sender}`);
    }
  }

  async function checkClipboard() {
    onPriceLoading({ mode: "price" });
    const res = await apiCall("price_check_clipboard");
    if (res) { onPriceResult(res); return; }
    runSample("en_bow");
  }

  async function checkManualText() {
    const raw = (document.getElementById("manual-item-input")?.value || "").trim();
    if (!raw) { toast("请先粘贴装备文本"); return; }
    onPriceLoading({ mode: "price" });
    const res = await apiCall("price_check_text", raw, true);
    if (res) { onPriceResult(res); return; }
    toast("预览模式：请直接点击快速样本体验");
  }

  async function runSample(key) {
    onPriceLoading({ mode: "price" });
    const res = await apiCall("price_check_sample", key);
    if (res) { onPriceResult(res); return; }
    // Standalone Playwright/browser preview mock
    const mockMap = {
      en_omen: {
        ok: true, checked_at: "19:42:10",
        parsed: { name: "Omen of Whittling", base_type: "Omen of Whittling", rarity: "通货", stack_size: 3, implicits: [], explicits: [] },
        market_quote: { name_cn: "消减预兆", name_en: "Omen of Whittling", source_tag: "国际服 · 30分钟实时同步", unit_divine: 3.45, unit_chaos: 213.9, unit_exalted: 545.1, stack_size: 3, total_divine: 10.35, total_exalted: 1635.3, change_7d_pct: 8.6 },
        trade: { queried: false, league: "Standard", portal_url: "https://www.pathofexile.com/trade2/search/poe2/Standard", message: "已直接命中每 30 分钟自动同步的国际服实时批量行情。", listings: [] },
      },
      en_bow: {
        ok: true, checked_at: "19:42:18",
        parsed: {
          name: "Storm Bite", base_type: "Dualstring Bow", rarity: "稀有", ilvl: 82, stack_size: 1,
          implicits: [{ raw: "Bow Attacks fire an additional Arrow (implicit)", zh: "弓类攻击额外发射箭矢（基底）", kind: "implicit" }],
          explicits: [
            { raw: "142% increased Physical Damage", zh: "142% 提高物理伤害", kind: "explicit" },
            { raw: "Adds 24 to 48 Physical Damage", zh: "附加 24 to 48 物理伤害", kind: "explicit" },
            { raw: "Adds 12 to 186 Lightning Damage", zh: "附加 12 to 186 闪电伤害", kind: "explicit" },
            { raw: "+4 to Level of all Projectile Skills", zh: "+4 所有投射物技能等级", kind: "explicit" },
            { raw: "+1.45% to Critical Hit Chance", zh: "+1.45% 基础暴击率", kind: "explicit" },
            { raw: "22% increased Attack Speed", zh: "22% 提高攻击速度", kind: "explicit" },
          ],
        },
        compare: { ok: true, dps_delta_pct: 18.4, ehp_delta_pct: 0.0, verdict: "高阶 T1/T2 物理+闪电双弦底材，+4 投射物与高暴击率词缀齐备，适合终局攻坚。" },
        trade: {
          queried: true, total: 42, league: "Standard", portal_url: "https://www.pathofexile.com/trade2/search/poe2/Standard",
          summary: { min_div: 12.0, min_ex: 1896, median_div: 16.5, median_ex: 2607 },
          listings: [
            { amount: 12, currency: "divine", exalted_eq: 1896, account: "WraeclastForge", indexed: "2026-12-14 19:15" },
            { amount: 15, currency: "divine", exalted_eq: 2370, account: "BowMaster_TW", indexed: "2026-12-14 18:40" },
            { amount: 18, currency: "divine", exalted_eq: 2844, account: "ExileCraft88", indexed: "2026-12-14 17:55" },
          ],
        },
      },
    };
    onPriceResult(mockMap[key] || mockMap.en_bow);
  }

  function renderTopMarket() {
    const box = document.getElementById("quick-mkt-list");
    if (!box) return;
    const q = (document.getElementById("quick-mkt-q")?.value || "").trim().toLowerCase();
    const isCn = STATE.config.realm === "cn";
    const rt = STATE.market?.rates || {};
    const cfgCnDe = Number(STATE.config.cn_de_rate || 0);
    const intlDe = Number(rt.divine_to_exalted || 180);
    const cpRates = window.PoE2CustomPrices && typeof window.PoE2CustomPrices.getEffectiveRates === "function"
      ? window.PoE2CustomPrices.getEffectiveRates(isCn ? "cn" : "global")
      : null;
    const cnLive = STATE.market?.cn_live || {};
    const cnLiveCnt = Number(cnLive.item_count || 0);
    const cnLiveDe = Number((cnLive.rates || {}).divine_to_exalted || 0);
    const hasCnLive = Boolean(isCn && (cnLive.full || (cnLive.available && cnLiveCnt >= 50)) && cnLiveDe > 10);
    const cnDe = cpRates && cpRates.isCustomDe ? cpRates.d2e : (hasCnLive ? cnLiveDe : (cfgCnDe > 10 ? cfgCnDe : intlDe));
    const cnMult = Number(STATE.config.cn_mult || 1.0);
    const items = (STATE.market?.top_items || []).filter((it) => {
      if (!q) return true;
      return `${it.name_cn || ""} ${it.name_en || ""} ${it.category || ""}`.toLowerCase().includes(q);
    }).slice(0, 20);

    if (!items.length) {
      box.innerHTML = `<div class="dim" style="padding:10px;text-align:center">暂无匹配通货</div>`;
      return;
    }
    const cnCustomCnt = window.PoE2CustomPrices && typeof window.PoE2CustomPrices.getCustomizedCount === "function"
      ? window.PoE2CustomPrices.getCustomizedCount("cn")
      : 0;
    const cnRefText = cnCustomCnt > 0
      ? (hasCnLive
        ? `国服实盘 (${cnLiveCnt}项) + 自定 ${cnCustomCnt} 项（1D ≈ ${cnDe.toFixed(0)}E）`
        : `国服自定义物价已生效（${cnCustomCnt} 项 · 1D ≈ ${cnDe.toFixed(0)}E）`)
      : (hasCnLive
        ? `国服实盘已接入（${cnLiveCnt} 项 · 1D ≈ ${cnDe.toFixed(0)}E）· 点 ✏️ 可覆盖`
        : `国际服实时物价参考（1D ≈ ${cnDe.toFixed(0)}E）· 点行尾 ✏️ 可秒改国服价`);
    const cnRefBar = isCn
      ? `<div style="padding:5px 8px;margin-bottom:6px;border-radius:6px;background:${hasCnLive ? "rgba(101,202,138,0.09)" : "rgba(216,168,90,0.09)"};border:1px solid ${hasCnLive ? "rgba(101,202,138,0.32)" : "rgba(216,168,90,0.28)"};font-size:11px;color:${hasCnLive ? "#9DEBB8" : "#F3D99B"};display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
          <span>${cnRefText}</span>
          <button type="button" class="btn btn-ghost btn-sm" style="padding:1px 7px;font-size:10.5px" onclick="PoE2OverlayUI.switchTab('patches');PoE2OverlayUI.switchSubTab('patches','custom_prices')">自定义物价工坊 →</button>
        </div>`
      : "";
    box.innerHTML = `${cnRefBar}
      <table class="data-table">
        <thead><tr><th>名称</th><th>神圣价</th><th>崇高价</th><th>涨跌</th><th style="width:30px"></th></tr></thead>
        <tbody>
          ${items.map((it, idx) => {
            const resolved = window.PoE2CustomPrices && typeof window.PoE2CustomPrices.resolveItemPrice === "function"
              ? window.PoE2CustomPrices.resolveItemPrice(it, isCn ? "cn" : "global")
              : null;
            const d = resolved ? Number(resolved.divine || 0) : (Number(it.divine || 0) * (isCn ? cnMult : 1.0));
            const e = resolved ? Number(resolved.exalted || 0) : (isCn ? d * cnDe : Number(it.exalted || 0));
            const isCustom = Boolean(resolved && resolved.isCustom);
            const isCnLiveRow = Boolean(isCn && !isCustom && resolved && resolved.isCnLive);
            const isHidden = Boolean(resolved && resolved.isHidden);
            const ch = (isCnLiveRow && it.cn_change_pct != null) ? Number(it.cn_change_pct) : Number(it.change_7d_pct || 0);
            return `
              <tr>
                <td>
                  <strong>${esc(it.name_cn || it.name_en)}</strong>
                  ${isCustom ? `<span class="cp-tag ${isHidden ? "is-hide" : "is-gold"}" style="margin-left:4px">${isHidden ? "隐藏" : "自定"}</span>` : (isCnLiveRow ? `<span class="cp-tag" style="margin-left:4px;border-color:rgba(101,202,138,.45);color:#7CE3A1">实盘</span>` : "")}
                </td>
                <td class="mono" style="color:var(--gold-bright)">${isHidden ? "0" : `${d.toFixed(d >= 1 ? 2 : 3)} D`}</td>
                <td class="mono">${isHidden ? "隐藏" : `${e.toFixed(1)} E`}</td>
                <td class="mono" style="color:${ch >= 0 ? "var(--emerald)" : "var(--crimson-bright)"}">${ch >= 0 ? "+" : ""}${ch.toFixed(0)}%</td>
                <td style="text-align:right;padding-right:4px">
                  <button type="button" class="mkt-quick-edit-btn" title="快速自定义「${esc(it.name_cn || it.name_en)}」价格" onclick="PoE2OverlayUI.quickEditMarketRow(${idx})">✏️</button>
                </td>
              </tr>`;
          }).join("")}
        </tbody>
      </table>`;
    STATE._lastRenderedTopItems = items;
  }

  function quickEditMarketRow(idx) {
    const it = Array.isArray(STATE._lastRenderedTopItems) ? STATE._lastRenderedTopItems[idx] : null;
    if (!it) return;
    if (window.PoE2CustomPrices && typeof window.PoE2CustomPrices.openQuickEditForItem === "function") {
      window.PoE2CustomPrices.openQuickEditForItem(it);
    }
  }

  async function sendCurrentToWebAI() {
    const raw = STATE.lastPriceRes?.parsed?.raw_text || "";
    const res = await apiCall("open_in_poe2lab_ai", raw);
    toast(res?.message || "已复制装备并打开流放实验室网页版");
  }

  /* ==================== All-in-One Patch, Filter & Localization Center (v2.6.0) ==================== */
  let _ppDirDrawerTouched = false;

  function togglePatchDirDrawer(forceOpen) {
    const drawer = document.getElementById("pp-dir-drawer");
    const pill = document.getElementById("pp-dir-pill");
    if (!drawer) return;
    _ppDirDrawerTouched = true;
    const willOpen = typeof forceOpen === "boolean" ? forceOpen : drawer.hidden;
    drawer.hidden = !willOpen;
    if (pill) pill.setAttribute("aria-expanded", willOpen ? "true" : "false");
  }

  function _formatGameDirPillLabel(gameDir, ov = null) {
    const p = String(gameDir || "").trim();
    if (!p) return "未识别游戏目录 · 点此选择";
    const low = p.toLowerCase();
    const dirRealm = String(ov?.game_dir_realm || "").toLowerCase();
    const installs = Array.isArray(ov?.installations) ? ov.installations : [];
    const norm = p.replace(/\//g, "\\").replace(/\\+$/, "").toLowerCase();
    const matched = installs.find(
      (x) => String(x?.path || "").replace(/\//g, "\\").replace(/\\+$/, "").toLowerCase() === norm
    );
    if (dirRealm === "cn" || matched?.kind === "tencent_cn") return "国服 WeGame · 更换";
    if (dirRealm === "global") {
      if (low.includes("steam")) return "Steam 国际服 · 更换";
      if (low.includes("epic")) return "Epic 国际服 · 更换";
      if (matched?.has_ggpk || matched?.kind === "standalone_ggpk") return "独立端国际服 · 更换";
      return "国际服目录 · 更换";
    }
    if (low.includes("wegame") || low.includes("rail_apps")) return "国服 WeGame · 更换";
    if (low.includes("steam")) return "Steam 国际服 · 更换";
    if (low.includes("epic")) return "Epic 国际服 · 更换";
    return "独立端目录 · 更换";
  }

  function _updateProcAndWarnBanner(running, procs) {
    const procPill = document.getElementById("patch-proc-pill");
    const warnBanner = document.getElementById("pp-warn-banner");
    const warnText = document.getElementById("pp-warn-banner-text");
    if (procPill) {
      if (running) {
        procPill.textContent = "游戏运行中";
        procPill.title = `检测到运行中进程：${(procs || []).join(", ")}（写入或还原前请先完全退出游戏）`;
        procPill.className = "pill pill-crimson pp-dot-pill";
      } else {
        procPill.textContent = "游戏未运行";
        procPill.title = "未检测到《流放之路 2》运行，可安全写入或还原补丁";
        procPill.className = "pill pill-emerald pp-dot-pill";
      }
    }
    if (warnBanner) {
      warnBanner.hidden = !running;
      if (running && warnText) {
        const procStr = Array.isArray(procs) && procs.length ? ` (${procs.join(", ")})` : "";
        warnText.textContent = `检测到《流放之路 2》正在运行${procStr}：写入、刷价或无损还原前请先完全退出游戏与启动器。`;
      }
    }
  }

  function onPoe2ProcessState(ev) {
    if (!ev) return;
    _updateProcAndWarnBanner(Boolean(ev.running), ev.procs || []);
  }

  function renderPatchesOverview(ov) {
    if (!ov) return;
    STATE.patches = ov;
    const gInp = document.getElementById("patch-game-dir");
    const dInp = document.getElementById("patch-docs-dir");
    const chipsBox = document.getElementById("patch-detected-chips");
    const dirPill = document.getElementById("pp-dir-pill");
    const dirPillTxt = document.getElementById("pp-dir-pill-text");
    const drawer = document.getElementById("pp-dir-drawer");

    const gameDir = String(ov.game_dir || "").trim();
    if (gInp && document.activeElement !== gInp) gInp.value = gameDir;
    if (dInp) dInp.value = ov.documents_dir || "";

    if (dirPill && dirPillTxt) {
      dirPillTxt.textContent = _formatGameDirPillLabel(gameDir, ov);
      dirPill.classList.toggle("is-missing", !gameDir);
      dirPill.title = gameDir || "未识别到《流放之路 2》目录，点击展开选择";
    }
    if (drawer && !_ppDirDrawerTouched) {
      drawer.hidden = Boolean(gameDir);
      if (dirPill) dirPill.setAttribute("aria-expanded", drawer.hidden ? "false" : "true");
    }

    _updateProcAndWarnBanner(Boolean(ov.poe2_running), ov.poe2_procs || []);

    // Cross-realm game directory mismatch warning bar
    const mismatchBar = document.getElementById("pp-realm-mismatch-bar");
    const mismatchTxt = document.getElementById("pp-realm-mismatch-text");
    const switchMatchBtn = document.getElementById("btn-pp-switch-match-dir");
    if (mismatchBar) {
      const isMismatch = ov.realm_dir_mismatch === true;
      mismatchBar.hidden = !isMismatch;
      if (isMismatch) {
        const isCn = (ov.realm || STATE.config.realm) === "cn";
        const fallbackMsg = isCn
          ? "当前处于「腾讯国服」，但绑定目录为「国际服」客户端！跨服写入会导致补丁异常，请先切回本机国服目录。"
          : "当前处于「国际服」，但绑定目录为「腾讯国服」客户端！跨服写入会导致补丁异常，请先切回本机国际服目录。";
        if (mismatchTxt) {
          mismatchTxt.textContent = String(ov.realm_dir_mismatch_msg || ov.realm_mismatch_msg || fallbackMsg);
        }
        const matchDir = String(ov.realm_matching_dir || "").trim();
        if (switchMatchBtn) {
          if (matchDir) {
            switchMatchBtn.hidden = false;
            switchMatchBtn.textContent = isCn ? "⚡ 一键切到本机国服目录" : "⚡ 一键切到本机国际服目录";
            switchMatchBtn.title = matchDir;
            switchMatchBtn.onclick = () => saveGameDir(matchDir);
          } else {
            switchMatchBtn.hidden = true;
            switchMatchBtn.onclick = null;
          }
        }
      }
    }

    if (chipsBox) {
      const installs = ov.installations || [];
      chipsBox.innerHTML = installs.length
        ? installs.map((it) => `
            <button type="button" class="btn btn-sm ${it.path === gameDir ? "btn-cyan" : "btn-ghost"}" style="font-size:11px;padding:2px 8px" data-gdir="${esc(it.path)}" onclick="PoE2OverlayUI.saveGameDir(this.dataset.gdir)">
              ${esc(it.label.split("（")[0])}
            </button>`).join("")
        : '<span class="dim" style="font-size:11.5px">未在默认盘符自动扫到游戏根目录（点右侧「浏览」手动指定即可）</span>';
    }

    // Sync filter language selector with current realm automatically
    const pfLang = document.getElementById("pf-lang");
    if (pfLang && !pfLang.dataset.touched) {
      pfLang.value = STATE.config.realm === "cn" ? "cn_zh" : "global_en";
    }
    syncGlobalZhUiState();

    renderInstalledFiltersList(ov.filters || []);
    renderIniStatus(ov.ini || {});
  }

  function renderInstalledFiltersList(list) {
    const box = document.getElementById("patch-filters-list");
    if (!box) return;
    if (!list.length) {
      box.innerHTML = '<div class="dim" style="font-size:11.5px;padding:6px">暂无已安装的 .filter 文件，点击上方「一键生成并直装进游戏」即可自动写入。</div>';
      return;
    }
    box.innerHTML = list.map((f) => `
      <div class="patch-filter-row">
        <div style="min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">
          <strong style="color:${f.is_poe2lab ? "var(--gold-bright)" : "var(--text-main)"}">${esc(f.name)}</strong>
          <span class="dim mono" style="font-size:11px;margin-left:6px">${f.size_kb} KB · ${esc(f.updated_at)}</span>
        </div>
        <button type="button" class="btn btn-ghost btn-sm" style="padding:2px 7px;font-size:11px" data-fn="${esc(f.name)}" onclick="PoE2OverlayUI.deleteFilterNow(this.dataset.fn)">移除</button>
      </div>`).join("");
  }

  function renderIniStatus(ini) {
    const badge = document.getElementById("patch-ini-badge");
    const meta = document.getElementById("patch-ini-meta");
    const restoreBtn = document.getElementById("btn-pi-restore");
    if (badge) {
      badge.textContent = ini.exists ? `当前：${ini.renderer || "默认"}` : "尚未生成配置文件";
    }
    if (meta) {
      meta.textContent = ini.has_backup
        ? `已存原始备份 (${ini.backup_time}) · 路径：${ini.path || ""}`
        : `目标路径：${ini.path || "Documents\\My Games\\Path of Exile 2\\poe2_production_Config.ini"}`;
    }
    if (restoreBtn) restoreBtn.disabled = !ini.has_backup;
  }

  async function refreshPatches() {
    const ov = await apiCall("get_patch_overview");
    if (ov) renderPatchesOverview(ov);
  }

  async function saveGameDir(pathStr) {
    const res = await apiCall("set_game_dir", pathStr || "");
    if (res && res.ok) {
      renderPatchesOverview(res.overview);
      checkPricePatchStatus();
      toast("已更新《流放之路 2》游戏目录");
    } else if (res && res.error) {
      toast(res.error);
    }
  }

  async function browseGameDir() {
    const res = await apiCall("browse_game_dir");
    if (res && res.ok) {
      renderPatchesOverview(res.overview);
      checkPricePatchStatus();
      toast("已绑定游戏根目录，已自动检测原生物价补丁状态");
    } else if (res && res.error) {
      toast(res.error);
    }
  }

  /* ==================== v2.6.0 Native In-Game Full Functional Patch Suite ==================== */
  const PP_MODULE_GROUPS = {
    sailing: ["pp-inc-expedition-runes", "pp-inc-ocean-rumours"],
    visuals: ["pp-inc-map-icons", "pp-inc-tablet-icons", "pp-inc-uncut-gems", "pp-inc-arabic-numerals"],
    prices: ["pp-inc-uniques", "pp-inc-currency", "pp-inc-tablets", "pp-inc-gems"],
    affixes: ["pp-inc-affix", "pp-inc-map-danger", "pp-inc-expedition"],
    qol: ["pp-inc-minimap", "pp-inc-mechanics", "pp-inc-qol"],
  };

  const PRICE_PATCH_PRESETS = {
    recommended: {
      name: "终极推荐全开",
      include_icon_overhaul: true,
      include_map_icons: true,
      include_tablet_icons: true,
      include_uncut_gems: true,
      include_arabic_numerals: true,
      icon_show_price: true,
      icon_style: "banana_art",
      include_currency: true,
      include_uniques: true,
      include_waystones: true,
      include_gems: true,
      include_map_hazards: true,
      include_tablets: true,
      include_affix_tiers: true,
      include_expedition_trials: true,
      include_ocean_rumours: true,
      include_expedition_runes: true,
      expedition_rune_style: "banana_art",
      include_minimap_boost: true,
      include_item_purposes: true,
      include_craft_bases: true,
      csd_mode: "color_and_tag",
      min_exalted: 2,
      style: "prefix",
    },
    pure_color_visual: {
      name: "纯变色极净兼容",
      include_icon_overhaul: false,
      include_map_icons: false,
      include_tablet_icons: false,
      include_uncut_gems: false,
      include_arabic_numerals: false,
      icon_show_price: false,
      icon_style: "banana_art",
      include_currency: false,
      include_uniques: false,
      include_waystones: false,
      include_gems: false,
      include_map_hazards: true,
      include_tablets: true,
      include_affix_tiers: true,
      include_expedition_trials: true,
      include_ocean_rumours: true,
      include_expedition_runes: true,
      expedition_rune_style: "banana_art",
      include_minimap_boost: true,
      include_item_purposes: false,
      include_craft_bases: false,
      csd_mode: "color_only",
      min_exalted: 2,
      style: "prefix",
    },
    clean_price: {
      name: "极简物价与图标",
      include_icon_overhaul: true,
      include_map_icons: true,
      include_tablet_icons: true,
      include_uncut_gems: true,
      include_arabic_numerals: true,
      icon_show_price: true,
      icon_style: "banana_art",
      include_currency: true,
      include_uniques: true,
      include_waystones: true,
      include_gems: true,
      include_map_hazards: false,
      include_tablets: true,
      include_affix_tiers: false,
      include_expedition_trials: false,
      include_ocean_rumours: true,
      include_expedition_runes: true,
      expedition_rune_style: "banana_art",
      include_minimap_boost: false,
      include_item_purposes: false,
      include_craft_bases: false,
      csd_mode: "color_and_tag",
      min_exalted: 2,
      style: "prefix",
    },
  };

  let _ppSavedBaselineJson = "";
  let _ppLastStatus = null;

  const ZH_MODE_LABELS = {
    zh_cn_full: "完整简体中文（国服术语对齐）",
    zh_tw_official: "官方原版繁体中文（兼容 EE2）",
  };
  const ZH_FONT_LABELS = {
    cn_serif: "国服原版筑紫明朝体",
    noto_sc: "思源黑体 Noto Sans SC",
    vanilla_tc: "原版 Noto CJK TC",
  };

  /* ==================== Customizable Currency Units & Multi-Tier Ladder (v2.10.3.1) ==================== */
  const DEFAULT_PRICE_CURRENCY_CFG = {
    preset: "dce",
    enable_d: true,
    enable_c: true,
    enable_e: true,
    d_min_d: 1.0,
    c_min_c: 3.0,
    label_style: "en",
    label_d: "D",
    label_c: "C",
    label_e: "E",
    divine_show_in: "auto",
  };

  const PRICE_CURRENCY_PRESETS_JS = {
    dce: { enable_d: true, enable_c: true, enable_e: true, d_min_d: 1.0, c_min_c: 3.0 },
    de: { enable_d: true, enable_c: false, enable_e: true, d_min_d: 1.0, c_min_c: 3.0 },
    dc: { enable_d: true, enable_c: true, enable_e: false, d_min_d: 1.0, c_min_c: 1.0 },
    ce: { enable_d: false, enable_c: true, enable_e: true, d_min_d: 1.0, c_min_c: 3.0 },
    d_only: { enable_d: true, enable_c: false, enable_e: false, d_min_d: 0.01, c_min_c: 1.0 },
    c_only: { enable_d: false, enable_c: true, enable_e: false, d_min_d: 1.0, c_min_c: 0.1 },
    e_only: { enable_d: false, enable_c: false, enable_e: true, d_min_d: 1.0, c_min_c: 1.0 },
  };

  let _ppCurrencyCfg = Object.assign({}, DEFAULT_PRICE_CURRENCY_CFG);

  function _cleanCurrLabelJS(val, fallback) {
    const s = String(val ?? "").replace(/[\[\]|=<>\r\n\t\s]+/g, "").trim();
    return s ? s.slice(0, 2) : fallback;
  }

  function _sanitizePriceCurrencyCfgJS(raw) {
    const src = (raw && typeof raw === "object") ? raw : {};
    let enable_d = src.enable_d !== undefined ? Boolean(src.enable_d) : DEFAULT_PRICE_CURRENCY_CFG.enable_d;
    let enable_c = src.enable_c !== undefined ? Boolean(src.enable_c) : DEFAULT_PRICE_CURRENCY_CFG.enable_c;
    let enable_e = src.enable_e !== undefined ? Boolean(src.enable_e) : DEFAULT_PRICE_CURRENCY_CFG.enable_e;
    if (!enable_d && !enable_c && !enable_e) enable_e = true;

    const clampNum = (v, def, lo, hi) => {
      const n = Number(v);
      if (!Number.isFinite(n)) return def;
      return Math.round(Math.max(lo, Math.min(hi, n)) * 1000) / 1000;
    };
    const d_min_d = clampNum(src.d_min_d ?? DEFAULT_PRICE_CURRENCY_CFG.d_min_d, 1.0, 0.01, 1000.0);
    const c_min_c = clampNum(src.c_min_c ?? DEFAULT_PRICE_CURRENCY_CFG.c_min_c, 3.0, 0.1, 10000.0);

    let label_style = String(src.label_style || "en").trim().toLowerCase();
    if (!["en", "zh", "custom"].includes(label_style)) label_style = "en";
    let label_d = "D", label_c = "C", label_e = "E";
    if (label_style === "zh") {
      label_d = "神"; label_c = "混"; label_e = "崇";
    } else if (label_style === "custom") {
      label_d = _cleanCurrLabelJS(src.label_d, "D");
      label_c = _cleanCurrLabelJS(src.label_c, "C");
      label_e = _cleanCurrLabelJS(src.label_e, "E");
    }

    let divine_show_in = String(src.divine_show_in || "auto").trim().toLowerCase();
    if (!["auto", "e", "c", "d"].includes(divine_show_in)) divine_show_in = "auto";

    let preset = "custom";
    for (const [pk, pd] of Object.entries(PRICE_CURRENCY_PRESETS_JS)) {
      if (
        enable_d === pd.enable_d
        && enable_c === pd.enable_c
        && enable_e === pd.enable_e
        && (!enable_d || Math.abs(d_min_d - pd.d_min_d) < 1e-6 || pk === "d_only")
        && (!enable_c || Math.abs(c_min_c - pd.c_min_c) < 1e-6 || pk === "c_only" || pk === "dc")
      ) {
        preset = pk;
        break;
      }
    }
    return {
      preset,
      enable_d,
      enable_c,
      enable_e,
      d_min_d,
      c_min_c,
      label_style,
      label_d,
      label_c,
      label_e,
      divine_show_in,
    };
  }

  function _getLivePatchRates() {
    const isCn = STATE.config.realm === "cn";
    const m = STATE.market || {};
    const rt = m.rates || {};
    const cnLive = m.cn_live || {};
    const cnLiveCnt = Number(cnLive.item_count || 0);
    const cnLiveDe = Number((cnLive.rates || {}).divine_to_exalted || 0);
    const cnLiveDc = Number((cnLive.rates || {}).divine_to_chaos || 0);
    const hasCnLive = Boolean(isCn && (cnLive.full || (cnLive.available && cnLiveCnt >= 50)) && cnLiveDe > 10);
    const cfgCnDe = Number(STATE.config.cn_de_rate || 0);
    const intlDe = Math.max(20, Number(rt.divine_to_exalted || 180));
    const intlDc = Math.max(1, Number(rt.divine_to_chaos || 60));
    const cpRates = window.PoE2CustomPrices && typeof window.PoE2CustomPrices.getEffectiveRates === "function"
      ? window.PoE2CustomPrices.getEffectiveRates(isCn ? "cn" : "global")
      : null;
    const baseDe = isCn ? (hasCnLive ? cnLiveDe : (cfgCnDe > 10 ? cfgCnDe : intlDe)) : intlDe;
    const baseDc = isCn ? ((hasCnLive && cnLiveDc > 0.5) ? cnLiveDc : intlDc) : intlDc;
    const d2e = (cpRates && cpRates.isCustomDe) ? cpRates.d2e : baseDe;
    const d2c = (cpRates && cpRates.isCustomDc) ? cpRates.d2c : baseDc;
    const ePerC = d2e / d2c;
    return {
      d2e,
      d2c,
      ePerC,
      isCn,
      hasCnLive,
      isCustomRate: Boolean(cpRates && (cpRates.isCustomDe || cpRates.isCustomDc)),
      updatedAt: (hasCnLive && cnLive.updated_at) ? cnLive.updated_at : (m.updated_at || "—"),
    };
  }

  function _fmtCompactNum(n, maxDec = 1) {
    if (!Number.isFinite(n)) return "0";
    if (Math.abs(n) >= 100) return String(Math.round(n));
    const p = Math.pow(10, maxDec);
    const r = Math.round(n * p) / p;
    return String(r);
  }

  function _formatUnitAmountJS(val, unit, isDivine) {
    const v = Number(val || 0);
    if (!(v > 0)) return "";
    if (isDivine) {
      if (v >= 10.0) return `${Math.round(v)}${unit}`;
      if (v >= 1.0) {
        const r1 = Math.round(v * 10) / 10;
        return Math.abs(r1 - Math.trunc(r1)) < 1e-6 ? `${Math.trunc(r1)}${unit}` : `${r1.toFixed(1)}${unit}`;
      }
      if (v >= 0.095) {
        const r2 = Math.round(v * 100) / 100;
        if (r2 >= 1.0) return `1${unit}`;
        const s = r2.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
        return `${s}${unit}`;
      }
      if (v >= 0.01) return `${v.toFixed(2)}${unit}`;
      return `<0.01${unit}`;
    }
    if (v >= 2.0) return `${Math.round(v)}${unit}`;
    if (v >= 1.0) {
      const r1 = Math.round(v * 10) / 10;
      return Math.abs(r1 - Math.trunc(r1)) < 1e-6 ? `${Math.trunc(r1)}${unit}` : `${r1.toFixed(1)}${unit}`;
    }
    if (v >= 0.05) {
      const r1 = Math.round(v * 10) / 10;
      return r1 >= 1.0 ? `1${unit}` : `${r1.toFixed(1)}${unit}`;
    }
    if (v >= 0.01) return `${v.toFixed(2)}${unit}`;
    return `<0.1${unit}`;
  }

  function formatInlinePriceWithTierJS(exVal, d2e, d2c, minEx, rawCfg) {
    const ex = Number(exVal || 0);
    const minThr = Math.max(0, Number(minEx ?? 0));
    if (!(ex > 0) || ex < minThr) return { text: "", tier: "hidden" };
    const cfg = _sanitizePriceCurrencyCfgJS(rawCfg);
    const d2eSafe = Math.max(20, Number(d2e || 180));
    const d2cSafe = Math.max(1, Number(d2c || 60));
    const ePerC = d2eSafe / d2cSafe;
    const divV = ex / d2eSafe;
    const chaosV = ex / ePerC;
    if (cfg.enable_d && (divV >= cfg.d_min_d || (!cfg.enable_c && !cfg.enable_e))) {
      return { text: _formatUnitAmountJS(divV, cfg.label_d, true), tier: "d" };
    }
    if (cfg.enable_c && (chaosV >= cfg.c_min_c || !cfg.enable_e)) {
      return { text: _formatUnitAmountJS(chaosV, cfg.label_c, false), tier: "c" };
    }
    return { text: _formatUnitAmountJS(ex, cfg.label_e, false), tier: "e" };
  }

  function _formatDivineSelfJS(d2e, d2c, rawCfg) {
    const cfg = _sanitizePriceCurrencyCfgJS(rawCfg);
    const mode = cfg.divine_show_in;
    if (mode === "d") return { text: `1${cfg.label_d}`, tier: "d" };
    if (mode === "c" || (mode === "auto" && !cfg.enable_e && cfg.enable_c)) {
      return { text: `${Math.round(d2c)}${cfg.label_c}`, tier: "c" };
    }
    if (mode === "e" || (mode === "auto" && cfg.enable_e)) {
      return { text: `${Math.round(d2e)}${cfg.label_e}`, tier: "e" };
    }
    return { text: `1${cfg.label_d}`, tier: "d" };
  }

  function _describePriceCurrencyCfgJS(rawCfg) {
    const c = _sanitizePriceCurrencyCfgJS(rawCfg);
    const parts = [];
    if (c.enable_d) {
      parts.push((c.enable_c || c.enable_e) ? `≥${_fmtCompactNum(c.d_min_d, 2)}${c.label_d}→${c.label_d}` : `纯${c.label_d}`);
    }
    if (c.enable_c) {
      if (c.enable_e) parts.push(`≥${_fmtCompactNum(c.c_min_c, 1)}${c.label_c}→${c.label_c}`);
      else if (!c.enable_d) parts.push(`纯${c.label_c}`);
      else parts.push(`其余→${c.label_c}`);
    }
    if (c.enable_e) {
      parts.push((!c.enable_d && !c.enable_c) ? `纯${c.label_e}` : `其余→${c.label_e}`);
    }
    return parts.join(" · ") || "D/C/E";
  }

  function _readPriceCurrencyFormCfg() {
    const enD = document.getElementById("pp-curr-en-d");
    if (!enD) return _sanitizePriceCurrencyCfgJS(_ppCurrencyCfg);
    const dMinEl = document.getElementById("pp-curr-d-min");
    const cMinEl = document.getElementById("pp-curr-c-min");
    const lblD = document.getElementById("pp-curr-lbl-d");
    const lblC = document.getElementById("pp-curr-lbl-c");
    const lblE = document.getElementById("pp-curr-lbl-e");
    const divSelf = document.getElementById("pp-curr-divine-self");
    const dVal = (dMinEl && dMinEl.value !== "") ? Number(dMinEl.value) : _ppCurrencyCfg.d_min_d;
    const cVal = (cMinEl && cMinEl.value !== "") ? Number(cMinEl.value) : _ppCurrencyCfg.c_min_c;
    return _sanitizePriceCurrencyCfgJS({
      enable_d: Boolean(enD.checked),
      enable_c: Boolean(document.getElementById("pp-curr-en-c")?.checked),
      enable_e: Boolean(document.getElementById("pp-curr-en-e")?.checked),
      d_min_d: Number.isFinite(dVal) ? dVal : _ppCurrencyCfg.d_min_d,
      c_min_c: Number.isFinite(cVal) ? cVal : _ppCurrencyCfg.c_min_c,
      label_style: _ppCurrencyCfg.label_style || "en",
      label_d: lblD ? lblD.value : _ppCurrencyCfg.label_d,
      label_c: lblC ? lblC.value : _ppCurrencyCfg.label_c,
      label_e: lblE ? lblE.value : _ppCurrencyCfg.label_e,
      divine_show_in: divSelf ? divSelf.value : _ppCurrencyCfg.divine_show_in,
    });
  }

  function _applyPriceCurrencyFormCfg(rawCfg) {
    const cfg = _sanitizePriceCurrencyCfgJS(rawCfg);
    _ppCurrencyCfg = Object.assign({}, cfg);
    const setChk = (id, v) => { const el = document.getElementById(id); if (el) el.checked = Boolean(v); };
    const setVal = (id, v) => { const el = document.getElementById(id); if (el && document.activeElement !== el) el.value = String(v); };
    setChk("pp-curr-en-d", cfg.enable_d);
    setChk("pp-curr-en-c", cfg.enable_c);
    setChk("pp-curr-en-e", cfg.enable_e);
    setVal("pp-curr-d-min", cfg.d_min_d);
    setVal("pp-curr-c-min", cfg.c_min_c);
    setVal("pp-curr-lbl-d", cfg.label_d);
    setVal("pp-curr-lbl-c", cfg.label_c);
    setVal("pp-curr-lbl-e", cfg.label_e);
    setVal("pp-curr-divine-self", cfg.divine_show_in);
    renderPriceCurrencyStudio();
  }

  function renderPriceCurrencyStudio() {
    const cfg = _sanitizePriceCurrencyCfgJS(_ppCurrencyCfg);
    const { d2e, d2c, ePerC, isCn, hasCnLive, isCustomRate, updatedAt } = _getLivePatchRates();
    const minExRaw = document.getElementById("pp-min-ex")?.value;
    const minEx = (minExRaw !== undefined && minExRaw !== "") ? Math.max(0, Number(minExRaw)) : 1;
    const style = String(document.getElementById("pp-style")?.value || "prefix");

    // 1) Overview summary chip
    const ovPill = document.getElementById("pp-curr-overview-pill");
    if (ovPill) ovPill.textContent = _describePriceCurrencyCfgJS(cfg);

    // 2) Live exchange rate bar
    const realmNote = document.getElementById("pp-curr-realm-note");
    if (realmNote) {
      realmNote.textContent = isCn
        ? (isCustomRate ? "国服 · 自定义汇率" : (hasCnLive ? "国服实盘汇率（每 30m 同步）" : "国服 · 国际服实时汇率参考"))
        : "国际服 30m 实时汇率";
    }
    const rD2E = document.getElementById("pp-curr-rate-d2e");
    const rD2C = document.getElementById("pp-curr-rate-d2c");
    const rC2E = document.getElementById("pp-curr-rate-c2e");
    const rUpd = document.getElementById("pp-curr-rate-updated");
    if (rD2E) rD2E.textContent = `1 ${cfg.label_d} ≈ ${Math.round(d2e)} ${cfg.label_e}`;
    if (rD2C) rD2C.textContent = `1 ${cfg.label_d} ≈ ${_fmtCompactNum(d2c, 1)} ${cfg.label_c}`;
    if (rC2E) rC2E.textContent = `1 ${cfg.label_c} ≈ ${_fmtCompactNum(ePerC, 1)} ${cfg.label_e}`;
    if (rUpd) rUpd.textContent = `行情同步：${updatedAt}`;

    // 3) Preset & label-style active states
    document.querySelectorAll(".pp-curr-preset-btn[data-curr-preset]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.currPreset === cfg.preset);
    });
    document.querySelectorAll(".pp-curr-lblstyle-btn[data-curr-lblstyle]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.currLblstyle === cfg.label_style);
    });

    // 4) Sync row enabled/disabled visuals, dynamic rule copy & live converted equivalents
    const rowD = document.getElementById("pp-curr-row-d");
    const rowC = document.getElementById("pp-curr-row-c");
    const rowE = document.getElementById("pp-curr-row-e");
    const inpDMin = document.getElementById("pp-curr-d-min");
    const inpCMin = document.getElementById("pp-curr-c-min");
    const inpLblD = document.getElementById("pp-curr-lbl-d");
    const inpLblC = document.getElementById("pp-curr-lbl-c");
    const inpLblE = document.getElementById("pp-curr-lbl-e");
    const isCustomLbl = cfg.label_style === "custom";

    if (rowD) rowD.classList.toggle("is-disabled", !cfg.enable_d);
    if (rowC) rowC.classList.toggle("is-disabled", !cfg.enable_c);
    if (rowE) rowE.classList.toggle("is-disabled", !cfg.enable_e);
    if (inpDMin) inpDMin.disabled = !cfg.enable_d || (!cfg.enable_c && !cfg.enable_e);
    if (inpCMin) inpCMin.disabled = !cfg.enable_c || !cfg.enable_e;
    if (inpLblD) { inpLblD.disabled = !cfg.enable_d; if (document.activeElement !== inpLblD) inpLblD.value = cfg.label_d; }
    if (inpLblC) { inpLblC.disabled = !cfg.enable_c; if (document.activeElement !== inpLblC) inpLblC.value = cfg.label_c; }
    if (inpLblE) { inpLblE.disabled = !cfg.enable_e; if (document.activeElement !== inpLblE) inpLblE.value = cfg.label_e; }

    // Update Divine Orb self-display option hints with live rates
    const divSelfEl = document.getElementById("pp-curr-divine-self");
    if (divSelfEl && divSelfEl.options && divSelfEl.options.length >= 4) {
      const autoRes = _formatDivineSelfJS(d2e, d2c, Object.assign({}, cfg, { divine_show_in: "auto" }));
      divSelfEl.options[0].textContent = `自动显示当前汇率（优先 E→C→D，当前 ${autoRes.text}）`;
      divSelfEl.options[1].textContent = `恒显崇高汇率（当前 ${Math.round(d2e)}${cfg.label_e}）`;
      divSelfEl.options[2].textContent = `恒显混沌汇率（当前 ${Math.round(d2c)}${cfg.label_c}）`;
      divSelfEl.options[3].textContent = `按自身面值显示（1${cfg.label_d}）`;
    }

    const dRuleTxt = document.getElementById("pp-curr-d-rule-text");
    const cRuleTxt = document.getElementById("pp-curr-c-rule-text");
    const cTailTxt = document.getElementById("pp-curr-c-tail-text");
    const eRuleTxt = document.getElementById("pp-curr-e-rule-text");
    if (dRuleTxt) dRuleTxt.textContent = (!cfg.enable_c && !cfg.enable_e) ? "全部物品统一用 D 计价，门槛 ≥" : "价值 ≥";
    if (cRuleTxt) {
      if (!cfg.enable_d && !cfg.enable_e) cRuleTxt.textContent = "全部物品统一用 C 计价，门槛 ≥";
      else if (cfg.enable_d && !cfg.enable_e) cRuleTxt.textContent = "低于 D 档全部兜底（含 <";
      else if (!cfg.enable_d) cRuleTxt.textContent = "价值 ≥";
      else cRuleTxt.textContent = "低于 D 档且 ≥";
    }
    if (cTailTxt) {
      cTailTxt.textContent = (cfg.enable_d && !cfg.enable_e) ? "C 也标为" : "混沌石，标为";
    }
    if (eRuleTxt) {
      if (!cfg.enable_d && !cfg.enable_c) eRuleTxt.textContent = `全部物品（≥ ${minEx}E 门槛）统一标为`;
      else if (cfg.enable_c) eRuleTxt.textContent = `低于 C 档且 ≥ ${minEx}E 标为`;
      else eRuleTxt.textContent = `低于 D 档且 ≥ ${minEx}E 标为`;
    }

    const dEqEx = cfg.d_min_d * d2e;
    const dEqC = cfg.d_min_d * d2c;
    const cEqEx = cfg.c_min_c * ePerC;
    const cEqD = cfg.c_min_c / d2c;
    const elDEq = document.getElementById("pp-curr-d-eq");
    const elCEq = document.getElementById("pp-curr-c-eq");
    const elEEq = document.getElementById("pp-curr-e-eq");
    if (elDEq) {
      elDEq.textContent = cfg.enable_d
        ? `≈ ${_fmtCompactNum(dEqC, 1)}C / ${Math.round(dEqEx)}E`
        : "已停用";
    }
    if (elCEq) {
      elCEq.textContent = cfg.enable_c
        ? (cfg.enable_e ? `≈ ${_fmtCompactNum(cEqEx, 1)}E (${_fmtCompactNum(cEqD, 2)}D)` : "低价兜底档")
        : "已停用";
    }
    if (elEEq) {
      elEEq.textContent = cfg.enable_e
        ? `1E ≈ ${_fmtCompactNum(1 / ePerC, 2)}C`
        : "已停用";
    }

    // 5) Conflict / sanity warning
    const warnEl = document.getElementById("pp-curr-warn");
    if (warnEl) {
      if (cfg.enable_d && cfg.enable_c && cfg.enable_e && cEqEx >= dEqEx - 1e-6) {
        warnEl.hidden = false;
        warnEl.textContent = `⚠️ 当前混沌档门槛（${_fmtCompactNum(cfg.c_min_c, 1)}C ≈ ${Math.round(cEqEx)}E）已高于或等于神圣档门槛（${_fmtCompactNum(cfg.d_min_d, 2)}D ≈ ${Math.round(dEqEx)}E），中间混沌档将被跳过；建议将 C 档调低至 < ${_fmtCompactNum(dEqC, 1)} C。`;
      } else if (cfg.enable_d && cfg.enable_e && !cfg.enable_c && dEqEx < minEx) {
        warnEl.hidden = false;
        warnEl.textContent = `ℹ️ 当前 D 档门槛（≈ ${Math.round(dEqEx)}E）低于下方最低显价门槛（${minEx}E），低于 ${minEx}E 的物品会被隐藏。`;
      } else {
        warnEl.hidden = true;
        warnEl.textContent = "";
      }
    }

    // 6) Visual 3-tier boundary ladder
    const ladderEl = document.getElementById("pp-curr-ladder");
    if (ladderEl) {
      const rows = [];
      if (cfg.enable_d) {
        const rangeTxt = (cfg.enable_c || cfg.enable_e)
          ? `价值 ≥ ${_fmtCompactNum(cfg.d_min_d, 2)} D → 标「${cfg.label_d}」`
          : `全部达标物品 → 统一标「${cfg.label_d}」`;
        const eqTxt = (cfg.enable_c || cfg.enable_e)
          ? `折合 ≥ ${_fmtCompactNum(dEqC, 1)}C / ≥ ${Math.round(dEqEx)}E`
          : `1D ≈ ${Math.round(d2e)}E`;
        rows.push(`<div class="pp-curr-ladder-item tier-d"><span class="pp-curr-ladder-range">神圣档 · ${esc(rangeTxt)}</span><span class="pp-curr-ladder-eq mono">${esc(eqTxt)}</span></div>`);
      }
      if (cfg.enable_c) {
        let rangeTxt = "";
        let eqTxt = "";
        if (!cfg.enable_d && !cfg.enable_e) {
          rangeTxt = `全部达标物品 → 统一标「${cfg.label_c}」`;
          eqTxt = `1C ≈ ${_fmtCompactNum(ePerC, 1)}E`;
        } else if (cfg.enable_d && !cfg.enable_e) {
          rangeTxt = `< ${_fmtCompactNum(cfg.d_min_d, 2)} D → 标「${cfg.label_c}」`;
          eqTxt = `${minEx}E ~ ${Math.round(dEqEx)}E`;
        } else if (!cfg.enable_d && cfg.enable_e) {
          rangeTxt = `≥ ${_fmtCompactNum(cfg.c_min_c, 1)} C → 标「${cfg.label_c}」`;
          eqTxt = `折合 ≥ ${_fmtCompactNum(cEqEx, 1)}E`;
        } else {
          rangeTxt = `${_fmtCompactNum(cfg.c_min_c, 1)} C ~ ${_fmtCompactNum(cfg.d_min_d, 2)} D → 标「${cfg.label_c}」`;
          eqTxt = `折合 ${_fmtCompactNum(cEqEx, 1)}E ~ ${Math.round(dEqEx)}E`;
        }
        rows.push(`<div class="pp-curr-ladder-item tier-c"><span class="pp-curr-ladder-range">混沌档 · ${esc(rangeTxt)}</span><span class="pp-curr-ladder-eq mono">${esc(eqTxt)}</span></div>`);
      }
      if (cfg.enable_e) {
        let rangeTxt = "";
        let eqTxt = "";
        if (!cfg.enable_d && !cfg.enable_c) {
          rangeTxt = `全部 ≥ ${minEx} E 物品 → 统一标「${cfg.label_e}」`;
          eqTxt = `最低显价 ≥ ${minEx}E`;
        } else if (cfg.enable_c) {
          rangeTxt = `< ${_fmtCompactNum(cfg.c_min_c, 1)} C → 标「${cfg.label_e}」`;
          eqTxt = `${minEx}E ~ ${_fmtCompactNum(cEqEx, 1)}E`;
        } else {
          rangeTxt = `< ${_fmtCompactNum(cfg.d_min_d, 2)} D → 标「${cfg.label_e}」`;
          eqTxt = `${minEx}E ~ ${Math.round(dEqEx)}E`;
        }
        rows.push(`<div class="pp-curr-ladder-item tier-e"><span class="pp-curr-ladder-range">崇高档 · ${esc(rangeTxt)}</span><span class="pp-curr-ladder-eq mono">${esc(eqTxt)}</span></div>`);
      }
      ladderEl.innerHTML = rows.join("");
    }

    // 7) Live 6-item real PoE2 name-tag preview (respecting pp-style & pp-min-ex)
    const chipsEl = document.getElementById("pp-curr-preview-chips");
    if (chipsEl) {
      const fmtNameTag = (name, tag) => {
        if (!tag) return `${name} (低于门槛不标)`;
        if (style === "equals_suffix") return `${name}=${tag}`;
        if (style === "suffix") return `${name} [${tag}]`;
        return `[${tag}] ${name}`;
      };
      const samples = [
        { name: "苍白王谕", ex: d2e * 14.5 },
        { name: "完美崇高石", ex: d2e * 1.8 },
        { name: "神圣石", isDivineSelf: true, ex: d2e },
        { name: "破裂宝珠", ex: d2e * 0.45 },
        { name: "裂隙碑牌", ex: Math.max(8, ePerC * 3.5) },
        { name: "点金石", ex: 2.0 },
      ];
      chipsEl.innerHTML = samples.map((sp) => {
        const res = sp.isDivineSelf
          ? _formatDivineSelfJS(d2e, d2c, cfg)
          : formatInlinePriceWithTierJS(sp.ex, d2e, d2c, minEx, cfg);
        const cls = res.text ? `tier-${res.tier}` : "tier-hidden";
        return `<span class="pp-curr-sample ${cls}">${esc(fmtNameTag(sp.name, res.text))}</span>`;
      }).join("");
    }
  }

  function applyPriceCurrencyPreset(presetKey) {
    const pdef = PRICE_CURRENCY_PRESETS_JS[presetKey];
    if (!pdef) return;
    _ppCurrencyCfg = _sanitizePriceCurrencyCfgJS(Object.assign({}, _ppCurrencyCfg, pdef));
    _applyPriceCurrencyFormCfg(_ppCurrencyCfg);
    onPatchOptionChanged();
  }

  function setPriceCurrencyLabelStyle(styleKey) {
    const sk = ["en", "zh", "custom"].includes(styleKey) ? styleKey : "en";
    _ppCurrencyCfg = _sanitizePriceCurrencyCfgJS(Object.assign({}, _ppCurrencyCfg, { label_style: sk }));
    _applyPriceCurrencyFormCfg(_ppCurrencyCfg);
    onPatchOptionChanged();
  }

  function onPriceCurrencyChanged(source) {
    if (source === "d" || source === "c" || source === "e") {
      const enD = Boolean(document.getElementById("pp-curr-en-d")?.checked);
      const enC = Boolean(document.getElementById("pp-curr-en-c")?.checked);
      const enE = Boolean(document.getElementById("pp-curr-en-e")?.checked);
      if (!enD && !enC && !enE) {
        const el = document.getElementById(`pp-curr-en-${source}`);
        if (el) el.checked = true;
        toast("至少保留 1 种计价通货（D / C / E）");
        return;
      }
    }
    if (source === "label") {
      _ppCurrencyCfg.label_style = "custom";
    }
    _ppCurrencyCfg = _readPriceCurrencyFormCfg();
    renderPriceCurrencyStudio();
    onPatchOptionChanged();
  }

  function resetPriceCurrencyCfg() {
    _ppCurrencyCfg = Object.assign({}, DEFAULT_PRICE_CURRENCY_CFG);
    _applyPriceCurrencyFormCfg(_ppCurrencyCfg);
    onPatchOptionChanged();
    toast("已恢复默认三币阶梯（≥1D→D · ≥3C→C · 其余→E）");
  }

  /* ==================== v2.10.6.0 Dynamic 5-Tier True-Color Price Palette ==================== */
  const DEFAULT_PRICE_PALETTE = {
    low: "auto",
    chaos: "auto",
    high_chaos: "auto",
    divine: "auto",
    top_divine: "auto",
  };
  const PRICE_PALETTE_META = [
    { key: "low", name: "低价 E 档", sub: "原生原色", sample: "12E", defaultHex: "#E8E2D4", isGrad: false },
    { key: "chaos", name: "常规 C 档", sub: "<cold> 冰蓝", sample: "5C", defaultHex: "#3E9BFF", isGrad: false },
    { key: "high_chaos", name: "高价 C 档", sub: "<prophecy> 幻紫", sample: "28C", defaultHex: "#C586FF", isGrad: false },
    { key: "divine", name: "常规 D 档", sub: "<rare> 耀金", sample: "2.5D", defaultHex: "#FFDF5D", isGrad: false },
    { key: "top_divine", name: "顶价 T0 D", sub: "红金渐变", sample: "18D", defaultHex: "#FF5C3A", isGrad: true },
  ];
  let _ppPaletteCfg = Object.assign({}, DEFAULT_PRICE_PALETTE);
  let _ppPaletteDraft = Object.assign({}, DEFAULT_PRICE_PALETTE);

  function _sanitizePricePalette(raw) {
    const out = Object.assign({}, DEFAULT_PRICE_PALETTE);
    if (!raw || typeof raw !== "object") return out;
    Object.keys(DEFAULT_PRICE_PALETTE).forEach((k) => {
      const v = String(raw[k] || "auto").trim();
      if (/^#[0-9a-fA-F]{6}$/.test(v)) out[k] = v.toUpperCase();
      else if (/^[0-9a-fA-F]{6}$/.test(v)) out[k] = `#${v.toUpperCase()}`;
      else out[k] = "auto";
    });
    return out;
  }

  function renderPricePaletteBar() {
    const bar = document.getElementById("pp-palette-swatch-bar");
    if (!bar) return;
    const pal = _sanitizePricePalette(_ppPaletteCfg);
    const colorOn = document.getElementById("pp-colorize-names")?.checked !== false;
    bar.innerHTML = PRICE_PALETTE_META.map((m) => {
      const val = pal[m.key];
      const isAuto = val === "auto";
      const useGrad = isAuto && m.isGrad && colorOn;
      const effColor = colorOn ? (isAuto ? m.defaultHex : val) : "#CFC9BD";
      const dotStyle = useGrad
        ? "background:linear-gradient(180deg,#ff4b3a,#ffd24c)"
        : `background:${effColor}`;
      const sampleCls = useGrad ? "pp-pal-swatch-sample mono is-top-grad" : "pp-pal-swatch-sample mono";
      const sampleStyle = useGrad ? "" : `color:${effColor}`;
      const hexTxt = isAuto ? `默认 (${m.sub})` : val;
      return `
        <div class="pp-pal-swatch" onclick="PoE2OverlayUI.openPricePaletteModal()" title="点击自定义「${m.name}」颜色">
          <div class="pp-pal-swatch-top">
            <span>${esc(m.name)}</span>
            <span class="pp-pal-swatch-dot" style="${dotStyle}"></span>
          </div>
          <div class="${sampleCls}" style="${sampleStyle}">${esc(m.sample)}</div>
          <div class="pp-pal-swatch-hex mono">${esc(hexTxt)}</div>
        </div>
      `;
    }).join("");
  }

  function _renderPricePaletteModalRows() {
    const box = document.getElementById("pp-pal-modal-rows");
    if (!box) return;
    box.innerHTML = PRICE_PALETTE_META.map((m) => {
      const val = _ppPaletteDraft[m.key] || "auto";
      const isAuto = val === "auto";
      const pickerVal = isAuto ? m.defaultHex : val;
      const useGrad = isAuto && m.isGrad;
      const spanCls = useGrad ? "mono is-top-grad" : "mono";
      const spanStyle = useGrad ? "" : `color:${pickerVal}`;
      return `
        <div class="pp-pal-modal-row" data-pal-tier="${m.key}">
          <div>
            <div style="font-size:12.5px;font-weight:700">${esc(m.name)}</div>
            <div class="dim" style="font-size:10.5px">${esc(m.sub)}</div>
          </div>
          <input type="color" class="pp-pal-color-inp" id="pp-pal-pick-${m.key}" value="${pickerVal}" onchange="PoE2OverlayUI.onPaletteTierInput('${m.key}', this.value, 'picker')" aria-label="${esc(m.name)}取色器" />
          <input type="text" class="pp-pal-hex-inp mono" id="pp-pal-hex-${m.key}" maxlength="7" value="${isAuto ? 'auto' : val}" placeholder="auto" oninput="PoE2OverlayUI.onPaletteTierInput('${m.key}', this.value, 'text')" aria-label="${esc(m.name)}十六进制色值" />
          <div class="pp-pal-dual-prev">
            <span class="pp-pal-pill-dark" title="暗黑装备浮窗预览"><span class="${spanCls}" id="pp-pal-prev-d-${m.key}" style="${spanStyle}">${esc(m.sample)}</span></span>
            <span class="pp-pal-pill-light" title="浅色通货交易所预览"><span class="${spanCls}" id="pp-pal-prev-l-${m.key}" style="${spanStyle}">${esc(m.sample)}</span></span>
          </div>
          <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.resetPaletteTier('${m.key}')">默认</button>
        </div>
      `;
    }).join("");
  }

  function openPricePaletteModal() {
    _ppPaletteDraft = _sanitizePricePalette(_ppPaletteCfg);
    _renderPricePaletteModalRows();
    const m = document.getElementById("modal-price-palette");
    if (m) m.hidden = false;
  }

  function closePricePaletteModal() {
    const m = document.getElementById("modal-price-palette");
    if (m) m.hidden = true;
  }

  function onPaletteTierInput(tierKey, rawVal, source) {
    const meta = PRICE_PALETTE_META.find((x) => x.key === tierKey);
    if (!meta) return;
    const s = String(rawVal || "").trim();
    if (s === "" || s.toLowerCase() === "auto") {
      _ppPaletteDraft[tierKey] = "auto";
    } else if (/^#[0-9a-fA-F]{6}$/.test(s)) {
      _ppPaletteDraft[tierKey] = s.toUpperCase();
    } else if (/^[0-9a-fA-F]{6}$/.test(s)) {
      _ppPaletteDraft[tierKey] = `#${s.toUpperCase()}`;
    } else if (source === "text") {
      return;
    }
    const val = _ppPaletteDraft[tierKey];
    const isAuto = val === "auto";
    const effHex = isAuto ? meta.defaultHex : val;
    if (source !== "picker") {
      const pk = document.getElementById(`pp-pal-pick-${tierKey}`);
      if (pk) pk.value = effHex;
    }
    if (source !== "text") {
      const tx = document.getElementById(`pp-pal-hex-${tierKey}`);
      if (tx) tx.value = isAuto ? "auto" : val;
    }
    const useGrad = isAuto && meta.isGrad;
    ["d", "l"].forEach((bg) => {
      const el = document.getElementById(`pp-pal-prev-${bg}-${tierKey}`);
      if (!el) return;
      el.classList.toggle("is-top-grad", useGrad);
      el.style.color = useGrad ? "" : effHex;
    });
  }

  function resetPaletteTier(tierKey) {
    _ppPaletteDraft[tierKey] = "auto";
    onPaletteTierInput(tierKey, "auto", "reset");
  }

  function resetPricePaletteAll(inModal = false) {
    if (inModal) {
      _ppPaletteDraft = Object.assign({}, DEFAULT_PRICE_PALETTE);
      _renderPricePaletteModalRows();
      toast("已恢复原生 5 色预览，点击「保存色板设置」生效");
      return;
    }
    _ppPaletteCfg = Object.assign({}, DEFAULT_PRICE_PALETTE);
    _ppPaletteDraft = Object.assign({}, DEFAULT_PRICE_PALETTE);
    renderPricePaletteBar();
    onPatchOptionChanged();
    toast("已恢复 PoE2 原生 5 档物价配色（含顶价红金渐变）");
  }

  function savePricePaletteModal() {
    _ppPaletteCfg = _sanitizePricePalette(_ppPaletteDraft);
    closePricePaletteModal();
    renderPricePaletteBar();
    onPatchOptionChanged();
    toast("5 档真彩色调色盘已保存！点击「写入补丁」或「仅刷市价」立即生效");
  }

  function onTabletSubToggleChanged() {
    const tb = Boolean(document.getElementById("pp-inc-tablet-base")?.checked);
    const ta = Boolean(document.getElementById("pp-inc-tablet-affix")?.checked);
    const master = document.getElementById("pp-inc-tablets");
    if (master) master.checked = tb || ta;
    onPatchOptionChanged();
  }

  function jumpToCurrencySettings() {
    switchSubTab("patches", "visuals");
    renderPriceCurrencyStudio();
    setTimeout(() => {
      document.getElementById("pp-currency-studio")?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 60);
  }

  function _readPricePatchFormOpts() {
    const mapIcons = Boolean(document.getElementById("pp-inc-map-icons")?.checked);
    const tabIcons = Boolean(document.getElementById("pp-inc-tablet-icons")?.checked);
    const gemsOn = Boolean(document.getElementById("pp-inc-gems")?.checked);
    const tabOn = Boolean(document.getElementById("pp-inc-tablets")?.checked);
    const tabBaseEl = document.getElementById("pp-inc-tablet-base");
    const tabAffixEl = document.getElementById("pp-inc-tablet-affix");
    const tabBaseOn = tabOn && (tabBaseEl ? Boolean(tabBaseEl.checked) : true);
    const tabAffixOn = tabOn && (tabAffixEl ? Boolean(tabAffixEl.checked) : true);
    const tabIsoEl = document.getElementById("pp-tablet-isolated");
    const tabIsoOn = tabIsoEl ? Boolean(tabIsoEl.checked) : true;
    const colorNamesEl = document.getElementById("pp-colorize-names");
    const colorNamesOn = colorNamesEl ? Boolean(colorNamesEl.checked) : true;
    const colorTabAffixEl = document.getElementById("pp-colorize-tablet-affixes");
    const colorTabAffixOn = colorTabAffixEl ? Boolean(colorTabAffixEl.checked) : true;
    const uniqMarkupEl = document.getElementById("pp-unique-markup");
    const hideChaosEl = document.getElementById("pp-hide-chaos-self");
    const curOn = Boolean(document.getElementById("pp-inc-currency")?.checked);
    const uniqOn = Boolean(document.getElementById("pp-inc-uniques")?.checked);
    const affixOn = Boolean(document.getElementById("pp-inc-affix")?.checked);
    const mapDangerOn = Boolean(document.getElementById("pp-inc-map-danger")?.checked);
    const expOn = Boolean(document.getElementById("pp-inc-expedition")?.checked);
    const oceanEl = document.getElementById("pp-inc-ocean-rumours");
    const oceanOn = oceanEl ? Boolean(oceanEl.checked) : true;
    const expRunesEl = document.getElementById("pp-inc-expedition-runes");
    const expRunesOn = expRunesEl ? Boolean(expRunesEl.checked) : true;
    const expRuneStyleRaw = String(document.getElementById("pp-exp-rune-style")?.value || "banana_art");
    const miniOn = Boolean(document.getElementById("pp-inc-minimap")?.checked);
    const mechOn = Boolean(document.getElementById("pp-inc-mechanics")?.checked);
    const qolOn = Boolean(document.getElementById("pp-inc-qol")?.checked);
    const showPrice = Boolean(document.getElementById("pp-icon-show-price")?.checked);
    const zhModeRaw = String(document.getElementById("pp-zh-mode")?.value || "zh_cn_full");
    const zhSlotRaw = String(document.getElementById("pp-zh-slot")?.value || "ja_jp");
    const zhFontRaw = String(document.getElementById("pp-zh-font")?.value || "cn_serif");
    const zhSubEl = document.getElementById("pp-zh-subtitles");
    const minExRaw = document.getElementById("pp-min-ex")?.value;
    const minExNum = (minExRaw !== undefined && minExRaw !== "") ? Number(minExRaw) : 1;
    const styleRaw = String(document.getElementById("pp-style")?.value || "prefix");
    return {
      include_icon_overhaul: mapIcons || tabIcons,
      include_map_icons: mapIcons,
      include_tablet_icons: tabIcons,
      include_uncut_gems: Boolean(document.getElementById("pp-inc-uncut-gems")?.checked),
      include_arabic_numerals: Boolean(document.getElementById("pp-inc-arabic-numerals")?.checked),
      icon_show_price: showPrice,
      icon_style: String(document.getElementById("pp-icon-style")?.value || "banana_art"),
      include_currency: curOn,
      include_uniques: uniqOn,
      include_waystones: mapIcons,
      include_gems: gemsOn,
      include_map_hazards: mapDangerOn,
      include_tablets: tabOn,
      include_tablet_base_prices: tabBaseOn,
      include_tablet_affix_prices: tabAffixOn,
      tablet_isolated_mode: tabIsoOn,
      colorize_price_names: colorNamesOn,
      colorize_tablet_affixes: colorTabAffixOn,
      price_palette: _sanitizePricePalette(_ppPaletteCfg),
      unique_label_mode: uniqMarkupEl?.checked ? "markup" : "follow_style",
      hide_chaos_self: Boolean(hideChaosEl?.checked),
      include_affix_tiers: affixOn,
      include_expedition_trials: expOn,
      include_ocean_rumours: oceanOn,
      include_expedition_runes: expRunesOn,
      expedition_rune_style: expRuneStyleRaw === "classic_overlay" ? "classic_overlay" : "banana_art",
      include_minimap_boost: miniOn,
      include_item_purposes: mechOn,
      include_craft_bases: qolOn,
      include_global_zh: Boolean(document.getElementById("pp-inc-global-zh")?.checked),
      global_zh_mode: zhModeRaw === "zh_tw_official" ? "zh_tw_official" : "zh_cn_full",
      global_zh_slot: zhSlotRaw === "native_zhtw" ? "native_zhtw" : "ja_jp",
      global_zh_font: ["cn_serif", "noto_sc", "vanilla_tc"].includes(zhFontRaw) ? zhFontRaw : "cn_serif",
      global_zh_subtitles: zhSubEl ? Boolean(zhSubEl.checked) : true,
      preserve_base_names: Boolean(document.getElementById("pp-preserve-base-names")?.checked),
      csd_mode: String(document.getElementById("pp-csd-mode")?.value || "color_and_tag"),
      min_exalted: Number.isFinite(minExNum) ? minExNum : 1,
      style: ["prefix", "suffix", "equals_suffix"].includes(styleRaw) ? styleRaw : "prefix",
      target_lang: String(document.getElementById("pp-lang")?.value || "auto"),
      price_currency_cfg: _readPriceCurrencyFormCfg(),
      custom_rules: _cloneCustomRules(PP_CUSTOM.rules),
      custom_prices: (window.PoE2CustomPrices && typeof window.PoE2CustomPrices.getCustomPricesConfig === "function")
        ? window.PoE2CustomPrices.getCustomPricesConfig()
        : (STATE.config?.price_patch_options?.custom_prices || undefined),
      feature_modules: (window.PoE2FeatureModules && typeof window.PoE2FeatureModules.getModulesState === "function")
        ? window.PoE2FeatureModules.getModulesState()
        : (STATE.config?.price_patch_options?.feature_modules || STATE.config?.feature_modules || undefined),
      scan_scene_mode: STATE.config?.price_patch_options?.scan_scene_mode || STATE.config?.scan_scene_mode || undefined,
    };
  }

  function syncGlobalZhUiState() {
    const swEl = document.getElementById("pp-inc-global-zh");
    const modeEl = document.getElementById("pp-zh-mode");
    const slotEl = document.getElementById("pp-zh-slot");
    const fontEl = document.getElementById("pp-zh-font");
    const fontField = document.getElementById("pp-zh-font-field");
    const subEl = document.getElementById("pp-zh-subtitles");
    const subChip = document.getElementById("pp-zh-subtitles-chip");
    const cardEl = document.getElementById("pp-global-zh-card");
    const cfgRow = document.getElementById("pp-zh-config-row");
    const pillEl = document.getElementById("pp-zh-status-pill");
    const cnNote = document.getElementById("pp-zh-cn-auto-note");
    const legacyNote = document.getElementById("pp-zh-legacy-note");
    const hintTxt = document.getElementById("pp-zh-ingame-hint-text");

    const uBadge = document.getElementById("patch-zh-badge");
    const uCnHint = document.getElementById("patch-zh-cn-hint");
    const uGoBtn = document.getElementById("btn-zh-go-overview");
    const uPureBtn = document.getElementById("btn-zh-pure-apply");
    const uLegacyBtn = document.getElementById("btn-zh-clean-legacy");

    const st = _ppLastStatus || {};
    const isCnNative = Boolean(st.is_cn_native_client);
    const hasLegacy = Boolean(st.has_legacy_zhtw_backup);
    const isZhPatched = Boolean(st.is_zh_patched);
    const installedMode = String(st.zh_mode || "");
    const enabled = !isCnNative && Boolean(swEl?.checked);
    const mode = modeEl?.value === "zh_tw_official" ? "zh_tw_official" : "zh_cn_full";
    const slot = slotEl?.value === "native_zhtw" ? "native_zhtw" : "ja_jp";
    const isOfficialTw = mode === "zh_tw_official";

    if (swEl) swEl.disabled = isCnNative;
    if (cardEl) {
      cardEl.classList.toggle("is-enabled", enabled);
      cardEl.classList.toggle("is-cn-native", isCnNative);
    }
    if (cfgRow) cfgRow.classList.toggle("is-dimmed", !enabled);
    if (modeEl) modeEl.disabled = !enabled;
    if (slotEl) slotEl.disabled = !enabled;
    if (fontEl) {
      fontEl.disabled = !enabled || isOfficialTw;
      fontEl.title = isOfficialTw
        ? "官方原版繁体中文直接使用游戏原生 Noto CJK TC 字体"
        : "选择简体中文渲染字体（推荐国服原版筑紫明朝体，零方框缺字）";
    }
    if (fontField) fontField.classList.toggle("is-font-locked", enabled && isOfficialTw);
    if (subEl) subEl.disabled = !enabled;
    if (subChip) {
      subChip.classList.toggle("is-checked", Boolean(subEl?.checked));
      subChip.classList.toggle("is-disabled", !enabled);
    }

    if (cnNote) cnNote.hidden = !isCnNative;
    if (legacyNote) legacyNote.hidden = !hasLegacy;
    if (uLegacyBtn) uLegacyBtn.hidden = !hasLegacy;
    if (uCnHint) uCnHint.hidden = !(isCnNative || (STATE.config.realm === "cn" && !st.client_kind));
    if (uGoBtn) uGoBtn.disabled = isCnNative;
    if (uPureBtn) uPureBtn.disabled = isCnNative;

    if (hintTxt) {
      const slotDesc = slot === "native_zhtw"
        ? "原生繁中入口，内置 / 市集保持英文 · 过滤器需在「掉落过滤工坊」勾选「显价补丁防冲突」"
        : "日语槽位推荐：100% 兼容所有英文过滤器（NeverSink / FilterBlade / 流放实验室）与全显价，市集按 Alt+S 用全中文浮窗！";
      hintTxt.textContent = isOfficialTw
        ? `生效步骤：写入后启动游戏 → 设置 (Options) → UI → 语言 (Language) 选择「繁體中文」（${slotDesc}）`
        : `生效步骤：写入后启动游戏 → 设置 (Options) → UI → 语言 (Language) 选择「简体中文」（${slotDesc}）`;
    }

    let badgeText = "未启用";
    let badgeCls = "pill";
    if (isCnNative) {
      badgeText = "国服原生简中";
      badgeCls = "pill pill-emerald";
    } else if (isZhPatched) {
      if (!enabled || (installedMode && installedMode !== mode)) {
        badgeText = "待写入";
        badgeCls = "pill pill-gold";
      } else if (installedMode === "zh_tw_official") {
        badgeText = "官繁 · 已融合";
        badgeCls = "pill pill-emerald";
      } else {
        badgeText = "全简中 · 已融合";
        badgeCls = "pill pill-emerald";
      }
    } else if (enabled) {
      badgeText = "待写入";
      badgeCls = "pill pill-gold";
    }

    if (pillEl) {
      pillEl.textContent = badgeText;
      pillEl.className = badgeCls;
    }
    if (uBadge) {
      uBadge.textContent = badgeText;
      uBadge.className = badgeCls;
    }
  }

  function onGlobalZhChanged() {
    syncGlobalZhUiState();
    onPatchOptionChanged();
  }

  function _syncLegacyAndMirrors() {
    const chk = (id) => Boolean(document.getElementById(id)?.checked);
    const setChk = (id, v) => { const el = document.getElementById(id); if (el) el.checked = Boolean(v); };

    const mapIcons = chk("pp-inc-map-icons");
    const tabIcons = chk("pp-inc-tablet-icons");
    const uncut = chk("pp-inc-uncut-gems");
    const arabic = chk("pp-inc-arabic-numerals");
    const showPrice = chk("pp-icon-show-price");

    // Bidirectional mirrors in Sub-Tab 2
    setChk("pp-mirror-uncut-gems", uncut);
    setChk("pp-mirror-arabic-numerals", arabic);
    const tabMaster = chk("pp-inc-tablets");
    const tbEl = document.getElementById("pp-inc-tablet-base");
    const taEl = document.getElementById("pp-inc-tablet-affix");
    if (tbEl && taEl) {
      if (tabMaster && !tbEl.checked && !taEl.checked) {
        tbEl.checked = true;
        taEl.checked = true;
      }
      tbEl.disabled = !tabMaster;
      taEl.disabled = !tabMaster;
    }

    // Hidden legacy aliases for zero-regression compatibility
    setChk("pp-inc-icons", mapIcons || tabIcons);
    setChk("pp-inc-icon-price", showPrice);
    setChk("pp-inc-hazards", chk("pp-inc-map-danger"));
    setChk("pp-inc-affix-tiers", chk("pp-inc-affix"));
    setChk("pp-inc-waystones", chk("pp-inc-gems") || mapIcons);
    setChk("pp-inc-purposes", chk("pp-inc-mechanics"));
    setChk("pp-inc-craft-bases", chk("pp-inc-qol"));

    // Update chip .is-checked classes + 4 module card counters & master switches
    Object.entries(PP_MODULE_GROUPS).forEach(([grp, ids]) => {
      let activeCnt = 0;
      ids.forEach((id) => {
        const inp = document.getElementById(id);
        const on = Boolean(inp?.checked);
        if (on) activeCnt += 1;
        const lbl = inp?.closest(".pp-mod-chip");
        if (lbl) lbl.classList.toggle("is-checked", on);
      });
      const cntEl = document.getElementById(`pp-grp-count-${grp}`);
      if (cntEl) cntEl.textContent = `${activeCnt}/${ids.length}`;
      const sw = document.querySelector(`.pp-switch[data-pp-group="${grp}"]`);
      if (sw) {
        sw.checked = activeCnt === ids.length;
        sw.indeterminate = activeCnt > 0 && activeCnt < ids.length;
      }
    });

    // Highlight matching preset card
    const cur = _readPricePatchFormOpts();
    const matchKeys = [
      "include_map_icons", "include_tablet_icons", "include_uncut_gems", "include_arabic_numerals",
      "icon_show_price", "include_currency", "include_uniques", "include_tablets", "include_gems",
      "include_map_hazards", "include_affix_tiers", "include_expedition_trials", "include_ocean_rumours", "include_expedition_runes",
      "include_minimap_boost", "include_item_purposes", "include_craft_bases", "csd_mode",
    ];
    let activePreset = "";
    for (const [k, p] of Object.entries(PRICE_PATCH_PRESETS)) {
      if (matchKeys.every((mk) => cur[mk] === p[mk])) {
        activePreset = k;
        break;
      }
    }
    document.querySelectorAll(".pp-preset-card[data-pp-preset]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.ppPreset === activePreset);
    });
  }

  function _computePatchBaselineJson() {
    try {
      const opts = Object.assign({}, _readPricePatchFormOpts());
      delete opts.custom_prices;
      delete opts.feature_modules;
      delete opts.scan_scene_mode;
      return JSON.stringify(opts);
    } catch {
      return "";
    }
  }

  function capturePatchBaseline() {
    _ppSavedBaselineJson = _computePatchBaselineJson();
    updatePatchDirtyState();
  }

  function updatePatchDirtyState() {
    const dirtyPill = document.getElementById("pp-dirty-pill");
    const applyBtn = document.getElementById("btn-pp-apply");
    const isDirty = Boolean(_ppSavedBaselineJson && _computePatchBaselineJson() !== _ppSavedBaselineJson);
    if (dirtyPill) dirtyPill.hidden = !isDirty;
    if (applyBtn) applyBtn.classList.toggle("is-dirty", isDirty);
  }

  let _ppSaveOptsTimer = null;

  function renderPatchSyncMeta(meta) {
    const el = document.getElementById("pp-cloud-persist-note");
    if (!el || !meta) return;
    if (meta.cloud_syncing) {
      el.style.color = "var(--gold-bright)";
      el.textContent = "已存本机 · 正在自动同步补丁方案到云端…";
    } else if (meta.cloud_synced && meta.logged_in) {
      el.style.color = "var(--emerald)";
      el.textContent = `已存本机 · 云端已自动备份${meta.cloud_last_sync ? `（${meta.cloud_last_sync}）` : ""}，换电脑登录自动恢复`;
    } else if (meta.logged_in) {
      el.style.color = "var(--cyan-bright)";
      el.textContent = meta.cloud_last_sync
        ? `已存本机 · 最近云端同步 ${meta.cloud_last_sync}（修改即自动云备份）`
        : "已存本机 · 修改补丁开关与 BD 定制将自动备份至云端";
    } else {
      el.style.color = "var(--text-muted)";
      el.textContent = "已自动保存到本机 · 登录账号可同步开启云端漫游防丢档";
    }
  }

  function _scheduleSavePatchOptions() {
    const curOpts = _readPricePatchFormOpts();
    STATE.config.price_patch_options = Object.assign({}, STATE.config.price_patch_options || {}, curOpts);
    if (_ppSaveOptsTimer) clearTimeout(_ppSaveOptsTimer);
    _ppSaveOptsTimer = setTimeout(async () => {
      const res = await apiCall("save_price_patch_options", _readPricePatchFormOpts());
      if (res?.ok) {
        if (res.options) STATE.config.price_patch_options = res.options;
        renderPatchSyncMeta({
          local_saved: true,
          cloud_synced: false,
          cloud_syncing: Boolean(res.logged_in),
          logged_in: Boolean(res.logged_in),
          cloud_last_sync: res.cloud_last_sync || STATE.config.cloud_last_sync || "",
        });
      }
    }, 240);
  }

  function onPatchOptionChanged() {
    _syncLegacyAndMirrors();
    renderPriceCurrencyStudio();
    renderPricePaletteBar();
    renderCustomLivePreview();
    updatePatchDirtyState();
    _scheduleSavePatchOptions();
  }

  function syncVisualMirror(kind, checked) {
    const id = kind === "arabic_numerals" ? "pp-inc-arabic-numerals" : "pp-inc-uncut-gems";
    const el = document.getElementById(id);
    if (el) el.checked = Boolean(checked);
    onPatchOptionChanged();
  }

  function togglePatchModuleGroup(groupKey, checked) {
    const ids = PP_MODULE_GROUPS[groupKey];
    if (!ids) return;
    ids.forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.checked = Boolean(checked);
    });
    onPatchOptionChanged();
  }

  function _applyPricePatchFormOpts(opts, isBaseline = false) {
    if (!opts || typeof opts !== "object") return;
    const setChk = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.checked = Boolean(v); };
    const setVal = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.value = String(v); };

    const mapIcons = opts.include_map_icons !== undefined ? opts.include_map_icons : opts.include_icon_overhaul;
    const tabIcons = opts.include_tablet_icons !== undefined ? opts.include_tablet_icons : opts.include_icon_overhaul;
    setChk("pp-inc-map-icons", mapIcons);
    setChk("pp-inc-tablet-icons", tabIcons);
    setChk("pp-inc-uncut-gems", opts.include_uncut_gems);
    setChk("pp-inc-arabic-numerals", opts.include_arabic_numerals !== undefined ? opts.include_arabic_numerals : true);
    setChk("pp-icon-show-price", opts.icon_show_price);
    setVal("pp-icon-style", opts.icon_style);
    setChk("pp-inc-currency", opts.include_currency);
    setChk("pp-inc-uniques", opts.include_uniques);
    setChk("pp-inc-tablets", opts.include_tablets);
    const tabBaseDef = opts.include_tablet_base_prices !== undefined ? opts.include_tablet_base_prices : (opts.include_tablets !== undefined ? opts.include_tablets : true);
    const tabAffixDef = opts.include_tablet_affix_prices !== undefined ? opts.include_tablet_affix_prices : (opts.include_tablets !== undefined ? opts.include_tablets : true);
    setChk("pp-inc-tablet-base", tabBaseDef);
    setChk("pp-inc-tablet-affix", tabAffixDef);
    setChk("pp-tablet-isolated", opts.tablet_isolated_mode !== undefined ? opts.tablet_isolated_mode : true);
    setChk("pp-colorize-names", opts.colorize_price_names !== undefined ? opts.colorize_price_names : true);
    setChk("pp-colorize-tablet-affixes", opts.colorize_tablet_affixes !== undefined ? opts.colorize_tablet_affixes : true);
    setChk("pp-unique-markup", opts.unique_label_mode === "markup");
    setChk("pp-hide-chaos-self", Boolean(opts.hide_chaos_self));
    if (opts.price_palette && typeof opts.price_palette === "object") {
      _ppPaletteCfg = _sanitizePricePalette(opts.price_palette);
    }
    renderPricePaletteBar();
    setChk("pp-inc-gems", opts.include_gems !== undefined ? opts.include_gems : opts.include_waystones);
    setChk("pp-inc-map-danger", opts.include_map_hazards);
    setChk("pp-inc-affix", opts.include_affix_tiers);
    setChk("pp-inc-expedition", opts.include_expedition_trials);
    setChk("pp-inc-ocean-rumours", opts.include_ocean_rumours !== undefined ? opts.include_ocean_rumours : true);
    setChk("pp-inc-expedition-runes", opts.include_expedition_runes !== undefined ? opts.include_expedition_runes : true);
    setVal("pp-exp-rune-style", opts.expedition_rune_style || "banana_art");
    setChk("pp-inc-minimap", opts.include_minimap_boost);
    setChk("pp-inc-mechanics", opts.include_item_purposes);
    setChk("pp-inc-qol", opts.include_craft_bases);
    if (opts.include_global_zh !== undefined) setChk("pp-inc-global-zh", opts.include_global_zh);
    if (opts.global_zh_mode !== undefined) setVal("pp-zh-mode", opts.global_zh_mode);
    if (opts.global_zh_slot !== undefined) setVal("pp-zh-slot", opts.global_zh_slot);
    if (opts.global_zh_font !== undefined) setVal("pp-zh-font", opts.global_zh_font);
    if (opts.global_zh_subtitles !== undefined) setChk("pp-zh-subtitles", opts.global_zh_subtitles);
    if (opts.preserve_base_names !== undefined) setChk("pp-preserve-base-names", opts.preserve_base_names);
    setVal("pp-csd-mode", opts.csd_mode);
    if (opts.min_exalted !== undefined) setVal("pp-min-ex", String(opts.min_exalted));
    setVal("pp-style", opts.style);
    setVal("pp-lang", opts.target_lang);

    if (opts.price_currency_cfg && typeof opts.price_currency_cfg === "object") {
      _applyPriceCurrencyFormCfg(opts.price_currency_cfg);
    } else {
      renderPriceCurrencyStudio();
    }

    if (opts.custom_rules && typeof opts.custom_rules === "object") {
      PP_CUSTOM.rules = _cloneCustomRules(opts.custom_rules);
      renderPatchCustomizer();
    }
    _syncLegacyAndMirrors();
    syncGlobalZhUiState();
    if (isBaseline) {
      capturePatchBaseline();
    } else {
      updatePatchDirtyState();
    }
  }

  function applyPricePatchPreset(presetKey) {
    const preset = PRICE_PATCH_PRESETS[presetKey];
    if (!preset) return;
    _applyPricePatchFormOpts(preset, false);
    _scheduleSavePatchOptions();
    toast(`已切换至「${preset.name}」并自动保存，点击顶栏「写入补丁」即可生效`);
  }

  function setPreviewZoom(level) {
    const canvas = document.getElementById("pp-preview-canvas");
    const b1 = document.getElementById("btn-pp-zoom-1");
    const b2 = document.getElementById("btn-pp-zoom-2");
    const zoomed = Number(level) >= 2;
    if (canvas) canvas.classList.toggle("is-zoomed", zoomed);
    if (b1) b1.classList.toggle("active", !zoomed);
    if (b2) b2.classList.toggle("active", zoomed);
  }

  function openPreviewStudioZoom() {
    switchSubTab("patches", "visuals");
    setPreviewZoom(2);
  }

  function jumpToAutoSyncSettings() {
    switchSubTab("patches", "visuals");
    setTimeout(() => {
      document.getElementById("pp-autosync-section")?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, 60);
  }

  function renderAutoSyncState(st) {
    if (!st || typeof st !== "object") return;
    STATE.pricePatchAutoSync = Object.assign({}, STATE.pricePatchAutoSync, st);
    const s = STATE.pricePatchAutoSync;
    const rawIv = Number(s.interval_hours ?? 6);
    const iv = Number.isFinite(rawIv) ? rawIv : 6;
    const en = Boolean(s.enabled) && iv >= 0;
    if (en && iv >= 0) {
      s.last_active_interval_hours = iv;
    }

    const pill = document.getElementById("pp-autosync-pill");
    const sumEl = document.getElementById("pp-autosync-summary");
    const detEl = document.getElementById("pp-autosync-detail");
    const swEl = document.getElementById("pp-auto-sync-enabled");
    const selEl = document.getElementById("pp-auto-sync-interval");

    if (swEl) swEl.checked = en;
    if (selEl) {
      const targetVal = en ? String(iv) : "-1";
      if (Array.from(selEl.options).some((o) => o.value === targetVal)) {
        selEl.value = targetVal;
      }
      selEl.disabled = false;
    }

    if (pill) {
      pill.classList.remove("is-pending", "is-running", "is-off");
      if (s.running) {
        pill.textContent = "自动刷价 · 同步中…";
        pill.classList.add("is-running");
      } else if (s.pending_after_exit) {
        pill.textContent = "待同步 · 关游戏后自动刷";
        pill.classList.add("is-pending");
      } else if (!en) {
        pill.textContent = "自动刷价 · 仅手动";
        pill.classList.add("is-off");
      } else if (iv === 0) {
        pill.textContent = "自动刷价 · 关游戏后";
      } else {
        pill.textContent = `自动刷价 · ${iv}h`;
      }
      pill.title = s.last_auto_sync_msg || "点击配置后台自动刷价周期";
    }

    const freqDesc = !en
      ? "后台自动刷价已关闭（可随时点顶栏「仅刷市价」手动 2 秒刷新）"
      : (iv === 0
        ? "每次退出游戏后自动静默刷新客户端底价与图标"
        : `后台每 ${iv} 小时自动检测最新市价（若游戏运行中则等待退出后刷新）`);

    if (sumEl) {
      if (s.running) sumEl.textContent = "正在后台静默同步最新市价到客户端…";
      else if (s.pending_after_exit) sumEl.textContent = "新行情已就绪，关闭游戏后将自动 2 秒静默刷新底价。";
      else if (s.last_auto_sync_msg) sumEl.textContent = `${freqDesc} · ${s.last_auto_sync_msg}`;
      else sumEl.textContent = freqDesc;
    }
    if (detEl) {
      const tail = s.last_auto_sync_at ? ` · 最近同步：${s.last_auto_sync_at}` : "";
      detEl.textContent = `${freqDesc}${tail}`;
    }
  }

  async function onAutoSyncSettingChanged(source) {
    const swEl = document.getElementById("pp-auto-sync-enabled");
    const selEl = document.getElementById("pp-auto-sync-interval");
    const prev = STATE.pricePatchAutoSync || {};
    const prevIv = Number(prev.interval_hours ?? 6);
    const prevEn = Boolean(prev.enabled) && prevIv >= 0;
    const savedActiveIv = Number(prev.last_active_interval_hours);
    const fallbackActiveIv = Number.isFinite(savedActiveIv) && savedActiveIv >= 0 ? savedActiveIv : 6;

    const rawIv = Number(selEl?.value ?? 6);
    let iv = Number.isFinite(rawIv) ? rawIv : 6;
    let en = Boolean(swEl?.checked);

    // 区分触发来源，彻底消除「关闭后开关点不开、选 6 小时跳回仅手动」的双向死锁
    const src = source === "switch" || source === "interval"
      ? source
      : (en !== prevEn ? "switch" : "interval");

    if (src === "switch") {
      if (en) {
        if (iv < 0) iv = fallbackActiveIv;
        if (selEl) selEl.value = String(iv);
        STATE.pricePatchAutoSync.last_active_interval_hours = iv;
      } else {
        if (prevIv >= 0) STATE.pricePatchAutoSync.last_active_interval_hours = prevIv;
        iv = -1;
        if (selEl) selEl.value = "-1";
      }
    } else {
      if (iv < 0) {
        if (prevIv >= 0) STATE.pricePatchAutoSync.last_active_interval_hours = prevIv;
        en = false;
        if (swEl) swEl.checked = false;
      } else {
        en = true;
        if (swEl) swEl.checked = true;
        STATE.pricePatchAutoSync.last_active_interval_hours = iv;
      }
    }

    if (selEl) selEl.disabled = false;
    const payloadIv = en ? iv : -1;
    const res = await apiCall("set_price_patch_auto_sync", en, payloadIv);
    if (res?.auto_sync) {
      renderAutoSyncState(res.auto_sync);
    } else {
      renderAutoSyncState({ enabled: en, interval_hours: payloadIv, pending_after_exit: false });
    }
    toast(en ? (iv === 0 ? "已开启：每次关闭游戏后自动刷价" : `已开启：每 ${iv} 小时后台自动刷价`) : "已切换为仅手动刷新市价");
  }

  function _pillClassForSample(s) {
    if (s.includes("致命") || s.includes("☠") || s.includes("⚠") || s.includes("高危")) return "pill-crimson";
    if (s.includes("T0") || s.includes("T1") || s.includes("顶") || s.includes("D]") || s.includes("神圣石") || s.includes("神聖石")) return "pill-gold";
    if (s.includes("高收益") || s.includes("★") || s.includes("✦") || s.includes("洗最低阶") || s.includes("涂油")) return "pill-emerald";
    return "pill-cyan";
  }

  function _formatPatchMetaLine(meta, statusObj) {
    if (!meta || !meta.updated_at) return "";
    const zhCnt = Number(meta.zh_patched_count || statusObj?.zh_patched_count || 0);
    const isPureZh = Boolean(meta.zh_only) || (statusObj?.is_zh_patched && !statusObj?.is_price_patched);
    const parts = isPureZh
      ? [`汉化 ${zhCnt || meta.files_patched || 0}`]
      : [
          `图标 ${meta.icons_patched || 0}`,
          `物品 ${meta.base_items_patched || 0}`,
          `词缀 ${(meta.hazards_and_affixes_patched || 0) + (meta.waystone_yield_patched || 0)}`,
          `碑牌 ${meta.tablet_mods_patched || 0}`,
          `小地图 ${meta.minimap_icons_patched || 0}`,
        ];
    if (!isPureZh && zhCnt > 0) parts.unshift(`汉化 ${zhCnt}`);
    const ratePart = (!isPureZh && meta.d2e !== undefined && meta.d2e !== null && Number(meta.d2e) > 0)
      ? ` · 1D=${esc(meta.d2e)}E`
      : "";
    const curPart = (!isPureZh && meta.price_currency_summary)
      ? ` · 单位[${esc(meta.price_currency_summary)}]`
      : "";
    const verPart = meta.patch_engine_version ? ` · 引擎 v${esc(meta.patch_engine_version)}` : "";
    return `<div class="dim" style="margin-top:4px">更新：${esc(meta.updated_at)}${ratePart}${curPart}${verPart} · 共写入 ${esc(meta.files_patched || zhCnt || 0)} 项资源（${esc(parts.join(" · "))}）</div>`;
  }

  function _renderSubTab5ZhLog(res) {
    const uLog = document.getElementById("patch-zh-log");
    if (!uLog || !res) return;
    const lines = [];
    const kindLbl = res.client_kind === "ggpk"
      ? "官网独立端 (Content.ggpk)"
      : (res.client_kind ? "Steam / Epic / Bundles2 客户端" : "客户端待检测");
    const langs = (res.languages_found || []).join(", ");
    if (res.client_kind) {
      lines.push(`客户端类型：${kindLbl}${langs ? ` · 语言表：${langs}` : ""}`);
    }
    if (res.is_cn_native_client) {
      lines.push("状态：已识别为腾讯国服原生简体中文客户端，无需开启国际服汉化。");
    } else if (res.is_zh_patched) {
      const mLbl = ZH_MODE_LABELS[res.zh_mode] || res.zh_mode || "完整简体中文";
      const fLbl = res.zh_mode === "zh_tw_official"
        ? "原生 Noto CJK TC"
        : (ZH_FONT_LABELS[res.zh_font] || res.zh_font || "国服原版筑紫明朝体");
      const cnt = Number(res.zh_patched_count || 0);
      lines.push(`汉化状态：已生效 · ${mLbl}${cnt > 0 ? `（已写入 ${cnt} 项汉化资源）` : ""}`);
      lines.push(`渲染字体：${fLbl}`);
      lines.push(res.is_price_patched
        ? "融合状态：已与功能补丁双包隔离融合，2 秒「仅刷市价」绝不覆盖汉化。"
        : "融合状态：当前为纯净汉化模式（可随时前往总览勾选功能补丁融合写入）。");
      const langName = res.zh_mode === "zh_tw_official" ? "繁體中文" : "简体中文";
      lines.push(`进游戏设置：Options → UI → Language 选择「${langName}」（原日语位置）即可生效。`);
    } else if (res.error) {
      lines.push(`提示：${res.error}`);
    } else {
      lines.push("汉化状态：尚未写入国际服汉化。");
      lines.push("点击「开启汉化并前往一键写入」可与功能补丁零冲突融合，或点击「仅安装纯净汉化」直接写入。");
    }
    if (res.has_legacy_zhtw_backup) {
      lines.push("迁移提示：检测到旧版第三方汉化备份 (.poe2-zhtw-backups)，写入新版时将自动先无损还原，也可点上方「清理旧版第三方汉化」手动还原。");
    }
    if (res.broken_global_ini_lang) {
      const badVals = (res.broken_global_ini_values || ["zh-CN"]).join("/");
      lines.push(`⚠️ 语言配置异常：检测到 poe2_production_Config.ini 残留 language=${badVals}（会导致国际服启动报 Failed to set language），点击「写入补丁」或「无损还原」将自动修复！`);
    }
    uLog.textContent = lines.join("\n");
  }

  function renderPricePatchUI(res) {
    if (!res) return;
    if (res.state === "original" || (res.patched === false && res.is_patched === false)) {
      _ppLastStatus = Object.assign({}, _ppLastStatus || {}, res, {
        patched: false,
        is_patched: false,
        is_price_patched: false,
        is_zh_patched: false,
        zh_mode: "",
        zh_font: "",
        zh_patched_count: 0,
      });
    } else {
      _ppLastStatus = Object.assign({}, _ppLastStatus || {}, res);
    }
    if (res.custom_catalog) PP_CUSTOM.catalog = res.custom_catalog;
    if (res.options) {
      const hasAppliedSnap = Boolean(
        (res.patched || res.is_patched || res.is_price_patched || res.is_zh_patched) &&
        res.applied_options &&
        typeof res.applied_options === "object" &&
        Object.keys(res.applied_options).length > 0
      );
      if (hasAppliedSnap) {
        const appliedSnap = Object.assign({
          include_global_zh: false,
          global_zh_mode: "zh_cn_full",
          global_zh_font: "cn_serif",
          global_zh_subtitles: true,
        }, res.applied_options);
        _applyPricePatchFormOpts(appliedSnap, true);
        _applyPricePatchFormOpts(res.options, false);
      } else {
        _applyPricePatchFormOpts(res.options, true);
      }
    } else {
      syncGlobalZhUiState();
    }
    if (res.auto_sync) renderAutoSyncState(res.auto_sync);
    renderPatchSyncMeta({
      local_saved: true,
      cloud_synced: Boolean(res.logged_in && res.cloud_last_sync),
      cloud_syncing: false,
      logged_in: Boolean(res.logged_in ?? STATE.account?.logged_in),
      cloud_last_sync: res.cloud_last_sync || STATE.config.cloud_last_sync || "",
    });
    if (typeof res.poe2_running === "boolean") {
      _updateProcAndWarnBanner(res.poe2_running, res.poe2_procs || []);
    }
    if (res.realm_dir_mismatch !== undefined) {
      const mismatchBar = document.getElementById("pp-realm-mismatch-bar");
      const mismatchTxt = document.getElementById("pp-realm-mismatch-text");
      const switchMatchBtn = document.getElementById("btn-pp-switch-match-dir");
      if (mismatchBar) {
        const isMismatch = res.realm_dir_mismatch === true;
        mismatchBar.hidden = !isMismatch;
        if (isMismatch) {
          const isCn = (res.realm || STATE.config.realm) === "cn";
          if (mismatchTxt) {
            mismatchTxt.textContent = String(
              res.error || res.realm_dir_mismatch_msg || (isCn
                ? "当前处于「腾讯国服」，但绑定目录为「国际服」客户端！请先切换至本机国服目录。"
                : "当前处于「国际服」，但绑定目录为「腾讯国服」客户端！请先切换至本机国际服目录。")
            );
          }
          const matchDir = String(res.realm_matching_dir || "").trim();
          if (switchMatchBtn) {
            if (matchDir) {
              switchMatchBtn.hidden = false;
              switchMatchBtn.textContent = isCn ? "⚡ 一键切到本机国服目录" : "⚡ 一键切到本机国际服目录";
              switchMatchBtn.title = matchDir;
              switchMatchBtn.onclick = () => saveGameDir(matchDir);
            } else {
              switchMatchBtn.hidden = true;
              switchMatchBtn.onclick = null;
            }
          }
        }
      }
    }
    if (res.state === "missing_dir") {
      togglePatchDirDrawer(true);
    }

    const pill = document.getElementById("pp-state-pill");
    const info = document.getElementById("pp-client-info");
    const log = document.getElementById("pp-status-log");
    const smpBox = document.getElementById("pp-samples-box");

    const isZhPatched = Boolean(res.is_zh_patched);
    const isPricePatched = res.is_price_patched !== undefined
      ? Boolean(res.is_price_patched)
      : Boolean((res.is_patched || res.patched || res.state === "patched") && !isZhPatched);
    const anyPatched = Boolean(isZhPatched || isPricePatched || res.is_patched || res.patched || res.state === "patched");

    if (pill) {
      if (res.state === "game_updated") {
        pill.textContent = "游戏已更新 · 需刷新";
        pill.className = "pill pill-gold";
      } else if (isZhPatched && isPricePatched) {
        pill.textContent = "已生效 · 汉化+功能";
        pill.className = "pill pill-emerald";
      } else if (isZhPatched && !isPricePatched) {
        pill.textContent = "已生效 · 纯汉化";
        pill.className = "pill pill-cyan";
      } else if (!isZhPatched && isPricePatched) {
        pill.textContent = "已生效 · 功能补丁";
        pill.className = "pill pill-emerald";
      } else if (anyPatched) {
        pill.textContent = "已生效 · 功能补丁";
        pill.className = "pill pill-emerald";
      } else if (res.state === "original") {
        pill.textContent = "原版未写入";
        pill.className = "pill pill-cyan";
      } else if (res.state === "game_running") {
        pill.textContent = "游戏运行中";
        pill.className = "pill pill-crimson";
      } else if (res.state === "missing_dir") {
        pill.textContent = "待选目录";
        pill.className = "pill pill-gold";
      } else {
        pill.textContent = res.ok ? "就绪" : "检测异常";
        pill.className = res.ok ? "pill pill-cyan" : "pill pill-crimson";
      }
    }

    if (info && res.client_kind) {
      const kindLbl = res.client_kind === "ggpk" ? "官网独立端 (Content.ggpk)" : "Bundles2 客户端 (WeGame / Steam / Epic)";
      const langs = (res.languages_found || []).join(", ") || "自动";
      info.textContent = `${kindLbl} · ${Number(res.file_count || 0).toLocaleString()} 资源 · 语言表：${langs}`;
    }

    const meta = res.meta || res.last_meta || {};
    if (log) {
      if (res.error) {
        log.innerHTML = `<div style="color:var(--crimson-bright);font-weight:600">${esc(res.error)}</div>`;
      } else if (res.message) {
        log.innerHTML = `<div style="color:var(--emerald);font-weight:600">${esc(res.message)}</div>` + _formatPatchMetaLine(meta, res);
      } else if (res.ok) {
        let bakTxt = res.has_backup ? "SHA-256 原版备份完好" : "首次写入时自动创建原版备份";
        let stateDesc = "原版客户端（尚未写入补丁）";
        if (res.state === "game_updated" || res.game_updated_since_patch) {
          stateDesc = "<span style='color:var(--gold-bright);font-weight:700'>检测到《流放之路 2》刚刚官方更新，旧补丁已被官服覆盖！</span>";
          bakTxt = "点击「写入补丁」将自动基于新版游戏索引重新建立安全备份并恢复补丁";
        } else if (isZhPatched && isPricePatched) {
          const modeTag = res.zh_mode === "zh_tw_official" ? "官方繁中" : "完整简中";
          stateDesc = `<span style='color:var(--emerald)'>已融合写入：国际服${modeTag} + 功能补丁</span>`;
        } else if (isZhPatched) {
          const modeTag = res.zh_mode === "zh_tw_official" ? "官方繁中" : "完整简中";
          stateDesc = `<span style='color:var(--cyan-bright)'>已写入：国际服纯净${modeTag}</span>`;
        } else if (anyPatched) {
          stateDesc = "<span style='color:var(--emerald)'>已写入流放实验室功能补丁</span>";
        }
        const extraNotices = [];
        if (res.patch_update_available && res.patch_update_reason) {
          extraNotices.push(`<div style="margin-top:4px;color:var(--cyan-bright);font-weight:600">✨ ${esc(res.patch_update_reason)}</div>`);
        }
        if (res.broken_global_ini_lang) {
          const badVals = (res.broken_global_ini_values || ["zh-CN"]).join("/");
          extraNotices.push(
            `<div style="margin-top:5px;color:var(--crimson-bright);font-weight:600">` +
            `⚠️ 检测到 poe2_production_Config.ini 残留异常语言项（<code>${esc(badVals)}</code>），会导致国际服启动闪退；点击「写入补丁」或「无损还原」将自动修复！` +
            `</div>`,
          );
        }
        if (res.third_party_detected) {
          const tpItems = [...(res.third_party_bundles || []), ...(res.third_party_backups || [])].slice(0, 4);
          extraNotices.push(
            `<div style="margin-top:5px;color:var(--gold-bright);display:flex;align-items:center;gap:8px;flex-wrap:wrap">` +
            `<span>⚠️ 检测到其他补丁特征${tpItems.length ? `（${esc(tpItems.join("、"))}）` : ""}，写入前可选择「兼容更新」或「彻底覆盖」。</span>` +
            `<button type="button" class="btn btn-ghost btn-sm" style="height:24px;padding:0 9px;font-size:11.5px;border-color:rgba(232,189,108,0.45);color:var(--gold-bright)" onclick="PoE2OverlayUI.openPatchConflictFromStatus()">选择更新 / 覆盖…</button>` +
            `</div>`,
          );
        }
        log.innerHTML = `<div><strong>客户端状态：</strong>${stateDesc}</div>` +
          `<div class="dim" style="margin-top:3px">${bakTxt}${res.index_sha256 ? ` · 校验 <code>${esc(String(res.index_sha256).slice(0, 12))}</code>` : ""}</div>` +
          extraNotices.join("") +
          _formatPatchMetaLine(meta, res);
      }
    }

    onPatchAlertStatus(res);
    _renderSubTab5ZhLog(res);
    syncGlobalZhUiState();

    if (smpBox && Array.isArray(meta.samples) && meta.samples.length) {
      smpBox.innerHTML = meta.samples.map((s) => `<span class="pill ${_pillClassForSample(s)}">${esc(s)}</span>`).join("");
    }
  }

  async function checkPricePatchStatus() {
    if (!hasBridge()) return null;
    const log = document.getElementById("pp-status-log");
    if (log) log.textContent = "正在只读体检游戏目录与 _.index.bin 索引状态…";
    const gdir = document.getElementById("patch-game-dir")?.value || "";
    const res = await apiCall("get_price_patch_status", gdir);
    if (res) renderPricePatchUI(res);
    return res;
  }

  function _setPatchCommandButtonsBusy(busy, activeAction = "") {
    const btnApp = document.getElementById("btn-pp-apply");
    const btnSync = document.getElementById("btn-pp-sync-prices");
    const btnChk = document.getElementById("btn-pp-check");
    const btnRst = document.getElementById("btn-pp-restore");
    [btnApp, btnSync, btnChk, btnRst].forEach((b) => { if (b) b.disabled = busy; });
    if (btnApp) {
      const sp = btnApp.querySelector("span");
      if (sp) sp.textContent = (busy && activeAction === "apply") ? "写入中…" : "写入补丁";
    }
    if (btnSync) {
      const sp = btnSync.querySelector("span");
      if (sp) sp.textContent = (busy && activeAction === "sync") ? "刷价中…" : "仅刷市价";
    }
    if (btnRst) {
      const sp = btnRst.querySelector("span");
      if (sp) sp.textContent = (busy && activeAction === "restore") ? "还原中…" : "无损还原";
    }
  }

  async function syncPricePatchPricesOnly() {
    const log = document.getElementById("pp-status-log");
    _setPatchCommandButtonsBusy(true, "sync");
    _startPricePatchProgress("步骤 1/3 · 极速同步最新市价", "正在拉取最新通货/暗金/碑牌实时底价并保留全部 BD 定制…");
    if (log) log.textContent = "正在极速刷新名称与图标底价…";
    try {
      const gdir = document.getElementById("patch-game-dir")?.value || "";
      const res = await apiCall("refresh_price_patch_prices_only", gdir);
      _stopPricePatchTimer();
      if (res?.code === "third_party_conflict") {
        _setPricePatchProgressUi(100, "检测到其他补丁 · 等待您选择更新或覆盖", res.conflict_info?.summary || "请选择「兼容更新」或「彻底覆盖」", "conflict");
        openPatchConflictModal(res.conflict_info || {}, { kind: "full", gdir });
        return;
      }
      if (res?.ok) {
        _setPricePatchProgressUi(100, "极速刷价完成 · 最新市价已写入客户端", res.message || "已完成仅刷市价，全部 BD 定制已保留！", "done");
        renderPricePatchUI(res);
        toast("已极速刷新客户端实时底价！");
      } else if (!hasBridge()) {
        _setPricePatchProgressUi(100, "预览模式 · 极速刷价演示完成", "1.8s 完成 44 项物价与图标底价刷新，保留 12 条 BD 定制。", "done");
        toast("预览模式：已模拟 2 秒极速刷新市价");
      } else {
        _setPricePatchProgressUi(100, "刷价未完成", res?.error || "刷新市价失败", "error");
        if (res) renderPricePatchUI(res);
        toast(res?.error || "刷新市价失败");
      }
    } catch (err) {
      const msg = String(err?.message || err || "刷新市价时出现异常");
      _setPricePatchProgressUi(100, "刷价异常", msg, "error");
      toast(msg);
    } finally {
      _stopPricePatchTimer();
      _setPatchCommandButtonsBusy(false);
    }
  }

  let _ppTimer = null;
  let _ppStartMs = 0;
  let _ppCurrentPct = 0;
  let _ppCreepCap = 0;

  function _stopPricePatchTimer() {
    if (_ppTimer) {
      clearInterval(_ppTimer);
      _ppTimer = null;
    }
  }

  function _setPricePatchProgressUi(pct, stage, detail, status) {
    const wrap = document.getElementById("pp-progress-wrap");
    const stEl = document.getElementById("pp-progress-stage");
    const pctEl = document.getElementById("pp-progress-pct");
    const fill = document.getElementById("pp-progress-fill");
    const track = document.getElementById("pp-progress-track");
    const detEl = document.getElementById("pp-progress-detail");
    const elapEl = document.getElementById("pp-progress-elapsed");
    if (!wrap) return;

    const clamped = Math.max(0, Math.min(100, Math.round(Number(pct || 0))));
    _ppCurrentPct = clamped;
    wrap.hidden = false;
    wrap.classList.remove("is-running", "is-done", "is-error", "is-conflict");
    wrap.classList.add(
      status === "done"
        ? "is-done"
        : (status === "error" ? "is-error" : ((status === "conflict" || status === "restore_conflict") ? "is-conflict" : "is-running")),
    );
    const inlineAct = document.getElementById("pp-conflict-inline-actions");
    if (inlineAct) inlineAct.hidden = status !== "conflict";
    const restoreAct = document.getElementById("pp-restore-choice-actions");
    if (restoreAct) restoreAct.hidden = status !== "restore_conflict";

    if (stEl && stage) stEl.textContent = stage;
    if (detEl && detail !== undefined) detEl.textContent = detail;
    if (pctEl) pctEl.textContent = `${clamped}%`;
    if (fill) fill.style.width = `${clamped}%`;
    if (track) track.setAttribute("aria-valuenow", String(clamped));
    if (elapEl && _ppStartMs > 0) {
      elapEl.textContent = `${((Date.now() - _ppStartMs) / 1000).toFixed(1)}s`;
    }
  }

  function _startPricePatchProgress(stage, detail) {
    _stopPricePatchTimer();
    _ppStartMs = Date.now();
    _ppCurrentPct = 2;
    _ppCreepCap = 9;
    _setPricePatchProgressUi(2, stage, detail, "running");
    _ppTimer = setInterval(() => {
      const elapEl = document.getElementById("pp-progress-elapsed");
      if (elapEl && _ppStartMs > 0) {
        elapEl.textContent = `${((Date.now() - _ppStartMs) / 1000).toFixed(1)}s`;
      }
      // 在 Rust 大索引解包/写入长步骤期间平滑微增，避免视觉假死（绝不超过下一阶段上限）
      if (_ppCurrentPct < _ppCreepCap) {
        _ppCurrentPct = Math.min(_ppCreepCap, _ppCurrentPct + 1);
        const pctEl = document.getElementById("pp-progress-pct");
        const fill = document.getElementById("pp-progress-fill");
        const track = document.getElementById("pp-progress-track");
        if (pctEl) pctEl.textContent = `${_ppCurrentPct}%`;
        if (fill) fill.style.width = `${_ppCurrentPct}%`;
        if (track) track.setAttribute("aria-valuenow", String(_ppCurrentPct));
      }
    }, 450);
  }

  function onPricePatchProgress(ev) {
    if (!ev || typeof ev !== "object") return;
    const status = String(ev.status || "running");
    const pct = Number(ev.percent ?? _ppCurrentPct);
    if (status === "running") {
      // 按阶段动态设置温和自动推进上限
      if (pct < 20) _ppCreepCap = 20;
      else if (pct < 34) _ppCreepCap = 34;
      else if (pct >= 84 && pct < 98) _ppCreepCap = 98;
      else _ppCreepCap = pct;
      _setPricePatchProgressUi(Math.max(_ppCurrentPct, pct), ev.stage, ev.detail, "running");
    } else {
      _stopPricePatchTimer();
      _setPricePatchProgressUi(100, ev.stage, ev.detail, status);
      if (status === "conflict" && !_pendingPatchConflict) {
        _pendingPatchConflict = { kind: "full" };
      }
    }
  }

  let _pendingPatchConflict = null;

  function openPatchConflictModal(conflictInfo, pendingAction) {
    closeModals(true);
    _pendingPatchConflict = pendingAction || { kind: "full" };
    if (conflictInfo && typeof conflictInfo === "object") {
      _ppLastStatus = Object.assign({}, _ppLastStatus || { ok: true, state: "original" }, {
        ok: true,
        error: "",
        third_party_detected: true,
        third_party_bundles: Array.isArray(conflictInfo.third_party_bundles)
          ? conflictInfo.third_party_bundles
          : (_ppLastStatus?.third_party_bundles || []),
        third_party_backups: Array.isArray(conflictInfo.third_party_backups)
          ? conflictInfo.third_party_backups
          : (_ppLastStatus?.third_party_backups || []),
        external_modified_after_patch: Boolean(
          conflictInfo.external_modified_after_patch ?? _ppLastStatus?.external_modified_after_patch,
        ),
      });
    }
    const sumEl = document.getElementById("pc-conflict-summary");
    const listEl = document.getElementById("pc-conflict-list");
    const reasons = Array.isArray(conflictInfo?.reasons) && conflictInfo.reasons.length
      ? conflictInfo.reasons
      : [conflictInfo?.summary || "检测到客户端已安装其他第三方补丁或外部索引改动。"];
    if (sumEl) {
      sumEl.textContent = "在写入前查验发现当前游戏客户端已存在其他补丁，为 100% 保护游戏文件尚未执行写入，请选择继续方式：";
    }
    if (listEl) {
      listEl.innerHTML = reasons.map((r) => `<li>${esc(r)}</li>`).join("");
    }
    const m = document.getElementById("modal-patch-conflict");
    if (m) {
      m.hidden = false;
      m.style.position = "fixed";
      m.style.inset = "0";
      m.style.display = "flex";
      m.style.alignItems = "center";
      m.style.justifyContent = "center";
      m.style.zIndex = "9999";
      _setBackgroundInert(true);
      setTimeout(() => {
        document.getElementById("btn-pc-update")?.focus();
      }, 40);
    } else {
      // 极端防御：若弹窗节点缺失绝不锁死背景交互，直接确保进度条内联操作按钮可见
      _setBackgroundInert(false);
    }
  }

  function onPatchConflictDetected(ev) {
    if (!ev || typeof ev !== "object") return;
    const cinfo = ev.conflict_info || {};
    const kind = ev.kind === "pure_zh" ? "pure_zh" : "full";
    _setPricePatchProgressUi(
      100,
      "检测到其他补丁 · 等待您选择更新或覆盖",
      cinfo.summary || "请选择「兼容更新」或「彻底覆盖」",
      "conflict",
    );
    const m = document.getElementById("modal-patch-conflict");
    if (m && !m.hidden) {
      _pendingPatchConflict = Object.assign({ kind }, _pendingPatchConflict || {});
      return;
    }
    openPatchConflictModal(cinfo, { kind });
  }

  function openPatchConflictFromStatus() {
    const st = _ppLastStatus || {};
    const reasons = [];
    const tpB = Array.isArray(st.third_party_bundles) ? st.third_party_bundles : [];
    const tpBk = Array.isArray(st.third_party_backups) ? st.third_party_backups : [];
    if (tpB.length) {
      reasons.push(`索引中存在 ${tpB.length} 个第三方自定义补丁包：${tpB.slice(0, 4).join("、")}${tpB.length > 4 ? " 等" : ""}`);
    }
    if (tpBk.length) {
      reasons.push(`目录中存在第三方补丁文件/备份：${tpBk.slice(0, 4).join("、")}${tpBk.length > 4 ? " 等" : ""}`);
    }
    if (st.external_modified_after_patch) {
      reasons.push("检测到您安装流放实验室补丁后，其他补丁/程序再次修改了游戏索引文件 _.index.bin");
    }
    openPatchConflictModal(
      { reasons, summary: reasons.join("；") || "检测到游戏客户端已安装其他第三方补丁" },
      { kind: "full" },
    );
  }

  function cancelPatchConflict() {
    _pendingPatchConflict = null;
    closeModals(true);
    _setPricePatchProgressUi(100, "已取消写入（未改动任何游戏文件）", "您可以随时点击「写入补丁」重新选择「兼容更新」或「彻底覆盖」。", "idle");
    if (_ppLastStatus) {
      renderPricePatchUI(Object.assign({}, _ppLastStatus, { ok: true, error: "", message: "" }));
    }
  }

  function resolvePatchConflict(mode) {
    const pending = _pendingPatchConflict;
    _pendingPatchConflict = null;
    closeModals(true);
    if (!pending) return;
    if (pending.kind === "pure_zh") {
      applyPureGlobalZhNow(mode);
    } else {
      applyPricePatchNow(mode);
    }
  }

  async function applyPricePatchNow(conflictMode = "") {
    const cmode = typeof conflictMode === "string" ? conflictMode : "";
    const log = document.getElementById("pp-status-log");
    _setPatchCommandButtonsBusy(true, "apply");
    _startPricePatchProgress(
      cmode === "update"
        ? "步骤 1/6 · 正在以「兼容更新」模式写入补丁"
        : (cmode === "overwrite" ? "步骤 1/6 · 正在以「彻底覆盖」模式写入补丁" : "步骤 1/6 · 正在查验环境与启动补丁任务"),
      "正在校验运行环境、第三方补丁状态与同步 1.0 实时行情…",
    );
    if (log) log.textContent = "正在执行客户端补丁，请留意顶栏下方实时进度条…";
    try {
      const opts = _readPricePatchFormOpts();
      const gdir = document.getElementById("patch-game-dir")?.value || "";
      const res = await apiCall("apply_price_patch", opts, gdir, true, cmode);
      _stopPricePatchTimer();
      if (res?.code === "third_party_conflict") {
        _setPricePatchProgressUi(100, "检测到其他补丁 · 等待您选择更新或覆盖", res.conflict_info?.summary || "请选择「兼容更新」或「彻底覆盖」", "conflict");
        openPatchConflictModal(res.conflict_info || {}, { kind: "full", opts, gdir });
        return;
      }
      if (res?.ok) {
        _setPricePatchProgressUi(100, "全部完成 · SHA-256 逐文件读回校验通过", res.message || "补丁写入成功，现在可以启动游戏！", "done");
        capturePatchBaseline();
        renderPricePatchUI(res);
        toast(res.message || "PoE2 1.0 终极全功能补丁写入成功！");
      } else if (!hasBridge()) {
        _setPricePatchProgressUi(100, "预览模式 · 模拟写入完成", "SHA-256 逐文件读回通过，已清除未写入修改标记。", "done");
        capturePatchBaseline();
        toast("预览模式：补丁写入演示完成");
      } else {
        _setPricePatchProgressUi(100, "写入未完成", res?.error || "写入失败", "error");
        if (res) renderPricePatchUI(res);
        toast(res?.error || "写入失败");
      }
    } catch (err) {
      const msg = String(err?.message || err || "写入补丁时发生前端/桥接异常");
      _setPricePatchProgressUi(100, "写入未完成", msg, "error");
      if (log) log.textContent = `写入异常：${msg}`;
      toast(msg);
    } finally {
      _stopPricePatchTimer();
      _setPatchCommandButtonsBusy(false);
    }
  }

  async function restorePricePatchNow(restoreMode = "") {
    const rmode = typeof restoreMode === "string" ? restoreMode : "";
    _setPatchCommandButtonsBusy(true, "restore");
    _startPricePatchProgress(
      rmode === "logical"
        ? "步骤 1/4 · 正在逻辑卸载物价层（保留后装第三方补丁）"
        : (rmode === "force_physical" ? "步骤 1/3 · 正在强制恢复原版索引备份" : "步骤 1/3 · 正在无损还原客户端"),
      rmode === "logical"
        ? "正在从实时索引精准剥离物价标签与 8 碑牌私有模板…"
        : "正在校验 SHA-256 原版索引备份并清理补丁包…",
    );
    try {
      const gdir = document.getElementById("patch-game-dir")?.value || "";
      if (rmode) {
        // 兼容 v2.10.3 冻结底座 1 参 restore_price_patch：写入一次性 _pending_restore_mode 桥接标志
        await apiCall("save_price_patch_options", { _pending_restore_mode: rmode });
      }
      const res = await apiCall("restore_price_patch", gdir);
      _stopPricePatchTimer();
      if (res?.code === "restore_external_modified") {
        _setPricePatchProgressUi(
          100,
          "检测到安装补丁后索引被其他补丁修改 · 请选择还原方式",
          "您可以选择「仅卸载物价层（保留后装第三方补丁）」或「强制恢复原版备份（清除全部补丁）」。",
          "restore_conflict",
        );
        toast("检测到后装第三方补丁，请在进度条下方选择「逻辑卸载」或「强制还原」");
        return;
      }
      if (res?.ok) {
        _setPricePatchProgressUi(
          100,
          res.logical_restore ? "逻辑卸载完成 · 已保留后装第三方补丁" : "还原完成 · 100% 恢复原版",
          res.message || "已无损还原原始游戏索引！",
          "done",
        );
        renderPricePatchUI(res);
        toast(res.message || "已 100% 无损还原原始游戏索引！");
      } else if (!hasBridge()) {
        _setPricePatchProgressUi(100, "预览模式 · 模拟还原完成", "已无损恢复原版索引。", "done");
        toast("预览模式：无损还原演示完成");
      } else {
        _setPricePatchProgressUi(100, "还原未完成", res?.error || "还原失败", "error");
        if (res) renderPricePatchUI(res);
        toast(res?.error || "还原失败");
      }
    } finally {
      _stopPricePatchTimer();
      _setPatchCommandButtonsBusy(false);
    }
  }

  function resolveRestoreConflict(mode) {
    restorePricePatchNow(String(mode || "logical"));
  }

  function cancelRestoreConflict() {
    _setPricePatchProgressUi(100, "已取消还原（未改动任何游戏文件）", "您的客户端与后装第三方补丁均保持原样。", "idle");
  }

  function jumpToPricePatch() {
    switchTab("patches");
    switchSubTab("patches", "price_patch");
  }

  /* ==================== v2.4.0 Custom Affix Highlighter & BD Map Hazard Studio ==================== */
  const PP_COLOR_HEX = {
    gold: "#FFC800",
    purple: "#E39EFF",
    cyan: "#0EBAFF",
    green: "#4AE63A",
    pink: "#EC7676",
    orange: "#FE9900",
    red: "#FF3737",
  };
  const PP_COLOR_NAME = {
    gold: "耀金",
    purple: "亮紫",
    cyan: "亮青",
    green: "翠绿",
    pink: "粉红",
    orange: "醒目橙",
    red: "鲜红",
  };

  const PP_CUSTOM = {
    catalog: null,
    rules: {
      enabled: true,
      build_preset: "default",
      map_overrides: {},
      gear_highlights: [],
      expedition_overrides: {},
      custom_keywords: [],
    },
    activeTab: "map",
    mapCat: "全部",
    gearCat: "全部",
    saveTimer: null,
  };

  function _cloneCustomRules(src) {
    const s = src && typeof src === "object" ? src : {};
    return {
      enabled: s.enabled !== false,
      build_preset: String(s.build_preset || "default"),
      map_overrides: Object.assign({}, s.map_overrides && typeof s.map_overrides === "object" ? s.map_overrides : {}),
      gear_highlights: Array.isArray(s.gear_highlights) ? s.gear_highlights.map((x) => Object.assign({}, x)) : [],
      expedition_overrides: Object.assign({}, s.expedition_overrides && typeof s.expedition_overrides === "object" ? s.expedition_overrides : {}),
      custom_keywords: Array.isArray(s.custom_keywords) ? s.custom_keywords.map((x) => Object.assign({}, x)) : [],
    };
  }

  async function ensurePatchCustomCatalog() {
    if (PP_CUSTOM.catalog) return PP_CUSTOM.catalog;
    const res = await apiCall("get_price_patch_custom_catalog");
    if (res?.catalog) {
      PP_CUSTOM.catalog = res.catalog;
      if (res.custom_rules) PP_CUSTOM.rules = _cloneCustomRules(res.custom_rules);
    }
    return PP_CUSTOM.catalog;
  }

  function _scheduleSaveCustomRules() {
    if (!STATE.config.price_patch_options) STATE.config.price_patch_options = {};
    STATE.config.price_patch_options.custom_rules = _cloneCustomRules(PP_CUSTOM.rules);
    renderCustomSummaryAndBadges();
    renderCustomLivePreview();
    updatePatchDirtyState();
    if (PP_CUSTOM.saveTimer) clearTimeout(PP_CUSTOM.saveTimer);
    PP_CUSTOM.saveTimer = setTimeout(async () => {
      const res = await apiCall("save_price_patch_custom_rules", PP_CUSTOM.rules);
      if (res?.ok && res.custom_rules) {
        STATE.config.price_patch_options.custom_rules = _cloneCustomRules(res.custom_rules);
      }
    }, 220);
  }

  function scrollToPatchCustomizer() {
    switchTab("patches");
    switchSubTab("patches", "custom");
  }

  function toggleCustomRulesEnabled(checked) {
    PP_CUSTOM.rules.enabled = Boolean(checked);
    _scheduleSaveCustomRules();
    toast(PP_CUSTOM.rules.enabled ? "已开启自定义词缀高亮与 BD 高危规则" : "已暂停自定义覆写（将仅使用内置默认规则）");
  }

  function applyCustomBuildPreset(presetKey) {
    const cat = PP_CUSTOM.catalog;
    const preset = cat?.build_presets?.[presetKey];
    if (!preset) return;
    PP_CUSTOM.rules = {
      enabled: true,
      build_preset: presetKey,
      map_overrides: Object.assign({}, preset.map_overrides || {}),
      gear_highlights: (preset.gear_highlights || []).map((x) => Object.assign({}, x)),
      expedition_overrides: Object.assign({}, preset.expedition_overrides || {}),
      custom_keywords: (preset.custom_keywords || []).map((x) => Object.assign({}, x)),
    };
    const chk = document.getElementById("pp-custom-enabled");
    if (chk) chk.checked = true;
    renderPatchCustomizer();
    _scheduleSaveCustomRules();
    toast(`已套用「${preset.name}」方案，点击顶栏「写入补丁」即可生效`);
  }

  function switchCustomTab(tabKey) {
    const normalized = tabKey === "expkw" ? "exp" : (["map", "gear", "exp", "kw"].includes(tabKey) ? tabKey : "map");
    PP_CUSTOM.activeTab = normalized;
    const keys = ["map", "gear", "exp", "kw"];
    keys.forEach((k) => {
      const btn = document.getElementById(`pp-ctab-${k}`);
      const panel = document.getElementById(`pp-cpanel-${k}`);
      const active = k === normalized;
      if (btn) {
        btn.setAttribute("aria-selected", active ? "true" : "false");
        btn.tabIndex = active ? 0 : -1;
      }
      if (panel) panel.hidden = !active;
    });
  }

  function _initCustomTabKeyboard() {
    const tl = document.getElementById("pp-custom-tablist");
    if (!tl || tl.dataset.kbBound) return;
    tl.dataset.kbBound = "1";
    const keys = ["map", "gear", "exp", "kw"];
    tl.addEventListener("keydown", (ev) => {
      const idx = keys.indexOf(PP_CUSTOM.activeTab);
      if (idx < 0) return;
      let next = -1;
      if (ev.key === "ArrowRight") next = (idx + 1) % keys.length;
      else if (ev.key === "ArrowLeft") next = (idx - 1 + keys.length) % keys.length;
      else if (ev.key === "Home") next = 0;
      else if (ev.key === "End") next = keys.length - 1;
      if (next >= 0) {
        ev.preventDefault();
        switchCustomTab(keys[next]);
        document.getElementById(`pp-ctab-${keys[next]}`)?.focus();
      }
    });
  }

  function renderCustomSummaryAndBadges() {
    const r = PP_CUSTOM.rules;
    const cat = PP_CUSTOM.catalog || {};
    const mapCnt = Object.keys(r.map_overrides || {}).length;
    const gearCnt = (r.gear_highlights || []).length;
    const expCnt = Object.keys(r.expedition_overrides || {}).length;
    const kwCnt = (r.custom_keywords || []).length;
    const total = mapCnt + gearCnt + expCnt + kwCnt;

    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    setTxt("pp-cnt-map", String((cat.map_mods || []).length || mapCnt));
    setTxt("pp-cnt-gear", String((cat.gear_affixes || []).length || gearCnt));
    setTxt("pp-cnt-exp", String((cat.expedition_mods || []).length || expCnt));
    setTxt("pp-cnt-kw", String(kwCnt));
    setTxt("pp-cnt-expkw", String(expCnt + kwCnt));
    setTxt("pp-custom-tab-badge", String(total));

    const ovCnt = document.getElementById("pp-custom-overview-count");
    if (ovCnt) ovCnt.textContent = total > 0 ? `（已改 ${total} 条）` : "";

    const presetName = cat.build_presets?.[r.build_preset]?.name || (total > 0 ? "个性化定制" : "1.0 通用标准");
    const chk = document.getElementById("pp-custom-enabled");
    if (chk) chk.checked = r.enabled !== false;

    const summaryPill = document.getElementById("pp-custom-summary-pill");
    if (summaryPill) {
      if (!r.enabled) {
        summaryPill.textContent = "已暂停定制";
        summaryPill.className = "pill";
      } else if (total > 0) {
        summaryPill.textContent = `${presetName} · 已定制 ${total} 条`;
        summaryPill.className = "pill pill-emerald";
      } else {
        summaryPill.textContent = "1.0 通用标准";
        summaryPill.className = "pill pill-gold";
      }
    }
    const stripMeta = document.getElementById("pp-custom-strip-meta");
    if (stripMeta) {
      stripMeta.textContent = !r.enabled
        ? "（已暂停）"
        : (total > 0 ? `（${presetName}：地图 ${mapCnt} · 装备 ${gearCnt} · 探险/词 ${expCnt + kwCnt}）` : "（1.0 通用标准）");
    }

    document.querySelectorAll("#pp-bd-preset-bar .pp-bd-pill").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.preset === r.build_preset);
    });
  }

  function renderCustomLivePreview() {
    const mapBox = document.getElementById("pp-live-map-preview");
    const gearBox = document.getElementById("pp-live-gear-preview");
    const cat = PP_CUSTOM.catalog;
    if (!cat || !mapBox || !gearBox) return;

    const r = PP_CUSTOM.rules;
    const showTag = (document.getElementById("pp-csd-mode")?.value || "color_and_tag") === "color_and_tag";
    const mapOv = r.enabled ? (r.map_overrides || {}) : {};
    const mods = cat.map_mods || [];

    const mapLines = [];
    const pushMapLine = (m, lvl) => {
      if (mapLines.length >= 4) return;
      const baseTxt = m.sample_zh || m.name;
      if (lvl === "none") {
        mapLines.push(`<div class="pp-poe-mod-line vanilla">${esc(baseTxt)}</div>`);
        return;
      }
      const hex = lvl === "lethal" ? "#FF5C66" : (lvl === "caution" ? "#FFA93A" : "#6EEB7B");
      const badge = lvl === "lethal" ? "致命" : (lvl === "caution" ? "注意" : "安全");
      mapLines.push(`<div class="pp-poe-mod-line" style="color:${hex}">${showTag ? `[${badge}] ` : ""}${esc(baseTxt)}</div>`);
    };

    const customLethal = mods.filter((m) => mapOv[m.id] === "lethal");
    const customCaution = mods.filter((m) => mapOv[m.id] === "caution");
    const customSafe = mods.filter((m) => mapOv[m.id] === "safe" || mapOv[m.id] === "none");
    customLethal.slice(0, 1).forEach((m) => pushMapLine(m, "lethal"));
    customCaution.slice(0, 1).forEach((m) => pushMapLine(m, "caution"));
    customSafe.slice(0, 1).forEach((m) => pushMapLine(m, mapOv[m.id]));
    if (mapLines.length < 4) {
      mapLines.push(`<div class="pp-poe-mod-line" style="color:#6EEB7B">${showTag ? "[高收益] " : ""}掉落物品稀有度提高 92%</div>`);
    }
    for (const m of mods) {
      if (mapLines.length >= 4) break;
      if (mapOv[m.id]) continue;
      pushMapLine(m, m.default_level || "caution");
    }
    mapBox.innerHTML = mapLines.join("");

    const gearLines = [];
    const gearById = Object.fromEntries((cat.gear_affixes || []).map((g) => [g.id, g]));
    if (r.enabled && Array.isArray(r.gear_highlights) && r.gear_highlights.length) {
      r.gear_highlights.slice(0, 3).forEach((hl) => {
        const g = gearById[hl.id];
        if (!g) return;
        const hex = PP_COLOR_HEX[hl.color] || "#FFC800";
        const minHint = Number(hl.min_val || 0) > 0 ? ` (≥${hl.min_val})` : "";
        const rawTag = String(hl.tag || g.short).replace(/^[★☠⚠✦○]\s*/, "");
        const tagTxt = showTag ? `[${rawTag}] ` : "";
        gearLines.push(`<div class="pp-poe-mod-line" style="color:${hex}">${esc(tagTxt)}${esc(g.sample_zh)}<span class="dim" style="font-size:10.5px;margin-left:4px">${esc(minHint)}</span></div>`);
      });
    }
    if (r.enabled && Array.isArray(r.custom_keywords)) {
      r.custom_keywords.filter((k) => k.scope === "gear").slice(0, 1).forEach((k) => {
        if (gearLines.length >= 3) return;
        const hex = PP_COLOR_HEX[k.color] || "#FFC800";
        const rawTag = String(k.tag || "自定").replace(/^[★☠⚠✦○]\s*/, "");
        gearLines.push(`<div class="pp-poe-mod-line" style="color:${hex}">${showTag ? `[${esc(rawTag)}] ` : ""}包含「${esc(k.keyword)}」的词缀</div>`);
      });
    }
    if (!gearLines.length) {
      gearLines.push(`<div class="pp-poe-mod-line" style="color:#FFC800">${showTag ? "[T0] " : ""}+4 全部投射物技能等级</div>`);
      gearLines.push(`<div class="pp-poe-mod-line" style="color:#E39EFF">${showTag ? "[T1] " : ""}暴击伤害加成 +42%</div>`);
      gearLines.push(`<div class="pp-poe-mod-line" style="color:#0EBAFF">${showTag ? "[T1] " : ""}攻击速度提高 24%</div>`);
    }
    gearLines.push(`<div class="pp-poe-mod-line vanilla">+34 敏捷（未勾选保持原版蓝字）</div>`);
    gearBox.innerHTML = gearLines.join("");
  }

  function renderCustomBdPresetsBar() {
    const bar = document.getElementById("pp-bd-preset-bar");
    const cat = PP_CUSTOM.catalog;
    if (!bar || !cat?.build_presets) return;
    const entries = Object.entries(cat.build_presets);
    bar.innerHTML = `<span class="dim" style="font-size:12px;margin-right:2px;font-weight:600">按流派一键套用：</span>` + entries.map(([k, p]) => {
      const active = PP_CUSTOM.rules.build_preset === k ? "active" : "";
      return `<button type="button" class="pp-bd-pill ${active}" data-preset="${esc(k)}" title="${esc(p.desc || "")}" onclick="PoE2OverlayUI.applyCustomBuildPreset('${esc(k)}')">${esc(p.name)}</button>`;
    }).join("");
  }

  function setCustomMapCat(catName) {
    PP_CUSTOM.mapCat = catName;
    renderCustomMapList();
  }

  function setCustomMapOverride(modId, lvl) {
    const mod = (PP_CUSTOM.catalog?.map_mods || []).find((m) => m.id === modId);
    if (!mod) return;
    if (lvl === mod.default_level) {
      delete PP_CUSTOM.rules.map_overrides[modId];
    } else {
      PP_CUSTOM.rules.map_overrides[modId] = lvl;
    }
    PP_CUSTOM.rules.build_preset = "custom";
    renderCustomMapList();
    _scheduleSaveCustomRules();
  }

  function renderCustomMapList() {
    const cat = PP_CUSTOM.catalog;
    const chipsBox = document.getElementById("pp-map-cats");
    const listBox = document.getElementById("pp-map-list");
    if (!cat || !listBox) return;

    const allMods = cat.map_mods || [];
    const ov = PP_CUSTOM.rules.map_overrides || {};
    const modCnt = Object.keys(ov).length;
    const cats = ["全部", "已定制", ...new Set(allMods.map((m) => m.cat))];
    if (chipsBox) {
      chipsBox.innerHTML = cats.map((c) => {
        const lbl = c === "已定制" ? `已定制 ${modCnt}` : c;
        return `<button type="button" class="pp-cat-chip ${PP_CUSTOM.mapCat === c ? "active" : ""}" onclick="PoE2OverlayUI.setCustomMapCat('${esc(c)}')">${esc(lbl)}</button>`;
      }).join("");
    }

    const q = (document.getElementById("pp-map-search")?.value || "").trim().toLowerCase();
    const filtered = allMods.filter((m) => {
      const isMod = Object.prototype.hasOwnProperty.call(ov, m.id);
      if ((PP_CUSTOM.mapCat === "已定制" || PP_CUSTOM.mapCat === "仅看已定制") && !isMod) return false;
      if (PP_CUSTOM.mapCat !== "全部" && PP_CUSTOM.mapCat !== "已定制" && PP_CUSTOM.mapCat !== "仅看已定制" && m.cat !== PP_CUSTOM.mapCat) return false;
      if (q && !(m.name.toLowerCase().includes(q) || m.short.toLowerCase().includes(q) || (m.desc || "").toLowerCase().includes(q) || m.cat.toLowerCase().includes(q))) return false;
      return true;
    });

    if (!filtered.length) {
      listBox.innerHTML = `<div class="dim" style="grid-column:1/-1;text-align:center;padding:22px;font-size:12.5px">没有匹配的地图词缀，可清空搜索词或切回「全部」。</div>`;
      return;
    }

    listBox.innerHTML = filtered.map((m) => {
      const isMod = Object.prototype.hasOwnProperty.call(ov, m.id);
      const curLvl = isMod ? ov[m.id] : m.default_level;
      return `
        <div class="pp-map-row ${isMod ? "is-modified" : ""}">
          <div class="pp-map-info">
            <div class="pp-map-row-top">
              ${isMod ? `<span class="pp-mod-dot" title="已按当前 BD 定制"></span>` : ""}
              <span class="pp-mod-name">${esc(m.name)}</span>
            </div>
            <div class="pp-mod-desc">${esc(m.desc || "")}</div>
          </div>
          <div class="pp-lvl-seg" role="group" aria-label="${esc(m.name)} 危安等级">
            <button type="button" class="pp-lvl-btn ${curLvl === "lethal" ? "active-lethal" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','lethal')">致命</button>
            <button type="button" class="pp-lvl-btn ${curLvl === "caution" ? "active-caution" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','caution')">注意</button>
            <button type="button" class="pp-lvl-btn ${curLvl === "safe" ? "active-safe" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','safe')">安全</button>
            <button type="button" class="pp-lvl-btn ${curLvl === "none" ? "active-none" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','none')">忽略</button>
          </div>
        </div>`;
    }).join("");
  }

  function setCustomGearCat(catName) {
    PP_CUSTOM.gearCat = catName;
    renderCustomGearList();
  }

  function _findGearRule(gid) {
    return (PP_CUSTOM.rules.gear_highlights || []).find((x) => x.id === gid) || null;
  }

  function toggleCustomGearAffix(gid, checked) {
    const g = (PP_CUSTOM.catalog?.gear_affixes || []).find((x) => x.id === gid);
    if (!g) return;
    const list = PP_CUSTOM.rules.gear_highlights || [];
    if (checked) {
      if (!list.some((x) => x.id === gid)) {
        list.push({
          id: gid,
          color: g.default_color || "gold",
          min_val: g.supports_threshold ? Number(g.hint_min || 0) : 0,
          tag: `★${g.short}`,
        });
      }
    } else {
      PP_CUSTOM.rules.gear_highlights = list.filter((x) => x.id !== gid);
    }
    PP_CUSTOM.rules.build_preset = "custom";
    renderCustomGearList();
    _scheduleSaveCustomRules();
  }

  function updateCustomGearField(gid, field, val) {
    const item = _findGearRule(gid);
    if (!item) return;
    if (field === "color") {
      item.color = String(val || "gold");
      renderCustomGearList();
    } else if (field === "min_val") {
      const num = Number(val);
      item.min_val = Number.isFinite(num) && num > 0 ? num : 0;
    } else if (field === "tag") {
      item.tag = String(val || "").slice(0, 14);
    }
    PP_CUSTOM.rules.build_preset = "custom";
    _scheduleSaveCustomRules();
  }

  function renderCustomGearList() {
    const cat = PP_CUSTOM.catalog;
    const chipsBox = document.getElementById("pp-gear-cats");
    const listBox = document.getElementById("pp-gear-list");
    if (!cat || !listBox) return;

    const allGear = cat.gear_affixes || [];
    const colors = cat.colors || [];
    const cats = ["全部", ...new Set(allGear.map((g) => g.cat)), "仅看已选"];
    if (chipsBox) {
      chipsBox.innerHTML = cats.map((c) => `
        <button type="button" class="pp-cat-chip ${PP_CUSTOM.gearCat === c ? "active" : ""}" onclick="PoE2OverlayUI.setCustomGearCat('${esc(c)}')">${esc(c)}</button>
      `).join("");
    }

    const q = (document.getElementById("pp-gear-search")?.value || "").trim().toLowerCase();
    const selMap = Object.fromEntries((PP_CUSTOM.rules.gear_highlights || []).map((x) => [x.id, x]));
    const filtered = allGear.filter((g) => {
      const isSel = Boolean(selMap[g.id]);
      if (PP_CUSTOM.gearCat === "仅看已选" && !isSel) return false;
      if (PP_CUSTOM.gearCat !== "全部" && PP_CUSTOM.gearCat !== "仅看已选" && g.cat !== PP_CUSTOM.gearCat) return false;
      if (q && !(g.name.toLowerCase().includes(q) || g.short.toLowerCase().includes(q) || (g.desc || "").toLowerCase().includes(q) || g.cat.toLowerCase().includes(q))) return false;
      return true;
    });

    if (!filtered.length) {
      listBox.innerHTML = `<div class="dim" style="grid-column:1/-1;text-align:center;padding:18px;font-size:12px">没有匹配的装备词缀，若为冷门词缀可切到右侧「自由关键词」直接输入词缀文字高亮！</div>`;
      return;
    }

    listBox.innerHTML = filtered.map((g) => {
      const sel = selMap[g.id];
      const hex = sel ? (PP_COLOR_HEX[sel.color] || "#FFC800") : "";
      const dotsHtml = sel ? colors.map((c) => `
        <button type="button" class="pp-cdot ${sel.color === c.id ? "active" : ""}" style="background:${c.hex}" title="${esc(c.name)} (${esc(c.hint)})" aria-label="选择${esc(c.name)}" onclick="PoE2OverlayUI.updateCustomGearField('${esc(g.id)}','color','${esc(c.id)}')"></button>
      `).join("") : "";

      return `
        <div class="pp-gear-row ${sel ? "is-selected" : ""}">
          <label class="row" style="gap:7px;cursor:pointer;align-items:flex-start">
            <input type="checkbox" ${sel ? "checked" : ""} style="width:14px;height:14px;margin-top:2px;accent-color:#D8A85A;flex-shrink:0" onchange="PoE2OverlayUI.toggleCustomGearAffix('${esc(g.id)}', this.checked)" />
            <div style="min-width:0;flex:1">
              <div class="row-between" style="gap:6px">
                <span class="pp-mod-name" style="${sel ? `color:${hex}` : ""}">${esc(g.name)}</span>
                <span class="dim" style="font-size:10px;flex-shrink:0">${esc(g.cat)}</span>
              </div>
              <div class="pp-mod-desc">${esc(g.desc || "")}</div>
            </div>
          </label>
          ${sel ? `
            <div class="pp-gear-controls">
              <div class="pp-color-dots">${dotsHtml}</div>
              <div class="pp-gear-inputs">
                ${g.supports_threshold ? `<span title="填 0 或留空则全档位高亮">≥</span><input type="number" class="pp-mini-num mono" min="0" step="1" value="${esc(sel.min_val || 0)}" placeholder="${esc(g.hint_min || "0")}" aria-label="${esc(g.name)}最低数值" onchange="PoE2OverlayUI.updateCustomGearField('${esc(g.id)}','min_val',this.value)" />` : `<span class="dim" style="font-size:10.5px">全档高亮</span>`}
                <input type="text" class="pp-mini-tag" maxlength="14" value="${esc(sel.tag || `★${g.short}`)}" placeholder="短签" aria-label="${esc(g.name)}自定义标签" onchange="PoE2OverlayUI.updateCustomGearField('${esc(g.id)}','tag',this.value)" />
              </div>
            </div>` : ""}
        </div>`;
    }).join("");
  }

  function setCustomExpOverride(eid, lvl) {
    const item = (PP_CUSTOM.catalog?.expedition_mods || []).find((e) => e.id === eid);
    if (!item) return;
    if (lvl === item.default_level) {
      delete PP_CUSTOM.rules.expedition_overrides[eid];
    } else {
      PP_CUSTOM.rules.expedition_overrides[eid] = lvl;
    }
    PP_CUSTOM.rules.build_preset = "custom";
    renderCustomExpAndKeywords();
    _scheduleSaveCustomRules();
  }

  function addCustomKeywordRule() {
    const kwInp = document.getElementById("pp-kw-input");
    const scSel = document.getElementById("pp-kw-scope");
    const clSel = document.getElementById("pp-kw-color");
    const tgInp = document.getElementById("pp-kw-tag");
    const kw = String(kwInp?.value || "").trim();
    if (kw.length < 2) {
      toast("关键词至少输入 2 个字符（如：箭袋、感电强度、偷取）");
      kwInp?.focus();
      return;
    }
    const scope = scSel?.value === "map" ? "map" : "gear";
    const color = clSel?.value || (scope === "map" ? "red" : "gold");
    let tag = String(tgInp?.value || "").trim().slice(0, 14);
    if (!tag) tag = (scope === "map" && color === "red") ? "自定高危" : "自定高亮";

    const list = PP_CUSTOM.rules.custom_keywords || [];
    if (list.some((x) => x.keyword.toLowerCase() === kw.toLowerCase() && x.scope === scope)) {
      toast(`已存在相同关键词规则「${kw}」`);
      return;
    }
    list.push({ keyword: kw, scope, color, tag });
    PP_CUSTOM.rules.custom_keywords = list;
    PP_CUSTOM.rules.build_preset = "custom";
    if (kwInp) kwInp.value = "";
    if (tgInp) tgInp.value = "";
    renderCustomExpAndKeywords();
    _scheduleSaveCustomRules();
    toast(`已添加自由关键词规则「${kw}」，写入补丁后生效！`);
  }

  function removeCustomKeywordRule(idx) {
    PP_CUSTOM.rules.custom_keywords = (PP_CUSTOM.rules.custom_keywords || []).filter((_, i) => i !== idx);
    PP_CUSTOM.rules.build_preset = "custom";
    renderCustomExpAndKeywords();
    _scheduleSaveCustomRules();
  }

  function renderCustomExpAndKeywords() {
    const cat = PP_CUSTOM.catalog;
    const expBox = document.getElementById("pp-exp-list");
    const kwBox = document.getElementById("pp-kw-list");
    if (expBox && cat?.expedition_mods) {
      const ov = PP_CUSTOM.rules.expedition_overrides || {};
      expBox.innerHTML = cat.expedition_mods.map((e) => {
        const isMod = Object.prototype.hasOwnProperty.call(ov, e.id);
        const curLvl = isMod ? ov[e.id] : e.default_level;
        return `
          <div class="pp-map-row ${isMod ? "is-modified" : ""}">
            <div class="pp-map-info">
              <div class="pp-map-row-top">
                ${isMod ? `<span class="pp-mod-dot" title="已定制"></span>` : ""}
                <span class="pp-mod-name">${esc(e.name)}</span>
              </div>
              <div class="pp-mod-desc">${isMod ? "已按当前 BD 定制" : "默认免疫预警"}</div>
            </div>
            <div class="pp-lvl-seg is-exp" role="group" aria-label="${esc(e.name)} 免疫级别">
              <button type="button" class="pp-lvl-btn ${curLvl === "lethal" ? "active-lethal" : ""}" onclick="PoE2OverlayUI.setCustomExpOverride('${esc(e.id)}','lethal')">必避</button>
              <button type="button" class="pp-lvl-btn ${curLvl === "safe" ? "active-safe" : ""}" onclick="PoE2OverlayUI.setCustomExpOverride('${esc(e.id)}','safe')">无视</button>
              <button type="button" class="pp-lvl-btn ${curLvl === "none" ? "active-none" : ""}" onclick="PoE2OverlayUI.setCustomExpOverride('${esc(e.id)}','none')">忽略</button>
            </div>
          </div>`;
      }).join("");
    }

    if (kwBox) {
      const kws = PP_CUSTOM.rules.custom_keywords || [];
      kwBox.innerHTML = kws.length
        ? kws.map((k, idx) => {
            const hex = PP_COLOR_HEX[k.color] || "#FFC800";
            return `
              <div class="pp-kw-item">
                <div class="row" style="gap:7px;flex-wrap:wrap">
                  <span style="width:10px;height:10px;border-radius:50%;background:${hex};display:inline-block"></span>
                  <span class="pill ${k.scope === "map" ? "pill-crimson" : "pill-cyan"}" style="font-size:10px">${k.scope === "map" ? "地图词缀" : "装备词缀"}</span>
                  <strong style="color:${hex}">${esc(k.keyword)}</strong>
                  <span class="dim" style="font-size:11px">→ [${esc(k.tag)}]（${esc(PP_COLOR_NAME[k.color] || k.color)}）</span>
                </div>
                <button type="button" class="btn btn-ghost btn-sm" style="padding:1px 7px;font-size:11px" onclick="PoE2OverlayUI.removeCustomKeywordRule(${idx})">删除</button>
              </div>`;
          }).join("")
        : `<div class="dim" style="font-size:11.5px;padding:6px 2px">暂无自由关键词规则。想高亮任何冷门或专属暗金词缀时，在上方直接输入关键词即可！</div>`;
    }
  }

  function renderPatchCustomizer() {
    if (!PP_CUSTOM.catalog) return;
    _initCustomTabKeyboard();
    renderCustomBdPresetsBar();
    renderCustomSummaryAndBadges();
    renderCustomLivePreview();
    renderCustomMapList();
    renderCustomGearList();
    renderCustomExpAndKeywords();
  }

  async function exportPatchCustomRules() {
    const code = JSON.stringify(PP_CUSTOM.rules);
    await copyRaw(code, "自定义补丁方案码（可直接发群分享）");
  }

  async function importPatchCustomRules() {
    const raw = window.prompt("粘贴群友分享的「流放实验室自定义补丁方案码 (JSON)」：", "");
    if (!raw || !raw.trim()) return;
    try {
      const parsed = JSON.parse(raw.trim());
      const res = await apiCall("save_price_patch_custom_rules", parsed);
      if (res?.ok && res.custom_rules) {
        PP_CUSTOM.rules = _cloneCustomRules(res.custom_rules);
        renderPatchCustomizer();
        updatePatchDirtyState();
        toast("导入自定义补丁方案成功！点击顶栏「写入补丁」即可生效。");
      } else {
        toast("导入失败：方案格式不正确");
      }
    } catch {
      toast("导入失败：请确保粘贴的是完整的 JSON 方案码");
    }
  }

  function resetPatchCustomRules() {
    applyCustomBuildPreset("default");
  }

  function enableGlobalZhAndGoOverview() {
    if (_ppLastStatus?.is_cn_native_client) {
      toast("当前为腾讯国服原生简体中文客户端，无需开启国际服汉化");
      return;
    }
    const sw = document.getElementById("pp-inc-global-zh");
    if (sw) {
      sw.disabled = false;
      sw.checked = true;
    }
    onGlobalZhChanged();
    switchSubTab("patches", "price_patch");
    setTimeout(() => {
      document.getElementById("pp-global-zh-card")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }, 50);
    toast("已开启国际服完整汉化，核对模式与功能模块后点顶栏「写入补丁」即可融合写入");
  }

  async function applyPureGlobalZhNow(conflictMode = "") {
    const cmode = typeof conflictMode === "string" ? conflictMode : "";
    if (_ppLastStatus?.is_cn_native_client) {
      toast("当前为腾讯国服原生简体中文客户端，无需安装国际服汉化");
      return;
    }
    const logEl = document.getElementById("patch-zh-log");
    const pureBtn = document.getElementById("btn-zh-pure-apply");
    const goBtn = document.getElementById("btn-zh-go-overview");
    _setPatchCommandButtonsBusy(true, "apply");
    if (pureBtn) pureBtn.disabled = true;
    if (goBtn) goBtn.disabled = true;
    _startPricePatchProgress("步骤 1/4 · 正在安装纯净国际服汉化", "正在查验第三方补丁并准备全 237 数据表、849 词缀库、零方框字体与过场字幕…");
    if (logEl) logEl.textContent = "正在写入纯净国际服完整汉化（不含功能补丁），请留意顶栏下方实时进度条…";
    try {
      if (_ppSaveOptsTimer) {
        clearTimeout(_ppSaveOptsTimer);
        _ppSaveOptsTimer = null;
      }
      const curOpts = _readPricePatchFormOpts();
      curOpts.include_global_zh = true;
      if (hasBridge()) {
        await apiCall("save_price_patch_options", curOpts);
      }
      const gdir = (document.getElementById("patch-game-dir")?.value || "").trim();
      const res = await apiCall("run_client_zh_patch", "apply_pure_zh", gdir, cmode);
      _stopPricePatchTimer();
      if (res?.code === "third_party_conflict") {
        _setPricePatchProgressUi(100, "检测到其他补丁 · 等待您选择更新或覆盖", res.conflict_info?.summary || "请选择「兼容更新」或「彻底覆盖」", "conflict");
        openPatchConflictModal(res.conflict_info || {}, { kind: "pure_zh", opts: curOpts, gdir });
        return;
      }
      if (res?.ok) {
        _setPricePatchProgressUi(100, "纯净汉化写入完成 · SHA-256 校验通过", res.message || "进游戏 Options → UI → Language 选择中文即可生效！", "done");
        renderPricePatchUI(res);
        toast(res.message || "国际服纯净完整汉化写入成功！");
      } else if (!hasBridge()) {
        _setPricePatchProgressUi(100, "预览模式 · 纯净汉化演示完成", "已模拟写入 237 表 + 849 词缀 + 筑紫明朝体 + 7 份过场字幕。", "done");
        const sw = document.getElementById("pp-inc-global-zh");
        if (sw) sw.checked = true;
        renderPricePatchUI(Object.assign({}, _ppLastStatus || {}, {
          ok: true,
          state: "patched",
          patched: true,
          is_patched: true,
          is_price_patched: false,
          is_zh_patched: true,
          zh_mode: curOpts.global_zh_mode,
          zh_font: curOpts.global_zh_font,
          zh_patched_count: 1093,
          is_cn_native_client: false,
          has_legacy_zhtw_backup: false,
        }));
        toast("预览模式：纯净完整汉化演示完成");
      } else {
        _setPricePatchProgressUi(100, "纯净汉化未完成", res?.error || "写入失败", "error");
        if (res) renderPricePatchUI(res);
        toast(res?.error || "纯净汉化写入失败");
      }
    } catch (err) {
      const msg = String(err?.message || err || "写入纯净汉化时发生异常");
      _setPricePatchProgressUi(100, "纯净汉化未完成", msg, "error");
      if (logEl) logEl.textContent = `写入异常：${msg}`;
      toast(msg);
    } finally {
      _stopPricePatchTimer();
      _setPatchCommandButtonsBusy(false);
      syncGlobalZhUiState();
    }
  }

  async function runClientZh(action) {
    if (action === "apply_pure_zh") {
      return applyPureGlobalZhNow();
    }
    const logEl = document.getElementById("patch-zh-log");
    const gdir = (document.getElementById("patch-game-dir")?.value || "").trim();
    if (logEl) {
      logEl.textContent = action === "status"
        ? "正在只读体检旧版汉化备份与 Bundles2 资源完整性，请稍候…"
        : "正在清理并无损还原旧版第三方汉化备份 (.poe2-zhtw-backups)，请勿关闭程序…";
    }
    const res = await apiCall("run_client_zh_patch", action, gdir);
    if (!res) { toast("请在桌面版 EXE 中运行客户端汉化"); return; }
    if (logEl) logEl.textContent = res.output || res.error || "已完成";
    toast(res.ok ? (action === "restore" ? "已无损清理旧版第三方汉化备份！" : "只读体检完成") : (res.error || "执行未完成"));
    refreshPatches();
    checkPricePatchStatus();
  }

  async function installFilterNow() {
    const btn = document.getElementById("btn-pf-install");
    if (btn) { btn.disabled = true; btn.textContent = "同步市价生成中…"; }
    try {
      const opts = {
        strictness: Number(document.getElementById("pf-strict")?.value ?? 2),
        server_lang: document.getElementById("pf-lang")?.value || "global_en",
        theme: document.getElementById("pf-theme")?.value || "sanctum_gold",
        build_archetype: document.getElementById("pf-arch")?.value || "ranger_bow",
        use_live_market: true,
        enable_price_voice: Boolean(document.getElementById("pf-voice")?.checked),
      };
      const res = await apiCall("install_loot_filter", opts);
      if (res && res.ok) {
        renderInstalledFiltersList(res.filters || []);
        toast(res.message || "过滤器已直装到游戏目录！");
      } else {
        toast(res?.error || "安装过滤器失败");
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "一键生成并直装进游戏"; }
    }
  }

  async function deleteFilterNow(filename) {
    const res = await apiCall("delete_installed_filter", filename);
    if (res && res.ok) {
      renderInstalledFiltersList(res.filters || []);
      toast(res.message || "已删除过滤器");
    } else if (res?.error) {
      toast(res.error);
    }
  }

  async function applyIniPatchNow() {
    const btn = document.getElementById("btn-pi-apply");
    if (btn) { btn.disabled = true; btn.textContent = "备份并合并中…"; }
    try {
      const opts = {
        preset: document.getElementById("pi-preset")?.value || "fps_turbo",
        renderer_type: document.getElementById("pi-renderer")?.value || "DirectX12",
        enable_subtitles: Boolean(document.getElementById("pi-subtitles")?.checked),
        disable_reverb: Boolean(document.getElementById("pi-reverb")?.checked),
        replay_intro: Boolean(document.getElementById("pi-intro")?.checked),
      };
      const res = await apiCall("apply_ini_patch", opts);
      if (res && res.ok) {
        renderIniStatus(res.ini || {});
        toast(res.message || "稳帧配置已安全写入！");
      } else {
        toast(res?.error || "写入配置失败");
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "安全合并写入（保留键位）"; }
    }
  }

  async function restoreIniNow() {
    const res = await apiCall("restore_ini_backup");
    if (res && res.ok) {
      renderIniStatus(res.ini || {});
      toast(res.message || "已还原配置文件备份");
    } else {
      toast(res?.error || "还原失败");
    }
  }

  async function exportUserscript() {
    const btn = document.getElementById("btn-us-export");
    const st = document.getElementById("patch-us-status");
    const mode = document.getElementById("patch-us-mode")?.value || "bilingual";
    if (btn) { btn.disabled = true; btn.textContent = "拉取词库中…"; }
    try {
      const res = await apiCall("export_trade_userscript", mode);
      if (res && res.ok) {
        if (st) st.textContent = `已保存至：${res.path} (${res.size_kb} KB)`;
        toast(res.message || "已导出最新油猴脚本！");
      } else {
        if (st) st.textContent = res?.error || "导出失败";
        toast(res?.error || "导出失败");
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "一键导出脚本"; }
    }
  }

  async function openPatchFolder(kind) {
    const res = await apiCall("open_patch_folder", kind || "documents");
    if (res && !res.ok && res.error) toast(res.error);
  }

  /* ==================== Live Client.txt Map HUD ==================== */
  function renderMaps(snap) {
    if (!snap) return;
    STATE.maps = snap;
    const pill = document.getElementById("map-watch-pill");
    const zoneEl = document.getElementById("map-zone-name");
    const pathEl = document.getElementById("map-path-disp");
    const swEl = document.getElementById("map-stopwatch");

    if (pill) {
      pill.textContent = snap.watching ? "实时监听中" : (snap.demo ? "演示模式" : "等待配置日志");
      pill.className = "pill " + (snap.watching ? "pill-emerald" : "pill-cyan");
    }
    if (zoneEl) zoneEl.textContent = snap.active_run ? `正在刷图：${snap.active_run.zone}` : (snap.current_zone || "等待进入区域");
    if (pathEl) pathEl.textContent = `日志路径：${snap.path || "未定位（点击自动识别或手动选择 Client.txt）"}`;
    if (swEl) swEl.textContent = snap.active_run ? fmtDur(snap.active_run.elapsed_sec) : "00:00";

    const elRuns = document.getElementById("kpi-runs");
    const elAvg = document.getElementById("kpi-avg");
    const elMph = document.getElementById("kpi-mph");
    const elHide = document.getElementById("kpi-hide");
    if (elRuns) elRuns.textContent = String(snap.run_count || 0);
    if (elAvg) elAvg.textContent = fmtDur(snap.avg_sec || 0);
    if (elMph) elMph.textContent = `${Number(snap.maps_per_hour || 0).toFixed(1)} 张/时`;
    if (elHide) elHide.textContent = `${snap.hideout_pct || 0}% / ${snap.total_deaths || 0}死`;

    const runs = snap.recent_runs || [];
    const barsEl = document.getElementById("map-pace-bars");
    if (barsEl) {
      if (!runs.length) {
        barsEl.innerHTML = `<div class="dim" style="font-size:12px">尚无完整异界刷图记录，点击上方「载入演示日志预览」可先体验。</div>`;
      } else {
        const subset = runs.slice(0, 20).reverse();
        const maxSec = Math.max(60, ...subset.map((r) => r.duration_sec || 60));
        const avg = snap.avg_sec || 180;
        barsEl.innerHTML = subset.map((r) => {
          const h = Math.max(12, Math.round(((r.duration_sec || 30) / maxSec) * 64));
          const cls = r.deaths > 0 ? "death" : (r.duration_sec > avg ? "slow" : "");
          return `<div class="pace-bar ${cls}" style="height:${h}px" title="${esc(r.zone)} · ${fmtDur(r.duration_sec)}"></div>`;
        }).join("");
      }
    }

    const ctxEl = document.getElementById("map-auto-ctx-text");
    if (ctxEl) {
      const ctx = snap.pending_map_context || {};
      const ws = ctx.waystone;
      const tabs = ctx.tablets || [];
      if (ws || tabs.length) {
        const parts = [];
        if (ws) parts.push(`待刷：${ws.title_cn} (${(ws.highlight_tags || []).join(" · ")})`);
        if (tabs.length) parts.push(`碑牌：${tabs.map((t) => t.title_cn).join(" + ")}`);
        if (ctx.total_auto_cost_ex > 0) parts.push(`自动单图成本 ≈ ${ctx.total_auto_cost_ex}E`);
        if ((ctx.hazards || []).length) parts.push(`⚠ 高危：${ctx.hazards.join("、")}`);
        ctxEl.textContent = parts.join(" | ");
        ctxEl.style.color = (ctx.hazards || []).length ? "var(--crimson-bright)" : "var(--gold-bright)";
      } else {
        ctxEl.textContent = "进图前悬停引路石/碑牌按 Ctrl+C 自动挂钩词缀与单图成本（不按也会按 Lv.79/T15 自动估价，全程 0 手写）";
        ctxEl.style.color = "var(--text-muted)";
      }
    }

    const tbody = document.getElementById("map-runs-tbody");
    if (tbody) {
      tbody.innerHTML = runs.length
        ? runs.map((r) => {
            const modsTxt = r.mods_summary || (r.tier ? `T${r.tier} 异界图` : "—");
            const costTxt = Number(r.auto_cost_ex || 0) > 0 ? `成本≈${r.auto_cost_ex}E` : "";
            const valTxt = Number(r.auto_est_value_ex || 0) > 0 ? `估产≈${r.auto_est_value_ex}E` : "";
            const hazHtml = (r.hazards && r.hazards.length) ? ` <span class="pill pill-crimson" style="font-size:10.5px;padding:0 5px">⚠ ${esc(r.hazards[0])}</span>` : "";
            return `
            <tr>
              <td class="mono dim">${esc(r.start_time)}</td>
              <td><strong>${esc(r.zone)}</strong>${hazHtml}</td>
              <td style="font-size:11.5px;color:var(--text-muted)">
                <div>${esc(modsTxt)}</div>
                ${(costTxt || valTxt) ? `<div class="mono" style="color:var(--gold-bright);font-size:11px">${esc([costTxt, valTxt].filter(Boolean).join(" · "))}</div>` : ""}
              </td>
              <td class="mono" style="color:var(--cyan-bright)">${fmtDur(r.duration_sec)}</td>
              <td class="mono" style="color:${r.deaths > 0 ? "var(--crimson-bright)" : "var(--emerald)"}">${r.deaths > 0 ? `${r.deaths} 死` : "无伤"}</td>
            </tr>`;
          }).join("")
        : `<tr><td colspan="5" class="dim" style="text-align:center;padding:12px">等待刷图流水…</td></tr>`;
    }

    const wCnt = document.getElementById("map-whisper-cnt");
    const wList = document.getElementById("map-whispers-list");
    const whispers = snap.recent_whispers || [];
    if (wCnt) wCnt.textContent = `${snap.trade_whisper_count || 0} 笔交易`;
    if (wList) {
      wList.innerHTML = whispers.length
        ? whispers.map((w) => `
            <div style="padding:8px 10px;border-radius:8px;background:var(--bg-obsidian);border:1px solid ${w.is_trade ? "var(--border-gold)" : "var(--border-subtle)"}">
              <div class="row-between" style="margin-bottom:3px">
                <strong style="color:${w.is_trade ? "var(--gold-bright)" : "var(--text-main)"};font-size:12px">@${esc(w.sender)}</strong>
                <div class="row" style="gap:4px">
                  <span class="dim mono" style="font-size:11px">${esc(w.time)}</span>
                  ${w.is_trade ? `
                    <button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.doTradeAction('invite','${esc(w.sender)}')">组队</button>
                    <button type="button" class="btn btn-cyan btn-sm" onclick="PoE2OverlayUI.doTradeAction('trade','${esc(w.sender)}')">交易</button>
                    <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.doTradeAction('thanks','${esc(w.sender)}')">感谢</button>
                    <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.doTradeAction('kick','${esc(w.sender)}')">退队</button>` : ""}
                  <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.copyRaw('@${esc(w.sender)} ')">复制</button>
                </div>
              </div>
              <div class="muted selectable" style="font-size:12px;line-height:1.45">${esc(w.message)}</div>
            </div>`).join("")
        : `<div class="dim" style="font-size:12px;padding:10px;text-align:center">暂无交易密语记录</div>`;
    }
  }

  async function refreshMaps() {
    const snap = await apiCall("get_map_snapshot");
    if (snap) renderMaps(snap);
  }

  async function autoDetectLog() {
    const res = await apiCall("auto_detect_client_txt");
    if (res?.ok) {
      renderMaps(res.snapshot);
      toast(`已定位日志：${res.found[0]}`);
    } else {
      toast(res?.error || "未自动检测到游戏日志，请手动选择 Client.txt");
    }
  }

  async function browseLog() {
    const res = await apiCall("browse_client_txt");
    if (res?.ok) {
      renderMaps(res.snapshot);
      toast("已绑定 Client.txt 并启动实时监听");
    }
  }

  async function loadDemoLog() {
    const snap = await apiCall("load_demo_map_log");
    if (snap) {
      renderMaps(snap);
      const firstTrade = (snap.recent_whispers || []).find((x) => x.is_trade);
      if (firstTrade) showTradeWhisperBar(firstTrade);
      toast("已载入演示刷图日志与交易密语快捷条");
      return;
    }
    renderMaps({
      watching: false, demo: true, path: "演示日志 (1.0 国际服 + 国服混合样本)",
      current_zone: "石灰岩藏身处", run_count: 4, avg_sec: 186, maps_per_hour: 16.4,
      hideout_pct: 14, total_deaths: 0, trade_whisper_count: 2,
      recent_runs: [
        { start_time: "19:22:02", zone: "泥沼 (T15·Lv.79)", mods_summary: "T15 · 引路石掉率 +85% · 稀有度 +68%", auto_cost_ex: 6, auto_est_value_ex: 28, duration_sec: 196, portals: 1, deaths: 0 },
        { start_time: "19:18:10", zone: "绝望荒原 (T15·Lv.79)", mods_summary: "T15 · 怪群 +24% · 裂隙石板", auto_cost_ex: 12, auto_est_value_ex: 38, duration_sec: 175, portals: 1, deaths: 0 },
        { start_time: "19:14:55", zone: "热带草原 (T15·Lv.79)", mods_summary: "T15 · 稀有度 +82%", auto_cost_ex: 6, auto_est_value_ex: 28, duration_sec: 169, portals: 1, deaths: 0 },
        { start_time: "19:10:42", zone: "繁花原野 (T15·Lv.79)", mods_summary: "T15 · 自动识别", auto_cost_ex: 6, auto_est_value_ex: 28, duration_sec: 193, portals: 1, deaths: 0 },
      ],
      recent_whispers: [
        { time: "19:21:05", sender: "瓦尔商贩", message: "你好，我想购买你在瓦尔克拉斯征服者中标价 1 神圣石的 远古颚骨", is_trade: true },
        { time: "19:14:20", sender: "ExileTrader99", message: "Hi, I would like to buy your Omen of Whittling listed for 4 divine", is_trade: true },
      ],
    });
  }

  /* ==================== Safe Macros, Converter & Regex ==================== */
  async function runChatCmd(cmd) {
    const res = await apiCall("send_chat_command", cmd);
    toast(res?.message || `已准备官方安全指令：${cmd}`);
  }

  function updateConverter() {
    const out = document.getElementById("conv-result");
    if (!out) return;
    const amt = Math.max(0, Number(document.getElementById("conv-amt")?.value || 0));
    const unit = document.getElementById("conv-unit")?.value || "divine";
    const { d2e, d2c } = _getLivePatchRates();

    let div = amt;
    if (unit === "chaos") div = amt / d2c;
    else if (unit === "exalted") div = amt / d2e;

    out.innerHTML =
      `<strong style="color:var(--gold-bright)">${div.toFixed(div >= 1 ? 2 : 3)} 神圣(D)</strong>` +
      ` &nbsp;≈&nbsp; <strong style="color:var(--cyan-bright)">${(div * d2c).toFixed(1)} 混沌(C)</strong>` +
      ` &nbsp;≈&nbsp; <strong>${(div * d2e).toFixed(1)} 崇高(E)</strong>`;
  }

  const WAYSTONE_REGEX_STORAGE_KEY = "poe2lab_waystone_regex_v1";
  const MAX_WAYSTONE_REGEX_PRESETS = 16;
  const REGEX_OPT_BY_ID = Object.fromEntries(REGEX_PRESETS.map((p) => [p.id, p]));
  let _regexPersistTimer = null;

  function _computeWaystoneRegexFromSelection(lang, selectedSet, quickPreset) {
    const useLang = lang === "en" ? "en" : "cn";
    if (quickPreset && WAYSTONE_REGEX_QUICK_PRESETS[quickPreset]) {
      const qp = WAYSTONE_REGEX_QUICK_PRESETS[quickPreset];
      return useLang === "en" ? qp.en : qp.cn;
    }
    const avoids = [];
    const wants = [];
    REGEX_PRESETS.forEach((p) => {
      if (!selectedSet.has(p.id)) return;
      const tok = useLang === "en" ? p.en : p.cn;
      if (p.kind === "avoid") avoids.push(tok);
      else wants.push(tok);
    });
    const parts = [];
    if (avoids.length) parts.push(`"!${avoids.join("|")}"`);
    if (wants.length) parts.push(`"${wants.join("|")}"`);
    return parts.join(" ");
  }

  function _normalizeWaystoneRegexPayload(raw) {
    if (!raw || typeof raw !== "object") return null;
    const lang = raw.lang === "en" ? "en" : (raw.lang === "cn" ? "cn" : "");
    const avoid = Array.isArray(raw.avoid)
      ? [...new Set(raw.avoid.filter((id) => REGEX_OPT_BY_ID[id]?.kind === "avoid"))]
      : [];
    const want = Array.isArray(raw.want)
      ? [...new Set(raw.want.filter((id) => REGEX_OPT_BY_ID[id]?.kind === "want"))]
      : [];
    const quickPreset = typeof raw.quick_preset === "string" && raw.quick_preset in WAYSTONE_REGEX_QUICK_PRESETS
      ? raw.quick_preset
      : "";
    const customText = typeof raw.custom_text === "string" ? raw.custom_text : "";
    const rawPresets = Array.isArray(raw.presets) ? raw.presets : [];
    const seenIds = new Set();
    const presets = [];
    for (let i = 0; i < rawPresets.length && presets.length < MAX_WAYSTONE_REGEX_PRESETS; i++) {
      const it = rawPresets[i];
      if (!it || typeof it !== "object") continue;
      const name = String(it.name || "").trim().slice(0, 24);
      if (!name) continue;
      let id = String(it.id || `rx_${i}_${Date.now().toString(36)}`).trim();
      if (!id || seenIds.has(id)) id = `rx_${i}_${Math.random().toString(36).slice(2, 7)}`;
      seenIds.add(id);
      const pLang = it.lang === "en" ? "en" : "cn";
      const pAvoid = Array.isArray(it.avoid)
        ? [...new Set(it.avoid.filter((x) => REGEX_OPT_BY_ID[x]?.kind === "avoid"))]
        : [];
      const pWant = Array.isArray(it.want)
        ? [...new Set(it.want.filter((x) => REGEX_OPT_BY_ID[x]?.kind === "want"))]
        : [];
      const pQuick = typeof it.quick_preset === "string" && it.quick_preset in WAYSTONE_REGEX_QUICK_PRESETS
        ? it.quick_preset
        : "";
      const pCustom = typeof it.custom_text === "string" ? it.custom_text : "";
      const pText = typeof it.text === "string" && it.text.trim()
        ? it.text
        : (pCustom || _computeWaystoneRegexFromSelection(pLang, new Set([...pAvoid, ...pWant]), pQuick || null));
      if (!pText.trim()) continue;
      presets.push({
        id,
        name,
        lang: pLang,
        avoid: pAvoid,
        want: pWant,
        quick_preset: pQuick,
        custom_text: pCustom,
        text: pText,
        updated_at: Number(it.updated_at) || 0,
      });
    }
    const rawActive = typeof raw.active_preset_id === "string" ? raw.active_preset_id : "";
    const activePresetId = presets.some((p) => p.id === rawActive) ? rawActive : "";
    const updatedAt = Number(raw.updated_at) || 0;
    return {
      lang,
      avoid,
      want,
      quick_preset: quickPreset,
      custom_text: customText,
      presets,
      active_preset_id: activePresetId,
      updated_at: updatedAt,
    };
  }

  function _isNonEmptyRegexPayload(p) {
    if (!p) return false;
    return Boolean(
      p.updated_at > 0
      || p.presets.length > 0
      || p.avoid.length > 0
      || p.want.length > 0
      || p.custom_text.length > 0
      || p.quick_preset
    );
  }

  function _buildWaystoneRegexPayload(ts) {
    const avoid = [];
    const want = [];
    REGEX_PRESETS.forEach((p) => {
      if (!STATE.regexSelected.has(p.id)) return;
      if (p.kind === "avoid") avoid.push(p.id);
      else want.push(p.id);
    });
    const updatedAt = Number(ts) || Date.now();
    return {
      lang: STATE.regexLang === "en" ? "en" : "cn",
      avoid,
      want,
      quick_preset: STATE.regexQuickPreset || "",
      custom_text: String(STATE.regexCustomText || ""),
      presets: (STATE.regexPresets || []).slice(0, MAX_WAYSTONE_REGEX_PRESETS).map((pr) => ({
        id: String(pr.id || ""),
        name: String(pr.name || "").slice(0, 24),
        lang: pr.lang === "en" ? "en" : "cn",
        avoid: Array.isArray(pr.avoid) ? pr.avoid.slice() : [],
        want: Array.isArray(pr.want) ? pr.want.slice() : [],
        quick_preset: pr.quick_preset || "",
        custom_text: String(pr.custom_text || ""),
        text: String(pr.text || ""),
        updated_at: Number(pr.updated_at) || updatedAt,
      })),
      active_preset_id: String(STATE.regexActivePresetId || ""),
      updated_at: updatedAt,
    };
  }

  function _writeWaystoneRegexToConfig(payload) {
    const prevStudio = (STATE.config && typeof STATE.config.filter_studio_state === "object" && STATE.config.filter_studio_state)
      ? STATE.config.filter_studio_state
      : {};
    const nextStudio = Object.assign({}, prevStudio, { waystone_regex: payload });
    STATE.config.filter_studio_state = nextStudio;
    if (hasBridge()) {
      apiCall("update_config", { filter_studio_state: nextStudio }).catch(() => {});
    }
  }

  function persistWaystoneRegex(immediate = false) {
    const now = Date.now();
    STATE.regexUpdatedAt = now;
    const payload = _buildWaystoneRegexPayload(now);
    try {
      localStorage.setItem(WAYSTONE_REGEX_STORAGE_KEY, JSON.stringify(payload));
    } catch (_) {}
    const prevStudio = (STATE.config && typeof STATE.config.filter_studio_state === "object" && STATE.config.filter_studio_state)
      ? STATE.config.filter_studio_state
      : {};
    STATE.config.filter_studio_state = Object.assign({}, prevStudio, { waystone_regex: payload });
    clearTimeout(_regexPersistTimer);
    if (immediate) {
      _writeWaystoneRegexToConfig(payload);
    } else {
      _regexPersistTimer = setTimeout(() => {
        _writeWaystoneRegexToConfig(payload);
      }, 360);
    }
  }

  function hydrateWaystoneRegexState(force = false) {
    let localRaw = null;
    try {
      const s = localStorage.getItem(WAYSTONE_REGEX_STORAGE_KEY);
      if (s) localRaw = JSON.parse(s);
    } catch (_) {}
    const cfgRaw = STATE.config?.filter_studio_state?.waystone_regex || null;
    const localNorm = _normalizeWaystoneRegexPayload(localRaw);
    const cfgNorm = _normalizeWaystoneRegexPayload(cfgRaw);
    const localOk = _isNonEmptyRegexPayload(localNorm);
    const cfgOk = _isNonEmptyRegexPayload(cfgNorm);

    let winner = null;
    let source = "";
    if (localOk && cfgOk) {
      if (localNorm.updated_at > cfgNorm.updated_at) {
        winner = localNorm;
        source = "local";
      } else if (cfgNorm.updated_at > localNorm.updated_at) {
        winner = cfgNorm;
        source = "config";
      } else if (localNorm.presets.length > cfgNorm.presets.length) {
        winner = localNorm;
        source = "local";
      } else {
        winner = cfgNorm;
        source = "config";
      }
    } else if (cfgOk) {
      winner = cfgNorm;
      source = "config";
    } else if (localOk) {
      winner = localNorm;
      source = "local";
    }

    if (!winner) {
      STATE.regexHydrated = true;
      return;
    }
    if (!force && STATE.regexHydrated && winner.updated_at > 0 && winner.updated_at <= STATE.regexUpdatedAt) {
      return;
    }

    STATE.regexLang = winner.lang || (STATE.config.realm === "cn" ? "cn" : "en");
    STATE.regexSelected = new Set([...winner.avoid, ...winner.want]);
    STATE.regexQuickPreset = winner.quick_preset || null;
    STATE.regexCustomText = winner.custom_text || "";
    STATE.regexPresets = winner.presets;
    STATE.regexActivePresetId = winner.active_preset_id || "";
    STATE.regexUpdatedAt = winner.updated_at || Date.now();
    STATE.regexHydrated = true;

    // Cross-sync newer store into the other store so localStorage & config.json stay aligned
    if (source === "local" && (!cfgOk || localNorm.updated_at > (cfgNorm?.updated_at || 0))) {
      _writeWaystoneRegexToConfig(winner);
    } else if (source === "config" && (!localOk || cfgNorm.updated_at > (localNorm?.updated_at || 0))) {
      try {
        localStorage.setItem(WAYSTONE_REGEX_STORAGE_KEY, JSON.stringify(winner));
      } catch (_) {}
    }
  }

  function _updateRegexLenLabel(regexStr) {
    const lenLbl = document.getElementById("regex-len-lbl");
    if (!lenLbl) return;
    const n = String(regexStr || "").length;
    lenLbl.textContent = `${n} / 250 字符`;
    lenLbl.style.color = n > 250 ? "var(--crimson-bright)" : "var(--emerald)";
  }

  function setRegexLang(lang) {
    STATE.regexLang = lang === "en" ? "en" : "cn";
    if (STATE.regexSelected.size > 0 || STATE.regexQuickPreset) {
      STATE.regexCustomText = "";
    }
    STATE.regexActivePresetId = "";
    renderRegexBuilder();
    persistWaystoneRegex(true);
  }

  function toggleRegexOpt(id) {
    STATE.regexQuickPreset = null;
    STATE.regexCustomText = "";
    STATE.regexActivePresetId = "";
    if (STATE.regexSelected.has(id)) STATE.regexSelected.delete(id);
    else STATE.regexSelected.add(id);
    renderRegexBuilder();
    persistWaystoneRegex(true);
  }

  function clearRegex() {
    STATE.regexQuickPreset = null;
    STATE.regexCustomText = "";
    STATE.regexActivePresetId = "";
    STATE.regexSelected.clear();
    renderRegexBuilder();
    persistWaystoneRegex(true);
  }

  async function applyWaystoneHighModRegex(presetKey) {
    const preset = WAYSTONE_REGEX_QUICK_PRESETS[presetKey] || WAYSTONE_REGEX_QUICK_PRESETS.high_mod_safe;
    STATE.regexQuickPreset = presetKey in WAYSTONE_REGEX_QUICK_PRESETS ? presetKey : "high_mod_safe";
    STATE.regexCustomText = "";
    STATE.regexActivePresetId = "";
    STATE.regexSelected = new Set(preset.selectedIds || []);
    renderRegexBuilder();
    persistWaystoneRegex(true);
    const val = document.getElementById("regex-output")?.value || "";
    if (val) {
      await copyRaw(val, preset.label);
    }
  }

  function onRegexOutputInput(val) {
    const raw = String(val ?? "");
    STATE.regexQuickPreset = null;
    STATE.regexActivePresetId = "";
    const generated = _computeWaystoneRegexFromSelection(STATE.regexLang, STATE.regexSelected, null);
    STATE.regexCustomText = raw === generated ? "" : raw;
    _updateRegexLenLabel(raw);
    const bQuickSafe = document.getElementById("btn-rx-ws-high-safe");
    const bQuickRaw = document.getElementById("btn-rx-ws-high-raw");
    if (bQuickSafe) bQuickSafe.className = "btn btn-sm";
    if (bQuickRaw) bQuickRaw.className = "btn btn-sm btn-ghost";
    document.querySelectorAll("#regex-saved-list .regex-save-item.is-active").forEach((el) => el.classList.remove("is-active"));
    persistWaystoneRegex(false);
  }

  function saveRegexPreset() {
    const out = document.getElementById("regex-output");
    const nameInp = document.getElementById("regex-preset-name");
    const currentText = String(out ? out.value : (STATE.regexCustomText || _computeWaystoneRegexFromSelection(STATE.regexLang, STATE.regexSelected, STATE.regexQuickPreset))).trim();
    if (!currentText) {
      toast("请先勾选词缀或输入自定义正则后再保存");
      return;
    }

    const avoid = [];
    const want = [];
    REGEX_PRESETS.forEach((p) => {
      if (!STATE.regexSelected.has(p.id)) return;
      if (p.kind === "avoid") avoid.push(p.id);
      else want.push(p.id);
    });

    let name = String(nameInp?.value || "").trim().slice(0, 24);
    if (!name) {
      const activeExist = (STATE.regexPresets || []).find((p) => p.id === STATE.regexActivePresetId);
      if (activeExist) {
        name = activeExist.name;
      } else {
        const prefix = avoid.length && want.length ? "避坑收益" : (avoid.length ? "避坑方案" : (want.length ? "高收益方案" : "正则方案"));
        let idx = (STATE.regexPresets || []).length + 1;
        while ((STATE.regexPresets || []).some((p) => p.name === `${prefix} ${idx}`)) idx += 1;
        name = `${prefix} ${idx}`;
      }
    }

    const generated = _computeWaystoneRegexFromSelection(STATE.regexLang, STATE.regexSelected, STATE.regexQuickPreset);
    const customText = currentText === generated ? "" : currentText;
    const now = Date.now();
    const list = Array.isArray(STATE.regexPresets) ? STATE.regexPresets : [];
    const existingIdx = list.findIndex((p) => p.name.toLowerCase() === name.toLowerCase());

    if (existingIdx >= 0) {
      const updated = {
        ...list[existingIdx],
        name,
        lang: STATE.regexLang === "en" ? "en" : "cn",
        avoid,
        want,
        quick_preset: STATE.regexQuickPreset || "",
        custom_text: customText,
        text: currentText,
        updated_at: now,
      };
      list[existingIdx] = updated;
      STATE.regexPresets = list;
      STATE.regexActivePresetId = updated.id;
      if (nameInp) nameInp.value = name;
      persistWaystoneRegex(true);
      renderRegexSavedList();
      toast(`已更新正则方案「${name}」`);
      return;
    }

    if (list.length >= MAX_WAYSTONE_REGEX_PRESETS) {
      toast(`最多保存 ${MAX_WAYSTONE_REGEX_PRESETS} 个方案，请先删除旧方案或用同名覆盖`);
      return;
    }

    const created = {
      id: `rx_${now.toString(36)}_${Math.random().toString(36).slice(2, 6)}`,
      name,
      lang: STATE.regexLang === "en" ? "en" : "cn",
      avoid,
      want,
      quick_preset: STATE.regexQuickPreset || "",
      custom_text: customText,
      text: currentText,
      updated_at: now,
    };
    STATE.regexPresets = [created, ...list];
    STATE.regexActivePresetId = created.id;
    if (nameInp) nameInp.value = name;
    persistWaystoneRegex(true);
    renderRegexSavedList();
    toast(`已保存正则方案「${name}」（重启不丢失）`);
  }

  function loadRegexPreset(id) {
    const preset = (STATE.regexPresets || []).find((p) => p.id === id);
    if (!preset) return;
    STATE.regexLang = preset.lang === "en" ? "en" : "cn";
    STATE.regexSelected = new Set([...(preset.avoid || []), ...(preset.want || [])].filter((k) => Boolean(REGEX_OPT_BY_ID[k])));
    STATE.regexQuickPreset = (preset.quick_preset && preset.quick_preset in WAYSTONE_REGEX_QUICK_PRESETS)
      ? preset.quick_preset
      : null;
    const generated = _computeWaystoneRegexFromSelection(STATE.regexLang, STATE.regexSelected, STATE.regexQuickPreset);
    const savedText = String(preset.text || preset.custom_text || "");
    STATE.regexCustomText = savedText && savedText !== generated ? savedText : "";
    STATE.regexActivePresetId = preset.id;
    const nameInp = document.getElementById("regex-preset-name");
    if (nameInp) nameInp.value = preset.name;
    renderRegexBuilder();
    persistWaystoneRegex(true);
    toast(`已载入方案「${preset.name}」`);
  }

  async function copyRegexPreset(id) {
    const preset = (STATE.regexPresets || []).find((p) => p.id === id);
    if (!preset) return;
    const txt = String(preset.text || preset.custom_text || "").trim();
    if (!txt) {
      toast("该方案正则为空");
      return;
    }
    await copyRaw(txt, `正则方案：${preset.name}`);
  }

  function deleteRegexPreset(id) {
    const list = Array.isArray(STATE.regexPresets) ? STATE.regexPresets : [];
    const target = list.find((p) => p.id === id);
    if (!target) return;
    STATE.regexPresets = list.filter((p) => p.id !== id);
    if (STATE.regexActivePresetId === id) {
      STATE.regexActivePresetId = "";
    }
    persistWaystoneRegex(true);
    renderRegexSavedList();
    toast(`已删除方案「${target.name}」`);
  }

  function renderRegexSavedList() {
    const listEl = document.getElementById("regex-saved-list");
    const cntEl = document.getElementById("regex-saved-count");
    const list = Array.isArray(STATE.regexPresets) ? STATE.regexPresets : [];
    if (cntEl) {
      cntEl.textContent = `已保存方案 (${list.length}/${MAX_WAYSTONE_REGEX_PRESETS})`;
    }
    if (!listEl) return;
    if (!list.length) {
      listEl.innerHTML = `<div class="regex-save-empty">勾选词缀或微调后点「保存正则」，重启软件也不会丢失</div>`;
      return;
    }
    listEl.innerHTML = list.map((pr) => {
      const isActive = pr.id === STATE.regexActivePresetId;
      const charLen = String(pr.text || "").length;
      const isEn = pr.lang === "en";
      return `
        <div class="regex-save-item ${isActive ? "is-active" : ""}" data-preset-id="${esc(pr.id)}">
          <button type="button" class="regex-save-load" onclick="PoE2OverlayUI.loadRegexPreset('${esc(pr.id)}')" title="${esc(pr.text)}">
            <span class="regex-save-name">${esc(pr.name)}</span>
            <span class="regex-save-badge ${isEn ? "is-en" : "is-cn"}">${isEn ? "EN" : "简中"}</span>
            <span class="regex-save-len mono ${charLen > 250 ? "is-over" : ""}">${charLen}字</span>
          </button>
          <button type="button" class="regex-save-act" onclick="PoE2OverlayUI.copyRegexPreset('${esc(pr.id)}')" title="直接复制该方案正则">复制</button>
          <button type="button" class="regex-save-del" onclick="PoE2OverlayUI.deleteRegexPreset('${esc(pr.id)}')" title="删除该方案" aria-label="删除方案 ${esc(pr.name)}">×</button>
        </div>`;
    }).join("");
  }

  function renderRegexBuilder() {
    if (!STATE.regexHydrated) {
      hydrateWaystoneRegexState(false);
    }
    const grid = document.getElementById("regex-options-grid");
    const out = document.getElementById("regex-output");
    const bCn = document.getElementById("rx-lang-cn");
    const bEn = document.getElementById("rx-lang-en");
    if (bCn) bCn.className = "btn btn-sm " + (STATE.regexLang === "cn" ? "btn-primary" : "btn-ghost");
    if (bEn) bEn.className = "btn btn-sm " + (STATE.regexLang === "en" ? "btn-primary" : "btn-ghost");

    const bQuickSafe = document.getElementById("btn-rx-ws-high-safe");
    const bQuickRaw = document.getElementById("btn-rx-ws-high-raw");
    if (bQuickSafe) bQuickSafe.className = "btn btn-sm" + (STATE.regexQuickPreset === "high_mod_safe" ? " btn-primary" : "");
    if (bQuickRaw) bQuickRaw.className = "btn btn-sm " + (STATE.regexQuickPreset === "high_mod_raw" ? "btn-primary" : "btn-ghost");

    if (grid) {
      grid.innerHTML = REGEX_PRESETS.map((p) => {
        const on = STATE.regexSelected.has(p.id);
        const cls = on ? (p.kind === "avoid" ? "avoid-on" : "want-on") : "";
        return `
          <label class="regex-chip ${cls}">
            <input type="checkbox" ${on ? "checked" : ""} onchange="PoE2OverlayUI.toggleRegexOpt('${p.id}')" />
            <span>${esc(p.label)}</span>
          </label>`;
      }).join("");
    }

    const generated = _computeWaystoneRegexFromSelection(STATE.regexLang, STATE.regexSelected, STATE.regexQuickPreset);
    const regexStr = STATE.regexCustomText ? STATE.regexCustomText : generated;
    if (out && document.activeElement !== out) {
      out.value = regexStr;
    } else if (out && !STATE.regexCustomText) {
      out.value = regexStr;
    }
    _updateRegexLenLabel(out ? out.value : regexStr);
    renderRegexSavedList();
  }

  async function copyRegex() {
    const val = (document.getElementById("regex-output")?.value || "").trim();
    if (!val) { toast("请先勾选至少一个词缀条件或输入正则"); return; }
    await copyRaw(val, "异界正则");
  }

  /* ==================== 1.0 Campaign Permanent Bonus Checklist ==================== */
  function renderCampaign() {
    const chars = STATE.config.campaign_chars || { "1.0 主号": {} };
    const active = chars[STATE.config.campaign_active_char] ? STATE.config.campaign_active_char : Object.keys(chars)[0];
    STATE.config.campaign_active_char = active;
    const checkedMap = chars[active] || {};

    const sel = document.getElementById("camp-char-sel");
    if (sel) {
      sel.innerHTML = Object.keys(chars).map((nm) => `<option value="${esc(nm)}" ${nm === active ? "selected" : ""}>${esc(nm)}</option>`).join("");
    }
    const bAll = document.getElementById("cf-all");
    const bTodo = document.getElementById("cf-todo");
    if (bAll) bAll.className = "btn btn-sm " + (STATE.campFilter === "all" ? "btn-primary" : "btn-ghost");
    if (bTodo) bTodo.className = "btn btn-sm " + (STATE.campFilter === "todo" ? "btn-primary" : "btn-ghost");

    let gotPts = 0, gotSpirit = 0, gotCount = 0;
    CAMPAIGN_10.forEach((it) => {
      if (checkedMap[it.id]) {
        gotPts += it.pts;
        gotSpirit += it.spirit;
        gotCount += 1;
      }
    });
    const elPts = document.getElementById("camp-pts");
    const elSp = document.getElementById("camp-spirit");
    const elTot = document.getElementById("camp-total");
    if (elPts) elPts.textContent = `${gotPts} / 24`;
    if (elSp) elSp.textContent = `${gotSpirit} / 100`;
    if (elTot) elTot.textContent = `${gotCount} / ${CAMPAIGN_10.length}`;

    const root = document.getElementById("camp-list-root");
    if (!root) return;
    const filtered = CAMPAIGN_10.filter((it) => STATE.campFilter === "all" || !checkedMap[it.id]);
    const acts = [...new Set(filtered.map((x) => x.act))];
    root.innerHTML = acts.map((act) => {
      const list = filtered.filter((x) => x.act === act);
      return `
        <div class="card">
          <div class="card-title"><span>${esc(act)}</span><span class="pill mono">${list.filter((x) => checkedMap[x.id]).length} / ${list.length}</span></div>
          <div class="grid-equal" style="gap:7px">
            ${list.map((it) => {
              const done = Boolean(checkedMap[it.id]);
              return `
                <label class="camp-item ${done ? "done" : ""}">
                  <input type="checkbox" ${done ? "checked" : ""} onchange="PoE2OverlayUI.toggleCamp('${it.id}', this.checked)" />
                  <div style="min-width:0">
                    <div style="font-weight:700;font-size:12.5px;color:${done ? "var(--text-muted)" : "var(--text-main)"}">${esc(it.reward)}</div>
                    <div class="dim" style="font-size:11.5px">${esc(it.zone)} · ${esc(it.boss)}</div>
                  </div>
                </label>`;
            }).join("")}
          </div>
        </div>`;
    }).join("") || `<div class="card" style="text-align:center;color:var(--emerald)">本角色 1.0 全部永久剧情奖励已全部拿满！</div>`;
  }

  async function toggleCamp(id, done) {
    const active = STATE.config.campaign_active_char || "1.0 主号";
    if (!STATE.config.campaign_chars[active]) STATE.config.campaign_chars[active] = {};
    STATE.config.campaign_chars[active][id] = Boolean(done);
    await apiCall("update_config", { campaign_chars: STATE.config.campaign_chars });
    renderCampaign();
  }

  async function switchCampChar(name) {
    STATE.config.campaign_active_char = name;
    await apiCall("update_config", { campaign_active_char: name });
    renderCampaign();
  }

  async function addCampChar() {
    const n = Object.keys(STATE.config.campaign_chars || {}).length + 1;
    const nm = `1.0 角色 #${n}`;
    STATE.config.campaign_chars[nm] = {};
    STATE.config.campaign_active_char = nm;
    await apiCall("update_config", {
      campaign_active_char: nm,
      campaign_chars: STATE.config.campaign_chars,
    });
    renderCampaign();
    toast(`已新建开荒进度档案：${nm}`);
  }

  function setCampFilter(f) {
    STATE.campFilter = f;
    renderCampaign();
  }

  /* ==================== Settings & Admin CN Sync ==================== */
  function hydrateSettingsForm() {
    const c = STATE.config;
    const setVal = (id, v) => { const el = document.getElementById(id); if (el) el.value = v ?? ""; };
    setVal("set-global-league", c.global_league || "Conquerors of Wraeclast");
    setVal("set-cn-league", c.cn_league || "瓦尔克拉斯征服者");
    setVal("set-acct-global", c.account_name_global || "");
    setVal("set-acct-cn", c.account_name_cn || "");
    setVal("set-cn-cookie", c.cn_poesessid || "");
    setVal("set-global-cookie", c.global_poesessid || "");
    setVal("set-cn-de", Number(c.cn_de_rate || 0) > 0 ? c.cn_de_rate : "");
    setVal("set-cn-mult", c.cn_mult || 1.0);
    setVal("set-pob-class", c.pob_class || "锐眼");
    setVal("set-pob-skill", c.pob_skill || "闪电箭");
    setVal("set-pob-code", c.pob_code || "");
    setVal("set-cn-sync-token", c.cn_sync_token || "");
    setVal("set-trade-net-mode", c.trade_net_mode || "auto");
    setVal("set-trade-proxy-url", c.trade_proxy_url || "");
    const tIpv4 = document.getElementById("set-trade-prefer-ipv4");
    if (tIpv4) tIpv4.checked = Boolean(c.trade_prefer_ipv4 !== false);
    const tCloud = document.getElementById("set-trade-cloud-fallback");
    if (tCloud) tCloud.checked = Boolean(c.trade_cloud_fallback !== false);
    syncTradeNetUiState();
    const amt = document.getElementById("set-auto-multi-tier");
    if (amt) amt.checked = Boolean(c.auto_multi_tier !== false);
    const hk = document.getElementById("set-hk-enabled");
    if (hk) hk.checked = Boolean(c.hotkeys_enabled !== false);
    const hkGo = document.getElementById("set-hk-game-only");
    if (hkGo) hkGo.checked = Boolean(c.hotkeys_game_only !== false);
    const hkGoQ = document.getElementById("hk-quick-game-only");
    if (hkGoQ) hkGoQ.checked = Boolean(c.hotkeys_game_only !== false);
    const autoAdm = document.getElementById("set-auto-elevate-admin");
    if (autoAdm) autoAdm.checked = Boolean(c.auto_elevate_admin);
    const autoAdmQ = document.getElementById("hk-quick-auto-admin");
    if (autoAdmQ) autoAdmQ.checked = Boolean(c.auto_elevate_admin);
    const pm = document.getElementById("set-popup-mode");
    if (pm) pm.checked = Boolean(c.popup_mode !== false);
    const pa = document.getElementById("set-popup-autohide");
    if (pa) pa.checked = Boolean(c.popup_auto_hide !== false);
    const po = document.getElementById("set-popup-opacity");
    const poLbl = document.getElementById("set-popup-opacity-lbl");
    const opPct = Math.round(Math.max(0.7, Math.min(1.0, Number(c.popup_opacity ?? 0.91))) * 100);
    if (po) po.value = String(opPct);
    if (poLbl) poLbl.textContent = `${opPct}%`;
  }

  async function saveSettings() {
    const getVal = (id) => (document.getElementById(id)?.value || "").trim();
    const opVal = Math.max(70, Math.min(100, Number(getVal("set-popup-opacity") || 91))) / 100;
    const patch = {
      global_league: getVal("set-global-league") || "Conquerors of Wraeclast",
      cn_league: getVal("set-cn-league") || "瓦尔克拉斯征服者",
      account_name_global: getVal("set-acct-global"),
      account_name_cn: getVal("set-acct-cn"),
      cn_poesessid: getVal("set-cn-cookie"),
      global_poesessid: getVal("set-global-cookie"),
      cn_de_rate: (() => { const v = Number(getVal("set-cn-de") || 0); return v > 10 ? v : 0; })(),
      cn_mult: Math.max(0.2, Number(getVal("set-cn-mult") || 1.0)),
      pob_class: getVal("set-pob-class") || "锐眼",
      pob_skill: getVal("set-pob-skill") || "闪电箭",
      pob_code: getVal("set-pob-code"),
      cn_sync_token: getVal("set-cn-sync-token"),
      trade_net_mode: getVal("set-trade-net-mode") || "auto",
      trade_proxy_url: getVal("set-trade-proxy-url"),
      trade_prefer_ipv4: Boolean(document.getElementById("set-trade-prefer-ipv4")?.checked),
      trade_cloud_fallback: Boolean(document.getElementById("set-trade-cloud-fallback")?.checked),
      auto_multi_tier: Boolean(document.getElementById("set-auto-multi-tier")?.checked),
      hotkeys_enabled: Boolean(document.getElementById("set-hk-enabled")?.checked),
      hotkeys_game_only: Boolean(document.getElementById("set-hk-game-only")?.checked),
      auto_elevate_admin: Boolean(document.getElementById("set-auto-elevate-admin")?.checked),
      popup_mode: Boolean(document.getElementById("set-popup-mode")?.checked),
      popup_auto_hide: Boolean(document.getElementById("set-popup-autohide")?.checked),
      popup_opacity: Number(opVal.toFixed(2)),
    };
    Object.assign(STATE.config, patch);
    await apiCall("update_config", patch);
    syncTradeNetUiState();
    renderRealmAndTelemetry();
    toast("全部配置已安全保存至本机");
  }

  const TRADE_NET_MODE_LABELS = {
    auto: "智能自动 · IPv4优先+云端兜底",
    cloud: "始终云端加速中转 (国际服)",
    direct: "仅本机直连 · IPv4优先",
    proxy: "手动 HTTP 代理",
    bypass_proxy: "忽略系统代理直连",
  };

  function syncTradeNetUiState() {
    const mode = String(document.getElementById("set-trade-net-mode")?.value || STATE.config.trade_net_mode || "auto");
    const pill = document.getElementById("set-net-mode-pill");
    const prxInp = document.getElementById("set-trade-proxy-url");
    const prxWrap = document.getElementById("set-trade-proxy-wrap");
    if (pill) {
      pill.textContent = TRADE_NET_MODE_LABELS[mode] || TRADE_NET_MODE_LABELS.auto;
      pill.className = "pill " + (mode === "cloud" ? "pill-emerald" : (mode === "proxy" ? "pill-gold" : "pill-cyan"));
    }
    if (prxInp) prxInp.disabled = mode !== "proxy";
    if (prxWrap) prxWrap.style.opacity = mode === "proxy" ? "1" : "0.6";
  }

  function onTradeNetModeChanged() {
    syncTradeNetUiState();
  }

  function openTradeNetSettings() {
    switchTab("settings");
    switchSubTab("settings", "realm");
    setTimeout(() => {
      document.getElementById("set-trade-net-card")?.scrollIntoView({ behavior: "smooth", block: "center" });
    }, 80);
  }

  async function applyRecommendedTradeNetMode(mode) {
    const targetMode = ["auto", "cloud", "direct", "proxy", "bypass_proxy"].includes(mode) ? mode : "cloud";
    const sel = document.getElementById("set-trade-net-mode");
    if (sel) sel.value = targetMode;
    STATE.config.trade_net_mode = targetMode;
    STATE.config.trade_cloud_fallback = true;
    const chk = document.getElementById("set-trade-cloud-fallback");
    if (chk) chk.checked = true;
    syncTradeNetUiState();
    await apiCall("update_config", { trade_net_mode: targetMode, trade_cloud_fallback: true });
    toast(`已切换至：${TRADE_NET_MODE_LABELS[targetMode] || targetMode}`);
  }

  async function switchToCloudRelayAndRetry() {
    await applyRecommendedTradeNetMode("cloud");
    if (STATE.lastPriceRes && STATE.lastPriceRes.parsed) {
      await querySelectedMods();
    } else {
      toast("已开启云端加速中转，请重新按 Ctrl+D 查价！");
    }
  }

  async function runTradeNetworkDiag() {
    const btn = document.getElementById("btn-net-diag");
    const box = document.getElementById("set-net-diag-result");
    if (btn) { btn.disabled = true; btn.textContent = "诊断中(约3秒)…"; }
    if (box) {
      box.hidden = false;
      box.innerHTML = `<div class="muted" style="font-size:12px">正在并发检测：Windows 代理/PAC、DNS IPv4/IPv6、本机直连国际服、代理通道与云端加速中转…</div>`;
    }
    try {
      await apiCall("update_config", {
        trade_net_mode: String(document.getElementById("set-trade-net-mode")?.value || "auto"),
        trade_proxy_url: String(document.getElementById("set-trade-proxy-url")?.value || "").trim(),
        trade_prefer_ipv4: Boolean(document.getElementById("set-trade-prefer-ipv4")?.checked),
        trade_cloud_fallback: Boolean(document.getElementById("set-trade-cloud-fallback")?.checked),
      });
      let res = await apiCall("diagnose_trade_network");
      if (!res) {
        res = await apiCall("market_execute_search", { __action: "diagnose_network" }, STATE.config.realm || "global");
      }
      if (!res) {
        res = {
          ok: true,
          recommend_mode: "cloud",
          summary: "⚡ 演示诊断：本机直连国际服超时（加速器未覆盖 PoE2LabOverlay.exe），云端加速中转 112ms 畅通！推荐切换「始终云端加速中转」。",
          probes: [
            { id: "win_proxy", name: "Windows 代理与 PAC 检测", ok: true, ms: 0, detail: "无系统代理（本机直连）" },
            { id: "dns", name: "DNS 解析 (IPv4 / IPv6)", ok: true, ms: 24, detail: "IPv4: 104.16.16.243 · IPv6: 2 条（当前已启用 IPv4 优先防黑洞）" },
            { id: "direct_v4", name: "本机直连国际服 (IPv4 优先)", ok: false, ms: 5500, detail: "超时或受阻 — 加速器可能仅加速了游戏与浏览器，未覆盖 PoE2LabOverlay.exe" },
            { id: "proxy", name: "系统 / PAC / 手动代理", ok: true, skipped: true, ms: 0, detail: "未配置代理" },
            { id: "cloud_relay", name: "流放实验室云端加速中转", ok: true, ms: 112, detail: "中转畅通（端到端 112ms · 服务器→官盘 80ms，无需折腾加速器）" },
          ],
        };
      }
      if (box && res) {
        const probes = Array.isArray(res.probes) ? res.probes : [];
        const rowsHtml = probes.map((p) => {
          const badgeCls = p.skipped ? "is-skip" : (p.ok ? "is-ok" : "is-fail");
          const badgeTxt = p.skipped ? "未启用" : (p.ok ? (p.ms > 0 ? `✅ ${p.ms}ms` : "✅ 正常") : "❌ 受阻");
          return `<div class="net-diag-row">
            <span class="net-diag-name">${esc(p.name)}</span>
            <span class="net-diag-detail">${esc(p.detail)}</span>
            <span class="net-diag-badge mono ${badgeCls}">${esc(badgeTxt)}</span>
          </div>`;
        }).join("");
        const recBtn = res.recommend_mode === "cloud"
          ? `<div class="row" style="gap:8px;flex-wrap:wrap">
               <button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.applyRecommendedTradeNetMode('cloud')">⚡ 一键切换「始终云端加速中转」</button>
               <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.applyRecommendedTradeNetMode('auto')">保持智能自动（超时自动切云端）</button>
             </div>`
          : "";
        box.innerHTML = `<div class="net-diag-summary">${esc(res.summary || "诊断完成")}</div><div class="net-diag-list">${rowsHtml}</div>${recBtn}`;
      }
    } catch (e) {
      if (box) box.innerHTML = `<div class="muted" style="color:var(--crimson-bright)">诊断执行异常：${esc(String(e))}</div>`;
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "🔍 一键诊断查价网络"; }
    }
  }

  function toggleSecret(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.type = el.type === "password" ? "text" : "password";
  }

  async function pushCnMarketToServer() {
    await saveSettings();
    const btn = document.getElementById("btn-cn-push");
    const st = document.getElementById("cn-push-status");
    if (btn) { btn.disabled = true; btn.textContent = "礼貌采集中(约30秒)…"; }
    if (st) st.textContent = "正在通过本机 POESESSID 逐项查询腾讯国服核心通货/预兆均价…";
    try {
      const res = await apiCall("sync_cn_prices_to_server");
      if (res?.ok) {
        if (st) st.textContent = `同步成功！已推送 ${res.pushed} 项国服实盘报价（当前 1D ≈ ${res.d2e}E）至 poe2lab.cc`;
        toast("国服实盘行情已推送至网站！");
      } else {
        if (st) st.textContent = res?.error || "同步失败";
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "一键采集并同步国服实盘"; }
    }
  }

  async function copyRaw(text, label = "内容") {
    const res = await apiCall("copy_text", text);
    if (!res && navigator.clipboard) {
      try { await navigator.clipboard.writeText(text); } catch {}
    }
    toast(`已复制${label}`);
  }

  async function openUrl(url) {
    const res = await apiCall("open_url", url);
    if (!res) window.open(url, "_blank", "noopener");
  }

  function openWebPortal() {
    openUrl(STATE.config.server_url || "https://poe2lab.cc");
  }

  /* ==================== Hotkey Diagnostics, Custom Rebind & UIPI Guard (v1.3.1) ==================== */
  const HOTKEY_CHOICES = {
    price_check: ["Ctrl+D", "Alt+D", "Ctrl+Alt+D", "Ctrl+Shift+D", "F2", "F3", "Alt+Q", "禁用"],
    market_search: ["Alt+S", "Ctrl+Shift+S", "Alt+Q", "F3", "F4", "禁用"],
    compare_gear: ["Alt+E", "Ctrl+E", "Ctrl+Shift+E", "F3", "F4", "Alt+W", "禁用"],
    snip_appraise: ["Alt+X", "F8", "Ctrl+Shift+X", "Alt+Q", "Alt+S", "禁用"],
    bag_overlay: ["Alt+B", "Ctrl+Shift+B", "Alt+I", "F7", "禁用"],
    bag_list_next: ["F2", "F3", "Alt+F2", "禁用"],
    ground_scan: ["Alt+G", "Ctrl+Shift+G", "F7", "禁用"],
    stash_scan: ["Alt+V", "Ctrl+Shift+V", "F8", "禁用"],
    hud_lock: ["Alt+L", "Ctrl+Shift+L", "Alt+K", "禁用"],
    map_hud: ["Alt+M", "Ctrl+Shift+M", "F7", "Alt+1", "禁用"],
    campaign: ["Alt+C", "Ctrl+Shift+C", "F8", "Alt+2", "禁用"],
    hideout: ["F5", "Alt+H", "Ctrl+H", "F4", "F7", "禁用"],
    reload_filter: ["F6", "Alt+R", "Ctrl+Shift+R", "F8", "禁用"],
    toggle_show: ["F9", "F10", "Alt+`", "Ctrl+`", "Ctrl+Shift+P", "禁用"],
  };

  function renderHotkeyDiagnostics() {
    const hk = STATE.hotkeys;
    if (!hk) return;
    const uipi = hk.uipi || {};
    const items = Array.isArray(hk.items) ? hk.items : [];
    const failCount = Number(hk.fail_count || 0);
    const okCount = Number(hk.ok_count || 0);
    const engine = String(hk.engine || "");
    const isLL = engine === "native_ll_hook" || engine === "python_ll_hook";
    const gameOnly = hk.game_only !== false;

    const goQuick = document.getElementById("hk-quick-game-only");
    if (goQuick) goQuick.checked = gameOnly;
    const goSet = document.getElementById("set-hk-game-only");
    if (goSet) goSet.checked = gameOnly;
    if (typeof hk.auto_elevate_admin === "boolean") {
      const aaQuick = document.getElementById("hk-quick-auto-admin");
      if (aaQuick) aaQuick.checked = hk.auto_elevate_admin;
      const aaSet = document.getElementById("set-auto-elevate-admin");
      if (aaSet) aaSet.checked = hk.auto_elevate_admin;
    }

    // 顶部 UIPI / 冲突警示条
    const banner = document.getElementById("uipi-banner");
    const bannerTxt = document.getElementById("uipi-banner-text");
    if (banner) {
      if (uipi.uipi_blocked) {
        banner.hidden = false;
        if (bannerTxt) bannerTxt.textContent = "检测到《流放之路 2》正以管理员权限运行（WeGame 常见），Windows 已拦截普通权限快捷键！点右侧「一键以管理员重启」即可立即恢复最高优先级。";
      } else if (failCount > 0) {
        banner.hidden = false;
        const badNames = items.filter((x) => !x.disabled && !x.ok).map((x) => `${x.label}(${x.combo})`).join("、");
        if (bannerTxt) bannerTxt.textContent = `有 ${failCount} 项快捷键键位冲突：${badNames}。点右侧「去改键/诊断」可一键更换按键！`;
      } else {
        banner.hidden = true;
      }
    }

    // 设置页引擎、权限与状态栏
    const engPill = document.getElementById("hk-engine-pill");
    if (engPill) {
      if (engine === "native_ll_hook" && hk.hook_alive) {
        engPill.textContent = "⚡ 零GIL底层钩子 · 最高优先级";
        engPill.className = "pill pill-emerald";
      } else if (engine === "python_ll_hook" && hk.hook_alive) {
        engPill.textContent = "底层钩子 · 最高优先级";
        engPill.className = "pill pill-cyan";
      } else {
        engPill.textContent = "兼容模式";
        engPill.className = "pill";
      }
    }

    const adminPill = document.getElementById("hk-admin-pill");
    const adminBtn = document.getElementById("btn-hk-admin");
    const sumTxt = document.getElementById("hk-summary-text");
    if (adminPill) {
      if (uipi.is_admin) {
        adminPill.textContent = "管理员权限 · 畅通";
        adminPill.className = "pill pill-emerald";
      } else if (uipi.uipi_blocked) {
        adminPill.textContent = "权限不足 · 被游戏拦截";
        adminPill.className = "pill pill-crimson";
      } else {
        adminPill.textContent = "标准权限";
        adminPill.className = "pill pill-cyan";
      }
    }
    if (adminBtn) adminBtn.hidden = Boolean(uipi.is_admin);
    syncCnGuideUi();
    if (sumTxt) {
      const scopeTag = gameOnly ? "仅游戏内生效" : "全局生效";
      const ctxLbl = hk.current_ctx_label ? ` · 当前：${hk.current_ctx_label}` : "";
      const reCnt = Number(hk.reanchor_count || 0) > 0 ? ` · 自动置顶 ${hk.reanchor_count} 次` : "";
      const last = hk.last_event && hk.last_event.at ? ` · 最近触发：${hk.last_event.key} (${hk.last_event.at})` : "";
      sumTxt.textContent = `${scopeTag} · 已激活 ${okCount} 项${failCount > 0 ? ` / 冲突 ${failCount} 项` : ""}${ctxLbl}${reCnt}${uipi.poe2_found ? " · 已检测到运行中的 PoE2" : ""}${last}`;
    }

    // 逐行渲染全部热键 + 作用域标签 + 即时改键下拉框
    const root = document.getElementById("hk-table-root");
    if (!root) return;
    root.innerHTML = items.map((it) => {
      const choices = HOTKEY_CHOICES[it.key] || [it.combo || "禁用", "禁用"];
      const curVal = it.disabled ? "禁用" : (it.combo || "");
      const opts = choices.includes(curVal) ? choices : [curVal, ...choices];
      const scopeMask = Number(it.scope || 1);
      const scopeBadge = (scopeMask & 4) ? "游戏内 + 浮窗开关" : "严格仅游戏内";
      const badge = it.disabled
        ? `<span class="pill">已禁用</span>`
        : (it.ok
          ? `<span class="pill pill-emerald">${isLL ? "⚡ 最高优先级" : "✓ 已生效"}</span>`
          : `<span class="pill pill-crimson" title="${esc(it.error || "")}">✗ 键位冲突</span>`);
      return `
        <div class="hk-row ${!it.disabled && !it.ok ? "hk-err" : ""}">
          <div>
            <div style="font-weight:700;color:var(--text-main)">${esc(it.label)} <span class="muted" style="font-weight:400;font-size:11px;margin-left:4px">${scopeBadge}</span></div>
            ${!it.disabled && !it.ok && it.error ? `<div style="font-size:11px;color:#FFA0A8">${esc(it.error)}</div>` : ""}
          </div>
          <select onchange="PoE2OverlayUI.rebindSingleHotkey('${esc(it.key)}', this.value)" style="padding:4px 7px;font-size:12px" class="mono">
            ${opts.map((v) => `<option value="${esc(v)}" ${v === curVal ? "selected" : ""}>${esc(v)}</option>`).join("")}
          </select>
          <div style="text-align:right">${badge}</div>
        </div>`;
    }).join("");
  }

  async function reanchorHotkeysNow() {
    const res = await apiCall("reanchor_hotkeys");
    if (res && res.hotkeys) {
      STATE.hotkeys = res.hotkeys;
      renderHotkeyDiagnostics();
      toast("已将热键底层钩子置顶至 Windows 首位，稳压 WeGame / 官方 AI 助手！");
    }
  }

  async function toggleHotkeysGameOnly(enabled) {
    STATE.config.hotkeys_game_only = Boolean(enabled);
    await apiCall("update_config", { hotkeys_game_only: Boolean(enabled) });
    await refreshHotkeys();
    toast(enabled ? "已开启「仅在游戏内生效」：切出游戏自动穿透放行！" : "已切换为全局生效模式");
  }

  async function toggleAutoElevateAdmin(enabled) {
    STATE.config.auto_elevate_admin = Boolean(enabled);
    await apiCall("update_config", { auto_elevate_admin: Boolean(enabled) });
    await refreshHotkeys();
    toast(enabled ? "已开启启动自动以管理员身份运行（下次启动自动提权防国服拦截）" : "已关闭启动自动提权");
  }

  async function refreshHotkeys() {
    const res = await apiCall("get_hotkey_diagnostics");
    if (res) {
      STATE.hotkeys = res;
      renderHotkeyDiagnostics();
    }
  }

  async function rebindSingleHotkey(key, combo) {
    const curMap = Object.assign({}, STATE.config.hotkeys || {});
    curMap[key] = combo === "禁用" ? "none" : combo;
    STATE.config.hotkeys = curMap;
    const res = await apiCall("update_hotkeys", curMap);
    if (res && res.hotkeys) {
      STATE.hotkeys = res.hotkeys;
      renderHotkeyDiagnostics();
      const hit = (res.hotkeys.items || []).find((x) => x.key === key);
      if (hit && !hit.disabled && !hit.ok) {
        toast(`${hit.label} (${hit.combo}) 仍被其他软件占用，请换另一个按键！`);
      } else {
        toast(`快捷键已立即生效：${hit ? hit.label + " → " + hit.combo : combo}`);
      }
    }
  }

  async function applyConflictFreeHotkeys() {
    const curMap = Object.assign({}, STATE.config.hotkeys || {});
    curMap.price_check = "Alt+D";
    curMap.compare_gear = "Alt+W";
    STATE.config.hotkeys = curMap;
    const res = await apiCall("update_hotkeys", curMap);
    if (res && res.hotkeys) {
      STATE.hotkeys = res.hotkeys;
      renderHotkeyDiagnostics();
      toast("已切换防冲突键位：查价 Alt+D · 对比 Alt+W（也可按原生 Ctrl+C 自动查价）");
    }
  }

  async function resetHotkeysNow() {
    const res = await apiCall("reset_hotkeys");
    if (res && res.hotkeys) {
      STATE.hotkeys = res.hotkeys;
      renderHotkeyDiagnostics();
      toast("已恢复全部默认快捷键");
    }
  }

  async function relaunchAsAdminNow() {
    const res = await apiCall("relaunch_as_admin");
    if (res && res.ok) {
      toast(res.message || "正在以管理员身份重启…");
    } else {
      toast(res?.message || "未获管理员权限，请右键桌面助手 EXE 选择「以管理员身份运行」");
    }
  }

  /* ==================== Account Login, Bonus Quota & Wish Notifications (v1.3.0 / v2.7.1) ==================== */
  const WISH_STATUS_META = {
    pending: { label: "待评估", cls: "pill" },
    planned: { label: "已采纳", cls: "pill pill-gold" },
    in_progress: { label: "开发中", cls: "pill pill-cyan" },
    shipped: { label: "已上线", cls: "pill pill-emerald" },
    declined: { label: "暂不采纳", cls: "pill" },
    merged: { label: "已合并", cls: "pill" },
  };

  const WISH_STATE = {
    category: "desktop_overlay",
    realm: "both",
    envCtx: null,
    attachments: [],
    similarTimer: null,
    similarSeq: 0,
    similarItems: [],
    pendingDraft: null,
    reopenAfterLogin: false,
    lastSubmittedWish: null,
    activeCelebration: null,
    dismissedCelebrationIds: new Set(),
    unreadCount: 0,
    unreadItems: [],
    submitting: false,
    lastTriggerEl: null,
  };

  function _getServerBaseUrl() {
    return String(STATE.config.server_url || "https://poe2lab.cc").replace(/\/+$/, "");
  }

  function _setBackgroundInert(isInert) {
    const shell = document.querySelector(".app-shell");
    if (shell) shell.inert = Boolean(isInert);
  }

  function _formatBonusQuotaText(bonusText, bonusVision) {
    const parts = [];
    if (bonusText > 0) parts.push(`+${bonusText} 对话`);
    if (bonusVision > 0) parts.push(`+${bonusVision} 识图`);
    return parts.join(" · ");
  }

  function _extractCelebrationRewardText(cel) {
    if (!cel || typeof cel !== "object") return "";
    if (typeof cel.reward_text === "string" && cel.reward_text.trim()) {
      return cel.reward_text.trim();
    }
    const meta = cel.meta && typeof cel.meta === "object" ? cel.meta : {};
    const rt = Number(meta.reward_text ?? (typeof cel.reward_text === "number" ? cel.reward_text : 0) ?? 0);
    const rv = Number(meta.reward_vision ?? cel.reward_vision ?? 0);
    const parts = [];
    if (rt > 0) parts.push(`+${rt} AI对话`);
    if (rv > 0) parts.push(`+${rv} AI识图`);
    return parts.join(" · ");
  }

  function renderWishlistNotifications(notif) {
    const unread = Math.max(0, Number(notif?.unread_count || 0));
    WISH_STATE.unreadCount = unread;

    const dot = document.getElementById("footer-wish-dot");
    const btn = document.getElementById("btn-footer-wish");
    if (dot) dot.hidden = !(unread > 0);
    if (btn) {
      btn.title = unread > 0
        ? `许愿 / 反馈（有 ${unread} 条未读进度通知）`
        : "提交功能许愿、问题反馈或查看处理进展";
    }

    const banner = document.getElementById("wish-celebration-banner");
    if (!banner) return;
    const cel = notif && notif.celebration && typeof notif.celebration === "object" ? notif.celebration : null;
    const celId = Number(cel?.id || 0);
    if (!cel || !celId || WISH_STATE.dismissedCelebrationIds.has(celId)) {
      WISH_STATE.activeCelebration = null;
      banner.hidden = true;
      return;
    }

    WISH_STATE.activeCelebration = cel;
    const titleEl = document.getElementById("wish-cel-title");
    const bodyEl = document.getElementById("wish-cel-body");
    const rewardsEl = document.getElementById("wish-cel-rewards");

    const title = String(cel.title || "你的许愿已上线").trim();
    const body = String(cel.body || "").trim();
    const version = String(cel.version || cel.meta?.version || "").trim();
    const rewardText = _extractCelebrationRewardText(cel);
    const badgeLabel = String(cel.badge_label || cel.meta?.badge_label || "").trim();

    if (titleEl) titleEl.textContent = title;
    if (bodyEl) {
      if (body && body !== title) {
        bodyEl.textContent = body;
        bodyEl.hidden = false;
      } else {
        bodyEl.textContent = "";
        bodyEl.hidden = true;
      }
    }
    if (rewardsEl) {
      const chips = [];
      if (version) chips.push(`<span class="pill pill-cyan mono">${esc(version)}</span>`);
      if (rewardText) chips.push(`<span class="pill pill-emerald">${esc(rewardText)}</span>`);
      if (badgeLabel) chips.push(`<span class="pill pill-gold">${esc(badgeLabel)}</span>`);
      rewardsEl.innerHTML = chips.join("");
    }
    banner.hidden = false;
  }

  function openCelebrationDetail() {
    const cel = WISH_STATE.activeCelebration;
    const base = _getServerBaseUrl();
    let url = `${base}/?ws=wishes`;
    if (cel?.wish_id) {
      url = `${base}/?ws=wishes&wish=${encodeURIComponent(String(cel.wish_id))}`;
    } else if (cel?.link) {
      const lnk = String(cel.link).trim();
      url = /^https?:\/\//i.test(lnk) ? lnk : `${base}${lnk.startsWith("/") ? "" : "/"}${lnk}`;
    }
    openUrl(url);
    ackCelebrationBanner(true);
  }

  async function ackCelebrationBanner(silent = false) {
    const cel = WISH_STATE.activeCelebration;
    const banner = document.getElementById("wish-celebration-banner");
    if (banner) banner.hidden = true;
    WISH_STATE.activeCelebration = null;
    if (cel && cel.id) {
      const nid = Number(cel.id);
      WISH_STATE.dismissedCelebrationIds.add(nid);
      if (STATE.account?.notifications?.celebration && Number(STATE.account.notifications.celebration.id) === nid) {
        STATE.account.notifications.celebration = null;
      }
      await apiCall("ack_notification_popup", nid);
    }
    if (!silent) {
      toast("已确认许愿进度通知");
    }
  }

  function renderAccountUI() {
    const acc = STATE.account || {};
    const authed = Boolean(acc.authenticated && acc.user);
    const pill = document.getElementById("btn-account-pill");
    const txt = document.getElementById("acc-pill-text");
    const quota = acc.quota || {};
    const u = authed ? acc.user : {};
    const rem = typeof quota.remaining_today === "number"
      ? quota.remaining_today
      : (typeof quota.remaining === "number" ? quota.remaining : null);
    const lim = typeof quota.daily_limit === "number" ? quota.daily_limit : null;
    const bonusText = Math.max(0, Number(acc.bonus_text_quota ?? u.bonus_text_quota ?? quota.bonus_remaining ?? 0));
    const bonusVision = Math.max(0, Number(acc.bonus_vision_quota ?? u.bonus_vision_quota ?? 0));
    const equippedBadgeLabel = String(acc.equipped_badge_label || u.equipped_badge_label || "").trim();
    const bonusLabel = _formatBonusQuotaText(bonusText, bonusVision);

    if (pill) {
      pill.classList.toggle("logged-in", authed);
      if (authed) {
        const tipParts = [u.username || "已登录"];
        if (rem !== null && lim !== null) tipParts.push(`今日 AI 对话 ${rem}/${lim}`);
        if (bonusLabel) tipParts.push(`永久加油包：${bonusLabel}`);
        if (equippedBadgeLabel) tipParts.push(`勋章：${equippedBadgeLabel}`);
        pill.title = tipParts.join(" · ");
      } else {
        pill.title = "登录流放实验室账号，解锁每日 20 次对话 + 30 次 AI 识图与云同步";
      }
    }
    if (txt) {
      if (authed) {
        const qPart = (rem !== null && lim !== null) ? ` · AI ${rem}/${lim}` : "";
        txt.textContent = `${u.username || "已登录"}${qPart}`;
      } else {
        const savedName = (STATE.config.auth_username || "").trim();
        txt.textContent = savedName ? `重新登录 (${savedName})` : "登录账号";
      }
    }

    const loginView = document.getElementById("acc-login-view");
    const profView = document.getElementById("acc-profile-view");
    if (loginView) loginView.hidden = authed;
    if (profView) profView.hidden = !authed;
    if (authed) {
      const elN = document.getElementById("acc-prof-name");
      const elR = document.getElementById("acc-prof-role");
      const elBadge = document.getElementById("acc-prof-badge");
      const elE = document.getElementById("acc-prof-email");
      const elQ = document.getElementById("acc-quota-text");
      const elB = document.getElementById("acc-quota-bar");
      const elBonusRow = document.getElementById("acc-bonus-row");
      const elBonusTxt = document.getElementById("acc-bonus-text");
      if (elN) elN.textContent = u.username || "—";
      if (elR) elR.textContent = u.role === "admin" ? "管理员" : "流放者";
      if (elBadge) {
        if (equippedBadgeLabel) {
          elBadge.textContent = equippedBadgeLabel;
          elBadge.hidden = false;
        } else {
          elBadge.hidden = true;
        }
      }
      if (elE) elE.textContent = u.email || "流放实验室网页账号 (poe2lab.cc)";
      if (elQ) {
        if (rem !== null && lim !== null) {
          elQ.textContent = `剩余 ${rem} / ${lim} 次`;
        } else {
          elQ.textContent = "已同步网页账号";
        }
      }
      if (elB && rem !== null && lim > 0) {
        elB.style.width = `${Math.max(4, Math.min(100, Math.round((rem / lim) * 100)))}%`;
      }
      const elV = document.getElementById("acc-vision-text");
      const vq = acc.vision_quota || STATE.visionQuota || {};
      if (elV && typeof vq.remaining_today === "number") {
        elV.textContent = `剩余 ${vq.remaining_today} / ${vq.daily_limit} 次`;
      }
      if (elBonusRow && elBonusTxt) {
        if (bonusLabel) {
          elBonusTxt.textContent = bonusLabel;
          elBonusRow.hidden = false;
        } else {
          elBonusRow.hidden = true;
        }
      }
      const elC = document.getElementById("acc-cloud-time");
      if (elC) {
        elC.textContent = STATE.config.cloud_last_sync ? `上次云同步：${STATE.config.cloud_last_sync}` : "云端漫游：已就绪";
      }
    }

    renderWishlistNotifications(authed ? acc.notifications : null);
  }

  function closeModals(keepWishRedirect = false) {
    const mAcc = document.getElementById("modal-account");
    const mUpd = document.getElementById("modal-update");
    const mWish = document.getElementById("modal-wish-quick");
    const mPc = document.getElementById("modal-patch-conflict");
    const mPal = document.getElementById("modal-price-palette");
    if (mAcc) mAcc.hidden = true;
    if (mUpd) mUpd.hidden = true;
    if (mWish) mWish.hidden = true;
    if (mPal) mPal.hidden = true;
    if (mPc) {
      mPc.hidden = true;
      mPc.style.cssText = "";
    }
    _setBackgroundInert(false);
    if (!keepWishRedirect) {
      WISH_STATE.reopenAfterLogin = false;
      const hint = document.getElementById("acc-wish-draft-hint");
      if (hint) hint.hidden = true;
      const trig = WISH_STATE.lastTriggerEl;
      WISH_STATE.lastTriggerEl = null;
      if (trig && typeof trig.focus === "function" && document.contains(trig)) {
        try { trig.focus(); } catch {}
      }
    }
  }

  function openAccountModal(fromWishRedirect = false) {
    if (!fromWishRedirect) {
      WISH_STATE.lastTriggerEl = document.activeElement;
    }
    closeModals(Boolean(fromWishRedirect));
    renderAccountUI();
    const err = document.getElementById("acc-login-err");
    if (err) { err.hidden = true; err.textContent = ""; }
    const draftHint = document.getElementById("acc-wish-draft-hint");
    if (draftHint) draftHint.hidden = !(fromWishRedirect && WISH_STATE.reopenAfterLogin);
    const m = document.getElementById("modal-account");
    if (m) {
      m.hidden = false;
      _setBackgroundInert(true);
    }
    if (!STATE.account?.authenticated) {
      const inp = document.getElementById("acc-input-user");
      if (inp) {
        if (!inp.value && STATE.config.auth_username) inp.value = STATE.config.auth_username;
        setTimeout(() => inp.focus(), 40);
      }
    }
  }

  async function submitAccountLogin() {
    const userInp = document.getElementById("acc-input-user");
    const passInp = document.getElementById("acc-input-pass");
    const errEl = document.getElementById("acc-login-err");
    const btn = document.getElementById("btn-acc-submit");
    const username = (userInp?.value || "").trim();
    const password = passInp?.value || "";
    if (!username || !password) {
      if (errEl) { errEl.textContent = "请输入用户名（或邮箱）与密码"; errEl.hidden = false; }
      return;
    }
    if (errEl) errEl.hidden = true;
    if (btn) { btn.disabled = true; btn.textContent = "登录中…"; }
    try {
      const res = await apiCall("account_login", username, password);
      if (res && res.ok) {
        STATE.account = res.account || { authenticated: true, user: { username } };
        if (passInp) passInp.value = "";
        try {
          const freshBoot = await apiCall("get_boot_state");
          if (freshBoot?.config?.auth_token) STATE.config.auth_token = freshBoot.config.auth_token;
        } catch {}
        renderAccountUI();
        refreshStrategyBoard();
        window.PoE2DesktopCommunity && window.PoE2DesktopCommunity.syncFromHost();
        if (WISH_STATE.reopenAfterLogin && WISH_STATE.pendingDraft) {
          WISH_STATE.reopenAfterLogin = false;
          const hint = document.getElementById("acc-wish-draft-hint");
          if (hint) hint.hidden = true;
          await openQuickWishModal();
          toast("登录成功，已恢复你的许愿草稿，点击「提交许愿」即可发布！");
        } else {
          toast(res.message || "账号登录成功！正在自动云同步…");
        }
      } else {
        if (errEl) {
          errEl.textContent = res?.error || "登录失败，请确认用户名和密码正确";
          errEl.hidden = false;
        }
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "立即登录"; }
    }
  }

  /* ==================== Quick-Wish Modal, Similar Dedup & Clipboard Image Upload ==================== */
  function openWebWishlist(wishId = null) {
    const base = _getServerBaseUrl();
    const url = wishId
      ? `${base}/?ws=wishes&wish=${encodeURIComponent(String(wishId))}`
      : `${base}/?ws=wishes`;
    openUrl(url);
  }

  function openWishOnWeb(wishId) {
    openWebWishlist(wishId);
  }

  function _setWishError(msg, focusEl = null) {
    const err = document.getElementById("wish-form-err");
    if (!err) return;
    if (!msg) {
      err.hidden = true;
      err.textContent = "";
      return;
    }
    err.textContent = msg;
    err.hidden = false;
    if (focusEl) {
      focusEl.setAttribute("aria-invalid", "true");
      focusEl.focus();
    }
  }

  function selectWishCategory(cat) {
    const valid = ["desktop_overlay", "client_patch", "filter_pro", "ai_craft_build", "web_workshop", "bug_compat"];
    WISH_STATE.category = valid.includes(cat) ? cat : "desktop_overlay";
    document.querySelectorAll("#wish-cat-group [data-wish-cat]").forEach((btn) => {
      btn.setAttribute("aria-pressed", btn.dataset.wishCat === WISH_STATE.category ? "true" : "false");
    });
    const curTitle = (document.getElementById("wish-title-input")?.value || "").trim();
    if (curTitle.length >= 2) {
      clearTimeout(WISH_STATE.similarTimer);
      WISH_STATE.similarTimer = setTimeout(() => fetchSimilarWishesNow(curTitle), 250);
    }
  }

  function selectWishRealm(realm) {
    const valid = ["both", "global", "cn"];
    WISH_STATE.realm = valid.includes(realm) ? realm : "both";
    document.querySelectorAll("#wish-realm-group [data-wish-realm]").forEach((btn) => {
      btn.setAttribute("aria-pressed", btn.dataset.wishRealm === WISH_STATE.realm ? "true" : "false");
    });
  }

  function _renderWishEnvLabel(ctx) {
    const lbl = document.getElementById("wish-env-label");
    if (!lbl || !ctx) return;
    const realmTxt = ctx.realm === "cn" ? "腾讯国服" : "国际服";
    const kindTxt = ctx.client_kind === "bundles2"
      ? " · Bundles2"
      : (ctx.client_kind === "ggpk" ? " · GGPK" : "");
    lbl.textContent = `附带运行环境：桌面端 v${ctx.app_version || "2.7.0"} · ${realmTxt}${kindTxt}`;
  }

  function _captureWishDraft() {
    return {
      category: WISH_STATE.category,
      realm: WISH_STATE.realm,
      title: String(document.getElementById("wish-title-input")?.value || ""),
      content: String(document.getElementById("wish-content-input")?.value || ""),
      attachEnv: Boolean(document.getElementById("wish-attach-env")?.checked ?? true),
      attachments: WISH_STATE.attachments.map((a) => ({ ...a })),
    };
  }

  function _redirectToLoginWithWishDraft(message) {
    WISH_STATE.pendingDraft = _captureWishDraft();
    WISH_STATE.reopenAfterLogin = true;
    openAccountModal(true);
    toast(message || "注册/登录 15 秒即可提交并接收上线通知与 AI 加油包！");
  }

  function renderWishAttachments() {
    const listEl = document.getElementById("wish-attach-list");
    const pickLbl = document.getElementById("wish-pick-img-label");
    const pickBtn = document.getElementById("btn-wish-pick-img");
    const atts = WISH_STATE.attachments;
    if (pickLbl) pickLbl.textContent = `添加截图 (${atts.length}/3)`;
    if (pickBtn) pickBtn.disabled = atts.length >= 3;
    if (!listEl) return;
    if (!atts.length) {
      listEl.hidden = true;
      listEl.innerHTML = "";
      return;
    }
    listEl.hidden = false;
    listEl.innerHTML = atts.map((a) => {
      let stBadge = "";
      if (a.status === "uploading") stBadge = `<span class="wish-thumb-state">上传中…</span>`;
      else if (a.status === "pending_login") stBadge = `<span class="wish-thumb-state">待登录上传</span>`;
      else if (a.status === "error") stBadge = `<span class="wish-thumb-state is-err" title="${esc(a.error || "上传失败")}">上传失败</span>`;
      return `
        <div class="wish-thumb">
          <img src="${esc(a.localDataUrl)}" alt="${esc(a.filename || "截图附件")}" />
          ${stBadge}
          <button type="button" class="wish-thumb-remove" aria-label="移除截图" onclick="PoE2OverlayUI.removeWishAttachment('${esc(a.id)}')">
            <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>`;
    }).join("");
  }

  function removeWishAttachment(attId) {
    WISH_STATE.attachments = WISH_STATE.attachments.filter((a) => a.id !== attId);
    renderWishAttachments();
  }

  function _compressWishImageBlob(blob) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("读取图片失败"));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error("图片解码失败"));
        img.onload = () => {
          const encodeAt = (maxDim, mime, quality) => {
            const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1));
            const w = Math.max(1, Math.round(img.width * scale));
            const h = Math.max(1, Math.round(img.height * scale));
            const cv = document.createElement("canvas");
            cv.width = w;
            cv.height = h;
            const ctx = cv.getContext("2d");
            if (!ctx) return String(reader.result || "");
            ctx.drawImage(img, 0, 0, w, h);
            return cv.toDataURL(mime, quality);
          };
          let out = encodeAt(1600, "image/webp", 0.85);
          if (!out.startsWith("data:image/webp") || out.length > 2350000) {
            out = encodeAt(1600, "image/jpeg", 0.85);
          }
          if (out.length > 2350000) {
            out = encodeAt(1200, "image/jpeg", 0.76);
          }
          resolve(out);
        };
        img.src = String(reader.result || "");
      };
      reader.readAsDataURL(blob);
    });
  }

  async function _uploadSingleWishAttachment(entry) {
    if (!entry || !entry.localDataUrl) return false;
    if (!STATE.account?.authenticated) {
      entry.status = "pending_login";
      entry.error = "";
      renderWishAttachments();
      return false;
    }
    entry.status = "uploading";
    entry.error = "";
    renderWishAttachments();
    const res = await apiCall("upload_wish_image", entry.localDataUrl, entry.filename || "clip.png");
    if (res && res.ok && res.url) {
      entry.url = String(res.url);
      entry.status = "ready";
      entry.error = "";
      renderWishAttachments();
      return true;
    }
    if (res && res.needs_login) {
      entry.status = "pending_login";
      entry.error = "";
      renderWishAttachments();
      return false;
    }
    if (!hasBridge()) {
      entry.url = "/api/wishes/uploads/preview.webp";
      entry.status = "ready";
      renderWishAttachments();
      return true;
    }
    entry.status = "error";
    entry.error = res?.error || "上传截图失败";
    renderWishAttachments();
    toast(entry.error);
    return false;
  }

  async function _ingestWishImageBlobs(blobs) {
    const room = 3 - WISH_STATE.attachments.length;
    if (room <= 0) {
      toast("最多附带 3 张截图，请先移除一张再添加");
      return;
    }
    const queue = Array.from(blobs || []).slice(0, room);
    for (let i = 0; i < queue.length; i += 1) {
      const blob = queue[i];
      if (!blob) continue;
      try {
        const dataUrl = await _compressWishImageBlob(blob);
        const ext = dataUrl.startsWith("data:image/webp") ? "webp" : (dataUrl.startsWith("data:image/jpeg") ? "jpg" : "png");
        const entry = {
          id: `wa_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          localDataUrl: dataUrl,
          url: "",
          filename: (blob.name && /\.(png|jpe?g|webp)$/i.test(blob.name)) ? blob.name : `clip_${i + 1}.${ext}`,
          status: STATE.account?.authenticated ? "uploading" : "pending_login",
          error: "",
        };
        WISH_STATE.attachments.push(entry);
        renderWishAttachments();
        if (STATE.account?.authenticated) {
          _uploadSingleWishAttachment(entry);
        }
      } catch (err) {
        toast(err?.message || "处理截图失败，请重试");
      }
    }
  }

  function handleWishPasteEvent(ev) {
    const items = ev.clipboardData && ev.clipboardData.items;
    if (!items) return;
    const imgBlobs = [];
    for (const it of items) {
      if (it.type && it.type.startsWith("image/")) {
        const f = it.getAsFile();
        if (f) imgBlobs.push(f);
      }
    }
    if (imgBlobs.length) {
      ev.preventDefault();
      _ingestWishImageBlobs(imgBlobs);
    }
  }

  function onWishFilePicked(inputEl) {
    const files = inputEl && inputEl.files ? Array.from(inputEl.files) : [];
    if (inputEl) inputEl.value = "";
    if (!files.length) return;
    _ingestWishImageBlobs(files);
  }

  function renderSimilarWishes() {
    const box = document.getElementById("wish-similar-box");
    const cnt = document.getElementById("wish-similar-count");
    const list = document.getElementById("wish-similar-list");
    if (!box || !list) return;
    const items = WISH_STATE.similarItems || [];
    if (!items.length) {
      box.hidden = true;
      list.innerHTML = "";
      return;
    }
    if (cnt) cnt.textContent = `Top ${items.length}`;
    list.innerHTML = items.map((it) => {
      const stMeta = WISH_STATUS_META[it.status] || WISH_STATUS_META.pending;
      const stText = (it.status === "shipped" && it.shipped_version)
        ? `已上线 ${it.shipped_version}`
        : stMeta.label;
      const voted = Boolean(it.has_voted);
      const votes = Number(it.vote_count || 0);
      return `
        <div class="wish-similar-item">
          <div class="wish-similar-meta">
            <button type="button" class="wish-similar-title" onclick="PoE2OverlayUI.openWishOnWeb(${Number(it.id)})" title="在网页许愿池查看详情">${esc(it.title)}</button>
            <div class="wish-similar-sub">
              <span class="${stMeta.cls}">${esc(stText)}</span>
              <span class="mono">#${Number(it.id)}</span>
            </div>
          </div>
          <button type="button" class="btn ${voted ? "is-voted" : "btn-cyan"} btn-sm wish-vote-btn" onclick="PoE2OverlayUI.voteSimilarWish(${Number(it.id)})">
            ${voted ? `已助力 (${votes})` : `直接助力 +1 (${votes})`}
          </button>
        </div>`;
    }).join("");
    box.hidden = false;
  }

  async function fetchSimilarWishesNow(q) {
    const seq = ++WISH_STATE.similarSeq;
    const res = await apiCall("find_similar_wishes", q, WISH_STATE.category);
    if (seq !== WISH_STATE.similarSeq) return;
    if (res && res.ok && Array.isArray(res.items)) {
      WISH_STATE.similarItems = res.items.slice(0, 3);
      renderSimilarWishes();
    } else {
      WISH_STATE.similarItems = [];
      renderSimilarWishes();
    }
  }

  function onWishTitleInput() {
    const inp = document.getElementById("wish-title-input");
    const cnt = document.getElementById("wish-title-count");
    const val = String(inp?.value || "");
    if (inp) inp.removeAttribute("aria-invalid");
    if (cnt) cnt.textContent = `${val.length} / 120`;
    _setWishError("");
    clearTimeout(WISH_STATE.similarTimer);
    const q = val.trim();
    if (q.length < 2) {
      WISH_STATE.similarItems = [];
      renderSimilarWishes();
      return;
    }
    WISH_STATE.similarTimer = setTimeout(() => fetchSimilarWishesNow(q), 350);
  }

  function onWishContentInput() {
    const ta = document.getElementById("wish-content-input");
    if (ta) ta.removeAttribute("aria-invalid");
    _setWishError("");
  }

  async function voteSimilarWish(wishId) {
    if (!STATE.account?.authenticated) {
      _redirectToLoginWithWishDraft("注册/登录 15 秒即可为心仪提案一键助力！");
      return;
    }
    const res = await apiCall("vote_wish", Number(wishId));
    if (res && res.needs_login) {
      _redirectToLoginWithWishDraft(res.error);
      return;
    }
    if (res && res.ok) {
      const target = WISH_STATE.similarItems.find((x) => Number(x.id) === Number(wishId));
      if (target) {
        target.has_voted = Boolean(res.voted);
        target.vote_count = Number(res.vote_count ?? target.vote_count ?? 0);
      }
      renderSimilarWishes();
      toast(res.voted ? "助力 +1 成功，开发组将按热度优先排期！" : "已取消助力");
    } else {
      toast(res?.error || "助力操作失败，请稍后重试");
    }
  }

  async function _loadWishUnreadStrip() {
    const panel = document.getElementById("wish-unread-panel");
    const listEl = document.getElementById("wish-unread-list");
    const hdrEl = document.getElementById("wish-unread-heading");
    if (!panel || !listEl) return;
    if (!STATE.account?.authenticated || WISH_STATE.unreadCount <= 0) {
      panel.hidden = true;
      return;
    }
    const res = await apiCall("get_notifications", true, 5);
    if (!res || !res.ok || !Array.isArray(res.items) || !res.items.length) {
      panel.hidden = true;
      return;
    }
    WISH_STATE.unreadItems = res.items;
    if (hdrEl) hdrEl.textContent = `你有 ${res.unread_count || res.items.length} 条未读许愿进展`;
    listEl.innerHTML = res.items.slice(0, 4).map((n) => `
      <div class="wish-unread-item">
        <span class="wish-unread-item-title" title="${esc(n.body || n.title)}">${esc(n.title || "许愿进度更新")}</span>
        <button type="button" class="btn btn-ghost btn-sm" style="padding:2px 8px" onclick="PoE2OverlayUI.openUnreadNotif(${Number(n.id)}, ${Number(n.wish_id || 0)})">查看 ↗</button>
      </div>`).join("");
    panel.hidden = false;
  }

  async function openUnreadNotif(notifId, wishId) {
    openWebWishlist(wishId || null);
    if (notifId) {
      const res = await apiCall("mark_notifications_read", [Number(notifId)], false);
      if (res && res.ok) {
        renderWishlistNotifications({
          unread_count: res.unread_count ?? Math.max(0, WISH_STATE.unreadCount - 1),
          celebration: WISH_STATE.activeCelebration,
        });
        _loadWishUnreadStrip();
      }
    }
  }

  async function markAllWishNotificationsRead() {
    const btn = document.getElementById("btn-wish-read-all");
    if (btn) btn.disabled = true;
    try {
      const res = await apiCall("mark_notifications_read", null, true);
      if (res && res.ok) {
        if (STATE.account?.notifications) {
          STATE.account.notifications.unread_count = 0;
        }
        renderWishlistNotifications({ unread_count: 0, celebration: WISH_STATE.activeCelebration });
        const panel = document.getElementById("wish-unread-panel");
        if (panel) panel.hidden = true;
        toast("全部通知已标记为已读");
      }
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  async function openQuickWishModal(presetCategory = "") {
    WISH_STATE.lastTriggerEl = document.activeElement;
    closeModals(true);

    const formEl = document.getElementById("wish-quick-form");
    const okEl = document.getElementById("wish-success-view");
    if (formEl) formEl.hidden = false;
    if (okEl) okEl.hidden = true;
    _setWishError("");

    const defaultFallbackCat = STATE.activeTab === "patches"
      ? "client_patch"
      : (STATE.activeTab === "manual" ? "bug_compat" : "desktop_overlay");
    const envCtx = (await apiCall("get_wish_env_context", STATE.activeTab)) || {
      app_version: String(STATE.update?.current_core || "2.7.0"),
      hotfix_version: String(STATE.update?.current_hotfix || "2.7.0.0"),
      realm: STATE.config.realm === "cn" ? "cn" : "global",
      client_kind: STATE.patches ? "bundles2" : "unknown",
      default_category: defaultFallbackCat,
    };
    WISH_STATE.envCtx = envCtx;
    _renderWishEnvLabel(envCtx);

    const titleInp = document.getElementById("wish-title-input");
    const contentInp = document.getElementById("wish-content-input");
    const envChk = document.getElementById("wish-attach-env");
    const cnt = document.getElementById("wish-title-count");

    if (WISH_STATE.pendingDraft) {
      const d = WISH_STATE.pendingDraft;
      WISH_STATE.pendingDraft = null;
      selectWishCategory(d.category || envCtx.default_category);
      selectWishRealm(d.realm || "both");
      if (titleInp) titleInp.value = d.title || "";
      if (contentInp) contentInp.value = d.content || "";
      if (envChk) envChk.checked = d.attachEnv !== false;
      WISH_STATE.attachments = Array.isArray(d.attachments) ? d.attachments : [];
      if (cnt) cnt.textContent = `${(d.title || "").length} / 120`;
      renderWishAttachments();
      if (STATE.account?.authenticated) {
        WISH_STATE.attachments
          .filter((a) => a.status === "pending_login" && a.localDataUrl)
          .forEach((a) => _uploadSingleWishAttachment(a));
      }
      if ((d.title || "").trim().length >= 2) {
        fetchSimilarWishesNow(d.title.trim());
      }
    } else {
      selectWishCategory(presetCategory || envCtx.default_category || "desktop_overlay");
      selectWishRealm(WISH_STATE.realm || "both");
      if (cnt && titleInp) cnt.textContent = `${titleInp.value.length} / 120`;
      renderWishAttachments();
    }

    const modal = document.getElementById("modal-wish-quick");
    if (modal) modal.hidden = false;
    _setBackgroundInert(true);
    _loadWishUnreadStrip();
    setTimeout(() => titleInp?.focus(), 40);
  }

  async function submitQuickWish(ev) {
    if (ev) ev.preventDefault();
    if (WISH_STATE.submitting) return;

    const titleInp = document.getElementById("wish-title-input");
    const contentInp = document.getElementById("wish-content-input");
    const envChk = document.getElementById("wish-attach-env");
    const btn = document.getElementById("btn-wish-submit");

    const title = String(titleInp?.value || "").trim();
    const content = String(contentInp?.value || "").trim();
    if (title.length < 4) {
      _setWishError("标题至少输入 4 个字，方便社区检索与开发组排期。", titleInp);
      return;
    }
    if (content.length < 8) {
      _setWishError("请补充至少 8 个字的场景说明或问题复现步骤。", contentInp);
      return;
    }
    _setWishError("");

    if (!STATE.account?.authenticated) {
      _redirectToLoginWithWishDraft("注册/登录 15 秒即可提交并接收上线通知与 AI 加油包！");
      return;
    }

    WISH_STATE.submitting = true;
    if (btn) { btn.disabled = true; btn.textContent = "提交中…"; }
    try {
      // 确保所有待上传截图均已成功上传
      for (const att of WISH_STATE.attachments) {
        if (att.status === "ready" && att.url) continue;
        if (att.status === "uploading") {
          _setWishError("有截图仍在上传中，请稍候 1 秒后再提交。");
          return;
        }
        const ok = await _uploadSingleWishAttachment(att);
        if (!ok) {
          if (att.status === "pending_login") {
            _redirectToLoginWithWishDraft("登录状态已过期，请重新登录后提交。");
            return;
          }
          _setWishError(att.error || "部分截图上传失败，请移除或重试后再提交。");
          return;
        }
      }

      const ctx = WISH_STATE.envCtx || {};
      const clientMeta = envChk?.checked
        ? {
            app_version: String(ctx.app_version || "2.7.0"),
            hotfix_version: String(ctx.hotfix_version || "2.7.0.0"),
            realm: String(ctx.realm || STATE.config.realm || "global"),
            client_kind: String(ctx.client_kind || "unknown"),
            active_tab: String(STATE.activeTab || "price"),
          }
        : {};

      const payload = {
        title,
        content,
        category: WISH_STATE.category,
        realm_scope: WISH_STATE.realm,
        client_meta: clientMeta,
        attachments: WISH_STATE.attachments.map((a) => a.url).filter(Boolean).slice(0, 3),
      };

      const res = await apiCall("submit_wish", payload);
      if (res && res.needs_login) {
        _redirectToLoginWithWishDraft(res.error);
        return;
      }
      if (res && res.ok && res.wish) {
        WISH_STATE.lastSubmittedWish = res.wish;
        WISH_STATE.pendingDraft = null;
        WISH_STATE.attachments = [];
        WISH_STATE.similarItems = [];
        if (titleInp) titleInp.value = "";
        if (contentInp) contentInp.value = "";
        renderWishAttachments();
        renderSimilarWishes();

        const shareUrl = `${_getServerBaseUrl()}/?wish=${encodeURIComponent(String(res.wish.id))}`;
        const sumEl = document.getElementById("wish-success-summary");
        const urlInp = document.getElementById("wish-share-url");
        if (sumEl) sumEl.textContent = `#${res.wish.id} · ${res.wish.title || title}`;
        if (urlInp) urlInp.value = shareUrl;
        const formEl = document.getElementById("wish-quick-form");
        const okEl = document.getElementById("wish-success-view");
        if (formEl) formEl.hidden = true;
        if (okEl) okEl.hidden = false;
        toast("许愿已提交成功！");
      } else if (!hasBridge()) {
        const mockWish = { id: 108, title };
        WISH_STATE.lastSubmittedWish = mockWish;
        const shareUrl = `${_getServerBaseUrl()}/?wish=${mockWish.id}`;
        const sumEl = document.getElementById("wish-success-summary");
        const urlInp = document.getElementById("wish-share-url");
        if (sumEl) sumEl.textContent = `#${mockWish.id} · ${mockWish.title}`;
        if (urlInp) urlInp.value = shareUrl;
        const formEl = document.getElementById("wish-quick-form");
        const okEl = document.getElementById("wish-success-view");
        if (formEl) formEl.hidden = true;
        if (okEl) okEl.hidden = false;
        toast("预览模式：模拟提交成功");
      } else {
        _setWishError(res?.error || "提交许愿失败，请稍后重试。");
      }
    } finally {
      WISH_STATE.submitting = false;
      if (btn) { btn.disabled = false; btn.textContent = "提交许愿"; }
    }
  }

  async function copyWishShareLink() {
    const val = document.getElementById("wish-share-url")?.value || "";
    if (!val) return;
    await copyRaw(val, "许愿分享链接");
  }

  function openSubmittedWishOnWeb() {
    const wid = WISH_STATE.lastSubmittedWish?.id || null;
    openWebWishlist(wid);
  }

  function resetQuickWishForAnother() {
    const formEl = document.getElementById("wish-quick-form");
    const okEl = document.getElementById("wish-success-view");
    if (formEl) formEl.hidden = false;
    if (okEl) okEl.hidden = true;
    const cnt = document.getElementById("wish-title-count");
    if (cnt) cnt.textContent = "0 / 120";
    _setWishError("");
    setTimeout(() => document.getElementById("wish-title-input")?.focus(), 30);
  }

  async function refreshAccountNow() {
    const btn = document.getElementById("btn-acc-refresh");
    if (btn) { btn.disabled = true; btn.textContent = "同步中…"; }
    try {
      const res = await apiCall("account_refresh");
      if (res && res.ok) {
        STATE.account = res;
        renderAccountUI();
        toast("已刷新账号与今日 AI 额度");
      } else {
        toast(res?.error || "暂无法刷新账号信息");
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "刷新额度"; }
    }
  }

  async function logoutAccountNow() {
    const res = await apiCall("account_logout");
    STATE.account = res?.account || { authenticated: false, user: null, quota: null };
    STATE.config.auth_username = "";
    STATE.config.auth_token = "";
    renderAccountUI();
    refreshStrategyBoard();
    window.PoE2DesktopCommunity && window.PoE2DesktopCommunity.syncFromHost();
    toast("已退出登录");
  }

  /* ==================== In-App Low-Bandwidth Auto-Updater (v1.3.0) ==================== */
  function renderUpdateUI() {
    const u = STATE.update || {};
    const hasUpd = Boolean(u.update_available);
    const pill = document.getElementById("btn-update-pill");
    const pillTxt = document.getElementById("upd-pill-text");
    if (pill) pill.classList.toggle("has-update", hasUpd);
    if (pillTxt) {
      if (hasUpd) {
        const nextV = u.update_kind === "hotfix" ? u.latest_hotfix : u.latest_core;
        pillTxt.textContent = `更新 v${nextV || ""}`;
      } else {
        pillTxt.textContent = "检查更新";
      }
    }

    const curEl = document.getElementById("upd-cur-ver");
    const latEl = document.getElementById("upd-latest-ver");
    const badgeEl = document.getElementById("upd-kind-badge");
    const logEl = document.getElementById("upd-changelog");
    const applyBtn = document.getElementById("btn-upd-apply");

    if (curEl) {
      const hfPart = u.current_hotfix && u.current_hotfix !== `${u.current_core}.0` ? ` (热更 ${u.current_hotfix})` : "";
      curEl.textContent = `v${u.current_core || "1.3.0"}${hfPart}`;
    }
    if (latEl) {
      if (u.status === "unknown") latEl.textContent = "点击下方检查";
      else if (u.update_kind === "hotfix") latEl.textContent = `v${u.latest_hotfix}`;
      else latEl.textContent = `v${u.latest_core || "1.3.0"}`;
    }
    if (badgeEl) {
      badgeEl.textContent = u.size_label || (hasUpd ? "可立即增量更新" : "已是最新版本");
      badgeEl.className = "pill " + (hasUpd ? "pill-gold" : "pill-emerald");
    }
    if (logEl) {
      const items = Array.isArray(u.changelog) && u.changelog.length
        ? u.changelog
        : ["当前版本已包含最新 1.0 官方白名单过滤、稳帧配置与双区服查价引擎。"];
      logEl.innerHTML = items.map((ln) => `<li>${esc(ln)}</li>`).join("");
    }
    if (applyBtn) {
      applyBtn.hidden = !hasUpd;
      applyBtn.textContent = u.update_kind === "hotfix"
        ? `一键热更新并重启 (${u.size_label || "轻量热更"})`
        : "一键下载新版底座并重启";
    }
    // 顶部醒目客户端更新横幅（全屏与紧凑模式均清晰可见！）
    const banner = document.getElementById("client-update-banner");
    const bTitle = document.getElementById("client-upd-banner-title");
    const bDesc = document.getElementById("client-upd-banner-desc");
    if (banner) {
      const nextV = u.update_kind === "hotfix" ? u.latest_hotfix : u.latest_core;
      const dismissedKey = STATE.dismissedClientUpdateVer || "";
      if (hasUpd && nextV && dismissedKey !== String(nextV)) {
        if (bTitle) {
          bTitle.textContent = u.update_kind === "hotfix"
            ? `发现轻量热更新 v${nextV}（${u.size_label || "秒级更新"}）`
            : `发现桌面悬浮助手新版本 v${nextV}（${u.size_label || "一键原地静默升级"}）`;
        }
        if (bDesc) {
          const firstLog = Array.isArray(u.changelog) && u.changelog.length ? String(u.changelog[0]) : "点击右侧「立即更新」即可自动完成升级并重启生效。";
          bDesc.textContent = firstLog;
        }
        banner.hidden = false;
      } else {
        banner.hidden = true;
      }
    }
  }

  function dismissClientUpdateBanner() {
    const u = STATE.update || {};
    const nextV = u.update_kind === "hotfix" ? u.latest_hotfix : u.latest_core;
    STATE.dismissedClientUpdateVer = String(nextV || "dismissed");
    const b = document.getElementById("client-update-banner");
    if (b) b.hidden = true;
  }

  function applyUpdateFromBanner() {
    openUpdateModal();
    setTimeout(() => applyUpdateNow(), 80);
  }

  function onPatchAlertStatus(info) {
    const banner = document.getElementById("patch-update-banner");
    const ico = document.getElementById("patch-upd-banner-ico");
    const title = document.getElementById("patch-upd-banner-title");
    const desc = document.getElementById("patch-upd-banner-desc");
    const btn = document.getElementById("btn-patch-upd-now");
    if (!banner || !info || typeof info !== "object") return;
    const gameUpd = Boolean(info.game_updated_since_patch || info.state === "game_updated");
    const patchUpd = Boolean(info.patch_update_available);
    const alertSig = gameUpd ? "game_updated" : (patchUpd ? `patch_${info.latest_patch_version || "new"}` : "");
    if (!alertSig || STATE.dismissedPatchAlertSig === alertSig) {
      banner.hidden = true;
      return;
    }
    banner.classList.remove("is-cyan", "is-crimson");
    if (gameUpd) {
      banner.classList.add("is-crimson");
      if (ico) ico.textContent = "⚠️";
      if (title) title.textContent = "《流放之路 2》游戏客户端已更新，旧补丁已被官服覆盖！";
      if (desc) desc.textContent = "请点击右侧「一键重新写入补丁」基于新版游戏索引重新建立备份并恢复补丁。";
      if (btn) btn.textContent = "⚡ 一键重新写入补丁";
    } else {
      banner.classList.add("is-cyan");
      if (ico) ico.textContent = "✨";
      const oldV = info.installed_patch_version ? `v${info.installed_patch_version}` : "早期版本";
      const newV = info.latest_patch_version ? `v${info.latest_patch_version}` : "最新版";
      if (title) title.textContent = `游戏补丁已升级至 ${newV}（游戏内当前为 ${oldV}）`;
      if (desc) desc.textContent = info.patch_update_reason || "内置补丁引擎、词库或规则有新升级，点击一键刷新即可生效。";
      if (btn) btn.textContent = "🔄 一键更新游戏补丁";
    }
    STATE.lastPatchAlertSig = alertSig;
    banner.hidden = false;
  }

  function dismissPatchUpdateBanner() {
    STATE.dismissedPatchAlertSig = STATE.lastPatchAlertSig || "dismissed";
    const b = document.getElementById("patch-update-banner");
    if (b) b.hidden = true;
  }

  async function quickUpdatePatchFromBanner() {
    jumpToPricePatch();
    try {
      await refreshPatches();
    } catch {}
    setTimeout(() => applyPricePatchNow(), 120);
  }

  function openUpdateModal() {
    WISH_STATE.lastTriggerEl = document.activeElement;
    closeModals(true);
    const err = document.getElementById("upd-err");
    if (err) { err.hidden = true; err.textContent = ""; }
    const pw = document.getElementById("upd-progress-wrap");
    if (pw) pw.hidden = true;
    renderUpdateUI();
    const m = document.getElementById("modal-update");
    if (m) {
      m.hidden = false;
      _setBackgroundInert(true);
    }
    if (!STATE.update || STATE.update.status === "unknown") {
      checkUpdateNow();
    }
  }

  async function checkUpdateNow() {
    const btn = document.getElementById("btn-upd-check");
    const err = document.getElementById("upd-err");
    if (err) err.hidden = true;
    if (btn) { btn.disabled = true; btn.textContent = "检查中…"; }
    try {
      const res = await apiCall("check_update", true);
      if (res && res.ok) {
        STATE.update = res;
        renderUpdateUI();
        toast(res.update_available ? `发现新版本：${res.size_label}` : "当前已是最新版本！");
      } else {
        if (err) { err.textContent = res?.error || "检查更新失败"; err.hidden = false; }
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "重新检查更新"; }
    }
  }

  function onUpdateProgress(info) {
    const pw = document.getElementById("upd-progress-wrap");
    const fill = document.getElementById("upd-progress-fill");
    const txt = document.getElementById("upd-progress-text");
    const pctEl = document.getElementById("upd-progress-pct");
    if (pw) pw.hidden = false;
    const pct = Math.max(0, Math.min(100, Number(info?.pct || 0)));
    if (fill) fill.style.width = `${pct}%`;
    if (pctEl) pctEl.textContent = `${pct}%`;
    if (txt && info?.text) txt.textContent = info.text;
  }

  async function applyUpdateNow() {
    const btn = document.getElementById("btn-upd-apply");
    const chkBtn = document.getElementById("btn-upd-check");
    const err = document.getElementById("upd-err");
    if (err) err.hidden = true;
    const origBtnText = btn ? btn.textContent : "立即更新";
    if (btn) { btn.disabled = true; btn.textContent = "更新中…"; }
    if (chkBtn) chkBtn.disabled = true;
    onUpdateProgress({ pct: 6, text: "正在连接更新节点…" });
    let isRestarting = false;
    try {
      const res = await apiCall("apply_update");
      if (res && res.ok) {
        isRestarting = Boolean(res.restarting);
        onUpdateProgress({ pct: 100, text: res.message || "更新完成，正在重启…" });
        toast(res.message || "更新成功！");
      } else {
        if (err) { err.textContent = res?.error || "应用更新失败"; err.hidden = false; }
      }
    } finally {
      if (!isRestarting) {
        if (btn) { btn.disabled = false; btn.textContent = origBtnText; }
        if (chkBtn) chkBtn.disabled = false;
      }
    }
  }

  function syncCnGuideUi() {
    const isAdmin = Boolean(STATE.hotkeys?.uipi?.is_admin);
    const chip = document.getElementById("cn-banner-admin-chip");
    const btnAdm = document.getElementById("btn-cn-banner-admin");
    if (chip) {
      if (isAdmin) {
        chip.textContent = "✓ ① 已以管理员身份运行（热键畅通）";
        chip.className = "cn-step-chip ok";
      } else {
        chip.textContent = "① 请以管理员身份运行（WeGame 提权游戏否则会拦截 Ctrl+D）";
        chip.className = "cn-step-chip warn";
      }
    }
    if (btnAdm) btnAdm.hidden = isAdmin;

    const mState = document.getElementById("cn-modal-admin-state");
    const mStep = document.getElementById("cn-modal-step-admin");
    const mBtn = document.getElementById("btn-cn-modal-admin");
    const mChk = document.getElementById("cn-modal-auto-admin");
    if (mState) {
      mState.textContent = isAdmin ? "✓ 已以管理员身份运行" : "当前未以管理员运行";
      mState.className = isAdmin ? "pill pill-emerald" : "pill pill-crimson";
    }
    if (mStep) {
      mStep.className = "cn-guide-step " + (isAdmin ? "is-ok" : "is-warn");
    }
    if (mBtn) mBtn.hidden = isAdmin;
    if (mChk) mChk.checked = Boolean(STATE.config.auto_elevate_admin);
  }

  function openCnGuideModal() {
    syncCnGuideUi();
    const el = document.getElementById("modal-cn-guide");
    if (el) el.hidden = false;
  }

  function closeCnGuideModal() {
    const el = document.getElementById("modal-cn-guide");
    if (el) el.hidden = true;
  }

  async function quickSwitchAltD() {
    const cur = Object.assign({}, STATE.config.hotkeys || {});
    cur.price_check = "Alt+D";
    cur.compare_gear = "Alt+W";
    const res = await apiCall("update_hotkeys", cur);
    if (res && res.ok) {
      STATE.config.hotkeys = cur;
      if (res.diagnostics) {
        STATE.hotkeys = res.diagnostics;
        renderHotkeyDiagnostics();
      }
      toast("已一键切换查价快捷键为 Alt+D（与官方 AI 助手 0 冲突）");
      closeCnGuideModal();
    } else {
      toast(res?.error || "改键失败，请在设置页手动调整");
    }
  }

  function initOfficialAiBanner() {
    const el = document.getElementById("official-ai-banner");
    if (!el) return;
    syncCnGuideUi();
    const isAdmin = Boolean(STATE.hotkeys?.uipi?.is_admin);
    try {
      // 仅当已以管理员运行且用户主动收起过横幅时保持隐藏；未提权时始终可见防止快捷键失效踩坑
      if (isAdmin && localStorage.getItem("poe2lab_dismiss_ai_notice_v2") === "1") {
        el.hidden = true;
      }
    } catch {}
  }

  function dismissOfficialAiBanner() {
    const el = document.getElementById("official-ai-banner");
    if (el) el.hidden = true;
    try { localStorage.setItem("poe2lab_dismiss_ai_notice_v2", "1"); } catch {}
  }

  /* ==================== v1.5.0 多档切换、一键传送、截图识装、HUD 收益账本 & 双轨仓库估值 ==================== */
  async function selectMainTier(idx) {
    const res = STATE.lastPriceRes;
    const matrix = res && Array.isArray(res.tier_matrix) ? res.tier_matrix : [];
    const row = matrix[idx];
    if (!row) return;
    if (row.queried && row.trade) {
      STATE.lastPriceRes.trade = { ...row.trade, active_tier_key: row.key };
      onPriceResult(STATE.lastPriceRes);
      return;
    }
    toast(`正在按需查询「${row.title}」…`);
    const resp = await apiCall("price_check_filtered_mods", res.parsed, row.filters || [], row.dps_min ?? null);
    if (resp && resp.trade) {
      row.queried = true;
      row.trade = resp.trade;
      row.listings = resp.trade.listings || [];
      row.total = resp.trade.total || 0;
      row.summary = resp.trade.summary || {};
      const sm = row.summary;
      const medD = Number(sm.fair_median_div || sm.median_div || 0);
      const medE = Number(sm.fair_median_ex || sm.median_ex || 0);
      row.status_text = row.listings.length ? (medD >= 0.2 ? `${medD.toFixed(2)} D` : `${Math.round(medE)} E`) : "0 件";
      STATE.lastPriceRes.trade = { ...resp.trade, active_tier_key: row.key };
      onPriceResult(STATE.lastPriceRes);
    }
  }

  async function travelBuyMain(idx) {
    const tr = STATE.lastPriceRes && STATE.lastPriceRes.trade;
    const item = tr && Array.isArray(tr.listings) ? tr.listings[idx] : null;
    if (!item) return;
    const realm = STATE.lastPriceRes?.realm || STATE.config.realm || "global";
    const resp = await apiCall(
      "travel_to_hideout",
      realm,
      item.hideout_token || "",
      item.whisper_token || "",
      item.whisper || "",
      tr.portal_url || "",
    );
    if (resp && resp.ok) {
      toast(resp.message || "已触发游戏内传送！");
    } else if (resp) {
      toast(resp.error || "传送未完成");
      if (resp.needs_portal && resp.portal_url) openUrl(resp.portal_url);
    }
  }

  async function startSnipAppraise() {
    await apiCall("start_snip_capture");
  }

  async function pasteScreenshotAppraise(preferAi = true) {
    onPriceLoading({ mode: "snip" });
    const res = await apiCall("appraise_clipboard_image", Boolean(preferAi));
    if (res && res.ok) {
      onPriceResult(res);
      toast("🤖 AI 视觉识装 + 1.0 库核验查价完成！");
    } else {
      onPriceResult(res || { ok: false, error: "剪贴板未检测到装备截图" });
    }
  }

  function onUploadScreenshot(inputEl) {
    const file = inputEl && inputEl.files && inputEl.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = async () => {
      onPriceLoading({ mode: "snip" });
      const res = await apiCall("appraise_screenshot_data", String(reader.result || ""), true);
      if (res && res.ok) {
        onPriceResult(res);
        toast("🤖 AI 视觉识装 + 1.0 库核验查价完成！");
      } else {
        onPriceResult(res || { ok: false, error: "截图识装失败" });
      }
      inputEl.value = "";
    };
    reader.readAsDataURL(file);
  }

  async function triggerGroundScanNow() {
    await apiCall("trigger_ground_scan");
  }

  // 支持在主控台直接按 Ctrl+V 粘贴装备截图（或在许愿弹窗内直接粘贴反馈截图）
  document.addEventListener("paste", (ev) => {
    const wishModal = document.getElementById("modal-wish-quick");
    if (wishModal && !wishModal.hidden) {
      handleWishPasteEvent(ev);
      return;
    }
    if (STATE.activeTab !== "price") return;
    const items = ev.clipboardData && ev.clipboardData.items;
    if (!items) return;
    for (const it of items) {
      if (it.type && it.type.startsWith("image/")) {
        const blob = it.getAsFile();
        if (!blob) continue;
        ev.preventDefault();
        const reader = new FileReader();
        reader.onload = async () => {
          onPriceLoading({ mode: "snip" });
          const res = await apiCall("appraise_screenshot_data", String(reader.result || ""), true);
          if (res && res.ok) onPriceResult(res);
          else onPriceResult(res || { ok: false, error: "粘贴截图识装失败" });
        };
        reader.readAsDataURL(blob);
        break;
      }
    }
  });

  function renderFarmingAndHud(ledger, hudState) {
    if (ledger) STATE.farming = ledger;
    const l = STATE.farming || {};
    const sel = document.getElementById("farm-strat-sel");
    if (sel && Array.isArray(l.strategies)) {
      const curId = l.active_strategy?.id || STATE.config.active_strategy_id || "breach_juiced";
      sel.innerHTML = l.strategies.map((s) => `<option value="${esc(s.id)}" ${s.id === curId ? "selected" : ""}>${esc(s.name)}（${s.cost_ex}E/图）</option>`).join("");
    }
    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    setTxt("farm-cost-val", `-${Number(l.total_cost_div || 0).toFixed(2)} D (${Math.round(l.total_cost_ex || 0)}E)`);
    setTxt("farm-gross-val", `+${Number(l.gross_div || 0).toFixed(2)} D`);
    const nd = Number(l.net_div || 0);
    setTxt("farm-net-val", `${nd >= 0 ? "+" : ""}${nd.toFixed(2)} D`);
    const dhr = Number(l.div_per_hour || 0);
    setTxt("farm-dhr-val", `${dhr >= 0 ? "+" : ""}${dhr.toFixed(2)} D/h`);

    if (hudState) {
      const vis = Boolean(hudState.visible);
      const locked = Boolean(hudState.locked);
      const pill = document.getElementById("hud-ctrl-state");
      if (pill) {
        pill.textContent = vis ? (locked ? "运行中 · 🔒已穿透" : "运行中 · 可拖动") : "未开启";
        pill.className = "pill " + (vis ? "pill-emerald" : "pill-cyan");
      }
      const btnT = document.getElementById("btn-hud-toggle");
      if (btnT) btnT.textContent = vis ? "隐藏透明刷图 HUD (Alt+M)" : "打开透明刷图 HUD (Alt+M)";
      const op = Math.round(Number(hudState.opacity ?? STATE.config.hud_opacity ?? 0.84) * 100);
      const sl = document.getElementById("hud-op-slider");
      if (sl) sl.value = String(op);
      setTxt("hud-op-lbl", `${op}%`);
      const hf = hudState.fields || STATE.config.hud_fields || {};
      document.querySelectorAll("#hud-fields-checks input[data-hf]").forEach((cb) => {
        cb.checked = hf[cb.dataset.hf] !== false;
      });
    }
  }

  async function toggleFloatingHud() {
    const cur = await apiCall("get_hud_state");
    const nextVis = !(cur && cur.visible);
    await apiCall("set_hud_visible", nextVis);
    const st = await apiCall("get_hud_state");
    if (st) renderFarmingAndHud(st.ledger, st);
    toast(nextVis ? "透明刷图收益 HUD 已开启！拖动顶栏可放到任意位置，点🔒可开启鼠标穿透。" : "已隐藏透明刷图 HUD");
  }

  async function toggleHudLockFromMain() {
    const cur = await apiCall("get_hud_state");
    const st = await apiCall("set_hud_locked", !(cur && cur.locked));
    if (st) renderFarmingAndHud(st.ledger, st);
    toast(st?.locked ? "已开启鼠标穿透锁定（按 Alt+L 解锁拖动）" : "已解锁刷图 HUD，可直接拖动位置");
  }

  async function toggleHudLayoutFromMain() {
    const cur = await apiCall("get_hud_state");
    const next = cur && cur.layout === "vertical" ? "horizontal" : "vertical";
    const st = await apiCall("update_hud_settings", { hud_layout: next });
    if (st) renderFarmingAndHud(st.ledger, st);
  }

  async function onHudOpacityInput(val) {
    const pct = Math.max(30, Math.min(95, Number(val) || 84));
    const lbl = document.getElementById("hud-op-lbl");
    if (lbl) lbl.textContent = `${pct}%`;
    await apiCall("update_hud_settings", { hud_opacity: Number((pct / 100).toFixed(2)) });
  }

  async function onToggleHudField(cb) {
    const key = cb?.dataset?.hf;
    if (!key) return;
    const cur = Object.assign({}, STATE.config.hud_fields || {});
    cur[key] = Boolean(cb.checked);
    STATE.config.hud_fields = cur;
    const st = await apiCall("update_hud_settings", { hud_fields: cur });
    if (st) renderFarmingAndHud(st.ledger, st);
  }

  async function onChangeFarmingStrategy(sid) {
    const st = await apiCall("farming_set_strategy", sid, null, "");
    if (st) renderFarmingAndHud(st.ledger, st);
    toast("已切换刷图单图成本策略");
  }

  async function addCustomStrategy() {
    const name = window.prompt("输入自定义刷图策略名（如：T16 迷雾满油）：", "自定义高油策略");
    if (!name || !name.trim()) return;
    const costStr = window.prompt("每张图平均投入成本（崇高石 E）：", "40");
    const cost = Math.max(0, Number(costStr || 0));
    const st = await apiCall("farming_set_strategy", `custom_${Date.now()}`, cost, name.trim());
    if (st) renderFarmingAndHud(st.ledger, st);
    toast(`已添加策略「${name.trim()}」(${cost}E/图)`);
  }

  async function quickAddLoot(label, exVal, divVal) {
    const st = await apiCall("farming_add_loot", label, exVal, divVal, "main_quick");
    if (st) renderFarmingAndHud(st.ledger, st);
    toast(`已记入收益：${label}`);
  }

  async function resetFarmingSession() {
    const st = await apiCall("farming_reset_session");
    if (st) renderFarmingAndHud(st.ledger, st);
    toast("已重置本轮刷图账本");
  }

  function renderStash(ov) {
    if (!ov) return;
    STATE.stash = ov;
    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    setTxt("stash-tot-div", `${Number(ov.total_divine || 0).toFixed(2)} D`);
    setTxt("stash-tot-ex", `${Math.round(ov.total_exalted || 0)} E`);
    setTxt("stash-tot-cnt", `${ov.tab_count || 0} 页 / ${ov.total_items || 0} 件`);
    const alerts = ov.alerts || [];
    setTxt("stash-alert-cnt", `${alerts.length} 条`);
    setTxt("stash-sync-time", ov.last_public_sync || ov.last_visual_scan || "未同步");

    const acctInp = document.getElementById("stash-acct-inp");
    if (acctInp && !acctInp.value) {
      acctInp.value = STATE.config.realm === "cn" ? (STATE.config.account_name_cn || "") : (STATE.config.account_name_global || "");
    }

    const aRoot = document.getElementById("stash-alerts-root");
    if (aRoot) {
      aRoot.innerHTML = alerts.length
        ? `<div class="card" style="border-color:rgba(214,69,80,.45)">
            <div class="card-title"><span style="color:var(--crimson-bright)">⚠️ 低价防被秒 / 滞销调价预警 (${alerts.length})</span></div>
            <div class="stack" style="gap:4px;max-height:110px;overflow-y:auto">
              ${alerts.slice(0, 8).map((a) => `<div style="font-size:12px"><span class="pill pill-gold" style="margin-right:6px">${esc(a.tab)}</span><strong>${esc(a.item)}</strong> <span class="muted">${esc(a.detail)}</span></div>`).join("")}
            </div>
          </div>`
        : "";
    }

    const tabs = ov.tabs || [];
    const tRoot = document.getElementById("stash-tabs-root");
    if (tRoot) {
      tRoot.innerHTML = tabs.length
        ? tabs.map((tb) => `
            <details style="padding:8px 10px;border-radius:8px;background:var(--bg-obsidian);border:1px solid var(--border-subtle)">
              <summary style="cursor:pointer;display:flex;justify-content:space-between;align-items:center;gap:6px;font-size:12.5px">
                <div>
                  <strong style="color:var(--gold-bright)">${esc(tb.tab_name)}</strong>
                  <span class="pill ${tb.source === "public_trade2" ? "pill-cyan" : "pill-gold"}" style="margin-left:5px;font-size:10px">${tb.source === "public_trade2" ? "公开页" : (tb.source === "ai_vision_db" ? "🤖 AI 视觉+库核验" : "视觉快照")}</span>
                  <span class="dim" style="font-size:11px;margin-left:4px">${tb.item_count} 件</span>
                </div>
                <div class="row" style="gap:6px">
                  <strong class="mono" style="color:var(--emerald)">${Number(tb.total_divine || 0).toFixed(2)} D</strong>
                  <button type="button" class="btn btn-ghost btn-sm" style="padding:1px 6px;font-size:10.5px" onclick="event.stopPropagation();PoE2OverlayUI.setDumpBase('${esc(tb.tab_key)}')">设开刷基准</button>
                  <button type="button" class="btn btn-cyan btn-sm" style="padding:1px 6px;font-size:10.5px" onclick="event.stopPropagation();PoE2OverlayUI.settleDump('${esc(tb.tab_key)}')">结算增幅</button>
                  <button type="button" class="btn btn-ghost btn-sm" style="padding:1px 5px;font-size:10.5px" onclick="event.stopPropagation();PoE2OverlayUI.deleteStashTabNow('${esc(tb.tab_key)}')">✕</button>
                </div>
              </summary>
              <table class="data-table" style="margin-top:8px">
                <thead><tr><th>物品</th><th>数量</th><th>总值</th><th>状态/预警</th></tr></thead>
                <tbody>
                  ${(tb.items || []).slice(0, 25).map((it) => `
                    <tr>
                      <td>${esc(it.name_cn || it.name)}</td>
                      <td class="mono">×${it.stack || 1}</td>
                      <td class="mono" style="color:var(--gold-bright)">${Number(it.total_divine || 0).toFixed(2)} D</td>
                      <td class="dim" style="font-size:11px">${esc(it.alert || it.listed_price || it.source || "")}</td>
                    </tr>`).join("")}
                </tbody>
              </table>
            </details>`).join("")
        : `<div class="dim" style="font-size:12px;padding:18px;text-align:center">暂无仓库数据。请在上方输入账号拉取公开仓库页，或在游戏内打开私人通货/倾倒页后按 <kbd>Alt+V</kbd> 扫描！</div>`;
    }

    const hist = ov.history || [];
    const hBars = document.getElementById("stash-hist-bars");
    if (hBars) {
      if (hist.length) {
        const mx = Math.max(1, ...hist.map((h) => Number(h.total_divine || 0)));
        hBars.innerHTML = hist.map((h) => {
          const hh = Math.max(10, Math.round((Number(h.total_divine || 0) / mx) * 56));
          return `<div class="pace-bar" style="height:${hh}px" title="${esc(h.at)} · ${h.total_divine} D"></div>`;
        }).join("");
      } else {
        hBars.innerHTML = `<div class="dim" style="font-size:11.5px">同步仓库后将自动绘制你的净资产增长曲线</div>`;
      }
    }

    const topRoot = document.getElementById("stash-top-items-root");
    const tops = ov.top_items || [];
    if (topRoot) {
      topRoot.innerHTML = tops.length
        ? `<table class="data-table"><thead><tr><th>单品</th><th>仓页</th><th>数量</th><th>总值</th></tr></thead><tbody>
            ${tops.map((it) => `<tr><td><strong>${esc(it.name_cn || it.name)}</strong></td><td class="dim">${esc(it.tab_name)}</td><td class="mono">×${it.stack || 1}</td><td class="mono" style="color:var(--gold-bright)">${Number(it.total_divine || 0).toFixed(2)} D</td></tr>`).join("")}
          </tbody></table>`
        : `<div class="dim" style="font-size:12px;text-align:center;padding:12px">等待仓库盘点数据…</div>`;
    }
  }

  async function refreshStash() {
    const ov = await apiCall("get_stash_overview");
    if (ov) renderStash(ov);
  }

  async function syncPublicStashNow() {
    const inp = document.getElementById("stash-acct-inp");
    const btn = document.getElementById("btn-stash-pub");
    const acct = (inp?.value || "").trim();
    if (!acct) { toast("请先输入你的游戏账号名（如 ExileName#1234）"); return; }
    if (btn) { btn.disabled = true; btn.textContent = "拉取中…"; }
    try {
      const res = await apiCall("sync_public_stash", acct, STATE.config.realm || "global");
      if (res && res.ok) {
        renderStash(res.overview);
        toast(res.message || "公开仓库同步完成！");
      } else {
        toast(res?.error || "公开仓库同步失败");
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "拉取公开仓库"; }
    }
  }

  async function scanPrivateStashNow() {
    const inp = document.getElementById("stash-vis-name");
    const btn = document.getElementById("btn-stash-vis");
    const tname = (inp?.value || "通货/倾倒页").trim();
    if (btn) { btn.disabled = true; btn.textContent = "🤖 AI 识图中…"; }
    try {
      const res = await apiCall("scan_private_stash_visual", tname);
      if (res && res.ok) {
        renderStash(res.overview);
        toast(res.message || "AI 仓库估值扫描完成！");
      } else {
        toast(res?.error || "仓库 AI 扫描失败");
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "🤖 AI 扫描当前仓页"; }
    }
  }

  async function deleteStashTabNow(key) {
    const res = await apiCall("delete_stash_tab", key);
    if (res && res.ok) renderStash(res.overview);
  }

  async function setDumpBase(key) {
    const res = await apiCall("farming_set_dump_baseline", key);
    toast(res?.ok ? res.message : (res?.error || "设置失败"));
  }

  async function settleDump(key) {
    const res = await apiCall("farming_settle_dump_delta", key);
    if (res && res.ok) {
      toast(`已将倾倒页净增 +${Number(res.delta_divine || 0).toFixed(2)} D 计入本轮刷图收益！`);
    } else {
      toast(res?.error || "结算未完成");
    }
  }

  /* ==================== v1.5.1 Cloud Sync / Quick AI Craft / Strategy Board / Alerts / Battle Reports ==================== */
  function openRegisterPortal() {
    apiCall("open_account_register");
    toast("已在浏览器打开 15 秒免费注册页！");
  }

  async function cloudPushNow() {
    const btn = document.getElementById("btn-cloud-push");
    if (btn) { btn.disabled = true; btn.textContent = "备份中…"; }
    try {
      const res = await apiCall("cloud_sync_push");
      if (res && res.ok) {
        STATE.config.cloud_last_sync = res.synced_at || "";
        renderAccountUI();
        toast(res.message || "云端备份成功！");
      } else {
        toast(res?.error || "云端备份失败");
        if (res?.needs_login) openAccountModal();
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "☁️ 备份上传"; }
    }
  }

  async function cloudPullNow() {
    const btn = document.getElementById("btn-cloud-pull");
    if (btn) { btn.disabled = true; btn.textContent = "拉取中…"; }
    try {
      const res = await apiCall("cloud_sync_pull");
      if (res && res.ok) {
        onCloudVaultSynced(res);
        toast(res.message || "云端同步完成！");
      } else {
        toast(res?.error || "拉取云端数据失败");
        if (res?.needs_login) openAccountModal();
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "☁️ 拉取同步"; }
    }
  }

  function onCloudVaultSynced(res) {
    if (!res) return;
    if (res.config) {
      STATE.config = Object.assign(STATE.config, res.config);
      if (res.config.price_patch_options) {
        _applyPricePatchFormOpts(res.config.price_patch_options, false);
      } else if (res.config.price_patch_options?.custom_rules) {
        PP_CUSTOM.rules = _cloneCustomRules(res.config.price_patch_options.custom_rules);
        renderPatchCustomizer();
      }
    }
    if (res.auto_sync) renderAutoSyncState(res.auto_sync);
    renderPatchSyncMeta({
      local_saved: true,
      cloud_synced: true,
      cloud_syncing: false,
      logged_in: true,
      cloud_last_sync: res.synced_at || STATE.config.cloud_last_sync || "",
    });
    if (res.stash) renderStash(res.stash);
    if (res.farming) renderFarmingAndHud(res.farming, null);
    if (res.vision_quota) STATE.visionQuota = res.vision_quota;
    renderCampaign();
    hydrateWaystoneRegexState(false);
    renderRegexBuilder();
    renderPriceAlerts();
    renderAccountUI();
    refreshStrategyBoard();
    window.PoE2CustomPrices && window.PoE2CustomPrices.syncFromHost();
    window.PoE2DesktopCommunity && window.PoE2DesktopCommunity.syncFromHost();
  }

  async function syncCloudFilterNow() {
    const btn = document.getElementById("btn-pf-cloud");
    if (btn) { btn.disabled = true; btn.textContent = "☁️ 同步中…"; }
    try {
      const res = await apiCall("cloud_sync_filter");
      if (res && res.ok) {
        if (res.patches) renderPatchesOverview(res.patches);
        toast(res.message || "已同步网页端过滤并直装进游戏！");
      } else {
        toast(res?.error || "同步网页过滤失败");
        if (res?.needs_login) openAccountModal();
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "☁️ 同步网页云端过滤"; }
    }
  }

  function fmtInlineMd(s) {
    return esc(s || "").replace(/\*\*([^*]+)\*\*/g, "<strong style='color:var(--gold-bright)'>$1</strong>").replace(/\n/g, "<br/>");
  }

  async function askMainQuickCraft() {
    const res = STATE.lastPriceRes;
    const raw = res?.raw_text || res?.ocr_meta?.reconstructed_text || "";
    const slot = document.getElementById("main-ai-craft-slot");
    const btn = document.getElementById("btn-main-ai-craft");
    if (!slot || !raw) { toast("请先查价一件装备再问 AI 做装"); return; }
    if (btn) { btn.disabled = true; btn.textContent = "🤖 AI 诊断中…"; }
    slot.innerHTML = `<div style="padding:10px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(92,199,191,.07);font-size:12px;color:var(--cyan-bright)">🤖 正在结合 1.0 词缀库与当前市价测算最优工艺步骤与止损线（约 5 秒）…</div>`;
    try {
      const sm = res?.trade?.summary || {};
      const mktSummary = sm.fair_median_div ? `同款中位价 ${sm.fair_median_div}D (${sm.fair_median_ex}E)，共 ${res.trade.total || 0} 件` : "";
      const resp = await apiCall("ask_quick_craft", raw, mktSummary, "");
      if (resp && resp.ok) {
        const upg = resp.upgrade_tip
          ? `<div class="row-between" style="margin-top:8px;padding:6px 9px;border-radius:6px;background:rgba(216,168,90,.13);border:1px solid rgba(216,168,90,.4);font-size:11.5px;color:#FDE68A"><span>${esc(resp.upgrade_tip)}</span><button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.openAccountModal()">登录 / 注册解锁 ↗</button></div>`
          : (resp.conversation_id ? `<div style="margin-top:6px;font-size:11px;color:var(--emerald)">✓ 已自动同步到网页端历史对话，随时可去网页继续追问！</div>` : "");
        slot.innerHTML = `
          <div style="padding:10px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(16,24,30,.92);font-size:12.5px;line-height:1.68">
            <div class="row-between" style="margin-bottom:5px">
              <strong style="color:var(--cyan-bright)">🤖 1.0 浮窗 AI 做装与止损建议</strong>
              <span class="pill pill-gold mono">${esc(resp.billing?.model_name || "MidCode")}</span>
            </div>
            <div>${fmtInlineMd(resp.advice)}</div>
            ${upg}
          </div>`;
      } else {
        slot.innerHTML = `
          <div style="padding:10px 12px;border-bottom:1px solid var(--border-subtle);background:rgba(245,158,11,.09);font-size:12px;color:#FDE68A">
            <div class="row-between" style="gap:8px;flex-wrap:wrap">
              <span>${esc(resp?.error || "AI 诊断未完成")}</span>
              ${resp?.needs_login ? `<button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.openAccountModal()">15秒免费登录/注册解锁 20 次/天</button>` : ""}
            </div>
          </div>`;
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "🤖 浮窗 AI 问做装"; }
    }
  }

  async function shareCurrentItemLink() {
    const res = STATE.lastPriceRes;
    if (!res || !res.parsed) { toast("请先查价一件装备"); return; }
    const p = res.parsed;
    const sm = res.trade?.summary || {};
    const mq = res.market_quote;
    const priceTxt = mq ? `${Number(mq.unit_divine).toFixed(2)} D (${Number(mq.unit_exalted).toFixed(1)}E)` : (sm.fair_median_div ? `在售中位价 ${sm.fair_median_div} D (${sm.fair_median_ex}E)` : "实时集市估价");
    const modsMd = [...(p.implicits || []), ...(p.explicits || [])].map((m) => `- ${m.tier_badge ? `**[${m.tier_badge}]** ` : ""}${m.zh || m.raw}`).join("\n");
    const md = `## ${p.name || p.base_type}\n- **底材 / 稀有度**：${p.base_type || "—"} · ${p.rarity || "稀有"}${p.ilvl ? ` · 物等 iLvl ${p.ilvl}` : ""}\n- **实时估值**：${priceTxt}\n\n### 核心词缀\n${modsMd || "- (无显性词缀)"}\n\n---\n> 由「[流放实验室桌面悬浮助手](https://poe2lab.cc/?desktop=1)」一键生成`;
    const resp = await apiCall("create_share_card", `[鉴宝] ${p.name || p.base_type} (${priceTxt})`, "item", md, ["装备鉴宝", p.rarity || "稀有", "1.0"]);
    if (resp && resp.ok) {
      toast(`在线鉴宝短链已复制：${resp.url}`);
    } else {
      toast(resp?.error || "生成短链失败");
      if (resp?.needs_login) openAccountModal();
    }
  }

  async function copyFarmingBattleReport() {
    const l = STATE.farming || {};
    const m = STATE.maps || {};
    const W = 780;
    const H = 380;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");

    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#0B0912");
    bg.addColorStop(1, "#181326");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = "rgba(216,168,90,0.62)";
    ctx.lineWidth = 2.5;
    ctx.strokeRect(16, 16, W - 32, H - 32);

    const who = STATE.account?.authenticated && STATE.account?.user?.username
      ? `流放者 ${STATE.account.user.username} · PoE2 1.0 异界搬砖战报`
      : "流放实验室桌面悬浮助手 · PoE2 1.0 异界搬砖战报";
    ctx.fillStyle = "#D8A85A";
    ctx.font = '700 14px "Microsoft YaHei", sans-serif';
    ctx.fillText(who, 38, 52);

    ctx.fillStyle = "#FAF4E8";
    ctx.font = '800 28px "Microsoft YaHei", sans-serif';
    ctx.fillText(String(l.active_strategy?.name || "异界刷图策略"), 38, 96);

    const dhr = Number(l.div_per_hour || 0);
    ctx.fillStyle = dhr >= 0 ? "#4ADE80" : "#FB7185";
    ctx.font = '800 44px Consolas, monospace';
    ctx.fillText(`${dhr >= 0 ? "+" : ""}${dhr.toFixed(2)} D / 小时`, 38, 162);

    const kpis = [
      ["本轮刷图数", `${l.session_runs || 0} 张`],
      ["净收益", `${Number(l.net_div || 0) >= 0 ? "+" : ""}${Number(l.net_div || 0).toFixed(2)} D`],
      ["总投入成本", `-${Number(l.total_cost_div || 0).toFixed(2)} D`],
      ["均图耗时", `${fmtDur(m.avg_sec || 0)}`],
    ];
    kpis.forEach(([lbl, val], idx) => {
      const bx = 38 + idx * 178;
      ctx.fillStyle = "rgba(255,255,255,0.045)";
      ctx.fillRect(bx, 200, 166, 94);
      ctx.strokeStyle = "rgba(216,168,90,0.28)";
      ctx.lineWidth = 1;
      ctx.strokeRect(bx, 200, 166, 94);
      ctx.fillStyle = "#A69D90";
      ctx.font = '600 13px "Microsoft YaHei", sans-serif';
      ctx.fillText(lbl, bx + 14, 230);
      ctx.fillStyle = "#F7D896";
      ctx.font = '700 22px Consolas, monospace';
      ctx.fillText(val, bx + 14, 270);
    });

    ctx.fillStyle = "#8D859B";
    ctx.font = '500 12px "Microsoft YaHei", sans-serif';
    ctx.fillText("由「流放实验室 · https://poe2lab.cc/?desktop=1」免费桌面悬浮助手实时记录", 38, H - 30);

    const dataUrl = canvas.toDataURL("image/png");
    const cp = await apiCall("copy_image_to_clipboard", dataUrl);
    if (cp && cp.ok) {
      toast(cp.message || "高清刷图战报图已复制到剪贴板！去 QQ 群按 Ctrl+V 直接发图！");
    } else {
      await apiCall("save_poster_png", dataUrl, "farming_report");
      toast("刷图战报图已保存到桌面 PoE2Lab_Posters");
    }
  }

  async function shareFarmingReportLink() {
    const l = STATE.farming || {};
    const m = STATE.maps || {};
    const strat = l.active_strategy?.name || "异界刷图策略";
    const md = `## 🏆 PoE2 1.0 异界刷图实测战报：${strat}\n- **实时时薪**：**${Number(l.div_per_hour || 0).toFixed(2)} D / 小时**\n- **本轮图数**：${l.session_runs || 0} 张（均耗 ${fmtDur(m.avg_sec || 0)}）\n- **总投入 / 总产出 / 净赚**：-${Number(l.total_cost_div || 0).toFixed(2)} D / +${Number(l.gross_div || 0).toFixed(2)} D / **${Number(l.net_div || 0).toFixed(2)} D**\n\n> 记录工具：[流放实验室桌面悬浮助手 (poe2lab.cc/?desktop=1)](https://poe2lab.cc/?desktop=1)`;
    const resp = await apiCall("create_share_card", `[战报] ${strat} 实测 ${Number(l.div_per_hour || 0).toFixed(2)} D/h`, "farming", md, ["刷图战报", "搬砖收益", "1.0"]);
    if (resp && resp.ok) {
      toast(`在线刷图战报短链已复制：${resp.url}`);
    } else {
      toast(resp?.error || "生成战报短链失败");
      if (resp?.needs_login) openAccountModal();
    }
  }

  async function refreshStrategyBoard() {
    const root = document.getElementById("strategy-board-root");
    const badge = document.getElementById("strat-board-badge");
    if (!root) return;
    const res = await apiCall("get_strategy_board", STATE.config.realm || "global");
    if (!res || !res.ok) {
      root.innerHTML = `<div class="dim" style="font-size:12px">暂无法拉取全服搬砖时薪榜，请检查网络连接。</div>`;
      return;
    }
    const list = res.strategies || [];
    if (badge) badge.textContent = `${res.realm === "cn" ? "国服" : "国际服"} · 共 ${res.total_strategies || list.length} 套策略`;
    let html = `<table class="data-table"><thead><tr><th>排名 / 策略</th><th>实测时薪</th><th>单图成本</th><th>来源样本</th><th>操作</th></tr></thead><tbody>`;
    html += list.map((s, idx) => `
      <tr title="${esc(s.setup_tip || "")}">
        <td>
          <span class="pill ${idx < 2 ? "pill-gold" : "pill-cyan"}" style="margin-right:5px;font-size:10px">#${idx + 1} ${esc(s.tier || "")}</span>
          <strong>${esc(s.strategy_name)}</strong>
          <div class="dim" style="font-size:11px;margin-top:2px">${esc(s.setup_tip || "")}</div>
        </td>
        <td class="mono" style="color:var(--emerald);font-weight:800;white-space:nowrap">${Number(s.div_per_hour || 0).toFixed(2)} D/h</td>
        <td class="mono" style="white-space:nowrap">${s.cost_per_map_ex} E</td>
        <td class="dim" style="font-size:11px;white-space:nowrap">${esc(s.source_tag || "")}</td>
        <td><button type="button" class="btn btn-cyan btn-sm" style="padding:2px 8px;font-size:11px;white-space:nowrap" onclick="PoE2OverlayUI.applyBoardStrategy('${esc(s.strategy_id)}','${esc(s.strategy_name)}',${Number(s.cost_per_map_ex || 0)})">套用到 HUD</button></td>
      </tr>`).join("");
    html += `</tbody></table>`;
    if (res.locked_count > 0) {
      html += `
        <div class="row-between" style="padding:8px 10px;border-radius:8px;background:rgba(216,168,90,.12);border:1px solid rgba(216,168,90,.42);font-size:12px;color:#FDE68A;flex-wrap:wrap;gap:8px">
          <span>🔒 还有 <strong>${res.locked_count} 套</strong> 1.0 热门搬砖策略实时时薪数据已折叠，<strong>免费登录账号</strong>即可全量解锁 + 参与匿名榜单！</span>
          <button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.openAccountModal()">免费登录 / 注册解锁 →</button>
        </div>`;
    }
    root.innerHTML = html;
  }

  async function applyBoardStrategy(sid, name, costEx) {
    const st = await apiCall("farming_set_strategy", sid, costEx, name);
    if (st) renderFarmingAndHud(st.ledger, st);
    toast(`已套用策略「${name}」(${costEx}E/图) 到透明刷图 HUD！`);
  }

  async function submitMyStrategyReport() {
    const btn = document.getElementById("btn-strat-submit");
    if (btn) { btn.disabled = true; btn.textContent = "上报中…"; }
    try {
      const res = await apiCall("submit_strategy_report");
      if (res && res.ok) {
        toast(res.message || "感谢贡献匿名实测！");
        refreshStrategyBoard();
      } else {
        toast(res?.error || "上报失败");
        if (res?.needs_login) openAccountModal();
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "匿名上报本轮实测"; }
    }
  }

  function renderPriceAlerts() {
    const root = document.getElementById("price-alerts-root");
    if (!root) return;
    const alerts = Array.isArray(STATE.config.price_alerts) ? STATE.config.price_alerts : [];
    if (!alerts.length) {
      root.innerHTML = `<div class="dim" style="font-size:11.5px;text-align:center;padding:8px">点右上角「+ 新增盯盘」添加神圣石/预兆/暗金涨跌提醒。</div>`;
      return;
    }
    root.innerHTML = alerts.map((a, idx) => `
      <div class="row-between" style="padding:5px 8px;border-radius:7px;background:var(--bg-obsidian);border:1px solid var(--border-subtle);font-size:12px">
        <label class="row" style="gap:6px;cursor:pointer">
          <input type="checkbox" ${a.enabled ? "checked" : ""} style="width:auto;accent-color:#D8A85A" onchange="PoE2OverlayUI.togglePriceAlert(${idx}, this.checked)" />
          <strong>${esc(a.query)}</strong>
          <span class="pill ${a.op === "lte" ? "pill-cyan" : "pill-gold"}" style="font-size:10px">${a.op === "lte" ? "跌破抄底 ≤" : "涨破出货 ≥"} ${a.target}${esc(a.unit)}</span>
        </label>
        <button type="button" class="btn btn-ghost btn-sm" style="padding:1px 6px;font-size:10.5px" onclick="PoE2OverlayUI.removePriceAlert(${idx})">✕</button>
      </div>`).join("");
  }

  async function addPriceAlertPrompt() {
    const q = window.prompt("输入要盯盘的通货 / 预兆 / 暗金名称（中英文均可）：", "神圣石");
    if (!q || !q.trim()) return;
    const cond = window.prompt("输入触发条件（<= 代表跌破提醒买入，>= 代表涨破提醒出货），例如：<= 150 E 或 >= 2.5 D：", "<= 150 E");
    if (!cond) return;
    const m = cond.trim().match(/^(<=|>=|<|>)\s*(\d+(?:\.\d+)?)\s*([DEde])?$/);
    if (!m) { toast("格式示例：<= 150 E 或 >= 2.5 D"); return; }
    const op = m[1].startsWith("<") ? "lte" : "gte";
    const target = Number(m[2]);
    const unit = (m[3] || "D").toUpperCase();
    const alerts = [...(STATE.config.price_alerts || []), { id: `pa_${Date.now()}`, query: q.trim(), op, target, unit, enabled: true }];
    const res = await apiCall("save_price_alerts", alerts);
    if (res && res.ok) {
      STATE.config.price_alerts = res.price_alerts;
      renderPriceAlerts();
      toast(`已添加盯盘：「${q.trim()}」${op === "lte" ? "≤" : "≥"} ${target}${unit}`);
      (res.triggered || []).forEach((h) => toast(h.message));
    }
  }

  async function togglePriceAlert(idx, enabled) {
    const alerts = (STATE.config.price_alerts || []).map((a, i) => (i === idx ? { ...a, enabled: Boolean(enabled) } : a));
    const res = await apiCall("save_price_alerts", alerts);
    if (res && res.ok) {
      STATE.config.price_alerts = res.price_alerts;
      renderPriceAlerts();
      (res.triggered || []).forEach((h) => toast(h.message));
    }
  }

  async function removePriceAlert(idx) {
    const alerts = (STATE.config.price_alerts || []).filter((_, i) => i !== idx);
    const res = await apiCall("save_price_alerts", alerts);
    if (res && res.ok) {
      STATE.config.price_alerts = res.price_alerts;
      renderPriceAlerts();
    }
  }

  function _hydrateStandalonePreviewMock() {
    STATE.config.realm = "cn";
    STATE.config.cn_de_rate = 186;
    STATE.market.rates = { divine_to_exalted: 186, divine_to_chaos: 31 };
    STATE.market.updated_at = "14:20";
    STATE.market.cn_live = { available: true, item_count: 415, rates: { divine_to_exalted: 186, divine_to_chaos: 31 } };
    const verEl = document.getElementById("app-ver");
    if (verEl) verEl.textContent = "v2.10.1";

    PP_CUSTOM.catalog = {
      colors: [
        { id: "gold", hex: "#FFC800", name: "耀金", hint: "毕业核心" },
        { id: "purple", hex: "#E39EFF", name: "亮紫", hint: "高优自选" },
        { id: "cyan", hex: "#0EBAFF", name: "亮青", hint: "清晰高亮" },
        { id: "green", hex: "#4AE63A", name: "翠绿", hint: "收益安全" },
        { id: "pink", hex: "#EC7676", name: "粉红", hint: "醒目关注" },
        { id: "orange", hex: "#FE9900", name: "醒目橙", hint: "注意警示" },
        { id: "red", hex: "#FF3737", name: "鲜红", hint: "致命必避" },
      ],
      build_presets: {
        ci_es: {
          name: "能量护盾 CI",
          desc: "免疫混沌伤，致命关注护盾恢复与最大抗性",
          map_overrides: { no_regen: "lethal", minus_max_res: "lethal", monster_crit: "caution", less_recovery: "caution", extra_chaos: "safe", chaos_pen: "safe", burning_ground: "caution", monster_speed: "safe" },
          gear_highlights: [
            { id: "proj_skills", color: "gold", min_val: 2, tag: "T0技能" },
            { id: "crit_multi", color: "purple", min_val: 35, tag: "T1暴伤" },
            { id: "attack_speed", color: "cyan", min_val: 18, tag: "T1攻速" },
          ],
          expedition_overrides: { exp_immune_chaos: "safe" },
          custom_keywords: [],
        },
        ele_hit: { name: "元素直伤", desc: "避开元素反射与降抗上限", map_overrides: { reflect_ele: "lethal", minus_max_res: "lethal" }, gear_highlights: [], expedition_overrides: {}, custom_keywords: [] },
        phys_bleed: { name: "纯物理 / 流血", desc: "避开物反与禁偷取", map_overrides: { reflect_phys: "lethal", no_leech: "lethal" }, gear_highlights: [], expedition_overrides: {}, custom_keywords: [] },
        crit_burst: { name: "暴击流", desc: "重点高亮双暴与攻施速", map_overrides: { monster_crit: "lethal" }, gear_highlights: [], expedition_overrides: {}, custom_keywords: [] },
        minion_totem: { name: "召唤 / 图腾", desc: "避开怪物连锁与高回复封锁", map_overrides: { monster_proj_chain: "lethal" }, gear_highlights: [], expedition_overrides: {}, custom_keywords: [] },
        default: { name: "1.0 通用标准", desc: "内置默认危安分级", map_overrides: {}, gear_highlights: [], expedition_overrides: {}, custom_keywords: [] },
      },
      map_mods: [
        { id: "no_regen", cat: "恢复", name: "无法恢复能量护盾", short: "禁回盾", desc: "禁用护盾充能与恢复效果，CI 流派必避", default_level: "caution", sample_zh: "玩家无法恢复能量护盾" },
        { id: "minus_max_res", cat: "防御/护盾", name: "元素要害 / 最大抗性降低", short: "降抗上限", desc: "大幅降低元素抗性上限，高危暴毙词缀", default_level: "lethal", sample_zh: "玩家的最大抗性 -12%" },
        { id: "monster_crit", cat: "伤害", name: "怪物暴击与暴伤加成", short: "怪暴击", desc: "显著提升怪物暴击率及暴击伤害倍率", default_level: "lethal", sample_zh: "怪物暴击率提高 350% 且暴伤 +40%" },
        { id: "less_recovery", cat: "恢复", name: "玩家回复率降低", short: "降回复", desc: "生命、魔力与能量护盾回复效率下降", default_level: "lethal", sample_zh: "玩家生命与护盾回复速度总降 60%" },
        { id: "no_leech", cat: "恢复", name: "偷取免疫 / 无法吸取", short: "禁偷取", desc: "怪物免疫生命与能量护盾偷取效果", default_level: "lethal", sample_zh: "无法从怪物身上偷取生命" },
        { id: "extra_chaos", cat: "伤害", name: "怪物获得额外混沌伤", short: "额外混伤", desc: "怪物攻击附加高额额外混沌伤害（CI 无视）", default_level: "lethal", sample_zh: "怪物获得 38% 额外混沌伤害" },
        { id: "burning_ground", cat: "防御/护盾", name: "地面燃烧 / 冰缓区域", short: "元素地面", desc: "区域生成持续灼烧或减速冰缓地面", default_level: "caution", sample_zh: "区域内含有燃烧地面" },
        { id: "monster_speed", cat: "伤害", name: "怪物攻击与施法加速", short: "怪加速", desc: "提升怪物攻击、施法与移动速度", default_level: "caution", sample_zh: "怪物攻击、施法与移速提高 25%" },
        { id: "chaos_pen", cat: "伤害", name: "怪物混沌穿透 / 降混抗", short: "怪混穿", desc: "非 CI 流派混伤翻倍，CI 纯盾流 100% 免疫", default_level: "lethal", sample_zh: "怪物降低敌人混沌抗性" },
        { id: "reflect_ele", cat: "防御/护盾", name: "怪物反射元素伤害", short: "元反", desc: "火/冰/电直伤技能极易反伤暴毙", default_level: "lethal", sample_zh: "怪物反射 18% 元素伤害" },
      ],
      gear_affixes: [
        { id: "proj_skills", cat: "技能等级", name: "全部投射物技能等级", short: "T0", desc: "弓、箭袋与项链顶配增伤词缀", default_color: "gold", supports_threshold: true, hint_min: 2, sample_zh: "+4 全部投射物技能等级" },
        { id: "crit_multi", cat: "双暴输出", name: "暴击伤害加成", short: "T1", desc: "终局暴击 BD 核心乘区", default_color: "purple", supports_threshold: true, hint_min: 30, sample_zh: "暴击伤害加成 +42%" },
        { id: "attack_speed", cat: "攻施速度", name: "攻击速度提高", short: "T1", desc: "显著提升清图手感与秒伤", default_color: "cyan", supports_threshold: true, hint_min: 18, sample_zh: "攻击速度提高 24%" },
        { id: "move_speed", cat: "防御移速", name: "鞋子移动速度提高", short: "移速", desc: "30% / 35% 高阶移速鞋底", default_color: "gold", supports_threshold: true, hint_min: 30, sample_zh: "移动速度提高 35%" },
        { id: "spirit", cat: "核心资源", name: "最大精魂提高", short: "精魂", desc: "衣甲与项链高价值光环资源", default_color: "gold", supports_threshold: true, hint_min: 40, sample_zh: "+54 最大精魂" },
      ],
      expedition_mods: [
        { id: "exp_immune_chaos", name: "怪物免疫混沌伤害", default_level: "lethal" },
        { id: "exp_immune_cold", name: "怪物免疫冰霜伤害", default_level: "lethal" },
        { id: "exp_immune_fire", name: "怪物免疫火焰伤害", default_level: "lethal" },
        { id: "exp_immune_light", name: "怪物免疫闪电伤害", default_level: "lethal" },
        { id: "exp_cull20", name: "怪物击中斩杀 20% 以下生命玩家", default_level: "lethal" },
        { id: "exp_no_crit", name: "怪物无法受到暴击伤害", default_level: "lethal" },
      ],
    };
    PP_CUSTOM.rules = _cloneCustomRules({
      enabled: true,
      build_preset: "ci_es",
      map_overrides: PP_CUSTOM.catalog.build_presets.ci_es.map_overrides,
      gear_highlights: PP_CUSTOM.catalog.build_presets.ci_es.gear_highlights,
      expedition_overrides: PP_CUSTOM.catalog.build_presets.ci_es.expedition_overrides,
      custom_keywords: [],
    });

    STATE.patches = {
      ok: true,
      game_dir: "D:\\WeGameApps\\rail_apps\\流放之路：降临",
      documents_dir: "C:\\Users\\Exile\\Documents\\My Games\\Path of Exile 2",
      poe2_running: false,
      poe2_procs: [],
      installations: [
        { label: "国服 WeGame（Bundles2）", path: "D:\\WeGameApps\\rail_apps\\流放之路：降临" },
        { label: "Steam 国际服（Bundles2）", path: "E:\\SteamLibrary\\steamapps\\common\\Path of Exile 2" },
      ],
      filters: [
        { name: "PoE2Lab_1.0_Strict2_CN.filter", size_kb: 148, updated_at: "2026-12-17 14:18", is_poe2lab: true },
        { name: "NeverSink_Base_SemiStrict.filter", size_kb: 214, updated_at: "2026-12-12 20:05", is_poe2lab: false },
      ],
      ini: { exists: true, renderer: "DirectX12", has_backup: true, backup_time: "2026-12-15 18:30", path: "Documents\\My Games\\Path of Exile 2\\poe2_production_Config.ini" },
    };

    renderPatchesOverview(STATE.patches);
    renderPricePatchUI({
      ok: true,
      state: "patched",
      patched: true,
      is_patched: true,
      is_price_patched: true,
      is_zh_patched: false,
      zh_mode: "",
      zh_font: "",
      zh_patched_count: 0,
      has_legacy_zhtw_backup: false,
      is_cn_native_client: true,
      has_backup: true,
      client_kind: "bundles2",
      file_count: 148290,
      languages_found: ["Simplified Chinese", "Traditional Chinese", "English"],
      index_sha256: "9a4c81f2b0d3e71a4421",
      auto_sync: {
        enabled: true,
        interval_hours: 6,
        pending_after_exit: false,
        running: false,
        last_auto_sync_at: "14:20",
        last_auto_sync_msg: "行情已同步 · 44 项资源已写入",
      },
      meta: {
        updated_at: "2026-12-17 14:20",
        d2e: 186,
        files_patched: 44,
        icons_patched: 27,
        base_items_patched: 618,
        hazards_and_affixes_patched: 164,
        waystone_yield_patched: 13,
        tablet_mods_patched: 86,
        minimap_icons_patched: 32,
      },
    });
    capturePatchBaseline();
  }

  /* ==================== Boot Sequence ==================== */
  async function boot() {
    initTabs();
    initOfficialAiBanner();
    initResizeHandles();
    initWorkshopSubtabKeyboard();
    const state = await apiCall("get_boot_state");
    if (state) {
      if (state.version) {
        const verEl = document.getElementById("app-ver");
        const dispVer = state.hotfix_active && state.hotfix_version ? state.hotfix_version : state.version;
        if (verEl) verEl.textContent = "v" + dispVer;
      }
      if (state.config) STATE.config = Object.assign(STATE.config, state.config);
      if (state.market && state.market.item_count) STATE.market = state.market;
      if (state.maps) STATE.maps = state.maps;
      if (state.farming) STATE.farming = state.farming;
      if (state.stash) STATE.stash = state.stash;
      if (state.patches) STATE.patches = state.patches;
      if (state.account) STATE.account = state.account;
      if (state.vision_quota) STATE.visionQuota = state.vision_quota;
      if (state.update && !(STATE.update && STATE.update.status && STATE.update.status !== "unknown" && state.update.status === "unknown")) {
        STATE.update = state.update;
      }
      if (state.hotkeys) STATE.hotkeys = state.hotkeys;
      if (state.window_state) onWindowState(state.window_state);
      if (state.price_patch_auto_sync) renderAutoSyncState(state.price_patch_auto_sync);
      if (state.price_patch_catalog) PP_CUSTOM.catalog = state.price_patch_catalog;
      if (state.config?.price_patch_options) {
        _applyPricePatchFormOpts(state.config.price_patch_options, true);
      }
      STATE.regexLang = STATE.config.realm === "cn" ? "cn" : "en";
    } else {
      _hydrateStandalonePreviewMock();
    }
    renderPricePaletteBar();
    hydrateWaystoneRegexState(true);
    const _customCommunityHostCtx = {
      getState: () => STATE,
      apiCall,
      toast,
      esc,
      copyRaw,
      switchTab,
      switchSubTab,
      openAccountModal,
      refreshPricePatchNow: syncPricePatchPricesOnly,
      onCustomPricesChanged: () => {
        renderRealmAndTelemetry();
        renderPriceCurrencyStudio();
      },
      exportSanitizedPatchConfig: () => {
        const raw = _readPricePatchFormOpts();
        const copy = JSON.parse(JSON.stringify(raw || {}));
        delete copy.custom_prices;
        return copy;
      },
      applyImportedPatchConfig: async (payload) => {
        const src = (payload && typeof payload.price_patch_options === "object" && payload.price_patch_options)
          ? payload.price_patch_options
          : (payload && typeof payload === "object" ? payload : {});
        const allowedKeys = [
          "include_icon_overhaul", "include_map_icons", "include_tablet_icons", "include_uncut_gems",
          "include_arabic_numerals", "icon_show_price", "icon_style", "include_currency", "include_uniques",
          "include_waystones", "include_gems", "include_map_hazards", "include_tablets", "include_affix_tiers",
          "include_expedition_trials", "include_ocean_rumours", "include_minimap_boost", "include_item_purposes",
          "include_craft_bases", "preserve_base_names", "csd_mode", "min_exalted", "style", "target_lang",
          "include_tablet_base_prices", "include_tablet_affix_prices", "tablet_isolated_mode",
          "colorize_price_names", "colorize_tablet_affixes", "price_palette", "unique_label_mode", "hide_chaos_self",
          "price_currency_cfg", "custom_rules",
        ];
        const clean = {};
        allowedKeys.forEach((k) => {
          if (src[k] !== undefined) clean[k] = src[k];
        });
        _applyPricePatchFormOpts(clean, false);
        STATE.config.price_patch_options = Object.assign({}, STATE.config.price_patch_options || {}, clean);
        await apiCall("save_price_patch_options", clean);
        renderPatchCustomizer();
        renderPriceCurrencyStudio();
      },
      exportWaystoneRegexBundle: () => {
        const p = _buildWaystoneRegexPayload(Date.now());
        const outEl = document.getElementById("regex-output");
        const activeRegex = String(outEl?.value || STATE.regexCustomText || _computeWaystoneRegexFromSelection(STATE.regexLang, STATE.regexSelected, STATE.regexQuickPreset)).trim();
        return {
          lang: p.lang,
          regex: activeRegex,
          presets: p.presets || [],
          active_preset_id: p.active_preset_id || "",
        };
      },
      importWaystoneRegexBundle: async (payload, fallbackTitle) => {
        const rawPresets = Array.isArray(payload?.presets) ? payload.presets : [];
        const singleRegex = String(payload?.regex || payload?.text || "").trim();
        const lang = payload?.lang === "en" ? "en" : "cn";
        const now = Date.now();
        const toAdd = [];
        if (rawPresets.length) {
          rawPresets.forEach((pr, i) => {
            const txt = String(pr?.text || pr?.custom_text || "").trim();
            if (!txt) return;
            toAdd.push({
              id: `rx_imp_${now.toString(36)}_${i}_${Math.random().toString(36).slice(2, 5)}`,
              name: String(pr.name || `${fallbackTitle || "社区正则"} ${i + 1}`).slice(0, 24),
              lang: pr.lang === "en" ? "en" : "cn",
              avoid: Array.isArray(pr.avoid) ? pr.avoid.filter((k) => Boolean(REGEX_OPT_BY_ID[k])) : [],
              want: Array.isArray(pr.want) ? pr.want.filter((k) => Boolean(REGEX_OPT_BY_ID[k])) : [],
              quick_preset: (pr.quick_preset && pr.quick_preset in WAYSTONE_REGEX_QUICK_PRESETS) ? pr.quick_preset : "",
              custom_text: String(pr.custom_text || txt),
              text: txt,
              updated_at: now,
            });
          });
        } else if (singleRegex) {
          toAdd.push({
            id: `rx_imp_${now.toString(36)}_0`,
            name: String(fallbackTitle || "社区引路石正则").slice(0, 24),
            lang,
            avoid: [],
            want: [],
            quick_preset: "",
            custom_text: singleRegex,
            text: singleRegex,
            updated_at: now,
          });
        }
        const curList = Array.isArray(STATE.regexPresets) ? STATE.regexPresets.slice() : [];
        let added = 0;
        toAdd.forEach((pr) => {
          const exIdx = curList.findIndex((x) => x.name.toLowerCase() === pr.name.toLowerCase());
          if (exIdx >= 0) curList[exIdx] = pr;
          else curList.unshift(pr);
          added += 1;
        });
        STATE.regexPresets = curList.slice(0, MAX_WAYSTONE_REGEX_PRESETS);
        if (toAdd.length) {
          const first = toAdd[0];
          STATE.regexLang = first.lang;
          STATE.regexSelected = new Set([...(first.avoid || []), ...(first.want || [])]);
          STATE.regexQuickPreset = first.quick_preset || null;
          STATE.regexCustomText = first.text;
          STATE.regexActivePresetId = first.id;
        }
        renderRegexBuilder();
        persistWaystoneRegex(true);
        const copyVal = (toAdd[0] && toAdd[0].text) || singleRegex;
        if (copyVal) await copyRaw(copyVal, "社区引路石正则");
        return { ok: true, added };
      },
      getFilterProConfig: () => {
        try {
          const raw = localStorage.getItem("poe2lab_desktop_filter_pro_v1");
          if (!raw) return null;
          const parsed = JSON.parse(raw);
          if (!parsed || typeof parsed !== "object") return null;
          const clean = JSON.parse(JSON.stringify(parsed));
          clean.uploaded_sounds = [];
          return clean;
        } catch {
          return null;
        }
      },
      applyImportedFilterConfig: async (payload, shareTitle) => {
        const cfg = (payload && typeof payload.filter_config === "object" && payload.filter_config)
          ? payload.filter_config
          : (payload && typeof payload === "object" ? payload : null);
        if (!cfg) return { ok: false, error: "过滤方案数据为空" };
        try {
          const clean = JSON.parse(JSON.stringify(cfg));
          clean.uploaded_sounds = [];
          localStorage.setItem("poe2lab_desktop_filter_pro_v1", JSON.stringify(clean));
          _desktopFilterProMounted = false;
          if (hasBridge()) {
            const inst = await apiCall("filter_install_and_reload", clean, true);
            return {
              ok: Boolean(inst && inst.ok),
              installed: Boolean(inst && inst.ok),
              message: inst?.message || `已导入并安装过滤方案「${shareTitle || "社区过滤"}」`,
              error: inst?.error || "",
            };
          }
          return { ok: true, installed: false, message: `已载入过滤方案「${shareTitle || "社区过滤"}」到过滤工坊` };
        } catch (err) {
          return { ok: false, error: String(err?.message || err) };
        }
      },
    };
    window.PoE2CustomPrices && window.PoE2CustomPrices.init(_customCommunityHostCtx);
    window.PoE2DesktopCommunity && window.PoE2DesktopCommunity.init(_customCommunityHostCtx);
    const csdSel = document.getElementById("pp-csd-mode");
    if (csdSel && !csdSel.dataset.previewBound) {
      csdSel.dataset.previewBound = "1";
      csdSel.addEventListener("change", () => renderCustomLivePreview());
    }
    _syncLegacyAndMirrors();
    syncGlobalZhUiState();
    renderPatchCustomizer();
    if (!PP_CUSTOM.catalog && hasBridge()) {
      ensurePatchCustomCatalog().then(() => renderPatchCustomizer());
    }
    renderRealmAndTelemetry();
    renderAccountUI();
    renderUpdateUI();
    renderHotkeyDiagnostics();
    hydrateSettingsForm();
    renderRegexBuilder();
    renderCampaign();
    renderPriceEmpty();
    if (STATE.maps) renderMaps(STATE.maps);
    renderFarmingAndHud(STATE.farming, { visible: Boolean(STATE.config.hud_visible), locked: Boolean(STATE.config.hud_locked), opacity: STATE.config.hud_opacity, fields: STATE.config.hud_fields });
    if (STATE.stash) renderStash(STATE.stash);
    renderPriceAlerts();
    if (STATE.patches) renderPatchesOverview(STATE.patches);
    setTimeout(() => refreshStrategyBoard(), 500);

    // 1 秒本地读秒器：在刷图面板激活时实时跳动当前地图计时
    setInterval(() => {
      if (STATE.maps && STATE.maps.active_run && STATE.maps.active_run.start_ts) {
        const el = document.getElementById("map-stopwatch");
        if (el) el.textContent = fmtDur(Math.floor(Date.now() / 1000 - STATE.maps.active_run.start_ts));
      }
    }, 1000);
  }

  /* ==================== v2.0.1 12x5 Bag Overlay, F2 Listing & Tablet Crafting Guide ==================== */
  let TABLET_GUIDE_CACHE = null;

  function renderBagMainSummary(snap) {
    const el = document.getElementById("bag-main-summary");
    if (!el || !snap) return;
    if (snap.priced_count > 0) {
      el.textContent = `当前本包估值：${Number(snap.total_div || 0).toFixed(2)} 神圣 (≈ ${Math.round(snap.total_ex || 0)} 崇高) · 已定价 ${snap.priced_count}/60 · 待卖 ${snap.sell_count} 件${snap.top_jackpot_summary ? " · " + snap.top_jackpot_summary : ""}`;
    }
  }

  async function ensureTabletGuideRendered(guideData) {
    const stepsEl = document.getElementById("tablet-guide-steps");
    const gridEl = document.getElementById("tablet-guide-grid");
    if (!stepsEl || !gridEl) return;
    const g = guideData || TABLET_GUIDE_CACHE || await apiCall("get_tablet_guide");
    if (!g || !g.steps) return;
    TABLET_GUIDE_CACHE = g;
    stepsEl.innerHTML = g.steps.map((s) => `
      <div style="padding:7px 9px;border-radius:7px;background:var(--bg-well);border:1px solid var(--border-subtle)">
        <div style="font-weight:700;color:var(--gold-bright)">第 ${esc(s.step)} 步 · ${esc(s.title)}</div>
        <div class="muted" style="margin-top:2px;line-height:1.55">${esc(s.detail)}</div>
      </div>`).join("");
    gridEl.innerHTML = (g.tablets || []).map((t) => `
      <div style="padding:9px 11px;border-radius:8px;background:var(--bg-well);border:1px solid var(--border-subtle)">
        <div class="row-between" style="margin-bottom:4px">
          <strong style="color:var(--gold-bright);font-size:13px">${esc(t.name_cn)}</strong>
          <span class="pill pill-cyan">${esc(t.short)}</span>
        </div>
        <div class="muted" style="font-size:12px;line-height:1.55">${esc(t.craft_tip)}</div>
      </div>`).join("");
  }

  async function openBagOverlay(mode) {
    if (mode) await apiCall("bag_set_mode", mode);
    else await apiCall("bag_set_panel_mode", "valuation");
    await apiCall("bag_set_visible", true);
    const lbl = mode === "stash12" ? "12×12 仓库" : (mode === "stash24" ? "24×24 大仓" : "12×5 背包");
    toast(`已呼出游戏内真镂空穿透 ${lbl} 浮层：点「校准框位」贴合游戏格子，再开「扫包」悬停按 Ctrl+C 静默贴价！`);
  }

  async function openWaystoneModOverlay() {
    toast("引路石官方接口直读暂已隐藏，待 GGG 官方 OAuth API 审批通过后重新开放。");
  }

  async function openMarketOverlay(prefillParams, autoSearch) {
    await apiCall("market_open", prefillParams || null, Boolean(autoSearch));
  }

  function openDropAtlas(opts) {
    if (!window.PoE2DropAtlas) {
      toast("掉落百科模块未加载");
      return;
    }
    window.PoE2DropAtlas.openModal(Object.assign({
      onSearchMarket(it) {
        const isUnique = it.cat === "unique";
        openMarketOverlay({
          item_name: isUnique ? it.en : "",
          item_type: isUnique ? (it.base || "") : it.en,
          item_label: isUnique && it.base ? `${it.cn} · ${it.base}` : (it.cn || it.en),
        }, true);
      },
    }, opts || {}));
  }

  function openAffinityDict() {
    if (!window.PoE2Affinity) {
      toast("亲和词典模块未加载");
      return;
    }
    window.PoE2Affinity.openDictionaryModal({
      onSearchMarket(aff) {
        openMarketOverlay({
          item_name: "Pale Sovereign's Demand",
          item_type: "Diamond",
          item_label: "苍白王谕 · 宝钻",
          stat_groups: [{
            type: "and",
            filters: aff.stat_id ? [{
              id: aff.stat_id,
              t: "explicit",
              type_cn: "显性",
              cn: `获得 ${aff.cn}`,
              en: `Grants ${aff.en}`,
            }] : [],
          }],
        }, true);
      },
    });
  }

  let _desktopFilterProMounted = false;
  function ensureDesktopFilterProMounted() {
    if (_desktopFilterProMounted) return;
    const mountEl = document.getElementById("filter-pro-mount");
    if (!mountEl || !window.PoE2FilterPro || typeof window.PoE2FilterPro.mountDesktop !== "function") return;
    window.POE2_FILTER_ADAPTER = {
      isDesktop: true,
      async getCatalog() { return await apiCall("filter_get_catalog"); },
      async preview(filterCfg) { return await apiCall("filter_preview", filterCfg); },
      async simulate(filterText, drops, areaLevel, serverLang) {
        return await apiCall("filter_simulate", filterText, drops || null, Number(areaLevel || 79), serverLang || "global_en");
      },
      async lint(rawText, serverLang) { return await apiCall("filter_lint", rawText, serverLang || "global_en"); },
      async parseFilter(rawText) { return await apiCall("filter_parse", rawText); },
      async parseDrop(rawText, serverLang) { return await apiCall("filter_parse_drop", rawText, serverLang || "global_en"); },
      async aiGenerateRule(instruction, serverLang) {
        const res = await apiCall("filter_ai_rule", instruction, serverLang || "global_en");
        if (!res || !res.ok) throw new Error(res?.error || res?.detail || "AI 规则生成失败");
        return res;
      },
      async applyInstall(filterCfg, autoReload) {
        return await apiCall("filter_install_and_reload", filterCfg, Boolean(autoReload));
      },
      async loadInstalled() { return await apiCall("filter_list_installed"); },
      async readInstalled(filename) { return await apiCall("filter_read_installed", filename); },
      async convertInstalled(filename) { return await apiCall("filter_convert_installed", filename); },
      async deleteInstalled(filename) { return await apiCall("filter_delete_installed", filename); },
      async openFilterFolder() { return await apiCall("filter_open_folder"); },
      async detectEnv() { return await apiCall("filter_detect_env"); },
      async loadCloudList() { return await apiCall("filter_load_cloud"); },
      async saveCloud(vaultPayload) {
        const res = await apiCall("filter_save_cloud", vaultPayload);
        if (!res || !res.ok) throw new Error(res?.error || res?.detail || "云端保存失败");
        return res;
      },
      async deleteCloud(presetId, remainingPayload) { return await this.saveCloud(remainingPayload); },
      async sharePreset(payload) {
        const res = await apiCall("filter_share", payload?.title || "", payload?.description || "", payload?.filter_config || {});
        if (!res || !res.ok) throw new Error(res?.error || res?.detail || "生成分享短链失败");
        return res;
      },
      async getClipboardText() {
        const r = await apiCall("filter_get_clipboard");
        return (r && typeof r === "object") ? String(r.text || "") : String(r || "");
      },
      async previewVoice(text) {
        return await apiCall("filter_preview_voice", String(text || ""));
      },
      async saveUploadedSound(item) {
        return await apiCall("filter_save_uploaded_sound", item || {});
      },
      async listUploadedSounds() {
        return await apiCall("filter_list_uploaded_sounds");
      },
      async deleteUploadedSound(filename) {
        return await apiCall("filter_delete_uploaded_sound", String(filename || ""));
      },
    };
    _desktopFilterProMounted = true;
    window.PoE2FilterPro.mountDesktop(mountEl, { toast });
  }

  function onRealmChanged(payload) {
    if (!payload) return;
    const rawRealm = String(payload.realm || (payload.config && payload.config.realm) || "").trim().toLowerCase();
    const next = rawRealm === "cn" ? "cn" : (rawRealm === "global" ? "global" : STATE.config.realm);
    const isCn = next === "cn";
    const isEcho = next === _lastManualRealmVal && (Date.now() - _lastManualRealmAt) < 1500;

    if (isEcho) {
      _applyRealmSyncPayload(next, payload, {
        skipStatusCheck: true,
        skipFallbackRefresh: true,
        skipFilterSync: true,
      });
      return;
    }

    _applyRealmSyncPayload(next, payload, {
      skipStatusCheck: false,
      skipFallbackRefresh: false,
      forceRefreshAll: true,
    });
    toast(isCn ? "已同步切换至：腾讯国服 CN" : "已同步切换至：国际服 Global");
  }

  async function calibrateBagGrid() {
    await apiCall("bag_set_visible", true);
    await apiCall("bag_set_calibrating", true);
    toast("已进入框位校准：拖动琥珀网格对齐游戏背包/仓库，拖右下角缩放，双击网格锁定穿透！");
  }

  async function syncBagOfficial() {
    toast("正在校验并同步官方 PoE2 角色背包（自动拦截流放之路 1 代角色）…");
    const res = await apiCall("bag_sync_official");
    if (res?.snapshot) renderBagMainSummary(res.snapshot);
    if (res?.ok) {
      await apiCall("bag_set_visible", true);
      toast(res.empty_notice || `同步完成：PoE2 角色「${res.character}」共估价 ${res.priced_count || 0} 件！`);
    } else {
      toast(res?.error || "官方 PoE2 背包同步失败");
    }
  }

  async function loadBagDemo() {
    const res = await apiCall("bag_load_demo");
    if (res?.snapshot) renderBagMainSummary(res.snapshot);
    await apiCall("bag_set_visible", true);
    toast("已载入 60 格 1.0 引路石 + 碑牌演示并打开 12×5 透明浮层");
  }

  async function stepBagF2() {
    const res = await apiCall("bag_step_f2");
    if (res?.snapshot) renderBagMainSummary(res.snapshot);
    toast(res?.message || res?.error || "请先扫包或载入演示");
  }

  async function appraiseTabletFromClip(fromMapTab) {
    const res = await apiCall("appraise_tablet_clipboard", "");
    if (!res?.ok) {
      toast(res?.error || "剪贴板中未检测到碑牌或引路石");
      return;
    }
    const box = document.getElementById("tablet-single-result");
    if (box) {
      const tagColor = res.action_tag === "爆" ? "pill-gold" : (res.action_tag === "卖" ? "pill-emerald" : "pill-cyan");
      const haz = (res.hazards || []).length ? `<div style="margin-top:6px;color:var(--crimson-bright);font-weight:600">⚠ 高危词缀：${esc(res.hazards.join("、"))}</div>` : "";
      box.innerHTML = `
        <div class="row-between" style="margin-bottom:6px">
          <strong style="color:var(--gold-bright);font-size:14.5px">${esc(res.title_cn)}</strong>
          <div class="row" style="gap:6px">
            <span class="pill ${tagColor}">${esc(res.action_tag)}</span>
            <span class="mono" style="font-size:16px;font-weight:800;color:var(--gold-bright)">${esc(res.price_label)}</span>
          </div>
        </div>
        <div class="row" style="gap:5px;flex-wrap:wrap;margin-bottom:6px">${(res.highlight_tags || []).map((t) => `<span class="pill">${esc(t)}</span>`).join("")}</div>
        ${haz}
        <div style="margin-top:6px;padding:8px 10px;border-radius:7px;background:var(--gold-soft);border:1px solid rgba(216,168,90,0.34);color:var(--text-main)">
          <strong>做装/交易建议：</strong>${esc(res.craft_advice || "")}
        </div>`;
    }
    toast(`已鉴定：${res.title_cn} ≈ ${res.price_label}${fromMapTab ? "（已自动绑定为下一张刷图词缀与成本！）" : ""}`);
  }

  window.PoE2OverlayUI = {
    switchTab,
    switchSubTab,
    setRealm,
    toggleCompact,
    toggleMaximize,
    onWindowState,
    togglePin,
    hideToGame,
    quitApp,
    syncMarketNow,
    checkClipboard,
    checkManualText,
    runSample,
    renderTopMarket,
    sendCurrentToWebAI,
    querySelectedMods,
    selectMainTier,
    travelBuyMain,
    startSnipAppraise,
    pasteScreenshotAppraise,
    onUploadScreenshot,
    triggerGroundScanNow,
    toggleFloatingHud,
    toggleHudLockFromMain,
    toggleHudLayoutFromMain,
    onHudOpacityInput,
    onToggleHudField,
    onChangeFarmingStrategy,
    addCustomStrategy,
    quickAddLoot,
    resetFarmingSession,
    refreshStash,
    syncPublicStashNow,
    scanPrivateStashNow,
    deleteStashTabNow,
    setDumpBase,
    settleDump,
    onFarmingUpdated: (l) => renderFarmingAndHud(l, null),
    onHudStateSync: (st) => renderFarmingAndHud(st?.ledger, st),
    onStashUpdated: (ov) => renderStash(ov),
    previewCursorPopup,
    exportDesktopPoster,
    showTradeWhisperBar,
    dismissTradeBar,
    doTradeAction,
    refreshPatches,
    saveGameDir,
    browseGameDir,
    runClientZh,
    installFilterNow,
    deleteFilterNow,
    applyIniPatchNow,
    restoreIniNow,
    exportUserscript,
    openPatchFolder,
    refreshMaps,
    autoDetectLog,
    browseLog,
    loadDemoLog,
    runChatCmd,
    updateConverter,
    setRegexLang,
    toggleRegexOpt,
    clearRegex,
    applyWaystoneHighModRegex,
    onRegexOutputInput,
    saveRegexPreset,
    loadRegexPreset,
    copyRegexPreset,
    deleteRegexPreset,
    copyRegex,
    toggleCamp,
    switchCampChar,
    addCampChar,
    setCampFilter,
    saveSettings,
    onTradeNetModeChanged,
    runTradeNetworkDiag,
    applyRecommendedTradeNetMode,
    switchToCloudRelayAndRetry,
    openTradeNetSettings,
    toggleSecret,
    pushCnMarketToServer,
    copyRaw,
    openUrl,
    openWebPortal,
    refreshHotkeys,
    reanchorHotkeysNow,
    toggleHotkeysGameOnly,
    toggleAutoElevateAdmin,
    rebindSingleHotkey,
    applyConflictFreeHotkeys,
    resetHotkeysNow,
    relaunchAsAdminNow,
    dismissOfficialAiBanner,
    openCnGuideModal,
    closeCnGuideModal,
    quickSwitchAltD,
    onHotkeyDiagnostics: (hk) => {
      if (hk) {
        STATE.hotkeys = hk;
        renderHotkeyDiagnostics();
      }
    },
    onHotkeyNotice: (n) => {
      if (n && n.message) toast(n.message);
    },
    closeModals,
    openAccountModal,
    openRegisterPortal,
    submitAccountLogin,
    refreshAccountNow,
    logoutAccountNow,
    openQuickWishModal,
    openWebWishlist,
    openWishOnWeb,
    selectWishCategory,
    selectWishRealm,
    onWishTitleInput,
    onWishContentInput,
    onWishFilePicked,
    removeWishAttachment,
    voteSimilarWish,
    submitQuickWish,
    copyWishShareLink,
    openSubmittedWishOnWeb,
    resetQuickWishForAnother,
    openCelebrationDetail,
    ackCelebrationBanner,
    openUnreadNotif,
    markAllWishNotificationsRead,
    cloudPushNow,
    cloudPullNow,
    onCloudVaultSynced,
    syncCloudFilterNow,
    askMainQuickCraft,
    shareCurrentItemLink,
    copyFarmingBattleReport,
    shareFarmingReportLink,
    refreshStrategyBoard,
    applyBoardStrategy,
    submitMyStrategyReport,
    addPriceAlertPrompt,
    togglePriceAlert,
    removePriceAlert,
    openUpdateModal,
    checkUpdateNow,
    applyUpdateNow,
    applyUpdateFromBanner,
    dismissClientUpdateBanner,
    onPatchAlertStatus,
    dismissPatchUpdateBanner,
    quickUpdatePatchFromBanner,
    resolvePatchConflict,
    cancelPatchConflict,
    openPatchConflictFromStatus,
    onPatchConflictDetected,
    onUpdateProgress,
    onAccountUpdated: (acc) => {
      if (acc) {
        STATE.account = acc;
        renderAccountUI();
      }
    },
    onUpdateStatus: (upd) => {
      if (upd) {
        STATE.update = upd;
        renderUpdateUI();
        if (upd.update_available) {
          toast(`发现桌面端新版本：${upd.size_label}`);
        }
      }
    },
    onPriceLoading,
    onPriceResult,
    onMarketUpdated: (mkt) => {
      if (mkt && mkt.item_count) {
        STATE.market = mkt;
        renderRealmAndTelemetry();
        window.PoE2CustomPrices && window.PoE2CustomPrices.onMarketUpdated(mkt);
      }
    },
    openBagOverlay,
    openWaystoneModOverlay,
    openMarketOverlay,
    openDropAtlas,
    openAffinityDict,
    onRealmChanged,
    calibrateBagGrid,
    syncBagOfficial,
    loadBagDemo,
    stepBagF2,
    appraiseTabletFromClip,
    checkPricePatchStatus,
    applyPricePatchNow,
    restorePricePatchNow,
    resolveRestoreConflict,
    cancelRestoreConflict,
    openPricePaletteModal,
    closePricePaletteModal,
    onPaletteTierInput,
    resetPaletteTier,
    resetPricePaletteAll,
    savePricePaletteModal,
    onTabletSubToggleChanged,
    syncPricePatchPricesOnly,
    refreshPricePatchNow: syncPricePatchPricesOnly,
    quickEditMarketRow,
    applyPricePatchPreset,
    onPricePatchProgress,
    onPricePatchAutoSyncState: (st) => renderAutoSyncState(st),
    onPatchSyncMeta: (m) => renderPatchSyncMeta(m),
    onPoe2ProcessState,
    togglePatchDirDrawer,
    togglePatchModuleGroup,
    onPatchOptionChanged,
    onGlobalZhChanged,
    enableGlobalZhAndGoOverview,
    applyPureGlobalZhNow,
    syncVisualMirror,
    setPreviewZoom,
    openPreviewStudioZoom,
    jumpToAutoSyncSettings,
    jumpToCurrencySettings,
    applyPriceCurrencyPreset,
    setPriceCurrencyLabelStyle,
    onPriceCurrencyChanged,
    resetPriceCurrencyCfg,
    renderPriceCurrencyStudio,
    onAutoSyncSettingChanged,
    jumpToPricePatch,
    scrollToPatchCustomizer,
    toggleCustomRulesEnabled,
    applyCustomBuildPreset,
    switchCustomTab,
    renderCustomLivePreview,
    setCustomMapCat,
    setCustomMapOverride,
    renderCustomMapList,
    setCustomGearCat,
    toggleCustomGearAffix,
    updateCustomGearField,
    renderCustomGearList,
    setCustomExpOverride,
    addCustomKeywordRule,
    removeCustomKeywordRule,
    exportPatchCustomRules,
    importPatchCustomRules,
    resetPatchCustomRules,
    onBagUpdated: (snap) => renderBagMainSummary(snap),
    onOpenTabletGuide: (payload) => {
      switchTab("stash");
      switchSubTab("stash", "bag");
      ensureTabletGuideRendered(payload?.guide);
    },
    onMapSnapshot: (snap) => {
      STATE.maps = snap;
      renderMaps(snap);
      if (STATE.activeTab === "modules" && window.PoE2FeatureModules) {
        window.PoE2FeatureModules.onTabActivated();
      }
    },
    getState: () => STATE,
    toast,
    onTradeWhisper: (w) => {
      showTradeWhisperBar(w);
      toast(`收到交易密语 @${w.sender}`);
    },
  };

  if (window.pywebview) {
    boot();
  } else {
    window.addEventListener("pywebviewready", boot, { once: true });
    document.addEventListener("DOMContentLoaded", () => {
      // Standalone browser preview fallback
      setTimeout(() => {
        if (!hasBridge()) boot();
      }, 80);
    });
  }
})();
