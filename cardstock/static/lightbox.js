// The card lightbox. Clicking a card with art opens it large in a modal <dialog closedby="any">,
// and the tile grows into it as a view transition: the tile and the dialog's field share the
// name `lb-card`, one at a time. Left/right step through the deck's cards with art; Esc, the
// backdrop or the close button shrink it back into whichever card is showing. The grid's image
// shows at once (it's cached), then the largest image replaces it.
const dlg = document.getElementById("lb");
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const tiles = () => [...document.querySelectorAll(".cards [data-card]")];
let LB = null;  // { keys, i }

const tileField = key => document.querySelector(`.cards [data-card="${CSS.escape(key)}"]`);

function fill() {
  const key = LB.keys[LB.i], t = tileField(key), f = dlg.querySelector("#lb-field");
  f.replaceChildren(...[...t.querySelectorAll("i")].map(i => i.cloneNode()));
  const img = new Image();
  img.alt = t.dataset.name || "";
  img.src = t.dataset.small;
  f.append(img);
  dlg.querySelector("#lb-num").textContent = t.dataset.num;
  dlg.querySelector("#lb-title").textContent = t.dataset.name || document.querySelector(".hero h1").textContent;
  if (t.dataset.large && t.dataset.large !== t.dataset.small) {
    const hi = new Image();
    hi.onload = () => { if (LB && LB.keys[LB.i] === key) img.src = t.dataset.large; };
    hi.src = t.dataset.large;
  }
  return Promise.race([img.decode().catch(() => {}), new Promise(r => setTimeout(r, 150))]);
}

// The strip under the header has a view-transition-name, for moving between pages. Left on here,
// it would be painted above the backdrop until the animation ends, so site.css drops it while
// the root has this class.
let moving = null;
function transition(update) {
  const root = document.documentElement;
  root.classList.add("lb-moving");
  const t = moving = document.startViewTransition(update);
  t.finished.finally(() => { if (moving === t) root.classList.remove("lb-moving"); });
  return t;
}

function open(key) {
  const keys = tiles().map(t => t.dataset.card);
  LB = { keys, i: Math.max(0, keys.indexOf(key)) };
  const from = tileField(key);
  if (!document.startViewTransition || reduceMotion() || !from) { fill().then(() => dlg.showModal()); return; }
  from.style.viewTransitionName = "lb-card";
  transition(async () => {
    from.style.viewTransitionName = "";
    await fill();
    dlg.showModal();
  });
}

function step(d) {
  if (!LB) return;
  LB.i = (LB.i + d + LB.keys.length) % LB.keys.length;
  fill();
}

// Shrink back into the card now showing, which may not be the one that opened the dialog.
function close() {
  if (!dlg.open || !LB) return;
  const to = tileField(LB.keys[LB.i]);
  to?.scrollIntoView({ block: "nearest", behavior: "instant" });
  if (!document.startViewTransition || reduceMotion() || !to) { dlg.close(); return; }
  const t = transition(() => { dlg.close(); to.style.viewTransitionName = "lb-card"; });
  t.finished.finally(() => { to.style.viewTransitionName = ""; });
}

if (dlg) {
  dlg.addEventListener("cancel", ev => { ev.preventDefault(); close(); });
  // Focus goes back to the card that's showing, not the one that opened the dialog.
  dlg.addEventListener("close", () => {
    if (!LB) return;
    const to = tileField(LB.keys[LB.i]);
    LB = null;
    to?.focus({ preventScroll: true });
  });
  // Safari has no closedby: close on a press and release both outside the dialog.
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    const outside = ev => { const r = dlg.getBoundingClientRect(); return ev.clientX < r.left || ev.clientX > r.right || ev.clientY < r.top || ev.clientY > r.bottom; };
    let down = false;
    dlg.addEventListener("pointerdown", ev => { down = outside(ev); });
    dlg.addEventListener("pointerup", ev => { if (down && outside(ev)) close(); });
  }
  dlg.addEventListener("click", ev => {
    const b = ev.target.closest("[data-lb]");
    if (b) b.dataset.lb === "close" ? close() : step(b.dataset.lb === "next" ? 1 : -1);
  });
  dlg.addEventListener("keydown", ev => {
    if (ev.key === "ArrowRight" || ev.key === "ArrowLeft") { ev.preventDefault(); ev.stopPropagation(); step(ev.key === "ArrowRight" ? 1 : -1); }
  });
  document.addEventListener("click", ev => {
    const card = ev.target.closest(".cards [data-card]");
    if (card) open(card.dataset.card);
  });
}
