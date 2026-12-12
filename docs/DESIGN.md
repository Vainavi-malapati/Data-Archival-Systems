# Design System

The design system is implemented in `frontend/css/tokens.css` (tokens), `base.css`, `layout.css` and `components.css`. Pages must use the tokens, never raw colour values.

## 1. Principles

- Enterprise console: dense but calm, data first, no decoration without function.
- Honest data: every value comes from the API. Provenance and operating mode are always visible (FR-OPS-005, FR-UI-006).
- Accessible by default: WCAG 2.2 AA target, keyboard operable, visible focus (NFR-USE-001).

## 2. Colour tokens

| Token | Light | Dark | Use |
|---|---|---|---|
| `--color-primary` | `#0F172A` | `#E2E8F0` | Brand, sidebar background (light), headings |
| `--color-accent` | `#0D9488` | `#2DD4BF` | Primary buttons, active navigation, focus ring |
| `--color-accent-text` | `#0F766E` | `#5EEAD4` | Accent-coloured text and links |
| `--color-secondary` | `#2563EB` | `#60A5FA` | Secondary actions, informational |
| `--color-bg` | `#F8FAFC` | `#0B1120` | Page background |
| `--color-surface` | `#FFFFFF` | `#111827` | Cards, tables |
| `--color-success` | `#16A34A` | `#22C55E` | Status fills and icons |
| `--color-success-text` | `#15803D` | `#4ADE80` | Success text |
| `--color-warning` | `#D97706` | `#F59E0B` | Status fills and icons |
| `--color-warning-text` | `#B45309` | `#FBBF24` | Warning text |
| `--color-error` | `#DC2626` | `#F87171` | Status fills, icons and text |

**Contrast note:** the specified accent (`#0D9488`), success (`#16A34A`) and warning (`#D97706`) colours are below 4.5:1 against white, so they are not used for body-size text. The `*-text` variants are darker shades of the same hue chosen to meet AA for normal text. The original colours remain the brand fills.

## 3. Typography

- Font stack: `Inter, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`. Inter is not fetched from a CDN, because the CSP allows only `'self'`. It is used when installed locally and otherwise the system font applies. Inter may be vendored later with its OFL licence.
- Scale (rem): 0.75, 0.875, 1 (base 16 px), 1.125, 1.25, 1.5, 2.
- Monospace for identifiers, keys and hashes: `ui-monospace, "Cascadia Code", Consolas, monospace`.

## 4. Spacing, radius and elevation

- Spacing scale: 4, 8, 12, 16, 24, 32, 48 px (`--space-1` … `--space-7`).
- Radius: `--radius-sm` 6 px (inputs, badges), `--radius-md` 10 px (cards), `--radius-pill`.
- Elevation: one subtle shadow for cards; borders are preferred over shadows in dark mode.

## 5. Layout

- App shell: fixed sidebar (240 px) plus top bar. Below 960 px the sidebar collapses behind a menu button (`aria-expanded`, Esc closes it, focus returns to the button).
- Content max width is 1440 px. Grids use `auto-fit, minmax(16rem, 1fr)`.
- Breakpoints are verified at 375, 768 and 1440 px (NFR-USE-002).

## 6. Components

| Component | Notes |
|---|---|
| Button (`.btn`, `--primary`, `--secondary`, `--danger`, `--ghost`) | Minimum target 40 px; disabled state uses `aria-disabled` together with the `disabled` attribute. |
| Status badge (`.badge --ok/--warn/--error/--neutral`) | Always icon plus text, never colour alone. |
| Mode banner (`.mode-banner`) | Shows the operating mode, provenance and cloud-mutation state. Present on every console page. |
| Card (`.card`) | Title, optional description, body, optional footer. |
| State panel (`.state --loading/--empty/--error`) | Used for every async region. Loading uses `aria-busy` and `role="status"`. Errors use `role="alert"` and offer a retry button. |
| Key-value list (`dl.kv`) | Health details, object metadata. |
| Table (`.table`) | Spec 06. Responsive with horizontal scroll and sticky header. |
| Dialog | Native `<dialog>` with focus trap and labelled title (spec 06). |
| Toast | `role="status"` live region (spec 06). |

## 7. States (FR-UI-003)

Every async region shows **loading → success | empty | error**. An error state shows what failed, the HTTP status if known, the request ID if returned, and a retry button. Stale data is not left on screen after an error. It is replaced or explicitly labelled with its timestamp.

## 8. Themes

`data-theme="light|dark"` on `<html>`. The initial value follows `prefers-color-scheme`, and an explicit choice is persisted in `localStorage` under `archivaliq.theme`. The toggle is a real button with `aria-pressed`.

## 9. Icons

Lucide, vendored at `frontend/vendor/lucide/` with its ISC licence. Decorative icons get `aria-hidden="true"`. Icon-only buttons have an `aria-label`.

## 10. Navigation plan

Pages appear in the sidebar **only when functional** (FR-UI-001, FR-UI-004). The definition lives in `frontend/js/config/navigation.js`.

| Group | Page | Spec | Status |
|---|---|---|---|
| Public | Landing | 01 | Available |
| Public | Login | 06 | Planned |
| Operate | Overview dashboard | 06 | Planned |
| Operate | Storage explorer | 06/07 | Planned |
| Operate | Object details | 06/07 | Planned |
| Operate | Access intelligence | 03/06 | Planned |
| Operate | Recommendations | 05 | Planned |
| Operate | Cost simulator | 04/05 | Planned |
| Operate | Restore center | 08 | Planned |
| Govern | Policy management | 04/06 | Planned |
| Govern | Audit logs | 06 | Planned |
| Observe | Event monitor | 07 | Planned |
| Observe | System health | 01 | Available |
| Research | Storage digital twin | 09 | Planned |
| Research | Research laboratory | 09 | Planned |
| Research | Experimental results | 10 | Planned |
| Admin | Settings | 06 | Planned |

Planned pages are not rendered in the sidebar.
