// Adapted from digster/soccer-sim docs/animations/index.html at af021ae.
// Copyright (c) 2026 digster. MIT license in ../../LICENSE.
// Retain the recorder's channel decoding, joint transforms, mesh and shaders.
// The feedback page owns selection, the camera controls and the shared clock.
window.createPlayer = async function createPlayer(canvas, M) {
  const JOINTS = M.skeleton.length;
  const FIGURE = 6 + 4 * JOINTS;
  const S = { t: 0, cam: "side", others: true, bones: false, ghosts: false };
  const view = { yaw: 0, pitch: .17, dist: 3.85, target: [0, .95, 0] };
  const figuresNow = [];
  let current, joints;
  const bytesOf = (b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
  async function gunzip(b64) {
    const stream = new Blob([bytesOf(b64)]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Uint8Array(await new Response(stream).arrayBuffer());
  }

  /** The recorder's channels back (game/examples/moves/write.rs, pack): low bytes then high, each
   * channel its first value and the differences, wrapping as 16 bits do. */
  function unpack(bytes, count) {
    const n = bytes.length >> 1;
    const values = new Int16Array(n);
    for (let i = 0; i < n; i++) values[i] = bytes[i] | (bytes[n + i] << 8);
    const len = n / count;
    for (let c = 0; c < count; c++) {
      let last = 0;
      for (let i = c * len; i < (c + 1) * len; i++) {
        last = ((last + values[i]) << 16) >> 16;
        values[i] = last;
      }
    }
    return { values, len };
  }

  const decoded = new Map();
  /** A clip's frames as numbers: each figure's x, z, heading, pelvis offset and joints' quaternions,
   * and the ball. */
  async function decode(index) {
    if (decoded.has(index)) return decoded.get(index);
    const clip = M.clips[index];
    const count = clip.figures.length * FIGURE + 3;
    const { values, len } = unpack(await gunzip(clip.data), count);
    const at = (channel, f) => values[channel * len + f];
    const figs = clip.figures.map((_, i) => {
      const base = i * FIGURE;
      const fig = { x: new Float32Array(len), z: new Float32Array(len), h: new Float32Array(len), pelvis: new Float32Array(len * 3), q: new Float32Array(len * JOINTS * 4) };
      for (let f = 0; f < len; f++) {
        fig.x[f] = at(base, f) * 0.002;
        fig.z[f] = at(base + 1, f) * 0.002;
        fig.h[f] = (at(base + 2, f) / 32768) * Math.PI;
        for (let k = 0; k < 3; k++) fig.pelvis[f * 3 + k] = at(base + 3 + k, f) * 0.001;
        for (let j = 0; j < JOINTS; j++) {
          const o = (f * JOINTS + j) * 4;
          let s = 0;
          for (let k = 0; k < 4; k++) { const v = at(base + 6 + j * 4 + k, f) / 32767; fig.q[o + k] = v; s += v * v; }
          s = 1 / Math.sqrt(s || 1);
          for (let k = 0; k < 4; k++) fig.q[o + k] *= s;
        }
      }
      return fig;
    });
    const ballBase = clip.figures.length * FIGURE;
    const ball = new Float32Array(len * 3);
    for (let f = 0; f < len; f++) for (let k = 0; k < 3; k++) ball[f * 3 + k] = at(ballBase + k, f) * 0.002;
    const lanes = clip.lanes.map((l) => ({ ...l, w: bytesOf(l.weights), p: bytesOf(l.phase) }));
    const out = { clip, len, figs, ball, lanes };
    decoded.set(index, out);
    return out;
  }

  /* ---------- Maths ---------- */

  const qmul = (a, b) => [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1], a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0], a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3], a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
  function qrot(q, v) {
    const [x, y, z, w] = q;
    const tx = 2 * (y * v[2] - z * v[1]), ty = 2 * (z * v[0] - x * v[2]), tz = 2 * (x * v[1] - y * v[0]);
    return [v[0] + w * tx + y * tz - z * ty, v[1] + w * ty + z * tx - x * tz, v[2] + w * tz + x * ty - y * tx];
  }
  function nlerp(a, b, t) {
    const d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3];
    const s = d < 0 ? -1 : 1;
    const q = [0, 1, 2, 3].map((k) => a[k] + (s * b[k] - a[k]) * t);
    const n = Math.hypot(...q) || 1;
    return q.map((c) => c / n);
  }
  const wrap = (a) => Math.atan2(Math.sin(a), Math.cos(a));
  function perspective(fov, aspect, near, far) {
    const f = 1 / Math.tan(fov / 2), r = 1 / (near - far);
    return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * r, -1, 0, 0, 2 * far * near * r, 0];
  }
  function lookAt(e, t) {
    let z = [e[0] - t[0], e[1] - t[1], e[2] - t[2]];
    const zl = Math.hypot(...z); z = z.map((c) => c / zl);
    let x = [z[2], 0, -z[0]];
    const xl = Math.hypot(...x) || 1; x = x.map((c) => c / xl);
    const y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]];
    const d = (a) => -(a[0] * e[0] + a[1] * e[1] + a[2] * e[2]);
    return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, d(x), d(y), d(z), 1];
  }
  function mmul(a, b) {
    const o = new Array(16);
    for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) o[c * 4 + r] = a[r] * b[c * 4] + a[4 + r] * b[c * 4 + 1] + a[8 + r] * b[c * 4 + 2] + a[12 + r] * b[c * 4 + 3];
    return o;
  }

  /** A figure posed: each joint's place and turn in the world (sim/src/body.rs's root and
   * figure/src/pose.rs's world), and its skinning matrices. */
  function posed(fig, t, out) {
    const f0 = Math.max(0, Math.min(fig.x.length - 1, Math.floor(t)));
    const f1 = Math.min(fig.x.length - 1, f0 + 1);
    const a = Math.max(0, Math.min(1, t - f0));
    const x = fig.x[f0] + (fig.x[f1] - fig.x[f0]) * a;
    const z = fig.z[f0] + (fig.z[f1] - fig.z[f0]) * a;
    const h = fig.h[f0] + wrap(fig.h[f1] - fig.h[f0]) * a;
    const pel = [0, 1, 2].map((k) => fig.pelvis[f0 * 3 + k] + (fig.pelvis[f1 * 3 + k] - fig.pelvis[f0 * 3 + k]) * a);
    const pos = out.pos, rot = out.rot;
    for (let j = 0; j < JOINTS; j++) {
      const o0 = (f0 * JOINTS + j) * 4, o1 = (f1 * JOINTS + j) * 4;
      const local = nlerp([fig.q[o0], fig.q[o0 + 1], fig.q[o0 + 2], fig.q[o0 + 3]], [fig.q[o1], fig.q[o1 + 1], fig.q[o1 + 2], fig.q[o1 + 3]], a);
      const s = M.skeleton[j];
      if (s.parent < 0) {
        pos[j] = [x, 0, z];
        rot[j] = qmul([0, Math.sin(h / 2), 0, Math.cos(h / 2)], local);
      } else {
        const off = j === 1 ? [s.offset[0] + pel[0], s.offset[1] + pel[1], s.offset[2] + pel[2]] : s.offset;
        const r = qrot(rot[s.parent], off);
        pos[j] = [pos[s.parent][0] + r[0], pos[s.parent][1] + r[1], pos[s.parent][2] + r[2]];
        const q = qmul(rot[s.parent], local), n = Math.hypot(...q);
        rot[j] = q.map((c) => c / n);
      }
      // Skinning: world × rest⁻¹ (every rest turn is the identity).
      const [qx, qy, qz, qw] = rot[j];
      const m = [1 - 2 * (qy * qy + qz * qz), 2 * (qx * qy + qz * qw), 2 * (qx * qz - qy * qw), 0, 2 * (qx * qy - qz * qw), 1 - 2 * (qx * qx + qz * qz), 2 * (qy * qz + qx * qw), 0, 2 * (qx * qz + qy * qw), 2 * (qy * qz - qx * qw), 1 - 2 * (qx * qx + qy * qy), 0, 0, 0, 0, 1];
      const rest = s.rest;
      m[12] = pos[j][0] - (m[0] * rest[0] + m[4] * rest[1] + m[8] * rest[2]);
      m[13] = pos[j][1] - (m[1] * rest[0] + m[5] * rest[1] + m[9] * rest[2]);
      m[14] = pos[j][2] - (m[2] * rest[0] + m[6] * rest[1] + m[10] * rest[2]);
      out.mats.set(m, j * 16);
    }
    out.root = [x, z];
    out.heading = h;
    return out;
  }
  const newPosed = () => ({ pos: [], rot: [], mats: new Float32Array(JOINTS * 16), root: [0, 0], heading: 0 });

  const gl = canvas.getContext("webgl2", { antialias: true, stencil: true, preserveDrawingBuffer: false });


  function program(vs, fs) {
    const p = gl.createProgram();
    for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) {
      const s = gl.createShader(type);
      gl.shaderSource(s, "#version 300 es\nprecision highp float;\n" + src);
      gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      gl.attachShader(p, s);
    }
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {};
    for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) {
      const name = gl.getActiveUniform(p, i).name.replace(/\[0\]$/, "");
      u[name] = gl.getUniformLocation(p, name);
    }
    return { p, u };
  }

  const LIGHT = `
  const vec3 SUN = normalize(vec3(-0.45, 0.85, 0.35));
  vec3 lit(vec3 albedo, vec3 n, vec3 v, float rough) {
    float d = max(dot(n, SUN), 0.0);
    vec3 amb = mix(vec3(0.16, 0.2, 0.14), vec3(0.42, 0.48, 0.58), n.y * 0.5 + 0.5);
    vec3 h = normalize(SUN + v);
    float spec = pow(max(dot(n, h), 0.0), mix(60.0, 6.0, rough)) * (1.0 - rough) * 0.4;
    return albedo * (amb + d * vec3(1.05, 1.0, 0.92)) + spec;
  }
  vec3 srgb(vec3 c) { return pow(clamp(c, 0.0, 1.0), vec3(1.0 / 2.2)); }`;

  const FIG_SRC = [`
  in vec3 aPos; in vec3 aNor; in float aJoint; in float aSlot;
  uniform mat4 uViewProj; uniform mat4 uJoints[${JOINTS}]; uniform mat4 uShadow; uniform float uShade;
  out vec3 vNor; out float vSlot; out vec3 vWorld;
  void main() {
    mat4 m = uJoints[int(aJoint + 0.5)];
    vec4 w = m * vec4(aPos, 1.0);
    vNor = mat3(m) * aNor; vSlot = aSlot; vWorld = w.xyz;
    gl_Position = uViewProj * (uShade > 0.5 ? uShadow * w : w);
  }`, `
  in vec3 vNor; in float vSlot; in vec3 vWorld;
  uniform vec4 uColors[8]; uniform vec3 uEye; uniform float uShade; uniform vec4 uTint;
  out vec4 o;
  ${LIGHT}
  void main() {
    if (uShade > 0.5) { o = vec4(0.0, 0.0, 0.0, 0.36); return; }
    if (uTint.a > 0.0) { o = uTint; return; }
    vec4 k = uColors[int(vSlot + 0.5)];
    o = vec4(srgb(lit(k.rgb, normalize(vNor), normalize(uEye - vWorld), k.a)), 1.0);
  }`];

  const SOLID_SRC = [`
  in vec3 aPos; in vec3 aNor;
  uniform mat4 uViewProj; uniform mat4 uModel; uniform mat4 uShadow; uniform float uShade;
  out vec3 vNor; out vec3 vWorld; out vec3 vLocal;
  void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    vNor = mat3(uModel) * aNor; vWorld = w.xyz; vLocal = aPos;
    gl_Position = uViewProj * (uShade > 0.5 ? uShadow * w : w);
  }`, `
  in vec3 vNor; in vec3 vWorld; in vec3 vLocal;
  uniform vec3 uColor; uniform vec3 uEye; uniform float uShade; uniform float uPattern;
  out vec4 o;
  ${LIGHT}
  void main() {
    if (uShade > 0.5) { o = vec4(0.0, 0.0, 0.0, 0.36); return; }
    vec3 c = uColor;
    if (uPattern > 0.5) {
      // A ball's panels: dark patches round an icosahedron's twelve corners.
      vec3 p = normalize(vLocal);
      float g = 1.618034, best = 0.0;
      vec3 ico[6] = vec3[6](vec3(0,1,g), vec3(0,-1,g), vec3(1,g,0), vec3(-1,g,0), vec3(g,0,1), vec3(-g,0,1));
      for (int i = 0; i < 6; i++) best = max(best, abs(dot(p, normalize(ico[i]))));
      c = mix(c, vec3(0.03), smoothstep(0.935, 0.945, best));
    }
    o = vec4(srgb(lit(c, normalize(vNor), normalize(uEye - vWorld), 0.55)), 1.0);
  }`];

  const GROUND_SRC = [`
  in vec3 aPos;
  uniform mat4 uViewProj;
  out vec3 vWorld;
  void main() { vWorld = aPos; gl_Position = uViewProj * vec4(aPos, 1.0); }`, `
  in vec3 vWorld;
  uniform vec4 uPitch; uniform vec4 uArea; uniform vec3 uRing; uniform vec3 uFocus;
  out vec4 o;
  ${LIGHT}
  float stroke(float d, float w) { float f = fwidth(d) + 1e-4; return 1.0 - smoothstep(w * 0.5 - f, w * 0.5 + f, abs(d)); }
  void main() {
    vec2 p = vWorld.xz;
    float hl = uPitch.x, hw = uPitch.y, r = uPitch.z, lw = 0.08;
    bool inside = abs(p.x) <= hl && abs(p.y) <= hw;
    float band = mod(floor((p.x + hl) / (hl / 5.0)), 2.0);
    vec3 g = mix(vec3(0.04, 0.162, 0.078), vec3(0.055, 0.192, 0.093), band);
    if (!inside) g = vec3(0.06, 0.18, 0.07);
    float l = 0.0;
    float ax = abs(p.x), ay = abs(p.y);
    if (ax <= hl + lw && ay <= hw + lw) {
      l = max(l, stroke(ay - hw, lw) * step(ax, hl + lw * 0.5));
      l = max(l, stroke(ax - hl, lw) * step(ay, hw + lw * 0.5));
      l = max(l, stroke(p.x, lw) * step(ay, hw));
      l = max(l, stroke(length(p) - r, lw));
      l = max(l, 1.0 - smoothstep(0.12, 0.15, length(p)));
      float ad = uArea.x, aw = uArea.y * 0.5;
      l = max(l, stroke(ax - (hl - ad), lw) * step(ay, aw));
      l = max(l, stroke(ay - aw, lw) * step(hl - ad, ax) * step(ax, hl));
    }
    // The clip's own player, a ring at his feet.
    float ring = uRing.z > 0.5 ? stroke(length(p - uRing.xy) - 0.62, 0.07) : 0.0;
    vec3 c = mix(g, vec3(0.86), l);
    c = lit(c, vec3(0, 1, 0), vec3(0, 1, 0), 1.0);
    c = mix(c, vec3(0.94, 0.23, 0.24), ring * 0.9);
    // The pitch fades into the night away from what's watched.
    float fade = smoothstep(4.0, 26.0, length(p - uFocus.xz));
    o = vec4(mix(srgb(c), vec3(0.032, 0.065, 0.063), fade), 1.0);
  }`];

  const LINES_SRC = [`
  in vec3 aPos; uniform mat4 uViewProj;
  void main() { gl_Position = uViewProj * vec4(aPos, 1.0); gl_PointSize = 6.0; }`, `
  uniform vec4 uColor; out vec4 o; void main() { o = uColor; }`];
  /** The four programs, made as the viewer starts (a shader that won't compile says so there). */
  let FIG, SOLID, GROUND, LINES;

  function buffer(data, target = gl.ARRAY_BUFFER) {
    const b = gl.createBuffer();
    gl.bindBuffer(target, b);
    gl.bufferData(target, data, gl.STATIC_DRAW);
    return b;
  }
  function attrib(prog, name, buf, size, type = gl.FLOAT, normalized = false) {
    const at = gl.getAttribLocation(prog.p, name);
    if (at < 0) return;
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.enableVertexAttribArray(at);
    gl.vertexAttribPointer(at, size, type, normalized, 0, 0);
  }

  const meshes = {};
  async function buildMeshes() {
    // The body, as the recorder packed it: positions in mm (low bytes, then high), normals in
    // 1/127, joints, kit slots.
    const bytes = await gunzip(M.mesh.data);
    const n = M.mesh.vertices;
    const pos = new Float32Array(n * 3), nor = new Float32Array(n * 3), joint = new Float32Array(n), slot = new Float32Array(n);
    for (let i = 0; i < n * 3; i++) {
      pos[i] = (((bytes[i] | (bytes[n * 3 + i] << 8)) << 16) >> 16) / 1000;
      nor[i] = ((bytes[n * 6 + i] << 24) >> 24) / 127;
    }
    for (let i = 0; i < n; i++) { joint[i] = bytes[n * 9 + i]; slot[i] = bytes[n * 10 + i]; }
    const body = gl.createVertexArray();
    gl.bindVertexArray(body);
    attrib(FIG, "aPos", buffer(pos), 3);
    attrib(FIG, "aNor", buffer(nor), 3);
    attrib(FIG, "aJoint", buffer(joint), 1);
    attrib(FIG, "aSlot", buffer(slot), 1);
    meshes.body = { vao: body, count: n };

    // A sphere for the ball, a box for the woodwork.
    const sp = [], sn = [], idx = [];
    const R = 24, C = 32;
    for (let i = 0; i <= R; i++) for (let j = 0; j <= C; j++) {
      const th = (i / R) * Math.PI, ph = (j / C) * Math.PI * 2;
      const v = [Math.sin(th) * Math.cos(ph), Math.cos(th), Math.sin(th) * Math.sin(ph)];
      sp.push(...v); sn.push(...v);
    }
    for (let i = 0; i < R; i++) for (let j = 0; j < C; j++) {
      const a = i * (C + 1) + j, b = a + C + 1;
      idx.push(a, b, a + 1, b, b + 1, a + 1);
    }
    meshes.sphere = solid(sp, sn, idx);
    const bp = [], bn = [], bi = [];
    const faces = [[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]];
    for (const f of faces) {
      const [u, v] = f[0] ? [[0, 1, 0], [0, 0, 1]] : f[1] ? [[1, 0, 0], [0, 0, 1]] : [[1, 0, 0], [0, 1, 0]];
      const base = bp.length / 3;
      for (const [s, t] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
        bp.push(...[0, 1, 2].map((k) => (f[k] + u[k] * s + v[k] * t) * 0.5));
        bn.push(...f);
      }
      bi.push(base, base + 1, base + 2, base, base + 2, base + 3);
    }
    meshes.box = solid(bp, bn, bi);
    const ground = gl.createVertexArray();
    gl.bindVertexArray(ground);
    const G = 160;
    attrib(GROUND, "aPos", buffer(new Float32Array([-G, 0, -G, G, 0, -G, G, 0, G, -G, 0, -G, G, 0, G, -G, 0, G])), 3);
    meshes.ground = ground;
    meshes.lines = gl.createVertexArray();
    meshes.lineBuf = gl.createBuffer();
    gl.bindVertexArray(meshes.lines);
    gl.bindBuffer(gl.ARRAY_BUFFER, meshes.lineBuf);
    const la = gl.getAttribLocation(LINES.p, "aPos");
    gl.enableVertexAttribArray(la);
    gl.vertexAttribPointer(la, 3, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);
  }
  function solid(p, n, i) {
    const vao = gl.createVertexArray();
    gl.bindVertexArray(vao);
    attrib(SOLID, "aPos", buffer(new Float32Array(p)), 3);
    attrib(SOLID, "aNor", buffer(new Float32Array(n)), 3);
    buffer(new Uint16Array(i), gl.ELEMENT_ARRAY_BUFFER);
    gl.bindVertexArray(null);
    return { vao, count: i.length };
  }

  /** A projection of the world onto the turf along the sun's way: the flat shadows. */
  const SUN = (() => { const v = [-0.45, 0.85, 0.35], n = Math.hypot(...v); return v.map((c) => c / n); })();
  const SHADOW = [1, 0, 0, 0, -SUN[0] / SUN[1], 0, -SUN[2] / SUN[1], 0, 0, 0, 1, 0, 0, 0.004, 0, 1];

  function eye() {
    const c = Math.cos(view.pitch);
    return [view.target[0] + view.dist * c * Math.sin(view.yaw), view.target[1] + view.dist * Math.sin(view.pitch), view.target[2] + view.dist * c * Math.cos(view.yaw)];
  }

  /* ---------- Drawing a frame ---------- */

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.round(canvas.clientWidth * dpr), h = Math.round(canvas.clientHeight * dpr);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; }
  }
  function setFigureUniforms(colors) {
    gl.uniform4fv(FIG.u.uColors, colors);
  }
  function draw() {
    if (!gl) return drawBones();
    resize();
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clearColor(0.04, 0.06, 0.05, 1);
    gl.clearStencil(0);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST);
    gl.depthMask(true);
    gl.disable(gl.BLEND);

    // Who's drawn, posed at the playhead.
    figuresNow.length = 0;
    let ball = null, pitch = null, ring = null;
    if (current) {
      const figs = S.others ? current.figs : current.figs.slice(0, 1);
      figs.forEach((fig, i) => figuresNow.push({ posed: posed(fig, S.t, newPosed()), colors: current.clip.figures[i].colors }));
      const f0 = Math.floor(S.t), f1 = Math.min(current.len - 1, f0 + 1), a = S.t - f0;
      ball = [0, 1, 2].map((k) => current.ball[f0 * 3 + k] + (current.ball[f1 * 3 + k] - current.ball[f0 * 3 + k]) * a);
      pitch = M.matches[current.clip.match].pitch;
      const me = figuresNow[0].posed;
      joints = me.pos;
      ring = me.root;
      view.target = [me.root[0], .95, me.root[1]];
    } else return;

    const e = eye();
    const vp = mmul(perspective((S.cam === "broadcast" ? 26 : 38) * Math.PI / 180, canvas.width / canvas.height, 0.05, 400), lookAt(e, view.target));

    // The turf and its marks.
    gl.useProgram(GROUND.p);
    gl.uniformMatrix4fv(GROUND.u.uViewProj, false, vp);
    gl.uniform4f(GROUND.u.uPitch, pitch.halfLength, pitch.halfWidth, pitch.centreRadius, 0);
    gl.uniform4f(GROUND.u.uArea, pitch.areaDepth, pitch.areaWidth, pitch.goalWidth, 0);
    gl.uniform3f(GROUND.u.uRing, ring ? ring[0] : 0, ring ? ring[1] : 0, ring && current && current.figs.length > 1 && S.others ? 1 : 0);
    gl.uniform3f(GROUND.u.uFocus, view.target[0], 0, view.target[2]);
    gl.bindVertexArray(meshes.ground);
    gl.drawArrays(gl.TRIANGLES, 0, 6);

    // The goals' woodwork.
    gl.useProgram(SOLID.p);
    gl.uniformMatrix4fv(SOLID.u.uViewProj, false, vp);
    gl.uniformMatrix4fv(SOLID.u.uShadow, false, SHADOW);
    gl.uniform3fv(SOLID.u.uEye, e);
    const woodwork = [];
    {
      const t = 0.1;
      for (const sx of [-1, 1]) {
        const x = sx * (pitch.halfLength + t / 2);
        for (const sz of [-1, 1]) woodwork.push([x, pitch.goalHeight / 2, sz * (pitch.goalWidth / 2 + t / 2), t, pitch.goalHeight, t]);
        woodwork.push([x, pitch.goalHeight + t / 2, 0, t, t, pitch.goalWidth + 2 * t]);
      }
    }
    const boxModel = ([x, y, z, sx, sy, sz]) => [sx, 0, 0, 0, 0, sy, 0, 0, 0, 0, sz, 0, x, y, z, 1];
    const ballModel = () => [0.11, 0, 0, 0, 0, 0.11, 0, 0, 0, 0, 0.11, 0, ball[0], ball[1], ball[2], 1];

    // Shadows, each pixel darkened once (the stencil).
    gl.enable(gl.STENCIL_TEST);
    gl.stencilFunc(gl.EQUAL, 0, 0xff);
    gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
    gl.depthMask(false);
    gl.uniform1f(SOLID.u.uShade, 1);
    gl.bindVertexArray(meshes.box.vao);
    for (const w of woodwork) { gl.uniformMatrix4fv(SOLID.u.uModel, false, boxModel(w)); gl.drawElements(gl.TRIANGLES, meshes.box.count, gl.UNSIGNED_SHORT, 0); }
    if (ball) { gl.bindVertexArray(meshes.sphere.vao); gl.uniformMatrix4fv(SOLID.u.uModel, false, ballModel()); gl.drawElements(gl.TRIANGLES, meshes.sphere.count, gl.UNSIGNED_SHORT, 0); }
    gl.useProgram(FIG.p);
    gl.uniformMatrix4fv(FIG.u.uViewProj, false, vp);
    gl.uniformMatrix4fv(FIG.u.uShadow, false, SHADOW);
    gl.uniform3fv(FIG.u.uEye, e);
    gl.uniform1f(FIG.u.uShade, 1);
    gl.uniform4f(FIG.u.uTint, 0, 0, 0, 0);
    gl.bindVertexArray(meshes.body.vao);
    for (const f of figuresNow) { gl.uniformMatrix4fv(FIG.u.uJoints, false, f.posed.mats); gl.drawArrays(gl.TRIANGLES, 0, meshes.body.count); }
    gl.disable(gl.STENCIL_TEST);
    gl.disable(gl.BLEND);
    gl.depthMask(true);

    // The figures.
    gl.uniform1f(FIG.u.uShade, 0);
    for (const f of figuresNow) {
      setFigureUniforms(f.colors);
      gl.uniformMatrix4fv(FIG.u.uJoints, false, f.posed.mats);
      gl.drawArrays(gl.TRIANGLES, 0, meshes.body.count);
    }
    // Ghosts: where he was a fifth, two fifths and three fifths of a second before.
    if (S.ghosts && current) {
      gl.enable(gl.BLEND);
      gl.depthMask(false);
      const scratch = newPosed();
      [36, 24, 12].forEach((back, i) => {
        const t = S.t - back;
        if (t < 0) return;
        gl.uniform4f(FIG.u.uTint, 0.75, 0.86, 1.0, 0.1 + 0.06 * i);
        gl.uniformMatrix4fv(FIG.u.uJoints, false, posed(current.figs[0], t, scratch).mats);
        gl.drawArrays(gl.TRIANGLES, 0, meshes.body.count);
      });
      gl.uniform4f(FIG.u.uTint, 0, 0, 0, 0);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
    }

    // The woodwork and the ball.
    gl.useProgram(SOLID.p);
    gl.uniform1f(SOLID.u.uShade, 0);
    gl.uniform1f(SOLID.u.uPattern, 0);
    gl.uniform3f(SOLID.u.uColor, 0.9, 0.9, 0.9);
    gl.bindVertexArray(meshes.box.vao);
    for (const w of woodwork) { gl.uniformMatrix4fv(SOLID.u.uModel, false, boxModel(w)); gl.drawElements(gl.TRIANGLES, meshes.box.count, gl.UNSIGNED_SHORT, 0); }
    if (ball) {
      gl.uniform1f(SOLID.u.uPattern, 1);
      gl.bindVertexArray(meshes.sphere.vao);
      gl.uniformMatrix4fv(SOLID.u.uModel, false, ballModel());
      gl.drawElements(gl.TRIANGLES, meshes.sphere.count, gl.UNSIGNED_SHORT, 0);
    }

    // The bones: each joint to its parent, over everything.
    if (S.bones) {
      const p = figuresNow[0].posed.pos, pts = [];
      for (let j = 2; j < JOINTS; j++) pts.push(...p[M.skeleton[j].parent], ...p[j]);
      gl.disable(gl.DEPTH_TEST);
      gl.useProgram(LINES.p);
      gl.uniformMatrix4fv(LINES.u.uViewProj, false, vp);
      gl.bindVertexArray(meshes.lines);
      gl.bindBuffer(gl.ARRAY_BUFFER, meshes.lineBuf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(pts), gl.DYNAMIC_DRAW);
      gl.uniform4f(LINES.u.uColor, 1, 0.82, 0.4, 1);
      gl.drawArrays(gl.LINES, 0, pts.length / 3);
      gl.drawArrays(gl.POINTS, 0, pts.length / 3);
      gl.enable(gl.DEPTH_TEST);
    }
    gl.bindVertexArray(null);
  }


  // A browser with WebGL disabled can still show the actual recorded skeleton.
  // Use the same transforms and time samples, with a fixed orthographic scale.
  function drawBones() {
    if (!current) return;
    resize();
    const ctx = canvas.getContext('2d'), { width, height } = canvas;
    const p = posed(current.figs[0], S.t, newPosed());
    joints = p.pos;
    const project = ([x, y, z]) => {
      x -= p.root[0]; z -= p.root[1];
      const sc = height / (view.dist * .69);
      const u = x * Math.cos(view.yaw) - z * Math.sin(view.yaw);
      const d = x * Math.sin(view.yaw) + z * Math.cos(view.yaw);
      return [width/2 + u*sc, height/2 - ((y-.95)*Math.cos(view.pitch)-d*Math.sin(view.pitch))*sc];
    };
    ctx.fillStyle = '#18432f';
    ctx.fillRect(0, 0, width, height);
    ctx.lineCap = 'round';
    for (let k = 2; k < JOINTS; k++) {
      ctx.beginPath();
      ctx.moveTo(...project(p.pos[M.skeleton[k].parent]));
      ctx.lineTo(...project(p.pos[k]));
      ctx.strokeStyle = M.skeleton[k].name.endsWith('.l') ? '#baff6b' : '#fafafa';
      ctx.lineWidth = height / 50;
      ctx.stroke();
    }
    ctx.fillStyle = '#fff';
    ctx.beginPath();
    ctx.arc(...project(current.ball.slice(S.t*3, S.t*3+3)), height*.04, 0, 2*Math.PI);
    ctx.fill();
  }

  if (gl) {
    [FIG, SOLID, GROUND, LINES] = [FIG_SRC, SOLID_SRC, GROUND_SRC, LINES_SRC].map(src => program(...src));
    await buildMeshes();
  }
  new ResizeObserver(() => { if (current) draw(); }).observe(canvas);
  let drag;
  canvas.addEventListener('pointerdown', e => {
    drag = [e.clientX, e.clientY, view.yaw, view.pitch];
    canvas.setPointerCapture(e.pointerId);
  });
  canvas.addEventListener('pointermove', e => {
    if (!drag) return;
    view.yaw = drag[2] - (e.clientX - drag[0]) * .012;
    view.pitch = Math.max(.03, Math.min(1.5, drag[3] + (e.clientY - drag[1]) * .009));
    draw();
  });
  canvas.addEventListener('lostpointercapture', () => { drag = null; });

  function angle(preset) {
    if (!current) return;
    const facing = current.figs[0].h[current.clip.start];
    const [offset, pitch, distance] = {
      side: [-Math.PI / 2, .17, 3.85], reverse: [Math.PI / 2, .17, 3.85],
      front: [0, .16, 3.95], behind: [Math.PI, .18, 3.95], top: [Math.PI, 1.4, 5.6],
      wide: [-Math.PI / 2, .32, 7.4],
    }[preset];
    S.cam = preset;
    Object.assign(view, { yaw: facing + offset, pitch, dist: distance });
    draw();
  }
  return {
    decode, angle, webgl: !!gl,
    // Reuse the positions that actually drew the frame. Each pose gets a
    // fresh array, so the inspector can safely hold a reference to a pin.
    joints(frame = S.t) {
      return frame === S.t ? joints : posed(current.figs[0], frame, newPosed()).pos;
    },
    select(clip, frame, preset) { current = clip; S.t = frame; angle(preset); },
    show(frame) { S.t = frame; draw(); },
    toggle(key) { S[key] = !S[key]; draw(); return S[key]; },
  };
};
