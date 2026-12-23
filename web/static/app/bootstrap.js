async function init() {
  const [authData, cfg, hoverData] = await Promise.all([
    fetch("/api/auth/me").then(r => r.json()).catch(() => ({ authenticated: false })),
    fetch("/api/config").then(r => r.json()),
    fetch("/api/hover_data?scope=keywords").then(r => r.json()).catch(() => ({})),
  ]);

  if (authData.badge_catalog && window.PoE2Badges) {
    window.PoE2Badges.syncCatalog(authData.badge_catalog);
  }
  CURRENT_USER = authData.authenticated ? authData.user : null;
  CURRENT_QUOTA = authData.quota || null;
  adoptOldBuilds();
  restoreSavedPob2Profile();
  if (authData.site) SITE_INFO = { ...SITE_INFO, ...authData.site };
  renderAuthUI();
  if (window.PoE2Wishlist && typeof window.PoE2Wishlist.initFromBoot === "function") {
    window.PoE2Wishlist.initFromBoot(authData);
  }
  try {
    const sp = new URLSearchParams(window.location.search);
    if (sp.get("wallet") === "1" && CURRENT_USER && typeof openWalletModal === "function") {
      setTimeout(() => openWalletModal(true), 220);
    }
  } catch (_) {}

  HOVER_KEYWORDS = hoverData.keywords || {};

  UNIQUE_INDEX = (cfg.unique_index || [])
    .filter(x => x.name && x.name.length >= 2)
    .sort((a, b) => b.name.length - a.name.length);
  UNIQUE_NAME_TO_SLUG = {};
  UNIQUE_INDEX.forEach(x => { UNIQUE_NAME_TO_SLUG[x.name] = x.slug; });

  SKILL_INDEX = (cfg.skill_index || [])
    .filter(x => x.name && x.name.length >= 2)
    .sort((a, b) => b.name.length - a.name.length);

  BASE_INDEX = (cfg.base_index || [])
    .filter(x => x.name && x.name.length >= 3)
    .sort((a, b) => b.name.length - a.name.length);

  CLOUD_MODELS = cfg.models || [];
  if (!ACTIVE_MODEL_SLUG && cfg.default_model_slug) ACTIVE_MODEL_SLUG = cfg.default_model_slug;
  renderCloudModelsUI();

  const savedMode = localStorage.getItem("poe2_agent_mode");
  document.getElementById("agent-mode").value = (savedMode === "multi" || savedMode === "single" || savedMode === "auto") ? savedMode : "single";
  updateConciseBtn();

  const st = cfg.stats;
  document.getElementById("stat-card").innerHTML =
    `装备词缀：<strong style="color:var(--gold)">${st.total_records.toLocaleString()}</strong> 条（${st.category_count} 分类）<br/>` +
    `装备底材：<strong style="color:var(--gold)">${(st.base_count || 0).toLocaleString()}</strong> 件（${(st.base_categories || []).length} 部位）｜ 瓦尔腐化附魔：<strong style="color:var(--gold)">${st.vaal_enchant_count || 0}</strong> 条 ｜ 常规工艺：<strong style="color:var(--gold)">${st.crafting_count || 0}</strong> 件<br/>` +
    `传奇暗金：<strong style="color:var(--gold)">${st.unique_count}</strong> 件（含详情卡片与图标）<br/>` +
    `独立技能库：<strong style="color:var(--gold)">${st.skill_count}</strong> 条 ｜ 机制词典：<strong style="color:var(--gold)">${st.keyword_count}</strong> 条<br/>` +
    `天赋树节点：<strong style="color:var(--gold)">${(st.passive_count || 0).toLocaleString()}</strong> 个（含加点规划与最短路径算点）`;

  window.fmtCatCn = function fmtCatCn(cat) {
    return String(cat || "")
      .replace(/\(str_dex\)/gi, "（力敏）")
      .replace(/\(str_int\)/gi, "（力智）")
      .replace(/\(dex_int\)/gi, "（敏智）")
      .replace(/\(str\)/gi, "（力量）")
      .replace(/\(dex\)/gi, "（敏捷）")
      .replace(/\(int\)/gi, "（智慧）");
  };

  const fillSel = (id, arr) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    (arr || []).forEach(v => { const o = document.createElement("option"); o.value = v; o.textContent = fmtCatCn(v); sel.appendChild(o); });
  };
  fillSel("s-cat", st.categories);
  fillSel("s-src", st.sources);
  fillSel("b-group", st.base_groups);
  fillSel("b-cat", st.base_categories);
  fillSel("u-tab", st.unique_tabs);
  fillSel("u-cls", st.unique_classes);
  refreshCustomTagOptions(st.unique_custom_tags || []);

  await loadConversations();
  runUniqueSearch();
  const qs = new URLSearchParams(location.search);
  const remixId = qs.get("remix");
  const plazaGuideId = qs.get("plaza");
  const filterShareId = qs.get("filter_share");
  const wishIdParam = qs.get("wish");
  const hashWishMatch = /^#wishlist[/:](\d+)$/i.exec(location.hash || "");
  const deepWishId = Number(wishIdParam || (hashWishMatch ? hashWishMatch[1] : 0)) || 0;
  const wantWishes = qs.get("ws") === "wishes"
    || qs.get("tab") === "wishlist"
    || qs.get("tab") === "wishes"
    || location.hash === "#wishlist"
    || deepWishId > 0;
  const wantDesktop = qs.get("desktop") === "1" || qs.get("tab") === "desktop" || location.hash === "#desktop";
  const wantRegister = qs.get("register") === "1";
  if (remixId) remixSharedBuild(remixId);
  else if (filterShareId) {
    switchWorkspace("workshop", null, { instant: true });
    setTimeout(() => {
      if (window.PoE2Workshop?.openSharedFilter) window.PoE2Workshop.openSharedFilter(filterShareId);
    }, 100);
  } else if (plazaGuideId) {
    switchWorkspace("plaza", null, { instant: true });
    setTimeout(() => openPlazaGuide(plazaGuideId), 120);
  } else if (wantWishes) {
    switchWorkspace("wishes", null, { instant: true });
    if (deepWishId > 0) {
      setTimeout(() => {
        if (window.PoE2Wishlist?.openWishDetail) window.PoE2Wishlist.openWishDetail(deepWishId);
      }, 120);
    }
  } else if (wantDesktop) {
    openDesktopHelper({ instant: true });
  }
  if (wantRegister && !CURRENT_USER && typeof openAuthModal === "function") {
    setTimeout(() => openAuthModal("register"), 160);
  }
  // Dynamically sync live desktop release version (v3.x.x) into topbar, sidebar & home hero banner
  fetch("/api/workshop/desktop_info")
    .then(r => r.json())
    .then(info => {
      const v = String(info?.version || "").trim();
      if (!v) return;
      const topVer = document.getElementById("topbar-desktop-ver");
      if (topVer) topVer.textContent = "v" + v;
      const sideVer = document.getElementById("sidebar-desktop-ver");
      if (sideVer) sideVer.textContent = "v" + v + " · 免费";
      const heroVer = document.getElementById("hero-desktop-ver");
      if (heroVer) heroVer.textContent = "🔥 纯 Rust 架构 · v" + v;
      const heroDl = document.getElementById("hero-dl-ver");
      if (heroDl) heroDl.textContent = "下载 Windows 安装包 (v" + v + ")";
    })
    .catch(() => {});
  setInterval(updateCarryTreeChip, 1500);
}
