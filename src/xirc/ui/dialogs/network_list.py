"""Network list ("Lista de redes"): add, edit, remove and connect networks."""
from __future__ import annotations

import copy
import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QVBoxLayout)

from ...config.settings import NetworkConfig, ServerEntry
from .network_edit import NetworkEditDialog
from ...i18n import _


class NetworkListDialog(QDialog):
    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self.win = window
        self.manager = window.manager
        self.setWindowTitle(_("Lista de redes — xIRC"))
        self.setMinimumSize(520, 440)
        lay = QVBoxLayout(self)
        nick_row = QHBoxLayout()
        nick_row.addWidget(QLabel(_("Nick para redes nuevas:")))
        self.nick = QLineEdit(window.manager.config.networks[0].nick if window.manager.config.networks else "")
        nick_row.addWidget(self.nick)
        apply_nick = QPushButton(_("Aplicar a todas"))
        apply_nick.clicked.connect(self._apply_nick)
        nick_row.addWidget(apply_nick)
        lay.addLayout(nick_row)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(_("Filtrar redes…"))
        self.filter.textChanged.connect(self._refresh)
        lay.addWidget(self.filter)
        body = QHBoxLayout()
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _u: self._connect())
        body.addWidget(self.list, 1)
        col = QVBoxLayout()
        for label, slot in (("Conectar", self._connect), ("Añadir", self._add), ("Editar…", self._edit),
                            ("Duplicar", self._duplicate), ("Eliminar", self._remove)):
            b = QPushButton(label)
            b.clicked.connect(slot)
            if label == "Conectar":
                b.setDefault(True)
            col.addWidget(b)
        col.addStretch()
        close = QPushButton(_("Cerrar"))
        close.clicked.connect(self.accept)
        col.addWidget(close)
        body.addLayout(col)
        lay.addLayout(body)
        self._refresh()

    def _refresh(self) -> None:
        sel = self._selected()
        self.list.clear()
        flt = self.filter.text().lower()
        for n in self.manager.config.networks:
            if n.bnc_parent:
                continue  # networks discovered through an xBNC account are managed by that account
            if flt and flt not in n.name.lower():
                continue
            host = n.servers[0].host if n.servers else "sin servidor"
            kind = "  [xBNC]" if n.kind == "xbnc" else ""
            item = QListWidgetItem(f"{n.name}{kind}    —  {host}{'   ⏻' if n.autoconnect else ''}")
            item.setData(Qt.UserRole, n.id)
            self.list.addItem(item)
            if sel and n.id == sel.id:
                self.list.setCurrentItem(item)
        if self.list.currentRow() < 0 and self.list.count():
            self.list.setCurrentRow(0)

    def _selected(self) -> NetworkConfig | None:
        item = self.list.currentItem() if hasattr(self, "list") else None
        return self.manager.config.network(item.data(Qt.UserRole)) if item else None

    def _apply_nick(self) -> None:
        from ...config.settings import valid_nick
        nick = self.nick.text().strip()
        if not valid_nick(nick):
            QMessageBox.warning(self, _("xIRC"), _("Nick no válido"))
            return
        for n in self.manager.config.networks:
            n.nick = nick
        self.manager.save_config()

    def _connect(self) -> None:
        n = self._selected()
        if n:
            self.win.connect_network(n.id)
            self.accept()

    def _add(self) -> None:
        nick = self.nick.text().strip() or "xirc_user"
        n = NetworkConfig(name="Nueva red", servers=[ServerEntry("irc.example.org", 6697, True)], nick=nick)
        dlg = NetworkEditDialog(n, self.manager.secrets, self, self.manager.config.identities, self.manager.known_hosts)
        if dlg.exec():
            self.manager.config.networks.append(n)
            self.manager.save_config()
            self._refresh()

    def _edit(self) -> None:
        n = self._selected()
        if not n:
            return
        if NetworkEditDialog(n, self.manager.secrets, self, self.manager.config.identities, self.manager.known_hosts).exec():
            self.manager.update_network(n)
            self.manager.save_config()
            self.win.network_renamed(n.id)
            self._refresh()

    def _duplicate(self) -> None:
        n = self._selected()
        if not n:
            return
        d = copy.deepcopy(n)
        d.id = uuid.uuid4().hex[:12]
        d.name = n.name + " (copia)"
        d.has_auth_password = d.has_server_password = False
        self.manager.config.networks.append(d)
        self.manager.save_config()
        self._refresh()

    def _remove(self) -> None:
        n = self._selected()
        if not n:
            return
        if QMessageBox.question(self, _("xIRC"), f"¿Eliminar la red «{n.name}» y sus contraseñas guardadas?") \
                != QMessageBox.Yes:
            return
        self.manager.remove_network(n.id)
        self.manager.config.networks = [x for x in self.manager.config.networks if x.id != n.id]
        self.manager.save_config()
        self.win.network_removed(n.id)
        self._refresh()
