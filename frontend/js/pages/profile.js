// User profile: account details, change password, sign out.
import { apiGet, apiSend } from "../api/client.js";
import { clear, el } from "../components/dom.js";
import { checkPair, initToggles, setMsg } from "../components/password.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, fmt, notice, showError, showLoading } from "../components/ui.js";

mountShell({ pageId: "profile" });
const root = document.getElementById("page-root");

function pwField(id, label, autocomplete, hint = "") {
  return el("label", { class: "field", for: id }, [
    el("span", { text: label }),
    el("span", { class: "pw" }, [
      el("input", { class: "input", id, type: "password", autocomplete, required: true, "aria-describedby": `${id}-msg` }),
      el("button", { class: "pw__toggle", type: "button", "data-toggle": id, "aria-label": "Show password", "aria-pressed": "false" }),
    ]),
    el("span", { class: "field-msg", id: `${id}-msg`, text: hint }),
  ]);
}

async function load() {
  showLoading(root);
  const r = await apiGet("/api/v1/auth/me");
  if (!r.ok || !r.data.authenticated) return showError(root, r, load);
  const u = r.data;
  clear(root);
  const dl = el("dl", { class: "kv" });
  for (const [k, v] of [["Name", u.display_name], ["Email", u.is_guest ? "— (guest session)" : u.email], ["Role", u.role],
    ["Access", u.role === "administrator" ? "Full administrator" : "Read-only, synthetic demo data"],
    ["Account created", fmt.dt(u.created_at)], ["Last sign-in", fmt.dt(u.last_login_at)]]) {
    dl.append(el("dt", { text: k }), el("dd", { text: v }));
  }
  const signOut = button("Sign out", { icon: "x", kind: "secondary", testid: "profile-logout", onClick: async () => {
    await apiSend("POST", "/api/v1/auth/logout", {});
    window.location.assign("/app/login.html");
  } });
  root.append(card("Account details", "shield-check", [
    el("div", { class: "row" }, [badge(u.role, u.role === "administrator" ? "badge--info" : ""), u.is_guest ? badge("Guest demo", "badge--warn") : null]),
    dl, el("div", { class: "row" }, [signOut]),
  ]));

  if (u.is_guest) {
    root.append(card("Password", "lock", [notice("warn", "Guest demo sessions have no password",
      "Guest sessions last 2 hours. Create a free account to keep a profile."),
      el("a", { class: "btn btn--primary", href: "/app/login.html#register", text: "Create an account" })]));
    return;
  }
  const status = el("div", { role: "alert" });
  const form = el("form", { class: "stack auth", id: "change-form", novalidate: true }, [
    pwField("current-password", "Current password", "current-password"),
    pwField("new-password", "New password", "new-password", "At least 10 characters, including a letter and a number."),
    pwField("confirm-password", "Confirm new password", "new-password"),
    el("button", { class: "btn btn--primary", type: "submit", id: "change-submit", text: "Change password" }),
  ]);
  root.append(card("Change password", "lock", [status, form]));
  initToggles(form);
  const cur = document.getElementById("current-password");
  const pw = document.getElementById("new-password");
  const cf = document.getElementById("confirm-password");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    clear(status);
    let ok = checkPair(pw, cf);
    if (!cur.value) { setMsg(cur, "Enter your current password."); ok = false; } else setMsg(cur, "");
    if (!ok) return;
    const btn = document.getElementById("change-submit");
    btn.disabled = true;
    btn.textContent = "Saving…";
    const res = await apiSend("POST", "/api/v1/auth/change-password", { current_password: cur.value, new_password: pw.value });
    btn.disabled = false;
    btn.textContent = "Change password";
    if (res.ok) {
      form.reset();
      for (const i of [cur, pw, cf]) setMsg(i, "");
      status.append(notice("ok", "Password changed", res.data.status));
    } else {
      status.append(notice("error", "Password not changed", res.error.message));
    }
  });
}

load();
