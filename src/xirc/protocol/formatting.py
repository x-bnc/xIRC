"""mIRC-style text formatting codes (bold, colours, italics, ...).

Parses formatted text into styled spans which the UI turns into HTML, and
provides a stripping function for logs and notifications.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

BOLD = "\x02"
COLOR = "\x03"
HEX_COLOR = "\x04"
RESET = "\x0f"
MONOSPACE = "\x11"
REVERSE = "\x16"
ITALIC = "\x1d"
STRIKE = "\x1e"
UNDERLINE = "\x1f"

CONTROL_CHARS = BOLD + COLOR + HEX_COLOR + RESET + MONOSPACE + REVERSE + ITALIC + STRIKE + UNDERLINE

# Standard 16 colours + the extended 16-98 palette (https://modern.ircdocs.horse/formatting)
PALETTE = [
    "#ffffff", "#000000", "#00007f", "#009300", "#ff0000", "#7f0000", "#9c009c", "#fc7f00",
    "#ffff00", "#00fc00", "#009393", "#00ffff", "#0000fc", "#ff00ff", "#7f7f7f", "#d2d2d2",
    "#470000", "#472100", "#474700", "#324700", "#004700", "#00472c", "#004747", "#002747",
    "#000047", "#2e0047", "#470047", "#47002a", "#740000", "#743a00", "#747400", "#517400",
    "#007400", "#007449", "#007474", "#004074", "#000074", "#4b0074", "#740074", "#740045",
    "#b50000", "#b56300", "#b5b500", "#7db500", "#00b500", "#00b571", "#00b5b5", "#0063b5",
    "#0000b5", "#7500b5", "#b500b5", "#b5006b", "#ff0000", "#ff8c00", "#ffff00", "#b2ff00",
    "#00ff00", "#00ffa0", "#00ffff", "#008cff", "#0000ff", "#a500ff", "#ff00ff", "#ff0098",
    "#ff5959", "#ffb459", "#ffff71", "#cfff60", "#6fff6f", "#65ffc9", "#6dffff", "#59b4ff",
    "#5959ff", "#c459ff", "#ff66ff", "#ff59bc", "#ff9c9c", "#ffd39c", "#ffff9c", "#e2ff9c",
    "#9cff9c", "#9cffdb", "#9cffff", "#9cd3ff", "#9c9cff", "#dc9cff", "#ff9cff", "#ff94d3",
    "#000000", "#131313", "#282828", "#363636", "#4d4d4d", "#656565", "#818181", "#9f9f9f",
    "#bcbcbc", "#e2e2e2", "#ffffff",
]


@dataclass(frozen=True)
class Style:
    bold: bool = False
    italic: bool = False
    underline: bool = False
    strike: bool = False
    monospace: bool = False
    reverse: bool = False
    fg: str | None = None  # CSS colour
    bg: str | None = None

    @property
    def plain(self) -> bool:
        return self == Style()


@dataclass(frozen=True)
class Span:
    text: str
    style: Style


_COLOR_RE = re.compile(r"(\d{1,2})(?:,(\d{1,2}))?")
_HEX_RE = re.compile(r"([0-9a-fA-F]{6})(?:,([0-9a-fA-F]{6}))?")


def _palette(n: str) -> str | None:
    i = int(n)
    if i == 99 or i >= len(PALETTE):
        return None
    return PALETTE[i]


def parse(text: str) -> list[Span]:
    spans: list[Span] = []
    style = Style()
    buf: list[str] = []
    i = 0

    def flush() -> None:
        if buf:
            spans.append(Span("".join(buf), style))
            buf.clear()

    while i < len(text):
        ch = text[i]
        if ch not in CONTROL_CHARS:
            buf.append(ch)
            i += 1
            continue
        flush()
        i += 1
        if ch == BOLD:
            style = replace(style, bold=not style.bold)
        elif ch == ITALIC:
            style = replace(style, italic=not style.italic)
        elif ch == UNDERLINE:
            style = replace(style, underline=not style.underline)
        elif ch == STRIKE:
            style = replace(style, strike=not style.strike)
        elif ch == MONOSPACE:
            style = replace(style, monospace=not style.monospace)
        elif ch == REVERSE:
            style = replace(style, reverse=not style.reverse)
        elif ch == RESET:
            style = Style()
        elif ch == COLOR:
            m = _COLOR_RE.match(text, i)
            if not m:
                style = replace(style, fg=None, bg=None)
            else:
                fg = _palette(m.group(1))
                bg = _palette(m.group(2)) if m.group(2) is not None else style.bg
                style = replace(style, fg=fg, bg=bg)
                i = m.end()
        elif ch == HEX_COLOR:
            m = _HEX_RE.match(text, i)
            if not m:
                style = replace(style, fg=None, bg=None)
            else:
                fg = "#" + m.group(1).lower()
                bg = ("#" + m.group(2).lower()) if m.group(2) else style.bg
                style = replace(style, fg=fg, bg=bg)
                i = m.end()
    flush()
    return spans


def strip(text: str) -> str:
    return "".join(s.text for s in parse(text))
