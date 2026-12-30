"""Tray icons (next to the clock): the xIRC mark alone, filling the whole width of the space the desktop gives,
with a dark outline so it reads on light panels too. The app icon (the rounded tile) would leave the mark at
half that size.  Usage:  python scripts/make_tray_icons.py"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "src" / "xirc" / "resources"
SIZES = (16, 20, 22, 24, 32, 44, 48, 64, 128)


def tray_icon(mark: Image.Image, size: int) -> Image.Image:
    pad = max(1, round(size / 22))                       # room for the outline
    w = size - 2 * pad
    h = round(mark.height * w / mark.width)
    m = mark.resize((w * 4, h * 4), Image.LANCZOS).resize((w, h), Image.LANCZOS)
    if size <= 32:                                        # small: a touch of sharpening keeps the edges crisp
        m = m.filter(ImageFilter.UnsharpMask(radius=0.6, percent=80, threshold=1))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    x, y = pad, (size - h) // 2
    # outline: the mark's shape, grown by `pad`, in near-black under it
    shape = Image.new("L", (size, size), 0)
    shape.paste(m.getchannel("A"), (x, y))
    grown = shape.filter(ImageFilter.MaxFilter(2 * pad + 1))
    outline = Image.new("RGBA", (size, size), (10, 10, 10, 0))
    outline.putalpha(grown.point(lambda a: min(230, a)))
    out = Image.alpha_composite(out, outline)
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    layer.paste(m, (x, y), m)
    return Image.alpha_composite(out, layer)


def mono_icon(mark: Image.Image, size: int, rgb: tuple[int, int, int]) -> Image.Image:
    """One color, like the other icons of a GNOME or macOS bar: the mark's shape, the two halves set apart by
    the thin gap the logo already has."""
    w = size - 2 * max(1, round(size / 22))
    h = round(mark.height * w / mark.width)
    m = mark.resize((w * 4, h * 4), Image.LANCZOS).resize((w, h), Image.LANCZOS)
    alpha = m.getchannel("A")
    # the logo's dark outline separates the two strokes: keep it as a gap (transparent), not as color
    lum = m.convert("L")
    alpha = Image.composite(alpha, Image.new("L", m.size, 0), lum.point(lambda v: 255 if v > 60 else 0))
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shape = Image.new("RGBA", m.size, rgb + (255,))
    shape.putalpha(alpha)
    out.paste(shape, ((size - w) // 2, (size - h) // 2), shape)
    return out


def main() -> None:
    mark = Image.open(RES / "mark.png").convert("RGBA")
    mark = mark.crop(mark.getchannel("A").getbbox())
    for size in SIZES:
        tray_icon(mark, size).save(RES / f"tray-{size}.png", optimize=True)
        mono_icon(mark, size, (255, 255, 255)).save(RES / f"tray-light-{size}.png", optimize=True)
        mono_icon(mark, size, (24, 24, 24)).save(RES / f"tray-dark-{size}.png", optimize=True)
    print("tray icons:", len(SIZES) * 3, "files (color, light for dark bars, dark for light bars)")


if __name__ == "__main__":
    main()
