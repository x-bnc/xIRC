"""My xBNC: every xBNC connection, grouped by account (a user on a server), with its networks.

A connection is one panel line, ``/server host +port user/network@device:password``: one user on one server,
one network, from one device. Someone can have many: several servers, several users, several networks. The
password belongs to the user, so it is changed once for the whole account.
"""
from __future__ import annotations

import copy
import uuid

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox,
                               QPlainTextEdit, QPushButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from ...core import xbnc
from ...core.events import ConnState
from ...i18n import _
from .network_edit import NetworkEditDialog


def count_connections(n: int) -> str:
    return _("1 conexión") if n == 1 else _("{n} conexiones").format(n=n)


def count_accounts(n: int) -> str:
    return _("1 cuenta") if n == 1 else _("{n} cuentas").format(n=n)


def added_summary(created: int, updated: int) -> str:
    """Status text after adding connections, with the singular and the plural right."""
    new = _("1 conexión nueva") if created == 1 else _("{n} conexiones nuevas").format(n=created)
    upd = _("1 actualizada") if updated == 1 else _("{n} actualizadas").format(n=updated)
    return _("xBNC: {new}, {updated}").format(new=new, updated=upd)

class PasteConnectionsDialog(QDialog):
    """Paste one or more panel lines; every row is checked before anything is added."""

    EXAMPLE = ("/server bnc.example.com +6697 alice/ExampleNet@xirc:password\n"
               "/server bnc.example.com +6697 alice/SecondNet@xirc:password\n"
               "/server other.example.net +7000 bob/ThirdNet@xirc:another-password")

    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle(_("Pegar conexiones de xBNC"))
        self.setMinimumSize(760, 520)
        self.result: tuple[list, list] = ([], [])
        lay = QVBoxLayout(self)
        intro = QLabel(_("Pega una línea por conexión, tal como la da el panel de xBNC en «Conecta tu cliente IRC». "
                         "Puedes mezclar servidores, usuarios, redes y dispositivos."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText(self.EXAMPLE)
        mono = QFont("monospace")
        mono.setStyleHint(QFont.Monospace)
        self.text.setFont(mono)
        self.text.textChanged.connect(self._check)
        lay.addWidget(self.text, 2)
        self.check_label = QLabel()
        lay.addWidget(self.check_label)
        self.rows = QListWidget()
        self.rows.setSelectionMode(QAbstractItemView.NoSelection)
        lay.addWidget(self.rows, 1)
        self.connect_now = QCheckBox(_("Conectar ahora las conexiones añadidas"))
        self.connect_now.setChecked(True)
        lay.addWidget(self.connect_now)
        note = QLabel(_("Las contraseñas se guardan en el almacén seguro del sistema y el texto pegado se borra."))
        note.setWordWrap(True)
        note.setProperty("muted", True)
        lay.addWidget(note)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText(_("Añadir"))
        self.buttons.button(QDialogButtonBox.Cancel).setText(_("Cancelar"))
        self.buttons.accepted.connect(self._ok)
        self.buttons.rejected.connect(self.reject)
        lay.addWidget(self.buttons)
        self._check()

    def _parsed(self):
        return xbnc.parse_connect_lines(self.text.toPlainText())

    def _check(self) -> None:
        self.rows.clear()
        parsed = self._parsed()
        good = 0
        parsed = sorted(parsed, key=lambda r: (r[1] is not None, r[0]))   # the rows to fix first
        existing = {(xbnc.account_key(n.servers[0].host, n.bnc_user), n.bnc_network.lower())
                    for n in self.manager.config.networks if n.kind == "xbnc" and n.servers}
        for no, line, err in parsed:
            if line is None:
                item = QListWidgetItem(_("✗ Línea {no}: {error}").format(no=no, error=err))
            else:
                good += 1
                known = (xbnc.account_key(line.host, line.user), line.network.lower()) in existing
                what = _("se actualiza") if known else _("nueva")
                item = QListWidgetItem(_("✓ Línea {no}: {network} en {host}:{port}{tls} como {user}{device} ({what})").format(
                    no=no, network=line.network, host=line.host, port=line.port, tls=" · TLS" if line.tls else "",
                    user=line.user, device=f"@{line.device}" if line.device else "", what=what))
            self.rows.addItem(item)
        bad = len(parsed) - good
        right = _("1 correcta") if good == 1 else _("{n} correctas").format(n=good)
        if bad:
            wrong = _("1 con error") if bad == 1 else _("{n} con errores").format(n=bad)
            self.check_label.setText(_("Comprobación: {right}, {wrong} (corrígelas para poder añadir)").format(
                right=right, wrong=wrong))
        else:
            self.check_label.setText(_("Comprobación: {right}").format(right=right) if good else _("Comprobación:"))
        ok = self.buttons.button(QDialogButtonBox.Ok)
        ok.setEnabled(good > 0 and bad == 0)
        ok.setText(_("Añadir {n}").format(n=good) if good and not bad else _("Añadir"))

    def _ok(self) -> None:
        parsed = self._parsed()
        if not parsed or any(line is None for _no, line, _e in parsed):
            return
        nets = self.manager.config.networks
        self.result = self.manager.add_xbnc_connections([line for _no, line, _e in parsed],
                                                        nets[0].nick if nets else "")
        self.text.clear()
        self.accept()


class XbncAccountsDialog(QDialog):
    """xBNC → My xBNC…"""

    def __init__(self, window, parent=None):
        super().__init__(parent or window)
        self.win = window
        self.manager = window.manager
        self.setWindowTitle(_("Mis xBNC"))
        self.setMinimumSize(780, 460)
        screen = (parent or window).screen().availableGeometry() if (parent or window).screen() else None
        self.resize(min(1000, screen.width() - 40) if screen else 1000, min(580, screen.height() - 60) if screen else 580)
        lay = QVBoxLayout(self)
        intro = QLabel(_("Cada conexión es una línea del panel de xBNC: un usuario en un servidor, una red y este "
                         "dispositivo. Las conexiones del mismo usuario en el mismo servidor forman una cuenta y "
                         "comparten su contraseña."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        body = QHBoxLayout()
        self.tree = QTreeWidget()
        self.tree.setColumnCount(5)
        self.tree.setHeaderLabels([_("Conexión"), _("Servidor"), _("Red"), _("Dispositivo"), _("Estado")])
        self.tree.setRootIsDecorated(True)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(True)
        header = self.tree.header()
        header.setSectionResizeMode(0, QHeaderView.Stretch)      # the connection name takes the free space…
        for c in range(1, 5):
            header.setSectionResizeMode(c, QHeaderView.ResizeToContents)
        header.setStretchLastSection(False)
        header.setMinimumSectionSize(70)
        self.tree.itemSelectionChanged.connect(self._update_buttons)
        self.tree.itemDoubleClicked.connect(lambda item, _c: self._edit() if item.data(0, Qt.UserRole) else None)
        body.addWidget(self.tree, 1)
        col = QVBoxLayout()
        self.btn = {}
        for key, label, tip, slot in (
                ("paste", _("Pegar líneas…"), _("Pega una o varias líneas /server copiadas del panel de xBNC"),
                 self._paste),
                ("form", _("Añadir…"), _("Añade una conexión rellenando servidor, usuario, red y dispositivo"),
                 self._form),
                (None, None, None, None),
                ("connect", _("Conectar"), _("Conecta la conexión o todas las de la cuenta seleccionada"),
                 self._connect),
                ("disconnect", _("Desconectar"), _("Desconecta la conexión o todas las de la cuenta seleccionada"),
                 self._disconnect),
                ("edit", _("Editar…"), _("Cambia los datos de la conexión seleccionada"), self._edit),
                ("dup", _("Otra red…"), _("Duplica la conexión para otra red del mismo usuario"), self._duplicate),
                ("remove", _("Eliminar"), _("Quita la conexión de xIRC (no la borra de xBNC)"), self._remove),
                (None, None, None, None),
                ("password", _("Contraseña…"), _("Cambia la contraseña guardada de la cuenta (usuario y servidor)"),
                 self._password),
                ("status", _("Estado…"), _("El estado de la cuenta en xBNC: redes, nick, canales y dispositivos "
                                           "conectados, leído del panel con un token de solo lectura"), self._status),
                ("panel", _("Panel web"), _("Abre el panel web de xBNC de esa cuenta en el navegador"), self._panel)):
            if key is None:
                col.addSpacing(10)
                continue
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(slot)
            self.btn[key] = b
            col.addWidget(b)
        col.addStretch()
        close = QPushButton(_("Cerrar"))
        close.clicked.connect(self.accept)
        col.addWidget(close)
        body.addLayout(col)
        lay.addLayout(body, 1)
        self.summary = QLabel()
        self.summary.setProperty("muted", True)
        lay.addWidget(self.summary)
        self.refresh()

    # ------------------------------------------------------------- contents
    def refresh(self) -> None:
        selected = self._selected_id()
        self.tree.clear()
        states = {ConnState.CONNECTED: _("conectada"), ConnState.CONNECTING: _("conectando…"),
                  ConnState.RECONNECTING: _("reconectando…")}
        accounts = self.manager.xbnc_accounts()
        total = 0
        for (host, user), nets in accounts:
            first = nets[0]
            s0 = first.servers[0]
            top = QTreeWidgetItem([_("{user} en {host}").format(user=first.bnc_user or "?", host=s0.host),
                                   "", "", "", _("{n} redes").format(n=len(nets)) if len(nets) != 1 else
                                   _("1 red")])
            top.setData(0, Qt.UserRole, "")
            top.setData(1, Qt.UserRole, (s0.host, first.bnc_user))
            f = top.font(0)
            f.setBold(True)
            top.setFont(0, f)
            self.tree.addTopLevelItem(top)
            for n in nets:
                total += 1
                st = self.win.net_state.get(n.id, {}).get("state", ConnState.DISCONNECTED)
                srv = n.servers[0]
                network = n.bnc_network or (_("todas (avanzado)") if n.bnc_all_networks else "—")
                child = QTreeWidgetItem([n.name, f"{srv.host}:{srv.port}" + (" · TLS" if srv.tls else ""),
                                         network, n.bnc_device or _("(este equipo)"),
                                         states.get(st, _("desconectada"))])
                child.setData(0, Qt.UserRole, n.id)
                child.setData(1, Qt.UserRole, (srv.host, n.bnc_user))
                if not n.has_server_password:
                    child.setText(4, _("sin contraseña"))
                top.addChild(child)
                if n.id == selected:
                    self.tree.setCurrentItem(child)
            top.setExpanded(True)
        self.summary.setText(_("{connections} en {accounts}").format(connections=count_connections(total),
                                                                     accounts=count_accounts(len(accounts)))
                             if accounts else
                             _("Todavía no tienes conexiones de xBNC: pega las líneas de tu panel con «Pegar "
                               "líneas…»."))
        if self.tree.currentItem() is None and self.tree.topLevelItemCount():
            top = self.tree.topLevelItem(0)
            self.tree.setCurrentItem(top.child(0) if top.childCount() else top)
        self._update_buttons()

    def _selected_id(self) -> str:
        item = self.tree.currentItem() if hasattr(self, "tree") else None
        return item.data(0, Qt.UserRole) if item else ""

    def _selected_account(self) -> tuple[str, str] | None:
        item = self.tree.currentItem()
        return item.data(1, Qt.UserRole) if item else None

    def _update_buttons(self) -> None:
        nid = self._selected_id()
        net = self.manager.config.network(nid) if nid else None
        st = self.win.net_state.get(nid, {}).get("state", ConnState.DISCONNECTED) if nid else ConnState.DISCONNECTED
        for key in ("edit", "dup", "remove"):
            self.btn[key].setEnabled(net is not None)
        self.btn["connect"].setEnabled(net is not None and st == ConnState.DISCONNECTED)
        self.btn["disconnect"].setEnabled(net is not None and st != ConnState.DISCONNECTED)
        has_account = self._selected_account() is not None
        self.btn["password"].setEnabled(has_account)
        self.btn["panel"].setEnabled(has_account)
        self.btn["status"].setEnabled(has_account)

    # ------------------------------------------------------------- actions
    def _paste(self) -> None:
        d = PasteConnectionsDialog(self.manager, self)
        if d.exec():
            created, updated = d.result
            if d.connect_now.isChecked():
                for n in created + updated:
                    self.win.connect_network(n.id)
            self.refresh()
            self.win.status_text.setText(added_summary(len(created), len(updated)))

    def _form(self) -> None:
        from .xbnc_setup import XbncSetupDialog
        d = XbncSetupDialog(self.manager, self)
        if d.exec():
            for n in d.created:
                self.win.connect_network(n.id)
            self.refresh()

    def _connect(self) -> None:
        nid = self._selected_id()
        if nid:
            self.win.connect_network(nid)
            self.refresh()

    def _disconnect(self) -> None:
        nid = self._selected_id()
        if nid:
            self.manager.disconnect(nid)
            self.refresh()

    def _edit(self) -> None:
        nid = self._selected_id()
        n = self.manager.config.network(nid) if nid else None
        if n is None:
            return
        if NetworkEditDialog(n, self.manager.secrets, self, self.manager.config.identities,
                             self.manager.known_hosts).exec():
            self.manager.update_network(n)
            self.manager.save_config()
            self.win.network_renamed(n.id)
            self.refresh()

    def _duplicate(self) -> None:
        nid = self._selected_id()
        n = self.manager.config.network(nid) if nid else None
        if n is None:
            return
        net, ok = QInputDialog.getText(self, _("Mis xBNC"), _("Red de xBNC para la nueva conexión (el nombre corto del "
                                                             "panel, p. ej. SecondNet):"))
        net = net.strip()
        if not ok or not net:
            return
        if not xbnc.valid_name(net):
            QMessageBox.warning(self, _("Mis xBNC"), _("«{v}» no puede contener espacios, «:», «/» ni «@»").format(v=net))
            return
        d = copy.deepcopy(n)
        d.id = uuid.uuid4().hex[:12]
        d.bnc_network, d.bnc_all_networks, d.bnc_netid, d.bnc_parent = net, False, "", ""
        d.name = self.manager.unique_network_name(f"{net} (xBNC)", d.servers[0].host if d.servers else "")
        d.autojoin, d.perform, d.channel_prefs = [], [], {}
        pw = self.manager.secrets.get(n.id, "server_password")
        if pw:
            self.manager.secrets.set(d.id, "server_password", pw)
        d.has_server_password = bool(pw)
        d.has_auth_password = False
        self.manager.config.networks.append(d)
        self.manager.save_config()
        self.win.network_renamed(d.id)
        self.refresh()

    def _remove(self) -> None:
        nid = self._selected_id()
        n = self.manager.config.network(nid) if nid else None
        if n is None:
            return
        if QMessageBox.question(self, _("Mis xBNC"), _("¿Eliminar la conexión «{name}» y su contraseña guardada?\n"
                                                      "Las redes de tu xBNC no cambian.").format(name=n.name)) \
                != QMessageBox.Yes:
            return
        self.manager.remove_network(n.id)
        self.manager.config.networks = [x for x in self.manager.config.networks if x.id != n.id]
        self.manager.save_config()
        self.win.network_removed(n.id)
        self.refresh()

    def _password(self) -> None:
        acc = self._selected_account()
        if not acc:
            return
        host, user = acc
        pw, ok = QInputDialog.getText(self, _("Mis xBNC"),
                                      _("Nueva contraseña de {user} en {host} (la misma del panel web).\n"
                                        "Se usa en todas las conexiones de esta cuenta:").format(user=user, host=host),
                                      QLineEdit.Password)
        if not ok or not pw:
            return
        changed = self.manager.set_xbnc_account_password(host, user, pw)
        self.refresh()
        self.win.status_text.setText(_("Contraseña cambiada en {connections}; se usará al volver a conectar").format(
            connections=count_connections(len(changed))))

    def _account_root(self):
        """The entry that holds the account's panel address (the first one of the account)."""
        nid = self._selected_id()
        if not nid:
            item = self.tree.currentItem()
            if item is not None and item.childCount():
                nid = item.child(0).data(0, Qt.UserRole)
        net = self.manager.config.network(nid) if nid else None
        if net is None:
            return None
        return (self.manager.config.network(net.bnc_parent) if net.bnc_parent else None) or net

    def _status(self) -> None:
        root = self._account_root()
        if root is not None and root.servers:
            from .xbnc_status import XbncStatusDialog
            XbncStatusDialog(self.win, root, self).exec()

    def _panel(self) -> None:
        nid = self._selected_id()
        if not nid:
            item = self.tree.currentItem()
            if item is not None and item.childCount():
                nid = item.child(0).data(0, Qt.UserRole)
        if nid:
            self.win.open_xbnc_panel(nid)
