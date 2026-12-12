// Password reset with a one-time token from the URL. The token is removed from the address bar.
import { apiSend } from "../api/client.js";
import { clear } from "../components/dom.js";
import { checkPair, initToggles } from "../components/password.js";
import { notice } from "../components/ui.js";

const token = new URLSearchParams(window.location.search).get("token") || "";
history.replaceState(null, "", "/app/reset.html"); // keep the token out of history and screenshots
const status = document.getElementById("form-status");
const form = document.getElementById("reset-form");
const pw = document.getElementById("new-password");
const confirm = document.getElementById("confirm-password");
initToggles();
if (!token) {
  status.append(notice("error", "Missing reset token", "Open the full link you received, or request a new one from the sign-in page."));
  form.hidden = true;
}
pw.addEventListener("input", () => checkPair(pw, confirm));
confirm.addEventListener("input", () => checkPair(pw, confirm));

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  clear(status);
  if (!checkPair(pw, confirm)) return;
  const btn = document.getElementById("reset-submit");
  btn.disabled = true;
  btn.textContent = "Updating…";
  const r = await apiSend("POST", "/api/v1/auth/reset", { token, password: pw.value });
  btn.disabled = false;
  btn.textContent = "Update password";
  if (r.ok) {
    form.hidden = true;
    status.append(notice("ok", "Password updated", r.data.status));
    const a = document.createElement("a");
    a.className = "btn btn--primary auth__submit";
    a.href = "/app/login.html";
    a.textContent = "Go to sign in";
    status.append(a);
  } else {
    status.append(notice("error", "Could not reset password", r.error.message));
  }
});
