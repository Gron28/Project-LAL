// Uses a page like a hurried person would, and writes down what goes wrong. trial.py puts this into copies of the page, before everything else.
// Every copy is a world of its own, with the same clock and the same chance, so the same happens in all of them until something else is pressed there:
// “all” uses everything, “still” only starts the page and watches it, “keys” starts it as well and then uses the keys.
(() => {
  const world = location.search.slice(1);
  // A page that hangs says this no more. One that is only slow, because the computer is busy, goes on saying it.
  const now = Date.now;
  let last = 0;
  const alive = () => { if (now() - last > 200) console.info(`the trial goes on ${last = now()}`); };
  alive();
  const found = { world, errors: [], buttons: 0, saved: false, seen: [] };
  const wrong = (text, line = 0) => {
    if (found.errors.length < 6 && !found.errors.some(error => error.text === text)) found.errors.push({ text, line });
  };
  const thrown = error => wrong(`Uncaught ${error}`, +(/:(\d+):\d+\)?$/m.exec(error?.stack || "") || [0, 0])[1]);
  addEventListener("error", event => {
    if (event.target === window) wrong(event.message, event.lineno);
    else wrong(`cannot load ${event.target.src || event.target.href}`);
  }, true);
  addEventListener("unhandledrejection", event => thrown(event.reason));
  console.error = (...some) => wrong(some.map(one => one?.message || String(one)).join(" "));

  // Nobody is there to answer, and nothing may leave the page.
  let message = "", again = false;            // what a box on the screen says; the page loads itself anew
  window.alert = text => { message = String(text); };
  window.print = () => {};
  window.confirm = text => { message = String(text); return true; };
  window.prompt = (_, preset) => preset || "3";
  window.open = () => null;
  HTMLAnchorElement.prototype.click = () => { found.saved = true; };
  navigation.addEventListener("navigate", event => {
    again ||= event.navigationType === "reload" || event.destination.url === location.href;
    if (!event.hashChange) event.preventDefault();
  });
  addEventListener("submit", event => {
    if (event.defaultPrevented) return;
    event.preventDefault();
    wrong("The form is sent, so the page loads again and forgets what was typed. Its submit handler must call event.preventDefault().");
  });

  // What one world keeps does not reach the others.
  const shelf = () => {
    const kept = new Map(), own = { getItem: key => kept.get(String(key)) ?? null, setItem: (key, value) => { kept.set(String(key), String(value)); },
      removeItem: key => { kept.delete(String(key)); }, clear: () => kept.clear(), key: n => [...kept.keys()][n] ?? null };
    return new Proxy(own, { get: (_, key) => key === "length" ? kept.size : own[key] ?? kept.get(key), set: (_, key, value) => { own.setItem(key, value); return true; },
      deleteProperty: (_, key) => kept.delete(key) || true, ownKeys: () => [...kept.keys()],
      getOwnPropertyDescriptor: (_, key) => kept.has(key) ? { value: kept.get(key), enumerable: true, configurable: true } : undefined });
  };
  for (const name of ["localStorage", "sessionStorage"]) Object.defineProperty(window, name, { value: shelf() });
  let chance = 20260514;
  Math.random = () => { chance = (Math.imul(chance, 1103515245) + 12345) >>> 0; return (chance >>> 4) / 2 ** 28; };

  // A clock that is moved on by hand: an hour passes in a moment. It begins in the middle of a minute.
  const clock = performance.now.bind(performance), start = new Date(2026, 4, 14, 10, 20, 30).getTime(), timers = new Map();
  let time = 0, count = 0;
  const plan = (run, wait, every, given) => {
    timers.set(++count, { run, at: time + Math.max(1, +wait || 0), every: every && Math.max(1, +wait || 0), given });
    return count;
  };
  window.setTimeout = (run, wait, ...given) => plan(run, wait, false, given);
  window.setInterval = (run, wait, ...given) => plan(run, wait, true, given);
  let begun = 0, frame = 0, asked = false;       // when the start was pressed; the number of a frame in its loop; it asked for the next one
  window.requestAnimationFrame = run => {
    const number = frame + 1;
    asked = true;
    return plan(() => {
      // A loop that waits for its next step and forgets to go on stops within the first frames.
      const before = begun && number < 4 && String(run).includes("requestAnimationFrame") ? look() : "";
      [frame, asked] = [number, false];
      try { run(time); } finally { frame = 0; }
      if (before && !asked && look() === before)
        wrong(`Everything stands still after the first step, because ${run.name || "the loop"}() returned without asking for the next frame. `
              + "Before such a return it has to call requestAnimationFrame again.");
    }, 16, false, []);
  };
  window.clearTimeout = window.clearInterval = window.cancelAnimationFrame = id => { timers.delete(id); };
  performance.now = () => time;
  window.Date = new Proxy(Date, {
    construct: (Real, given) => given.length ? new Real(...given) : new Real(start + time),
    apply: Real => new Real(start + time).toString(),
    get: (Real, key) => key === "now" ? () => start + time : Reflect.get(Real, key),
  });
  const pass = async (span, most = 400) => {
    const end = time + span, from = clock();
    alive();
    while (clock() - from < most) {
      let next = null;
      for (const [id, timer] of timers) if (timer.at <= end && (!next || timer.at < timers.get(next).at)) next = id;
      if (!next) break;
      const timer = timers.get(next);
      time = Math.max(time, timer.at);
      if (timer.every) timer.at = time + timer.every;
      else timers.delete(next);
      try {
        if (typeof timer.run === "function") timer.run(...timer.given);
        else (0, eval)(timer.run);
      } catch (error) { thrown(error); }
      for (let i = 0; i < 4; i++) await null;      // what waited for it goes on
    }
    time = Math.max(time, Math.min(end, time + span));
  };

  // What can be seen, and what can be used. Words on a canvas are only pixels, so they are noted when they are drawn.
  const written = new Map(), pen = CanvasRenderingContext2D.prototype;
  for (const name of ["fillText", "strokeText"]) {
    const real = pen[name];
    pen[name] = function (text, ...more) {
      const some = written.get(this.canvas) || [];
      if (some.at(-1) !== String(text)) written.set(this.canvas, [...some, String(text)].slice(-60));
      return real.call(this, text, ...more);
    };
  }
  for (const name of ["clearRect", "fillRect"]) {
    const real = pen[name];
    pen[name] = function (x, y, wide, high) {
      const { a, b, c, d } = this.getTransform();
      if (Math.abs(wide * high * (a * d - b * c)) >= 0.9 * this.canvas.width * this.canvas.height) written.delete(this.canvas);
      return real.call(this, x, y, wide, high);
    };
  }
  const width = Object.getOwnPropertyDescriptor(HTMLCanvasElement.prototype, "width");
  Object.defineProperty(HTMLCanvasElement.prototype, "width", { ...width, set(value) { written.delete(this); width.set.call(this, value); } });
  const seen = thing => thing.getClientRects().length > 0 && getComputedStyle(thing).visibility !== "hidden";
  const buttons = () => [...document.querySelectorAll("button, input[type=button], input[type=submit], input[type=checkbox], input[type=radio], [role=button], [onclick], td, .cell, .card")]
    .filter(thing => seen(thing) && !thing.disabled);
  const label = thing => (thing.innerText || thing.value || "").trim();
  const pictures = () => [...document.querySelectorAll("canvas")].filter(seen);
  const drawn = canvas => { try { return canvas.toDataURL(); } catch { return ""; } };
  const words = () => {
    // Without the labels of buttons, so that a “7” there is no result.
    const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT), some = [];
    while (walk.nextNode()) {
      const holder = walk.currentNode.parentElement;
      if (holder && !holder.closest("button, script, style") && seen(holder)) some.push(walk.currentNode.data);
    }
    return [...some, ...[...document.querySelectorAll("input, textarea, output")].filter(seen).map(field => field.value), ...pictures().flatMap(canvas => written.get(canvas) || []), message]
      .join(" ").replace(/\s+/g, " ").trim();
  };
  const look = () => document.body.innerHTML + words() + pictures().map(drawn).join();
  const short = text => { let sum = 7; for (let i = 0; i < text.length; i++) sum = Math.imul(sum ^ text.charCodeAt(i), 0x5bd1e995) + (sum >>> 13) | 0; return sum >>> 0; };
  let told = false, changed = false;
  const strange = below => {
    const odd = /\bNaN\b|\bundefined\b|\[object \w+\]|\bInfinity\b|-\d+:-?\d|\d:-\d/.exec(words()) || below && /(?<![\w.)] ?)-\d+/.exec(words());
    if (!odd || told) return;
    told = true;
    wrong(`The page shows “${words().slice(Math.max(0, odd.index - 20), odd.index + 20).trim()}” to the user.${odd[0].includes("-") ? " What counts down must stop at zero." : ""}`);
  };

  // Whatever is done, somebody would notice whether anything comes of it.
  const effect = async act => {
    const before = look();
    message = "";
    await act();
    changed ||= look() !== before;
  };
  const press = thing => effect(async () => {
    const box = thing.getBoundingClientRect(), at = { bubbles: true, cancelable: true, view: window, clientX: box.x + box.width / 2, clientY: box.y + box.height / 2 };
    for (const kind of ["pointerdown", "mousedown", "pointerup", "mouseup"]) thing.dispatchEvent(new (kind[0] === "p" ? PointerEvent : MouseEvent)(kind, at));
    if (thing instanceof HTMLElement && !(thing instanceof HTMLCanvasElement)) thing.click();
    else thing.dispatchEvent(new MouseEvent("click", at));
    await pass(120);
  });
  const KEYS = { Enter: 13, " ": 32, ArrowRight: 39, ArrowDown: 40, ArrowLeft: 37, ArrowUp: 38, d: 68, s: 83, a: 65, w: 87, Escape: 27, 7: 55, e: 69 };
  const type = key => effect(async () => {
    const code = { " ": "Space" }[key] || (key.length > 1 ? key : /\d/.test(key) ? `Digit${key}` : `Key${key.toUpperCase()}`);
    const about = { key, code, keyCode: KEYS[key], which: KEYS[key], bubbles: true, cancelable: true }, holder = document.activeElement || document.body;
    // It is held for a moment, as fingers do: a paddle moves only as long as its key is down.
    holder.dispatchEvent(new KeyboardEvent("keydown", about));
    await pass(100);
    holder.dispatchEvent(new KeyboardEvent("keyup", about));
    await pass(20);
  });
  const fill = () => {
    for (const field of document.querySelectorAll("input, textarea, select")) {
      if (!seen(field) || field.readOnly || field.disabled || ["button", "submit", "checkbox", "radio", "file", "range", "color"].includes(field.type)) continue;
      if (field.tagName === "SELECT") field.selectedIndex = field.options.length - 1;
      else field.value = { number: field.min > 3 ? field.min : "3", date: "2026-01-31", time: "10:30", month: "2026-01", email: "a@example.org", url: "http://example.org" }[field.type] || "Test 3";
      for (const kind of ["input", "change"]) field.dispatchEvent(new Event(kind, { bubbles: true }));
    }
  };

  // The buttons of a calculator have to calculate.
  const calculate = async () => {
    const named = names => buttons().find(thing => names.split(" ").includes(label(thing)));
    const NAMES = { "*": "× * x X ·", "/": "÷ / ∕ :", "-": "− - –", ".": ". ,", C: "C AC CE Clear Borrar Limpiar" };
    let before = "";
    for (const [keys, result] of [["7+5=", "12"], ["8*9=", "72"], ["C", ""], ["12-30=", "-18"], ["C", ""], ["84/4=", "21"], ["C", ""],
      ["1.5+2=", "3.5"], ["C", ""], ["6*7=", "42"]]) {
      const some = [...keys].map(name => named(NAMES[name] || name));
      if (some.some(thing => !thing)) { if (result && !found.sums) return; continue; }
      const empty = words();
      for (const thing of some) await press(thing);
      const shows = words().replaceAll("−", "-").replace(/(\d),(\d)/g, "$1.$2"), typed = some.map(label).join(" ");
      if (result && !new RegExp(`(^|[^\\d.-])${result.replace(".", "\\.")}0*([^\\d.]|\\.0*(?!\\d)|$)`).test(shows)) {
        wrong(`After the buttons ${before}${typed} the page shows “${words().slice(-60)}”, but the result is ${result}.`);
        return;
      }
      if (!result && words() === empty) {
        wrong(`The button ${typed} changes nothing: after ${before.replace(/ and then $/, "")} the page still shows “${words().slice(-60)}”.`);
        return;
      }
      if (result) found.sums = (found.sums || 0) + 1;
      before = `${typed} and then `;
    }
  };

  const OVER = /game over|you (?:lose|lost|win|won)|perdiste|has perdido|ganaste|has ganado|fin del juego|(?:juego|partida) terminad[oa]/i;
  const BEGIN = /start|begin|play|\bgo\b|new|again|inici|empe|comen|comien|jug|nuev|otra vez|arranc|▶/i;
  const beginner = () => buttons().find(thing => BEGIN.test(label(thing)));
  // Starts what the page is about: with its button, or else as people try it.
  const begin = async () => {
    begun ||= time + 1;
    if (beginner()) return press(beginner());
    for (const way of [() => type("Enter"), () => type(" "), () => pictures()[0] && press(pictures()[0])]) {
      const before = look();
      await way();
      if (look() !== before || again) return;
    }
  };

  const play = async () => {
    await pass(300);
    const blank = () => !words() && !document.querySelector("svg, img, input, button") && pictures().every(canvas => {
      const empty = document.createElement("canvas");
      [empty.width, empty.height] = [canvas.width, canvas.height];
      return drawn(canvas) === drawn(empty);
    });
    const below = !/-\d/.test(words());
    strange();
    if (document.characterSet !== "UTF-8" && /[^\x00-\x7f]/.test(words())) wrong('Letters with accents are shown wrongly. The head of the page needs <meta charset="utf-8">.');
    found.buttons = buttons().filter(thing => !["TD", "DIV"].includes(thing.tagName)).length;
    const usable = buttons().length + document.querySelectorAll("input, textarea, canvas").length;
    const written = field => seen(field) && !field.readOnly && /^(?:text|number|search|textarea)/.test(field.type);
    found.fields = [...document.querySelectorAll("input, textarea")].filter(written).length;
    await calculate();
    for (let round = 0; round < 2; round++) {
      const first = beginner() || buttons()[0], lost = OVER.test(words());
      begun ||= time + 1;
      if (first) await press(first);
      else await type("Enter");
      if (!lost && !round && OVER.test(words())) wrong("The game is over in the moment in which it begins.");
      await effect(() => pass(round ? 2e3 : 90 * 60e3, round ? 400 : 2500));       // long enough for a countdown to come to its end
      strange(below);
      await effect(fill);
      for (const thing of buttons().slice(0, 24)) if (thing.isConnected) await press(thing);
      for (const key of Object.keys(KEYS)) await type(key);
      for (const canvas of pictures()) await press(canvas);
      await pass(60e3, 500);
      strange();
    }
    if (found.errors.length) return;
    if (blank()) wrong("The page shows nothing at all.");
    else if (usable && !changed) wrong("Nothing on the page changes, whatever is pressed, typed or clicked.");
  };

  const ARROWS = ["ArrowUp", "ArrowLeft", "ArrowDown", "ArrowRight"];
  // The same moments in the worlds “still” and “keys”. trial.py compares them: what a key does shows itself only in the difference.
  const watch = async () => {
    await pass(300);
    found.says = /\barrow keys?\b|\barrows\b|\bflechas\b/i.test(words());
    await begin();
    const from = time;
    found.looks = [short(look())];
    for (const key of [...ARROWS, ...ARROWS, ...ARROWS, "a", "d", "w", "s", " ", "Enter", "7", "e"]) {
      if (world === "keys") await type(key);
      else await pass(120);
      await pass(180);
      found.looks.push(short(look()));
      if (!("over" in found) && (again || OVER.test(words()))) found.over = time - from;
    }
  };

  // Every time on the page, in seconds: 25:00, 1:02:03, 25 : 00.
  const times = () => [...words().matchAll(/(?<![\d:.])(\d{1,2}) ?: ?(\d\d)(?: ?: ?(\d\d))?(?![\d:])/g)].map(([, a, b, c]) => c ? +a * 3600 + +b * 60 + +c : +a * 60 + +b);
  const tick = async first => {
    const one = times();
    await pass(10e3);
    const two = times(), run = one.length === two.length ? [...one.keys()].filter(i => one[i] !== two[i] && two[i] && (one[i] > 14 || two[i] - one[i] < 60)) : [];
    if (!run.length) return;
    const off = run.find(i => Math.abs(Math.abs(two[i] - one[i]) - 10) > 1.5), told = seconds => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
    if (off !== undefined) return wrong(`The time does not run like that of a clock: within 10 seconds it goes from ${told(one[off])} to ${told(two[off])}.`);
    found.seen.push("clock");
    const named = form => buttons().find(thing => form.test(label(thing)));
    const stop = named(/pause|stop|pausa|deten|parar|⏸/i), name = stop && label(stop);
    if (stop) {
      await press(stop);
      const held = times();
      await pass(5e3);
      if (run.every(i => times()[i] !== held[i])) return wrong(`“${name}” does not stop the time.`);
    }
    const back = named(/reset|restablec|reinici|restart/i), called = back && label(back);
    if (back) {
      await press(back);
      await pass(3e3);
      const last = times();
      if (first.length === last.length && last.length && run.every(i => Math.abs(last[i] - first[i]) > 5)) wrong(`“${called}” does not bring the time back to the beginning.`);
    }
  };
  const finish = async () => {
    if (!OVER.test(words())) await pass(90 * 60e3, 800);
    if (again || found.over <= 600 || !OVER.test(words())) return;          // trial.py says it when a game is over at once
    await begin();
    await pass(100);
    if (!again && OVER.test(words())) wrong(`The game cannot be started again: “${OVER.exec(words())[0]}” stays, whatever is pressed. The start has to set everything back.`);
    else found.seen.push("over");
  };

  // The last of all that listen to this event, so the page has done its own part by then.
  document.addEventListener("readystatechange", () => document.readyState === "complete" && addEventListener("load", async () => {
    try {
      if (world === "all") await play();
      else {
        const first = times();
        await watch();
        if (world === "still" && !found.errors.length) { await tick(first); await finish(); }
      }
    } catch (error) { found.stopped = String(error?.stack || error); }
    console.info(`the trial has found ${JSON.stringify(found)}`);
  }));
})();
