"""First-run assistant: connect to your xBNC (recommended) or straight to an IRC network."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QRadioButton, QStackedWidget, QVBoxLayout,
                               QWidget)

from ...config.settings import NETWORK_PRESETS, NetworkConfig, network_from_preset, preset, valid_nick
from ...i18n import _
from .xbnc_setup import XbncForm, add_networks


class FirstRunWizard(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.win = window
        self.setWindowTitle(_("Bienvenido a xIRC"))
        self.setMinimumWidth(640)
        self.result_networks: list[NetworkConfig] = []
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
        nets = window.manager.config.networks
        self.bnc = XbncForm(self, nets[0].nick if nets else "")
        self.stack = QStackedWidget()
        self.stack.addWidget(self.bnc)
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
        self.setMinimumHeight(self.sizeHint().height() + 40)
        go.setFocus()

    @property
    def result_network(self) -> NetworkConfig | None:
        return self.result_networks[0] if self.result_networks else None

    def _irc_page(self) -> QWidget:
        w = QWidget()
        f = QFormLayout(w)
        self.i_net = QComboBox()
        names = set()
        for n in self.win.manager.config.networks:
            if n.kind == "irc" and not n.bnc_parent:
                self.i_net.addItem(n.name, ("net", n.id))
                names.add(n.name.lower())
        for p in NETWORK_PRESETS:
            if p.name.lower() not in names:
                self.i_net.addItem(p.name, ("preset", p.name))
        self.i_nick = QLineEdit()
        self.i_chans = QLineEdit()
        self.i_chans.setPlaceholderText(_("#canal1 #canal2 (opcional)"))
        self.i_mode = QComboBox()
        self.i_mode.addItem(_("Sin cuenta"), "none")
        self.i_mode.addItem(_("Ya tengo una cuenta en esta red"), "login")
        self.i_mode.addItem(_("Registrar mi nick con NickServ al conectar"), "register")
        self.i_account = QLineEdit()
        self.i_account.setPlaceholderText(_("cuenta (vacío = tu nick)"))
        self.i_email = QLineEdit()
        self.i_email.setPlaceholderText(_("correo para el registro"))
        self.i_pw = QLineEdit()
        self.i_pw.setEchoMode(QLineEdit.Password)
        self.i_note = QLabel()
        self.i_note.setWordWrap(True)
        self.i_note.setObjectName("muted")
        f.addRow(_("Red:"), self.i_net)
        f.addRow(_("Tu nick:"), self.i_nick)
        f.addRow(_("Canales:"), self.i_chans)
        f.addRow(_("Cuenta:"), self.i_mode)
        self.lbl_account = QLabel(_("Usuario de la cuenta:"))
        self.lbl_email = QLabel(_("Correo:"))
        f.addRow(self.lbl_account, self.i_account)
        f.addRow(self.lbl_email, self.i_email)
        f.addRow(_("Contraseña:"), self.i_pw)
        f.addRow(self.i_note)
        self.i_net.currentIndexChanged.connect(self._irc_changed)
        self.i_mode.currentIndexChanged.connect(self._irc_changed)
        self._irc_changed()
        return w

    def _current_preset(self):
        kind, value = self.i_net.currentData() or ("", "")
        if kind == "preset":
            return preset(value)
        n = self.win.manager.config.network(value)
        return preset(n.name) if n else None

    def _irc_changed(self) -> None:
        p = self._current_preset()
        can_register = p is None or p.nickserv
        item = self.i_mode.model().item(2)
        item.setEnabled(can_register)
        if not can_register and self.i_mode.currentData() == "register":
            self.i_mode.setCurrentIndex(1)
        mode = self.i_mode.currentData()
        self.i_account.setVisible(mode == "login")
        self.lbl_account.setVisible(mode == "login")
        self.i_email.setVisible(mode == "register")
        self.lbl_email.setVisible(mode == "register")
        self.i_pw.setEnabled(mode != "none")
        notes = []
        if p is not None and p.note:
            notes.append(_(p.note))
        if mode == "register":
            notes.append(_("xIRC guardará la contraseña en el almacén seguro y la usará para identificarte las "
                           "próximas veces. Revisa tu correo: la mayoría de redes piden confirmar el registro."))
        if p is not None and not p.nickserv:
            notes.append(_("Esta red no usa NickServ: regístrate en su web y elige «Ya tengo una cuenta»."))
        self.i_note.setText("\n".join(notes))

    def _finish(self) -> None:
        mgr = self.win.manager
        if self.opt_bnc.isChecked():
            try:
                nets, pw = self.bnc.build()
            except ValueError as exc:
                QMessageBox.warning(self, _("xIRC"), str(exc))
                return
            add_networks(mgr, nets, pw)
            self.result_networks = nets
        else:
            nick = self.i_nick.text().strip()
            if not valid_nick(nick):
                QMessageBox.warning(self, _("xIRC"), _("Escribe un nick válido (letras, números y _-[]{}|^)"))
                return
            kind, value = self.i_net.currentData()
            p = self._current_preset()
            if kind == "preset":
                n = network_from_preset(p)
            else:
                n = mgr.config.network(value)
            n.nick = nick
            n.autojoin = [c if c.startswith(("#", "&")) else "#" + c for c in self.i_chans.text().split()]
            n.autoconnect = True
            mode, pw = self.i_mode.currentData(), self.i_pw.text()
            if mode == "register":
                email = self.i_email.text().strip()
                if "@" not in email or len(pw) < 6:
                    QMessageBox.warning(self, _("xIRC"), _("Para registrar el nick hacen falta un correo y una contraseña "
                                        "de al menos 6 caracteres"))
                    return
                n.auth_username = nick
                n.auth_method = p.auth if p is not None and p.auth in ("sasl_plain", "nickserv") else "nickserv"
                self.win.pending_register[n.id] = email
            elif mode == "login":
                if not pw:
                    QMessageBox.warning(self, _("xIRC"), _("Escribe la contraseña de tu cuenta"))
                    return
                n.auth_username = self.i_account.text().strip() or nick
                n.auth_method = p.auth if p is not None and p.auth != "none" else "nickserv"
            try:
                n.validate()
            except ValueError as exc:
                QMessageBox.warning(self, _("xIRC"), str(exc))
                return
            if mode != "none":
                mgr.secrets.set(n.id, "auth_password", pw)
                n.has_auth_password = True
            if kind == "preset":
                mgr.config.networks.insert(0, n)
            self.result_networks = [n]
        mgr.config.first_run_done = True
        mgr.save_config()
        self.accept()
