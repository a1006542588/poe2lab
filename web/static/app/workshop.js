/* ==========================================================================
   流放实验室 · 实用工坊前端引擎 (window.PoE2Workshop)
   三合一可视化自定义 + 导出：
   1. 掉落过滤工坊（6 档严格度 / 4 主题 / 实时市价分档 / 天赋盘 BD 联动 / 导入已有 .filter 编辑 / 地面掉落模拟试听）
   2. 国际服汉化定制（中英双语 / 黑话简称 / 自定义词条覆盖 / 零风险油猴脚本 .user.js / PoB2 JSON / LibGGPK3 客户端包）
   3. 国服 & 国际服功能补丁（<=250 字符双语避坑与淘金正则 / poe2_production_Config.ini 稳帧包 / 致命词缀染红与市价标注包）
   ========================================================================== */

(function () {
  const LS_KEY = "poe2lab_workshop_state_v1";

  const BEAM_COLOR_HEX = {
    Red: "#ff4858",
    Yellow: "#ffd25a",
    White: "#f2f4fa",
    Orange: "#ff9a3c",
    Brown: "#d8843c",
    Purple: "#c678ff",
    Cyan: "#5ce6db",
    Green: "#5cd692",
    Blue: "#6ca8ff",
    Pink: "#ff72c6",
    Grey: "#9aa0aa",
  };

  const TIER_ROWS = [
    { key: "t0", label: "神圣 / 魔镜级", hint: "≥ 1 神圣" },
    { key: "t1", label: "高价通货 / 预兆", hint: "0.15–1 神圣" },
    { key: "t2", label: "常用主力通货", hint: "崇高/点金/富豪" },
    { key: "unique_hi", label: "热门传奇装备", hint: "猎首/星芒等底材" },
    { key: "waystone_hi", label: "高阶引路石 / 门票", hint: "15–16 阶 / 石板" },
    { key: "gem", label: "高阶技能 / 精魂宝石", hint: "未切割宝石" },
    { key: "build_base", label: "流派专属做装底材", hint: "职业高亮底材" },
  ];

  const BEAM_OPTIONS = [
    ["", "无光柱"],
    ["Red", "红光柱 (永久)"],
    ["Yellow", "黄光柱 (永久)"],
    ["White Temp", "白光柱 (短暂)"],
    ["Cyan", "青光柱 (永久)"],
    ["Green", "绿光柱 (永久)"],
    ["Purple", "紫光柱 (永久)"],
    ["Orange Temp", "橙光柱 (短暂)"],
    ["Brown Temp", "棕光柱 (短暂)"],
    ["Pink", "粉光柱 (永久)"],
  ];

  const ICON_OPTIONS = [
    ["", "无图标"],
    ["0 Red Star", "大 · 红星"],
    ["0 Yellow Diamond", "大 · 黄菱"],
    ["0 Brown Star", "大 · 棕星"],
    ["0 Purple Square", "大 · 紫方"],
    ["0 Cyan Diamond", "大 · 青菱"],
    ["1 Yellow Circle", "中 · 黄圆"],
    ["1 Cyan Triangle", "中 · 青三角"],
    ["1 Green Hexagon", "中 · 绿六边"],
    ["1 Purple Square", "中 · 紫方"],
    ["1 Brown Star", "中 · 棕星"],
    ["2 Blue Cross", "小 · 蓝十字"],
  ];

  const DEFAULT_STATE = {
    tab: "desktop",
    filter: {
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
      unid_tier_rules: { enabled: true, min_tier: 4, classes: [], _compat_price_patch: false },
      sandbox_area_level: 79,
      raw_override_text: "",
      custom_rules: [],
    },
    i18n: {
      mode: "bilingual",
      scopes: ["currency", "uniques", "skills", "bases", "ui"],
      custom_overrides: {},
      font_name: "HarmonyOS Sans SC / 思源黑体",
    },
    patch: {
      realm: "global",
      regex_lang: "cn_zh",
      avoid_ids: ["no_regen", "minus_max_res", "ele_pen", "crit_extra", "extra_chaos"],
      want_ids: ["high_rarity"],
      gear_ids: [],
      custom_avoid: "",
      custom_want: "",
      ini_preset: "fps_turbo",
      ini_values: {},
      enable_danger_red: true,
      enable_price_tags: true,
      price_unit: "exalted",
      min_price_ex: 10,
      danger_prefix: "【致命】",
      danger_color: "#FF4D5A",
      price_color: "#F2CE84",
      font_choice: "HarmonyOS Sans SC",
    },
  };

  let CATALOG = null;
  let STATE = loadState();
  let LAST_FILTER_RES = null;
  let LAST_I18N_RES = null;
  let LAST_REGEX_RES = null;
  let LAST_INI_RES = null;
  let LAST_BUNDLE_RES = null;
  let LAST_DIAG_RES = null;
  let DIAG_BUSY = false;
  let DIAG_STATE = {
    category: "auto",
    error_text: "",
    filter_text: "",
  };
  let INIT_DONE = false;

  const DIAG_SAMPLES = [
    { label: "过滤器报 Invalid Class / 行号错", cat: "filter", err: 'Line 2: Invalid Class name "Tablets" — 未能加载过滤器', flt: 'Show\n    Class == "Tablets" "Currency"\n    MapTier >= 12\n    SetFontSize 99\n' },
    { label: "游戏下拉里找不到刚放的 .filter", cat: "filter", err: "我把过滤器放进 Documents\\My Games\\Path of Exile 2 了，但在游戏里下拉列表完全看不到，也没有报错", flt: "" },
    { label: "油猴脚本装完市集还是英文", cat: "i18n", err: "Chrome 安装了 Tampermonkey 并导入了 poe2lab_trade_i18n.user.js，但打开 pathofexile.com/trade2 没有任何汉化效果", flt: "" },
    { label: "PoeChinese3 报错缺 oo2core.dll", cat: "i18n", err: "Steam 版找不到 Content.ggpk，拖入 Bundles2\\_.index.bin 到 PoeChinese3 时报错缺少 oo2core_9_win64.dll", flt: "" },
    { label: "改完 INI 闪退 / 找不到配置文件", cat: "patch", err: "双击 安全合并写入配置.bat 提示找不到 poe2_production_Config.ini，或者改成 DX12 后进游戏黑屏闪退怎么办", flt: "" },
    { label: "正则复制进搜索框没有高亮", cat: "patch", err: "复制生成的异界石避坑正则粘进游戏仓库搜索框里，所有引路石都没有高亮反应", flt: "" },
  ];
  let AUDIO_CTX = null;
  let FILTER_TIMER = null;
  let BASE_SEARCH_Q = "";
  let GLOSSARY_SEARCH_Q = "";

  function loadState() {
    const def = structuredClone(DEFAULT_STATE);
    const globalRealm = (window.PoE2Realm && typeof window.PoE2Realm.get === "function")
      ? window.PoE2Realm.get()
      : "global";
    const isCnInit = globalRealm === "cn";
    def.filter.server_lang = isCnInit ? "cn_zh" : "global_en";
    def.filter.compat_price_patch = isCnInit;
    def.filter.unid_tier_rules._compat_price_patch = isCnInit;
    def.patch.realm = isCnInit ? "cn" : "global";
    def.patch.regex_lang = isCnInit ? "cn_zh" : "global_en";
    try {
      const raw = localStorage.getItem(LS_KEY);
      if (!raw) return def;
      const parsed = JSON.parse(raw);
      return {
        tab: parsed.tab || "filter",
        filter: Object.assign(def.filter, parsed.filter || {}),
        i18n: Object.assign(def.i18n, parsed.i18n || {}),
        patch: Object.assign(def.patch, parsed.patch || {}),
      };
    } catch {
      return def;
    }
  }

  function saveState() {
    try {
      const copy = structuredClone(STATE);
      if (copy.filter && copy.filter.uploaded_sounds) copy.filter.uploaded_sounds = [];
      localStorage.setItem(LS_KEY, JSON.stringify(copy));
    } catch {}
  }

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function rgbaToCss(rgbaStr, fallback = "rgba(255,255,255,1)") {
    const parts = String(rgbaStr || "").trim().split(/\s+/).map(Number);
    if (parts.length < 3 || parts.some(Number.isNaN)) return fallback;
    const a = parts.length >= 4 ? Math.max(0, Math.min(255, parts[3])) / 255 : 1;
    return `rgba(${parts[0]},${parts[1]},${parts[2]},${a.toFixed(2)})`;
  }

  function rgbaToHex(rgbaStr, fallback = "#ffffff") {
    const parts = String(rgbaStr || "").trim().split(/\s+/).map(Number);
    if (parts.length < 3 || parts.some(Number.isNaN)) return fallback;
    const h = n => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0");
    return `#${h(parts[0])}${h(parts[1])}${h(parts[2])}`;
  }

  function hexToRgba(hex, alpha = 255) {
    const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || "").trim());
    if (!m) return `255 255 255 ${alpha}`;
    const v = parseInt(m[1], 16);
    return `${(v >> 16) & 255} ${(v >> 8) & 255} ${v & 255} ${alpha}`;
  }

  function toast(msg) {
    if (typeof showToast === "function") { showToast(msg); return; }
    let el = document.getElementById("wk-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "wk-toast";
      Object.assign(el.style, {
        position: "fixed", right: "20px", bottom: "20px", zIndex: 9999,
        padding: "9px 15px", borderRadius: "8px",
        background: "linear-gradient(180deg,#231D29,#141118)",
        border: "1px solid var(--gold)", color: "var(--gold-strong)",
        fontSize: "13px", fontWeight: "600", boxShadow: "0 10px 28px rgba(0,0,0,0.65)",
      });
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.display = "block";
    clearTimeout(el._t);
    el._t = setTimeout(() => { el.style.display = "none"; }, 2200);
  }

  async function playDropSound(tier) {
    const f = STATE.filter || {};
    const gvRaw = Number(f.sound_volume);
    const gv = Number.isFinite(gvRaw) ? Math.max(0, Math.min(300, Math.round(gvRaw))) : 260;
    if (gv <= 0) { toast("当前全局音量为 0（静音状态）"); return; }
    // 优先试听该档位绑定的上传音频或中文语音
    if (window.PoE2FilterPro) {
      const aliasKey = tier === "unique_hi" ? "unique" : (tier === "waystone_hi" ? "waystone" : tier);
      const cs = (f.custom_sounds || {})[tier] || (f.custom_sounds || {})[aliasKey] || "";
      if (cs) {
        const up = (f.uploaded_sounds || []).find(u => u && (u.filename === cs || u.filename === window.PoE2FilterPro.migrateAudioPath(cs)));
        if (up && (up.data_b64 || up.data_base64)) {
          window.PoE2FilterPro.playUploadedSound(up.filename);
          return;
        }
      }
      const vt = (f.voice_lines || {})[tier] || (f.voice_lines || {})[aliasKey] || "";
      if (vt && String(vt).trim()) {
        window.PoE2FilterPro.speakChinese(vt);
        return;
      }
    }
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!AUDIO_CTX) AUDIO_CTX = new Ctx();
      if (AUDIO_CTX.state === "suspended") await AUDIO_CTX.resume();
      const now = AUDIO_CTX.currentTime;
      const presets = {
        t0: [[523.25, 0, 0.45, "triangle"], [659.25, 0.06, 0.5, "sine"], [1046.5, 0.12, 0.72, "sine"]],
        t1: [[587.33, 0, 0.3, "triangle"], [880, 0.08, 0.42, "sine"]],
        t2: [[493.88, 0, 0.2, "sine"], [659.25, 0.06, 0.25, "sine"]],
        unique_hi: [[329.63, 0, 0.35, "sawtooth"], [493.88, 0.07, 0.45, "triangle"], [659.25, 0.14, 0.5, "sine"]],
        waystone_hi: [[392.0, 0, 0.28, "triangle"], [587.33, 0.09, 0.36, "sine"]],
        gem: [[783.99, 0, 0.25, "sine"], [1174.66, 0.07, 0.3, "sine"]],
        build_base: [[440.0, 0, 0.22, "triangle"], [659.25, 0.08, 0.28, "triangle"]],
        t3: [[360.0, 0, 0.12, "sine"]],
      };
      const notes = presets[tier] || presets.t2;
      const vol = Math.max(0.03, Math.min(0.28, (gv / 300) * 0.25));
      notes.forEach(([freq, delay, dur, type]) => {
        const osc = AUDIO_CTX.createOscillator();
        const gain = AUDIO_CTX.createGain();
        osc.type = type;
        osc.frequency.setValueAtTime(freq, now + delay);
        gain.gain.setValueAtTime(0.0001, now + delay);
        gain.gain.exponentialRampToValueAtTime(vol, now + delay + 0.02);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + delay + dur);
        osc.connect(gain);
        gain.connect(AUDIO_CTX.destination);
        osc.start(now + delay);
        osc.stop(now + delay + dur + 0.02);
      });
    } catch {}
  }

  async function downloadPost(url, payload, fallbackName) {
    try {
      const resp = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (!resp.ok) throw new Error("HTTP " + resp.status);
      const blob = await resp.blob();
      let filename = fallbackName;
      const cd = resp.headers.get("content-disposition") || "";
      const mStar = /filename\*=UTF-8''([^;]+)/i.exec(cd);
      const mPlain = /filename="([^"]+)"/i.exec(cd);
      if (mStar) filename = decodeURIComponent(mStar[1]);
      else if (mPlain) filename = mPlain[1];
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 600);
      toast(`已导出：${filename}`);
    } catch (e) {
      toast("导出失败：" + (e.message || e));
    }
  }

  async function copyText(text, label = "内容") {
    if (!text) { toast(`暂无可复制的${label}`); return; }
    try {
      await navigator.clipboard.writeText(text);
      toast(`已复制${label}`);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      toast(`已复制${label}`);
    }
  }

  let PENDING_TAB = null;

  async function ensureInit(preferredTab) {
    const root = document.getElementById("ws-workshop");
    if (!root) return;
    if (preferredTab) PENDING_TAB = preferredTab;
    if (INIT_DONE && CATALOG) {
      const targetTab = PENDING_TAB || STATE.tab || "desktop";
      PENDING_TAB = null;
      switchTab(targetTab, Boolean(preferredTab));
      return;
    }
    root.innerHTML = `<div style="padding:36px;text-align:center;color:var(--muted)">正在加载 1.0 全量图鉴与实时市价工坊…</div>`;
    try {
      CATALOG = await fetch("/api/workshop/catalog").then(r => r.json());
      INIT_DONE = true;
      if (window.PoE2FilterPro) {
        window.PoE2FilterPro.init({
          getState: () => STATE,
          getCatalog: () => CATALOG,
          getLastRes: () => LAST_FILTER_RES,
          saveState,
          scheduleRefresh: scheduleFilterRefresh,
          refreshNow: refreshFilterPreview,
          exportFilter,
          toast,
          renderQuick: renderFilterQuickWizard,
        });
      }
      renderShell(root);
      const targetTab = PENDING_TAB || STATE.tab || "desktop";
      PENDING_TAB = null;
      switchTab(targetTab, false);
      await Promise.all([refreshFilterPreview(), refreshI18nPreview(), refreshPatchPreviews()]);
    } catch (e) {
      root.innerHTML = `<div style="padding:36px;text-align:center;color:var(--danger)">实用工坊加载失败：${esc(e.message || e)}</div>`;
    }
  }

  function renderShell(root) {
    const stats = CATALOG.atlas_stats || {};

    root.innerHTML = `
      <div class="wk-topbar">
        <div class="wk-topbar-inner">
          <div class="wk-subtabs" role="tablist" aria-label="实用工坊功能切换">
            <button class="wk-subtab" id="wktab-desktop" role="tab" aria-selected="false" aria-controls="wkpane-desktop" onclick="PoE2Workshop.switchTab('desktop')">
              桌面悬浮助手 <span class="wk-tag wk-tag-safe">国服+国际服</span>
            </button>
            <button class="wk-subtab" id="wktab-appraise" role="tab" aria-selected="false" aria-controls="wkpane-appraise" onclick="PoE2Workshop.switchTab('appraise')">
              鉴宝与搜漏 <span class="wk-tag wk-tag-warn">批量+加权</span>
            </button>
            <button class="wk-subtab" id="wktab-roi" role="tab" aria-selected="false" aria-controls="wkpane-roi" onclick="PoE2Workshop.switchTab('roi')">
              涂油与打金 <span class="wk-tag wk-tag-safe">957反查·ROI</span>
            </button>
            <button class="wk-subtab" id="wktab-filter" role="tab" aria-selected="false" aria-controls="wkpane-filter" onclick="PoE2Workshop.switchTab('filter')">
              掉落过滤工坊 <span class="wk-tag wk-tag-safe">专业过滤工坊</span>
            </button>
            <button class="wk-subtab" id="wktab-i18n" role="tab" aria-selected="false" aria-controls="wkpane-i18n" onclick="PoE2Workshop.switchTab('i18n')">
              国际服汉化定制 <span class="wk-tag wk-tag-cyan">油猴 + 词库包</span>
            </button>
            <button class="wk-subtab" id="wktab-patch" role="tab" aria-selected="false" aria-controls="wkpane-patch" onclick="PoE2Workshop.switchTab('patch')">
              国服/国际服功能补丁 <span class="wk-tag wk-tag-warn">正则 · INI · 高亮</span>
            </button>
            <button class="wk-subtab" id="wktab-diagnose" role="tab" aria-selected="false" aria-controls="wkpane-diagnose" onclick="PoE2Workshop.switchTab('diagnose')">
              报错 AI 诊断 <span class="wk-tag wk-tag-danger">秒诊 + AI 排障</span>
            </button>
            <button class="wk-subtab" id="wktab-maps" role="tab" aria-selected="false" aria-controls="wkpane-maps" onclick="PoE2Workshop.switchTab('maps')">
              刷图复盘 <span class="wk-tag wk-tag-cyan">Client.txt</span>
            </button>
            <button class="wk-subtab" id="wktab-campaign" role="tab" aria-selected="false" aria-controls="wkpane-campaign" onclick="PoE2Workshop.switchTab('campaign')">
              1.0 开荒奖励 <span class="wk-tag wk-tag-safe">永久天赋/精魂</span>
            </button>
          </div>
          <div style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted);flex-shrink:0">
            <span>1.0 数据库已接入：<strong style="color:var(--gold-strong)">${stats.bases || 0}</strong> 底材 · <strong style="color:var(--gold-strong)">${stats.market_items || 0}</strong> 实时物价 · <strong style="color:var(--gold-strong)">${stats.skills || 0}</strong> 技能</span>
            <button class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.resetCurrentTab()">重置本页</button>
          </div>
        </div>
      </div>

      <div class="wk-body">
        <section class="wk-pane" id="wkpane-desktop" role="tabpanel" aria-labelledby="wktab-desktop"></section>
        <section class="wk-pane" id="wkpane-appraise" role="tabpanel" aria-labelledby="wktab-appraise"></section>
        <section class="wk-pane" id="wkpane-roi" role="tabpanel" aria-labelledby="wktab-roi"></section>
        <section class="wk-pane" id="wkpane-filter" role="tabpanel" aria-labelledby="wktab-filter"></section>
        <section class="wk-pane" id="wkpane-i18n" role="tabpanel" aria-labelledby="wktab-i18n"></section>
        <section class="wk-pane" id="wkpane-patch" role="tabpanel" aria-labelledby="wktab-patch"></section>
        <section class="wk-pane" id="wkpane-diagnose" role="tabpanel" aria-labelledby="wktab-diagnose"></section>
        <section class="wk-pane" id="wkpane-maps" role="tabpanel" aria-labelledby="wktab-maps"></section>
        <section class="wk-pane" id="wkpane-campaign" role="tabpanel" aria-labelledby="wktab-campaign"></section>
      </div>
    `;
    renderDesktopStudio();
    if (window.PoE2PlayerHub) {
      window.PoE2PlayerHub.renderAppraiseStudio(document.getElementById("wkpane-appraise"));
      window.PoE2PlayerHub.renderRoiStudio(document.getElementById("wkpane-roi"));
    }
    renderFilterStudio();
    renderI18nStudio();
    renderPatchStudio();
    renderDiagnoseStudio();
    renderMapsStudio();
    renderCampaignStudio();
    loadDesktopPkgInfo();
  }

  function switchTab(tab, persist = true) {
    const valid = ["desktop", "appraise", "roi", "filter", "i18n", "patch", "diagnose", "maps", "campaign"];
    const t = valid.includes(tab) ? tab : "desktop";
    STATE.tab = t;
    if (persist) saveState();
    valid.forEach(k => {
      const btn = document.getElementById("wktab-" + k);
      const pane = document.getElementById("wkpane-" + k);
      if (btn) {
        btn.classList.toggle("active", k === t);
        btn.setAttribute("aria-selected", k === t ? "true" : "false");
      }
      if (pane) pane.classList.toggle("active", k === t);
    });
    const dBtn = document.getElementById("topbar-desktop-btn");
    if (dBtn && document.body.getAttribute("data-ws") === "workshop") {
      dBtn.classList.toggle("active", t === "desktop");
    }
  }

  function escCode(s) {
    return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  function renderGuideCard(tabKey) {
    const g = CATALOG?.guides?.[tabKey];
    if (!g) return "";
    const pathsHtml = (g.paths || []).map(p => `
      <div class="wk-path-row">
        <div>
          <div style="font-size:11px;color:var(--muted);margin-bottom:2px">${esc(p.label)}</div>
          <div class="wk-path-code">${esc(p.path)}</div>
        </div>
        <button class="btn" style="padding:3px 9px;font-size:11.5px" data-copy="${esc(p.path)}" onclick="PoE2Workshop.copyRaw(this.dataset.copy,'路径')">复制路径</button>
      </div>
    `).join("");
    const stepsHtml = (g.steps || []).map((st, idx) => `
      <div class="wk-step-item">
        <span class="wk-step-num">${idx + 1}</span>
        <div>
          <div style="font-size:12.5px;font-weight:700;color:var(--text);margin-bottom:2px">${esc(st.title)}</div>
          <div style="font-size:12px;color:var(--muted);line-height:1.58">${escCode(st.detail)}</div>
        </div>
      </div>
    `).join("");
    const faqHtml = (g.faq || []).map(f => `
      <div class="wk-faq-item">
        <div style="font-weight:700;color:var(--gold-strong);margin-bottom:2px">Q：${esc(f.q)}</div>
        <div style="color:var(--text)">A：${escCode(f.a)}</div>
      </div>
    `).join("");
    return `
      <div class="wk-card wk-guide-card">
        <details open>
          <summary class="wk-guide-summary">
            <span style="display:inline-flex;align-items:center;gap:8px">
              📖 ${esc(g.title)} <span class="wk-tag wk-tag-safe">${esc(g.badge || "")}</span>
            </span>
            <span style="display:inline-flex;align-items:center;gap:8px">
              <button class="btn btn-gold-outline" style="padding:3px 10px;font-size:11.5px" onclick="event.preventDefault();event.stopPropagation();PoE2Workshop.openDiagnoseFor('${esc(tabKey)}')">遇到报错？点此 AI 诊断 →</button>
              <span style="font-size:11.5px;color:var(--muted);font-weight:500">点击折叠/展开</span>
            </span>
          </summary>
          ${pathsHtml ? `<div class="wk-path-list">${pathsHtml}</div>` : ""}
          <div class="wk-step-list">${stepsHtml}</div>
          ${faqHtml ? `<div style="margin-top:10px">${faqHtml}</div>` : ""}
        </details>
      </div>
    `;
  }

  function resetCurrentTab() {
    if (STATE.tab === "filter") {
      STATE.filter = structuredClone(DEFAULT_STATE.filter);
      saveState();
      renderFilterStudio();
      refreshFilterPreview();
    } else if (STATE.tab === "i18n") {
      STATE.i18n = structuredClone(DEFAULT_STATE.i18n);
      saveState();
      renderI18nStudio();
      refreshI18nPreview();
    } else {
      STATE.patch = structuredClone(DEFAULT_STATE.patch);
      saveState();
      renderPatchStudio();
      refreshPatchPreviews();
    }
    toast("已恢复默认配置");
  }

  /* ========================== 1. 掉落过滤工坊（双模式：Pro Studio + 快速向导） ========================== */
  function renderFilterStudio() {
    const host = document.getElementById("wkpane-filter");
    if (!host || !CATALOG) return;
    if (window.PoE2FilterPro) {
      window.PoE2FilterPro.renderRoot();
      return;
    }
    renderFilterQuickWizard(host);
  }

  function renderFilterQuickWizard(host) {
    if (!host || !CATALOG) return;
    const f = STATE.filter;
    const mt = CATALOG.market_tiers || {};
    const themePal = (CATALOG.themes[f.theme] || CATALOG.themes.sanctum_gold).palette;

    const strictHtml = (CATALOG.strictness_presets || []).map(p => `
      <button class="wk-preset-card ${f.strictness === p.level ? "active" : ""}" onclick="PoE2Workshop.setStrictness(${p.level})">
        <div class="wk-preset-name">${esc(p.name)}</div>
        <div class="wk-preset-desc">${esc(p.desc)}</div>
      </button>
    `).join("");

    const themeHtml = Object.entries(CATALOG.themes || {}).map(([tid, th]) => {
      const sw = ["t0", "t1", "t2", "waystone_hi", "build_base"]
        .map(k => `<span class="wk-swatch" style="background:${rgbaToCss(th.palette[k].bg)};border-color:${rgbaToCss(th.palette[k].border)}"></span>`).join("");
      return `
        <button class="wk-preset-card ${f.theme === tid ? "active" : ""}" onclick="PoE2Workshop.setFilterField('theme','${tid}')">
          <div class="wk-preset-name">${esc(th.name)}</div>
          <div class="wk-preset-desc">${esc(th.desc)}</div>
          <div class="wk-swatches">${sw}</div>
        </button>
      `;
    }).join("");

    const archOpts = `<option value="">不限定职业（仅用下方手工勾选底材）</option>` +
      Object.entries(CATALOG.build_archetypes || {}).map(([aid, a]) =>
        `<option value="${esc(aid)}" ${f.build_archetype === aid ? "selected" : ""}>${esc(a.label)}</option>`
      ).join("");

    const styleRows = TIER_ROWS.map(row => {
      const baseSt = themePal[row.key] || {};
      const ov = (f.style_overrides && f.style_overrides[row.key]) || {};
      const cur = Object.assign({}, baseSt, ov);
      const beamOpts = BEAM_OPTIONS.map(([val, lb]) => `<option value="${esc(val)}" ${(cur.beam || "") === val ? "selected" : ""}>${esc(lb)}</option>`).join("");
      const iconOpts = ICON_OPTIONS.map(([val, lb]) => `<option value="${esc(val)}" ${(cur.icon || "") === val ? "selected" : ""}>${esc(lb)}</option>`).join("");
      return `
        <tr>
          <td><strong>${esc(row.label)}</strong><div style="font-size:11px;color:var(--dim)">${esc(row.hint)}</div></td>
          <td>
            <input type="color" class="wk-color-pick" title="文字色" value="${rgbaToHex(cur.text, "#ffffff")}" onchange="PoE2Workshop.setTierStyle('${row.key}','text',this.value,255)">
            <input type="color" class="wk-color-pick" title="背景色" value="${rgbaToHex(cur.bg, "#141117")}" onchange="PoE2Workshop.setTierStyle('${row.key}','bg',this.value,245)">
            <input type="color" class="wk-color-pick" title="边框色" value="${rgbaToHex(cur.border, "#d8a85a")}" onchange="PoE2Workshop.setTierStyle('${row.key}','border',this.value,255)">
          </td>
          <td><select class="wk-select" style="padding:4px 6px;font-size:11.5px" onchange="PoE2Workshop.setTierStyleRaw('${row.key}','beam',this.value)">${beamOpts}</select></td>
          <td><select class="wk-select" style="padding:4px 6px;font-size:11.5px" onchange="PoE2Workshop.setTierStyleRaw('${row.key}','icon',this.value)">${iconOpts}</select></td>
          <td><input class="wk-input" style="padding:4px 6px;font-size:11.5px;width:110px" placeholder="如 divine.wav" value="${esc((f.custom_sounds || {})[row.key] || "")}" onchange="PoE2Workshop.setCustomSound('${row.key}',this.value)"></td>
          <td><button class="btn" style="padding:3px 8px;font-size:11.5px" onclick="PoE2Workshop.playDropSound('${row.key}')">试听</button></td>
        </tr>
      `;
    }).join("");

    host.innerHTML = `
      <div class="wk-split">
        <div>
          <!-- Card 1: 基础配置 & 严格度 & 主题 -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">1. 服区语系、严格度与视觉主题</div>
              <div class="wk-seg">
                <button class="${f.server_lang === "global_en" ? "active" : ""}" onclick="PoE2Workshop.setFilterField('server_lang','global_en')">国际服（英文匹配）</button>
                <button class="${f.server_lang === "cn_zh" ? "active" : ""}" onclick="PoE2Workshop.setFilterField('server_lang','cn_zh')">国服（简体匹配）</button>
              </div>
            </div>
            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>过滤器文件名</span></label>
                <input class="wk-input" value="${esc(f.filter_name)}" oninput="PoE2Workshop.setFilterField('filter_name',this.value,false)">
              </div>
              <div class="wk-field">
                <label><span>实时市价自动分档（${esc(CATALOG.league_cn || "1.0")}）</span><span style="color:var(--gold)">${f.server_lang === "cn_zh" ? `腾讯国服 1 神圣 ≈ ${Math.round(CATALOG.cn_rates?.divine_to_exalted || CATALOG.rates?.divine_to_exalted || 180)} 崇高` : `1 神圣 ≈ ${Math.round(CATALOG.rates?.divine_to_exalted || 500)} 崇高`}</span></label>
                <label class="wk-check" style="padding:7px 10px;border:1px solid var(--border);border-radius:7px;background:var(--bg-deep)">
                  <input type="checkbox" ${f.use_live_market ? "checked" : ""} onchange="PoE2Workshop.setFilterField('use_live_market',this.checked)">
                  <span>联动实时物价六档分级（神圣级 ${mt.t0_count || 0} / 高价级 ${mt.t1_count || 0} / 常用级 ${mt.t2_count || 0}）</span>
                </label>
                <label class="wk-check" style="padding:7px 10px;margin-top:6px;border:1px solid rgba(216,168,90,.35);border-radius:7px;background:rgba(216,168,90,.06)">
                  <input type="checkbox" ${f.enable_price_voice ? "checked" : ""} onchange="PoE2Workshop.setFilterField('enable_price_voice',this.checked)">
                  <span style="color:var(--gold-strong)">🔊 开启实时报价值中文语音（配合一键安装包或桌面助手自动合成语音）</span>
                </label>
              </div>
            </div>
            <div style="font-size:12px;color:var(--muted);margin:8px 0 6px">选择严格度预设（切换时自动匹配推荐引路石、宝石与金币门槛）：</div>
            <div class="wk-preset-grid">${strictHtml}</div>
            <div style="font-size:12px;color:var(--muted);margin:12px 0 6px">选择地面标签配色主题：</div>
            <div class="wk-theme-grid">${themeHtml}</div>
          </div>

          <!-- Card 2: 门槛微调 & 分级配色/自定义音效 -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">2. 掉落门槛与分级外观 / 语音微调</div>
              <span class="wk-tag">自定义音效请放入游戏过滤器同目录</span>
            </div>
            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>引路石最低显示阶位</span><strong class="mono-num" style="color:var(--gold-strong)" id="wk-lbl-ws">${f.min_waystone_tier} 阶</strong></label>
                <input type="range" min="1" max="16" value="${f.min_waystone_tier}" oninput="document.getElementById('wk-lbl-ws').textContent=this.value+' 阶';PoE2Workshop.setFilterField('min_waystone_tier',Number(this.value),false)">
              </div>
              <div class="wk-field">
                <label><span>未切割宝石最低等级</span><strong class="mono-num" style="color:var(--gold-strong)" id="wk-lbl-gem">${f.min_skill_gem_level} 级</strong></label>
                <input type="range" min="1" max="20" value="${f.min_skill_gem_level}" oninput="document.getElementById('wk-lbl-gem').textContent=this.value+' 级';PoE2Workshop.setFilterField('min_skill_gem_level',Number(this.value),false)">
              </div>
              <div class="wk-field">
                <label><span>专属底材最低物品等级</span><strong class="mono-num" style="color:var(--gold-strong)" id="wk-lbl-ilvl">物等 ${f.min_base_ilvl}</strong></label>
                <input type="range" min="65" max="86" value="${f.min_base_ilvl}" oninput="document.getElementById('wk-lbl-ilvl').textContent='物等 '+this.value;PoE2Workshop.setFilterField('min_base_ilvl',Number(this.value),false)">
              </div>
              <div class="wk-field">
                <label><span>金币最低堆叠</span><strong class="mono-num" style="color:var(--gold-strong)" id="wk-lbl-gold">${f.min_gold}</strong></label>
                <input type="range" min="0" max="5000" step="50" value="${f.min_gold}" oninput="document.getElementById('wk-lbl-gold').textContent=this.value;PoE2Workshop.setFilterField('min_gold',Number(this.value),false)">
              </div>
            </div>
            <div class="wk-toggle-row" style="margin-bottom:12px">
              <label class="wk-check"><input type="checkbox" ${f.show_salvage ? "checked" : ""} onchange="PoE2Workshop.setFilterField('show_salvage',this.checked)"><span>显示拆解材料装（带孔/品质≥10%）</span></label>
              <label class="wk-check"><input type="checkbox" ${f.show_rare_jewelry ? "checked" : ""} onchange="PoE2Workshop.setFilterField('show_rare_jewelry',this.checked)"><span>显示稀有首饰（项链/戒指/腰带）</span></label>
              <label class="wk-check"><input type="checkbox" ${f.show_scrolls ? "checked" : ""} onchange="PoE2Workshop.setFilterField('show_scrolls',this.checked)"><span>显示鉴定卷轴</span></label>
            </div>
            <div style="overflow-x:auto">
              <table class="wk-style-table">
                <thead>
                  <tr><th>掉落层级</th><th>字 / 底 / 框</th><th>光柱</th><th>小地图图标</th><th>自定义语音文件</th><th>试听</th></tr>
                </thead>
                <tbody>${styleRows}</tbody>
              </table>
            </div>
          </div>

          <!-- Card 3: 流派专属底材高亮（联动天赋构筑台） -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">3. 职业与流派专属做装底材高亮</div>
              <button class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.syncFromWorkbench()">⚡ 读取天赋构筑台当前职业</button>
            </div>
            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>一键按职业流派高亮终局顶级底材</span></label>
                <select class="wk-select" onchange="PoE2Workshop.setFilterField('build_archetype',this.value)">${archOpts}</select>
              </div>
              <div class="wk-field">
                <label><span>从全量 1,829 底材库搜索追加必捡底材</span></label>
                <input class="wk-input" placeholder="输入底材名搜索（如 双弦弓 / 祭礼法杖）…" value="${esc(BASE_SEARCH_Q)}" oninput="PoE2Workshop.searchBases(this.value)">
              </div>
            </div>
            <div id="wk-base-picker-results" class="wk-chip-list"></div>
            <div id="wk-base-selected-wrap" style="margin-top:10px"></div>
          </div>

          <!-- Card 4: 导入已有过滤文件 & 自定义置顶规则 -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">4. 导入已有过滤文件编辑与自定义置顶规则</div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <label class="btn" style="padding:4px 10px;font-size:12px;cursor:pointer">
                  📂 导入本地过滤文件
                  <input type="file" accept=".filter,.txt" style="display:none" onchange="PoE2Workshop.importFilterFile(this)">
                </label>
                <button class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.addCustomRule()">+ 新增置顶规则</button>
              </div>
            </div>
            <div class="wk-subdesc">支持上传你正在使用的本地过滤文件，解析后直接开关显示/隐藏、修改备注与条件并合并导出。</div>
            <div id="wk-custom-rules-list"></div>
          </div>

          ${renderGuideCard("filter")}
        </div>

        <!-- Right Sticky Column: Ground Drop Simulator + Export + Code Preview -->
        <div class="wk-sticky-col">
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">地面掉落实时模拟器</div>
              <span style="font-size:11.5px;color:var(--muted)">点击任意标签试听掉落音效</span>
            </div>
            <div class="wk-drop-arena" id="wk-drop-arena">
              <div style="color:var(--muted);font-size:12px">生成预览中…</div>
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:12px">
              <button class="btn btn-primary" style="padding:9px 12px" onclick="PoE2Workshop.exportFilter('zip')">📦 下载一键安装包（含安装脚本）</button>
              <button class="btn btn-gold-outline" style="padding:9px 12px" onclick="PoE2Workshop.exportFilter('filter')">⬇ 仅下载过滤文件</button>
            </div>
            <div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap">
              <button class="btn btn-gold-outline" style="flex:1;padding:6px 10px" id="wk-btn-cloud-filter" onclick="PoE2Workshop.saveFilterToCloud()" title="登录后保存到云端，在桌面悬浮助手点「同步网页云端过滤」即可一键直装进游戏">☁️ 保存到云端（桌面一键同步）</button>
              <button class="btn" style="padding:6px 10px" onclick="PoE2Workshop.copyFilterText()">📋 复制代码</button>
              <button class="btn" style="padding:6px 10px" onclick="PoE2Workshop.toggleFilterCode()">源码</button>
            </div>
          </div>

          <div class="wk-card" id="wk-filter-code-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">实时生成的过滤规则源码预览</div>
              <span class="mono-num" style="font-size:11.5px;color:var(--muted)" id="wk-filter-stats">—</span>
            </div>
            <pre class="wk-code" id="wk-filter-code">加载中…</pre>
          </div>
        </div>
      </div>
    `;
    renderBasePicker();
    renderCustomRules();
    if (LAST_FILTER_RES) paintFilterPreview(LAST_FILTER_RES);
  }

  function setStrictness(lv) {
    const f = STATE.filter;
    f.strictness = lv;
    f.min_waystone_tier = lv <= 1 ? 1 : (lv === 2 ? 5 : (lv === 3 ? 11 : (lv === 4 ? 14 : 15)));
    f.min_skill_gem_level = lv <= 1 ? 1 : (lv === 2 ? 14 : (lv === 3 ? 18 : 19));
    f.min_gold = lv === 0 ? 0 : (lv === 1 ? 100 : (lv === 2 ? 250 : (lv === 3 ? 600 : 1200)));
    f.show_salvage = lv <= 3;
    f.show_scrolls = lv <= 1;
    f.show_rare_jewelry = lv <= 3;
    saveState();
    renderFilterStudio();
    refreshFilterPreview();
  }

  function setFilterField(key, val, rerender = true) {
    STATE.filter[key] = val;
    if (key === "server_lang" && val === "cn_zh") {
      STATE.filter.compat_price_patch = true;
    }
    if (!STATE.filter.unid_tier_rules || typeof STATE.filter.unid_tier_rules !== "object") {
      STATE.filter.unid_tier_rules = { enabled: true, min_tier: 4, classes: [] };
    }
    STATE.filter.unid_tier_rules._compat_price_patch = Boolean(STATE.filter.compat_price_patch);
    saveState();
    if (rerender) renderFilterStudio();
    scheduleFilterRefresh();
  }

  function setTierStyle(tierKey, prop, hexVal, alpha = 255) {
    if (!STATE.filter.style_overrides[tierKey]) STATE.filter.style_overrides[tierKey] = {};
    STATE.filter.style_overrides[tierKey][prop] = hexToRgba(hexVal, alpha);
    saveState();
    scheduleFilterRefresh();
  }

  function setTierStyleRaw(tierKey, prop, rawVal) {
    if (!STATE.filter.style_overrides[tierKey]) STATE.filter.style_overrides[tierKey] = {};
    STATE.filter.style_overrides[tierKey][prop] = rawVal;
    saveState();
    scheduleFilterRefresh();
  }

  function setCustomSound(tierKey, val) {
    if (!STATE.filter.custom_sounds) STATE.filter.custom_sounds = {};
    let v = String(val || "").trim();
    if (v && window.PoE2FilterPro?.migrateAudioPath) {
      v = window.PoE2FilterPro.migrateAudioPath(v);
    }
    if (v) STATE.filter.custom_sounds[tierKey] = v;
    else delete STATE.filter.custom_sounds[tierKey];
    saveState();
    scheduleFilterRefresh();
  }

  function searchBases(q) {
    BASE_SEARCH_Q = String(q || "").trim();
    renderBasePicker();
  }

  function renderBasePicker() {
    const resBox = document.getElementById("wk-base-picker-results");
    const selBox = document.getElementById("wk-base-selected-wrap");
    if (!resBox || !selBox || !CATALOG) return;
    const isCn = STATE.filter.server_lang === "cn_zh";
    const selArr = STATE.filter.highlight_bases || [];
    const pickedLow = new Set(selArr.map(s => String(s || "").trim().toLowerCase()));
    const q = BASE_SEARCH_Q.toLowerCase();
    const pool = (CATALOG.bases || []).filter(b => {
      if (!b || !b.name_en || String(b.name_en).toUpperCase().startsWith("DNT")) return false;
      if (isCn && b.cn_valid === false) return false;
      return true;
    });
    const matches = (q
      ? pool.filter(b =>
          String(b.name_cn || "").toLowerCase().includes(q) ||
          String(b.name_en || "").toLowerCase().includes(q) ||
          String(b.category || "").toLowerCase().includes(q)
        )
      : [...pool].sort((a, b) => Number(b.req_level || 0) - Number(a.req_level || 0))
    ).slice(0, 60);

    resBox.innerHTML = matches.map(b => {
      const isSel = pickedLow.has(String(b.name_en).toLowerCase()) || pickedLow.has(String(b.name_cn || "").toLowerCase());
      return `<button type="button" class="wk-chip ${isSel ? "selected" : ""}" data-val="${esc(b.name_en)}" onclick="PoE2Workshop.toggleHighlightBase(this.dataset.val)">
        <span>${isSel ? "☑" : "☐"} ${esc(b.name_cn || b.name_en)}</span><span style="color:var(--dim);font-size:11px">${esc(b.category)}${b.req_level ? ` Lv.${b.req_level}` : ""}</span>
      </button>`;
    }).join("") || `<span style="font-size:12px;color:var(--dim)">没有匹配的 1.0 官方底材</span>`;

    const enToCnBase = nm => {
      const low = String(nm || "").trim().toLowerCase();
      const hit = (CATALOG.bases || []).find(x =>
        String(x.name_en || "").toLowerCase() === low || String(x.name_cn || "").toLowerCase() === low
      );
      return hit ? (hit.name_cn || nm) : nm;
    };
    selBox.innerHTML = selArr.length
      ? `<div style="font-size:11.5px;color:var(--muted);margin-bottom:4px">已手工追加的专属底材 (${selArr.length})：</div><div class="wk-chip-list">` +
        selArr.map(nm => `<button type="button" class="wk-chip selected" data-val="${esc(nm)}" onclick="PoE2Workshop.toggleHighlightBase(this.dataset.val)">${esc(enToCnBase(nm))} <span class="wk-x">×</span></button>`).join("") +
        `</div>`
      : `<div style="font-size:11.5px;color:var(--dim)">提示：上方选定职业流派后会自动高亮该职业全套终局顶级底材，也可在此额外点选任意单件底材（支持连续多选）。</div>`;
  }

  function toggleHighlightBase(nameVal) {
    const raw = String(nameVal || "").trim();
    if (!raw) return;
    const low = raw.toLowerCase();
    const hit = (CATALOG?.bases || []).find(x =>
      String(x.name_en || "").toLowerCase() === low || String(x.name_cn || "").toLowerCase() === low
    );
    const canonEn = hit ? hit.name_en : raw;
    const canonCn = hit ? (hit.name_cn || "") : "";
    const aliases = new Set([low, canonEn.toLowerCase(), canonCn.toLowerCase()].filter(Boolean));
    const arr = Array.isArray(STATE.filter.highlight_bases) ? [...STATE.filter.highlight_bases] : [];
    const existed = arr.some(x => aliases.has(String(x || "").trim().toLowerCase()));
    if (existed) {
      STATE.filter.highlight_bases = arr.filter(x => !aliases.has(String(x || "").trim().toLowerCase()));
    } else {
      arr.push(canonEn);
      STATE.filter.highlight_bases = arr;
    }
    saveState();
    renderBasePicker();
    scheduleFilterRefresh();
  }

  function syncFromWorkbench() {
    const cls = (typeof TREE !== "undefined" && (TREE.ascKey || TREE.classKey)) || (window.POB2_PROFILE && (window.POB2_PROFILE.ascendancy_name || window.POB2_PROFILE.class_name)) || "";
    if (!cls) {
      toast("天赋构筑台尚未导入或选择职业，请先在「天赋构筑台」选职业或导入 PoB2 码");
      return;
    }
    STATE.filter.workbench_class = cls;
    // 自动匹配最接近的职业流派下拉框
    let matchedArch = "";
    const kwMap = [
      ["ranger_bow", ["游侠", "锐眼", "追猎者", "女猎手", "亚马逊"]],
      ["duelist_sword", ["决斗者", "万兵之主", "断罪骁骑"]],
      ["shadow_trap", ["暗影", "潜伏者", "暗影大师"]],
      ["monk_qstaff", ["行者", "武僧", "夏乌拉", "武圣", "祈求者"]],
      ["witch_caster", ["女巫", "魔法师", "巫妖", "驱炎使", "命源法师", "风暴编织者", "塑时术师"]],
      ["merc_xbow", ["佣兵", "战术家", "古灵", "猎巫人"]],
      ["warrior_slam", ["野蛮人", "战士", "泰坦", "奇塔弗", "战争使者"]],
      ["druid_shape", ["德鲁伊", "神谕者", "萨满", "灵魂行者"]],
    ];
    for (const [aid, keys] of kwMap) {
      if (keys.some(k => cls.includes(k))) { matchedArch = aid; break; }
    }
    if (matchedArch) STATE.filter.build_archetype = matchedArch;
    saveState();
    renderFilterStudio();
    refreshFilterPreview();
    toast(`已同步天赋构筑台职业「${cls}」并高亮专属终局底材！`);
  }

  async function importFilterFile(input) {
    const file = input.files && input.files[0];
    if (!file) return;
    const text = await file.text();
    input.value = "";
    try {
      const res = await fetch("/api/workshop/filter/parse", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: text }),
      }).then(r => r.json());
      if (!res.ok || !res.rules?.length) {
        toast("未解析到有效的 Show/Hide 过滤规则");
        return;
      }
      STATE.filter.custom_rules = res.rules.slice(0, 40);
      saveState();
      renderFilterStudio();
      refreshFilterPreview();
      toast(`已成功导入 ${res.rules.length} 条规则（前 ${STATE.filter.custom_rules.length} 条已载入可视化编辑器）`);
    } catch (e) {
      toast("解析 .filter 失败：" + (e.message || e));
    }
  }

  function addCustomRule() {
    const isCn = STATE.filter.server_lang === "cn_zh";
    STATE.filter.custom_rules.unshift({
      id: "usr_" + Date.now(),
      enabled: true,
      action: "Show",
      comment: "自定义必捡高亮规则",
      conditions: [isCn ? 'BaseType "双弦弓" "重革腰带"' : 'BaseType "Dualstring Bow" "Heavy Belt"', "ItemLevel >= 80"],
      style: { text: "255 245 180 255", bg: "120 22 48 250", border: "255 210 110 255", size: 42, beam: "Red", icon: "0 Red Star", sound: "6 280" },
      custom_sound: "",
    });
    saveState();
    renderCustomRules();
    scheduleFilterRefresh();
  }

  function renderCustomRules() {
    const box = document.getElementById("wk-custom-rules-list");
    if (!box) return;
    const rules = STATE.filter.custom_rules || [];
    if (!rules.length) {
      box.innerHTML = `<div style="font-size:12px;color:var(--dim);padding:6px 2px">暂无自定义或导入的规则。点击右上角「导入本地 .filter」或「+ 新增置顶规则」即可开始可视化编辑。</div>`;
      return;
    }
    box.innerHTML = rules.map((r, idx) => `
      <div class="wk-rule-row">
        <div class="wk-rule-top">
          <input type="checkbox" ${r.enabled !== false ? "checked" : ""} onchange="PoE2Workshop.updateRule(${idx},'enabled',this.checked)" style="accent-color:var(--gold)">
          <select class="wk-select" style="width:82px;padding:3px 6px;font-size:12px" onchange="PoE2Workshop.updateRule(${idx},'action',this.value)">
            <option value="Show" ${r.action === "Show" ? "selected" : ""}>显示</option>
            <option value="Hide" ${r.action === "Hide" ? "selected" : ""}>隐藏</option>
          </select>
          <input class="wk-input" style="flex:1;min-width:150px;padding:4px 8px;font-size:12px" value="${esc(r.comment || "")}" placeholder="规则备注" onchange="PoE2Workshop.updateRule(${idx},'comment',this.value)">
          <input class="wk-input" style="width:120px;padding:4px 8px;font-size:11.5px" value="${esc(r.custom_sound || "")}" placeholder="自定义音频" onchange="PoE2Workshop.updateRule(${idx},'custom_sound',this.value)">
          <button class="btn" style="padding:3px 8px;font-size:11.5px;color:#F5A3AA" onclick="PoE2Workshop.deleteRule(${idx})">删除</button>
        </div>
        <textarea class="wk-textarea" rows="2" style="font-family:var(--font-mono);font-size:11.5px" placeholder="每行一条过滤条件（建议在专业过滤工坊用可视化积木编辑）" onchange="PoE2Workshop.updateRuleConds(${idx},this.value)">${esc((r.conditions || []).join("\n"))}</textarea>
      </div>
    `).join("");
  }

  function updateRule(idx, key, val) {
    if (!STATE.filter.custom_rules[idx]) return;
    STATE.filter.custom_rules[idx][key] = val;
    saveState();
    scheduleFilterRefresh();
  }
  function updateRuleConds(idx, val) {
    if (!STATE.filter.custom_rules[idx]) return;
    STATE.filter.custom_rules[idx].conditions = String(val || "").split("\n").map(s => s.trim()).filter(Boolean);
    saveState();
    scheduleFilterRefresh();
  }
  function deleteRule(idx) {
    STATE.filter.custom_rules.splice(idx, 1);
    saveState();
    renderCustomRules();
    scheduleFilterRefresh();
  }

  function scheduleFilterRefresh() {
    clearTimeout(FILTER_TIMER);
    FILTER_TIMER = setTimeout(refreshFilterPreview, 180);
  }

  function buildFilterRequestPayload(extra = {}, includeAudioBytes = false) {
    const payload = window.PoE2FilterPro?.buildPayload
      ? window.PoE2FilterPro.buildPayload(STATE.filter, { includeAudioBytes: Boolean(includeAudioBytes) })
      : (() => {
          const cp = structuredClone(STATE.filter);
          if (!cp.unid_tier_rules || typeof cp.unid_tier_rules !== "object") {
            cp.unid_tier_rules = { enabled: true, min_tier: 4, classes: [] };
          }
          if (typeof cp.compat_price_patch !== "boolean") {
            cp.compat_price_patch = cp.server_lang === "cn_zh";
          }
          cp.unid_tier_rules._compat_price_patch = Boolean(cp.compat_price_patch);
          if (!includeAudioBytes) {
            cp.uploaded_sounds = [];
          } else {
            cp.uploaded_sounds = (cp.uploaded_sounds || [])
              .filter(u => u && u.filename && (u.data_b64 || u.data_base64))
              .map(u => ({
                filename: u.filename,
                display_name: u.display_name || u.filename,
                mime: u.mime || "audio/wav",
                data_b64: u.data_b64 || u.data_base64,
              }));
          }
          return cp;
        })();
    return Object.assign(payload, extra);
  }

  async function refreshFilterPreview() {
    try {
      const res = await fetch("/api/workshop/filter/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(buildFilterRequestPayload({}, false)),
      }).then(r => r.json());
      LAST_FILTER_RES = res;
      paintFilterPreview(res);
    } catch (e) {
      const code = document.getElementById("wk-filter-code");
      if (code) code.textContent = "生成失败：" + (e.message || e);
    }
  }

  function paintFilterPreview(res) {
    const arena = document.getElementById("wk-drop-arena");
    const code = document.getElementById("wk-filter-code");
    const stats = document.getElementById("wk-filter-stats");
    if (arena && res.preview_drops) {
      arena.innerHTML = res.preview_drops.map(d => {
        const st = d.style || {};
        const beamCol = (st.beam || "").split(/\s+/)[0];
        const beamHex = BEAM_COLOR_HEX[beamCol] || "";
        const fontPx = Math.max(12, Math.min(20, Math.round((st.size || 34) * 0.43)));
        const shadowGlow = beamHex ? `0 0 18px ${beamHex}44, 0 -10px 24px ${beamHex}2e` : "0 4px 12px rgba(0,0,0,0.6)";
        return `
          <div class="wk-drop-item ${d.visible ? "" : "hidden-drop"}"
               data-tier="${esc(d.tier)}"
               onclick="PoE2Workshop.playDropSound(this.dataset.tier)"
               style="color:${rgbaToCss(st.text)};background:${rgbaToCss(st.bg)};border:2px solid ${rgbaToCss(st.border, "rgba(216,168,90,0.4)")};font-size:${fontPx}px;box-shadow:${shadowGlow}"
               title="点击试听该层级掉落音效">
            ${beamHex ? `<span class="wk-beam-dot" style="background:${beamHex};color:${beamHex}"></span>` : ""}
            <span>${esc(d.label)}</span>
            <span class="wk-drop-sub">${esc(d.sub)}</span>
          </div>
        `;
      }).join("");
    }
    if (stats) {
      const ms = res.market_summary || {};
      stats.textContent = `${res.line_count || 0} 行 · 专属底材 ${(res.build_bases || []).length} 种 · 市价神圣级 ${ms.t0 || 0} / 高价级 ${ms.t1 || 0}`;
    }
    if (code) code.textContent = res.filter_text || "";
    if (window.PoE2FilterPro) window.PoE2FilterPro.onPreviewUpdated(res);
  }

  function toggleFilterCode() {
    const el = document.getElementById("wk-filter-code");
    if (!el) return;
    el.style.maxHeight = el.style.maxHeight === "520px" ? "240px" : "520px";
  }

  function exportFilter(format) {
    const includeAudio = format === "zip";
    downloadPost(
      "/api/workshop/filter/export",
      buildFilterRequestPayload({ format }, includeAudio),
      format === "zip" ? "PoE2Lab_Filter.zip" : "PoE2Lab.filter"
    );
  }

  function copyFilterText() {
    copyText(LAST_FILTER_RES?.filter_text || "", "过滤器代码");
  }

  /* ========================== 2. 国际服汉化定制 ========================== */
  function renderI18nStudio() {
    const host = document.getElementById("wkpane-i18n");
    if (!host || !CATALOG) return;
    const i = STATE.i18n;
    const modes = [
      { id: "bilingual", name: "中英双语对照（推荐新手）", desc: "显示为「神圣石 (Divine Orb)」，查国际服市集与攻略零障碍" },
      { id: "zh_cn_slang", name: "简体中文 + 社区简称", desc: "通货与热门暗金标注简称，如「神圣石 [D]」「崇高石 [E]」「猎首 [HH]」" },
      { id: "zh_cn", name: "纯净简体中文", desc: "全量替换为 PoE2 1.0 官方简体中文，界面最清爽" },
    ];
    const scopes = [
      ["currency", "通货 / 预兆 / 符文 / 精华"],
      ["uniques", "456 件 1.0 传奇暗金"],
      ["skills", "1,182 个技能与辅助宝石"],
      ["bases", "1,829 个装备底材"],
      ["ui", "官方市集与 poe.ninja 网页导航/筛选"],
    ];

    host.innerHTML = `
      <div class="wk-split">
        <div>
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">1. 汉化显示模式与词库范围</div>
              <span class="wk-tag wk-tag-cyan">基于本站全量 1.0 官方中英词库</span>
            </div>
            <div class="wk-preset-grid">
              ${modes.map(m => `
                <button class="wk-preset-card ${i.mode === m.id ? "active" : ""}" onclick="PoE2Workshop.setI18nField('mode','${m.id}')">
                  <div class="wk-preset-name">${esc(m.name)}</div>
                  <div class="wk-preset-desc">${esc(m.desc)}</div>
                </button>
              `).join("")}
            </div>
            <div class="wk-toggle-row" style="margin-top:12px">
              ${scopes.map(([k, lb]) => `
                <label class="wk-check">
                  <input type="checkbox" ${i.scopes.includes(k) ? "checked" : ""} onchange="PoE2Workshop.toggleI18nScope('${k}',this.checked)">
                  <span>${esc(lb)}</span>
                </label>
              `).join("")}
            </div>
            <div class="wk-form-row" style="margin-top:12px">
              <div class="wk-field">
                <label><span>客户端补丁推荐中文字体（用于 LibGGPK3/VPatchGGPK3 清单）</span></label>
                <select class="wk-select" onchange="PoE2Workshop.setI18nField('font_name',this.value,false)">
                  ${["HarmonyOS Sans SC / 思源黑体", "MiSans / 小米兰亭", "LXGW WenKai / 霞鹜文楷", "Microsoft YaHei UI / 微软雅黑"].map(fn =>
                    `<option value="${esc(fn)}" ${i.font_name === fn ? "selected" : ""}>${esc(fn)}</option>`
                  ).join("")}
                </select>
              </div>
            </div>
          </div>

          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">2. 自定义术语覆盖（打造你的专属翻译黑话）</div>
              <span class="mono-num" style="font-size:12px;color:var(--gold-strong)" id="wk-i18n-custom-cnt">已自定义 ${Object.keys(i.custom_overrides || {}).length} 条</span>
            </div>
            <div class="wk-form-row">
              <div class="wk-field"><label><span>英文原文（精确词条）</span></label><input id="wk-i18n-en" class="wk-input" placeholder="如 Divine Orb 或 Headhunter"></div>
              <div class="wk-field"><label><span>你的自定义中文显示</span></label><input id="wk-i18n-cn" class="wk-input" placeholder="如 神圣石 [大D]"></div>
              <div class="wk-field" style="justify-content:flex-end"><button class="btn btn-gold-outline" style="height:33px" onclick="PoE2Workshop.addI18nOverride()">+ 添加覆盖词条</button></div>
            </div>
            <div id="wk-i18n-custom-chips" class="wk-chip-list" style="margin-bottom:10px"></div>

            <div class="wk-field" style="margin-top:8px">
              <label><span>快速点击内置热门词条进行个性化修改</span></label>
              <input class="wk-input" placeholder="筛选示例词条…" value="${esc(GLOSSARY_SEARCH_Q)}" oninput="PoE2Workshop.searchGlossary(this.value)">
            </div>
            <div id="wk-i18n-sample-list" class="wk-chip-list"></div>
          </div>

          ${renderGuideCard("i18n")}
        </div>

        <div class="wk-sticky-col">
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">实时翻译效果预览</div>
              <span class="mono-num" style="font-size:12px;color:var(--muted)" id="wk-i18n-total">—</span>
            </div>
            <div id="wk-i18n-preview-rows" style="display:flex;flex-direction:column;gap:6px;margin-bottom:12px"></div>

            <div class="wk-export-card primary-export" style="margin-bottom:10px">
              <div style="display:flex;justify-content:space-between;align-items:center">
                <strong style="color:var(--gold-strong)">官方市集 + poe.ninja 油猴汉化脚本 (.user.js)</strong>
                <span class="wk-tag wk-tag-safe">100% 零封号风险</span>
              </div>
              <div style="font-size:12px;color:var(--muted)">安装到 Chrome/Edge 油猴插件后，逛国际服官方交易站 (trade2) 和 poe.ninja 自动汉化，按 <code>Alt+T</code> 随时切回英文！</div>
              <button class="btn btn-primary" onclick="PoE2Workshop.exportI18n('userscript')">⬇ 导出自定义油猴脚本 (.user.js)</button>
            </div>

            <div class="wk-export-card" style="margin-bottom:10px">
              <div style="display:flex;justify-content:space-between;align-items:center">
                <strong>PoB2 / 查价插件术语覆盖词典 (.json)</strong>
                <span class="wk-tag wk-tag-safe">零风险纯字典</span>
              </div>
              <button class="btn btn-gold-outline" onclick="PoE2Workshop.exportI18n('glossary_json')">⬇ 导出 JSON 中英对照词典</button>
            </div>

            <div class="wk-export-card" style="border-color:rgba(216,168,90,.48);background:rgba(216,168,90,.07)">
              <div style="display:flex;justify-content:space-between;align-items:center">
                <strong style="color:var(--gold-strong)">国际服客户端一键中文 + 过滤 + 稳帧补丁（已全集成桌面版 v1.2.0）</strong>
                <span class="wk-tag wk-tag-warn">推荐 · 内置补丁引擎</span>
              </div>
              <div style="font-size:12px;color:var(--muted);line-height:1.6">网页版仅导出纯词典与油猴脚本；如需<strong>一键激活 Steam/Epic 国际服客户端内置繁中界面 + 7 段过场中文字幕（自动校验备份与一键还原）</strong>，并同步一站式直装掉落过滤与稳帧 Config.ini，请直接使用桌面悬浮助手 v1.2.0！</div>
              <div style="display:flex;gap:8px;flex-wrap:wrap">
                <button class="btn btn-primary" onclick="PoE2Workshop.switchTab('desktop')">前往下载一站式桌面版 v1.2.0 →</button>
                <button class="btn" onclick="PoE2Workshop.exportI18n('client_patch_zip')">仅下载词库包 (.zip)</button>
              </div>
            </div>

            <div class="wk-notice" style="margin-top:10px">
              <strong>安全提示：</strong>油猴脚本与 JSON 字典完全不修改游戏客户端，绝对零风险；如不想改动客户端文件又想在游戏内看懂英文装备词缀与实时市价，建议直接使用本站「<a href="javascript:void(0)" onclick="PoE2Workshop.switchTab('desktop')" style="color:var(--gold-strong);text-decoration:underline">桌面悬浮助手</a>」游戏内按 Ctrl+D 浮窗汉化查价。
            </div>
          </div>
        </div>
      </div>
    `;
    renderI18nCustomChips();
    renderI18nSampleList();
    if (LAST_I18N_RES) paintI18nPreview(LAST_I18N_RES);
  }

  function setI18nField(key, val, rerender = true) {
    STATE.i18n[key] = val;
    saveState();
    if (rerender) renderI18nStudio();
    refreshI18nPreview();
  }

  function toggleI18nScope(scope, checked) {
    const s = new Set(STATE.i18n.scopes || []);
    if (checked) s.add(scope); else s.delete(scope);
    STATE.i18n.scopes = Array.from(s);
    saveState();
    refreshI18nPreview();
  }

  function addI18nOverride() {
    const en = (document.getElementById("wk-i18n-en")?.value || "").trim();
    const cn = (document.getElementById("wk-i18n-cn")?.value || "").trim();
    if (!en || !cn) { toast("请同时填写英文原文和自定义中文"); return; }
    STATE.i18n.custom_overrides[en] = cn;
    document.getElementById("wk-i18n-en").value = "";
    document.getElementById("wk-i18n-cn").value = "";
    saveState();
    renderI18nCustomChips();
    refreshI18nPreview();
    toast(`已添加覆盖：${en} → ${cn}`);
  }

  function removeI18nOverride(en) {
    delete STATE.i18n.custom_overrides[en];
    saveState();
    renderI18nCustomChips();
    refreshI18nPreview();
  }

  function pickSampleForOverride(en, suggested) {
    const enEl = document.getElementById("wk-i18n-en");
    const cnEl = document.getElementById("wk-i18n-cn");
    if (enEl) enEl.value = en;
    if (cnEl) { cnEl.value = suggested; cnEl.focus(); }
  }

  function renderI18nCustomChips() {
    const box = document.getElementById("wk-i18n-custom-chips");
    const cnt = document.getElementById("wk-i18n-custom-cnt");
    const entries = Object.entries(STATE.i18n.custom_overrides || {});
    if (cnt) cnt.textContent = `已自定义 ${entries.length} 条`;
    if (!box) return;
    box.innerHTML = entries.map(([k, v]) =>
      `<button type="button" class="wk-chip selected" data-en="${esc(k)}" onclick="PoE2Workshop.removeI18nOverride(this.dataset.en)">${esc(k)} → ${esc(v)} <span class="wk-x">×</span></button>`
    ).join("");
  }

  function searchGlossary(q) {
    GLOSSARY_SEARCH_Q = String(q || "").trim();
    renderI18nSampleList();
  }

  function renderI18nSampleList() {
    const box = document.getElementById("wk-i18n-sample-list");
    if (!box || !CATALOG) return;
    const q = GLOSSARY_SEARCH_Q.toLowerCase();
    const list = (CATALOG.glossary_sample || []).filter(x =>
      !q || x.en.toLowerCase().includes(q) || x.cn.toLowerCase().includes(q) || x.slang.toLowerCase().includes(q)
    ).slice(0, 18);
    box.innerHTML = list.map(x =>
      `<button type="button" class="wk-chip" data-en="${esc(x.en)}" data-slang="${esc(x.slang)}" onclick="PoE2Workshop.pickSampleForOverride(this.dataset.en,this.dataset.slang)" title="点击填入上方自定义编辑">
        <span>${esc(x.en)}</span><span style="color:var(--gold)">→ ${esc(x.slang)}</span>
      </button>`
    ).join("");
  }

  async function refreshI18nPreview() {
    try {
      const res = await fetch("/api/workshop/i18n/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(STATE.i18n),
      }).then(r => r.json());
      LAST_I18N_RES = res;
      paintI18nPreview(res);
    } catch {}
  }

  function paintI18nPreview(res) {
    const tot = document.getElementById("wk-i18n-total");
    const box = document.getElementById("wk-i18n-preview-rows");
    if (tot) tot.textContent = `共 ${res.entry_count || 0} 条词库 · 自定义 ${res.custom_count || 0} 条`;
    if (box) {
      box.innerHTML = (res.preview_pairs || []).slice(0, 10).map(p => `
        <div style="display:flex;justify-content:space-between;gap:10px;padding:6px 10px;border-radius:6px;background:rgba(10,9,13,0.75);border:1px solid ${p.custom ? "var(--gold-border)" : "var(--border-subtle)"};font-size:12.5px">
          <span style="color:var(--muted);font-family:var(--font-mono)">${esc(p.en)}</span>
          <span style="color:var(--gold-strong);font-weight:600">${esc(p.mapped)} ${p.custom ? '<span class="wk-tag wk-tag-warn">自定义</span>' : ""}</span>
        </div>
      `).join("");
    }
  }

  function exportI18n(format) {
    const names = {
      userscript: "poe2lab_trade_i18n.user.js",
      glossary_json: "poe2lab_glossary.json",
      client_patch_zip: "PoE2Lab_国际服汉化定制包.zip",
    };
    downloadPost("/api/workshop/i18n/export", Object.assign({}, STATE.i18n, { format }), names[format] || "poe2lab_i18n.zip");
  }

  /* ========================== 3. 国服 & 国际服功能补丁 ========================== */
  function renderPatchStudio() {
    const host = document.getElementById("wkpane-patch");
    if (!host || !CATALOG) return;
    const p = STATE.patch;
    const rg = CATALOG.regex_presets || {};
    const iniP = CATALOG.ini_presets || {};
    const curIniVals = Object.assign({}, (iniP[p.ini_preset] || iniP.fps_turbo).values, p.ini_values || {});

    const avoidHtml = (rg.waystone_avoid || []).map(item => {
      const checked = p.avoid_ids.includes(item.id);
      return `
        <label class="wk-regex-item ${checked ? "checked-avoid" : ""}">
          <input type="checkbox" ${checked ? "checked" : ""} onchange="PoE2Workshop.togglePatchList('avoid_ids','${item.id}',this.checked)">
          <div>
            <div style="font-size:12.5px;font-weight:600;color:${item.danger === "high" ? "#F5A3AA" : "var(--text)"}">${esc(item.label)}</div>
            <div style="font-size:11px;color:var(--dim)">${esc(item.desc)}</div>
          </div>
        </label>
      `;
    }).join("");

    const wantHtml = [...(rg.waystone_want || []), ...(rg.vendor_gear || [])].map(item => {
      const isGear = (rg.vendor_gear || []).some(g => g.id === item.id);
      const listKey = isGear ? "gear_ids" : "want_ids";
      const checked = (p[listKey] || []).includes(item.id);
      return `
        <label class="wk-regex-item ${checked ? "checked-want" : ""}">
          <input type="checkbox" ${checked ? "checked" : ""} onchange="PoE2Workshop.togglePatchList('${listKey}','${item.id}',this.checked)">
          <div>
            <div style="font-size:12.5px;font-weight:600;color:${checked ? "#A5F5C7" : "var(--text)"}">${esc(item.label)}</div>
            <div style="font-size:11px;color:var(--dim)">${esc(item.desc)}</div>
          </div>
        </label>
      `;
    }).join("");

    const iniPresetHtml = Object.entries(iniP).map(([pid, pr]) => `
      <button class="wk-preset-card ${p.ini_preset === pid ? "active" : ""}" onclick="PoE2Workshop.setIniPreset('${pid}')">
        <div class="wk-preset-name">${esc(pr.name)}</div>
        <div class="wk-preset-desc">${esc(pr.desc)}</div>
      </button>
    `).join("");

    host.innerHTML = `
      <div class="wk-split">
        <div>
          <!-- Card 1: 零风险 · 双语异界石避坑 & 仓库淘金正则 -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">1. 异界石避坑 & 仓库/商人淘金正则生成器 <span class="wk-tag wk-tag-safe">100% 零风险</span></div>
              <div class="wk-seg">
                <button class="${p.regex_lang === "cn_zh" ? "active" : ""}" onclick="PoE2Workshop.setPatchField('regex_lang','cn_zh')">国服简体正则</button>
                <button class="${p.regex_lang === "global_en" ? "active" : ""}" onclick="PoE2Workshop.setPatchField('regex_lang','global_en')">国际服英文正则</button>
              </div>
            </div>
            <div style="display:flex;gap:8px;align-items:stretch;margin-bottom:6px">
              <div class="wk-regex-box" id="wk-regex-out" style="flex:1">勾选下方词缀自动生成…</div>
              <button class="btn btn-primary" style="padding:0 16px" onclick="PoE2Workshop.copyRegex()">📋 一键复制</button>
            </div>
            <div style="display:flex;justify-content:space-between;font-size:11.5px;color:var(--muted);margin-bottom:4px">
              <span>直接粘贴到 PoE2 仓库 / 背包 / 商人搜索框即生效（高亮符合条件、自动灰显避坑词缀）</span>
              <span class="mono-num" id="wk-regex-len">0 / 250 字符</span>
            </div>
            <div class="wk-regex-meter"><div class="wk-regex-fill" id="wk-regex-fill" style="width:0%"></div></div>

            <div style="font-size:12px;color:#F5A3AA;font-weight:600;margin:12px 0 6px">☠️ 避坑高危异界石词缀（自动取反排除 "!..."）</div>
            <div class="wk-regex-grid">${avoidHtml}</div>

            <div style="font-size:12px;color:#65CA8A;font-weight:600;margin:12px 0 6px">💰 想要的高收益引路石 / 商人淘金装备词缀</div>
            <div class="wk-regex-grid">${wantHtml}</div>
          </div>

          <!-- Card 2: 零风险 · poe2_production_Config.ini 稳帧优化 -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">2. poe2_production_Config.ini 帧率/音效/网络稳帧器 <span class="wk-tag wk-tag-safe">100% 零风险 · 自动备份还原</span></div>
            </div>
            <div class="wk-theme-grid" style="margin-bottom:12px">${iniPresetHtml}</div>
            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>图形渲染后端</span></label>
                <select class="wk-select" onchange="PoE2Workshop.setIniVal('renderer_type',this.value)">
                  ${["DirectX12", "Vulkan", "DirectX11"].map(v => `<option value="${v}" ${curIniVals.renderer_type === v ? "selected" : ""}>${v}</option>`).join("")}
                </select>
              </div>
              <div class="wk-field">
                <label><span>动态分辨率目标帧率</span></label>
                <input class="wk-input" type="number" min="30" max="144" value="${esc(curIniVals.dynamic_resolution_fps || "60")}" onchange="PoE2Workshop.setIniVal('dynamic_resolution_fps',this.value)">
              </div>
              <div class="wk-field">
                <label><span>前台帧率上限</span></label>
                <input class="wk-input" type="number" min="30" max="360" value="${esc(curIniVals.frame_cap || "144")}" onchange="PoE2Workshop.setIniVal('frame_cap',this.value)">
              </div>
              <div class="wk-field">
                <label><span>音频通道（低通道可显著减团战卡顿）</span></label>
                <select class="wk-select" onchange="PoE2Workshop.setIniVal('channel_count',this.value)">
                  <option value="low" ${curIniVals.channel_count === "low" ? "selected" : ""}>低 (Low · 最稳帧)</option>
                  <option value="medium" ${curIniVals.channel_count === "medium" ? "selected" : ""}>中 (Medium)</option>
                  <option value="high" ${curIniVals.channel_count === "high" ? "selected" : ""}>高 (High)</option>
                </select>
              </div>
              <div class="wk-field">
                <label><span>网络模式</span></label>
                <select class="wk-select" onchange="PoE2Workshop.setIniVal('networking_type',this.value)">
                  <option value="lockstep" ${curIniVals.networking_type === "lockstep" ? "selected" : ""}>锁定模式 (Lockstep · 低延迟精准)</option>
                  <option value="predictive" ${curIniVals.networking_type === "predictive" ? "selected" : ""}>预测模式 (Predictive · 跨海不卡顿)</option>
                  <option value="auto" ${curIniVals.networking_type === "auto" ? "selected" : ""}>自动 (Auto)</option>
                </select>
              </div>
              <div class="wk-field">
                <label><span>环境音音量 (0 = 静音省 CPU)</span></label>
                <input class="wk-input" type="number" min="0" max="100" value="${esc(curIniVals.ambient_sound_volume2 ?? "0")}" onchange="PoE2Workshop.setIniVal('ambient_sound_volume2',this.value)">
              </div>
            </div>
            <div class="wk-toggle-row">
              <label class="wk-check"><input type="checkbox" ${curIniVals.dynamic_culling === "true" ? "checked" : ""} onchange="PoE2Workshop.setIniVal('dynamic_culling',this.checked?'true':'false')"><span>开启动态粒子剔除（裂隙/迷雾大招防掉帧）</span></label>
              <label class="wk-check"><input type="checkbox" ${curIniVals.screen_shake_v2 === "false" ? "checked" : ""} onchange="PoE2Workshop.setIniVal('screen_shake_v2',this.checked?'false':'true')"><span>关闭暴击屏震</span></label>
              <label class="wk-check"><input type="checkbox" ${String(curIniVals.vsync || "").toLowerCase() === "off" || curIniVals.vsync === "false" ? "checked" : ""} onchange="PoE2Workshop.setIniVal('vsync',this.checked?'Off':'Adaptive')"><span>关闭垂直同步 (减输入延迟)</span></label>
            </div>
            <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap">
              <button class="btn btn-primary" onclick="PoE2Workshop.exportIni('zip')">📦 导出安全合并 ZIP（含自动备份与一键还原 .bat）</button>
              <button class="btn btn-gold-outline" onclick="PoE2Workshop.exportIni('ini')">⬇ 仅下载 .ini 片段</button>
            </div>
          </div>

          <!-- Card 3: 客户端视觉文本补丁定制（配合开源 VPatchGGPK3） -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">3. 致命词缀染红 & 实时市价标注文本补丁包 <span class="wk-tag wk-tag-warn">配合开源 VPatchGGPK3</span></div>
              <div class="wk-seg">
                <button class="${p.realm === "global" ? "active" : ""}" onclick="PoE2Workshop.setPatchField('realm','global')">国际服</button>
                <button class="${p.realm === "cn" ? "active" : ""}" onclick="PoE2Workshop.setPatchField('realm','cn')">国服</button>
              </div>
            </div>
            <div class="wk-toggle-row" style="margin-bottom:10px">
              <label class="wk-check"><input type="checkbox" ${p.enable_danger_red ? "checked" : ""} onchange="PoE2Workshop.setPatchField('enable_danger_red',this.checked)"><span>自动将上面勾选的避坑异界词缀染红并加警告前缀</span></label>
              <label class="wk-check"><input type="checkbox" ${p.enable_price_tags ? "checked" : ""} onchange="PoE2Workshop.setPatchField('enable_price_tags',this.checked)"><span>给通货/预兆/灵魂核心/符文附带本站 poe.ninja 实时市价后缀</span></label>
            </div>
            <div class="wk-form-row">
              <div class="wk-field"><label><span>致命词缀前缀文本</span></label><input class="wk-input" value="${esc(p.danger_prefix)}" onchange="PoE2Workshop.setPatchField('danger_prefix',this.value,false)"></div>
              <div class="wk-field"><label><span>最低市价标注阈值 (Exalted)</span></label><input class="wk-input" type="number" min="1" max="500" value="${p.min_price_ex}" onchange="PoE2Workshop.setPatchField('min_price_ex',Number(this.value),false)"></div>
              <div class="wk-field">
                <label><span>市价单位</span></label>
                <select class="wk-select" onchange="PoE2Workshop.setPatchField('price_unit',this.value,false)">
                  <option value="exalted" ${p.price_unit === "exalted" ? "selected" : ""}>自动（≥1D 显示 D，其余显示 E）</option>
                  <option value="divine" ${p.price_unit === "divine" ? "selected" : ""}>统一按神圣石 (D) 折算</option>
                </select>
              </div>
              <div class="wk-field">
                <label><span>高亮色值（致命词缀 / 市价后缀）</span></label>
                <div style="display:flex;gap:8px;align-items:center;padding-top:4px">
                  <input type="color" class="wk-color-pick" value="${esc(p.danger_color)}" onchange="PoE2Workshop.setPatchField('danger_color',this.value,false)">
                  <input type="color" class="wk-color-pick" value="${esc(p.price_color)}" onchange="PoE2Workshop.setPatchField('price_color',this.value,false)">
                </div>
              </div>
            </div>
          </div>

          ${renderGuideCard("patch")}
        </div>

        <!-- Right Sticky Preview & Combined Export -->
        <div class="wk-sticky-col">
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">补丁视觉效果与实时市价标注预览</div>
              <span class="mono-num" style="font-size:11.5px;color:var(--muted)" id="wk-bundle-stats">—</span>
            </div>
            <div id="wk-bundle-preview" style="display:flex;flex-direction:column;gap:7px;margin-bottom:12px"></div>
            <button class="btn btn-primary" style="width:100%;padding:10px 14px" onclick="PoE2Workshop.exportPatchBundle()">
              📦 一键打包导出全套功能补丁 ZIP（含 INI + 正则 + 染红 + 市价标注）
            </button>
            <div class="wk-notice" style="margin-top:10px">
              <strong>合规红线声明：</strong>INI 性能优化脚本与搜索框正则均为 <strong>100% 游戏官方原生支持，绝对零封号风险</strong>；文本染红与市价后缀包需配合开源 <code>VPatchGGPK3 / LibGGPK3</code> 使用（大更后需重打）。本站严禁且绝不提供任何改内存、去迷雾开图、拉远视距或自动喝药违规脚本。
            </div>
          </div>

          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">poe2_production_Config.ini 实时预览</div>
              <button class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2Workshop.copyIniText()">复制 INI</button>
            </div>
            <pre class="wk-code" id="wk-ini-code">加载中…</pre>
          </div>
        </div>
      </div>
    `;
    if (LAST_REGEX_RES) paintRegex(LAST_REGEX_RES);
    if (LAST_INI_RES) paintIni(LAST_INI_RES);
    if (LAST_BUNDLE_RES) paintBundle(LAST_BUNDLE_RES);
  }

  function setPatchField(key, val, rerender = true) {
    STATE.patch[key] = val;
    saveState();
    if (rerender) renderPatchStudio();
    refreshPatchPreviews();
  }

  function togglePatchList(listKey, id, checked) {
    const arr = new Set(STATE.patch[listKey] || []);
    if (checked) arr.add(id); else arr.delete(id);
    STATE.patch[listKey] = Array.from(arr);
    saveState();
    renderPatchStudio();
    refreshPatchPreviews();
  }

  function setIniPreset(pid) {
    STATE.patch.ini_preset = pid;
    STATE.patch.ini_values = {};
    saveState();
    renderPatchStudio();
    refreshPatchPreviews();
  }

  function setIniVal(k, v) {
    if (!STATE.patch.ini_values) STATE.patch.ini_values = {};
    STATE.patch.ini_values[k] = v;
    saveState();
    refreshIniOnly();
  }

  async function refreshIniOnly() {
    try {
      LAST_INI_RES = await fetch("/api/workshop/patch/ini/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ preset: STATE.patch.ini_preset, realm: STATE.patch.realm, values: STATE.patch.ini_values }),
      }).then(r => r.json());
      paintIni(LAST_INI_RES);
    } catch {}
  }

  async function refreshPatchPreviews() {
    const p = STATE.patch;
    try {
      const [rg, ini, bnd] = await Promise.all([
        fetch("/api/workshop/patch/regex", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            server_lang: p.regex_lang,
            avoid_ids: p.avoid_ids,
            want_ids: p.want_ids,
            gear_ids: p.gear_ids,
            custom_avoid: p.custom_avoid,
            custom_want: p.custom_want,
          }),
        }).then(r => r.json()),
        fetch("/api/workshop/patch/ini/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ preset: p.ini_preset, realm: p.realm, values: p.ini_values }),
        }).then(r => r.json()),
        fetch("/api/workshop/patch/bundle/preview", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            realm: p.realm,
            enable_danger_red: p.enable_danger_red,
            enable_price_tags: p.enable_price_tags,
            price_unit: p.price_unit,
            min_price_ex: p.min_price_ex,
            danger_prefix: p.danger_prefix,
            danger_color: p.danger_color,
            price_color: p.price_color,
            font_choice: p.font_choice,
            avoid_ids: p.avoid_ids,
          }),
        }).then(r => r.json()),
      ]);
      LAST_REGEX_RES = rg;
      LAST_INI_RES = ini;
      LAST_BUNDLE_RES = bnd;
      paintRegex(rg);
      paintIni(ini);
      paintBundle(bnd);
    } catch {}
  }

  function paintRegex(res) {
    const out = document.getElementById("wk-regex-out");
    const len = document.getElementById("wk-regex-len");
    const fill = document.getElementById("wk-regex-fill");
    if (out) out.textContent = res.regex || "（尚未勾选任何词缀）";
    if (len) {
      len.textContent = `${res.length || 0} / 250 字符` + (res.within_limit ? "" : "（已超 PoE2 搜索框上限，请减少勾选！）");
      len.style.color = res.within_limit ? "var(--ok)" : "var(--danger)";
    }
    if (fill) {
      fill.style.width = Math.min(100, Math.round(((res.length || 0) / 250) * 100)) + "%";
      fill.classList.toggle("over", !res.within_limit);
    }
  }

  function paintIni(res) {
    const code = document.getElementById("wk-ini-code");
    if (code) code.textContent = res.ini_text || "";
  }

  function paintBundle(res) {
    const stats = document.getElementById("wk-bundle-stats");
    const box = document.getElementById("wk-bundle-preview");
    if (stats) stats.textContent = `致命染红 ${res.danger_count || 0} 条 · 市价标注 ${res.price_tag_count || 0} 项`;
    if (!box) return;
    const dangerHtml = (res.danger_rules || []).slice(0, 4).map(d =>
      `<div style="padding:6px 10px;border-radius:6px;background:rgba(20,10,14,0.85);border:1px solid rgba(214,69,80,0.45);font-size:12.5px;color:${esc(res.danger_color)}">
        ${esc(STATE.patch.danger_prefix)}${esc(d.label)} <span style="color:var(--dim);font-size:11px;float:right">异界石词缀染红</span>
      </div>`
    ).join("");
    const priceHtml = (res.price_tags || []).slice(0, 6).map(pt =>
      `<div style="padding:6px 10px;border-radius:6px;background:rgba(14,12,18,0.85);border:1px solid var(--border-subtle);font-size:12.5px;display:flex;justify-content:space-between">
        <span style="color:var(--text)">${esc(STATE.patch.realm === "cn" ? pt.name_cn : pt.name_en)}</span>
        <span class="mono-num" style="color:${esc(res.price_color)};font-weight:700">[≈${esc(pt.price_label)}]</span>
      </div>`
    ).join("");
    box.innerHTML = (dangerHtml + priceHtml) || `<div style="font-size:12px;color:var(--dim)">未开启任何文本补丁项</div>`;
  }

  function copyRegex() { copyText(LAST_REGEX_RES?.regex || "", "异界石正则"); }
  function copyIniText() { copyText(LAST_INI_RES?.ini_text || "", "INI 配置"); }

  function exportIni(format) {
    downloadPost("/api/workshop/patch/ini/export", {
      preset: STATE.patch.ini_preset,
      realm: STATE.patch.realm,
      values: STATE.patch.ini_values,
      format,
    }, format === "zip" ? "PoE2Lab_性能优化配置.zip" : "poe2_config.ini");
  }

  function exportPatchBundle() {
    const p = STATE.patch;
    downloadPost("/api/workshop/patch/bundle/export", {
      realm: p.realm,
      enable_danger_red: p.enable_danger_red,
      enable_price_tags: p.enable_price_tags,
      price_unit: p.price_unit,
      min_price_ex: p.min_price_ex,
      danger_prefix: p.danger_prefix,
      danger_color: p.danger_color,
      price_color: p.price_color,
      font_choice: p.font_choice,
      avoid_ids: p.avoid_ids,
      include_ini: true,
      ini_preset: p.ini_preset,
      ini_values: p.ini_values,
      regex_cfg: {
        server_lang: p.regex_lang,
        avoid_ids: p.avoid_ids,
        want_ids: p.want_ids,
        gear_ids: p.gear_ids,
        custom_avoid: p.custom_avoid,
        custom_want: p.custom_want,
      },
    }, "PoE2Lab_功能补丁定制包.zip");
  }

  /* ========================== 4. 使用/安装报错 AI 诊断 ========================== */
  function openDiagnoseFor(cat) {
    DIAG_STATE.category = cat || "auto";
    switchTab("diagnose");
    renderDiagnoseStudio();
  }

  function renderDiagnoseStudio() {
    const host = document.getElementById("wkpane-diagnose");
    if (!host) return;
    const samplesHtml = DIAG_SAMPLES.map((s, idx) =>
      `<button class="wk-chip" onclick="PoE2Workshop.loadDiagSample(${idx})">${esc(s.label)}</button>`
    ).join("");

    host.innerHTML = `
      <div class="wk-split">
        <div>
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">🩺 使用 / 安装报错智能诊断与 AI 深度解读</div>
              <span class="wk-tag wk-tag-safe">本地语法校验 & 14 类报错速诊完全免费</span>
            </div>
            <div class="wk-subdesc">遇到过滤器加载红字报错、油猴脚本没汉化、PoeChinese3 缺 DLL、双击 .bat 闪退、DX12 黑屏或正则搜不出？把报错信息或现象贴在下方，立刻给你定位根因、自动修复并支持调用 AI 手把手解答。</div>

            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>故障所属模块</span></label>
                <div class="wk-seg">
                  ${[["auto", "自动识别"], ["filter", "掉落过滤"], ["i18n", "国际服汉化"], ["patch", "补丁 / INI / 正则"]].map(([k, lb]) =>
                    `<button class="${DIAG_STATE.category === k ? "active" : ""}" onclick="PoE2Workshop.setDiagField('category','${k}',true)">${lb}</button>`
                  ).join("")}
                </div>
              </div>
            </div>

            <div style="font-size:11.5px;color:var(--muted);margin:6px 0 4px">高频报错快捷示例（点一下立刻体验诊断）：</div>
            <div class="wk-chip-list" style="margin-bottom:12px">${samplesHtml}</div>

            <div class="wk-field" style="margin-bottom:10px">
              <label><span>报错原文或你遇到的问题描述（支持粘贴游戏红字 / 弹窗提示 / 白话描述）</span></label>
              <textarea id="wk-diag-err" class="wk-textarea" rows="5" placeholder="例如：Line 48: Invalid Class name &quot;Tablets&quot;，或：安装了油猴脚本但打开 trade2 还是全英文…" oninput="PoE2Workshop.setDiagField('error_text',this.value,false)">${esc(DIAG_STATE.error_text)}</textarea>
            </div>

            <div class="wk-field" style="margin-bottom:12px">
              <label>
                <span>可选：粘贴或上传报错的 .filter 源码（自动逐行体检 + 一键修复 PoE2 1.0 类名/BOM/字号错误）</span>
                <span style="display:inline-flex;gap:6px">
                  <label class="btn" style="padding:2px 8px;font-size:11px;cursor:pointer">
                    📂 上传 .filter
                    <input type="file" accept=".filter,.txt" style="display:none" onchange="PoE2Workshop.loadDiagFilterFile(this)">
                  </label>
                  <button class="btn" style="padding:2px 8px;font-size:11px" onclick="PoE2Workshop.loadCurrentWorkshopFilterToDiag()">⚡ 体检当前工坊过滤</button>
                </span>
              </label>
              <textarea id="wk-diag-flt" class="wk-textarea" rows="5" style="font-family:var(--font-mono);font-size:11.5px" placeholder="（可选）贴入出问题的 .filter 片段或整份文件…" oninput="PoE2Workshop.setDiagField('filter_text',this.value,false)">${esc(DIAG_STATE.filter_text)}</textarea>
            </div>

            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <button class="btn btn-primary" style="flex:1;padding:10px 14px" ${DIAG_BUSY ? "disabled" : ""} onclick="PoE2Workshop.runDiagnose(true)">
                ${DIAG_BUSY ? "⏳ 正在分析报错并连线 AI 解读…" : "🩺 本地秒诊 + AI 深度解读修复"}
              </button>
              <button class="btn btn-gold-outline" style="padding:10px 14px" ${DIAG_BUSY ? "disabled" : ""} onclick="PoE2Workshop.runDiagnose(false)">
                ⚡ 仅免费本地秒诊（不耗额度）
              </button>
            </div>
          </div>
        </div>

        <div class="wk-sticky-col">
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">诊断结果与修复方案</div>
              <button class="btn" style="padding:3px 9px;font-size:11.5px" onclick="PoE2Workshop.sendDiagToChat()">💬 发送到智能构筑师追问</button>
            </div>
            <div id="wk-diag-result">
              <div style="color:var(--muted);font-size:12.5px;line-height:1.65;padding:10px 2px">
                在左侧粘贴报错文本（或点击上方任意一个高频报错示例），然后点「本地秒诊 + AI 深度解读修复」即可：<br/>
                • <strong>秒级本地排查</strong>：0 延迟匹配 14 类高频 PoE2 故障，并逐行校验 <code>.filter</code> 1.0 合法类名/编码/关键字；<br/>
                • <strong>一键自动修复</strong>：检测到 BOM、旧版类名（如 <code>Tablets</code>/<code>Currency</code>/<code>MapTier</code>）时直接生成洁净修复版下载；<br/>
                • <strong>AI 深度解读</strong>：登录后自动调用本站 AI 结合你的具体上下文给出分步解决指南。
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
    if (LAST_DIAG_RES) paintDiagnoseResult(LAST_DIAG_RES);
  }

  function setDiagField(k, v, rerender = false) {
    DIAG_STATE[k] = v;
    if (rerender) renderDiagnoseStudio();
  }

  function loadDiagSample(idx) {
    const s = DIAG_SAMPLES[idx];
    if (!s) return;
    DIAG_STATE = { category: s.cat, error_text: s.err, filter_text: s.flt };
    renderDiagnoseStudio();
    runDiagnose(false);
  }

  async function loadDiagFilterFile(input) {
    const f = input.files && input.files[0];
    if (!f) return;
    DIAG_STATE.filter_text = await f.text();
    input.value = "";
    renderDiagnoseStudio();
    toast(`已载入 ${f.name}，点击诊断开始逐行校验`);
  }

  function loadCurrentWorkshopFilterToDiag() {
    if (!LAST_FILTER_RES?.filter_text) {
      toast("请先切回「掉落过滤工坊」生成预览后再一键体检");
      return;
    }
    DIAG_STATE.category = "filter";
    DIAG_STATE.filter_text = LAST_FILTER_RES.filter_text;
    DIAG_STATE.error_text = "请帮我校验当前工坊生成的 PoE2 1.0 过滤器语法是否 100% 合法";
    renderDiagnoseStudio();
    runDiagnose(false);
  }

  async function runDiagnose(useAi) {
    const err = (document.getElementById("wk-diag-err")?.value ?? DIAG_STATE.error_text ?? "").trim();
    const flt = (document.getElementById("wk-diag-flt")?.value ?? DIAG_STATE.filter_text ?? "").trim();
    DIAG_STATE.error_text = err;
    DIAG_STATE.filter_text = flt;
    if (!err && !flt) { toast("请先粘贴报错原文或 .filter 代码"); return; }

    DIAG_BUSY = true;
    renderDiagnoseStudio();
    const resBox = document.getElementById("wk-diag-result");
    if (resBox) resBox.innerHTML = `<div style="padding:18px;text-align:center;color:var(--gold-strong)">${useAi ? "正在运行本地规则体检并调用 AI 深度解读…" : "正在运行本地规则与 1.0 过滤器逐行校验…"}</div>`;

    try {
      const res = await fetch("/api/workshop/diagnose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category: DIAG_STATE.category,
          error_text: err,
          filter_text: flt,
          use_ai: !!useAi,
        }),
      }).then(r => r.json());
      LAST_DIAG_RES = res;
      if (res.billing && res.billing.quota && typeof applyQuotaUpdate === "function") {
        applyQuotaUpdate(res.billing.quota);
      } else if (res.billing && typeof refreshAccountStatus === "function") {
        try { refreshAccountStatus(); } catch {}
      }
    } catch (e) {
      LAST_DIAG_RES = { ok: false, error: "诊断请求失败：" + (e.message || e) };
    } finally {
      DIAG_BUSY = false;
      renderDiagnoseStudio();
    }
  }

  function renderSimpleMd(md) {
    if (typeof renderMarkdown === "function") {
      try { return renderMarkdown(md); } catch {}
    }
    return esc(md)
      .replace(/```([\s\S]*?)```/g, "<pre><code>$1</code></pre>")
      .replace(/`([^`]+)`/g, "<code>$1</code>")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/^###\s+(.+)$/gm, "<h4>$1</h4>")
      .replace(/^##\s+(.+)$/gm, "<h3>$1</h3>")
      .replace(/\n/g, "<br/>");
  }

  function paintDiagnoseResult(res) {
    const box = document.getElementById("wk-diag-result");
    if (!box) return;
    if (!res.ok) {
      box.innerHTML = `<div style="color:var(--danger);padding:10px">${esc(res.error || "诊断失败")}</div>`;
      return;
    }
    const loc = res.local || {};
    const parts = [];

    // 1) Filter syntax audit
    if (loc.filter_audit) {
      const fa = loc.filter_audit;
      if (fa.valid && fa.warning_count === 0) {
        parts.push(`<div class="wk-notice wk-notice-safe" style="margin-bottom:10px"><strong>✅ 过滤器 1.0 语法逐行校验通过！</strong> 共扫描 ${fa.line_count} 行，0 个错误、0 个警告，全部 Class 与关键字均符合 PoE2 1.0 官方标准。</div>`);
      } else {
        const issueList = (fa.issues || []).map(it => `
          <div class="wk-issue-row ${it.severity === "warn" ? "warn" : ""}">
            <div><strong>[第 ${it.line} 行 · ${it.severity === "error" ? "错误" : "警告"}]</strong> ${escCode(it.message)}</div>
            <div style="color:var(--gold-strong);margin-top:2px">修复建议：${escCode(it.fix)}</div>
          </div>
        `).join("");
        const fixBtns = fa.fixed_text
          ? `<div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap">
               <button class="btn btn-primary" style="padding:6px 12px;font-size:12px" onclick="PoE2Workshop.downloadFixedFilter()">🔧 一键下载自动修复版 .filter（已修 ${fa.auto_fixed_count} 处）</button>
               <button class="btn" style="padding:6px 10px;font-size:12px" onclick="PoE2Workshop.copyFixedFilter()">📋 复制修复版代码</button>
             </div>`
          : "";
        parts.push(`
          <div class="wk-diag-rule">
            <h4>🔍 过滤器逐行语法体检（错误 ${fa.error_count} · 警告 ${fa.warning_count}）</h4>
            ${issueList}
            ${fixBtns}
          </div>
        `);
      }
    }

    if (loc.line_snippet) {
      parts.push(`<div class="wk-diag-rule"><h4>📍 报错行附近源码定位</h4><pre class="wk-code">${esc(loc.line_snippet)}</pre></div>`);
    }

    // 2) Matched deterministic rules
    if ((loc.matched_rules || []).length) {
      loc.matched_rules.forEach(r => {
        parts.push(`
          <div class="wk-diag-rule">
            <h4>⚡ 秒诊命中：${esc(r.title)}</h4>
            <div style="font-size:12.5px;color:var(--muted);margin-bottom:6px"><strong style="color:var(--text)">根因：</strong>${escCode(r.root_cause)}</div>
            <ol>${(r.steps || []).map(s => `<li>${escCode(s)}</li>`).join("")}</ol>
            <div style="font-size:12px;color:#65CA8A;margin-top:6px">✅ 验证方法：${escCode(r.verify_tip)}</div>
          </div>
        `);
      });
    } else if (!loc.filter_audit && res.ai_status !== "ok") {
      parts.push(`<div class="wk-notice" style="margin-bottom:10px">本地高频故障库未直接命中该冷门报错，建议点击「本地秒诊 + AI 深度解读修复」或发送到「智能构筑师」由 AI 深入分析。</div>`);
    }

    // 3) AI Deep Interpretation
    if (res.ai_status === "ok" && res.ai_reply) {
      const isBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
      const q = res.billing?.quota;
      const billText = isBeta
        ? `${res.billing?.model_name || "MidCode"} · 公测免费` + (q ? `（今日剩 ${q.remaining_today}/${q.daily_limit} 次）` : "")
        : `${res.billing?.model_name || "MidCode"} · ¥${res.billing?.cost_cny ?? 0}`;
      const bill = res.billing ? `<span class="wk-tag wk-tag-cyan">${esc(billText)}</span>` : "";
      parts.push(`
        <div class="wk-diag-rule" id="wk-diag-ai-card" style="border-color:var(--gold)">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;flex-wrap:wrap;gap:6px">
            <h4 style="margin:0">🤖 AI 深度报错解读与排障方案</h4>
            ${bill}
          </div>
          <div class="wk-ai-md md">${renderSimpleMd(res.ai_reply)}</div>
          <div id="wk-diag-fb-mount" style="margin-top:10px"></div>
        </div>
      `);
    } else if (res.ai_status === "login_required" || (res.ai_status === "quota_exceeded" && typeof CURRENT_USER !== "undefined" && !CURRENT_USER)) {
      parts.push(`
        <div class="wk-notice" style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
          <span>${esc(res.ai_note)}</span>
          <button class="btn btn-primary" style="padding:5px 12px;font-size:12px" onclick="if(typeof openAuthModal==='function')openAuthModal('register')">免费注册（每日 20 次）</button>
        </div>
      `);
    } else if (res.ai_note) {
      parts.push(`<div class="wk-notice">${esc(res.ai_note)}</div>`);
    }

    box.innerHTML = parts.join("");
    const fbMountEl = document.getElementById("wk-diag-fb-mount");
    if (fbMountEl && res.ai_status === "ok" && res.ai_reply && typeof window.buildAiFeedbackWidget === "function") {
      const fb = window.buildAiFeedbackWidget({
        scene: "diagnose",
        question: DIAG_STATE.error_text || DIAG_STATE.filter_text.slice(0, 600),
        answer: res.ai_reply,
        toolTrace: [],
        modelSlug: typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "",
      });
      fbMountEl.appendChild(fb.bar);
      fbMountEl.appendChild(fb.drawer);
    }
  }

  function downloadFixedFilter() {
    const txt = LAST_DIAG_RES?.local?.filter_audit?.fixed_text;
    if (!txt) { toast("当前没有可下载的自动修复版"); return; }
    const blob = new Blob([txt], { type: "text/plain;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "PoE2Lab_AutoFixed.filter";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    toast("已下载无 BOM 自动修复版：PoE2Lab_AutoFixed.filter");
  }

  function copyFixedFilter() {
    copyText(LAST_DIAG_RES?.local?.filter_audit?.fixed_text || "", "修复版过滤代码");
  }

  function sendDiagToChat() {
    const prompt = LAST_DIAG_RES?.chat_handoff_prompt ||
      `我在使用 PoE2 Lab 实用工坊时遇到报错，请帮我排查解决：\n${DIAG_STATE.error_text || "(请补充你的报错信息)"}`;
    if (typeof switchWorkspace === "function") switchWorkspace("chat");
    const inp = document.getElementById("chat-input");
    if (inp) {
      inp.value = prompt.slice(0, 2800);
      inp.focus();
      toast("已带入报错上下文到「智能构筑师」，按回车即可发送追问");
    }
  }

  /* ========================================================================
     TAB 5: Client.txt 异界刷图复盘仪（100% 浏览器纯本地解析，零上传 · PoE2MT 思路）
     ======================================================================== */
  let MAP_LOG_STATE = {
    fileName: "",
    windowDays: 1, // 1=今天, 3=近3天, 7=近7天, 0=全部
    events: [],
    runs: [],
    hideoutSec: 0,
    totalDeaths: 0,
    levelUps: [],
    tradeWhispers: 0,
  };

  const TOWN_HIDE_RE = /(hideout|refuge|encampment|caravan|kingsmarch|ziggurat refuge|clearfell encampment|ardura caravan|town|characterselect|藏身处|藏身處|避难所|避難所|营地|營地|商队|商隊|主城|港湾|狮眼|高塔避难所|清风营地|阿杜拉商队|金司马区)/i;
  const MAP_EN_TO_CN = {
    "limestone hideout": "石灰岩藏身处", "canal hideout": "运河藏身处", "shrine hideout": "神殿藏身处", "felled hideout": "伐木藏身处",
    "ziggurat refuge": "金字塔避难所", "ziggurat encampment": "金字塔营地", "clearfell encampment": "清风营地", "ardura caravan": "阿杜拉商队", "kingsmarch": "金司马区",
    "copper citadel": "青铜要塞（首领）", "iron citadel": "钢铁要塞（首领）", "stone citadel": "岩石要塞（首领）",
    "the burning monolith": "炽燃巨石（仲裁者）", "twisted domain": "扭曲领域（裂隙领主）", "crux of nothingness": "虚无核心（迷雾之王）",
    "simulacrum": "拟像裂隙", "lost towers": "失落高塔", "swamp tower": "沼泽高塔", "bluff": "峭壁高塔", "mesa": "平顶高塔", "alpine ridge": "高山脊高塔", "sinking spire": "沉没尖塔",
    "blooming field": "繁花原野", "savannah": "热带草原", "steppe": "大草原", "sandspit": "沙洲", "oasis": "绿洲",
    "crypt": "地穴", "augury": "占卜之地", "mire": "泥沼", "slick": "油泥之地", "willow": "柳林", "creek": "溪谷",
    "decay": "腐朽之地", "sump": "污沼", "sun temple": "太阳神殿", "forge": "熔炉", "channel": "水道", "seepage": "渗水坑",
    "ravine": "峡谷", "steaming springs": "蒸汽温泉", "rustbowl": "锈蚀盆地", "vaal factory": "瓦尔工厂", "vaal foundry": "瓦尔铸造厂",
    "vaal city": "瓦尔之城", "fortress": "要塞", "crimson shores": "猩红海岸", "sulphuric caverns": "硫磺洞窟", "hidden grotto": "隐秘石窟",
    "backwash": "回流湿地", "bloodwood": "血木林", "rupture": "裂口", "headland": "海角", "hive": "虫巢", "abomination": "憎恶之地",
    "canyon": "大峡谷", "dunes": "沙丘", "glacier": "冰川", "graveyard": "墓地", "grotto": "岩窟", "jungle valley": "丛林山谷",
    "mausoleum": "陵墓", "necropolis": "冥城", "orchard": "果园", "plateau": "高原", "quarry": "采石场", "reef": "暗礁",
    "sanctuary": "圣殿", "sewers": "下水道", "shore": "海岸", "shrine": "神祠", "strand": "海滨", "summit": "山巅",
    "temple": "神庙", "thicket": "荆棘丛", "tomb": "古墓", "tower": "高塔", "tundra": "冻土", "wasteland": "荒原", "wetlands": "湿地荒原", "woodland": "林地",
  };
  function translateZoneCn(raw) {
    const s = String(raw || "").trim();
    if (!s || /[\u4e00-\u9fff]/.test(s)) return s;
    const cleaned = s.replace(/^(?:Map|Endgame|Tower|Atlas|G\d+_\d+_?)/, "").replace(/_+/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").trim();
    const low = cleaned.toLowerCase();
    if (MAP_EN_TO_CN[s.toLowerCase()]) return MAP_EN_TO_CN[s.toLowerCase()];
    if (MAP_EN_TO_CN[low]) return MAP_EN_TO_CN[low];
    const noThe = low.replace(/^the\s+/, "");
    if (MAP_EN_TO_CN[noThe]) return MAP_EN_TO_CN[noThe];
    if (low.includes("hideout")) return "藏身处";
    if (low.includes("citadel")) return `异界要塞 (${cleaned})`;
    if (low.includes("tower")) return `异界高塔 (${cleaned})`;
    for (const [k, v] of Object.entries(MAP_EN_TO_CN)) {
      if (k.length >= 5 && low.includes(k)) return v;
    }
    return cleaned || s;
  }
  const LOG_LINE_RE = /^\ufeff?(\d{4}\/\d{2}\/\d{2}\s+\d{2}:\d{2}:\d{2})\s+\d+\s+[0-9a-fA-F]+\s+\[[^\]]+\]\s*(.+)$/;
  const ENTER_RE = /^(?:[:：]\s*)?(?:You have entered\s+|你已进入|你已進入|你进入了|你已經進入|你已经进入|已进入|已進入|进入区域|進入區域)\s*[:：]?\s*(.+?)[.。]?\s*$/i;
  const GEN_AREA_RE = /Generating\s+level\s+(\d+)\s+area\s+"([^"]+)"/i;
  const DEATH_RE = /(?:\bhas been slain|已被击杀|被击杀了|被殺死了|阵亡了|你死亡了)/i;
  const LEVEL_RE = /(?:is now level|已升至|已達到)\s*(\d+)/i;

  function parseClientLogText(text, fileName) {
    const lines = String(text || "").split(/\r?\n/);
    const hasChatEnter = lines.some(ln => {
      const m = LOG_LINE_RE.exec(ln.trim());
      return Boolean(m && ENTER_RE.test(m[2].trim()));
    });
    const events = [];
    let pendingLvl = 0;
    let pendingTs = 0;
    for (const rawLn of lines) {
      const m = LOG_LINE_RE.exec(rawLn.trim());
      if (!m) continue;
      const ts = new Date(m[1].replace(/\//g, "-")).getTime();
      if (!Number.isFinite(ts)) continue;
      const msg = m[2].trim();
      const gm = GEN_AREA_RE.exec(msg);
      if (gm) {
        pendingLvl = Number(gm[1] || 0);
        pendingTs = ts;
        if (!hasChatEnter) {
          const code = gm[2].trim();
          const isTown = TOWN_HIDE_RE.test(code);
          const cnName = isTown ? "藏身处 / 城镇" : translateZoneCn(code);
          const tier = pendingLvl >= 65 ? Math.min(16, pendingLvl - 64) : 0;
          const disp = (!isTown && tier > 0) ? `${cnName} (T${tier}·Lv.${pendingLvl})` : cnName;
          events.push({ ts, type: "enter", zone: disp, isTown, areaLevel: pendingLvl, tier });
        }
        continue;
      }
      const em = ENTER_RE.exec(msg);
      if (em) {
        const rawZone = em[1].trim().replace(/^[:：\s]+|[.。\s]+$/g, "");
        const isTown = TOWN_HIDE_RE.test(rawZone);
        const cnName = translateZoneCn(rawZone);
        const lvlUse = (!isTown && Math.abs(ts - pendingTs) <= 25000) ? pendingLvl : 0;
        const tier = lvlUse >= 65 ? Math.min(16, lvlUse - 64) : 0;
        const zone = (tier > 0 && !cnName.includes(`Lv.${lvlUse}`)) ? `${cnName} (T${tier}·Lv.${lvlUse})` : cnName;
        events.push({ ts, type: "enter", zone, isTown, areaLevel: lvlUse, tier });
      } else if (DEATH_RE.test(msg)) {
        events.push({ ts, type: "death", msg });
      } else if (LEVEL_RE.test(msg)) {
        const lm = LEVEL_RE.exec(msg);
        events.push({ ts, type: "level", level: Number(lm[1] || 0), msg });
      } else if (/^(?:[:：]\s*)?@(?:From|来自|來自)\s+/i.test(msg)) {
        events.push({ ts, type: "whisper", msg });
      }
    }
    MAP_LOG_STATE.fileName = fileName || "Client.txt";
    MAP_LOG_STATE.events = events;
    recomputeMapRuns();
    renderMapsStudio();
    return events.length;
  }

  function recomputeMapRuns() {
    const evs = MAP_LOG_STATE.events || [];
    if (!evs.length) {
      MAP_LOG_STATE.runs = [];
      MAP_LOG_STATE.hideoutSec = 0;
      MAP_LOG_STATE.totalDeaths = 0;
      MAP_LOG_STATE.levelUps = [];
      MAP_LOG_STATE.tradeWhispers = 0;
      return;
    }
    const maxTs = evs[evs.length - 1].ts;
    const days = Number(MAP_LOG_STATE.windowDays || 0);
    const cutoff = days > 0 ? (maxTs - days * 86400 * 1000) : 0;
    const filtered = cutoff ? evs.filter(e => e.ts >= cutoff) : evs;

    const runs = [];
    let curRun = null;
    let lastZoneTs = null;
    let lastIsTown = false;
    let hideoutSec = 0;
    let totalDeaths = 0;
    let whispers = 0;
    const levelUps = [];

    for (const e of filtered) {
      if (e.type === "enter") {
        if (lastZoneTs != null) {
          const dt = Math.max(0, Math.round((e.ts - lastZoneTs) / 1000));
          // 超过 35 分钟无切图视为 AFK/下线，不计入单图耗时
          if (dt <= 2100) {
            if (lastIsTown) hideoutSec += dt;
            else if (curRun) {
              curRun.durationSec += dt;
              curRun.endTs = e.ts;
            }
          }
        }
        if (!e.isTown) {
          // 若重新进同一张图且距离上次离开藏身处 <= 90 秒（回城卖垃圾/阵亡回图），合并为同一次刷图！
          const prev = runs[runs.length - 1];
          if (prev && prev.zone === e.zone && (e.ts - prev.endTs) <= 95 * 1000) {
            curRun = prev;
            curRun.portals += 1;
          } else {
            curRun = {
              zone: e.zone,
              startTs: e.ts,
              endTs: e.ts,
              durationSec: 0,
              deaths: 0,
              portals: 1,
              whispers: 0,
            };
            runs.push(curRun);
          }
        } else {
          curRun = null;
        }
        lastZoneTs = e.ts;
        lastIsTown = e.isTown;
      } else if (e.type === "death") {
        totalDeaths += 1;
        if (curRun) curRun.deaths += 1;
      } else if (e.type === "level") {
        levelUps.push({ ts: e.ts, level: e.level });
      } else if (e.type === "whisper") {
        whispers += 1;
        if (curRun) curRun.whispers += 1;
      }
    }

    MAP_LOG_STATE.runs = runs.filter(r => r.durationSec >= 10 || runs.length <= 8);
    MAP_LOG_STATE.hideoutSec = hideoutSec;
    MAP_LOG_STATE.totalDeaths = totalDeaths;
    MAP_LOG_STATE.levelUps = levelUps;
    MAP_LOG_STATE.tradeWhispers = whispers;
  }

  function parseClientLogFile(inputEl) {
    const file = inputEl?.files?.[0];
    if (!file) return;
    // 大文件自动只读尾部 8MB（覆盖最近几周完整刷图记录），零卡顿、不上传服务器
    const MAX_BYTES = 8 * 1024 * 1024;
    const blob = file.size > MAX_BYTES ? file.slice(file.size - MAX_BYTES) : file;
    const label = file.name + (file.size > MAX_BYTES ? "（已读取最新 8MB）" : "");
    const reader = new FileReader();
    reader.onload = () => {
      const cnt = parseClientLogText(String(reader.result || ""), label);
      if (cnt === 0) {
        const readerGb = new FileReader();
        readerGb.onload = () => {
          const cntGb = parseClientLogText(String(readerGb.result || ""), label);
          if (cntGb > 0) {
            toast(`已在本地完成 ${file.name} 解析（GBK 兼容模式，共识别 ${cntGb} 条事件）`);
          } else {
            toast(`已读取 ${file.name}，但未检测到切图/刷图记录，请确认选择的是游戏目录下的 logs\\Client.txt`);
          }
        };
        readerGb.readAsText(blob, "gb18030");
      } else {
        toast(`已在本地完成 ${file.name} 解析（共识别 ${cnt} 条事件，文件未上传服务器）`);
      }
    };
    reader.readAsText(blob, "utf-8");
  }

  function loadDemoClientLog() {
    const now = Date.now();
    const fmt = (ms) => {
      const d = new Date(ms);
      const p = n => String(n).padStart(2, "0");
      return `${d.getFullYear()}/${p(d.getMonth() + 1)}/${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
    };
    const zones = [
      ["沉没之城 · T15 裂隙", 142, 0],
      ["沙丘荒漠 · T15 祭坛", 118, 0],
      ["腐化峡谷 · T15 迷雾", 186, 1],
      ["古树林地 · T15 先行者", 129, 0],
      ["猩红神殿 · T15 裂隙", 154, 0],
      ["霜冻矿洞 · T15 惊悸", 111, 0],
      ["灰烬要塞 · T16 腐化首领", 205, 0],
      ["沙丘荒漠 · T15 裂隙", 124, 0],
    ];
    let t = now - 42 * 60 * 1000;
    const lines = [];
    zones.forEach(([z, dur, dead], i) => {
      lines.push(`${fmt(t)} 100001 abcd [INFO Client 1001] : 你已进入高塔避难所。`);
      t += (28 + (i % 3) * 14) * 1000;
      lines.push(`${fmt(t)} 100002 abcd [INFO Client 1001] : 你已进入${z}。`);
      if (dead) {
        t += Math.round(dur * 0.55) * 1000;
        lines.push(`${fmt(t)} 100003 abcd [INFO Client 1001] : 流放者已被击杀了。`);
        t += Math.round(dur * 0.45) * 1000;
      } else {
        if (i === 2 || i === 5) lines.push(`${fmt(t + 40000)} 100004 abcd [INFO Client 1001] : @来自 交易玩家: Hi, I would like to buy your Divine item`);
        t += dur * 1000;
      }
      if (i === 6) lines.push(`${fmt(t - 5000)} 100005 abcd [INFO Client 1001] : 流放者 已升至 95 级`);
    });
    lines.push(`${fmt(t)} 100009 abcd [INFO Client 1001] : 你已进入高塔避难所。`);
    MAP_LOG_STATE.windowDays = 1;
    parseClientLogText(lines.join("\n"), "1.0_模拟刷图演示_Client.txt");
    toast("已载入 1.0 异界 T15–T16 模拟刷图日志");
  }

  function setMapWindow(days) {
    MAP_LOG_STATE.windowDays = Number(days || 0);
    recomputeMapRuns();
    renderMapsStudio();
  }

  function exportMapsCsv() {
    const runs = MAP_LOG_STATE.runs || [];
    if (!runs.length) { toast("暂无可导出的刷图记录"); return; }
    const header = "序号,进入时间,地图名称,耗时(秒),回城次数,死亡次数,交易密语\n";
    const rows = runs.map((r, i) => {
      const dt = new Date(r.startTs).toLocaleString("zh-CN", { hour12: false });
      return `${i + 1},"${dt}","${r.zone.replace(/"/g, '""')}",${r.durationSec},${r.portals},${r.deaths},${r.whispers}`;
    }).join("\n");
    const blob = new Blob(["\uFEFF" + header + rows], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "PoE2Lab_刷图复盘记录.csv";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 500);
    toast("已导出 CSV 刷图复盘表");
  }

  function fmtDurSec(s) {
    const n = Math.max(0, Math.round(Number(s || 0)));
    const m = Math.floor(n / 60);
    const r = n % 60;
    return m > 0 ? `${m}分${String(r).padStart(2, "0")}秒` : `${r}秒`;
  }

  function renderMapsStudio() {
    const pane = document.getElementById("wkpane-maps");
    if (!pane) return;
    const runs = MAP_LOG_STATE.runs || [];
    const totalMapSec = runs.reduce((s, r) => s + r.durationSec, 0);
    const totalActiveSec = totalMapSec + (MAP_LOG_STATE.hideoutSec || 0);
    const avgSec = runs.length ? Math.round(totalMapSec / runs.length) : 0;
    const fastSec = runs.length ? Math.min(...runs.map(r => r.durationSec)) : 0;
    const mapsPerHour = totalActiveSec > 60 ? ((runs.length / totalActiveSec) * 3600).toFixed(1) : (runs.length ? "—" : "0");
    const hidePct = totalActiveSec > 0 ? Math.round((MAP_LOG_STATE.hideoutSec / totalActiveSec) * 100) : 0;

    const maxDur = Math.max(60, ...runs.map(r => r.durationSec));
    const barsHtml = runs.slice(-24).map((r, idx) => {
      const h = Math.max(10, Math.round((r.durationSec / maxDur) * 90));
      const bg = r.deaths > 0
        ? "linear-gradient(180deg,#F87171,#991B1B)"
        : (r.durationSec <= avgSec ? "linear-gradient(180deg,#5EEAD4,#0F766E)" : "linear-gradient(180deg,#F5C469,#A16207)");
      return `
        <div style="flex:1;min-width:16px;display:flex;flex-direction:column;align-items:center;gap:3px" title="#${idx + 1} ${esc(r.zone)} · ${fmtDurSec(r.durationSec)}${r.deaths ? ` · 死亡 ${r.deaths}次` : ""}">
          <div class="mono-num" style="font-size:10px;color:var(--muted)">${Math.round(r.durationSec / 60 * 10) / 10}m</div>
          <div style="width:100%;height:96px;display:flex;align-items:flex-end">
            <div style="width:100%;height:${h}px;border-radius:4px 4px 0 0;background:${bg}"></div>
          </div>
          <div style="font-size:10px;color:var(--dim)">#${idx + 1}</div>
        </div>
      `;
    }).join("");

    const rowsHtml = [...runs].reverse().slice(0, 80).map((r, i) => `
      <tr>
        <td class="mono-num">#${runs.length - i}</td>
        <td class="mono-num" style="font-size:12px;color:var(--muted)">${new Date(r.startTs).toLocaleTimeString("zh-CN", { hour12: false })}</td>
        <td><strong>${esc(r.zone)}</strong></td>
        <td class="mono-num" style="color:var(--gold-strong)">${fmtDurSec(r.durationSec)}</td>
        <td class="mono-num">${r.portals}</td>
        <td>${r.deaths > 0 ? `<span class="wk-tag wk-tag-danger">阵亡 ×${r.deaths}</span>` : '<span class="wk-tag wk-tag-safe">无伤</span>'}</td>
        <td class="mono-num" style="color:var(--muted)">${r.whispers || 0}</td>
      </tr>
    `).join("");

    const activeRealm = (window.PoE2Realm && typeof window.PoE2Realm.get === "function")
      ? window.PoE2Realm.get()
      : "global";
    const isCnRealm = activeRealm === "cn";
    const cnAiHelperNoticeHtml = isCnRealm
      ? `
            <div id="wk-desktop-cn-ai-tip" style="padding:11px 13px;border-radius:9px;background:rgba(214,69,80,0.14);border:1px solid rgba(214,69,80,0.52);font-size:12.5px;color:#FFD5D8;line-height:1.65;box-shadow:0 4px 14px rgba(214,69,80,0.12)">
              <span class="wk-tag wk-tag-danger" style="margin-right:6px;vertical-align:1px">腾讯国服必看</span>
              <strong>⚠️ 使用前请务必先关闭游戏 / WeGame 自带的「官方 AI 助手」</strong>再启动本桌面悬浮助手，否则会与官方 AI 助手抢占 <kbd>Ctrl+D</kbd> 热键及剪贴板导致查价无响应！（如需同时开启，也可在桌面版设置里一键改键为 <kbd>Alt+D</kbd> 或直接按原生 <kbd>Ctrl+C</kbd>）
            </div>`
      : `
            <details id="wk-desktop-cn-ai-tip" style="padding:8px 11px;border-radius:8px;background:rgba(255,255,255,0.025);border:1px solid var(--border);font-size:12px;color:var(--muted);line-height:1.6">
              <summary style="cursor:pointer;font-weight:600;color:var(--muted);user-select:none">ℹ️ 腾讯国服玩家补充提示：如同时游玩 WeGame 国服请先关闭「官方 AI 助手」（点击展开）</summary>
              <div style="margin-top:6px;color:var(--dim)">WeGame / 腾讯国服客户端自带的「官方 AI 助手」会抢占 <kbd>Ctrl+D</kbd> 与剪贴板；国际服玩家无此冲突，开箱即用。若切回腾讯国服使用，请先关闭官方 AI 助手或在设置中改为 <kbd>Alt+D</kbd>。</div>
            </details>`;

    pane.innerHTML = `
      <div style="max-width:1460px;margin:0 auto;display:flex;flex-direction:column;gap:14px">
        <div class="wk-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
            <div>
              <h3 style="margin:0 0 4px">📊 Client.txt 异界刷图效率复盘仪（100% 本地解析 · 零上传零封号风险）</h3>
              <div style="font-size:12px;color:var(--muted)">借鉴开源项目 <strong>PoE2MT</strong>：浏览器直接读取你电脑里的游戏日志（支持国际服英文 &amp; 国服中文客户端），文件绝不离开本机。</div>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap">
              <label class="btn btn-primary" style="cursor:pointer;margin:0">
                📂 选择本地 Client.txt
                <input type="file" accept=".txt,.log" style="display:none" onchange="PoE2Workshop.parseClientLogFile(this)" />
              </label>
              <button class="btn btn-gold-outline" onclick="PoE2Workshop.loadDemoClientLog()">✨ 载入 1.0 模拟日志体验</button>
              ${runs.length ? `<button class="btn" onclick="PoE2Workshop.exportMapsCsv()">导出 CSV</button>` : ""}
            </div>
          </div>
          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:8px;margin-bottom:10px">
            <div class="wk-path-row">
              <div><div style="font-size:11px;color:var(--muted)">Steam 国际服默认日志路径</div><div class="wk-path-code">Steam\\steamapps\\common\\Path of Exile 2\\logs\\Client.txt</div></div>
              <button class="btn" style="padding:3px 8px;font-size:11px" onclick="PoE2Workshop.copyRaw('logs\\\\Client.txt','日志路径')">复制</button>
            </div>
            <div class="wk-path-row">
              <div><div style="font-size:11px;color:var(--muted)">国服 / 独立客户端日志路径</div><div class="wk-path-code">&lt;PoE2安装目录&gt;\\logs\\Client.txt</div></div>
              <button class="btn" style="padding:3px 8px;font-size:11px" onclick="PoE2Workshop.copyRaw('logs\\\\Client.txt','日志路径')">复制</button>
            </div>
          </div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <div style="display:flex;gap:6px;flex-wrap:wrap">
              ${[[1, "最近 24 小时"], [3, "近 3 天"], [7, "近 7 天"], [0, "全部已读"]].map(([d, lbl]) =>
                `<button class="btn ${MAP_LOG_STATE.windowDays === d ? "btn-gold-outline" : ""}" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.setMapWindow(${d})">${lbl}</button>`
              ).join("")}
            </div>
            <span style="font-size:12px;color:var(--muted)">${MAP_LOG_STATE.fileName ? `当前文件：${esc(MAP_LOG_STATE.fileName)}` : "尚未载入日志，可点右上角「载入 1.0 模拟日志体验」先预览效果"}</span>
          </div>
        </div>

        <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px">
          <div class="wk-card" style="padding:12px"><div style="font-size:11.5px;color:var(--muted)">统计区间刷图数</div><div class="mono-num" style="font-size:24px;font-weight:800;color:var(--gold-strong)">${runs.length} <span style="font-size:12px;font-weight:500">张</span></div></div>
          <div class="wk-card" style="padding:12px"><div style="font-size:11.5px;color:var(--muted)">平均单图耗时</div><div class="mono-num" style="font-size:22px;font-weight:800;color:#8CECE2">${fmtDurSec(avgSec)}</div></div>
          <div class="wk-card" style="padding:12px"><div style="font-size:11.5px;color:var(--muted)">最速单图</div><div class="mono-num" style="font-size:22px;font-weight:800;color:#65CA8A">${fmtDurSec(fastSec)}</div></div>
          <div class="wk-card" style="padding:12px"><div style="font-size:11.5px;color:var(--muted)">综合刷图效率</div><div class="mono-num" style="font-size:22px;font-weight:800;color:var(--text)">${mapsPerHour} <span style="font-size:12px;font-weight:500">张/时</span></div></div>
          <div class="wk-card" style="padding:12px"><div style="font-size:11.5px;color:var(--muted)">藏身处整理/发呆占比</div><div class="mono-num" style="font-size:22px;font-weight:800;color:${hidePct > 35 ? "#FBBF24" : "var(--text)"}">${hidePct}%</div><div style="font-size:11px;color:var(--dim)">累计 ${fmtDurSec(MAP_LOG_STATE.hideoutSec)}</div></div>
          <div class="wk-card" style="padding:12px"><div style="font-size:11.5px;color:var(--muted)">死亡 / 交易密语</div><div class="mono-num" style="font-size:22px;font-weight:800;color:${MAP_LOG_STATE.totalDeaths > 0 ? "#FCA5A5" : "#65CA8A"}">${MAP_LOG_STATE.totalDeaths} <span style="font-size:12px;color:var(--muted)">死 / ${MAP_LOG_STATE.tradeWhispers} 密</span></div></div>
        </div>

        ${runs.length ? `
          <div class="wk-card">
            <h4 style="margin:0 0 10px">📈 最近 ${Math.min(24, runs.length)} 张异界图耗时节奏（青=快于均值 · 金=慢于均值 · 红=有阵亡）</h4>
            <div style="display:flex;gap:5px;align-items:flex-end;overflow-x:auto;padding-bottom:4px">${barsHtml}</div>
          </div>
          <div class="wk-card">
            <h4 style="margin:0 0 10px">🗺️ 详细刷图流水（最新在前）</h4>
            <div style="max-height:360px;overflow:auto;border:1px solid var(--border);border-radius:8px">
              <table class="wallet-table">
                <thead><tr><th>场次</th><th>时间</th><th>区域 / 地图</th><th>耗时</th><th>进出次数</th><th>生存</th><th>密语</th></tr></thead>
                <tbody>${rowsHtml}</tbody>
              </table>
            </div>
          </div>
        ` : ""}

        <div class="wk-card" style="border-color:rgba(216,168,90,.42)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
            <div>
              <h4 style="margin:0 0 5px">想要游戏内自动实时计时，不用每次手动拖入 Client.txt？</h4>
              <div style="font-size:12.5px;color:var(--muted);line-height:1.65">
                本站官方推出的「<strong>流放实验室桌面悬浮版（国际服 + 腾讯国服二合一）</strong>」支持自动后台监听 <code>Client.txt</code>、<code>Ctrl+D</code> 一秒悬浮查价与词缀 T 级评估、<code>Alt+E</code> 换装涨伤对比及 <code>F5</code> 一键回藏身处，无需翻墙直接从本站高速下载。
              </div>
            </div>
            <button class="btn btn-primary" style="padding:8px 16px;font-size:13px;white-space:nowrap" onclick="PoE2Workshop.switchTab('desktop')">前往下载桌面悬浮版 →</button>
          </div>
        </div>
      </div>
    `;
  }

  /* ========================================================================
     TAB 6: 1.0 开荒剧情永久奖励核对清单（PoE-Helper-Pro / Poe2Storyguide 思路）
     ======================================================================== */
  const CAMP_LS_KEY = "poe2lab_campaign_v10_chars";
  const CAMPAIGN_REWARDS_10 = [
    // Act 1
    { id: "a1_devourer", act: "第一章", zone: "泥泞巢穴 (Mud Burrow)", boss: "吞噬者", kind: "other", reward: "任务装备与前期辅助宝石", skillPts: 0, spirit: 0, tip: "清风营地接取，开荒初期补技能槽" },
    { id: "a1_beira", act: "第一章", zone: "清风原野 (Clearfell)", boss: "腐烂群落的贝拉", kind: "res", reward: "永久 +10% 冰霜抗性", skillPts: 0, spirit: 0, tip: "地图边缘营火旁必杀！开荒必拿永久抗性" },
    { id: "a1_crowbell", act: "第一章", zone: "猎场 (Hunting Grounds)", boss: "鸦铃 (The Crowbell)", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "打完后回城找芬恩领取技能书" },
    { id: "a1_mistking", act: "第一章", zone: "弗雷索恩 (Freythorn)", boss: "迷雾之王 (King in the Mists)", kind: "spirit", reward: "永久 +30 精魂 (Spirit)", skillPts: 0, spirit: 30, tip: "完成全部仪式祭坛击败 Boss，必拿 +30 精魂！" },
    { id: "a1_candlemass", act: "第一章", zone: "奥格姆庄园 (Ogham Manor)", boss: "活体仪祭烛台 (Candlemass)", kind: "res", reward: "永久 +20 最大生命", skillPts: 0, spirit: 0, tip: "庄园第一层支线祭坛房间，必拿 +20 血" },
    { id: "a1_una", act: "第一章", zone: "奥格姆农田 (Ogham Farmlands)", boss: "尤娜的鲁特琴", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "捡取尤娜的鲁特琴交回营地" },
    // Act 2
    { id: "a2_kabala", act: "第二章", zone: "凯斯 (Keth)", boss: "纠缠之蛇卡巴拉", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "毒蛇神殿坑内 Boss，必杀拿 +2 天赋点" },
    { id: "a2_relic", act: "第二章", zone: "凯斯 / 骨坑", boss: "双圣物祭坛 (泰坦石谷)", kind: "other", reward: "永久 Buff 二选一（+30% 护符充能 或 +15% 魔力药剂回复）", skillPts: 0, spirit: 0, tip: "放入太阳/凯巴拉圣物后可随时回祭坛免费切换" },
    { id: "a2_sisters", act: "第二章", zone: "戴斯哈尖塔 (Deshar)", boss: "加鲁坎姐妹神殿", kind: "res", reward: "永久 +10% 闪电抗性", skillPts: 0, spirit: 0, tip: "戴斯哈塔楼内互动神殿直接领取" },
    { id: "a2_letter", act: "第二章", zone: "戴斯哈 (Deshar)", boss: "终末之书 (遗落的信)", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "拾取地上尸体信件交回阿杜拉商队萨满" },
    { id: "a2_trial", act: "第二章", zone: "叛徒之路 → 丝克玛试炼", boss: "巴尔巴拉（试炼硬币）", kind: "asc", reward: "解锁第 1 次升华（+2 升华点）", skillPts: 0, spirit: 0, tip: "击败巴尔巴拉拿硬币，进丝克玛试炼通关第 1 层" },
    // Act 3
    { id: "a3_mighty", act: "第三章", zone: "丛林遗迹 (Jungle Ruins)", boss: "巨拳银背猩猩", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "注意躲避重砸高伤，必拿 +2 点" },
    { id: "a3_ignagduk", act: "第三章", zone: "阿扎克泥沼 (Azak Bog)", boss: "泥沼女巫伊格纳杜克", kind: "spirit", reward: "永久 +30 精魂 (Spirit)", skillPts: 0, spirit: 30, tip: "点燃营火击败女巫，直接掉落 +30 精魂宝石！" },
    { id: "a3_venom", act: "第三章", zone: "毒液地穴 (Venom Crypts)", boss: "塞尔维的毒液药剂", kind: "res", reward: "永久三选一（+25% 晕眩门槛 / +30% 异常门槛 / +25% 魔力回复）", skillPts: 0, spirit: 0, tip: "拿尸体药瓶交回塞尔维，三选一永久生效（慎选！）" },
    { id: "a3_blackjaw", act: "第三章", zone: "吉卡尼机械所 (Jiquani's Machinarium)", boss: "残存者黑颚", kind: "res", reward: "永久 +10% 火焰抗性", skillPts: 0, spirit: 0, tip: "机械所内小灵魂核心开门，必拿 +10% 火抗" },
    { id: "a3_chaos_trial", act: "第三章", zone: "奇美拉湿地 → 混沌试炼", boss: "奇美拉（雕刻最后通牒）", kind: "asc", reward: "解锁第 2 次升华（+2 升华点）", skillPts: 0, spirit: 0, tip: "通关 4 轮混沌试炼拿第 3–4 升华点" },
    { id: "a3_heart", act: "第三章", zone: "阿戈拉特 (Aggorat)", boss: "献祭之心祭坛", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "刷出献祭之心后在阿戈拉特祭坛用匕首刺穿直接得 +2 点" },
    // Act 4 & 间章 (PoE2 1.0 全新主线 + 间章整合，彻底取代旧残酷难度！)
    { id: "a4_isle1", act: "第四章", zone: "卡鲁群岛 · 鲸骨岛 / 沉船湾", boss: "群岛首领支线", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "第四章群岛自由航行探索支线，进终局前务必补齐" },
    { id: "a4_isle2", act: "第四章", zone: "卡鲁群岛 · 诅咒神庙 / 火山岛", boss: "元素祭坛与纹身试炼", kind: "res", reward: "永久元素/混沌抗性与属性纹身加成", skillPts: 0, spirit: 0, tip: "卡鲁群岛特有永久属性/抗性抉择，补齐进异界抗性" },
    { id: "a4_skill2", act: "第四章", zone: "卡鲁群岛 · 终章前要塞", boss: "主线高阶守卫", kind: "skill", reward: "永久 +2 天赋技能点", skillPts: 2, spirit: 0, tip: "第四章主线推进奖励技能书" },
    { id: "int_spirit40", act: "间章 / 终局前", zone: "间章三部曲 · 终极灵体首领", boss: "间章隐藏首领", kind: "spirit", reward: "永久 +40 精魂 (合计满 100 基础精魂)", skillPts: 0, spirit: 40, tip: "1.0 取消残酷难度后，剩余 +40 精魂移至第四章/间章首领掉落！" },
    { id: "int_skill8", act: "间章 / 终局前", zone: "间章三部曲（三大支线首领）", boss: "间章全部技能书首领", kind: "skill", reward: "永久 +8 天赋技能点（共 4 本 ×2 点）", skillPts: 8, spirit: 0, tip: "地图面板上带「骷髅头+十字」且未变灰的图标即代表还有未拿的永久奖励！" },
    { id: "int_res_chaos", act: "间章 / 终局前", zone: "间章 · 腐化遗迹祭坛", boss: "间章抗性首领", kind: "res", reward: "永久 +10% 混沌抗性 / 全抗补偿", skillPts: 0, spirit: 0, tip: "进异界总计 -60% 全元素抗性惩罚，务必拿满剧情永久抗性" },
    { id: "end_asc34", act: "终局准备", zone: "丝克玛 3–4 层 / 混沌 7–10 轮", boss: "巅峰试炼首领", kind: "asc", reward: "第 3 次 & 第 4 次升华（满 8 升华点）", skillPts: 0, spirit: 0, tip: "异界 T5+ 掉落 3 层试炼币，T13+ 掉落 4 层试炼币/完整命运门票" },
  ];

  let CAMP_FILTER = "all";
  let CAMP_DATA = loadCampData();

  function loadCampData() {
    try {
      const raw = localStorage.getItem(CAMP_LS_KEY);
      if (raw) {
        const obj = JSON.parse(raw);
        if (obj && obj.chars && obj.active) return obj;
      }
    } catch {}
    return { active: "主号 (1.0)", chars: { "主号 (1.0)": {} } };
  }

  function saveCampData() {
    try { localStorage.setItem(CAMP_LS_KEY, JSON.stringify(CAMP_DATA)); } catch {}
  }

  function toggleCampItem(id) {
    const cur = CAMP_DATA.chars[CAMP_DATA.active] || {};
    cur[id] = !cur[id];
    CAMP_DATA.chars[CAMP_DATA.active] = cur;
    saveCampData();
    renderCampaignStudio();
  }

  function setCampFilter(f) {
    CAMP_FILTER = f || "all";
    renderCampaignStudio();
  }

  function switchCampChar(name) {
    if (name && CAMP_DATA.chars[name]) {
      CAMP_DATA.active = name;
      saveCampData();
      renderCampaignStudio();
    }
  }

  function addCampChar() {
    const name = window.prompt("输入新角色名称（如：锐眼小号 / 巫妖）：", `小号 ${Object.keys(CAMP_DATA.chars).length + 1}`)?.trim();
    if (!name) return;
    if (!CAMP_DATA.chars[name]) CAMP_DATA.chars[name] = {};
    CAMP_DATA.active = name;
    saveCampData();
    renderCampaignStudio();
  }

  function resetCampChar() {
    CAMP_DATA.chars[CAMP_DATA.active] = {};
    saveCampData();
    renderCampaignStudio();
    toast(`已清空「${CAMP_DATA.active}」的勾选进度`);
  }

  function renderCampaignStudio() {
    const pane = document.getElementById("wkpane-campaign");
    if (!pane) return;
    const checked = CAMP_DATA.chars[CAMP_DATA.active] || {};
    const totalPts = CAMPAIGN_REWARDS_10.reduce((s, x) => s + x.skillPts, 0);
    const gotPts = CAMPAIGN_REWARDS_10.reduce((s, x) => s + (checked[x.id] ? x.skillPts : 0), 0);
    const totalSpirit = CAMPAIGN_REWARDS_10.reduce((s, x) => s + x.spirit, 0);
    const gotSpirit = CAMPAIGN_REWARDS_10.reduce((s, x) => s + (checked[x.id] ? x.spirit : 0), 0);
    const doneCnt = CAMPAIGN_REWARDS_10.filter(x => checked[x.id]).length;
    const pct = Math.round((doneCnt / CAMPAIGN_REWARDS_10.length) * 100);

    const visible = CAMPAIGN_REWARDS_10.filter(x => {
      if (CAMP_FILTER === "todo") return !checked[x.id];
      if (CAMP_FILTER === "skill") return x.skillPts > 0;
      if (CAMP_FILTER === "spirit_res") return x.spirit > 0 || x.kind === "res";
      return true;
    });

    const acts = [...new Set(visible.map(x => x.act))];
    const kindBadge = {
      skill: '<span class="wk-tag wk-tag-warn">天赋书</span>',
      spirit: '<span class="wk-tag wk-tag-cyan">永久精魂</span>',
      res: '<span class="wk-tag wk-tag-safe">永久抗性/血</span>',
      asc: '<span class="wk-tag wk-tag-danger">试炼升华</span>',
      other: '<span class="wk-tag">增益抉择</span>',
    };

    const groupsHtml = acts.length ? acts.map(act => {
      const items = visible.filter(x => x.act === act);
      return `
        <div class="wk-card">
          <h4 style="margin:0 0 10px;color:var(--gold-strong)">${esc(act)}</h4>
          <div style="display:flex;flex-direction:column;gap:7px">
            ${items.map(it => {
              const isDone = !!checked[it.id];
              return `
                <label style="display:flex;align-items:flex-start;gap:10px;padding:9px 11px;border-radius:8px;cursor:pointer;border:1px solid ${isDone ? "rgba(101,202,138,.4)" : "var(--border)"};background:${isDone ? "rgba(101,202,138,.07)" : "rgba(255,255,255,.02)"};opacity:${isDone ? "0.78" : "1"}">
                  <input type="checkbox" ${isDone ? "checked" : ""} onchange="PoE2Workshop.toggleCampItem('${esc(it.id)}')" style="width:16px;height:16px;margin-top:2px;flex-shrink:0" />
                  <div style="flex:1;min-width:0">
                    <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                      ${kindBadge[it.kind] || ""}
                      <strong style="color:${isDone ? "#86EFAC" : "var(--text)"};text-decoration:${isDone ? "line-through" : "none"}">${esc(it.reward)}</strong>
                      <span style="font-size:12px;color:var(--gold)">${esc(it.zone)} · ${esc(it.boss)}</span>
                    </div>
                    <div style="font-size:12px;color:var(--muted);margin-top:3px">${esc(it.tip)}</div>
                  </div>
                </label>
              `;
            }).join("")}
          </div>
        </div>
      `;
    }).join("") : '<div class="wk-card" style="text-align:center;color:#86EFAC;padding:28px">🎉 当前筛选下的 1.0 永久奖励已全部拿齐！可以安心进异界刷图了！</div>';

    const activeRealm = (window.PoE2Realm && typeof window.PoE2Realm.get === "function")
      ? window.PoE2Realm.get()
      : "global";
    const isCnRealm = activeRealm === "cn";
    const cnAiHelperNoticeHtml = isCnRealm
      ? `
            <div id="wk-desktop-cn-ai-tip" style="padding:11px 13px;border-radius:9px;background:rgba(214,69,80,0.14);border:1px solid rgba(214,69,80,0.52);font-size:12.5px;color:#FFD5D8;line-height:1.65;box-shadow:0 4px 14px rgba(214,69,80,0.12)">
              <span class="wk-tag wk-tag-danger" style="margin-right:6px;vertical-align:1px">腾讯国服必看</span>
              <strong>⚠️ 使用前请务必先关闭游戏 / WeGame 自带的「官方 AI 助手」</strong>再启动本桌面悬浮助手，否则会与官方 AI 助手抢占 <kbd>Ctrl+D</kbd> 热键及剪贴板导致查价无响应！（如需同时开启，也可在桌面版设置里一键改键为 <kbd>Alt+D</kbd> 或直接按原生 <kbd>Ctrl+C</kbd>）
            </div>`
      : `
            <details id="wk-desktop-cn-ai-tip" style="padding:8px 11px;border-radius:8px;background:rgba(255,255,255,0.025);border:1px solid var(--border);font-size:12px;color:var(--muted);line-height:1.6">
              <summary style="cursor:pointer;font-weight:600;color:var(--muted);user-select:none">ℹ️ 腾讯国服玩家补充提示：如同时游玩 WeGame 国服请先关闭「官方 AI 助手」（点击展开）</summary>
              <div style="margin-top:6px;color:var(--dim)">WeGame / 腾讯国服客户端自带的「官方 AI 助手」会抢占 <kbd>Ctrl+D</kbd> 与剪贴板；国际服玩家无此冲突，开箱即用。若切回腾讯国服使用，请先关闭官方 AI 助手或在设置中改为 <kbd>Alt+D</kbd>。</div>
            </details>`;

    pane.innerHTML = `
      <div style="max-width:1460px;margin:0 auto;display:flex;flex-direction:column;gap:14px">
        <div class="wk-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px">
            <div>
              <h3 style="margin:0 0 4px">🗺️ PoE2 1.0 开荒剧情永久奖励核对清单（自动保存在本机）</h3>
              <div style="font-size:12px;color:var(--muted)">借鉴 <strong>PoE-Helper-Pro / Poe2Storyguide</strong>：汇总 1–4 章与间章全部永久天赋点、+100 精魂、永久抗性与升华试炼，再也不会漏拿任务书！</div>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <select style="width:auto;min-width:130px" onchange="PoE2Workshop.switchCampChar(this.value)">
                ${Object.keys(CAMP_DATA.chars).map(c => `<option value="${esc(c)}" ${c === CAMP_DATA.active ? "selected" : ""}>角色：${esc(c)}</option>`).join("")}
              </select>
              <button class="btn btn-gold-outline" style="padding:5px 10px;font-size:12px" onclick="PoE2Workshop.addCampChar()">+ 新建小号</button>
              <button class="btn" style="padding:5px 10px;font-size:12px" onclick="PoE2Workshop.resetCampChar()">重置本角色</button>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(175px,1fr));gap:10px;margin-bottom:10px">
            <div style="padding:10px 12px;border-radius:8px;background:var(--bg);border:1px solid var(--border)">
              <div style="font-size:11.5px;color:var(--muted)">已拿永久天赋技能点</div>
              <div class="mono-num" style="font-size:21px;font-weight:800;color:var(--gold-strong)">${gotPts} / ${totalPts} 点</div>
            </div>
            <div style="padding:10px 12px;border-radius:8px;background:var(--bg);border:1px solid var(--border)">
              <div style="font-size:11.5px;color:var(--muted)">已拿永久精魂 (Spirit)</div>
              <div class="mono-num" style="font-size:21px;font-weight:800;color:#8CECE2">${gotSpirit} / ${totalSpirit}</div>
            </div>
            <div style="padding:10px 12px;border-radius:8px;background:var(--bg);border:1px solid var(--border)">
              <div style="font-size:11.5px;color:var(--muted)">剧情永久奖励完成度</div>
              <div class="mono-num" style="font-size:21px;font-weight:800;color:#65CA8A">${doneCnt} / ${CAMPAIGN_REWARDS_10.length} (${pct}%)</div>
            </div>
          </div>

          <div style="display:flex;gap:6px;flex-wrap:wrap">
            ${[["all", "全部奖励"], ["todo", "仅看未拿"], ["skill", "仅看天赋技能点"], ["spirit_res", "仅看精魂 & 抗性"]].map(([k, lbl]) =>
              `<button class="btn ${CAMP_FILTER === k ? "btn-primary" : ""}" style="padding:4px 11px;font-size:12px" onclick="PoE2Workshop.setCampFilter('${k}')">${lbl}</button>`
            ).join("")}
          </div>
        </div>
        ${groupsHtml}
      </div>
    `;
  }

  /* ========================================================================
     TAB 0: 流放实验室桌面悬浮版（国际服 + 腾讯国服二合一 · 免 GitHub 本站直链下载）
     ======================================================================== */
  const DESKTOP_FALLBACK_VERSION = "3.1.0";
  let DESKTOP_PKG_INFO = null;
  let desktopInfoLoading = false;

  function desktopAssetUrl(url, version) {
    // 只给本站固定文件名加版本，保留接口可能返回的自定义地址及查询参数。
    return /^\/downloads\/PoE2Lab_Overlay_(Setup\.exe|Win64\.zip)$/.test(url)
      ? `${url}?v=${encodeURIComponent(version)}` : url;
  }

  function syncDesktopLabels(version) {
    const series = "v" + version.split(".").slice(0, 2).join(".");
    for (const el of document.querySelectorAll("#topbar-desktop-ver, #sidebar-desktop-ver, #hero-desktop-ver, .dhb-title, .dhb-more-btn")) {
      el.textContent = el.textContent.replace(/v\d+\.\d+(\.\d+)?/, series);
    }
    for (const el of document.querySelectorAll("#topbar-desktop-btn, .sidebar-desktop-card")) {
      el.title = el.title.replace(/v\d+\.\d+(\.\d+)?/, series);
    }
    const heroDl = document.getElementById("hero-dl-ver");
    if (heroDl) heroDl.textContent = `下载 Windows 安装包 (v${version})`;
    const link = document.querySelector(".dhb-dl-btn");
    if (link) link.href = desktopAssetUrl("/downloads/PoE2Lab_Overlay_Setup.exe", version);
  }

  async function loadDesktopPkgInfo() {
    if (desktopInfoLoading) return;
    desktopInfoLoading = true;
    try {
      const response = await fetch("/api/workshop/desktop_info", { cache: "no-store" });
      if (!response.ok) return;
      const info = await response.json();
      const version = String(info?.version || "").trim().replace(/^v/i, "");
      if (!/^\d+\.\d+(\.\d+)?$/.test(version)) return;
      DESKTOP_PKG_INFO = { ...info, version: version.split(".").length === 2 ? `${version}.0` : version };
      syncDesktopLabels(DESKTOP_PKG_INFO.version);
      renderDesktopStudio();
    } catch {
      // 离线时保留首屏默认版本或上次成功获取的版本。
    } finally {
      desktopInfoLoading = false;
    }
  }

  function renderDesktopStudio() {
    const pane = document.getElementById("wkpane-desktop");
    if (!pane) return;
    const pkg = DESKTOP_PKG_INFO || {};
    const ready = Boolean(pkg.available);
    const hasSetup = pkg.setup_available !== false;
    const version = pkg.version || DESKTOP_FALLBACK_VERSION;
    const series = esc(version.split(".").slice(0, 2).join("."));
    const primaryUrl = desktopAssetUrl(hasSetup ? (pkg.setup_url || "/downloads/PoE2Lab_Overlay_Setup.exe") : (pkg.download_url || "/downloads/PoE2Lab_Overlay_Win64.zip"), version);
    const zipUrl = desktopAssetUrl(pkg.zip_url || "/downloads/PoE2Lab_Overlay_Win64.zip", version);
    const primaryFile = hasSetup ? (pkg.setup_filename || "PoE2Lab_Overlay_Setup.exe") : (pkg.filename || "PoE2Lab_Overlay_Win64.zip");
    const primarySize = hasSetup ? (pkg.setup_size_mb || pkg.size_mb || "") : (pkg.size_mb || "");
    const verText = esc(version);
    const metaLine = ready
      ? `版本 v${verText} · Windows 10/11 64位纯 Rust (Tauri v2) 官方安装包（零 Python 秒开 · 支持应用内一键自动升级）· 体积 ${esc(primarySize)} · 更新 ${esc(pkg.updated_at || "")} · SHA-256 ${esc(pkg.sha256_short || "")}`
      : `Windows 10/11 64位纯 Rust 官方安装包 · 国际服 + 腾讯国服二合一 · 支持应用内一键自动升级`;

    const activeRealm = (window.PoE2Realm && typeof window.PoE2Realm.get === "function")
      ? window.PoE2Realm.get()
      : "global";
    const isCnRealm = activeRealm === "cn";
    const cnAiHelperNoticeHtml = isCnRealm
      ? `
            <div id="wk-desktop-cn-ai-tip" style="padding:11px 13px;border-radius:9px;background:rgba(214,69,80,0.14);border:1px solid rgba(214,69,80,0.52);font-size:12.5px;color:#FFD5D8;line-height:1.65;box-shadow:0 4px 14px rgba(214,69,80,0.12)">
              <span class="wk-tag wk-tag-danger" style="margin-right:6px;vertical-align:1px">腾讯国服必看</span>
              <strong>⚠️ 使用前请务必先关闭游戏 / WeGame 自带的「官方 AI 助手」</strong>再启动本桌面悬浮助手，否则会与官方 AI 助手抢占 <kbd>Ctrl+D</kbd> 热键及剪贴板导致查价无响应！（如需同时开启，也可在桌面版设置里一键改键为 <kbd>Alt+D</kbd> 或直接按原生 <kbd>Ctrl+C</kbd>）
            </div>`
      : `
            <details id="wk-desktop-cn-ai-tip" style="padding:8px 11px;border-radius:8px;background:rgba(255,255,255,0.025);border:1px solid var(--border);font-size:12px;color:var(--muted);line-height:1.6">
              <summary style="cursor:pointer;font-weight:600;color:var(--muted);user-select:none">ℹ️ 腾讯国服玩家补充提示：如同时游玩 WeGame 国服请先关闭「官方 AI 助手」（点击展开）</summary>
              <div style="margin-top:6px;color:var(--dim)">WeGame / 腾讯国服客户端自带的「官方 AI 助手」会抢占 <kbd>Ctrl+D</kbd> 与剪贴板；国际服玩家无此冲突，开箱即用。若切回腾讯国服使用，请先关闭官方 AI 助手或在设置中改为 <kbd>Alt+D</kbd>。</div>
            </details>`;

    pane.innerHTML = `
      <div style="max-width:1460px;margin:0 auto;display:flex;flex-direction:column;gap:16px">
        <!-- Hero Banner -->
        <div class="wk-card" style="padding:22px 24px;border-color:rgba(216,168,90,.46);background:linear-gradient(135deg,rgba(216,168,90,.09) 0%,rgba(20,17,23,.96) 45%,rgba(92,199,191,.07) 100%)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:20px;flex-wrap:wrap">
            <div style="max-width:740px;display:flex;flex-direction:column;gap:10px">
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                <span class="wk-tag wk-tag-safe">100% 官方合规 · 零内存读取</span>
                <span class="wk-tag wk-tag-cyan">国际服 Global + 腾讯国服 CN 二合一</span>
                <span class="wk-tag" style="border-color:rgba(216,168,90,.45);color:var(--gold-strong)">v${series} 纯 Rust 原生重构 · Tauri v2</span>
              </div>
              <h2 style="margin:0;font-size:22px;line-height:1.25;color:var(--text);letter-spacing:-0.01em">流放实验室桌面悬浮助手 v${verText} · PoE2 Lab Overlay</h2>
              <p style="margin:0;font-size:13.5px;color:var(--muted);line-height:1.7">
                <strong>v${series} 纯 Rust 原生架构全面重构</strong>：彻底告别 Python 运行库，<strong>秒开启动、零卡顿、低内存</strong>；重塑「一键安装中心」与「6 大进阶自定义工坊」分家布局，内置 <strong>3 步新手引导</strong>与<strong>一键官方弹窗自动提取 POESESSID</strong>，集成 <strong>8 套直用掉落过滤 × 6 套配色 × 5 套原创女声 (560 条音频)</strong>、自定义字体与动态繁转简、<strong>实时物价双浮窗</strong>（常驻透明条 + <kbd>Alt+M</kbd> 行情看板）、<strong>先祖炸坟最优顺序 &amp; 33 符文顾问</strong>、<kbd>Alt+S</kbd> 中文市集、<kbd>Ctrl+K</kbd> 19,940 离线词缀百科，并支持<strong>顶栏/左下角一键自动检测并静默覆盖升级</strong>！
              </p>
              <div class="mono-num" style="font-size:12px;color:var(--dim)">${metaLine}</div>
            </div>
            <div style="display:flex;flex-direction:column;gap:8px;min-width:252px">
              <a class="btn btn-primary" href="${esc(primaryUrl)}" download="${esc(primaryFile)}" style="padding:12px 20px;font-size:14.5px;font-weight:700;text-align:center;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:8px">
                <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                下载 Windows 安装包 (v${verText})
              </a>
              <a class="btn btn-gold-outline" href="${esc(zipUrl)}" download="PoE2Lab_Overlay_Win64.zip" style="padding:7px 14px;font-size:12px;text-align:center;text-decoration:none">
                便携绿色版 (.zip${pkg.zip_size_mb ? " · " + esc(pkg.zip_size_mb) : ""})
              </a>
              <div style="font-size:11.5px;color:var(--muted);text-align:center">纯 Rust 原生 · 免管理员安装 · 应用内一键自动升级</div>
            </div>
          </div>
        </div>

        <!-- 6 Core Capabilities Grid -->
        <div class="wk-desktop-cards-grid">
          <div class="wk-card" style="padding:16px">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
              <strong style="font-size:14px;color:var(--gold-strong)">1. 智能多档查价 (Ctrl+D) &amp; 游戏内中文市集 (Alt+S)</strong>
              <span class="wk-tag wk-tag-cyan">一键自动取 POESESSID</span>
            </div>
            <p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.68">
              内置官方 WebView2 弹窗登录（国际服 Steam/GGG · 国服微信/QQ 扫码）自动捕获 <code>POESESSID</code>；按 <kbd>Ctrl+D</kbd> 自动拆 T 级与去噪报价，按 <kbd>Alt+S</kbd> 呼出 4,381 物品 + 9,538 词缀离线联想中文市集，支持全 6 运算符与一键传送！
            </p>
          </div>

          <div class="wk-card" style="padding:16px">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
              <strong style="font-size:14px;color:var(--gold-strong)">2. 8×6 掉落过滤 Pro &amp; 5 套原创女声音效 (560 条)</strong>
              <span class="wk-tag wk-tag-safe">支持第三方过滤导入</span>
            </div>
            <p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.68">
              提供 8 档直用严格度 × 6 套配色主题 × 4 档字框大小（含大框护眼模式），支持自由调色、12 种小地图图标与实时地面预览；附带星岚/绯月/霜语/糯米/北北 5 套原创女声试听与一键装入游戏，且可无损导入任意第三方 <code>.filter/.zip</code> 编辑升级！
            </p>
          </div>

          <div class="wk-card" style="padding:16px">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
              <strong style="font-size:14px;color:var(--gold-strong)">3. 实时物价双浮窗 &amp; 透明刷图 HUD (Alt+M / Alt+H)</strong>
              <span class="wk-tag wk-tag-cyan">双服独立刷新 · 穿透锁</span>
            </div>
            <p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.68">
              自由启用「屏幕边缘常驻透明物价条」（默认鼠标穿透、仅游戏前台显示）与 <kbd>Alt+M</kbd>「多物品实时行情看板」（多分组、单品秒改国服价、自定义刷新周期）；<kbd>Alt+H</kbd> 实时追踪单图耗时与 D/小时收益！
            </p>
          </div>

          <div class="wk-card" style="padding:16px">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
              <strong style="font-size:14px;color:var(--gold-strong)">4. 先祖炸坟最优选择 &amp; 33 符文优化顾问 (Alt+F)</strong>
              <span class="wk-tag wk-tag-safe">免疫避雷 · 奥杜尔决策</span>
            </div>
            <p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.68">
              内置 BD 免疫禁忌标签与爆破链乘区算法，游戏内自动标出 ①②③ 最优引爆序号与红牌禁炸遗物；覆盖全部 33 枚炸坟符文（10 稀有 + 23 常规）神组合推荐、致命死爆陷阱预警与「奥杜尔之传说」投入建议！
            </p>
          </div>

          <div class="wk-card" style="padding:16px">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
              <strong style="font-size:14px;color:var(--gold-strong)">5. 19,940 离线词缀百科 (Ctrl+K) &amp; 自定义字体/特效稳帧</strong>
              <span class="wk-tag wk-tag-safe">纯 Rust 本地 0ms 查</span>
            </div>
            <p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.68">
              按 <kbd>Ctrl+K</kbd> 离线秒查 19,940 条 PoE2 1.0 词缀全 T 阶与权重占比并一键送去市集/染色；支持内置寒蝉全圆体与本机全部 Windows 字体（含动态 <code>cmap</code> 繁转简），以及 PoE2 1.0 真键名稳帧 INI 与独立可还原的 8 大 BD 技能特效精简！
            </p>
          </div>

          <div class="wk-card" style="padding:16px">
            <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:8px">
              <strong style="font-size:14px;color:var(--gold-strong)">6. 一站式客户端汉化 · 5 档物价 · 8 碑牌隔离 · QOL 9 件套</strong>
              <span class="wk-tag" style="border-color:rgba(216,168,90,.42);color:var(--gold-strong)">自动备份 · 2秒极速刷价</span>
            </div>
            <p style="margin:0;font-size:12.5px;color:var(--muted);line-height:1.68">
              精准识别 Steam/Epic/GGG 国际服与 WeGame 腾讯国服（彻底解决 <code>HighQ</code> 误判）：支持标准全能 / 纯净汉化 / 国服零改名查价版 V3、8 大先驱碑牌独立底材隔离、航海 20 海岛直显、2 秒增量刷价与无损原版还原！
            </p>
          </div>
        </div>

        <!-- Detailed Step-by-Step Guide & Hotkey Reference -->
        <div style="display:grid;grid-template-columns:1.25fr 0.75fr;gap:14px;align-items:start" class="wk-desktop-guide-grid">
          <div class="wk-card" style="padding:18px 20px;display:flex;flex-direction:column;gap:14px">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
              <h3 style="margin:0;font-size:15.5px;color:var(--text)">保姆级详细安装与上手指南（3 步极速开玩）</h3>
              <span class="wk-tag ${isCnRealm ? "wk-tag-danger" : "wk-tag-cyan"}">${isCnRealm ? "当前指引：腾讯国服模式" : "当前指引：国际服模式"}</span>
            </div>

            ${cnAiHelperNoticeHtml}

            <div class="wk-step-item">
              <span class="wk-step-num">1</span>
              <div>
                <div style="font-size:13px;font-weight:700;color:var(--text);margin-bottom:3px">推荐直接运行官方安装包（支持平滑覆盖旧版 v2.x / v3.x，零数据丢失）</div>
                <div style="font-size:12.5px;color:var(--muted);line-height:1.65">
                  点击上方金色按钮下载 <code>PoE2Lab_Overlay_Setup.exe</code> 双击安装即可（免管理员权限，自动保留你原来的配置与备份）；后续有新版直接点软件顶部或左下角「一键更新」自动下载静默升级。若偏爱绿色便携版，也可下载 <code>PoE2Lab_Overlay_Win64.zip</code> 解压后运行 <code>PoE2LabOverlay.exe</code>。
                </div>
              </div>
            </div>

            <div class="wk-step-item">
              <span class="wk-step-num">2</span>
              <div>
                <div style="font-size:13px;font-weight:700;color:var(--gold-strong);margin-bottom:3px">【必做】将游戏显示模式设为「无边框窗口化」</div>
                <div style="font-size:12.5px;color:var(--muted);line-height:1.65">
                  进入《流放之路 2》→ 选项（Options）→ 图像（Graphics）→ 显示模式改为 <strong>无边框窗口化（Windowed Fullscreen）</strong>。若使用「独占全屏」，Windows 系统会阻止任何悬浮窗盖在游戏画面之上。
                </div>
              </div>
            </div>

            <div class="wk-step-item">
              <span class="wk-step-num">3</span>
              <div>
                <div style="font-size:13px;font-weight:700;color:var(--text);margin-bottom:3px">3 步新手向导：一键自动识别目录 &amp; 弹窗登录自动获取 POESESSID</div>
                <div style="font-size:12.5px;color:var(--muted);line-height:1.65">
                  首次打开会自动弹出 <strong>3 步极速上手向导</strong>：① 自动扫描国际服/腾讯国服目录；② 点击<strong>「一键登录官方市集自动获取 POESESSID」</strong>（国服支持微信/QQ 扫码，国际服支持 Steam/GGG 登录，登录成功后自动读取并关闭窗口，全程本地保存绝不上传）；③ 勾选喜欢的补丁套餐、过滤档位与女声音效包一键完成部署！
                </div>
              </div>
            </div>

            <div class="wk-step-item">
              <span class="wk-step-num">4</span>
              <div>
                <div style="font-size:13px;font-weight:700;color:var(--text);margin-bottom:3px">游戏内实操查价与热键触发姿势</div>
                <div style="font-size:12.5px;color:var(--muted);line-height:1.65">
                  在游戏中把鼠标悬停在任意通货、装备、技能宝石或引路石上，直接按 <kbd>Ctrl+D</kbd>：程序会自动发送原生复制并瞬间在屏幕一侧弹出悬浮估价卡（按 <kbd>Esc</kbd> 或点击空白处快速隐藏回游戏，不打断走位）。如游戏是以管理员权限启动，请右键桌面助手同样勾选「以管理员身份运行」，否则 Windows UAC 会拦截热键。
                </div>
              </div>
            </div>

            <div style="border-top:1px solid var(--border);padding-top:12px;display:flex;flex-direction:column;gap:8px">
              <strong style="font-size:13px;color:var(--gold-strong)">常见问题排障（FAQ）</strong>
              <div class="wk-faq-item">
                <div style="font-weight:700;color:var(--text);margin-bottom:2px">Q1：Windows SmartScreen 蓝框提示「Windows 已保护你的电脑」或杀软误报？</div>
                <div style="color:var(--muted)">A：因独立打包的便携 EXE 未购买昂贵商业代码签名证书，新发布版本首次运行会触发 SmartScreen 提醒。点击「更多信息」→「仍要运行」即可；如使用火绒/360/Defender 拦截，将解压目录加入信任白名单。工具不读游戏内存、不改客户端文件，100% 安全合规。</div>
              </div>
              <div class="wk-faq-item">
                <div style="font-weight:700;color:var(--text);margin-bottom:2px">Q2：按 Ctrl+D 没有弹窗或提示「未检测到装备文本」？</div>
                <div style="color:var(--muted)">A：请依次检查四项：① <strong>先关闭游戏 / WeGame 自带的「官方 AI 助手」</strong>（最常见原因，会抢占 Ctrl+D 与剪贴板）；② 鼠标正悬停在装备上且游戏处于激活状态；③ 游戏设为「无边框窗口化」；④ 若游戏本身用管理员运行，请点桌面助手顶部「一键以管理员重启」。</div>
              </div>
              <div class="wk-faq-item">
                <div style="font-weight:700;color:var(--text);margin-bottom:2px">Q3：为什么国服查价需要我自己在本地填 POESESSID，而国际服不用？</div>
                <div style="color:var(--muted)">A：国际服有公开的 <code>poe.ninja</code> 经济汇总接口，本站后端已自动每 30 分钟免费全量同步；而腾讯国服（<code>poe.game.qq.com</code>）没有公开匿名汇总接口，所有查价请求都必须携带登录后的 QQ/微信 <code>POESESSID</code> 会话凭证并受严格频控，所以由玩家在自己电脑本地直连最稳妥、最不限速、也最准确。</div>
              </div>
            </div>
          </div>

          <!-- Right Column: Hotkey Cheat Sheet + Safety Promise -->
          <div style="display:flex;flex-direction:column;gap:12px">
            <div class="wk-card" style="padding:16px 18px">
              <h4 style="margin:0 0 10px;color:var(--gold-strong)">全局快捷键速查表（支持在设置内开关）</h4>
              <table class="wallet-table" style="font-size:12.5px">
                <thead>
                  <tr><th style="width:94px">快捷键</th><th>功能说明</th></tr>
                </thead>
                <tbody>
                  <tr><td><kbd>Ctrl + D</kbd></td><td><strong>悬停装备一键多档查价</strong>（自动拆 T 级组合报价 + 压价去噪 + 一键传送买货）</td></tr>
                  <tr><td><kbd>Alt + S</kbd></td><td><strong>游戏内中文市集浮窗</strong>（离线 4,381 物品 + 9,538 词缀联想 · 全 6 运算符直连）</td></tr>
                  <tr><td><kbd>Alt + M</kbd></td><td><strong>多物品实时行情看板</strong>（多分组追踪通货/预兆/碑牌 · 国服单品秒改价）</td></tr>
                  <tr><td><kbd>Alt + F</kbd></td><td><strong>先祖炸坟最优选择浮层</strong>（自动标 ①②③ 引爆顺序 + 免疫红牌避雷 + 33 符文优化）</td></tr>
                  <tr><td><kbd>Alt + H</kbd></td><td><strong>呼出 / 隐藏透明刷图收益 HUD</strong>（自动计单图成本、净赚与 D/小时时薪）</td></tr>
                  <tr><td><kbd>Alt + L</kbd></td><td><strong>切换刷图 HUD 鼠标穿透锁</strong>（锁定后刷图绝不误触，随时解锁拖拽位置）</td></tr>
                  <tr><td><kbd>Ctrl + K</kbd></td><td><strong>19,940 条离线词缀与权重百科</strong>（全 T 阶权重查询 · 一键送去市集或染色）</td></tr>
                  <tr><td><kbd>F5 / F6</kbd></td><td>单动作安全指令：<code>/hideout</code> 一键回藏身处 · <code>/reloaditemfilter</code> 重载过滤</td></tr>
                  <tr><td><kbd>F9 / Esc</kbd></td><td>随时显示/隐藏主控台 · 浮窗焦点时按 Esc 瞬间把焦点还给游戏</td></tr>
                </tbody>
              </table>
            </div>

            <div class="wk-card" style="padding:16px 18px;border-color:rgba(92,199,191,.38)">
              <h4 style="margin:0 0 8px;color:#8CECE2">合规与隐私承诺</h4>
              <ul style="margin:0;padding-left:18px;font-size:12.5px;color:var(--muted);line-height:1.75">
                <li><strong>绝不读取/注入游戏进程内存</strong>：仅通过系统剪贴板与只读日志 <code>Client.txt</code> 工作。</li>
                <li><strong>严格遵守单键单动作</strong>：不提供一键喝多瓶药、自动刷图或自动交易等任何违规宏。</li>
                <li><strong>凭证零上传</strong>：你在设置中填写的 <code>POESESSID</code> 仅保存在本机配置文件，直接发往官方集市域名，绝不经过本站或任何第三方。</li>
                <li><strong>免费内置详细说明</strong>：压缩包内随附独立 <code>使用说明.html</code>，断网也能随时查阅排障。</li>
              </ul>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  async function saveFilterToCloud() {
    if (typeof CURRENT_USER === "undefined" || !CURRENT_USER) {
      toast("免费登录流放实验室账号后，即可把过滤配置云端同步到桌面端一键直装！");
      if (typeof openAuthModal === "function") openAuthModal("register");
      return;
    }
    const btn = document.getElementById("wk-btn-cloud-filter");
    if (btn) { btn.disabled = true; btn.textContent = "☁️ 同步中…"; }
    try {
      const cleanPreset = buildFilterRequestPayload({}, false);
      delete cleanPreset.uploaded_sounds;
      const resp = await fetch("/api/desktop/vault", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filter_preset: cleanPreset }),
      });
      const data = await resp.json().catch(() => ({}));
      if (resp.ok && data.ok) {
        toast("☁️ 过滤配置已保存到云端！打开桌面悬浮助手点「同步网页云端过滤」即可一键安装进游戏！");
      } else {
        toast(data.detail || data.error || "保存到云端失败");
      }
    } catch (e) {
      toast("保存失败：" + (e.message || e));
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "☁️ 保存到云端（桌面一键同步）"; }
    }
  }

  async function openSharedFilter(shareId) {
    if (!shareId) return;
    await ensureInit("filter");
    if (window.PoE2FilterPro) {
      await window.PoE2FilterPro.importSharedFilterById(shareId);
    }
  }

  function applyGlobalRealm(realm, opts = {}) {
    const isCn = realm === "cn";
    const targetLang = isCn ? "cn_zh" : "global_en";
    const targetPatchRealm = isCn ? "cn" : "global";
    STATE.filter.server_lang = targetLang;
    if (isCn) {
      STATE.filter.compat_price_patch = true;
    }
    if (!STATE.filter.unid_tier_rules || typeof STATE.filter.unid_tier_rules !== "object") {
      STATE.filter.unid_tier_rules = { enabled: true, min_tier: 4, classes: [] };
    }
    STATE.filter.unid_tier_rules._compat_price_patch = Boolean(STATE.filter.compat_price_patch);
    STATE.patch.realm = targetPatchRealm;
    STATE.patch.regex_lang = targetLang;
    saveState();
    if (!INIT_DONE || !CATALOG) return;
    renderDesktopStudio();
    renderPatchStudio();
    refreshPatchPreviews();
    if (!opts.fromEvent && window.PoE2FilterPro?.syncRealm) {
      window.PoE2FilterPro.syncRealm(isCn ? "cn" : "global");
    } else if (!window.PoE2FilterPro) {
      renderFilterStudio();
      scheduleFilterRefresh();
    }
  }

  window.addEventListener("poe2lab:realm-changed", (ev) => {
    const r = ev?.detail?.realm;
    if (r === "cn" || r === "global") {
      applyGlobalRealm(r, { fromEvent: true });
    }
  });

  function copyRaw(text, label) { copyText(text, label); }

  window.PoE2Workshop = {
    ensureInit,
    applyGlobalRealm,
    openSharedFilter,
    switchTab,
    setTab: switchTab,
    getTab: () => STATE.tab || "desktop",
    saveFilterToCloud,
    resetCurrentTab,
    setStrictness,
    setFilterField,
    setTierStyle,
    setTierStyleRaw,
    setCustomSound,
    searchBases,
    toggleHighlightBase,
    syncFromWorkbench,
    importFilterFile,
    addCustomRule,
    updateRule,
    updateRuleConds,
    deleteRule,
    playDropSound,
    toggleFilterCode,
    exportFilter,
    copyFilterText,
    setI18nField,
    toggleI18nScope,
    addI18nOverride,
    removeI18nOverride,
    pickSampleForOverride,
    searchGlossary,
    exportI18n,
    setPatchField,
    togglePatchList,
    setIniPreset,
    setIniVal,
    copyRegex,
    copyIniText,
    exportIni,
    exportPatchBundle,
    openDiagnoseFor,
    setDiagField,
    loadDiagSample,
    loadDiagFilterFile,
    loadCurrentWorkshopFilterToDiag,
    runDiagnose,
    downloadFixedFilter,
    copyFixedFilter,
    sendDiagToChat,
    parseClientLogFile,
    loadDemoClientLog,
    setMapWindow,
    exportMapsCsv,
    toggleCampItem,
    setCampFilter,
    switchCampChar,
    addCampChar,
    resetCampChar,
    copyRaw,
    toast,
  };
  // 首页与工坊共用一份版本信息，直接进入工坊时合并并发请求。
  loadDesktopPkgInfo();
})();
