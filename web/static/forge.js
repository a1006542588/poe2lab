/* PoE2 Foundry v3.0 · 真实仿真做装台（全 55 工艺/27 预兆/10 亵渎骨头/破裂/符文）+ AI 引导式分步做装蓝图 */
(function () {
  "use strict";

  const STATE = {
    inited: false,
    initPromise: null,
    meta: null,
    item: null,
    history: [],
    snapshot: null,
    activeOmens: new Set(),
    essences: [],
    runes: [],
    pool: null,
    logs: [],
    aiBusy: false,
    bpBusy: false,
    bpMode: "continue_base", // reverse_finished | continue_base | from_scratch
    bpAutoModeNote: "",
    bpManualContinueOverride: false,
    blueprint: null,
    blueprintRaw: "",
    benchTab: "curr", // curr | omens | bones | extra
  };

  function esc(s) {
    return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  }
  function escA(s) {
    return esc(s).replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function goalKeywords() {
    const el = document.getElementById("fg-goal");
    return (el ? el.value : "").trim().split(/\s+/).filter(Boolean);
  }

  function clone(obj) {
    return JSON.parse(JSON.stringify(obj));
  }

  function addLog(text, isErr = false) {
    const now = new Date();
    const ts = `${String(now.getHours()).padStart(2, "0")}:${String(now.getMinutes()).padStart(2, "0")}:${String(now.getSeconds()).padStart(2, "0")}`;
    STATE.logs.unshift({ ts, text, isErr });
    if (STATE.logs.length > 80) STATE.logs.pop();
    renderLogs();
  }

  function renderLogs() {
    const box = document.getElementById("fg-log-list");
    if (!box) return;
    if (!STATE.logs.length) {
      box.innerHTML = '<div class="forge-term-line"><span class="forge-term-prompt">$&gt;</span> 点击左侧通货或右侧「AI 做装蓝图」步骤开始真实模拟…</div>';
      return;
    }
    box.innerHTML = STATE.logs.map(l =>
      `<div class="forge-term-line ${l.isErr ? "err" : ""}"><span class="forge-term-prompt">[${l.ts}] $&gt;</span><span>${esc(l.text)}</span></div>`
    ).join("");
  }

  function switchBenchTab(tab) {
    STATE.benchTab = tab;
    ["curr", "omens", "bones", "extra"].forEach(t => {
      document.getElementById("fgb-tab-" + t)?.classList.toggle("active", t === tab);
      document.getElementById("fgb-pane-" + t)?.classList.toggle("active", t === tab);
    });
  }

  function _categoryBoneScope(cat) {
    const c = String(cat || "").toLowerCase();
    if (["项链", "戒指", "腰带", "护符"].some(k => c.includes(k))) return "jewellery";
    if (["珠宝", "翠玉", "红玉", "蓝玉", "钻"].some(k => c.includes(k))) return "jewel";
    if (["护甲", "胸甲", "头盔", "手套", "鞋子", "盾", "法器", "轻盾"].some(k => c.includes(k))) return "armour";
    return "weapon";
  }

  function renderCurrenciesAndOmens() {
    if (!STATE.meta) return;
    const allCurr = STATE.meta.currencies || [];
    const upEl = document.getElementById("fg-curr-upgrade");
    const modEl = document.getElementById("fg-curr-mod");
    const baseEl = document.getElementById("fg-curr-base");
    const boneEl = document.getElementById("fg-curr-bones");
    const omenEl = document.getElementById("fg-omens");
    const omenCountEl = document.getElementById("fg-omen-count");
    const activeOmenStrip = document.getElementById("fg-active-omens-strip");

    const mkBtn = (c, extraClass = "") =>
      `<button class="curr-btn ${extraClass}" title="${escA(c.desc)}" onclick="ForgeSim.applyAction('${escA(c.id)}')">` +
      `<img src="${escA(c.icon_url)}" alt="${escA(c.name)}" loading="lazy" />` +
      `<span>${esc(c.name)}</span></button>`;

    if (upEl) upEl.innerHTML = allCurr.filter(c => c.group === "升阶").map(c => mkBtn(c)).join("");
    if (modEl) modEl.innerHTML = allCurr.filter(c => c.group === "强化/改造").map(c => mkBtn(c)).join("");
    if (baseEl) baseEl.innerHTML = allCurr.filter(c => c.group === "基底/终极").map(c => mkBtn(c)).join("");

    if (boneEl) {
      const curScope = _categoryBoneScope(STATE.item?.category || "");
      const bones = allCurr.filter(c => c.group === "亵渎");
      boneEl.innerHTML = bones.map(c => {
        const match = !c.bone_scope || c.bone_scope === curScope;
        return mkBtn(c, match ? "bone-match" : "bone-dim");
      }).join("");
    }

    if (omenEl) {
      const omens = STATE.meta.omens || [];
      const groups = ["升阶预兆", "崇高预兆", "洗词预兆", "亵渎预兆"];
      let html = "";
      groups.forEach(grp => {
        const list = omens.filter(o => o.group === grp);
        if (!list.length) return;
        html += `<div class="forge-subhead">${esc(grp)} (${list.length})</div><div class="curr-grid" style="margin-bottom:10px">`;
        html += list.map(o => {
          const active = STATE.activeOmens.has(o.id);
          return `<button class="omen-btn ${active ? "active" : ""}" title="${escA(o.desc)}" onclick="ForgeSim.toggleOmen('${escA(o.id)}')">` +
            `<img src="${escA(o.icon_url)}" alt="${escA(o.name)}" loading="lazy" />` +
            `<span>${esc(o.name)}</span></button>`;
        }).join("");
        html += "</div>";
      });
      omenEl.innerHTML = html;
    }

    const cnt = STATE.activeOmens.size;
    if (omenCountEl) omenCountEl.textContent = cnt > 0 ? `${cnt}` : "27";

    if (activeOmenStrip) {
      if (!cnt) {
        activeOmenStrip.style.display = "none";
      } else {
        const omenMap = Object.fromEntries((STATE.meta.omens || []).map(o => [o.id, o]));
        activeOmenStrip.style.display = "flex";
        activeOmenStrip.innerHTML =
          `<span style="color:var(--gold-strong);font-weight:600;margin-right:4px">已激活预兆：</span>` +
          [...STATE.activeOmens].map(oid => {
            const nm = omenMap[oid]?.name || oid;
            return `<button class="tag-pill" style="cursor:pointer;border-color:var(--gold-border);color:var(--gold-strong)" onclick="ForgeSim.toggleOmen('${escA(oid)}')" title="点击取消">${esc(nm)} ×</button>`;
          }).join("");
      }
    }
  }

  function findBaseObj(category, baseName) {
    if (!STATE.meta || !STATE.meta.bases_by_cat) return null;
    const catList = STATE.meta.bases_by_cat[category] || [];
    let hit = catList.find(b => b.name === baseName || b.name_en === baseName);
    if (hit) return hit;
    for (const list of Object.values(STATE.meta.bases_by_cat)) {
      hit = (list || []).find(b => b.name === baseName || b.name_en === baseName);
      if (hit) return hit;
    }
    return null;
  }

  function _parseRange(str) {
    const m = String(str || "").match(/(\d+(?:\.\d+)?)\s*[-–—~]\s*(\d+(?:\.\d+)?)/);
    if (m) return [Number(m[1]), Number(m[2])];
    const s = String(str || "").match(/(\d+(?:\.\d+)?)/);
    if (s) { const v = Number(s[1]); return [v, v]; }
    return null;
  }

  function _avgRoll(str) {
    const m = String(str || "").match(/(\d+(?:\.\d+)?)\s*[-–—~]\s*(\d+(?:\.\d+)?)/);
    if (m) return (Number(m[1]) + Number(m[2])) / 2;
    const s = String(str || "").match(/(\d+(?:\.\d+)?)/);
    return s ? Number(s[1]) : 0;
  }

  function _isArmourCat(cat) {
    const c = String(cat || "");
    return ["胸甲", "护甲", "头盔", "手套", "鞋子", "盾", "法器", "轻盾"].some(k => c.includes(k));
  }

  function _isWeaponCat(cat) {
    const c = String(cat || "");
    return ["锤", "斧", "剑", "弓", "弩", "细杖", "长矛", "长杖", "法杖", "节杖", "爪", "匕首", "连枷"].some(k => c.includes(k));
  }

  /**
   * Real PoE2 Local & Global Crafted Item Stat Calculator
   * - Local Weapon: Base + Flat Phys, Local % Phys, PoE2 Quality as MORE multiplier, Local Ele/Chaos, Local APS & Crit -> pDPS / eDPS / cDPS / Total DPS
   * - Local Armour/Shield/Focus: Base + Flat, Local %, PoE2 Quality as MORE multiplier -> Final Armour / Evasion / ES / Block
   * - Global Character Bonuses: Skill Levels, Spell/Ele/Attack % Inc, Cast/Atk Speed, Crit, Life, Mana, Spirit, Resistances, Move Speed, Attributes
   */
  function computeCraftedStats(it, baseObj) {
    const st = (baseObj && baseObj.stats) || {};
    const props = (baseObj && baseObj.properties) || [];
    const metrics = (baseObj && baseObj.metrics) || {};
    const cat = it.category || "";
    const isArmour = _isArmourCat(cat);
    const isWeapon = _isWeaponCat(cat);
    const quality = Math.max(0, Number(it.quality || 0));
    const qualMult = 1 + quality / 100;

    // 1) Parse native base stats
    const basePhys = _parseRange(st["物理伤害"] || props.find(p => p.includes("物理伤害")) || "");
    const baseFire = _parseRange(st["火焰伤害"] || "");
    const baseCold = _parseRange(st["冰霜伤害"] || "");
    const baseLight = _parseRange(st["闪电伤害"] || "");
    const baseChaos = _parseRange(st["混沌伤害"] || "");
    const baseCrit = Number(metrics.crit || 0) || _avgRoll(st["暴击率"] || props.find(p => p.includes("暴击率")) || "");
    const baseAps = Number(metrics.aps || 0) || _avgRoll(st["每秒攻击次数"] || props.find(p => p.includes("每秒攻击次数")) || "");
    const baseRange = st["武器范围"] || "";
    const baseArmour = Number(metrics.armour || 0) || _avgRoll(st["护甲"] || props.find(p => p.startsWith("护甲")) || "");
    const baseEvasion = Number(metrics.evasion || 0) || _avgRoll(st["闪避值"] || st["闪避"] || props.find(p => p.startsWith("闪避")) || "");
    const baseEs = Number(metrics.es || 0) || _avgRoll(st["能量护盾"] || props.find(p => p.startsWith("能量护盾")) || "");
    const baseBlock = Number(metrics.block || 0) || _avgRoll(st["格挡几率"] || props.find(p => p.includes("格挡")) || "");
    const baseSpirit = Number(metrics.spirit || 0) || _avgRoll(st["精魂"] || props.find(p => p.startsWith("精魂")) || "");

    // Collect all modifier text lines
    const allLines = [
      ...(it.implicits || []),
      ...(it.vaadin_enchants || []),
      ...(it.vaal_enchant ? [it.vaal_enchant] : []),
      ...(it.runes || []).map(r => r.text || ""),
      ...(it.prefixes || []).map(m => m.rolled_text || m.template_text || ""),
      ...(it.suffixes || []).map(m => m.rolled_text || m.template_text || ""),
      ...(it.unique_mods || []),
    ].map(x => String(x || "").trim()).filter(Boolean);

    // Local accumulators
    let localPhysMin = 0, localPhysMax = 0, localPhysInc = 0;
    let localFireMin = 0, localFireMax = 0;
    let localColdMin = 0, localColdMax = 0;
    let localLightMin = 0, localLightMax = 0;
    let localChaosMin = 0, localChaosMax = 0;
    let localApsInc = 0, localCritFlat = 0, localCritInc = 0;
    let localArmFlat = 0, localArmInc = 0;
    let localEvaFlat = 0, localEvaInc = 0;
    let localEsFlat = 0, localEsInc = 0;
    let localBlockInc = 0, localSpiritInc = 0;

    // Global character impact accumulators
    const g = {
      skillLevels: [],
      spellDmgPct: 0,
      eleDmgPct: 0,
      physDmgGlobalPct: 0,
      castSpeedPct: 0,
      atkSpeedPct: 0,
      critChancePct: 0,
      critBonusPct: 0,
      gainExtraPct: 0,
      lifeFlat: 0,
      manaFlat: 0,
      spiritFlat: baseSpirit,
      fireRes: 0,
      coldRes: 0,
      lightRes: 0,
      chaosRes: 0,
      moveSpeedPct: 0,
      rarityPct: 0,
      str: 0,
      dex: 0,
      int: 0,
    };

    const isCasterWeapon = cat.includes("法杖") || cat.includes("长杖") || cat.includes("节杖");

    allLines.forEach(line => {
      let m;
      // Flat weapon damages (when weapon has attack profile)
      if (isWeapon && !isCasterWeapon && (m = line.match(/附加\s*\(?(\d+(?:\.\d+)?)(?:[—\-–]\d+(?:\.\d+)?)?\)?\s*[-到至~]\s*\(?(\d+(?:\.\d+)?)(?:[—\-–]\d+(?:\.\d+)?)?\)?\s*点?(物理|火焰|冰霜|闪电|混沌)伤害/))) {
        const lo = Number(m[1]), hi = Number(m[2]), el = m[3];
        if (el === "物理") { localPhysMin += lo; localPhysMax += hi; }
        else if (el === "火焰") { localFireMin += lo; localFireMax += hi; }
        else if (el === "冰霜") { localColdMin += lo; localColdMax += hi; }
        else if (el === "闪电") { localLightMin += lo; localLightMax += hi; }
        else if (el === "混沌") { localChaosMin += lo; localChaosMax += hi; }
        return;
      }
      // Local % phys on attack weapons
      if (isWeapon && !isCasterWeapon && (m = line.match(/物理伤害提高\s*(\d+(?:\.\d+)?)%/))) {
        localPhysInc += Number(m[1]);
        return;
      }
      // Local attack speed on attack weapons
      if (isWeapon && !isCasterWeapon && (m = line.match(/攻击速度提高\s*(\d+(?:\.\d+)?)%/))) {
        localApsInc += Number(m[1]);
        return;
      }
      // Local crit on attack weapons
      if (isWeapon && !isCasterWeapon && (m = line.match(/暴击率\s*\+\s*(\d+(?:\.\d+)?)%/))) {
        localCritFlat += Number(m[1]);
        return;
      }
      if (isWeapon && !isCasterWeapon && (m = line.match(/(?:武器)?暴击率提高\s*(\d+(?:\.\d+)?)%/))) {
        localCritInc += Number(m[1]);
        return;
      }

      // Local Armour / Evasion / ES / Block on Armour/Shield/Focus
      if (isArmour) {
        if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*护甲/))) localArmFlat += Number(m[1]);
        if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*闪避值?/))) localEvaFlat += Number(m[1]);
        if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*能量护盾(?!上限)/)) || (m = line.match(/\+(\d+(?:\.\d+)?)\s*能量护盾上限/))) localEsFlat += Number(m[1]);
        if ((m = line.match(/护甲.*?提高\s*(\d+(?:\.\d+)?)%/))) localArmInc += Number(m[1]);
        if ((m = line.match(/闪避值?.*?提高\s*(\d+(?:\.\d+)?)%/))) localEvaInc += Number(m[1]);
        if ((m = line.match(/能量护盾.*?提高\s*(\d+(?:\.\d+)?)%/))) localEsInc += Number(m[1]);
        if ((m = line.match(/格挡几率提高\s*(\d+(?:\.\d+)?)%/))) localBlockInc += Number(m[1]);
      }

      // Sceptre local spirit %
      if (cat.includes("节杖") && (m = line.match(/精魂提高\s*(\d+(?:\.\d+)?)%/))) {
        localSpiritInc += Number(m[1]);
      }

      // Global bonuses (applies to ALL items!)
      if ((m = line.match(/(?:所有)?([\u4e00-\u9fa5]*技能等级)\s*\+\s*(\d+)/)) || (m = line.match(/\+\s*(\d+)\s*(?:所有)?([\u4e00-\u9fa5]*技能等级)/))) {
        const lvl = Number(isNaN(Number(m[2])) ? m[1] : m[2]);
        const lbl = isNaN(Number(m[2])) ? m[2] : m[1];
        g.skillLevels.push({ label: lbl, val: lvl });
      }
      if ((m = line.match(/法术伤害(?:提高|总增)\s*(\d+(?:\.\d+)?)%/))) g.spellDmgPct += Number(m[1]);
      if ((m = line.match(/(?:火焰|冰霜|闪电|元素|混沌)伤害提高\s*(\d+(?:\.\d+)?)%/))) g.eleDmgPct += Number(m[1]);
      if ((isCasterWeapon || !isWeapon) && (m = line.match(/物理伤害提高\s*(\d+(?:\.\d+)?)%/))) g.physDmgGlobalPct += Number(m[1]);
      if ((m = line.match(/获得(?:相当于|等同于)(?:元素)?伤害\s*(\d+(?:\.\d+)?)%\s*的额外/))) g.gainExtraPct += Number(m[1]);
      if ((m = line.match(/施法速度提高\s*(\d+(?:\.\d+)?)%/))) g.castSpeedPct += Number(m[1]);
      if ((!isWeapon || isCasterWeapon) && (m = line.match(/攻击速度提高\s*(\d+(?:\.\d+)?)%/))) g.atkSpeedPct += Number(m[1]);
      if ((m = line.match(/(?:法术)?暴击率提高\s*(\d+(?:\.\d+)?)%/))) g.critChancePct += Number(m[1]);
      if ((m = line.match(/(?:法术)?暴击伤害(?:加成)?提高\s*(\d+(?:\.\d+)?)%/))) g.critBonusPct += Number(m[1]);
      if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*最大生命/))) g.lifeFlat += Number(m[1]);
      if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*最大魔力/))) g.manaFlat += Number(m[1]);
      if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*精魂/))) g.spiritFlat += Number(m[1]);
      if ((m = line.match(/全元素抗性\s*\+\s*(\d+(?:\.\d+)?)%/)) || (m = line.match(/\+(\d+(?:\.\d+)?)%\s*全元素抗性/))) {
        const v = Number(m[1]); g.fireRes += v; g.coldRes += v; g.lightRes += v;
      } else {
        if ((m = line.match(/火焰抗性\s*\+\s*(\d+(?:\.\d+)?)%/)) || (m = line.match(/\+(\d+(?:\.\d+)?)%\s*火焰抗性/))) g.fireRes += Number(m[1]);
        if ((m = line.match(/冰霜抗性\s*\+\s*(\d+(?:\.\d+)?)%/)) || (m = line.match(/\+(\d+(?:\.\d+)?)%\s*冰霜抗性/))) g.coldRes += Number(m[1]);
        if ((m = line.match(/闪电抗性\s*\+\s*(\d+(?:\.\d+)?)%/)) || (m = line.match(/\+(\d+(?:\.\d+)?)%\s*闪电抗性/))) g.lightRes += Number(m[1]);
      }
      if ((m = line.match(/混沌抗性\s*\+\s*(\d+(?:\.\d+)?)%/)) || (m = line.match(/\+(\d+(?:\.\d+)?)%\s*混沌抗性/))) g.chaosRes += Number(m[1]);
      if ((m = line.match(/移动速度提高\s*(\d+(?:\.\d+)?)%/))) g.moveSpeedPct += Number(m[1]);
      if ((m = line.match(/物品稀有度提高\s*(\d+(?:\.\d+)?)%/))) g.rarityPct += Number(m[1]);
      if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*全属性/))) { const v = Number(m[1]); g.str += v; g.dex += v; g.int += v; }
      else {
        if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*力量/))) g.str += Number(m[1]);
        if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*敏捷/))) g.dex += Number(m[1]);
        if ((m = line.match(/\+(\d+(?:\.\d+)?)\s*智慧/))) g.int += Number(m[1]);
      }
    });

    // Compute final local weapon stats
    const localProps = [];
    let weaponDps = null;
    if (basePhys && baseAps > 0) {
      const pMin = Math.round((basePhys[0] + localPhysMin) * (1 + localPhysInc / 100) * qualMult);
      const pMax = Math.round((basePhys[1] + localPhysMax) * (1 + localPhysInc / 100) * qualMult);
      const fMin = (baseFire ? baseFire[0] : 0) + localFireMin;
      const fMax = (baseFire ? baseFire[1] : 0) + localFireMax;
      const cMin = (baseCold ? baseCold[0] : 0) + localColdMin;
      const cMax = (baseCold ? baseCold[1] : 0) + localColdMax;
      const lMin = (baseLight ? baseLight[0] : 0) + localLightMin;
      const lMax = (baseLight ? baseLight[1] : 0) + localLightMax;
      const chMin = (baseChaos ? baseChaos[0] : 0) + localChaosMin;
      const chMax = (baseChaos ? baseChaos[1] : 0) + localChaosMax;

      const finalAps = Number((baseAps * (1 + localApsInc / 100)).toFixed(2));
      const finalCrit = Number(((baseCrit + localCritFlat) * (1 + localCritInc / 100)).toFixed(2));
      const basePdps = ((basePhys[0] + basePhys[1]) / 2) * baseAps;
      const pDps = ((pMin + pMax) / 2) * finalAps;
      const eDps = (((fMin + fMax) + (cMin + cMax) + (lMin + lMax)) / 2) * finalAps;
      const cDps = ((chMin + chMax) / 2) * finalAps;
      const totalDps = pDps + eDps + cDps;
      weaponDps = { basePdps, pDps, eDps, cDps, totalDps, finalAps, finalCrit, baseAps, baseCrit };

      const physAug = localPhysMin > 0 || localPhysInc > 0 || quality > 0;
      localProps.push({
        label: "物理伤害",
        value: `${pMin}-${pMax}`,
        aug: physAug,
        delta: physAug ? `原始 ${basePhys[0]}-${basePhys[1]}` : "",
      });
      if (fMax > 0) localProps.push({ label: "火焰伤害", value: `${Math.round(fMin)}-${Math.round(fMax)}`, aug: true, delta: "" });
      if (cMax > 0) localProps.push({ label: "冰霜伤害", value: `${Math.round(cMin)}-${Math.round(cMax)}`, aug: true, delta: "" });
      if (lMax > 0) localProps.push({ label: "闪电伤害", value: `${Math.round(lMin)}-${Math.round(lMax)}`, aug: true, delta: "" });
      if (chMax > 0) localProps.push({ label: "混沌伤害", value: `${Math.round(chMin)}-${Math.round(chMax)}`, aug: true, delta: "" });
      if (baseCrit > 0) {
        const critAug = localCritFlat > 0 || localCritInc > 0;
        localProps.push({ label: "暴击率", value: `${finalCrit.toFixed(2)}%`, aug: critAug, delta: critAug ? `原始 ${baseCrit}%` : "" });
      }
      const apsAug = localApsInc > 0;
      localProps.push({ label: "每秒攻击次数", value: `${finalAps.toFixed(2)}`, aug: apsAug, delta: apsAug ? `原始 ${baseAps}` : "" });
      if (baseRange) localProps.push({ label: "武器范围", value: `${baseRange} 米`, aug: false, delta: "" });
    }

    // Compute final local Armour/Evasion/ES/Block/Spirit
    let armourTotals = null;
    if (baseArmour > 0 || baseEvasion > 0 || baseEs > 0 || baseBlock > 0) {
      const fArm = baseArmour > 0 || localArmFlat > 0 ? Math.round((baseArmour + localArmFlat) * (1 + localArmInc / 100) * qualMult) : 0;
      const fEva = baseEvasion > 0 || localEvaFlat > 0 ? Math.round((baseEvasion + localEvaFlat) * (1 + localEvaInc / 100) * qualMult) : 0;
      const fEs = baseEs > 0 || localEsFlat > 0 ? Math.round((baseEs + localEsFlat) * (1 + localEsInc / 100) * qualMult) : 0;
      const fBlk = baseBlock > 0 ? Math.min(75, Math.round(baseBlock * (1 + localBlockInc / 100))) : 0;
      armourTotals = { baseArmour, baseEvasion, baseEs, baseBlock, fArm, fEva, fEs, fBlk };
      if (fArm > 0) {
        const d = fArm - Math.round(baseArmour);
        localProps.push({ label: "护甲", value: `${fArm}`, aug: d > 0, delta: d > 0 ? `+${d} (原始 ${Math.round(baseArmour)})` : "" });
      }
      if (fEva > 0) {
        const d = fEva - Math.round(baseEvasion);
        localProps.push({ label: "闪避值", value: `${fEva}`, aug: d > 0, delta: d > 0 ? `+${d} (原始 ${Math.round(baseEvasion)})` : "" });
      }
      if (fEs > 0) {
        const d = fEs - Math.round(baseEs);
        localProps.push({ label: "能量护盾", value: `${fEs}`, aug: d > 0, delta: d > 0 ? `+${d} (原始 ${Math.round(baseEs)})` : "" });
      }
      if (fBlk > 0) {
        const d = fBlk - Math.round(baseBlock);
        localProps.push({ label: "格挡几率", value: `${fBlk}%`, aug: d > 0, delta: d > 0 ? `+${d}%` : "" });
      }
    }
    if (baseSpirit > 0) {
      const fSp = Math.round(baseSpirit * (1 + localSpiritInc / 100) * (cat.includes("节杖") ? qualMult : 1));
      const d = fSp - Math.round(baseSpirit);
      g.spiritFlat = fSp + (g.spiritFlat - baseSpirit);
      localProps.push({ label: "基底精魂", value: `${fSp}`, aug: d > 0, delta: d > 0 ? `+${d}` : "" });
    }
    if (baseObj && (baseObj.granted_skills || []).length) {
      localProps.push({ label: "基底技能", value: baseObj.granted_skills.join(" / "), aug: false, delta: "" });
    }

    const reqParts = [];
    if (baseObj?.req_level) reqParts.push(`等级 ${baseObj.req_level}`);
    if (baseObj?.req_str) reqParts.push(`${baseObj.req_str} 力量`);
    if (baseObj?.req_dex) reqParts.push(`${baseObj.req_dex} 敏捷`);
    if (baseObj?.req_int) reqParts.push(`${baseObj.req_int} 智慧`);
    const reqText = reqParts.length ? `需求：${reqParts.join("，")}` : (baseObj?.requirements || "");

    return { localProps, reqText, weaponDps, armourTotals, global: g };
  }

  function renderBasePreview(baseObj) {
    const box = document.getElementById("fg-base-preview");
    if (!box) return;
    if (!baseObj) {
      box.className = "forge-base-preview";
      box.innerHTML = "";
      return;
    }
    const pills = [];
    (baseObj.properties || []).forEach(p => pills.push(`<span class="forge-base-pill">${esc(p)}</span>`));
    if (baseObj.metrics && Number(baseObj.metrics.phys_dps || 0) > 0) {
      pills.push(`<span class="forge-base-pill" style="color:var(--gold-strong)">白底物理秒伤 ${Number(baseObj.metrics.phys_dps).toFixed(1)}</span>`);
    }
    if (baseObj.req_level) pills.push(`<span class="forge-base-pill">需求等级 ${baseObj.req_level}</span>`);
    if (baseObj.req_str) pills.push(`<span class="forge-base-pill">力 ${baseObj.req_str}</span>`);
    if (baseObj.req_dex) pills.push(`<span class="forge-base-pill">敏 ${baseObj.req_dex}</span>`);
    if (baseObj.req_int) pills.push(`<span class="forge-base-pill">智 ${baseObj.req_int}</span>`);
    const impHtml = (baseObj.implicits || []).length
      ? `<div style="color:#9CC0FF;margin-top:5px">基底隐式：${baseObj.implicits.map(x => esc(x)).join("；")}</div>`
      : "";
    box.className = "forge-base-preview show";
    box.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center">
        <strong style="color:var(--text)">底材原生属性 · ${esc(baseObj.name)}</strong>
      </div>
      <div class="forge-base-preview-row">${pills.length ? pills.join("") : '<span style="color:var(--dim)">饰品/无本地防御数值（主要依赖基底隐式与词缀）</span>'}</div>
      ${impHtml}`;
  }

  function renderItemCard() {
    const card = document.getElementById("fg-item-card");
    const statsPanel = document.getElementById("fg-stats-panel");
    const spentBar = document.getElementById("fg-spent-bar");
    const undoBtn = document.getElementById("fg-undo-btn");
    const restoreBtn = document.getElementById("fg-restore-btn");
    if (!card || !STATE.item) return;

    const it = STATE.item;
    const baseObj = findBaseObj(it.category, it.base_name);
    renderBasePreview(baseObj);
    const calc = computeCraftedStats(it, baseObj);

    const rar = it.rarity || "normal";
    card.className = `forge-item-card rarity-${rar}` + (it.corrupted ? " corrupted" : "") + (it.destroyed ? " destroyed" : "");

    const rarZh = { normal: "普通", magic: "魔法", rare: "稀有", unique: "传奇" }[rar] || "稀有";
    const maxSlots = rar === "normal" ? 0 : (rar === "magic" ? 1 : 3);
    const kws = goalKeywords().map(k => k.toLowerCase());
    const isHit = (txt) => kws.length > 0 && kws.some(k => String(txt || "").toLowerCase().includes(k));

    const sockets = Number(it.sockets || 0);
    const runes = it.runes || [];
    let socketBarHtml = "";
    if (sockets > 0) {
      const dots = [];
      for (let i = 0; i < sockets; i++) {
        const filled = i < runes.length;
        dots.push(`<span class="forge-socket-dot ${filled ? "filled" : ""}" title="${filled ? escA(runes[i].name) : "空符文插槽"}"></span>`);
      }
      socketBarHtml = `<div class="forge-socket-bar">${dots.join("")}<span class="mono-num" style="margin-left:6px;color:var(--muted)">${runes.length}/${sockets} 孔</span></div>`;
    }

    const runesHtml = runes.length
      ? `<div class="forge-runes-block">${runes.map(r => `<div class="forge-rune-row"><span>[符文] ${esc(r.name)}：${esc(r.text)}</span></div>`).join("")}</div>`
      : "";

    const renderTierBadge = (t, tot) => {
      const n = Number(t || 0);
      if (!n || n <= 0) return "";
      const cls = n === 1 ? "tier-t1" : (n === 2 ? "tier-t2" : "tier-low");
      const title = tot ? `第 ${n} 阶（共 ${tot} 阶，1 阶最高）` : `第 ${n} 阶`;
      return `<span class="tier-badge ${cls}" title="${escA(title)}">${n}阶</span>`;
    };

    const mkAffixRows = (list, label) => {
      let html = `<div class="forge-section-title" style="margin-bottom:4px"><span>${label}（${list.length} / ${maxSlots}）</span></div>`;
      html += '<div class="forge-affix-block">';
      list.forEach(m => {
        const hit = isHit(m.rolled_text || m.template_text);
        const isFrac = !!m.fractured;
        const isDes = !!m.desecrated || String(m.source || "").includes("渎灵");
        const tagParts = [];
        if (isFrac) tagParts.push("破裂锁");
        if (isDes) tagParts.push("渎灵");
        tagParts.push(`物等 ${m.level || "?"}`);
        if (m.weight) tagParts.push(`权${m.weight}`);
        const cls = ["forge-affix-row", hit ? "hit" : "", isFrac ? "fractured" : "", isDes ? "desecrated" : ""].filter(Boolean).join(" ");
        html += `<div class="${cls}">` +
          `<span style="display:inline-flex;align-items:center;gap:6px;min-width:0">${renderTierBadge(m.tier, m.tier_total)}<span>${esc(m.rolled_text || m.template_text)}</span></span>` +
          `<span class="forge-affix-tag">${esc(tagParts.join(" · "))}</span></div>`;
      });
      for (let i = list.length; i < maxSlots; i++) {
        html += `<div class="forge-slot-empty">空余${label}槽位</div>`;
      }
      if (maxSlots === 0 && rar === "normal") {
        html += '<div class="forge-slot-empty">纯净普通白装 — 可用蜕变 / 点金 / 机会石 / 精华起手</div>';
      }
      html += "</div>";
      return html;
    };

    const imgHtml = it.image_web_path
      ? `<img src="${escA(it.image_web_path)}" alt="${escA(it.base_name)}" style="height:54px;object-fit:contain;margin:0 auto 6px;display:block" />`
      : "";

    const subBits = [
      it.category,
      it.base_name,
      rarZh,
      `物等 ${it.item_level || 82}`,
      Number(it.quality || 0) > 0 ? `品质 +${it.quality}%` : "",
      it.corrupted ? "已腐化" : "",
      it.destroyed ? "已摧毁" : "",
    ].filter(Boolean).join(" · ");

    const propsHtml = (calc.localProps.length || calc.reqText)
      ? `<div class="forge-props-box">${calc.localProps.map(p =>
          `<div class="forge-prop-line"><span>${esc(p.label)}：</span><span class="forge-prop-val ${p.aug ? "aug" : ""}">${esc(p.value)}</span>${p.delta ? `<span class="forge-prop-delta">${esc(p.delta)}</span>` : ""}</div>`
        ).join("")}${calc.reqText ? `<div class="forge-req-line">${esc(calc.reqText)}</div>` : ""}</div>`
      : "";

    let bodyHtml = "";
    if (it.destroyed) {
      bodyHtml = '<div style="text-align:center;color:var(--danger);font-weight:600;padding:18px 0">底材已被机会石摧毁 — 请点击「撤销一步」或「重置白装」</div>';
    } else if (rar === "unique") {
      bodyHtml = `
        ${propsHtml}
        ${socketBarHtml}${runesHtml}
        ${(it.implicits || []).length ? `<div class="forge-implicit-box">${it.implicits.map(x => `<div>${esc(x)}</div>`).join("")}</div>` : ""}
        ${it.vaal_enchant ? `<div class="forge-vaal-box">[瓦尔附魔] ${esc(it.vaal_enchant)}</div>` : ""}
        <div class="forge-affix-block">${(it.unique_mods || []).map(u => `<div class="forge-affix-row" style="color:var(--unique-text)">${esc(u)}</div>`).join("")}</div>`;
    } else {
      bodyHtml = `
        ${propsHtml}
        ${socketBarHtml}${runesHtml}
        ${(it.implicits || []).length ? `<div class="forge-implicit-box">${it.implicits.map(x => `<div>${esc(x)}</div>`).join("")}</div>` : ""}
        ${it.vaal_enchant ? `<div class="forge-vaal-box">[瓦尔附魔] ${esc(it.vaal_enchant)}</div>` : ""}
        ${mkAffixRows(it.prefixes || [], "前缀")}
        ${mkAffixRows(it.suffixes || [], "后缀")}
        ${it.corrupted ? '<div style="text-align:center;color:var(--danger);font-weight:600;font-size:12.5px">已腐化锁定</div>' : ""}`;
    }

    card.innerHTML = `
      <div class="forge-item-hdr">
        ${imgHtml}
        <div class="forge-item-name">${esc(it.item_name || it.base_name || it.category)}</div>
        <div class="forge-item-sub">${esc(subBits)}</div>
      </div>
      <div class="forge-item-body">${bodyHtml}</div>`;

    // Render Live Crafted Stats & Global Bonus Summary Panel
    if (statsPanel) {
      const chips = [];
      const wd = calc.weaponDps;
      const at = calc.armourTotals;
      const g = calc.global;
      if (wd) {
        const gainPct = wd.basePdps > 0 ? Math.round(((wd.totalDps - wd.basePdps) / wd.basePdps) * 100) : 0;
        chips.push({ k: "成装总秒伤", v: wd.totalDps.toFixed(1), sub: gainPct > 0 ? `较白底 +${gainPct}%` : `白底 ${wd.basePdps.toFixed(1)}`, cls: "gold", vCls: "gold" });
        if (wd.pDps > 0) chips.push({ k: "物理秒伤", v: wd.pDps.toFixed(1), sub: `攻速 ${wd.finalAps} / 暴击 ${wd.finalCrit}%`, cls: "highlight", vCls: "aug" });
        if (wd.eDps > 0) chips.push({ k: "元素秒伤", v: wd.eDps.toFixed(1), sub: "本地附加三元素", cls: "highlight", vCls: "aug" });
        if (wd.cDps > 0) chips.push({ k: "混沌秒伤", v: wd.cDps.toFixed(1), sub: "本地附加混沌伤", cls: "highlight", vCls: "aug" });
      }
      if (at) {
        if (at.fArm > 0) chips.push({ k: "成装护甲", v: String(at.fArm), sub: at.fArm > at.baseArmour ? `原始 ${Math.round(at.baseArmour)} (+${at.fArm - Math.round(at.baseArmour)})` : "未获得本地护甲词缀", cls: at.fArm > at.baseArmour ? "highlight" : "", vCls: at.fArm > at.baseArmour ? "aug" : "" });
        if (at.fEva > 0) chips.push({ k: "成装闪避", v: String(at.fEva), sub: at.fEva > at.baseEvasion ? `原始 ${Math.round(at.baseEvasion)} (+${at.fEva - Math.round(at.baseEvasion)})` : "未获得本地闪避词缀", cls: at.fEva > at.baseEvasion ? "highlight" : "", vCls: at.fEva > at.baseEvasion ? "aug" : "" });
        if (at.fEs > 0) chips.push({ k: "成装能量护盾", v: String(at.fEs), sub: at.fEs > at.baseEs ? `原始 ${Math.round(at.baseEs)} (+${at.fEs - Math.round(at.baseEs)})` : "未获得本地护盾词缀", cls: at.fEs > at.baseEs ? "highlight" : "", vCls: at.fEs > at.baseEs ? "aug" : "" });
        if (at.fBlk > 0) chips.push({ k: "格挡几率", v: `${at.fBlk}%`, sub: at.fBlk > at.baseBlock ? `原始 ${Math.round(at.baseBlock)}%` : "基底格挡", cls: "", vCls: "" });
      }
      if (g.skillLevels.length) {
        const totLv = g.skillLevels.reduce((s, x) => s + x.val, 0);
        chips.push({ k: "技能等级加成", v: `+${totLv}`, sub: g.skillLevels.map(x => `${x.label}+${x.val}`).join(" / "), cls: "gold", vCls: "gold" });
      }
      if (g.spellDmgPct > 0 || g.eleDmgPct > 0 || g.physDmgGlobalPct > 0) {
        const totDmg = Math.round(g.spellDmgPct + g.eleDmgPct + g.physDmgGlobalPct);
        const parts = [];
        if (g.spellDmgPct > 0) parts.push(`法伤+${Math.round(g.spellDmgPct)}%`);
        if (g.eleDmgPct > 0) parts.push(`元素/混沌+${Math.round(g.eleDmgPct)}%`);
        if (g.physDmgGlobalPct > 0) parts.push(`物理+${Math.round(g.physDmgGlobalPct)}%`);
        chips.push({ k: "全局增伤合计", v: `+${totDmg}%`, sub: parts.join(" · "), cls: "highlight", vCls: "aug" });
      }
      if (g.gainExtraPct > 0) chips.push({ k: "额外伤害获得", v: `+${Math.round(g.gainExtraPct)}%`, sub: "视为独立总增乘区", cls: "gold", vCls: "gold" });
      if (g.castSpeedPct > 0) chips.push({ k: "施法速度", v: `+${Math.round(g.castSpeedPct)}%`, sub: "法术手感与秒伤乘区", cls: "highlight", vCls: "aug" });
      if (g.atkSpeedPct > 0) chips.push({ k: "全局攻速", v: `+${Math.round(g.atkSpeedPct)}%`, sub: "攻击频率加成", cls: "", vCls: "" });
      if (g.critChancePct > 0 || g.critBonusPct > 0) {
        chips.push({ k: "暴击收益", v: `${g.critChancePct ? "率+" + Math.round(g.critChancePct) + "%" : ""} ${g.critBonusPct ? "伤+" + Math.round(g.critBonusPct) + "%" : ""}`.trim(), sub: "全局暴击乘区", cls: "", vCls: "aug" });
      }
      if (g.lifeFlat > 0) chips.push({ k: "最大生命", v: `+${Math.round(g.lifeFlat)}`, sub: "核心生存血量", cls: "highlight", vCls: "aug" });
      if (g.manaFlat > 0) chips.push({ k: "最大魔力", v: `+${Math.round(g.manaFlat)}`, sub: "蓝量 / 大法师池", cls: "", vCls: "aug" });
      if (g.spiritFlat > 0) chips.push({ k: "精魂", v: `+${Math.round(g.spiritFlat)}`, sub: "光环与持续技能容量", cls: "gold", vCls: "gold" });
      const totEleRes = Math.round(g.fireRes + g.coldRes + g.lightRes);
      if (totEleRes > 0 || g.chaosRes > 0) {
        const rp = [];
        if (g.fireRes) rp.push(`火${Math.round(g.fireRes)}%`);
        if (g.coldRes) rp.push(`冰${Math.round(g.coldRes)}%`);
        if (g.lightRes) rp.push(`电${Math.round(g.lightRes)}%`);
        if (g.chaosRes) rp.push(`混${Math.round(g.chaosRes)}%`);
        chips.push({ k: "总抗性提供", v: `+${totEleRes + Math.round(g.chaosRes)}%`, sub: rp.join(" "), cls: "highlight", vCls: "aug" });
      }
      if (g.moveSpeedPct > 0) chips.push({ k: "移动速度", v: `+${Math.round(g.moveSpeedPct)}%`, sub: "刷图机动性", cls: "gold", vCls: "gold" });
      if (g.rarityPct > 0) chips.push({ k: "物品稀有度", v: `+${Math.round(g.rarityPct)}%`, sub: "打宝掉率加成", cls: "", vCls: "gold" });
      const totAttr = Math.round(g.str + g.dex + g.int);
      if (totAttr > 0) {
        const ap = [];
        if (g.str) ap.push(`力+${Math.round(g.str)}`);
        if (g.dex) ap.push(`敏+${Math.round(g.dex)}`);
        if (g.int) ap.push(`智+${Math.round(g.int)}`);
        chips.push({ k: "属性总加成", v: `+${totAttr}`, sub: ap.join(" "), cls: "", vCls: "" });
      }

      if (chips.length) {
        statsPanel.style.display = "block";
        statsPanel.innerHTML = `
          <div class="forge-section-title" style="margin-bottom:2px">
            <span>成装实时面板与词缀总收益（品质独立总增算法）</span>
            <span class="mono-num" style="color:var(--gold-strong)">${chips.length} 项生效加成</span>
          </div>
          <div class="forge-stats-grid">
            ${chips.map(c => `
              <div class="forge-stat-chip ${c.cls}">
                <div class="forge-stat-k">${esc(c.k)}</div>
                <div class="forge-stat-v ${c.vCls}">${esc(c.v)}</div>
                ${c.sub ? `<div class="forge-stat-sub">${esc(c.sub)}</div>` : ""}
              </div>`).join("")}
          </div>`;
      } else {
        statsPanel.style.display = "none";
      }
    }

    if (spentBar) {
      const entries = Object.entries(it.spent || {});
      spentBar.innerHTML = entries.length
        ? entries.map(([k, v]) => `<span class="tag-pill" style="margin:2px 4px 2px 0">${esc(k)} × <strong class="mono-num">${v}</strong></span>`).join("")
        : "尚未消耗任何通货。";
    }
    if (undoBtn) undoBtn.disabled = STATE.history.length === 0;
    if (restoreBtn) restoreBtn.disabled = !STATE.snapshot;
  }

  function renderPoolList() {
    const sumEl = document.getElementById("fg-pool-summary");
    const listEl = document.getElementById("fg-pool-list");
    const oddsEl = document.getElementById("fg-target-odds");
    if (!STATE.pool) return;

    const p = STATE.pool;
    if (oddsEl) {
      oddsEl.textContent = p.target_hit_pct != null
        ? `目标下发命中率 ${p.target_hit_pct}%（期望 ~${p.expected_tries || "—"} 次）`
        : `剩余权重池 ${p.pool_mod_count} 条`;
    }
    if (sumEl) {
      sumEl.textContent = `合法剩余词缀 ${p.pool_mod_count} 条 · 总权重 ${p.total_weight}` +
        (p.target_hit_pct != null ? ` · 目标命中 ${p.target_hit_pct}%` : "");
    }
    if (!listEl) return;
    const kw = (document.getElementById("fg-pool-filter")?.value || "").trim().toLowerCase();
    const groups = (p.groups || []).filter(g => !kw || `${g.best_text} ${g.family} ${(g.tags || []).join(" ")}`.toLowerCase().includes(kw));
    if (!groups.length) {
      listEl.innerHTML = '<div style="color:var(--dim);font-size:12px">当前槽位已满或无匹配剩余词缀。</div>';
      return;
    }
    listEl.innerHTML = groups.map(g => `
      <div class="pool-group-row ${g.matched ? "hit" : ""}">
        <div style="display:flex;justify-content:space-between;gap:8px;margin-bottom:2px">
          <span style="color:var(--gold-strong);font-weight:600">[${esc(g.affix_type)}] ${g.probability_pct}%</span>
          <span class="mono-num" style="color:var(--dim)">${g.tiers}阶 · 权重 ${g.total_weight} · 物等 ${g.best_level}</span>
        </div>
        <div style="color:var(--mod-blue)">${esc(g.best_text)}</div>
      </div>`).join("");
  }

  async function refreshPool() {
    if (!STATE.item) return;
    const affixFilter = document.getElementById("fg-pool-affix")?.value || "";
    try {
      const res = await fetch("/api/craft/pool", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item: STATE.item,
          affix_filter: affixFilter,
          target_keywords: goalKeywords(),
          active_omens: [...STATE.activeOmens],
        }),
      }).then(r => r.json());
      STATE.pool = res;
      renderPoolList();
    } catch (_) {}
  }

  async function loadEssencesAndRunes(category) {
    const essSel = document.getElementById("fg-essence-sel");
    const runeSel = document.getElementById("fg-rune-sel");
    try {
      const [essRes, runeRes] = await Promise.all([
        fetch("/api/craft/essences?category=" + encodeURIComponent(category)).then(r => r.json()),
        fetch("/api/craft/runes?category=" + encodeURIComponent(category)).then(r => r.json()),
      ]);
      STATE.essences = essRes.essences || [];
      STATE.runes = runeRes.runes || [];
      if (essSel) {
        if (!STATE.essences.length) {
          essSel.innerHTML = '<option value="">该部位无可用精华</option>';
        } else {
          essSel.innerHTML = STATE.essences.map(e => {
            const pTag = e.is_perfect ? "[完美]" : "";
            return `<option value="${escA(e.code)}">${pTag}[${esc(e.affix_type)}] ${esc(e.name)} — ${esc(e.text.slice(0, 24))}</option>`;
          }).join("");
        }
      }
      if (runeSel) {
        if (!STATE.runes.length) {
          runeSel.innerHTML = '<option value="">该部位无可用符文/灵魂核心</option>';
        } else {
          runeSel.innerHTML = STATE.runes.map(r =>
            `<option value="${escA(r.code)}">${esc(r.name)} — ${esc(r.text.slice(0, 28))}</option>`
          ).join("");
        }
      }
    } catch (_) {}
  }

  function fmtCatCn(v) {
    return String(v || "")
      .replace("(str_dex)", "（力敏）")
      .replace("(str_int)", "（力智）")
      .replace("(dex_int)", "（敏智）")
      .replace("(str)", "（力量）")
      .replace("(dex)", "（敏捷）")
      .replace("(int)", "（智慧）");
  }

  function populateBases(category) {
    const baseSel = document.getElementById("fg-base");
    if (!baseSel || !STATE.meta) return;
    const list = (STATE.meta.bases_by_cat && STATE.meta.bases_by_cat[category]) || [];
    if (!list.length) {
      baseSel.innerHTML = `<option value="${escA(category)}">${esc(fmtCatCn(category))} 通用底材</option>`;
      return;
    }
    baseSel.innerHTML = list.map(b =>
      `<option value="${escA(b.name)}">${esc(b.name)}（需求等级 ${b.req_level}）</option>`
    ).join("");
  }

  function buildFreshItem() {
    const cat = document.getElementById("fg-cat")?.value || "法杖";
    const ilvl = Math.max(1, Math.min(100, Number(document.getElementById("fg-ilvl")?.value || 82)));
    const baseName = document.getElementById("fg-base")?.value || cat;
    const list = (STATE.meta?.bases_by_cat?.[cat]) || [];
    const baseObj = list.find(b => b.name === baseName) || null;
    STATE.history = [];
    STATE.snapshot = null;
    STATE.activeOmens.clear();
    STATE.item = {
      category: cat,
      base_name: baseName,
      item_name: baseName,
      item_level: ilvl,
      rarity: "normal",
      implicits: baseObj ? (baseObj.implicits || []) : [],
      image_web_path: baseObj ? (baseObj.image_web_path || "") : "",
      prefixes: [],
      suffixes: [],
      unique_mods: [],
      vaal_enchant: "",
      corrupted: false,
      destroyed: false,
      quality: 0,
      sockets: 0,
      runes: [],
      spent: {},
    };
    renderCurrenciesAndOmens();
    renderItemCard();
    refreshPool();
  }

  async function ensureInit() {
    if (STATE.inited) return;
    if (STATE.initPromise) return STATE.initPromise;
    STATE.initPromise = (async () => {
      try {
        STATE.meta = await fetch("/api/craft/meta").then(r => r.json());
        const catSel = document.getElementById("fg-cat");
        const cats = STATE.meta.categories || [];
        if (catSel) {
          catSel.innerHTML = cats.map(c => `<option value="${escA(c)}">${esc(fmtCatCn(c))}</option>`).join("");
          catSel.value = cats.includes("法杖") ? "法杖" : (cats[0] || "");
        }
        const initialCat = catSel ? catSel.value : "法杖";
        populateBases(initialCat);
        await loadEssencesAndRunes(initialCat);
        buildFreshItem();
        setBlueprintMode("continue_base");
        _bindBpRawAutoDetect();
        STATE.inited = true;
        addLog(`仿真做装台就绪：${fmtCatCn(initialCat)}（含全 55 工艺 / 29 预兆 / 11 亵渎骨头 / 破裂 / 符文）`);
      } catch (e) {
        STATE.initPromise = null;
        addLog("加载做装台数据失败：" + e.message, true);
      }
    })();
    return STATE.initPromise;
  }

  function onCategoryChange() {
    const cat = document.getElementById("fg-cat").value;
    populateBases(cat);
    loadEssencesAndRunes(cat);
    buildFreshItem();
    addLog(`切换底材分类为「${cat}」`);
  }

  function onBaseChange() {
    buildFreshItem();
  }

  function onIlvlChange() {
    if (!STATE.item) return;
    STATE.item.item_level = Math.max(1, Math.min(100, Number(document.getElementById("fg-ilvl").value || 82)));
    renderItemCard();
    refreshPool();
  }

  let _goalTimer = null;
  function onGoalChange() {
    renderItemCard();
    clearTimeout(_goalTimer);
    _goalTimer = setTimeout(refreshPool, 220);
  }

  function toggleOmen(id) {
    if (STATE.activeOmens.has(id)) {
      STATE.activeOmens.delete(id);
    } else {
      const pairs = [
        ["sinistral_alch", "dextral_alch"],
        ["sinistral_exalt", "dextral_exalt"],
        ["sinistral_regal", "dextral_regal"],
        ["sinistral_annul", "dextral_annul"],
        ["sinistral_chaos", "dextral_chaos"],
        ["sinistral_crystallise", "dextral_crystallise"],
        ["sinistral_necro", "dextral_necro"],
      ];
      pairs.forEach(([a, b]) => {
        if (id === a) STATE.activeOmens.delete(b);
        if (id === b) STATE.activeOmens.delete(a);
      });
      STATE.activeOmens.add(id);
    }
    renderCurrenciesAndOmens();
    refreshPool();
  }

  async function applyAction(action, essenceCode = "", runeCode = "") {
    if (!STATE.item) return false;
    try {
      const resp = await fetch("/api/craft/apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          item: STATE.item,
          action,
          active_omens: [...STATE.activeOmens],
          essence_code: essenceCode,
          rune_code: runeCode,
          target_keywords: goalKeywords(),
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        addLog(data.detail || "操作失败", true);
        return false;
      }
      const prevSnap = clone(STATE.item);
      STATE.history.push(prevSnap);
      if (STATE.history.length > 50) STATE.history.shift();
      STATE.item = data.item;
      (data.consumed_omens || []).forEach(o => STATE.activeOmens.delete(o));
      if (data.pool) STATE.pool = data.pool;
      renderCurrenciesAndOmens();
      renderItemCard();
      renderPoolList();
      addLog(data.log || "操作完成");
      if (window.PoE2FX && typeof window.PoE2FX.onForgeAction === "function") {
        window.PoE2FX.onForgeAction(action, STATE.item, prevSnap);
      }
      return true;
    } catch (e) {
      addLog("请求异常：" + e.message, true);
      return false;
    }
  }

  function applyEssence() {
    const code = document.getElementById("fg-essence-sel")?.value || "";
    if (!code) return;
    applyAction("essence", code, "");
  }

  function applyRune() {
    const code = document.getElementById("fg-rune-sel")?.value || "";
    if (!code) return;
    applyAction("rune", "", code);
  }

  function undo() {
    if (!STATE.history.length) return;
    STATE.item = STATE.history.pop();
    renderItemCard();
    refreshPool();
    addLog("已撤销上一步操作");
  }

  function saveSnapshot() {
    if (!STATE.item) return;
    STATE.snapshot = clone(STATE.item);
    renderItemCard();
    addLog("已保存当前胚子快照（随时可回档对比分支）");
  }

  function restoreSnapshot() {
    if (!STATE.snapshot) return;
    STATE.history.push(clone(STATE.item));
    STATE.item = clone(STATE.snapshot);
    renderItemCard();
    refreshPool();
    addLog("已恢复到之前保存的快照");
  }

  function buildItemRawText() {
    if (!STATE.item) return "";
    const it = STATE.item;
    const lines = [
      `物品类别: ${it.category}`,
      `稀 有 度: ${({ normal: "普通", magic: "魔法", rare: "稀有", unique: "传奇" })[it.rarity] || "稀有"}`,
      it.item_name || it.base_name,
      it.base_name,
      "--------",
      `物品等级: ${it.item_level}`,
      ...(Number(it.quality || 0) > 0 ? [`品质: +${it.quality}%`] : []),
      ...(Number(it.sockets || 0) > 0 ? [`插槽: ${it.sockets}`] : []),
      "--------",
      ...(it.implicits || []),
      ...(it.runes || []).map(r => `[符文] ${r.name}: ${r.text}`),
      ...(it.vaal_enchant ? [it.vaal_enchant] : []),
      ...(it.prefixes || []).map(m => (m.fractured ? "[破裂] " : "") + m.rolled_text),
      ...(it.suffixes || []).map(m => (m.fractured ? "[破裂] " : "") + m.rolled_text),
    ];
    if (it.corrupted) lines.push("--------", "已腐化");
    return lines.join("\n");
  }

  function copyItemText() {
    const raw = buildItemRawText();
    if (!raw) return;
    navigator.clipboard?.writeText(raw).then(() => addLog("已复制装备纯文本到剪贴板"));
  }

  function exportPoster() {
    const raw = buildItemRawText();
    if (!raw) return;
    if (window.PoE2PlayerHub) {
      window.PoE2PlayerHub.exportRawTextPoster(raw);
    }
  }

  async function importRawText(rawText) {
    const raw = (rawText || "").trim();
    if (!raw) return false;
    try {
      const resp = await fetch("/api/craft/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: raw }),
      });
      const data = await resp.json();
      if (!resp.ok) { addLog(data.detail || "导入失败", true); return false; }
      if (STATE.item) STATE.history.push(clone(STATE.item));
      STATE.item = data.item;
      STATE.pool = data.pool;
      const catSel = document.getElementById("fg-cat");
      if (catSel && STATE.meta?.categories?.includes(STATE.item.category)) {
        catSel.value = STATE.item.category;
        populateBases(STATE.item.category);
        await loadEssencesAndRunes(STATE.item.category);
      }
      const ilvlEl = document.getElementById("fg-ilvl");
      if (ilvlEl) ilvlEl.value = STATE.item.item_level || 82;
      renderCurrenciesAndOmens();
      renderItemCard();
      renderPoolList();
      addLog(`已成功导入装备「${STATE.item.base_name}」到仿真台`);
      return true;
    } catch (e) {
      addLog("导入失败：" + e.message, true);
      return false;
    }
  }

  function _ensureImportModal() {
    let modal = document.getElementById("fg-paste-import-modal");
    if (modal) return modal;
    modal = document.createElement("div");
    modal.id = "fg-paste-import-modal";
    modal.style.cssText = "position:fixed;inset:0;z-index:1200;background:rgba(5,4,8,0.78);backdrop-filter:blur(4px);display:none;align-items:center;justify-content:center;padding:16px";
    modal.innerHTML = `
      <div style="width:100%;max-width:620px;background:#14111A;border:1px solid rgba(216,168,90,0.45);border-radius:12px;box-shadow:0 22px 54px rgba(0,0,0,0.72);overflow:hidden;color:#F2ECE2">
        <div style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;background:#1A1522;border-bottom:1px solid rgba(216,168,90,0.16)">
          <div>
            <div style="font-size:14.5px;font-weight:700;color:#F3D18E">导入游戏内装备（Ctrl+C / Ctrl+Alt+C）</div>
            <div style="font-size:12px;color:#B6AAA0;margin-top:2px">完整保留多行词缀、等阶与前后缀信息，支持国服中文与国际服英文客户端</div>
          </div>
          <button type="button" id="fg-imp-close" style="background:transparent;border:1px solid rgba(255,255,255,0.12);color:#B6AAA0;border-radius:6px;width:28px;height:28px;cursor:pointer;font-size:14px">✕</button>
        </div>
        <div style="padding:14px 16px;display:flex;flex-direction:column;gap:10px">
          <textarea id="fg-imp-textarea" rows="12" placeholder="在游戏内把鼠标移到装备上按 Ctrl+C（或 Ctrl+Alt+C），然后在此处按 Ctrl+V 粘贴完整多行文本..." style="width:100%;box-sizing:border-box;background:#0C0A11;color:#F2ECE2;border:1px solid rgba(216,168,90,0.28);border-radius:8px;padding:10px 12px;font-family:var(--font-mono,monospace);font-size:12.5px;line-height:1.55;resize:vertical;outline:none"></textarea>
          <div id="fg-imp-err" style="display:none;padding:7px 10px;border-radius:6px;background:rgba(214,69,80,0.14);border:1px solid rgba(214,69,80,0.45);color:#FFA1A8;font-size:12px"></div>
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn" id="fg-imp-read-clip" style="font-size:12.5px">📋 从剪贴板一键读取</button>
            <div style="display:flex;gap:8px">
              <button type="button" class="btn" id="fg-imp-cancel" style="font-size:12.5px">取消</button>
              <button type="button" class="btn btn-primary" id="fg-imp-confirm" style="font-size:12.5px">导入做装台 (Ctrl+Enter)</button>
            </div>
          </div>
        </div>
      </div>`;
    document.body.appendChild(modal);

    const ta = modal.querySelector("#fg-imp-textarea");
    const errEl = modal.querySelector("#fg-imp-err");
    const closeFn = () => { modal.style.display = "none"; };
    modal.addEventListener("click", (ev) => { if (ev.target === modal) closeFn(); });
    modal.querySelector("#fg-imp-close").onclick = closeFn;
    modal.querySelector("#fg-imp-cancel").onclick = closeFn;
    modal.querySelector("#fg-imp-read-clip").onclick = async () => {
      errEl.style.display = "none";
      try {
        const clip = await navigator.clipboard.readText();
        if (clip && clip.trim()) {
          ta.value = clip;
          ta.focus();
        } else {
          errEl.textContent = "剪贴板为空，请先在游戏内按 Ctrl+C 复制装备后再试。";
          errEl.style.display = "block";
        }
      } catch (_) {
        errEl.textContent = "浏览器未授予剪贴板读取权限，请直接在上方输入框按 Ctrl+V 粘贴。";
        errEl.style.display = "block";
        ta.focus();
      }
    };
    const submitFn = async () => {
      const txt = (ta.value || "").trim();
      if (!txt) {
        errEl.textContent = "请先粘贴游戏内复制的装备文本。";
        errEl.style.display = "block";
        return;
      }
      errEl.style.display = "none";
      const ok = await importRawText(txt);
      if (ok) {
        ta.value = "";
        closeFn();
      } else {
        errEl.textContent = "导入解析失败，请确认粘贴的是完整的 PoE2 装备文本。";
        errEl.style.display = "block";
      }
    };
    modal.querySelector("#fg-imp-confirm").onclick = submitFn;
    ta.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") closeFn();
      if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") {
        ev.preventDefault();
        submitFn();
      }
    });
    return modal;
  }

  async function openImportModal() {
    const modal = _ensureImportModal();
    const ta = modal.querySelector("#fg-imp-textarea");
    const errEl = modal.querySelector("#fg-imp-err");
    if (errEl) errEl.style.display = "none";
    modal.style.display = "flex";
    if (ta) {
      ta.focus();
      ta.select();
    }
  }

  function switchRightTab(tab) {
    ["bp", "mc", "ai", "pool"].forEach(t => {
      document.getElementById("fgr-tab-" + t)?.classList.toggle("active", t === tab);
      document.getElementById("fgr-pane-" + t)?.classList.toggle("active", t === tab);
    });
    if (tab === "pool") refreshPool();
  }

  function setMcTarget(kw) {
    const inp = document.getElementById("fg-mc-targets");
    if (inp) inp.value = kw || "";
    runMonteCarlo();
  }

  async function runMonteCarlo() {
    const box = document.getElementById("fg-mc-result");
    const btn = document.getElementById("fg-mc-run-btn");
    if (!box) return;
    const cat = STATE.item?.category || document.getElementById("fg-cat")?.value || "法杖";
    const ilvl = Number(STATE.item?.item_level || document.getElementById("fg-ilvl")?.value || 82);
    const strat = document.getElementById("fg-mc-strategy")?.value || "chaos_whittling";
    const rawTargets = (document.getElementById("fg-mc-targets")?.value || "").trim();
    const targets = rawTargets ? rawTargets.split(/[,，、;；]+/).map(s => s.trim()).filter(Boolean) : [];
    const maxTier = Number(document.getElementById("fg-mc-tier")?.value ?? 2);
    const affix = document.getElementById("fg-mc-affix")?.value || "";
    const baseCost = Number(document.getElementById("fg-mc-basecost")?.value || 0);

    if (btn) btn.disabled = true;
    box.innerHTML = '<div style="color:var(--gold-strong);padding:12px">正在跑 2,000 次蒙特卡洛概率模拟并联动实时物价…</div>';
    try {
      const resp = await fetch("/api/craft/monte_carlo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          category: cat,
          item_level: ilvl,
          current_item: STATE.item || null,
          target_keywords: targets,
          affix_filter: affix,
          max_tier: maxTier,
          strategy: strat,
          base_cost_ex: baseCost,
          trials: 2000,
        }),
      });
      const res = await resp.json();
      if (!resp.ok || !res.ok) {
        box.innerHTML = `<div style="color:var(--danger);padding:10px;font-size:12.5px">${esc(res.error || res.detail || "模拟失败")}</div>`;
        return;
      }
      const maxPct = Math.max(1, ...(res.histogram || []).map(h => Number(h.pct || 0)));
      const barsHtml = (res.histogram || []).map(h => `
        <div style="flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;min-width:0" title="${esc(h.label)}：占比 ${h.pct}%（约 ${h.cost_mid_ex} E）">
          <div style="font-size:10px;color:var(--muted)" class="mono-num">${h.pct}%</div>
          <div style="width:100%;height:56px;display:flex;align-items:flex-end">
            <div style="width:100%;height:${Math.max(4, Math.round((h.pct / maxPct) * 52))}px;border-radius:3px 3px 0 0;background:linear-gradient(180deg,#F5C469,#B37A2A)"></div>
          </div>
          <div style="font-size:9.5px;color:var(--dim);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:100%">${esc(h.label)}</div>
        </div>
      `).join("");

      const tdHtml = (res.target_details || []).map(td => `
        <div style="font-size:11.5px;padding:6px 8px;border-radius:6px;background:rgba(255,255,255,.03);border:1px solid var(--border)">
          <div style="display:flex;justify-content:space-between;gap:6px">
            <strong style="color:var(--gold-strong)">${esc(td.keyword)}</strong>
            <span class="mono-num" style="color:#8CECE2">单抽 ${td.single_roll_pct}%（权重 ${td.hit_weight}/${td.total_weight}）</span>
          </div>
          <div style="color:var(--muted);margin-top:2px">${esc(td.sample_text)}</div>
        </div>
      `).join("");

      const brHtml = (res.currency_breakdown || []).map(b => `
        <tr>
          <td>${esc(b.name)}</td>
          <td class="mono-num">${b.unit_ex} E</td>
          <td class="mono-num">×${b.qty_p50}</td>
          <td class="mono-num" style="color:var(--gold-strong)">${b.cost_p50_ex} E</td>
        </tr>
      `).join("");

      const fmtCostMain = (ex, dv) => Number(dv) >= 1 ? `${Number(dv).toLocaleString()} D` : `${Number(ex).toLocaleString()} E`;
      const fmtCostSub = (ex, dv, tr) => Number(dv) >= 1 ? `≈ ${Math.round(Number(ex)).toLocaleString()} E · ${tr}次` : `≈ ${dv} D · ${tr}次`;
      const lowOddsWarn = Number(res.hit_prob_per_try_pct || 0) < 0.05
        ? `<div style="padding:7px 9px;border-radius:6px;background:rgba(248,113,113,.12);border:1px solid rgba(248,113,113,.4);color:#FCA5A5;font-size:11.5px">⚠ 该词缀在当前工艺池中单抽权重极低（${res.hit_prob_per_try_pct}%），纯硬洗期望成本极高，强烈建议直接在市集购买已带此词缀的底材或成品！</div>`
        : "";

      box.innerHTML = `
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:6px">
          <div class="kpi-box" style="padding:7px 8px;border-color:rgba(101,202,138,.4)">
            <div class="kpi-label">欧皇价 (P10)</div>
            <div class="mono-num" style="font-size:14px;font-weight:700;color:#65CA8A">${fmtCostMain(res.cost_ex.p10, res.cost_div.p10)}</div>
            <div class="mono-num" style="font-size:10.5px;color:var(--muted)">${fmtCostSub(res.cost_ex.p10, res.cost_div.p10, res.tries.p10)}</div>
          </div>
          <div class="kpi-box" style="padding:7px 8px;border-color:var(--gold)">
            <div class="kpi-label">中位造价 (P50)</div>
            <div class="mono-num" style="font-size:14px;font-weight:700;color:var(--gold-strong)">${fmtCostMain(res.cost_ex.p50, res.cost_div.p50)}</div>
            <div class="mono-num" style="font-size:10.5px;color:var(--muted)">${fmtCostSub(res.cost_ex.p50, res.cost_div.p50, res.tries.p50)}</div>
          </div>
          <div class="kpi-box" style="padding:7px 8px;border-color:rgba(248,113,113,.45)">
            <div class="kpi-label">非洲止损 (P90)</div>
            <div class="mono-num" style="font-size:14px;font-weight:700;color:#FCA5A5">${fmtCostMain(res.cost_ex.p90, res.cost_div.p90)}</div>
            <div class="mono-num" style="font-size:10.5px;color:var(--muted)">${fmtCostSub(res.cost_ex.p90, res.cost_div.p90, res.tries.p90)}</div>
          </div>
        </div>
        ${lowOddsWarn}
        <div style="padding:8px 10px;border-radius:7px;background:rgba(216,168,90,.09);border:1px solid rgba(216,168,90,.35);font-size:12px;line-height:1.55;color:var(--text)">
          <strong>单次命中率 ${res.hit_prob_per_try_pct}%</strong>（均值 ${res.tries.avg} 次 · 汇率 1D≈${res.divine_to_exalted}E）<br/>${esc(res.stop_loss_advice)}
        </div>
        <div style="padding:8px 10px;border-radius:7px;background:var(--bg);border:1px solid var(--border)">
          <div style="font-size:11px;color:var(--dim);margin-bottom:6px">2,000 次模拟尝试次数分布</div>
          <div style="display:flex;gap:4px;align-items:flex-end">${barsHtml}</div>
        </div>
        ${tdHtml}
        <div style="border:1px solid var(--border);border-radius:7px;overflow:hidden">
          <table class="wallet-table" style="font-size:11.5px">
            <thead><tr><th>通货/成本项</th><th>实时单价</th><th>P50用量</th><th>P50小计</th></tr></thead>
            <tbody>${brHtml}</tbody>
          </table>
        </div>
      `;
    } catch (e) {
      box.innerHTML = `<div style="color:var(--danger);padding:10px">模拟请求失败：${esc(e.message)}</div>`;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  /* ==================== AI 引导式分步做装蓝图 ==================== */
  const _BP_TARGET_INTENT_RE = /(目标|怎么做|怎么制作|双工艺|反推|制作|做装|成品|攻略|路线|流程|步骤)/;
  let _bpRawEventsBound = false;

  function _estimateExplicitModCount(rawText) {
    const txt = String(rawText || "").trim();
    if (!txt) return 0;
    const blocks = txt.split(/\r?\n-{4,}\r?\n/).map(b => b.trim()).filter(Boolean);
    const isMetaOrStatus = (ln) => {
      if (!ln) return true;
      if (ln.startsWith("{") || ln.startsWith("---")) return true;
      if (/^(已腐化|已圣化|未鉴定|已镜像|Corrupted|Sanctified|Unidentified|Mirrored|Split)$/i.test(ln)) return true;
      if (/\((implicit|enchant|rune|scourge)\)/i.test(ln)) return true;
      if (/[:：]/.test(ln)) return true;
      return false;
    };
    for (let i = blocks.length - 1; i >= 0; i--) {
      if (blocks.length > 1 && i === 0) continue;
      const lines = blocks[i].split(/\r?\n/).map(s => s.trim()).filter(Boolean);
      const mods = lines.filter(ln => !isMetaOrStatus(ln));
      if (mods.length > 0) return mods.length;
    }
    return txt.split(/\r?\n/).map(s => s.trim()).filter(ln => !isMetaOrStatus(ln)).length;
  }

  function _renderBpAutoHint(msg) {
    const wrap = document.getElementById("fg-bp-raw-wrap");
    if (!wrap) return;
    let hintEl = document.getElementById("fg-bp-auto-hint");
    if (!msg) {
      if (hintEl) hintEl.style.display = "none";
      return;
    }
    if (!hintEl) {
      hintEl = document.createElement("div");
      hintEl.id = "fg-bp-auto-hint";
      hintEl.style.cssText = "margin-top:6px;padding:6px 9px;border-radius:6px;background:rgba(216,168,90,.12);border:1px solid rgba(216,168,90,.42);color:#F3D18E;font-size:11.5px;line-height:1.45";
      wrap.appendChild(hintEl);
    }
    hintEl.textContent = msg;
    hintEl.style.display = "block";
  }

  function _bindBpRawAutoDetect() {
    if (_bpRawEventsBound) return;
    const rawInp = document.getElementById("fg-bp-raw");
    if (!rawInp) return;
    _bpRawEventsBound = true;
    const onRawChange = () => {
      const val = (rawInp.value || "").trim();
      if (!val) {
        STATE.bpManualContinueOverride = false;
        _renderBpAutoHint("");
        return;
      }
      const modCnt = _estimateExplicitModCount(val);
      if (STATE.bpMode === "continue_base" && modCnt >= 5 && !STATE.bpManualContinueOverride) {
        setBlueprintMode("reverse_finished", { auto: true });
        _renderBpAutoHint(`✨ 检测到您贴入的是 ${modCnt} 词成品装备，已自动切换为「成品反推做法」模式（如确需当作半成品继续改造，可点回「半成品底子续做」）`);
      } else if (modCnt < 5) {
        _renderBpAutoHint("");
      }
    };
    rawInp.addEventListener("input", onRawChange);
    rawInp.addEventListener("paste", () => {
      STATE.bpManualContinueOverride = false;
      setTimeout(onRawChange, 0);
    });
  }

  function setBlueprintMode(mode, opts = {}) {
    STATE.bpMode = mode;
    if (!opts.auto) {
      STATE.bpManualContinueOverride = mode === "continue_base";
      if (mode !== "reverse_finished") _renderBpAutoHint("");
    }
    ["reverse_finished", "continue_base", "from_scratch"].forEach(m => {
      document.getElementById("fg-bpm-" + m)?.classList.toggle("active", m === mode);
    });
    const rawWrap = document.getElementById("fg-bp-raw-wrap");
    const rawInp = document.getElementById("fg-bp-raw");
    const goalInp = document.getElementById("fg-bp-goal");
    if (rawWrap) {
      rawWrap.style.display = mode === "from_scratch" ? "none" : "block";
    }
    if (rawInp) {
      rawInp.placeholder = mode === "reverse_finished"
        ? "粘贴你在市集/视频看到的【成品神装】装备文本，智能助手将反推从白底开始最省通货的做法…"
        : "可选：粘贴你手上的【半成品底子装】装备文本（留空则直接分析中间仿真台当前装备；贴入 5–6 词成品将自动切为成品反推）…";
    }
    if (goalInp) {
      goalInp.placeholder = mode === "reverse_finished"
        ? "可选补充：如「目标装备使用双工艺方式制作」或「只要核心 4 词缀即可」"
        : "描述想做成什么样的成品，如：+4 闪电法术等级 + 高法伤 + 施法速度 + 暴击率";
    }
  }

  function renderBlueprint() {
    const box = document.getElementById("fg-bp-result");
    if (!box) return;
    const bp = STATE.blueprint;
    if (!bp) {
      box.innerHTML = '<div class="forge-bp-empty">选择上方模式，点击「智能生成分步做装蓝图」——将调用本地词缀权重池与 29 种预兆库，为你拆解出可逐一试砸的步骤卡片。</div>';
      return;
    }

    const verdictCls = bp.worth_crafting ? "ok" : "warn";
    const verdictTxt = bp.worth_crafting ? "值得制作" : "建议止损 / 换底材";
    const autoNoteHtml = STATE.bpAutoModeNote
      ? `<div style="margin-bottom:8px;padding:7px 10px;border-radius:7px;background:rgba(216,168,90,.12);border:1px solid rgba(216,168,90,.42);color:#F3D18E;font-size:12px;line-height:1.45">✨ ${esc(STATE.bpAutoModeNote)}</div>`
      : "";
    let html = `
      ${autoNoteHtml}
      <div class="bp-verdict-card">
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px">
          <span class="bp-badge ${verdictCls}">${verdictTxt}</span>
          ${bp.estimated_cost ? `<span class="mono-num" style="font-size:12px;color:var(--gold-strong)">${esc(bp.estimated_cost)}</span>` : ""}
        </div>
        <div style="font-size:13px;color:var(--text);line-height:1.55;margin-bottom:6px">${esc(bp.summary || "")}</div>
        ${bp.stop_loss_tip ? `<div style="font-size:12px;color:var(--muted);border-top:1px solid var(--border-subtle);padding-top:6px"><strong style="color:var(--danger)">止损线：</strong>${esc(bp.stop_loss_tip)}</div>` : ""}
      </div>`;

    const steps = bp.steps || [];
    if (steps.length) {
      html += steps.map((st, idx) => {
        const stepNum = String(st.step || (idx + 1)).padStart(2, "0");
        const omenBadges = (st.omen_names || []).map(nm => `<span class="bp-chip omen">+ ${esc(nm)}</span>`).join("");
        const extraChip = st.essence_name
          ? `<span class="bp-chip extra">精华：${esc(st.essence_name)}</span>`
          : (st.rune_name ? `<span class="bp-chip extra">符文：${esc(st.rune_name)}</span>` : "");
        const execBtn = st.executable
          ? `<button class="btn btn-primary" style="padding:4px 10px;font-size:12px;flex-shrink:0" onclick="ForgeSim.executeBlueprintStep(${idx})">按此步试砸</button>`
          : `<span class="mono-num" style="font-size:12px;color:var(--dim)">手动参考</span>`;
        return `
          <div class="bp-step-card">
            <div class="bp-step-hdr">
              <div style="display:flex;align-items:center;gap:8px;min-width:0">
                <span class="bp-step-idx mono-num">${stepNum}</span>
                <strong style="font-size:13px;color:var(--text)">${esc(st.title)}</strong>
              </div>
              ${execBtn}
            </div>
            <div class="bp-chip-row">
              <span class="bp-chip action">${esc(st.action_label)}</span>
              ${omenBadges}${extraChip}
              ${st.odds_note ? `<span class="bp-chip odds mono-num">${esc(st.odds_note)}</span>` : ""}
            </div>
            ${st.goal ? `<div class="bp-line"><span class="bp-k">目标</span><span>${esc(st.goal)}</span></div>` : ""}
            ${st.reason ? `<div class="bp-line"><span class="bp-k">原理</span><span>${esc(st.reason)}</span></div>` : ""}
            ${st.fallback ? `<div class="bp-line fallback"><span class="bp-k">歪了</span><span>${esc(st.fallback)}</span></div>` : ""}
          </div>`;
      }).join("");
      html += `<button class="btn btn-gold-outline" style="width:100%;margin-top:4px" onclick="ForgeSim.replanAfterBrick()">砸歪了？让 AI 基于当前最新胚子重新挽救规划</button>`;
    } else if (STATE.blueprintRaw) {
      html += `<div class="forge-ai-output md">${typeof renderMarkdown === "function" ? renderMarkdown(STATE.blueprintRaw) : esc(STATE.blueprintRaw)}</div>`;
    }
    box.innerHTML = html;
    if (window.PoE2Markdown && typeof window.PoE2Markdown.bind === "function") {
      window.PoE2Markdown.bind(box, { rawMd: STATE.blueprintRaw || "" });
    }
  }

  let BP_ABORT_CTRL = null;
  let BP_ACTIVE_REQ_ID = "";

  function stopBlueprint() {
    if (BP_ABORT_CTRL) {
      try { BP_ABORT_CTRL.abort(); } catch (_) {}
      BP_ABORT_CTRL = null;
    }
    if (BP_ACTIVE_REQ_ID) {
      fetch("/api/chat/cancel", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ request_id: BP_ACTIVE_REQ_ID }),
      }).catch(() => {});
      BP_ACTIVE_REQ_ID = "";
    }
  }

  async function generateBlueprint(overrideMode = null) {
    if (STATE.bpBusy) return;
    const freeBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
    if (typeof CURRENT_USER !== "undefined" && !CURRENT_USER && !freeBeta) {
      if (typeof openAuthModal === "function") openAuthModal("login");
      return;
    }
    let mode = overrideMode || STATE.bpMode;
    const rawText = (document.getElementById("fg-bp-raw")?.value || "").trim();
    const goalText = (document.getElementById("fg-bp-goal")?.value || document.getElementById("fg-goal")?.value || "").trim();
    const budgetText = (document.getElementById("fg-bp-budget")?.value || "").trim();
    STATE.bpAutoModeNote = "";

    const estMods = rawText ? _estimateExplicitModCount(rawText) : 0;
    const isTargetIntent = !goalText || _BP_TARGET_INTENT_RE.test(goalText);
    if (!overrideMode && mode === "continue_base" && rawText && estMods >= 5 && isTargetIntent) {
      mode = "reverse_finished";
      STATE.bpAutoModeNote = `检测到您贴入的是 ${estMods} 词成品装备，已自动切换为「成品反推做装路线」模式`;
      setBlueprintMode("reverse_finished", { auto: true });
      _renderBpAutoHint(`✨ ${STATE.bpAutoModeNote}`);
    }

    const hasLiveMods = STATE.item && ((STATE.item.prefixes || []).length + (STATE.item.suffixes || []).length + (STATE.item.unique_mods || []).length) > 0;
    if (mode === "reverse_finished" && !rawText && !hasLiveMods) {
      addLog("成品反推模式请先粘贴成品文本、上传截图、从 PoB2 选取或手动录入词缀", true);
      return;
    }

    if (mode === "continue_base" && rawText) {
      await importRawText(rawText);
    }

    STATE.bpBusy = true;
    BP_ABORT_CTRL = new AbortController();
    BP_ACTIVE_REQ_ID = "";
    const btn = document.getElementById("fg-bp-gen-btn");
    const metaEl = document.getElementById("fg-bp-meta");
    const box = document.getElementById("fg-bp-result");
    if (btn) btn.disabled = true;
    if (metaEl) metaEl.textContent = "";

    const t0 = Date.now();
    const stepsLog = ["正在提交做装蓝图任务…"];
    let streamedRaw = "";
    let packagingJson = false;

    const renderLiveProgress = () => {
      if (!box) return;
      const elapsed = ((Date.now() - t0) / 1000).toFixed(1);
      const fenceIdx = streamedRaw.indexOf("```");
      const visibleProse = (fenceIdx >= 0 ? streamedRaw.slice(0, fenceIdx) : streamedRaw).trim();
      if (fenceIdx >= 0 && !packagingJson) {
        packagingJson = true;
        stepsLog.push("正在封装可执行步骤卡片（做装蓝图）…");
      }
      box.innerHTML = `
        <div class="bp-stream-card">
          <div class="bp-stream-hdr">
            <div style="display:flex;align-items:center;gap:8px">
              <span class="status-indicator"></span>
              <strong style="font-size:13px;color:var(--gold-strong)">AI 实时推演做装蓝图</strong>
            </div>
            <div style="display:flex;align-items:center;gap:6px">
              <span class="progress-timer" id="fg-bp-timer">${elapsed}s</span>
              <button class="btn btn-danger" style="padding:3px 9px;font-size:12px" onclick="ForgeSim.stopBlueprint()">中止</button>
            </div>
          </div>
          <div class="bp-stream-steps">
            ${stepsLog.slice(-5).map((s, i, arr) => `<div class="bp-stream-step ${i === arr.length - 1 ? "latest" : ""}">▸ ${esc(s)}</div>`).join("")}
          </div>
          ${visibleProse ? `<div class="bp-stream-preview">${esc(visibleProse)}</div>` : ""}
        </div>`;
    };

    renderLiveProgress();
    const timerId = setInterval(() => {
      const tEl = document.getElementById("fg-bp-timer");
      if (tEl) tEl.textContent = `${((Date.now() - t0) / 1000).toFixed(1)}s`;
    }, 100);

    try {
      const resp = await fetch("/api/craft/ai_blueprint/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: BP_ABORT_CTRL.signal,
        body: JSON.stringify({
          mode,
          item: (mode === "reverse_finished" && rawText) ? null : STATE.item,
          raw_item_text: rawText,
          goal_text: goalText,
          preferences: privatePrefs,
          budget_text: budgetText,
          model_slug: typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "",
        }),
      });
      if (!resp.ok) {
        const j = await resp.json().catch(() => ({}));
        if (box) box.innerHTML = `<div style="color:var(--danger);font-size:13px">${esc(j.detail || "生成蓝图失败")}</div>`;
        if (resp.status === 401 && typeof openAuthModal === "function") openAuthModal("login");
        if (resp.status === 402 && typeof openWalletModal === "function") openWalletModal(true);
        if (resp.status === 429 && typeof CURRENT_USER !== "undefined" && !CURRENT_USER && typeof openAuthModal === "function") openAuthModal("register");
        return;
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";
      let doneData = null;
      let errText = "";

      const onBlock = (blk) => {
        let ev = "message";
        const ds = [];
        for (const ln of blk.split(/\r?\n/)) {
          if (!ln || ln.startsWith(":")) continue;
          if (ln.startsWith("event:")) ev = ln.slice(6).trim();
          else if (ln.startsWith("data:")) ds.push(ln.slice(5).trim());
        }
        if (!ds.length) return;
        let obj = null;
        try { obj = JSON.parse(ds.join("\n")); } catch (_) { return; }
        if (ev === "meta") {
          if (obj.request_id) BP_ACTIVE_REQ_ID = obj.request_id;
          if (obj.auto_mode_note) {
            STATE.bpAutoModeNote = obj.auto_mode_note;
            _renderBpAutoHint(`✨ ${obj.auto_mode_note}`);
          }
          if (obj.mode && obj.mode !== STATE.bpMode) {
            setBlueprintMode(obj.mode, { auto: true });
          }
        } else if (ev === "progress" && obj.text) {
          stepsLog.push(obj.text);
          renderLiveProgress();
        } else if (ev === "delta" && obj.text) {
          streamedRaw += obj.text;
          renderLiveProgress();
        } else if (ev === "done") {
          doneData = obj;
        } else if (ev === "error") {
          errText = obj.error || "生成失败";
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buf.indexOf("\n\n")) !== -1) {
          onBlock(buf.slice(0, idx));
          buf = buf.slice(idx + 2);
        }
      }
      if (buf.trim()) onBlock(buf);

      if (errText) {
        if (box) box.innerHTML = `<div style="color:var(--danger);font-size:13px">${esc(errText)}</div>`;
        return;
      }
      if (doneData) {
        const effectiveMode = doneData.mode || mode;
        if (doneData.auto_mode_note) {
          STATE.bpAutoModeNote = doneData.auto_mode_note;
          _renderBpAutoHint(`✨ ${doneData.auto_mode_note}`);
        }
        if (effectiveMode !== STATE.bpMode) {
          setBlueprintMode(effectiveMode, { auto: true });
        }
        STATE.blueprint = doneData.blueprint;
        STATE.blueprintRaw = doneData.raw_reply || "";
        renderBlueprint();

        const b = doneData.billing || {};
        if (b.quota && typeof applyQuotaUpdate === "function") applyQuotaUpdate(b.quota);
        if (b.balance_cny != null && typeof CURRENT_USER !== "undefined" && CURRENT_USER) {
          CURRENT_USER.balance_cny = b.balance_cny;
          if (typeof renderAuthUI === "function") renderAuthUI();
        }
        if (metaEl) {
          const isBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
          const q = b.quota;
          metaEl.textContent = isBeta
            ? `耗时 ${doneData.elapsed_sec || 0}秒 · 公测免费` + (q ? `（今日剩 ${q.remaining_today}/${q.daily_limit} 次）` : "")
            : (b.cost_cny != null ? `耗时 ${doneData.elapsed_sec || 0}秒 · 令牌 ${b.prompt_tokens || 0}+${b.completion_tokens || 0} · 本次消费 ¥${Number(b.cost_cny).toFixed(4)}` : "");
        }
        if (box && typeof window.buildAiFeedbackWidget === "function") {
          const fbQuestion = buildCraftFeedbackQuestion({
            mode: effectiveMode,
            requestedMode: mode,
            autoModeNote: STATE.bpAutoModeNote,
            goalText,
            rawText,
            item: STATE.item,
          });
          const fb = window.buildAiFeedbackWidget({
            scene: "craft",
            question: fbQuestion,
            answer: STATE.blueprintRaw || JSON.stringify(STATE.blueprint || {}),
            toolTrace: doneData.tool_trace || [],
            modelSlug: typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "",
          });
          const fbWrap = document.createElement("div");
          fbWrap.style.marginTop = "10px";
          fbWrap.appendChild(fb.bar);
          fbWrap.appendChild(fb.drawer);
          box.appendChild(fbWrap);
        }
        addLog(`智能蓝图已生成（${doneData.elapsed_sec || 0}秒，共 ${(doneData.blueprint?.steps || []).length} 步），可点击每步「按此步试砸」`);
      }
    } catch (e) {
      if (e && e.name === "AbortError") {
        if (box) box.innerHTML = '<div class="forge-bp-empty">已手动中止生成蓝图。</div>';
        addLog("已中止 AI 蓝图生成");
      } else {
        if (box) box.innerHTML = `<div style="color:var(--danger)">请求失败：${esc(e.message)}</div>`;
      }
    } finally {
      clearInterval(timerId);
      BP_ABORT_CTRL = null;
      BP_ACTIVE_REQ_ID = "";
      STATE.bpBusy = false;
      if (btn) btn.disabled = false;
    }
  }

  function buildCraftFeedbackQuestion({ mode = "", requestedMode = "", autoModeNote = "", goalText = "", rawText = "", item = null } = {}) {
    const parts = [`[mode=${mode || STATE.bpMode || "continue_base"}]`];
    if (requestedMode && requestedMode !== mode) {
      parts.push(`[requested_mode=${requestedMode}]`);
    }
    if (autoModeNote) {
      parts.push(`[auto_note=${autoModeNote}]`);
    }
    if (goalText) {
      parts.push(`目标要求: ${goalText}`);
    }
    if (rawText) {
      parts.push(`粘贴装备文本:\n${rawText}`);
    } else if (item) {
      const mods = [...(item.prefixes || []), ...(item.suffixes || [])]
        .map(m => `[${m.affix_type || "?"}] ${m.rolled_text || m.template_text || ""}`)
        .join("；");
      parts.push(`仿真台装备: ${item.base_name || item.category || ""} (iLvl ${item.item_level || 82}, +${item.quality || 0}%) ${mods}`);
    }
    return parts.join("\n").slice(0, 4000);
  }

  async function submitCraftFeedback({ rating = -1, category = "craft_logic", comment = "" } = {}) {
    const rawText = (document.getElementById("fg-bp-raw")?.value || "").trim();
    const goalText = (document.getElementById("fg-bp-goal")?.value || document.getElementById("fg-goal")?.value || "").trim();
    const question = buildCraftFeedbackQuestion({
      mode: STATE.bpMode,
      autoModeNote: STATE.bpAutoModeNote,
      goalText,
      rawText,
      item: STATE.item,
    });
    const resp = await fetch("/api/ai/feedback", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scene: "craft",
        rating,
        category,
        comment,
        question,
        answer: String(STATE.blueprintRaw || JSON.stringify(STATE.blueprint || {})).slice(0, 8000),
        tool_trace: [],
        model_slug: typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "",
      }),
    });
    return resp.json().catch(() => ({ ok: resp.ok }));
  }

  async function executeBlueprintStep(idx) {
    const steps = STATE.blueprint?.steps || [];
    const st = steps[idx];
    if (!st || !st.executable) return;
    // 自动勾选该步骤建议的预兆
    STATE.activeOmens.clear();
    (st.omens || []).forEach(oid => STATE.activeOmens.add(oid));
    renderCurrenciesAndOmens();

    let essCode = "";
    let runeCode = "";
    if (st.action_id === "essence") {
      const want = (st.essence_name || "").trim();
      const wantPerf = want.includes("完美") || want.includes("合金") || ["深渊精华", "浮夸精华", "极恐精华", "谵妄精华", "错乱精华", "裂隙精华"].some(k => want.includes(k));
      const found =
        STATE.essences.find(e => want && e.name === want) ||
        STATE.essences.find(e => want && (Boolean(e.is_perfect) === wantPerf) && (e.name.includes(want) || want.includes(e.name))) ||
        STATE.essences.find(e => want && (e.name.includes(want) || want.includes(e.name))) ||
        STATE.essences[0];
      essCode = found ? found.code : (document.getElementById("fg-essence-sel")?.value || "");
    } else if (st.action_id === "rune") {
      const want = (st.rune_name || "").trim();
      const found =
        STATE.runes.find(r => want && r.name === want) ||
        STATE.runes.find(r => want && (r.name.includes(want) || r.text.includes(want))) ||
        STATE.runes[0];
      runeCode = found ? found.code : (document.getElementById("fg-rune-sel")?.value || "");
    }
    await applyAction(st.action_id, essCode, runeCode);
  }

  function replanAfterBrick() {
    setBlueprintMode("continue_base");
    const rawInp = document.getElementById("fg-bp-raw");
    if (rawInp) rawInp.value = "";
    generateBlueprint("continue_base");
  }

  /* ==================== AI 自由追问（流式） ==================== */
  async function buildAiPrompt(kind) {
    const goal = (document.getElementById("fg-goal")?.value || document.getElementById("fg-bp-goal")?.value || "").trim();
    const res = await fetch("/api/craft/ai_prompt", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ item: STATE.item, goal_text: goal }),
    }).then(r => r.json());
    let prompt = res.prompt || "";
    if (kind === "plan") {
      prompt += "\n\n【额外要求】请重点给出从白装底材到理想毕业装的完整分步做装路线（包含每个阶段用什么通货/精华/预兆/破裂/亵渎及止损点）。";
    } else if (kind === "custom") {
      const q = (document.getElementById("fg-ai-custom")?.value || "").trim();
      if (q) prompt += `\n\n【我的补充问题】${q}`;
    }
    return prompt;
  }

  async function askAdvisor(kind) {
    if (!STATE.item || STATE.aiBusy) return;
    const freeBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
    if (typeof CURRENT_USER !== "undefined" && !CURRENT_USER && !freeBeta) {
      if (typeof openAuthModal === "function") openAuthModal("login");
      return;
    }
    switchRightTab("ai");
    STATE.aiBusy = true;
    const out = document.getElementById("fg-ai-output");
    const meta = document.getElementById("fg-ai-meta");
    const btn = document.getElementById("fg-ai-next-btn");
    if (btn) btn.disabled = true;
    out.innerHTML = '<div style="color:var(--muted)">正在连接 AI 做装军师并查询权重池…</div>';
    if (meta) meta.textContent = "";

    try {
      const prompt = await buildAiPrompt(kind);
      const resp = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          preferences: privatePrefs,
          messages: [{ role: "user", content: prompt }],
          model_slug: typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "",
          mode: "single",
          concise: true,
        }),
      });
      if (!resp.ok) {
        const j = await resp.json().catch(() => ({}));
        out.innerHTML = `<div style="color:var(--danger)">${esc(j.detail || resp.statusText)}</div>`;
        if (resp.status === 401 && typeof openAuthModal === "function") openAuthModal("login");
        if (resp.status === 402 && typeof openWalletModal === "function") openWalletModal(true);
        return;
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";
      let streamed = "";
      let doneData = null;
      let errText = "";

      const onBlock = (blk) => {
        let ev = "message";
        const ds = [];
        for (const ln of blk.split(/\r?\n/)) {
          if (!ln || ln.startsWith(":")) continue;
          if (ln.startsWith("event:")) ev = ln.slice(6).trim();
          else if (ln.startsWith("data:")) ds.push(ln.slice(5).trim());
        }
        if (!ds.length) return;
        let obj = null;
        try { obj = JSON.parse(ds.join("\n")); } catch (_) { return; }
        if (ev === "progress" && !streamed) {
          out.innerHTML = `<div style="color:var(--muted)">▸ ${esc(obj.text)}</div>`;
        } else if (ev === "delta" && obj.text) {
          streamed += obj.text;
          out.style.whiteSpace = "pre-wrap";
          out.textContent = streamed;
          out.scrollTop = out.scrollHeight;
        } else if (ev === "done") {
          doneData = obj;
        } else if (ev === "error") {
          errText = obj.error || "分析失败";
        }
      };

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        let idx;
        while ((idx = buf.indexOf("\n\n")) !== -1) {
          onBlock(buf.slice(0, idx));
          buf = buf.slice(idx + 2);
        }
      }
      if (buf.trim()) onBlock(buf);

      out.style.whiteSpace = "";
      if (errText) {
        out.innerHTML = `<div style="color:var(--danger)">${esc(errText)}</div>`;
      } else if (doneData) {
        const mdText = doneData.reply || streamed || "（空回复）";
        out.classList.add("md");
        out.innerHTML = typeof renderMarkdown === "function" ? renderMarkdown(mdText) : esc(mdText).replace(/\n/g, "<br/>");
        if (window.PoE2Markdown && typeof window.PoE2Markdown.bind === "function") {
          window.PoE2Markdown.bind(out, { rawMd: mdText });
        }
        const b = doneData.billing || {};
        if (b.quota && typeof applyQuotaUpdate === "function") applyQuotaUpdate(b.quota);
        if (b.balance_cny != null && typeof CURRENT_USER !== "undefined" && CURRENT_USER) {
          CURRENT_USER.balance_cny = b.balance_cny;
          if (typeof renderAuthUI === "function") renderAuthUI();
        }
        if (meta) {
          const isBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
          const q = b.quota;
          meta.textContent = isBeta
            ? `耗时 ${doneData.elapsed_sec || 0}秒 · 公测免费` + (q ? `（今日剩 ${q.remaining_today}/${q.daily_limit} 次）` : "")
            : (b.cost_cny != null ? `耗时 ${doneData.elapsed_sec || 0}秒 · 令牌 ${b.prompt_tokens || 0}+${b.completion_tokens || 0} · 本次消费 ¥${Number(b.cost_cny).toFixed(4)}` : "");
        }
      }
    } catch (e) {
      out.innerHTML = `<div style="color:var(--danger)">请求失败：${esc(e.message)}</div>`;
    } finally {
      STATE.aiBusy = false;
      if (btn) btn.disabled = false;
    }
  }

  async function sendToFullChat() {
    if (!STATE.item) return;
    const prompt = await buildAiPrompt("next");
    if (typeof switchWorkspace === "function") switchWorkspace("chat");
    const inp = document.getElementById("chat-input");
    if (inp) {
      inp.value = prompt;
      inp.focus();
    }
    if (typeof sendChat === "function") sendChat();
  }

  /* ==================== 1) 装备截图 AI 视觉识别导入 ==================== */
  let OCR_DATA_URL = "";
  let OCR_BUSY = false;

  function _setOcrImage(dataUrl) {
    OCR_DATA_URL = dataUrl || "";
    const prev = document.getElementById("fg-ocr-preview");
    const b1 = document.getElementById("fg-ocr-load-btn");
    const b2 = document.getElementById("fg-ocr-bp-btn");
    const st = document.getElementById("fg-ocr-status");
    if (prev) {
      prev.src = OCR_DATA_URL;
      prev.style.display = OCR_DATA_URL ? "inline-block" : "none";
    }
    if (b1) b1.disabled = !OCR_DATA_URL;
    if (b2) b2.disabled = !OCR_DATA_URL;
    if (st && OCR_DATA_URL) st.textContent = "截图已载入，点击下方按钮开始 AI 视觉识别词缀。";
  }

  function _readImageFile(file) {
    if (!file || !file.type || !file.type.startsWith("image/")) {
      const st = document.getElementById("fg-ocr-status");
      if (st) st.innerHTML = '<span style="color:var(--danger)">请上传常见图片格式文件（支持无损/压缩图片）</span>';
      return;
    }
    if (file.size > 5.5 * 1024 * 1024) {
      const st = document.getElementById("fg-ocr-status");
      if (st) st.innerHTML = '<span style="color:var(--danger)">图片过大（请裁剪装备悬浮窗至 5MB 以内）</span>';
      return;
    }
    const reader = new FileReader();
    reader.onload = () => _setOcrImage(String(reader.result || ""));
    reader.readAsDataURL(file);
  }

  function _onOcrPaste(ev) {
    const modal = document.getElementById("forge-ocr-modal");
    if (!modal || !modal.classList.contains("open")) return;
    const items = ev.clipboardData?.items || [];
    for (const it of items) {
      if (it.type && it.type.startsWith("image/")) {
        const f = it.getAsFile();
        if (f) {
          ev.preventDefault();
          _readImageFile(f);
          break;
        }
      }
    }
  }

  let _ocrEventsBound = false;
  function _bindOcrEvents() {
    if (_ocrEventsBound) return;
    _ocrEventsBound = true;
    document.addEventListener("paste", _onOcrPaste);
    const drop = document.getElementById("fg-ocr-drop");
    if (drop) {
      drop.addEventListener("dragover", e => { e.preventDefault(); drop.classList.add("dragover"); });
      drop.addEventListener("dragleave", () => drop.classList.remove("dragover"));
      drop.addEventListener("drop", e => {
        e.preventDefault();
        drop.classList.remove("dragover");
        const f = e.dataTransfer?.files?.[0];
        if (f) _readImageFile(f);
      });
    }
  }

  function openOcrModal() {
    _bindOcrEvents();
    const m = document.getElementById("forge-ocr-modal");
    if (m) m.classList.add("open");
    const st = document.getElementById("fg-ocr-status");
    if (st && !OCR_DATA_URL) st.textContent = "等待上传或直接粘贴装备截图…";
  }

  function closeOcrModal() {
    const m = document.getElementById("forge-ocr-modal");
    if (m) m.classList.remove("open");
  }

  function onOcrFileSelect(ev) {
    const f = ev.target?.files?.[0];
    if (f) _readImageFile(f);
    if (ev.target) ev.target.value = "";
  }

  async function _applyImportedItem(newItem, newPool, logMsg) {
    if (STATE.item) STATE.history.push(clone(STATE.item));
    STATE.item = newItem;
    STATE.pool = newPool || null;
    const catSel = document.getElementById("fg-cat");
    if (catSel && STATE.meta?.categories?.includes(STATE.item.category)) {
      catSel.value = STATE.item.category;
      populateBases(STATE.item.category);
      const baseSel = document.getElementById("fg-base");
      if (baseSel && STATE.item.base_name) {
        const matchOpt = [...baseSel.options].find(o => o.value === STATE.item.base_name);
        if (matchOpt) baseSel.value = matchOpt.value;
      }
      await loadEssencesAndRunes(STATE.item.category);
    }
    const ilvlEl = document.getElementById("fg-ilvl");
    if (ilvlEl) ilvlEl.value = STATE.item.item_level || 82;
    renderCurrenciesAndOmens();
    renderItemCard();
    if (STATE.pool) renderPoolList(); else refreshPool();
    addLog(logMsg);
  }

  async function submitOcrImage(autoBlueprint) {
    if (!OCR_DATA_URL || OCR_BUSY) return;
    const freeBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
    if (typeof CURRENT_USER !== "undefined" && !CURRENT_USER && !freeBeta) {
      closeOcrModal();
      if (typeof openAuthModal === "function") openAuthModal("login");
      return;
    }
    OCR_BUSY = true;
    const b1 = document.getElementById("fg-ocr-load-btn");
    const b2 = document.getElementById("fg-ocr-bp-btn");
    const st = document.getElementById("fg-ocr-status");
    if (b1) b1.disabled = true;
    if (b2) b2.disabled = true;
    if (st) st.textContent = "正在调用主力视觉模型识别装备词缀（约 3~8 秒）…";

    try {
      const resp = await fetch("/api/craft/import_image", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          image_data_url: OCR_DATA_URL,
          model_slug: typeof ACTIVE_MODEL_SLUG !== "undefined" ? ACTIVE_MODEL_SLUG : "",
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        if (st) st.innerHTML = `<span style="color:var(--danger)">${esc(data.detail || "截图识别失败")}</span>`;
        if (resp.status === 401 && typeof openAuthModal === "function") openAuthModal("login");
        if (resp.status === 402 && typeof openWalletModal === "function") openWalletModal(true);
        return;
      }
      const b = data.billing || {};
      if (b.quota && typeof applyQuotaUpdate === "function") applyQuotaUpdate(b.quota);
      if (b.balance_cny != null && typeof CURRENT_USER !== "undefined" && CURRENT_USER) {
        CURRENT_USER.balance_cny = b.balance_cny;
        if (typeof renderAuthUI === "function") renderAuthUI();
      }
      const isBeta = typeof isFreeBetaMode === "function" ? isFreeBetaMode() : true;
      await _applyImportedItem(
        data.item,
        data.pool,
        isBeta
          ? `已通过截图识别装载装备「${data.item.item_name || data.item.base_name}」（免费不扣今日次数）`
          : `已通过截图识别装载装备「${data.item.item_name || data.item.base_name}」（消费 ¥${Number(b.cost_cny || 0).toFixed(4)}）`
      );
      closeOcrModal();
      if (autoBlueprint) {
        switchRightTab("bp");
        const rawInp = document.getElementById("fg-bp-raw");
        if (rawInp) rawInp.value = "";
        generateBlueprint();
      }
    } catch (e) {
      if (st) st.innerHTML = `<span style="color:var(--danger)">请求失败：${esc(e.message)}</span>`;
    } finally {
      OCR_BUSY = false;
      if (b1) b1.disabled = !OCR_DATA_URL;
      if (b2) b2.disabled = !OCR_DATA_URL;
    }
  }

  /* ==================== 2) 手动录入 / 编辑词缀器 ==================== */
  let MANUAL_SEARCH_ITEMS = [];
  let _manSearchTimer = null;

  function openManualModal() {
    if (!STATE.item) return;
    const m = document.getElementById("forge-manual-modal");
    if (m) m.classList.add("open");
    const it = STATE.item;
    const rSel = document.getElementById("fg-man-rarity");
    const iInp = document.getElementById("fg-man-ilvl");
    const qInp = document.getElementById("fg-man-qual");
    const sInp = document.getElementById("fg-man-sock");
    if (rSel) rSel.value = ["normal", "magic", "rare"].includes(it.rarity) ? it.rarity : "rare";
    if (iInp) iInp.value = it.item_level || 82;
    if (qInp) qInp.value = it.quality || 0;
    if (sInp) sInp.value = it.sockets || 0;
    renderManualCurrentMods();
    searchManualMods(true);
  }

  function closeManualModal() {
    const m = document.getElementById("forge-manual-modal");
    if (m) m.classList.remove("open");
  }

  function onManualMetaChange() {
    if (!STATE.item) return;
    STATE.item.rarity = document.getElementById("fg-man-rarity")?.value || "rare";
    STATE.item.item_level = Math.max(1, Math.min(100, Number(document.getElementById("fg-man-ilvl")?.value || 82)));
    STATE.item.quality = Math.max(0, Math.min(20, Number(document.getElementById("fg-man-qual")?.value || 0)));
    STATE.item.sockets = Math.max(0, Math.min(3, Number(document.getElementById("fg-man-sock")?.value || 0)));
    const ilvlEl = document.getElementById("fg-ilvl");
    if (ilvlEl) ilvlEl.value = STATE.item.item_level;
    renderManualCurrentMods();
    renderItemCard();
    refreshPool();
  }

  function renderManualCurrentMods() {
    if (!STATE.item) return;
    const it = STATE.item;
    const maxSlots = it.rarity === "normal" ? 0 : (it.rarity === "magic" ? 1 : 3);
    const renderBucket = (bucket, listId, cntId) => {
      const list = it[bucket] || [];
      const cntEl = document.getElementById(cntId);
      const box = document.getElementById(listId);
      if (cntEl) cntEl.textContent = `${list.length}/${maxSlots}`;
      if (!box) return;
      if (!list.length) {
        box.innerHTML = '<div style="font-size:12px;color:var(--dim)">暂无词缀</div>';
        return;
      }
      box.innerHTML = list.map((m, idx) => {
        const tNum = Number(m.tier || 0);
        const tBadge = tNum > 0 ? `<span class="tier-badge ${tNum === 1 ? "tier-t1" : (tNum === 2 ? "tier-t2" : "tier-low")}" style="margin-right:5px">T${tNum}</span>` : "";
        return `
        <div class="manual-mod-row ${m.fractured ? "frac" : ""}">
          <span style="flex:1;min-width:0">${tBadge}${m.fractured ? "[破裂] " : ""}${m.desecrated ? "[渎灵] " : ""}${esc(m.rolled_text || m.template_text)}</span>
          <div style="display:flex;gap:4px;flex-shrink:0">
            <button class="btn" style="padding:2px 6px;font-size:12px" onclick="ForgeSim.toggleManualFracture('${bucket}', ${idx})" title="切换破裂锁定">${m.fractured ? "解锁" : "破裂"}</button>
            <button class="btn btn-danger" style="padding:2px 6px;font-size:12px" onclick="ForgeSim.removeManualMod('${bucket}', ${idx})" title="删除词缀">×</button>
          </div>
        </div>`;
      }).join("");
    };
    renderBucket("prefixes", "fg-man-pre-list", "fg-man-pre-cnt");
    renderBucket("suffixes", "fg-man-suf-list", "fg-man-suf-cnt");
  }

  function _pushManualMod(modObj) {
    if (!STATE.item) return;
    const it = STATE.item;
    if (it.rarity === "normal" || it.rarity === "unique") {
      it.rarity = "rare";
      const rSel = document.getElementById("fg-man-rarity");
      if (rSel) rSel.value = "rare";
    }
    const maxSlots = it.rarity === "magic" ? 1 : 3;
    const bucket = modObj.affix_type === "前缀" ? "prefixes" : "suffixes";
    if ((it[bucket] || []).length >= maxSlots) {
      addLog(`${modObj.affix_type}槽位已满（上限 ${maxSlots} 条），请先删掉一条或切为稀有`, true);
      return;
    }
    STATE.history.push(clone(it));
    it[bucket].push(modObj);
    renderManualCurrentMods();
    renderItemCard();
    refreshPool();
    addLog(`手动添加 [${modObj.affix_type}]：${modObj.rolled_text}`);
  }

  function addCustomManualMod() {
    const af = document.getElementById("fg-man-custom-af")?.value || "前缀";
    const inp = document.getElementById("fg-man-custom-txt");
    const txt = (inp?.value || "").trim();
    if (!txt) return;
    const isFrac = !!document.getElementById("fg-man-custom-frac")?.checked;
    const isDes = !!document.getElementById("fg-man-custom-des")?.checked;
    _pushManualMod({
      affix_type: af,
      name: "手动录入",
      level: STATE.item?.item_level || 82,
      weight: 0,
      source: isDes ? "渎灵词缀" : "手动",
      mod_family: [],
      tags: [],
      template_text: txt,
      rolled_text: txt,
      fractured: isFrac,
      desecrated: isDes,
    });
    if (inp) inp.value = "";
  }

  function searchManualMods(immediate = false) {
    clearTimeout(_manSearchTimer);
    const run = async () => {
      if (!STATE.item) return;
      const af = document.getElementById("fg-man-search-af")?.value || "";
      const q = (document.getElementById("fg-man-search-q")?.value || "").trim();
      const box = document.getElementById("fg-man-search-list");
      try {
        const url = `/api/craft/mods_search?category=${encodeURIComponent(STATE.item.category)}&affix_type=${encodeURIComponent(af)}&q=${encodeURIComponent(q)}&ilvl=${STATE.item.item_level || 100}`;
        const res = await fetch(url).then(r => r.json());
        MANUAL_SEARCH_ITEMS = res.items || [];
        if (!box) return;
        if (!MANUAL_SEARCH_ITEMS.length) {
          box.innerHTML = '<div style="font-size:12px;color:var(--dim)">没有匹配的本地词缀，可在上方直接手动自定义输入。</div>';
          return;
        }
        box.innerHTML = MANUAL_SEARCH_ITEMS.slice(0, 50).map((m, idx) => {
          const tNum = Number(m.tier || 0);
          const tBadge = tNum > 0
            ? `<span class="tier-badge ${tNum === 1 ? "tier-t1" : (tNum === 2 ? "tier-t2" : "tier-low")}" style="margin-right:4px">T${tNum}${m.tier_total ? "/" + m.tier_total : ""}</span>`
            : "";
          return `
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px;background:var(--panel);border:1px solid var(--border-subtle);border-radius:6px;font-size:12px">
            <div style="min-width:0;flex:1">
              ${tBadge}<span style="color:var(--gold-strong);font-weight:600">[${esc(m.affix_type)}]</span>
              <span style="color:var(--mod-blue);margin-left:4px">${esc(m.template_text)}</span>
              <span class="mono-num" style="color:var(--dim);margin-left:6px">物等 ${m.level} · 权重 ${m.weight}</span>
            </div>
            <div style="display:flex;gap:4px;flex-shrink:0">
              <button class="btn" style="padding:2px 8px;font-size:12px" onclick="ForgeSim.addCatalogManualMod(${idx}, false)">+ 添加</button>
              <button class="btn btn-gold-outline" style="padding:2px 7px;font-size:12px" onclick="ForgeSim.addCatalogManualMod(${idx}, true)" title="作为破裂锁定词缀添加">+ 破裂</button>
            </div>
          </div>`;
        }).join("");
      } catch (_) {}
    };
    if (immediate) run();
    else _manSearchTimer = setTimeout(run, 180);
  }

  function addCatalogManualMod(idx, fractured) {
    const m = MANUAL_SEARCH_ITEMS[idx];
    if (!m) return;
    _pushManualMod({ ...clone(m), fractured: !!fractured });
  }

  function toggleManualFracture(bucket, idx) {
    if (!STATE.item || !STATE.item[bucket]?.[idx]) return;
    STATE.item[bucket][idx].fractured = !STATE.item[bucket][idx].fractured;
    renderManualCurrentMods();
    renderItemCard();
  }

  function removeManualMod(bucket, idx) {
    if (!STATE.item || !STATE.item[bucket]?.[idx]) return;
    STATE.history.push(clone(STATE.item));
    const rem = STATE.item[bucket].splice(idx, 1)[0];
    renderManualCurrentMods();
    renderItemCard();
    refreshPool();
    addLog(`已手动删除词缀：${rem.rolled_text || rem.template_text}`);
  }

  /* ==================== 3) 从 PoB2 直接选装备/珠宝做装 ==================== */
  function openPobPickerModal() {
    const m = document.getElementById("forge-pob-modal");
    if (m) m.classList.add("open");
    renderPobPickerBody();
  }

  function closePobPickerModal() {
    const m = document.getElementById("forge-pob-modal");
    if (m) m.classList.remove("open");
  }

  function renderPobPickerBody() {
    const box = document.getElementById("fg-pob-picker-body");
    if (!box) return;
    const d = window.POB2_PROFILE;
    if (!d) {
      box.innerHTML = '<div class="forge-bp-empty">当前尚未导入 PoB2 角色。请直接在上方粘贴 pobb.in / pob.codes / maxroll.gg 链接或 PoB2 分享码点击「解析 PoB2」，即可列出全部穿戴装备与珠宝供你点选做装！</div>';
      return;
    }
    const combined = [
      ...(d.equipment || []).map((it, i) => ({ ...it, _kind: "equipment", _idx: i })),
      ...(d.jewels || []).map((it, i) => ({ ...it, _kind: "jewels", _idx: i })),
    ];
    if (!combined.length) {
      box.innerHTML = '<div class="forge-bp-empty">当前导入的 PoB2 角色未包含装备或珠宝数据，请导入完整角色 PoB2 码。</div>';
      return;
    }
    box.innerHTML = `
      <div style="font-size:12.5px;color:var(--muted);margin-bottom:8px">
        当前角色：<strong style="color:var(--gold-strong)">${esc(d.class_name || "未知")}${d.ascendancy_name ? " · " + esc(d.ascendancy_name) : ""}</strong>（Lv.${d.level || 90} · 共 ${(d.equipment || []).length} 件装备 / ${(d.jewels || []).length} 颗珠宝）
      </div>
      <div class="pob-grid">
        ${combined.map((it, flatIdx) => {
          const rar = it.rarity || "rare";
          const titleColor = rar === "unique" ? "var(--unique-text)" : (rar === "magic" ? "var(--mod-blue)" : "var(--gold-strong)");
          const exHtml = (it.explicits || []).slice(0, 5).map(e => `<div class="pob-mod-line ${e.fractured ? "frac" : ""}">${e.fractured ? "[破裂] " : ""}${esc(e.text || "")}</div>`).join("");
          return `
            <div class="pob-item-card rarity-${escA(rar)}">
              <div style="display:flex;justify-content:space-between;gap:8px;align-items:flex-start">
                <div style="min-width:0">
                  <div style="font-size:12px;color:var(--dim)">${esc(it.slot || "装备")} · 物等 ${it.item_level || 82}</div>
                  <div style="font-size:13.5px;font-weight:600;color:${titleColor}">${esc(it.name || it.base)}</div>
                  ${it.base && it.base !== it.name ? `<div style="font-size:12px;color:var(--muted)">${esc(it.base)}</div>` : ""}
                </div>
                <div style="display:flex;flex-direction:column;gap:4px;flex-shrink:0">
                  <button class="btn btn-gold-outline" style="padding:3px 8px;font-size:12px" onclick="ForgeSim.pickPobItemByFlatIdx(${flatIdx}, false)">装载模拟</button>
                  <button class="btn btn-primary" style="padding:3px 8px;font-size:12px" onclick="ForgeSim.pickPobItemByFlatIdx(${flatIdx}, true)">装载+AI蓝图</button>
                </div>
              </div>
              ${exHtml}
            </div>`;
        }).join("")}
      </div>`;
  }

  async function quickImportPobForPicker() {
    const inp = document.getElementById("fg-pob-quick-input");
    const btn = document.getElementById("fg-pob-quick-btn");
    const raw = (inp?.value || "").trim();
    if (!raw) return;
    if (btn) btn.disabled = true;
    try {
      const resp = await fetch("/api/pob/import", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code_or_url: raw }),
      });
      const data = await resp.json();
      if (!resp.ok) { addLog(data.detail || "PoB2 解析失败", true); return; }
      if (typeof savePob2Profile === "function") savePob2Profile(data);
      else window.POB2_PROFILE = data;
      if (typeof applyLoadedPob2ToTree === "function") applyLoadedPob2ToTree();
      renderPobPickerBody();
      addLog(`已解析 PoB2 角色：${(data.equipment || []).length} 件装备 / ${(data.jewels || []).length} 颗珠宝`);
    } catch (e) {
      addLog("PoB2 解析异常：" + e.message, true);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function pickPobItemByFlatIdx(flatIdx, autoBlueprint) {
    const d = window.POB2_PROFILE;
    if (!d) return;
    const combined = [...(d.equipment || []), ...(d.jewels || [])];
    const pobItem = combined[flatIdx];
    if (!pobItem) return;
    closePobPickerModal();
    loadPobItem(pobItem, autoBlueprint);
  }

  async function loadPobItem(pobItem, autoBlueprint = false) {
    try {
      const resp = await fetch("/api/craft/import_pob_item", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pob_item: pobItem }),
      });
      const data = await resp.json();
      if (!resp.ok) { addLog(data.detail || "装载 PoB2 装备失败", true); return false; }
      await _applyImportedItem(
        data.item,
        data.pool,
        `已从 PoB2 装载 [${pobItem.slot || "装备"}] ${data.item.item_name || data.item.base_name}`
      );
      if (autoBlueprint) {
        switchRightTab("bp");
        const rawInp = document.getElementById("fg-bp-raw");
        if (rawInp) rawInp.value = "";
        generateBlueprint();
      }
      return true;
    } catch (e) {
      addLog("装载 PoB2 装备失败：" + e.message, true);
      return false;
    }
  }

  window.ForgeSim = {
    ensureInit,
    switchBenchTab,
    onCategoryChange,
    onBaseChange,
    onIlvlChange,
    onGoalChange,
    toggleOmen,
    applyAction,
    applyEssence,
    applyRune,
    undo,
    saveSnapshot,
    restoreSnapshot,
    copyItemText,
    exportPoster,
    openImportModal,
    importRawText,
    openOcrModal,
    closeOcrModal,
    onOcrFileSelect,
    submitOcrImage,
    openManualModal,
    closeManualModal,
    onManualMetaChange,
    addCustomManualMod,
    searchManualMods,
    addCatalogManualMod,
    toggleManualFracture,
    removeManualMod,
    openPobPickerModal,
    closePobPickerModal,
    quickImportPobForPicker,
    pickPobItemByFlatIdx,
    loadPobItem,
    switchRightTab,
    setMcTarget,
    runMonteCarlo,
    setBlueprintMode,
    generateBlueprint,
    stopBlueprint,
    executeBlueprintStep,
    replanAfterBrick,
    submitCraftFeedback,
    refreshPool,
    renderPoolList,
    askAdvisor,
    sendToFullChat,
  };
})();
