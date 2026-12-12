// Counterfactual cost simulator (FR-COST-007). All calculations run in the backend cost engine.
import { apiGet, apiSend } from "../api/client.js";
import { canvasBox, chart } from "../components/charts.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, classBadge, field, fmt, notice, showLoading, table } from "../components/ui.js";

mountShell({ pageId: "cost" });
const root = document.getElementById("page-root");
const num = (id, value, min, max, step = "any") => el("input", { class: "input", id, type: "number", value: String(value), min: String(min), max: String(max), step });
const size = num("size-gb", 100, 0, 5000);
const unit = el("select", { class: "select", id: "size-unit" }, [["GB", "GB"], ["MB", "MB"], ["KB", "KB"]].map(([v, t]) => el("option", { value: v, text: t })));
const accesses = num("accesses", 0.5, 0, 1000000);
const horizon = num("horizon", 90, 1, 365, "1");
const current = el("select", { class: "select", id: "current-class" }, [["STANDARD", "Standard"], ["STANDARD_IA", "Standard-IA"], ["GLACIER", "Glacier Flexible"]].map(([v, t]) => el("option", { value: v, text: t })));
const daysIn = num("days-in", 365, 0, 10000, "1");
const delay = num("max-delay", 12, 0, 1000);
const run = button("Compare storage classes", { icon: "calculator", kind: "primary", testid: "simulate" });
const out = el("div", { class: "stack" });
const pricingBox = el("div");

root.append(card("Object profile", "calculator", [
  el("div", { class: "form-grid" }, [field("Object size", size), field("Unit", unit), field("Expected accesses per 30 days", accesses), field("Evaluation horizon (days)", horizon),
    field("Current class", current), field("Days already in current class", daysIn), field("Max acceptable retrieval delay (hours)", delay), run]),
]), out, pricingBox);

async function simulate() {
  showLoading(out, "Calculating…");
  const mult = { GB: 2 ** 30, MB: 2 ** 20, KB: 2 ** 10 }[unit.value];
  const r = await apiSend("POST", "/api/v1/cost/simulate", {
    size_bytes: Math.round(Number(size.value) * mult), expected_accesses_per_30_days: Number(accesses.value), horizon_days: Number(horizon.value),
    current_class: current.value, days_in_current_class: Number(daysIn.value), max_retrieval_delay_hours: Number(delay.value) });
  clear(out);
  if (!r.ok) return out.append(notice("error", "Invalid input", r.error.message));
  const d = r.data;
  out.append(
    notice(d.pricing.verified ? "ok" : "warn", d.pricing.label, `Pricing version ${d.pricing.version}. ${d.pricing.verified ? "" : "Results are simulated estimates, not AWS quotes."}`),
    el("p", { dataset: { testid: "best-class" }, text: d.best_feasible_class
      ? `Lowest expected cost within the retrieval limit: ${d.best_feasible_class} (${d.expected_accesses_horizon.toFixed(1)} expected accesses over ${d.inputs.horizon_days} days).`
      : "No storage class meets the retrieval-delay limit." }),
    table([
      { label: "Class", render: (c) => el("span", {}, [classBadge(c.storage_class), c.storage_class === d.best_feasible_class ? badge("best feasible", "badge--ok") : null]) },
      { label: "Storage", num: true, render: (c) => fmt.usd(c.storage) },
      { label: "Metadata overhead", num: true, render: (c) => fmt.usd(c.metadata_overhead) },
      { label: "Requests", num: true, render: (c) => fmt.usd(c.requests) },
      { label: "Retrieval", num: true, render: (c) => fmt.usd(c.retrieval) },
      { label: "Restore", num: true, render: (c) => fmt.usd(c.restore) },
      { label: "Transition", num: true, render: (c) => fmt.usd(c.transition) },
      { label: "Early exit", num: true, render: (c) => fmt.usd(c.early_exit) },
      { label: "Min-duration commitment", num: true, render: (c) => fmt.usd(c.commitment_beyond_horizon) },
      { label: "Latency penalty", num: true, render: (c) => fmt.usd(c.latency_penalty) },
      { label: "Total", num: true, render: (c) => el("strong", { text: fmt.usd(c.objective) }) },
      { label: "Retrieval delay", render: (c) => (c.meets_retrieval_limit ? c.retrieval_delay_note : badge(`${c.retrieval_delay_note}: exceeds limit`, "badge--error")) },
      { label: "Notes", render: (c) => c.notes.join("; ") || "—" },
    ], d.candidates),
  );
  const { wrap, canvas } = canvasBox("Cost breakdown by storage class", true);
  out.append(card("Cost breakdown", "chart-column", [wrap]));
  const comps = [["storage", "Storage", "#2563eb"], ["metadata_overhead", "Overhead", "#64748b"], ["requests", "Requests", "#7c3aed"], ["retrieval", "Retrieval", "#d97706"],
    ["restore", "Restore", "#dc2626"], ["transition", "Transition", "#0f172a"], ["early_exit", "Early exit", "#16a34a"], ["commitment_beyond_horizon", "Commitment", "#0d9488"]];
  chart(canvas, { type: "bar", data: { labels: d.candidates.map((c) => c.storage_class),
    datasets: comps.map(([k, label, color]) => ({ label, data: d.candidates.map((c) => Number(c[k])), backgroundColor: color })) },
    options: { scales: { x: { stacked: true }, y: { stacked: true, title: { display: true, text: "USD over horizon" } } } } });
}

run.addEventListener("click", simulate);

async function loadPricing() {
  const r = await apiGet("/api/v1/pricing");
  if (!r.ok) return;
  const p = r.data;
  clear(pricingBox).append(card(`Pricing assumptions: ${p.version}`, "info", [
    el("p", { class: "muted", text: `${p.label}. Region ${p.region}, ${p.currency}, effective ${p.effective_date}. Verified: ${p.verified ? "yes" : "NO"}.` }),
    table([
      { label: "Class", render: (c) => c.display_name },
      { label: "Storage / GB-month", num: true, render: (c) => `$${c.storage_per_gb_month}` },
      { label: "GET or restore / 1,000", num: true, render: (c) => `$${c.get_per_1000}` },
      { label: "Retrieval / GB", num: true, render: (c) => `$${c.retrieval_per_gb}` },
      { label: "Transition / 1,000", num: true, render: (c) => `$${c.transition_in_per_1000}` },
      { label: "Min duration", num: true, render: (c) => `${c.min_duration_days} d` },
      { label: "Min billable size", num: true, render: (c) => fmt.bytes(c.min_billable_bytes) },
      { label: "Retrieval delay", render: (c) => c.retrieval_delay_note },
    ], Object.values(p.classes)),
  ]));
}

loadPricing();
simulate();
