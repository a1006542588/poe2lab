/* ==================== 独立实时市价（国际服 poe.ninja + 腾讯国服参考与集市直达） ==================== */
let MARKET_LOADED = false;
let MARKET_REALM = (window.PoE2Realm
  ? (window.PoE2Realm.get() === "cn" ? "cn" : "intl")
  : (localStorage.getItem("poe2_market_realm") || "intl")); // intl | cn
let MARKET_LAST_RES = null;
let MARKET_ALL_ITEMS = [];
let MARKET_AUTO_TIMER = null;
let MARKET_CN_USER_EDITED = false;

function initMarketRealmUI() {
  const isCn = MARKET_REALM === "cn";
  document.getElementById("mkt-realm-intl")?.classList.toggle("active", !isCn);
  document.getElementById("mkt-realm-cn")?.classList.toggle("active", isCn);
  const badge = document.getElementById("mkt-realm-badge");
  if (badge) {
    badge.className = "mkt-server-badge " + (isCn ? "cn" : "intl");
    badge.textContent = isCn
      ? "当前区服：腾讯国服（流放之路：降临 · 折算参考）"
      : "当前区服：国际服（实时行情同步）";
  }
  const calib = document.getElementById("mkt-cn-calib");
  if (calib) calib.classList.toggle("show", isCn);
  const portal = document.getElementById("mkt-trade-portal");
  if (portal) {
    const activeLg = isCn
      ? (MARKET_LAST_RES?.cn_live?.league || "瓦尔克拉斯征服者")
      : (MARKET_LAST_RES?.league || "Conquerors of Wraeclast");
    portal.href = isCn
      ? `https://poe.game.qq.com/trade2/search/poe2/${encodeURIComponent(activeLg)}`
      : `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(activeLg)}`;
    portal.textContent = isCn ? "腾讯国服官方集市 ↗" : "国际服官方集市 ↗";
  }
  const savedDe = localStorage.getItem("poe2_cn_de_rate");
  const savedMult = localStorage.getItem("poe2_cn_mult");
  const deInp = document.getElementById("mkt-cn-de");
  const multInp = document.getElementById("mkt-cn-mult");
  if (deInp && savedDe) deInp.value = savedDe;
  if (multInp && savedMult) multInp.value = savedMult;
}

function setMarketRealm(realm, opts = {}) {
  const nextMkt = realm === "cn" ? "cn" : "intl";
  const changed = MARKET_REALM !== nextMkt;
  MARKET_REALM = nextMkt;
  try { localStorage.setItem("poe2_market_realm", MARKET_REALM); } catch {}
  if (!opts.fromGlobal && window.PoE2Realm) {
    const globalTarget = nextMkt === "cn" ? "cn" : "global";
    if (window.PoE2Realm.get() !== globalTarget) {
      window.PoE2Realm.set(globalTarget);
    }
  }
  initMarketRealmUI();
  if (MARKET_LAST_RES) {
    renderMarketTable(MARKET_LAST_RES);
  } else if (!opts.fromGlobal || (changed && document.getElementById("view-market")?.classList.contains("active"))) {
    runMarketSearch();
  }
}

window.addEventListener("poe2lab:realm-changed", (ev) => {
  const nextMkt = ev?.detail?.realm === "cn" ? "cn" : "intl";
  if (MARKET_REALM === nextMkt) {
    initMarketRealmUI();
    return;
  }
  setMarketRealm(nextMkt, { fromGlobal: true });
});

function onCnCalibChange() {
  MARKET_CN_USER_EDITED = true;
  const deVal = Number(document.getElementById("mkt-cn-de")?.value || 180);
  const multVal = Number(document.getElementById("mkt-cn-mult")?.value || 1.0);
  localStorage.setItem("poe2_cn_de_rate", String(deVal));
  localStorage.setItem("poe2_cn_mult", String(multVal));
  if (MARKET_LAST_RES) renderMarketTable(MARKET_LAST_RES);
}

function openTradeSearch(nameCn, nameEn, category = "") {
  const isCn = MARKET_REALM === "cn";
  const copyTxt = isCn ? (nameCn || nameEn) : (nameEn || nameCn);
  if (copyTxt && navigator.clipboard) {
    navigator.clipboard.writeText(copyTxt).catch(() => {});
  }
  const activeLg = isCn
    ? (MARKET_LAST_RES?.cn_live?.league || "瓦尔克拉斯征服者")
    : (MARKET_LAST_RES?.league || "Conquerors of Wraeclast");
  const baseHost = isCn
    ? "https://poe.game.qq.com/trade2/search/poe2"
    : "https://www.pathofexile.com/trade2/search/poe2";
  const qName = (copyTxt || "").trim();
  if (!qName) {
    window.open(`${baseHost}/${encodeURIComponent(activeLg)}`, "_blank", "noopener");
    return;
  }
  const catLow = String(category || "").toLowerCase();
  const isUnique = catLow.includes("unique") || catLow.includes("传奇") || catLow.includes("暗金");
  const queryObj = {
    query: {
      status: { option: isCn ? "securable" : "available" },
      ...(isUnique ? { name: qName } : { type: qName }),
    },
    sort: { price: "asc" },
  };
  const qParam = encodeURIComponent(JSON.stringify(queryObj));
  window.open(`${baseHost}/${encodeURIComponent(activeLg)}?q=${qParam}`, "_blank", "noopener");
}

async function ensureMarketLoaded() {
  initMarketRealmUI();
  if (!MARKET_AUTO_TIMER) {
    // 每 5 分钟静默拉取一次最新缓存（后端每 30 分钟全自动同步 poe.ninja 国际服行情）
    MARKET_AUTO_TIMER = setInterval(() => {
      const mktView = document.getElementById("view-market");
      if (mktView && mktView.classList.contains("active")) {
        runMarketSearch();
      }
    }, 5 * 60 * 1000);
  }
  if (MARKET_LOADED) return;
  MARKET_LOADED = true;
  await runMarketSearch();
}

function renderMarketTable(res) {
  const tbody = document.getElementById("mkt-tbody");
  const isCn = MARKET_REALM === "cn";
  const rt = res.rates || {};
  const autoInfo = res.auto_refresh || {};
  const cnLive = res.cn_live || {};
  const cnMap = cnLive.prices_map || {};
  const cnItemCount = Number(cnLive.item_count || 0);
  const hasCnLive = Boolean(cnLive.available && cnItemCount > 0);
  const isFullCnLive = Boolean(hasCnLive && cnItemCount >= 50);
  const isCnLiveApi = String(cnLive.provider || "") === "cn_live_api" || isFullCnLive;
  const intlDE = Number(rt.divine_to_exalted || 150);
  const intlDC = Number(rt.divine_to_chaos || 60);
  const cnLiveDE = Number((cnLive.rates || {}).divine_to_exalted || 0);
  const cnLiveDC = Number((cnLive.rates || {}).divine_to_chaos || 0);
  const deInp = document.getElementById("mkt-cn-de");
  if (deInp && !MARKET_CN_USER_EDITED) {
    if (hasCnLive && cnLiveDE > 0) {
      deInp.value = String(Math.round(cnLiveDE));
    } else if (!localStorage.getItem("poe2_cn_de_rate") && intlDE > 0) {
      deInp.value = String(Math.round(intlDE));
    }
  }
  const cnDE = Math.max(1, Number(deInp?.value || (cnLiveDE > 0 ? cnLiveDE : intlDE)));
  const cnDC = hasCnLive && cnLiveDC > 0 ? cnLiveDC : intlDC;
  const cnMult = Math.max(0.1, Number(document.getElementById("mkt-cn-mult")?.value || 1.0));

  const badge = document.getElementById("mkt-realm-badge");
  if (badge && isCn && hasCnLive) {
    badge.className = "mkt-server-badge cn";
    badge.textContent = isFullCnLive
      ? `当前区服：腾讯国服（${cnLive.league || "瓦尔克拉斯征服者"} · ${cnItemCount} 项实盘）`
      : `当前区服：腾讯国服（${cnLive.league || "瓦尔克拉斯征服者"} · 官盘实时同步）`;
  }
  const cnDesc = document.getElementById("mkt-cn-desc");
  if (cnDesc && isCn && hasCnLive) {
    const cnMins = Number((cnLive.auto_refresh || {}).interval_min || 30);
    cnDesc.innerHTML = isFullCnLive
      ? `<strong style="color:var(--gold-strong)">腾讯国服（${escHtml(cnLive.league || "瓦尔克拉斯征服者")} · 国服实盘已接入）：</strong>已接入 <strong>${cnItemCount} 项</strong>国服实时校验行情（<strong>1 神圣 ≈ ${cnLiveDE.toFixed(0)} 崇高 ≈ ${cnLiveDC.toFixed(1)} 混沌</strong>，每 ${cnMins} 分钟自动同步），涵盖通货、预兆、熔炉印记、精华、符文、灵核、血脉辅助、雕像与先祖圣典；未收录的传奇暗金/先驱碑牌按国服实时汇率参考国际服。如需游戏内 <code>Ctrl+D</code> 悬浮查价与自由微调单品国服价，可下载「<a href="javascript:void(0)" onclick="switchWorkspace('workshop');setTimeout(()=>{if(window.PoE2Workshop)PoE2Workshop.switchTab('desktop');},160)" style="color:var(--gold-strong);text-decoration:underline">流放实验室桌面悬浮版</a>」。`
      : `<strong style="color:var(--gold-strong)">腾讯国服（${escHtml(cnLive.league || "瓦尔克拉斯征服者")} · 官盘已接入）：</strong>已测得实时汇率（<strong>1 神圣 = ${cnLiveDE.toFixed(0)} 崇高 ≈ ${cnLiveDC.toFixed(1)} 混沌</strong>）及 ${cnItemCount} 项核心硬通货实盘价；其余物品按该汇率精准换算。`;
  }

  const autoPill = document.getElementById("mkt-auto-pill");
  if (autoPill) {
    const mins = Number(autoInfo.interval_min || 30);
    const cnMins = Number((cnLive.auto_refresh || {}).interval_min || 30);
    if (isCn && hasCnLive) {
      autoPill.textContent = isCnLiveApi
        ? `国服实盘 (${cnItemCount} 项) 每 ${cnMins} 分钟自动同步 · ${cnLive.updated_at || "刚同步"}`
        : `腾讯国服官盘每 ${cnMins} 分钟自动同步 · ${cnLive.updated_at || "刚同步"}`;
      autoPill.style.borderColor = "rgba(101,202,138,.48)";
      autoPill.style.color = "#7CE3A1";
    } else {
      autoPill.textContent = `国际服后台每 ${mins} 分钟自动同步 · 页面免刷自动更新`;
      autoPill.style.borderColor = "rgba(101,202,138,.42)";
      autoPill.style.color = "#7CE3A1";
    }
  }

  const rateEl = document.getElementById("mkt-rate-badge");
  if (rateEl) {
    if (isCn) {
      rateEl.textContent = hasCnLive && cnLiveDE > 0
        ? `国服实盘：1神圣 ≈ ${cnLiveDE.toFixed(0)}崇高 ≈ ${cnLiveDC.toFixed(1)}混沌`
        : `国服通货参考国际服：1神圣 ≈ ${cnDE}崇高 ≈ ${cnDC.toFixed(1)}混沌（倍率 ${cnMult.toFixed(2)}×）`;
    } else {
      rateEl.textContent = rt.divine_to_exalted
        ? `国际服实时：1神圣 ≈ ${rt.divine_to_exalted}崇高 ≈ ${rt.divine_to_chaos}混沌`
        : "国际服汇率待同步";
    }
  }
  const metaEl = document.getElementById("mkt-meta");
  const leagueDisp = res.league_cn || res.league || "标准永恒";
  if (metaEl) {
    metaEl.textContent = isCn
      ? (hasCnLive
        ? `区服：腾讯国服（${cnLive.league || leagueDisp} · 国服实盘 ${cnItemCount} 项 + 暗金国际服参考）｜ 最近同步：${cnLive.updated_at || "—"} ｜ 共 ${res.total_matched || 0} 条`
        : `区服：腾讯国服（暂无国服实盘源 · 参考国际服实时行情）｜ 基准赛季：${leagueDisp} ｜ 共 ${res.total_matched || 0} 条`)
      : `区服：国际服（30分钟自动同步）｜ 赛季：${leagueDisp} ｜ 共 ${res.total_matched || 0} 条 ｜ 最近同步：${res.updated_at || "—"}`;
  }
  const thD = document.getElementById("mkt-th-d");
  const thE = document.getElementById("mkt-th-e");
  if (thD) thD.textContent = isCn ? (hasCnLive ? "国服神圣" : "参考神圣") : "神圣价";
  if (thE) thE.textContent = isCn ? (hasCnLive ? "国服崇高" : "参考崇高") : "崇高价";
  const portal = document.getElementById("mkt-trade-portal");
  if (portal) {
    const activeLg = isCn
      ? (cnLive.league || "瓦尔克拉斯征服者")
      : (res.league || "Conquerors of Wraeclast");
    portal.href = isCn
      ? `https://poe.game.qq.com/trade2/search/poe2/${encodeURIComponent(activeLg)}`
      : `https://www.pathofexile.com/trade2/search/poe2/${encodeURIComponent(activeLg)}`;
  }

  if (!tbody) return;
  const items = res.items || [];
  updateMarketConverter();
  renderMarketRadar(MARKET_ALL_ITEMS.length ? MARKET_ALL_ITEMS : items);
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="8" style="text-align:center;color:var(--dim);padding:20px">未检索到匹配的交易品</td></tr>';
    return;
  }
  tbody.innerHTML = items.map(it => {
    const cnHit = isCn ? (cnMap[it.name_cn || ""] || cnMap[(it.name_en || "").toLowerCase()] || null) : null;
    const ch = (cnHit && cnHit.change_pct != null) ? Number(cnHit.change_pct) : Number(it.change_7d_pct || 0);
    const chCls = ch > 0 ? "trend-up" : (ch < 0 ? "trend-down" : "");
    const chTxt = ch > 0 ? `+${ch.toFixed(1)}%` : `${ch.toFixed(1)}%`;
    const rawD = Number(it.divine || 0);
    const dispD = cnHit ? Number(cnHit.divine || 0) : (isCn ? rawD * cnMult : rawD);
    const dispE = cnHit ? Number(cnHit.exalted || 0) : (isCn ? dispD * cnDE : Number(it.exalted || 0));
    const dispC = cnHit ? Number(cnHit.chaos || 0) : (isCn ? dispD * cnDC : Number(it.chaos || 0));
    const realmTag = isCn
      ? (cnHit
        ? '<span class="tag-pill" style="border-color:rgba(101,202,138,.55);color:#7CE3A1;background:rgba(101,202,138,.10);white-space:nowrap">国服·实盘</span>'
        : (hasCnLive
          ? '<span class="tag-pill" style="border-color:rgba(216,168,90,.42);color:var(--gold-strong);white-space:nowrap">国际服参考</span>'
          : '<span class="tag-pill" style="border-color:rgba(214,69,80,.42);color:#FFB4BA;white-space:nowrap">腾讯国服·估</span>'))
      : '<span class="tag-pill" style="border-color:rgba(92,199,191,.36);color:var(--gem-teal);white-space:nowrap">国际服·实时</span>';
    const tradeBtnTxt = isCn ? "复制+国服集市 ↗" : "复制+国际集市 ↗";
    return `
      <tr>
        <td>
          <div style="font-weight:600;color:var(--text)">${escHtml(it.name_cn || it.name_en)}</div>
        </td>
        <td style="white-space:nowrap">${realmTag}</td>
        <td style="white-space:nowrap"><span class="tag-pill" style="white-space:nowrap">${escHtml(it.category || "")}</span></td>
        <td class="mono-num" style="color:var(--gold-strong);font-weight:600;white-space:nowrap">${dispD.toFixed(dispD >= 1 ? 2 : 3)} 神圣</td>
        <td class="mono-num" style="white-space:nowrap">${dispC.toFixed(1)} 混沌</td>
        <td class="mono-num" style="white-space:nowrap">${dispE.toFixed(1)} 崇高</td>
        <td class="${chCls}" style="white-space:nowrap">${chTxt}</td>
        <td style="white-space:nowrap"><button class="btn" style="padding:3px 8px;font-size:11.5px;white-space:nowrap" onclick="openTradeSearch('${escAttr(it.name_cn || "")}','${escAttr(it.name_en || "")}','${escAttr(it.category || "")}')">${tradeBtnTxt}</button></td>
      </tr>`;
  }).join("");
}

async function runMarketSearch() {
  initMarketRealmUI();
  const q = (document.getElementById("mkt-kw")?.value || "").trim();
  const cat = (document.getElementById("mkt-cat")?.value || "").trim();
  const tbody = document.getElementById("mkt-tbody");
  try {
    const res = await fetch(`/api/market/prices?q=${encodeURIComponent(q)}&category=${encodeURIComponent(cat)}&limit=120`).then(r => r.json());
    MARKET_LAST_RES = res;
    if (!q && !cat && (res.items || []).length) {
      MARKET_ALL_ITEMS = res.items;
      populateMarketConverterOptions(res.items);
    }
    const catSel = document.getElementById("mkt-cat");
    if (catSel && catSel.options.length <= 1 && (res.categories || []).length) {
      res.categories.forEach(c => {
        const opt = document.createElement("option");
        opt.value = c; opt.textContent = c;
        catSel.appendChild(opt);
      });
    }
    const lgSel = document.getElementById("mkt-league-sel");
    if (lgSel && (res.available_leagues || []).length && lgSel.options.length === 0) {
      const lgCnMap = res.available_leagues_cn || {};
      (res.available_leagues || []).forEach(lg => {
        const opt = document.createElement("option");
        opt.value = lg; opt.textContent = `国际服：${lgCnMap[lg] || lg}`;
        if (lg === res.league) opt.selected = true;
        lgSel.appendChild(opt);
      });
    }
    renderMarketTable(res);
  } catch (e) {
    if (tbody) tbody.innerHTML = `<tr><td colspan="8" style="color:var(--danger)">加载市价失败：${escHtml(e.message)}</td></tr>`;
  }
}

async function refreshMarketPrices(targetLeague = "") {
  const btn = document.getElementById("mkt-refresh-btn");
  if (btn) { btn.disabled = true; btn.textContent = "同步中…"; }
  try {
    const resp = await fetch("/api/market/refresh", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(targetLeague ? { league: targetLeague } : {}),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.detail || "同步失败");
    await runMarketSearch();
  } catch (e) {
    const metaEl = document.getElementById("mkt-meta");
    if (metaEl) metaEl.textContent = "同步失败：" + e.message;
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "立即手动刷新"; }
  }
}

function populateMarketConverterOptions(items) {
  const sel = document.getElementById("mkt-conv-item");
  if (!sel) return;
  const cur = sel.value || "__divine__";
  const baseOpts = [
    '<option value="__divine__">神圣石 (Divine Orb)</option>',
    '<option value="__chaos__">混沌石 (Chaos Orb)</option>',
    '<option value="__exalted__">崇高石 (Exalted Orb)</option>',
  ];
  const topItems = (items || [])
    .filter(x => Number(x.divine || 0) > 0 && !/^(Divine Orb|Chaos Orb|Exalted Orb)$/i.test(x.name_en || ""))
    .slice(0, 36);
  sel.innerHTML = baseOpts.join("") + topItems.map(x =>
    `<option value="${escAttr(x.name_en || x.name_cn)}">${escHtml(x.name_cn || x.name_en)} (${Number(x.divine).toFixed(2)}D)</option>`
  ).join("");
  if ([...sel.options].some(o => o.value === cur)) sel.value = cur;
}

function updateMarketConverter() {
  const out = document.getElementById("mkt-conv-out");
  const amtInp = document.getElementById("mkt-conv-amt");
  const sel = document.getElementById("mkt-conv-item");
  if (!out || !MARKET_LAST_RES) return;
  const rt = MARKET_LAST_RES.rates || {};
  const cnLive = MARKET_LAST_RES.cn_live || {};
  const isCn = MARKET_REALM === "cn";
  const intlDE = Math.max(1, Number(rt.divine_to_exalted || 120));
  const intlDC = Math.max(1, Number(rt.divine_to_chaos || 60));
  const cnLiveDC = Number((cnLive.rates || {}).divine_to_chaos || 0);
  const cnDE = Math.max(1, Number(document.getElementById("mkt-cn-de")?.value || intlDE));
  const cnMult = Math.max(0.1, Number(document.getElementById("mkt-cn-mult")?.value || 1.0));
  const effDE = isCn ? cnDE : intlDE;
  const effDC = isCn && cnLive.available && cnLiveDC > 0 ? cnLiveDC : intlDC;
  const amt = Math.max(0, Number(amtInp?.value || 0));
  const key = sel?.value || "__divine__";

  let unitDiv = 1.0;
  if (key === "__divine__") unitDiv = 1.0;
  else if (key === "__chaos__") unitDiv = 1.0 / effDC;
  else if (key === "__exalted__") unitDiv = 1.0 / effDE;
  else {
    const pool = MARKET_ALL_ITEMS.length ? MARKET_ALL_ITEMS : (MARKET_LAST_RES.items || []);
    const found = pool.find(x => (x.name_en || x.name_cn) === key);
    const cnMap = (cnLive.prices_map) || {};
    const cnHit = isCn && found ? (cnMap[found.name_cn || ""] || cnMap[(found.name_en || "").toLowerCase()] || null) : null;
    if (cnHit && Number(cnHit.divine || 0) > 0) unitDiv = Number(cnHit.divine);
    else if (found) unitDiv = Number(found.divine || 0) * (isCn ? cnMult : 1.0);
  }
  const totalD = amt * unitDiv;
  const totalC = totalD * effDC;
  const totalE = totalD * effDE;
  out.innerHTML =
    `<strong style="color:var(--gold-strong)">${totalD.toFixed(totalD >= 1 ? 2 : 3)} 神圣(D)</strong>` +
    ` &nbsp;≈&nbsp; <strong style="color:#8CECE2">${totalC.toFixed(1)} 混沌(C)</strong>` +
    ` &nbsp;≈&nbsp; <strong>${totalE.toFixed(1)} 崇高(E)</strong>`;
}

function quickFilterMarket(kw) {
  const inp = document.getElementById("mkt-kw");
  if (inp) inp.value = kw || "";
  runMarketSearch();
}

function renderMarketRadar(items) {
  const upEl = document.getElementById("mkt-radar-up");
  const dnEl = document.getElementById("mkt-radar-down");
  if (!upEl || !dnEl) return;
  const valid = (items || []).filter(x => Number(x.exalted || 0) >= 3 && Number.isFinite(Number(x.change_7d_pct)));
  const gainers = [...valid].filter(x => Number(x.change_7d_pct) > 0).sort((a, b) => Number(b.change_7d_pct) - Number(a.change_7d_pct)).slice(0, 4);
  const losers = [...valid].filter(x => Number(x.change_7d_pct) < 0).sort((a, b) => Number(a.change_7d_pct) - Number(b.change_7d_pct)).slice(0, 4);

  upEl.innerHTML = `<span style="color:#65CA8A;font-weight:700">📈 领涨：</span>` + (gainers.length
    ? gainers.map(x => `<button type="button" class="btn" style="padding:2px 8px;font-size:11px;border-color:rgba(101,202,138,.4)" onclick="quickFilterMarket('${escAttr(x.name_cn || x.name_en)}')">${escHtml(x.name_cn || x.name_en)} <span style="color:#65CA8A">+${Number(x.change_7d_pct).toFixed(0)}%</span></button>`).join("")
    : '<span style="color:var(--dim)">行情平稳</span>');
  dnEl.innerHTML = `<span style="color:#FCA5A5;font-weight:700">📉 回调：</span>` + (losers.length
    ? losers.map(x => `<button type="button" class="btn" style="padding:2px 8px;font-size:11px;border-color:rgba(248,113,113,.38)" onclick="quickFilterMarket('${escAttr(x.name_cn || x.name_en)}')">${escHtml(x.name_cn || x.name_en)} <span style="color:#FCA5A5">${Number(x.change_7d_pct).toFixed(0)}%</span></button>`).join("")
    : '<span style="color:var(--dim)">暂无明显回调</span>');
}

let WIKI_PAGES = null;
let WIKI_ACTIVE_SLUG = "";
async function ensureWikiLoaded() {
  if (WIKI_PAGES !== null) return;
  const nav = document.getElementById("wiki-nav-list");
  try {
    const res = await fetch("/api/wiki/pages").then(r => r.json());
    WIKI_PAGES = res.pages || [];
    renderWikiNav();
    if (WIKI_PAGES.length) openWikiPage(WIKI_PAGES[0].slug);
  } catch (e) {
    if (nav) nav.innerHTML = `<div style="color:var(--danger);font-size:12px">百科加载失败：${escHtml(e.message)}</div>`;
  }
}

function renderWikiNav() {
  const nav = document.getElementById("wiki-nav-list");
  if (!nav || !WIKI_PAGES) return;
  nav.innerHTML = WIKI_PAGES.map(p => `
    <button class="wiki-nav-item ${p.slug === WIKI_ACTIVE_SLUG ? "active" : ""}" onclick="openWikiPage('${escAttr(p.slug)}')">
      <div style="font-size:13px;font-weight:600;color:var(--text)">${escHtml(p.title || p.slug)}</div>
      <div style="font-size:11.5px;color:var(--muted);line-height:1.4">${escHtml((p.summary || "").slice(0, 56))}</div>
    </button>`).join("");
}

async function openWikiPage(slug) {
  WIKI_ACTIVE_SLUG = slug;
  renderWikiNav();
  const box = document.getElementById("wiki-article-box");
  if (box) box.innerHTML = '<div style="color:var(--muted);font-size:13px">正在加载章节内容…</div>';
  try {
    const res = await fetch(`/api/wiki/page/${encodeURIComponent(slug)}`).then(r => r.json());
    if (!box) return;
    const md = res.content || "";
    box.innerHTML = typeof renderMarkdown === "function" ? renderMarkdown(md) : `<pre style="white-space:pre-wrap">${escHtml(md)}</pre>`;
    box.scrollTop = 0;
  } catch (e) {
    if (box) box.innerHTML = `<div style="color:var(--danger)">加载失败：${escHtml(e.message)}</div>`;
  }
}

async function searchWikiPages() {
  const q = (document.getElementById("wiki-search-inp")?.value || "").trim();
  if (!q) {
    if (WIKI_ACTIVE_SLUG) openWikiPage(WIKI_ACTIVE_SLUG);
    return;
  }
  const box = document.getElementById("wiki-article-box");
  if (box) box.innerHTML = '<div style="color:var(--muted);font-size:13px">正在检索知识库…</div>';
  try {
    const res = await fetch(`/api/wiki/search?q=${encodeURIComponent(q)}&top_k=8`).then(r => r.json());
    const hits = res.results || [];
    if (!box) return;
    if (!hits.length) {
      box.innerHTML = `<div style="color:var(--dim);padding:20px;text-align:center">未在权威百科知识库中找到与「${escHtml(q)}」相关的段落。</div>`;
      return;
    }
    box.innerHTML = `
      <div style="font-size:12.5px;color:var(--muted);margin-bottom:10px">检索「${escHtml(q)}」命中 ${hits.length} 条权威段落（点击章节标题阅读全文）：</div>
      ${hits.map(h => `
        <div style="padding:12px;margin-bottom:10px;border-radius:var(--radius);background:var(--panel);border:1px solid var(--border)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px">
            <button class="btn btn-gold-outline" style="padding:2px 8px;font-size:12px" onclick="openWikiPage('${escAttr(h.slug)}')">${escHtml(h.title || h.slug)}</button>
            <span style="font-size:12px;color:var(--gold-strong);font-weight:600">${escHtml(h.heading || "")}</span>
          </div>
          <div style="font-size:12.5px;line-height:1.65">${typeof renderMarkdown === "function" ? renderMarkdown(h.snippet || "") : escHtml(h.snippet || "")}</div>
        </div>`).join("")}`;
  } catch (e) {
    if (box) box.innerHTML = `<div style="color:var(--danger)">搜索失败：${escHtml(e.message)}</div>`;
  }
}

