"""Draw the xIRC logo as vector art and export every image made from it.

The geometry lives here: the X is a green ">" and a white "<" that meet at the center, and "IRC" is drawn as
solid letters, all with the same dark outline.  Running it writes the SVG masters to docs/branding/ and renders
the PNGs used by the README, the app and the website with a headless Chromium (playwright):

    python scripts/make_logo.py            # then: python scripts/gen_icons.py && python scripts/make_tray_icons.py

Needs:  pip install shapely playwright && python -m playwright install chromium
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

from shapely.affinity import translate
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parents[1]
BRANDING = ROOT / "docs" / "branding"
RES = ROOT / "src" / "xirc" / "resources"

# Coordinates follow the original artwork pixel by pixel (1500 px wide): every shape is filled between
# y = T and y = B and gets the same dark outline.
T, B = 18.0, 258.0
H = B - T
OUTLINE = 10       # dark outline around every shape
INK = "#0e0f0e"


def rrect(x0: float, y0: float, x1: float, y1: float, r: tuple[float, float, float, float]) -> Polygon:
    """Rectangle with its own radius per corner: (top-left, top-right, bottom-right, bottom-left), y grows down."""
    tl, tr, br, bl = r
    pts: list[tuple[float, float]] = []

    def arc(cx: float, cy: float, rad: float, a0: float, a1: float) -> None:
        if rad <= 0:
            pts.append((cx, cy))
            return
        for i in range(25):
            a = math.radians(a0 + (a1 - a0) * i / 24)
            pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))

    arc(x0 + tl, y0 + tl, tl, 180, 270) if tl else pts.append((x0, y0))
    arc(x1 - tr, y0 + tr, tr, 270, 360) if tr else pts.append((x1, y0))
    arc(x1 - br, y1 - br, br, 0, 90) if br else pts.append((x1, y1))
    arc(x0 + bl, y1 - bl, bl, 90, 180) if bl else pts.append((x0, y1))
    return Polygon(pts)


# --- the X: a green ">" in front of a narrower white "<"; the green's outline is the seam between them -------
MID = (T + B) / 2
GREEN = Polygon([(55, T), (260, T), (404, MID), (260, B), (55, B), (199, MID)])
GREEN_TOP = Polygon([(55, T), (260, T), (404, MID), (199, MID)])
WHITE = Polygon([(440, T), (576, T), (428, MID), (576, B), (440, B), (292, MID)])
WHITE_TOP = Polygon([(440, T), (576, T), (428, MID), (292, MID)])


def letters() -> list[Polygon]:
    i = box(623, T, 708, B)
    # R: stem, a bowl with a slot for its counter, and a wide leg whose left edge starts at the slot's corner
    stem = box(741, T, 825, B)
    bowl = rrect(741, T, 1120, 160, (0, 75, 62, 0))
    slot = rrect(825, 72, 1027, 108, (0, 18, 18, 0))
    def left(y): return 877 + 1.2 * (y - 138)
    def right(y): return 1110 + 1.2 * (y - 230)
    leg = Polygon([(left(100), 100), (right(100), 100), (right(B), B), (left(B), B)])
    wedge = Polygon([(825, 108), (left(108), 108), (left(B), B), (825, B)])
    r = unary_union([stem, unary_union([bowl, leg]).difference(slot).difference(wedge)]).intersection(box(741, T, 1200, B))
    c = rrect(1137, T, 1484, B, (110, 0, 0, 110)).difference(rrect(1224, 80, 1600, 196, (32, 0, 0, 32)))
    return [i, r, c]


def path(geom) -> str:
    polys = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    out = []
    for p in polys:
        for ring in [p.exterior, *p.interiors]:
            c = list(ring.coords)
            out.append("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in c[:-1]) + " Z")
    return " ".join(out)


DEFS = f"""<defs>
  <linearGradient id="gTop" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d9ff3c"/><stop offset="1" stop-color="#9be51e"/></linearGradient>
  <linearGradient id="gBot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#6fd422"/><stop offset="1" stop-color="#14a31d"/></linearGradient>
  <linearGradient id="wTop" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ffffff"/><stop offset="1" stop-color="#eceef0"/></linearGradient>
  <linearGradient id="wBot" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#d2d6da"/><stop offset="1" stop-color="#a7adb3"/></linearGradient>
  <linearGradient id="silver" gradientUnits="userSpaceOnUse" x1="0" y1="{T}" x2="0" y2="{B}">
    <stop offset="0" stop-color="#ffffff"/><stop offset="0.46" stop-color="#f0f2f3"/>
    <stop offset="0.54" stop-color="#d6dade"/><stop offset="1" stop-color="#b3b9bf"/></linearGradient>
</defs>"""


def x_layers(dx: float = 0, dy: float = 0) -> str:
    def p(g):
        return path(translate(g, dx, dy))
    seam = GREEN.buffer(OUTLINE, join_style=2, mitre_limit=3)
    return (f'<path d="{p(WHITE)}" fill="url(#wBot)"/>'
            f'<path d="{p(WHITE_TOP)}" fill="url(#wTop)"/>'
            f'<path d="{p(seam)}" fill="{INK}"/>'
            f'<path d="{p(GREEN)}" fill="url(#gBot)"/>'
            f'<path d="{p(GREEN_TOP)}" fill="url(#gTop)"/>')


def svg(w: float, h: float, body: str, view: tuple[float, float, float, float]) -> str:
    vb = " ".join(f"{v:.2f}" for v in view)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:.0f}" height="{h:.0f}" viewBox="{vb}">'
            f"{DEFS}{body}</svg>\n")


def logo_svg() -> str:
    glyphs = letters()
    outline = unary_union([GREEN, WHITE, *glyphs]).buffer(OUTLINE, join_style=2, mitre_limit=3)
    body = f'<path d="{path(outline)}" fill="{INK}"/>' + x_layers()
    body += "".join(f'<path d="{path(g)}" fill="url(#silver)"/>' for g in glyphs)
    x0, y0, x1, y1 = outline.bounds
    pad = 2
    return svg(x1 - x0 + 2 * pad, y1 - y0 + 2 * pad, body, (x0 - pad, y0 - pad, x1 - x0 + 2 * pad, y1 - y0 + 2 * pad))


def mark_svg() -> str:
    outline = unary_union([GREEN, WHITE]).buffer(OUTLINE, join_style=2, mitre_limit=3)
    body = f'<path d="{path(outline)}" fill="{INK}"/>' + x_layers()
    x0, y0, x1, y1 = outline.bounds
    return svg(x1 - x0 + 4, y1 - y0 + 4, body, (x0 - 2, y0 - 2, x1 - x0 + 4, y1 - y0 + 4))


def icon_svg() -> str:
    """The app icon: the X on a carbon tile with rounded corners, on a 1024 canvas."""
    outline = unary_union([GREEN, WHITE]).buffer(OUTLINE, join_style=2, mitre_limit=3)
    x0, y0, x1, y1 = outline.bounds
    k = 660 / (x1 - x0)                                  # the X fills about 65 % of the tile width
    tx, ty = (1024 - (x1 - x0) * k) / 2 - x0 * k, (1024 - (y1 - y0) * k) / 2 - y0 * k
    body = ('<defs><linearGradient id="tile" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#202220"/>'
            '<stop offset="1" stop-color="#121312"/></linearGradient></defs>'
            '<rect x="40" y="40" width="944" height="944" rx="212" fill="url(#tile)"/>'
            '<rect x="41.5" y="41.5" width="941" height="941" rx="210.5" fill="none" stroke="#3a3d3a" stroke-width="3"/>'
            f'<g transform="translate({tx:.2f} {ty:.2f}) scale({k:.4f})">'
            f'<path d="{path(outline)}" fill="#050505"/>{x_layers()}</g>')
    return svg(1024, 1024, body, (0, 0, 1024, 1024))


def render(svg_text: str, width: int, out: Path) -> None:
    """Render an SVG to a PNG of the given width, keeping the transparency."""
    from playwright.sync_api import sync_playwright

    w0 = float(svg_text.split('width="', 1)[1].split('"', 1)[0])
    h0 = float(svg_text.split('height="', 1)[1].split('"', 1)[0])
    height = round(width * h0 / w0)
    html = ("<html><body style='margin:0;background:transparent'>"
            + svg_text.replace(f'width="{w0:.0f}" height="{h0:.0f}"', f'width="{width}" height="{height}"', 1)
            + "</body></html>")
    with sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_page(viewport={"width": width, "height": height})
        page.set_content(html)
        page.screenshot(path=str(out), omit_background=True, clip={"x": 0, "y": 0, "width": width, "height": height})
        b.close()


def main() -> None:
    logo, mark, icon = logo_svg(), mark_svg(), icon_svg()
    for name, text in (("logo.svg", logo), ("mark.svg", mark), ("icon.svg", icon)):
        (BRANDING / name).write_text(text, encoding="utf-8")
    render(logo, 1500, BRANDING / "logo-light.png")
    render(logo, 1500, BRANDING / "logo-dark.png")
    render(mark, 600, BRANDING / "mark.png")
    render(icon, 1024, BRANDING / "xirc-icon-1024.png")
    render(logo, 900, RES / "logo-light.png")
    render(logo, 900, RES / "logo-dark.png")
    render(mark, 300, RES / "mark.png")
    print("logo, mark and icon written to", BRANDING.relative_to(ROOT), "and", RES.relative_to(ROOT))


if __name__ == "__main__":
    sys.exit(main())
