/* ==========================================================================
   流放实验室桌面助手 v2.10.5.0 · 自由功能模块开关中心 + 航海 33 符文速查 + 灵魂之井快评
   (window.PoE2FeatureModules)
   - 100% 兼容 v2.10.3 底座 EXE 热更新：配置双写 price_patch_options.feature_modules 与 config.feature_modules
   - 所有模块独立开关，关闭即零后台干扰、零热键冲突、零界面占屏
   ========================================================================== */
(function () {
  "use strict";

  const DEFAULT_MODULES = {
    mod_affix_valuation: true,
    mod_ritual_expedition_scan: true,
    mod_well_of_souls: true,
    mod_campaign_hud: true,
    mod_trade_companion: true,
  };

  const MODULE_CARDS = [
    {
      key: "mod_affix_valuation",
      icon: "⚖",
      name: "词缀价值拆解 & 本地极速估价",
      hotkey: "Ctrl+D",
      tag: "零限流 · 0.1s",
      desc: "悬停黄装、珠宝、引路石、碑牌（及聊天栏装备链接）按 Ctrl+D，查官盘前 0.1 秒先出本地估价区间、可信度评级与单条词缀涨跌归因（▲核心加价 / ▼拉低废词 / 空词做装潜力），扫垃圾仓不再触发 429 限流。",
      actions: [
        { label: "去查价页体验", fn: "openPriceTab" },
      ],
    },
    {
      key: "mod_ritual_expedition_scan",
      icon: "🔥",
      name: "祭祀祭坛 & 先祖秘藏整屏扫价",
      hotkey: "Alt+G",
      tag: "联动国服自定价",
      desc: "在祭祀贡品商店（Ritual）或先祖秘藏商人/日志界面按 Alt+G，一键整页扫描全部预兆、通货与暗金，自动套用你的国服自定义物价并按价值排序，红标高亮「必买/必延后」高价货。",
      actions: [
        { label: "📷 立即扫祭祀贡品", fn: "launchScanRitual", primary: true },
        { label: "⚓ 立即扫探险奖励", fn: "launchScanExpedition" },
      ],
    },
    {
      key: "mod_well_of_souls",
      icon: "🔮",
      name: "灵魂之井（渎灵三选一）选词参谋",
      hotkey: "Alt+G / 离线粘贴",
      tag: "市价 + BD 双推荐",
      desc: "灵魂之井揭晓 3 个渎灵词缀时，既可按 Alt+G 切换「灵魂之井」截屏识别，也可直接点下方离线快评器粘贴 3 条词缀，瞬间对比评出「💰 最值钱推荐」与「⚔ 最配当前 BD」。",
      hasWellTester: true,
      actions: [
        { label: "📷 截屏识三选一", fn: "launchScanWell", primary: true },
        { label: "📝 打开离线三选一快评", fn: "toggleWellTester" },
      ],
    },
    {
      key: "mod_campaign_hud",
      icon: "🧭",
      name: "剧情开荒自动跟图透明 HUD",
      hotkey: "Alt+M",
      tag: "读日志自动翻页",
      desc: "只读本机 Client.txt 进图日志：在 Act 1–Act 5 与间章跑剧情时，透明穿透 HUD 自动切到「开荒跟图模式」，显示当前图跑图口诀与永久天赋/抗性/精魂打卡；进异界自动切回刷图收益 HUD。",
      actions: [
        { label: "🗺 呼出穿透 HUD", fn: "toggleHudNow", primary: true },
        { label: "查看 1.0 开荒清单", fn: "openCampaignTab" },
      ],
    },
    {
      key: "mod_trade_companion",
      icon: "🤝",
      name: "合规密语交易管家 & 交易账本",
      hotkey: "Client.txt + Alt+S",
      tag: "一点击一动作合规",
      desc: "被动解析本机中英文买卖密语，在浮窗弹出单步合规操作条（每点一次只执行一条原生指令：邀请 / 交易 / 稍等 / 感谢 / +记账），自动统计买卖净收益并与刷图总盈亏合算；Alt+S 盯盘同步开启「过期挂单自动折叠 + 防误触私聊冷却」。",
      hasTradeSummary: true,
      actions: [
        { label: "打开刷图与交易账本", fn: "openMapsTab" },
        { label: "打开中文市集 (Alt+S)", fn: "openMarketNow" },
      ],
    },
  ];

  // 全 33 枚航海符文权威速查表（与 icon_patcher.py 100% 同步）
  const EXPEDITION_RUNES_33 = [
    ["death", true, "合怪", "#FF5666", "击杀怪物汇聚成更强怪物（高危核心）"],
    ["power", true, "强化", "#FF6E4A", "强化遗物上所有其他符文效果"],
    ["bond", true, "词缀", "#F87CD4", "稀有怪群 + 多词缀 + 死亡转移词缀"],
    ["time", true, "升稀", "#FDE047", "怪物死亡以更高稀有度重生"],
    ["soul", true, "聚魂", "#FF668A", "聚魂（怪物吞噬周围灵魂大幅强化）"],
    ["life", true, "共血", "#D88CFF", "怪物群共享生命池"],
    ["oath", true, "召友", "#FCC84C", "怪物召唤友方增援单位"],
    ["ward", true, "结界", "#6EBAFF", "怪物拥有符文保护结界"],
    ["sky", true, "风柱", "#FCB83E", "遗物周期引导元素龙卷风"],
    ["earth", true, "尖塔", "#FAB242", "遗物周期引导大地尖塔"],
    ["opulent", false, "掉宝", "#FFE248", "增加怪物掉落稀有度（核心收益）"],
    ["wisdom", false, "经验", "#5EF098", "增加怪物击杀经验值"],
    ["rebirth", false, "重生", "#5EF098", "怪物死亡几率原地重生（双倍怪）"],
    ["protective", false, "护盾", "#74C2FF", "怪物间歇获得维里西姆防护罩"],
    ["stone", false, "护甲", "#98CEFF", "怪物获得高护甲 + 晕眩门槛 + 大地牢狱"],
    ["arcane", false, "能盾", "#72F0FC", "额外能量护盾 + 破盾触发晕眩新星"],
    ["adaptive", false, "适应", "#9ED6FF", "怪物获得受击伤害适应减伤"],
    ["bloodletting", false, "腐血", "#FF606A", "怪物吸血 + 禁偷取 + 击中腐化之血"],
    ["cyclonic", false, "破防", "#FECC48", "击中几率施加曝晒 + 破坏护甲 + 凋零"],
    ["toxic", false, "剧毒", "#80F89C", "全伤贡献中毒 + 死亡中毒易爆体"],
    ["enrage", false, "激怒", "#FF8848", "怪物周期性进入激怒增伤状态"],
    ["fire", false, "火伤", "#FF944C", "怪物获得额外火焰伤害"],
    ["cold", false, "冰伤", "#66D0FF", "怪物获得额外冰霜伤害"],
    ["lightning", false, "电伤", "#FFE856", "怪物获得额外闪电伤害"],
    ["tempest", false, "风暴", "#68D8FF", "免感电冰缓 + 全伤贡献感电冰缓"],
    ["electrocuting", false, "触电", "#FFDA4C", "额外电伤 + 施加触电 + 感电地面"],
    ["gasp", false, "燃地", "#FF8648", "额外火伤 + 全伤点燃 + 燃烧地面"],
    ["prismatic", false, "三相", "#DEA6FF", "全伤三异常 + 增加全元素抗性"],
    ["celestial", false, "死爆", "#FF5C68", "死亡几率触发火/冰/电尸爆（高危）"],
    ["momentum", false, "加速", "#FECE52", "高移速 + 无法减速至基础值以下"],
    ["vision", false, "反诅", "#FF7AA0", "反射诅咒 + 几率反射感电与冰缓"],
    ["tidal", false, "浪潮", "#62CEFF", "遗物周期引导浪潮攻击"],
    ["moon", false, "月光", "#BCE6FF", "遗物周期引导映月光束"],
  ];

  let MOUNTED = false;
  let WELL_OPEN = false;

  function esc(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function apiCall(method, ...args) {
    if (window.pywebview && window.pywebview.api && typeof window.pywebview.api[method] === "function") {
      return window.pywebview.api[method](...args);
    }
    return Promise.resolve(null);
  }

  function toast(msg) {
    if (window.PoE2OverlayUI && typeof window.PoE2OverlayUI.toast === "function") {
      window.PoE2OverlayUI.toast(msg);
      return;
    }
    const el = document.getElementById("toast");
    if (el) {
      el.textContent = String(msg || "");
      el.classList.add("show");
      setTimeout(() => el.classList.remove("show"), 2600);
    }
  }

  function getConfigObj() {
    if (window.PoE2OverlayUI && typeof window.PoE2OverlayUI.getState === "function") {
      return window.PoE2OverlayUI.getState().config || {};
    }
    return window.__BOOT?.config || {};
  }

  function getModulesState() {
    const cfg = getConfigObj();
    const raw = Object.assign(
      {},
      (cfg.price_patch_options && cfg.price_patch_options.feature_modules) || {},
      cfg.feature_modules || {}
    );
    const out = {};
    Object.keys(DEFAULT_MODULES).forEach((k) => {
      out[k] = raw[k] === undefined ? DEFAULT_MODULES[k] : Boolean(raw[k]);
    });
    return out;
  }

  async function saveModulesState(nextMods, toastMsg) {
    const clean = {};
    Object.keys(DEFAULT_MODULES).forEach((k) => {
      clean[k] = Boolean(nextMods[k]);
    });
    const cfg = getConfigObj();
    cfg.feature_modules = Object.assign({}, clean);
    if (!cfg.price_patch_options || typeof cfg.price_patch_options !== "object") {
      cfg.price_patch_options = {};
    }
    cfg.price_patch_options.feature_modules = Object.assign({}, clean);

    try {
      await Promise.all([
        apiCall("save_price_patch_options", { feature_modules: clean }),
        apiCall("update_config", { feature_modules: clean }),
      ]);
    } catch {}
    render();
    if (toastMsg) toast(toastMsg);
  }

  function scoreWellChoicesOffline(lines, pobClass, pobSkill) {
    const bdText = `${pobClass || ""} ${pobSkill || ""}`.toLowerCase();
    const isLightning = /电|闪|lightning|spark|arc|storm/.test(bdText);
    const isFire = /火|燃|fire|ignite|infernal/.test(bdText);
    const isCold = /冰|寒|cold|frost|freeze/.test(bdText);
    const isBowProj = /弓|箭|投射|锐眼|deadeye|bow|proj/.test(bdText);
    const isSpell = /法|咒|编织|巫|spell|cast|wand|staff/.test(bdText);
    const isMelee = /近战|战士|泰坦|重击|锤|斧|melee|slam|titan/.test(bdText);
    const isMinion = /召唤|仆从|骷髅|巫妖|minion|spirit/.test(bdText);
    const isEs = /护盾|能盾|武僧|es|energy shield/.test(bdText);

    const MARKET_RULES = [
      [/(\+\d+|所有).*(技能等级|level of all .*skills)/i, 88, "全技能等级为全服最保值 T0 核心溢价词缀"],
      [/(精魂|spirit)/i, 82, "精魂属于 PoE2 稀缺刚需乘区，市集溢价极高"],
      [/(移动速度|movement speed)/i, 84, "高移速为鞋子最硬通货词缀"],
      [/(暴击伤害|暴击率|critical)/i, 76, "双爆为后期高造价输出通吃属性"],
      [/(额外.*伤害|gain .* as extra|附加.*伤害)/i, 74, "额外伤/高点伤提供直伤乘区，通用出货快"],
      [/(攻击速度|施法速度|attack speed|cast speed)/i, 70, "攻速/施法速手感与 DPS 双提升"],
      [/(穿透|penetrates|暴露|exposure|抗性上限)/i, 72, "抗性穿透/上限类稀缺词缀价值稳健"],
      [/(混沌抗性|全部元素抗性|元素抗性|chaos resistance|all elemental)/i, 66, "混沌抗与全元素抗在终局防装极易出手"],
      [/(最大生命|能量护盾|maximum life|energy shield)/i, 64, "高血/高盾为防装稳定基础价值词"],
      [/(物品稀有度|item rarity)/i, 68, "打金稀有度在刷图市场需求极旺"],
      [/(照亮范围|light radius|荆棘|thorns|生命回复|life regeneration|晕眩恢复)/i, 16, "市集流通度偏低的边缘/废词"],
    ];

    const results = lines.map((rawText, idx) => {
      const txt = String(rawText || "").trim();
      let mScore = 44;
      let mReason = "常规可用词缀，具备一定基础实用度";
      for (const [re, sc, why] of MARKET_RULES) {
        if (re.test(txt)) {
          if (sc > mScore || sc < 25) {
            mScore = sc;
            mReason = why;
            if (sc < 25) break;
          }
        }
      }
      // Bonus for high numbers
      const nums = (txt.match(/\d+/g) || []).map(Number).filter((n) => n > 0 && n < 500);
      const maxN = nums.length ? Math.max(...nums) : 0;
      if (mScore >= 60 && maxN >= 30) mScore = Math.min(98, mScore + 8);

      let bScore = Math.round(mScore * 0.72);
      let bReason = "与当前 BD 通用度中等";
      if (isLightning && /(闪电|感电|lightning|shock)/i.test(txt)) { bScore += 28; bReason = "精准放大当前闪电系主攻乘区"; }
      else if (isFire && /(火焰|点燃|fire|ignite)/i.test(txt)) { bScore += 28; bReason = "精准契合当前火焰/点燃体系"; }
      else if (isCold && /(冰霜|冰冻|cold|freeze)/i.test(txt)) { bScore += 28; bReason = "精准契合当前冰霜输出体系"; }
      else if (isBowProj && /(投射|弓|攻速|暴击|proj|bow|attack)/i.test(txt)) { bScore += 26; bReason = "直击弓箭/投射物核心输出词缀"; }
      else if (isSpell && /(法术|施法|魔力|spell|cast|mana)/i.test(txt)) { bScore += 26; bReason = "高度契合法系施法与法术等级成长"; }
      else if (isMelee && /(物理|近战|护甲|晕眩|physical|melee|armour)/i.test(txt)) { bScore += 26; bReason = "契合近战物理爆发与站桩抗压"; }
      else if (isMinion && /(召唤|精魂|仆从|minion|spirit)/i.test(txt)) { bScore += 30; bReason = "召唤系最核心精魂/仆从成长项"; }
      else if (isEs && /(能量护盾|护盾|energy shield)/i.test(txt)) { bScore += 24; bReason = "直接抬高护盾流派有效生命上限"; }
      else if (/(最大生命|抗性|移速|稀有度|全技能|精魂|spirit|life|resistance)/i.test(txt)) {
        bScore += 14;
        bReason = "全流派通用强力生存/收益词";
      }
      bScore = Math.max(5, Math.min(99, bScore));
      return {
        index: idx,
        text: txt,
        market_score: Math.max(5, Math.min(99, mScore)),
        build_score: bScore,
        market_reason: mReason,
        build_reason: bReason,
      };
    });

    let bestMarketIdx = 0;
    let bestBuildIdx = 0;
    results.forEach((r, i) => {
      if (r.market_score > results[bestMarketIdx].market_score) bestMarketIdx = i;
      if (r.build_score > results[bestBuildIdx].build_score) bestBuildIdx = i;
    });
    return { results, bestMarketIdx, bestBuildIdx };
  }

  function renderWellTesterHtml() {
    if (!WELL_OPEN) return "";
    const cfg = getConfigObj();
    const bdLbl = `${cfg.pob_class || "锐眼"} · ${cfg.pob_skill || "闪电箭"}`;
    return `
      <div class="fm-well-box" id="fm-well-box">
        <div class="row-between" style="margin-bottom:6px">
          <strong style="font-size:12.5px;color:var(--gold-bright)">🔮 灵魂之井（渎灵三选一）离线快评 · 零额度消耗</strong>
          <span class="pill pill-cyan" style="font-size:10.5px">当前 BD：${esc(bdLbl)}</span>
        </div>
        <div class="fm-well-inputs">
          <input type="text" id="fm-well-opt-0" placeholder="选项 1：例如 +3 所有投射物技能等级" value="+3 所有投射物技能等级" />
          <input type="text" id="fm-well-opt-1" placeholder="选项 2：例如 额外获得 28% 闪电伤害" value="额外获得 28% 闪电伤害" />
          <input type="text" id="fm-well-opt-2" placeholder="选项 3：例如 照亮范围提高 15%，生命回复 8" value="照亮范围提高 15%，生命回复 8" />
        </div>
        <div class="row" style="gap:8px;margin-top:8px">
          <button type="button" class="btn btn-primary btn-sm" onclick="PoE2FeatureModules.runWellTester()">立即对比三选一</button>
          <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2FeatureModules.clearWellTester()">清空重填</button>
        </div>
        <div id="fm-well-result" style="margin-top:8px"></div>
      </div>`;
  }

  function renderTradeSummaryHtml() {
    const st = (window.PoE2OverlayUI && typeof window.PoE2OverlayUI.getState === "function")
      ? window.PoE2OverlayUI.getState()
      : {};
    const ts = st.maps?.ledger?.trade_summary
      || st.ledger?.trade_summary
      || window.__BOOT?.maps?.ledger?.trade_summary
      || {};
    const sellCnt = Number(ts.sell_count || 0);
    const buyCnt = Number(ts.buy_count || 0);
    const netTrade = Number(ts.net_trade_div || 0);
    const combined = Number(ts.combined_net_div || 0);
    return `
      <div class="fm-trade-strip mono">
        <span>卖单 <strong style="color:#4ADE80">${sellCnt}</strong> 笔</span>
        <span>买单 <strong style="color:#7EE6DD">${buyCnt}</strong> 笔</span>
        <span>交易净盈亏 <strong style="color:${netTrade >= 0 ? "#4ADE80" : "#FB7185"}">${netTrade >= 0 ? "+" : ""}${netTrade.toFixed(2)} D</strong></span>
        <span>刷图+交易合算 <strong style="color:#F3CE84">${combined >= 0 ? "+" : ""}${combined.toFixed(2)} D</strong></span>
      </div>`;
  }

  function render() {
    const root = document.getElementById("panel-modules-body");
    if (!root) return;
    const mods = getModulesState();
    const enabledCnt = Object.values(mods).filter(Boolean).length;
    const totalCnt = MODULE_CARDS.length;

    root.innerHTML = `
      <div class="card fm-hero-card">
        <div class="row-between" style="flex-wrap:wrap;gap:10px">
          <div>
            <div class="row" style="gap:8px;flex-wrap:wrap">
              <strong style="font-size:15px;color:var(--gold-bright)">自由功能模块中心 · 想开啥开啥</strong>
              <span class="pill pill-emerald mono">已启用 ${enabledCnt} / ${totalCnt}</span>
              <span class="pill pill-cyan">100% 开源合规 · 零内存读取</span>
            </div>
            <p class="dim" style="font-size:12px;margin:5px 0 0;line-height:1.55">
              流放实验室坚持模块化社区路线：每个能力都可独立开关，关闭后立即停用对应界面与后台扫描、零性能开销，并自动同步至你的账号云端配置。
            </p>
          </div>
          <div class="row" style="gap:6px;flex-shrink:0">
            <button type="button" class="btn btn-primary btn-sm" onclick="PoE2FeatureModules.enableAll(true)">全部开启</button>
            <button type="button" class="btn btn-ghost btn-sm" onclick="PoE2FeatureModules.applyMinimal()">精简模式</button>
          </div>
        </div>
      </div>

      <div class="fm-grid">
        ${MODULE_CARDS.map((c) => {
          const on = Boolean(mods[c.key]);
          return `
            <article class="card fm-card ${on ? "is-on" : "is-off"}" data-mod-key="${esc(c.key)}">
              <div class="fm-card-hdr">
                <div class="row" style="gap:8px;min-width:0;flex-wrap:wrap">
                  <span class="fm-ico" aria-hidden="true">${c.icon}</span>
                  <strong class="fm-name">${esc(c.name)}</strong>
                  <kbd class="fm-kbd">${esc(c.hotkey)}</kbd>
                  <span class="pill ${on ? "pill-emerald" : ""}" style="font-size:10.5px">${on ? "已启用" : "已关闭 · 零占用"}</span>
                </div>
                <input type="checkbox" role="switch" class="pp-switch" ${on ? "checked" : ""}
                  aria-label="开关 ${esc(c.name)}"
                  onchange="PoE2FeatureModules.toggleModule('${esc(c.key)}', this.checked)" />
              </div>
              <p class="fm-desc">${esc(c.desc)}</p>
              ${c.hasTradeSummary && on ? renderTradeSummaryHtml() : ""}
              ${c.hasWellTester && on ? renderWellTesterHtml() : ""}
              <div class="fm-card-foot">
                <span class="pill pill-gold" style="font-size:10.5px">${esc(c.tag)}</span>
                <div class="row" style="gap:6px;flex-wrap:wrap">
                  ${(c.actions || []).map((a) => `
                    <button type="button" class="btn ${a.primary ? "btn-primary" : "btn-ghost"} btn-sm"
                      ${on ? "" : "disabled"}
                      onclick="PoE2FeatureModules.${a.fn}()">${esc(a.label)}</button>`).join("")}
                </div>
              </div>
            </article>`;
        }).join("")}
      </div>
    `;
  }

  function ensureRuneRefModal() {
    let bg = document.getElementById("modal-exp-runes-33");
    if (bg) return bg;
    bg = document.createElement("div");
    bg.className = "ov-modal-backdrop";
    bg.id = "modal-exp-runes-33";
    bg.hidden = true;
    bg.onclick = (e) => { if (e.target === bg) bg.hidden = true; };

    const rareRows = EXPEDITION_RUNES_33.filter((r) => r[1]);
    const normRows = EXPEDITION_RUNES_33.filter((r) => !r[1]);
    const renderChip = ([key, isRare, zh2, col, desc]) => `
      <div class="er33-item ${isRare ? "is-rare" : ""}">
        <div class="row" style="gap:6px">
          <span class="er33-tag" style="color:${col};border-color:${col}66">${esc(zh2)}</span>
          <span class="mono dim" style="font-size:11px">${isRare ? "★稀有 · " : ""}${esc(key)}</span>
        </div>
        <div class="er33-desc">${esc(desc)}</div>
      </div>`;

    bg.innerHTML = `
      <div class="ov-modal" style="max-width:760px" role="dialog" aria-modal="true" aria-labelledby="er33-title">
        <div class="ov-modal-hdr">
          <strong id="er33-title">⚓ 1.0 航海炸坟全 33 枚符文图标对照表（Banana 重绘 + 2 字分色直显）</strong>
          <button type="button" class="win-btn" onclick="document.getElementById('modal-exp-runes-33').hidden=true" aria-label="关闭">✕</button>
        </div>
        <div class="ov-modal-body stack" style="gap:10px;max-height:74vh;overflow-y:auto">
          <img src="expedition_runes_preview.png" alt="航海 33 符文 Banana 实机效果条" style="width:100%;border-radius:8px;border:1px solid rgba(216,168,90,0.35)" />
          <div class="dim" style="font-size:12px">同时覆盖游戏内石碑下方符文条（标清 + 4K）与符文之语配方书图标（共 132 张 BC7 纹理），国际服与腾讯国服通用。</div>
          <div style="font-size:12px;font-weight:700;color:#F472B6">一、10 枚稀有大符文（紫框高危 / 核心机制）</div>
          <div class="er33-grid">${rareRows.map(renderChip).join("")}</div>
          <div style="font-size:12px;font-weight:700;color:var(--gold-bright);margin-top:4px">二、23 枚普通符文（收益 / 防御 / 元素 / 危险分色）</div>
          <div class="er33-grid">${normRows.map(renderChip).join("")}</div>
        </div>
      </div>`;
    document.body.appendChild(bg);
    return bg;
  }

  async function launchScanScene(sceneMode, label) {
    const cfg = getConfigObj();
    cfg.scan_scene_mode = sceneMode;
    if (!cfg.price_patch_options || typeof cfg.price_patch_options !== "object") {
      cfg.price_patch_options = {};
    }
    cfg.price_patch_options.scan_scene_mode = sceneMode;
    try {
      await Promise.all([
        apiCall("save_price_patch_options", { scan_scene_mode: sceneMode }),
        apiCall("update_config", { scan_scene_mode: sceneMode }),
      ]);
      await apiCall("trigger_ground_scan");
      toast(`已启动「${label}」扫描浮窗（按 Alt+G 可随时重扫）`);
    } catch {
      toast(`已切换扫屏模式为「${label}」，在游戏内按 Alt+G 即可扫描`);
    }
  }

  window.PoE2FeatureModules = {
    getModulesState,
    mount() {
      MOUNTED = true;
      render();
    },
    onTabActivated() {
      MOUNTED = true;
      render();
    },
    async toggleModule(key, checked) {
      const cur = getModulesState();
      cur[key] = Boolean(checked);
      const card = MODULE_CARDS.find((x) => x.key === key);
      await saveModulesState(cur, `${checked ? "已启用" : "已关闭"}「${card ? card.name : key}」`);
    },
    async enableAll(flag) {
      const next = {};
      Object.keys(DEFAULT_MODULES).forEach((k) => { next[k] = Boolean(flag); });
      await saveModulesState(next, flag ? "已启用全部 5 项自由功能模块" : "已关闭全部扩展功能模块");
    },
    async applyMinimal() {
      await saveModulesState({
        mod_affix_valuation: true,
        mod_ritual_expedition_scan: false,
        mod_well_of_souls: false,
        mod_campaign_hud: false,
        mod_trade_companion: false,
      }, "已切换至精简模式（仅保留 Ctrl+D 词缀拆解，其余关闭零占用）");
    },
    openPriceTab() { window.PoE2OverlayUI && window.PoE2OverlayUI.switchTab("price"); },
    openCampaignTab() { window.PoE2OverlayUI && window.PoE2OverlayUI.switchTab("campaign"); },
    openMapsTab() { window.PoE2OverlayUI && window.PoE2OverlayUI.switchTab("maps"); },
    openMarketNow() { window.PoE2OverlayUI && window.PoE2OverlayUI.openMarketOverlay(); },
    async toggleHudNow() {
      await apiCall("set_hud_visible", true);
      toast("已呼出透明穿透 HUD（进剧情图自动切开荒模式，按 Alt+L 锁定穿透）");
    },
    launchScanRitual() { launchScanScene("ritual", "祭祀祭坛整页扫价"); },
    launchScanExpedition() { launchScanScene("expedition", "先祖秘藏奖励扫价"); },
    launchScanWell() { launchScanScene("well_of_souls", "灵魂之井三选一"); },
    toggleWellTester() {
      WELL_OPEN = !WELL_OPEN;
      render();
      if (WELL_OPEN) this.runWellTester();
    },
    clearWellTester() {
      [0, 1, 2].forEach((i) => {
        const el = document.getElementById(`fm-well-opt-${i}`);
        if (el) el.value = "";
      });
      const out = document.getElementById("fm-well-result");
      if (out) out.innerHTML = "";
    },
    runWellTester() {
      const lines = [0, 1, 2].map((i) => String(document.getElementById(`fm-well-opt-${i}`)?.value || "").trim()).filter(Boolean);
      const out = document.getElementById("fm-well-result");
      if (!out) return;
      if (lines.length < 2) {
        out.innerHTML = `<div class="dim" style="font-size:12px">请至少填写 2 条灵魂之井候选词缀再对比。</div>`;
        return;
      }
      const cfg = getConfigObj();
      const { results, bestMarketIdx, bestBuildIdx } = scoreWellChoicesOffline(lines, cfg.pob_class, cfg.pob_skill);
      out.innerHTML = `<div class="fm-well-res-grid">${results.map((r) => {
        const isM = r.index === bestMarketIdx;
        const isB = r.index === bestBuildIdx;
        return `
          <div class="fm-well-choice ${isM || isB ? "is-best" : ""}">
            <div class="row-between" style="gap:6px">
              <strong style="font-size:12px;color:var(--text-main)">选项 ${r.index + 1}</strong>
              <div class="row" style="gap:4px">
                ${isM ? `<span class="pill pill-gold" style="font-size:10px">💰 最值钱</span>` : ""}
                ${isB ? `<span class="pill pill-emerald" style="font-size:10px">⚔ 最配BD</span>` : ""}
              </div>
            </div>
            <div style="font-size:12px;color:#F6E5BE;margin:4px 0">${esc(r.text)}</div>
            <div class="mono dim" style="font-size:11px">市价分 ${r.market_score} · BD分 ${r.build_score}</div>
            <div class="dim" style="font-size:11px;margin-top:2px">${esc(isB ? r.build_reason : r.market_reason)}</div>
          </div>`;
      }).join("")}</div>`;
    },
    openExpedition33RuneModal() {
      const m = ensureRuneRefModal();
      m.hidden = false;
    },
  };
})();
