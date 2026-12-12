// Application shell: sidebar navigation, responsive menu, theme toggle and the operating-mode
// banner shown on every console page (FR-OPS-005, FR-UI-006).
import { apiGet } from "../api/client.js";
import { availableNavigation } from "../config/navigation.js";
import { clear, el, icon } from "./dom.js";
import { initThemeToggle } from "./theme.js";

function renderNavigation(container, activeId) {
  clear(container);
  for (const group of availableNavigation()) {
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
export function mountShell({ pageId }) {
  renderNavigation(document.getElementById("primary-nav"), pageId);
  initMenu(document.getElementById("menu-button"), document.getElementById("sidebar"));
  initThemeToggle(document.getElementById("theme-toggle"));
  return renderModeBanner(document.getElementById("mode-banner"));
}
