// The only module allowed to call fetch() (docs/RULES.md §4).
// Every call resolves (never throws) to a uniform result object so pages can render
// loading / success / error states deterministically.

const DEFAULT_TIMEOUT_MS = 10000;

/**
 * @typedef {Object} ApiResult
 * @property {boolean} ok          - true for 2xx responses
 * @property {number|null} status  - HTTP status, or null when no response was received
 * @property {any} data            - parsed JSON body (also present for error responses with a JSON body)
 * @property {string|null} requestId
 * @property {null|{kind: "network"|"timeout"|"http"|"parse"|"aborted", message: string}} error
 */

/**
 * GET a JSON resource from the same-origin API.
 * @param {string} path - must start with /api/
 * @param {{timeoutMs?: number, signal?: AbortSignal}} [options]
 * @returns {Promise<ApiResult>}
 */
export async function apiGet(path, { timeoutMs = DEFAULT_TIMEOUT_MS, signal } = {}) {
  if (!path.startsWith("/api/")) throw new Error("apiGet only accepts same-origin /api/ paths");
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);
  const onAbort = () => controller.abort();
  signal?.addEventListener("abort", onAbort, { once: true });

  try {
    const response = await fetch(path, {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "same-origin",
      signal: controller.signal,
    });
    const requestId = response.headers.get("X-Request-ID");
    let data = null;
    try {
      data = await response.json();
    } catch {
      return {
        ok: false,
        status: response.status,
        data: null,
        requestId,
        error: { kind: "parse", message: `Unexpected response from the server (HTTP ${response.status}).` },
      };
    }
    if (response.ok) return { ok: true, status: response.status, data, requestId, error: null };
    const message = data?.error?.message || `The server responded with HTTP ${response.status}.`;
    return { ok: false, status: response.status, data, requestId, error: { kind: "http", message } };
  } catch {
    if (timedOut) {
      return {
        ok: false, status: null, data: null, requestId: null,
        error: { kind: "timeout", message: `No response within ${Math.round(timeoutMs / 1000)} seconds.` },
      };
    }
    if (signal?.aborted) {
      return { ok: false, status: null, data: null, requestId: null, error: { kind: "aborted", message: "Request cancelled." } };
    }
    return {
      ok: false, status: null, data: null, requestId: null,
      error: { kind: "network", message: "The ArchivalIQ API could not be reached. Check that the server is running." },
    };
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", onAbort);
  }
}
