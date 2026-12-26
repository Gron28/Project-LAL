// The beginning.
colours({ h: 55, s: .88, h2: 97, s2: .585 });
load().then(() => { App.start($("#lal")); if (!Door.settings.ready) DO.first(); Engine.watch(); if (Door.jobs.some(j => j.state === "runs")) Jobs.watch() },
  error => { $("#lal").innerHTML = `<p style="padding:40px">${safe(error.message)}</p>` });
