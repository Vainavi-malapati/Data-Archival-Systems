// Thin wrapper over the vendored Chart.js (global `Chart`, loaded by a classic <script>).
// Charts only ever receive data returned by the API.

const registry = new WeakMap();
export const PALETTE = ["#0d9488", "#2563eb", "#d97706", "#dc2626", "#7c3aed", "#16a34a", "#64748b", "#0f172a"];
export const CLASS_COLORS = { STANDARD: "#2563eb", STANDARD_IA: "#d97706", GLACIER: "#0d9488" };

function themeColors() {
  const s = getComputedStyle(document.documentElement);
  return { text: s.getPropertyValue("--color-text-muted").trim() || "#475569", grid: s.getPropertyValue("--color-border").trim() || "#e2e8f0" };
}

export function chart(canvas, config) {
  if (typeof window.Chart === "undefined") {
    canvas.replaceWith(Object.assign(document.createElement("p"), { className: "muted", textContent: "Chart library unavailable." }));
    return null;
  }
  registry.get(canvas)?.destroy();
  const c = themeColors();
  window.Chart.defaults.color = c.text;
  window.Chart.defaults.borderColor = c.grid;
  window.Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  const instance = new window.Chart(canvas, {
    ...config,
    options: { responsive: true, maintainAspectRatio: false, animation: { duration: 250 }, ...(config.options || {}) },
  });
  registry.set(canvas, instance);
  return instance;
}

export function canvasBox(label, tall = false) {
  const wrap = document.createElement("div");
  wrap.className = tall ? "chart chart--tall" : "chart";
  const canvas = document.createElement("canvas");
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", label);
  wrap.append(canvas);
  return { wrap, canvas };
}
