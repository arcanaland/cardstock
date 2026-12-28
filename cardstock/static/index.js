// The index: sort each group of the table of decks in place.
import { all, allowsMotion, need } from "./dom.js";

/** @typedef {(a: HTMLElement, b: HTMLElement) => number} Comparator */

/**
 * Compare rows by one of their data attributes, those without it last.
 * @param {string} name
 * @param {Comparator} compare
 * @returns {Comparator}
 */
function missingLast(name, compare) {
  return (a, b) => Number(!a.dataset[name]) - Number(!b.dataset[name]) || compare(a, b);
}

/**
 * @param {string} name
 * @returns {Comparator}
 */
function byText(name) {
  return (a, b) => (a.dataset[name] ?? "").localeCompare(b.dataset[name] ?? "");
}

const byTitle = byText("title");
const byTradition = byText("tradition");
/** @type {Comparator} */
const byYear = (a, b) => Number(a.dataset.year) - Number(b.dataset.year);
/** @type {Comparator} */
const byCards = (a, b) => Number(a.dataset.cards) - Number(b.dataset.cards);

/**
 * The options of the sort menu. The names are SORTS in render.py.
 * @type {Record<string, Comparator>}
 */
const SORTS = {
  tradition: missingLast("tradition", (a, b) => byTradition(a, b) || byTitle(a, b)),
  title: byTitle,
  oldest: missingLast("year", (a, b) => byYear(a, b) || byTitle(a, b)),
  newest: missingLast("year", (a, b) => byYear(b, a) || byTitle(a, b)),
  cards: (a, b) => byCards(b, a) || byTitle(a, b), // most first
};

/** @param {string} name */
function sortTable(name) {
  for (const group of all(".ixbox")) {
    // Only the decks move, so a group's heading row stays first
    group.append(...all(".ixi", group).sort(SORTS[name]));
  }
}

// The menu is there only when the table is
if (document.querySelector("[data-ixsort]")) {
  const menu = need("[data-ixsort]", HTMLSelectElement);
  menu.addEventListener("change", () => {
    if ("startViewTransition" in document && allowsMotion()) {
      document.startViewTransition(() => sortTable(menu.value));
    } else sortTable(menu.value);
  });
}
