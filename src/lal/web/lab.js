// The lab measures: the owner's own tests, and the models on them, side by side. One model is looked at in all charts at once; the others stay in grey, so nothing
// has to be read from a legend. Every result says how sure it is.
const Lab = { at: "compare", look: "", kind: "", pick: null };
const still = draw => { const all = $("#view"), top = all.scrollTop; draw(); all.scrollTop = top };            // draws again without losing the place
const PASS = ["var(--p0)", "var(--p1)", "var(--p2)", "var(--p3)"], nameOf = id => model(id)?.name ?? id;
Lab.draw = root => {
  root.innerHTML = `<div class="page"><h1 class="unseen">Lab</h1><div class="tabs">${[["tests", "Tests", Door.tests.length], ["compare", "Compare", Door.scores.length], ["teach", "Train", ""]].map(([id, n, c]) =>
    `<button data-do="lab" data-with="${id}" aria-pressed="${id === Lab.at}">${n} <small>${c}</small></button>`).join("")}<span class="grow"></span><span id="tools" class="row"></span></div><div id="bench" class="stack" style="gap:26px"></div></div>`;
  Lab[Lab.at]($("#bench", root), $("#tools", root));
};
// ---- charts: small helpers for lines, marks and what the pointer says
const tip = { over(text, event) {
  const box = $(".lal").getBoundingClientRect();
  let one = $(".tip");
  if (!one) { $(".lal").insertAdjacentHTML("beforeend", '<div class="tip" role="tooltip"></div>'); one = $(".tip") }
  one.textContent = text;
  one.style.left = Math.min(event.clientX - box.left + 14, box.width - one.offsetWidth - 8) + "px";
  one.style.top = Math.max(8, event.clientY - box.top - one.offsetHeight - 12) + "px";
}, out: () => $(".tip")?.remove() };
document.addEventListener("pointermove", e => { const on = e.target.closest?.("[data-tip]"); if (on) tip.over(on.dataset.tip, e); else if (!e.target.closest?.(".hovers")) tip.out() });
document.addEventListener("focusin", e => { const on = e.target.closest?.("[data-tip]"); if (on && on.matches(":focus-visible")) { const b = on.getBoundingClientRect(); tip.over(on.dataset.tip, { clientX: b.right, clientY: b.top }) } else tip.out() });
/** An empty chart in real pixels: sides [top, right, bottom, left], the scales, and grid lines with their figures. */
function plot(place, { x, y, xs, ys, sides = [12, 14, 26, 34], xName = "", yName = "", show = v => v, showY = v => v }) {
  const W = place.clientWidth, H = place.clientHeight, [t, r, b, l] = sides, X = v => l + (v - x[0]) / (x[1] - x[0]) * (W - l - r), Y = v => H - b - (v - y[0]) / (y[1] - y[0]) * (H - t - b);
  const back = ys.map(v => `<path class="${v === y[0] ? "base" : "grid"}" d="M${l} ${Y(v)}H${W - r}"/><text x="${l - 8}" y="${Y(v) + 4}" text-anchor="end">${showY(v)}</text>`).join("") +
    xs.map(v => `<text x="${X(v)}" y="${H - b + 17}" text-anchor="middle">${show(v)}</text>`).join("") + (xName && `<text x="${W - r}" y="${H - b - 6}" text-anchor="end">${xName}</text>`) + (yName && `<text x="0" y="12">${yName}</text>`);
  return { W, H, X, Y, l, r, t, b, back, draw(inside) { place.innerHTML = `<svg viewBox="0 0 ${W} ${H}">${back}${inside}</svg>` } };
}
const path = list => "M" + list.map(p => p.map(v => v.toFixed(1)).join(" ")).join("L");
// ---- tests
const short = (text, n = 74) => { const one = text.replace(/\s+/g, " ").trim(); return one.length > n ? one.slice(0, n - 1) + "…" : one };
/** The form for a new or a changed test. What a good answer must have is plain text, one condition on each line. */
Lab.form = t => `<form class="test-form stack" data-instead="${t.id ?? ""}"><div class="row"><label class="grow"><small>Question</small><textarea class="field" name="ask" rows="2" required>${safe(t.ask)}</textarea></label></div>
  <div class="row" style="align-items:start"><label class="grow"><small>The answer must contain (one rule per line)</small><textarea class="field" name="must" rows="4" required placeholder="36&#10;siete y media | 7:30&#10;without: as an AI&#10;at most 40 words">${safe(t.must)}</textarea></label>
  <label style="width:150px"><small>Kind</small><input class="field" name="kind" list="all-kinds" value="${safe(t.kind)}" maxlength="24"><datalist id="all-kinds">${kinds().map(k => `<option>${safe(k)}</option>`).join("")}</datalist></label></div>
  <div class="row"><button class="btn small main">Save test</button><button type="button" class="quiet" data-do="no-test">Cancel</button>${t.id ? `<span class="grow"></span><button type="button" class="quiet" data-do="untest" data-with="${t.id}">Delete</button>` : ""}</div></form>`;
Lab.fill = form => $("[name=must]", form)?.focus({ preventScroll: true });
Lab.tests = (place, tools) => {
  tools.innerHTML = '<button class="btn small" data-do="add-test">Add</button><button class="btn small main" data-do="lab" data-with="compare">Compare models</button>';
  const seen = Door.scores.filter(s => s.cells.some(c => c !== null));
  place.innerHTML = `<div id="new-test"></div><div class="chips">${kinds().map(k => `<button class="chip" data-do="kind" data-with="${safe(k)}" aria-pressed="${Lab.kind === k}">${safe(k)} ${Door.tests.filter(t => t.kind === k).length}</button>`).join("")}</div>
    ${Door.tests.length ? "" : '<p class="none">No tests yet.</p>'}<div class="scroll" ${Door.tests.length ? "" : "hidden"}><table class="sheet-of"><thead><tr><th class="left">Question</th><th class="left">Kind</th><th class="left">Must contain</th>${seen.map(s => `<th class="name" title="${safe(nameOf(s.id))}">${safe(nameOf(s.id))}</th>`).join("")}</tr></thead><tbody>${Door.tests.map((t, i) =>
      Lab.kind && t.kind !== Lab.kind ? "" : `<tr><td class="wide"><button data-do="edit-test" data-with="${t.id}" title="${safe(t.ask)}"><span class="two">${safe(short(t.ask, 220))}</span></button></td><td class="left">${safe(t.kind)}</td><td class="left" title="${safe(t.must)}">${safe(short(t.must.replace(/\n/g, " · "), 40))}</td>${seen.map(({ cells: { [i]: c } }) =>
        `<td>${c === null ? "–" : `<button class="score" data-do="answers" data-with="${t.id}"><i style="background:${PASS[c]}"></i>${c} of 3</button>`}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
};
// ---- compare
/** Which models run, and the button. While they run: how far they are. */
Lab.choice = () => {
  const job = Jobs.of("bench"), able = mine().filter(m => !m.broken);
  Lab.pick ??= new Set([Door.using].filter(id => able.some(m => m.id === id)));
  return job ? `<section class="part"><header><h2>Running</h2><small id="so-far"></small></header><div class="meter"><i></i></div>
      <div class="live"><div class="live-now"><small id="live-of">Loading …</small><p class="two" id="live-ask"></p><div class="live-says" id="live-says"><p class="thought"></p><p class="wrote"></p></div></div><ol class="ran" id="ran" aria-label="Finished answers"></ol></div></section>`
    : `<section class="part"><header><h2>Models to test</h2><small>${Door.tests.length} tests, 3 runs each</small></header><div class="chips" role="group" aria-label="Models to test">${able.map(m =>
      `<button class="chip" data-do="pick-model" data-with="${safe(m.id)}" aria-pressed="${Lab.pick.has(m.id)}">${safe(m.name)}</button>`).join("") || "<p>No models yet.</p>"}</div></section>`;
};
/** How far the run is. The bar stays the same one, so that it glides. */
Lab.far = job => {
  $("#choice .meter i").style.width = (job.all ? job.done / job.all * 100 : 0) + "%";
  $("#so-far").textContent = `${Math.floor(job.done)} of ${job.all || "…"} answers`;
  if (job.live) Lab.live(job.live);
};
/** The answer that is being written, letter by letter, and beside it those that are finished. */
Lab.live = now => {
  const says = $("#live-says"), fresh = +says.dataset.n !== now.n || !says.dataset.n;
  if (fresh) {
    says.dataset.n = now.n; says.shown = 0; $(".wrote", says).textContent = "";
    $("#live-of").textContent = `${now.model} · ${now.kind} · run ${now.go} of ${now.goes}`;
    $("#live-ask").textContent = $("#live-ask").title = now.ask;
  }
  $(".thought", says).textContent = now.text ? "" : now.thought ? `Thinking … ${now.thought}` : "";
  says.text = now.text;
  if (!says.types) { says.types = true; Lab.write(says) }
  const list = $("#ran"), last = +(list.firstElementChild?.dataset.n ?? -1);
  for (const one of now.over.filter(o => o.n > last).reverse()) {
    list.insertAdjacentHTML("afterbegin", `<li data-n="${one.n}"><span class="tag ${one.good ? "" : "no"}">${one.good ? "passed" : "failed"}</span><div><b title="${safe(one.ask)}">${safe(short(one.ask, 90))}</b><p>${safe(short(one.text, 160)) || "no answer"}</p></div><small>${one.seconds.toFixed(1)} s</small></li>`);
    if (last >= 0) Move.go(list.firstElementChild, [{ opacity: 0, transform: "translateY(-10px)" }, {}], 320, SOFT);
    while (list.children.length > 6) list.lastElementChild.remove();
  }
};
/** What came since the last look is not put there at once but written, so that it flows. */
Lab.write = says => {
  if (!says.isConnected) return;
  const text = says.text ?? "", said = $(".wrote", says), down = says.scrollHeight - says.scrollTop - says.clientHeight < 30;
  if (says.shown > text.length) says.shown = 0;
  if (says.shown === text.length) return void (says.types = false);
  says.shown = calm ? text.length : says.shown + Math.ceil((text.length - says.shown) / 9);
  said.textContent = text.slice(0, says.shown);
  if (down) says.scrollTop = says.scrollHeight;
  requestAnimationFrame(() => Lab.write(says));
};
Lab.compare = (place, tools) => {
  const running = Jobs.of("bench"), list = Door.scores.map(s => ({ ...s, good: passed(s.id)[0], of: passed(s.id)[1] })).filter(s => s.of).sort((a, b) => b.good / b.of - a.good / a.of);
  tools.innerHTML = `<button class="btn small ${running ? "" : "main"}" data-do="bench">${running ? "Stop" : "Run"}</button>`;
  const choice = `<div id="choice">${Lab.choice()}</div>`;
  if (!list.length) {
    place.innerHTML = choice + `<p class="none">${running ? "" : "No results yet. Choose models and press Run. Your computer will be busy while it runs. You can stop at any time."}</p>`;
    return running && Lab.far(running);
  }
  const look = Lab.look = list.some(s => s.id === Lab.look) ? Lab.look : list[0].id, [first, second] = list, both = second ? first.cells.map((c, i) => [c, second.cells[i]]).filter(([a, b]) => a !== null && b !== null) : [];
  const up = both.filter(([a, b]) => a > 1 && b < 2).length, down = both.filter(([a, b]) => a < 2 && b > 1).length, p = chance(up, down), all = kinds();
  place.innerHTML = `${choice}<section class="part"><header><h2>Quality and speed</h2><small>${second ? `${safe(nameOf(first.id))} ${first.good} of ${first.of}, ${safe(nameOf(second.id))} ${second.good} of ${second.of}: <b style="color:var(--ink)">${p < .05 ? "a real difference" : "too close to call"}</b>, p = ${p.toFixed(2)}` : ""}</small></header>
      <div class="chart" id="field" style="--h:290px"></div></section>
    <section class="part"><header><h2>Every test</h2><small class="key"><span>runs passed, of 3</span>${PASS.map((c, i) => `<span><i style="--c:${c};border-radius:3px"></i>${i}</span>`).join("")}</small></header>
      <div class="grid-of"><span class="void"></span><div class="kinds">${all.map(k => `<span style="--n:${Door.tests.filter(t => t.kind === k).length}">${safe(k)}</span>`).join("")}</div><span class="void"></span>${list.map(({ id, good, cells }) =>
        `<span class="whose" title="${safe(nameOf(id))}">${safe(nameOf(id))}</span><div class="cells" role="img" aria-label="${all.map(k => `${safe(k)} ${passed(id, k).join(" of ")}`).join(", ")}">${all.map(k => `<span style="--n:${Door.tests.filter(t => t.kind === k).length}">${Door.tests.map((t, i) =>
          t.kind === k ? `<i style="--k:${(i / Door.tests.length).toFixed(2)};--c:${cells[i] === null ? "var(--rule)" : PASS[cells[i]]}" ${cells[i] === null ? "" : `data-do="answers" data-with="${t.id}"`} data-tip="${safe(short(t.ask, 90))}\n${cells[i] === null ? "not run" : `${cells[i]} of 3 passed`}"></i>` : "").join("")}</span>`).join("")}</div><b style="text-align:right">${good}</b>`).join("")}</div></section>
    <div class="columns"><section class="part"><header><h2>By kind</h2><small>% passed</small></header><div class="chart" id="by-kind" style="--h:${Math.max(120, all.length * 34 + 40)}px"></div></section>
      <section class="part"><header><h2>Seconds per answer</h2><small>box: middle 50 %, line: 10 to 90 %</small></header><div class="chart" id="seconds" style="--h:${Math.max(120, list.length * 40 + 40)}px"></div></section></div>
    <section class="part"><header><h2>All numbers</h2></header><div class="scroll"><table class="sheet-of"><thead><tr><th>Model</th><th>Passed</th><th>True value, 95 %</th><th>Tokens/s</th><th>First token</th><th>Tokens/answer</th><th>Cut off</th><th></th></tr></thead><tbody>${list.map(({ id, good, of, speed, first, tokens, cut }) => { const [lo, hi] = range(good, of), m = model(id);
      return `<tr aria-selected="${id === look}"><td><button data-do="look-at" data-with="${safe(id)}">${safe(nameOf(id))}</button></td><td>${good} of ${of}</td><td>${Math.round(lo * 100)} to ${Math.round(hi * 100)} %</td><td>${speed || "–"}</td><td>${first.toFixed(1)} s</td><td>${tokens}</td><td>${cut || "–"}</td><td>${
        id === Door.using ? '<span class="tag">in use</span>' : m?.have ? `<button class="quiet" data-do="use" data-with="${safe(id)}">Use</button>` : ""}<button class="quiet" data-do="forget" data-with="${safe(id)}">Delete</button></td></tr>` }).join("")}</tbody></table></div></section>`;
  if (running) Lab.far(running);
  Lab.charts(list, look);
};
Lab.charts = (list, look) => {
  const field = $("#field");
  if (!field) return;
  const most = Math.max(10, Math.ceil(Math.max(...list.map(s => s.speed)) / 10) * 10), f = plot(field, { x: [0, most + 5], y: [0, 100], xs: Array.from({ length: Math.floor(most / (most > 50 ? 20 : 10)) + 1 }, (_, i) => i * (most > 50 ? 20 : 10)), ys: [0, 20, 40, 60, 80, 100], sides: [30, 14, 26, 34], xName: "tokens a second", yName: "% passed" });
  const order = [...list].sort((a, b) => (a.id === look) - (b.id === look));
  // each name takes the first place beside its point where it covers neither a point nor another name, and never leaves the chart
  const full = list.map(({ good, of, speed }) => { const [lo, hi] = range(good, of); return [f.X(speed) - 8, f.Y(hi * 100), f.X(speed) + 8, f.Y(lo * 100)] }), names = {}, long = f.W < 500 ? 18 : 28;
  full.push([0, 0, 62, 18], [f.W - f.r - 104, f.H - f.b - 20, f.W - f.r, f.H - f.b]);                          // what the scales are called
  for (const { id, good, of, speed } of [...order].reverse()) {
    const x = f.X(speed), y = f.Y(good / of * 100), w = short(nameOf(id), long).length * 7;
    for (const [dx, dy] of [4, 21, -13, 38, -30, 55, -47].flatMap(dy => [[13, dy], [-13, dy]])) {
      const l = dx < 0 ? x + dx - w : x + dx, box = [l, y + dy - 12, l + w, y + dy + 4];
      if (l < f.l || l + w > f.W || y + dy < 14 || y + dy > f.H - f.b) continue;
      names[id] = [x + dx, y + dy, dx < 0];
      if (!full.some(b => b[0] < box[2] && box[0] < b[2] && b[1] < box[3] && box[1] < b[3])) { full.push(box); break }
    }
  }
  f.draw(order.map(({ id, good, of, speed }) => { const [lo, hi] = range(good, of), on = id === look, c = on ? "var(--green-deep)" : "var(--mute)", x = f.X(speed), y = f.Y(good / of * 100), [tx, ty, end] = names[id] ?? [x + 13, y + 4];
    return `<path d="M${x} ${f.Y(lo * 100)}V${f.Y(hi * 100)}M${x - 5} ${f.Y(lo * 100)}h10M${x - 5} ${f.Y(hi * 100)}h10" stroke="${c}" stroke-width="2" stroke-linecap="round" opacity=".55"/><circle cx="${x}" cy="${y}" r="${on ? 8 : 6}" fill="${c}" stroke="var(--paper)" stroke-width="2"/>
      <text x="${tx}" y="${ty}" text-anchor="${end ? "end" : "start"}" class="${on ? "strong" : ""}">${safe(short(nameOf(id), long))}</text>
      <rect x="${x - 16}" y="${f.Y(hi * 100) - 4}" width="32" height="${f.Y(lo * 100) - f.Y(hi * 100) + 8}" fill="transparent" style="cursor:pointer" data-do="look-at" data-with="${id}" data-tip="${safe(nameOf(id))}\n${good} of ${of} passed\nTrue value ${Math.round(lo * 100)} to ${Math.round(hi * 100)} %\n${speed} tokens a second"/>` }).join(""));
  const all = kinds(), k = plot($("#by-kind"), { x: [0, 100], y: [0, all.length], xs: [0, 25, 50, 75, 100], ys: [], sides: [4, 16, 26, 74] });
  k.draw(all.map((kind, i) => { const y = k.Y(all.length - i - .5), each = list.map(({ id }) => [id, ...passed(id, kind)]).filter(e => e[2]);
    return `<text x="0" y="${y + 4}">${safe(kind)}</text><path class="grid" d="M${k.l} ${y}H${k.W - k.r}"/>${each.sort((a, b) => (a[0] === look) - (b[0] === look)).map(([id, g, n]) =>
      `<circle cx="${k.X(g / n * 100)}" cy="${y}" r="${id === look ? 7 : 5}" fill="${id === look ? "var(--green-deep)" : "var(--mute)"}" stroke="var(--paper)" stroke-width="2" data-tip="${safe(nameOf(id))}, ${safe(kind)}\n${g} of ${n}"/>`).join("")}` }).join(""));
  const top = Math.max(...list.map(s => s.seconds[4]), 1), tick = [.5, 1, 2, 5, 10, 20, 30, 60, 120, 300].find(v => top / v <= 5) ?? 600, marks = Array.from({ length: Math.ceil(top / tick) + 1 }, (_, i) => i * tick);
  const s = plot($("#seconds"), { x: [0, marks.at(-1) * 1.04], y: [0, list.length], xs: marks, ys: [], sides: [4, 16, 26, 118] });
  s.draw(marks.map(v => `<path class="grid" d="M${s.X(v)} ${s.t}V${s.H - s.b}"/>`).join("") + list.map(({ id, seconds: q }, i) => { const y = s.Y(list.length - i - .5), on = id === look, c = on ? "var(--green-deep)" : "var(--mute)";
    return `<text x="0" y="${y + 4}" class="${on ? "strong" : ""}">${safe(short(nameOf(id), 17))}</text><path d="M${s.X(q[0])} ${y}H${s.X(q[4])}" stroke="${c}" stroke-width="2" stroke-linecap="round"/><rect x="${s.X(q[1])}" y="${y - 8}" width="${s.X(q[3]) - s.X(q[1])}" height="16" rx="4" fill="${c}"/>
      <path d="M${s.X(q[2])} ${y - 8}v16" stroke="var(--paper)" stroke-width="2.5"/><rect x="${s.X(q[0])}" y="${y - 14}" width="${s.X(q[4]) - s.X(q[0])}" height="28" fill="transparent" data-tip="${safe(nameOf(id))}\nHalf of the answers within ${q[2]} s\nMiddle half ${q[1]} to ${q[3]} s\nSlowest tenth over ${q[4]} s"/>` }).join(""));
};
// ---- train
Lab.teach = (place, tools) => {
  tools.innerHTML = "";
  place.innerHTML = '<section class="part"><header><h2>Coming later</h2></header><p>Training is not in LAL 1.0. It needs a strong graphics card and a tool called Unsloth. The tests you write now will show whether a trained model got better.</p></section>';
};
Jobs.show.lab = ended => {
  if (App.place !== "lab" || Lab.at !== "compare") return;
  const job = Jobs.of("bench");
  if (ended) still(App.draw); else if (job && $("#so-far")) Lab.far(job);
};
let sized;
addEventListener("resize", () => { clearTimeout(sized); sized = setTimeout(() => { if (App.place === "lab" && Lab.at === "compare") App.draw() }, 150) });
document.addEventListener("submit", async e => {
  const form = e.target.closest(".test-form");
  if (!form) return;
  e.preventDefault();
  const { ask: { value: q }, must: { value: must }, kind: { value: kind } } = form.elements;
  try {
    const said = await ask("test", { ask: q, must, kind, instead: form.dataset.instead });
    await load();
    form.remove();
    if (App.place === "lab") App.draw();
    news(said);
  } catch (error) { news(error.message) }
});
Object.assign(DO, {
  lab(at) { Lab.at = at || Lab.at; DO.open("lab") },
  kind(k) { Lab.kind = Lab.kind === k ? "" : k; App.draw() },
  "look-at"(id) { Lab.look = id; still(App.draw) },
  "pick-model"(id) { if (!Lab.pick.delete(id)) Lab.pick.add(id); $("#choice").innerHTML = Lab.choice() },
  "add-test"() { if ($("#new-test .test-form[data-instead='']")) return $(".test-form").remove(); if (Lab.at !== "tests" || App.place !== "lab") DO.lab("tests"); $("#new-test").innerHTML = Lab.form({ kind: Lab.kind || "Own", ask: "", must: "" }); $("#new-test textarea").focus() },
  "edit-test"(id) { $("#new-test").innerHTML = Lab.form(Door.tests.find(t => t.id === id)); $("#view").scrollTop = 0; $("#new-test textarea").focus() },
  "no-test"(_, button) { button.closest(".test-form").remove() },
  untest(id) { sure("Delete this test?", `“${short(Door.tests.find(t => t.id === id).ask, 90)}” and its results. This cannot be undone.`, "Delete", tell(async () => { await ask("untest", id); await load(); still(App.draw); return "Test deleted." })) },
  /** What the models said, to see for yourself whether the test is fair. */
  answers: tell(async id => {
    const t = Door.tests.find(t => t.id === id), all = await ask("answers", id);
    over(`<h2>${safe(t.ask)}</h2><p class="must">${safe(t.must).replace(/\n/g, "<br>")}</p>${all.map(a => `<h3>${safe(nameOf(a.model))}</h3><div class="answers">${a.goes.map(([good, text]) => `<div><span class="tag ${good ? "" : "no"}">${good ? "passed" : "failed"}</span><p>${safe(text) || "<small>no answer</small>"}</p></div>`).join("")}</div>`).join("")}`);
  }),
  bench: tell(async () => {
    if (Jobs.of("bench")) { await ask("cancel", "bench"); return "Stopped. Finished tests are saved." }
    Lab.choice();
    if (!Lab.pick.size) return "Choose at least one model.";
    await Jobs.start("bench", [...Lab.pick], { id: "bench", kind: "bench" });
    if (App.place !== "lab" || Lab.at !== "compare") DO.lab("compare"); else App.draw();
  }),
  "bench-one"(id) { Lab.pick = new Set([id]); Lab.look = id; DO.bench() },
  forget(id) { sure("Delete these results?", `All results of ${nameOf(id)}. You can run the tests again.`, "Delete", tell(async () => { await ask("forget", id); await load(); still(App.draw); return "Results deleted." })) }
});
