/* ==================== 多对话管理（登录态云端同步） ==================== */
function saveConversations() {
  // 云端模式由服务端随消息与 CRUD 接口持久化
}

function getActiveConv() {
  return conversations.find(c => c.id === activeConvId);
}

async function loadConversations() {
  if (!CURRENT_USER) {
    conversations = [{ id: "guest_local", title: "新对话", messages: [], local: true }];
    activeConvId = "guest_local";
    renderConvBar();
    renderActiveConvMessages();
    return;
  }
  try {
    const res = await fetch("/api/conversations").then(r => r.json());
    const list = (res.conversations || []).map(c => ({
      id: c.id,
      title: c.title,
      mode: c.mode,
      model_slug: c.model_slug,
      messages: null,
    }));
    if (list.length) {
      conversations = list;
      activeConvId = list[0].id;
      renderConvBar();
      await fetchAndRenderConversation(activeConvId);
      return;
    }
  } catch (_) {}
  await createNewConversation();
}

async function fetchAndRenderConversation(convId) {
  const conv = conversations.find(c => c.id === convId);
  if (!conv) return;
  if (conv.local) {
    renderActiveConvMessages();
    return;
  }
  try {
    const data = await fetch("/api/conversations/" + encodeURIComponent(convId)).then(r => r.json());
    conv.messages = (data.messages || []).map(m => ({
      role: m.role,
      content: m.content,
      toolTrace: m.tool_trace || [],
      toolSkills: m.tool_skills || [],
      routeInfo: m.route_info || null,
      expertTrace: m.expert_trace || [],
      passivePath: m.passive_path || null,
      elapsedSec: m.elapsed_sec || null,
      billing: m.role === "assistant" ? {
        cost_cny: m.cost_cny,
        prompt_tokens: m.prompt_tokens,
        cached_tokens: m.cached_tokens,
        completion_tokens: m.completion_tokens,
        model_slug: m.model_slug,
      } : null,
    }));
  } catch (_) {
    conv.messages = conv.messages || [];
  }
  renderActiveConvMessages();
}

async function createNewConversation() {
  if (isBusy) stopChat();
  if (!CURRENT_USER) {
    openAuthModal("login");
    return;
  }
  try {
    const resp = await fetch("/api/conversations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: "新对话",
        mode: document.getElementById("agent-mode").value,
        model_slug: ACTIVE_MODEL_SLUG,
      }),
    });
    const created = await resp.json();
    if (!resp.ok) return;
    conversations.unshift({ id: created.id, title: created.title, messages: [] });
    activeConvId = created.id;
    renderConvBar();
    renderActiveConvMessages();
    elInput.focus();
  } catch (_) {}
}

async function switchConversation(id) {
  if (id === activeConvId) return;
  if (isBusy) stopChat();
  activeConvId = id;
  renderConvBar();
  await fetchAndRenderConversation(id);
}

async function deleteConversation(id, evt) {
  if (evt) evt.stopPropagation();
  if (isBusy && id === activeConvId) stopChat();
  const target = conversations.find(c => c.id === id);
  if (CURRENT_USER && target && !target.local) {
    await fetch("/api/conversations/" + encodeURIComponent(id), { method: "DELETE" }).catch(() => {});
  }
  conversations = conversations.filter(c => c.id !== id);
  if (!conversations.length) {
    await createNewConversation();
    return;
  }
  if (activeConvId === id) {
    activeConvId = conversations[0].id;
    await fetchAndRenderConversation(activeConvId);
  }
  renderConvBar();
}

async function clearCurrentChat() {
  if (isBusy) stopChat();
  await createNewConversation();
}

async function renameConversation(id, evt) {
  if (evt) evt.stopPropagation();
  const conv = conversations.find(c => c.id === id);
  if (!conv || conv.local) return;
  const next = window.prompt("给这个对话起个名字：", conv.title || "新对话");
  if (next === null) return;
  const trimmed = next.trim();
  if (!trimmed) return;
  conv.title = trimmed;
  renderConvBar();
  if (CURRENT_USER) {
    await fetch("/api/conversations/" + encodeURIComponent(id), {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title: trimmed }),
    }).catch(() => {});
  }
}

function renderConvBar() {
  const list = document.getElementById("conv-list");
  const hdrTitle = document.getElementById("active-conv-title");
  const active = getActiveConv();
  if (hdrTitle) hdrTitle.textContent = active ? active.title : "新对话";
  if (!list) return;
  list.innerHTML = conversations.map(c => `
    <div class="conv-item ${c.id === activeConvId ? "active" : ""}" onclick="switchConversation('${escAttr(c.id)}')" ondblclick="renameConversation('${escAttr(c.id)}', event)" title="${escAttr(c.title)}（双击可重命名）">
      <span class="conv-item-title">${escHtml(c.title)}</span>
      <span class="conv-item-actions">
        <button class="conv-icon-btn" title="重命名" onclick="renameConversation('${escAttr(c.id)}', event)">
          <svg class="ic ic-sm" viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 1 1 3 3L7 19l-4 1 1-4Z"/></svg>
        </button>
        <button class="conv-icon-btn del" title="删除此对话" onclick="deleteConversation('${escAttr(c.id)}', event)">
          <svg class="ic ic-sm" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
        </button>
      </span>
    </div>
  `).join("");
}

function renderActiveConvMessages() {
  const conv = getActiveConv();
  elScroll.innerHTML = "";
  chatHistory = [];
  if (!conv || !conv.messages.length) {
    elScroll.innerHTML = WELCOME_HTML;
    return;
  }
  for (const m of conv.messages) {
    if (m.role === "user" || m.role === "assistant") {
      chatHistory.push({ role: m.role, content: m.content });
    }
    appendMessage(m.role, m.content, m.toolTrace, m.toolSkills, m.routeInfo, m.expertTrace, m.passivePath, false, m.elapsedSec, m.billing);
  }
  elScroll.scrollTop = elScroll.scrollHeight;
}

function refreshCustomTagOptions(allTags) {
  const sel = document.getElementById("u-tag");
  const cur = sel.value;
  sel.innerHTML = '<option value="">全部</option>';
  const dl = document.getElementById("custom-tag-list");
  dl.innerHTML = "";
  allTags.forEach(t => {
    const o = document.createElement("option"); o.value = t; o.textContent = t; sel.appendChild(o);
    const d = document.createElement("option"); d.value = t; dl.appendChild(d);
  });
  if (allTags.includes(cur)) sel.value = cur;
}

function showTooltip(html, evt) {
  elTooltip.innerHTML = html;
  elTooltip.style.display = "block";
  moveTooltip(evt);
}
function moveTooltip(evt) {
  if (elTooltip.style.display === "none") return;
  const pad = 14;
  const w = elTooltip.offsetWidth || 340;
  const h = elTooltip.offsetHeight || 180;
  let x = evt.clientX + pad;
  let y = evt.clientY + pad;
  if (x + w > window.innerWidth - 8) x = Math.max(8, evt.clientX - w - pad);
  if (y + h > window.innerHeight - 8) y = Math.max(8, window.innerHeight - h - 8);
  elTooltip.style.left = x + "px";
  elTooltip.style.top = y + "px";
}
function hideTooltip() { elTooltip.style.display = "none"; }

document.addEventListener("mousemove", e => {
  // 技能改为点击进入详情页，仅机制关键词保留轻量悬浮解释
  const kwEl = e.target.closest("[data-kw]");
  if (kwEl) {
    const kw = HOVER_KEYWORDS[kwEl.dataset.kw];
    if (kw) {
      showTooltip(`<div class="tt-kw-hdr">${escHtml(kw.name)}</div><div class="tt-kw-body">${escHtml(kw.description)}</div>`, e);
      return;
    }
  }
  hideTooltip();
});

/* ==================== 左侧：暗金列表 & 游戏内风格详情 ==================== */
function highlightModLine(text, keywordsUsed, grantedSkills) {
  let out = escHtml(text);
  // 1. 高亮自带技能名（点击直接进入技能详情页）
  (grantedSkills || []).forEach(sk => {
    if (!sk.name || !sk.slug) return;
    const escName = escHtml(sk.name);
    out = out.split(escName).join(
      `${sk.icon_web_path ? `<img class="poe-skill-icon" src="${escAttr(sk.icon_web_path)}" /> ` : ""}<span class="skill-hover" onclick="openSkillDetail('${escAttr(sk.slug)}')" title="点击进入「${escAttr(sk.name)}」完整详情页">${escName}</span>`
    );
  });
  // 2. 高亮机制关键词（单次正则替换，避免短词二次替换进 data-kw 属性破坏 HTML）
  const kws = (keywordsUsed || [])
    .filter(k => k && HOVER_KEYWORDS[k])
    .sort((a, b) => b.length - a.length);
  if (kws.length) {
    const kwRe = new RegExp(kws.map(k => escHtml(k).replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|"), "g");
    const parts = out.split(/(<[^>]+>)/g);
    for (let i = 0; i < parts.length; i += 2) {
      parts[i] = parts[i].replace(kwRe, m => `<span class="kw-hover" data-kw="${escAttr(m)}">${m}</span>`);
    }
    out = parts.join("");
  }
  return out;
}

function showUniqueList() {
  document.getElementById("uniques-detail-mode").style.display = "none";
  document.getElementById("uniques-list-mode").style.display = "flex";
}

async function openUniqueDetail(slug) {
  openAtlasDrawer();
  switchLeftTab("uniques");
  switchMobilePane("left");
  const u = await fetch("/api/unique/" + encodeURIComponent(slug)).then(r => r.json());
  if (u.error) return;
  CURRENT_DETAIL_ITEM = u;
  document.getElementById("uniques-list-mode").style.display = "none";
  document.getElementById("uniques-detail-mode").style.display = "flex";

  const props = (u.detailed_properties && u.detailed_properties.length) ? u.detailed_properties : (u.properties || []);
  const container = document.getElementById("unique-detail-container");
  container.innerHTML = `
    <div class="poe-card">
      <div class="poe-header">
        <div class="poe-name">${escHtml(u.name)}</div>
        ${u.base_type ? `<div class="poe-base">${escHtml(u.base_type)}</div>` : ""}
      </div>
      <div class="poe-body">
        ${u.image_web_path ? `<img class="poe-art" src="${escAttr(u.image_web_path)}" alt="${escAttr(u.name)}" />` : ""}
        ${props.length ? props.map(p => `<div class="poe-prop">${escHtml(p)}</div>`).join("") : `<div class="poe-prop">${escHtml(u.item_class)}</div>`}
        ${u.requirements ? `<div class="poe-sep"></div><div class="poe-req">${escHtml(u.requirements)}</div>` : ""}
        ${(u.implicit_mods || []).length ? `<div class="poe-sep"></div>` + u.implicit_mods.map(m => `<div class="poe-imp">${highlightModLine(m, u.keywords_used, u.granted_skills)}</div>`).join("") : ""}
        ${(u.explicit_mods || []).length ? `<div class="poe-sep"></div>` + u.explicit_mods.map(m => `<div class="poe-mod">${highlightModLine(m, u.keywords_used, u.granted_skills)}</div>`).join("") : ""}
        ${u.corrupted ? `<div class="poe-corrupted">已腐化</div>` : ""}
        ${(u.cultivated_mods || []).length ? `<div class="poe-cult-box"><div class="poe-cult-title">培养变异词缀池</div>${u.cultivated_mods.map(m => `<div class="poe-cult-mod">${highlightModLine(m, u.keywords_used, u.granted_skills)}</div>`).join("")}</div>` : ""}
        ${u.flavour_text ? `<div class="poe-sep"></div><div class="poe-flavour">${escHtml(u.flavour_text).replace(/\n/g, "<br/>")}</div>` : ""}
      </div>
    </div>

    <div class="detail-tags-card">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <strong style="font-size:12px;color:var(--gold)">手动自定义标签（同步给智能检索）</strong>
        <a href="${escAttr(u.url)}" target="_blank" style="font-size:12px;color:#70c8ff;text-decoration:none">编年史原页 ↗</a>
      </div>
      <div class="unique-tags-row" id="detail-tags-row">${renderDetailTagRow(u.slug, u.custom_tags || [])}</div>
    </div>
  `;
  document.getElementById("uniques-detail-mode").scrollTop = 0;
}

function renderDetailTagRow(slug, tags) {
  const s = escAttr(slug);
  const pills = tags.map(t =>
    `<span class="utag">${escHtml(t)}<button onclick="removeDetailTag('${s}', ${escAttr(JSON.stringify(t))})">×</button></span>`
  ).join("");
  return pills +
    `<input class="utag-input" list="custom-tag-list" placeholder="+ 输入标签回车" onkeydown="if(event.key==='Enter'){addDetailTag('${s}', this)}" />` +
    `<button class="btn" style="padding:3px 9px;border-radius:99px" onclick="addDetailTag('${s}', this.previousElementSibling)">+ 添加</button>`;
}

async function saveDetailTags(slug, newTags) {
  if (!CURRENT_USER) { openAuthModal("login"); return; }
  const resp = await fetch("/api/unique_tags", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug, tags: newTags }),
  });
  const res = await resp.json();
  if (!resp.ok || res.error) return;
  if (CURRENT_DETAIL_ITEM && CURRENT_DETAIL_ITEM.slug === slug) {
    CURRENT_DETAIL_ITEM.custom_tags = res.tags;
  }
  const row = document.getElementById("detail-tags-row");
  if (row) row.innerHTML = renderDetailTagRow(slug, res.tags);
  refreshCustomTagOptions(res.all_tags || []);
}
function addDetailTag(slug, inputEl) {
  const raw = (inputEl.value || "").trim();
  if (!raw) return;
  const cur = (CURRENT_DETAIL_ITEM && CURRENT_DETAIL_ITEM.custom_tags) || [];
  const merged = [...cur];
  raw.split(/[\s,，、]+/).map(s => s.trim()).filter(Boolean).forEach(t => { if (!merged.includes(t)) merged.push(t); });
  inputEl.value = "";
  saveDetailTags(slug, merged);
}
function removeDetailTag(slug, tag) {
  const cur = (CURRENT_DETAIL_ITEM && CURRENT_DETAIL_ITEM.custom_tags) || [];
  saveDetailTags(slug, cur.filter(t => t !== tag));
}

async function runUniqueSearch() {
  showUniqueList();
  const payload = {
    keywords: document.getElementById("u-kw").value,
    tab: document.getElementById("u-tab").value,
    item_class: document.getElementById("u-cls").value,
    custom_tag: document.getElementById("u-tag").value,
    only_cultivated: document.getElementById("u-cult").checked,
  };
  const data = await fetch("/api/search_uniques", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then(r => r.json());

  document.getElementById("u-meta").textContent =
    `共 ${data.matched_count} 件暗金` + (data.truncated ? "（显示前 60 件，点击卡片看详情）" : "（点击卡片看游戏内详情与悬停技能）");

  document.getElementById("u-grid").innerHTML = data.items.map(u => `
    <div class="u-list-card" onclick="openUniqueDetail('${escAttr(u.slug)}')">
      ${u.image_web_path ? `<img class="u-list-img" src="${escAttr(u.image_web_path)}" loading="lazy" />` : ""}
      <div style="min-width:0;flex:1">
        <div class="u-list-name">${escHtml(u.name)}</div>
        <div class="u-list-sub">${escHtml(u.base_type || u.item_class)} · ${escHtml(u.item_class)}</div>
        <div class="u-list-preview">${(u.explicit_mods || []).slice(0, 3).map(m => escHtml(m)).join("<br/>")}</div>
        ${(u.custom_tags || []).length ? `<div style="margin-top:4px">${u.custom_tags.map(t => `<span class="tag-pill" style="color:var(--gold);border-color:var(--gold)">${escHtml(t)}</span>`).join("")}</div>` : ""}
      </div>
    </div>`).join("");
}
document.getElementById("u-kw").addEventListener("keydown", e => { if (e.key === "Enter") runUniqueSearch(); });

/* ==================== 左侧：词缀查库 & 技能库 & 知识逻辑 ==================== */
function _tierBadgeHtml(tier, tierTotal) {
  const n = Number(tier || 0);
  if (!n || n <= 0) return '<span style="color:var(--dim)">—</span>';
  const cls = n === 1 ? "tier-t1" : (n === 2 ? "tier-t2" : "tier-low");
  const title = tierTotal ? `第 ${n} 阶（共 ${tierTotal} 阶，1 阶最强）` : `第 ${n} 阶`;
  return `<span class="tier-badge ${cls}" title="${escAttr(title)}">${n}阶${tierTotal ? "/" + tierTotal : ""}</span>`;
}

function _normModTemplate(text) {
  return String(text || "")
    .replace(/\(\s*\d+(?:\.\d+)?\s*[—\-–~]\s*\d+(?:\.\d+)?\s*\)/g, "#")
    .replace(/\d+(?:\.\d+)?\s*[—\-–~]\s*\d+(?:\.\d+)?/g, "#")
    .replace(/\d+(?:\.\d+)?/g, "#")
    .replace(/\s+/g, " ")
    .trim();
}

function _affixChipHtml(af) {
  const s = String(af || "");
  const cls = s === "前缀" ? "pre" : (s === "后缀" ? "suf" : "other");
  return `<span class="affix-chip ${cls}">${escHtml(s)}</span>`;
}

function toggleModGroup(idx) {
  const hdr = document.querySelector(`tr.mod-grp-row[data-grp="${idx}"]`);
  const rows = document.querySelectorAll(`tr.mod-tier-row[data-grp="${idx}"]`);
  if (!hdr) return;
  const open = !hdr.classList.contains("open");
  hdr.classList.toggle("open", open);
  rows.forEach(r => r.classList.toggle("open", open));
}

function toggleAllModGroups(open) {
  document.querySelectorAll("tr.mod-grp-row").forEach(h => h.classList.toggle("open", !!open));
  document.querySelectorAll("tr.mod-tier-row").forEach(r => r.classList.toggle("open", !!open));
}

async function runModSearch() {
  const payload = {
    keywords: document.getElementById("s-kw").value,
    category: document.getElementById("s-cat").value,
    source: document.getElementById("s-src").value,
    affix_type: document.getElementById("s-type").value,
    min_number: document.getElementById("s-min").value,
  };
  const data = await fetch("/api/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  }).then(r => r.json());

  // 按「来源 + 前后缀 + 标准化词条模板」合并相同词缀，点击行即可展开所有 T 级明细
  const groupsMap = new Map();
  (data.items || []).forEach(it => {
    const tmpl = _normModTemplate(it.text);
    const key = `${it.source || ""}|${it.affix_type || ""}|${tmpl}`;
    if (!groupsMap.has(key)) groupsMap.set(key, { key, source: it.source, affix_type: it.affix_type, tmpl, rows: [] });
    groupsMap.get(key).rows.push(it);
  });

  const groups = [...groupsMap.values()];
  groups.forEach(g => {
    g.rows.sort((a, b) => {
      const ta = Number(a.tier || 999), tb = Number(b.tier || 999);
      if (ta !== tb) return ta - tb;
      return Number(b.level || 0) - Number(a.level || 0);
    });
  });

  document.getElementById("s-meta").textContent =
    `命中 ${data.matched_raw_rows} 条，已合并为 ${groups.length} 组同类词缀（共 ${data.grouped_count} 阶 · 点击任意多阶词缀展开明细）`;

  if (!groups.length) {
    document.getElementById("s-tbody").innerHTML = '<tr><td colspan="8" style="text-align:center;color:var(--dim);padding:20px">未找到匹配词缀</td></tr>';
    return;
  }

  let html = "";
  groups.forEach((g, idx) => {
    const rows = g.rows;
    const best = rows[0];
    if (rows.length === 1) {
      html += `
        <tr>
          <td>${escHtml(best.source)}</td>
          <td>${_affixChipHtml(best.affix_type)}</td>
          <td>${_tierBadgeHtml(best.tier, best.tier_total)}</td>
          <td>${escHtml(best.name)}</td>
          <td class="mono-num">${escHtml(best.level)}</td>
          <td>${escHtml(best.text)}</td>
          <td class="mono-num">${escHtml(best.weight)}</td>
          <td>${(best.categories || []).map(c => `<span class="tag-pill">${escHtml(fmtCatCn(c))}</span>`).join("")}</td>
        </tr>`;
      return;
    }

    const lvls = rows.map(r => Number(r.level || 0)).filter(n => n > 0);
    const minLvl = lvls.length ? Math.min(...lvls) : 1;
    const maxLvl = lvls.length ? Math.max(...lvls) : 1;
    const totW = rows.reduce((s, r) => s + Number(r.weight || 0), 0);
    const catSet = new Set();
    rows.forEach(r => (r.categories || []).forEach(c => catSet.add(c)));
    const cats = [...catSet];
    const catsHtml = cats.slice(0, 4).map(c => `<span class="tag-pill">${escHtml(fmtCatCn(c))}</span>`).join("")
      + (cats.length > 4 ? `<span class="tag-pill" title="${escAttr(cats.map(fmtCatCn).join("、"))}">+${cats.length - 4}</span>` : "");

    html += `
      <tr class="mod-grp-row" data-grp="${idx}" onclick="toggleModGroup(${idx})">
        <td><span class="mod-grp-chev">▸</span>${escHtml(g.source)}</td>
        <td>${_affixChipHtml(g.affix_type)}</td>
        <td><span class="mod-cnt-pill">共 ${rows.length} 阶</span></td>
        <td style="color:var(--muted);font-size:12px">最高 ${escHtml(best.name || "1阶")}</td>
        <td class="mono-num">${minLvl === maxLvl ? minLvl : `${minLvl}–${maxLvl}`}</td>
        <td>
          <div style="font-weight:600;color:var(--text)">${escHtml(best.text)}</div>
          <div style="font-size:11.5px;color:var(--dim)">模板：${escHtml(g.tmpl)} · 点击展开 1阶–${rows.length}阶</div>
        </td>
        <td class="mono-num" title="全阶总权重">${totW}</td>
        <td>${catsHtml}</td>
      </tr>`;

    rows.forEach(r => {
      const share = totW > 0 ? ` (${((Number(r.weight || 0) / totW) * 100).toFixed(0)}%)` : "";
      html += `
        <tr class="mod-tier-row" data-grp="${idx}">
          <td style="color:var(--dim);font-size:12px">${escHtml(r.source)}</td>
          <td>${_affixChipHtml(r.affix_type)}</td>
          <td>${_tierBadgeHtml(r.tier, r.tier_total)}</td>
          <td>${escHtml(r.name)}</td>
          <td class="mono-num">${escHtml(r.level)}</td>
          <td style="color:var(--mod-blue)">${escHtml(r.text)}</td>
          <td class="mono-num" style="font-size:12px">${escHtml(r.weight)}<span style="color:var(--dim)">${share}</span></td>
          <td>${(r.categories || []).map(c => `<span class="tag-pill">${escHtml(fmtCatCn(c))}</span>`).join("")}</td>
        </tr>`;
    });
  });
  document.getElementById("s-tbody").innerHTML = html;
}
document.getElementById("s-kw").addEventListener("keydown", e => { if (e.key === "Enter") runModSearch(); });

