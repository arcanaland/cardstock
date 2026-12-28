// The index: sort each group of the table of decks in place, by its column headings.
import { all, allowsMotion } from "./dom.js";

// The columns of numbers, which go highest first on the first press
const NUMBERS = new Set(["year", "cards"]);

/**
 * Compare rows by the data attribute `key`: those without it last whichever the
 * direction, and ties by title.
 * @param {string} key
 * @param {boolean} descending
 * @returns {(a: HTMLElement, b: HTMLElement) => number}
 */
function comparator(key, descending) {
  const sign = descending ? -1 : 1;
  return (a, b) => {
    const [x, y] = [a.dataset[key] ?? "", b.dataset[key] ?? ""];
    const order = NUMBERS.has(key) ? Number(x) - Number(y) : x.localeCompare(y);
    return Number(!x) - Number(!y) || sign * order ||
      (a.dataset.title ?? "").localeCompare(b.dataset.title ?? "");
  };
}

/**
 * @param {string} key
 * @param {boolean} descending
 */
function sortTable(key, descending) {
  for (const group of all(".ixbox")) {
    // Only the decks move, so a group's heading row stays first
    group.append(...all(".ixi", group).sort(comparator(key, descending)));
  }
}

const buttons = all(".ixtable [data-sort]");
for (const button of buttons) {
  button.addEventListener("click", () => {
    const key = button.dataset.sort ?? "";
    const heading = button.closest("th");
    const current = heading?.getAttribute("aria-sort");
    const descending = current ? current === "ascending" : NUMBERS.has(key);
    // Now and not in the transition, so a quick second press sees it
    for (const other of buttons) other.closest("th")?.removeAttribute("aria-sort");
    heading?.setAttribute("aria-sort", descending ? "descending" : "ascending");
    if ("startViewTransition" in document && allowsMotion()) {
      document.startViewTransition(() => sortTable(key, descending));
    } else sortTable(key, descending);
  });
}
