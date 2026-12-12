// Console navigation plan (docs/DESIGN.md §10). Only entries with `available: true` are
// rendered. A page becomes available only when its spec delivers a functional page (FR-UI-001).

export const NAVIGATION = [
  {
    group: "Operate",
    items: [
      { id: "overview", label: "Overview", href: "/app/overview.html", icon: "activity", spec: "06", available: false },
      { id: "storage-explorer", label: "Storage explorer", href: "/app/storage-explorer.html", icon: "database", spec: "06", available: false },
      { id: "access-intelligence", label: "Access intelligence", href: "/app/access-intelligence.html", icon: "activity", spec: "03", available: false },
      { id: "recommendations", label: "Recommendations", href: "/app/recommendations.html", icon: "list-checks", spec: "05", available: false },
      { id: "cost-simulator", label: "Cost simulator", href: "/app/cost-simulator.html", icon: "cpu", spec: "04", available: false },
      { id: "restore-center", label: "Restore center", href: "/app/restore-center.html", icon: "archive", spec: "08", available: false },
    ],
  },
  {
    group: "Govern",
    items: [
      { id: "policies", label: "Policy management", href: "/app/policies.html", icon: "shield-check", spec: "04", available: false },
      { id: "audit-logs", label: "Audit logs", href: "/app/audit-logs.html", icon: "list-checks", spec: "06", available: false },
    ],
  },
  {
    group: "Observe",
    items: [
      { id: "event-monitor", label: "Event monitor", href: "/app/event-monitor.html", icon: "activity", spec: "07", available: false },
      { id: "system-health", label: "System health", href: "/app/system-health.html", icon: "server", spec: "01", available: true },
    ],
  },
  {
    group: "Research",
    items: [
      { id: "digital-twin", label: "Storage digital twin", href: "/app/digital-twin.html", icon: "cpu", spec: "09", available: false },
      { id: "research-lab", label: "Research laboratory", href: "/app/research-lab.html", icon: "cpu", spec: "09", available: false },
      { id: "results", label: "Experimental results", href: "/app/results.html", icon: "list-checks", spec: "10", available: false },
    ],
  },
  {
    group: "Admin",
    items: [{ id: "settings", label: "Settings", href: "/app/settings.html", icon: "cpu", spec: "06", available: false }],
  },
];

/** Groups containing only available items; empty groups are dropped. */
export function availableNavigation() {
  return NAVIGATION.map((g) => ({ group: g.group, items: g.items.filter((i) => i.available) })).filter(
    (g) => g.items.length > 0,
  );
}
