/* ==========================================================================
   流放实验室 · 游戏内中文市集浮窗交互控制器 (Zero-Dependency ES6)
   ========================================================================== */
(function () {
  "use strict";

  const OPACITY_STEPS = [0.96, 0.86, 0.76];

  const state = {
    meta: null,
    realm: "global",
    league: "",
    hasCookie: false,
    bilingual: false,
    pinned: false,
    opacityIdx: 0,
    selectedItem: null, // { name, type, cn, en, unique, disc }
    statGroups: [
      { id: "sg_1", type: "and", min: "", filters: [] },
    ],
    nextGroupSeq: 2,
    activeQueryId: "",
    activePortalUrl: "",
    fetchedItems: [],
    totalResults: 0,
    hasMore: false,
    isSearching: false,
    itemSuggestTimer: null,
    itemSuggestHits: [],
    itemSuggestIdx: -1,
    statSuggestTimers: {},
    statSuggestHits: {},
    statSuggestIdx: {},
  };

  function api() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function escHtml(s) {
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  let toastTimer = null;
  function showToast(msg, ms = 2400) {
    const el = document.getElementById("mkt-toast");
    if (!el) return;
    el.textContent = String(msg || "");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, ms);
  }

  function fillSelect(selId, options, grouped = false) {
    const sel = document.getElementById(selId);
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = "";
    if (grouped) {
      for (const g of options || []) {
        if (g.group === "不限") {
          for (const o of g.options || []) {
            const opt = document.createElement("option");
            opt.value = o.id || "";
            opt.textContent = state.bilingual && o.en ? `${o.cn} (${o.en})` : o.cn;
            sel.appendChild(opt);
          }
          continue;
        }
        const og = document.createElement("optgroup");
        og.label = g.group;
        for (const o of g.options || []) {
          const opt = document.createElement("option");
          opt.value = o.id || "";
          opt.textContent = state.bilingual && o.en ? `${o.cn} (${o.en})` : o.cn;
          og.appendChild(opt);
        }
        sel.appendChild(og);
      }
    } else {
      for (const o of options || []) {
        const opt = document.createElement("option");
        opt.value = o.id || "";
        opt.textContent = state.bilingual && o.en ? `${o.cn} (${o.en})` : o.cn;
        sel.appendChild(opt);
      }
    }
    if (prev && Array.from(sel.options).some((x) => x.value === prev)) {
      sel.value = prev;
    }
  }

  function renderTopMeta() {
    const realmBtn = document.getElementById("mkt-realm-btn");
    const ratePill = document.getElementById("mkt-rate-pill");
    const cookieBadge = document.getElementById("mkt-cookie-badge");
    const isCn = state.realm === "cn";
    if (realmBtn) {
      realmBtn.textContent = `${isCn ? "腾讯国服" : "国际服"} · ${state.league || (isCn ? "国服" : "Global")}`;
      realmBtn.classList.toggle("is-cn", isCn);
    }
    if (ratePill && state.meta && state.meta.rates) {
      ratePill.textContent = `1D ≈ ${state.meta.rates.d2e}E`;
    }
    if (cookieBadge) {
      if (state.hasCookie) {
        cookieBadge.textContent = "⚡ 已绑 POESESSID · 支持秒传藏身处";
        cookieBadge.classList.add("is-bound");
      } else {
        cookieBadge.textContent = "游客直连 · 可一键复制密语/跳官盘";
        cookieBadge.classList.remove("is-bound");
      }
    }
    const btnSc = document.getElementById("btn-lang-sc");
    const btnBi = document.getElementById("btn-lang-bi");
    if (btnSc) btnSc.classList.toggle("is-active", !state.bilingual);
    if (btnBi) btnBi.classList.toggle("is-active", state.bilingual);
  }

  function renderPresets() {
    const row = document.getElementById("mkt-presets-row");
    if (!row || !state.meta) return;
    row.innerHTML = (state.meta.presets || []).map((p) => (
      `<button type="button" class="mkt-preset-chip" data-preset="${escHtml(p.id)}" title="点击立即搜索 ${escHtml(p.label)}">` +
        `<span class="mkt-preset-tag">${escHtml(p.tag)}</span>` +
        `<span>${escHtml(p.label)}</span>` +
      `</button>`
    )).join("");
    row.querySelectorAll(".mkt-preset-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        const pid = btn.getAttribute("data-preset");
        const p = (state.meta.presets || []).find((x) => x.id === pid);
        if (p) {
          applyParamsToForm(p.params || {});
          runSearch();
        }
      });
    });
  }

  function renderBookmarks(list) {
    const cnt = document.getElementById("bm-count");
    const el = document.getElementById("bm-list");
    const arr = Array.isArray(list) ? list : [];
    if (cnt) cnt.textContent = String(arr.length);
    if (!el) return;
    if (!arr.length) {
      el.innerHTML = `<div class="mkt-dd-empty">暂无收藏，配置好筛选后点「⭐ 收藏」即可保存</div>`;
      return;
    }
    el.innerHTML = arr.map((b) => (
      `<div class="mkt-dd-item" data-bm="${escHtml(b.id)}">` +
        `<span class="mkt-dd-item-title">${escHtml(b.title)}</span>` +
        `<button type="button" class="mkt-dd-del" data-del="${escHtml(b.id)}" title="删除收藏">✕</button>` +
      `</div>`
    )).join("");
    el.querySelectorAll(".mkt-dd-item").forEach((row) => {
      row.addEventListener("click", (ev) => {
        if (ev.target && ev.target.closest(".mkt-dd-del")) return;
        const bid = row.getAttribute("data-bm");
        const bm = arr.find((x) => String(x.id) === String(bid));
        if (bm && bm.params) {
          closeDrawers();
          applyParamsToForm(bm.params);
          runSearch();
        }
      });
    });
    el.querySelectorAll(".mkt-dd-del").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const bid = btn.getAttribute("data-del");
        const a = api();
        if (!a) return;
        const r = await a.market_delete_bookmark(bid);
        if (r && r.ok) {
          state.meta.bookmarks = r.bookmarks || [];
          renderBookmarks(state.meta.bookmarks);
          showToast("已删除收藏");
        }
      });
    });
  }

  function renderHistory(list) {
    const el = document.getElementById("hist-list");
    const arr = Array.isArray(list) ? list : [];
    if (!el) return;
    if (!arr.length) {
      el.innerHTML = `<div class="mkt-dd-empty">暂无搜索记录</div>`;
      return;
    }
    el.innerHTML = arr.map((h) => (
      `<div class="mkt-dd-item" data-hid="${escHtml(h.id)}">` +
        `<span class="mkt-dd-item-title">${escHtml(h.title)}</span>` +
        `<span class="mkt-dd-item-sub mono">${escHtml(h.total)}条</span>` +
      `</div>`
    )).join("");
    el.querySelectorAll(".mkt-dd-item").forEach((row) => {
      row.addEventListener("click", () => {
        const hid = row.getAttribute("data-hid");
        const item = arr.find((x) => String(x.id) === String(hid));
        if (item && item.params) {
          closeDrawers();
          applyParamsToForm(item.params);
          runSearch();
        }
      });
    });
  }

  function closeDrawers() {
    const b = document.getElementById("drawer-bookmarks");
    const h = document.getElementById("drawer-history");
    if (b) b.hidden = true;
    if (h) h.hidden = true;
  }

  function toggleDrawer(which) {
    const target = document.getElementById(which === "bookmarks" ? "drawer-bookmarks" : "drawer-history");
    const other = document.getElementById(which === "bookmarks" ? "drawer-history" : "drawer-bookmarks");
    if (other) other.hidden = true;
    if (target) target.hidden = !target.hidden;
  }

  // ------------------------------------------------------------------
  // Item Autocomplete Combobox
  // ------------------------------------------------------------------
  function renderSelectedItemChip() {
    const chip = document.getElementById("selected-item-chip");
    const clr = document.getElementById("btn-clear-item");
    const inp = document.getElementById("f-item-search");
    if (state.selectedItem) {
      const it = state.selectedItem;
      const lbl = it.cn || it.name || it.type;
      const enSub = it.en && it.en !== lbl ? ` (${it.en})` : "";
      if (chip) {
        chip.hidden = false;
        chip.innerHTML =
          `<span>已锁定：<strong>${escHtml(lbl)}</strong><span style="opacity:.72">${escHtml(enSub)}</span></span>` +
          `<button type="button" class="mkt-dd-del" onclick="PoE2MarketUI.clearItemSelection()" title="清除">✕</button>`;
      }
      if (clr) clr.hidden = false;
    } else {
      if (chip) chip.hidden = true;
      if (clr) clr.hidden = !(inp && inp.value.trim());
    }
  }

  function selectItem(it) {
    state.selectedItem = it;
    const inp = document.getElementById("f-item-search");
    const dd = document.getElementById("item-suggest-list");
    if (inp) {
      inp.value = it.cn || it.name || it.type;
      inp.setAttribute("aria-expanded", "false");
    }
    if (dd) dd.hidden = true;
    state.itemSuggestHits = [];
    state.itemSuggestIdx = -1;
    renderSelectedItemChip();
  }

  function clearItemSelection() {
    state.selectedItem = null;
    const inp = document.getElementById("f-item-search");
    const dd = document.getElementById("item-suggest-list");
    if (inp) {
      inp.value = "";
      inp.setAttribute("aria-expanded", "false");
    }
    if (dd) dd.hidden = true;
    renderSelectedItemChip();
  }

  function renderItemSuggestions() {
    const dd = document.getElementById("item-suggest-list");
    const inp = document.getElementById("f-item-search");
    if (!dd) return;
    if (!state.itemSuggestHits.length) {
      dd.hidden = true;
      if (inp) inp.setAttribute("aria-expanded", "false");
      return;
    }
    dd.innerHTML = state.itemSuggestHits.map((it, idx) => (
      `<div class="mkt-sug-row${idx === state.itemSuggestIdx ? " is-active" : ""}" role="option" data-idx="${idx}">` +
        `<div class="mkt-sug-main">` +
          `<span class="mkt-sug-cn${it.unique ? " is-unique" : ""}">${escHtml(it.cn)}</span>` +
          `<span class="mkt-sug-en">${escHtml(it.en)}</span>` +
        `</div>` +
        `<span class="mkt-sug-badge ${it.unique ? "badge-unique" : "badge-base"}">${it.unique ? "传奇" : "底材"}</span>` +
      `</div>`
    )).join("");
    dd.hidden = false;
    if (inp) inp.setAttribute("aria-expanded", "true");
    dd.querySelectorAll(".mkt-sug-row").forEach((row) => {
      row.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        const i = Number(row.getAttribute("data-idx"));
        if (state.itemSuggestHits[i]) selectItem(state.itemSuggestHits[i]);
      });
    });
  }

  function bindItemAutocomplete() {
    const inp = document.getElementById("f-item-search");
    if (!inp) return;
    inp.addEventListener("input", () => {
      state.selectedItem = null;
      renderSelectedItemChip();
      const q = inp.value.trim();
      clearTimeout(state.itemSuggestTimer);
      if (!q) {
        state.itemSuggestHits = [];
        renderItemSuggestions();
        return;
      }
      state.itemSuggestTimer = setTimeout(async () => {
        const a = api();
        if (!a) return;
        const cat = (document.getElementById("f-category") || {}).value || "";
        const hits = await a.market_suggest_items(q, 18, cat);
        state.itemSuggestHits = Array.isArray(hits) ? hits : [];
        state.itemSuggestIdx = state.itemSuggestHits.length ? 0 : -1;
        renderItemSuggestions();
      }, 90);
    });
    inp.addEventListener("keydown", (ev) => {
      const dd = document.getElementById("item-suggest-list");
      const open = dd && !dd.hidden && state.itemSuggestHits.length > 0;
      if (ev.key === "ArrowDown" && open) {
        ev.preventDefault();
        state.itemSuggestIdx = (state.itemSuggestIdx + 1) % state.itemSuggestHits.length;
        renderItemSuggestions();
      } else if (ev.key === "ArrowUp" && open) {
        ev.preventDefault();
        state.itemSuggestIdx = (state.itemSuggestIdx - 1 + state.itemSuggestHits.length) % state.itemSuggestHits.length;
        renderItemSuggestions();
      } else if (ev.key === "Enter") {
        ev.preventDefault();
        if (open && state.itemSuggestIdx >= 0 && state.itemSuggestHits[state.itemSuggestIdx]) {
          selectItem(state.itemSuggestHits[state.itemSuggestIdx]);
        }
        runSearch();
      } else if (ev.key === "Escape" && open) {
        ev.stopPropagation();
        dd.hidden = true;
      }
    });
    inp.addEventListener("blur", () => {
      setTimeout(() => {
        const dd = document.getElementById("item-suggest-list");
        if (dd) dd.hidden = true;
      }, 160);
    });
  }

  // ------------------------------------------------------------------
  // Stat Filter Groups & Autocomplete
  // ------------------------------------------------------------------
  function addStatGroup() {
    const id = `sg_${state.nextGroupSeq++}`;
    state.statGroups.push({ id, type: "count", min: "1", filters: [] });
    renderStatGroups();
  }

  function removeStatGroup(gid) {
    if (state.statGroups.length <= 1) {
      state.statGroups[0].filters = [];
      state.statGroups[0].type = "and";
      state.statGroups[0].min = "";
    } else {
      state.statGroups = state.statGroups.filter((g) => g.id !== gid);
    }
    renderStatGroups();
  }

  function addStatToGroup(gid, stObj) {
    let grp = state.statGroups.find((g) => g.id === gid) || state.statGroups[0];
    if (!grp) {
      grp = { id: `sg_${state.nextGroupSeq++}`, type: "and", min: "", filters: [] };
      state.statGroups.push(grp);
    }
    // 防重复添加同一 stat_id 到同组
    if (grp.filters.some((f) => f.id === stObj.id)) {
      showToast(`该词缀已在当前条件组中：${stObj.cn}`);
      return;
    }
    grp.filters.push({
      id: stObj.id,
      t: stObj.t || "explicit",
      type_cn: stObj.type_cn || "",
      cn: stObj.cn || stObj.en || stObj.id,
      en: stObj.en || "",
      min: stObj.min != null ? String(stObj.min) : "",
      max: stObj.max != null ? String(stObj.max) : "",
      disabled: false,
    });
    renderStatGroups();
  }

  function renderStatSuggestions(gid) {
    const dd = document.getElementById(`sg-sug-${gid}`);
    if (!dd) return;
    const hits = state.statSuggestHits[gid] || [];
    const activeIdx = state.statSuggestIdx[gid] ?? -1;
    if (!hits.length) {
      dd.hidden = true;
      return;
    }
    dd.innerHTML = hits.map((st, idx) => (
      `<div class="mkt-sug-row${idx === activeIdx ? " is-active" : ""}" data-idx="${idx}">` +
        `<div class="mkt-sug-main">` +
          `<span class="mkt-sug-cn">${escHtml(st.cn)}</span>` +
          `<span class="mkt-sug-en">${escHtml(st.en)}</span>` +
        `</div>` +
        `<span class="mkt-sug-badge badge-${escHtml(st.t)}">${escHtml(st.type_cn || st.t)}</span>` +
      `</div>`
    )).join("");
    dd.hidden = false;
    dd.querySelectorAll(".mkt-sug-row").forEach((row) => {
      row.addEventListener("mousedown", (ev) => {
        ev.preventDefault();
        const i = Number(row.getAttribute("data-idx"));
        if (hits[i]) {
          addStatToGroup(gid, hits[i]);
          const inp = document.getElementById(`sg-inp-${gid}`);
          if (inp) inp.value = "";
          state.statSuggestHits[gid] = [];
          dd.hidden = true;
        }
      });
    });
  }

  function renderStatGroups() {
    const box = document.getElementById("stat-groups-container");
    if (!box) return;
    box.innerHTML = state.statGroups.map((grp, gIdx) => {
      const rowsHtml = (grp.filters || []).map((f, fIdx) => {
        const badgeCls = `badge-${escHtml(f.t || "explicit")}`;
        const labelTxt = state.bilingual && f.en && f.en !== f.cn ? `${f.cn} (${f.en})` : f.cn;
        return (
          `<div class="mkt-stat-row${f.disabled ? " is-disabled" : ""}">` +
            `<input type="checkbox" ${f.disabled ? "" : "checked"} data-sg-chk="${escHtml(grp.id)}" data-fidx="${fIdx}" title="启用/暂禁该词缀" />` +
            `<div class="mkt-stat-label" title="${escHtml(f.cn + (f.en ? "\n" + f.en : ""))}">` +
              `<span class="mkt-sug-badge ${badgeCls}">${escHtml(f.type_cn || (f.t === "pseudo" ? "综合" : "显性"))}</span>` +
              `<span class="mkt-stat-txt">${escHtml(labelTxt)}</span>` +
            `</div>` +
            `<input type="number" class="mkt-num" placeholder="最低" step="any" value="${escHtml(f.min)}" data-sg-min="${escHtml(grp.id)}" data-fidx="${fIdx}" />` +
            `<input type="number" class="mkt-num" placeholder="最高" step="any" value="${escHtml(f.max)}" data-sg-max="${escHtml(grp.id)}" data-fidx="${fIdx}" />` +
            `<button type="button" class="mkt-dd-del" data-sg-del="${escHtml(grp.id)}" data-fidx="${fIdx}" title="移除词缀">✕</button>` +
          `</div>`
        );
      }).join("");

      return (
        `<div class="mkt-stat-group" data-gid="${escHtml(grp.id)}">` +
          `<div class="mkt-sg-head">` +
            `<select class="mkt-select mkt-sg-type" data-sg-type="${escHtml(grp.id)}">` +
              `<option value="and"${grp.type === "and" ? " selected" : ""}>全部满足 (AND)</option>` +
              `<option value="count"${grp.type === "count" ? " selected" : ""}>至少满足 N 条 (COUNT)</option>` +
              `<option value="not"${grp.type === "not" ? " selected" : ""}>排除以下词缀 (NOT)</option>` +
            `</select>` +
            (grp.type === "count"
              ? `<input type="number" class="mkt-num mkt-sg-min" placeholder="≥条数" min="1" value="${escHtml(grp.min || "1")}" data-sg-gmin="${escHtml(grp.id)}" />`
              : "") +
            (gIdx > 0 || (grp.filters && grp.filters.length > 0)
              ? `<button type="button" class="mkt-dd-del" data-sg-rm="${escHtml(grp.id)}" title="清空/移除此组">✕</button>`
              : "") +
          `</div>` +
          (rowsHtml ? `<div class="mkt-sg-rows">${rowsHtml}</div>` : "") +
          `<div class="mkt-combo-wrap">` +
            `<input type="text" id="sg-inp-${escHtml(grp.id)}" class="mkt-input" placeholder="+ 添加词缀（如：移速、最大生命、火抗、精魂、技能等级…）" autocomplete="off" spellcheck="false" />` +
            `<div class="mkt-suggest-list" id="sg-sug-${escHtml(grp.id)}" hidden></div>` +
          `</div>` +
        `</div>`
      );
    }).join("");

    // Bind group controls
    box.querySelectorAll("[data-sg-type]").forEach((sel) => {
      sel.addEventListener("change", () => {
        const g = state.statGroups.find((x) => x.id === sel.getAttribute("data-sg-type"));
        if (g) {
          g.type = sel.value;
          if (g.type === "count" && !g.min) g.min = "1";
          renderStatGroups();
        }
      });
    });
    box.querySelectorAll("[data-sg-gmin]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = state.statGroups.find((x) => x.id === inp.getAttribute("data-sg-gmin"));
        if (g) g.min = inp.value;
      });
    });
    box.querySelectorAll("[data-sg-rm]").forEach((btn) => {
      btn.addEventListener("click", () => removeStatGroup(btn.getAttribute("data-sg-rm")));
    });
    box.querySelectorAll("[data-sg-chk]").forEach((chk) => {
      chk.addEventListener("change", () => {
        const g = state.statGroups.find((x) => x.id === chk.getAttribute("data-sg-chk"));
        const i = Number(chk.getAttribute("data-fidx"));
        if (g && g.filters[i]) {
          g.filters[i].disabled = !chk.checked;
          chk.closest(".mkt-stat-row").classList.toggle("is-disabled", !chk.checked);
        }
      });
    });
    box.querySelectorAll("[data-sg-min]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = state.statGroups.find((x) => x.id === inp.getAttribute("data-sg-min"));
        const i = Number(inp.getAttribute("data-fidx"));
        if (g && g.filters[i]) g.filters[i].min = inp.value;
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") runSearch(); });
    });
    box.querySelectorAll("[data-sg-max]").forEach((inp) => {
      inp.addEventListener("input", () => {
        const g = state.statGroups.find((x) => x.id === inp.getAttribute("data-sg-max"));
        const i = Number(inp.getAttribute("data-fidx"));
        if (g && g.filters[i]) g.filters[i].max = inp.value;
      });
      inp.addEventListener("keydown", (ev) => { if (ev.key === "Enter") runSearch(); });
    });
    box.querySelectorAll("[data-sg-del]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const g = state.statGroups.find((x) => x.id === btn.getAttribute("data-sg-del"));
        const i = Number(btn.getAttribute("data-fidx"));
        if (g && g.filters[i]) {
          g.filters.splice(i, 1);
          renderStatGroups();
        }
      });
    });

    // Bind stat autocomplete for each group
    for (const grp of state.statGroups) {
      const gid = grp.id;
      const inp = document.getElementById(`sg-inp-${gid}`);
      if (!inp) continue;
      inp.addEventListener("input", () => {
        const q = inp.value.trim();
        clearTimeout(state.statSuggestTimers[gid]);
        if (!q) {
          state.statSuggestHits[gid] = [];
          renderStatSuggestions(gid);
          return;
        }
        state.statSuggestTimers[gid] = setTimeout(async () => {
          const a = api();
          if (!a) return;
          const hits = await a.market_suggest_stats(q, 24, "");
          state.statSuggestHits[gid] = Array.isArray(hits) ? hits : [];
          state.statSuggestIdx[gid] = state.statSuggestHits[gid].length ? 0 : -1;
          renderStatSuggestions(gid);
        }, 90);
      });
      inp.addEventListener("keydown", (ev) => {
        const dd = document.getElementById(`sg-sug-${gid}`);
        const hits = state.statSuggestHits[gid] || [];
        const open = dd && !dd.hidden && hits.length > 0;
        if (ev.key === "ArrowDown" && open) {
          ev.preventDefault();
          state.statSuggestIdx[gid] = ((state.statSuggestIdx[gid] ?? -1) + 1) % hits.length;
          renderStatSuggestions(gid);
        } else if (ev.key === "ArrowUp" && open) {
          ev.preventDefault();
          state.statSuggestIdx[gid] = ((state.statSuggestIdx[gid] ?? 0) - 1 + hits.length) % hits.length;
          renderStatSuggestions(gid);
        } else if (ev.key === "Enter") {
          ev.preventDefault();
          const idx = state.statSuggestIdx[gid] ?? 0;
          if (open && hits[idx]) {
            addStatToGroup(gid, hits[idx]);
            inp.value = "";
            state.statSuggestHits[gid] = [];
            dd.hidden = true;
          } else if (!inp.value.trim()) {
            runSearch();
          }
        } else if (ev.key === "Escape" && open) {
          ev.stopPropagation();
          dd.hidden = true;
        }
      });
      inp.addEventListener("blur", () => {
        setTimeout(() => {
          const dd = document.getElementById(`sg-sug-${gid}`);
          if (dd) dd.hidden = true;
        }, 160);
      });
    }
  }

  // ------------------------------------------------------------------
  // Collect & Apply Form Params
  // ------------------------------------------------------------------
  const FIELD_MAP = [
    ["f-category", "category"],
    ["f-rarity", "rarity"],
    ["f-status", "status"],
    ["f-sort", "sort"],
    ["f-price-currency", "price_currency"],
    ["f-price-min", "price_min"],
    ["f-price-max", "price_max"],
    ["f-indexed", "indexed"],
    ["f-account", "account"],
    ["f-ilvl-min", "ilvl_min"],
    ["f-ilvl-max", "ilvl_max"],
    ["f-quality-min", "quality_min"],
    ["f-quality-max", "quality_max"],
    ["f-dps-min", "dps_min"],
    ["f-dps-max", "dps_max"],
    ["f-pdps-min", "pdps_min"],
    ["f-pdps-max", "pdps_max"],
    ["f-edps-min", "edps_min"],
    ["f-edps-max", "edps_max"],
    ["f-aps-min", "aps_min"],
    ["f-aps-max", "aps_max"],
    ["f-crit-min", "crit_min"],
    ["f-crit-max", "crit_max"],
    ["f-ar-min", "ar_min"],
    ["f-ar-max", "ar_max"],
    ["f-ev-min", "ev_min"],
    ["f-ev-max", "ev_max"],
    ["f-es-min", "es_min"],
    ["f-es-max", "es_max"],
    ["f-spirit-min", "spirit_min"],
    ["f-spirit-max", "spirit_max"],
    ["f-sockets-min", "rune_sockets_min"],
    ["f-sockets-max", "rune_sockets_max"],
    ["f-map-tier-min", "map_tier_min"],
    ["f-map-tier-max", "map_tier_max"],
    ["f-gem-lvl-min", "gem_level_min"],
    ["f-gem-lvl-max", "gem_level_max"],
    ["f-gem-sock-min", "gem_sockets_min"],
    ["f-gem-sock-max", "gem_sockets_max"],
    ["f-unid-tier-min", "unidentified_tier_min"],
    ["f-unid-tier-max", "unidentified_tier_max"],
    ["f-corrupted", "corrupted"],
    ["f-fractured", "fractured"],
    ["f-desecrated", "desecrated"],
  ];

  function collectParams() {
    const params = {};
    const inp = document.getElementById("f-item-search");
    if (state.selectedItem) {
      if (state.selectedItem.name) params.item_name = state.selectedItem.name;
      if (state.selectedItem.type) params.item_type = state.selectedItem.type;
      if (state.selectedItem.disc) params.item_disc = state.selectedItem.disc;
      params.item_label = state.selectedItem.cn || state.selectedItem.name || state.selectedItem.type;
    } else if (inp && inp.value.trim()) {
      params.term = inp.value.trim();
    }
    for (const [elId, key] of FIELD_MAP) {
      const el = document.getElementById(elId);
      if (!el) continue;
      const v = String(el.value || "").trim();
      if (v !== "") params[key] = v;
    }
    const colEl = document.getElementById("f-collapse");
    if (colEl && colEl.checked) params.collapse = "true";
    params.stat_groups = state.statGroups.map((g) => ({
      type: g.type,
      min: g.min,
      filters: (g.filters || []).map((f) => ({
        id: f.id,
        t: f.t,
        type_cn: f.type_cn,
        cn: f.cn,
        en: f.en,
        min: f.min,
        max: f.max,
        disabled: Boolean(f.disabled),
      })),
    }));
    return params;
  }

  function resetAll() {
    clearItemSelection();
    for (const [elId] of FIELD_MAP) {
      const el = document.getElementById(elId);
      if (el) el.value = "";
    }
    const stEl = document.getElementById("f-status");
    if (stEl) stEl.value = state.realm === "cn" ? "securable" : "available";
    const sortEl = document.getElementById("f-sort");
    if (sortEl) sortEl.value = "price_asc";
    const colEl = document.getElementById("f-collapse");
    if (colEl) colEl.checked = false;
    state.statGroups = [{ id: `sg_${state.nextGroupSeq++}`, type: "and", min: "", filters: [] }];
    renderStatGroups();
  }

  function applyParamsToForm(params) {
    resetAll();
    if (!params || typeof params !== "object") return;
    if (params.item_name || params.item_type) {
      selectItem({
        name: params.item_name || "",
        type: params.item_type || "",
        disc: params.item_disc || "",
        cn: params.item_label || params.item_name || params.item_type,
        en: [params.item_name, params.item_type].filter(Boolean).join(" "),
        unique: Boolean(params.item_name),
      });
    } else if (params.term) {
      const inp = document.getElementById("f-item-search");
      if (inp) inp.value = params.term;
      renderSelectedItemChip();
    }
    for (const [elId, key] of FIELD_MAP) {
      if (params[key] !== undefined && params[key] !== null && params[key] !== "") {
        const el = document.getElementById(elId);
        if (el) el.value = String(params[key]);
      }
    }
    const colEl = document.getElementById("f-collapse");
    if (colEl) colEl.checked = String(params.collapse || "") === "true";

    if (Array.isArray(params.stat_groups) && params.stat_groups.length > 0) {
      state.statGroups = params.stat_groups.map((g) => ({
        id: `sg_${state.nextGroupSeq++}`,
        type: g.type || "and",
        min: g.min != null ? String(g.min) : "",
        filters: (g.filters || []).map((f) => ({
          id: f.id || "",
          t: f.t || (String(f.id || "").startsWith("pseudo.") ? "pseudo" : "explicit"),
          type_cn: f.type_cn || (String(f.id || "").startsWith("pseudo.") ? "综合" : "显性"),
          cn: f.cn || f.en || f.id || "",
          en: f.en || "",
          min: f.min != null ? String(f.min) : "",
          max: f.max != null ? String(f.max) : "",
          disabled: Boolean(f.disabled),
        })),
      }));
      renderStatGroups();
    }
    // Auto-open fold if equip or misc values are set
    const equipKeys = ["ilvl_min", "dps_min", "pdps_min", "edps_min", "ar_min", "ev_min", "es_min", "spirit_min", "rune_sockets_min"];
    const miscKeys = ["map_tier_min", "gem_level_min", "corrupted", "fractured", "desecrated"];
    const fEq = document.getElementById("fold-equip");
    const fMi = document.getElementById("fold-misc");
    if (fEq) fEq.open = equipKeys.some((k) => params[k] != null && params[k] !== "");
    if (fMi) fMi.open = miscKeys.some((k) => params[k] != null && params[k] !== "");
  }

  // ------------------------------------------------------------------
  // Search Execution & Results Rendering
  // ------------------------------------------------------------------
  function renderCardHtml(it, idx) {
    const titleCn = it.name_cn && it.name_cn !== it.type_cn ? it.name_cn : (it.type_cn || it.name_en || it.type_en);
    const baseCn = it.name_cn && it.name_cn !== it.type_cn ? it.type_cn : "";
    const enFull = [it.name_en, it.type_en].filter(Boolean).join(" · ");

    const statsHtml = (it.stats_summary || []).map((s) =>
      `<span class="mkt-stat-pill mono">${escHtml(s.k)} ${escHtml(s.v)}</span>`
    ).join("");
    const propsHtml = (it.prop_badges || []).map((p) =>
      `<span class="mkt-prop-pill">${escHtml(p)}</span>`
    ).join("");
    const flagsHtml = (it.flags || []).map((fl) =>
      `<span class="mkt-flag-pill">${escHtml(fl)}</span>`
    ).join("");

    const modsHtml = (it.mods || []).map((m, mIdx) => {
      let tierHtml = "";
      if (m.tier) {
        const rk = Number(m.tier_rank || 99);
        const tcls = rk === 1 ? "tier-t1" : (rk === 2 ? "tier-t2" : (rk === 3 ? "tier-t3" : "tier-tx"));
        tierHtml = `<span class="mkt-tier-tag mono ${tcls}">${escHtml(m.tier)}</span>`;
      }
      const rngHtml = m.range ? `<span class="mkt-roll-rng mono">(${escHtml(m.range)})</span>` : "";
      const enHtml = state.bilingual && m.en && m.en !== m.cn
        ? `<span class="mkt-mod-en">${escHtml(m.en)}</span>` : "";
      const addBtn = m.stat_id
        ? `<button type="button" class="mkt-mod-add" data-add-idx="${idx}" data-add-midx="${mIdx}" title="将此词缀加入左侧筛选">+</button>`
        : "";
      return (
        `<div class="mkt-mod-line kind-${escHtml(m.kind || "explicit")}">` +
          `<div class="mkt-mod-content">${tierHtml}<span class="mkt-mod-cn">${escHtml(m.cn)}</span>${rngHtml}${enHtml}</div>` +
          `${addBtn}` +
        `</div>`
      );
    }).join("");

    const priceMain = it.amount > 0 ? `${it.amount} ${it.currency_short}` : "未标价";
    let priceEq = "";
    if (it.amount > 0) {
      if (it.currency !== "divine" && it.divine_eq >= 0.5) {
        priceEq = `≈ ${it.divine_eq} D · ${it.exalted_eq} E`;
      } else if (it.currency !== "exalted" && it.exalted_eq > 0) {
        priceEq = `≈ ${it.exalted_eq} E`;
      }
    }

    const sellerStatusHtml = it.is_instant_buyout
      ? `<span class="mkt-instant-pill">⚡ 异步直购${it.fee > 0 ? ` · ${it.fee.toLocaleString()}金` : ""}</span>`
      : (it.is_online
        ? `<span class="mkt-online-pill">● 在线${it.online_status ? ` (${escHtml(it.online_status)})` : ""}</span>`
        : `<span class="mkt-offline-pill">○ 离线</span>`);

    const primaryLabel = it.is_instant_buyout
      ? (state.hasCookie && it.hideout_token ? "⚡ 秒传藏身处购买" : "⚡ 去官盘秒传购买")
      : "💬 复制交易密语";

    return (
      `<article class="mkt-card rarity-${escHtml(it.rarity || "normal")}">` +
        `<div class="mkt-card-visual">` +
          `<div class="mkt-icon-box">${it.icon ? `<img src="${escHtml(it.icon)}" alt="" loading="lazy" />` : "◆"}</div>` +
          (it.ilvl > 0 ? `<span class="mkt-ilvl-pill mono">iLvl ${it.ilvl}</span>` : "") +
          (it.sockets > 0 ? `<span class="mkt-ilvl-pill mono">${it.sockets} 孔</span>` : "") +
        `</div>` +
        `<div class="mkt-card-info">` +
          `<div class="mkt-card-title-row">` +
            `<span class="mkt-item-name">${escHtml(titleCn)}</span>` +
            (baseCn ? `<span class="mkt-item-base">${escHtml(baseCn)}</span>` : "") +
            (it.stack_size > 1 ? `<span class="mkt-prop-pill mono">×${it.stack_size}</span>` : "") +
          `</div>` +
          (state.bilingual && enFull ? `<div class="mkt-item-en-sub">${escHtml(enFull)}</div>` : "") +
          ((statsHtml || propsHtml || flagsHtml) ? `<div class="mkt-badges-row">${statsHtml}${propsHtml}${flagsHtml}</div>` : "") +
          (modsHtml ? `<div class="mkt-mods-list">${modsHtml}</div>` : "") +
        `</div>` +
        `<div class="mkt-card-trade">` +
          `<div class="mkt-price-box">` +
            `<div class="mkt-price-main mono">${escHtml(priceMain)}</div>` +
            (priceEq ? `<div class="mkt-price-eq mono">${escHtml(priceEq)}</div>` : "") +
          `</div>` +
          `<div class="mkt-seller-box">` +
            `${sellerStatusHtml}` +
            `<span class="mkt-seller-ign" title="${escHtml(it.ign || it.account)}">${escHtml(it.ign || it.account || "匿名卖家")}</span>` +
            (it.indexed_rel ? `<span class="mkt-listed-time">${escHtml(it.indexed_rel)}</span>` : "") +
          `</div>` +
          `<div class="mkt-trade-btns">` +
            `<button type="button" class="mkt-act-primary${it.is_instant_buyout ? " is-instant" : ""}" data-act-buy="${idx}">${primaryLabel}</button>` +
            `<div class="mkt-act-subrow">` +
              `<button type="button" class="mkt-act-sub" data-act-whisper="${idx}" title="复制官方交易密语到剪贴板">💬 密语</button>` +
              `<button type="button" class="mkt-act-sub" data-act-portal="${idx}" title="在浏览器打开官盘市集">↗ 官盘</button>` +
            `</div>` +
          `</div>` +
        `</div>` +
      `</article>`
    );
  }

  function renderResults(append = false) {
    const welcome = document.getElementById("mkt-welcome-state");
    const listEl = document.getElementById("mkt-cards-list");
    const loadMoreWrap = document.getElementById("mkt-loadmore-wrap");
    if (welcome) welcome.hidden = true;
    if (!listEl) return;

    if (!state.fetchedItems.length) {
      listEl.innerHTML =
        `<div class="mkt-empty-state">` +
          `<div class="mkt-empty-icon">🔍</div>` +
          `<div class="mkt-empty-title">当前筛选条件下暂无在售挂单</div>` +
          `<div class="mkt-empty-desc">建议适当放宽最低数值、切换交易模式为「直购 + 在线面交」，或点左侧「↺ 重置」重试。</div>` +
        `</div>`;
      if (loadMoreWrap) loadMoreWrap.hidden = true;
      return;
    }

    if (!append) {
      listEl.innerHTML = state.fetchedItems.map((it, idx) => renderCardHtml(it, idx)).join("");
    } else {
      listEl.innerHTML = state.fetchedItems.map((it, idx) => renderCardHtml(it, idx)).join("");
    }
    bindResultCardButtons(listEl);
    if (loadMoreWrap) loadMoreWrap.hidden = !state.hasMore;
  }

  function bindResultCardButtons(container) {
    container.querySelectorAll("[data-act-buy]").forEach((btn) => {
      btn.addEventListener("click", () => handleBuyClick(Number(btn.getAttribute("data-act-buy"))));
    });
    container.querySelectorAll("[data-act-whisper]").forEach((btn) => {
      btn.addEventListener("click", () => handleWhisperCopy(Number(btn.getAttribute("data-act-whisper"))));
    });
    container.querySelectorAll("[data-act-portal]").forEach((btn) => {
      btn.addEventListener("click", () => openPortal());
    });
    container.querySelectorAll("[data-add-idx]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.getAttribute("data-add-idx"));
        const mi = Number(btn.getAttribute("data-add-midx"));
        const it = state.fetchedItems[i];
        const m = it && it.mods ? it.mods[mi] : null;
        if (!m || !m.stat_id) return;
        let sid = String(m.stat_id);
        if (sid.startsWith("rune.")) sid = "augment." + sid.slice(5);
        const t = sid.split(".")[0] || "explicit";
        const typeCnMap = {
          pseudo: "综合", explicit: "显性", implicit: "基底", enchant: "附魔",
          augment: "符文", rune: "符文", fractured: "分裂", crafted: "工艺",
          desecrated: "亵渎", skill: "技能", sanctum: "圣所",
        };
        const numMatch = String(m.cn || "").match(/[+-]?(\d+(?:\.\d+)?)/);
        const tplCn = String(m.cn || "").replace(/[+-]?\d+(?:\.\d+)?/g, "#");
        const tplEn = String(m.en || "").replace(/[+-]?\d+(?:\.\d+)?/g, "#");
        addStatToGroup(state.statGroups[0].id, {
          id: sid,
          t,
          type_cn: typeCnMap[t] || "显性",
          cn: tplCn || m.cn,
          en: tplEn || m.en,
          min: numMatch ? numMatch[1] : "",
        });
        showToast(`已添加词缀筛选：${tplCn || m.cn}`);
      });
    });
  }

  async function handleBuyClick(idx) {
    const it = state.fetchedItems[idx];
    const a = api();
    if (!it || !a) return;
    if (it.is_instant_buyout) {
      if (state.hasCookie && it.hideout_token) {
        showToast("正在请求传送至卖家藏身处…");
        const r = await a.travel_to_hideout(
          state.realm,
          it.hideout_token || "",
          it.whisper_token || "",
          it.whisper || "",
          state.activePortalUrl || ""
        );
        if (r && r.ok) {
          showToast(r.message || "已发送传送指令，请切回游戏查看！");
          if (r.mode === "hideout_travel" || r.mode === "teleported") close(true);
        } else {
          showToast((r && r.error) || "传送失败，可点「↗ 官盘」前往购买", 3500);
        }
      } else {
        openPortal();
        showToast("已打开官方市集页面，点「Travel to Hideout」秒传（绑定 POESESSID 后支持浮窗内直传）", 3800);
      }
    } else {
      await handleWhisperCopy(idx);
    }
  }

  async function handleWhisperCopy(idx) {
    const it = state.fetchedItems[idx];
    const a = api();
    if (!it || !a) return;
    if (it.whisper) {
      await a.copy_text(it.whisper);
      showToast(`已复制交易密语（${it.ign || it.account}），切回游戏按 Enter + Ctrl+V 发送`);
      return;
    }
    if (state.hasCookie && it.whisper_token) {
      const r = await a.travel_to_hideout(state.realm, "", it.whisper_token, "", state.activePortalUrl || "");
      if (r && r.ok) {
        showToast(r.message || "已发送官方交易密语！");
        return;
      }
    }
    openPortal();
    showToast("该挂单为异步直购，已打开官方市集页面");
  }

  async function runSearch() {
    if (state.isSearching) return;
    const a = api();
    if (!a) return;
    closeDrawers();
    state.isSearching = true;
    const goBtn = document.getElementById("btn-search-go");
    const listEl = document.getElementById("mkt-cards-list");
    const welcome = document.getElementById("mkt-welcome-state");
    const loadMoreWrap = document.getElementById("mkt-loadmore-wrap");
    const metaEl = document.getElementById("mkt-results-meta");
    if (goBtn) { goBtn.disabled = true; goBtn.textContent = "检索中…"; }
    if (welcome) welcome.hidden = true;
    if (loadMoreWrap) loadMoreWrap.hidden = true;
    if (listEl) {
      listEl.innerHTML = `<div class="mkt-loading-box"><div class="mkt-spinner"></div><div>正在直连官方 Trade2 实盘并转译简体中文…</div></div>`;
    }

    try {
      const params = collectParams();
      const res = await a.market_execute_search(params, state.realm);
      state.activePortalUrl = (res && res.portal_url) || "";
      if (!res || !res.ok) {
        const errTxt = (res && res.error) || "查询失败，请稍后重试";
        if (metaEl) metaEl.innerHTML = `<span class="mkt-meta-main" style="color:var(--crimson)">检索未完成</span>`;
        if (listEl) {
          listEl.innerHTML =
            `<div class="mkt-error-box">` +
              `<div class="mkt-error-title">无法获取官方市集挂单</div>` +
              `<div style="font-size:12.5px;line-height:1.65">${escHtml(errTxt)}</div>` +
              (state.activePortalUrl ? `<div style="margin-top:10px"><button type="button" class="mkt-btn" onclick="PoE2MarketUI.openPortal()">在浏览器打开官方市集 ↗</button></div>` : "") +
            `</div>`;
        }
        return;
      }
      state.activeQueryId = res.query_id || "";
      state.fetchedItems = Array.isArray(res.items) ? res.items : [];
      state.totalResults = Number(res.total || 0);
      state.hasMore = Boolean(res.has_more);
      if (res.history && state.meta) {
        state.meta.history = res.history;
        renderHistory(res.history);
      }
      if (metaEl) {
        metaEl.innerHTML =
          `<span class="mkt-meta-main">共找到 <strong class="mono" style="color:var(--gold-bright)">${state.totalResults.toLocaleString()}</strong> 条 · 已展示 <strong class="mono">${state.fetchedItems.length}</strong> 条</span>` +
          (res.resolved_note ? `<span class="mkt-meta-note">${escHtml(res.resolved_note)}</span>` : "");
      }
      renderResults(false);
      const scr = document.getElementById("mkt-results-scroll");
      if (scr) scr.scrollTop = 0;
    } catch (e) {
      if (listEl) {
        listEl.innerHTML = `<div class="mkt-error-box"><div class="mkt-error-title">查询异常</div><div>${escHtml(String(e))}</div></div>`;
      }
    } finally {
      state.isSearching = false;
      if (goBtn) { goBtn.disabled = false; goBtn.textContent = "🔍 搜索市集"; }
    }
  }

  async function loadMore() {
    if (state.isSearching || !state.activeQueryId || !state.hasMore) return;
    const a = api();
    if (!a) return;
    const btn = document.getElementById("btn-load-more");
    if (btn) { btn.disabled = true; btn.textContent = "加载中…"; }
    try {
      const res = await a.market_fetch_more(state.activeQueryId, state.fetchedItems.length, 10);
      if (!res || !res.ok) {
        showToast((res && res.error) || "加载更多失败", 3000);
        return;
      }
      const more = Array.isArray(res.items) ? res.items : [];
      state.fetchedItems = state.fetchedItems.concat(more);
      state.hasMore = Boolean(res.has_more);
      const metaEl = document.getElementById("mkt-results-meta");
      if (metaEl) {
        metaEl.innerHTML = `<span class="mkt-meta-main">共找到 <strong class="mono" style="color:var(--gold-bright)">${state.totalResults.toLocaleString()}</strong> 条 · 已展示 <strong class="mono">${state.fetchedItems.length}</strong> 条</span>`;
      }
      renderResults(true);
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "加载更多 (+10 条)"; }
    }
  }

  // ------------------------------------------------------------------
  // Top Controls, Opacity, Pin, Resize, Hotkeys
  // ------------------------------------------------------------------
  async function setBilingual(flag) {
    state.bilingual = Boolean(flag);
    renderTopMeta();
    if (state.meta) {
      fillSelect("f-category", state.meta.categories, true);
      fillSelect("f-rarity", state.meta.rarities, false);
      fillSelect("f-status", state.meta.statuses, false);
      fillSelect("f-sort", state.meta.sort_options, false);
      fillSelect("f-price-currency", state.meta.currencies, false);
      fillSelect("f-indexed", state.meta.indexed_options, false);
    }
    renderStatGroups();
    if (state.fetchedItems.length) renderResults(false);
    const a = api();
    if (a && a.market_set_prefs) {
      try { await a.market_set_prefs({ bilingual: state.bilingual }); } catch (_) {}
    }
  }

  async function toggleRealm() {
    state.realm = state.realm === "cn" ? "global" : "cn";
    const a = api();
    if (a && a.set_realm) {
      try { await a.set_realm(state.realm); } catch (_) {}
    }
    await loadMeta(true);
    const stEl = document.getElementById("f-status");
    if (stEl) stEl.value = state.realm === "cn" ? "securable" : "available";
    showToast(`已切换至 ${state.realm === "cn" ? "腾讯国服" : "国际服"}（${state.league}）`);
  }

  async function cycleOpacity() {
    state.opacityIdx = (state.opacityIdx + 1) % OPACITY_STEPS.length;
    const val = OPACITY_STEPS[state.opacityIdx];
    const a = api();
    if (a && a.market_set_prefs) {
      try { await a.market_set_prefs({ opacity: val }); } catch (_) {}
    }
    showToast(`浮窗不透明度：${Math.round(val * 100)}%`);
  }

  function togglePin() {
    state.pinned = !state.pinned;
    const btn = document.getElementById("btn-mkt-pin");
    if (btn) btn.classList.toggle("is-on", state.pinned);
    showToast(state.pinned ? "已固定市集浮窗" : "已取消固定");
  }

  async function saveCurrentBookmark() {
    const a = api();
    if (!a) return;
    const params = collectParams();
    const r = await a.market_save_bookmark("", params);
    if (r && r.ok) {
      state.meta.bookmarks = r.bookmarks || [];
      renderBookmarks(state.meta.bookmarks);
      showToast("已保存当前搜索条件到收藏夹");
    }
  }

  async function openPortal() {
    const a = api();
    if (!a) return;
    if (state.activePortalUrl) {
      await a.open_external_url(state.activePortalUrl);
      return;
    }
    const base = state.realm === "cn"
      ? `https://poe.game.qq.com/trade2/search/poe2/${encodeURIComponent(state.league || "瓦尔克拉斯征服者")}`
      : `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(state.league || "Conquerors of Wraeclast")}`;
    await a.open_external_url(base);
  }

  async function expandToMain() {
    const a = api();
    if (a && a.market_expand_to_main) {
      await a.market_expand_to_main();
    }
  }

  async function close(refocusGame = true) {
    closeDrawers();
    const a = api();
    if (a && a.market_close) {
      await a.market_close(Boolean(refocusGame));
    }
  }

  function initResizeHandles() {
    let dragging = null;
    document.querySelectorAll(".resize-handle").forEach((h) => {
      h.addEventListener("pointerdown", (ev) => {
        ev.preventDefault();
        const dir = h.getAttribute("data-dir");
        dragging = { dir, startX: ev.screenX, startY: ev.screenY, startW: window.outerWidth, startH: window.outerHeight };
        h.setPointerCapture(ev.pointerId);
      });
      h.addEventListener("pointermove", (ev) => {
        if (!dragging) return;
        const dx = ev.screenX - dragging.startX;
        const dy = ev.screenY - dragging.startY;
        const a = api();
        if (a && a.market_resize_drag) {
          a.market_resize_drag(dragging.dir, dx, dy);
          dragging.startX = ev.screenX;
          dragging.startY = ev.screenY;
        }
      });
      h.addEventListener("pointerup", () => { dragging = null; });
    });
  }

  async function loadMeta(preserveForm = false) {
    const a = api();
    if (!a || !a.market_get_meta) return;
    const m = await a.market_get_meta();
    if (!m || !m.ok) return;
    state.meta = m;
    state.realm = m.realm || "global";
    state.league = m.league || "";
    state.hasCookie = Boolean(m.has_cookie);
    state.bilingual = Boolean(m.bilingual);
    renderTopMeta();
    fillSelect("f-category", m.categories, true);
    fillSelect("f-rarity", m.rarities, false);
    fillSelect("f-status", m.statuses, false);
    fillSelect("f-sort", m.sort_options, false);
    fillSelect("f-price-currency", m.currencies, false);
    fillSelect("f-indexed", m.indexed_options, false);
    if (!preserveForm) {
      const stEl = document.getElementById("f-status");
      if (stEl) stEl.value = state.realm === "cn" ? "securable" : "available";
      const sortEl = document.getElementById("f-sort");
      if (sortEl) sortEl.value = "price_asc";
    }
    renderPresets();
    renderBookmarks(m.bookmarks || []);
    renderHistory(m.history || []);
  }

  // Called by Python when opening via Alt+S or from Ctrl+D popup with prefilled query!
  window.onMarketOverlayShown = function (payload) {
    loadMeta(true).then(() => {
      if (payload && payload.hotkey) {
        const hp = document.getElementById("mkt-hk-pill");
        if (hp) hp.textContent = String(payload.hotkey);
      }
      if (payload && payload.prefill_params) {
        applyParamsToForm(payload.prefill_params);
        if (payload.auto_search) runSearch();
      } else {
        const inp = document.getElementById("f-item-search");
        if (inp) setTimeout(() => inp.focus(), 40);
      }
    });
  };

  window.PoE2MarketUI = {
    toggleRealm,
    setBilingual,
    cycleOpacity,
    togglePin,
    toggleDrawer,
    clearItemSelection,
    addStatGroup,
    saveCurrentBookmark,
    resetAll,
    runSearch,
    loadMore,
    openPortal,
    expandToMain,
    close,
  };

  function boot() {
    bindItemAutocomplete();
    renderStatGroups();
    initResizeHandles();
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        const b = document.getElementById("drawer-bookmarks");
        const h = document.getElementById("drawer-history");
        if ((b && !b.hidden) || (h && !h.hidden)) {
          closeDrawers();
          return;
        }
        close(true);
      } else if (ev.key === "Enter" && (ev.ctrlKey || ev.metaKey)) {
        ev.preventDefault();
        runSearch();
      }
    });
    document.addEventListener("click", (ev) => {
      if (!ev.target.closest(".mkt-pop-wrap")) closeDrawers();
    });
    if (api()) {
      loadMeta(false);
    } else {
      window.addEventListener("pywebviewready", () => loadMeta(false), { once: true });
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
})();
