// Shared password-form helpers: show/hide toggles, field messages, policy validation.
import { clear, icon } from "./dom.js";

export function initToggles(root = document) {
  for (const btn of root.querySelectorAll("[data-toggle]")) {
    const input = document.getElementById(btn.dataset.toggle);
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
}

export function setMsg(input, text, kind = "error") {
  const msg = document.getElementById(input.getAttribute("aria-describedby"));
  msg.textContent = text || "";
  msg.className = `field-msg ${text ? `field-msg--${kind}` : ""}`;
  input.setAttribute("aria-invalid", text && kind === "error" ? "true" : "false");
}

/** Returns an error message or null (mirrors the server policy). */
export function passwordProblem(pw) {
  if (pw.length < 10) return `Too short: ${pw.length}/10 characters.`;
  if (!/[A-Za-z]/.test(pw) || !/\d/.test(pw)) return "Include at least one letter and one number.";
  return null;
}

export function checkPair(pwInput, confirmInput) {
  const problem = passwordProblem(pwInput.value);
  setMsg(pwInput, problem || "Password meets the requirements.", problem ? "error" : "ok");
  let ok = !problem;
  if (!confirmInput.value) {
    setMsg(confirmInput, "Re-enter the password.");
    ok = false;
  } else if (confirmInput.value !== pwInput.value) {
    setMsg(confirmInput, "Passwords do not match.");
    ok = false;
  } else setMsg(confirmInput, "Passwords match.", "ok");
  return ok;
}
