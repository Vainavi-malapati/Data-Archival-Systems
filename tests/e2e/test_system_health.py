"""System Health page and console shell, end to end (spec 01 Requirement 7)."""

from __future__ import annotations

import re

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.e2e

HEALTH = "/app/system-health.html"


def _track(page: Page, base_url: str) -> tuple[list[str], list[str]]:
    """Collect console errors (incl. CSP violations) and any request leaving the origin."""
    errors: list[str] = []
    external: list[str] = []
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on(
        "request",
        lambda r: external.append(r.url) if not r.url.startswith((base_url, "data:")) else None,
    )
    return errors, external


def test_ready_state_shows_real_values(page: Page, healthy_url: str):
    errors, external = _track(page, healthy_url)
    page.goto(healthy_url + HEALTH)

    status = page.get_by_test_id("overall-status")
    expect(status).to_have_attribute("data-state", "ready")
    expect(status).to_contain_text("Ready: all required dependencies are healthy")
    for check in ("database", "migrations", "worker", "job_queue"):
        expect(page.locator(f'[data-check="{check}"] .badge')).to_have_attribute(
            "data-status", "ok"
        )
    expect(page.locator('[data-check="database"]')).to_contain_text(re.compile(r"\d+(\.\d+)? ms"))
    expect(page.locator('[data-check="migrations"]')).to_contain_text("0001_foundation")
    expect(page.locator('[data-check="worker"]')).to_contain_text("Active workers")

    expect(page.get_by_test_id("mode-value")).to_have_text("LOCAL")
    expect(page.get_by_test_id("provenance-value")).to_have_text("SAMPLE · SYNTHETIC")
    expect(page.get_by_test_id("mutations-value")).to_have_text("Disabled")

    nav = page.get_by_role("navigation", name="Console")
    expect(nav.get_by_role("link")).to_have_count(1)
    expect(nav.get_by_role("link", name="System health")).to_have_attribute("aria-current", "page")

    assert errors == [], errors
    assert external == [], external


def test_real_database_outage_is_reported(page: Page, degraded_url: str):
    page.goto(degraded_url + HEALTH)
    status = page.get_by_test_id("overall-status")
    expect(status).to_have_attribute("data-state", "not_ready")
    expect(status).to_have_attribute("role", "alert")
    expect(status).to_contain_text("Failing: database, migrations, worker")
    expect(page.locator('[data-check="database"] .badge')).to_have_attribute(
        "data-status", "unavailable"
    )
    expect(page.locator('[data-check="database"]')).to_contain_text("connection failed")
    expect(page.locator("body")).not_to_contain_text("not-a-real-password")


def test_network_failure_simulated_then_retry(page: Page, healthy_url: str):
    """Simulated: Playwright aborts the readiness request to exercise the error state."""
    page.route("**/api/v1/health/ready", lambda route: route.abort())
    page.goto(healthy_url + HEALTH)
    status = page.locator("#health-status")
    expect(status).to_have_attribute("data-state", "error")
    expect(status).to_contain_text("Could not load system health")
    expect(page.locator("#health-checks")).to_be_hidden()

    page.unroute("**/api/v1/health/ready")
    page.get_by_test_id("retry-button").click()
    expect(page.get_by_test_id("overall-status")).to_have_attribute("data-state", "ready")


def test_refresh_button_reloads(page: Page, healthy_url: str):
    page.goto(healthy_url + HEALTH)
    expect(page.get_by_test_id("overall-status")).to_have_attribute("data-state", "ready")
    with page.expect_response("**/api/v1/health/ready") as response:
        page.get_by_role("button", name="Refresh").click()
    assert response.value.status == 200
    expect(page.locator("#last-updated")).to_contain_text("Last attempt")


def test_theme_toggle_persists(page: Page, healthy_url: str):
    page.goto(healthy_url + HEALTH)
    html = page.locator("html")
    toggle = page.get_by_role("button", name="Dark theme")
    initial = html.get_attribute("data-theme")
    toggle.click()
    toggled = "dark" if initial == "light" else "light"
    expect(html).to_have_attribute("data-theme", toggled)
    expect(toggle).to_have_attribute("aria-pressed", str(toggled == "dark").lower())
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", toggled)


def test_keyboard_navigation(page: Page, healthy_url: str):
    page.goto(healthy_url + HEALTH)
    expect(page.get_by_test_id("overall-status")).to_have_attribute("data-state", "ready")
    page.keyboard.press("Tab")
    expect(page.get_by_role("link", name="Skip to main content")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#content")).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.get_by_label("Auto-refresh every 15 s")).to_be_focused()
    page.keyboard.press("Space")
    expect(page.get_by_label("Auto-refresh every 15 s")).to_be_checked()
    page.keyboard.press("Tab")
    expect(page.get_by_role("button", name="Refresh")).to_be_focused()


def test_mobile_layout_menu(page: Page, healthy_url: str):
    page.set_viewport_size({"width": 375, "height": 800})
    page.goto(healthy_url + HEALTH)
    menu = page.get_by_role("button", name="Open navigation")
    expect(menu).to_be_visible()
    expect(page.locator("#sidebar")).to_have_attribute("inert", "")
    menu.click()
    expect(page.get_by_role("button", name="Close navigation")).to_have_attribute(
        "aria-expanded", "true"
    )
    expect(page.get_by_role("link", name="System health")).to_be_focused()
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Open navigation")).to_be_focused()
    # No horizontal overflow at 375 px.
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_desktop_layout(page: Page, healthy_url: str):
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(healthy_url + HEALTH)
    expect(page.get_by_role("button", name="Open navigation")).to_be_hidden()
    expect(page.get_by_role("navigation", name="Console")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")


def test_landing_page(page: Page, healthy_url: str):
    errors, external = _track(page, healthy_url)
    page.goto(healthy_url + "/")
    expect(page.get_by_role("heading", level=1)).to_have_text(
        "Predict access. Optimize costs. Archive with confidence."
    )
    expect(page.get_by_test_id("mode-value")).to_have_text("LOCAL")
    page.get_by_role("link", name="Open system health").click()
    expect(page).to_have_url(healthy_url + HEALTH)
    assert errors == [], errors
    assert external == [], external
