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
