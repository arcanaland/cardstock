// The card lightbox, on the deck pages and on the card pages (Other Decks).
//
// Clicking a card opens its art, or its colors, large in a modal <dialog>. Left and right step through the page's
// cards. Esc, the backdrop or the close button shrink it back into whichever card is showing.
//
// On a deck page the URL's fragment names the card showing, so a link to a card opens it. Links to
// anything else, such as a suit, only scroll.
//
// The card itself moves: the dialog opens at once, with its field transformed to sit exactly over
// the tile, and the transform animates away. Everything around the card fades (site.css, `shown`).
// Only transforms and opacity change, so the browser needn't lay out or paint while it moves.
import { all, allowsMotion, closest, need } from "./dom.js";

const dialog = need("#lb", HTMLDialogElement);
const field = need("#lb-field", HTMLElement);
const number = need("#lb-num", HTMLElement);
const title = need("#lb-title", HTMLElement);
const meta = need("#lb-meta", HTMLElement);
const pageMeta = meta.textContent;
const pageTitle = need("h1", HTMLElement).textContent;

/** Where a card's meanings go, on a site that has them. */
const text = /** @type {HTMLElement | null} */ (document.querySelector("#lb-text"));

/**
 * Each card's meanings, by its key.
 * @type {Map<string | undefined, HTMLTemplateElement>}
 */
const texts = new Map();
for (const template of document.querySelectorAll("template")) {
  texts.set(template.dataset.text, template);
}

/** The cards that open, in page order. */
const tiles = all("[data-card]");

/**
 * The position in `tiles` of the card showing, or null when the lightbox is closed.
 * @type {number | null}
 */
let current = null;

/**
 * The card's flight between its tile and the dialog, kept until the dialog closes.
 * @type {Animation | null}
 */
let flight = null;
let closing = false;

/**
 * A copy of the card's number and name, to head its meanings. The stylesheet shows this or the
 * caption's, depending on whether the meanings are beside the card or under it.
 */
function heading() {
  const copy = document.createElement("div");
  copy.className = "lbhead";
  copy.append(number.cloneNode(true), title.cloneNode(true));
  for (const element of all("[id]", copy)) element.removeAttribute("id");
  return copy;
}

/**
 * A card's band of color. Where the colors are all there is to see, pointing at one, tapping it or
 * moving the focus to it shows its hex code (site.css).
 * @param {HTMLElement} band
 */
function color(band) {
  const copy = document.createElement("i");
  copy.style.cssText = band.style.cssText;
  const { hex } = band.dataset;
  if (hex) {
    copy.dataset.hex = hex;
    copy.tabIndex = 0;
    copy.role = "img";
    copy.ariaLabel = hex;
  }
  return copy;
}

/**
 * Fill the dialog with a card. The page's own image shows at once, as it's cached. The largest
 * one replaces it when it is decoded and the card is at rest, so neither can stall the flight.
 * @param {HTMLElement} tile
 */
function show(tile) {
  const { small = "", large = "", name = "", num = "", suffix = "" } = tile.dataset;

  field.replaceChildren(...all("i", tile).map(color));
  field.classList.toggle("palette", !small);
  if (small) {
    const image = new Image();
    image.alt = name && suffix ? `${name} ${suffix}` : name;
    image.decoding = "sync"; // no blank first frame
    image.src = small;
    if (image.complete) image.classList.add("in"); // mark as done
    else image.addEventListener("load", () => image.classList.add("in"));
    field.append(image);
    if (large && large !== small) sharpen(image, large);
  }
  number.textContent = num;
  title.textContent = name || pageTitle;
  meta.textContent = tile.dataset.meta ?? pageMeta;
  // Cards from different decks have different proportions
  dialog.style.setProperty("--ar", getComputedStyle(tile).getPropertyValue("--ar"));
  if (name && suffix) {
    const alt = document.createElement("span");
    alt.className = "alt";
    alt.textContent = suffix;
    title.append(" ", alt);
  }

  // A variant has its card's meanings. An extra card or a card back has none, and no room for them
  const meanings = texts.get(tile.dataset.card?.split(":")[0]);
  dialog.classList.toggle("with-text", Boolean(meanings));
  if (text) {
    text.hidden = !meanings;
    text.replaceChildren(...(meanings ? [heading(), meanings.content.cloneNode(true)] : []));
    text.scrollTo(0, 0);
  }
  dialog.scrollTo(0, 0);
}

/**
 * Replace an image with a larger one, unless the dialog has moved on by the time it's ready.
 * @param {HTMLImageElement} image
 * @param {string} src
 */
async function sharpen(image, src) {
  const larger = new Image();
  larger.alt = image.alt;
  larger.className = "in";
  larger.src = src;
  try {
    await larger.decode();
    await flight?.finished;
  } catch {
    return; // It didn't load, or the dialog closed mid-flight
  }
  if (image.isConnected && !closing) image.replaceWith(larger);
}

/**
 * The transform that puts the field, at rest in one box, over another.
 * @param {DOMRect} rest
 * @param {DOMRect} target
 */
function over(rest, target) {
  const x = target.left - rest.left;
  const y = target.top - rest.top;
  const scale = `${target.width / rest.width}, ${target.height / rest.height}`;
  return `translate(${x}px, ${y}px) scale(${scale})`;
}

/**
 * Move the card out of its tile, or back into it from wherever it is now.
 * @param {HTMLElement} tile
 * @param {"out" | "back"} direction
 */
function fly(tile, direction) {
  const now = field.getBoundingClientRect();
  flight?.cancel();
  const rest = field.getBoundingClientRect();
  const home = over(rest, tile.getBoundingClientRect());
  const transform = direction === "out" ? [home, "none"] : [over(rest, now), home];
  flight = field.animate({ transform }, {
    duration: direction === "out" ? 320 : 260,
    easing: "cubic-bezier(.2,.7,.2,1)",
    // Hold the card over its tile until the dialog is gone
    fill: direction === "out" ? "none" : "forwards",
  });
  return flight.finished;
}

/**
 * The tile of the card that a fragment names, or null if it names anything else.
 * @param {string} hash
 * @returns {HTMLElement | null}
 */
function tileAt(hash) {
  let id;
  try {
    id = decodeURIComponent(hash.slice(1));
  } catch {
    return null; // Not a valid encoding
  }
  const card = document.getElementById(id);
  return card?.matches("figure.card") ? card.querySelector("[data-card]") : null;
}

/**
 * Put a card in the URL, or take it out, without adding to the history: Back leaves the page.
 * The tiles on a card page aren't in a figure with an ID, as many decks share each card's key.
 * @param {HTMLElement} tile
 * @param {boolean} showing
 */
function address(tile, showing) {
  const id = tile.closest("figure.card")?.id;
  if (!id) return;
  const url = showing ? `#${id}` : location.pathname + location.search;
  try {
    history.replaceState(history.state, "", url);
  } catch {
    // Safari limits how often the URL can change, which holding an arrow key can reach
  }
}

/**
 * @param {HTMLElement} tile
 * @param {boolean} [animated] Whether the card flies out of its tile
 */
function openLightbox(tile, animated = allowsMotion()) {
  current = tiles.indexOf(tile);
  dialog.classList.toggle("moving", animated);
  dialog.showModal();
  show(tile);
  if (animated) {
    // Measuring the boxes also gives the fades a style to start from
    fly(tile, "out").then(() => dialog.classList.remove("moving"), () => {});
  } else {
    field.getBoundingClientRect(); // The fades need that style here too
  }
  dialog.classList.add("shown");
  address(tile, true);
}

/** @param {1 | -1} direction */
function step(direction) {
  if (current === null || closing) return;
  current = (current + direction + tiles.length) % tiles.length;
  show(tiles[current]);
  address(tiles[current], true);
}

/** Shrink back into the card now showing, which may not be the one that opened the dialog. */
function closeLightbox() {
  if (!dialog.open || current === null || closing) return;
  const tile = tiles[current];
  tile.scrollIntoView({ block: "nearest", behavior: "instant" });
  if (!allowsMotion()) {
    dialog.close();
    return;
  }
  closing = true;
  dialog.classList.add("moving");
  dialog.classList.remove("shown");
  fly(tile, "back").then(() => dialog.close(), () => {});
}

document.addEventListener("click", (event) => {
  const tile = closest(event, "[data-card]");
  if (tile) openLightbox(tile);
});

// A link to a card on this page, such as a variant's in the sidebar
document.addEventListener("click", (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const hash = closest(event, 'a[href^="#"]')?.getAttribute("href");
  const tile = hash ? tileAt(hash) : null;
  if (!tile) return;
  event.preventDefault();
  tile.scrollIntoView({ block: "nearest", behavior: "instant" });
  openLightbox(tile);
});

dialog.addEventListener("click", (event) => {
  const action = closest(event, "[data-lb]")?.dataset.lb;
  if (action === "close") closeLightbox();
  if (action === "next") step(1);
  if (action === "prev") step(-1);
});

// On the document, as focus can be outside the dialog for a moment after a link opens it
document.addEventListener("keydown", (event) => {
  if (!dialog.open) return;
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
  flight?.cancel();
  flight = null;
  closing = false;
  dialog.classList.remove("moving", "shown");
  if (current === null) return;
  const tile = tiles[current];
  current = null;
  tile.focus({ preventScroll: true });
  address(tile, false);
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

/** Show the card in the URL, if it names one. Its tile may not have loaded, so it doesn't fly. */
function openAddressed() {
  const tile = tileAt(location.hash);
  if (!tile || closing) return;
  if (!dialog.open) {
    openLightbox(tile, false);
  } else if (tile !== tiles[current ?? -1]) {
    current = tiles.indexOf(tile);
    show(tile);
  }
}

addEventListener("hashchange", openAddressed); // The URL was edited by hand
openAddressed();

// Scrolling to the fragment takes the focus out of the dialog, so put it back
addEventListener("load", () => {
  if (dialog.open && !dialog.contains(document.activeElement)) {
    need('[data-lb="close"]', HTMLElement).focus();
  }
});
