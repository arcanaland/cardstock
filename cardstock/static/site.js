// Every page: the light/dark toggle, the permalink copy button and the info notes.
import { all, closest } from "./dom.js";

const root = document.documentElement;
const systemDark = matchMedia("(prefers-color-scheme: dark)");

/** The visitor's choice if they have made one, otherwise the system's. */
function isDark() {
  return root.dataset.theme ? root.dataset.theme === "dark" : systemDark.matches;
}

/** The toggle shows the current mode and is labelled with the mode a click switches to. */
function labelToggles() {
  for (const button of all("[data-mode]")) {
    const label = (isDark() ? button.dataset.labelLight : button.dataset.labelDark) ?? "";
    button.setAttribute("aria-label", label);
    button.title = label;
  }
}

function toggleTheme() {
  const theme = isDark() ? "light" : "dark";
  root.dataset.theme = theme;
  // Shared with the other arcana.land sites.
  const domain = /(^|\.)arcana\.land$/.test(location.hostname) ? "; domain=arcana.land" : "";
  document.cookie = `theme=${theme}; path=/; max-age=31536000; samesite=lax${domain}`;
  labelToggles();
}

addEventListener("pageshow", (event) => {
  const theme = event.persisted &&
    /(?:^|; )theme=(light|dark)(?:;|$)/.exec(document.cookie)?.[1];
  if (theme) {
    root.dataset.theme = theme;
    labelToggles();
  }
});

/** @param {HTMLElement} button */
async function copyPermalink(button) {
  // Only pages served over HTTPS or from localhost have a clipboard
  if (!navigator.clipboard) return;
  await navigator.clipboard.writeText(button.dataset.copy ?? "");
  button.classList.add("done");
  setTimeout(() => button.classList.remove("done"), 1400);
}

// The buttons that open a note: an icon, or the word that the note explains
const NOTED = ".info, .term";

/**
 * A button's note. The button opens it by itself on a tap or a key; hovering is added here.
 * @param {HTMLElement} button
 */
function noteOf(button) {
  return document.getElementById(button.getAttribute("popovertarget") ?? "");
}

document.addEventListener("pointerover", (event) => {
  const button = closest(event, NOTED);
  if (!button || event.pointerType !== "mouse") return;
  const note = noteOf(button);
  if (note && !note.matches(":popover-open")) note.showPopover({ source: button });
});

document.addEventListener("pointerout", (event) => {
  if (event.pointerType !== "mouse") return;
  const from = closest(event, `${NOTED}, .note`);
  if (!from) return;
  const note = from.matches(".note") ? from : noteOf(from);
  const to = event.relatedTarget instanceof Element ? event.relatedTarget : null;
  const entered = to?.closest(`${NOTED}, .note`);
  const stays = entered instanceof HTMLElement &&
    (entered === note || noteOf(entered) === note);
  if (note?.matches(":popover-open") && !stays) note.hidePopover();
});

// What pressed last. Safari on iOS says that a tap's click came from a mouse, but not its press
let pressedWith = "";
document.addEventListener("pointerdown", (event) => {
  pressedWith = event.pointerType;
}, { capture: true });

document.addEventListener("click", (event) => {
  // A mouse has already opened the note by hovering, so its click mustn't close it. A click from
  // the keyboard has no detail
  if (closest(event, NOTED) && event.detail > 0 && pressedWith === "mouse") {
    event.preventDefault();
  }
  if (closest(event, "[data-mode]")) toggleTheme();
  const copyButton = closest(event, "[data-copy]");
  if (copyButton) copyPermalink(copyButton);
});
systemDark.addEventListener("change", labelToggles);
labelToggles();
