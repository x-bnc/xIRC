"""Theme gallery, editor, import and export."""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ..theme import (BUILTIN, COLOR_FIELDS, COLOR_LABELS, Colors, all_themes, load_custom_themes, theme_dir, theme_label,
                     theme_from_json, theme_to_json)
from ...i18n import _


def _swatch(c: Colors) -> str:
    cells = "".join(f'<td style="background:{x}" width="14">&nbsp;</td>'
                    for x in (c.window, c.base, c.accent, c.text, c.link, c.join, c.part))
    return f"<table cellspacing='1'><tr>{cells}</tr></table>"


class ThemeDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.dir = theme_dir(window.paths.config)
        self.setWindowTitle(_("Temas — xIRC"))
        self.resize(820, 560)
        self.list = QListWidget()
        self.list.currentItemChanged.connect(self._load_selected)
        self.name = QLineEdit()
        self.dark = QCheckBox(_("Tema oscuro (usa el logotipo para fondo oscuro)"))
        self.buttons: dict[str, QPushButton] = {}
        form = QFormLayout()
        form.addRow(_("Nombre:"), self.name)
        form.addRow("", self.dark)
        for f in COLOR_FIELDS:
            b = QPushButton()
            b.setFixedWidth(120)
            b.clicked.connect(lambda _u=False, key=f: self._pick(key))
            self.buttons[f] = b
            form.addRow(_(COLOR_LABELS.get(f, f)) + ":", b)
        holder = QWidget()
        holder.setLayout(form)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        b_apply = QPushButton(_("Usar este tema"))
        b_apply.setDefault(True)
        b_save = QPushButton(_("Guardar como tema propio"))
        b_import = QPushButton(_("Importar…"))
        b_export = QPushButton(_("Exportar…"))
        b_delete = QPushButton(_("Eliminar"))
        b_apply.clicked.connect(self._apply)
        b_save.clicked.connect(self._save)
        b_import.clicked.connect(self._import)
        b_export.clicked.connect(self._export)
        b_delete.clicked.connect(self._delete)
        left = QVBoxLayout()
        left.addWidget(QLabel(_("Galería")))
        left.addWidget(self.list)
        for b in (b_import, b_export, b_delete):
            left.addWidget(b)
        right = QVBoxLayout()
        right.addWidget(scroll)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(b_save)
        row.addWidget(b_apply)
        right.addLayout(row)
        lay = QHBoxLayout(self)
        lay.addLayout(left, 1)
        lay.addLayout(right, 2)
        self.values: dict[str, str] = {}
        self._fill()

    def _fill(self) -> None:
        load_custom_themes(self.dir)
        self.list.clear()
        for tid, c in all_themes().items():
            it = QListWidgetItem(theme_label(c) + ("" if tid in BUILTIN else _("  (propio)")))
            it.setData(Qt.UserRole, tid)
            self.list.addItem(it)
            if tid == self.win.prefs.theme:
                self.list.setCurrentItem(it)

    def _load_selected(self, item, _prev=None) -> None:
        if item is None:
            return
        c = all_themes()[item.data(Qt.UserRole)]
        self.name.setText(c.name)
        self.dark.setChecked(c.dark)
        self.values = {f: getattr(c, f) for f in COLOR_FIELDS}
        self.palette_nicks = list(c.nick_palette)
        for f, b in self.buttons.items():
            self._paint(b, self.values[f])

    @staticmethod
    def _paint(b: QPushButton, color: str) -> None:
        text = "#000000" if QColor(color).lightnessF() > 0.55 else "#ffffff"
        b.setText(color)
        b.setStyleSheet(f"background:{color}; color:{text};")

    def _pick(self, key: str) -> None:
        c = QColorDialog.getColor(QColor(self.values.get(key, "#000000")), self)
        if c.isValid():
            self.values[key] = c.name()
            self._paint(self.buttons[key], c.name())

    def _current(self) -> Colors:
        data = {"name": self.name.text().strip() or _("Tema propio"), "dark": self.dark.isChecked(), **self.values,
                "nick_palette": getattr(self, "palette_nicks", [])}
        return theme_from_json(data)

    def _apply(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        tid = item.data(Qt.UserRole)
        c = all_themes()[tid]
        if self._current() != c:
            if QMessageBox.question(self, _("xIRC"), _("Has cambiado colores. ¿Guardarlo como tema propio y usarlo?")) \
                    != QMessageBox.Yes:
                return
            tid = self._save()
            if not tid:
                return
        self.win.prefs.theme = tid
        self.win.prefs.accent_color = ""
        self.win.manager.apply_preferences()
        self.win.apply_preferences()

    def _save(self) -> str | None:
        c = self._current()
        slug = re.sub(r"[^a-z0-9_-]+", "-", c.name.lower()).strip("-") or "theme"
        self.dir.mkdir(parents=True, exist_ok=True)
        (self.dir / f"{slug}.json").write_text(json.dumps(theme_to_json(c), indent=2, ensure_ascii=False),
                                               encoding="utf-8")
        self._fill()
        tid = "custom:" + slug
        for i in range(self.list.count()):
            if self.list.item(i).data(Qt.UserRole) == tid:
                self.list.setCurrentRow(i)
        return tid

    def _import(self) -> None:
        path, _u = QFileDialog.getOpenFileName(self, _("Importar tema"), "", _("Tema xIRC (*.json)"))
        if not path:
            return
        try:
            c = theme_from_json(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError) as exc:
            QMessageBox.warning(self, _("xIRC"), _('No es un tema válido: {exc}').format(exc=exc))
            return
        self.name.setText(c.name)
        self.dark.setChecked(c.dark)
        self.values = {f: getattr(c, f) for f in COLOR_FIELDS}
        self.palette_nicks = list(c.nick_palette)
        self._save()

    def _export(self) -> None:
        c = self._current()
        path, _u = QFileDialog.getSaveFileName(self, _("Exportar tema"), f"{c.name}.json", _("Tema xIRC (*.json)"))
        if path:
            Path(path).write_text(json.dumps(theme_to_json(c), indent=2, ensure_ascii=False), encoding="utf-8")

    def _delete(self) -> None:
        item = self.list.currentItem()
        if item is None:
            return
        tid = item.data(Qt.UserRole)
        if tid in BUILTIN:
            QMessageBox.information(self, _("xIRC"), _("Los temas incluidos no se pueden eliminar"))
            return
        (self.dir / (tid.split(":", 1)[1] + ".json")).unlink(missing_ok=True)
        if self.win.prefs.theme == tid:
            self.win.prefs.theme = "dark"
            self.win.manager.apply_preferences()
            self.win.apply_preferences()
        self._fill()
