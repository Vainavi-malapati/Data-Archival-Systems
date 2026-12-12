// Results & reports: actual outputs of executed experiments, figures and exports.
import { apiGet } from "../api/client.js";
import { PALETTE, canvasBox, chart } from "../components/charts.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { card, field, fmt, getParam, notice, showEmpty, showError, showLoading, table } from "../components/ui.js";

mountShell({ pageId: "results" });
const root = document.getElementById("page-root");
const actions = document.getElementById("page-actions");
const COMPONENTS = ["storage", "requests", "retrieval", "restore", "transition", "early_exit", "commitment"];

async function render(id) {
  showLoading(root);
  const r = await apiGet(`/api/v1/experiments/${encodeURIComponent(id)}`);
  if (!r.ok) return showError(root, r, () => render(id));
  const e = r.data;
  if (e.status !== "succeeded") return showEmpty(root, `Experiment ${e.status}`, e.error || "Results appear when the experiment finishes.");
  const res = e.results;
  const s = res.summary;
  // JSONB does not preserve key order: show baselines B1..B5 first, then ablations A1..A3.
  const codes = Object.keys(s).sort((a, b) => (a[0] === b[0] ? a.localeCompare(b) : a[0] === "B" ? -1 : 1));
  const base = `/api/v1/experiments/${e.id}/files`;
  clear(root);
  root.append(
    notice("warn", "Synthetic workloads · simulated costs", `${res.disclaimer} Pricing: ${res.pricing.label}. Seeds ${res.config.seeds.join(", ")}; ${res.config.num_objects} objects × ${res.config.days} days; replay from day ${res.config.start_day}, decisions every ${res.config.decision_interval_days} days. Code ${res.code_commit || "unknown"} · runtime ${res.runtime_seconds} s.`),
    el("div", { class: "row" }, [
      el("a", { class: "btn btn--primary", href: `${base}/summary.csv`, download: "", text: "Download summary CSV" }),
      el("a", { class: "btn btn--secondary", href: `${base}/runs.csv`, download: "", text: "Download per-run CSV" }),
      el("a", { class: "btn btn--secondary", href: `${base}/results.json`, download: "", text: "Download full JSON" }),
    ]),
    card("Strategy comparison (mean ± std over seeds)", "chart-column", [table([
      { label: "Code", render: (c) => c },
      { label: "Strategy", render: (c) => s[c].strategy },
      { label: "Total cost (USD)", num: true, render: (c) => `${fmt.num(s[c].total_cost.mean, 2)} ± ${fmt.num(s[c].total_cost.std, 2)}` },
      { label: "Savings vs B1", num: true, render: (c) => `${fmt.num(s[c].relative_savings_vs_B1_pct.mean, 1)}%` },
      { label: "Migrations", num: true, render: (c) => fmt.num(s[c].metrics.migrations.mean, 1) },
      { label: "Reversals", num: true, render: (c) => fmt.num(s[c].metrics.reversals.mean, 1) },
      { label: "Unexpected archived accesses", num: true, render: (c) => fmt.num(s[c].metrics.unexpected_archived_accesses.mean, 1) },
      { label: "SLA violations", num: true, render: (c) => fmt.num(s[c].metrics.sla_violations.mean, 1) },
      { label: "Policy violations", num: true, render: (c) => fmt.num(s[c].metrics.policy_violations.mean, 1) },
    ], codes, { caption: "Strategy comparison" })]),
  );
  const totals = canvasBox("Total simulated cost by strategy");
  const comps = canvasBox("Cost components by strategy");
  root.append(el("div", { class: "grid-2" }, [card("Total simulated cost", "chart-column", [totals.wrap]), card("Cost-component breakdown", "chart-column", [comps.wrap])]));
  chart(totals.canvas, { type: "bar", data: { labels: codes, datasets: [{ label: "Mean total cost (USD)", data: codes.map((c) => s[c].total_cost.mean),
    backgroundColor: codes.map((c) => (c === "B5" ? "#0d9488" : "#94a3b8")) }] }, options: { plugins: { legend: { display: false } } } });
  chart(comps.canvas, { type: "bar", data: { labels: codes, datasets: COMPONENTS.map((k, i) => ({ label: k, data: codes.map((c) => s[c].costs[k].mean), backgroundColor: PALETTE[i % PALETTE.length] })) },
    options: { scales: { x: { stacked: true }, y: { stacked: true } } } });

  const fm = res.forecaster.test_metrics;
  root.append(card(`Forecaster used by B5/A1/A2 (${res.forecaster.version}, trained on independent seed ${res.forecaster.trained_on_seed})`, "brain", [
    table([
      { label: "Model", render: (m) => m.replaceAll("_", " ") },
      { label: "7-day PR-AUC", num: true, render: (m) => fmt.num(fm.p7[m]?.pr_auc, 3) },
      { label: "7-day Brier", num: true, render: (m) => fmt.num(fm.p7[m]?.brier, 3) },
      { label: "30-day PR-AUC", num: true, render: (m) => fmt.num(fm.p30[m]?.pr_auc, 3) },
      { label: "30-day Brier", num: true, render: (m) => fmt.num(fm.p30[m]?.brier, 3) },
      { label: "30-day F1", num: true, render: (m) => fmt.num(fm.p30[m]?.f1, 3) },
    ], ["recency_heuristic", "moving_average", "logistic_regression", "random_forest"]),
    el("p", { class: "muted", text: `Selected: 7-day ${fm.p7.selected}, 30-day ${fm.p30.selected} (by validation Brier score).` }),
  ]));

  const figs = await apiGet(`${base}/figures.json`);
  const captions = figs.ok ? figs.data.captions : {};
  const gallery = el("div", { class: "figures" });
  for (const [file, caption] of Object.entries(captions)) {
    gallery.append(el("figure", {}, [el("a", { href: `${base}/${file}`, target: "_blank", rel: "noopener" }, [el("img", { src: `${base}/${file}`, alt: caption, loading: "lazy" })]),
      el("figcaption", { text: `${caption} (experiment ${e.id.slice(0, 8)}; PNG, 200 dpi)` })]));
  }
  root.append(card("Publication figures (generated from this experiment's outputs)", "chart-column", [gallery]));
}

async function init() {
  showLoading(root);
  const r = await apiGet("/api/v1/experiments");
  if (!r.ok) return showError(root, r, init);
  const done = r.data.items.filter((e) => e.status === "succeeded");
  if (!done.length) return showEmpty(root, "No completed experiments", "Run an experiment in the Research laboratory.", el("a", { class: "btn btn--primary", href: "/app/research.html", text: "Open Research laboratory" }));
  const picker = el("select", { class: "select", id: "experiment-picker" }, done.map((e) => el("option", { value: e.id, text: `${e.name} · ${fmt.dt(e.finished_at)}` })));
  const wanted = getParam("id");
  picker.value = done.some((e) => e.id === wanted) ? wanted : done[0].id;
  picker.addEventListener("change", () => render(picker.value));
  clear(actions).append(field("Experiment", picker));
  render(picker.value);
}

init();
