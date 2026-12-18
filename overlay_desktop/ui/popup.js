/* 流放实验室 · 鼠标旁半透明悬浮查价迷你 HUD (v1.4.0) */
(() => {
  "use strict";

  const STATE = {
    pinned: false,
    autoHide: true,
    shownAt: 0,
    lastRes: null,
    portalUrl: "",
  };

  function hasBridge() {
    return Boolean(window.pywebview && window.pywebview.api);
  }

  async function apiCall(method, ...args) {
    if (!hasBridge() || typeof window.pywebview.api[method] !== "function") return null;
    try {
      return await window.pywebview.api[method](...args);
    } catch (err) {
      console.error("[PopupHUD]", method, err);
      return null;
    }
  }

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = document.getElementById("hud-toast");
    if (!el) return;
    el.textContent = String(msg || "");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2200);
  }

  function rarityCls(r) {
    if (r === "传奇") return "rarity-unique";
    if (r === "通货") return "rarity-currency";
    if (r === "魔法") return "rarity-magic";
    if (r === "宝石") return "rarity-gem";
    return "rarity-rare";
  }

  function fmtPrimaryPrice(divVal, exVal, firstListing) {
    const d = Number(divVal || 0);
    const e = Number(exVal || 0);
    if (d >= 0.1) return { main: `${d.toFixed(d >= 1 ? 2 : 2)} D`, sub: `${e.toFixed(e >= 10 ? 0 : 1)} E` };
    if (e >= 1) return { main: `${e.toFixed(e >= 10 ? 0 : 1)} E`, sub: d >= 0.01 ? `${d.toFixed(2)} D` : "" };
    if (firstListing && firstListing.amount) {
      return { main: `${firstListing.amount} ${firstListing.currency_short || firstListing.currency}`, sub: `${e.toFixed(1)} E` };
    }
    return { main: `${e.toFixed(1)} E`, sub: "" };
  }

  function tierCls(m) {
    if (m._sec === "implicit" || m.kind === "implicit") return "tbadge imp";
    if (m.kind === "fractured") return "tbadge frac";
    const t = Number(m.tier || 0);
    if (t >= 1 && t <= 2) return "tbadge hi";
    if (t >= 3 && t <= 4) return "tbadge mid";
    return "tbadge";
  }

  function onPopupLoading(info) {
    STATE.shownAt = Date.now();
    if (typeof info?.auto_hide === "boolean") STATE.autoHide = info.auto_hide;
    const modeEl = document.getElementById("hud-mode-tag");
    const isSnip = info?.mode === "snip";
    if (modeEl) modeEl.textContent = isSnip ? "Alt+X AI识图" : (info?.mode === "compare" ? "Alt+E 对比" : "Ctrl+D 查价");
    const foot = document.getElementById("hud-foot");
    if (foot) foot.hidden = true;
    const body = document.getElementById("hud-body");
    if (body) {
      body.innerHTML = `
        <div class="hud-empty">
          <div class="hud-spinner"></div>
          <div class="hud-empty-title">${isSnip ? "🤖 视觉 AI 正在识图并核对 1.0 数据库…" : "正在解析装备 &amp; 并发查询集市…"}</div>
          <div class="hud-empty-sub">${isSnip ? "自动提取面板三维/词缀、校准官方 T 阶并拉取多档同款报价" : (info?.mode === "compare" ? "拉取 1.0 换装 DPS/EHP 与官盘同款报价" : "智能识别部位与核心词缀，实时查询同款挂单")}</div>
        </div>`;
    }
  }

  function onPopupResult(res) {
    STATE.shownAt = Date.now();
    STATE.lastRes = res;
    if (typeof res?._auto_hide === "boolean") STATE.autoHide = res._auto_hide;

    const shell = document.getElementById("hud-shell");
    const body = document.getElementById("hud-body");
    const foot = document.getElementById("hud-foot");
    const realmTag = document.getElementById("hud-realm-tag");
    const modeTag = document.getElementById("hud-mode-tag");
    const reqBtn = document.getElementById("btn-hud-requery");
    if (!body) return;

    if (!res || !res.ok) {
      if (shell) shell.className = "hud-shell";
      if (foot) foot.hidden = true;
      if (res?.trigger_mode === "snip") {
        body.innerHTML = `
          <div class="trade-msg warn" style="margin-top:6px">
            <div style="font-weight:700;margin-bottom:6px;font-size:13px;color:#FDE68A">🤖 AI 截图识图未完成</div>
            <div style="margin-bottom:8px;color:var(--text);line-height:1.55">${esc(res?.error || "请框选完整清晰的装备悬浮窗后重试。")}</div>
          </div>`;
        return;
      }
      const errTitle = res?.uipi_blocked
        ? "⚠️ 游戏正以管理员权限运行（UIPI 拦截）"
        : "⚠️ 未检测到鼠标悬停物品（或热键被官方 AI 助手占用）";
      const errDetail = esc(res?.error || "未检测到鼠标悬停物品，请把光标移到装备上再按 Ctrl+D。");
      body.innerHTML = `
        <div class="trade-msg warn" style="margin-top:6px">
          <div style="font-weight:700;margin-bottom:6px;font-size:13px;color:#FDE68A">${errTitle}</div>
          <div style="margin-bottom:8px;color:var(--text);line-height:1.55">${errDetail}</div>
          <div style="margin-bottom:8px;font-size:11px;color:var(--muted);line-height:1.5">
            如鼠标已悬停仍无法捕获，通常是游戏/WeGame 自带<strong>官方 AI 助手</strong>抢占了 <strong class="mono">Ctrl+D</strong>：建议关闭官方 AI 助手，或直接按原生 <strong class="mono" style="color:var(--cyan-bright)">Ctrl+C</strong> 自动查价，或改用 <strong class="mono" style="color:var(--gold-bright)">Alt+D</strong>。
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap">
            <button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.switchAltD()">改用 Alt+D 避冲突</button>
            <button type="button" class="hud-btn" onclick="PoE2PopupHUD.checkClipboardNow()">读剪贴板查价</button>
            ${res?.uipi_blocked ? `<button type="button" class="hud-btn" onclick="PoE2PopupHUD.relaunchAdmin()">管理员重启</button>` : ""}
          </div>
        </div>`;
      return;
    }

    const p = res.parsed || {};
    const mq = res.market_quote;
    const cmp = res.compare || {};
    const tr = res.trade || {};
    const ls = p.local_stats || cmp.local_stats || {};
    const realm = res.realm || "global";

    if (shell) shell.className = `hud-shell ${rarityCls(p.rarity)}`;
    if (realmTag) {
      realmTag.textContent = realm === "cn" ? "国服 CN" : "国际服 EN";
      realmTag.className = realm === "cn" ? "hud-tag cn" : "hud-tag";
    }
    if (modeTag) modeTag.textContent = res.trigger_mode === "snip" ? "Alt+X AI识图" : (res.trigger_mode === "compare" ? "Alt+E 对比" : "Ctrl+D 查价");

    STATE.portalUrl = tr.portal_url || (realm === "cn"
      ? "https://poe.game.qq.com/trade2/search/poe2/"
      : "https://www.pathofexile.com/trade2/search/poe2/");

    // 1) Item header chips (including instant weapon DPS / armour totals!)
    const chips = [];
    chips.push(`<span class="chip">${esc(p.rarity || "稀有")}</span>`);
    if (p.ilvl) chips.push(`<span class="chip chip-gold mono">iLvl ${p.ilvl}</span>`);
    if (p.stack_size > 1) chips.push(`<span class="chip chip-cyan mono">×${p.stack_size}</span>`);
    if (ls.total_dps > 0) chips.push(`<span class="chip chip-gold mono">${ls.total_dps} DPS</span>`);
    else if (ls.energy_shield > 0) chips.push(`<span class="chip chip-cyan mono">护盾 ${ls.energy_shield}</span>`);
    else if (ls.evasion > 0) chips.push(`<span class="chip chip-cyan mono">闪避 ${ls.evasion}</span>`);
    else if (ls.armour > 0) chips.push(`<span class="chip chip-cyan mono">护甲 ${ls.armour}</span>`);
    if (ls.spirit >= 100) chips.push(`<span class="chip chip-gold mono">精魂 ${ls.spirit}</span>`);
    if (p.unidentified) chips.push(`<span class="chip chip-red">未鉴定</span>`);
    if (p.corrupted) chips.push(`<span class="chip chip-red">已腐化</span>`);

    const headerHtml = `
      <div class="item-head">
        <div class="item-head-top">
          <div class="item-title" title="${esc(p.name || p.base_type || "")}">${esc(p.name || p.base_type || "未知物品")}</div>
        </div>
        <div class="item-base">
          ${p.base_type && p.base_type !== p.name ? `<span>${esc(p.base_type)}</span>` : ""}
          ${chips.join("")}
        </div>
      </div>
      ${res.ocr_meta?.source_label ? `<div class="notice-strip">📷 ${esc(res.ocr_meta.source_label)}</div>` : ""}
      ${res.realm_notice ? `<div class="notice-strip">⚡ ${esc(res.realm_notice)}</div>` : ""}`;

    // 1.5) Waystone / Tablet Map Hazards + Crafting Embryo Hints + Multi-Tier Auto Combo Matrix
    let extrasHtml = "";
    const mh = res.map_hazards || {};
    if (mh.is_map_item && ((mh.hazards || []).length || (mh.juices || []).length)) {
      const hzPills = (mh.hazards || []).map((h) => `<span class="hz-pill ${esc(h.severity)}">⚠ ${esc(h.label)}</span>`).join("");
      const juPills = (mh.juices || []).map((j) => `<span class="hz-pill juice">✦ ${esc(j)}</span>`).join("");
      extrasHtml += `<div class="hazard-box ${mh.severity === "safe" ? "safe" : ""}">${hzPills}${juPills}</div>`;
    }
    const cp = res.craft_potential || {};
    if (Array.isArray(cp.hints) && cp.hints.length) {
      extrasHtml += `<div class="craft-hint-box">${cp.hints.map((h) => `<div>${esc(h)}</div>`).join("")}</div>`;
    }
    const matrix = Array.isArray(res.tier_matrix) ? res.tier_matrix : [];
    const activeTierKey = tr.active_tier_key || (matrix.find((x) => (x.listings || []).length)?.key) || (matrix[0]?.key) || "";
    if (matrix.length >= 2) {
      extrasHtml += `
        <div class="tier-matrix" id="hud-tier-matrix">
          ${matrix.map((row, idx) => `
            <button type="button" class="tier-card ${row.key === activeTierKey ? "active" : ""}" onclick="PoE2PopupHUD.selectTier(${idx})" title="${esc((row.mod_labels || []).join(" + "))}">
              <div class="tier-card-title">${esc(row.title)}</div>
              <div class="tier-card-price">${esc(row.status_text || "—")}</div>
              <div class="tier-card-sub">${row.queried ? `${row.total || 0} 件在售` : esc(row.subtitle || "")}</div>
            </button>`).join("")}
        </div>`;
    }
    if (res.premium_note) {
      extrasHtml += `<div class="premium-strip">${esc(res.premium_note)}</div>`;
    }

    // 2) Price hero + listings
    const priceSectionHtml = buildTradePriceHtml(mq, tr, p);

    // 3) Compact 1.0 Compare / Local Stats Strip (仅可穿戴装备展示，绝不对碑牌/引路石显示主手武器！)
    let cmpHtml = "";
    if (cmp && cmp.ok && !cmp.non_equippable && cmp.slot_label) {
      const d = cmp.deltas || {};
      const slotLbl = cmp.slot_label || "";
      if (cmp.has_pob_baseline) {
        const dpsPct = Number(d.dps_pct || 0);
        const ehpPct = Number(d.ehp_pct || 0);
        const lifeDiff = Number(d.life || 0);
        const esDiff = Number(d.energy_shield || 0);
        const resSum = Number(d.fire_res || 0) + Number(d.cold_res || 0) + Number(d.light_res || 0);
        cmpHtml = `
          <div class="cmp-strip">
            <div class="cmp-top">
              <span class="cmp-title">1.0 换装对比${slotLbl ? ` · ${esc(slotLbl)}` : ""}</span>
              <span class="cmp-metrics">
                DPS <strong style="color:${dpsPct >= 0 ? "var(--emerald)" : "var(--crimson)"}">${dpsPct >= 0 ? "+" : ""}${dpsPct.toFixed(1)}%</strong>
                · EHP <strong style="color:${ehpPct >= 0 ? "var(--emerald)" : "var(--crimson)"}">${ehpPct >= 0 ? "+" : ""}${ehpPct.toFixed(1)}%</strong>
              </span>
            </div>
            <div class="cmp-verdict">
              ${esc(cmp.verdict || "")}
              ${lifeDiff ? ` · 生命${lifeDiff > 0 ? "+" : ""}${lifeDiff}` : ""}
              ${esDiff ? ` · 护盾${esDiff > 0 ? "+" : ""}${esDiff}` : ""}
              ${resSum ? ` · 元素抗${resSum > 0 ? "+" : ""}${resSum}%` : ""}
            </div>
          </div>`;
      } else {
        const cleanVerdict = String(cmp.verdict || "").replace(/（在设置页绑定 PoB2 角色码后可算精确换装 %DPS\/%EHP）/, "");
        cmpHtml = `
          <div class="cmp-strip">
            <div class="cmp-top">
              <span class="cmp-title">单件强度评估${slotLbl ? ` · ${esc(slotLbl)}` : ""}</span>
              <button type="button" class="cmp-link" onclick="PoE2PopupHUD.openSettings()">绑定 PoB2 算 %DPS →</button>
            </div>
            <div class="cmp-verdict">${esc(cleanVerdict)}</div>
          </div>`;
      }
    }

    // 4) Interactive compact mod rows + optional Weapon DPS filter row
    const allMods = [
      ...(p.implicits || []).map((m, i) => ({ ...m, _sec: "implicit", _idx: i })),
      ...(p.explicits || []).map((m, i) => ({ ...m, _sec: "explicit", _idx: i })),
    ];
    const hasFilterable = allMods.some((m) => Boolean(m.stat_id)) || Boolean(ls.total_dps >= 40 && p.rarity === "稀有");

    let modsRowsHtml = "";
    if (p.rarity === "稀有" && ls.total_dps >= 40) {
      const dpsDef = p.auto_dps_min || Math.round(ls.total_dps * 0.85);
      modsRowsHtml += `
        <div class="mod-line dps-row">
          <input type="checkbox" class="mod-chk" id="hud-dps-chk" ${p.auto_dps_min ? "checked" : ""} />
          <span class="tbadge dps">秒伤</span>
          <div class="mod-txt">武器总 DPS（物理 ${Math.round(ls.pdps || 0)} / 元素 ${Math.round(ls.edps || 0)}）</div>
          <input type="number" step="any" class="mod-min" id="hud-dps-min" value="${esc(dpsDef)}" title="最低武器总 DPS" />
        </div>`;
    }

    modsRowsHtml += allMods.map((m, idx) => {
      const canF = Boolean(m.stat_id);
      const isImp = m._sec === "implicit";
      const checked = typeof m.auto_checked === "boolean" ? m.auto_checked : Boolean(m.default_checked);
      const badge = m.tier_badge || (isImp ? "基底" : (m.tier ? `T${m.tier}` : ""));
      const rowCls = isImp ? "imp-row" : (m.kind === "fractured" ? "frac-row" : "");
      const hasMax = m.max_val !== null && m.max_val !== undefined;
      const hasMin = m.min_val !== null && m.min_val !== undefined;
      const boundKind = hasMax ? "max" : "min";
      const boundVal = hasMax ? m.max_val : m.min_val;
      const boundTitle = hasMax ? "查询上限（反向/负值词缀）" : "查询下限（默认 85%）";
      return `
        <div class="mod-line ${rowCls}" title="${esc(m.zh)}${m.zh !== m.raw ? ` | 原文: ${m.raw}` : ""}">
          ${canF
            ? `<input type="checkbox" class="mod-chk hud-mod-chk" data-idx="${idx}" data-stat-id="${esc(m.stat_id)}" data-bound="${boundKind}" ${checked ? "checked" : ""} />`
            : `<span style="width:14px;flex-shrink:0"></span>`}
          ${badge ? `<span class="${tierCls(m)}">${esc(badge)}</span>` : ""}
          <div class="mod-txt">${esc(m.zh)}</div>
          ${canF && (hasMax || hasMin)
            ? `<input type="number" step="any" class="mod-min" id="hud-min-${idx}" value="${esc(boundVal)}" title="${boundTitle}" />`
            : ""}
        </div>`;
    }).join("");

    body.innerHTML = `
      ${headerHtml}
      ${extrasHtml}
      <div id="hud-trade-slot">${priceSectionHtml}</div>
      <div id="hud-ai-craft-slot"></div>
      ${cmpHtml}
      ${modsRowsHtml ? `<div class="mods-box">${modsRowsHtml}</div>` : ""}`;

    if (foot) foot.hidden = false;
    if (reqBtn) reqBtn.hidden = !hasFilterable;
    const aiBtn = document.getElementById("btn-hud-ai-craft");
    if (aiBtn) aiBtn.hidden = (p.rarity === "通货");
  }

  function buildTradePriceHtml(mq, tr, p) {
    let html = "";
    const list = (tr && tr.listings) || [];
    const sum = (tr && tr.summary) || {};
    const hasLiveListings = list.length > 0 && sum.median_ex !== undefined;

    if (tr && tr.warning) {
      html += `<div class="trade-msg warn" style="margin-bottom:6px;padding:6px 8px;font-size:11.5px">⚠️ ${esc(tr.warning)}</div>`;
    }

    if (mq) {
      const ch = Number(mq.change_7d_pct || 0);
      const chCol = ch >= 0 ? "var(--emerald)" : "var(--crimson)";
      if (hasLiveListings) {
        // P0-5: 当同时存在真实 Trade2 实盘挂单时，将 market_quote 作为紧凑顶部行情参考条展示，继续渲染下方完整实盘挂单！
        const unitStr = Number(mq.unit_divine) >= 0.5
          ? `${Number(mq.unit_divine).toFixed(2)} D (${Number(mq.unit_exalted).toFixed(1)} E)`
          : `${Number(mq.unit_exalted).toFixed(1)} E (${Number(mq.unit_divine).toFixed(3)} D)`;
        const stackRef = mq.stack_size > 1
          ? ` · 整组 ×${mq.stack_size} ≈ ${Number(mq.total_divine).toFixed(2)} D (${Number(mq.total_exalted).toFixed(0)} E)`
          : "";
        html += `<div class="notice-strip" style="margin-bottom:5px">📊 ${esc(mq.source_tag)} · ${esc(mq.name_cn)} 参考单价 <strong class="mono">${esc(unitStr)}</strong>${esc(stackRef)}</div>`;
      } else {
        html += `
          <div class="price-strip">
            <div class="price-box">
              <div class="price-lbl">单价 (神圣)</div>
              <div class="price-val">${Number(mq.unit_divine).toFixed(mq.unit_divine >= 1 ? 2 : 3)} D</div>
            </div>
            <div class="price-box">
              <div class="price-lbl">单价 (崇高)</div>
              <div class="price-val cyan">${Number(mq.unit_exalted).toFixed(1)} E</div>
            </div>
            <div class="price-box">
              <div class="price-lbl">${mq.stack_size > 1 ? `整组 ×${mq.stack_size}` : "7日涨跌"}</div>
              <div class="price-val" style="color:${mq.stack_size > 1 ? "var(--gold-bright)" : chCol}">
                ${mq.stack_size > 1 ? `${Number(mq.total_divine).toFixed(2)} D` : `${ch >= 0 ? "+" : ""}${ch.toFixed(1)}%`}
              </div>
            </div>
          </div>
          <div class="notice-strip" style="margin-top:5px">${esc(mq.source_tag)} · ${esc(mq.name_cn)}</div>`;
        if (tr && tr.needs_cookie) {
          html += `
            <div class="trade-msg" style="margin-top:5px">
              <div>${esc(tr.message || "")}</div>
              <div style="margin-top:6px"><button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.openSettings()">去设置填本机 POESESSID →</button></div>
            </div>`;
        }
        return html;
      }
    }

    const condBits = [];
    if (tr?.applied_dps_min) condBits.push(`DPS≥${tr.applied_dps_min}`);
    if (tr?.applied_mods_count) condBits.push(`${tr.applied_mods_count} 词缀`);
    const condStr = condBits.length ? ` · ${condBits.join(" + ")}` : "";

    if (hasLiveListings) {
      const pMin = fmtPrimaryPrice(sum.fair_min_div ?? sum.min_div, sum.fair_min_ex ?? sum.min_ex, list[0]);
      const pMed = fmtPrimaryPrice(sum.fair_median_div ?? sum.median_div, sum.fair_median_ex ?? sum.median_ex, list[Math.floor(list.length / 2)]);
      const adv = sum.sell_advice || null;
      const stackN = Number(sum.stack_size || p?.stack_size || 1);
      const hasStackTotal = stackN > 1 && Number(sum.stack_total_ex || 0) > 0;
      const stackDisp = hasStackTotal
        ? (Number(sum.stack_total_div || 0) >= 0.5
          ? `${Number(sum.stack_total_div).toFixed(2)} D`
          : `${Number(sum.stack_total_ex).toFixed(1)} E`)
        : "";
      const stackSub = hasStackTotal
        ? (Number(sum.stack_total_div || 0) >= 0.5
          ? `${Number(sum.stack_total_ex).toFixed(0)} E`
          : `${Number(sum.stack_total_div).toFixed(2)} D`)
        : "";
      html += `
        <div class="price-strip">
          <div class="price-box">
            <div class="price-lbl">${sum.suspect_count ? "去噪最低(单价)" : (hasStackTotal ? "在售最低(单价)" : "在售最低")}</div>
            <div class="price-val">${esc(pMin.main)}</div>
            ${pMin.sub ? `<div class="price-sub">${esc(pMin.sub)}</div>` : ""}
          </div>
          <div class="price-box">
            <div class="price-lbl">${sum.suspect_count ? "去噪均价(单价)" : (hasStackTotal ? "中位单价" : "前20中位价")}</div>
            <div class="price-val cyan">${esc(pMed.main)}</div>
            ${pMed.sub ? `<div class="price-sub">${esc(pMed.sub)}</div>` : ""}
          </div>
          <div class="price-box">
            <div class="price-lbl">${hasStackTotal ? `整组 ×${stackN} 总价` : "在线同款"}</div>
            <div class="price-val" style="${hasStackTotal ? "color:var(--gold-bright)" : ""}">${hasStackTotal ? esc(stackDisp) : (tr.total || list.length)}</div>
            <div class="price-sub">${hasStackTotal ? `${esc(stackSub)} · ${tr.total || list.length}件` : esc(tr.league || "")}</div>
          </div>
        </div>
        ${sum.denoise_warning ? `<div class="denoise-strip">🛡️ ${esc(sum.denoise_warning)}</div>` : ""}
        ${adv ? `
          <div class="sell-bar">
            <button type="button" class="sell-chip" onclick="PoE2PopupHUD.copySellNote('${esc(adv.fast.note)}')" title="点击复制定价标签 ${esc(adv.fast.note)}">${esc(adv.fast.label)} ${esc(adv.fast.price)}</button>
            <button type="button" class="sell-chip" onclick="PoE2PopupHUD.copySellNote('${esc(adv.normal.note)}')" title="点击复制定价标签 ${esc(adv.normal.note)}">${esc(adv.normal.label)} ${esc(adv.normal.price)}</button>
            <button type="button" class="sell-chip" onclick="PoE2PopupHUD.copySellNote('${esc(adv.patient.note)}')" title="点击复制定价标签 ${esc(adv.patient.note)}">${esc(adv.patient.label)} ${esc(adv.patient.price)}</button>
          </div>` : ""}
        <div class="listings-box" style="margin-top:5px">
          <div class="listings-head">
            <span>实盘前 ${Math.min(6, list.length)} 条挂单${esc(condStr)}</span>
            <span class="mono">${tr.total || list.length} 件</span>
          </div>
          ${list.slice(0, 6).map((l, idx) => `
            <div class="listing-row ${l.suspect ? "suspect" : ""}" title="${l.suspect ? esc(l.suspect_reason) : esc(l.account || "")}">
              <span class="listing-price">${esc(l.amount)} ${esc(l.currency_short || l.currency)}</span>
              <span class="listing-eq">${l.exalted_eq}E</span>
              <span class="listing-acct">${l.suspect ? "⚠ " : ""}${esc(l.account || "—")}</span>
              <button type="button" class="buy-btn ${l.is_instant_buyout ? "" : "whisper"}" onclick="PoE2PopupHUD.travelBuy(${idx})" title="${l.is_instant_buyout ? "一键传送至卖家藏身处直接从商人购买" : "一键官方密语 / 复制密语购买"}">${l.is_instant_buyout ? "🚪传送买" : "💬密语"}</button>
            </div>`).join("")}
        </div>`;
    } else if (tr && (tr.error || tr.message)) {
      html += `
        <div class="trade-msg ${tr.error ? "warn" : ""}">
          <div>${esc(tr.error || tr.message)}</div>
          ${tr.needs_cookie ? `<div style="margin-top:6px"><button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.openSettings()">去设置填本机 POESESSID →</button></div>` : ""}
        </div>`;
    }
    return html;
  }

  async function requeryMods() {
    const res = STATE.lastRes;
    if (!res || !res.parsed) return;
    const checks = Array.from(document.querySelectorAll(".hud-mod-chk:checked"));
    const dpsChk = document.getElementById("hud-dps-chk");
    const dpsInp = document.getElementById("hud-dps-min");
    const dpsMin = (dpsChk && dpsChk.checked && dpsInp && dpsInp.value !== "") ? Number(dpsInp.value) : null;

    if (!checks.length && !dpsMin) {
      showToast("请至少勾选 1 条词缀或武器 DPS");
      return;
    }
    const filters = checks.map((chk) => {
      const idx = chk.dataset.idx;
      const bound = chk.dataset.bound === "max" ? "max" : "min";
      const minInp = document.getElementById("hud-min-" + idx);
      const item = { stat_id: chk.dataset.statId };
      if (minInp && minInp.value !== "") item[bound] = Number(minInp.value);
      return item;
    });

    const btn = document.getElementById("btn-hud-requery");
    if (btn) { btn.disabled = true; btn.textContent = "查询中…"; }
    try {
      const resp = await apiCall("popup_query_mods", res.parsed, filters, dpsMin);
      if (resp && resp.trade) {
        STATE.lastRes.trade = resp.trade;
        if (resp.trade.portal_url) STATE.portalUrl = resp.trade.portal_url;
        const slot = document.getElementById("hud-trade-slot");
        if (slot) slot.innerHTML = buildTradePriceHtml(STATE.lastRes.market_quote, resp.trade, STATE.lastRes.parsed);
        showToast(resp.trade.listings?.length
          ? `查到 ${resp.trade.total} 件同款！`
          : (resp.trade.error || resp.trade.message || "当前条件 0 挂单"));
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "🔍 按勾选查同款"; }
    }
  }

  function togglePin() {
    STATE.pinned = !STATE.pinned;
    const btn = document.getElementById("btn-hud-pin");
    if (btn) btn.classList.toggle("pinned", STATE.pinned);
    showToast(STATE.pinned ? "已锁定浮窗（点游戏不自动隐藏）" : "已取消锁定（点游戏自动隐藏）");
  }

  function close(refocusGame = true) {
    apiCall("hide_popup", Boolean(refocusGame));
  }

  function expandToMain() {
    apiCall("expand_popup_to_main", "price");
  }

  function openSettings() {
    apiCall("expand_popup_to_main", "settings");
  }

  function openPortal() {
    if (STATE.portalUrl) apiCall("open_url", STATE.portalUrl);
  }

  async function switchAltD() {
    const boot = await apiCall("get_boot_state");
    const cur = Object.assign({}, (boot && boot.config && boot.config.hotkeys) || {});
    cur.price_check = "Alt+D";
    cur.compare_gear = "Alt+W";
    const res = await apiCall("update_hotkeys", cur);
    if (res && res.ok) {
      showToast("已切换为 Alt+D 查价 / Alt+W 对比，立刻生效！");
    }
  }

  async function toggleRealm() {
    const cur = STATE.lastRes?.realm || "global";
    const next = cur === "cn" ? "global" : "cn";
    await apiCall("update_config", { realm: next });
    const tag = document.getElementById("hud-realm-tag");
    if (tag) {
      tag.textContent = next === "cn" ? "国服 CN" : "国际服 EN";
      tag.className = next === "cn" ? "hud-tag cn" : "hud-tag";
    }
    showToast(next === "cn" ? "已切换：腾讯国服 CN，正在重查…" : "已切换：国际服 Global，正在重查…");
    const raw = STATE.lastRes?.parsed?.raw_text;
    if (raw) {
      const mode = STATE.lastRes?.trigger_mode || "price";
      onPopupLoading({ mode, auto_hide: STATE.autoHide });
      const res = await apiCall("price_check_text", raw, true);
      if (res) {
        res.trigger_mode = mode;
        res._auto_hide = STATE.autoHide;
        onPopupResult(res);
      }
    }
  }

  async function checkClipboardNow() {
    onPopupLoading({ mode: "price", auto_hide: STATE.autoHide });
    const res = await apiCall("price_check_clipboard");
    if (res) onPopupResult(res);
  }

  function relaunchAdmin() {
    apiCall("relaunch_as_admin");
  }

  // Esc 立即隐藏浮窗并将焦点交还给 PoE2
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      e.preventDefault();
      close(true);
    }
  });

  // 未锁定时，玩家点回游戏画面自动优雅收起浮窗（650ms 初始保护防止刚弹出就被误关）
  window.addEventListener("blur", () => {
    if (STATE.pinned || !STATE.autoHide) return;
    if (Date.now() - STATE.shownAt < 650) return;
    close(false);
  });

  async function bootPopup() {
    const init = await apiCall("get_popup_state");
    if (init) {
      if (typeof init.auto_hide === "boolean") STATE.autoHide = init.auto_hide;
      if (init.loading) onPopupLoading(init.loading);
      else if (init.result) onPopupResult(init.result);
    }
  }

  async function selectTier(idx) {
    const res = STATE.lastRes;
    const matrix = res && Array.isArray(res.tier_matrix) ? res.tier_matrix : [];
    const row = matrix[idx];
    if (!row) return;
    document.querySelectorAll("#hud-tier-matrix .tier-card").forEach((el, i) => el.classList.toggle("active", i === idx));
    if (row.queried && row.trade) {
      STATE.lastRes.trade = row.trade;
      if (row.trade.portal_url) STATE.portalUrl = row.trade.portal_url;
      const slot = document.getElementById("hud-trade-slot");
      if (slot) slot.innerHTML = buildTradePriceHtml(STATE.lastRes.market_quote, row.trade, STATE.lastRes.parsed);
      return;
    }
    showToast(`正在按需查询「${row.title}」…`);
    const resp = await apiCall("popup_query_mods", res.parsed, row.filters || [], row.dps_min ?? null);
    if (resp && resp.trade) {
      row.queried = true;
      row.trade = resp.trade;
      row.listings = resp.trade.listings || [];
      row.total = resp.trade.total || 0;
      row.summary = resp.trade.summary || {};
      const sm = row.summary;
      const medD = Number(sm.fair_median_div || sm.median_div || 0);
      const medE = Number(sm.fair_median_ex || sm.median_ex || 0);
      row.status_text = row.listings.length ? (medD >= 0.2 ? `${medD.toFixed(2)} D` : `${Math.round(medE)} E`) : "0 件";
      STATE.lastRes.trade = resp.trade;
      if (resp.trade.portal_url) STATE.portalUrl = resp.trade.portal_url;
      onPopupResult(STATE.lastRes);
    }
  }

  async function travelBuy(idx) {
    const tr = STATE.lastRes && STATE.lastRes.trade;
    const item = tr && Array.isArray(tr.listings) ? tr.listings[idx] : null;
    if (!item) return;
    const realm = STATE.lastRes?.realm || "global";
    const resp = await apiCall(
      "travel_to_hideout",
      realm,
      item.hideout_token || "",
      item.whisper_token || "",
      item.whisper || "",
      STATE.portalUrl || tr.portal_url || "",
    );
    if (resp && resp.ok) {
      showToast(resp.message || "已触发传送！");
    } else if (resp) {
      showToast(resp.error || "传送失败");
      if (resp.needs_portal && resp.portal_url) apiCall("open_url", resp.portal_url);
    }
  }

  async function copySellNote(note) {
    if (!note) return;
    await apiCall("copy_text", note);
    showToast(`已复制定价标签：${note}`);
  }

  function fmtMiniMd(s) {
    return esc(s || "")
      .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
      .replace(/\n/g, "<br/>");
  }

  async function askQuickCraft() {
    const res = STATE.lastRes;
    const raw = res?.parsed?.raw_text || res?.raw_text || res?.ocr_meta?.reconstructed_text || "";
    const slot = document.getElementById("hud-ai-craft-slot");
    const btn = document.getElementById("btn-hud-ai-craft");
    if (!slot || !raw) {
      showToast("当前物品不支持做装分析");
      return;
    }
    // 开启 AI 诊断时自动钉住浮窗防止点游戏时丢失回复
    if (!STATE.pinned) togglePin();
    if (btn) { btn.disabled = true; btn.textContent = "🤖 诊断中…"; }
    slot.innerHTML = `<div class="ai-craft-box"><div class="ai-craft-hdr"><span>🤖 1.0 浮窗极速 AI 做装顾问</span><span>思考中…</span></div><div style="color:var(--muted)">正在结合 1.0 词缀库与当前行情测算最优工艺与止损线（约 5 秒）…</div></div>`;
    try {
      const tr = res?.trade || {};
      const sm = tr.summary || {};
      const mktSummary = sm.fair_median_div ? `同款中位价约 ${sm.fair_median_div}D (${sm.fair_median_ex}E)，共 ${tr.total || 0} 件在售` : "";
      const resp = await apiCall("ask_quick_craft", raw, mktSummary, "");
      if (resp && resp.ok) {
        const tipHtml = resp.upgrade_tip
          ? `<div class="ai-craft-tip"><span>${esc(resp.upgrade_tip)}</span><button type="button" class="hud-btn hud-btn-gold" style="padding:2px 7px;font-size:10.5px;white-space:nowrap" onclick="PoE2PopupHUD.openRegister()">15秒注册 ↗</button></div>`
          : (resp.conversation_id ? `<div class="ai-craft-tip" style="color:#86EFAC;border-color:rgba(74,222,128,.35);background:rgba(74,222,128,.09)"><span>✓ 已自动存入网页端历史对话，随时可继续追问！</span></div>` : "");
        slot.innerHTML = `
          <div class="ai-craft-box">
            <div class="ai-craft-hdr">
              <span>🤖 AI 做装与止损建议</span>
              <span style="color:var(--dim);font-size:10.5px">${esc(resp.billing?.model_name || "MidCode")}</span>
            </div>
            <div>${fmtMiniMd(resp.advice)}</div>
            ${tipHtml}
          </div>`;
      } else {
        const needReg = Boolean(resp?.needs_login);
        slot.innerHTML = `
          <div class="ai-craft-box" style="border-color:rgba(245,158,11,.55)">
            <div class="ai-craft-hdr" style="color:#FDE68A"><span>${needReg ? "🔓 免费登录解锁每日 20 次" : "未完成 AI 诊断"}</span></div>
            <div style="color:var(--muted)">${esc(resp?.error || "请求失败")}</div>
            ${needReg ? `<div style="margin-top:6px;display:flex;gap:6px"><button type="button" class="hud-btn hud-btn-gold" onclick="PoE2PopupHUD.openRegister()">15秒免费注册 ↗</button><button type="button" class="hud-btn" onclick="PoE2PopupHUD.expandToMain()">去主界面登录</button></div>` : ""}
          </div>`;
      }
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "🤖 AI 问做装"; }
    }
  }

  function openRegister() {
    apiCall("open_account_register");
  }

  async function openInChineseMarket() {
    const res = STATE.lastRes;
    const p = res?.parsed || {};
    const ls = p.local_stats || res?.compare?.local_stats || {};
    const prefill = {};
    const rawTxt = p.raw_text || res?.raw_text || res?.ocr_meta?.reconstructed_text || "";
    if (rawTxt) prefill.raw_text = rawTxt;

    const rarMap = { "传奇": "unique", "稀有": "rare", "魔法": "magic", "普通": "normal" };
    if (p.rarity === "传奇" && p.name) {
      prefill.term = p.name;
      prefill.rarity = "unique";
    } else if (p.rarity === "通货" || p.rarity === "宝石") {
      if (p.base_type || p.name) prefill.term = p.base_type || p.name;
    } else {
      if (p.trade2_category) {
        prefill.category = p.trade2_category;
      } else if (p.base_type) {
        prefill.term = p.base_type;
      }
      if (rarMap[p.rarity]) prefill.rarity = rarMap[p.rarity];
      if (p.ilvl > 0) prefill.ilvl_min = String(p.ilvl);
      if (ls.energy_shield >= 30) prefill.es_min = String(Math.floor(ls.energy_shield * 0.85));
      if (ls.evasion >= 80) prefill.ev_min = String(Math.floor(ls.evasion * 0.85));
      if (ls.armour >= 80) prefill.ar_min = String(Math.floor(ls.armour * 0.85));
      if (ls.spirit >= 15) prefill.spirit_min = String(Math.floor(ls.spirit * 0.85));
    }

    const dpsChk = document.getElementById("hud-dps-chk");
    const dpsMin = document.getElementById("hud-dps-min");
    if (dpsChk && dpsChk.checked && dpsMin && dpsMin.value !== "") {
      prefill.dps_min = String(dpsMin.value);
    }

    // 传入所有可筛词缀：已勾选的保持启用 + 未勾选的设为暂禁，进入中文市集后可一键补勾！
    const filters = [];
    const seenIds = new Set();
    document.querySelectorAll(".hud-mod-chk").forEach((chk) => {
      const sid = chk.getAttribute("data-stat-id") || "";
      if (!sid || seenIds.has(sid)) return;
      seenIds.add(sid);
      const bound = chk.getAttribute("data-bound") || "min";
      const row = chk.closest(".mod-line");
      const valInp = row ? row.querySelector(".mod-min") : null;
      const txtEl = row ? row.querySelector(".mod-txt") : null;
      const vStr = valInp && valInp.value !== "" ? String(valInp.value) : "";
      const rawPref = sid.split(".")[0] || "explicit";
      filters.push({
        id: sid,
        t: rawPref === "rune" ? "augment" : rawPref,
        cn: txtEl ? txtEl.textContent.trim() : sid,
        en: "",
        min: bound === "min" ? vStr : "",
        max: bound === "max" ? vStr : "",
        disabled: !chk.checked,
      });
    });
    if (filters.length) {
      prefill.stat_groups = [{ type: "and", min: "", max: "", disabled: false, filters }];
    }
    await apiCall("hide_popup", false);
    await apiCall("market_open", prefill, true);
  }

  window.PoE2PopupHUD = {
    onPopupLoading,
    onPopupResult,
    requeryMods,
    selectTier,
    travelBuy,
    copySellNote,
    askQuickCraft,
    openRegister,
    openInChineseMarket,
    togglePin,
    close,
    expandToMain,
    openSettings,
    openPortal,
    toggleRealm,
    switchAltD,
    checkClipboardNow,
    relaunchAdmin,
  };

  if (window.pywebview) {
    bootPopup();
  } else {
    window.addEventListener("pywebviewready", bootPopup, { once: true });
  }
})();
