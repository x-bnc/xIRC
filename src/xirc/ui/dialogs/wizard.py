"""First-run assistant: connect to your xBNC (recommended) or straight to an IRC network."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QRadioButton, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from ...config.settings import NetworkConfig, ServerEntry, valid_nick
from ...core.session import default_device_name
from ...i18n import _


class FirstRunWizard(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Bienvenido a xIRC"))
        self.setMinimumWidth(560)
        self.result_network: NetworkConfig | None = None
        logo = QLabel()
        from ..theme import logo_path
        from PySide6.QtGui import QPixmap
        pm = QPixmap(str(logo_path(window.colors)))
        logo.setPixmap(pm.scaledToHeight(54, Qt.SmoothTransformation))
        logo.setAlignment(Qt.AlignCenter)
        intro = QLabel(_("¿Cómo quieres conectarte?"))
        intro.setAlignment(Qt.AlignCenter)
        self.opt_bnc = QRadioButton(_("Con mi xBNC (recomendado: historial en todos tus dispositivos)"))
        self.opt_irc = QRadioButton(_("Directamente a una red IRC"))
        self.opt_bnc.setChecked(True)
        grp = QButtonGroup(self)
        grp.addButton(self.opt_bnc)
        grp.addButton(self.opt_irc)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._bnc_page())
        self.stack.addWidget(self._irc_page())
        self.opt_bnc.toggled.connect(lambda on: self.stack.setCurrentIndex(0 if on else 1))
        later = QPushButton(_("Ahora no"))
        later.clicked.connect(self.reject)
        go = QPushButton(_("Conectar"))
        go.setDefault(True)
        go.clicked.connect(self._finish)
        row = QHBoxLayout()
        row.addWidget(later)
        row.addStretch()
        row.addWidget(go)
        lay = QVBoxLayout(self)
        lay.addWidget(logo)
        lay.addWidget(intro)
        lay.addWidget(self.opt_bnc)
        lay.addWidget(self.opt_irc)
        lay.addWidget(self.stack)
        lay.addLayout(row)

    def _bnc_page(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.b_host = QLineEdit()
        self.b_host.setPlaceholderText(_("bnc.tudominio.org o la IP de tu servidor"))
        self.b_port = QSpinBox()
        self.b_port.setRange(1, 65535)
        self.b_port.setValue(6697)
        self.b_user = QLineEdit()
        self.b_pass = QLineEdit()
        self.b_pass.setEchoMode(QLineEdit.Password)
        self.b_device = QLineEdit(default_device_name())
        self.b_network = QLineEdit()
        self.b_network.setPlaceholderText(_("vacío = todas tus redes"))
        self.b_nick = QLineEdit(self.win.manager.config.networks[0].nick if self.win.manager.config.networks else "")
        f.addRow(_("Servidor xBNC:"), self.b_host)
        f.addRow(_("Puerto (TLS):"), self.b_port)
        f.addRow(_("Usuario:"), self.b_user)
        f.addRow(_("Contraseña:"), self.b_pass)
        f.addRow(_("Nombre de este dispositivo:"), self.b_device)
        f.addRow(_("Red (opcional):"), self.b_network)
        info = QLabel(_("Es el mismo usuario y contraseña del panel web de xBNC. Cada dispositivo guarda su propio "
                      "punto de lectura. Si tu xBNC usa un certificado autofirmado (instalación por IP), xIRC te "
                      "mostrará su huella para que la confirmes."))
        info.setWordWrap(True)
        info.setObjectName("muted")
        f.addRow(info)
        return w

    def _irc_page(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.i_net = QComboBox()
        for n in self.win.manager.config.networks:
            if n.kind == "irc" and not n.bnc_parent:
                self.i_net.addItem(n.name, n.id)
        self.i_nick = QLineEdit()
        self.i_chans = QLineEdit()
        self.i_chans.setPlaceholderText("#canal1 #canal2 (opcional)")
        self.i_register = QCheckBox(_("Registrar mi nick con NickServ al conectar"))
        self.i_email = QLineEdit()
        self.i_email.setPlaceholderText(_("correo para el registro"))
        self.i_pw = QLineEdit()
        self.i_pw.setEchoMode(QLineEdit.Password)
        self.i_pw.setPlaceholderText(_("contraseña para tu nick"))
        f.addRow(_("Red:"), self.i_net)
        f.addRow(_("Tu nick:"), self.i_nick)
        f.addRow(_("Canales:"), self.i_chans)
        f.addRow("", self.i_register)
        f.addRow(_("Correo:"), self.i_email)
        f.addRow(_("Contraseña:"), self.i_pw)
        note = QLabel(_("Si registras el nick, xIRC guardará la contraseña en el almacén seguro y usará SASL las "
                      "próximas veces. Revisa tu correo: la mayoría de redes piden confirmar el registro."))
        note.setWordWrap(True)
        note.setObjectName("muted")
        f.addRow(note)
        return w

    def _finish(self) -> None:
        mgr = self.win.manager
        if self.opt_bnc.isChecked():
            host, user, pw = self.b_host.text().strip(), self.b_user.text().strip(), self.b_pass.text()
            if not host or not user or not pw:
                QMessageBox.warning(self, _("xIRC"), _("Escribe el servidor, el usuario y la contraseña de tu xBNC"))
                return
            wanted = self.b_nick.text().strip() or user
            nick = wanted if valid_nick(wanted) else "xirc_user"
            n = NetworkConfig(name=f"xBNC ({host})", kind="xbnc", servers=[ServerEntry(host, self.b_port.value(), True)],
                              bnc_user=user, bnc_device=self.b_device.text().strip(),
                              bnc_network=self.b_network.text().strip(), has_server_password=True,
                              nick=nick, autoconnect=True, bnc_panel_url=f"https://{host}:8443")
            try:
                n.validate()
            except ValueError as exc:
                QMessageBox.warning(self, _("xIRC"), str(exc))
                return
            mgr.secrets.set(n.id, "server_password", pw)
            mgr.config.networks.insert(0, n)
        else:
            nid = self.i_net.currentData()
            nick = self.i_nick.text().strip()
            if not valid_nick(nick):
                QMessageBox.warning(self, _("xIRC"), _("Escribe un nick válido (letras, números y _-[]{}|^)"))
                return
            n = mgr.config.network(nid)
            n.nick = nick
            n.autojoin = [c if c.startswith(("#", "&")) else "#" + c for c in self.i_chans.text().split()]
            n.autoconnect = True
            if self.i_register.isChecked():
                email, pw = self.i_email.text().strip(), self.i_pw.text()
                if "@" not in email or len(pw) < 6:
                    QMessageBox.warning(self, _("xIRC"), _("Para registrar el nick hacen falta un correo y una contraseña "
                                        "de al menos 6 caracteres"))
                    return
                mgr.secrets.set(n.id, "auth_password", pw)
                n.has_auth_password = True
                n.auth_username = nick
                n.auth_method = "sasl_plain"
                self.win.pending_register[n.id] = email
        mgr.config.first_run_done = True
        mgr.save_config()
        self.result_network = n
        self.accept()
