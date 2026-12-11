/* Full-page 3D world behind the site (Three.js).
   Black space with white stars and a faint floor grid. Each project has its OWN world (no mixing):
     equity     → real candlestick chart panels (time runs left → right, open = previous close)
     statements → a city of stacked bar charts with numbers floating between them
     fpa        → complete Monte Carlo fan charts (history → today → coloured simulated futures)
     library    → floating formulas
   Panels stand all around the flight path (sides, above, far ahead) so the view is always full.
   Mouse: move = look around + change height; drag = swing the camera further; wheel (landing) = fly faster/slower.
   Page scroll = fly forward. Active project is read from <html data-project>; landing vs page from the hash. */
import * as THREE from "three";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";

function init() {
  const canvas = document.getElementById("world");
  if (!canvas) return;
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" }); }
  catch (e) { canvas.remove(); return; }
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.1;
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const BLACK = new THREE.Color(0x030304);
  const scene = new THREE.Scene();
  scene.background = BLACK;
  scene.fog = new THREE.FogExp2(0x030304, 0.0072);
  const camera = new THREE.PerspectiveCamera(58, 1, 0.1, 1200);
  camera.position.set(0, 4.5, 14); camera.rotation.order = "YXZ";

  const L = 300;                                        // length of the looping world along z
  const wrapZ = z => (((z % L) + L) % L) - (L - 60);    // → [-(L-60), 60): things exist behind the camera too
  const MOBILE = innerWidth < 760;
  // the flight path bends gently left/right (max ~12°). Objects are shifted sideways by bend(z); the camera looks along the path.
  const CURVE = p => 26 * Math.sin(p * 0.019 + 1.0) + 13 * Math.sin(p * 0.043 + 2.3) + 3.5 * Math.sin(p * 0.088 + 0.7);   // turns up to ~50°, typical 20°, new turn every ~70 units
  let curOff = 0, bendBase = 0;
  const bend = z => CURVE(curOff - z) - bendBase;
  const rng = (s => () => (s = (s * 16807) % 2147483647) / 2147483647)(91);
  const gauss = () => Math.sqrt(-2 * Math.log(rng() + 1e-9)) * Math.cos(6.2832 * rng());
  const dummy = new THREE.Object3D();

  // finance colours
  const UP = new THREE.Color(0x1f9d55), DN = new THREE.Color(0xc0392b);
  const FAN_COLS = [0x4f8fe8, 0xe0524a, 0xf2c94c, 0x9b6bd6, 0x3cc6d0, 0xf0883c, 0xe06fa8, 0x8fb8ff].map(h => new THREE.Color(h));
  const MONO = '"IBM Plex Mono", Consolas, monospace';

  // ------------------------------------------------------------ floor: faint neutral grid that scrolls with the world
  const floorMat = new THREE.ShaderMaterial({
    uniforms: { uZ: { value: 0 }, uRoad: { value: 0 }, uGrid: { value: 0.22 } },
    vertexShader: `varying vec3 vW; void main(){ vec4 w = modelMatrix*vec4(position,1.); vW = w.xyz; gl_Position = projectionMatrix*viewMatrix*w; }`,
    fragmentShader: `
      uniform float uZ; uniform float uRoad; uniform float uGrid; varying vec3 vW;
      float C(float p){ return 26.*sin(p*.019+1.) + 13.*sin(p*.043+2.3) + 3.5*sin(p*.088+.7); }
      float thin(float d, float w){ float a = fwidth(d) + 1e-4; return 1. - smoothstep(w, w + a * 1.5, abs(d)); }
      float gridLine(vec2 p, float s){ vec2 q = p / s; vec2 g = abs(fract(q - .5) - .5) / fwidth(q); return 1. - min(min(g.x, g.y), 1.); }
      void main(){
        float sh = C(uZ - vW.z) - C(uZ - 14.);
        float rx = vW.x - sh, rz = vW.z - uZ;
        vec2 p = vec2(rx, rz);
        float d = length(vW.xz - vec2(0., 14.));
        float l = gridLine(p, 4.) * .35 + gridLine(p, 20.) * .55;
        vec3 c = vec3(.012) + vec3(.55, .57, .62) * l * uGrid;
        // ground path: soft band, two edge lines, dashed centre line, and a line weaving back and forth
        float dash = step(.45, fract(rz / 5.));
        float weave = thin(rx - 3.2 * sin(rz * .11), .05);
        float road = exp(-rx * rx / 26.) * .10 + thin(abs(rx) - 4.6, .045) * .55 + thin(rx, .05) * dash * .55 + weave * .75;
        c += vec3(.45, .72, 1.) * road * uRoad;
        gl_FragColor = vec4(c * exp(-d * .011), 1.);
      }`,
  });
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(900, 900), floorMat);
  floor.rotation.x = -Math.PI / 2; floor.position.z = -300;
  scene.add(floor);

  // ------------------------------------------------------------ stars: drifting dust near the path + a fixed sky dome
  const DNs = 2600, dPos = new Float32Array(DNs * 3), dz0 = new Float32Array(DNs), dx0 = new Float32Array(DNs);
  for (let i = 0; i < DNs; i++) { dPos[i * 3] = dx0[i] = (rng() - 0.5) * 260; dPos[i * 3 + 1] = 0.3 + rng() * 60; dz0[i] = rng() * L; }
  const dGeo = new THREE.BufferGeometry(); dGeo.setAttribute("position", new THREE.BufferAttribute(dPos, 3));
  const dust = new THREE.Points(dGeo, new THREE.PointsMaterial({ color: 0xffffff, size: 0.075, transparent: true, opacity: 0.85, depthWrite: false }));
  dust.frustumCulled = false; scene.add(dust);
  const SN = 2400, sPos = new Float32Array(SN * 3);
  for (let i = 0; i < SN; i++) {
    const th = rng() * 6.2832, ph = Math.acos(1 - rng() * 1.05), r = 700;      // upper hemisphere + a bit below the horizon
    sPos[i * 3] = r * Math.sin(ph) * Math.cos(th); sPos[i * 3 + 1] = r * Math.cos(ph) - 20; sPos[i * 3 + 2] = r * Math.sin(ph) * Math.sin(th);
  }
  const sGeo = new THREE.BufferGeometry(); sGeo.setAttribute("position", new THREE.BufferAttribute(sPos, 3));
  const sky = new THREE.Points(sGeo, new THREE.PointsMaterial({ color: 0xffffff, size: 1.4, sizeAttenuation: false, transparent: true, opacity: 0.75, fog: false, depthWrite: false }));
  sky.frustumCulled = false; scene.add(sky);

  // ------------------------------------------------------------ helpers
  function label(parts, px = 44) {                       // parts: [[text, css colour], ...] → sprite material + aspect
    const c = document.createElement("canvas"), x = c.getContext("2d"), font = `600 ${px}px ${MONO}`;
    x.font = font; const w = Math.ceil(parts.reduce((s, [t]) => s + x.measureText(t).width, 0)) + 24;
    c.width = w; c.height = px + 22; x.font = font; x.textBaseline = "middle";
    let cx = 12; parts.forEach(([t, col]) => { x.fillStyle = col; x.fillText(t, cx, c.height / 2 + 2); cx += x.measureText(t).width; });
    const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
    return { mat: new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false, opacity: 0 }), aspect: w / c.height };
  }
  // a spot around the flight path: sides (both, near to far out) or overhead; never in the central corridor
  function tunnelSpot(i, n, baseW, ar, overP = 0.26) {
    const over = rng() < overP;
    const w = baseW * (0.8 + rng() * 0.6) * (over ? 1.25 : 1), h = w * ar;
    let x, y;
    if (over) { x = (rng() < 0.5 ? (rng() - 0.5) * 30 : (rng() - 0.5) * 140); y = 13 + h / 2 + rng() * 20; }
    else { const sg = i % 2 ? 1 : -1; x = sg * (5.5 + w / 2 + Math.pow(rng(), 1.25) * 100); y = h / 2 + 0.6 + Math.pow(rng(), 1.4) * 16; }
    return { x, y, w, h, z0: ((i + rng() * 0.9) / n) * L, rotY: over ? 0 : -Math.sign(x) * (0.18 + rng() * 0.2), ph: rng() * 6.28 };
  }

  const layers = {};                                     // key → { root, items, mats, update }
  const W = { eq: 0, st: 0, fp: 0, lib: 0 };
  const KEY = { equity: "eq", statements: "st", fpa: "fp", library: "lib" };

  // ------------------------------------------------------------ EQUITY: candlestick chart panels
  const TICKS = ["AAPL", "MSFT", "KO", "NVDA", "PEP", "JPM", "XOM", "AMZN", "META", "V", "WMT", "TSLA", "GOOGL", "JNJ", "MA", "COST", "BRK.B", "UNH", "HD", "ORCL"];
  const TFS = ["1D", "4H", "1W", "1H", "1D", "1D"];
  function buildEquity() {
    const root = new THREE.Group(); scene.add(root);
    const bodyMat = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0 });
    const backMat = new THREE.MeshBasicMaterial({ color: 0x0a0e15, transparent: true, opacity: 0, depthWrite: false });
    const lineMat = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0 });
    const box = new THREE.BoxGeometry(1, 1, 1);
    const items = [], mats = [];
    const N = MOBILE ? 70 : 150;
    for (let i = 0; i < N; i++) {
      const sp = tunnelSpot(i, N, 15, 0.52, 0.36), { w, h } = sp;
      // --- data: geometric random walk, open = previous close, trend regimes
      const n = 46 + (rng() * 34 | 0); let p = 40 + rng() * 300, mu = (rng() - 0.45) * 0.006; const sig = 0.01 + rng() * 0.018; const k = [];
      for (let j = 0; j < n; j++) {
        if (rng() < 0.07) mu = (rng() - 0.46) * 0.008;
        const o = p, c = o * Math.exp(mu + sig * gauss());
        const hi = Math.max(o, c) * (1 + Math.abs(gauss()) * sig * 0.5), lo = Math.min(o, c) * (1 - Math.abs(gauss()) * sig * 0.5);
        k.push({ o, c, hi, lo, v: (0.35 + rng()) * (1 + Math.abs(c / o - 1) * 40) }); p = c;
      }
      let mn = Infinity, mx = -Infinity, vmax = 0; k.forEach(q => { mn = Math.min(mn, q.lo); mx = Math.max(mx, q.hi); vmax = Math.max(vmax, q.v); });
      const top = h / 2 - h * 0.1, bot = -h / 2 + h * 0.24, Y = v => bot + (v - mn) / (mx - mn) * (top - bot);
      const cw = w / n, X = j => -w / 2 + (j + 0.5) * cw;
      // --- candles + wicks + volume: one instanced mesh per panel
      const im = new THREE.InstancedMesh(box, bodyMat, n * 3);
      k.forEach((q, j) => {
        const col = q.c >= q.o ? UP : DN, y1 = Y(Math.min(q.o, q.c)), y2 = Y(Math.max(q.o, q.c));
        dummy.position.set(X(j), (y1 + y2) / 2, 0); dummy.scale.set(cw * 0.66, Math.max(0.04, y2 - y1), 0.22); dummy.updateMatrix(); im.setMatrixAt(j * 3, dummy.matrix); im.setColorAt(j * 3, col);
        dummy.position.set(X(j), (Y(q.lo) + Y(q.hi)) / 2, 0); dummy.scale.set(Math.max(0.035, cw * 0.1), Y(q.hi) - Y(q.lo), 0.05); dummy.updateMatrix(); im.setMatrixAt(j * 3 + 1, dummy.matrix); im.setColorAt(j * 3 + 1, col);
        const vh = q.v / vmax * h * 0.16, vb = -h / 2 + h * 0.03;
        dummy.position.set(X(j), vb + vh / 2, -0.05); dummy.scale.set(cw * 0.66, vh, 0.08); dummy.updateMatrix(); im.setMatrixAt(j * 3 + 2, dummy.matrix);
        im.setColorAt(j * 3 + 2, col.clone().multiplyScalar(0.38));
      });
      // --- moving average (10) + frame + 3 grid lines + last-price line, one line object
      const pos = [], cols = [];
      const seg = (x1, y1, x2, y2, c, a) => { pos.push(x1, y1, 0.12, x2, y2, 0.12); for (let r = 0; r < 2; r++) cols.push(c.r * a, c.g * a, c.b * a); };
      const grey = new THREE.Color(0x8a909a), gold = new THREE.Color(0xd9a54a);
      let prev = null;
      k.forEach((q, j) => { const win = k.slice(Math.max(0, j - 9), j + 1); const m = win.reduce((s, z) => s + z.c, 0) / win.length; const pt = [X(j), Y(m)]; if (prev) seg(prev[0], prev[1], pt[0], pt[1], gold, 0.9); prev = pt; });
      const steel = new THREE.Color(0x8fa3c4), bright = new THREE.Color(0xe6eefc), cl = Math.min(w, h) * 0.08;
      seg(-w / 2, -h / 2, w / 2, -h / 2, steel, 0.55); seg(-w / 2, h / 2, w / 2, h / 2, steel, 0.55);
      seg(-w / 2, -h / 2, -w / 2, h / 2, steel, 0.55); seg(w / 2, -h / 2, w / 2, h / 2, steel, 0.55);
      [[-1, -1], [1, -1], [-1, 1], [1, 1]].forEach(([sx, sy]) => { const cx = sx * w / 2, cy = sy * h / 2; seg(cx, cy, cx - sx * cl, cy, bright, 1); seg(cx, cy, cx, cy - sy * cl, bright, 1); });
      for (let g = 1; g <= 3; g++) { const gy = bot + (top - bot) * g / 4; seg(-w / 2, gy, w / 2, gy, grey, 0.12); }
      const lastY = Y(k[n - 1].c); seg(-w / 2, lastY, w / 2, lastY, k[n - 1].c >= k[n - 1].o ? UP : DN, 0.45);
      const lg = new THREE.BufferGeometry(); lg.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3)); lg.setAttribute("color", new THREE.Float32BufferAttribute(cols, 3));
      const lines = new THREE.LineSegments(lg, lineMat);
      // --- ticker label: "KO · 1D   61.42  +1.3%"
      const chg = (k[n - 1].c / k[0].o - 1) * 100, tk = TICKS[i % TICKS.length];
      const lb = label([[tk + " · " + TFS[i % TFS.length] + "   ", "#d9d4cc"], [k[n - 1].c.toFixed(2) + "  ", "#f2efe9"], [(chg >= 0 ? "+" : "−") + Math.abs(chg).toFixed(1) + "%", chg >= 0 ? "#3fcf7f" : "#ef6a5a"]], 40);
      const spr = new THREE.Sprite(lb.mat); const lh = Math.max(0.55, h * 0.075); spr.scale.set(lh * lb.aspect, lh, 1);
      spr.position.set(-w / 2 + lh * lb.aspect / 2 + 0.2, h / 2 + lh * 0.75, 0.1); mats.push(lb.mat);
      const back = new THREE.Mesh(new THREE.PlaneGeometry(w + 0.5, h + lh * 2 + 0.5), backMat); back.position.set(0, lh * 0.7, -0.25);
      const g = new THREE.Group(); g.add(back, im, lines, spr); g.position.set(sp.x, sp.y, 0); g.rotation.y = sp.rotY;
      g.traverse(o => (o.frustumCulled = false)); root.add(g);
      items.push({ g, ...sp });
    }
    return { root, items, mats: [bodyMat, lineMat, ...mats], backMat, face: true };
  }

  // ------------------------------------------------------------ FP&A: 3D "serpent" forecast paths
  // Simulated futures as glowing 3D lines that snake through the whole space. Every ~110 units they meet in a knot
  // ("today") and fan out again in new directions, so the screen is always full; light pulses travel along them.
  const glowDot = (() => {
    const c = document.createElement("canvas"); c.width = c.height = 64; const x = c.getContext("2d");
    const g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, "rgba(255,255,255,1)"); g.addColorStop(0.25, "rgba(255,255,255,.65)"); g.addColorStop(1, "rgba(255,255,255,0)");
    x.fillStyle = g; x.fillRect(0, 0, 64, 64); const t = new THREE.CanvasTexture(c); return t;
  })();
  function buildFpa() {
    const root = new THREE.Group(); scene.add(root);
    const P = MOBILE ? 64 : 136, SEG = 130, Z0 = -(L - 60), Z1 = 60, DZ = (Z1 - Z0) / SEG, CYC = 110;
    const paths = [], BUND = [];
    for (let p = 0; p < P; p++) {
      const b = (p / 8) | 0;
      if (!BUND[b]) {                                   // a bundle = one forecast: shared lane + serpent rhythm
        let bx, by; do { bx = (rng() - 0.5) * 150; by = 1.5 + rng() * 28; } while (Math.abs(bx) < 7 && by < 13);
        BUND[b] = { bx, by, f1: 0.018 + rng() * 0.02, f2: 0.015 + rng() * 0.02, p1: rng() * 6.28, p2: rng() * 6.28, A: 3 + rng() * 4, shift: rng() * CYC };
      }
      paths.push({ B: BUND[b], a: rng() * 6.2832, r: 0.3 + rng() * 0.7, p3: rng() * 6.28,
        col: p % 8 === 0 ? new THREE.Color(0xf4f1ea) : FAN_COLS[p % FAN_COLS.length], med: p % 8 === 0 });
    }
    function at(pa, s, t, out) {                         // position of path pa at scrolled coordinate s
      const B = pa.B, sc = s + B.shift, cyc = Math.floor(sc / CYC), u = sc / CYC - cyc;
      const spread = Math.pow(Math.sin(Math.PI * u), 0.85) * (pa.med ? 0.1 : 1), a = pa.a + cyc * 1.7, R = 7 * pa.r;
      let x = B.bx + B.A * Math.sin(s * B.f1 + B.p1 + t * 0.5) + spread * (Math.cos(a) * R + 0.8 * Math.sin(s * 0.07 + t * 1.3 + pa.p3));
      let y = B.by + B.A * 0.55 * Math.sin(s * B.f2 + B.p2 + t * 0.6) + spread * Math.sin(a) * R * 0.6;
      if (y < 0.6) y = 0.6 + (0.6 - y) * 0.5;            // bounce off the floor instead of going under it
      out[0] = x; out[1] = y;
    }
    const V = P * SEG * 2 * 2;                           // segments × 2 verts × 2 (doubled line = thicker look)
    const pos = new Float32Array(V * 3), col = new Float32Array(V * 3);
    let v = 0;
    paths.forEach(pa => { for (let i = 0; i < SEG * 4; i++) { col[v * 3] = pa.col.r; col[v * 3 + 1] = pa.col.g; col[v * 3 + 2] = pa.col.b; v++; } });
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage));
    geo.setAttribute("color", new THREE.BufferAttribute(col, 3));
    const lineMat = new THREE.LineBasicMaterial({ vertexColors: true, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    const lines = new THREE.LineSegments(geo, lineMat); lines.frustumCulled = false; root.add(lines);
    // light pulses running along the paths
    const DPP = 5, DN = P * DPP, dp = new Float32Array(DN * 3), dc = new Float32Array(DN * 3), dz = new Float32Array(DN);
    for (let i = 0; i < DN; i++) { const c = paths[(i / DPP) | 0].col; dc[i * 3] = c.r; dc[i * 3 + 1] = c.g; dc[i * 3 + 2] = c.b; dz[i] = rng() * L; }
    const dg = new THREE.BufferGeometry();
    dg.setAttribute("position", new THREE.BufferAttribute(dp, 3).setUsage(THREE.DynamicDrawUsage)); dg.setAttribute("color", new THREE.BufferAttribute(dc, 3));
    const dotMat = new THREE.PointsMaterial({ size: 0.42, map: glowDot, vertexColors: true, transparent: true, opacity: 0, blending: THREE.AdditiveBlending, depthWrite: false });
    const dots = new THREE.Points(dg, dotMat); dots.frustumCulled = false; root.add(dots);
    const tmp2 = [0, 0], PX = new Float32Array(SEG + 1), PY = new Float32Array(SEG + 1), BZ = new Float32Array(SEG + 1);
    function update(w, off, t) {
      let k = 0;
      for (let i = 0; i <= SEG; i++) BZ[i] = bend(Z0 + i * DZ);
      for (const pa of paths) {
        for (let i = 0; i <= SEG; i++) { const z = Z0 + i * DZ; at(pa, z - off, t, tmp2); PX[i] = tmp2[0] + BZ[i]; PY[i] = tmp2[1]; }
        for (let i = 0; i < SEG; i++) {
          const z1 = Z0 + i * DZ, z2 = z1 + DZ;
          for (const d of [0, 0.07]) {
            pos[k++] = PX[i]; pos[k++] = PY[i] + d; pos[k++] = z1;
            pos[k++] = PX[i + 1]; pos[k++] = PY[i + 1] + d; pos[k++] = z2;
          }
        }
      }
      geo.attributes.position.needsUpdate = true;
      for (let i = 0; i < DN; i++) {
        const pa = paths[(i / DPP) | 0], z = wrapZ(dz[i] + off + t * 14);
        at(pa, z - off, t, tmp2); dp[i * 3] = tmp2[0] + bend(z); dp[i * 3 + 1] = tmp2[1]; dp[i * 3 + 2] = z;
      }
      dg.attributes.position.needsUpdate = true;
      lineMat.opacity = 0.75 * w; dotMat.opacity = 0.95 * w;
    }
    return { root, items: [], mats: [], update };
  }

  // ------------------------------------------------------------ STATEMENTS: city of stacked bar charts + numbers
  // Towers are drawn with a custom shader: dark tinted glass body + crisp glowing edges in the tower's colour.
  const towerMat = () => new THREE.ShaderMaterial({
    transparent: true,
    uniforms: { uOpacity: { value: 0 }, uDensity: { value: 0.0072 } },
    vertexShader: `
      attribute vec3 aTop;
      varying vec3 vLocal; varying vec3 vScale; varying vec3 vCol; varying vec3 vTop; varying float vDepth; varying vec3 vN;
      void main(){
        vLocal = position; vN = normal; vTop = aTop;
        mat4 im = mat4(1.);
        #ifdef USE_INSTANCING
          im = instanceMatrix;
        #endif
        vScale = vec3(length(im[0].xyz), length(im[1].xyz), length(im[2].xyz));
        vCol = vec3(1.);
        #ifdef USE_INSTANCING_COLOR
          vCol = instanceColor;
        #endif
        vec4 mv = viewMatrix * modelMatrix * im * vec4(position, 1.);
        vDepth = -mv.z;
        gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: `
      uniform float uOpacity; uniform float uDensity;
      varying vec3 vLocal; varying vec3 vScale; varying vec3 vCol; varying vec3 vTop; varying float vDepth; varying vec3 vN;
      void main(){
        vec3 d = (0.5 - abs(vLocal)) * vScale;                       // distance to the faces, world units
        float lo = min(d.x, min(d.y, d.z)), hi = max(d.x, max(d.y, d.z));
        float e = d.x + d.y + d.z - lo - hi;                            // distance to nearest edge on this face
        float aa = fwidth(e) * 1.5 + 0.004;
        float edge = 1. - smoothstep(0.03, 0.03 + aa, e);
        float h = vLocal.y + 0.5;
        // sharp shapes come from face shading (top / front / side differ), not from bright outlines
        float shade = abs(vN.y) > .5 ? 1.0 : (abs(vN.x) > .5 ? 0.62 : 0.8);
        vec3 col = mix(vCol, vTop, smoothstep(0., 1., h));              // each column is a vertical gradient (bottom colour -> top colour)
        vec3 c = col * (0.72 + 0.28 * h) * shade;
        c *= 1. + edge * 0.12;                                          // thin same-colour line keeps the corners crisp
        float L = dot(c, vec3(.299, .587, .114));                       // bloom measures this brightness
        c *= min(1., 0.4 / max(L, 1e-4));                               // keep under the bloom threshold (0.48) without shifting hue: blocks never glow, numbers still do
        float fog = 1. - exp(-uDensity * uDensity * vDepth * vDepth);
        gl_FragColor = vec4(mix(c, vec3(0.012), fog), uOpacity);
      }`,
  });
  function buildStatements() {
    const root = new THREE.Group(); scene.add(root);
    const BX = [-84, -72, -62, -52, -44, -37, -31, -25, -19.5, -14, -8.5, 8.5, 14, 19.5, 25, 31, 37, 44, 52, 62, 72, 84], BSP = 10.4, NB = Math.floor(L / BSP);   // half the columns (was 5.2)
    const walk = (n, amp) => { const ks = [1, 2, 3, 5, 8].map(k => ({ k, a: amp * (0.5 + rng()) / k, ph: rng() * 6.28 })); return i => 0.5 + ks.reduce((s, q) => s + q.a * Math.sin(6.2832 * q.k * i / n + q.ph), 0); };
    // jewel palette: royal blue base, violet middle, top = emerald / gold / bordeaux
    // user palette: maroon #430d00, deep green #034231, orange #ed6b13, cream #f9e4bc
    const bars = [];
    let js = 911; const jr = () => ((js = (js * 16807) % 2147483647) / 2147483647);
    BX.forEach(x => {
      const p = walk(NB, 0.3);
      for (let i = 0; i < NB; i++) {
        const tot = (1.6 + p(i) * 6) * (0.8 + (Math.abs(x) - 8.5) * 0.04);
        rng();   // keep the random sequence (number positions) unchanged
        // scatter: random sideways + forward offset so columns don't line up (separate seed, so nothing else moves)
        const sx = (jr() - 0.5) * 7, sz = (jr() - 0.5) * BSP * 0.9;
        const xx = Math.sign(x) * Math.max(7.5, Math.abs(x) + sx);          // keep the walking lane clear
        bars.push({ x: xx, z0: i * BSP + sz, parts: [tot * 0.46, tot * 0.32, tot * 0.22], ph: rng() * 6.28 });
      }
    });
    const mat = towerMat();
    const mesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), mat, bars.length);   // one solid block per column
    mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage); mesh.frustumCulled = false; root.add(mesh);
    { // one colour per column, mixed; never 3 same-coloured columns in a row (along the street or across it)
      // 4 gradient shades picked from the user's swatch sheet: [bottom, top]
      const PAL = [[0xff3567, 0xff7a1f], [0x3ca200, 0xecee07], [0x5a50e0, 0xd04c90], [0xe94158, 0x8e2490]].map(p => p.map(h => new THREE.Color(h)));
      const aTop = new Float32Array(bars.length * 3), col = new Int8Array(bars.length);
      for (let i = 0; i < bars.length; i++) {
        const r = Math.floor(i / NB), c = i % NB; let k, tries = 0;
        do { k = Math.floor(rng() * 4); tries++; } while (tries < 50 && (
          (c >= 2 && col[i - 1] === k && col[i - 2] === k) ||              // same street row
          (r >= 2 && col[i - NB] === k && col[i - 2 * NB] === k)));      // across neighbouring rows
        col[i] = k; mesh.setColorAt(i, PAL[k][0]); PAL[k][1].toArray(aTop, i * 3);
      }
      mesh.geometry.setAttribute("aTop", new THREE.InstancedBufferAttribute(aTop, 3));
    }

    const NUMS = ["842,310", "(216,083)", "1.42x", "+8.4%", "−3.1%", "ROE 18.2%", "EBIT 27.6K", "CAGR 3.7%", "Z 2.38", "F 7/9",
      "DSO 41d", "GM 61.0%", "$1.24M", "EPS 2.47", "D/E 0.62", "FCF 9.8B", "NI 10.6B", "+12.0%", "FY2025", "(44,910)",
      "Current 1.13", "526,743", "Capex (1.9B)", "−0.8%", "OCF 11.4B", "Margin 22.6%", "Δ +4.1%", "Asset T/O 0.41", "763,012", "Q4 ▲"];
    const numMats = NUMS.map(t => {
      const neg = t.includes("(") || t.includes("−"), pos = t.startsWith("+") || t.includes("▲");
      return label([[t, neg ? "#ff6f8e" : pos ? "#4ee3a3" : "#e9e4f5"]], 52);
    });
    const labels = [];
    const add = (kind, ref, x, y, z0, h) => {
      const m = numMats[(rng() * numMats.length) | 0], sp = new THREE.Sprite(m.mat);
      sp.scale.set(h * m.aspect, h, 1); sp.position.set(x, y, 0); sp.frustumCulled = false; root.add(sp); labels.push({ sp, kind, ref, x, y, z0 });
    };
    bars.forEach((b, i) => {
      if (Math.abs(b.x) > 26) return;
      add("top", b, b.x, 0, b.z0, 0.62);                               // half the columns, so each carries both labels: same number count
      add("gap", null, b.x + (rng() - 0.5) * 1.2, 0.8 + rng() * 2.6, b.z0 + BSP / 2, 0.5);
    });
    for (let i = 0; i < 90; i++) { const sg = rng() < 0.5 ? -1 : 1; add("air", null, sg * (2.5 + rng() * 24), 3 + rng() * 11, rng() * L, 0.55 + rng() * 0.5); }

    function update(w, off, t) {
      mat.uniforms.uOpacity.value = w;
      for (let i = 0; i < bars.length; i++) {
        const b = bars[i], z = wrapZ(b.z0 + off), g = w * (1 + Math.sin(t * 0.9 + b.ph) * 0.05), bz = bend(z);
        const h = (b.parts[0] + b.parts[1] + b.parts[2] + 0.32) * g;   // same total height as the old 3-block stack
        dummy.position.set(b.x + bz, h / 2, z); dummy.scale.set(2.6, h + 0.001, 2.6); dummy.updateMatrix(); mesh.setMatrixAt(i, dummy.matrix);
      }
      mesh.instanceMatrix.needsUpdate = true;
      for (const lb of labels) {
        const z = wrapZ(lb.z0 + off); let y;
        if (lb.kind === "top") { const b = lb.ref, g = w * (1 + Math.sin(t * 0.9 + b.ph) * 0.05); y = (b.parts[0] + b.parts[1] + b.parts[2]) * g + 0.32 * g + 0.6; }
        else y = lb.y * (0.4 + 0.6 * w) + (lb.kind === "air" ? Math.sin(t * 0.6 + lb.z0) * 0.25 : 0);
        lb.sp.position.set(lb.x + bend(z), y, z);
      }
    }
    return { root, items: [], mats: [], numMats: numMats.map(m => m.mat), update };
  }

  // ------------------------------------------------------------ LIBRARY: floating formulas
  function buildLibrary() {
    const root = new THREE.Group(); scene.add(root);
    const F = ["WACC = E/V·Ke + D/V·Kd(1−T)", "PV = CF ÷ (1+r)ᵗ", "Ke = Rf + β·ERP", "TV = FCF·(1+g) ÷ (r−g)", "ROE = NM × AT × EM",
      "Z = 1.2A + 1.4B + 3.3C + 0.6D + E", "Sharpe = (Rp − Rf) ÷ σp", "EV = Equity + Debt − Cash", "Δ = ∂V ÷ ∂S", "NPV = Σ CFₜ ÷ (1+r)ᵗ − I₀",
      "D = Σ t·PV(CFₜ) ÷ P", "LTV ÷ CAC > 3", "σₚ² = w₁²σ₁² + w₂²σ₂² + 2w₁w₂ρσ₁σ₂", "P = Σ C ÷ (1+y)ᵗ", "EBITDA = EBIT + D&A"];
    const mats = [], items = [];
    for (let i = 0; i < 70; i++) {
      const lb = label([[F[i % F.length], "#e9dcc3"]], 46); mats.push(lb.mat);
      const sp = new THREE.Sprite(lb.mat), h = 0.8 + rng() * 0.9; sp.scale.set(h * lb.aspect, h, 1);
      const spot = tunnelSpot(i, 70, h * lb.aspect, 0.2);
      const g = new THREE.Group(); g.add(sp); g.position.set(spot.x, spot.y, 0); g.traverse(o => (o.frustumCulled = false)); root.add(g);
      items.push({ g, ...spot });
    }
    return { root, items, mats };
  }

  const fontsReady = document.fonts ? document.fonts.load(`600 44px ${MONO}`).catch(() => {}) : Promise.resolve();
  fontsReady.then(() => {
    layers.eq = buildEquity(); layers.st = buildStatements(); layers.fp = buildFpa(); layers.lib = buildLibrary();
    Object.values(layers).forEach(l => (l.root.visible = false));
  });

  // ------------------------------------------------------------ post: a very light bloom (only bright lines/text glow, a little)
  const composer = new EffectComposer(renderer);
  composer.addPass(new RenderPass(scene, camera));
  const bloom = new UnrealBloomPass(new THREE.Vector2(256, 256), 0.32, 0.35, 0.72);
  composer.addPass(bloom);
  composer.addPass(new OutputPass());

  function resize() {
    const w = innerWidth, h = innerHeight, d = Math.min(devicePixelRatio || 1, 1.5);
    renderer.setPixelRatio(d); renderer.setSize(w, h, false); composer.setPixelRatio(d); composer.setSize(w, h);
    bloom.resolution.set(w / 2, h / 2);
    camera.aspect = w / h; camera.fov = w < 760 ? 70 : 58; camera.updateProjectionMatrix();
  }
  addEventListener("resize", resize); resize();

  // ------------------------------------------------------------ state from the page
  let project = "equity", onPage = false;
  function readState() {
    project = document.documentElement.dataset.project || "equity";
    onPage = /^#\/\w+/.test(location.hash);
    document.body.classList.toggle("world-page", onPage);
  }
  new MutationObserver(readState).observe(document.documentElement, { attributes: true, attributeFilter: ["data-project"] });
  addEventListener("hashchange", readState); readState();

  // ------------------------------------------------------------ mouse: look + height, drag to swing further, wheel = speed
  const look = { mx: 0, my: 0, sx: 0, sy: 0, dragYaw: 0, dragPitch: 0, dragging: false, lx: 0, ly: 0 };
  const NO_DRAG = "a,button,input,select,textarea,label,.pcard,.panel,.tile,.dial,.tvbox,.drawer,.drawer-bg,.topbar,.lib,table,.paper,.seg,.libbtn";
  addEventListener("pointermove", e => {
    if (!look.dragging) { look.mx = e.clientX / innerWidth * 2 - 1; look.my = e.clientY / innerHeight * 2 - 1; }
    if (look.dragging) {
      const dx = e.clientX - look.lx, dy = e.clientY - look.ly; look.lx = e.clientX; look.ly = e.clientY;
      look.dragYaw = Math.max(-1.1, Math.min(1.1, look.dragYaw + dx * 0.0022));
      look.dragPitch = Math.max(-0.45, Math.min(0.5, look.dragPitch + dy * 0.0016));
    }
  }, { passive: true });
  addEventListener("pointerdown", e => {
    if (e.button !== 0 || e.target.closest(NO_DRAG)) return;
    look.dragging = true; look.lx = e.clientX; look.ly = e.clientY; document.body.classList.add("world-drag");
  });
  const endDrag = () => { look.dragging = false; document.body.classList.remove("world-drag"); };
  addEventListener("pointerup", endDrag); addEventListener("pointercancel", endDrag); addEventListener("blur", endDrag);
  const FIX_YAW = new URLSearchParams(location.search).has("yaw") ? +new URLSearchParams(location.search).get("yaw") : null;
  let boost = 0;
  addEventListener("wheel", e => {
    if (onPage || Math.abs(e.deltaY) < Math.abs(e.deltaX)) return;
    boost = Math.max(-5, Math.min(22, boost + e.deltaY * 0.03));
  }, { passive: true });
  let lastScroll = scrollY, scrollPush = 0;
  addEventListener("scroll", () => { scrollPush += (scrollY - lastScroll) * 0.07; lastScroll = scrollY; }, { passive: true });

  // ------------------------------------------------------------ frame
  let off = 0, last = performance.now(), speed = 5, running = true;
  function frame(now) {
    if (!running) return;
    const dt = Math.max(0, Math.min(0.05, (now - last) / 1000)); last = Math.max(last, now);
    const t = now / 1000, k = 1 - Math.pow(0.02, dt);
    const want = KEY[project] || "eq";
    for (const n in W) W[n] += ((n === want ? 1 : 0) - W[n]) * Math.min(1, k * 1.6);

    // movement: cruise + wheel boost (landing) + page scroll pushes forward
    boost *= 1 - Math.min(1, k * 0.8);
    speed += ((reduce ? 0 : onPage ? 1.2 : 5 + boost) - speed) * Math.min(1, k * 2);
    const push = scrollPush * Math.min(1, k * 3); scrollPush -= push;
    off += speed * dt + push;

    // camera: mouse = look around + height; drag = larger swing that eases back when released
    look.sx += (look.mx - look.sx) * Math.min(1, k * 1.6); look.sy += (look.my - look.sy) * Math.min(1, k * 1.6);
    if (FIX_YAW != null) { look.dragYaw = FIX_YAW; look.dragPitch = +(new URLSearchParams(location.search).get("pitch") || 0); }                      // ?yaw=… (testing: look sideways)
    else if (!look.dragging) { look.dragYaw *= 1 - Math.min(1, k * 0.35); look.dragPitch *= 1 - Math.min(1, k * 0.35); }
    const ahead = CURVE(off - 14 + 30) - CURVE(off - 14), pathYaw = -Math.atan2(ahead, 30);
    const far = CURVE(off - 14 + 60) - CURVE(off - 14 + 30), bank = (Math.atan2(far, 30) - Math.atan2(ahead, 30)) * 0.022;   // lean into the turn: 1/10 of before, horizon stays level
    const yaw = pathYaw - look.sx * 0.38 + look.dragYaw, pitch = -look.sy * 0.2 + look.dragPitch + 0.02;
    camera.position.x = look.sx * 3;
    camera.position.y += ((4.6 - look.sy * 3.6) - camera.position.y) * Math.min(1, k * 1.4);
    camera.rotation.set(pitch, yaw, -look.sx * 0.035 + bank);
    sky.position.copy(camera.position);

    curOff = off; bendBase = CURVE(off - 14);
    floorMat.uniforms.uZ.value = off;
    floorMat.uniforms.uRoad.value = W.fp * 1.0 + W.eq * 0.25;
    floorMat.uniforms.uGrid.value = 0.22 + 0.14 * W.fp;
    for (let i = 0; i < DNs; i++) { const z = wrapZ(dz0[i] + off * 1.1); dPos[i * 3 + 2] = z; dPos[i * 3] = dx0[i] + bend(z); }
    dGeo.attributes.position.needsUpdate = true;

    for (const key in layers) {
      const l = layers[key], w = W[key];
      l.root.visible = w > 0.01; if (!l.root.visible) continue;
      l.mats.forEach(m => (m.opacity = w));
      if (l.backMat) l.backMat.opacity = 0.8 * w;
      if (l.numMats) l.numMats.forEach(m => (m.opacity = 0.8 * w));
      if (l.update) l.update(w, off, t);
      for (const it of l.items) {
        const z = wrapZ(it.z0 + off);
        it.g.position.set(it.x + bend(z), it.y + Math.sin(t * 0.35 + it.ph) * 0.25, z);
        if (l.face) it.g.lookAt(camera.position);                      // every screen turns toward you, wherever you look
      }
    }

    bloom.strength = 0.3 * W.eq + 0.62 * W.st + 0.7 * W.fp + 0.3 * W.lib; bloom.threshold = 0.6 - 0.12 * (W.st + W.fp);
    composer.render(dt);
    if (reduce && Math.abs(W[want] - 1) < 0.002) { running = false; return; }
    requestAnimationFrame(frame);
  }
  function startLoop() { if (!running) { running = true; last = performance.now(); requestAnimationFrame(frame); } }
  document.addEventListener("visibilitychange", () => { if (document.hidden) running = false; else startLoop(); });
  if (reduce) new MutationObserver(startLoop).observe(document.documentElement, { attributes: true, attributeFilter: ["data-project"] });
  requestAnimationFrame(frame);
  canvas.classList.add("ready");
  window.World = { scene, camera, W, layers, look,
    get project() { return project; }, get onPage() { return onPage; },
    probe(pts) { composer.render(0); const gl = renderer.getContext(), c = renderer.domElement, out = [], px = new Uint8Array(4);
      pts.forEach(([x, y]) => { gl.readPixels(Math.round(x * c.width), Math.round((1 - y) * c.height), 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px); out.push([...px.slice(0, 3)]); }); return out; } };
}
init();
