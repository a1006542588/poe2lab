function formatCny(val, digits = 4) {
  const n = Number(val || 0);
  return "¥" + (Number.isFinite(n) ? n.toFixed(digits) : "0.0000");
}

function isFreeBetaMode() {
  if (CURRENT_QUOTA && typeof CURRENT_QUOTA.free_beta_mode === "boolean") return CURRENT_QUOTA.free_beta_mode;
  return SITE_INFO.free_beta_mode !== false;
}

function getEffectiveQuota() {
  if (CURRENT_QUOTA) return CURRENT_QUOTA;
  const lim = CURRENT_USER ? Number(SITE_INFO.daily_free_ai_calls || 20) : Number(SITE_INFO.guest_daily_free_ai_calls ?? 3);
  return {
    mode: isFreeBetaMode() ? "free_beta" : "balance",
    free_beta_mode: isFreeBetaMode(),
    is_guest: !CURRENT_USER,
    daily_limit: lim,
    used_today: 0,
    remaining_today: lim,
  };
}

function applyQuotaUpdate(quota) {
  if (!quota || typeof quota !== "object") return;
  CURRENT_QUOTA = { ...(CURRENT_QUOTA || {}), ...quota };
  renderAuthUI();
}

function renderAuthUI() {
  const guest = document.getElementById("acct-guest");
  const logged = document.getElementById("acct-logged");
  if (!guest || !logged) return;
  const freeBeta = isFreeBetaMode();
  const q = getEffectiveQuota();
  const memberLim = Number(SITE_INFO.daily_free_ai_calls || 20);
  const lifeBtn = document.getElementById("poe-life-btn");

  if (!CURRENT_USER) {
    guest.style.display = "flex";
    logged.style.display = "none";
    const ragAdm = document.getElementById("rag-admin-panel");
    if (ragAdm) ragAdm.style.display = "none";

    const guestPill = document.getElementById("guest-quota-pill");
    const regBtn = document.getElementById("guest-reg-btn");
    if (freeBeta) {
      if (guestPill) {
        if (q.daily_limit > 0) {
          guestPill.style.display = "inline-flex";
          guestPill.textContent = `试问 ${q.remaining_today}/${q.daily_limit}`;
          guestPill.classList.toggle("low", q.remaining_today <= 0);
          guestPill.title = `1.0 公测免登录体验：今日剩余 ${q.remaining_today}/${q.daily_limit} 次（免费注册即享每日 ${memberLim} 次）`;
        } else {
          guestPill.style.display = "none";
        }
      }
      if (regBtn) {
        regBtn.textContent = "免费注册";
        regBtn.title = `1.0 公测免费注册即享每日 ${memberLim} 次 AI 额度`;
      }
      if (lifeBtn) lifeBtn.title = `公测免登录试问：今日剩余 ${q.remaining_today}/${q.daily_limit} 次（点击免费注册解锁每日 ${memberLim} 次）`;
      if (window.PoE2FX) window.PoE2FX.updateOrbs({ freeBetaMode: true, dailyRemaining: q.remaining_today, dailyLimit: Math.max(1, q.daily_limit) });
    } else {
      if (guestPill) guestPill.style.display = "none";
      if (regBtn) regBtn.textContent = `注册领 ¥${Number(SITE_INFO.new_user_quota_cny || 5).toFixed(0)}`;
      if (window.PoE2FX) window.PoE2FX.updateOrbs({ balanceCny: SITE_INFO.new_user_quota_cny || 5 });
    }
    if (window.PoE2Topbar) window.PoE2Topbar.relayout();
    return;
  }
  guest.style.display = "none";
  logged.style.display = "flex";
  const badgeIconEl = document.getElementById("acct-badge-icon");
  const menuBadgeEl = document.getElementById("acct-menu-badge");
  const eqCode = String(CURRENT_USER.equipped_badge || "").trim();
  const eqIcon = CURRENT_USER.equipped_badge_icon || (window.PoE2Badges ? window.PoE2Badges.iconUrl(eqCode) : "");
  const eqLbl = CURRENT_USER.equipped_badge_label || (window.PoE2Badges ? window.PoE2Badges.labelOf(eqCode) : "");
  const BLANK_IMG = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='1' height='1'/%3E";
  [badgeIconEl, menuBadgeEl].forEach(el => {
    if (!el) return;
    if (eqCode && eqIcon) {
      el.src = eqIcon;
      el.alt = eqLbl || eqCode;
      el.title = `当前全站佩戴勋章：${eqLbl || eqCode}`;
      el.style.display = "inline-block";
    } else {
      el.style.display = "none";
      el.src = BLANK_IMG;
    }
  });
  const isAdmin = CURRENT_USER.role === "admin";
  const nameEl = document.getElementById("acct-username");
  if (nameEl) nameEl.textContent = CURRENT_USER.username;
  const adminDot = document.getElementById("acct-admin-dot");
  if (adminDot) adminDot.hidden = !isAdmin;
  const menuNameEl = document.getElementById("acct-menu-name");
  if (menuNameEl) menuNameEl.textContent = CURRENT_USER.username;
  const menuRoleEl = document.getElementById("acct-menu-role");
  if (menuRoleEl) menuRoleEl.textContent = isAdmin ? "管理员" : "公测会员";

  const balEl = document.getElementById("acct-balance");
  const menuQuotaEl = document.getElementById("acct-menu-quota");
  const bonusRem = Math.max(0, Number(q.bonus_remaining ?? CURRENT_USER.bonus_text_quota ?? 0));
  const totalAvail = Number(q.total_available ?? (Number(q.remaining_today || 0) + bonusRem));
  if (freeBeta) {
    balEl.textContent = bonusRem > 0
      ? `${q.remaining_today}/${q.daily_limit} +${bonusRem}`
      : `${q.remaining_today}/${q.daily_limit}`;
    const fullQuotaText = bonusRem > 0
      ? `今日 ${q.remaining_today}/${q.daily_limit} 次 · 加油包 +${bonusRem} 次`
      : `今日公测免费额度 ${q.remaining_today}/${q.daily_limit} 次`;
    if (menuQuotaEl) menuQuotaEl.textContent = fullQuotaText;
    const acctTrigger = document.getElementById("topbar-acct-btn");
    const quotaTip = bonusRem > 0
      ? `1.0 公测免费中 · 今日剩余 ${q.remaining_today}/${q.daily_limit} 次 + 永不过期加油包 ${bonusRem} 次（总可用 ${totalAvail} 次）`
      : `1.0 公测免费中 · 今日剩余 ${q.remaining_today}/${q.daily_limit} 次（明日 00:00 自动刷新）`;
    balEl.title = quotaTip;
    if (acctTrigger) acctTrigger.title = `${CURRENT_USER.username}${isAdmin ? " [管理员]" : ""} · ${quotaTip}`;
    balEl.classList.toggle("low", totalAvail <= 3);
    if (lifeBtn) {
      lifeBtn.title = bonusRem > 0
        ? `公测免费 AI 次数：今日剩余 ${q.remaining_today}/${q.daily_limit} 次 + 永不过期加油包 ${bonusRem} 次`
        : `公测免费 AI 次数：今日剩余 ${q.remaining_today}/${q.daily_limit} 次（北京时间明日 00:00 自动刷新）`;
    }
    if (window.PoE2FX) window.PoE2FX.updateOrbs({ freeBetaMode: true, dailyRemaining: q.remaining_today, dailyLimit: q.daily_limit });
  } else {
    const cnyShort = formatCny(CURRENT_USER.balance_cny, 2);
    balEl.textContent = cnyShort;
    if (menuQuotaEl) menuQuotaEl.textContent = `账户余额 ${formatCny(CURRENT_USER.balance_cny, 4)}`;
    balEl.title = `精确余额：${formatCny(CURRENT_USER.balance_cny, 4)}`;
    balEl.classList.toggle("low", Number(CURRENT_USER.balance_cny || 0) < 0.2);
    if (window.PoE2FX) window.PoE2FX.updateOrbs({ balanceCny: CURRENT_USER.balance_cny });
  }
  const adm = document.getElementById("acct-admin-link");
  if (adm) adm.style.display = isAdmin ? "flex" : "none";
  const ragAdm = document.getElementById("rag-admin-panel");
  if (ragAdm) ragAdm.style.display = isAdmin ? "block" : "none";
  if (window.PoE2Topbar) window.PoE2Topbar.relayout();
}

async function refreshAccountStatus() {
  try {
    const authData = await fetch("/api/auth/me").then(r => r.json());
    if (authData && authData.badge_catalog && window.PoE2Badges) {
      window.PoE2Badges.syncCatalog(authData.badge_catalog);
    }
    if (authData && authData.authenticated && authData.user) {
      CURRENT_USER = { ...(CURRENT_USER || {}), ...authData.user };
    }
    if (authData && authData.quota) applyQuotaUpdate(authData.quota);
    else if (authData && authData.authenticated) renderAuthUI();
    if (window.PoE2Wishlist && typeof window.PoE2Wishlist.syncNotificationsFromAuth === "function") {
      window.PoE2Wishlist.syncNotificationsFromAuth(authData);
    }
  } catch (_) {}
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
  const freeBeta = isFreeBetaMode();
  if (badge) {
    badge.textContent = activeObj
      ? (freeBeta
          ? `${activeObj.display_name} · 1.0 公测免费驱动`
          : `${activeObj.display_name} · ¥${activeObj.input_price_cny_per_1m}/¥${activeObj.output_price_cny_per_1m}`)
      : "";
  }
  if (tbody) {
    if (!CLOUD_MODELS.length) {
      tbody.innerHTML = '<tr><td colspan="5" style="color:var(--muted)">管理员暂未启用任何模型</td></tr>';
    } else {
      tbody.innerHTML = CLOUD_MODELS.map(m => `
        <tr>
          <td><strong>${escHtml(m.display_name || "MidCode")}</strong><div style="font-size:11px;color:var(--dim)">${escHtml(m.description || "MidCode 专属流放之路 2 推理引擎")}</div></td>
          <td class="mono-num">${freeBeta ? "公测免费" : "¥" + Number(m.input_price_cny_per_1m).toFixed(2)}</td>
          <td class="mono-num">${freeBeta ? "公测免费" : "¥" + Number(m.cached_input_price_cny_per_1m).toFixed(2)}</td>
          <td class="mono-num">${freeBeta ? "公测免费" : "¥" + Number(m.output_price_cny_per_1m).toFixed(2)}</td>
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

let _AUTH_CONTEXT_HINT = "";

function openAuthModal(mode = "login", contextHint = "") {
  _AUTH_CONTEXT_HINT = String(contextHint || "").trim();
  document.getElementById("auth-error").textContent = "";
  document.getElementById("auth-modal").classList.add("open");
  switchAuthMode(mode);
}

function closeAuthModal() {
  _AUTH_CONTEXT_HINT = "";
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
    const regSubmit = document.getElementById("reg-submit-btn");
    const memberLim = Number(SITE_INFO.daily_free_ai_calls || 20);
    if (isFreeBetaMode()) {
      if (tip) {
        tip.textContent = _AUTH_CONTEXT_HINT
          || `1.0 公测免费开放中！免费注册即享每日 ${memberLim} 次 AI 构筑/做装/排障额度（明日 00:00 自动刷新），个人对话保存在当前浏览器。`;
      }
      if (regSubmit) regSubmit.textContent = `免费注册（享每日 ${memberLim} 次）`;
    } else {
      if (tip) {
        tip.textContent = _AUTH_CONTEXT_HINT
          || `新用户注册即赠 ¥${Number(SITE_INFO.new_user_quota_cny || 5).toFixed(2)} 体验额度，私人对话和设置保存在当前浏览器。`;
      }
      if (regSubmit) regSubmit.textContent = "注册并领取体验额度";
    }
    const invWrap = document.getElementById("reg-invite-wrap");
    const invLbl = document.getElementById("reg-invite-label");
    const invInp = document.getElementById("reg-invite");
    const showInvite = Boolean(SITE_INFO.require_invite_code || SITE_INFO.has_active_invite_codes);
    if (invWrap) invWrap.style.display = showInvite ? "block" : "none";
    if (invLbl) invLbl.textContent = SITE_INFO.require_invite_code ? "邀请码（必填）" : "邀请码（选填，无码请留空）";
    if (invInp && !showInvite) invInp.value = "";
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
    if (typeof res.require_invite_code === "boolean") {
      SITE_INFO.require_invite_code = res.require_invite_code;
    }
    if (typeof res.has_active_invite_codes === "boolean") {
      SITE_INFO.has_active_invite_codes = res.has_active_invite_codes;
    }
    const invWrap = document.getElementById("reg-invite-wrap");
    const invInp = document.getElementById("reg-invite");
    const showInvite = Boolean(SITE_INFO.require_invite_code || SITE_INFO.has_active_invite_codes);
    if (invWrap) invWrap.style.display = showInvite ? "block" : "none";
    if (invInp && !showInvite) invInp.value = "";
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
  const invWrapEl = document.getElementById("reg-invite-wrap");
  const invVisible = invWrapEl && invWrapEl.style.display !== "none";
  const invite_code = invVisible ? (document.getElementById("reg-invite")?.value || "").trim() : "";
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
  if (!CURRENT_USER) { openAuthModal(isFreeBetaMode() ? "register" : "login"); return; }
  document.getElementById("redeem-msg").textContent = "";
  document.getElementById("pw-msg").textContent = "";
  await loadWalletData();
}

async function loadWalletData() {
  try {
    const [walletResp, authData] = await Promise.all([
      fetch("/api/user/wallet"),
      fetch("/api/auth/me").then(r => r.json()).catch(() => null),
    ]);
    if (authData && authData.badge_catalog && window.PoE2Badges) {
      window.PoE2Badges.syncCatalog(authData.badge_catalog);
    }
    if (authData && authData.authenticated && authData.user) {
      CURRENT_USER = { ...(CURRENT_USER || {}), ...authData.user };
      if (window.PoE2Wishlist?.syncNotificationsFromAuth) {
        window.PoE2Wishlist.syncNotificationsFromAuth(authData);
      }
    }
    if (!walletResp.ok) {
      renderWalletBonusAndBadges();
      return;
    }
    const data = await walletResp.json();
    if (data.quota) applyQuotaUpdate(data.quota);
    else if (authData?.quota) applyQuotaUpdate(authData.quota);
    const freeBeta = isFreeBetaMode();
    const q = data.quota || authData?.quota || getEffectiveQuota();

    const titleEl = document.getElementById("wallet-modal-title");
    const lbl1 = document.getElementById("w-kpi-lbl-1");
    const lbl2 = document.getElementById("w-kpi-lbl-2");
    const val1 = document.getElementById("w-balance");
    const val2 = document.getElementById("w-spent");
    const billingLegacy = document.getElementById("w-billing-legacy-wrap");
    const betaTip = document.getElementById("w-beta-tip");
    const costTh = document.getElementById("w-usage-cost-th");

    if (freeBeta) {
      if (titleEl) titleEl.textContent = "我的账户与今日免费次数";
      if (lbl1) lbl1.textContent = "今日剩余免费 AI 次数";
      if (lbl2) lbl2.textContent = "今日已使用";
      if (val1) val1.textContent = `${q.remaining_today} / ${q.daily_limit}`;
      if (val2) val2.textContent = `${q.used_today} 次`;
      if (costTh) costTh.textContent = "扣次";
      if (betaTip) {
        betaTip.style.display = "block";
        betaTip.innerHTML = `🧪 <strong>1.0 免费开放中</strong>：每人每天享 <strong>${Number(q.daily_limit || 20)} 次</strong>免费 AI 额度（单专家对话 / 做装蓝图 / 报错秒诊各计 1 次，多专家深度联审计 2 次，装备截图识别免扣次；北京时间每日 00:00 自动重置，报错或中止均不扣次）。本地词缀库、PoB2 算分、掉落过滤、汉化与补丁工具永久不限次！`;
      }
      if (billingLegacy) billingLegacy.style.display = "none";
    } else {
      if (titleEl) titleEl.textContent = "我的账户与额度账单";
      if (lbl1) lbl1.textContent = "当前可用余额";
      if (lbl2) lbl2.textContent = "累计消耗金额";
      if (val1) val1.textContent = formatCny(data.balance_cny, 4);
      if (val2) val2.textContent = formatCny(data.total_spent_cny, 4);
      if (costTh) costTh.textContent = "计费";
      if (betaTip) betaTip.style.display = "none";
      if (billingLegacy) billingLegacy.style.display = "block";
    }
    document.getElementById("w-reqs").textContent = String(data.total_requests || 0);
    if (CURRENT_USER) {
      CURRENT_USER.balance_cny = data.balance_cny;
      renderAuthUI();
    }
    renderWalletBonusAndBadges();
    const typeMap = { register_bonus: "注册赠额", chat_cost: "智能对话消费", redeem_code: "卡密充值", admin_adjust: "管理员调额" };
    const lBody = document.getElementById("w-ledger-body");
    if (lBody) {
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
    }
    const modeMap = { single: "单智能体", auto: "多专家路由", multi: "多专家", craft_blueprint: "做装蓝图", craft_advisor: "做装军师", craft_ocr: "截图识别", workshop_diagnose: "报错 AI 诊断" };
    const modeWeight = m => (m === "craft_ocr" ? 0 : (m === "auto" || m === "multi" ? 2 : 1));
    const uBody = document.getElementById("w-usage-body");
    uBody.innerHTML = (data.usage_logs || []).length
      ? data.usage_logs.map(u => {
          const w = modeWeight(u.mode);
          const costCell = freeBeta
            ? (u.status !== "ok" ? "不扣次" : (w === 0 ? "免扣次" : `计 ${w} 次`))
            : formatCny(u.cost_cny, 4);
          const stText = u.status === "ok" ? "成功" : (u.status === "cancelled" ? "已中止" : (u.status === "error" ? "失败" : u.status));
          return `
          <tr>
            <td class="mono-num" style="white-space:nowrap">${escHtml((u.created_at || "").slice(0, 19).replace("T", " "))}</td>
            <td>${escHtml(u.model_display_name || "MidCode")} / ${escHtml(modeMap[u.mode] || u.mode)}</td>
            <td class="mono-num">${u.prompt_tokens} / ${u.cached_tokens} / ${u.completion_tokens}</td>
            <td class="mono-num" style="color:var(--gold-strong)">${costCell}</td>
            <td>${escHtml(stText)}</td>
          </tr>`;
        }).join("")
      : '<tr><td colspan="5" style="color:var(--muted)">暂无 AI 使用记录</td></tr>';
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

const KNOWN_USER_BADGES = [
  { code: "pioneer", label: "先驱建言人", hint: "首次许愿或功能建议被官方采纳排期即可解锁", icon: "/static/badges/pioneer.png", tone: "emerald" },
  { code: "cocreator", label: "流放共创者", hint: "提出的功能建议或共创方案正式实装上线即可解锁", icon: "/static/badges/cocreator.png", tone: "gold" },
  { code: "bug_hunter", label: "Bug 猎手", hint: "提交关键 Bug 报错或兼容问题并协助确认修复即可解锁", icon: "/static/badges/bug_hunter.png", tone: "crimson" },
  { code: "catalyst", label: "热心助力官", hint: "积极为社区高票许愿助力或深度参与交流共建即可解锁", icon: "/static/badges/catalyst.png", tone: "teal" },
  { code: "patch_partner", label: "补丁共建者", hint: "贡献物价数据、汉化校对或客户端功能补丁由站长授予", icon: "/static/badges/patch_partner.png", tone: "sapphire" },
  { code: "founder", label: "创世元老", hint: "流放实验室早期核心共建者与先锋成员专属荣誉", icon: "/static/badges/founder.png", tone: "amethyst" },
  { code: "patron", label: "星火赞助人", hint: "支持服务器运维与流放实验室持续迭代的赞助者专属", icon: "/static/badges/patron.png", tone: "amber" },
  { code: "guide_master", label: "构筑宗师", hint: "分享优质 PoE2 1.0 开荒/终局构筑或做装攻略解锁", icon: "/static/badges/guide_master.png", tone: "cobalt" },
];

window.PoE2Badges = (function () {
  let _catalog = KNOWN_USER_BADGES.map(x => ({ ...x }));
  const _byCode = () => Object.fromEntries(_catalog.map(x => [x.code, x]));

  function syncCatalog(list) {
    if (!Array.isArray(list) || !list.length) return;
    const map = _byCode();
    const next = [];
    list.forEach(item => {
      const code = String(item?.code || "").trim();
      if (!code) return;
      const prev = map[code] || {};
      next.push({
        code,
        label: String(item.label || prev.label || code),
        hint: String(item.desc || item.hint || prev.hint || "荣誉共创勋章"),
        icon: String(item.icon || prev.icon || `/static/badges/${code}.png`),
        tone: String(item.tone || prev.tone || "gold"),
      });
    });
    if (next.length) _catalog = next;
  }

  function list() {
    return _catalog.slice();
  }

  function getMeta(code) {
    const c = String(code || "").trim();
    if (!c) return null;
    return _byCode()[c] || null;
  }

  function labelOf(code) {
    const m = getMeta(code);
    return m ? m.label : "";
  }

  function iconUrl(code) {
    const m = getMeta(code);
    return m ? m.icon : "";
  }

  return { syncCatalog, list, getMeta, labelOf, iconUrl };
})();

function renderWalletBonusAndBadges() {
  const sec = document.getElementById("w-bonus-badge-section");
  const txtEl = document.getElementById("w-bonus-text");
  const visEl = document.getElementById("w-bonus-vision");
  const listEl = document.getElementById("w-badges-list");
  const msgEl = document.getElementById("w-badges-msg");
  if (!sec || !CURRENT_USER) return;

  const q = getEffectiveQuota();
  const bonusText = Math.max(0, Number(CURRENT_USER.bonus_text_quota ?? q.bonus_remaining ?? 0));
  const bonusVision = Math.max(0, Number(CURRENT_USER.bonus_vision_quota ?? 0));
  if (txtEl) txtEl.textContent = `${bonusText} 次`;
  if (visEl) visEl.textContent = `${bonusVision} 次`;
  if (msgEl) msgEl.textContent = "";

  if (!listEl) return;
  const rawBadges = Array.isArray(CURRENT_USER.badges) ? CURRENT_USER.badges : [];
  const ownedSet = new Set(
    rawBadges.map(b => (typeof b === "string" ? b : (b?.code || b?.badge_code || ""))).filter(Boolean)
  );
  const equipped = String(CURRENT_USER.equipped_badge || "");

  const catalog = window.PoE2Badges ? window.PoE2Badges.list() : [...KNOWN_USER_BADGES];
  rawBadges.forEach(b => {
    const code = typeof b === "string" ? b : (b?.code || b?.badge_code || "");
    const label = typeof b === "string" ? code : (b?.label || b?.badge_label || code);
    if (code && !catalog.some(x => x.code === code)) {
      catalog.push({ code, label, hint: "已解锁的共创荣誉勋章", icon: `/static/badges/${code}.png`, tone: "gold" });
    }
  });

  const lockSvg = '<svg class="w-badge-lock-ic" viewBox="0 0 24 24" aria-hidden="true"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg>';

  const chipsHtml = catalog.map(b => {
    const isOwned = ownedSet.has(b.code);
    const isEq = isOwned && equipped === b.code;
    const tip = isEq
      ? `${b.label}（当前全站佩戴中）· ${b.hint}`
      : (isOwned ? `点击全站佩戴「${b.label}」勋章 · ${b.hint}` : `未解锁：${b.hint}`);
    const statusTxt = isEq ? "佩戴中" : (isOwned ? "点击佩戴" : "未解锁");
    return `
      <button type="button"
        class="w-badge-card tone-${escAttr(b.tone || "gold")} ${isOwned ? "earned" : "locked"} ${isEq ? "equipped" : ""}"
        title="${escAttr(tip)}"
        ${isOwned ? `onclick="equipUserBadge('${escAttr(b.code)}')"` : "disabled"}>
        <span class="w-badge-art-wrap">
          <img class="w-badge-art" src="${escAttr(b.icon || `/static/badges/${b.code}.png`)}" alt="${escAttr(b.label)}" loading="lazy" />
          ${isOwned ? "" : lockSvg}
        </span>
        <span class="w-badge-name">${escHtml(b.label)}</span>
        <span class="w-badge-state">${statusTxt}</span>
      </button>`;
  }).join("");

  const unequipHtml = equipped
    ? `<div class="w-badge-footer"><button type="button" class="w-badge-unequip" onclick="equipUserBadge('')">取消当前佩戴</button></div>`
    : "";

  listEl.innerHTML = `<div class="w-badges-grid">${chipsHtml}</div>${unequipHtml}`;
}

async function equipUserBadge(badgeCode) {
  const msgEl = document.getElementById("w-badges-msg");
  if (msgEl) {
    msgEl.style.color = "var(--muted)";
    msgEl.textContent = "更新佩戴勋章中…";
  }
  try {
    const resp = await fetch("/api/users/me/badge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ badge: badgeCode || "", badge_code: badgeCode || "" }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      if (msgEl) {
        msgEl.style.color = "#F5A3AA";
        msgEl.textContent = data.detail || "切换勋章失败";
      }
      return;
    }
    if (CURRENT_USER) {
      CURRENT_USER.equipped_badge = data.equipped_badge || "";
      CURRENT_USER.equipped_badge_label = data.equipped_badge_label || "";
      CURRENT_USER.equipped_badge_icon = data.equipped_badge_icon || (window.PoE2Badges ? window.PoE2Badges.iconUrl(data.equipped_badge) : "");
    }
    renderAuthUI();
    renderWalletBonusAndBadges();
    const afterMsg = document.getElementById("w-badges-msg");
    if (afterMsg) {
      afterMsg.style.color = "var(--ok)";
      afterMsg.textContent = data.equipped_badge_label
        ? `已全站佩戴「${data.equipped_badge_label}」勋章（将展示在许愿池与构筑广场）`
        : "已取消佩戴勋章";
    }
  } catch (e) {
    if (msgEl) {
      msgEl.style.color = "#F5A3AA";
      msgEl.textContent = "网络错误：" + e.message;
    }
  }
}
