// Inside a model, as a landscape to turn: a row of blocks for each layer, as high as the weights in them are strong, and in the colours of the logo: green below,
// yellow at the top. weights.py reads them from the model's own file. The graphics chip draws it (WebGL), and only while something moves.
const Inside = { kept: new Map(), of: "", yaw: -1.13, pitch: .56, turn: 0, hot: -1, dim: 0, move: [0, 0] };
const PIECES = { attention: "Attention", "feed-forward": "Feed-forward", vocabulary: "Vocabulary", vision: "Vision", other: "Other" }, KINDS = Object.keys(PIECES), HIGH = 6.2;
const many = n => n >= 1e9 ? `${(n / 1e9).toFixed(1)} billion` : `${Math.round(n / 1e6)} million`;
/** The place for it in the page of a model. */
Inside.html = m => m.broken ? "" : `<section class="part depths"><header><h2>Inside the model</h2><small id="inside-of"></small></header>${m.have ? '<div class="land"></div><div class="row"><div class="key" id="inside-key"></div></div><p><small id="inside-says"></small></p>' : "<p>Download it to see its layers in 3D.</p>"}</section>`;
/** Shows this model there. The one that is shown already only takes its place again. */
Inside.show = async m => {
  const place = $(".land");
  if (!place) return;
  const old = Inside.kept.get(m.id);
  if (!old) {
    place.innerHTML = '<p class="none">Reading the weights …</p>';
    await wait(180);                                                 // whoever walks through the list with the arrow keys does not want each one
    if (Models.look !== m.id || !place.isConnected) return;
    try { Inside.kept.set(m.id, await ask("weights", m.id)) } catch (error) { if (place.isConnected) place.innerHTML = `<p class="none">${safe(error.message)}</p>`; return }
    if (Models.look !== m.id || !place.isConnected) return Inside.show(model(Models.look) ?? m);
  }
  const got = Inside.kept.get(m.id);
  $("#inside-of").textContent = `${many(got.weights)} weights, ${got.layers} layers`;
  $("#inside-key").innerHTML = '<span>weak<i class="ramp"></i>strong</span>';
  $("#inside-says").textContent = `Read from the model’s file. One row per layer, about ${many(got.block)} weights per block. Drag to turn.`;
  if (!Inside.canvas && !Inside.begin()) return void (place.innerHTML = '<p class="none">This computer cannot draw in 3D here.</p>');
  place.replaceChildren(Inside.canvas);
  Inside.canvas.setAttribute("aria-label", `${m.name}: ${got.layers} layers, ${many(got.weights)} weights. The arrow keys turn it.`);
  if (Inside.of !== m.id) { Inside.of = m.id; Inside.yaw = calm ? -.62 : -1.13; Inside.build(got); Inside.born = performance.now(); if (!calm) Inside.turn = .036 }
  Inside.wake();
};
const CORNERS = [[0, 1, 0], [0, 0, 1], [1, 0, 0], [0, 0, -1], [-1, 0, 0]].flatMap(n => {                     // the five sides of a block that can be seen
  const a = n[1] ? [1, 0, 0] : [n[2], 0, -n[0]], b = n[1] ? [0, 0, -1] : [0, 1, 0];
  return [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]].flatMap(([u, v]) => [0, 1, 2].map(i => (n[i] + a[i] * u + b[i] * v) / 2).map((x, i) => i === 1 ? x + .5 : x).concat(n));
});
const LIGHTS = `#version 300 es
in vec3 corner, side; in vec4 at; in float kind;
uniform mat4 view; uniform float age, hot, dim; uniform vec3 paint[3], paper; out vec3 shade;
void main() {
  float t = max(0., age - at.w), rise = 1. - exp(-6. * t) * cos(7. * t), h = max(.02, at.z * rise);
  gl_Position = view * vec4(at.x + corner.x * .84, corner.y * h, at.y + corner.z * .84, 1.);
  float light = side.y > .5 ? 1. : (side.z != 0. ? .86 : .7), up = clamp(corner.y * h / 6.2, 0., 1.) * 2.;
  shade = mix((up < 1. ? mix(paint[0], paint[1], up) : mix(paint[1], paint[2], up - 1.)) * light, paper, kind == hot ? 0. : dim * .78);
}`, GLASS = `#version 300 es
precision mediump float; in vec3 shade; out vec4 dot_; void main() { dot_ = vec4(shade, 1.); }`;
Inside.begin = () => {
  const canvas = document.createElement("canvas"), gl = canvas.getContext("webgl2", { alpha: true, antialias: true, powerPreference: "low-power" });
  if (!gl) return false;
  const works = gl.createProgram();
  for (const [kind, text] of [[gl.VERTEX_SHADER, LIGHTS], [gl.FRAGMENT_SHADER, GLASS]]) { const one = gl.createShader(kind); gl.shaderSource(one, text); gl.compileShader(one); gl.attachShader(works, one) }
  gl.linkProgram(works);
  if (!gl.getProgramParameter(works, gl.LINK_STATUS)) return false;
  gl.useProgram(works);
  const feed = (values, names, wide, each) => {
    const store = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, store);
    if (values) gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(values), gl.STATIC_DRAW);
    let from = 0;
    for (const [name, size] of names) { const place = gl.getAttribLocation(works, name); gl.enableVertexAttribArray(place); gl.vertexAttribPointer(place, size, gl.FLOAT, false, wide * 4, from * 4); gl.vertexAttribDivisor(place, each); from += size }
    return store;
  };
  feed(CORNERS, [["corner", 3], ["side", 3]], 6, 0);
  Inside.store = feed(null, [["at", 4], ["kind", 1]], 5, 1);
  gl.enable(gl.DEPTH_TEST);
  const known = Object.fromEntries(["view", "age", "hot", "dim", "paint", "paper"].map(n => [n, gl.getUniformLocation(works, n)]));
  Object.assign(Inside, { canvas, gl, known });
  Object.assign(canvas, { className: "hovers", tabIndex: 0 });
  canvas.setAttribute("role", "img");
  canvas.addEventListener("webglcontextlost", () => { Inside.canvas = null; Inside.of = "" });         // the next model that is looked at gets a new one
  canvas.onpointerdown = e => { canvas.setPointerCapture(e.pointerId); Inside.held = [e.clientX, e.clientY]; Inside.turn = 0; Inside.point(-1); tip.out() };
  canvas.onpointermove = e => {
    if (!Inside.held) return Inside.over(e);
    const [x, y] = Inside.held;
    Inside.held = [e.clientX, e.clientY];
    Inside.turn = (e.clientX - x) * .008;
    Inside.yaw += Inside.turn;
    Inside.pitch = Math.min(1.35, Math.max(.16, Inside.pitch + (e.clientY - y) * .006));
    Inside.wake();
  };
  canvas.onpointerup = canvas.onpointercancel = () => { Inside.held = null; if (calm) Inside.turn = 0; Inside.wake() };
  canvas.onpointerleave = () => { Inside.point(-1); tip.out() };
  canvas.onkeydown = e => { const way = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (way) { e.preventDefault(); Inside.turn = calm ? 0 : way * .05; Inside.yaw += way * .12; Inside.wake() } };
  new ResizeObserver(() => Inside.wake()).observe(canvas);
  new MutationObserver(() => Inside.wake()).observe(document.documentElement, { attributeFilter: ["data-dark"] });
  return true;
};
/** Where each block stands: a row for each layer, and before and behind them the vocabulary and the vision, folded to the same depth. */
Inside.build = got => {
  const side = name => name.startsWith("Layer") ? 1 : name === "Vocabulary" ? 0 : 2, deep = Math.max(...got.rows.filter(([name]) => side(name) === 1).map(([, bars]) => bars.length)), blocks = [];
  let x = 0, last = 0, i = 0;
  got.rows.forEach(([name, bars], row) => {
    const now = side(name);
    if (now !== last || now === 1) { x += (i ? Math.ceil(i / deep) : 0) + (now !== last && blocks.length ? 1.4 : 0); i = 0 }
    last = now;
    for (const [part, strong] of bars) {
      const gap = now === 1 && part !== "attention" ? .7 : 0;              // a small path between attention and the rest of a layer
      blocks.push({ x: x + Math.floor(i / deep), z: -(i % deep) - gap, h: strong || .5, part, row }); i++;
    }
  });
  x += Math.ceil(i / deep);
  // The layers set the measure. A vision part with much stronger weights would otherwise press all of them flat.
  const sorted = blocks.filter(b => side(got.rows[b.row][0]) === 1).map(b => b.h).sort((a, b) => a - b), low = sorted[Math.floor(sorted.length * .02)], high = sorted[Math.floor(sorted.length * .985)], wide = x - 1, gl = Inside.gl;
  for (const b of blocks) {
    b.h = HIGH * (.1 + .9 * Math.min(1.12, Math.max(0, (b.h - low) / (high - low || 1))));
    b.x -= wide / 2; b.z += deep / 2;
    b.wait = calm ? -9 : (b.x / wide + .5) * .7 + (deep / 2 - b.z) / deep * .2;
  }
  Object.assign(Inside, { blocks, names: got.rows, block: got.block, box: [wide / 2 + .5, deep / 2 + .4, HIGH], hot: -1, dim: 0 });
  gl.bindBuffer(gl.ARRAY_BUFFER, Inside.store);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(blocks.flatMap(b => [b.x, b.z, b.h, b.wait, b.row])), gl.STATIC_DRAW);
};
/** From a place in the landscape to one in the picture: [x, y, how far away], x and y from -1 to 1. */
const SHARP = 3.2;
Inside.sees = (far, wide, move = Inside.move) => {
  const { yaw, pitch, box } = Inside, [cy, sy, cp, sp] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)], up = box[2] * .3, [right, high] = move;
  return (x, y, z) => { const a = z * cy - x * sy, w = far - (y - up) * sp - a * cp; return [(x * cy + z * sy) * SHARP / wide / w - right, ((y - up) * cp - a * sp) * SHARP / w - high, w] };
};
/** The nearest place from which all of it can be seen. Its middle is then the middle of the picture. */
Inside.far = wide => {
  const [X, Z, H] = Inside.box, corners = [-X, X].flatMap(x => [-Z, Z].flatMap(z => [0, H * .72].map(y => [x, y, z])));
  let near = 2, far = 900;
  for (let i = 0; i < 24; i++) {
    const at = (near + far) / 2, see = Inside.sees(at, wide, [0, 0]), seen = corners.map(c => see(...c)), span = i => [Math.min(...seen.map(p => p[i])), Math.max(...seen.map(p => p[i]))], [x, y] = [span(0), span(1)];
    if (seen.every(p => p[2] > 1) && x[1] - x[0] < 1.92 && y[1] - y[0] < 1.86) { far = at; Inside.move = [(x[0] + x[1]) / 2, (y[0] + y[1]) / 2] } else near = at;
  }
  return far;
};
Inside.draw = now => {
  const { canvas, gl, known } = Inside, W = canvas.clientWidth, H = canvas.clientHeight, fine = Math.min(devicePixelRatio || 1, 2);
  if (!W || !H) return;
  if (canvas.width !== Math.round(W * fine) || canvas.height !== Math.round(H * fine)) { canvas.width = Math.round(W * fine); canvas.height = Math.round(H * fine) }
  const wide = W / H, far = Inside.at = Inside.far(wide), [right, high] = Inside.move;
  const { yaw, pitch, box } = Inside, [cy, sy, cp, sp] = [Math.cos(yaw), Math.sin(yaw), Math.cos(pitch), Math.sin(pitch)], up = box[2] * .3, n = 1, f = far * 2 + 200, A = (n + f) / (n - f), B = 2 * n * f / (n - f), s = SHARP;
  // Each point: turned, moved away, and its middle put into the middle of the picture.
  const row = z => [-sy * z, 0, cy * z], [ax, , az] = row(1), zx = ax * cp, zy = sp, zz = az * cp, z0 = -up * sp - far;              // how near a point is, in the view
  const view = [cy * s / wide + zx * right, -ax * sp * s + zx * high, A * zx, -zx, zy * right, cp * s + zy * high, A * zy, -zy, sy * s / wide + zz * right, -az * sp * s + zz * high, A * zz, -zz, z0 * right, -up * cp * s + z0 * high, A * z0 + B, -z0];
  const look = getComputedStyle(canvas), colour = name => { const c = look.getPropertyValue(name).trim(), long = c.length < 5 ? c.replace(/\w/g, "$&$&") : c; return [1, 3, 5].map(i => parseInt(long.slice(i, i + 2), 16) / 255) };
  gl.viewport(0, 0, canvas.width, canvas.height);
  gl.clearColor(0, 0, 0, 0);
  gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
  gl.uniformMatrix4fv(known.view, false, view);
  gl.uniform1f(known.age, (now - Inside.born) / 1000);
  gl.uniform1f(known.hot, Inside.hot);
  gl.uniform1f(known.dim, Inside.dim);
  gl.uniform3fv(known.paint, ["--low", "--mid", "--top"].flatMap(colour));
  gl.uniform3fv(known.paper, colour("--paper"));
  gl.drawArraysInstanced(gl.TRIANGLES, 0, CORNERS.length / 6, Inside.blocks.length);
};
/** Draws as long as something moves, and then rests. */
Inside.wake = () => {
  if (Inside.runs || !Inside.canvas) return;
  Inside.runs = true;
  const step = now => {
    if (!Inside.canvas?.isConnected) return void (Inside.runs = false);
    if (!Inside.held && Inside.turn) { Inside.yaw += Inside.turn; Inside.turn *= .93; if (Math.abs(Inside.turn) < 3e-4) Inside.turn = 0 }
    const want = Inside.hot < 0 ? 0 : 1;
    Inside.dim = calm || Math.abs(want - Inside.dim) < .02 ? want : mix(Inside.dim, want, .22);
    Inside.draw(now);
    if (Inside.turn || Inside.dim !== want || !calm && now - Inside.born < 2300) requestAnimationFrame(step); else Inside.runs = false;
  };
  requestAnimationFrame(step);
};
Inside.point = row => { if (Inside.hot !== row) { Inside.hot = row; Inside.wake() } };
/** What the pointer is on: of all blocks that cover it, the nearest one. */
Inside.over = e => {
  const { canvas, blocks } = Inside, r = canvas.getBoundingClientRect(), wide = r.width / r.height, see = Inside.sees(Inside.at, wide), x = (e.clientX - r.left) / r.width * 2 - 1, y = 1 - (e.clientY - r.top) / r.height * 2;
  let best = null, near = 1e9;
  for (const b of blocks) {
    const [ax, ay, w] = see(b.x, b.h, b.z);
    if (w >= near) continue;
    const half = .56 * SHARP / w, [bx, by] = see(b.x, 0, b.z);
    if (Math.abs(x - (ax + bx) / 2) < half / wide && y < ay + half * .5 && y > by - half * .5) { best = b; near = w }
  }
  Inside.point(best ? best.row : -1);
  if (!best) return tip.out();
  const [name, bars] = Inside.names[best.row], parts = KINDS.map(k => [k, bars.filter(([part]) => part === k).length]).filter(([, n]) => n);
  tip.over([name, ...parts.map(([k, n]) => `${PIECES[k]}: about ${many(n * Inside.block)}`)].join("\n"), e);
};
