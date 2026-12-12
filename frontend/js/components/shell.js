// Application shell: sidebar navigation, responsive menu, theme toggle and the operating-mode
// banner shown on every console page (FR-OPS-005, FR-UI-006).
import { apiGet, apiSend } from "../api/client.js";
import { availableNavigation } from "../config/navigation.js";
import { clear, el, icon } from "./dom.js";
import { initThemeToggle } from "./theme.js";

function renderNavigation(container, activeId, role = null) {
  clear(container);
  for (const group of availableNavigation(role)) {
    const headingId = `nav-group-${group.group.toLowerCase()}`;
    const list = el("ul", { class: "nav-list", "aria-labelledby": headingId });
    for (const item of group.items) {
      const link = el("a", { class: "nav-link", href: item.href }, [icon(item.icon), el("span", { text: item.label })]);
      if (item.id === activeId) link.setAttribute("aria-current", "page");
      list.append(el("li", {}, [link]));
    }
    container.append(
      el("div", { class: "nav-group" }, [el("p", { class: "nav-group__title", id: headingId, text: group.group }), list]),
    );
  }
}

function initMenu(button, sidebar) {
  const narrow = window.matchMedia("(max-width: 960px)");
  // A collapsed off-canvas sidebar must not be reachable by keyboard or screen readers.
  const syncInert = () => {
    if (narrow.matches && sidebar.dataset.open !== "true") sidebar.setAttribute("inert", "");
    else sidebar.removeAttribute("inert");
  };
  const setOpen = (open) => {
    sidebar.dataset.open = String(open);
    button.setAttribute("aria-expanded", String(open));
    button.setAttribute("aria-label", open ? "Close navigation" : "Open navigation");
    clear(button).append(icon(open ? "x" : "menu"));
    syncInert();
    if (open) (sidebar.querySelector('[aria-current="page"]') ?? sidebar.querySelector("a"))?.focus();
  };
  narrow.addEventListener("change", syncInert);
  button.addEventListener("click", () => setOpen(sidebar.dataset.open !== "true"));
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && sidebar.dataset.open === "true") {
      setOpen(false);
      button.focus();
    }
  });
  setOpen(false);
}

function bannerItem(label, value, badgeClass, iconName, testId) {
  return el("span", { class: "mode-banner__item" }, [
    el("span", { text: `${label}:` }),
    el("span", { class: `badge ${badgeClass}`, dataset: { testid: testId } }, [icon(iconName), el("span", { text: value })]),
  ]);
}

export async function renderModeBanner(banner) {
  banner.setAttribute("aria-busy", "true");
  const result = await apiGet("/api/v1/system/info");
  banner.removeAttribute("aria-busy");
  clear(banner);
  if (!result.ok) {
    banner.append(
      el("span", { class: "badge badge--error", dataset: { testid: "mode-unavailable" } }, [
        icon("circle-alert"),
        el("span", { text: "Operating mode unknown: API unreachable" }),
      ]),
    );
    return null;
  }
  const info = result.data;
  const mutations = info.cloud_mutations_enabled;
  banner.append(
    bannerItem("Mode", info.operating_mode.toUpperCase(), "", "server", "mode-value"),
    bannerItem("Data", info.allowed_provenance.join(" · "), "", "database", "provenance-value"),
    bannerItem(
      "Cloud mutations",
      mutations ? "Enabled" : "Disabled",
      mutations ? "badge--warn" : "badge--ok",
      mutations ? "triangle-alert" : "cloud-off",
      "mutations-value",
    ),
    el("span", { class: "mode-banner__item muted", text: `Environment: ${info.environment} · v${info.version}` }),
  );
  return info;
}

/**
 * Initialise the shell for a console page.
 * @param {{pageId: string}} options
 */
async function renderUser(requireAuth) {
  const toggle = document.getElementById("theme-toggle");
  const box = el("div", { class: "row", id: "user-box" });
  toggle.before(box);
  const r = await apiGet("/api/v1/auth/me");
  if (!r.ok || !r.data.authenticated) {
    if (requireAuth && (r.status === 401 || (r.ok && !r.data.authenticated))) {
      window.location.assign(`/app/login.html?next=${encodeURIComponent(location.pathname + location.search)}`);
      return null;
    }
    box.append(el("a", { class: "btn btn--secondary", href: "/app/login.html", text: "Sign in" }));
    return null;
  }
  const logout = el("button", { class: "btn btn--ghost", type: "button", dataset: { testid: "logout" } }, [icon("x"), el("span", { text: "Sign out" })]);
  logout.addEventListener("click", async () => {
    await apiSend("POST", "/api/v1/auth/logout", {});
    window.location.assign("/app/login.html");
  });
  const label = r.data.is_guest ? "Guest demo · read-only" : `${r.data.display_name} · ${r.data.role}`;
  box.append(el("a", { class: "badge", href: "/app/profile.html", title: "Your profile", dataset: { testid: "current-user" } },
    [icon(r.data.is_guest ? "eye" : "shield-check"), el("span", { text: label })]), logout);
  if (r.data.role !== "administrator") {
    const banner = el("div", { class: "demo-banner", role: "note", dataset: { testid: "demo-banner" } }, [
      icon("info"),
      el("strong", { text: "Demo mode:" }),
      el("span", { text: "read-only synthetic data. Use the what-if, cost simulator and policy preview tools freely; nothing you try is saved or visible to other users." }),
      r.data.is_guest ? el("a", { href: "/app/login.html#register", text: "Create a free account" }) : null,
    ]);
    document.getElementById("mode-banner")?.after(banner);
  }
  document.body.dataset.role = r.data.role;
  if (requireAuth && !r.data.approved) {
    window.location.assign("/app/pending.html");
    return null;
  }
  renderNavigation(document.getElementById("primary-nav"), document.body.dataset.page, r.data.role);
  return r.data;
}

/**
 * Initialise the shell for a console page. Pages require sign-in unless requireAuth is false.
 * @param {{pageId: string, requireAuth?: boolean}} options
 */
export function mountShell({ pageId, requireAuth = true }) {
  document.body.dataset.requireAuth = String(requireAuth);
  document.body.dataset.page = pageId;
  renderNavigation(document.getElementById("primary-nav"), pageId);
  initMenu(document.getElementById("menu-button"), document.getElementById("sidebar"));
  initThemeToggle(document.getElementById("theme-toggle"));
  renderUser(requireAuth);
  return renderModeBanner(document.getElementById("mode-banner"));
}
