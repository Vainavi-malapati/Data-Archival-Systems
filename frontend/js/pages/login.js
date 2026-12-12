// Sign in and self-service registration. The server sets an HttpOnly session cookie.
import { apiGet, apiSend } from "../api/client.js";
import { clear, icon } from "../components/dom.js";
import { initThemeToggle } from "../components/theme.js";
import { notice } from "../components/ui.js";

initThemeToggle(document.getElementById("theme-toggle"));

const $ = (id) => document.getElementById(id);
const loginForm = $("login-form");
const registerForm = $("register-form");
const status = $("form-status");
const EMAIL_RE = /^[^@\s]{1,64}@[^@\s]+\.[A-Za-z]{2,}$/;

function safeNext() {
  const next = new URLSearchParams(window.location.search).get("next") || "";
  return next.startsWith("/app/") && !next.startsWith("//") && !next.startsWith("/app/login") ? next : "/app/overview.html";
}

function go(user) {
  window.location.assign(user.approved ? safeNext() : "/app/pending.html");
}

// Already signed in? Skip the form.
apiGet("/api/v1/auth/me").then((r) => {
  if (r.ok && r.data.authenticated) go(r.data);
});

function setMsg(input, text, kind = "error") {
  const msg = $(input.getAttribute("aria-describedby"));
  msg.textContent = text || "";
  msg.className = `field-msg ${text ? `field-msg--${kind}` : ""}`;
  input.setAttribute("aria-invalid", text && kind === "error" ? "true" : "false");
}

const forgotForm = $("forgot-form");

function showTab(which) {
  const signin = which === "signin";
  const forgot = which === "forgot";
  $("tab-signin").setAttribute("aria-selected", String(signin || forgot));
  $("tab-register").setAttribute("aria-selected", String(which === "register"));
  loginForm.hidden = !signin;
  registerForm.hidden = which !== "register";
  forgotForm.hidden = !forgot;
  $("auth-title").textContent = which === "register" ? "Create your account" : forgot ? "Account recovery" : "Welcome back";
  $("auth-sub").textContent = which === "register"
    ? "Free account with instant read-only access to the synthetic demo."
    : "Sign in to your ArchivalIQ account.";
  document.title = `${which === "register" ? "Create account" : forgot ? "Reset password" : "Sign in"} · ArchivalIQ`;
  clear(status);
  ({ signin: $("email"), register: $("reg-name"), forgot: $("forgot-email") })[which].focus();
}

$("show-forgot").addEventListener("click", () => {
  $("forgot-email").value = $("email").value;
  showTab("forgot");
});

forgotForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clear(status);
  const email = $("forgot-email");
  if (!EMAIL_RE.test(email.value.trim())) return setMsg(email, "Enter a valid email address.");
  setMsg(email, "");
  const btn = $("forgot-submit");
  btn.disabled = true;
  btn.textContent = "Sending…";
  const r = await apiSend("POST", "/api/v1/auth/forgot", { email: email.value.trim() });
  btn.disabled = false;
  btn.textContent = "Request reset link";
  status.append(r.ok ? notice("ok", r.data.delivery === "email" ? "Check your email" : "Request recorded", r.data.message)
    : notice("error", "Could not request a reset", r.error.message));
});

$("try-demo").addEventListener("click", async () => {
  const btn = $("try-demo");
  btn.disabled = true;
  clear(status);
  const r = await apiSend("POST", "/api/v1/auth/demo", {});
  btn.disabled = false;
  if (r.ok) return window.location.assign("/app/overview.html");
  status.append(notice("error", "Demo unavailable", r.error.message));
});

$("tab-signin").addEventListener("click", () => showTab("signin"));
$("tab-register").addEventListener("click", () => showTab("register"));
for (const b of document.querySelectorAll("[data-switch]")) b.addEventListener("click", () => showTab(b.dataset.switch));
if (window.location.hash === "#register") showTab("register");

// Show / hide password buttons.
for (const btn of document.querySelectorAll("[data-toggle]")) {
  const input = $(btn.dataset.toggle);
  const render = () => {
    const shown = input.type === "text";
    clear(btn).append(icon(shown ? "eye-off" : "eye"));
    btn.setAttribute("aria-label", shown ? "Hide password" : "Show password");
    btn.setAttribute("aria-pressed", String(shown));
  };
  btn.addEventListener("click", () => {
    input.type = input.type === "password" ? "text" : "password";
    render();
    input.focus();
  });
  render();
}

// ------------------------------------------------------------------ sign in
loginForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clear(status);
  const email = $("email");
  const password = $("password");
  let ok = true;
  if (!EMAIL_RE.test(email.value.trim())) { setMsg(email, "Enter a valid email address."); ok = false; } else setMsg(email, "");
  if (!password.value) { setMsg(password, "Enter your password."); ok = false; } else setMsg(password, "");
  if (!ok) return;
  const btn = $("login-submit");
  btn.disabled = true;
  btn.textContent = "Signing in…";
  const r = await apiSend("POST", "/api/v1/auth/login", { email: email.value.trim(), password: password.value });
  btn.disabled = false;
  btn.textContent = "Sign in";
  if (r.ok) return go(r.data);
  password.value = "";
  status.append(notice("error", r.status === 429 ? "Too many attempts" : "Sign-in failed", r.error.message));
  password.focus();
});

// ------------------------------------------------------------------ register
function strength(pw) {
  let s = 0;
  if (pw.length >= 10) s += 1;
  if (pw.length >= 14) s += 1;
  if (/[a-z]/.test(pw) && /[A-Z]/.test(pw)) s += 1;
  if (/\d/.test(pw)) s += 1;
  if (/[^A-Za-z0-9]/.test(pw)) s += 1;
  return s;
}

function validatePassword() {
  const pw = $("reg-password");
  const v = pw.value;
  const bar = $("strength-bar");
  const s = strength(v);
  bar.style.width = `${(s / 5) * 100}%`;
  bar.style.background = s <= 2 ? "var(--color-error)" : s === 3 ? "var(--color-warning)" : "var(--color-success)";
  if (!v) return setMsg(pw, "At least 10 characters, including a letter and a number.", "info"), false;
  if (v.length < 10) return setMsg(pw, `Too short: ${v.length}/10 characters.`), false;
  if (!/[A-Za-z]/.test(v) || !/\d/.test(v)) return setMsg(pw, "Include at least one letter and one number."), false;
  setMsg(pw, s >= 4 ? "Strong password." : "Acceptable password.", "ok");
  return true;
}

function validateConfirm() {
  const c = $("reg-confirm");
  if (!c.value) return setMsg(c, "Re-enter your password."), false;
  if (c.value !== $("reg-password").value) return setMsg(c, "Passwords do not match."), false;
  setMsg(c, "Passwords match.", "ok");
  return true;
}

$("reg-password").addEventListener("input", () => { validatePassword(); if ($("reg-confirm").value) validateConfirm(); });
$("reg-confirm").addEventListener("input", validateConfirm);
$("reg-email").addEventListener("blur", () => {
  const e = $("reg-email");
  if (e.value) setMsg(e, EMAIL_RE.test(e.value.trim()) ? "" : "Enter a valid email address.");
});

registerForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  clear(status);
  const name = $("reg-name");
  const email = $("reg-email");
  let ok = true;
  if (!name.value.trim()) { setMsg(name, "Enter your name."); ok = false; } else setMsg(name, "");
  if (!EMAIL_RE.test(email.value.trim())) { setMsg(email, "Enter a valid email address."); ok = false; } else setMsg(email, "");
  ok = validatePassword() && ok;
  ok = validateConfirm() && ok;
  if (!ok) {
    registerForm.querySelector('[aria-invalid="true"]')?.focus();
    return;
  }
  const btn = $("register-submit");
  btn.disabled = true;
  btn.textContent = "Creating account…";
  const r = await apiSend("POST", "/api/v1/auth/register", { name: name.value.trim(), email: email.value.trim(), password: $("reg-password").value });
  btn.disabled = false;
  btn.textContent = "Create account";
  if (r.ok) return go(r.data);
  if (r.status === 422 && Array.isArray(r.data?.error?.details) && r.data.error.details.length) {
    for (const d of r.data.error.details) {
      const field = d.loc?.at(-1);
      const map = { name: "reg-name", email: "reg-email", password: "reg-password" };
      if (map[field]) setMsg($(map[field]), String(d.msg).replace(/^Value error, /, ""));
    }
    status.append(notice("error", "Please correct the highlighted fields", null));
  } else {
    status.append(notice("error", r.status === 409 ? "Account already exists" : "Could not create account", r.error.message));
  }
});
