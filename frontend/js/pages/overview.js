// Overview dashboard: every value comes from /api/v1/dashboard/summary.
import { apiGet, apiSend } from "../api/client.js";
import { CLASS_COLORS, canvasBox, chart } from "../components/charts.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, fmt, kpi, notice, pollJob, showEmpty, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "overview" });
const root = document.getElementById("page-root");
const actions = document.getElementById("page-actions");

async function generateDemo(btn) {
  btn.disabled = true;
  const r = await apiSend("POST", "/api/v1/datasets/demo", { seed: 20261212, num_objects: 300, days: 180, train: true });
  if (!r.ok) {
    toast(r.error.message, "error");
    btn.disabled = false;
    return;
  }
  showLoading(root, "Generating synthetic dataset, training forecasting models and generating recommendations…");
  const job = await pollJob(r.data.job_id);
  if (job.status !== "succeeded") toast(`Generation failed: ${job.last_error || job.error?.message}`, "error");
  load();
}

async function load() {
  clear(actions).append(button("Refresh", { icon: "refresh-cw", onClick: load }));
  showLoading(root);
  const r = await apiGet("/api/v1/dashboard/summary");
  if (!r.ok) return showError(root, r, load);
  const d = r.data;
  if (!d.dataset) {
    const b = button("Generate demo dataset", { icon: "play", kind: "primary", testid: "generate-demo", admin: true });
    b.addEventListener("click", () => generateDemo(b));
    return showEmpty(root, "No dataset loaded", "Generate the seeded synthetic demonstration workload (300 objects, 180 days) to begin.", b);
  }
  clear(root);
  const recs = d.recommendations;
  const n = (k) => recs[k]?.count ?? 0;
  root.append(
    el("div", { class: "row" }, [
      badge(`Data: ${d.labels.data}`, "badge--warn", "database"),
      badge("Costs: simulated", "", "calculator"),
      badge("Savings: estimated, not measured", "", "info"),
      el("span", { class: "muted", text: d.dataset.name }),
    ]),
    el("div", { class: "kpis" }, [
      kpi("Monitored objects", fmt.num(d.objects), d.dataset.provenance, "kpi-objects"),
      kpi("Total storage volume", fmt.bytes(d.total_bytes), "sum of object sizes", "kpi-volume"),
      kpi("Processed access events", fmt.num(d.events.total), `${fmt.num(d.events.by_source.live_simulator || 0)} live simulated`, "kpi-events"),
      kpi("Pending transitions", fmt.num(n("TRANSITION")), "awaiting approval", "kpi-pending"),
      kpi("Blocked by Policy Shield", fmt.num(n("BLOCKED")), `${fmt.num(n("DEFER"))} deferred · ${fmt.num(n("KEEP"))} keep`, "kpi-blocked"),
      kpi("Estimated potential savings", fmt.usd(d.potential_savings_horizon_usd, 2), `expected, over ${d.savings_horizon_days}-day horizon`, "kpi-savings"),
      kpi("Simulated migrations", fmt.num(d.simulated_migrations.count), `simulated cost ${fmt.usd(d.simulated_migrations.simulated_cost_usd)}`, "kpi-migrations"),
      kpi("Forecasting model", d.model ? d.model.selected.p30.replace("_", " ") : "not trained",
        d.model ? `30-day PR-AUC ${fmt.num(d.model.p30_test.pr_auc, 3)} · Brier ${fmt.num(d.model.p30_test.brier, 3)} (test)` : "train in Access intelligence", "kpi-model"),
    ]),
  );
  const dist = card("Storage-class distribution", "hard-drive", []);
  const { wrap, canvas } = canvasBox("Storage-class distribution by stored bytes");
  dist.append(wrap);
  const outc = card("Current recommendation outcomes", "list-checks", []);
  const o2 = canvasBox("Recommendation outcomes");
  outc.append(o2.wrap);
  root.append(el("div", { class: "grid-2" }, [dist, outc]));
  chart(canvas, {
    type: "doughnut",
    data: { labels: d.class_distribution.map((c) => `${c.storage_class} (${c.objects} objects)`),
      datasets: [{ data: d.class_distribution.map((c) => c.bytes / 2 ** 40), backgroundColor: d.class_distribution.map((c) => CLASS_COLORS[c.storage_class]) }] },
    options: { plugins: { tooltip: { callbacks: { label: (ctx) => `${ctx.label}: ${ctx.parsed.toFixed(2)} TB` } } } },
  });
  const order = ["TRANSITION", "KEEP", "DEFER", "BLOCKED"];
  chart(o2.canvas, {
    type: "bar",
    data: { labels: order, datasets: [{ label: "Objects", data: order.map(n), backgroundColor: ["#2563eb", "#16a34a", "#d97706", "#dc2626"] }] },
    options: { plugins: { legend: { display: false } } },
  });
  root.append(card("Recent activity (audit log)", "scroll-text", [
    d.recent_activity.length
      ? table([
        { label: "Time", render: (a) => fmt.dt(a.occurred_at) },
        { label: "Action", render: (a) => el("span", { class: "tag", text: a.action }) },
        { label: "Actor", render: (a) => a.actor_label || "system" },
        { label: "Outcome", render: (a) => a.outcome },
      ], d.recent_activity)
      : notice("warn", "No activity yet", null),
  ]));
}

load();
