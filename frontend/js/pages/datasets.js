// Dataset management: generate synthetic demo data, import CSV, reset demo data, view manifests.
import { apiGet, apiSend, qs } from "../api/client.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, field, fmt, notice, openDialog, pollJob, showEmpty, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "datasets" });
const root = document.getElementById("page-root");

function numberInput(id, value, min, max) {
  return el("input", { class: "input", id, type: "number", value: String(value), min: String(min), max: String(max), required: true });
}

async function runJob(label, request, statusBox) {
  const r = await request();
  if (!r.ok) {
    clear(statusBox).append(notice("error", `${label} failed`, r.error.message));
    return;
  }
  const bar = el("span", { style: undefined });
  const progress = el("div", { class: "progress", "aria-hidden": "true" }, [bar]);
  clear(statusBox).append(notice("warn", `${label} running…`, "Executed by the background worker."), progress);
  const job = await pollJob(r.data.job_id, (j) => {
    bar.style.width = `${Math.round((j.progress || 0.05) * 100)}%`;
  });
  if (job.status === "succeeded") {
    const res = job.result || {};
    clear(statusBox).append(notice("ok", `${label} completed`, `${fmt.num(res.objects)} objects, ${fmt.num(res.events)} events; model ${res.model?.version || "—"}.`));
    toast(`${label} completed`);
  } else {
    clear(statusBox).append(notice("error", `${label} failed`, job.last_error || job.error?.message || "unknown error"));
  }
  load();
}

function generateCard(hasDemo) {
  const seed = numberInput("seed", 20261212, 0, 2147483647);
  const objects = numberInput("objects", 300, 20, 1000);
  const days = numberInput("days", 180, 150, 365);
  const status = el("div");
  const go = button("Generate demo dataset", { icon: "play", kind: "primary", disabled: hasDemo, testid: "generate-demo",
    title: hasDemo ? "A demo dataset already exists. Reset it first." : undefined });
  go.addEventListener("click", () => {
    go.disabled = true;
    runJob("Dataset generation", () => apiSend("POST", "/api/v1/datasets/demo", {
      seed: Number(seed.value), num_objects: Number(objects.value), days: Number(days.value), train: true }), status);
  });
  return card("Generate synthetic demonstration workload", "play", [
    el("p", { class: "muted", text: "Seeded, reproducible and explicitly SYNTHETIC: invented object names (logs, backups, invoices, reports, images, documents, compliance records) with frequent, moderate, rare, cooling, periodic, bursty, reactivated and dormant access profiles. 180 days are required for purged 30-day forecasting splits." }),
    el("div", { class: "form-grid" }, [field("Random seed", seed), field("Objects", objects), field("History (days)", days), go]),
    hasDemo ? el("p", { class: "muted", text: "Disabled: a demonstration dataset already exists. Reset demo data to regenerate." }) : null,
    status,
  ]);
}

function importCard() {
  const file = el("input", { class: "input", type: "file", accept: ".csv,text/csv", id: "csv-file" });
  const name = el("input", { class: "input", id: "csv-name", value: "Imported access log", maxlength: "200" });
  const prov = el("select", { class: "select", id: "csv-prov" }, [el("option", { value: "SAMPLE", text: "SAMPLE" }), el("option", { value: "SYNTHETIC", text: "SYNTHETIC" })]);
  const status = el("div");
  const go = button("Import CSV", { icon: "upload" });
  go.addEventListener("click", async () => {
    const f = file.files?.[0];
    if (!f) return toast("Choose a CSV file first", "error");
    if (f.size > 5 * 1024 * 1024) return toast("File exceeds 5 MB", "error");
    const text = await f.text();
    const r = await apiSend("POST", `/api/v1/datasets/import${qs({ name: name.value, provenance: prov.value })}`, text, { contentType: "text/csv" });
    clear(status).append(r.ok ? notice("ok", "Imported", `${r.data.objects} objects, ${r.data.events} events.`) : notice("error", "Import rejected", r.error.message));
    if (r.ok) load();
  });
  return card("Import CSV access log", "upload", [
    el("p", { class: "muted", text: "Header must be exactly: object_key,size_bytes,storage_class,object_created_at,event_time (one row per access; ISO-8601 timestamps with a UTC offset; max 5 MB). Imported data becomes the active dataset." }),
    el("div", { class: "form-grid" }, [field("CSV file", file), field("Dataset name", name), field("Provenance", prov), go]),
    status,
  ]);
}

function resetCard(hasDemo) {
  const confirm = el("input", { class: "input", id: "reset-confirm", placeholder: "Type RESET", autocomplete: "off" });
  const go = button("Reset demo data", { icon: "rotate-ccw", kind: "danger", disabled: !hasDemo, testid: "reset-demo",
    title: hasDemo ? undefined : "No demonstration dataset exists" });
  go.addEventListener("click", async () => {
    const r = await apiSend("POST", "/api/v1/datasets/reset-demo", { confirm: confirm.value });
    if (!r.ok) return toast(r.error.message, "error");
    toast(`Deleted ${r.data.datasets_deleted} demo dataset(s) and ${r.data.models_deleted} model(s)`);
    load();
  });
  return card("Reset demonstration data", "rotate-ccw", [
    el("p", { class: "muted", text: "Deletes only datasets flagged as demo data, with their objects, events, forecasts, recommendations, simulated operations, demo policies and models. Imported datasets and the audit log are kept." }),
    el("div", { class: "form-grid" }, [field("Confirmation", confirm), go]),
  ]);
}

async function load() {
  showLoading(root);
  const r = await apiGet("/api/v1/datasets");
  if (!r.ok) return showError(root, r, load);
  const items = r.data.items;
  const hasDemo = items.some((d) => d.is_demo);
  clear(root);
  const list = card("Datasets", "folder-open", []);
  if (!items.length) {
    const box = el("div");
    showEmpty(box, "No datasets", "Generate the demo dataset or import a CSV file.");
    list.append(box);
  } else {
    list.append(table([
      { label: "Name", render: (d) => d.name },
      { label: "Provenance", render: (d) => badge(d.provenance, d.provenance === "SYNTHETIC" ? "badge--warn" : "", "database") },
      { label: "Objects", num: true, render: (d) => fmt.num(d.objects) },
      { label: "Events", num: true, render: (d) => fmt.num(d.events) },
      { label: "Period", render: (d) => `${d.manifest.observation_period_days ?? "—"} days` },
      { label: "Created", render: (d) => fmt.dt(d.created_at) },
      { label: "", render: (d) => button("Manifest", { icon: "eye", onClick: () => openDialog(`Manifest: ${d.name}`, el("pre", { class: "mono", text: JSON.stringify(d.manifest, null, 2) })) }) },
    ], items));
    list.append(el("p", { class: "muted", text: "The most recently created dataset is the active dataset used by the console." }));
  }
  root.append(list, el("div", { class: "grid-2", "data-admin-only": true }, [generateCard(hasDemo), resetCard(hasDemo)]),
    el("div", { "data-admin-only": true }, [importCard()]));
}

load();
