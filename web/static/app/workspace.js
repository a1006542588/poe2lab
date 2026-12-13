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
