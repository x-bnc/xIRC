"""Application lock: a password (stored as a scrypt hash) required to show xIRC."""
from __future__ import annotations

import hashlib
import hmac
import os
import time

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QVBoxLayout
from ...i18n import _


def hash_password(password: str, salt: bytes | None = None) -> tuple[str, str]:
    salt = salt or os.urandom(16)
    h = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return h.hex(), salt.hex()


def check_password(password: str, hash_hex: str, salt_hex: str) -> bool:
    try:
        h, _u = hash_password(password, bytes.fromhex(salt_hex))
    except ValueError:
        return False
    return hmac.compare_digest(h, hash_hex)


class LockDialog(QDialog):
    def __init__(self, prefs, parent=None, logo=None):
        super().__init__(parent)
        self.prefs = prefs
        self.password = ""
        self.setWindowTitle(_("xIRC bloqueado"))
        self.setModal(True)
        self.failures = 0
        lay = QVBoxLayout(self)
        if logo is not None:
            l = QLabel()
            l.setPixmap(logo)
            l.setAlignment(Qt.AlignCenter)
            lay.addWidget(l)
        lay.addWidget(QLabel(_("Escribe la contraseña de bloqueo para abrir xIRC:")))
        self.pw = QLineEdit()
        self.pw.setEchoMode(QLineEdit.Password)
        self.pw.returnPressed.connect(self._try)
        lay.addWidget(self.pw)
        self.msg = QLabel("")
        self.msg.setObjectName("muted")
        lay.addWidget(self.msg)
        row = QHBoxLayout()
        quit_b = QPushButton(_("Salir"))
        quit_b.clicked.connect(self.reject)
        ok = QPushButton(_("Desbloquear"))
        ok.setDefault(True)
        ok.clicked.connect(self._try)
        row.addWidget(quit_b)
        row.addStretch()
        row.addWidget(ok)
        lay.addLayout(row)

    def _try(self) -> None:
        if check_password(self.pw.text(), self.prefs.app_lock_hash, self.prefs.app_lock_salt):
            self.password = self.pw.text()
            self.accept()
            return
        self.failures += 1
        self.pw.clear()
        delay = min(30, 2 ** self.failures // 2)
        self.msg.setText(_('Contraseña incorrecta. Espera {delay} s.').format(delay=delay) if delay else _("Contraseña incorrecta."))
        if delay:
            self.setEnabled(False)
            from PySide6.QtCore import QTimer
            QTimer.singleShot(delay * 1000, lambda: (self.setEnabled(True), self.pw.setFocus()))


def ask_password(parent, prefs, text: str) -> str | None:
    """Ask for the current lock password; None if cancelled or wrong."""
    from PySide6.QtWidgets import QInputDialog
    pw, ok = QInputDialog.getText(parent, _("xIRC"), text, QLineEdit.Password)
    if not ok:
        return None
    if not check_password(pw, prefs.app_lock_hash, prefs.app_lock_salt):
        QMessageBox.warning(parent, _("xIRC"), _("Contraseña incorrecta"))
        return None
    return pw


def set_lock_password(parent, prefs) -> str:
    """Ask for a new lock password; returns it ("" if cancelled)."""
    from PySide6.QtWidgets import QInputDialog
    pw1, ok = QInputDialog.getText(parent, _("xIRC"), _("Nueva contraseña de bloqueo (mín. 6 caracteres):"),
                                   QLineEdit.Password)
    if not ok:
        return ""
    if len(pw1) < 6:
        QMessageBox.warning(parent, _("xIRC"), _("La contraseña debe tener al menos 6 caracteres"))
        return ""
    pw2, ok = QInputDialog.getText(parent, _("xIRC"), _("Repite la contraseña:"), QLineEdit.Password)
    if not ok or pw1 != pw2:
        QMessageBox.warning(parent, _("xIRC"), _("Las contraseñas no coinciden"))
        return ""
    prefs.app_lock_hash, prefs.app_lock_salt = hash_password(pw1)
    prefs.app_lock = True
    return pw1
