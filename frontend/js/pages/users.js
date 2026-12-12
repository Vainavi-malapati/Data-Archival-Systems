// Administrator user management: roles, approval, reset links, deactivation.
import { apiGet, apiSend, qs } from "../api/client.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, field, fmt, notice, showEmpty, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "users" });
const root = document.getElementById("page-root");
const filter = el("select", { class: "select", id: "user-filter" }, [["all", "All users"], ["pending", "Pending approval"]].map(([v, t]) => el("option", { value: v, text: t })));
const box = el("div", { class: "stack" });
filter.addEventListener("change", load);
root.append(el("div", { class: "form-grid" }, [field("Show", filter)]), box);

async function update(user, body, label) {
  const r = await apiSend("PATCH", `/api/v1/users/${user.id}`, body);
  if (!r.ok) return toast(r.error.message, "error");
  toast(`${user.email}: ${label}`);
  load();
}

async function resetLink(u) {
  if (!window.confirm(`Create a 30-minute, single-use password reset link for ${u.email}?`)) return;
  const r = await apiSend("POST", `/api/v1/users/${u.id}/reset-link`, {});
  if (!r.ok) return toast(r.error.message, "error");
  const url = window.location.origin + r.data.path;
  window.prompt(`Send this link to ${u.email} over a trusted channel. It expires in ${r.data.expires_minutes} minutes and works once.`, url);
  load();
}
function actions(u) {
  const out = [];
  if (u.is_guest) return el("span", { class: "muted", text: "Shared guest demo account" });
  if (!u.approved && u.role !== "administrator") out.push(button("Approve", { icon: "check", kind: "primary", testid: "approve-user", onClick: () => update(u, { approved: true }, "approved") }));
  if (u.approved && u.role === "viewer") out.push(button("Revoke approval", { icon: "x", onClick: () => update(u, { approved: false }, "approval revoked") }));
  if (u.role === "viewer") out.push(button("Make administrator", { icon: "shield-check", onClick: () => {
    if (window.confirm(`Give ${u.email} full administrator rights?`)) update(u, { role: "administrator" }, "now administrator");
  } }));
  if (u.role === "administrator" && !u.is_self) out.push(button("Make viewer", { onClick: () => update(u, { role: "viewer" }, "now viewer") }));
  if (u.is_active) out.push(button("Create reset link", { icon: "lock", testid: "reset-link", onClick: () => resetLink(u) }));
  if (!u.is_self) {
    out.push(u.is_active
      ? button("Deactivate", { kind: "danger", onClick: () => update(u, { is_active: false }, "deactivated") })
      : button("Reactivate", { onClick: () => update(u, { is_active: true }, "reactivated") }));
  }
  return el("div", { class: "row" }, out);
}

async function load() {
  showLoading(box);
  const [r, me] = await Promise.all([apiGet(`/api/v1/users${qs({ status: filter.value })}`), apiGet("/api/v1/auth/me")]);
  if (!r.ok) return showError(box, r, load);
  clear(box);
  box.append(r.data.pending
    ? notice("warn", `${r.data.pending} account(s) awaiting approval`, "Approved viewers can read organization data; only administrators can change it.")
    : notice("ok", "No accounts awaiting approval", null));
  if (!r.data.items.length) return showEmpty(box, "No users", "Nothing matches this filter.");
  const selfId = me.ok ? me.data.id : null;
  box.append(table([
    { label: "Name", render: (u) => u.display_name },
    { label: "Email", render: (u) => el("span", { class: "mono", text: u.email }) },
    { label: "Role", render: (u) => badge(u.role, u.role === "administrator" ? "badge--info" : "", u.role === "administrator" ? "shield-check" : "eye") },
    { label: "Status", render: (u) => (!u.is_active ? badge("Deactivated", "badge--error") : u.approved || u.role === "administrator" ? badge("Approved", "badge--ok") : badge("Pending", "badge--warn")) },
    { label: "Reset", render: (u) => (u.reset_requested_at ? badge(`Requested ${fmt.ago(u.reset_requested_at)}`, "badge--warn") : "") },
    { label: "Registered", render: (u) => fmt.dt(u.created_at) },
    { label: "Last sign-in", render: (u) => fmt.ago(u.last_login_at) },
    { label: "Actions", render: (u) => actions({ ...u, is_self: u.id === selfId }) },
  ], r.data.items, { rowTestId: "user-row" }));
}

load();
