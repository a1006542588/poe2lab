/* ==========================================================================
   流放实验室 · 玩家 0-Token 高频实用中枢 (window.PoE2PlayerHub) v7.0
   1. HD HTML5 Canvas 海报生成器（装备鉴宝卡 + 异界打金 ROI 战报）
   2. 仓库批量鉴宝（「垃圾还是宝？」1–12 件）+ 官方 Trade2 Weighted Sum 双服捡漏器
   3. 957 涂油省钱反查（已有情感反推 + 目标属性低价平替）+ 1.0 异界打金 ROI 对比
   4. 暴毙一键体检诊室（自动读取 PoB2 面板 -> 3 步低成本改车单 + 市集搜漏）
   5. 构筑广场 30 秒选流派向导 + 玩家自主投稿构筑弹窗
   ========================================================================== */
(function () {
  const SAMPLE_BATCH_ITEMS = `Item Class: Amulets
Rarity: Rare
Storm Torc
Jade Amulet
--------
Item Level: 81
--------
+15 to Dexterity (implicit)
--------
+48 to Spirit
+3 to Level of all Projectile Skills
+76 to maximum Life
+35% to Lightning Resistance
===
物品类别: 戒指
稀 有 度: 稀有
灵魂枷锁
蓝玉戒指
--------
物品等级: 82
--------
+28% 冰霜抗性 (implicit)
--------
+88 最大生命
+42% 闪电抗性
+39% 火焰抗性
+32% 混沌抗性
+28% 物品稀有度提高`;

  const STATE = {
    appraiseRealm: "intl",
    lastBatch: null,
    tradeMeta: null,
    tradePreset: "res_life",
    tradeSlot: "body",
    tradeMinSum: 115,
    tradeMaxDiv: 2,
    tradeMinIlvl: 0,
    tradeOpenSuffix: false,
    tradeOpenPrefix: false,
    tradeNoCorrupt: true,
    tradeWeights: [
      { key: "total_ele_res", w: 1.0 },
      { key: "chaos_res", w: 1.8 },
      { key: "total_life", w: 0.45 },
    ],
    tradeMust: [],
    lastTradeRes: null,

    anointRealm: "intl",
    anointQuery: "",
    anointOwned: [],
    anointBudgetEx: 0,
    anointOnlyExclusive: false,
    lastAnointRes: null,

    roiMph: 16,
    lastRoiRes: null,

    wizardGoal: "allround",
    wizardStyle: "any",
    wizardBudget: "starter",
    lastWizardRes: null,

    deathRealm: "intl",
    lastDeathRes: null,

    lastPosterDataUrl: "",
    lastPosterFilename: "poe2lab_poster.png",
  };

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function notify(msg) {
    if (window.PoE2Workshop && typeof window.PoE2Workshop.toast === "function") {
      window.PoE2Workshop.toast(msg);
      return;
    }
    if (typeof showToast === "function") {
      showToast(msg);
      return;
    }
    let el = document.getElementById("ph-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "ph-toast";
      Object.assign(el.style, {
        position: "fixed", right: "20px", bottom: "20px", zIndex: 10050,
        padding: "9px 15px", borderRadius: "8px",
        background: "linear-gradient(180deg,#231D29,#141118)",
        border: "1px solid var(--gold)", color: "var(--gold-strong)",
        fontSize: "13px", fontWeight: "600", boxShadow: "0 10px 28px rgba(0,0,0,0.68)",
      });
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.style.display = "block";
    clearTimeout(el._t);
    el._t = setTimeout(() => { el.style.display = "none"; }, 2400);
  }

  async function copyText(text, label = "内容") {
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      notify(`已复制${label}`);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      notify(`已复制${label}`);
    }
  }

  function gradeColors(grade) {
    switch (grade) {
      case "S+": return { fg: "#FFD97D", bg: "rgba(255,217,125,0.16)", bd: "rgba(255,217,125,0.62)", hex: "#FFD97D" };
      case "S":  return { fg: "#F2CE84", bg: "rgba(216,168,90,0.16)", bd: "rgba(216,168,90,0.55)", hex: "#F2CE84" };
      case "A":  return { fg: "#7EE6DD", bg: "rgba(92,199,191,0.14)", bd: "rgba(92,199,191,0.48)", hex: "#7EE6DD" };
      case "B":  return { fg: "#93C5FD", bg: "rgba(96,165,250,0.13)", bd: "rgba(96,165,250,0.42)", hex: "#93C5FD" };
      default:   return { fg: "#9A92A8", bg: "rgba(154,146,168,0.12)", bd: "rgba(154,146,168,0.35)", hex: "#9A92A8" };
    }
  }

  /* ========================================================================
     MODULE 1: HD HTML5 Canvas 海报渲染引擎（装备鉴宝海报 & 打金 ROI 战报）
     ======================================================================== */
  function roundRectPath(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function drawCornerFiligree(ctx, x, y, w, h, color) {
    const len = 18;
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    const corners = [
      [x, y, 1, 1], [x + w, y, -1, 1],
      [x, y + h, 1, -1], [x + w, y + h, -1, -1],
    ];
    corners.forEach(([cx, cy, dx, dy]) => {
      ctx.beginPath();
      ctx.moveTo(cx, cy + dy * len);
      ctx.lineTo(cx, cy);
      ctx.lineTo(cx + dx * len, cy);
      ctx.stroke();
    });
  }

  function wrapLines(ctx, text, maxW) {
    const s = String(text || "");
    const lines = [];
    let cur = "";
    for (const ch of s) {
      if (ctx.measureText(cur + ch).width > maxW && cur) {
        lines.push(cur);
        cur = ch;
      } else {
        cur += ch;
      }
    }
    if (cur) lines.push(cur);
    return lines.length ? lines : [""];
  }

  function renderItemPosterCanvas(item) {
    const W = 960;
    const mods = item.mods || [];
    const imps = item.implicit_mods || [];
    const H = Math.max(620, 415 + imps.length * 32 + mods.length * 46);

    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");

    // 1. Dark basalt background
    const bgGrad = ctx.createLinearGradient(0, 0, W, H);
    bgGrad.addColorStop(0, "#0E0C12");
    bgGrad.addColorStop(0.5, "#15121C");
    bgGrad.addColorStop(1, "#0B0A0F");
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);

    // Subtle radial sanctuary glow
    const rad = ctx.createRadialGradient(W * 0.78, 120, 10, W * 0.78, 120, 420);
    const gc = gradeColors(item.grade);
    rad.addColorStop(0, item.grade === "S+" || item.grade === "S" ? "rgba(216,168,90,0.20)" : "rgba(92,199,191,0.14)");
    rad.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = rad;
    ctx.fillRect(0, 0, W, H);

    // Outer & inner hairline frame
    roundRectPath(ctx, 20, 20, W - 40, H - 40, 14);
    ctx.strokeStyle = "rgba(216,168,90,0.34)";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    roundRectPath(ctx, 28, 28, W - 56, H - 56, 10);
    ctx.strokeStyle = "rgba(216,168,90,0.14)";
    ctx.lineWidth = 1;
    ctx.stroke();
    drawCornerFiligree(ctx, 20, 20, W - 40, H - 40, "#D8A85A");

    // Top eyebrow bar
    ctx.fillStyle = "#D8A85A";
    ctx.font = '600 15px "Microsoft YaHei", "PingFang SC", sans-serif';
    ctx.fillText("流放实验室 · POE2 LAB  |  1.0 瓦尔克拉斯征服者 · 装备鉴宝评定", 52, 66);

    const dateStr = new Date().toISOString().slice(0, 10);
    ctx.fillStyle = "#8D859B";
    ctx.font = '500 14px Consolas, monospace';
    ctx.textAlign = "right";
    ctx.fillText(`poe2lab.cc · ${dateStr}`, W - 52, 66);
    ctx.textAlign = "left";

    // Header divider
    ctx.strokeStyle = "rgba(216,168,90,0.24)";
    ctx.beginPath();
    ctx.moveTo(52, 84);
    ctx.lineTo(W - 52, 84);
    ctx.stroke();

    // Item Title & Subtitle
    const isUnique = String(item.rarity || "").includes("传奇") || String(item.rarity || "").toLowerCase() === "unique";
    ctx.fillStyle = isUnique ? "#F59E0B" : "#F5D999";
    ctx.font = '700 34px "Microsoft YaHei", "PingFang SC", sans-serif';
    ctx.fillText(String(item.name || "未命名装备").slice(0, 22), 52, 134);

    ctx.fillStyle = "#DDD6C8";
    ctx.font = '600 18px "Microsoft YaHei", "PingFang SC", sans-serif';
    const metaLine = `${item.base_name || ""}  ·  ${item.category || "未知部位"}  ·  ${item.rarity || "稀有"}  ·  物等 iLvl ${item.ilvl || "—"}`;
    ctx.fillText(metaLine, 52, 168);

    // Prefix / Suffix slot strip
    const slotText = `前缀 ${item.prefix_count || 0}/3（空 ${item.open_prefixes || 0}）   |   后缀 ${item.suffix_count || 0}/3（空 ${item.open_suffixes || 0}）   |   T1 词缀 ×${item.t1_count || 0}${item.corrupted ? "   |   已腐化" : ""}`;
    ctx.fillStyle = "#9E95AC";
    ctx.font = '500 14px "Microsoft YaHei", sans-serif';
    ctx.fillText(slotText, 52, 198);

    // Grade Medallion on Right
    const gx = W - 148, gy = 148, gr = 56;
    ctx.save();
    ctx.beginPath();
    ctx.arc(gx, gy, gr, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(18,15,24,0.92)";
    ctx.fill();
    ctx.lineWidth = 3;
    ctx.strokeStyle = gc.hex;
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(gx, gy, gr - 7, 0, Math.PI * 2);
    ctx.lineWidth = 1;
    ctx.strokeStyle = "rgba(255,255,255,0.18)";
    ctx.stroke();

    ctx.textAlign = "center";
    ctx.fillStyle = gc.hex;
    ctx.font = '800 38px Georgia, serif';
    ctx.fillText(String(item.grade || "A"), gx, gy + 8);
    ctx.fillStyle = "#D5CEC0";
    ctx.font = '700 14px Consolas, monospace';
    ctx.fillText(`${item.score || 0} 分`, gx, gy + 32);
    ctx.restore();
    ctx.textAlign = "left";

    // Verdict Box
    roundRectPath(ctx, 52, 222, W - 104, 52, 8);
    ctx.fillStyle = "rgba(216,168,90,0.09)";
    ctx.fill();
    ctx.strokeStyle = "rgba(216,168,90,0.32)";
    ctx.lineWidth = 1;
    ctx.stroke();

    ctx.fillStyle = "#F2CE84";
    ctx.font = '700 16px "Microsoft YaHei", sans-serif';
    ctx.fillText(`鉴宝定性：${item.verdict || ""}`, 68, 254);

    let y = 296;

    // Implicit mods
    if (imps.length) {
      imps.forEach(imp => {
        roundRectPath(ctx, 52, y - 20, W - 104, 28, 6);
        ctx.fillStyle = "rgba(92,199,191,0.08)";
        ctx.fill();
        ctx.fillStyle = "#7EE6DD";
        ctx.font = '600 14px "Microsoft YaHei", sans-serif';
        ctx.fillText(`基底  ${imp}`, 66, y);
        y += 32;
      });
      y += 6;
    }

    // Explicit mods section header
    ctx.fillStyle = "#B8AFBE";
    ctx.font = '600 13px "Microsoft YaHei", sans-serif';
    ctx.fillText("词缀解析（前后缀 · 1.0 真实阶数 T 级 · 核心标签）", 52, y);
    y += 14;

    mods.forEach((m, idx) => {
      const rowH = 38;
      roundRectPath(ctx, 52, y, W - 104, rowH, 7);
      ctx.fillStyle = idx % 2 === 0 ? "rgba(255,255,255,0.035)" : "rgba(255,255,255,0.018)";
      ctx.fill();
      ctx.strokeStyle = m.tier === 1 ? "rgba(242,206,132,0.34)" : "rgba(255,255,255,0.06)";
      ctx.lineWidth = 1;
      ctx.stroke();

      // Prefix/Suffix pill
      const isPre = String(m.affix || "").includes("前");
      const isSuf = String(m.affix || "").includes("后");
      roundRectPath(ctx, 62, y + 8, 44, 22, 5);
      ctx.fillStyle = isPre ? "rgba(56,189,248,0.16)" : (isSuf ? "rgba(245,158,11,0.16)" : "rgba(148,163,184,0.14)");
      ctx.fill();
      ctx.fillStyle = isPre ? "#7DD3FC" : (isSuf ? "#FCD34D" : "#CBD5E1");
      ctx.font = '700 12px "Microsoft YaHei", sans-serif';
      ctx.textAlign = "center";
      ctx.fillText(isPre ? "前缀" : (isSuf ? "后缀" : "词缀"), 84, y + 23);

      // Tier pill
      const tierCol = m.tier === 1 ? "#FFD97D" : (m.tier === 2 ? "#6EE7B7" : (m.tier === 3 ? "#7EE6DD" : "#9E95AC"));
      roundRectPath(ctx, 114, y + 8, 56, 22, 5);
      ctx.fillStyle = m.tier === 1 ? "rgba(255,217,125,0.16)" : "rgba(255,255,255,0.05)";
      ctx.fill();
      ctx.fillStyle = tierCol;
      ctx.font = '700 12px Consolas, monospace';
      ctx.fillText(m.tier_label || "—", 142, y + 23);

      // Mod text (Chinese)
      ctx.textAlign = "left";
      ctx.fillStyle = "#F3EEE4";
      ctx.font = '600 15px "Microsoft YaHei", sans-serif';
      const modText = String(m.zh || m.raw || "");
      ctx.fillText(modText.length > 42 ? modText.slice(0, 41) + "…" : modText, 184, y + 24);

      // Value tag on right
      if (m.tag) {
        ctx.textAlign = "right";
        ctx.fillStyle = "#D8A85A";
        ctx.font = '600 12px "Microsoft YaHei", sans-serif';
        ctx.fillText(m.tag, W - 68, y + 23);
        ctx.textAlign = "left";
      }
      y += 44;
    });

    // Dual-realm price bar
    const py = H - 120;
    roundRectPath(ctx, 52, py, W - 104, 52, 8);
    ctx.fillStyle = "rgba(10,9,14,0.88)";
    ctx.fill();
    ctx.strokeStyle = "rgba(216,168,90,0.28)";
    ctx.stroke();

    const pr = item.price_ref || {};
    ctx.fillStyle = "#7EE6DD";
    ctx.font = '600 14px "Microsoft YaHei", sans-serif';
    ctx.fillText(`国际服参考：${pr.intl_text || "—"}`, 70, py + 31);

    ctx.fillStyle = "#F5A3AA";
    ctx.textAlign = "right";
    ctx.fillText(`腾讯国服参考：${pr.cn_text || "—"}`, W - 70, py + 31);
    ctx.textAlign = "left";

    // Footer
    ctx.fillStyle = "#8A8198";
    ctx.font = '500 13px "Microsoft YaHei", sans-serif';
    ctx.fillText("由「流放实验室 · poe2lab.cc」免费生成 · 支持国服/国际服双语鉴宝、仿真做装与桌面悬浮查价", 52, H - 40);

    return canvas;
  }

  function renderFarmingPosterCanvas(roiData) {
    const W = 960;
    const H = 640;
    const canvas = document.createElement("canvas");
    canvas.width = W;
    canvas.height = H;
    const ctx = canvas.getContext("2d");

    const bgGrad = ctx.createLinearGradient(0, 0, W, H);
    bgGrad.addColorStop(0, "#0D0C12");
    bgGrad.addColorStop(1, "#16121D");
    ctx.fillStyle = bgGrad;
    ctx.fillRect(0, 0, W, H);

    roundRectPath(ctx, 20, 20, W - 40, H - 40, 14);
    ctx.strokeStyle = "rgba(216,168,90,0.36)";
    ctx.lineWidth = 1.5;
    ctx.stroke();
    drawCornerFiligree(ctx, 20, 20, W - 40, H - 40, "#D8A85A");

    ctx.fillStyle = "#F2CE84";
    ctx.font = '700 28px "Microsoft YaHei", sans-serif';
    ctx.fillText("PoE2 1.0 异界打金策略 · 实时双服 ROI 收益榜", 52, 76);

    const rates = roiData.rates || {};
    ctx.fillStyle = "#ABA2B8";
    ctx.font = '600 14px "Microsoft YaHei", sans-serif';
    ctx.fillText(
      `刷图效率：${roiData.maps_per_hour || 16} 张/小时  |  国际服 1D ≈ ${rates.intl_de || 130}E  |  腾讯国服 1D = ${rates.cn_de || 123}E`,
      52,
      108
    );

    const list = (roiData.strategies || []).slice(0, 6);
    const maxVal = Math.max(1, ...list.map(x => Math.max(x.intl_d_per_hr || 0, x.cn_d_per_hr || 0)));
    let y = 144;

    list.forEach((st, idx) => {
      roundRectPath(ctx, 52, y, W - 104, 66, 8);
      ctx.fillStyle = idx === 0 ? "rgba(216,168,90,0.10)" : "rgba(255,255,255,0.03)";
      ctx.fill();
      ctx.strokeStyle = idx === 0 ? "rgba(216,168,90,0.42)" : "rgba(255,255,255,0.08)";
      ctx.stroke();

      ctx.fillStyle = idx === 0 ? "#FFD97D" : "#F0EBE1";
      ctx.font = '700 15px "Microsoft YaHei", sans-serif';
      ctx.fillText(`#${idx + 1}  ${st.name}`, 68, y + 24);

      ctx.fillStyle = "#9C94AA";
      ctx.font = '500 12px "Microsoft YaHei", sans-serif';
      ctx.fillText(`单图成本 ${st.cost_per_map_d}D · 推荐 ${st.master}`, 68, y + 48);

      // Dual bars
      const barX = 480, barW = 290;
      const wIntl = Math.max(8, Math.round(((st.intl_d_per_hr || 0) / maxVal) * barW));
      const wCn = Math.max(8, Math.round(((st.cn_d_per_hr || 0) / maxVal) * barW));

      roundRectPath(ctx, barX, y + 14, wIntl, 14, 4);
      ctx.fillStyle = "#5CC7BF";
      ctx.fill();
      ctx.fillStyle = "#7EE6DD";
      ctx.font = '700 13px Consolas, monospace';
      ctx.fillText(`国际 ${st.intl_d_per_hr} D/h`, barX + wIntl + 8, y + 26);

      roundRectPath(ctx, barX, y + 36, wCn, 14, 4);
      ctx.fillStyle = "#D8A85A";
      ctx.fill();
      ctx.fillStyle = "#F2CE84";
      ctx.fillText(`国服 ${st.cn_d_per_hr} D/h`, barX + wCn + 8, y + 48);

      y += 74;
    });

    ctx.fillStyle = "#8D859B";
    ctx.font = '500 13px "Microsoft YaHei", sans-serif';
    ctx.fillText("数据驱动：国际服 poe.ninja + 腾讯国服官方集市自动同步  |  流放实验室 poe2lab.cc", 52, H - 38);
    return canvas;
  }

  function ensurePosterModal() {
    let m = document.getElementById("ph-poster-modal");
    if (m) return m;
    m = document.createElement("div");
    m.id = "ph-poster-modal";
    m.className = "modal-bg";
    m.onclick = (e) => { if (e.target === m) m.classList.remove("open"); };
    m.innerHTML = `
      <div class="modal" style="max-width:860px;width:95vw;max-height:92dvh;display:flex;flex-direction:column">
        <div class="modal-hdr">
          <h3 id="ph-poster-title" style="color:var(--gold-strong)">高清鉴宝海报预览</h3>
          <button class="btn btn-icon" onclick="document.getElementById('ph-poster-modal').classList.remove('open')" title="关闭">
            <svg class="ic" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div style="padding:14px 18px;overflow-y:auto;display:flex;flex-direction:column;gap:12px;align-items:center">
          <img id="ph-poster-img" alt="高清海报预览" style="width:100%;max-width:780px;border-radius:10px;border:1px solid var(--gold-border);box-shadow:0 12px 32px rgba(0,0,0,0.65)" />
          <div style="display:flex;gap:10px;flex-wrap:wrap;justify-content:center;width:100%">
            <button class="btn btn-primary" onclick="PoE2PlayerHub.downloadPoster()">下载高清 PNG 海报</button>
            <button class="btn btn-gold-outline" onclick="PoE2PlayerHub.copyPosterImage()">复制图片到剪贴板（发 QQ / 微信群）</button>
            <button class="btn" onclick="document.getElementById('ph-poster-modal').classList.remove('open')">关闭</button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(m);
    return m;
  }

  function openPosterFromCanvas(canvas, title, filename) {
    const url = canvas.toDataURL("image/png");
    STATE.lastPosterDataUrl = url;
    STATE.lastPosterFilename = filename;
    const m = ensurePosterModal();
    document.getElementById("ph-poster-title").textContent = title;
    document.getElementById("ph-poster-img").src = url;
    m.classList.add("open");
  }

  function openItemPoster(item) {
    if (!item) return;
    const canvas = renderItemPosterCanvas(item);
    const safeName = String(item.name || "item").replace(/[^\w\u4e00-\u9fa5-]+/g, "_").slice(0, 28);
    openPosterFromCanvas(canvas, `装备鉴宝海报 · ${item.name} (${item.grade})`, `poe2lab_${safeName}_${item.grade}.png`);
  }

  function openFarmingPoster() {
    if (!STATE.lastRoiRes) { notify("请先加载打金 ROI 数据"); return; }
    const canvas = renderFarmingPosterCanvas(STATE.lastRoiRes);
    openPosterFromCanvas(canvas, "PoE2 1.0 异界打金策略 ROI 战报海报", `poe2lab_farming_roi_${STATE.roiMph}mph.png`);
  }

  function downloadPoster() {
    if (!STATE.lastPosterDataUrl) return;
    const a = document.createElement("a");
    a.href = STATE.lastPosterDataUrl;
    a.download = STATE.lastPosterFilename || "poe2lab_poster.png";
    document.body.appendChild(a);
    a.click();
    a.remove();
    notify(`已保存：${STATE.lastPosterFilename}`);
  }

  async function copyPosterImage() {
    if (!STATE.lastPosterDataUrl) return;
    try {
      const resp = await fetch(STATE.lastPosterDataUrl);
      const blob = await resp.blob();
      await navigator.clipboard.write([new ClipboardItem({ "image/png": blob })]);
      notify("已复制高清海报图片！可直接 Ctrl+V 发到 QQ / 微信群");
    } catch {
      notify("当前浏览器不支持直接复制图片，请点击左侧「下载高清 PNG 海报」");
    }
  }

  async function exportRawTextPoster(rawText) {
    const raw = String(rawText || "").trim();
    if (!raw) { notify("暂无可生成海报的装备文本"); return; }
    try {
      const data = await fetch("/api/tools/appraise_item", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: raw, realm: STATE.appraiseRealm }),
      }).then(r => r.json());
      if (!data || !data.ok) throw new Error(data?.detail || "鉴宝失败");
      openItemPoster(data);
    } catch (e) {
      notify("生成鉴宝海报失败：" + (e.message || e));
    }
  }

  /* ========================================================================
     MODULE 2: 实用工坊子页「鉴宝与搜漏」（批量鉴宝 + Weighted Sum 捡漏器）
     ======================================================================== */
  async function renderAppraiseStudio(container) {
    if (!container) return;
    container.innerHTML = `
      <div class="wk-split">
        <!-- LEFT: 仓库批量鉴宝（「垃圾还是宝？」） -->
        <div>
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div>
                <h3 style="margin:0;font-size:15.5px;color:var(--gold-strong)">仓库批量鉴宝 · 「垃圾还是宝？」(0-Token 秒判)</h3>
                <div style="font-size:12px;color:var(--muted);margin-top:3px">游戏内对 1–12 件装备连续 Ctrl+C 粘贴到下方（国服/国际服中英文全支持），一键排出 S+/S/A/B/C 留卖等级、真实 T 级与高清分享海报。</div>
              </div>
              <div style="display:flex;gap:6px;flex-shrink:0">
                <button class="btn" style="padding:4px 10px;font-size:12px" onclick="PoE2PlayerHub.fillBatchSample()">载入示例</button>
                <select id="ph-app-realm" style="width:106px;height:30px;font-size:12px" onchange="PoE2PlayerHub.setAppraiseRealm(this.value)">
                  <option value="intl" ${STATE.appraiseRealm === "intl" ? "selected" : ""}>国际服市价</option>
                  <option value="cn" ${STATE.appraiseRealm === "cn" ? "selected" : ""}>腾讯国服</option>
                </select>
              </div>
            </div>
            <textarea id="ph-batch-input" rows="7" style="width:100%;font-family:var(--font-mono);font-size:12px;resize:vertical;margin-bottom:10px" placeholder="粘贴 1–12 件游戏内 Ctrl+C 的装备文本（多件直接顺序粘贴，自动按 Item Class / 物品类别 分割）…"></textarea>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <button class="btn btn-primary" id="ph-batch-run-btn" onclick="PoE2PlayerHub.runBatchAppraise()">一键批量鉴宝定级</button>
              <button class="btn" onclick="document.getElementById('ph-batch-input').value='';document.getElementById('ph-batch-results').innerHTML=''">清空</button>
              <span style="font-size:11.5px;color:var(--dim);margin-left:auto">支持一键生成 PNG 鉴宝海报 / 送进仿真做装台 / 直达官方 Trade2</span>
            </div>
          </div>

          <div id="ph-batch-results"></div>
        </div>

        <!-- RIGHT STICKY: 官方市集 Weighted Sum 一键捡漏器 -->
        <div class="wk-sticky-col">
          <div class="wk-card">
            <div class="wk-card-hdr">
              <div>
                <h3 style="margin:0;font-size:15px;color:var(--gold-strong)">官方市集 Weighted Sum 加权捡漏器</h3>
                <div style="font-size:11.5px;color:var(--muted);margin-top:2px">100% 真实 GGG / 腾讯官方 Trade2 Stat ID，内置异步秒买 + 在线双态过滤，淘市集被低估极品。</div>
              </div>
            </div>

            <div style="display:flex;justify-content:space-between;align-items:center;gap:6px;margin-bottom:8px;flex-wrap:wrap">
              <span style="font-size:12px;color:var(--muted)">1.0 热门捡漏预设</span>
              <button class="btn btn-gold-outline" style="padding:3px 9px;font-size:11.5px" onclick="PoE2PlayerHub.autofillTradeFromPob()">自动读取我导入的 PoB2 缺口抗性</button>
            </div>
            <div id="ph-trade-presets" style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px"></div>

            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-bottom:10px">
              <div>
                <label style="font-size:11.5px;color:var(--muted);display:block;margin-bottom:3px">装备部位</label>
                <select id="ph-tr-slot" style="font-size:12px" onchange="PoE2PlayerHub.onTradeInputChange()"></select>
              </div>
              <div>
                <label style="font-size:11.5px;color:var(--muted);display:block;margin-bottom:3px">最低加权总分</label>
                <input id="ph-tr-minsum" type="number" step="5" min="10" value="${STATE.tradeMinSum}" class="mono-num" style="font-size:12px" oninput="PoE2PlayerHub.onTradeInputChange()" />
              </div>
              <div>
                <label style="font-size:11.5px;color:var(--muted);display:block;margin-bottom:3px">最高预算 (D)</label>
                <input id="ph-tr-maxdiv" type="number" step="0.5" min="0" value="${STATE.tradeMaxDiv}" class="mono-num" style="font-size:12px" oninput="PoE2PlayerHub.onTradeInputChange()" />
              </div>
            </div>

            <div style="display:flex;gap:12px;flex-wrap:wrap;margin-bottom:10px;font-size:12px;color:var(--text)">
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;margin:0"><input type="checkbox" id="ph-tr-osuf" style="width:auto" onchange="PoE2PlayerHub.onTradeInputChange()" /> 至少 1 空后缀</label>
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;margin:0"><input type="checkbox" id="ph-tr-opre" style="width:auto" onchange="PoE2PlayerHub.onTradeInputChange()" /> 至少 1 空前缀</label>
              <label style="display:inline-flex;align-items:center;gap:5px;cursor:pointer;margin:0"><input type="checkbox" id="ph-tr-nocorr" style="width:auto" checked onchange="PoE2PlayerHub.onTradeInputChange()" /> 排除已腐化</label>
            </div>

            <div style="margin-bottom:10px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px">
                <span style="font-size:12px;font-weight:600;color:var(--gold-strong)">加权词条列表（权重越高越优先）</span>
                <button class="btn" style="padding:2px 8px;font-size:11px" onclick="PoE2PlayerHub.addTradeWeightRow()">+ 添加权重词条</button>
              </div>
              <div id="ph-tr-weights-list" style="display:flex;flex-direction:column;gap:6px"></div>
            </div>

            <div style="margin-bottom:12px">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:5px">
                <span style="font-size:12px;font-weight:600;color:#7EE6DD">必选下限（AND 强制达标）</span>
                <button class="btn" style="padding:2px 8px;font-size:11px" onclick="PoE2PlayerHub.addTradeMustRow()">+ 添加必选</button>
              </div>
              <div id="ph-tr-must-list" style="display:flex;flex-direction:column;gap:6px"></div>
            </div>

            <div id="ph-tr-output" style="padding:10px 12px;border-radius:8px;background:rgba(9,8,12,0.85);border:1px solid var(--gold-border)">
              <div style="font-size:12px;color:var(--muted)">正在加载官方市集词缀清单…</div>
            </div>
          </div>
        </div>
      </div>`;

    await loadTradeMetaAndRender();
  }

  async function loadTradeMetaAndRender() {
    if (!STATE.tradeMeta) {
      try {
        STATE.tradeMeta = await fetch("/api/tools/trade_presets").then(r => r.json());
      } catch {
        return;
      }
    }
    const presetsBox = document.getElementById("ph-trade-presets");
    if (presetsBox) {
      presetsBox.innerHTML = (STATE.tradeMeta.presets || []).map(p => `
        <button type="button" class="btn ${STATE.tradePreset === p.key ? "btn-gold-outline" : ""}" style="padding:4px 9px;font-size:11.5px" onclick="PoE2PlayerHub.selectTradePreset('${esc(p.key)}')">${esc(p.label.split("（")[0])}</button>
      `).join("");
    }
    const slotSel = document.getElementById("ph-tr-slot");
    if (slotSel) {
      slotSel.innerHTML = (STATE.tradeMeta.slots || []).map(s => `<option value="${esc(s.key)}" ${STATE.tradeSlot === s.key ? "selected" : ""}>${esc(s.label)}</option>`).join("");
    }
    renderTradeFilterRows();
    await rebuildWeightedTrade();
  }

  function selectTradePreset(key) {
    const p = (STATE.tradeMeta?.presets || []).find(x => x.key === key);
    if (!p) return;
    STATE.tradePreset = key;
    STATE.tradeSlot = p.slot || "any";
    STATE.tradeMinSum = p.min_sum || 95;
    STATE.tradeMaxDiv = p.max_div || 2;
    STATE.tradeWeights = (p.weights || []).map(w => ({ key: w.key, w: w.w }));
    STATE.tradeMust = (p.must || []).map(m => ({ key: m.key, min: m.min }));
    const slotSel = document.getElementById("ph-tr-slot");
    const minEl = document.getElementById("ph-tr-minsum");
    const maxEl = document.getElementById("ph-tr-maxdiv");
    if (slotSel) slotSel.value = STATE.tradeSlot;
    if (minEl) minEl.value = String(STATE.tradeMinSum);
    if (maxEl) maxEl.value = String(STATE.tradeMaxDiv);
    loadTradeMetaAndRender();
  }

  function autofillTradeFromPob() {
    const df = window.POB2_LIVE_CALC?.defense || window.POB2_PROFILE?.calculated?.defense;
    if (!df) {
      notify("尚未导入 PoB2 构筑，请先在「天赋构筑台」导入你的角色！");
      return;
    }
    const weights = [];
    const gaps = [
      ["fire_res", 75 - Number(df.fire_res ?? 75)],
      ["cold_res", 75 - Number(df.cold_res ?? 75)],
      ["light_res", 75 - Number(df.light_res ?? 75)],
      ["chaos_res", 45 - Number(df.chaos_res ?? 0)],
    ];
    gaps.forEach(([k, g]) => {
      if (g > 0) weights.push({ key: k, w: k === "chaos_res" ? 2.0 : 1.5 });
    });
    if (!weights.length) weights.push({ key: "total_ele_res", w: 1.0 }, { key: "chaos_res", w: 1.6 });
    weights.push((df.energy_shield || 0) > (df.life || 0) ? { key: "total_es", w: 0.3 } : { key: "total_life", w: 0.45 });
    STATE.tradePreset = "";
    STATE.tradeSlot = "ring";
    STATE.tradeWeights = weights;
    STATE.tradeMinSum = 90;
    const slotSel = document.getElementById("ph-tr-slot");
    const minEl = document.getElementById("ph-tr-minsum");
    if (slotSel) slotSel.value = "ring";
    if (minEl) minEl.value = "90";
    renderTradeFilterRows();
    rebuildWeightedTrade();
    notify("已自动根据你的 PoB2 面板缺口生成补抗加权方案！");
  }

  function renderTradeFilterRows() {
    const stats = STATE.tradeMeta?.stats || [];
    const optsHtml = (selKey) => stats.map(s => `<option value="${esc(s.key)}" ${s.key === selKey ? "selected" : ""}>${esc(s.label)}</option>`).join("");

    const wBox = document.getElementById("ph-tr-weights-list");
    if (wBox) {
      wBox.innerHTML = STATE.tradeWeights.map((row, i) => `
        <div style="display:flex;gap:6px;align-items:center">
          <select style="flex:1;font-size:12px" onchange="PoE2PlayerHub.updateTradeWeight(${i}, 'key', this.value)">${optsHtml(row.key)}</select>
          <input type="number" step="0.1" min="0.1" value="${row.w}" class="mono-num" style="width:68px;font-size:12px" title="权重倍数" oninput="PoE2PlayerHub.updateTradeWeight(${i}, 'w', this.value)" />
          <button class="btn" style="padding:3px 7px;font-size:11px" onclick="PoE2PlayerHub.removeTradeWeight(${i})">✕</button>
        </div>
      `).join("");
    }

    const mBox = document.getElementById("ph-tr-must-list");
    if (mBox) {
      mBox.innerHTML = STATE.tradeMust.length ? STATE.tradeMust.map((row, i) => `
        <div style="display:flex;gap:6px;align-items:center">
          <select style="flex:1;font-size:12px" onchange="PoE2PlayerHub.updateTradeMust(${i}, 'key', this.value)">${optsHtml(row.key)}</select>
          <input type="number" step="1" value="${row.min}" class="mono-num" style="width:68px;font-size:12px" title="最低数值" oninput="PoE2PlayerHub.updateTradeMust(${i}, 'min', this.value)" />
          <button class="btn" style="padding:3px 7px;font-size:11px" onclick="PoE2PlayerHub.removeTradeMust(${i})">✕</button>
        </div>
      `).join("") : '<div style="font-size:11.5px;color:var(--dim)">暂无强制下限（纯按上方权重总和排序）</div>';
    }
  }

  function updateTradeWeight(idx, field, val) {
    if (!STATE.tradeWeights[idx]) return;
    STATE.tradeWeights[idx][field] = field === "w" ? Number(val || 1) : val;
    rebuildWeightedTrade();
  }
  function removeTradeWeight(idx) {
    STATE.tradeWeights.splice(idx, 1);
    renderTradeFilterRows();
    rebuildWeightedTrade();
  }
  function addTradeWeightRow() {
    STATE.tradeWeights.push({ key: "total_ele_res", w: 1.0 });
    renderTradeFilterRows();
    rebuildWeightedTrade();
  }
  function updateTradeMust(idx, field, val) {
    if (!STATE.tradeMust[idx]) return;
    STATE.tradeMust[idx][field] = field === "min" ? Number(val || 0) : val;
    rebuildWeightedTrade();
  }
  function removeTradeMust(idx) {
    STATE.tradeMust.splice(idx, 1);
    renderTradeFilterRows();
    rebuildWeightedTrade();
  }
  function addTradeMustRow() {
    STATE.tradeMust.push({ key: "ms", min: 30 });
    renderTradeFilterRows();
    rebuildWeightedTrade();
  }
  function onTradeInputChange() {
    STATE.tradeSlot = document.getElementById("ph-tr-slot")?.value || "any";
    STATE.tradeMinSum = Number(document.getElementById("ph-tr-minsum")?.value || 90);
    STATE.tradeMaxDiv = Number(document.getElementById("ph-tr-maxdiv")?.value || 0);
    STATE.tradeOpenSuffix = Boolean(document.getElementById("ph-tr-osuf")?.checked);
    STATE.tradeOpenPrefix = Boolean(document.getElementById("ph-tr-opre")?.checked);
    STATE.tradeNoCorrupt = Boolean(document.getElementById("ph-tr-nocorr")?.checked);
    rebuildWeightedTrade();
  }

  async function rebuildWeightedTrade() {
    const outBox = document.getElementById("ph-tr-output");
    if (!outBox) return;
    try {
      const data = await fetch("/api/tools/weighted_trade", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          preset: STATE.tradePreset,
          slot: STATE.tradeSlot,
          min_sum: STATE.tradeMinSum,
          max_div: STATE.tradeMaxDiv,
          open_suffix: STATE.tradeOpenSuffix,
          open_prefix: STATE.tradeOpenPrefix,
          exclude_corrupted: STATE.tradeNoCorrupt,
          weights: STATE.tradeWeights,
          must: STATE.tradeMust,
        }),
      }).then(r => r.json());
      STATE.lastTradeRes = data;
      const sum = data.summary || {};
      outBox.innerHTML = `
        <div style="font-size:12px;color:var(--gold-strong);font-weight:600;margin-bottom:5px">
          ${esc(data.slot_label)} · 加权总和 ≥ ${esc(data.min_sum)}${data.max_div > 0 ? ` · 预算 ≤ ${esc(data.max_div)} D` : ""}
        </div>
        <div style="font-size:11.5px;color:var(--muted);line-height:1.55;margin-bottom:9px">
          <div>权重：${esc((sum.weights || []).join(" + ") || "默认")}</div>
          ${(sum.must || []).length ? `<div style="color:#7EE6DD">必选：${esc(sum.must.join(" 且 "))}</div>` : ""}
          <div style="margin-top:3px;opacity:0.85">${esc(sum.tip || "")}</div>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <a class="btn btn-primary" style="flex:1;justify-content:center;text-decoration:none;font-size:12.5px" href="${esc(data.intl_url)}" target="_blank" rel="noopener">国际服 Trade2 捡漏 ↗</a>
          <a class="btn btn-gold-outline" style="flex:1;justify-content:center;text-decoration:none;font-size:12.5px" href="${esc(data.cn_url)}" target="_blank" rel="noopener">腾讯国服 Trade2 捡漏 ↗</a>
        </div>
        <div style="display:flex;gap:6px;margin-top:7px">
          <button class="btn" style="flex:1;font-size:11.5px;padding:4px 8px" onclick="PoE2PlayerHub.copyTradeUrl('intl')">复制国际服链接</button>
          <button class="btn" style="flex:1;font-size:11.5px;padding:4px 8px" onclick="PoE2PlayerHub.copyTradeUrl('cn')">复制国服链接</button>
        </div>`;
    } catch (e) {
      outBox.innerHTML = `<span style="color:var(--danger);font-size:12px">生成市集链接失败：${esc(e.message)}</span>`;
    }
  }

  function copyTradeUrl(realm) {
    const u = realm === "cn" ? STATE.lastTradeRes?.cn_url : STATE.lastTradeRes?.intl_url;
    copyText(u, realm === "cn" ? "腾讯国服搜装链接" : "国际服搜装链接");
  }

  function setAppraiseRealm(val) {
    STATE.appraiseRealm = val === "cn" ? "cn" : "intl";
    if (STATE.lastBatch && document.getElementById("ph-batch-input")?.value.trim()) {
      runBatchAppraise();
    }
  }

  function fillBatchSample() {
    const ta = document.getElementById("ph-batch-input");
    if (ta) {
      ta.value = SAMPLE_BATCH_ITEMS;
      runBatchAppraise();
    }
  }

  async function runBatchAppraise() {
    const ta = document.getElementById("ph-batch-input");
    const box = document.getElementById("ph-batch-results");
    if (!ta || !box) return;
    const raw = ta.value.trim();
    if (!raw) { notify("请先粘贴至少 1 件装备文本（或点击右上角「载入示例」）"); return; }
    box.innerHTML = '<div class="wk-card" style="text-align:center;color:var(--muted)">正在调用 1.0 真实词缀权重库与双服物价进行批量鉴宝…</div>';
    try {
      const resp = await fetch("/api/tools/batch_appraise", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text: raw, realm: STATE.appraiseRealm }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.detail || data.error || "鉴宝失败");
      STATE.lastBatch = data;
      renderBatchResults(data);
    } catch (e) {
      box.innerHTML = `<div class="wk-card" style="color:var(--danger)">鉴宝失败：${esc(e.message)}</div>`;
    }
  }

  function renderBatchResults(data) {
    const box = document.getElementById("ph-batch-results");
    if (!box) return;
    const items = data.items || [];
    const kpiHtml = `
      <div class="wk-card" style="display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap">
        <div style="display:flex;gap:14px;flex-wrap:wrap;font-size:13px">
          <span>已扫描 <strong class="mono-num" style="color:var(--gold-strong)">${data.total}</strong> 件</span>
          <span style="color:#6EE7B7">建议留用 / 挂市集：<strong>${data.keep_count}</strong> 件</span>
          <span style="color:#9A92A8">建议直接分解：<strong>${data.vendor_count}</strong> 件</span>
        </div>
        <span style="font-size:11.5px;color:var(--dim)">已按鉴宝评分从高到低排序</span>
      </div>`;

    const cardsHtml = items.map((it, idx) => {
      const gc = gradeColors(it.grade);
      const pr = it.price_ref || {};
      const modsHtml = (it.mods || []).map(m => {
        const isPre = String(m.affix || "").includes("前");
        const isSuf = String(m.affix || "").includes("后");
        const afColor = isPre ? "#7DD3FC" : (isSuf ? "#FCD34D" : "#CBD5E1");
        const tierColor = m.tier === 1 ? "#FFD97D" : (m.tier === 2 ? "#6EE7B7" : "#9E95AC");
        return `
          <div style="display:flex;align-items:center;gap:8px;padding:4px 8px;border-radius:6px;background:rgba(255,255,255,0.025);font-size:12px">
            <span style="color:${afColor};font-weight:700;min-width:28px">${isPre ? "前缀" : (isSuf ? "后缀" : "词缀")}</span>
            <span class="mono-num" style="color:${tierColor};font-weight:700;min-width:40px">${esc(m.tier_label)}</span>
            <span style="color:var(--text);flex:1">${esc(m.zh || m.raw)}</span>
            ${m.tag ? `<span class="wk-tag wk-tag-warn" style="font-size:10.5px">${esc(m.tag)}</span>` : ""}
          </div>`;
      }).join("");

      return `
        <div class="wk-card" style="border-color:${gc.bd}">
          <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;flex-wrap:wrap;margin-bottom:8px">
            <div>
              <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap">
                <span class="mono-num" style="padding:2px 9px;border-radius:6px;font-weight:800;font-size:14px;color:${gc.fg};background:${gc.bg};border:1px solid ${gc.bd}">${esc(it.grade)} · ${it.score}分</span>
                <strong style="font-size:15px;color:var(--gold-strong)">${esc(it.name)}</strong>
                <span style="font-size:12px;color:var(--muted)">${esc(it.base_name)} · ${esc(it.category)} · 物等 ${it.ilvl || "—"}</span>
              </div>
              <div style="font-size:12.5px;color:var(--text);margin-top:5px">${esc(it.verdict)}</div>
            </div>
            <div style="text-align:right;font-size:12px">
              <div style="color:#7EE6DD">${esc(pr.intl_text || "")}</div>
              <div style="color:#F5A3AA;margin-top:2px">${esc(pr.cn_text || "")}</div>
            </div>
          </div>

          <div style="display:flex;gap:8px;flex-wrap:wrap;font-size:11.5px;color:var(--muted);margin-bottom:8px">
            <span>前缀 ${it.prefix_count}/3 (空${it.open_prefixes})</span>
            <span>·</span>
            <span>后缀 ${it.suffix_count}/3 (空${it.open_suffixes})</span>
            <span>·</span>
            <span>T1 ×${it.t1_count} / T2 ×${it.t2_count}</span>
          </div>

          <div style="display:flex;flex-direction:column;gap:4px;margin-bottom:10px">${modsHtml || '<div style="font-size:12px;color:var(--dim)">未解析到显性词缀</div>'}</div>

          <div style="display:flex;gap:7px;flex-wrap:wrap">
            <button class="btn btn-primary" style="padding:5px 11px;font-size:12px" onclick="PoE2PlayerHub.openBatchItemPoster(${idx})">生成高清鉴宝海报 (PNG)</button>
            <button class="btn btn-gold-outline" style="padding:5px 11px;font-size:12px" onclick="PoE2PlayerHub.sendBatchItemToForge(${idx})">送进仿真做装台</button>
            <a class="btn" style="padding:5px 10px;font-size:12px;text-decoration:none" href="${esc(it.trade_urls?.intl || "#")}" target="_blank" rel="noopener">国际服查同款 ↗</a>
            <a class="btn" style="padding:5px 10px;font-size:12px;text-decoration:none" href="${esc(it.trade_urls?.cn || "#")}" target="_blank" rel="noopener">国服查同款 ↗</a>
            <button class="btn" style="padding:5px 10px;font-size:12px;margin-left:auto" onclick="PoE2PlayerHub.askAiAboutBatchItem(${idx})">问 AI 估价与继续做装</button>
          </div>
        </div>`;
    }).join("");

    box.innerHTML = kpiHtml + cardsHtml;
  }

  function openBatchItemPoster(idx) {
    const it = STATE.lastBatch?.items?.[idx];
    if (it) openItemPoster(it);
  }

  async function sendBatchItemToForge(idx) {
    const it = STATE.lastBatch?.items?.[idx];
    if (!it || !it.raw_text) return;
    if (typeof switchWorkspace === "function") switchWorkspace("forge");
    if (window.ForgeSim) {
      await window.ForgeSim.ensureInit();
      await window.ForgeSim.importRawText(it.raw_text);
      notify(`已将「${it.name}」送入仿真做装台`);
    }
  }

  function askAiAboutBatchItem(idx) {
    const it = STATE.lastBatch?.items?.[idx];
    if (!it) return;
    if (typeof switchWorkspace === "function") switchWorkspace("chat");
    const inp = document.getElementById("chat-input");
    if (inp) {
      const modsLine = (it.mods || []).map(m => `[${m.affix} ${m.tier_label}] ${m.zh}`).join("；");
      inp.value = `请帮我评估这件装备（${it.name} / ${it.base_name} / ${it.category} / iLvl ${it.ilvl}，词缀：${modsLine}）：当前 1.0 版本更适合直接挂市集卖，还是继续用预兆/深渊骨头加工？预期卖出价带与下一步做装止损线是多少？`;
      inp.focus();
    }
  }

  /* ========================================================================
     MODULE 3: 实用工坊子页「涂油与打金」（957 涂油省钱反查 + 1.0 打金 ROI）
     ======================================================================== */
  async function renderRoiStudio(container) {
    if (!container) return;
    container.innerHTML = `
      <div style="display:flex;flex-direction:column;gap:14px">
        <!-- SECTION A: 1.0 异界打金策略 ROI 计算器 -->
        <div class="wk-card">
          <div class="wk-card-hdr" style="flex-wrap:wrap">
            <div>
              <h3 style="margin:0;font-size:16px;color:var(--gold-strong)">PoE2 1.0 异界打金策略 ROI 计算器（国际服 vs 腾讯国服实时对比）</h3>
              <div style="font-size:12px;color:var(--muted);margin-top:3px">联动 30 分钟国际服与 60 分钟国服官盘实时通货/预兆/远古骨头价格，动态测算每小时净收益 (D/hr) 与单图成本。</div>
            </div>
            <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap">
              <label style="font-size:12px;color:var(--text);display:inline-flex;align-items:center;gap:8px;margin:0">
                我的刷图节奏：
                <input id="ph-roi-mph" type="range" min="6" max="32" step="1" value="${STATE.roiMph}" style="width:120px" oninput="PoE2PlayerHub.onRoiMphChange(this.value)" />
                <strong id="ph-roi-mph-lbl" class="mono-num" style="color:var(--gold-strong);min-width:58px">${STATE.roiMph} 张/时</strong>
              </label>
              <button class="btn btn-primary" style="padding:5px 12px;font-size:12px" onclick="PoE2PlayerHub.openFarmingPoster()">生成打金战报海报 (PNG)</button>
            </div>
          </div>
          <div id="ph-roi-rates" style="font-size:12px;color:var(--muted);margin-bottom:10px">正在同步双服实时通货汇率…</div>
          <div id="ph-roi-grid" style="display:grid;grid-template-columns:repeat(auto-fill,minmax(min(420px,100%),1fr));gap:12px"></div>
        </div>

        <!-- SECTION B: 957 涂油省钱反查器 -->
        <div class="wk-card">
          <div class="wk-card-hdr" style="flex-wrap:wrap">
            <div>
              <h3 style="margin:0;font-size:16px;color:var(--gold-strong)">957 项链涂油省钱反查器（已有情感反推 + 目标属性低价平替）</h3>
              <div style="font-size:12px;color:var(--muted);margin-top:3px">勾选你仓库里现有的液化情感立刻反查能涂哪些大点；或输入属性词条（如「移动速度」「精魂」「暴击」）按实时成本从低到高找最省钱平替！</div>
            </div>
            <div style="display:flex;gap:8px;align-items:center;flex-wrap:wrap">
              <select id="ph-an-realm" style="width:108px;height:31px;font-size:12px" onchange="PoE2PlayerHub.runAnointLookup()">
                <option value="intl" ${STATE.anointRealm === "intl" ? "selected" : ""}>按国际服计价</option>
                <option value="cn" ${STATE.anointRealm === "cn" ? "selected" : ""}>按腾讯国服计价</option>
              </select>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:1.6fr 0.7fr auto auto;gap:8px;align-items:end;margin-bottom:10px">
            <div>
              <label style="font-size:11.5px;color:var(--muted);display:block;margin-bottom:3px">搜索目标属性 / 天赋名（留空配合下方勾选反查）</label>
              <input id="ph-an-q" placeholder="如：移动速度、暴击伤害、精魂、格挡、生命上限、能量护盾…" value="${esc(STATE.anointQuery)}" onkeydown="if(event.key==='Enter')PoE2PlayerHub.runAnointLookup()" />
            </div>
            <div>
              <label style="font-size:11.5px;color:var(--muted);display:block;margin-bottom:3px">最高预算 (崇高 E，0不限)</label>
              <input id="ph-an-maxe" type="number" min="0" step="10" value="${STATE.anointBudgetEx}" class="mono-num" onchange="PoE2PlayerHub.runAnointLookup()" />
            </div>
            <label style="display:inline-flex;align-items:center;gap:5px;height:33px;margin:0;font-size:12px;cursor:pointer;white-space:nowrap">
              <input type="checkbox" id="ph-an-only" style="width:auto" onchange="PoE2PlayerHub.runAnointLookup()" /> 仅涂油专属(17)
            </label>
            <button class="btn btn-primary" style="height:33px" onclick="PoE2PlayerHub.runAnointLookup()">查询最省配方</button>
          </div>

          <div style="display:flex;gap:5px;flex-wrap:wrap;align-items:center;margin-bottom:10px;font-size:11.5px;color:var(--muted)">
            <span>热门平替快查：</span>
            ${["移动速度", "暴击伤害", "攻击速度", "施法速度", "能量护盾", "混沌抗性", "格挡", "召唤"].map(kw =>
              `<button class="btn" style="padding:2px 8px;font-size:11px" onclick="PoE2PlayerHub.quickAnointKw('${kw}')">${kw}</button>`
            ).join("")}
          </div>

          <div style="padding:10px 12px;border-radius:8px;background:rgba(9,8,12,0.75);border:1px solid var(--border);margin-bottom:12px">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;flex-wrap:wrap;gap:6px">
              <span style="font-size:12px;font-weight:600;color:#7EE6DD">我仓库现有的液化情感（多选反推可直接涂油的大点 · 含实时单价）</span>
              <button class="btn" style="padding:2px 8px;font-size:11px" onclick="PoE2PlayerHub.clearOwnedEmotions()">清空已选情感</button>
            </div>
            <div id="ph-an-emo-pills" style="display:flex;flex-wrap:wrap;gap:6px"></div>
          </div>

          <div id="ph-an-meta" style="font-size:12px;color:var(--muted);margin-bottom:8px"></div>
          <div style="overflow-x:auto">
            <table class="results-table">
              <thead>
                <tr>
                  <th style="width:155px">核心天赋</th>
                  <th style="width:185px">3 瓶液化情感配方</th>
                  <th style="width:145px">双服实时总成本</th>
                  <th>天赋词条效果</th>
                </tr>
              </thead>
              <tbody id="ph-an-tbody"></tbody>
            </table>
          </div>
        </div>
      </div>`;

    await Promise.all([loadFarmingRoi(), runAnointLookup()]);
  }

  let _roiTimer = null;
  function onRoiMphChange(val) {
    STATE.roiMph = Number(val || 16);
    const lbl = document.getElementById("ph-roi-mph-lbl");
    if (lbl) lbl.textContent = `${STATE.roiMph} 张/时`;
    clearTimeout(_roiTimer);
    _roiTimer = setTimeout(loadFarmingRoi, 180);
  }

  async function loadFarmingRoi() {
    const grid = document.getElementById("ph-roi-grid");
    const rateEl = document.getElementById("ph-roi-rates");
    if (!grid) return;
    try {
      const data = await fetch(`/api/tools/farming_roi?maps_per_hour=${encodeURIComponent(STATE.roiMph)}`).then(r => r.json());
      STATE.lastRoiRes = data;
      const r = data.rates || {};
      if (rateEl) {
        rateEl.innerHTML = `实时基准汇率：<strong style="color:#7EE6DD">国际服 1D ≈ ${r.intl_de}E</strong> (${esc(r.intl_league_cn)})  ·  <strong style="color:#F5A3AA">腾讯国服 1D = ${r.cn_de}E</strong> (${esc(r.cn_league)})  ·  注：Boss 攻坚固定按 6 次/小时核算，其余策略随上方刷图节奏实时重算。`;
      }
      const list = data.strategies || [];
      const maxD = Math.max(1, ...list.map(x => Math.max(x.intl_d_per_hr || 0, x.cn_d_per_hr || 0)));
      grid.innerHTML = list.map((s, idx) => {
        const wI = Math.min(100, Math.round(((s.intl_d_per_hr || 0) / maxD) * 100));
        const wC = Math.min(100, Math.round(((s.cn_d_per_hr || 0) / maxD) * 100));
        return `
          <div style="padding:13px 14px;border-radius:10px;background:rgba(12,10,16,0.92);border:1px solid ${idx === 0 ? "var(--gold-border)" : "var(--border)"};display:flex;flex-direction:column;gap:8px">
            <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px">
              <div>
                <span class="wk-tag ${idx < 3 ? "wk-tag-warn" : "wk-tag-safe"}" style="margin-bottom:4px">#${idx + 1} · ${esc(s.tier)}</span>
                <div style="font-size:14px;font-weight:700;color:var(--gold-strong)">${esc(s.name)}</div>
              </div>
              <span class="mono-num" style="font-size:11.5px;color:var(--muted);white-space:nowrap">成本 ${s.cost_per_map_d}D/图</span>
            </div>

            <div style="display:flex;flex-direction:column;gap:5px;padding:8px 10px;border-radius:7px;background:rgba(255,255,255,0.025)">
              <div style="display:flex;align-items:center;gap:8px;font-size:12px">
                <span style="width:46px;color:#7EE6DD">国际服</span>
                <div style="flex:1;height:8px;border-radius:99px;background:rgba(255,255,255,0.07);overflow:hidden">
                  <div style="height:100%;width:${wI}%;background:linear-gradient(90deg,#38BDF8,#5CC7BF)"></div>
                </div>
                <strong class="mono-num" style="color:#7EE6DD;min-width:74px;text-align:right">${s.intl_d_per_hr} D/时</strong>
              </div>
              <div style="display:flex;align-items:center;gap:8px;font-size:12px">
                <span style="width:46px;color:#F2CE84">国服</span>
                <div style="flex:1;height:8px;border-radius:99px;background:rgba(255,255,255,0.07);overflow:hidden">
                  <div style="height:100%;width:${wC}%;background:linear-gradient(90deg,#D8A85A,#F2CE84)"></div>
                </div>
                <strong class="mono-num" style="color:#F2CE84;min-width:74px;text-align:right">${s.cn_d_per_hr} D/时</strong>
              </div>
            </div>

            <div style="font-size:12px;color:var(--text);line-height:1.55">
              <div><strong style="color:var(--muted)">石板与神庙：</strong>${esc(s.tablets)}（推荐 ${esc(s.master)}）</div>
              <div><strong style="color:var(--muted)">核心爆率产出：</strong>${(s.key_drops || []).map(esc).join(" · ")}</div>
              <div style="color:var(--muted);font-size:11.5px;margin-top:2px">风险提示：${esc(s.risk)}</div>
            </div>

            <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:auto;padding-top:4px">
              <button class="btn" style="padding:4px 9px;font-size:11.5px" data-rg="${esc(s.regex_cn)}" onclick="PoE2PlayerHub.copyRaw(this.dataset.rg, '国服避坑/淘金正则')">复制国服正则</button>
              <button class="btn" style="padding:4px 9px;font-size:11.5px" data-rg="${esc(s.regex_en)}" onclick="PoE2PlayerHub.copyRaw(this.dataset.rg, '国际服英文正则')">复制国际服正则</button>
            </div>
          </div>`;
      }).join("");
    } catch (e) {
      grid.innerHTML = `<div style="color:var(--danger);font-size:12.5px">打金 ROI 加载失败：${esc(e.message)}</div>`;
    }
  }

  function quickAnointKw(kw) {
    const inp = document.getElementById("ph-an-q");
    if (inp) inp.value = kw;
    STATE.anointQuery = kw;
    runAnointLookup();
  }

  function toggleOwnedEmotion(shortNm) {
    const idx = STATE.anointOwned.indexOf(shortNm);
    if (idx >= 0) STATE.anointOwned.splice(idx, 1);
    else STATE.anointOwned.push(shortNm);
    runAnointLookup();
  }

  function clearOwnedEmotions() {
    STATE.anointOwned = [];
    runAnointLookup();
  }

  async function runAnointLookup() {
    const q = (document.getElementById("ph-an-q")?.value || "").trim();
    const realm = document.getElementById("ph-an-realm")?.value || STATE.anointRealm;
    const maxE = Number(document.getElementById("ph-an-maxe")?.value || 0);
    const onlyEx = Boolean(document.getElementById("ph-an-only")?.checked);
    STATE.anointQuery = q;
    STATE.anointRealm = realm;
    STATE.anointBudgetEx = maxE;
    STATE.anointOnlyExclusive = onlyEx;

    const tbody = document.getElementById("ph-an-tbody");
    const metaEl = document.getElementById("ph-an-meta");
    if (!tbody) return;

    try {
      const data = await fetch("/api/tools/anoint_lookup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          query: q,
          owned_emotions: STATE.anointOwned,
          max_budget_ex: maxE,
          realm,
          only_anoint_only: onlyEx,
          limit: 50,
        }),
      }).then(r => r.json());
      STATE.lastAnointRes = data;

      const pillsEl = document.getElementById("ph-an-emo-pills");
      if (pillsEl) {
        pillsEl.innerHTML = (data.emotions_catalog || []).map(e => {
          const active = STATE.anointOwned.includes(e.short);
          const priceE = realm === "cn" ? e.cn_ex : e.intl_ex;
          return `
            <button type="button" class="btn ${active ? "btn-primary" : ""}" style="padding:3px 9px;font-size:11.5px" onclick="PoE2PlayerHub.toggleOwnedEmotion('${esc(e.short)}')">
              ${esc(e.short)} <span class="mono-num" style="opacity:0.78;margin-left:3px">${priceE}E</span>
            </button>`;
        }).join("");
      }

      if (metaEl) {
        const modeTxt = STATE.anointOwned.length
          ? `已按仓库现有情感 [${STATE.anointOwned.join("、")}] 反推`
          : (q ? `按「${q}」成本从低到高排序` : "全部 957 涂油配方（按当前区服成本由低到高）");
        metaEl.textContent = `${modeTxt} · 命中 ${data.total_matched || 0} 个核心天赋（展示前 ${(data.items || []).length} 条）`;
      }

      const items = data.items || [];
      tbody.innerHTML = items.length ? items.map(it => `
        <tr>
          <td>
            <div style="font-weight:700;color:var(--gold-strong)">${esc(it.name)}</div>
            <div style="font-size:11px;color:var(--dim)">${esc(it.english_name || "")}${it.anoint_only ? ' · <span style="color:#7EE6DD">涂油专属</span>' : ""}</div>
          </td>
          <td>
            <div style="display:flex;gap:4px;flex-wrap:wrap">
              ${(it.emotions || []).map(em => `<span class="wk-tag wk-tag-warn" style="font-size:11px">${esc(em)}</span>`).join("")}
            </div>
          </td>
          <td class="mono-num" style="font-size:12px">
            <div style="color:#7EE6DD">国际 ${it.cost_intl_ex}E (${it.cost_div}D)</div>
            <div style="color:#F2CE84;font-size:11px">国服 ${it.cost_cn_ex}E</div>
          </td>
          <td style="font-size:12px;line-height:1.55;color:var(--text)">${(it.stats || []).map(esc).join("<br/>")}</td>
        </tr>`).join("") : `<tr><td colspan="4" style="text-align:center;color:var(--muted);padding:18px">当前筛选条件下暂无可涂油配方，试试多勾 1–2 种液化情感或放宽预算。</td></tr>`;
    } catch (e) {
      tbody.innerHTML = `<tr><td colspan="4" style="color:var(--danger)">查询失败：${esc(e.message)}</td></tr>`;
    }
  }

  /* ========================================================================
     MODULE 4: 暴毙一键体检诊室（自动读 PoB2 / 手动输入 -> 3 步改车单）
     ======================================================================== */
  function ensureDeathModal() {
    let m = document.getElementById("ph-death-modal");
    if (m) return m;
    m = document.createElement("div");
    m.id = "ph-death-modal";
    m.className = "modal-bg";
    m.onclick = (e) => { if (e.target === m) m.classList.remove("open"); };
    m.innerHTML = `
      <div class="modal" style="max-width:860px;width:95vw;max-height:90dvh;display:flex;flex-direction:column">
        <div class="modal-hdr">
          <h3 style="color:var(--gold-strong)">暴毙一键体检诊室 · PoE2 1.0 生存硬扫描与 3 步改车单</h3>
          <button class="btn btn-icon" onclick="document.getElementById('ph-death-modal').classList.remove('open')" title="关闭">
            <svg class="ic" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div style="padding:14px 18px;overflow-y:auto;display:flex;flex-direction:column;gap:12px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <span id="ph-dc-source-hint" style="font-size:12px;color:var(--muted)">填入当前角色面板（如已导入 PoB2 会自动带入实算防御数据），0 Token 秒出暴毙根因与官方市集补救搜漏链接。</span>
            <div style="display:flex;gap:6px">
              <select id="ph-dc-tier" style="width:118px;height:30px;font-size:12px">
                <option value="t1">初进异界 T1–T10</option>
                <option value="t15" selected>终局速刷 T15</option>
                <option value="pinnacle">巅峰首领攻坚</option>
              </select>
              <select id="ph-dc-realm" style="width:102px;height:30px;font-size:12px">
                <option value="intl">国际服搜漏</option>
                <option value="cn">腾讯国服</option>
              </select>
            </div>
          </div>

          <div style="display:grid;grid-template-columns:repeat(5,1fr);gap:8px">
            <div><label style="font-size:11px;color:var(--muted)">生命 (Life)</label><input id="ph-dc-life" type="number" class="mono-num" value="1800" /></div>
            <div><label style="font-size:11px;color:var(--muted)">能量护盾 (ES)</label><input id="ph-dc-es" type="number" class="mono-num" value="1200" /></div>
            <div><label style="font-size:11px;color:var(--muted)">护甲 (Armour)</label><input id="ph-dc-ar" type="number" class="mono-num" value="0" /></div>
            <div><label style="font-size:11px;color:var(--muted)">闪避 (Evasion)</label><input id="ph-dc-ev" type="number" class="mono-num" value="8000" /></div>
            <div><label style="font-size:11px;color:var(--muted)">1.0 偏转率 (%)</label><input id="ph-dc-def" type="number" class="mono-num" value="25" /></div>

            <div><label style="font-size:11px;color:var(--muted)">火抗 (%)</label><input id="ph-dc-fr" type="number" class="mono-num" value="75" /></div>
            <div><label style="font-size:11px;color:var(--muted)">冰抗 (%)</label><input id="ph-dc-cr" type="number" class="mono-num" value="70" /></div>
            <div><label style="font-size:11px;color:var(--muted)">电抗 (%)</label><input id="ph-dc-lr" type="number" class="mono-num" value="62" /></div>
            <div><label style="font-size:11px;color:var(--muted)">混沌抗 (%)</label><input id="ph-dc-chr" type="number" class="mono-num" value="0" /></div>
            <div><label style="font-size:11px;color:var(--muted)">总精魂 (Spirit)</label><input id="ph-dc-sp" type="number" class="mono-num" value="100" /></div>
          </div>

          <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap">
            <label style="display:inline-flex;align-items:center;gap:6px;font-size:12px;margin:0;cursor:pointer">
              <input type="checkbox" id="ph-dc-esrec" style="width:auto" /> 我已开启 ES 急救恢复（康复 Convalescence / 幽灵舞步 Ghost Dance）
            </label>
            <button class="btn btn-primary" onclick="PoE2PlayerHub.runDeathCheckup()">立即生成生存体检与 3 步改车单</button>
          </div>

          <div id="ph-dc-result"></div>
        </div>
      </div>`;
    document.body.appendChild(m);
    return m;
  }

  function openDeathCheckupModal() {
    const m = ensureDeathModal();
    const df = window.POB2_LIVE_CALC?.defense || window.POB2_PROFILE?.calculated?.defense;
    const hintEl = document.getElementById("ph-dc-source-hint");
    if (df) {
      document.getElementById("ph-dc-life").value = String(Math.round(df.life || 0));
      document.getElementById("ph-dc-es").value = String(Math.round(df.energy_shield || 0));
      document.getElementById("ph-dc-ar").value = String(Math.round(df.armour || 0));
      document.getElementById("ph-dc-ev").value = String(Math.round(df.evasion || 0));
      document.getElementById("ph-dc-def").value = String(Math.round(df.deflection_chance_pct || 0));
      document.getElementById("ph-dc-fr").value = String(Math.round(df.fire_res ?? 75));
      document.getElementById("ph-dc-cr").value = String(Math.round(df.cold_res ?? 75));
      document.getElementById("ph-dc-lr").value = String(Math.round(df.light_res ?? 75));
      document.getElementById("ph-dc-chr").value = String(Math.round(df.chaos_res ?? 0));
      document.getElementById("ph-dc-sp").value = String(Math.round(df.spirit ?? 100));
      if (hintEl) hintEl.innerHTML = '<strong style="color:#6EE7B7">✓ 已自动带入你当前天赋构筑台实算面板！</strong> 确认后可随时微调数值。';
    }
    m.classList.add("open");
    runDeathCheckup();
  }

  async function runDeathCheckup() {
    const box = document.getElementById("ph-dc-result");
    if (!box) return;
    const payload = {
      life: Number(document.getElementById("ph-dc-life")?.value || 0),
      es: Number(document.getElementById("ph-dc-es")?.value || 0),
      armour: Number(document.getElementById("ph-dc-ar")?.value || 0),
      evasion: Number(document.getElementById("ph-dc-ev")?.value || 0),
      deflection_pct: Number(document.getElementById("ph-dc-def")?.value || 0),
      fire_res: Number(document.getElementById("ph-dc-fr")?.value || 0),
      cold_res: Number(document.getElementById("ph-dc-cr")?.value || 0),
      light_res: Number(document.getElementById("ph-dc-lr")?.value || 0),
      chaos_res: Number(document.getElementById("ph-dc-chr")?.value || 0),
      spirit: Number(document.getElementById("ph-dc-sp")?.value || 100),
      has_es_recovery: Boolean(document.getElementById("ph-dc-esrec")?.checked),
      target_tier: document.getElementById("ph-dc-tier")?.value || "t15",
      realm: document.getElementById("ph-dc-realm")?.value || "intl",
    };
    box.innerHTML = '<div style="padding:16px;text-align:center;color:var(--muted)">正在执行 PoE2 1.0 生存硬扫描…</div>';
    try {
      const data = await fetch("/api/tools/death_checkup", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }).then(r => r.json());
      STATE.lastDeathRes = data;
      const sc = data.health_score || 0;
      const scColor = sc >= 85 ? "#6EE7B7" : (sc >= 65 ? "#F2CE84" : "#F5A3AA");
      const issues = data.issues || [];
      box.innerHTML = `
        <div style="padding:12px 14px;border-radius:10px;background:rgba(10,9,14,0.9);border:1px solid var(--gold-border);display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;margin-bottom:10px">
          <div>
            <div style="font-size:12px;color:var(--muted)">1.0 生存健康总分</div>
            <div class="mono-num" style="font-size:26px;font-weight:800;color:${scColor}">${sc} <span style="font-size:14px;font-weight:600">/ 100 · ${esc(data.health_rank)}</span></div>
          </div>
          <button class="btn btn-gold-outline" onclick="PoE2PlayerHub.sendDeathCheckupToAI()">把体检报告送给 AI 出深度改车单 →</button>
        </div>
        ${issues.length ? issues.map((iss, idx) => {
          const bd = iss.severity === "critical" ? "rgba(214,69,80,0.52)" : (iss.severity === "high" ? "rgba(216,168,90,0.46)" : "var(--border)");
          const badge = iss.severity === "critical" ? '<span class="wk-tag wk-tag-danger">致命暴毙点</span>' : (iss.severity === "high" ? '<span class="wk-tag wk-tag-warn">高危短板</span>' : '<span class="wk-tag wk-tag-cyan">优化项</span>');
          return `
            <div style="padding:11px 13px;border-radius:8px;background:rgba(255,255,255,0.025);border:1px solid ${bd};margin-bottom:8px">
              <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:5px">
                <div style="display:flex;align-items:center;gap:7px">
                  ${badge}
                  <strong style="font-size:13.5px;color:var(--text)">第 ${idx + 1} 步：${esc(iss.title)}</strong>
                </div>
                <span class="wk-tag wk-tag-safe">${esc(iss.cost_tier)}</span>
              </div>
              <div style="font-size:12px;color:var(--muted);line-height:1.55;margin-bottom:4px">原因：${esc(iss.why)}</div>
              <div style="font-size:12.5px;color:#F3EEE4;line-height:1.55"><strong>改车动作：</strong>${esc(iss.fix)}</div>
              ${iss.trade_url ? `<div style="margin-top:7px"><a class="btn btn-primary" style="padding:4px 11px;font-size:11.5px;text-decoration:none" href="${esc(iss.trade_url)}" target="_blank" rel="noopener">一键打开官方市集 Weighted Sum 捡漏补装 ↗</a></div>` : ""}
            </div>`;
        }).join("") : '<div style="padding:16px;border-radius:8px;background:rgba(101,202,138,0.1);border:1px solid rgba(101,202,138,0.4);color:#6EE7B7;font-size:13px">你的面板已通过 1.0 全部核心防暴毙红线！如仍在高频阵亡，建议检查地图避坑词缀（减最大抗/无法回复/怪物暴击）或点击上方送给 AI 做机制深查。</div>'}`;
    } catch (e) {
      box.innerHTML = `<div style="color:var(--danger);font-size:12.5px">体检失败：${esc(e.message)}</div>`;
    }
  }

  function sendDeathCheckupToAI() {
    const prompt = STATE.lastDeathRes?.ai_prompt;
    if (!prompt) return;
    document.getElementById("ph-death-modal")?.classList.remove("open");
    if (typeof switchWorkspace === "function") switchWorkspace("chat");
    const inp = document.getElementById("chat-input");
    if (inp) {
      inp.value = prompt;
      inp.focus();
    }
  }

  /* ========================================================================
     MODULE 5: 构筑广场「30 秒选流派向导」 + 「玩家投稿构筑弹窗」
     ======================================================================== */
  function renderPlazaWizard(container) {
    if (!container) return;
    const goalOpts = [
      ["allround", "全能丝滑开荒"],
      ["speed", "极速清图搬砖"],
      ["boss", "巅峰首领攻坚"],
      ["tank", "硬核铁壁防暴毙"],
    ];
    const styleOpts = [
      ["any", "手感不限"],
      ["ranged", "远程弓/战弩/战矛"],
      ["caster", "法术清场"],
      ["melee", "近战打击感"],
      ["minion", "召唤/图腾安逸"],
      ["chill", "一键自走省手"],
    ];
    const budOpts = [
      ["starter", "0–5D 开荒低造价"],
      ["mid", "5–30D 中端成型"],
      ["endgame", "30D+ 后期上限"],
    ];

    container.innerHTML = `
      <details open style="margin-bottom:16px;border-radius:11px;background:linear-gradient(180deg,rgba(25,21,31,0.96),rgba(15,13,20,0.98));border:1px solid var(--gold-border);padding:13px 16px">
        <summary style="cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:10px;list-style:none">
          <div style="display:flex;align-items:center;gap:9px;flex-wrap:wrap">
            <span class="wk-tag wk-tag-warn">0-Token 选 BD 神器</span>
            <strong style="font-size:15px;color:var(--gold-strong)">1.0 新手 / 回归 30 秒选流派向导</strong>
            <span style="font-size:12px;color:var(--muted)">3 个选项从 60+ 实战流派库直接匹配最适合你的 Top 3</span>
          </div>
          <span style="font-size:11.5px;color:var(--dim)">展开 / 收起</span>
        </summary>
        <div style="margin-top:12px;display:flex;flex-direction:column;gap:9px">
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <span style="font-size:12px;color:var(--muted);min-width:64px">1. 目标：</span>
            ${goalOpts.map(([k, l]) => `<button type="button" class="btn ${STATE.wizardGoal === k ? "btn-primary" : ""}" style="padding:4px 10px;font-size:12px" onclick="PoE2PlayerHub.setWizard('goal','${k}')">${l}</button>`).join("")}
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <span style="font-size:12px;color:var(--muted);min-width:64px">2. 手感：</span>
            ${styleOpts.map(([k, l]) => `<button type="button" class="btn ${STATE.wizardStyle === k ? "btn-primary" : ""}" style="padding:4px 10px;font-size:12px" onclick="PoE2PlayerHub.setWizard('style','${k}')">${l}</button>`).join("")}
          </div>
          <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap">
            <span style="font-size:12px;color:var(--muted);min-width:64px">3. 预算：</span>
            ${budOpts.map(([k, l]) => `<button type="button" class="btn ${STATE.wizardBudget === k ? "btn-primary" : ""}" style="padding:4px 10px;font-size:12px" onclick="PoE2PlayerHub.setWizard('budget','${k}')">${l}</button>`).join("")}
          </div>
          <div id="ph-wizard-out" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:10px;margin-top:4px"></div>
        </div>
      </details>`;
    runBuildWizard();
  }

  function setWizard(field, val) {
    if (field === "goal") STATE.wizardGoal = val;
    else if (field === "style") STATE.wizardStyle = val;
    else if (field === "budget") STATE.wizardBudget = val;
    const host = document.getElementById("plaza-wizard-host");
    if (host) renderPlazaWizard(host);
  }

  async function runBuildWizard() {
    const out = document.getElementById("ph-wizard-out");
    if (!out) return;
    try {
      const data = await fetch("/api/tools/build_wizard", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          goal: STATE.wizardGoal,
          playstyle: STATE.wizardStyle,
          budget: STATE.wizardBudget,
        }),
      }).then(r => r.json());
      STATE.lastWizardRes = data;
      const recs = data.recommendations || [];
      out.innerHTML = recs.map((r, i) => `
        <div style="padding:11px 13px;border-radius:9px;background:rgba(10,9,14,0.85);border:1px solid ${i === 0 ? "var(--gold-border)" : "var(--border)"};display:flex;flex-direction:column;gap:6px">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:6px">
            <span class="wk-tag ${i === 0 ? "wk-tag-warn" : "wk-tag-cyan"}">匹配度 ${r.match_pct}% · ${esc(r.tier)}</span>
            <span style="font-size:11.5px;color:#6EE7B7">${esc(r.budget_tier)}</span>
          </div>
          <div style="font-size:14px;font-weight:700;color:var(--gold-strong)">${esc(r.title)}</div>
          <div style="font-size:11.5px;color:var(--muted)">升华：${esc(r.ascendancy)} · 防御：${esc(r.defense_archetype || "均衡")}</div>
          <div style="font-size:12px;color:var(--text);line-height:1.5">${(r.reasons || []).map(x => `• ${esc(x)}`).join("<br/>")}</div>
          <div style="display:flex;gap:6px;margin-top:auto;padding-top:4px">
            <button class="btn btn-gold-outline" style="flex:1;padding:4px 8px;font-size:11.5px" onclick="PoE2PlayerHub.jumpWizardBuild('${esc(r.ascendancy)}')">去流派库看详卡</button>
            <button class="btn btn-primary" style="flex:1;padding:4px 8px;font-size:11.5px" onclick="PoE2PlayerHub.askAiWizardBuild('${esc(r.title)}','${esc(r.ascendancy)}')">问 AI 开荒路线</button>
          </div>
        </div>`).join("");
    } catch {}
  }

  function jumpWizardBuild(asc) {
    if (typeof switchWorkspace === "function") switchWorkspace("chat");
    if (typeof switchLeftView === "function") switchLeftView("builds");
    setTimeout(() => {
      const inp = document.getElementById("bd-q-inp");
      if (inp) {
        inp.value = asc || "";
        if (typeof applyMetaBuildFilters === "function") applyMetaBuildFilters();
      }
    }, 160);
  }

  function askAiWizardBuild(title, asc) {
    if (typeof switchWorkspace === "function") switchWorkspace("chat");
    const inp = document.getElementById("chat-input");
    if (inp) {
      inp.value = `我想在 PoE2 1.0 玩「${title}」（升华：${asc}），请给我一份从 1–6 章开荒过渡到异界 T15 的低预算核心装备、技能连法、精魂分配与关键避坑指南。`;
      inp.focus();
    }
  }

  // 玩家投稿我的构筑弹窗
  function ensurePublishModal() {
    let m = document.getElementById("ph-publish-modal");
    if (m) return m;
    m = document.createElement("div");
    m.id = "ph-publish-modal";
    m.className = "modal-bg";
    m.onclick = (e) => { if (e.target === m) m.classList.remove("open"); };
    m.innerHTML = `
      <div class="modal" style="max-width:720px;width:94vw;max-height:90dvh;display:flex;flex-direction:column">
        <div class="modal-hdr">
          <h3 style="color:var(--gold-strong)">投稿我的 PoE2 1.0 实战构筑到社区广场</h3>
          <button class="btn btn-icon" onclick="document.getElementById('ph-publish-modal').classList.remove('open')" title="关闭">
            <svg class="ic" viewBox="0 0 24 24"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>
          </button>
        </div>
        <div style="padding:14px 18px;overflow-y:auto;display:flex;flex-direction:column;gap:10px">
          <div style="font-size:12px;color:var(--muted)">贴入你的构筑思路与可选 PoB2 分享码：如附带 PoB2 码，系统会自动调用 1.0 计算引擎附带实测血/盾/四抗与 DPS 摘要，公开展示给全站玩家点赞收藏！</div>
          <div>
            <label style="font-size:12px;color:var(--muted)">构筑标题 *</label>
            <input id="ph-pub-title" placeholder="例如：1.0 锐眼双弦电箭 5D 平民速刷 T15 + 巅峰攻坚实测" />
          </div>
          <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">
            <div><label style="font-size:12px;color:var(--muted)">升华职业</label><input id="ph-pub-asc" placeholder="如：锐眼 / 血法师 / 巫妖" /></div>
            <div><label style="font-size:12px;color:var(--muted)">主力技能</label><input id="ph-pub-skill" placeholder="如：闪电箭矢 / 电球" /></div>
            <div>
              <label style="font-size:12px;color:var(--muted)">参考造价档位</label>
              <select id="ph-pub-budget">
                <option value="开荒起步 (0–5D)">开荒起步 (0–5D)</option>
                <option value="平价成型 (5–20D)" selected>平价成型 (5–20D)</option>
                <option value="中高端终局 (20–80D)">中高端终局 (20–80D)</option>
                <option value="顶配毕业 (80D+)">顶配毕业 (80D+)</option>
              </select>
            </div>
          </div>
          <div>
            <label style="font-size:12px;color:var(--muted)">一句话亮点摘要</label>
            <input id="ph-pub-summary" placeholder="例如：造价不到 10D，跑速 160%，三抗 75% 混抗 50%，T15 驱灵 3 分钟一张图" />
          </div>
          <div>
            <label style="font-size:12px;color:var(--muted)">PoB2 导出码或 pobb.in 链接（选填，自动解析实测攻防面板）</label>
            <textarea id="ph-pub-pob" rows="2" style="font-family:var(--font-mono);font-size:12px" placeholder="可选：粘贴 PoB2 导出码或分享链接"></textarea>
          </div>
          <div>
            <label style="font-size:12px;color:var(--muted)">构筑详解（装备优先级、技能连法、精魂分配与避坑要点，支持 Markdown） *</label>
            <textarea id="ph-pub-notes" rows="6" style="font-size:12.5px" placeholder="### 核心思路\n1. ...\n### 装备与做装优先级\n- 武器：...\n### 避坑提醒\n- ..."></textarea>
          </div>
          <div id="ph-pub-err" style="font-size:12px;color:var(--danger);min-height:16px"></div>
          <div style="display:flex;justify-content:flex-end;gap:8px">
            <button class="btn" onclick="document.getElementById('ph-publish-modal').classList.remove('open')">取消</button>
            <button class="btn btn-primary" id="ph-pub-submit" onclick="PoE2PlayerHub.submitCommunityBuild()">立即公开发布到广场</button>
          </div>
        </div>
      </div>`;
    document.body.appendChild(m);
    return m;
  }

  function openPublishBuildModal() {
    if (typeof CURRENT_USER === "undefined" || !CURRENT_USER) {
      if (typeof openAuthModal === "function") openAuthModal("login");
      notify("请先登录后再投稿发布你的构筑方案");
      return;
    }
    const m = ensurePublishModal();
    document.getElementById("ph-pub-err").textContent = "";
    m.classList.add("open");
  }

  async function submitCommunityBuild() {
    const errEl = document.getElementById("ph-pub-err");
    const btn = document.getElementById("ph-pub-submit");
    const title = (document.getElementById("ph-pub-title")?.value || "").trim();
    const notes = (document.getElementById("ph-pub-notes")?.value || "").trim();
    if (title.length < 2) { errEl.textContent = "请填写至少 2 个字的构筑标题"; return; }
    if (notes.length < 10) { errEl.textContent = "请填写至少 10 个字的构筑详解"; return; }
    errEl.textContent = "";
    btn.disabled = true;
    btn.textContent = "正在解析并发布…";
    try {
      const resp = await fetch("/api/shares/publish_build", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          title,
          ascendancy_name: (document.getElementById("ph-pub-asc")?.value || "").trim(),
          main_skill: (document.getElementById("ph-pub-skill")?.value || "").trim(),
          budget_tier: document.getElementById("ph-pub-budget")?.value || "平价成型 (5–20D)",
          summary: (document.getElementById("ph-pub-summary")?.value || "").trim(),
          pob_code: (document.getElementById("ph-pub-pob")?.value || "").trim(),
          notes_md: notes,
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.detail || "发布失败");
      document.getElementById("ph-publish-modal").classList.remove("open");
      notify("投稿成功！你的构筑已发布到社区广场");
      if (typeof loadPlaza === "function") loadPlaza();
    } catch (e) {
      errEl.textContent = "发布失败：" + (e.message || e);
    } finally {
      btn.disabled = false;
      btn.textContent = "立即公开发布到广场";
    }
  }

  window.PoE2PlayerHub = {
    openItemPoster,
    openFarmingPoster,
    exportRawTextPoster,
    downloadPoster,
    copyPosterImage,
    renderAppraiseStudio,
    renderRoiStudio,
    fillBatchSample,
    setAppraiseRealm,
    runBatchAppraise,
    openBatchItemPoster,
    sendBatchItemToForge,
    askAiAboutBatchItem,
    selectTradePreset,
    autofillTradeFromPob,
    addTradeWeightRow,
    updateTradeWeight,
    removeTradeWeight,
    addTradeMustRow,
    updateTradeMust,
    removeTradeMust,
    onTradeInputChange,
    copyTradeUrl,
    onRoiMphChange,
    quickAnointKw,
    toggleOwnedEmotion,
    clearOwnedEmotions,
    runAnointLookup,
    openDeathCheckupModal,
    runDeathCheckup,
    sendDeathCheckupToAI,
    renderPlazaWizard,
    setWizard,
    jumpWizardBuild,
    askAiWizardBuild,
    openPublishBuildModal,
    submitCommunityBuild,
    copyRaw: copyText,
  };
})();
