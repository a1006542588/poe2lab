
const BUILTIN_PRESETS = {
  deepseek: {
    label: "DeepSeek",
    url: "https://api.deepseek.com/v1",
    model: "deepseek-v4-pro",
    models: ["deepseek-v4-pro", "deepseek-flash", "deepseek-chat", "deepseek-reasoner"],
  },
  qwen: {
    label: "通义千问",
    url: "https://dashscope.aliyuncs.com/compatible-mode/v1",
    model: "qwen-plus",
    models: ["qwen-plus", "qwen-max", "qwen-turbo", "qwen3-235b-a22b", "qwq-32b"],
  },
  silicon: {
    label: "硅基流动",
    url: "https://api.siliconflow.cn/v1",
    model: "deepseek-ai/DeepSeek-V3",
    models: [
      "deepseek-ai/DeepSeek-V3",
      "deepseek-ai/DeepSeek-R1",
      "Qwen/Qwen2.5-72B-Instruct",
      "Qwen/Qwen2.5-32B-Instruct",
    ],
  },
  openai: {
    label: "OpenAI",
    url: "https://api.openai.com/v1",
    model: "gpt-4o-mini",
    models: ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini", "gpt-4.1", "o3-mini"],
  },
};

/* ---- 服务商与 API Key 存储模型 ----
 * 每个服务商（内置或自定义）各占一个 Key 槽位：localStorage["poe2_provider_keys"] = {providerId: apiKey}
 * 自定义服务商定义存在 localStorage["poe2_custom_providers"]，当前选中项存在 localStorage["poe2_active_provider"]。
 * 只填了 Base URL、不属于任何服务商的手动配置，用 MANUAL_PROVIDER_ID 这个独立槽位。
 */
const MANUAL_PROVIDER_ID = "__manual__";
const LS_PROVIDER_KEYS = "poe2_provider_keys";
const LS_CUSTOM_PROVIDERS = "poe2_custom_providers";
const LS_ACTIVE_PROVIDER = "poe2_active_provider";

let CUSTOM_PROVIDERS = [];
let ACTIVE_PROVIDER = MANUAL_PROVIDER_ID;
let PE_EDITING_ID = "";     // 自定义服务商编辑器正在编辑的 id，空=新增
let CURRENT_MODEL_LIST = [...BUILTIN_PRESETS.deepseek.models];

const CONV_STORAGE_KEY = "poe2_conversations_v1";
let conversations = [];    // [{id, title, messages: [{role, content, toolTrace, toolSkills, routeInfo, expertTrace, passivePath}]}]
let activeConvId = "";
let chatHistory = [];
let isBusy = false;
let currentAbortController = null;
let currentRequestId = "";

const WELCOME_HTML = document.getElementById("welcome").outerHTML;
let UNIQUE_INDEX = [];     // [{name, slug, item_class}] sorted by name length desc
let UNIQUE_NAME_TO_SLUG = {};
let SKILL_INDEX = [];      // [{name, slug, category}] sorted by name length desc
let BASE_INDEX = [];       // [{name, slug, category}] sorted by name length desc
const SKILL_STOPWORDS = new Set([
  "闪电", "冻结", "感电", "击退", "献祭", "奉献", "完美", "招架", "触电",
  "瘫痪", "脆弱", "腐蚀", "衰弱", "分叉", "穿刺", "齐射", "过载", "忠诚",
  "冰川", "动量", "扩展", "康复", "机动", "残破", "绝望", "无常", "运势",
]);
let HOVER_KEYWORDS = {};   // alias -> {name, description}（仅关键词，技能详情走 openSkillDetail 按需拉取）
let CURRENT_DETAIL_ITEM = null;

const elUrl = null;
const elModel = null;
const elFastModel = null;
const elKey = null;
let CONCISE_MODE = localStorage.getItem("poe2_concise") !== "false";
const elInput = document.getElementById("chat-input");
const elScroll = document.getElementById("chat-scroll");
const elTooltip = document.getElementById("hover-tooltip");

let CURRENT_USER = null;
let SITE_INFO = { new_user_quota_cny: 5.0, enable_captcha: true, require_invite_code: false, allow_registration: true };
let CLOUD_MODELS = [];
let ACTIVE_MODEL_SLUG = localStorage.getItem("poe2_cloud_model_slug") || "";
let CURRENT_CAPTCHA_ID = "";
let CARRY_TREE_TO_AI = false;
let LAST_PROB_QUERY = null;

function collectTreeContextForAI() {
  if (!CARRY_TREE_TO_AI || typeof TREE === "undefined" || !TREE.loaded) return null;
  const ids = [...(TREE.alloc || []), ...(TREE.ascAlloc || [])];
  if (!ids.length) return null;
  const keystones = [];
  const notables = [];
  ids.forEach(id => {
    const n = TREE.nodes[id];
    if (!n || !n.n) return;
    if (n.kb) keystones.push(n.n);
    else if (n.nb) notables.push(n.n);
  });
  const anoints = [...(TREE.anointed || [])].map(id => (TREE.nodes[id] && TREE.nodes[id].n) || "").filter(Boolean);
  const lvInp = document.getElementById("pob-calc-level");
  const skInp = document.getElementById("pob-calc-skill-inp");
  return {
    class_name: TREE.classKey || "",
    ascendancy_name: TREE.ascKey || "",
    level: Number(lvInp?.value || window.POB2_PROFILE?.level || 90),
    selected_skill: (skInp?.value || "").trim(),
    allocated_count: Math.max(0, (TREE.alloc ? TREE.alloc.size : 0) - (TREE.startId ? 1 : 0)),
    allocated_ids: [...(TREE.alloc || [])].slice(0, 220),
    asc_allocated_ids: [...(TREE.ascAlloc || [])].slice(0, 40),
    anoint_id: TREE.anointId || "",
    keystones,
    notables,
    anoints,
  };
}

function updateCarryTreeChip() {
  const chip = document.getElementById("carry-tree-chip");
  if (!chip) return;
  const pts = (typeof TREE !== "undefined" && TREE.alloc)
    ? Math.max(0, TREE.alloc.size - (TREE.startId ? 1 : 0))
    : 0;
  chip.classList.toggle("active", CARRY_TREE_TO_AI);
  chip.textContent = CARRY_TREE_TO_AI
    ? `已携带天赋树 (${pts}点)`
    : (pts > 0 ? `携带右侧天赋树 (${pts}点)` : "携带右侧天赋树");
}

async function toggleCarryTree() {
  if (!CARRY_TREE_TO_AI && typeof ensureTreeLoaded === "function" && typeof TREE !== "undefined" && !TREE.loaded) {
    await ensureTreeLoaded();
  }
  CARRY_TREE_TO_AI = !CARRY_TREE_TO_AI;
  updateCarryTreeChip();
}

function openItemPasteModal(open) {
  const m = document.getElementById("item-paste-modal");
  if (m) m.classList.toggle("open", open);
}

async function previewParsedItem() {
  const raw = (document.getElementById("paste-item-text").value || "").trim();
  const box = document.getElementById("paste-item-preview");
  if (!raw) { box.style.display = "block"; box.innerHTML = '<span style="color:var(--danger)">请先粘贴装备文本</span>'; return; }
  box.style.display = "block";
  box.textContent = "解析中…";
  try {
    const res = await fetch("/api/tools/parse_item", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_text: raw }),
    }).then(r => r.json());
    if (res.error) { box.innerHTML = `<span style="color:var(--danger)">${escHtml(res.error)}</span>`; return; }
    const pool = res.craft_pool_summary || {};
    box.innerHTML = `
      <div><strong style="color:var(--gold-strong)">${escHtml(res.name || res.base_name || "未命名装备")}</strong>
        ${res.base_name && res.base_name !== res.name ? ` · ${escHtml(res.base_name)}` : ""}
        ${res.item_level ? ` · <span class="mono-num">物等 ${res.item_level}</span>` : ""}
        ${res.corrupted ? ' · <span style="color:var(--danger)">已腐化</span>' : ""}
      </div>
      ${pool.category ? `<div style="color:var(--muted);margin-top:4px">词缀部位：<b>${escHtml(fmtCatCn(pool.category))}</b> ｜ 估算已占：${pool.estimated_prefixes_used}前 / ${pool.estimated_suffixes_used}后（剩余空位约 ${pool.open_prefix_slots_est}前 / ${pool.open_suffix_slots_est}后）</div>` : ""}
      ${(res.explicit_mods || []).length ? `<div style="margin-top:6px;color:var(--mod-blue)">${res.explicit_mods.map(x => `<div>• ${escHtml(x)}</div>`).join("")}</div>` : ""}`;
  } catch (e) {
    box.innerHTML = `<span style="color:var(--danger)">解析失败：${escHtml(e.message)}</span>`;
  }
}

function sendParsedItemToAI() {
  const raw = (document.getElementById("paste-item-text").value || "").trim();
  if (!raw) return;
  openItemPasteModal(false);
  elInput.value = `请帮我诊断下面这件从 PoE2 游戏内复制的装备，先解析它的底材、物等和前后缀空位，再给出剩余可洗高价值词缀、精确概率以及最省通货的分步做装路线：\n\n${raw}`;
  sendChat();
}

function openToolboxModal(open) {
  const m = document.getElementById("toolbox-modal");
  if (!m) return;
  m.classList.toggle("open", open);
  if (open) {
    const src = document.getElementById("s-cat");
    const dst = document.getElementById("tb-prob-cat");
    if (src && dst && dst.options.length <= 1) {
      dst.innerHTML = "";
      Array.from(src.options).forEach(opt => {
        if (!opt.value) return;
        const o = document.createElement("option");
        o.value = opt.value;
        o.textContent = opt.textContent;
        dst.appendChild(o);
      });
    }
  }
}

function switchToolboxTab(tab) {
  document.getElementById("tb-tab-prob").classList.toggle("active", tab === "prob");
  document.getElementById("tb-tab-link").classList.toggle("active", tab === "link");
  document.getElementById("tb-pane-prob").style.display = tab === "prob" ? "block" : "none";
  document.getElementById("tb-pane-link").style.display = tab === "link" ? "block" : "none";
}

async function runFreeProbCalc() {
  const cat = document.getElementById("tb-prob-cat").value;
  const ilvl = Number(document.getElementById("tb-prob-ilvl").value || 82);
  const affix = document.getElementById("tb-prob-affix").value;
  const kws = (document.getElementById("tb-prob-kw").value || "").trim().split(/\s+/).filter(Boolean);
  const box = document.getElementById("tb-prob-result");
  if (!cat || !kws.length) { box.innerHTML = '<span style="color:var(--danger)">请选择装备部位并输入目标词缀关键词</span>'; return; }
  box.textContent = "计算中…";
  const res = await fetch("/api/tools/calc_prob", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ category: cat, target_keywords: kws, affix_type: affix || null, item_level: ilvl }),
  }).then(r => r.json());
  if (res.error) { box.innerHTML = `<span style="color:var(--danger)">${escHtml(res.error)}</span>`; return; }
  LAST_PROB_QUERY = { cat, ilvl, affix, kws: kws.join(" "), pct: res.combined_probability_pct };
  document.getElementById("tb-prob-ask-ai").style.display = "inline-flex";
  const pct = res.combined_probability_pct != null ? `${res.combined_probability_pct}%` : "0%";
  const avg = res.combined_probability_pct > 0 ? Math.ceil(100 / res.combined_probability_pct) : "—";
  box.innerHTML = `
    <div style="padding:10px 12px;background:var(--bg);border:1px solid var(--border);border-radius:8px;margin-bottom:8px">
      综合命中概率：<strong class="mono-num" style="color:var(--gold-strong);font-size:16px">${pct}</strong>
      <span style="margin-left:12px">期望尝试约 <strong class="mono-num">${avg}</strong> 次</span>
      <div style="font-size:11.5px;color:var(--muted);margin-top:4px">词缀池共 ${res.pool_mod_count || 0} 条，总权重 ${res.total_weight || 0}，命中权重 ${res.target_weight || 0}</div>
    </div>
    ${(res.targets || []).slice(0, 15).map(m => `<div style="padding:4px 0;border-bottom:1px solid var(--border-subtle)">[${escHtml(res.affix_type || affix)} · 物等 ${m.level ?? "-"} · 权重 ${m.weight} · ${m.probability_pct}%] <span style="color:var(--mod-blue)">${escHtml(m.text)}</span></div>`).join("")}`;
}

function askAiFromProbCalc() {
  if (!LAST_PROB_QUERY) return;
  openToolboxModal(false);
  elInput.value = `我想在物品等级 ${LAST_PROB_QUERY.ilvl} 的【${LAST_PROB_QUERY.cat}】上做出「${LAST_PROB_QUERY.kws}」（刚才沙盘算出的单次概率约 ${LAST_PROB_QUERY.pct}%），请结合 PoE2 的预兆、精华和常规工艺给我一套最省通货的做装路线。`;
  sendChat();
}

async function runFreeLinkCheck() {
  const main_skill = (document.getElementById("tb-link-main").value || "").trim();
  const support_gems = (document.getElementById("tb-link-sups").value || "").trim().split(/[\s,，、]+/).filter(Boolean);
  const box = document.getElementById("tb-link-result");
  if (!main_skill) { box.innerHTML = '<span style="color:var(--danger)">请输入主技能名称</span>'; return; }
  box.textContent = "核验中…";
  const res = await fetch("/api/tools/validate_links", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ main_skill, support_gems }),
  }).then(r => r.json());
  if (res.error) { box.innerHTML = `<span style="color:var(--danger)">${escHtml(res.error)}</span>`; return; }
  box.innerHTML = `
    <div style="margin-bottom:8px">主技能：<strong style="color:var(--gold-strong)">${escHtml(res.main_skill)}</strong>（全库合法可连辅助共 ${res.total_supported_by_pool} 颗${res.base_spirit_reservation ? ` · 基础精魂保留 ${res.base_spirit_reservation}` : ""}）</div>
    ${(res.checks || []).map(c => `<div style="padding:4px 0;color:${c.valid ? "var(--ok)" : "var(--danger)"}">${c.valid ? "✓" : "✕"} ${escHtml(c.input)} — ${escHtml(c.reason)}${c.matched_name && c.matched_name !== c.input ? ` (${escHtml(c.matched_name)})` : ""}</div>`).join("")}
    ${(res.recommended_supports || []).length ? `<div style="margin-top:8px;font-size:12px;color:var(--muted)">数据库热门推荐辅助：${res.recommended_supports.map(x => `<span class="tag-pill" style="margin:2px">${escHtml(x)}</span>`).join(" ")}</div>` : ""}`;
}

let LAST_INTEL_TAB = "rag";
let LAST_ATLAS_TAB = "uniques";
const INTEL_TABS = ["rag", "wiki", "builds", "logic"];
const ATLAS_DB_TABS = ["uniques", "mods", "bases", "craft", "skills", "asc", "anoint"];

function switchWorkspace(ws) {
  const valid = ["chat", "intel", "forge", "market", "atlas", "tree", "plaza"];
  const target = valid.includes(ws) ? ws : "chat";
  const apply = () => {
    document.body.setAttribute("data-ws", target);
    if (target !== "chat") document.body.classList.remove("drawer-open");
    valid.forEach(w => {
      const btn = document.getElementById("wstab-" + w);
      if (btn) btn.classList.toggle("active", w === target);
    });
    if (window.PoE2FX) requestAnimationFrame(() => window.PoE2FX.syncAllNavGlides());
  };
  if (window.PoE2FX) window.PoE2FX.playSound("tab");
  if (document.startViewTransition && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
    document.startViewTransition(apply);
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
  }
}

function openAtlasDrawer() {
  if (document.body.getAttribute("data-ws") === "chat") {
    document.body.classList.add("drawer-open");
  }
}

function closeAtlasDrawer() {
  document.body.classList.remove("drawer-open");
}

function sendTreeToAIChat() {
  CARRY_TREE_TO_AI = true;
  updateCarryTreeChip();
  switchWorkspace("chat");
  if (!elInput.value.trim()) {
    elInput.value = "我已携带当前天赋树盘面，请帮我体检这套天赋路线：有没有可省点的路径？或者再补最少多少点能拿到某个核心基石？";
  }
  elInput.focus();
}

let PLAZA_ACTIVE_SHARE = null;
let PLAZA_STAGE_IDX = 0;
let PLAZA_GUIDE_TAB = "gear";
let plazaRequest = 0;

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
  const q = (document.getElementById("plaza-q").value || "").trim();
  const sort = document.getElementById("plaza-sort").value || "latest";
  const box = document.getElementById("plaza-list");
  box.textContent = "加载中…";
  try {
    const res = await fetch(`/api/shares?q=${encodeURIComponent(q)}&sort=${encodeURIComponent(sort)}`).then(r => r.json());
    const items = res.items || [];
    if (!items.length) {
      box.innerHTML = '<div style="padding:24px;text-align:center;color:var(--muted)">广场暂时还没有公开分享，快去把你的精彩构筑点击「分享此方案」发布到广场吧！</div>';
      return;
    }
    // 分阶段指南优先；规划版不使用实测标记或推算预算。
    items.sort((a, b) => (b.has_staged_guide ? 1 : 0) - (a.has_staged_guide ? 1 : 0));
    box.innerHTML = items.map(s => {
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
              <span class="mono-num" style="font-size:11.5px;color:var(--muted)">作者 ${escHtml(s.author_name)} · 浏览 ${s.views}</span>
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
            <span class="mono-num" style="font-size:11px;color:var(--muted)">作者 ${escHtml(s.author_name)} · 浏览 ${s.views}</span>
          </div>
          <div style="font-size:12px;color:var(--muted);margin:6px 0 8px">${escHtml(s.excerpt || s.question)}…</div>
          <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
            ${s.class_name ? `<span class="tag-pill">${escHtml(s.class_name)}${s.ascendancy_name ? " · " + escHtml(s.ascendancy_name) : ""}</span>` : ""}
            ${s.has_build_tree ? '<span class="tag-pill">含交互天赋盘面</span>' : ""}
            <a class="btn" href="${escAttr(s.url)}" target="_blank" style="margin-left:auto;text-decoration:none;padding:4px 10px;font-size:12px">查看完整方案</a>
            <button class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px" onclick="remixSharedBuild('${escAttr(s.share_id)}')">基于此流派追问</button>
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

async function shareAssistantReply(btn, questionText, answerMd) {
  if (!CURRENT_USER) { openAuthModal("login"); return; }
  const defaultTitle = (questionText || "我的流放之路2构筑方案").slice(0, 32);
  const title = window.prompt("给这份公开分享的构筑方案起个标题（将同步展示在社区构筑广场）：", defaultTitle);
  if (!title || !title.trim()) return;
  let buildHash = "";
  let clsName = "";
  let ascName = "";
  if (typeof TREE !== "undefined" && TREE.loaded && TREE.alloc && TREE.alloc.size > 1) {
    try {
      buildHash = "#build=" + treeB64Encode(JSON.stringify(treeBuildData()));
      clsName = TREE.classKey || "";
      ascName = TREE.ascKey || "";
    } catch (_) {}
  }
  if (!confirm('确认将用户名、标题、提问、AI 回答及所附天赋树保存到服务器并公开展示？任何人都可以查看。')) return;
  btn.disabled = true;
  btn.textContent = "生成中…";
  try {
    const resp = await fetch("/api/shares", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: title.trim(),
        question: questionText || "",
        answer_md: answerMd || "",
        class_name: clsName,
        ascendancy_name: ascName,
        build_hash: buildHash,
        is_public: true, confirmed: true,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "分享失败");
    const fullUrl = location.origin + data.share.url;
    if (navigator.clipboard) navigator.clipboard.writeText(fullUrl).catch(() => {});
    btn.textContent = "已复制短链";
    window.prompt("公开分享短链已生成并复制，可直接发给好友或社区论坛：", fullUrl);
  } catch (e) {
    btn.textContent = "分享失败";
    alert("分享失败：" + e.message);
  } finally {
    btn.disabled = false;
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

function formatCny(val, digits = 4) {
  const n = Number(val || 0);
  return "¥" + (Number.isFinite(n) ? n.toFixed(digits) : "0.0000");
}

function renderAuthUI() {
  const guest = document.getElementById("acct-guest");
  const logged = document.getElementById("acct-logged");
  if (!guest || !logged) return;
  if (!CURRENT_USER) {
    guest.style.display = "flex";
    logged.style.display = "none";
    const ragAdm = document.getElementById("rag-admin-panel");
    if (ragAdm) ragAdm.style.display = "none";
    return;
  }
  guest.style.display = "none";
  logged.style.display = "flex";
  document.getElementById("acct-username").textContent = CURRENT_USER.username + (CURRENT_USER.role === "admin" ? " [管理员]" : "");
  const balEl = document.getElementById("acct-balance");
  balEl.textContent = formatCny(CURRENT_USER.balance_cny, 2);
  balEl.title = `精确余额：${formatCny(CURRENT_USER.balance_cny, 4)}（点击打开钱包与账单）`;
  balEl.classList.toggle("low", Number(CURRENT_USER.balance_cny || 0) < 0.2);
  const adm = document.getElementById("acct-admin-link");
  if (adm) adm.style.display = CURRENT_USER.role === "admin" ? "inline-flex" : "none";
  const ragAdm = document.getElementById("rag-admin-panel");
  if (ragAdm) ragAdm.style.display = CURRENT_USER.role === "admin" ? "block" : "none";
  if (window.PoE2FX) window.PoE2FX.updateOrbs({ balanceCny: CURRENT_USER.balance_cny });
}

function renderCloudModelsUI() {
  const sel = document.getElementById("cloud-model-sel");
  const tbody = document.getElementById("cloud-models-tbody");
  if (sel) {
    if (!CLOUD_MODELS.length) {
      sel.innerHTML = '<option value="">暂未配置模型</option>';
    } else {
      if (!CLOUD_MODELS.some(m => m.slug === ACTIVE_MODEL_SLUG)) {
        const def = CLOUD_MODELS.find(m => m.is_default) || CLOUD_MODELS[0];
        ACTIVE_MODEL_SLUG = def ? def.slug : "";
      }
      sel.innerHTML = CLOUD_MODELS.map(m =>
        `<option value="${escAttr(m.slug)}">${escHtml(m.display_name)}</option>`
      ).join("");
      sel.value = ACTIVE_MODEL_SLUG;
    }
  }
  const activeObj = CLOUD_MODELS.find(m => m.slug === ACTIVE_MODEL_SLUG);
  const badge = document.getElementById("model-badge");
  if (badge) {
    badge.textContent = activeObj
      ? `${activeObj.display_name} · ¥${activeObj.input_price_cny_per_1m}/¥${activeObj.output_price_cny_per_1m}`
      : "";
  }
  if (tbody) {
    if (!CLOUD_MODELS.length) {
      tbody.innerHTML = '<tr><td colspan="5" style="color:var(--muted)">管理员暂未启用任何模型</td></tr>';
    } else {
      tbody.innerHTML = CLOUD_MODELS.map(m => `
        <tr>
          <td><strong>${escHtml(m.display_name || "MidCode")}</strong><div style="font-size:11px;color:var(--dim)">${escHtml(m.description || "MidCode 专属流放之路 2 推理引擎")}</div></td>
          <td class="mono-num">¥${Number(m.input_price_cny_per_1m).toFixed(2)}</td>
          <td class="mono-num">¥${Number(m.cached_input_price_cny_per_1m).toFixed(2)}</td>
          <td class="mono-num">¥${Number(m.output_price_cny_per_1m).toFixed(2)}</td>
          <td>${m.configured ? '<span class="badge-ok">可用</span>' : '<span style="color:var(--danger)">待配密钥</span>'}</td>
        </tr>
      `).join("");
    }
  }
}

function onCloudModelChange() {
  const sel = document.getElementById("cloud-model-sel");
  if (!sel) return;
  ACTIVE_MODEL_SLUG = sel.value;
  localStorage.setItem("poe2_cloud_model_slug", ACTIVE_MODEL_SLUG);
  renderCloudModelsUI();
}

function openAuthModal(mode = "login") {
  document.getElementById("auth-error").textContent = "";
  document.getElementById("auth-modal").classList.add("open");
  switchAuthMode(mode);
}

function closeAuthModal() {
  document.getElementById("auth-modal").classList.remove("open");
}

function switchAuthMode(mode) {
  const isReg = mode === "register";
  document.getElementById("auth-tab-login").classList.toggle("active", !isReg);
  document.getElementById("auth-tab-register").classList.toggle("active", isReg);
  document.getElementById("auth-login-form").style.display = isReg ? "none" : "block";
  document.getElementById("auth-register-form").style.display = isReg ? "block" : "none";
  document.getElementById("auth-error").textContent = "";
  if (isReg) {
    const tip = document.getElementById("reg-bonus-tip");
    if (tip) tip.textContent = `新用户注册即赠 ¥${Number(SITE_INFO.new_user_quota_cny || 5).toFixed(2)} 体验额度，私人对话和设置保存在当前浏览器。`;
    const invLbl = document.getElementById("reg-invite-label");
    if (invLbl) invLbl.textContent = SITE_INFO.require_invite_code ? "邀请码（必填）" : "邀请码（选填）";
    const needEmail = !!SITE_INFO.require_email_verification;
    const emailLbl = document.getElementById("reg-email-label");
    const emailInp = document.getElementById("reg-email");
    const emailCodeWrap = document.getElementById("reg-email-code-wrap");
    const capLbl = document.getElementById("reg-captcha-label");
    if (emailLbl) emailLbl.textContent = needEmail ? "电子邮箱（必填，用于接收 6 位验证码）" : "邮箱（选填）";
    if (emailInp) emailInp.placeholder = needEmail ? "请输入真实邮箱（支持 QQ / 163 / Gmail 等）" : "选填，便于找回或登录";
    if (emailCodeWrap) emailCodeWrap.style.display = needEmail ? "block" : "none";
    if (capLbl) capLbl.textContent = needEmail ? "图形验证码（发送邮箱验证码前必填，点击刷新）" : "算术验证码（点击图片刷新）";
    const capWrap = document.getElementById("reg-captcha-wrap");
    if (capWrap) capWrap.style.display = SITE_INFO.enable_captcha ? "block" : "none";
    if (SITE_INFO.enable_captcha) refreshCaptcha();
  }
}

let _EMAIL_CODE_TIMER = null;
function startEmailCodeCooldown(seconds) {
  const btn = document.getElementById("reg-send-code-btn");
  if (!btn) return;
  if (_EMAIL_CODE_TIMER) clearInterval(_EMAIL_CODE_TIMER);
  let left = Math.max(1, Number(seconds || 60));
  btn.disabled = true;
  btn.textContent = `${left}s 后重发`;
  _EMAIL_CODE_TIMER = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      clearInterval(_EMAIL_CODE_TIMER);
      _EMAIL_CODE_TIMER = null;
      btn.disabled = false;
      btn.textContent = "重新发送";
    } else {
      btn.textContent = `${left}s 后重发`;
    }
  }, 1000);
}

async function sendRegEmailCode() {
  const errEl = document.getElementById("auth-error");
  const tipEl = document.getElementById("reg-email-code-tip");
  const email = document.getElementById("reg-email").value.trim();
  const captcha_answer = document.getElementById("reg-captcha-ans").value.trim();
  if (!email || !email.includes("@")) {
    errEl.textContent = "请先填写有效的电子邮箱地址";
    return;
  }
  if (SITE_INFO.enable_captcha && !captcha_answer) {
    errEl.textContent = "请先输入上方图形验证码结果，再发送邮箱验证码";
    return;
  }
  errEl.textContent = "";
  if (tipEl) tipEl.textContent = "";
  const btn = document.getElementById("reg-send-code-btn");
  btn.disabled = true;
  btn.textContent = "发送中…";
  try {
    const resp = await fetch("/api/auth/send-email-code", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email,
        captcha_id: CURRENT_CAPTCHA_ID,
        captcha_answer,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      errEl.textContent = data.detail || "发送验证码失败";
      btn.disabled = false;
      btn.textContent = "发送验证码";
      if (SITE_INFO.enable_captcha) refreshCaptcha();
      return;
    }
    if (tipEl) tipEl.textContent = data.message || "验证码已发送，请查收邮箱（含垃圾箱）";
    startEmailCodeCooldown(data.cooldown_seconds || SITE_INFO.email_code_cooldown_seconds || 60);
  } catch (e) {
    errEl.textContent = "网络错误：" + e.message;
    btn.disabled = false;
    btn.textContent = "发送验证码";
  }
}

async function refreshCaptcha() {
  try {
    const res = await fetch("/api/auth/captcha").then(r => r.json());
    CURRENT_CAPTCHA_ID = res.captcha_id || "";
    if (typeof res.require_email_verification === "boolean") {
      SITE_INFO.require_email_verification = res.require_email_verification;
    }
    const box = document.getElementById("reg-captcha-svg");
    if (box) box.innerHTML = res.svg || "";
  } catch (_) {}
}

async function submitLogin() {
  const errEl = document.getElementById("auth-error");
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value;
  if (!username || !password) { errEl.textContent = "请输入用户名和密码"; return; }
  errEl.textContent = "";
  const btn = document.getElementById("login-submit-btn");
  btn.disabled = true;
  try {
    const resp = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await resp.json();
    if (!resp.ok) { errEl.textContent = data.detail || "登录失败"; return; }
    location.reload();
  } catch (e) {
    errEl.textContent = "网络错误：" + e.message;
  } finally {
    btn.disabled = false;
  }
}

async function submitRegister() {
  const errEl = document.getElementById("auth-error");
  const username = document.getElementById("reg-username").value.trim();
  const email = document.getElementById("reg-email").value.trim();
  const email_code = (document.getElementById("reg-email-code")?.value || "").trim();
  const password = document.getElementById("reg-password").value;
  const invite_code = document.getElementById("reg-invite").value.trim();
  const captcha_answer = document.getElementById("reg-captcha-ans").value.trim();
  if (!username || !password) { errEl.textContent = "请填写用户名和密码"; return; }
  if (SITE_INFO.require_email_verification) {
    if (!email || !email.includes("@")) { errEl.textContent = "请填写有效的电子邮箱"; return; }
    if (!/^\d{6}$/.test(email_code)) { errEl.textContent = "请先发送并填写 6 位邮箱验证码"; return; }
  }
  errEl.textContent = "";
  const btn = document.getElementById("reg-submit-btn");
  btn.disabled = true;
  try {
    const resp = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username,
        email: email || null,
        email_code,
        password,
        invite_code,
        captcha_id: CURRENT_CAPTCHA_ID,
        captcha_answer,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      errEl.textContent = data.detail || "注册失败";
      if (!SITE_INFO.require_email_verification && SITE_INFO.enable_captcha) refreshCaptcha();
      return;
    }
    location.reload();
  } catch (e) {
    errEl.textContent = "网络错误：" + e.message;
  } finally {
    btn.disabled = false;
  }
}

async function doLogout() {
  if (isBusy) stopChat();
  const response = await fetch('/api/auth/logout', {method:'POST'});
  if (response.ok) location.reload();
}

async function openWalletModal(open) {
  const modal = document.getElementById("wallet-modal");
  modal.classList.toggle("open", open);
  if (!open) return;
  if (!CURRENT_USER) { openAuthModal("login"); return; }
  document.getElementById("redeem-msg").textContent = "";
  document.getElementById("pw-msg").textContent = "";
  await loadWalletData();
}

async function loadWalletData() {
  try {
    const resp = await fetch("/api/user/wallet");
    if (!resp.ok) return;
    const data = await resp.json();
    document.getElementById("w-balance").textContent = formatCny(data.balance_cny, 4);
    document.getElementById("w-spent").textContent = formatCny(data.total_spent_cny, 4);
    document.getElementById("w-reqs").textContent = String(data.total_requests || 0);
    if (CURRENT_USER) {
      CURRENT_USER.balance_cny = data.balance_cny;
      renderAuthUI();
    }
    const typeMap = { register_bonus: "注册赠额", chat_cost: "智能对话消费", redeem_code: "卡密充值", admin_adjust: "管理员调额" };
    const lBody = document.getElementById("w-ledger-body");
    lBody.innerHTML = (data.ledger || []).length
      ? data.ledger.map(x => `
          <tr>
            <td class="mono-num" style="white-space:nowrap">${escHtml((x.created_at || "").slice(0, 19).replace("T", " "))}</td>
            <td>${escHtml(typeMap[x.entry_type] || x.entry_type)}</td>
            <td class="mono-num" style="color:${x.delta_cny >= 0 ? "var(--ok)" : "var(--danger)"}">${x.delta_cny >= 0 ? "+" : ""}${formatCny(x.delta_cny, 4)}</td>
            <td class="mono-num">${formatCny(x.balance_after_cny, 4)}</td>
            <td style="color:var(--muted)">${escHtml(x.note || "")}</td>
          </tr>`).join("")
      : '<tr><td colspan="5" style="color:var(--muted)">暂无余额变动记录</td></tr>';
    const modeMap = { single: "单智能体", auto: "智能路由", multi: "四专家", craft_blueprint: "做装蓝图", craft_advisor: "做装军师", craft_ocr: "截图识别" };
    const stMap = { ok: "成功", cancelled: "已中止", error: "失败" };
    const uBody = document.getElementById("w-usage-body");
    uBody.innerHTML = (data.usage_logs || []).length
      ? data.usage_logs.map(u => `
          <tr>
            <td class="mono-num" style="white-space:nowrap">${escHtml((u.created_at || "").slice(0, 19).replace("T", " "))}</td>
            <td>${escHtml(u.model_display_name || "MidCode")} / ${escHtml(modeMap[u.mode] || u.mode)}</td>
            <td class="mono-num">${u.prompt_tokens} / ${u.cached_tokens} / ${u.completion_tokens}</td>
            <td class="mono-num" style="color:var(--gold-strong)">${formatCny(u.cost_cny, 4)}</td>
            <td>${escHtml(stMap[u.status] || u.status)}</td>
          </tr>`).join("")
      : '<tr><td colspan="5" style="color:var(--muted)">暂无智能对话消耗记录</td></tr>';
  } catch (_) {}
}

async function submitRedeemCode() {
  const input = document.getElementById("redeem-code-input");
  const msg = document.getElementById("redeem-msg");
  const code = input.value.trim();
  if (!code) { msg.innerHTML = '<span style="color:var(--danger)">请输入兑换码</span>'; return; }
  const btn = document.getElementById("redeem-btn");
  btn.disabled = true;
  msg.textContent = "核销中…";
  try {
    const resp = await fetch("/api/user/redeem", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      msg.innerHTML = `<span style="color:var(--danger)">${escHtml(data.detail || "兑换失败")}</span>`;
    } else {
      input.value = "";
      msg.innerHTML = `<span class="badge-ok">✓ 兑换成功！增加 ${formatCny(data.added_cny, 2)}，当前余额 ${formatCny(data.balance_cny, 4)}</span>`;
      await loadWalletData();
    }
  } catch (e) {
    msg.innerHTML = `<span style="color:var(--danger)">网络错误：${escHtml(e.message)}</span>`;
  } finally {
    btn.disabled = false;
  }
}

async function submitChangePassword() {
  const old_password = document.getElementById("pw-old").value;
  const new_password = document.getElementById("pw-new").value;
  const msg = document.getElementById("pw-msg");
  if (!old_password || new_password.length < 6) {
    msg.innerHTML = '<span style="color:var(--danger)">请输入原密码及至少 6 位新密码</span>';
    return;
  }
  const resp = await fetch("/api/auth/password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ old_password, new_password }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    msg.innerHTML = `<span style="color:var(--danger)">${escHtml(data.detail || "修改失败")}</span>`;
  } else {
    document.getElementById("pw-old").value = "";
    document.getElementById("pw-new").value = "";
    msg.innerHTML = '<span class="badge-ok">✓ 密码已更新</span>';
  }
}

function escHtml(s) {
  return String(s ?? "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;");
}
function escAttr(s) {
  return escHtml(s).replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function renderModelSelect(models, currentVal) {
  const sel = document.getElementById("cfg-model-select");
  if (!sel) return;
  const list = [...new Set([...(models || []), ...(currentVal ? [currentVal] : [])])].filter(Boolean);
  CURRENT_MODEL_LIST = list;
  sel.innerHTML = list.map(m => `<option value="${escAttr(m)}">${escHtml(m)}</option>`).join("") +
    `<option value="__custom__">自定义输入…</option>`;
  sel.value = list.includes(currentVal) ? currentVal : "__custom__";
}

function onModelSelectChange() {
  const sel = document.getElementById("cfg-model-select");
  if (sel.value === "__custom__") {
    elModel.focus();
    elModel.select();
    return;
  }
  elModel.value = sel.value;
  saveCfg();
}

/* ==================== 服务商 / API Key 归属 ==================== */
function normalizeUrl(u) {
  return String(u || "").trim().replace(/\/+$/, "").toLowerCase();
}

function loadCustomProviders() {
  try {
    const raw = localStorage.getItem(LS_CUSTOM_PROVIDERS);
    const arr = raw ? JSON.parse(raw) : [];
    CUSTOM_PROVIDERS = Array.isArray(arr)
      ? arr
          .filter(p => p && typeof p.id === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(p.id))
          .map(p => ({
            id: p.id,
            label: String(p.label || p.id),
            url: String(p.url || ""),
            model: String(p.model || ""),
            models: Array.isArray(p.models) ? p.models.map(String).filter(Boolean) : [],
          }))
      : [];
  } catch (_) {
    CUSTOM_PROVIDERS = [];
  }
  return CUSTOM_PROVIDERS;
}

function persistCustomProviders() {
  try {
    localStorage.setItem(LS_CUSTOM_PROVIDERS, JSON.stringify(CUSTOM_PROVIDERS));
  } catch (_) {}
}

function providerList() {
  const out = Object.entries(BUILTIN_PRESETS).map(([id, p]) => ({
    id, label: p.label, url: p.url, model: p.model, models: p.models || [], custom: false,
  }));
  loadCustomProviders().forEach(p => out.push({ ...p, custom: true }));
  return out;
}

function getProvider(id) {
  if (!id) return null;
  return providerList().find(p => p.id === id) || null;
}

function providerByUrl(url) {
  const u = normalizeUrl(url);
  if (!u) return null;
  return providerList().find(p => p.url && normalizeUrl(p.url) === u) || null;
}

function loadProviderKeys() {
  try {
    const v = JSON.parse(localStorage.getItem(LS_PROVIDER_KEYS) || "{}");
    return (v && typeof v === "object" && !Array.isArray(v)) ? v : {};
  } catch (_) {
    return {};
  }
}

function saveProviderKeys(map) {
  try {
    localStorage.setItem(LS_PROVIDER_KEYS, JSON.stringify(map));
  } catch (_) {}
}

function keyFor(id) {
  const map = loadProviderKeys();
  return typeof map[id] === "string" ? map[id] : "";
}

function setKeyFor(id, key) {
  const map = loadProviderKeys();
  const val = String(key || "").trim();
  if (val) map[id] = val;
  else delete map[id];
  saveProviderKeys(map);
}

/* 把输入框里当前的 Key 写回「它所属的服务商」槽位 */
function storeActiveKey() {
  setKeyFor(ACTIVE_PROVIDER, elKey.value);
}

function activeProviderInfo() {
  return getProvider(ACTIVE_PROVIDER) || {
    id: MANUAL_PROVIDER_ID, label: "手动配置", url: "", model: "", models: [], custom: true,
  };
}

function renderProviderChips() {
  const box = document.getElementById("provider-chips");
  if (!box) return;
  const keys = loadProviderKeys();
  const html = providerList().map(p => {
    const active = p.id === ACTIVE_PROVIDER;
    const hasKey = !!(keys[p.id] || "").trim();
    const cls = "btn provider-chip" + (active ? " chip-active" : "") + (hasKey ? " has-key" : "");
    const tip = `${p.label} · ${p.url || "未设置 Base URL"} · ${hasKey ? "已保存 Key" : "未保存 Key"}`;
    const main = `<button class="${cls}" onclick="applyProvider('${p.id}')" title="${escAttr(tip)}">` +
      `${escHtml(p.label)}<span class="chip-dot"></span></button>`;
    if (!p.custom) return main;
    const pen = `<svg class="ic" viewBox="0 0 24 24"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4z"/></svg>`;
    const cross = `<svg class="ic" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`;
    return `<span class="chip-wrap">${main}` +
      `<button class="btn btn-icon chip-mini" onclick="editProvider('${p.id}')" title="编辑该服务商">${pen}</button>` +
      `<button class="btn btn-icon chip-mini" onclick="deleteProvider('${p.id}')" title="删除该服务商">${cross}</button></span>`;
  }).join("");
  const manualHasKey = !!(keys[MANUAL_PROVIDER_ID] || "").trim();
  const manualCls = "btn provider-chip" +
    (ACTIVE_PROVIDER === MANUAL_PROVIDER_ID ? " chip-active" : "") +
    (manualHasKey ? " has-key" : "");
  const manualChip = `<button class="${manualCls}" onclick="applyProvider('${MANUAL_PROVIDER_ID}')" ` +
    `title="直接使用手填的 Base URL，Key 单独记一份，不与其他服务商串用">手动 URL<span class="chip-dot"></span></button>`;
  box.innerHTML = html + manualChip +
    `<button class="btn btn-gold-outline" onclick="openProviderEditor()">＋ 自定义服务商</button>`;
  updateProviderLabels();
}

function updateProviderLabels() {
  const p = activeProviderInfo();
  const lb = document.getElementById("cfg-key-label");
  if (lb) lb.textContent = `API Key（当前服务商：${p.label}，仅保存在本地浏览器）`;
  if (elKey) elKey.placeholder = `sk-...（${p.label} 专用）`;
  const hint = document.getElementById("key-hint");
  if (hint) {
    if (keyFor(p.id).trim()) {
      hint.innerHTML = `<span class="badge-ok">✓ 已为「${escHtml(p.label)}」单独保存 Key</span>` +
        `，切换服务商时自动换成对应服务商的 Key。`;
    } else {
      hint.innerHTML = `「${escHtml(p.label)}」还没有单独的 Key —— 切换过来不会沿用其他服务商的 Key，` +
        `填好后会只记在这个服务商名下。`;
    }
  }
}

/* 切换服务商：先存下当前 Key，再载入目标服务商的 URL / 模型 / Key */
function applyProvider(id) {
  if (id !== MANUAL_PROVIDER_ID && !getProvider(id)) return;
  storeActiveKey();
  ACTIVE_PROVIDER = id;
  try { localStorage.setItem(LS_ACTIVE_PROVIDER, id); } catch (_) {}
  const p = activeProviderInfo();
  if (id !== MANUAL_PROVIDER_ID) {
    const models = (p.models && p.models.length) ? p.models : detectPresetModels(p.url);
    elUrl.value = p.url || "";
    // 自定义服务商没填默认模型时，退到模型列表第一个，避免把空模型名发出去
    if (p.model) elModel.value = p.model;
    else if (models.length) elModel.value = models[0];
    renderModelSelect(models, elModel.value);
    document.getElementById("models-status").textContent = "";
  }
  elKey.value = keyFor(id);
  saveCfg();
}

/* 手动改 Base URL：若正好等于某个服务商的地址，就切到那个服务商（连同它的 Key） */
function onBaseUrlInput() {
  const match = providerByUrl(elUrl.value);
  if (match && match.id !== ACTIVE_PROVIDER) {
    storeActiveKey();
    ACTIVE_PROVIDER = match.id;
    try { localStorage.setItem(LS_ACTIVE_PROVIDER, ACTIVE_PROVIDER); } catch (_) {}
    elKey.value = keyFor(ACTIVE_PROVIDER);
  }
  saveCfg();
}

/* ==================== 自定义服务商编辑器 ==================== */
function openProviderEditor(id) {
  PE_EDITING_ID = id || "";
  const p = id ? getProvider(id) : null;
  document.getElementById("pe-title").textContent = p ? `编辑服务商：${p.label}` : "添加自定义服务商";
  document.getElementById("pe-label").value = p ? p.label : "";
  document.getElementById("pe-url").value = p ? p.url : "";
  document.getElementById("pe-model").value = p ? (p.model || "") : "";
  document.getElementById("pe-models").value = p ? (p.models || []).join(", ") : "";
  document.getElementById("pe-key").value = p ? keyFor(p.id) : "";
  document.getElementById("pe-status").textContent = "";
  document.getElementById("pe-test-btn").disabled = false;
  document.getElementById("provider-editor").style.display = "block";
  document.getElementById("pe-label").focus();
}

function closeProviderEditor() {
  PE_EDITING_ID = "";
  document.getElementById("provider-editor").style.display = "none";
}

function genProviderId() {
  return "custom_" + Date.now().toString(36) + Math.random().toString(36).slice(2, 5);
}

function parseModelList(raw) {
  return String(raw || "").split(/[,，\n;；]/).map(s => s.trim()).filter(Boolean);
}

async function testProviderEditor() {
  const st = document.getElementById("pe-status");
  const btn = document.getElementById("pe-test-btn");
  const url = document.getElementById("pe-url").value.trim();
  const key = document.getElementById("pe-key").value.trim();
  const modelsInput = document.getElementById("pe-models");
  if (!url) { st.innerHTML = '<span style="color:var(--danger)">请先填写 Base URL</span>'; return; }
  btn.disabled = true;
  st.textContent = "正在连接接口…";
  try {
    const res = await fetch("/api/models", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base_url: url, api_key: key }),
    }).then(r => r.json());
    if (res.error) {
      st.innerHTML = `<span style="color:var(--danger)">${escHtml(res.error)}</span>`;
    } else if (res.models && res.models.length) {
      if (!parseModelList(modelsInput.value).length) modelsInput.value = res.models.slice(0, 12).join(", ");
      st.innerHTML = `<span class="badge-ok">✓ 连接成功，接口返回 ${res.models.length} 个模型</span>` +
        `（已填入前 12 个，可自行增删）`;
    } else {
      st.textContent = "连接成功，但接口未返回模型列表（可手动填模型名）。";
    }
  } catch (e) {
    st.innerHTML = `<span style="color:var(--danger)">连接失败：${escHtml(e.message)}</span>`;
  } finally {
    btn.disabled = false;
  }
}

function saveProviderEditor() {
  const st = document.getElementById("pe-status");
  const label = document.getElementById("pe-label").value.trim();
  const url = document.getElementById("pe-url").value.trim();
  const model = document.getElementById("pe-model").value.trim();
  const models = parseModelList(document.getElementById("pe-models").value);
  const key = document.getElementById("pe-key").value.trim();
  if (!label) { st.innerHTML = '<span style="color:var(--danger)">请填写服务商名称</span>'; return; }
  if (!url) { st.innerHTML = '<span style="color:var(--danger)">请填写 Base URL</span>'; return; }
  if (!/^https?:\/\//i.test(url)) {
    st.innerHTML = '<span style="color:var(--danger)">Base URL 需要以 http:// 或 https:// 开头</span>';
    return;
  }
  const editingId = PE_EDITING_ID;
  const dup = providerList().find(p => p.label === label && p.id !== editingId);
  if (dup) {
    st.innerHTML = `<span style="color:var(--danger)">已有同名服务商「${escHtml(dup.label)}」，换个名字吧</span>`;
    return;
  }
  loadCustomProviders();
  let id = editingId;
  if (editingId) {
    const idx = CUSTOM_PROVIDERS.findIndex(p => p.id === editingId);
    if (idx < 0) { st.innerHTML = '<span style="color:var(--danger)">这个服务商已经被删除了，请重新添加</span>'; return; }
    CUSTOM_PROVIDERS[idx] = { ...CUSTOM_PROVIDERS[idx], label, url, model, models };
  } else {
    id = genProviderId();
    CUSTOM_PROVIDERS.push({ id, label, url, model, models });
  }
  persistCustomProviders();
  if (key) setKeyFor(id, key);   // 留空 = 保留原有 Key
  closeProviderEditor();
  applyProvider(id);
}

function editProvider(id) {
  if (!getProvider(id)) return;
  openProviderEditor(id);
}

function deleteProvider(id) {
  const p = getProvider(id);
  if (!p) return;
  if (!confirm(`删除服务商「${p.label}」？它保存的 API Key 也会一并删除。`)) return;
  const wasActive = ACTIVE_PROVIDER === id;
  // 先清空输入框，避免切换服务商时把「待删除的 Key」又写回这个槽位
  if (wasActive) elKey.value = "";
  CUSTOM_PROVIDERS = loadCustomProviders().filter(x => x.id !== id);
  persistCustomProviders();
  setKeyFor(id, "");
  if (wasActive) {
    const next = providerList()[0];
    applyProvider(next ? next.id : MANUAL_PROVIDER_ID);
  } else {
    saveCfg();
  }
}

function detectPresetModels(url) {
  const raw = String(url || "").trim();
  if (!raw) return CURRENT_MODEL_LIST.length ? CURRENT_MODEL_LIST : BUILTIN_PRESETS.deepseek.models;
  let host = "";
  try { host = new URL(raw).hostname.toLowerCase(); } catch (_) { host = raw.toLowerCase(); }
  for (const p of providerList()) {
    if (!p.url) continue;
    let ph = "";
    try { ph = new URL(p.url).hostname.toLowerCase(); } catch (_) { continue; }
    if (ph && host.includes(ph)) return p.models && p.models.length ? p.models : CURRENT_MODEL_LIST;
  }
  return CURRENT_MODEL_LIST.length ? CURRENT_MODEL_LIST : BUILTIN_PRESETS.deepseek.models;
}

async function fetchRemoteModels() {
  const st = document.getElementById("models-status");
  const btn = document.getElementById("fetch-models-btn");
  btn.disabled = true;
  st.textContent = "正在从接口拉取可用模型列表…";
  try {
    const res = await fetch("/api/models", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base_url: elUrl.value.trim(), api_key: elKey.value.trim() }),
    }).then(r => r.json());
    if (res.error) {
      st.innerHTML = `<span style="color:var(--danger)">${escHtml(res.error)}</span>`;
    } else if (res.models && res.models.length) {
      renderModelSelect(res.models, elModel.value.trim() || res.models[0]);
      st.innerHTML = `<span class="badge-ok">✓ 已拉取 ${res.models.length} 个可用模型</span>`;
    } else {
      st.textContent = "接口未返回模型列表，可手动输入模型名。";
    }
  } catch (e) {
    st.innerHTML = `<span style="color:var(--danger)">拉取失败：${escHtml(e.message)}</span>`;
  } finally {
    btn.disabled = false;
  }
}

function updateConciseBtn() {
  const b = document.getElementById("concise-btn");
  if (!b) return;
  b.textContent = CONCISE_MODE ? "简洁" : "详细";
  b.classList.toggle("btn-gold-outline", CONCISE_MODE);
}
function toggleConcise() {
  CONCISE_MODE = !CONCISE_MODE;
  localStorage.setItem("poe2_concise", String(CONCISE_MODE));
  updateConciseBtn();
}

function saveCfg() {
  renderCloudModelsUI();
}
const RS_KEYS = [
  "context_window", "max_output_tokens", "request_timeout_sec",
  "temperature", "require_tool_first", "single_max_steps", "expert_max_steps",
  "limit_uniques", "limit_mods", "limit_bases", "limit_skills", "limit_rank_top_n",
  "limit_passives", "limit_anoints", "limit_keywords",
  "limit_mech_uniques", "limit_mech_mods", "limit_mech_skills",
];

function switchSettingsPane(pane) {
  ["api", "limits", "stats"].forEach(p => {
    document.getElementById("snav-" + p).classList.toggle("active", p === pane);
    document.getElementById("spane-" + p).classList.toggle("active", p === pane);
  });
}

async function loadRuntimeSettingsUI() {
  try {
    const res = await fetch("/api/settings").then(r => r.json());
    const s = {...res.settings, ...privatePrefs.settings};
    RS_KEYS.forEach(k => {
      const el = document.getElementById("rs-" + k);
      if (!el) return;
      if (el.type === "checkbox") el.checked = !!s[k];
      else el.value = s[k] ?? "";
    });
  } catch (_) {}
}

async function saveRuntimeSettingsUI() {
  if (!CURRENT_USER) { openSettings(false); openAuthModal("login"); return; }
  const payload = {};
  RS_KEYS.forEach(k => {
    const el = document.getElementById("rs-" + k);
    if (!el) return;
    if (el.type === "checkbox") { payload[k] = el.checked; return; }
    const raw = String(el.value ?? "").trim();
    if (raw === "") return;
    const num = Number(raw);
    if (Number.isFinite(num)) payload[k] = num;
  });
  const st = document.getElementById("rs-status");
  st.textContent = "保存中…";
  try {
    const resp = await fetch("/api/settings/validate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ settings: payload }),
    });
    const res = await resp.json();
    if (resp.ok && res.ok) {
      if (!await savePrefs({settings: res.settings})) { st.textContent = "本地保存失败"; return; }
      st.innerHTML = '<span class="badge-ok">✓ 已保存到本机</span>';
      setTimeout(() => openSettings(false), 350);
    } else {
      st.innerHTML = `<span style="color:var(--danger)">${escHtml(res.detail || res.error || "保存失败")}</span>`;
    }
  } catch (e) {
    st.innerHTML = `<span style="color:var(--danger)">${escHtml(e.message)}</span>`;
  }
}

async function resetRuntimeSettings() {
  if (!CURRENT_USER) { openSettings(false); openAuthModal("login"); return; }
  if (await savePrefs({settings: {}})) {
    await loadRuntimeSettingsUI();
    document.getElementById("rs-status").innerHTML = '<span class="badge-ok">✓ 已恢复默认参数</span>';
  }
}

function openSettings(open) {
  document.getElementById("settings-modal").classList.toggle("open", open);
  if (open) {
    document.getElementById("rs-status").textContent = "";
    loadRuntimeSettingsUI();
  }
}
function toggleKeyVis() {
  elKey.type = elKey.type === "password" ? "text" : "password";
}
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

let CRAFT_LIST = null;
async function ensureCraftingLoaded() {
  if (CRAFT_LIST !== null) { renderCrafting(); return; }
  const res = await fetch("/api/crafting").then(r => r.json());
  CRAFT_LIST = res.items || [];
  renderCrafting();
}
function renderCrafting() {
  if (!CRAFT_LIST) return;
  const kw = (document.getElementById("cr-kw").value || "").trim().toLowerCase();
  const cat = document.getElementById("cr-cat").value;
  const kws = kw ? kw.split(/\s+/).filter(Boolean) : [];
  const filtered = CRAFT_LIST.filter(c => {
    if (cat && c.category !== cat) return false;
    if (kws.length) {
      const hay = [c.name, c.name_en, c.category, c.restriction, c.summary_effect, ...(c.explicit_mods || []), c.description].join(" ").toLowerCase();
      if (!kws.every(k => hay.includes(k))) return false;
    }
    return true;
  });
  document.getElementById("cr-meta").textContent = `共 ${filtered.length} / ${CRAFT_LIST.length} 件常规工艺物品（含 27 种做装预兆与亵渎骨头）`;
  document.getElementById("cr-tbody").innerHTML = filtered.map(c => {
    const imgHtml = c.icon_web_path
      ? `<img src="${escAttr(c.icon_web_path)}" loading="lazy" alt="${escAttr(c.name)}" style="width:36px;height:36px;object-fit:contain;border-radius:6px;border:1px solid var(--border);background:var(--bg-deep);padding:3px;flex-shrink:0" />`
      : "";
    const detailLines = [...(c.explicit_mods || [])];
    if (c.description && !detailLines.includes(c.description)) detailLines.push(c.description);
    const detailHtml = detailLines.map(ln => `<div style="color:var(--mod-blue)">${escHtml(ln)}</div>`).join("") || `<div style="color:var(--muted)">${escHtml(c.summary_effect || "—")}</div>`;
    const sumHtml = c.summary_effect && !detailLines.join("").includes(c.summary_effect)
      ? `<div style="font-size:11.5px;color:var(--muted);margin-bottom:3px">${escHtml(c.summary_effect)}</div>`
      : "";
    return `<tr>
      <td>
        <div style="display:flex;align-items:center;gap:9px">
          ${imgHtml}
          <div style="min-width:0">
            <strong style="color:var(--gold-strong)">${escHtml(c.name)}</strong>
          </div>
        </div>
      </td>
      <td><span class="tag-pill">${escHtml(c.category || "")}</span></td>
      <td style="font-size:12px;color:var(--muted)">${escHtml(c.restriction || "—")}</td>
      <td>${sumHtml}${detailHtml}</td>
    </tr>`;
  }).join("");
}

async function init() {
  const [authData, cfg, hoverData] = await Promise.all([
    fetch("/api/auth/me").then(r => r.json()).catch(() => ({ authenticated: false })),
    fetch("/api/config").then(r => r.json()),
    fetch("/api/hover_data?scope=keywords").then(r => r.json()).catch(() => ({})),
  ]);

  CURRENT_USER = authData.authenticated ? authData.user : null;
  adoptOldBuilds();
  restoreSavedPob2Profile();
  if (authData.site) SITE_INFO = authData.site;
  renderAuthUI();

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
  document.getElementById("agent-mode").value = (savedMode === "multi" || savedMode === "single" || savedMode === "auto") ? savedMode : "auto";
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
  if (remixId) remixSharedBuild(remixId);
  else if (plazaGuideId) {
    switchWorkspace("plaza");
    setTimeout(() => openPlazaGuide(plazaGuideId), 120);
  }
  setInterval(updateCarryTreeChip, 1500);
}

let LAST_UPDATE_INFO = null;

async function checkAppUpdate(silent = false) {
  const btn = document.getElementById("upd-check-btn");
  const applyBtn = document.getElementById("upd-apply-btn");
  const badge = document.getElementById("upd-latest-badge");
  const st = document.getElementById("upd-status");
  const notes = document.getElementById("upd-notes");
  const pill = document.getElementById("update-pill-btn");

  if (!silent && btn) btn.disabled = true;
  if (!silent && st) st.textContent = "正在连接 GitHub 检查最新版本…";

  try {
    const info = await fetch("/api/update_check").then(r => r.json());
    LAST_UPDATE_INFO = info;
    if (!info.ok) {
      if (!silent && st) st.innerHTML = `<span style="color:var(--danger)">${escHtml(info.error || "检查失败")}</span>`;
      return;
    }
    document.getElementById("upd-cur-ver").textContent = "v" + info.current_version;
    if (info.has_update) {
      badge.innerHTML = `→ 最新 <strong style="color:var(--ok)">v${escHtml(info.latest_version)}</strong>`;
      applyBtn.style.display = "inline-flex";
      const sizeMb = info.asset_size ? `（约 ${(info.asset_size / 1048576).toFixed(1)} MB）` : "";
      st.innerHTML = `发现新版本 <strong>${escHtml(info.release_name)}</strong>${sizeMb}，点击「一键更新并重启」自动升级，或前往 <a href="${escAttr(info.release_url)}" target="_blank" style="color:var(--gold-strong)">GitHub Release</a>。`;
      if (info.release_notes) {
        notes.style.display = "block";
        notes.textContent = info.release_notes;
      }
      if (pill) {
        pill.style.display = "inline-flex";
        pill.textContent = `发现新版 v${info.latest_version} · 一键更新`;
      }
      if (silent && sessionStorage.getItem("poe2_later_ver") !== info.latest_version) {
        openUpdateAnnounceModal(info);
      }
    } else {
      badge.innerHTML = `<span class="badge-ok">已是最新（线上 v${escHtml(info.latest_version)}）</span>`;
      applyBtn.style.display = "none";
      notes.style.display = "none";
      if (!silent) st.innerHTML = `<span class="badge-ok">当前已是最新版本，无需更新。</span>`;
      if (pill) pill.style.display = "none";
    }
  } catch (e) {
    if (!silent && st) st.innerHTML = `<span style="color:var(--danger)">检查失败：${escHtml(e.message)}</span>`;
  } finally {
    if (!silent && btn) btn.disabled = false;
  }
}

function openUpdateAnnounceModal(info) {
  const modal = document.getElementById("update-announce-modal");
  if (!modal || !info) return;
  const verEl = document.getElementById("upd-ann-ver");
  const metaEl = document.getElementById("upd-ann-meta");
  const notesEl = document.getElementById("upd-ann-notes");
  if (verEl) verEl.textContent = `v${info.current_version} → v${info.latest_version}`;
  if (metaEl) {
    const sizeMb = info.asset_size ? ` · 约 ${(info.asset_size / 1048576).toFixed(1)} MB` : "";
    metaEl.innerHTML = `<strong>${escHtml(info.release_name || ("v" + info.latest_version))}</strong><span style="color:var(--muted)">${escHtml(sizeMb)}</span>`;
  }
  if (notesEl) {
    notesEl.textContent = (info.release_notes || "").trim() || "暂无详细更新日志，可点击下方「立即更新」或前往 GitHub Release 查看。";
  }
  modal.classList.add("open");
}

function dismissUpdateAnnounce() {
  const modal = document.getElementById("update-announce-modal");
  if (modal) modal.classList.remove("open");
  if (LAST_UPDATE_INFO && LAST_UPDATE_INFO.latest_version) {
    try { sessionStorage.setItem("poe2_later_ver", LAST_UPDATE_INFO.latest_version); } catch (e) {}
  }
}

function confirmUpdateNow() {
  const modal = document.getElementById("update-announce-modal");
  if (modal) modal.classList.remove("open");
  openSettings(true);
  switchSettingsPane("stats");
  applyAppUpdate();
}

async function createDesktopShortcut() {
  const btn = document.getElementById("shortcut-create-btn");
  const st = document.getElementById("shortcut-status");
  if (btn) btn.disabled = true;
  if (st) st.textContent = "正在识别系统并生成桌面启动图标…";
  try {
    const res = await fetch("/api/create_shortcut", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    }).then(r => r.json());
    if (res.ok) {
      if (st) st.innerHTML = `<span class="badge-ok">${escHtml(res.message || "已创建桌面图标")}</span><div class="mono-num" style="margin-top:4px;font-size:11px;color:var(--muted);word-break:break-all">${escHtml(res.path || "")}</div>`;
    } else {
      if (st) st.innerHTML = `<span style="color:var(--danger)">创建失败：${escHtml(res.error || "未知错误")}</span>`;
    }
  } catch (e) {
    if (st) st.innerHTML = `<span style="color:var(--danger)">创建失败：${escHtml(e.message)}</span>`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function applyAppUpdate() {
  const applyBtn = document.getElementById("upd-apply-btn");
  const checkBtn = document.getElementById("upd-check-btn");
  const st = document.getElementById("upd-status");
  const preserve = document.getElementById("upd-preserve").checked;

  applyBtn.disabled = true;
  checkBtn.disabled = true;
  st.textContent = "正在启动更新任务…";

  try {
    const startRes = await fetch("/api/update_apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        download_url: LAST_UPDATE_INFO ? LAST_UPDATE_INFO.download_url : "",
        preserve_user_files: preserve,
      }),
    }).then(r => r.json());

    if (!startRes.ok) {
      st.innerHTML = `<span style="color:var(--danger)">${escHtml(startRes.error || "启动更新失败")}</span>`;
      applyBtn.disabled = false;
      checkBtn.disabled = false;
      return;
    }

    const timer = setInterval(async () => {
      try {
        const s = await fetch("/api/update_status").then(r => r.json());
        if (s.status) st.textContent = s.status;
        if (s.error) {
          clearInterval(timer);
          st.innerHTML = `<span style="color:var(--danger)">更新失败：${escHtml(s.error)}</span>`;
          applyBtn.disabled = false;
          checkBtn.disabled = false;
          return;
        }
        if (s.done) {
          clearInterval(timer);
          st.innerHTML = `<span class="badge-ok">${escHtml(s.status || "更新完成，正在自动刷新页面…")}</span>`;
          // 等待后端热重启完成后自动刷新页面
          let retries = 0;
          const waitAlive = setInterval(async () => {
            retries++;
            try {
              const r = await fetch("/api/config", { cache: "no-store" });
              if (r.ok && retries >= 2) {
                clearInterval(waitAlive);
                location.reload();
              }
            } catch (_) {}
            if (retries > 25) {
              clearInterval(waitAlive);
              st.innerHTML = `<span class="badge-ok">更新已完成，请手动刷新页面。</span>`;
            }
          }, 800);
        }
      } catch (_) {
        // 服务正在重启瞬间可能短暂断连，继续等待恢复
      }
    }, 600);
  } catch (e) {
    st.innerHTML = `<span style="color:var(--danger)">更新请求异常：${escHtml(e.message)}</span>`;
    applyBtn.disabled = false;
    checkBtn.disabled = false;
  }
}

async function runBaseSearch() {
  const tbody = document.getElementById("b-tbody");
  const meta = document.getElementById("b-meta");
  meta.textContent = "查询底材中…";
  const res = await fetch("/api/search_bases", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      keywords: document.getElementById("b-kw").value,
      group: document.getElementById("b-group").value,
      category: document.getElementById("b-cat").value,
      sort_by: document.getElementById("b-sort").value,
      has_implicit: document.getElementById("b-imp").checked,
    }),
  }).then(r => r.json());
  meta.textContent = `共命中 ${res.matched_count} 件底材` + (res.truncated ? "（显示前 120 件，可进一步筛选部位或关键词）" : "");
  tbody.innerHTML = (res.items || []).map(b => {
    const propsHtml = (b.properties || []).map(p => `<div>${escHtml(p)}</div>`).join("") || '<span style="color:var(--dim)">—</span>';
    const dpsBadge = b.phys_dps ? `<div style="color:var(--gold-strong);font-family:var(--font-mono);font-size:11.5px">物理秒伤：${b.phys_dps}</div>` : "";
    const impList = [...(b.implicits || []), ...(b.explicits || []), ...(b.descriptions || [])];
    const impHtml = impList.length
      ? impList.map(line => `<div style="color:var(--mod-blue)">${escHtml(line)}</div>`).join("")
      : '<span style="color:var(--dim)">—</span>';
    const imgSrc = b.image_web_path || b.image_url || "";
    const imgHtml = imgSrc
      ? `<img src="${escAttr(imgSrc)}" loading="lazy" alt="${escAttr(b.name)}" style="width:42px;height:42px;object-fit:contain;border-radius:6px;border:1px solid var(--border);background:var(--bg-deep);padding:3px;flex-shrink:0" />`
      : "";
    return `<tr>
      <td>
        <div style="display:flex;align-items:center;gap:10px">
          ${imgHtml}
          <div style="min-width:0">
            <strong style="color:var(--text)">${escHtml(b.name)}</strong>
          </div>
        </div>
      </td>
      <td><span class="tag-pill">${escHtml(fmtCatCn(b.category || ""))}</span></td>
      <td class="mono-num">${b.req_level != null ? b.req_level : "—"}</td>
      <td>${dpsBadge}${propsHtml}</td>
      <td>${impHtml}</td>
    </tr>`;
  }).join("");
  if (document.getElementById("vaal-panel").style.display !== "none") loadVaalPanel();
}

function toggleVaalPanel() {
  const box = document.getElementById("vaal-panel");
  const btn = document.getElementById("vaal-toggle-btn");
  const open = box.style.display === "none";
  box.style.display = open ? "block" : "none";
  if (btn) btn.textContent = open ? "收起瓦尔腐化池 ▴" : "瓦尔腐化附魔池 ▾";
  if (open) loadVaalPanel();
}

async function loadVaalPanel() {
  const cat = document.getElementById("b-cat").value;
  const grp = document.getElementById("b-group").value;
  const titleEl = document.getElementById("vaal-panel-title");
  const bodyEl = document.getElementById("vaal-panel-body");
  titleEl.textContent = `瓦尔宝珠腐化附魔 · ${fmtCatCn(cat) || grp || "全部部位"}`;
  bodyEl.innerHTML = '<span style="color:var(--muted)">加载中…</span>';
  const res = await fetch("/api/search_vaal_enchants", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ category: cat, group: grp }),
  }).then(r => r.json());
  const items = res.items || [];
  if (!items.length) {
    bodyEl.innerHTML = '<span style="color:var(--muted)">该部位暂无瓦尔腐化附魔记录（如药剂/咒符/陷阱）。</span>';
    return;
  }
  titleEl.textContent = `瓦尔宝珠腐化附魔 · ${fmtCatCn(cat) || grp || "全部部位"}（${res.matched_count} 条）`;
  bodyEl.innerHTML = items.map(v => `
    <div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px;padding:4px 0;border-bottom:1px solid var(--border-subtle)">
      <div>
        ${!cat ? `<span class="tag-pill" style="margin-right:6px">${escHtml(v.category)}</span>` : ""}
        <span style="color:var(--mod-blue)">${escHtml(v.text)}</span>
      </div>
      <span class="mono-num" style="font-size:11px;color:var(--dim);flex-shrink:0">物等 ${v.level} · 权重 ${v.weight}</span>
    </div>
  `).join("");
}

