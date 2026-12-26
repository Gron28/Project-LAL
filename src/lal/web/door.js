// What the window knows. LAL fills it (`start` in door.py), and it is asked for again whenever something has changed.
const Door = { version: "", trouble: "", models: [], using: "", talks: [], tests: [], scores: [], jobs: [], settings: {}, air: {}, computers: { here: { room: 16, share: .6 } } };
/** Models from a search that were chosen: they stay in the list until they are here. */
const Wanted = [];
const load = async () => {
  Object.assign(Door, await ask("start"));
  Door.models.push(...Wanted.filter(w => !model(w.id)));
  for (const j of Door.jobs) if (j.kind === "model" && j.state === "runs" && !model(j.id))              // chosen from a search in a window that was closed since
    Door.models.push({ id: j.id, name: j.id.split("/").at(-1).replace("-GGUF", ""), size: Math.round(j.all / 1e8) / 10, can: [], have: false });
};
/** Ollama often comes a little later than the window, or its owner starts it by hand. As long as it does not answer, LAL looks again, and then shows what is there. */
const Engine = {
  async watch() {
    if (Engine.looks || Door.engine) return;
    Engine.looks = true;
    while (!Door.engine) {
      await wait(document.hidden ? 8000 : 2500);
      if (Door.engine) break;                                                                       // a button was quicker, and has drawn it
      await load().catch(() => {});
      if (Door.engine) if ($(".first .step")) First.step(); else App.fresh();
    }
    Engine.looks = false;
  },
  /** The button for it, wherever something needs a model. */
  button: (look = "btn small") => `<button type="button" class="${look}" data-do="engine">${Door.ollama ? "Start Ollama" : "Download Ollama"}</button>`
};
/** Does something and says how it went. */
const tell = job => async (...given) => { try { const said = await job(...given); if (said) news(said) } catch (error) { news(error.message) } };
const set = (name, value) => { Door.settings[name] = value; return ask("set", { name, value }).catch(error => news(error.message)) };

const WORK = .6, TALK = 130;                              // GB for the engine itself; KB for each token of conversation when a model does not say it
const model = id => Door.models.find(m => m.id === id), mine = () => Door.models.filter(m => m.have), here = () => Door.computers.here, spare = pc => pc.room * pc.share;
/** GB of memory for the conversation, with `length` thousand tokens; a model takes no more than its longest. */
const talking = (m, length) => (m.talk ?? TALK) * Math.min(length, m.longest || length) * 1024 * 1024 / 1e9;
const needs = (m, length = Door.settings.length) => m.size + talking(m, length) + WORK;
/** Whether it fits. The same sum stands in engine.py, for the terminal. */
function fits(m, pc = here(), length = Door.settings.length) {
  if (m.broken) return ["Damaged", "no"];
  const need = needs(m, length), room = spare(pc);
  return need < room * .75 ? ["Fits", ""] : need < room ? ["Tight", "mid"] : ["Too big", "no"];
}

// ---- the owner's tests
const kinds = () => [...new Set(Door.tests.map(t => t.kind))], scoreOf = id => Door.scores.find(s => s.id === id);
/** [passed, of how many]: a test counts as passed when two of its three goes did. Only tests that ran count. */
function passed(id, kind) {
  const cells = scoreOf(id)?.cells ?? [], ran = cells.filter((c, i) => c !== null && (!kind || Door.tests[i]?.kind === kind));
  return [ran.filter(c => c > 1).length, ran.length];
}
/** Between which shares the true score probably lies (Wilson, 95 of 100), when `good` of `all` tests passed. */
function range(good, all, z = 1.96) {
  const p = good / all, n = 1 + z * z / all, middle = (p + z * z / (2 * all)) / n, wide = z * Math.sqrt(p * (1 - p) / all + z * z / (4 * all * all)) / n;
  return [middle - wide, middle + wide];
}
/** How often chance alone would give a difference like this: `better` and `worse` tests out of those that changed (sign test, both sides). */
function chance(better, worse) {
  const n = better + worse, choose = k => { let c = 1; for (let i = 0; i < k; i++) c = c * (n - i) / (i + 1); return c };
  let sum = 0;
  for (let k = 0; k <= Math.min(better, worse); k++) sum += choose(k);
  return n ? Math.min(1, 2 * sum / 2 ** n) : 1;
}

// ---- what takes a while
const Jobs = {
  of: id => Door.jobs.find(j => j.id === id && j.state === "runs"),
  /** How much of a model is here, 0 to 1. Ollama tells the size of each part only when it comes to it, so the known size counts until then. */
  part(id) { const j = Jobs.of(id); return j && Math.min(1, j.done / Math.max(j.all, (model(id)?.size ?? 0) * 98e7, 1)) },
  /** Asks how far everything is until nothing runs any more. */
  async watch() {
    if (Jobs.busy) return;
    Jobs.busy = true;
    try {
      for (let runs = true; runs; await wait(!runs ? 0 : App.place === "lab" && Jobs.of("bench") ? 150 : 450)) {
        const before = Door.jobs, now = await ask("jobs");
        Door.jobs = now;
        runs = now.some(j => j.state === "runs");
        const ended = now.filter(j => j.state !== "runs" && before.some(b => b.id === j.id && b.state === "runs"));
        if (ended.length) await load();
        for (const j of ended) Jobs.ended(j);
        for (const step of Object.values(Jobs.show)) step(ended.length > 0);
      }
    } catch (error) { news(error.message) } finally { Jobs.busy = false }
  },
  ended(j) {
    if (j.state === "failed") return news(j.trouble);
    if (j.state === "done") news({ model: `${model(j.id)?.name ?? j.id} is here.`, air: j.say, bench: "All tests ran." }[j.kind]);
  },
  /** Who wants to know: name -> function(whether something ended). */
  show: {},
  async start(name, what, job) { await ask(name, what); Door.jobs = [...Door.jobs.filter(j => j.id !== job.id), { done: 0, all: 0, say: "", state: "runs", ...job }]; Jobs.watch() }
};
