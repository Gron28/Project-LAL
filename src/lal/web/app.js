// The window: four places and the settings, the terminal, the first start. Every press goes through DO, see parts.js.
const App = { place: "chat", views: { chat: Chat, models: Models, lab: Lab, air: AirView, settings: SettingsView }, draw() { keep(() => App.views[App.place].draw($("#view"))) },
  /** After something has changed elsewhere. Whoever writes is left in peace: in the chat only what is around it is drawn, and another place when nobody writes there any more. */
  fresh() {
    if (App.place === "chat") { Chat.bar(); return Chat.names() }
    const field = document.activeElement?.closest("#view input:not([type=range]), #view textarea");
    if (!field && !$("#view form, #view .test-form")) return App.draw();
    if (App.place === "models") return Models.list();
    field?.addEventListener("blur", () => setTimeout(() => { if (!$("#view form, #view .test-form")) App.draw() }, 300), { once: true });
  } };
App.start = root => {
  root.innerHTML = `<header class="top"><button class="logo" data-do="new" aria-label="LAL, new chat">${LOGO_SVG}</button><nav class="places" aria-label="Places">${[["chat", "Chat"], ["models", "Models"], ["lab", "Lab"], ["air", "Air"]].map(([id, n]) =>
    `<button data-do="open" data-with="${id}">${n}</button>`).join("")}<span class="mark" aria-hidden="true"></span></nav><div class="tools"><button class="icon dark" data-do="dark"></button><button class="icon" data-do="terminal" aria-label="Terminal" aria-pressed="false" title="Terminal">${ICONS.terminal}</button>
    <button class="icon settings" data-do="settle" data-with="settings" aria-label="Settings" title="Settings">${ICONS.settings}</button></div></header><main class="view" id="view" tabindex="-1"></main><p class="unseen" id="heard" role="status"></p>`;
  Dark.show();
  letters(Door.settings.letters);
  DO.open("chat");
  $("#words")?.focus();
};
/** Light unless the owner presses the button. It does not follow the computer. */
const Dark = {
  on: () => "dark" in document.documentElement.dataset,
  show() { const b = $(".icon.dark"); if (b) { b.innerHTML = Dark.on() ? ICONS.light : ICONS.dark; b.title = Dark.on() ? "Light" : "Dark"; b.setAttribute("aria-label", "Dark"); b.setAttribute("aria-pressed", Dark.on()) } },
  set(on) { document.documentElement.toggleAttribute("data-dark", on); colours(colours.pair); Dark.show() }
};
// ---- something in front of everything: a question, or more to read. What lies behind cannot be reached until it is gone
const cover = html => {
  uncover();
  const back = document.activeElement;
  $(".lal").insertAdjacentHTML("beforeend", html);
  const one = $(".over");
  one.back = back;
  for (const other of one.parentElement.children) if (other !== one && !other.matches(".news, #heard")) other.inert = true;
  one.onkeydown = e => {                                          // Tab goes round inside it
    const all = $$("button:not(:disabled)", one), [end, next] = e.shiftKey ? [all[0], all.at(-1)] : [all.at(-1), all[0]];
    if (e.key === "Tab" && document.activeElement === end) { e.preventDefault(); next.focus() }
  };
  return one;
};
const uncover = () => {
  const one = $(".over");
  if (!one) return;
  one.remove();
  $$(".lal > [inert]").forEach(other => other.inert = false);
  if (one.back?.isConnected) one.back.focus({ preventScroll: true });
};
const over = inside => {
  const one = cover(`<div class="over veil" role="dialog" aria-modal="true"><div class="card">${inside}<div class="row"><span class="grow"></span><button class="btn" data-do="close">Close</button></div></div></div>`);
  one.setAttribute("aria-label", $("h2", one).textContent);
  one.addEventListener("pointerdown", e => { if (e.target === one) DO.close() });
  $("[data-do=close]", one).focus({ preventScroll: true });
  return one;
};
/** Asks before something is gone. */
const sure = (title, text, yes, then) => {
  const one = over(`<h2>${safe(title)}</h2><p>${safe(text)}</p>`), row = $(".card > .row", one);
  row.innerHTML = `<span class="grow"></span><button class="btn" data-do="close">Cancel</button><button class="btn main">${safe(yes)}</button>`;
  row.lastElementChild.onclick = () => { DO.close(); then() };
  $("[data-do=close]", one).focus();
};
// ---- the terminal: the same list of things, as words
const Words = { log: "<b>lal help</b> lists the commands.\n" };
Object.assign(DO, {
  close() { uncover() },
  /** The other light opens like a circle out of the button. */
  dark(_, button) {
    const on = !Dark.on(), at = (button ?? $(".icon.dark")).getBoundingClientRect(), x = at.left + at.width / 2, y = at.top + at.height / 2, far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
    set("dark", on);
    if (!document.startViewTransition || calm) return Dark.set(on);
    document.startViewTransition(() => Dark.set(on)).ready.then(() => document.documentElement.animate({ clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${far}px at ${x}px ${y}px)`] },
      { duration: 360, easing: "cubic-bezier(.45, 0, .15, 1)", pseudoElement: "::view-transition-new(root)" })).catch(() => {});
  },
  open(place) {
    const new_ = place !== App.place || !$("#view").firstElementChild;       // who presses the place where they are gets no new entrance
    if (new_ && place === "settings") App.before = App.place;
    App.place = place;
    shut();
    $$(".places button, .icon.settings").forEach(b => b.dataset.with === place ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
    $("#view").scrollTop = 0;
    Move.mark();
    if (new_) Move.enter();
    App.draw();
  },
  /** The button of the settings opens them, and pressed again it goes back to where one was. */
  settle() { DO.open(App.place === "settings" ? App.before ?? "chat" : "settings") },
  terminal(words) {
    const old = $(".term"), button = $('.icon[data-do="terminal"]');
    if (old && !words) { button.setAttribute("aria-pressed", false); old.remove(); return button.focus({ preventScroll: true }) }
    button.setAttribute("aria-pressed", true);
    if (!old) $(".lal").insertAdjacentHTML("beforeend", `<section class="term" aria-label="Terminal"><pre>${Words.log}</pre><form><b aria-hidden="true">›</b><input aria-label="Command" autocomplete="off" spellcheck="false" placeholder="lal help">
      <button type="button" class="quiet" data-do="terminal">Close</button></form></section>`);
    const form = $(".term form"), input = $("input", form);
    form.onsubmit = e => { e.preventDefault(); if (input.value.trim()) DO.type(input.value); input.value = "" };
    if (words) input.value = words.replace(/ [A-Z]+$/, " ");
    input.focus({ preventScroll: true });
    $(".term pre").scrollTop = 1e6;
  },
  async type(text) {
    if (!$(".term")) DO.terminal();
    const show = () => { const out = $(".term pre"); if (out) { out.innerHTML = Words.log; out.scrollTop = out.scrollHeight } };
    Words.log += `\n<b>›</b> ${safe(text)}\n`; show();
    const said = await ask("words", text).catch(error => error.message);
    Words.log += safe(said) + "\n"; show();
    await load().catch(() => {});
    if (Door.jobs.some(j => j.state === "runs")) Jobs.watch();
    App.fresh();
  },
  /** The first start: what this computer is, the engine, one model that answers, and Air. */
  async first() {
    const pc = here(), facts = [["Processor", pc.chip], ["Memory", `${pc.room} GB`], ["Free on disk", `${pc.free} GB`], ["Memory for models", `${spare(pc).toFixed(1)} GB`]].filter(f => f[1]);
    const one = cover(`<div class="over first" role="dialog" aria-modal="true" aria-label="First start" tabindex="-1"><div class="start">${LOGO_SVG}<table class="facts"><tbody>${facts.map(([a, b], i) =>
      `<tr style="--i:${i}"><th scope="row">${a}</th><td>${safe(b)}</td></tr>`).join("")}</tbody></table><div class="step stack"></div></div></div>`);
    one.focus();
    await wait(calm ? 0 : 420 + facts.length * 90);
    if (one.isConnected) First.step("model");
  },
  "first-end": tell(async where => { await set("ready", true); uncover(); DO.open(where || "chat"); $("#words")?.focus() }),
  "first-engine": tell(async () => { const said = await ask("engine"); await load(); First.step(); return said }),
  "first-again": tell(async () => { await load(); First.step() }),
  "first-use": tell(async id => { await ask("use", id); Door.using = id; First.step("air") }),
  "first-on"() { First.step("air") },
  "first-get": tell(async id => { await Jobs.start("get", id, { id, kind: "model" }); First.step() }),
  "first-air": tell(async () => { await Jobs.start("air-install", "", { id: "air", kind: "air" }); First.step("air") })
});
const First = { at: "model",
  step(at) {
    const place = $(".over .step"), end = '<button class="quiet" data-do="first-end">Skip</button>';
    if (!place) return;
    First.at = at ?? First.at;
    const show = html => { if (place.dataset.html !== html) { place.dataset.html = html; place.innerHTML = html; Move.go(place, [{ opacity: 0, transform: "translateY(8px)" }, {}], 320); $(".btn, .choice, .quiet", place)?.focus({ preventScroll: true }) } };
    const runs = job => { if (!$("#first-far", place)) show(`<div class="meter"><i style="width:0"></i></div><small id="first-far"></small><div><button class="quiet" data-do="${First.at === "model" ? "first-on" : "first-end"}">Continue in the background</button></div>`); $(".meter i", place).style.width = (job.kind === "model" ? Jobs.part(job.id) : job.all ? job.done / job.all : 0) * 100 + "%"; $("#first-far").textContent = job.kind === "model" ? Models.far(model(job.id), job) : job.say };
    if (!Door.engine) return show(`<div><b>${Door.ollama ? "Ollama is not running" : "Install Ollama"}</b><br><small>${Door.ollama ? "LAL needs it to run models." : "LAL needs it to run models. It is free."}</small></div><div class="row"><button class="btn main" data-do="first-engine">${Door.ollama ? "Start Ollama" : "Download Ollama"}</button><button class="btn" data-do="first-again">Check again</button>${end}</div>`);
    if (First.at === "model") {
      const job = Door.jobs.find(j => j.kind === "model" && j.state === "runs"), able = mine().filter(m => !m.broken), fit = m => fits(m)[1] !== "no", best = able.filter(fit).sort((a, b) => (fits(a)[0] === "Tight") - (fits(b)[0] === "Tight") || (b.params ?? 0) - (a.params ?? 0) || b.size - a.size), comes = Door.models.filter(m => !m.have && fits(m)[0] === "Fits").at(-1) ?? Door.models.find(m => !m.have);
      if (job) return runs(job);
      const row = m => `<button class="choice" data-do="${m.have ? "first-use" : "first-get"}" data-with="${safe(m.id)}"><span><b>${safe(m.name)}</b><small>${m.have ? `${m.size} GB` : `Download ${m.size} GB`}${m.can.length ? ", " + m.can.join(", ").toLowerCase() : ""}</small></span><span class="tag ${fits(m)[1]}">${fits(m)[0]}</span></button>`;
      return show(`<div><b>${able.length ? "Choose a model" : "Download a model"}</b><br><small>${able.length ? "You can change it at any time." : "You need one to start. You can add more later."}</small></div><div class="stack choices">${(able.length ? best.length ? best : able : [comes]).map(row).join("")}</div><div>${end}</div>`);
    }
    const job = Jobs.of("air"), { here: is, new: comes } = Door.air;
    if (job) return runs(job);
    show(is === comes || !comes ? '<div class="row"><button class="btn main" data-do="first-end">Start</button><button class="btn air-btn" data-do="first-end" data-with="air">Open Air’s page</button></div>'
      : `<div><b>Air ${safe(comes)}</b><br><small>A voice assistant that can use your computer.${is ? ` You have version ${safe(is)}.` : ""}</small></div><div class="row"><button class="btn air-btn" data-do="first-air">${is ? "Update Air" : "Install Air"}</button><button class="btn" data-do="first-end">Later</button></div>`);
  }
};
Jobs.show.first = async ended => {
  if (!$(".first .step")) return;
  const bar = $(".first .meter i");
  if (ended && bar && Door.jobs.every(j => j.state !== "failed")) { bar.style.width = "100%"; await wait(calm ? 0 : 420) }              // it is seen to be full before the next step comes
  First.step(First.at === "model" && !Door.jobs.some(j => j.state === "runs") && Door.jobs.some(j => j.kind === "model" && j.state === "done") ? "air" : undefined);
};
addEventListener("keydown", e => {
  if (e.key === "Escape" && !shut(true)) {
    if ($(".over.veil") || $(".first") && Door.settings.ready) DO.close(); else if ($(".over")) return; else if ($(".term")) DO.terminal(); else if ($(".test-form")) $(".test-form").remove(); else if (App.place === "settings") DO.settle(); else if (Chat.busy) DO.stop();
  }
  if (!e.ctrlKey || e.altKey || e.shiftKey || $(".over")) return;
  const what = { n: () => DO.new(), ",": () => DO.settings() }[e.key] ?? (e.code === "Backquote" ? () => DO.terminal() : null);
  if (what) { e.preventDefault(); what() }
});
document.addEventListener("pointerdown", e => { if (!e.target.closest(".sheet, .pick, .more")) shut() });
