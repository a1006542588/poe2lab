/* ==================== 右侧：AI 对话 + 自动识别暗金链接 & 左侧联动 ==================== */
function findMentionedUniques(rawText) {
  // 优先识别「重点推荐」的暗金（出现在标题、加粗、图片语法中），其次才是正文顺带提及的暗金
  const featured = [];
  const normal = [];
  const seen = new Set();

  const isFeatured = (text, name) => {
    const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
    // 命中图片 ![名称]、加粗 **...名称...** 或 Markdown 标题行 # ...名称
    const re = new RegExp(`(!\\[${escaped}\\]|\\*\\*[^\\n*]{0,20}${escaped}[^\\n*]{0,20}\\*\\*|^#{1,4}\\s+[^\\n]*${escaped})`, "m");
    return re.test(text);
  };

  const hits = [];
  for (const item of UNIQUE_INDEX) {
    const idx = rawText.indexOf(item.name);
    if (idx !== -1) {
      hits.push({
        idx,
        name: item.name,
        slug: item.slug,
        item_class: item.item_class || "",
        featured: isFeatured(rawText, item.name),
      });
    }
  }
  // 重点推荐优先，同级别按首次出现位置排序
  hits.sort((a, b) => (b.featured - a.featured) || (a.idx - b.idx) || (b.name.length - a.name.length));
  const nameCounts = {};
  hits.forEach(h => { nameCounts[h.name] = (nameCounts[h.name] || 0) + 1; });
  for (const h of hits) {
    if (!seen.has(h.slug)) {
      seen.add(h.slug);
      const label = nameCounts[h.name] > 1 && h.item_class ? `${h.name}(${h.item_class})` : h.name;
      (h.featured ? featured : normal).push({ name: h.name, label, slug: h.slug });
    }
  }
  return [...featured, ...normal];
}

function findMentionedSkills(rawText, toolSkills) {
  const fromToolSlugs = new Set((toolSkills || []).map(x => x.slug));
  const pool = [...(toolSkills || [])];
  SKILL_INDEX.forEach(s => {
    if (!fromToolSlugs.has(s.slug) && !SKILL_STOPWORDS.has(s.name)) {
      pool.push(s);
    }
  });

  const hits = [];
  const seen = new Set();
  for (const item of pool) {
    if (seen.has(item.slug)) continue;
    const idx = rawText.indexOf(item.name);
    if (idx !== -1) {
      seen.add(item.slug);
      hits.push({
        idx,
        name: item.name,
        slug: item.slug,
        category: item.category || "",
        fromTool: fromToolSlugs.has(item.slug),
      });
    }
  }
  // 本轮工具返回的技能优先，其次按在回复中首次出现顺序
  hits.sort((a, b) => (b.fromTool - a.fromTool) || (a.idx - b.idx) || (b.name.length - a.name.length));
  // 同名去重（如重名技能只留第一条）
  const out = [];
  const seenName = new Set();
  for (const h of hits) {
    if (!seenName.has(h.name)) {
      seenName.add(h.name);
      out.push(h);
    }
  }
  return out;
}

function findMentionedBases(rawText, excludeNames) {
  const ex = new Set(excludeNames || []);
  const hits = [];
  const seen = new Set();
  for (const item of BASE_INDEX) {
    if (seen.has(item.name) || ex.has(item.name)) continue;
    const idx = rawText.indexOf(item.name);
    if (idx !== -1) {
      seen.add(item.name);
      hits.push({ idx, name: item.name, slug: item.slug, category: item.category || "" });
    }
  }
  hits.sort((a, b) => (a.idx - b.idx) || (b.name.length - a.name.length));
  return hits;
}

function openBaseItem(name, category) {
  openAtlasDrawer();
  switchLeftTab("bases");
  const kwEl = document.getElementById("b-kw");
  const grpEl = document.getElementById("b-group");
  const catEl = document.getElementById("b-cat");
  const impEl = document.getElementById("b-imp");
  if (kwEl) kwEl.value = name || "";
  if (grpEl) grpEl.value = "";
  if (catEl) catEl.value = category || "";
  if (impEl) impEl.checked = false;
  runBaseSearch();
  if (window.innerWidth <= 960) switchMobilePane("atlas");
}

function linkifyEntitiesInHtml(htmlStr, mentionedUniques, mentionedSkills, mentionedBases) {
  const all = [
    ...(mentionedUniques || []).map(u => ({ type: "unique", name: u.name, slug: u.slug })),
    ...(mentionedSkills || []).map(s => ({ type: "skill", name: s.name, slug: s.slug })),
    ...(mentionedBases || []).map(b => ({ type: "base", name: b.name, slug: b.slug, category: b.category || "" })),
  ];
  if (!all.length) return htmlStr;
  // 按名称长度降序，且同一位置避免重复套标签
  all.sort((a, b) => b.name.length - a.name.length);
  const parts = htmlStr.split(/(<[^>]+>)/g);
  for (let i = 0; i < parts.length; i += 2) {
    let seg = parts[i];
    for (const ent of all) {
      const en = escHtml(ent.name);
      if (!seg.includes(en)) continue;
      let replacement = "";
      if (ent.type === "unique") {
        replacement = `<a class="unique-ref" href="javascript:void(0)" onclick="openUniqueDetail('${escAttr(ent.slug)}')" title="点击在右侧查看暗金「${escAttr(ent.name)}」">${en}</a>`;
      } else if (ent.type === "skill") {
        replacement = `<a class="skill-ref" href="javascript:void(0)" onclick="openSkillDetail('${escAttr(ent.slug)}')" title="点击在右侧查看技能「${escAttr(ent.name)}」详情与等级表">${en}</a>`;
      } else {
        replacement = `<a class="base-ref" href="javascript:void(0)" onclick="openBaseItem('${escAttr(ent.name)}','${escAttr(ent.category)}')" title="点击在右侧底材库查看「${escAttr(ent.name)}」">${en}</a>`;
      }
      // 用占位符防止后续短词替换进已生成的标签里
      const subParts = seg.split(/(<[^>]+>)/g);
      for (let j = 0; j < subParts.length; j += 2) {
        if (subParts[j].includes(en)) subParts[j] = subParts[j].split(en).join(replacement);
      }
      seg = subParts.join("");
    }
    parts[i] = seg;
  }
  return parts.join("");
}

function renderMarkdown(md, mentionedUniques, mentionedSkills, mentionedBases) {
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  let html = "", inList = false, inTable = false;

  const fmtInline = s => escHtml(s)
    .replace(/!\[([^\]]*)\]\((\/unique-images\/[^)]+)\)/g, '<img src="$2" alt="$1" loading="lazy" />')
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^\w*])\*([^*\n]+)\*(?!\*)/g, "$1<em>$2</em>");

  const closeList = () => { if (inList) { html += "</ul>"; inList = false; } };
  const closeTable = () => { if (inTable) { html += "</tbody></table>"; inTable = false; } };

  for (const line of lines) {
    if (/^\s*\|.*\|\s*$/.test(line)) {
      closeList();
      const cells = line.trim().slice(1, -1).split("|").map(c => c.trim());
      if (cells.every(c => /^:?-{2,}:?$/.test(c))) continue;
      if (!inTable) {
        inTable = true;
        html += "<table><thead><tr>" + cells.map(c => `<th>${fmtInline(c)}</th>`).join("") + "</tr></thead><tbody>";
      } else {
        html += "<tr>" + cells.map(c => `<td>${fmtInline(c)}</td>`).join("") + "</tr>";
      }
      continue;
    } else {
      closeTable();
    }
    if (/^###\s+/.test(line)) { closeList(); html += `<h3>${fmtInline(line.replace(/^###\s+/, ""))}</h3>`; }
    else if (/^##\s+/.test(line)) { closeList(); html += `<h2>${fmtInline(line.replace(/^##\s+/, ""))}</h2>`; }
    else if (/^#\s+/.test(line)) { closeList(); html += `<h1>${fmtInline(line.replace(/^#\s+/, ""))}</h1>`; }
    else if (/^\s*[-*_]{3,}\s*$/.test(line)) { closeList(); html += '<hr style="border:none;border-top:1px solid var(--border);margin:12px 0" />'; }
    else if (/^\s*>\s?/.test(line)) { closeList(); html += `<blockquote style="margin:6px 0;padding:6px 12px;border-left:3px solid var(--gold-border);background:var(--panel);color:var(--muted);border-radius:0 6px 6px 0">${fmtInline(line.replace(/^\s*>\s?/, ""))}</blockquote>`; }
    else if (/^\s*[-*]\s+/.test(line)) {
      if (!inList) { html += "<ul>"; inList = true; }
      html += `<li>${fmtInline(line.replace(/^\s*[-*]\s+/, ""))}</li>`;
    } else if (line.trim() === "") {
      closeList();
    } else {
      closeList();
      html += `<p>${fmtInline(line)}</p>`;
    }
  }
  closeList(); closeTable();
  return linkifyEntitiesInHtml(html, mentionedUniques || [], mentionedSkills || [], mentionedBases || []);
}

function appendMessage(role, content, toolTrace, toolSkills, routeInfo, expertTrace, passivePath, autoJump = true, elapsedSec = null, billing = null) {
  const welcome = document.getElementById("welcome");
  if (welcome) welcome.remove();

  const wrap = document.createElement("div");
  wrap.className = "msg " + role;

  let mentioned = [];
  let mentionedSkills = [];
  let mentionedBases = [];
  if (role === "assistant" && content) {
    mentioned = findMentionedUniques(content);
    mentionedSkills = findMentionedSkills(content, toolSkills);
    mentionedBases = findMentionedBases(content, [...mentioned.map(x => x.name), ...mentionedSkills.map(x => x.name)]);
  }

  const timeTag = elapsedSec != null ? ` · 耗时 ${elapsedSec}s` : "";

  // 多专家协作轨迹（如有）
  if (expertTrace && expertTrace.length) {
    const details = document.createElement("details");
    details.className = "tools-box";
    const rMode = (routeInfo && routeInfo.mode === "multi_expert")
      ? `多专家并发协作：${(routeInfo.experts || []).join(" + ")} → 主控汇总`
      : `智能路由 → ${(routeInfo && routeInfo.experts ? routeInfo.experts[0] : expertTrace[0].label)}`;
    const totalCalls = (toolTrace || []).length;
    details.innerHTML =
      `<summary>${escHtml(rMode)}（${totalCalls} 次查库${timeTag}，点击展开）</summary>` +
      (routeInfo && routeInfo.reason ? `<div style="margin-top:4px;color:var(--muted)">路由依据：${escHtml(routeInfo.reason)}</div>` : "") +
      expertTrace.map(ex => `
        <details class="expert-card">
          <summary>${escHtml(ex.label)}（${ex.tool_count} 次查库）</summary>
          ${ex.task ? `<div style="font-size:11px;color:var(--muted);margin-top:4px">子任务：${escHtml(ex.task)}</div>` : ""}
          ${(ex.tools || []).map(t => `<div class="tool-item">▸ ${escHtml(t.name)}(${escHtml(JSON.stringify(t.args))}) → ${escHtml(JSON.stringify(t.summary))}</div>`).join("")}
          ${expertTrace.length > 1 && ex.summary ? `<div class="expert-report">${escHtml(ex.summary)}</div>` : ""}
        </details>
      `).join("");
    wrap.appendChild(details);
  } else if (toolTrace && toolTrace.length) {
    const details = document.createElement("details");
    details.className = "tools-box";
    details.innerHTML = `<summary>已调用 ${toolTrace.length} 次本地数据库工具${timeTag}（点击展开）</summary>` +
      toolTrace.map(t => `<div class="tool-item">▸ ${escHtml(t.name)}(${escHtml(JSON.stringify(t.args))})\n  摘要：${escHtml(JSON.stringify(t.summary))}</div>`).join("");
    wrap.appendChild(details);
  }

  const routedSkillOnly = expertTrace && expertTrace.length === 1 && expertTrace[0].expert === "skill";
  const usedSkillTool = routedSkillOnly || (toolTrace || []).some(t => /rank_skills_by_level|search_skills|get_skill_detail/.test(t.name));
  const jumpToSkillFirst = mentionedSkills.length > 0 && (mentioned.length === 0 || routedSkillOnly || (usedSkillTool && !(expertTrace && expertTrace.length === 1 && expertTrace[0].expert === "gear")));

  if (mentioned.length) {
    const bar = document.createElement("div");
    bar.className = "linked-bar";
    bar.innerHTML = `<span class="linked-bar-label">联动暗金：</span>` +
      mentioned.map((u, idx) =>
        `<button class="linked-chip ${(!jumpToSkillFirst && idx === 0) ? "active" : ""}" onclick="selectLinkedChip(this, 'unique', '${escAttr(u.slug)}')">${escHtml(u.label || u.name)}</button>`
      ).join("");
    wrap.appendChild(bar);
  }

  if (mentionedSkills.length) {
    const sbar = document.createElement("div");
    sbar.className = "linked-bar linked-bar-skill";
    sbar.innerHTML = `<span class="linked-bar-label">联动技能：</span>` +
      mentionedSkills.slice(0, 15).map((s, idx) =>
        `<button class="linked-chip linked-chip-skill ${(jumpToSkillFirst && idx === 0) ? "active" : ""}" onclick="selectLinkedChip(this, 'skill', '${escAttr(s.slug)}')">${escHtml(s.name)}</button>`
      ).join("");
    wrap.appendChild(sbar);
  }

  if (mentionedBases.length) {
    const bbar = document.createElement("div");
    bbar.className = "linked-bar linked-bar-base";
    bbar.innerHTML = `<span class="linked-bar-label">联动底材：</span>` +
      mentionedBases.slice(0, 15).map((b, idx) =>
        `<button class="linked-chip linked-chip-base ${(!mentioned.length && !mentionedSkills.length && idx === 0) ? "active" : ""}" onclick="selectLinkedChip(this, 'base', '${escAttr(b.name)}', '${escAttr(b.category)}')">${escHtml(b.name)}</button>`
      ).join("");
    wrap.appendChild(bbar);
  }

  const bubble = document.createElement("div");
  bubble.className = "bubble" + (role === "assistant" ? " md" : "");

  // 硬核数据依据标签（让玩家一眼看出调用了哪些真实 1.0 游戏数据库，而非套壳泛答）
  if (role === "assistant" && content) {
    const badges = _inferVerificationBadges(toolTrace, expertTrace, routeInfo);
    if (badges.length) {
      const vb = document.createElement("div");
      vb.className = "verify-badges";
      vb.innerHTML = badges.map(b => `<span class="verify-badge ${b.gold ? "gold" : ""}">${escHtml(b.label)}</span>`).join("");
      wrap.appendChild(vb);
    }
  }

  bubble.innerHTML = role === "assistant" ? renderMarkdown(content, mentioned, mentionedSkills, mentionedBases) : escHtml(content).replace(/\n/g, "<br/>");
  wrap.appendChild(bubble);

  if (role === "assistant" && (content || billing)) {
    const metaBar = document.createElement("div");
    metaBar.className = "billing-meta";
    const parts = [];
    if (billing && (billing.model_display_name || billing.model_slug)) parts.push(`模型 ${billing.model_display_name || "MidCode"}`);
    if (elapsedSec != null) parts.push(`${elapsedSec} 秒`);
    const freeBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
    if (freeBeta) {
      const q = (billing && billing.quota) || null;
      if (q && q.daily_limit != null) {
        parts.push(q.is_guest ? `游客试问 · 今日剩 ${q.remaining_today}/${q.daily_limit} 次` : `公测免费 · 今日剩 ${q.remaining_today}/${q.daily_limit} 次`);
      } else {
        parts.push("1.0 公测免费");
      }
    } else {
      if (billing && (billing.prompt_tokens || billing.completion_tokens)) {
        parts.push(`令牌 ${billing.prompt_tokens || 0}+${billing.completion_tokens || 0}`);
      }
      if (billing && billing.cost_cny != null) {
        parts.push(`本次消费 ${formatCny(billing.cost_cny, 4)}`);
      }
    }
    const textSpan = document.createElement("span");
    textSpan.textContent = parts.join(" · ");
    metaBar.appendChild(textSpan);

    const lastUserMsg = [...chatHistory].reverse().find(x => x.role === "user");
    const qText = lastUserMsg ? lastUserMsg.content : "";

    if (content && content.length >= 12) {
      const fbMount = buildAiFeedbackWidget({
        scene: "chat",
        question: qText,
        answer: content,
        toolTrace: toolTrace || [],
        modelSlug: (billing && billing.model_slug) || ACTIVE_MODEL_SLUG || "",
      });
      metaBar.appendChild(fbMount.bar);
      wrap.appendChild(metaBar);
      wrap.appendChild(fbMount.drawer);
    } else {
      wrap.appendChild(metaBar);
    }

    if (content && content.length >= 20 && CURRENT_USER) {
      const shareBtn = document.createElement("button");
      shareBtn.className = "share-mini-btn";
      shareBtn.textContent = "生成分享短链";
      shareBtn.onclick = () => shareAssistantReply(shareBtn, qText, content);
      metaBar.appendChild(shareBtn);
    }
  }

  elScroll.appendChild(wrap);
  elScroll.scrollTop = elScroll.scrollHeight;

  // 自动联动左侧：仅在实时收到新回复时自动跳转（切换历史对话时不强切左侧）
  if (autoJump && role === "assistant") {
    if (passivePath && passivePath.legs && passivePath.legs.length) {
      showPassivePathOnTree(passivePath);
      if (window.innerWidth <= 900) switchMobilePane("right");
    } else if (jumpToSkillFirst) {
      openSkillDetail(mentionedSkills[0].slug);
      if (window.innerWidth <= 900) switchMobilePane("right");
    } else if (mentioned.length) {
      openUniqueDetail(mentioned[0].slug);
      if (window.innerWidth <= 900) switchMobilePane("right");
    } else if (mentionedBases.length) {
      openBaseItem(mentionedBases[0].name, mentionedBases[0].category);
      if (window.innerWidth <= 900) switchMobilePane("right");
    }
  }
  return wrap;
}

function selectLinkedChip(btn, type, slug, extra) {
  btn.closest(".msg").querySelectorAll(".linked-chip").forEach(b => b.classList.remove("active"));
  btn.classList.add("active");
  if (type === "skill") openSkillDetail(slug);
  else if (type === "base") openBaseItem(slug, extra || "");
  else openUniqueDetail(slug);
}

function _inferVerificationBadges(toolTrace, expertTrace, routeInfo) {
  const names = new Set();
  (toolTrace || []).forEach(t => { if (t && t.name) names.add(String(t.name)); });
  (expertTrace || []).forEach(ex => (ex.tools || []).forEach(t => { if (t && t.name) names.add(String(t.name)); }));
  const badges = [];
  const has = (re) => [...names].some(n => re.test(n));
  if (has(/mod|base|craft|prob|anoint|vaal/i)) badges.push({ label: "✓ 已核对 1.0 词缀与做装库", gold: true });
  if (has(/market|price|ninja|economy/i)) badges.push({ label: "✓ 已拉取 poe.ninja 实时物价", gold: true });
  if (has(/skill|unique|passive|tree|asc|pob|plan|build/i)) badges.push({ label: "✓ 已校验 1.0 技能/暗金/天赋库", gold: false });
  if (has(/wiki|rag|keyword|mech/i)) badges.push({ label: "✓ 已检索 1.0 权威机制百科", gold: false });
  if (!badges.length && names.size > 0) badges.push({ label: `✓ 已查本地数据库 ${names.size} 次`, gold: false });
  if (!badges.length && routeInfo && routeInfo.mode) badges.push({ label: "✓ 1.0 知识库约束作答", gold: false });
  return badges.slice(0, 4);
}

function buildAiFeedbackWidget({ scene = "chat", question = "", answer = "", toolTrace = [], modelSlug = "" }) {
  const bar = document.createElement("span");
  bar.className = "fb-bar";

  const upBtn = document.createElement("button");
  upBtn.type = "button";
  upBtn.className = "fb-btn";
  upBtn.textContent = "👍 很准";
  upBtn.title = "这条回答很准，点个赞支持";

  const downBtn = document.createElement("button");
  downBtn.type = "button";
  downBtn.className = "fb-btn";
  downBtn.textContent = "👎 答错了";
  downBtn.title = "发现词缀、机制或建议有错？一键上报到错题本";

  const drawer = document.createElement("div");
  drawer.className = "fb-drawer";
  drawer.style.display = "none";

  let selectedCat = "mod_tier";
  const cats = [
    { id: "mod_tier", label: "词缀 / T级错了" },
    { id: "outdated_10", label: "1.0 机制过时" },
    { id: "craft_logic", label: "做装 / 配装不合理" },
    { id: "price_or_slow", label: "物价不准 / 偏慢" },
    { id: "other", label: "其他建议" },
  ];
  drawer.innerHTML = `
    <div style="font-size:12px;color:#FCA5A5;font-weight:600">帮流放实验室变强（直接记入 1.0 错题本，作者当天核对修复）：</div>
    <div class="fb-cat-row">
      ${cats.map((c, idx) => `<button type="button" class="fb-cat-chip ${idx === 0 ? "selected" : ""}" data-cat="${c.id}">${c.label}</button>`).join("")}
    </div>
    <div class="fb-note-row">
      <input type="text" placeholder="选填：简短说明哪里错啦，或你的建议…" maxlength="300" />
      <button type="button" class="btn btn-primary" style="padding:5px 12px;font-size:12px;white-space:nowrap">提交纠错</button>
      <button type="button" class="btn" style="padding:5px 9px;font-size:12px">取消</button>
    </div>
  `;

  drawer.querySelectorAll(".fb-cat-chip").forEach(chip => {
    chip.onclick = () => {
      drawer.querySelectorAll(".fb-cat-chip").forEach(x => x.classList.remove("selected"));
      chip.classList.add("selected");
      selectedCat = chip.dataset.cat || "other";
    };
  });

  const noteInp = drawer.querySelector("input");
  const submitBtn = drawer.querySelectorAll(".fb-note-row button")[0];
  const cancelBtn = drawer.querySelectorAll(".fb-note-row button")[1];

  const sendFb = async (rating, category, comment) => {
    try {
      const r = await fetch("/api/ai/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          scene,
          rating,
          category: category || "",
          comment: comment || "",
          question: String(question || "").slice(0, 4000),
          answer: String(answer || "").slice(0, 8000),
          tool_trace: Array.isArray(toolTrace) ? toolTrace.slice(0, 20) : [],
          model_slug: modelSlug || "",
        }),
      });
      return r.ok;
    } catch (_) {
      return false;
    }
  };

  upBtn.onclick = async () => {
    upBtn.disabled = true;
    const ok = await sendFb("up", "", "");
    upBtn.classList.add("active-up");
    upBtn.textContent = ok ? "👍 已赞" : "👍 感谢";
    downBtn.style.display = "none";
    drawer.style.display = "none";
  };

  downBtn.onclick = () => {
    drawer.style.display = drawer.style.display === "none" ? "flex" : "none";
    if (drawer.style.display === "flex" && noteInp) noteInp.focus();
  };

  cancelBtn.onclick = () => { drawer.style.display = "none"; };

  submitBtn.onclick = async () => {
    submitBtn.disabled = true;
    submitBtn.textContent = "提交中…";
    const ok = await sendFb("down", selectedCat, (noteInp?.value || "").trim());
    downBtn.classList.add("active-down");
    downBtn.textContent = ok ? "👎 已记入错题本" : "👎 提交失败";
    downBtn.disabled = ok;
    upBtn.style.display = "none";
    drawer.innerHTML = ok
      ? '<div style="font-size:12px;color:#86EFAC">✓ 非常感谢！已记入 1.0 公测错题本，作者会尽快核对修正。</div>'
      : '<div style="font-size:12px;color:var(--danger)">网络异常，提交未成功，请稍后再试。</div>';
  };

  bar.appendChild(upBtn);
  bar.appendChild(downBtn);
  return { bar, drawer };
}
window.buildAiFeedbackWidget = buildAiFeedbackWidget;

function openScenarioBuildCheck() {
  if (window.POB2_PROFILE && typeof sendPob2ToAiReview === "function") {
    sendPob2ToAiReview();
    return;
  }
  if (typeof switchWorkspace === "function") switchWorkspace("intel");
  if (typeof switchLeftTab === "function") switchLeftTab("builds");
}
window.openScenarioBuildCheck = openScenarioBuildCheck;

function askExample(text) { elInput.value = text; sendChat(); }

function setBusyUI(busy) {
  isBusy = busy;
  document.getElementById("send-btn").style.display = busy ? "none" : "inline-block";
  document.getElementById("stop-btn").style.display = busy ? "inline-block" : "none";
  if (window.PoE2FX) window.PoE2FX.updateOrbs({ thinking: !!busy });
}

function stopChat() {
  if (!isBusy) return;
  const reqId = currentRequestId;
  if (reqId) {
    fetch("/api/chat_cancel", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ request_id: reqId }),
    }).catch(() => {});
  }
  if (currentAbortController) {
    currentAbortController.abort();
    currentAbortController = null;
  }
}

async function sendChat() {
  const text = elInput.value.trim();
  if (!text || isBusy) return;
  const freeBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
  if (!CURRENT_USER) {
    const gq = typeof getEffectiveQuota === "function" ? getEffectiveQuota() : { remaining_today: 0, daily_limit: 0 };
    if (!freeBeta || gq.daily_limit <= 0) {
      openAuthModal("login");
      return;
    }
    if (gq.remaining_today <= 0) {
      const mLim = Number(SITE_INFO.daily_free_ai_calls || 20);
      const card = document.createElement("div");
      card.className = "guest-upgrade-card";
      card.innerHTML = `<span>🎉 今日 <strong>${gq.daily_limit}</strong> 次免登录试问已用完！免费注册即可解锁每日 <strong>${mLim}</strong> 次公测 AI 额度 + 本地保存对话记录。</span><button class="btn btn-primary" onclick="openAuthModal('register')">免费注册（享 ${mLim} 次/天）</button>`;
      elScroll.appendChild(card);
      elScroll.scrollTop = elScroll.scrollHeight;
      openAuthModal("register");
      return;
    }
  }
  if (!profileReady || !getActiveConv()) return;
  setBusyUI(true);
  elInput.value = "";

  currentAbortController = new AbortController();
  currentRequestId = "req_" + Date.now() + "_" + Math.random().toString(36).slice(2, 8);

  let conv = getActiveConv();
  if (CURRENT_USER && (!conv || conv.local)) {
    await createNewConversation();
    conv = getActiveConv();
  }
  if (conv && (!conv.messages || !conv.messages.length) && (conv.title === "新对话" || conv.title === "游客试问")) {
    conv.title = text.slice(0, 14) + (text.length > 14 ? "…" : "");
    renderConvBar();
  }
  if (conv) {
    conv.messages = conv.messages || [];
    conv.messages.push({ role: "user", content: text });
  }

  appendMessage("user", text);
  chatHistory.push({ role: "user", content: text });

  const loadingEl = document.createElement("div");
  loadingEl.className = "msg assistant";
  loadingEl.innerHTML = `
    <div class="progress-card">
      <div class="progress-hdr">
        <div class="progress-title">
          <svg class="arcane-spinner" viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="9.5" stroke="currentColor" stroke-width="1.3" stroke-dasharray="5 3"/>
            <polygon points="12,4 16,12 12,20 8,12" stroke="currentColor" stroke-width="1.3"/>
            <circle cx="12" cy="12" r="2.2" fill="currentColor"/>
          </svg>
          <span id="prog-latest">正在连接服务端并检索流放之路2 14 源全库…</span>
        </div>
        <span class="progress-timer" id="prog-timer">0.0s</span>
      </div>
      <div class="progress-steps" id="prog-steps">
        <div class="progress-step latest">▸ 建立 SSE 实时通道…</div>
      </div>
    </div>`;
  elScroll.appendChild(loadingEl);
  elScroll.scrollTop = elScroll.scrollHeight;

  const startMs = Date.now();
  const timerHandle = setInterval(() => {
    const elT = document.getElementById("prog-timer");
    if (elT) elT.textContent = ((Date.now() - startMs) / 1000).toFixed(1) + "s";
  }, 100);
  const progressSteps = [];
  const pushStepUI = (stepText) => {
    if (!stepText) return;
    progressSteps.push(stepText);
    const elLatest = document.getElementById("prog-latest");
    const elList = document.getElementById("prog-steps");
    if (elLatest) elLatest.textContent = stepText;
    if (elList) {
      const recent = progressSteps.slice(-5);
      elList.innerHTML = recent.map((s, idx) =>
        `<div class="progress-step ${idx === recent.length - 1 ? "latest" : ""}">${idx === recent.length - 1 ? "▸ " : "✓ "}${escHtml(s)}</div>`
      ).join("");
    }
    elScroll.scrollTop = elScroll.scrollHeight;
  };

  try {
    const resp = await fetch("/api/chat/stream", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      signal: currentAbortController.signal,
      body: JSON.stringify({
        preferences: privatePrefs,
        messages: chatHistory.slice(-40),
        model_slug: ACTIVE_MODEL_SLUG,
        concise: CONCISE_MODE,
        request_id: currentRequestId,
        mode: document.getElementById("agent-mode").value,
        tree_context: collectTreeContextForAI(),
      }),
    });

    if (!resp.ok) {
      let errMsg = resp.statusText;
      try {
        const j = await resp.json();
        errMsg = j.detail || j.error || errMsg;
      } catch (_) {}
      clearInterval(timerHandle);
      loadingEl.remove();
      appendMessage("error", "提示：" + errMsg, null, null, null, null, null, false);
      if (getActiveConv() === conv) chatHistory.pop();
      if (conv && conv.messages) conv.messages.pop();
      if (resp.status === 401) openAuthModal("login");
      if (resp.status === 402) openWalletModal(true);
      if (resp.status === 429 && !CURRENT_USER) {
        if (typeof refreshAccountStatus === "function") refreshAccountStatus();
        openAuthModal("register");
      }
      return;
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buf = "";
    let finalData = null;
    let streamError = "";
    let streamedText = "";
    let liveBubbleEl = null;

    const handleEventBlock = (block) => {
      let evName = "message";
      const dataLines = [];
      for (const rawLine of block.split(/\r?\n/)) {
        if (!rawLine || rawLine.startsWith(":")) continue;
        if (rawLine.startsWith("event:")) evName = rawLine.slice(6).trim();
        else if (rawLine.startsWith("data:")) dataLines.push(rawLine.slice(5).trim());
      }
      if (!dataLines.length) return;
      let payload = null;
      try { payload = JSON.parse(dataLines.join("\n")); } catch (_) { return; }
      if (evName === "progress") {
        pushStepUI(payload.text);
      } else if (evName === "delta" && payload.text) {
        streamedText += payload.text;
        if (!liveBubbleEl) {
          liveBubbleEl = document.createElement("div");
          liveBubbleEl.className = "stream-live-bubble";
          loadingEl.appendChild(liveBubbleEl);
        }
        liveBubbleEl.textContent = streamedText;
        elScroll.scrollTop = elScroll.scrollHeight;
      } else if (evName === "done") {
        finalData = payload;
      } else if (evName === "error") {
        streamError = payload.error || "未知服务端错误";
      }
    };

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buf.indexOf("\n\n")) !== -1) {
        const block = buf.slice(0, idx);
        buf = buf.slice(idx + 2);
        handleEventBlock(block);
      }
    }
    if (buf.trim()) handleEventBlock(buf);

    clearInterval(timerHandle);
    loadingEl.remove();

    if (streamError) {
      appendMessage("error", "请求失败：" + streamError, null, null, null, null, null, false);
      if (getActiveConv() === conv) chatHistory.pop();
      if (conv && conv.messages) conv.messages.pop();
    } else if (!finalData || finalData.cancelled) {
      appendMessage("error", "已手动停止本次回答（未扣减公测次数）。", null, null, null, null, null, false);
      if (getActiveConv() === conv) chatHistory.pop();
      if (conv && conv.messages) conv.messages.pop();
      if (finalData && finalData.billing) {
        if (finalData.billing.quota && typeof applyQuotaUpdate === "function") applyQuotaUpdate(finalData.billing.quota);
        if (CURRENT_USER && finalData.billing.balance_cny != null) {
          CURRENT_USER.balance_cny = finalData.billing.balance_cny;
          renderAuthUI();
        }
      }
    } else {
      const elapsedSec = finalData.elapsed_sec ?? Number(((Date.now() - startMs) / 1000).toFixed(1));
      const billing = finalData.billing || null;
      if (billing) {
        if (billing.quota && typeof applyQuotaUpdate === "function") applyQuotaUpdate(billing.quota);
        if (CURRENT_USER && billing.balance_cny != null) {
          CURRENT_USER.balance_cny = billing.balance_cny;
          renderAuthUI();
        }
      }
      if (getActiveConv() === conv) chatHistory.push({ role: "assistant", content: finalData.reply });
      if (conv) {
        conv.messages.push({
          role: "assistant",
          content: finalData.reply,
          toolTrace: finalData.tool_trace,
          toolSkills: finalData.tool_skills,
          routeInfo: finalData.route_info,
          expertTrace: finalData.expert_trace,
          passivePath: finalData.passive_path,
          elapsedSec,
          billing,
        });
      }
      if (getActiveConv() === conv) appendMessage("assistant", finalData.reply, finalData.tool_trace, finalData.tool_skills, finalData.route_info, finalData.expert_trace, finalData.passive_path, true, elapsedSec, billing);
    }
  } catch (err) {
    clearInterval(timerHandle);
    loadingEl.remove();
    if (err.name === "AbortError") {
      appendMessage("error", "已手动停止本次回答。", null, null, null, null, null, false);
    } else {
      appendMessage("error", "网络错误：" + err.message, null, null, null, null, null, false);
    }
    if (getActiveConv() === conv) chatHistory.pop();
    if (conv && conv.messages) conv.messages.pop();
  } finally {
    clearInterval(timerHandle);
    currentAbortController = null;
    currentRequestId = "";
    await writeConversation(conv);
    setBusyUI(false);
    elInput.focus();
  }
}

elInput.addEventListener("keydown", e => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
});

