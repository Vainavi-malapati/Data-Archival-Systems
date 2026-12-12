// Pending-approval page for newly registered users.
import { apiGet, apiSend } from "../api/client.js";

const text = document.getElementById("pending-text");

async function check() {
  const r = await apiGet("/api/v1/auth/me");
  if (!r.ok || !r.data.authenticated) return window.location.assign("/app/login.html");
  if (r.data.approved) return window.location.assign("/app/overview.html");
  text.textContent = `Signed in as ${r.data.email} (${r.data.display_name}). Role: ${r.data.role}, not yet approved.`;
}

document.getElementById("check-now").addEventListener("click", check);
document.getElementById("sign-out").addEventListener("click", async () => {
  await apiSend("POST", "/api/v1/auth/logout", {});
  window.location.assign("/app/login.html");
});
check();
setInterval(check, 15000);
