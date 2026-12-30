"""Network list ("Lista de redes"): add, edit, remove and connect networks."""
from __future__ import annotations

import copy
import uuid

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu,
                               QMessageBox, QPushButton, QVBoxLayout)

from ...config.settings import NETWORK_PRESETS, NetworkConfig, ServerEntry, network_from_preset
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
        for key, label, slot in (("connect", _("Conectar"), self._connect), ("add", _("Añadir"), self._add),
                                 ("known", _("Red conocida…"), None), ("xbnc", _("Añadir xBNC…"), self._add_xbnc),
                                 ("edit", _("Editar…"), self._edit), ("dup", _("Duplicar"), self._duplicate),
                                 ("remove", _("Eliminar"), self._remove)):
            b = QPushButton(label)
            if slot is not None:
                b.clicked.connect(slot)
            if key == "connect":
                b.setDefault(True)
            if key == "known":
                menu = QMenu(b)
                for p in NETWORK_PRESETS:
                    act = menu.addAction(f"{p.name}   ({p.host}/{'+' if p.tls else ''}{p.port})")
                    act.triggered.connect(lambda _c=False, p=p: self._add_preset(p))
                b.setMenu(menu)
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
            if n.servers:
                s0 = n.servers[0]
                host = f"{s0.host}/{'+' if s0.tls else ''}{s0.port}"
            else:
                host = _("sin servidor")
            kind = "  [xBNC]" if n.kind == "xbnc" and "xbnc" not in n.name.lower() else ""
            item = QListWidgetItem(f"{n.name}{kind}    —  {host}{'   ⏻' if n.autoconnect else ''}")
            item.setToolTip(_("Conexión cifrada (SSL/TLS)") if n.servers and n.servers[0].tls else
                            _("Conexión sin cifrar"))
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
        n = NetworkConfig(name=_("Nueva red"), servers=[ServerEntry("irc.example.org", 6697, True)], nick=nick)
        dlg = NetworkEditDialog(n, self.manager.secrets, self, self.manager.config.identities, self.manager.known_hosts)
        if dlg.exec():
            self.manager.config.networks.append(n)
            self.manager.save_config()
            self._refresh()

    def _add_preset(self, p) -> None:
        nick = self.nick.text().strip() or "xirc_user"
        n = network_from_preset(p, nick=nick)
        if p.auth in ("sasl_plain", "nickserv", "service", "undernet_loc"):
            n.auth_method = "none"     # chosen in the editor once there is an account and a password
        dlg = NetworkEditDialog(n, self.manager.secrets, self, self.manager.config.identities, self.manager.known_hosts,
                                suggested_auth=p.auth)
        if dlg.exec():
            self.manager.config.networks.append(n)
            self.manager.save_config()
            self._refresh()

    def _add_xbnc(self) -> None:
        from .xbnc_setup import XbncSetupDialog
        dlg = XbncSetupDialog(self.manager, self)
        if dlg.exec():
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
        d.name = n.name + _(" (copia)")
        d.has_auth_password = d.has_server_password = False
        self.manager.config.networks.append(d)
        self.manager.save_config()
        self._refresh()

    def _remove(self) -> None:
        n = self._selected()
        if not n:
            return
        if QMessageBox.question(self, _("xIRC"), _("¿Eliminar la red «{name}» y sus contraseñas guardadas?").format(
                name=n.name)) \
                != QMessageBox.Yes:
            return
        self.manager.remove_network(n.id)
        self.manager.config.networks = [x for x in self.manager.config.networks if x.id != n.id]
        self.manager.save_config()
        self.win.network_removed(n.id)
        self._refresh()
