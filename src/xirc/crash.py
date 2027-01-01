"""Crash reporting: a dialog with a report the user can read, copy or send.

The report contains the traceback, xIRC/Python/Qt versions and the operating
system. It never contains messages, nicks, servers or passwords, and nothing is
sent automatically: the user chooses to copy it or open a pre-filled issue.
"""
from __future__ import annotations

import logging
import platform
import sys
import traceback
import urllib.parse

from . import __version__
from .i18n import _

log = logging.getLogger("xirc.crash")


def build_report(exc_type, exc, tb) -> str:
    try:
        from PySide6 import __version__ as pyside
        from PySide6.QtCore import qVersion
        qt = f"PySide6 {pyside} / Qt {qVersion()}"
    except Exception:  # pragma: no cover
        qt = _("Qt desconocido")
    frames = traceback.format_exception(exc_type, exc, tb)
    # keep file names and line numbers, drop local paths outside the xirc package
    cleaned = []
    for line in frames:
        if 'File "' in line and "xirc" in line:
            start = line.find('File "') + 6
            end = line.find('"', start)
            path = line[start:end]
            idx = path.rfind("xirc")
            line = line[:start] + path[idx:] + line[end:]
        cleaned.append(line)
    return (f"xIRC v{__version__}\n{qt}\nPython {platform.python_version()} ({platform.python_implementation()})\n"
            f"System: {platform.system()} {platform.release()} {platform.machine()}\n\n" + "".join(cleaned))


def install_handler(repo_getter, enabled_getter) -> None:
    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        report = build_report(exc_type, exc, tb)
        log.error("Error no controlado:\n%s", report)
        if not enabled_getter():
            return
        try:
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices, QGuiApplication
            from PySide6.QtWidgets import QApplication, QMessageBox
            if QApplication.instance() is None:
                return
            box = QMessageBox(QMessageBox.Critical, _("xIRC — error inesperado"),
                              _("xIRC ha encontrado un error y ha seguido funcionando. Puedes revisar el informe "
                              "(no incluye mensajes, nicks ni contraseñas) y enviarlo para que se corrija."))
            box.setDetailedText(report)
            copy = box.addButton(_("Copiar informe"), QMessageBox.ActionRole)
            issue = box.addButton(_("Abrir incidencia en GitHub"), QMessageBox.ActionRole)
            box.addButton(_("Cerrar"), QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() is copy:
                QGuiApplication.clipboard().setText(report)
            elif box.clickedButton() is issue:
                title = urllib.parse.quote(_('Error: {name}: {x}').format(name=exc_type.__name__, x=str(exc)[:80]))
                body = urllib.parse.quote("```\n" + report[-5000:] + "\n```")
                QDesktopServices.openUrl(QUrl(f"https://github.com/{repo_getter()}/issues/new?title={title}&body={body}"))
        except Exception:  # never crash inside the crash handler
            log.exception("Fallo mostrando el informe de error")
    sys.excepthook = hook
