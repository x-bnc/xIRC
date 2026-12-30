"""Emoji: index built from Unicode names (no extra data files), :shortcode: lookup and picker."""
from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from ..protocol import formatting
from ..i18n import _

RANGES = [(0x1F600, 0x1F64F), (0x1F300, 0x1F5FF), (0x1F680, 0x1F6FF), (0x1F900, 0x1F9FF), (0x1FA70, 0x1FAFF),
          (0x2600, 0x26FF), (0x2700, 0x27BF), (0x1F1E6, 0x1F1FF)]
ALIASES = {
    "smile": "😄", "grin": "😁", "joy": "😂", "rofl": "🤣", "wink": "😉", "blush": "😊", "heart_eyes": "😍",
    "thinking": "🤔", "sob": "😭", "cry": "😢", "angry": "😠", "sunglasses": "😎", "thumbsup": "👍", "+1": "👍",
    "thumbsdown": "👎", "-1": "👎", "ok": "👌", "clap": "👏", "pray": "🙏", "wave": "👋", "heart": "❤️",
    "fire": "🔥", "100": "💯", "tada": "🎉", "rocket": "🚀", "eyes": "👀", "check": "✅", "x": "❌",
    "warning": "⚠️", "coffee": "☕", "beer": "🍺", "party": "🥳", "shrug": "🤷", "facepalm": "🤦",
    "muscle": "💪", "star": "⭐", "sparkles": "✨", "laughing": "😆", "sweat_smile": "😅", "upside_down": "🙃",
    "zzz": "💤", "skull": "💀", "poop": "💩", "robot": "🤖", "penguin": "🐧", "snake": "🐍", "bug": "🐛",
}
QUICK_REACTIONS = ["👍", "❤️", "😂", "😮", "😢", "🎉", "🔥", "👀"]


@lru_cache(maxsize=1)
def emoji_index() -> dict[str, str]:
    idx: dict[str, str] = {}
    for lo, hi in RANGES:
        for cp in range(lo, hi + 1):
            ch = chr(cp)
            try:
                name = unicodedata.name(ch)
            except ValueError:
                continue
            if 0x1F1E6 <= cp <= 0x1F1FF:
                continue  # regional indicators are only useful in pairs
            key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
            idx.setdefault(key, ch)
    idx.update(ALIASES)
    return idx


def search(term: str, limit: int = 60) -> list[tuple[str, str]]:
    term = term.lower().strip(":").replace(" ", "_")
    idx = emoji_index()
    if not term:
        return list(ALIASES.items())[:limit]
    starts = [(k, v) for k, v in idx.items() if k.startswith(term)]
    contains = [(k, v) for k, v in idx.items() if term in k and not k.startswith(term)]
    seen, out = set(), []
    for k, v in sorted(starts, key=lambda kv: len(kv[0])) + sorted(contains, key=lambda kv: len(kv[0])):
        if v not in seen:
            seen.add(v)
            out.append((k, v))
        if len(out) >= limit:
            break
    return out


_SHORTCODE = re.compile(r":([a-z0-9_+\-]{2,40}):")


def replace_shortcodes(text: str) -> str:
    """':thumbsup:' -> '👍' (unknown codes are left untouched; commands are never altered)."""
    idx = emoji_index()
    return _SHORTCODE.sub(lambda m: idx.get(m.group(1), m.group(0)), text)


class EmojiPicker(QDialog):
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Popup)
        self.setWindowTitle(_("Emoji"))
        self.resize(380, 330)
        self.search = QLineEdit()
        self.search.setPlaceholderText(_("Buscar emoji (en inglés: smile, heart, cat…)"))
        self.search.textChanged.connect(self._fill)
        self.list = QListWidget()
        self.list.setViewMode(QListWidget.IconMode)
        self.list.setResizeMode(QListWidget.Adjust)
        self.list.setUniformItemSizes(True)
        from PySide6.QtCore import QSize
        self.list.setGridSize(QSize(44, 44))
        f = QFont()
        f.setPointSize(18)
        self.list.setFont(f)
        self.list.itemActivated.connect(self._choose)
        self.list.itemClicked.connect(self._choose)
        lay = QVBoxLayout(self)
        lay.addWidget(self.search)
        lay.addWidget(self.list)
        self._fill("")

    def _fill(self, text: str) -> None:
        self.list.clear()
        for name, ch in search(text, 120):
            it = QListWidgetItem(ch)
            it.setToolTip(f":{name}:")
            it.setTextAlignment(Qt.AlignCenter)
            self.list.addItem(it)

    def _choose(self, item) -> None:
        self.picked.emit(item.text())
        self.close()


class ColorPicker(QDialog):
    """IRC color and formatting palette."""
    picked = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent, Qt.Popup)
        grid = QGridLayout()
        grid.setSpacing(3)
        for i in range(16):
            b = QToolButton()
            b.setFixedSize(26, 26)
            b.setToolTip(f"Color {i:02d}")
            b.setStyleSheet(f"background:{formatting.PALETTE[i]}; border:1px solid #555; border-radius:4px;")
            b.clicked.connect(lambda _u=False, n=i: self._emit(f"{formatting.COLOR}{n:02d}"))
            grid.addWidget(b, i // 8, i % 8)
        row = QHBoxLayout()
        for label, code, tip in (("B", formatting.BOLD, _("Negrita (Ctrl+B)")), ("I", formatting.ITALIC, _("Cursiva (Ctrl+I)")),
                                 ("U", formatting.UNDERLINE, _("Subrayado (Ctrl+U)")),
                                 ("S", formatting.STRIKE, _("Tachado")),
                                 ("⟲", formatting.RESET, _("Quitar formato (Ctrl+O)"))):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.setFixedWidth(34)
            b.setStyleSheet("padding: 4px 0px;")
            b.clicked.connect(lambda _u=False, c=code: self._emit(c))
            row.addWidget(b)
        lay = QVBoxLayout(self)
        lay.addLayout(grid)
        lay.addLayout(row)

    def _emit(self, code: str) -> None:
        self.picked.emit(code)
        self.close()
