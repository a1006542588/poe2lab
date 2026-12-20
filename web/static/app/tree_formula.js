/* ==========================================================================
   PoE2 Foundry — Passive Tree Floating Damage & Multiplier Formula Sandbox
   悬浮自定义伤害乘区公式计算器（天赋实时联动 · 拖拽乘区 · AI 推断 · 云端社区库）
   ========================================================================== */
(function initPoE2TreeFormula() {
  "use strict";

  const LS_STATE_KEY = "p2f_tree_formula_state_v1";

  const MODE_META = {
    inc_pool: { label: "加算池 (1+Σ%)", short: "加算池", cls: "tf-ex-inc" },
    more_each: { label: "独立总增 ∏(1+%)", short: "总增", cls: "tf-ex-more" },
    factor_mul: { label: "直接倍率 ×", short: "倍率", cls: "tf-ex-fac" },
    crit_bucket: { label: "暴击期望", short: "暴击", cls: "tf-ex-crit" },
  };

  const CRIT_ROLE_LABELS = {
    base_crit: "基暴%",
    inc_crit: "暴率+%",
    crit_bonus: "暴伤+%",
    flat_crit_mult: "暴倍%",
  };

  const BUILTIN_PRESETS = [
    {
      preset_id: "fire_ignite",
      title: "火焰风暴 · 点燃乘区公式",
      skill_name: "火焰风暴",
      damage_type: "火焰/点燃",
      base_value: 100,
      author_name: "流放实验室 1.0 预设",
      is_preset: true,
      notes: "PoE2 1.0 点燃由击中火焰伤害推导（无双重加成）；击中增伤池与点燃幅度池分属独立乘区，1.0 法杖/长杖法术前缀为独立总增(More)。",
      buckets: [
        {
          id: "b_fire_inc",
          name: "加算增伤池 (火/元/法)",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_fi_1", kind: "tree", label: "火焰伤害", stat_key: "增加#%火焰伤害", value: 0, unit: "%", enabled: true },
            { id: "t_fi_2", kind: "tree", label: "元素伤害", stat_key: "增加#%元素伤害", value: 0, unit: "%", enabled: true },
            { id: "t_fi_3", kind: "tree", label: "法术伤害", stat_key: "增加#%法术伤害", value: 0, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_fire_more",
          name: "1.0 法杖总增 & 辅助总增",
          mode: "more_each",
          enabled: true,
          terms: [
            { id: "t_fm_1", kind: "manual", label: "法杖/长杖法术总增", stat_key: "", value: 40, unit: "%", enabled: true },
            { id: "t_fm_2", kind: "manual", label: "元素集中/辅助总增", stat_key: "", value: 30, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_ign_mag",
          name: "点燃幅度乘区 (独立加算池)",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_ig_1", kind: "tree", label: "点燃幅度", stat_key: "增加#%点燃幅度", value: 0, unit: "%", enabled: true },
            { id: "t_ig_2", kind: "tree", label: "异常状态幅度", stat_key: "增加#%你所施加之异常状态的幅度", value: 0, unit: "%", enabled: true },
            { id: "t_ig_3", kind: "manual", label: "燃烧辅助幅度", stat_key: "", value: 30, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_ign_eff",
          name: "点燃效率 & 曝露减抗",
          mode: "factor_mul",
          enabled: true,
          terms: [
            { id: "t_ie_1", kind: "manual", label: "点燃效率倍率", stat_key: "", value: 1.5, unit: "×", enabled: true },
            { id: "t_ie_2", kind: "manual", label: "元素曝露/减抗倍率", stat_key: "", value: 1.3, unit: "×", enabled: false },
          ],
        },
      ],
    },
    {
      preset_id: "ele_hit_crit",
      title: "电球 / 彗星 · 元素直击暴击公式",
      skill_name: "电球",
      damage_type: "元素直击/暴击",
      base_value: 100,
      author_name: "流放实验室 1.0 预设",
      is_preset: true,
      notes: "PoE2 基础暴击伤害加成为 +100%（200% 暴伤），天赋「增加#%暴击伤害加成」按比例缩放该加成；暴击期望 = 1 + 暴率 × (暴伤倍率 - 1)。",
      buckets: [
        {
          id: "b_ec_inc",
          name: "元素/法术加算增伤池",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_ec_1", kind: "tree", label: "闪电伤害", stat_key: "增加#%闪电伤害", value: 0, unit: "%", enabled: true },
            { id: "t_ec_2", kind: "tree", label: "元素伤害", stat_key: "增加#%元素伤害", value: 0, unit: "%", enabled: true },
            { id: "t_ec_3", kind: "tree", label: "法术伤害", stat_key: "增加#%法术伤害", value: 0, unit: "%", enabled: true },
            { id: "t_ec_4", kind: "tree", label: "投射物伤害", stat_key: "增加#%投射物伤害", value: 0, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_ec_more",
          name: "1.0 法杖总增 & 额外点伤",
          mode: "more_each",
          enabled: true,
          terms: [
            { id: "t_ecm_1", kind: "manual", label: "1.0 法杖法术总增", stat_key: "", value: 45, unit: "%", enabled: true },
            { id: "t_ecm_2", kind: "manual", label: "大法师/额外闪电伤", stat_key: "", value: 35, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_ec_crit",
          name: "暴击期望乘区",
          mode: "crit_bucket",
          enabled: true,
          terms: [
            { id: "t_ecc_1", kind: "manual", label: "基础暴击率", stat_key: "", value: 9, unit: "%", role: "base_crit", enabled: true },
            { id: "t_ecc_2", kind: "tree", label: "暴击率提高", stat_key: "增加#%暴击率", value: 0, unit: "%", role: "inc_crit", enabled: true },
            { id: "t_ecc_3", kind: "tree", label: "暴击伤害加成", stat_key: "增加#%暴击伤害加成", value: 0, unit: "%", role: "crit_bonus", enabled: true },
            { id: "t_ecc_4", kind: "tree", label: "法术暴伤加成", stat_key: "增加#%法术暴击伤害加成", value: 0, unit: "%", role: "crit_bonus", enabled: true },
          ],
        },
        {
          id: "b_ec_spd",
          name: "施法/技能速度乘区",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_ecs_1", kind: "tree", label: "施法速度", stat_key: "增加#%施法速度", value: 0, unit: "%", enabled: true },
            { id: "t_ecs_2", kind: "tree", label: "技能速度", stat_key: "增加#%技能速度", value: 0, unit: "%", enabled: true },
          ],
        },
      ],
    },
    {
      preset_id: "phys_melee_rage",
      title: "裂地重击 / 剑挥砍 · 物理近战怒火公式",
      skill_name: "裂地重击",
      damage_type: "物理近战",
      base_value: 100,
      author_name: "流放实验室 1.0 预设",
      is_preset: true,
      notes: "PoE2 每层盛怒(怒火)提供 1% 独立总增攻击伤害(More)；1.0 完全粉碎护甲提供 15 秒 +25% 物理击中易伤，互为独立乘区。",
      buckets: [
        {
          id: "b_pm_inc",
          name: "物理/近战/攻击加算池",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_pm_1", kind: "tree", label: "物理伤害", stat_key: "增加#%物理伤害", value: 0, unit: "%", enabled: true },
            { id: "t_pm_2", kind: "tree", label: "近战伤害", stat_key: "增加#%近战伤害", value: 0, unit: "%", enabled: true },
            { id: "t_pm_3", kind: "tree", label: "攻击伤害", stat_key: "增加#%攻击伤害", value: 0, unit: "%", enabled: true },
            { id: "t_pm_4", kind: "tree", label: "攻击范围伤害", stat_key: "增加#%攻击范围伤害", value: 0, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_pm_more",
          name: "盛怒(怒火) & 辅助总增",
          mode: "more_each",
          enabled: true,
          terms: [
            { id: "t_pmm_1", kind: "manual", label: "盛怒/怒火 (30层)", stat_key: "", value: 30, unit: "%", enabled: true },
            { id: "t_pmm_2", kind: "manual", label: "残暴/重击辅助总增", stat_key: "", value: 35, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_pm_fac",
          name: "1.0 破甲易伤 & 余震期望",
          mode: "factor_mul",
          enabled: true,
          terms: [
            { id: "t_pmf_1", kind: "manual", label: "完全破甲 (+25%易伤)", stat_key: "", value: 1.25, unit: "×", enabled: true },
            { id: "t_pmf_2", kind: "manual", label: "余震/战吼强化倍率", stat_key: "", value: 1.3, unit: "×", enabled: false },
          ],
        },
        {
          id: "b_pm_spd",
          name: "攻击速度乘区",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_pms_1", kind: "tree", label: "攻击速度", stat_key: "增加#%攻击速度", value: 0, unit: "%", enabled: true },
          ],
        },
      ],
    },
    {
      preset_id: "proj_lightning",
      title: "闪电箭矢 / 引雷针 · 投射物闪电公式",
      skill_name: "闪电箭",
      damage_type: "投射物/闪电",
      base_value: 100,
      author_name: "流放实验室 1.0 预设",
      is_preset: true,
      notes: "PoE2 物理转闪电后仅吃最终闪电/元素与通用攻击/投射物增伤，不重复吃转化前的物理增伤（无 Double Dipping）。",
      buckets: [
        {
          id: "b_pl_inc",
          name: "闪电/投射物/弓加算池",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_pl_1", kind: "tree", label: "闪电伤害", stat_key: "增加#%闪电伤害", value: 0, unit: "%", enabled: true },
            { id: "t_pl_2", kind: "tree", label: "投射物伤害", stat_key: "增加#%投射物伤害", value: 0, unit: "%", enabled: true },
            { id: "t_pl_3", kind: "tree", label: "攻击伤害", stat_key: "增加#%攻击伤害", value: 0, unit: "%", enabled: true },
            { id: "t_pl_4", kind: "tree", label: "攻击元素伤害", stat_key: "增加#%攻击元素伤害", value: 0, unit: "%", enabled: true },
            { id: "t_pl_5", kind: "tree", label: "持弓伤害", stat_key: "持弓类武器时增加#%伤害", value: 0, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_pl_more",
          name: "感电易伤 & 辅助总增",
          mode: "more_each",
          enabled: true,
          terms: [
            { id: "t_plm_1", kind: "manual", label: "感电易伤 (基础20%)", stat_key: "", value: 20, unit: "%", enabled: true },
            { id: "t_plm_2", kind: "manual", label: "辅助宝石总增", stat_key: "", value: 35, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_pl_crit",
          name: "暴击期望乘区",
          mode: "crit_bucket",
          enabled: true,
          terms: [
            { id: "t_plc_1", kind: "manual", label: "弓基础暴击率", stat_key: "", value: 8, unit: "%", role: "base_crit", enabled: true },
            { id: "t_plc_2", kind: "tree", label: "暴击率提高", stat_key: "增加#%暴击率", value: 0, unit: "%", role: "inc_crit", enabled: true },
            { id: "t_plc_3", kind: "tree", label: "暴击伤害加成", stat_key: "增加#%暴击伤害加成", value: 0, unit: "%", role: "crit_bonus", enabled: true },
            { id: "t_plc_4", kind: "tree", label: "攻击暴伤加成", stat_key: "增加#%攻击伤害的暴击伤害加成", value: 0, unit: "%", role: "crit_bonus", enabled: true },
          ],
        },
        {
          id: "b_pl_spd",
          name: "弓攻击速度乘区",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_pls_1", kind: "tree", label: "攻击速度", stat_key: "增加#%攻击速度", value: 0, unit: "%", enabled: true },
            { id: "t_pls_2", kind: "tree", label: "弓攻击速度", stat_key: "弓增加#%攻击速度", value: 0, unit: "%", enabled: true },
          ],
        },
      ],
    },
    {
      preset_id: "chaos_wither_dot",
      title: "混沌箭 / 精华吸取 · 混沌凋零持续公式",
      skill_name: "混沌箭",
      damage_type: "混沌/持续",
      base_value: 100,
      author_name: "流放实验室 1.0 预设",
      is_preset: true,
      notes: "PoE2 1.0 死亡凋零每层提供 +5% 持续伤害易伤（10 层 = +50%）；若点出「凋零衰解」则转为混沌击中易伤且禁用持续伤害。",
      buckets: [
        {
          id: "b_cw_inc",
          name: "混沌/法术加算增伤池",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_cw_1", kind: "tree", label: "混沌伤害", stat_key: "增加#%混沌伤害", value: 0, unit: "%", enabled: true },
            { id: "t_cw_2", kind: "tree", label: "法术伤害", stat_key: "增加#%法术伤害", value: 0, unit: "%", enabled: true },
            { id: "t_cw_3", kind: "tree", label: "通用伤害", stat_key: "增加#%伤害", value: 0, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_cw_more",
          name: "1.0 死亡凋零易伤 & 辅助总增",
          mode: "more_each",
          enabled: true,
          terms: [
            { id: "t_cwm_1", kind: "manual", label: "死亡凋零 10层 (+50%)", stat_key: "", value: 50, unit: "%", enabled: true },
            { id: "t_cwm_2", kind: "manual", label: "极速腐化/辅助总增", stat_key: "", value: 30, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_cw_ail",
          name: "中毒/凋零幅度池 (毒体系开关)",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_cwa_1", kind: "tree", label: "中毒幅度", stat_key: "增加#%你所施加之中毒的幅度", value: 0, unit: "%", enabled: true },
            { id: "t_cwa_2", kind: "tree", label: "凋零幅度", stat_key: "增加#%凋零幅度", value: 0, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_cw_fac",
          name: "绝望诅咒减抗倍率",
          mode: "factor_mul",
          enabled: true,
          terms: [
            { id: "t_cwf_1", kind: "manual", label: "绝望减混抗倍率", stat_key: "", value: 1.25, unit: "×", enabled: true },
          ],
        },
      ],
    },
    {
      preset_id: "minion_dmg",
      title: "骷髅纵火者 / 灵体 · 召唤物伤公式",
      skill_name: "召唤骷髅纵火者",
      damage_type: "召唤物",
      base_value: 100,
      author_name: "流放实验室 1.0 预设",
      is_preset: true,
      notes: "召唤物不吃人物自身法术/火焰伤害词缀，仅吃「召唤生物」与「盟友」词条；在场数量与辅助总增是最强独立乘区。",
      buckets: [
        {
          id: "b_mn_inc",
          name: "召唤/盟友加算增伤池",
          mode: "inc_pool",
          enabled: true,
          terms: [
            { id: "t_mn_1", kind: "tree", label: "召唤生物伤害", stat_key: "增加#%召唤生物造成的伤害", value: 0, unit: "%", enabled: true },
            { id: "t_mn_2", kind: "tree", label: "盟友伤害", stat_key: "增加#%盟友造成的伤害", value: 0, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_mn_more",
          name: "召唤辅助 & 奉献总增",
          mode: "more_each",
          enabled: true,
          terms: [
            { id: "t_mnm_1", kind: "manual", label: "辅助宝石总增", stat_key: "", value: 35, unit: "%", enabled: true },
            { id: "t_mnm_2", kind: "manual", label: "苦痛奉献总增", stat_key: "", value: 30, unit: "%", enabled: true },
          ],
        },
        {
          id: "b_mn_fac",
          name: "在场数量 & 减抗易伤",
          mode: "factor_mul",
          enabled: true,
          terms: [
            { id: "t_mnf_1", kind: "manual", label: "在场召唤数量倍率", stat_key: "", value: 6, unit: "×", enabled: true },
            { id: "t_mnf_2", kind: "manual", label: "易燃/曝露减抗倍率", stat_key: "", value: 1.3, unit: "×", enabled: true },
          ],
        },
      ],
    },
  ];

  /* ==================== Helpers ==================== */
  function _esc(s) {
    if (typeof escHtml === "function") return escHtml(s);
    return String(s == null ? "" : s)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }
  function _attr(s) {
    if (typeof escAttr === "function") return escAttr(s);
    return _esc(s).replace(/'/g, "&#39;");
  }
  function _uid(prefix) {
    return `${prefix}_${Math.random().toString(36).slice(2, 8)}${Date.now().toString(36).slice(-3)}`;
  }
  function _clone(obj) {
    return JSON.parse(JSON.stringify(obj));
  }
  function _num(v, fallback = 0) {
    const n = Number(v);
    return Number.isFinite(n) ? n : fallback;
  }
  function _fmtNum(n) {
    const v = _num(n, 0);
    if (Math.abs(v) >= 100000) return Math.round(v).toLocaleString();
    if (Math.abs(v) >= 1000) return (Math.round(v * 10) / 10).toLocaleString();
    return String(Math.round(v * 100) / 100);
  }
  function _fmtCompact(n) {
    const v = _num(n, 0);
    if (Math.abs(v) >= 10000) return `${(v / 10000).toFixed(2)}万`;
    if (Math.abs(v) >= 1000) return Math.round(v).toLocaleString();
    return String(Math.round(v * 10) / 10);
  }
  function _shortLabelFromKey(statKey) {
    let s = String(statKey || "").trim();
    s = s.replace(/^增加#%/, "").replace(/^提高#%/, "").replace(/#%/g, "");
    s = s.replace(/造成的伤害/g, "伤害").replace(/你所施加之/g, "").trim();
    return s.slice(0, 20) || String(statKey || "").slice(0, 20);
  }
  function _inferCritRole(label, statKey, rawRole) {
    if (rawRole && CRIT_ROLE_LABELS[rawRole]) return rawRole;
    const blob = `${label || ""} ${statKey || ""}`.toLowerCase();
    if (blob.includes("暴击伤害") || blob.includes("暴伤") || blob.includes("crit_bonus") || blob.includes("critical damage")) {
      return (blob.includes("倍率") || blob.includes("crit_mult")) ? "flat_crit_mult" : "crit_bonus";
    }
    if (blob.includes("基础暴击") || blob.includes("最终暴击") || blob.includes("暴击弱点") || blob.includes("base_crit")) {
      return "base_crit";
    }
    if (blob.includes("暴击率") || blob.includes("暴击几率") || blob.includes("crit_chance") || blob.includes("inc_crit")) {
      return "inc_crit";
    }
    return "crit_bonus";
  }
  function _toast(msg, warn = false) {
    if (typeof treeToast === "function") treeToast(msg, warn);
  }

  /* ==================== Pure Math Evaluator (Synced with Backend) ==================== */
  function evaluateFormula(baseValue, buckets) {
    const base = Math.max(0, _num(baseValue, 100));
    let total = base;
    const exprParts = [{ cls: "tf-ex-base", text: _fmtNum(base) }];
    const plainParts = [_fmtNum(base)];
    const bucketDetails = {};
    const marginalList = [];

    for (const bk of buckets || []) {
      const mode = MODE_META[bk.mode] ? bk.mode : "inc_pool";
      const enabled = bk.enabled !== false;
      const activeTerms = (bk.terms || []).filter(t => t && t.enabled !== false);
      let mult = 1;
      let sumPct = 0;
      let critInfo = null;
      let partText = "";
      let plainText = "";

      if (enabled && activeTerms.length) {
        if (mode === "inc_pool") {
          sumPct = activeTerms.reduce((acc, t) => acc + _num(t.value, 0), 0);
          mult = Math.max(0, 1 + sumPct / 100);
          const shown = activeTerms.slice(0, 4).map(t => `${_fmtNum(t.value)}%`).join(" + ");
          const moreCnt = activeTerms.length > 4 ? ` + …` : "";
          partText = `(1 + ${shown}${moreCnt})`;
          const plainTerms = activeTerms.slice(0, 5).map(t => `${t.label}(${_fmtNum(t.value)}%)`).join(" + ");
          plainText = `(1 + ${plainTerms}${activeTerms.length > 5 ? " + …" : ""})`;

          if (mult > 0) {
            const gainPct = (((1 + (sumPct + 10) / 100) / mult) - 1) * 100;
            marginalList.push({
              bucketId: bk.id,
              name: bk.name,
              mode,
              gainPct,
              detail: `${bk.name}(+${_fmtNum(sumPct)}%) 每+10% → 增伤 +${gainPct.toFixed(2)}%`,
            });
          }
        } else if (mode === "more_each") {
          const subs = [];
          const pSubs = [];
          for (const t of activeTerms) {
            const v = _num(t.value, 0);
            mult *= Math.max(0, 1 + v / 100);
            subs.push(`(1 + ${_fmtNum(v)}%)`);
            pSubs.push(`(1 + ${t.label} ${_fmtNum(v)}%)`);
          }
          partText = subs.slice(0, 3).join(" × ") + (subs.length > 3 ? " × …" : "");
          plainText = pSubs.slice(0, 4).join(" × ") + (pSubs.length > 4 ? " × …" : "");
          if (mult > 0) {
            marginalList.push({
              bucketId: bk.id,
              name: bk.name,
              mode,
              gainPct: 10.0,
              detail: `${bk.name} 独立+10% More → 增伤 +10.00%`,
            });
          }
        } else if (mode === "factor_mul") {
          const subs = [];
          const pSubs = [];
          for (const t of activeTerms) {
            const v = _num(t.value, 1);
            const isPct = t.unit === "%" || (t.kind === "tree" && String(t.stat_key || "").includes("%"));
            const fVal = isPct ? Math.max(0, 1 + v / 100) : Math.max(0, v);
            mult *= fVal;
            subs.push(fVal.toFixed(2));
            pSubs.push(`${t.label}(${isPct ? "×" + fVal.toFixed(2) : _fmtNum(fVal)})`);
          }
          partText = subs.slice(0, 3).join(" × ") + (subs.length > 3 ? " × …" : "");
          plainText = pSubs.slice(0, 4).join(" × ") + (pSubs.length > 4 ? " × …" : "");
          if (mult > 0) {
            marginalList.push({
              bucketId: bk.id,
              name: bk.name,
              mode,
              gainPct: 10.0,
              detail: `${bk.name} 相对+10%倍率 → 增伤 +10.00%`,
            });
          }
        } else if (mode === "crit_bucket") {
          let baseCrit = 0;
          let hasBase = false;
          let incCrit = 0;
          let incBonus = 0;
          let flatMult = 0;
          let hasFlat = false;
          for (const t of activeTerms) {
            const role = _inferCritRole(t.label, t.stat_key, t.role);
            const v = _num(t.value, 0);
            if (role === "base_crit") { baseCrit += v; hasBase = true; }
            else if (role === "inc_crit") incCrit += v;
            else if (role === "flat_crit_mult") { flatMult += v; hasFlat = true; }
            else incBonus += v;
          }
          if (!hasBase) baseCrit = 10;
          const effCrit = Math.max(0, Math.min(1, (baseCrit / 100) * (1 + incCrit / 100)));
          const critExtra = hasFlat ? Math.max(0, (flatMult - 100) / 100) : Math.max(0, 1.0 * (1 + incBonus / 100));
          mult = 1 + effCrit * critExtra;
          const effCritPct = effCrit * 100;
          const totalCritMultPct = (1 + critExtra) * 100;
          critInfo = {
            effCritPct: Math.round(effCritPct * 10) / 10,
            totalCritMultPct: Math.round(totalCritMultPct),
            baseCrit,
            incCrit,
            incBonus,
          };
          partText = `暴击×${mult.toFixed(2)}`;
          plainText = `暴击期望(${critInfo.effCritPct}%暴率/${critInfo.totalCritMultPct}%暴伤=×${mult.toFixed(2)})`;

          // Simulate +10% inc crit chance vs +10% inc crit dmg bonus
          const effCritPlus = Math.max(0, Math.min(1, (baseCrit / 100) * (1 + (incCrit + 10) / 100)));
          const gainCritChance = (((1 + effCritPlus * critExtra) / mult) - 1) * 100;
          const extraPlus = hasFlat ? Math.max(0, (flatMult + 10 - 100) / 100) : Math.max(0, 1.0 * (1 + (incBonus + 10) / 100));
          const gainCritBonus = (((1 + effCrit * extraPlus) / mult) - 1) * 100;
          const bestCritSub = gainCritBonus >= gainCritChance
            ? { gain: gainCritBonus, txt: "+10%暴伤加成" }
            : { gain: gainCritChance, txt: "+10%暴击率" };
          if (bestCritSub.gain > 0.01) {
            marginalList.push({
              bucketId: bk.id,
              name: bk.name,
              mode,
              gainPct: bestCritSub.gain,
              detail: `${bk.name}(${bestCritSub.txt}) → 增伤 +${bestCritSub.gain.toFixed(2)}%`,
            });
          }
        }
      }

      if (enabled && partText) {
        total *= mult;
        exprParts.push({ cls: MODE_META[mode].cls, text: partText });
        plainParts.push(plainText);
      }

      bucketDetails[bk.id] = {
        mult,
        sumPct,
        enabled,
        critInfo,
      };
    }

    marginalList.sort((a, b) => b.gainPct - a.gainPct);
    const bestMarginal = marginalList[0] || null;
    const worstInc = marginalList.find(m => m.mode === "inc_pool") || null;

    return {
      total: Math.round(total * 100) / 100,
      exprParts,
      formulaExpr: plainParts.join(" × "),
      bucketDetails,
      bestMarginal,
      worstInc,
      marginalList,
    };
  }

  /* ==================== State Management ==================== */
  const STATE = {
    open: false,
    minimized: false,
    pos: { left: 12, top: 46 },
    formulaId: null, // cloud DB id if loaded/saved
    presetId: "fire_ignite",
    title: "火焰风暴 · 点燃乘区公式",
    skillName: "火焰风暴",
    damageType: "火焰/点燃",
    baseValue: 100,
    notes: BUILTIN_PRESETS[0].notes,
    isPublic: true,
    buckets: _clone(BUILTIN_PRESETS[0].buckets),
    activeBucketId: BUILTIN_PRESETS[0].buckets[0].id,
    pickerBucketId: null,
    pickerQuery: "",
    prevTotal: null,
    lastDelta: null, // { diff, pct }
    deltaTimer: null,
    draggingStat: null, // in-memory fallback for HTML5 DnD
    draggingTerm: null, // { bucketId, termId }
    cloudPresets: _clone(BUILTIN_PRESETS),
    cloudFormulas: [],
    libTab: "browse", // browse | save
    libFilterScope: "all", // all | presets | mine
    libSearch: "",
    aiResult: null,
    aiLoading: false,
    panelDragging: false,
  };

  function _storageKey() {
    if (typeof deviceKey === "function") return deviceKey(LS_STATE_KEY);
    return LS_STATE_KEY;
  }

  function saveLocalState() {
    try {
      const payload = {
        open: STATE.open,
        minimized: STATE.minimized,
        pos: STATE.pos,
        formulaId: STATE.formulaId,
        presetId: STATE.presetId,
        title: STATE.title,
        skillName: STATE.skillName,
        damageType: STATE.damageType,
        baseValue: STATE.baseValue,
        notes: STATE.notes,
        isPublic: STATE.isPublic,
        buckets: STATE.buckets,
        activeBucketId: STATE.activeBucketId,
      };
      localStorage.setItem(_storageKey(), JSON.stringify(payload));
    } catch (_) {}
  }

  function loadLocalState() {
    try {
      const raw = localStorage.getItem(_storageKey());
      if (!raw) return;
      const d = JSON.parse(raw);
      if (!d || typeof d !== "object") return;
      if (typeof d.open === "boolean") STATE.open = d.open;
      if (typeof d.minimized === "boolean") STATE.minimized = d.minimized;
      if (d.pos && Number.isFinite(d.pos.left) && Number.isFinite(d.pos.top)) {
        STATE.pos = { left: Math.max(8, d.pos.left), top: Math.max(8, d.pos.top) };
      }
      if (d.formulaId != null) STATE.formulaId = d.formulaId;
      if (typeof d.presetId === "string") STATE.presetId = d.presetId;
      if (typeof d.title === "string" && d.title) STATE.title = d.title;
      if (typeof d.skillName === "string") STATE.skillName = d.skillName;
      if (typeof d.damageType === "string") STATE.damageType = d.damageType;
      if (Number.isFinite(Number(d.baseValue))) STATE.baseValue = Number(d.baseValue);
      if (typeof d.notes === "string") STATE.notes = d.notes;
      if (typeof d.isPublic === "boolean") STATE.isPublic = d.isPublic;
      if (Array.isArray(d.buckets) && d.buckets.length) STATE.buckets = d.buckets;
      if (typeof d.activeBucketId === "string" && STATE.buckets.some(b => b.id === d.activeBucketId)) {
        STATE.activeBucketId = d.activeBucketId;
      } else if (STATE.buckets.length) {
        STATE.activeBucketId = STATE.buckets[0].id;
      }
    } catch (_) {}
  }

  /* ==================== Live Passive Tree Sync ==================== */
  function getTreeStatsList() {
    if (typeof window.getTreeSummarizedStats === "function") {
      return window.getTreeSummarizedStats() || [];
    }
    return [];
  }

  function syncTermsFromTree() {
    const stats = getTreeStatsList();
    const map = new Map();
    for (const row of stats) {
      if (row && row.key) map.set(row.key, row);
    }
    for (const bk of STATE.buckets) {
      for (const tm of bk.terms || []) {
        if (tm.kind !== "tree" || !tm.stat_key) continue;
        const hit = map.get(tm.stat_key);
        if (hit) {
          tm.value = _num(hit.value, 0);
          tm.unit = hit.unit || tm.unit || "%";
          tm._liveText = hit.text;
          tm._liveCount = hit.count || 1;
        } else {
          tm.value = 0;
          tm._liveText = "";
          tm._liveCount = 0;
        }
      }
    }
  }

  function isStatLinked(statKey) {
    if (!statKey) return false;
    for (const bk of STATE.buckets) {
      for (const tm of bk.terms || []) {
        if (tm.kind === "tree" && tm.stat_key === statKey) return true;
      }
    }
    return false;
  }

  function recordDeltaAndFlash(nextTotal, allowRecord) {
    if (!allowRecord) {
      STATE.prevTotal = nextTotal;
      return;
    }
    if (STATE.prevTotal != null && Math.abs(nextTotal - STATE.prevTotal) > 0.005) {
      const diff = nextTotal - STATE.prevTotal;
      const pct = STATE.prevTotal > 0.0001 ? (diff / STATE.prevTotal) * 100 : (diff > 0 ? 100 : 0);
      STATE.lastDelta = { diff, pct };
      clearTimeout(STATE.deltaTimer);
      STATE.deltaTimer = setTimeout(() => {
        const numEl = document.getElementById("tf-total-num");
        if (numEl) numEl.classList.remove("flash-up", "flash-dn");
      }, 1100);
    }
    STATE.prevTotal = nextTotal;
  }

  function refreshSidebarLinkedBadges() {
    const side = document.getElementById("tree-side");
    if (!side) return;
    side.querySelectorAll(".tree-stat-line[data-stat-key]").forEach(el => {
      const k = el.getAttribute("data-stat-key") || "";
      const linked = isStatLinked(k);
      el.classList.toggle("is-formula-linked", linked);
      const btn = el.querySelector(".tree-stat-add-btn");
      if (btn) {
        btn.classList.toggle("is-linked", linked);
        btn.textContent = linked ? "已链+" : "+公式";
      }
    });
  }

  /* ==================== DOM Mounting & Floating Drag ==================== */
  function ensureDomMounted() {
    const box = document.getElementById("tree-canvas-box");
    if (!box) return null;
    let panel = document.getElementById("tf-float-panel");
    if (!panel) {
      panel = document.createElement("div");
      panel.id = "tf-float-panel";
      panel.className = "tf-float";
      panel.addEventListener("wheel", e => e.stopPropagation(), { passive: true });
      panel.addEventListener("mousedown", e => e.stopPropagation());
      panel.addEventListener("click", e => e.stopPropagation());
      box.appendChild(panel);
      if (window.ResizeObserver) {
        new ResizeObserver(() => {
          if (STATE.open && box.clientWidth > 0) applyPanelPosition(panel);
        }).observe(box);
      }
      document.addEventListener("keydown", e => {
        if (e.key !== "Escape") return;
        const aiM = document.getElementById("tf-ai-modal");
        const libM = document.getElementById("tf-lib-modal");
        if (aiM && aiM.classList.contains("open")) { closeAiModal(); e.stopPropagation(); }
        else if (libM && libM.classList.contains("open")) { closeLibModal(); e.stopPropagation(); }
      });
    }
    if (!document.getElementById("tf-ai-modal")) {
      const aiMod = document.createElement("div");
      aiMod.id = "tf-ai-modal";
      aiMod.className = "tf-modal-bg";
      aiMod.onclick = e => { if (e.target === aiMod) closeAiModal(); };
      aiMod.innerHTML = `
        <div class="tf-modal" role="dialog" aria-modal="true" aria-label="AI 推断伤害乘区公式">
          <div class="tf-modal-hdr">
            <strong>🤖 AI 智能推断 PoE2 1.0 伤害乘区公式</strong>
            <button type="button" class="btn btn-icon" onclick="PoE2TreeFormula.closeAiModal()" title="关闭">✕</button>
          </div>
          <div class="tf-modal-body" id="tf-ai-modal-body"></div>
        </div>`;
      document.body.appendChild(aiMod);
    }
    if (!document.getElementById("tf-lib-modal")) {
      const libMod = document.createElement("div");
      libMod.id = "tf-lib-modal";
      libMod.className = "tf-modal-bg";
      libMod.onclick = e => { if (e.target === libMod) closeLibModal(); };
      libMod.innerHTML = `
        <div class="tf-modal" role="dialog" aria-modal="true" aria-label="保存与社区伤害公式库" style="width:740px">
          <div class="tf-modal-hdr">
            <strong>☁️ 伤害乘区公式 · 云端保存与社区共享库</strong>
            <button type="button" class="btn btn-icon" onclick="PoE2TreeFormula.closeLibModal()" title="关闭">✕</button>
          </div>
          <div class="tf-modal-body" id="tf-lib-modal-body"></div>
        </div>`;
      document.body.appendChild(libMod);
    }
    return panel;
  }

  function applyPanelPosition(panel) {
    const box = document.getElementById("tree-canvas-box");
    if (!panel || !box) return;
    const bw = box.clientWidth || 720;
    const bh = box.clientHeight || 520;
    const pw = panel.offsetWidth || (STATE.minimized ? 230 : 374);
    const left = Math.max(8, Math.min(STATE.pos.left, Math.max(8, bw - pw - 8)));
    const top = Math.max(8, Math.min(STATE.pos.top, Math.max(8, bh - 48)));
    STATE.pos = { left, top };
    panel.style.left = left + "px";
    panel.style.top = top + "px";
  }

  function bindHeaderDrag(handleEl, panel) {
    if (!handleEl || !panel) return;
    handleEl.addEventListener("mousedown", e => {
      if (e.button !== 0) return;
      if (e.target.closest("button, input, select")) return;
      e.preventDefault();
      e.stopPropagation();
      const box = document.getElementById("tree-canvas-box");
      if (!box) return;
      const startX = e.clientX;
      const startY = e.clientY;
      const origLeft = STATE.pos.left;
      const origTop = STATE.pos.top;
      STATE.panelDragging = true;
      panel.classList.add("is-dragging-panel");

      const onMove = ev => {
        const bw = box.clientWidth || 720;
        const bh = box.clientHeight || 520;
        const pw = panel.offsetWidth || 374;
        const nextL = Math.max(8, Math.min(origLeft + (ev.clientX - startX), Math.max(8, bw - pw - 8)));
        const nextT = Math.max(8, Math.min(origTop + (ev.clientY - startY), Math.max(8, bh - 44)));
        STATE.pos = { left: Math.round(nextL), top: Math.round(nextT) };
        panel.style.left = STATE.pos.left + "px";
        panel.style.top = STATE.pos.top + "px";
      };
      const onUp = () => {
        STATE.panelDragging = false;
        panel.classList.remove("is-dragging-panel");
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        saveLocalState();
      };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
    });
  }

  /* ==================== Rendering ==================== */
  function updateToolbarBadge(evalRes) {
    const btn = document.getElementById("tree-formula-toggle-btn");
    if (!btn) return;
    btn.classList.toggle("is-active", STATE.open);
    const valStr = evalRes ? _fmtCompact(evalRes.total) : "";
    btn.innerHTML = STATE.open
      ? `🧮 伤害公式 <span class="tf-tb-badge">${_esc(valStr)}</span>`
      : `🧮 伤害公式`;
  }

  function buildDeltaHtml() {
    const d = STATE.lastDelta;
    if (!d || Math.abs(d.diff) < 0.005) {
      return `<span class="tf-delta-badge is-idle" id="tf-delta-badge">点击天赋实时对比 Δ</span>`;
    }
    const isUp = d.diff > 0;
    const sign = isUp ? "+" : "";
    const pctStr = `${sign}${d.pct.toFixed(1)}%`;
    const absStr = `${sign}${_fmtNum(d.diff)}`;
    return `<span class="tf-delta-badge ${isUp ? "is-up" : "is-dn"}" id="tf-delta-badge">${_esc(pctStr)} (${_esc(absStr)})</span>`;
  }

  function buildExprInnerHtml(ev) {
    const partsHtml = ev.exprParts.map((p, idx) => {
      const sep = idx > 0 ? `<span class="tf-ex-op">×</span>` : "";
      return `${sep}<span class="${p.cls}">${_esc(p.text)}</span>`;
    }).join("");
    return `${partsHtml} <span class="tf-ex-op">=</span> <span class="tf-ex-eq">${_esc(_fmtNum(ev.total))}</span>`;
  }

  function buildMarginalHtml(ev) {
    if (!ev.bestMarginal) {
      return `💡 从右侧「已激活加成」拖拽词条或点 <strong>+公式</strong> 加入乘区桶，系统自动分析边际收益。`;
    }
    const best = ev.bestMarginal;
    const inc = ev.worstInc;
    if (inc && inc.bucketId !== best.bucketId && inc.gainPct < best.gainPct - 0.5) {
      return `⚡ <strong>边际最优</strong>：${_esc(best.detail)} ｜ <span style="color:var(--muted)">对比 ${_esc(inc.name)} 每+10% 仅 +${inc.gainPct.toFixed(2)}%</span>`;
    }
    return `⚡ <strong>边际收益</strong>：${_esc(best.detail)}`;
  }

  function updateLiveDisplayOnly(flash = false) {
    syncTermsFromTree();
    const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
    recordDeltaAndFlash(ev.total, flash);
    updateToolbarBadge(ev);

    const numEl = document.getElementById("tf-total-num");
    if (numEl) {
      numEl.textContent = _fmtNum(ev.total);
      if (flash && STATE.lastDelta) {
        numEl.classList.remove("flash-up", "flash-dn");
        void numEl.offsetWidth;
        numEl.classList.add(STATE.lastDelta.diff >= 0 ? "flash-up" : "flash-dn");
      }
    }
    const deltaEl = document.getElementById("tf-delta-badge");
    if (deltaEl) {
      deltaEl.outerHTML = buildDeltaHtml();
    }
    const exprEl = document.getElementById("tf-expr-text");
    if (exprEl) exprEl.innerHTML = buildExprInnerHtml(ev);

    const margEl = document.getElementById("tf-marginal-tip");
    if (margEl) margEl.innerHTML = buildMarginalHtml(ev);

    const miniVal = document.getElementById("tf-mini-val");
    if (miniVal) miniVal.textContent = _fmtNum(ev.total);

    for (const bk of STATE.buckets) {
      const det = ev.bucketDetails[bk.id];
      if (!det) continue;
      const mEl = document.querySelector(`.tf-bk-mult[data-bid="${CSS.escape(bk.id)}"]`);
      if (mEl) mEl.textContent = `×${det.mult.toFixed(2)}`;
      const cEl = document.querySelector(`.tf-crit-sub[data-bid="${CSS.escape(bk.id)}"]`);
      if (cEl && det.critInfo) {
        cEl.textContent = `有效暴率 ${det.critInfo.effCritPct.toFixed(1)}% · 总暴伤 ${det.critInfo.totalCritMultPct}% → 暴击期望 ×${det.mult.toFixed(2)}`;
      }
    }
    saveLocalState();
  }

  function render(opts = {}) {
    const panel = ensureDomMounted();
    syncTermsFromTree();
    const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
    if (opts.recordDelta) {
      recordDeltaAndFlash(ev.total, true);
    } else if (STATE.prevTotal == null) {
      STATE.prevTotal = ev.total;
    }
    updateToolbarBadge(ev);
    refreshSidebarLinkedBadges();
    saveLocalState();

    if (!panel) return;
    panel.classList.toggle("is-open", STATE.open);
    panel.classList.toggle("is-minimized", STATE.minimized);
    if (!STATE.open) return;

    if (STATE.minimized) {
      const d = STATE.lastDelta;
      const dStr = (d && Math.abs(d.diff) > 0.005)
        ? ` <span class="tf-delta-badge ${d.diff > 0 ? "is-up" : "is-dn"}" style="font-size:10.5px;padding:1px 5px">${d.diff > 0 ? "+" : ""}${d.pct.toFixed(1)}%</span>`
        : "";
      panel.innerHTML = `
        <div class="tf-mini-pill" id="tf-drag-handle" title="拖拽移动位置">
          <span class="tf-drag-dots">⋮⋮</span>
          <span class="tf-mini-pill-title">🧮 公式:</span>
          <span class="tf-mini-pill-val" id="tf-mini-val">${_esc(_fmtNum(ev.total))}</span>${dStr}
          <button type="button" class="tf-mini-pill-btn" onclick="PoE2TreeFormula.toggleMinimize()">展开</button>
          <button type="button" class="tf-del-btn" onclick="PoE2TreeFormula.close()" title="关闭悬浮窗">×</button>
        </div>`;
      applyPanelPosition(panel);
      bindHeaderDrag(document.getElementById("tf-drag-handle"), panel);
      return;
    }

    const presets = STATE.cloudPresets.length ? STATE.cloudPresets : BUILTIN_PRESETS;
    const presetOpts = `<option value="">-- 1.0 内置模板 --</option>` + presets.map(p =>
      `<option value="${_attr(p.preset_id)}"${p.preset_id === STATE.presetId ? " selected" : ""}>${_esc(p.title)}</option>`
    ).join("");

    const bestBid = ev.bestMarginal ? ev.bestMarginal.bucketId : "";
    const flashCls = (opts.recordDelta && STATE.lastDelta)
      ? (STATE.lastDelta.diff >= 0 ? " flash-up" : " flash-dn")
      : "";

    const bucketsHtml = STATE.buckets.map((bk, bIdx) => {
      const det = ev.bucketDetails[bk.id] || { mult: 1, critInfo: null };
      const isTarget = bk.id === STATE.activeBucketId;
      const isBest = bk.id === bestBid && STATE.buckets.length > 1;
      const modeOpts = Object.entries(MODE_META).map(([mKey, mInfo]) =>
        `<option value="${mKey}"${bk.mode === mKey ? " selected" : ""}>${_esc(mInfo.label)}</option>`
      ).join("");

      const critBar = (bk.mode === "crit_bucket" && det.critInfo)
        ? `<div class="tf-crit-sub" data-bid="${_attr(bk.id)}">有效暴率 ${det.critInfo.effCritPct.toFixed(1)}% · 总暴伤 ${det.critInfo.totalCritMultPct}% → 暴击期望 ×${det.mult.toFixed(2)}</div>`
        : "";

      const termsHtml = (bk.terms || []).length
        ? bk.terms.map(tm => {
            const isTree = tm.kind === "tree";
            const isOff = tm.enabled === false;
            const isZero = isTree && Math.abs(_num(tm.value, 0)) < 0.0001;
            const roleSel = bk.mode === "crit_bucket"
              ? `<select class="tf-term-role" title="暴击乘区词条角色" onchange="PoE2TreeFormula.setTermRole('${_attr(bk.id)}','${_attr(tm.id)}',this.value)">` +
                Object.entries(CRIT_ROLE_LABELS).map(([rk, rv]) =>
                  `<option value="${rk}"${_inferCritRole(tm.label, tm.stat_key, tm.role) === rk ? " selected" : ""}>${rv}</option>`
                ).join("") + `</select>`
              : "";
            const valWidget = isTree
              ? `<span class="tf-term-val-live" title="${_attr(tm._liveText || tm.stat_key + '（当前天赋盘尚未点出此词条）')}">${isZero ? "0% 未点" : `+${_fmtNum(tm.value)}${tm.unit || "%"}`}</span>`
              : `<input type="number" step="any" class="tf-term-val-inp" value="${_attr(tm.value)}" oninput="PoE2TreeFormula.onManualTermVal('${_attr(bk.id)}','${_attr(tm.id)}',this.value)" />` +
                `<span class="tf-term-unit${bk.mode === "factor_mul" ? " is-clickable" : ""}" ${bk.mode === "factor_mul" ? `onclick="PoE2TreeFormula.toggleTermUnit('${_attr(bk.id)}','${_attr(tm.id)}')" title="点击切换 直接倍率(×) / 百分比(%)"` : ""}>${_esc(tm.unit || (bk.mode === "factor_mul" ? "×" : "%"))}</span>`;

            return `
              <div class="tf-term ${isTree ? "is-tree" : "is-manual"}${isZero ? " is-zero" : ""}${isOff ? " is-off" : ""}"
                   draggable="true"
                   ondragstart="PoE2TreeFormula.onTermDragStart(event,'${_attr(bk.id)}','${_attr(tm.id)}')">
                <input type="checkbox" class="tf-chk" ${isOff ? "" : "checked"} title="勾选/取消以对比开关前后伤害变化" onchange="PoE2TreeFormula.toggleTerm('${_attr(bk.id)}','${_attr(tm.id)}',this.checked)" />
                <span class="tf-term-badge" title="${isTree ? "天赋树实时联动：" + _attr(tm.stat_key) + "（可拖动换桶）" : "手动自定义项（可拖动换桶）"}">${isTree ? "🔗" : "✏️"}</span>
                <input type="text" class="tf-term-lbl-inp" value="${_attr(tm.label)}" title="${_attr(isTree ? tm.stat_key : tm.label)}" oninput="PoE2TreeFormula.onTermLabel('${_attr(bk.id)}','${_attr(tm.id)}',this.value)" />
                ${roleSel}
                ${valWidget}
                <button type="button" class="tf-del-btn" onclick="PoE2TreeFormula.removeTerm('${_attr(bk.id)}','${_attr(tm.id)}')" title="移除词条">×</button>
              </div>`;
          }).join("")
        : `<div class="tf-drop-empty">拖拽右侧天赋词条到这里，或点下方「+ 手动项 / + 从天赋选词」</div>`;

      // Inline searchable picker if open for this bucket
      let pickerHtml = "";
      if (STATE.pickerBucketId === bk.id) {
        const allStats = getTreeStatsList();
        const q = (STATE.pickerQuery || "").trim().toLowerCase();
        const filtered = q
          ? allStats.filter(s => (s.text + " " + s.key).toLowerCase().includes(q))
          : allStats;
        pickerHtml = `
          <div class="tf-stat-picker">
            <div style="display:flex;gap:4px;align-items:center;margin-bottom:5px">
              <input type="text" id="tf-picker-inp" placeholder="搜索当前已点天赋词条（如 火焰、暴击、速度）…" value="${_attr(STATE.pickerQuery)}" oninput="PoE2TreeFormula.onPickerSearch(this.value)" />
              <button type="button" class="tf-del-btn" onclick="PoE2TreeFormula.closeStatPicker()" title="关闭选词">×</button>
            </div>
            <div class="tf-stat-picker-list">
              ${filtered.length
                ? filtered.slice(0, 45).map(st => `
                    <button type="button" class="tf-stat-picker-item" onclick="PoE2TreeFormula.addTreeStatToBucket('${_attr(bk.id)}','${_attr(st.key)}',${_num(st.value, 0)},'${_attr(st.unit || "%")}','${_attr(st.text)}')">
                      <span>${_esc(st.text)}</span>
                      <em>${_num(st.value, 0)}${_esc(st.unit || "")}</em>
                    </button>`).join("")
                : `<div class="tf-drop-empty" style="border:none">${allStats.length ? "没有匹配的已点词条" : "请先在天赋树上点亮任意节点，即可在此一键选词"}</div>`}
            </div>
          </div>`;
      }

      return `
        <div class="tf-bucket mode-${bk.mode}${isTarget ? " is-target" : ""}${bk.enabled === false ? " is-disabled" : ""}"
             data-bucket-id="${_attr(bk.id)}"
             onclick="PoE2TreeFormula.setActiveBucket('${_attr(bk.id)}')"
             ondragover="PoE2TreeFormula.onBucketDragOver(event,this)"
             ondragleave="PoE2TreeFormula.onBucketDragLeave(event,this)"
             ondrop="PoE2TreeFormula.onBucketDrop(event,this,'${_attr(bk.id)}')">
          <div class="tf-bk-hdr">
            <input type="checkbox" class="tf-chk" ${bk.enabled === false ? "" : "checked"} title="启用/禁用此乘区桶" onchange="PoE2TreeFormula.toggleBucket('${_attr(bk.id)}',this.checked)" />
            <input type="text" class="tf-bk-name" value="${_attr(bk.name)}" oninput="PoE2TreeFormula.onBucketName('${_attr(bk.id)}',this.value)" />
            <select class="tf-bk-mode" title="切换乘区计算模式" onchange="PoE2TreeFormula.setBucketMode('${_attr(bk.id)}',this.value)">${modeOpts}</select>
            ${isBest ? `<span class="tf-bk-best-tag" title="当前每 +10% 投入收益最高的乘区">最优边际</span>` : ""}
            <span class="tf-bk-mult" data-bid="${_attr(bk.id)}">×${det.mult.toFixed(2)}</span>
            ${STATE.buckets.length > 1 ? `<button type="button" class="tf-del-btn" onclick="event.stopPropagation();PoE2TreeFormula.removeBucket('${_attr(bk.id)}')" title="删除乘区桶">×</button>` : ""}
          </div>
          ${critBar}
          <div class="tf-terms">${termsHtml}</div>
          <div class="tf-bk-foot">
            <button type="button" class="tf-bk-mini-btn" onclick="event.stopPropagation();PoE2TreeFormula.addManualTerm('${_attr(bk.id)}')">+ 手动项</button>
            <button type="button" class="tf-bk-mini-btn is-tree-pick" onclick="event.stopPropagation();PoE2TreeFormula.toggleStatPicker('${_attr(bk.id)}')">+ 从天赋选词</button>
            ${isTarget ? `<span class="tf-target-indicator" style="margin-left:auto;font-size:10px;color:var(--gold)">● +公式目标桶</span>` : `<span class="tf-target-indicator" data-idx="${bIdx + 1}" style="margin-left:auto;font-size:10px;color:var(--dim)">乘区 #${bIdx + 1}</span>`}
          </div>
          ${pickerHtml}
        </div>`;
    }).join("");

    const linkedCount = STATE.buckets.reduce((acc, b) => acc + (b.terms || []).filter(t => t.kind === "tree").length, 0);

    panel.innerHTML = `
      <div class="tf-hdr" id="tf-drag-handle" title="按住此处拖拽移动公式悬浮窗">
        <div class="tf-hdr-left">
          <span class="tf-drag-dots">⋮⋮</span>
          <span class="tf-hdr-title" title="${_attr(STATE.title)}">🧮 ${_esc(STATE.title || "自定义伤害乘区公式")}</span>
        </div>
        <div class="tf-hdr-actions">
          <button type="button" class="tf-icon-btn" onclick="PoE2TreeFormula.toggleMinimize()" title="折叠为迷你胶囊">收起</button>
          <button type="button" class="tf-icon-btn" onclick="PoE2TreeFormula.close()" title="关闭面板">×</button>
        </div>
      </div>

      <div class="tf-banner">
        <div class="tf-total-row">
          <div class="tf-total-num-wrap">
            <span class="tf-total-label">总输出</span>
            <span class="tf-total-num${flashCls}" id="tf-total-num">${_esc(_fmtNum(ev.total))}</span>
          </div>
          ${buildDeltaHtml()}
        </div>
        <div class="tf-expr-bar">
          <div class="tf-expr-text" id="tf-expr-text">${buildExprInnerHtml(ev)}</div>
          <button type="button" class="tf-copy-btn" onclick="PoE2TreeFormula.copyFormulaText()" title="复制当前乘区公式表达式">复制</button>
        </div>
        <div class="tf-marginal-tip" id="tf-marginal-tip">${buildMarginalHtml(ev)}</div>
      </div>

      <div class="tf-base-bar">
        <span class="tf-base-lbl">基础伤害</span>
        <input type="number" step="any" min="0" class="tf-base-inp" id="tf-base-inp" value="${_attr(STATE.baseValue)}" oninput="PoE2TreeFormula.onBaseInput(this.value)" />
        <button type="button" class="tf-sync-btn" onclick="PoE2TreeFormula.syncBaseFromLiveCalc()" title="从左侧实时攻防计算器同步当前技能均伤">同步技能基伤</button>
        <input type="text" class="tf-skill-inp" placeholder="主技能名…" value="${_attr(STATE.skillName)}" oninput="PoE2TreeFormula.onSkillInput(this.value)" />
      </div>

      <div class="tf-action-bar">
        <select class="tf-preset-sel" onchange="PoE2TreeFormula.applyPresetById(this.value)" title="切换 1.0 官方伤害乘区预设模板">${presetOpts}</select>
        <button type="button" class="tf-ai-btn" onclick="PoE2TreeFormula.openAiInferModal()" title="让 AI 结合 PoE2 1.0 机制与当前已点天赋自动推导伤害乘区公式">🤖 AI 推断乘区</button>
        <button type="button" class="tf-cloud-btn" onclick="PoE2TreeFormula.openLibraryModal('browse')" title="保存公式到云端 / 浏览点赞社区公式库">☁️ 保存 / 社区库</button>
      </div>

      <div class="tf-body" id="tf-buckets-body">
        ${bucketsHtml}
        <button type="button" class="tf-add-bucket-btn" onclick="PoE2TreeFormula.addBucket()">+ 新建乘区桶</button>
      </div>

      <div class="tf-foot-note">
        <span>🔗 已联动 ${linkedCount} 条天赋词条 · 点天赋自动重算</span>
        <button type="button" class="tf-copy-btn" onclick="PoE2TreeFormula.openLibraryModal('save')">💾 保存此公式</button>
      </div>`;

    applyPanelPosition(panel);
    bindHeaderDrag(document.getElementById("tf-drag-handle"), panel);
  }

  /* ==================== User Actions & Drag/Drop ==================== */
  function open() {
    STATE.open = true;
    STATE.minimized = false;
    render();
  }
  function close() {
    STATE.open = false;
    STATE.pickerBucketId = null;
    render();
  }
  function toggleOpen() {
    if (!STATE.open) open();
    else if (STATE.minimized) { STATE.minimized = false; render(); }
    else close();
  }
  function toggleMinimize() {
    if (!STATE.open) { open(); return; }
    STATE.minimized = !STATE.minimized;
    render();
  }

  function setActiveBucket(bid) {
    if (STATE.activeBucketId === bid) return;
    STATE.activeBucketId = bid;
    document.querySelectorAll(".tf-bucket").forEach((el, idx) => {
      const active = el.getAttribute("data-bucket-id") === bid;
      el.classList.toggle("is-target", active);
      const ind = el.querySelector(".tf-target-indicator");
      if (ind) {
        ind.style.color = active ? "var(--gold)" : "var(--dim)";
        ind.textContent = active ? "● +公式目标桶" : `乘区 #${idx + 1}`;
      }
    });
    saveLocalState();
  }

  function onBaseInput(val) {
    STATE.baseValue = Math.max(0, _num(val, 0));
    updateLiveDisplayOnly(true);
  }

  function onSkillInput(val) {
    STATE.skillName = String(val || "").slice(0, 80);
    saveLocalState();
  }

  function syncBaseFromLiveCalc() {
    const calc = window.POB2_LIVE_CALC;
    const avgHit = calc && calc.offense ? _num(calc.offense.avg_hit, 0) : 0;
    if (avgHit > 0) {
      STATE.baseValue = Math.round(avgHit * 10) / 10;
      const skName = calc.active_skill && calc.active_skill.name ? calc.active_skill.name : "";
      if (skName) STATE.skillName = skName;
      const baseInp = document.getElementById("tf-base-inp");
      if (baseInp) baseInp.value = STATE.baseValue;
      updateLiveDisplayOnly(true);
      _toast(`已同步「${skName || "当前技能"}」实时均伤基数：${_fmtNum(STATE.baseValue)}`);
    } else {
      if (typeof schedulePobLiveCalc === "function") schedulePobLiveCalc(true);
      _toast("正在触发实时攻防计算，请 1 秒后再点「同步技能基伤」", true);
    }
  }

  function applyPresetById(pid) {
    if (!pid) return;
    const list = STATE.cloudPresets.length ? STATE.cloudPresets : BUILTIN_PRESETS;
    const preset = list.find(p => p.preset_id === pid);
    if (!preset) return;
    loadFormulaObject(preset, { isPreset: true });
    _toast(`已加载 1.0 预设：${preset.title}`);
  }

  function loadFormulaObject(obj, { isPreset = false } = {}) {
    if (!obj || typeof obj !== "object") return;
    STATE.formulaId = isPreset ? null : (obj.id != null ? obj.id : null);
    STATE.presetId = isPreset ? (obj.preset_id || "") : "";
    STATE.title = obj.title || "自定义伤害乘区公式";
    STATE.skillName = obj.skill_name || "";
    STATE.damageType = obj.damage_type || "";
    STATE.baseValue = _num(obj.base_value, 100);
    STATE.notes = obj.notes || "";
    STATE.isPublic = obj.is_public !== false;
    STATE.buckets = _clone(Array.isArray(obj.buckets) && obj.buckets.length ? obj.buckets : BUILTIN_PRESETS[0].buckets);
    STATE.activeBucketId = STATE.buckets[0]?.id || "";
    STATE.pickerBucketId = null;
    STATE.lastDelta = null;
    STATE.prevTotal = null;
    STATE.open = true;
    STATE.minimized = false;
    render({ recordDelta: false });
  }

  function addBucket() {
    const idx = STATE.buckets.length + 1;
    const nb = {
      id: _uid("bk"),
      name: `自定义乘区 ${idx}`,
      mode: "more_each",
      enabled: true,
      terms: [
        { id: _uid("tm"), kind: "manual", label: "独立总增", stat_key: "", value: 25, unit: "%", enabled: true },
      ],
    };
    STATE.buckets.push(nb);
    STATE.activeBucketId = nb.id;
    render({ recordDelta: true });
  }

  function removeBucket(bid) {
    if (STATE.buckets.length <= 1) {
      _toast("至少保留 1 个乘区桶", true);
      return;
    }
    STATE.buckets = STATE.buckets.filter(b => b.id !== bid);
    if (STATE.activeBucketId === bid) STATE.activeBucketId = STATE.buckets[0].id;
    if (STATE.pickerBucketId === bid) STATE.pickerBucketId = null;
    render({ recordDelta: true });
  }

  function toggleBucket(bid, checked) {
    const bk = STATE.buckets.find(b => b.id === bid);
    if (!bk) return;
    bk.enabled = !!checked;
    render({ recordDelta: true });
  }

  function onBucketName(bid, val) {
    const bk = STATE.buckets.find(b => b.id === bid);
    if (!bk) return;
    bk.name = String(val || "").slice(0, 60);
    saveLocalState();
  }

  function setBucketMode(bid, mode) {
    const bk = STATE.buckets.find(b => b.id === bid);
    if (!bk || !MODE_META[mode]) return;
    bk.mode = mode;
    if (mode === "crit_bucket") {
      for (const tm of bk.terms || []) {
        tm.role = _inferCritRole(tm.label, tm.stat_key, tm.role);
      }
      if (!(bk.terms || []).some(t => t.role === "base_crit")) {
        bk.terms.unshift({ id: _uid("tm"), kind: "manual", label: "技能基础暴击率", stat_key: "", value: 10, unit: "%", role: "base_crit", enabled: true });
      }
    } else if (mode === "factor_mul") {
      for (const tm of bk.terms || []) {
        if (tm.kind === "manual" && !tm.unit) tm.unit = "×";
      }
    }
    render({ recordDelta: true });
  }

  function addManualTerm(bid) {
    const bk = STATE.buckets.find(b => b.id === bid);
    if (!bk) return;
    let term;
    if (bk.mode === "factor_mul") {
      term = { id: _uid("tm"), kind: "manual", label: "自定义倍率", stat_key: "", value: 1.25, unit: "×", enabled: true };
    } else if (bk.mode === "crit_bucket") {
      const hasBase = (bk.terms || []).some(t => t.role === "base_crit");
      term = hasBase
        ? { id: _uid("tm"), kind: "manual", label: "暴击伤害加成", stat_key: "", value: 50, unit: "%", role: "crit_bonus", enabled: true }
        : { id: _uid("tm"), kind: "manual", label: "技能基础暴击率", stat_key: "", value: 10, unit: "%", role: "base_crit", enabled: true };
    } else if (bk.mode === "more_each") {
      term = { id: _uid("tm"), kind: "manual", label: "独立总增", stat_key: "", value: 30, unit: "%", enabled: true };
    } else {
      term = { id: _uid("tm"), kind: "manual", label: "装备/药剂增伤", stat_key: "", value: 50, unit: "%", enabled: true };
    }
    bk.terms.push(term);
    STATE.activeBucketId = bid;
    render({ recordDelta: true });
  }

  function removeTerm(bid, tid) {
    const bk = STATE.buckets.find(b => b.id === bid);
    if (!bk) return;
    bk.terms = (bk.terms || []).filter(t => t.id !== tid);
    render({ recordDelta: true });
  }

  function toggleTerm(bid, tid, checked) {
    const bk = STATE.buckets.find(b => b.id === bid);
    const tm = bk && (bk.terms || []).find(t => t.id === tid);
    if (!tm) return;
    tm.enabled = !!checked;
    render({ recordDelta: true });
  }

  function onTermLabel(bid, tid, val) {
    const bk = STATE.buckets.find(b => b.id === bid);
    const tm = bk && (bk.terms || []).find(t => t.id === tid);
    if (!tm) return;
    tm.label = String(val || "").slice(0, 60);
    saveLocalState();
  }

  function onManualTermVal(bid, tid, val) {
    const bk = STATE.buckets.find(b => b.id === bid);
    const tm = bk && (bk.terms || []).find(t => t.id === tid);
    if (!tm) return;
    tm.value = _num(val, 0);
    updateLiveDisplayOnly(true);
  }

  function toggleTermUnit(bid, tid) {
    const bk = STATE.buckets.find(b => b.id === bid);
    const tm = bk && (bk.terms || []).find(t => t.id === tid);
    if (!tm || tm.kind !== "manual") return;
    tm.unit = tm.unit === "%" ? "×" : "%";
    if (tm.unit === "×" && tm.value > 10) tm.value = Math.round((1 + tm.value / 100) * 100) / 100;
    else if (tm.unit === "%" && tm.value > 0 && tm.value <= 5) tm.value = Math.round((tm.value - 1) * 100);
    render({ recordDelta: true });
  }

  function setTermRole(bid, tid, role) {
    const bk = STATE.buckets.find(b => b.id === bid);
    const tm = bk && (bk.terms || []).find(t => t.id === tid);
    if (!tm) return;
    tm.role = role;
    render({ recordDelta: true });
  }

  function toggleStatPicker(bid) {
    if (STATE.pickerBucketId === bid) {
      STATE.pickerBucketId = null;
      STATE.pickerQuery = "";
    } else {
      STATE.pickerBucketId = bid;
      STATE.pickerQuery = "";
      STATE.activeBucketId = bid;
    }
    render();
    if (STATE.pickerBucketId) {
      setTimeout(() => document.getElementById("tf-picker-inp")?.focus(), 20);
    }
  }

  function closeStatPicker() {
    STATE.pickerBucketId = null;
    STATE.pickerQuery = "";
    render();
  }

  function onPickerSearch(q) {
    STATE.pickerQuery = String(q || "");
    const listEl = document.querySelector(".tf-stat-picker-list");
    if (!listEl || !STATE.pickerBucketId) return;
    const bid = STATE.pickerBucketId;
    const allStats = getTreeStatsList();
    const ql = STATE.pickerQuery.trim().toLowerCase();
    const filtered = ql ? allStats.filter(s => (s.text + " " + s.key).toLowerCase().includes(ql)) : allStats;
    listEl.innerHTML = filtered.length
      ? filtered.slice(0, 45).map(st => `
          <button type="button" class="tf-stat-picker-item" onclick="PoE2TreeFormula.addTreeStatToBucket('${_attr(bid)}','${_attr(st.key)}',${_num(st.value, 0)},'${_attr(st.unit || "%")}','${_attr(st.text)}')">
            <span>${_esc(st.text)}</span>
            <em>${_num(st.value, 0)}${_esc(st.unit || "")}</em>
          </button>`).join("")
      : `<div class="tf-drop-empty" style="border:none">没有匹配的已点词条</div>`;
  }

  function addTreeStatToBucket(bid, statKey, value, unit, fullLabel) {
    const bk = STATE.buckets.find(b => b.id === bid) || STATE.buckets[0];
    if (!bk || !statKey) return;
    const existing = (bk.terms || []).find(t => t.kind === "tree" && t.stat_key === statKey);
    if (existing) {
      existing.enabled = true;
      existing.value = _num(value, 0);
      STATE.pickerBucketId = null;
      render({ recordDelta: true });
      _toast(`「${existing.label}」已存在于「${bk.name}」，已同步最新数值`);
      return;
    }
    const label = _shortLabelFromKey(statKey);
    const term = {
      id: _uid("tm"),
      kind: "tree",
      label,
      stat_key: statKey,
      value: _num(value, 0),
      unit: unit || (statKey.includes("%") ? "%" : ""),
      enabled: true,
    };
    if (bk.mode === "crit_bucket") {
      term.role = _inferCritRole(label, statKey, "");
    }
    bk.terms.push(term);
    STATE.activeBucketId = bk.id;
    STATE.pickerBucketId = null;
    STATE.open = true;
    STATE.minimized = false;
    render({ recordDelta: true });
    _toast(`已将「${fullLabel || label}」加入【${bk.name}】`);
  }

  /* ---------- Drag & Drop Handlers ---------- */
  function onStatDragStart(event) {
    const row = event.currentTarget || event.target.closest(".tree-stat-line");
    if (!row) return;
    const payload = {
      stat_key: row.getAttribute("data-stat-key") || "",
      value: _num(row.getAttribute("data-stat-val"), 0),
      unit: row.getAttribute("data-stat-unit") || "%",
      label: row.getAttribute("data-stat-label") || "",
    };
    STATE.draggingStat = payload;
    STATE.draggingTerm = null;
    if (event.dataTransfer) {
      try {
        event.dataTransfer.effectAllowed = "copy";
        event.dataTransfer.setData("application/x-poe2-stat", JSON.stringify(payload));
        event.dataTransfer.setData("text/plain", payload.label || payload.stat_key);
      } catch (_) {}
    }
    // 拖动天赋词条时自动展开悬浮公式面板，方便直接松手投入任意乘区桶
    if (!STATE.open || STATE.minimized) {
      STATE.open = true;
      STATE.minimized = false;
      render();
    }
  }

  function onTermDragStart(event, bucketId, termId) {
    event.stopPropagation();
    STATE.draggingTerm = { bucketId, termId };
    STATE.draggingStat = null;
    if (event.dataTransfer) {
      try {
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("application/x-poe2-term", JSON.stringify(STATE.draggingTerm));
      } catch (_) {}
    }
  }

  function onBucketDragOver(event, el) {
    event.preventDefault();
    if (event.dataTransfer) {
      event.dataTransfer.dropEffect = STATE.draggingTerm ? "move" : "copy";
    }
    if (el && !el.classList.contains("is-dragover")) {
      el.classList.add("is-dragover");
    }
  }

  function onBucketDragLeave(event, el) {
    if (el && !el.contains(event.relatedTarget)) {
      el.classList.remove("is-dragover");
    }
  }

  function onBucketDrop(event, el, targetBucketId) {
    event.preventDefault();
    event.stopPropagation();
    if (el) el.classList.remove("is-dragover");

    // 1. Check moving an existing term between buckets
    let termMove = STATE.draggingTerm;
    if (!termMove && event.dataTransfer) {
      try {
        const rawT = event.dataTransfer.getData("application/x-poe2-term");
        if (rawT) termMove = JSON.parse(rawT);
      } catch (_) {}
    }
    if (termMove && termMove.bucketId && termMove.termId) {
      STATE.draggingTerm = null;
      if (termMove.bucketId === targetBucketId) return;
      const srcBk = STATE.buckets.find(b => b.id === termMove.bucketId);
      const dstBk = STATE.buckets.find(b => b.id === targetBucketId);
      if (!srcBk || !dstBk) return;
      const idx = (srcBk.terms || []).findIndex(t => t.id === termMove.termId);
      if (idx < 0) return;
      const [moved] = srcBk.terms.splice(idx, 1);
      if (dstBk.mode === "crit_bucket") {
        moved.role = _inferCritRole(moved.label, moved.stat_key, moved.role);
      }
      dstBk.terms.push(moved);
      STATE.activeBucketId = targetBucketId;
      render({ recordDelta: true });
      _toast(`已将「${moved.label}」移入【${dstBk.name}】`);
      return;
    }

    // 2. Drop from Passive Tree stat row
    let statData = STATE.draggingStat;
    if (!statData && event.dataTransfer) {
      try {
        const rawS = event.dataTransfer.getData("application/x-poe2-stat");
        if (rawS) statData = JSON.parse(rawS);
      } catch (_) {}
    }
    STATE.draggingStat = null;
    if (statData && statData.stat_key) {
      addTreeStatToBucket(targetBucketId, statData.stat_key, statData.value, statData.unit, statData.label);
    }
  }

  function quickAddStat(btnEl) {
    const row = btnEl && btnEl.closest ? btnEl.closest(".tree-stat-line") : null;
    if (!row) return;
    const statKey = row.getAttribute("data-stat-key") || "";
    const val = _num(row.getAttribute("data-stat-val"), 0);
    const unit = row.getAttribute("data-stat-unit") || "%";
    const label = row.getAttribute("data-stat-label") || "";
    if (!statKey) return;

    // Smart target selection: if crit stat & crit bucket exists, prefer crit bucket; else activeBucketId
    let targetBid = STATE.activeBucketId;
    if (statKey.includes("暴击") && (statKey.includes("加成") || statKey.includes("暴击率"))) {
      const critBk = STATE.buckets.find(b => b.mode === "crit_bucket");
      if (critBk) targetBid = critBk.id;
    }
    if (!STATE.buckets.some(b => b.id === targetBid)) {
      targetBid = STATE.buckets[0]?.id;
    }
    addTreeStatToBucket(targetBid, statKey, val, unit, label);
  }

  function copyFormulaText() {
    syncTermsFromTree();
    const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
    const txt = `${STATE.title}：${ev.formulaExpr} = ${_fmtNum(ev.total)}`;
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(
        () => _toast("已复制当前伤害公式到剪贴板"),
        () => _toast("复制失败，请手动选中表达式复制", true)
      );
    } else {
      window.prompt("复制伤害公式：", txt);
    }
  }

  /* ==================== Passive Tree & Live Calc Hooks ==================== */
  function onTreeUpdated(opts = {}) {
    if (STATE.open) {
      render({ recordDelta: !!opts.recordDelta });
    } else {
      syncTermsFromTree();
      const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
      STATE.prevTotal = ev.total;
      updateToolbarBadge(ev);
      refreshSidebarLinkedBadges();
    }
  }

  function onLiveCalcUpdated(calc) {
    if (!calc || !calc.active_skill) return;
    if (!STATE.skillName && calc.active_skill.name) {
      STATE.skillName = calc.active_skill.name;
    }
  }

  /* ==================== AI Chat Context Injection ==================== */
  function getAiContextPayload() {
    if (!STATE.buckets.length) return null;
    syncTermsFromTree();
    const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
    return {
      title: STATE.title,
      skill_name: STATE.skillName,
      damage_type: STATE.damageType,
      base_value: STATE.baseValue,
      total: ev.total,
      formula_expr: ev.formulaExpr,
      buckets: STATE.buckets.filter(b => b.enabled !== false).map(b => ({
        name: b.name,
        mode: b.mode,
        mult: Number((ev.bucketDetails[b.id]?.mult || 1).toFixed(3)),
        terms: (b.terms || []).filter(t => t.enabled !== false).map(t => ({
          kind: t.kind,
          label: t.label,
          stat_key: t.stat_key || "",
          value: t.value,
          unit: t.unit || "%",
        })),
      })),
    };
  }

  function getAiPromptBlock() {
    // 仅在悬浮公式面板已打开或用户定制过乘区时附带到提问框
    if (!STATE.open && !STATE.formulaId) return "";
    const ctx = getAiContextPayload();
    if (!ctx) return "";
    const bkLines = ctx.buckets.map(b => {
      const ts = b.terms.map(t => `${t.label}(${t.kind === "tree" ? "天赋" : "手动"}:${_fmtNum(t.value)}${t.unit})`).join(" + ");
      return `- ${b.name} [×${b.mult}]：${ts || "空"}`;
    }).join("\n");
    return [
      `【当前自定义伤害公式】${ctx.title}${ctx.skill_name ? `（主技能：${ctx.skill_name}）` : ""}`,
      `- 实时公式：${ctx.formula_expr} = ${_fmtNum(ctx.total)}`,
      bkLines,
      `请同时帮我检查这套乘区划分是否符合 PoE2 1.0 机制（有无误算/遗漏独立乘区），并指出当前边际收益最高的补强方向。`,
    ].join("\n");
  }

  /* ==================== 🤖 AI Formula Inference Modal ==================== */
  function openAiInferModal() {
    ensureDomMounted();
    const modal = document.getElementById("tf-ai-modal");
    if (!modal) return;
    modal.classList.add("open");
    renderAiModalBody();
  }

  function closeAiModal() {
    const modal = document.getElementById("tf-ai-modal");
    if (modal) modal.classList.remove("open");
  }

  function renderAiModalBody() {
    const body = document.getElementById("tf-ai-modal-body");
    if (!body) return;
    const stats = getTreeStatsList();
    const clsName = (typeof TREE !== "undefined" && TREE.classKey) ? TREE.classKey : "";
    const ascName = (typeof TREE !== "undefined" && TREE.ascKey) ? TREE.ascKey : "";
    const skDefault = STATE.skillName || (document.getElementById("pob-calc-skill-inp")?.value || "").trim() || (window.POB2_LIVE_CALC?.active_skill?.name || "");

    let previewHtml = "";
    if (STATE.aiLoading) {
      previewHtml = `<div style="padding:20px;text-align:center;color:var(--gold-strong);background:rgba(10,9,14,0.7);border:1px solid var(--gold-border);border-radius:8px">🤖 正在结合 PoE2 1.0 机制规则、技能图鉴与当前 ${stats.length} 条已点天赋词条推导乘区公式…</div>`;
    } else if (STATE.aiResult && STATE.aiResult.error) {
      previewHtml = `<div style="padding:10px 12px;border-radius:8px;background:rgba(201,59,71,0.12);border:1px solid rgba(201,59,71,0.42);color:#FFA5AD;font-size:12.5px">⚠ ${_esc(STATE.aiResult.error)}</div>`;
    } else if (STATE.aiResult && STATE.aiResult.ok) {
      const r = STATE.aiResult;
      const ev = evaluateFormula(r.base_value || 100, r.buckets || []);
      const bksHtml = (r.buckets || []).map(b => {
        const det = ev.bucketDetails[b.id] || { mult: 1 };
        const tms = (b.terms || []).map(t =>
          `<span class="tag-pill" style="margin:2px;color:${t.kind === "tree" ? "#8CECE2" : "var(--gold-strong)"};border-color:${t.kind === "tree" ? "rgba(92,199,191,0.38)" : "var(--gold-border)"}">${t.kind === "tree" ? "🔗" : "✏️"} ${_esc(t.label)}: ${_fmtNum(t.value)}${_esc(t.unit || "%")}</span>`
        ).join("");
        return `
          <div style="padding:7px 9px;border-radius:7px;background:rgba(14,12,18,0.86);border:1px solid var(--border)">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:4px">
              <strong style="font-size:12.5px;color:var(--text)">${_esc(b.name)} <small style="color:var(--dim);font-weight:400">(${_esc(MODE_META[b.mode]?.label || b.mode)})</small></strong>
              <span class="mono-num" style="color:var(--gold-strong);font-weight:700">×${det.mult.toFixed(2)}</span>
            </div>
            <div>${tms || '<span style="font-size:11.5px;color:var(--dim)">空桶（可手动补充）</span>'}</div>
          </div>`;
      }).join("");

      const exclHtml = (r.excluded_stats || []).length
        ? `<div class="tf-excl-list">
             <strong style="color:#FFA5AD">已自动排除不适用词条（避免误算 / Double Dipping）：</strong>
             ${r.excluded_stats.map(ex => `<div>• <strong>${_esc(ex.label)}</strong>：${_esc(ex.reason)}</div>`).join("")}
           </div>`
        : "";

      previewHtml = `
        <div style="display:flex;flex-direction:column;gap:9px;padding:12px;border-radius:9px;background:rgba(16,14,22,0.92);border:1px solid var(--gold-border)">
          <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
            <div>
              <strong style="font-size:14px;color:var(--gold-strong)">${_esc(r.title)}</strong>
              <span class="tag-pill" style="margin-left:6px">${_esc(r.damage_type || "自定义")}</span>
              ${r.source === "local_rules" ? `<span class="tag-pill" style="color:#8CECE2;border-color:rgba(92,199,191,0.4)">1.0 本地规则引擎</span>` : `<span class="tag-pill" style="color:#C7DAFF;border-color:rgba(150,176,240,0.45)">云端 AI + RAG 核验</span>`}
            </div>
            <span class="mono-num" style="font-size:15px;font-weight:700;color:#FFF3D4">预估总值：${_esc(_fmtNum(ev.total))}</span>
          </div>
          ${r.notice ? `<div style="font-size:11.5px;color:#8CECE2">${_esc(r.notice)}</div>` : ""}
          <div class="tf-lib-expr">${_esc(ev.formulaExpr)} = ${_esc(_fmtNum(ev.total))}</div>
          ${r.explanation ? `<div style="font-size:12px;color:var(--muted);line-height:1.55">${_esc(r.explanation)}</div>` : ""}
          <div style="display:flex;flex-direction:column;gap:6px">${bksHtml}</div>
          ${exclHtml}
          <div style="display:flex;gap:8px;justify-content:flex-end;margin-top:4px">
            <button type="button" class="btn" onclick="PoE2TreeFormula.closeAiModal()">暂不应用</button>
            <button type="button" class="btn btn-primary" onclick="PoE2TreeFormula.applyAiInferredFormula()">✨ 一键应用到悬浮公式</button>
          </div>
        </div>`;
    }

    body.innerHTML = `
      <div style="font-size:12px;color:var(--muted);line-height:1.55">
        系统将把你当前天赋树已激活的 <strong class="mono-num" style="color:#8CECE2">${stats.length}</strong> 条词条（职业：<strong>${_esc(clsName || "未选")}${ascName ? " · " + _esc(ascName) : ""}</strong>）连同 1.0 技能数据库交由 AI 严格按 PoE2 1.0 乘区法则（无转化双吃、加算池 vs 总增、异常幅度、法杖 More、暴击期望）拆分乘区桶。
      </div>
      <div style="display:grid;grid-template-columns:1fr 1.6fr;gap:8px">
        <div>
          <label style="font-size:11.5px;color:var(--muted)">核心主技能</label>
          <input id="tf-ai-skill" value="${_attr(skDefault)}" placeholder="例如：火焰风暴 / 电球 / 闪电箭 / 裂地重击" />
        </div>
        <div>
          <label style="font-size:11.5px;color:var(--muted)">补充机制偏好（选填）</label>
          <input id="tf-ai-hint" placeholder="例如：算点燃持续总伤、含30层怒火、带大法师与曝露" />
        </div>
      </div>
      <div style="display:flex;gap:8px;align-items:center">
        <button type="button" class="btn btn-primary" id="tf-ai-run-btn" ${STATE.aiLoading ? "disabled" : ""} onclick="PoE2TreeFormula.runAiInfer()">🤖 开始 AI 推断乘区公式</button>
        <span style="font-size:11.5px;color:var(--dim)">所有天赋联动词条将直接绑定精确 stat_key，应用后点天赋即可实时重算</span>
      </div>
      ${previewHtml}`;
  }

  async function runAiInfer() {
    if (STATE.aiLoading) return;
    const skillName = (document.getElementById("tf-ai-skill")?.value || STATE.skillName || "").trim();
    const userHint = (document.getElementById("tf-ai-hint")?.value || "").trim();
    const stats = getTreeStatsList().map(s => ({
      key: s.key,
      text: s.text,
      value: s.value,
      count: s.count,
      unit: s.unit || "%",
    }));
    const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
    const modelSlug = (typeof ACTIVE_MODEL_SLUG !== "undefined" && ACTIVE_MODEL_SLUG) ? ACTIVE_MODEL_SLUG : "";

    STATE.aiLoading = true;
    STATE.aiResult = null;
    renderAiModalBody();
    try {
      const resp = await fetch("/api/pob/formulas/ai_infer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          skill_name: skillName,
          class_name: (typeof TREE !== "undefined" && TREE.classKey) ? TREE.classKey : "",
          ascendancy_name: (typeof TREE !== "undefined" && TREE.ascKey) ? TREE.ascKey : "",
          tree_stats: stats,
          current_formula_expr: ev.formulaExpr,
          user_hint: userHint,
          model_slug: modelSlug,
        }),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        STATE.aiResult = { error: data.detail || data.error || "AI 推断失败，请稍后重试" };
      } else {
        STATE.aiResult = data;
        if (data.billing && data.billing.quota && typeof applyQuotaUpdate === "function") {
          applyQuotaUpdate(data.billing.quota);
        }
      }
    } catch (err) {
      STATE.aiResult = { error: "网络请求失败：" + (err && err.message ? err.message : String(err)) };
    } finally {
      STATE.aiLoading = false;
      renderAiModalBody();
    }
  }

  function applyAiInferredFormula() {
    if (!STATE.aiResult || !STATE.aiResult.ok) return;
    const r = STATE.aiResult;
    loadFormulaObject({
      title: r.title,
      skill_name: r.skill_name,
      damage_type: r.damage_type,
      base_value: r.base_value || STATE.baseValue || 100,
      buckets: r.buckets,
      notes: r.explanation || "",
      is_public: true,
    }, { isPreset: false });
    closeAiModal();
    _toast(`已应用 AI 推断乘区公式：${r.title}`);
  }

  /* ==================== ☁️ Cloud Save & Community Library Modal ==================== */
  async function fetchCloudFormulas() {
    const q = encodeURIComponent(STATE.libSearch || "");
    const mine = STATE.libFilterScope === "mine" ? 1 : 0;
    try {
      const resp = await fetch(`/api/pob/formulas?skill=${q}&mine=${mine}&limit=50`);
      const data = await resp.json();
      if (resp.ok && data.ok) {
        if (Array.isArray(data.presets) && data.presets.length) {
          STATE.cloudPresets = data.presets;
        }
        STATE.cloudFormulas = Array.isArray(data.formulas) ? data.formulas : [];
      }
    } catch (_) {}
  }

  async function openLibraryModal(tab = "browse") {
    ensureDomMounted();
    STATE.libTab = tab === "save" ? "save" : "browse";
    const modal = document.getElementById("tf-lib-modal");
    if (modal) modal.classList.add("open");
    renderLibModalBody();
    await fetchCloudFormulas();
    renderLibModalBody();
  }

  function closeLibModal() {
    const modal = document.getElementById("tf-lib-modal");
    if (modal) modal.classList.remove("open");
  }

  function switchLibTab(tab) {
    STATE.libTab = tab;
    renderLibModalBody();
    if (tab === "browse") {
      fetchCloudFormulas().then(renderLibModalBody);
    }
  }

  function setLibScope(scope) {
    STATE.libFilterScope = scope;
    if (scope === "presets") {
      renderLibModalBody();
    } else {
      fetchCloudFormulas().then(renderLibModalBody);
    }
  }

  function onLibSearchInput(val) {
    STATE.libSearch = String(val || "");
    clearTimeout(onLibSearchInput._t);
    onLibSearchInput._t = setTimeout(() => {
      if (STATE.libFilterScope === "presets") renderLibModalBody();
      else fetchCloudFormulas().then(renderLibModalBody);
    }, 240);
  }

  function renderLibModalBody() {
    const body = document.getElementById("tf-lib-modal-body");
    if (!body) return;
    syncTermsFromTree();
    const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
    const isLogged = !!(typeof CURRENT_USER !== "undefined" && CURRENT_USER);

    const tabsHtml = `
      <div class="tf-tabs">
        <button type="button" class="tf-tab${STATE.libTab === "browse" ? " active" : ""}" onclick="PoE2TreeFormula.switchLibTab('browse')">🌐 社区公式库 & 1.0 预设</button>
        <button type="button" class="tf-tab${STATE.libTab === "save" ? " active" : ""}" onclick="PoE2TreeFormula.switchLibTab('save')">💾 保存当前公式到云端</button>
      </div>`;

    if (STATE.libTab === "save") {
      const guestBanner = !isLogged
        ? `<div style="padding:9px 12px;border-radius:8px;background:rgba(216,168,90,0.10);border:1px solid var(--gold-border);font-size:12px;color:var(--gold-strong);display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
             <span>当前未登录：你的公式已自动保存在本机浏览器，免费登录后可同步云端、分享到社区库并赋能 AI 知识库！</span>
             <button type="button" class="btn btn-primary" style="padding:4px 10px;font-size:12px" onclick="PoE2TreeFormula.closeLibModal();typeof openAuthModal==='function'&&openAuthModal('login')">立即登录 / 注册</button>
           </div>`
        : "";

      body.innerHTML = `${tabsHtml}${guestBanner}
        <div class="tf-lib-expr">实时公式预览：${_esc(ev.formulaExpr)} = ${_esc(_fmtNum(ev.total))}</div>
        <div style="display:grid;grid-template-columns:1.5fr 1fr 1fr;gap:8px">
          <div>
            <label style="font-size:11.5px;color:var(--muted)">公式标题 *</label>
            <input id="tf-save-title" maxlength="120" value="${_attr(STATE.title)}" placeholder="如：火焰风暴点燃乘区公式" />
          </div>
          <div>
            <label style="font-size:11.5px;color:var(--muted)">适用主技能</label>
            <input id="tf-save-skill" maxlength="80" value="${_attr(STATE.skillName)}" placeholder="如：火焰风暴 / 电球" />
          </div>
          <div>
            <label style="font-size:11.5px;color:var(--muted)">伤害类型</label>
            <input id="tf-save-dtype" maxlength="48" value="${_attr(STATE.damageType)}" placeholder="如：火焰/点燃、闪电击中" />
          </div>
        </div>
        <div>
          <label style="font-size:11.5px;color:var(--muted)">机制与增伤说明（公开后将被 AI 知识库收录学习）</label>
          <textarea id="tf-save-notes" rows="3" maxlength="4000" placeholder="记录你的乘区逻辑、避坑细节或 1.0 触发条件…">${_esc(STATE.notes)}</textarea>
        </div>
        <label style="display:flex;align-items:center;gap:7px;font-size:12.5px;cursor:pointer">
          <input type="checkbox" id="tf-save-public" style="width:auto" ${STATE.isPublic ? "checked" : ""} />
          <span>公开分享到「社区伤害公式库」（同步沉淀至 Hybrid RAG 帮助更多玩家与 AI 构筑师）</span>
        </label>
        <div id="tf-save-msg" style="font-size:12px;min-height:16px"></div>
        <div style="display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap">
          <button type="button" class="btn" onclick="PoE2TreeFormula.saveLocalOnly()">仅存本机浏览器</button>
          ${STATE.formulaId && isLogged ? `<button type="button" class="btn btn-gold-outline" onclick="PoE2TreeFormula.submitSaveCloud(false)">另存为新公式</button>` : ""}
          <button type="button" class="btn btn-primary" onclick="PoE2TreeFormula.submitSaveCloud(true)">${STATE.formulaId && isLogged ? "☁️ 更新云端公式" : "☁️ 保存到云端公式库"}</button>
        </div>`;
      return;
    }

    // Browse tab
    const presets = STATE.cloudPresets.length ? STATE.cloudPresets : BUILTIN_PRESETS;
    const qLow = (STATE.libSearch || "").trim().toLowerCase();
    let list = [];
    if (STATE.libFilterScope === "presets") {
      list = presets.filter(p => !qLow || `${p.title} ${p.skill_name} ${p.damage_type} ${p.notes}`.toLowerCase().includes(qLow));
    } else if (STATE.libFilterScope === "mine") {
      list = STATE.cloudFormulas;
    } else {
      list = [...STATE.cloudFormulas, ...presets.filter(p => !qLow || `${p.title} ${p.skill_name} ${p.damage_type} ${p.notes}`.toLowerCase().includes(qLow))];
    }

    const cardsHtml = list.length
      ? list.map((fm, idx) => {
          const isPreset = !!fm.is_preset;
          const evFm = evaluateFormula(fm.base_value || 100, fm.buckets || []);
          const expr = fm.formula_expr || evFm.formulaExpr;
          const keyToken = isPreset ? `preset:${fm.preset_id}` : `db:${fm.id}`;
          return `
            <div class="tf-lib-card">
              <div class="tf-lib-card-top">
                <div style="min-width:0">
                  <div class="tf-lib-card-title">${isPreset ? "★ " : ""}${_esc(fm.title)}</div>
                  <div class="tf-lib-card-meta">
                    ${fm.skill_name ? `<span class="tag-pill">${_esc(fm.skill_name)}</span>` : ""}
                    ${fm.damage_type ? `<span class="tag-pill" style="color:#8CECE2;border-color:rgba(92,199,191,0.34)">${_esc(fm.damage_type)}</span>` : ""}
                    <span>作者：${_esc(fm.author_name || "流放者")}</span>
                    <span>乘区桶：${(fm.buckets || []).length} 个</span>
                  </div>
                </div>
                <div style="display:flex;gap:5px;flex-shrink:0;align-items:center">
                  ${!isPreset ? `<button type="button" class="btn" style="padding:3px 8px;font-size:11.5px" onclick="PoE2TreeFormula.upvoteFormula(${Number(fm.id)},this)">👍 ${Number(fm.upvotes || 0)}</button>` : `<span class="tag-pill" style="color:var(--gold-strong);border-color:var(--gold-border)">1.0 官方预设</span>`}
                  <button type="button" class="btn btn-primary" style="padding:3px 10px;font-size:11.5px" onclick="PoE2TreeFormula.loadFromLibrary('${_attr(keyToken)}', ${idx})">载入计算器</button>
                  ${fm.can_delete ? `<button type="button" class="btn" style="padding:3px 7px;font-size:11px;color:#F5A3AA;border-color:rgba(201,59,71,0.45)" onclick="PoE2TreeFormula.deleteCloudFormula(${Number(fm.id)})">删除</button>` : ""}
                </div>
              </div>
              <div class="tf-lib-expr">${_esc(expr)}</div>
              ${fm.notes ? `<div class="tf-lib-notes">${_esc(fm.notes)}</div>` : ""}
            </div>`;
        }).join("")
      : `<div style="padding:26px;text-align:center;color:var(--dim);font-size:12.5px">${STATE.libFilterScope === "mine" && !isLogged ? "请先登录账号查看你保存的云端公式" : "暂无匹配的公式，试试切换筛选或自己保存一条分享给社区吧！"}</div>`;

    body.innerHTML = `${tabsHtml}
      <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap">
        <input type="text" placeholder="按技能名 / 伤害类型 / 标题筛选（如 点燃、电球、怒火）…" value="${_attr(STATE.libSearch)}" oninput="PoE2TreeFormula.onLibSearchInput(this.value)" style="flex:1;min-width:180px" />
        <button type="button" class="btn${STATE.libFilterScope === "all" ? " btn-gold-outline" : ""}" style="padding:5px 10px;font-size:12px" onclick="PoE2TreeFormula.setLibScope('all')">全部社区</button>
        <button type="button" class="btn${STATE.libFilterScope === "presets" ? " btn-gold-outline" : ""}" style="padding:5px 10px;font-size:12px" onclick="PoE2TreeFormula.setLibScope('presets')">官方 1.0 预设</button>
        <button type="button" class="btn${STATE.libFilterScope === "mine" ? " btn-gold-outline" : ""}" style="padding:5px 10px;font-size:12px" onclick="PoE2TreeFormula.setLibScope('mine')">我的公式</button>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px;max-height:54vh;overflow-y:auto">${cardsHtml}</div>`;
  }

  function saveLocalOnly() {
    const title = (document.getElementById("tf-save-title")?.value || STATE.title).trim();
    const skill = (document.getElementById("tf-save-skill")?.value || "").trim();
    const dtype = (document.getElementById("tf-save-dtype")?.value || "").trim();
    const notes = (document.getElementById("tf-save-notes")?.value || "").trim();
    const isPub = !!document.getElementById("tf-save-public")?.checked;
    if (title) STATE.title = title;
    STATE.skillName = skill;
    STATE.damageType = dtype;
    STATE.notes = notes;
    STATE.isPublic = isPub;
    saveLocalState();
    render();
    const msgEl = document.getElementById("tf-save-msg");
    if (msgEl) msgEl.innerHTML = `<span style="color:var(--ok)">✓ 已保存到本机浏览器缓存（刷新页面自动恢复）</span>`;
    _toast("已保存到本机浏览器");
  }

  async function submitSaveCloud(updateExisting) {
    const title = (document.getElementById("tf-save-title")?.value || "").trim();
    const skill = (document.getElementById("tf-save-skill")?.value || "").trim();
    const dtype = (document.getElementById("tf-save-dtype")?.value || "").trim();
    const notes = (document.getElementById("tf-save-notes")?.value || "").trim();
    const isPub = !!document.getElementById("tf-save-public")?.checked;
    const msgEl = document.getElementById("tf-save-msg");

    if (title.length < 2) {
      if (msgEl) msgEl.innerHTML = `<span style="color:var(--danger)">公式标题至少需要 2 个字符</span>`;
      return;
    }

    STATE.title = title;
    STATE.skillName = skill;
    STATE.damageType = dtype;
    STATE.notes = notes;
    STATE.isPublic = isPub;
    saveLocalState();

    syncTermsFromTree();
    const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
    if (msgEl) msgEl.innerHTML = `<span style="color:var(--gold-strong)">正在同步到云端公式库…</span>`;

    try {
      const payload = {
        id: updateExisting && STATE.formulaId ? Number(STATE.formulaId) : null,
        title,
        skill_name: skill,
        damage_type: dtype,
        base_value: STATE.baseValue,
        buckets: STATE.buckets,
        formula_expr: ev.formulaExpr,
        notes,
        is_public: isPub,
      };
      const resp = await fetch("/api/pob/formulas", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        if (msgEl) msgEl.innerHTML = `<span style="color:var(--danger)">${_esc(data.detail || "保存失败")}</span>`;
        return;
      }
      if (data.formula && data.formula.id) {
        STATE.formulaId = data.formula.id;
      }
      saveLocalState();
      render();
      if (msgEl) {
        msgEl.innerHTML = `<span style="color:var(--ok)">✓ 已${data.updated ? "更新" : "保存"}至云端${isPub ? "并分享至社区公式库" : "（仅个人可见）"}！</span>`;
      }
      _toast(data.updated ? "云端公式已更新" : "公式已保存至云端社区库！");
      await fetchCloudFormulas();
    } catch (err) {
      if (msgEl) msgEl.innerHTML = `<span style="color:var(--danger)">请求失败：${_esc(err && err.message ? err.message : String(err))}</span>`;
    }
  }

  function loadFromLibrary(keyToken) {
    if (String(keyToken).startsWith("preset:")) {
      const pid = String(keyToken).slice(7);
      const list = STATE.cloudPresets.length ? STATE.cloudPresets : BUILTIN_PRESETS;
      const hit = list.find(p => p.preset_id === pid);
      if (hit) {
        loadFormulaObject(hit, { isPreset: true });
        closeLibModal();
        _toast(`已载入官方预设：${hit.title}`);
      }
      return;
    }
    const id = Number(String(keyToken).replace(/^db:/, ""));
    const hit = STATE.cloudFormulas.find(f => Number(f.id) === id);
    if (hit) {
      loadFormulaObject(hit, { isPreset: false });
      closeLibModal();
      _toast(`已载入社区公式：${hit.title}（已自动联动你的当前天赋盘）`);
    }
  }

  async function upvoteFormula(id, btnEl) {
    try {
      const resp = await fetch(`/api/pob/formulas/${Number(id)}/upvote`, { method: "POST" });
      const data = await resp.json();
      if (resp.ok && data.ok) {
        const hit = STATE.cloudFormulas.find(f => Number(f.id) === Number(id));
        if (hit) hit.upvotes = data.upvotes;
        if (btnEl) btnEl.textContent = `👍 ${data.upvotes}`;
        _toast(data.already_upvoted ? "你已经赞过这条公式啦" : "点赞成功！");
      }
    } catch (_) {}
  }

  async function deleteCloudFormula(id) {
    if (!window.confirm("确定要删除这条云端伤害公式吗？")) return;
    try {
      const resp = await fetch(`/api/pob/formulas/${Number(id)}`, { method: "DELETE" });
      const data = await resp.json();
      if (!resp.ok || !data.ok) {
        _toast(data.detail || "删除失败", true);
        return;
      }
      if (STATE.formulaId === Number(id)) STATE.formulaId = null;
      STATE.cloudFormulas = STATE.cloudFormulas.filter(f => Number(f.id) !== Number(id));
      renderLibModalBody();
      _toast("已删除该云端公式");
    } catch (err) {
      _toast("删除失败：" + (err && err.message ? err.message : String(err)), true);
    }
  }

  /* ==================== Bootstrap ==================== */
  loadLocalState();

  function boot() {
    ensureDomMounted();
    if (STATE.open) {
      render({ recordDelta: false });
    } else {
      syncTermsFromTree();
      const ev = evaluateFormula(STATE.baseValue, STATE.buckets);
      STATE.prevTotal = ev.total;
      updateToolbarBadge(ev);
    }
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", boot, { once: true });
    } else {
      boot();
    }
  }

  const API = {
    BUILTIN_PRESETS,
    evaluateFormula,
    open,
    close,
    toggleOpen,
    toggleMinimize,
    onTreeUpdated,
    onLiveCalcUpdated,
    isStatLinked,
    setActiveBucket,
    onBaseInput,
    onSkillInput,
    syncBaseFromLiveCalc,
    applyPresetById,
    loadFormulaObject,
    addBucket,
    removeBucket,
    toggleBucket,
    onBucketName,
    setBucketMode,
    addManualTerm,
    removeTerm,
    toggleTerm,
    onTermLabel,
    onManualTermVal,
    toggleTermUnit,
    setTermRole,
    toggleStatPicker,
    closeStatPicker,
    onPickerSearch,
    addTreeStatToBucket,
    onStatDragStart,
    onTermDragStart,
    onBucketDragOver,
    onBucketDragLeave,
    onBucketDrop,
    quickAddStat,
    copyFormulaText,
    openAiInferModal,
    closeAiModal,
    runAiInfer,
    applyAiInferredFormula,
    openLibraryModal,
    closeLibModal,
    switchLibTab,
    setLibScope,
    onLibSearchInput,
    saveLocalOnly,
    submitSaveCloud,
    loadFromLibrary,
    upvoteFormula,
    deleteCloudFormula,
    getAiContextPayload,
    getAiPromptBlock,
  };

  if (typeof window !== "undefined") {
    window.PoE2TreeFormula = API;
  }
  if (typeof module !== "undefined" && module.exports) {
    module.exports = API;
  }
})();
