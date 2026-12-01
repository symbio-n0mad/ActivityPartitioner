#!/usr/bin/env python3
"""Erzeugt das Programm-Icon: SVG, PNG (Linux/AppImage) und ICO (Windows).

Motiv: die Kernaufgabe des Programms – ein Vorrat, der zerfällt und
portionsweise entnommen wird (weiße Sägezahnkurve, orange Entnahmen), dazu
die freie Zerfallskurve (gestrichelt) und das Strahlenwarnzeichen als
gelbe Plakette.  Für kleine Größen (≤ 32 px) gibt es eine vereinfachte
Variante ohne feine Linien.

Aufruf::

    python packaging/make_icon.py

Benötigt ``rsvg-convert`` (Paket librsvg2-bin) oder ImageMagick sowie Pillow.
"""

from __future__ import annotations

import math
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = "activity-planner"

BG_TOP, BG_BOTTOM = "#1f5a96", "#122c4a"
CURVE, FREE, DROP = "#ffffff", "#8fb3dc", "#ff8a3d"
SIGN, SIGN_INK = "#f6c23e", "#1b1b1b"


def trefoil(cx: float, cy: float, r: float, ink: str) -> str:
    """Strahlenwarnzeichen: Kreis r, drei 60°-Flügel von 1,5 r bis 5 r (ISO 361)."""
    parts = [f'<circle cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}" fill="{ink}"/>']
    r1, r2 = 1.5 * r, 5 * r
    for centre in (90, 210, 330):            # ein Flügel nach unten, zwei nach oben
        a0, a1 = math.radians(centre - 30), math.radians(centre + 30)
        p = [(cx + rad * math.cos(a), cy + rad * math.sin(a))
             for rad, a in ((r1, a0), (r2, a0), (r2, a1), (r1, a1))]
        parts.append(
            f'<path d="M{p[0][0]:.2f},{p[0][1]:.2f} L{p[1][0]:.2f},{p[1][1]:.2f} '
            f'A{r2:.2f},{r2:.2f} 0 0 1 {p[2][0]:.2f},{p[2][1]:.2f} '
            f'L{p[3][0]:.2f},{p[3][1]:.2f} A{r1:.2f},{r1:.2f} 0 0 0 {p[0][0]:.2f},{p[0][1]:.2f} Z" '
            f'fill="{ink}"/>')
    return "\n    ".join(parts)


def sawtooth(x0, x1, y_top, y_bottom, drops=4, fraction=0.34, lam=1.1):
    """Pfad der Vorratskurve mit Entnahmen; liefert (Kurve, Entnahme-Linien, freie Kurve)."""
    def y(value):                             # 1 = oben (voll), 0 = unten
        return y_bottom - value * (y_bottom - y_top)

    n = 60
    edges = [x0 + (x1 - x0) * k / drops for k in range(drops + 1)]
    level = 1.0
    path, drops_out, t_prev = [], [], 0.0
    for i in range(drops):
        xa, xb = edges[i], edges[i + 1]
        for j in range(n + 1):
            x = xa + (xb - xa) * j / n
            t = (x - x0) / (x1 - x0)
            v = level * math.exp(-lam * (t - t_prev))
            path.append(("M" if not path else "L") + f"{x:.2f},{y(v):.2f}")
        t_end = (xb - x0) / (x1 - x0)
        v_end = level * math.exp(-lam * (t_end - t_prev))
        if i < drops - 1:
            v_after = v_end * (1 - fraction)
            drops_out.append((xb, y(v_end), y(v_after)))
            path.append(f"L{xb:.2f},{y(v_after):.2f}")
            level, t_prev = v_after, t_end
    free = " ".join(("M" if k == 0 else "L") +
                    f"{x0 + (x1 - x0) * k / 80:.2f},{y(math.exp(-lam * k / 80)):.2f}"
                    for k in range(81))
    return " ".join(path), drops_out, free


def svg(small: bool = False) -> str:
    s = 256
    curve, drops, free = sawtooth(40, 216, 70 if not small else 58, 214)
    stroke = 14 if small else 9
    body = [
        f'<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{BG_TOP}"/><stop offset="1" stop-color="{BG_BOTTOM}"/>'
        f'</linearGradient></defs>',
        f'<rect x="8" y="8" width="{s - 16}" height="{s - 16}" rx="44" fill="url(#bg)"/>',
    ]
    if not small:
        body.append(f'<path d="M36,40 L36,220 L222,220" fill="none" stroke="{FREE}" '
                    f'stroke-opacity="0.55" stroke-width="5" stroke-linecap="round"/>')
        body.append(f'<path d="{free}" fill="none" stroke="{FREE}" stroke-width="5" '
                    f'stroke-dasharray="12 9" stroke-linecap="round"/>')
    body.append(f'<path d="{curve}" fill="none" stroke="{CURVE}" stroke-width="{stroke}" '
                f'stroke-linejoin="round" stroke-linecap="round"/>')
    for x, y_hi, y_lo in drops:
        body.append(f'<path d="M{x:.2f},{y_hi:.2f} L{x:.2f},{y_lo:.2f}" stroke="{DROP}" '
                    f'stroke-width="{stroke}" stroke-linecap="round"/>')
    cx, cy, rad = (184, 74, 54) if not small else (180, 78, 62)
    body.append(f'<circle cx="{cx}" cy="{cy}" r="{rad + 6}" fill="{BG_BOTTOM}" fill-opacity="0.55"/>')
    body.append(f'<circle cx="{cx}" cy="{cy}" r="{rad}" fill="{SIGN}"/>')
    body.append(trefoil(cx, cy, rad * 0.17, SIGN_INK))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{s}" height="{s}" '
            f'viewBox="0 0 {s} {s}">\n    ' + "\n    ".join(body) + "\n</svg>\n")


def render(svg_path: Path, png_path: Path, size: int) -> None:
    if shutil.which("rsvg-convert"):
        cmd = ["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(png_path), str(svg_path)]
    elif shutil.which("magick") or shutil.which("convert"):
        tool = shutil.which("magick") or shutil.which("convert")
        cmd = [tool, "-background", "none", "-density", "384", str(svg_path),
               "-resize", f"{size}x{size}", str(png_path)]
    else:
        sys.exit("Bitte rsvg-convert (librsvg2-bin) oder ImageMagick installieren.")
    subprocess.run(cmd, check=True)


def main() -> None:
    from PIL import Image

    big, small = HERE / f"{NAME}.svg", HERE / f"{NAME}-small.svg"
    big.write_text(svg(), encoding="utf-8")
    small.write_text(svg(small=True), encoding="utf-8")
    render(big, HERE / f"{NAME}.png", 256)
    render(big, HERE / f"{NAME}-512.png", 512)
    # Fenster-Icon zur Laufzeit (gehört zum Paket)
    shutil.copy(HERE / f"{NAME}.png", HERE.parent / "activity_partitioning" / "resources" / "icon.png")
    tmp = HERE / "_icon_tmp"
    tmp.mkdir(exist_ok=True)
    images = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        png = tmp / f"{size}.png"
        render(small if size <= 32 else big, png, size)
        images.append(Image.open(png).convert("RGBA"))
    images[-1].save(HERE / f"{NAME}.ico", sizes=[im.size for im in images],
                    append_images=images[:-1])
    for im in images:
        im.close()
    shutil.rmtree(tmp)
    print("Icon erzeugt:", ", ".join(p.name for p in sorted(HERE.glob(f"{NAME}*"))))


if __name__ == "__main__":
    main()
