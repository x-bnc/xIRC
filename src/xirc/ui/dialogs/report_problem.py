"""Help → Report a problem: a GitHub issue filled in with what you write and the facts that help to fix it
(versions and system). You read everything before it leaves; nothing is sent by xIRC itself: your browser
opens the issue page and you decide whether to submit it."""
from __future__ import annotations

import platform
import re
import urllib.parse

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit,
                               QVBoxLayout)

from ... import __version__
from ...core import sysinfo
from ...i18n import _

LOG_LINES = 40
MAX_URL_BODY = 6000           # GitHub refuses very long addresses


def system_facts() -> str:
    try:
        from PySide6 import __version__ as pyside
        from PySide6.QtCore import qVersion
        qt = f"PySide6 {pyside} / Qt {qVersion()}"
    except Exception:  # pragma: no cover
        qt = "Qt ?"
    return (f"xIRC v{__version__}\n{qt}\nPython {platform.python_version()}\n"
            f"System: {sysinfo.system_description()}")


def scrub(text: str) -> str:
    """Remove what may identify you from log lines: addresses, hosts, e-mails and anything after "password"."""
    text = re.sub(r"(?i)(pass(word)?|token|key|secret)\S*\s*[=:]\s*\S+", r"\1=***", text)
    text = re.sub(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", "***@***", text)
    text = re.sub(r"\b\d{1,3}(\.\d{1,3}){3}\b", "x.x.x.x", text)
    text = re.sub(r"\b[0-9a-f]{0,4}(:[0-9a-f]{0,4}){3,7}\b", "x:x::x", text, flags=re.I)
    def host(m: re.Match) -> str:
        name = m.group(0)
        return name if name.lower().startswith(("xirc.", "pyside6.", "qt.")) else "host.example"
    return re.sub(r"\b(?:[a-z0-9-]+\.)+(?:com|net|org|chat|io|dev|info|xyz|eu|[a-z]{2})\b", host, text,
                  flags=re.I)


class ReportProblemDialog(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Informar de un problema"))
        self.setMinimumSize(620, 480)
        self.title = QLineEdit()
        self.title.setPlaceholderText(_("En una frase: qué pasa"))
        self.what = QPlainTextEdit()
        self.what.setPlaceholderText(_("Qué hacías, qué esperabas que pasara y qué pasó. Si se repite, los pasos."))
        self.with_log = QCheckBox(_("Añadir las últimas líneas del registro de diagnóstico"))
        self.with_log.setToolTip(_("Sin direcciones, servidores ni correos (se sustituyen); revísalas abajo."))
        self.preview = QPlainTextEdit()
        self.preview.setReadOnly(True)
        self.with_log.toggled.connect(self._update)
        self.what.textChanged.connect(self._update)
        self.title.textChanged.connect(self._update)
        note = QLabel(_("Se abrirá la página de incidencias de GitHub con este texto en tu navegador: nada se envía "
                        "hasta que tú lo publiques allí. No incluye tus mensajes, nicks ni contraseñas."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        form = QFormLayout()
        form.addRow(_("Título:"), self.title)
        form.addRow(_("Descripción:"), self.what)
        form.addRow("", self.with_log)
        form.addRow(_("Se enviará:"), self.preview)
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.button(QDialogButtonBox.Ok).setText(_("Abrir en GitHub"))
        self.bb.button(QDialogButtonBox.Cancel).setText(_("Cancelar"))
        self.bb.accepted.connect(self._open)
        self.bb.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(note)
        lay.addWidget(self.bb)
        self._update()

    def _log_tail(self) -> str:
        try:
            lines = self.win.paths.app_log.read_text(encoding="utf-8", errors="replace").splitlines()[-LOG_LINES:]
        except OSError:
            return _("(no hay registro de diagnóstico)")
        return scrub("\n".join(lines))

    def body(self) -> str:
        parts = [self.what.toPlainText().strip() or "…", "", "**System**", "```", system_facts(), "```"]
        if self.with_log.isChecked():
            parts += ["", "**Log**", "```", self._log_tail(), "```"]
        return "\n".join(parts)

    def _update(self) -> None:
        self.preview.setPlainText(self.body())
        self.bb.button(QDialogButtonBox.Ok).setEnabled(bool(self.title.text().strip()))

    def url(self) -> str:
        repo = self.win.prefs.update_repo or "x-bnc/xIRC"
        body = self.body()
        if len(body) > MAX_URL_BODY:
            body = body[:MAX_URL_BODY] + "\n…"
        q = urllib.parse.urlencode({"title": self.title.text().strip(), "body": body})
        return f"https://github.com/{repo}/issues/new?{q}"

    def _open(self) -> None:
        QDesktopServices.openUrl(QUrl(self.url()))
        self.accept()
