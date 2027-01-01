"""Themes: built-in gallery (xIRC green on charcoal by default), custom JSON themes,
Qt palette and stylesheet."""
from __future__ import annotations

import dataclasses
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize
from PySide6.QtGui import QColor, QFontMetrics, QPalette
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QComboBox,
                               QKeySequenceEdit, QLineEdit, QPushButton, QRadioButton, QStyledItemDelegate,
                               QTableView, QToolButton, QWidget)

# what keep_height() looks after: the controls that show text inside a box
FIELD_TYPES = (QLineEdit, QComboBox, QAbstractSpinBox, QKeySequenceEdit, QPushButton, QToolButton, QCheckBox,
               QRadioButton)

RESOURCES = Path(__file__).resolve().parent.parent / "resources"


@dataclass(frozen=True)
class Colors:
    name: str
    dark: bool
    window: str
    base: str
    alt_base: str
    surface: str
    border: str
    text: str
    muted: str
    accent: str
    accent_text: str
    highlight_bg: str
    error: str
    join: str
    part: str
    notice: str
    action: str
    self_nick: str
    link: str
    timestamp: str
    selection: str
    nick_palette: tuple[str, ...]


DARK_NICKS = ("#e0956f", "#8fd14f", "#e6c15a", "#c39bf0", "#6cc5d9", "#f07c8c", "#5fc9a8", "#f2a65a",
              "#a8b8f0", "#7ad0c0", "#d8a0e0", "#b5cf6b", "#e8b886", "#80c7e8", "#f09fb8", "#9ecf8f")
LIGHT_NICKS = ("#b8552a", "#3c8a16", "#9a6f00", "#7b3fbf", "#00799a", "#c0392b", "#00806a", "#b35400",
               "#4652b0", "#00838f", "#8a4f2e", "#9c2fa6", "#5b7f1d", "#8f6d00", "#00695c", "#c2410c")

from ..i18n import N_, _  # noqa: E402


def theme_label(c: "Colors") -> str:
    """Display name of a theme in the interface language."""
    return _(c.name)


# Brand colors taken from the xIRC logo
BRAND_LIME = "#c6f514"
BRAND_GREEN = "#7fd41f"
BRAND_GREEN_DARK = "#2e9a12"

BUILTIN: dict[str, Colors] = {
    # Three levels of charcoal: window (header and side panels) < base (chat) < surface (fields)
    "dark": Colors(
        name=N_("Carbón (xIRC)"), dark=True, window="#0f0f0f", base="#151515", alt_base="#1c1c1c", surface="#1e1e1e",
        border="#272727", text="#e8e8e8", muted="#8a8a8a", accent=BRAND_GREEN, accent_text="#0b0b0b",
        highlight_bg="#25300f", error="#ff6b6b", join="#8fd14f", part="#e08a72", notice="#c9a0f5",
        action="#c3a8f5", self_nick="#a6e85a", link="#9be04a", timestamp="#747474", selection="#1d2912",
        nick_palette=DARK_NICKS),
    "light": Colors(
        name=N_("Claro (xIRC)"), dark=False, window="#f2f4f0", base="#ffffff", alt_base="#e8ece4", surface="#ffffff",
        border="#dde2d8", text="#1a1f17", muted="#697263", accent=BRAND_GREEN_DARK, accent_text="#ffffff",
        highlight_bg="#f2f9dc", error="#c62828", join="#2e7d32", part="#b23c17", notice="#8e24aa",
        action="#6a1b9a", self_nick="#237a0d", link="#237a0d", timestamp="#7f8779", selection="#e2f2d4",
        nick_palette=LIGHT_NICKS),
    "contrast": Colors(
        name=N_("Alto contraste"), dark=True, window="#000000", base="#000000", alt_base="#0a0a0a", surface="#000000",
        border="#ffffff", text="#ffffff", muted="#d0d0d0", accent="#b6ff00", accent_text="#000000",
        highlight_bg="#5a4a00", error="#ff6060", join="#7dff7d", part="#ffa07a", notice="#ff9cff",
        action="#ffd27f", self_nick="#b6ff00", link="#7fdcff", timestamp="#d0d0d0", selection="#004d00",
        nick_palette=("#ffffff", "#7fdcff", "#b6ff00", "#ffd27f", "#ff9cff", "#7dff7d", "#ffa07a", "#ffff66")),
    "solarized": Colors(
        name=N_("Solarized oscuro"), dark=True, window="#002b36", base="#002b36", alt_base="#073642", surface="#073642",
        border="#0d4a57", text="#93a1a1", muted="#657b83", accent="#859900", accent_text="#002b36",
        highlight_bg="#3a3a00", error="#dc322f", join="#859900", part="#cb4b16", notice="#6c71c4",
        action="#d33682", self_nick="#b58900", link="#268bd2", timestamp="#657b83", selection="#0f4b57",
        nick_palette=("#b58900", "#cb4b16", "#dc322f", "#d33682", "#6c71c4", "#268bd2", "#2aa198", "#859900")),
    "dracula": Colors(
        name="Dracula", dark=True, window="#21222c", base="#282a36", alt_base="#2d2f3d", surface="#2d2f3d",
        border="#44475a", text="#f8f8f2", muted="#8a8fb0", accent="#50fa7b", accent_text="#1a1b22",
        highlight_bg="#4a3f22", error="#ff5555", join="#50fa7b", part="#ffb86c", notice="#bd93f9",
        action="#ff79c6", self_nick="#8be9fd", link="#8be9fd", timestamp="#6272a4", selection="#44475a",
        nick_palette=("#8be9fd", "#50fa7b", "#ffb86c", "#ff79c6", "#bd93f9", "#f1fa8c", "#ff5555", "#6be5fd")),
    "nord": Colors(
        name="Nord", dark=True, window="#2e3440", base="#2e3440", alt_base="#3b4252", surface="#3b4252",
        border="#4c566a", text="#e5e9f0", muted="#a0a8b8", accent="#a3be8c", accent_text="#2e3440",
        highlight_bg="#4c4a35", error="#bf616a", join="#a3be8c", part="#d08770", notice="#b48ead",
        action="#b48ead", self_nick="#88c0d0", link="#88c0d0", timestamp="#7b8394", selection="#434c5e",
        nick_palette=("#88c0d0", "#81a1c1", "#5e81ac", "#bf616a", "#d08770", "#ebcb8b", "#a3be8c", "#b48ead")),
    "gruvbox": Colors(
        name="Gruvbox", dark=True, window="#1d2021", base="#282828", alt_base="#32302f", surface="#32302f",
        border="#504945", text="#ebdbb2", muted="#a89984", accent="#b8bb26", accent_text="#1d2021",
        highlight_bg="#4a3b1a", error="#fb4934", join="#b8bb26", part="#fe8019", notice="#d3869b",
        action="#d3869b", self_nick="#fabd2f", link="#83a598", timestamp="#7c6f64", selection="#3c3836",
        nick_palette=("#fb4934", "#b8bb26", "#fabd2f", "#83a598", "#d3869b", "#8ec07c", "#fe8019", "#ebdbb2")),
    # Original xIRC themes
    "midnight": Colors(
        name=N_("Medianoche"), dark=True, window="#0b1020", base="#10172a", alt_base="#151d33", surface="#18213a",
        border="#24304d", text="#e3e8f4", muted="#8d98b3", accent="#5aa8ff", accent_text="#06101f",
        highlight_bg="#1b2c4d", error="#ff6b7a", join="#6fd3a0", part="#f0a070", notice="#b59cff",
        action="#d6a2f0", self_nick="#7fc4ff", link="#78b8ff", timestamp="#5f6a88", selection="#1d3155",
        nick_palette=("#7fc4ff", "#6fd3a0", "#f0c674", "#f0a070", "#b59cff", "#ff8fa3", "#5fd6d6", "#c3e88d",
                      "#a8b8ff", "#f7a8d8", "#9ad0ff", "#e6b673")),
    "paper": Colors(
        name=N_("Papel"), dark=False, window="#f4efe6", base="#fbf8f2", alt_base="#efe8db", surface="#fffdf8",
        border="#ddd3c2", text="#2b2620", muted="#6b6254", accent="#a94e1b", accent_text="#ffffff",
        highlight_bg="#fbe8c8", error="#b3261e", join="#3b7a1e", part="#a34a1c", notice="#7a3d99",
        action="#6d3b8c", self_nick="#8a4a12", link="#1f5fa8", timestamp="#968a76", selection="#f0dfc4",
        nick_palette=("#a94e1b", "#3b7a1e", "#1f5fa8", "#7a3d99", "#9a6a00", "#b3261e", "#00796b", "#5b4bb0",
                      "#8a4a12", "#2e7d5b", "#a0306e", "#4a6a1a")),
    "amber": Colors(
        name=N_("Ámbar"), dark=True, window="#0d0a05", base="#110d06", alt_base="#18120a", surface="#1b150c",
        border="#2e2414", text="#ffc766", muted="#b08a4a", accent="#ffb000", accent_text="#120d05",
        highlight_bg="#3a2a08", error="#ff6a4d", join="#ffd27a", part="#e0904a", notice="#ffcf8a",
        action="#f5b860", self_nick="#ffe0a0", link="#ffd27a", timestamp="#7a6136", selection="#2e220c",
        nick_palette=("#ffb000", "#ffd27a", "#e0904a", "#ffcf8a", "#f5b860", "#ffe0a0", "#d9a441", "#ff9f40")),
}

COLOR_FIELDS = [f.name for f in dataclasses.fields(Colors) if f.name not in ("name", "dark", "nick_palette")]
COLOR_LABELS = {
    "window": N_("Fondo de ventana"), "base": N_("Fondo del chat y listas"), "alt_base": N_("Fondo alternativo"),
    "surface": N_("Barras y botones"), "border": N_("Bordes"), "text": N_("Texto"), "muted": N_("Texto secundario"),
    "accent": N_("Color primario"), "accent_text": N_("Texto sobre el primario"), "highlight_bg": N_("Fondo de menciones"),
    "error": N_("Errores"), "join": N_("Entradas"), "part": N_("Salidas"), "notice": N_("Avisos (NOTICE)"), "action": N_("Acciones (/me)"),
    "self_nick": N_("Tu nick"), "link": N_("Enlaces"), "timestamp": N_("Hora"), "selection": N_("Selección"),
}

_custom: dict[str, Colors] = {}


def theme_dir(config_dir: Path) -> Path:
    return config_dir / "themes"


def load_custom_themes(directory: Path) -> dict[str, Colors]:
    """Load user themes (*.json) from *directory*; invalid files are skipped."""
    _custom.clear()
    if directory and directory.is_dir():
        for p in sorted(directory.glob("*.json")):
            try:
                _custom["custom:" + p.stem] = theme_from_json(json.loads(p.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError, KeyError):
                continue
    return dict(_custom)


def all_themes() -> dict[str, Colors]:
    return {**BUILTIN, **_custom}


def _valid_color(v: str) -> bool:
    return isinstance(v, str) and QColor(v).isValid()


def theme_from_json(data: dict) -> Colors:
    base = BUILTIN["dark" if data.get("dark", True) else "light"]
    values = dataclasses.asdict(base)
    values["name"] = str(data.get("name") or _("Tema personalizado"))[:60]
    values["dark"] = bool(data.get("dark", True))
    for k in COLOR_FIELDS:
        if k in data:
            if not _valid_color(data[k]):
                raise ValueError(_('Color no válido para {k}: {x!r}').format(k=k, x=data[k]))
            values[k] = QColor(data[k]).name()
    pal = data.get("nick_palette")
    if isinstance(pal, list) and pal and all(_valid_color(c) for c in pal):
        values["nick_palette"] = tuple(QColor(c).name() for c in pal[:32])
    else:
        values["nick_palette"] = tuple(values["nick_palette"])
    return Colors(**values)


def theme_to_json(c: Colors) -> dict:
    d = dataclasses.asdict(c)
    d["nick_palette"] = list(c.nick_palette)
    d["format"] = "xirc-theme/1"
    return d


def colors_for(theme: str, accent: str = "") -> Colors:
    c = all_themes().get(theme) or BUILTIN["dark"]
    if accent and _valid_color(accent):
        a = QColor(accent)
        text = "#0b0b0b" if a.lightnessF() > 0.55 else "#ffffff"
        c = dataclasses.replace(c, accent=a.name(), accent_text=text, link=a.name() if c.dark else c.link)
    return ensure_contrast(c)


# ----------------------------------------------------------------- accessibility (WCAG 2.1 AA)
MIN_CONTRAST = 4.5
TEXT_FIELDS = ("text", "muted", "timestamp", "link", "accent", "join", "part", "notice", "action", "error", "self_nick")
BACKGROUND_FIELDS = ("base", "window", "alt_base", "selection", "highlight_bg")


def _lum(color: str) -> float:
    q = QColor(color)

    def ch(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(q.redF()) + 0.7152 * ch(q.greenF()) + 0.0722 * ch(q.blueF())


def contrast(a: str, b: str) -> float:
    la, lb = sorted((_lum(a), _lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _readable(fg: str, backgrounds: list[str], target: str, minimum: float = MIN_CONTRAST) -> str:
    """Move *fg* towards *target* (white or black) until it reaches *minimum* on every background."""
    color = fg
    for i in range(21):
        if all(contrast(color, bg) >= minimum for bg in backgrounds):
            return color
        color = mix(fg, target, i / 20)
    return color


def ensure_contrast(c: Colors) -> Colors:
    """Raise every text color of a theme (built-in or custom) to WCAG AA contrast on the surfaces
    it is drawn on, and pick the accent's text color so buttons stay readable."""
    bgs = [getattr(c, f) for f in BACKGROUND_FIELDS]
    target = "#ffffff" if c.dark else "#000000"
    changes = {f: _readable(getattr(c, f), bgs, target) for f in TEXT_FIELDS}
    changes["nick_palette"] = tuple(_readable(n, [c.base, c.highlight_bg, c.alt_base], target) for n in c.nick_palette)
    accent = changes["accent"]
    best_text = max(("#ffffff", "#0b0b0b"), key=lambda t: contrast(t, accent))
    acc_text = c.accent_text if contrast(c.accent_text, accent) >= MIN_CONTRAST else best_text
    if contrast(acc_text, accent) < MIN_CONTRAST:       # accent too mid-tone for any text: deepen it
        accent = _readable(accent, [acc_text], "#000000" if acc_text == "#ffffff" else "#ffffff")
        changes["accent"] = accent
    changes["accent_text"] = acc_text
    return dataclasses.replace(c, **changes)


def nick_color(nick: str, colors: Colors) -> str:
    h = int(hashlib.md5(nick.lower().encode("utf-8"), usedforsecurity=False).hexdigest()[:8], 16)
    return colors.nick_palette[h % len(colors.nick_palette)]


def logo_path(colors: Colors) -> Path:
    return RESOURCES / ("logo-dark.png" if colors.dark else "logo-light.png")


def mix(a: str, b: str, t: float) -> str:
    """Color between *a* (t=0) and *b* (t=1)."""
    ca, cb = QColor(a), QColor(b)
    return QColor(round(ca.red() + (cb.red() - ca.red()) * t), round(ca.green() + (cb.green() - ca.green()) * t),
                  round(ca.blue() + (cb.blue() - ca.blue()) * t)).name()


def apply_theme(app: QApplication, theme: str, accent: str, ui_font_size: int, compact: bool = False) -> Colors:
    c = colors_for(theme, accent)
    app.setStyle("Fusion")
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor(c.window))
    pal.setColor(QPalette.WindowText, QColor(c.text))
    pal.setColor(QPalette.Base, QColor(c.base))
    pal.setColor(QPalette.AlternateBase, QColor(c.alt_base))
    pal.setColor(QPalette.ToolTipBase, QColor(c.surface))
    pal.setColor(QPalette.ToolTipText, QColor(c.text))
    pal.setColor(QPalette.Text, QColor(c.text))
    pal.setColor(QPalette.Button, QColor(c.surface))
    pal.setColor(QPalette.ButtonText, QColor(c.text))
    pal.setColor(QPalette.BrightText, QColor(c.error))
    pal.setColor(QPalette.Highlight, QColor(c.accent))
    pal.setColor(QPalette.HighlightedText, QColor(c.accent_text))
    pal.setColor(QPalette.Link, QColor(c.link))
    pal.setColor(QPalette.PlaceholderText, QColor(c.muted))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor(c.muted))
    pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(c.muted))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor(c.muted))
    app.setPalette(pal)
    f = app.font()
    f.setPointSize(max(7, ui_font_size))
    app.setFont(f)
    app.setStyleSheet(stylesheet(c, compact))
    RoomyRows.install(app, compact)
    return c


class RoomyDelegate(QStyledItemDelegate):
    """The default delegate with a minimum row height, so rows in lists and trees never sit cramped together:
    some desktops ignore the stylesheet's item padding."""

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width(), max(size.height(), RoomyRows.row_height(option.font)))


class RoomyRows(QObject):
    """Gives every list, tree and table of the application room between rows (8 px more than the text,
    4 px in compact mode), whatever the desktop's style does with the stylesheet."""
    _instance: "RoomyRows | None" = None
    compact = False

    @classmethod
    def row_height(cls, font) -> int:
        return QFontMetrics(font).height() + (6 if cls.compact else 12)

    @classmethod
    def install(cls, app: QApplication, compact: bool) -> None:
        cls.compact = compact
        if cls._instance is None:
            cls._instance = RoomyRows(app)
            app.installEventFilter(cls._instance)
        for w in app.allWidgets():                       # windows already open (compact mode toggled)
            if isinstance(w, QAbstractItemView):
                cls._instance.fit(w)
            elif isinstance(w, FIELD_TYPES):
                w.setMinimumHeight(0)                    # the font or the padding changed: measure again
                keep_height(w)

    def fit(self, view: QAbstractItemView) -> None:
        if type(view.itemDelegate()) is QStyledItemDelegate:   # only views that use Qt's plain delegate
            view.setItemDelegate(RoomyDelegate(view))
        if isinstance(view, QTableView):
            view.verticalHeader().setMinimumSectionSize(self.row_height(view.font()))
            view.verticalHeader().setDefaultSectionSize(self.row_height(view.font()))
        view.doItemsLayout()

    def eventFilter(self, obj, event):
        t = event.type()
        if t == QEvent.Polish and isinstance(obj, QAbstractItemView):
            self.fit(obj)
        if t in (QEvent.Polish, QEvent.FontChange, QEvent.StyleChange) and isinstance(obj, FIELD_TYPES):
            keep_height(obj)
        return False


def keep_height(w: QWidget) -> None:
    """A field, list box, button or check box never gets lower than the height its text needs: a layout with too
    little room would otherwise squash it and cut what is written inside (the stylesheet's padding is not part
    of Qt's minimum size)."""
    if w.objectName() in ("homeCard", "segment", "headerButton", "inputButton", "moreOptions"):
        return                               # these size themselves
    need = w.sizeHint().height()
    if need > 0 and w.minimumHeight() < need:
        w.setMinimumHeight(need)


def stylesheet(c: Colors, compact: bool = False) -> str:
    """Qt stylesheet shared by every theme: flat surfaces separated by tone, rounded controls,
    the primary color only for selection, focus and main actions."""
    pad = "3px 9px" if compact else "6px 14px"
    field_pad = "3px 6px" if compact else "6px 9px"
    item_pad = "2px 6px" if compact else "5px 8px"
    hover = c.alt_base
    sel = c.selection
    soft_border = mix(c.border, c.window, 0.35)
    check = (RESOURCES / "check.svg").as_posix()
    variant = "dark" if c.dark else "light"
    down = (RESOURCES / f"chevron-down-{variant}.svg").as_posix()
    up = (RESOURCES / f"chevron-up-{variant}.svg").as_posix()
    return f"""
        * {{ outline: none; }}
        QMainWindow, QDialog {{ background: {c.window}; }}
        QToolTip {{ background: {c.surface}; color: {c.text}; border: 1px solid {c.border};
                   padding: 5px 8px; }}

        /* menu bar and menus */
        QMenuBar {{ background: {c.window}; color: {c.muted}; border: none; padding: 2px 6px; }}
        QMenuBar::item {{ background: transparent; padding: 4px 9px; border-radius: 6px; }}
        QMenuBar::item:selected, QMenuBar::item:pressed {{ background: {hover}; color: {c.text}; }}
        QMenu {{ background: {c.surface}; border: 1px solid {c.border}; padding: 6px; }}
        QMenu::item {{ padding: 6px 22px 6px 12px; border-radius: 6px; }}
        QMenu::item:selected {{ background: {sel}; color: {c.text}; }}
        QMenu::item:disabled {{ color: {c.muted}; }}
        QMenu::separator {{ height: 1px; background: {c.border}; margin: 5px 8px; }}

        /* header */
        QToolBar#header {{ background: {c.window}; border: none; border-bottom: 1px solid {soft_border};
                           padding: {'3px 8px' if compact else '6px 12px'}; spacing: 8px; }}
        QLabel#netLabel {{ color: {c.text}; font-weight: 600; }}
        QLabel#statePill {{ border-radius: 10px; padding: 2px 10px; font-weight: 600; }}
        QToolButton#headerButton {{ background: transparent; border: none; border-radius: 8px;
                           padding: {'3px' if compact else '6px'}; }}
        QToolButton#headerButton:hover {{ background: {hover}; }}
        QToolButton#headerButton:checked {{ background: {sel}; }}

        /* side panels and chat area */
        QWidget#sidebar {{ background: {c.window}; }}
        QWidget#chatPane {{ background: {c.base}; }}
        QWidget#chanBar {{ background: {c.base}; border-bottom: 1px solid {soft_border}; }}
        QLabel#chanTitle {{ color: {c.text}; font-weight: 700; font-size: {'11pt' if compact else '12pt'}; }}
        QLineEdit#topic {{ background: transparent; border: none; color: {c.muted}; padding: 4px 2px; }}
        QLineEdit#topic:focus {{ background: {c.surface}; border: 1px solid {c.accent}; border-radius: 6px;
                           color: {c.text}; }}
        QLabel#sideHeader {{ color: {c.muted}; font-size: 8pt; font-weight: 700; padding: 6px 10px 2px 10px; }}
        QSplitter::handle {{ background: {soft_border}; }}
        QSplitter::handle:horizontal {{ width: 1px; }}

        QTreeWidget#networkTree, QListWidget#userList {{ background: transparent; border: none; }}
        QTextBrowser#chat {{ background: {c.base}; border: none; }}
        QTreeWidget, QListWidget, QTextBrowser, QTableWidget, QTableView {{ background: {c.base};
                           border: 1px solid {c.border}; border-radius: 8px; alternate-background-color: {c.alt_base};
                           selection-background-color: {sel}; selection-color: {c.text}; }}
        QTreeWidget::item, QListWidget::item {{ padding: {item_pad}; border-radius: 6px; border: none; }}
        QTreeWidget::item:hover, QListWidget::item:hover {{ background: {hover}; }}
        QTreeWidget::item:selected, QListWidget::item:selected {{ background: {sel}; color: {c.text}; }}
        QTableView::item:selected {{ background: {sel}; color: {c.text}; }}
        QHeaderView::section {{ background: {c.window}; border: none; border-bottom: 1px solid {c.border};
                           padding: 6px; color: {c.muted}; font-weight: 600; }}

        /* fields */
        QLineEdit, QPlainTextEdit, QTextEdit, QKeySequenceEdit, QSpinBox, QDoubleSpinBox, QComboBox,
        QDateTimeEdit, QFontComboBox {{ background: {c.surface}; border: 1px solid {c.border}; border-radius: 8px;
                           padding: {field_pad}; color: {c.text}; selection-background-color: {c.accent};
                           selection-color: {c.accent_text}; }}
        QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus, QComboBox:focus {{
                           border: 1px solid {c.accent}; }}
        QComboBox::drop-down {{ border: none; width: 24px; subcontrol-origin: padding;
                           subcontrol-position: center right; }}
        QComboBox::down-arrow {{ image: url("{down}"); width: 12px; height: 12px; }}
        QSpinBox, QDoubleSpinBox, QDateTimeEdit {{ padding-right: 22px; }}
        QSpinBox::up-button, QDoubleSpinBox::up-button, QDateTimeEdit::up-button {{
                           subcontrol-origin: border; subcontrol-position: top right; width: 20px;
                           border: none; background: transparent; margin: 2px 2px 0 0; }}
        QSpinBox::down-button, QDoubleSpinBox::down-button, QDateTimeEdit::down-button {{
                           subcontrol-origin: border; subcontrol-position: bottom right; width: 20px;
                           border: none; background: transparent; margin: 0 2px 2px 0; }}
        QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover,
        QDoubleSpinBox::down-button:hover {{ background: {hover}; border-radius: 4px; }}
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QDateTimeEdit::up-arrow {{ image: url("{up}");
                           width: 10px; height: 10px; }}
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QDateTimeEdit::down-arrow {{ image: url("{down}");
                           width: 10px; height: 10px; }}
        QComboBox QAbstractItemView {{ background: {c.surface}; border: 1px solid {c.border};
                           padding: 4px; selection-background-color: {sel}; selection-color: {c.text}; }}
        QPlainTextEdit#input {{ border-radius: 12px; padding: {'4px 8px' if compact else '8px 12px'};
                           background: {c.surface}; }}
        QWidget#composer {{ background: {c.surface}; border: 1px solid {c.border}; border-radius: 12px; }}
        QWidget#composer[focused="true"] {{ border: 1px solid {c.accent}; }}
        QWidget#composer QPlainTextEdit#input {{ border: none; background: transparent; }}

        /* buttons */
        QPushButton, QToolButton {{ background: {c.surface}; border: 1px solid {c.border}; border-radius: 8px;
                           padding: {pad}; color: {c.text}; }}
        QPushButton:hover, QToolButton:hover {{ background: {hover}; }}
        QPushButton:pressed, QToolButton:pressed {{ background: {sel}; }}
        QPushButton:default {{ background: {c.accent}; color: {c.accent_text}; border: 1px solid {c.accent};
                           font-weight: 600; }}
        QPushButton:default:hover {{ background: {mix(c.accent, c.text if c.dark else '#000000', 0.12)}; }}
        QPushButton:disabled, QToolButton:disabled {{ color: {c.muted}; }}
        QToolButton:checked {{ background: {sel}; border-color: {c.accent}; }}
        QToolButton#inputButton {{ background: transparent; border: none; border-radius: 8px; padding: 5px; }}
        QToolButton#inputButton:hover {{ background: {hover}; }}
        /* keyboard focus must stay visible (WCAG 2.4.7) */
        QPushButton:focus, QToolButton:focus, QCheckBox:focus, QRadioButton:focus, QComboBox:focus,
        QToolButton#headerButton:focus, QToolButton#inputButton:focus, QPushButton#nickButton:focus {{
                           border: 1px solid {c.accent}; }}
        QTreeWidget#networkTree:focus, QListWidget#userList:focus {{ border: 1px solid {mix(c.accent, c.window, 0.5)};
                           border-radius: 8px; }}
        QTabBar::tab:focus {{ color: {c.text}; border-bottom: 2px solid {c.accent}; }}
        QPushButton#nickButton {{ background: transparent; border: none; border-radius: 8px; color: {c.muted};
                           font-weight: 600; padding: 6px 8px; }}
        QPushButton#nickButton:hover {{ background: {hover}; color: {c.text}; }}

        /* tabs, groups, misc */
        QTabWidget::pane {{ border: 1px solid {c.border}; border-radius: 10px; top: -1px; background: {c.base}; }}
        QTabBar::tab {{ background: transparent; color: {c.muted}; padding: 7px 14px; border: none;
                        border-bottom: 2px solid transparent; margin-right: 2px; }}
        QTabBar::tab:hover {{ color: {c.text}; }}
        QTabBar::tab:selected {{ color: {c.text}; border-bottom: 2px solid {c.accent}; font-weight: 600; }}
        QTabBar QToolButton {{ background: {c.window}; border: none; border-radius: 6px; padding: 2px; }}
        QTabBar QToolButton:hover {{ background: {hover}; }}
        QGroupBox {{ border: 1px solid {c.border}; border-radius: 10px; margin-top: 14px; padding: 10px 8px 8px 8px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 4px; color: {c.muted};
                           font-weight: 600; }}
        QCheckBox, QRadioButton {{ spacing: 8px; }}
        QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {c.muted}; border-radius: 5px;
                               background: {c.surface}; }}
        QCheckBox::indicator:checked {{ background: {c.accent}; border-color: {c.accent}; image: url("{check}"); }}
        QCheckBox::indicator:disabled {{ border-color: {c.border}; }}
        QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 1px solid {c.muted};
                               background: {c.surface}; }}
        QRadioButton::indicator:checked {{ border: 5px solid {c.accent}; width: 8px; height: 8px;
                               background: {c.accent_text if not c.dark else c.base}; }}
        QStatusBar {{ background: {c.window}; border-top: 1px solid {soft_border}; color: {c.muted};
                      padding: 2px 10px; }}
        QStatusBar QLabel {{ padding: 0 4px; }}
        QStatusBar::item {{ border: none; }}
        QProgressBar {{ border: none; border-radius: 5px; text-align: center; background: {c.alt_base};
                        min-height: 10px; }}
        QProgressBar::chunk {{ background: {c.accent}; border-radius: 5px; }}
        QScrollBar:vertical {{ background: transparent; width: 9px; margin: 3px 2px; }}
        QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px 3px; }}
        QScrollBar::handle:vertical {{ background: {c.border}; border-radius: 3px; min-height: 30px; }}
        QScrollBar::handle:horizontal {{ background: {c.border}; border-radius: 3px; min-width: 30px; }}
        QScrollBar::handle:hover {{ background: {c.muted}; }}
        QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
                           height: 0; width: 0; background: transparent; }}
        QLabel#muted {{ color: {c.muted}; }}
        *[searchMatch="true"] {{ border: 1px solid {c.accent}; border-radius: 4px; }}
        QLabel[searchMatch="true"] {{ color: {c.accent}; border: none; }}
        QLabel#typing {{ color: {c.muted}; font-style: italic; }}

        /* start page, hints and the "more options" switches */
        QScrollArea#home, QWidget#homeBody {{ background: {c.base}; border: none; }}
        QLabel#homeTitle {{ color: {c.text}; font-size: {'15pt' if compact else '18pt'}; font-weight: 700; }}
        QLabel#homeSection {{ color: {c.muted}; font-size: 9pt; font-weight: 700; }}
        QPushButton#homeCard {{ background: {c.surface}; border: 1px solid {c.border}; border-radius: 14px;
                           text-align: left; padding: 0; }}
        QPushButton#homeCard:hover {{ border: 1px solid {c.accent}; background: {hover}; }}
        QPushButton#homeCard:disabled {{ background: {c.window}; }}
        QLabel#homeCardTitle:disabled {{ color: {c.muted}; }}
        QLabel#homeCardTitle {{ color: {c.text}; font-weight: 700; font-size: {'10pt' if compact else '11pt'}; }}
        QFrame#homeRow {{ background: {c.surface}; border: 1px solid {soft_border}; border-radius: 10px; }}
        QLabel#homeRowName {{ color: {c.text}; font-weight: 600; }}
        QFrame#hintBar {{ background: {mix(c.accent, c.base, 0.86)}; border: 1px solid {mix(c.accent, c.base, 0.55)};
                           border-radius: 10px; }}
        QFrame#hintBar QLabel {{ color: {c.text}; }}
        QToolButton#headerButton[labeled="true"] {{ padding: {'3px 8px' if compact else '6px 10px'}; color: {c.text}; }}
        QToolButton#moreOptions {{ background: transparent; border: none; color: {c.accent}; font-weight: 600;
                           padding: 4px 0; text-align: left; }}
        QToolButton#moreOptions:hover {{ text-decoration: underline; }}
        QLabel#pageIntro {{ color: {c.muted}; padding-bottom: 6px; }}
        QPushButton#segment {{ background: {c.surface}; border: 1px solid {c.border}; border-radius: 12px;
                           padding: 0; text-align: left; }}
        QPushButton#segment:hover {{ border-color: {mix(c.accent, c.border, 0.5)}; }}
        QPushButton#segment:checked {{ background: {mix(c.accent, c.base, 0.86)}; border: 2px solid {c.accent}; }}
    """
