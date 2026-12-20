/* ==================== 天赋规划器：加点 / 点数 / 搜索 / 图集渲染 ==================== */
const TREE = {
  loaded: false,
  loading: false,
  nodes: {},
  list: [],
  edges: [],
  adj: new Map(),
  classStarts: {},
  classGroups: [],
  ascStarts: {},
  points: { total: 123, asc: 8 },
  groupCenters: {},
  // viewport: screen = world * scale + offset
  scale: 0.02,
  ox: 0,
  oy: 0,
  drag: false,
  dragMoved: false,
  lastX: 0,
  lastY: 0,
  hoverId: null,
  selectedId: null,
  classKey: "",
  startId: "",
  ascKey: "",
  ascStartId: "",
  alloc: new Set(),
  ascAlloc: new Set(),
  canAlloc: new Set(),
  variantChoices: {},
  searchQ: "",
  searchHits: new Set(),
  searchList: [],
  previewNodes: new Set(),
  previewEdges: new Set(),
  previewCost: 0,
  previewOk: true,
  anointId: "",
  aiNodes: new Set(),
  aiEdges: new Set(),
  aiLegs: [],
  aiCost: 0,
  aiStart: "",
  atlas: null,
  imgIcons: null,
  imgFrames: null,
  iconsReady: false,
  sideOpen: true,
  raf: 0,
  buildKey: "p2f.tree.build.v1",
  spriteZoom: 0.05,
  labelZoom: 0.16,
};

function treeEl(id) { return document.getElementById(id); }
function treeEdgeKey(a, b) { return a < b ? a + "|" + b : b + "|" + a; }

/* ---------- 数据加载 ---------- */
async function ensureTreeLoaded() {
  if (TREE.loaded) { resizeTreeCanvas(); requestTreeRender(); return; }
  if (TREE.loading) return;
  TREE.loading = true;
  const bar = treeEl("tree-status-bar");
  if (bar) bar.innerHTML = `<span>正在加载天赋图集与 5,000+ 节点…</span>`;
  try {
    const [graph, atlas] = await Promise.all([
      fetch("/api/passive_graph").then(r => r.json()),
      fetch("/api/passive_atlas").then(r => r.json()).catch(() => null),
    ]);
    TREE.nodes = graph.nodes || {};
    TREE.baseNodes = TREE.nodes;
    TREE.list = Object.values(TREE.nodes);
    TREE.edges = graph.edges || [];
    TREE.classStarts = graph.class_starts || {};
    TREE.classGroups = (graph.class_groups || []).filter(g => g.start && TREE.nodes[g.start]);
    TREE.ascStarts = graph.ascendancy_starts || {};
    TREE.points = {
      total: (graph.points && graph.points.total) || 123,
      asc: (graph.points && graph.points.ascendancy) || 8,
    };
    TREE.groupCenters = graph.group_centers || {};
    TREE.adj = new Map();
    for (const n of TREE.list) TREE.adj.set(n.id, []);
    for (const pair of TREE.edges) {
      const a = pair[0], b = pair[1];
      if (TREE.adj.has(a) && TREE.adj.has(b)) { TREE.adj.get(a).push(b); TREE.adj.get(b).push(a); }
    }
    if (atlas) loadTreeAtlas(atlas);
    TREE.loaded = true;
    TREE.loading = false;
    const boxEl = treeEl("tree-canvas-box");
    TREE.sideOpen = !!(boxEl && boxEl.clientWidth >= 720);
    buildTreeClassSelect();
    initTreeEvents();
    resizeTreeCanvas();
    if (!restoreTreeBuild()) {
      const preferred = TREE.classGroups.find(g => g.names.includes("魔巫")) || TREE.classGroups[0];
      if (preferred) setTreeClass(preferred.start, false, preferred.names[0]);
    }
    resetTreeView();
    renderTreeHud();
    renderTreeSide();
    updateTreeStatusBar();
    requestTreeRender();
    if (window.PoE2TreeFormula && typeof window.PoE2TreeFormula.onTreeUpdated === "function") {
      window.PoE2TreeFormula.onTreeUpdated({ recordDelta: false });
    }
  } catch (err) {
    TREE.loading = false;
    if (bar) bar.innerHTML = `<span style="color:var(--danger)">天赋树加载失败：${escHtml(err && err.message ? err.message : String(err))}</span>`;
  }
}

function loadTreeAtlas(atlas) {
  TREE.atlas = atlas;
  const images = atlas.images || {};
  TREE.imgIcons = new Image();
  TREE.imgFrames = new Image();
  let pending = 2;
  const done = () => { if (--pending <= 0) { TREE.iconsReady = true; requestTreeRender(); } };
  const track = (img, src) => {
    img.onload = done;
    img.onerror = done;
    img.src = src;
    if (img.complete && (img.naturalWidth || img.width)) done();
  };
  track(TREE.imgIcons, images.icons || "");
  track(TREE.imgFrames, images.frames || "");
}

function buildTreeClassSelect() {
  const sel = treeEl("tree-class-sel");
  if (!sel) return;
  sel.innerHTML = TREE.classGroups.map(g => {
    const label = g.names.filter(Boolean).join(" / ") || ("起点 " + g.start);
    return `<option value="${escAttr(g.names[0])}">${escHtml(label)}</option>`;
  }).join("");
}

const _TREE_CLASS_ALIAS = { "野蛮人": "战士", "圣堂武僧": "德鲁伊", "武僧": "行者" };
function _normTreeClassName(name) {
  const s = (name || "").trim();
  return _TREE_CLASS_ALIAS[s] || s;
}

function treeGroup(startId, name, asc) {
  const normName = _normTreeClassName(name);
  const candidates = TREE.classGroups.filter(g => !startId || g.start === String(startId));
  // 旧存档只记录共同起点和组合名称；优先用升华还原职业。
  return candidates.find(g => asc && g.ascendancies.some(a => a.name === asc)) ||
    candidates.find(g => g.names.includes(normName)) ||
    TREE.classGroups.find(g => asc && g.ascendancies.some(a => a.name === asc)) ||
    TREE.classGroups.find(g => g.names.includes(normName)) ||
    (startId && candidates[0]) || TREE.classGroups[0];
}

function treeApplyOverrides(group, asc) {
  const nodes = {...TREE.baseNodes};
  const parent = asc && nodes[asc.start]?.asc;
  if (parent && parent !== asc.name) {
    for (const n of Object.values(nodes)) {
      if (n.asc === parent) nodes[n.id] = {...n, asc: asc.name};
    }
  }
  for (const [id, variant] of Object.entries({...group.overrides, ...asc?.overrides})) {
    if (nodes[id]) nodes[id] = {...nodes[id], n: variant.name, s: variant.stats, i: variant.icon_index};
  }
  nodes[group.start] = {...nodes[group.start], n: group.names[0]};
  if (asc) nodes[asc.start] = {...nodes[asc.start], n: asc.name};
  TREE.nodes = nodes;
  TREE.list = Object.values(nodes);
}

function updateTreeAscFocusBtn() {
  const btn = treeEl("tree-focus-asc-btn");
  if (!btn) return;
  const active = !!(TREE.ascKey && TREE.ascStartId && TREE.nodes[TREE.ascStartId]);
  btn.disabled = !active;
  btn.classList.toggle("btn-gold-outline", active);
  btn.textContent = active ? `聚焦升华·${TREE.ascKey.slice(0, 4)}` : "聚焦升华";
  btn.title = active ? `快速聚焦「${TREE.ascKey}」升华树（不清空已加点）` : "请先选择一个升华职业";
}

function buildTreeAscSelect() {
  const sel = treeEl("tree-asc-sel");
  if (!sel) return;
  const group = treeGroup(TREE.startId, TREE.classKey);
  const asc = (group && group.ascendancies) || [];
  sel.innerHTML = `<option value="">未选择升华</option>` + asc
    .filter(a => a.start && TREE.nodes[a.start])
    .map(a => `<option value="${escAttr(a.name)}">${escHtml(a.name)}</option>`)
    .join("");
  sel.value = TREE.ascKey || "";
  updateTreeAscFocusBtn();
}

function setTreeClass(startId, notify, name, asc) {
  const group = treeGroup(startId, name, asc);
  if (!group) return;
  startId = group.start;
  treeApplyOverrides(group);
  const hadPoints = treeSpent("main") > 0 || treeSpent("asc") > 0;
  TREE.startId = startId;
  TREE.classKey = group.names[0] || "";
  TREE.alloc = new Set([startId]);
  TREE.ascKey = "";
  TREE.ascStartId = "";
  TREE.ascAlloc = new Set();
  TREE.variantChoices = {};
  TREE.anointId = "";
  TREE.selectedId = null;
  TREE.hoverId = null;
  TREE.previewNodes = new Set();
  TREE.previewEdges = new Set();
  TREE.searchHits = new Set();
  TREE.searchList = [];
  TREE.searchQ = "";
  treeHideTip();
  if (typeof POB_PREV_CALC !== "undefined") POB_PREV_CALC = null;
  const input = treeEl("tree-search-input");
  if (input) input.value = "";
  buildTreeAscSelect();
  const sel = treeEl("tree-class-sel");
  if (sel) sel.value = TREE.classKey;
  if (notify && hadPoints) treeToast("已切换职业，加点已重置");
  treeOnBuildChanged(true);
}

function onTreeClassChange() {
  const sel = treeEl("tree-class-sel");
  if (!sel) return;
  setTreeClass(TREE.classStarts[sel.value], true, sel.value);
  focusTreeClass();
}

function setTreeAsc(name, silent) {
  const group = treeGroup(TREE.startId, TREE.classKey);
  const list = (group && group.ascendancies) || [];
  const item = list.find(a => a.name === name && a.start && TREE.nodes[a.start]);
  const nextKey = item ? item.name : "";
  TREE.hoverId = null;
  treeHideTip();
  // 重复点选当前已选升华时保留已加升华点，仅重新聚焦升华树
  if (nextKey && nextKey === TREE.ascKey && TREE.ascStartId) {
    updateTreeAscFocusBtn();
    if (!silent) focusTreeAscendancy();
    return;
  }
  if (group) treeApplyOverrides(group, item);
  TREE.ascKey = nextKey;
  TREE.ascStartId = item ? item.start : "";
  TREE.ascAlloc = new Set();
  TREE.variantChoices = {};
  if (TREE.ascStartId) TREE.ascAlloc.add(TREE.ascStartId);
  TREE.selectedId = null;
  TREE.previewNodes = new Set();
  TREE.previewEdges = new Set();
  const sel = treeEl("tree-asc-sel");
  if (sel) sel.value = TREE.ascKey;
  updateTreeAscFocusBtn();
  if (!silent) {
    treeOnBuildChanged(true);
    if (TREE.ascStartId) focusTreeAscendancy();
    else focusTreeClass();
  }
}

function onTreeAscChange() {
  const sel = treeEl("tree-asc-sel");
  setTreeAsc(sel ? sel.value : "", false);
}

/* ---------- 状态查询 ---------- */
function treeBonusMainPoints() {
  let bonus = 0;
  for (const id of TREE.ascAlloc) {
    const gp = TREE.nodes[id]?.gp || 0;
    if (gp > 0) bonus += gp;
  }
  return bonus;
}
function treeTotalPoints(pool) {
  return pool === "asc" ? TREE.points.asc : (TREE.points.total + treeBonusMainPoints());
}
function treeSpent(pool) {
  const set = treeAllocSet(pool);
  const start = pool === "asc" ? TREE.ascStartId : TREE.startId;
  let spent = 0;
  for (const id of set) {
    if (id === start) continue;
    if (TREE.nodes[id]?.free) continue;
    spent += 1;
  }
  return spent;
}
function treeRemaining(pool) {
  return treeTotalPoints(pool) - treeSpent(pool);
}
function treeAllocSet(pool) { return pool === "asc" ? TREE.ascAlloc : TREE.alloc; }
function treeSamePool(n, pool) {
  if (!n) return false;
  return pool === "asc" ? !!TREE.ascKey && n.asc === TREE.ascKey : !n.asc;
}
function treeVisible(n) {
  if (!n) return false;
  if (n.asc && n.asc !== TREE.ascKey) return false;
  // 神谕者「未见之道」197 个隐藏主树天赋：仅在选中神谕者且点亮 5571 未见之道 后显现
  if (n.ua) {
    if (TREE.ascKey !== n.ua) return false;
    if (n.un && n.un.length && !n.un.every(reqId => TREE.ascAlloc.has(reqId))) return false;
  }
  // 万兵之主「战争教训」(635) 3×4 重叠分支节点：仅显示当前所选分支的 4 个节点，未选前仅显示 4 个占位节点
  if (n.vp) {
    return !!(TREE.variantChoices[n.vp] && TREE.variantChoices[n.vp] === n.ve);
  }
  if (n.vph) {
    return !TREE.variantChoices[n.vph];
  }
  return true;
}
function treeIsAllocated(id) { return TREE.alloc.has(id) || TREE.ascAlloc.has(id); }
function treeNodePool(n) { return n && n.asc ? "asc" : "main"; }

/* 可穿行：职业起点/升华起点只作起点，不当路径中间点；未解锁/占位节点不可穿行 */
function treeCanEnter(n, pool) {
  if (!n || !treeVisible(n)) return false;
  if (n.vph) return false;
  if (n.t === "职业起点" || n.t === "升华起点") return false;
  if (pool === "main") return !n.asc;
  return !!TREE.ascKey && n.asc === TREE.ascKey;
}

/* ---------- 路径与加点 ---------- */
function treeFindPath(pool, targetId) {
  const set = treeAllocSet(pool);
  if (set.has(targetId)) return [targetId];
  const target = TREE.nodes[targetId];
  if (!target || !treeCanEnter(target, pool)) return null;
  const prev = new Map();
  const queue = [];
  for (const id of set) {
    if (!treeSamePool(TREE.nodes[id], pool)) continue;
    prev.set(id, null);
    queue.push(id);
  }
  for (let head = 0; head < queue.length; head++) {
    const cur = queue[head];
    for (const nb of TREE.adj.get(cur) || []) {
      if (prev.has(nb)) continue;
      const node = TREE.nodes[nb];
      if (!node || !treeCanEnter(node, pool)) continue;
      prev.set(nb, cur);
      if (nb === targetId) {
        const path = [];
        let step = nb;
        while (step !== null && step !== undefined) { path.push(step); step = prev.get(step); }
        return path.reverse();
      }
      queue.push(nb);
    }
  }
  return null;
}

function treePruneOrphans(pool) {
  const set = treeAllocSet(pool);
  const start = pool === "asc" ? TREE.ascStartId : TREE.startId;
  if (!start || !TREE.nodes[start]) { set.clear(); return; }
  // 先移除已隐藏/失效节点（如取消神谕者「未见之道」后的 197 个隐藏节点，或切换「战争教训」分支后的旧分支节点）
  for (const id of [...set]) {
    if (id !== start && !treeVisible(TREE.nodes[id])) set.delete(id);
  }
  const reach = new Set([start]);
  const stack = [start];
  while (stack.length) {
    const cur = stack.pop();
    for (const nb of TREE.adj.get(cur) || []) {
      if (!set.has(nb) || reach.has(nb)) continue;
      const nbNode = TREE.nodes[nb];
      if (!treeSamePool(nbNode, pool) || !treeVisible(nbNode)) continue;
      reach.add(nb);
      stack.push(nb);
    }
  }
  for (const id of [...set]) {
    if (id !== start && !reach.has(id)) {
      set.delete(id);
      if (TREE.variantChoices[id]) delete TREE.variantChoices[id];
    }
  }
}

function treeRecomputeCanAlloc() {
  const result = new Set();
  for (const pool of ["main", "asc"]) {
    if (pool === "asc" && !TREE.ascKey) continue;
    const set = treeAllocSet(pool);
    for (const id of set) {
      for (const nb of TREE.adj.get(id) || []) {
        if (set.has(nb)) continue;
        const n = TREE.nodes[nb];
        if (!n || !treeCanEnter(n, pool)) continue;
        result.add(nb);
      }
    }
  }
  TREE.canAlloc = result;
}

function setTreeNodeVariant(nodeId, effectId) {
  const n = TREE.nodes[nodeId];
  if (!n || !n.vr || !n.vr.length) return;
  const chosen = n.vr.find(v => String(v.effect) === String(effectId));
  if (!chosen) return;
  TREE.variantChoices[nodeId] = String(chosen.effect);
  // 若有子分支节点依附此多选大点（如 万兵之主 战争教训 635），切换分支后自动清理旧分支节点
  for (const id of [...TREE.ascAlloc]) {
    const cn = TREE.nodes[id];
    if (cn && cn.vp === nodeId && cn.ve !== String(chosen.effect)) {
      TREE.ascAlloc.delete(id);
    }
  }
  treeOnBuildChanged(true);
  treeToast(`已选择「${n.n}」分支：${chosen.label}`);
}

function treeClickNode(id) {
  const n = TREE.nodes[id];
  if (!n) return;
  TREE.selectedId = id;
  // 占位分支节点（如 万兵之主 战争教训 尚未选定军团前的 4 个占位节点）
  if (n.vph) {
    const parentNode = TREE.nodes[n.vph];
    TREE.selectedId = n.vph;
    if (!TREE.sideOpen) TREE.sideOpen = true;
    treeToast(`请先点击「${parentNode ? parentNode.n : "前置多选节点"}」并在右侧选择 1 个分支，即可揭露对应天赋`);
    renderTreeSide();
    requestTreeRender();
    return;
  }
  // 涂油专属/特殊机制节点：没有连线，靠涂油而不是天赋点获得；点一下直接标记/取消涂油
  if (n.sp) {
    TREE.previewNodes = new Set();
    TREE.previewEdges = new Set();
    if (n.a) { toggleTreeAnoint(id); return; }
    treeToast("特殊机制节点：不能用天赋点直接点亮");
    renderTreeSide();
    requestTreeRender();
    return;
  }
  const pool = treeNodePool(n);
  if (pool === "asc") {
    if (!TREE.ascKey) { treeToast("先在左上角选一个升华职业，再点升华天赋", true); renderTreeSide(); return; }
    if (n.asc !== TREE.ascKey) { renderTreeSide(); return; }
  }
  if (id === TREE.startId || id === TREE.ascStartId) {
    treeToast("职业起点是免费节点，不能取消");
    renderTreeSide();
    requestTreeRender();
    return;
  }
  const set = treeAllocSet(pool);
  if (set.has(id)) {
    set.delete(id);
    if (TREE.variantChoices[id]) delete TREE.variantChoices[id];
    treePruneOrphans(pool);
    treeOnBuildChanged(true);
    treeToast("已移除该节点（连带移除其后的节点）");
    return;
  }
  // 互斥多选子节点（如 万兵之主「战斗传统」下卡鲁/瓦尔/马拉克斯三选一）：先退掉同父节点的旧选项
  let swappedSibling = false;
  if (n.mco && n.mcp) {
    for (const sibId of [...set]) {
      const sn = TREE.nodes[sibId];
      if (sn && sn.mcp === n.mcp && sibId !== id) {
        set.delete(sibId);
        swappedSibling = true;
      }
    }
  }
  const path = treeFindPath(pool, id);
  if (!path) {
    treeToast("这个节点与当前加点不连通", true);
    renderTreeSide();
    requestTreeRender();
    return;
  }
  const newIds = path.filter(x => !set.has(x));
  const paidCost = newIds.filter(x => !TREE.nodes[x]?.free).length;
  const remaining = treeRemaining(pool);
  if (paidCost > remaining) {
    treeToast(`点数不足：这条路径还需要 ${paidCost} 点，当前只剩 ${remaining} 点`, true);
    TREE.previewNodes = new Set(newIds);
    TREE.previewEdges = new Set();
    for (let i = 1; i < path.length; i++) TREE.previewEdges.add(treeEdgeKey(path[i - 1], path[i]));
    TREE.previewCost = paidCost;
    renderTreeSide();
    requestTreeRender();
    return;
  }
  newIds.forEach(x => {
    set.add(x);
    const xn = TREE.nodes[x];
    if (xn && xn.vr && xn.vr.length && !TREE.variantChoices[x]) {
      TREE.variantChoices[x] = String(xn.vr[0].effect);
    }
  });
  TREE.previewNodes = new Set();
  TREE.previewEdges = new Set();
  if (n.vr && n.vr.length) {
    if (!TREE.sideOpen) TREE.sideOpen = true;
    const activeV = n.vr.find(v => String(v.effect) === String(TREE.variantChoices[id])) || n.vr[0];
    treeToast(`已点亮多选升华「${n.n}」（当前：${activeV.label}，可在右侧面板切换分支）`);
  } else if (id === "5571" && TREE.ascKey === "神谕者") {
    treeToast("已点亮「未见之道」：主天赋树已显现 176 个神谕者隐藏天赋！");
  } else if (swappedSibling) {
    treeToast(`已切换互斥升华分支为「${n.n}」`);
  } else if (n.free && paidCost === 0) {
    treeToast(`已免费激活「${n.n}」（不消耗升华点）`);
  }
  treeOnBuildChanged(true);
}

function treeRecomputePreview(id) {
  TREE.previewNodes = new Set();
  TREE.previewEdges = new Set();
  TREE.previewCost = 0;
  TREE.previewOk = true;
  const n = TREE.nodes[id];
  if (!n || !treeVisible(n) || n.vph) return;
  const pool = treeNodePool(n);
  if (pool === "asc" && !TREE.ascKey) return;
  const set = treeAllocSet(pool);
  if (set.has(id)) return;
  const path = treeFindPath(pool, id);
  if (!path) { TREE.previewOk = false; return; }
  const fresh = path.filter(x => !set.has(x));
  TREE.previewNodes = new Set(fresh);
  for (let i = 1; i < path.length; i++) TREE.previewEdges.add(treeEdgeKey(path[i - 1], path[i]));
  TREE.previewCost = fresh.filter(x => !TREE.nodes[x]?.free).length;
}

function clearTreeAlloc() {
  if (treeSpent("main") + treeSpent("asc") === 0 && !TREE.anointId && TREE.ascAlloc.size <= (TREE.ascStartId ? 1 : 0)) {
    treeToast("当前没有已加点的节点");
    return;
  }
  TREE.alloc = new Set(TREE.startId ? [TREE.startId] : []);
  TREE.ascAlloc = new Set(TREE.ascStartId ? [TREE.ascStartId] : []);
  TREE.variantChoices = {};
  TREE.anointId = "";
  TREE.selectedId = null;
  TREE.hoverId = null;
  treeHideTip();
  treeOnBuildChanged(true);
  treeToast("已清空加点");
}

function treeOnBuildChanged(immediateCalc = false) {
  treePruneOrphans("asc");
  treePruneOrphans("main");
  treeRecomputeCanAlloc();
  saveTreeBuild();
  renderTreeHud();
  renderTreeSide();
  updateTreeStatusBar();
  updateTreeAscFocusBtn();
  requestTreeRender();
  if (typeof renderPobWorkbenchSidebar === "function") renderPobWorkbenchSidebar();
  if (typeof schedulePobLiveCalc === "function") schedulePobLiveCalc(immediateCalc);
  if (window.PoE2TreeFormula && typeof window.PoE2TreeFormula.onTreeUpdated === "function") {
    window.PoE2TreeFormula.onTreeUpdated({ recordDelta: true });
  }
}

/* ---------- 视图变换 ---------- */
function treeBoxSize() {
  const box = treeEl("tree-canvas-box");
  return { w: (box && box.clientWidth) || 600, h: (box && box.clientHeight) || 500 };
}
// 规划面板展开时会盖住右侧，取景要按“没被盖住”的那块算，树才不会被压到面板底下
function treeFitSize() {
  const { w, h } = treeBoxSize();
  const pad = TREE.sideOpen && w >= 700 ? Math.min(316, Math.max(240, w - 360)) : 0;
  return { w: Math.max(220, w - pad), h };
}
function treeToScreen(x, y) { return [x * TREE.scale + TREE.ox, y * TREE.scale + TREE.oy]; }
function treeToWorld(sx, sy) { return [(sx - TREE.ox) / TREE.scale, (sy - TREE.oy) / TREE.scale]; }

function resizeTreeCanvas() {
  const box = treeEl("tree-canvas-box");
  const cv = treeEl("tree-canvas");
  if (!box || !cv) return;
  const dpr = window.devicePixelRatio || 1;
  const w = box.clientWidth || 600;
  const h = box.clientHeight || 500;
  cv.width = Math.round(w * dpr);
  cv.height = Math.round(h * dpr);
}

function resetTreeView() {
  if (!TREE.loaded) return;
  const { w, h } = treeFitSize();
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const n of TREE.list) {
    if (n.asc || !treeVisible(n)) continue;
    if (n.x < minX) minX = n.x;
    if (n.x > maxX) maxX = n.x;
    if (n.y < minY) minY = n.y;
    if (n.y > maxY) maxY = n.y;
  }
  if (!isFinite(minX)) return;
  const pad = 44;
  TREE.scale = Math.max(0.004, Math.min(0.5, Math.min((w - pad) / Math.max(1, maxX - minX), (h - pad) / Math.max(1, maxY - minY))));
  TREE.ox = w / 2 - ((minX + maxX) / 2) * TREE.scale;
  TREE.oy = h / 2 - ((minY + maxY) / 2) * TREE.scale;
  requestTreeRender();
}

function treeCenterOn(x, y, scale) {
  const { w, h } = treeFitSize();
  if (scale) TREE.scale = Math.max(0.004, Math.min(0.9, scale));
  TREE.ox = w / 2 - x * TREE.scale;
  TREE.oy = h / 2 - y * TREE.scale;
  requestTreeRender();
}

function focusTreeClass() {
  const n = TREE.nodes[TREE.startId];
  if (!n) return;
  treeCenterOn(n.x, n.y, Math.max(TREE.scale, 0.22));
}

function focusTreeAscendancy() {
  if (!TREE.ascKey) return;
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const n of TREE.list) {
    if (n.asc !== TREE.ascKey) continue;
    if (n.x < minX) minX = n.x;
    if (n.x > maxX) maxX = n.x;
    if (n.y < minY) minY = n.y;
    if (n.y > maxY) maxY = n.y;
  }
  if (!isFinite(minX)) return;
  const { w, h } = treeFitSize();
  const pad = 120;
  const scale = Math.max(0.05, Math.min(0.4, Math.min((w - pad) / Math.max(1, maxX - minX), (h - pad) / Math.max(1, maxY - minY))));
  treeCenterOn((minX + maxX) / 2, (minY + maxY) / 2, scale);
}

function zoomTree(factor, anchorX, anchorY) {
  const { w, h } = treeBoxSize();
  const ax = anchorX === undefined ? w / 2 : anchorX;
  const ay = anchorY === undefined ? h / 2 : anchorY;
  const next = Math.max(0.004, Math.min(0.9, TREE.scale * factor));
  TREE.ox = ax - ((ax - TREE.ox) / TREE.scale) * next;
  TREE.oy = ay - ((ay - TREE.oy) / TREE.scale) * next;
  TREE.scale = next;
  requestTreeRender();
}

function treeFocusNodes(ids) {
  const pts = ids.map(id => TREE.nodes[id]).filter(Boolean);
  if (!pts.length) return;
  const { w, h } = treeFitSize();
  let minX = Infinity, maxX = -Infinity, minY = Infinity, maxY = -Infinity;
  for (const n of pts) {
    if (n.x < minX) minX = n.x;
    if (n.x > maxX) maxX = n.x;
    if (n.y < minY) minY = n.y;
    if (n.y > maxY) maxY = n.y;
  }
  const spanX = Math.max(1800, maxX - minX + 1200);
  const spanY = Math.max(1800, maxY - minY + 1200);
  TREE.scale = Math.max(0.02, Math.min(0.24, Math.min(w / spanX, h / spanY)));
  TREE.ox = w / 2 - ((minX + maxX) / 2) * TREE.scale;
  TREE.oy = h / 2 - ((minY + maxY) / 2) * TREE.scale;
  requestTreeRender();
}

/* ---------- 渲染 ---------- */
function requestTreeRender() {
  if (TREE.raf) return;
  TREE.raf = requestAnimationFrame(() => { TREE.raf = 0; renderTree(); });
}

function treeKind(n) {
  if (n.kb || n.t === "基石天赋") return "keystone";
  if (n.nb || n.t === "核心天赋") return "notable";
  if (n.jb || n.t === "珠宝插槽") return "jewel";
  if (n.t === "职业起点" || n.t === "升华起点") return "start";
  return "normal";
}
function treeIconRadius(n) {
  switch (treeKind(n)) {
    case "keystone": return 69;
    case "notable":
    case "jewel": return 49;
    case "start": return 62;
    default: return 34;
  }
}
function treeFrameRadius(n) {
  switch (treeKind(n)) {
    case "keystone": return 109;
    case "notable":
    case "jewel":
    case "start": return 76;
    default: return 51;
  }
}
function treeDotRadius(n) {
  switch (treeKind(n)) {
    case "keystone": return 2.8;
    case "start": return 3.2;
    case "notable":
    case "jewel": return 1.9;
    default: return 1.2;
  }
}

function treeIconRect(n) {
  const atlas = TREE.atlas;
  if (!atlas || !atlas.icons) return null;
  const ic = atlas.icons[n.i];
  if (!ic) return null;
  const kind = treeKind(n);
  if (kind === "keystone") return ic.k || ic.t || ic.n || null;
  if (kind === "notable") return ic.t || ic.n || null;
  return ic.n || ic.t || ic.k || null;
}

function treeFrameRect(n, allocated, canAlloc) {
  const frames = (TREE.atlas && TREE.atlas.frames) || null;
  if (!frames) return null;
  const key = allocated ? "Allocated" : (canAlloc ? "CanAllocate" : "Unallocated");
  const kind = treeKind(n);
  let name;
  if (n.ua) {
    name = (kind === "notable" || kind === "keystone" ? "OracleFrameNotable" : "OracleFrame") + key;
    if (frames[name]) return frames[name];
  }
  if (n.asc && (n.mcv || n.mc)) {
    const mcName = "AscendancyFrameMultichoice" + key;
    if (frames[mcName]) return frames[mcName];
  }
  switch (kind) {
    case "start": name = n.t === "升华起点" ? "AscendancyStartNode" : "PSSkillFrameActive"; break;
    case "keystone": name = "KeystoneFrame" + key; break;
    case "notable": name = (n.asc ? "AscendancyFrameNotable" : "NotableFrame") + key; break;
    case "jewel": name = "JewelFrame" + key; break;
    default: name = n.asc ? "AscendancyFrameNormal" + key
      : (allocated ? "PSSkillFrameActive" : (canAlloc ? "PSSkillFrameHighlighted" : "PSSkillFrame"));
  }
  return frames[name] || null;
}

function treeEdgeColorSet() {
  return {
    base: new Path2D(),
    alloc: new Path2D(),
    preview: new Path2D(),
    ai: new Path2D(),
  };
}

function treeAddEdge(path, a, b) {
  const x1 = a.x * TREE.scale + TREE.ox, y1 = a.y * TREE.scale + TREE.oy;
  const x2 = b.x * TREE.scale + TREE.ox, y2 = b.y * TREE.scale + TREE.oy;
  const gid = a.g;
  if (gid && gid === b.g && a.o === b.o) {
    const c = TREE.groupCenters[gid];
    if (c) {
      const cx = c[0] * TREE.scale + TREE.ox;
      const cy = c[1] * TREE.scale + TREE.oy;
      const r = Math.hypot(x1 - cx, y1 - cy);
      if (r > 2) {
        const a1 = Math.atan2(y1 - cy, x1 - cx);
        const a2 = Math.atan2(y2 - cy, x2 - cx);
        let delta = a2 - a1;
        while (delta > Math.PI) delta -= Math.PI * 2;
        while (delta < -Math.PI) delta += Math.PI * 2;
        path.moveTo(x1, y1);
        path.arc(cx, cy, r, a1, a1 + delta, delta < 0);
        return;
      }
    }
  }
  path.moveTo(x1, y1);
  path.lineTo(x2, y2);
}

function renderTree() {
  const cv = treeEl("tree-canvas");
  const box = treeEl("tree-canvas-box");
  if (!cv || !box || !TREE.loaded) return;
  const ctx = cv.getContext("2d");
  const dpr = window.devicePixelRatio || 1;
  const w = box.clientWidth || 600;
  const h = box.clientHeight || 500;
  if (cv.width !== Math.round(w * dpr) || cv.height !== Math.round(h * dpr)) resizeTreeCanvas();
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  const margin = 40;
  const inView = (x, y) => x > -margin && x < w + margin && y > -margin && y < h + margin;
  const searching = !!TREE.searchQ;
  // 缩略图：核心/基石/珠宝槽/起点始终画图集图标（约 1,000 个，能撑住 60fps）；
  // 放大到一定比例后再把所有小天赋也换成图标（此时视野里没几个，成本可控）
  const spriteAll = TREE.iconsReady && TREE.scale >= TREE.spriteZoom;

  /* 1. 连线：底图 → 已加点 → 预览路径 → AI 路线 */
  const paths = treeEdgeColorSet();
  for (const pair of TREE.edges) {
    const a = TREE.nodes[pair[0]];
    const b = TREE.nodes[pair[1]];
    if (!a || !b) continue;
    if ((a.asc || "") !== (b.asc || "")) continue;
    if (!treeVisible(a) || !treeVisible(b)) continue;
    const ax = a.x * TREE.scale + TREE.ox, ay = a.y * TREE.scale + TREE.oy;
    const bx = b.x * TREE.scale + TREE.ox, by = b.y * TREE.scale + TREE.oy;
    if (!inView(ax, ay) && !inView(bx, by)) continue;
    const key = treeEdgeKey(a.id, b.id);
    if (TREE.aiEdges.has(key)) treeAddEdge(paths.ai, a, b);
    else if (TREE.previewEdges.has(key)) treeAddEdge(paths.preview, a, b);
    else if (TREE.alloc.has(a.id) && TREE.alloc.has(b.id)) treeAddEdge(paths.alloc, a, b);
    else if (TREE.ascAlloc.has(a.id) && TREE.ascAlloc.has(b.id)) treeAddEdge(paths.alloc, a, b);
    else treeAddEdge(paths.base, a, b);
  }
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  ctx.globalAlpha = 1;
  ctx.lineWidth = Math.max(0.8, Math.min(1.8, 90 * TREE.scale));
  ctx.strokeStyle = "rgba(104, 116, 143, 0.62)";
  ctx.stroke(paths.base);
  ctx.lineWidth = Math.max(1.4, Math.min(4, 150 * TREE.scale));
  ctx.strokeStyle = "#b8873f";
  ctx.stroke(paths.alloc);
  ctx.save();
  ctx.lineWidth = Math.max(2, Math.min(5, 190 * TREE.scale));
  ctx.strokeStyle = "#fb923c";
  ctx.shadowColor = "rgba(251, 146, 60, 0.7)";
  ctx.shadowBlur = 8;
  ctx.stroke(paths.preview);
  ctx.strokeStyle = "#f0bd63";
  ctx.shadowColor = "rgba(240, 189, 99, 0.75)";
  ctx.stroke(paths.ai);
  ctx.restore();

  /* 2. 节点 */
  const labels = [];
  const nodeCircles = [];
  for (const n of TREE.list) {
    if (!treeVisible(n)) continue;
    const sx = n.x * TREE.scale + TREE.ox;
    const sy = n.y * TREE.scale + TREE.oy;
    if (!inView(sx, sy)) continue;

    const allocated = treeIsAllocated(n.id);
    const canAlloc = !allocated && TREE.canAlloc.has(n.id);
    const isStart = n.id === TREE.startId || n.id === TREE.ascStartId;
    const hit = TREE.hoverId === n.id;
    const selected = TREE.selectedId === n.id;
    const onPreview = TREE.previewNodes.has(n.id);
    const onAi = TREE.aiNodes.has(n.id) && !allocated;
    const isSearchHit = searching && TREE.searchHits.has(n.id);
    const anointed = TREE.anointId === n.id;

    let alpha = 1;
    if (searching && !isSearchHit) alpha = 0.22;
    else if (n.vph) alpha = 0.65;

    ctx.globalAlpha = alpha;

    const kind = treeKind(n);
    const spriteOn = spriteAll || (TREE.iconsReady && kind !== "normal");
    if (spriteOn) {
      const frameRect = treeFrameRect(n, allocated, canAlloc);
      const iconRect = treeIconRect(n);
      const iconR = Math.max(2.2, treeIconRadius(n) * TREE.scale);
      if (iconRect && TREE.imgIcons) {
        if (iconR > 6) {
          ctx.save();
          ctx.beginPath();
          ctx.arc(sx, sy, iconR * 0.96, 0, Math.PI * 2);
          ctx.clip();
          ctx.drawImage(TREE.imgIcons, iconRect[0], iconRect[1], iconRect[2], iconRect[3], sx - iconR, sy - iconR, iconR * 2, iconR * 2);
          ctx.restore();
        } else {
          // 小尺寸时省掉每节点一次 clip/save/restore（全图 5000 节点时这就是几十毫秒的差别）
          ctx.drawImage(TREE.imgIcons, iconRect[0], iconRect[1], iconRect[2], iconRect[3], sx - iconR, sy - iconR, iconR * 2, iconR * 2);
        }
      }
      if (frameRect && TREE.imgFrames) {
        const fh = Math.max(4, treeFrameRadius(n) * TREE.scale * 2);
        const fw = fh * (frameRect[2] / frameRect[3]);
        ctx.drawImage(TREE.imgFrames, frameRect[0], frameRect[1], frameRect[2], frameRect[3], sx - fw / 2, sy - fh / 2, fw, fh);
      }
    } else {
      let fill = "#5c6579";
      if (kind === "keystone") fill = "#d99b3f";
      else if (kind === "notable") fill = "#a9803f";
      else if (kind === "jewel") fill = "#4fa9b0";
      if (n.asc) fill = "#8f74c4";
      if (n.ua) fill = "#52c4d6";
      if (n.sp) fill = "#5fbfc7";
      if (allocated) fill = "#f0bd63";
      else if (canAlloc) fill = "#9aa7bf";
      if (onPreview) fill = "#fb923c";
      if (onAi) fill = "#f5d08a";
      if (isSearchHit) fill = "#5ad3e0";
      if (anointed) fill = "#7be3db";
      const r = treeDotRadius(n) * (isStart ? 1.15 : 1);
      ctx.beginPath();
      if (kind === "keystone" || kind === "jewel") {
        ctx.moveTo(sx, sy - r * 1.3);
        ctx.lineTo(sx + r * 1.3, sy);
        ctx.lineTo(sx, sy + r * 1.3);
        ctx.lineTo(sx - r * 1.3, sy);
        ctx.closePath();
      } else {
        ctx.arc(sx, sy, r, 0, Math.PI * 2);
      }
      ctx.fillStyle = fill;
      ctx.fill();
    }

    /* 状态描边 */
    const ringR = spriteOn ? Math.max(4, treeFrameRadius(n) * TREE.scale * 1.08) : treeDotRadius(n) + 2.4;
    if (ringR >= 6) {
      nodeCircles.push({ id: n.id, x1: sx - ringR * 0.88, y1: sy - ringR * 0.88, x2: sx + ringR * 0.88, y2: sy + ringR * 0.88 });
    }
    if (selected || hit || onPreview || onAi || isSearchHit || (canAlloc && !spriteOn)) {
      ctx.beginPath();
      ctx.arc(sx, sy, ringR, 0, Math.PI * 2);
      if (selected) { ctx.strokeStyle = "#ffffff"; ctx.lineWidth = 2.2; }
      else if (hit) { ctx.strokeStyle = "rgba(255,255,255,0.92)"; ctx.lineWidth = 1.8; }
      else if (onPreview) { ctx.strokeStyle = TREE.previewOk ? "#fb923c" : "#c95d63"; ctx.lineWidth = 1.6; }
      else if (onAi) { ctx.strokeStyle = "#f5d08a"; ctx.lineWidth = 1.4; }
      else if (isSearchHit) { ctx.strokeStyle = "#5ad3e0"; ctx.lineWidth = 1.4; }
      else { ctx.strokeStyle = "rgba(154, 167, 191, 0.5)"; ctx.lineWidth = 1; }
      ctx.stroke();
    }

    /* 起点光环 */
    if (isStart) {
      ctx.beginPath();
      ctx.arc(sx, sy, ringR + 3, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(240, 189, 99, 0.55)";
      ctx.lineWidth = 1;
      ctx.stroke();
    }

    /* 涂油标记 / 涂油专属（零邻居）节点的青色虚线环 */
    if (anointed) {
      ctx.save();
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.arc(sx, sy, ringR + 4, 0, Math.PI * 2);
      ctx.strokeStyle = "#7be3db";
      ctx.lineWidth = 1.8;
      ctx.stroke();
      ctx.restore();
    } else if (n.sp) {
      ctx.save();
      ctx.setLineDash([2, 3]);
      ctx.beginPath();
      ctx.arc(sx, sy, ringR + 2, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(95, 191, 199, 0.55)";
      ctx.lineWidth = 1;
      ctx.stroke();
      ctx.restore();
    }

    /* 收集标签 */
    const wantLabel = selected || hit || onPreview || anointed
      || (TREE.scale >= TREE.labelZoom && kind !== "normal")
      || (TREE.scale >= 0.3 && isSearchHit);
    if (wantLabel && (n.n || isStart)) {
      const prio = (selected || hit) ? 3 : (isStart ? 2 : (kind === "keystone" || n.asc ? 1 : 0));
      labels.push({ n, sx, sy, r: ringR, priority: prio, anointed });
    }
  }
  ctx.globalAlpha = 1;

  /* 3. 标签（2D 包围盒防重叠排布：避开其他节点图标与已有文字，彻底解决升华大点文字互相遮挡/裁切） */
  labels.sort((a, b) => b.priority - a.priority);
  const placedBoxes = [];
  const boxHits = (b, arr, skipId) => {
    for (let i = 0; i < arr.length; i++) {
      const o = arr[i];
      if (skipId && o.id === skipId) continue;
      if (b.x1 < o.x2 && b.x2 > o.x1 && b.y1 < o.y2 && b.y2 > o.y1) return true;
    }
    return false;
  };
  for (const item of labels) {
    let name = item.n.n || (item.n.id === TREE.startId ? TREE.classKey : "");
    if (!name) continue;
    // 密集武器专精集群在低缩放时精简重复前缀，悬停/选中或放大后展示全名
    if (item.priority < 3 && TREE.scale < 0.30 && name.startsWith("武器专精：")) {
      name = name.slice(5);
    }
    if (item.anointed) name = "涂油·" + name;
    const size = item.priority >= 2 ? 12 : 11;
    ctx.font = `600 ${size}px "IBM Plex Sans", "Microsoft YaHei", sans-serif`;
    const tw = ctx.measureText(name).width;
    const bw = tw + 8;
    const bh = size + 4;
    const gap = item.r + 4;
    const candidates = [
      { cx: item.sx, cy: item.sy - gap - bh / 2 },                     // 正上方（默认）
      { cx: item.sx, cy: item.sy + gap + bh / 2 },                     // 正下方（避开上方大图标，如深渊巫妖）
      { cx: item.sx + gap + bw / 2 + 2, cy: item.sy },                 // 右侧
      { cx: item.sx - gap - bw / 2 - 2, cy: item.sy },                 // 左侧
      { cx: item.sx, cy: item.sy - gap - bh * 1.65 },                  // 上错层
      { cx: item.sx, cy: item.sy + gap + bh * 1.65 },                  // 下错层
    ];
    let chosen = null;
    const inBounds = (box) => box.x1 >= 4 && box.x2 <= w - 4 && box.y1 >= 4 && box.y2 <= h - 4;
    for (const c of candidates) {
      const box = { x1: c.cx - bw / 2, y1: c.cy - bh / 2, x2: c.cx + bw / 2, y2: c.cy + bh / 2 };
      if (inBounds(box) && !boxHits(box, placedBoxes) && !boxHits(box, nodeCircles, item.n.id)) {
        chosen = { ...c, box };
        break;
      }
    }
    // 若 6 个候选中仅与节点轻微贴边但不与文字重叠，次优选择在画布内且不与文字重叠的位置
    if (!chosen) {
      for (const c of candidates) {
        const box = { x1: c.cx - bw / 2, y1: c.cy - bh / 2, x2: c.cx + bw / 2, y2: c.cy + bh / 2 };
        if (inBounds(box) && !boxHits(box, placedBoxes)) {
          chosen = { ...c, box };
          break;
        }
      }
    }
    if (!chosen) {
      for (const c of candidates) {
        const box = { x1: c.cx - bw / 2, y1: c.cy - bh / 2, x2: c.cx + bw / 2, y2: c.cy + bh / 2 };
        if (!boxHits(box, placedBoxes)) {
          chosen = { ...c, box };
          break;
        }
      }
    }
    if (!chosen) {
      if (item.priority < 2) continue; // 低优先级标签若实在放不下则先隐藏，悬停/放大即见
      const c = candidates[0];
      chosen = { ...c, box: { x1: c.cx - bw / 2, y1: c.cy - bh / 2, x2: c.cx + bw / 2, y2: c.cy + bh / 2 } };
    }
    placedBoxes.push(chosen.box);
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    if (item.priority >= 2) {
      ctx.fillStyle = "rgba(11, 12, 16, 0.82)";
      ctx.fillRect(chosen.box.x1, chosen.box.y1, bw, bh);
    }
    ctx.lineWidth = 3;
    ctx.strokeStyle = "rgba(9, 10, 12, 0.94)";
    ctx.strokeText(name, chosen.cx, chosen.cy);
    ctx.fillStyle = item.priority >= 2 ? "#f4e3bd" : (item.n.ua ? "#8cece2" : "#c9b48a");
    ctx.fillText(name, chosen.cx, chosen.cy);
  }
}

/* ---------- 交互 ---------- */
let treeEventsBound = false;
function initTreeEvents() {
  if (treeEventsBound) return;
  treeEventsBound = true;
  const cv = treeEl("tree-canvas");
  const box = treeEl("tree-canvas-box");
  if (!cv || !box) return;

  if (window.ResizeObserver) {
    new ResizeObserver(() => { if (TREE.loaded) { resizeTreeCanvas(); requestTreeRender(); } }).observe(box);
  } else {
    window.addEventListener("resize", () => { if (TREE.loaded) { resizeTreeCanvas(); requestTreeRender(); } });
  }

  cv.addEventListener("wheel", e => {
    e.preventDefault();
    const rect = cv.getBoundingClientRect();
    const factor = e.deltaY < 0 ? 1.16 : 0.86;
    zoomTree(factor, e.clientX - rect.left, e.clientY - rect.top);
  }, { passive: false });

  cv.addEventListener("mousedown", e => {
    if (e.button !== 0) return;
    TREE.drag = true;
    TREE.dragMoved = false;
    TREE.lastX = e.clientX;
    TREE.lastY = e.clientY;
  });

  window.addEventListener("mousemove", e => {
    if (!TREE.drag) return;
    const dx = e.clientX - TREE.lastX;
    const dy = e.clientY - TREE.lastY;
    if (Math.abs(dx) + Math.abs(dy) > 3) TREE.dragMoved = true;
    TREE.ox += dx;
    TREE.oy += dy;
    TREE.lastX = e.clientX;
    TREE.lastY = e.clientY;
    requestTreeRender();
  });

  window.addEventListener("mouseup", () => { TREE.drag = false; });

  cv.addEventListener("mousemove", e => {
    if (TREE.drag) { treeHideTip(); return; }
    const rect = cv.getBoundingClientRect();
    const mx = e.clientX - rect.left;
    const my = e.clientY - rect.top;
    const hit = treeHitTest(mx, my);
    const nextId = hit ? hit.id : null;
    if (nextId !== TREE.hoverId) {
      TREE.hoverId = nextId;
      if (hit) {
        treeRecomputePreview(hit.id);
        treeShowTip(hit, mx, my);
      } else {
        TREE.previewNodes = new Set();
        TREE.previewEdges = new Set();
        treeHideTip();
      }
      requestTreeRender();
    } else if (hit) {
      treeMoveTip(mx, my);
    }
  });

  cv.addEventListener("mouseleave", () => {
    TREE.hoverId = null;
    TREE.previewNodes = new Set();
    TREE.previewEdges = new Set();
    treeHideTip();
    requestTreeRender();
  });

  cv.addEventListener("click", e => {
    if (TREE.dragMoved) { TREE.dragMoved = false; return; }
    const rect = cv.getBoundingClientRect();
    const hit = treeHitTest(e.clientX - rect.left, e.clientY - rect.top);
    if (!hit) { TREE.selectedId = null; renderTreeSide(); requestTreeRender(); return; }
    treeClickNode(hit.id);
  });

  document.addEventListener("keydown", e => {
    if (e.key !== "Escape") return;
    const view = document.getElementById("view-tree");
    if (!view || !view.classList.contains("active")) return;
    if (view.classList.contains("tree-zoomed")) { toggleTreeFullscreen(); return; }
    const input = treeEl("tree-search-input");
    if (input && input.value) { input.value = ""; onTreeSearchInput(); }
  });
}

function treeHitTest(mx, my) {
  let best = null;
  let bestD = Infinity;
  for (const n of TREE.list) {
    if (!treeVisible(n)) continue;
    const sx = n.x * TREE.scale + TREE.ox;
    const sy = n.y * TREE.scale + TREE.oy;
    const dx = sx - mx, dy = sy - my;
    if (Math.abs(dx) > 20 || Math.abs(dy) > 20) continue;
    const d = Math.hypot(dx, dy);
    const hitR = Math.max(7, treeFrameRadius(n) * TREE.scale);
    if (d <= hitR && d < bestD) { bestD = d; best = n; }
  }
  return best;
}

/* ---------- 悬浮提示 ---------- */
function treeEffectiveNodeStats(n) {
  if (!n) return [];
  if (n.vr && n.vr.length) {
    const baseLines = (n.s || []).filter(ln => !ln.startsWith("多选一升华节点") && !ln.startsWith("选项 "));
    const chosenEff = TREE.variantChoices[n.id];
    const chosen = n.vr.find(v => String(v.effect) === String(chosenEff));
    if (chosen) {
      return [...baseLines, `★ 当前分支【${chosen.label}】：`, ...(chosen.stats || [])];
    }
    return n.s || [];
  }
  return n.s || [];
}

function treeTipHtml(n) {
  const allocated = treeIsAllocated(n.id);
  const cost = !allocated && TREE.previewCost > 0 ? TREE.previewCost : 0;
  const effLines = treeEffectiveNodeStats(n);
  let stats = effLines.length
    ? effLines.map(s => "• " + escHtml(s).replace(/\n/g, "<br/>&nbsp;&nbsp;")).join("<br/>")
    : `<span style='color:var(--dim)'>（无词条）</span>`;
  let extra = "";
  if (n.free) extra += `<div style="margin-top:5px;color:var(--ok)"><strong>免费升华节点：</strong>点亮不消耗升华点</div>`;
  if (n.ua) extra += `<div style="margin-top:5px;color:var(--gem-teal)"><strong>${escHtml(n.ua)}专属隐藏天赋：</strong>通过「未见之道」显现</div>`;
  if (n.vl) extra += `<div style="margin-top:5px;color:var(--gold-strong)"><strong>所属分支：</strong>${escHtml(n.vl)}</div>`;
  if (n.id === "5571") extra += `<div style="margin-top:5px;color:var(--gem-teal)">点亮后将在主天赋树显现 176 个神谕者隐藏天赋</div>`;
  if (n.f && n.f.length) extra += `<div style="margin-top:5px;color:var(--dim);font-style:italic">${escHtml(n.f[0])}</div>`;
  if (n.a) extra += `<div style="margin-top:5px;color:var(--gem-teal)"><strong>涂油：</strong>${escHtml(n.a)}</div>`;
  let hint;
  if (n.vph) hint = "点击前往前置多选升华节点，选择分支后揭露此天赋";
  else if (n.sp) hint = n.a ? "涂油专属：点击标记/取消涂油（不占天赋点）" : "特殊机制节点：不能用天赋点直接点亮";
  else if (n.id === TREE.startId || n.id === TREE.ascStartId) hint = "职业起点（免费）";
  else if (allocated) hint = n.vr?.length ? "已加点 · 点击退回，或在右侧节点详情切换分支" : "已加点 · 点击退回（会移除其后的节点）";
  else if (!treeVisible(n)) hint = "先选择对应升华职业";
  else if (n.free && TREE.previewOk && cost === 0) hint = "点击免费激活（不占升华点）";
  else if (TREE.previewOk && cost) hint = `点击加点：+${cost} 点`;
  else if (!TREE.previewOk) hint = "与当前加点不连通";
  else hint = "点击加点";
  return `<div class="tree-tip-hdr">${escHtml(n.n || n.id)} <span>${escHtml(n.t)}${n.asc ? " · " + escHtml(n.asc) : ""}</span></div>` +
    `<div class="tree-tip-body">${stats}${extra}<div class="tree-tip-hint">${escHtml(hint)}</div></div>`;
}

function treeHideTip() {
  const tip = treeEl("tree-tip");
  if (tip) tip.style.display = "none";
}

function treeShowTip(n, mx, my) {
  const tip = treeEl("tree-tip");
  if (!tip) return;
  tip.innerHTML = treeTipHtml(n);
  tip.style.display = "block";
  treeMoveTip(mx, my);
}

function treeMoveTip(mx, my) {
  const tip = treeEl("tree-tip");
  const box = treeEl("tree-canvas-box");
  if (!tip || !box || tip.style.display === "none") return;
  const pad = 14;
  const w = tip.offsetWidth || 260;
  const h = tip.offsetHeight || 120;
  let x = mx + pad;
  let y = my + pad;
  if (x + w > box.clientWidth - 8) x = Math.max(8, mx - w - pad);
  if (y + h > box.clientHeight - 8) y = Math.max(8, box.clientHeight - h - 8);
  tip.style.left = x + "px";
  tip.style.top = y + "px";
}

function treeToast(msg, warn) {
  const el = treeEl("tree-toast");
  if (!el) return;
  el.textContent = msg;
  el.className = "tree-toast show" + (warn ? " is-warn" : "");
  clearTimeout(treeToast._timer);
  treeToast._timer = setTimeout(() => { el.className = "tree-toast" + (warn ? " is-warn" : ""); }, 2600);
}

/* ---------- 搜索 ---------- */
function onTreeSearchInput() {
  const input = treeEl("tree-search-input");
  const q = (input && input.value ? input.value : "").trim().toLowerCase();
  TREE.searchQ = q;
  TREE.searchHits = new Set();
  TREE.searchList = [];
  if (q) {
    const kws = q.split(/\s+/).filter(Boolean);
    for (const n of TREE.list) {
      if (!treeVisible(n)) continue;
      const blob = (n.n + " " + n.t + " " + (n.asc || "") + " " + (n.s || []).join(" ")).toLowerCase();
      if (kws.every(k => blob.includes(k))) {
        TREE.searchHits.add(n.id);
        TREE.searchList.push(n.id);
      }
    }
  }
  renderTreeSide();
  requestTreeRender();
}

function onTreeSearchKey(e) {
  if (e.key !== "Enter") return;
  if (TREE.searchList.length) treeFocusNode(TREE.searchList[0]);
}

function searchTreeNodes(focus) {
  onTreeSearchInput();
  if (focus && TREE.searchList.length) treeFocusNode(TREE.searchList[0]);
}

function treeFocusNode(id) {
  const n = TREE.nodes[id];
  if (!n) return;
  TREE.selectedId = id;
  treeCenterOn(n.x, n.y, Math.max(TREE.scale, 0.2));
  treeRecomputePreview(id);
  renderTreeSide();
  requestTreeRender();
}

/* ---------- 侧栏 / HUD / 状态条 ---------- */
function toggleTreeSide() {
  const fit = treeFitSize();
  const center = treeToWorld(fit.w / 2, fit.h / 2);
  TREE.sideOpen = !TREE.sideOpen;
  const side = treeEl("tree-side");
  if (side) side.classList.toggle("collapsed", !TREE.sideOpen);
  renderTreeHud();
  renderTreeSide();
  treeCenterOn(center[0], center[1], TREE.scale);
}

function toggleTreeFullscreen() {
  const view = treeEl("view-tree");
  if (!view) return;
  const fit = treeFitSize();
  const center = treeToWorld(fit.w / 2, fit.h / 2);
  const zoomed = view.classList.toggle("tree-zoomed");
  const btn = treeEl("tree-fs-btn");
  if (btn) btn.textContent = zoomed ? "退出全屏" : "全屏";
  // 等布局切完再按新画布尺寸重新居中，缩放级别保持不变
  setTimeout(() => {
    resizeTreeCanvas();
    treeCenterOn(center[0], center[1], TREE.scale);
  }, 40);
}

function renderTreeHud() {
  const hud = treeEl("tree-hud");
  if (!hud) return;
  const spent = treeSpent("main");
  const totalMain = treeTotalPoints("main");
  const ascSpent = treeSpent("asc");
  const toggle = TREE.sideOpen ? "" : `<button class="tree-hud-btn" onclick="toggleTreeSide()">规划面板</button>`;
  const anoint = TREE.anointId ? `<span class="tree-pts is-anoint">涂油 <strong>1</strong></span>` : "";
  const ascCls = TREE.ascStartId ? "tree-pts is-asc is-click" : "tree-pts is-asc";
  const ascOnclick = TREE.ascStartId ? ` onclick="focusTreeAscendancy()" title="点击快速聚焦「${escAttr(TREE.ascKey)}」升华树"` : ` title="请先在上方选择升华职业"`;
  hud.innerHTML =
    `<span class="tree-pts is-click" onclick="focusTreeClass()" title="点击回到主天赋树职业起点">天赋 <strong>${spent}</strong> / ${totalMain} · 剩 ${totalMain - spent}</span>` +
    `<span class="${ascCls}"${ascOnclick}>升华 <strong>${ascSpent}</strong> / ${TREE.points.asc}${TREE.ascKey ? " · " + escHtml(TREE.ascKey) : ""}</span>` + anoint +
    toggle;
}

function updateTreeStatusBar() {
  const bar = treeEl("tree-status-bar");
  if (!bar) return;
  let html = `<span>点击节点加点，再点一次退点 · 青色虚线为涂油专属（详情里可标记）· 滚轮缩放</span>`;
  if (TREE.aiNodes.size) {
    html += `<span class="tree-ai-chip">AI 路线 ${TREE.aiCost} 点` +
      `<button onclick="applyTreeAiPath()">一键加点</button>` +
      `<button onclick="clearTreePath()">清除</button></span>`;
  }
  bar.innerHTML = html;
}

function treeKindCounts() {
  const counts = new Map();
  const bump = (id) => {
    const n = TREE.nodes[id];
    if (!n) return;
    counts.set(n.t, (counts.get(n.t) || 0) + 1);
  };
  for (const id of TREE.alloc) bump(id);
  for (const id of TREE.ascAlloc) bump(id);
  if (TREE.anointId) counts.set("涂油", (counts.get("涂油") || 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1])
    .map(([t, c]) => `<span class="tree-kind">${escHtml(t)} <b>${c}</b></span>`).join("");
}

function treeSummarize(limit = 120) {
  const map = new Map();
  const addLines = (lines) => {
    for (const rawLine of lines || []) {
      for (const line of String(rawLine || "").split("\n")) {
        const clean = line.trim();
        if (!clean || clean.startsWith("多选一升华节点") || clean.startsWith("选项 ")) continue;
        const nums = (clean.match(/-?\d+(?:\.\d+)?/g) || []).map(Number);
        const key = clean.replace(/-?\d+(?:\.\d+)?/g, "#");
        let entry = map.get(key);
        if (!entry) { entry = { key, nums: new Array(nums.length).fill(0), count: 0 }; map.set(key, entry); }
        entry.count += 1;
        nums.forEach((v, i) => { entry.nums[i] += v; });
      }
    }
  };
  const add = (id) => {
    const n = TREE.nodes[id];
    if (!n) return;
    if (n.vr && n.vr.length) {
      addLines((n.s || []).filter(ln => !ln.startsWith("多选一升华节点") && !ln.startsWith("选项 ")));
      const chosen = n.vr.find(v => String(v.effect) === String(TREE.variantChoices[id]));
      if (chosen) addLines(chosen.stats || []);
    } else {
      addLines(n.s || []);
    }
  };
  for (const id of TREE.alloc) add(id);
  for (const id of TREE.ascAlloc) add(id);
  if (TREE.anointId) add(TREE.anointId);
  const fmt = (v) => String(Math.round(v * 100) / 100);
  return [...map.values()].sort((a, b) => b.count - a.count).slice(0, limit).map(entry => {
    let i = 0;
    const roundedNums = entry.nums.map(v => Math.round(v * 100) / 100);
    const text = entry.key.replace(/#/g, () => fmt(entry.nums[i++] || 0));
    const value = roundedNums.length ? roundedNums[0] : 0;
    const unit = entry.key.includes("%") ? "%" : "";
    return { key: entry.key, text, value, nums: roundedNums, unit, count: entry.count };
  });
}
window.getTreeSummarizedStats = () => treeSummarize(999);

function toggleTreeAnoint(id) {
  const n = TREE.nodes[id];
  if (!n || !n.a) { treeToast("这个节点没有涂油配方", true); return; }
  TREE.anointId = TREE.anointId === id ? "" : id;
  TREE.selectedId = id;
  treeOnBuildChanged();
  treeToast(TREE.anointId ? `已标记涂油：${n.n}（不占天赋点）` : "已取消涂油标记");
}

function treeNodeCard(n) {
  const allocated = treeIsAllocated(n.id);
  const anointed = TREE.anointId === n.id;
  const pool = treeNodePool(n);
  let hint;
  if (n.sp) {
    hint = n.a ? "涂油专属核心天赋：靠涂油获得，不占天赋点" : "特殊机制节点：不能用天赋点直接点亮";
  } else if (n.id === TREE.startId || n.id === TREE.ascStartId) {
    hint = "职业起点（免费，不计点数）";
  } else if (allocated) {
    hint = n.vr?.length ? "已加点 · 点击下方按钮可随时切换分支，再点节点可退回" : "已加点 · 再点一次退回";
  } else {
    const path = TREE.ascKey || !n.asc ? treeFindPath(pool, n.id) : null;
    if (!path) hint = "与当前加点不连通";
    else {
      const cost = path.filter(x => !treeAllocSet(pool).has(x) && !TREE.nodes[x]?.free).length;
      hint = cost === 0
        ? `点击免费激活（不消耗升华点，当前剩余 ${treeRemaining(pool)} 点）`
        : `点击加点：需要 ${cost} 点（剩余 ${treeRemaining(pool)} 点）`;
    }
  }
  const baseStats = (n.vr && n.vr.length)
    ? (n.s || []).filter(ln => !ln.startsWith("多选一升华节点") && !ln.startsWith("选项 "))
    : (n.s || []);
  const stats = baseStats.length
    ? baseStats.map(s => "• " + escHtml(s).replace(/\n/g, "<br/>&nbsp;&nbsp;")).join("<br/>")
    : (n.vr?.length ? "" : `<span style="color:var(--dim)">（无词条）</span>`);
  const extra = [];
  if (n.vr && n.vr.length) {
    const activeEff = String(TREE.variantChoices[n.id] || "");
    extra.push(
      `<div class="tree-variant-box"><div class="tree-variant-title">多选一升华分支（点选切换并联动实时算伤）</div>` +
      n.vr.map((v, idx) => {
        const isOn = activeEff && String(v.effect) === activeEff;
        const body = (v.stats || []).map(s => escHtml(s).replace(/\n/g, "<br/>")).join("<br/>");
        return `<button type="button" class="tree-variant-btn${isOn ? " is-active" : ""}" onclick="setTreeNodeVariant('${escAttr(n.id)}','${escAttr(v.effect)}')">` +
          `<strong>${isOn ? "✓ " : `${idx + 1}. `}${escHtml(v.label || `选项 ${idx + 1}`)}</strong><span>${body}</span></button>`;
      }).join("") +
      `</div>`
    );
  }
  if (n.free) extra.push(`<div class="tree-node-anoint" style="color:var(--ok)">免费升华节点：不占 8 点升华点数</div>`);
  if (n.ua) extra.push(`<div class="tree-node-anoint">${escHtml(n.ua)}「未见之道」专属隐藏天赋</div>`);
  if (n.f && n.f.length) extra.push(`<div class="tree-node-flavour">${escHtml(n.f[0])}</div>`);
  if (n.a) {
    extra.push(`<div class="tree-node-anoint">涂油配方：${escHtml(n.a)}</div>`);
    extra.push(`<button class="tree-anoint-btn${anointed ? " is-on" : ""}" onclick="toggleTreeAnoint('${escAttr(n.id)}')">` +
      `${anointed ? "取消涂油标记" : "标记为涂油"}</button>`);
  }
  return `<div>
      <div class="tree-node-name">${escHtml(n.n || n.id)}</div>
      <div class="tree-node-sub">${escHtml(n.t)}${n.asc ? " · " + escHtml(n.asc) : ""}${n.free ? " · 免费" : ""}${allocated ? " · 已加点" : ""}${anointed ? " · 已涂油" : ""}</div>
      ${stats ? `<div class="tree-node-stats">${stats}</div>` : ""}
      ${extra.join("")}
      <div class="tree-node-hint">${escHtml(hint)}</div>
    </div>`;
}

function renderTreeSide() {
  const side = treeEl("tree-side");
  if (!side) return;
  side.classList.toggle("collapsed", !TREE.sideOpen);
  // 窄画布上 316px 面板会直接盖掉大半棵树，改成整幅抽屉，关掉面板再看树
  const box = treeEl("tree-canvas-box");
  side.style.width = box && box.clientWidth < 700 ? Math.max(240, box.clientWidth - 20) + "px" : "";
  const spent = treeSpent("main");
  const total = treeTotalPoints("main");
  const ascSpent = treeSpent("asc");
  const pct = total ? Math.min(100, (spent / total) * 100) : 0;
  const selected = TREE.selectedId ? TREE.nodes[TREE.selectedId] : null;
  const summary = treeSummarize();

  let html = `<div class="tree-side-hdr"><strong>构筑规划</strong><button onclick="toggleTreeSide()" title="收起">×</button></div><div class="tree-side-body">`;

  html += `<div>
      <div class="tree-sec-title">天赋点 <em>${spent} / ${total} · 剩 ${total - spent}</em></div>
      <div style="height:6px;background:var(--panel-2);border-radius:99px;overflow:hidden">
        <div style="height:100%;width:${pct.toFixed(1)}%;background:linear-gradient(90deg,#7a5c32,#efc27a)"></div>
      </div>
      <div style="margin-top:7px;font-size:11.5px;color:var(--muted)">
        升华点 <b style="color:#c3a0ec;font-family:var(--font-mono)">${ascSpent} / ${TREE.points.asc}</b>
        ${TREE.ascKey ? " · " + escHtml(TREE.ascKey) : " · 未选择升华"}
      </div>
    </div>`;

  html += `<div><div class="tree-sec-title">已加点构成</div><div class="tree-kind-row">${treeKindCounts() || '<span class="tree-empty">还没加点</span>'}</div></div>`;

  html += `<div><div class="tree-sec-title">已激活加成 <em>${summary.length} 条词条${TREE.anointId ? " · 含涂油" : ""} · 可拖拽进公式</em></div>` +
    (summary.length
      ? summary.map(row => {
          const isLinked = !!(window.PoE2TreeFormula && typeof window.PoE2TreeFormula.isStatLinked === "function" && window.PoE2TreeFormula.isStatLinked(row.key));
          return `<div class="tree-stat-line is-draggable${isLinked ? " is-formula-linked" : ""}" draggable="true"` +
            ` data-stat-key="${escAttr(row.key)}" data-stat-val="${escAttr(row.value)}" data-stat-unit="${escAttr(row.unit)}" data-stat-label="${escAttr(row.text)}"` +
            ` ondragstart="window.PoE2TreeFormula && PoE2TreeFormula.onStatDragStart(event)"` +
            ` title="拖拽此词条到「伤害公式」乘区桶，或点击右侧 +公式 一键加入">` +
            `<span>${escHtml(row.text)}</span>` +
            `<em>×${row.count}</em>` +
            `<button type="button" class="tree-stat-add-btn${isLinked ? " is-linked" : ""}" onclick="event.stopPropagation();window.PoE2TreeFormula && PoE2TreeFormula.quickAddStat(this)" title="一键添加到伤害公式当前激活乘区桶">${isLinked ? "已链+" : "+公式"}</button>` +
            `</div>`;
        }).join("")
      : `<div class="tree-empty">点天赋后，这里会实时汇总所有已加点提供的属性与词条（数字按同类词条合并）。</div>`) +
    `</div>`;

  html += `<div><div class="tree-sec-title">节点详情</div>${selected ? treeNodeCard(selected) : `<div class="tree-empty">把鼠标移到节点看词条；点击节点加点，再点一次退点。</div>`}</div>`;

  if (TREE.searchQ) {
    const rows = TREE.searchList.slice(0, 120);
    html += `<div><div class="tree-sec-title">搜索结果 <em>${TREE.searchList.length} 个</em></div>` +
      (rows.length ? rows.map(id => {
        const n = TREE.nodes[id];
        if (!n) return "";
        return `<div class="tree-hit-row${treeIsAllocated(id) ? " is-alloc" : ""}" onclick="treeFocusNode('${escAttr(id)}')">` +
          `<span>${escHtml(n.t)}</span>${escHtml(n.n || id)}</div>`;
      }).join("") : `<div class="tree-empty">没有匹配的天赋</div>`) +
      `</div>`;
  }

  html += `</div><div class="tree-side-foot">
      <button class="btn" onclick="exportTreeBuild()">导出构筑</button>
      <button class="btn" onclick="document.getElementById('tree-import-file').click()">导入构筑</button>
      <button class="btn" onclick="copyTreeBuildLink()">复制链接</button>
      <button class="btn" onclick="clearTreeAlloc()">清空加点</button>
      <input id="tree-import-file" type="file" accept=".json,application/json" style="display:none" onchange="importTreeBuild(this)" />
    </div>`;
  side.innerHTML = html;
}

/* ---------- 构筑导入导出 ---------- */
function treeBuildData() {
  return {
    app: "poe2-lab",
    kind: "passive-build",
    version: 1,
    class: TREE.classKey,
    class_start: TREE.startId,
    ascendancy: TREE.ascKey,
    ascendancy_start: TREE.ascStartId,
    passives: [...TREE.alloc].filter(id => id !== TREE.startId),
    ascendancy_passives: [...TREE.ascAlloc].filter(id => id !== TREE.ascStartId),
    variant_choices: {...(TREE.variantChoices || {})},
    anoint: TREE.anointId || "",
  };
}

function saveTreeBuild() {
  try { localStorage.setItem(deviceKey(TREE.buildKey), JSON.stringify(treeBuildData())); } catch (e) { /* 忽略隐私模式写入失败 */ }
}

function applyTreeBuild(data) {
  if (!data || typeof data !== "object") return false;
  const normClass = _normTreeClassName(data.class);
  let startId = data.class_start;
  if (!startId || !TREE.nodes[startId]) {
    const byName = TREE.classGroups.find(g => (g.names || []).includes(normClass));
    startId = byName ? byName.start : "";
  }
  if (!startId || !TREE.nodes[startId]) return false;
  const group = treeGroup(startId, normClass, data.ascendancy);
  if (!group) return false;
  startId = group.start;
  const ascObj = group.ascendancies.find(a => a.name === data.ascendancy);
  treeApplyOverrides(group, ascObj);
  TREE.startId = startId;
  TREE.classKey = group.names[0] || "";
  TREE.alloc = new Set([startId]);
  TREE.ascKey = "";
  TREE.ascStartId = "";
  TREE.ascAlloc = new Set();
  TREE.variantChoices = (data.variant_choices && typeof data.variant_choices === "object") ? {...data.variant_choices} : {};
  TREE.anointId = data.anoint && TREE.nodes[data.anoint] ? data.anoint : "";
  TREE.hoverId = null;
  treeHideTip();
  buildTreeAscSelect();
  const ascName = data.ascendancy || "";
  if (ascName) {
    const item = (group.ascendancies || []).find(a => a.name === ascName && a.start && TREE.nodes[a.start]);
    if (item) {
      TREE.ascKey = item.name;
      TREE.ascStartId = item.start;
      TREE.ascAlloc = new Set([item.start]);
      for (const id of data.ascendancy_passives || []) {
        const n = TREE.nodes[id];
        if (n && n.asc === TREE.ascKey) {
          TREE.ascAlloc.add(id);
          if (n.vp && n.ve && !TREE.variantChoices[n.vp]) TREE.variantChoices[n.vp] = n.ve;
        }
      }
    }
  }
  for (const id of data.passives || []) {
    const n = TREE.nodes[id];
    if (n && !n.asc) TREE.alloc.add(id);
  }
  const classSel = treeEl("tree-class-sel");
  if (classSel) classSel.value = TREE.classKey;
  const ascSel = treeEl("tree-asc-sel");
  if (ascSel) ascSel.value = TREE.ascKey;
  updateTreeAscFocusBtn();
  treePruneOrphans("asc");
  treePruneOrphans("main");
  treeOnBuildChanged(true);
  return true;
}

function restoreTreeBuild() {
  const hash = location.hash || "";
  if (hash.indexOf("#build=") === 0) {
    try { if (applyTreeBuild(JSON.parse(treeB64Decode(hash.slice(7))))) return true; } catch (e) { /* 坏链接就当没有 */ }
  }
  try {
    const raw = localStorage.getItem(deviceKey(TREE.buildKey));
    if (raw && applyTreeBuild(JSON.parse(raw))) return true;
  } catch (e) { /* 忽略损坏缓存 */ }
  return false;
}

function exportTreeBuild() {
  const data = treeBuildData();
  const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `poe2lab-build-${(data.class || "build").replace(/[^\w\u4e00-\u9fa5]+/g, "_")}.json`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 4000);
  treeToast("构筑已导出为 JSON");
}

function importTreeBuild(input) {
  const file = input && input.files && input.files[0];
  if (!file) return;
  const reader = new FileReader();
  reader.onload = () => {
    try {
      const data = JSON.parse(reader.result);
      if (applyTreeBuild(data)) { focusTreeClass(); treeToast("构筑已导入"); }
      else treeToast("构筑文件格式不对，或职业起点无法识别", true);
    } catch (e) {
      treeToast("构筑文件不是合法 JSON", true);
    }
  };
  reader.readAsText(file);
  input.value = "";
}

function treeB64Encode(text) {
  const bytes = new TextEncoder().encode(text);
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}
function treeB64Decode(text) {
  const normalized = text.replace(/-/g, "+").replace(/_/g, "/");
  const bin = atob(normalized);
  const bytes = Uint8Array.from(bin, c => c.charCodeAt(0));
  return new TextDecoder().decode(bytes);
}

function copyTreeBuildLink() {
  const data = treeBuildData();
  const hash = "#build=" + treeB64Encode(JSON.stringify(data));
  const url = location.origin + location.pathname + hash;
  history.replaceState(null, "", hash);
  const done = () => treeToast("构筑链接已复制到剪贴板");
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(url).then(done, () => treeToast("复制失败，链接已写进地址栏", true));
  } else {
    treeToast("链接已写进地址栏，手动复制即可");
  }
}

/* ---------- 与 AI 算点联动 ---------- */
function clearTreePath() {
  TREE.aiNodes = new Set();
  TREE.aiEdges = new Set();
  TREE.aiLegs = [];
  TREE.aiCost = 0;
  TREE.aiStart = "";
  TREE.previewNodes = new Set();
  TREE.previewEdges = new Set();
  updateTreeStatusBar();
  requestTreeRender();
  if (typeof renderPobWorkbenchSidebar === "function") renderPobWorkbenchSidebar();
  if (typeof schedulePobLiveCalc === "function") schedulePobLiveCalc();
}

async function showPassivePathOnTree(res) {
  switchWorkspace("tree");
  switchLeftTab("tree");
  await ensureTreeLoaded();
  const legs = (res && res.legs) || [];
  TREE.aiNodes = new Set();
  TREE.aiEdges = new Set();
  TREE.aiLegs = legs;
  TREE.aiCost = (res && res.total_points_required) || 0;
  TREE.aiStart = (res && res.start) || "";
  for (const leg of legs) {
    const path = leg.path || [];
    for (let i = 0; i < path.length; i++) {
      TREE.aiNodes.add(path[i].id);
      if (i > 0) TREE.aiEdges.add(treeEdgeKey(path[i - 1].id, path[i].id));
    }
  }
  const startName = TREE.aiStart;
  const group = TREE.classGroups.find(g =>
    (g.names || []).includes(startName) || (g.ascendancies || []).some(a => a.name === startName));
  if (group && group.names[0] !== TREE.classKey) setTreeClass(group.start, false, group.names[0]);
  if (TREE.aiNodes.size) treeFocusNodes([...TREE.aiNodes]);
  updateTreeStatusBar();
  requestTreeRender();
  treeToast(`已高亮 AI 推荐路线：共 ${TREE.aiCost} 点`);
}

function applyTreeAiPath() {
  if (!TREE.aiLegs.length) return;
  let added = 0;
  let blocked = 0;
  for (const leg of TREE.aiLegs) {
    for (const step of leg.path || []) {
      const n = TREE.nodes[step.id];
      if (!n || n.asc || n.id === TREE.startId) continue;
      if (TREE.alloc.has(n.id)) continue;
      if (treeRemaining("main") <= 0) { blocked += 1; continue; }
      if (!treeCanEnter(n, "main")) continue;
      TREE.alloc.add(n.id);
      added += 1;
    }
  }
  treeOnBuildChanged();
  if (blocked) treeToast(`已加 ${added} 点；还有 ${blocked} 点因点数不足没加`, true);
  else treeToast(added ? `已按 AI 路线加 ${added} 点` : "这些节点已经都在加点里了");
}

/* ==================== PoB2 全角色双向导入 / 导出（天赋 · 装备 · 珠宝 · 技能） ==================== */
window.POB2_PROFILE = null;
let POB2_ACTIVE_TAB = "equip";

function restoreSavedPob2Profile() {
  try {
    const raw = localStorage.getItem(deviceKey("p2f_pob2_profile"));
    if (raw) {
      window.POB2_PROFILE = JSON.parse(raw);
      setTimeout(() => {
        updatePob2ToolbarBadge();
        renderPobWorkbench();
      }, 0);
    }
  } catch (_) {}
}

function savePob2Profile(data) {
  window.POB2_PROFILE = data;
  try { localStorage.setItem(deviceKey("p2f_pob2_profile"), JSON.stringify(data)); } catch (_) {}
  updatePob2ToolbarBadge();
  renderPobWorkbench();
}

function clearPob2Profile() {
  window.POB2_PROFILE = null;
  POB_SELECTED_GEAR = null;
  try { localStorage.removeItem(deviceKey("p2f_pob2_profile")); } catch (_) {}
  updatePob2ToolbarBadge();
  renderPobWorkbench();
  treeToast("已清空导入的角色档案");
}

function updatePob2ToolbarBadge() {
  const btn = document.getElementById("tree-pob-btn");
  const chatChip = document.getElementById("chat-pob-chip");
  const d = window.POB2_PROFILE;
  if (!d) {
    if (btn) btn.textContent = "导入构筑码";
    if (chatChip) chatChip.style.display = "none";
    return;
  }
  const eq = (d.equipment || []).length;
  const jw = (d.jewels || []).length;
  const sk = (d.skills || []).length;
  if (btn) btn.textContent = `重导角色 (${eq}装·${jw}珠·${sk}技)`;
  if (chatChip) {
    chatChip.style.display = "inline-flex";
    chatChip.textContent = `角色体检：${d.class_name || "角色"}${d.ascendancy_name ? "·" + d.ascendancy_name : ""} 等级 ${d.level || 90}`;
  }
}

/* ---------- 角色构筑台控制器（左侧常驻属性栏 + 天赋/装备/技能/笔记四视图） ---------- */
let POB_WB_VIEW = "tree";
let POB_SELECTED_GEAR = null; // { kind: "equipment"|"jewels"|"flasks", idx: number }

const _POB_STAT_LABELS = {
  CombinedDPS: ["综合秒伤", "gold"],
  FullDPS: ["完整秒伤", "gold"],
  TotalDPS: ["总秒伤", "gold"],
  TotalEHP: ["有效生命池", "teal"],
  Life: ["最大生命", ""],
  EnergyShield: ["能量护盾", "blue"],
  Mana: ["最大魔力", "blue"],
  Spirit: ["精魂", "gold"],
  FireResist: ["火焰抗性", ""],
  ColdResist: ["冰霜抗性", ""],
  LightningResist: ["闪电抗性", ""],
  ChaosResist: ["混沌抗性", ""],
};

function _fmtPobNum(val, statKey) {
  const n = Number(val);
  if (!Number.isFinite(n)) return String(val);
  if (statKey.includes("Resist")) return `${Math.round(n)}%`;
  if (n >= 10000) return `${(n / 10000).toFixed(1)}万`;
  return String(Math.round(n));
}

function togglePobSidebar() {
  const shell = document.getElementById("pob-wb-shell");
  const expBtn = document.getElementById("pob-side-expand-btn");
  if (!shell) return;
  const collapsed = shell.classList.toggle("side-collapsed");
  if (expBtn) expBtn.style.display = collapsed ? "inline-flex" : "none";
  setTimeout(() => {
    if (typeof TREE !== "undefined" && TREE.loaded && typeof resizeTreeCanvas === "function") {
      resizeTreeCanvas();
      renderTree();
    }
  }, 60);
}

function switchPobWorkbenchView(view) {
  POB_WB_VIEW = view;
  ["tree", "items", "skills", "notes"].forEach(v => {
    document.getElementById("pobwb-tab-" + v)?.classList.toggle("active", v === view);
    document.getElementById("pobwb-view-" + v)?.classList.toggle("active", v === view);
  });
  if (view === "tree") {
    setTimeout(() => {
      if (typeof TREE !== "undefined" && TREE.loaded && typeof resizeTreeCanvas === "function") {
        resizeTreeCanvas();
        renderTree();
      }
    }, 50);
  } else if (view === "items") {
    renderPobGearView();
  } else if (view === "skills") {
    renderPobSkillsView();
  } else if (view === "notes") {
    renderPobNotesView();
  }
}

function renderPobWorkbenchSidebar() {
  const d = window.POB2_PROFILE;
  const titleEl = document.getElementById("pob-side-title");
  const subEl = document.getElementById("pob-side-sub");
  const ovEl = document.getElementById("pob-side-overview");
  const stBox = document.getElementById("pob-side-stats-box");
  const stEl = document.getElementById("pob-side-stats");
  const clrBtn = document.getElementById("pob-side-clear-btn");

  const mainPts = (typeof TREE !== "undefined" && TREE.loaded) ? treeSpent("main") : (d ? (d.passives || []).length : 0);
  const ascPts = (typeof TREE !== "undefined" && TREE.loaded) ? treeSpent("asc") : (d ? (d.asc_passives || []).length : 0);
  const eqCnt = d ? (d.equipment || []).length : 0;
  const jwCnt = d ? (d.jewels || []).length : 0;
  const skCnt = d ? (d.skills || []).length : 0;

  const cntItems = document.getElementById("pobwb-cnt-items");
  const cntSkills = document.getElementById("pobwb-cnt-skills");
  if (cntItems) cntItems.textContent = eqCnt + jwCnt;
  if (cntSkills) cntSkills.textContent = skCnt;

  const mainTotal = (typeof TREE !== "undefined" && TREE.loaded) ? treeTotalPoints("main") : 123;
  if (titleEl) {
    if (typeof TREE !== "undefined" && TREE.loaded && TREE.classKey) {
      titleEl.textContent = `${TREE.classKey}${TREE.ascKey ? " · " + TREE.ascKey : ""}`;
    } else if (d) {
      titleEl.textContent = `${d.class_name || "未知职业"}${d.ascendancy_name ? " · " + d.ascendancy_name : ""}`;
    } else {
      titleEl.textContent = "未导入角色档案";
    }
  }
  if (subEl) {
    subEl.textContent = d ? `已导入角色 · 等级 ${d.level || 90}` : "可自由点天赋或导入角色构筑码";
  }
  if (ovEl) {
    ovEl.innerHTML = `
      <div class="pob-stat-row"><span class="k">主天赋点数</span><span class="v gold">${mainPts} / ${mainTotal}</span></div>
      <div class="pob-stat-row"><span class="k">升华点数</span><span class="v gold">${ascPts} / 8</span></div>
      <div class="pob-stat-row"><span class="k">穿戴装备</span><span class="v">${eqCnt} 件</span></div>
      <div class="pob-stat-row"><span class="k">天赋珠宝</span><span class="v teal">${jwCnt} 颗</span></div>
      <div class="pob-stat-row"><span class="k">技能连法</span><span class="v blue">${skCnt} 组</span></div>`;
  }
  if (stBox && stEl) {
    const entries = d ? Object.entries(d.stats || {}) : [];
    if (entries.length) {
      stBox.style.display = "block";
      stEl.innerHTML = entries.map(([k, v]) => {
        const meta = _POB_STAT_LABELS[k] || [k, ""];
        return `<div class="pob-stat-row"><span class="k">${escHtml(meta[0])}</span><span class="v ${meta[1]}">${escHtml(_fmtPobNum(v, k))}</span></div>`;
      }).join("");
    } else {
      stBox.style.display = "none";
    }
  }
  if (clrBtn) clrBtn.style.display = d ? "inline-flex" : "none";
  if (typeof schedulePobLiveCalc === "function") schedulePobLiveCalc();
}

/* ==================== PoB2 实时数值自动计算（点天赋 / 导 PoB 联动） ==================== */
let POB_LIVE_CALC = null;
let POB_PREV_CALC = null;
let _POB_CALC_TIMER = null;
let _POB_CALC_SEQ = 0;

function _fmtDeltaBadge(cur, prev, isPct = false) {
  if (prev == null || cur == null) return "";
  const diff = Number(cur) - Number(prev);
  if (Math.abs(diff) < (isPct ? 0.05 : 0.5)) return "";
  const sign = diff > 0 ? "+" : "";
  const cls = diff > 0 ? "up" : "dn";
  const txt = isPct ? `${sign}${diff.toFixed(1)}%` : `${sign}${Math.abs(diff) >= 1000 ? Math.round(diff).toLocaleString() : Math.round(diff)}`;
  return `<span class="pob-calc-delta ${cls}">${txt}</span>`;
}

const POB_COMBAT_CFG = { wither: false, critweak: false, armourbreak: false, exposure: false, lowlife: false };

function togglePobCombatCfg(btn) {
  const key = btn?.dataset?.cfg;
  if (!key || !(key in POB_COMBAT_CFG)) return;
  POB_COMBAT_CFG[key] = !POB_COMBAT_CFG[key];
  btn.classList.toggle("btn-gold-outline", POB_COMBAT_CFG[key]);
  btn.style.borderColor = POB_COMBAT_CFG[key] ? "var(--gold)" : "";
  btn.style.color = POB_COMBAT_CFG[key] ? "var(--gold-strong)" : "";
  schedulePobLiveCalc(true);
}

function _buildPobCombatPayload() {
  return {
    withered_stacks: POB_COMBAT_CFG.wither ? 10 : 0,
    critical_weakness_stacks: POB_COMBAT_CFG.critweak ? 10 : 0,
    armour_fully_broken: POB_COMBAT_CFG.armourbreak,
    exposure: POB_COMBAT_CFG.exposure,
    low_life: POB_COMBAT_CFG.lowlife,
  };
}

function schedulePobLiveCalc(immediate = false) {
  clearTimeout(_POB_CALC_TIMER);
  _POB_CALC_TIMER = setTimeout(runPobLiveCalc, immediate ? 20 : 120);
}

async function runPobLiveCalc() {
  const statusEl = document.getElementById("pob-calc-status");
  const d = window.POB2_PROFILE;
  const lvInp = document.getElementById("pob-calc-level");
  const skInp = document.getElementById("pob-calc-skill-inp");

  const className = (typeof TREE !== "undefined" && TREE.loaded && TREE.classKey)
    ? TREE.classKey
    : (d?.class_name || "魔巫");
  const ascName = (typeof TREE !== "undefined" && TREE.loaded)
    ? (TREE.ascKey || "")
    : (d?.ascendancy_name || "");
  const mainIds = (typeof TREE !== "undefined" && TREE.loaded)
    ? [...TREE.alloc].filter(id => id !== TREE.startId)
    : (d?.passives || []);
  const ascIds = (typeof TREE !== "undefined" && TREE.loaded)
    ? [...TREE.ascAlloc].filter(id => id !== TREE.ascStartId)
    : (d?.asc_passives || []);
  const anointId = (typeof TREE !== "undefined" && TREE.loaded) ? (TREE.anointId || "") : "";
  const variantChoices = (typeof TREE !== "undefined" && TREE.loaded && TREE.variantChoices) ? TREE.variantChoices : {};
  const level = Math.max(1, Math.min(100, Number(lvInp?.value || d?.level || 90)));
  const selectedSkill = (skInp?.value || "").trim();

  const seq = ++_POB_CALC_SEQ;
  if (statusEl) statusEl.textContent = "计算中…";
  try {
    const resp = await fetch("/api/pob/calculate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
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
        combat_config: _buildPobCombatPayload(),
        variant_choices: variantChoices,
      }),
    });
    const res = await resp.json();
    if (seq !== _POB_CALC_SEQ || !resp.ok || !res.ok) return;
    POB_PREV_CALC = POB_LIVE_CALC;
    POB_LIVE_CALC = res;
    window.POB2_LIVE_CALC = res;
    if (statusEl) statusEl.textContent = `${res.active_skill?.name || "就绪"} · 等级 ${res.active_skill?.effective_level || 20}`;
    renderPobLiveCalc(res, POB_PREV_CALC);
  } catch (_) {
    if (statusEl) statusEl.textContent = "待重试";
  }
}

function renderPobLiveCalc(cur, prev) {
  const rowsEl = document.getElementById("pob-live-calc-rows");
  const stripEl = document.getElementById("tree-calc-strip");
  const off = cur.offense || {};
  const def = cur.defense || {};
  const attr = cur.attributes || {};
  const sk = cur.active_skill || {};
  const pOff = prev?.offense || null;
  const pDef = prev?.defense || null;
  const ks = (cur.summary?.keystones || []);
  const gearMoreTag = (off.gear_more_mult && off.gear_more_mult > 1.001) ? ` (武器×${Number(off.gear_more_mult).toFixed(2)})` : "";
  const nightguardRow = (def.nightguard && def.nightguard > 0)
    ? `<div class="pob-stat-row"><span class="k">夜卫护盾 (1.0 拥抱黑夜)</span><span class="v gold">${Math.round(def.nightguard).toLocaleString()}</span></div>`
    : "";
  const dotRow = (off.dot_disabled)
    ? `<div class="pob-stat-row"><span class="k">持续伤害</span><span class="v" style="color:var(--dim)">已禁用 (凋零衰解)</span></div>`
    : (POB_COMBAT_CFG.wither && (off.poison_dps_est > 0 || off.bleed_dps_est > 0 || off.ignite_dps_est > 0)
      ? `<div class="pob-stat-row"><span class="k">1.0 异常估算(流血/毒/燃)</span><span class="v mono-num">${Math.round(off.bleed_dps_est || 0)}/${Math.round(off.poison_dps_est || 0)}/${Math.round(off.ignite_dps_est || 0)}</span></div>`
      : "");

  if (rowsEl) {
    rowsEl.innerHTML = `
      <div class="pob-stat-row"><span class="k">技能 (${escHtml(sk.name || "")} 等级 ${sk.effective_level || 20})</span><span class="v gold">${Math.round(off.total_dps || 0).toLocaleString()} 秒伤${_fmtDeltaBadge(off.total_dps, pOff?.total_dps)}</span></div>
      <div class="pob-stat-row"><span class="k">均伤 / 频次</span><span class="v">${Math.round(off.avg_hit || 0).toLocaleString()} × ${Number(off.rate || 0).toFixed(2)}/秒</span></div>
      <div class="pob-stat-row"><span class="k">增伤 / 总增</span><span class="v blue">+${off.total_inc_pct || 0}% / ×${Number(off.total_more_mult || 1).toFixed(2)}${gearMoreTag}</span></div>
      <div class="pob-stat-row"><span class="k">暴击率 / 暴伤</span><span class="v">${Number(off.crit_chance_pct || 0).toFixed(1)}% / ${Number(off.crit_mult_pct || 200).toFixed(0)}%</span></div>
      ${dotRow}
      <div class="pob-stat-row" style="border-top:1px solid var(--border-subtle);padding-top:5px;margin-top:3px"><span class="k">生命 / 护盾</span><span class="v ok">${(def.life || 0).toLocaleString()} / ${(def.energy_shield || 0).toLocaleString()}${_fmtDeltaBadge((def.life || 0) + (def.energy_shield || 0), pDef ? ((pDef.life || 0) + (pDef.energy_shield || 0)) : null)}</span></div>
      <div class="pob-stat-row"><span class="k">魔力 / 精魂</span><span class="v blue">${(def.mana || 0).toLocaleString()} / ${def.spirit ?? 100}</span></div>
      ${nightguardRow}
      <div class="pob-stat-row"><span class="k">有效生命</span><span class="v gold">${(def.ehp || 0).toLocaleString()}${_fmtDeltaBadge(def.ehp, pDef?.ehp)}</span></div>
      <div class="pob-stat-row"><span class="k">护甲(${def.phys_dr_pct || 0}%) / 闪避</span><span class="v">${(def.armour || 0).toLocaleString()} / ${(def.evasion || 0).toLocaleString()}</span></div>
      <div class="pob-stat-row"><span class="k">物理承伤 / 格挡 / 偏转</span><span class="v teal">${(def.phys_max_hit || 0).toLocaleString()} / ${Number(def.block_chance_pct || 0).toFixed(0)}% / ${Number(def.deflection_chance_pct || 0).toFixed(0)}%</span></div>
      <div class="pob-stat-row"><span class="k">火 / 冰 / 电 / 混抗</span><span class="v mono-num">${def.fire_res}% / ${def.cold_res}% / ${def.light_res}% / ${def.chaos_res === 100 ? "免疫" : def.chaos_res + "%"}</span></div>
      <div class="pob-stat-row"><span class="k">力量 / 敏捷 / 智慧</span><span class="v mono-num">${attr.str || 0} / ${attr.dex || 0} / ${attr.int || 0}</span></div>
      ${ks.length ? `<div style="margin-top:5px;font-size:11.5px;color:var(--gold-strong)">生效基石：${ks.map(k => escHtml(k)).join(" · ")}</div>` : ""}`;
  }

  if (stripEl) {
    stripEl.innerHTML = `
      <span class="tree-calc-item">主技能 <strong class="gold">${escHtml(sk.name || "")}</strong></span>
      <span class="tree-calc-item">秒伤 <strong class="gold">${Math.round(off.total_dps || 0).toLocaleString()}</strong>${_fmtDeltaBadge(off.total_dps, pOff?.total_dps)}</span>
      <span class="tree-calc-item">生命 <strong class="ok">${(def.life || 0).toLocaleString()}</strong>${_fmtDeltaBadge(def.life, pDef?.life)}</span>
      <span class="tree-calc-item">护盾 <strong class="blue">${(def.energy_shield || 0).toLocaleString()}</strong>${_fmtDeltaBadge(def.energy_shield, pDef?.energy_shield)}</span>
      <span class="tree-calc-item">有效生命 <strong class="teal">${(def.ehp || 0).toLocaleString()}</strong>${_fmtDeltaBadge(def.ehp, pDef?.ehp)}</span>
      <span class="tree-calc-item">火/冰/电/混 <strong>${def.fire_res}/${def.cold_res}/${def.light_res}/${def.chaos_res === 100 ? "免" : def.chaos_res}%</strong></span>
      <span class="tree-calc-item">力/敏/智 <strong>${attr.str}/${attr.dex}/${attr.int}</strong></span>`;
  }
  if (window.PoE2TreeFormula && typeof window.PoE2TreeFormula.onLiveCalcUpdated === "function") {
    window.PoE2TreeFormula.onLiveCalcUpdated(cur);
  }
}

function renderPobGearView() {
  const root = document.getElementById("pobwb-gear-root");
  if (!root) return;
  const d = window.POB2_PROFILE;
  if (!d || (!(d.equipment || []).length && !(d.jewels || []).length && !(d.flasks || []).length)) {
    root.innerHTML = `
      <div style="grid-column:1/-1;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:48px 20px;text-align:center">
        <div style="font-size:16px;font-weight:600;color:var(--text)">当前尚未导入角色装备与珠宝</div>
        <div style="font-size:13px;color:var(--muted);max-width:460px;line-height:1.6">点击上方或左侧「导入角色构筑码」，即可直观查看全身装备槽位、天赋盘珠宝、药剂/护符与词缀详卡，并一键把任意装备送去「仿真做装台」分析或继续做装。</div>
        <button class="btn btn-primary" onclick="openPob2Modal(true)">立即导入角色构筑码</button>
      </div>`;
    return;
  }

  const eq = d.equipment || [];
  const jw = d.jewels || [];
  const fl = d.flasks || [];

  // 默认选中第一件装备或珠宝
  if (!POB_SELECTED_GEAR) {
    if (eq.length) POB_SELECTED_GEAR = { kind: "equipment", idx: 0 };
    else if (jw.length) POB_SELECTED_GEAR = { kind: "jewels", idx: 0 };
    else if (fl.length) POB_SELECTED_GEAR = { kind: "flasks", idx: 0 };
  }

  const slotOrder = ["主手武器", "副手武器/盾", "头盔", "胸甲", "手套", "鞋子", "项链", "腰带", "左戒", "右戒"];
  const eqBySlot = new Map();
  const extraEq = [];
  eq.forEach((it, idx) => {
    const s = it.slot || "";
    if (slotOrder.includes(s) && !eqBySlot.has(s)) eqBySlot.set(s, { it, idx });
    else extraEq.push({ it, idx });
  });

  const mkSlotBtn = (slotLabel, rec, kind) => {
    if (!rec) {
      return `<div class="pob-slot-card empty"><div style="font-size:12px;color:var(--dim)">${escHtml(slotLabel)}</div><div style="font-size:12.5px;color:var(--dim)">空槽位</div></div>`;
    }
    const { it, idx } = rec;
    const isSel = POB_SELECTED_GEAR && POB_SELECTED_GEAR.kind === kind && POB_SELECTED_GEAR.idx === idx;
    const rar = it.rarity || "rare";
    const titleColor = rar === "unique" ? "var(--unique-text)" : (rar === "magic" ? "var(--mod-blue)" : "var(--gold-strong)");
    const thumbHtml = it.image_web_path
      ? `<div class="pob-slot-thumb"><img src="${escAttr(it.image_web_path)}" alt="${escAttr(it.base || it.name)}" loading="lazy" /></div>`
      : `<div class="pob-slot-thumb"><span style="font-size:11px;color:var(--dim)">${escHtml((it.slot || slotLabel).slice(0, 2))}</span></div>`;
    const psSummary = rar === "unique"
      ? `传奇 · ${(it.explicits || []).length}词条`
      : `${(it.prefixes || []).length}前·${(it.suffixes || []).length}后`;
    return `
      <button class="pob-slot-card rarity-${escAttr(rar)} ${isSel ? "selected" : ""}" onclick="selectPobGearItem('${kind}', ${idx})">
        ${thumbHtml}
        <div style="min-width:0;flex:1;display:flex;flex-direction:column;gap:2px">
          <div style="display:flex;justify-content:space-between;gap:6px;font-size:11.5px;color:var(--dim)">
            <span>${escHtml(it.slot || slotLabel)}</span>
            <span class="mono-num">物等 ${it.item_level || 82}</span>
          </div>
          <div style="font-size:13px;font-weight:600;color:${titleColor};overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escHtml(it.name || it.base)}</div>
          <div style="font-size:11.5px;color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${escHtml(it.base || "")} · ${psSummary}</div>
        </div>
      </button>`;
  };

  let leftHtml = `<div class="pob-paperdoll-col">`;
  leftHtml += `<div><div class="forge-section-title"><span>人物穿戴装备栏（${eq.length} 件）</span><span style="color:var(--dim)">点击右侧检视前后缀与等阶</span></div><div class="pob-doll-grid">`;
  slotOrder.forEach(sl => { leftHtml += mkSlotBtn(sl, eqBySlot.get(sl), "equipment"); });
  extraEq.forEach(rec => { leftHtml += mkSlotBtn(rec.it.slot || "装备", rec, "equipment"); });
  leftHtml += `</div></div>`;

  if (jw.length) {
    leftHtml += `<div><div class="forge-section-title"><span>天赋盘镶嵌珠宝（${jw.length} 颗）</span></div><div class="pob-doll-grid">`;
    jw.forEach((it, idx) => { leftHtml += mkSlotBtn(it.slot || "珠宝", { it, idx }, "jewels"); });
    leftHtml += `</div></div>`;
  }
  if (fl.length) {
    leftHtml += `<div><div class="forge-section-title"><span>药剂与护符（${fl.length} 个）</span></div><div class="pob-doll-grid">`;
    fl.forEach((it, idx) => { leftHtml += mkSlotBtn(it.slot || "药剂", { it, idx }, "flasks"); });
    leftHtml += `</div></div>`;
  }
  leftHtml += `</div>`;

  // 右侧：当前选中装备/珠宝的原生 PoE2 详卡（含真实模型图 + 明确前/后缀分栏 + 精确 T1~Tn 徽标）
  const selArr = POB_SELECTED_GEAR?.kind === "jewels" ? jw : (POB_SELECTED_GEAR?.kind === "flasks" ? fl : eq);
  const selItem = POB_SELECTED_GEAR ? selArr[POB_SELECTED_GEAR.idx] : null;
  let rightHtml = `<div class="pob-inspector-col">`;
  if (selItem) {
    const rar = selItem.rarity || "rare";
    const rarZh = { normal: "普通", magic: "魔法", rare: "稀有", unique: "传奇" }[rar] || "稀有";
    const titleColor = rar === "unique" ? "var(--unique-text)" : (rar === "magic" ? "var(--mod-blue)" : "var(--gold-strong)");
    const kind = POB_SELECTED_GEAR.kind;
    const idx = POB_SELECTED_GEAR.idx;
    const maxSlot = rar === "magic" ? 1 : (rar === "normal" ? 0 : 3);
    const artHtml = selItem.image_web_path
      ? `<img class="pob-inspect-art" src="${escAttr(selItem.image_web_path)}" alt="${escAttr(selItem.name || selItem.base)}" />`
      : "";

    const renderAffixRow = (e, isUniqueRow = false) => {
      const cls = e.fractured ? "fractured" : (e.desecrated ? "desecrated" : "");
      const tags = [];
      if (e.fractured) tags.push("破裂锁");
      if (e.desecrated) tags.push("渎灵");
      if (!isUniqueRow && e.matched && e.level) tags.push(`物等 ${e.level}`);
      const tipParts = [];
      if (!isUniqueRow && e.tier > 0) tipParts.push(`第 ${e.tier} 阶${e.tier_total ? "/" + e.tier_total : ""}（1 阶最高）`);
      const tip = tipParts.length ? ` title="${escAttr(tipParts.join(" · "))}"` : "";
      const tBadge = (!isUniqueRow && Number(e.tier || 0) > 0)
        ? `<span class="tier-badge ${Number(e.tier) === 1 ? "tier-t1" : (Number(e.tier) === 2 ? "tier-t2" : "tier-low")}">${e.tier}阶</span>`
        : "";
      const rowStyle = isUniqueRow ? ' style="color:var(--unique-text)"' : "";
      return `<div class="forge-affix-row ${cls}"${rowStyle}${tip}><span style="display:inline-flex;align-items:center;gap:6px;min-width:0">${tBadge}<span>${escHtml(e.text || "")}</span></span>${tags.length ? `<span class="forge-affix-tag">${escHtml(tags.join(" · "))}</span>` : ""}</div>`;
    };

    let affixesHtml = "";
    if (rar === "unique") {
      affixesHtml = `
        <div class="forge-section-title" style="margin-bottom:4px"><span>传奇专属词缀（${(selItem.explicits || []).length}）</span></div>
        <div class="forge-affix-block">${(selItem.explicits || []).map(e => renderAffixRow(e, true)).join("") || '<div class="forge-slot-empty">无显性词缀</div>'}</div>`;
    } else {
      const pres = selItem.prefixes || [];
      const sufs = selItem.suffixes || [];
      const mkSection = (label, list) => {
        let h = `<div class="forge-section-title" style="margin-bottom:4px"><span>${label}（${list.length}${maxSlot ? " / " + maxSlot : ""}）</span></div><div class="forge-affix-block">`;
        h += list.map(e => renderAffixRow(e, false)).join("");
        for (let k = list.length; k < maxSlot; k++) {
          h += `<div class="forge-slot-empty">空余${label}槽位</div>`;
        }
        if (!list.length && maxSlot === 0) h += `<div class="forge-slot-empty">无${label}</div>`;
        h += `</div>`;
        return h;
      };
      affixesHtml = mkSection("前缀", pres) + mkSection("后缀", sufs);
    }

    rightHtml += `
      <div class="forge-item-card rarity-${escAttr(rar)}" style="max-width:none">
        <div class="forge-item-hdr">
          ${artHtml}
          <div class="forge-item-name" style="color:${titleColor}">${escHtml(selItem.name || selItem.base)}</div>
          <div class="forge-item-sub">${escHtml(selItem.slot || "")} · ${escHtml(selItem.base || "")}${selItem.category ? ` (${escHtml(fmtCatCn(selItem.category))})` : ""} · ${rarZh} · 物等 ${selItem.item_level || 82}${selItem.quality ? ` · 品质 +${selItem.quality}%` : ""}${selItem.sockets ? ` · ${selItem.sockets}孔` : ""}${selItem.corrupted ? " · 已腐化" : ""}</div>
        </div>
        <div class="forge-item-body">
          ${(selItem.runes || []).length ? `<div class="forge-runes-block">${selItem.runes.map(r => `<div class="forge-rune-row">[符文] ${escHtml(r)}</div>`).join("")}</div>` : ""}
          ${(selItem.implicits || []).length ? `<div class="forge-implicit-box">${selItem.implicits.map(x => `<div>${escHtml(x)}</div>`).join("")}</div>` : ""}
          ${affixesHtml}
        </div>
      </div>
      <div style="display:flex;flex-direction:column;gap:7px">
        <button class="btn btn-primary" onclick="sendPob2ItemToForge('${kind}', ${idx}, true)">送去做装台并生成分步蓝图</button>
        <div style="display:flex;gap:7px">
          <button class="btn btn-gold-outline" style="flex:1" onclick="sendPob2ItemToForge('${kind}', ${idx}, false)">仅装载进做装台模拟</button>
          <button class="btn" style="flex:1" onclick="askAiAboutPobItem('${kind}', ${idx})">智能评估这件装备</button>
        </div>
      </div>`;
  } else {
    rightHtml += `<div class="forge-bp-empty">点击左侧任意装备、珠宝或药剂槽位查看完整词缀、前后缀分栏、等阶与装备模型。</div>`;
  }
  rightHtml += `</div>`;
  root.innerHTML = leftHtml + rightHtml;
}

function selectPobGearItem(kind, idx) {
  POB_SELECTED_GEAR = { kind, idx };
  renderPobGearView();
}

function renderPobSkillsView() {
  const root = document.getElementById("pobwb-skills-root");
  if (!root) return;
  const d = window.POB2_PROFILE;
  const skills = d ? (d.skills || []) : [];
  if (!skills.length) {
    root.innerHTML = `
      <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:12px;padding:48px 20px;text-align:center">
        <div style="font-size:16px;font-weight:600;color:var(--text)">当前尚未导入角色技能连法</div>
        <div style="font-size:13px;color:var(--muted)">导入角色构筑分享码后，此处将完整展示全部主动技能与辅助宝石连线、等级与品质。</div>
        <button class="btn btn-primary" onclick="openPob2Modal(true)">立即导入角色构筑码</button>
      </div>`;
    return;
  }
  root.innerHTML = `
    <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;flex-wrap:wrap;gap:8px">
      <div style="font-size:13.5px;font-weight:600;color:var(--text)">已导入技能组（共 ${skills.length} 组）</div>
      <button class="btn btn-gold-outline" style="font-size:12px" onclick="askAiCheckAllPobSkills()">智能校验全部技能连法与精魂占用</button>
    </div>
    <div class="pob-grid" style="max-height:none">
      ${skills.map((sg, idx) => {
        const gems = sg.gems || [];
        return `
          <div class="pob-item-card">
            <div style="display:flex;justify-content:space-between;gap:8px;align-items:center;padding-bottom:6px;border-bottom:1px solid var(--border-subtle)">
              <strong style="color:var(--gem-teal);font-size:14px">${escHtml(sg.label || gems[0]?.name || "技能组")}</strong>
              <div style="display:flex;gap:5px;align-items:center">
                ${sg.slot ? `<span class="tag-pill">${escHtml(sg.slot)}</span>` : ""}
                <button class="btn" style="padding:2px 8px;font-size:12px" onclick="askAiCheckPobSkill(${idx})">智能评估</button>
              </div>
            </div>
            <div style="display:flex;flex-direction:column;gap:5px;margin-top:4px">
              ${gems.map(g => {
                const nm = typeof g === "string" ? g : (g.name || "");
                const lv = typeof g === "string" ? "" : `等级 ${g.level || 20}${Number(g.quality || 0) > 0 ? " · 品质 " + g.quality + "%" : ""}`;
                const sup = typeof g === "object" && g.is_support;
                const ic = (typeof g === "object" && g.icon_web_path) ? `<img class="pob-gem-icon" src="${escAttr(g.icon_web_path)}" alt="${escAttr(nm)}" loading="lazy" />` : "";
                return `<div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:4px 7px;border-radius:5px;background:var(--panel);font-size:12.5px;color:${sup ? "var(--muted)" : "var(--text)"}"><span style="display:inline-flex;align-items:center;gap:6px;min-width:0">${ic}<span>${sup ? "↳ 辅助 · " : "● 主动 · "}${escHtml(nm)}</span></span><span class="mono-num" style="color:var(--dim);flex-shrink:0">${escHtml(lv)}</span></div>`;
              }).join("")}
            </div>
          </div>`;
      }).join("")}
    </div>`;
}

function renderPobNotesView() {
  const root = document.getElementById("pobwb-notes-root");
  if (!root) return;
  const d = window.POB2_PROFILE;
  const ks = d?.keystones || [];
  const nots = d?.notables || [];
  root.innerHTML = `
    <div class="forge-bento-well">
      <div class="forge-section-title"><span>已点基石天赋（${ks.length}）</span></div>
      <div>${ks.length ? ks.map(x => `<span class="tag-pill" style="color:var(--gold-strong);border-color:var(--gold-border);margin:2px 5px 2px 0">${escHtml(x)}</span>`).join("") : '<span style="color:var(--dim);font-size:12.5px">暂无基石天赋</span>'}</div>
    </div>
    <div class="forge-bento-well">
      <div class="forge-section-title"><span>已点核心大点（${nots.length}）</span></div>
      <div>${nots.length ? nots.map(x => `<span class="tag-pill" style="margin:2px 5px 2px 0">${escHtml(x)}</span>`).join("") : '<span style="color:var(--dim);font-size:12.5px">暂无核心大点</span>'}</div>
    </div>
    <div class="forge-bento-well" style="flex:1">
      <div class="forge-section-title"><span>角色构筑笔记</span></div>
      <pre style="white-space:pre-wrap;font-size:13px;color:var(--muted);margin:0;line-height:1.65;font-family:var(--font-sans)">${escHtml(d?.notes || "暂无导入的角色构筑笔记。")}</pre>
    </div>`;
}

function renderPobWorkbench() {
  renderPobWorkbenchSidebar();
  if (POB_WB_VIEW === "items") renderPobGearView();
  else if (POB_WB_VIEW === "skills") renderPobSkillsView();
  else if (POB_WB_VIEW === "notes") renderPobNotesView();
}

function sendActiveBuildToAI() {
  if (window.POB2_PROFILE && window.POB2_PROFILE.ai_review_prompt) {
    sendPob2ToAiReview();
  } else {
    sendTreeToAIChat();
  }
}

function askAiAboutPobItem(kind, idx) {
  const d = window.POB2_PROFILE;
  if (!d) return;
  const arr = kind === "jewels" ? (d.jewels || []) : (kind === "flasks" ? (d.flasks || []) : (d.equipment || []));
  const it = arr[idx];
  if (!it) return;
  let psLines = "";
  if (it.rarity !== "unique") {
    const fmt = (m) => `${m.tier > 0 ? `[T${m.tier}/${m.tier_total || "?"}] ` : ""}${m.text || ""}`;
    const pTxt = (it.prefixes || []).map(fmt).join("；") || "无";
    const sTxt = (it.suffixes || []).map(fmt).join("；") || "无";
    psLines = `\n- 部位分类：${it.category || it.slot || "装备"} ｜ 物等：iLvl ${it.item_level || 82}\n- 已核验前缀（${(it.prefixes || []).length}/3）：${pTxt}\n- 已核验后缀（${(it.suffixes || []).length}/3）：${sTxt}\n`;
  }
  const prompt = `这是我从 PoB2 角色（${d.class_name || ""} ${d.ascendancy_name || ""}）中导出的一件【${it.slot || "装备"}】，请严格按下方已核验的前后缀与 T 级，结合 poe.ninja 实时市价（调 \`get_market_prices\`）帮我评估词缀强度、继续做装是否划算以及性价比最高的换装/做装建议：${psLines}\n\`\`\`text\n${it.raw || ""}\n\`\`\``;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

function _buildPobContextSummary(d) {
  if (!d) return "";
  const parts = [];
  const cls = [d.class_name, d.ascendancy_name].filter(Boolean).join(" / ");
  if (cls || d.level) parts.push(`- 角色：Lv.${d.level || "?"} ${cls || "未知职业"}`);
  const equips = (d.equipment || []).map(it => {
    const label = it.rarity === "unique" ? `${it.name}(${it.base || ""})` : `${it.base || it.name}`;
    return `${it.slot || ""}:${label}`;
  }).filter(Boolean);
  if (equips.length) parts.push(`- 核心穿戴装备：${equips.join(" ｜ ")}`);
  const flasks = (d.flasks || []).map(it => it.name || it.base).filter(Boolean);
  if (flasks.length) parts.push(`- 药剂与护符：${flasks.join("、")}`);
  const uniqJewels = (d.jewels || []).filter(j => j.rarity === "unique").map(j => j.name).filter(Boolean);
  if (uniqJewels.length) parts.push(`- 传奇珠宝：${uniqJewels.join("、")}`);
  const ks = (d.keystones || []).map(k => (typeof k === "string" ? k : k.name)).filter(Boolean);
  if (ks.length) parts.push(`- 已点基石：${ks.join("、")}`);
  return parts.length ? ("\n\n【当前 PoB2 角色背景（分析联动时请结合以下升华与暗金）】\n" + parts.join("\n")) : "";
}

function askAiCheckPobSkill(idx) {
  const d = window.POB2_PROFILE;
  const sg = d?.skills?.[idx];
  if (!sg) return;
  const list = (sg.gems || []).map(g => `${g.name}(Lv${g.level || 20})`).join(" + ");
  const ctx = _buildPobContextSummary(d);
  const prompt = `请使用 \`validate_skill_links\` 校验我这套成熟 PoB2 角色中这组技能连法的合法性与搭配逻辑，先解释原搭配为何这么选（含子技能触发/血统计数/升华凑色/暗金联动），再给进一步优化建议：\n- 槽位：${sg.slot || sg.label}\n- 连线：${list}${ctx}`;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

function askAiCheckAllPobSkills() {
  const d = window.POB2_PROFILE;
  if (!d || !(d.skills || []).length) return;
  const lines = d.skills.map(sg => {
    const slotTag = sg.granted_slot ? `${sg.granted_slot}·${sg.slot || sg.label}` : (sg.slot || sg.label);
    return `- [${slotTag}] ${(sg.gems || []).map(g => g.name).join(" + ")}`;
  }).join("\n");
  const ctx = _buildPobContextSummary(d);
  const prompt = `请帮我全面体检这套成熟 PoB2 角色的技能连法（务必使用 \`validate_skill_groups\` 一次性全量校验全部技能组、Meta 子技能、血统辅助计数、升华凑色与精魂/生命保留，并先完整拆解其核心联动逻辑再提可行的微调建议）：\n${lines}${ctx}`;
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) { inp.value = prompt; inp.focus(); }
  if (typeof sendChat === "function") sendChat();
}

function openPob2Modal(show) {
  const m = document.getElementById("pob2-modal");
  if (!m) return;
  m.classList.toggle("open", !!show);
  if (show) {
    if (window.POB2_PROFILE) renderPob2ProfileView();
    const inp = document.getElementById("pob2-input");
    if (inp && !window.POB2_PROFILE) inp.focus();
  }
}

function switchPob2Tab(tab) {
  POB2_ACTIVE_TAB = tab;
  ["equip", "jewels", "skills", "misc"].forEach(t => {
    document.getElementById("pob-tab-" + t)?.classList.toggle("active", t === tab);
  });
  renderPob2TabContent();
}

function renderPob2ProfileView() {
  const d = window.POB2_PROFILE;
  const view = document.getElementById("pob2-profile-view");
  const sumBar = document.getElementById("pob2-summary-bar");
  const statsBar = document.getElementById("pob2-stats-strip");
  if (!view || !d) return;

  view.style.display = "flex";
  const eqCnt = (d.equipment || []).length;
  const jwCnt = (d.jewels || []).length;
  const skCnt = (d.skills || []).length;
  const elEq = document.getElementById("pob-cnt-equip");
  const elJw = document.getElementById("pob-cnt-jewels");
  const elSk = document.getElementById("pob-cnt-skills");
  if (elEq) elEq.textContent = eqCnt;
  if (elJw) elJw.textContent = jwCnt;
  if (elSk) elSk.textContent = skCnt;

  if (sumBar) {
    sumBar.innerHTML = `
      <div>
        <strong style="color:var(--gold-strong);font-size:14.5px">${escHtml(d.class_name || "未知职业")}${d.ascendancy_name ? " · " + escHtml(d.ascendancy_name) : ""}</strong>
        <span class="mono-num" style="color:var(--muted);margin-left:8px;font-size:12px">等级 ${d.level || 90} · 命中天赋 ${d.matched_count || 0}/${d.total_pob_nodes || 0}</span>
      </div>
      <div style="display:flex;gap:6px;flex-wrap:wrap">
        <button class="btn" style="padding:5px 10px;font-size:12px" onclick="applyLoadedPob2ToTree()">重新点亮天赋盘</button>
        <button class="btn btn-primary" style="padding:5px 12px;font-size:12px" onclick="sendPob2ToAiReview()">智能全角色流派体检</button>
      </div>`;
  }

  if (statsBar) {
    const entries = Object.entries(d.stats || {});
    if (entries.length) {
      statsBar.style.display = "flex";
      statsBar.innerHTML = entries.map(([k, v]) => {
        const lbl = (_POB_STAT_LABELS[k] && _POB_STAT_LABELS[k][0]) || k;
        return `<span class="pob-stat-pill"><span style="color:var(--muted)">${escHtml(lbl)}</span><strong class="mono-num" style="color:var(--gold-strong)">${escHtml(_fmtPobNum(v, k))}</strong></span>`;
      }).join("");
    } else {
      statsBar.style.display = "none";
    }
  }
  renderPob2TabContent();
}

function _renderPobItemCardsHtml(list, sourceKind) {
  if (!list.length) {
    return `<div class="forge-bp-empty">该构筑分享码中未包含此类物品。</div>`;
  }
  return `<div class="pob-grid">` + list.map((it, idx) => {
    const rar = it.rarity || "rare";
    const titleColor = rar === "unique" ? "var(--unique-text)" : (rar === "magic" ? "var(--mod-blue)" : "var(--gold-strong)");
    const impHtml = (it.implicits || []).slice(0, 2).map(x => `<div class="pob-mod-line" style="color:#C2D0EC">${escHtml(x)}</div>`).join("");
    const exHtml = (it.explicits || []).slice(0, 6).map(e => {
      const cls = e.fractured ? "frac" : (e.desecrated ? "des" : "");
      const pre = e.fractured ? "[破裂] " : (e.desecrated ? "[渎灵] " : "");
      return `<div class="pob-mod-line ${cls}">${escHtml(pre + (e.text || ""))}</div>`;
    }).join("");
    const runeHtml = (it.runes || []).length ? `<div class="pob-mod-line" style="color:var(--gem-teal)">[符文] ${escHtml(it.runes.join(" / "))}</div>` : "";
    return `
      <div class="pob-item-card rarity-${escAttr(rar)}">
        <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:8px">
          <div style="min-width:0">
            <div style="font-size:12px;color:var(--dim)">${escHtml(it.slot || "槽位")} · 物等 ${it.item_level || 82}${it.quality ? " · +" + it.quality + "%" : ""}${it.corrupted ? " · 已腐化" : ""}</div>
            <div style="font-size:13.5px;font-weight:600;color:${titleColor}">${escHtml(it.name || it.base)}</div>
            ${it.base && it.base !== it.name ? `<div style="font-size:12px;color:var(--muted)">${escHtml(it.base)}</div>` : ""}
          </div>
          <div style="display:flex;flex-direction:column;gap:4px;flex-shrink:0">
            <button class="btn btn-gold-outline" style="padding:3px 8px;font-size:12px" onclick="sendPob2ItemToForge('${escAttr(sourceKind)}', ${idx}, false)">送去做装台</button>
            <button class="btn btn-primary" style="padding:3px 8px;font-size:12px" onclick="sendPob2ItemToForge('${escAttr(sourceKind)}', ${idx}, true)">分析做法</button>
          </div>
        </div>
        ${runeHtml}${impHtml}${exHtml}
      </div>`;
  }).join("") + `</div>`;
}

function renderPob2TabContent() {
  const box = document.getElementById("pob-pane-content");
  const d = window.POB2_PROFILE;
  if (!box || !d) return;

  if (POB2_ACTIVE_TAB === "equip") {
    box.innerHTML = _renderPobItemCardsHtml(d.equipment || [], "equipment");
  } else if (POB2_ACTIVE_TAB === "jewels") {
    box.innerHTML = _renderPobItemCardsHtml(d.jewels || [], "jewels");
  } else if (POB2_ACTIVE_TAB === "skills") {
    const skills = d.skills || [];
    if (!skills.length) {
      box.innerHTML = '<div class="forge-bp-empty">该构筑分享码中未包含技能组。</div>';
      return;
    }
    box.innerHTML = `<div class="pob-grid">` + skills.map(sg => {
      const gems = sg.gems || [];
      return `
        <div class="pob-item-card">
          <div style="display:flex;justify-content:space-between;gap:8px;align-items:center">
            <strong style="color:var(--gem-teal);font-size:13.5px">${escHtml(sg.label || gems[0]?.name || "技能组")}</strong>
            ${sg.slot ? `<span class="tag-pill">${escHtml(sg.slot)}</span>` : ""}
          </div>
          <div style="display:flex;flex-direction:column;gap:4px;margin-top:2px">
            ${gems.map(g => {
              const nm = typeof g === "string" ? g : (g.name || "");
              const lv = typeof g === "string" ? "" : `等级 ${g.level || 20}${Number(g.quality || 0) > 0 ? " 品质 " + g.quality + "%" : ""}`;
              const sup = typeof g === "object" && g.is_support;
              return `<div style="display:flex;justify-content:space-between;font-size:12.5px;color:${sup ? "var(--muted)" : "var(--text)"}"><span>${sup ? "↳ 辅助 · " : "● 主动 · "}${escHtml(nm)}</span><span class="mono-num" style="color:var(--dim)">${escHtml(lv)}</span></div>`;
            }).join("")}
          </div>
        </div>`;
    }).join("") + `</div>`;
  } else {
    const flasks = d.flasks || [];
    const fHtml = flasks.length
      ? `<div style="margin-bottom:10px"><div class="forge-section-title"><span>药剂与护符（${flasks.length}）</span></div>${_renderPobItemCardsHtml(flasks, "flasks")}</div>`
      : "";
    const nHtml = d.notes
      ? `<div class="forge-bento-well"><div class="forge-section-title"><span>角色构筑笔记</span></div><pre style="white-space:pre-wrap;font-size:12px;color:var(--muted);margin:0;max-height:200px;overflow-y:auto;font-family:var(--font-sans)">${escHtml(d.notes)}</pre></div>`
      : "";
    box.innerHTML = (fHtml + nHtml) || '<div class="forge-bp-empty">暂无药剂、护符或构筑笔记。</div>';
  }
}

function applyLoadedPob2ToTree() {
  const data = window.POB2_PROFILE;
  if (!data || !TREE.loaded) return;
  const rawStart = data.class_start_id || data.start_id || "";
  const targetStart = rawStart && TREE.nodes[rawStart] ? rawStart : "";
  const normClass = _normTreeClassName(data.class_name);
  if (targetStart) {
    setTreeClass(targetStart, false, normClass, data.ascendancy_name);
  } else if (normClass) {
    const g = TREE.classGroups.find(x => (x.names || []).some(nm => nm.includes(normClass) || normClass.includes(nm)));
    if (g) setTreeClass(g.start, false, g.names[0], data.ascendancy_name);
  }
  if (data.ascendancy_name) setTreeAsc(data.ascendancy_name, true);
  (data.asc_node_ids || data.asc_passives || []).forEach(id => {
    const n = TREE.nodes[id];
    if (n) {
      TREE.ascAlloc.add(id);
      if (n.vp && n.ve && !TREE.variantChoices[n.vp]) TREE.variantChoices[n.vp] = n.ve;
    }
  });
  (data.main_node_ids || data.passives || []).forEach(id => { if (TREE.nodes[id]) TREE.alloc.add(id); });
  treeOnBuildChanged(true);
  const focusIds = [...TREE.alloc, ...TREE.ascAlloc];
  if (focusIds.length > 1) treeFocusNodes(focusIds);
  treeToast(`已成功导入 ${data.matched_count} 个天赋节点、${(data.equipment || []).length} 件装备、${(data.jewels || []).length} 颗珠宝！`);
}

async function importPob2FromModal() {
  const raw = (document.getElementById("pob2-input")?.value || "").trim();
  const errBox = document.getElementById("pob2-error");
  const btn = document.getElementById("pob2-import-btn");
  if (!raw) {
    if (errBox) { errBox.style.display = "block"; errBox.textContent = "请先粘贴构筑分享链接或导出码"; }
    return;
  }
  if (btn) btn.disabled = true;
  if (errBox) errBox.style.display = "none";
  try {
    const resp = await fetch("/api/pob/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code_or_url: raw }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      if (errBox) { errBox.style.display = "block"; errBox.textContent = data.detail || "导入失败"; }
      return;
    }
    POB_SELECTED_GEAR = null;
    savePob2Profile(data);
    applyLoadedPob2ToTree();
    renderPob2ProfileView();
    // 若包含装备或珠宝，自动切到原生 PoB 构筑台的「装备与珠宝」视图并关闭弹窗，像原版 PoB 一样直接展示全角色！
    if ((data.equipment || []).length || (data.jewels || []).length) {
      openPob2Modal(false);
      switchPobWorkbenchView("items");
      treeToast(`已导入 ${data.class_name || "角色"}：${(data.equipment || []).length} 件装备 · ${(data.jewels || []).length} 颗珠宝 · ${(data.skills || []).length} 组技能`);
    }
  } catch (e) {
    if (errBox) { errBox.style.display = "block"; errBox.textContent = "请求失败：" + e.message; }
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function sendPob2ItemToForge(sourceKind, idx, autoBlueprint) {
  const d = window.POB2_PROFILE;
  if (!d) return;
  const arr = sourceKind === "jewels" ? (d.jewels || []) : (sourceKind === "flasks" ? (d.flasks || []) : (d.equipment || []));
  const pobItem = arr[idx];
  if (!pobItem) return;
  openPob2Modal(false);
  switchWorkspace("forge");
  if (window.ForgeSim && typeof ForgeSim.loadPobItem === "function") {
    await ForgeSim.ensureInit();
    await ForgeSim.loadPobItem(pobItem, !!autoBlueprint);
  }
}

async function exportPob2Code() {
  if (!TREE.loaded) return;
  const mainIds = [...TREE.alloc].filter(id => id !== TREE.startId);
  const ascIds = [...TREE.ascAlloc].filter(id => id !== TREE.ascStartId);
  try {
    const resp = await fetch("/api/pob/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        class_name: TREE.classKey || "",
        ascendancy_name: TREE.ascKey || "",
        level: Math.min(100, Math.max(1, mainIds.length + 1)),
        main_node_ids: mainIds,
        asc_node_ids: ascIds,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) { treeToast(data.detail || "导出构筑分享码失败", true); return; }
    if (navigator.clipboard && data.code) {
      await navigator.clipboard.writeText(data.code);
      treeToast(`已复制角色构筑分享码（${data.node_count} 节点），可直接粘贴进构筑器使用！`);
    } else {
      window.prompt("复制下方角色构筑分享码：", data.code || "");
    }
  } catch (e) {
    treeToast("导出失败：" + e.message, true);
  }
}

function sendPob2ToAiReview() {
  const d = window.POB2_PROFILE;
  if (!d || !d.ai_review_prompt) return;
  openPob2Modal(false);
  switchWorkspace("chat");
  const inp = document.getElementById("chat-input");
  if (inp) {
    inp.value = d.ai_review_prompt;
    inp.focus();
  }
  if (typeof sendChat === "function") sendChat();
}

/* ==================== 左侧：升华职业图鉴 ==================== */
let ASC_LIST = [];
async function ensureAscLoaded() {
  if (ASC_LIST.length) { renderAscList(); return; }
  const data = await fetch("/api/ascendancies").then(r => r.json());
  ASC_LIST = data.items || [];
  renderAscList();
}
function showAscList() {
  document.getElementById("asc-detail-mode").style.display = "none";
  document.getElementById("asc-list-mode").style.display = "flex";
}
function renderAscList() {
  showAscList();
  const q = (document.getElementById("asc-kw").value || "").trim().toLowerCase();
  const filtered = q
    ? ASC_LIST.filter(a => {
        const blob = `${a.name} ${a.english_name} ${a.base_class} ${(a.nodes || []).map(n => n.name + " " + (n.stats || []).join(" ")).join(" ")}`.toLowerCase();
        return blob.includes(q);
      })
    : ASC_LIST;
  document.getElementById("asc-meta").textContent = `共匹配 ${filtered.length} / ${ASC_LIST.length} 个升华职业（点击卡片查看完整升华节点与前置链）`;
  document.getElementById("asc-grid").innerHTML = filtered.map(a => {
    const notables = (a.nodes || []).filter(n => n.is_notable).slice(0, 3).map(n => String(n.name || "").replace(/[…\.]+$/g, ""));
    return `
      <div class="u-list-card" onclick="openAscDetail('${escAttr(a.slug)}')">
        ${a.icon_web_path ? `<img class="u-list-img" src="${escAttr(a.icon_web_path)}" loading="lazy" />` : ""}
        <div style="min-width:0;flex:1">
          <div class="u-list-name" style="color:var(--gold)">${escHtml(a.name)}</div>
          <div class="u-list-sub">${escHtml(a.base_class)} · ${a.node_count} 节点</div>
          <div class="u-list-preview">${notables.map(x => "• " + escHtml(x)).join("<br/>")}</div>
        </div>
      </div>`;
  }).join("");
}
function openAscDetail(slug) {
  const a = ASC_LIST.find(x => x.slug === slug);
  if (!a) return;
  document.getElementById("asc-list-mode").style.display = "none";
  document.getElementById("asc-detail-mode").style.display = "flex";
  const box = document.getElementById("asc-detail-container");
  box.innerHTML = `
    <div class="skill-card-main" style="border-color:#7c5a2b">
      <div class="skill-card-hdr" style="background:linear-gradient(180deg,#332512 0%,#1a1309 100%);border-bottom-color:#7c5a2b">
        ${a.icon_web_path ? `<img src="${escAttr(a.icon_web_path)}" style="border-color:var(--gold)" />` : ""}
        <div style="flex:1">
          <div style="font-size:18px;font-weight:700;color:var(--gold)">${escHtml(a.name)}</div>
          <div style="font-size:12px;color:#c9b48a;margin-top:2px">基础职业：${escHtml(a.base_class)} ｜ 共 ${a.node_count} 个升华节点</div>
        </div>
        <a href="${escAttr(a.url)}" target="_blank" style="font-size:12px;color:#70c8ff;text-decoration:none">编年史 ↗</a>
      </div>
      <div class="skill-card-body">
        ${(a.nodes || []).map(n => `
          <div style="padding:8px 10px;background:${n.is_notable ? "rgba(217,164,91,0.08)" : "var(--bg)"};border:1px solid ${n.is_notable ? "#6b502a" : "var(--border)"};border-radius:6px">
            <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;flex-wrap:wrap">
              <strong style="color:${n.is_notable ? "var(--gold)" : "#b5bdd1"}">${n.is_notable ? "★ " : "· "}${escHtml(n.name)}</strong>
              <span style="font-size:11px;color:var(--muted)">深度 ${n.depth}${n.prereqs && n.prereqs.length ? " ｜ 前置：" + escHtml(n.prereqs.join(" → ")) : " ｜ 直连起点"}</span>
            </div>
            <div style="margin-top:4px;color:var(--mod-blue);font-size:12.5px">${(n.stats || []).map(s => escHtml(s).replace(/\n/g, "<br/>")).join("<br/>")}</div>
          </div>
        `).join("")}
      </div>
    </div>`;
  document.getElementById("asc-detail-mode").scrollTop = 0;
}

/* ==================== 右侧：液化情感与涂油配方 ==================== */
let ANOINT_DATA = { loaded: false, emotions: [], anoints: [] };
async function ensureAnointsLoaded() {
  if (ANOINT_DATA.loaded) { renderAnoints(); return; }
  const data = await fetch("/api/anoints").then(r => r.json());
  ANOINT_DATA = { loaded: true, emotions: data.emotions || [], anoints: data.anoints || [] };
  document.getElementById("an-emotions-box").innerHTML =
    `<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:6px">` +
    ANOINT_DATA.emotions.map(e => `
      <div style="display:flex;gap:8px;padding:6px;background:var(--bg);border:1px solid var(--border);border-radius:6px;font-size:11.5px">
        ${e.icon_web_path ? `<img src="${escAttr(e.icon_web_path)}" style="width:28px;height:28px;object-fit:contain;flex-shrink:0" />` : ""}
        <div style="min-width:0"><strong style="color:var(--gold)">${escHtml(e.name)}</strong><div style="color:var(--muted);margin-top:2px">${(e.effects || []).slice(0, 2).map(x => escHtml(x)).join("<br/>")}</div></div>
      </div>`).join("") + `</div>`;
  renderAnoints();
}
function toggleEmotionItems() {
  const box = document.getElementById("an-emotions-box");
  box.style.display = box.style.display === "none" ? "block" : "none";
}
function renderAnoints() {
  if (!ANOINT_DATA.loaded) return;
  const kw = (document.getElementById("an-kw").value || "").trim().toLowerCase();
  const emoStr = (document.getElementById("an-emo").value || "").trim().toLowerCase();
  const only = document.getElementById("an-only").checked;
  const kws = kw ? kw.split(/\s+/).filter(Boolean) : [];
  const emos = emoStr ? emoStr.split(/\s+/).filter(Boolean) : [];

  const list = ANOINT_DATA.anoints.filter(a => {
    if (only && !a.anoint_only) return false;
    if (kws.length) {
      const blob = `${a.name} ${a.english_name} ${(a.stats || []).join(" ")}`.toLowerCase();
      if (!kws.every(k => blob.includes(k))) return false;
    }
    if (emos.length) {
      const full = (a.emotions_full || []).map(x => x.toLowerCase());
      const used = full.map(() => false);
      for (const want of emos) {
        const idx = full.findIndex((f, i) => !used[i] && f.includes(want));
        if (idx < 0) return false;
        used[idx] = true;
      }
    }
    return true;
  });

  document.getElementById("an-meta").textContent =
    `共命中 ${list.length} / ${ANOINT_DATA.anoints.length} 条涂油配方` + (list.length > 100 ? "（显示前 100 条，请输入关键词缩小范围）" : "");

  document.getElementById("an-tbody").innerHTML = list.slice(0, 100).map(a => `
    <tr>
      <td><strong style="color:${a.anoint_only ? "#ff9e7d" : "var(--gold)"}">${escHtml(a.name)}</strong>${a.anoint_only ? '<div style="font-size:10px;color:#ff9e7d">★ 仅涂油专属</div>' : ""}</td>
      <td style="color:#7be3db">${(a.emotions_full || []).map(e => `<span class="tag-pill" style="color:#7be3db;border-color:#2b555c">${escHtml(e)}</span>`).join("")}</td>
      <td style="color:var(--mod-blue)">${(a.stats || []).map(s => escHtml(s)).join("<br/>")}</td>
    </tr>`).join("");
}

/* ---------- 伤害公式与 AI 对话上下文联动 ---------- */
(function hookFormulaIntoTreeAI() {
  if (typeof window.collectTreeContextForAI === "function") {
    const _origCollect = window.collectTreeContextForAI;
    window.collectTreeContextForAI = function () {
      const ctx = _origCollect.apply(this, arguments);
      if (!ctx) return ctx;
      if (window.PoE2TreeFormula && typeof window.PoE2TreeFormula.getAiContextPayload === "function") {
        const fm = window.PoE2TreeFormula.getAiContextPayload();
        if (fm) ctx.custom_formula = fm;
      }
      return ctx;
    };
  }
  if (typeof window.sendTreeToAIChat === "function") {
    const _origSend = window.sendTreeToAIChat;
    window.sendTreeToAIChat = function () {
      _origSend.apply(this, arguments);
      if (window.PoE2TreeFormula && typeof window.PoE2TreeFormula.getAiPromptBlock === "function") {
        const block = window.PoE2TreeFormula.getAiPromptBlock();
        const inp = document.getElementById("chat-input");
        if (block && inp && !inp.value.includes("【当前自定义伤害公式】")) {
          inp.value = (inp.value ? inp.value.trimEnd() + "\n\n" : "") + block;
        }
      }
    };
  }
})();

init();
