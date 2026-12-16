/* ==========================================================================
   流放实验室 · PoE2 1.0 Pro 掉落过滤专业编辑器 (window.PoE2FilterPro)
   对标 FilterBlade + 中文 AI 专属工坊：
   1. 6 档实时市价可视化分档看板（拖拽 + 键盘/按钮升降档 + 动态 D/E 价值阈值滑块）
   2. 积木式 PoE2 1.0 全条件规则编辑器（Show/Hide/Minimal + Continue 穿透 + 48 官方双语 Class
      + 1,829 底材联想 + UnidentifiedItemTier/AreaLevel/Sockets/Quality/Corrupted/HasExplicitMod
      + 拖拽与上下按钮排序 + 实时标签预览 + 一句话 AI 写过滤规则）
   3. 在线中文语音 & 16 种内置音效试听工坊（Web Audio + Web Speech 中文播报 + 本地 .wav/.mp3 上传打包）
   4. 双向专业代码编辑器 + 官服/腾讯国服 1.0 白名单实时纠错 & 一键自动修复
   5. 右侧吸顶互动掉落沙盒 + 逐行命中溯源器（AreaLevel 切换 + 粘贴游戏 Ctrl+C 装备实测 + Continue 样式链）
   6. 云端多方案管理器（最多 6 套云端切换，兼容桌面悬浮助手一键直装）+ 可分享短链弹窗
   ========================================================================== */

(function () {
  const LANES = [
    { id: "t00", label: "T00 镜子 / 巅峰大货", hint: "最高声效与光柱", dot: "#ff4d6d" },
    { id: "t0", label: "T0 神圣石级", hint: "核心高价通货/预兆", dot: "#f2ce84" },
    { id: "t1", label: "T1 高价通货 / 预兆", hint: "主力必捡收益", dot: "#ff9a3c" },
    { id: "t2", label: "T2 常用做装通货", hint: "崇高/点金/富豪/瓦尔", dot: "#5ce6db" },
    { id: "t3", label: "T3 常规低价通货", hint: "后期可按严格度隐藏", dot: "#9aa0aa" },
    { id: "hide", label: "Hide 隐藏不显", hint: "刷图彻底屏蔽", dot: "#d64550" },
  ];

  const VOICE_TIERS = [
    { key: "t00", label: "T00 镜子 / 巅峰", defText: "大货降临，快捡魔镜" },
    { key: "t0", label: "T0 神圣石级", defText: "神圣石掉落" },
    { key: "t1", label: "T1 高价通货 / 预兆", defText: "高价通货掉落" },
    { key: "t2", label: "T2 主力做装通货", defText: "常用通货" },
    { key: "unique", label: "热门传奇暗金", defText: "传奇暗金掉落" },
    { key: "waystone", label: "T15-T16 高阶引路石", defText: "高阶引路石" },
    { key: "unid_hi", label: "未鉴定 T4-T5 高阶装", defText: "高阶未鉴定极品" },
    { key: "build_base", label: "BD 专属做装底材", defText: "极品做装底材" },
  ];

  const BEAM_HEX = {
    Red: "#ff4858", Yellow: "#ffd25a", White: "#f2f4fa", Orange: "#ff9a3c",
    Brown: "#d8843c", Purple: "#c678ff", Cyan: "#5ce6db", Green: "#5cd692",
    Blue: "#6ca8ff", Pink: "#ff72c6", Grey: "#9aa0aa",
  };

  const BEAM_OPTS = [
    ["", "无光柱"], ["Red", "红光柱 (永久)"], ["Yellow", "黄光柱 (永久)"],
    ["Purple", "紫光柱 (永久)"], ["Cyan", "青光柱 (永久)"], ["Green", "绿光柱 (永久)"],
    ["Pink", "粉光柱 (永久)"], ["Blue", "蓝光柱 (永久)"],
    ["White Temp", "白光柱 (短暂)"], ["Orange Temp", "橙光柱 (短暂)"], ["Brown Temp", "棕光柱 (短暂)"],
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
    { lv: 8, label: "Act1 (Lv.8)" },
    { lv: 55, label: "Act4 (Lv.55)" },
    { lv: 65, label: "T1 (Lv.65)" },
    { lv: 79, label: "T15 (Lv.79)" },
    { lv: 82, label: "T16+ (Lv.82)" },
  ];

  const AI_PROMPTS = [
    "高物等 81+ 且带 2 个插槽的双弦弓用紫光柱超高亮显示",
    "未鉴定 T4 和 T5 稀有护身符和戒指用青光柱+最大字号高亮",
    "异界 T15 (区域等级 79+) 自动隐藏所有低阶魔法武器和护甲",
    "给 20 级未切割技能宝石加红光柱和 6 号爆发音效",
  ];

  const UI = {
    mode: "pro", // "quick" | "pro"
    proTab: "tiers", // "tiers" | "rules" | "sounds" | "code"
    tierSearch: "",
    tierCategory: "全部",
    ruleGroupFilter: "all",
    openRules: new Set(),
    rulePickerSearch: {}, // { [idx]: { cls: "", base: "" } }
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

  function ensureProDefaults(f) {
    if (!f.tier_thresholds || typeof f.tier_thresholds !== "object") {
      f.tier_thresholds = { t00_div: 5.0, t0_div: 0.95, t1_div: 0.2, t2_ex: 10.0, hide_below_ex: 0.0 };
    }
    if (!f.item_tier_overrides || typeof f.item_tier_overrides !== "object") f.item_tier_overrides = {};
    if (!f.unid_tier_rules || typeof f.unid_tier_rules !== "object") {
      f.unid_tier_rules = { enabled: true, min_tier: 4, classes: [] };
    }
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

  /* ==================== 顶部双模式栏 + 云端多方案切换 ==================== */
  function renderModeBar() {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const logged = typeof CURRENT_USER !== "undefined" && CURRENT_USER;
    const presetOpts = [
      `<option value="">${UI.cloudPresets.length ? "选择已存云端方案…" : (logged ? "暂无云端方案（点右侧保存）" : "登录后解锁 6 套云端方案")}</option>`,
      ...UI.cloudPresets.map(p => `<option value="${esc(p.id)}" ${p.id === UI.activePresetId ? "selected" : ""}>☁️ ${esc(p.name)} (${p.server_lang === "cn_zh" ? "国服" : "国际服"}·档${p.strictness})</option>`),
    ].join("");

    return `
      <div class="fp-mode-bar">
        <div class="fp-mode-left">
          <div class="fp-mode-switch" role="tablist" aria-label="过滤编辑器模式">
            <button type="button" class="fp-mode-btn ${UI.mode === "pro" ? "active" : ""}" role="tab" aria-selected="${UI.mode === "pro"}" onclick="PoE2FilterPro.setMode('pro')">
              🎛 专业编辑器 Pro Studio
            </button>
            <button type="button" class="fp-mode-btn ${UI.mode === "quick" ? "active" : ""}" role="tab" aria-selected="${UI.mode === "quick"}" onclick="PoE2FilterPro.setMode('quick')">
              ⚡ 快速向导模式
            </button>
          </div>

          <div class="wk-seg" aria-label="客户端语言">
            <button type="button" class="${f.server_lang === "global_en" ? "active" : ""}" onclick="PoE2Workshop.setFilterField('server_lang','global_en')">国际服 EN</button>
            <button type="button" class="${f.server_lang === "cn_zh" ? "active" : ""}" onclick="PoE2Workshop.setFilterField('server_lang','cn_zh')">国服简体 CN</button>
          </div>

          <select class="wk-select" style="width:155px;padding:5px 8px;font-size:12px" aria-label="快速切换严格度" onchange="PoE2Workshop.setStrictness(Number(this.value))">
            ${(cat.strictness_presets || []).map(p => `<option value="${p.level}" ${f.strictness === p.level ? "selected" : ""}>${esc(p.name)}</option>`).join("")}
          </select>

          <select class="wk-select" style="width:176px;padding:5px 8px;font-size:12px;white-space:nowrap" aria-label="快速切换配色主题" onchange="PoE2Workshop.setFilterField('theme',this.value)">
            ${Object.entries(cat.themes || {}).map(([tid, th]) => `<option value="${esc(tid)}" ${f.theme === tid ? "selected" : ""}>🎨 ${esc(th.name)}</option>`).join("")}
          </select>
        </div>

        <div class="fp-mode-right">
          <select class="wk-select" id="fp-preset-sel" style="width:190px;padding:5px 8px;font-size:12px" aria-label="云端多方案切换" onchange="PoE2FilterPro.loadCloudPreset(this.value)">
            ${presetOpts}
          </select>
          <button type="button" class="btn btn-gold-outline" style="padding:5px 10px;font-size:12px" onclick="PoE2FilterPro.saveCurrentCloudPreset()" title="保存为云端方案（最多 6 套），桌面悬浮助手可一键直装">☁️ 存云端方案</button>
          <button type="button" class="btn" style="padding:5px 10px;font-size:12px" onclick="PoE2FilterPro.openShareDialog()" title="生成永久短链，群友点开直接导入 Pro 编辑器">🔗 分享短链</button>
        </div>
      </div>
    `;
  }

  function renderRoot() {
    const host = document.getElementById("wkpane-filter");
    if (!host || !CTX?.getCatalog()) return;
    if (!UI.cloudLoaded && typeof CURRENT_USER !== "undefined" && CURRENT_USER) {
      UI.cloudLoaded = true;
      fetchCloudPresets();
    }
    if (UI.mode === "quick") {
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
          <div class="fp-subtabs" role="tablist" aria-label="Pro 掉落过滤专业模块">
            <button type="button" class="fp-tab-btn ${UI.proTab === "tiers" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "tiers"}" onclick="PoE2FilterPro.setProTab('tiers')">
              📊 市价分档看板 ${ovCnt ? `<span class="fp-tab-badge ok">手调 ${ovCnt}</span>` : ""}
            </button>
            <button type="button" class="fp-tab-btn ${UI.proTab === "rules" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "rules"}" onclick="PoE2FilterPro.setProTab('rules')">
              🧩 积木 &amp; AI 规则 <span class="fp-tab-badge">${ruleCnt}</span>
            </button>
            <button type="button" class="fp-tab-btn ${UI.proTab === "sounds" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "sounds"}" onclick="PoE2FilterPro.setProTab('sounds')">
              🔊 音效 &amp; 中文语音 ${voiceCnt ? `<span class="fp-tab-badge ok">${voiceCnt}</span>` : ""}
            </button>
            <button type="button" class="fp-tab-btn ${UI.proTab === "code" ? "active" : ""}" role="tab" aria-selected="${UI.proTab === "code"}" onclick="PoE2FilterPro.setProTab('code')">
              💻 源码 &amp; 1.0 纠错 <span class="fp-tab-badge ${lintCnt > 0 ? "err" : "ok"}">${lintCnt > 0 ? `${lintCnt} 报错` : "0 报错"}</span>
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

  /* ==================== TAB 1: 6 档实时市价可视化分档看板 ==================== */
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
          <div class="wk-card-title">动态价值阈值滑块（实时重算全部 ${allItems.length} 件 1.0 经济物品分档）</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.resetThresholds()">↺ 默认阈值</button>
            ${ovCnt ? `<button type="button" class="btn" style="padding:3px 9px;font-size:11.5px;color:#F5A3AA" onclick="PoE2FilterPro.clearTierOverrides()">清除 ${ovCnt} 项手调</button>` : ""}
          </div>
        </div>
        <div class="fp-threshold-grid">
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>T00 镜子级门槛</span><span class="fp-thresh-val" id="fp-th-t00">≥ ${Number(th.t00_div ?? 5).toFixed(1)} D</span></div>
            <input type="range" min="1.5" max="25" step="0.5" value="${th.t00_div ?? 5}" oninput="document.getElementById('fp-th-t00').textContent='≥ '+Number(this.value).toFixed(1)+' D';PoE2FilterPro.setThreshold('t00_div',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>T0 神圣级门槛</span><span class="fp-thresh-val" id="fp-th-t0">≥ ${Number(th.t0_div ?? 0.95).toFixed(2)} D</span></div>
            <input type="range" min="0.4" max="5" step="0.05" value="${th.t0_div ?? 0.95}" oninput="document.getElementById('fp-th-t0').textContent='≥ '+Number(this.value).toFixed(2)+' D';PoE2FilterPro.setThreshold('t0_div',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>T1 高价通货门槛</span><span class="fp-thresh-val" id="fp-th-t1">≥ ${Number(th.t1_div ?? 0.2).toFixed(2)} D</span></div>
            <input type="range" min="0.05" max="1" step="0.05" value="${th.t1_div ?? 0.2}" oninput="document.getElementById('fp-th-t1').textContent='≥ '+Number(this.value).toFixed(2)+' D';PoE2FilterPro.setThreshold('t1_div',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>T2 主力通货门槛</span><span class="fp-thresh-val" id="fp-th-t2">≥ ${Number(th.t2_ex ?? 10).toFixed(0)} E</span></div>
            <input type="range" min="1" max="80" step="1" value="${th.t2_ex ?? 10}" oninput="document.getElementById('fp-th-t2').textContent='≥ '+Number(this.value).toFixed(0)+' E';PoE2FilterPro.setThreshold('t2_ex',Number(this.value))">
          </div>
          <div class="fp-thresh-box">
            <div class="fp-thresh-hdr"><span>低于自动隐藏</span><span class="fp-thresh-val" id="fp-th-hide">${Number(th.hide_below_ex ?? 0) > 0 ? "< " + Number(th.hide_below_ex).toFixed(1) + " E" : "不隐藏"}</span></div>
            <input type="range" min="0" max="15" step="0.5" value="${th.hide_below_ex ?? 0}" oninput="document.getElementById('fp-th-hide').textContent=Number(this.value)>0?'< '+Number(this.value).toFixed(1)+' E':'不隐藏';PoE2FilterPro.setThreshold('hide_below_ex',Number(this.value))">
          </div>
        </div>
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">6 档市价物品看板（拖拽任意物品跨档，或点击 ↑ / ↓ / 隐藏 微调）</div>
          <span style="font-size:11.5px;color:var(--muted)">100% 官服白名单过滤 · 当前显示 ${filtered.length} 项</span>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:8px">
          <input class="wk-input" style="max-width:260px" placeholder="搜中文或英文通货/预兆/精华…" value="${esc(UI.tierSearch)}" oninput="PoE2FilterPro.setTierSearch(this.value)">
          <div style="display:flex;flex-wrap:wrap;gap:5px">
            ${cats.map(c => `<button type="button" class="fp-chip-btn ${UI.tierCategory === c ? "active" : ""}" onclick="PoE2FilterPro.setTierCategory('${esc(c)}')">${esc(c)}</button>`).join("")}
          </div>
        </div>

        <div class="fp-tier-board">
          ${LANES.map((lane, lIdx) => {
            const list = buckets[lane.id] || [];
            const rowsHtml = list.slice(0, 60).map(it => {
              const isOv = Boolean(f.item_tier_overrides?.[it.name_en]);
              const priceStr = it.divine >= 0.5 ? `${it.divine.toFixed(2)} D` : `${it.exalted.toFixed(1)} E`;
              return `
                <div class="fp-item-row ${isOv ? "overridden" : ""}" draggable="true"
                     ondragstart="PoE2FilterPro.onTierDragStart(event,'${esc(it.name_en)}')"
                     ondragend="PoE2FilterPro.onTierDragEnd(event)">
                  <div class="fp-item-info">
                    <div class="fp-item-name" title="${esc(it.name_cn)} (${esc(it.name_en)})">${esc(isCn ? it.name_cn : it.name_en)}</div>
                    <div class="fp-item-sub">
                      <span class="fp-item-price">${priceStr}</span>
                      <span>${esc(isCn ? it.name_en : it.name_cn)}</span>
                      ${isOv ? `<span style="color:#7ee6dd">· 已手调</span>` : ""}
                    </div>
                  </div>
                  <div class="fp-item-acts">
                    ${lIdx > 0 ? `<button type="button" class="fp-mini-btn" title="升一档 (${LANES[lIdx - 1].id.toUpperCase()})" aria-label="升一档" onclick="PoE2FilterPro.moveItemTier('${esc(it.name_en)}','${LANES[lIdx - 1].id}')">↑</button>` : ""}
                    ${lIdx < LANES.length - 1 ? `<button type="button" class="fp-mini-btn" title="降一档 (${LANES[lIdx + 1].id.toUpperCase()})" aria-label="降一档" onclick="PoE2FilterPro.moveItemTier('${esc(it.name_en)}','${LANES[lIdx + 1].id}')">↓</button>` : ""}
                    ${lane.id !== "hide" ? `<button type="button" class="fp-mini-btn danger" title="直接隐藏" aria-label="隐藏" onclick="PoE2FilterPro.moveItemTier('${esc(it.name_en)}','hide')">✕</button>` : ""}
                    ${isOv ? `<button type="button" class="fp-mini-btn" title="恢复市价自动分档" aria-label="重置" onclick="PoE2FilterPro.resetItemTier('${esc(it.name_en)}')">↺</button>` : ""}
                  </div>
                </div>
              `;
            }).join("") || `<div style="font-size:11.5px;color:var(--dim);text-align:center;padding:24px 8px">拖入任意物品到此档位</div>`;
            return `
              <div class="fp-lane" data-lane="${lane.id}"
                   ondragover="PoE2FilterPro.onTierDragOver(event)"
                   ondragleave="PoE2FilterPro.onTierDragLeave(event)"
                   ondrop="PoE2FilterPro.onTierDrop(event,'${lane.id}')">
                <div class="fp-lane-hdr">
                  <span class="fp-lane-title"><span class="fp-lane-dot" style="background:${lane.dot}"></span>${esc(lane.label)}</span>
                  <span class="fp-tab-badge">${list.length}</span>
                </div>
                <div class="fp-lane-list">${rowsHtml}${list.length > 60 ? `<div style="font-size:11px;color:var(--dim);text-align:center;padding:4px">还有 ${list.length - 60} 项，请用上方搜索精准定位</div>` : ""}</div>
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
    CTX.toast("已恢复默认价值分档阈值");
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
      CTX.toast(`已移动「${nameEn}」至 ${laneId.toUpperCase()}`);
    }
  }

  /* ==================== TAB 2: 积木规则编辑器 + AI 写规则 ==================== */
  function renderRulesTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const rules = f.custom_rules || [];
    const unid = f.unid_tier_rules || { enabled: true, min_tier: 4, classes: [] };
    const isCn = f.server_lang === "cn_zh";

    const rulesHtml = rules.map((r, idx) => renderRuleCard(r, idx, cat, isCn)).join("") ||
      `<div style="padding:26px 14px;text-align:center;color:var(--dim);font-size:12.5px;border:1px dashed var(--border);border-radius:9px">
        还没有置顶自定义规则。可以在上方<strong>用一句话让 AI 写规则</strong>，或点<strong>「+ 新建积木规则」</strong> / <strong>「📂 导入已有 .filter」</strong>开始精调！
      </div>`;

    host.innerHTML = `
      <!-- 一句话 AI 写过滤规则 -->
      <div class="fp-ai-bar">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
          <div style="font-size:13.5px;font-weight:700;color:var(--gold-strong)">🤖 一句话 AI 生成 PoE2 1.0 过滤规则（自动强制过官服 1.0 白名单，0 报错）</div>
          <span class="wk-tag wk-tag-safe">输出即可视化二次微调</span>
        </div>
        <div class="fp-ai-input-row">
          <input id="fp-ai-input" class="wk-input" style="flex:1" placeholder="用大白话说出需求，例如：帮我把 81 物等以上 2 孔双弦弓用紫光柱超高亮显示，并配 11 号清脆音效…"
                 value="${esc(UI.aiInput)}" oninput="PoE2FilterPro.setAiInput(this.value)"
                 onkeydown="if(event.key==='Enter'){event.preventDefault();PoE2FilterPro.generateAiRule();}">
          <button type="button" class="btn btn-primary" ${UI.aiBusy ? "disabled" : ""} onclick="PoE2FilterPro.generateAiRule()">
            ${UI.aiBusy ? "✨ AI 编写中…" : "✨ AI 生成规则积木"}
          </button>
        </div>
        <div class="fp-ai-chips">
          ${AI_PROMPTS.map(p => `<button type="button" class="fp-chip-btn" onclick="PoE2FilterPro.pickAiPrompt('${esc(p)}')">💡 ${esc(p)}</button>`).join("")}
        </div>
        ${UI.aiBanner ? `<div style="margin-top:8px;padding:7px 10px;border-radius:6px;background:rgba(101,202,138,0.12);border:1px solid rgba(101,202,138,0.4);color:#9bf2bc;font-size:12px">${esc(UI.aiBanner)}</div>` : ""}
      </div>

      <!-- PoE2 1.0 专属：未鉴定高阶装备 (UnidentifiedItemTier) 快捷卡 -->
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">PoE2 1.0 专属：未鉴定高阶装备 (UnidentifiedItemTier T2–T5) 快捷保护</div>
          <label class="wk-check">
            <input type="checkbox" ${unid.enabled !== false ? "checked" : ""} onchange="PoE2FilterPro.setUnidField('enabled',this.checked)">
            <span>启用自动高亮</span>
          </label>
        </div>
        <div class="wk-form-row" style="margin-bottom:0">
          <div class="wk-field">
            <label><span>最低显示未鉴定等阶（T4/T5 保底高词缀）</span></label>
            <select class="wk-select" onchange="PoE2FilterPro.setUnidField('min_tier',Number(this.value))">
              ${[2, 3, 4, 5].map(t => `<option value="${t}" ${Number(unid.min_tier || 4) === t ? "selected" : ""}>UnidentifiedItemTier &gt;= T${t}${t === 4 ? "（推荐终局）" : t === 5 ? "（仅极致 T5）" : ""}</option>`).join("")}
            </select>
          </div>
          <div class="wk-field">
            <label><span>覆盖装备范围</span></label>
            <select class="wk-select" onchange="PoE2FilterPro.setUnidScope(this.value)">
              <option value="all" ${!(unid.classes && unid.classes.length) ? "selected" : ""}>全部装备部位（武器 / 防具 / 首饰）</option>
              <option value="jewelry" ${(unid.classes || []).includes("Amulets") && !(unid.classes || []).includes("Bows") ? "selected" : ""}>仅高价值首饰（项链 / 戒指 / 腰带）</option>
              <option value="weapons" ${(unid.classes || []).includes("Bows") ? "selected" : ""}>主流武器（弓 / 弩 / 细杖 / 法杖 / 魔杖 / 匕首）</option>
            </select>
          </div>
        </div>
      </div>

      <!-- 积木式置顶规则列表 -->
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">积木式置顶规则引擎（自上而下优先执行 · 支持拖拽 & Continue 样式叠加）</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <label class="btn" style="padding:4px 10px;font-size:12px;cursor:pointer">
              📂 导入 .filter
              <input type="file" accept=".filter,.txt" style="display:none" onchange="PoE2Workshop.importFilterFile(this)">
            </label>
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.syncFromWorkbench()">⚡ 同步天赋台职业底材</button>
            <button type="button" class="btn btn-primary" style="padding:4px 11px;font-size:12px" onclick="PoE2FilterPro.addProRule()">+ 新建积木规则</button>
          </div>
        </div>
        <div id="fp-rules-list">${rulesHtml}</div>
      </div>
    `;
  }

  function renderRuleCard(r, idx, cat, isCn) {
    const isOpen = UI.openRules.has(r.id || idx);
    const b = r.builder || {};
    const st = r.style || {};
    const act = r.action || "Show";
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
      !clsQ || c.en.toLowerCase().includes(clsQ) || c.cn.toLowerCase().includes(clsQ)
    ).slice(0, 20);

    const matchedBases = baseQ
      ? (cat.bases || []).filter(x => x.name_cn.toLowerCase().includes(baseQ) || x.name_en.toLowerCase().includes(baseQ)).slice(0, 18)
      : (cat.bases || []).filter(x => x.req_level >= 75).slice(0, 14);

    const opSel = (field, cur) => `
      <select class="wk-select" onchange="PoE2FilterPro.setRuleBuilder(${idx},'${field}',this.value)">
        ${[">=", "<=", "==", ">", "<"].map(op => `<option value="${op}" ${(cur || ">=") === op ? "selected" : ""}>${op}</option>`).join("")}
      </select>
    `;

    const f = getFilter();
    const uploadedOpts = (f.uploaded_sounds || []).map(s => `<option value="poe2lab_sounds/${esc(s.filename)}" ${r.custom_sound === `poe2lab_sounds/${s.filename}` ? "selected" : ""}>🎵 上传: ${esc(s.filename)}</option>`).join("");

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
          <span class="fp-action-pill ${esc(act)}" style="flex-shrink:0">${esc(act)}</span>
          ${r.continue_flow ? `<span class="fp-continue-badge" style="flex-shrink:0" title="命中后继续向下匹配并叠加样式">Continue</span>` : ""}
          <input class="wk-input" style="flex:1;min-width:110px;padding:4px 8px;font-size:12px" value="${esc(r.comment || "")}" placeholder="规则名称 / 备注" onchange="PoE2FilterPro.setRuleField(${idx},'comment',this.value,false)">
          <span class="fp-rule-preview-chip" style="flex-shrink:0;color:${textCss};background:${bgCss};border:1.5px solid ${borderCss}" title="地面标签预览">${esc((r.comment || "预览").slice(0, 10))}</span>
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
          <!-- 动作 & Continue 开关 -->
          <div style="display:flex;gap:10px;flex-wrap:wrap;align-items:center">
            <div style="display:inline-flex;align-items:center;gap:6px">
              <span style="font-size:11.5px;color:var(--muted)">动作：</span>
              <select class="wk-select" style="width:118px;padding:4px 7px;font-size:12px" onchange="PoE2FilterPro.setRuleField(${idx},'action',this.value)">
                <option value="Show" ${act === "Show" ? "selected" : ""}>Show (显示)</option>
                <option value="Hide" ${act === "Hide" ? "selected" : ""}>Hide (隐藏)</option>
                <option value="Minimal" ${act === "Minimal" ? "selected" : ""}>Minimal (极简)</option>
              </select>
            </div>
            <label class="wk-check" style="padding:4px 9px;border-radius:6px;border:1px solid rgba(198,120,255,0.35);background:rgba(198,120,255,0.08)">
              <input type="checkbox" ${r.continue_flow ? "checked" : ""} onchange="PoE2FilterPro.setRuleField(${idx},'continue_flow',this.checked)">
              <span style="color:#ddb0ff;font-size:12px">启用 <code>Continue</code> 样式穿透叠加（命中后不终止，继续匹配下方规则）</span>
            </label>
          </div>

          <!-- Class 多选白名单 -->
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
              <span style="font-size:11.5px;color:var(--muted);font-weight:600">物品类别 Class（48 官方 PoE2 1.0 白名单，自动转双语）</span>
              <input class="wk-input" style="width:170px;padding:3px 7px;font-size:11.5px" placeholder="筛选类别（如 弓 / Bows）…" value="${esc(pickSearch.cls || "")}" oninput="PoE2FilterPro.setRulePickerSearch(${idx},'cls',this.value)">
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:4px">
              ${(b.classes || []).map(c => `<button type="button" class="fp-chip-btn active" onclick="PoE2FilterPro.toggleRuleArray(${idx},'classes','${esc(c)}')">${esc(c)} ×</button>`).join("") || `<span style="font-size:11px;color:var(--dim)">不限类别（点击下方快速添加）</span>`}
            </div>
            <div class="fp-picker-pop">
              ${matchedClasses.map(c => {
                const picked = (b.classes || []).includes(c.en);
                return `<button type="button" class="fp-chip-btn ${picked ? "active" : ""}" onclick="PoE2FilterPro.toggleRuleArray(${idx},'classes','${esc(c.en)}')">${esc(c.cn)} <span style="opacity:.65">${esc(c.en)}</span></button>`;
              }).join("")}
            </div>
          </div>

          <!-- BaseType 联想白名单 -->
          <div>
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px">
              <span style="font-size:11.5px;color:var(--muted);font-weight:600">物品底材 BaseType（1,829 官方 1.0 底材联想）</span>
              <div style="display:flex;gap:8px;align-items:center">
                <label class="wk-check" style="font-size:11.5px"><input type="checkbox" ${b.basetype_exact !== false ? "checked" : ""} onchange="PoE2FilterPro.setRuleBuilder(${idx},'basetype_exact',this.checked)"><span>精确匹配 (==)</span></label>
                <input class="wk-input" style="width:190px;padding:3px 7px;font-size:11.5px" placeholder="搜底材名（如 双弦弓 / 星辉）…" value="${esc(pickSearch.base || "")}" oninput="PoE2FilterPro.setRulePickerSearch(${idx},'base',this.value)">
              </div>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:4px;margin-bottom:4px">
              ${(b.basetypes || []).map(bt => `<button type="button" class="fp-chip-btn active" onclick="PoE2FilterPro.toggleRuleArray(${idx},'basetypes','${esc(bt)}')">${esc(bt)} ×</button>`).join("") || `<span style="font-size:11px;color:var(--dim)">不限底材</span>`}
            </div>
            <div class="fp-picker-pop">
              ${matchedBases.map(x => {
                const val = isCn ? (x.name_cn || x.name_en) : x.name_en;
                const picked = (b.basetypes || []).includes(x.name_en) || (b.basetypes || []).includes(x.name_cn);
                return `<button type="button" class="fp-chip-btn ${picked ? "active" : ""}" onclick="PoE2FilterPro.toggleRuleArray(${idx},'basetypes','${esc(x.name_en)}')">${esc(val)} <span style="opacity:.6">Lv.${x.req_level}</span></button>`;
              }).join("")}
            </div>
          </div>

          <!-- PoE2 1.0 全维度数值与状态条件网格 -->
          <div class="fp-cond-grid">
            <div class="wk-field">
              <label><span>稀有度 Rarity</span></label>
              <div class="fp-cond-pair">
                ${opSel("rarity_op", b.rarity_op || "==")}
                <select class="wk-select" onchange="PoE2FilterPro.setRuleBuilder(${idx},'rarity',this.value)">
                  <option value="">不限</option>
                  ${[["Normal","普通 Normal"],["Magic","魔法 Magic"],["Rare","稀有 Rare"],["Unique","传奇 Unique"]].map(([v,lb]) => `<option value="${v}" ${b.rarity === v ? "selected" : ""}>${lb}</option>`).join("")}
                </select>
              </div>
            </div>
            <div class="wk-field">
              <label><span>物品等级 ItemLevel</span></label>
              <div class="fp-cond-pair">
                ${opSel("ilvl_op", b.ilvl_op)}
                <input class="wk-input" type="number" min="1" max="100" placeholder="如 80" value="${esc(b.ilvl ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'ilvl',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>区域等级 AreaLevel</span></label>
              <div class="fp-cond-pair">
                ${opSel("area_op", b.area_op)}
                <input class="wk-input" type="number" min="1" max="100" placeholder="如 79" value="${esc(b.area ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'area',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>引路石阶位 WaystoneTier</span></label>
              <div class="fp-cond-pair">
                ${opSel("waystone_op", b.waystone_op)}
                <input class="wk-input" type="number" min="1" max="16" placeholder="1-16" value="${esc(b.waystone ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'waystone',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>未鉴定等阶 UnidentifiedItemTier</span></label>
              <div class="fp-cond-pair">
                ${opSel("unid_tier_op", b.unid_tier_op)}
                <input class="wk-input" type="number" min="1" max="5" placeholder="2-5" value="${esc(b.unid_tier ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'unid_tier',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>插槽数 Sockets</span></label>
              <div class="fp-cond-pair">
                ${opSel("sockets_op", b.sockets_op)}
                <input class="wk-input" type="number" min="0" max="6" placeholder="如 2" value="${esc(b.sockets ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'sockets',this.value!==''?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>品质 Quality (%)</span></label>
              <div class="fp-cond-pair">
                ${opSel("quality_op", b.quality_op)}
                <input class="wk-input" type="number" min="0" max="30" placeholder="如 15" value="${esc(b.quality ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'quality',this.value!==''?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>堆叠 StackSize</span></label>
              <div class="fp-cond-pair">
                ${opSel("stack_op", b.stack_op)}
                <input class="wk-input" type="number" min="1" max="50000" placeholder="如 500" value="${esc(b.stack ?? "")}" onchange="PoE2FilterPro.setRuleBuilder(${idx},'stack',this.value?Number(this.value):null)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>腐化状态 Corrupted</span></label>
              <select class="wk-select" onchange="PoE2FilterPro.setRuleBuilder(${idx},'corrupted',this.value||null)">
                <option value="" ${!b.corrupted ? "selected" : ""}>不限</option>
                <option value="True" ${String(b.corrupted) === "True" || b.corrupted === true ? "selected" : ""}>仅已腐化 (True)</option>
                <option value="False" ${String(b.corrupted) === "False" || b.corrupted === false ? "selected" : ""}>仅未腐化 (False)</option>
              </select>
            </div>
            <div class="wk-field" style="grid-column: span 2">
              <label><span>已鉴定词缀 HasExplicitMod（逗号分隔多个）</span></label>
              <input class="wk-input" placeholder="如 Merciless, Dictator's（留空不限）" value="${esc((b.explicit_mods || []).join(", "))}" onchange="PoE2FilterPro.setRuleExplicitMods(${idx},this.value)">
            </div>
          </div>

          <!-- 样式 & RGBA 透明度 & 光柱 & 图标 & 音效 -->
          <div class="fp-style-grid">
            <div class="wk-field">
              <label><span>文字色 + 透明度 (${pTxt.alpha})</span></label>
              <div class="fp-rgba-box">
                <input type="color" class="wk-color-pick" value="${pTxt.hex}" onchange="PoE2FilterPro.setRuleRgba(${idx},'text',this.value,${pTxt.alpha})">
                <input type="range" min="0" max="255" value="${pTxt.alpha}" onchange="PoE2FilterPro.setRuleRgba(${idx},'text','${pTxt.hex}',this.value)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>背景色 + 透明度 (${pBg.alpha})</span></label>
              <div class="fp-rgba-box">
                <input type="color" class="wk-color-pick" value="${pBg.hex}" onchange="PoE2FilterPro.setRuleRgba(${idx},'bg',this.value,${pBg.alpha})">
                <input type="range" min="0" max="255" value="${pBg.alpha}" onchange="PoE2FilterPro.setRuleRgba(${idx},'bg','${pBg.hex}',this.value)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>边框色 + 透明度 (${pBd.alpha})</span></label>
              <div class="fp-rgba-box">
                <input type="color" class="wk-color-pick" value="${pBd.hex}" onchange="PoE2FilterPro.setRuleRgba(${idx},'border',this.value,${pBd.alpha})">
                <input type="range" min="0" max="255" value="${pBd.alpha}" onchange="PoE2FilterPro.setRuleRgba(${idx},'border','${pBd.hex}',this.value)">
              </div>
            </div>
            <div class="wk-field">
              <label><span>字号 FontSize</span><strong class="mono-num" style="color:var(--gold-strong)">${st.size || 38}</strong></label>
              <input type="range" min="18" max="45" value="${st.size || 38}" onchange="PoE2FilterPro.setRuleStyle(${idx},'size',Number(this.value))">
            </div>
            <div class="wk-field">
              <label><span>光柱 PlayEffect</span></label>
              <select class="wk-select" onchange="PoE2FilterPro.setRuleStyle(${idx},'beam',this.value)">
                ${BEAM_OPTS.map(([v, lb]) => `<option value="${esc(v)}" ${(st.beam || "") === v ? "selected" : ""}>${esc(lb)}</option>`).join("")}
              </select>
            </div>
            <div class="wk-field">
              <label><span>小地图 MinimapIcon</span></label>
              <select class="wk-select" onchange="PoE2FilterPro.setRuleStyle(${idx},'icon',this.value)">
                ${ICON_OPTS.map(([v, lb]) => `<option value="${esc(v)}" ${(st.icon || "") === v ? "selected" : ""}>${esc(lb)}</option>`).join("")}
              </select>
            </div>
            <div class="wk-field">
              <label><span>内置音效 (1–16)</span></label>
              <div style="display:flex;gap:4px">
                <select class="wk-select" onchange="PoE2FilterPro.setRuleStyle(${idx},'sound',this.value ? this.value + ' 280' : '')">
                  <option value="">无内置音效</option>
                  ${(cat.builtin_sounds || []).map(s => `<option value="${s.id}" ${String(st.sound || "").split(/\s+/)[0] === String(s.id) ? "selected" : ""}>${esc(s.label)}</option>`).join("")}
                </select>
                <button type="button" class="fp-mini-btn" style="height:31px;padding:0 8px" title="试听该规则音效" onclick="PoE2FilterPro.playBuiltinSound('${esc(String(st.sound || "6").split(/\s+/)[0])}')">▶</button>
              </div>
            </div>
            <div class="wk-field">
              <label><span>自定义音频 / 中文语音</span></label>
              <div style="display:flex;gap:4px">
                <input class="wk-input" placeholder="如 custom.wav 或填语音台词" value="${esc(r.custom_sound || "")}" onchange="PoE2FilterPro.setRuleField(${idx},'custom_sound',this.value,false)">
                ${uploadedOpts ? `<select class="wk-select" style="width:92px" onchange="if(this.value)PoE2FilterPro.setRuleField(${idx},'custom_sound',this.value)"><option value="">选用上传</option>${uploadedOpts}</select>` : ""}
              </div>
            </div>
          </div>

          <!-- 手写附加条件（兼容导入规则） -->
          <details ${(r.conditions || []).length ? "open" : ""}>
            <summary style="font-size:11.5px;color:var(--muted);cursor:pointer">附加原始条件行（共 ${(r.conditions || []).length} 行，兼容导入的第三方规则）</summary>
            <textarea class="wk-textarea" rows="2" style="margin-top:6px;font-family:var(--font-mono);font-size:11.5px" placeholder="每行一条额外 PoE2 条件（可留空，全部由上方积木自动编译）" onchange="PoE2Workshop.updateRuleConds(${idx},this.value)">${esc((r.conditions || []).join("\n"))}</textarea>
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
      comment: "新 Pro 置顶高亮规则",
      builder: { classes: ["Bows"], ilvl_op: ">=", ilvl: 81, sockets_op: ">=", sockets: 2, basetype_exact: true },
      conditions: [],
      style: { text: "255 245 180 255", bg: "42 18 58 245", border: "216 140 255 255", size: 42, beam: "Purple", icon: "0 Purple Square", sound: "11 280" },
      custom_sound: "",
    });
    UI.openRules.add(id);
    CTX.saveState();
    renderProWorkspace();
    CTX.scheduleRefresh();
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
    copy.comment = (copy.comment || "规则") + " (副本)";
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
      const resp = await fetch("/api/workshop/filter/ai_rule", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          instruction: instr,
          server_lang: f.server_lang,
          model_slug: typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "",
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) {
        throw new Error(data.detail || data.error || `HTTP ${resp.status}`);
      }
      const added = data.rules || [];
      added.reverse().forEach(nr => {
        if (!nr.id) nr.id = "ai_" + Date.now() + "_" + Math.floor(Math.random() * 999);
        f.custom_rules.unshift(nr);
        UI.openRules.add(nr.id);
      });
      UI.aiBanner = `✅ AI 已生成 ${added.length} 条官方 1.0 白名单规则：${data.summary || "已置顶写入下方规则积木，可在右侧沙盒即时验证！"}`;
      UI.aiInput = "";
      if (data.billing?.quota && typeof updateQuotaDisplay === "function") {
        try { updateQuotaDisplay(data.billing.quota); } catch {}
      }
      CTX.saveState();
      renderProWorkspace();
      CTX.refreshNow();
    } catch (e) {
      CTX.toast("AI 生成失败：" + (e.message || e));
    } finally {
      UI.aiBusy = false;
      renderActiveProTab();
    }
  }

  /* ==================== TAB 3: 音效 & 中文语音工坊 ==================== */
  function renderSoundsTab(host) {
    const f = getFilter();
    const cat = CTX.getCatalog() || {};
    const vl = f.voice_lines || {};
    const ups = f.uploaded_sounds || [];

    host.innerHTML = `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">1. 在线中文掉落语音播报工坊（浏览器即时试听 + 导出 ZIP 自动打包 .wav）</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.fillDefaultVoices()">🎙 一键填入全套中文播报</button>
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.clearAllVoices()">清空语音</button>
          </div>
        </div>
        <div class="wk-subdesc">填写任意中文播报台词后，导出 <strong>一键安装 ZIP</strong> 时会自动打包语音清单、谐波提示音回落，并在 Windows 运行 <code>一键安装过滤器.bat</code> 时通过系统语音引擎自动合成清晰中文 <code>.wav</code> 放入游戏过滤目录（采用 <code>CustomAlertSoundOptional</code> 零报错语法）。</div>
        <div style="display:flex;flex-direction:column;gap:7px">
          ${VOICE_TIERS.map(vt => `
            <div class="fp-voice-row">
              <strong style="font-size:12px;color:var(--gold-strong)">${esc(vt.label)}</strong>
              <input class="wk-input" placeholder="留空使用默认音效，例如：${esc(vt.defText)}" value="${esc(vl[vt.key] || "")}"
                     onchange="PoE2FilterPro.setVoiceLine('${vt.key}',this.value)">
              <div style="display:flex;gap:5px">
                <button type="button" class="btn" style="padding:4px 10px;font-size:11.5px" onclick="PoE2FilterPro.speakChinese('${esc(vl[vt.key] || vt.defText)}')">▶ 试听中文</button>
              </div>
            </div>
          `).join("")}
        </div>
        <div style="margin-top:10px;display:flex;align-items:center;gap:12px;flex-wrap:wrap">
          <label class="wk-check">
            <input type="checkbox" ${f.enable_price_voice ? "checked" : ""} onchange="PoE2Workshop.setFilterField('enable_price_voice',this.checked)">
            <span style="color:var(--gold-strong)">同时启用「实时报 D 价」单品语音规则（≥1D 通货播报具体神圣石市价）</span>
          </label>
          <div style="display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted)">
            <span>全局音量：</span>
            <input type="range" min="50" max="300" step="10" style="width:110px" value="${f.sound_volume || 260}" oninput="document.getElementById('fp-vol-val').textContent=this.value;PoE2Workshop.setFilterField('sound_volume',Number(this.value),false)">
            <strong class="mono-num" id="fp-vol-val" style="color:var(--gold-strong)">${f.sound_volume || 260}</strong>
          </div>
        </div>
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">2. 上传本地 .wav / .mp3 音效（随 ZIP 自动打包到 poe2lab_sounds/）</div>
          <label class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px;cursor:pointer">
            📤 选择本地音频 (≤2MB)
            <input type="file" accept=".wav,.mp3,.ogg" multiple style="display:none" onchange="PoE2FilterPro.handleUploadSounds(this)">
          </label>
        </div>
        ${ups.length ? `
          <div style="display:flex;flex-direction:column;gap:6px">
            ${ups.map((u, i) => `
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:7px 10px;border-radius:7px;background:rgba(12,10,16,0.85);border:1px solid var(--border-subtle);flex-wrap:wrap">
                <span style="font-family:var(--font-mono);font-size:12px;color:var(--gold-strong)">🎵 poe2lab_sounds/${esc(u.filename)}</span>
                <div style="display:flex;gap:5px;align-items:center">
                  <button type="button" class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.playUploadedSound(${i})">▶ 试听</button>
                  <select class="wk-select" style="width:130px;padding:3px 6px;font-size:11.5px" onchange="if(this.value){PoE2FilterPro.bindUploadedToTier(${i},this.value);this.value='';}">
                    <option value="">绑定到指定档位…</option>
                    ${VOICE_TIERS.map(vt => `<option value="${vt.key}">${esc(vt.label)}</option>`).join("")}
                  </select>
                  <button type="button" class="fp-mini-btn danger" onclick="PoE2FilterPro.removeUploadedSound(${i})">✕</button>
                </div>
              </div>
            `).join("")}
          </div>
        ` : `<div style="font-size:12px;color:var(--dim)">暂未上传本地音效。支持直接上传你喜欢的动漫台词、主播音效或自定义提示音，绑定后可在积木规则或各档位下拉选用。</div>`}
      </div>

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">3. PoE2 官方 16 种内置音效速听板 (PlayAlertSound 1–16)</div>
          <span style="font-size:11.5px;color:var(--muted)">点击任意卡片即时 Web Audio 试听</span>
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
    CTX.toast("已填入全套 8 档中文语音播报，导出 ZIP 即可自动安装");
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
      if (f.uploaded_sounds.length >= 8) { CTX.toast("最多支持同时打包 8 个自定义音频文件"); break; }
      if (file.size > 2 * 1024 * 1024) { CTX.toast(`跳过 ${file.name}（超过 2MB 上限）`); continue; }
      const b64 = await new Promise(resolve => {
        const reader = new FileReader();
        reader.onload = () => resolve(String(reader.result || "").split(",")[1] || "");
        reader.onerror = () => resolve("");
        reader.readAsDataURL(file);
      });
      if (b64) {
        const safeName = file.name.replace(/[^\w.\-\u4e00-\u9fa5]+/g, "_");
        f.uploaded_sounds = f.uploaded_sounds.filter(x => x.filename !== safeName);
        f.uploaded_sounds.push({ filename: safeName, data_b64: b64, mime: file.type || "audio/wav" });
      }
    }
    renderProWorkspace();
    CTX.toast(`已加载 ${f.uploaded_sounds.length} 个本地音效（导出 ZIP 时自动打包进 poe2lab_sounds/）`);
  }

  function playUploadedSound(idx) {
    const u = (getFilter().uploaded_sounds || [])[idx];
    if (!u || !u.data_b64) return;
    try {
      const audio = new Audio(`data:${u.mime || "audio/wav"};base64,${u.data_b64}`);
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
    CTX.toast(`已将 ${u.filename} 绑定至 ${tierKey.toUpperCase()} 档位！`);
  }

  function removeUploadedSound(idx) {
    const f = getFilter();
    f.uploaded_sounds.splice(idx, 1);
    renderProWorkspace();
  }

  /* ==================== TAB 4: 双向专业代码编辑器 & 1.0 白名单实时纠错 ==================== */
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
          <div class="wk-card-title">专业 .filter 代码编辑器 & 官服 1.0 白名单校验</div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" ${UI.lintBusy ? "disabled" : ""} onclick="PoE2FilterPro.runLint(true)">
              ${UI.lintBusy ? "🔍 校验中…" : "🔍 运行 1.0 白名单校验"}
            </button>
            ${issues.length ? `<button type="button" class="btn btn-primary" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.applyLintAutofix()">✨ 一键自动修复全部 (${issues.length})</button>` : ""}
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.syncCodeFromVisual()">↺ 从可视化重新生成</button>
            <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2FilterPro.copyEditorCode()">📋 复制源码</button>
          </div>
        </div>

        <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;margin-bottom:8px;padding:7px 10px;border-radius:7px;background:rgba(11,9,15,0.82);border:1px solid ${usingOverride ? "rgba(216,168,90,0.5)" : "var(--border-subtle)"}">
          <span style="font-size:12px;color:${usingOverride ? "var(--gold-strong)" : "var(--muted)"}">
            ${usingOverride ? "⚠️ 当前为「手工源码覆写导出模式」：你直接编辑的下方代码将直接用于沙盒模拟和最终导出" : "✅ 当前为「可视化自动编译模式」：直接改下方源码后点右侧按钮即可锁定为手工导出并即时在右侧沙盒测试"}
          </span>
          <div style="display:flex;gap:6px">
            <button type="button" class="btn btn-gold-outline" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.applyCodeOverride()">▶ 用下方源码跑沙盒 & 锁定导出</button>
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
              ⚠️ 检出 ${lint.error_count || 0} 处进游戏会报错的致命问题、${lint.warning_count || 0} 处风险警告（点击任意一条自动定位到源码行）：
            </div>
            <div class="fp-lint-list">
              ${issues.map(iss => `
                <button type="button" class="fp-lint-item ${iss.severity === "warn" ? "warn" : ""}" onclick="PoE2FilterPro.jumpToCodeLine(${iss.line})">
                  <div>
                    <strong class="mono-num" style="color:${iss.severity === "warn" ? "var(--gold-strong)" : "#ff8896"}">第 ${iss.line} 行</strong>
                    <code style="margin:0 6px">${esc(iss.token)}</code>
                    <span>${esc(iss.message)}</span>
                  </div>
                  <span class="wk-tag wk-tag-safe" style="flex-shrink:0">建议: ${esc(iss.suggestion)}</span>
                </button>
              `).join("")}
            </div>
          ` : `<div style="padding:8px 10px;border-radius:7px;background:rgba(101,202,138,0.12);border:1px solid rgba(101,202,138,0.4);color:#8be8af;font-size:12px">✅ 100% 通过 PoE2 1.0 ${f.server_lang === "cn_zh" ? "腾讯国服" : "国际服"} 官方白名单校验（0 报错 · 0 废弃 PoE1 语法）！</div>`) : ""}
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

  function copyEditorCode() {
    const ta = document.getElementById("fp-code-editor");
    const txt = ta ? ta.value : (CTX.getLastRes()?.filter_text || "");
    if (window.PoE2Workshop?.copyRaw) window.PoE2Workshop.copyRaw(txt, "过滤器源码");
  }

  async function runLint(showToast = true) {
    const ta = document.getElementById("fp-code-editor");
    const raw = ta ? ta.value : (UI.codeDirty ? UI.codeDraft : (getFilter().raw_override_text || CTX.getLastRes()?.filter_text || ""));
    if (!raw.trim()) return;
    UI.lintBusy = true;
    try {
      const res = await fetch("/api/workshop/filter/lint", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: raw, server_lang: getFilter().server_lang }),
      }).then(r => r.json());
      UI.lintRes = res;
      if (showToast) {
        CTX.toast(res.error_count > 0 ? `检出 ${res.error_count} 处报错，可点「一键自动修复」` : "✅ 官方 1.0 白名单校验 0 报错！");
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
    CTX.toast("✨ 已一键修复全部白名单与 PoE2 1.0 语法问题！");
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

  /* ==================== 右侧吸顶：互动掉落沙盒 & 命中溯源器 ==================== */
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

    const pillsHtml = shownList.map(d => {
      const st = d.style || {};
      const beamCol = String(st.beam || "").split(/\s+/)[0];
      const beamHex = BEAM_HEX[beamCol] || "";
      const iconParts = String(st.icon || "").trim().split(/\s+/);
      const iconGlyph = iconParts.length >= 3 ? (ICON_GLYPH[iconParts[2]] || "◆") : "";
      const iconColor = iconParts.length >= 2 ? (BEAM_HEX[iconParts[1]] || "#f2ce84") : "#f2ce84";
      const fontPx = Math.max(11, Math.min(19, Math.round((Number(st.size) || 34) * 0.42)));
      const glow = d.visible && beamHex ? `0 0 16px ${beamHex}44, 0 -8px 20px ${beamHex}2e` : "0 3px 10px rgba(0,0,0,0.55)";
      return `
        <button type="button" class="fp-drop-pill ${d.visible ? "" : "is-hidden"} ${selDrop && selDrop.id === d.id ? "selected" : ""}"
                style="color:${rgbaToCss(st.text)};background:${rgbaToCss(st.bg)};border:2px solid ${rgbaToCss(st.border, "rgba(216,168,90,0.45)")};font-size:${fontPx}px;box-shadow:${glow}"
                onclick="PoE2FilterPro.selectSandboxDrop('${esc(d.id)}')"
                title="点击查看命中规则溯源与 Continue 叠加链">
          ${d.visible && beamHex ? `<span class="fp-beam-bar" style="background:${beamHex};color:${beamHex}"></span>` : ""}
          ${d.visible && iconGlyph ? `<span class="fp-icon-glyph" style="color:${iconColor}">${iconGlyph}</span>` : ""}
          <span>${esc(d.label)}</span>
        </button>
      `;
    }).join("") || `<div style="color:var(--muted);font-size:12px;padding:30px">正在执行 PoE2 1.0 规则沙盒模拟…</div>`;

    let tracerHtml = "";
    if (selDrop) {
      const chain = selDrop.trace_chain || [];
      const verdict = selDrop.action === "Hide"
        ? `<span class="wk-tag wk-tag-danger">🚫 被 Hide 隐藏</span>`
        : selDrop.action === "Minimal"
          ? `<span class="wk-tag wk-tag-cyan">👁 Minimal 极简显示</span>`
          : `<span class="wk-tag wk-tag-safe">✅ 命中 Show 显示</span>`;
      tracerHtml = `
        <div class="fp-tracer-box">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;flex-wrap:wrap">
            <div style="font-size:12.5px;font-weight:700;color:var(--gold-strong)">🔍 规则命中溯源：${esc(selDrop.label)}</div>
            <div style="display:flex;gap:5px;align-items:center">
              ${verdict}
              ${selDrop.matched_rule ? `<button type="button" class="fp-mini-btn" onclick="PoE2FilterPro.jumpToCodeLine(${selDrop.matched_rule.line_no})">跳到第 ${selDrop.matched_rule.line_no} 行</button>` : ""}
            </div>
          </div>
          <div style="font-size:11px;color:var(--dim);margin-top:3px">
            稀有度: ${esc(selDrop.rarity)} · iLvl ${selDrop.ilvl}${selDrop.unid_tier ? ` · 未鉴定 T${selDrop.unid_tier}` : ""}${selDrop.waystone_tier ? ` · 引路石 T${selDrop.waystone_tier}` : ""}${selDrop.custom_sound ? ` · 🔊 ${esc(selDrop.custom_sound)}` : ""}
          </div>
          ${chain.length ? chain.map((step, sIdx) => `
            <div class="fp-trace-step ${step.continue_flow ? "is-continue" : ""} ${step.action === "Hide" ? "is-hide" : ""}">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
                <span><strong>#${sIdx + 1} ${esc(step.action)}</strong> · ${esc(step.comment)} ${step.continue_flow ? `<span class="fp-continue-badge">Continue 叠加</span>` : ""}</span>
                <span class="mono-num" style="color:var(--dim)">L${step.line_no}</span>
              </div>
              <pre class="fp-trace-raw">${esc(step.raw_preview)}</pre>
            </div>
          `).join("") : `<div style="font-size:11.5px;color:var(--dim);margin-top:6px">未命中任何显式规则，按游戏默认白色样式显示。</div>`}
        </div>
      `;
    }

    col.innerHTML = `
      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">互动掉落沙盒 & 命中溯源器</div>
          <span class="mono-num" style="font-size:11.5px;color:var(--muted)">
            显 ${sim?.shown_count ?? 0} / 隐 ${sim?.hidden_count ?? 0} · ${sim?.total_rules ?? 0} 条规则
          </span>
        </div>

        <div class="fp-area-bar" role="group" aria-label="测试区域等级">
          ${AREA_PRESETS.map(ap => `
            <button type="button" class="fp-area-pill ${Number(f.sandbox_area_level || 79) === ap.lv ? "active" : ""}"
                    onclick="PoE2FilterPro.setSandboxArea(${ap.lv})">${esc(ap.label)}</button>
          `).join("")}
        </div>

        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-bottom:8px">
          <label class="wk-check" style="font-size:11.5px">
            <input type="checkbox" ${UI.showHiddenDrops ? "checked" : ""} onchange="PoE2FilterPro.toggleShowHidden(this.checked)">
            <span>透视被 Hide 的物品（点击可查被哪条规则吞掉）</span>
          </label>
          <button type="button" class="btn btn-gold-outline" style="padding:3px 9px;font-size:11.5px" onclick="PoE2FilterPro.togglePasteBox()">
            📋 粘贴游戏装备 (Ctrl+C) 扔进沙盒
          </button>
        </div>

        ${UI.pasteOpen ? `
          <div class="fp-paste-box">
            <textarea id="fp-paste-ta" class="wk-textarea" rows="3" style="font-family:var(--font-mono);font-size:11.5px" placeholder="在游戏中把鼠标停在任意装备上按 Ctrl+C，粘贴到这里点「加入沙盒实测」…">${esc(UI.pasteText)}</textarea>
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

      <div class="wk-card">
        <div class="wk-card-hdr">
          <div class="wk-card-title">导出与桌面悬浮助手直装</div>
          <span class="mono-num" style="font-size:11.5px;color:var(--muted)">${res?.line_count || 0} 行</span>
        </div>
        <div class="wk-field" style="margin-bottom:8px">
          <label><span>导出文件名</span></label>
          <input class="wk-input" value="${esc(f.filter_name)}" oninput="PoE2Workshop.setFilterField('filter_name',this.value,false)">
        </div>
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
          <button type="button" class="btn btn-primary" style="padding:9px 10px" onclick="PoE2Workshop.exportFilter('zip')">📦 一键安装 ZIP (含语音包)</button>
          <button type="button" class="btn btn-gold-outline" style="padding:9px 10px" onclick="PoE2Workshop.exportFilter('filter')">⬇ 仅下载 .filter</button>
        </div>
        <div style="display:flex;gap:7px;margin-top:8px;flex-wrap:wrap">
          <button type="button" class="btn btn-gold-outline" style="flex:1;padding:6px 10px" onclick="PoE2FilterPro.saveCurrentCloudPreset()">☁️ 保存到云端（桌面端同步）</button>
          <button type="button" class="btn" style="padding:6px 10px" onclick="PoE2FilterPro.openShareDialog()">🔗 分享短链</button>
        </div>
      </div>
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

  async function submitPastedDrop() {
    const ta = document.getElementById("fp-paste-ta");
    const raw = (ta ? ta.value : UI.pasteText).trim();
    if (raw.length < 4) { CTX.toast("请先粘贴游戏内 Ctrl+C 的装备文本"); return; }
    UI.pasteText = raw;
    UI.pasteBusy = true;
    renderSandboxColumn();
    try {
      const f = getFilter();
      const res = await fetch("/api/workshop/filter/parse_item_drop", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: raw, server_lang: f.server_lang }),
      }).then(r => r.json());
      if (!res.ok || !res.drop) throw new Error(res.error || "未能解析装备文本");
      UI.customSandboxDrops = [res.drop, ...UI.customSandboxDrops.filter(x => x.id !== res.drop.id)].slice(0, 6);
      UI.selectedDropId = res.drop.id;
      UI.pasteOpen = false;
      UI.pasteText = "";
      const txt = (f.raw_override_text || "").trim() || CTX.getLastRes()?.filter_text || "";
      await runSandboxSimulation(txt);
      CTX.toast(`🎯 已把「${res.drop.name_cn || res.drop.name_en}」扔进沙盒并定位命中规则！`);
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
      const res = await fetch("/api/workshop/filter/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          filter_text: filterText,
          drops,
          area_level: Number(f.sandbox_area_level || 79),
          server_lang: f.server_lang,
        }),
      }).then(r => r.json());
      if (res && res.ok) {
        UI.sandboxRes = res;
        renderSandboxColumn();
      }
    } catch {}
  }

  /* ==================== 云端多方案 & 分享短链弹窗 ==================== */
  async function fetchCloudPresets() {
    try {
      const resp = await fetch("/api/desktop/vault");
      if (!resp.ok) return;
      const data = await resp.json();
      const fp = data?.vault?.filter_preset;
      if (fp && typeof fp === "object") {
        if (Array.isArray(fp.presets) && fp.presets.length) {
          UI.cloudPresets = fp.presets.slice(0, 6);
          UI.activePresetId = fp.active_preset_id || fp.presets[0].id;
        } else if (fp.filter_name || fp.strictness !== undefined) {
          UI.cloudPresets = [{
            id: "cloud_default",
            name: fp.filter_name || "云端默认方案",
            server_lang: fp.server_lang || "global_en",
            strictness: fp.strictness ?? 2,
            config: fp,
          }];
          UI.activePresetId = "cloud_default";
        }
        if (document.getElementById("fp-preset-sel")) renderRoot();
      }
    } catch {}
  }

  async function saveCurrentCloudPreset() {
    if (typeof CURRENT_USER === "undefined" || !CURRENT_USER) {
      CTX.toast("免费注册/登录流放实验室账号，即可保存多套云端过滤方案并在桌面助手一键同步进游戏！");
      if (typeof openAuthModal === "function") openAuthModal("register");
      return;
    }
    const f = getFilter();
    const snap = structuredClone(f);
    delete snap.uploaded_sounds; // 云端不存大体积音频 base64
    const pName = (snap.filter_name || "我的过滤方案").trim().slice(0, 36);
    const existing = UI.cloudPresets.find(p => p.name === pName);
    const pid = existing ? existing.id : ("fp_" + Date.now());
    const entry = { id: pid, name: pName, server_lang: snap.server_lang, strictness: snap.strictness, config: snap };
    UI.cloudPresets = [entry, ...UI.cloudPresets.filter(p => p.id !== pid)].slice(0, 6);
    UI.activePresetId = pid;

    // 顶层保留当前方案全部字段，100% 兼容桌面悬浮助手 v1.5.1 的 sync_cloud_filter_to_game()！
    const vaultPayload = Object.assign({}, snap, {
      presets: UI.cloudPresets,
      active_preset_id: pid,
    });
    try {
      const resp = await fetch("/api/desktop/vault", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filter_preset: vaultPayload }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) throw new Error(data.detail || data.error || "保存失败");
      renderRoot();
      CTX.toast(`☁️ 已保存云端方案「${pName}」（共 ${UI.cloudPresets.length}/6 套，桌面助手可一键同步）`);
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
    if (typeof CURRENT_USER === "undefined" || !CURRENT_USER) {
      CTX.toast("免费登录后即可一键生成过滤方案分享短链发给群友抄作业！");
      if (typeof openAuthModal === "function") openAuthModal("register");
      return;
    }
    const f = getFilter();
    const dlg = ensureShareDialog();
    const body = dlg.querySelector("#fp-share-body");
    body.innerHTML = `
      <div class="wk-field">
        <label><span>分享标题</span></label>
        <input id="fp-sh-title" class="wk-input" value="${esc(f.filter_name || "PoE2 1.0 自用过滤方案")}" maxlength="120">
      </div>
      <div class="wk-field">
        <label><span>简短说明（可选）</span></label>
        <input id="fp-sh-desc" class="wk-input" placeholder="例如：适合 T15 弓箭速刷，含未鉴定 T4-T5 高亮与中文语音" maxlength="300">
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
      const snap = structuredClone(getFilter());
      delete snap.uploaded_sounds;
      const resp = await fetch("/api/workshop/filter/share", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, description: desc, filter_config: snap }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || !data.ok) throw new Error(data.detail || "分享失败");
      const resBox = document.getElementById("fp-sh-res");
      if (resBox) {
        resBox.innerHTML = `
          <div style="padding:10px 12px;border-radius:8px;background:rgba(101,202,138,0.12);border:1px solid rgba(101,202,138,0.42)">
            <div style="font-size:12.5px;color:#8be8af;font-weight:700;margin-bottom:6px">✅ 短链已生成！群友点开直接一键导入 Pro 编辑器：</div>
            <div style="display:flex;gap:6px">
              <input class="wk-input" readonly value="${esc(data.import_url)}" onclick="this.select()">
              <button type="button" class="btn btn-primary" onclick="PoE2Workshop.copyRaw('${esc(data.import_url)}','分享链接')">复制</button>
            </div>
          </div>
        `;
      }
      if (window.PoE2Workshop?.copyRaw) window.PoE2Workshop.copyRaw(data.import_url, "分享链接");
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

  window.PoE2FilterPro = {
    init,
    renderRoot,
    onPreviewUpdated,
    setMode,
    setProTab,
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
    toggleRuleOpen,
    setRuleField,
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
    runLint,
    applyLintAutofix,
    jumpToCodeLine,
    selectSandboxDrop,
    toggleShowHidden,
    setSandboxArea,
    togglePasteBox,
    submitPastedDrop,
    fetchCloudPresets,
    saveCurrentCloudPreset,
    loadCloudPreset,
    openShareDialog,
    submitShareFilter,
    importSharedFilterById,
  };
})();
