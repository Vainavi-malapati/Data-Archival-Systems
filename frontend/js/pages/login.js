// Sign-in page: posts credentials to /api/v1/auth/login (HttpOnly session cookie is set by the server).
import { apiSend } from "../api/client.js";
import { clear } from "../components/dom.js";
import { renderModeBanner } from "../components/shell.js";
import { initThemeToggle } from "../components/theme.js";
import { notice } from "../components/ui.js";

initThemeToggle(document.getElementById("theme-toggle"));
renderModeBanner(document.getElementById("mode-banner"));

const form = document.getElementById("login-form");
const errorBox = document.getElementById("login-error");
const submit = document.getElementById("login-submit");

function safeNext() {
  const next = new URLSearchParams(window.location.search).get("next") || "";
  // Only same-site relative paths are allowed (prevents open redirects).
  return next.startsWith("/app/") && !next.startsWith("//") ? next : "/app/overview.html";
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clear(errorBox);
  const email = form.email.value.trim();
  const password = form.password.value;
  if (!email || !password) {
    errorBox.append(notice("error", "Enter your email and password", null));
    return;
  }
  submit.disabled = true;
  const r = await apiSend("POST", "/api/v1/auth/login", { email, password });
  submit.disabled = false;
  if (r.ok) {
    window.location.assign(safeNext());
    return;
  }
  form.password.value = "";
  errorBox.append(notice("error", "Sign-in failed", r.error.message));
});
