"""Network editor: servers, identity, authentication, TLS and connection options."""
from __future__ import annotations

import copy

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QGroupBox, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget)

from ...config.secrets import SecretStore
from ...config.settings import NetworkConfig, ServerEntry
from ...i18n import _

AUTH_LABELS = [("none", "Ninguna"), ("sasl_plain", "SASL PLAIN (usuario y contraseña)"),
               ("sasl_external", "SASL EXTERNAL (certificado de cliente)"), ("nickserv", "NickServ (IDENTIFY)")]
IP_LABELS = [("any", "Automático (IPv6/IPv4)"), ("ipv4", "Solo IPv4"), ("ipv6", "Solo IPv6")]


def _lines(text: str) -> list[str]:
    return [l.strip() for l in text.splitlines() if l.strip()]


class NetworkEditDialog(QDialog):
    def __init__(self, network: NetworkConfig, secrets: SecretStore, parent=None, identities=None, known_hosts=None):
        super().__init__(parent)
        self.identities = identities or []
        self.known_hosts = known_hosts
        self.setWindowTitle(f"Editar red — {network.name}")
        self.setMinimumSize(720, 540)
        self.original = network
        self.net = copy.deepcopy(network)
        self.secrets = secrets
        tabs = QTabWidget()
        tabs.addTab(self._general_tab(), _("General"))
        tabs.addTab(self._servers_tab(), _("Servidores"))
        tabs.addTab(self._auth_tab(), _("Autenticación"))
        tabs.addTab(self._channels_tab(), _("Canales y comandos"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(self._connection_tab())
        tabs.addTab(scroll, _("Conexión y proxy"))
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(buttons)

    # ------------------------------------------------------------- tabs
    def _general_tab(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.name = QLineEdit(self.net.name)
        self.nick = QLineEdit(self.net.nick)
        self.alt = QLineEdit(" ".join(self.net.alt_nicks))
        self.alt.setPlaceholderText(_("nick_  nick__ (separados por espacios)"))
        self.username = QLineEdit(self.net.username)
        self.realname = QLineEdit(self.net.realname)
        self.autoconnect = QCheckBox(_("Conectar al iniciar xIRC"))
        self.autoconnect.setChecked(self.net.autoconnect)
        self.kind = QComboBox()
        self.kind.addItem(_("Red IRC directa"), "irc")
        self.kind.addItem(_("Cuenta de xBNC (bouncer)"), "xbnc")
        self.kind.setCurrentIndex(0 if self.net.kind == "irc" else 1)
        self.bnc_box = QGroupBox(_("xBNC"))
        bf = QFormLayout(self.bnc_box)
        self.bnc_user = QLineEdit(self.net.bnc_user)
        self.bnc_pw = QLineEdit()
        self.bnc_pw.setEchoMode(QLineEdit.Password)
        self.bnc_pw.setPlaceholderText("•••••• (guardada)" if self.net.has_server_password else "contraseña del panel")
        from ...core.session import default_device_name
        self.bnc_device = QLineEdit(self.net.bnc_device)
        self.bnc_device.setPlaceholderText(default_device_name())
        self.bnc_network = QLineEdit(self.net.bnc_network)
        self.bnc_network.setPlaceholderText(_("vacío = todas tus redes en una sola cuenta"))
        self.bnc_panel = QLineEdit(self.net.bnc_panel_url)
        self.bnc_panel.setPlaceholderText("https://bnc.example.org:8443")
        bf.addRow(_("Usuario de xBNC:"), self.bnc_user)
        bf.addRow(_("Contraseña:"), self.bnc_pw)
        bf.addRow(_("Dispositivo:"), self.bnc_device)
        bf.addRow(_("Red concreta:"), self.bnc_network)
        bf.addRow(_("Panel web:"), self.bnc_panel)
        hint = QLabel(_("Indica en «Servidores» la dirección y el puerto TLS de tu xBNC (6697, o 8443 si comparte "
                      "puerto con el panel). Con la red vacía, xIRC muestra todas tus redes de xBNC con una sola "
                      "cuenta (soju.im/bouncer-networks)."))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        bf.addRow(hint)
        self.identity = QComboBox()
        self.identity.addItem(_("Propia de esta red (los campos de abajo)"), "")
        for ident in getattr(self, "identities", []):
            self.identity.addItem(f"{ident.name} ({ident.nick})", ident.id)
        self.identity.setCurrentIndex(max(0, self.identity.findData(self.net.identity_id)))
        f.addRow(_("Tipo de conexión:"), self.kind)
        f.addRow(self.bnc_box)
        f.addRow(_("Identidad:"), self.identity)
        self.kind.currentIndexChanged.connect(lambda: self.bnc_box.setVisible(self.kind.currentData() == "xbnc"))
        self.bnc_box.setVisible(self.net.kind == "xbnc")
        f.addRow(_("Nombre de la red:"), self.name)
        f.addRow(_("Nick:"), self.nick)
        f.addRow(_("Nicks alternativos:"), self.alt)
        f.addRow(_("Usuario (ident):"), self.username)
        f.addRow(_("Nombre real:"), self.realname)
        f.addRow("", self.autoconnect)
        return w

    def _servers_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.servers = QTableWidget(0, 3)
        self.servers.setHorizontalHeaderLabels([_("Servidor"), _("Puerto"), _("TLS")])
        self.servers.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.servers.verticalHeader().setVisible(False)
        for s in self.net.servers:
            self._add_server_row(s)
        row = QHBoxLayout()
        add = QPushButton(_("Añadir"))
        rem = QPushButton(_("Eliminar"))
        up = QPushButton(_("Subir"))
        add.clicked.connect(lambda: self._add_server_row(ServerEntry("irc.example.org", 6697, True)))
        rem.clicked.connect(lambda: self.servers.removeRow(self.servers.currentRow()) if self.servers.currentRow() >= 0 else None)
        up.clicked.connect(self._move_up)
        for b in (add, rem, up):
            row.addWidget(b)
        row.addStretch()
        lay.addWidget(self.servers)
        lay.addLayout(row)
        hint = QLabel(_("xIRC prueba los servidores en orden y rota entre ellos al reconectar. "
                      "Usa TLS (normalmente puerto 6697) siempre que sea posible."))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        lay.addWidget(hint)
        return w

    def _add_server_row(self, s: ServerEntry) -> None:
        r = self.servers.rowCount()
        self.servers.insertRow(r)
        self.servers.setItem(r, 0, QTableWidgetItem(s.host))
        port = QSpinBox()
        port.setRange(1, 65535)
        port.setValue(s.port)
        self.servers.setCellWidget(r, 1, port)
        tls = QCheckBox()
        tls.setChecked(s.tls)
        tls.toggled.connect(lambda on, p=port: p.setValue(6697 if on and p.value() == 6667 else
                                                          6667 if not on and p.value() == 6697 else p.value()))
        self.servers.setCellWidget(r, 2, tls)

    def _move_up(self) -> None:
        r = self.servers.currentRow()
        if r <= 0:
            return
        entries = self._read_servers()
        entries[r - 1], entries[r] = entries[r], entries[r - 1]
        self.servers.setRowCount(0)
        for e in entries:
            self._add_server_row(e)
        self.servers.selectRow(r - 1)

    def _read_servers(self) -> list[ServerEntry]:
        out = []
        for r in range(self.servers.rowCount()):
            item = self.servers.item(r, 0)
            host = item.text().strip() if item else ""
            if not host:
                continue
            out.append(ServerEntry(host, self.servers.cellWidget(r, 1).value(), self.servers.cellWidget(r, 2).isChecked()))
        return out

    def _auth_tab(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.auth = QComboBox()
        for key, label in AUTH_LABELS:
            self.auth.addItem(label, key)
        self.auth.setCurrentIndex([k for k, _u in AUTH_LABELS].index(self.net.auth_method))
        self.auth_user = QLineEdit(self.net.auth_username)
        self.auth_user.setPlaceholderText(_("Cuenta (vacío = nick)"))
        self.auth_pw = QLineEdit()
        self.auth_pw.setEchoMode(QLineEdit.Password)
        self.auth_pw.setPlaceholderText("•••••• (guardada)" if self.net.has_auth_password else "")
        self.server_pw = QLineEdit()
        self.server_pw.setEchoMode(QLineEdit.Password)
        self.server_pw.setPlaceholderText("•••••• (guardada)" if self.net.has_server_password else "Opcional (PASS)")
        self.clear_pw = QCheckBox(_("Borrar las contraseñas guardadas"))
        self.sasl_required = QCheckBox(_("Desconectar si la autenticación SASL falla"))
        self.sasl_required.setChecked(self.net.sasl_required)
        self.cert = self._file_row(self.net.client_cert, "Certificado de cliente (PEM)")
        self.key = self._file_row(self.net.client_key, "Clave privada (PEM, opcional)")
        self.ca = self._file_row(self.net.ca_file, "CA adicional (PEM)")
        f.addRow(_("Método:"), self.auth)
        f.addRow(_("Cuenta:"), self.auth_user)
        f.addRow(_("Contraseña:"), self.auth_pw)
        f.addRow(_("Contraseña del servidor:"), self.server_pw)
        f.addRow("", self.clear_pw)
        f.addRow("", self.sasl_required)
        f.addRow(_("Certificado cliente:"), self.cert[0])
        f.addRow(_("Clave del certificado:"), self.key[0])
        f.addRow(_("CA de confianza extra:"), self.ca[0])
        if self.known_hosts is not None:
            pins = [(s.host, s.port) for s in self.net.servers if self.known_hosts.pinned(s.host, s.port)]
            if pins:
                forget = QPushButton("Olvidar los certificados de confianza fijados (" +
                                     ", ".join(f"{h}:{p}" for h, p in pins) + ")")
                forget.clicked.connect(lambda: ([self.known_hosts.forget(h, p) for h, p in pins], forget.setEnabled(False)))
                f.addRow("", forget)
        store = "el almacén seguro del sistema" if self.secrets.persistent else \
            "la memoria (no hay almacén seguro disponible: se olvidarán al cerrar xIRC)"
        note = QLabel(f"Las contraseñas se guardan en {store}, nunca en el archivo de configuración. "
                      "La verificación TLS no se puede desactivar; para servidores con certificado propio, "
                      "añade su CA aquí.")
        note.setWordWrap(True)
        note.setObjectName("muted")
        f.addRow(note)
        return w

    def _file_row(self, value: str, title: str):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit(value)
        btn = QPushButton("…")
        btn.setFixedWidth(36)
        btn.clicked.connect(lambda: self._pick(edit, title))
        h.addWidget(edit)
        h.addWidget(btn)
        return w, edit

    def _pick(self, edit: QLineEdit, title: str) -> None:
        path, _u = QFileDialog.getOpenFileName(self, title, edit.text(), "PEM (*.pem *.crt *.key);;Todos (*)")
        if path:
            edit.setText(path)

    def _channels_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(QLabel(_("Canales a los que entrar automáticamente (uno por línea, «#canal clave» si tiene clave):")))
        self.autojoin = QPlainTextEdit("\n".join(self.net.autojoin))
        lay.addWidget(self.autojoin)
        lay.addWidget(QLabel(_("Comandos al conectar (uno por línea, p. ej. «/mode $nick +x»):")))
        self.perform = QPlainTextEdit("\n".join(self.net.perform))
        lay.addWidget(self.perform)
        lay.addWidget(QLabel(_("Nicks vigilados con MONITOR (uno por línea):")))
        self.monitor = QPlainTextEdit("\n".join(self.net.monitor))
        self.monitor.setMaximumHeight(80)
        lay.addWidget(self.monitor)
        return w

    def _connection_tab(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.ip = QComboBox()
        for key, label in IP_LABELS:
            self.ip.addItem(label, key)
        self.ip.setCurrentIndex([k for k, _u in IP_LABELS].index(self.net.ip_preference))

        def spin(val, lo, hi, suffix=" s"):
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setValue(val)
            s.setSuffix(suffix)
            return s
        self.timeout = spin(self.net.connect_timeout, 3, 300)
        self.ping_interval = spin(self.net.ping_interval, 15, 3600)
        self.ping_timeout = spin(self.net.ping_timeout, 10, 600)
        self.reconnect = QCheckBox(_("Reconectar automáticamente"))
        self.reconnect.setChecked(self.net.reconnect)
        self.reconnect_delay = spin(self.net.reconnect_delay, 1, 600)
        self.reconnect_max = spin(self.net.reconnect_max_delay, 5, 3600)
        self.reconnect_attempts = spin(self.net.reconnect_max_attempts, 0, 1000, "")
        self.reconnect_attempts.setSpecialValueText(_("Ilimitados"))
        self.encoding = QComboBox()
        self.encoding.setEditable(True)
        for e in ("cp1252", "latin-1", "iso-8859-15", "koi8-r", "cp1251", "shift_jis", "gb18030"):
            self.encoding.addItem(e)
        self.encoding.setCurrentText(self.net.fallback_encoding)
        self.history = QCheckBox(_("Pedir historial al entrar en canales (si el servidor lo admite)"))
        self.history.setChecked(self.net.request_history)
        f.addRow(_("Protocolo IP:"), self.ip)
        f.addRow(_("Tiempo de conexión:"), self.timeout)
        f.addRow(_("Intervalo de ping:"), self.ping_interval)
        f.addRow(_("Tiempo de espera de ping:"), self.ping_timeout)
        f.addRow("", self.reconnect)
        f.addRow(_("Espera inicial:"), self.reconnect_delay)
        f.addRow(_("Espera máxima:"), self.reconnect_max)
        f.addRow(_("Reintentos máximos:"), self.reconnect_attempts)
        f.addRow(_("Codificación alternativa:"), self.encoding)
        f.addRow("", self.history)
        self.proxy_type = QComboBox()
        for key, label in (("none", "Sin proxy"), ("socks5", "SOCKS5"), ("http", "HTTP (CONNECT)")):
            self.proxy_type.addItem(label, key)
        self.proxy_type.setCurrentIndex(["none", "socks5", "http"].index(self.net.proxy_type))
        self.proxy_host = QLineEdit(self.net.proxy_host)
        self.proxy_port = spin(self.net.proxy_port, 1, 65535, "")
        self.proxy_user = QLineEdit(self.net.proxy_username)
        self.proxy_pw = QLineEdit()
        self.proxy_pw.setEchoMode(QLineEdit.Password)
        self.proxy_pw.setPlaceholderText("•••••• (guardada)" if self.net.has_proxy_password else "opcional")
        f.addRow(QLabel(_("<b>Proxy</b>")))
        f.addRow(_("Tipo:"), self.proxy_type)
        f.addRow(_("Servidor proxy:"), self.proxy_host)
        f.addRow(_("Puerto del proxy:"), self.proxy_port)
        f.addRow(_("Usuario del proxy:"), self.proxy_user)
        f.addRow(_("Contraseña del proxy:"), self.proxy_pw)
        hint = QLabel(_("Con SOCKS5 el nombre del servidor IRC lo resuelve el proxy (útil con Tor: 127.0.0.1:9050). "
                      "TLS se negocia de extremo a extremo con el servidor IRC."))
        hint.setWordWrap(True)
        hint.setObjectName("muted")
        f.addRow(hint)
        return w

    # ------------------------------------------------------------- save
    def _save(self) -> None:
        n = self.net
        n.kind = self.kind.currentData()
        n.bnc_user = self.bnc_user.text().strip()
        n.bnc_device = self.bnc_device.text().strip()
        n.bnc_network = self.bnc_network.text().strip()
        n.bnc_panel_url = self.bnc_panel.text().strip()
        n.identity_id = self.identity.currentData() or ""
        n.name = self.name.text().strip()
        n.nick = self.nick.text().strip()
        n.alt_nicks = self.alt.text().split()
        n.username = self.username.text().strip()
        n.realname = self.realname.text().strip()
        n.autoconnect = self.autoconnect.isChecked()
        n.servers = self._read_servers()
        n.auth_method = self.auth.currentData()
        n.auth_username = self.auth_user.text().strip()
        n.sasl_required = self.sasl_required.isChecked()
        n.client_cert = self.cert[1].text().strip()
        n.client_key = self.key[1].text().strip()
        n.ca_file = self.ca[1].text().strip()
        n.autojoin = _lines(self.autojoin.toPlainText())
        n.perform = _lines(self.perform.toPlainText())
        n.monitor = _lines(self.monitor.toPlainText())
        n.ip_preference = self.ip.currentData()
        n.connect_timeout = self.timeout.value()
        n.ping_interval = self.ping_interval.value()
        n.ping_timeout = self.ping_timeout.value()
        n.reconnect = self.reconnect.isChecked()
        n.reconnect_delay = self.reconnect_delay.value()
        n.reconnect_max_delay = self.reconnect_max.value()
        n.reconnect_max_attempts = self.reconnect_attempts.value()
        n.request_history = self.history.isChecked()
        n.proxy_type = self.proxy_type.currentData()
        n.proxy_host = self.proxy_host.text().strip()
        n.proxy_port = self.proxy_port.value()
        n.proxy_username = self.proxy_user.text().strip()
        enc = self.encoding.currentText().strip() or "cp1252"
        try:
            "x".encode(enc)
        except LookupError:
            QMessageBox.warning(self, _("xIRC"), f"Codificación desconocida: {enc}")
            return
        n.fallback_encoding = enc
        try:
            n.validate()
        except ValueError as exc:
            QMessageBox.warning(self, _("xIRC"), str(exc))
            return
        if self.clear_pw.isChecked():
            self.secrets.delete_network(n.id)
            n.has_auth_password = n.has_server_password = n.has_proxy_password = False
        if self.auth_pw.text():
            self.secrets.set(n.id, "auth_password", self.auth_pw.text())
            n.has_auth_password = True
        if n.kind == "xbnc" and self.bnc_pw.text():
            self.secrets.set(n.id, "server_password", self.bnc_pw.text())
            n.has_server_password = True
        if n.kind == "xbnc" and not n.has_server_password:
            QMessageBox.warning(self, _("xIRC"), _("Escribe la contraseña de tu cuenta de xBNC"))
            return
        if self.proxy_pw.text():
            self.secrets.set(n.id, "proxy_password", self.proxy_pw.text())
            n.has_proxy_password = True
        if self.server_pw.text():
            self.secrets.set(n.id, "server_password", self.server_pw.text())
            n.has_server_password = True
        if n.auth_method in ("sasl_plain", "nickserv") and not n.has_auth_password:
            QMessageBox.information(self, _("xIRC"), _("Has elegido un método con contraseña pero no hay ninguna guardada."))
        # copy back into the original object (it is shared with the core)
        for field_name in n.__dataclass_fields__:
            setattr(self.original, field_name, getattr(n, field_name))
        self.accept()
