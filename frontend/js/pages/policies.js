// Policy management: edit Policy Shield rules, preview their impact (what-if), save new versions.
import { apiGet, apiSend } from "../api/client.js";
import { append, clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, button, card, field, fmt, notice, pollJob, showEmpty, showError, showLoading, table, toast } from "../components/ui.js";

mountShell({ pageId: "policies" });
const root = document.getElementById("page-root");

function editor(policy, classes, delays) {
  const r = policy.rules;
  const n = (name, value, step = "any", min = "0") => el("input", { class: "input", type: "number", name, value: String(value ?? 0), step, min });
  const inputs = {
    max_retrieval_delay_hours: n("max_retrieval_delay_hours", r.max_retrieval_delay_hours),
    min_savings_usd: n("min_savings_usd", r.min_savings_usd),
    min_savings_pct: n("min_savings_pct", r.min_savings_pct),
    min_residency_days: n("min_residency_days", r.min_residency_days, "1"),
    cooldown_days: n("cooldown_days", r.cooldown_days, "1"),
    min_history_days: n("min_history_days", r.min_history_days, "1"),
    max_uncertainty: n("max_uncertainty", r.max_uncertainty),
    horizon_days: n("horizon_days", r.horizon_days, "1", "1"),
  };
  const classBoxes = classes.map((c) => {
    const cb = el("input", { type: "checkbox", value: c });
    cb.checked = r.allowed_classes.includes(c);
    return { c, cb };
  });
  const protectedBox = el("input", { type: "checkbox" });
  protectedBox.checked = Boolean(r.protected);
  const approval = el("input", { type: "checkbox" });
  approval.checked = r.require_approval !== false;
  approval.disabled = true;
  const result = el("div", { class: "stack" });

  const collect = () => {
    const rules = { ...r };
    for (const [k, inp] of Object.entries(inputs)) rules[k] = ["min_residency_days", "cooldown_days", "min_history_days", "horizon_days"].includes(k) ? parseInt(inp.value, 10) : Number(inp.value);
    rules.allowed_classes = classBoxes.filter((x) => x.cb.checked).map((x) => x.c);
    rules.protected = protectedBox.checked;
    rules.require_approval = true;
    return rules;
  };

  const preview = button("Preview impact", { icon: "eye", testid: `preview-${policy.key}` });
  const save = button("Save new version", { icon: "check", kind: "primary", testid: `save-${policy.key}`, admin: true });
  preview.addEventListener("click", async () => {
    showLoading(result, "Re-running decisions with the proposed rules (nothing is saved)…");
    const res = await apiSend("POST", `/api/v1/policies/${policy.id}/preview`, { rules: collect() });
    clear(result);
    if (!res.ok) return result.append(notice("error", "Invalid policy", res.error.message));
    const d = res.data;
    append(result, [
      notice(d.changed_count ? "warn" : "ok", `What-if for ${d.objects} objects: ${d.changed_count} decision(s) would change`, "Preview only; no policy or recommendation was modified."),
      table([{ label: "Outcome", render: (x) => x.o }, { label: "Current rules", num: true, render: (x) => x.b }, { label: "Proposed rules", num: true, render: (x) => x.a }],
        ["TRANSITION", "KEEP", "DEFER", "BLOCKED"].map((o) => ({ o, b: d.before[o], a: d.after[o] }))),
      d.changes.length ? table([
        { label: "Object", cls: "key", render: (x) => x.key }, { label: "Before", render: (x) => x.before }, { label: "After", render: (x) => x.after },
        { label: "Explanation (after)", render: (x) => x.explanation_after }], d.changes.slice(0, 15)) : null,
    ]);
  });
  save.addEventListener("click", async () => {
    const res = await apiSend("PUT", `/api/v1/policies/${policy.id}`, { rules: collect() });
    if (!res.ok) return toast(res.error.message, "error");
    toast(`Saved ${policy.key} v${res.data.version}; regenerating recommendations…`);
    if (res.data.regeneration_job_id) await pollJob(res.data.regeneration_job_id);
    toast("Recommendations regenerated under the new policy version");
    load();
  });

  return card(`${policy.key} (v${policy.version})`, "shield-check", [
    el("p", { class: "muted", text: `${policy.description} Applies to ${fmt.num(policy.objects)} objects (prefixes: ${policy.prefixes.map((p) => p || "*").join(", ")}). Updated ${fmt.dt(policy.updated_at)}.` }),
    el("div", { class: "form-grid" }, [
      field("Max retrieval delay (h)", inputs.max_retrieval_delay_hours),
      field("Min savings (USD, horizon)", inputs.min_savings_usd),
      field("Min savings (%)", inputs.min_savings_pct),
      field("Min residency (days)", inputs.min_residency_days),
      field("Migration cooldown (days)", inputs.cooldown_days),
      field("Min history (days)", inputs.min_history_days),
      field("Max forecast uncertainty", inputs.max_uncertainty),
      field("Evaluation horizon (days)", inputs.horizon_days),
    ]),
    el("div", { class: "checks" }, [
      ...classBoxes.map(({ c, cb }) => el("label", { class: "check" }, [cb, `${c} allowed (retrieval ${delays[c]} h)`])),
      el("label", { class: "check" }, [protectedBox, "Protected (no storage-class changes)"]),
      el("label", { class: "check", title: "Always required in this build" }, [approval, "Require administrator approval (always on)"]),
    ]),
    el("div", { class: "row" }, [preview, save, badge("Changes are versioned and audited", "", "scroll-text")]),
    result,
  ]);
}

async function load() {
  showLoading(root);
  const r = await apiGet("/api/v1/policies");
  if (!r.ok) return showError(root, r, load);
  clear(root);
  if (!r.data.items.length) return showEmpty(root, "No policies", "Policies are created with the demo dataset.");
  root.append(notice("warn", "Application-level policies", "These rules are enforced by ArchivalIQ's Policy Shield. They are distinct from native S3 Object Lock retention and legal hold, which are not read in local mode."));
  for (const p of r.data.items) root.append(editor(p, r.data.storage_classes, r.data.retrieval_delay_hours));
}

load();
