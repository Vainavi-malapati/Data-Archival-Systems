"""Browser: instant registration, guest demo, forgot password -> admin reset link -> reset, profile."""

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


def test_register_gets_instant_read_only_access(browser: Browser, healthy_url: str):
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
    user.wait_for_url("**/app/overview.html")
    expect(user.get_by_test_id("current-user")).to_contain_text("viewer")
    expect(user.get_by_test_id("demo-banner")).to_be_visible()
    expect(user.get_by_role("link", name="User management")).to_have_count(0)

    # Profile: change password, then sign out and back in with the new one.
    user.get_by_test_id("current-user").click()
    user.wait_for_url("**/app/profile.html")
    expect(user.locator("#page-root")).to_contain_text(email)
    user.fill("#current-password", "analyst-pass-123")
    user.fill("#new-password", "analyst-pass-456")
    user.fill("#confirm-password", "analyst-pass-456")
    user.click("#change-submit")
    expect(user.locator("#page-root")).to_contain_text("Password changed")
    user.get_by_test_id("profile-logout").click()
    user.wait_for_url("**/app/login.html")
    user.fill("#email", email)
    user.fill("#password", "analyst-pass-456")
    user.click("#login-submit")
    user.wait_for_url("**/app/overview.html")
    assert errors == [], errors
    ctx.close()


def test_try_live_demo(browser: Browser, healthy_url: str):
    ctx = browser.new_context()
    page = ctx.new_page()
    page.goto(f"{healthy_url}/app/login.html")
    page.get_by_test_id("try-demo").click()
    page.wait_for_url("**/app/overview.html")
    expect(page.get_by_test_id("demo-banner")).to_be_visible()
    page.goto(f"{healthy_url}/app/profile.html")
    expect(page.locator("#page-root")).to_contain_text("Guest demo sessions have no password")
    ctx.close()


def test_forgot_password_admin_link_reset(admin_page: Page, browser: Browser, healthy_url: str):
    email = f"forgot-{uuid.uuid4().hex[:8]}@example.test"
    ctx = browser.new_context()
    user = ctx.new_page()
    user.goto(f"{healthy_url}/app/login.html#register")
    user.fill("#reg-name", "Forgetful User")
    user.fill("#reg-email", email)
    user.fill("#reg-password", "first-pass-123")
    user.fill("#reg-confirm", "first-pass-123")
    user.click("#register-submit")
    user.wait_for_url("**/app/overview.html")
    ctx.clear_cookies()
    user.goto(f"{healthy_url}/app/login.html")
    user.click("#show-forgot")
    user.fill("#forgot-email", email)
    user.click("#forgot-submit")
    expect(user.locator("#form-status")).to_contain_text("administrator will send you a one-time reset link")

    admin_page.goto(f"{healthy_url}/app/users.html")
    row = admin_page.get_by_test_id("user-row").filter(has_text=email)
    expect(row).to_contain_text("Requested")
    links: list[str] = []

    def on_dialog(d):
        if d.type == "prompt":
            links.append(d.default_value)
        d.accept()

    admin_page.on("dialog", on_dialog)
    row.get_by_test_id("reset-link").click()
    for _ in range(50):  # the prompt opens after the API call returns
        if links:
            break
        admin_page.wait_for_timeout(100)
    assert links and "/app/reset.html?token=" in links[0]

    user.goto(links[0])
    user.wait_for_url("**/app/reset.html")  # token removed from the address bar
    user.fill("#new-password", "second-pass-456")
    user.fill("#confirm-password", "second-pass-456")
    user.click("#reset-submit")
    expect(user.locator("#form-status")).to_contain_text("Password updated")
    user.goto(f"{healthy_url}/app/login.html")
    user.fill("#email", email)
    user.fill("#password", "second-pass-456")
    user.click("#login-submit")
    user.wait_for_url("**/app/overview.html")
    ctx.close()
