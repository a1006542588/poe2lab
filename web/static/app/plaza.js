let PLAZA_ACTIVE_SHARE = null;
let PLAZA_STAGE_IDX = 0;
let PLAZA_GUIDE_TAB = "gear";
let plazaRequest = 0;
let _PLAZA_WIZARD_INIT = false;

function _plazaGetSet(key) {
  try { return new Set(JSON.parse(localStorage.getItem(key) || "[]")); } catch { return new Set(); }
}
function _plazaSaveSet(key, set) {
  try { localStorage.setItem(key, JSON.stringify([...set])); } catch {}
}

async function togglePlazaLike(shareId, btn) {
  const liked = _plazaGetSet("poe2lab_plaza_liked_v1");
  const already = liked.has(shareId);
  const delta = already ? -1 : 1;
  try {
    const resp = await fetch(`/api/shares/${encodeURIComponent(shareId)}/like`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ delta }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) return;
    if (already) liked.delete(shareId);
    else liked.add(shareId);
    _plazaSaveSet("poe2lab_plaza_liked_v1", liked);
    if (btn) {
      btn.classList.toggle("btn-gold-outline", !already);
      btn.innerHTML = `${!already ? "♥" : "♡"} <span class="mono-num">${data.likes}</span>`;
    }
  } catch {}
}

function togglePlazaFav(shareId, btn) {
  const favs = _plazaGetSet("poe2lab_plaza_favs_v1");
  const already = favs.has(shareId);
  if (already) favs.delete(shareId);
  else favs.add(shareId);
  _plazaSaveSet("poe2lab_plaza_favs_v1", favs);
  if (btn) {
    btn.classList.toggle("btn-gold-outline", !already);
    btn.textContent = !already ? "★ 已收藏" : "☆ 收藏";
  }
}

function plazaAuthorBadgeHtml(s) {
  const code = String(s?.author_badge || "").trim();
  const lbl = String(s?.author_badge_label || (window.PoE2Badges ? window.PoE2Badges.labelOf(code) : "") || "").trim();
  if (!lbl) return "";
  const icon = String(s?.author_badge_icon || (window.PoE2Badges ? window.PoE2Badges.iconUrl(code) : "") || "").trim();
  const icHtml = icon ? `<img class="badge-inline-ic" src="${escHtml(icon)}" alt="" loading="lazy" />` : "";
  return `<span class="plaza-author-badge" title="流放实验室共创勋章：${escHtml(lbl)}">${icHtml}<span>${escHtml(lbl)}</span></span>`;
}

function plazaBadges(s) {
  const p = s.plan_summary;
  const status = s.verified_badge ? `✓ ${escHtml(s.verified_badge)}` : '规划版 · 待游戏实测';
  const figure = s.budget_range?.split('→').every(v=>v.trim()) ? `造价 ${s.budget_range}`
    : p ? `${p.item_count} 件目标装备 · ${p.group_count} 组技能` : '';
  return `<span class="tag-pill" style="color:#6EE7B7">${status}</span>
    ${figure ? `<span class="tag-pill mono-num" style="border-color:var(--gold);color:var(--gold-strong)">${escHtml(figure)}</span>` : ''}
    <span class="tag-pill">${escHtml(s.stage_count)} 阶段路线</span>`;
}

function plazaPlanStats(p) {
  const rows = [
    `终局 ${p.weapon || 'Lv.' + p.level}`,
    `主树 ${p.passives} 点 · 升华 ${p.ascendancy} 点`,
    p.spirit != null && `精魂预留 ${p.spirit}`,
    p.attributes && `力 / 敏 / 智 ${p.attributes}`,
  ];
  return rows.map((label,i) => label ? `<span class="tag-pill mono-num pg-stat-${i}">${escHtml(label)}</span>` : '').join('');
}

async function openPlazaModal(open) {
  if (open) switchWorkspace("plaza");
}

function closePlazaGuide() {
  plazaRequest++;
  hidePlazaItemTooltip();
  const lv = document.getElementById("plaza-list-view");
  const gv = document.getElementById("plaza-guide-view");
  if (gv) gv.style.display = "none";
  if (lv) lv.style.display = "block";
}

async function loadPlaza() {
  closePlazaGuide();
  if (!_PLAZA_WIZARD_INIT && window.PoE2PlayerHub) {
    const wh = document.getElementById("plaza-wizard-host");
    if (wh) {
      window.PoE2PlayerHub.renderPlazaWizard(wh);
      _PLAZA_WIZARD_INIT = true;
    }
  }
  const q = (document.getElementById("plaza-q").value || "").trim();
  const sort = document.getElementById("plaza-sort").value || "latest";
  const apiSort = sort === "favs" ? "likes" : sort;
  const box = document.getElementById("plaza-list");
  box.textContent = "加载中…";
  try {
    const res = await fetch(`/api/shares?q=${encodeURIComponent(q)}&sort=${encodeURIComponent(apiSort)}`).then(r => r.json());
    let items = res.items || [];
    const likedSet = _plazaGetSet("poe2lab_plaza_liked_v1");
    const favSet = _plazaGetSet("poe2lab_plaza_favs_v1");
    if (sort === "favs") {
      items = items.filter(s => favSet.has(s.share_id));
    }
    if (!items.length) {
      box.innerHTML = sort === "favs"
        ? '<div style="padding:24px;text-align:center;color:var(--muted)">你还没有收藏任何构筑，点击任意构筑卡片上的「☆ 收藏」即可加入我的收藏夹。</div>'
        : '<div style="padding:24px;text-align:center;color:var(--muted)">广场暂时还没有公开分享，快去点击右上角「+ 投稿我的构筑」发布你的实战方案吧！</div>';
      return;
    }
    // 分阶段指南在非「最多点赞」排序下优先展示
    if (sort !== "likes") {
      items.sort((a, b) => (b.has_staged_guide ? 1 : 0) - (a.has_staged_guide ? 1 : 0));
    }
    box.innerHTML = items.map(s => {
      const isLiked = likedSet.has(s.share_id);
      const isFav = favSet.has(s.share_id);
      const socialBtns = `
        <button type="button" class="btn ${isLiked ? "btn-gold-outline" : ""}" style="padding:4px 9px;font-size:12px" onclick="togglePlazaLike('${escAttr(s.share_id)}', this)" title="为这份构筑点赞">${isLiked ? "♥" : "♡"} <span class="mono-num">${s.likes || 0}</span></button>
        <button type="button" class="btn ${isFav ? "btn-gold-outline" : ""}" style="padding:4px 9px;font-size:12px" onclick="togglePlazaFav('${escAttr(s.share_id)}', this)" title="收藏到本地收藏夹">${isFav ? "★ 已收藏" : "☆ 收藏"}</button>`;
      if (s.has_staged_guide) {
        const fm = s.final_metrics || {};
        return `
          <div class="plaza-card featured">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:10px;flex-wrap:wrap">
              <div style="display:flex;flex-direction:column;gap:5px">
                <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                  ${plazaBadges(s)}
                </div>
                <strong style="color:var(--gold-strong);font-size:16.5px;letter-spacing:-0.01em">${escHtml(s.title)}</strong>
              </div>
              <span class="mono-num" style="font-size:11.5px;color:var(--muted)">作者 ${escHtml(s.author_name)}${plazaAuthorBadgeHtml(s)} · 浏览 ${s.views} · 赞 ${s.likes || 0}</span>
            </div>
            <div style="font-size:12.5px;color:var(--text);opacity:0.86;margin:8px 0 10px;line-height:1.6">${escHtml(s.guide_summary || s.excerpt || "")}</div>
            <div class="pg-card-stats">
              ${s.plan_summary && !Object.keys(fm).length ? plazaPlanStats(s.plan_summary) : ''}
              ${fm.single_dps ? `<span class="tag-pill mono-num">终局单箭 ${Math.round(fm.single_dps).toLocaleString()} DPS</span>` : ""}
              ${fm.boss_burst_dps ? `<span class="tag-pill mono-num pg-stat-1">Boss 爆发 ~${Math.round(fm.boss_burst_dps).toLocaleString()} DPS</span>` : ""}
              ${fm.deflection_chance_pct ? `<span class="tag-pill mono-num pg-stat-2">1.0 偏转 ${fm.deflection_chance_pct}% (-40%伤)</span>` : ""}
              ${fm.life ? `<span class="tag-pill mono-num">血/盾 ${fm.life}/${fm.es || 0} · 四抗 ${fm.fire_res}/${fm.cold_res}/${fm.light_res}/${fm.chaos_res}%</span>` : ""}
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              ${s.class_name ? `<span class="tag-pill">${escHtml(s.class_name)}${s.ascendancy_name ? " · " + escHtml(s.ascendancy_name) : ""}</span>` : ""}
              ${(s.tags || []).slice(0, 5).map(t => `<span class="tag-pill" style="opacity:0.82">${escHtml(t)}</span>`).join("")}
              <div class="pg-card-actions">
                ${socialBtns}
                <button class="btn btn-primary" onclick="openPlazaGuide('${escAttr(s.share_id)}')">打开分阶段详卡（装备 / 做装 / 天赋）</button>
                <a class="btn" href="${escAttr(s.url)}" target="_blank" rel="noopener">独立分享页</a>
                <button class="btn btn-gold-outline" onclick="remixSharedBuild('${escAttr(s.share_id)}')">基于此流派追问</button>
              </div>
            </div>
          </div>`;
      }
      return `
        <div class="plaza-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <strong style="color:var(--gold-strong);font-size:14px">${escHtml(s.title)}</strong>
            <span class="mono-num" style="font-size:11px;color:var(--muted)">作者 ${escHtml(s.author_name)}${plazaAuthorBadgeHtml(s)} · 浏览 ${s.views} · 赞 ${s.likes || 0}</span>
          </div>
          <div style="font-size:12px;color:var(--muted);margin:6px 0 8px">${escHtml(s.excerpt || s.question)}…</div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            ${s.class_name ? `<span class="tag-pill">${escHtml(s.class_name)}${s.ascendancy_name ? " · " + escHtml(s.ascendancy_name) : ""}</span>` : ""}
            ${(s.tags || []).slice(0, 4).map(t => `<span class="tag-pill" style="opacity:0.82">${escHtml(t)}</span>`).join("")}
            ${s.has_build_tree ? '<span class="tag-pill">含交互天赋盘面</span>' : ""}
            <div style="display:flex;gap:6px;align-items:center;margin-left:auto;flex-wrap:wrap">
              ${socialBtns}
              <a class="btn" href="${escAttr(s.url)}" target="_blank" style="text-decoration:none;padding:4px 10px;font-size:12px">查看完整方案</a>
              <button class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="remixSharedBuild('${escAttr(s.share_id)}')">基于此流派追问</button>
            </div>
          </div>
        </div>`;
    }).join("");
  } catch (e) {
    box.innerHTML = `<span style="color:var(--danger)">加载失败：${escHtml(e.message)}</span>`;
  }
}

async function openPlazaGuide(shareId) {
  const ticket = ++plazaRequest;
  const lv = document.getElementById("plaza-list-view");
  const gv = document.getElementById("plaza-guide-view");
  if (!gv) return;
  if (lv) lv.style.display = "none";
  gv.style.display = "block";
  document.getElementById('ws-plaza').scrollTop = 0;
  gv.innerHTML = '<div style="padding:36px;text-align:center;color:var(--muted)">正在加载分阶段详卡…</div>';
  try {
    const res = await fetch("/api/shares/" + encodeURIComponent(shareId)).then(r => r.json());
    if (ticket !== plazaRequest) return;
    if (!res.share || !res.share.guide) throw new Error("该构筑暂未包含分阶段交互详卡");
    if (res.share.guide.format === 'poe2lab-guide-1') {
      BdViewer.prepareShare(res.share);
    }
    PLAZA_ACTIVE_SHARE = res.share;
    PLAZA_STAGE_IDX = 0;
    PLAZA_GUIDE_TAB = "gear";
    renderPlazaGuideView();
  } catch (e) {
    if (ticket !== plazaRequest) return;
    gv.innerHTML = `<div class="plaza-card" style="color:var(--danger)">加载失败：${escHtml(e.message)} <button class="btn" style="margin-left:12px" onclick="closePlazaGuide()">返回广场</button></div>`;
  }
}

function selectPlazaStage(idx) {
  hidePlazaItemTooltip();
  PLAZA_STAGE_IDX = idx;
  return selectPlazaGuideTab(PLAZA_GUIDE_TAB);
}

async function selectPlazaGuideTab(tab) {
  hidePlazaItemTooltip();
  PLAZA_GUIDE_TAB = tab;
  if (PLAZA_ACTIVE_SHARE?.guide?.format === 'poe2lab-guide-1' && ['overview','tree'].includes(tab)) {
    const ticket=plazaRequest;
    const body=document.getElementById('pg-body');
    body.textContent='正在加载天赋…';
    try { await BdViewer.loadGraph(); }
    catch (err) { body.textContent='天赋加载失败，请重新点击页签。'; return; }
    if (ticket!==plazaRequest || PLAZA_GUIDE_TAB!==tab) return;
  }
  renderPlazaGuideView();
}

function focusPlazaItem(i) {
  selectPlazaGuideTab('gear');
  togglePlazaAcquire(i);
  document.getElementById('pg-acq-'+i)?.closest('.pg-item-card')?.scrollIntoView({block:'center'});
}

function plazaPlanKpis(st) {
  const rows = [['阶段末等级',`Lv.${st.level}`],['主手目标',st.items.find(it=>it.slot==='主手')?.base],
    ['目标装备',`${st.items.length} 件`],['技能搭配',`${st.skill_groups.length} 组`],
    ['主树点数',st.passive_count],['升华点数',st.tree.ascendancy_passives.length],
    ['力 / 敏 / 智',st.attributesLabel],['精魂预留（减免前）',st.spirit]];
  return rows.filter(([,value])=>value!=null).map(([key,value])=>
    `<div class="pg-kpi"><span class="k">${key}</span><span class="v">${escHtml(value)}</span></div>`).join('');
}

function renderPlazaGuideView() {
  const gv = document.getElementById("plaza-guide-view");
  const s = PLAZA_ACTIVE_SHARE;
  if (!gv || !s || !s.guide) return;
  const g = s.guide;
  const plan = g.format === 'poe2lab-guide-1';
  const stages = g.stages || [];
  const st = stages[PLAZA_STAGE_IDX] || stages[0];
  if (!st) return;
  const c = st.calc || {};
  const v = st.verification || {};

  const stageBtnsHtml = stages.map((x, idx) => `
    <button type="button" class="pg-stage-btn ${idx === PLAZA_STAGE_IDX ? "active" : ""}" onclick="selectPlazaStage(${idx})">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
        <span style="font-size:12.5px;font-weight:700;color:${idx === PLAZA_STAGE_IDX ? "var(--gold-strong)" : "var(--text)"}">阶段 ${escHtml(x.stage)} · Lv.${escHtml(x.level)}</span>
        <span class="mono-num" style="font-size:11px;color:#6EE7B7">${escHtml((x.budget || "").split("（")[0])}</span>
      </div>
      <div style="font-size:11.5px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${escHtml(x.title.replace(/^阶段\s*\d+\s*·\s*/, ""))}</div>
      <div class="mono-num" style="font-size:10.5px;color:var(--dim)">${plan
        ? `主树 ${x.passive_count} · 升华 ${x.tree.ascendancy_passives.length} · 精魂 ${escHtml(x.spirit ?? '—')}`
        : `${x.passive_count}/${x.max_legal_pts} 点 · 精魂 ${x.verification?.spirit_used}/${x.verification?.spirit_cap} · 偏转 ${x.calc?.deflection_chance_pct || 0}%`}</div>
    </button>`).join("");

  let bodyHtml = "";
  if (plan && PLAZA_GUIDE_TAB === 'overview') {
    bodyHtml = BdViewer.plazaOverview(st);
  } else if (plan && PLAZA_GUIDE_TAB === 'tree') {
    bodyHtml = BdViewer.treeView(st,st.tree.passives);
  } else if (plan && PLAZA_GUIDE_TAB === 'route') {
    bodyHtml = `<div class="pg-route">${BdViewer.route(st)}</div>`;
  } else if (PLAZA_GUIDE_TAB === "gear") {
    const groups = plan ? [
      {key:'high',title:'高优先级 · 主手伤害、胸甲生命与鞋子移速',cls:'prio-high'},
      {key:'medium',title:'中优先级 · 补命中、攻速和抗性',cls:'prio-medium'},
      {key:'low',title:'按需替换 · 首饰补属性与抗性缺口',cls:'prio-low'},
    ] : [
      { key: "high", title: "高优先级 · 核心质变必换（每笔预算最先砸这里！）", cls: "prio-high" },
      { key: "medium", title: "中优先级 · 防御底盘、精魂与元素/混沌抗性补齐", cls: "prio-medium" },
      { key: "low", title: "低优先级 · 锦上添花 / 后期换代位", cls: "prio-low" },
    ];
    bodyHtml = `
      <div style="font-size:12px;color:var(--gold-strong);margin-bottom:10px;padding:7px 11px;border-radius:8px;background:rgba(212,165,92,0.08);border:1px solid rgba(212,165,92,0.28)">
        悬停查看装备需求与前后缀，点击「获取方式」查看做装建议。${plan?'以下是阶段末配装目标，送到做装台后可按需生成蓝图。':'点击「一键分析怎么做」进入仿真做装台。'}
      </div>` + groups.map(grp => {
        const list = (st.items || []).map((it, origIdx) => ({ it, origIdx })).filter(x => x.it.priority === grp.key);
        if (!list.length) return "";
        return `
          <div class="pg-prio-sec">
            <div class="pg-prio-hdr ${grp.cls}"><span>${escHtml(grp.title)}</span><span class="mono-num" style="margin-left:auto;font-size:11px;opacity:0.85">${list.length} 件</span></div>
            <div class="pg-gear-grid">
              ${list.map(({ it, origIdx }) => {
                const isUniq = it.rarity === "unique";
                const titleCol = isUniq ? "#F59E0B" : "var(--gold-strong)";
                const preList = (it.prefixes || []).slice(0, 2);
                const sufList = (it.suffixes || []).slice(0, 2);
                const icoHtml = it.image_web_path
                  ? `<img src="${escAttr(it.image_web_path)}" alt="${escAttr(it.base)}" loading="lazy" />`
                  : `<span style="font-size:11px;color:var(--dim)">${escHtml((it.slot || "装").slice(0, 2))}</span>`;
                return `
                  <div class="pg-item-card ${isUniq ? "rarity-unique" : ""}"
                       onmouseenter="showPlazaItemTooltip(event, ${origIdx})"
                       onmousemove="movePlazaItemTooltip(event)"
                       onmouseleave="hidePlazaItemTooltip()">
                    <div class="pg-item-top">
                      <div class="pg-item-ico">${icoHtml}</div>
                      <div style="min-width:0;flex:1">
                        <div style="display:flex;justify-content:space-between;gap:6px;align-items:center">
                          <span style="font-size:11px;color:var(--dim)">${escHtml(it.slot)} · 物等 ${escHtml(it.item_level)}</span>
                          <span class="mono-num" style="font-size:11px;color:#6EE7B7;font-weight:600">${escHtml(it.budget)}</span>
                        </div>
                        <div style="font-size:13.5px;font-weight:700;color:${titleCol};margin-top:2px">${escHtml(it.name)} ${it.name!==it.base?`<span style="font-size:11.5px;font-weight:400;color:var(--muted)">(${escHtml(it.base)})</span>`:''}</div>
                        <div style="font-size:11.5px;color:var(--text);opacity:0.88;margin-top:3px;line-height:1.45">${escHtml(it.priority_reason)}</div>
                      </div>
                    </div>
                    <div class="pg-item-mod-preview">
                      ${preList.map(m => `<div style="color:#7DD3FC">[前] ${escHtml(m)}</div>`).join("")}
                      ${sufList.map(m => `<div style="color:#FCD34D">[后] ${escHtml(m)}</div>`).join("")}
                      ${(it.explicits || []).length > 4 ? `<div style="color:var(--dim);font-size:11px;margin-top:2px">悬停查看全部 ${(it.explicits || []).length} 条词缀 + 基底 + 需求…</div>` : ""}
                    </div>
                    <div class="pg-item-actions">
                      <button type="button" class="btn btn-primary" style="padding:4px 10px;font-size:11.5px" onclick="event.stopPropagation();craftPlazaItem(${origIdx})">⚒️ 一键分析怎么做</button>
                      <button type="button" class="btn" style="padding:4px 9px;font-size:11.5px" onclick="event.stopPropagation();togglePlazaAcquire(${origIdx})">🧭 获取方式</button>
                      <button type="button" class="btn btn-gold-outline" style="padding:4px 9px;font-size:11.5px;margin-left:auto" onclick="event.stopPropagation();askAiAboutPlazaItem(${origIdx})">问 AI 买/做</button>
                    </div>
                    <div class="pg-acquire-drawer" id="pg-acq-${origIdx}">
                      <div><strong style="color:#6EE7B7">📦 怎么获取：</strong>${escHtml(it.obtain)} ${plan ? BdViewer.dbLink(it.url) : ''}</div>
                      <div style="margin-top:4px"><strong style="color:var(--gold-strong)">⚒️ 做装 / 止损建议：</strong>${escHtml(it.craft_tip)}</div>
                    </div>
                  </div>`;
              }).join("")}
            </div>
          </div>`;
      }).join("");
  } else if (PLAZA_GUIDE_TAB === "skills") {
    const usedSp = v.spirit_used || 0;
    const capSp = v.spirit_cap || 100;
    const pctSp = Math.min(100, Math.round((usedSp / Math.max(1, capSp)) * 100));
    const skGroups = plan ? [
      {key:'high',title:'主力技能 · 先按顺序连接辅助',cls:'prio-high'},
      {key:'medium',title:'配合技能 · 按当前等级与精魂搭配',cls:'prio-medium'},
    ] : [
      { key: "high", title: "高优先级 · 核心必带主力技能与常驻精魂", cls: "prio-high" },
      { key: "medium", title: "中优先级 · 关键 Boss 爆发与辅助光环", cls: "prio-medium" },
      { key: "low", title: "低优先级 · 手感增幅与后期备选", cls: "prio-low" },
    ];
    const spiritSummary = plan ? `<div class="pg-skill-card pg-spirit">
      <strong>本阶段精魂预留：${escHtml(st.spirit ?? '—')}（减免前）</strong>
      <span>${escHtml(st.summary)}</span></div>` : `
      <div class="pg-skill-card" style="margin-bottom:12px;border-color:rgba(52,211,153,0.4)">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <strong style="color:#6EE7B7;font-size:13.5px">⚡ 本阶段精魂预算实测：${usedSp} / ${capSp} 精魂（0 超载、不静默熄火！）</strong>
          <span class="mono-num" style="font-size:11.5px;color:var(--muted)">占用率 ${pctSp}%</span>
        </div>
        <div style="height:7px;border-radius:999px;background:rgba(255,255,255,0.08);overflow:hidden">
          <div style="height:100%;width:${pctSp}%;background:linear-gradient(90deg,#34D399,#38BDF8)"></div>
        </div>
        <div style="font-size:12px;color:var(--text);opacity:0.88;line-height:1.55">${escHtml(st.spirit_limit_note || "")}</div>
      </div>`;
    bodyHtml = spiritSummary + skGroups.map(grp => {
        const list = (st.skill_groups || []).filter(sg => sg.priority === grp.key);
        if (!list.length) return "";
        return `
          <div class="pg-prio-sec">
            <div class="pg-prio-hdr ${grp.cls}"><span>${escHtml(grp.title)}</span></div>
            <div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(460px,100%),1fr));gap:10px">
              ${list.map(sg => `
                <div class="pg-skill-card">
                  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
                    <strong style="color:var(--gold-strong);font-size:14px">${escHtml(sg.label)}</strong>
                    <div style="display:flex;gap:6px;align-items:center">
                      <span class="tag-pill">${escHtml(sg.priority_label)}</span>
                      ${(sg.spirit_cost || 0) > 0 ? `<span class="tag-pill mono-num" style="color:#FCD34D;border-color:rgba(250,204,21,0.4)">精魂 ${sg.spirit_cost}</span>` : ""}
                    </div>
                  </div>
                  <div style="display:flex;flex-direction:column;gap:6px">
                    ${(sg.gems || []).map(gm => {
                      const ico = gm.icon_web_path
                        ? `<img src="${escAttr(gm.icon_web_path)}" alt="${escAttr(gm.name)}" loading="lazy" />`
                        : `<span style="font-size:10px;color:var(--dim)">${gm.is_support ? "辅" : "技"}</span>`;
                      return `
                        <div class="pg-gem-row">
                          <div class="pg-gem-ico">${ico}</div>
                          <div style="min-width:0;flex:1">
                            <div style="display:flex;justify-content:space-between;gap:6px;align-items:center;flex-wrap:wrap">
                              <span style="font-size:13px;font-weight:${gm.is_support ? 600 : 700};color:${gm.is_support ? "#7DD3FC" : "#F7D894"}">${gm.is_support ? "↳ 辅助 · " : "● 主动 · "}${escHtml(gm.name)}</span>
                              <span class="mono-num" style="font-size:11px;color:var(--dim)">Lv.${escHtml(gm.level)}${gm.unlock_lv ? ` · 解锁≥Lv.${escHtml(gm.unlock_lv)}`:''}${gm.spirit > 0 ? ` · 精魂 ${gm.spirit}` : ""}</span>
                            </div>
                            ${gm.effect ? `<div style="font-size:11.5px;color:var(--muted);margin-top:2px">${escHtml(gm.effect)}</div>` : ""}
                            <div style="font-size:11.5px;color:#6EE7B7;margin-top:3px">${plan ? `${escHtml(gm.name_en)} · ${escHtml(gm.requirements)} ${BdViewer.dbLink(gm.url)}` : `📍 获取：${escHtml(gm.obtain)}`}</div>
                          </div>
                        </div>`;
                    }).join("")}
                  </div>
                </div>`).join("")}
            </div>
          </div>`;
      }).join("");
  } else if (PLAZA_GUIDE_TAB === "tree") {
    bodyHtml = `
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(360px,100%),1fr));gap:12px">
        <div class="pg-skill-card">
          <strong style="color:var(--gold-strong);font-size:14px">📋 本阶段要干什么（按顺序执行，绝不卡关）</strong>
          <ol style="padding-left:18px;font-size:12.5px;line-height:1.75;color:var(--text);display:flex;flex-direction:column;gap:5px">
            ${(st.what_to_do || []).map(x => `<li>${escHtml(x)}</li>`).join("")}
          </ol>
          <div style="padding:8px 10px;border-radius:8px;background:rgba(56,189,248,0.08);border:1px solid rgba(56,189,248,0.28);font-size:12px;line-height:1.6">
            <strong style="color:#7DD3FC">🧭 过路「任何能力值+5」精确分配：</strong><br/>${escHtml(st.attr_travel_note || "")}
          </div>
          <div style="padding:8px 10px;border-radius:8px;background:rgba(250,204,21,0.08);border:1px solid rgba(250,204,21,0.3);font-size:12px;line-height:1.6">
            <strong style="color:#FCD34D">✨ 升华 & 项链涂油：</strong><br/>
            升华已点：${(st.ascendancy_names || []).map(escHtml).join(" → ")}<br/>
            项链涂油：${escHtml(st.anoint_text || "")}
          </div>
        </div>
        <div class="pg-skill-card">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px">
            <strong style="color:var(--gold-strong);font-size:14px">🌟 本阶段新增核心大点（共 ${st.passive_count}/${st.max_legal_pts} 点）</strong>
            <button type="button" class="btn btn-primary" style="padding:5px 11px;font-size:12px" onclick="loadPlazaStageIntoPobWorkbench(${PLAZA_STAGE_IDX})">⚡ 在天赋构筑台点亮</button>
          </div>
          <div style="display:flex;flex-direction:column;gap:7px">
            ${(st.new_notables || []).map(nt => `
              <div style="padding:8px 10px;border-radius:8px;background:rgba(0,0,0,0.22);border:1px solid var(--border-subtle)">
                <div style="font-size:13px;font-weight:700;color:#F7D894">${escHtml(nt.name)} <span class="mono-num" style="font-size:10.5px;color:var(--dim)">#${escHtml(nt.id)}</span></div>
                <div style="font-size:11.5px;color:var(--muted);margin-top:2px;line-height:1.5">${escHtml(nt.stats)}</div>
              </div>`).join("")}
          </div>
        </div>
      </div>`;
  } else if (PLAZA_GUIDE_TAB === "maps") {
    bodyHtml = (g.map_guide || []).map(act => `
      <div class="pg-map-card">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
          <strong style="color:var(--gold-strong);font-size:15px">🗺️ ${escHtml(act.act)}</strong>
          <span style="font-size:12px;color:#6EE7B7">${escHtml(act.goal)}</span>
        </div>
        <div class="pg-map-route"><strong>推进主路线：</strong>${escHtml(act.route_summary)}</div>
        <div style="overflow-x:auto">
          <table class="pg-map-table">
            <thead>
              <tr>
                <th style="width:170px">必做地图区域</th>
                <th style="width:160px">目标 Boss / 物件</th>
                <th style="width:185px">永久奖励</th>
                <th>清晰地图跑法与地标指路</th>
              </tr>
            </thead>
            <tbody>
              ${(act.must_do || []).map(m => `
                <tr>
                  <td style="font-weight:600;color:var(--text)">${escHtml(m.zone)}</td>
                  <td style="color:#FCD34D">${escHtml(m.target)}</td>
                  <td><span style="color:#6EE7B7;font-weight:600">${escHtml(m.reward)}</span></td>
                  <td style="color:var(--muted);line-height:1.55">${escHtml(m.map_tip)}</td>
                </tr>`).join("")}
            </tbody>
          </table>
        </div>
        <div style="padding:8px 11px;border-radius:8px;background:rgba(239,68,68,0.07);border:1px solid rgba(239,68,68,0.25);font-size:12px;line-height:1.6">
          <strong style="color:#FCA5A5">⏭️ 本章直接跳过（省时提速）：</strong>
          <ul style="padding-left:18px;margin-top:4px;color:var(--muted)">
            ${(act.skip_list || []).map(sk => `<li>${escHtml(sk)}</li>`).join("")}
          </ul>
        </div>
      </div>`).join("") + `
      <div class="pg-map-card" style="border-color:rgba(250,204,21,0.4)">
        <strong style="color:#FCD34D;font-size:14px">⚠️ 全流程防翻车核心避坑铁律</strong>
        <ul style="padding-left:18px;font-size:12.5px;line-height:1.7;color:var(--text)">
          ${(g.pitfalls || []).map(p => `<li>${escHtml(p)}</li>`).join("")}
        </ul>
      </div>`;
  }

  gv.innerHTML = `
    <div class="pg-shell">
      <div class="pg-hdr">
        <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
          <button type="button" class="btn" onclick="closePlazaGuide()">← 返回构筑广场</button>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            ${plan ? `<button type="button" class="btn btn-primary" onclick="selectPlazaGuideTab('overview')">查看「阶段 ${st.stage}」全局概览</button>
              <a class="btn btn-gold-outline" target="_blank" rel="noopener" href="${escAttr(s.url)}">独立分享页</a>` : `
              <button type="button" class="btn btn-primary" onclick="loadPlazaStageIntoPobWorkbench(${PLAZA_STAGE_IDX})">⚡ 一键载入「阶段 ${st.stage}」完整 PoB2 到天赋构筑台</button>
              <button type="button" class="btn btn-gold-outline" onclick="copyPlazaStagePobCode(${PLAZA_STAGE_IDX})">📋 复制本阶段 PoB2 码</button>`}
            <button type="button" class="btn" onclick="remixSharedBuild('${escAttr(s.share_id)}')">基于此 BD 追问 AI</button>
          </div>
        </div>
        <div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:5px">
            <span style="padding:2px 8px;border-radius:999px;font-size:11px;font-weight:700;background:rgba(52,211,153,0.16);color:#6EE7B7;border:1px solid rgba(52,211,153,0.4)">${g.verified_badge ? '✓ '+escHtml(g.verified_badge) : '规划版 · 待游戏实测'}</span>
            <span class="tag-pill">${escHtml(s.class_name)} · ${escHtml(s.ascendancy_name)}</span>
            <span class="tag-pill mono-num">${plan ? `${st.items.length} 件目标装备` : `同步 ${escHtml(g.pob2_sync || "v0.25.0+")}`}</span>
            ${s.author_name ? `<span class="tag-pill">作者 ${escHtml(s.author_name)}${plazaAuthorBadgeHtml(s)}</span>` : ""}
          </div>
          <h2 style="font-size:19px;font-weight:700;color:var(--gold-strong);margin:0 0 4px">${escHtml(s.title)}</h2>
          <div style="font-size:12.5px;color:var(--muted);line-height:1.55">${escHtml(g.summary || "")}</div>
        </div>
        <div class="pg-stage-bar">${stageBtnsHtml}</div>
      </div>

      <div class="pg-metrics-bar">
        ${plan ? plazaPlanKpis(st) : `
        <div class="pg-kpi"><span class="k">闪电箭单箭清图 DPS</span><span class="v" style="color:#7DD3FC">${Math.round(c.single_dps || 0).toLocaleString()}</span></div>
        <div class="pg-kpi"><span class="k">弹幕+引雷针 Boss 爆发</span><span class="v" style="color:var(--gold-strong)">~${Math.round(c.boss_burst_dps || 0).toLocaleString()}</span></div>
        <div class="pg-kpi"><span class="k">暴击率 / 暴伤</span><span class="v">${Number(c.crit_chance_pct || 0).toFixed(1)}% / ${Math.round(c.crit_mult_pct || 200)}%</span></div>
        <div class="pg-kpi"><span class="k">生命 / 护盾</span><span class="v" style="color:#6EE7B7">${(c.life || 0).toLocaleString()} / ${(c.es || 0).toLocaleString()}</span></div>
        <div class="pg-kpi"><span class="k">闪避 / 1.0 偏转</span><span class="v" style="color:#FDBA74">${(c.evasion || 0).toLocaleString()} / ${c.deflection_chance_pct || 0}%</span></div>
        <div class="pg-kpi"><span class="k">火 / 冰 / 电 / 混抗</span><span class="v">${c.fire_res}/${c.cold_res}/${c.light_res}/${c.chaos_res}%</span></div>
        <div class="pg-kpi"><span class="k">力 / 敏 / 智 实测达标</span><span class="v" style="color:#6EE7B7">${v.str}/${v.dex}/${v.int} ✓</span></div>
        <div class="pg-kpi"><span class="k">精魂实测（不熄火）</span><span class="v" style="color:#6EE7B7">${v.spirit_used}/${v.spirit_cap} ✓</span></div>`}
      </div>

      <div class="pg-subtabs">
        <button type="button" class="pg-subtab ${PLAZA_GUIDE_TAB === "gear" ? "active" : ""}" onclick="selectPlazaGuideTab('gear')">🛡️ 装备优先级 & 悬停详卡 (${(st.items || []).length}件)</button>
        <button type="button" class="pg-subtab ${PLAZA_GUIDE_TAB === "skills" ? "active" : ""}" onclick="selectPlazaGuideTab('skills')">💎 技能连法优先级 & ${plan?'需求':'获取'} (${(st.skill_groups || []).length}组)</button>
        <button type="button" class="pg-subtab ${PLAZA_GUIDE_TAB === "tree" ? "active" : ""}" onclick="selectPlazaGuideTab('tree')">🌳 阶段任务 · 天赋 & 升华 (${st.passive_count}点)</button>
        ${plan ? `<button type="button" class="pg-subtab ${PLAZA_GUIDE_TAB==='route'?'active':''}" onclick="selectPlazaGuideTab('route')">🗺️ 分阶段养成 & 打法</button>
          <button type="button" class="pg-subtab ${PLAZA_GUIDE_TAB==='overview'?'active':''}" onclick="selectPlazaGuideTab('overview')">全局概览</button>` : `
          <button type="button" class="pg-subtab ${PLAZA_GUIDE_TAB === "maps" ? "active" : ""}" onclick="selectPlazaGuideTab('maps')">🗺️ 全 6 章地图跑法 & 必做/跳过</button>`}
      </div>

      <div id="pg-body">${bodyHtml}</div>
    </div>`;
}

function togglePlazaAcquire(itemIdx) {
  const el = document.getElementById("pg-acq-" + itemIdx);
  if (el) el.classList.toggle("open");
}

function _getPlazaStageItem(itemIdx) {
  const st = PLAZA_ACTIVE_SHARE?.guide?.stages?.[PLAZA_STAGE_IDX];
  return st?.items?.[itemIdx] || null;
}

function showPlazaItemTooltip(ev, itemIdx) {
  const it = _getPlazaStageItem(itemIdx);
  const tip = document.getElementById("plaza-item-tooltip");
  if (!it || !tip) return;
  const isUniq = it.rarity === "unique";
  tip.className = isUniq ? "rarity-unique" : "";
  const r = it.reqs || {};
  const reqParts = [];
  if (r.level) reqParts.push(`等级 ${r.level}`);
  if (r.str) reqParts.push(`${r.str} 力量`);
  if (r.dex) reqParts.push(`${r.dex} 敏捷`);
  if (r.int) reqParts.push(`${r.int} 智慧`);

  const preArr = (it.prefixes_parsed && it.prefixes_parsed.length) ? it.prefixes_parsed : (it.prefixes || []).map(x => ({ text: x }));
  const sufArr = (it.suffixes_parsed && it.suffixes_parsed.length) ? it.suffixes_parsed : (it.suffixes || []).map(x => ({ text: x }));
  const impArr = it.implicits || [];

  tip.innerHTML = `
    <div class="pit-hdr">
      <div class="pit-name">${escHtml(it.name)}</div>
      <div class="pit-base">${escHtml(it.base)} · ${escHtml(it.slot)} · ${escHtml(it.priority_label || "")}</div>
    </div>
    <div class="pit-body">
      <div style="display:flex;justify-content:space-between;color:var(--muted);font-family:var(--font-mono);font-size:11px">
        <span>物品等级：${it.item_level}${it.quality ? ` · 品质 +${it.quality}%` : ""}</span>
        <span style="color:#6EE7B7">${escHtml(it.budget)}</span>
      </div>
      ${reqParts.length ? `<div style="color:var(--dim);font-size:11.5px">需求：${escHtml(reqParts.join("，"))}</div>` : ""}
      ${impArr.length ? `<div class="pit-sep"></div><div><div class="pit-sec-lbl">基底词缀 (Implicit)</div>${impArr.map(m => `<div class="pit-mod imp"><span class="tag">基</span><span>${escHtml(m)}</span></div>`).join("")}</div>` : ""}
      ${preArr.length ? `<div class="pit-sep"></div><div><div class="pit-sec-lbl">前缀 (Prefix · ${preArr.length}/3)</div>${preArr.map(m => `<div class="pit-mod pre"><span class="tag">${m.tier ? "T" + m.tier : "前"}</span><span>${escHtml(m.text || m)}</span></div>`).join("")}</div>` : ""}
      ${sufArr.length ? `<div class="pit-sep"></div><div><div class="pit-sec-lbl">后缀 (Suffix · ${sufArr.length}/3)</div>${sufArr.map(m => `<div class="pit-mod suf"><span class="tag">${m.tier ? "T" + m.tier : "后"}</span><span>${escHtml(m.text || m)}</span></div>`).join("")}</div>` : ""}
      <div class="pit-sep"></div>
      <div style="font-size:11.5px;line-height:1.5;color:#CBD5E1">
        <div><strong style="color:#6EE7B7">获取：</strong>${escHtml(it.obtain)}</div>
        <div style="margin-top:3px"><strong style="color:#F7D894">做装：</strong>${escHtml(it.craft_tip)}</div>
      </div>
    </div>`;
  tip.style.display = "block";
  tip.setAttribute("aria-hidden", "false");
  movePlazaItemTooltip(ev);
}

function movePlazaItemTooltip(ev) {
  const tip = document.getElementById("plaza-item-tooltip");
  if (!tip || tip.style.display === "none") return;
  const pad = 16;
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const tw = tip.offsetWidth || 370;
  const th = tip.offsetHeight || 320;
  let x = ev.clientX + pad;
  let y = ev.clientY + pad;
  if (x + tw > vw - 12) x = Math.max(12, ev.clientX - tw - pad);
  if (y + th > vh - 12) y = Math.max(12, vh - th - 12);
  tip.style.left = x + "px";
  tip.style.top = y + "px";
}

function hidePlazaItemTooltip() {
  const tip = document.getElementById("plaza-item-tooltip");
  if (tip) {
    tip.style.display = "none";
    tip.setAttribute("aria-hidden", "true");
  }
}

async function craftPlazaItem(itemIdx) {
  hidePlazaItemTooltip();
  const it = _getPlazaStageItem(itemIdx);
  if (!it) return;
  if (it.planItem) return BdViewer.sendToForge(it.planItem, PLAZA_ACTIVE_SHARE.title);
  switchWorkspace("forge");
  if (window.ForgeSim) {
    await window.ForgeSim.ensureInit();
    const goalEl = document.getElementById("fg-goal");
    if (goalEl) goalEl.value = `【${it.slot}】${it.name}（${it.base}，预算 ${it.budget}）：${it.craft_tip}`;
    await window.ForgeSim.loadPobItem(it.pob_item, Boolean(CURRENT_USER));
    window.ForgeSim.switchRightTab("bp");
  }
}

function askAiAboutPlazaItem(itemIdx) {
  hidePlazaItemTooltip();
  const it = _getPlazaStageItem(itemIdx);
  const st = PLAZA_ACTIVE_SHARE?.guide?.stages?.[PLAZA_STAGE_IDX];
  if (!it) return;
  switchWorkspace("chat");
  elInput.value = `我正在跑 ${PLAZA_ACTIVE_SHARE?.title || "广场构筑"}【${st?.title || ""}】，想入手这件装备：${it.name}（底材：${it.base}，物等 ${it.item_level}，核心词缀：${(it.explicits || []).join("；")}${it.budget ? `，参考预算 ${it.budget}` : ''}）。请按 1.0 做装铁律帮我分析：当前是直接市集买划算，还是自己买底材做划算？如果自做，最优分步做装蓝图与止损线是什么？`;
  elInput.focus();
}

async function loadPlazaStageIntoPobWorkbench(stageIdx) {
  hidePlazaItemTooltip();
  const st = PLAZA_ACTIVE_SHARE?.guide?.stages?.[stageIdx];
  if (!st || !st.pob2_code) return;
  try {
    const resp = await fetch("/api/pob/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: st.pob2_code }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "导入失败");
    if (typeof savePob2Profile === "function") savePob2Profile(data);
    else window.POB2_PROFILE = data;
    switchWorkspace("tree");
    const lvInp = document.getElementById("pob-calc-level");
    if (lvInp) lvInp.value = String(st.level || 90);
    const skInp = document.getElementById("pob-calc-skill-inp");
    if (skInp) skInp.value = st.skill_groups?.[0]?.gems?.[0]?.name || data.skills?.[0]?.gems?.[0]?.name || "";
    const applyOnceReady = () => {
      if (typeof TREE !== "undefined" && TREE.loaded) {
        if (typeof applyLoadedPob2ToTree === "function") applyLoadedPob2ToTree();
        if (typeof renderPobWorkbench === "function") renderPobWorkbench();
        if (typeof schedulePobLiveCalc === "function") schedulePobLiveCalc(true);
      } else {
        setTimeout(applyOnceReady, 150);
      }
    };
    setTimeout(applyOnceReady, 120);
  } catch (e) {
    alert("载入 PoB2 构筑失败：" + e.message);
  }
}

function copyPlazaStagePobCode(stageIdx) {
  const st = PLAZA_ACTIVE_SHARE?.guide?.stages?.[stageIdx];
  if (!st || !st.pob2_code) return;
  if (navigator.clipboard) {
    navigator.clipboard.writeText(st.pob2_code).then(
      () => alert(`已复制「${st.title}」完整 PoB2 构筑码（含装备+技能+天赋），可直接粘贴至 PoB2 或本站导入！`),
      () => window.prompt("复制本阶段完整 PoB2 构筑码：", st.pob2_code)
    );
  } else {
    window.prompt("复制本阶段完整 PoB2 构筑码：", st.pob2_code);
  }
}

let _SHARE_CTX = null;

function _extractSmartShareTitle(questionText, answerMd) {
  const md = String(answerMd || "").trim();
  const h1 = md.match(/^\s*#\s+(.+?)\s*#*\s*(?:\r?\n|$)/);
  if (h1 && h1[1]) {
    const clean = h1[1].replace(/`([^`]+)`/g, "$1").replace(/\*\*([^*]+)\*\*/g, "$1").trim();
    if (clean.length >= 4) return clean.slice(0, 80);
  }
  const q = String(questionText || "").trim();
  const bracket = q.match(/【([^】]{3,40})】/);
  if (bracket && bracket[1]) return bracket[1].trim() + " 构筑深度解析";
  const cleanedQ = q
    .replace(/`[^`]*`/g, "")
    .replace(/^请(?:调|帮我|按|为我|结合)[^，,：:]{0,28}[，,：:]\s*/g, "")
    .replace(/\s+/g, " ")
    .trim();
  return (cleanedQ || "我的流放之路2构筑方案").slice(0, 48);
}

function _initShareDialogFallback() {
  const dlg = document.getElementById("share-build-dialog");
  if (!dlg || dlg.dataset.fallbackInit === "1") return;
  dlg.dataset.fallbackInit = "1";
  const inp = document.getElementById("share-dlg-input");
  const cnt = document.getElementById("share-dlg-count");
  if (inp && cnt) {
    inp.addEventListener("input", () => {
      cnt.textContent = `${inp.value.length} / 100`;
    });
  }
  // Light-dismiss fallback for browsers without native dialog.closedBy (e.g. Safari)
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const isOutside = (e) => {
      const r = dlg.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    let pressedOutside = false;
    dlg.addEventListener("pointerdown", (e) => { pressedOutside = isOutside(e); });
    dlg.addEventListener("pointerup", (e) => { if (pressedOutside && isOutside(e)) dlg.close(); });
  }
}

function closeShareDialog() {
  const dlg = document.getElementById("share-build-dialog");
  if (dlg && dlg.open) dlg.close();
}

function copyShareDialogUrl() {
  const urlInp = document.getElementById("share-dlg-url");
  const btn = document.getElementById("share-dlg-copy-btn");
  const fullUrl = urlInp ? urlInp.value : "";
  if (!fullUrl) return;
  const done = () => {
    if (btn) {
      const old = btn.textContent;
      btn.textContent = "✓ 已复制";
      setTimeout(() => { btn.textContent = old; }, 1600);
    }
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(fullUrl).then(done).catch(() => {
      if (urlInp) { urlInp.select(); document.execCommand("copy"); done(); }
    });
  } else if (urlInp) {
    urlInp.select();
    document.execCommand("copy");
    done();
  }
}

async function shareAssistantReply(btn, questionText, answerMd) {
  if (!CURRENT_USER) { openAuthModal("login"); return; }
  const dlg = document.getElementById("share-build-dialog");
  if (!dlg || typeof dlg.showModal !== "function") return;
  _initShareDialogFallback();

  let buildHash = "";
  let clsName = "";
  let ascName = "";
  let treeNodes = 0;
  if (typeof TREE !== "undefined" && TREE.loaded && TREE.alloc && TREE.alloc.size > 1) {
    try {
      buildHash = "#build=" + treeB64Encode(JSON.stringify(treeBuildData()));
      clsName = TREE.classKey || "";
      ascName = TREE.ascKey || "";
      treeNodes = TREE.alloc.size;
    } catch (_) {}
  }

  _SHARE_CTX = {
    btn,
    questionText: questionText || "",
    answerMd: answerMd || "",
    buildHash,
    clsName,
    ascName,
  };

  const titleInp = document.getElementById("share-dlg-input");
  const cntEl = document.getElementById("share-dlg-count");
  const sumEl = document.getElementById("share-dlg-summary");
  const treeRow = document.getElementById("share-dlg-tree-row");
  const treeLbl = document.getElementById("share-dlg-tree-label");
  const treeChk = document.getElementById("share-dlg-include-tree");
  const errEl = document.getElementById("share-dlg-error");
  const formEl = document.getElementById("share-dlg-form");
  const resEl = document.getElementById("share-dlg-result");
  const subBtn = document.getElementById("share-dlg-submit");
  const hdrTitle = document.getElementById("share-dlg-title");

  const suggested = _extractSmartShareTitle(questionText, answerMd);
  if (titleInp) titleInp.value = suggested;
  if (cntEl) cntEl.textContent = `${suggested.length} / 100`;

  const chars = String(answerMd || "").replace(/\s+/g, "").length;
  const charLabel = chars >= 10000 ? `${(chars / 10000).toFixed(1)} 万字` : `${chars.toLocaleString()} 字`;
  const chips = [
    `<span class="p2l-share-chip">📝 AI 完整正文 · ${escHtml(charLabel)}</span>`,
    `<span class="p2l-share-chip">👤 作者 · ${escHtml(CURRENT_USER.username || "玩家")}</span>`,
  ];
  if (clsName) {
    chips.push(`<span class="p2l-share-chip">⚔️ ${escHtml(clsName)}${ascName ? " · " + escHtml(ascName) : ""}</span>`);
  }
  if (sumEl) sumEl.innerHTML = chips.join("");

  if (treeRow) {
    if (buildHash && treeNodes > 1) {
      treeRow.style.display = "flex";
      if (treeChk) treeChk.checked = true;
      if (treeLbl) treeLbl.textContent = `同时附带右侧交互式天赋树盘面（已点 ${treeNodes} 节点）`;
    } else {
      treeRow.style.display = "none";
    }
  }

  if (errEl) { errEl.style.display = "none"; errEl.textContent = ""; }
  if (formEl) formEl.style.display = "flex";
  if (resEl) resEl.style.display = "none";
  if (subBtn) { subBtn.disabled = false; subBtn.textContent = "确认发布并生成短链"; }
  if (hdrTitle) hdrTitle.textContent = "生成公开构筑分享短链";

  dlg.showModal();
  if (titleInp) {
    titleInp.focus();
    titleInp.select();
  }
}

async function submitShareDialog(event) {
  if (event) event.preventDefault();
  if (!_SHARE_CTX) return;
  const titleInp = document.getElementById("share-dlg-input");
  const errEl = document.getElementById("share-dlg-error");
  const subBtn = document.getElementById("share-dlg-submit");
  const treeChk = document.getElementById("share-dlg-include-tree");
  const title = (titleInp ? titleInp.value : "").trim();
  if (!title) {
    if (errEl) { errEl.textContent = "请先填写构筑分享标题"; errEl.style.display = "block"; }
    if (titleInp) titleInp.focus();
    return;
  }
  if (errEl) { errEl.style.display = "none"; errEl.textContent = ""; }
  if (subBtn) { subBtn.disabled = true; subBtn.textContent = "正在生成短链…"; }
  const includeTree = Boolean(_SHARE_CTX.buildHash && treeChk && treeChk.checked);

  try {
    const resp = await fetch("/api/shares", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title,
        question: _SHARE_CTX.questionText,
        answer_md: _SHARE_CTX.answerMd,
        class_name: includeTree ? _SHARE_CTX.clsName : "",
        ascendancy_name: includeTree ? _SHARE_CTX.ascName : "",
        build_hash: includeTree ? _SHARE_CTX.buildHash : "",
        is_public: true,
        confirmed: true,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "分享失败");
    const fullUrl = location.origin + data.share.url;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(fullUrl).catch(() => {});
    }
    if (_SHARE_CTX.btn) _SHARE_CTX.btn.textContent = "已分享 ✓";

    const formEl = document.getElementById("share-dlg-form");
    const resEl = document.getElementById("share-dlg-result");
    const urlInp = document.getElementById("share-dlg-url");
    const openLink = document.getElementById("share-dlg-open-link");
    const hdrTitle = document.getElementById("share-dlg-title");
    if (urlInp) urlInp.value = fullUrl;
    if (openLink) openLink.href = fullUrl;
    if (hdrTitle) hdrTitle.textContent = "分享短链已生成";
    if (formEl) formEl.style.display = "none";
    if (resEl) resEl.style.display = "flex";
    if (urlInp) urlInp.select();
  } catch (e) {
    if (errEl) { errEl.textContent = "分享失败：" + (e.message || e); errEl.style.display = "block"; }
    if (subBtn) { subBtn.disabled = false; subBtn.textContent = "重试生成短链"; }
  }
}

async function remixSharedBuild(shareId) {
  switchWorkspace("chat");
  try {
    const res = await fetch("/api/shares/" + encodeURIComponent(shareId)).then(r => r.json());
    if (!res.share) return;
    const s = res.share;
    elInput.value = `参考社区分享的 BD《${s.title}》（要点：${(s.answer_md || "").slice(0, 360)}…），请帮我做针对性优化或低预算降配方案：`;
    elInput.focus();
  } catch (_) {}
}
