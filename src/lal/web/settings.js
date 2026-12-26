// The settings: a list of subjects at the side, one line for each thing. The last ones are the reference and what LAL is made of. Everything counts at once.
const SettingsView = { part: "models" };
const line = (title, end, more = "") => `<div class="line"><span>${title}${more && `<small>${more}</small>`}</span>${end}</div>`, value = text => `<span class="value">${text}</span>`;
const choose = (name, all, now) => `<div class="seg" role="group" aria-label="${name}">${all.map(a => `<button data-do="choose" data-with="${name}:${a}" aria-pressed="${a === now}">${a}</button>`).join("")}</div>`;
const size = gb => gb < 1 ? `${Math.round(gb * 1000)} MB` : `${gb.toFixed(1)} GB`;
const COMMANDS = [["lal", "open the window"], ["lal ask WORDS", "ask one question, or start a chat without WORDS"], ["lal models", "list your models"], ["lal search WORDS", "search Hugging Face"], ["lal get NAME", "download a model"], ["lal use NAME", "choose the model to use"],
  ["lal remove NAME", "remove a model"], ["lal tests", "list your tests"], ["lal bench NAME", "test models"], ["lal air", "open Air"], ["lal air install", "install or update Air"], ["lal air link", "add Air to the desktop"], ["lal link", "add LAL to the desktop"], ["lal doctor", "check the installation"]];
const SUBJECTS = {
  models: ["Models", s => line("Memory for models", `<input type="range" id="share" min="30" max="80" step="5" value="${s.share}" aria-label="Memory for models" style="--at:${(s.share - 30) * 2}%"><output id="share-of" class="value" style="width:120px;text-align:right">${share(here(), s.share)}</output>`, "The rest stays free for your other programs.") +
    line("Context length", choose("length", LENGTHS.map(l => `${l}k`), `${s.length}k`), "How much of a chat the model remembers, in tokens. Longer needs more memory.") + line("Unload model after", choose("rest", ["5 minutes", "1 hour", "Always"].map(r => r === "Always" ? "Never" : r), s.rest === "Always" ? "Never" : s.rest), "A loaded model answers faster, but keeps its memory.") +
    line("Engine", Door.engine ? value(`Ollama ${safe(Door.engine)}`) : Engine.button(), Door.engine ? "" : safe(Door.trouble)) + line("Processor", value(safe(here().chip ?? "")))],
  chat: ["Chat", s => `<label class="stack" style="gap:8px;margin-top:6px"><b>Custom instructions</b><textarea class="field" id="rules" rows="6" placeholder="For example: Answer in short sentences, and in the language in which I write.">${safe(s.rules)}</textarea></label>` +
    line("Thinking", choose("think", ["Off", "On"], s.think ? "On" : "Off"), "Better for hard questions, but slower. Not every model supports it.") + line("Setup", '<button class="btn small" data-do="first">Run again</button>')],
  look: ["Appearance", s => line("Theme", choose("dark", ["Light", "Dark"], Dark.on() ? "Dark" : "Light")) + line("Font", `<div class="letters" role="group" aria-label="Font">${["Funnel", "Bricolage", "Host", "Familjen"].map(l => `<button data-do="choose" data-with="letters:${l}" data-letters="${l}" aria-pressed="${l === s.letters}">${l}</button>`).join("")}</div>`) +
    line("Desktop shortcut", Door.link ? '<span class="tag">added</span>' : '<button class="btn small" data-do="link-lal">Add</button>')],
  privacy: ["Privacy", () => `<table class="sheet-of" style="white-space:normal"><thead><tr><th>Data</th><th class="left">Sent to</th><th class="left">When</th></tr></thead><tbody>${[["Chats, tests, results, settings", "", ""], ["Your search words", "Hugging Face, Ollama", "you search for a model"], ["The model’s name", "Ollama or Hugging Face", "you download a model"], ["What you say, and your screen", "Anthropic", "Air uses Claude"]].map(([a, b, c]) =>
    `<tr><td>${a}</td><td class="left">${b || '<span class="tag">nowhere</span>'}</td><td class="left">${c}</td></tr>`).join("")}</tbody></table>` + line("Usage statistics", value("never collected"))],
  storage: ["Storage", () => line("Models", value(size(mine().reduce((sum, m) => sum + m.size, 0))), `${mine().length} in Ollama’s folder`) + line("Free on this disk", value(`${here().free} GB`)) + line("Conversations", `<button class="btn small" data-do="clear" ${Door.talks.length ? "" : "disabled"}>Delete all</button>`, `${Door.talks.length} on this computer`) +
    line("LAL’s folder", "", `<span class="path">${safe(Door.home)}</span>`)],
  reference: ["Reference", () => `<h2 style="margin-top:0">Commands</h2><div class="words-of">${COMMANDS.map(([a, b]) => `<span><button class="cmd" data-do="${/[A-Z]/.test(a) || a === "lal" ? "terminal" : "type"}" data-with="${a}">${a}</button></span><span>${b}</span>`).join("")}</div>
    <h2>Keys</h2><div class="tight">${[["New chat", "Ctrl N"], ["Terminal", "Ctrl `"], ["Settings", "Ctrl ,"], ["Send, new line", "Enter, Shift Enter"], ["Stop, close", "Esc"]].map(([a, b]) => line(a, `<span class="path">${b}</span>`)).join("")}</div>
    <h2>Test rules</h2><div class="tight">${[["36", "The answer contains this."], ["siete y media | 7:30", "The answer contains one of these."], ["without: as an AI", "The answer does not contain this."], ["at most 40 words", "The answer is not longer."]].map(([a, b]) => line(`<span class="path">${a}</span>`, value(b))).join("")}</div>
    <h2>How it is calculated</h2>${[["Memory needed", "The file, the context, and 0.6 GB for the engine. More than the memory you allow for models is too big, more than three quarters of it is tight."], ["Passed", "Each test runs three times. It passes with two of three."],
      ["True value, 95 %", "The range the real pass rate most likely lies in (Wilson interval). More tests make it narrower."], ["p", "How likely such a difference is by chance. Below 0.05, LAL calls it a real difference (sign test)."], ["Tokens per second", "The median of the last five answers on this computer."]].map(([a, b]) => line(a, "", b)).join("")}`],
  about: ["About", () => line("LAL", value(Door.version)) + line("Air", value(Door.air.here || "not installed")) + "<h2>Built with</h2>" + [["Ollama", "runs the models", "MIT"], ["Hugging Face", "where most models come from", ""], ["Funnel, Bricolage, Host, Familjen, Instrument, Reddit, Geist, Martian", "fonts", "OFL 1.1"]].map(([a, b, c]) => line(a, value(c), b)).join("")]
};
const share = (pc, percent) => `${(pc.room * percent / 100).toFixed(1)} of ${pc.room} GB`;
SettingsView.draw = root => {
  const [title, inside] = SUBJECTS[SettingsView.part];
  root.innerHTML = `<div class="settings-page"><nav class="side" aria-label="Settings">${Object.entries(SUBJECTS).map(([id, [n]]) => `<button data-do="settings" data-with="${id}" aria-current="${id === SettingsView.part}">${n}</button>`).join("")}<small>LAL ${Door.version}</small></nav>
    <div class="inside"><h1>${title}</h1>${inside(Door.settings)}</div></div>`;
  const slide = $("#share", root), rules = $("#rules", root), side = $(".side", root), on = $("[aria-current=true]", side);
  side.scrollLeft = on.offsetLeft - (side.clientWidth - on.offsetWidth) / 2;                       // in a narrow window the subjects are one line that scrolls
  if (slide) {
    slide.oninput = () => { here().share = slide.value / 100; slide.style.setProperty("--at", (slide.value - 30) * 2 + "%"); $("#share-of").textContent = share(here(), +slide.value) };
    slide.onchange = () => set("share", +slide.value);
  }
  if (rules) rules.onchange = () => set("rules", rules.value.trim()).then(() => news("Saved. Used from the next answer on."));
};
const letters = name => { document.documentElement.dataset.letters = name; document.fonts.ready.then(() => Move.mark(true)) };
Object.assign(DO, {
  settings(part) { SettingsView.part = part || SettingsView.part; DO.open("settings") },
  choose(which, button) {
    const [name, what] = which.split(":");
    if (name === "dark") { if ((what === "Dark") !== Dark.on()) DO.dark("", button) }
    else if (name === "think") set("think", what === "On");
    else if (name === "length") set("length", parseInt(what));
    else set(name, what === "Never" ? "Always" : what);
    if (name === "letters") letters(what);
    for (const b of button.parentElement.children) b.setAttribute("aria-pressed", b === button);
  },
  engine: tell(async () => { if (Door.ollama) news("Starting Ollama …"); const said = await ask("engine"); await load(); App.fresh(); return said }),
  "link-lal": tell(async () => { const said = await ask("link", "lal"); await load(); App.draw(); return said }),
  clear() { sure("Delete all conversations?", `${Door.talks.length} conversations. They cannot be brought back.`, "Delete all", tell(async () => { const said = await ask("clear"); DO.new(); await load(); App.draw(); return said })) }
});
