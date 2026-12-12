// Reusable UI building blocks: state panels, tables, pager, badges, toasts, dialogs, job polling.
import { apiGet } from "../api/client.js";
import { append, clear, el, icon } from "./dom.js";

// ------------------------------------------------------------------ formatting
export const fmt = {
  bytes(n) {
    if (n === null || n === undefined) return "—";
    const units = ["B", "KB", "MB", "GB", "TB", "PB"];
    let v = Number(n);
    let i = 0;
    while (v >= 1024 && i < units.length - 1) {
      v /= 1024;
      i += 1;
    }
    return `${v.toFixed(v >= 100 || i === 0 ? 0 : 1)} ${units[i]}`;
  },
  usd(x, digits = 4) {
    if (x === null || x === undefined || x === "") return "—";
    const v = Number(x);
    return `${v < 0 ? "−" : ""}$${Math.abs(v).toFixed(digits)}`;
  },
  pct(x, digits = 0) {
    return x === null || x === undefined ? "—" : `${(Number(x) * 100).toFixed(digits)}%`;
  },
  num(x, digits = 0) {
    return x === null || x === undefined ? "—" : Number(x).toLocaleString(undefined, { maximumFractionDigits: digits, minimumFractionDigits: digits });
  },
  dt(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    return Number.isNaN(d.getTime()) ? iso : d.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  },
  ago(iso) {
    if (!iso) return "never";
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    if (s < 60) return `${Math.max(0, Math.round(s))} s ago`;
    if (s < 3600) return `${Math.round(s / 60)} min ago`;
    if (s < 86400) return `${Math.round(s / 3600)} h ago`;
    return `${Math.round(s / 86400)} d ago`;
  },
};

// ------------------------------------------------------------------ badges
const CLASS_LABEL = { STANDARD: "Standard", STANDARD_IA: "Standard-IA", GLACIER: "Glacier Flexible" };
const OUTCOME = {
  TRANSITION: ["badge--info", "trending-up"],
  KEEP: ["badge--ok", "circle-check"],
  DEFER: ["badge--warn", "circle-help"],
  BLOCKED: ["badge--error", "lock"],
};

export function badge(text, kind = "", iconName = null, testid = null) {
  return el("span", { class: `badge ${kind}`, dataset: testid ? { testid } : undefined }, [
    iconName ? icon(iconName) : null,
    el("span", { text }),
  ]);
}

export function classBadge(cls) {
  const kind = cls === "GLACIER" ? "badge--info" : cls === "STANDARD_IA" ? "badge--warn" : "";
  return badge(CLASS_LABEL[cls] || cls, kind, cls === "GLACIER" ? "archive" : "hard-drive");
}

export function outcomeBadge(outcome) {
  const [kind, ic] = OUTCOME[outcome] || ["", "info"];
  return badge(outcome, kind, ic);
}

// ------------------------------------------------------------------ state panels
export function showLoading(container, text = "Loading…") {
  clear(container).append(
    el("div", { class: "state", role: "status", "aria-busy": "true", dataset: { state: "loading" } }, [
      el("span", { class: "spinner", "aria-hidden": "true" }),
      el("div", { class: "state__body" }, [el("p", { class: "state__title", text })]),
    ]),
  );
}

export function showError(container, result, onRetry) {
  const facts = [];
  if (result?.status) facts.push(`HTTP ${result.status}`);
  if (result?.requestId) facts.push(`request ID ${result.requestId}`);
  const retry = onRetry
    ? el("button", { class: "btn btn--secondary", type: "button", onClick: onRetry }, [icon("refresh-cw"), el("span", { text: "Retry" })])
    : null;
  clear(container).append(
    el("div", { class: "state state--error", role: "alert", dataset: { state: "error" } }, [
      icon("circle-alert"),
      el("div", { class: "state__body" }, [
        el("p", { class: "state__title", text: "Could not load data" }),
        el("p", { text: result?.error?.message || "Unknown error." }),
        facts.length ? el("p", { class: "mono", text: facts.join(" · ") }) : null,
        retry,
      ]),
    ]),
  );
}

export function showEmpty(container, title, text, action = null) {
  clear(container).append(
    el("div", { class: "state", dataset: { state: "empty" } }, [
      icon("info"),
      el("div", { class: "state__body" }, [el("p", { class: "state__title", text: title }), el("p", { text }), action]),
    ]),
  );
}

export function notice(kind, title, text) {
  return el("div", { class: `state state--${kind}`, role: kind === "error" ? "alert" : "status" }, [
    icon(kind === "ok" ? "circle-check" : kind === "warn" ? "triangle-alert" : "circle-alert"),
    el("div", { class: "state__body" }, [el("p", { class: "state__title", text: title }), text ? el("p", { text }) : null]),
  ]);
}

// ------------------------------------------------------------------ controls
export function adminOnly(node) {
  node.dataset.adminOnly = "";
  return node;
}

export function button(label, { icon: ic, kind = "secondary", onClick, disabled = false, title, testid, admin = false } = {}) {
  const b = el("button", { class: `btn btn--${kind}`, type: "button", title, dataset: testid ? { testid } : undefined }, [
    ic ? icon(ic) : null,
    el("span", { text: label }),
  ]);
  if (disabled) b.disabled = true;
  if (onClick) b.addEventListener("click", onClick);
  if (admin) b.dataset.adminOnly = "";
  return b;
}

export function field(label, control) {
  return el("label", { class: "field" }, [el("span", { text: label }), control]);
}

export function card(title, iconName, children, actions = null) {
  return el("section", { class: "card" }, [
    el("div", { class: "card__header" }, [el("h2", { class: "card__title" }, [icon(iconName), el("span", { text: title })]), actions]),
    ...children,
  ]);
}

export function kpi(label, value, sub, testid) {
  return el("div", { class: "kpi", dataset: testid ? { testid } : undefined }, [
    el("p", { class: "kpi__label", text: label }),
    el("p", { class: "kpi__value", text: value }),
    sub ? el("p", { class: "kpi__sub", text: sub }) : null,
  ]);
}

/** columns: [{label, render(row) -> Node|string, num?: boolean}] */
export function table(columns, rows, { caption, rowTestId } = {}) {
  const thead = el("thead", {}, [el("tr", {}, columns.map((c) => el("th", { class: c.num ? "num" : "", scope: "col", text: c.label })))]);
  const tbody = el("tbody");
  for (const r of rows) {
    const tr = el("tr", { dataset: rowTestId ? { testid: rowTestId } : undefined });
    for (const c of columns) {
      const v = c.render(r);
      const td = el("td", { class: [c.num ? "num" : "", c.cls || ""].join(" ").trim() });
      append(td, [v === null || v === undefined ? "—" : v instanceof Node ? v : String(v)]);
      tr.append(td);
    }
    tbody.append(tr);
  }
  return el("div", { class: "table-wrap" }, [el("table", { class: "table" }, [caption ? el("caption", { class: "visually-hidden", text: caption }) : null, thead, tbody])]);
}

export function pager(total, page, pageSize, onPage) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return el("nav", { class: "pager", "aria-label": "Pagination" }, [
    el("span", { class: "muted", text: `${fmt.num(total)} items · page ${page} of ${pages}` }),
    button("Previous", { icon: "chevron-left", disabled: page <= 1, onClick: () => onPage(page - 1) }),
    button("Next", { icon: "chevron-right", disabled: page >= pages, onClick: () => onPage(page + 1) }),
  ]);
}

// ------------------------------------------------------------------ toast & dialog
export function toast(message, kind = "info") {
  let host = document.querySelector(".toasts");
  if (!host) {
    host = el("div", { class: "toasts", role: "status", "aria-live": "polite" });
    document.body.append(host);
  }
  const t = el("div", { class: `toast ${kind === "error" ? "toast--error" : ""}`, text: message });
  host.append(t);
  setTimeout(() => t.remove(), 6000);
}

export function openDialog(title, body) {
  const dialog = el("dialog", { class: "dialog", "aria-labelledby": "dialog-title" });
  const close = button("Close", { icon: "x", kind: "ghost", onClick: () => dialog.close() });
  dialog.append(
    el("div", { class: "dialog__header" }, [el("h2", { id: "dialog-title", text: title }), close]),
    el("div", { class: "dialog__body" }, Array.isArray(body) ? body : [body]),
  );
  dialog.addEventListener("close", () => dialog.remove());
  document.body.append(dialog);
  dialog.showModal();
  close.focus();
  return dialog;
}

// ------------------------------------------------------------------ jobs
/** Poll a background job until it finishes. Resolves with the final job object (or an error result). */
export async function pollJob(jobId, onProgress = () => {}, intervalMs = 1000) {
  for (;;) {
    const r = await apiGet(`/api/v1/jobs/${jobId}`);
    if (!r.ok) return { status: "error", error: r.error };
    onProgress(r.data);
    // "failed" means a retry is scheduled; the job ends as succeeded, dead or cancelled.
    if (["succeeded", "dead", "cancelled"].includes(r.data.status)) return r.data;
    await new Promise((res) => setTimeout(res, intervalMs));
  }
}

export function getParam(name) {
  return new URLSearchParams(window.location.search).get(name);
}
