/* ==========================================================================
   流放实验室 · 玩家许愿池、通知中心、暗金庆祝弹窗与 Canvas 海报引擎
   暴露全局命名空间: window.PoE2Wishlist
   ========================================================================== */
(function (global) {
  "use strict";

  const PENDING_KEY = "poe2_wish_pending";
  const PENDING_TTL_MS = 30 * 60 * 1000;

  function getCurrentUser() {
    try {
      if (typeof CURRENT_USER !== "undefined" && CURRENT_USER) return CURRENT_USER;
    } catch (_) {}
    return global.CURRENT_USER || null;
  }

  const CATEGORIES = [
    { key: "desktop_overlay", label: "桌面悬浮助手" },
    { key: "client_patch", label: "客户端补丁与汉化" },
    { key: "filter_pro", label: "掉落过滤 Pro" },
    { key: "ai_craft_build", label: "AI 构筑与做装" },
    { key: "web_workshop", label: "网页工坊与查价" },
    { key: "bug_compat", label: "Bug 报错与兼容" },
  ];

  const CATEGORY_MAP = Object.fromEntries(CATEGORIES.map(c => [c.key, c.label]));

  const STATUSES = [
    { key: "pending", label: "待评估" },
    { key: "planned", label: "已采纳 · 排期中" },
    { key: "in_progress", label: "开发中" },
    { key: "shipped", label: "已上线" },
    { key: "declined", label: "暂缓" },
    { key: "merged", label: "已合并" },
  ];

  const STATUS_MAP = Object.fromEntries(STATUSES.map(s => [s.key, s.label]));

  const REALM_OPTIONS = [
    { key: "both", label: "全服通用" },
    { key: "global", label: "国际服 Global" },
    { key: "cn", label: "腾讯国服 CN" },
  ];

  const REALM_LABEL_MAP = {
    both: "全服通用",
    all: "全服通用",
    intl: "国际服",
    global: "国际服",
    cn: "腾讯国服",
  };

  const INTENT_OPTIONS = [
    { key: "scenario", label: "补充场景" },
    { key: "endorse", label: "附议支持" },
    { key: "verified", label: "实测反馈" },
  ];

  const INTENT_MAP = Object.fromEntries(INTENT_OPTIONS.map(x => [x.key, x.label]));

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

  const BADGE_ICON_MAP = {
    pioneer: "/static/badges/pioneer.png",
    cocreator: "/static/badges/cocreator.png",
    bug_hunter: "/static/badges/bug_hunter.png",
    catalyst: "/static/badges/catalyst.png",
    patch_partner: "/static/badges/patch_partner.png",
    founder: "/static/badges/founder.png",
    patron: "/static/badges/patron.png",
    guide_master: "/static/badges/guide_master.png",
  };

  const SVG = {
    upArrow: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5l7 9H5l7-9z" fill="currentColor" stroke="none"/></svg>',
    plus: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>',
    search: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="7"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>',
    comment: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>',
    image: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><polyline points="21 15 16 10 5 21"/></svg>',
    share: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><line x1="8.59" y1="13.51" x2="15.42" y2="17.49"/><line x1="15.41" y1="6.51" x2="8.59" y2="10.49"/></svg>',
    shield: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/><polyline points="9 12 11 14 15 10"/></svg>',
    sparkle: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l2.2 5.4L20 10.6l-5.8 2.2L12 18.2l-2.2-5.4L4 10.6l5.8-2.2L12 3z"/></svg>',
    close: '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>',
    poster: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><rect x="4" y="3" width="16" height="18" rx="2"/><line x1="8" y1="8" x2="16" y2="8"/><line x1="8" y1="12" x2="14" y2="12"/><circle cx="12" cy="16.5" r="1.5"/></svg>',
    copy: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>',
    arrowRight: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><line x1="5" y1="12" x2="19" y2="12"/><polyline points="12 5 19 12 12 19"/></svg>',
    upload: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>',
    user: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>',
    trash: '<svg class="ic ic-sm" viewBox="0 0 24 24" aria-hidden="true"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6"/><path d="M14 11v6"/></svg>',
  };

  const STATE = {
    mounted: false,
    view: "square", // square | roadmap | changelog
    filters: {
      category: "",
      status: "",
      realm: "",
      sort: "hot",
      prevSort: "hot",
      q: "",
      mine: false,
      page: 1,
      page_size: 20,
    },
    loadingList: false,
    wishes: [],
    total: 0,
    summary: {
      stats: {},
      roadmap: { planned: [], in_progress: [], shipped_recent: [] },
      changelog_versions: [],
      hall_of_fame: [],
    },
    activeWishId: null,
    activeDetail: null,
    loadingDetail: false,
    commentIntent: "scenario",
    confirmWithdraw: false,
    submit: {
      category: "desktop_overlay",
      realm_scope: "both",
      attachments: [],
      uploading: false,
      similarItems: [],
    },
    notifications: {
      unreadCount: 0,
      items: [],
      open: false,
      loading: false,
      celebration: null,
      celebrationAcked: false,
    },
    poster: {
      dataUrl: "",
      blob: null,
      filename: "poe2lab_wish_poster.png",
      shareText: "",
    },
  };

  let _searchTimer = null;
  let _similarTimer = null;
  let _workshopObserver = null;
  let _globalBound = false;

  /* ---------- 安全转义与工具函数 ---------- */
  function eHtml(s) {
    if (typeof global.escHtml === "function") return global.escHtml(s);
    return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }

  function eAttr(s) {
    if (typeof global.escAttr === "function") return global.escAttr(s);
    return eHtml(s).replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function safeUrl(u) {
    const raw = String(u || "").trim();
    if (!raw || /['"\\<>\s]/.test(raw)) return "";
    if (/^(\/uploads\/|\/static\/|\/api\/|https?:\/\/)/i.test(raw)) return raw;
    return "";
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
    let el = document.getElementById("wl-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "wl-toast";
      Object.assign(el.style, {
        position: "fixed",
        right: "20px",
        bottom: "20px",
        zIndex: "10080",
        padding: "9px 15px",
        borderRadius: "8px",
        background: "#1C1820",
        border: "1px solid var(--gold)",
        color: "var(--gold-strong)",
        fontSize: "13px",
        fontWeight: "600",
        boxShadow: "0 12px 28px rgba(4,3,6,0.68)",
      });
      document.body.appendChild(el);
    }
    el.textContent = String(msg || "");
    el.style.display = "block";
    clearTimeout(el._timer);
    el._timer = setTimeout(() => { el.style.display = "none"; }, 2500);
  }

  async function copyToClipboard(text, okMsg) {
    try {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(text);
        toast(okMsg || "已复制到剪贴板");
        return true;
      }
    } catch (_) {}
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      toast(okMsg || "已复制到剪贴板");
      return true;
    } catch (_) {
      toast("复制失败，请手动复制");
      return false;
    }
  }

  function formatRelativeTime(iso) {
    if (!iso) return "";
    const ts = Date.parse(String(iso).replace(" ", "T"));
    if (!Number.isFinite(ts)) return String(iso).slice(0, 10);
    const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
    if (diffSec < 60) return "刚刚";
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)} 分钟前`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)} 小时前`;
    if (diffSec < 86400 * 30) return `${Math.floor(diffSec / 86400)} 天前`;
    return String(iso).slice(0, 10);
  }

  function badgeCodeOf(obj) {
    if (!obj) return "";
    return String(obj.author_badge || obj.badge_code || obj.equipped_badge || "").trim();
  }

  function badgeLabelOf(obj) {
    if (!obj) return "";
    if (obj.author_badge_label) return String(obj.author_badge_label);
    if (obj.badge_label) return String(obj.badge_label);
    if (obj.equipped_badge_label) return String(obj.equipped_badge_label);
    const code = badgeCodeOf(obj);
    return (global.PoE2Badges && global.PoE2Badges.labelOf(code)) || BADGE_LABEL_MAP[code] || "";
  }

  function badgeIconOf(obj) {
    if (!obj) return "";
    const direct = obj.author_badge_icon || obj.badge_icon || obj.equipped_badge_icon || "";
    if (direct) return String(direct).trim();
    const code = badgeCodeOf(obj);
    return (global.PoE2Badges && global.PoE2Badges.iconUrl(code)) || BADGE_ICON_MAP[code] || "";
  }

  function renderAuthorBadgePill(obj) {
    const lbl = badgeLabelOf(obj);
    if (!lbl) return "";
    const icon = badgeIconOf(obj);
    const icHtml = icon ? `<img class="badge-inline-ic" src="${eAttr(icon)}" alt="" loading="lazy" />` : "";
    return `<span class="wl-author-badge" title="${eAttr("流放实验室荣誉勋章：" + lbl)}">${icHtml}<span>${eHtml(lbl)}</span></span>`;
  }

  function authorNameOf(obj) {
    return String(obj?.author_name || obj?.username || "流放者");
  }

  function wishVoted(w) {
    return Boolean(w && (w.has_voted || w.voted));
  }

  function wishAttachments(w) {
    const list = Array.isArray(w?.attachments) ? w.attachments : [];
    return list
      .map(item => (typeof item === "string" ? item : (item?.url || "")))
      .map(safeUrl)
      .filter(Boolean);
  }

  function notifMeta(n) {
    return (n && typeof n.meta === "object" && n.meta) ? n.meta : {};
  }

  function notifVersion(n) {
    const m = notifMeta(n);
    return String(n?.version || m.version || m.shipped_version || "").trim();
  }

  function notifBadgeList(n) {
    const m = notifMeta(n);
    if (Array.isArray(m.badges) && m.badges.length) {
      return m.badges
        .map(b => {
          const code = String(b?.code || "").trim();
          const label = String(b?.label || (global.PoE2Badges && global.PoE2Badges.labelOf(code)) || BADGE_LABEL_MAP[code] || "").trim();
          const icon = String(b?.icon || (global.PoE2Badges && global.PoE2Badges.iconUrl(code)) || BADGE_ICON_MAP[code] || "").trim();
          return label ? { code, label, icon } : null;
        })
        .filter(Boolean);
    }
    const code = String(n?.badge_code || m.badge_code || "").trim();
    const lbl = String(n?.badge_label || m.badge_label || (global.PoE2Badges && global.PoE2Badges.labelOf(code)) || BADGE_LABEL_MAP[code] || "").trim();
    if (!lbl) return [];
    const icon = String(n?.badge_icon || m.badge_icon || (global.PoE2Badges && global.PoE2Badges.iconUrl(code)) || BADGE_ICON_MAP[code] || "").trim();
    return [{ code, label: lbl, icon }];
  }

  function notifBadgeLabel(n) {
    const list = notifBadgeList(n);
    return list.length ? list.map(x => x.label).join(" · ") : "";
  }

  function notifRewardText(n) {
    if (typeof n?.reward_text === "string" && n.reward_text.trim()) return n.reward_text.trim();
    const m = notifMeta(n);
    if (typeof m.reward_text === "string" && m.reward_text.trim()) return m.reward_text.trim();
    const rt = Number(m.reward_text ?? n?.reward_text ?? m.total_reward_text ?? 0);
    const rv = Number(m.reward_vision ?? n?.reward_vision ?? m.total_reward_vision ?? 0);
    const parts = [];
    if (rt > 0) parts.push(`+${rt} AI对话`);
    if (rv > 0) parts.push(`+${rv} AI识图`);
    return parts.join(" · ");
  }

  function buildRallyText(w) {
    const id = Number(w?.id || 0);
    const url = `${location.origin}/?wish=${id}`;
    const votes = Number(w?.vote_count || 0);
    const title = String(w?.title || "流放实验室新功能许愿");
    const cat = CATEGORY_MAP[w?.category] || "功能建议";
    return `【流放实验室许愿池 #${id} · ${cat}】「${title}」（已有 ${votes} 位流放者助力）点击帮我点个助力 +1，票数越高越快安排开发上线：${url}`;
  }

  /* ---------- 游客登录前草稿/投票接力 ---------- */
  function savePendingAction(payload) {
    try {
      sessionStorage.setItem(PENDING_KEY, JSON.stringify({ ...payload, savedAt: Date.now() }));
    } catch (_) {}
  }

  function consumePendingAction() {
    try {
      const raw = sessionStorage.getItem(PENDING_KEY);
      if (!raw) return null;
      sessionStorage.removeItem(PENDING_KEY);
      const parsed = JSON.parse(raw);
      if (!parsed || !parsed.action) return null;
      if (parsed.savedAt && Date.now() - Number(parsed.savedAt) > PENDING_TTL_MS) return null;
      return parsed;
    } catch (_) {
      return null;
    }
  }

  function promptGuestRegister(hint) {
    if (typeof global.openAuthModal === "function") {
      global.openAuthModal("register", hint);
    }
  }

  /* ---------- 启动初始化与通知同步 ---------- */
  function syncNotificationsFromAuth(authData) {
    const notif = authData?.notifications || null;
    const unread = Number(notif?.unread_count || 0);
    STATE.notifications.unreadCount = unread;
    renderNotificationBadge();
    return notif;
  }

  function renderNotificationBadge() {
    const badge = document.getElementById("notif-unread-badge");
    const btn = document.getElementById("notif-bell-btn");
    const tabDot = document.getElementById("wstab-wishes-dot");
    const cnt = Math.max(0, Number(STATE.notifications.unreadCount || 0));
    if (badge) {
      if (cnt > 0) {
        badge.textContent = cnt > 99 ? "99+" : String(cnt);
        badge.hidden = false;
      } else {
        badge.hidden = true;
      }
    }
    if (btn) btn.classList.toggle("has-unread", cnt > 0);
    if (tabDot) tabDot.classList.toggle("show", cnt > 0);
  }

  function initFromBoot(authData) {
    bindGlobalEvents();
    initWorkshopContextObserver();
    const notif = syncNotificationsFromAuth(authData);

    // 1. 一次性暗金庆祝弹窗
    if (authData?.authenticated && notif && notif.celebration && notif.celebration.id) {
      STATE.notifications.celebration = notif.celebration;
      STATE.notifications.celebrationAcked = false;
      setTimeout(() => showCelebrationModal(notif.celebration), 260);
    }

    // 2. 登录后自动消费游客暂存的投票/许愿草稿/评论
    if (authData?.authenticated) {
      const pending = consumePendingAction();
      if (pending) {
        setTimeout(() => executePendingAction(pending), 140);
      }
    }
  }

  async function executePendingAction(pending) {
    if (!pending || !pending.action) return;
    if (typeof global.switchWorkspace === "function") {
      global.switchWorkspace("wishes", null, { instant: true });
    }
    if (pending.action === "vote" && pending.wishId) {
      const id = Number(pending.wishId);
      if (id > 0) {
        await castVote(id, { silentGuest: true, forceOnlyIfNotVoted: true });
        toast(`欢迎回来！已自动为您为许愿 #${id} 助力 +1`);
        openWishDetail(id);
      }
    } else if (pending.action === "submit" && pending.draft) {
      openSubmitModal({
        category: pending.draft.category || "desktop_overlay",
        realm_scope: pending.draft.realm_scope || "both",
        title: pending.draft.title || "",
        content: pending.draft.content || "",
        restoredNotice: "欢迎回来！已为您恢复刚才保存的许愿草稿，确认后点击提交即可。",
      });
    } else if (pending.action === "comment" && pending.wishId) {
      const id = Number(pending.wishId);
      if (id > 0) {
        await openWishDetail(id);
        setCommentIntent(pending.intent_tag || "scenario");
        const ta = document.getElementById("wl-comment-input");
        if (ta && pending.content) {
          ta.value = pending.content;
          ta.focus();
          toast("已恢复刚才的评论内容，点击「发表评论」即可发送");
        }
      }
    }
  }

  function bindGlobalEvents() {
    if (_globalBound) return;
    _globalBound = true;

    document.addEventListener("click", ev => {
      if (STATE.notifications.open) {
        const wrap = document.getElementById("notif-bell-wrap");
        if (wrap && !wrap.contains(ev.target)) {
          closeNotifDropdown();
        }
      }
    });

    document.addEventListener("keydown", ev => {
      if (ev.key === "Escape") {
        if (STATE.notifications.open) closeNotifDropdown();
        const lb = document.getElementById("wish-lightbox-modal");
        if (lb && lb.classList.contains("open")) { closeLightbox(); return; }
        const pm = document.getElementById("wish-poster-modal");
        if (pm && pm.classList.contains("open")) { closePosterModal(); return; }
        const sm = document.getElementById("wish-submit-modal");
        if (sm && sm.classList.contains("open")) { closeSubmitModal(); return; }
        const cm = document.getElementById("wish-celebration-modal");
        if (cm && cm.classList.contains("open")) { closeCelebrationModal(); return; }
        const dr = document.getElementById("wish-detail-drawer");
        if (dr && dr.classList.contains("open")) { closeWishDetail(); }
      }
    });

    // 支持粘贴板图片直接粘贴进提交许愿弹窗
    document.addEventListener("paste", ev => {
      const sm = document.getElementById("wish-submit-modal");
      if (!sm || !sm.classList.contains("open")) return;
      const items = ev.clipboardData?.items;
      if (!items) return;
      const imgFiles = [];
      for (let i = 0; i < items.length; i++) {
        if (items[i].type && items[i].type.startsWith("image/")) {
          const f = items[i].getAsFile();
          if (f) imgFiles.push(f);
        }
      }
      if (imgFiles.length) {
        ev.preventDefault();
        handleUploadFiles(imgFiles);
      }
    });

    window.addEventListener("hashchange", () => {
      const m = /^#wishlist[/:](\d+)$/i.exec(location.hash || "");
      if (m) {
        const id = Number(m[1]);
        if (typeof global.switchWorkspace === "function") global.switchWorkspace("wishes");
        if (id > 0) openWishDetail(id);
      } else if (location.hash === "#wishlist") {
        if (typeof global.switchWorkspace === "function") global.switchWorkspace("wishes");
      }
    });
  }

  /* ---------- 高意图工坊场景引流条（不修改 workshop.js，安全 DOM 注入） ---------- */
  function ensureWorkshopLinks() {
    const desktopPane = document.getElementById("wkpane-desktop");
    if (desktopPane && desktopPane.children.length > 0 && !desktopPane.querySelector("[data-wish-cta='desktop']")) {
      const strip = document.createElement("div");
      strip.className = "wl-context-strip";
      strip.setAttribute("data-wish-cta", "desktop");
      strip.innerHTML = `
        <span class="wl-context-strip-text">${SVG.sparkle}<span>桌面悬浮助手还缺想要的功能、热键或查价维度？去许愿池提交需求，被采纳即赠永不过期 AI 加油包</span></span>
        <button type="button" class="btn btn-gold-outline" onclick="PoE2Wishlist.openFromContext('desktop_overlay')">去许愿池提建议</button>`;
      const wrap = desktopPane.firstElementChild || desktopPane;
      wrap.appendChild(strip);
    }

    const diagPane = document.getElementById("wkpane-diagnose");
    if (diagPane && diagPane.children.length > 0 && !diagPane.querySelector("[data-wish-cta='diagnose']")) {
      const strip = document.createElement("div");
      strip.className = "wl-context-strip";
      strip.setAttribute("data-wish-cta", "diagnose");
      strip.innerHTML = `
        <span class="wl-context-strip-text">${SVG.shield}<span>遇到反复出现的补丁、过滤或客户端兼容报错？提交至许愿池跟踪修复，确认即赠 AI 加油包与「Bug 猎手」勋章</span></span>
        <button type="button" class="btn btn-gold-outline" onclick="PoE2Wishlist.openFromContext('bug_compat')">去许愿池反馈 Bug</button>`;
      diagPane.appendChild(strip);
    }
  }

  function initWorkshopContextObserver() {
    const ws = document.getElementById("ws-workshop");
    if (!ws || _workshopObserver) return;
    ensureWorkshopLinks();
    _workshopObserver = new MutationObserver(() => ensureWorkshopLinks());
    _workshopObserver.observe(ws, { childList: true, subtree: true });
  }

  function openFromContext(categoryKey) {
    if (typeof global.switchWorkspace === "function") {
      global.switchWorkspace("wishes");
    }
    if (categoryKey && CATEGORY_MAP[categoryKey]) {
      setTimeout(() => openSubmitModal({ category: categoryKey }), 80);
    }
  }

  /* ---------- 顶栏站内通知下拉 ---------- */
  async function toggleNotifDropdown(ev) {
    if (ev) ev.stopPropagation();
    if (STATE.notifications.open) {
      closeNotifDropdown();
      return;
    }
    const dd = document.getElementById("notif-dropdown");
    const btn = document.getElementById("notif-bell-btn");
    if (!dd || !btn) return;
    STATE.notifications.open = true;
    dd.hidden = false;
    btn.setAttribute("aria-expanded", "true");
    await fetchNotifications();
  }

  function closeNotifDropdown() {
    const dd = document.getElementById("notif-dropdown");
    const btn = document.getElementById("notif-bell-btn");
    STATE.notifications.open = false;
    if (dd) dd.hidden = true;
    if (btn) btn.setAttribute("aria-expanded", "false");
  }

  async function fetchNotifications() {
    const listEl = document.getElementById("notif-dd-list");
    if (listEl) listEl.innerHTML = '<div class="notif-dd-empty">加载通知中…</div>';
    STATE.notifications.loading = true;
    try {
      const resp = await fetch("/api/notifications?limit=30");
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.detail || "加载失败");
      STATE.notifications.items = Array.isArray(data.items) ? data.items : [];
      STATE.notifications.unreadCount = Number(data.unread_count ?? 0);
      renderNotificationBadge();
      renderNotificationList();
    } catch (e) {
      if (listEl) listEl.innerHTML = `<div class="notif-dd-empty">加载通知失败：${eHtml(e.message)}</div>`;
    } finally {
      STATE.notifications.loading = false;
    }
  }

  function renderNotificationList() {
    const listEl = document.getElementById("notif-dd-list");
    if (!listEl) return;
    const items = STATE.notifications.items || [];
    if (!items.length) {
      listEl.innerHTML = '<div class="notif-dd-empty">暂无站内通知，许愿被采纳、上线或获赠加油包后会第一时间提醒你。</div>';
      return;
    }
    listEl.innerHTML = items.map(n => {
      const id = Number(n.id || 0);
      const unread = !n.is_read && !n.read_at;
      const rewardTxt = notifRewardText(n);
      const verTxt = notifVersion(n);
      const badges = notifBadgeList(n);
      const primaryIcon = badges.length && badges[0].icon ? badges[0].icon : "";
      const reward = rewardTxt ? `<span class="notif-item-reward">${eHtml(rewardTxt)}</span>` : "";
      const badgeChip = badges.length
        ? `<span class="notif-item-badge">${eHtml(badges.map(b => b.label).join(" · "))}</span>`
        : "";
      return `
        <button type="button" class="notif-item ${unread ? "is-unread" : ""}" role="menuitem" onclick="PoE2Wishlist.onClickNotification(${id})">
          ${primaryIcon
            ? `<img class="notif-item-emblem" src="${eAttr(primaryIcon)}" alt="" loading="lazy" />`
            : `<span class="notif-item-dot" aria-hidden="true"></span>`}
          <span class="notif-item-main">
            <span class="notif-item-title">${eHtml(n.title || "站内通知")}</span>
            ${n.body ? `<span class="notif-item-body">${eHtml(n.body)}</span>` : ""}
            <span class="notif-item-meta">
              <span>${eHtml(formatRelativeTime(n.created_at))}</span>
              ${verTxt ? `<span class="mono-num">${eHtml(verTxt)}</span>` : ""}
              ${reward}
              ${badgeChip}
            </span>
          </span>
        </button>`;
    }).join("");
  }

  async function onClickNotification(notifId) {
    const item = (STATE.notifications.items || []).find(x => Number(x.id) === Number(notifId));
    closeNotifDropdown();
    if (item && !item.is_read && !item.read_at) {
      item.is_read = true;
      STATE.notifications.unreadCount = Math.max(0, STATE.notifications.unreadCount - 1);
      renderNotificationBadge();
      fetch("/api/notifications/read", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ids: [Number(notifId)] }),
      }).then(r => r.json()).then(d => {
        if (typeof d?.unread_count === "number") {
          STATE.notifications.unreadCount = d.unread_count;
          renderNotificationBadge();
        }
      }).catch(() => {});
    }
    if (!item) return;
    let wishId = Number(item.wish_id || 0);
    if (!wishId && item.link) {
      const m = /[?&#]wish(?:list[/:]|=)(\d+)/i.exec(String(item.link));
      if (m) wishId = Number(m[1]);
    }
    if (wishId > 0) {
      if (typeof global.switchWorkspace === "function") global.switchWorkspace("wishes");
      setTimeout(() => openWishDetail(wishId), 80);
    } else if (item.kind === "admin_reward" || String(item.link || "").includes("wallet=1")) {
      if (typeof global.openWalletModal === "function") global.openWalletModal(true);
    } else if (typeof global.switchWorkspace === "function") {
      global.switchWorkspace("wishes");
    }
  }

  async function markAllNotificationsRead() {
    try {
      const resp = await fetch("/api/notifications/read", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ all: true }),
      });
      const data = await resp.json();
      if (!resp.ok) return;
      STATE.notifications.unreadCount = Number(data.unread_count ?? 0);
      (STATE.notifications.items || []).forEach(x => { x.is_read = true; });
      renderNotificationBadge();
      renderNotificationList();
      toast("已将全部通知标记为已读");
    } catch (_) {}
  }

  /* ---------- 一次性暗金庆祝弹窗 ---------- */
  function showCelebrationModal(celeb) {
    const bg = document.getElementById("wish-celebration-modal");
    const box = document.getElementById("wish-celeb-content");
    if (!bg || !box || !celeb) return;
    STATE.notifications.celebration = celeb;
    STATE.notifications.celebrationAcked = false;

    const rewardRows = [];
    const rwdTxt = notifRewardText(celeb);
    const badgeList = notifBadgeList(celeb);
    const verTxt = notifVersion(celeb);
    if (rwdTxt) {
      rewardRows.push(`<div class="wl-celeb-reward-row"><span class="wl-celeb-reward-k">永不过期奖励</span><span class="wl-celeb-reward-v">${eHtml(rwdTxt)}</span></div>`);
    }
    if (badgeList.length) {
      const pills = badgeList
        .map(b => `<span class="wl-author-badge">${b.icon ? `<img class="badge-inline-ic" src="${eAttr(b.icon)}" alt="" />` : ""}<span>${eHtml(b.label)}</span></span>`)
        .join(" ");
      rewardRows.push(`<div class="wl-celeb-reward-row"><span class="wl-celeb-reward-k">解锁荣誉勋章</span><span class="wl-celeb-badge-group">${pills}</span></div>`);
    }
    if (verTxt) {
      rewardRows.push(`<div class="wl-celeb-reward-row"><span class="wl-celeb-reward-k">兑现版本</span><span class="wl-ver-pill mono-num">${eHtml(verTxt)}</span></div>`);
    }

    const wishId = Number(celeb.wish_id || 0);
    const heroIcon = badgeList.length && badgeList[0].icon ? badgeList[0].icon : "";
    const crestInner = heroIcon
      ? `<img class="wl-celeb-emblem" src="${eAttr(heroIcon)}" alt="${eAttr(badgeList[0].label)}" />`
      : `<svg width="28" height="28" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
          <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6"/><path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18"/>
          <path d="M4 22h16"/><path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22"/>
          <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22"/>
          <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z"/>
        </svg>`;
    const isManualReward = celeb.kind === "admin_reward" || wishId <= 0;
    box.innerHTML = `
      <div class="wl-celeb-crest ${heroIcon ? "has-emblem" : ""}" aria-hidden="true">${crestInner}</div>
      <h2 class="wl-celeb-title">${eHtml(celeb.title || "你的许愿已进入兑现阶段")}</h2>
      <p class="wl-celeb-desc">${eHtml(celeb.body || "感谢你与流放实验室共创，奖励已自动发放到你的账户中。")}</p>
      ${rewardRows.length ? `<div class="wl-celeb-rewards">${rewardRows.join("")}</div>` : ""}
      <div class="wl-celeb-actions">
        ${wishId > 0 ? `<button type="button" class="btn btn-primary" onclick="PoE2Wishlist.celebrationOpenWish(${wishId})">查看我的许愿</button>` : ""}
        ${wishId > 0 ? `<button type="button" class="btn btn-gold-outline" onclick="PoE2Wishlist.celebrationGeneratePoster()">生成愿望成真纪念图</button>` : ""}
        ${isManualReward ? `<button type="button" class="btn btn-primary" onclick="PoE2Wishlist.celebrationOpenWallet()">打开我的勋章墙</button>` : ""}
        <button type="button" class="btn" onclick="PoE2Wishlist.closeCelebrationModal()">收下奖励</button>
      </div>`;

    bg.classList.add("open");
    if (global.PoE2FX && typeof global.PoE2FX.playSound === "function") {
      global.PoE2FX.playSound("divine");
    }
  }

  function ackCelebrationPopup() {
    const celeb = STATE.notifications.celebration;
    if (!celeb || !celeb.id || STATE.notifications.celebrationAcked) return;
    STATE.notifications.celebrationAcked = true;
    fetch(`/api/notifications/${Number(celeb.id)}/ack-popup`, { method: "POST" }).catch(() => {});
  }

  function closeCelebrationModal() {
    ackCelebrationPopup();
    const bg = document.getElementById("wish-celebration-modal");
    if (bg) bg.classList.remove("open");
    if (typeof global.refreshAccountStatus === "function") {
      global.refreshAccountStatus();
    }
  }

  function celebrationOpenWish(wishId) {
    ackCelebrationPopup();
    const bg = document.getElementById("wish-celebration-modal");
    if (bg) bg.classList.remove("open");
    if (typeof global.switchWorkspace === "function") global.switchWorkspace("wishes");
    if (wishId > 0) setTimeout(() => openWishDetail(wishId), 80);
  }

  function celebrationOpenWallet() {
    ackCelebrationPopup();
    const bg = document.getElementById("wish-celebration-modal");
    if (bg) bg.classList.remove("open");
    if (typeof global.openWalletModal === "function") {
      global.openWalletModal(true);
    }
  }

  async function celebrationGeneratePoster() {
    const celeb = STATE.notifications.celebration;
    ackCelebrationPopup();
    const bg = document.getElementById("wish-celebration-modal");
    if (bg) bg.classList.remove("open");
    if (!celeb) return;
    const rwdTxt = notifRewardText(celeb);
    const badgeLbl = notifBadgeLabel(celeb);
    const verTxt = notifVersion(celeb);
    let wishData = {
      id: Number(celeb.wish_id || 0),
      title: notifMeta(celeb).wish_title || celeb.title || "我的许愿已成真",
      content: celeb.body || "",
      status: "shipped",
      shipped_version: verTxt,
      author_name: getCurrentUser()?.username || "流放者",
      author_badge_label: badgeLbl || getCurrentUser()?.equipped_badge_label || "",
      reward_text: rwdTxt,
      vote_count: 1,
    };
    if (celeb.wish_id) {
      try {
        const res = await fetch(`/api/wishes/${Number(celeb.wish_id)}`).then(r => r.json());
        if (res?.ok && res.wish) {
          wishData = { ...res.wish, reward_text: rwdTxt };
        }
      } catch (_) {}
    }
    openPosterModal(wishData, "shipped");
  }

  /* ---------- 工作区主视图挂载与数据加载 ---------- */
  async function onEnterWorkspace(subView) {
    if (!STATE.mounted) {
      mountShell();
      STATE.mounted = true;
    }
    if (subView && ["square", "roadmap", "changelog"].includes(subView)) {
      STATE.view = subView;
      syncSubViewTabs();
    }
    await Promise.all([loadSummary(), loadWishes()]);
  }

  function mountShell() {
    const host = document.getElementById("ws-wishes");
    if (!host) return;
    host.innerHTML = `
      <div class="wl-shell">
        <header class="wl-header">
          <div class="wl-header-text">
            <h1 class="wl-title">流放实验室 · 许愿池</h1>
            <p class="wl-subtitle">提出你最想要的桌面助手能力、补丁汉化、过滤规则或工坊功能，为好点子助力投票。被采纳或上线将自动获赠永不过期 AI 加油包与全站共创勋章。</p>
          </div>
          <div class="wl-header-actions">
            <button type="button" class="btn wl-btn-mine" id="wl-mine-btn" onclick="PoE2Wishlist.toggleMineFilter()">
              ${SVG.user}<span>我的许愿</span>
            </button>
            <button type="button" class="btn btn-primary wl-btn-submit" onclick="PoE2Wishlist.openSubmitModal()">
              ${SVG.plus}<span>提交新许愿</span>
            </button>
          </div>
        </header>

        <section class="wl-kpi-strip" id="wl-kpi-strip" aria-label="许愿池统计概览">
          <div class="wl-kpi-cell">
            <span class="wl-kpi-label">累计玩家许愿</span>
            <span class="wl-kpi-val mono-num" id="wl-kpi-total">—</span>
            <span class="wl-kpi-sub" id="wl-kpi-votes-sub">加载统计中…</span>
          </div>
          <div class="wl-kpi-cell">
            <span class="wl-kpi-label">排期与开发中</span>
            <span class="wl-kpi-val mono-num is-teal" id="wl-kpi-active">—</span>
            <span class="wl-kpi-sub" id="wl-kpi-active-sub">开发中实时同步</span>
          </div>
          <div class="wl-kpi-cell">
            <span class="wl-kpi-label">已上线实现率</span>
            <span class="wl-kpi-val mono-num is-ok" id="wl-kpi-shipped">—</span>
            <span class="wl-kpi-sub" id="wl-kpi-rate-sub">持续兑现中</span>
          </div>
          <button type="button" class="wl-kpi-cell wl-kpi-cell-btn" onclick="PoE2Wishlist.switchView('changelog')" title="查看已上线更新日志与共创致谢">
            <span class="wl-kpi-label">最新版本兑现</span>
            <span class="wl-kpi-val mono-num is-gold" id="wl-kpi-latest-ver">查看更新</span>
            <span class="wl-kpi-sub" id="wl-kpi-latest-sub">直达更新日志与共创致谢</span>
          </button>
        </section>

        <div class="wl-subnav-bar">
          <div class="wl-seg-tabs" role="tablist" aria-label="许愿池子视图">
            <button type="button" class="wl-seg-tab active" id="wl-vtab-square" role="tab" aria-selected="true" onclick="PoE2Wishlist.switchView('square')">
              许愿广场 <span class="wl-seg-count mono-num" id="wl-cnt-square">0</span>
            </button>
            <button type="button" class="wl-seg-tab" id="wl-vtab-roadmap" role="tab" aria-selected="false" onclick="PoE2Wishlist.switchView('roadmap')">
              开发路线图 <span class="wl-seg-count mono-num" id="wl-cnt-roadmap">0</span>
            </button>
            <button type="button" class="wl-seg-tab" id="wl-vtab-changelog" role="tab" aria-selected="false" onclick="PoE2Wishlist.switchView('changelog')">
              已上线 · 更新日志与致谢 <span class="wl-seg-count mono-num" id="wl-cnt-changelog">0</span>
            </button>
          </div>
          <div class="wl-subnav-meta" id="wl-subnav-meta"></div>
        </div>

        <div id="wl-view-square">
          <div class="wl-filters">
            <div class="wl-pill-row" id="wl-cat-pills" aria-label="按模块分类筛选"></div>
            <div class="wl-filter-controls">
              <div class="wl-pill-row" id="wl-status-pills" aria-label="按状态筛选"></div>
              <div class="wl-filter-right">
                <select class="wl-select" id="wl-realm-sel" aria-label="按区服筛选" onchange="PoE2Wishlist.setFilter('realm', this.value)">
                  <option value="">全部区服</option>
                  <option value="both">全服通用</option>
                  <option value="global">国际服 Global</option>
                  <option value="cn">腾讯国服 CN</option>
                </select>
                <div class="wl-search-wrap">
                  ${SVG.search}
                  <input type="search" class="wl-search-input" id="wl-search-inp" placeholder="搜索需求标题、关键词或 #编号…" oninput="PoE2Wishlist.onSearchInput(this.value)" />
                </div>
                <select class="wl-select" id="wl-sort-sel" aria-label="排序方式" onchange="PoE2Wishlist.setFilter('sort', this.value)">
                  <option value="hot">综合热度</option>
                  <option value="votes">票数最多</option>
                  <option value="new">最新提交</option>
                  <option value="upcoming">即将上线</option>
                  <option value="shipped">已实现</option>
                </select>
              </div>
            </div>
          </div>

          <div class="wl-square-grid">
            <div class="wl-feed" id="wl-feed"></div>
            <aside class="wl-rail" id="wl-rail" aria-label="开发动态与许愿公约"></aside>
          </div>
        </div>

        <div id="wl-view-roadmap" style="display:none"></div>
        <div id="wl-view-changelog" style="display:none"></div>
      </div>`;

    renderFilterPills();
    renderRightRail();
  }

  function renderFilterPills() {
    const catBox = document.getElementById("wl-cat-pills");
    if (catBox) {
      const allCats = [{ key: "", label: "全部模块" }, ...CATEGORIES];
      catBox.innerHTML = allCats.map(c => `
        <button type="button" class="wl-filter-pill ${STATE.filters.category === c.key ? "active" : ""}" onclick="PoE2Wishlist.setFilter('category', '${eAttr(c.key)}')">${eHtml(c.label)}</button>
      `).join("");
    }
    const stBox = document.getElementById("wl-status-pills");
    if (stBox) {
      const allSt = [{ key: "", label: "全部状态" }, ...STATUSES.filter(s => s.key !== "merged")];
      stBox.innerHTML = allSt.map(s => `
        <button type="button" class="wl-filter-pill ${STATE.filters.status === s.key ? "active" : ""}" onclick="PoE2Wishlist.setFilter('status', '${eAttr(s.key)}')">${eHtml(s.label)}</button>
      `).join("");
    }
    const mineBtn = document.getElementById("wl-mine-btn");
    if (mineBtn) mineBtn.classList.toggle("active", Boolean(STATE.filters.mine));
    const sortSel = document.getElementById("wl-sort-sel");
    if (sortSel && !STATE.filters.mine) sortSel.value = STATE.filters.sort;
    const metaEl = document.getElementById("wl-subnav-meta");
    if (metaEl) {
      metaEl.innerHTML = STATE.filters.mine
        ? `<span>正在查看：我的许愿</span><button type="button" class="btn" style="padding:3px 8px;font-size:12px" onclick="PoE2Wishlist.toggleMineFilter()">查看全部</button>`
        : "";
    }
  }

  function syncSubViewTabs() {
    ["square", "roadmap", "changelog"].forEach(v => {
      const tab = document.getElementById("wl-vtab-" + v);
      const pane = document.getElementById("wl-view-" + v);
      const isAct = STATE.view === v;
      if (tab) {
        tab.classList.toggle("active", isAct);
        tab.setAttribute("aria-selected", isAct ? "true" : "false");
      }
      if (pane) pane.style.display = isAct ? "block" : "none";
    });
  }

  function switchView(viewName) {
    if (!["square", "roadmap", "changelog"].includes(viewName)) return;
    STATE.view = viewName;
    syncSubViewTabs();
    if (viewName === "roadmap") renderRoadmapView();
    else if (viewName === "changelog") renderChangelogView();
    else renderFeed();
  }

  function setFilter(key, val) {
    if (key === "sort") {
      STATE.filters.mine = false;
      STATE.filters.sort = val || "hot";
      STATE.filters.prevSort = STATE.filters.sort;
    } else {
      STATE.filters[key] = val || "";
    }
    STATE.filters.page = 1;
    renderFilterPills();
    loadWishes();
  }

  function toggleMineFilter() {
    if (!getCurrentUser()) {
      promptGuestRegister("登录后即可查看你提交的许愿进度、官方回复与累计获赞记录。");
      return;
    }
    STATE.filters.mine = !STATE.filters.mine;
    STATE.filters.page = 1;
    if (STATE.filters.mine) {
      STATE.view = "square";
      syncSubViewTabs();
    }
    renderFilterPills();
    loadWishes();
  }

  function onSearchInput(val) {
    STATE.filters.q = String(val || "").trim();
    STATE.filters.page = 1;
    clearTimeout(_searchTimer);
    _searchTimer = setTimeout(() => loadWishes(), 300);
  }

  function goToPage(p) {
    const next = Math.max(1, Number(p || 1));
    if (next === STATE.filters.page) return;
    STATE.filters.page = next;
    loadWishes();
    const sc = document.getElementById("ws-wishes");
    if (sc) sc.scrollTo({ top: 0, behavior: "smooth" });
  }

  /* ---------- 拉取汇总数据与许愿列表 ---------- */
  async function loadSummary() {
    try {
      const resp = await fetch("/api/wishes/summary");
      const data = await resp.json();
      if (!resp.ok || !data.ok) return;
      const rawRm = data.roadmap || {};
      STATE.summary = {
        stats: data.stats || {},
        roadmap: {
          planned: Array.isArray(rawRm.planned) ? rawRm.planned : [],
          in_progress: Array.isArray(rawRm.in_progress) ? rawRm.in_progress : [],
          shipped_recent: Array.isArray(rawRm.shipped_recent)
            ? rawRm.shipped_recent
            : (Array.isArray(rawRm.shipped) ? rawRm.shipped : []),
        },
        changelog_versions: Array.isArray(data.changelog_versions) ? data.changelog_versions : [],
        hall_of_fame: Array.isArray(data.hall_of_fame) ? data.hall_of_fame : [],
      };
      renderKpis();
      renderRightRail();
      if (STATE.view === "roadmap") renderRoadmapView();
      if (STATE.view === "changelog") renderChangelogView();
    } catch (_) {}
  }

  async function loadWishes() {
    const feed = document.getElementById("wl-feed");
    STATE.loadingList = true;
    if (feed && !STATE.wishes.length) {
      feed.innerHTML = '<div class="wl-empty"><div class="wl-empty-title">正在加载许愿列表…</div></div>';
    }
    try {
      const params = new URLSearchParams();
      if (STATE.filters.status) params.set("status", STATE.filters.status);
      if (STATE.filters.category) params.set("category", STATE.filters.category);
      if (STATE.filters.realm) params.set("realm", STATE.filters.realm);
      params.set("sort", STATE.filters.mine ? "mine" : (STATE.filters.sort || "hot"));
      if (STATE.filters.q) params.set("q", STATE.filters.q);
      params.set("page", String(STATE.filters.page));
      params.set("page_size", String(STATE.filters.page_size));
      const resp = await fetch(`/api/wishes?${params.toString()}`);
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.detail || "加载失败");
      STATE.wishes = Array.isArray(data.items) ? data.items : [];
      STATE.total = Number(data.total ?? STATE.wishes.length);
      renderFeed();
    } catch (e) {
      if (feed) {
        feed.innerHTML = `<div class="wl-empty"><div class="wl-empty-title">加载许愿列表失败</div><div>${eHtml(e.message)}</div><button type="button" class="btn" onclick="PoE2Wishlist.loadWishes()">重新加载</button></div>`;
      }
    } finally {
      STATE.loadingList = false;
    }
  }

  function renderKpis() {
    const st = STATE.summary.stats || {};
    const total = Number(st.total ?? st.total_wishes ?? 0);
    const planned = Number(st.planned ?? 0);
    const inProg = Number(st.in_progress ?? 0);
    const shipped = Number(st.shipped ?? 0);
    const totalVotes = Number(st.total_votes ?? 0);
    const rate = total > 0 ? Math.round((shipped / total) * 100) : 0;
    const latest = (STATE.summary.changelog_versions || [])[0] || null;

    const elTotal = document.getElementById("wl-kpi-total");
    const elVotesSub = document.getElementById("wl-kpi-votes-sub");
    const elActive = document.getElementById("wl-kpi-active");
    const elActiveSub = document.getElementById("wl-kpi-active-sub");
    const elShipped = document.getElementById("wl-kpi-shipped");
    const elRateSub = document.getElementById("wl-kpi-rate-sub");
    const elLatestVer = document.getElementById("wl-kpi-latest-ver");
    const elLatestSub = document.getElementById("wl-kpi-latest-sub");

    if (elTotal) elTotal.textContent = total.toLocaleString();
    if (elVotesSub) elVotesSub.textContent = `累计收获 ${totalVotes.toLocaleString()} 次玩家助力`;
    if (elActive) elActive.textContent = String(planned + inProg);
    if (elActiveSub) elActiveSub.textContent = `已排期 ${planned} · 开发中 ${inProg}`;
    if (elShipped) elShipped.textContent = `${shipped} 项`;
    if (elRateSub) elRateSub.textContent = `实现率 ${rate}% · 持续迭代`;
    if (elLatestVer) elLatestVer.textContent = latest?.version ? String(latest.version) : "更新日志";
    if (elLatestSub) {
      const latestList = Array.isArray(latest?.items) ? latest.items : (Array.isArray(latest?.wishes) ? latest.wishes : []);
      const cnt = Number(latest?.count ?? latestList.length);
      elLatestSub.textContent = latest?.version
        ? `已兑现 ${cnt} 条玩家建议 · 点击查看致谢`
        : "查看已上线功能与共创荣誉榜";
    }

    const cSq = document.getElementById("wl-cnt-square");
    const cRm = document.getElementById("wl-cnt-roadmap");
    const cCl = document.getElementById("wl-cnt-changelog");
    if (cSq) cSq.textContent = String(total);
    if (cRm) cRm.textContent = String(planned + inProg);
    if (cCl) cCl.textContent = String(shipped);
  }

  /* ---------- 视图 1：许愿广场卡片与右侧栏 ---------- */
  function renderFeed() {
    const feed = document.getElementById("wl-feed");
    if (!feed) return;
    if (!STATE.wishes.length) {
      feed.innerHTML = `
        <div class="wl-empty">
          <div class="wl-empty-title">${STATE.filters.mine ? "你还没有提交过许愿" : "当前筛选条件下暂无许愿"}</div>
          <div>你可以调整筛选条件，或者直接提交你的第一条好点子。</div>
          <button type="button" class="btn btn-primary" onclick="PoE2Wishlist.openSubmitModal()">${SVG.plus}<span>提交新许愿</span></button>
        </div>`;
      return;
    }

    const cardsHtml = STATE.wishes.map(w => {
      const id = Number(w.id || 0);
      const votes = Number(w.vote_count || 0);
      const voted = wishVoted(w);
      const tierCls = votes >= 50 ? "tier-gold" : (votes >= 20 ? "tier-teal" : "");
      const stKey = w.status || "pending";
      const stLabel = STATUS_MAP[stKey] || stKey;
      const catLabel = CATEGORY_MAP[w.category] || w.category || "综合建议";
      const realmLabel = REALM_LABEL_MAP[w.realm_scope] || "全服通用";
      const badgeLbl = badgeLabelOf(w);
      const attList = wishAttachments(w);
      const commentCnt = Number(w.comment_count || 0);

      return `
        <article class="wl-card" data-wish-id="${id}">
          <button type="button" class="wl-vote-btn ${tierCls} ${voted ? "is-voted" : ""}" aria-pressed="${voted ? "true" : "false"}" title="${voted ? "取消助力" : "为这条许愿助力 +1"}" onclick="PoE2Wishlist.castVote(${id}, { event: event })">
            ${SVG.upArrow}
            <span class="wl-vote-cnt mono-num">${votes}</span>
            <span class="wl-vote-lbl">${voted ? "已助" : "助力"}</span>
          </button>
          <div class="wl-card-body" onclick="PoE2Wishlist.openWishDetail(${id})">
            <div class="wl-card-meta-top">
              ${w.is_pinned ? '<span class="wl-status-pill st-planned">置顶</span>' : ""}
              <span class="wl-status-pill st-${eAttr(stKey)}">${eHtml(stLabel)}</span>
              <span class="wl-cat-pill">${eHtml(catLabel)}</span>
              <span class="wl-realm-pill">${eHtml(realmLabel)}</span>
              ${w.shipped_version ? `<span class="wl-ver-pill mono-num">${eHtml(w.shipped_version)}</span>` : ""}
              <span class="wl-id-tag mono-num">#${id}</span>
            </div>
            <h3 class="wl-card-title">${eHtml(w.title || "")}</h3>
            ${w.content ? `<p class="wl-card-excerpt">${eHtml(w.content)}</p>` : ""}
            ${w.official_reply ? `
              <div class="wl-card-reply">
                <span class="wl-card-reply-tag">${SVG.shield}<span>官方回复</span></span>
                <span class="wl-card-reply-text">${eHtml(w.official_reply)}</span>
              </div>` : ""}
            <div class="wl-card-foot">
              <div class="wl-card-foot-left">
                <span class="wl-card-author">@${eHtml(authorNameOf(w))}</span>
                ${renderAuthorBadgePill(w)}
                <span>${eHtml(formatRelativeTime(w.created_at))}</span>
                <span class="wl-foot-stat mono-num" title="评论数">${SVG.comment}<span>${commentCnt}</span></span>
                ${attList.length ? `<span class="wl-foot-stat mono-num" title="附带截图">${SVG.image}<span>${attList.length}</span></span>` : ""}
              </div>
              <button type="button" class="wl-share-mini-btn" onclick="event.stopPropagation();PoE2Wishlist.shareWish(${id})">
                ${SVG.share}<span>分享拉票</span>
              </button>
            </div>
          </div>
        </article>`;
    }).join("");

    const totalPages = Math.max(1, Math.ceil(STATE.total / STATE.filters.page_size));
    const curPage = STATE.filters.page;
    const pagerHtml = totalPages > 1 ? `
      <div class="wl-pagination">
        <button type="button" class="btn" ${curPage <= 1 ? "disabled" : ""} onclick="PoE2Wishlist.goToPage(${curPage - 1})">上一页</button>
        <span class="mono-num" style="font-size:12.5px;color:var(--muted)">第 ${curPage} / ${totalPages} 页 · 共 ${STATE.total} 条</span>
        <button type="button" class="btn" ${curPage >= totalPages ? "disabled" : ""} onclick="PoE2Wishlist.goToPage(${curPage + 1})">下一页</button>
      </div>` : "";

    feed.innerHTML = cardsHtml + pagerHtml;
  }

  function renderRightRail() {
    const rail = document.getElementById("wl-rail");
    if (!rail) return;
    const rm = STATE.summary.roadmap || {};
    const inProg = Array.isArray(rm.in_progress) ? rm.in_progress.slice(0, 6) : [];
    const shipped = Array.isArray(rm.shipped_recent) ? rm.shipped_recent.slice(0, 6) : [];

    const inProgHtml = inProg.length
      ? inProg.map(w => `
          <button type="button" class="wl-rail-item" onclick="PoE2Wishlist.openWishDetail(${Number(w.id)})">
            <span class="wl-rail-item-title">${eHtml(w.title || "")}</span>
            <span class="wl-rail-item-meta">
              <span class="mono-num">#${Number(w.id)} · ${eHtml(CATEGORY_MAP[w.category] || "")}</span>
              <span class="mono-num" style="color:var(--gem-teal);display:inline-flex;align-items:center;gap:2px">${SVG.upArrow}${Number(w.vote_count || 0)}</span>
            </span>
          </button>`).join("")
      : '<div style="font-size:12.5px;color:var(--dim);padding:4px 0">当前暂无开发中项目，快去为高票许愿助力！</div>';

    const shippedHtml = shipped.length
      ? shipped.map(w => `
          <button type="button" class="wl-rail-item" onclick="PoE2Wishlist.openWishDetail(${Number(w.id)})">
            <span class="wl-rail-item-title">${eHtml(w.title || "")}</span>
            <span class="wl-rail-item-meta">
              <span>@${eHtml(authorNameOf(w))}</span>
              <span class="mono-num" style="color:var(--ok)">${eHtml(w.shipped_version || "已上线")}</span>
            </span>
          </button>`).join("")
      : '<div style="font-size:12.5px;color:var(--dim);padding:4px 0">近期兑现功能将在此展示致谢。</div>';

    rail.innerHTML = `
      <section class="wl-rail-panel">
        <div class="wl-rail-hdr">
          <h2 class="wl-rail-title"><span class="wl-rail-dot teal" aria-hidden="true"></span>正在锻造（开发中）</h2>
          <button type="button" class="btn" style="padding:2px 8px;font-size:11.5px" onclick="PoE2Wishlist.switchView('roadmap')">路线图</button>
        </div>
        <div class="wl-rail-list">${inProgHtml}</div>
      </section>

      <section class="wl-rail-panel">
        <div class="wl-rail-hdr">
          <h2 class="wl-rail-title"><span class="wl-rail-dot ok" aria-hidden="true"></span>近期已上线 · 共创致谢</h2>
          <button type="button" class="btn" style="padding:2px 8px;font-size:11.5px" onclick="PoE2Wishlist.switchView('changelog')">全部</button>
        </div>
        <div class="wl-rail-list">${shippedHtml}</div>
      </section>

      <section class="wl-rail-panel">
        <div class="wl-rail-hdr">
          <h2 class="wl-rail-title"><span class="wl-rail-dot gold" aria-hidden="true"></span>许愿公约</h2>
        </div>
        <ol class="wl-covenant-list">
          <li><strong>先搜后提、合并助力</strong>：提交前可看实时相似推荐，直接助力同类需求更快排进下个版本。</li>
          <li><strong>AI 单条答错请走纠错</strong>：若某条 AI 回答词缀或机制有偏差，请直接点回复下方「答错了」按钮上报，当天修正。</li>
          <li><strong>共创永久奖励</strong>：建议被采纳、成功上线或定位有效 Bug，将自动获赠永不过期 AI 加油包与全站共创勋章。</li>
        </ol>
      </section>`;
  }

  /* ---------- 视图 2：开发路线图（3 列看板） ---------- */
  function renderRoadmapView() {
    const host = document.getElementById("wl-view-roadmap");
    if (!host) return;
    const rm = STATE.summary.roadmap || {};
    const cols = [
      { key: "planned", title: "已采纳 · 排期中", dot: "gold", items: rm.planned || [] },
      { key: "in_progress", title: "开发中", dot: "teal", items: rm.in_progress || [] },
      { key: "shipped_recent", title: "近期已上线", dot: "ok", items: rm.shipped_recent || [] },
    ];

    host.innerHTML = `
      <div class="wl-kanban">
        ${cols.map(col => `
          <div class="wl-kb-col">
            <div class="wl-kb-col-hdr">
              <h2 class="wl-kb-col-title"><span class="wl-rail-dot ${col.dot}" aria-hidden="true"></span>${eHtml(col.title)}</h2>
              <span class="wl-seg-count mono-num">${col.items.length}</span>
            </div>
            <div class="wl-kb-list">
              ${col.items.length ? col.items.map(w => {
                const id = Number(w.id || 0);
                const badgeLbl = badgeLabelOf(w);
                return `
                  <button type="button" class="wl-kb-card" onclick="PoE2Wishlist.openWishDetail(${id})">
                    <div class="wl-kb-card-top">
                      <span class="wl-cat-pill">${eHtml(CATEGORY_MAP[w.category] || w.category || "")}</span>
                      <span class="mono-num">#${id}${w.shipped_version ? " · " + eHtml(w.shipped_version) : ""}</span>
                    </div>
                    <div class="wl-kb-card-title">${eHtml(w.title || "")}</div>
                    <div class="wl-kb-card-foot">
                      <span>@${eHtml(authorNameOf(w))}${badgeLbl ? " " + renderAuthorBadgePill(w) : ""}</span>
                      <span class="mono-num" style="color:var(--gold-strong);font-weight:700;display:inline-flex;align-items:center;gap:2px">${SVG.upArrow}${Number(w.vote_count || 0)}</span>
                    </div>
                  </button>`;
              }).join("") : '<div class="wl-empty" style="padding:24px 12px">暂无项目</div>'}
            </div>
          </div>`).join("")}
      </div>`;
  }

  /* ---------- 视图 3：已上线 · 更新日志与致谢 ---------- */
  function renderChangelogView() {
    const host = document.getElementById("wl-view-changelog");
    if (!host) return;
    const hof = (STATE.summary.hall_of_fame || []).slice(0, 10);
    const versions = STATE.summary.changelog_versions || [];

    const hofHtml = `
      <section class="wl-hof-section">
        <h2 class="wl-section-title">
          <span>共创荣誉榜 Top 10</span>
          <span style="font-size:12px;font-weight:400;color:var(--muted)">感谢推动流放实验室持续进化的每一位流放者</span>
        </h2>
        ${hof.length ? `
          <div class="wl-hof-grid">
            ${hof.map((u, idx) => {
              const bLbl = badgeLabelOf(u);
              const shippedCnt = Number(u.shipped_count ?? 0);
              const adoptedCnt = Number(u.adopted_count ?? u.planned_count ?? 0);
              return `
                <div class="wl-hof-row">
                  <span class="wl-hof-rank mono-num ${idx < 3 ? "top-3" : ""}">#${idx + 1}</span>
                  <div class="wl-hof-info">
                    <div class="wl-hof-name">@${eHtml(u.username || u.author_name || "流放者")} ${renderAuthorBadgePill(u)}</div>
                    <div class="wl-hof-sub mono-num">已上线 ${shippedCnt} 项${adoptedCnt ? ` · 采纳 ${adoptedCnt}` : ""}</div>
                  </div>
                </div>`;
            }).join("")}
          </div>` : '<div style="font-size:13px;color:var(--muted)">首批共创荣誉席位虚位以待，提交一条好建议即可上榜！</div>'}
      </section>`;

    const versionsHtml = versions.length
      ? versions.map(ver => {
          const list = Array.isArray(ver.items) ? ver.items : (Array.isArray(ver.wishes) ? ver.wishes : []);
          const credits = Array.isArray(ver.credits) ? ver.credits.filter(Boolean) : [];
          return `
            <section class="wl-cl-ver-card">
              <div class="wl-cl-ver-hdr">
                <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
                  <h3 class="wl-cl-ver-title mono-num">${eHtml(ver.version || "已上线版本")}</h3>
                  ${ver.shipped_at ? `<span class="mono-num" style="font-size:12px;color:var(--muted)">${eHtml(String(ver.shipped_at).slice(0, 10))}</span>` : ""}
                  ${credits.length ? `<span style="font-size:12px;color:var(--muted)">致谢共创：${credits.slice(0, 8).map(c => "@" + eHtml(c)).join("、")}${credits.length > 8 ? " 等" : ""}</span>` : ""}
                </div>
                <span class="wl-ver-pill mono-num">兑现 ${list.length} 条玩家建议</span>
              </div>
              <div>
                ${list.map(w => {
                  const id = Number(w.id || 0);
                  const bLbl = badgeLabelOf(w);
                  return `
                    <button type="button" class="wl-cl-row" onclick="PoE2Wishlist.openWishDetail(${id})">
                      <span class="wl-cl-row-main">
                        <span class="wl-id-tag mono-num">#${id}</span>
                        <span class="wl-cat-pill">${eHtml(CATEGORY_MAP[w.category] || w.category || "")}</span>
                        <span class="wl-cl-row-title">${eHtml(w.title || "")}</span>
                      </span>
                      <span class="wl-cl-row-credit">
                        <span>提案人 @${eHtml(authorNameOf(w))}</span>
                        ${renderAuthorBadgePill(w)}
                        <span class="mono-num" style="color:var(--gold-strong);display:inline-flex;align-items:center;gap:2px">${SVG.upArrow}${Number(w.vote_count || 0)}</span>
                      </span>
                    </button>`;
                }).join("")}
              </div>
            </section>`;
        }).join("")
      : '<div class="wl-empty"><div class="wl-empty-title">暂无按版本归档的已上线记录</div><div>首个版本兑现后会在此按版本号自动归档并署名致谢。</div></div>';

    host.innerHTML = `<div class="wl-changelog-wrap">${hofHtml}<div class="wl-cl-list">${versionsHtml}</div></div>`;
  }

  /* ---------- 投票逻辑（支持游客登录后自动补投） ---------- */
  async function castVote(wishId, opts) {
    const ev = opts?.event;
    if (ev && typeof ev.stopPropagation === "function") ev.stopPropagation();
    const id = Number(wishId || 0);
    if (!id) return;

    if (!getCurrentUser()) {
      if (opts?.silentGuest) return;
      savePendingAction({ action: "vote", wishId: id });
      promptGuestRegister("15 秒免费注册即可为这条许愿助力 +1！注册同时立享每日 20 次免费 AI，许愿上线第一时间收到通知并赢取共创勋章。");
      return;
    }

    if (opts?.forceOnlyIfNotVoted) {
      const existing = STATE.wishes.find(x => Number(x.id) === id);
      if (existing && wishVoted(existing)) return;
    }

    try {
      const resp = await fetch(`/api/wishes/${id}/vote`, { method: "POST" });
      const data = await resp.json();
      if (resp.status === 401) {
        savePendingAction({ action: "vote", wishId: id });
        promptGuestRegister("请先登录或免费注册，完成后将自动为您投出这一票。");
        return;
      }
      if (!resp.ok || !data.ok) {
        toast(data.detail || "操作失败，请稍后重试");
        return;
      }
      const voted = Boolean(data.voted);
      const count = Number(data.vote_count ?? 0);

      // 同步本地列表、详情与相似推荐状态
      const item = STATE.wishes.find(x => Number(x.id) === id);
      if (item) {
        item.has_voted = voted;
        item.voted = voted;
        item.vote_count = count;
      }
      if (STATE.activeDetail?.wish && Number(STATE.activeDetail.wish.id) === id) {
        STATE.activeDetail.wish.has_voted = voted;
        STATE.activeDetail.wish.voted = voted;
        STATE.activeDetail.wish.vote_count = count;
        renderDetailDrawer();
      }
      const sim = (STATE.submit.similarItems || []).find(x => Number(x.id) === id);
      if (sim) {
        sim.has_voted = voted;
        sim.vote_count = count;
        renderSimilarPanel();
      }
      renderFeed();
      loadSummary();
      if (global.PoE2FX && voted && typeof global.PoE2FX.playSound === "function") {
        global.PoE2FX.playSound("tab");
      }
      toast(voted ? `已为 #${id} 助力 +1` : `已取消对 #${id} 的助力`);
    } catch (e) {
      toast("网络异常：" + e.message);
    }
  }

  /* ---------- 提交新许愿弹窗 + 相似防重 + 截图压缩上传 ---------- */
  function openSubmitModal(prefill) {
    const bg = document.getElementById("wish-submit-modal");
    if (!bg) return;
    STATE.submit.category = prefill?.category && CATEGORY_MAP[prefill.category] ? prefill.category : "desktop_overlay";
    STATE.submit.realm_scope = prefill?.realm_scope || "both";
    STATE.submit.attachments = [];
    STATE.submit.similarItems = [];
    STATE.submit.uploading = false;

    const titleInp = document.getElementById("wl-sub-title");
    const contentInp = document.getElementById("wl-sub-content");
    const errEl = document.getElementById("wl-sub-error");
    const guestNote = document.getElementById("wl-sub-guest-note");

    if (titleInp) titleInp.value = prefill?.title || "";
    if (contentInp) contentInp.value = prefill?.content || "";
    if (errEl) errEl.textContent = "";
    if (guestNote) {
      if (prefill?.restoredNotice) {
        guestNote.style.display = "block";
        guestNote.textContent = prefill.restoredNotice;
      } else if (!getCurrentUser()) {
        guestNote.style.display = "block";
        guestNote.textContent = "无需先登录：现在就可以直接填写想法！点击提交时会自动暂存草稿，15 秒免费注册后一键发出，并享每日 20 次免费 AI 与采纳加油包奖励。";
      } else {
        guestNote.style.display = "none";
      }
    }

    renderSubmitPills();
    updateSubmitCounters();
    renderSubmitPreviews();
    renderSimilarPanel();
    bg.classList.add("open");
    if (titleInp) setTimeout(() => titleInp.focus(), 60);
    if (prefill?.title && prefill.title.trim().length >= 3) {
      scheduleSimilarCheck();
    }
  }

  function closeSubmitModal() {
    const bg = document.getElementById("wish-submit-modal");
    if (bg) bg.classList.remove("open");
  }

  function renderSubmitPills() {
    const catWrap = document.getElementById("wl-sub-cats");
    if (catWrap) {
      catWrap.innerHTML = CATEGORIES.map(c => `
        <button type="button" class="wl-radio-pill ${STATE.submit.category === c.key ? "active" : ""}" onclick="PoE2Wishlist.setSubmitCategory('${eAttr(c.key)}')">${eHtml(c.label)}</button>
      `).join("");
    }
    const realmWrap = document.getElementById("wl-sub-realms");
    if (realmWrap) {
      realmWrap.innerHTML = REALM_OPTIONS.map(r => `
        <button type="button" class="wl-radio-pill ${STATE.submit.realm_scope === r.key ? "active" : ""}" onclick="PoE2Wishlist.setSubmitRealm('${eAttr(r.key)}')">${eHtml(r.label)}</button>
      `).join("");
    }
  }

  function setSubmitCategory(cat) {
    STATE.submit.category = cat;
    renderSubmitPills();
    scheduleSimilarCheck();
  }

  function setSubmitRealm(realm) {
    STATE.submit.realm_scope = realm;
    renderSubmitPills();
  }

  function updateSubmitCounters() {
    const t = document.getElementById("wl-sub-title");
    const c = document.getElementById("wl-sub-content");
    const tc = document.getElementById("wl-sub-title-cnt");
    const cc = document.getElementById("wl-sub-content-cnt");
    if (t && tc) tc.textContent = `${t.value.length} / 80`;
    if (c && cc) cc.textContent = `${c.value.length} / 2000`;
  }

  function onSubmitTitleInput() {
    updateSubmitCounters();
    scheduleSimilarCheck();
  }

  function scheduleSimilarCheck() {
    clearTimeout(_similarTimer);
    const title = (document.getElementById("wl-sub-title")?.value || "").trim();
    if (title.length < 3) {
      STATE.submit.similarItems = [];
      renderSimilarPanel();
      return;
    }
    _similarTimer = setTimeout(async () => {
      try {
        const params = new URLSearchParams({ q: title, category: STATE.submit.category || "" });
        const resp = await fetch(`/api/wishes/similar?${params.toString()}`);
        const data = await resp.json();
        if (resp.ok && data.ok && Array.isArray(data.items)) {
          STATE.submit.similarItems = data.items.slice(0, 3);
        } else {
          STATE.submit.similarItems = [];
        }
        renderSimilarPanel();
      } catch (_) {}
    }, 350);
  }

  function renderSimilarPanel() {
    const box = document.getElementById("wish-similar-box");
    if (!box) return;
    const items = STATE.submit.similarItems || [];
    if (!items.length) {
      box.hidden = true;
      box.innerHTML = "";
      return;
    }
    box.hidden = false;
    box.innerHTML = `
      <div class="wl-similar-hdr">发现相似许愿（合并助力可更快排期上线）：</div>
      ${items.map(s => {
        const id = Number(s.id || 0);
        const stKey = s.status || "pending";
        const isShipped = stKey === "shipped";
        const voted = wishVoted(s);
        return `
          <div class="wl-similar-row">
            <div class="wl-similar-info">
              <span class="wl-status-pill st-${eAttr(stKey)}">${eHtml(STATUS_MAP[stKey] || stKey)}</span>
              <span class="wl-similar-title">#${id} ${eHtml(s.title || "")}</span>
              <span class="mono-num" style="font-size:12px;color:var(--muted);display:inline-flex;align-items:center;gap:2px">${SVG.upArrow}${Number(s.vote_count || 0)}</span>
            </div>
            ${isShipped
              ? `<button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2Wishlist.closeSubmitModal();PoE2Wishlist.openWishDetail(${id})">查看已上线</button>`
              : `<button type="button" class="btn ${voted ? "btn-gold-outline" : "btn-primary"}" style="padding:4px 10px;font-size:12px" onclick="PoE2Wishlist.castVote(${id})">${voted ? "已助力" : "直接助力 +1"}</button>`}
          </div>`;
      }).join("")}`;
  }

  function resizeImageFile(file, maxSide = 1440) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("读取图片失败"));
      reader.onload = () => {
        const img = new Image();
        img.onerror = () => reject(new Error("图片格式不支持"));
        img.onload = () => {
          const w = img.naturalWidth || img.width;
          const h = img.naturalHeight || img.height;
          const scale = Math.min(1, maxSide / Math.max(w, h, 1));
          const tw = Math.max(1, Math.round(w * scale));
          const th = Math.max(1, Math.round(h * scale));
          const canvas = document.createElement("canvas");
          canvas.width = tw;
          canvas.height = th;
          const ctx = canvas.getContext("2d");
          ctx.drawImage(img, 0, 0, tw, th);
          canvas.toBlob(
            blob => {
              if (!blob) { reject(new Error("图片压缩失败")); return; }
              resolve(new File([blob], (file.name || "screenshot").replace(/\.[^.]+$/, "") + ".jpg", { type: "image/jpeg" }));
            },
            "image/jpeg",
            0.86
          );
        };
        img.src = reader.result;
      };
      reader.readAsDataURL(file);
    });
  }

  async function handleUploadFiles(fileList) {
    const errEl = document.getElementById("wl-sub-error");
    const files = Array.from(fileList || []).filter(f => f && f.type && f.type.startsWith("image/"));
    if (!files.length) return;
    if (!getCurrentUser()) {
      if (errEl) errEl.textContent = "提示：上传截图需要先免费登录，您也可以先填写文字内容，登录后再补充截图。";
      return;
    }
    const remain = 3 - STATE.submit.attachments.length;
    if (remain <= 0) {
      toast("最多可附带 3 张截图");
      return;
    }
    const toUpload = files.slice(0, remain);
    STATE.submit.uploading = true;
    renderSubmitPreviews();
    if (errEl) errEl.textContent = "";

    for (const rawFile of toUpload) {
      try {
        const resized = await resizeImageFile(rawFile, 1440);
        const fd = new FormData();
        fd.append("file", resized);
        const resp = await fetch("/api/wishes/upload-image", { method: "POST", body: fd });
        const data = await resp.json();
        if (resp.status === 401) {
          if (errEl) errEl.textContent = "上传截图需要先登录，文字草稿可在提交时自动暂存。";
          break;
        }
        if (!resp.ok || !data.ok || !data.url) {
          if (errEl) errEl.textContent = data.detail || "截图上传失败";
          continue;
        }
        const cleanUrl = safeUrl(data.url);
        if (cleanUrl) STATE.submit.attachments.push(cleanUrl);
      } catch (e) {
        if (errEl) errEl.textContent = "图片处理失败：" + e.message;
      }
    }
    STATE.submit.uploading = false;
    renderSubmitPreviews();
  }

  function removeAttachment(idx) {
    STATE.submit.attachments.splice(idx, 1);
    renderSubmitPreviews();
  }

  function renderSubmitPreviews() {
    const box = document.getElementById("wl-sub-previews");
    const status = document.getElementById("wl-sub-upload-status");
    if (status) {
      status.textContent = STATE.submit.uploading
        ? "正在压缩并上传截图…"
        : `已附带 ${STATE.submit.attachments.length} / 3 张（支持 Ctrl+V 直接粘贴截图）`;
    }
    if (!box) return;
    box.innerHTML = STATE.submit.attachments.map((url, idx) => `
      <div class="wl-thumb-item">
        <img src="${eAttr(url)}" alt="已上传截图 ${idx + 1}" />
        <button type="button" class="wl-thumb-rm" aria-label="移除截图" onclick="PoE2Wishlist.removeAttachment(${idx})">${SVG.close}</button>
      </div>`).join("");
  }

  async function submitWishForm(ev) {
    if (ev) ev.preventDefault();
    const title = (document.getElementById("wl-sub-title")?.value || "").trim();
    const content = (document.getElementById("wl-sub-content")?.value || "").trim();
    const errEl = document.getElementById("wl-sub-error");
    const btn = document.getElementById("wl-sub-submit-btn");

    if (title.length < 4) {
      if (errEl) errEl.textContent = "请用至少 4 个字概括你的许愿标题";
      document.getElementById("wl-sub-title")?.focus();
      return;
    }
    if (content.length < 8) {
      if (errEl) errEl.textContent = "请简单补充使用场景或期望效果（至少 8 个字）";
      document.getElementById("wl-sub-content")?.focus();
      return;
    }
    if (errEl) errEl.textContent = "";

    // 游客草稿优先漏斗：暂存草稿并引导 15 秒免费注册
    if (!getCurrentUser()) {
      savePendingAction({
        action: "submit",
        draft: {
          title,
          content,
          category: STATE.submit.category,
          realm_scope: STATE.submit.realm_scope,
        },
      });
      closeSubmitModal();
      promptGuestRegister("您的许愿草稿已自动保存！15 秒免费注册即可提交许愿、享每日 20 次免费 AI，被采纳更有永不过期 AI 加油包与站内通知。");
      return;
    }

    if (STATE.submit.uploading) {
      if (errEl) errEl.textContent = "截图仍在上传中，请稍候片刻再提交";
      return;
    }

    if (btn) { btn.disabled = true; btn.textContent = "提交中…"; }
    try {
      const resp = await fetch("/api/wishes", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title,
          content,
          category: STATE.submit.category,
          realm_scope: STATE.submit.realm_scope,
          source_client: "web",
          client_version: "web",
          attachments: STATE.submit.attachments,
        }),
      });
      const data = await resp.json();
      if (resp.status === 401) {
        savePendingAction({
          action: "submit",
          draft: { title, content, category: STATE.submit.category, realm_scope: STATE.submit.realm_scope },
        });
        closeSubmitModal();
        promptGuestRegister("登录态已过期，您的许愿草稿已暂存，重新登录后即可提交。");
        return;
      }
      if (!resp.ok || !data.ok) {
        if (errEl) errEl.textContent = data.detail || "提交失败，请检查内容后重试";
        return;
      }
      closeSubmitModal();
      toast("许愿已提交！分享拉票可更快进入开发排期");
      await Promise.all([loadSummary(), loadWishes()]);
      const newId = Number(data.wish?.id || data.id || 0);
      if (newId > 0) openWishDetail(newId);
    } catch (e) {
      if (errEl) errEl.textContent = "网络异常：" + e.message;
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "提交我的许愿"; }
    }
  }

  /* ---------- 右侧滑出详情抽屉 (#wish-detail-drawer) ---------- */
  async function openWishDetail(wishId) {
    const id = Number(wishId || 0);
    if (!id) return;
    STATE.activeWishId = id;
    STATE.confirmWithdraw = false;
    STATE.loadingDetail = true;

    const bg = document.getElementById("wish-detail-backdrop");
    const dr = document.getElementById("wish-detail-drawer");
    if (bg) bg.classList.add("open");
    if (dr) dr.classList.add("open");

    const bodyEl = document.getElementById("wl-drawer-body");
    const hdrEl = document.getElementById("wl-drawer-hdr");
    if (hdrEl) {
      hdrEl.innerHTML = `
        <div class="wl-drawer-hdr-top">
          <span class="mono-num" style="color:var(--muted)">许愿 #${id}</span>
          <button type="button" class="btn btn-icon" aria-label="关闭详情" onclick="PoE2Wishlist.closeWishDetail()">${SVG.close}</button>
        </div>`;
    }
    if (bodyEl) bodyEl.innerHTML = '<div style="padding:36px 0;text-align:center;color:var(--muted)">正在加载许愿详情…</div>';

    try {
      const resp = await fetch(`/api/wishes/${id}`);
      const data = await resp.json();
      if (!resp.ok || !data.ok || !data.wish) throw new Error(data.detail || "未找到该许愿");
      if (STATE.activeWishId !== id) return;
      STATE.activeDetail = {
        wish: data.wish,
        merged_into: data.merged_into || null,
        comments: Array.isArray(data.comments) ? data.comments : [],
      };
      renderDetailDrawer();
    } catch (e) {
      if (bodyEl) {
        bodyEl.innerHTML = `<div class="wl-empty"><div class="wl-empty-title">加载详情失败</div><div>${eHtml(e.message)}</div></div>`;
      }
    } finally {
      STATE.loadingDetail = false;
    }
  }

  function closeWishDetail() {
    STATE.activeWishId = null;
    STATE.confirmWithdraw = false;
    const bg = document.getElementById("wish-detail-backdrop");
    const dr = document.getElementById("wish-detail-drawer");
    if (bg) bg.classList.remove("open");
    if (dr) dr.classList.remove("open");
  }

  function renderProgressTrack(status) {
    if (status === "declined") {
      return `<div class="wl-merged-banner" style="background:rgba(201,59,71,0.10);border-color:rgba(201,59,71,0.36);color:#F5A3AA"><span>当前状态：暂缓评估（具体说明请查看下方官方回复）</span></div>`;
    }
    const order = ["pending", "planned", "in_progress", "shipped"];
    const labels = ["待评估", "排期中", "开发中", "已上线"];
    const curIdx = order.indexOf(status);
    if (curIdx < 0) return "";
    return `
      <div class="wl-progress-track" aria-label="许愿进度">
        ${order.map((st, idx) => {
          let cls = "";
          if (status === "shipped") cls = "is-shipped";
          else if (idx < curIdx) cls = "is-done";
          else if (idx === curIdx) cls = "is-current";
          return `
            <div class="wl-step ${cls}">
              <div class="wl-step-bar"></div>
              <span class="wl-step-lbl">${labels[idx]}</span>
            </div>`;
        }).join("")}
      </div>`;
  }

  function canSelfWithdraw(w) {
    if (!getCurrentUser() || !w) return false;
    if (typeof w.can_delete === "boolean") return w.can_delete;
    const ownerId = w.user_id ?? w.author_id;
    const isOwner = Boolean(w.is_author)
      || (ownerId && Number(getCurrentUser().id) === Number(ownerId))
      || (w.author_name && getCurrentUser().username === w.author_name);
    if (!isOwner) return false;
    return (w.status === "pending")
      && Number(w.vote_count || 0) <= 1
      && Number(w.comment_count || 0) === 0;
  }

  function renderDetailDrawer() {
    const detail = STATE.activeDetail;
    const hdrEl = document.getElementById("wl-drawer-hdr");
    const bodyEl = document.getElementById("wl-drawer-body");
    if (!detail || !detail.wish || !hdrEl || !bodyEl) return;

    const w = detail.wish;
    const id = Number(w.id || 0);
    const stKey = w.status || "pending";
    const votes = Number(w.vote_count || 0);
    const voted = wishVoted(w);
    const badgeLbl = badgeLabelOf(w);
    const atts = wishAttachments(w);
    const comments = detail.comments || [];

    const clientLabel = w.source_client === "desktop"
      ? `桌面端 ${w.client_version || ""}`.trim()
      : "网页端";
    const realmLabel = REALM_LABEL_MAP[w.realm_scope] || "全服通用";

    hdrEl.innerHTML = `
      <div class="wl-drawer-hdr-top">
        <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
          <span class="wl-id-tag mono-num">#${id}</span>
          <span class="wl-status-pill st-${eAttr(stKey)}">${eHtml(STATUS_MAP[stKey] || stKey)}</span>
          <span class="wl-cat-pill">${eHtml(CATEGORY_MAP[w.category] || w.category || "")}</span>
          ${w.shipped_version ? `<span class="wl-ver-pill mono-num">${eHtml(w.shipped_version)}</span>` : ""}
        </div>
        <button type="button" class="btn btn-icon" aria-label="关闭详情" onclick="PoE2Wishlist.closeWishDetail()">${SVG.close}</button>
      </div>
      <div class="wl-drawer-hdr-actions">
        <button type="button" class="wl-drawer-vote-btn ${voted ? "is-voted" : ""}" onclick="PoE2Wishlist.castVote(${id})">
          ${SVG.upArrow}<span>${voted ? "已助力" : "助力 +1"}</span><span class="mono-num">${votes}</span>
        </button>
        <button type="button" class="btn" onclick="PoE2Wishlist.copyRallyFromDetail()">
          ${SVG.copy}<span>复制拉票文案</span>
        </button>
        <button type="button" class="btn btn-gold-outline" onclick="PoE2Wishlist.openPosterFromDetail()">
          ${SVG.poster}<span>${stKey === "shipped" ? "生成纪念海报" : "生成暗金海报"}</span>
        </button>
      </div>`;

    const mergedHtml = detail.merged_into ? `
      <div class="wl-merged-banner">
        <span>该许愿已合并至主提案 <strong>#${Number(detail.merged_into.id)} ${eHtml(detail.merged_into.title || "")}</strong>（助力票数已累计）</span>
        <button type="button" class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="PoE2Wishlist.openWishDetail(${Number(detail.merged_into.id)})">
          前往主许愿 ${SVG.arrowRight}
        </button>
      </div>` : "";

    const galleryHtml = atts.length ? `
      <div class="wl-detail-gallery">
        ${atts.map((u, idx) => `
          <button type="button" class="wl-detail-img-btn" onclick="PoE2Wishlist.openLightboxByIdx(${idx})" aria-label="查看大图 ${idx + 1}">
            <img src="${eAttr(u)}" alt="许愿附带截图 ${idx + 1}" loading="lazy" />
          </button>`).join("")}
      </div>` : "";

    const officialHtml = w.official_reply ? `
      <div class="wl-official-reply-box">
        <div class="wl-official-reply-hdr">
          <span style="display:inline-flex;align-items:center;gap:5px">${SVG.shield}<span>流放实验室 · 官方回复</span></span>
          ${w.shipped_version ? `<span class="wl-ver-pill mono-num">上线版本 ${eHtml(w.shipped_version)}</span>` : ""}
        </div>
        <p class="wl-official-reply-body">${eHtml(w.official_reply)}</p>
      </div>` : "";

    const withdrawHtml = canSelfWithdraw(w) ? `
      <div class="wl-withdraw-bar">
        <span>待评估且无人讨论前，你可以自主撤回这条许愿。</span>
        ${STATE.confirmWithdraw
          ? `<span style="display:inline-flex;gap:6px">
              <button type="button" class="btn" style="padding:4px 10px;font-size:12px;border-color:rgba(201,59,71,0.55);color:#F5A3AA" onclick="PoE2Wishlist.executeWithdraw(${id})">确认撤回</button>
              <button type="button" class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2Wishlist.toggleWithdrawConfirm(false)">取消</button>
            </span>`
          : `<button type="button" class="btn" style="padding:4px 10px;font-size:12px;color:#F5A3AA" onclick="PoE2Wishlist.toggleWithdrawConfirm(true)">${SVG.trash}<span>撤回许愿</span></button>`}
      </div>` : "";

    const commentsListHtml = comments.length ? comments.map(c => {
      const isSystem = Boolean(c.is_system_event || c.kind === "system" || c.is_system || c.intent_tag === "system");
      if (isSystem) {
        return `
          <div class="wl-system-event">
            <span>${eHtml(c.content || "")}</span>
            <span class="mono-num" style="flex-shrink:0">${eHtml(formatRelativeTime(c.created_at))}</span>
          </div>`;
      }
      const cBadge = badgeLabelOf(c);
      const isAdmin = c.author_role === "admin" || c.is_official;
      const intentLbl = INTENT_MAP[c.intent_tag] || "";
      return `
        <div class="wl-comment-item">
          <div class="wl-comment-hdr">
            <span class="wl-comment-user">
              <strong style="color:var(--text)">@${eHtml(authorNameOf(c))}</strong>
              ${isAdmin ? '<span class="wl-admin-chip">官方</span>' : ""}
              ${renderAuthorBadgePill(c)}
              ${intentLbl ? `<span class="wl-intent-tag">${eHtml(intentLbl)}</span>` : ""}
            </span>
            <span>${eHtml(formatRelativeTime(c.created_at))}</span>
          </div>
          <p class="wl-comment-body">${eHtml(c.content || "")}</p>
        </div>`;
    }).join("") : '<div style="font-size:12.5px;color:var(--dim);padding:8px 0">暂无讨论，来补充你的使用场景或投上一句支持吧。</div>';

    bodyEl.innerHTML = `
      ${renderProgressTrack(stKey)}
      ${mergedHtml}
      <div style="display:flex;flex-direction:column;gap:8px">
        <h2 class="wl-detail-title">${eHtml(w.title || "")}</h2>
        <div class="wl-detail-meta">
          <span class="wl-card-author">@${eHtml(authorNameOf(w))}</span>
          ${renderAuthorBadgePill(w)}
          <span>${eHtml(formatRelativeTime(w.created_at))}</span>
          <span class="wl-realm-pill">${eHtml(clientLabel)} · ${eHtml(realmLabel)}</span>
        </div>
      </div>
      <p class="wl-detail-content">${eHtml(w.content || "")}</p>
      ${galleryHtml}
      ${officialHtml}
      ${withdrawHtml}

      <section class="wl-comments-sec">
        <h3 class="wl-comments-title">讨论与进度记录 <span class="mono-num" style="color:var(--muted);font-weight:500">(${comments.length})</span></h3>
        ${w.comments_locked && getCurrentUser()?.role !== "admin"
          ? '<div style="font-size:12.5px;color:var(--muted);padding:8px 10px;border-radius:8px;background:var(--bg)">该许愿已锁定新评论，仍可浏览历史讨论记录。</div>'
          : `<form class="wl-comment-form" onsubmit="PoE2Wishlist.submitComment(event)">
          <div class="wl-intent-row">
            ${INTENT_OPTIONS.map(it => `
              <button type="button" class="wl-intent-pill ${STATE.commentIntent === it.key ? "active" : ""}" onclick="PoE2Wishlist.setCommentIntent('${eAttr(it.key)}')">${eHtml(it.label)}</button>
            `).join("")}
          </div>
          <textarea id="wl-comment-input" rows="3" maxlength="1000" placeholder="补充具体使用场景、附议理由或已上线后的实测反馈…"></textarea>
          <div style="display:flex;justify-content:flex-end">
            <button type="submit" class="btn btn-primary" id="wl-comment-submit-btn">发表评论</button>
          </div>
        </form>`}
        <div class="wl-comment-list">${commentsListHtml}</div>
      </section>`;
  }

  function setCommentIntent(intent) {
    STATE.commentIntent = INTENT_MAP[intent] ? intent : "scenario";
    const row = document.querySelector("#wish-detail-drawer .wl-intent-row");
    if (row) {
      row.querySelectorAll(".wl-intent-pill").forEach((btn, idx) => {
        btn.classList.toggle("active", INTENT_OPTIONS[idx]?.key === STATE.commentIntent);
      });
    }
  }

  async function submitComment(ev) {
    if (ev) ev.preventDefault();
    const id = Number(STATE.activeWishId || 0);
    const ta = document.getElementById("wl-comment-input");
    const btn = document.getElementById("wl-comment-submit-btn");
    const content = (ta?.value || "").trim();
    if (!id) return;
    if (content.length < 2) {
      toast("请填写至少 2 个字的评论内容");
      ta?.focus();
      return;
    }
    if (!getCurrentUser()) {
      savePendingAction({ action: "comment", wishId: id, content, intent_tag: STATE.commentIntent });
      promptGuestRegister("您的评论已暂存！15 秒免费注册后将自动回到这条许愿为您发表。");
      return;
    }

    if (btn) { btn.disabled = true; btn.textContent = "发送中…"; }
    try {
      const resp = await fetch(`/api/wishes/${id}/comments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content, intent_tag: STATE.commentIntent }),
      });
      const data = await resp.json();
      if (resp.status === 401) {
        savePendingAction({ action: "comment", wishId: id, content, intent_tag: STATE.commentIntent });
        promptGuestRegister("请先登录后发表评论，刚才的内容已自动暂存。");
        return;
      }
      if (!resp.ok || !data.ok) {
        toast(data.detail || "发表评论失败");
        return;
      }
      if (ta) ta.value = "";
      if (STATE.activeDetail) {
        if (data.comment) STATE.activeDetail.comments.push(data.comment);
        if (typeof data.comment_count === "number" && STATE.activeDetail.wish) {
          STATE.activeDetail.wish.comment_count = data.comment_count;
        }
        renderDetailDrawer();
      }
      const listItem = STATE.wishes.find(x => Number(x.id) === id);
      if (listItem && typeof data.comment_count === "number") {
        listItem.comment_count = data.comment_count;
        renderFeed();
      }
      toast("评论已发表");
    } catch (e) {
      toast("网络异常：" + e.message);
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "发表评论"; }
    }
  }

  function toggleWithdrawConfirm(flag) {
    STATE.confirmWithdraw = Boolean(flag);
    renderDetailDrawer();
  }

  async function executeWithdraw(wishId) {
    const id = Number(wishId || 0);
    if (!id) return;
    try {
      const resp = await fetch(`/api/wishes/${id}`, { method: "DELETE" });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        toast(data.detail || "撤回失败");
        return;
      }
      closeWishDetail();
      toast(`已撤回许愿 #${id}`);
      await Promise.all([loadSummary(), loadWishes()]);
    } catch (e) {
      toast("网络异常：" + e.message);
    }
  }

  /* ---------- 分享拉票与纯客户端 HTML5 Canvas 海报生成器 ---------- */
  function shareWish(wishId) {
    const id = Number(wishId || 0);
    const w = STATE.wishes.find(x => Number(x.id) === id) || STATE.activeDetail?.wish;
    if (!w) return;
    copyToClipboard(buildRallyText(w), `已复制许愿 #${id} 拉票文案，快发给群友助力吧！`);
  }

  function copyRallyFromDetail() {
    if (!STATE.activeDetail?.wish) return;
    const w = STATE.activeDetail.wish;
    copyToClipboard(buildRallyText(w), `已复制许愿 #${Number(w.id)} 拉票文案`);
  }

  function openPosterFromDetail() {
    if (!STATE.activeDetail?.wish) return;
    const w = STATE.activeDetail.wish;
    openPosterModal(w, w.status === "shipped" ? "shipped" : "rally");
  }

  function drawRoundedRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function wrapCanvasText(ctx, text, maxW, maxLines) {
    const rawLines = String(text || "").replace(/\r/g, "").split("\n");
    const out = [];
    for (const para of rawLines) {
      if (!para.trim()) {
        if (out.length && out.length < maxLines) out.push("");
        continue;
      }
      let cur = "";
      for (const ch of para) {
        if (ctx.measureText(cur + ch).width > maxW && cur) {
          out.push(cur);
          cur = ch;
          if (out.length >= maxLines) break;
        } else {
          cur += ch;
        }
      }
      if (out.length >= maxLines) break;
      if (cur) out.push(cur);
      if (out.length >= maxLines) break;
    }
    if (out.length > maxLines) out.length = maxLines;
    if (out.length === maxLines && String(text || "").length > out.join("").length + 4) {
      out[maxLines - 1] = out[maxLines - 1].slice(0, -1) + "…";
    }
    return out;
  }

  function renderWishPosterCanvas(wish, mode) {
    const isShipped = mode === "shipped";
    const W = 900;
    const H = 1080;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");

    // 1. 暗黑曜石底色
    const bg = ctx.createLinearGradient(0, 0, W, H);
    bg.addColorStop(0, "#0B090F");
    bg.addColorStop(0.55, "#15111B");
    bg.addColorStop(1, "#0A090E");
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    // 顶部柔和圣殿暗金光晕
    const rad = ctx.createRadialGradient(W * 0.5, 110, 20, W * 0.5, 110, 480);
    rad.addColorStop(0, isShipped ? "rgba(101, 202, 138, 0.16)" : "rgba(216, 168, 90, 0.18)");
    rad.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    // 2. 古铜暗金双层细边框与四角纹饰
    drawRoundedRect(ctx, 26, 26, W - 52, H - 52, 18);
    ctx.strokeStyle = isShipped ? "rgba(101, 202, 138, 0.48)" : "rgba(216, 168, 90, 0.48)";
    ctx.lineWidth = 2;
    ctx.stroke();

    drawRoundedRect(ctx, 36, 36, W - 72, H - 72, 12);
    ctx.strokeStyle = "rgba(216, 168, 90, 0.18)";
    ctx.lineWidth = 1;
    ctx.stroke();

    const cLen = 22;
    ctx.strokeStyle = isShipped ? "#65CA8A" : "#D8A85A";
    ctx.lineWidth = 2.5;
    [
      [26, 26, 1, 1],
      [W - 26, 26, -1, 1],
      [26, H - 26, 1, -1],
      [W - 26, H - 26, -1, -1],
    ].forEach(([cx, cy, dx, dy]) => {
      ctx.beginPath();
      ctx.moveTo(cx, cy + dy * cLen);
      ctx.lineTo(cx, cy);
      ctx.lineTo(cx + dx * cLen, cy);
      ctx.stroke();
    });

    // 3. 顶部品牌栏
    ctx.fillStyle = "#D8A85A";
    ctx.font = '700 18px "IBM Plex Sans", "Microsoft YaHei", "PingFang SC", sans-serif';
    ctx.fillText("流放实验室 · POE2 LAB", 64, 86);

    ctx.fillStyle = "#9B9185";
    ctx.font = '500 15px "JetBrains Mono", Consolas, monospace';
    ctx.textAlign = "right";
    ctx.fillText(isShipped ? "WISH FULFILLED · 共创纪念卡" : "COMMUNITY WISHLIST · 玩家共创拉票", W - 64, 86);
    ctx.textAlign = "left";

    ctx.strokeStyle = "rgba(216, 168, 90, 0.24)";
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(64, 108);
    ctx.lineTo(W - 64, 108);
    ctx.stroke();

    // 4. 状态徽章与编号行
    const id = Number(wish.id || 0);
    const catLabel = CATEGORY_MAP[wish.category] || "流放实验室";
    const statusLabel = isShipped
      ? (wish.shipped_version ? `愿望已成真 · ${wish.shipped_version}` : "愿望已成真 · 已上线")
      : (STATUS_MAP[wish.status] || "玩家许愿中");

    let px = 64;
    const drawPill = (label, fg, bgCol, bdCol, isMono) => {
      ctx.font = isMono
        ? '600 15px "JetBrains Mono", Consolas, monospace'
        : '600 15px "IBM Plex Sans", "Microsoft YaHei", sans-serif';
      const tw = ctx.measureText(label).width;
      const pw = tw + 26;
      drawRoundedRect(ctx, px, 134, pw, 34, 17);
      ctx.fillStyle = bgCol;
      ctx.fill();
      ctx.strokeStyle = bdCol;
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.fillStyle = fg;
      ctx.fillText(label, px + 13, 156);
      px += pw + 10;
    };

    drawPill(
      statusLabel,
      isShipped ? "#82E0A5" : "#F2CE84",
      isShipped ? "rgba(101, 202, 138, 0.16)" : "rgba(216, 168, 90, 0.16)",
      isShipped ? "rgba(101, 202, 138, 0.5)" : "rgba(216, 168, 90, 0.5)",
      false
    );
    drawPill(catLabel, "#DDD6C8", "rgba(255,255,255,0.05)", "rgba(255,255,255,0.16)", false);
    if (id > 0) drawPill(`#${id}`, "#B0A699", "rgba(255,255,255,0.04)", "rgba(255,255,255,0.14)", true);

    // 5. 大标题
    ctx.fillStyle = "#F5EFE6";
    ctx.font = '700 38px "IBM Plex Sans", "Microsoft YaHei", "PingFang SC", sans-serif';
    const titleLines = wrapCanvasText(ctx, wish.title || "流放实验室玩家许愿", W - 128, 3);
    let curY = 232;
    titleLines.forEach(line => {
      ctx.fillText(line, 64, curY);
      curY += 52;
    });

    // 6. 描述摘录或官方兑现寄语
    curY += 12;
    const descSource = wish.content || wish.official_reply || "由流放实验室社区玩家共同提议并投票推动实现。";
    ctx.fillStyle = "#B8AFA2";
    ctx.font = '400 21px "IBM Plex Sans", "Microsoft YaHei", "PingFang SC", sans-serif';
    const descLines = wrapCanvasText(ctx, descSource, W - 128, 6);
    descLines.forEach(line => {
      ctx.fillText(line, 64, curY);
      curY += 34;
    });

    // 7. 核心暗金数据铭牌（投票数 或 兑现奖励）
    const plaqueY = Math.max(curY + 36, 610);
    const plaqueH = isShipped && wish.reward_text ? 186 : 154;
    drawRoundedRect(ctx, 64, plaqueY, W - 128, plaqueH, 14);
    ctx.fillStyle = "#110E16";
    ctx.fill();
    ctx.strokeStyle = isShipped ? "rgba(101, 202, 138, 0.42)" : "rgba(216, 168, 90, 0.44)";
    ctx.lineWidth = 1.5;
    ctx.stroke();

    if (isShipped) {
      ctx.fillStyle = "#82E0A5";
      ctx.font = '700 28px "IBM Plex Sans", "Microsoft YaHei", sans-serif';
      ctx.fillText("已正式实装上线 · 感谢共创献策", 94, plaqueY + 56);
      ctx.fillStyle = "#D8A85A";
      ctx.font = '600 20px "IBM Plex Sans", "Microsoft YaHei", sans-serif';
      const creditTxt = `提案人：@${authorNameOf(wish)}${badgeLabelOf(wish) ? "  ·  " + badgeLabelOf(wish) : ""}`;
      ctx.fillText(creditTxt, 94, plaqueY + 98);
      if (wish.reward_text) {
        ctx.fillStyle = "#7EE6DD";
        ctx.font = '600 18px "JetBrains Mono", "Microsoft YaHei", sans-serif';
        ctx.fillText(`共创嘉奖：${wish.reward_text}`, 94, plaqueY + 142);
      } else {
        ctx.fillStyle = "#B0A699";
        ctx.font = '500 17px "JetBrains Mono", Consolas, monospace';
        ctx.fillText(`累计获得 ${Number(wish.vote_count || 1)} 位流放者助力`, 94, plaqueY + 136);
      }
    } else {
      const votes = Number(wish.vote_count || 0);
      ctx.fillStyle = "#F2CE84";
      ctx.beginPath();
      ctx.moveTo(114, plaqueY + 38);
      ctx.lineTo(132, plaqueY + 72);
      ctx.lineTo(96, plaqueY + 72);
      ctx.closePath();
      ctx.fill();

      ctx.font = '700 54px "JetBrains Mono", Consolas, monospace';
      ctx.fillText(String(votes), 146, plaqueY + 76);

      ctx.fillStyle = "#F2EEE7";
      ctx.font = '600 22px "IBM Plex Sans", "Microsoft YaHei", sans-serif';
      ctx.fillText("位流放者已为这条许愿助力", 94, plaqueY + 118);

      ctx.textAlign = "right";
      ctx.fillStyle = "#B0A699";
      ctx.font = '500 17px "IBM Plex Sans", "Microsoft YaHei", sans-serif';
      ctx.fillText(`提案人 @${authorNameOf(wish)}`, W - 94, plaqueY + 62);
      const bLbl = badgeLabelOf(wish);
      if (bLbl) {
        ctx.fillStyle = "#F2CE84";
        ctx.font = '600 16px "IBM Plex Sans", "Microsoft YaHei", sans-serif';
        ctx.fillText(bLbl, W - 94, plaqueY + 96);
      }
      ctx.textAlign = "left";
    }

    // 8. 底部直达链接与行动号召
    const footY = H - 156;
    ctx.strokeStyle = "rgba(216, 168, 90, 0.22)";
    ctx.beginPath();
    ctx.moveTo(64, footY);
    ctx.lineTo(W - 64, footY);
    ctx.stroke();

    ctx.fillStyle = "#F2CE84";
    ctx.font = '700 22px "IBM Plex Sans", "Microsoft YaHei", sans-serif';
    ctx.fillText(
      isShipped ? "来流放实验室许愿池，提交你的下一个好点子" : "票数越高越快安排开发！打开链接投上一票：",
      64,
      footY + 46
    );

    const targetUrl = id > 0 ? `${location.origin}/?wish=${id}` : `${location.origin}/?ws=wishes`;
    ctx.fillStyle = "#7EE6DD";
    ctx.font = '600 21px "JetBrains Mono", Consolas, monospace';
    ctx.fillText(targetUrl, 64, footY + 86);

    ctx.fillStyle = "#8E8478";
    ctx.font = '500 14px "JetBrains Mono", Consolas, monospace';
    ctx.textAlign = "right";
    ctx.fillText(`poe2lab.cc · ${new Date().toISOString().slice(0, 10)}`, W - 64, footY + 86);
    ctx.textAlign = "left";

    return canvas;
  }

  function openPosterModal(wish, mode) {
    const bg = document.getElementById("wish-poster-modal");
    const imgEl = document.getElementById("wl-poster-img");
    const dlLink = document.getElementById("wl-poster-dl");
    const titleEl = document.getElementById("wl-poster-title");
    if (!bg || !imgEl) return;

    const isShipped = mode === "shipped";
    const canvas = renderWishPosterCanvas(wish, mode);
    const dataUrl = canvas.toDataURL("image/png");
    STATE.poster.dataUrl = dataUrl;
    STATE.poster.filename = `poe2lab_wish_${Number(wish.id || 0) || "card"}_${isShipped ? "shipped" : "rally"}.png`;
    STATE.poster.shareText = buildRallyText(wish);
    STATE.poster.blob = null;
    canvas.toBlob(b => { STATE.poster.blob = b; }, "image/png");

    imgEl.src = dataUrl;
    if (dlLink) {
      dlLink.href = dataUrl;
      dlLink.download = STATE.poster.filename;
    }
    if (titleEl) {
      titleEl.textContent = isShipped ? "愿望成真 · 暗金纪念海报" : "许愿拉票 · 暗金海报 PNG";
    }
    bg.classList.add("open");
  }

  function closePosterModal() {
    const bg = document.getElementById("wish-poster-modal");
    if (bg) bg.classList.remove("open");
  }

  async function copyPosterImage() {
    if (!STATE.poster.blob || !navigator.clipboard || typeof global.ClipboardItem !== "function") {
      toast("当前浏览器不支持直接复制图片，请点击「下载 PNG 海报」保存分享");
      return;
    }
    try {
      await navigator.clipboard.write([new global.ClipboardItem({ "image/png": STATE.poster.blob })]);
      toast("海报图片已复制，可直接 Ctrl+V 粘贴到 QQ 群或微信！");
    } catch (_) {
      toast("复制图片受限，请点击「下载 PNG 海报」");
    }
  }

  function copyPosterShareText() {
    if (STATE.poster.shareText) {
      copyToClipboard(STATE.poster.shareText, "已复制拉票文案");
    }
  }

  /* ---------- 截图大图灯箱 ---------- */
  function openLightboxByIdx(idx) {
    const atts = wishAttachments(STATE.activeDetail?.wish);
    const u = atts[Number(idx)];
    if (u) openLightbox(u);
  }

  function openLightbox(url) {
    const safe = safeUrl(url);
    if (!safe) return;
    const bg = document.getElementById("wish-lightbox-modal");
    const img = document.getElementById("wl-lightbox-img");
    if (!bg || !img) return;
    img.src = safe;
    bg.classList.add("open");
  }

  function closeLightbox() {
    const bg = document.getElementById("wish-lightbox-modal");
    if (bg) bg.classList.remove("open");
  }

  global.PoE2Wishlist = {
    initFromBoot,
    syncNotificationsFromAuth,
    onEnterWorkspace,
    ensureWorkshopLinks,
    openFromContext,
    switchView,
    setFilter,
    toggleMineFilter,
    onSearchInput,
    goToPage,
    loadWishes,
    loadSummary,
    castVote,
    shareWish,
    openSubmitModal,
    closeSubmitModal,
    setSubmitCategory,
    setSubmitRealm,
    updateSubmitCounters,
    onSubmitTitleInput,
    handleUploadFiles,
    removeAttachment,
    submitWishForm,
    openWishDetail,
    closeWishDetail,
    setCommentIntent,
    submitComment,
    toggleWithdrawConfirm,
    executeWithdraw,
    copyRallyFromDetail,
    openPosterFromDetail,
    openPosterModal,
    closePosterModal,
    copyPosterImage,
    copyPosterShareText,
    openLightboxByIdx,
    openLightbox,
    closeLightbox,
    toggleNotifDropdown,
    closeNotifDropdown,
    onClickNotification,
    markAllNotificationsRead,
    showCelebrationModal,
    closeCelebrationModal,
    celebrationOpenWish,
    celebrationOpenWallet,
    celebrationGeneratePoster,
    BADGE_LABEL_MAP,
  };
})(window);
