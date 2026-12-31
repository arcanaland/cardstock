// A deck's deck.toml, in a dialog. Without this, the link that opens it leads to the file itself.
import { closest, need, onPressOutside } from "./dom.js";

const dialog = need("#record", HTMLDialogElement);

document.addEventListener("click", (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  if (!closest(event, "[data-record]")) return;
  event.preventDefault();
  dialog.showModal();
});

// A link to a card closes this before lightbox.js, which listens on the document, opens the card
dialog.addEventListener("click", (event) => {
  if (event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
  if (closest(event, '[data-close], a[href^="#"]')) dialog.close();
});

onPressOutside(dialog, () => dialog.close());
