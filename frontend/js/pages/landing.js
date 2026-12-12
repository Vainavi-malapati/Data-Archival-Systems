// Landing page: shows the real operating mode from the API and links to available pages.
import { renderModeBanner } from "../components/shell.js";
import { initThemeToggle } from "../components/theme.js";

initThemeToggle(document.getElementById("theme-toggle"));
renderModeBanner(document.getElementById("mode-banner"));
