// Console navigation (docs/DESIGN.md §10). Only entries with `available: true` are rendered.
// Pages not yet implemented (login, settings, storage digital twin UI) are deliberately absent.

export const NAVIGATION = [
  {
    group: "Operate",
    items: [
      { id: "overview", label: "Overview", href: "/app/overview.html", icon: "layout-dashboard", available: true },
      { id: "datasets", label: "Datasets", href: "/app/datasets.html", icon: "folder-open", available: true },
      { id: "objects", label: "Object explorer", href: "/app/objects.html", icon: "database", available: true },
      { id: "live", label: "Live activity", href: "/app/live.html", icon: "radio", available: true },
    ],
  },
  {
    group: "Intelligence",
    items: [
      { id: "intelligence", label: "Access intelligence", href: "/app/intelligence.html", icon: "brain", available: true },
      { id: "recommendations", label: "Recommendations", href: "/app/recommendations.html", icon: "list-checks", available: true },
      { id: "cost", label: "Cost simulator", href: "/app/cost.html", icon: "calculator", available: true },
    ],
  },
  {
    group: "Govern",
    items: [
      { id: "policies", label: "Policy management", href: "/app/policies.html", icon: "shield-check", available: true },
      { id: "audit", label: "Audit log", href: "/app/audit.html", icon: "scroll-text", available: true },
      { id: "users", label: "User management", href: "/app/users.html", icon: "users", available: true, adminOnly: true },
    ],
  },
  {
    group: "Research",
    items: [
      { id: "research", label: "Research laboratory", href: "/app/research.html", icon: "flask-conical", available: true },
      { id: "results", label: "Results & reports", href: "/app/results.html", icon: "chart-column", available: true },
    ],
  },
  {
    group: "Observe",
    items: [{ id: "system-health", label: "System health", href: "/app/system-health.html", icon: "server", available: true }],
  },
];

export function availableNavigation(role = null) {
  return NAVIGATION.map((g) => ({ group: g.group, items: g.items.filter((i) => i.available && (!i.adminOnly || role === "administrator")) }))
    .filter((g) => g.items.length > 0);
}
