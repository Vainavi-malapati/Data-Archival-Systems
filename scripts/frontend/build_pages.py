"""Generate the console page HTML files from one accessible skeleton.

Usage: python scripts/frontend/build_pages.py
Each page loads the shared CSS, optional vendored Chart.js and its page module from
frontend/js/pages/<id>.js. The System Health page is maintained by hand and not generated.
"""

from __future__ import annotations

from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PAGES = [
    (
        "overview",
        "Overview",
        "Monitored objects, storage, events, recommendations and model status from the backend.",
        True,
    ),
    (
        "datasets",
        "Datasets",
        "Generate the synthetic demonstration workload, import CSV access logs or reset demo data.",
        False,
    ),
    (
        "objects",
        "Object explorer",
        "Search, filter and inspect monitored objects and their current recommendation.",
        False,
    ),
    (
        "object",
        "Object details",
        "Metadata, access history, forecast, cost comparison, recommendations and audit history.",
        True,
    ),
    ("live", "Live activity", "Event-driven re-evaluation: synthetic events enter the real ingestion pipeline.", True),
    (
        "intelligence",
        "Access intelligence",
        "Forecasting models, evaluation metrics and per-object access forecasts.",
        True,
    ),
    (
        "recommendations",
        "Recommendations",
        "Explainable decisions with receipts. Approve or reject simulated transitions.",
        False,
    ),
    ("cost", "Cost simulator", "Counterfactual expected cost of each storage class for an object profile.", True),
    ("policies", "Policy management", "Policy Shield rules. Preview the impact of a change before saving it.", False),
    ("audit", "Audit log", "Append-only record of state-changing actions.", False),
    (
        "users",
        "User management",
        "Assign roles, issue password reset links and deactivate accounts (administrators only).",
        False,
    ),
    ("profile", "Your profile", "Account details, change password and sign out.", False),
    (
        "research",
        "Research laboratory",
        "Replay baseline strategies and ablations on seeded synthetic workloads.",
        False,
    ),
    ("results", "Results & reports", "Results of executed experiments, publication figures and exports.", True),
]

TEMPLATE = """<!doctype html>
<html lang="en">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <title>{title} · ArchivalIQ</title>
    <link rel="icon" href="data:," />
    <script src="/js/theme-init.js"></script>
    <link rel="stylesheet" href="/css/tokens.css" />
    <link rel="stylesheet" href="/css/base.css" />
    <link rel="stylesheet" href="/css/layout.css" />
    <link rel="stylesheet" href="/css/components.css" />
    <link rel="stylesheet" href="/css/app.css" />
{chart}    <script type="module" src="/js/pages/{id}.js"></script>
  </head>
  <body data-page="{id}">
    <a class="skip-link" href="#content">Skip to main content</a>
    <div class="app">
      <aside class="sidebar" id="sidebar" aria-label="Primary">
        <a class="brand" href="/">
          <svg class="icon" aria-hidden="true" focusable="false"><use href="/vendor/lucide/sprite.svg#archive"></use></svg>
          <span>ArchivalIQ</span>
        </a>
        <nav id="primary-nav" aria-label="Console"></nav>
      </aside>
      <div class="main">
        <header class="topbar">
          <button class="btn btn--ghost btn--icon menu-button" id="menu-button" type="button" aria-controls="sidebar"
            aria-expanded="false" aria-label="Open navigation"></button>
          <p class="topbar__title">Console</p>
          <button class="btn btn--ghost btn--icon" id="theme-toggle" type="button" aria-pressed="false" aria-label="Dark theme"></button>
        </header>
        <div class="mode-banner" id="mode-banner" role="region" aria-label="Operating mode" aria-live="polite">
          <span class="muted">Loading operating mode…</span>
        </div>
        <main id="content" class="content" tabindex="-1">
          <div class="page-header">
            <div>
              <h1>{title}</h1>
              <p>{description}</p>
            </div>
            <div class="toolbar" id="page-actions"></div>
          </div>
          <div id="page-root" class="stack"></div>
          <noscript><p class="state state--error">This console requires JavaScript.</p></noscript>
        </main>
      </div>
    </div>
  </body>
</html>
"""


def main() -> None:
    for page_id, title, description, uses_chart in PAGES:
        chart = '    <script src="/vendor/chartjs/chart.umd.min.js"></script>\n' if uses_chart else ""
        html = TEMPLATE.format(id=page_id, title=escape(title), description=escape(description), chart=chart)
        (ROOT / "frontend" / "app" / f"{page_id}.html").write_text(html, encoding="utf8", newline="\n")
    print(f"wrote {len(PAGES)} pages")


if __name__ == "__main__":
    main()
