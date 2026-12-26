// Movement says where something came from and what caused it. Things fly from the place where they were, bars grow out of the tray, and nothing moves only to be
// seen. A movement answers a press, ends within half a second, and does not run at all when the computer asks for less of it.
/** A real spring as a CSS curve. `z`: how soon it comes to rest, 1 without any swing. */
const spring = (z, turns = 1.35, n = 36) => `linear(${Array.from({ length: n + 1 }, (_, i) => {
  const t = i / n, w = turns * TAU, d = w * Math.sqrt(Math.max(1e-4, 1 - z * z)), fade = Math.exp(-z * w * t);
  return i === n ? 1 : (1 - fade * (Math.cos(d * t) + z * w / d * Math.sin(d * t))).toFixed(4) }).join(",")})`;
const SPRING = spring(.62), SOFT = spring(.9);
document.documentElement.style.setProperty("--spring", SPRING);
document.documentElement.style.setProperty("--soft-spring", SOFT);
const Move = {
  go(one, frames, ms = 420, easing = SOFT, more = {}) { return calm || !one?.isConnected ? null : one.animate(frames, { duration: ms, easing, fill: "backwards", ...more }) },
  /** Lets something travel from where it, or what it came out of, was before. */
  from(one, was, ms = 460, easing = SOFT, more = {}) {
    if (!one || !was) return;
    const now = one.getBoundingClientRect(), x = was.left - now.left, y = was.top - now.top;
    if (Math.abs(x) + Math.abs(y) > 1) Move.go(one, [{ transform: `translate(${x}px, ${y}px)`, ...more }, { transform: "none" }], ms, easing);
  },
  /** Draws a list again: what stays travels to its new place, what is new comes up. */
  sorted(list, key, draw) {
    const old = new Map([...list.children].map(c => [key(c), c.getBoundingClientRect()]));
    draw();
    if (!old.size || $("#view").classList.contains("enter")) return;
    for (const c of list.children) if (old.has(key(c))) Move.from(c, old.get(key(c)), 380); else Move.go(c, [{ opacity: 0, transform: "translateY(8px)" }, {}], 260);
  },
  /** Counts a figure to its new value. */
  count(one, to, show = v => v, ms = 360) {
    const from = one.at ?? to, turn = one.turn = {}, began = performance.now(), put = v => { one.textContent = show(v) };
    one.at = to;
    if (calm || from === to) return put(to);
    const tick = now => { if (one.turn !== turn) return; const t = ease(cl((now - began) / ms)); put(t < 1 ? mix(from, to, t) : to); if (t < 1) requestAnimationFrame(tick) };
    put(from);
    requestAnimationFrame(tick);
  },
  /** The first moments of a place. Only then its parts come in one after the other; when it is drawn again they stand still. */
  enter() {
    const view = $("#view");
    clearTimeout(Move.ends);
    view.classList.remove("enter");
    void view.offsetWidth;
    view.classList.add("enter");
    Move.ends = setTimeout(() => view.classList.remove("enter"), 1300);
  },
  /** The small tray below the name of a place. Its front end goes first and the other follows, so it stretches on the way. */
  mark(quick) {
    const mark = $(".places .mark"), on = $(".places [aria-current=page]");
    if (!mark) return;
    mark.classList.toggle("away", !on);
    if (!on) return;
    const left = on.offsetLeft + 7, right = mark.parentElement.clientWidth - on.offsetLeft - on.offsetWidth + 7, goes = left > parseFloat(mark.style.left || 0);
    mark.style.transition = quick || calm ? "none" : `left ${goes ? ".34s" : ".2s"} ${SOFT}, right ${goes ? ".2s" : ".34s"} ${SOFT}, opacity .2s, scale .3s ${SPRING}`;
    mark.style.left = left + "px";
    mark.style.right = right + "px";
  }
};
addEventListener("resize", () => Move.mark(true));
document.fonts?.ready.then(() => Move.mark(true));
