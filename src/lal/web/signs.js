// Air's living sign. LAL itself wears its logo, see LOGO_SVG. One clock moves all signs, and nothing is drawn while nothing moves.
class Living {
  /** `unit`: how large, in pixels. */
  constructor(canvas, unit) {
    Object.assign(this, { canvas, unit, sign: new Sign(), began: performance.now(), fresh: true, glass: null });
    this.now = { mode: "still", since: 0, calm: 1, steps: 0, missed: 0, pitch: .5, hear: () => 0, live: 1, soft: .35, shine: 0, out: false, less: calm };
    Living.all.add(this);
    Living.wake();
  }
  /** It stands in the page again, and shows itself in the same moment. */
  back() { Living.all.add(this); this.fresh = true; this.step(performance.now(), 1); Living.wake() }
  go(mode) { if (this.now.mode !== mode) { this.now.mode = mode; this.began = performance.now(); Living.wake() } }
  /** Sixty small steps a second. Says whether it still moves. */
  step(time, count) {
    this.now.since = (time - this.began) / 1000;
    let moves = false;
    for (let i = 0; i < count; i++) moves = this.sign.step(this.now) || moves;
    if (moves || this.fresh) { this.fresh = false; this.draw() }
    return moves || this.now.mode === "thinking" || this.now.mode === "done" && this.now.since < 1.8;
  }
  draw() {
    const c = this.canvas, k = Math.min(2, devicePixelRatio || 1), w = Math.round(c.clientWidth * k), h = Math.round(c.clientHeight * k);
    if (!w) return;
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h }
    const g = c.getContext("2d"), x = w / 2, y = h / 2, u = this.unit * k;
    g.clearRect(0, 0, w, h);
    if (this.glass) return this.glass(g, k);
    this.sign.draw(g, x, y - .06 * u, u, this.now, u > 30);
  }
  static all = new Set();
  static wake() { if (!Living.busy) { Living.busy = true; Living.last = performance.now() - 34; requestAnimationFrame(Living.tick) } }
  static tick(time) {
    const count = Math.floor((time - Living.last) / 1000 * 60 + .3);
    if (count < 2) return requestAnimationFrame(Living.tick);
    Living.last = time;
    let moves = false;
    for (const one of Living.all) if (one.canvas.isConnected) moves = one.step(time, Math.min(4, count)) || moves; else Living.all.delete(one);
    Living.pictures = (Living.pictures || 0) + 1;
    if (moves && !document.hidden) requestAnimationFrame(Living.tick); else Living.busy = false;
  }
  static anew() { for (const one of Living.all) { one.sign.tint.set(one.sign.tint.k, true); one.fresh = true } Living.wake() }
}
/** The owner's two colours. Air leads with the first, LAL with the second. */
function colours(pair) {
  dye(colours.pair = pair);
  const css = (name, c) => document.documentElement.style.setProperty(name, `rgb(${c.map(Math.round).join(",")})`), green = touchOf(pair);
  const light = c => { const [r, g, b] = c.map(v => (v /= 255) <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b };
  // words on it, and it as words on the ground, both have to be readable: in the light it gets darker until they are, in the dark lighter
  const dark = "dark" in document.documentElement.dataset, ground = dark ? light([44, 51, 42]) + .05 : 1.05, read = c => dark ? (light(c) + .05) / ground : ground / (light(c) + .05);
  const until = (c, much) => { while (read(c) < much) c = dark ? to(c, [255, 255, 255], .04) : c.map(v => v * .97); return c }, deep = until(green, dark ? 7 : 5.2), text = until(deep, dark ? 8.5 : 6.6);
  css("--gold", mainOf(pair)); css("--green", green); css("--green-deep", deep); css("--green-text", text);
  Living.anew();
}
document.addEventListener("visibilitychange", () => Living.wake());
addEventListener("resize", () => { for (const one of Living.all) one.fresh = true; Living.wake() });
