// The way to LAL itself, on this computer. The drawing (test/lal/window) has a pretend one in its place; everything else is the same.
const KEY = location.hash.slice(1) || sessionStorage.getItem("key") || "", GONE = "LAL has ended. Open it again.";
sessionStorage.setItem("key", KEY);
history.replaceState(null, "", "/");
const post = (path, what, signal) => fetch(path, { method: "POST", headers: { "X-LAL": KEY }, body: JSON.stringify({ what }), signal });
/** Asks for one thing and gives its answer, or throws a sentence for the owner. */
async function ask(name, what = "") {
  const got = await post("/door/" + name, what).catch(() => null);
  const said = got ? await got.json() : { trouble: GONE };
  if (said.trouble) throw new Error(said.trouble);
  return said.answer;
}
/** An answer that comes in pieces: `on` gets each of them. `signal` can end it, also before the first one. */
async function flow(name, what, on, signal) {
  const got = await post("/flow/" + name, what, signal).catch(() => { throw new Error(GONE) }), read = got.body.pipeThrough(new TextDecoderStream()).getReader();
  for (let rest = ""; ;) {
    const { value, done } = await read.read().catch(() => { throw new Error(GONE) });
    if (done) return;
    const lines = (rest + value).split("\n");
    rest = lines.pop();
    for (const line of lines) { const piece = JSON.parse(line); if (piece.trouble) throw new Error(piece.trouble); on(piece) }
  }
}
setInterval(() => ask("alive").catch(() => {}), 30000);
// A browser may put a window that nobody looks at to sleep, and then no clock runs in it. So one window at a time also holds a line that stays open: LAL sees that it is
// there without a word. When that window closes, the next one takes over.
navigator.locks?.request("line", async () => { for (;;) { await flow("line", "", () => {}).catch(() => {}); await new Promise(next => setTimeout(next, 5000)) } });
