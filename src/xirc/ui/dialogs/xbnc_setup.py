"""Add your xBNC the way its panel shows it: one connection per network, ``user/network@device:password``."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFormLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from ...config.settings import NetworkConfig, ServerEntry, valid_nick
from ...core import xbnc
from ...core.session import default_device_name
from ...i18n import _


class XbncForm(QWidget):
    """The xBNC fields, shared by the first-run assistant and "Add xBNC…" in the network list."""

    def __init__(self, parent=None, nick: str = ""):
        super().__init__(parent)
        f = QFormLayout(self)
        f.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.paste = QLineEdit()
        self.paste.setPlaceholderText("/server bnc.example.com +6697 user/Network@device:YOUR_PASSWORD")
        self.paste.setToolTip(_("Pega la línea /server o la contraseña de servidor que muestra el panel de xBNC "
                                "en «Conecta tu cliente IRC»"))
        self.paste.setAccessibleName(_("Línea del panel de xBNC"))
        use = QPushButton(_("Rellenar"))
        use.clicked.connect(self._from_paste)
        self.paste.returnPressed.connect(self._from_paste)
        prow = QHBoxLayout()
        prow.setContentsMargins(0, 0, 0, 0)
        prow.addWidget(self.paste, 1)
        prow.addWidget(use)
        self.host = QLineEdit()
        self.host.setPlaceholderText(_("bnc.tudominio.org o la IP de tu servidor"))
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setValue(6697)
        self.tls = QCheckBox(_("SSL/TLS"))
        self.tls.setChecked(True)
        port_row = QHBoxLayout()
        port_row.setContentsMargins(0, 0, 0, 0)
        port_row.addWidget(self.port)
        port_row.addWidget(self.tls)
        port_row.addStretch()
        self.user = QLineEdit()
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        self.password.setPlaceholderText(_("la misma del panel web"))
        self.device = QLineEdit(default_device_name())
        self.device.setToolTip(_("Cada dispositivo tiene su propio historial pendiente en xBNC"))
        self.networks = QLineEdit()
        self.networks.setPlaceholderText(_("ExampleNet, SecondNet… (el nombre corto de cada red en el panel)"))
        self.all_networks = QCheckBox(_("Todas mis redes en una sola conexión (avanzado)"))
        self.all_networks.setToolTip(_("Para clientes con soju.im/bouncer-networks: xIRC pide la lista de redes a "
                                       "xBNC y abre una conexión para cada una"))
        self.all_networks.toggled.connect(lambda on: self.networks.setEnabled(not on))
        self.nick = QLineEdit(nick)
        self.panel = QLineEdit()
        self.panel.setPlaceholderText(_("opcional: xIRC lo busca solo (puertos 443, 8443 y el de IRC)"))
        self.preview = QLabel()
        self.preview.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.preview.setWordWrap(True)
        self.preview.setObjectName("muted")
        copy_btn = QPushButton(_("Copiar la línea /server"))
        copy_btn.setToolTip(_("Para configurar otro programa con los mismos datos"))
        copy_btn.clicked.connect(lambda: QGuiApplication.clipboard().setText(self._mirc_lines()[0] if self._mirc_lines() else ""))
        from .preferences import MoreOptions, page_intro
        f.addRow(page_intro(_("Escribe los datos que muestra tu panel de xBNC en «Conecta tu cliente IRC».")))
        # the shortcut: one line from the panel fills in every field
        quick = QLabel(_("Atajo: pega aquí la línea /server del panel y pulsa «Rellenar»."))
        quick.setObjectName("muted")
        quick.setWordWrap(True)
        f.addRow(quick)
        f.addRow(_("Línea del panel:"), prow)
        f.addRow(_("Servidor xBNC:"), self.host)
        f.addRow(_("Puerto:"), port_row)
        f.addRow(_("Usuario:"), self.user)
        f.addRow(_("Contraseña:"), self.password)
        f.addRow(_("Redes:"), self.networks)
        f.addRow(_("Tu nick:"), self.nick)
        more = QWidget()
        mf = QFormLayout(more)
        mf.setContentsMargins(0, 0, 0, 0)
        mf.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        mf.addRow("", self.all_networks)
        mf.addRow(_("Dispositivo:"), self.device)
        mf.addRow(_("Panel web:"), self.panel)
        mf.addRow(_("Así conectará:"), self.preview)
        mf.addRow("", copy_btn)
        cert = QLabel(_("Si tu xBNC usa un certificado autofirmado, xIRC te enseñará su huella la primera vez para "
                        "que la confirmes."))
        cert.setObjectName("muted")
        cert.setWordWrap(True)
        mf.addRow(cert)
        self.more = MoreOptions(_("Más opciones (dispositivo, panel web, todas las redes en una conexión)"), more)
        f.addRow(self.more)
        for w in (self.host, self.user, self.device, self.networks):
            w.textChanged.connect(self._update_preview)
        self.port.valueChanged.connect(self._update_preview)
        self.tls.toggled.connect(self._update_preview)
        self.all_networks.toggled.connect(self._update_preview)
        self._update_preview()

    # ------------------------------------------------------------- helpers
    def _nets(self) -> list[str]:
        return [] if self.all_networks.isChecked() else xbnc.split_networks(self.networks.text())

    def _mirc_lines(self) -> list[str]:
        host, port, tls = self.host.text().strip(), self.port.value(), self.tls.isChecked()
        user, dev = self.user.text().strip(), self.device.text().strip()
        return [xbnc.mirc_line(host, port, tls, user, n, dev) for n in (self._nets() or [""])]

    def _update_preview(self) -> None:
        user, dev = self.user.text().strip(), self.device.text().strip()
        nets = self._nets() or [""]
        lines = [_("Contraseña del servidor: {pw}").format(pw=xbnc.server_password_preview(user, n, dev))
                 for n in nets]
        lines.append(_("Línea /server: {line}").format(line=self._mirc_lines()[0]))
        if not self.tls.isChecked():
            lines.append(_("⚠ Sin SSL/TLS solo funciona desde tu red local (puerto 6667)."))
        self.preview.setText("\n".join(lines))

    def _from_paste(self) -> None:
        try:
            line = xbnc.parse_connect_line(self.paste.text())
        except ValueError as exc:
            QMessageBox.warning(self, _("xIRC"), str(exc))
            return
        if line.host:
            self.host.setText(line.host)
        if line.port:
            self.port.setValue(line.port)
        if line.tls is not None:
            self.tls.setChecked(line.tls)
        if line.user:
            self.user.setText(line.user)
        if line.network:
            current = xbnc.split_networks(self.networks.text())
            if line.network.lower() not in {n.lower() for n in current}:
                current.append(line.network)
            self.networks.setText(", ".join(current))
            self.all_networks.setChecked(False)
        if line.device:
            self.device.setText(line.device)
        if line.password:
            self.password.setText(line.password)
        self.paste.clear()     # do not leave a password in a visible box
        if not line.password:
            self.password.setFocus()

    # ------------------------------------------------------------- result
    def build(self) -> tuple[list[NetworkConfig], str]:
        """Validated network entries (one per xBNC network) and the password. Raises ValueError."""
        host, user, pw = self.host.text().strip(), self.user.text().strip(), self.password.text()
        dev = self.device.text().strip()
        if not host or not user or not pw:
            raise ValueError(_("Escribe el servidor, el usuario y la contraseña de tu xBNC"))
        if xbnc.is_placeholder(pw):
            raise ValueError(_("«{pw}» es el texto de ejemplo: escribe tu contraseña").format(pw=pw))
        nets = self._nets()
        if not nets and not self.all_networks.isChecked():
            raise ValueError(_("Escribe al menos una red de xBNC (el nombre corto que aparece en el panel)"))
        for v in [user, dev] + nets:
            if v and not xbnc.valid_name(v):
                raise ValueError(_("«{v}» no puede contener espacios, «:», «/» ni «@»").format(v=v))
        wanted = self.nick.text().strip() or user
        nick = wanted if valid_nick(wanted) else "xirc_user"
        panel = self.panel.text().strip()
        if panel and not panel.startswith(("https://", "http://")):
            panel = "https://" + panel
        out = []
        for net in nets or [""]:
            n = NetworkConfig(name=f"{net} (xBNC)" if net else f"xBNC ({host})", kind="xbnc",
                              servers=[ServerEntry(host, self.port.value(), self.tls.isChecked())],
                              bnc_user=user, bnc_device=dev, bnc_network=net,
                              bnc_all_networks=not net, has_server_password=True, nick=nick, autoconnect=True,
                              bnc_panel_url=panel)
            n.validate()
            out.append(n)
        return out, pw


class XbncSetupDialog(QDialog):
    def __init__(self, manager, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle(_("Añadir xBNC"))
        self.setMinimumWidth(620)
        nets = manager.config.networks
        self.form = XbncForm(self, nets[0].nick if nets else "")
        self.created: list[NetworkConfig] = []
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText(_("Añadir"))
        buttons.accepted.connect(self._ok)
        buttons.rejected.connect(self.reject)
        from ..fit import FitScrollArea
        lay = QVBoxLayout(self)
        lay.addWidget(FitScrollArea(self.form), 1)     # grows with "More options", scrolls on small screens
        lay.addWidget(buttons)

    def _ok(self) -> None:
        try:
            nets, pw = self.form.build()
        except ValueError as exc:
            QMessageBox.warning(self, _("xIRC"), str(exc))
            return
        add_networks(self.manager, nets, pw)
        self.created = nets
        self.accept()


def add_networks(manager, nets: list[NetworkConfig], pw: str) -> None:
    for n in nets:
        n.name = manager.unique_network_name(n.name, n.servers[0].host if n.servers else "")
        manager.secrets.set(n.id, "server_password", pw)
    for n in reversed(nets):
        manager.config.networks.insert(0, n)
    manager.save_config()
