function formatCny(val, digits = 4) {
  const n = Number(val || 0);
  return "¥" + (Number.isFinite(n) ? n.toFixed(digits) : "0.0000");
}

function renderAuthUI() {
  const guest = document.getElementById("acct-guest");
  const logged = document.getElementById("acct-logged");
  if (!guest || !logged) return;
  if (!CURRENT_USER) {
    guest.style.display = "flex";
    logged.style.display = "none";
    const ragAdm = document.getElementById("rag-admin-panel");
    if (ragAdm) ragAdm.style.display = "none";
    return;
  }
  guest.style.display = "none";
  logged.style.display = "flex";
  document.getElementById("acct-username").textContent = CURRENT_USER.username + (CURRENT_USER.role === "admin" ? " [管理员]" : "");
  const balEl = document.getElementById("acct-balance");
  balEl.textContent = formatCny(CURRENT_USER.balance_cny, 2);
  balEl.title = `精确余额：${formatCny(CURRENT_USER.balance_cny, 4)}（点击打开钱包与账单）`;
  balEl.classList.toggle("low", Number(CURRENT_USER.balance_cny || 0) < 0.2);
  const adm = document.getElementById("acct-admin-link");
  if (adm) adm.style.display = CURRENT_USER.role === "admin" ? "inline-flex" : "none";
  const ragAdm = document.getElementById("rag-admin-panel");
  if (ragAdm) ragAdm.style.display = CURRENT_USER.role === "admin" ? "block" : "none";
  if (window.PoE2FX) window.PoE2FX.updateOrbs({ balanceCny: CURRENT_USER.balance_cny });
}

function renderCloudModelsUI() {
  const sel = document.getElementById("cloud-model-sel");
  const tbody = document.getElementById("cloud-models-tbody");
  if (sel) {
    if (!CLOUD_MODELS.length) {
      sel.innerHTML = '<option value="">暂未配置模型</option>';
    } else {
      if (!CLOUD_MODELS.some(m => m.slug === ACTIVE_MODEL_SLUG)) {
        const def = CLOUD_MODELS.find(m => m.is_default) || CLOUD_MODELS[0];
        ACTIVE_MODEL_SLUG = def ? def.slug : "";
      }
      sel.innerHTML = CLOUD_MODELS.map(m =>
        `<option value="${escAttr(m.slug)}">${escHtml(m.display_name)}</option>`
      ).join("");
      sel.value = ACTIVE_MODEL_SLUG;
    }
  }
  const activeObj = CLOUD_MODELS.find(m => m.slug === ACTIVE_MODEL_SLUG);
  const badge = document.getElementById("model-badge");
  if (badge) {
    badge.textContent = activeObj
      ? `${activeObj.display_name} · ¥${activeObj.input_price_cny_per_1m}/¥${activeObj.output_price_cny_per_1m}`
      : "";
  }
  if (tbody) {
    if (!CLOUD_MODELS.length) {
      tbody.innerHTML = '<tr><td colspan="5" style="color:var(--muted)">管理员暂未启用任何模型</td></tr>';
    } else {
      tbody.innerHTML = CLOUD_MODELS.map(m => `
        <tr>
          <td><strong>${escHtml(m.display_name || "MidCode")}</strong><div style="font-size:11px;color:var(--dim)">${escHtml(m.description || "MidCode 专属流放之路 2 推理引擎")}</div></td>
          <td class="mono-num">¥${Number(m.input_price_cny_per_1m).toFixed(2)}</td>
          <td class="mono-num">¥${Number(m.cached_input_price_cny_per_1m).toFixed(2)}</td>
          <td class="mono-num">¥${Number(m.output_price_cny_per_1m).toFixed(2)}</td>
          <td>${m.configured ? '<span class="badge-ok">可用</span>' : '<span style="color:var(--danger)">待配密钥</span>'}</td>
        </tr>
      `).join("");
    }
  }
}

function onCloudModelChange() {
  const sel = document.getElementById("cloud-model-sel");
  if (!sel) return;
  ACTIVE_MODEL_SLUG = sel.value;
  localStorage.setItem("poe2_cloud_model_slug", ACTIVE_MODEL_SLUG);
  renderCloudModelsUI();
}

function openAuthModal(mode = "login") {
  document.getElementById("auth-error").textContent = "";
  document.getElementById("auth-modal").classList.add("open");
  switchAuthMode(mode);
}

function closeAuthModal() {
  document.getElementById("auth-modal").classList.remove("open");
}

function switchAuthMode(mode) {
  const isReg = mode === "register";
  document.getElementById("auth-tab-login").classList.toggle("active", !isReg);
  document.getElementById("auth-tab-register").classList.toggle("active", isReg);
  document.getElementById("auth-login-form").style.display = isReg ? "none" : "block";
  document.getElementById("auth-register-form").style.display = isReg ? "block" : "none";
  document.getElementById("auth-error").textContent = "";
  if (isReg) {
    const tip = document.getElementById("reg-bonus-tip");
    if (tip) tip.textContent = `新用户注册即赠 ¥${Number(SITE_INFO.new_user_quota_cny || 5).toFixed(2)} 体验额度，私人对话和设置保存在当前浏览器。`;
    const invLbl = document.getElementById("reg-invite-label");
    if (invLbl) invLbl.textContent = SITE_INFO.require_invite_code ? "邀请码（必填）" : "邀请码（选填）";
    const needEmail = !!SITE_INFO.require_email_verification;
    const emailLbl = document.getElementById("reg-email-label");
    const emailInp = document.getElementById("reg-email");
    const emailCodeWrap = document.getElementById("reg-email-code-wrap");
    const capLbl = document.getElementById("reg-captcha-label");
    if (emailLbl) emailLbl.textContent = needEmail ? "电子邮箱（必填，用于接收 6 位验证码）" : "邮箱（选填）";
    if (emailInp) emailInp.placeholder = needEmail ? "请输入真实邮箱（支持 QQ / 163 / Gmail 等）" : "选填，便于找回或登录";
    if (emailCodeWrap) emailCodeWrap.style.display = needEmail ? "block" : "none";
    if (capLbl) capLbl.textContent = needEmail ? "图形验证码（发送邮箱验证码前必填，点击刷新）" : "算术验证码（点击图片刷新）";
    const capWrap = document.getElementById("reg-captcha-wrap");
    if (capWrap) capWrap.style.display = SITE_INFO.enable_captcha ? "block" : "none";
    if (SITE_INFO.enable_captcha) refreshCaptcha();
  }
}

let _EMAIL_CODE_TIMER = null;
function startEmailCodeCooldown(seconds) {
  const btn = document.getElementById("reg-send-code-btn");
  if (!btn) return;
  if (_EMAIL_CODE_TIMER) clearInterval(_EMAIL_CODE_TIMER);
  let left = Math.max(1, Number(seconds || 60));
  btn.disabled = true;
  btn.textContent = `${left}s 后重发`;
  _EMAIL_CODE_TIMER = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      clearInterval(_EMAIL_CODE_TIMER);
      _EMAIL_CODE_TIMER = null;
      btn.disabled = false;
      btn.textContent = "重新发送";
    } else {
      btn.textContent = `${left}s 后重发`;
    }
  }, 1000);
}

async function sendRegEmailCode() {
  const errEl = document.getElementById("auth-error");
  const tipEl = document.getElementById("reg-email-code-tip");
  const email = document.getElementById("reg-email").value.trim();
  const captcha_answer = document.getElementById("reg-captcha-ans").value.trim();
  if (!email || !email.includes("@")) {
    errEl.textContent = "请先填写有效的电子邮箱地址";
    return;
  }
  if (SITE_INFO.enable_captcha && !captcha_answer) {
    errEl.textContent = "请先输入上方图形验证码结果，再发送邮箱验证码";
    return;
  }
  errEl.textContent = "";
  if (tipEl) tipEl.textContent = "";
  const btn = document.getElementById("reg-send-code-btn");
  btn.disabled = true;
  btn.textContent = "发送中…";
  try {
    const resp = await fetch("/api/auth/send-email-code", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email,
        captcha_id: CURRENT_CAPTCHA_ID,
        captcha_answer,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      errEl.textContent = data.detail || "发送验证码失败";
      btn.disabled = false;
      btn.textContent = "发送验证码";
      if (SITE_INFO.enable_captcha) refreshCaptcha();
      return;
    }
    if (tipEl) tipEl.textContent = data.message || "验证码已发送，请查收邮箱（含垃圾箱）";
    startEmailCodeCooldown(data.cooldown_seconds || SITE_INFO.email_code_cooldown_seconds || 60);
  } catch (e) {
    errEl.textContent = "网络错误：" + e.message;
    btn.disabled = false;
    btn.textContent = "发送验证码";
  }
}

async function refreshCaptcha() {
  try {
    const res = await fetch("/api/auth/captcha").then(r => r.json());
    CURRENT_CAPTCHA_ID = res.captcha_id || "";
    if (typeof res.require_email_verification === "boolean") {
      SITE_INFO.require_email_verification = res.require_email_verification;
    }
    const box = document.getElementById("reg-captcha-svg");
    if (box) box.innerHTML = res.svg || "";
  } catch (_) {}
}

async function submitLogin() {
  const errEl = document.getElementById("auth-error");
  const username = document.getElementById("login-username").value.trim();
  const password = document.getElementById("login-password").value;
  if (!username || !password) { errEl.textContent = "请输入用户名和密码"; return; }
  errEl.textContent = "";
  const btn = document.getElementById("login-submit-btn");
  btn.disabled = true;
  try {
    const resp = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ username, password }),
    });
    const data = await resp.json();
    if (!resp.ok) { errEl.textContent = data.detail || "登录失败"; return; }
    location.reload();
  } catch (e) {
    errEl.textContent = "网络错误：" + e.message;
  } finally {
    btn.disabled = false;
  }
}

async function submitRegister() {
  const errEl = document.getElementById("auth-error");
  const username = document.getElementById("reg-username").value.trim();
  const email = document.getElementById("reg-email").value.trim();
  const email_code = (document.getElementById("reg-email-code")?.value || "").trim();
  const password = document.getElementById("reg-password").value;
  const invite_code = document.getElementById("reg-invite").value.trim();
  const captcha_answer = document.getElementById("reg-captcha-ans").value.trim();
  if (!username || !password) { errEl.textContent = "请填写用户名和密码"; return; }
  if (SITE_INFO.require_email_verification) {
    if (!email || !email.includes("@")) { errEl.textContent = "请填写有效的电子邮箱"; return; }
    if (!/^\d{6}$/.test(email_code)) { errEl.textContent = "请先发送并填写 6 位邮箱验证码"; return; }
  }
  errEl.textContent = "";
  const btn = document.getElementById("reg-submit-btn");
  btn.disabled = true;
  try {
    const resp = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username,
        email: email || null,
        email_code,
        password,
        invite_code,
        captcha_id: CURRENT_CAPTCHA_ID,
        captcha_answer,
      }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      errEl.textContent = data.detail || "注册失败";
      if (!SITE_INFO.require_email_verification && SITE_INFO.enable_captcha) refreshCaptcha();
      return;
    }
    location.reload();
  } catch (e) {
    errEl.textContent = "网络错误：" + e.message;
  } finally {
    btn.disabled = false;
  }
}

async function doLogout() {
  if (isBusy) stopChat();
  const response = await fetch('/api/auth/logout', {method:'POST'});
  if (response.ok) location.reload();
}

async function openWalletModal(open) {
  const modal = document.getElementById("wallet-modal");
  modal.classList.toggle("open", open);
  if (!open) return;
  if (!CURRENT_USER) { openAuthModal("login"); return; }
  document.getElementById("redeem-msg").textContent = "";
  document.getElementById("pw-msg").textContent = "";
  await loadWalletData();
}

async function loadWalletData() {
  try {
    const resp = await fetch("/api/user/wallet");
    if (!resp.ok) return;
    const data = await resp.json();
    document.getElementById("w-balance").textContent = formatCny(data.balance_cny, 4);
    document.getElementById("w-spent").textContent = formatCny(data.total_spent_cny, 4);
    document.getElementById("w-reqs").textContent = String(data.total_requests || 0);
    if (CURRENT_USER) {
      CURRENT_USER.balance_cny = data.balance_cny;
      renderAuthUI();
    }
    const typeMap = { register_bonus: "注册赠额", chat_cost: "智能对话消费", redeem_code: "卡密充值", admin_adjust: "管理员调额" };
    const lBody = document.getElementById("w-ledger-body");
    lBody.innerHTML = (data.ledger || []).length
      ? data.ledger.map(x => `
          <tr>
            <td class="mono-num" style="white-space:nowrap">${escHtml((x.created_at || "").slice(0, 19).replace("T", " "))}</td>
            <td>${escHtml(typeMap[x.entry_type] || x.entry_type)}</td>
            <td class="mono-num" style="color:${x.delta_cny >= 0 ? "var(--ok)" : "var(--danger)"}">${x.delta_cny >= 0 ? "+" : ""}${formatCny(x.delta_cny, 4)}</td>
            <td class="mono-num">${formatCny(x.balance_after_cny, 4)}</td>
            <td style="color:var(--muted)">${escHtml(x.note || "")}</td>
          </tr>`).join("")
      : '<tr><td colspan="5" style="color:var(--muted)">暂无余额变动记录</td></tr>';
    const modeMap = { single: "单智能体", auto: "智能路由", multi: "四专家", craft_blueprint: "做装蓝图", craft_advisor: "做装军师", craft_ocr: "截图识别" };
    const stMap = { ok: "成功", cancelled: "已中止", error: "失败" };
    const uBody = document.getElementById("w-usage-body");
    uBody.innerHTML = (data.usage_logs || []).length
      ? data.usage_logs.map(u => `
          <tr>
            <td class="mono-num" style="white-space:nowrap">${escHtml((u.created_at || "").slice(0, 19).replace("T", " "))}</td>
            <td>${escHtml(u.model_display_name || "MidCode")} / ${escHtml(modeMap[u.mode] || u.mode)}</td>
            <td class="mono-num">${u.prompt_tokens} / ${u.cached_tokens} / ${u.completion_tokens}</td>
            <td class="mono-num" style="color:var(--gold-strong)">${formatCny(u.cost_cny, 4)}</td>
            <td>${escHtml(stMap[u.status] || u.status)}</td>
          </tr>`).join("")
      : '<tr><td colspan="5" style="color:var(--muted)">暂无智能对话消耗记录</td></tr>';
  } catch (_) {}
}

async function submitRedeemCode() {
  const input = document.getElementById("redeem-code-input");
  const msg = document.getElementById("redeem-msg");
  const code = input.value.trim();
  if (!code) { msg.innerHTML = '<span style="color:var(--danger)">请输入兑换码</span>'; return; }
  const btn = document.getElementById("redeem-btn");
  btn.disabled = true;
  msg.textContent = "核销中…";
  try {
    const resp = await fetch("/api/user/redeem", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      msg.innerHTML = `<span style="color:var(--danger)">${escHtml(data.detail || "兑换失败")}</span>`;
    } else {
      input.value = "";
      msg.innerHTML = `<span class="badge-ok">✓ 兑换成功！增加 ${formatCny(data.added_cny, 2)}，当前余额 ${formatCny(data.balance_cny, 4)}</span>`;
      await loadWalletData();
    }
  } catch (e) {
    msg.innerHTML = `<span style="color:var(--danger)">网络错误：${escHtml(e.message)}</span>`;
  } finally {
    btn.disabled = false;
  }
}

async function submitChangePassword() {
  const old_password = document.getElementById("pw-old").value;
  const new_password = document.getElementById("pw-new").value;
  const msg = document.getElementById("pw-msg");
  if (!old_password || new_password.length < 6) {
    msg.innerHTML = '<span style="color:var(--danger)">请输入原密码及至少 6 位新密码</span>';
    return;
  }
  const resp = await fetch("/api/auth/password", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ old_password, new_password }),
  });
  const data = await resp.json();
  if (!resp.ok) {
    msg.innerHTML = `<span style="color:var(--danger)">${escHtml(data.detail || "修改失败")}</span>`;
  } else {
    document.getElementById("pw-old").value = "";
    document.getElementById("pw-new").value = "";
    msg.innerHTML = '<span class="badge-ok">✓ 密码已更新</span>';
  }
}
