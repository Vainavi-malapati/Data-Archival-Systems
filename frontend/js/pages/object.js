// Object details: metadata, access history chart, forecast, cost comparison, recommendations, audit.
import { apiGet, apiSend } from "../api/client.js";
import { CLASS_COLORS, canvasBox, chart } from "../components/charts.js";
import { append, clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, classBadge, fmt, getParam, notice, openDialog, outcomeBadge, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "objects" });
const root = document.getElementById("page-root");
const actions = document.getElementById("page-actions");
const id = getParam("id");

function kv(pairs) {
  const dl = el("dl", { class: "kv" });
  for (const [k, v] of pairs) dl.append(el("dt", { text: k }), el("dd", {}, [v instanceof Node ? v : String(v ?? "—")]));
  return dl;
}

async function sendEvents(count) {
  const r = await apiSend("POST", "/api/v1/events", { object_id: id, count });
  if (!r.ok) return toast(r.error.message, "error");
  const t = r.data.reevaluation_triggered.length ? " — re-evaluation queued" : "";
  toast(`${r.data.inserted} synthetic access event(s) ingested${t}`);
  setTimeout(load, 2500);
}

async function whatIf(extra) {
  const r = await apiSend("POST", `/api/v1/objects/${id}/what-if`, { extra_accesses: extra });
  if (!r.ok) return toast(r.error.message, "error");
  const d = r.data;
  const row = (label, x) => el("p", {}, [el("strong", { text: `${label}: ` }), outcomeBadge(x.outcome), ` → ${x.proposed_class} · P(30 d) ${fmt.pct(x.p30)} · ${fmt.num(x.expected_30, 1)} expected accesses / 30 d`]);
  openDialog(`What-if: +${extra} accesses today`, [
    notice(d.changed ? "ok" : "warn", d.changed ? "The recommendation would change" : "The recommendation would not change", d.note),
    row("Now", d.before), row("After", d.after),
    el("p", { class: "explain", text: d.after.explanation, dataset: { testid: "what-if-after" } }),
  ]);
}

async function restore() {
  const r = await apiSend("POST", `/api/v1/objects/${id}/restore`, {});
  if (!r.ok) return toast(r.error.message, "error");
  toast("Simulated restore requested (completes in about 30 s; AWS standard retrieval takes 3–5 hours)");
  load();
}

async function load() {
  if (!id) return showError(root, { error: { message: "No object id in the URL." } });
  showLoading(root);
  const [r, h] = await Promise.all([apiGet(`/api/v1/objects/${encodeURIComponent(id)}`), apiGet(`/api/v1/objects/${encodeURIComponent(id)}/history?days=120`)]);
  if (!r.ok) return showError(root, r, load);
  const { object: o, policy, forecast: f, recommendations: recs, operations: ops, audit } = r.data;
  append(clear(actions), [
    button("What-if: +30 accesses", { icon: "eye", kind: "primary", onClick: () => whatIf(30), testid: "what-if" }),
    button("Simulate 1 access", { icon: "zap", onClick: () => sendEvents(1), testid: "single-event", admin: true }),
    button("Simulate burst (30)", { icon: "zap", onClick: () => sendEvents(30), testid: "burst-30", admin: true }),
    o.storage_class === "GLACIER" ? button("Simulated restore", { icon: "rotate-ccw", onClick: restore, admin: true }) : null,
    el("a", { class: "btn btn--secondary", href: `/app/live.html?object=${encodeURIComponent(o.id)}`, text: "Open in Live activity" }),
  ]);
  clear(root);
  root.append(el("h2", { class: "mono", text: o.key, dataset: { testid: "object-key" } }));

  const meta = card("Object metadata", "database", [kv([
    ["Storage class", classBadge(o.storage_class)],
    ["Size", fmt.bytes(o.size_bytes)],
    ["Category", o.category],
    ["Created", fmt.dt(o.object_created_at)],
    ["In current class since", fmt.dt(o.class_since)],
    ["Last access", `${fmt.dt(o.last_access_at)} (${fmt.ago(o.last_access_at)})`],
    ["Total accesses", fmt.num(o.access_count)],
    ["Migrations", `${o.migration_count} (last ${fmt.dt(o.last_migrated_at)})`],
    ["Protected", o.protected ? badge("Protected", "badge--error", "lock") : "No"],
    ["Data source", badge(o.provenance, "badge--warn", "database")],
    ["Synthetic profile (ground truth, not a model input)", o.profile_ground_truth || "—"],
  ])]);
  const pol = card("Policy", "shield-check", policy ? [kv([
    ["Policy", `${policy.key} (v${policy.version})`],
    ["Description", policy.description],
    ["Allowed classes", policy.rules.allowed_classes.join(", ")],
    ["Max retrieval delay", `${policy.rules.max_retrieval_delay_hours} h`],
    ["Cooldown / residency", `${policy.rules.cooldown_days} d / ${policy.rules.min_residency_days} d`],
    ["Minimum savings", `$${policy.rules.min_savings_usd} and ${policy.rules.min_savings_pct}%`],
  ])] : [notice("error", "No policy assigned", "Decisions fail closed (object treated as protected).")]);
  root.append(el("div", { class: "grid-2" }, [meta, pol]));

  const histCard = card("Access history (daily, last 120 days)", "chart-column", []);
  if (h.ok) {
    const { wrap, canvas } = canvasBox("Daily access counts");
    histCard.append(wrap, el("p", { class: "muted", text: `Events by source: ${Object.entries(h.data.events_by_source).map(([k, v]) => `${k} ${v}`).join(", ") || "none"}` }));
    chart(canvas, { type: "bar", data: { labels: h.data.days, datasets: [{ label: "Accesses", data: h.data.counts, backgroundColor: "#0d9488" }] },
      options: { plugins: { legend: { display: false } }, scales: { x: { ticks: { maxTicksLimit: 12 } } } } });
  } else histCard.append(notice("error", "History unavailable", h.error.message));

  const fcCard = card("Access forecast", "brain", f ? [kv([
    ["P(access within 7 days)", fmt.pct(f.p7, 1)],
    ["P(access within 30 days)", fmt.pct(f.p30, 1)],
    ["Expected accesses / 30 days", fmt.num(f.expected_30, 2)],
    ["Uncertainty (RF tree dispersion)", f.uncertainty === null ? "—" : fmt.num(f.uncertainty, 3)],
    ["Model", f.model_version],
    ["As of", fmt.dt(f.as_of)],
  ])] : [notice("warn", "No forecast yet", "Generate recommendations to compute a forecast.")]);
  root.append(el("div", { class: "grid-2" }, [histCard, fcCard]));

  const latest = recs.find((x) => x.status === "pending" || x.status === "informational") || recs[0];
  const recCard = card("Current recommendation", "list-checks", latest ? [
    el("div", { class: "row" }, [outcomeBadge(latest.outcome), el("span", { text: `${latest.current_class} → ${latest.proposed_class}` }),
      el("span", { class: "muted", text: `${latest.status} · ${latest.trigger} · ${fmt.dt(latest.created_at)}` })]),
    el("p", { class: "explain", text: latest.explanation, dataset: { testid: "explanation" } }),
    el("div", {}, latest.reason_codes.map((c) => el("span", { class: "tag", text: c }))),
    el("a", { class: "btn btn--secondary", href: `/app/recommendations.html?id=${encodeURIComponent(latest.id)}`, text: "View decision receipt" }),
  ] : [notice("warn", "No recommendation yet", null)]);
  root.append(recCard);

  if (f && policy) {
    const daysIn = (Date.now() - new Date(o.class_since).getTime()) / 86400000;
    const cr = await apiSend("POST", "/api/v1/cost/simulate", {
      size_bytes: o.size_bytes, expected_accesses_per_30_days: Math.max(0, f.expected_30), horizon_days: policy.rules.horizon_days,
      current_class: o.storage_class, days_in_current_class: Math.min(10000, daysIn), max_retrieval_delay_hours: policy.rules.max_retrieval_delay_hours });
    const cc = card(`Cost comparison over ${policy.rules.horizon_days} days (forecast-based, simulated)`, "calculator", []);
    if (cr.ok) {
      cc.append(table([
        { label: "Class", render: (c) => classBadge(c.storage_class) },
        { label: "Storage", num: true, render: (c) => fmt.usd(Number(c.storage) + Number(c.metadata_overhead)) },
        { label: "Access/restore", num: true, render: (c) => fmt.usd(Number(c.requests) + Number(c.retrieval) + Number(c.restore)) },
        { label: "Transition + early exit + commitment", num: true, render: (c) => fmt.usd(Number(c.transition) + Number(c.early_exit) + Number(c.commitment_beyond_horizon)) },
        { label: "Total", num: true, render: (c) => fmt.usd(c.objective) },
        { label: "vs current", num: true, render: (c) => fmt.usd(c.savings_vs_current) },
        { label: "Retrieval", render: (c) => (c.meets_retrieval_limit ? c.retrieval_delay_note : badge(`${c.retrieval_delay_note} exceeds limit`, "badge--error")) },
      ], cr.data.candidates), el("p", { class: "muted", text: `${cr.data.pricing.label}. Policy checks other than retrieval delay are shown in the recommendation receipt.` }));
      const { wrap, canvas } = canvasBox("Cost by class");
      cc.append(wrap);
      chart(canvas, { type: "bar", data: { labels: cr.data.candidates.map((c) => c.storage_class),
        datasets: [{ label: "Expected total (USD)", data: cr.data.candidates.map((c) => Number(c.objective)), backgroundColor: cr.data.candidates.map((c) => CLASS_COLORS[c.storage_class]) }] },
        options: { plugins: { legend: { display: false } } } });
    } else cc.append(notice("error", "Cost comparison unavailable", cr.error.message));
    root.append(cc);
  }

  root.append(el("div", { class: "grid-2" }, [
    card("Simulated operations", "archive", ops.length ? [table([
      { label: "Kind", render: (x) => x.kind },
      { label: "Change", render: (x) => `${x.from_class} → ${x.to_class}` },
      { label: "Status", render: (x) => x.status },
      { label: "Simulated cost", num: true, render: (x) => fmt.usd(x.cost) },
      { label: "Requested", render: (x) => fmt.dt(x.requested_at) },
    ], ops), el("p", { class: "muted", text: "SIMULATED — no AWS API calls are made." })] : [el("p", { class: "muted", text: "No operations." })]),
    card("Audit history", "scroll-text", audit.length ? [table([
      { label: "Time", render: (a) => fmt.dt(a.occurred_at) },
      { label: "Action", render: (a) => el("span", { class: "tag", text: a.action }) },
      { label: "Actor", render: (a) => a.actor_label || "system" },
    ], audit)] : [el("p", { class: "muted", text: "No audit entries for this object." })]),
  ]));
}

load();
