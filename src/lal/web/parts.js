// Small helpers that every place uses, and the one list of things that can be done. The window and the terminal both use this list, so what one can do the
// other can do too, under the same name.
const $ = (q, from = document) => from.querySelector(q), $$ = (q, from = document) => [...from.querySelectorAll(q)];
const safe = text => String(text).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const wait = ms => new Promise(done => setTimeout(done, ms)), calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const icon = path => `<svg viewBox="0 0 20 20" aria-hidden="true">${path}</svg>`;
const ICONS = { send: icon('<path d="M10 16V4M5 9l5-5 5 5"/>'), stop: icon('<rect x="6" y="6" width="8" height="8" rx="2" fill="currentColor"/>'),
  terminal: icon('<path d="m4 6 4 4-4 4M10.5 14.5H16"/>'), settings: icon('<path d="M3 6h7m4 0h3M3 14h3m4 0h7"/><circle cx="12" cy="6" r="2"/><circle cx="8" cy="14" r="2"/>'),
  dark: icon('<path d="M16.5 11.8A7 7 0 0 1 8.2 3.5a7 7 0 1 0 8.3 8.3Z"/>'), light: icon('<circle cx="10" cy="10" r="3.4"/><path d="M10 2.2v1.6M10 16.2v1.6M2.2 10h1.6M16.2 10h1.6M4.5 4.5l1.1 1.1M14.4 14.4l1.1 1.1M15.5 4.5l-1.1 1.1M5.6 14.4l-1.1 1.1"/>'),
  desktop: icon('<rect x="2.5" y="3.5" width="15" height="10.5" rx="2"/><path d="M10 6v5M7.7 8.9 10 11.2l2.3-2.3M7 17h6"/>'), more: icon('<circle cx="4.5" cy="10" r="1.2" fill="currentColor"/><circle cx="10" cy="10" r="1.2" fill="currentColor"/><circle cx="15.5" cy="10" r="1.2" fill="currentColor"/>'), tick: icon('<path d="m4.5 10.5 3.5 3.5 7.5-8"/>') };
const LOGO_SVG = `<svg viewBox="50 60 550 445" aria-hidden="true"><defs><linearGradient id="lg1" x1="0" x2="0" y1="307" y2="504" gradientUnits="userSpaceOnUse">
<stop offset="0" stop-color="#e2cf00"/><stop offset="0.13" stop-color="#aeb421"/><stop offset="0.413" stop-color="#648d50"/><stop offset="0.793" stop-color="#558559"/><stop offset="0.923" stop-color="#437c65"/></linearGradient><linearGradient id="lg2" x1="0" x2="0" y1="63" y2="388.5" gradientUnits="userSpaceOnUse">
<stop offset="0.255" stop-color="#e2cf00"/><stop offset="0.274" stop-color="#decd02"/><stop offset="0.678" stop-color="#608b52"/><stop offset="0.707" stop-color="#598757"/><stop offset="0.774" stop-color="#5a8856"/><stop offset="0.822" stop-color="#5c8955"/><stop offset="0.923" stop-color="#497f61"/><stop offset="0.971" stop-color="#437c65"/></linearGradient></defs>
<path fill="var(--logo-line, #000)" d="M466.646 219.49C492.146 250.281 491.125 263.672 463.73 290.293C462.128 291.85 459.405 289.861 460.206 287.775C467.677 268.299 456.952 268.299 449.863 268.299H435.257C434.488 268.299 433.788 267.859 433.455 267.167L422.382 244.193C421.742 242.865 422.717 241.325 424.191 241.325H449.863C458.275 241.325 468.741 241.325 462.802 221.782C462.136 219.589 465.184 217.724 466.646 219.49Z"/>
<path class="drop" fill="url(#lg1)" d="M335.994 307C291.955 307.001 293.127 360.554 296.401 488.959C296.55 494.802 303.518 497.782 307.813 493.817C309.207 492.53 310 490.719 310 488.822V449.561C310 447.576 310.646 445.617 311.938 444.11C320.315 434.334 327.214 433.534 332.947 434.447C338.066 435.263 342.296 432.015 342.296 426.831V364.895C342.296 361.496 344.274 358.452 347.097 356.559C372.512 339.52 359.654 306.999 335.994 307Z"/>
<path fill="url(#lg2)" d="M133.851 239H65.2117C60.058 239 58.2744 245.853 62.7743 248.366L105.068 271.979C105.682 272.323 106.218 272.792 106.638 273.356L187.983 382.443C190.125 385.315 194.503 385.069 196.31 381.975L322.133 166.479C324.074 163.155 328.885 163.179 330.793 166.522L453.668 381.786C455.466 384.937 459.916 385.184 462.052 382.252L541.354 273.387C541.78 272.803 542.327 272.318 542.958 271.965L585.226 248.366C589.726 245.853 587.942 239 582.788 239H515.123C513.48 239 511.943 239.807 511.009 241.158L460.31 314.539C458.147 317.669 453.421 317.333 451.722 313.929L330.889 71.7953C329.064 68.137 323.858 68.097 321.976 71.7268L196.362 314.049C194.619 317.412 189.914 317.69 187.786 314.556L137.988 241.192C137.057 239.821 135.508 239 133.851 239Z"/>
<path fill="var(--logo-line, #000)" d="M180.217 219.49C154.717 250.281 155.738 263.672 183.133 290.293C184.736 291.85 187.458 289.861 186.658 287.775C179.186 268.299 189.911 268.299 197 268.299H379.044C380.582 268.299 381.544 266.636 380.778 265.302L367.576 242.328C367.22 241.707 366.526 241.325 365.81 241.325H197C188.589 241.325 178.122 241.325 184.061 221.782C184.728 219.589 181.679 217.724 180.217 219.49Z"/></svg>`;

/** What can be done: name -> function(argument, the button). A button says it with data-do and data-with, the terminal with its words. */
const DO = {};
/** Draws something again without throwing out whoever works with the keyboard: the same button, its successor, or at least the same place gets the focus. */
const keep = draw => {
  const old = document.activeElement?.closest("[data-do]"), end = draw();
  if (old && !old.isConnected && document.activeElement === document.body) {
    const all = $$("[data-do]"), like = all.find(b => b.dataset.do === old.dataset.do && b.dataset.with === old.dataset.with) || old.dataset.with && all.find(b => b.dataset.with === old.dataset.with);
    (like && !like.disabled ? like : $("#view"))?.focus({ preventScroll: true });
  }
  return end;
};
document.addEventListener("click", event => {
  const button = event.target.closest("[data-do]");
  if (!button || button.disabled || button.closest(".words") && button.dataset.do !== "copy-code") return;       // nothing that a model wrote can press a button
  if (button.closest(".sheet")) shut(true);
  keep(() => DO[button.dataset.do]?.(button.dataset.with ?? "", button));
});
/** Arrow keys, Home and End walk through a list, so that Tab can leave it at once. Gives the button that they reached. */
const walk = (event, all) => {
  const at = all.indexOf(document.activeElement), to = { ArrowDown: at + 1, ArrowUp: at - 1, Home: 0, End: all.length - 1 }[event.key];
  if (at < 0 || to === undefined || event.ctrlKey || event.altKey) return;
  event.preventDefault();
  const one = all[(to + all.length) % all.length];
  one.focus();
  return one;
};
/** Says something to a screen reader, once and as a whole. The empty moment makes it say the same words again. */
const heard = text => { const one = $("#heard"); if (one) { one.textContent = ""; setTimeout(() => one.textContent = text, 60) } };
function news(text) {
  $(".news")?.remove();
  $(".lal").insertAdjacentHTML("beforeend", `<div class="news">${safe(text)}</div>`);
  const mine = $(".news");
  setTimeout(() => mine.remove(), Math.max(3200, text.length * 60));
  heard(text);
}
