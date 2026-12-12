// Audit log viewer (read-only).
import { apiGet, qs } from "../api/client.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { field, fmt, openDialog, pager, showEmpty, showError, showLoading, table, button } from "../components/ui.js";

mountShell({ pageId: "audit" });
const root = document.getElementById("page-root");
const state = { action: "", page: 1, page_size: 50 };
const filter = el("select", { class: "select", id: "action-filter" }, [["", "All actions"], ["migration", "Migrations"], ["recommendation", "Recommendations"], ["policy", "Policies"],
  ["dataset", "Datasets"], ["model", "Models"], ["simulator", "Simulator"], ["experiment", "Experiments"], ["restore", "Restores"], ["worker", "Worker"]].map(([v, t]) => el("option", { value: v, text: t })));
const box = el("div");
filter.addEventListener("change", () => { state.action = filter.value; state.page = 1; load(); });
root.append(el("div", { class: "form-grid" }, [field("Action", filter)]), box);

async function load() {
  showLoading(box);
  const r = await apiGet(`/api/v1/audit-logs${qs(state)}`);
  if (!r.ok) return showError(box, r, load);
  if (!r.data.items.length) return showEmpty(box, "No audit entries", "Actions will appear here.");
  clear(box).append(table([
    { label: "Time", render: (a) => fmt.dt(a.occurred_at) },
    { label: "Action", render: (a) => el("span", { class: "tag", text: a.action }) },
    { label: "Actor", render: (a) => `${a.actor_type}: ${a.actor_label || "—"}` },
    { label: "Target", render: (a) => (a.target_type ? `${a.target_type} ${a.target_id ? a.target_id.slice(0, 8) : ""}` : "—") },
    { label: "Outcome", render: (a) => a.outcome },
    { label: "", render: (a) => button("Details", { icon: "eye", onClick: () => openDialog(`Audit ${a.id}: ${a.action}`, el("pre", { class: "mono", text: JSON.stringify(a.details, null, 2) })) }) },
  ], r.data.items), pager(r.data.total, state.page, state.page_size, (p) => { state.page = p; load(); }));
}

load();
