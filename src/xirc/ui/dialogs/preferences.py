"""Preferences dialog. Every option shown here is applied immediately on save."""
from __future__ import annotations

import re
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QKeySequence
from PySide6.QtWidgets import (QScrollArea, QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFontComboBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QKeySequenceEdit, QLabel,
                               QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ... import WEBSITE, __version__
from ...core import sysinfo
from ...config.settings import IgnoreRule
from ...core.filters import IGNORE_TYPES
from ..actions import ACTIONS, shortcut_for
from ...i18n import _


class MoreOptions(QWidget):
    """A link-like switch, "More options", that shows or hides the less used options of a page. The window
    grows (or scrolls) to show what opens, so nothing is squashed."""

    def __init__(self, title: str, body: QWidget, parent=None):
        super().__init__(parent)
        from PySide6.QtWidgets import QToolButton
        self.title = title
        self.body = body
        self.button = QToolButton()
        self.button.setObjectName("moreOptions")
        self.button.setCheckable(True)
        self.button.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.button.toggled.connect(self.set_open)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 6, 0, 0)
        lay.addWidget(self.button)
        lay.addWidget(body)
        self.set_open(False)

    def set_open(self, on: bool) -> None:
        self.button.blockSignals(True)
        self.button.setChecked(on)
        self.button.blockSignals(False)
        self.button.setText(("▾ " if on else "▸ ") + self.title)
        self.button.setAccessibleName(self.title)
        self.body.setVisible(on)
        self.updateGeometry()
        if self.isVisible():
            from PySide6.QtCore import QTimer
            from ..fit import fit_window
            QTimer.singleShot(0, lambda: (fit_window(self), on and self._show_body()))

    def _show_body(self) -> None:
        """Scroll the page so that what just opened can be seen."""
        parent = self.parentWidget()
        while parent is not None and not isinstance(parent, QScrollArea):
            parent = parent.parentWidget()
        if parent is not None:
            parent.ensureWidgetVisible(self.body, 0, 0)


def page_intro(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("pageIntro")
    lbl.setWordWrap(True)
    return lbl


class PreferencesDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.cfg = window.manager.config
        self.p = self.cfg.preferences
        self.setWindowTitle(_("Preferencias — xIRC"))
        self.setMinimumSize(780, 520)
        screen = window.screen().availableGeometry() if window.screen() else None
        self.resize(min(1080, screen.width() - 40) if screen else 1080, min(700, screen.height() - 60) if screen else 700)
        tabs = QTabWidget()
        # sections in four groups; every page scrolls, so the window fits small screens
        # grouped by what people want to do; the less used options of a page are folded under "More options"
        groups = (
            (_("Lo básico"), ((self._appearance, _("Apariencia")), (self._chat, _("Conversación")),
                              (self._notifications, _("Notificaciones")))),
            (_("Mensajes y archivos"), ((self._logging, _("Registro")), (self._dcc, _("Archivos")),
                                        (self._spelling, _("Ortografía")))),
            (_("Personalizar"), ((self._shortcuts, _("Atajos")), (self._aliases, _("Alias")),
                                 (self._ignores, _("Ignorados")), (self._identities, _("Identidades")))),
            (_("Privacidad y seguridad"), ((self._security, _("Seguridad")),)),
            (_("Para expertos"), ((self._advanced, _("Avanzado")),)),
        )
        from PySide6.QtWidgets import QHBoxLayout, QListWidget, QListWidgetItem
        tabs.tabBar().hide()
        nav = QListWidget()
        nav.setObjectName("prefNav")
        nav.setAccessibleName(_("Secciones de las preferencias"))
        self._nav_rows: dict[int, int] = {}          # page index -> row in the list
        for title, pages in groups:
            head = QListWidgetItem(title.upper())
            head.setFlags(Qt.NoItemFlags)            # a header: not selectable
            hf = head.font()
            hf.setBold(True)
            hf.setPointSizeF(max(7.0, hf.pointSizeF() * 0.8))
            head.setFont(hf)
            nav.addItem(head)
            for build, name in pages:
                page = build()
                if not isinstance(page, QScrollArea):
                    area = QScrollArea()
                    area.setWidgetResizable(True)
                    area.setFrameShape(QScrollArea.NoFrame)
                    area.setWidget(page)
                    page = area
                index = tabs.addTab(page, name)
                item = QListWidgetItem("  " + name)
                item.setData(Qt.UserRole, index)
                nav.addItem(item)
                self._nav_rows[index] = nav.count() - 1
        nav.setFixedWidth(max(190, nav.sizeHintForColumn(0) + 36))
        nav.currentItemChanged.connect(
            lambda it, _prev: it is not None and it.data(Qt.UserRole) is not None
            and tabs.setCurrentIndex(it.data(Qt.UserRole)))
        tabs.currentChanged.connect(lambda i: nav.setCurrentRow(self._nav_rows.get(i, 1)))
        nav.setCurrentRow(1)
        self.tabs, self.nav = tabs, nav
        # search: shows only the sections with a matching option and marks the options
        self.search = QLineEdit()
        self.search.setPlaceholderText(_("Buscar una opción…"))
        self.search.setClearButtonEnabled(True)
        self.search.setAccessibleName(_("Buscar en las preferencias"))
        self.search.textChanged.connect(self._filter)
        self.no_match = QLabel(_("Ninguna opción contiene ese texto."))
        self.no_match.setObjectName("muted")
        self.no_match.hide()
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Save).setText(_("Guardar"))
        bb.button(QDialogButtonBox.Cancel).setText(_("Cancelar"))
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        left = QVBoxLayout()
        left.addWidget(self.search)
        left.addWidget(nav, 1)
        left.addWidget(self.no_match)
        body = QHBoxLayout()
        body.addLayout(left)
        body.addWidget(tabs, 1)
        lay = QVBoxLayout(self)
        lay.addLayout(body)
        lay.addWidget(bb)
        self.search.setFixedWidth(nav.width())
        self.no_match.setFixedWidth(nav.width())
        self.no_match.setWordWrap(True)
        for lbl in self.findChildren(QLabel):      # long explanations wrap instead of widening the page
            if len(lbl.text()) > 60:
                lbl.setWordWrap(True)

    # ----------------------------------------------------------- search
    @staticmethod
    def _norm(text: str) -> str:
        import unicodedata
        text = unicodedata.normalize("NFKD", text.replace("&", "")).casefold()
        return "".join(ch for ch in text if not unicodedata.combining(ch))

    def _searchable(self, page: QWidget):
        """The texts of a page that a search can match: labels, check boxes, buttons, group titles and the
        choices of drop-down lists, with the widget to mark."""
        for w in page.findChildren(QWidget):
            if isinstance(w, (QLabel, QCheckBox, QPushButton)) and not isinstance(w, QDialogButtonBox):
                if w.text():
                    yield w, w.text() + " " + (w.toolTip() or "")
            elif isinstance(w, QGroupBox) and w.title():
                yield w, w.title()
            elif isinstance(w, QComboBox):
                yield w, " ".join(w.itemText(i) for i in range(w.count())) + " " + (w.toolTip() or "")

    def _filter(self, query: str) -> None:
        q = self._norm(query.strip())
        for w in getattr(self, "_marked", []):
            w.setProperty("searchMatch", False)
            w.style().unpolish(w)
            w.style().polish(w)
        self._marked = []
        first = None
        for index in range(self.tabs.count()):
            row = self._nav_rows[index]
            if not q:
                self.nav.item(row).setHidden(False)
                continue
            hits = [w for w, text in self._searchable(self.tabs.widget(index)) if q in self._norm(text)]
            if q in self._norm(self.tabs.tabText(index)):
                hits = hits or [None]
            self.nav.item(row).setHidden(not hits)
            for w in hits:
                if w is not None:
                    parent = w.parentWidget()
                    while parent is not None:
                        if isinstance(parent, MoreOptions) and w is not parent.button:
                            parent.set_open(True)
                        parent = parent.parentWidget()
                    w.setProperty("searchMatch", True)
                    w.style().unpolish(w)
                    w.style().polish(w)
                    self._marked.append(w)
            if hits and first is None:
                first = (index, next((w for w in hits if w is not None), None))
        # group headers: hidden when none of their sections is shown
        for row in range(self.nav.count()):
            item = self.nav.item(row)
            if item.data(Qt.UserRole) is None:
                nxt = row + 1
                any_shown = False
                while nxt < self.nav.count() and self.nav.item(nxt).data(Qt.UserRole) is not None:
                    any_shown = any_shown or not self.nav.item(nxt).isHidden()
                    nxt += 1
                item.setHidden(bool(q) and not any_shown)
        self.no_match.setVisible(bool(q) and first is None)
        if first is not None:
            index, widget = first
            self.tabs.setCurrentIndex(index)
            area = self.tabs.widget(index)
            if widget is not None and isinstance(area, QScrollArea):
                area.ensureWidgetVisible(widget, 40, 40)

    # ----------------------------------------------------------- helpers
    @staticmethod
    def _check(text: str, value: bool) -> QCheckBox:
        c = QCheckBox(text)
        c.setChecked(value)
        return c

    @staticmethod
    def _spin(value: int, lo: int, hi: int, suffix: str = "") -> QSpinBox:
        s = QSpinBox()
        s.setRange(lo, hi)
        s.setValue(value)
        s.setSuffix(suffix)
        return s

    def _color_button(self, color: str) -> QPushButton:
        b = QPushButton(color)
        b.setStyleSheet(f"background:{color}; color:#fff;")
        def pick():
            c = QColorDialog.getColor(QColor(b.text()), self)
            if c.isValid():
                b.setText(c.name())
                b.setStyleSheet(f"background:{c.name()}; color:#fff;")
        b.clicked.connect(pick)
        return b

    # -------------------------------------------------------------- tabs
    def _appearance(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        p = self.p
        from ..theme import all_themes, colors_for, theme_label, load_custom_themes, theme_dir
        from ...i18n import available as _langs
        load_custom_themes(theme_dir(self.win.paths.config))
        self.theme = QComboBox()
        for tid, c in all_themes().items():
            self.theme.addItem(theme_label(c), tid)
        i = self.theme.findData(p.theme)
        self.theme.setCurrentIndex(max(0, i))
        gallery = QPushButton(_("Galería y editor de temas…"))
        gallery.clicked.connect(lambda: (self.win.show_themes(), self._sync_theme()))
        theme_row = QHBoxLayout()
        theme_row.addWidget(self.theme, 1)
        theme_row.addWidget(gallery)
        self.accent_default = self._check(_("Usar el color primario del tema (verde xIRC)"), not p.accent_color)
        self.accent = self._color_button(p.accent_color or colors_for(p.theme).accent)
        self.language = QComboBox()
        for code, name in _langs().items():
            self.language.addItem(name, code)
        self.language.setCurrentIndex(max(0, self.language.findData(p.language)))
        self.compact = self._check(_("Modo compacto (menos espacio entre elementos)"), p.compact_mode)
        self.scale = self._spin(p.ui_scale, 75, 300, " %")
        self.scale.setSingleStep(25)
        self.style = QComboBox()
        self.style.addItem(_("Compacto (mensajes agrupados por persona)"), "compact")
        self.style.addItem(_("Moderno (agrupados, con espacio y fotos de perfil)"), "modern")
        self.style.addItem(_("Clásico (una línea por mensaje con su hora)"), "classic")
        self.style.setCurrentIndex(max(0, self.style.findData(p.message_style)))
        self.avatars = self._check(_("Mostrar fotos de perfil (estilo moderno)"), p.show_avatars)
        self.style.currentIndexChanged.connect(
            lambda: self.avatars.setEnabled(self.style.currentData() == "modern"))
        self.avatars.setEnabled(p.message_style == "modern")
        self.avatars.setToolTip(_("Solo en redes que comparten fotos de perfil (IRCv3 metadata). La foto de cada "
                                  "persona se descarga de su servidor, que verá tu dirección IP."))
        self.avatar_url = QLineEdit(p.avatar_url)
        self.avatar_url.setPlaceholderText("https://example.com/me.png")
        self.avatar_url.setToolTip(_("Tu foto, en una dirección https. Se publica en las redes que comparten fotos "
                                     "de perfil, y la ven quienes usan xIRC u otro cliente que las muestre."))
        self.collapse = self._check(_("Agrupar entradas y salidas consecutivas en una línea"), p.collapse_joinpart)
        self.motd = QComboBox()
        self.motd.addItem(_("Plegada en una línea (pulsa para verla)"), "folded")
        self.motd.addItem(_("Completa"), "full")
        self.motd.addItem(_("Oculta"), "hidden")
        self.motd.setCurrentIndex(max(0, self.motd.findData(p.motd_display)))
        self.motd.setToolTip(_("Datos del servidor, número de usuarios y mensaje del día (MOTD) al conectar"))
        self.previews = QComboBox()
        self.previews.addItem(_("Desactivadas"), "off")
        self.previews.addItem(_("Al pulsar «vista previa» (recomendado por privacidad)"), "click")
        self.previews.addItem(_("Automáticas"), "auto")
        self.previews.setCurrentIndex(max(0, self.previews.findData(p.link_previews)))
        self.image_previews = self._check(_("Incluir miniaturas de imágenes en las vistas previas"), p.image_previews)
        self.preview_known = self._check(_("Automáticas solo con gente conocida"), p.preview_auto_known_only)
        self.preview_known.setToolTip(_("Tú, nicks vigilados, privados abiertos, operadores y usuarios con voz"))
        self.send_typing = self._check(_("Avisar a los demás cuando estoy escribiendo"), p.send_typing)
        self.show_typing = self._check(_("Mostrar quién está escribiendo"), p.show_typing)
        self.emoji = self._check(_("Convertir :códigos: en emoji y completarlos con Tab"), p.emoji_completion)
        self.font = QFontComboBox()
        self.font.setFontFilters(QFontComboBox.AllFonts)
        if p.font_family:
            self.font.setCurrentFont(QFont(p.font_family))
        else:
            self.font.setCurrentFont(self.win.chat_font())
        self.font_default = self._check(_("Usar la fuente del sistema"), not p.font_family)
        self.chat_mono = self._check(_("Fuente monoespaciada (estilo terminal)"), p.chat_monospace)
        self.font_default.toggled.connect(lambda on: (self.chat_mono.setEnabled(on), self.font.setEnabled(not on)))
        self.chat_mono.setEnabled(not p.font_family)
        self.font.setEnabled(bool(p.font_family))
        self.font_size = self._spin(p.font_size, 6, 40, " pt")
        self.ui_font_size = self._spin(p.ui_font_size, 7, 24, " pt")
        self.timestamps = self._check(_("Mostrar marcas de tiempo"), p.show_timestamps)
        self.ts_format = QLineEdit(p.timestamp_format)
        self.ts_preview = QLabel()
        self.ts_format.textChanged.connect(self._ts_preview)
        self._ts_preview()
        self.header_format = QLineEdit(p.header_format)
        self.header_format.setToolTip(_("Usa {nick} donde va el nick y {time} donde va la hora, p. ej. [ {nick} ] - {time}"))
        self.nick_format = QLineEdit(p.nick_format)
        self.nick_format.setToolTip(_("Usa {nick} donde va el nick, p. ej. <{nick}> o {nick}:"))
        self.colored_nicks = self._check(_("Colorear nicks"), p.colored_nicks)
        self.show_prefix = self._check(_("Mostrar el símbolo de privilegio junto al nick"), p.show_mode_prefix)
        self.irc_colors = self._check(_("Mostrar colores y formato IRC"), p.render_irc_colors)
        self.prefix_buttons = {}
        prow = QHBoxLayout()
        for sym, label in (("~", "owner"), ("&", "admin"), ("@", "op"), ("%", "halfop"), ("+", "voice")):
            b = self._color_button(p.prefix_colors.get(sym, "#888888"))
            b.setToolTip(f"{sym} {label}")
            b.setText(sym.replace("&", "&&"))
            self.prefix_buttons[sym] = b
            b.clicked.disconnect()
            b.clicked.connect(lambda _u=False, bb=b, s=sym: self._pick_prefix(bb, s))
            prow.addWidget(b)
        self._prefix_values = dict(p.prefix_colors)
        # the options most people look for, with a preview; everything else under "More options"
        f.addRow(page_intro(_("Cómo se ve xIRC. Los cambios se ven en la vista previa y se aplican al guardar.")))
        f.addRow(_("Tema:"), theme_row)
        f.addRow(_("Idioma de la interfaz:"), self.language)
        f.addRow(_("Estilo de los mensajes:"), self.style)
        f.addRow(_("Fuente del chat:"), self.font)
        f.addRow("", self.font_default)
        f.addRow("", self.chat_mono)
        f.addRow(_("Tamaño del chat:"), self.font_size)
        f.addRow("", self.timestamps)
        from PySide6.QtWidgets import QTextBrowser
        self.preview = QTextBrowser()
        self.preview.setObjectName("stylePreview")
        self.preview.setAccessibleName(_("Vista previa del chat"))
        self.preview.setFixedHeight(170)
        self.preview.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        f.addRow(_("Vista previa:"), self.preview)
        more = QWidget()
        f2 = QFormLayout(more)
        f2.setContentsMargins(0, 0, 0, 0)
        f2.addRow("", self.accent_default)
        f2.addRow(_("Color de acento:"), self.accent)
        f2.addRow(_("Escala de la interfaz:"), self.scale)
        f2.addRow(_("Tamaño de la interfaz:"), self.ui_font_size)
        f2.addRow("", self.compact)
        f2.addRow("", self.avatars)
        f2.addRow(_("Tu foto de perfil:"), self.avatar_url)
        f2.addRow("", self.collapse)
        f2.addRow(_("Presentación del servidor:"), self.motd)
        f2.addRow(_("Vistas previas de enlaces:"), self.previews)
        f2.addRow("", self.image_previews)
        f2.addRow("", self.preview_known)
        f2.addRow("", self.send_typing)
        f2.addRow("", self.show_typing)
        f2.addRow("", self.emoji)
        f2.addRow(_("Formato de hora:"), self.ts_format)
        f2.addRow(_("Hora de ejemplo:"), self.ts_preview)
        f2.addRow(_("Cabecera de los mensajes agrupados:"), self.header_format)
        f2.addRow(_("Formato del nick (estilo clásico):"), self.nick_format)
        f2.addRow("", self.colored_nicks)
        f2.addRow("", self.show_prefix)
        f2.addRow("", self.irc_colors)
        f2.addRow(_("Colores por privilegio:"), prow)
        self.appearance_more = MoreOptions(_("Más opciones de apariencia"), more)
        f.addRow(self.appearance_more)
        note = QLabel(_("El idioma y la escala se aplican al reiniciar xIRC."))
        note.setObjectName("muted")
        f.addRow(note)
        for wdg in (self.theme, self.style, self.font, self.language):
            wdg.currentIndexChanged.connect(self._update_preview)
        for wdg in (self.font_default, self.chat_mono, self.timestamps, self.accent_default, self.colored_nicks,
                    self.avatars, self.show_prefix):
            wdg.toggled.connect(self._update_preview)
        self.font_size.valueChanged.connect(self._update_preview)
        for wdg in (self.ts_format, self.header_format, self.nick_format):
            wdg.textChanged.connect(self._update_preview)
        self._update_preview()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(w)
        return scroll

    def _update_preview(self, *_args) -> None:
        """A few lines of chat with the theme, style, font and formats chosen on this page (not yet saved)."""
        import dataclasses
        from datetime import datetime as _dt
        from ..render import render_line
        from ..theme import colors_for
        p = dataclasses.replace(
            self.p, theme=self.theme.currentData() or self.p.theme, message_style=self.style.currentData() or "compact",
            show_timestamps=self.timestamps.isChecked(), timestamp_format=self.ts_format.text() or "%H:%M",
            header_format=self.header_format.text() if "{nick}" in self.header_format.text() else self.p.header_format,
            nick_format=self.nick_format.text() if "{nick}" in self.nick_format.text() else self.p.nick_format,
            colored_nicks=self.colored_nicks.isChecked(), show_mode_prefix=self.show_prefix.isChecked(),
            show_avatars=False)
        c = colors_for(p.theme, "" if self.accent_default.isChecked() else self.accent.text())
        now = _dt.now().astimezone()
        lines = [("join", _("{nick} ha entrado en {channel}").format(nick="maria", channel="#xirc"), "maria", "", False),
                 ("privmsg", _("¡Hola! ¿Qué tal la versión nueva?"), "maria", "@", False),
                 ("privmsg", _("Muy bien, se entiende todo a la primera."), "alice", "", True),
                 ("action", _("prepara café"), "pablo", "+", False)]
        html = "".join(render_line(kind=k, text=t, nick=n, prefix=pre, time=now, self_msg=me, highlight=False,
                                   history=False, prefs=p, colors=c,
                                   grouped=i > 0 and lines[i - 1][2] == n and k == lines[i - 1][0])
                       for i, (k, t, n, pre, me) in enumerate(lines))
        if self.font_default.isChecked():
            from PySide6.QtGui import QFontDatabase
            font = QFontDatabase.systemFont(QFontDatabase.FixedFont if self.chat_mono.isChecked()
                                            else QFontDatabase.GeneralFont)
        else:
            font = QFont(self.font.currentFont())
        font.setPointSize(self.font_size.value())
        self.preview.setFont(font)
        self.preview.document().setDefaultFont(font)
        self.preview.setStyleSheet(f"QTextBrowser#stylePreview {{ background: {c.base}; color: {c.text}; "
                                   f"border: 1px solid {c.border}; border-radius: 10px; padding: 6px; }}")
        self.preview.setHtml(html)
        self.preview.document().setTextWidth(max(300, self.preview.viewport().width()))
        height = int(self.preview.document().size().height()) + 18      # every line visible, whatever the style
        self.preview.setFixedHeight(max(120, min(300, height)))

    def _sync_theme(self) -> None:
        from ..theme import all_themes, theme_label
        self.theme.clear()
        for tid, c in all_themes().items():
            self.theme.addItem(theme_label(c), tid)
        self.theme.setCurrentIndex(max(0, self.theme.findData(self.p.theme)))

    def _identities(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(_("Una identidad agrupa nick, nicks alternativos, usuario y nombre real. Asígnala a "
                             "varias redes desde «Editar red».")))
        self.ident_table = QTableWidget(0, 5)
        self.ident_table.setHorizontalHeaderLabels([_("Nombre"), _("Nick"), _("Alternativos"), _("Usuario"), _("Nombre real")])
        self.ident_table.verticalHeader().setVisible(False)
        self.ident_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._ident_ids = []
        for ident in self.cfg.identities:
            self._add_ident_row(ident.id, ident.name, ident.nick, " ".join(ident.alt_nicks), ident.username,
                                ident.realname)
        row = QHBoxLayout()
        add = QPushButton(_("Añadir"))
        add.clicked.connect(lambda: self._add_ident_row("", _("Nueva identidad"), "xirc_user", "", "xirc", "xIRC user"))
        rem = QPushButton(_("Eliminar"))
        rem.clicked.connect(self._remove_ident)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch()
        lay.addWidget(self.ident_table)
        lay.addLayout(row)
        return w

    def _add_ident_row(self, iid, *vals) -> None:
        r = self.ident_table.rowCount()
        self.ident_table.insertRow(r)
        self._ident_ids.append(iid)
        for c, v in enumerate(vals):
            self.ident_table.setItem(r, c, QTableWidgetItem(v))

    def _remove_ident(self) -> None:
        r = self.ident_table.currentRow()
        if r >= 0:
            self.ident_table.removeRow(r)
            del self._ident_ids[r]

    def _security(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        p = self.p
        self.lock = self._check(_("Pedir una contraseña al abrir xIRC"), p.app_lock)
        set_pw = QPushButton(_("Cambiar la contraseña de bloqueo…"))
        set_pw.clicked.connect(self._set_lock_pw)
        self.enc_history = self._check(_("Cifrar el historial guardado en el disco"),
                                       self.win.manager.history.encrypted)
        self.enc_history.setToolTip(_("Usa la contraseña de bloqueo.") + " " + _("Los mensajes y nicks se cifran con AES-256. Los nombres de redes y canales "
                                      "y las fechas no se cifran. Mientras esté activo no se escriben registros "
                                      "de texto. Si olvidas la contraseña, el historial no se puede recuperar."))
        self.updates = self._check(_("Buscar actualizaciones al iniciar"), p.check_updates)
        self.update_channel = QComboBox()
        self.update_channel.addItem(_("Estable"), "stable")
        self.update_channel.addItem(_("Beta (versiones de prueba)"), "beta")
        self.update_channel.setCurrentIndex(0 if p.update_channel == "stable" else 1)
        self.update_repo = QLineEdit(p.update_repo)
        self.update_key = QLineEdit(p.update_public_key)
        self.update_key.setPlaceholderText(_("opcional: clave pública Ed25519 adicional (base64)"))
        self.crash = self._check(_("Mostrar un informe cuando ocurra un error inesperado"), p.crash_dialog)
        self.mass_confirm = self._check(_("Confirmar acciones de operador sobre varios usuarios"), p.confirm_mass_actions)
        self.sr = self._check(_("Anunciar menciones y privados a los lectores de pantalla"), p.screen_reader_announce)
        self.kick_reasons = QPlainTextEdit("\n".join(p.kick_reasons))
        self.kick_reasons.setMaximumHeight(110)
        f.addRow("", self.lock)
        f.addRow("", set_pw)
        f.addRow("", self.enc_history)
        f.addRow("", self.updates)
        f.addRow(_("Canal de actualizaciones:"), self.update_channel)
        f.addRow(_("Repositorio (GitHub):"), self.update_repo)
        f.addRow(_("Clave de firma:"), self.update_key)
        f.addRow("", self.crash)
        f.addRow("", self.mass_confirm)
        f.addRow("", self.sr)
        f.addRow(_("Motivos de expulsión (uno por línea):"), self.kick_reasons)
        known = self.win.manager.known_hosts.pins
        if known:
            lst = QLabel(_("Certificados de confianza fijados:\n") + "\n".join(f"  {k}  {v['fingerprint'][:23]}…"
                                                                          for k, v in known.items()))
            lst.setObjectName("muted")
            lst.setTextInteractionFlags(Qt.TextSelectableByMouse)
            f.addRow(lst)
        return w

    def _set_lock_pw(self) -> None:
        from .lock import ask_password, set_lock_password
        hist = self.win.manager.history
        old = None
        if self.p.app_lock_hash:
            old = ask_password(self, self.p, _("Contraseña de bloqueo actual:"))
            if old is None:
                return
        prev = (self.p.app_lock_hash, self.p.app_lock_salt)
        new = set_lock_password(self, self.p)
        if not new:
            return
        if hist.encrypted:
            try:
                self._busy(lambda: hist.change_password(old or "", new))
            except ValueError as exc:
                self.p.app_lock_hash, self.p.app_lock_salt = prev
                QMessageBox.warning(self, _("xIRC"), str(exc))
                return
        self.lock.setChecked(True)
        self.win.manager.save_config()

    def _busy(self, fn):
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            return fn()
        finally:
            QApplication.restoreOverrideCursor()

    def _apply_history_encryption(self) -> bool:
        """Turn encryption at rest on or off as the checkbox says. False = stay in the dialog."""
        from .lock import ask_password
        hist = self.win.manager.history
        want = self.enc_history.isChecked()
        if want == hist.encrypted or not hist.enabled:
            return True
        if want and not (self.lock.isChecked() and self.p.app_lock_hash):
            QMessageBox.warning(self, _("xIRC"), _("Para cifrar el historial activa antes el bloqueo con contraseña"))
            return False
        pw = ask_password(self, self.p, _("Escribe la contraseña de bloqueo para {what} el historial:").format(
            what=_("cifrar") if want else _("descifrar")))
        if pw is None:
            return False
        try:
            if want:
                n = self._busy(lambda: hist.enable_encryption(pw))
                logs = self.win.paths.logs
                if logs.exists() and any(logs.rglob("*.log")) and QMessageBox.question(
                        self, _("xIRC"), _("Historial cifrado ({n} mensajes). Los registros de texto antiguos siguen "
                                           "sin cifrar en {path}. ¿Borrarlos?").format(n=n, path=logs)) == QMessageBox.Yes:
                    for f in logs.rglob("*.log"):
                        f.unlink()
            else:
                self._busy(lambda: hist.disable_encryption(pw))
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, _("xIRC"), str(exc))
            return False
        return True

    def _pick_prefix(self, button: QPushButton, sym: str) -> None:
        c = QColorDialog.getColor(QColor(self._prefix_values.get(sym, "#888888")), self)
        if c.isValid():
            self._prefix_values[sym] = c.name()
            button.setStyleSheet(f"background:{c.name()}; color:#fff;")

    def _ts_preview(self) -> None:
        try:
            self.ts_preview.setText(datetime.now().strftime(self.ts_format.text() or "%H:%M"))
        except ValueError:
            self.ts_preview.setText(_("formato no válido"))

    def _chat(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        p = self.p
        self.hide_joinpart = self._check(_("Ocultar entradas y salidas de usuarios"), p.hide_joinpart)
        self.autoscroll = self._check(_("Desplazamiento automático al recibir mensajes"), p.autoscroll)
        self.scrollback = self._spin(p.max_scrollback, 200, 100000, _(" líneas"))
        self.highlight_nick = self._check(_("Resaltar cuando mencionan mi nick"), p.highlight_nick)
        self.highlight_words = QLineEdit(" ".join(p.highlight_words))
        self.highlight_words.setPlaceholderText(_("palabras separadas por espacios"))
        self.confirm_paste = self._check(_("Confirmar antes de pegar varias líneas"), p.confirm_multiline_paste)
        self.open_query = self._check(_("Abrir ventana al recibir un mensaje privado"), p.open_query_on_message)
        self.focus_query = self._check(_("Cambiar a la ventana del nuevo privado"), p.focus_new_query)
        self.tab_suffix = QLineEdit(p.tab_completion_suffix)
        self.url_grabber = self._check(_("Capturar las URL que aparecen en las conversaciones"), p.url_grabber)
        self.quit_msg = QLineEdit(p.quit_message)
        from ...config.settings import default_quit_message
        self.quit_msg.setPlaceholderText(default_quit_message())
        self.quit_msg.setToolTip(_("Vacío: xIRC dice su versión y su web al salir"))
        self.part_msg = QLineEdit(p.part_message)
        self.away_msg = QLineEdit(p.away_message)
        f.addRow("", self.hide_joinpart)
        f.addRow("", self.autoscroll)
        f.addRow(_("Historial en pantalla:"), self.scrollback)
        f.addRow("", self.highlight_nick)
        f.addRow(_("Palabras resaltadas:"), self.highlight_words)
        f.addRow("", self.confirm_paste)
        f.addRow("", self.open_query)
        f.addRow("", self.focus_query)
        f.addRow(_("Sufijo al completar nick:"), self.tab_suffix)
        f.addRow("", self.url_grabber)
        f.addRow(_("Mensaje de salida (QUIT):"), self.quit_msg)
        f.addRow(_("Mensaje al salir de canal:"), self.part_msg)
        f.addRow(_("Mensaje de ausencia:"), self.away_msg)
        return w

    def _notifications(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        p = self.p
        self.n_hl = self._check(_("Notificar menciones y palabras resaltadas"), p.notify_highlight)
        self.n_pm = self._check(_("Notificar mensajes privados"), p.notify_private)
        self.n_unfocused = self._check(_("Solo si la ventana de xIRC no está activa"), p.notify_only_unfocused)
        self.s_hl = self._check(_("Sonido en menciones"), p.sound_highlight)
        self.s_pm = self._check(_("Sonido en mensajes privados"), p.sound_private)
        self.tray = self._check(_("Icono en la bandeja del sistema"), p.tray_icon)
        self.min_tray = self._check(_("Al cerrar la ventana, mantener xIRC en la bandeja"), p.minimize_to_tray)
        for c in (self.n_hl, self.n_pm, self.n_unfocused, self.s_hl, self.s_pm, self.tray, self.min_tray):
            f.addRow("", c)
        self.tray_style = QComboBox()
        self.tray_style.addItem(_("En color"), "color")
        self.tray_style.addItem(_("Blanco (para barras oscuras)"), "light")
        self.tray_style.addItem(_("Negro (para barras claras)"), "dark")
        self.tray_style.setCurrentIndex(max(0, self.tray_style.findData(p.tray_icon_style)))
        self.tray_style.setToolTip(_("Un solo color encaja con los demás iconos de GNOME o macOS"))
        self.tray.toggled.connect(self.tray_style.setEnabled)
        self.tray_style.setEnabled(p.tray_icon)
        f.addRow(_("Icono de la bandeja:"), self.tray_style)
        note = QLabel(_("Las notificaciones usan la bandeja del sistema; el sonido es el aviso del sistema. "
                      "Cada canal puede silenciarse desde su menú contextual en la lista de redes."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        f.addRow(note)
        return w

    def _logging(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        p = self.p
        self.logging = self._check(_("Guardar las conversaciones en disco"), p.logging_enabled)
        self.log_dir = QLabel(str(self.win.paths.logs))
        self.log_dir.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.load_lines = self._spin(p.load_scrollback_lines, 0, 5000, _(" líneas"))
        f.addRow("", self.logging)
        f.addRow(_("Carpeta:"), self.log_dir)
        f.addRow(_("Mostrar al abrir una ventana:"), self.load_lines)
        return w

    def _dcc(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        p = self.p
        self.dcc_dir = QLineEdit(p.dcc_download_dir)
        self.dcc_dir.setPlaceholderText(str(self.win.manager.dcc.download_dir()))
        pick = QPushButton("…")
        pick.setFixedWidth(36)
        pick.setStyleSheet("padding: 4px 0px;")
        pick.setToolTip(_("Elegir carpeta"))
        from PySide6.QtWidgets import QFileDialog
        pick.clicked.connect(lambda: self.dcc_dir.setText(
            QFileDialog.getExistingDirectory(self, _("Carpeta de descargas"), self.dcc_dir.text()) or self.dcc_dir.text()))
        row = QHBoxLayout()
        row.addWidget(self.dcc_dir)
        row.addWidget(pick)
        self.dcc_ip = QLineEdit(p.dcc_public_ip)
        self.dcc_ip.setPlaceholderText(_("automática (la de la conexión IRC)"))
        self.dcc_pmin = self._spin(p.dcc_port_min, 0, 65535)
        self.dcc_pmax = self._spin(p.dcc_port_max, 0, 65535)
        self.dcc_pmin.setSpecialValueText(_("cualquiera"))
        self.dcc_pmax.setSpecialValueText(_("cualquiera"))
        self.dcc_passive = self._check(_("Usar DCC pasivo (recomendado detrás de un router/NAT)"), p.dcc_passive)
        self.dcc_auto = self._check(_("Aceptar automáticamente los archivos que me envíen"), p.dcc_auto_accept)
        f.addRow(_("Carpeta de descargas:"), row)
        f.addRow(_("IP pública:"), self.dcc_ip)
        f.addRow(_("Puerto mínimo:"), self.dcc_pmin)
        f.addRow(_("Puerto máximo:"), self.dcc_pmax)
        f.addRow("", self.dcc_passive)
        f.addRow("", self.dcc_auto)
        note = QLabel(_("Para recibir conexiones directas detrás de un router, abre/redirige el rango de puertos "
                      "e indica tu IP pública, o usa el modo pasivo. Los archivos nunca sobrescriben otros existentes."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        f.addRow(note)
        from .upload_services import UploadServicesEditor
        self.upload_services = UploadServicesEditor(p.upload_services, self.win.manager.secrets)
        head = QLabel(_("Servicios de subida de archivos"))
        head.setStyleSheet("font-weight:600; margin-top:10px")
        f.addRow(head)
        f.addRow(self.upload_services)
        return w

    def _spelling(self) -> QWidget:
        from ...spell import AVAILABLE_LANGUAGES, SpellChecker
        w = QWidget()
        lay = QVBoxLayout(w)
        self.spell_on = self._check(_("Revisar la ortografía mientras escribo"), self.p.spell_check)
        lay.addWidget(self.spell_on)
        if not SpellChecker.available():
            lay.addWidget(QLabel(_("El corrector no está disponible: instala el paquete «pyspellchecker».")))
        lay.addWidget(QLabel(_("Idiomas:")))
        self.spell_langs = {}
        for code, name in AVAILABLE_LANGUAGES.items():
            c = self._check(name, code in self.p.spell_languages)
            self.spell_langs[code] = c
            lay.addWidget(c)
        note = QLabel(_("Clic derecho sobre una palabra subrayada para ver sugerencias o añadirla a tu diccionario. "
                      "Los nicks del canal, comandos, canales y enlaces no se revisan."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        lay.addWidget(note)
        lay.addStretch()
        return w

    def _shortcuts(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.sc_table = QTableWidget(len(ACTIONS), 2)
        self.sc_table.setHorizontalHeaderLabels([_("Acción"), _("Atajo")])
        self.sc_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.sc_table.setColumnWidth(1, 190)
        self.sc_table.verticalHeader().setVisible(False)
        self.sc_edits = {}
        for r, a in enumerate(ACTIONS):
            item = QTableWidgetItem(a.label)
            item.setFlags(item.flags() & ~Qt.ItemIsEditable)
            self.sc_table.setItem(r, 0, item)
            edit = QKeySequenceEdit(QKeySequence(shortcut_for(a.id, self.p.shortcuts)))
            self.sc_table.setCellWidget(r, 1, edit)
            self.sc_edits[a.id] = edit
        reset = QPushButton(_("Restaurar valores por defecto"))
        reset.clicked.connect(lambda: [e.setKeySequence(QKeySequence(a.default))
                                       for a in ACTIONS for i, e in self.sc_edits.items() if i == a.id])
        lay.addWidget(self.sc_table)
        lay.addWidget(reset)
        lay.addWidget(QLabel(_("Otros atajos: Tab completa nicks/comandos, ↑/↓ historial, Alt+1…9 ventanas, "
                             "Ctrl+B/I/U/K/O insertan negrita/cursiva/subrayado/color/reset.")))
        return w

    def _aliases(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(_("Un alias por línea: nombre = expansión. Variables: $1 $2 … $1- $* $nick $chan. "
                             "Usa «\\n» para encadenar varios comandos.")))
        escaped_nl = "\\n"
        text = "\n".join(k + " = " + v.replace("\n", escaped_nl) for k, v in sorted(self.cfg.aliases.items()))
        self.aliases = QPlainTextEdit(text)
        lay.addWidget(self.aliases)
        return w

    def _ignores(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.ign = QTableWidget(0, 2)
        self.ign.setHorizontalHeaderLabels([_("Máscara (nick!user@host)"), _("Tipos")])
        self.ign.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.ign.verticalHeader().setVisible(False)
        for r in self.cfg.ignores:
            self._add_ignore_row(r.mask, " ".join(r.types))
        row = QHBoxLayout()
        add = QPushButton(_("Añadir"))
        add.clicked.connect(lambda: self._add_ignore_row("nick!*@*", "all"))
        rem = QPushButton(_("Eliminar"))
        rem.clicked.connect(lambda: self.ign.removeRow(self.ign.currentRow()) if self.ign.currentRow() >= 0 else None)
        row.addWidget(add)
        row.addWidget(rem)
        row.addStretch()
        lay.addWidget(self.ign)
        lay.addLayout(row)
        lay.addWidget(QLabel(_("Tipos: ") + ", ".join(IGNORE_TYPES)))
        return w

    def _add_ignore_row(self, mask: str, types: str) -> None:
        r = self.ign.rowCount()
        self.ign.insertRow(r)
        self.ign.setItem(r, 0, QTableWidgetItem(mask))
        self.ign.setItem(r, 1, QTableWidgetItem(types))

    def _advanced(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        p = self.p
        self.ctcp_version = self._check(_("Responder a CTCP VERSION"), p.ctcp_version_reply)
        self.ctcp_system = self._check(_("Incluir el sistema operativo en la respuesta a VERSION"),
                                       p.ctcp_version_system)
        self.ctcp_system.setToolTip(_("Por ejemplo: {example}").format(example=sysinfo.version_reply(__version__, site=WEBSITE)))
        self.ctcp_version.toggled.connect(self.ctcp_system.setEnabled)
        self.ctcp_system.setEnabled(p.ctcp_version_reply)
        self.flood_burst = self._spin(p.flood_burst, 1, 50, _(" líneas"))
        self.flood_rate = QDoubleSpinBox()
        self.flood_rate.setRange(0.2, 20)
        self.flood_rate.setValue(p.flood_rate)
        self.flood_rate.setSuffix(_(" líneas/s"))
        self.plugins_autoload = self._check(_("Cargar al iniciar los plugins de la carpeta de plugins"),
                                            p.plugins_autoload)
        self.catalog_url = QLineEdit(p.plugin_catalog_url)
        f.addRow(_("Catálogo de plugins:"), self.catalog_url)
        self.plugin_auto = self._check(_("Actualizar solos los plugins del catálogo al iniciar"), p.plugin_auto_update)
        self.plugin_auto.setToolTip(_("Solo si la versión nueva no pide permisos nuevos; si los pide, xIRC te avisa "
                                      "y decides tú en Herramientas → Plugins → Catálogo."))
        f.addRow("", self.plugin_auto)
        f.addRow("", self.ctcp_version)
        f.addRow("", self.ctcp_system)
        f.addRow("", self.plugins_autoload)
        f.addRow(_("Ráfaga de envío permitida:"), self.flood_burst)
        f.addRow(_("Ritmo de envío sostenido:"), self.flood_rate)
        note = QLabel(_("El control de envío evita que el servidor te expulse por «flood». Los cambios se "
                      "aplican en la siguiente conexión."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        f.addRow(note)
        return w

    # -------------------------------------------------------------- save
    def _save(self) -> None:
        p = self.p
        try:
            datetime.now().strftime(self.ts_format.text() or "%H:%M")
        except ValueError:
            QMessageBox.warning(self, _("xIRC"), _("El formato de hora no es válido"))
            return
        photo = self.avatar_url.text().strip()
        if photo and not re.match(r"https://[^\s/?#]+\.[^\s/?#]+[^\s]*$", photo, re.I) or len(photo) > 400:
            QMessageBox.warning(self, _("xIRC"), _("La foto de perfil tiene que ser una dirección https://"))
            return
        aliases = {}
        for line in self.aliases.toPlainText().splitlines():
            if not line.strip():
                continue
            name, sep, body = line.partition("=")
            name = name.strip().lstrip("/").lower()
            if not sep or not name or " " in name or not body.strip():
                QMessageBox.warning(self, _("xIRC"), _('Alias no válido: {line}').format(line=line))
                return
            aliases[name] = body.strip().replace("\\n", "\n")
        ignores = []
        for r in range(self.ign.rowCount()):
            mask = (self.ign.item(r, 0).text() if self.ign.item(r, 0) else "").strip()
            types = (self.ign.item(r, 1).text() if self.ign.item(r, 1) else "all").split() or ["all"]
            if not mask:
                continue
            bad = [t for t in types if t not in IGNORE_TYPES]
            if bad or " " in mask:
                QMessageBox.warning(self, _("xIRC"), _('Regla de ignorado no válida: {mask} {x}').format(mask=mask, x=' '.join(types)))
                return
            ignores.append(IgnoreRule(mask, types))
        ip = self.dcc_ip.text().strip()
        if ip:
            from ...core.dcc import DccError, decode_ip
            try:
                decode_ip(ip)
            except DccError:
                QMessageBox.warning(self, _("xIRC"), _("La IP pública para DCC no es válida"))
                return
        if self.dcc_pmin.value() > self.dcc_pmax.value():
            QMessageBox.warning(self, _("xIRC"), _("El puerto DCC mínimo es mayor que el máximo"))
            return
        langs = [c for c, box in self.spell_langs.items() if box.isChecked()]
        if self.spell_on.isChecked() and not langs:
            QMessageBox.warning(self, _("xIRC"), _("Elige al menos un idioma para el corrector"))
            return
        shortcuts = {}
        seen = {}
        for aid, edit in self.sc_edits.items():
            seq = edit.keySequence().toString()
            if seq and seq in seen:
                QMessageBox.warning(self, _("xIRC"), _('El atajo {seq} está repetido').format(seq=seq))
                return
            if seq:
                seen[seq] = aid
            shortcuts[aid] = seq
        idents = []
        from ...config.settings import Identity, valid_nick
        for r in range(self.ident_table.rowCount()):
            vals = [(self.ident_table.item(r, c).text() if self.ident_table.item(r, c) else "").strip() for c in range(5)]
            if not valid_nick(vals[1]) or any(not valid_nick(n) for n in vals[2].split()):
                QMessageBox.warning(self, _("xIRC"), _('Identidad «{x}»: nick no válido').format(x=vals[0]))
                return
            iid = self._ident_ids[r] or None
            ident = Identity(name=vals[0] or vals[1], nick=vals[1], alt_nicks=vals[2].split(),
                             username=vals[3] or "xirc", realname=vals[4] or vals[1])
            if iid:
                ident.id = iid
            idents.append(ident)
        if self.lock.isChecked() and not p.app_lock_hash:
            QMessageBox.warning(self, _("xIRC"), _("Define primero la contraseña de bloqueo"))
            return
        if not self.lock.isChecked() and self.win.manager.history.encrypted and self.enc_history.isChecked():
            QMessageBox.warning(self, _("xIRC"), _("El historial está cifrado con la contraseña de bloqueo: "
                                                  "desactiva antes el cifrado del historial"))
            return
        if not self._apply_history_encryption():
            return
        p.theme = self.theme.currentData()
        p.accent_color = "" if self.accent_default.isChecked() else self.accent.text()
        p.language = self.language.currentData()
        p.compact_mode = self.compact.isChecked()
        p.ui_scale = self.scale.value()
        p.message_style = self.style.currentData()
        p.show_avatars = self.avatars.isChecked()
        p.avatar_url = self.avatar_url.text().strip()
        p.collapse_joinpart = self.collapse.isChecked()
        p.motd_display = self.motd.currentData()
        p.link_previews = self.previews.currentData()
        p.image_previews = self.image_previews.isChecked()
        p.preview_auto_known_only = self.preview_known.isChecked()
        p.send_typing = self.send_typing.isChecked()
        p.show_typing = self.show_typing.isChecked()
        p.emoji_completion = self.emoji.isChecked()
        p.app_lock = self.lock.isChecked()
        p.check_updates = self.updates.isChecked()
        p.update_channel = self.update_channel.currentData()
        p.update_repo = self.update_repo.text().strip()
        p.update_public_key = self.update_key.text().strip()
        p.crash_dialog = self.crash.isChecked()
        p.confirm_mass_actions = self.mass_confirm.isChecked()
        p.screen_reader_announce = self.sr.isChecked()
        p.kick_reasons = [l.strip() for l in self.kick_reasons.toPlainText().splitlines() if l.strip()]
        self.cfg.identities[:] = idents
        p.font_family = "" if self.font_default.isChecked() else self.font.currentFont().family()
        p.chat_monospace = self.chat_mono.isChecked()
        p.font_size = self.font_size.value()
        p.ui_font_size = self.ui_font_size.value()
        p.show_timestamps = self.timestamps.isChecked()
        p.timestamp_format = self.ts_format.text() or "%H:%M"
        p.nick_format = self.nick_format.text() if "{nick}" in self.nick_format.text() else "<{nick}>"
        p.header_format = self.header_format.text() if "{nick}" in self.header_format.text() else "[ {nick} ] - {time}"
        p.colored_nicks = self.colored_nicks.isChecked()
        p.show_mode_prefix = self.show_prefix.isChecked()
        p.render_irc_colors = self.irc_colors.isChecked()
        p.prefix_colors = dict(self._prefix_values)
        p.hide_joinpart = self.hide_joinpart.isChecked()
        p.autoscroll = self.autoscroll.isChecked()
        p.max_scrollback = self.scrollback.value()
        p.highlight_nick = self.highlight_nick.isChecked()
        p.highlight_words = self.highlight_words.text().split()
        p.confirm_multiline_paste = self.confirm_paste.isChecked()
        p.open_query_on_message = self.open_query.isChecked()
        p.focus_new_query = self.focus_query.isChecked()
        p.tab_completion_suffix = self.tab_suffix.text()
        p.quit_message = self.quit_msg.text()
        p.part_message = self.part_msg.text()
        p.away_message = self.away_msg.text()
        p.notify_highlight = self.n_hl.isChecked()
        p.notify_private = self.n_pm.isChecked()
        p.notify_only_unfocused = self.n_unfocused.isChecked()
        p.sound_highlight = self.s_hl.isChecked()
        p.sound_private = self.s_pm.isChecked()
        p.tray_icon = self.tray.isChecked()
        p.tray_icon_style = self.tray_style.currentData()
        p.minimize_to_tray = self.min_tray.isChecked()
        p.logging_enabled = self.logging.isChecked()
        p.load_scrollback_lines = self.load_lines.value()
        p.shortcuts = shortcuts
        p.ctcp_version_reply = self.ctcp_version.isChecked()
        p.ctcp_version_system = self.ctcp_system.isChecked()
        p.flood_burst = self.flood_burst.value()
        p.url_grabber = self.url_grabber.isChecked()
        p.dcc_download_dir = self.dcc_dir.text().strip()
        p.dcc_public_ip = ip
        p.dcc_port_min = self.dcc_pmin.value()
        p.dcc_port_max = self.dcc_pmax.value()
        p.dcc_passive = self.dcc_passive.isChecked()
        p.dcc_auto_accept = self.dcc_auto.isChecked()
        p.upload_services = self.upload_services.save()
        p.spell_check = self.spell_on.isChecked()
        p.spell_languages = langs or p.spell_languages
        p.plugin_catalog_url = self.catalog_url.text().strip() or p.plugin_catalog_url
        p.plugin_auto_update = self.plugin_auto.isChecked()
        p.plugins_autoload = self.plugins_autoload.isChecked()
        p.flood_rate = self.flood_rate.value()
        self.cfg.aliases.clear()
        self.cfg.aliases.update(aliases)
        self.cfg.ignores[:] = ignores
        self.win.manager.apply_preferences()
        self.win.apply_preferences()
        self.accept()
