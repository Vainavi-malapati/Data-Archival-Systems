# Vendored frontend libraries

Third-party assets are served from this directory (ADR-008). No CDNs are used.

| Library | Version | Licence | Files | How it was produced |
|---|---|---|---|---|
| Lucide icons (`lucide-static`) | 1.91.0 | ISC (`lucide/LICENSE`) | `lucide/sprite.svg` (subset of 17 icons) | `npm pack lucide-static@1.91.0`, extract, then `python scripts/frontend/build_icon_sprite.py <extracted>/package` |

Chart.js will be added here, with its licence and version, when the first chart page is implemented (spec 04/06).

To add an icon, append its name to `ICONS` in `scripts/frontend/build_icon_sprite.py` and rebuild the sprite.
