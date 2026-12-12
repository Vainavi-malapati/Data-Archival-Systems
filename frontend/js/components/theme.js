// Light/dark theme toggle (docs/DESIGN.md §8). Initial theme is applied by js/theme-init.js.
import { clear, icon } from "./dom.js";

const STORAGE_KEY = "archivaliq.theme";

export function currentTheme() {
  return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
}

export function applyTheme(theme) {
  document.documentElement.setAttribute("data-theme", theme);
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    /* storage unavailable (private mode); theme still applies for this page */
  }
}

/** Wire a button to toggle the theme; aria-pressed reflects dark mode. */
export function initThemeToggle(button) {
  const render = () => {
    const dark = currentTheme() === "dark";
    button.setAttribute("aria-pressed", String(dark));
    button.setAttribute("aria-label", "Dark theme");
    button.title = dark ? "Switch to light theme" : "Switch to dark theme";
    clear(button).append(icon(dark ? "sun" : "moon"));
  };
  button.addEventListener("click", () => {
    applyTheme(currentTheme() === "dark" ? "light" : "dark");
    render();
  });
  render();
}
