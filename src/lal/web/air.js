// Air's page: install it, open it, put it on the desktop. Its colours, voice and mind are set in Air itself, where they can be seen and heard at once.
const AirView = { plan: null, sign: null, installs: false };
const mega = mb => mb >= 1000 ? `${(mb / 1000).toFixed(1)} GB` : `${Math.max(1, Math.round(mb))} MB`;
AirView.draw = root => {
  const { here: is, new: comes, link } = Door.air, job = Jobs.of("air"), older = is && comes && is !== comes, plan = AirView.plan, load_ = plan?.parts.filter(p => !p.here).reduce((sum, p) => sum + p.mb, 0);
  root.innerHTML = `<div class="page"><section class="air-head"><span id="air-sign"></span><div><h1>Air</h1><p>${is ? `A voice assistant that can use your computer. Version ${safe(is)}` : "A voice assistant that can use your computer."}</p></div>
    <div class="row">${is ? `<button class="btn ${link ? "done" : ""}" data-do="link" ${link ? "disabled" : ""}>${link ? ICONS.tick + "On the desktop" : ICONS.desktop + "Add to desktop"}</button><button class="btn air-btn" data-do="air">Open Air</button>` : ""}</div></section>
    ${job || !is || older ? `<section class="part"><header><h2>${job ? "Installing" : is ? `Update to Air ${safe(comes)}` : `Install Air ${safe(comes)}`}</h2><small>${plan && !job ? (load_ ? `${mega(load_)} to download` : "nothing to download") : ""}</small></header>
      ${job ? `<div class="meter"><i style="width:${job.all ? job.done / job.all * 100 : 0}%"></i></div><p class="now-line" id="now">${safe(job.say || "Starting")}</p><div class="row"><button class="btn small" data-do="cancel-air">Stop</button></div>`
        : `<div id="air-parts">${plan ? plan.parts.map(p => line(safe(p.name), p.here ? '<span class="tag">ready</span>' : value(mega(p.mb)), safe(p.why ?? ""))).join("") : '<p class="none">Checking what is installed …</p>'}</div>
      <div class="row"><button class="btn air-btn" data-do="install-air" ${plan && !plan.waits ? "" : "disabled"}>${is ? "Update Air" : "Install Air"}</button><small>${plan?.waits ? "The update is ready. Close Air and open it again to use it." : plan?.open ? "You can keep using Air. It is updated the next time you open it." : is ? `Version ${safe(is)} is kept as a backup.` : "No administrator rights needed."}</small></div>`}</section>` : ""}
    <div class="columns"><section class="part"><header><h2>Model</h2></header>${line("Claude", value("uses your Claude plan"), "Haiku, Sonnet or Opus. What you say and pictures of your screen are sent to Anthropic.")}${line("Local model", value("stays on this computer"), "Free and private, but slower and less reliable.")}<p><small>Change it in Air’s settings.</small></p></section>
      <section class="part"><header><h2>Permissions</h2></header>${line("Look, open, click, write", '<span class="tag">allowed</span>')}${line("Send, pay, publish, delete, install", '<span class="tag ask">asks first</span>')}${line("Read or type passwords", '<span class="tag no">never</span>')}${line("To stop Air", value("say “stop”, press Esc, or take the mouse"))}</section></div></div>`;
  // the logo is made once and put back in its place, so that it is never seen to be drawn
  AirView.sign ??= new Living(Object.assign(document.createElement("canvas"), { ariaHidden: "true" }), 40);
  $("#air-sign", root).append(AirView.sign.canvas);
  AirView.sign.back();
  if (!plan && !job && (!is || older)) ask("air-plan").then(got => { AirView.plan = got; if (App.place === "air") keep(() => AirView.draw(root)) }, error => news(error.message));
};
Jobs.show.air = ended => {
  if (ended) AirView.plan = null;
  if (App.place !== "air") return;
  const job = Jobs.of("air");
  // other work, such as a test that runs, is no reason to draw this page again
  if (!!job !== !!$("#now")) return App.draw();
  if (job) { $(".meter i").style.width = (job.all ? job.done / job.all * 100 : 0) + "%"; $("#now").textContent = job.say }
};
Object.assign(DO, {
  air: tell(() => ask("air")),
  link: tell(async () => { const said = await ask("link", "air"); await load(); if (App.place === "air") App.draw(); return said }),
  "install-air": tell(async () => { await Jobs.start("air-install", "", { id: "air", kind: "air" }); if (App.place === "air") App.draw() }),
  "cancel-air": tell(async () => { await ask("cancel", "air"); return "Stopped. Nothing was changed." })
});
