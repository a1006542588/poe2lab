/**
 * PoE2 Foundry — Wraeclast Sanctum Overdrive Motion, VFX & Sound Engine (v5.3)
 * Zero external dependencies. Honors prefers-reduced-motion, WCAG 2.2.2 pause control,
 * and muted-by-default sound consent.
 *
 * Systems:
 *   1. Cursor-reactive Wraeclast Ember & Gold Dust Canvas (with heat-convection push)
 *   2. 3D Holographic Perspective Card Tilt + Sweeping Metallic Foil Sheen
 *   3. Physical Liquid-Bronze Sliding Nav Indicator (spring glide on .ws-nav / .admin-nav)
 *   4. Interactive Runic Click Shockwave + Subtle Magnetic Pull on Primary CTAs
 *   5. Forge Orb-Slam Particle Bursts + Vertical Loot-Filter Beams + Floating Combat/Craft Text
 *   6. Procedural Web Audio PoE2 Sound Synthesizer (muted by default)
 *   7. Iconic Life & Mana Dual-Orb HUD + Vaal Fortune & Drop-Beam Shrine + Animated Count-Up
 */
(function (global) {
  "use strict";

  const reducedMotionQuery = window.matchMedia
    ? window.matchMedia("(prefers-reduced-motion: reduce)")
    : { matches: false };

  const PREFS = {
    embersOn: localStorage.getItem("poe2_fx_embers") !== "off" && !reducedMotionQuery.matches,
    sfxOn: localStorage.getItem("poe2_fx_sfx") === "on",
  };

  // =========================================================================
  // 1. Procedural PoE2 Web Audio Synthesizer (Zero External Audio Assets)
  // =========================================================================
  let audioCtx = null;
  function getAudioCtx() {
    if (!PREFS.sfxOn) return null;
    if (!audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (AC) audioCtx = new AC();
    }
    if (audioCtx && audioCtx.state === "suspended") {
      audioCtx.resume().catch(() => {});
    }
    return audioCtx;
  }

  function playSound(kind) {
    const ctx = getAudioCtx();
    if (!ctx) return;
    const now = ctx.currentTime;

    if (kind === "tink" || kind === "divine" || kind === "mirror") {
      const freqs = kind === "mirror"
        ? [1046.5, 1567.98, 2093.0, 3135.96, 4186.0]
        : [1318.5, 2637.0, 3951.1];
      freqs.forEach((f, idx) => {
        const osc = ctx.createOscillator();
        const gain = ctx.createGain();
        osc.type = idx === 0 ? "triangle" : "sine";
        osc.frequency.setValueAtTime(f, now + idx * 0.024);
        gain.gain.setValueAtTime(0.0001, now + idx * 0.024);
        gain.gain.exponentialRampToValueAtTime(kind === "mirror" ? 0.14 : 0.12 / (idx + 1), now + idx * 0.024 + 0.012);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.024 + (kind === "mirror" ? 1.4 : 0.85));
        osc.connect(gain);
        gain.connect(ctx.destination);
        osc.start(now + idx * 0.024);
        osc.stop(now + idx * 0.024 + 1.45);
      });
      return;
    }

    if (kind === "vaal") {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = "sawtooth";
      osc.frequency.setValueAtTime(145, now);
      osc.frequency.exponentialRampToValueAtTime(42, now + 0.36);
      const filt = ctx.createBiquadFilter();
      filt.type = "lowpass";
      filt.frequency.setValueAtTime(620, now);
      filt.frequency.exponentialRampToValueAtTime(120, now + 0.36);
      g.gain.setValueAtTime(0.14, now);
      g.gain.exponentialRampToValueAtTime(0.0001, now + 0.42);
      osc.connect(filt); filt.connect(g); g.connect(ctx.destination);
      osc.start(now); osc.stop(now + 0.44);

      const buf = ctx.createBuffer(1, Math.floor(ctx.sampleRate * 0.18), ctx.sampleRate);
      const data = buf.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = (Math.random() * 2 - 1) * Math.exp(-i / (data.length * 0.35));
      const src = ctx.createBufferSource();
      src.buffer = buf;
      const bp = ctx.createBiquadFilter();
      bp.type = "bandpass"; bp.frequency.value = 2400; bp.Q.value = 2.2;
      const ng = ctx.createGain();
      ng.gain.setValueAtTime(0.09, now);
      ng.gain.exponentialRampToValueAtTime(0.0001, now + 0.18);
      src.connect(bp); bp.connect(ng); ng.connect(ctx.destination);
      src.start(now);
      return;
    }

    if (kind === "fracture") {
      [1480, 1975, 2960].forEach((f, i) => {
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = "sine";
        osc.frequency.setValueAtTime(f, now + i * 0.04);
        g.gain.setValueAtTime(0.09, now + i * 0.04);
        g.gain.exponentialRampToValueAtTime(0.0001, now + i * 0.04 + 0.5);
        osc.connect(g); g.connect(ctx.destination);
        osc.start(now + i * 0.04); osc.stop(now + i * 0.04 + 0.52);
      });
      return;
    }

    if (kind === "abyss") {
      [246.9, 251.0, 369.9].forEach((f) => {
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = "triangle";
        osc.frequency.setValueAtTime(f, now);
        osc.frequency.exponentialRampToValueAtTime(f * 0.94, now + 0.45);
        g.gain.setValueAtTime(0.055, now);
        g.gain.exponentialRampToValueAtTime(0.0001, now + 0.48);
        osc.connect(g); g.connect(ctx.destination);
        osc.start(now); osc.stop(now + 0.5);
      });
      return;
    }

    if (kind === "exalt") {
      const sub = ctx.createOscillator();
      const sg = ctx.createGain();
      sub.type = "sine";
      sub.frequency.setValueAtTime(160, now);
      sub.frequency.exponentialRampToValueAtTime(52, now + 0.18);
      sg.gain.setValueAtTime(0.16, now);
      sg.gain.exponentialRampToValueAtTime(0.0001, now + 0.22);
      sub.connect(sg); sg.connect(ctx.destination);
      sub.start(now); sub.stop(now + 0.24);

      const ring = ctx.createOscillator();
      const rg = ctx.createGain();
      ring.type = "triangle";
      ring.frequency.setValueAtTime(987.7, now + 0.02);
      rg.gain.setValueAtTime(0.08, now + 0.02);
      rg.gain.exponentialRampToValueAtTime(0.0001, now + 0.55);
      ring.connect(rg); rg.connect(ctx.destination);
      ring.start(now + 0.02); ring.stop(now + 0.58);
      return;
    }

    if (kind === "annul") {
      const osc = ctx.createOscillator();
      const g = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(760, now);
      osc.frequency.exponentialRampToValueAtTime(220, now + 0.16);
      g.gain.setValueAtTime(0.09, now);
      g.gain.exponentialRampToValueAtTime(0.0001, now + 0.18);
      osc.connect(g); g.connect(ctx.destination);
      osc.start(now); osc.stop(now + 0.2);
      return;
    }

    const osc = ctx.createOscillator();
    const g = ctx.createGain();
    osc.type = "triangle";
    osc.frequency.setValueAtTime(kind === "tab" ? 540 : 680, now);
    osc.frequency.exponentialRampToValueAtTime(kind === "tab" ? 310 : 420, now + 0.09);
    g.gain.setValueAtTime(kind === "tab" ? 0.032 : 0.075, now);
    g.gain.exponentialRampToValueAtTime(0.0001, now + 0.11);
    osc.connect(g); g.connect(ctx.destination);
    osc.start(now); osc.stop(now + 0.12);
  }

  // =========================================================================
  // 2. Cursor-Reactive Multi-Depth Wraeclast Embers Canvas (Pauses on Hide)
  // =========================================================================
  let emberCanvas = null;
  let emberCtx = null;
  let embers = [];
  let emberRaf = 0;
  const cursorState = { x: -999, y: -999, vx: 0, vy: 0 };

  function initEmberCanvas() {
    if (emberCanvas) return;
    emberCanvas = document.createElement("canvas");
    emberCanvas.id = "wraeclast-embers";
    emberCanvas.setAttribute("aria-hidden", "true");
    emberCanvas.style.cssText =
      "position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:2;opacity:0.86;transition:opacity 0.35s ease;";
    document.body.prepend(emberCanvas);
    emberCtx = emberCanvas.getContext("2d");

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      emberCanvas.width = Math.round(window.innerWidth * dpr);
      emberCanvas.height = Math.round(window.innerHeight * dpr);
      emberCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);

    const COUNT = 48;
    embers = Array.from({ length: COUNT }, () => spawnEmber(true));
    document.addEventListener("visibilitychange", () => {
      if (document.hidden) stopEmbersLoop();
      else if (PREFS.embersOn) startEmbersLoop();
    });

    syncFxButtons();
    if (PREFS.embersOn) startEmbersLoop();
    else emberCanvas.style.opacity = "0";
  }

  function spawnEmber(randomY) {
    const w = window.innerWidth || 1280;
    const h = window.innerHeight || 800;
    const palette = ["#F6CE7A", "#E39B47", "#E66B3B", "#CFA355", "#FFE6A8"];
    const depth = 0.45 + Math.random() * 0.9; // parallax layer
    return {
      x: Math.random() * w,
      y: randomY ? Math.random() * h : h + 14 + Math.random() * 80,
      px: 0, py: 0,
      vy: -(0.28 + Math.random() * 0.65) * depth,
      vx: (Math.random() - 0.5) * 0.32,
      r: (0.85 + Math.random() * 1.9) * depth,
      alpha: (0.16 + Math.random() * 0.42) * Math.min(1, depth),
      phase: Math.random() * Math.PI * 2,
      freq: 0.010 + Math.random() * 0.020,
      depth,
      color: palette[Math.floor(Math.random() * palette.length)],
    };
  }

  function stepEmbers() {
    if (!PREFS.embersOn || document.hidden || !emberCtx) {
      emberRaf = 0;
      return;
    }
    const w = window.innerWidth;
    const h = window.innerHeight;
    emberCtx.clearRect(0, 0, w, h);
    emberCtx.globalCompositeOperation = "lighter";

    for (let i = 0; i < embers.length; i++) {
      const e = embers[i];
      e.px = e.x;
      e.py = e.y;
      e.phase += e.freq;

      // Subtle thermal convection wake when cursor sweeps near embers
      const dx = e.x - cursorState.x;
      const dy = e.y - cursorState.y;
      const d2 = dx * dx + dy * dy;
      if (d2 < 14400 && d2 > 4) {
        const d = Math.sqrt(d2);
        const force = (1 - d / 120) * 0.42 * e.depth;
        e.vx += (dx / d) * force * 0.14 + cursorState.vx * 0.008;
        e.vy -= force * 0.08;
      }
      e.vx *= 0.975;
      e.x += e.vx + Math.sin(e.phase) * 0.28 * e.depth;
      e.y += e.vy;

      if (e.y < -18 || e.x < -30 || e.x > w + 30) {
        embers[i] = spawnEmber(false);
        continue;
      }
      const edgeFade = Math.min(1, e.y / 110) * Math.min(1, (h - e.y + 30) / 90);
      const a = e.alpha * edgeFade * (0.7 + 0.3 * Math.sin(e.phase * 2.4));

      // Luminous ember motion tail
      emberCtx.strokeStyle = e.color;
      emberCtx.globalAlpha = a * 0.45;
      emberCtx.lineWidth = e.r * 0.9;
      emberCtx.beginPath();
      emberCtx.moveTo(e.x, e.y);
      emberCtx.lineTo(e.x - (e.x - e.px) * 4.2, e.y - (e.y - e.py) * 4.2);
      emberCtx.stroke();

      // Hot core spark
      emberCtx.globalAlpha = a;
      emberCtx.fillStyle = e.color;
      emberCtx.beginPath();
      emberCtx.arc(e.x, e.y, e.r, 0, Math.PI * 2);
      emberCtx.fill();
    }
    cursorState.vx *= 0.85;
    cursorState.vy *= 0.85;
    emberCtx.globalAlpha = 1;
    emberCtx.globalCompositeOperation = "source-over";
    emberRaf = requestAnimationFrame(stepEmbers);
  }

  function startEmbersLoop() {
    if (!emberCanvas) initEmberCanvas();
    emberCanvas.style.opacity = "0.86";
    if (!emberRaf) emberRaf = requestAnimationFrame(stepEmbers);
  }

  function stopEmbersLoop() {
    if (emberRaf) {
      cancelAnimationFrame(emberRaf);
      emberRaf = 0;
    }
    if (emberCtx && emberCanvas) {
      emberCtx.clearRect(0, 0, window.innerWidth, window.innerHeight);
    }
  }

  function toggleEmbers() {
    PREFS.embersOn = !PREFS.embersOn;
    localStorage.setItem("poe2_fx_embers", PREFS.embersOn ? "on" : "off");
    if (PREFS.embersOn) {
      startEmbersLoop();
    } else {
      stopEmbersLoop();
      if (emberCanvas) emberCanvas.style.opacity = "0";
    }
    syncFxButtons();
  }

  function toggleSfx() {
    PREFS.sfxOn = !PREFS.sfxOn;
    localStorage.setItem("poe2_fx_sfx", PREFS.sfxOn ? "on" : "off");
    syncFxButtons();
    if (PREFS.sfxOn) playSound("tink");
  }

  function syncFxButtons() {
    const fxBtn = document.getElementById("topbar-fx-btn");
    const sfxBtn = document.getElementById("topbar-sfx-btn");
    if (fxBtn) {
      fxBtn.classList.toggle("active", PREFS.embersOn);
      fxBtn.title = PREFS.embersOn ? "余烬粒子动效已开启（点击暂停）" : "余烬粒子动效已暂停（点击开启）";
    }
    if (sfxBtn) {
      sfxBtn.classList.toggle("active", PREFS.sfxOn);
      sfxBtn.title = PREFS.sfxOn ? "锻造与神圣光柱音效已开启（点击静音）" : "音效已静音（点击开启锻造与掉宝音效）";
    }
  }

  // =========================================================================
  // 3. Isolated Burst VFX Overlay (Loot Beams, Runic Click Rings, Sparks)
  // =========================================================================
  let vfxCanvas = null;
  let vfxCtx = null;
  let vfxParticles = [];
  let vfxRings = [];
  let vfxBeams = [];
  let vfxArcs = [];
  let vfxRunes = [];
  let vfxRaf = 0;

  function ensureVfxCanvas() {
    if (vfxCanvas) return;
    vfxCanvas = document.createElement("canvas");
    vfxCanvas.id = "poe2-vfx-layer";
    vfxCanvas.setAttribute("aria-hidden", "true");
    vfxCanvas.style.cssText = "position:fixed;inset:0;width:100vw;height:100vh;pointer-events:none;z-index:990;";
    document.body.appendChild(vfxCanvas);
    vfxCtx = vfxCanvas.getContext("2d");
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      vfxCanvas.width = Math.round(window.innerWidth * dpr);
      vfxCanvas.height = Math.round(window.innerHeight * dpr);
      vfxCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };
    resize();
    window.addEventListener("resize", resize);
  }

  function spawnClickRune(cx, cy, color) {
    if (reducedMotionQuery.matches) return;
    ensureVfxCanvas();
    const col = color || "#F2CE84";
    vfxRunes.push({ x: cx, y: cy, r: 6, maxR: 34, rot: Math.random() * Math.PI, life: 1.0, color: col });
    for (let i = 0; i < 6; i++) {
      const ang = (i / 6) * Math.PI * 2 + Math.random() * 0.4;
      const spd = 1.4 + Math.random() * 1.8;
      vfxParticles.push({
        x: cx, y: cy,
        vx: Math.cos(ang) * spd, vy: Math.sin(ang) * spd - 0.5,
        r: 1.3 + Math.random() * 1.2,
        life: 0.9, decay: 0.045, gravity: 0.03, color: col,
      });
    }
    if (!vfxRaf) vfxRaf = requestAnimationFrame(stepVfx);
  }

  function spawnBurst(cx, cy, style) {
    if (reducedMotionQuery.matches) return;
    ensureVfxCanvas();
    const colorMap = {
      gold: ["#F7D78C", "#E2AA52", "#FFF4D1"],
      divine: ["#FFF6D4", "#F7CA63", "#D99232"],
      mirror: ["#FFFFFF", "#FFE89E", "#7CEEFF", "#F7B955"],
      vaal: ["#FF5566", "#D62839", "#FF9A8B"],
      abyss: ["#79F2AD", "#34D399", "#C2FFE0"],
      fracture: ["#FFE49E", "#E6B450", "#FFF8E1"],
      annul: ["#C4B5FD", "#8B5CF6", "#E9D5FF"],
      unique: ["#FFB26B", "#E07A33", "#FFE1C2"],
      arcane: ["#7DD3FC", "#38BDF8", "#BAE6FD"],
    };
    const cols = colorMap[style] || colorMap.gold;
    const count = (style === "divine" || style === "mirror" || style === "unique") ? 46 : 28;

    for (let i = 0; i < count; i++) {
      const ang = Math.random() * Math.PI * 2;
      const spd = (style === "annul" ? -1 : 1) * (2.0 + Math.random() * 5.0);
      const startDist = style === "annul" ? 72 + Math.random() * 35 : 4 + Math.random() * 16;
      vfxParticles.push({
        x: cx + Math.cos(ang) * startDist,
        y: cy + Math.sin(ang) * startDist,
        vx: Math.cos(ang) * spd,
        vy: Math.sin(ang) * spd - (style === "abyss" ? 2.6 : 1.0),
        r: 1.6 + Math.random() * 2.8,
        life: 1.0,
        decay: 0.020 + Math.random() * 0.016,
        gravity: style === "abyss" ? -0.045 : (style === "annul" ? 0 : 0.065),
        color: cols[Math.floor(Math.random() * cols.length)],
      });
    }

    vfxRings.push({
      x: cx, y: cy,
      r: style === "annul" ? 92 : 10,
      vr: style === "annul" ? -3.6 : 4.8,
      life: 1.0, color: cols[0],
    });
    vfxRunes.push({ x: cx, y: cy, r: 14, maxR: 84, rot: 0, life: 1.0, color: cols[0] });

    if (style === "divine" || style === "mirror" || style === "unique") {
      vfxBeams.push({
        x: cx, y: cy,
        width: style === "mirror" ? 92 : 60,
        life: 1.0,
        color: style === "unique" ? "rgba(224, 122, 51," : (style === "mirror" ? "rgba(255, 232, 158," : "rgba(247, 202, 99,"),
      });
    }

    if (style === "vaal" || style === "fracture") {
      for (let k = 0; k < 6; k++) {
        const ang = (k / 6) * Math.PI * 2 + Math.random() * 0.45;
        const pts = [{ x: cx, y: cy }];
        let px = cx, py = cy;
        for (let s = 0; s < 6; s++) {
          px += Math.cos(ang + (Math.random() - 0.5) * 0.95) * 28;
          py += Math.sin(ang + (Math.random() - 0.5) * 0.95) * 28;
          pts.push({ x: px, y: py });
        }
        vfxArcs.push({ pts, life: 1.0, color: style === "vaal" ? "#FF4757" : "#F5CF7A" });
      }
    }

    if (!vfxRaf) vfxRaf = requestAnimationFrame(stepVfx);
  }

  function stepVfx() {
    if (!vfxCtx) { vfxRaf = 0; return; }
    const w = window.innerWidth, h = window.innerHeight;
    vfxCtx.clearRect(0, 0, w, h);
    vfxCtx.globalCompositeOperation = "lighter";

    // Vertical Loot Filter Beams
    for (let i = vfxBeams.length - 1; i >= 0; i--) {
      const b = vfxBeams[i];
      b.life -= 0.020;
      if (b.life <= 0) { vfxBeams.splice(i, 1); continue; }
      const bw = b.width * (0.65 + 0.35 * b.life);
      const grad = vfxCtx.createLinearGradient(b.x - bw, 0, b.x + bw, 0);
      grad.addColorStop(0, b.color + "0)");
      grad.addColorStop(0.5, b.color + (b.life * 0.58).toFixed(3) + ")");
      grad.addColorStop(1, b.color + "0)");
      vfxCtx.fillStyle = grad;
      vfxCtx.fillRect(b.x - bw, Math.max(0, b.y - 460), bw * 2, 520);
    }

    // Geometric Rotating Runic Shockwaves (Octagonal Diamond Seals)
    for (let i = vfxRunes.length - 1; i >= 0; i--) {
      const rn = vfxRunes[i];
      rn.life -= 0.042;
      if (rn.life <= 0) { vfxRunes.splice(i, 1); continue; }
      const t = 1 - rn.life;
      const rad = rn.r + (rn.maxR - rn.r) * (1 - Math.pow(1 - t, 3));
      vfxCtx.save();
      vfxCtx.translate(rn.x, rn.y);
      vfxCtx.rotate(rn.rot + t * 0.9);
      vfxCtx.strokeStyle = rn.color;
      vfxCtx.globalAlpha = rn.life * 0.72;
      vfxCtx.lineWidth = 1.4;
      vfxCtx.strokeRect(-rad * 0.7, -rad * 0.7, rad * 1.4, rad * 1.4);
      vfxCtx.rotate(Math.PI / 4);
      vfxCtx.globalAlpha = rn.life * 0.45;
      vfxCtx.strokeRect(-rad * 0.7, -rad * 0.7, rad * 1.4, rad * 1.4);
      vfxCtx.restore();
    }

    // Shockwave Rings
    for (let i = vfxRings.length - 1; i >= 0; i--) {
      const r = vfxRings[i];
      r.r = Math.max(2, r.r + r.vr);
      r.life -= 0.038;
      if (r.life <= 0) { vfxRings.splice(i, 1); continue; }
      vfxCtx.strokeStyle = r.color;
      vfxCtx.globalAlpha = r.life * 0.65;
      vfxCtx.lineWidth = 2.2 * r.life;
      vfxCtx.beginPath();
      vfxCtx.arc(r.x, r.y, r.r, 0, Math.PI * 2);
      vfxCtx.stroke();
    }

    // Lightning / Fracture Arcs
    for (let i = vfxArcs.length - 1; i >= 0; i--) {
      const a = vfxArcs[i];
      a.life -= 0.05;
      if (a.life <= 0) { vfxArcs.splice(i, 1); continue; }
      vfxCtx.strokeStyle = a.color;
      vfxCtx.globalAlpha = a.life * 0.9;
      vfxCtx.lineWidth = 2.0 * a.life;
      vfxCtx.beginPath();
      a.pts.forEach((p, idx) => idx === 0 ? vfxCtx.moveTo(p.x, p.y) : vfxCtx.lineTo(p.x, p.y));
      vfxCtx.stroke();
    }

    // Sparks
    for (let i = vfxParticles.length - 1; i >= 0; i--) {
      const p = vfxParticles[i];
      p.x += p.vx;
      p.y += p.vy;
      p.vy += p.gravity;
      p.vx *= 0.96;
      p.life -= p.decay;
      if (p.life <= 0) { vfxParticles.splice(i, 1); continue; }
      vfxCtx.globalAlpha = p.life;
      vfxCtx.fillStyle = p.color;
      vfxCtx.beginPath();
      vfxCtx.arc(p.x, p.y, p.r * (0.4 + 0.6 * p.life), 0, Math.PI * 2);
      vfxCtx.fill();
    }

    vfxCtx.globalAlpha = 1;
    vfxCtx.globalCompositeOperation = "source-over";
    if (vfxParticles.length || vfxRings.length || vfxBeams.length || vfxArcs.length || vfxRunes.length) {
      vfxRaf = requestAnimationFrame(stepVfx);
    } else {
      vfxRaf = 0;
    }
  }

  // =========================================================================
  // 4. Floating PoE2 Combat / Crafting Callout Text
  // =========================================================================
  function spawnFloatingText(x, y, text, tone) {
    if (!text) return;
    const el = document.createElement("div");
    el.className = `poe-float-text tone-${tone || "gold"}`;
    el.textContent = text;
    el.style.left = `${Math.round(x)}px`;
    el.style.top = `${Math.round(y)}px`;
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 1180);
  }

  function onForgeAction(action, newItem, prevItem) {
    const card = document.getElementById("fg-item-card");
    if (!card) return;
    const rect = card.getBoundingClientRect();
    const cx = rect.left + rect.width * 0.5;
    const cy = rect.top + Math.min(rect.height * 0.42, 136);

    let fxStyle = "gold";
    let snd = "orb";
    let animClass = "fx-slam-gold";
    let callout = "词缀重塑";
    let tone = "gold";

    // Detect newly added / changed affix text for live combat-text callout
    const oldSet = new Set([
      ...((prevItem && prevItem.prefixes) || []).map(m => m.rolled_text || m.text),
      ...((prevItem && prevItem.suffixes) || []).map(m => m.rolled_text || m.text),
    ]);
    const newMods = [
      ...((newItem && newItem.prefixes) || []).map(m => ({ ...m, side: "前缀" })),
      ...((newItem && newItem.suffixes) || []).map(m => ({ ...m, side: "后缀" })),
    ].filter(m => !oldSet.has(m.rolled_text || m.text));

    if (action === "divine") {
      fxStyle = "divine"; snd = "divine"; animClass = "fx-slam-divine";
      callout = "✦ 神圣重随 TINK!"; tone = "divine";
    } else if (action === "vaal") {
      fxStyle = "vaal"; snd = "vaal"; animClass = "fx-slam-vaal";
      callout = newItem?.vaal_enchant ? "✦ 瓦尔腐化附魔成功!" : "✦ 瓦尔已腐化!"; tone = "vaal";
    } else if (action === "fracture") {
      fxStyle = "fracture"; snd = "fracture"; animClass = "fx-slam-gold";
      const fr = [...(newItem?.prefixes || []), ...(newItem?.suffixes || [])].find(m => m.fractured);
      callout = fr ? `✦ 破裂锁定：${(fr.rolled_text || "").slice(0, 14)}` : "✦ 词缀破裂锁定!"; tone = "divine";
    } else if (String(action).startsWith("bone_")) {
      fxStyle = "abyss"; snd = "abyss"; animClass = "fx-slam-abyss";
      callout = newMods.length ? `✦ 深渊渎灵：${(newMods[0].rolled_text || "").slice(0, 14)}` : "✦ 深渊渎灵注入!"; tone = "abyss";
    } else if (action === "annul") {
      fxStyle = "annul"; snd = "annul"; animClass = "fx-slam-gold";
      callout = "✕ 剥离 1 条词缀"; tone = "annul";
    } else if (action === "chance" && newItem?.rarity === "unique") {
      fxStyle = "unique"; snd = "tink"; animClass = "fx-slam-divine";
      callout = `✦ 传奇诞生：${newItem.item_name || "暗金"}!`; tone = "unique";
    } else if (String(action).includes("exalt") || action === "alchemy" || action === "essence" || action === "regal") {
      fxStyle = "gold"; snd = "exalt"; animClass = "fx-slam-gold";
      if (newMods.length === 1) {
        const m = newMods[0];
        const tTag = m.tier === 1 ? "★T1 " : (m.tier ? `T${m.tier} ` : "");
        callout = `+${tTag}${m.side}：${(m.rolled_text || "").slice(0, 14)}`;
        if (m.tier === 1) { fxStyle = "divine"; tone = "divine"; snd = "tink"; }
      } else if (newMods.length > 1) {
        callout = `+${newMods.length} 条稀有词缀锻成`;
      }
    } else if (action === "rune" || action === "socket") {
      fxStyle = "arcane"; snd = "orb"; animClass = "fx-slam-gold";
      callout = action === "rune" ? "✦ 符文镶嵌激活" : "✦ 孔位扩容"; tone = "arcane";
    } else if (action === "chaos") {
      fxStyle = "gold"; snd = "orb"; animClass = "fx-slam-gold";
      callout = newMods.length ? `混沌重洗：${(newMods[0].rolled_text || "").slice(0, 14)}` : "混沌重随完成";
    }

    playSound(snd);
    spawnBurst(cx, cy, fxStyle);
    spawnFloatingText(cx, rect.top + 38, callout, tone);

    card.classList.remove("fx-slam-gold", "fx-slam-vaal", "fx-slam-divine", "fx-slam-abyss");
    void card.offsetWidth;
    card.classList.add(animClass);
    setTimeout(() => card.classList.remove(animClass), 640);

    if (prevItem && newItem) {
      requestAnimationFrame(() => {
        card.querySelectorAll(".forge-affix-row").forEach(row => {
          const txt = (row.querySelector("span")?.textContent || "").trim();
          if (txt && !oldSet.has(txt)) {
            row.classList.add("affix-fresh");
          }
        });
      });
    }
  }

  // =========================================================================
  // 5. 3D Holographic Card Tilt + Torchlight Spotlight + Magnetic CTA + Click Runes
  // =========================================================================
  const SPOTLIGHT_SEL = ".example-card, .u-list-card, .curr-btn, .omen-btn, .pob-slot-card, .forge-item-card, .kpi, .plaza-card";
  const TILT_SEL = ".example-card, .u-list-card, .forge-item-card, .kpi, .plaza-card";
  const MAGNET_SEL = ".btn-primary";
  const RUNE_CLICK_SEL = ".btn-primary, .ws-tab, .curr-btn, .omen-btn, .poe-orb-wrap, .fx-shrine-btn, .adm-nav-btn";

  let activeTiltEl = null;
  let activeMagnetEl = null;
  let ptrRaf = 0;
  let lastPtrEvt = null;

  function resetTilt(el) {
    if (!el) return;
    el.style.transform = "";
    el.classList.remove("is-tilting");
  }

  function initInteractivePhysics() {
    document.addEventListener("pointermove", (e) => {
      cursorState.vx = e.clientX - cursorState.x;
      cursorState.vy = e.clientY - cursorState.y;
      cursorState.x = e.clientX;
      cursorState.y = e.clientY;
      if (reducedMotionQuery.matches) return;

      lastPtrEvt = e;
      if (!ptrRaf) {
        ptrRaf = requestAnimationFrame(() => {
          ptrRaf = 0;
          const ev = lastPtrEvt;
          if (!ev || !ev.target || !ev.target.closest) return;

          // Spotlight coords
          const spotEl = ev.target.closest(SPOTLIGHT_SEL);
          if (spotEl) {
            const r = spotEl.getBoundingClientRect();
            spotEl.style.setProperty("--mx", `${Math.round(ev.clientX - r.left)}px`);
            spotEl.style.setProperty("--my", `${Math.round(ev.clientY - r.top)}px`);
          }

          // Zero-blur 2D Metallic Sheen & Crisp Elevation (no 3D perspective raster blur on Windows ClearType)
          const tiltEl = ev.target.closest(TILT_SEL);
          if (activeTiltEl && activeTiltEl !== tiltEl) {
            resetTilt(activeTiltEl);
            activeTiltEl = null;
          }
          if (tiltEl) {
            activeTiltEl = tiltEl;
            const r = tiltEl.getBoundingClientRect();
            const nx = ((ev.clientX - r.left) / Math.max(1, r.width)) - 0.5;
            tiltEl.classList.add("is-tilting");
            tiltEl.style.transform = "translateY(-2px)";
            tiltEl.style.setProperty("--sheen-x", `${Math.round((nx + 0.5) * 100)}%`);
          }

          // Integer-pixel Subtle Magnetic Pull on Primary CTAs (zero subpixel text blur)
          const magEl = ev.target.closest(MAGNET_SEL);
          if (activeMagnetEl && activeMagnetEl !== magEl) {
            activeMagnetEl.style.transform = "";
            activeMagnetEl = null;
          }
          if (magEl && !magEl.disabled) {
            activeMagnetEl = magEl;
            const r = magEl.getBoundingClientRect();
            const dx = Math.round(((ev.clientX - (r.left + r.width / 2)) / Math.max(1, r.width / 2)) * 2);
            const dy = Math.round(((ev.clientY - (r.top + r.height / 2)) / Math.max(1, r.height / 2)) * 2);
            magEl.style.transform = `translate(${dx}px, ${dy}px)`;
          }
        });
      }
    }, { passive: true });

    document.addEventListener("pointerleave", () => {
      resetTilt(activeTiltEl); activeTiltEl = null;
      if (activeMagnetEl) { activeMagnetEl.style.transform = ""; activeMagnetEl = null; }
    });

    // Runic Click Shockwave on key controls
    document.addEventListener("pointerdown", (e) => {
      if (reducedMotionQuery.matches) return;
      const target = e.target && e.target.closest ? e.target.closest(RUNE_CLICK_SEL) : null;
      if (!target || target.disabled) return;
      const col = target.classList.contains("fx-shrine-btn")
        ? "#FF6B78"
        : target.querySelector?.(".poe-orb-mana") ? "#58C8FA" : "#F2CE84";
      spawnClickRune(e.clientX, e.clientY, col);
    }, { passive: true });
  }

  // =========================================================================
  // 6. Physical Liquid-Bronze Sliding Nav Indicator (Spring Glide)
  // =========================================================================
  function syncNavGlide(containerSel, activeSel) {
    const nav = document.querySelector(containerSel);
    if (!nav) return;
    let rail = nav.querySelector(".nav-glide-pill");
    if (!rail) {
      rail = document.createElement("div");
      rail.className = "nav-glide-pill";
      rail.setAttribute("aria-hidden", "true");
      nav.prepend(rail);
    }
    const active = nav.querySelector(activeSel);
    if (!active || active.offsetWidth === 0) {
      rail.style.opacity = "0";
      return;
    }
    rail.style.opacity = "1";
    rail.style.width = `${Math.round(active.offsetWidth)}px`;
    rail.style.height = `${Math.round(active.offsetHeight)}px`;
    rail.style.transform = `translate(${Math.round(active.offsetLeft)}px, ${Math.round(active.offsetTop)}px)`;
  }

  function syncAllNavGlides() {
    syncNavGlide(".ws-nav", ".ws-tab.active");
    syncNavGlide(".adm-nav-rail", ".adm-nav-btn.active");
  }

  // =========================================================================
  // 7. Animated Count-Up Utility (Used by Admin Console KPIs & Stats)
  // =========================================================================
  function animateNumber(el, targetVal, opts) {
    if (!el) return;
    const { prefix = "", suffix = "", decimals = 0, duration = 640 } = opts || {};
    const target = Number(targetVal) || 0;
    if (reducedMotionQuery.matches || duration <= 0) {
      el.textContent = prefix + target.toFixed(decimals) + suffix;
      return;
    }
    const start = Number(el.dataset.lastNum || 0);
    el.dataset.lastNum = String(target);
    const t0 = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - t0) / duration);
      const ease = 1 - Math.pow(1 - p, 3);
      const cur = start + (target - start) * ease;
      el.textContent = prefix + cur.toFixed(decimals) + suffix;
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }

  // =========================================================================
  // 8. PoE2 Iconic Life & Mana Dual-Orb HUD Controller
  // =========================================================================
  function updateOrbs({ balanceCny, maxCny = 5.0, dailyRemaining, dailyLimit, freeBetaMode, ragChunks, thinking } = {}) {
    const lifeOrb = document.getElementById("poe-life-orb");
    const lifeVal = document.getElementById("poe-life-val");
    const lifeLbl = document.getElementById("poe-life-lbl");
    const manaOrb = document.getElementById("poe-mana-orb");
    const manaVal = document.getElementById("poe-mana-val");

    if (freeBetaMode && dailyLimit != null && lifeOrb) {
      const lim = Math.max(1, Number(dailyLimit) || 20);
      const rem = Math.max(0, Math.min(lim, Number(dailyRemaining ?? lim)));
      const pct = rem === 0 ? 4 : Math.max(12, Math.min(100, Math.round((rem / lim) * 100)));
      lifeOrb.style.setProperty("--orb-fill", `${pct}%`);
      if (lifeVal) lifeVal.textContent = `${rem}/${lim}`;
      if (lifeLbl) lifeLbl.textContent = "今日次数";
    } else if (balanceCny != null && lifeOrb) {
      const b = Math.max(0, Number(balanceCny) || 0);
      const cap = Math.max(maxCny, b, 5.0);
      const pct = Math.max(8, Math.min(100, Math.round((b / cap) * 100)));
      lifeOrb.style.setProperty("--orb-fill", `${pct}%`);
      if (lifeVal) lifeVal.textContent = `¥${b.toFixed(2)}`;
      if (lifeLbl) lifeLbl.textContent = "额度生命";
    }
    if (ragChunks != null && manaOrb) {
      const k = ragChunks >= 10000 ? `${(ragChunks / 10000).toFixed(1)}万` : String(ragChunks);
      if (manaVal) manaVal.textContent = k;
      manaOrb.style.setProperty("--orb-fill", "88%");
    }
    if (thinking != null && manaOrb) {
      manaOrb.classList.toggle("surging", !!thinking);
    }
  }

  // =========================================================================
  // 9. Vaal Fortune & Divine Loot-Beam Mini-Shrine (Playful PoE2 Toy)
  // =========================================================================
  const LOOT_TABLE = [
    { weight: 1,  tier: "mirror",  name: "卡兰德的魔镜", en: "至高神话通货", tag: "镜子级神话掉落", tip: "全瓦尔克拉斯最稀有通货！今天建议直接冲 15 阶巅峰首领或给毕业底材拍破裂！", ask: "如果我在流放之路2拿到一面卡兰德的魔镜或同等镜子级预算，推荐直接抄哪套终局构筑？" },
    { weight: 7,  tier: "divine",  name: "神圣石", en: "终局通用硬通货", tag: "清脆叮响！终局硬通货", tip: "清脆的掉宝叮响！当前赛季市价硬通货，适合直购核心暗金或微调顶级词缀数值。", ask: "帮我查一下当前神圣石实时汇率，以及 1–5 神圣石预算最值得优先提升什么部位？" },
    { weight: 6,  tier: "divine",  name: "消减预兆", en: "高阶洗词灵魂预兆", tag: "清脆叮响！顶级做装预兆", tip: "配合混沌石精准移除最低物品等级词缀，高阶毕业装锁前缀洗后缀的灵魂通货。", ask: "查一下消减预兆最新市价，并告诉我做装时什么时候该用消减预兆、什么时候该止损换底材？" },
    { weight: 5,  tier: "unique",  name: "猎首", en: "刷图速刷传奇腰带", tag: "清脆叮响！终局传奇腰带", tip: "刷图速刷神级腰带，偷取稀有怪物词缀滚雪球清图。", ask: "流放之路2里猎首最适合搭配哪些清图速刷构筑？" },
    { weight: 7,  tier: "unique",  name: "拉其塔之流", en: "元素抗性反转血统辅助", tag: "清脆叮响！血统辅助宝石", tip: "反转敌人元素抗性，把高抗首领变负抗木桩！注意别和重降抗诅咒/曝露反协同。", ask: "详细讲一下血统辅助拉其塔之流的反转抗性机制，哪些流派带它收益最大？" },
    { weight: 8,  tier: "unique",  name: "阿兹里的圣礼", en: "常驻低血保留血统辅助", tag: "清脆叮响！血统低血核心", tip: "把精魂保留转为生命保留，精准触发常驻低血点亮「处决 III」与「苦痛灵曲」！", ask: "阿兹里的圣礼怎么配合处决 III 和苦痛灵曲达成常驻低血增伤闭环？" },
    { weight: 10, tier: "fracture", name: "破裂宝珠", en: "锁定词缀核心通货", tag: "1.0 锁词核心", tip: "1.0 版本要求物品至少 4 条可破裂非渎灵词缀，锁中 1 阶 +5 技能等级直接起飞！", ask: "1.0 破裂宝珠的使用门槛是什么？哪些 1 阶词缀最值得砸破裂锁词？" },
    { weight: 14, tier: "gold",    name: "天界合金", en: "前缀技能等级工艺合金", tag: "0.5 唯一前缀 +1 法术", tip: "全游戏唯一能给法杖/长杖前缀拍出 +1 所有法术技能等级的工艺合金（注意单工艺上限）！", ask: "法杖上天界合金和 +5 闪电法术后缀怎么配合做出 +6 毕业法杖？" },
    { weight: 16, tier: "abyss",   name: "远古颚骨", en: "深渊高阶渎灵骨头", tag: "亵渎高阶词缀", tip: "物等下限 ≥40 即可注入高档位渎灵词缀，配合光明预兆可定向循环洗词！", ask: "远古颚骨、啃噬颚骨和异变锁骨在做装里各自怎么用最省钱？" },
    { weight: 18, tier: "vaal",    name: "瓦尔宝珠（腐化双成功）", en: "瓦尔腐化附魔通货", tag: "瓦尔终极博弈", tip: "切记 0.5.4 铁律：插槽绑定符文必须【先插再瓦】，腐化后仅可更换普通符文！", ask: "一件毕业法杖/胸甲在瓦尔宝珠腐化前必须做好哪 4 步检查，能瓦出哪些顶级附魔？" },
    { weight: 22, tier: "orb",     name: "点金石 × 3", en: "官方标准译名：点金石", tag: "开荒实用通货", tip: "记住官方中文叫「点金石」，0.3.1+ 可直接对蓝装使用重随为 4 词缀黄装，高物等毕业底材慎用！", ask: "做装什么时候适合用点金石，什么时候必须用强效蜕变石起手？" },
  ];
  const FORTUNES = [
    { sign: "大吉 · 神圣眷顾", map: "15 阶裂隙 + 先行者石碑三叠", build: "精编 01 · 古灵双躲闪黑焰自爆车", tip: "今日手气极佳，适合冲 81+ 法杖锁 1 阶 +5 技能等级！" },
    { sign: "上吉 · 瓦尔庇佑", map: "15 阶祭坛仪式（盯消减预兆）", build: "精编 10 · 奇塔弗匠师白甲站撸堡垒", tip: "刷仪式优先留点数锁消减预兆与左/右旋预兆。" },
    { sign: "中吉 · 深渊低语", map: "15 阶迷雾涂油（攒液化情感）", build: "精编 02 · 萨满绑定符文万蓝大法师", tip: "插卡古兰绑定符文前千万别先拍瓦尔宝珠！" },
    { sign: "玄机 · 试炼启示", map: "丝克玛试炼 / 混沌试炼 4 阶", build: "精编 04 · 血法师献祭之心堆血暴击", tip: "进异界前先检查三系元素裸抗是否满 135%（抗 -60% 惩罚）。" },
  ];

  const shrineStats = { rolls: 0, divines: 0, mirrors: 0, lastItem: null };

  function openShrineModal(open = true) {
    const bg = document.getElementById("shrine-modal-bg");
    if (!bg) return;
    bg.classList.toggle("open", open);
    if (open) {
      playSound("tab");
      if (!shrineStats.rolls) rollShrineFortune();
    }
  }

  function rollShrineLoot() {
    const totalW = LOOT_TABLE.reduce((s, x) => s + x.weight, 0);
    let r = Math.random() * totalW;
    let picked = LOOT_TABLE[LOOT_TABLE.length - 1];
    for (const item of LOOT_TABLE) {
      r -= item.weight;
      if (r <= 0) { picked = item; break; }
    }
    shrineStats.rolls += 1;
    if (picked.tier === "divine") shrineStats.divines += 1;
    if (picked.tier === "mirror") shrineStats.mirrors += 1;
    shrineStats.lastItem = picked;

    const plate = document.getElementById("shrine-drop-plate");
    if (plate) {
      const rect = plate.getBoundingClientRect();
      spawnBurst(rect.left + rect.width * 0.5, rect.top + rect.height * 0.5, picked.tier);
      spawnFloatingText(rect.left + rect.width * 0.5, rect.top + 22, `✦ ${picked.name}`, picked.tier);
      plate.className = `shrine-drop-plate tier-${picked.tier}`;
      plate.innerHTML = `
        <div class="shrine-drop-tag">${picked.tag}</div>
        <div class="shrine-drop-name">${picked.name}</div>
        <div class="shrine-drop-en mono-num">${picked.en}</div>
        <div class="shrine-drop-tip">${picked.tip}</div>
      `;
    }
    const statEl = document.getElementById("shrine-stats-line");
    if (statEl) {
      statEl.textContent = `本次神龛试手：${shrineStats.rolls} 次 ｜ 听响神圣/预兆 ${shrineStats.divines} 次 ｜ 魔镜 ${shrineStats.mirrors} 次`;
    }
    const askBtn = document.getElementById("shrine-ask-btn");
    if (askBtn) askBtn.style.display = "inline-flex";

    if (picked.tier === "mirror") playSound("mirror");
    else if (picked.tier === "divine" || picked.tier === "unique") playSound("tink");
    else if (picked.tier === "vaal") playSound("vaal");
    else if (picked.tier === "fracture") playSound("fracture");
    else if (picked.tier === "abyss") playSound("abyss");
    else playSound("exalt");
  }

  function rollShrineFortune() {
    const f = FORTUNES[Math.floor(Math.random() * FORTUNES.length)];
    const el = document.getElementById("shrine-fortune-box");
    if (el) {
      el.innerHTML = `
        <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:5px">
          <strong style="color:var(--gold-strong);font-family:var(--font-display)">${f.sign}</strong>
          <span style="font-size:12px;color:var(--gem-teal)">推荐策略：${f.map}</span>
        </div>
        <div style="font-size:12.5px;color:var(--text);margin-bottom:3px">今日契合流派：<strong style="color:var(--unique-text)">${f.build}</strong></div>
        <div style="font-size:12px;color:var(--muted)">${f.tip}</div>
      `;
    }
  }

  function askAiAboutShrineDrop() {
    if (!shrineStats.lastItem) return;
    const q = shrineStats.lastItem.ask;
    openShrineModal(false);
    if (typeof window.switchWorkspace === "function") window.switchWorkspace("chat");
    const inp = document.getElementById("chat-input");
    if (inp) { inp.value = q; inp.focus(); }
    if (typeof window.sendChat === "function") window.sendChat();
  }

  // =========================================================================
  // Init
  // =========================================================================
  function init() {
    initEmberCanvas();
    initInteractivePhysics();
    setTimeout(syncAllNavGlides, 60);
    window.addEventListener("resize", syncAllNavGlides);
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(syncAllNavGlides).catch(() => {});
    }
    fetch("/api/health").then(r => r.json()).then(d => {
      if (d && d.rag_chunks) updateOrbs({ ragChunks: d.rag_chunks });
    }).catch(() => {});
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }

  global.PoE2FX = {
    playSound,
    spawnBurst,
    spawnClickRune,
    spawnFloatingText,
    onForgeAction,
    syncNavGlide,
    syncAllNavGlides,
    animateNumber,
    toggleEmbers,
    toggleSfx,
    updateOrbs,
    openShrineModal,
    rollShrineLoot,
    rollShrineFortune,
    askAiAboutShrineDrop,
  };
})(window);
