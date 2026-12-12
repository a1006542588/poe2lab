/**
 * PoE2 Foundry — 3D Semantic Vector Galaxy Engine (Pure WebGL + GLSL + HiDPI HUD)
 * Zero external CDN dependencies. Renders all 15,782+ 256-dim semantic embeddings at 60fps:
 *   - 3 morphable 3D manifolds: Galaxy (14-Source Nebulae) / Semantic (Balanced PCA-3D) / Sphere (Knowledge Globe)
 *   - Additive soft-core star-sprite GLSL shader with depth attenuation & breathing highlights
 *   - Animated curved 3D Bezier energy filaments (Query -> Top-K RRF Hits & Node -> 256-dim Cosine Neighbors)
 *   - Exact pixel-accurate hover/click picking across all 15,782 points + damped orbit/zoom/pan + Fly-To camera
 *   - Automatic Canvas2D fallback if WebGL is unavailable
 */
(function (global) {
  "use strict";

  // -------------------- Minimal Column-Major Mat4 Utilities --------------------
  function mat4Perspective(fovRad, aspect, near, far) {
    const f = 1.0 / Math.tan(fovRad * 0.5);
    const nf = 1.0 / (near - far);
    return new Float32Array([
      f / aspect, 0, 0, 0,
      0, f, 0, 0,
      0, 0, (far + near) * nf, -1,
      0, 0, (2 * far * near) * nf, 0,
    ]);
  }

  function mat4LookAt(eye, target, up) {
    let zx = eye[0] - target[0], zy = eye[1] - target[1], zz = eye[2] - target[2];
    let len = Math.hypot(zx, zy, zz) || 1;
    zx /= len; zy /= len; zz /= len;

    let xx = up[1] * zz - up[2] * zy;
    let xy = up[2] * zx - up[0] * zz;
    let xz = up[0] * zy - up[1] * zx;
    len = Math.hypot(xx, xy, xz) || 1;
    xx /= len; xy /= len; xz /= len;

    const yx = zy * xz - zz * xy;
    const yy = zz * xx - zx * xz;
    const yz = zx * xy - zy * xx;

    return new Float32Array([
      xx, yx, zx, 0,
      xy, yy, zy, 0,
      xz, yz, zz, 0,
      -(xx * eye[0] + xy * eye[1] + xz * eye[2]),
      -(yx * eye[0] + yy * eye[1] + yz * eye[2]),
      -(zx * eye[0] + zy * eye[1] + zz * eye[2]),
      1,
    ]);
  }

  function mat4Multiply(a, b) {
    const out = new Float32Array(16);
    for (let c = 0; c < 4; c++) {
      const b0 = b[c * 4], b1 = b[c * 4 + 1], b2 = b[c * 4 + 2], b3 = b[c * 4 + 3];
      out[c * 4 + 0] = a[0] * b0 + a[4] * b1 + a[8] * b2 + a[12] * b3;
      out[c * 4 + 1] = a[1] * b0 + a[5] * b1 + a[9] * b2 + a[13] * b3;
      out[c * 4 + 2] = a[2] * b0 + a[6] * b1 + a[10] * b2 + a[14] * b3;
      out[c * 4 + 3] = a[3] * b0 + a[7] * b1 + a[11] * b2 + a[15] * b3;
    }
    return out;
  }

  function hexToRgb01(hex) {
    const h = (hex || "#94A3B8").replace("#", "");
    const n = parseInt(h.length === 3 ? h.split("").map(c => c + c).join("") : h, 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }

  function easeInOutCubic(t) {
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  }

  // -------------------- GLSL Shaders --------------------
  const POINT_VS = `
    precision highp float;
    attribute vec3 a_posA;
    attribute vec3 a_posB;
    attribute vec3 a_color;
    attribute vec3 a_state;   // x: size, y: alpha, z: glow/pulse
    attribute float a_seed;

    uniform mat4 u_view;
    uniform mat4 u_proj;
    uniform float u_morph;
    uniform float u_time;
    uniform float u_pointScale;

    varying vec3 v_color;
    varying float v_alpha;
    varying float v_glow;

    void main() {
      vec3 pos = mix(a_posA, a_posB, u_morph);
      // 极轻微的有机呼吸漂移（仅对高亮节点略强，背景保持精确位置）
      float drift = (0.0012 + a_state.z * 0.0045);
      pos.y += sin(u_time * 1.45 + a_seed * 6.2831) * drift;

      vec4 viewPos = u_view * vec4(pos, 1.0);
      gl_Position = u_proj * viewPos;

      float dist = max(0.35, -viewPos.z);
      float pulse = 1.0 + a_state.z * 0.22 * sin(u_time * 3.8 + a_seed * 12.0);
      gl_PointSize = clamp((a_state.x * pulse * u_pointScale) / dist, 1.8, 44.0);

      v_color = a_color;
      v_alpha = a_state.y;
      v_glow = a_state.z;
    }
  `;

  const POINT_FS = `
    precision highp float;
    varying vec3 v_color;
    varying float v_alpha;
    varying float v_glow;

    void main() {
      if (v_alpha <= 0.008) discard;
      vec2 uv = gl_PointCoord * 2.0 - 1.0;
      float r2 = dot(uv, uv);
      if (r2 > 1.0) discard;

      float core = exp(-r2 * (14.0 - v_glow * 5.0));
      float mid  = exp(-r2 * 4.6);
      float halo = exp(-r2 * 1.8) * (0.28 + v_glow * 0.45);

      vec3 col = v_color * (mid * 0.95 + halo) + vec3(1.0, 0.97, 0.90) * core * (0.55 + v_glow * 0.45);
      float a = clamp((core * 0.9 + mid * 0.65 + halo * 0.5) * v_alpha, 0.0, 1.0);
      gl_FragColor = vec4(col, a);
    }
  `;

  const LINE_VS = `
    precision highp float;
    attribute vec3 a_pos;
    attribute float a_t;
    attribute vec4 a_col;

    uniform mat4 u_mvp;
    varying float v_t;
    varying vec4 v_col;

    void main() {
      gl_Position = u_mvp * vec4(a_pos, 1.0);
      v_t = a_t;
      v_col = a_col;
    }
  `;

  const LINE_FS = `
    precision highp float;
    uniform float u_time;
    uniform float u_flowSpeed;
    varying float v_t;
    varying vec4 v_col;

    void main() {
      float wave = 0.55 + 0.45 * sin((v_t * 14.0) - u_time * u_flowSpeed);
      float edgeFade = smoothstep(0.0, 0.08, v_t) * smoothstep(1.0, 0.92, v_t);
      float a = v_col.a * (0.35 + 0.65 * wave) * (0.4 + 0.6 * edgeFade);
      gl_FragColor = vec4(v_col.rgb * (0.85 + 0.4 * wave), a);
    }
  `;

  function compileShader(gl, type, src) {
    const s = gl.createShader(type);
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) {
      console.warn("Rag3D shader error:", gl.getShaderInfoLog(s));
      gl.deleteShader(s);
      return null;
    }
    return s;
  }

  function createProgram(gl, vsSrc, fsSrc) {
    const vs = compileShader(gl, gl.VERTEX_SHADER, vsSrc);
    const fs = compileShader(gl, gl.FRAGMENT_SHADER, fsSrc);
    if (!vs || !fs) return null;
    const p = gl.createProgram();
    gl.attachShader(p, vs);
    gl.attachShader(p, fs);
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) {
      console.warn("Rag3D link error:", gl.getProgramInfoLog(p));
      gl.deleteProgram(p);
      return null;
    }
    return p;
  }

  // -------------------- Main 3D Galaxy Controller --------------------
  class Rag3DGalaxy {
    constructor(containerEl, opts) {
      this.container = containerEl;
      this.opts = opts || {};
      this.onSelectChunk = this.opts.onSelectChunk || function () {};
      this.onHoverChunk = this.opts.onHoverChunk || function () {};

      this.data = null;
      this.N = 0;
      this.mode = "galaxy";
      this.prevMode = "galaxy";
      this.morphT = 1.0;
      this.morphStartMs = 0;
      this.morphDurationMs = 880;

      // Decoded Float32 coordinate arrays
      this.coords = { galaxy: null, semantic: null, sphere: null };
      this.curPos = null; // interpolated CPU positions for picking & beams
      this.colors = null;
      this.states = null;
      this.seeds = null;
      this.typeIdx = null;
      this.typeByKey = {};

      // Interaction & visualization state
      this.filterTypes = new Set(); // empty = all 14 sources
      this.searchHits = [];         // [{chunk_id, rrf_score, title, doc_type, doc_type_label, pos, ...}]
      this.searchHitMap = new Map();
      this.queryPos = null;         // {galaxy, semantic, sphere}
      this.queryText = "";
      this.selectedId = -1;
      this.selectedNeighbors = [];  // [{chunk_id, cosine_sim, title, color, doc_type_label, pos}]
      this.hoveredId = -1;
      this.showLabels = true;
      this.autoRotate = true;

      // Camera orbit state + inertial velocities + smooth Fly-To
      this.cam = {
        yaw: 0.58,
        pitch: 0.28,
        dist: 2.38,
        tx: 0, ty: 0, tz: 0,
        vyaw: 0, vpitch: 0, vdist: 0,
      };
      this.flyTo = null; // {startMs, durMs, from, to}

      // Pointer state
      this.drag = { active: false, button: 0, sx: 0, sy: 0, lx: 0, ly: 0, moved: false };
      this.mouse = { x: -999, y: -999, inside: false };

      // Matrices & viewport
      this.width = 800;
      this.height = 520;
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);
      this.viewMat = new Float32Array(16);
      this.projMat = new Float32Array(16);
      this.mvpMat = new Float32Array(16);

      // WebGL objects
      this.gl = null;
      this.useWebGL = false;
      this.pointProg = null;
      this.lineProg = null;
      this.bufs = {};
      this.lineData = { queryVerts: 0, nbrVerts: 0, gridVerts: 0 };
      this.rafId = 0;
      this.startTime = performance.now();
      this.lastFrameMs = this.startTime;
      this.destroyed = false;

      this._initDOM();
      this._initGL();
      this._bindEvents();
      this._resize();
      this._loop(performance.now());
    }

    _initDOM() {
      this.container.style.position = "relative";
      this.container.style.overflow = "hidden";
      this.container.innerHTML = "";

      this.glCanvas = document.createElement("canvas");
      this.glCanvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
      this.hudCanvas = document.createElement("canvas");
      this.hudCanvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;pointer-events:none;";

      this.container.appendChild(this.glCanvas);
      this.container.appendChild(this.hudCanvas);
      this.hud = this.hudCanvas.getContext("2d");
    }

    _initGL() {
      const gl = this.glCanvas.getContext("webgl", {
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
        preserveDrawingBuffer: false,
      }) || this.glCanvas.getContext("experimental-webgl");

      if (!gl) {
        this.useWebGL = false;
        this.ctx2d = this.glCanvas.getContext("2d");
        return;
      }

      const pointProg = createProgram(gl, POINT_VS, POINT_FS);
      const lineProg = createProgram(gl, LINE_VS, LINE_FS);
      if (!pointProg || !lineProg) {
        this.useWebGL = false;
        this.ctx2d = this.glCanvas.getContext("2d");
        return;
      }

      this.gl = gl;
      this.useWebGL = true;
      this.pointProg = pointProg;
      this.lineProg = lineProg;

      this.pLoc = {
        a_posA: gl.getAttribLocation(pointProg, "a_posA"),
        a_posB: gl.getAttribLocation(pointProg, "a_posB"),
        a_color: gl.getAttribLocation(pointProg, "a_color"),
        a_state: gl.getAttribLocation(pointProg, "a_state"),
        a_seed: gl.getAttribLocation(pointProg, "a_seed"),
        u_view: gl.getUniformLocation(pointProg, "u_view"),
        u_proj: gl.getUniformLocation(pointProg, "u_proj"),
        u_morph: gl.getUniformLocation(pointProg, "u_morph"),
        u_time: gl.getUniformLocation(pointProg, "u_time"),
        u_pointScale: gl.getUniformLocation(pointProg, "u_pointScale"),
      };
      this.lLoc = {
        a_pos: gl.getAttribLocation(lineProg, "a_pos"),
        a_t: gl.getAttribLocation(lineProg, "a_t"),
        a_col: gl.getAttribLocation(lineProg, "a_col"),
        u_mvp: gl.getUniformLocation(lineProg, "u_mvp"),
        u_time: gl.getUniformLocation(lineProg, "u_time"),
        u_flowSpeed: gl.getUniformLocation(lineProg, "u_flowSpeed"),
      };

      this.bufs = {
        posA: gl.createBuffer(),
        posB: gl.createBuffer(),
        color: gl.createBuffer(),
        state: gl.createBuffer(),
        seed: gl.createBuffer(),
        gridPos: gl.createBuffer(),
        gridT: gl.createBuffer(),
        gridCol: gl.createBuffer(),
        beamPos: gl.createBuffer(),
        beamT: gl.createBuffer(),
        beamCol: gl.createBuffer(),
      };
      this._buildOrbitalGrid();
    }

    _buildOrbitalGrid() {
      if (!this.useWebGL) return;
      const gl = this.gl;
      const pos = [];
      const ts = [];
      const cols = [];
      const pushRing = (radius, axis, segs, rgba) => {
        for (let i = 0; i < segs; i++) {
          const a0 = (i / segs) * Math.PI * 2;
          const a1 = ((i + 1) / segs) * Math.PI * 2;
          const p0 = axis === "y" ? [Math.cos(a0) * radius, 0, Math.sin(a0) * radius]
            : axis === "x" ? [0, Math.cos(a0) * radius, Math.sin(a0) * radius]
            : [Math.cos(a0) * radius, Math.sin(a0) * radius, 0];
          const p1 = axis === "y" ? [Math.cos(a1) * radius, 0, Math.sin(a1) * radius]
            : axis === "x" ? [0, Math.cos(a1) * radius, Math.sin(a1) * radius]
            : [Math.cos(a1) * radius, Math.sin(a1) * radius, 0];
          pos.push(p0[0], p0[1], p0[2], p1[0], p1[1], p1[2]);
          ts.push(i / segs, (i + 1) / segs);
          cols.push(rgba[0], rgba[1], rgba[2], rgba[3], rgba[0], rgba[1], rgba[2], rgba[3]);
        }
      };
      // 3 条优雅的赤道与经纬轨道光环
      pushRing(1.04, "y", 96, [0.85, 0.64, 0.36, 0.22]);
      pushRing(0.68, "y", 72, [0.38, 0.65, 0.98, 0.14]);
      pushRing(1.04, "x", 96, [0.38, 0.65, 0.98, 0.11]);
      pushRing(1.04, "z", 96, [0.65, 0.55, 0.98, 0.09]);
      // 3 条微弱主轴线
      const axLen = 1.12;
      const axes = [
        [[-axLen, 0, 0], [axLen, 0, 0], [0.85, 0.64, 0.36, 0.18]],
        [[0, -axLen, 0], [0, axLen, 0], [0.38, 0.65, 0.98, 0.16]],
        [[0, 0, -axLen], [0, 0, axLen], [0.22, 0.85, 0.72, 0.16]],
      ];
      axes.forEach(([p0, p1, c]) => {
        pos.push(p0[0], p0[1], p0[2], p1[0], p1[1], p1[2]);
        ts.push(0.2, 0.8);
        cols.push(c[0], c[1], c[2], c[3], c[0], c[1], c[2], c[3]);
      });

      this.lineData.gridVerts = pos.length / 3;
      gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.gridPos);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pos), gl.STATIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.gridT);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(ts), gl.STATIC_DRAW);
      gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.gridCol);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(cols), gl.STATIC_DRAW);
    }

    _bindEvents() {
      const el = this.glCanvas;
      this._onPointerDown = (e) => {
        e.preventDefault();
        this.flyTo = null;
        this.autoRotate = false;
        this._syncAutoBtn();
        this.drag.active = true;
        this.drag.button = (e.button === 2 || e.shiftKey) ? 2 : 0;
        this.drag.sx = this.drag.lx = e.clientX;
        this.drag.sy = this.drag.ly = e.clientY;
        this.drag.moved = false;
        el.style.cursor = this.drag.button === 2 ? "move" : "grabbing";
      };
      this._onPointerMove = (e) => {
        const rect = el.getBoundingClientRect();
        this.mouse.x = e.clientX - rect.left;
        this.mouse.y = e.clientY - rect.top;
        this.mouse.inside = true;

        if (this.drag.active) {
          const dx = e.clientX - this.drag.lx;
          const dy = e.clientY - this.drag.ly;
          this.drag.lx = e.clientX;
          this.drag.ly = e.clientY;
          if (Math.hypot(e.clientX - this.drag.sx, e.clientY - this.drag.sy) > 4) {
            this.drag.moved = true;
          }
          if (this.drag.button === 2) {
            // 3D 平移（沿相机局部右/上轴）
            const panScale = this.cam.dist * 0.0014;
            const cy = Math.cos(this.cam.yaw), sy = Math.sin(this.cam.yaw);
            this.cam.tx -= dx * panScale * cy;
            this.cam.tz += dx * panScale * sy;
            this.cam.ty += dy * panScale;
          } else {
            this.cam.vyaw = -dx * 0.0055;
            this.cam.vpitch = dy * 0.0052;
            this.cam.yaw += this.cam.vyaw;
            this.cam.pitch = Math.max(-1.42, Math.min(1.42, this.cam.pitch + this.cam.vpitch));
          }
          return;
        }
        this._updateHover();
      };
      this._onPointerUp = (e) => {
        if (!this.drag.active) return;
        const wasMoved = this.drag.moved;
        this.drag.active = false;
        el.style.cursor = "grab";
        if (!wasMoved && e.button === 0) {
          const rect = el.getBoundingClientRect();
          this._handleClick(e.clientX - rect.left, e.clientY - rect.top);
        }
      };
      this._onWheel = (e) => {
        e.preventDefault();
        this.flyTo = null;
        const factor = Math.exp(e.deltaY * 0.0011);
        this.cam.dist = Math.max(0.32, Math.min(4.8, this.cam.dist * factor));
      };
      this._onDblClick = () => {
        this.resetCamera();
      };
      this._onContextMenu = (e) => e.preventDefault();
      this._onMouseLeave = () => {
        this.mouse.inside = false;
        if (this.hoveredId !== -1) {
          this.hoveredId = -1;
          this.onHoverChunk(null);
        }
      };

      el.style.cursor = "grab";
      el.addEventListener("mousedown", this._onPointerDown);
      window.addEventListener("mousemove", this._onPointerMove);
      window.addEventListener("mouseup", this._onPointerUp);
      el.addEventListener("wheel", this._onWheel, { passive: false });
      el.addEventListener("dblclick", this._onDblClick);
      el.addEventListener("contextmenu", this._onContextMenu);
      el.addEventListener("mouseleave", this._onMouseLeave);

      if (typeof ResizeObserver !== "undefined") {
        this._ro = new ResizeObserver(() => this._resize());
        this._ro.observe(this.container);
      }
      window.addEventListener("resize", () => this._resize());
    }

    _syncAutoBtn() {
      if (this.opts.onAutoRotateChange) this.opts.onAutoRotateChange(this.autoRotate);
    }

    _resize() {
      if (!this.container) return;
      const rect = this.container.getBoundingClientRect();
      this.width = Math.max(260, Math.round(rect.width || 800));
      this.height = Math.max(260, Math.round(rect.height || 520));
      this.dpr = Math.min(window.devicePixelRatio || 1, 2);

      this.glCanvas.width = Math.round(this.width * this.dpr);
      this.glCanvas.height = Math.round(this.height * this.dpr);
      this.hudCanvas.width = Math.round(this.width * this.dpr);
      this.hudCanvas.height = Math.round(this.height * this.dpr);
      if (this.useWebGL && this.gl) {
        this.gl.viewport(0, 0, this.glCanvas.width, this.glCanvas.height);
      }
    }

    setData(payload) {
      this.data = payload;
      this.N = payload.total || 0;
      const scale = payload.scale || 1000;
      const inv = 1.0 / scale;

      this.typeByKey = {};
      (payload.types || []).forEach(t => { this.typeByKey[t.key] = t; });

      this.typeIdx = new Uint8Array(payload.type_idx || []);
      for (const m of ["galaxy", "semantic", "sphere"]) {
        const src = payload.coords[m] || [];
        const arr = new Float32Array(this.N * 3);
        for (let i = 0; i < arr.length; i++) arr[i] = src[i] * inv;
        this.coords[m] = arr;
      }
      this.curPos = new Float32Array(this.coords[this.mode]);

      this.colors = new Float32Array(this.N * 3);
      this.states = new Float32Array(this.N * 3);
      this.seeds = new Float32Array(this.N);

      const typeRgb = (payload.types || []).map(t => hexToRgb01(t.color));
      for (let i = 0; i < this.N; i++) {
        const ti = this.typeIdx[i] || 0;
        const rgb = typeRgb[ti] || [0.6, 0.7, 0.85];
        this.colors[i * 3 + 0] = rgb[0];
        this.colors[i * 3 + 1] = rgb[1];
        this.colors[i * 3 + 2] = rgb[2];
        this.seeds[i] = ((i * 2654435761) >>> 0) / 4294967295;
      }

      this._rebuildStates();
      if (this.useWebGL) {
        const gl = this.gl;
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.posA);
        gl.bufferData(gl.ARRAY_BUFFER, this.coords[this.mode], gl.STATIC_DRAW);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.posB);
        gl.bufferData(gl.ARRAY_BUFFER, this.coords[this.mode], gl.STATIC_DRAW);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.color);
        gl.bufferData(gl.ARRAY_BUFFER, this.colors, gl.STATIC_DRAW);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.seed);
        gl.bufferData(gl.ARRAY_BUFFER, this.seeds, gl.STATIC_DRAW);
      }
      this._rebuildBeams();
    }

    setMode(newMode) {
      if (!this.data || !this.coords[newMode] || newMode === this.mode) return;
      // 从当前实时位置无缝形变到目标模式
      const snapshot = new Float32Array(this.curPos);
      this.prevMode = this.mode;
      this.mode = newMode;
      this.morphT = 0.0;
      this.morphStartMs = performance.now();

      if (this.useWebGL) {
        const gl = this.gl;
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.posA);
        gl.bufferData(gl.ARRAY_BUFFER, snapshot, gl.DYNAMIC_DRAW);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.posB);
        gl.bufferData(gl.ARRAY_BUFFER, this.coords[newMode], gl.STATIC_DRAW);
      }
      this._morphFromArr = snapshot;
      this._rebuildBeams();
    }

    setFilterTypes(typeKeysArray) {
      this.filterTypes = new Set(typeKeysArray || []);
      this._rebuildStates();
      if (this.filterTypes.size === 1 && this.data) {
        const k = Array.from(this.filterTypes)[0];
        this.focusCluster(k);
      }
    }

    setSearchResults(queryText, queryPos, hits) {
      this.queryText = queryText || "";
      this.queryPos = queryPos || null;
      this.searchHits = hits || [];
      this.searchHitMap = new Map();
      this.searchHits.forEach((h, idx) => {
        this.searchHitMap.set(h.chunk_id, { rank: idx + 1, hit: h });
      });
      this._rebuildStates();
      this._rebuildBeams();

      // 相机平滑飞向查询星体与 Top-K 命中中心
      if (this.queryPos && this.searchHits.length) {
        const qp = this.queryPos[this.mode] || this.queryPos.galaxy;
        if (qp) {
          this.flyCameraTo(qp[0], qp[1], qp[2], 1.55);
        }
      }
    }

    clearSearchHighlight() {
      this.queryText = "";
      this.queryPos = null;
      this.searchHits = [];
      this.searchHitMap.clear();
      this._rebuildStates();
      this._rebuildBeams();
    }

    setSelectedChunk(chunkId, neighbors) {
      this.selectedId = (typeof chunkId === "number" && chunkId >= 0) ? chunkId : -1;
      this.selectedNeighbors = neighbors || [];
      this._rebuildStates();
      this._rebuildBeams();
      if (this.selectedId >= 0 && this.curPos) {
        const i3 = this.selectedId * 3;
        this.flyCameraTo(this.curPos[i3], this.curPos[i3 + 1], this.curPos[i3 + 2], Math.min(this.cam.dist, 1.12));
      }
    }

    focusCluster(typeKey) {
      const tm = this.typeByKey[typeKey];
      if (!tm || !tm.centroids) return;
      const c = tm.centroids[this.mode] || tm.centroids.galaxy;
      if (c) this.flyCameraTo(c[0], c[1], c[2], 1.18);
    }

    resetCamera() {
      this.flyTo = {
        startMs: performance.now(),
        durMs: 850,
        from: { ...this.cam },
        to: { yaw: 0.58, pitch: 0.28, dist: 2.38, tx: 0, ty: 0, tz: 0 },
      };
    }

    flyCameraTo(x, y, z, dist) {
      const targetYaw = Math.atan2(x, z) + 0.35;
      const targetPitch = Math.max(-0.85, Math.min(0.85, Math.asin(Math.max(-0.9, Math.min(0.9, y / (Math.hypot(x, y, z) || 1)))) * 0.55 + 0.18));
      this.flyTo = {
        startMs: performance.now(),
        durMs: 820,
        from: { ...this.cam },
        to: { yaw: targetYaw, pitch: targetPitch, dist: dist || 1.35, tx: x, ty: y, tz: z },
      };
    }

    setAutoRotate(flag) {
      this.autoRotate = !!flag;
      this._syncAutoBtn();
    }

    setShowLabels(flag) {
      this.showLabels = !!flag;
    }

    _rebuildStates() {
      if (!this.data || !this.states) return;
      const hasFilter = this.filterTypes.size > 0;
      const hasSearch = this.searchHitMap.size > 0;
      const hasSel = this.selectedId >= 0;
      const nbrSet = new Set(this.selectedNeighbors.map(n => n.chunk_id));
      const types = this.data.types || [];

      for (let i = 0; i < this.N; i++) {
        const ti = this.typeIdx[i] || 0;
        const tMeta = types[ti];
        const tKey = tMeta ? tMeta.key : "";
        const inFilter = !hasFilter || this.filterTypes.has(tKey);

        // 大集群粒子小而精致，核心高权威小集群（wiki / meta_build / ascendancy）颗粒更饱满
        const cnt = tMeta ? tMeta.count : 500;
        let size = cnt > 4000 ? 4.4 : (cnt > 800 ? 5.6 : (cnt > 120 ? 7.2 : 9.4));
        let alpha = cnt > 4000 ? 0.42 : (cnt > 800 ? 0.58 : 0.82);
        let glow = cnt < 150 ? 0.25 : 0.0;

        if (!inFilter) {
          size *= 0.6;
          alpha = 0.045;
          glow = 0.0;
        } else if (hasSearch || hasSel) {
          alpha *= 0.26;
          size *= 0.82;
          glow = 0.0;
        }

        const hitInfo = this.searchHitMap.get(i);
        if (hitInfo) {
          size = hitInfo.rank <= 3 ? 21.0 : 16.0;
          alpha = 1.0;
          glow = 1.0;
        }
        if (nbrSet.has(i)) {
          size = Math.max(size, 15.5);
          alpha = 1.0;
          glow = 0.85;
        }
        if (i === this.selectedId) {
          size = 24.0;
          alpha = 1.0;
          glow = 1.0;
        }

        this.states[i * 3 + 0] = size;
        this.states[i * 3 + 1] = alpha;
        this.states[i * 3 + 2] = glow;
      }

      if (this.useWebGL) {
        const gl = this.gl;
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.state);
        gl.bufferData(gl.ARRAY_BUFFER, this.states, gl.DYNAMIC_DRAW);
      }
    }

    _rebuildBeams() {
      this._beams2d = [];
      if (!this.data || !this.curPos) return;
      const pos = [];
      const ts = [];
      const cols = [];
      const SEGS = 24;

      const addArc = (p0, p1, rgba, liftScale) => {
        const mx = (p0[0] + p1[0]) * 0.5;
        const my = (p0[1] + p1[1]) * 0.5;
        const mz = (p0[2] + p1[2]) * 0.5;
        const d = Math.hypot(p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]);
        // 弧线向外微微拱起，形成星际航线/检索光束感
        const nLen = Math.hypot(mx, my, mz) || 1;
        const lift = Math.min(0.45, d * (liftScale || 0.26));
        const cx = mx + (mx / nLen) * lift;
        const cy = my + (my / nLen) * lift + lift * 0.32;
        const cz = mz + (mz / nLen) * lift;

        const pts2d = [];
        let prev = null;
        for (let s = 0; s <= SEGS; s++) {
          const t = s / SEGS;
          const it = 1 - t;
          const bx = it * it * p0[0] + 2 * it * t * cx + t * t * p1[0];
          const by = it * it * p0[1] + 2 * it * t * cy + t * t * p1[1];
          const bz = it * it * p0[2] + 2 * it * t * cz + t * t * p1[2];
          pts2d.push([bx, by, bz]);
          if (prev) {
            pos.push(prev[0], prev[1], prev[2], bx, by, bz);
            ts.push((s - 1) / SEGS, t);
            cols.push(rgba[0], rgba[1], rgba[2], rgba[3], rgba[0], rgba[1], rgba[2], rgba[3]);
          }
          prev = [bx, by, bz];
        }
        this._beams2d.push({ pts: pts2d, rgba });
      };

      // 1) 金色检索光束：查询向量 -> Top-K 命中节点
      if (this.queryPos && this.searchHits.length) {
        const qp = this.queryPos[this.mode] || this.queryPos.galaxy;
        if (qp) {
          this.searchHits.forEach((h, idx) => {
            const cid = h.chunk_id;
            if (cid < 0 || cid >= this.N) return;
            const i3 = cid * 3;
            const p1 = [this.curPos[i3], this.curPos[i3 + 1], this.curPos[i3 + 2]];
            const a = idx < 3 ? 0.92 : Math.max(0.35, 0.72 - idx * 0.04);
            addArc(qp, p1, [0.98, 0.78, 0.36, a], 0.24);
          });
        }
      }

      // 2) 青色 256 维语义近邻光丝：选中节点 -> Top-N 最近邻
      if (this.selectedId >= 0 && this.selectedNeighbors.length) {
        const s3 = this.selectedId * 3;
        const p0 = [this.curPos[s3], this.curPos[s3 + 1], this.curPos[s3 + 2]];
        this.selectedNeighbors.forEach((nb, idx) => {
          const cid = nb.chunk_id;
          if (cid < 0 || cid >= this.N) return;
          const i3 = cid * 3;
          const p1 = [this.curPos[i3], this.curPos[i3 + 1], this.curPos[i3 + 2]];
          const a = Math.max(0.38, 0.90 - idx * 0.06);
          addArc(p0, p1, [0.28, 0.85, 0.95, a], 0.22);
        });
      }

      this.lineData.beamVerts = pos.length / 3;
      if (this.useWebGL && this.lineData.beamVerts > 0) {
        const gl = this.gl;
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.beamPos);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pos), gl.DYNAMIC_DRAW);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.beamT);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(ts), gl.DYNAMIC_DRAW);
        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.beamCol);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(cols), gl.DYNAMIC_DRAW);
      }
    }

    _projectPoint(x, y, z) {
      const m = this.mvpMat;
      const cx = m[0] * x + m[4] * y + m[8] * z + m[12];
      const cy = m[1] * x + m[5] * y + m[9] * z + m[13];
      const cz = m[2] * x + m[6] * y + m[10] * z + m[14];
      const cw = m[3] * x + m[7] * y + m[11] * z + m[15];
      if (cw <= 0.05) return null;
      const ndcX = cx / cw;
      const ndcY = cy / cw;
      const ndcZ = cz / cw;
      if (ndcZ < -1 || ndcZ > 1) return null;
      return {
        sx: (ndcX * 0.5 + 0.5) * this.width,
        sy: (-ndcY * 0.5 + 0.5) * this.height,
        depth: cw,
        ndcZ,
      };
    }

    _pickAt(mx, my) {
      if (!this.data || !this.curPos) return -1;
      const m = this.mvpMat;
      const m0 = m[0], m1 = m[1], m3 = m[3];
      const m4 = m[4], m5 = m[5], m7 = m[7];
      const m8 = m[8], m9 = m[9], m11 = m[11];
      const m12 = m[12], m13 = m[13], m15 = m[15];
      const hw = this.width * 0.5;
      const hh = this.height * 0.5;

      let bestId = -1;
      let bestScore = 1e9;
      const hasFilter = this.filterTypes.size > 0;
      const types = this.data.types || [];
      const radiusPx = 11.5;
      const r2Max = radiusPx * radiusPx;

      for (let i = 0; i < this.N; i++) {
        if (hasFilter) {
          const tKey = types[this.typeIdx[i]]?.key;
          if (!this.filterTypes.has(tKey) && !this.searchHitMap.has(i) && i !== this.selectedId) continue;
        }
        const i3 = i * 3;
        const x = this.curPos[i3], y = this.curPos[i3 + 1], z = this.curPos[i3 + 2];
        const cw = m3 * x + m7 * y + m11 * z + m15;
        if (cw <= 0.1) continue;
        const invW = 1.0 / cw;
        const sx = ((m0 * x + m4 * y + m8 * z + m12) * invW + 1.0) * hw;
        const dx = sx - mx;
        if (dx > radiusPx || dx < -radiusPx) continue;
        const sy = (1.0 - (m1 * x + m5 * y + m9 * z + m13) * invW) * hh;
        const dy = sy - my;
        const d2 = dx * dx + dy * dy;
        if (d2 > r2Max) continue;

        // 优先选中高亮命中节点与距相机更近的星点
        const hitBonus = (this.searchHitMap.has(i) || i === this.selectedId) ? -45 : 0;
        const sc = d2 + cw * 3.5 + hitBonus;
        if (sc < bestScore) {
          bestScore = sc;
          bestId = i;
        }
      }
      return bestId;
    }

    _updateHover() {
      if (!this.mouse.inside || this.drag.active) return;
      const id = this._pickAt(this.mouse.x, this.mouse.y);
      if (id !== this.hoveredId) {
        this.hoveredId = id;
        this.glCanvas.style.cursor = id >= 0 ? "pointer" : "grab";
        if (id >= 0 && this.data) {
          const tm = this.data.types[this.typeIdx[id]] || {};
          this.onHoverChunk({
            chunk_id: id,
            title: this.data.titles[id] || `#${id}`,
            doc_type: tm.key,
            doc_type_label: tm.label,
            color: tm.color,
          });
        } else {
          this.onHoverChunk(null);
        }
      }
    }

    _handleClick(mx, my) {
      // 1) 先检查是否点中 14 源星云标签（方便一键飞入星云）
      if (this._labelHitBoxes && this._labelHitBoxes.length) {
        for (const box of this._labelHitBoxes) {
          if (mx >= box.x && mx <= box.x + box.w && my >= box.y && my <= box.y + box.h) {
            this.focusCluster(box.key);
            return;
          }
        }
      }
      // 2) 再拾取星点
      const id = this._pickAt(mx, my);
      if (id >= 0) {
        this.selectedId = id;
        this._rebuildStates();
        this.onSelectChunk(id);
      }
    }

    _updateCamera(nowMs, dtSec) {
      if (this.flyTo) {
        const t = Math.min(1.0, (nowMs - this.flyTo.startMs) / this.flyTo.durMs);
        const e = easeInOutCubic(t);
        const f = this.flyTo.from, to = this.flyTo.to;
        // 最短角度差插值
        let dYaw = ((to.yaw - f.yaw + Math.PI * 3) % (Math.PI * 2)) - Math.PI;
        this.cam.yaw = f.yaw + dYaw * e;
        this.cam.pitch = f.pitch + (to.pitch - f.pitch) * e;
        this.cam.dist = f.dist + (to.dist - f.dist) * e;
        this.cam.tx = f.tx + (to.tx - f.tx) * e;
        this.cam.ty = f.ty + (to.ty - f.ty) * e;
        this.cam.tz = f.tz + (to.tz - f.tz) * e;
        if (t >= 1.0) this.flyTo = null;
      } else if (!this.drag.active) {
        if (this.autoRotate) {
          this.cam.yaw += dtSec * 0.11;
        } else {
          this.cam.yaw += this.cam.vyaw;
          this.cam.pitch = Math.max(-1.42, Math.min(1.42, this.cam.pitch + this.cam.vpitch));
          this.cam.vyaw *= 0.90;
          this.cam.vpitch *= 0.90;
        }
      }

      const cp = Math.cos(this.cam.pitch), sp = Math.sin(this.cam.pitch);
      const cy = Math.cos(this.cam.yaw), sy = Math.sin(this.cam.yaw);
      const eye = [
        this.cam.tx + this.cam.dist * cp * sy,
        this.cam.ty + this.cam.dist * sp,
        this.cam.tz + this.cam.dist * cp * cy,
      ];
      this.viewMat = mat4LookAt(eye, [this.cam.tx, this.cam.ty, this.cam.tz], [0, 1, 0]);
      this.projMat = mat4Perspective(46 * Math.PI / 180, this.width / Math.max(1, this.height), 0.05, 30.0);
      this.mvpMat = mat4Multiply(this.projMat, this.viewMat);
    }

    _updateMorph(nowMs) {
      if (this.morphT >= 1.0 || !this.data) return;
      const rawT = Math.min(1.0, (nowMs - this.morphStartMs) / this.morphDurationMs);
      this.morphT = easeInOutCubic(rawT);
      const from = this._morphFromArr;
      const to = this.coords[this.mode];
      if (from && to && this.curPos) {
        const a = 1.0 - this.morphT;
        const b = this.morphT;
        for (let i = 0; i < this.curPos.length; i++) {
          this.curPos[i] = from[i] * a + to[i] * b;
        }
        this._rebuildBeams();
      }
    }

    _drawWebGL(timeSec) {
      const gl = this.gl;
      gl.clearColor(0.0, 0.0, 0.0, 0.0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      gl.disable(gl.DEPTH_TEST);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.SRC_ALPHA, gl.ONE);

      // 1) 轨道参考环与主轴线
      if (this.lineData.gridVerts > 0) {
        gl.useProgram(this.lineProg);
        gl.uniformMatrix4fv(this.lLoc.u_mvp, false, this.mvpMat);
        gl.uniform1f(this.lLoc.u_time, timeSec);
        gl.uniform1f(this.lLoc.u_flowSpeed, 0.6);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.gridPos);
        gl.enableVertexAttribArray(this.lLoc.a_pos);
        gl.vertexAttribPointer(this.lLoc.a_pos, 3, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.gridT);
        gl.enableVertexAttribArray(this.lLoc.a_t);
        gl.vertexAttribPointer(this.lLoc.a_t, 1, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.gridCol);
        gl.enableVertexAttribArray(this.lLoc.a_col);
        gl.vertexAttribPointer(this.lLoc.a_col, 4, gl.FLOAT, false, 0, 0);

        gl.drawArrays(gl.LINES, 0, this.lineData.gridVerts);
      }

      // 2) 全量 15,782 星点云（1 次 Draw Call）
      if (this.N > 0) {
        gl.useProgram(this.pointProg);
        gl.uniformMatrix4fv(this.pLoc.u_view, false, this.viewMat);
        gl.uniformMatrix4fv(this.pLoc.u_proj, false, this.projMat);
        gl.uniform1f(this.pLoc.u_morph, this.morphT);
        gl.uniform1f(this.pLoc.u_time, timeSec);
        gl.uniform1f(this.pLoc.u_pointScale, this.dpr * (this.height / 540.0) * 1.65);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.posA);
        gl.enableVertexAttribArray(this.pLoc.a_posA);
        gl.vertexAttribPointer(this.pLoc.a_posA, 3, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.posB);
        gl.enableVertexAttribArray(this.pLoc.a_posB);
        gl.vertexAttribPointer(this.pLoc.a_posB, 3, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.color);
        gl.enableVertexAttribArray(this.pLoc.a_color);
        gl.vertexAttribPointer(this.pLoc.a_color, 3, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.state);
        gl.enableVertexAttribArray(this.pLoc.a_state);
        gl.vertexAttribPointer(this.pLoc.a_state, 3, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.seed);
        gl.enableVertexAttribArray(this.pLoc.a_seed);
        gl.vertexAttribPointer(this.pLoc.a_seed, 1, gl.FLOAT, false, 0, 0);

        gl.drawArrays(gl.POINTS, 0, this.N);
      }

      // 3) 3D 动态检索光束与 256 维语义近邻光丝
      if (this.lineData.beamVerts > 0) {
        gl.useProgram(this.lineProg);
        gl.uniformMatrix4fv(this.lLoc.u_mvp, false, this.mvpMat);
        gl.uniform1f(this.lLoc.u_time, timeSec);
        gl.uniform1f(this.lLoc.u_flowSpeed, 4.8);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.beamPos);
        gl.enableVertexAttribArray(this.lLoc.a_pos);
        gl.vertexAttribPointer(this.lLoc.a_pos, 3, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.beamT);
        gl.enableVertexAttribArray(this.lLoc.a_t);
        gl.vertexAttribPointer(this.lLoc.a_t, 1, gl.FLOAT, false, 0, 0);

        gl.bindBuffer(gl.ARRAY_BUFFER, this.bufs.beamCol);
        gl.enableVertexAttribArray(this.lLoc.a_col);
        gl.vertexAttribPointer(this.lLoc.a_col, 4, gl.FLOAT, false, 0, 0);

        gl.drawArrays(gl.LINES, 0, this.lineData.beamVerts);
      }
    }

    _drawCanvas2DFallback() {
      const ctx = this.ctx2d;
      if (!ctx || !this.data || !this.curPos) return;
      ctx.save();
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, this.width, this.height);
      ctx.globalCompositeOperation = "lighter";

      const types = this.data.types || [];
      for (let i = 0; i < this.N; i++) {
        const a = this.states[i * 3 + 1];
        if (a <= 0.02) continue;
        const i3 = i * 3;
        const p = this._projectPoint(this.curPos[i3], this.curPos[i3 + 1], this.curPos[i3 + 2]);
        if (!p || p.sx < -10 || p.sx > this.width + 10 || p.sy < -10 || p.sy > this.height + 10) continue;
        const r = Math.max(1.0, Math.min(9.0, (this.states[i * 3] * 0.55) / p.depth));
        ctx.fillStyle = (types[this.typeIdx[i]]?.color || "#60A5FA");
        ctx.globalAlpha = Math.min(1, a * 0.78);
        ctx.beginPath();
        ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
        ctx.fill();
      }
      // 2D 光束兜底
      for (const b of (this._beams2d || [])) {
        ctx.strokeStyle = `rgba(${Math.round(b.rgba[0] * 255)},${Math.round(b.rgba[1] * 255)},${Math.round(b.rgba[2] * 255)},${b.rgba[3]})`;
        ctx.lineWidth = 1.4;
        ctx.beginPath();
        let started = false;
        for (const pt of b.pts) {
          const p = this._projectPoint(pt[0], pt[1], pt[2]);
          if (!p) continue;
          if (!started) { ctx.moveTo(p.sx, p.sy); started = true; }
          else ctx.lineTo(p.sx, p.sy);
        }
        ctx.stroke();
      }
      ctx.restore();
    }

    _drawHUD(timeSec) {
      const ctx = this.hud;
      if (!ctx) return;
      ctx.save();
      ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      ctx.clearRect(0, 0, this.width, this.height);
      this._labelHitBoxes = [];

      if (!this.data) {
        ctx.restore();
        return;
      }

      // 2D 标签防重叠管理器：按优先级占位（查询星体 > Top-K 命中 > 近邻 > 星云标签），自动避让顶部工具栏与底部 HUD
      const occupied = [];
      const SAFE_TOP = 54;
      const SAFE_BOT = this.height - 46;
      const placeBox = (prefX, prefY, bw, bh, allowSkip) => {
        const bx = Math.min(this.width - bw - 10, Math.max(10, prefX));
        const baseY = Math.max(SAFE_TOP, Math.min(SAFE_BOT - bh, prefY));
        const offsets = [0, -(bh + 5), (bh + 5), -(bh + 5) * 2, (bh + 5) * 2, (bh + 5) * 3, -(bh + 5) * 3];
        for (const dy of offsets) {
          const by = Math.max(SAFE_TOP, Math.min(SAFE_BOT - bh, baseY + dy));
          let hit = false;
          for (const o of occupied) {
            if (bx < o.x + o.w + 4 && bx + bw + 4 > o.x && by < o.y + o.h + 3 && by + bh + 3 > o.y) {
              hit = true;
              break;
            }
          }
          if (!hit) {
            occupied.push({ x: bx, y: by, w: bw, h: bh });
            return { x: bx, y: by };
          }
        }
        if (allowSkip) return null;
        occupied.push({ x: bx, y: baseY, w: bw, h: bh });
        return { x: bx, y: baseY };
      };

      // 1) 查询向量星体（最高优先级：金色双环脉动菱形 + 查询标签）
      if (this.queryPos) {
        const qp = this.queryPos[this.mode] || this.queryPos.galaxy;
        const p = qp ? this._projectPoint(qp[0], qp[1], qp[2]) : null;
        if (p) {
          const pulse = 1.0 + 0.25 * Math.sin(timeSec * 4.2);
          const grad = ctx.createRadialGradient(p.sx, p.sy, 1, p.sx, p.sy, 26 * pulse);
          grad.addColorStop(0, "rgba(255, 246, 210, 0.95)");
          grad.addColorStop(0.35, "rgba(245, 196, 105, 0.55)");
          grad.addColorStop(1, "rgba(245, 196, 105, 0)");
          ctx.fillStyle = grad;
          ctx.beginPath();
          ctx.arc(p.sx, p.sy, 26 * pulse, 0, Math.PI * 2);
          ctx.fill();

          ctx.save();
          ctx.translate(p.sx, p.sy);
          ctx.rotate(timeSec * 0.9);
          ctx.strokeStyle = "#F5C469";
          ctx.lineWidth = 1.6;
          ctx.strokeRect(-7, -7, 14, 14);
          ctx.restore();

          const qLabel = `★ 查询向量：${(this.queryText || "").slice(0, 18)}${(this.queryText || "").length > 18 ? "…" : ""}`;
          ctx.font = "700 11.5px 'IBM Plex Sans', system-ui, sans-serif";
          const tw = ctx.measureText(qLabel).width + 16;
          const pos = placeBox(p.sx - tw * 0.5, p.sy - 34, tw, 22, false);
          ctx.fillStyle = "rgba(26, 20, 10, 0.92)";
          ctx.strokeStyle = "#F5C469";
          ctx.lineWidth = 1.2;
          this._roundRect(ctx, pos.x, pos.y, tw, 22, 6);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = "#FDE68A";
          ctx.fillText(qLabel, pos.x + 8, pos.y + 15);
        }
      }

      // 2) Top-K 检索命中节点的金色准星与防重叠排名徽标（偏移时画微细金色引导线）
      if (this.searchHits.length && this.curPos) {
        ctx.font = "700 10.5px 'JetBrains Mono', monospace";
        this.searchHits.forEach((h, idx) => {
          const cid = h.chunk_id;
          if (cid < 0 || cid >= this.N) return;
          const i3 = cid * 3;
          const p = this._projectPoint(this.curPos[i3], this.curPos[i3 + 1], this.curPos[i3 + 2]);
          if (!p) return;

          const r = idx < 3 ? 11 + 2.5 * Math.sin(timeSec * 4.5 + idx) : 7.5;
          ctx.strokeStyle = idx < 3 ? "#F5C469" : "rgba(245, 196, 105, 0.72)";
          ctx.lineWidth = idx < 3 ? 1.6 : 1.1;
          ctx.beginPath();
          ctx.arc(p.sx, p.sy, r, 0, Math.PI * 2);
          ctx.stroke();

          if (idx < 5) {
            const shortT = (h.title || "").slice(0, 16) + ((h.title || "").length > 16 ? "…" : "");
            const badge = `#${idx + 1} ${shortT}`;
            const bw = ctx.measureText(badge).width + 12;
            const pos = placeBox(p.sx + r + 8, p.sy - 10, bw, 19, false);
            // 若因防重叠产生位移，绘一条纤细引导线连回真实星点
            if (Math.abs((pos.y + 9.5) - p.sy) > 8) {
              ctx.strokeStyle = "rgba(245, 196, 105, 0.45)";
              ctx.lineWidth = 0.9;
              ctx.beginPath();
              ctx.moveTo(p.sx + r, p.sy);
              ctx.lineTo(pos.x, pos.y + 9.5);
              ctx.stroke();
            }
            ctx.fillStyle = "rgba(12, 15, 22, 0.88)";
            ctx.strokeStyle = idx === 0 ? "#F5C469" : "rgba(245, 196, 105, 0.48)";
            ctx.lineWidth = 1;
            this._roundRect(ctx, pos.x, pos.y, bw, 19, 5);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = idx === 0 ? "#FDE68A" : "#E5E7EB";
            ctx.fillText(badge, pos.x + 6, pos.y + 13);
          }
        });
      }

      // 3) 选中节点准星 + 256 维近邻相似度徽章（带防重叠）
      if (this.selectedId >= 0 && this.curPos) {
        const s3 = this.selectedId * 3;
        const sp = this._projectPoint(this.curPos[s3], this.curPos[s3 + 1], this.curPos[s3 + 2]);
        if (sp) {
          ctx.save();
          ctx.translate(sp.sx, sp.sy);
          ctx.rotate(-timeSec * 1.1);
          ctx.strokeStyle = "#38BDF8";
          ctx.lineWidth = 1.8;
          ctx.beginPath();
          ctx.arc(0, 0, 14, 0, Math.PI * 1.5);
          ctx.stroke();
          ctx.restore();
        }
        ctx.font = "600 10px 'JetBrains Mono', monospace";
        this.selectedNeighbors.forEach((nb, idx) => {
          const cid = nb.chunk_id;
          if (cid < 0 || cid >= this.N) return;
          const i3 = cid * 3;
          const np = this._projectPoint(this.curPos[i3], this.curPos[i3 + 1], this.curPos[i3 + 2]);
          if (!np) return;
          ctx.strokeStyle = "#38BDF8";
          ctx.lineWidth = 1.2;
          ctx.beginPath();
          ctx.arc(np.sx, np.sy, 7.5, 0, Math.PI * 2);
          ctx.stroke();
          if (idx < 4) {
            const lbl = `${Number(nb.cosine_sim || 0).toFixed(3)} · ${(nb.title || "").slice(0, 13)}`;
            const bw = ctx.measureText(lbl).width + 10;
            const pos = placeBox(np.sx + 10, np.sy - 9, bw, 18, true);
            if (!pos) return;
            ctx.fillStyle = "rgba(8, 22, 32, 0.88)";
            ctx.strokeStyle = "rgba(56, 189, 248, 0.55)";
            ctx.lineWidth = 0.9;
            this._roundRect(ctx, pos.x, pos.y, bw, 18, 4);
            ctx.fill();
            ctx.stroke();
            ctx.fillStyle = "#7DD3FC";
            ctx.fillText(lbl, pos.x + 5, pos.y + 12.5);
          }
        });
      }

      // 4) 14 源星云质心标签（自动避让高优先级命中徽章与顶部工具栏）
      if (this.showLabels) {
        const types = this.data.types || [];
        const hasFilter = this.filterTypes.size > 0;
        ctx.font = "600 11px 'IBM Plex Sans', system-ui, sans-serif";
        for (const tm of types) {
          if (hasFilter && !this.filterTypes.has(tm.key)) continue;
          const c = tm.centroids && (tm.centroids[this.mode] || tm.centroids.galaxy);
          if (!c) continue;
          const p = this._projectPoint(c[0], c[1], c[2]);
          if (!p || p.sx < 24 || p.sx > this.width - 24 || p.sy < SAFE_TOP || p.sy > SAFE_BOT) continue;

          const txt = `${tm.label} · ${tm.count}`;
          const tw = ctx.measureText(txt).width;
          const pw = tw + 20;
          const ph = 20;
          const pos = placeBox(p.sx - pw * 0.5, p.sy - ph * 0.5, pw, ph, true);
          if (!pos) continue;

          const alpha = Math.max(0.26, Math.min(0.90, 2.2 / Math.max(1.0, p.depth))) * (this.searchHits.length ? 0.48 : 0.90);
          ctx.globalAlpha = alpha;
          ctx.fillStyle = "rgba(10, 14, 22, 0.72)";
          ctx.strokeStyle = tm.color;
          ctx.lineWidth = 0.85;
          this._roundRect(ctx, pos.x, pos.y, pw, ph, 10);
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = tm.color;
          ctx.beginPath();
          ctx.arc(pos.x + 9, pos.y + ph * 0.5, 3, 0, Math.PI * 2);
          ctx.fill();

          ctx.fillStyle = "#E7ECF3";
          ctx.fillText(txt, pos.x + 15, pos.y + 13.5);
          this._labelHitBoxes.push({ key: tm.key, x: pos.x, y: pos.y, w: pw, h: ph });
        }
        ctx.globalAlpha = 1.0;
      }

      // 5) 鼠标悬浮星点实时卡片
      if (this.hoveredId >= 0 && this.curPos && this.hoveredId !== this.selectedId) {
        const h3 = this.hoveredId * 3;
        const hp = this._projectPoint(this.curPos[h3], this.curPos[h3 + 1], this.curPos[h3 + 2]);
        if (hp) {
          const tm = this.data.types[this.typeIdx[this.hoveredId]] || {};
          ctx.strokeStyle = tm.color || "#FFFFFF";
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.arc(hp.sx, hp.sy, 9.5, 0, Math.PI * 2);
          ctx.stroke();

          const ttl = this.data.titles[this.hoveredId] || `#${this.hoveredId}`;
          const line1 = `[${tm.label || tm.key}] #${this.hoveredId}`;
          ctx.font = "600 11.5px 'IBM Plex Sans', system-ui, sans-serif";
          const w1 = ctx.measureText(line1).width;
          const w2 = ctx.measureText(ttl).width;
          const bw = Math.min(310, Math.max(w1, w2) + 20);
          const bh = 40;
          const bx = Math.min(this.width - bw - 10, Math.max(10, hp.sx + 14));
          const by = Math.max(10, Math.min(this.height - bh - 10, hp.sy - 20));
          ctx.fillStyle = "rgba(9, 12, 18, 0.94)";
          ctx.strokeStyle = tm.color || "#D9A45B";
          ctx.lineWidth = 1.1;
          this._roundRect(ctx, bx, by, bw, bh, 7);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = tm.color || "#D9A45B";
          ctx.font = "600 10.5px 'JetBrains Mono', monospace";
          ctx.fillText(line1, bx + 10, by + 15);
          ctx.fillStyle = "#F3F4F6";
          ctx.font = "600 11.5px 'IBM Plex Sans', system-ui, sans-serif";
          ctx.fillText(ttl.slice(0, 26), bx + 10, by + 32);
        }
      }

      ctx.restore();
    }

    _roundRect(ctx, x, y, w, h, r) {
      ctx.beginPath();
      ctx.moveTo(x + r, y);
      ctx.arcTo(x + w, y, x + w, y + h, r);
      ctx.arcTo(x + w, y + h, x, y + h, r);
      ctx.arcTo(x, y + h, x, y, r);
      ctx.arcTo(x, y, x + w, y, r);
      ctx.closePath();
    }

    _loop(nowMs) {
      if (this.destroyed) return;
      const dtSec = Math.min(0.05, Math.max(0.001, (nowMs - this.lastFrameMs) / 1000));
      this.lastFrameMs = nowMs;
      const timeSec = (nowMs - this.startTime) / 1000;

      // 不可见时省电休眠（使用 getClientRects 同时兼容正常布局与 position:fixed 全屏模式）
      if (this.container.getClientRects().length > 0) {
        this._updateMorph(nowMs);
        this._updateCamera(nowMs, dtSec);
        if (this.useWebGL) {
          this._drawWebGL(timeSec);
        } else {
          this._drawCanvas2DFallback();
        }
        this._drawHUD(timeSec);
      }
      this.rafId = requestAnimationFrame((t) => this._loop(t));
    }

    destroy() {
      this.destroyed = true;
      if (this.rafId) cancelAnimationFrame(this.rafId);
      if (this._ro) this._ro.disconnect();
    }
  }

  global.Rag3DGalaxy = Rag3DGalaxy;
})(window);
