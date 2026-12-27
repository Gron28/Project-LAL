// Uses LAL's window the way a person does, in an unseen browser and with the pretend LAL: everything is pressed there and back, the mouse goes over
// everything, and every place is watched frame by frame while a test and a download run. Pictures do not show a button that has no way back, or a page
// that trembles; this does.
//
//     python test/lal/window/pack.py page.html && node test/lal/window/walk.mjs page.html BROWSER [walk|hover|steady|all] [width height]
//
// BROWSER: the program of Edge, Chrome or Chromium. It gets an empty folder of its own. Ends with 1 when something is wrong.
// The three parts do not need each other and can run at the same time.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [page, browser, part = "all", width = 1360, height = 900] = process.argv.slice(2), folder = mkdtempSync(join(tmpdir(), "lal-walk-")), nap = ms => new Promise(next => setTimeout(next, ms));
const child = spawn(browser, ["--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + folder, "--no-first-run", "--mute-audio", `--window-size=${width},${height}`, "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
const port = await new Promise(found => { let said = ""; child.stderr.on("data", part => { said += part; const m = said.match(/ws:\/\/[^:]+:(\d+)/); if (m) found(m[1]) }) });
let tab;
while (!(tab = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === "page"))) await nap(100);
const line = new WebSocket(tab.webSocketDebuggerUrl), waits = {}, wrong = [];
await new Promise(open => line.onopen = open);
line.onmessage = event => { const m = JSON.parse(event.data); if (m.id) waits[m.id](m.result ?? m); else if (m.method === "Runtime.exceptionThrown") wrong.push("ERROR " + m.params.exceptionDetails.exception?.description) };
let count = 0;
const go = (method, params = {}) => new Promise(done => { waits[++count] = done; line.send(JSON.stringify({ id: count, method, params })) });
const run = async code => (await go("Runtime.evaluate", { expression: code, awaitPromise: true, returnByValue: true })).result?.value;
await go("Runtime.enable");
await go("Page.enable");
await go("Emulation.setDeviceMetricsOverride", { width: +width, height: +height, deviceScaleFactor: 1, mobile: false });
await go("Page.navigate", { url: pathToFileURL(resolve(page)).href });
await nap(1200);
const say = console.log;

// ---- everything is pressed there and back
const walk = async ({ go, run, nap, shot }) => {
  const bad = [], ok = [];
  const at = async s => JSON.parse(await run(`(() => { const b = typeof ${JSON.stringify(s)} === "string" && document.querySelector(${JSON.stringify(s)}); if (!b) return "null"; b.scrollIntoView({ block: "nearest" }); const r = b.getBoundingClientRect(), x = r.x + r.width / 2, y = r.y + r.height / 2, h = document.elementFromPoint(x, y); return JSON.stringify({ x, y, hit: !!h && (b === h || b.contains(h) || h.contains(b)), over: h?.className?.toString().slice(0, 30) }) })()`));
  const press = async (s, ms = 350) => { const p = await at(s); if (!p) { bad.push("MISSING " + s); return false } if (!p.hit) bad.push("COVERED " + s + " by " + p.over); for (const type of ["mouseMoved", "mousePressed", "mouseReleased"]) await go("Input.dispatchMouseEvent", { type, x: p.x, y: p.y, button: "left", buttons: type === "mousePressed" ? 1 : 0, clickCount: 1 }); await nap(ms); return true };
  const key = async (k, code = 0, ms = 300) => { for (const type of ["keyDown", "keyUp"]) await go("Input.dispatchKeyEvent", { type, key: k, code: k, windowsVirtualKeyCode: code }); await nap(ms) };
  const is = async (what, name) => { const v = await run(what); (v ? ok : bad).push((v ? "" : "NOT ") + name) };
  const has = s => `!!document.querySelector(${JSON.stringify(s)})`, no = s => `!document.querySelector(${JSON.stringify(s)})`;
  await run(`document.querySelector(".over") && DO.close()`); await nap(300);
  // top
  const dark = `"dark" in document.documentElement.dataset`;
  await press(".icon.dark", 900); await is(dark, "dark on"); await press(".icon.dark", 900); await is(`!(${dark})`, "dark off again");
  await press('.icon[data-do="terminal"]'); await is(has(".term"), "terminal opens"); await press('.icon[data-do="terminal"]'); await is(no(".term"), "terminal closes with the same button");
  await press('.icon[data-do="terminal"]'); await key("Escape", 27); await is(no(".term"), "terminal closes with Esc");
  for (const p of ["models", "lab", "air", "chat"]) { await press(`.places [data-with=${p}]`); await is(`App.place === "${p}" && document.querySelector(".places [aria-current=page]").dataset.with === "${p}"`, "place " + p) }
  await press(".icon.settings"); await is(`App.place === "settings"`, "settings open"); await press(".icon.settings"); await is(`App.place !== "settings"`, "settings close with the same button"); await run(`DO.open("settings")`); await nap(300); await key("Escape", 27); await is(`App.place !== "settings"`, "settings close with Esc");
  // chat
  await run(`DO.open("chat")`); await nap(300);
  for (const s of ["[data-do=pick]", ".talk .more"]) { await press(s); await is(has(".sheet"), s + " opens"); await press(s); await is(no(".sheet"), s + " closes with the same button"); await press(s); await key("Escape", 27); await is(no(".sheet"), s + " closes with Esc"); await press(s); await press(".said"); await is(no(".sheet"), s + " closes with a press outside"); await run(`shut()`) }
  await press("[data-do=think]"); await is(`document.querySelector("[data-do=think]").getAttribute("aria-pressed") === "true"`, "thinking on"); await press("[data-do=think]"); await is(`document.querySelector("[data-do=think]").getAttribute("aria-pressed") === "false"`, "thinking off again");
  await press(".talk [data-do=talk]"); await is(has(".talk [aria-current=true]"), "a conversation opens"); await press("[data-do=new]"); await is(no(".talk [aria-current=true]"), "new conversation"); 
  await press(".talk .more"); await run(`shut()`);
  // models
  await run(`DO.open("models")`); await nap(900); for (const f of ["Vision", "Downloaded"]) { await press(`[data-do=only][data-with=${f}]`); const n = await run(`Models.shown.length`); await press(`[data-do=only][data-with=${f}]`); await is(`Models.shown.length > ${n} && !Models.only`, "filter " + f + " off again") }
  await press("[data-do=remove]"); await is(has(".over"), "remove asks first"); await key("Escape", 27); await is(no(".over"), "and Esc says no"); await is(`Door.models.find(m => m.id === Models.look).have`, "and nothing was removed");
  await press('#rows [data-with="qwen3:14b"]'); await press("[data-do=get]", 700); await is(has("[data-do=cancel]") , "a download can be stopped"); await press("[data-do=cancel]", 900); await is(has("[data-do=get]") + ` && !Jobs.of("qwen3:14b")`, "and started again");
  // lab
  await run(`DO.lab("tests")`); await nap(300); await press("[data-do=add-test]"); await is(has(".test-form"), "form opens"); await press("[data-do=no-test]"); await is(no(".test-form"), "form cancels"); await press("[data-do=add-test]"); await press("[data-do=add-test]"); await is(no(".test-form"), "Add closes its form again"); await run(`document.querySelector(".test-form")?.remove()`);
  await press("[data-do=edit-test]"); await key("Escape", 27); await is(no(".test-form"), "form closes with Esc"); await run(`document.querySelector(".test-form")?.remove()`);
  await press("[data-do=edit-test]"); const many = await run(`Door.tests.length`); await press("[data-do=untest]"); await is(`Door.tests.length === ${many}`, "deleting a test asks first"); await run(`document.querySelector(".over") && DO.close()`);
  await press("[data-do=answers]"); await is(has(".over"), "answers open"); await key("Escape", 27); await is(no(".over"), "answers close with Esc"); await press("[data-do=answers]"); await go("Input.dispatchMouseEvent", { type: "mousePressed", x: 80, y: 400, button: "left", buttons: 1, clickCount: 1 }); await go("Input.dispatchMouseEvent", { type: "mouseReleased", x: 80, y: 400, button: "left", clickCount: 1 }); await nap(300); await is(no(".over"), "answers close outside"); await run(`document.querySelector(".over") && DO.close()`);
  await press("[data-do=kind]"); await press("[data-do=kind]"); await is(`!Lab.kind`, "kind off again");
  await run(`DO.lab("compare")`); await nap(400); await press("[data-do=pick-model]"); await is(`Lab.pick.size === 2`, "a second model chosen"); await press("[data-do=pick-model]"); await is(`Lab.pick.size === 1`, "and not any more");
  await press("[data-do=bench]", 1500); await is(has(".live"), "tests run"); await press("[data-do=bench]", 1000); await is(no(".live") + ` && !!document.querySelector("[data-do=pick-model]")`, "tests stop");
  const scores = await run(`Door.scores.length`); await press("[data-do=forget]"); await is(`Door.scores.length === ${scores}`, "deleting results asks first"); await run(`document.querySelector(".over") && DO.close()`);
  // settings
  for (const id of ["models", "chat", "look"]) { await run(`DO.open("settings"); DO.settings("${id}")`); await nap(300); const all = JSON.parse(await run(`JSON.stringify([...new Set([...document.querySelectorAll("[data-do=choose]")].map(b => b.dataset.with.split(":")[0]))])`));
    for (const one of all) { const now = await run(`document.querySelector('[data-do=choose][data-with^="${one}:"][aria-pressed=true]')?.dataset.with`), other = await run(`document.querySelector('[data-do=choose][data-with^="${one}:"][aria-pressed=false]')?.dataset.with`); if (!now) bad.push("NO CHOICE SHOWN " + one); await press(`[data-with="${other}"]`, 600); await is(`document.querySelector('[data-with="${other}"]').getAttribute("aria-pressed") === "true"`, one + " to " + other); await press(`[data-with="${now}"]`, 600); await is(`document.querySelector('[data-with="${now}"]').getAttribute("aria-pressed") === "true"`, one + " back to " + now) } }
  await run(`DO.settings("storage")`); await nap(200); await press("[data-do=clear]"); await is(has(".over"), "delete all asks first"); await press(".over [data-do=close]"); await is(no(".over"), "and cancels");
  await run(`DO.settings("chat")`); await nap(200); await press("[data-do=first]", 1500); await is(has(".first"), "first start opens"); await key("Escape", 27); await is(no(".first"), "first start closes with Esc"); await run(`document.querySelector(".over") && DO.close()`);
  say(ok.length + " presses there and back"); wrong.push(...bad);
};
// ---- nothing moves because the mouse is over it
const hover = async ({ go, run, nap }) => {
  await run(`document.querySelector(".over") && DO.close(); window.spots = () => [...document.querySelectorAll(".lal :is(button, a, input, textarea, h2, p, small, td, th, b, span, i, canvas)")].filter(e => e.offsetParent && !e.closest(".mark, .live, .glow, .tip")).map(e => [e, e.offsetLeft, e.offsetTop, e.offsetWidth, e.offsetHeight]); 0`);
  for (const [name, what, wait] of [["chat", `DO.open("chat")`, 600], ["talk", `document.querySelector(".talk [data-do=talk]").click()`, 700], ["models", `DO.open("models")`, 3000], ["lab tests", `DO.lab("tests")`, 600], ["lab compare", `DO.lab("compare")`, 1500], ["air", `DO.open("air")`, 800], ["settings", `DO.open("settings"); DO.settings("look")`, 600], ["reference", `DO.settings("reference")`, 400]]) {
    await run(what); await nap(wait); await go("Input.dispatchMouseEvent", { type: "mouseMoved", x: 2, y: 2 }); await nap(250);
    const all = JSON.parse(await run(`JSON.stringify([...document.querySelectorAll(".lal button, .lal a, .lal .field, .lal [data-tip]")].filter(b => b.offsetParent || b.closest("svg")).map(b => { const r = b.getBoundingClientRect(); return [Math.round(r.x + Math.min(20, r.width / 2)), Math.round(r.y + r.height / 2), (b.dataset.do ?? b.tagName) + ":" + (b.dataset.with ?? "")] }).filter(p => p[1] > 72 && p[1] < 850).slice(0, 26))`));
    const moved = {}; for (const [x, y, who] of all) { await run(`window.was = spots()`); await go("Input.dispatchMouseEvent", { type: "mouseMoved", x, y }); await nap(60); const n = await run(`was.filter(([e, ...o]) => e.isConnected && [e.offsetLeft, e.offsetTop, e.offsetWidth, e.offsetHeight].some((v, i) => v !== o[i])).slice(0, 2).map(([e]) => (e.className?.toString() || e.tagName) + " " + (e.textContent ?? "").trim().slice(0, 16)).join(" / ")`); if (n) moved[who] = n }
    say(`${all.length} things under the mouse in ${name}`); if (Object.keys(moved).length) wrong.push(`${name}, under the mouse: ${JSON.stringify(moved)}`);
  }
};
// ---- nothing trembles, blinks or is drawn anew while something else runs
const steady = async ({ run, nap, mouse }) => {
  await run(`document.querySelector(".over") && DO.close(); window.watch = async ms => {
    const view = document.querySelector("#view"), out = { drawn: 0, what: {}, blank: 0, dim: 0, logo: 0, turns: 0, worst: 0, frames: 0 };
    const eye = new MutationObserver(all => { for (const m of all) if (m.addedNodes.length && [...m.addedNodes].some(n => n.nodeType === 1) && !m.target.closest?.(".live")) { out.drawn++; const k = m.target.id || m.target.className || m.target.tagName; out.what[k] = (out.what[k] || 0) + 1 } });
    eye.observe(view, { childList: true, subtree: true });
    const end = performance.now() + ms; let last, way = 0, then = performance.now();
    while (performance.now() < end) {
      const now = await new Promise(requestAnimationFrame), page = view.querySelector(".page, .inside, .settings-page, .chat") ?? view.firstElementChild; out.frames++;
      out.worst = Math.max(out.worst, Math.round(now - then)); then = now;
      if (!page) { out.blank++; continue }
      const o = +getComputedStyle(page).opacity; if (o < .05) out.blank++; else if (o < .95) out.dim++;
      const c = view.querySelector("#air-sign canvas"); if (c) { let full = false; if (c.width && c.clientWidth) { const d = c.getContext("2d").getImageData(c.width / 2 - 30, c.height / 2 - 20, 60, 40).data; for (let i = 3; i < d.length; i += 16) if (d[i]) { full = true; break } } if (!full) out.logo++ }
      const x = page.getBoundingClientRect().left, d = last === undefined ? 0 : Math.sign(Math.round((x - last) * 100)); if (d && way && d !== way) out.turns++; if (d) way = d; last = x;
    }
    eye.disconnect(); return JSON.stringify(out) }; 0`);
  const see = async (name, first) => { await run(first); for (const [when, ms] of [["entering", 1000], ["resting", 1200]]) { const o = JSON.parse(await run(`watch(${ms})`)); if (o.blank || o.logo || o.turns || when === "resting" && o.what.view) wrong.push(`${name}, ${when}: ${JSON.stringify(o)}`) } };
  await run(`DO.lab("compare"); DO.bench()`); await nap(300);
  await run(`(() => { const m = Door.models.find(m => !m.have); Jobs.start("get", m.id, { id: m.id, kind: "model" }) })()`);
  for (const p of ["models", "air", "settings", "chat", "lab"]) await see(p, `DO.open("${p}")`);
  await see("air, pressed again", `DO.open("air"); setTimeout(() => DO.open("air"), 500)`);
};

for (const [name, use] of Object.entries({ walk, hover, steady })) if (part === "all" || part === name) await use({ go, run, nap });
say(wrong.length ? wrong.join("\n") : "Nothing is wrong.");
line.close();
child.kill();
await nap(300);
try { rmSync(folder, { recursive: true, force: true }) } catch { /* the browser still holds a file; the system clears it */ }
process.exit(wrong.length ? 1 : 0);
