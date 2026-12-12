// Access intelligence: model registry, actual evaluation metrics and per-object forecasts.
import { apiGet, apiSend, qs } from "../api/client.js";
import { canvasBox, chart } from "../components/charts.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, classBadge, fmt, notice, pager, pollJob, showEmpty, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "intelligence" });
const root = document.getElementById("page-root");
const actions = document.getElementById("page-actions");
const fstate = { sort: "p30", order: "desc", page: 1, page_size: 15 };
const forecastBox = el("div");

async function train(btn) {
  btn.disabled = true;
  const r = await apiSend("POST", "/api/v1/models/train", {});
  if (!r.ok) {
    btn.disabled = false;
    return toast(r.error.message, "error");
  }
  toast("Training started on the background worker");
  const job = await pollJob(r.data.job_id);
  toast(job.status === "succeeded" ? `Model ${job.result.version} trained; recommendations regenerated` : `Training failed: ${job.last_error}`, job.status === "succeeded" ? "info" : "error");
  load();
}

const M = (v, d = 3) => (v === null || v === undefined ? "n/a" : Number(v).toFixed(d));

function metricsTable(block) {
  const rows = Object.entries(block.models).map(([name, m]) => ({ name, ...m.test, selected: name === block.selected }));
  return table([
    { label: "Model", render: (r) => el("span", {}, [r.name.replaceAll("_", " "), r.selected ? badge("selected (validation Brier)", "badge--ok") : null]) },
    { label: "Accuracy", num: true, render: (r) => M(r.accuracy) },
    { label: "Precision", num: true, render: (r) => M(r.precision) },
    { label: "Recall", num: true, render: (r) => M(r.recall) },
    { label: "F1", num: true, render: (r) => M(r.f1) },
    { label: "PR-AUC", num: true, render: (r) => M(r.pr_auc) },
    { label: "ROC-AUC", num: true, render: (r) => M(r.roc_auc) },
    { label: "Brier", num: true, render: (r) => M(r.brier) },
    { label: "ECE", num: true, render: (r) => M(r.ece) },
  ], rows);
}

async function loadForecasts() {
  showLoading(forecastBox);
  const r = await apiGet(`/api/v1/forecasts${qs(fstate)}`);
  if (!r.ok) return showError(forecastBox, r, loadForecasts);
  if (!r.data.items.length) return showEmpty(forecastBox, "No forecasts", "Forecasts are computed when recommendations are generated.");
  const sort = el("select", { class: "select", "aria-label": "Sort forecasts" }, [["p30:desc", "Most likely accessed (30 d)"], ["p30:asc", "Least likely accessed (30 d)"], ["expected_30:desc", "Highest expected accesses"], ["uncertainty:desc", "Most uncertain"]].map(([v, t]) => el("option", { value: v, text: t })));
  sort.value = `${fstate.sort}:${fstate.order}`;
  sort.addEventListener("change", () => { [fstate.sort, fstate.order] = sort.value.split(":"); fstate.page = 1; loadForecasts(); });
  clear(forecastBox).append(sort, table([
    { label: "Object", cls: "key", render: (f) => el("a", { href: `/app/object.html?id=${encodeURIComponent(f.object_id)}`, text: f.key }) },
    { label: "Class", render: (f) => classBadge(f.storage_class) },
    { label: "P(7 d)", num: true, render: (f) => fmt.pct(f.p7, 1) },
    { label: "P(30 d)", num: true, render: (f) => fmt.pct(f.p30, 1) },
    { label: "E[accesses/30 d]", num: true, render: (f) => fmt.num(f.expected_30, 1) },
    { label: "Uncertainty", num: true, render: (f) => fmt.num(f.uncertainty, 3) },
    { label: "As of", render: (f) => fmt.ago(f.as_of) },
  ], r.data.items), pager(r.data.total, fstate.page, fstate.page_size, (p) => { fstate.page = p; loadForecasts(); }));
}

async function load() {
  const tb = button("Train / retrain model", { icon: "brain", kind: "primary", testid: "train-model", admin: true });
  tb.addEventListener("click", () => train(tb));
  clear(actions).append(tb);
  showLoading(root);
  const r = await apiGet("/api/v1/models");
  if (!r.ok) return showError(root, r, load);
  const active = r.data.items.find((m) => m.is_active);
  clear(root);
  if (!active) {
    root.append(notice("warn", "No trained model", "Recommendations use a labelled heuristic (moving-average) forecaster until a model is trained."));
  } else {
    const m = active.metrics;
    root.append(card(`Active model ${active.version}`, "brain", [
      el("p", { class: "muted", text: `Trained ${fmt.dt(active.created_at)} on ${m.rows.train} training rows (validation ${m.rows.validation}, test ${m.rows.test}). Chronological purged splits: train snapshots days ${m.splits.train[0]}–${m.splits.train.at(-1)}, validation ${m.splits.validation[0]}–${m.splits.validation.at(-1)}, test ${m.splits.test[0]}–${m.splits.test.at(-1)}; no label window crosses a split boundary. Probabilities calibrated with isotonic regression on the validation split. Artifact SHA-256 ${active.artifact_sha256.slice(0, 16)}…` }),
      el("h3", { text: "Access within 7 days: test-split metrics (uncalibrated candidates)" }), metricsTable(m.p7),
      el("p", { class: "muted", text: `Selected model after calibration (test): PR-AUC ${M(m.p7.selected_calibrated_test.pr_auc)}, Brier ${M(m.p7.selected_calibrated_test.brier)}, ECE ${M(m.p7.selected_calibrated_test.ece)}` }),
      el("h3", { text: "Access within 30 days: test-split metrics" }), metricsTable(m.p30),
      el("p", { class: "muted", text: `Selected model after calibration (test): PR-AUC ${M(m.p30.selected_calibrated_test.pr_auc)}, Brier ${M(m.p30.selected_calibrated_test.brier)}, ECE ${M(m.p30.selected_calibrated_test.ece)}` }),
      el("h3", { text: "Expected accesses in 30 days (regression, test split)" }),
      table([
        { label: "Model", render: (x) => el("span", {}, [x.name.replaceAll("_", " "), x.name === m.expected_30.selected ? badge("selected (validation MAE)", "badge--ok") : null]) },
        { label: "MAE", num: true, render: (x) => M(x.mae, 2) },
        { label: "RMSE", num: true, render: (x) => M(x.rmse, 2) },
        { label: "Mean actual", num: true, render: (x) => M(x.mean_actual, 2) },
      ], Object.entries(m.expected_30.models).map(([name, v]) => ({ name, ...v.test }))),
      el("h3", { text: "Uncertainty evidence (validation): Brier score by tree-dispersion tercile" }),
      table([{ label: "Dispersion range", render: (b) => `${M(b.range[0])} – ${M(b.range[1])}` }, { label: "Rows", num: true, render: (b) => b.n },
        { label: "Brier", num: true, render: (b) => M(b.brier) }], m.uncertainty_validation.brier_by_dispersion_tercile),
      el("p", { class: "muted", text: "Uncertainty design is provisional (secondary TKDE paper not yet reviewed). Higher dispersion is used only to defer archival; it is not shown as a confidence score." }),
    ]));
    const { wrap, canvas } = canvasBox("Model comparison PR-AUC");
    root.append(card("Model comparison (test PR-AUC)", "chart-column", [wrap]));
    const names = Object.keys(m.p30.models);
    chart(canvas, { type: "bar", data: { labels: names.map((n) => n.replaceAll("_", " ")), datasets: [
      { label: "7-day target", data: names.map((n) => m.p7.models[n].test.pr_auc), backgroundColor: "#2563eb" },
      { label: "30-day target", data: names.map((n) => m.p30.models[n].test.pr_auc), backgroundColor: "#0d9488" }] },
      options: { scales: { y: { min: 0, max: 1 } } } });
  }
  root.append(card("Per-object forecasts", "activity", [forecastBox]));
  loadForecasts();
}

load();
