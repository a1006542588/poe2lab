/* ==========================================================================
   流放实验室 · 社区分享广场 (window.PoE2Community)
   覆盖 6 大分享类型：国服物价表 / 补丁配置 / 掉落过滤 / BD 构筑 / 引路石正则 / 伤害公式
   ========================================================================== */
(function (global) {
  "use strict";

  const TIP_COLLAPSED_KEY = "poe2lab_comm_tip_collapsed";
  const WORKSHOP_LS_KEY = "poe2lab_workshop_state_v1";
  const FORMULA_LS_KEY = "p2f_tree_formula_state_v1";

  const DISCLAIMER_DEFAULT = {
    title: "社区共建小贴士",
    text: "这里是流放者们自由交流、互相抄作业的公开分享广场～ 每一份物价表、补丁配置、掉落过滤与 BD 都由热心玩家结合自己的游戏环境整理。由于版本变动与个人流派差异，导入后建议先自己实测确认一下效果再放心刷图哦！如果你发现某个方案有明显错误、失效或影响体验，欢迎随时点「纠错反馈」提醒大家；若同一分享收到的异常反馈较多，管理员会先帮它暂时下架整理，让广场始终保持好用、靠谱。",
  };

  const CATEGORIES = [
    { key: "", label: "全部", icon: "" },
    { key: "cn_prices", label: "国服物价表", icon: "💱" },
    { key: "patch_config", label: "补丁配置", icon: "🎨" },
    { key: "loot_filter", label: "掉落过滤", icon: "🎯" },
    { key: "build", label: "BD 构筑", icon: "⚔️" },
    { key: "waystone_regex", label: "引路石正则", icon: "🔍" },
    { key: "damage_formula", label: "伤害公式", icon: "🧮" },
  ];

  const CATEGORY_MAP = Object.fromEntries(CATEGORIES.filter(c => c.key).map(c => [c.key, c]));

  const REALM_OPTIONS = [
    { key: "cn", label: "国服 CN" },
    { key: "global", label: "国际服" },
    { key: "both", label: "双服通用" },
  ];

  const REALM_LABELS = {
    cn: "国服 CN",
    global: "国际服",
    both: "双服通用",
  };

  const REPORT_REASONS = [
    { code: "outdated_price", label: "物价已过时或偏差较大" },
    { code: "broken_config", label: "补丁或过滤报错失效" },
    { code: "misleading_build", label: "BD/公式存在误导或无法复现" },
    { code: "spam_abuse", label: "垃圾广告或无关内容" },
    { code: "other", label: "其他问题" },
  ];

  const BADGE_LABEL_MAP = {
    pioneer: "先驱建言人",
    cocreator: "流放共创者",
    bug_hunter: "Bug 猎手",
    catalyst: "热心助力官",
    patch_partner: "补丁共建者",
    founder: "创世元老",
    patron: "星火赞助人",
    guide_master: "构筑宗师",
  };

  const SENSITIVE_KEYS = new Set([
    "poesessid",
    "cn_poesessid",
    "global_poesessid",
    "auth_token",
    "password",
    "api_key",
    "cookie",
  ]);

  const STATE = {
    mounted: false,
    loadedOnce: false,
    loading: false,
    items: [],
    total: 0,
    page: 1,
    limit: 24,
    disclaimer: { ...DISCLAIMER_DEFAULT },
    tipCollapsed: readTipCollapsed(),
    filters: {
      category: "",
      realm: "",
      sort: "hot",
      q: "",
      mine: false,
    },
    activeShare: null,
    publish: {
      category: "cn_prices",
      realm: "cn",
      submitting: false,
    },
    report: {
      shareCode: "",
      shareTitle: "",
      reasonCode: "outdated_price",
      submitting: false,
    },
  };

  let _searchTimer = null;

  /* ---------- 基础工具 ---------- */
  function readTipCollapsed() {
    try {
      return localStorage.getItem(TIP_COLLAPSED_KEY) === "1";
    } catch (_) {
      return false;
    }
  }

  function getCurrentUser() {
    try {
      if (typeof CURRENT_USER !== "undefined" && CURRENT_USER) return CURRENT_USER;
    } catch (_) {}
    return global.CURRENT_USER || null;
  }

  function eHtml(s) {
    if (typeof global.escHtml === "function") return global.escHtml(s);
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function eAttr(s) {
    if (typeof global.escAttr === "function") return global.escAttr(s);
    return eHtml(s);
  }

  function toast(msg) {
    if (typeof global.showToast === "function") {
      global.showToast(msg);
      return;
    }
    if (global.PoE2Workshop && typeof global.PoE2Workshop.toast === "function") {
      global.PoE2Workshop.toast(msg);
      return;
    }
    let el = document.getElementById("cm-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "cm-toast";
      Object.assign(el.style, {
        position: "fixed",
        right: "20px",
        bottom: "20px",
        zIndex: "10090",
        padding: "9px 15px",
        borderRadius: "8px",
        background: "#1C1820",
        border: "1px solid var(--gold)",
        color: "var(--gold-strong)",
        fontSize: "13px",
        fontWeight: "600",
        boxShadow: "0 12px 28px rgba(4,3,6,0.72)",
      });
      document.body.appendChild(el);
    }
    el.textContent = String(msg || "");
    el.style.display = "block";
    clearTimeout(el._timer);
    el._timer = setTimeout(() => { el.style.display = "none"; }, 2800);
  }

  async function copyText(text, okMsg) {
    const val = String(text ?? "");
    if (!val) return false;
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(val);
        toast(okMsg || "已复制到剪贴板");
        return true;
      }
    } catch (_) {}
    try {
      const ta = document.createElement("textarea");
      ta.value = val;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      toast(okMsg || "已复制到剪贴板");
      return true;
    } catch (_) {
      toast("复制失败，请手动选中复制");
      return false;
    }
  }

  function formatRelTime(iso) {
    if (!iso) return "";
    const ts = Date.parse(String(iso).replace(" ", "T"));
    if (!Number.isFinite(ts)) return String(iso).slice(0, 10);
    const diff = Math.max(0, Math.floor((Date.now() - ts) / 1000));
    if (diff < 60) return "刚刚";
    if (diff < 3600) return `${Math.floor(diff / 60)} 分钟前`;
    if (diff < 86400) return `${Math.floor(diff / 3600)} 小时前`;
    if (diff < 86400 * 30) return `${Math.floor(diff / 86400)} 天前`;
    return String(iso).slice(0, 10);
  }

  function stripSensitive(obj) {
    if (Array.isArray(obj)) return obj.map(stripSensitive);
    if (obj && typeof obj === "object") {
      const out = {};
      for (const [k, v] of Object.entries(obj)) {
        if (SENSITIVE_KEYS.has(String(k).trim().toLowerCase())) continue;
        out[k] = stripSensitive(v);
      }
      return out;
    }
    return obj;
  }

  function parsePayload(raw) {
    if (!raw) return {};
    if (typeof raw === "object") return raw;
    try {
      const parsed = JSON.parse(String(raw));
      return parsed && typeof parsed === "object" ? parsed : { text: String(raw) };
    } catch (_) {
      return { text: String(raw) };
    }
  }

  function normalizeTags(tags) {
    if (Array.isArray(tags)) return tags.map(t => String(t || "").trim()).filter(Boolean).slice(0, 8);
    if (typeof tags === "string") {
      return tags.split(/[,，、\s]+/).map(t => t.trim()).filter(Boolean).slice(0, 8);
    }
    return [];
  }

  function isOwnerOf(s) {
    if (!s) return false;
    if (s.is_owner === true) return true;
    const u = getCurrentUser();
    if (!u) return false;
    if (s.user_id != null && u.id != null && Number(s.user_id) === Number(u.id)) return true;
    const aName = String(s.author_name || s.username || "").trim();
    return Boolean(aName && u.username && aName === u.username);
  }

  function renderAuthorBadge(s) {
    const code = String(s?.author_badge || s?.badge_code || s?.equipped_badge || "").trim();
    const label = String(
      s?.author_badge_label ||
      s?.badge_label ||
      s?.equipped_badge_label ||
      (global.PoE2Badges && code ? global.PoE2Badges.labelOf(code) : "") ||
      BADGE_LABEL_MAP[code] ||
      ""
    ).trim();
    if (!code && !label) return "";
    const icon = String(
      s?.author_badge_icon ||
      s?.badge_icon ||
      s?.equipped_badge_icon ||
      (global.PoE2Badges && code ? global.PoE2Badges.iconUrl(code) : "") ||
      (code ? `/static/badges/${encodeURIComponent(code)}.png` : "")
    ).trim();
    const safeIc = /^(\/static\/|https?:\/\/)/i.test(icon) ? icon : "";
    return `<span class="cm-author-badge" title="${eAttr("流放实验室共创勋章：" + (label || code))}">
      ${safeIc ? `<img src="${eAttr(safeIc)}" alt="" loading="lazy" onerror="this.style.display='none'" />` : ""}
      <span>${eHtml(label || code)}</span>
    </span>`;
  }

  function extractCnPriceEntries(payload) {
    const p = parsePayload(payload);
    let src = p;
    if (p.custom_prices && typeof p.custom_prices === "object" && p.custom_prices.cn && typeof p.custom_prices.cn === "object") {
      src = p.custom_prices.cn;
    } else if (p.cn && typeof p.cn === "object") {
      src = p.cn;
    }
    let divineEx = Number(src.de_rate || src.divine_ex || src.divine_to_exalted || src.d_to_e || p.de_rate || p.divine_ex || 0);
    const dcRate = Number(src.dc_rate || src.divine_to_chaos || p.dc_rate || 0);
    const globalMult = Number(src.global_mult ?? p.global_mult ?? 1.0) || 1.0;
    const categoryMults = (src.category_mults && typeof src.category_mults === "object") ? src.category_mults : {};
    const entries = [];
    const pushItem = (rawKey, val, note) => {
      const k = String(rawKey || "").trim();
      if (!k) return;
      if (val && typeof val === "object") {
        const displayName = String(val.name_cn || val.name || k).trim();
        const nameEn = String(val.name_en || (/^[\x00-\x7F]+$/.test(k) ? k : "")).trim();
        const nameCn = String(val.name_cn || (!/^[\x00-\x7F]+$/.test(k) ? k : "")).trim();
        const price = val.value ?? val.price ?? val.exalted ?? val.ex ?? val.divine ?? "";
        const unit = String(val.unit || (val.divine != null && val.ex == null && val.exalted == null ? "D" : "E")).toUpperCase();
        entries.push({
          key: k,
          name: displayName,
          name_cn: nameCn,
          name_en: nameEn,
          price: String(price),
          unit,
          note: String(val.note || val.category || note || ""),
        });
        if (!divineEx && /神圣石|Divine/i.test(displayName + " " + k) && Number(price) > 0 && /^E|崇高/i.test(unit)) {
          divineEx = Number(price);
        }
      } else {
        const s = String(val ?? "").trim();
        const m = /^([\d.]+)\s*([A-Za-z\u4e00-\u9fa5/%]*)$/.exec(s);
        const numStr = m ? m[1] : s;
        const unit = (m && m[2] ? m[2] : "E").toUpperCase();
        const isAscii = /^[\x00-\x7F]+$/.test(k);
        entries.push({
          key: k,
          name: k,
          name_cn: isAscii ? "" : k,
          name_en: isAscii ? k : "",
          price: numStr,
          unit,
          note: String(note || ""),
        });
        if (!divineEx && /神圣石|Divine/i.test(k) && Number(numStr) > 0 && /^E|崇高/i.test(unit)) {
          divineEx = Number(numStr);
        }
      }
    };

    if (Array.isArray(src.items)) {
      src.items.forEach(it => {
        if (it && typeof it === "object") pushItem(it.key || it.name || it.item, it, it.note);
      });
    } else if (src.items && typeof src.items === "object") {
      Object.entries(src.items).forEach(([k, v]) => pushItem(k, v, ""));
    } else {
      const mapObj =
        (src.prices && typeof src.prices === "object" && !Array.isArray(src.prices) && src.prices) ||
        null;
      if (mapObj) {
        Object.entries(mapObj).forEach(([k, v]) => pushItem(k, v, ""));
      } else {
        const skip = new Set(["enabled", "de_rate", "dc_rate", "global_mult", "category_mults", "divine_ex", "divine_to_exalted", "d_to_e", "note", "notes", "source", "updated_at", "realm", "league", "text"]);
        Object.entries(src).forEach(([k, v]) => {
          if (skip.has(k) || typeof v === "boolean") return;
          pushItem(k, v, "");
        });
      }
    }
    return { divineEx, dcRate, globalMult, categoryMults, entries };
  }

  function extractRegexList(payload) {
    const p = parsePayload(payload);
    const list = [];
    const seen = new Set();
    const pushReg = (name, pattern, desc) => {
      const pat = String(pattern || "").trim();
      if (!pat || seen.has(pat)) return;
      seen.add(pat);
      list.push({ name: String(name || `正则方案 #${list.length + 1}`), pattern: pat, desc: String(desc || "") });
    };
    const walkArr = (arr) => {
      arr.forEach((r, i) => {
        if (typeof r === "string") pushReg(`正则方案 #${i + 1}`, r, "");
        else if (r && typeof r === "object") {
          pushReg(r.name || r.title || `正则方案 #${i + 1}`, r.pattern || r.regex || r.text || r.value, r.desc || r.note);
        }
      });
    };
    if (Array.isArray(p.presets)) walkArr(p.presets);
    else if (p.presets && typeof p.presets === "object") {
      Object.entries(p.presets).forEach(([k, v]) => {
        if (typeof v === "string") pushReg(k, v, "");
        else if (v && typeof v === "object") pushReg(v.name || k, v.pattern || v.regex || v.text, v.desc || v.note);
      });
    }
    if (Array.isArray(p.regexes)) walkArr(p.regexes);
    if (Array.isArray(p.items)) walkArr(p.items);
    if (p.pattern || p.regex) {
      pushReg(p.name || "引路石筛选正则", p.pattern || p.regex, p.note || "");
    }
    if (p.avoid_regex) pushReg("避坑词缀正则", p.avoid_regex, "高亮/排除致命词缀");
    if (p.want_regex) pushReg("淘金收益正则", p.want_regex, "快速筛出高收益引路石");
    if (!list.length && typeof p.text === "string" && p.text.trim()) {
      p.text.split(/\r?\n/).map(s => s.trim()).filter(Boolean).forEach((line, idx) => {
        const parts = line.split("::");
        if (parts.length >= 2) {
          pushReg(parts[0].trim(), parts.slice(1).join("::").trim(), "");
        } else {
          pushReg(`正则 #${idx + 1}`, line, "");
        }
      });
    }
    return list;
  }

  function buildSmartMetaPills(s) {
    const pills = [];
    const cat = s.category || "";
    const meta = (s.meta && typeof s.meta === "object") ? s.meta : {};
    const p = parsePayload(s.payload || s.payload_preview || meta);

    if (Array.isArray(s.highlights)) {
      s.highlights.slice(0, 3).forEach(h => { if (h) pills.push(String(h)); });
    }
    if (Array.isArray(meta.highlights)) {
      meta.highlights.slice(0, 3).forEach(h => { if (h && !pills.includes(String(h))) pills.push(String(h)); });
    }

    if (cat === "cn_prices") {
      const { divineEx, entries } = extractCnPriceEntries(p);
      const dVal = Number(meta.de_rate || meta.divine_ex || divineEx || 0);
      const cnt = Number(meta.item_count || meta.prices_count || entries.length || 0);
      if (dVal > 0 && cnt > 0) pills.push(`1D=${dVal}E · 改价 ${cnt} 项`);
      else if (dVal > 0) pills.push(`1D=${dVal}E`);
      else if (cnt > 0) pills.push(`改价 ${cnt} 项`);
      if (Number(meta.cat_mult_count || 0) > 0) pills.push(`分类倍率 ${meta.cat_mult_count} 类`);
    } else if (cat === "loot_filter") {
      const fc = (p.filter_config && typeof p.filter_config === "object") ? p.filter_config : p;
      const strict = meta.strictness ?? fc.strictness;
      if (strict != null && strict !== "") pills.push(`严格度 L${strict}`);
      const fp = meta.font_preset || fc.font_size_cfg?.preset || fc.unid_tier_rules?._font_size_cfg?.preset;
      if (fp === "elder") pills.push("老人护眼大框");
      else if (fp === "comfort") pills.push("舒适大字号");
      const rCnt = Number(meta.custom_rule_count ?? (Array.isArray(fc.custom_rules) ? fc.custom_rules.length : 0));
      if (rCnt > 0) pills.push(`自定义规则 ${rCnt} 条`);
      if (fc.compat_price_patch) pills.push("显价补丁兼容");
    } else if (cat === "patch_config") {
      const opts = p.price_patch_options || p.patch_options || p.overlay_prefs || p;
      if (meta.currency_preset) pills.push(`显价档位 ${String(meta.currency_preset).toUpperCase()}`);
      if (meta.has_custom_rules) pills.push("含自定义高亮规则");
      if (meta.icon_style) pills.push(`图标 ${meta.icon_style}`);
      if (opts.enable_danger_red || opts.danger_red) pills.push("致命词缀染红");
      if (opts.elder_font || opts.font_scale > 1.1 || opts.font_preset === "elder") pills.push("老人护眼大框");
    } else if (cat === "waystone_regex") {
      const regs = extractRegexList(p);
      const cnt = Number(meta.preset_count || meta.regex_count || regs.length || 0);
      if (cnt > 0) pills.push(`正则 ${cnt} 套`);
      const rLen = Number(meta.regex_len || regs[0]?.pattern?.length || 0);
      if (rLen > 0) pills.push(`${rLen} 字符`);
    } else if (cat === "build") {
      const asc = meta.ascendancy_name || meta.class_name || p.ascendancy_name || p.ascendancy || p.class_name;
      const skill = meta.main_skill || p.main_skill || p.skill_name;
      if (asc) pills.push(String(asc));
      if (skill) pills.push(String(skill));
      if (meta.has_pob || p.pob_code || p.pob_url) pills.push("含 PoB2 导出码");
    } else if (cat === "damage_formula") {
      const sk = meta.skill_name || p.skill_name;
      const bCnt = Number(meta.bucket_count || (Array.isArray(p.buckets) ? p.buckets.length : 0));
      if (sk) pills.push(String(sk));
      if (bCnt > 0) pills.push(`${bCnt} 个乘区`);
      if (meta.damage_type || p.damage_type) pills.push(String(meta.damage_type || p.damage_type));
    }

    return pills.slice(0, 3);
  }

  /* ---------- Dialog Light-Dismiss Fallback ---------- */
  function attachDialogFallback(dlg) {
    if (!dlg || dlg._cmFallbackBound) return;
    dlg._cmFallbackBound = true;
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      const isOutside = (ev) => {
        const r = dlg.getBoundingClientRect();
        return ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom;
      };
      let downOutside = false;
      dlg.addEventListener("pointerdown", (ev) => { downOutside = isOutside(ev); });
      dlg.addEventListener("pointerup", (ev) => {
        if (downOutside && isOutside(ev)) dlg.close();
        downOutside = false;
      });
    }
  }

  /* ---------- 挂载 DOM 结构 ---------- */
  function mount() {
    const root = document.getElementById("ws-community");
    if (!root) return;
    if (STATE.mounted && root.querySelector(".cm-shell")) return;
    STATE.mounted = true;

    root.innerHTML = `
      <div class="cm-shell">
        <header class="cm-header">
          <div class="cm-header-text">
            <div class="cm-title-row">
              <h1 class="cm-title">社区分享广场</h1>
              <span class="cm-total-pill mono-num" id="cm-total-pill">加载中…</span>
            </div>
            <p class="cm-subtitle">物价表 · 补丁配置 · 掉落过滤 · BD 构筑 · 引路石正则 · 伤害公式</p>
          </div>
          <div class="cm-header-actions">
            <button type="button" class="btn cm-btn-mine" id="cm-btn-mine" onclick="PoE2Community.toggleMine()">
              <svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>
              <span>我的分享</span>
            </button>
            <button type="button" class="btn btn-primary cm-btn-publish" onclick="PoE2Community.openPublishModal()">
              <svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>
              <span>发布我的分享</span>
            </button>
          </div>
        </header>

        <section class="cm-tip-banner ${STATE.tipCollapsed ? "is-collapsed" : ""}" id="cm-tip-banner" aria-label="社区共建小贴士">
          <div class="cm-tip-head">
            <div class="cm-tip-title-wrap">
              <span class="cm-tip-icon" aria-hidden="true">✨</span>
              <span class="cm-tip-title" id="cm-tip-title">${eHtml(STATE.disclaimer.title)}</span>
              <span class="cm-tip-collapsed-hint" id="cm-tip-collapsed-hint" ${STATE.tipCollapsed ? "" : "hidden"}>导入后建议先自测核对，遇错可点「纠错反馈」</span>
            </div>
            <button type="button" class="cm-tip-toggle-btn" id="cm-tip-toggle-btn" onclick="PoE2Community.toggleTipBanner()">
              ${STATE.tipCollapsed ? "展开小贴士" : "我知道了"}
            </button>
          </div>
          <p class="cm-tip-body" id="cm-tip-body">${eHtml(STATE.disclaimer.text)}</p>
        </section>

        <section class="cm-filters" aria-label="分享筛选与搜索">
          <div class="cm-cat-pills" id="cm-cat-pills" role="tablist" aria-label="分享分类">
            ${CATEGORIES.map(c => `
              <button type="button" class="cm-cat-pill ${STATE.filters.category === c.key ? "active" : ""}"
                data-cat="${eAttr(c.key)}" role="tab" aria-selected="${STATE.filters.category === c.key ? "true" : "false"}"
                onclick="PoE2Community.setCategory('${eAttr(c.key)}')">
                ${c.icon ? `<span aria-hidden="true">${c.icon}</span>` : ""}<span>${eHtml(c.label)}</span>
              </button>`).join("")}
          </div>

          <div class="cm-controls-row">
            <div class="cm-controls-left">
              <select id="cm-realm-sel" class="cm-select" aria-label="区服筛选" onchange="PoE2Community.setRealm(this.value)">
                <option value="">全部服区</option>
                <option value="cn">国服 CN</option>
                <option value="global">国际服</option>
              </select>
              <select id="cm-sort-sel" class="cm-select" aria-label="排序方式" onchange="PoE2Community.setSort(this.value)">
                <option value="hot">🔥 精选热门</option>
                <option value="latest">🕒 最新发布</option>
                <option value="imports">📥 导入最多</option>
              </select>
            </div>

            <div class="cm-controls-right">
              <div class="cm-search-wrap">
                <svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
                <input id="cm-search-input" class="cm-search-input" type="search"
                  placeholder="搜索标题、标签、作者或关键词…"
                  oninput="PoE2Community.onSearchInput(this.value)"
                  onkeydown="if(event.key==='Enter'){event.preventDefault();PoE2Community.runSearchNow();}" />
              </div>
              <form class="cm-code-jump" onsubmit="PoE2Community.jumpByCode(event)">
                <input id="cm-code-input" class="cm-code-input" type="text" maxlength="20"
                  placeholder="P2L-XXXXXX" aria-label="输入分享码直达" autocomplete="off" spellcheck="false" />
                <button type="submit" class="cm-code-btn">直达</button>
              </form>
            </div>
          </div>
        </section>

        <section class="cm-grid" id="cm-grid" aria-live="polite">
          <div class="cm-empty"><div>正在加载社区分享广场…</div></div>
        </section>

        <div class="cm-pager" id="cm-pager" style="display:none">
          <span class="mono-num" id="cm-pager-info">共 0 条分享</span>
          <div style="display:flex;gap:8px;align-items:center">
            <button type="button" class="btn" id="cm-prev-btn" style="padding:4px 12px;font-size:12px" onclick="PoE2Community.changePage(-1)">上一页</button>
            <button type="button" class="btn" id="cm-next-btn" style="padding:4px 12px;font-size:12px" onclick="PoE2Community.changePage(1)">下一页</button>
          </div>
        </div>
      </div>
    `;

    ensureDialogs();
  }

  function ensureDialogs() {
    if (!document.getElementById("cm-detail-dialog")) {
      const dlg = document.createElement("dialog");
      dlg.id = "cm-detail-dialog";
      dlg.className = "cm-dialog";
      dlg.setAttribute("closedby", "any");
      dlg.setAttribute("aria-labelledby", "cm-det-title");
      dlg.innerHTML = `
        <div class="cm-dlg-hdr">
          <div class="cm-dlg-title-block">
            <div class="cm-card-badges" id="cm-det-badges"></div>
            <h1 class="cm-dlg-title" id="cm-det-title">加载分享详情…</h1>
          </div>
          <button type="button" class="btn btn-icon" aria-label="关闭详情" onclick="PoE2Community.closeDetailModal()">
            <svg class="ic" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div class="cm-dlg-body" id="cm-det-body"></div>
        <div class="cm-dlg-ftr" id="cm-det-ftr"></div>
      `;
      document.body.appendChild(dlg);
      attachDialogFallback(dlg);
    }

    if (!document.getElementById("cm-publish-dialog")) {
      const dlg = document.createElement("dialog");
      dlg.id = "cm-publish-dialog";
      dlg.className = "cm-dialog";
      dlg.setAttribute("closedby", "any");
      dlg.setAttribute("aria-labelledby", "cm-pub-title");
      dlg.innerHTML = `
        <div class="cm-dlg-hdr">
          <div class="cm-dlg-title-block">
            <h1 class="cm-dlg-title" id="cm-pub-title">发布我的社区分享</h1>
            <span class="cm-form-hint">一键生成 P2L-XXXXXX 分享码，网页端与桌面助手均可直接导入抄作业</span>
          </div>
          <button type="button" class="btn btn-icon" aria-label="关闭发布窗口" onclick="PoE2Community.closePublishModal()">
            <svg class="ic" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <form class="cm-dlg-body" id="cm-pub-form" onsubmit="PoE2Community.submitPublish(event)">
          <div class="cm-field">
            <label>选择分享类型</label>
            <div class="cm-chip-group" id="cm-pub-cats"></div>
          </div>

          <div class="cm-field-row2">
            <div class="cm-field">
              <label>适用服区</label>
              <div class="cm-chip-group" id="cm-pub-realms"></div>
            </div>
            <div class="cm-field">
              <label for="cm-pub-ver">适用版本</label>
              <input id="cm-pub-ver" type="text" value="1.0" maxlength="20" placeholder="例如 1.0" />
            </div>
          </div>

          <div class="cm-field">
            <div class="cm-field-hdr">
              <label for="cm-pub-title-inp">分享标题</label>
              <span class="mono-num cm-form-hint" id="cm-pub-title-cnt">0 / 80</span>
            </div>
            <input id="cm-pub-title-inp" type="text" maxlength="80" autocomplete="off"
              placeholder="例如：国服 1.0 实时手动校准物价表（1D=185E，已校 28 项热门通货）"
              oninput="PoE2Community.updatePublishCounters()" />
          </div>

          <div class="cm-field">
            <div class="cm-field-hdr">
              <label for="cm-pub-summary">简介与使用说明</label>
              <span class="mono-num cm-form-hint" id="cm-pub-summary-cnt">0 / 400</span>
            </div>
            <textarea id="cm-pub-summary" rows="3" maxlength="400"
              placeholder="简要说明适用流派、校准时间或注意事项，方便其他流放者快速判断…"
              oninput="PoE2Community.updatePublishCounters()"></textarea>
          </div>

          <div class="cm-field">
            <label for="cm-pub-tags">标签（选填，用逗号或空格分隔，最多 6 个）</label>
            <input id="cm-pub-tags" type="text" maxlength="100" placeholder="例如：国服物价, 1.0, 搬砖, 护眼大框" />
          </div>

          <div class="cm-field" id="cm-pub-payload-sec"></div>

          <label class="cm-ack-box">
            <input type="checkbox" id="cm-pub-ack" />
            <span>我已知悉社区为公开分享空间，不含个人 Cookie/POESESSID，并接受异常反馈较多时由管理员暂时下线整理。</span>
          </label>

          <div class="cm-form-err" id="cm-pub-err" role="alert"></div>
        </form>
        <div class="cm-dlg-ftr">
          <span class="cm-form-hint">系统会自动剔除 Cookie/POESESSID 等敏感字段</span>
          <div style="display:flex;gap:8px">
            <button type="button" class="btn" onclick="PoE2Community.closePublishModal()">取消</button>
            <button type="submit" form="cm-pub-form" class="btn btn-primary" id="cm-pub-submit-btn">发布到社区广场</button>
          </div>
        </div>
      `;
      document.body.appendChild(dlg);
      attachDialogFallback(dlg);
    }

    if (!document.getElementById("cm-report-dialog")) {
      const dlg = document.createElement("dialog");
      dlg.id = "cm-report-dialog";
      dlg.className = "cm-dialog cm-dialog-sm";
      dlg.setAttribute("closedby", "any");
      dlg.setAttribute("aria-labelledby", "cm-rep-title");
      dlg.innerHTML = `
        <div class="cm-dlg-hdr">
          <div class="cm-dlg-title-block">
            <h1 class="cm-dlg-title" id="cm-rep-title">纠错反馈</h1>
            <span class="cm-form-hint" id="cm-rep-sub">发现数据过时或配置异常？帮大家一起提醒核实</span>
          </div>
          <button type="button" class="btn btn-icon" aria-label="关闭纠错窗口" onclick="PoE2Community.closeReportModal()">
            <svg class="ic" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <form class="cm-dlg-body" id="cm-rep-form" onsubmit="PoE2Community.submitReport(event)">
          <div class="cm-field">
            <label>选择异常类型</label>
            <div class="cm-chip-group" id="cm-rep-reasons" role="radiogroup" aria-label="纠错类型"></div>
          </div>
          <div class="cm-field">
            <label for="cm-rep-detail">详细说明（选填，建议补充具体报错或当前参考值）</label>
            <textarea id="cm-rep-detail" rows="4" maxlength="500" placeholder="例如：神圣石今天已经涨到 210E 了；或第 18 行过滤规则在国服会报错…"></textarea>
          </div>
          <div class="cm-form-err" id="cm-rep-err" role="alert"></div>
        </form>
        <div class="cm-dlg-ftr">
          <span class="cm-form-hint">同一分享异常反馈较多时会自动预警并交由管理员核实</span>
          <div style="display:flex;gap:8px">
            <button type="button" class="btn" onclick="PoE2Community.closeReportModal()">取消</button>
            <button type="submit" form="cm-rep-form" class="btn btn-primary" id="cm-rep-submit-btn">提交纠错反馈</button>
          </div>
        </div>
      `;
      document.body.appendChild(dlg);
      attachDialogFallback(dlg);
    }
  }

  /* ---------- 小贴士折叠 ---------- */
  function toggleTipBanner() {
    STATE.tipCollapsed = !STATE.tipCollapsed;
    try {
      localStorage.setItem(TIP_COLLAPSED_KEY, STATE.tipCollapsed ? "1" : "0");
    } catch (_) {}
    const banner = document.getElementById("cm-tip-banner");
    const btn = document.getElementById("cm-tip-toggle-btn");
    const hint = document.getElementById("cm-tip-collapsed-hint");
    if (banner) banner.classList.toggle("is-collapsed", STATE.tipCollapsed);
    if (btn) btn.textContent = STATE.tipCollapsed ? "展开小贴士" : "我知道了";
    if (hint) hint.hidden = !STATE.tipCollapsed;
  }

  /* ---------- 筛选控制 ---------- */
  function setCategory(cat) {
    STATE.filters.category = cat || "";
    STATE.page = 1;
    document.querySelectorAll("#cm-cat-pills .cm-cat-pill").forEach(btn => {
      const act = btn.dataset.cat === STATE.filters.category;
      btn.classList.toggle("active", act);
      btn.setAttribute("aria-selected", act ? "true" : "false");
    });
    loadShares();
  }

  function setRealm(realm) {
    STATE.filters.realm = realm || "";
    STATE.page = 1;
    loadShares();
  }

  function setSort(sort) {
    STATE.filters.sort = sort || "hot";
    STATE.page = 1;
    loadShares();
  }

  function toggleMine() {
    if (!STATE.filters.mine && !getCurrentUser()) {
      toast("请先登录后查看「我的分享」");
      if (typeof global.openAuthModal === "function") global.openAuthModal("login");
      return;
    }
    STATE.filters.mine = !STATE.filters.mine;
    STATE.page = 1;
    const btn = document.getElementById("cm-btn-mine");
    if (btn) btn.classList.toggle("active", STATE.filters.mine);
    loadShares();
  }

  function onSearchInput(val) {
    STATE.filters.q = String(val || "").trim();
    clearTimeout(_searchTimer);
    _searchTimer = setTimeout(() => {
      STATE.page = 1;
      loadShares();
    }, 280);
  }

  function runSearchNow() {
    clearTimeout(_searchTimer);
    const val = (document.getElementById("cm-search-input")?.value || "").trim();
    STATE.filters.q = val;
    if (/^P2L-[A-Z0-9]{4,14}$/i.test(val)) {
      openDetailModal(val.toUpperCase());
      return;
    }
    STATE.page = 1;
    loadShares();
  }

  function filterByTag(tag) {
    const inp = document.getElementById("cm-search-input");
    if (inp) inp.value = tag;
    STATE.filters.q = tag;
    STATE.page = 1;
    loadShares();
  }

  function jumpByCode(ev) {
    if (ev) ev.preventDefault();
    const inp = document.getElementById("cm-code-input");
    const code = String(inp?.value || "").trim().toUpperCase();
    if (!code) {
      toast("请输入分享码，例如 P2L-XXXXXX");
      inp?.focus();
      return;
    }
    openDetailModal(code);
  }

  function changePage(delta) {
    const totalPages = Math.max(1, Math.ceil(STATE.total / STATE.limit));
    const next = Math.max(1, Math.min(totalPages, STATE.page + delta));
    if (next === STATE.page) return;
    STATE.page = next;
    loadShares();
    const ws = document.getElementById("ws-community");
    if (ws) ws.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ---------- 拉取列表 ---------- */
  async function loadShares() {
    mount();
    STATE.loading = true;
    const grid = document.getElementById("cm-grid");
    if (grid && !STATE.items.length) {
      grid.innerHTML = `<div class="cm-empty"><div>正在加载社区分享…</div></div>`;
    }

    const params = new URLSearchParams({
      category: STATE.filters.category,
      realm: STATE.filters.realm,
      sort: STATE.filters.sort,
      q: STATE.filters.q,
      mine: STATE.filters.mine ? "1" : "0",
      page: String(STATE.page),
      limit: String(STATE.limit),
    });

    try {
      const resp = await fetch("/api/community/shares?" + params.toString());
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) {
        throw new Error(data.detail || data.error || `请求失败 (${resp.status})`);
      }
      STATE.loadedOnce = true;
      STATE.items = Array.isArray(data.items) ? data.items : [];
      STATE.total = Number(data.total ?? STATE.items.length);
      STATE.page = Number(data.page ?? STATE.page);
      STATE.limit = Number(data.limit ?? STATE.limit);

      if (data.disclaimer && (data.disclaimer.title || data.disclaimer.text)) {
        STATE.disclaimer = {
          title: data.disclaimer.title || DISCLAIMER_DEFAULT.title,
          text: data.disclaimer.text || DISCLAIMER_DEFAULT.text,
        };
        const tEl = document.getElementById("cm-tip-title");
        const bEl = document.getElementById("cm-tip-body");
        if (tEl) tEl.textContent = STATE.disclaimer.title;
        if (bEl) bEl.textContent = STATE.disclaimer.text;
      }

      renderGrid();
    } catch (e) {
      if (grid) {
        grid.innerHTML = `
          <div class="cm-empty">
            <div class="cm-empty-title">加载社区分享失败</div>
            <div>${eHtml(e.message || "网络异常，请稍后重试")}</div>
            <button type="button" class="btn btn-gold-outline" onclick="PoE2Community.loadShares()">重新加载</button>
          </div>`;
      }
    } finally {
      STATE.loading = false;
    }
  }

  function renderGrid() {
    const grid = document.getElementById("cm-grid");
    const pill = document.getElementById("cm-total-pill");
    const pager = document.getElementById("cm-pager");
    if (!grid) return;

    if (pill) {
      pill.textContent = STATE.filters.mine ? `我的分享 ${STATE.total} 份` : `共 ${STATE.total} 份公开分享`;
    }

    if (!STATE.items.length) {
      grid.innerHTML = `
        <div class="cm-empty">
          <div class="cm-empty-title">${STATE.filters.mine ? "你还没有发布过社区分享" : "当前筛选条件下暂无分享"}</div>
          <div>${STATE.filters.mine ? "把你的国服物价校准表、补丁配置、过滤方案或 BD 分享出来，帮更多流放者省心刷图～" : "换个分类或关键词试试，或者成为第一位发布这类方案的流放者！"}</div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;margin-top:4px">
            ${(STATE.filters.category || STATE.filters.realm || STATE.filters.q || STATE.filters.mine)
              ? `<button type="button" class="btn" onclick="PoE2Community.resetFilters()">清空筛选</button>` : ""}
            <button type="button" class="btn btn-primary" onclick="PoE2Community.openPublishModal()">+ 发布我的分享</button>
          </div>
        </div>`;
      if (pager) pager.style.display = "none";
      return;
    }

    grid.innerHTML = STATE.items.map(renderShareCard).join("");

    if (pager) {
      const totalPages = Math.max(1, Math.ceil(STATE.total / STATE.limit));
      pager.style.display = totalPages > 1 || STATE.total > 0 ? "flex" : "none";
      const info = document.getElementById("cm-pager-info");
      if (info) info.textContent = `共 ${STATE.total} 份分享 · 第 ${STATE.page} / ${totalPages} 页`;
      const prevBtn = document.getElementById("cm-prev-btn");
      const nextBtn = document.getElementById("cm-next-btn");
      if (prevBtn) prevBtn.disabled = STATE.page <= 1;
      if (nextBtn) nextBtn.disabled = STATE.page >= totalPages;
    }
  }

  function resetFilters() {
    STATE.filters = { category: "", realm: "", sort: "hot", q: "", mine: false };
    STATE.page = 1;
    const rSel = document.getElementById("cm-realm-sel");
    const sSel = document.getElementById("cm-sort-sel");
    const qInp = document.getElementById("cm-search-input");
    const mBtn = document.getElementById("cm-btn-mine");
    if (rSel) rSel.value = "";
    if (sSel) sSel.value = "hot";
    if (qInp) qInp.value = "";
    if (mBtn) mBtn.classList.remove("active");
    document.querySelectorAll("#cm-cat-pills .cm-cat-pill").forEach(btn => {
      const act = btn.dataset.cat === "";
      btn.classList.toggle("active", act);
      btn.setAttribute("aria-selected", act ? "true" : "false");
    });
    loadShares();
  }

  function renderShareCard(s) {
    const code = String(s.share_code || "");
    const catObj = CATEGORY_MAP[s.category] || { key: s.category || "other", label: s.category || "分享", icon: "📦" };
    const realm = s.realm || "both";
    const realmLabel = REALM_LABELS[realm] || "双服通用";
    const status = String(s.status || "active");
    const likes = Number(s.likes_count ?? s.like_count ?? 0);
    const imports = Number(s.imports_count ?? s.import_count ?? 0);
    const liked = Boolean(s.liked_by_me || s.liked || s.is_liked || s.has_liked);
    const isOwner = isOwnerOf(s);
    const tags = normalizeTags(s.tags);
    const metaPills = buildSmartMetaPills(s);
    const authorName = String(s.author_name || s.username || "流放者");
    const takedownReason = String(s.takedown_reason || s.moderation_reason || "收到较多异常反馈，已由管理员暂时下线整理，请修正后重新发布。");

    const cardCls = [
      "cm-card",
      s.is_pinned ? "is-pinned" : "",
      status === "warning" ? "is-warning" : "",
      status === "taken_down" ? "is-taken-down" : "",
    ].filter(Boolean).join(" ");

    return `
      <article class="${cardCls}" data-code="${eAttr(code)}">
        <div class="cm-card-top">
          <div class="cm-card-badges">
            <span class="cm-cat-badge cat-${eAttr(catObj.key)}">${catObj.icon} ${eHtml(catObj.label)}</span>
            <span class="cm-realm-badge realm-${eAttr(realm)}">${eHtml(realmLabel)}</span>
            ${s.game_version ? `<span class="cm-realm-badge mono-num">v${eHtml(s.game_version)}</span>` : ""}
            ${s.is_pinned ? `<span class="cm-flag-pill is-pin">📌 置顶</span>` : ""}
            ${s.is_featured ? `<span class="cm-flag-pill is-feat">⭐ 精选</span>` : ""}
          </div>
          <button type="button" class="cm-code-chip" title="点击复制分享码（支持桌面助手与网页直达）"
            onclick="PoE2Community.copyShareCode('${eAttr(code)}', event)">
            ${eHtml(code)}
          </button>
        </div>

        ${status === "warning" ? `
          <div class="cm-warn-strip" role="status">
            <span>⚠️ 近期有玩家反馈异常，导入后请先核对自测</span>
          </div>` : ""}

        ${status === "taken_down" ? `
          <div class="cm-takedown-box" role="status">
            <div class="cm-takedown-title">⛔ 该分享当前已由管理员暂时下线（仅作者自己可见）</div>
            <div>管理员下线说明: ${eHtml(takedownReason)}</div>
          </div>` : ""}

        <h2 class="cm-card-title" onclick="PoE2Community.openDetailModal('${eAttr(code)}')">${eHtml(s.title || "未命名分享")}</h2>

        ${s.summary ? `<p class="cm-card-summary">${eHtml(s.summary)}</p>` : ""}

        ${metaPills.length ? `
          <div class="cm-meta-pills">
            ${metaPills.map(m => `<span class="cm-meta-pill mono-num">${eHtml(m)}</span>`).join("")}
          </div>` : ""}

        ${tags.length ? `
          <div class="cm-tags-row">
            ${tags.map(t => `<button type="button" class="cm-tag-chip" onclick="PoE2Community.filterByTag('${eAttr(t)}')">#${eHtml(t)}</button>`).join("")}
          </div>` : ""}

        <div class="cm-author-row">
          <div class="cm-author-left">
            <span class="cm-author-name">${eHtml(authorName)}</span>
            ${renderAuthorBadge(s)}
          </div>
          <span class="mono-num" title="${eAttr(s.created_at || "")}">${eHtml(formatRelTime(s.created_at))}</span>
        </div>

        <div class="cm-card-actions">
          <button type="button" class="cm-act-btn ${liked ? "is-liked" : ""}" id="cm-like-btn-${eAttr(code)}"
            onclick="PoE2Community.toggleLike('${eAttr(code)}')" title="点赞支持作者">
            <span>👍</span><span class="mono-num">${likes}</span>
          </button>
          <button type="button" class="cm-act-btn" onclick="PoE2Community.openDetailModal('${eAttr(code)}')">
            👁 详情
          </button>
          <button type="button" class="cm-act-btn is-import" onclick="PoE2Community.quickImportFromCard('${eAttr(code)}')"
            title="一键导入或复制分享码">
            📥 导入 <span class="mono-num">(${imports})</span>
          </button>
          <button type="button" class="cm-act-btn is-report" onclick="PoE2Community.openReportModal('${eAttr(code)}')"
            title="发现数据过时或配置失效？点此纠错反馈">
            🚩
          </button>
          ${isOwner ? `
            <button type="button" class="cm-act-btn is-del" onclick="PoE2Community.deleteShare('${eAttr(code)}')" title="删除我的分享">
              删除
            </button>` : ""}
        </div>
      </article>
    `;
  }

  function copyShareCode(code, ev) {
    if (ev) ev.stopPropagation();
    copyText(code, `已复制分享码 ${code}（可在网页或桌面助手直接粘贴导入）`);
  }

  /* ---------- 点赞 / 删除 ---------- */
  async function toggleLike(code) {
    if (!getCurrentUser()) {
      toast("登录后即可点赞收藏优质分享～");
      if (typeof global.openAuthModal === "function") global.openAuthModal("login");
      return;
    }
    try {
      const resp = await fetch(`/api/community/shares/${encodeURIComponent(code)}/like`, { method: "POST" });
      const data = await resp.json().catch(() => ({}));
      if (resp.status === 401) {
        toast("请先登录后再点赞");
        if (typeof global.openAuthModal === "function") global.openAuthModal("login");
        return;
      }
      if (!resp.ok || data.ok === false) throw new Error(data.detail || data.error || "操作失败");
      const item = STATE.items.find(x => x.share_code === code);
      if (item) {
        item.liked = Boolean(data.liked);
        item.liked_by_me = Boolean(data.liked);
        item.is_liked = Boolean(data.liked);
        item.likes_count = Number(data.likes_count ?? item.likes_count ?? 0);
      }
      if (STATE.activeShare && STATE.activeShare.share_code === code) {
        STATE.activeShare.liked = Boolean(data.liked);
        STATE.activeShare.liked_by_me = Boolean(data.liked);
        STATE.activeShare.likes_count = Number(data.likes_count ?? STATE.activeShare.likes_count ?? 0);
        renderDetailModal(STATE.activeShare);
      }
      renderGrid();
      if (global.PoE2FX && data.liked) global.PoE2FX.playSound("tink");
    } catch (e) {
      toast("点赞失败：" + (e.message || e));
    }
  }

  async function deleteShare(code) {
    if (!window.confirm(`确定要删除分享 ${code} 吗？删除后无法恢复。`)) return;
    try {
      const resp = await fetch(`/api/community/shares/${encodeURIComponent(code)}`, { method: "DELETE" });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) throw new Error(data.detail || data.error || "删除失败");
      toast(`已删除分享 ${code}`);
      closeDetailModal();
      STATE.items = STATE.items.filter(x => x.share_code !== code);
      STATE.total = Math.max(0, STATE.total - 1);
      renderGrid();
    } catch (e) {
      toast("删除失败：" + (e.message || e));
    }
  }

  /* ---------- 详情弹窗 & 分类预览 ---------- */
  async function openDetailModal(code) {
    mount();
    ensureDialogs();
    const dlg = document.getElementById("cm-detail-dialog");
    const titleEl = document.getElementById("cm-det-title");
    const badgesEl = document.getElementById("cm-det-badges");
    const bodyEl = document.getElementById("cm-det-body");
    const ftrEl = document.getElementById("cm-det-ftr");
    if (!dlg) return;

    if (badgesEl) badgesEl.innerHTML = `<span class="cm-code-chip">${eHtml(code)}</span>`;
    if (titleEl) titleEl.textContent = `正在加载 ${code}…`;
    if (bodyEl) bodyEl.innerHTML = `<div style="padding:26px;text-align:center;color:var(--muted)">正在获取完整分享配置与预览…</div>`;
    if (ftrEl) ftrEl.innerHTML = "";
    if (!dlg.open) dlg.showModal();

    try {
      const resp = await fetch(`/api/community/shares/${encodeURIComponent(code)}`);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false || !data.share) {
        throw new Error(data.detail || data.error || `未找到分享码 ${code}`);
      }
      STATE.activeShare = data.share;
      renderDetailModal(data.share);
    } catch (e) {
      if (titleEl) titleEl.textContent = "无法打开该分享";
      if (bodyEl) {
        bodyEl.innerHTML = `<div style="padding:20px;text-align:center;color:#F5A3AA">${eHtml(e.message || "分享不存在或已下线")}</div>`;
      }
      if (ftrEl) {
        ftrEl.innerHTML = `<span></span><button type="button" class="btn" onclick="PoE2Community.closeDetailModal()">关闭</button>`;
      }
    }
  }

  function closeDetailModal() {
    const dlg = document.getElementById("cm-detail-dialog");
    if (dlg && dlg.open) dlg.close();
  }

  function renderDetailModal(s) {
    const code = String(s.share_code || "");
    const catObj = CATEGORY_MAP[s.category] || { key: s.category || "other", label: s.category || "分享", icon: "📦" };
    const realm = s.realm || "both";
    const realmLabel = REALM_LABELS[realm] || "双服通用";
    const status = String(s.status || "active");
    const likes = Number(s.likes_count ?? s.like_count ?? 0);
    const imports = Number(s.imports_count ?? s.import_count ?? 0);
    const liked = Boolean(s.liked_by_me || s.liked || s.is_liked || s.has_liked);
    const isOwner = isOwnerOf(s);
    const tags = normalizeTags(s.tags);
    const authorName = String(s.author_name || s.username || "流放者");
    const shareUrl = `${location.origin}/?community=${encodeURIComponent(code)}`;

    const badgesEl = document.getElementById("cm-det-badges");
    const titleEl = document.getElementById("cm-det-title");
    const bodyEl = document.getElementById("cm-det-body");
    const ftrEl = document.getElementById("cm-det-ftr");

    if (badgesEl) {
      badgesEl.innerHTML = `
        <span class="cm-cat-badge cat-${eAttr(catObj.key)}">${catObj.icon} ${eHtml(catObj.label)}</span>
        <span class="cm-realm-badge realm-${eAttr(realm)}">${eHtml(realmLabel)}</span>
        ${s.game_version ? `<span class="cm-realm-badge mono-num">PoE2 ${eHtml(s.game_version)}</span>` : ""}
        ${s.is_pinned ? `<span class="cm-flag-pill is-pin">📌 置顶</span>` : ""}
        ${s.is_featured ? `<span class="cm-flag-pill is-feat">⭐ 精选</span>` : ""}
        <button type="button" class="cm-code-chip" onclick="PoE2Community.copyShareCode('${eAttr(code)}', event)">${eHtml(code)} · 复制码</button>
      `;
    }
    if (titleEl) titleEl.textContent = s.title || "未命名分享";

    const importSectionHtml = renderImportActionBox(s);
    const previewHtml = renderPayloadPreview(s);

    if (bodyEl) {
      bodyEl.innerHTML = `
        ${status === "warning" ? `
          <div class="cm-warn-strip">⚠️ 近期有玩家反馈异常，导入后请先在自己的游戏环境核对自测。</div>` : ""}
        ${status === "taken_down" ? `
          <div class="cm-takedown-box">
            <div class="cm-takedown-title">⛔ 该分享已被管理员暂时下线</div>
            <div>管理员下线说明: ${eHtml(s.takedown_reason || s.moderation_reason || "收到较多异常反馈，请修正后重新发布")}</div>
          </div>` : ""}

        <div class="cm-author-row" style="border-top:none;padding-top:0">
          <div class="cm-author-left">
            <span class="cm-author-name">${eHtml(authorName)}</span>
            ${renderAuthorBadge(s)}
            <span>· 发布于 ${eHtml(formatRelTime(s.created_at))}</span>
          </div>
          <div class="mono-num" style="display:flex;gap:12px;color:var(--muted)">
            <span>👍 ${likes} 赞</span>
            <span>📥 ${imports} 次导入</span>
          </div>
        </div>

        ${s.summary ? `<div style="font-size:13.5px;color:var(--text);line-height:1.65">${eHtml(s.summary)}</div>` : ""}

        ${tags.length ? `
          <div class="cm-tags-row">
            ${tags.map(t => `<span class="cm-tag-chip" style="cursor:default">#${eHtml(t)}</span>`).join("")}
          </div>` : ""}

        ${importSectionHtml}

        ${previewHtml}

        <div class="cm-detail-reminder">
          💡 小贴士：由于版本更新与个人流派环境不同，导入后请先在本地或藏身处实测确认效果；如发现过时或报错，点下方「纠错反馈」提醒大家哦！
        </div>
      `;
    }

    if (ftrEl) {
      ftrEl.innerHTML = `
        <div style="display:flex;gap:7px;flex-wrap:wrap;align-items:center">
          <button type="button" class="cm-act-btn ${liked ? "is-liked" : ""}" onclick="PoE2Community.toggleLike('${eAttr(code)}')">
            👍 ${liked ? "已赞" : "点赞"} <span class="mono-num">(${likes})</span>
          </button>
          <button type="button" class="cm-act-btn" onclick="PoE2Community.copyShareLink('${eAttr(shareUrl)}')">
            🔗 复制分享链接
          </button>
          <button type="button" class="cm-act-btn is-report" onclick="PoE2Community.openReportModal('${eAttr(code)}')">
            🚩 纠错反馈
          </button>
          ${isOwner ? `<button type="button" class="cm-act-btn is-del" onclick="PoE2Community.deleteShare('${eAttr(code)}')">🗑️ 删除分享</button>` : ""}
        </div>
        <button type="button" class="btn" onclick="PoE2Community.closeDetailModal()">关闭</button>
      `;
    }
  }

  function renderImportActionBox(s) {
    const code = String(s.share_code || "");
    const cat = s.category || "";
    const logged = Boolean(getCurrentUser());

    if (cat === "loot_filter") {
      return `
        <div class="cm-import-box">
          <div class="cm-import-actions">
            <button type="button" class="btn btn-primary" onclick="PoE2Community.executeImport('${eAttr(code)}', 'web_filter')">
              🎯 一键导入网页过滤工坊 (Filter Pro)
            </button>
            <button type="button" class="btn btn-gold-outline" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_code')">
              📋 复制分享码 ${eHtml(code)}（桌面助手直导）
            </button>
          </div>
          <div class="cm-import-hint">导入后将直接载入「实用工坊 → 掉落过滤 Pro」，可直接微调规则、预览地面光柱或导出 .filter 文件。</div>
        </div>`;
    }
    if (cat === "cn_prices") {
      return `
        <div class="cm-import-box">
          <div class="cm-import-actions">
            <button type="button" class="btn btn-primary" onclick="PoE2Community.executeImport('${eAttr(code)}', 'vault_cn_prices')">
              ☁️ ${logged ? "一键同步到我的云端物价（网页+桌面双端生效）" : "登录后同步到云端物价（双端生效）"}
            </button>
            <button type="button" class="btn btn-gold-outline" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_code')">
              📋 复制分享码 ${eHtml(code)}
            </button>
            <button type="button" class="btn" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_text')">
              📄 复制物价清单
            </button>
          </div>
          <div class="cm-import-hint">同步后会写入账号云端保险库 <code>custom_prices.cn</code>，打开桌面悬浮助手点击同步或粘贴 <code>${eHtml(code)}</code> 即可在游戏内实时显价。</div>
        </div>`;
    }
    if (cat === "waystone_regex") {
      return `
        <div class="cm-import-box">
          <div class="cm-import-actions">
            <button type="button" class="btn btn-primary" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_regex')">
              🔍 一键复制主引路石正则（直接粘贴游戏搜索框）
            </button>
            <button type="button" class="btn btn-gold-outline" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_code')">
              📋 复制分享码 ${eHtml(code)}（桌面助手可用）
            </button>
          </div>
          <div class="cm-import-hint">复制后直接切回游戏仓库/背包搜索框按 Ctrl+V 粘贴，即可秒筛避坑或高收益引路石；下方可逐条单独复制。</div>
        </div>`;
    }
    if (cat === "patch_config") {
      return `
        <div class="cm-import-box">
          <div class="cm-import-actions">
            <button type="button" class="btn btn-primary" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_code')">
              📋 一键复制分享码 ${eHtml(code)}
            </button>
            ${logged ? `<button type="button" class="btn btn-gold-outline" onclick="PoE2Community.executeImport('${eAttr(code)}', 'vault_patch_config')">☁️ 同步补丁偏好至云端</button>` : ""}
          </div>
          <div class="cm-import-hint">💡 在桌面助手「社区分享」粘贴此码或直接点击导入即可一键写入游戏。</div>
        </div>`;
    }
    if (cat === "damage_formula") {
      return `
        <div class="cm-import-box">
          <div class="cm-import-actions">
            <button type="button" class="btn btn-primary" onclick="PoE2Community.executeImport('${eAttr(code)}', 'tree_formula')">
              🧮 一键载入天赋树公式沙盒
            </button>
            <button type="button" class="btn btn-gold-outline" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_code')">
              📋 复制分享码 ${eHtml(code)}
            </button>
          </div>
          <div class="cm-import-hint">载入后将跳转「天赋构筑台」并自动打开自定义伤害乘区公式沙盒，实时联动你点亮的天赋数值！</div>
        </div>`;
    }
    // build & fallback
    const p = parsePayload(s.payload);
    const hasPob = Boolean(p.pob_code || p.pob_url);
    return `
      <div class="cm-import-box">
        <div class="cm-import-actions">
          ${hasPob ? `
            <button type="button" class="btn btn-primary" onclick="PoE2Community.executeImport('${eAttr(code)}', 'open_tree_pob')">
              🌳 导入天赋构筑台 (PoB2)
            </button>` : `
            <button type="button" class="btn btn-primary" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_text')">
              📋 复制构筑攻略内容
            </button>`}
          <button type="button" class="btn btn-gold-outline" onclick="PoE2Community.executeImport('${eAttr(code)}', 'copy_code')">
            📋 复制分享码 ${eHtml(code)}
          </button>
          <button type="button" class="btn" onclick="PoE2Community.closeDetailModal();switchWorkspace('tree')">
            打开天赋构筑台 →
          </button>
        </div>
        <div class="cm-import-hint">支持直接复制 PoB2 代码/攻略，或跳转「天赋构筑台」边看攻略边点亮盘面。</div>
      </div>`;
  }

  function renderPayloadPreview(s) {
    const cat = s.category || "";
    const p = parsePayload(s.payload);

    if (cat === "cn_prices") {
      const { divineEx, entries } = extractCnPriceEntries(p);
      return `
        <div class="cm-preview-panel">
          <div class="cm-preview-hdr">
            <span>💱 国服物价明细（共 ${entries.length} 项）</span>
            ${divineEx > 0 ? `<span class="cm-total-pill mono-num">1 神圣石 = ${eHtml(divineEx)} 崇高石</span>` : ""}
          </div>
          ${entries.length ? `
            <div class="cm-price-table-wrap">
              <table class="cm-price-table">
                <thead><tr><th>通货 / 物品</th><th>参考价格</th><th>备注</th></tr></thead>
                <tbody>
                  ${entries.slice(0, 150).map(r => `
                    <tr>
                      <td style="font-weight:500;color:var(--text)">${eHtml(r.name)}</td>
                      <td class="mono-num" style="color:var(--gold-strong);font-weight:600">${eHtml(r.price)} ${eHtml(r.unit)}</td>
                      <td style="color:var(--muted)">${eHtml(r.note || "—")}</td>
                    </tr>`).join("")}
                </tbody>
              </table>
            </div>` : `<pre class="cm-pre-json">${eHtml(JSON.stringify(p, null, 2))}</pre>`}
        </div>`;
    }

    if (cat === "waystone_regex") {
      const list = extractRegexList(p);
      return `
        <div class="cm-preview-panel">
          <div class="cm-preview-hdr"><span>🔍 引路石正则列表（共 ${list.length} 套）</span></div>
          ${list.length ? list.map((r, i) => `
            <div class="cm-regex-card">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
                <strong style="font-size:13px;color:var(--text)">${eHtml(r.name)}</strong>
                <div style="display:flex;align-items:center;gap:8px">
                  <span class="mono-num" style="font-size:11.5px;color:${r.pattern.length <= 250 ? "var(--ok)" : "#F8D489"}">${r.pattern.length} / 250 字符</span>
                  <button type="button" class="btn btn-gold-outline" style="padding:2px 9px;font-size:11.5px"
                    onclick="PoE2Community.copyRegexIndex(${i})">复制此正则</button>
                </div>
              </div>
              ${r.desc ? `<div style="font-size:12px;color:var(--muted)">${eHtml(r.desc)}</div>` : ""}
              <pre class="cm-regex-code">${eHtml(r.pattern)}</pre>
            </div>`).join("") : `<pre class="cm-pre-json">${eHtml(JSON.stringify(p, null, 2))}</pre>`}
        </div>`;
    }

    if (cat === "loot_filter") {
      const fc = (p.filter_config && typeof p.filter_config === "object") ? p.filter_config : p;
      const fs = fc.font_size_cfg || fc.unid_tier_rules?._font_size_cfg;
      const fsText = fs ? (fs.label || (fs.preset === "elder" ? "老人护眼超大框" : fs.preset === "comfort" ? "舒适加大" : "标准原尺寸")) : "标准原尺寸";
      const kvs = [
        ["方案名称", fc.filter_name || s.title || "自定义过滤"],
        ["严格度", fc.strictness != null ? `L${fc.strictness}` : "默认"],
        ["语系", fc.server_lang === "cn_zh" ? "国服简体中文" : (fc.server_lang === "global_en" ? "国际服英文" : (fc.server_lang || "默认"))],
        ["视觉主题", fc.theme || "sanctum_gold"],
        ["字号护眼方案", fsText],
        ["显价补丁防冲突", fc.compat_price_patch ? "已开启" : "关闭"],
        ["引路石最低阶数", fc.min_waystone_tier != null ? `T${fc.min_waystone_tier}+` : "默认"],
        ["自定义规则数", `${Array.isArray(fc.custom_rules) ? fc.custom_rules.length : 0} 条`],
      ];
      return `
        <div class="cm-preview-panel">
          <div class="cm-preview-hdr"><span>🎯 掉落过滤核心参数</span></div>
          <div class="cm-kv-grid">
            ${kvs.map(([k, v]) => `<div class="cm-kv-item"><span class="cm-kv-k">${eHtml(k)}</span><span class="cm-kv-v mono-num">${eHtml(v)}</span></div>`).join("")}
          </div>
          <details>
            <summary style="cursor:pointer;font-size:12px;color:var(--muted)">展开完整配置 JSON 预览</summary>
            <pre class="cm-pre-json" style="margin-top:8px">${eHtml(JSON.stringify(fc, null, 2).slice(0, 8000))}</pre>
          </details>
        </div>`;
    }

    if (cat === "patch_config") {
      const entries = Object.entries(p).filter(([, v]) => v !== null && v !== undefined && v !== "");
      const renderVal = (v) => {
        if (typeof v === "boolean") return v ? "✅ 开启" : "⬜ 关闭";
        if (typeof v === "object") return Array.isArray(v) ? `${v.length} 项` : `${Object.keys(v).length} 项配置`;
        return String(v);
      };
      return `
        <div class="cm-preview-panel">
          <div class="cm-preview-hdr"><span>🎨 补丁配置亮点</span></div>
          ${entries.length ? `
            <div class="cm-kv-grid">
              ${entries.slice(0, 12).map(([k, v]) => `
                <div class="cm-kv-item">
                  <span class="cm-kv-k mono-num">${eHtml(k)}</span>
                  <span class="cm-kv-v">${eHtml(renderVal(v))}</span>
                </div>`).join("")}
            </div>` : ""}
          <details open>
            <summary style="cursor:pointer;font-size:12px;color:var(--muted)">配置 JSON 详情</summary>
            <pre class="cm-pre-json" style="margin-top:8px">${eHtml(JSON.stringify(p, null, 2).slice(0, 8000))}</pre>
          </details>
        </div>`;
    }

    if (cat === "damage_formula") {
      const buckets = Array.isArray(p.buckets) ? p.buckets : [];
      const modeLbl = { inc_pool: "加算池", more_each: "独立总增", factor_mul: "直接倍率", crit_bucket: "暴击期望" };
      return `
        <div class="cm-preview-panel">
          <div class="cm-preview-hdr">
            <span>🧮 伤害乘区公式结构</span>
            <span class="mono-num" style="color:var(--muted);font-weight:500">${eHtml(p.skill_name || "")} ${p.damage_type ? "· " + eHtml(p.damage_type) : ""}</span>
          </div>
          ${p.notes ? `<div style="font-size:12.5px;color:var(--muted);line-height:1.55">${eHtml(p.notes)}</div>` : ""}
          ${buckets.length ? buckets.map(b => `
            <div class="cm-formula-bucket">
              <div style="display:flex;align-items:center;justify-content:space-between;gap:8px">
                <strong style="font-size:13px;color:var(--gold-strong)">${eHtml(b.name || "乘区")}</strong>
                <span class="cm-realm-badge">${eHtml(modeLbl[b.mode] || b.mode || "乘区")}</span>
              </div>
              <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:3px">
                ${(b.terms || []).map(t => `
                  <span class="cm-meta-pill mono-num">${eHtml(t.label || t.stat_key || "项")}: ${eHtml(t.value ?? 0)}${eHtml(t.unit || "%")}</span>
                `).join("")}
              </div>
            </div>`).join("") : `<pre class="cm-pre-json">${eHtml(p.formula_text || p.text || JSON.stringify(p, null, 2))}</pre>`}
        </div>`;
    }

    // build
    const pob = String(p.pob_code || p.pob_url || "").trim();
    const mdText = String(p.guide_markdown || p.guide || p.content || p.notes || p.text || "").trim();
    const metaKvs = [
      p.ascendancy || p.class_name ? ["职业 / 升华", [p.class_name, p.ascendancy].filter(Boolean).join(" · ")] : null,
      p.main_skill ? ["核心技能", p.main_skill] : null,
      p.budget ? ["参考造价", p.budget] : null,
    ].filter(Boolean);

    return `
      <div class="cm-preview-panel">
        <div class="cm-preview-hdr"><span>⚔️ BD 构筑方案详情</span></div>
        ${metaKvs.length ? `
          <div class="cm-kv-grid">
            ${metaKvs.map(([k, v]) => `<div class="cm-kv-item"><span class="cm-kv-k">${eHtml(k)}</span><span class="cm-kv-v">${eHtml(v)}</span></div>`).join("")}
          </div>` : ""}
        ${pob ? `
          <div class="cm-regex-card">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
              <strong style="font-size:12.5px;color:var(--gold-strong)">PoB2 链接 / 导出码</strong>
              <button type="button" class="btn btn-gold-outline" style="padding:2px 9px;font-size:11.5px"
                onclick="PoE2Community.copyActivePob()">复制 PoB2</button>
            </div>
            <pre class="cm-regex-code" style="max-height:76px;overflow:auto">${eHtml(pob.slice(0, 420))}${pob.length > 420 ? "…" : ""}</pre>
          </div>` : ""}
        ${mdText ? `<div class="cm-build-md">${eHtml(mdText)}</div>` : (!pob ? `<pre class="cm-pre-json">${eHtml(JSON.stringify(p, null, 2))}</pre>` : "")}
      </div>`;
  }

  function copyShareLink(url) {
    copyText(url, "已复制社区分享直达链接");
  }

  function copyRegexIndex(idx) {
    if (!STATE.activeShare) return;
    const list = extractRegexList(STATE.activeShare.payload);
    if (list[idx]?.pattern) {
      copyText(list[idx].pattern, `已复制「${list[idx].name}」正则`);
    }
  }

  function copyActivePob() {
    if (!STATE.activeShare) return;
    const p = parsePayload(STATE.activeShare.payload);
    const pob = String(p.pob_code || p.pob_url || "").trim();
    if (pob) copyText(pob, "已复制 PoB2 构筑码");
  }

  /* ---------- 1-Click 真实导入动作 ---------- */
  async function recordImport(code) {
    const resp = await fetch(`/api/community/shares/${encodeURIComponent(code)}/import`, { method: "POST" });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok || data.ok === false) {
      throw new Error(data.detail || data.error || "获取分享数据失败");
    }
    let share = data.share || STATE.activeShare || STATE.items.find(x => x.share_code === code);
    if (share && !share.payload) {
      const detResp = await fetch(`/api/community/shares/${encodeURIComponent(code)}`);
      const detData = await detResp.json().catch(() => ({}));
      if (detResp.ok && detData.share) share = detData.share;
    }
    const nextCnt = Number(data.imports_count ?? share?.imports_count ?? 0);
    const localItem = STATE.items.find(x => x.share_code === code);
    if (localItem) localItem.imports_count = nextCnt;
    if (STATE.activeShare && STATE.activeShare.share_code === code) {
      STATE.activeShare.imports_count = nextCnt;
    }
    renderGrid();
    return share;
  }

  async function quickImportFromCard(code) {
    const item = STATE.items.find(x => x.share_code === code);
    const cat = item?.category || "";
    const defaultAction =
      cat === "loot_filter" ? "web_filter" :
      cat === "cn_prices" ? (getCurrentUser() ? "vault_cn_prices" : "open_detail") :
      cat === "waystone_regex" ? "copy_regex" :
      cat === "patch_config" ? "copy_code" :
      cat === "damage_formula" ? "tree_formula" : "open_detail";

    if (defaultAction === "open_detail") {
      openDetailModal(code);
      return;
    }
    await executeImport(code, defaultAction);
  }

  async function executeImport(code, mode) {
    try {
      const share = await recordImport(code);
      if (!share) throw new Error("未获取到分享内容");
      const payload = parsePayload(share.payload);

      if (mode === "copy_code") {
        const hint = share.category === "patch_config"
          ? `已复制分享码 ${code}！在桌面助手「社区分享」粘贴此码或直接点击导入即可一键写入游戏`
          : `已复制分享码 ${code}！在桌面助手或网页端粘贴即可导入`;
        await copyText(code, hint);
        return;
      }

      if (mode === "web_filter") {
        const fc = (payload.filter_config && typeof payload.filter_config === "object") ? payload.filter_config : payload;
        applyLootFilterToWeb(fc, share.title || code);
        closeDetailModal();
        return;
      }

      if (mode === "vault_cn_prices") {
        if (!getCurrentUser()) {
          toast("请先登录账号，即可将物价表一键同步至网页与桌面双端云端库！");
          if (typeof global.openAuthModal === "function") global.openAuthModal("login");
          return;
        }
        await syncCnPricesToVault(payload, share.title || code);
        return;
      }

      if (mode === "vault_patch_config") {
        if (!getCurrentUser()) {
          toast("请先登录账号后再同步云端配置");
          if (typeof global.openAuthModal === "function") global.openAuthModal("login");
          return;
        }
        await syncPatchConfigToVault(payload, share.title || code);
        return;
      }

      if (mode === "copy_regex") {
        const regs = extractRegexList(payload);
        if (!regs.length) {
          await copyText(code, `已复制分享码 ${code}`);
          return;
        }
        await copyText(regs[0].pattern, `已复制引路石正则（${regs[0].pattern.length} 字符），可直接粘贴进游戏搜索框！`);
        return;
      }

      if (mode === "tree_formula") {
        closeDetailModal();
        if (typeof global.switchWorkspace === "function") global.switchWorkspace("tree");
        setTimeout(() => {
          if (global.PoE2TreeFormula && typeof global.PoE2TreeFormula.loadFormulaObject === "function") {
            const fObj = Object.assign({ title: share.title || "社区伤害公式" }, payload);
            global.PoE2TreeFormula.loadFormulaObject(fObj, { isPreset: false });
            toast(`✅ 已将「${share.title || code}」载入天赋树公式沙盒！`);
          } else {
            copyText(JSON.stringify(payload, null, 2), "已复制公式数据，请在天赋构筑台打开公式沙盒查看");
          }
        }, 120);
        return;
      }

      if (mode === "open_tree_pob") {
        const pob = String(payload.pob_code || payload.pob_url || "").trim();
        closeDetailModal();
        if (typeof global.switchWorkspace === "function") global.switchWorkspace("tree");
        if (pob) {
          await copyText(pob, "已复制 PoB2 构筑码并跳转天赋构筑台");
          setTimeout(() => {
            if (typeof global.openPob2Modal === "function") {
              global.openPob2Modal(true);
              const inp = document.getElementById("pob2-input");
              if (inp) inp.value = pob;
            }
          }, 150);
        }
        return;
      }

      if (mode === "copy_text") {
        if (share.category === "cn_prices") {
          const { entries } = extractCnPriceEntries(payload);
          const txt = entries.map(e => `${e.name} = ${e.price}${e.unit}`).join("\n") || JSON.stringify(payload, null, 2);
          await copyText(txt, `已复制 ${entries.length} 条国服物价文本`);
        } else {
          const txt = String(payload.guide_markdown || payload.guide || payload.content || payload.text || JSON.stringify(payload, null, 2));
          await copyText(txt, "已复制分享正文内容");
        }
      }
    } catch (e) {
      toast("导入失败：" + (e.message || e));
    }
  }

  function applyLootFilterToWeb(fc, title) {
    const cleanFc = stripSensitive(fc || {});
    // 1. 同步写入 localStorage，确保即使 PoE2Workshop 尚未初始化也能立刻读取
    try {
      const raw = localStorage.getItem(WORKSHOP_LS_KEY);
      const st = raw ? JSON.parse(raw) : {};
      st.tab = "filter";
      st.filter = Object.assign({}, st.filter || {}, cleanFc);
      if (cleanFc.font_size_cfg && typeof cleanFc.font_size_cfg === "object") {
        st.filter.unid_tier_rules = Object.assign({}, st.filter.unid_tier_rules || {}, { _font_size_cfg: cleanFc.font_size_cfg });
      }
      localStorage.setItem(WORKSHOP_LS_KEY, JSON.stringify(st));
    } catch (_) {}

    // 2. 切换至实用工坊过滤页签，并同步更新已运行的 PoE2Workshop / PoE2FilterPro 实例
    if (typeof global.switchWorkspace === "function") {
      global.switchWorkspace("workshop", "filter");
    }
    setTimeout(() => {
      if (global.PoE2Workshop && typeof global.PoE2Workshop.setFilterField === "function") {
        const keys = Object.keys(cleanFc);
        keys.forEach((k, idx) => {
          global.PoE2Workshop.setFilterField(k, cleanFc[k], idx === keys.length - 1);
        });
      }
      if (global.PoE2FilterPro && typeof global.PoE2FilterPro.renderRoot === "function") {
        if (cleanFc.font_size_cfg?.preset && typeof global.PoE2FilterPro.applyFontSizePreset === "function") {
          global.PoE2FilterPro.applyFontSizePreset(cleanFc.font_size_cfg.preset);
        } else {
          global.PoE2FilterPro.renderRoot();
        }
      }
      toast(`✅ 已将「${title}」导入过滤工坊 Pro，建议在右侧沙盒测试后导出使用！`);
    }, 180);
  }

  async function syncCnPricesToVault(payload, title) {
    const { divineEx, dcRate, globalMult, categoryMults, entries } = extractCnPriceEntries(payload);
    const nowSec = Math.floor(Date.now() / 1000);
    const normUnit = (u) => {
      const s = String(u || "E").trim().toUpperCase();
      if (s === "D" || s === "DIV" || s === "DIVINE" || s.includes("神圣")) return "D";
      if (s === "C" || s === "CHAOS" || s.includes("混沌")) return "C";
      return "E";
    };
    const nextItems = {};
    entries.forEach(e => {
      const num = Number(e.price);
      if (!Number.isFinite(num) || num < 0 || e.price === "") return;
      const key = String(e.key || e.name || "").trim().slice(0, 120);
      if (!key) return;
      nextItems[key] = {
        value: num,
        unit: normUnit(e.unit),
        name_cn: e.name_cn || (!/^[\x00-\x7F]+$/.test(key) ? key : ""),
        name_en: e.name_en || (/^[\x00-\x7F]+$/.test(key) ? key : ""),
        custom: true,
        updated_at: nowSec,
      };
    });

    const getResp = await fetch("/api/desktop/vault");
    const getData = await getResp.json().catch(() => ({}));
    if (!getResp.ok || !getData.ok) throw new Error(getData.detail || "读取云端保险库失败");

    const curPrefs = (getData.vault && getData.vault.overlay_prefs && typeof getData.vault.overlay_prefs === "object")
      ? structuredClone(getData.vault.overlay_prefs)
      : {};
    if (!curPrefs.price_patch_options || typeof curPrefs.price_patch_options !== "object") {
      curPrefs.price_patch_options = {};
    }
    if (!curPrefs.price_patch_options.custom_prices || typeof curPrefs.price_patch_options.custom_prices !== "object") {
      curPrefs.price_patch_options.custom_prices = {};
    }
    const prevCn = (curPrefs.price_patch_options.custom_prices.cn && typeof curPrefs.price_patch_options.custom_prices.cn === "object")
      ? curPrefs.price_patch_options.custom_prices.cn
      : {};
    const prevItems = (prevCn.items && typeof prevCn.items === "object") ? prevCn.items : {};
    const prevCats = (prevCn.category_mults && typeof prevCn.category_mults === "object") ? prevCn.category_mults : {};

    curPrefs.price_patch_options.custom_prices.cn = {
      enabled: true,
      de_rate: divineEx > 1 ? divineEx : (Number(prevCn.de_rate || 0) || 0),
      dc_rate: dcRate > 1 ? dcRate : (Number(prevCn.dc_rate || 0) || 0),
      global_mult: globalMult !== 1.0 ? globalMult : (Number(prevCn.global_mult || 1.0) || 1.0),
      category_mults: Object.assign({}, prevCats, categoryMults),
      items: Object.assign({}, prevItems, nextItems),
      updated_at: nowSec,
    };

    const putResp = await fetch("/api/desktop/vault", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ overlay_prefs: curPrefs }),
    });
    const putData = await putResp.json().catch(() => ({}));
    if (!putResp.ok || !putData.ok) throw new Error(putData.detail || "写入云端保险库失败");

    toast(`☁️ 已将「${title}」（${Object.keys(nextItems).length} 项）同步至云端物价，网页与桌面助手即时生效！`);
    if (global.PoE2FX) global.PoE2FX.playSound("exalt");
  }

  async function syncPatchConfigToVault(payload, title) {
    const clean = stripSensitive(payload);
    const getResp = await fetch("/api/desktop/vault");
    const getData = await getResp.json().catch(() => ({}));
    if (!getResp.ok || !getData.ok) throw new Error(getData.detail || "读取云端保险库失败");

    const curPrefs = (getData.vault && getData.vault.overlay_prefs && typeof getData.vault.overlay_prefs === "object")
      ? structuredClone(getData.vault.overlay_prefs)
      : {};
    const merged = Object.assign({}, curPrefs, clean.overlay_prefs ? clean.overlay_prefs : { price_patch_options: Object.assign({}, curPrefs.price_patch_options || {}, clean) });

    const putResp = await fetch("/api/desktop/vault", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ overlay_prefs: merged }),
    });
    const putData = await putResp.json().catch(() => ({}));
    if (!putResp.ok || !putData.ok) throw new Error(putData.detail || "同步云端失败");

    toast(`☁️ 已将补丁配置「${title}」同步至云端！打开桌面助手即可一键应用进游戏`);
  }

  /* ---------- 发布分享弹窗 ---------- */
  function openPublishModal(defaultCat) {
    if (!getCurrentUser()) {
      toast("免费注册或登录后，即可把你的物价表、补丁或构筑分享给全体流放者！");
      if (typeof global.openAuthModal === "function") global.openAuthModal("login");
      return;
    }
    mount();
    ensureDialogs();

    const preferredCat = (defaultCat && CATEGORY_MAP[defaultCat])
      ? defaultCat
      : (STATE.filters.category || "cn_prices");
    STATE.publish.category = preferredCat;
    STATE.publish.realm = preferredCat === "cn_prices"
      ? "cn"
      : ((global.PoE2Realm && global.PoE2Realm.get() === "cn") ? "cn" : "both");
    STATE.publish.submitting = false;

    const titleInp = document.getElementById("cm-pub-title-inp");
    const sumInp = document.getElementById("cm-pub-summary");
    const tagsInp = document.getElementById("cm-pub-tags");
    const ackInp = document.getElementById("cm-pub-ack");
    const errEl = document.getElementById("cm-pub-err");
    if (titleInp) titleInp.value = "";
    if (sumInp) sumInp.value = "";
    if (tagsInp) tagsInp.value = "";
    if (ackInp) ackInp.checked = false;
    if (errEl) errEl.textContent = "";

    renderPublishChips();
    renderPublishPayloadSection();
    updatePublishCounters();

    const dlg = document.getElementById("cm-publish-dialog");
    if (dlg && !dlg.open) dlg.showModal();
    titleInp?.focus();
  }

  function closePublishModal() {
    const dlg = document.getElementById("cm-publish-dialog");
    if (dlg && dlg.open) dlg.close();
  }

  function setPublishCategory(cat) {
    if (!CATEGORY_MAP[cat]) return;
    STATE.publish.category = cat;
    if (cat === "cn_prices") STATE.publish.realm = "cn";
    renderPublishChips();
    renderPublishPayloadSection();
  }

  function setPublishRealm(realm) {
    STATE.publish.realm = realm;
    renderPublishChips();
  }

  function renderPublishChips() {
    const catHost = document.getElementById("cm-pub-cats");
    const realmHost = document.getElementById("cm-pub-realms");
    if (catHost) {
      catHost.innerHTML = CATEGORIES.filter(c => c.key).map(c => `
        <button type="button" class="cm-choice-chip ${STATE.publish.category === c.key ? "active" : ""}"
          onclick="PoE2Community.setPublishCategory('${eAttr(c.key)}')">
          <span>${c.icon}</span><span>${eHtml(c.label)}</span>
        </button>`).join("");
    }
    if (realmHost) {
      realmHost.innerHTML = REALM_OPTIONS.map(r => `
        <button type="button" class="cm-choice-chip ${STATE.publish.realm === r.key ? "active" : ""}"
          onclick="PoE2Community.setPublishRealm('${eAttr(r.key)}')">
          ${eHtml(r.label)}
        </button>`).join("");
    }
  }

  function updatePublishCounters() {
    const tLen = (document.getElementById("cm-pub-title-inp")?.value || "").length;
    const sLen = (document.getElementById("cm-pub-summary")?.value || "").length;
    const tCnt = document.getElementById("cm-pub-title-cnt");
    const sCnt = document.getElementById("cm-pub-summary-cnt");
    if (tCnt) tCnt.textContent = `${tLen} / 80`;
    if (sCnt) sCnt.textContent = `${sLen} / 400`;
  }

  function renderPublishPayloadSection() {
    const sec = document.getElementById("cm-pub-payload-sec");
    if (!sec) return;
    const cat = STATE.publish.category;

    if (cat === "cn_prices") {
      sec.innerHTML = `
        <div class="cm-field-hdr">
          <label for="cm-pub-payload-txt">国服物价内容（支持批量文本或 JSON）</label>
          <span class="mono-num cm-form-hint" id="cm-pub-price-count">已识别 0 条</span>
        </div>
        <div class="cm-pull-bar">
          <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.pullCurrentConfig('cn_prices_vault')">☁️ 自动导入我的云端国服物价</button>
          <button type="button" class="btn" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.fillSamplePayload('cn_prices')">填入格式示例</button>
        </div>
        <textarea id="cm-pub-payload-txt" rows="7" class="mono-num"
          placeholder="每行一项，支持直接粘贴：&#10;神圣石 = 185E&#10;混沌石 = 12E&#10;机会石 = 3E&#10;（也支持直接粘贴 JSON 对象）"
          oninput="PoE2Community.previewCnPriceInput()"></textarea>
      `;
      return;
    }

    if (cat === "loot_filter") {
      sec.innerHTML = `
        <label for="cm-pub-payload-txt">掉落过滤配置 JSON</label>
        <div class="cm-pull-bar">
          <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.pullCurrentConfig('loot_filter_local')">🎯 拉取当前网页过滤工坊配置</button>
          <button type="button" class="btn" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.pullCurrentConfig('loot_filter_vault')">☁️ 拉取账号云端过滤方案</button>
        </div>
        <textarea id="cm-pub-payload-txt" rows="7" class="mono-num"
          placeholder="点击上方按钮一键拉取你的过滤配置，或直接粘贴过滤配置 JSON…"></textarea>
      `;
      return;
    }

    if (cat === "patch_config") {
      sec.innerHTML = `
        <label for="cm-pub-payload-txt">补丁配置 JSON</label>
        <div class="cm-pull-bar">
          <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.pullCurrentConfig('patch_vault')">☁️ 拉取云端桌面补丁配置</button>
          <button type="button" class="btn" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.pullCurrentConfig('patch_local')">🛠️ 拉取工坊补丁配置</button>
        </div>
        <textarea id="cm-pub-payload-txt" rows="7" class="mono-num"
          placeholder="点击上方按钮拉取当前配置，或粘贴补丁配置 JSON（敏感凭证会自动过滤）…"></textarea>
      `;
      return;
    }

    if (cat === "waystone_regex") {
      sec.innerHTML = `
        <label for="cm-pub-payload-txt">引路石正则方案（每行一条，支持「名称 :: 正则」或直接粘贴正则/JSON）</label>
        <div class="cm-pull-bar">
          <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.fillSamplePayload('waystone_regex')">填入格式示例</button>
        </div>
        <textarea id="cm-pub-payload-txt" rows="6" class="mono-num"
          placeholder="例如：&#10;T15避坑自用 :: &quot;!元素反射|!无法回复|!最大抗性&quot;&#10;高掉落淘金 :: &quot;物品稀有度.*([89]\\d|1\\d\\d)%&quot;"></textarea>
      `;
      return;
    }

    if (cat === "damage_formula") {
      sec.innerHTML = `
        <label for="cm-pub-payload-txt">伤害乘区公式 JSON / 说明</label>
        <div class="cm-pull-bar">
          <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px"
            onclick="PoE2Community.pullCurrentConfig('damage_formula_local')">🧮 自动拉取天赋构筑台当前公式</button>
        </div>
        <textarea id="cm-pub-payload-txt" rows="7" class="mono-num"
          placeholder="点击上方一键导入当前天赋树公式沙盒内容，或手动输入乘区公式 JSON / 文本说明…"></textarea>
      `;
      return;
    }

    // build
    sec.innerHTML = `
      <div class="cm-pull-bar" style="margin-bottom:4px">
        <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px"
          onclick="PoE2Community.pullCurrentConfig('build_local')">🌳 自动拉取当前天赋构筑台角色信息</button>
      </div>
      <div class="cm-field-row2" style="grid-template-columns:1fr 1fr">
        <div class="cm-field">
          <label for="cm-pub-bd-asc">职业 / 升华</label>
          <input id="cm-pub-bd-asc" type="text" maxlength="40" placeholder="例如：锐眼 / 血法师 / 战巫" />
        </div>
        <div class="cm-field">
          <label for="cm-pub-bd-skill">核心主技能</label>
          <input id="cm-pub-bd-skill" type="text" maxlength="40" placeholder="例如：闪电箭矢 / 电球" />
        </div>
      </div>
      <div class="cm-field">
        <label for="cm-pub-bd-pob">PoB2 链接或导出码（选填）</label>
        <input id="cm-pub-bd-pob" type="text" class="mono-num" placeholder="粘贴 pobb.in 链接或 PoB2 导出码" />
      </div>
      <div class="cm-field">
        <label for="cm-pub-payload-txt">构筑攻略正文（配装思路、技能连法、刷图手法）</label>
        <textarea id="cm-pub-payload-txt" rows="6" placeholder="写下你的构筑核心机制、关键暗金/词缀优先级与刷图注意事项…"></textarea>
      </div>
    `;
  }

  function parseCnPriceText(raw) {
    const trimmed = String(raw || "").trim();
    if (!trimmed) return { payload: { enabled: true, items: {} }, count: 0, divineEx: 0 };
    if (trimmed.startsWith("{")) {
      const obj = JSON.parse(trimmed);
      const { divineEx, entries } = extractCnPriceEntries(obj);
      return { payload: obj, count: entries.length, divineEx };
    }
    const items = {};
    const nowSec = Math.floor(Date.now() / 1000);
    let divineEx = 0;
    const normUnit = (u) => {
      const s = String(u || "E").trim().toUpperCase();
      if (s === "D" || s === "DIV" || s === "DIVINE" || s.includes("神圣")) return "D";
      if (s === "C" || s === "CHAOS" || s.includes("混沌")) return "C";
      return "E";
    };
    trimmed.split(/\r?\n/).forEach(line => {
      const s = line.trim();
      if (!s || s.startsWith("#") || s.startsWith("//")) return;
      const m = /^([^=:：=\t]+?)\s*[=:：]\s*(.+)$/.exec(s) || /^(\S+)\s+([\d.]+\s*[A-Za-z\u4e00-\u9fa5]*)$/.exec(s);
      if (!m) return;
      const name = m[1].trim();
      const rhs = m[2].trim();
      const nm = /^([\d.]+)\s*(.*)$/.exec(rhs);
      if (!nm) return;
      const num = Number(nm[1]);
      if (!Number.isFinite(num) || num < 0) return;
      const unit = normUnit(nm[2]);
      const isAscii = /^[\x00-\x7F]+$/.test(name);
      items[name] = {
        value: num,
        unit,
        name_cn: isAscii ? "" : name,
        name_en: isAscii ? name : "",
        custom: true,
        updated_at: nowSec,
      };
      if (!divineEx && /神圣石|Divine/i.test(name) && num > 1 && unit === "E") divineEx = num;
    });
    const out = {
      enabled: true,
      de_rate: divineEx,
      dc_rate: 0,
      global_mult: 1.0,
      category_mults: {},
      items,
      updated_at: nowSec,
    };
    return { payload: out, count: Object.keys(items).length, divineEx };
  }

  function previewCnPriceInput() {
    const ta = document.getElementById("cm-pub-payload-txt");
    const cntEl = document.getElementById("cm-pub-price-count");
    if (!ta || !cntEl) return;
    try {
      const res = parseCnPriceText(ta.value);
      cntEl.textContent = res.divineEx > 0
        ? `已识别 ${res.count} 条 · 1D=${res.divineEx}E`
        : `已识别 ${res.count} 条`;
      cntEl.style.color = res.count > 0 ? "var(--ok)" : "var(--dim)";
    } catch (_) {
      cntEl.textContent = "JSON 格式待补全";
      cntEl.style.color = "#F8D489";
    }
  }

  function fillSamplePayload(cat) {
    const ta = document.getElementById("cm-pub-payload-txt");
    if (!ta) return;
    if (cat === "cn_prices") {
      ta.value = "神圣石 = 185E\n混沌石 = 12E\n剥离石 = 24E\n瓦尔宝珠 = 2E\n机会石 = 3E\n完美工匠石 = 420E";
      previewCnPriceInput();
    } else if (cat === "waystone_regex") {
      ta.value = "T15 避坑自用 :: \"!元素反射|!无法回复|!最大抗性\"\n高稀有度淘金 :: \"物品稀有度.*([89]\\d|1\\d\\d)%\"";
    }
  }

  async function pullCurrentConfig(source) {
    const ta = document.getElementById("cm-pub-payload-txt");
    const errEl = document.getElementById("cm-pub-err");
    if (errEl) errEl.textContent = "";

    try {
      if (source === "cn_prices_vault" || source === "loot_filter_vault" || source === "patch_vault") {
        const resp = await fetch("/api/desktop/vault");
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok || !data.ok) throw new Error(data.detail || "拉取云端配置失败");
        const v = data.vault || {};
        if (source === "cn_prices_vault") {
          const cnObj = v.overlay_prefs?.price_patch_options?.custom_prices?.cn || {};
          const { divineEx, entries } = extractCnPriceEntries(cnObj);
          if (!entries.length && !(divineEx > 1)) {
            toast("云端暂未保存自定义国服物价，可直接按「神圣石 = 185E」格式粘贴发布");
            return;
          }
          if (ta) {
            if (cnObj.items && typeof cnObj.items === "object" && Object.keys(cnObj.items).length) {
              ta.value = JSON.stringify(stripSensitive(cnObj), null, 2);
            } else {
              ta.value = entries.map(e => `${e.name} = ${e.price}${e.unit}`).join("\n");
            }
            previewCnPriceInput();
          }
          toast(`已自动导入云端 ${entries.length} 项国服物价${divineEx > 1 ? `（1D=${divineEx}E）` : ""}`);
          return;
        }
        if (source === "loot_filter_vault") {
          const fp = v.filter_preset || {};
          if (!Object.keys(fp).length) {
            toast("云端暂未保存过滤方案，请先在实用工坊保存到云端或点「拉取当前网页过滤工坊配置」");
            return;
          }
          if (ta) ta.value = JSON.stringify(stripSensitive(fp), null, 2);
          toast("已导入云端过滤方案");
          return;
        }
        if (source === "patch_vault") {
          const op = v.overlay_prefs || {};
          if (!Object.keys(op).length) {
            toast("云端暂未同步桌面补丁配置");
            return;
          }
          if (ta) ta.value = JSON.stringify(stripSensitive(op), null, 2);
          toast("已导入云端桌面补丁配置（已自动剔除敏感信息）");
          return;
        }
      }

      if (source === "loot_filter_local") {
        let cfg = null;
        if (global.PoE2FilterPro && typeof global.PoE2FilterPro.buildPayload === "function") {
          try {
            const raw = localStorage.getItem(WORKSHOP_LS_KEY);
            const st = raw ? JSON.parse(raw) : null;
            if (st?.filter) cfg = global.PoE2FilterPro.buildPayload(st.filter, { includeAudioBytes: false });
          } catch (_) {}
        }
        if (!cfg) {
          const raw = localStorage.getItem(WORKSHOP_LS_KEY);
          const st = raw ? JSON.parse(raw) : null;
          cfg = st?.filter || null;
        }
        if (!cfg) {
          toast("当前浏览器尚未配置过过滤工坊，请先前往实用工坊配置或手动粘贴 JSON");
          return;
        }
        delete cfg.uploaded_sounds;
        if (ta) ta.value = JSON.stringify(stripSensitive(cfg), null, 2);
        const titleInp = document.getElementById("cm-pub-title-inp");
        if (titleInp && !titleInp.value.trim() && cfg.filter_name) {
          titleInp.value = `${cfg.filter_name}（L${cfg.strictness ?? 2}）`;
          updatePublishCounters();
        }
        toast("已拉取当前网页过滤工坊配置");
        return;
      }

      if (source === "patch_local") {
        const raw = localStorage.getItem(WORKSHOP_LS_KEY);
        const st = raw ? JSON.parse(raw) : null;
        if (!st?.patch) {
          toast("本地暂无工坊补丁配置记录");
          return;
        }
        if (ta) ta.value = JSON.stringify(stripSensitive(st.patch), null, 2);
        toast("已拉取本地工坊补丁配置");
        return;
      }

      if (source === "damage_formula_local") {
        const raw = localStorage.getItem(FORMULA_LS_KEY);
        const st = raw ? JSON.parse(raw) : null;
        if (!st || !Array.isArray(st.buckets)) {
          toast("本地尚未保存过天赋树伤害公式，请先在天赋构筑台打开公式沙盒配置");
          return;
        }
        const clean = {
          title: st.title || "自定义伤害公式",
          skill_name: st.skillName || "",
          damage_type: st.damageType || "",
          base_value: st.baseValue ?? 100,
          notes: st.notes || "",
          buckets: st.buckets,
        };
        if (ta) ta.value = JSON.stringify(clean, null, 2);
        const titleInp = document.getElementById("cm-pub-title-inp");
        if (titleInp && !titleInp.value.trim() && clean.title) {
          titleInp.value = clean.title;
          updatePublishCounters();
        }
        toast("已拉取天赋构筑台当前伤害公式");
        return;
      }

      if (source === "build_local") {
        const prof = global.POB2_PROFILE || null;
        const ascInp = document.getElementById("cm-pub-bd-asc");
        const skInp = document.getElementById("cm-pub-bd-skill");
        if (!prof && (typeof TREE === "undefined" || !TREE.loaded)) {
          toast("当前天赋构筑台暂无已载入角色");
          return;
        }
        const cls = prof?.ascendancy_name || prof?.class_name || (typeof TREE !== "undefined" ? (TREE.ascKey || TREE.classKey) : "");
        const sk = document.getElementById("pob-calc-skill-inp")?.value || prof?.main_skill || "";
        if (ascInp && cls) ascInp.value = cls;
        if (skInp && sk) skInp.value = sk;
        toast("已同步当前构筑台角色信息");
      }
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "拉取配置失败";
    }
  }

  async function submitPublish(ev) {
    if (ev) ev.preventDefault();
    if (STATE.publish.submitting) return;
    const errEl = document.getElementById("cm-pub-err");
    if (errEl) errEl.textContent = "";

    const cat = STATE.publish.category;
    const realm = STATE.publish.realm;
    const gameVersion = (document.getElementById("cm-pub-ver")?.value || "1.0").trim() || "1.0";
    const title = (document.getElementById("cm-pub-title-inp")?.value || "").trim();
    const summary = (document.getElementById("cm-pub-summary")?.value || "").trim();
    const tags = normalizeTags(document.getElementById("cm-pub-tags")?.value || "").slice(0, 6);
    const ack = Boolean(document.getElementById("cm-pub-ack")?.checked);
    const rawText = (document.getElementById("cm-pub-payload-txt")?.value || "").trim();

    if (title.length < 2) {
      if (errEl) errEl.textContent = "请填写至少 2 个字的分享标题";
      return;
    }
    if (!ack) {
      if (errEl) errEl.textContent = "请先勾选下方的公开分享须知确认框";
      return;
    }

    let payload = {};
    try {
      if (cat === "cn_prices") {
        const parsed = parseCnPriceText(rawText);
        if (!parsed.count) throw new Error("请至少填入 1 条物价数据（例如：神圣石 = 185E）");
        payload = parsed.payload;
      } else if (cat === "waystone_regex") {
        if (!rawText) throw new Error("请输入至少 1 条引路石正则");
        if (rawText.startsWith("{") || rawText.startsWith("[")) {
          const j = JSON.parse(rawText);
          payload = Array.isArray(j) ? { regexes: j } : j;
        } else {
          const regexes = rawText.split(/\r?\n/).map(s => s.trim()).filter(Boolean).map((line, i) => {
            const parts = line.split("::");
            return parts.length >= 2
              ? { name: parts[0].trim(), pattern: parts.slice(1).join("::").trim() }
              : { name: `正则方案 #${i + 1}`, pattern: line };
          });
          payload = { presets: regexes, regexes, regex: regexes[0]?.pattern || "" };
        }
      } else if (cat === "build") {
        const asc = (document.getElementById("cm-pub-bd-asc")?.value || "").trim();
        const skill = (document.getElementById("cm-pub-bd-skill")?.value || "").trim();
        const pob = (document.getElementById("cm-pub-bd-pob")?.value || "").trim();
        if (!rawText && !pob) throw new Error("请填写构筑攻略正文或粘贴 PoB2 链接/导出码");
        payload = {
          ascendancy_name: asc,
          ascendancy: asc,
          main_skill: skill,
          pob_code: pob,
          guide_markdown: rawText,
        };
      } else {
        if (!rawText) throw new Error("请先拉取或粘贴要分享的配置内容");
        if (rawText.startsWith("{") || rawText.startsWith("[")) {
          payload = JSON.parse(rawText);
        } else {
          payload = { text: rawText };
        }
      }
    } catch (parseErr) {
      if (errEl) errEl.textContent = parseErr.message || "配置格式解析失败，请检查 JSON 语法";
      return;
    }

    const btn = document.getElementById("cm-pub-submit-btn");
    STATE.publish.submitting = true;
    if (btn) { btn.disabled = true; btn.textContent = "发布中…"; }

    try {
      const resp = await fetch("/api/community/shares", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category: cat,
          realm,
          game_version: gameVersion,
          title,
          summary,
          tags,
          payload: stripSensitive(payload),
          acknowledged_disclaimer: true,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) {
        throw new Error(data.detail || data.error || `发布失败 (${resp.status})`);
      }
      const share = data.share || {};
      const code = share.share_code || "";
      closePublishModal();
      if (code) {
        await copyText(code, `🎉 发布成功！分享码 ${code} 已自动复制`);
      } else {
        toast("🎉 分享发布成功！");
      }
      if (global.PoE2FX) global.PoE2FX.playSound("exalt");
      STATE.page = 1;
      await loadShares();
      if (code) openDetailModal(code);
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "发布失败，请稍后重试";
    } finally {
      STATE.publish.submitting = false;
      if (btn) { btn.disabled = false; btn.textContent = "发布到社区广场"; }
    }
  }

  /* ---------- 纠错反馈弹窗 ---------- */
  function openReportModal(code) {
    if (!getCurrentUser()) {
      toast("请先登录后再提交纠错反馈，感谢一起维护社区质量！");
      if (typeof global.openAuthModal === "function") global.openAuthModal("login");
      return;
    }
    mount();
    ensureDialogs();
    const item = STATE.items.find(x => x.share_code === code) || (STATE.activeShare?.share_code === code ? STATE.activeShare : null);
    if (item && isOwnerOf(item)) {
      toast("这是你自己发布的分享，如需调整可直接删除后重新发布～");
      return;
    }
    if (item && item.reported_by_me) {
      toast("你已经反馈过这条分享，管理员正在核实处理中～");
      return;
    }
    STATE.report.shareCode = code;
    STATE.report.shareTitle = item?.title || code;
    STATE.report.reasonCode = item?.category === "cn_prices"
      ? "outdated_price"
      : (item?.category === "build" || item?.category === "damage_formula" ? "misleading_build" : "broken_config");
    STATE.report.submitting = false;

    const sub = document.getElementById("cm-rep-sub");
    const ta = document.getElementById("cm-rep-detail");
    const errEl = document.getElementById("cm-rep-err");
    if (sub) sub.textContent = `反馈对象：${STATE.report.shareTitle} (${code})`;
    if (ta) ta.value = "";
    if (errEl) errEl.textContent = "";

    renderReportReasons();
    const dlg = document.getElementById("cm-report-dialog");
    if (dlg && !dlg.open) dlg.showModal();
  }

  function closeReportModal() {
    const dlg = document.getElementById("cm-report-dialog");
    if (dlg && dlg.open) dlg.close();
  }

  function setReportReason(code) {
    STATE.report.reasonCode = code;
    renderReportReasons();
  }

  function renderReportReasons() {
    const host = document.getElementById("cm-rep-reasons");
    if (!host) return;
    host.innerHTML = REPORT_REASONS.map(r => `
      <button type="button" class="cm-choice-chip ${STATE.report.reasonCode === r.code ? "active" : ""}"
        role="radio" aria-checked="${STATE.report.reasonCode === r.code ? "true" : "false"}"
        onclick="PoE2Community.setReportReason('${eAttr(r.code)}')">
        ${eHtml(r.label)}
      </button>`).join("");
  }

  async function submitReport(ev) {
    if (ev) ev.preventDefault();
    if (STATE.report.submitting || !STATE.report.shareCode) return;
    const errEl = document.getElementById("cm-rep-err");
    const btn = document.getElementById("cm-rep-submit-btn");
    const detail = (document.getElementById("cm-rep-detail")?.value || "").trim();
    if (errEl) errEl.textContent = "";

    STATE.report.submitting = true;
    if (btn) { btn.disabled = true; btn.textContent = "提交中…"; }

    try {
      const code = STATE.report.shareCode;
      const resp = await fetch(`/api/community/shares/${encodeURIComponent(code)}/report`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reason_code: STATE.report.reasonCode,
          detail,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.ok === false) {
        throw new Error(data.detail || data.error || `提交失败 (${resp.status})`);
      }
      closeReportModal();
      toast(data.message || "已收到你的纠错反馈，感谢帮助社区保持靠谱！");
      if (data.status) {
        const item = STATE.items.find(x => x.share_code === code);
        if (item) item.status = data.status;
        if (STATE.activeShare && STATE.activeShare.share_code === code) {
          STATE.activeShare.status = data.status;
          renderDetailModal(STATE.activeShare);
        }
        renderGrid();
      }
    } catch (e) {
      if (errEl) errEl.textContent = e.message || "提交纠错失败，请稍后重试";
    } finally {
      STATE.report.submitting = false;
      if (btn) { btn.disabled = false; btn.textContent = "提交纠错反馈"; }
    }
  }

  /* ---------- 工作区进入与深度链接路由 ---------- */
  function onEnter(shareCode) {
    mount();
    loadShares();
    if (shareCode && typeof shareCode === "string" && shareCode.trim()) {
      setTimeout(() => openDetailModal(shareCode.trim().toUpperCase()), 90);
    }
  }

  function parseCommunityDeepLink() {
    try {
      const qs = new URLSearchParams(location.search);
      const codeParam = (qs.get("community") || "").trim();
      if (codeParam) return { open: true, code: codeParam.toUpperCase() };
      if (qs.get("ws") === "community" || qs.get("tab") === "community") {
        return { open: true, code: "" };
      }
      const m = /^#community(?:[/:]([A-Za-z0-9_-]+))?$/i.exec(location.hash || "");
      if (m) return { open: true, code: (m[1] || "").toUpperCase() };
    } catch (_) {}
    return { open: false, code: "" };
  }

  /* ---------- 包装全局 switchWorkspace（兼容 workspace.js 覆盖顺序） ---------- */
  function installWorkspaceRouterPatch() {
    const origSwitch = global.switchWorkspace;
    if (typeof origSwitch !== "function" || origSwitch._cmWrapped) return;

    const wrapped = function switchWorkspace(ws, subTab, opts) {
      if (ws === "community") {
        const instant = Boolean(opts && opts.instant);
        const apply = () => {
          document.body.setAttribute("data-ws", "community");
          document.body.classList.remove("drawer-open");
          document.querySelectorAll("#ws-nav .ws-tab").forEach(btn => {
            const isCur = btn.getAttribute("data-ws") === "community";
            btn.classList.toggle("active", isCur);
            if (isCur) btn.setAttribute("aria-current", "page");
            else btn.removeAttribute("aria-current");
          });
          const dBtn = document.getElementById("topbar-desktop-btn");
          if (dBtn) dBtn.classList.remove("active");
          if (global.PoE2Topbar && typeof global.PoE2Topbar.syncActiveState === "function") {
            global.PoE2Topbar.syncActiveState("community");
          }
          if (global.PoE2FX) requestAnimationFrame(() => global.PoE2FX.syncAllNavGlides());
        };
        if (!instant && global.PoE2FX) global.PoE2FX.playSound("tab");
        if (!instant && document.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
          try {
            const vt = document.startViewTransition(apply);
            if (vt && vt.finished) vt.finished.catch(() => {});
          } catch (_) {
            apply();
          }
        } else {
          apply();
        }
        onEnter(subTab || null);
        return;
      }

      origSwitch.call(this, ws, subTab, opts);
      const cmBtn = document.getElementById("wstab-community");
      if (cmBtn) {
        cmBtn.classList.remove("active");
        cmBtn.removeAttribute("aria-current");
      }
    };
    wrapped._cmWrapped = true;
    global.switchWorkspace = wrapped;
  }

  function handleDeepLink() {
    const dl = parseCommunityDeepLink();
    if (!dl.open) return;
    if (typeof global.switchWorkspace === "function") {
      global.switchWorkspace("community", dl.code || null, { instant: true });
    } else {
      onEnter(dl.code || null);
    }
  }

  global.PoE2Community = {
    mount,
    onEnter,
    loadShares,
    toggleTipBanner,
    setCategory,
    setRealm,
    setSort,
    toggleMine,
    onSearchInput,
    runSearchNow,
    filterByTag,
    jumpByCode,
    changePage,
    resetFilters,
    copyShareCode,
    copyShareLink,
    copyRegexIndex,
    copyActivePob,
    toggleLike,
    deleteShare,
    openDetailModal,
    closeDetailModal,
    quickImportFromCard,
    executeImport,
    openPublishModal,
    closePublishModal,
    setPublishCategory,
    setPublishRealm,
    updatePublishCounters,
    previewCnPriceInput,
    fillSamplePayload,
    pullCurrentConfig,
    submitPublish,
    openReportModal,
    closeReportModal,
    setReportReason,
    submitReport,
  };

  installWorkspaceRouterPatch();
  if (global.PoE2Topbar && typeof global.PoE2Topbar.relayout === "function") {
    global.PoE2Topbar.relayout();
  }
  window.addEventListener("hashchange", handleDeepLink);
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", handleDeepLink, { once: true });
  } else {
    setTimeout(handleDeepLink, 40);
  }
})(window);
