// Models. One row each, sorted by the memory they need. The line of the logo is the tray of this computer: as wide as the memory it can give. Green is the model,
// yellow the conversation, and what reaches past the end of the tray does not fit. So the weight can be seen before anything is downloaded.
const Models = { find: "", only: "", look: "", shown: [], found: null };       // found: {q, list, trouble} of the last search on Hugging Face
const LENGTHS = [4, 8, 16, 32, 64, 128], PAST = 1.5;
Models.draw = root => {
  const chosen = Models.look || Door.using;
  Models.look = model(chosen) ? chosen : Door.models[0]?.id ?? "";
  root.innerHTML = `<div class="page"><h1 class="unseen">Models</h1><div class="seek"><input class="field" type="search" id="find" aria-label="Search models" placeholder="Search models. Press Enter to search Hugging Face" value="${safe(Models.find)}">
      <div class="chips" role="group" aria-label="Show only">${["Vision", "Tools", "Thinking", "Downloaded"].map(f => `<button class="chip" data-do="only" data-with="${f}" aria-pressed="${f === Models.only}">${f}</button>`).join("")}</div></div>
    <div><div class="weigh" style="--room:${100 / PAST}%"><div class="weigh-head" aria-hidden="true"><span>Model</span><span class="ruler"><span class="room"><b>${spare(here()).toFixed(1)} GB</b> for models<i></i></span><span class="past">too big</span></span>
      <span class="need">Needs</span><span class="can">Tests</span><span class="speed">Tokens/s</span></div><i id="glow" aria-hidden="true"></i><div id="rows" role="group" aria-label="Models by the memory they need"></div></div><div id="further"></div></div>
    <div class="row" style="flex-wrap:wrap;justify-content:space-between;gap:10px 30px"><label class="length"><span>Context</span>
      <input type="range" id="length" min="0" max="${LENGTHS.length - 1}" step="1" value="${LENGTHS.indexOf(Door.settings.length)}"><output id="long"></output></label>
      <div class="key"><span><i style="--c:var(--green)"></i>model</span><span><i style="--c:var(--gold)"></i>context</span><span><i class="ring" style="--c:var(--faint)"></i>not downloaded</span></div></div>
    <div id="about"></div></div>`;
  $("#find", root).oninput = e => { Models.find = e.target.value; Models.list() };
  $("#find", root).onkeydown = e => { if (e.key === "Enter" && Models.find.trim()) DO.search() };
  $("#rows", root).onkeydown = e => { const row = walk(e, $$("#rows > button")); if (row) DO.see(row.dataset.with) };
  $("#length", root).oninput = e => { Door.settings.length = LENGTHS[e.target.value]; Models.long(); Models.about(); Models.names() };
  $("#length", root).onchange = () => set("length", Door.settings.length);
  Models.long();
  Models.list();
};
Models.long = () => {
  $("#long").textContent = `${Door.settings.length}k tokens, about ${Math.round(Door.settings.length * 1000 / 650 / 5) * 5 || 6} pages`;
  $("#length").style.setProperty("--at", LENGTHS.indexOf(Door.settings.length) / (LENGTHS.length - 1) * 100 + "%");
};
Models.list = () => keep(() => {
  const q = Models.find.toLowerCase().trim(), place = $("#rows");
  if (!place) return;
  const found = Models.found?.q === q ? Models.found.list : null, all = [...Door.models, ...(found ?? []).filter(f => !model(f.id))];
  Models.shown = all.filter(m => found?.includes(m) || (!q || `${m.name} ${m.id} ${m.maker ?? ""}`.toLowerCase().includes(q))).filter(m => (!Models.only || (Models.only === "Downloaded" ? m.have : m.can.includes(Models.only))))
    .sort((a, b) => a.size - b.size);
  if (Models.shown.length && !Models.shown.some(m => m.id === Models.look)) Models.look = Models.shown[0].id;
  const same = Models.shown.map(m => m.id + m.name).join() || "none" + q;
  // a filter makes the list shorter, not the page: what stands below stays where it is
  const box = place.closest(".weigh");
  if (q || Models.only) box.style.minHeight ||= box.offsetHeight + "px"; else box.style.minHeight = "";
  if (place.dataset.same === same) Models.names();                 // the same rows: they change where they are, so that a bar that filled up is not made anew
  else Move.sorted(place, c => c.dataset.with ?? "", () => {
    place.dataset.same = same;
    place.innerHTML = Models.shown.map((m, i) => `<button style="--i:${Math.min(i, 8)}" data-do="see" data-with="${safe(m.id)}" title="${safe(m.name)}"><span class="who"><span>${safe(m.name)}</span></span><span class="load"><i></i><i></i></span><span class="need"><small></small> <b></b></span>
      <span class="can"></span><span class="speed"></span></button>`).join("") || `<p class="none">${q || Models.only ? "No matches." : "No models yet."}</p>`;
    Models.names();
  });
  $("#further").innerHTML = !Door.engine ? `<p class="none">${safe(Door.trouble)} ${Engine.button()}</p>` : Models.found?.busy ? '<p class="none">Searching …</p>' : Models.found?.trouble && Models.found.q === q ? `<p class="none">${safe(Models.found.trouble)}</p>` : q && !found ? `<button class="quiet" data-do="search">Search Hugging Face for “${safe(Models.find.trim())}”</button>` :
    found ? `<p class="none">${found.length ? `${found.length} on Hugging Face${found.length > 9 ? ", the most downloaded ones" : ""}` : "No matches on Hugging Face."}</p>` : "";
  Models.about();
});
/** The owner's tests, one small column for each kind. */
Models.small = m => {
  const all = kinds().map(k => [k, ...passed(m.id, k)]).filter(k => k[2]);
  return all.length ? `<span title="${all.map(([k, g, n]) => `${safe(k)} ${g} of ${n}`).join(", ")}">${all.map(([, g, n]) => `<i style="--v:${g / n * 100}%"></i>`).join("")}</span>` : "–";
};
const listed = id => model(id) ?? Models.found?.list?.find(m => m.id === id);
/** What changes with the conversation, a download or a choice, and what a screen reader says about a row. */
Models.names = () => {
  const pc = here(), room = spare(pc), all = room * PAST;
  let chosen = null;
  for (const row of $$("#rows > button")) {
    if (!listed(row.dataset.with)) continue;
    const m = listed(row.dataset.with), need = needs(m), part = Jobs.part(m.id) || (Jobs.of(m.id) ? 0 : undefined), [word, tone] = fits(m, pc), using = m.id === Door.using, [size, talk] = $$(".load i", row), long = Math.max(0, need - m.size);
    const was = row.className, big = m.broken || need > room;
    if (row.dataset.seen && big && !was.includes("big")) Move.go($(".load", row), [{ translate: "0" }, { translate: "7px", offset: .18 }, { translate: "0" }], 520, SPRING);          // it strikes the end of the tray
    row.dataset.seen = 1;
    row.className = [m.broken || need > room ? "big" : "", !m.have || m.broken ? "not" : "", need > all ? "past-all" : ""].join(" ").trim();
    size.style.width = Math.min(1, m.size / all) * 100 + "%";
    talk.style.width = Math.max(0, Math.min(1 - m.size / all, long / all)) * 100 + "%";
    size.style.setProperty("--got", (part ?? (m.have && !m.broken ? 1 : 0)) * 100 + "%");
    $(".need small", row).textContent = m.broken ? "damaged" : tone === "mid" ? "tight" : "";
    if (!m.broken) Move.count($(".need b", row), need, v => v.toFixed(1) + " GB");
    const mark = $(".who em", row), says = part !== undefined ? Math.round(part * 100) + " %" : using ? "in use" : "";
    if (!says) mark?.remove(); else if (mark) mark.textContent = says; else $(".who", row).insertAdjacentHTML("beforeend", `<em>${says}</em>`);
    const can = Models.small(m), place = $(".can", row);
    if (place.of !== can) { place.of = can; place.innerHTML = can }
    $(".speed", row).textContent = m.speed ?? "–";
    row.setAttribute("aria-pressed", m.id === Models.look);
    row.tabIndex = m.id === Models.look ? 0 : -1;                  // Tab comes to the chosen one, the arrow keys go on from there
    if (m.id === Models.look) chosen = row;
    row.setAttribute("aria-label", `${m.name}, needs ${need.toFixed(1)} of ${room.toFixed(1)} GB, ${word}, ${using ? "in use" : m.broken ? "damaged" : m.have ? "downloaded" : "not downloaded"}`);
  }
  Models.glow(chosen);                                             // last, because it measures: in between, each row would be drawn half done
};
/** The light behind the chosen row slides to the next one, and the list goes along when that one is out of sight. */
Models.glow = row => {
  const glow = $("#glow"), fresh = !glow.style.height;
  glow.hidden = !row;
  if (!row) return void (glow.style.height = "");
  const list = $(".weigh"), top = row.offsetTop, high = row.offsetHeight, head = $(".weigh-head").offsetHeight;
  glow.style.transition = fresh ? "none" : "";
  glow.style.cssText += `top:${top}px;height:${high}px`;
  if (list.of !== Models.look) { list.of = Models.look; list.scrollTop = Math.max(Math.min(list.scrollTop, top - head), top + high - list.clientHeight) }
};
// ---- the chosen one
/** What it can do, by the owner's own tests. The short stroke is the model that answers now. */
Models.skills = m => {
  const now = Door.using !== m.id && scoreOf(Door.using) ? Door.using : "", all = kinds().filter(k => passed(m.id, k)[1]), rows = all.map((name, i) => {
    const [g, n] = passed(m.id, name), there = now ? passed(now, name) : [0, 0], y = 17 + i * 31, x = v => 92 + v * 238;
    return `<text class="strong" x="0" y="${y + 4}" style="font-weight:400">${safe(name)}</text><path class="grid" d="M92 ${y}H330"/>${there[1] ? `<path d="M${x(there[0] / there[1])} ${y - 8}v16" stroke="var(--ink)" stroke-width="2.5" stroke-linecap="round"/>` : ""}
      <circle data-dot="own${i}" cx="${x(g / n)}" cy="${y}" r="6" fill="var(--green-deep)" stroke="var(--paper)" stroke-width="2"/>
      <rect x="0" y="${y - 15}" width="336" height="30" fill="transparent" data-tip="${safe(name)}\n${g} of ${n} passed${there[1] ? `\n${safe(model(now)?.name ?? now)} ${there[0]} of ${there[1]}` : ""}"/>`;
  }).join("");
  return `<svg viewBox="0 0 336 ${all.length * 31 + 6}" role="img" aria-label="${all.map(k => `${safe(k)} ${passed(m.id, k).join(" of ")}`).join(", ")}">${rows}</svg>`;
};
Models.about = () => {
  const m = listed(Models.look), place = $("#about"), pc = here();
  if (!place) return;
  if (!m || !Models.shown.length) return void (place.innerHTML = "");
  const dots = Object.fromEntries($$("[data-dot]", place).map(d => [d.dataset.dot, d.getAttribute("cx")])), pace = $(".pace b", place)?.at ?? +$(".pace b", place)?.textContent, other = place.dataset.of && place.dataset.of !== m.id;
  const [word, tone] = fits(m, pc), using = m.id === Door.using, job = Jobs.of(m.id), part = Jobs.part(m.id) ?? 0, known = passed(m.id)[1];
  place.innerHTML = `<div class="about"><section class="part"><header><h2>${safe(m.name)}</h2><small><span class="tag ${tone}">${word}</span></small></header>
      <div class="row" id="act">${job ? `<div class="grow stack" style="gap:6px"><small id="got">${Models.far(m, job)}</small><div class="meter"><i id="got-bar" style="width:${part * 100}%"></i></div></div>
        <button class="btn small" data-do="cancel" data-with="${safe(m.id)}">Stop</button>` : m.broken ? `<button class="btn main" data-do="get" data-with="${safe(m.id)}">Download again</button><button class="btn" data-do="remove" data-with="${safe(m.id)}">Remove</button>`
        : m.have ? `${using ? '<button class="btn main" data-do="new">Chat</button>' : `<button class="btn main" data-do="use" data-with="${safe(m.id)}">Use</button>`}<button class="btn" data-do="remove" data-with="${safe(m.id)}">Remove</button>`
        : `<button class="btn main" data-do="get" data-with="${safe(m.id)}">Download, ${m.size} GB</button>${tone === "no" ? "<small>Too big for this computer.</small>" : ""}`}</div>${m.broken ? '<p class="why"><small>Some of its files are missing. Download it again or remove it.</small></p>' : ""}
      <table class="facts"><tbody>${[["Maker", m.maker], ["Parameters", m.params && `${m.params} billion`], ["Precision", m.bits], ["Longest context", m.longest && `${m.longest}k tokens`], ["Memory per 1,000 tokens", m.talk && `${Math.round(m.talk * 1.024)} MB`],
        ["Licence", m.licence], ["Size", `${m.size} GB`], ["Downloads last month", m.loads && m.loads.toLocaleString("en")]].filter(r => r[1]).map(([a, b]) => `<tr><th scope="row">${a}</th><td>${safe(b)}</td></tr>`).join("")}</tbody></table>
      ${m.have || m.can.length ? `<div class="able">${["Vision", "Tools", "Thinking"].map(c => `<span class="tag ${m.can.includes(c) ? "" : "no"}" ${m.can.includes(c) ? "" : 'style="font-weight:400;text-decoration:line-through"'}>${c}</span>`).join("")}</div>` : ""}</section>
    <section class="part"><header><h2>Test results</h2><small>${known ? `${passed(m.id)[0]} of ${known} passed` : ""}</small></header>${known ? `<div class="chart" style="--h:auto">${Models.skills(m)}</div>
      ${using || !scoreOf(Door.using) ? "" : `<div class="key"><span><i style="--c:var(--green-deep)"></i>${safe(m.name)}</span><span><i class="tick" style="--c:var(--ink)"></i>${safe(model(Door.using)?.name ?? "")}</span></div>`}` : `<p>${m.have && !m.broken ? "Not tested yet." : "Download it to test it."}</p>${m.have && !m.broken ? `<div class="row" style="margin-top:10px"><button class="btn small" data-do="bench-one" data-with="${safe(m.id)}">Test it</button></div>` : ""}`}</section>
    <section class="part"><header><h2>Speed</h2><small>${m.speed ? "measured here" : ""}</small></header>${m.speed ? `<div class="pace"><b>${m.speed}</b> <small>tokens per second</small></div>
      <p class="types" id="types" aria-hidden="true" style="margin-top:12px"></p>` : `<p>${m.have && !m.broken ? "Measured after its first longer answer." : "Measured once you use it."}</p>`}</section>${Inside.html(m)}</div>`;
  Inside.show(m);
  if (other) {                                                   // the values travel from the last model to this one, so the difference can be seen
    for (const d of $$("[data-dot]", place)) if (dots[d.dataset.dot]) Move.go(d, [{ cx: dots[d.dataset.dot] + "px" }, { cx: d.getAttribute("cx") + "px" }], 620, SPRING); else Move.go(d, [{ opacity: 0 }, {}], 300);
    const now = $(".pace b", place);
    if (now && pace) { now.at = pace; Move.count(now, m.speed, v => Math.round(v), 420) }
    for (const one of $$(".facts, .able, h2", place)) Move.go(one, [{ opacity: 0 }, {}], 260, "ease-out");
  }
  if (place.dataset.of !== m.id || !Models.typing) Models.type(m); else Models.type(m, true);
  place.dataset.of = m.id;
};
/** Writes at the pace of this model, so that the number can be felt. */
const PACE = `This is how fast it writes. Speed matters most for long answers and for code. For a short question, a slower but smarter model is often the better choice.`.split(" ");
Models.type = async (m, whole) => {
  const turn = Models.typing = {}, place = $("#types");
  if (!place || !m.speed) return;
  if (calm || whole) return void (place.textContent = PACE.join(" "), place.scrollTop = place.scrollHeight);
  const began = performance.now();
  while (Models.typing === turn && place.isConnected) {
    const n = Math.floor((performance.now() - began) / 1000 * m.speed * .75);                       // a word is about 1.3 tokens
    place.textContent = PACE.slice(0, n).join(" ");
    place.scrollTop = place.scrollHeight;
    if (n >= PACE.length) return;
    await wait(Math.max(16, 500 / m.speed));
  }
};
/** How far a download is, in words. */
Models.far = (m, job) => job.all > 5e7 ? `${(job.done / 1e9).toFixed(1)} of ${Math.max(job.all / 1e9, m.size).toFixed(1)} GB` : job.say === "success" || /verif|writ/.test(job.say) ? "Checking" : "Starting";
Jobs.show.models = ended => {
  if (App.place !== "models") return;
  if (ended) return Models.list();
  Models.names();
  const m = listed(Models.look), job = m && Jobs.of(m.id);
  if (job && $("#got")) { $("#got").textContent = Models.far(m, job); $("#got-bar").style.width = Jobs.part(m.id) * 100 + "%" }
};
Object.assign(DO, {
  only(what) { Models.only = Models.only === what ? "" : what; $$("[data-do=only]").forEach(b => b.setAttribute("aria-pressed", b.dataset.with === Models.only)); Models.list() },
  see(id) { Models.look = id; Models.names(); Models.about() },
  async search() {
    const q = Models.find.toLowerCase().trim(), mine = Models.found = { q, list: [], busy: true };
    Models.list();
    try { mine.list = await ask("search", Models.find.trim()) } catch (error) { mine.trouble = error.message }
    mine.busy = false;
    if (Models.found === mine && App.place === "models") Models.list();
  },
  use: tell(async id => {
    await ask("use", id);
    Door.using = id;
    if (App.place === "models") { Models.names(); Models.about() } else if (App.place === "lab") still(App.draw);
    Chat.bar();
    $("#words")?.focus({ preventScroll: true });
    return `${model(id)?.name ?? id} answers now.`;
  }),
  get: tell(async id => {
    const m = listed(id);
    if (Jobs.of(id)) return;
    if (m && !model(id)) { Wanted.push(m); Door.models.push(m) }
    await Jobs.start("get", id, { id, kind: "model" });
    Models.look = id;
    if (App.place === "models") { Models.names(); Models.about() }
  }),
  cancel: tell(async id => { await ask("cancel", id); return "Download stopped. It will continue from here next time." }),
  remove(id) {
    const m = model(id);
    sure(`Remove ${m.name}?`, `${m.size} GB will be freed. You can download it again later.`, "Remove", tell(async () => { await ask("remove", id); await load(); if (App.place === "models") Models.list(); return `${m.name} was removed.` }));
  }
});
