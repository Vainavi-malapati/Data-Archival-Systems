// The only module allowed to call fetch() (docs/RULES.md §4).
// Every call resolves (never throws) to a uniform result object so pages can render
// loading / success / error states deterministically.

const DEFAULT_TIMEOUT_MS = 15000;

/**
 * @typedef {Object} ApiResult
 * @property {boolean} ok
 * @property {number|null} status
 * @property {any} data
 * @property {string|null} requestId
 * @property {null|{kind: "network"|"timeout"|"http"|"parse"|"aborted", message: string}} error
 */

async function request(method, path, { body, contentType, timeoutMs = DEFAULT_TIMEOUT_MS, signal } = {}) {
  if (!path.startsWith("/api/")) throw new Error("API calls must use same-origin /api/ paths");
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort, { once: true });
  // Custom header required by the backend CSRF check on state-changing requests.
  const headers = { Accept: "application/json", "X-Requested-With": "ArchivalIQ" };
  let payload;
  if (body !== undefined) {
    headers["Content-Type"] = contentType || "application/json";
    payload = contentType ? body : JSON.stringify(body);
  }
  try {
    const response = await fetch(path, { method, headers, body: payload, credentials: "same-origin", signal: controller.signal });
    const requestId = response.headers.get("X-Request-ID");
    if (response.status === 401 && !path.startsWith("/api/v1/auth/") && document.body?.dataset.requireAuth !== "false") {
      const next = encodeURIComponent(window.location.pathname + window.location.search);
      window.location.assign(`/app/login.html?next=${next}`);
    }
    let data = null;
    try {
      data = await response.json();
    } catch {
      return { ok: false, status: response.status, data: null, requestId,
        error: { kind: "parse", message: `Unexpected response from the server (HTTP ${response.status}).` } };
    }
    if (response.ok) return { ok: true, status: response.status, data, requestId, error: null };
    const message = data?.error?.message || `The server responded with HTTP ${response.status}.`;
    return { ok: false, status: response.status, data, requestId, error: { kind: "http", message } };
  } catch {
    if (timedOut) {
      return { ok: false, status: null, data: null, requestId: null,
        error: { kind: "timeout", message: `No response within ${Math.round(timeoutMs / 1000)} seconds.` } };
    }
    if (signal?.aborted) {
      return { ok: false, status: null, data: null, requestId: null, error: { kind: "aborted", message: "Request cancelled." } };
    }
    return { ok: false, status: null, data: null, requestId: null,
      error: { kind: "network", message: "The ArchivalIQ API could not be reached. Check that the server is running." } };
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}

/** GET a JSON resource. */
export function apiGet(path, options = {}) {
  return request("GET", path, options);
}

/** POST/PUT JSON (or raw text when contentType is given). */
export function apiSend(method, path, body, options = {}) {
  return request(method, path, { ...options, body });
}

/** Build a query string, skipping empty values. */
export function qs(params) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}
