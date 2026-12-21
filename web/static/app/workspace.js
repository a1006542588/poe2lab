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
      if (btn) {
        const isCur = w === target;
        btn.classList.toggle("active", isCur);
        if (isCur) btn.setAttribute("aria-current", "page");
        else btn.removeAttribute("aria-current");
      }
    });
    const dBtn = document.getElementById("topbar-desktop-btn");
    if (dBtn) {
      const isDesk = target === "workshop" && (subTab === "desktop" || (!subTab && window.PoE2Workshop?.getTab?.() === "desktop"));
      dBtn.classList.toggle("active", Boolean(isDesk));
    }
    if (window.PoE2Topbar) window.PoE2Topbar.syncActiveState(target);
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

/* ==========================================================================
   Wraeclast Sanctum Topbar Controller:
   - Priority+ Overflow Manager (zero clipped tabs at every desktop width)
   - Native Popover fallback positioning & auto-close on menu actions
   - Syncs ARIA checkbox states for ambient FX/SFX toggles
   ========================================================================== */
window.PoE2Topbar = (function initPoE2Topbar() {
  let rafId = 0;
  let overflowIds = [];

  function getActiveWs() {
    return document.body.getAttribute("data-ws") || "chat";
  }

  function closePopover(el) {
    if (!el) return;
    try {
      if (typeof el.hidePopover === "function" && el.matches(":popover-open")) el.hidePopover();
    } catch (_) {}
  }

  function positionFallbackPopover(pop, trigger) {
    if (!pop || !trigger) return;
    if (typeof CSS !== "undefined" && CSS.supports && CSS.supports("position-area", "block-end")) return;
    const rect = trigger.getBoundingClientRect();
    const popRect = pop.getBoundingClientRect();
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const pad = 10;
    let left = rect.right - (popRect.width || 240);
    if (left < pad) left = pad;
    if (left + (popRect.width || 240) > vw - pad) left = Math.max(pad, vw - (popRect.width || 240) - pad);
    let top = rect.bottom + 8;
    if (top + (popRect.height || 200) > vh - pad && rect.top - (popRect.height || 200) - 8 > pad) {
      top = rect.top - (popRect.height || 200) - 8;
    }
    pop.style.position = "fixed";
    pop.style.inset = "auto";
    pop.style.left = Math.round(left) + "px";
    pop.style.top = Math.round(top) + "px";
  }

  function syncFxAria() {
    ["topbar-fx-btn", "topbar-sfx-btn"].forEach(id => {
      const btn = document.getElementById(id);
      if (btn) btn.setAttribute("aria-checked", btn.classList.contains("active") ? "true" : "false");
    });
  }

  function syncActiveState(activeWs) {
    const cur = activeWs || getActiveWs();
    const moreBtn = document.getElementById("ws-more-btn");
    const moreMenu = document.getElementById("ws-more-menu");
    const moreDot = document.getElementById("ws-more-dot");
    const wishesDot = document.getElementById("wstab-wishes-dot");
    const inOverflow = overflowIds.includes(cur);
    if (moreBtn) {
      moreBtn.classList.toggle("active", inOverflow);
    }
    if (moreDot && wishesDot) {
      moreDot.classList.toggle("show", overflowIds.includes("wishes") && wishesDot.classList.contains("show"));
    }
    if (moreMenu) {
      moreMenu.querySelectorAll("[data-ws]").forEach(item => {
        const isCur = item.getAttribute("data-ws") === cur;
        item.classList.toggle("active", isCur);
        if (isCur) item.setAttribute("aria-current", "page");
        else item.removeAttribute("aria-current");
      });
    }
  }

  function rebuildOverflowMenu(tabs) {
    const moreMenu = document.getElementById("ws-more-menu");
    if (!moreMenu) return;
    moreMenu.innerHTML = "";
    const cur = getActiveWs();
    tabs.forEach(tab => {
      const ws = tab.getAttribute("data-ws");
      if (!ws) return;
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tp-menu-item" + (ws === cur ? " active" : "");
      btn.setAttribute("role", "menuitem");
      btn.setAttribute("data-ws", ws);
      btn.setAttribute("data-tp-close", "");
      if (ws === cur) btn.setAttribute("aria-current", "page");
      const ic = tab.querySelector("svg.ic");
      const lbl = (tab.querySelector(".ws-tab-lbl")?.textContent || tab.textContent || "").trim();
      const icWrap = document.createElement("span");
      icWrap.className = "tp-mi-ic" + (ws === cur ? " tp-mi-ic-gold" : "");
      icWrap.setAttribute("aria-hidden", "true");
      if (ic) icWrap.appendChild(ic.cloneNode(true));
      const title = document.createElement("span");
      title.className = "tp-mi-title";
      title.textContent = lbl;
      btn.appendChild(icWrap);
      btn.appendChild(title);
      if (ws === "wishes") {
        const srcDot = document.getElementById("wstab-wishes-dot");
        if (srcDot && srcDot.classList.contains("show")) {
          const dot = document.createElement("span");
          dot.className = "wstab-dot show";
          dot.setAttribute("aria-hidden", "true");
          btn.appendChild(dot);
        }
      }
      btn.addEventListener("click", () => {
        closePopover(moreMenu);
        switchWorkspace(ws);
      });
      moreMenu.appendChild(btn);
    });
  }

  function layoutNavNow() {
    const zone = document.getElementById("topbar-nav-zone");
    const nav = document.getElementById("ws-nav");
    const moreBtn = document.getElementById("ws-more-btn");
    if (!zone || !nav || !moreBtn) return;

    const tabs = Array.from(nav.querySelectorAll(".ws-tab"));
    if (!tabs.length) return;

    // Mobile (<=760px): full-width horizontal scroll row, never hide into overflow menu
    if (window.innerWidth <= 760) {
      nav.classList.remove("ws-compact");
      tabs.forEach(t => t.classList.remove("ws-overflowed"));
      moreBtn.hidden = true;
      overflowIds = [];
      syncActiveState();
      if (window.PoE2FX) window.PoE2FX.syncAllNavGlides();
      return;
    }

    const avail = Math.floor(zone.clientWidth);
    if (avail <= 0) return;

    // Step 1: Test full mode (icons + labels)
    nav.classList.remove("ws-compact");
    tabs.forEach(t => t.classList.remove("ws-overflowed"));
    moreBtn.hidden = true;
    const gap = 2;
    let totalFull = 0;
    tabs.forEach((t, i) => {
      totalFull += t.offsetWidth + (i > 0 ? gap : 0);
    });

    if (totalFull <= avail) {
      overflowIds = [];
      syncActiveState();
      if (window.PoE2FX) window.PoE2FX.syncAllNavGlides();
      return;
    }

    // Step 2: Switch to compact typography-only tabs (still shows all 9 tabs down to ~1260px!)
    nav.classList.add("ws-compact");
    const compactWidths = tabs.map(t => t.offsetWidth);
    let totalCompact = compactWidths.reduce((acc, w, i) => acc + w + (i > 0 ? gap : 0), 0);

    if (totalCompact <= avail) {
      overflowIds = [];
      syncActiveState();
      if (window.PoE2FX) window.PoE2FX.syncAllNavGlides();
      return;
    }

    // Step 3: Priority+ overflow — move rightmost non-fitting tabs into "更多" popover
    moreBtn.hidden = false;
    const moreW = (moreBtn.offsetWidth || 64) + 4;
    const budget = Math.max(80, avail - moreW);
    let used = 0;
    const overflowTabs = [];
    tabs.forEach((t, i) => {
      const w = compactWidths[i] + (i > 0 ? gap : 0);
      if (i === 0 || used + w <= budget) {
        used += w;
      } else {
        t.classList.add("ws-overflowed");
        overflowTabs.push(t);
      }
    });

    if (!overflowTabs.length) {
      moreBtn.hidden = true;
      overflowIds = [];
    } else {
      overflowIds = overflowTabs.map(t => t.getAttribute("data-ws")).filter(Boolean);
      rebuildOverflowMenu(overflowTabs);
    }
    syncActiveState();
    if (window.PoE2FX) window.PoE2FX.syncAllNavGlides();
  }

  function relayout() {
    if (rafId) cancelAnimationFrame(rafId);
    rafId = requestAnimationFrame(() => {
      rafId = 0;
      layoutNavNow();
    });
  }

  function bindPopoverBehaviors() {
    const pairs = [
      ["ws-more-menu", "ws-more-btn"],
      ["topbar-tools-menu", "topbar-tools-btn"],
      ["topbar-acct-menu", "topbar-acct-btn"],
    ];
    pairs.forEach(([popId, btnId]) => {
      const pop = document.getElementById(popId);
      const btn = document.getElementById(btnId);
      if (!pop || !btn) return;
      pop.addEventListener("toggle", ev => {
        if (ev.newState === "open") {
          positionFallbackPopover(pop, btn);
          if (popId === "topbar-tools-menu") syncFxAria();
          if (popId === "ws-more-menu") syncActiveState();
        }
      });
      pop.addEventListener("click", ev => {
        const closer = ev.target && ev.target.closest ? ev.target.closest("[data-tp-close]") : null;
        if (closer) closePopover(pop);
        if (ev.target && ev.target.closest && ev.target.closest(".tp-toggle-row")) {
          requestAnimationFrame(syncFxAria);
        }
      });
    });

    // Keep notification dropdown mutually exclusive with native popovers
    const bellBtn = document.getElementById("notif-bell-btn");
    if (bellBtn) {
      bellBtn.addEventListener("click", () => {
        pairs.forEach(([popId]) => closePopover(document.getElementById(popId)));
      });
    }
  }

  function init() {
    bindPopoverBehaviors();
    const topbar = document.getElementById("app-topbar");
    const left = document.getElementById("topbar-left");
    const right = document.getElementById("topbar-right");
    if (typeof ResizeObserver !== "undefined" && topbar) {
      const ro = new ResizeObserver(() => relayout());
      ro.observe(topbar);
      if (left) ro.observe(left);
      if (right) ro.observe(right);
    }
    window.addEventListener("resize", relayout, { passive: true });
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(relayout).catch(() => {});
    }
    const wishesDot = document.getElementById("wstab-wishes-dot");
    if (wishesDot && typeof MutationObserver !== "undefined") {
      new MutationObserver(() => syncActiveState()).observe(wishesDot, { attributes: true, attributeFilter: ["class"] });
    }
    relayout();
    setTimeout(relayout, 120);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init, { once: true });
  } else {
    init();
  }

  return { relayout, syncActiveState, syncFxAria };
})();
