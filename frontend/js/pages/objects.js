// Object explorer: server-side search, filtering, sorting and pagination.
import { apiGet, qs } from "../api/client.js";
import { clear, el } from "../components/dom.js";
import { mountShell } from "../components/shell.js";
import { badge, classBadge, field, fmt, outcomeBadge, pager, showEmpty, showError, showLoading, table } from "../components/ui.js";

mountShell({ pageId: "objects" });
const root = document.getElementById("page-root");
const state = { q: "", storage_class: "", category: "", sort: "key", order: "asc", page: 1, page_size: 25 };

const q = el("input", { class: "input", type: "search", id: "search", placeholder: "Search object keys…", "aria-label": "Search object keys" });
const cls = el("select", { class: "select", id: "class-filter" }, [["", "All classes"], ["STANDARD", "Standard"], ["STANDARD_IA", "Standard-IA"], ["GLACIER", "Glacier Flexible"]].map(([v, t]) => el("option", { value: v, text: t })));
const cat = el("select", { class: "select", id: "category-filter" }, [["", "All categories"], ...["logs", "backups", "invoices", "reports", "images", "documents", "compliance"].map((c) => [c, c])].map(([v, t]) => el("option", { value: v, text: t })));
const sort = el("select", { class: "select", id: "sort" }, [["key:asc", "Key A–Z"], ["size:desc", "Largest first"], ["access_count:desc", "Most accessed"], ["last_access:asc", "Least recently accessed"]].map(([v, t]) => el("option", { value: v, text: t })));
const results = el("div", { class: "stack" });

let timer;
q.addEventListener("input", () => {
  clearTimeout(timer);
  timer = setTimeout(() => { state.q = q.value.trim(); state.page = 1; load(); }, 300);
});
cls.addEventListener("change", () => { state.storage_class = cls.value; state.page = 1; load(); });
cat.addEventListener("change", () => { state.category = cat.value; state.page = 1; load(); });
sort.addEventListener("change", () => { [state.sort, state.order] = sort.value.split(":"); state.page = 1; load(); });

root.append(el("div", { class: "form-grid" }, [field("Search", q), field("Storage class", cls), field("Category", cat), field("Sort", sort)]), results);

async function load() {
  showLoading(results);
  const r = await apiGet(`/api/v1/objects${qs(state)}`);
  if (!r.ok) return showError(results, r, load);
  const d = r.data;
  if (!d.dataset) return showEmpty(results, "No dataset loaded", "Generate the demo dataset on the Datasets page.", el("a", { class: "btn btn--primary", href: "/app/datasets.html", text: "Go to Datasets" }));
  clear(results);
  if (!d.items.length) return showEmpty(results, "No matching objects", "Change the search or filters.");
  results.append(
    el("div", { class: "row" }, [badge(`Data source: ${d.dataset.provenance}`, "badge--warn", "database"), el("span", { class: "muted", text: d.dataset.name })]),
    table([
      { label: "Object", cls: "key", render: (o) => el("a", { href: `/app/object.html?id=${encodeURIComponent(o.id)}`, text: o.key, dataset: { testid: "object-link" } }) },
      { label: "Size", num: true, render: (o) => fmt.bytes(o.size_bytes) },
      { label: "Class", render: (o) => classBadge(o.storage_class) },
      { label: "Last access", render: (o) => fmt.ago(o.last_access_at) },
      { label: "Accesses (30 d)", num: true, render: (o) => fmt.num(o.accesses_30d) },
      { label: "Policy", render: (o) => el("span", { class: "tag", text: o.policy || "none" }) },
      { label: "Recommendation", render: (o) => (o.recommendation ? el("span", {}, [outcomeBadge(o.recommendation.outcome), ` → ${o.recommendation.proposed_class}`]) : "—") },
      { label: "Source", render: (o) => o.provenance },
    ], d.items, { caption: "Monitored objects" }),
    pager(d.total, d.page, d.page_size, (p) => { state.page = p; load(); }),
  );
}

load();
