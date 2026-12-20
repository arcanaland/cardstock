// Every page: the light/dark toggle and the permalink copy button.
// The toggle shows the mode a click switches to; the choice is kept in localStorage.
const isDark = () => document.documentElement.dataset.theme === "dark" ||
  (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);

function labelMode() {
  for (const b of document.querySelectorAll("[data-mode]")) {
    const label = isDark() ? b.dataset.labelLight : b.dataset.labelDark;
    b.setAttribute("aria-label", label);
    b.title = label;
  }
}

const DONE_ICON = `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12 5 5 9-10"/></svg>`;

document.addEventListener("click", ev => {
  const mode = ev.target.closest("[data-mode]");
  if (mode) {
    const next = isDark() ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch {}
    labelMode();
    return;
  }
  const c = ev.target.closest("[data-copy]");
  if (c) {
    const was = c.innerHTML;
    navigator.clipboard?.writeText(c.dataset.copy).then(() => {
      c.innerHTML = DONE_ICON; c.classList.add("done");
      setTimeout(() => { c.innerHTML = was; c.classList.remove("done"); }, 1400);
    });
  }
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", labelMode);
labelMode();
