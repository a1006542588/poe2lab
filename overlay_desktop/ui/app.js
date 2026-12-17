/* ==========================================================================
   流放实验室桌面悬浮助手 · 前端交互控制器 (window.PoE2OverlayUI)
   ========================================================================== */

(function () {
  const TABS = ["price", "maps", "stash", "patches", "macros", "campaign", "settings", "manual"];

  const VIEW_META = {
    price: ["查价与 AI 识装", "Ctrl+D 多档查价 · Alt+X 截图识装 · Alt+G 地面估价"],
    maps: ["刷图 HUD 与收益榜", "Client.txt 实时计时 · 透明穿透 HUD · 1.0 全服搬砖榜"],
    stash: ["仓库估值与盯盘", "公开仓直拉 · Alt+V AI 扫私人仓 · 通货/暗金价格提醒"],
    patches: ["过滤 · 汉化 · 稳帧", "1.0 掉落过滤直装 · 国际服客户端中文 · Config.ini 稳帧"],
    macros: ["指令 · 正则 · 换汇", "单键单动作指令 · 引路石双语避坑正则 · 实时汇率换算"],
    campaign: ["1.0 开荒奖励清单", "Alt+C 随时呼出核对永久天赋点、精魂与元素抗性"],
    settings: ["双服 · 热键 · 构筑", "国际服/国服配置 · 全局热键诊断 · PoB2 换装算伤"],
    manual: ["使用说明与排障", "无边框设置 · 关闭官方 AI 助手防冲突 · 快捷键速查"],
  };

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
  ];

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
      cn_de_rate: 180,
      cn_mult: 1.0,
      hotkeys_enabled: true,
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
    account: { authenticated: false, user: null, quota: null },
    update: { status: "unknown", update_available: false, current_core: "1.3.1", current_hotfix: "1.3.1.0", latest_core: "1.3.1", latest_hotfix: "1.3.1.0", changelog: [] },
    hotkeys: null,
    lastPriceRes: null,
    activeWhisper: null,
    regexLang: "cn",
    regexSelected: new Set(["no_regen", "minus_max"]),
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
        const mAcc = document.getElementById("modal-account");
        const mUpd = document.getElementById("modal-update");
        if ((mAcc && !mAcc.hidden) || (mUpd && !mUpd.hidden)) {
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
    const meta = VIEW_META[t];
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
    if (t === "settings") refreshHotkeys();
  }

  function switchSubTab(group, sub) {
    document.querySelectorAll(`.sub-seg-btn[data-sub-group="${group}"]`).forEach((btn) => {
      const isCur = btn.dataset.sub === sub;
      btn.setAttribute("aria-selected", isCur ? "true" : "false");
    });
    document.querySelectorAll(`.sub-pane[data-sub-pane^="${group}:"]`).forEach((pane) => {
      pane.classList.toggle("active", pane.dataset.subPane === `${group}:${sub}`);
    });
    if (group === "maps" && sub === "board") refreshStrategyBoard();
    if (group === "settings" && sub === "hotkeys") refreshHotkeys();
    if (group === "stash" && sub === "alerts") renderPriceAlerts();
    if (group === "stash" && sub === "bag") ensureTabletGuideRendered();
  }

  /* ==================== Realm & Telemetry ==================== */
  function renderRealmAndTelemetry() {
    const isCn = STATE.config.realm === "cn";
    const btnG = document.getElementById("btn-realm-global");
    const btnC = document.getElementById("btn-realm-cn");
    if (btnG) btnG.className = "realm-btn" + (!isCn ? " active-global" : "");
    if (btnC) btnC.className = "realm-btn" + (isCn ? " active-cn" : "");

    const btnPin = document.getElementById("btn-pin");
    if (btnPin) btnPin.classList.toggle("active", Boolean(STATE.config.always_on_top));
    const btnCmp = document.getElementById("btn-compact");
    if (btnCmp) btnCmp.classList.toggle("active", Boolean(STATE.config.compact_mode));

    const m = STATE.market || {};
    const rt = m.rates || {};
    const cnLive = m.cn_live || {};
    const cnLiveDE = Number((cnLive.rates || {}).divine_to_exalted || 0);
    const cnLiveDC = Number((cnLive.rates || {}).divine_to_chaos || 0);
    const d2e = isCn ? (cnLiveDE > 0 ? cnLiveDE : Number(STATE.config.cn_de_rate || rt.divine_to_exalted || 123)) : Number(rt.divine_to_exalted || 150);
    const d2c = isCn && cnLiveDC > 0 ? cnLiveDC : Number(rt.divine_to_chaos || 60);

    const telRealm = document.getElementById("tel-realm-text");
    const telRate = document.getElementById("tel-rate");
    const telTime = document.getElementById("tel-sync-time");
    const telDot = document.getElementById("tel-dot");
    if (telRealm) {
      if (isCn) {
        const hasCookie = Boolean((STATE.config.cn_poesessid || "").trim());
        telRealm.textContent = hasCookie
          ? `腾讯国服 · 实盘直连`
          : (cnLive.available ? `腾讯国服 · 官盘汇率` : `腾讯国服 · 折算模式`);
        telRealm.title = hasCookie
          ? `腾讯国服 · 本机直连 + 官盘实时同步 (${STATE.config.cn_league || "瓦尔克拉斯征服者"})`
          : (cnLive.available
            ? `腾讯国服 · 官盘汇率每60分钟自动同步（设置填 POESESSID 可直查单件挂单）`
            : `腾讯国服 · 折算模式（设置填 POESESSID 可直连实盘）`);
        if (telDot) telDot.className = "status-dot" + (hasCookie || cnLive.available ? "" : " warn");
      } else {
        const mins = Number((m.auto_refresh || {}).interval_min || 30);
        telRealm.textContent = `国际服 · ${mins}m 自动同步`;
        telRealm.title = `国际服 (${m.league_cn || m.league || "Standard"}) · 每 ${mins} 分钟自动同步`;
        if (telDot) telDot.className = "status-dot";
      }
    }
    if (telRate) telRate.textContent = `1D ≈ ${d2e.toFixed(0)}E ≈ ${d2c.toFixed(0)}C`;
    if (telTime) telTime.textContent = `同步：${m.updated_at || "—"}`;

    const convTag = document.getElementById("conv-realm-tag");
    if (convTag) convTag.textContent = isCn ? `国服校准 1D=${d2e}E` : `国际服实时 1D=${d2e.toFixed(0)}E`;
    renderTopMarket();
    updateConverter();
  }

  async function setRealm(realm) {
    STATE.config.realm = realm === "cn" ? "cn" : "global";
    STATE.regexLang = STATE.config.realm === "cn" ? "cn" : "en";
    await apiCall("update_config", { realm: STATE.config.realm });
    renderRealmAndTelemetry();
    renderRegexBuilder();
    toast(STATE.config.realm === "cn" ? "已切换至：腾讯国服 CN" : "已切换至：国际服 Global");
  }

  async function toggleCompact() {
    const next = !STATE.config.compact_mode;
    STATE.config.compact_mode = next;
    await apiCall("set_window_mode", next);
    renderRealmAndTelemetry();
    toast(next ? "已切换：紧凑悬浮模式 (480px)" : "已切换：完整工作台模式 (1120px)");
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
      priceBlock = `
        <div class="price-hero-grid">
          <div class="price-cell">
            <div class="price-cell-label">官方集市最低挂单</div>
            <div class="price-cell-val mono">${fmtTradePrice(tr.summary.min_div, tr.summary.min_ex, tList[0])}</div>
          </div>
          <div class="price-cell">
            <div class="price-cell-label">前 10 在售中位价</div>
            <div class="price-cell-val mono" style="color:var(--cyan-bright)">${fmtTradePrice(tr.summary.median_div, tr.summary.median_ex, tList[Math.floor(tList.length / 2)])}</div>
          </div>
          <div class="price-cell">
            <div class="price-cell-label">当前在线挂单数</div>
            <div class="price-cell-val mono" style="font-size:16px">${tr.total || 0} 件</div>
          </div>
        </div>`;
    }

    // PoB2 换装对比结果块（修正读取 cmp.deltas / cmp.slot_label / cmp.has_pob_baseline）
    let cmpBlock = "";
    if (cmp && cmp.ok) {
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
      return `
        <div class="mod-row ${cls}"${tooltip ? ` title="${esc(tooltip)}"` : ""}>
          <div class="mod-filter-row">
            ${canFilter
              ? `<input type="checkbox" class="mod-filter-check" data-mod-idx="${globalIdx}" data-stat-id="${esc(m.stat_id)}" ${checked ? "checked" : ""} aria-label="勾选此词缀查同款" />`
              : `<span style="width:14px;flex-shrink:0"></span>`}
            ${badgeText ? `<span class="${tierBadgeClass(m)} mono">${esc(badgeText)}</span>` : ""}
            <div class="mod-zh mod-compact-text">${esc(m.zh)}</div>
            ${canFilter && m.min_val !== null && m.min_val !== undefined
              ? `<input type="number" step="any" class="mod-filter-min mono" id="mod-min-${globalIdx}" value="${esc(m.min_val)}" title="查询最低下限值（默认当前值 85%）" />`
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
      trRoot.innerHTML = `
        <div class="card card-cyan">
          <div class="card-title">
            <span>官方集市在售前 ${list.length} 条 (${esc(tr.league || "")}${applied})</span>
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
      trRoot.innerHTML = `
        <div class="card">
          <div class="card-title">
            <span>官方集市直连状态${applied}</span>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.openUrl('${esc((tr && tr.portal_url) || portalUrl)}')">打开网页集市 ↗</button>
          </div>
          <div class="muted" style="font-size:12px;line-height:1.65">${esc((tr && (tr.error || tr.message)) || "勾选左侧词缀并点击「按勾选词缀精准查同款」，即可直拉实时挂单均价。")}</div>
          ${tr && tr.needs_cookie ? `<div style="margin-top:8px"><button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.switchTab('settings')">去设置填入本机国服 POESESSID →</button></div>` : ""}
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
      const minInp = document.getElementById("mod-min-" + idx);
      const item = { stat_id: chk.dataset.statId };
      if (minInp && minInp.value !== "") item.min = Number(minInp.value);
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
    const cnDe = Number(STATE.config.cn_de_rate || 180);
    const cnMult = Number(STATE.config.cn_mult || 1.0);
    const items = (STATE.market?.top_items || []).filter((it) => {
      if (!q) return true;
      return `${it.name_cn || ""} ${it.name_en || ""} ${it.category || ""}`.toLowerCase().includes(q);
    }).slice(0, 20);

    if (!items.length) {
      box.innerHTML = `<div class="dim" style="padding:10px;text-align:center">暂无匹配通货</div>`;
      return;
    }
    box.innerHTML = `
      <table class="data-table">
        <thead><tr><th>名称</th><th>神圣价</th><th>崇高价</th><th>7日</th></tr></thead>
        <tbody>
          ${items.map((it) => {
            const d = Number(it.divine || 0) * (isCn ? cnMult : 1.0);
            const e = isCn ? d * cnDe : Number(it.exalted || 0);
            const ch = Number(it.change_7d_pct || 0);
            return `
              <tr>
                <td><strong>${esc(it.name_cn || it.name_en)}</strong></td>
                <td class="mono" style="color:var(--gold-bright)">${d.toFixed(d >= 1 ? 2 : 3)} D</td>
                <td class="mono">${e.toFixed(1)} E</td>
                <td class="mono" style="color:${ch >= 0 ? "var(--emerald)" : "var(--crimson-bright)"}">${ch >= 0 ? "+" : ""}${ch.toFixed(0)}%</td>
              </tr>`;
          }).join("")}
        </tbody>
      </table>`;
  }

  async function sendCurrentToWebAI() {
    const raw = STATE.lastPriceRes?.parsed?.raw_text || "";
    const res = await apiCall("open_in_poe2lab_ai", raw);
    toast(res?.message || "已复制装备并打开流放实验室网页版");
  }

  /* ==================== All-in-One Patch, Filter & Localization Center (v1.2.0) ==================== */
  function renderPatchesOverview(ov) {
    if (!ov) return;
    STATE.patches = ov;
    const gInp = document.getElementById("patch-game-dir");
    const dInp = document.getElementById("patch-docs-dir");
    const procPill = document.getElementById("patch-proc-pill");
    const chipsBox = document.getElementById("patch-detected-chips");
    if (gInp && document.activeElement !== gInp) gInp.value = ov.game_dir || "";
    if (dInp) dInp.value = ov.documents_dir || "";
    if (procPill) {
      if (ov.poe2_running) {
        procPill.textContent = `游戏运行中 (${(ov.poe2_procs || []).join(",")}) · 写入前请先退出`;
        procPill.className = "pill pill-crimson";
      } else {
        procPill.textContent = "游戏未运行 · 可安全写入";
        procPill.className = "pill pill-emerald";
      }
    }
    if (chipsBox) {
      const installs = ov.installations || [];
      chipsBox.innerHTML = installs.length
        ? installs.map((it) => `
            <button type="button" class="btn btn-sm ${it.path === ov.game_dir ? "btn-cyan" : "btn-ghost"}" style="font-size:11px;padding:2px 7px" data-gdir="${esc(it.path)}" onclick="PoE2OverlayUI.saveGameDir(this.dataset.gdir)">
              ${esc(it.label.split("（")[0])}
            </button>`).join("")
        : '<span class="dim" style="font-size:11.5px">未在默认盘符自动扫到游戏根目录（点右侧「浏览选择」指定即可）</span>';
    }

    // Sync filter language selector with current realm automatically
    const pfLang = document.getElementById("pf-lang");
    if (pfLang && !pfLang.dataset.touched) {
      pfLang.value = STATE.config.realm === "cn" ? "cn_zh" : "global_en";
    }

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

  /* ==================== v2.3.0 Native In-Game Full Functional Patch Suite ==================== */
  const PRICE_PATCH_PRESETS = {
    recommended: {
      name: "终极推荐全开",
      include_icon_overhaul: true,
      include_uncut_gems: true,
      icon_show_price: true,
      icon_style: "banana_art",
      include_currency: true,
      include_uniques: true,
      include_waystones: true,
      include_map_hazards: true,
      include_tablets: true,
      include_affix_tiers: true,
      include_expedition_trials: true,
      include_minimap_boost: true,
      include_item_purposes: true,
      include_craft_bases: true,
      csd_mode: "color_and_tag",
      min_exalted: 2,
      style: "prefix",
    },
    pure_color_visual: {
      name: "纯变色极净兼容",
      include_icon_overhaul: true,
      include_uncut_gems: true,
      icon_show_price: true,
      icon_style: "banana_art",
      include_currency: true,
      include_uniques: true,
      include_waystones: true,
      include_map_hazards: true,
      include_tablets: true,
      include_affix_tiers: true,
      include_expedition_trials: true,
      include_minimap_boost: true,
      include_item_purposes: false,
      include_craft_bases: false,
      csd_mode: "color_only",
      min_exalted: 2,
      style: "prefix",
    },
    clean_price: {
      name: "极简物价 + 图标",
      include_icon_overhaul: true,
      include_uncut_gems: true,
      icon_show_price: true,
      icon_style: "banana_art",
      include_currency: true,
      include_uniques: true,
      include_waystones: true,
      include_map_hazards: true,
      include_tablets: true,
      include_affix_tiers: false,
      include_expedition_trials: false,
      include_minimap_boost: false,
      include_item_purposes: false,
      include_craft_bases: false,
      csd_mode: "color_and_tag",
      min_exalted: 2,
      style: "prefix",
    },
  };

  function _readPricePatchFormOpts() {
    return {
      include_icon_overhaul: Boolean(document.getElementById("pp-inc-icons")?.checked),
      include_uncut_gems: Boolean(document.getElementById("pp-inc-uncut-gems")?.checked),
      icon_show_price: Boolean(document.getElementById("pp-inc-icon-price")?.checked),
      icon_style: String(document.getElementById("pp-icon-style")?.value || "banana_art"),
      include_currency: Boolean(document.getElementById("pp-inc-currency")?.checked),
      include_uniques: Boolean(document.getElementById("pp-inc-uniques")?.checked),
      include_waystones: Boolean(document.getElementById("pp-inc-waystones")?.checked),
      include_map_hazards: Boolean(document.getElementById("pp-inc-hazards")?.checked),
      include_tablets: Boolean(document.getElementById("pp-inc-tablets")?.checked),
      include_affix_tiers: Boolean(document.getElementById("pp-inc-affix-tiers")?.checked),
      include_expedition_trials: Boolean(document.getElementById("pp-inc-expedition")?.checked),
      include_minimap_boost: Boolean(document.getElementById("pp-inc-minimap")?.checked),
      include_item_purposes: Boolean(document.getElementById("pp-inc-purposes")?.checked),
      include_craft_bases: Boolean(document.getElementById("pp-inc-craft-bases")?.checked),
      csd_mode: String(document.getElementById("pp-csd-mode")?.value || "color_and_tag"),
      min_exalted: Number(document.getElementById("pp-min-ex")?.value || 2),
      style: String(document.getElementById("pp-style")?.value || "prefix"),
      target_lang: String(document.getElementById("pp-lang")?.value || "auto"),
      custom_rules: _cloneCustomRules(PP_CUSTOM.rules),
    };
  }

  function _applyPricePatchFormOpts(opts) {
    if (!opts || typeof opts !== "object") return;
    const setChk = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.checked = Boolean(v); };
    const setVal = (id, v) => { const el = document.getElementById(id); if (el && v !== undefined) el.value = String(v); };
    setChk("pp-inc-icons", opts.include_icon_overhaul);
    setChk("pp-inc-uncut-gems", opts.include_uncut_gems);
    setChk("pp-inc-icon-price", opts.icon_show_price);
    setVal("pp-icon-style", opts.icon_style);
    setChk("pp-inc-currency", opts.include_currency);
    setChk("pp-inc-uniques", opts.include_uniques);
    setChk("pp-inc-waystones", opts.include_waystones);
    setChk("pp-inc-hazards", opts.include_map_hazards);
    setChk("pp-inc-tablets", opts.include_tablets);
    setChk("pp-inc-affix-tiers", opts.include_affix_tiers);
    setChk("pp-inc-expedition", opts.include_expedition_trials);
    setChk("pp-inc-minimap", opts.include_minimap_boost);
    setChk("pp-inc-purposes", opts.include_item_purposes);
    setChk("pp-inc-craft-bases", opts.include_craft_bases);
    setVal("pp-csd-mode", opts.csd_mode);
    setVal("pp-min-ex", opts.min_exalted);
    setVal("pp-style", opts.style);
    setVal("pp-lang", opts.target_lang);
    if (opts.custom_rules && typeof opts.custom_rules === "object") {
      PP_CUSTOM.rules = _cloneCustomRules(opts.custom_rules);
      renderPatchCustomizer();
    }
  }

  function applyPricePatchPreset(presetKey) {
    const preset = PRICE_PATCH_PRESETS[presetKey];
    if (!preset) return;
    _applyPricePatchFormOpts(preset);
    toast(`已切换至「${preset.name}」，点击下方按钮立即写入客户端！`);
  }

  function _pillClassForSample(s) {
    if (s.includes("☠") || s.includes("⚠")) return "pill-crimson";
    if (s.includes("T0") || s.includes("T1") || s.includes("顶") || s.includes("D]") || s.includes("神圣石") || s.includes("神聖石")) return "pill-gold";
    if (s.includes("★") || s.includes("✦") || s.includes("洗最低阶") || s.includes("涂油")) return "pill-emerald";
    return "pill-cyan";
  }

  function _formatPatchMetaLine(meta) {
    if (!meta || !meta.updated_at) return "";
    const mods = Array.isArray(meta.enabled_modules) && meta.enabled_modules.length ? `已启用：${meta.enabled_modules.join(" · ")}` : "";
    const parts = [
      `重绘图标 ${meta.icons_patched || 0}张`,
      `通货/物品 ${meta.base_items_patched || 0}`,
      `词缀真彩 ${(meta.hazards_and_affixes_patched || 0) + (meta.waystone_yield_patched || 0)}`,
      `碑牌 ${meta.tablet_mods_patched || 0}`,
      `探险/箱 ${meta.expedition_chest_patched || 0}`,
      `小地图 ${meta.minimap_icons_patched || 0}`,
    ];
    return `<div class="dim" style="margin-top:4px">更新：${esc(meta.updated_at)} · 1D=${esc(meta.d2e)}E · 写入 ${esc(meta.files_patched || 0)} 文件（${esc(parts.join(" · "))}）</div>` +
      (mods ? `<div class="dim" style="margin-top:2px;font-size:11px">${esc(mods)}</div>` : "");
  }

  function renderPricePatchUI(res) {
    if (!res) return;
    if (res.custom_catalog) PP_CUSTOM.catalog = res.custom_catalog;
    if (res.options) _applyPricePatchFormOpts(res.options);
    const pill = document.getElementById("pp-state-pill");
    const info = document.getElementById("pp-client-info");
    const log = document.getElementById("pp-status-log");
    const smpBox = document.getElementById("pp-samples-box");

    if (pill) {
      if (res.state === "patched") {
        pill.textContent = "已启用 1.0 终极补丁";
        pill.className = "pill pill-emerald";
      } else if (res.state === "original") {
        pill.textContent = "原版未打补丁";
        pill.className = "pill pill-cyan";
      } else if (res.state === "game_updated") {
        pill.textContent = "游戏已更新 · 建议刷新补丁";
        pill.className = "pill pill-gold";
      } else if (res.state === "game_running") {
        pill.textContent = "游戏运行中 · 请先退出";
        pill.className = "pill pill-crimson";
      } else if (res.state === "missing_dir") {
        pill.textContent = "请先选择游戏目录";
        pill.className = "pill pill-gold";
      } else {
        pill.textContent = res.ok ? "就绪" : "检测异常";
        pill.className = res.ok ? "pill pill-cyan" : "pill pill-crimson";
      }
    }

    if (info && res.client_kind) {
      const kindLbl = res.client_kind === "ggpk" ? "官网独立端 (Content.ggpk)" : "Bundles2 客户端 (Steam / Epic / WeGame)";
      const langs = (res.languages_found || []).join(", ") || "自动";
      info.textContent = `已识别：${kindLbl} · 内含 ${Number(res.file_count || 0).toLocaleString()} 个资源 · 语言表：${langs}`;
    }

    const meta = res.meta || res.last_meta || {};
    if (log) {
      if (res.error) {
        log.innerHTML = `<div style="color:var(--crimson-bright);font-weight:600">⚠ ${esc(res.error)}</div>`;
      } else if (res.message) {
        log.innerHTML = `<div style="color:var(--emerald);font-weight:600">✓ ${esc(res.message)}</div>` + _formatPatchMetaLine(meta);
      } else if (res.ok) {
        const bakTxt = res.has_backup ? "已存在 SHA-256 原始索引备份（支持一键 100% 无损还原）" : "首次写入时将自动备份原始 _.index.bin";
        log.innerHTML = `<div><strong>客户端状态：</strong>${res.is_patched ? "<span style='color:var(--emerald)'>已启用流放实验室 1.0 终极全功能补丁</span>" : "原版客户端（尚未写入补丁）"}</div>` +
          `<div class="dim" style="margin-top:4px">${bakTxt} · 索引校验：<code>${esc((res.index_sha256 || "").slice(0, 16))}</code></div>` +
          _formatPatchMetaLine(meta);
      }
    }

    if (smpBox && Array.isArray(meta.samples) && meta.samples.length) {
      smpBox.innerHTML = meta.samples.map((s) => `<span class="pill ${_pillClassForSample(s)}">${esc(s)}</span>`).join("");
    }
  }

  async function checkPricePatchStatus() {
    const log = document.getElementById("pp-status-log");
    if (log) log.textContent = "正在只读体检游戏目录与 _.index.bin 索引状态…";
    const gdir = document.getElementById("patch-game-dir")?.value || "";
    const res = await apiCall("get_price_patch_status", gdir);
    renderPricePatchUI(res);
    return res;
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
    wrap.classList.remove("is-running", "is-done", "is-error");
    wrap.classList.add(status === "done" ? "is-done" : (status === "error" ? "is-error" : "is-running"));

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
    }
  }

  async function applyPricePatchNow() {
    const btn = document.getElementById("btn-pp-apply");
    const btnChk = document.getElementById("btn-pp-check");
    const btnRst = document.getElementById("btn-pp-restore");
    const log = document.getElementById("pp-status-log");
    if (btn) { btn.disabled = true; btn.textContent = "写入补丁中…"; }
    if (btnChk) btnChk.disabled = true;
    if (btnRst) btnRst.disabled = true;
    _startPricePatchProgress("步骤 1/6 · 正在启动补丁任务", "正在校验运行环境与同步 1.0 实时行情…");
    if (log) log.textContent = "正在执行客户端补丁，请留意下方实时进度条，完成后即可直接启动游戏…";
    try {
      const opts = _readPricePatchFormOpts();
      const gdir = document.getElementById("patch-game-dir")?.value || "";
      const res = await apiCall("apply_price_patch", opts, gdir);
      _stopPricePatchTimer();
      if (res?.ok) {
        _setPricePatchProgressUi(100, "全部完成 · SHA-256 逐文件读回校验通过", res.message || "补丁写入成功，现在可以启动游戏！", "done");
      } else {
        _setPricePatchProgressUi(100, "写入未完成", res?.error || "写入失败", "error");
      }
      renderPricePatchUI(res);
      toast(res?.ok ? (res.message || "PoE2 1.0 终极全功能补丁写入成功！") : (res?.error || "写入失败"));
    } finally {
      _stopPricePatchTimer();
      if (btn) { btn.disabled = false; btn.textContent = "一键同步行情并写入终极补丁"; }
      if (btnChk) btnChk.disabled = false;
      if (btnRst) btnRst.disabled = false;
    }
  }

  async function restorePricePatchNow() {
    const btn = document.getElementById("btn-pp-restore");
    const btnApp = document.getElementById("btn-pp-apply");
    const btnChk = document.getElementById("btn-pp-check");
    if (btn) { btn.disabled = true; btn.textContent = "正在无损还原…"; }
    if (btnApp) btnApp.disabled = true;
    if (btnChk) btnChk.disabled = true;
    _startPricePatchProgress("步骤 1/3 · 正在无损还原客户端", "正在校验 SHA-256 原版索引备份并清理补丁包…");
    try {
      const gdir = document.getElementById("patch-game-dir")?.value || "";
      const res = await apiCall("restore_price_patch", gdir);
      _stopPricePatchTimer();
      if (res?.ok) {
        _setPricePatchProgressUi(100, "还原完成 · 100% 恢复原版", res.message || "已无损还原原始游戏索引！", "done");
      } else {
        _setPricePatchProgressUi(100, "还原未完成", res?.error || "还原失败", "error");
      }
      renderPricePatchUI(res);
      toast(res?.ok ? (res.message || "已 100% 无损还原原始游戏索引！") : (res?.error || "还原失败"));
    } finally {
      _stopPricePatchTimer();
      if (btn) { btn.disabled = false; btn.textContent = "一键 100% 无损还原"; }
      if (btnApp) btnApp.disabled = false;
      if (btnChk) btnChk.disabled = false;
    }
  }

  function jumpToPricePatch() {
    switchTab("patches");
    switchSubTab("patches", "price_patch");
    checkPricePatchStatus();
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
    if (PP_CUSTOM.saveTimer) clearTimeout(PP_CUSTOM.saveTimer);
    PP_CUSTOM.saveTimer = setTimeout(async () => {
      const res = await apiCall("save_price_patch_custom_rules", PP_CUSTOM.rules);
      if (res?.ok && res.custom_rules) {
        STATE.config.price_patch_options.custom_rules = _cloneCustomRules(res.custom_rules);
      }
    }, 220);
  }

  function scrollToPatchCustomizer() {
    const el = document.getElementById("pp-custom-studio");
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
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
    toast(`已套用「${preset.name}」BD 自定义规则！可继续微调，点「保存并立即写入客户端」生效。`);
  }

  function switchCustomTab(tabKey) {
    PP_CUSTOM.activeTab = tabKey;
    const keys = ["map", "gear", "expkw"];
    keys.forEach((k) => {
      const btn = document.getElementById(`pp-ctab-${k}`);
      const panel = document.getElementById(`pp-cpanel-${k}`);
      const active = k === tabKey;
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
    const keys = ["map", "gear", "expkw"];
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
    const mapCnt = Object.keys(r.map_overrides || {}).length;
    const gearCnt = (r.gear_highlights || []).length;
    const expCnt = Object.keys(r.expedition_overrides || {}).length;
    const kwCnt = (r.custom_keywords || []).length;
    const total = mapCnt + gearCnt + expCnt + kwCnt;

    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    setTxt("pp-cnt-map", String(mapCnt));
    setTxt("pp-cnt-gear", String(gearCnt));
    setTxt("pp-cnt-expkw", String(expCnt + kwCnt));

    const presetName = PP_CUSTOM.catalog?.build_presets?.[r.build_preset]?.name || (total > 0 ? "个性化自定义" : "1.0 通用标准");
    const chk = document.getElementById("pp-custom-enabled");
    if (chk) chk.checked = r.enabled !== false;

    const summaryPill = document.getElementById("pp-custom-summary-pill");
    if (summaryPill) {
      if (!r.enabled) {
        summaryPill.textContent = "已暂停自定义（使用默认）";
        summaryPill.className = "pill";
      } else if (total > 0) {
        summaryPill.textContent = `${presetName} · 图 ${mapCnt} / 装 ${gearCnt} / 探 ${expCnt} / 词 ${kwCnt}`;
        summaryPill.className = "pill pill-emerald";
      } else {
        summaryPill.textContent = "1.0 通用标准（未添加额外覆盖）";
        summaryPill.className = "pill pill-gold";
      }
    }
    const stripMeta = document.getElementById("pp-custom-strip-meta");
    if (stripMeta) {
      stripMeta.textContent = !r.enabled
        ? "（已暂停）"
        : (total > 0 ? `（${presetName}：地图 ${mapCnt} · 装备 ${gearCnt} · 探险/词 ${expCnt + kwCnt}）` : "（当前为 1.0 通用标准 · 点右侧按自己 BD 定制）");
    }

    // 高亮当前激活的 BD 预设按钮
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

    // 1) 地图实时预览：优先展示用户自定义为 lethal / safe / none 的样本，补足 5 条
    const mapLines = [];
    const pushMapLine = (m, lvl, isCustom) => {
      if (mapLines.length >= 5) return;
      const baseTxt = m.sample_zh || m.name;
      if (lvl === "none") {
        mapLines.push(`<div class="pp-poe-mod-line vanilla">${esc(baseTxt)}</div>`);
        return;
      }
      const hex = lvl === "lethal" ? "#FF3737" : (lvl === "caution" ? "#FE9900" : "#8DF14F");
      const badge = lvl === "lethal"
        ? (isCustom ? `☠BD高危·${m.short}` : `☠致命·${m.short}`)
        : (lvl === "caution"
          ? (isCustom ? `⚠BD注意·${m.short}` : `⚠注意·${m.short}`)
          : `✦BD安全·${m.short}`);
      mapLines.push(`<div class="pp-poe-mod-line" style="color:${hex}">${esc(baseTxt)}${showTag ? ` [${esc(badge)}]` : ""}</div>`);
    };

    const customLethal = mods.filter((m) => mapOv[m.id] === "lethal");
    const customSafe = mods.filter((m) => mapOv[m.id] === "safe" || mapOv[m.id] === "none");
    const customCaution = mods.filter((m) => mapOv[m.id] === "caution");
    customLethal.slice(0, 2).forEach((m) => pushMapLine(m, "lethal", true));
    customSafe.slice(0, 2).forEach((m) => pushMapLine(m, mapOv[m.id], true));
    customCaution.slice(0, 1).forEach((m) => pushMapLine(m, "caution", true));
    // 始终保留一条翠绿收益词缀作对比
    if (mapLines.length < 5) {
      mapLines.push(`<div class="pp-poe-mod-line" style="color:#4AE63A">区域掉落物品稀有度提高 86%${showTag ? " [★高收益·稀有度]" : ""}</div>`);
    }
    for (const m of mods) {
      if (mapLines.length >= 5) break;
      if (mapOv[m.id]) continue;
      pushMapLine(m, m.default_level || "caution", false);
    }
    mapBox.innerHTML = mapLines.join("");

    // 2) 装备实时预览：展示用户勾选的需求词缀 + 自由关键词 + 一条普通蓝字作对照
    const gearLines = [];
    const gearById = Object.fromEntries((cat.gear_affixes || []).map((g) => [g.id, g]));
    if (r.enabled && Array.isArray(r.gear_highlights) && r.gear_highlights.length) {
      r.gear_highlights.slice(0, 4).forEach((hl) => {
        const g = gearById[hl.id];
        if (!g) return;
        const hex = PP_COLOR_HEX[hl.color] || "#FFC800";
        const minHint = Number(hl.min_val || 0) > 0 ? ` (≥${hl.min_val})` : "";
        const tagTxt = showTag ? ` [${hl.tag || `★${g.short}`}]` : "";
        gearLines.push(`<div class="pp-poe-mod-line" style="color:${hex}">${esc(g.sample_zh)}${esc(tagTxt)}<span class="dim" style="font-size:10px;margin-left:4px">${esc(minHint)}</span></div>`);
      });
    }
    if (r.enabled && Array.isArray(r.custom_keywords)) {
      r.custom_keywords.filter((k) => k.scope === "gear").slice(0, 2).forEach((k) => {
        if (gearLines.length >= 4) return;
        const hex = PP_COLOR_HEX[k.color] || "#FFC800";
        const tagTxt = showTag ? ` [${k.tag}]` : "";
        gearLines.push(`<div class="pp-poe-mod-line" style="color:${hex}">包含「${esc(k.keyword)}」的词缀${esc(tagTxt)}</div>`);
      });
    }
    if (!gearLines.length) {
      gearLines.push(`<div class="pp-poe-mod-line" style="color:#FFC800">移动速度提高 35%${showTag ? " [T1移速]" : ""}</div>`);
      gearLines.push(`<div class="pp-poe-mod-line" style="color:#E39EFF">闪电抗性 +38%${showTag ? " [T2电抗]" : ""}</div>`);
      gearLines.push(`<div class="pp-poe-mod-line" style="color:#0EBAFF">所有技能等级 +1${showTag ? " [核心+1]" : ""}</div>`);
    }
    gearLines.push(`<div class="pp-poe-mod-line vanilla">+22 生命回复（未达标/未勾选保持原版蓝字）</div>`);
    gearBox.innerHTML = gearLines.join("");
  }

  function renderCustomBdPresetsBar() {
    const bar = document.getElementById("pp-bd-preset-bar");
    const cat = PP_CUSTOM.catalog;
    if (!bar || !cat?.build_presets) return;
    const entries = Object.entries(cat.build_presets);
    bar.innerHTML = `<span class="dim" style="font-size:11.5px;margin-right:2px">一键 BD 方案：</span>` + entries.map(([k, p]) => {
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
    const cats = ["全部", ...new Set(allMods.map((m) => m.cat)), "仅看已定制"];
    if (chipsBox) {
      chipsBox.innerHTML = cats.map((c) => `
        <button type="button" class="pp-cat-chip ${PP_CUSTOM.mapCat === c ? "active" : ""}" onclick="PoE2OverlayUI.setCustomMapCat('${esc(c)}')">${esc(c)}</button>
      `).join("");
    }

    const q = (document.getElementById("pp-map-search")?.value || "").trim().toLowerCase();
    const ov = PP_CUSTOM.rules.map_overrides || {};
    const filtered = allMods.filter((m) => {
      const isMod = Object.prototype.hasOwnProperty.call(ov, m.id);
      if (PP_CUSTOM.mapCat === "仅看已定制" && !isMod) return false;
      if (PP_CUSTOM.mapCat !== "全部" && PP_CUSTOM.mapCat !== "仅看已定制" && m.cat !== PP_CUSTOM.mapCat) return false;
      if (q && !(m.name.toLowerCase().includes(q) || m.short.toLowerCase().includes(q) || (m.desc || "").toLowerCase().includes(q) || m.cat.toLowerCase().includes(q))) return false;
      return true;
    });

    if (!filtered.length) {
      listBox.innerHTML = `<div class="dim" style="grid-column:1/-1;text-align:center;padding:18px;font-size:12px">没有匹配的地图词缀，试试清空搜索词或切回「全部」。</div>`;
      return;
    }

    listBox.innerHTML = filtered.map((m) => {
      const isMod = Object.prototype.hasOwnProperty.call(ov, m.id);
      const curLvl = isMod ? ov[m.id] : m.default_level;
      return `
        <div class="pp-map-row ${isMod ? "is-modified" : ""}">
          <div class="pp-map-row-top">
            <span class="pp-mod-name">${esc(m.name)}</span>
            <span class="dim" style="font-size:10px;flex-shrink:0">${isMod ? "已定制" : esc(m.cat)}</span>
          </div>
          <div class="pp-mod-desc">${esc(m.desc || "")}</div>
          <div class="pp-lvl-seg" role="group" aria-label="${esc(m.name)} 危安等级">
            <button type="button" class="pp-lvl-btn ${curLvl === "lethal" ? "active-lethal" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','lethal')">☠ 红危</button>
            <button type="button" class="pp-lvl-btn ${curLvl === "caution" ? "active-caution" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','caution')">⚠ 橙警</button>
            <button type="button" class="pp-lvl-btn ${curLvl === "safe" ? "active-safe" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','safe')">✦ 安全</button>
            <button type="button" class="pp-lvl-btn ${curLvl === "none" ? "active-none" : ""}" onclick="PoE2OverlayUI.setCustomMapOverride('${esc(m.id)}','none')">○ 忽略</button>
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
    if (!tag) tag = (scope === "map" && color === "red") ? "☠自定高危" : "★自定高亮";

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
            <div class="pp-map-row-top">
              <span class="pp-mod-name">${esc(e.name)}</span>
              <span class="dim" style="font-size:10px">${isMod ? "已定制" : "默认"}</span>
            </div>
            <div class="pp-lvl-seg" style="grid-template-columns:repeat(3,minmax(0,1fr))">
              <button type="button" class="pp-lvl-btn ${curLvl === "lethal" ? "active-lethal" : ""}" onclick="PoE2OverlayUI.setCustomExpOverride('${esc(e.id)}','lethal')">☠ 必避红</button>
              <button type="button" class="pp-lvl-btn ${curLvl === "safe" ? "active-safe" : ""}" onclick="PoE2OverlayUI.setCustomExpOverride('${esc(e.id)}','safe')">✦ BD无视</button>
              <button type="button" class="pp-lvl-btn ${curLvl === "none" ? "active-none" : ""}" onclick="PoE2OverlayUI.setCustomExpOverride('${esc(e.id)}','none')">○ 不染色</button>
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
        toast("导入自定义补丁方案成功！点「保存并立即写入客户端」即可生效。");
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

  async function runClientZh(action) {
    const logEl = document.getElementById("patch-zh-log");
    const badge = document.getElementById("patch-zh-badge");
    if (action === "apply") {
      const okConfirm = Boolean(document.getElementById("patch-zh-confirm")?.checked);
      if (!okConfirm) {
        toast("请先勾选上方「我已完全退出游戏并知晓风险提示」确认框");
        return;
      }
    }
    const gdir = (document.getElementById("patch-game-dir")?.value || "").trim();
    if (logEl) logEl.textContent = action === "status" ? "正在只读体检 Bundles2 资源完整性，请稍候…" : "正在校验并处理 Bundles2 汉化资源（约 3–10 秒），请勿关闭程序…";
    const res = await apiCall("run_client_zh_patch", action, gdir);
    if (!res) { toast("请在桌面版 EXE 中运行客户端汉化"); return; }
    if (logEl) logEl.textContent = res.output || res.error || "已完成";
    if (badge) {
      if (res.state === "patched") {
        badge.textContent = "已安装繁中+字幕";
        badge.className = "pill pill-emerald";
      } else if (res.state === "original") {
        badge.textContent = "原版未打补丁";
        badge.className = "pill pill-cyan";
      } else {
        badge.textContent = res.ok ? "检查完成" : "需处理";
        badge.className = "pill " + (res.ok ? "pill-gold" : "pill-crimson");
      }
    }
    toast(res.ok ? (action === "apply" ? "客户端中文与过场字幕安装完成！" : (action === "restore" ? "已无损还原为 Steam 原版！" : "只读体检完成")) : (res.error || "执行未完成"));
    refreshPatches();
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
    const rt = STATE.market?.rates || {};
    const isCn = STATE.config.realm === "cn";
    const d2e = Math.max(1, isCn ? Number(STATE.config.cn_de_rate || 180) : Number(rt.divine_to_exalted || 150));
    const d2c = Math.max(1, Number(rt.divine_to_chaos || 60));

    let div = amt;
    if (unit === "chaos") div = amt / d2c;
    else if (unit === "exalted") div = amt / d2e;

    out.innerHTML =
      `<strong style="color:var(--gold-bright)">${div.toFixed(div >= 1 ? 2 : 3)} 神圣(D)</strong>` +
      ` &nbsp;≈&nbsp; <strong style="color:var(--cyan-bright)">${(div * d2c).toFixed(1)} 混沌(C)</strong>` +
      ` &nbsp;≈&nbsp; <strong>${(div * d2e).toFixed(1)} 崇高(E)</strong>`;
  }

  function setRegexLang(lang) {
    STATE.regexLang = lang === "en" ? "en" : "cn";
    renderRegexBuilder();
  }

  function toggleRegexOpt(id) {
    if (STATE.regexSelected.has(id)) STATE.regexSelected.delete(id);
    else STATE.regexSelected.add(id);
    renderRegexBuilder();
  }

  function clearRegex() {
    STATE.regexSelected.clear();
    renderRegexBuilder();
  }

  function renderRegexBuilder() {
    const grid = document.getElementById("regex-options-grid");
    const out = document.getElementById("regex-output");
    const lenLbl = document.getElementById("regex-len-lbl");
    const bCn = document.getElementById("rx-lang-cn");
    const bEn = document.getElementById("rx-lang-en");
    if (bCn) bCn.className = "btn btn-sm " + (STATE.regexLang === "cn" ? "btn-primary" : "btn-ghost");
    if (bEn) bEn.className = "btn btn-sm " + (STATE.regexLang === "en" ? "btn-primary" : "btn-ghost");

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

    const avoids = [];
    const wants = [];
    REGEX_PRESETS.forEach((p) => {
      if (!STATE.regexSelected.has(p.id)) return;
      const tok = STATE.regexLang === "en" ? p.en : p.cn;
      if (p.kind === "avoid") avoids.push(tok);
      else wants.push(tok);
    });
    const parts = [];
    if (avoids.length) parts.push(`"!${avoids.join("|")}"`);
    if (wants.length) parts.push(`"${wants.join("|")}"`);
    const regexStr = parts.join(" ");
    if (out) out.value = regexStr;
    if (lenLbl) {
      lenLbl.textContent = `${regexStr.length} / 250 字符`;
      lenLbl.style.color = regexStr.length > 250 ? "var(--crimson-bright)" : "var(--emerald)";
    }
  }

  async function copyRegex() {
    const val = document.getElementById("regex-output")?.value || "";
    if (!val) { toast("请先勾选至少一个词缀条件"); return; }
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
    setVal("set-cn-de", c.cn_de_rate || 180);
    setVal("set-cn-mult", c.cn_mult || 1.0);
    setVal("set-pob-class", c.pob_class || "锐眼");
    setVal("set-pob-skill", c.pob_skill || "闪电箭");
    setVal("set-pob-code", c.pob_code || "");
    setVal("set-cn-sync-token", c.cn_sync_token || "");
    const amt = document.getElementById("set-auto-multi-tier");
    if (amt) amt.checked = Boolean(c.auto_multi_tier !== false);
    const hk = document.getElementById("set-hk-enabled");
    if (hk) hk.checked = Boolean(c.hotkeys_enabled !== false);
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
      cn_de_rate: Math.max(1, Number(getVal("set-cn-de") || 180)),
      cn_mult: Math.max(0.2, Number(getVal("set-cn-mult") || 1.0)),
      pob_class: getVal("set-pob-class") || "锐眼",
      pob_skill: getVal("set-pob-skill") || "闪电箭",
      pob_code: getVal("set-pob-code"),
      cn_sync_token: getVal("set-cn-sync-token"),
      auto_multi_tier: Boolean(document.getElementById("set-auto-multi-tier")?.checked),
      hotkeys_enabled: Boolean(document.getElementById("set-hk-enabled")?.checked),
      popup_mode: Boolean(document.getElementById("set-popup-mode")?.checked),
      popup_auto_hide: Boolean(document.getElementById("set-popup-autohide")?.checked),
      popup_opacity: Number(opVal.toFixed(2)),
    };
    Object.assign(STATE.config, patch);
    await apiCall("update_config", patch);
    renderRealmAndTelemetry();
    toast("全部配置已安全保存至本机");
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

    // 顶部 UIPI / 冲突警示条
    const banner = document.getElementById("uipi-banner");
    const bannerTxt = document.getElementById("uipi-banner-text");
    if (banner) {
      if (uipi.uipi_blocked) {
        banner.hidden = false;
        if (bannerTxt) bannerTxt.textContent = "检测到《流放之路 2》正以管理员权限运行，Windows 已拦截普通权限快捷键！点右侧「一键以管理员重启」即可立即生效。";
      } else if (failCount > 0) {
        banner.hidden = false;
        const badNames = items.filter((x) => !x.disabled && !x.ok).map((x) => `${x.label}(${x.combo})`).join("、");
        if (bannerTxt) bannerTxt.textContent = `有 ${failCount} 项快捷键被其他软件占用：${badNames}。点右侧「去改键/诊断」可一键更换按键！`;
      } else {
        banner.hidden = true;
      }
    }

    // 设置页权限与状态栏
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
    if (sumTxt) {
      const last = hk.last_event && hk.last_event.at ? ` · 最近触发：${hk.last_event.key} (${hk.last_event.at})` : "";
      sumTxt.textContent = `已成功注册 ${okCount} 项，冲突 ${failCount} 项${uipi.poe2_found ? " · 已检测到运行中的 PoE2" : ""}${last}`;
    }

    // 逐行渲染 7 个热键 + 即时改键下拉框
    const root = document.getElementById("hk-table-root");
    if (!root) return;
    root.innerHTML = items.map((it) => {
      const choices = HOTKEY_CHOICES[it.key] || [it.combo || "禁用", "禁用"];
      const curVal = it.disabled ? "禁用" : (it.combo || "");
      const opts = choices.includes(curVal) ? choices : [curVal, ...choices];
      const badge = it.disabled
        ? `<span class="pill">已禁用</span>`
        : (it.ok
          ? `<span class="pill pill-emerald">✓ 已生效</span>`
          : `<span class="pill pill-crimson" title="${esc(it.error || "")}">✗ 被占用</span>`);
      return `
        <div class="hk-row ${!it.disabled && !it.ok ? "hk-err" : ""}">
          <div>
            <div style="font-weight:700;color:var(--text-main)">${esc(it.label)}</div>
            ${!it.disabled && !it.ok && it.error ? `<div style="font-size:11px;color:#FFA0A8">${esc(it.error)}</div>` : ""}
          </div>
          <select onchange="PoE2OverlayUI.rebindSingleHotkey('${esc(it.key)}', this.value)" style="padding:4px 7px;font-size:12px" class="mono">
            ${opts.map((v) => `<option value="${esc(v)}" ${v === curVal ? "selected" : ""}>${esc(v)}</option>`).join("")}
          </select>
          <div style="text-align:right">${badge}</div>
        </div>`;
    }).join("");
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

  /* ==================== Account Login & Quota Sync (v1.3.0) ==================== */
  function renderAccountUI() {
    const acc = STATE.account || {};
    const authed = Boolean(acc.authenticated && acc.user);
    const pill = document.getElementById("btn-account-pill");
    const txt = document.getElementById("acc-pill-text");
    const quota = acc.quota || {};
    const rem = typeof quota.remaining_today === "number"
      ? quota.remaining_today
      : (typeof quota.remaining === "number" ? quota.remaining : null);
    const lim = typeof quota.daily_limit === "number" ? quota.daily_limit : null;

    if (pill) pill.classList.toggle("logged-in", authed);
    if (txt) {
      if (authed) {
        const qPart = (rem !== null && lim !== null) ? ` · AI ${rem}/${lim}` : "";
        txt.textContent = `${acc.user.username || "已登录"}${qPart}`;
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
      const u = acc.user;
      const elN = document.getElementById("acc-prof-name");
      const elR = document.getElementById("acc-prof-role");
      const elE = document.getElementById("acc-prof-email");
      const elQ = document.getElementById("acc-quota-text");
      const elB = document.getElementById("acc-quota-bar");
      if (elN) elN.textContent = u.username || "—";
      if (elR) elR.textContent = u.role === "admin" ? "管理员" : "流放者";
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
      const elC = document.getElementById("acc-cloud-time");
      if (elC) {
        elC.textContent = STATE.config.cloud_last_sync ? `☁️ 上次云同步：${STATE.config.cloud_last_sync}` : "☁️ 云端漫游：已就绪";
      }
    }
  }

  function closeModals() {
    const mAcc = document.getElementById("modal-account");
    const mUpd = document.getElementById("modal-update");
    if (mAcc) mAcc.hidden = true;
    if (mUpd) mUpd.hidden = true;
  }

  function openAccountModal() {
    closeModals();
    renderAccountUI();
    const err = document.getElementById("acc-login-err");
    if (err) { err.hidden = true; err.textContent = ""; }
    const m = document.getElementById("modal-account");
    if (m) m.hidden = false;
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
        renderAccountUI();
        refreshStrategyBoard();
        toast(res.message || "账号登录成功！正在自动云同步…");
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
    renderAccountUI();
    refreshStrategyBoard();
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
        ? "一键热更新并重启 (~60KB)"
        : "一键下载新版底座并重启";
    }
  }

  function openUpdateModal() {
    closeModals();
    const err = document.getElementById("upd-err");
    if (err) { err.hidden = true; err.textContent = ""; }
    const pw = document.getElementById("upd-progress-wrap");
    if (pw) pw.hidden = true;
    renderUpdateUI();
    const m = document.getElementById("modal-update");
    if (m) m.hidden = false;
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
    if (btn) { btn.disabled = true; btn.textContent = "更新中…"; }
    if (chkBtn) chkBtn.disabled = true;
    onUpdateProgress({ pct: 6, text: "正在连接更新节点…" });
    try {
      const res = await apiCall("apply_update");
      if (res && res.ok) {
        onUpdateProgress({ pct: 100, text: res.message || "更新完成，正在重启…" });
        toast(res.message || "更新成功！");
      } else {
        if (err) { err.textContent = res?.error || "应用更新失败"; err.hidden = false; }
      }
    } finally {
      if (btn) btn.disabled = false;
      if (chkBtn) chkBtn.disabled = false;
    }
  }

  function initOfficialAiBanner() {
    const el = document.getElementById("official-ai-banner");
    if (!el) return;
    try {
      if (localStorage.getItem("poe2lab_dismiss_ai_notice_v1") === "1") {
        el.hidden = true;
      }
    } catch {}
  }

  function dismissOfficialAiBanner() {
    const el = document.getElementById("official-ai-banner");
    if (el) el.hidden = true;
    try { localStorage.setItem("poe2lab_dismiss_ai_notice_v1", "1"); } catch {}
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

  // 支持在主控台直接按 Ctrl+V 粘贴装备截图一键 AI 视觉识图查价！
  document.addEventListener("paste", (ev) => {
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
      if (res.config.price_patch_options?.custom_rules) {
        PP_CUSTOM.rules = _cloneCustomRules(res.config.price_patch_options.custom_rules);
        renderPatchCustomizer();
      }
    }
    if (res.stash) renderStash(res.stash);
    if (res.farming) renderFarmingAndHud(res.farming, null);
    if (res.vision_quota) STATE.visionQuota = res.vision_quota;
    renderCampaign();
    renderPriceAlerts();
    renderAccountUI();
    refreshStrategyBoard();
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

  /* ==================== Boot Sequence ==================== */
  async function boot() {
    initTabs();
    initOfficialAiBanner();
    const state = await apiCall("get_boot_state");
    if (state) {
      if (state.version) {
        const verEl = document.getElementById("app-ver");
        const hfTag = state.hotfix_active && state.hotfix_version ? ` · HF` : "";
        if (verEl) verEl.textContent = "v" + state.version + hfTag;
      }
      if (state.config) STATE.config = Object.assign(STATE.config, state.config);
      if (state.market && state.market.item_count) STATE.market = state.market;
      if (state.maps) STATE.maps = state.maps;
      if (state.farming) STATE.farming = state.farming;
      if (state.stash) STATE.stash = state.stash;
      if (state.patches) STATE.patches = state.patches;
      if (state.account) STATE.account = state.account;
      if (state.vision_quota) STATE.visionQuota = state.vision_quota;
      if (state.update) STATE.update = state.update;
      if (state.hotkeys) STATE.hotkeys = state.hotkeys;
      if (state.price_patch_catalog) PP_CUSTOM.catalog = state.price_patch_catalog;
      if (state.config?.price_patch_options?.custom_rules) {
        PP_CUSTOM.rules = _cloneCustomRules(state.config.price_patch_options.custom_rules);
      }
      STATE.regexLang = STATE.config.realm === "cn" ? "cn" : "en";
    }
    const csdSel = document.getElementById("pp-csd-mode");
    if (csdSel && !csdSel.dataset.previewBound) {
      csdSel.dataset.previewBound = "1";
      csdSel.addEventListener("change", () => renderCustomLivePreview());
    }
    renderPatchCustomizer();
    if (!PP_CUSTOM.catalog) {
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
    await apiCall("bag_set_visible", true);
    const lbl = mode === "stash12" ? "12×12 仓库" : (mode === "stash24" ? "24×24 大仓" : "12×5 背包");
    toast(`已呼出游戏内真镂空穿透 ${lbl} 浮层：点「校准框位」贴合游戏格子，再开「扫包」悬停按 Ctrl+C 静默贴价！`);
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
    copyRegex,
    toggleCamp,
    switchCampChar,
    addCampChar,
    setCampFilter,
    saveSettings,
    toggleSecret,
    pushCnMarketToServer,
    copyRaw,
    openUrl,
    openWebPortal,
    refreshHotkeys,
    rebindSingleHotkey,
    applyConflictFreeHotkeys,
    resetHotkeysNow,
    relaunchAsAdminNow,
    dismissOfficialAiBanner,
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
      }
    },
    openBagOverlay,
    calibrateBagGrid,
    syncBagOfficial,
    loadBagDemo,
    stepBagF2,
    appraiseTabletFromClip,
    checkPricePatchStatus,
    applyPricePatchNow,
    restorePricePatchNow,
    applyPricePatchPreset,
    onPricePatchProgress,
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
    onMapSnapshot: (snap) => renderMaps(snap),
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
