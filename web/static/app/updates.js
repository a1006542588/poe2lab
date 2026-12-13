let LAST_UPDATE_INFO = null;

async function checkAppUpdate(silent = false) {
  const btn = document.getElementById("upd-check-btn");
  const applyBtn = document.getElementById("upd-apply-btn");
  const badge = document.getElementById("upd-latest-badge");
  const st = document.getElementById("upd-status");
  const notes = document.getElementById("upd-notes");
  const pill = document.getElementById("update-pill-btn");

  if (!silent && btn) btn.disabled = true;
  if (!silent && st) st.textContent = "正在连接 GitHub 检查最新版本…";

  try {
    const info = await fetch("/api/update_check").then(r => r.json());
    LAST_UPDATE_INFO = info;
    if (!info.ok) {
      if (!silent && st) st.innerHTML = `<span style="color:var(--danger)">${escHtml(info.error || "检查失败")}</span>`;
      return;
    }
    document.getElementById("upd-cur-ver").textContent = "v" + info.current_version;
    if (info.has_update) {
      badge.innerHTML = `→ 最新 <strong style="color:var(--ok)">v${escHtml(info.latest_version)}</strong>`;
      applyBtn.style.display = "inline-flex";
      const sizeMb = info.asset_size ? `（约 ${(info.asset_size / 1048576).toFixed(1)} MB）` : "";
      st.innerHTML = `发现新版本 <strong>${escHtml(info.release_name)}</strong>${sizeMb}，点击「一键更新并重启」自动升级，或前往 <a href="${escAttr(info.release_url)}" target="_blank" style="color:var(--gold-strong)">GitHub Release</a>。`;
      if (info.release_notes) {
        notes.style.display = "block";
        notes.textContent = info.release_notes;
      }
      if (pill) {
        pill.style.display = "inline-flex";
        pill.textContent = `发现新版 v${info.latest_version} · 一键更新`;
      }
      if (silent && sessionStorage.getItem("poe2_later_ver") !== info.latest_version) {
        openUpdateAnnounceModal(info);
      }
    } else {
      badge.innerHTML = `<span class="badge-ok">已是最新（线上 v${escHtml(info.latest_version)}）</span>`;
      applyBtn.style.display = "none";
      notes.style.display = "none";
      if (!silent) st.innerHTML = `<span class="badge-ok">当前已是最新版本，无需更新。</span>`;
      if (pill) pill.style.display = "none";
    }
  } catch (e) {
    if (!silent && st) st.innerHTML = `<span style="color:var(--danger)">检查失败：${escHtml(e.message)}</span>`;
  } finally {
    if (!silent && btn) btn.disabled = false;
  }
}

function openUpdateAnnounceModal(info) {
  const modal = document.getElementById("update-announce-modal");
  if (!modal || !info) return;
  const verEl = document.getElementById("upd-ann-ver");
  const metaEl = document.getElementById("upd-ann-meta");
  const notesEl = document.getElementById("upd-ann-notes");
  if (verEl) verEl.textContent = `v${info.current_version} → v${info.latest_version}`;
  if (metaEl) {
    const sizeMb = info.asset_size ? ` · 约 ${(info.asset_size / 1048576).toFixed(1)} MB` : "";
    metaEl.innerHTML = `<strong>${escHtml(info.release_name || ("v" + info.latest_version))}</strong><span style="color:var(--muted)">${escHtml(sizeMb)}</span>`;
  }
  if (notesEl) {
    notesEl.textContent = (info.release_notes || "").trim() || "暂无详细更新日志，可点击下方「立即更新」或前往 GitHub Release 查看。";
  }
  modal.classList.add("open");
}

function dismissUpdateAnnounce() {
  const modal = document.getElementById("update-announce-modal");
  if (modal) modal.classList.remove("open");
  if (LAST_UPDATE_INFO && LAST_UPDATE_INFO.latest_version) {
    try { sessionStorage.setItem("poe2_later_ver", LAST_UPDATE_INFO.latest_version); } catch (e) {}
  }
}

function confirmUpdateNow() {
  const modal = document.getElementById("update-announce-modal");
  if (modal) modal.classList.remove("open");
  openSettings(true);
  switchSettingsPane("stats");
  applyAppUpdate();
}

async function createDesktopShortcut() {
  const btn = document.getElementById("shortcut-create-btn");
  const st = document.getElementById("shortcut-status");
  if (btn) btn.disabled = true;
  if (st) st.textContent = "正在识别系统并生成桌面启动图标…";
  try {
    const res = await fetch("/api/create_shortcut", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
    }).then(r => r.json());
    if (res.ok) {
      if (st) st.innerHTML = `<span class="badge-ok">${escHtml(res.message || "已创建桌面图标")}</span><div class="mono-num" style="margin-top:4px;font-size:11px;color:var(--muted);word-break:break-all">${escHtml(res.path || "")}</div>`;
    } else {
      if (st) st.innerHTML = `<span style="color:var(--danger)">创建失败：${escHtml(res.error || "未知错误")}</span>`;
    }
  } catch (e) {
    if (st) st.innerHTML = `<span style="color:var(--danger)">创建失败：${escHtml(e.message)}</span>`;
  } finally {
    if (btn) btn.disabled = false;
  }
}

async function applyAppUpdate() {
  const applyBtn = document.getElementById("upd-apply-btn");
  const checkBtn = document.getElementById("upd-check-btn");
  const st = document.getElementById("upd-status");
  const preserve = document.getElementById("upd-preserve").checked;

  applyBtn.disabled = true;
  checkBtn.disabled = true;
  st.textContent = "正在启动更新任务…";

  try {
    const startRes = await fetch("/api/update_apply", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        download_url: LAST_UPDATE_INFO ? LAST_UPDATE_INFO.download_url : "",
        preserve_user_files: preserve,
      }),
    }).then(r => r.json());

    if (!startRes.ok) {
      st.innerHTML = `<span style="color:var(--danger)">${escHtml(startRes.error || "启动更新失败")}</span>`;
      applyBtn.disabled = false;
      checkBtn.disabled = false;
      return;
    }

    const timer = setInterval(async () => {
      try {
        const s = await fetch("/api/update_status").then(r => r.json());
        if (s.status) st.textContent = s.status;
        if (s.error) {
          clearInterval(timer);
          st.innerHTML = `<span style="color:var(--danger)">更新失败：${escHtml(s.error)}</span>`;
          applyBtn.disabled = false;
          checkBtn.disabled = false;
          return;
        }
        if (s.done) {
          clearInterval(timer);
          st.innerHTML = `<span class="badge-ok">${escHtml(s.status || "更新完成，正在自动刷新页面…")}</span>`;
          // 等待后端热重启完成后自动刷新页面
          let retries = 0;
          const waitAlive = setInterval(async () => {
            retries++;
            try {
              const r = await fetch("/api/config", { cache: "no-store" });
              if (r.ok && retries >= 2) {
                clearInterval(waitAlive);
                location.reload();
              }
            } catch (_) {}
            if (retries > 25) {
              clearInterval(waitAlive);
              st.innerHTML = `<span class="badge-ok">更新已完成，请手动刷新页面。</span>`;
            }
          }, 800);
        }
      } catch (_) {
        // 服务正在重启瞬间可能短暂断连，继续等待恢复
      }
    }, 600);
  } catch (e) {
    st.innerHTML = `<span style="color:var(--danger)">更新请求异常：${escHtml(e.message)}</span>`;
    applyBtn.disabled = false;
    checkBtn.disabled = false;
  }
}
