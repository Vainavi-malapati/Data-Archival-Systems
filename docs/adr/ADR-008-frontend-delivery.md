# ADR-008: Vendored frontend libraries, same-origin static delivery and strict CSP

- Status: Accepted
- Date: 2026-12-12

## Context

The frontend must be vanilla HTML, CSS and JavaScript. A strict Content-Security-Policy is required to mitigate XSS (SEC-XSS-001, SEC-HDR-001).

## Decision

- Chart.js and Lucide are vendored under `frontend/vendor/<lib>/` with their licence files and pinned versions. Each library is added only when the first page that uses it lands.
- The API serves `frontend/` as static files from the same origin. In deployment the reverse proxy may serve them directly.
- CSP: `default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`.
- No inline scripts, no inline styles, no CDNs.

## Consequences

- No CORS is needed in the default setup, and no third-party runtime requests are made.
- Library upgrades are manual. Versions are recorded in `frontend/vendor/README.md`.
