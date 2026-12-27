// Every page: the light/dark toggle and the permalink copy button.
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
  try {
    localStorage.setItem("theme", theme);
  } catch {
    // Storage is blocked: the choice lasts until the page is left
  }
  labelToggles();
}

/** @param {HTMLElement} button */
async function copyPermalink(button) {
  // Only pages served over HTTPS or from localhost have a clipboard
  if (!navigator.clipboard) return;
  await navigator.clipboard.writeText(button.dataset.copy ?? "");
  button.classList.add("done");
  setTimeout(() => button.classList.remove("done"), 1400);
}

document.addEventListener("click", (event) => {
  if (closest(event, "[data-mode]")) toggleTheme();
  const copyButton = closest(event, "[data-copy]");
  if (copyButton) copyPermalink(copyButton);
});
systemDark.addEventListener("change", labelToggles);
labelToggles();
