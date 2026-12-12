// Recommendations: filter, inspect decision receipts, approve (simulated) or reject.
import { apiGet, apiSend, qs } from "../api/client.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, classBadge, field, fmt, getParam, notice, openDialog, outcomeBadge, pager, pollJob, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "recommendations" });
const root = document.getElementById("page-root");
const actions = document.getElementById("page-actions");
const state = { outcome: "", status: "current", q: "", page: 1, page_size: 20 };
const list = el("div", { class: "stack" });

const outcome = el("select", { class: "select", id: "outcome-filter" }, [["", "All outcomes"], ["TRANSITION", "Transition"], ["KEEP", "Keep"], ["DEFER", "Defer"], ["BLOCKED", "Blocked"]].map(([v, t]) => el("option", { value: v, text: t })));
const status = el("select", { class: "select", id: "status-filter" }, [["current", "Current"], ["pending", "Pending approval"], ["executed", "Executed (simulated)"], ["rejected", "Rejected"], ["failed", "Failed revalidation"], ["all", "All, including superseded"]].map(([v, t]) => el("option", { value: v, text: t })));
const search = el("input", { class: "input", type: "search", placeholder: "Search object keys…", "aria-label": "Search recommendations" });
outcome.addEventListener("change", () => { state.outcome = outcome.value; state.page = 1; load(); });
status.addEventListener("change", () => { state.status = status.value; state.page = 1; load(); });
let t;
search.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { state.q = search.value.trim(); state.page = 1; load(); }, 300); });
root.append(el("div", { class: "form-grid" }, [field("Outcome", outcome), field("Status", status), field("Search", search)]), list);

const regen = button("Regenerate all", { icon: "refresh-cw", testid: "regenerate", admin: true });
regen.addEventListener("click", async () => {
  regen.disabled = true;
  const r = await apiSend("POST", "/api/v1/recommendations/generate", {});
  if (!r.ok) {
    regen.disabled = false;
    return toast(r.error.message, "error");
  }
  const job = await pollJob(r.data.job_id);
  regen.disabled = false;
  toast(job.status === "succeeded" ? `Evaluated ${job.result.evaluated} objects` : `Failed: ${job.last_error}`);
  load();
});
actions.append(regen);

async function decide(rec, action, dialog) {
  let body = {};
  if (action === "reject") body = { note: dialog.querySelector("#reject-note")?.value || null };
  const r = await apiSend("POST", `/api/v1/recommendations/${rec.id}/${action}`, body);
  if (!r.ok) {
    toast(r.error.message, "error");
  } else if (action === "approve") {
    toast(r.data.executed ? `SIMULATED transition ${r.data.from} → ${r.data.to} executed (simulated cost ${fmt.usd(r.data.cost)})` : `Not executed: ${r.data.reason}`, r.data.executed ? "info" : "error");
  } else toast("Recommendation rejected");
  dialog.close();
  load();
}

async function showReceipt(recId) {
  const r = await apiGet(`/api/v1/recommendations/${encodeURIComponent(recId)}`);
  if (!r.ok) return toast(r.error.message, "error");
  const rec = r.data;
  const rc = rec.receipt;
  const body = [
    el("div", { class: "row" }, [outcomeBadge(rec.outcome), classBadge(rec.current_class), el("span", { text: "→" }), classBadge(rec.proposed_class),
      badge(rec.status, rec.status === "pending" ? "badge--info" : ""), el("span", { class: "muted", text: `trigger ${rec.trigger} · ${fmt.dt(rec.created_at)}` })]),
    el("p", { class: "mono", text: rec.key }),
    el("p", { class: "explain", text: rec.explanation, dataset: { testid: "receipt-explanation" } }),
    el("div", {}, rec.reason_codes.map((c) => el("span", { class: "tag", text: c }))),
    el("h3", { text: "Candidate storage classes (expected cost over the horizon, simulated)" }),
    table([
      { label: "Class", render: (c) => classBadge(c.cost.storage_class) },
      { label: "Storage", num: true, render: (c) => fmt.usd(Number(c.cost.storage) + Number(c.cost.metadata_overhead)) },
      { label: "Requests + retrieval", num: true, render: (c) => fmt.usd(Number(c.cost.requests) + Number(c.cost.retrieval)) },
      { label: "Restore", num: true, render: (c) => fmt.usd(c.cost.restore) },
      { label: "Transition", num: true, render: (c) => fmt.usd(c.cost.transition) },
      { label: "Early exit", num: true, render: (c) => fmt.usd(c.cost.early_exit) },
      { label: "Commitment", num: true, render: (c) => fmt.usd(c.cost.commitment_beyond_horizon) },
      { label: "Latency penalty", num: true, render: (c) => fmt.usd(c.cost.latency_penalty) },
      { label: "Total", num: true, render: (c) => fmt.usd(c.cost.objective) },
      { label: "Policy", render: (c) => badge(c.policy.outcome, c.policy.outcome === "ALLOW" ? "badge--ok" : c.policy.outcome === "DENY" ? "badge--error" : "badge--warn") },
    ], rc.candidates),
    el("h3", { text: "Policy Shield evaluations" }),
    table([
      { label: "Candidate", render: (x) => x.candidate },
      { label: "Validator", render: (x) => x.validator },
      { label: "Outcome", render: (x) => x.outcome },
      { label: "Message", render: (x) => x.message },
    ], rc.candidates.flatMap((c) => c.policy.results.map((v) => ({ candidate: c.cost.storage_class, ...v })))),
    el("h3", { text: "Rejected alternatives" }),
    table([{ label: "Class", render: (x) => x.storage_class }, { label: "Why rejected", render: (x) => x.reason }], rc.rejected_alternatives),
    el("p", { class: "muted", text: `Forecast: P(7 d) ${fmt.pct(rc.forecast.p7, 1)}, P(30 d) ${fmt.pct(rc.forecast.p30, 1)}, ${fmt.num(rc.forecast.expected_accesses_horizon, 1)} expected accesses over ${rc.policy.horizon_days} days, uncertainty ${fmt.num(rc.forecast.uncertainty, 3)}. Model ${rec.model_version} · pricing ${rec.pricing_version} (${rc.pricing.label}) · policy ${rec.policy_key} v${rec.policy_version} · expires ${fmt.dt(rec.expires_at)}.` }),
    rec.decision_note ? notice("warn", "Decision note", rec.decision_note) : null,
    el("details", {}, [el("summary", { text: "Raw decision receipt (JSON)" }), el("pre", { class: "mono", text: JSON.stringify(rc, null, 2) })]),
  ];
  let dialog;
  if (rec.status === "pending" && document.body.dataset.role !== "administrator") {
    body.push(notice("warn", "Approval requires an administrator", "Demo users can inspect receipts but cannot approve or reject."));
  } else if (rec.status === "pending") {
    const approve = button("Approve simulated transition", { icon: "check", kind: "primary", testid: "approve" });
    const reject = button("Reject", { icon: "x", kind: "danger", testid: "reject" });
    body.push(notice("warn", "Simulation only", "Approval revalidates the policy and object state, then records a SIMULATED transition. No AWS API is called."),
      field("Rejection note (optional)", el("input", { class: "input", id: "reject-note", maxlength: "500" })), el("div", { class: "row" }, [approve, reject]));
    approve.addEventListener("click", () => decide(rec, "approve", dialog));
    reject.addEventListener("click", () => decide(rec, "reject", dialog));
  }
  dialog = openDialog("Decision receipt", body);
}

async function load() {
  showLoading(list);
  const r = await apiGet(`/api/v1/recommendations${qs(state)}`);
  if (!r.ok) return showError(list, r, load);
  const d = r.data;
  clear(list);
  list.append(el("div", { class: "row" }, ["TRANSITION", "KEEP", "DEFER", "BLOCKED"].map((o) => el("span", { class: "row" }, [outcomeBadge(o), el("span", { class: "muted", text: fmt.num(d.counts?.[o] || 0) })]))));
  if (!d.items.length) return list.append(el("div", {}, [notice("warn", "No recommendations match", "Change the filters or generate the demo dataset.")]));
  list.append(table([
    { label: "Object", cls: "key", render: (x) => el("a", { href: `/app/object.html?id=${encodeURIComponent(x.object_id)}`, text: x.key }) },
    { label: "Outcome", render: (x) => outcomeBadge(x.outcome) },
    { label: "Change", render: (x) => `${x.current_class} → ${x.proposed_class}` },
    { label: "P(30 d)", num: true, render: (x) => fmt.pct(x.p30) },
    { label: "Expected savings", num: true, render: (x) => fmt.usd(x.savings) },
    { label: "Status", render: (x) => x.status },
    { label: "Reasons", render: (x) => el("span", {}, x.reason_codes.slice(0, 2).map((c) => el("span", { class: "tag", text: c }))) },
    { label: "", render: (x) => button(x.status === "pending" ? "Review" : "Receipt", { icon: "eye", kind: x.status === "pending" ? "primary" : "secondary", testid: "open-receipt", onClick: () => showReceipt(x.id) }) },
  ], d.items), pager(d.total, state.page, state.page_size, (p) => { state.page = p; load(); }));
}

load();
const initial = getParam("id");
if (initial) showReceipt(initial);
