// The index: sort each group of the table of decks in place (moving the rows, inside a view transition).
const reduceMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const byYear = dir => (a, b) => {
  const ya = a.dataset.year, yb = b.dataset.year;
  return (!ya) - (!yb) || dir * ((+ya || 0) - (+yb || 0)) || a.dataset.title.localeCompare(b.dataset.title);
};
const CMP = {
  // decks with no recorded tradition last
  tradition: (a, b) => (!a.dataset.tradition) - (!b.dataset.tradition) ||
    a.dataset.tradition.localeCompare(b.dataset.tradition) || a.dataset.title.localeCompare(b.dataset.title),
  title: (a, b) => a.dataset.title.localeCompare(b.dataset.title),
  oldest: byYear(1), newest: byYear(-1),
};
function sortIndex(by) {
  for (const box of document.querySelectorAll(".ixbox")) {
    // only the decks: a group's heading row, if it has one, stays first
    for (const n of [...box.querySelectorAll(".ixi")].sort(CMP[by])) {
      try { box.moveBefore ? box.moveBefore(n, null) : box.appendChild(n); } catch { box.appendChild(n); }
    }
  }
}
document.addEventListener("change", ev => {
  if (!ev.target.matches("[data-ixsort]")) return;
  const run = () => sortIndex(ev.target.value);
  document.startViewTransition && !reduceMotion() ? document.startViewTransition(run) : run();
});
