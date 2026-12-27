// Every page: the light/dark toggle and the permalink copy button.
// The toggle shows the current mode and is labelled with the mode a click switches to; the
// choice is kept in localStorage.
const isDark = () => document.documentElement.dataset.theme === "dark" ||
  (!document.documentElement.dataset.theme && matchMedia("(prefers-color-scheme: dark)").matches);

function labelMode() {
  for (const b of document.querySelectorAll("[data-mode]")) {
    const label = isDark() ? b.dataset.labelLight : b.dataset.labelDark;
    b.setAttribute("aria-label", label);
    b.title = label;
  }
}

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
    navigator.clipboard?.writeText(c.dataset.copy).then(() => {
      c.classList.add("done");
      setTimeout(() => c.classList.remove("done"), 1400);
    });
  }
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", labelMode);
labelMode();
