"""Build the vendored Lucide SVG sprite used by the console (ADR-008).

Usage:
    npm pack lucide-static@<version>   (in a temp directory) and extract it, then
    python scripts/frontend/build_icon_sprite.py <extracted>/package

The sprite contains only the icons listed in ICONS, as <symbol id="..."> elements,
and is written to frontend/vendor/lucide/sprite.svg together with the ISC licence.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

ICONS = [
    "activity",
    "archive",
    "circle-alert",
    "circle-check",
    "circle-help",
    "cloud-off",
    "cpu",
    "database",
    "list-checks",
    "menu",
    "moon",
    "refresh-cw",
    "server",
    "shield-check",
    "sun",
    "triangle-alert",
    "x",
    "layout-dashboard",
    "folder-open",
    "search",
    "radio",
    "brain",
    "calculator",
    "flask-conical",
    "chart-column",
    "scroll-text",
    "play",
    "pause",
    "square",
    "zap",
    "download",
    "check",
    "upload",
    "rotate-ccw",
    "eye",
    "eye-off",
    "users",
    "chevron-left",
    "chevron-right",
    "hard-drive",
    "trending-up",
    "info",
    "lock",
]

ROOT = Path(__file__).resolve().parents[2]
OUT_DIR = ROOT / "frontend" / "vendor" / "lucide"
_INNER = re.compile(r"<svg[^>]*>(?P<body>.*)</svg>", re.DOTALL)


def main(package_dir: Path) -> None:
    version = json.loads((package_dir / "package.json").read_text(encoding="utf8"))["version"]
    symbols = []
    for name in ICONS:
        svg = (package_dir / "icons" / f"{name}.svg").read_text(encoding="utf8")
        match = _INNER.search(svg)
        if not match:
            raise SystemExit(f"could not parse icon {name}")
        body = " ".join(line.strip() for line in match.group("body").strip().splitlines())
        # Attributes go on each symbol: <use> does not inherit from the sprite's root <svg>.
        symbols.append(
            f'  <symbol id="{name}" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{body}</symbol>'
        )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    sprite = (
        f"<!-- Lucide icons subset (lucide-static v{version}), ISC licence: see LICENSE -->\n"
        '<svg xmlns="http://www.w3.org/2000/svg">\n' + "\n".join(symbols) + "\n</svg>\n"
    )
    (OUT_DIR / "sprite.svg").write_text(sprite, encoding="utf8", newline="\n")
    shutil.copyfile(package_dir / "LICENSE", OUT_DIR / "LICENSE")
    print(f"wrote {len(ICONS)} icons from lucide-static {version} to {OUT_DIR}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
