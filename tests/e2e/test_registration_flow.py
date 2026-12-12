"""Browser: create account -> pending approval -> admin approves in User management -> access granted."""

from __future__ import annotations

import uuid

import pytest
from playwright.sync_api import Browser, Page, expect

pytestmark = pytest.mark.e2e


def test_register_validation_and_password_toggle(page: Page, healthy_url: str):
    page.goto(f"{healthy_url}/app/login.html")
    page.get_by_role("tab", name="Create account").click()
    page.fill("#reg-name", "Test User")
    page.fill("#reg-email", "bad-email")
    page.fill("#reg-password", "short")
    page.fill("#reg-confirm", "different")
    page.click("#register-submit")
    expect(page.locator("#reg-email-msg")).to_have_text("Enter a valid email address.")
    expect(page.locator("#reg-password-msg")).to_contain_text("Too short")
    expect(page.locator("#reg-confirm-msg")).to_have_text("Passwords do not match.")
    toggle = page.locator('[data-toggle="reg-password"]')
    expect(page.locator("#reg-password")).to_have_attribute("type", "password")
    toggle.click()
    expect(page.locator("#reg-password")).to_have_attribute("type", "text")
    expect(toggle).to_have_attribute("aria-label", "Hide password")


def test_register_then_admin_approval(admin_page: Page, browser: Browser, healthy_url: str):
    email = f"new-{uuid.uuid4().hex[:8]}@example.test"
    ctx = browser.new_context()
    user = ctx.new_page()
    errors: list[str] = []
    user.on("pageerror", lambda e: errors.append(str(e)))
    user.goto(f"{healthy_url}/app/login.html#register")
    user.fill("#reg-name", "New Analyst")
    user.fill("#reg-email", email)
    user.fill("#reg-password", "analyst-pass-123")
    user.fill("#reg-confirm", "analyst-pass-123")
    expect(user.locator("#reg-confirm-msg")).to_have_text("Passwords match.")
    user.click("#register-submit")
    user.wait_for_url("**/app/pending.html")
    expect(user.locator("#pending-text")).to_contain_text(email)
    user.goto(f"{healthy_url}/app/objects.html")  # private page -> redirected back to pending
    user.wait_for_url("**/app/pending.html")

    admin_page.goto(f"{healthy_url}/app/users.html")
    row = admin_page.get_by_test_id("user-row").filter(has_text=email)
    expect(row).to_contain_text("Pending")
    row.get_by_test_id("approve-user").click()
    expect(admin_page.get_by_test_id("user-row").filter(has_text=email)).to_contain_text("Approved")

    user.get_by_role("button", name="Check again").click()
    user.wait_for_url("**/app/overview.html")
    expect(user.get_by_test_id("current-user")).to_contain_text("viewer")
    expect(user.get_by_role("link", name="User management")).to_have_count(0)
    assert errors == [], errors
    ctx.close()
