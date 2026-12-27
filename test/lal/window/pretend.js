// A pretend LAL for the drawing and for the tests of the window: it has the same names as src/lal/door.py, and answers with examples. Sizes and the memory that
// the models need are real; speeds, results and conversations are made up. `?new` in the address shows a computer on which nothing is set up yet.
const Pretend = (() => {
  const NEW = location.search.includes("new"), T = ["Vision", "Tools", "Thinking"];
  const m = (id, name, maker, size, params, talk, longest, licence, can, have, speed, more) => ({ id, name, maker, size, params, bits: "4 bit", talk, longest, licence, can, have: have && !NEW, broken: false, ...(speed ? { speed } : {}), ...more });
  const S = {
    version: "1.0", trouble: NEW ? "Ollama is not running. It runs the models for LAL." : "", engine: NEW ? "" : "0.32.5", ollama: true, home: "C:\\Users\\you\\AppData\\Local\\LAL", link: true, using: NEW ? "" : "qwen3.5:4b",
    models: [m("qwen3:0.6b", "Qwen 3 0.6B", "Alibaba", .5, .75, 112, 40, "Apache-2.0", ["Tools", "Thinking"], true, 117), m("phi4-mini", "Phi 4 Mini", "Microsoft", 2.5, 3.8, 128, 128, "MIT", ["Tools"], false),
      m("qwen3.5:4b", "Qwen 3.5 4B", "Alibaba", 3.4, 4.7, 32, 262, "Apache-2.0", T, true, 32), m("ministral-3:8b", "Ministral 3 8B", "Mistral", 6, 8.9, 136, 262, "Apache-2.0", ["Vision", "Tools"], true, 16),
      m("qwen3.5:9b", "Qwen 3.5 9B", "Alibaba", 6.6, 9.7, 32, 262, "Apache-2.0", T, true, 0, { broken: !NEW }), m("qwen3:14b", "Qwen 3 14B", "Alibaba", 9.3, 14.8, 160, 40, "Apache-2.0", ["Tools", "Thinking"], false)],
    settings: { using: "", dark: false, ready: !NEW, share: 60, length: 16, rest: "5 minutes", think: false, rules: "", letters: "Funnel" },
    talks: NEW ? [] : [["dinners", "Three dinners from my fridge"], ["loop", "Why does this loop stop early"], ["trip", "Packing list for the lake"]],
    tests: [["Writing", "Sum this up in one sentence: The library is closed from 3 to 14 August because the roof is being repaired.", "August\nroof\nat most 40 words"], ["Writing", "Decline this invitation politely, in at most 50 words: Dinner at Ana’s on Friday at eight.", "Ana\nFriday | dinner\nat most 50 words"],
      ["Writing", "Turn this into a list of three points, each beginning with a dash", "- \nbread\nbank\nplants"], ["Reading", "Invoice 114: paid on 3 May. Invoice 115: sent, no payment yet. Which one is unpaid?", "115\nat most 5 words"], ["Reading", "What does parking cost there?", "not in the text\nat most 12 words"],
      ["Reading", "Who wrote the second mail?", "Carla\nwithout: Luis"], ["Numbers", "What is 15 % of 240?", "36"], ["Numbers", "A dinner costs 186 and five people share it equally. How much does each one pay?", "37.2"], ["Numbers", "What is the average of 4, 8, 15, 16, 23 and 42?", "18"],
      ["Code", "What does this Python line print? print(sum(n for n in range(10) if n % 3 == 0))", "18"], ["Code", "This Python loop should print 1 to 5 but stops at 4", "range(1, 6) | range(1,6)"], ["Code", "What is the value of 'abcdef'[1:4] in Python?", "bcd\nwithout: abcd | bcde"],
      ["Spanish", "Translate into Spanish: The train leaves at half past seven.", "tren\nsiete y media | 7:30"], ["Spanish", "¿Cuál es el plural de «lápiz»?", "lápices\nat most 5 words"], ["Spanish", "Corregí los acentos y no cambies nada más", "café\nestá\nmás\nfrío"]]
      .map(([kind, ask, must], i) => ({ id: "t" + i, kind, ask, must })),
    scores: NEW ? [] : [["ministral-3:8b", [3, 3, 2, 3, 3, 3, 3, 2, 1, 1, 2, 3, 3, 3, 3], 16, 1.2, 187, [4, 8, 12, 19, 30], 0], ["qwen3.5:4b", [3, 2, 3, 3, 3, 1, 3, 3, 1, 3, 2, 3, 3, 1, 2], 32, .6, 241, [3, 5, 8, 13, 22], 0], ["qwen3:0.6b", [2, 1, 2, 3, 0, 1, 2, 0, 0, 0, 1, 1, 2, 0, 0], 117, .2, 128, [1, 1, 2, 3, 5], 2]]
      .map(([id, cells, speed, first, tokens, seconds, cut]) => ({ id, cells, speed, first, tokens, seconds, cut })),
    jobs: [], air: { here: NEW ? "" : "0.1.0", new: "1.0", link: false }, computers: { here: { name: "This computer", room: 16, share: .6, chip: "Intel Core Ultra 7", free: 212 } }
  };
  const TALKS = { dinners: [{ me: "Three dinners from what is in my fridge: eggs, spinach, half a pumpkin, rice, feta" }, { model: "qwen3.5:4b", tokens: 212, speed: 32, used: 640, first: .6, seconds: 7.2, text: "Here are three, each in about half an hour.\n\n1. **Pumpkin rice with feta.** Roast the pumpkin in cubes for 25 minutes, stir it into the rice, crumble the feta on top.\n2. **Spinach omelette.** Three eggs, a handful of spinach, a little feta. *Five minutes.*\n3. **Fried rice with egg.** Best with rice from the day before.\n\n| Dinner | Time | Uses up |\n|---|---|---|\n| Pumpkin rice | 35 min | pumpkin, feta |\n| Omelette | 5 min | spinach, eggs |\n| Fried rice | 10 min | rice, eggs |" }],
    loop: [{ me: "Why does this stop at 4? for i in range(1, 5): print(i)" }, { model: "qwen3.5:4b", tokens: 96, speed: 31, used: 310, first: .5, seconds: 3.4, thought: "range is half open, so the end is not included.", text: "`range(1, 5)` counts **up to but not including** 5. Write one more:\n\n```python\nfor i in range(1, 6):\n    print(i)\n```" }], trip: [{ me: "Packing list for a weekend at the lake" }, { model: "ministral-3:8b", tokens: 88, speed: 16, used: 260, first: 1.1, seconds: 6, text: "- Towel and swimwear\n- Sunscreen, hat\n- A warm layer for the evening\n- Torch, matches\n- Water, coffee, breakfast" }] };
  const ANSWER = "Both work, but they answer different questions.\n\n**A mean** is pulled by single large values. **A median** is not:\n\n```python\nfrom statistics import mean, median\nrents = [600, 650, 700, 5000]\nmean(rents), median(rents)   # 1737.5, 675\n```\n\nSo for rents, incomes and waiting times the median says more about what is usual.";
  const timers = {}, known = id => S.models.find(m => m.id === id) ?? found.find(m => m.id === id), tell = (id, now) => { S.jobs = [...S.jobs.filter(j => j.id !== id), now] };
  const found = [["hf.co/unsloth/Qwen3.5-2B-GGUF:Q4_K_M", "Qwen3.5-2B", "unsloth", 1.9, 412000], ["hf.co/unsloth/Ministral-3-3B-Instruct-GGUF:Q4_K_M", "Ministral-3-3B-Instruct", "unsloth", 2.1, 96000]].map(([id, name, maker, size, loads]) => ({ id, name, maker, size, loads, have: false, broken: false, can: [] }));
  function work(id, kind, all, ms, say, then) {
    const job = { id, kind, all, done: 0, say: say(0), state: "runs" };
    tell(id, job);
    timers[id] = setInterval(() => {
      job.done = Math.min(all, job.done + all / (ms / 120));
      job.say = say(job.done / all);
      if (job.done < all) return;
      clearInterval(timers[id]);
      then(job);
      job.state = "done";
    }, 120);
  }
  const stops = new Set(), writes = new Set(), closed = "This conversation cannot be opened.", DOES = {      // a conversation without an entry in TALKS is one whose file is damaged
    start: () => S, set: ({ name, value }) => { S.settings[name] = value; return "" }, use: id => { S.using = id; return `${id} answers from now on.` }, search: async q => { await wait(500); return found.filter(m => (m.name + m.maker).toLowerCase().includes(q.toLowerCase())) },
    get(id) { const m = known(id), all = m.size * 1e9; work(id, "model", all, 2600, () => "pulling", () => { m.have = true; m.broken = false; if (!S.models.includes(m)) S.models.push(m); S.using ||= id }); return "" },
    remove(id) { known(id).have = false; if (S.using === id) S.using = S.models.find(m => m.have)?.id ?? ""; return `${id} was removed.` }, engine() { S.engine = "0.32.5"; S.trouble = ""; return "Ollama runs." },
    jobs: () => S.jobs.map(j => ({ ...j })), cancel(id) { clearInterval(timers[id]); const j = S.jobs.find(j => j.id === id); if (j) j.state = "stopped"; return "" },
    talk(id) { if (!TALKS[id]) throw new Error(closed); return { id, name: S.talks.find(t => t[0] === id)[1], said: TALKS[id] } }, rename({ id, name }) { if (!TALKS[id]) throw new Error(closed); S.talks.find(t => t[0] === id)[1] = name; return "" }, drop(id) { S.talks = S.talks.filter(t => t[0] !== id); return "" },
    clear() { const n = S.talks.length; S.talks = []; return `${n} conversations deleted.` }, stop(id) { if (writes.has(id)) stops.add(id); return "" },
    test({ kind, ask, must, instead }) { const t = { id: "t" + Date.now(), kind, ask, must }, at = S.tests.findIndex(t => t.id === instead); if (at < 0) { S.tests.unshift(t); S.scores.forEach(s => s.cells.unshift(null)) } else S.tests[at] = t; return `Saved. ${S.tests.length} tests.` },
    untest(id) { const i = S.tests.findIndex(t => t.id === id); S.tests.splice(i, 1); S.scores.forEach(s => s.cells.splice(i, 1)); return "" },
    bench(ids) {
      const all = ids.length * S.tests.length * 3, over = [], says = ["The mean is pulled by single large values, the median is not. For rents, incomes and waiting times the median says more about what is usual.", "36", "Carla"];
      work("bench", "bench", all, 27000, () => "", j => { j.done = all });
      const job = S.jobs.find(j => j.id === "bench"), step = setInterval(() => {
        const n = Math.min(all - 1, Math.floor(job.done)), test = S.tests[Math.floor(n / 3) % S.tests.length], text = says[n % 3], was = job.live;
        if (was && was.n !== n) over.unshift({ n: was.n, model: was.model, ask: was.ask, text: was.whole, good: was.n % 4 !== 2, seconds: 1.4 }), over.splice(12);
        job.live = { n, model: known(ids[0]).name, kind: test.kind, ask: test.ask, go: n % 3 + 1, goes: 3, thought: "", whole: text, text: text.slice(0, Math.ceil(text.length * Math.min(1, (job.done - n) * 1.2))), over: [...over] };
        if (job.state !== "runs") clearInterval(step);
      }, 60);
      return "";
    },
    answers: id => S.scores.map(s => ({ model: s.id, goes: [0, 1, 2].map(i => [i < (s.cells[S.tests.findIndex(t => t.id === id)] ?? 0), "An example of an answer."]) })), forget(id) { S.scores = S.scores.filter(s => s.id !== id); return "" },
    async weights(id) {                                                 // as weights.py tells it, with made-up strengths
      const m = known(id), layers = m.params > 2 ? 32 : 28, block = m.params * 1e9 * .84 / layers / 16;
      const row = (part, n, x) => Array.from({ length: n }, (_, i) => [part, +(1 + .3 * Math.sin(x * .5 + i * 1.3) * Math.cos(i * .8 + x * .23) + (x === 0 || x > layers - 3 ? .5 : 0) + (part === "attention" ? .25 : 0)).toFixed(2)]);
      await wait(400);
      return { weights: m.params * 1e9, layers, block, rows: [["Vocabulary", row("vocabulary", 80, 5)], ...Array.from({ length: layers }, (_, x) => [`Layer ${x + 1}`, [...row("attention", 5, x), ...row("feed-forward", 11, x + 3)]]),
        ...(m.can.includes("Vision") ? Array.from({ length: 24 }, (_, x) => [`Vision layer ${x + 1}`, row("vision", 2, x + 9)]) : [])] };
    },
    air: () => "Air opens at the top of your screen.", "air-plan": async () => { await wait(300); return { version: "1.0", here: S.air.here, open: false, parts: [{ name: "Air", mb: 4, here: true, why: "The program and the air command." }, { name: "Voices", mb: 457, here: false, why: "One for English and one for Spanish." }, { name: "Speech recognition", mb: 670, here: !NEW, why: "Understands English and Spanish." }] } },
    "air-install"() { work("air", "air", 457, 2600, p => p < .8 ? "Downloading voices" : "Preparing screen access", j => { S.air = { here: "1.0", new: "1.0", link: S.air.link }; j.say = "Air 1.0 is installed." }); return "" }, link(which) { if (which === "air") S.air.link = true; return "It is on your desktop." },
    words: line => /^lal models/.test(line) ? S.models.filter(m => m.have).map(m => `${m.id.padEnd(18)}${m.size} GB`).join("\n") : /^lal help/.test(line) ? "lal                 open the window\nlal models          list your models\nlal get NAME        download a model" : `LAL does not know “${line.replace(/^lal ?/, "")}”. Try: lal help`
  };
  return { DOES, async *chat({ talk, text, again }) {
    const id = talk || "n" + Date.now(), name = S.talks.find(t => t[0] === id)?.[1] ?? text.split(/\s+/).slice(0, 7).join(" "), m = known(S.using);
    if (writes.has(id)) throw new Error("This conversation already has an answer in progress.");
    writes.add(id);
    try {
      if (!talk) { S.talks = [[id, name], ...S.talks]; TALKS[id] = [] }
      if (again) { if (!("me" in TALKS[id].at(-1))) TALKS[id].pop() } else TALKS[id].push({ me: text });
      await wait(Pretend.slow ?? 0);                               // how long it takes until LAL says anything
      const questions = TALKS[id].filter(s => "me" in s).length;
      yield { talk: id, name, model: m.id, left: Math.max(0, questions - S.settings.length * .75) };       // a question takes a thousand tokens here
      yield* write(id, m);
    } finally { writes.delete(id); stops.delete(id) }
  } };
  async function* write(id, m) {
    const one = { text: "", model: m.id };
    await wait(700);
    if (S.settings.think) for (const w of "They ask which one to use, so say when each one fits, with one small example.".split(/(?<= )/)) { await wait(30); yield { think: w }; one.thought = (one.thought ?? "") + w }
    if (Pretend.thinks) return yield { end: { model: m.id, tokens: 4000, cut: true } };                 // only thoughts, up to the limit: nothing is kept
    for (const w of ANSWER.split(/(?<=\s)/)) { if (stops.delete(id)) { one.stopped = true; break } await wait(28); one.text += w; yield { say: w } }
    Object.assign(one, one.stopped ? {} : { tokens: 118, speed: m.speed ?? 30, first: .7, used: 780, seconds: 4.4 });
    if (one.text) TALKS[id].push(one);
    const { text: _, thought: __, ...end } = one;
    yield { end };
  }
})();
const copy = what => what === undefined ? "" : JSON.parse(JSON.stringify(what));
async function ask(name, what = "") { await wait(20); if (!Pretend.DOES[name]) throw new Error(`LAL does not know “${name}”.`); return copy(await Pretend.DOES[name](what)) }
async function flow(name, what, on, signal) {
  if (name === "line") return;
  const pieces = Pretend[name](what), gone = new Promise((_, no) => signal?.addEventListener("abort", () => no(new Error("LAL has ended. Open it again."))));
  gone.catch(() => {});
  try { for (let next; !(next = await Promise.race([pieces.next(), gone])).done;) on(next.value) } finally { pieces.return() }
}
