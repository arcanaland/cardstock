// A deck shown as its colors: switch between the list of its names and its palettes. The page's head
// sets the saved choice before anything shows.
//
// This has to load before lightbox.js, as a card's tile must be on show before it can open.
import { all, closest } from "./dom.js";

const { dataset } = document.documentElement;
const buttons = /** @type {HTMLButtonElement[]} */ (all("button[data-switch]"));

function label() {
  for (const button of buttons) {
    const on = dataset[button.dataset.switch ?? ""] === button.value;
    button.setAttribute("aria-pressed", String(on));
  }
}

/**
 * Show the palettes if a fragment names something in them. This isn't saved as the visitor's choice.
 * @param {string} hash
 */
function reveal(hash) {
  const target = document.getElementById(hash.slice(1));
  if (!target?.closest(".pane-colors") || dataset.view === "colors") return;
  dataset.view = "colors";
  label();
  target.scrollIntoView();
}

// Before lightbox.js, and before the browser follows the link
document.addEventListener("click", (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  const hash = closest(event, 'a[href^="#"]')?.getAttribute("href");
  if (hash) reveal(hash);
}, { capture: true });
addEventListener("hashchange", () => reveal(location.hash));

for (const button of buttons) {
  button.addEventListener("click", () => {
    const name = button.dataset.switch ?? "";
    dataset[name] = button.value;
    try {
      localStorage.setItem(`deck-${name}`, button.value);
    } catch {
      // Storage is blocked, so the choice lasts as long as the page
    }
    label();
  });
}

for (const group of all(".switches")) group.hidden = false;
label();
