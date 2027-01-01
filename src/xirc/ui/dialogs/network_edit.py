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
from ...core import xbnc
from ...i18n import N_, _

AUTH_LABELS = [("none", N_("Ninguna")),
               ("sasl_plain", N_("SASL PLAIN (usuario y contraseña)")),
               ("sasl_external", N_("SASL EXTERNAL (certificado de cliente)")),
               ("nickserv", N_("NickServ (IDENTIFY)")),
               ("service", N_("Bot de servicios (Q, X, AuthServ…)")),
               ("undernet_loc", N_("Undernet Login on Connect (X al conectar)"))]
IP_LABELS = [("any", N_("Automático (IPv6/IPv4)")), ("ipv4", N_("Solo IPv4")), ("ipv6", N_("Solo IPv6"))]
SERVICE_EXAMPLES = [
    (N_("QuakeNet — Q"), "Q@CServe.quakenet.org", "AUTH {account} {password}"),
    (N_("Undernet — X"), "x@channels.undernet.org", "LOGIN {account} {password}"),
    (N_("GameSurge — AuthServ"), "AuthServ@Services.GameSurge.net", "AUTH {account} {password}"),
]


def _lines(text: str) -> list[str]:
    return [l.strip() for l in text.splitlines() if l.strip()]


def _muted(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setObjectName("muted")
    return lbl


class NetworkEditDialog(QDialog):
    def __init__(self, network: NetworkConfig, secrets: SecretStore, parent=None, identities=None, known_hosts=None,
                 suggested_auth: str = ""):
        super().__init__(parent)
        self.identities = identities or []
        self.known_hosts = known_hosts
        self.suggested_auth = suggested_auth
        self.setWindowTitle(_("Editar red — {name}").format(name=network.name))
        self.setMinimumSize(760, 580)
        self.original = network
        self.net = copy.deepcopy(network)
        self.secrets = secrets
        self.tabs = tabs = QTabWidget()
        tabs.addTab(self._scroll(self._general_tab()), _("General"))
        tabs.addTab(self._servers_tab(), _("Servidores"))
        tabs.addTab(self._scroll(self._auth_tab()), _("Autenticación"))
        tabs.addTab(self._channels_tab(), _("Canales y comandos"))
        tabs.addTab(self._scroll(self._connection_tab()), _("Conexión y proxy"))
        buttons = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Save).setText(_("Guardar"))
        buttons.button(QDialogButtonBox.Cancel).setText(_("Cancelar"))
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(tabs)
        lay.addWidget(buttons)
        self._kind_changed()
        self._auth_changed()

    @staticmethod
    def _scroll(w: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(w)
        return scroll

    # ------------------------------------------------------------- tabs
    def _general_tab(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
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
        self.kind.addItem(_("Red a través de xBNC (bouncer)"), "xbnc")
        self.kind.setCurrentIndex(0 if self.net.kind == "irc" else 1)
        self.bnc_box = QGroupBox(_("xBNC"))
        bf = QFormLayout(self.bnc_box)
        bf.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.bnc_paste = QLineEdit()
        self.bnc_paste.setPlaceholderText("/server bnc.example.com +6697 user/Network@device:YOUR_PASSWORD")
        fill = QPushButton(_("Rellenar"))
        fill.clicked.connect(self._bnc_from_paste)
        self.bnc_paste.returnPressed.connect(self._bnc_from_paste)
        prow = QHBoxLayout()
        prow.setContentsMargins(0, 0, 0, 0)
        prow.addWidget(self.bnc_paste, 1)
        prow.addWidget(fill)
        self.bnc_user = QLineEdit(self.net.bnc_user)
        self.bnc_pw = QLineEdit()
        self.bnc_pw.setEchoMode(QLineEdit.Password)
        self.bnc_pw.setPlaceholderText(_("•••••• (guardada)") if self.net.has_server_password
                                       else _("la misma del panel web"))
        from ...core.session import default_device_name
        self.bnc_device = QLineEdit(self.net.bnc_device)
        self.bnc_device.setPlaceholderText(default_device_name())
        self.bnc_network = QLineEdit(self.net.bnc_network)
        self.bnc_network.setPlaceholderText(_("nombre corto de la red en el panel, p. ej. ExampleNet"))
        self.bnc_all = QCheckBox(_("Todas mis redes en una sola conexión (avanzado)"))
        self.bnc_all.setChecked(self.net.bnc_all_networks and not self.net.bnc_network)
        self.bnc_panel = QLineEdit(self.net.bnc_panel_url)
        self.bnc_panel.setPlaceholderText(_("vacío: xIRC lo busca solo (puertos 443, 8443 y el de IRC)"))
        self.bnc_preview = _muted("")
        self.bnc_preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bf.addRow(_("Línea del panel:"), prow)
        bf.addRow(_("Usuario de xBNC:"), self.bnc_user)
        bf.addRow(_("Contraseña:"), self.bnc_pw)
        bf.addRow(_("Red:"), self.bnc_network)
        bf.addRow("", self.bnc_all)
        bf.addRow(_("Dispositivo:"), self.bnc_device)
        bf.addRow(_("Panel web:"), self.bnc_panel)
        bf.addRow(_("Así conectará:"), self.bnc_preview)
        bf.addRow(_muted(_("Cada conexión es una red: para otra red de tu xBNC, duplica esta entrada "
                           "y cambia la red. Indica en «Servidores» la dirección y el puerto de IRC con SSL que "
                           "muestra tu panel (6697, 8443 u otro).")))
        if self.net.bnc_netid:
            bf.addRow(_muted(_("Esta entrada la creó la conexión «todas mis redes» y se gestiona desde ella.")))
        for wdg in (self.bnc_user, self.bnc_device, self.bnc_network):
            wdg.textChanged.connect(self._bnc_preview)
        self.bnc_all.toggled.connect(self._bnc_preview)
        self.identity = QComboBox()
        self.identity.addItem(_("Propia de esta red (los campos de abajo)"), "")
        for ident in getattr(self, "identities", []):
            self.identity.addItem(f"{ident.name} ({ident.nick})", ident.id)
        self.identity.setCurrentIndex(max(0, self.identity.findData(self.net.identity_id)))
        from .preferences import MoreOptions
        f.addRow(_("Tipo de conexión:"), self.kind)
        f.addRow(self.bnc_box)
        self.kind.currentIndexChanged.connect(self._kind_changed)
        f.addRow(_("Nombre de la red:"), self.name)
        f.addRow(_("Nick:"), self.nick)
        f.addRow("", self.autoconnect)
        # what most people never change: folded, and open when it is already in use
        more = QWidget()
        mf = QFormLayout(more)
        mf.setContentsMargins(0, 0, 0, 0)
        mf.addRow(_("Identidad:"), self.identity)
        mf.addRow(_("Nicks alternativos:"), self.alt)
        mf.addRow(_("Usuario (ident):"), self.username)
        mf.addRow(_("Nombre real:"), self.realname)
        self.general_more = MoreOptions(_("Más opciones (identidad, nicks alternativos, usuario y nombre real)"), more)
        self.general_more.set_open(bool(self.net.identity_id))
        f.addRow(self.general_more)
        return w

    def _kind_changed(self) -> None:
        is_bnc = self.kind.currentData() == "xbnc"
        self.bnc_box.setVisible(is_bnc)
        if hasattr(self, "auth_bnc_note"):
            self.auth_bnc_note.setVisible(is_bnc)
            self.server_pw.setVisible(not is_bnc)     # with xBNC the server password is built from the fields above
            lbl = self.server_pw.parentWidget().layout().labelForField(self.server_pw)
            if lbl is not None:
                lbl.setVisible(not is_bnc)
        self._bnc_preview()

    def _first_server(self) -> ServerEntry | None:
        servers = self._read_servers() if hasattr(self, "servers") else self.net.servers
        return servers[0] if servers else None

    def _bnc_preview(self) -> None:
        if not hasattr(self, "bnc_preview"):
            return
        user, dev = self.bnc_user.text().strip(), self.bnc_device.text().strip() or self.bnc_device.placeholderText()
        net = "" if self.bnc_all.isChecked() else self.bnc_network.text().strip()
        self.bnc_network.setEnabled(not self.bnc_all.isChecked())
        s = self._first_server()
        lines = [_("Contraseña del servidor: {pw}").format(pw=xbnc.server_password_preview(user, net, dev))]
        if s:
            lines.append(_("Línea /server: {line}").format(
                line=xbnc.mirc_line(s.host, s.port, s.tls, user, net, dev)))
        self.bnc_preview.setText("\n".join(lines))

    def _bnc_from_paste(self) -> None:
        try:
            line = xbnc.parse_connect_line(self.bnc_paste.text())
        except ValueError as exc:
            QMessageBox.warning(self, _("xIRC"), str(exc))
            return
        if line.user:
            self.bnc_user.setText(line.user)
        if line.network:
            self.bnc_network.setText(line.network)
            self.bnc_all.setChecked(False)
        if line.device:
            self.bnc_device.setText(line.device)
        if line.password:
            self.bnc_pw.setText(line.password)
        if line.host:
            self.servers.setRowCount(0)
            port = line.port or (6697 if line.tls is not False else 6667)
            self._add_server_row(ServerEntry(line.host, port, line.tls if line.tls is not None else True))
        self.bnc_paste.clear()
        self._bnc_preview()

    def _servers_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.servers = QTableWidget(0, 3)
        self.servers.setHorizontalHeaderLabels([_("Servidor"), _("Puerto"), _("SSL/TLS")])
        self.servers.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.servers.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.servers.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.servers.verticalHeader().setVisible(False)
        self.servers.verticalHeader().setDefaultSectionSize(38)
        for s in self.net.servers:
            self._add_server_row(s)
        self.servers.itemChanged.connect(lambda _i: self._bnc_preview())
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
        lay.addWidget(_muted(_("xIRC prueba los servidores en orden y rota entre ellos al reconectar. "
                               "Usa SSL/TLS (normalmente puerto 6697) siempre que la red lo ofrezca.")))
        return w

    def _add_server_row(self, s: ServerEntry) -> None:
        r = self.servers.rowCount()
        self.servers.insertRow(r)
        self.servers.setItem(r, 0, QTableWidgetItem(s.host))
        port = QSpinBox()
        port.setRange(1, 65535)
        port.setValue(s.port)
        port.setMinimumWidth(90)
        port.valueChanged.connect(lambda _v: self._bnc_preview())
        self.servers.setCellWidget(r, 1, port)
        tls = QCheckBox()
        tls.setChecked(s.tls)
        tls.setToolTip(_("Conexión cifrada con SSL/TLS (el certificado siempre se verifica)"))
        tls.toggled.connect(lambda on, p=port: p.setValue(6697 if on and p.value() == 6667 else
                                                          6667 if not on and p.value() == 6697 else p.value()))
        tls.toggled.connect(lambda _on: self._bnc_preview())
        cell = QWidget()
        h = QHBoxLayout(cell)
        h.setContentsMargins(8, 0, 8, 0)
        h.addWidget(tls)
        h.addStretch()
        cell.checkbox = tls
        self.servers.setCellWidget(r, 2, cell)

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
            port, tls = self.servers.cellWidget(r, 1), self.servers.cellWidget(r, 2)
            if not host or port is None or tls is None:     # row still being built
                continue
            out.append(ServerEntry(host, port.value(),
                                   tls.checkbox.isChecked()))
        return out

    def _auth_tab(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.auth_bnc_note = _muted(_("Con xBNC el inicio de sesión en la red (SASL, X, Q…) lo hace el propio "
                                      "xBNC: aquí no hace falta nada."))
        f.addRow(self.auth_bnc_note)
        self.auth = QComboBox()
        for key, label in AUTH_LABELS:
            self.auth.addItem(_(label), key)
        self.auth.setCurrentIndex(max(0, self.auth.findData(self.net.auth_method)))
        self.auth.currentIndexChanged.connect(self._auth_changed)
        self.auth_user = QLineEdit(self.net.auth_username)
        self.auth_pw = QLineEdit()
        self.auth_pw.setEchoMode(QLineEdit.Password)
        self.auth_pw.setPlaceholderText(_("•••••• (guardada)") if self.net.has_auth_password else "")
        self.auth_service = QLineEdit(self.net.auth_service)
        self.auth_service.setPlaceholderText("bot@services.example.org")
        self.auth_command = QLineEdit(self.net.auth_command or "AUTH {account} {password}")
        self.service_examples = QComboBox()
        self.service_examples.addItem(_("Ejemplos…"), None)
        for label, target, cmd in SERVICE_EXAMPLES:
            self.service_examples.addItem(_(label), (target, cmd))
        self.service_examples.activated.connect(self._service_example)
        self.loc_flags = QLineEdit(self.net.loc_flags)
        self.loc_flags.setToolTip(_("+x oculta tu IP; ! no conecta si X no está disponible. Ejemplos: +x!, +x, -x!"))
        self.server_pw = QLineEdit()
        self.server_pw.setEchoMode(QLineEdit.Password)
        self.server_pw.setPlaceholderText(_("•••••• (guardada)") if self.net.has_server_password else _("Opcional (PASS)"))
        self.clear_pw = QCheckBox(_("Borrar las contraseñas guardadas"))
        self.sasl_required = QCheckBox(_("Desconectar si la autenticación SASL falla"))
        self.sasl_required.setChecked(self.net.sasl_required)
        self.cert = self._file_row(self.net.client_cert, _("Certificado de cliente (PEM)"))
        self.key = self._file_row(self.net.client_key, _("Clave privada (PEM, opcional)"))
        self.ca = self._file_row(self.net.ca_file, _("CA adicional (PEM)"))
        f.addRow(_("Método:"), self.auth)
        if self.suggested_auth and self.suggested_auth != "none":
            label = dict(AUTH_LABELS).get(self.suggested_auth, self.suggested_auth)
            f.addRow(_muted(_("Recomendado para esta red: {method}. Elígelo si tienes una cuenta.").format(
                method=_(label))))
        self.lbl_auth_user = QLabel(_("Cuenta:"))
        self.lbl_auth_pw = QLabel(_("Contraseña:"))
        self.lbl_service = QLabel(_("Enviar a:"))
        self.lbl_command = QLabel(_("Mensaje:"))
        self.lbl_loc = QLabel(_("Modos LoC:"))
        srow = QHBoxLayout()
        srow.setContentsMargins(0, 0, 0, 0)
        srow.addWidget(self.auth_service, 1)
        srow.addWidget(self.service_examples)
        self.service_row = QWidget()
        self.service_row.setLayout(srow)
        f.addRow(self.lbl_auth_user, self.auth_user)
        f.addRow(self.lbl_auth_pw, self.auth_pw)
        f.addRow(self.lbl_service, self.service_row)
        f.addRow(self.lbl_command, self.auth_command)
        f.addRow(self.lbl_loc, self.loc_flags)
        self.auth_help = _muted("")
        f.addRow(self.auth_help)
        f.addRow(_("Contraseña del servidor:"), self.server_pw)
        f.addRow("", self.clear_pw)
        f.addRow("", self.sasl_required)
        f.addRow(_("Certificado cliente:"), self.cert[0])
        f.addRow(_("Clave del certificado:"), self.key[0])
        f.addRow(_("CA de confianza extra:"), self.ca[0])
        if self.known_hosts is not None:
            pins = [(s.host, s.port) for s in self.net.servers if self.known_hosts.pinned(s.host, s.port)]
            if pins:
                forget = QPushButton(_("Olvidar los certificados de confianza fijados ({hosts})").format(
                    hosts=", ".join(f"{h}:{p}" for h, p in pins)))
                forget.clicked.connect(lambda: ([self.known_hosts.forget(h, p) for h, p in pins], forget.setEnabled(False)))
                f.addRow("", forget)
        store = _("el almacén seguro del sistema") if self.secrets.persistent else \
            _("la memoria (no hay almacén seguro disponible: se olvidarán al cerrar xIRC)")
        f.addRow(_muted(_("Las contraseñas se guardan en {store}, nunca en el archivo de configuración. La verificación "
                          "TLS no se puede desactivar: para un certificado autofirmado, xIRC te muestra su huella y "
                          "puedes confiar en ese certificado concreto; para una CA propia, añádela aquí.").format(
            store=store)))
        return w

    def _service_example(self, index: int) -> None:
        data = self.service_examples.itemData(index)
        if data:
            self.auth_service.setText(data[0])
            self.auth_command.setText(data[1])
        self.service_examples.setCurrentIndex(0)

    def _auth_changed(self) -> None:
        m = self.auth.currentData()
        needs_account = m in ("sasl_plain", "nickserv", "service", "undernet_loc")
        for wdg in (self.lbl_auth_user, self.auth_user, self.lbl_auth_pw, self.auth_pw):
            wdg.setVisible(needs_account)
        for wdg in (self.lbl_service, self.service_row, self.lbl_command, self.auth_command):
            wdg.setVisible(m == "service")
        self.lbl_loc.setVisible(m == "undernet_loc")
        self.loc_flags.setVisible(m == "undernet_loc")
        self.sasl_required.setVisible(m in ("sasl_plain", "sasl_external"))
        self.auth_user.setPlaceholderText(_("Cuenta (vacío = nick)") if m in ("sasl_plain", "nickserv") else _("Cuenta"))
        helps = {
            "none": "",
            "sasl_plain": N_("Inicia sesión antes de entrar en la red. Es el método recomendado donde existe "
                             "(la mayoría de las redes actuales)."),
            "sasl_external": N_("Inicia sesión con el certificado de cliente indicado más abajo (CertFP)."),
            "nickserv": N_("Envía «/msg NickServ IDENTIFY» al conectar. Con «Esperar al inicio de sesión» "
                           "(pestaña Conexión) xIRC no entra en los canales hasta que NickServ responde."),
            "service": N_("Envía el mensaje a un bot de servicios al conectar; {account} y {password} se sustituyen. "
                          "Usa la dirección completa del bot (p. ej. bot@services.example.org) para que nadie pueda "
                          "hacerse pasar por él."),
            "undernet_loc": N_("Login on Connect de Undernet: la cuenta de X va en la contraseña del servidor y la "
                               "sesión se inicia antes de que nadie vea tu IP."),
        }
        self.auth_help.setText(_(helps.get(m, "")) if helps.get(m) else "")
        self.auth_help.setVisible(bool(helps.get(m)))

    def _file_row(self, value: str, title: str):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit(value)
        btn = QPushButton("…")
        btn.setFixedWidth(36)
        btn.setStyleSheet("padding: 4px 0px;")
        btn.setToolTip(_("Elegir archivo"))
        btn.clicked.connect(lambda: self._pick(edit, title))
        h.addWidget(edit)
        h.addWidget(btn)
        return w, edit

    def _pick(self, edit: QLineEdit, title: str) -> None:
        path, _u = QFileDialog.getOpenFileName(self, title, edit.text(), _("PEM (*.pem *.crt *.key);;Todos (*)"))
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
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.ip = QComboBox()
        for key, label in IP_LABELS:
            self.ip.addItem(_(label), key)
        self.ip.setCurrentIndex(max(0, self.ip.findData(self.net.ip_preference)))

        def spin(val, lo, hi, suffix=" s"):
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setValue(val)
            s.setSuffix(suffix)
            return s
        self.user_modes = QLineEdit(self.net.user_modes)
        self.user_modes.setPlaceholderText(_("p. ej. +x (ocultar IP) o +iw"))
        self.wait_login = QCheckBox(_("Esperar al inicio de sesión (o a la IP oculta) antes de entrar en los canales"))
        self.wait_login.setChecked(self.net.wait_for_login)
        self.wait_timeout = spin(self.net.login_wait_timeout, 0, 120)
        self.local_address = QLineEdit(self.net.local_address)
        self.local_address.setPlaceholderText(_("automática"))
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
        f.addRow(QLabel("<b>" + _("Al conectar") + "</b>"))
        f.addRow(_("Modos de usuario:"), self.user_modes)
        f.addRow("", self.wait_login)
        f.addRow(_("Espera máxima del inicio de sesión:"), self.wait_timeout)
        f.addRow(QLabel("<b>" + _("Conexión") + "</b>"))
        f.addRow(_("Protocolo IP:"), self.ip)
        f.addRow(_("Dirección local:"), self.local_address)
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
        for key, label in (("none", _("Sin proxy")), ("socks5", "SOCKS5"), ("http", "HTTP (CONNECT)")):
            self.proxy_type.addItem(label, key)
        self.proxy_type.setCurrentIndex(max(0, self.proxy_type.findData(self.net.proxy_type)))
        self.proxy_host = QLineEdit(self.net.proxy_host)
        self.proxy_port = spin(self.net.proxy_port, 1, 65535, "")
        self.proxy_user = QLineEdit(self.net.proxy_username)
        self.proxy_pw = QLineEdit()
        self.proxy_pw.setEchoMode(QLineEdit.Password)
        self.proxy_pw.setPlaceholderText(_("•••••• (guardada)") if self.net.has_proxy_password else _("opcional"))
        f.addRow(QLabel("<b>" + _("Proxy") + "</b>"))
        f.addRow(_("Tipo:"), self.proxy_type)
        f.addRow(_("Servidor proxy:"), self.proxy_host)
        f.addRow(_("Puerto del proxy:"), self.proxy_port)
        f.addRow(_("Usuario del proxy:"), self.proxy_user)
        f.addRow(_("Contraseña del proxy:"), self.proxy_pw)
        f.addRow(_muted(_("Con SOCKS5 el nombre del servidor IRC lo resuelve el proxy (útil con Tor: 127.0.0.1:9050). "
                          "TLS se negocia de extremo a extremo con el servidor IRC. La dirección local solo se usa "
                          "sin proxy.")))
        return w

    # ------------------------------------------------------------- save
    def _save(self) -> None:
        n = self.net
        n.kind = self.kind.currentData()
        n.bnc_user = self.bnc_user.text().strip()
        n.bnc_device = self.bnc_device.text().strip()
        n.bnc_all_networks = self.bnc_all.isChecked()
        n.bnc_network = "" if n.bnc_all_networks else self.bnc_network.text().strip()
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
        n.auth_service = self.auth_service.text().strip()
        n.auth_command = self.auth_command.text().strip() if n.auth_method == "service" else self.net.auth_command
        n.loc_flags = self.loc_flags.text().strip()
        n.sasl_required = self.sasl_required.isChecked()
        n.client_cert = self.cert[1].text().strip()
        n.client_key = self.key[1].text().strip()
        n.ca_file = self.ca[1].text().strip()
        n.autojoin = _lines(self.autojoin.toPlainText())
        n.perform = _lines(self.perform.toPlainText())
        n.monitor = _lines(self.monitor.toPlainText())
        n.user_modes = self.user_modes.text().strip()
        n.wait_for_login = self.wait_login.isChecked()
        n.login_wait_timeout = self.wait_timeout.value()
        n.local_address = self.local_address.text().strip()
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
            QMessageBox.warning(self, _("xIRC"), _("Codificación desconocida: {enc}").format(enc=enc))
            return
        n.fallback_encoding = enc
        if n.kind == "xbnc" and xbnc.is_placeholder(self.bnc_pw.text()):
            QMessageBox.warning(self, _("xIRC"), _("«{pw}» es el texto de ejemplo: escribe tu contraseña").format(
                pw=self.bnc_pw.text()))
            return
        try:
            n.validate()
        except ValueError as exc:
            QMessageBox.warning(self, _("xIRC"), str(exc))
            return
        if self.clear_pw.isChecked():
            self.secrets.delete_network(n.id)
            n.has_auth_password = n.has_server_password = n.has_proxy_password = False
        if n.kind == "xbnc" and not n.has_server_password and not self.bnc_pw.text():
            QMessageBox.warning(self, _("xIRC"), _("Escribe la contraseña de tu cuenta de xBNC"))
            return
        if n.auth_method in ("sasl_plain", "nickserv", "service", "undernet_loc") and not n.has_auth_password \
                and not self.auth_pw.text():
            QMessageBox.warning(self, _("xIRC"), _("Has elegido un método con contraseña: escríbela."))
            return
        if self.auth_pw.text():
            self.secrets.set(n.id, "auth_password", self.auth_pw.text())
            n.has_auth_password = True
        if n.kind == "xbnc" and self.bnc_pw.text():
            self.secrets.set(n.id, "server_password", self.bnc_pw.text())
            n.has_server_password = True
        if self.proxy_pw.text():
            self.secrets.set(n.id, "proxy_password", self.proxy_pw.text())
            n.has_proxy_password = True
        if self.server_pw.text():
            self.secrets.set(n.id, "server_password", self.server_pw.text())
            n.has_server_password = True
        # copy back into the original object (it is shared with the core)
        for field_name in n.__dataclass_fields__:
            setattr(self.original, field_name, getattr(n, field_name))
        self.accept()
