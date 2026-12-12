// System Health page (FR-OPS-009). Renders only values returned by /api/v1/health/ready.
import { apiGet } from "../api/client.js";
import { clear, el, icon } from "../components/dom.js";
import { mountShell } from "../components/shell.js";

const AUTO_REFRESH_MS = 15000;

const STATUS_LABELS = {
  ok: "Healthy",
  unavailable: "Unavailable",
  pending: "Pending",
  stale: "Stale",
  missing: "Missing",
  unknown: "Unknown",
};

const statusRegion = document.getElementById("health-status");
const checksGrid = document.getElementById("health-checks");
const refreshButton = document.getElementById("refresh-button");
const autoRefresh = document.getElementById("auto-refresh");
const lastUpdated = document.getElementById("last-updated");

let inFlight = null;
let timer = null;

function badgeFor(check) {
  const ok = check.status === "ok";
  const cls = ok ? "badge--ok" : check.required ? "badge--error" : "badge--warn";
  const iconName = ok ? "circle-check" : check.required ? "circle-alert" : "triangle-alert";
  return el("span", { class: `badge ${cls}`, dataset: { status: check.status } }, [
    icon(iconName),
    el("span", { text: STATUS_LABELS[check.status] ?? check.status }),
  ]);
}

function formatTimestamp(iso) {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  const local = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" }).format(date);
  return `${local} (${iso})`;
}

function kv(pairs) {
  const list = el("dl", { class: "kv" });
  for (const [term, value] of pairs) {
    list.append(el("dt", { text: term }), el("dd", { text: value ?? "—" }));
  }
  return list;
}

function checkCard(name, title, iconName, check, pairs) {
  return el("section", { class: "card", dataset: { check: name }, "aria-labelledby": `check-${name}-title` }, [
    el("div", { class: "card__header" }, [
      el("h2", { class: "card__title", id: `check-${name}-title` }, [icon(iconName), el("span", { text: title })]),
      badgeFor(check),
    ]),
    kv([
      ...pairs,
      ["Required for readiness", check.required ? "Yes" : "No (informational)"],
      ...(check.detail ? [["Detail", check.detail]] : []),
    ]),
  ]);
}

function renderChecks(checks) {
  const { database: db, migrations: mig, worker: wk, job_queue: jobs } = checks;
  clear(checksGrid);
  checksGrid.append(
    checkCard("database", "Database", "database", db, [
      ["Latency", db.latency_ms == null ? "—" : `${db.latency_ms} ms`],
    ]),
    checkCard("migrations", "Schema migrations", "list-checks", mig, [
      ["Current revision", mig.current_revision],
      ["Expected revision", mig.head_revision],
    ]),
    checkCard("worker", "Background worker", "cpu", wk, [
      ["Active workers", String(wk.active_workers ?? 0)],
      ["Last heartbeat", formatTimestamp(wk.last_heartbeat_at)],
      ["Heartbeat age", wk.age_seconds == null ? "—" : `${wk.age_seconds} s`],
      ["Stale after", `${wk.stale_after_seconds} s`],
    ]),
    checkCard(
      "job_queue",
      "Job queue",
      "activity",
      jobs,
      jobs.counts
        ? Object.entries(jobs.counts).map(([status, n]) => [status.charAt(0).toUpperCase() + status.slice(1), String(n)])
        : [["Counts", "—"]],
    ),
  );
  checksGrid.hidden = false;
}

function renderSummary(body) {
  const failing = Object.entries(body.checks).filter(([, c]) => c.required && c.status !== "ok");
  const ready = body.status === "ready";
  clear(statusRegion);
  statusRegion.className = `state ${ready ? "state--ok" : "state--error"}`;
  statusRegion.setAttribute("role", ready ? "status" : "alert");
  statusRegion.dataset.testid = "overall-status";
  statusRegion.dataset.state = ready ? "ready" : "not_ready";
  statusRegion.append(
    icon(ready ? "circle-check" : "circle-alert"),
    el("div", { class: "state__body" }, [
      el("p", {
        class: "state__title",
        text: ready ? "Ready: all required dependencies are healthy" : `Not ready: ${failing.length} required check(s) failing`,
      }),
      el("p", {
        text: ready
          ? `${body.app.name} ${body.app.version} · environment ${body.app.environment} · checked ${formatTimestamp(body.checked_at)}`
          : `Failing: ${failing.map(([name]) => name.replace("_", " ")).join(", ")}. Checked ${formatTimestamp(body.checked_at)}.`,
      }),
    ]),
  );
}

function renderLoading() {
  clear(statusRegion);
  statusRegion.className = "state";
  statusRegion.setAttribute("role", "status");
  statusRegion.dataset.state = "loading";
  statusRegion.append(
    el("span", { class: "spinner", "aria-hidden": "true" }),
    el("div", { class: "state__body" }, [el("p", { class: "state__title", text: "Checking system health…" })]),
  );
}

function renderError(result) {
  // Do not leave stale health data on screen after a failed refresh (DESIGN.md §7).
  clear(checksGrid);
  checksGrid.hidden = true;
  clear(statusRegion);
  statusRegion.className = "state state--error";
  statusRegion.setAttribute("role", "alert");
  statusRegion.dataset.state = "error";
  const retry = el("button", { class: "btn btn--secondary", type: "button", "data-testid": "retry-button" }, [
    icon("refresh-cw"),
    el("span", { text: "Retry" }),
  ]);
  retry.addEventListener("click", () => load());
  const facts = [];
  if (result.status) facts.push(`HTTP ${result.status}`);
  if (result.requestId) facts.push(`request ID ${result.requestId}`);
  statusRegion.append(
    icon("circle-alert"),
    el("div", { class: "state__body" }, [
      el("p", { class: "state__title", text: "Could not load system health" }),
      el("p", { text: result.error?.message ?? "Unknown error." }),
      facts.length ? el("p", { class: "mono", text: facts.join(" · ") }) : null,
      retry,
    ]),
  );
}

async function load() {
  if (inFlight) inFlight.abort();
  const controller = new AbortController();
  inFlight = controller;
  refreshButton.disabled = true;
  statusRegion.setAttribute("aria-busy", "true");
  renderLoading();

  const result = await apiGet("/api/v1/health/ready", { signal: controller.signal });
  if (controller.signal.aborted) return;
  inFlight = null;
  refreshButton.disabled = false;
  statusRegion.removeAttribute("aria-busy");

  // 503 carries a full readiness body: render it as a degraded (not failed) response.
  const body = result.data;
  if ((result.ok || result.status === 503) && body?.checks) {
    renderSummary(body);
    renderChecks(body.checks);
  } else {
    renderError(result);
  }
  lastUpdated.textContent = `Last attempt: ${new Date().toLocaleTimeString()}`;
}

function setAutoRefresh(enabled) {
  clearInterval(timer);
  timer = enabled ? setInterval(load, AUTO_REFRESH_MS) : null;
}

refreshButton.addEventListener("click", () => load());
autoRefresh.addEventListener("change", () => setAutoRefresh(autoRefresh.checked));

mountShell({ pageId: "system-health", requireAuth: false });
setAutoRefresh(autoRefresh.checked);
load();
