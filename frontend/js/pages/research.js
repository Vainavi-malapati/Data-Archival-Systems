// Research laboratory: configure and run baseline-comparison experiments as background jobs.
import { apiGet, apiSend } from "../api/client.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, field, fmt, notice, showEmpty, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "research" });
const root = document.getElementById("page-root");
const listBox = el("div");
const name = el("input", { class: "input", id: "exp-name", value: "Baseline comparison", maxlength: "120" });
const seeds = el("input", { class: "input", id: "exp-seeds", value: "101, 102, 103" });
const objects = el("input", { class: "input", id: "exp-objects", type: "number", value: "300", min: "50", max: "500" });
const days = el("input", { class: "input", id: "exp-days", type: "number", value: "180", min: "150", max: "365" });
const run = button("Run experiment", { icon: "flask-conical", kind: "primary", testid: "run-experiment", admin: true });

run.addEventListener("click", async () => {
  const s = seeds.value.split(",").map((x) => parseInt(x.trim(), 10)).filter((x) => Number.isInteger(x));
  if (!s.length || s.length > 5) return toast("Enter 1–5 integer seeds", "error");
  const r = await apiSend("POST", "/api/v1/experiments", { name: name.value, seeds: s, num_objects: Number(objects.value), days: Number(days.value) });
  if (!r.ok) return toast(r.error.message, "error");
  toast("Experiment queued on the background worker");
  load();
});

root.append(
  card("Experiment design", "flask-conical", [
    el("p", { class: "muted", text: "Each seed generates an independent SYNTHETIC evaluation workload. All strategies replay identical workloads from the same initial state (all objects in STANDARD), with the same pricing assumptions, current policies and horizon. The ArchivalIQ forecaster is trained on a separate synthetic workload (seed 9001) so no strategy sees future accesses of evaluated objects. Costs are simulated, not measured AWS charges." }),
    table([{ label: "Code", render: (x) => x[0] }, { label: "Strategy", render: (x) => x[1] }], [
      ["B1", "All objects retained in S3 Standard"], ["B2", "Fixed age-based lifecycle (30 d → Standard-IA, 90 d → Glacier)"],
      ["B3", "Inactivity-based (30/90 days idle; promote to Standard on access)"], ["B4", "Access-frequency threshold (trailing 30-day count)"],
      ["B5", "ArchivalIQ: forecast + expected cost + Policy Shield + anti-thrashing, event-driven"],
      ["A1", "Ablation: ArchivalIQ without migration cooldown / minimum residency"], ["A2", "Ablation: ArchivalIQ without the Policy Shield"],
      ["A3", "Ablation: ArchivalIQ with a heuristic forecast (no ML, no uncertainty gate)"]]),
    notice("warn", "Base-paper strategy not included", "The Motta et al. (2026) multiclass method is not reproduced here; its dataset licence is unresolved and no faithful reproduction is claimed."),
    el("div", { class: "form-grid" }, [field("Name", name), field("Seeds (comma-separated)", seeds), field("Objects per workload", objects), field("Days", days), run]),
    el("p", { class: "muted", text: "Runtime is roughly 1–3 minutes for 3 seeds × 300 objects on a laptop (one worker, bounded CPU)." }),
  ]),
  card("Experiments", "list-checks", [listBox]),
);

let timer;
async function load() {
  clearTimeout(timer);
  if (!listBox.childElementCount) showLoading(listBox);
  const r = await apiGet("/api/v1/experiments");
  if (!r.ok) return showError(listBox, r, load);
  const items = r.data.items;
  if (!items.length) return showEmpty(listBox, "No experiments yet", "Run the baseline comparison above.");
  clear(listBox).append(table([
    { label: "Name", render: (e) => e.name },
    { label: "Status", render: (e) => badge(e.status, e.status === "succeeded" ? "badge--ok" : e.status === "failed" ? "badge--error" : "badge--warn") },
    { label: "Progress", render: (e) => (e.status === "running" || e.status === "queued" ? `${Math.round((e.progress || 0) * 100)}%` : "—") },
    { label: "Seeds", render: (e) => e.config.seeds.join(", ") },
    { label: "Ranking (lowest cost first)", render: (e) => (e.ranking ? e.ranking.join(" < ") : e.error || "—") },
    { label: "Created", render: (e) => fmt.dt(e.created_at) },
    { label: "", render: (e) => (e.status === "succeeded" ? el("a", { class: "btn btn--secondary", href: `/app/results.html?id=${encodeURIComponent(e.id)}`, text: "View results" }) : "—") },
  ], items));
  if (items.some((e) => e.status === "running" || e.status === "queued")) timer = setTimeout(load, 2000);
}

load();
