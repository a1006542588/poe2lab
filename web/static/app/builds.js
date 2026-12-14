/* 分赛季流派参考 */
let META_BUILDS_LOADED = false;
let META_BUILDS_CATALOG = [];
let META_BUILDS_FACETS = null;
let META_BUILDS_MAP = {};
let SELECTED_BD_IDS = [];
const BD_FILTER_STATE = {
  season: "",
  budget: "",
  defense: "",
  onlyRound1: false,
};
const BD_SEASON_INFO = {
  "1.0": { name: "1.0 瓦尔克拉斯征服者", en: "Conquerors of Wraeclast", cls: "bd-s-10", order: 0 },
  "0.5.5": { name: "0.5.5 禁忌仪式", en: "Forbidden Rites · 1.0 前最新已实测天梯赛季（12.4 万角色）", cls: "bd-s-10", order: 1 },
  "0.5": { name: "0.5 奥杜尔秘符", en: "Runes of Aldur · 绑定符文 · 符文结界 · 十三合金", cls: "bd-s-05", order: 2 },
  "0.4": { name: "0.4 瓦尔命途", en: "Fate of the Vaal · 最后的德鲁伊 · 阿兹里瓦尔神庙", cls: "bd-s-04", order: 3 },
  "0.3": { name: "0.3 深渊崛起", en: "Rise of the Abyssals · 第三敕令 · 偏转与渎灵词缀", cls: "bd-s-03", order: 4 },
  "0.2": { name: "0.2 狩猎黎明", en: "Dawn of the Hunt · 女猎手 · 巫妖 · 奇塔弗匠师 · 战术家", cls: "bd-s-02", order: 5 },
};
const BD_DEF_CN_MAP = {
  "纯护盾/CI": "纯护盾（异灵之体）",
  "魔力 MoM": "魔力（心灵升华）",
};
const BD_QUERY_ALIASES = {
  "血法": "命源法师", "血法师": "命源法师", "时空": "塑时术师", "时空调度师": "塑时术师",
  "铁匠": "奇塔弗匠师", "白甲": "奇塔弗匠师", "古灵": "古灵使徒斗士", "cod": "躲闪时施放",
  "ci": "异灵之体", "mom": "心灵升华", "自爆": "幻梦者之掌", "毒弓": "追猎者", "电弓": "锐眼",
  "召唤": "魔侍", "图腾": "图腾", "战弩": "战弩", "冰法": "冰霜", "万兵": "万兵之主",
  "骑士": "断罪骁骑", "潜伏": "潜伏者", "刺客": "暗影大师", "先知": "神谕者", "狼人": "狼爪撕裂",
  "巨熊": "熔岩冲击", "陷阱": "破片陷阱", "冰弓": "冰霜射击", "武僧": "武圣",
};

function _fmtBdNum(n) {
  const v = Number(n || 0);
  if (v >= 1000000) return (v / 1000000).toFixed(2) + "百万";
  if (v >= 10000) return (v / 10000).toFixed(1) + "万";
  if (v >= 1000) return Math.round(v).toLocaleString();
  return v.toFixed(0);
}

async function ensureMetaBuildsLoaded() {
  if (META_BUILDS_LOADED && META_BUILDS_CATALOG.length) return;
  META_BUILDS_LOADED = true;
  await loadMetaBuildsView();
}

async function loadMetaBuildsView() {
  const root = document.getElementById("bd-cards-root");
  if (!META_BUILDS_CATALOG.length) {
    if (root) root.innerHTML = `<div style="color:var(--muted);font-size:13px;padding:16px">正在加载各赛季流派参考…</div>`;
    try {
      const data = await fetch("/api/market/meta_builds?limit=200").then(r => r.json());
      META_BUILDS_CATALOG = data.builds || [];
      META_BUILDS_FACETS = data.facets || {};
      META_BUILDS_MAP = {};
      META_BUILDS_CATALOG.forEach(b => {
        META_BUILDS_MAP[b.id] = b;
        b._searchBlob = [
          b.reference_type, b.guide_source?.author, b.bd_code, b.season, b.season_name, b.season_en, b.title, b.title_en,
          b.class_name, b.ascendancy, b.ascendancy_en, b.tier, b.budget_tier,
          b.defense_archetype, b.damage_type, b.archetype_tag, b.calc_analysis,
          b.deep_synergy?.core_loop, b.deep_synergy?.offense_math_why,
          b.deep_synergy?.defense_coupling_why, b.deep_synergy?.item_keystone_why,
          ...(b.deep_synergy?.anti_synergy_traps || []),
          ...(b.playstyle_tags || []), ...(b.core_skills || []), ...(b.key_supports || []),
          ...(b.key_uniques || []), ...(b.key_bases || []), ...(b.keystones || []),
          ...(b.ascendancy_nodes || []), ...(b.defense_layers || []), ...(b.creators || []),
          ...(b.why_it_works || []),
        ].filter(Boolean).join(" ").toLowerCase();
      });

      // Populate ascendancy dropdown with counts
      const selAsc = document.getElementById("bd-asc-sel");
      if (selAsc && selAsc.options.length <= 1 && (META_BUILDS_FACETS.ascendancies || []).length) {
        const counts = META_BUILDS_FACETS.ascendancy_counts || {};
        META_BUILDS_FACETS.ascendancies.forEach(a => {
          const opt = document.createElement("option");
          opt.value = a;
          opt.textContent = counts[a] ? `${a} (${counts[a]})` : a;
          selAsc.appendChild(opt);
        });
      }
      _syncSeasonTabCounts();
    } catch (e) {
      META_BUILDS_LOADED = false;
      if (root) root.innerHTML = `<div style="color:var(--danger);padding:12px">加载流派库失败：${escHtml(e.message)}</div>`;
      return;
    }
  }
  applyMetaBuildFilters();
}

function _syncSeasonTabCounts() {
  const byS = {};
  META_BUILDS_CATALOG.forEach(b => {
    const s = b.season || "0.5";
    byS[s] = (byS[s] || 0) + 1;
  });
  const setCnt = (id, n) => { const el = document.getElementById(id); if (el) el.textContent = String(n); };
  setCnt("bd-cnt-all", META_BUILDS_CATALOG.length);
  setCnt("bd-cnt-055", byS["0.5.5"] || 0);
  setCnt("bd-cnt-05", byS["0.5"] || 0);
  setCnt("bd-cnt-04", byS["0.4"] || 0);
  setCnt("bd-cnt-03", byS["0.3"] || 0);
  setCnt("bd-cnt-02", byS["0.2"] || 0);
  setCnt("bd-cnt-10", byS["1.0"] || 0);
}

function setBdSeason(code) {
  BD_FILTER_STATE.season = code || "";
  document.querySelectorAll("#bd-season-tabs .bd-season-tab").forEach(btn => {
    btn.classList.toggle("active", (btn.dataset.season || "") === BD_FILTER_STATE.season);
  });
  applyMetaBuildFilters();
}

function setBdBudget(bud) {
  BD_FILTER_STATE.budget = (BD_FILTER_STATE.budget === bud && bud) ? "" : (bud || "");
  document.querySelectorAll("#bd-quick-chips [data-bud]").forEach(btn => {
    btn.classList.toggle("active", (btn.dataset.bud || "") === BD_FILTER_STATE.budget);
  });
  applyMetaBuildFilters();
}

function setBdDefense(def) {
  BD_FILTER_STATE.defense = (BD_FILTER_STATE.defense === def && def) ? "" : (def || "");
  document.querySelectorAll("#bd-quick-chips [data-def]").forEach(btn => {
    btn.classList.toggle("active", (btn.dataset.def || "") === BD_FILTER_STATE.defense);
  });
  applyMetaBuildFilters();
}

function toggleBdRound1() {
  BD_FILTER_STATE.onlyRound1 = !BD_FILTER_STATE.onlyRound1;
  const chip = document.getElementById("bd-r1-chip");
  if (chip) chip.classList.toggle("active", BD_FILTER_STATE.onlyRound1);
  applyMetaBuildFilters();
}

function resetBdFilters() {
  BD_FILTER_STATE.season = "";
  BD_FILTER_STATE.budget = "";
  BD_FILTER_STATE.defense = "";
  BD_FILTER_STATE.onlyRound1 = false;
  const qEl = document.getElementById("bd-q-inp"); if (qEl) qEl.value = "";
  const aEl = document.getElementById("bd-asc-sel"); if (aEl) aEl.value = "";
  const sEl = document.getElementById("bd-sty-sel"); if (sEl) sEl.value = "";
  const oEl = document.getElementById("bd-sort-sel"); if (oEl) oEl.value = "season";
  document.querySelectorAll("#bd-season-tabs .bd-season-tab").forEach(btn => btn.classList.toggle("active", (btn.dataset.season || "") === ""));
  document.querySelectorAll("#bd-quick-chips [data-bud]").forEach(btn => btn.classList.toggle("active", (btn.dataset.bud || "") === ""));
  document.querySelectorAll("#bd-quick-chips [data-def]").forEach(btn => btn.classList.toggle("active", (btn.dataset.def || "") === ""));
  const chip = document.getElementById("bd-r1-chip"); if (chip) chip.classList.remove("active");
  applyMetaBuildFilters();
}

function renderBdRanking() {
  const r = META_BUILDS_FACETS?.ranking;
  if (!r?.top_classes?.length) return "";
  const skillBar = (r.top_skills || []).length
    ? `<div style="margin-top:8px;display:flex;align-items:center;gap:6px;flex-wrap:wrap"><span style="font-size:11.5px;color:var(--muted);font-weight:600">1.0 热门主技能：</span>${r.top_skills.map(sk => `<button type="button" class="btn" style="padding:2px 8px;font-size:11.5px" onclick="filterBdSkill('${escAttr(sk.name)}')">${escHtml(sk.name)} <b style="color:var(--gold-strong)">${Number(sk.pct).toFixed(0)}%</b></button>`).join("")}</div>`
    : "";
  return `<section class="bd-ranks">
    <div><strong>1.0 升华占比前十</strong> · ${escHtml(r.date)} · ${Number(r.total_characters).toLocaleString()} 个角色 · <a href="https://poe.ninja/poe2/builds/conquerorsofwraeclast" target="_blank" rel="noopener noreferrer">poe.ninja ↗</a></div>
    <div class="bd-rank-grid">${r.top_classes.map((v, i) => `<button type="button" title="${escAttr(v.class)}" onclick="filterBdRank(${i+1})"><span>${i+1}　${escHtml(v.name)}</span><b>${Number(v.pct).toFixed(1)}%</b></button>`).join("")}</div>
    ${skillBar}
    <div style="margin-top:6px;font-size:11.5px;color:var(--muted)">收录 poe.ninja 1.0 天梯 Lv.92–98 实装角色（完整装备 / 技能 / 天赋，支持一键载入天赋构筑台与做装台）与 Maxroll 分阶段开荒规划。</div>
    <div class="bd-tools"><button class="btn" onclick="BdViewer.importCode()">预览角色 PoB 码</button><button class="btn" onclick="BdViewer.local()">打开本地指南</button></div>
  </section>`;
}

function filterBdSkill(skillName) {
  resetBdFilters();
  const inp = document.getElementById("bd-q-inp");
  if (inp) inp.value = skillName || "";
  setBdSeason("1.0");
}

function filterBdRank(rank) {
  resetBdFilters();
  const choice = META_BUILDS_FACETS.ranking.top_classes[rank-1];
  document.getElementById("bd-q-inp").value = choice.name;
  setBdSeason("1.0");
}

function _renderSingleBdCard(b) {
  const preview = b.preview_counts || BD_PREVIEWS[b.id];
  const isNinjaLive = b.reference_type === "poe.ninja 天梯实装";
  const sel = SELECTED_BD_IDS.includes(b.id);
  const sInfo = BD_SEASON_INFO[b.season] || { name: b.season_name || b.season || "", cls: "bd-s-05" };
  const r1Label = b.bd_code ? String(b.bd_code).replace(/^BD-/i, "精编 ") : "";
  const r1Badge = r1Label
    ? `<span style="padding:1px 6px;border-radius:4px;background:rgba(217,164,91,.2);color:var(--gold-strong);font-size:10.5px;font-family:var(--font-mono);font-weight:700">${escHtml(r1Label)}</span>`
    : "";
  const pc = b.pob_calc || {};
  const dpsStr = pc.total_dps ? _fmtBdNum(pc.total_dps) : "—";
  const ehpStr = pc.ehp ? _fmtBdNum(pc.ehp) : "—";
  const pmhStr = pc.phys_max_hit ? _fmtBdNum(pc.phys_max_hit) : "—";
  let poolMain = "—", poolSub = "";
  if (pc.chaos_res >= 100 && pc.energy_shield > 0) {
    poolMain = `盾 ${Number(pc.energy_shield).toLocaleString()}`;
    poolSub = `异灵之体免疫混沌 · 抗${pc.fire_res}/${pc.cold_res}/${pc.light_res}`;
  } else if (pc.mana > 3000 && (b.defense_archetype || "").includes("MoM")) {
    poolMain = `蓝 ${Number(pc.mana).toLocaleString()}`;
    poolSub = `血 ${Number(pc.life || 0).toLocaleString()} · 心灵升华缓冲`;
  } else {
    poolMain = `血 ${Number(pc.life || 0).toLocaleString()}`;
    poolSub = pc.energy_shield > 200 ? `+盾 ${Number(pc.energy_shield).toLocaleString()} · 混${pc.chaos_res}%` : `混抗 ${pc.chaos_res ?? 0}% · 抗${pc.fire_res}/${pc.cold_res}/${pc.light_res}`;
  }
  let defMitMain = `暴 ${pc.crit_chance_pct ?? 0}%`, defMitSub = `${pc.crit_mult_pct ?? 200}% 暴伤`;
  if ((pc.block_chance_pct || 0) >= 20) {
    defMitSub = `格挡 ${pc.block_chance_pct}%/${pc.block_cap_pct || 50}%`;
  } else if ((pc.deflection_chance_pct || 0) >= 15) {
    defMitSub = `偏转 ${pc.deflection_chance_pct}% (-40%伤)`;
  } else if ((pc.armour || 0) >= 8000) {
    defMitSub = `护甲 ${_fmtBdNum(pc.armour)} (${pc.phys_dr_pct}%)`;
  }
  const pobStripHtml = pc.total_dps ? `
    <div class="bd-pob-strip" title="${escAttr(b.calc_analysis || '')}">
      <div class="bd-pob-cell">
        <span class="bd-pob-k">实算秒伤</span>
        <span class="bd-pob-v" style="color:var(--gold-strong)">${escHtml(dpsStr)}</span>
        <span class="bd-pob-sub">${escHtml(pc.skill_name || '')} 等级 ${pc.effective_level || 20}</span>
      </div>
      <div class="bd-pob-cell">
        <span class="bd-pob-k">核心承伤池</span>
        <span class="bd-pob-v" style="color:#7dd3fc">${escHtml(poolMain)}</span>
        <span class="bd-pob-sub">${escHtml(poolSub)}</span>
      </div>
      <div class="bd-pob-cell">
        <span class="bd-pob-k">有效生命</span>
        <span class="bd-pob-v" style="color:#86efac">${escHtml(ehpStr)}</span>
        <span class="bd-pob-sub">物承 ${escHtml(pmhStr)}</span>
      </div>
      <div class="bd-pob-cell">
        <span class="bd-pob-k">暴击 / 防御层</span>
        <span class="bd-pob-v" style="color:#fcd34d">${escHtml(defMitMain)}</span>
        <span class="bd-pob-sub">${escHtml(defMitSub)}</span>
      </div>
    </div>` : "";

  const tags = (b.playstyle_tags || []).slice(0, 3).map(t => `<span style="padding:1px 6px;border-radius:4px;background:rgba(255,255,255,.06);color:var(--muted);font-size:10.5px">${escHtml(t)}</span>`).join("");
  const defLabel = BD_DEF_CN_MAP[b.defense_archetype] || b.defense_archetype || "";
  const defPill = defLabel ? `<span style="padding:1px 6px;border-radius:4px;background:rgba(56,189,248,.12);color:#7dd3fc;font-size:10.5px">${escHtml(defLabel)}</span>` : "";
  const skills = (b.core_skills || []).slice(0, 5).map(s => `<span style="padding:1px 6px;border-radius:4px;background:rgba(84,225,214,.09);color:#7be3db;font-size:11px">${escHtml(s)}</span>`).join("");
  const uniques = (b.key_uniques || []).slice(0, 4).map(u => `<span style="padding:1px 6px;border-radius:4px;background:rgba(217,164,91,.1);color:#e6bc7c;font-size:11px">${escHtml(u)}</span>`).join("");
  const calcDetailHtml = b.calc_analysis
    ? `<div class="bd-calc-box">${escHtml(b.calc_analysis)}${(pc.applied_supports || []).length ? `<div style="margin-top:4px;color:#93c5fd">实算连接辅助：${pc.applied_supports.map(escHtml).join(" + ")}</div>` : ""}</div>`
    : "";
  const ds = b.deep_synergy || null;
  const deepSynHtml = ds ? `
    <div style="margin-top:8px;padding:8px 10px;border-radius:7px;background:rgba(217,164,91,.06);border:1px solid rgba(217,164,91,.24);font-size:11.5px;line-height:1.6;display:flex;flex-direction:column;gap:5px">
      <div style="font-weight:700;color:var(--gold-strong)">第一性原理 · 为什么这样搭配</div>
      <div><strong style="color:#7be3db">核心闭环：</strong><span style="color:var(--text)">${escHtml(ds.core_loop || "")}</span></div>
      <div><strong style="color:#fcd34d">乘区数学：</strong><span style="color:var(--muted)">${escHtml(ds.offense_math_why || "")}</span></div>
      <div><strong style="color:#7dd3fc">攻防同源：</strong><span style="color:var(--muted)">${escHtml(ds.defense_coupling_why || "")}</span></div>
      <div><strong style="color:#e6bc7c">核心件不可替代性：</strong><span style="color:var(--muted)">${escHtml(ds.item_keystone_why || "")}</span></div>
      ${(ds.upgrade_priority || []).length ? `<div><strong style="color:#86efac">升级边际收益顺序：</strong><ol style="margin:3px 0 0 16px;padding:0;color:var(--muted)">${ds.upgrade_priority.map(u => `<li>${escHtml(u)}</li>`).join("")}</ol></div>` : ""}
      ${(ds.anti_synergy_traps || []).length ? `<div style="padding:5px 7px;border-radius:5px;background:rgba(239,68,68,.09);border:1px solid rgba(239,68,68,.24);color:#fca5a5"><strong>反向搭配红线：</strong><ul style="margin:3px 0 0 15px;padding:0">${ds.anti_synergy_traps.map(t => `<li>${escHtml(t)}</li>`).join("")}</ul></div>` : ""}
    </div>` : "";
  const whyHtml = (b.why_it_works || []).map(w => `<li style="margin-bottom:4px">${escHtml(w)}</li>`).join("");
  const linksHtml = (b.skill_links_blueprint || []).length
    ? `<div style="margin-top:8px"><div style="font-size:11.5px;font-weight:600;color:#7be3db;margin-bottom:4px">已核验技能连法（${b.skill_links_blueprint.length} 组）</div>`
      + b.skill_links_blueprint.map(sg => `<div style="font-size:11.5px;color:var(--text);margin-bottom:3px"><span style="color:var(--muted)">[${escHtml(sg.slot)}]</span> <strong>${escHtml(sg.main_skill)}</strong>${(sg.support_gems || []).length ? " + " + sg.support_gems.map(escHtml).join(" + ") : ""}</div>`).join("")
      + `</div>`
    : "";
  const gearHtml = b.gear_blueprint && Object.keys(b.gear_blueprint).length
    ? `<div style="margin-top:8px"><div style="font-size:11.5px;font-weight:600;color:var(--gold-strong);margin-bottom:4px">分部位配装要点</div>`
      + Object.entries(b.gear_blueprint).map(([k, v]) => `<div style="font-size:11.5px;color:var(--muted);margin-bottom:2px"><strong style="color:var(--text)">${escHtml(k)}：</strong>${escHtml(v)}</div>`).join("")
      + `</div>`
    : "";
  const roadHtml = b.progression_roadmap && Object.keys(b.progression_roadmap).length
    ? `<div style="margin-top:7px;font-size:11.5px;color:var(--muted)"><strong style="color:var(--text)">养成路线：</strong>`
      + Object.entries(b.progression_roadmap).map(([k, v]) => `<span>[${escHtml(k)}] ${escHtml(v)}</span>`).join(" ｜ ")
      + `</div>`
    : "";
  const pitHtml = (b.common_ai_pitfalls || []).length
    ? `<div style="margin-top:8px;padding:6px 8px;border-radius:6px;background:rgba(239,68,68,.08);border:1px solid rgba(239,68,68,.22);font-size:11.5px;color:#fca5a5"><strong>避坑红线：</strong>${b.common_ai_pitfalls.map(escHtml).join("；")}</div>`
    : "";
  const budText = b.budget_min_d ? `${b.budget_tier} 约 ${b.budget_min_d} 神圣` : (b.budget_tier || "");
  const tierCnMap = { "S+": "顶级", "S": "一线", "A+": "强势", "A": "稳健", "B+": "潜力" };
  const tierDisp = tierCnMap[b.tier] || b.tier || "";

  return `
    <div class="bd-card ${sel ? "selected" : ""}">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
        <div style="min-width:0">
          <div style="display:flex;align-items:center;gap:5px;flex-wrap:wrap;margin-bottom:4px">
            <span class="bd-s-pill ${sInfo.cls}">${escHtml(sInfo.name)}</span>
            ${r1Badge}
            <span style="font-size:11.5px;font-weight:700;color:var(--gold)">${escHtml(b.ascendancy || b.class_name || "")}</span>
            <span style="font-size:11px;color:var(--muted)">${b.reference_type ? escHtml(b.reference_type) : escHtml(tierDisp+" · "+budText)}</span>
          </div>
          <div style="font-size:13.5px;font-weight:700;color:var(--text);line-height:1.35">${escHtml(b.title || "")}</div>
        </div>
        <button class="btn ${sel ? "btn-primary" : "btn-gold-outline"}" style="padding:3px 8px;font-size:11.5px;flex-shrink:0" onclick="toggleSelectBd('${escAttr(b.id)}')">${sel ? "✓ 已选" : "+ 对比"}</button>
      </div>
      ${b.ladder_stats ? `<div style="font-size:11.5px;color:#e8c783;background:rgba(217,164,91,.09);border:1px solid rgba(217,164,91,.24);border-radius:6px;padding:4px 8px;font-family:var(--font-mono)">${escHtml(b.ladder_stats)}</div>` : ""}
      ${preview ? BdViewer.strip(preview, isNinjaLive) : pobStripHtml}
      <div style="display:flex;gap:4px;flex-wrap:wrap">${defPill}${tags}</div>
      <div style="display:flex;gap:4px;flex-wrap:wrap">${skills}${uniques}</div>
      <details style="font-size:12px;color:var(--text);line-height:1.58">
        <summary style="cursor:pointer;color:var(--gold-strong);font-weight:600;user-select:none">${b.reference_type ? "展开清图、攻坚与配装解析" : "展开深度搭配解析（为什么这样搭）/ 引擎实算 / 配装蓝图"}</summary>
        ${calcDetailHtml}
        ${deepSynHtml}
        <ul style="margin:6px 0 0 16px;padding:0;color:var(--muted)">${whyHtml}</ul>
        ${linksHtml}
        ${gearHtml}
        ${b.reference_type ? `<div>${escHtml(b.craft_vs_buy_tips)}</div>` : ""}
        ${roadHtml}
        ${pitHtml}
      </details>
      ${preview ? `<button type="button" class="btn btn-primary bd-open" onclick="BdViewer.open('${escAttr(b.id)}')">${isNinjaLive ? "查看天梯实装 · 装备 / 技能 / 天赋" : "查看分阶段详卡 · 装备 / 做装 / 天赋"}</button>` : b.reference_type ? '<span class="bd-note">机制推演 · 暂无作者配装</span>' : ''}
      <div style="display:flex;gap:6px;margin-top:auto;padding-top:6px;border-top:1px solid var(--border);flex-wrap:wrap">
        <button class="btn btn-gold-outline" style="padding:4px 9px;font-size:11.5px;flex:1" onclick="askAiDeepDiveBd('${escAttr(b.id)}')">智能深度拆解</button>
        <button class="btn btn-gold-outline" style="padding:4px 9px;font-size:11.5px;flex:1" onclick="askAiComparePobWithBd('${escAttr(b.id)}')">对比我的角色</button>
      </div>
    </div>`;
}

function applyMetaBuildFilters() {
  const root = document.getElementById("bd-cards-root");
  const metaBar = document.getElementById("bd-meta-bar");
  const resetBtn = document.getElementById("bd-reset-btn");
  if (!root) return;

  const qRaw = (document.getElementById("bd-q-inp")?.value || "").trim().toLowerCase();
  const asc = document.getElementById("bd-asc-sel")?.value || "";
  const sty = document.getElementById("bd-sty-sel")?.value || "";
  const sortBy = document.getElementById("bd-sort-sel")?.value || "season";
  const { season, budget, defense, onlyRound1 } = BD_FILTER_STATE;

  const tokens = qRaw ? qRaw.replace(/[,，]+/g, " ").split(/\s+/).filter(Boolean) : [];
  const filtered = META_BUILDS_CATALOG.filter(b => {
    if (season && b.season !== season) return false;
    if (budget && b.budget_tier !== budget) return false;
    if (defense && b.defense_archetype !== defense) return false;
    if (onlyRound1 && !b.round1_featured) return false;
    if (asc && b.ascendancy !== asc) return false;
    if (sty && !(b.playstyle_tags || []).includes(sty)) return false;
    if (tokens.length) {
      const blob = b._searchBlob || "";
      for (const tk of tokens) {
        const mapped = BD_QUERY_ALIASES[tk];
        if (!blob.includes(tk) && !(mapped && blob.includes(mapped.toLowerCase()))) return false;
      }
    }
    return true;
  });

  const sorted = [...filtered].sort((a, b) => {
    const pa = a.pob_calc || {}, pb = b.pob_calc || {};
    if (sortBy === "dps") return (pb.total_dps || 0) - (pa.total_dps || 0);
    if (sortBy === "ehp") return (pb.ehp || 0) - (pa.ehp || 0);
    if (sortBy === "pmh") return (pb.phys_max_hit || 0) - (pa.phys_max_hit || 0);
    if (sortBy === "budget_asc") return (a.budget_min_d || 9999) - (b.budget_min_d || 9999) || (pb.total_dps || 0) - (pa.total_dps || 0);
    // default: season order -> round1 -> DPS desc
    const sa = (BD_SEASON_INFO[a.season]?.order ?? 9), sb = (BD_SEASON_INFO[b.season]?.order ?? 9);
    if (sa !== sb) return sa - sb;
    if (!!a.round1_featured !== !!b.round1_featured) return a.round1_featured ? -1 : 1;
    return (pb.total_dps || 0) - (pa.total_dps || 0);
  });

  const hasFilter = !!(qRaw || asc || sty || season || budget || defense || onlyRound1 || sortBy !== "season");
  if (resetBtn) resetBtn.className = hasFilter ? "btn btn-gold-outline" : "btn";

  if (metaBar) {
    metaBar.textContent = `收录 ${META_BUILDS_CATALOG.length} 套 · 当前 ${sorted.length} 套 · 数值排序仅供有估算的历史蓝图参考`;
  }

  const ranking = !season || season === "1.0" ? renderBdRanking() : "";
  if (!sorted.length) {
    root.innerHTML = ranking + `<div style="padding:24px;text-align:center">没有匹配的流派。请调整筛选条件或重置。</div>`;
    renderBdCompareBar();
    return;
  }

  // Group by season when viewing "全部赛季" in default season mode
  if (!season && sortBy === "season") {
    const seasonOrder = ["1.0", "0.5.5", "0.5", "0.4", "0.3", "0.2"];
    const sections = [];
    for (const sc of seasonOrder) {
      const group = sorted.filter(b => b.season === sc);
      if (!group.length) continue;
      const info = BD_SEASON_INFO[sc] || { name: sc, en: "" };
      sections.push(`
        <section class="bd-season-section">
          <div class="bd-season-hdr">
            <div class="bd-season-hdr-title">
              <span>${escHtml(info.name)}</span>
              <span class="bd-season-hdr-en">${escHtml(info.en)}</span>
            </div>
            <div style="display:flex;align-items:center;gap:8px">
              <span style="font-size:11.5px;color:var(--muted);font-family:var(--font-mono)">本赛季 ${group.length} 套</span>
              <button class="btn" style="padding:2px 8px;font-size:11px" onclick="setBdSeason('${escAttr(sc)}')">只看此赛季</button>
            </div>
          </div>
          <div class="bd-cards-grid">${group.map(_renderSingleBdCard).join("")}</div>
        </section>`);
    }
    root.innerHTML = ranking + sections.join("");
  } else {
    root.innerHTML = ranking + `<div class="bd-cards-grid">${sorted.map(_renderSingleBdCard).join("")}</div>`;
  }
  renderBdCompareBar();
}

function toggleSelectBd(id) {
  const idx = SELECTED_BD_IDS.indexOf(id);
  if (idx >= 0) {
    SELECTED_BD_IDS.splice(idx, 1);
  } else {
    if (SELECTED_BD_IDS.length >= 3) SELECTED_BD_IDS.shift();
    SELECTED_BD_IDS.push(id);
  }
  applyMetaBuildFilters();
}

function clearSelectedBds() {
  SELECTED_BD_IDS = [];
  applyMetaBuildFilters();
}

function renderBdCompareBar() {
  const bar = document.getElementById("bd-compare-bar");
  const tags = document.getElementById("bd-compare-tags");
  if (!bar || !tags) return;
  if (!SELECTED_BD_IDS.length) {
    bar.style.display = "none";
    return;
  }
  bar.style.display = "flex";
  tags.innerHTML = `<span style="color:var(--gold-strong);font-weight:600">已选对比 (${SELECTED_BD_IDS.length}/3)：</span>`
    + SELECTED_BD_IDS.map(id => {
      const b = META_BUILDS_MAP[id];
      const lbl = b ? `${b.bd_code ? b.bd_code + " " : ""}${b.ascendancy || b.class_name}·${(b.title || "").split("·").pop().trim().slice(0, 14)}` : id;
      return `<span style="padding:2px 8px;border-radius:999px;background:rgba(217,164,91,.16);color:var(--text)">${escHtml(lbl)}</span>`;
    }).join("");
}

function askAiCompareSelectedBds() {
  if (!SELECTED_BD_IDS.length) return;
  const labels = SELECTED_BD_IDS.map(id => {
    const b = META_BUILDS_MAP[id];
    return b ? `${b.bd_code || b.id}（${b.title}）` : id;
  });
  const prompt = `请使用 \`compare_meta_builds\` 深度横向对比以下 ${labels.length} 套 PoE2 参考 BD（无实测数据时请明确注明）：\n`
    + labels.map((x, i) => `${i + 1}. ${x}`).join("\n")
    + `\n\n请从「核心机制联动、开荒→成型→终局造价曲线、清图 vs 巅峰首领手感、防御层硬度、以及最容易踩的避坑红线」五个维度做结构化对比，并告诉我什么类型的玩家最适合选哪一套。`;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

function askAiDeepDiveBd(id) {
  const b = META_BUILDS_MAP[id];
  if (!b) return;
  const prompt = `请调 \`search_meta_builds\` 与本地 LLM-Wiki，为我深度讲解【${b.bd_code ? b.bd_code + " · " : ""}${b.title}】为什么这样搭配：请讲透它的核心技能连法、暗金与升华闭环、从开荒到毕业的换装与做装顺序，以及必须避开的坑。`;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

function askAiComparePobWithBd(id) {
  const b = META_BUILDS_MAP[id];
  if (!b) return;
  const d = window.POB2_PROFILE;
  const ctx = d ? _buildPobContextSummary(d) : "\n（当前尚未导入 PoB2，请直接按该参考 BD 的核心标准给出构筑评估与抄作业 Checklist）";
  const prompt = `请调 \`search_meta_builds\` 读取参考构筑【${b.bd_code ? b.bd_code + " · " : ""}${b.title}】，并与我当前导入的 PoB2 角色做全面对比参考：指出我现有构筑与该参考 BD 在升华/技能连法/核心暗金/防御层与造价上的异同，以及哪些高阶思路值得互相借鉴！${ctx}`;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

// ---------- Hybrid RAG v5.0 全量 14 源语义检索引擎 + 3D 向量星图 ----------
let RAG_LOADED = false;
let RAG_STATS_CACHE = null;
let RAG_SELECTED_TYPES = [];
let RAG_LAST_RESULTS = [];
let RAG3D = null;
let RAG3D_DATA = null;
let RAG3D_INSPECTED = null;
const RAG_COLOR_FALLBACK = {
  wiki: "#F5C469", meta_build: "#FF6B8B", rag_doc: "#FFA94D", skill: "#38BDF8",
  unique: "#E879F9", ascendancy: "#FACC15", passive: "#4ADE80", keyword: "#2DD4BF",
  mod_group: "#60A5FA", crafting: "#FB923C", base_item: "#94A3B8", anoint: "#A78BFA",
  vaal_enchant: "#F43F5E", market: "#34D399",
};

async function ensureRagLoaded() {
  const admEl = document.getElementById("rag-admin-panel");
  if (admEl) admEl.style.display = (CURRENT_USER && CURRENT_USER.role === "admin") ? "block" : "none";
  if (!RAG_LOADED) {
    RAG_LOADED = true;
    await Promise.all([loadRagStats(), loadRagDocsList(), ensureRag3dSpace()]);
    const inp = document.getElementById("rag-q-inp");
    if (inp && !inp.value.trim()) {
      inp.value = "法杖 +5 闪电法术技能等级 1阶 物等权重";
      await runRagSearch();
    }
  } else if (RAG3D && typeof RAG3D._resize === "function") {
    setTimeout(() => RAG3D._resize(), 40);
  }
}

async function ensureRag3dSpace(forceReload = false) {
  const host = document.getElementById("rag-3d-host");
  const stTxt = document.getElementById("rag3d-status-txt");
  if (!host || typeof window.Rag3DGalaxy !== "function") return;
  if (!RAG3D) {
    RAG3D = new window.Rag3DGalaxy(host, {
      onSelectChunk: (cid) => inspectRagChunk3d(cid),
      onAutoRotateChange: (flag) => {
        const b = document.getElementById("rag3d-btn-rot");
        if (b) b.classList.toggle("active", !!flag);
      },
    });
  }
  if (!RAG3D_DATA || forceReload) {
    if (stTxt) stTxt.textContent = "正在加载全量 256 维三维语义星图…";
    try {
      const t0 = performance.now();
      const vs = await fetch("/api/rag/vector_space").then(r => r.json());
      RAG3D_DATA = vs;
      RAG3D.setData(vs);
      const ms = Math.round(performance.now() - t0);
      if (stTxt) {
        stTxt.textContent = `三维语义星图就绪 · ${Number(vs.total || 0).toLocaleString()} 节点 × ${vs.dense_dims || 256} 维（${ms} 毫秒）`;
      }
      renderRagTypeChips();
    } catch (e) {
      if (stTxt) stTxt.textContent = "三维星图加载失败：" + e.message;
    }
  }
}

function setRag3dMode(mode) {
  ["galaxy", "semantic", "sphere"].forEach(m => {
    const b = document.getElementById("rag3d-m-" + m);
    if (b) b.classList.toggle("active", m === mode);
  });
  if (RAG3D) RAG3D.setMode(mode);
}

function toggleRag3dLabels() {
  if (!RAG3D) return;
  const next = !RAG3D.showLabels;
  RAG3D.setShowLabels(next);
  const b = document.getElementById("rag3d-btn-lbl");
  if (b) b.classList.toggle("active", next);
}

function toggleRag3dRotate() {
  if (!RAG3D) return;
  RAG3D.setAutoRotate(!RAG3D.autoRotate);
}

function resetRag3dCam() {
  if (RAG3D) RAG3D.resetCamera();
}

function clearRag3dFocus() {
  closeRag3dInspector();
  if (RAG3D) {
    RAG3D.clearSearchHighlight();
    RAG3D.setSelectedChunk(-1, []);
  }
}

function toggleRag3dFullscreen() {
  const sh = document.getElementById("rag-3d-shell");
  const btn = document.getElementById("rag3d-btn-fs");
  if (!sh) return;
  const isFs = sh.classList.toggle("fullscreen");
  if (btn) {
    btn.classList.toggle("active", isFs);
    btn.textContent = isFs ? "退出全屏" : "全屏星图";
  }
  const fsInp = document.getElementById("rag3d-fs-inp");
  const mainInp = document.getElementById("rag-q-inp");
  if (isFs && fsInp && mainInp) fsInp.value = mainInp.value;
  if (RAG3D) setTimeout(() => RAG3D._resize(), 30);
}

function runRagSearchFromFs() {
  const fsInp = document.getElementById("rag3d-fs-inp");
  const mainInp = document.getElementById("rag-q-inp");
  if (fsInp && mainInp) mainInp.value = fsInp.value;
  runRagSearch();
}

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    const sh = document.getElementById("rag-3d-shell");
    if (sh && sh.classList.contains("fullscreen")) toggleRag3dFullscreen();
  }
});

async function inspectRagChunk3d(chunkId) {
  const panel = document.getElementById("rag3d-inspector");
  const badge = document.getElementById("rag3d-ins-badge");
  const titleEl = document.getElementById("rag3d-ins-title");
  const metaEl = document.getElementById("rag3d-ins-meta");
  const bodyEl = document.getElementById("rag3d-ins-body");
  const nbrEl = document.getElementById("rag3d-ins-nbrs");
  if (!panel) return;
  panel.classList.add("open");
  if (titleEl) titleEl.textContent = `正在读取向量节点 #${chunkId} 及 256 维近邻…`;
  if (bodyEl) bodyEl.innerHTML = "";
  if (nbrEl) nbrEl.innerHTML = "";
  try {
    const det = await fetch(`/api/rag/chunk/${chunkId}?neighbors=8`).then(r => r.json());
    RAG3D_INSPECTED = det;
    const col = det.color || RAG_COLOR_FALLBACK[det.doc_type] || "#38BDF8";
    if (badge) {
      badge.textContent = `${det.doc_type_label || det.doc_type} · #${det.chunk_id}`;
      badge.style.color = col;
      badge.style.border = `1px solid ${col}`;
      badge.style.background = "rgba(10,14,22,.85)";
    }
    if (titleEl) titleEl.textContent = det.title || "";
    const pGal = det.pos?.galaxy || [0, 0, 0];
    if (metaEl) metaEl.textContent = `${det.section || ""} ｜ 三维坐标(${pGal[0].toFixed(2)}, ${pGal[1].toFixed(2)}, ${pGal[2].toFixed(2)})`;
    if (bodyEl) bodyEl.innerHTML = escHtml(det.content || "").replace(/\n/g, "<br>");
    const nbrs = det.neighbors || [];
    if (nbrEl) {
      nbrEl.innerHTML = nbrs.map(n => `
        <button class="rag3d-nbr-btn" onclick="inspectRagChunk3d(${n.chunk_id})">
          <span style="display:flex;align-items:center;gap:6px;min-width:0;overflow:hidden">
            <span style="width:7px;height:7px;border-radius:50%;background:${escAttr(n.color || "#38BDF8")};flex-shrink:0"></span>
            <span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escHtml(n.title || "")}</span>
          </span>
          <span class="mono-num" style="color:#7DD3FC;flex-shrink:0">${Number(n.cosine_sim || 0).toFixed(3)}</span>
        </button>
      `).join("");
    }
    if (RAG3D) RAG3D.setSelectedChunk(chunkId, nbrs);
  } catch (e) {
    if (titleEl) titleEl.textContent = "节点加载失败：" + e.message;
  }
}

function closeRag3dInspector() {
  const panel = document.getElementById("rag3d-inspector");
  if (panel) panel.classList.remove("open");
  RAG3D_INSPECTED = null;
  if (RAG3D) RAG3D.setSelectedChunk(-1, []);
}

function askAiFromRagInspector() {
  const det = RAG3D_INSPECTED;
  if (!det) return;
  const sh = document.getElementById("rag-3d-shell");
  if (sh && sh.classList.contains("fullscreen")) toggleRag3dFullscreen();
  const nbrNames = (det.neighbors || []).slice(0, 4).map(n => n.title).join("、");
  const prompt = `我在 3D 语义向量空间中定位到权威节点【${det.doc_type_label} · ${det.title}（${det.source_ref}）】，其在 256 维向量空间中的最近邻包括：${nbrNames || "无"}。请调 \`rag_search\` 结合该节点与这些关联节点，为我深度拆解它的 PoE2 实战机制、配装或做装策略。`;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

async function loadRagStats() {
  const strip = document.getElementById("rag-stats-strip");
  try {
    const st = await fetch("/api/rag/stats").then(r => r.json());
    RAG_STATS_CACHE = st;
    const totalCharsW = ((st.total_chars || 0) / 10000).toFixed(1);
    const srcCount = Object.keys(st.by_type || {}).length;
    if (strip) {
      strip.innerHTML = `
        <div><div style="font-size:11px;color:var(--dim)">知识块总数</div><div class="mono-num" style="font-size:16px;font-weight:700;color:var(--gold-strong)">${Number(st.total_chunks || 0).toLocaleString()}</div></div>
        <div><div style="font-size:11px;color:var(--dim)">语料总规模</div><div class="mono-num" style="font-size:16px;font-weight:700;color:var(--text)">${totalCharsW} 万字</div></div>
        <div><div style="font-size:11px;color:var(--dim)">覆盖数据源</div><div class="mono-num" style="font-size:16px;font-weight:700;color:#7be3db">${srcCount} 类全库</div></div>
        <div><div style="font-size:11px;color:var(--dim)">三路向量架构</div><div class="mono-num" style="font-size:12px;font-weight:600;color:var(--text)">词法 + ${(st.sparse_dims || 0).toLocaleString()}维稀疏 + ${st.dense_dims || 256}维语义</div></div>
        <div><div style="font-size:11px;color:var(--dim)">持久化体积 / 更新</div><div class="mono-num" style="font-size:11.5px;color:var(--muted)">${st.db_size_mb || 0} 兆 + ${st.vec_size_mb || 0} 兆<br>${escHtml((st.built_at || "").slice(5))}</div></div>
      `;
    }
    renderRagTypeChips();
  } catch (e) {
    if (strip) strip.innerHTML = `<div style="color:var(--danger);font-size:12px">加载语义库统计失败：${escHtml(e.message)}</div>`;
  }
}

function renderRagTypeChips() {
  const root = document.getElementById("rag-type-chips");
  if (!root || !RAG_STATS_CACHE) return;
  const byType = RAG_STATS_CACHE.by_type || {};
  const labels = RAG_STATS_CACHE.doc_type_labels || {};
  const colorMap = {};
  (RAG3D_DATA?.types || []).forEach(t => { colorMap[t.key] = t.color; });
  const allActive = RAG_SELECTED_TYPES.length === 0;
  const chipStyle = (act) => act
    ? "display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid var(--gold);background:rgba(217,164,91,.2);color:var(--gold-strong);font-weight:600"
    : "display:inline-flex;align-items:center;gap:5px;padding:3px 9px;border-radius:999px;font-size:11.5px;cursor:pointer;border:1px solid var(--border);background:var(--panel);color:var(--muted)";
  let html = `<button style="${chipStyle(allActive)}" onclick="clearRagTypes()">全部 14 源 (${Number(RAG_STATS_CACHE.total_chunks || 0).toLocaleString()})</button>`;
  for (const [k, cnt] of Object.entries(byType)) {
    const act = RAG_SELECTED_TYPES.includes(k);
    const lbl = labels[k] || k;
    const col = colorMap[k] || RAG_COLOR_FALLBACK[k] || "#94A3B8";
    html += `<button style="${chipStyle(act)}" onclick="toggleRagType('${escAttr(k)}')"><span style="width:7px;height:7px;border-radius:50%;background:${escAttr(col)};box-shadow:0 0 6px ${escAttr(col)}"></span>${escHtml(lbl)} <span class="mono-num" style="opacity:.75">${cnt}</span></button>`;
  }
  root.innerHTML = html;
}

function clearRagTypes() {
  RAG_SELECTED_TYPES = [];
  renderRagTypeChips();
  if (RAG3D) RAG3D.setFilterTypes([]);
  runRagSearch();
}

function toggleRagType(dt) {
  const i = RAG_SELECTED_TYPES.indexOf(dt);
  if (i >= 0) RAG_SELECTED_TYPES.splice(i, 1);
  else RAG_SELECTED_TYPES.push(dt);
  renderRagTypeChips();
  if (RAG3D) RAG3D.setFilterTypes(RAG_SELECTED_TYPES);
  runRagSearch();
}

function quickRagQuery(q) {
  const inp = document.getElementById("rag-q-inp");
  if (inp) inp.value = q;
  const fsInp = document.getElementById("rag3d-fs-inp");
  if (fsInp) fsInp.value = q;
  runRagSearch();
}

async function runRagSearch() {
  const q = (document.getElementById("rag-q-inp")?.value || "").trim();
  const topK = document.getElementById("rag-topk-sel")?.value || "12";
  const metaBar = document.getElementById("rag-meta-bar");
  const root = document.getElementById("rag-results-root");
  if (!q) {
    if (metaBar) metaBar.textContent = "请输入查询词（支持自然语言、中文黑话、词缀数值或流派思路）。";
    return;
  }
  if (root) root.innerHTML = `<div style="color:var(--muted);font-size:12.5px;padding:10px">正在执行三路混合检索并投影至三维语义星图…</div>`;
  try {
    const p = new URLSearchParams({ q, top_k: topK, include_3d: "true" });
    if (RAG_SELECTED_TYPES.length) p.set("doc_types", RAG_SELECTED_TYPES.join(","));
    const data = await fetch("/api/rag/search?" + p.toString()).then(r => r.json());
    const hits = data.results || [];
    RAG_LAST_RESULTS = hits;
    if (RAG3D) {
      RAG3D.setSearchResults(q, data.query_pos || null, hits);
    }
    const expStr = (data.expanded_terms || []).length
      ? ` ｜ 自动同义词扩展：<span style="color:var(--gold)">${data.expanded_terms.map(escHtml).join(" / ")}</span>`
      : "";
    if (metaBar) {
      metaBar.innerHTML = `三路融合检索完成：全库 <strong class="mono-num">${Number(data.total_chunks || 0).toLocaleString()}</strong> 块耗时 <strong class="mono-num" style="color:#7be3db">${data.elapsed_ms} 毫秒</strong>，命中 <strong>${hits.length}</strong> 条（已在上方三维星图发射金色检索光束）${expStr}`;
    }
    if (!hits.length) {
      root.innerHTML = `<div style="color:var(--dim);padding:20px;text-align:center">未召回匹配文档，可尝试放宽数据源筛选或换个关键词。</div>`;
      return;
    }
    root.innerHTML = hits.map((h, idx) => {
      const ch = h.channels || {};
      const bmTxt = ch.bm25_rank ? `词法 #${ch.bm25_rank}` : "词法 -";
      const tfTxt = `稀疏 ${Number(ch.tfidf_cos || 0).toFixed(3)}`;
      const dnTxt = `语义 ${Number(ch.dense_cos || 0).toFixed(3)}`;
      const bodyEsc = escHtml(h.content || "").replace(/\n/g, "<br>");
      const col = RAG_COLOR_FALLBACK[h.doc_type] || "#7be3db";
      return `
        <div style="background:var(--panel);border:1px solid var(--border);border-radius:var(--radius-lg);padding:12px 14px;display:flex;flex-direction:column;gap:7px">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;flex-wrap:wrap">
            <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap;min-width:0">
              <span class="mono-num" style="padding:1px 6px;border-radius:4px;background:rgba(217,164,91,.2);color:var(--gold-strong);font-size:11px;font-weight:700">#${idx + 1}</span>
              <span style="display:inline-flex;align-items:center;gap:4px;padding:1px 7px;border-radius:4px;background:rgba(255,255,255,.06);color:${escAttr(col)};font-size:11px;font-weight:600"><span style="width:6px;height:6px;border-radius:50%;background:${escAttr(col)}"></span>${escHtml(h.doc_type_label || h.doc_type)}</span>
              <strong style="font-size:13px;color:var(--text)">${escHtml(h.title || "")}</strong>
            </div>
            <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center">
              <span class="mono-num" style="padding:1px 6px;border-radius:4px;background:rgba(217,164,91,.14);color:var(--gold-strong);font-size:11px">综合分 ${h.rrf_score}</span>
              <span class="mono-num" style="padding:1px 6px;border-radius:4px;background:rgba(255,255,255,.05);color:var(--muted);font-size:10.5px">${bmTxt}</span>
              <span class="mono-num" style="padding:1px 6px;border-radius:4px;background:rgba(255,255,255,.05);color:var(--muted);font-size:10.5px">${tfTxt}</span>
              <span class="mono-num" style="padding:1px 6px;border-radius:4px;background:rgba(255,255,255,.05);color:var(--muted);font-size:10.5px">${dnTxt}</span>
            </div>
          </div>
          <div style="font-size:11.5px;color:var(--muted);display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <span>章节/定位：${escHtml(h.section || "")}</span>
          </div>
          <div style="font-size:12.5px;color:var(--text);line-height:1.65;background:var(--bg-deep);border:1px solid var(--border);border-radius:var(--radius);padding:9px 11px;max-height:260px;overflow-y:auto;word-break:break-word">${bodyEsc}</div>
          <div style="display:flex;justify-content:flex-end;gap:8px;flex-wrap:wrap">
            <button class="btn btn-gold-outline" style="padding:3px 10px;font-size:11.5px;border-color:rgba(56,189,248,.45);color:#7DD3FC" onclick="focusRagHitIn3d(${h.chunk_id})">✦ 在三维星图定位并展开近邻</button>
            <button class="btn btn-gold-outline" style="padding:3px 10px;font-size:11.5px" onclick="askAiFromRagHit(${idx})">基于此证据智能深挖 →</button>
          </div>
        </div>
      `;
    }).join("");
  } catch (e) {
    if (root) root.innerHTML = `<div style="color:var(--danger);padding:12px">语义检索失败：${escHtml(e.message)}</div>`;
  }
}

function focusRagHitIn3d(chunkId) {
  const sh = document.getElementById("rag-3d-shell");
  if (sh && !sh.classList.contains("fullscreen")) {
    sh.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
  inspectRagChunk3d(chunkId);
}

function askAiFromRagHit(idx) {
  const h = RAG_LAST_RESULTS[idx];
  if (!h) return;
  const q = (document.getElementById("rag-q-inp")?.value || "").trim();
  const prompt = `请结合全量 Hybrid RAG（\`rag_search\`）检索到的权威条目【${h.doc_type_label} · ${h.title}（${h.source_ref}）】，围绕「${q || h.title}」为我做深度实战解析，并补充相关的装备、技能或做装落地建议。`;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

async function loadRagDocsList() {
  const el = document.getElementById("rag-docs-list");
  if (!el) return;
  try {
    const d = await fetch("/api/rag/docs").then(r => r.json());
    const docs = d.docs || [];
    el.innerHTML = `当前自定义文档库已收录 <strong>${docs.length}</strong> 篇深度专题/自定义文档：`
      + docs.map(x => `<span style="display:inline-block;margin:2px 4px 0 0;padding:1px 6px;border-radius:4px;background:rgba(255,255,255,.05)">${escHtml(x.filename)} (${x.size_kb}千字节)</span>`).join("");
  } catch (_) {}
}

async function submitRagIngest() {
  const title = (document.getElementById("rag-ing-title")?.value || "").trim();
  const tagsRaw = (document.getElementById("rag-ing-tags")?.value || "").trim();
  const content = (document.getElementById("rag-ing-body")?.value || "").trim();
  const stEl = document.getElementById("rag-admin-status");
  const btn = document.getElementById("rag-ing-btn");
  if (!title || content.length < 20) {
    if (stEl) stEl.textContent = "请填写标题，且正文不少于 20 字。";
    return;
  }
  const tags = tagsRaw ? tagsRaw.split(/[,，\s]+/).filter(Boolean) : ["custom"];
  if (btn) btn.disabled = true;
  if (stEl) stEl.textContent = "正在写入文档并全量热重建语义索引（约 25–35 秒）…";
  try {
    const resp = await fetch("/api/rag/ingest", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title, content, tags }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || resp.statusText);
    if (stEl) stEl.textContent = `✓ 已录入 ${data.filename}，全库更新至 ${data.rag_stats?.total_chunks || "?"} 块！`;
    document.getElementById("rag-ing-title").value = "";
    document.getElementById("rag-ing-body").value = "";
    await loadRagStats();
    await loadRagDocsList();
    await ensureRag3dSpace(true);
  } catch (e) {
    if (stEl) stEl.textContent = "录入失败：" + e.message;
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function rebuildRagIndex() {
  const stEl = document.getElementById("rag-admin-status");
  const btn = document.getElementById("rag-reb-btn");
  if (btn) btn.disabled = true;
  if (stEl) stEl.textContent = "正在全量热重建 14 源混合语义索引（约 25–35 秒）…";
  try {
    const resp = await fetch("/api/rag/rebuild", { method: "POST" });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || resp.statusText);
    if (stEl) stEl.textContent = `✓ 索引重建完成：${data.stats?.total_chunks} 块（${data.stats?.build_elapsed_sec} 秒）`;
    await loadRagStats();
    await ensureRag3dSpace(true);
  } catch (e) {
    if (stEl) stEl.textContent = "重建失败：" + e.message;
  } finally {
    if (btn) btn.disabled = false;
  }
}

function showSkillList() {
  document.getElementById("skills-detail-mode").style.display = "none";
  document.getElementById("skills-list-mode").style.display = "flex";
}

let CURRENT_SUP_ITEMS = [];
function filterSupGrid(query) {
  const q = (query || "").trim().toLowerCase();
  const list = q
    ? CURRENT_SUP_ITEMS.filter(x => (x.name || "").toLowerCase().includes(q) || (x.description || "").toLowerCase().includes(q))
    : CURRENT_SUP_ITEMS;
  const grid = document.getElementById("sup-grid-body");
  if (!grid) return;
  grid.innerHTML = list.map(x => `
    <div class="sup-item" onclick="openSkillDetail('${escAttr(x.slug)}')">
      ${x.icon_web_path ? `<img src="${escAttr(x.icon_web_path)}" loading="lazy" />` : ""}
      <div style="min-width:0">
        <div style="color:#7be3db;font-weight:600">${escHtml(x.name)}</div>
        <div style="font-size:11px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis">${escHtml(x.gem_color || x.category || "")}</div>
      </div>
    </div>`).join("");
}

async function openSkillDetail(slug) {
  hideTooltip();
  openAtlasDrawer();
  switchLeftTab("skills");
  switchMobilePane("left");
  const sk = await fetch("/api/skill/" + encodeURIComponent(slug)).then(r => r.json());
  if (sk.error) return;
  document.getElementById("skills-list-mode").style.display = "none";
  document.getElementById("skills-detail-mode").style.display = "flex";

  const lv = sk.level_effect || { headers: [], rows: [] };
  const rec = sk.recommended_supports || [];
  const supBy = sk.supported_by_items || [];
  const supGems = sk.supported_gems_items || [];
  CURRENT_SUP_ITEMS = supBy.length ? supBy : supGems;
  const supTitle = supBy.length ? `可连辅助宝石（${supBy.length}）` : (supGems.length ? `可辅助技能（${supGems.length}）` : "");

  const box = document.getElementById("skill-detail-container");
  box.innerHTML = `
    <div class="skill-card-main">
      <div class="skill-card-hdr">
        ${sk.icon_web_path ? `<img src="${escAttr(sk.icon_web_path)}" />` : ""}
        <div style="flex:1;min-width:0">
          <div style="font-size:18px;font-weight:700;color:#54e1d6">${escHtml(sk.name)}</div>
          <div style="font-size:12px;color:#9eb5b8;margin-top:2px">${escHtml(sk.category || "")} · ${escHtml(sk.gem_color || "")} ${sk.type_line ? "· " + escHtml(sk.type_line) : ""}</div>
        </div>
        <a href="${escAttr(sk.url)}" target="_blank" style="font-size:12px;color:#70c8ff;text-decoration:none;white-space:nowrap">编年史 ↗</a>
      </div>
      <div class="skill-card-body">
        ${sk.tags ? `<div style="color:#a9b4c9"><strong>标签：</strong>${escHtml(sk.tags)}</div>` : ""}
        ${sk.active_types ? `<div style="color:#8f9bb3;font-size:12px"><strong>技能类型：</strong>${escHtml(sk.active_types)}</div>` : ""}
        ${(sk.properties || []).length ? `<div style="color:#dce2ef">${sk.properties.map(p => escHtml(p)).join(" ｜ ")}</div>` : ""}
        ${sk.requirements ? `<div style="color:#b8c0d4">${escHtml(sk.requirements)}</div>` : ""}
        ${(sk.from_sources || []).length ? `<div style="color:#c9b48a;font-size:12px"><strong>来源：</strong>${sk.from_sources.map(f => escHtml(f)).join("；")}</div>` : ""}
        ${sk.description ? `<div style="color:#96d4a8;font-style:italic;padding-top:6px;border-top:1px solid #22303c">${escHtml(sk.description).replace(/\n/g, "<br/>")}</div>` : ""}
        ${(sk.explicit_mods || []).length ? `<div style="color:#8b9dff;padding-top:6px;border-top:1px solid #22303c">${sk.explicit_mods.map(m => "• " + escHtml(m)).join("<br/>")}</div>` : ""}
        ${(sk.quality_mods || []).length ? `<div style="color:var(--gold);padding-top:6px;border-top:1px solid #22303c"><strong>品质额外效果：</strong>${sk.quality_mods.map(m => escHtml(m)).join(" / ")}</div>` : ""}
      </div>
    </div>

    ${rec.length ? `
      <div class="skill-section">
        <div class="skill-sec-hdr">推荐辅助宝石</div>
        <div>
          ${rec.map(r => `
            <div class="rec-tier-row">
              <span class="rec-tier-badge">${escHtml(r.tier)}阶</span>
              <div style="flex:1">${r.gems.map(g => `<span class="rec-gem-chip" onclick="openSkillDetail('${escAttr(g.slug)}')">${escHtml(g.name)}</span>`).join("")}</div>
            </div>`).join("")}
        </div>
      </div>` : ""}

    ${lv.rows && lv.rows.length ? `
      <div class="skill-section">
        <div class="skill-sec-hdr">等级成长数值表（共 ${lv.rows.length} 级）</div>
        <div class="level-table-wrap">
          <table class="level-table">
            <thead><tr>${lv.headers.map(h => `<th>${escHtml(h)}</th>`).join("")}</tr></thead>
            <tbody>${lv.rows.map(row => `<tr>${row.map(c => `<td>${escHtml(c)}</td>`).join("")}</tr>`).join("")}</tbody>
          </table>
        </div>
      </div>` : ""}

    ${CURRENT_SUP_ITEMS.length ? `
      <div class="skill-section">
        <div class="skill-sec-hdr">
          <span>${escHtml(supTitle)}</span>
          <input style="width:190px;padding:4px 8px;font-size:12px" placeholder="筛选宝石名称…" oninput="filterSupGrid(this.value)" />
        </div>
        <div class="sup-grid" id="sup-grid-body"></div>
      </div>` : ""}
  `;
  if (CURRENT_SUP_ITEMS.length) filterSupGrid("");
  document.getElementById("skills-detail-mode").scrollTop = 0;
}

// —— 技能宝石：全量列表 + poe2db 式关键词标签筛选 ——
let SKILL_FACETS = [];          // [{tag, count}]，后端按出现次数排好序
const SKILL_TAG_SEL = new Set();
const SKILL_TAG_FIRST = 40;     // 默认先露 40 个高频标签，其余折叠
let SKILL_TAGS_EXPANDED = false;
let SKILL_SEARCH_SEQ = 0;       // 连点标签时只认最后一次请求
let SKILL_RENDER_SEQ = 0;       // 分批渲染的令牌，旧批次自动作废

function skillChipHtml(f) {
  const on = SKILL_TAG_SEL.has(f.tag);
  return `<button class="tag-chip${on ? " active" : ""}" data-tag="${escAttr(f.tag)}" title="${escAttr(f.tag)}：${f.count} 个宝石" onclick="toggleSkillTag(this.dataset.tag)">${escHtml(f.tag)}<span class="tag-num">${f.count}</span></button>`;
}

function renderSkillTagCloud() {
  const box = document.getElementById("sk-tagcloud");
  if (!box) return;
  // 窄屏一行只放得下五六个标签，默认就少露一些，免得筛选条吃掉半屏
  const firstN = window.innerWidth < 720 ? 24 : SKILL_TAG_FIRST;
  const primary = SKILL_FACETS.slice(0, firstN);
  const rest = SKILL_FACETS.slice(firstN);
  // 已选中的标签即使被折叠也必须留着，否则点掉了就取消不掉
  const shown = SKILL_TAGS_EXPANDED ? SKILL_FACETS.slice() : primary.concat(rest.filter(f => SKILL_TAG_SEL.has(f.tag)));
  box.innerHTML = shown.map(skillChipHtml).join("");

  const more = document.getElementById("sk-tag-more");
  if (more) {
    if (rest.length) {
      more.style.display = "";
      more.textContent = SKILL_TAGS_EXPANDED ? "收起标签" : `展开其余 ${rest.length} 个标签`;
    } else {
      more.style.display = "none";
    }
  }
  const sel = document.getElementById("sk-tag-selected");
  if (sel) {
    const tags = Array.from(SKILL_TAG_SEL);
    sel.innerHTML = tags.length
      ? `已选：<b>${tags.map(escHtml).join(" + ")}</b>（需同时命中，再点一次取消）`
      : "未选择标签 · 可多选，同时命中才算数";
  }
}

function toggleSkillTagMore() {
  SKILL_TAGS_EXPANDED = !SKILL_TAGS_EXPANDED;
  renderSkillTagCloud();
}

function toggleSkillTag(tag) {
  if (SKILL_TAG_SEL.has(tag)) SKILL_TAG_SEL.delete(tag); else SKILL_TAG_SEL.add(tag);
  renderSkillTagCloud();
  runSkillSearch();
}

function resetSkillFilters() {
  SKILL_TAG_SEL.clear();
  SKILL_TAGS_EXPANDED = false;
  document.getElementById("sk-kw").value = "";
  document.getElementById("sk-cat").value = "";
  document.getElementById("sk-col").value = "";
  renderSkillTagCloud();
  runSkillSearch();
}

function skillCardHtml(sk) {
  return `
    <div class="u-list-card" onclick="openSkillDetail('${escAttr(sk.slug)}')">
      ${sk.icon_web_path ? `<img class="u-list-img" src="${escAttr(sk.icon_web_path)}" loading="lazy" />` : ""}
      <div style="min-width:0;flex:1">
        <div class="u-list-name" style="color:#54e1d6">${escHtml(sk.name)} <span style="font-size:11px;color:var(--muted);font-weight:400">${escHtml(sk.type_line || sk.category)}</span></div>
        <div class="u-list-sub">${escHtml(sk.gem_color || "")} ${sk.tags ? "· " + escHtml(sk.tags) : ""}</div>
        <div class="u-list-preview">${(sk.explicit_mods || []).slice(0, 3).map(m => escHtml(m)).join("<br/>")}</div>
      </div>
    </div>`;
}

function renderSkillCards(items) {
  const grid = document.getElementById("sk-grid");
  const seq = ++SKILL_RENDER_SEQ;
  grid.innerHTML = "";
  if (!items.length) {
    grid.innerHTML = `<div class="sk-empty">没有命中任何宝石 —— 取消一两个标签或清空关键词再试。</div>`;
    return;
  }
  // 全库近千张卡片，一次 innerHTML 会卡住主线程；按帧分批追加，滚到哪都有内容
  const CHUNK = 120;
  let idx = 0;
  const paint = () => {
    if (seq !== SKILL_RENDER_SEQ) return;
    const html = items.slice(idx, idx + CHUNK).map(skillCardHtml).join("");
    grid.insertAdjacentHTML("beforeend", html);
    idx += CHUNK;
    if (idx < items.length) requestAnimationFrame(paint);
  };
  paint();
}

async function runSkillSearch() {
  showSkillList();
  const seq = ++SKILL_SEARCH_SEQ;
  const meta = document.getElementById("sk-meta");
  meta.textContent = "查询中…";
  const data = await fetch("/api/search_skills", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      keywords: document.getElementById("sk-kw").value,
      category: document.getElementById("sk-cat").value,
      gem_color: document.getElementById("sk-col").value,
      tags: Array.from(SKILL_TAG_SEL),
    }),
  }).then(r => r.json()).catch(e => ({ error: String(e) }));
  if (seq !== SKILL_SEARCH_SEQ) return;
  if (data.error) { meta.textContent = "查询失败：" + data.error; return; }
  if (Array.isArray(data.facets) && data.facets.length) {
    SKILL_FACETS = data.facets;
    renderSkillTagCloud();
  } else {
    // 后端还是旧版本（没有 facets）时先收起筛选条，不要留一个空壳
    document.getElementById("sk-tagbar").style.display = "none";
  }
  const tags = Array.from(SKILL_TAG_SEL);
  const metaParts = [`共命中 ${data.matched_count} / ${data.total || (data.items || []).length} 个宝石/技能`];
  if (tags.length) metaParts.push(`标签：${tags.join(" + ")}`);
  metaParts.push(data.truncated ? "已截断显示" : "全部显示");
  meta.textContent = metaParts.join(" ｜ ") + "（点击卡片进入完整详情页）";
  renderSkillCards(data.items || []);
}
document.getElementById("sk-kw").addEventListener("keydown", e => { if (e.key === "Enter") runSkillSearch(); });
// 输入即筛（防抖 280ms），跟标签点选一样即时；查询按钮保留给习惯点的人
let SKILL_KW_TIMER = null;
document.getElementById("sk-kw").addEventListener("input", () => {
  clearTimeout(SKILL_KW_TIMER);
  SKILL_KW_TIMER = setTimeout(runSkillSearch, 280);
});


async function loadCustomLogic() {
  const res = await fetch("/api/custom_logic").then(r => r.json());
  const ed = document.getElementById("logic-editor");
  ed.value = privatePrefs.custom_logic ?? res.content ?? "";
  document.getElementById("logic-status").textContent = `已加载（${ed.value.length} 字）`;
}
async function saveCustomLogic() {
  if (!CURRENT_USER) { openAuthModal("login"); return; }
  const ed = document.getElementById("logic-editor");
  const st = document.getElementById("logic-status");
  st.textContent = "保存中…";
  if (ed.value.length > 20000) { st.textContent = '请缩短至 20,000 字以内'; return; }
  st.textContent = await savePrefs({custom_logic: ed.value}) ? `已保存到本机（${ed.value.length} 字）` : '保存失败';
}
document.getElementById("logic-editor").addEventListener("keydown", e => {
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "s") { e.preventDefault(); saveCustomLogic(); }
});

