"""Editor for the user's file upload services."""
from __future__ import annotations

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMessageBox, QPushButton, QVBoxLayout, QWidget)

from ...core.upload_services import UploadService
from ...i18n import _


def token_owner(name: str) -> str:
    return "upload:" + name


class ServiceDialog(QDialog):
    def __init__(self, parent, service: UploadService | None, token: str):
        super().__init__(parent)
        self.setWindowTitle(_("Servicio de subida"))
        s = service or UploadService("", "https://")
        f = QFormLayout(self)
        self.name = QLineEdit(s.name)
        self.url = QLineEdit(s.url)
        self.field = QLineEdit(s.field)
        self.mode = QComboBox()
        for key, label in (("text", _("La dirección viene en el texto de la respuesta")),
                           ("location", _("La dirección viene en la cabecera Location")),
                           ("json", _("La dirección viene en un campo JSON"))):
            self.mode.addItem(label, key)
        mode, _sep, jkey = s.response.partition(":")
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.jkey = QLineEdit(jkey)
        self.jkey.setPlaceholderText("data.url")
        self.header = QLineEdit(s.header)
        self.header.setPlaceholderText("Authorization")
        self.token = QLineEdit(token)
        self.token.setEchoMode(QLineEdit.Password)
        self.token.setPlaceholderText(_("opcional; se guarda en el almacén seguro del sistema"))
        f.addRow(_("Nombre:"), self.name)
        f.addRow(_("Dirección (https):"), self.url)
        f.addRow(_("Campo del archivo:"), self.field)
        f.addRow(_("Respuesta:"), self.mode)
        f.addRow(_("Campo JSON:"), self.jkey)
        f.addRow(_("Cabecera de autenticación:"), self.header)
        f.addRow(_("Valor (token):"), self.token)
        self.mode.currentIndexChanged.connect(lambda: self.jkey.setEnabled(self.mode.currentData() == "json"))
        self.jkey.setEnabled(self.mode.currentData() == "json")
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        f.addRow(bb)
        self.result_service: UploadService | None = None

    def _ok(self) -> None:
        mode = self.mode.currentData()
        resp = f"json:{self.jkey.text().strip()}" if mode == "json" else mode
        s = UploadService(self.name.text().strip(), self.url.text().strip(), self.field.text().strip() or "file",
                          resp, self.header.text().strip())
        err = s.validate()
        if err:
            QMessageBox.warning(self, _("Servicio de subida"), _(err))
            return
        self.result_service = s
        self.accept()


class UploadServicesEditor(QWidget):
    """List with add/edit/remove; tokens are kept in the secret store."""

    def __init__(self, services: list[dict], secrets, parent=None):
        super().__init__(parent)
        self.secrets = secrets
        self.services = [UploadService.from_dict(d) for d in services]
        self.tokens: dict[str, str | None] = {}       # name -> new token ("" = delete), applied on save
        self.removed: set[str] = set()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.list = QListWidget()
        self.list.setMaximumHeight(120)
        lay.addWidget(self.list)
        row = QHBoxLayout()
        for text, fn in ((_("Añadir…"), self._add), (_("Editar…"), self._edit), (_("Quitar"), self._remove)):
            b = QPushButton(text)
            b.clicked.connect(fn)
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        note = QLabel(_("Servicios web propios o de terceros que aceptan archivos por HTTPS. Aparecen en el botón "
                        "de subir archivo junto a la subida del servidor (si tu servidor la ofrece). Revisa las "
                        "condiciones del servicio: los archivos quedan públicos para quien tenga el enlace."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        lay.addWidget(note)
        self._refresh()

    def _refresh(self) -> None:
        self.list.clear()
        for s in self.services:
            QListWidgetItem(f"{s.name} — {s.url}", self.list)

    def _token(self, name: str) -> str:
        if name in self.tokens:
            return self.tokens[name] or ""
        return self.secrets.get(token_owner(name), "upload_token") or ""

    def _add(self) -> None:
        d = ServiceDialog(self, None, "")
        if d.exec() and d.result_service:
            if any(s.name == d.result_service.name for s in self.services):
                QMessageBox.warning(self, _("Servicio de subida"), _("Ya existe un servicio con ese nombre"))
                return
            self.services.append(d.result_service)
            self.tokens[d.result_service.name] = d.token.text()
            self._refresh()

    def _edit(self) -> None:
        i = self.list.currentRow()
        if i < 0:
            return
        old = self.services[i]
        d = ServiceDialog(self, old, self._token(old.name))
        if d.exec() and d.result_service:
            if d.result_service.name != old.name:
                self.removed.add(old.name)
            self.services[i] = d.result_service
            self.tokens[d.result_service.name] = d.token.text()
            self._refresh()

    def _remove(self) -> None:
        i = self.list.currentRow()
        if i >= 0:
            self.removed.add(self.services.pop(i).name)
            self._refresh()

    def save(self) -> list[dict]:
        names = {s.name for s in self.services}
        for name in self.removed - names:
            self.secrets.delete(token_owner(name), "upload_token")
        for name, tok in self.tokens.items():
            if name not in names:
                continue
            if tok:
                self.secrets.set(token_owner(name), "upload_token", tok)
            else:
                self.secrets.delete(token_owner(name), "upload_token")
        return [s.to_dict() for s in self.services]
