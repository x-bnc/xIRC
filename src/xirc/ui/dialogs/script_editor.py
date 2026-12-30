"""Script editor (Alt+R): edit the mIRC-style scripts and apply them without restarting."""
from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QRegularExpression, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QInputDialog, QLabel, QListWidget, QMessageBox, QPlainTextEdit,
                               QPushButton, QSplitter, QVBoxLayout, QWidget)

from ...core.mscript import parse_script
from ...i18n import _


class ScriptHighlighter(QSyntaxHighlighter):
    def __init__(self, doc, colors):
        super().__init__(doc)

        def fmt(color, bold=False, italic=False):
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Bold)
            if italic:
                f.setFontItalic(True)
            return f
        self.rules = [
            (QRegularExpression(r"\b(alias|on|if|elseif|else|while|var|set|unset|inc|dec|return|halt|echo|timer\w*)\b",
                                QRegularExpression.CaseInsensitiveOption), fmt(colors.accent, bold=True)),
            (QRegularExpression(r"\$\$?[A-Za-z0-9_*.\-]+"), fmt(colors.link)),
            (QRegularExpression(r"%[A-Za-z0-9_.\-]+"), fmt(colors.self_nick)),
            (QRegularExpression(r"[{}()|]"), fmt(colors.muted, bold=True)),
            (QRegularExpression(r"^\s*;.*$"), fmt(colors.muted, italic=True)),
        ]

    def highlightBlock(self, text: str) -> None:
        for rx, f in self.rules:
            it = rx.globalMatch(text)
            while it.hasNext():
                m = it.next()
                self.setFormat(m.capturedStart(), m.capturedLength(), f)


class ScriptEditor(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.engine = window.manager.scripts
        self.setWindowTitle(_("Editor de scripts — xIRC"))
        self.resize(980, 640)
        self.files = QListWidget()
        self.files.currentTextChanged.connect(self._open)
        self.editor = QPlainTextEdit()
        f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        f.setPointSize(max(9, window.prefs.font_size))
        self.editor.setFont(f)
        self.editor.setTabStopDistance(self.editor.fontMetrics().horizontalAdvance(" ") * 2)
        self.hl = ScriptHighlighter(self.editor.document(), window.colors)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setObjectName("muted")
        b_new = QPushButton(_("Nuevo archivo"))
        b_del = QPushButton(_("Eliminar archivo"))
        b_check = QPushButton(_("Comprobar"))
        b_save = QPushButton(_("Guardar y aplicar"))
        b_save.setDefault(True)
        b_help = QPushButton(_("Ayuda"))
        b_new.clicked.connect(self._new)
        b_del.clicked.connect(self._delete)
        b_check.clicked.connect(self._check)
        b_save.clicked.connect(self._save)
        b_help.clicked.connect(self._help)
        left = QWidget()
        ll = QVBoxLayout(left)
        ll.setContentsMargins(0, 0, 0, 0)
        ll.addWidget(QLabel(_("Archivos (.xrc / .mrc)")))
        ll.addWidget(self.files)
        ll.addWidget(b_new)
        ll.addWidget(b_del)
        split = QSplitter()
        split.addWidget(left)
        split.addWidget(self.editor)
        split.setStretchFactor(1, 1)
        split.setSizes([200, 760])
        row = QHBoxLayout()
        row.addWidget(b_help)
        row.addWidget(self.status, 1)
        row.addWidget(b_check)
        row.addWidget(b_save)
        lay = QVBoxLayout(self)
        lay.addWidget(split)
        lay.addLayout(row)
        self.current: Path | None = None
        self._refresh_files()

    def _refresh_files(self, select: str | None = None) -> None:
        self.engine.ensure_default()
        self.files.blockSignals(True)
        self.files.clear()
        for p in self.engine.script_files():
            self.files.addItem(p.name)
        self.files.blockSignals(False)
        target = select or (self.current.name if self.current else "aliases.xrc")
        items = self.files.findItems(target, Qt.MatchExactly)
        if items:
            self.files.setCurrentItem(items[0])
            self._open(target)
        elif self.files.count():
            self.files.setCurrentRow(0)
            self._open(self.files.item(0).text())

    def _open(self, name: str) -> None:
        if not name or self.engine.directory is None:
            return
        if self.current and self.editor.document().isModified() and self.current.name != name:
            if QMessageBox.question(self, _("xIRC"), _('¿Guardar los cambios de {name}?').format(name=self.current.name)) == QMessageBox.Yes:
                self._write()
        self.current = self.engine.directory / name
        try:
            self.editor.setPlainText(self.current.read_text(encoding="utf-8"))
        except OSError as exc:
            self.editor.setPlainText("")
            self.status.setText(_('No se pudo leer: {exc}').format(exc=exc))
        self.editor.document().setModified(False)
        self._check()

    def _write(self) -> bool:
        if not self.current:
            return False
        try:
            self.current.write_text(self.editor.toPlainText(), encoding="utf-8")
            self.editor.document().setModified(False)
            return True
        except OSError as exc:
            QMessageBox.warning(self, _("xIRC"), _('No se pudo guardar: {exc}').format(exc=exc))
            return False

    def _check(self) -> list[str]:
        sc = parse_script(self.editor.toPlainText(), self.current.name if self.current else "")
        if sc.errors:
            self.status.setText("⚠ " + " · ".join(sc.errors[:3]))
        else:
            self.status.setText(_('Correcto: {n_aliases} alias y {n_events} eventos').format(n_aliases=len(sc.aliases), n_events=len(sc.events)))
        return sc.errors

    def _save(self) -> None:
        errors = self._check()
        if errors and QMessageBox.question(self, _("xIRC"), _("El script tiene errores:\n\n") + "\n".join(errors[:8]) +
                                           _("\n\n¿Guardarlo igualmente? Las partes con errores no se cargarán.")) \
                != QMessageBox.Yes:
            return
        if self._write():
            self.win.manager.reload_scripts()
            self.status.setText(self.status.text() + _(" — guardado y aplicado"))

    def _new(self) -> None:
        name, ok = QInputDialog.getText(self, _("xIRC"), _("Nombre del archivo:"), text="mis_scripts.xrc")
        name = name.strip()
        if not ok or not name:
            return
        if not re.fullmatch(r"[\w\- ]+\.(xrc|mrc)", name):
            QMessageBox.warning(self, _("xIRC"), _("Usa un nombre simple terminado en .xrc o .mrc"))
            return
        p = self.engine.directory / name
        if not p.exists():
            p.write_text(_("; Nuevo script de xIRC\n"), encoding="utf-8")
        self._refresh_files(name)

    def _delete(self) -> None:
        if not self.current:
            return
        if QMessageBox.question(self, _("xIRC"), _('¿Eliminar {name}? No se puede deshacer.').format(name=self.current.name)) != QMessageBox.Yes:
            return
        self.current.unlink(missing_ok=True)
        self.current = None
        self.win.manager.reload_scripts()
        self._refresh_files()

    def _help(self) -> None:
        doc = Path(__file__).resolve().parents[4] / "docs" / "SCRIPTING.md"
        if doc.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(doc)))
        else:
            QMessageBox.information(self, _("xIRC"), _("Guía de scripting: docs/SCRIPTING.md en el paquete de xIRC.\n\n"
                                    "Resumen: alias nombre { comandos } · on *:TEXT:patrón:#:{ … } · "
                                    "if (…) { } elseif (…) { } else { } · var %x = … · $1 $2- $nick $chan $me"))

    def closeEvent(self, e) -> None:
        if self.editor.document().isModified():
            r = QMessageBox.question(self, _("xIRC"), _("Hay cambios sin guardar. ¿Guardar y aplicar?"),
                                     QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
            if r == QMessageBox.Cancel:
                e.ignore()
                return
            if r == QMessageBox.Yes:
                self._save()
        super().closeEvent(e)
