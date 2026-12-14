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
    { key: "t0", label: "T0 镜子 / 神圣级", hint: "≥ 1 Divine" },
    { key: "t1", label: "T1 高价通货 / 预兆", hint: "0.15–1 Divine" },
    { key: "t2", label: "T2 常用主力通货", hint: "崇高/点金/富豪" },
    { key: "unique_hi", label: "热门传奇暗金", hint: "猎首/星芒等底子" },
    { key: "waystone_hi", label: "高阶引路石 / 门票", hint: "T15–T16 / 碑牌" },
    { key: "gem", label: "高阶技能 / 精魂宝石", hint: "未雕刻宝石" },
    { key: "build_base", label: "BD 专属做装底材", hint: "职业高亮底材" },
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
    tab: "filter",
    filter: {
      filter_name: "PoE2Lab_1.0_Custom",
      strictness: 2,
      server_lang: "global_en",
      theme: "sanctum_gold",
      use_live_market: true,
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
      sound_volume: 260,
      style_overrides: {},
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
    try {
      const raw = localStorage.getItem(LS_KEY);
      if (!raw) return structuredClone(DEFAULT_STATE);
      const parsed = JSON.parse(raw);
      return {
        tab: parsed.tab || "filter",
        filter: Object.assign(structuredClone(DEFAULT_STATE.filter), parsed.filter || {}),
        i18n: Object.assign(structuredClone(DEFAULT_STATE.i18n), parsed.i18n || {}),
        patch: Object.assign(structuredClone(DEFAULT_STATE.patch), parsed.patch || {}),
      };
    } catch {
      return structuredClone(DEFAULT_STATE);
    }
  }

  function saveState() {
    try {
      localStorage.setItem(LS_KEY, JSON.stringify(STATE));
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

  function playDropSound(tier) {
    try {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (!Ctx) return;
      if (!AUDIO_CTX) AUDIO_CTX = new Ctx();
      if (AUDIO_CTX.state === "suspended") AUDIO_CTX.resume();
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
      const vol = Math.max(0.03, Math.min(0.28, (STATE.filter.sound_volume || 260) / 1100));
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

  async function ensureInit() {
    const root = document.getElementById("ws-workshop");
    if (!root) return;
    if (INIT_DONE && CATALOG) {
      switchTab(STATE.tab || "filter", false);
      return;
    }
    root.innerHTML = `<div style="padding:36px;text-align:center;color:var(--muted)">正在加载 1.0 全量图鉴与实时市价工坊…</div>`;
    try {
      CATALOG = await fetch("/api/workshop/catalog").then(r => r.json());
      INIT_DONE = true;
      renderShell(root);
      switchTab(STATE.tab || "filter", false);
      await Promise.all([refreshFilterPreview(), refreshI18nPreview(), refreshPatchPreviews()]);
    } catch (e) {
      root.innerHTML = `<div style="padding:36px;text-align:center;color:var(--danger)">实用工坊加载失败：${esc(e.message || e)}</div>`;
    }
  }

  function renderShell(root) {
    const stats = CATALOG.atlas_stats || {};
    const osLinks = (CATALOG.open_source_refs || [])
      .map(r => `<a href="${esc(r.url)}" target="_blank" rel="noopener" title="${esc(r.role)}">${esc(r.name)} ↗</a>`)
      .join("");

    root.innerHTML = `
      <div class="wk-topbar">
        <div class="wk-subtabs" role="tablist">
          <button class="wk-subtab" id="wktab-filter" onclick="PoE2Workshop.switchTab('filter')">
            掉落过滤工坊 <span class="wk-tag wk-tag-safe">官方合规</span>
          </button>
          <button class="wk-subtab" id="wktab-i18n" onclick="PoE2Workshop.switchTab('i18n')">
            国际服汉化定制 <span class="wk-tag wk-tag-cyan">油猴 + 开源包</span>
          </button>
          <button class="wk-subtab" id="wktab-patch" onclick="PoE2Workshop.switchTab('patch')">
            国服/国际服功能补丁 <span class="wk-tag wk-tag-warn">正则 · INI · 高亮</span>
          </button>
          <button class="wk-subtab" id="wktab-diagnose" onclick="PoE2Workshop.switchTab('diagnose')">
            报错 AI 诊断 <span class="wk-tag wk-tag-danger">秒诊 + AI 排障</span>
          </button>
        </div>
        <div style="display:flex;align-items:center;gap:8px;font-size:12px;color:var(--muted)">
          <span>1.0 数据库已接入：<strong style="color:var(--gold-strong)">${stats.bases || 0}</strong> 底材 · <strong style="color:var(--gold-strong)">${stats.market_items || 0}</strong> 实时物价 · <strong style="color:var(--gold-strong)">${stats.skills || 0}</strong> 技能</span>
          <button class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.resetCurrentTab()">重置本页</button>
        </div>
      </div>

      <div class="wk-body">
        <section class="wk-pane" id="wkpane-filter"></section>
        <section class="wk-pane" id="wkpane-i18n"></section>
        <section class="wk-pane" id="wkpane-patch"></section>
        <section class="wk-pane" id="wkpane-diagnose"></section>
        <div class="wk-os-strip" style="max-width:1460px;margin:18px auto 0">
          <span>开源生态参考与致谢：</span>${osLinks}
        </div>
      </div>
    `;
    renderFilterStudio();
    renderI18nStudio();
    renderPatchStudio();
    renderDiagnoseStudio();
  }

  function switchTab(tab, persist = true) {
    const valid = ["filter", "i18n", "patch", "diagnose"];
    const t = valid.includes(tab) ? tab : "filter";
    STATE.tab = t;
    if (persist) saveState();
    valid.forEach(k => {
      const btn = document.getElementById("wktab-" + k);
      const pane = document.getElementById("wkpane-" + k);
      if (btn) btn.classList.toggle("active", k === t);
      if (pane) pane.classList.toggle("active", k === t);
    });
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

  /* ========================== 1. 掉落过滤工坊 ========================== */
  function renderFilterStudio() {
    const host = document.getElementById("wkpane-filter");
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
              <div class="wk-card-title">1. 服区语言、严格度与视觉主题</div>
              <div class="wk-seg">
                <button class="${f.server_lang === "global_en" ? "active" : ""}" onclick="PoE2Workshop.setFilterField('server_lang','global_en')">国际服英文 (Global)</button>
                <button class="${f.server_lang === "cn_zh" ? "active" : ""}" onclick="PoE2Workshop.setFilterField('server_lang','cn_zh')">国服简体 (CN)</button>
              </div>
            </div>
            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>过滤器文件名（导出为 .filter）</span></label>
                <input class="wk-input" value="${esc(f.filter_name)}" oninput="PoE2Workshop.setFilterField('filter_name',this.value,false)">
              </div>
              <div class="wk-field">
                <label><span>实时市价自动分档（${esc(CATALOG.league_cn || "1.0")}）</span><span style="color:var(--gold)">1D ≈ ${Math.round(CATALOG.rates?.divine_to_exalted || 500)}E</span></label>
                <label class="wk-check" style="padding:7px 10px;border:1px solid var(--border);border-radius:7px;background:var(--bg-deep)">
                  <input type="checkbox" ${f.use_live_market ? "checked" : ""} onchange="PoE2Workshop.setFilterField('use_live_market',this.checked)">
                  <span>联动 poe.ninja 实时物价（T0 ${mt.t0_count || 0} / T1 ${mt.t1_count || 0} / T2 ${mt.t2_count || 0}）</span>
                </label>
              </div>
            </div>
            <div style="font-size:12px;color:var(--muted);margin:8px 0 6px">选择严格度预设（切换时自动匹配推荐引路石/宝石/金币门槛）：</div>
            <div class="wk-preset-grid">${strictHtml}</div>
            <div style="font-size:12px;color:var(--muted);margin:12px 0 6px">选择地面标签配色主题：</div>
            <div class="wk-theme-grid">${themeHtml}</div>
          </div>

          <!-- Card 2: 门槛微调 & 分级配色/自定义音效 -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">2. 掉落门槛与分级外观 / 语音微调</div>
              <span class="wk-tag">自定义音效需将 .wav 放入游戏过滤器同目录</span>
            </div>
            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>引路石最低显示阶位</span><strong class="mono-num" style="color:var(--gold-strong)" id="wk-lbl-ws">T${f.min_waystone_tier}</strong></label>
                <input type="range" min="1" max="16" value="${f.min_waystone_tier}" oninput="document.getElementById('wk-lbl-ws').textContent='T'+this.value;PoE2Workshop.setFilterField('min_waystone_tier',Number(this.value),false)">
              </div>
              <div class="wk-field">
                <label><span>未雕刻宝石最低等级</span><strong class="mono-num" style="color:var(--gold-strong)" id="wk-lbl-gem">Lv.${f.min_skill_gem_level}</strong></label>
                <input type="range" min="1" max="20" value="${f.min_skill_gem_level}" oninput="document.getElementById('wk-lbl-gem').textContent='Lv.'+this.value;PoE2Workshop.setFilterField('min_skill_gem_level',Number(this.value),false)">
              </div>
              <div class="wk-field">
                <label><span>专属底材最低物等</span><strong class="mono-num" style="color:var(--gold-strong)" id="wk-lbl-ilvl">iLvl ${f.min_base_ilvl}</strong></label>
                <input type="range" min="65" max="86" value="${f.min_base_ilvl}" oninput="document.getElementById('wk-lbl-ilvl').textContent='iLvl '+this.value;PoE2Workshop.setFilterField('min_base_ilvl',Number(this.value),false)">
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

          <!-- Card 3: BD 专属底材高亮（联动天赋构筑台） -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">3. 职业 / BD 专属做装底材高亮</div>
              <button class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.syncFromWorkbench()">⚡ 读取天赋构筑台当前职业</button>
            </div>
            <div class="wk-form-row">
              <div class="wk-field">
                <label><span>一键按职业流派高亮终局顶级底材</span></label>
                <select class="wk-select" onchange="PoE2Workshop.setFilterField('build_archetype',this.value)">${archOpts}</select>
              </div>
              <div class="wk-field">
                <label><span>从 1.0 全量 1,829 底材库搜索追加必捡底子</span></label>
                <input class="wk-input" placeholder="输入中文或英文底材名（如 双弦弓 / Dualstring / 法杖）…" value="${esc(BASE_SEARCH_Q)}" oninput="PoE2Workshop.searchBases(this.value)">
              </div>
            </div>
            <div id="wk-base-picker-results" class="wk-chip-list"></div>
            <div id="wk-base-selected-wrap" style="margin-top:10px"></div>
          </div>

          <!-- Card 4: 导入已有 .filter & 自定义置顶规则 -->
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">4. 导入已有 .filter 文件编辑 & 自定义置顶规则</div>
              <div style="display:flex;gap:6px;flex-wrap:wrap">
                <label class="btn" style="padding:4px 10px;font-size:12px;cursor:pointer">
                  📂 导入本地 .filter
                  <input type="file" accept=".filter,.txt" style="display:none" onchange="PoE2Workshop.importFilterFile(this)">
                </label>
                <button class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2Workshop.addCustomRule()">+ 新增置顶规则</button>
              </div>
            </div>
            <div class="wk-subdesc">支持上传你的 NeverSink / 一乐过滤或自定义 <code>.filter</code> 文件，解析后直接开关显示/隐藏、改备注与条件并合并导出。</div>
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
              <button class="btn btn-primary" style="padding:9px 12px" onclick="PoE2Workshop.exportFilter('zip')">📦 下载一键安装 ZIP（含 .bat）</button>
              <button class="btn btn-gold-outline" style="padding:9px 12px" onclick="PoE2Workshop.exportFilter('filter')">⬇ 仅下载 .filter 文件</button>
            </div>
            <div style="display:flex;gap:8px;margin-top:8px">
              <button class="btn" style="flex:1;padding:6px 10px" onclick="PoE2Workshop.copyFilterText()">📋 复制完整过滤代码</button>
              <button class="btn" style="padding:6px 10px" onclick="PoE2Workshop.toggleFilterCode()">查看源码</button>
            </div>
          </div>

          <div class="wk-card" id="wk-filter-code-card">
            <div class="wk-card-hdr">
              <div class="wk-card-title">实时生成的 .filter 规则预览</div>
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
    const v = String(val || "").trim();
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
    const picked = new Set(STATE.filter.highlight_bases || []);
    const q = BASE_SEARCH_Q.toLowerCase();
    const matches = q
      ? (CATALOG.bases || []).filter(b =>
          b.name_cn.toLowerCase().includes(q) || b.name_en.toLowerCase().includes(q) || b.category.toLowerCase().includes(q)
        ).slice(0, 18)
      : (CATALOG.bases || []).filter(b => b.req_level >= 72).slice(0, 12);

    resBox.innerHTML = matches.map(b => {
      const isSel = picked.has(b.name_en) || picked.has(b.name_cn);
      return `<button class="wk-chip ${isSel ? "selected" : ""}" onclick="PoE2Workshop.toggleHighlightBase('${esc(b.name_en)}')">
        <span>${esc(b.name_cn)}</span><span style="color:var(--dim);font-size:11px">${esc(b.name_en)} · ${esc(b.category)}</span>
      </button>`;
    }).join("") || `<span style="font-size:12px;color:var(--dim)">没有匹配的底材</span>`;

    const selList = STATE.filter.highlight_bases || [];
    selBox.innerHTML = selList.length
      ? `<div style="font-size:11.5px;color:var(--muted);margin-bottom:4px">已手工追加的专属底材 (${selList.length})：</div><div class="wk-chip-list">` +
        selList.map(nm => `<button class="wk-chip selected" onclick="PoE2Workshop.toggleHighlightBase('${esc(nm)}')">${esc(nm)} <span class="wk-x">×</span></button>`).join("") +
        `</div>`
      : `<div style="font-size:11.5px;color:var(--dim)">提示：上方选定职业流派后会自动高亮该职业全套终局顶级底材，也可在此额外点选任意单件底材。</div>`;
  }

  function toggleHighlightBase(nameEn) {
    const arr = STATE.filter.highlight_bases || [];
    const idx = arr.indexOf(nameEn);
    if (idx >= 0) arr.splice(idx, 1);
    else arr.push(nameEn);
    STATE.filter.highlight_bases = arr;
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
      renderCustomRules();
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
            <option value="Show" ${r.action === "Show" ? "selected" : ""}>Show</option>
            <option value="Hide" ${r.action === "Hide" ? "selected" : ""}>Hide</option>
          </select>
          <input class="wk-input" style="flex:1;min-width:150px;padding:4px 8px;font-size:12px" value="${esc(r.comment || "")}" placeholder="规则备注" onchange="PoE2Workshop.updateRule(${idx},'comment',this.value)">
          <input class="wk-input" style="width:120px;padding:4px 8px;font-size:11.5px" value="${esc(r.custom_sound || "")}" placeholder="自定义 .wav" onchange="PoE2Workshop.updateRule(${idx},'custom_sound',this.value)">
          <button class="btn" style="padding:3px 8px;font-size:11.5px;color:#F5A3AA" onclick="PoE2Workshop.deleteRule(${idx})">删除</button>
        </div>
        <textarea class="wk-textarea" rows="2" style="font-family:var(--font-mono);font-size:11.5px" placeholder="每行一条 PoE2 条件，如 BaseType &quot;Divine Orb&quot;" onchange="PoE2Workshop.updateRuleConds(${idx},this.value)">${esc((r.conditions || []).join("\n"))}</textarea>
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

  async function refreshFilterPreview() {
    try {
      const res = await fetch("/api/workshop/filter/preview", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(STATE.filter),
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
               onclick="PoE2Workshop.playDropSound('${esc(d.tier)}')"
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
      stats.textContent = `${res.line_count || 0} 行 · 专属底材 ${(res.build_bases || []).length} 种 · 市价 T0:${ms.t0 || 0} / T1:${ms.t1 || 0}`;
    }
    if (code) code.textContent = res.filter_text || "";
  }

  function toggleFilterCode() {
    const el = document.getElementById("wk-filter-code");
    if (!el) return;
    el.style.maxHeight = el.style.maxHeight === "520px" ? "240px" : "520px";
  }

  function exportFilter(format) {
    downloadPost("/api/workshop/filter/export", Object.assign({}, STATE.filter, { format }), format === "zip" ? "PoE2Lab_Filter.zip" : "PoE2Lab.filter");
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

            <div class="wk-export-card">
              <div style="display:flex;justify-content:space-between;align-items:center">
                <strong>客户端汉化定制补丁包 (.zip · 配开源 LibGGPK3)</strong>
                <span class="wk-tag wk-tag-warn">客户端补丁 · 附风险说明</span>
              </div>
              <div style="font-size:12px;color:var(--muted)">导出你的自定义词典 (JSON/TSV) + 字体清单 + Steam(<code>Bundles2\\_.index.bin</code>) / 独立端(<code>Content.ggpk</code>) 配合开源 <code>PoeChinese3</code> 打补丁说明。</div>
              <button class="btn" onclick="PoE2Workshop.exportI18n('client_patch_zip')">📦 导出客户端汉化定制包 (.zip)</button>
            </div>

            <div class="wk-notice" style="margin-top:10px">
              <strong>安全提示：</strong>油猴脚本与 JSON 字典完全不修改游戏客户端，绝对零风险；客户端本体汉化工具需配合开源 <a href="https://github.com/aianlinb/LibGGPK3/releases" target="_blank" style="color:var(--gold-strong)">aianlinb/LibGGPK3</a>，理论上属于 GGG ToS 灰区且每次版本更新后需重打，请务必先备份。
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
      `<button class="wk-chip selected" onclick="PoE2Workshop.removeI18nOverride('${esc(k)}')">${esc(k)} → ${esc(v)} <span class="wk-x">×</span></button>`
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
      `<button class="wk-chip" onclick="PoE2Workshop.pickSampleForOverride('${esc(x.en)}','${esc(x.slang)}')" title="点击填入上方自定义编辑">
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
                <select class="wk-select" onchange="PoE2Workshop.setIniVal('sound_channel_count',this.value)">
                  <option value="low" ${curIniVals.sound_channel_count === "low" ? "selected" : ""}>低 (Low · 最稳帧)</option>
                  <option value="medium" ${curIniVals.sound_channel_count === "medium" ? "selected" : ""}>中 (Medium)</option>
                  <option value="high" ${curIniVals.sound_channel_count === "high" ? "selected" : ""}>高 (High)</option>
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
              <label class="wk-check"><input type="checkbox" ${curIniVals.vsync === "false" ? "checked" : ""} onchange="PoE2Workshop.setIniVal('vsync',this.checked?'false':'true')"><span>关闭垂直同步 (减输入延迟)</span></label>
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
          <div class="wk-ai-md">${renderSimpleMd(res.ai_reply)}</div>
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

  function copyRaw(text, label) { copyText(text, label); }

  window.PoE2Workshop = {
    ensureInit,
    switchTab,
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
    copyRaw,
  };
})();
