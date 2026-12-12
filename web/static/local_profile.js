// 每个账号一个浏览器数据库。按会话写入，避免另一个标签页覆盖整个历史。
let privateDB = null;
let privatePrefs = {};
let profileReady = false;

function deviceKey(key) { return `${key}:${CURRENT_USER?.id ?? 'guest'}`; }
function adoptOldBuilds() {
  if (!CURRENT_USER) return;
  try {
    const keys = ['p2f.tree.build.v1', 'p2f_pob2_profile'].filter(key =>
      localStorage.getItem(key) && !localStorage.getItem(deviceKey(key)));
    if (!keys.length || !confirm('当前浏览器有旧版天赋或角色档案。确认属于你，并迁移到当前账号的本机空间？')) return;
    for (const key of keys) {
      localStorage.setItem(deviceKey(key), localStorage.getItem(key));
      localStorage.removeItem(key);
    }
  } catch (_) { localWarning(); }
}
function localTags() { return privatePrefs.unique_tags || {}; }
function localTagNames() { return [...new Set(Object.values(localTags()).flat())].sort(); }

function openPrivateDB(uid) {
  return new Promise((resolve, reject) => {
    const req = indexedDB.open(`poe2lab.private.v1.${uid}`, 1);
    req.onupgradeneeded = () => req.result.createObjectStore('items');
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
  });
}

function localTransaction(db, mode, action) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction('items', mode);
    tx.onabort = () => reject(tx.error || new Error('本地保存失败'));
    let result;
    tx.oncomplete = () => resolve(result?.result);
    try { result = action(tx.objectStore('items')); }
    catch (err) { tx.abort(); reject(err); }
  });
}

function readLocal(db, key) {
  return localTransaction(db, 'readonly', store => store.get(key));
}

function localWarning() {
  const el = document.getElementById('storage-warning');
  el.hidden = false;
  el.textContent = '本地保存失败，请检查浏览器存储权限和可用空间。刷新前请导出数据。';
}

async function savePrefs(change) {
  const db = privateDB;
  const next = {...privatePrefs, ...change};
  try {
    await localTransaction(db, 'readwrite', store => store.put(next, 'prefs'));
    if (db !== privateDB) return false;
    privatePrefs = next;
    return true;
  } catch (_) { localWarning(); return false; }
}

function writeConversation(conv) {
  if (!CURRENT_USER || !conv || !conversations.includes(conv)) return;
  conv.updated_at = new Date().toISOString();
  return localTransaction(privateDB, 'readwrite', store => store.put(conv, 'chat:' + conv.id)).catch(localWarning);
}

function legacyConversation(c) {
  return {...c, messages: c.messages.map(m => ({
    role: m.role, content: m.content, toolTrace: m.tool_trace, toolSkills: m.tool_skills,
    routeInfo: m.route_info, expertTrace: m.expert_trace, passivePath: m.passive_path,
    elapsedSec: m.elapsed_sec, billing: m.role === 'assistant' ? {
      cost_cny: m.cost_cny, prompt_tokens: m.prompt_tokens, cached_tokens: m.cached_tokens,
      completion_tokens: m.completion_tokens, model_slug: m.model_slug,
    } : null,
  }))};
}

async function migrateLegacy(db, uid) {
  const resp = await fetch('/api/user/legacy', {cache: 'no-store'});
  if (!resp.ok) throw new Error('旧记录暂时无法获取');
  const data = await resp.json();
  if (!data.digest || uid !== data.user_id || CURRENT_USER?.id !== uid) return;
  if (await readLocal(db, 'receipt') !== data.digest) {
    const old = data.preferences;
    if ((data.conversations.length || old.custom_logic != null || Object.keys(old.settings || {}).length || Object.keys(old.unique_tags || {}).length)
        && !confirm(`发现 ${data.conversations.length} 个旧对话和个人设置。迁移到当前浏览器并清除服务器上的旧记录？请使用常用设备，勿在无痕窗口操作。取消后下次登录再迁移。`)) return;
    const chats = data.conversations.map(legacyConversation);
    const prefs = {...old, ...await readLocal(db, 'prefs')};
    await localTransaction(db, 'readwrite', store => {
      for (const chat of chats) store.put(chat, 'chat:' + chat.id);
      store.put(prefs, 'prefs');
    });
    for (const chat of chats) {
      if (JSON.stringify(await readLocal(db, 'chat:' + chat.id)) !== JSON.stringify(chat)) throw new Error('对话校验失败');
    }
    if (JSON.stringify(await readLocal(db, 'prefs')) !== JSON.stringify(prefs)) throw new Error('设置校验失败');
    await localTransaction(db, 'readwrite', store => store.put(data.digest, 'receipt'));
  }
  if (CURRENT_USER?.id !== uid) return;
  const ack = await fetch('/api/user/legacy/ack', {method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({digest: data.digest})});
  if (!ack.ok) throw new Error('旧记录未清理');
}

async function openLocalProfile() {
  const uid = CURRENT_USER.id;
  const db = await openPrivateDB(uid);
  if (CURRENT_USER?.id !== uid) { db.close(); return []; }
  privateDB = db;
  try { await migrateLegacy(db, uid); }
  catch (_) {
    const el = document.getElementById('storage-warning');
    el.hidden = false;
    el.textContent = '旧数据迁移未完成，请检查存储空间和网络，再刷新重试。';
  }
  privatePrefs = await readLocal(db, 'prefs') || {};
  const list = await localTransaction(db, 'readonly', store => store.getAll(IDBKeyRange.bound('chat:', 'chat;')));
  return list.sort((a,b) => b.updated_at.localeCompare(a.updated_at));
}

function exportPrivateData() {
  if (!CURRENT_USER || !profileReady) return;
  const data = {version: 1, conversations, preferences: privatePrefs,
    tree: localStorage.getItem(deviceKey('p2f.tree.build.v1')), pob: localStorage.getItem(deviceKey('p2f_pob2_profile'))};
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], {type:'application/json'}));
  link.download = `poe2lab-${new Date().toISOString().slice(0,10)}.json`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}
