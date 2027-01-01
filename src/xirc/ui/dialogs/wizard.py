"""First-run assistant: connect to your xBNC (recommended) or straight to an IRC network."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QMessageBox, QPushButton, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from ...config.settings import (NETWORK_PRESETS, NetworkConfig, ServerEntry, network_from_preset, preset,
                                valid_nick)
from ...i18n import _
from .xbnc_setup import XbncForm, add_networks


class FirstRunWizard(QDialog):
    def __init__(self, window, start: str = ""):
        """start: "" asks how to connect; "irc" or "xbnc" opens straight on that form."""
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
        # two big tabs, always visible: one form for an IRC network, another for your xBNC
        from ..home import HomeCard
        self.opt_irc = HomeCard(_("Red IRC"), _("Una red conocida o cualquier servidor"), min_height=62)
        self.opt_bnc = HomeCard(_("Mi xBNC"), _("Tus redes e historial en todos tus dispositivos"), min_height=62)
        grp = QButtonGroup(self)
        grp.setExclusive(True)
        tabs = QHBoxLayout()
        tabs.setSpacing(10)
        for b in (self.opt_irc, self.opt_bnc):
            b.setObjectName("segment")
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setCursor(Qt.PointingHandCursor)
            grp.addButton(b)
            tabs.addWidget(b, 1)
        nets = window.manager.config.networks
        self.bnc = XbncForm(self, nets[0].nick if nets else "")
        self.stack = QStackedWidget()
        self.stack.addWidget(self.bnc)
        self.stack.addWidget(self._irc_page())
        self.opt_bnc.toggled.connect(lambda on: self._show_page(0 if on else 1))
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
        lay.setSpacing(10)
        lay.addWidget(logo)
        lay.addWidget(intro)
        lay.addLayout(tabs)
        from ..fit import FitScrollArea
        self.scroll = FitScrollArea(self.stack)       # a long form scrolls instead of being squashed
        lay.addWidget(self.scroll, 1)
        lay.addLayout(row)
        if start:
            self.setWindowTitle(_("Conectar"))
        (self.opt_irc if start == "irc" else self.opt_bnc).setChecked(True)
        self._show_page(1 if start == "irc" else 0)
        go.setFocus()

    def _show_page(self, index: int) -> None:
        """Only the shown form counts for the size of the window, so a short form leaves no empty space."""
        from PySide6.QtWidgets import QSizePolicy
        for i in range(self.stack.count()):
            pol = QSizePolicy.Preferred if i == index else QSizePolicy.Ignored
            self.stack.widget(i).setSizePolicy(pol, pol)
        self.stack.setCurrentIndex(index)
        self.stack.updateGeometry()
        if self.isVisible():
            from ..fit import fit_window
            fit_window(self)
        else:
            self.adjustSize()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        from PySide6.QtCore import QTimer
        from ..fit import fit_window
        QTimer.singleShot(0, lambda: fit_window(self))      # the real size, once the window has its fonts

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
        self.i_net.addItem(_("Otra red (escribir su dirección)…"), ("custom", ""))
        # 75 networks: type part of the name to find one ("rus" -> RusNet)
        from PySide6.QtWidgets import QCompleter
        self.i_net.setEditable(True)
        self.i_net.setInsertPolicy(QComboBox.NoInsert)
        self.i_net.setMaxVisibleItems(18)
        self.i_net.lineEdit().setPlaceholderText(_("Escribe para buscar una red"))
        comp = QCompleter(self.i_net.model(), self.i_net)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        comp.setCompletionMode(QCompleter.PopupCompletion)
        comp.activated[str].connect(lambda text: self.i_net.setCurrentIndex(self.i_net.findText(text)))
        self.i_net.setCompleter(comp)
        self.i_host = QLineEdit()
        self.i_host.setPlaceholderText("irc.example.org")
        self.i_host.setAccessibleName(_("Dirección del servidor"))
        self.i_port = QSpinBox()
        self.i_port.setRange(1, 65535)
        self.i_port.setValue(6697)
        self.i_tls = QCheckBox(_("Conexión segura (TLS)"))
        self.i_tls.setChecked(True)
        self.i_tls.toggled.connect(lambda on: self.i_port.setValue(6697 if on else 6667)
                                   if self.i_port.value() in (6667, 6697) else None)
        host_row = QHBoxLayout()
        host_row.addWidget(self.i_host, 1)
        host_row.addWidget(self.i_port)
        host_row.addWidget(self.i_tls)
        self.lbl_host = QLabel(_("Servidor:"))
        self.i_nick = QLineEdit()
        known = [n.nick for n in self.win.manager.config.networks if n.nick]
        if known:
            self.i_nick.setText(known[0])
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
        f.addRow(self.lbl_host, host_row)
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
        if kind == "custom":
            return None
        if kind == "preset":
            return preset(value)
        n = self.win.manager.config.network(value)
        return preset(n.name) if n else None

    def _irc_changed(self) -> None:
        custom = (self.i_net.currentData() or ("",))[0] == "custom"
        for wdg in (self.lbl_host, self.i_host, self.i_port, self.i_tls):
            wdg.setVisible(custom)
        p = self._current_preset()
        can_register = p is None or p.nickserv is not False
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
        if p is not None and p.nickserv is False:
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
            typed = self.i_net.findText(self.i_net.currentText().strip(), Qt.MatchFixedString)
            if typed < 0:
                QMessageBox.warning(self, _("xIRC"), _("Elige una red de la lista, u «Otra red» para escribir su dirección"))
                return
            self.i_net.setCurrentIndex(typed)
            kind, value = self.i_net.currentData()
            p = self._current_preset()
            if kind == "preset":
                n = network_from_preset(p)
            elif kind == "custom":
                host = self.i_host.text().strip()
                if not host or " " in host:
                    QMessageBox.warning(self, _("xIRC"), _("Escribe la dirección del servidor, por ejemplo irc.example.org"))
                    return
                n = NetworkConfig(name=host, servers=[ServerEntry(host, self.i_port.value(), self.i_tls.isChecked())])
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
            if kind in ("preset", "custom"):
                mgr.config.networks.insert(0, n)
            self.result_networks = [n]
        mgr.config.first_run_done = True
        mgr.save_config()
        self.accept()
