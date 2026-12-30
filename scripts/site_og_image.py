#!/usr/bin/env python3
"""Draws the website's share images (website/images/og-<language>.png, 1200×630), one per language of the site.

They are stored in the repository; run this again only when the logo or the tagline changes:

    python scripts/site_og_image.py [path/to/a/font.ttf]

It uses the Inter font if it is installed (or the font given), else DejaVu Sans.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
TAGLINES = {"en": ("The IRC client of xBNC", "Modern IRC for Linux, Windows and macOS"),
            "es": ("El cliente IRC de xBNC", "IRC moderno para Linux, Windows y macOS"),
            "fr": ("Le client IRC de xBNC", "L'IRC moderne pour Linux, Windows et macOS"),
            "de": ("Der IRC-Client von xBNC", "Modernes IRC für Linux, Windows und macOS"),
            "pt": ("O cliente IRC do xBNC", "IRC moderno para Linux, Windows e macOS"),
            "it": ("Il client IRC di xBNC", "IRC moderno per Linux, Windows e macOS")}
CANDIDATES = ["/usr/share/fonts/opentype/inter/Inter-Bold.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
CANDIDATES_REG = ["/usr/share/fonts/opentype/inter/Inter-Regular.otf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]


def font(paths: list[str], size: int) -> ImageFont.FreeTypeFont:
    for p in paths:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    raise SystemExit("no font found: pass one as the first argument")


def draw(lang: str, bold: list[str], regular: list[str]) -> None:
    w, h = 1200, 630
    img = Image.new("RGB", (w, h), (11, 12, 11))
    glow = Image.new("L", (w, h), 0)
    ImageDraw.Draw(glow).ellipse((620, -300, 1500, 460), fill=115)
    glow = glow.filter(ImageFilter.GaussianBlur(140))
    img.paste(Image.new("RGB", (w, h), (58, 112, 16)), (0, 0), glow)
    grid = ImageDraw.Draw(img)
    for x in range(0, w, 56):
        grid.line([(x, 0), (x, h)], fill=(20, 23, 20))
    for y in range(0, h, 56):
        grid.line([(0, y), (w, y)], fill=(20, 23, 20))
    logo = Image.open(ROOT / "docs/branding/logo-dark.png").convert("RGBA")
    logo.thumbnail((620, 200))
    img.paste(logo, (90, 150), logo)
    d = ImageDraw.Draw(img)
    title, sub = TAGLINES[lang]
    d.text((92, 150 + logo.height + 50), title, font=font(bold, 58), fill=(233, 236, 231))
    d.text((94, 150 + logo.height + 128), sub, font=font(regular, 30), fill=(155, 163, 150))
    d.rounded_rectangle((92, 520, 92 + 260, 520 + 6), radius=3, fill=(127, 212, 31))
    d.text((w - 330, 560), "irc.xbnc.org", font=font(bold, 30), fill=(143, 224, 58))
    img.save(ROOT / f"website/images/og-{lang}.png", optimize=True)


def main() -> int:
    bold = ([sys.argv[1]] if len(sys.argv) > 1 else []) + CANDIDATES
    regular = ([sys.argv[1]] if len(sys.argv) > 1 else []) + CANDIDATES_REG
    for lang in TAGLINES:
        draw(lang, bold, regular)
    print(", ".join(f"website/images/og-{lang}.png" for lang in TAGLINES))
    return 0


if __name__ == "__main__":
    sys.exit(main())
