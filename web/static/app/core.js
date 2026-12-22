/* ==================== 全站统一区服记忆管理器 (window.PoE2Realm) ==================== */
(function initPoE2Realm() {
  const LS_REALM_KEY = "poe2lab_realm";
  const normalize = (r) => (r === "cn" || r === "cn_zh") ? "cn" : "global";

  function readStored() {
    try {
      const saved = localStorage.getItem(LS_REALM_KEY);
      if (saved === "cn" || saved === "global") return saved;
      const legacyMkt = localStorage.getItem("poe2_market_realm");
      if (legacyMkt === "cn") return "cn";
    } catch {}
    return "global";
  }

  let currentRealm = readStored();

  function syncTopbarUI(realm) {
    if (document.body) {
      document.body.dataset.realm = realm;
    }
    const seg = document.getElementById("topbar-realm-seg");
    if (!seg) return;
    seg.querySelectorAll("[data-realm]").forEach(btn => {
      const active = btn.dataset.realm === realm;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  const api = {
    KEY: LS_REALM_KEY,
    get() {
      try {
        const stored = localStorage.getItem(LS_REALM_KEY);
        if (stored === "cn" || stored === "global") {
          currentRealm = stored;
        }
      } catch {}
      return currentRealm;
    },
    set(realm, { silent = false } = {}) {
      const next = normalize(realm);
      const prev = currentRealm;
      currentRealm = next;
      try {
        localStorage.setItem(LS_REALM_KEY, next);
      } catch {}
      syncTopbarUI(next);
      if (!silent && prev !== next) {
        try {
          window.dispatchEvent(new CustomEvent("poe2lab:realm-changed", { detail: { realm: next, prev } }));
        } catch {}
      }
      return next;
    },
    syncUI() {
      syncTopbarUI(this.get());
    },
  };

  window.PoE2Realm = api;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => api.syncUI(), { once: true });
  } else {
    api.syncUI();
  }
})();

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
let CURRENT_QUOTA = null;
let SITE_INFO = {
  free_beta_mode: true,
  daily_free_ai_calls: 20,
  guest_daily_free_ai_calls: 3,
  new_user_quota_cny: 5.0,
  enable_captcha: true,
  require_invite_code: false,
  allow_registration: true,
};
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

function sendPastedItemToForge() {
  const raw = (document.getElementById("paste-item-text").value || "").trim();
  if (!raw) return;
  openItemPasteModal(false);
  if (typeof switchWorkspace === "function") switchWorkspace("craft");
  setTimeout(() => {
    const rawInp = document.getElementById("fg-bp-raw");
    if (rawInp) rawInp.value = raw;
    if (window.ForgeSim && typeof window.ForgeSim.importRawText === "function") {
      window.ForgeSim.importRawText(raw);
    }
  }, 120);
}

async function comparePastedItemWithBuild() {
  const raw = (document.getElementById("paste-item-text")?.value || "").trim();
  const box = document.getElementById("paste-item-preview");
  if (!box) return;
  if (!raw) {
    box.style.display = "block";
    box.innerHTML = '<span style="color:var(--danger)">请先在游戏内对装备按 Ctrl+C 复制后粘贴到上方文本框</span>';
    return;
  }
  box.style.display = "block";
  box.innerHTML = '<div style="color:var(--gold-strong)">正在调用 PoE2 1.0 计算引擎对比换装前后 DPS / EHP / 抗性…</div>';

  const d = window.POB2_PROFILE || null;
  const lvInp = document.getElementById("pob-calc-level");
  const skInp = document.getElementById("pob-calc-skill-inp");
  const slotSel = document.getElementById("paste-item-slot");
  const className = (typeof TREE !== "undefined" && TREE.loaded && TREE.classKey) ? TREE.classKey : (d?.class_name || "游侠");
  const ascName = (typeof TREE !== "undefined" && TREE.loaded) ? (TREE.ascKey || "") : (d?.ascendancy_name || "");
  const mainIds = (typeof TREE !== "undefined" && TREE.loaded) ? [...TREE.alloc].filter(id => id !== TREE.startId) : (d?.passives || []);
  const ascIds = (typeof TREE !== "undefined" && TREE.loaded) ? [...TREE.ascAlloc].filter(id => id !== TREE.ascStartId) : (d?.asc_passives || []);
  const anointId = (typeof TREE !== "undefined" && TREE.loaded) ? (TREE.anointId || "") : "";
  const level = Math.max(1, Math.min(100, Number(lvInp?.value || d?.level || 90)));
  const selectedSkill = (skInp?.value || "").trim();
  const combatCfg = typeof _buildPobCombatPayload === "function" ? _buildPobCombatPayload() : {};

  try {
    const resp = await fetch("/api/pob/compare_item", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        raw_item_text: raw,
        slot_override: slotSel?.value || "",
        class_name: className,
        ascendancy_name: ascName,
        level,
        main_node_ids: mainIds,
        asc_node_ids: ascIds,
        anoint_node_id: anointId,
        equipment: d?.equipment || [],
        jewels: d?.jewels || [],
        skills: d?.skills || [],
        selected_skill: selectedSkill,
        combat_config: combatCfg,
        realm: window.PoE2Realm
          ? (window.PoE2Realm.get() === "cn" ? "cn" : "intl")
          : (typeof MARKET_REALM !== "undefined" ? MARKET_REALM : "intl"),
      }),
    });
    const res = await resp.json();
    if (!resp.ok || !res.ok) {
      box.innerHTML = `<span style="color:var(--danger)">${escHtml(res.error || res.detail || "对比失败")}</span>`;
      return;
    }
    const dl = res.deltas || {};
    const it = res.parsed_item || {};
    const tr = res.trade_search || {};
    const fmtDelta = (v, unit = "", pct = null) => {
      const n = Number(v || 0);
      const cls = n > 0 ? "color:#65CA8A" : (n < 0 ? "color:#F87171" : "color:var(--muted)");
      const sign = n > 0 ? "+" : "";
      const pTxt = pct != null ? ` (${pct > 0 ? "+" : ""}${pct}%)` : "";
      return `<span class="mono-num" style="font-weight:700;${cls}">${sign}${Math.abs(n) >= 1000 ? n.toLocaleString() : n}${unit}${pTxt}</span>`;
    };
    const vColor = res.verdict_level === "upgrade" ? "#65CA8A" : (res.verdict_level === "downgrade" ? "#F87171" : "#FBD076");
    const replacedHtml = res.replaced_item
      ? `<span style="color:var(--muted)">替换原「${escHtml(res.replaced_item.slot)}」：<strong>${escHtml(res.replaced_item.name)}</strong></span>`
      : `<span style="color:var(--muted)">当前角色未导入「${escHtml(res.slot_label)}」，按空槽直接穿上计算（可先在「多流派参考」或「天赋构筑台」载入你的 PoB2 角色）</span>`;

    const modsHtml = (it.classified_mods || []).map(m => {
      const af = m.affix_type ? `<span class="affix-chip ${m.affix_type === "前缀" ? "pre" : "suf"}">${escHtml(m.affix_type)}</span>` : "";
      const tb = m.tier ? `<span class="tier-badge ${m.tier === 1 ? "tier-t1" : (m.tier === 2 ? "tier-t2" : "tier-low")}">T${m.tier}${m.tier_total ? "/" + m.tier_total : ""}</span>` : "";
      return `<div style="display:flex;align-items:center;gap:6px;margin:2px 0">${af}${tb}<span style="color:var(--mod-blue)">${escHtml(m.text)}</span></div>`;
    }).join("");

    const warnHtml = (res.warnings || []).length
      ? `<div style="margin-top:8px;padding:7px 10px;border-radius:6px;background:rgba(248,113,113,.1);border:1px solid rgba(248,113,113,.35);color:#FCA5A5;font-size:12px">${res.warnings.map(w => `<div>⚠ ${escHtml(w)}</div>`).join("")}</div>`
      : "";

    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px">
        <div>
          <strong style="font-size:14px;color:var(--gold-strong)">${escHtml(it.name || it.base_name)}</strong>
          ${it.base_name && it.base_name !== it.name ? ` <span style="color:var(--muted)">(${escHtml(it.base_name)})</span>` : ""}
          <span class="tag-pill" style="margin-left:6px">${escHtml(res.slot_label)}</span>
          <span class="tag-pill mono-num">物等 ${it.item_level || 82}</span>
          ${it.t1_count ? `<span class="tag-pill" style="color:#FBD076;border-color:rgba(251,208,118,.45)">${it.t1_count} 条 T1</span>` : ""}
        </div>
        <span style="font-size:12px;color:var(--muted)">对比技能：<strong>${escHtml(res.active_skill || "")}</strong></span>
      </div>
      <div style="font-size:12px;margin-bottom:8px">${replacedHtml}</div>
      <div style="padding:8px 11px;border-radius:8px;background:rgba(255,255,255,.03);border:1px solid ${vColor};color:${vColor};font-weight:700;font-size:13px;margin-bottom:10px">
        ${escHtml(res.verdict)}
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:7px;margin-bottom:10px">
        <div class="kpi-box" style="padding:8px 10px"><div class="kpi-label">总 DPS 变化</div><div>${fmtDelta(dl.dps, "", dl.dps_pct)}</div><div class="mono-num" style="font-size:11px;color:var(--dim)">${Math.round(res.before.offense.total_dps).toLocaleString()} → ${Math.round(res.after.offense.total_dps).toLocaleString()}</div></div>
        <div class="kpi-box" style="padding:8px 10px"><div class="kpi-label">有效生命 EHP</div><div>${fmtDelta(dl.ehp, "", dl.ehp_pct)}</div><div class="mono-num" style="font-size:11px;color:var(--dim)">${Math.round(res.before.defense.ehp).toLocaleString()} → ${Math.round(res.after.defense.ehp).toLocaleString()}</div></div>
        <div class="kpi-box" style="padding:8px 10px"><div class="kpi-label">生命 / 护盾 / 精魂</div><div style="font-size:12px">血 ${fmtDelta(dl.life)} · 盾 ${fmtDelta(dl.energy_shield)} · 精 ${fmtDelta(dl.spirit)}</div></div>
        <div class="kpi-box" style="padding:8px 10px"><div class="kpi-label">抗性变动</div><div style="font-size:12px">火 ${fmtDelta(dl.fire_res, "%")} 冰 ${fmtDelta(dl.cold_res, "%")} 电 ${fmtDelta(dl.light_res, "%")} 混 ${fmtDelta(dl.chaos_res, "%")}</div></div>
        <div class="kpi-box" style="padding:8px 10px"><div class="kpi-label">护甲 / 闪避 / 移速</div><div style="font-size:12px">甲 ${fmtDelta(dl.armour)} · 闪 ${fmtDelta(dl.evasion)} · 速 ${fmtDelta(dl.move_speed_pct, "%")}</div></div>
        <div class="kpi-box" style="padding:8px 10px"><div class="kpi-label">三维属性</div><div style="font-size:12px">力 ${fmtDelta(dl.str)} · 敏 ${fmtDelta(dl.dex)} · 智 ${fmtDelta(dl.int)}</div></div>
      </div>
      ${warnHtml}
      ${modsHtml ? `<div style="margin-top:8px"><div style="font-size:11.5px;color:var(--dim);margin-bottom:4px">1.0 词缀前后缀与 T 级鉴定：</div>${modsHtml}</div>` : ""}
      <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;padding-top:8px;border-top:1px solid var(--border)">
        <a class="btn btn-gold-outline" style="padding:4px 10px;font-size:12px;text-decoration:none" href="${escAttr(tr.intl_url || "https://www.pathofexile.com/trade2/search/poe2/")}" target="_blank" rel="noopener">🌐 国际服 Trade2 搜同底材 ↗</a>
        <button class="btn" style="padding:4px 10px;font-size:12px" onclick="navigator.clipboard?.writeText(${escAttr(JSON.stringify(tr.copy_name_cn || ""))}).catch(()=>{});window.open('https://poe.game.qq.com/trade2/search/poe2/','_blank','noopener')">🇨🇳 复制中文名去国服集市 ↗</button>
      </div>
    `;
  } catch (e) {
    box.innerHTML = `<span style="color:var(--danger)">对比计算失败：${escHtml(e.message)}</span>`;
  }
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
  const support_gems = (document.getElementById("tb-link-sups").value || "").trim()
    .split(/[,，、+＋]+|\s+(?![IV]+(?:[\s,，、+＋]|$))/i).map(s => s.trim()).filter(Boolean);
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
    ${res.repair ? `<div style="margin-top:10px;color:var(--gold-strong)">建议调整：${escHtml([res.main_skill, ...res.repair.replacement].join(" + "))}</div><div>${escHtml(res.repair.action)}</div>` : ""}
    ${(res.recommended_supports || []).length ? `<div style="margin-top:8px;font-size:12px;color:var(--muted)">图鉴推荐辅助：${res.recommended_supports.map(x => `<span class="tag-pill" style="margin:2px">${escHtml(x)}</span>`).join(" ")}</div>` : ""}`;
}

let LAST_INTEL_TAB = "rag";
let LAST_ATLAS_TAB = "uniques";
const INTEL_TABS = ["rag", "wiki", "builds", "logic"];
const ATLAS_DB_TABS = ["uniques", "mods", "bases", "craft", "skills", "asc", "anoint"];

const WORKSPACE_LABELS = {
  chat: "智能构筑师",
  intel: "智库星图",
  tree: "天赋构筑台",
  forge: "仿真做装台",
  market: "实时市价",
  atlas: "数据图鉴",
  plaza: "构筑广场",
  community: "社区分享",
  workshop: "实用工坊",
  wishes: "许愿池",
};
window.WORKSPACE_LABELS = WORKSPACE_LABELS;

function switchWorkspace(ws, subTab, opts) {
  const valid = ["chat", "intel", "forge", "market", "atlas", "tree", "plaza", "community", "workshop", "wishes"];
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
  } else if (target === "community" && window.PoE2Community && typeof window.PoE2Community.onEnter === "function") {
    window.PoE2Community.onEnter(subTab || null);
  } else if (target === "workshop" && window.PoE2Workshop) {
    PoE2Workshop.ensureInit(subTab || null);
  } else if (target === "wishes" && window.PoE2Wishlist?.onEnterWorkspace) {
    window.PoE2Wishlist.onEnterWorkspace(subTab || null);
  }
}

function openCommunityFromUrlIfNeeded() {
  try {
    const qs = new URLSearchParams(location.search);
    const code = (qs.get("community") || "").trim();
    const hashMatch = /^#community(?:[/:]([A-Za-z0-9_-]+))?$/i.exec(location.hash || "");
    const targetCode = code || (hashMatch && hashMatch[1]) || "";
    if (code || qs.get("ws") === "community" || hashMatch) {
      switchWorkspace("community", targetCode ? targetCode.toUpperCase() : null, { instant: true });
      return true;
    }
  } catch (_) {}
  return false;
}

function openDesktopHelper(opts) {
  switchWorkspace("workshop", "desktop", opts);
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
