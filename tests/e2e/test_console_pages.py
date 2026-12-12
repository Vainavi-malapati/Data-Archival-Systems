"""Every console page loads against a real API with no JavaScript or CSP errors (empty database)."""

from __future__ import annotations

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

PAGES = [
    "overview",
    "datasets",
    "objects",
    "live",
    "intelligence",
    "recommendations",
    "cost",
    "policies",
    "audit",
    "research",
    "results",
    "system-health",
]


@pytest.mark.parametrize("name", PAGES)
def test_page_loads_without_errors(page: Page, healthy_url: str, name: str):
    errors: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{healthy_url}/app/{name}.html")
    expect(page.get_by_role("heading", level=1)).to_be_visible()
    expect(page.get_by_test_id("mode-value")).to_have_text("LOCAL")
    page.wait_for_timeout(800)
    expect(page.locator('[data-state="loading"]')).to_have_count(0)
    assert errors == [], errors


def test_cost_simulator_runs_backend_calculation(page: Page, healthy_url: str):
    page.goto(f"{healthy_url}/app/cost.html")
    page.fill("#max-delay", "1")
    page.get_by_test_id("simulate").click()
    expect(page.get_by_test_id("best-class")).to_contain_text("Lowest expected cost within the retrieval limit")
    expect(page.locator("table").first).to_contain_text("Glacier Flexible")


def test_live_page_labels_simulation(page: Page, healthy_url: str):
    page.goto(f"{healthy_url}/app/live.html")
    expect(page.get_by_test_id("live-banner")).to_contain_text("LIVE SYNTHETIC WORKLOAD — LOCAL SIMULATION")
