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
          guestPill.textContent = `公测试问 ${q.remaining_today}/${q.daily_limit}`;
          guestPill.classList.toggle("low", q.remaining_today <= 0);
          guestPill.title = `1.0 公测免登录体验：今日剩余 ${q.remaining_today}/${q.daily_limit} 次（免费注册即享每日 ${memberLim} 次）`;
        } else {
          guestPill.style.display = "none";
        }
      }
      if (regBtn) {
        regBtn.textContent = `免费注册 · ${memberLim}次/天`;
        regBtn.title = `1.0 公测免费注册即享每日 ${memberLim} 次 AI 额度`;
      }
      if (lifeBtn) lifeBtn.title = `公测免登录试问：今日剩余 ${q.remaining_today}/${q.daily_limit} 次（点击免费注册解锁每日 ${memberLim} 次）`;
      if (window.PoE2FX) window.PoE2FX.updateOrbs({ freeBetaMode: true, dailyRemaining: q.remaining_today, dailyLimit: Math.max(1, q.daily_limit) });
    } else {
      if (guestPill) guestPill.style.display = "none";
      if (regBtn) regBtn.textContent = `注册领 ¥${Number(SITE_INFO.new_user_quota_cny || 5).toFixed(0)}`;
      if (window.PoE2FX) window.PoE2FX.updateOrbs({ balanceCny: SITE_INFO.new_user_quota_cny || 5 });
    }
    return;
  }
  guest.style.display = "none";
  logged.style.display = "flex";
  document.getElementById("acct-username").textContent = CURRENT_USER.username + (CURRENT_USER.role === "admin" ? " [管理员]" : "");
  const balEl = document.getElementById("acct-balance");
  if (freeBeta) {
    balEl.textContent = `今日 ${q.remaining_today}/${q.daily_limit} 次`;
    balEl.title = `1.0 公测免费中 · 今日剩余 ${q.remaining_today}/${q.daily_limit} 次（明日 00:00 自动刷新，点击查看记录）`;
    balEl.classList.toggle("low", Number(q.remaining_today || 0) <= 3);
    if (lifeBtn) lifeBtn.title = `公测免费 AI 次数：今日剩余 ${q.remaining_today}/${q.daily_limit} 次（北京时间明日 00:00 自动刷新）`;
    if (window.PoE2FX) window.PoE2FX.updateOrbs({ freeBetaMode: true, dailyRemaining: q.remaining_today, dailyLimit: q.daily_limit });
  } else {
    balEl.textContent = formatCny(CURRENT_USER.balance_cny, 2);
    balEl.title = `精确余额：${formatCny(CURRENT_USER.balance_cny, 4)}（点击打开钱包与账单）`;
    balEl.classList.toggle("low", Number(CURRENT_USER.balance_cny || 0) < 0.2);
    if (window.PoE2FX) window.PoE2FX.updateOrbs({ balanceCny: CURRENT_USER.balance_cny });
  }
  const adm = document.getElementById("acct-admin-link");
  if (adm) adm.style.display = CURRENT_USER.role === "admin" ? "inline-flex" : "none";
  const ragAdm = document.getElementById("rag-admin-panel");
  if (ragAdm) ragAdm.style.display = CURRENT_USER.role === "admin" ? "block" : "none";
}

async function refreshAccountStatus() {
  try {
    const authData = await fetch("/api/auth/me").then(r => r.json());
    if (authData && authData.quota) applyQuotaUpdate(authData.quota);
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
    const regSubmit = document.getElementById("reg-submit-btn");
    const memberLim = Number(SITE_INFO.daily_free_ai_calls || 20);
    if (isFreeBetaMode()) {
      if (tip) tip.textContent = `1.0 公测免费开放中！免费注册即享每日 ${memberLim} 次 AI 构筑/做装/排障额度（明日 00:00 自动刷新），个人对话保存在当前浏览器。`;
      if (regSubmit) regSubmit.textContent = `免费注册（享每日 ${memberLim} 次）`;
    } else {
      if (tip) tip.textContent = `新用户注册即赠 ¥${Number(SITE_INFO.new_user_quota_cny || 5).toFixed(2)} 体验额度，私人对话和设置保存在当前浏览器。`;
      if (regSubmit) regSubmit.textContent = "注册并领取体验额度";
    }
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
  if (!CURRENT_USER) { openAuthModal(isFreeBetaMode() ? "register" : "login"); return; }
  document.getElementById("redeem-msg").textContent = "";
  document.getElementById("pw-msg").textContent = "";
  await loadWalletData();
}

async function loadWalletData() {
  try {
    const resp = await fetch("/api/user/wallet");
    if (!resp.ok) return;
    const data = await resp.json();
    if (data.quota) applyQuotaUpdate(data.quota);
    const freeBeta = isFreeBetaMode();
    const q = data.quota || getEffectiveQuota();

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
