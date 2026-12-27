// The card lightbox, on the pages of decks with art.
//
// Clicking a card opens it large in a modal <dialog>. Left and right step through the deck's
// cards. Esc, the backdrop or the close button shrink it back into whichever card is showing.
//
// The card grows and shrinks as a view transition: the tile on the page and the dialog's field
// take the name `lb-card` in turn, and the browser animates from one to the other.
import { all, canAnimate, closest, need } from "./dom.js";

const dialog = need("#lb", HTMLDialogElement);
const field = need("#lb-field", HTMLElement);
const number = need("#lb-num", HTMLElement);
const title = need("#lb-title", HTMLElement);
const deckName = need(".hero h1", HTMLElement).textContent;

/** The cards with art, in page order. */
const tiles = all(".cards [data-card]");

/**
 * The position in `tiles` of the card showing, or null when the lightbox is closed.
 * @type {number | null}
 */
let current = null;

/**
 * Fill the dialog with a card. The page's own image shows at once, as it's cached, then the
 * largest one replaces it. Resolves when there is an image to animate, or after 150ms.
 * @param {HTMLElement} tile
 */
function show(tile) {
  const { small = "", large = "", name = "", num = "" } = tile.dataset;

  const image = new Image();
  image.alt = name;
  image.src = small;
  const colours = all("i", tile).map((band) => band.cloneNode());
  field.replaceChildren(...colours, image);
  number.textContent = num;
  title.textContent = name || deckName;

  if (large && large !== small) {
    const preload = new Image();
    preload.onload = () => {
      image.src = large;
    };
    preload.src = large;
  }

  const decoded = image.decode().catch(() => {});
  const timeout = new Promise((resolve) => setTimeout(resolve, 150));
  return Promise.race([decoded, timeout]);
}

/** @type {ViewTransition | null} */
let latestTransition = null;

/**
 * Run a view transition with `lb-moving` on the root. The strip under the header has a
 * view-transition-name, for moving between pages. Left on here, it would be painted above the
 * backdrop until the animation ends, so site.css drops it while the root has this class.
 * @param {() => void | Promise<void>} update
 */
function animate(update) {
  const root = document.documentElement;
  root.classList.add("lb-moving");
  const transition = document.startViewTransition(update);
  latestTransition = transition;
  transition.finished.finally(() => {
    // A newer transition still needs the class
    if (latestTransition === transition) root.classList.remove("lb-moving");
  });
  return transition;
}

/** @param {HTMLElement} tile */
async function openLightbox(tile) {
  current = tiles.indexOf(tile);
  if (!canAnimate()) {
    await show(tile);
    dialog.showModal();
    return;
  }
  tile.style.viewTransitionName = "lb-card";
  animate(async () => {
    tile.style.viewTransitionName = "";
    await show(tile);
    dialog.showModal();
  });
}

/** @param {1 | -1} direction */
function step(direction) {
  if (current === null) return;
  current = (current + direction + tiles.length) % tiles.length;
  show(tiles[current]);
}

/** Shrink back into the card now showing, which may not be the one that opened the dialog. */
function closeLightbox() {
  if (!dialog.open || current === null) return;
  const tile = tiles[current];
  tile.scrollIntoView({ block: "nearest", behavior: "instant" });
  if (!canAnimate()) {
    dialog.close();
    return;
  }
  const transition = animate(() => {
    dialog.close();
    tile.style.viewTransitionName = "lb-card";
  });
  transition.finished.finally(() => {
    tile.style.viewTransitionName = "";
  });
}

document.addEventListener("click", (event) => {
  const tile = closest(event, ".cards [data-card]");
  if (tile) openLightbox(tile);
});

dialog.addEventListener("click", (event) => {
  const action = closest(event, "[data-lb]")?.dataset.lb;
  if (action === "close") closeLightbox();
  if (action === "next") step(1);
  if (action === "prev") step(-1);
});

dialog.addEventListener("keydown", (event) => {
  if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
  event.preventDefault();
  event.stopPropagation();
  step(event.key === "ArrowRight" ? 1 : -1);
});

// Esc and the backdrop would close the dialog at once: animate it instead
dialog.addEventListener("cancel", (event) => {
  event.preventDefault();
  closeLightbox();
});

// Focus goes back to the card that was showing, not the one that opened the dialog
dialog.addEventListener("close", () => {
  if (current === null) return;
  tiles[current].focus({ preventScroll: true });
  current = null;
});

// Safari has no closedby="any": close on a press and release both outside the dialog
if (!("closedBy" in HTMLDialogElement.prototype)) {
  /** @param {PointerEvent} event */
  const isOutside = (event) => {
    const box = dialog.getBoundingClientRect();
    return event.clientX < box.left || event.clientX > box.right ||
      event.clientY < box.top || event.clientY > box.bottom;
  };
  let pressedOutside = false;
  dialog.addEventListener("pointerdown", (event) => {
    pressedOutside = isOutside(event);
  });
  dialog.addEventListener("pointerup", (event) => {
    if (pressedOutside && isOutside(event)) closeLightbox();
  });
}
