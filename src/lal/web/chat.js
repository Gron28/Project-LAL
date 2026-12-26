// The chat: the logo, a line to write on, and what was said. Every answer comes from a model on this computer.
const Chat = { open: "", said: [], busy: false, draft: "", pictures: [], used: 0, follows: true, turns: new Map() };       // turns: the answers that are being written, by their conversation; draft: what stands on the line, also while another place is open; follows: whether the end of an answer stays in sight while it grows
Chat.talk = ([id, name]) => `<span class="talk"><button data-do="talk" data-with="${id}" aria-current="${Chat.open === id}" title="${safe(name)}">${safe(name)}</button><button class="more" data-do="more" data-with="${id}" aria-haspopup="menu" aria-label="More about ${safe(name)}">${ICONS.more}</button></span>`;
Chat.draw = root => {
  const fresh = !Chat.said.length, box0 = $(".box", root)?.getBoundingClientRect(), text0 = $("#words", root)?.getBoundingClientRect(), writes = document.activeElement?.closest(".write");
  root.innerHTML = `<div class="chat"><nav class="talks" aria-label="Conversations"><button data-do="new">New</button>${Door.talks.map(Chat.talk).join("")}</nav>
    <div class="thread ${fresh ? "new" : ""}"><div class="said" role="region" aria-label="What was said" tabindex="0"><div>${fresh ? LOGO_SVG : ""}</div></div>
    <form class="box"><div class="shown"></div><div class="write"><textarea rows="1" id="words" aria-label="Message" placeholder=" "></textarea><span class="tray"></span><button class="go"></button></div><div class="row"></div></form></div></div>`;
  Chat.said.forEach((one, i) => Chat.show(one, i));
  const box = $("#words", root), form = $(".box", root), all = $(".said", root), sent = Chat.sent;
  box.value = Chat.draft;
  Chat.sent = false;
  Chat.bar();
  Chat.thumbs();
  Chat.stops();
  Move.from(form, box0, 480);
  if (sent && text0) Chat.fly(text0);
  const fit = () => { Chat.draft = box.value; box.style.height = "auto"; box.style.height = box.scrollHeight + "px"; Chat.ready() };
  box.oninput = fit;
  box.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!Chat.busy) form.requestSubmit() } };
  box.onpaste = e => { const files = [...e.clipboardData.files].filter(f => f.type.startsWith("image/")); if (files.length) { e.preventDefault(); Chat.add(files) } };
  form.ondragover = e => e.preventDefault();
  form.ondrop = e => { e.preventDefault(); Chat.add([...e.dataTransfer.files].filter(f => f.type.startsWith("image/"))) };
  form.onsubmit = e => { e.preventDefault(); if (Chat.busy) DO.stop(); else if (box.value.trim() || Chat.pictures.length) DO.ask(box.value.trim()) };
  if (Chat.draft) fit();
  if (writes) box.focus({ preventScroll: true });
  // whoever scrolls up reads there in peace; back at the end, the answer is followed again
  let top = 0;
  all.onscroll = () => { const left = all.scrollHeight - all.scrollTop - all.clientHeight; if (left < 24) Chat.follows = true; else if (all.scrollTop < top - 1) Chat.follows = false; top = all.scrollTop };
  Chat.down(true);
};
/** Only the conversation that is open can be reached with Tab, and from there the arrow keys go to the others. */
Chat.stops = () => {
  const list = $(".talks"), on = $(".talk [aria-current=true]", list)?.parentElement ?? $(".talk", list);
  if (!list) return;
  const stop = one => { for (const talk of $$(".talk", list)) for (const b of talk.children) b.tabIndex = talk === one ? 0 : -1 };
  stop(on);
  list.onfocusin = e => { const one = e.target.closest(".talk"); if (one) stop(one) };
  list.onkeydown = e => walk(e, $$("[data-do=new], [data-do=talk]", list));
  on?.scrollIntoView({ block: "nearest", inline: "nearest" });
};
Chat.ready = () => { const go = $(".go"); if (go) go.disabled = !Chat.busy && !$("#words").value.trim() && !Chat.pictures.length };
/** Below the line: which model answers, and what it may do. On its right end: how full the conversation is. */
Chat.bar = () => {
  const row = $(".box .row"), m = model(Door.using);
  if (!row) return;
  $(".go").innerHTML = Chat.busy ? ICONS.stop : ICONS.send;
  $(".go").setAttribute("aria-label", Chat.busy ? "Stop" : "Send");
  keep(() => row.innerHTML = `${m ? `<button type="button" class="pick" data-do="pick" data-with="model" aria-haspopup="menu" title="${safe(m.name)}">${safe(m.name)}</button>` : Door.engine ? '<button type="button" class="pick" data-do="open" data-with="models">Download a model</button>' : Engine.button("pick")}
    ${m?.can.includes("Thinking") ? `<button type="button" class="pick" data-do="think" aria-pressed="${Door.settings.think}">${Door.settings.think ? "Thinking on" : "Thinking off"}</button>` : ""}
    ${m?.can.includes("Vision") ? '<button type="button" class="pick" data-do="picture">Picture</button>' : ""}<span class="used" title="Context used">${Chat.used ? `${(Chat.used / 1000).toFixed(1)}k of ${Math.min(Door.settings.length, m?.longest || 999)}k` : ""}</span>`);
  Chat.ready();
};
Chat.thumbs = () => { const place = $(".shown"); if (place) place.innerHTML = Chat.pictures.map((p, i) => `<button type="button" data-do="unpicture" data-with="${i}" aria-label="Remove picture ${i + 1}"><img src="data:image/jpeg;base64,${p}" alt=""></button>`).join("") };
/** Pictures get small enough for a model, and lose where they were taken. */
Chat.add = async files => {
  if (!files.length) return;
  if (!model(Door.using)?.can.includes("Vision")) return news(`${model(Door.using)?.name ?? "This model"} cannot see pictures. Choose one that can.`);
  for (const file of files.slice(0, 4 - Chat.pictures.length)) {
    const one = await createImageBitmap(file).catch(() => null);
    if (!one) { news("This picture cannot be opened."); continue }
    const k = Math.min(1, 1280 / Math.max(one.width, one.height)), c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(one.width * k)); c.height = Math.max(1, Math.round(one.height * k));
    const g = c.getContext("2d");
    g.fillStyle = "#fff"; g.fillRect(0, 0, c.width, c.height); g.drawImage(one, 0, 0, c.width, c.height);
    Chat.pictures.push(c.toDataURL("image/jpeg", .86).split(",")[1]);
  }
  Chat.thumbs(); Chat.ready(); $("#words")?.focus();
};
Chat.fly = from => {
  Move.from($$(".mine").at(-1), from, 520, SOFT, { opacity: .35 });
  Move.go($(".box .tray"), [{ translate: "0 0" }, { translate: "0 7px", offset: .22, easing: SPRING }, { translate: "0 0" }], 620, "ease-out");
};
const seconds = s => s < 10 ? s.toFixed(1) + " s" : Math.round(s) + " s";
/** Why there are no words, when there are none. */
Chat.none = one => one.text ? "" : one.cut ? "It ran out of space while thinking, so there is no answer. Turn thinking off, or choose a longer context in the settings." : one.stopped ? "Stopped." : "No answer.";
/** Below an answer: what went wrong, and what can be done with it. */
Chat.after = (one, last) => `${one.trouble ? `<p class="trouble">${safe(one.trouble)}</p>` : one.text ? "" : `<p class="tail">${Chat.none(one)}</p>`}<div class="after">${one.text ? '<button class="quiet" data-do="copy">Copy</button>' : ""}${last ? '<button class="quiet" data-do="again">Retry</button>' : ""}${one.text ? '<button class="quiet" data-do="make-test">Save as test</button>' : ""}
  <span title="${safe(model(one.model)?.name ?? one.model ?? "")}">${[one.left && (one.left === 1 ? "the oldest message was left out" : `the ${one.left} oldest messages were left out`), one.stopped && one.text && "stopped", one.cut && one.text && "cut off: context full", one.speed && `${Math.round(one.speed)} tokens/s`].filter(Boolean).join(" · ")}</span></div>`;
Chat.thought = one => one.thought ? `<details class="thought"><summary>Thinking</summary><div>${safe(one.thought.trim())}</div></details>` : "";
Chat.show = (one, i) => {
  const list = $(".said > div");
  if (!list) return;
  $(".thread.new")?.classList.remove("new");
  if ("me" in one) list.insertAdjacentHTML("beforeend", `<div class="mine">${one.pictures?.length ? `<div class="pictures">${one.pictures.map(p => `<img src="data:image/jpeg;base64,${p}" alt="A picture">`).join("")}</div>` : ""}${safe(one.me)}</div>`);
  else {
    list.insertAdjacentHTML("beforeend", `<div class="theirs" data-i="${i}">${LOGO_SVG.replace("<svg", '<svg class="drips"')}<div><div class="before">${Chat.thought(one)}</div><div class="words"></div><div class="behind">${one.live ? "" : Chat.after(one, i === Chat.said.length - 1)}</div></div></div>`);
    Mark.into($(".words", list.lastElementChild), one.text);
  }
  return list.lastElementChild;
};
/** To the end of what was said: at once, or gliding while an answer grows. The height of the inner box is asked for and not scrollHeight, because words that fly in would count there. */
Chat.down = now => {
  const all = $(".said"), left = () => all.firstElementChild.offsetHeight - all.clientHeight - all.scrollTop;
  if (!all || !now && !Chat.follows) return;
  if (now) Chat.follows = true;
  if (now || calm || document.hidden) return void (all.scrollTop += Math.max(0, left()));
  if (Chat.glides) return;
  const step = () => {
    const way = all.isConnected && Chat.follows ? left() : 0;
    if (!(Chat.glides = way >= 1)) return;
    all.scrollTop += Math.max(1, way > all.clientHeight ? way : way * .24);
    requestAnimationFrame(step);
  };
  step();
};
/** One answer. It is written into `one`, so it goes on while its owner looks at another place, and is drawn whenever the chat is open. */
Chat.answer = async what => {
  const turn = Chat.turn = new AbortController(), one = { text: "", thought: "", live: true, unsent: !what.again }, began = performance.now(), alive = () => Chat.turn === turn, place = () => alive() && $(`.theirs[data-i="${Chat.said.indexOf(one)}"]`);
  Chat.said.push(one);
  turn.said = Chat.said;
  Chat.busy = true;
  if (App.place === "chat") { Chat.show(one, Chat.said.length - 1); $$(".after [data-do=again]").forEach(b => b.remove()); Chat.bar(); Chat.down(true) }
  let due = 0, refused = "";
  const draw = () => {
    due = 0;
    const box = place();
    if (!box) return;
    box.classList.toggle("thinks", !one.text);
    if (!one.text) $(".before", box).innerHTML = one.thought ? `<p class="tail">${safe(one.thought.trim().slice(-170))}</p>` : performance.now() - began > 2500 ? '<p class="tail">Loading the model …</p>' : "";
    else { if (!$(".thought", box)) $(".before", box).innerHTML = Chat.thought(one); Mark.into($(".words", box), one.text, true) }
    Chat.down();
  }, clock = setInterval(draw, 700);
  draw();
  try {
    await flow("chat", { talk: Chat.open, ...what }, piece => {
      if (piece.talk) {
        const fresh = !Door.talks.some(t => t[0] === piece.talk);
        turn.id = piece.talk;
        Object.assign(one, { unsent: false, left: piece.left, model: piece.model });
        Chat.turns.set(turn.id, turn);
        if (fresh) Door.talks = [[turn.id, piece.name], ...Door.talks];
        if (alive() && Chat.open !== turn.id) Chat.open = turn.id; else if (!fresh) return;
        Chat.names();
      }
      if (piece.think) one.thought += piece.think;
      if (piece.say) one.text += piece.say;
      if (piece.end) { Object.assign(one, piece.end); if (alive()) Chat.used = one.used ?? Chat.used }
      due ||= requestAnimationFrame(draw);
    }, turn.signal);
    if (one.speed && one.tokens >= 20) { const m = model(one.model); if (m) m.speed ??= Math.round(one.speed) }
  } catch (error) {
    if (turn.signal.aborted) one.stopped = true;
    else if (one.unsent && error.message.includes("being written")) refused = error.message;
    else one.trouble = error.message;
  } finally {
    clearInterval(clock);
    cancelAnimationFrame(due);
    one.live = false;
    Chat.turns.delete(turn.id);
    if (one.trouble) load().then(() => { Chat.bar(); Engine.watch() }, () => {});                    // perhaps Ollama has ended
    if (alive()) {
      const box = place();
      Chat.busy = false; Chat.turn = null;
      if (refused) {                                                  // LAL did not keep the question, so it goes back to where it was written
        Chat.said.splice(-2);
        Chat.draft = [what.text, Chat.draft].filter(Boolean).join("\n");
        Chat.pictures = [...what.pictures, ...Chat.pictures].slice(0, 4);
        if (App.place === "chat") App.draw();
        news(refused);
      } else if (box) {
        box.classList.remove("thinks");
        Mark.into($(".words", box), one.text);
        if (!$(".thought", box)) $(".before", box).innerHTML = Chat.thought(one);
        $(".behind", box).innerHTML = Chat.after(one, true);
        heard(one.trouble ?? (one.text ? $(".words", box).innerText : Chat.none(one)));               // once, when it is whole: read token by token it would be noise
      }
      Chat.bar(); Chat.down();
    }
  }
};
/** Whether LAL has the last question. When it was stopped before LAL had said anything, only LAL knows, and in which conversation. */
Chat.got = async () => {
  const known = Door.talks.map(t => t[0]), asked = Chat.said.findLast(s => "me" in s);
  Chat.busy = true;
  try {
    if (!Chat.open) { await load(); Chat.open = Door.talks.find(t => !known.includes(t[0]))?.[0] ?? ""; Chat.names() }
    if (!Chat.open) return false;
    await ask("stop", Chat.open);
    return (await ask("talk", Chat.open)).said.findLast(s => "me" in s)?.me === asked.me;       // a few words of an answer may stand after it
  } finally { Chat.busy = false }
};
/** The list at the side, without drawing the conversation again. */
Chat.names = () => {
  const list = $(".talks"), box = document.createElement("div");
  if (!list) return;
  box.innerHTML = Door.talks.map(Chat.talk).join("");
  keep(() => Move.sorted(list, c => c.querySelector("[data-with]")?.dataset.with ?? "new", () => list.replaceChildren(list.firstElementChild, ...box.children)));
  Chat.stops();
};
/** A small menu at a button. The arrow keys, Home and End walk through it, Escape and Tab leave it. */
const sheet = (name, button, items) => {
  const old = $(".sheet")?.dataset.of;
  shut();
  if (old === name) return;
  $(".lal").insertAdjacentHTML("beforeend", `<div class="sheet" role="menu" aria-label="${safe(button.getAttribute("aria-label") ?? "Models")}" data-of="${safe(name)}">${items.map(([act, id, text, more = "", on]) =>
    `<button tabindex="-1" role="${on === undefined ? "menuitem" : "menuitemradio"}" ${on === undefined ? "" : `aria-checked="${on}"`} data-do="${act}" data-with="${safe(id)}"><span>${safe(text)}</span>${more && `<small>${safe(more)}</small>`}</button>`).join("")}</div>`);
  const one = $(".sheet"), box = $(".lal").getBoundingClientRect(), at = button.getBoundingClientRect(), up = at.top - box.top > box.height / 2;
  one.style.left = Math.max(10, Math.min(at.left - box.left, box.width - one.offsetWidth - 10)) + "px";
  one.style.cssText += up ? `bottom:${box.bottom - at.top + 8}px;transform-origin:20px 100%` : `top:${at.bottom - box.top + 6}px;transform-origin:20px 0`;
  one.button = button;
  button.setAttribute("aria-expanded", true);
  one.onkeydown = e => { if (e.key === "Tab") { e.preventDefault(); shut(true) } else walk(e, $$("button", one)) };
  ($("[aria-checked=true]", one) ?? $("button", one)).focus();
};
/** Closes the small menu and says whether there was one. `back`: its button gets the focus again. */
const shut = back => {
  const one = $(".sheet");
  one?.remove();
  one?.button.removeAttribute("aria-expanded");
  if (back) one?.button.focus({ preventScroll: true });
  return !!one;
};
Object.assign(DO, {
  new() { Chat.turn = null; Object.assign(Chat, { said: [], open: "", busy: false, pictures: [], used: 0 }); DO.open("chat"); $("#words")?.focus() },
  talk: tell(async id => {
    if (id === Chat.open && App.place === "chat") return;
    const kept = Chat.turns.has(id) ? null : await ask("talk", id), turn = Chat.turns.get(id), said = turn?.said ?? kept?.said ?? (await ask("talk", id)).said;       // an answer that is still being written goes on before its owner's eyes
    Chat.turn = turn ?? null;
    Object.assign(Chat, { open: id, busy: !!turn, said, pictures: [], used: said.findLast(s => s.used)?.used ?? 0 });
    DO.open("chat");
  }),
  more(id, button) { sheet("more" + id, button, [["name-talk", id, "Rename"], ["drop-talk", id, "Delete"]]) },
  "name-talk"(id) {
    const button = $(`.talk [data-do=talk][data-with="${id}"]`), was = Door.talks.find(t => t[0] === id), field = document.createElement("input");
    field.className = "field"; field.value = was[1]; field.setAttribute("aria-label", "Name of the conversation");
    button.replaceWith(field);
    field.focus();
    field.select();
    field.scrollLeft = 0;
    const end = (good, back) => {
      if (field.done) return;
      field.done = true;
      const name = field.value.trim();
      if (good && name && name !== was[1]) { const old = was[1]; was[1] = name; ask("rename", { id, name }).catch(e => { was[1] = old; Chat.names(); news(e.message) }) }
      Chat.names();
      if (back) $(`[data-do=talk][data-with="${id}"]`)?.focus();
    };
    field.onkeydown = e => { if (e.key === "Enter" || e.key === "Escape") { e.stopPropagation(); end(e.key === "Enter", true) } else if (/^(Arrow|Home|End)/.test(e.key)) e.stopPropagation() };
    field.onblur = () => end(true);
  },
  "drop-talk": tell(async id => {
    await ask("drop", id);
    Door.talks = Door.talks.filter(t => t[0] !== id);
    if (Chat.open === id) DO.new(); else Chat.names();
    return "Deleted.";
  }),
  async ask(text) {
    if (Chat.busy) return;
    if (!Chat.open && Chat.said.at(-1)?.unsent) await Chat.got().catch(() => {});
    if (!Door.engine) {                                               // it is started for whoever writes, and the words stay on the line until it runs
      const here = Chat.said;
      await DO.engine();
      if (!Door.engine || Chat.busy || App.place !== "chat" || Chat.said !== here) return;         // or its owner has gone to another conversation meanwhile
    }
    if (!model(Door.using)?.have) { news("Download a model first."); return DO.open("models") }
    const pictures = Chat.pictures, me = { me: text, ...(pictures.length ? { pictures } : {}) }, first = !Chat.said.length;
    Chat.pictures = [];
    if (Chat.draft.trim() === text) Chat.draft = "";
    Chat.said.push(me);
    if (first) { Chat.sent = Chat.busy = true; App.draw() }
    const from = !first && $("#words").getBoundingClientRect(), mine = !first && Chat.show(me);
    if (mine) { Chat.thumbs(); $("#words").value = Chat.draft; $("#words").oninput() }
    const writes = Chat.answer({ text, pictures });
    if (mine) Chat.fly(from);                                         // after the list has scrolled, so that it flies to where the words will stand
    await writes;
  },
  again: tell(async () => {
    if (Chat.busy) return;
    if (!Door.engine) { const here = Chat.said; await DO.engine(); if (!Door.engine || Chat.busy || Chat.said !== here) return }          // the question stays where it is until it can be answered
    const unsent = Chat.said.at(-1).unsent && !await Chat.got();
    while (Chat.said.length && !("me" in Chat.said.at(-1))) Chat.said.pop();
    const { me, pictures = [] } = unsent ? Chat.said.pop() : {};
    App.draw();
    if (!unsent) return void await Chat.answer({ again: true });
    Chat.pictures = pictures;                                         // LAL never got it, so it is sent as if it were new
    await DO.ask(me);
  }),
  /** Before LAL has said which conversation it is, only the request itself can be ended. */
  stop() { if (Chat.turn?.id) ask("stop", Chat.turn.id).catch(() => {}); else Chat.turn?.abort() },
  think() { set("think", !Door.settings.think); Chat.bar() },
  picture() {
    const pick = document.createElement("input");
    Object.assign(pick, { type: "file", accept: "image/*", multiple: true });
    pick.onchange = () => Chat.add([...pick.files]);
    pick.click();
  },
  unpicture(i) { Chat.pictures.splice(+i, 1); Chat.thumbs(); Chat.ready() },
  async copy(_, button) { await navigator.clipboard.writeText(Chat.said[button.closest(".theirs").dataset.i].text).catch(() => {}); news("Copied.") },
  async "copy-code"(_, button) { await navigator.clipboard.writeText($("code", button.closest(".code")).textContent).catch(() => {}); news("Copied.") },
  /** An answer becomes a test for every model. This is where the chat and the lab meet. */
  "make-test"(_, button) {
    const place = button.closest(".after"), i = +button.closest(".theirs").dataset.i;
    if (place.nextElementSibling?.matches(".test-form")) return place.nextElementSibling.remove();
    place.insertAdjacentHTML("afterend", Lab.form({ kind: "Own", ask: Chat.said.slice(0, i).findLast(s => "me" in s)?.me ?? "", must: "" }));
    Lab.fill(place.nextElementSibling);
    Chat.down();
  },
  pick(_, button) { sheet("model", button, [...mine().filter(m => !m.broken).map(m => ["use", m.id, m.name, m.speed ? `${m.speed} tokens/s` : `${m.size} GB`, m.id === Door.using]), ["open", "models", "All models"]]) }
});
