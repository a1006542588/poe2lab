function toggleConvSidebar() {
  if (window.innerWidth <= 960) {
    const isConv = document.getElementById("pane-conv").classList.contains("mobile-active");
    switchMobilePane(isConv ? "chat" : "conv");
    return;
  }
  const shell = document.getElementById("app-shell");
  shell.classList.toggle("sidebar-collapsed");
  setTimeout(() => { if (TREE.loaded) { resizeTreeCanvas(); renderTree(); } }, 200);
}
function switchMobilePane(side) {
  const map = { left: "atlas", right: "chat", conv: "conv", chat: "chat", atlas: "atlas" };
  const target = map[side] || "chat";
  ["conv", "chat", "atlas"].forEach(p => {
    const el = document.getElementById("pane-" + p);
    if (el) el.classList.toggle("mobile-active", p === target);
  });
}
function scrollNavTabs(dir) {
  const el = document.getElementById("atlas-nav-tabs");
  if (!el) return;
  el.scrollBy({ left: dir * 192, behavior: "smooth" });
}
function updateNavScrollBtns() {
  const el = document.getElementById("atlas-nav-tabs");
  const prev = document.getElementById("nav-prev");
  const next = document.getElementById("nav-next");
  if (!el || !prev || !next) return;
  prev.disabled = el.scrollLeft <= 2;
  next.disabled = el.scrollLeft + el.clientWidth >= el.scrollWidth - 2;
}
(function initNavTabsScroll() {
  const el = document.getElementById("atlas-nav-tabs");
  if (!el) return;
  el.addEventListener("scroll", updateNavScrollBtns, { passive: true });
  el.addEventListener("wheel", e => {
    if (Math.abs(e.deltaY) > Math.abs(e.deltaX)) {
      e.preventDefault();
      el.scrollLeft += e.deltaY;
    }
  }, { passive: false });
  updateNavScrollBtns();
})();

function switchLeftTab(tab) {
  if (INTEL_TABS.includes(tab)) LAST_INTEL_TAB = tab;
  if (ATLAS_DB_TABS.includes(tab)) LAST_ATLAS_TAB = tab;
  ["uniques", "mods", "market", "wiki", "builds", "rag", "bases", "craft", "skills", "tree", "asc", "anoint", "logic"].forEach(t => {
    const tb = document.getElementById("tab-" + t);
    const vw = document.getElementById("view-" + t);
    if (tb) tb.classList.toggle("active", tab === t);
    if (vw) vw.classList.toggle("active", tab === t);
  });
  // 离开天赋树时自动退出全屏，免得下次回来时页面还盖着整个窗口
  if (tab !== "tree") {
    const treeView = document.getElementById("view-tree");
    if (treeView && treeView.classList.contains("tree-zoomed")) {
      treeView.classList.remove("tree-zoomed");
      const fsBtn = document.getElementById("tree-fs-btn");
      if (fsBtn) fsBtn.textContent = "全屏";
    }
  }
  const activeBtn = document.getElementById("tab-" + tab);
  if (activeBtn) activeBtn.scrollIntoView({ behavior: "smooth", inline: "nearest", block: "nearest" });
  if (tab === "market") ensureMarketLoaded();
  if (tab === "wiki") ensureWikiLoaded();
  if (tab === "builds") ensureMetaBuildsLoaded();
  if (tab === "rag") ensureRagLoaded();
  if (tab === "bases" && !document.getElementById("b-tbody").children.length) runBaseSearch();
  if (tab === "craft") ensureCraftingLoaded();
  if (tab === "skills" && !document.getElementById("sk-grid").children.length) runSkillSearch();
  if (tab === "tree") ensureTreeLoaded();
  if (tab === "asc") ensureAscLoaded();
  if (tab === "anoint") ensureAnointsLoaded();
  if (tab === "logic") loadCustomLogic();
}

function switchWorkspace(ws, subTab, opts) {
  const valid = ["chat", "intel", "forge", "market", "atlas", "tree", "plaza", "workshop", "wishes"];
  const target = valid.includes(ws) ? ws : "chat";
  const instant = Boolean(opts && opts.instant);
  const apply = () => {
    document.body.setAttribute("data-ws", target);
    if (target !== "chat") document.body.classList.remove("drawer-open");
    valid.forEach(w => {
      const btn = document.getElementById("wstab-" + w);
      if (btn) btn.classList.toggle("active", w === target);
    });
    const dBtn = document.getElementById("topbar-desktop-btn");
    if (dBtn) {
      const isDesk = target === "workshop" && (subTab === "desktop" || (!subTab && window.PoE2Workshop?.getTab?.() === "desktop"));
      dBtn.classList.toggle("active", Boolean(isDesk));
    }
    if (window.PoE2FX) requestAnimationFrame(() => window.PoE2FX.syncAllNavGlides());
  };
  if (!instant && window.PoE2FX) window.PoE2FX.playSound("tab");
  if (!instant && document.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    try {
      const vt = document.startViewTransition(apply);
      if (vt && vt.finished) vt.finished.catch(() => {});
    } catch {
      apply();
    }
  } else {
    apply();
  }
  if (target === "forge" && window.ForgeSim) {
    ForgeSim.ensureInit();
  } else if (target === "market") {
    switchLeftTab("market");
    ensureMarketLoaded();
  } else if (target === "intel") {
    const activeIntel = INTEL_TABS.find(t => document.getElementById("view-" + t)?.classList.contains("active"));
    switchLeftTab(activeIntel || LAST_INTEL_TAB || "rag");
  } else if (target === "atlas") {
    const activeDb = ATLAS_DB_TABS.find(t => document.getElementById("view-" + t)?.classList.contains("active"));
    switchLeftTab(activeDb || LAST_ATLAS_TAB || "uniques");
  } else if (target === "tree") {
    switchLeftTab("tree");
    if (typeof renderPobWorkbench === "function") renderPobWorkbench();
    setTimeout(() => {
      if (typeof TREE !== "undefined" && TREE.loaded && typeof resizeTreeCanvas === "function") {
        resizeTreeCanvas();
        renderTree();
      }
    }, 60);
  } else if (target === "plaza") {
    loadPlaza();
  } else if (target === "workshop" && window.PoE2Workshop) {
    PoE2Workshop.ensureInit(subTab || null);
    if (window.PoE2Wishlist?.ensureWorkshopLinks) {
      requestAnimationFrame(() => window.PoE2Wishlist.ensureWorkshopLinks());
    }
  } else if (target === "wishes" && window.PoE2Wishlist?.onEnterWorkspace) {
    window.PoE2Wishlist.onEnterWorkspace(subTab || null);
  }
}
