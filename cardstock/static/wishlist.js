// The wishlist: the decks a visitor wants, kept in this browser and sent nowhere.
//
// A deck's page has a button for it. /wishlist/ is built with a hidden row for every deck, and this
// shows the ones on the list, so it builds no HTML and fetches nothing.
import { all, need } from "./dom.js";

/** Where localStorage has the list: a JSON array of deck UUIDs, in the order they were added. */
const KEY = "wishlist";

/** A link to a deck, by a name or a UUID. */
const LINK = /decks\.arcana\.land\/(?:id\/)?([\w-]+)/g;

const page = document.querySelector("#wishlist");
const buttons = all("[data-wish]");

/** @returns {string[]} */
function read() {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) ?? "[]");
    return Array.isArray(list) ? list.filter((id) => typeof id === "string") : [];
  } catch {
    return []; // Edited by hand, and not into JSON
  }
}

/** @param {string[]} list */
function save(list) {
  localStorage.setItem(KEY, JSON.stringify(list));
  show();
}

/**
 * The UUIDs of a button's deck: its own, then those of records merged into it.
 * @param {HTMLElement} button
 */
function idsOf(button) {
  return (button.dataset.wish ?? "").split(" ");
}

/** The buttons of the decks on the list, in the order they're now on the page. */
function wanted() {
  const list = new Set(read());
  return all("[data-wish]").filter((button) => idsOf(button).some((id) => list.has(id)));
}

/** @param {HTMLElement} button */
function toggle(button) {
  const ids = idsOf(button);
  const list = read();
  const others = list.filter((id) => !ids.includes(id));
  save(others.length < list.length ? others : [...list, ids[0]]);
}

function show() {
  const on = wanted();
  for (const button of buttons) {
    button.hidden = false;
    button.setAttribute("aria-pressed", String(on.includes(button)));
  }
  if (page) showPage(on);
}

/**
 * A deck taken off the list keeps its row until the page is next loaded, so it can be put back.
 * @param {HTMLElement[]} on
 */
function showPage(on) {
  for (const button of on) rowOf(button).hidden = false;
  const listed = buttons.some((button) => !rowOf(button).hidden);
  for (const id of ["#wish-table", "#wish-note"]) need(id, HTMLElement).hidden = !listed;
  for (const id of ["#wish-empty", "#wish-art"]) need(id, HTMLElement).hidden = listed;
  for (const id of ["#wish-copy", "#wish-export"]) need(id, HTMLElement).hidden = !on.length;
}

/** @param {HTMLElement} button */
function rowOf(button) {
  const row = button.closest("tr");
  if (!row) throw new Error("a wishlist button has no row");
  return row;
}

/** The list as text: a title and a link for each deck, in the order the table shows them. */
function asText() {
  const rows = wanted().map(rowOf);
  return rows.map(({ dataset }) => `${dataset.title}\n${dataset.link}\n`).join("\n");
}

function exportFile() {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([asText()], { type: "text/plain" }));
  link.download = "Arcana-Land-wishlist.txt";
  link.click(); // The URL isn't revoked, as Safari may still be reading it. It goes with the page
}

/**
 * Add the decks linked to in a text, whatever else is in it, and say how many there were.
 * @param {string} text
 */
function importText(text) {
  const missing = new Set(Array.from(text.matchAll(LINK), ([, name]) => name));
  const found = buttons.filter((button) => {
    const names = [...idsOf(button), ...(rowOf(button).dataset.names ?? "").split(" ")];
    // Every link to the deck is accounted for, not only the first
    return names.filter((name) => missing.delete(name)).length > 0;
  });
  const on = wanted();
  const added = found.filter((button) => !on.includes(button));
  save([...read(), ...added.map((button) => idsOf(button)[0])]);

  const status = need("#wish-status", HTMLElement);
  const said = [status.dataset.found?.replace("{found}", String(found.length))];
  if (missing.size) {
    said.push(status.dataset.missing?.replace("{missing}", String(missing.size)));
  }
  status.textContent = said.join(" ");
}

function start() {
  try {
    localStorage.getItem(KEY);
  } catch {
    // Storage is blocked, so the buttons stay hidden
    if (page) need("#wish-off", HTMLElement).hidden = false;
    return;
  }
  for (const button of buttons) button.addEventListener("click", () => toggle(button));
  if (page) {
    need("#wishlist", HTMLElement).hidden = false;
    const copy = need("#wish-copy", HTMLElement);
    // site.js then copies it
    copy.addEventListener("click", () => copy.dataset.copy = asText());
    need("#wish-export", HTMLElement).addEventListener("click", exportFile);
    const input = need("#wish-import", HTMLInputElement);
    input.addEventListener("change", async () => {
      const file = input.files?.[0];
      if (file) importText(await file.text());
      input.value = ""; // So that the same file can be chosen again
    });
  }
  addEventListener("storage", show); // Another tab changed it
  addEventListener("pageshow", show); // Back to a page the browser kept
  show();
}

start();
