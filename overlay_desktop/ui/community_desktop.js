/* ==========================================================================
   流放实验室 · 桌面端社区共建分享广场 (window.PoE2DesktopCommunity)
   直连 ${server_url}/api/community/* (CORS 兼容 v2.10.3 底座 EXE，零新增桥接方法)
   支持 6 大分类一键导入应用、一键发布当前桌面配置、点赞与纠错反馈
   ========================================================================== */

(function () {
  "use strict";

  const DISCLAIMER_TITLE = "社区共建小贴士";
  const DISCLAIMER_TEXT =
    "这里是流放者们自由交流、互相抄作业的公开分享广场～ 每一份物价表、补丁配置、掉落过滤与 BD 都由热心玩家结合自己的游戏环境整理。由于版本变动与个人流派差异，导入后建议先自己实测确认一下效果再放心刷图哦！如果你发现某个方案有明显错误、失效或影响体验，欢迎随时点「纠错反馈」提醒大家；若同一分享收到的异常反馈较多，管理员会先帮它暂时下架整理，让广场始终保持好用、靠谱。";

  const CATEGORIES = [
    { id: "", icon: "✨", label: "全部" },
    { id: "cn_prices", icon: "💱", label: "国服物价表" },
    { id: "patch_config", icon: "🎨", label: "补丁配置" },
    { id: "loot_filter", icon: "🎯", label: "掉落过滤" },
    { id: "build", icon: "⚔️", label: "BD 构筑" },
    { id: "waystone_regex", icon: "🔍", label: "引路石正则" },
    { id: "damage_formula", icon: "🧮", label: "伤害公式" },
  ];

  const CAT_MAP = Object.fromEntries(CATEGORIES.map((c) => [c.id, c]));

  const REALM_LABELS = {
    cn: "腾讯国服 CN",
    global: "国际服 Global",
    both: "双服通用",
  };

  const REPORT_REASONS = [
    { code: "outdated_price", label: "物价过期 / 严重偏差" },
    { code: "broken_config", label: "配置异常 / 无法生效" },
    { code: "misleading_build", label: "构筑或公式存在明显误导" },
    { code: "spam_abuse", label: "广告灌水 / 违规内容" },
    { code: "other", label: "其他问题" },
  ];

  let HOST = null;
  let MOUNTED = false;
  let HAS_LOADED_ONCE = false;

  const STATE = {
    category: "",
    realm: "",
    sort: "hot",
    q: "",
    mine: false,
    page: 1,
    limit: 24,
    total: 0,
    items: [],
    loading: false,
    error: "",
    disclaimer: { title: DISCLAIMER_TITLE, text: DISCLAIMER_TEXT },
    activeDetail: null,
    cnImportMode: "merge",
    lastImportedShare: null,
    publishSource: "cn_prices",
    publishPriceSlot: "cn",
    publishSubmitting: false,
    publishResult: null,
    reportTarget: null,
    reportReason: "outdated_price",
    reportSubmitting: false,
  };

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
    return (HOST && typeof HOST.getState === "function" ? HOST.getState() : null) || { config: {}, account: {} };
  }

  function getServerBase() {
    const raw = String(getHostState()?.config?.server_url || "https://poe2lab.cc").trim();
    return (raw || "https://poe2lab.cc").replace(/\/+$/, "");
  }

  function getAuthToken() {
    return String(getHostState()?.config?.auth_token || "").trim();
  }

  function isLoggedIn() {
    return Boolean(getAuthToken());
  }

  async function apiFetch(path, opts = {}) {
    const url = `${getServerBase()}${path}`;
    const headers = Object.assign({ Accept: "application/json" }, opts.headers || {});
    const tok = getAuthToken();
    if (tok) headers.Authorization = `Bearer ${tok}`;
    if (opts.body && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }
    const ctrl = typeof AbortController !== "undefined" ? new AbortController() : null;
    const timer = ctrl ? setTimeout(() => ctrl.abort(), 14000) : null;
    try {
      const resp = await fetch(url, {
        method: opts.method || "GET",
        headers,
        body: opts.body,
        signal: ctrl ? ctrl.signal : undefined,
      });
      if (timer) clearTimeout(timer);
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        const msg = data?.detail || data?.error || data?.message || `请求失败 (${resp.status})`;
        const err = new Error(String(msg));
        err.status = resp.status;
        err.data = data;
        throw err;
      }
      return data;
    } catch (e) {
      if (timer) clearTimeout(timer);
      if (e?.name === "AbortError") {
        throw new Error("连接流放实验室社区超时，请检查网络后重试");
      }
      throw e;
    }
  }

  function fmtRelTime(isoStr) {
    if (!isoStr) return "";
    const ts = Date.parse(isoStr);
    if (!Number.isFinite(ts)) return "";
    const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
    if (diffSec < 60) return "刚刚";
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)} 小时前`;
    if (diffSec < 86400 * 30) return `${Math.floor(diffSec / 86400)} 天前`;
    const d = new Date(ts);
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  }

  function fmtMetaChips(share) {
    const m = share?.meta || {};
    const cat = share?.category || "";
    const chips = [];
    if (cat === "cn_prices") {
      if (m.item_count) chips.push(`含 ${m.item_count} 项单品`);
      if (Number(m.de_rate || 0) > 0) chips.push(`1D=${m.de_rate}E`);
      if (Number(m.dc_rate || 0) > 0) chips.push(`1D=${m.dc_rate}C`);
      if (m.global_mult && Math.abs(Number(m.global_mult) - 1) >= 0.01) chips.push(`全局×${m.global_mult}`);
      if (m.cat_mult_count) chips.push(`${m.cat_mult_count}品类倍率`);
    } else if (cat === "patch_config") {
      if (m.currency_preset) chips.push(`计价:${m.currency_preset}`);
      if (m.icon_style) chips.push(m.icon_style === "banana_art" ? "高清重绘" : "原图角标");
      if (m.has_custom_rules) chips.push("含BD词缀定制");
    } else if (cat === "loot_filter") {
      if (m.strictness !== null && m.strictness !== undefined) chips.push(`严格度 L${m.strictness}`);
      if (m.theme) chips.push(`主题:${m.theme}`);
      if (m.custom_rule_count) chips.push(`${m.custom_rule_count}条自定义规则`);
    } else if (cat === "waystone_regex") {
      if (m.preset_count) chips.push(`${m.preset_count} 套正则`);
      if (m.lang) chips.push(m.lang === "en" ? "英文" : "简中");
    } else if (cat === "build") {
      if (m.ascendancy_name || m.class_name) chips.push(m.ascendancy_name || m.class_name);
      if (m.main_skill) chips.push(m.main_skill);
      if (m.has_pob) chips.push("含 PoB2 码");
    } else if (cat === "damage_formula") {
      if (m.skill_name) chips.push(m.skill_name);
      if (m.damage_type) chips.push(m.damage_type);
      if (m.bucket_count) chips.push(`${m.bucket_count} 乘区`);
    }
    return chips;
  }

  /* ==================== Mounting & Rendering ==================== */
  function mount() {
    const root = document.getElementById("community-desktop-mount");
    if (!root) return;
    if (!MOUNTED) {
      renderShell(root);
      ensureModalsDom();
      MOUNTED = true;
    }
    if (!HAS_LOADED_ONCE) {
      HAS_LOADED_ONCE = true;
      loadShares(1);
    }
  }

  function renderShell(root) {
    const catBtns = CATEGORIES.map((c) => `
      <button type="button" class="comm-cat-pill ${STATE.category === c.id ? "active" : ""}" data-comm-cat="${esc(c.id)}" onclick="PoE2DesktopCommunity.setCategory('${esc(c.id)}')">
        <span>${c.icon}</span>
        <span>${esc(c.label)}</span>
      </button>`).join("");

    root.innerHTML = `
      <div class="stack comm-hub" id="comm-hub-root">
        <!-- Warm Option A Disclaimer Banner -->
        <div class="comm-disclaimer-card" id="comm-disclaimer-card">
          <div class="comm-disclaimer-head">
            <span class="comm-disclaimer-ico" aria-hidden="true">🌿</span>
            <strong id="comm-disclaimer-title">${esc(STATE.disclaimer.title)}</strong>
            <span class="pill pill-gold" style="font-size:10.5px">玩家共建 · 自由交流</span>
          </div>
          <p class="comm-disclaimer-text" id="comm-disclaimer-text">${esc(STATE.disclaimer.text)}</p>
        </div>

        <!-- Sticky-style Filter & Publish Toolbar -->
        <div class="card comm-toolbar">
          <div class="comm-cat-row" id="comm-cat-row" role="tablist" aria-label="社区分享分类">${catBtns}</div>

          <div class="comm-controls-row">
            <div class="comm-search-wrap">
              <input type="search" id="comm-search-inp" placeholder="搜索标题 / 作者 / 标签，或直接粘贴分享码 P2L-XXXXXX…" value="${esc(STATE.q)}" onkeydown="if(event.key==='Enter'){event.preventDefault();PoE2DesktopCommunity.submitSearchOrCode();}" oninput="PoE2DesktopCommunity.onSearchInput(this.value)" />
              <button type="button" class="btn btn-sm" onclick="PoE2DesktopCommunity.submitSearchOrCode()">搜索 / 直达码</button>
            </div>

            <div class="comm-select-group">
              <select id="comm-realm-sel" aria-label="筛选适用区服" onchange="PoE2DesktopCommunity.setRealmFilter(this.value)">
                <option value="">全部服区</option>
                <option value="cn">腾讯国服 CN</option>
                <option value="global">国际服 Global</option>
                <option value="both">双服通用</option>
              </select>
              <select id="comm-sort-sel" aria-label="排序方式" onchange="PoE2DesktopCommunity.setSort(this.value)">
                <option value="hot">热门优选</option>
                <option value="latest">最新发布</option>
                <option value="imports">最多导入</option>
              </select>
              <button type="button" class="btn btn-ghost btn-sm" id="btn-comm-mine" onclick="PoE2DesktopCommunity.toggleMine()">我的分享</button>
              <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2DesktopCommunity.loadShares(1)" title="刷新列表">刷新</button>
              <button type="button" class="btn btn-primary btn-sm" onclick="PoE2DesktopCommunity.openPublishModal()">+ 发布当前配置到社区</button>
            </div>
          </div>
        </div>

        <!-- Instant Post-Import Follow-up Action Banner (e.g. 2s write to game after importing cn_prices) -->
        <div class="comm-applied-banner" id="comm-applied-banner" hidden></div>

        <!-- Share Cards Grid -->
        <div class="comm-grid-wrap" id="comm-grid-wrap">
          <div class="comm-empty-box">正在连接流放实验室社区广场…</div>
        </div>

        <!-- Pagination -->
        <div class="row-between comm-pager" id="comm-pager" hidden>
          <span class="dim mono" style="font-size:12px" id="comm-pager-meta"></span>
          <div class="row" style="gap:6px">
            <button type="button" class="btn btn-ghost btn-sm" id="btn-comm-prev" onclick="PoE2DesktopCommunity.prevPage()">上一页</button>
            <button type="button" class="btn btn-ghost btn-sm" id="btn-comm-next" onclick="PoE2DesktopCommunity.nextPage()">下一页</button>
          </div>
        </div>
      </div>
    `;
  }

  function ensureModalsDom() {
    // 1) Detail & 1-Click Import Modal
    if (!document.getElementById("modal-comm-detail")) {
      const m1 = document.createElement("div");
      m1.className = "ov-modal-backdrop";
      m1.id = "modal-comm-detail";
      m1.hidden = true;
      m1.onclick = (e) => { if (e.target === m1) closeModals(); };
      m1.innerHTML = `<div class="ov-modal comm-detail-modal" role="dialog" aria-modal="true" id="comm-detail-box"></div>`;
      document.body.appendChild(m1);
    }

    // 2) Publish Current Desktop Configs Modal
    if (!document.getElementById("modal-comm-publish")) {
      const m2 = document.createElement("div");
      m2.className = "ov-modal-backdrop";
      m2.id = "modal-comm-publish";
      m2.hidden = true;
      m2.onclick = (e) => { if (e.target === m2) closeModals(); };
      m2.innerHTML = `<div class="ov-modal comm-publish-modal" role="dialog" aria-modal="true" id="comm-publish-box"></div>`;
      document.body.appendChild(m2);
    }

    // 3) Report Error Modal (纠错反馈)
    if (!document.getElementById("modal-comm-report")) {
      const m3 = document.createElement("div");
      m3.className = "ov-modal-backdrop";
      m3.id = "modal-comm-report";
      m3.hidden = true;
      m3.onclick = (e) => { if (e.target === m3) closeModals(); };
      m3.innerHTML = `<div class="ov-modal comm-report-modal" role="dialog" aria-modal="true" id="comm-report-box"></div>`;
      document.body.appendChild(m3);
    }
  }

  function closeModals() {
    ["modal-comm-detail", "modal-comm-publish", "modal-comm-report"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.hidden = true;
    });
  }

  /* ==================== List Loading & Filtering ==================== */
  async function loadShares(page = 1) {
    STATE.page = Math.max(1, Number(page) || 1);
    STATE.loading = true;
    STATE.error = "";
    renderList();

    const params = new URLSearchParams();
    if (STATE.category) params.set("category", STATE.category);
    if (STATE.realm) params.set("realm", STATE.realm);
    if (STATE.sort) params.set("sort", STATE.sort);
    if (STATE.q.trim()) params.set("q", STATE.q.trim());
    if (STATE.mine) params.set("mine", "1");
    params.set("page", String(STATE.page));
    params.set("limit", String(STATE.limit));

    try {
      const res = await apiFetch(`/api/community/shares?${params.toString()}`);
      STATE.items = Array.isArray(res.items) ? res.items : [];
      STATE.total = Number(res.total || STATE.items.length || 0);
      if (res.disclaimer && res.disclaimer.text) {
        STATE.disclaimer = {
          title: res.disclaimer.title || DISCLAIMER_TITLE,
          text: res.disclaimer.text,
        };
        const dt = document.getElementById("comm-disclaimer-title");
        const dx = document.getElementById("comm-disclaimer-text");
        if (dt) dt.textContent = STATE.disclaimer.title;
        if (dx) dx.textContent = STATE.disclaimer.text;
      }
    } catch (err) {
      STATE.error = String(err?.message || "加载社区分享失败");
      STATE.items = [];
      STATE.total = 0;
    } finally {
      STATE.loading = false;
      renderList();
    }
  }

  function renderList() {
    const wrap = document.getElementById("comm-grid-wrap");
    const pager = document.getElementById("comm-pager");
    const pagerMeta = document.getElementById("comm-pager-meta");
    const prevBtn = document.getElementById("btn-comm-prev");
    const nextBtn = document.getElementById("btn-comm-next");
    const mineBtn = document.getElementById("btn-comm-mine");

    if (mineBtn) {
      mineBtn.className = "btn btn-sm " + (STATE.mine ? "btn-cyan" : "btn-ghost");
    }
    document.querySelectorAll(".comm-cat-pill[data-comm-cat]").forEach((b) => {
      b.classList.toggle("active", (b.dataset.commCat || "") === STATE.category);
    });
    const rSel = document.getElementById("comm-realm-sel");
    if (rSel) rSel.value = STATE.realm;
    const sSel = document.getElementById("comm-sort-sel");
    if (sSel) sSel.value = STATE.sort;

    if (!wrap) return;

    if (STATE.loading) {
      wrap.innerHTML = `<div class="comm-empty-box">正在同步流放实验室社区分享…</div>`;
      if (pager) pager.hidden = true;
      return;
    }

    if (STATE.error) {
      wrap.innerHTML = `
        <div class="comm-empty-box is-err">
          <div style="font-weight:700;margin-bottom:6px">暂未连上社区广场</div>
          <div class="muted" style="font-size:12px;margin-bottom:10px">${esc(STATE.error)}</div>
          <button type="button" class="btn btn-cyan btn-sm" onclick="PoE2DesktopCommunity.loadShares(${STATE.page})">重试连接</button>
        </div>`;
      if (pager) pager.hidden = true;
      return;
    }

    if (!STATE.items.length) {
      wrap.innerHTML = `
        <div class="comm-empty-box">
          <div style="font-weight:700;color:var(--gold-bright);margin-bottom:5px">${STATE.mine ? "你还没有发布过社区分享" : "当前筛选条件下暂无分享"}</div>
          <div class="dim" style="font-size:12px;margin-bottom:12px">${STATE.mine ? "点下方按钮，一键把你的国服物价表、补丁方案或引路石正则分享给大家吧！" : "成为第一位分享该分类方案的流放者，或切换其他分类看看～"}</div>
          <button type="button" class="btn btn-primary btn-sm" onclick="PoE2DesktopCommunity.openPublishModal('${esc(STATE.category || "cn_prices")}')">+ 发布当前配置到社区</button>
        </div>`;
      if (pager) pager.hidden = true;
      return;
    }

    wrap.innerHTML = `<div class="comm-card-grid">${STATE.items.map(renderShareCard).join("")}</div>`;

    const totalPages = Math.max(1, Math.ceil(STATE.total / STATE.limit));
    if (pager) pager.hidden = totalPages <= 1 && STATE.total <= STATE.limit;
    if (pagerMeta) pagerMeta.textContent = `第 ${STATE.page} / ${totalPages} 页 · 共 ${STATE.total} 份分享`;
    if (prevBtn) prevBtn.disabled = STATE.page <= 1;
    if (nextBtn) nextBtn.disabled = STATE.page >= totalPages;
  }

  function renderShareCard(s) {
    const catMeta = CAT_MAP[s.category] || { icon: "📦", label: s.category_label || s.category };
    const realmLbl = REALM_LABELS[s.realm] || s.realm || "双服通用";
    const realmCls = s.realm === "cn" ? "pill-crimson" : (s.realm === "global" ? "pill-cyan" : "pill-gold");
    const metaChips = fmtMetaChips(s);
    const isWarn = s.status === "warning" || Number(s.report_count || 0) >= 3;
    const isDown = s.status === "taken_down";
    const applyLabel = s.category === "cn_prices"
      ? "一键导入物价"
      : (s.category === "patch_config"
        ? "一键套用补丁"
        : (s.category === "loot_filter"
          ? "一键装入过滤"
          : (s.category === "waystone_regex" ? "一键导入正则" : "查看与复制")));

    return `
      <article class="card comm-share-card ${s.is_pinned ? "is-pinned" : ""} ${isWarn ? "is-warn" : ""}" data-share-code="${esc(s.share_code)}">
        <div class="comm-card-head">
          <div class="row" style="gap:5px;flex-wrap:wrap">
            ${s.is_pinned ? `<span class="pill pill-gold" style="font-size:10.5px">📌 置顶</span>` : ""}
            ${s.is_featured ? `<span class="pill pill-emerald" style="font-size:10.5px">★ 精选</span>` : ""}
            <span class="pill" style="font-size:11px">${catMeta.icon} ${esc(catMeta.label)}</span>
            <span class="pill ${realmCls}" style="font-size:10.5px">${esc(realmLbl)}</span>
            ${isWarn ? `<span class="pill pill-crimson" style="font-size:10.5px" title="多名玩家提交了纠错反馈，导入前请仔细核对">⚠ 纠错提醒</span>` : ""}
            ${isDown ? `<span class="pill pill-crimson" style="font-size:10.5px">已下架</span>` : ""}
          </div>
          <button type="button" class="comm-code-chip mono" title="点击复制分享码 ${esc(s.share_code)}" onclick="PoE2DesktopCommunity.copyShareCode('${esc(s.share_code)}')">${esc(s.share_code)}</button>
        </div>

        <h3 class="comm-card-title" onclick="PoE2DesktopCommunity.openDetailModal('${esc(s.share_code)}')">${esc(s.title)}</h3>
        ${s.summary ? `<p class="comm-card-summary">${esc(s.summary)}</p>` : `<p class="comm-card-summary dim">作者未填写额外简介，点击查看详情预览完整内容。</p>`}

        ${metaChips.length ? `<div class="comm-meta-chips">${metaChips.map((c) => `<span class="comm-mchip mono">${esc(c)}</span>`).join("")}</div>` : ""}

        <div class="comm-card-author">
          <span class="row" style="gap:5px;min-width:0">
            <strong class="comm-author-name">${esc(s.author_name || "流放者")}</strong>
            ${s.author_badge_label ? `<span class="pill pill-gold" style="font-size:10px;padding:0 6px">${esc(s.author_badge_label)}</span>` : ""}
          </span>
          <span class="dim mono" style="font-size:11px">${esc(fmtRelTime(s.created_at))} · v${esc(s.game_version || "1.0")}</span>
        </div>

        <div class="comm-card-foot">
          <div class="row" style="gap:5px">
            <button type="button" class="comm-stat-btn ${s.liked_by_me ? "is-liked" : ""}" onclick="PoE2DesktopCommunity.toggleLike('${esc(s.share_code)}', this)" title="点赞支持">
              <span>${s.liked_by_me ? "♥" : "♡"}</span>
              <span class="mono">${Number(s.likes_count || 0)}</span>
            </button>
            <span class="comm-stat-pill mono" title="累计导入次数">📥 ${Number(s.imports_count || 0)}</span>
            ${!s.is_owner ? `<button type="button" class="comm-stat-btn" onclick="PoE2DesktopCommunity.openReportModal('${esc(s.share_code)}')" title="发现物价过时或配置异常？点此纠错反馈">纠错</button>` : ""}
            ${s.is_owner ? `<button type="button" class="comm-stat-btn is-danger" onclick="PoE2DesktopCommunity.deleteOwnShare('${esc(s.share_code)}')" title="删除我发布的分享">删除</button>` : ""}
          </div>
          <div class="row" style="gap:6px">
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2DesktopCommunity.openDetailModal('${esc(s.share_code)}')">详情</button>
            <button type="button" class="btn btn-primary btn-sm" onclick="PoE2DesktopCommunity.quickImportShare('${esc(s.share_code)}', '${esc(s.category)}')">${applyLabel}</button>
          </div>
        </div>
      </article>`;
  }

  function setCategory(cat) {
    STATE.category = String(cat || "");
    loadShares(1);
  }

  function setRealmFilter(realm) {
    STATE.realm = String(realm || "");
    loadShares(1);
  }

  function setSort(sort) {
    STATE.sort = String(sort || "hot");
    loadShares(1);
  }

  function toggleMine() {
    if (!STATE.mine && !isLoggedIn()) {
      toast("请先登录流放实验室账号查看自己发布的分享");
      if (HOST && typeof HOST.openAccountModal === "function") HOST.openAccountModal();
      return;
    }
    STATE.mine = !STATE.mine;
    loadShares(1);
  }

  let _searchDebounce = null;
  function onSearchInput(val) {
    STATE.q = String(val || "");
    clearTimeout(_searchDebounce);
    _searchDebounce = setTimeout(() => loadShares(1), 360);
  }

  async function submitSearchOrCode() {
    const inp = document.getElementById("comm-search-inp");
    const raw = String(inp?.value || STATE.q || "").trim();
    STATE.q = raw;
    if (/^P2L-[A-Z0-9]{6,8}$/i.test(raw)) {
      await openDetailModal(raw.toUpperCase());
      return;
    }
    await loadShares(1);
  }

  function prevPage() {
    if (STATE.page > 1) loadShares(STATE.page - 1);
  }

  function nextPage() {
    const totalPages = Math.max(1, Math.ceil(STATE.total / STATE.limit));
    if (STATE.page < totalPages) loadShares(STATE.page + 1);
  }

  async function copyShareCode(code) {
    if (!code) return;
    if (HOST && typeof HOST.copyRaw === "function") {
      await HOST.copyRaw(code, `分享码 ${code}`);
    } else if (HOST && typeof HOST.apiCall === "function") {
      await HOST.apiCall("copy_text", code);
      toast(`已复制分享码：${code}`);
    }
  }

  /* ==================== Detail Modal & Real 1-Click Direct Apply ==================== */
  async function openDetailModal(shareCode) {
    ensureModalsDom();
    const backdrop = document.getElementById("modal-comm-detail");
    const box = document.getElementById("comm-detail-box");
    if (!backdrop || !box) return;
    backdrop.hidden = false;
    box.innerHTML = `
      <div class="ov-modal-hdr"><strong>加载分享详情…</strong><button type="button" class="win-btn" onclick="PoE2DesktopCommunity.closeModals()">✕</button></div>
      <div class="ov-modal-body" style="padding:28px;text-align:center;color:var(--text-dim)">正在获取 ${esc(shareCode)} 完整配置内容…</div>`;

    try {
      const res = await apiFetch(`/api/community/shares/${encodeURIComponent(shareCode)}`);
      STATE.activeDetail = res.share || null;
      renderDetailModal();
    } catch (err) {
      box.innerHTML = `
        <div class="ov-modal-hdr"><strong>无法打开分享</strong><button type="button" class="win-btn" onclick="PoE2DesktopCommunity.closeModals()">✕</button></div>
        <div class="ov-modal-body stack" style="gap:10px">
          <div class="ov-err-box">${esc(err?.message || "加载失败")}</div>
        </div>
        <div class="ov-modal-ftr"><button type="button" class="btn btn-ghost btn-sm" onclick="PoE2DesktopCommunity.closeModals()">关闭</button></div>`;
    }
  }

  function buildPayloadPreviewHtml(share) {
    const p = share?.payload || {};
    const cat = share?.category || "";
    if (cat === "cn_prices") {
      const src = p.cn && !p.items ? p.cn : (p.custom_prices?.cn || p);
      const itemsObj = src.items || {};
      const entries = Object.entries(itemsObj);
      return `
        <div class="stack" style="gap:8px">
          <div class="row" style="gap:8px;flex-wrap:wrap">
            <span class="pill pill-gold mono">1D = ${src.de_rate > 0 ? `${src.de_rate}E` : "跟随实时"}</span>
            <span class="pill pill-cyan mono">1D = ${src.dc_rate > 0 ? `${src.dc_rate}C` : "跟随实时"}</span>
            <span class="pill mono">全局倍率 ×${src.global_mult || 1}</span>
            <span class="pill mono">共 ${entries.length} 条单品</span>
          </div>
          <div class="comm-preview-table-wrap">
            <table class="data-table">
              <thead><tr><th>物品</th><th>自定价格</th></tr></thead>
              <tbody>
                ${entries.slice(0, 30).map(([k, v]) => `
                  <tr>
                    <td><strong>${esc(v.name_cn || k)}</strong>${v.name_en && v.name_en !== v.name_cn ? ` <span class="dim" style="font-size:11px">${esc(v.name_en)}</span>` : ""}</td>
                    <td class="mono" style="color:var(--gold-bright)">${Number(v.value) === 0 ? "0（隐藏）" : `${v.value}${v.unit || "E"}`}</td>
                  </tr>`).join("") || `<tr><td colspan="2" class="dim" style="text-align:center">仅包含汇率与倍率设置</td></tr>`}
              </tbody>
            </table>
          </div>
          ${entries.length > 30 ? `<div class="dim" style="font-size:11.5px">…仅展示前 30 条，导入时将完整写入全部 ${entries.length} 条</div>` : ""}
          <div class="comm-import-mode-row">
            <span class="field-label" style="margin:0">导入方式：</span>
            <label class="row" style="gap:5px;cursor:pointer;font-size:12px">
              <input type="radio" name="comm-cn-mode" value="merge" ${STATE.cnImportMode === "merge" ? "checked" : ""} onchange="PoE2DesktopCommunity.setCnImportMode('merge')" style="width:auto;accent-color:#D8A85A" />
              <span>合并写入（保留我其余自定）</span>
            </label>
            <label class="row" style="gap:5px;cursor:pointer;font-size:12px">
              <input type="radio" name="comm-cn-mode" value="overwrite" ${STATE.cnImportMode === "overwrite" ? "checked" : ""} onchange="PoE2DesktopCommunity.setCnImportMode('overwrite')" style="width:auto;accent-color:#D8A85A" />
              <span>整表替换当前国服物价</span>
            </label>
          </div>
        </div>`;
    }

    if (cat === "patch_config") {
      const opts = p.price_patch_options || p;
      const cr = opts.custom_rules || {};
      const mapCnt = Object.keys(cr.map_overrides || {}).length;
      const gearCnt = (cr.gear_highlights || []).length;
      const kwCnt = (cr.custom_keywords || []).length;
      return `
        <div class="comm-preview-well stack" style="gap:6px;font-size:12px">
          <div>图标风格：<strong class="mono">${esc(opts.icon_style || "banana_art")}</strong> · 词缀模式：<strong class="mono">${esc(opts.csd_mode || "color_and_tag")}</strong> · 名牌格式：<strong class="mono">${esc(opts.style || "prefix")}</strong></div>
          <div>多币阶梯：<strong class="mono">${esc(opts.price_currency_cfg?.preset || "dce")}</strong> · 最低显价门槛：<strong class="mono">≥ ${opts.min_exalted ?? 1}E</strong></div>
          <div>BD 词缀定制：高危地图覆写 <strong class="mono">${mapCnt}</strong> 项 · 装备高亮 <strong class="mono">${gearCnt}</strong> 项 · 自由关键词 <strong class="mono">${kwCnt}</strong> 条</div>
          <div class="dim">导入后将自动合并到本机补丁配置并刷新补丁工坊界面（绝不覆盖你的游戏目录与个人隐私设置）。</div>
        </div>`;
    }

    if (cat === "loot_filter") {
      const cfg = p.filter_config || p;
      return `
        <div class="comm-preview-well stack" style="gap:6px;font-size:12px">
          <div>严格度：<strong class="mono">L${cfg.strictness ?? 2}</strong> · 主题：<strong class="mono">${esc(cfg.theme || "default")}</strong> · 语系：<strong class="mono">${esc(cfg.server_lang || "global_en")}</strong></div>
          <div>自定义规则数：<strong class="mono">${Array.isArray(cfg.custom_rules) ? cfg.custom_rules.length : 0}</strong> 条 · 显价防冲突：<strong>${cfg.compat_price_patch ? "已开启" : "关闭"}</strong></div>
          <div class="dim">点击下方「一键装入过滤」将直接载入掉落过滤工坊并安装到游戏目录（自动尝试热重载）。</div>
        </div>`;
    }

    if (cat === "waystone_regex") {
      const presets = Array.isArray(p.presets) ? p.presets : [];
      const single = String(p.regex || p.text || "").trim();
      return `
        <div class="stack" style="gap:6px">
          ${presets.length
            ? presets.slice(0, 10).map((pr) => `
                <div class="comm-preview-well" style="padding:8px 10px">
                  <div class="row-between" style="margin-bottom:4px">
                    <strong style="font-size:12.5px;color:var(--gold-bright)">${esc(pr.name || "未命名方案")}</strong>
                    <span class="pill" style="font-size:10px">${pr.lang === "en" ? "EN" : "简中"} · ${String(pr.text || "").length}字</span>
                  </div>
                  <div class="mono selectable" style="font-size:11.5px;word-break:break-all;color:var(--cyan-bright)">${esc(pr.text || pr.custom_text || "")}</div>
                </div>`).join("")
            : (single
              ? `<div class="comm-preview-well mono selectable" style="font-size:12px;word-break:break-all;color:var(--cyan-bright)">${esc(single)}</div>`
              : `<div class="dim">暂无可预览的正则内容</div>`)}
        </div>`;
    }

    if (cat === "build" || cat === "damage_formula") {
      const txt = p.summary_md || p.pob_code || p.formula_text || JSON.stringify(p, null, 2);
      return `
        <div class="stack" style="gap:6px">
          <pre class="comm-preview-pre mono selectable">${esc(String(txt).slice(0, 4000))}</pre>
          <div class="dim" style="font-size:11.5px">支持直接复制文本 / PoB 代码，或点下方按钮在流放实验室网页版中打开完整交互视图。</div>
        </div>`;
    }

    return `<pre class="comm-preview-pre mono selectable">${esc(JSON.stringify(p, null, 2).slice(0, 3000))}</pre>`;
  }

  function renderDetailModal() {
    const s = STATE.activeDetail;
    const box = document.getElementById("comm-detail-box");
    if (!s || !box) return;
    const catMeta = CAT_MAP[s.category] || { icon: "📦", label: s.category_label || s.category };
    const isWebViewType = s.category === "build" || s.category === "damage_formula";

    box.innerHTML = `
      <div class="ov-modal-hdr">
        <div class="row" style="gap:8px;min-width:0">
          <span class="pill">${catMeta.icon} ${esc(catMeta.label)}</span>
          <strong style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(s.title)}</strong>
          <span class="comm-code-chip mono" onclick="PoE2DesktopCommunity.copyShareCode('${esc(s.share_code)}')">${esc(s.share_code)}</span>
        </div>
        <button type="button" class="win-btn" onclick="PoE2DesktopCommunity.closeModals()" aria-label="关闭">✕</button>
      </div>

      <div class="ov-modal-body stack" style="gap:11px;max-height:68vh;overflow-y:auto">
        <div class="row-between" style="font-size:12px">
          <span>作者：<strong>${esc(s.author_name || "流放者")}</strong> · ${esc(REALM_LABELS[s.realm] || s.realm)} · v${esc(s.game_version || "1.0")}</span>
          <span class="dim mono">♥ ${Number(s.likes_count || 0)} · 📥 ${Number(s.imports_count || 0)} · ${esc(fmtRelTime(s.created_at))}</span>
        </div>
        ${s.status === "warning" ? `<div class="ov-err-box">⚠ 该分享近期收到了较多玩家纠错反馈，导入后请务必自行实测确认。</div>` : ""}
        ${s.summary ? `<div style="font-size:12.5px;line-height:1.6;color:var(--text-main)">${esc(s.summary)}</div>` : ""}
        ${buildPayloadPreviewHtml(s)}
      </div>

      <div class="ov-modal-ftr row-between" style="flex-wrap:wrap;gap:8px">
        <div class="row" style="gap:6px">
          <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2DesktopCommunity.copyShareCode('${esc(s.share_code)}')">复制分享码</button>
          <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2DesktopCommunity.openOnWeb('${esc(s.share_code)}')">在网页端打开 ↗</button>
          ${!s.is_owner ? `<button type="button" class="btn btn-ghost btn-sm" onclick="PoE2DesktopCommunity.openReportModal('${esc(s.share_code)}')">纠错反馈</button>` : ""}
        </div>
        <div class="row" style="gap:8px">
          <button type="button" class="btn btn-ghost" onclick="PoE2DesktopCommunity.closeModals()">关闭</button>
          ${isWebViewType
            ? `<button type="button" class="btn btn-primary" onclick="PoE2DesktopCommunity.applyDetailShare()">复制核心内容并记录导入</button>`
            : `<button type="button" class="btn btn-primary" id="btn-comm-detail-apply" onclick="PoE2DesktopCommunity.applyDetailShare()">⚡ 一键直接导入应用</button>`}
        </div>
      </div>
    `;
  }

  function setCnImportMode(mode) {
    STATE.cnImportMode = mode === "overwrite" ? "overwrite" : "merge";
  }

  async function quickImportShare(shareCode, category) {
    if (category === "build" || category === "damage_formula") {
      await openDetailModal(shareCode);
      return;
    }
    try {
      const res = await apiFetch(`/api/community/shares/${encodeURIComponent(shareCode)}/import`, {
        method: "POST",
      });
      const share = res.share;
      if (!share) throw new Error("未返回分享数据");
      bumpCardImportCount(shareCode, res.imports_count);
      await executeDesktopApply(share, "merge");
    } catch (err) {
      toast(err?.message || "导入失败");
    }
  }

  async function applyDetailShare() {
    const s = STATE.activeDetail;
    if (!s) return;
    const btn = document.getElementById("btn-comm-detail-apply");
    if (btn) { btn.disabled = true; btn.textContent = "应用中…"; }
    try {
      const res = await apiFetch(`/api/community/shares/${encodeURIComponent(s.share_code)}/import`, {
        method: "POST",
      });
      const fullShare = res.share || s;
      bumpCardImportCount(s.share_code, res.imports_count);
      await executeDesktopApply(fullShare, STATE.cnImportMode);
      closeModals();
    } catch (err) {
      toast(err?.message || "导入应用失败");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "⚡ 一键直接导入应用"; }
    }
  }

  function bumpCardImportCount(code, newCount) {
    const item = STATE.items.find((x) => x.share_code === code);
    if (item && Number.isFinite(Number(newCount))) {
      item.imports_count = Number(newCount);
      renderList();
    }
  }

  function showPostImportBanner(html) {
    const el = document.getElementById("comm-applied-banner");
    if (!el) return;
    el.innerHTML = html;
    el.hidden = false;
  }

  async function executeDesktopApply(share, cnMode = "merge") {
    const cat = share.category;
    const payload = share.payload || {};

    if (cat === "cn_prices") {
      if (!window.PoE2CustomPrices || typeof window.PoE2CustomPrices.importSharePayload !== "function") {
        toast("自定义物价模块未加载");
        return;
      }
      const r = window.PoE2CustomPrices.importSharePayload(payload, cnMode, share.realm === "global" ? "global" : "cn");
      if (!r.ok) {
        toast(r.error || "导入物价失败");
        return;
      }
      toast(`已导入「${share.title}」（${r.imported_count} 条单品，当前共 ${r.total_count} 条）！`);
      showPostImportBanner(`
        <div class="row" style="gap:8px;flex:1;min-width:0">
          <span class="pill pill-emerald">✓ 已导入国服物价</span>
          <span><strong>${esc(share.title)}</strong> 已写入本机自定义物价（共 ${r.total_count} 项），是否立即写入游戏客户端？</span>
        </div>
        <div class="row" style="gap:6px">
          <button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.refreshPricePatchNow()">⚡ 2秒仅刷市价写入游戏</button>
          <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2OverlayUI.switchTab('patches');PoE2OverlayUI.switchSubTab('patches','custom_prices')">去自定义物价微调</button>
          <button type="button" class="btn btn-ghost btn-sm" onclick="document.getElementById('comm-applied-banner').hidden=true">关闭</button>
        </div>
      `);
      return;
    }

    if (cat === "patch_config") {
      if (HOST && typeof HOST.applyImportedPatchConfig === "function") {
        await HOST.applyImportedPatchConfig(payload);
        toast(`已导入补丁配置「${share.title}」！前往补丁工坊点「写入补丁」即可生效`);
        showPostImportBanner(`
          <div class="row" style="gap:8px;flex:1;min-width:0">
            <span class="pill pill-emerald">✓ 已套用补丁配置</span>
            <span><strong>${esc(share.title)}</strong> 已同步到客户端补丁工坊（含通货阶梯与 BD 词缀定制）。</span>
          </div>
          <div class="row" style="gap:6px">
            <button type="button" class="btn btn-primary btn-sm" onclick="PoE2OverlayUI.switchTab('patches');PoE2OverlayUI.switchSubTab('patches','price_patch')">前往补丁工坊写入</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="document.getElementById('comm-applied-banner').hidden=true">关闭</button>
          </div>
        `);
      }
      return;
    }

    if (cat === "loot_filter") {
      if (HOST && typeof HOST.applyImportedFilterConfig === "function") {
        const r = await HOST.applyImportedFilterConfig(payload, share.title);
        if (r && r.ok) {
          toast(r.message || `已导入并安装掉落过滤「${share.title}」！`);
          showPostImportBanner(`
            <div class="row" style="gap:8px;flex:1;min-width:0">
              <span class="pill pill-emerald">✓ 已装入掉落过滤</span>
              <span><strong>${esc(share.title)}</strong> 已载入掉落过滤工坊${r.installed ? "并写入游戏过滤目录" : ""}。</span>
            </div>
            <div class="row" style="gap:6px">
              <button type="button" class="btn btn-cyan btn-sm" onclick="PoE2OverlayUI.switchTab('patches');PoE2OverlayUI.switchSubTab('patches','filter')">打开过滤工坊查看</button>
              <button type="button" class="btn btn-ghost btn-sm" onclick="document.getElementById('comm-applied-banner').hidden=true">关闭</button>
            </div>
          `);
        } else {
          toast(r?.error || "安装过滤失败，已为你切到掉落过滤工坊");
        }
      }
      return;
    }

    if (cat === "waystone_regex") {
      if (HOST && typeof HOST.importWaystoneRegexBundle === "function") {
        const r = await HOST.importWaystoneRegexBundle(payload, share.title);
        toast(`已导入 ${r.added || 1} 套引路石正则并复制当前正则到剪贴板！`);
        showPostImportBanner(`
          <div class="row" style="gap:8px;flex:1;min-width:0">
            <span class="pill pill-emerald">✓ 已导入引路石正则</span>
            <span><strong>${esc(share.title)}</strong> 已存入「指令 · 正则 · 换汇」，当前正则已复制到剪贴板！</span>
          </div>
          <div class="row" style="gap:6px">
            <button type="button" class="btn btn-cyan btn-sm" onclick="PoE2OverlayUI.switchTab('macros')">查看正则方案</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="document.getElementById('comm-applied-banner').hidden=true">关闭</button>
          </div>
        `);
      }
      return;
    }

    // build / damage_formula: copy core text + offer web open
    const copyStr = String(payload.pob_code || payload.summary_md || payload.formula_text || JSON.stringify(payload, null, 2));
    if (HOST && typeof HOST.copyRaw === "function") {
      await HOST.copyRaw(copyStr, share.title);
    } else if (HOST && typeof HOST.apiCall === "function") {
      await HOST.apiCall("copy_text", copyStr);
      toast(`已复制「${share.title}」内容到剪贴板`);
    }
  }

  function openOnWeb(shareCode) {
    const url = `${getServerBase()}/?community=${encodeURIComponent(shareCode)}`;
    if (HOST && typeof HOST.apiCall === "function") {
      HOST.apiCall("open_external_url", url);
    } else {
      window.open(url, "_blank");
    }
  }

  /* ==================== Like, Report Error & Delete ==================== */
  async function toggleLike(shareCode, btnEl) {
    if (!isLoggedIn()) {
      toast("请先登录流放实验室账号后点赞支持");
      if (HOST && typeof HOST.openAccountModal === "function") HOST.openAccountModal();
      return;
    }
    try {
      const res = await apiFetch(`/api/community/shares/${encodeURIComponent(shareCode)}/like`, { method: "POST" });
      const item = STATE.items.find((x) => x.share_code === shareCode);
      if (item) {
        item.liked_by_me = Boolean(res.liked);
        item.likes_count = Number(res.likes_count ?? item.likes_count);
      }
      if (btnEl) {
        btnEl.classList.toggle("is-liked", Boolean(res.liked));
        btnEl.innerHTML = `<span>${res.liked ? "♥" : "♡"}</span><span class="mono">${Number(res.likes_count || 0)}</span>`;
      }
    } catch (err) {
      toast(err?.message || "操作失败");
    }
  }

  function _lookupShareTitle(shareCode, fallback) {
    if (fallback) return fallback;
    if (STATE.activeDetail && STATE.activeDetail.share_code === shareCode) return STATE.activeDetail.title || shareCode;
    const hit = STATE.items.find((x) => x.share_code === shareCode);
    return hit?.title || shareCode;
  }

  function openReportModal(shareCode, title) {
    if (!isLoggedIn()) {
      toast("请先登录流放实验室账号后提交纠错反馈");
      if (HOST && typeof HOST.openAccountModal === "function") HOST.openAccountModal();
      return;
    }
    ensureModalsDom();
    const resolvedTitle = _lookupShareTitle(shareCode, title);
    STATE.reportTarget = { share_code: shareCode, title: resolvedTitle };
    STATE.reportReason = "outdated_price";
    STATE.reportSubmitting = false;

    const backdrop = document.getElementById("modal-comm-report");
    const box = document.getElementById("comm-report-box");
    if (!backdrop || !box) return;
    backdrop.hidden = false;

    box.innerHTML = `
      <div class="ov-modal-hdr">
        <strong>🛠️ 纠错反馈 · ${esc(shareCode)}</strong>
        <button type="button" class="win-btn" onclick="PoE2DesktopCommunity.closeModals()">✕</button>
      </div>
      <div class="ov-modal-body stack" style="gap:11px">
        <div class="muted" style="font-size:12px">反馈对象：<strong style="color:var(--text-main)">${esc(resolvedTitle)}</strong></div>
        <div>
          <div class="field-label">问题类型</div>
          <div class="comm-reason-pills" id="comm-report-reasons">
            ${REPORT_REASONS.map((r) => `
              <button type="button" class="wish-choice-pill ${STATE.reportReason === r.code ? "active" : ""}" aria-pressed="${STATE.reportReason === r.code ? "true" : "false"}" data-rc="${esc(r.code)}" onclick="PoE2DesktopCommunity.selectReportReason('${esc(r.code)}')">${esc(r.label)}</button>
            `).join("")}
          </div>
        </div>
        <div>
          <label class="field-label" for="comm-report-detail">具体说明（选填，方便管理员或作者核对）</label>
          <textarea id="comm-report-detail" rows="3" maxlength="500" placeholder="例如：当前国服神圣石已涨至 220E，该表还是上周价格 / 某条过滤规则报错…"></textarea>
        </div>
        <div id="comm-report-err" class="ov-err-box" hidden></div>
      </div>
      <div class="ov-modal-ftr row-between">
        <span class="dim" style="font-size:11.5px">收到较多异常反馈将自动提醒并交由管理员审核整理</span>
        <div class="row" style="gap:8px">
          <button type="button" class="btn btn-ghost" onclick="PoE2DesktopCommunity.closeModals()">取消</button>
          <button type="button" class="btn btn-primary" id="btn-comm-report-sub" onclick="PoE2DesktopCommunity.submitReport()">提交纠错</button>
        </div>
      </div>
    `;
  }

  function selectReportReason(code) {
    STATE.reportReason = code;
    document.querySelectorAll("#comm-report-reasons [data-rc]").forEach((b) => {
      const on = b.dataset.rc === code;
      b.classList.toggle("active", on);
      b.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  async function submitReport() {
    if (!STATE.reportTarget || STATE.reportSubmitting) return;
    const detail = String(document.getElementById("comm-report-detail")?.value || "").trim();
    const errEl = document.getElementById("comm-report-err");
    const btn = document.getElementById("btn-comm-report-sub");
    if (errEl) errEl.hidden = true;
    STATE.reportSubmitting = true;
    if (btn) { btn.disabled = true; btn.textContent = "提交中…"; }
    try {
      await apiFetch(`/api/community/shares/${encodeURIComponent(STATE.reportTarget.share_code)}/report`, {
        method: "POST",
        body: JSON.stringify({
          reason_code: STATE.reportReason || "other",
          detail,
        }),
      });
      toast("感谢你的纠错反馈！我们会尽快核查整理～");
      closeModals();
      loadShares(STATE.page);
    } catch (err) {
      if (errEl) {
        errEl.textContent = err?.message || "提交纠错失败";
        errEl.hidden = false;
      }
    } finally {
      STATE.reportSubmitting = false;
      if (btn) { btn.disabled = false; btn.textContent = "提交纠错"; }
    }
  }

  async function deleteOwnShare(shareCode, title) {
    const resolvedTitle = _lookupShareTitle(shareCode, title);
    if (!window.confirm(`确定删除你发布的分享「${resolvedTitle}」(${shareCode}) 吗？删除后无法恢复。`)) return;
    try {
      await apiFetch(`/api/community/shares/${encodeURIComponent(shareCode)}`, { method: "DELETE" });
      toast(`已删除分享 ${shareCode}`);
      loadShares(STATE.page);
    } catch (err) {
      toast(err?.message || "删除失败");
    }
  }

  /* ==================== 1-Click Publish Current Desktop Configs Modal ==================== */
  function buildDesktopSourceSnapshot(sourceKey) {
    const st = getHostState();
    const curRealm = st?.config?.realm === "cn" ? "cn" : "global";

    if (sourceKey === "cn_prices") {
      const sk = STATE.publishPriceSlot === "global" ? "global" : "cn";
      const payload = window.PoE2CustomPrices && typeof window.PoE2CustomPrices.exportSharePayload === "function"
        ? window.PoE2CustomPrices.exportSharePayload(sk)
        : { realm: sk, items: {}, de_rate: 0, dc_rate: 0, global_mult: 1.0, category_mults: {} };
      const cnt = Object.keys(payload.items || {}).length;
      const ratePart = payload.de_rate > 0 ? `1D=${payload.de_rate}E` : "跟随实时汇率";
      const dateStr = new Date().toISOString().slice(5, 10);
      return {
        category: "cn_prices",
        realm: sk,
        defaultTitle: `${sk === "cn" ? "国服" : "国际服"}自用物价表 (${dateStr} · ${ratePart} · ${cnt}项)`,
        defaultSummary: `包含 ${cnt} 项自定义单品物价（${ratePart}，全局倍率 ×${payload.global_mult || 1}），适配客户端物价补丁、过滤分档与 Ctrl+D 查价联动。`,
        previewText: `已自动采集当前「${sk === "cn" ? "腾讯国服 CN" : "国际服"}」自定义物价：共 ${cnt} 条单品 · ${ratePart} · ${Object.keys(payload.category_mults || {}).length} 类倍率（零隐私字段）`,
        payload,
        ready: cnt > 0 || payload.de_rate > 0 || payload.dc_rate > 0 || Math.abs((payload.global_mult || 1) - 1) >= 0.01,
        emptyWarn: "当前尚未填写任何自定义物价或汇率，请先前往「补丁工坊 → 自定义物价」录入后再发布。",
      };
    }

    if (sourceKey === "patch_config") {
      const opts = HOST && typeof HOST.exportSanitizedPatchConfig === "function"
        ? HOST.exportSanitizedPatchConfig()
        : {};
      const cr = opts.custom_rules || {};
      const ruleTotal = Object.keys(cr.map_overrides || {}).length + (cr.gear_highlights || []).length + (cr.custom_keywords || []).length;
      return {
        category: "patch_config",
        realm: curRealm,
        defaultTitle: `PoE2 1.0 自用补丁配置（${opts.price_currency_cfg?.preset || "三币阶梯"} · ${ruleTotal}条词缀定制）`,
        defaultSummary: `包含图标风格、物价通货阶梯、词缀染色与 ${ruleTotal} 条高危/高亮 BD 定制，已自动剥离游戏目录与敏感信息。`,
        previewText: `已自动打包当前客户端补丁开关、通货单位阶梯（${opts.price_currency_cfg?.preset || "dce"}）与 ${ruleTotal} 条 BD 词缀规则（零目录路径 / 零 Cookie）`,
        payload: { price_patch_options: opts },
        ready: Object.keys(opts).length > 0,
        emptyWarn: "暂未读取到补丁配置。",
      };
    }

    if (sourceKey === "waystone_regex") {
      const bundle = HOST && typeof HOST.exportWaystoneRegexBundle === "function"
        ? HOST.exportWaystoneRegexBundle()
        : { presets: [], regex: "", lang: "cn" };
      const cnt = (bundle.presets || []).length;
      return {
        category: "waystone_regex",
        realm: bundle.lang === "en" ? "global" : "cn",
        defaultTitle: `引路石避坑高收益正则合集（${cnt || 1} 套 · ${bundle.lang === "en" ? "国际服英文" : "国服简中"}）`,
        defaultSummary: `一键导入即用，支持 PoE2 仓库 250 字符内极速筛图。`,
        previewText: cnt > 0
          ? `已自动采集 ${cnt} 套已保存引路石正则方案 + 当前编辑器正则`
          : (bundle.regex ? `已采集当前编辑器正则（${bundle.regex.length} 字符）` : "当前正则为空"),
        payload: bundle,
        ready: cnt > 0 || Boolean(bundle.regex),
        emptyWarn: "当前尚未勾选或保存任何引路石正则，请先去「指令 · 正则 · 换汇」配置。",
      };
    }

    // loot_filter
    const fCfg = HOST && typeof HOST.getFilterProConfig === "function"
      ? HOST.getFilterProConfig()
      : null;
    const ruleCnt = Array.isArray(fCfg?.custom_rules) ? fCfg.custom_rules.length : 0;
    return {
      category: "loot_filter",
      realm: fCfg?.server_lang === "cn_zh" ? "cn" : "global",
      defaultTitle: `PoE2 1.0 掉落过滤方案（严格度 L${fCfg?.strictness ?? 2} · ${ruleCnt}条自定规则）`,
      defaultSummary: `含完整分档阈值、字号缩放与 ${ruleCnt} 条自定义高亮规则，已自动剔除本地大音频二进制。`,
      previewText: fCfg
        ? `已自动采集掉落过滤配置：严格度 L${fCfg.strictness ?? 2} · 主题 ${fCfg.theme || "默认"} · ${ruleCnt} 条自定规则`
        : "尚未在掉落过滤工坊中保存过本地配置",
      payload: fCfg ? { filter_config: fCfg } : {},
      ready: Boolean(fCfg),
      emptyWarn: "请先打开一次「客户端补丁工坊 → 掉落过滤工坊」加载或调整过滤方案后再发布。",
    };
  }

  function openPublishModal(defaultSource = "cn_prices", opts = {}) {
    ensureModalsDom();
    if (["cn_prices", "patch_config", "waystone_regex", "loot_filter"].includes(defaultSource)) {
      STATE.publishSource = defaultSource;
    } else {
      STATE.publishSource = "cn_prices";
    }
    if (opts && opts.slot) {
      STATE.publishPriceSlot = opts.slot === "global" ? "global" : "cn";
    }
    STATE.publishResult = null;
    STATE.publishSubmitting = false;

    const backdrop = document.getElementById("modal-comm-publish");
    if (backdrop) backdrop.hidden = false;
    renderPublishModal(true);
  }

  function selectPublishSource(srcKey) {
    STATE.publishSource = srcKey;
    renderPublishModal(true);
  }

  function selectPublishPriceSlot(slotKey) {
    STATE.publishPriceSlot = slotKey === "global" ? "global" : "cn";
    renderPublishModal(true);
  }

  function renderPublishModal(prefillText = false) {
    const box = document.getElementById("comm-publish-box");
    if (!box) return;

    if (!isLoggedIn()) {
      box.innerHTML = `
        <div class="ov-modal-hdr">
          <strong>☁ 发布当前桌面配置到社区</strong>
          <button type="button" class="win-btn" onclick="PoE2DesktopCommunity.closeModals()">✕</button>
        </div>
        <div class="ov-modal-body stack" style="gap:12px;text-align:center;padding:24px 18px">
          <div style="font-size:14.5px;font-weight:700;color:var(--gold-bright)">登录后即可一键分享配置给全服流放者</div>
          <div class="muted" style="font-size:12.5px">登录流放实验室账号后，可一键发布你的国服物价表、补丁配置、掉落过滤与引路石正则，自动生成专属分享码 P2L-XXXXXX。</div>
          <div class="row" style="justify-content:center;gap:8px;margin-top:4px">
            <button type="button" class="btn btn-primary" onclick="PoE2DesktopCommunity.closeModals();PoE2OverlayUI.openAccountModal()">立即登录 / 15秒免费注册</button>
            <button type="button" class="btn btn-ghost" onclick="PoE2DesktopCommunity.closeModals()">稍后再说</button>
          </div>
        </div>`;
      return;
    }

    if (STATE.publishResult) {
      const sh = STATE.publishResult;
      const webUrl = `${getServerBase()}/?community=${encodeURIComponent(sh.share_code)}`;
      box.innerHTML = `
        <div class="ov-modal-hdr">
          <strong>🎉 分享发布成功！</strong>
          <button type="button" class="win-btn" onclick="PoE2DesktopCommunity.closeModals()">✕</button>
        </div>
        <div class="ov-modal-body stack" style="gap:12px">
          <div class="comm-success-card">
            <div style="font-weight:700;color:var(--emerald);font-size:14px">已发布至流放实验室社区广场</div>
            <div class="comm-big-code mono selectable">${esc(sh.share_code)}</div>
            <div class="dim" style="font-size:12px">群友在桌面端或网页端社区输入此分享码，即可 1 秒一键导入！</div>
          </div>
          <div>
            <label class="field-label">网页直达链接</label>
            <input type="text" class="mono selectable" readonly value="${esc(webUrl)}" />
          </div>
        </div>
        <div class="ov-modal-ftr row-between">
          <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2DesktopCommunity.openOnWeb('${esc(sh.share_code)}')">在网页端查看 ↗</button>
          <div class="row" style="gap:8px">
            <button type="button" class="btn btn-cyan" onclick="PoE2DesktopCommunity.copyShareCode('${esc(sh.share_code)}')">复制分享码</button>
            <button type="button" class="btn btn-primary" onclick="PoE2DesktopCommunity.closeModals();PoE2DesktopCommunity.loadShares(1)">完成</button>
          </div>
        </div>`;
      return;
    }

    const snap = buildDesktopSourceSnapshot(STATE.publishSource);
    const sources = [
      { id: "cn_prices", icon: "💱", title: "我当前的国服自定义物价", sub: "汇率 + 品类倍率 + 单品" },
      { id: "patch_config", icon: "🎨", title: "我当前的客户端补丁配置", sub: "多币阶梯 + 图标 + BD 定制" },
      { id: "waystone_regex", icon: "🔍", title: "我当前的引路石正则方案", sub: "已保存避坑/高收益正则" },
      { id: "loot_filter", icon: "🎯", title: "我当前的掉落过滤方案", sub: "分档阈值 + 自定义高亮规则" },
    ];

    const prevTitle = prefillText ? snap.defaultTitle : (document.getElementById("comm-pub-title")?.value ?? snap.defaultTitle);
    const prevSum = prefillText ? snap.defaultSummary : (document.getElementById("comm-pub-summary")?.value ?? snap.defaultSummary);
    const prevRealm = prefillText ? snap.realm : (document.getElementById("comm-pub-realm")?.value ?? snap.realm);

    box.innerHTML = `
      <div class="ov-modal-hdr">
        <strong>☁ 一键发布当前桌面配置到社区</strong>
        <button type="button" class="win-btn" onclick="PoE2DesktopCommunity.closeModals()">✕</button>
      </div>
      <div class="ov-modal-body stack" style="gap:11px;max-height:70vh;overflow-y:auto">
        <div>
          <div class="field-label">1. 选择要分享的当前桌面配置（自动脱敏，绝不含目录路径 / POESESSID / Token）</div>
          <div class="comm-pub-src-grid">
            ${sources.map((src) => `
              <button type="button" class="comm-pub-src-card ${STATE.publishSource === src.id ? "active" : ""}" onclick="PoE2DesktopCommunity.selectPublishSource('${src.id}')">
                <span class="comm-pub-src-ico">${src.icon}</span>
                <div style="min-width:0;text-align:left">
                  <div class="comm-pub-src-title">${esc(src.title)}</div>
                  <div class="comm-pub-src-sub">${esc(src.sub)}</div>
                </div>
              </button>`).join("")}
          </div>
          ${STATE.publishSource === "cn_prices" ? `
            <div class="row" style="gap:8px;margin-top:7px;font-size:12px">
              <span class="dim">物价槽位：</span>
              <button type="button" class="btn btn-sm ${STATE.publishPriceSlot === "cn" ? "btn-cyan" : "btn-ghost"}" onclick="PoE2DesktopCommunity.selectPublishPriceSlot('cn')">腾讯国服 CN</button>
              <button type="button" class="btn btn-sm ${STATE.publishPriceSlot === "global" ? "btn-cyan" : "btn-ghost"}" onclick="PoE2DesktopCommunity.selectPublishPriceSlot('global')">国际服 Global</button>
            </div>` : ""}
        </div>

        <div class="${snap.ready ? "comm-preview-well" : "ov-err-box"}" style="font-size:12px">
          ${esc(snap.ready ? snap.previewText : snap.emptyWarn)}
        </div>

        <div class="grid-equal" style="gap:10px">
          <div style="grid-column:1 / -1">
            <label class="field-label" for="comm-pub-title">2. 分享标题 *</label>
            <input type="text" id="comm-pub-title" maxlength="120" value="${esc(prevTitle)}" placeholder="简明说明适用场景与特色（2–120字）" />
          </div>
          <div>
            <label class="field-label" for="comm-pub-realm">适用服区</label>
            <select id="comm-pub-realm">
              <option value="cn" ${prevRealm === "cn" ? "selected" : ""}>腾讯国服 CN</option>
              <option value="global" ${prevRealm === "global" ? "selected" : ""}>国际服 Global</option>
              <option value="both" ${prevRealm === "both" ? "selected" : ""}>双服通用</option>
            </select>
          </div>
          <div>
            <label class="field-label" for="comm-pub-tags">标签（空格或逗号分隔，选填）</label>
            <input type="text" id="comm-pub-tags" maxlength="80" placeholder="如：国服开荒 1.0 速刷 搬砖" />
          </div>
          <div style="grid-column:1 / -1">
            <label class="field-label" for="comm-pub-summary">简介与使用建议（选填）</label>
            <textarea id="comm-pub-summary" rows="3" maxlength="600" placeholder="说说这套物价/配置的整理时间、适用流派或注意事项…">${esc(prevSum)}</textarea>
          </div>
        </div>

        <label class="comm-disclaimer-check">
          <input type="checkbox" id="comm-pub-ack" style="width:auto;accent-color:#D8A85A;margin-top:2px" />
          <span><strong>我已阅读并同意「${esc(DISCLAIMER_TITLE)}」</strong>：本人分享的内容系结合自身游戏环境整理，仅供流放者们交流参考，不含广告灌水、恶意内容或个人隐私信息。</span>
        </label>

        <div id="comm-pub-err" class="ov-err-box" hidden></div>
      </div>

      <div class="ov-modal-ftr row-between">
        <span class="dim" style="font-size:11.5px">发布后将立即生成可一键导入的 P2L 分享码</span>
        <div class="row" style="gap:8px">
          <button type="button" class="btn btn-ghost" onclick="PoE2DesktopCommunity.closeModals()">取消</button>
          <button type="button" class="btn btn-primary" id="btn-comm-pub-sub" ${snap.ready ? "" : "disabled"} onclick="PoE2DesktopCommunity.submitPublish()">立即发布到社区</button>
        </div>
      </div>
    `;
  }

  async function submitPublish() {
    if (STATE.publishSubmitting) return;
    const errEl = document.getElementById("comm-pub-err");
    const btn = document.getElementById("btn-comm-pub-sub");
    const showErr = (m) => {
      if (errEl) { errEl.textContent = m; errEl.hidden = false; }
    };
    if (errEl) errEl.hidden = true;

    const title = String(document.getElementById("comm-pub-title")?.value || "").trim();
    const summary = String(document.getElementById("comm-pub-summary")?.value || "").trim();
    const realm = String(document.getElementById("comm-pub-realm")?.value || "cn").trim();
    const tagsRaw = String(document.getElementById("comm-pub-tags")?.value || "").trim();
    const ack = Boolean(document.getElementById("comm-pub-ack")?.checked);

    if (title.length < 2) {
      showErr("请填写 2 字以上的分享标题");
      return;
    }
    if (!ack) {
      showErr("发布前请先勾选同意「社区共建小贴士」");
      return;
    }

    const snap = buildDesktopSourceSnapshot(STATE.publishSource);
    if (!snap.ready) {
      showErr(snap.emptyWarn || "当前没有可发布的有效配置");
      return;
    }

    const tags = tagsRaw
      ? tagsRaw.split(/[\s,，、]+/).map((t) => t.trim()).filter(Boolean).slice(0, 8)
      : [];

    STATE.publishSubmitting = true;
    if (btn) { btn.disabled = true; btn.textContent = "发布中…"; }
    try {
      const res = await apiFetch("/api/community/shares", {
        method: "POST",
        body: JSON.stringify({
          category: snap.category,
          realm,
          game_version: "1.0",
          title,
          summary,
          tags,
          payload: snap.payload,
          acknowledged_disclaimer: true,
        }),
      });
      STATE.publishResult = res.share || { share_code: "P2L-OK" };
      toast(res.message || `分享发布成功！分享码：${STATE.publishResult.share_code}`);
      renderPublishModal(false);
    } catch (err) {
      showErr(err?.message || "发布失败，请稍后重试");
    } finally {
      STATE.publishSubmitting = false;
      if (btn) { btn.disabled = false; btn.textContent = "立即发布到社区"; }
    }
  }

  /* ==================== External Entrypoints & Lifecycle ==================== */
  function openHubFiltered(category) {
    STATE.category = String(category || "");
    if (HOST && typeof HOST.switchTab === "function") {
      HOST.switchTab("community");
    }
    mount();
    loadShares(1);
  }

  function onTabActivated() {
    mount();
  }

  function init(hostCtx) {
    HOST = hostCtx;
  }

  function syncFromHost() {
    // 账号登录/退出后刷新按钮状态或列表
    if (MOUNTED && !document.getElementById("modal-comm-publish")?.hidden) {
      renderPublishModal(false);
    }
  }

  window.PoE2DesktopCommunity = {
    init,
    mount,
    onTabActivated,
    syncFromHost,
    openHubFiltered,
    loadShares,
    setCategory,
    setRealmFilter,
    setSort,
    toggleMine,
    onSearchInput,
    submitSearchOrCode,
    prevPage,
    nextPage,
    copyShareCode,
    openDetailModal,
    setCnImportMode,
    quickImportShare,
    applyDetailShare,
    openOnWeb,
    toggleLike,
    openReportModal,
    selectReportReason,
    submitReport,
    deleteOwnShare,
    openPublishModal,
    selectPublishSource,
    selectPublishPriceSlot,
    submitPublish,
    closeModals,
  };
})();
